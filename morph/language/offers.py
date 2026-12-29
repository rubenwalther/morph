"""Morph offers what it can do when it fits, so that the user does not have to remember it all.

If a large download starts, Morph asks afterwards: "Soll ich Bescheid geben, wenn er fertig ist?"
Claude itself notices what fits, from the image and the task that is running anyway; what Morph can
do is in its tools and in `anleitung`, there is no separate list here. Claude reports it with the
tool `vorschlag` together with its last action or closing sentence, which costs no extra round
(subscription_brain.Reply.closing_sentence, api_brain.ApiBrain.run_task). The user is only asked
after the task, and this module says when not:
- at most every twenty minutes, also across a restart. Until then Claude does not even learn that it
  could suggest something
- never while a video, a call or a game is running, somebody is talking, a card is waiting, the two
  are building something together, a focus session or a recording is running, Morph is reading along
  or was sent away. Then the offer is dropped and does not count
- after a no never the same one again. It is recognised by the tool Morph would use and a word for
  the occasion ("zuschauen:download"): in tests Claude got a heading of the guide wrong, but it
  knows its tools. Only two different no to the same tool count for the whole tool. "Jetzt nicht" is
  not a no to the thing, only to the moment The same pause and the same reasons apply to everything
  else Morph offers by itself (reflexes, "Soll ich mir den Weg merken?"): they ask may_offer()
  first, even if [versuche] vorschlagen is off.

A yes gives no new right: Claude gets exactly the question the user has heard as its task, and every
action goes through the gatekeeper as always.
"""

from __future__ import annotations

import contextlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any

from ..common.configuration import write_atomically
from ..common.texts import T

PAUSE_S = 20 * 60.0
QUESTION_MAX = 110  # characters: half a sentence
# there is a lot behind these tools: what was meant counts by itself ("addon:fokus"), even after
# several no
NEEDS_DETAIL = ("addon", "einstellung", "ablauf", "reflex")

TOOL = {
    "name": "vorschlag",
    "description": "Bietet dem Nutzer nach diesem Auftrag in einem halben Satz etwas an, das Sie "
    "können und das genau zu dem passt, was gerade geschieht. Er kennt das meiste "
    "davon nicht und soll es sich nicht merken müssen. "
    "was: das Werkzeug, das Sie dafür nähmen, und dahinter ein allgemeines Wort zum Anlass, nie "
    "ein Name oder Inhalt (zuschauen:download); bei addon, einstellung und ablauf stattdessen, "
    "welches (addon:fokus). frage: ein Satz mit Fragezeichen, höchstens zwölf Wörter, etwa «Soll "
    "ich Bescheid geben, wenn er fertig ist?», ohne zu erklären, "
    "wie man es sagt oder einschaltet. In derselben Antwort vor Ihrem letzten Handgriff oder mit "
    "Ihrem Schlusssatz (auch neben einem blossen OK), nie allein, und nie sehen Sie dafür eigens "
    "nach. Das Programm fragt ihn "
    "danach, wenn es nicht stört; fragen Sie nicht zusätzlich. Sagt er Ja, bekommen Sie es als "
    "Auftrag.",
    "input_schema": {
        "type": "object",
        "properties": {"was": {"type": "string"}, "frage": {"type": "string"}},
        "required": ["was", "frage"],
        "additionalProperties": False,
    },
}
# only what is switched on
EXAMPLES = {
    "zuschauen": "bei ihm läuft ein langer Download oder Export, den nicht Sie gestartet haben: "
    "Bescheid geben, wenn er fertig ist",
    "papier": "ein Paper ist offen: es erklären",
}
TEXT = (
    "Passt zu dem, was gerade geschieht, etwas, das Sie können und er wohl nicht kennt{etwa}, "
    "dann bieten Sie es mit `vorschlag` an, in einer Antwort, die Sie ohnehin schreiben. Passt "
    "nichts eindeutig, lassen Sie es; das ist der Normalfall."
)


class Offers:
    """d: the main program.

    On disk there are only the tools the user said no to, each with a general word for the occasion,
    and when Morph last asked, never what it was about.
    """

    def __init__(self, morph: Any, data: Path | None = None, now: Any = time.time) -> None:
        self.d, self.now, self.path = morph, now, data / "vorschlaege.json" if data else None
        self._lock = threading.Lock()
        self.last, self.refused = 0.0, []
        self._pending: tuple[str, str] | None = None  # (tool, question) from the running task
        self._accepted = ""  # the question the user has just said yes to: for exactly the next task
        with contextlib.suppress(OSError, ValueError, TypeError, AttributeError):
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path else {}
            self.last, self.refused = (
                float(raw.get("zuletzt") or 0),
                [str(x)[:80] for x in raw.get("nein") or ()][:200],
            )

    def _save(self) -> None:
        if self.path is not None:
            with contextlib.suppress(OSError):
                write_atomically(
                    self.path,
                    json.dumps({"zuletzt": self.last, "nein": self.refused}, ensure_ascii=False),
                )

    @property
    def approved(self) -> bool:
        """Is the running task the yes to an offer?"""
        return bool(self._accepted)

    def _too_soon(self) -> bool:
        return bool(0 <= self.now() - self.last < PAUSE_S)

    def _was_refused(self, topic: str) -> bool:
        """Exactly this, or the whole tool."""
        return topic in self.refused or topic.partition(":")[0] in self.refused

    def _remember_no(self, topic: str) -> None:
        tool_name = topic.partition(":")[0]
        with self._lock:
            self.refused = [*(refused for refused in self.refused if refused != topic), topic]
            # two different occasions: the user does not want this tool
            if (
                tool_name not in NEEDS_DETAIL
                and sum(refused.startswith(f"{tool_name}:") for refused in self.refused) >= 2
            ):
                self.refused.append(tool_name)
            self._save()

    # -- for Claude -------------------------------------------------------------------------------
    def text(self) -> str:
        """With every task (toolbox.knowledge_text); empty while it must not suggest anything
        anyway.
        """
        if self._accepted:
            return (
                f"Er sagt damit Ja zu Ihrem Vorschlag «{self._accepted}». Tun Sie genau das, "
                f"mehr hat er nicht verlangt."
            )
        if getattr(self.d, "way", "") == "lokal":
            return ""
        # also during the pause: Claude does some harmless things by itself otherwise
        never = (
            f"Das will er nicht, weder angeboten noch ungefragt: {', '.join(self.refused)}."
            if self.refused
            else ""
        )
        if self._too_soon():
            return never
        from ..tools.tool_list import OWN_SCHEMAS

        for_example = "; ".join(
            example
            for name, example in EXAMPLES.items()
            if name in OWN_SCHEMAS and name not in self.refused
        )
        return " ".join(
            x for x in (TEXT.format(etwa=f" ({for_example})" if for_example else ""), never) if x
        )

    def report(self, topic: str, question: str) -> str:
        """From the tool. Never an error: that would cost another round."""
        from ..tools.tool_list import OWN_SCHEMAS

        tool_name, _, detail = re.sub(r"[^\w:]", "", str(topic).lower()).partition(":")
        topic, question = f"{tool_name}:{detail[:30] or 'sonst'}", " ".join(str(question).split())
        reason = (
            "kein Werkzeug"
            if tool_name not in OWN_SCHEMAS or tool_name == "vorschlag"
            else "keine kurze Frage"
            if not question.endswith("?") or len(question) > QUESTION_MAX
            else "schon abgelehnt"
            if self._was_refused(topic)
            else "zu bald nach dem letzten"
            if self._too_soon()
            else ""
        )
        if reason:
            self.d.log.write("vorschlag", gilt=False, grund=reason)
        else:
            self._pending = (topic, question)
        return (
            "OK, das Programm fragt ihn nach dem Auftrag, wenn es passt."
            if not reason
            else "OK, diesmal nicht."
        )

    # -- after the task ---------------------------------------------------------------------------
    def may_offer(self, topic: str, needs_pause: bool = True) -> bool:
        """May Morph offer something by itself now?

        topic: for the log. needs_pause False: it still belongs to what has just happened and only
        must not disturb. If it is dropped, it comes the next time it fits.
        """
        reason = (
            "schon abgelehnt"
            if self._was_refused(topic)
            else "lokales Modell"
            if getattr(self.d, "way", "") == "lokal"
            else "zu bald nach dem letzten"
            if needs_pause and self._too_soon()
            else self.would_disturb()
        )
        if reason:
            self.d.log.write("angebot_faellt_aus", was=topic, grund=reason)
        return not reason

    def has_asked(self) -> None:
        """Morph has just offered something: the next pause begins."""
        self.last = self.now()
        self._save()

    def finished(self, outcome: Any, is_users_own: bool = True) -> None:
        from .understanding import without_wake_words

        (pending, self._pending), self._accepted, morph = (self._pending, None), "", self.d
        if pending is None:
            return
        reason = (
            "nicht fertig geworden"
            if outcome.kind != "fertig" or not is_users_own or morph.stop.is_set()
            else "er fragte schon etwas"
            if outcome.text.rstrip(' "»”)').endswith("?")
            or morph.everyday.offer is not None
            or morph.everyday.noted
            else self.would_disturb()
        )
        morph.log.write(
            "vorschlag",
            gilt=not reason,
            was=pending[0].partition(":")[0],
            **({"grund": reason} if reason else {}),
        )
        if reason:
            return
        self.has_asked()
        # the microphone is listening too
        self._ask(pending[0], without_wake_words(pending[1], morph.config["ohr"]["weckwoerter"]))

    def would_disturb(self) -> str:
        """Why Morph does not ask now; "": it fits."""
        morph, addons = self.d, getattr(self.d, "addons", None)
        listener, tools = (
            getattr(getattr(morph, "voice", None), "listener", None),
            getattr(morph, "tools", None),
        )
        building = None if tools is None else tools.features.building_together
        for reason, applies in (
            ("ein Spiel läuft", lambda: getattr(morph, "_in_a_game", False)),
            (
                "es wird aufgenommen",
                lambda: (morph.config.values.get("buehne") or {}).get("videomodus") is True,
            ),
            (
                "ein Video oder Gespräch läuft",
                lambda: listener is not None and listener.running()[0],
            ),
            (
                "jemand redet",
                lambda: morph.user_is_talking() or morph.ear is not None and morph.ear.talking(),
            ),
            (
                "eine Karte wartet",
                lambda: getattr(morph.approval_card, "open", False) or morph.chat.needs_cards(),
            ),
            ("ein Plan wartet", lambda: morph.plan is not None),
            ("sie bauen zusammen", lambda: building is not None and building.is_on()),
            ("ein Add-on läuft", lambda: addons is not None and bool(addons.runs)),
            (
                "er liest mit",
                lambda: (
                    (reflexes := getattr(morph, "everyday_reflexes", None)) is not None
                    and reflexes.is_reading_along
                ),
            ),
            ("er ist weggeschickt", lambda: morph.tools.was_sent_away() or morph.tools._is_small),
        ):
            try:
                if applies():
                    return reason
            except Exception:  # if it cannot tell, it does not ask: a dropped offer harms nobody
                return f"unklar, ob: {reason}"
        return ""

    def _ask(self, topic: str, question: str) -> None:
        from .no_modes import FollowUp
        from .understanding import is_only_later, no_to_offer

        morph = self.d

        def on_yes(with_key: Any) -> None:
            if morph.is_busy():  # the user was faster with something new: afterwards
                morph.reply(T("merken.gleich"))
                morph._after_task = [
                    *morph._after_task,
                    FollowUp(question, on_yes, on_answer, question=question),
                ]
                return
            self._accepted = question
            morph.run_task(T("vorschlag.ja"))

        def on_answer(command: Any, answer: str, with_key: Any) -> bool:
            # something else, or "Nein, mach lieber ...": that is a task. "Jetzt nicht": needs no
            # more than the pause
            if no_to_offer(answer) != "" or is_only_later(answer):
                return False
            self._remember_no(topic)
            morph.reply(T("vorschlag.nie"))
            return True

        morph.everyday._offer(
            FollowUp(question, on_yes, on_answer), question, level="", says=morph._say_afterwards
        )
