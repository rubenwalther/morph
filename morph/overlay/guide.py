"""Guided mode: "Zeig mir, wie das geht." Morph does not click. It marks the spot, says a sentence
and waits until the user has clicked or typed there; then Claude looks again, and the mark glides
to the next spot.

One step per tool call, no list: the next spot often only exists after the click (a menu, a dialog,
a new page). A list would have to guess it, and a mark in the wrong place is worse than waiting two
seconds. Meanwhile the mark stays, but pale, so that people see that the click arrived.

It only watches while this mode is running, and only this: a click inside the mark or next to it,
any key, another window in front. None of it is written down or sent; Claude only learns the result
of the step.
"""

from __future__ import annotations

import queue
import re
import time
from collections.abc import Callable
from typing import Any

from ..safety.free_hand import means_it
from .sticky_marks import box_of, steady_title

POLL_S = 0.04  # how often it checks for a click; a short click takes about 80 ms
# pixels around the target that still count as a hit: the drawn ring has that much space
MARGIN = 16
AFTER_CLICK_S = 0.55  # time for the second click of a double click and for the menu that opens
TYPING_PAUSE_S = 2.5  # nothing typed for this long: the input is finished
MISSED_S = 3.0  # after a click next to it, leave the user alone first, then look again once
# and after that not again for this long, twice as long every time: patient instead of annoying
AGAIN_S = 15.0
# another window has to be in front for this long before it counts: a notification often just passes
# by
OTHER_WINDOW_S = 1.2
REMIND_S = 12.0  # then the mark breathes once, without a word
# a call does not wait longer: Claude Code closes a connection without an answer after five minutes
LONGEST_WAIT_S = 240.0
WAIT_KINDS = ("klick", "tippen", "aenderung")

_FILLER = (
    r"(?:bitte|please|ok|okay|ja|gut|so|und|dann|alles klar|super|danke|jetzt|and|now|yes|well)"
)
_WORDS = {
    "weiter": {
        "weiter",
        "mach weiter",
        "geh weiter",
        "nächster schritt",
        "der nächste schritt",
        "nächste",
        "was jetzt",
        "wie weiter",
        "wie geht es weiter",
        "fertig",
        "erledigt",
        "hab ich",
        "habe ich",
        "habs",
        "ich habs",
        "ich hab s",
        "ich hab es",
        "hab ich gemacht",
        "ist gemacht",
        "next",
        "next step",
        "go on",
        "continue",
        "keep going",
        "done",
        "i m done",
        "did it",
        "i did it",
        "got it",
        "what now",
        "what next",
    },
    "zurück": {
        "zurück",
        "geh zurück",
        "einen schritt zurück",
        "ein schritt zurück",
        "schritt zurück",
        "nochmal zurück",
        "back",
        "go back",
        "one step back",
        "step back",
        "previous step",
    },
    "nochmal": {
        "nochmal",
        "noch mal",
        "nochmals",
        "noch einmal",
        "sag das nochmal",
        "sag es nochmal",
        "wiederhol das",
        "wiederhole das",
        "wie bitte",
        "wo",
        "wo genau",
        "wo denn",
        "zeig nochmal",
        "zeig es nochmal",
        "again",
        "once more",
        "one more time",
        "repeat",
        "repeat that",
        "say that again",
        "say it again",
        "where",
        "where exactly",
        "show me again",
        "pardon",
    },
    "schluss": {
        "das reicht",
        "es reicht",
        "schluss",
        "beenden",
        "führung beenden",
        "ende",
        "abbrechen",
        "lass gut sein",
        "ich kann das jetzt",
        "ab hier kann ich es",
        "that s enough",
        "enough",
        "end",
        "end the guide",
        "i can take it from here",
    },
}
WITHOUT_KEY = {
    "weiter",
    "nächster schritt",
    "zurück",
    "einen schritt zurück",
    "nochmal",
    "noch mal",
    "nochmals",
    "noch einmal",
    "fertig",
    "next",
    "next step",
    "go back",
    "again",
    "continue",
    "done",
}


def guide_word(text: str, without_key: bool = False) -> str:
    """ "weiter", "zurück", "nochmal", "schluss" or "": only the whole sentence, never a word in the
    middle of a question. without_key: only the short, unambiguous ones; the rest could come from
    a video.
    """
    from ..language.understanding import norm

    normalized = norm(text)
    core = re.sub(rf"^(?:{_FILLER} )+|(?: {_FILLER})+$", "", normalized)
    return next(
        (
            kind
            for kind, words in _WORDS.items()
            for phrase in (normalized, core)
            if phrase in words and (not without_key or phrase in WITHOUT_KEY)
        ),
        "",
    )


# "Mach du das": the program takes over the marked step at once. Clause by clause, so that "Ich kann
# das nicht, mach du das" counts and "Mach du das nicht" never does. In doubt it does not: then
# Claude understands whether to take over, in whatever words (Guide.is_free)
_DO = (
    r"(?:machs?|mache|tue?|übernimm|erledige?|klicke?|drücke?|tippe?|schreibe?|fülle?|wähle?|"
    r"schicke?)"
)
_DO_YOURSELF = re.compile(
    rf"\b{_DO} (?:(?:das|es|den rest|hier|bitte|doch|mal|halt|jetzt|einfach|lieber) ){{0,3}}du\b|"
    rf"\b{_DO}\b.*\b(?:für mich|selbst|selber)\b|^(?:(?:ja|ok|okay|gut|dann|bitte|"
    rf"komm) )*übernimm\b"
    r"|\b(?:(?:kannst|könntest|würdest|magst) du|du (?:kannst|darfst|sollst))\b.*\b(?:machen|tun|"
    r"übernehmen|erledigen|\w*klicken|\w*drücken|\w*tippen|\w*füllen|\w*schreiben|\w*schicken)\b"
    r"|^(?:bitte )?(?:machst|übernimmst|erledigst|klickst) du (?:das|es|den|die)\b|"
    r"\bdass du (?:das|es)\b.*\b(?:machst|tust|übernimmst|erledigst)\b"
    r"|\byou (?:just |please )?(?:do|click|type|take over|handle|finish)\b|\bdo (?:it|that|"
    r"this) (?:yourself|for me)\b|\btake over\b"
    r"|\b(?:click|type|press|fill|finish|handle|send)\b.*\bfor me\b|\bgo ahead and (?:do|click|"
    r"type|press|fill|finish|send)\b"
)
_NOT_SO = re.compile(
    r"\b(?:nicht|nichts|nie|niemals|ohne|nein|kein\w*|ich|wir|wie|was|warum|wo|wenn|nochmals?|"
    r"noch (?:ein)?mal|zeig\w*|erklär\w*|not|nothing|no|without|(?:don|can|won|shouldn|mustn) t|"
    r"never|i|we|do you|did you|when|if|how|what|why|where|again|show|explain)\b"
)


# "Nein mach du das", recognised without a comma, is no "Mach du das nicht"
_LEADING_NO = re.compile(r"^(?:(?:nein|nee|nei|nö|ne|no|nope|ach|doch|lieber|dann)\s+)+(?=\S)")


def should_do_it(text: str) -> bool:
    """Does the user say that Morph should do it?"""
    from ..language.understanding import norm

    parts = (
        _LEADING_NO.sub("", norm(re.sub(r"[’']", " ", piece)))
        for piece in re.split(r"[,.;:!?]+", text)
    )
    return any(
        _DO_YOURSELF.search(part) and not _NOT_SO.search(part) for part in parts
    ) or means_it(text)


RESULTS = {
    "geklickt": "Der Nutzer hat auf die markierte Stelle geklickt.",
    "getippt": "Der Nutzer hat getippt und ist damit wohl fertig.",
    "geschehen": "Vorn ist jetzt etwas anderes zu sehen, wohl das Erwartete.",
    "geaendert": "Der Bildschirm hat sich geändert, ohne Klick auf die Marke. Vielleicht ist er "
    "einen anderen Weg gegangen; das ist in Ordnung.",
    "daneben": "Der Nutzer hat woanders geklickt. Erwähnen Sie es nicht. Passt die Stelle noch, "
    "zeigen Sie dieselbe nochmals mit leerem satz; sonst führen Sie von dort weiter, "
    "wo er jetzt ist.",
    "verloren": "Die Stelle ist nicht mehr zu sehen (Fenster zu, gerollt oder verdeckt).",
    "weiter": 'Der Nutzer sagt "weiter": Für ihn ist der Schritt erledigt.',
    "zurück": "Der Nutzer will einen Schritt zurück. Zeigen Sie, wie er dorthin kommt, und den "
    "vorigen Schritt nochmals.",
}
LOOK_AGAIN = (
    " Sehen Sie im neuen Bild nach und zeigen Sie mit `fuehre` die nächste Stelle. Ist "
    "das Ziel erreicht: `fuehre` mit fertig: true und einem kurzen Schlusssatz."
)
TIME_UP = (
    "Seit vier Minuten ist nichts geschehen, die Führung ist beendet. Nicht nochmals aufrufen. "
    "Läuft dort etwas, das dauert (eine Installation, ein Download), nehmen Sie `zuschauen`, tu: "
    "warten, danach: true. Sonst "
    "sagen Sie in einem Satz, dass Sie hier weitermachen, sobald er mag. In einem langen Auftrag "
    "kommt der Rest in `stand` unter wartet."
)
ENDED = (
    "Der Nutzer möchte aufhören, die Führung ist beendet. Schliessen Sie mit einem kurzen "
    "Satz, ohne weitere Schritte."
)


class GuideStopped(Exception):  # noqa: N818 - it is no error
    """Emergency stop during the guide."""


class Guide:
    """One step after the other.

    marks: sticky_marks.Marks, send: to the stage, voice: the voice, stop: the emergency stop.
    """

    def __init__(
        self,
        marks: Any,
        send: Any,
        voice: Any,
        stop: Any,
        clock: Callable[[], float] = time.monotonic,
        sleep: Any = time.sleep,
    ) -> None:
        self.marks, self.send, self.voice, self.stop, self.clock, self.sleep = (
            marks,
            send,
            voice,
            stop,
            clock,
            sleep,
        )
        self.is_on = False  # is a guide running? Then Morph does not act by itself (toolbox.py)
        # from the first step on for the whole task, also after `fertig`: only a sentence of the
        # user lifts it, never Claude
        self.only_shows = False
        # the user has just said something to it: until the next step Claude decides whether to take
        # over
        self.is_free = False
        # what the sentence of the user asks for (intents.who_acts): "zeigen", "tun" or "", then
        # Claude decides
        self.wanted = ""
        # "Mach du das" while showing: the step at which Morph takes over (take_over)
        self.handover: dict | None = None
        # is it waiting for the user? Then the figure rests instead of thinking
        self.is_waiting = False
        self.mark = ""
        self._step: dict[str, Any] = {"satz": "", "form": None, "warte": "klick"}
        self._has_shown = False
        self._inbox: queue.Queue = queue.Queue()  # what the user says meanwhile
        self._sentence = ""
        # before that it does not look again after a click next to the mark
        self._patience, self._patience_until = AGAIN_S, 0.0

    # -- per task ---------------------------------------------------------------------------------
    def new_task(self, is_continuation: bool) -> None:
        """A new sentence of the user is a new task, a further round of a long one is not.

        If the sentence only asks for showing, Morph does not click or type anything from the start,
        not only from the first `fuehre` on.
        """
        self.finish()
        self._clear()
        self.handover, self.is_free = None, False
        self.only_shows = self.only_shows and is_continuation or self.wanted == "zeigen"

    def text(self) -> str:
        """For Claude, with the task: what the program has certainly recognised in the sentence
        (toolbox.knowledge_text).
        """
        if self.wanted == "zeigen":
            return (
                "Zeigen oder tun: Er will es selbst tun. Nur zeigen, mit `fuehre`, vom "
                "jetzigen Bildschirm aus Schritt für Schritt; Klicken, Tippen und Öffnen "
                "sperrt das Programm in diesem Auftrag."
            )
        if self.wanted == "tun":
            return (
                "Zeigen oder tun: Er will, dass Sie es tun, nicht zeigen. Meint er, was Sie "
                "ihm eben zeigten, machen Sie genau dort weiter."
            )
        return ""

    def switch(self, who: str, text: str) -> None:
        """In the middle of a task: "Lass mich das machen, zeig nur" applies before the next action,
        "Nein, mach du das", before the first step is shown, with the next `fuehre`.
        """
        if who == "zeigen":
            self.only_shows = True
        else:
            self._inbox.put(("frage", text))
            self.only_shows = False
        self.wanted = who

    # -- from the ear -----------------------------------------------------------------------------
    def hear(self, text: str, is_direct: bool) -> bool:
        """A sentence of the user.

        is_direct: with the key, typed or with the wake word. True: it belongs to the guide and is
        dealt with.
        """
        if not self.is_on:
            return False
        word = guide_word(text, without_key=not is_direct)
        if not word and not is_direct:
            return False
        if word == "nochmal":
            self._say(self._sentence)
            self.send({"art": "fuehrung", "marke": self.mark, "puls": True})
        elif word and not self.is_waiting and word != "schluss":
            pass  # Claude is looking again anyway
        else:
            self._inbox.put((word or "frage", text))
        return True

    # -- a step -----------------------------------------------------------------------------------
    def show_step(
        self, sentence: str, shape: dict | None, wait_for: str = "klick", title: str = ""
    ) -> str:
        """Shows, speaks, waits.

        Returns what Claude has to know. shape: the spot in real pixels, None without a mark.
        """
        self.is_on = self.only_shows = True
        self.is_free = False
        self._step = {"satz": sentence.strip()[:300], "form": shape, "warte": wait_for}
        self._has_shown = False
        # the user asked something while Claude was thinking: that comes first
        if (said := self._said()) is not None:
            return self._answer(*said)
        world = self.marks.world
        box = box_of(shape) if shape else None
        self.mark = self.marks.put([shape], 900, guided=True)[0] if shape else ""
        if not shape:
            self.marks.clear("fluechtig")
        self._has_shown = True
        self.send({"art": "fuehrung", "marke": self.mark})
        if sentence.strip():
            self._sentence = sentence.strip()[:300]
            self._say(self._sentence)
        self.is_waiting = True
        try:
            outcome = self._wait(world, box, wait_for, title)
        finally:
            self.is_waiting = False
        if isinstance(outcome, tuple):
            return self._answer(*outcome)
        if outcome in ("geklickt", "getippt", "geschehen", "weiter"):
            self._patience, self._patience_until = AGAIN_S, 0.0
            self.send({"art": "getroffen", "id": self.mark})
            self._be_silent()  # the user knows already what to do
        if outcome == "zeit":
            self.finish()
            return TIME_UP
        return RESULTS[outcome] + LOOK_AGAIN

    def _wait(self, world: Any, box: Any, wait_for: str, title: str) -> Any:
        """Until the user has done or said something."""
        start = last_input = self.clock()
        inputs: Any = world.inputs() if world else None
        front = self._front(world)
        missed_at = other_since = typed_at = 0.0
        reminded = lost = False
        while True:
            if self.stop.is_set():
                raise GuideStopped
            if (said := self._said()) is not None:
                return said if said[0] in ("frage", "schluss") else said[0]
            now = self.clock()
            if now - start > LONGEST_WAIT_S:
                return "zeit"
            if world is not None:
                current, previous = world.inputs(), inputs
                inputs = current
                if current.clicks != previous.clicks:
                    last_input = now
                    if wait_for != "aenderung" and self._hits(current.clicked_at, box):
                        if wait_for == "klick":
                            self._pause(AFTER_CLICK_S)
                            return "geklickt"
                        missed_at = 0.0  # clicked into the field: typing comes next
                    elif typed_at:
                        return "getippt"  # typed first, then clicked elsewhere
                    else:
                        missed_at = now
                if current.keys != previous.keys:
                    last_input = now
                    typed_at = now if wait_for == "tippen" else 0.0
                if typed_at and (
                    current.finishing != previous.finishing or now - typed_at > TYPING_PAUSE_S
                ):
                    self._pause(0.3)
                    return "getippt"
                front_now = self._front(world)
                if (
                    title
                    and title.casefold() in f"{front_now[1]} {front_now[2]}".casefold()
                    and front_now != front
                ):
                    self._pause(0.3)
                    return "geklickt" if wait_for == "klick" else "geschehen"
                other_since = (other_since or now) if front_now != front else 0.0
                if (
                    other_since
                    and now - other_since > OTHER_WINDOW_S
                    and now - last_input > OTHER_WINDOW_S
                ):
                    return "geschehen" if wait_for == "aenderung" else "geaendert"
                if missed_at and now - missed_at > MISSED_S and now >= self._patience_until:
                    self._patience_until, self._patience = now + self._patience, 2 * self._patience
                    return "daneben"
            if self.mark and self.marks.shape(self.mark) is None:
                if lost:
                    return (
                        "verloren"
                        if self._front(world) == front
                        else "geschehen"
                        if wait_for == "aenderung"
                        else "geaendert"
                    )
                # a moment of rest before it looks again: usually something is just opening
                lost = True
                self._pause(0.8)
            if not reminded and now - last_input > REMIND_S:
                reminded = True
                self.send({"art": "fuehrung", "marke": self.mark, "puls": True})
            self.sleep(POLL_S)

    def _hits(self, place: Any, box: Any) -> bool:
        # where it is now: the window may have moved
        shape = self.marks.shape(self.mark) if self.mark else None
        area = box_of(shape) if shape else box
        if shape and shape["form"] == "pfeil":
            area = (
                shape["x2"] - 2 * MARGIN,
                shape["y2"] - 2 * MARGIN,
                shape["x2"] + 2 * MARGIN,
                shape["y2"] + 2 * MARGIN,
            )
        elif shape and shape["form"] == "unterstrich":
            area = (area[0], area[1] - 3 * MARGIN, area[2], area[3])
        return (
            area is not None
            and area[0] - MARGIN <= place[0] <= area[2] + MARGIN
            and area[1] - MARGIN <= place[1] <= area[3] + MARGIN
        )

    @staticmethod
    def _front(world: Any) -> tuple:
        if world is None:
            return (0, "", "")
        handle, title, process = world.front_identity()
        return handle, steady_title(title), process

    def _pause(self, seconds: float) -> None:
        end = self.clock() + seconds
        while self.clock() < end and not self.stop.is_set():
            self.sleep(POLL_S)

    def _said(self) -> Any:
        try:
            return self._inbox.get_nowait()
        except queue.Empty:
            return None

    def still_open(self) -> str:
        """Did the user ask something while Claude was about to finish?

        Then that first, otherwise the sentence would be silently lost.
        """
        said = self._said()
        text = self._answer(*said) if said is not None and said[0] == "frage" else ""
        self.handover = None  # the last step is done, there is nothing left to click
        return text

    def takes_over(self) -> str:
        """Claude understood the last sentence to mean that it should do it, and acts: the guide is
        over. Not "" if the user has said something else in the meantime: that comes first.
        """
        if (said := self._said()) is not None:
            text, self.handover = self._answer(*said), None
            return text
        self.only_shows, self.is_free, self.wanted = False, False, "tun"
        self.finish()
        return ""

    def _answer(self, word: str, text: str) -> str:
        if word == "schluss":
            self.is_free = False
            self.finish()
            return ENDED
        if word != "frage":
            return RESULTS[word] + LOOK_AGAIN
        if should_do_it(text):
            # where it is now: the window may have moved or the spot may be gone
            shape = self.marks.shape(self.mark) if self._has_shown else self._step["form"]
            self.handover = {**self._step, "form": shape, "text": text.strip()[:400]}
            self.only_shows, self.wanted = False, "tun"
            self.finish()
            return (
                f'Der Nutzer sagt: "{self.handover["text"]}". Er will, dass Sie ab hier alles '
                f"selbst tun. Die Führung ist zu Ende, kein `fuehre` mehr. Beginnen Sie genau bei "
                f"dem Schritt, "
                f'den Sie eben zeigten ("{self._step["satz"]}"), nicht von vorn.'
            )
        self.is_free = True
        return (
            f'Der Nutzer sagt: "{text.strip()[:400]}". Will er, dass Sie es tun, in welchen '
            f"Worten auch immer, tun Sie es ab diesem Schritt. Sonst antworten Sie darauf im satz "
            f"des nächsten `fuehre` "
            "(dieselbe Stelle oder eine bessere) und klicken nichts."
        )

    def _say(self, sentence: str) -> None:
        if sentence:
            self._be_silent()
            self.send({"art": "sage", "text": sentence, "haelt": True})
            self.voice.say(sentence)

    def _be_silent(self) -> None:
        speaking = getattr(self.voice, "speaking", None)
        if speaking is not None and speaking.is_set():
            self.voice.silence()

    # -- the end ----------------------------------------------------------------------------------
    def finish_well(self) -> None:
        """Done: the mark becomes a small tick, then everything is gone."""
        self.send({"art": "haken", "id": self.mark})
        self.mark, self.is_on, self.is_free = "", False, False
        self.marks.forget_passing()
        self._clear()

    def finish(self) -> None:
        """Over without a tick: the task has ended, the user said to stop, nothing happened."""
        if not self.is_on:
            return
        self.is_on = False
        self.send({"art": "fuehrung", "marke": ""})
        if self.mark:
            self.marks.take_away([self.mark])
        self.mark = ""
        self._clear()

    def _clear(self) -> None:
        self._sentence, self._patience, self._patience_until = "", AGAIN_S, 0.0
        while self._said() is not None:
            pass


_OTHER_CLICK = re.compile(
    r"doppel|rechtsklick|rechte\w*\s+(?:maustaste|klick)|ziehe?n?\b|double|right[\s-]?click|drag|"
    r"gedrückt halten|hold",
    re.I,
)


def take_over(tools: Any, message: str) -> str:
    """ "Nein, mach du das": the program does the step that is marked at once, without asking
    Claude, and Claude goes on from the new image. Only an ordinary click on a circled spot; with
    everything else Claude starts exactly there. It goes through the gatekeeper like every click and
    gets its card. tools: the tools.
    """
    from ..tools.errors import WrongInput

    handover, tools.guide.handover = tools.guide.handover, None
    if handover is None:
        return message
    tools.hear(handover["text"], belongs=True)
    shape = handover["form"]
    if (
        handover["warte"] != "klick"
        or shape is None
        or shape.get("form") not in ("kreis", "rahmen")
        or _OTHER_CLICK.search(handover["satz"])
    ):
        return message
    left, top, right, bottom = box_of(shape)
    try:
        tools._wait_for_mouse()
        result = tools._click(
            "left_click", round((left + right) / 2), round((top + bottom) / 2), "", {}
        )[0]
    except (WrongInput, OSError) as error:
        return f"{message} Das Programm wollte dort gleich selbst klicken, das ging nicht: {error}"
    tools._remember_done("left_click", {}, result)
    return (
        f'Der Nutzer sagt: "{handover["text"]}". Er will, dass Sie ab hier alles selbst tun. Die '
        f"Führung ist zu Ende, kein `fuehre` mehr. Den Schritt, den Sie eben zeigten "
        f'("{handover["satz"]}"), hat das Programm '
        f"schon getan ({result}). Machen Sie im neuen Bild mit dem nächsten weiter, nichts von "
        f"vorn."
    )
