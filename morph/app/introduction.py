"""The first start as a conversation: Morph introduces itself and shows the user in under three
minutes what they need to know. Every step is something to do, not to read: hold the key, give it
a name and call it, listen to voices, stop it in the middle of counting, say no to a practice
card.

- The conversation is in charge. The page (web/app/einrichten.js) shows exactly its current step,
  and every click there has the same effect as the spoken sentence: "Weiter", "Zurück",
  "Überspringen", "Später" and the answer itself. Both go through the same functions here.
- They never drift apart: every state has a number (revision), the page returns it with every click,
  and whatever belongs to an older state is ignored. If the window is closed or the page does not
  load, the conversation continues by voice alone.
- Without a microphone it says what is wrong, and the rest is done with the mouse.
- New users first see the three steps in the app (first_try.py) and are then offered this
  conversation. Without a window it starts right at the first start. Existing users are asked once.
  To repeat it: "Richte dich neu ein".
- If the connection to Claude is missing, the question "Womit soll ich denken?" is part of it. A key
  is never entered on the page; the app opens a dialog of its own.

There are exactly two doors to the window: page_messages() is everything the page has to show,
from_app() takes everything it returns. Nothing in here knows about windows.

A thread looks ten times a second (_tick): is the key pressed? Is the voice silent, so that it can
go on?
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import re
import threading
import time
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, ClassVar

from ..audio import language_choice, voices
from ..common import configuration as config
from ..common import naming, texts
from ..common.texts import T
from ..language.understanding import is_yes_to_offer, norm, only_acknowledges, without_wake_word
from . import app_link

# the page has a view for each of them (einrichten.js STEPS)
STEPS = ("hallo", "name", "anrede", "stimme", "aussehen", "denken", "auftrag", "anhalten", "nie")
END = "-"  # after the last step
# their former names, for anyone who turned Morph off halfway through
FORMER_STEPS = {"sprechen": "hallo", "halt": "anhalten", "grenzen": "nie", "fertig": "nie"}
TICK_S = 0.1
LISTEN_S = 30.0  # how long it listens after a question, without key and name
NO_KEY_S = 20.0  # if the key has not been pressed for this long, say that it cannot be seen
NO_SENTENCE_S = 6.0  # released, and no sentence for this long: it heard something, but no words
REPEAT_S = 8.0  # the same problem is only mentioned again after this many seconds
# another key: how long to look for it, how long it has to be held
CHOOSE_KEY_S, HOLD_KEY_S = 15.0, 1.5
CALL_S = 20.0  # how long it waits for its new name
QUIET_S = 0.6  # how long it has to be quiet before it goes on by itself
READ_CHARS_PER_S = 16  # without a voice the sentence is only shown: characters read per second
COUNT_S = 1.6  # without a voice: how long each row of numbers is shown
# how long the window has to be gone before it goes on alone: after a reload the page reports again
# right away
WINDOW_GONE_S = 1.5
# the window is closed and there is no answer for this long: the user does not want to do this now
ALONE_S = 60.0
END_NOTICE_S = 3.0  # how long the page is still told that it is over
KEY_CHECK_S = 1.0  # how often to check whether the key is in the keyring now

OTHER_VOICES = re.compile(
    r"^(?:(?:ja|okay|ok|gern|gerne|bitte|yes|sure|lieber|doch|mal|noch)\s+)*(?:(?:die\s+|"
    r"eine\s+)?ander[es]\w*|lieber\s+anders|(?:eine\s+)?andere(?:\s+stimme)?|(?:lass|lass\s+mich|"
    r"spiel|zeig)\b.*\b(?:hören|andere\w*|stimmen|vor)|something\s+else|another(?:\s+one|"
    r"\s+voice)?|other\s+voices?|a\s+different\s+one|different|let\s+me\s+hear.*)"
    # answers to "Oder lieber anders?"
    r"(?:\s+(?:bitte|gern|gerne|please))*$|^(?:ja|ja bitte|ja gern|ja gerne|yes|yes please|sure)$"
)
WAYS = (
    (re.compile(r"\b(?:api|guthaben|schlüssel|credits?|key)\b"), "api"),
    (
        re.compile(
            r"\b(?:lokal\w*|ollama|(?:diesem|meinem|dem)\s+(?:pc|computer|rechner)|(?:this|"
            r"my)\s+(?:pc|computer)|local(?:ly)?|offline)\b"
        ),
        "lokal",
    ),
    # answers to "Womit soll ich denken?"
    (re.compile(r"\b(?:\w*abo|abonnement|claude|subscription)\b"), "abo"),
)
NEXT = frozenset(
    "weiter|ok weiter|okay weiter|ja weiter|gut weiter|und weiter|nächster schritt|"
    "der nächste schritt|next|next step|continue|go on|passt|passt so|das passt|gut so|so ist gut|"
    "ja so|gefällt mir|mir gefällt es|perfekt|perfekt so|like this|that s good|keep going".split(
        "|"
    )
)
GO = frozenset(
    "ja|ja los|los|los geht s|los gehts|ja gern|ja gerne|gern|gerne|okay|ok|ja bitte|ja klar|klar|"
    "leg los|auf geht s|yes|yes please|sure|let s go|go|go ahead|ready|start".split("|")
)
BACK = frozenset(
    "zurück|geh zurück|einen schritt zurück|ein schritt zurück|noch mal zurück|nochmal zurück|"
    "vorheriger schritt|back|go back|one step back|previous step".split("|")
)
SKIP = frozenset(
    "überspringen|überspring das|überspringe das|überspring|das überspringen|überspringen bitte|"
    "lass das aus|das lassen wir aus|weglassen|skip|skip it|skip this|skip that".split("|")
)
LATER = frozenset(
    "später|jetzt nicht|nicht jetzt|ein andermal|abbrechen|brich ab|einrichtung abbrechen|"
    "einrichtung beenden|hör auf damit|lass es|lass gut sein|keine zeit|later|not now|maybe later|"
    "cancel|cancel setup|stop the setup".split("|")
)
AGAIN = frozenset(
    "nochmal|nochmals|noch mal|noch einmal|wie bitte|wie|wie jetzt|wie nochmal|hä|was|"
    "was meinst du|bitte|wiederhol das|wiederhole das|sag das nochmal|again|once more|repeat|"
    "repeat that|pardon|say that again".split("|")
)
SKIP_ALL = re.compile(
    r"^(?:(?:nein|nee|ne|no|nö|ach|danke)\s+)*(?:(?:das\s+)?(?:alles|ganze)\s+(?:überspringen|"
    r"weglassen|auslassen)|überspringe?\s+(?:alles|das\s+(?:ganze|alles))|skip\s+(?:all|"
    r"everything|all\s+of\s+it|the\s+(?:setup|intro))|(?:ich\s+(?:hab|"
    r"habe)\s+)?kein(?:e)?\s+(?:bock|lust|zeit)|"
    r"(?:ich\s+)?kenne?\s+(?:dich|das)(?:\s+(?:ja|doch|schon|bereits|alles))+|(?:dich|"
    r"das)\s+kenne?\s+ich(?:\s+(?:ja|doch|schon|bereits|alles))*|"
    r"(?:das\s+)?brauche?\s+ich\s+nicht|(?:ist\s+)?nicht\s+nötig|später|jetzt\s+nicht|"
    r"nicht\s+jetzt|ein\s+andermal|(?:maybe\s+)?later|not\s+now|"
    # in every step: skip all of it, not just this one
    r"i\s+(?:already\s+)?know\s+you(?:\s+already)?|no\s+need)$"
)
NO = frozenset("nein|nein danke|nee|ne|no|no thanks|nope|lieber nicht".split("|"))
KEEP = re.compile(
    r"^(?:(?:nein|no)\s+)?(?:bleibe?|behalte?|lass|stay|keep|stick)\b.*$|^(?:(?:nein|no|einfach|"
    r"just)\s+)*(?:so\s+lassen|(?:so\s+)?wie\s+(?:bisher|jetzt|vorher|immer)|as\s+(?:before|"
    r"it\s+is)|"
    r"(?:der|den|dem)(?:selben?|\s+(?:gleichen?|alten?|jetzigen?|normalen?))|normal|standard|"
    r"ist\s+(?:mir\s+)?egal|(?:mir\s+)?egal|der\s+(?:ist\s+gut|passt|gefällt\s+mir)|the\s+(?:same|"
    r"old)(?:\s+one)?|default|same|whatever|(?:i\s+)?don\s?t\s+care)$"
)
SUGGESTION_PREFIX = re.compile(
    r"^(?:(?:vielleicht|wie\s+wäre\s+es\s+mit|wie\s+wär\s?'?s\s+mit|sagen\s+wir|also|dann|hm+|ja|"
    r"nein|lieber|doch|nimm|nehmen\s+wir|ich\s+nehme|how\s+about|what\s+about|maybe|"
    r"let'?s\s+(?:say|go\s+with|take)|then|well|rather)[\s,]+)+",
    re.I,
)
TONES = {
    **dict.fromkeys(("hell", "light", "weiss", "white", "heller", "lighter"), "hell"),
    **dict.fromkeys(("dunkel", "dark", "schwarz", "black", "dunkler", "darker"), "dunkel"),
    **dict.fromkeys(
        ("klassisch", "klassische", "classic", "handschrift", "hand", "kreide", "chalk"),
        "klassisch",
    ),
}
_TONE_FILLERS = frozenset(
    """
        die tafel das den der ist gut good is besser gefällt mir nimm nehme ich ja doch lieber
        wieder bitte wie von mit mach the board make it take i like better please rather by as if
        """.split()
)
_I_AM = re.compile(
    r"^(?:(?:ja|hallo|hi|hello|also|well)[\s,]+)*(?:ich\s+bin\s+(?:der\s+|die\s+)?|i'?\s?a?m\s+|"
    r"it'?s\s+|sag\s+einfach\s+|einfach\s+|just\s+)?",
    re.I,
)
_ADDRESS_FORM = re.compile(
    r"[\s,]*(?:\b(?:und|and|aber|gern|gerne|bitte|lieber|ruhig|sag|sagen\s+wir|wir\s+sind|per|mit|"
    r"dazu)\b[\s,]*)*\b(?P<f>du|duzen|sie|siezen)\b[\s,.!?]*(?:bitte|gern|gerne|reicht|passt|"
    r"ist\s+(?:gut|okay|ok))?[\s.!?]*$",
    re.I,
)
_POLITE_WORDS = frozenset(
    """
        ja gern gerne bitte yes please danke hallo hi hey hello guten tag morgen abend salü grüezi
        hoi moin freut mich
        """.split()
)


def change_talk_key(morph: Any, key: str) -> None:
    """Another push-to-talk key without a restart: everyone who reads it holds the same object
    (windows.TalkKey).
    """
    from ..desktop import windows

    morph.config["tasten"]["sprechen"] = key
    morph.talk_key.name = key
    hand: Any = getattr(morph, "hand", None)
    if hasattr(hand, "forbidden"):  # Claude never presses these two
        hand.talk_key_name, hand.forbidden = (
            key,
            {windows.POLL_CODES[key], windows.POLL_CODES[morph.config["tasten"]["stopp"]]},
        )
    config.save_value(config.ROOT / "einstellungen.toml", "tasten", "sprechen", key)
    morph.log.write("einstellung", art="taste", wert=key)


def has_talked_before(data_folder: Path) -> bool:
    """Has anyone ever talked to Morph on this PC? Then they know it and are asked once at most."""
    for path in sorted(data_folder.glob("protokoll-*.jsonl"), reverse=True):
        try:
            with path.open(encoding="utf-8", errors="replace") as stream:
                if any('"ereignis": "satz"' in line for line in stream):
                    return True
        except OSError:
            return True  # when in doubt, do not bother anyone
    return False


class Introduction:
    def __init__(
        self,
        morph: Any,
        file: Path | None = None,
        report: Callable[[dict], object] | None = None,
        clock: Callable[[], float] = time.monotonic,
        uses_thread: bool = True,
    ) -> None:
        """report(state): on every change; by default page_messages() goes to the app.

        uses_thread: off in the tests, which call tick() themselves.
        """
        self.d, self.file, self.clock, self._uses_thread = morph, file, clock, uses_thread
        self.report = report or (
            lambda state: app_link.send(
                "einrichten", {"laeuft": bool(state), "nachrichten": self.page_messages()}
            )
        )
        self.step = ""  # empty: not running
        self.began_at = -1e9  # time.monotonic(): what was said before that is no answer in it
        self.steps: tuple[str, ...] = STEPS  # the steps that occur this time
        # only one question ("Womit soll ich denken?"), not the whole introduction
        self.is_single_question = False
        # reason: what is wrong here ("stumm", "kein_mikrofon" ...)
        self.phase = self.text = self.heard = self.reason = ""
        # its last answer where the page should show the exact words (an objection, a problem);
        # empty: the page's own words are enough
        self.shown_sentence = ""
        self.state = "wartet"  # wartet, hoert (recording), gut, problem
        # the number of this state: a click that belongs to an older one is ignored
        self.revision = 0
        # True: the page shows the step. False: the user closed the window or is elsewhere in it.
        # None: it has never reported
        self.is_window_open: bool | None = None
        self.suggested_name = ""  # a problematic name, waiting for "Trotzdem"
        self.how = ""  # how the user just stopped it: esc, pause, sag, knopf
        # which AI to use: what is being set up, and what is missing for it
        self.chosen_way, self.missing_details = "", ""
        # (earliest time, action): runs as soon as the voice is silent and nothing is going on
        self._then: tuple[float, Callable[[], object]] | None = None
        self._listening_until = self._since = self._key_released_at = self._window_gone_since = (
            self._key_checked_at
        ) = 0.0
        self._ended_at = -1e9
        # _is_command: the current sentence means something by itself
        self._was_key_down = self._old_press = self._was_said = self._is_command = False
        # the key was not shown yet because the speech recognition was loading; afterwards it
        # continues there
        self._owes_key_step, self._return_to = False, ""
        self._has_greeted, self._prefix = False, ""  # _prefix: comes before the next sentence
        self._voices: list | None = None  # the voices to choose from; None: not looked up yet
        self._playing = self._last_played = 0  # which of them is playing now, from 1
        self._has_drawn = False
        self._name_ideas: tuple = (None, ())
        # the last task failed because Claude Code is not signed in; or brought the very first
        # answer; already told where the pictures go
        self._signed_out = self._just_connected = self._told_about_pictures = False
        # the first task worked without Claude, and it already asked for one that needs Claude
        self._asked_for_another = False
        self._counted = self._run_number = 0
        self._held_since: dict[str, float] = {}
        self._stuck_keys: set[str] = set()
        self._old_name = ""
        self._lock = threading.RLock()
        self._last: dict | None = None

    # -- start and end ----------------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return bool(self.step)

    @property
    def counting(self) -> bool:
        """Is it counting so that the user can practise stopping it?"""
        return self.step == "anhalten" and self.phase == "zaehlt"

    def _read(self) -> dict:
        try:
            return dict(json.loads(self.file.read_text(encoding="utf-8"))) if self.file else {}
        except (OSError, ValueError, TypeError):
            return {}

    def _save(self, **changes: object) -> None:
        if self.file is None or self.is_single_question and "verbunden" not in changes:
            return
        # then it is offered again
        with contextlib.suppress(OSError):
            self.file.write_text(
                json.dumps(
                    {
                        key: value
                        for key, value in (self._read() | changes).items()
                        if value is not None
                    }
                ),
                encoding="utf-8",
            )

    def at_startup(self) -> bool:
        """At the very beginning, before the speech recognition is loaded (which takes minutes the
        first time): new users get to know Morph meanwhile. Whoever knows it is only asked which
        AI to use, if that is missing. True: it is running.
        """
        saved = self._read()
        if (
            saved.get("fertig")
            or saved.get("spaeter")
            or saved.get("angeboten")
            or self.file is None
            or not saved.get("bis")
            and has_talked_before(self.file.parent)
        ):
            return self.ask_for_way()
        self.start(saved.get("bis", ""))
        return True

    def ask_for_way(self, prefix: str = "") -> bool:
        """Claude is needed and the connection is missing: ask right here.

        False: there is a connection. prefix: why it asks.
        """
        if not getattr(self.d, "missing_connection", None):
            return False
        with self._lock:
            self._prefix = prefix
            if not self.is_running:
                self.start("denken", is_single_question=True)
            elif self.step == "denken":
                if not self.phase:
                    self._ask_again()
            # before that, the question is still to come anyway: only say why it does not work and
            # go on asking here
            elif "denken" in self.steps and STEPS.index(self.step) > STEPS.index("denken"):
                self._leave()
                self.step = "denken"
                self._enter()
        return True

    def offer_when_ready(self) -> None:
        """Morph is ready.

        Whoever knows it already is asked exactly once; in video mode only at the next start,
        because nothing can be heard there.
        """
        self.ready()
        if self.is_running:
            return
        saved, morph = self._read(), self.d
        if (
            self.file is None
            or saved.get("fertig")
            or saved.get("spaeter")
            or saved.get("angeboten")
            or getattr(morph.voice, "muted", False)
        ):
            return
        self._save(angeboten=self._today())
        morph.log.write("kennenlernen", was="angeboten")
        morph.everyday._offer(
            "Set yourself up again" if texts.current_language() == "en" else "Richte dich neu ein",
            T("kennen.angebot"),
            level="",
        )

    @staticmethod
    def _today() -> str:
        return dt.date.today().isoformat()

    def start(self, first_step: str = "", is_single_question: bool = False) -> None:
        with self._lock:
            if self.is_running:
                self._leave()
            self._run_number += 1
            (
                self._owes_key_step,
                self._return_to,
                self._has_greeted,
                self._voices,
                self.is_single_question,
            ) = False, "", False, None, is_single_question
            self._just_connected = self._told_about_pictures = self._asked_for_another = False
            # explicitly requested: then the window opens again too
            if self.is_window_open is False:
                self.is_window_open = None
            self.steps = (
                ("denken",)
                if is_single_question
                else tuple(step for step in STEPS if step != "denken" or self._lacks_claude())
            )
            self._save(fertig=None, spaeter=None)
            first_step = FORMER_STEPS.get(first_step, first_step)
            first_step = (
                "auftrag" if first_step == "denken" and first_step not in self.steps else first_step
            )
            self.step = first_step if first_step in self.steps else self.steps[0]
            self.began_at = time.monotonic()
            self.d.log.write("kennenlernen", was="start", schritt=self.step)
            self._enter()
            if self._uses_thread:
                threading.Thread(
                    target=self._loop, args=(self._run_number,), daemon=True, name="kennenlernen"
                ).start()

    def _finish(self, outcome: str) -> None:
        """outcome: "fertig" or "spaeter"."""
        self.d.log.write("kennenlernen", was=outcome, schritt=self.step)
        self._leave()
        self.step, self._then, self._listening_until, self._window_gone_since = "", None, 0.0, 0.0
        self._ended_at = self.clock()
        self.revision += 1
        self._save(bis=None, **{outcome: self._today()})
        self._show()

    # -- what it says and shows -------------------------------------------------------------------
    def _own_name(self) -> str:
        return str(self.d.wake_name())

    def _key_name(self, which: str = "sprechen") -> str:
        """ "die rechte Umschalttaste", "die Pause-Taste", "the F8 key": the way one would look for
        it.
        """
        name = texts.key_name(self.d.config["tasten"][which])
        return (
            name
            if re.search(r"taste$|key$", name)
            else name + (" key" if texts.current_language() == "en" else "-Taste")
        )

    def _say(
        self,
        text: str,
        expects_answer: bool = True,
        then: Callable[[], object] | None = None,
        show_on_page: bool = False,
    ) -> None:
        """Speaks and shows.

        expects_answer: listens for a while without the key afterwards. then: what happens once it
        has finished speaking. show_on_page: the page shows the exact words.
        """
        self.shown_sentence, self.text, self._prefix = (
            text if show_on_page else "",
            (text := f"{self._prefix} {text}".strip()),
            "",
        )
        self._show()
        self.d.reply(text)
        self._since = self.clock()
        self._listening_until = self._since + LISTEN_S if expects_answer else 0.0
        self._then = (
            (
                self._since
                + (QUIET_S if self._has_voice() else max(QUIET_S, len(text) / READ_CHARS_PER_S)),
                then,
            )
            if then
            else None
        )

    def _sentence(self, key: str, **values: Any) -> str:
        """The sentence for this key; if it cannot hear, the version that says "click" instead of
        "say".
        """
        click_key = f"kennen.{key}_klick"
        return T(
            click_key if not self._can_hear() and click_key in texts.TEXTS else f"kennen.{key}",
            **values,
        )

    def _has_voice(self) -> bool:
        voice = self.d.voice
        return not getattr(voice, "muted", False) and bool(getattr(voice, "is_on", True))

    def _can_hear(self) -> bool:
        return getattr(self.d, "ear", None) is not None and self.reason not in (
            "kein_mikrofon",
            "gesperrt",
            "laedt",
        )

    def _set_phase(self, phase: str) -> None:
        """There is something else to do here now: an earlier click no longer counts."""
        if phase != self.phase:
            self.phase = phase
            self.revision += 1

    def page_state(self) -> dict:
        """The state for the page, without its texts, which are in web/app/texte.js. {}: not
        running.

        schritt, schritte, rest (how many are left after it), erster (nothing before it), gang
        (returned with every click), phase (what is going on here), stand (wartet, hoert, gut,
        problem), grund (what is wrong), satz (its last answer, to show), gehoert (its last sentence
        heard), taste (the key is down), hoert (it can listen), haltung (of the figure), wahl: [{id,
        name, gewaehlt, ...}], wert (contents of the field), wie (how it was stopped), mehr (what is
        missing for the setup, in words), wieder (the key comes later), bilder (are pictures of the
        screen sent to Anthropic for a task? "ja", "frueh": already while speaking, there is a
        switch for that, or empty), werte (the settings that determine words and colours of the
        page, in its notation, so that it changes in the same moment).
        """
        if not self.is_running:
            return {}
        with texts.in_language(texts.base_language()):
            return self._page_state()

    def _page_state(self) -> dict:
        step, is_down, config_ = self.step, self._is_talk_key_down(), self.d.config
        worthwhile = [
            step_name
            for step_name in self.steps
            if step_name == step
            or step_name == self._return_to
            or self._is_worthwhile(step_name, may_look=False)
        ]
        rest = (
            0
            if self._return_to == END
            else len(worthwhile) - 1 - worthwhile.index(self._return_to or step)
        )
        return {
            "schritt": step,
            "schritte": worthwhile,
            "rest": rest,
            "erster": worthwhile[0] == step,
            "gang": self.revision,
            "phase": self.phase,
            "stand": self.state,
            "grund": self.reason,
            "satz": self.shown_sentence,
            "gehoert": self.heard,
            "taste": is_down,
            "hoert": self._can_hear(),
            "haltung": self._pose(is_down),
            "wahl": self._choices(),
            "wert": self._field_value(),
            "wie": self.how,
            "mehr": self.missing_details,
            "bilder": self._picture_use(),
            "wieder": self._has_greeted and bool(self._return_to),
            "werte": {
                "name": self._own_name(),
                "nutzer": naming.user_name(config_.values),
                "anrede": "du" if naming.says_du(config_.values) else "sie",
                "sprache": texts.base_language(),
                "buehne.aussehen": config.appearance(config_),
                "buehne.skin": config.skin(config_)["wer"],
                "aurora.look": config.skin(config_)["look"],
                "tasten.sprechen": config_["tasten"]["sprechen"],
                "gehirn.vorausdenken": config_["gehirn"].get("vorausdenken", True) is not False,
            },
        }

    def _is_talk_key_down(self) -> bool:
        talk_key = getattr(self.d, "talk_key", None)
        return bool(talk_key is not None and talk_key())

    def _pose(self, is_down: bool) -> str:
        morph = self.d
        if self.step == "anhalten" and self.state == "gut":
            return "gestoppt"
        if is_down and self._can_hear():
            return "hoert"
        if morph.voice.speaking.is_set():
            return "spricht"
        if morph.is_busy() or self.counting or self.phase == "prueft":
            return "denkt"
        return "hoert" if self.phase == "rufen" else "ruht"

    def _choices(self) -> list[dict]:
        morph, step = self.d, self.step

        def choice(id_: object, name: str = "", is_chosen: bool = False, **more: object) -> dict:
            return {"id": str(id_), "name": name, "gewaehlt": is_chosen, **more}

        if step == "name" and self.phase != "rufen":
            own_name = self._own_name()
            anyway_choice = (
                [
                    choice(
                        "!" + self.suggested_name,
                        T("kennen.wahl.trotzdem", name=self.suggested_name),
                    )
                ]
                if self.suggested_name
                else []
            )
            return [
                choice(own_name, own_name, not self.suggested_name),
                *(choice(name, name) for name in self._names()),
                *anyway_choice,
            ]
        if step == "anrede" and texts.base_language() == "de":
            says_du = naming.says_du(morph.config.values)
            return [choice("sie", "", not says_du), choice("du", "", says_du)]
        if step == "stimme":
            current = self._current_voice()
            return [
                choice(
                    i,
                    item.label(),
                    item.identifier == current,
                    art=item.kind,
                    spielt=i == self._playing,
                )
                for i, item in enumerate(self._voices or (), 1)
            ]
        if step == "aussehen":
            current = config.appearance(morph.config)
            return [choice(look, "", look == current) for look in config.APPEARANCES]
        if step == "denken":
            return [choice(item, "", item == self.chosen_way) for item in ("abo", "api", "lokal")]
        if step == "auftrag":
            return [choice(i, item) for i, item in enumerate(self._examples(), 1)]
        return []

    def _names(self) -> tuple[str, ...]:
        """Suggestions for its name.

        Cached: checking them takes many times longer than the rest of the state, which is built ten
        times a second.
        """
        config_ = self.d.config
        basis = (
            self.suggested_name,
            naming.user_name(config_.values),
            tuple(config_["ohr"]["weckwoerter"]),
        )
        if self._name_ideas[0] != basis:
            self._name_ideas = (
                basis,
                naming.better(self.suggested_name, basis[1], config_["ohr"]["weckwoerter"]),
            )
        ideas: tuple[str, ...] = self._name_ideas[1]
        return ideas

    def _field_value(self) -> str:
        return (
            self._own_name()
            if self.step == "name"
            else naming.user_name(self.d.config.values)
            if self.step == "anrede"
            else ""
        )

    def page_messages(self) -> list[dict]:
        """Everything the app window has to show now, as messages of the page (window.nachricht).

        Can be called at any time, meant for every change (report): it is always the whole state in
        one piece. Empty: nothing to show, also if the user closed the window during the
        conversation or is elsewhere in it, so that it does not call them back. "einrichten" without
        a step: it is over.
        """
        with self._lock:
            if not self.is_running:
                return (
                    [{"art": "einrichten", "schritt": ""}]
                    if self.clock() - self._ended_at < END_NOTICE_S
                    else []
                )
            if self.is_window_open is False:
                return []
            return [{"art": "einrichten", **self.page_state()}]

    def _show(self) -> None:
        state = self.page_state()
        if state != self._last:
            self._last = state
            try:
                self.report(state)
            except Exception as error:  # without the window it continues by voice
                self.d.log.write("fehler_kennenlernen", grund=repr(error)[:200])

    # -- from step to step ------------------------------------------------------------------------
    def _enter(self) -> None:
        self.phase = self.heard = self.suggested_name = self.shown_sentence = self.how = (
            self.chosen_way
        ) = self.missing_details = ""
        self.revision += 1
        self.state, self._was_said, self._then = "wartet", False, None
        if self.step != self.steps[0]:
            self._save(bis=self.step)
        self.ENTER[self.step](self)
        self._show()

    def _leave(self) -> None:
        morph = self.d
        morph.voice.silence()
        if self.step == "stimme" and self._last_played:
            self._playing = self._last_played = 0
            morph.voice.voice_changed()  # frees the memory of whatever was only loaded for playing
        elif self.step == "aussehen" and self._has_drawn:
            self._has_drawn = False
            morph.tools.wipe_everything()
        elif self.step == "nie" and self.phase == "karte":
            self.phase = ""  # it closes in a moment, and that is not an answer
            morph.card_mail.put(("nein", True, 0.0))

    def _is_worthwhile(self, step: str, may_look: bool = True) -> bool:
        """Is there anything to choose here?

        With only one voice the question is dropped. may_look: ask Windows about it, which takes a
        moment.
        """
        if step == "denken":  # connected: no question any more, not even when going back
            return self._lacks_claude()
        if step != "stimme":
            return True
        if not self._has_voice():
            return False
        if self._voices is None and may_look:
            self._find_voices()
        return self._voices is None or len(self._voices) > 1

    def _find_voices(self) -> None:
        language = texts.base_language()
        found = voices.to_play(voices.available(self.d.voice, language))
        if self._voices is None and language == texts.base_language():
            self._voices = found

    def _go(self, direction: int) -> None:
        i = self.steps.index(self.step) + direction
        while 0 <= i < len(self.steps) and not self._is_worthwhile(self.steps[i]):
            i += direction
        target = self.steps[max(i, 0)] if i < len(self.steps) else END
        if self.step == "hallo":
            self._owes_key_step = direction > 0 and not self._can_hear()
            target, self._return_to = (
                self._return_to if self._return_to and direction > 0 else target,
                "",
            )
        # now it hears: first the key, then continue there
        elif direction > 0 and self._owes_key_step and self._can_hear():
            target, self._return_to, self._owes_key_step = "hallo", target, False
        if target == END:
            self._complete()
            return
        self._leave()
        self.step = target
        self._enter()

    def _go_on(self) -> None:
        self._go(1)

    def _complete(self) -> None:
        is_single_question, morph = self.is_single_question, self.d
        self._finish("fertig")
        if not is_single_question:
            self.text = T(
                "kennen.fertig"
                if self._can_hear() and morph._ear_should_listen()
                else "kennen.fertig_taste",
                ich=self._own_name(),
                taste=self._key_name(),
            )
            morph.reply(self.text)

    def _succeed(self, text: str = "", show_on_page: bool = False) -> None:
        """Done: say so briefly and go on by itself."""
        self.state = "gut"
        if text:
            self._say(text, expects_answer=False, then=self._go_on, show_on_page=show_on_page)
        else:
            self._go_on()

    def _ask_again(self) -> None:
        self.state = "wartet"
        self.ENTER[self.step](self)

    # -- 1. hold the key and speak ----------------------------------------------------------------
    def _enter_hello(self) -> None:
        morph = self.d
        if getattr(morph, "typed_only", False):  # started without any microphone
            self._go_on()
            return
        # is the key still held from before? Then releasing it is not an attempt
        self._was_key_down = self._old_press = bool(morph.talk_key())
        self._key_released_at, self._was_said = 0.0, False
        self._set_phase("")
        prefix = (
            T("kennen.hallo.gruss", ich=self._own_name())
            if not self._has_greeted
            else T("kennen.hallo.jetzt")
            if self._can_hear() and self._return_to
            else ""
        )
        self._prefix, self._has_greeted = f"{self._prefix} {prefix}".strip(), True
        if self.reason in ("kein_mikrofon", "gesperrt"):
            self._report_problem(self.reason)
        # meanwhile the rest is done with the mouse; once it hears, the key gets its turn (ready,
        # _go)
        elif getattr(morph, "ear", None) is None or self.reason == "laedt":
            self.reason = "laedt"
            self._say(T("kennen.hallo.laedt"), expects_answer=False)
        else:
            self.reason = ""
            self._say(T("kennen.hallo.satz", taste=self._key_name()))

    def _report_problem(self, reason: str) -> None:
        """Something does not work, and it says why."""
        self.reason, self.state, self._was_said = reason, "problem", True
        device = ""
        if reason == "stumm":
            try:
                device = f"«{self.d.ear.device_name()}»"
            except Exception:
                device = ""
        self.d.log.write("kennenlernen", was="klemmt", grund=reason)
        self._say(
            re.sub(
                r"\s+(?=[,.])",
                "",
                T(f"kennen.hallo.{reason}", taste=self._key_name(), geraet=device),
            ),
            expects_answer=False,
            show_on_page=True,
        )

    def _tick_hello(self, now: float) -> None:
        morph = self.d
        if self.phase == "taste":
            self._search_key(now)
            return
        if self.state == "gut" or not self._can_hear():
            return
        is_down = bool(morph.talk_key())
        if is_down and not self._was_key_down:
            self.state, self._key_released_at = "hoert", 0.0
        elif self._was_key_down and not is_down:
            self.state, self._key_released_at, self._old_press = (
                "wartet",
                0.0 if self._old_press else now,
                False,
            )
        self._was_key_down = is_down
        recognising = getattr(morph.ear, "recognising_key", None)
        if (
            self._key_released_at
            and now - self._key_released_at > NO_SENTENCE_S
            and not (recognising is not None and recognising.is_set())
        ):
            self._key_released_at = 0.0
            if self.reason not in ("stumm", "undeutlich") or now - self._since > REPEAT_S:
                self._report_problem("undeutlich")
        elif (
            not is_down
            and not self._key_released_at
            and not self._was_said
            and now - self._since > NO_KEY_S
        ):
            self._report_problem("keine_taste")

    def _is_pressed(self, key: str) -> bool:
        return bool(self.d.windows.is_pressed(key))

    def _choose_other_key(self) -> None:
        from ..desktop.windows import TALK_KEYS

        self._held_since, self.state, self.reason = (
            {},
            "wartet",
            self.reason if self.reason in ("kein_mikrofon", "gesperrt", "laedt") else "",
        )
        self._set_phase("taste")
        # whatever is already down is stuck and does not count
        self._stuck_keys = {key for key in TALK_KEYS if self._is_pressed(key)}
        self._say(T("kennen.taste.halten"), expects_answer=False)

    def _search_key(self, now: float) -> None:
        from ..desktop.windows import TALK_KEYS

        morph = self.d
        for key in TALK_KEYS:
            if key == morph.config["tasten"]["stopp"] or key in self._stuck_keys:
                continue
            if not self._is_pressed(key):
                self._held_since.pop(key, None)
            elif now - self._held_since.setdefault(key, now) >= HOLD_KEY_S:
                change_talk_key(morph, key)
                self._was_said, self._key_released_at, self.state = False, 0.0, "wartet"
                self._was_key_down = self._old_press = True  # it is still down
                self._set_phase("")
                self._say(T("kennen.taste.neu", taste=self._key_name()), expects_answer=False)
                return
        if now - self._since > CHOOSE_KEY_S and not self._held_since:
            self._set_phase("")
            self._say(
                T("kennen.taste.keine", taste=self._key_name()),
                expects_answer=False,
                show_on_page=True,
            )

    def _answer_hello(self, raw: str, normalized: str, with_key: bool) -> bool:
        # people are talking in the room
        if not with_key and self._was_said and not getattr(self.d, "_with_wake_name", False):
            return False
        self.heard, self.reason, self._key_released_at = raw, "", 0.0
        # it hears this way too, but the user should have held the key once
        if not with_key and not self._was_said:
            self._was_said = True
            self._say(T("kennen.hallo.ohne", taste=self._key_name()), show_on_page=True)
            return True
        self._succeed(T("kennen.hallo.gut"))
        return True

    # -- 2. its name ------------------------------------------------------------------------------
    def _enter_name(self) -> None:
        self.suggested_name = ""
        self._set_phase("")
        self._say(self._sentence("name.satz", ich=self._own_name()))
        # needed soon, and asking Windows takes a while: the click on "Weiter" should not have to
        # wait for it
        if self._voices is None and self._uses_thread:
            threading.Thread(target=self._find_voices, daemon=True).start()

    def _answer_name(self, raw: str, normalized: str, with_key: bool) -> bool:
        morph = self.d
        if self.phase == "rufen":
            if not morph.config["ohr"]["weckwoerter"].is_new or (
                word := naming.learn(raw, morph.config["ohr"]["weckwoerter"].name)
            ):
                self.heard = raw
                if morph.config["ohr"]["weckwoerter"].is_new:
                    naming.remember_sound(morph, word)
                    self._succeed(
                        T("kennen.name.gelernt", wort=word.capitalize()), show_on_page=True
                    )
                    return True
                self._succeed(T("kennen.name.da"))
                return True
            # people are talking in the room
            if not (with_key or getattr(morph, "_with_wake_name", False)):
                return False
            self._say(T("kennen.name.nicht", alt=self._old_name), show_on_page=True)
            return True
        if self.suggested_name and (
            normalized in GO
            or is_yes_to_offer(raw)
            or normalized.startswith(("trotzdem", "anyway"))
        ):
            self._rename(self.suggested_name, True)
            return True
        if normalized in NO and self.suggested_name:
            self._ask_again()
            return True
        if KEEP.match(normalized) or normalized in NO:
            self._succeed(T("kennen.name.bleibt", ich=self._own_name()))
            return True
        understood = naming.understood(raw, normalized)
        if understood and understood[0] == "dich":
            self._rename(understood[1], len(understood) > 2)
            return True
        wished = wished_name(raw)
        if understood or self._is_command or not wished:  # "Öffne Word"
            return False
        self.heard = raw
        self._rename(wished, wished.lower() == self.suggested_name.lower())
        return True

    def _rename(self, name: str, anyway: bool = False) -> None:
        morph = self.d
        verdict = naming.check(
            name, naming.user_name(morph.config.values), morph.config["ohr"]["weckwoerter"]
        )
        if verdict.name.lower() == self._own_name().lower():
            self._succeed(T("kennen.name.bleibt", ich=self._own_name()))
            return
        if verdict.reason and not (anyway and verdict.works):
            self.suggested_name, self.state = verdict.name if verdict.works else "", "problem"
            self._say(
                naming.objection(verdict)
                + (" " + T("name.trotzdem", name=verdict.name) if verdict.works else ""),
                show_on_page=True,
            )
            return
        self._old_name, self.suggested_name = self._own_name(), ""
        naming.rename(morph, verdict.name)
        self.state = "wartet"
        # without a microphone or with the key only it cannot be called here
        if not self._can_hear() or not morph._ear_should_listen():
            self._succeed(T("name.wieder", name=self._own_name()))
            return
        self._was_said, self.heard = False, ""
        self._set_phase("rufen")
        self._say(T("kennen.name.rufen", name=self._own_name()))

    def _tick_name(self, now: float) -> None:
        if self.phase != "rufen" or self.state == "gut":
            return
        # also "Nova" on its own, which never reaches _answer_name
        if not self.d.config["ohr"]["weckwoerter"].is_new:
            self._succeed(T("kennen.name.da"))
        elif not self._was_said and now - self._since > CALL_S:
            self._was_said = True
            self._say(T("kennen.name.nicht", alt=self._old_name), show_on_page=True)

    # -- 3. du or Sie, and the name of the user ---------------------------------------------------
    def _enter_address(self) -> None:
        self._set_phase("")
        self._say(T("kennen.anrede.satz"))

    def _answer_address(self, raw: str, normalized: str, with_key: bool) -> bool:
        if normalized in NO:
            self._go_on()
            return True
        name, form = parse_address(raw)
        if not (name or form) or self._is_command:
            return False
        self.heard = raw
        self._set_address(name, form)
        return True

    def _set_address(self, name: str, form: str, is_enough: bool = False) -> None:
        """is_enough: the user is done here ("Weiter", Enter), so do not ask for what is missing."""
        morph, previous = self.d, naming.user_name(self.d.config.values)
        if name:
            naming._remember(morph, "nutzer", "name", naming.written_name(name))
        if form:
            naming._remember(morph, "nutzer", "anrede", form)
        naming._put_in_force(morph)
        morph.log.write("einstellung", art="anrede", wert=form or "nur Name")
        user = naming.user_name(morph.config.values)
        welcome = T("name.freut", name=user) if name and user != previous else ""
        if is_enough or texts.base_language() != "de":
            self._succeed(welcome)
        elif form and (user or self.phase == "du_sie"):
            self._succeed(f"{welcome} {T(f'anrede.{form}')}".strip())
        elif form:  # only "du" so far, the name is missing
            self._set_phase("nur_name")
            self._say(f"{T(f'anrede.{form}')} {T('kennen.anrede.name')}")
        elif self.phase == "nur_name":
            self._succeed(welcome)
        else:
            self._set_phase("du_sie")
            self._say(T("kennen.anrede.du_sie", name=user))

    # -- 4. the voice: this is how it sounds, and only those who want to hear the others ----------
    def _current_voice(self) -> str:
        with texts.in_language(texts.base_language()):
            identifier = getattr(self.d.voice, "identifier", None)
            current = identifier() if identifier is not None else ""
        available = [voice.identifier for voice in self._voices or ()]
        return (
            current
            if current in available
            else available[0]
            if available and current in ("", "windows:")
            else current
        )

    def _enter_voice(self) -> None:
        self._set_phase("")
        if not self._is_worthwhile("stimme"):  # when continuing after a restart
            self._go_on()
            return
        self._say(T("kennen.stimme.satz"))

    def _answer_voice(self, raw: str, normalized: str, with_key: bool) -> bool:
        voices_here = self._voices or []
        # before KEEP: "Lass mich die anderen hören"
        if self.state != "gut" and OTHER_VOICES.match(normalized):
            self._play(range(1, len(voices_here) + 1))
            return True
        if KEEP.match(normalized) or normalized in NO and self.state != "gut":
            self._go_on()
            return True
        # "Passt das?" "Ja"
        if self.state == "gut" and (is_yes_to_offer(raw) or only_acknowledges(raw)):
            self._go_on()
            return True
        if OTHER_VOICES.match(normalized) or normalized in NO:
            self._play(range(1, len(voices_here) + 1))
            return True
        choice = voices.choice_in(normalized, voices_here, [], bool(self._playing))
        if choice is None:
            return False
        self.heard = raw
        if choice[0] == "bleib":
            self._go_on()
        elif choice[0] == "nochmals":
            self._play(
                [choice[1]]
                if 1 <= choice[1] <= len(voices_here)
                else range(1, len(voices_here) + 1)
            )
        elif choice[0] == "ja" or choice[0] == "nr" and not 1 <= choice[1] <= len(voices_here):
            self._say(T("stimme.frage"))
        else:
            self._take_voice((self._last_played or 1) if choice[0] == "diese" else choice[1])
        return True

    def _play(self, numbers: Iterable[int]) -> None:
        """Plays each one in its own voice. With several it asks afterwards which one to take."""
        morph, language, numbers = self.d, texts.base_language(), list(numbers)
        morph.voice.silence()
        self.state, self._then, self.shown_sentence = "wartet", None, ""
        number_words = T("stimme.zahlen").split("|")
        for i in numbers:
            voice = (self._voices or [])[i - 1]

            def show(_: object, i: int = i, voice: Any = voice) -> None:
                self._playing = self._last_played = i
                morph.bubble(
                    T("stimme.blase", language, i=i, n=len(self._voices or ()), name=voice.label())
                )

            morph.voice.say(
                T("stimme.probe", nr=number_words[i - 1]), show=show, voice=voice.identifier
            )
        self._since = self.clock()
        if len(numbers) > 1:

            def ask(_: object) -> None:
                self._playing = 0
                morph.bubble(T("stimme.frage", language))

            morph.voice.say(T("stimme.frage"), show=ask)
        self._listening_until = self._since + LISTEN_S

    def _take_voice(self, number: int) -> None:
        voice, morph = (self._voices or [])[number - 1], self.d
        morph.voice.silence()
        self._playing = 0
        if voice.identifier != self._current_voice():
            voices.choice_of(morph).take(voice, texts.base_language(), say_it=False)
        self.state = "gut"
        self._say(T("kennen.stimme.so"))  # in the new voice

    def _tick_voice(self, now: float) -> None:
        if self._playing and not self.d.voice.speaking.is_set():
            self._playing = 0

    # -- 5. the look ------------------------------------------------------------------------------
    def _enter_look(self) -> None:
        tools = self.d.tools
        # the window shows all three side by side
        if self.is_window_open is not True and not self._has_drawn:
            try:
                if tools.view is None:
                    tools.new_image()
                tools._w_zeichne(
                    [
                        {"form": "tafel", "text": T("kennen.aussehen.tafel")},
                        {
                            "form": "liste",
                            "art": "punkte",
                            "eintraege": T("kennen.aussehen.liste").split("|"),
                        },
                    ],
                    dauer_s=300,
                )
                self._has_drawn = True
            except Exception as error:  # the question also works without an example
                self.d.log.write("fehler_kennenlernen", grund=repr(error)[:200])
        self._say(T("kennen.aussehen.satz"))

    def _answer_look(self, raw: str, normalized: str, with_key: bool) -> bool:
        if self.state == "gut":
            if normalized in NO:
                self._ask_again()
                return True
            if is_yes_to_offer(raw) or only_acknowledges(raw):  # "Passt das?" "Ja"
                self._go_on()
                return True
        words = normalized.split()
        tones = [TONES[word] for word in words if word in TONES]
        if len(set(tones)) != 1 or not all(
            word in TONES or word in _TONE_FILLERS for word in words
        ):
            return False
        if self.state == "gut" and tones[0] == config.appearance(self.d.config):  # "Dunkel ist gut"
            self._go_on()
            return True
        self._set_look(tones[0])
        return True

    def _set_look(self, tone: str) -> None:
        self.d.appearance(tone)
        self.state = "gut"
        self._say(T("kennen.aussehen.so"))

    # -- 6. which AI to use, only if the connection is missing ------------------------------------
    def _lacks_claude(self) -> bool:
        """Is something missing for thinking, or did the first task end with Claude Code not being
        signed in?
        """
        return bool(getattr(self.d, "missing_connection", None)) or self._signed_out

    def after_task(self, outcome: Any) -> None:
        """From the main program, after every task.

        That Claude Code exists can be seen beforehand; whether it answers only here. It never says
        "Connected" before that.
        """
        with self._lock, texts.in_language(texts.base_language()):
            if outcome.kind == "fertig" and outcome.rounds:
                self._signed_out = False
                if not self._read().get("verbunden"):
                    self._save(verbunden=self._today())
                    self._just_connected = True
                    self.d.log.write("kennenlernen", was="verbunden", schritt=self.step)
            elif outcome.kind == "fehler" and self._needs_first_sign_in(outcome.text):
                self._signed_out = True
                self.d.log.write("kennenlernen", was="abgemeldet", schritt=self.step)
                # the question exists now, even if it did not seem necessary at the beginning
                if self.is_running:
                    self.steps = tuple(
                        step for step in STEPS if step == "denken" or step in self.steps
                    )
                else:
                    self.start("denken", is_single_question=True)

    def _needs_first_sign_in(self, sentence: str) -> bool:
        """Has Claude never answered here, and is it because of the sign-in?

        Then that is part of the setup. For everyone else the sentence that they are signed out is
        enough.
        """
        from .installation import is_signed_out

        return (
            self.file is not None
            and is_signed_out(self.d.config.values, sentence)
            and not self._read().get("verbunden")
        )

    def _go_to_sign_in(self) -> None:
        """From the first task back to this question."""
        self._leave()
        self.step = "denken"
        self._enter()

    def _enter_brain(self) -> None:
        self.chosen_way = self.missing_details = ""
        self._set_phase("")
        if self._signed_out:
            self.state, self.missing_details = "problem", T("kennen.denken.wie_abgemeldet")
            self._say(T("kennen.denken.abgemeldet"), show_on_page=True)
            return
        if not self.d.connection_missing():  # set up in the meantime, for example in the settings
            self._go_on()
            return
        self._say(T("kennen.denken.satz"))

    def _answer_brain(self, raw: str, normalized: str, with_key: bool) -> bool:
        if normalized in NO:
            self._skip_brain()
            return True
        way = next((way_name for pattern, way_name in WAYS if pattern.search(normalized)), "")
        if not way or self._is_command:
            return False
        self.heard = raw
        self._connect(way)
        return True

    def _skip_brain(self) -> None:
        """Skipped: then only what does not need Claude works."""
        self._prefix = "" if self.is_single_question else T("kennen.denken.ohne")
        if self.is_single_question:
            self._finish("fertig")
            self.d.reply(T("kennen.denken.ohne"))
        else:
            self._go_on()

    def _connect(self, way: str) -> None:
        morph = self.d
        self.chosen_way, self.missing_details, self.state = way, "", "wartet"
        if way == "api":
            if morph.api_is_ready():
                self._connected()
                return
            # a new one for every attempt, which makes the app open its dialog (einrichten.js); the
            # key never passes through here
            self.phase, self.revision = "schluessel", self.revision + 1
            # no dialog without the window: it opens again for that
            if self.is_window_open is False:
                self.is_window_open = None
                app_link.send("einstellungen")
            self._say(T("kennen.denken.schluessel"), expects_answer=False, show_on_page=True)
            return
        self._set_phase("prueft")
        self._show()
        if self._uses_thread:  # Claude Code and Ollama sometimes take seconds to answer
            threading.Thread(
                target=texts.keeping_language(self._check_way),
                args=(way, self.revision),
                daemon=True,
            ).start()
        else:
            self._check_way(way, self.revision)

    def _check_way(self, way: str, revision: int) -> None:
        from . import installation

        model = str(self.d.config["gehirn"].get("lokal_modell") or "qwen2.5vl:3b")
        reported: list[str] = []
        ui = type("Merkt", (), {"say": staticmethod(reported.append)})
        try:
            works = (
                installation.set_up_subscription(ui)
                if way == "abo"
                else installation.set_up_local(ui, model=model)
            )
        except Exception as error:  # einstellungen.toml is locked
            works = False
            reported.append(repr(error)[:120])
            self.d.log.write("fehler_kennenlernen", grund=repr(error)[:200])
        with self._lock, texts.in_language(texts.base_language()):
            # the user has moved on in the meantime
            if self.revision != revision or self.step != "denken":
                return
            if works:
                self._connected()
                return
            self._set_phase("")
            # the same check as in the console, shorter here
            cause = next(
                (
                    candidate
                    for candidate in ("claude_fehlt", "claude_stumm", "ollama_aus", "ollama_modell")
                    if T(f"kon.ein.{candidate}", modell=model) in reported
                ),
                "",
            )
            self.state, self.missing_details = (
                "problem",
                T(f"kennen.denken.wie_{cause}", modell=model) if cause else " ".join(reported),
            )
            problem = "startet_nicht" if cause == "claude_stumm" else f"fehlt_{way}"
            self._say(T(f"kennen.denken.{problem}"), show_on_page=True)
            self._show()

    def _connected(self) -> None:
        morph, way = self.d, self.chosen_way
        morph.missing_connection, self._signed_out = None, False
        if morph.way != way:
            morph.switch_way(way)
        else:
            config.save_value(config.ROOT / "einstellungen.toml", "gehirn", "weg", way)
            morph.warm_up()
        self._set_phase("da")
        self._succeed(T("kennen.denken.gut"))

    def _tick_brain(self, now: float) -> None:
        if (
            self.phase == "schluessel"
            and self.state != "gut"
            and now - self._key_checked_at >= KEY_CHECK_S
        ):
            self._key_checked_at = now
            if self.d.api_is_ready():
                self._connected()

    # -- 7. the first task goes its usual way -----------------------------------------------------
    def _examples(self) -> list[str]:
        return T(
            "kennen.auftrag.beispiele_ohne" if self._lacks_claude() else "kennen.auftrag.beispiele"
        ).split("|")

    def _picture_use(self) -> str:
        way = "" if self._lacks_claude() else getattr(self.d, "way", "")
        return {"abo": "frueh", "api": "ja"}.get(way, "")

    def _enter_task(self) -> None:
        self._set_phase("")
        # once, before the first task is sent; the switch for it is next to it (einrichten.js)
        if self._picture_use() and not self._told_about_pictures:
            self._prefix, self._told_about_pictures = (
                f"{self._prefix} {T('kennen.auftrag.bilder')}".strip(),
                True,
            )
        self._say(
            self._sentence("auftrag.satz", taste=self._key_name(), beispiel=self._examples()[0])
        )

    def _answer_task(self, raw: str, normalized: str, with_key: bool) -> bool:
        self.heard, self._listening_until, self.state, self.shown_sentence = raw, 0.0, "wartet", ""
        self._set_phase("laeuft")
        self.d.everyday.last_outcome = "fertig"  # what went wrong before does not count here
        self._then = (self.clock() + 1.5, self._task_finished)
        self._show()
        return False

    def _task_finished(self) -> None:
        if self.d.everyday.last_outcome == "fertig":
            is_first_answer, self._just_connected = self._just_connected, False
            if self._lacks_claude():  # it only says "So geht es mit allem" once Claude has answered
                self._succeed(T("kennen.auftrag.einfach"), show_on_page=True)
            elif is_first_answer or self._read().get("verbunden"):
                self._succeed(
                    T("kennen.auftrag.verbunden" if is_first_answer else "kennen.auftrag.gut")
                )
            elif self._asked_for_another:
                self._succeed(T("kennen.auftrag.offen"), show_on_page=True)
            # it opens programs by itself, which proves nothing: a missing sign-in should show here
            # and not later
            else:
                self._asked_for_another = True
                self._set_phase("")
                self._say(T("kennen.auftrag.noch_einer"), show_on_page=True)
            return
        if self._signed_out:
            self._go_to_sign_in()
            return
        self._set_phase("")
        self.state = "problem"
        self._say(T("kennen.auftrag.fehler"), show_on_page=True)

    # -- 8. stopping: it counts until someone stops it --------------------------------------------
    def _enter_stop(self) -> None:
        self._counted, self.state, self.how = 0, "wartet", ""
        self._set_phase("")
        self._say(
            self._sentence("anhalten.satz", stopp=self._key_name("stopp")),
            expects_answer=False,
            then=self._start_counting,
        )

    def _start_counting(self) -> None:
        self._set_phase("zaehlt")
        self._since = self.clock() - COUNT_S
        self._show()

    def _tick_stop(self, now: float) -> None:
        morph = self.d
        if (
            self.phase != "zaehlt"
            or morph.voice.speaking.is_set()
            or now - self._since < (0.2 if self._has_voice() else COUNT_S)
        ):
            return
        rows = T("kennen.anhalten.zahlen").split("|")
        if self._counted < len(rows):
            self._since = now
            morph._speak(rows[self._counted])
            self._counted += 1
        else:
            self._set_phase("nicht")
            self.state = "problem"
            self._say(T("kennen.anhalten.nicht"), show_on_page=True)

    def stopped(self, how: str = "sag") -> None:
        """From the emergency stop, every time: here it was the exercise.

        In every other step it just goes quiet and the window stays. how: esc, pause, sag or knopf.
        """
        if not self.is_running:
            return
        with self._lock:
            self._then, self._listening_until = None, 0.0
            if self.step == "anhalten" and self.state != "gut":
                self._set_phase("")
                self.state, self.how, self.shown_sentence = "gut", how, ""
                self._then = (self.clock() + 0.8, lambda: self._succeed(T("kennen.anhalten.gut")))
            elif self.step == "auftrag" and self.phase == "laeuft":
                self._set_phase("")  # the user may try something else
            self._show()

    # -- 9. what it never does, and a card for practice: the same one that appears for real -------
    def _enter_never(self) -> None:
        self._set_phase("")
        if not self._has_real_card():
            self._say(
                self._sentence("nie.satz"), expects_answer=False, then=self._show_practice_card
            )

    def _has_real_card(self) -> bool:
        """Is one still open, or is the task running that is about to show one?

        Then the exercise waits: otherwise "Das hier ist nur eine Übung" would refer to the real
        one, and a yes would really send something.
        """
        must_wait = bool(self.d.is_busy() or self.d.approval_card.open)
        if must_wait:
            self._then = (self.clock() + QUIET_S, self._enter_never)
        return must_wait

    def _show_practice_card(self) -> None:
        if self._has_real_card():
            return
        morph, run_number = self.d, self._run_number
        self._set_phase("karte")
        self._show()
        revision = self.revision

        def ask() -> None:
            if not morph.is_busy():
                # from the exercise before: after the stop no card would open otherwise
                morph.stop.clear()
            approved = morph.approval_card.ask(
                T("aktion.abschicken"), T("kennen.nie.ziel"), T("kennen.nie.inhalt"), easy=True
            )
            with self._lock:
                if (
                    self._run_number == run_number
                    and self.revision == revision
                    and self.phase == "karte"
                ):
                    self._set_phase("")
                    # expired: nobody is there, so there is nothing to praise
                    if approved or morph.approval_card.reason != "zeit":
                        self._succeed(
                            T("kennen.nie.ja" if approved else "kennen.nie.nein"),
                            show_on_page=approved,
                        )
                    self._show()

        threading.Thread(target=texts.keeping_language(ask), daemon=True).start()

    # -- incoming sentences -----------------------------------------------------------------------
    def is_waiting_for(self, text: str) -> bool:
        """For free listening (Morph._counts_without_name) while it waits for an answer: does
        this sentence without a name belong here? Not the task to try out: that goes through the
        same decision as any other (free_talk.py) and has no rights.
        """
        if not self.is_running or self.d.is_busy():
            return False
        normalized = norm(without_wake_word(text, self.d.config["ohr"]["weckwoerter"]) or text)
        return (
            self.step != "auftrag"
            or normalized in NEXT | BACK | SKIP | LATER | AGAIN
            or SKIP_ALL.match(normalized) is not None
        )

    def takes(
        self, command: Any, text: str, with_key: bool, is_direct: bool, was_overheard: bool = False
    ) -> bool:
        """From alltag, before anything else: is this sentence meant for the introduction?

        False: it goes its usual way, and afterwards the question here is repeated. was_overheard:
        said without the name, and Morph felt addressed (card_exemptions.OVERHEARD): here that is at
        most the task to try out, never an answer that changes a setting.
        """
        if was_overheard and self.step == "auftrag" and not self.d.is_busy():
            with self._lock, texts.in_language(texts.base_language()):
                return self._answer_task(
                    without_wake_word(text, self.d.config["ohr"]["weckwoerter"]) or text,
                    norm(text),
                    False,
                )
        if not self.is_running or not is_direct:
            return False
        # the whole conversation in one language, even if a word sounds like the other one
        with self._lock, texts.in_language(texts.base_language()):
            morph = self.d
            if not self.is_running or morph.is_busy():
                return False
            raw = without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text
            if self.step == "name" and self.phase == "rufen":
                raw = text
            normalized, self._is_command = norm(raw), command.kind not in ("frei", "leer", "name")
            is_first_step = self.step == "hallo"
            # the user answers in English: then everything
            if (
                is_first_step
                and (other_language := language_choice.clear_language(raw))
                and other_language != texts.base_language()
            ):
                self._change_language(other_language)
                return self.takes(command, text, with_key, is_direct)
            if not is_first_step and normalized in NEXT:
                self._next_requested()
            elif (
                SKIP_ALL.match(normalized)
                or normalized in LATER
                or is_first_step
                and normalized in NO
            ):
                self._postpone()
            elif normalized in BACK:
                self._go(-1)
            elif normalized in SKIP:
                self._next_requested()
            elif normalized in AGAIN and not (self.step == "auftrag" and self.phase):
                self._ask_again()
            elif not self._answer(raw, normalized, with_key):
                # people are talking in the room
                if not (with_key or getattr(morph, "_with_wake_name", False)):
                    morph.log.write("ignoriert", grund="keine Antwort auf das Kennenlernen")
                    return True
                # the user wants something else: that first, then go on here
                if self.step != "auftrag":
                    self._then, self._listening_until = (self.clock() + 1.5, self._ask_again), 0.0
                return False
            self._show()
            return True

    def _next_requested(self) -> None:
        """ "Weiter" or "Überspringen", said or clicked."""
        if self.step == "denken" and self.state != "gut" and self._lacks_claude():
            self._skip_brain()
        else:
            self._go_on()

    def _postpone(self) -> None:
        self._finish("spaeter")
        self.d.reply(T("kennen.denken.ohne" if self.is_single_question else "kennen.spaeter"))

    def _change_language(self, language: str) -> None:
        self.d.language(language)
        self._voices = None  # every language has its own

    def _answer(self, raw: str, normalized: str, with_key: bool) -> bool:
        answer = self.ANSWER.get(self.step)
        return answer is not None and answer(self, raw, normalized, with_key)

    # -- incoming clicks --------------------------------------------------------------------------
    def from_app(self, message: dict) -> bool:
        """A message of the app window: {"art": "tu", "was": "einrichten", "tat", "wert", "feld",
        "gang"}, see click(), or {"art": "schritt", "von", "nach"}. False: it does not belong to
        the first start and goes its usual way.
        """
        kind, what = message.get("art"), message.get("was")
        if kind == "schritt":
            order, to_step, from_step = list(STEPS), message.get("nach"), message.get("von")
            if from_step != self.step:  # already further: the page gets the state once more
                self._show_again()
            else:
                self.click(
                    {
                        "tat": "zurueck"
                        if to_step in order
                        and from_step in order
                        and order.index(to_step) < order.index(from_step)
                        else "weiter"
                    }
                )
            return True
        if kind == "tu" and what == "einrichten":
            self.click(message)
            return True
        return False

    def _set_window_open(self, is_open: bool) -> None:
        """Is the window showing the step right now?"""
        if not self.is_running:
            return
        with self._lock:
            was_open, self.is_window_open = self.is_window_open, is_open
            self._window_gone_since = (
                0.0 if is_open else self._window_gone_since or (self.clock() if was_open else 0.0)
            )
            if is_open and not was_open:
                self._show_again()

    def _show_again(self) -> None:
        with self._lock:
            self._last = None
            self._show()

    def _continue_without_window(self) -> None:
        """The window was closed: continue by voice alone. If it cannot hear, this is the end."""
        self.d.log.write("kennenlernen", was="ohne_fenster", schritt=self.step)
        if self.reason in ("kein_mikrofon", "gesperrt"):
            self._postpone()
        # otherwise it is in the middle of something; and while it is loading, ready() asks
        elif (
            self._can_hear()
            and not self._then
            and self.state != "gut"
            and self.phase not in ("laeuft", "zaehlt", "karte", "prueft", "schluessel")
        ):
            self.d.voice.silence()
            self._prefix = T("kennen.ohne_fenster")
            self._ask_again()

    def click(self, message: dict) -> None:
        """The same as the spoken sentence.

        tat: weiter, zurueck, spaeter, nochmals, sprache, taste, abbrechen, klemmt, einstellung,
        anhalten, nein, neu (from the beginning, from the menu), and with wert: wahl (name, "du", a
        voice, a look, a way to Claude, an example), probe (play a voice). feld: contents of the
        text field. gang: the state the click belongs to. Also "da" and "fort": the page shows the
        step, or the window was closed, or the user is elsewhere in it.
        """
        action, value, field = (
            str(message.get("tat") or ""),
            str(message.get("wert") or "").strip(),
            message.get("feld"),
        )
        if action in ("da", "fort"):
            self._set_window_open(action == "da")
            return
        if action == "neu":
            # "Einrichten" in the menu while it is already running: show the window again
            if self.is_running:
                self._set_window_open(True)
            else:
                self.start()
            return
        # an old window, or the conversation was faster than the click
        if not self.is_running or message.get("gang", self.revision) != self.revision:
            self._show_again()
            return
        self._set_window_open(True)
        morph = self.d
        # never while holding the lock: the emergency stop calls back (stopped)
        if action == "anhalten":
            morph.stop_key()
            return
        # as if spoken, so also with the lock of the sentence: in a thread of its own, without the
        # lock here
        if action == "wahl" and self.step == "auftrag":
            if (
                self.phase != "laeuft"
                and value.isdigit()
                and 1 <= int(value) <= len(examples := self._current_examples())
            ):
                threading.Thread(
                    target=morph.take_sentence, args=(examples[int(value) - 1], True), daemon=True
                ).start()
            return
        with self._lock, texts.in_language(texts.base_language()):
            if not self.is_running or message.get("gang", self.revision) != self.revision:
                return
            if action == "weiter":
                self._next_clicked(field)
            elif action == "zurueck":
                self._go(-1)
            elif action == "spaeter":
                self._postpone()
            elif action == "nochmals":
                morph.voice.silence()
                self._ask_again()
            elif action == "nein" and self.phase == "karte":
                morph.card_mail.put(("nein", True, 0.0))
            elif action == "sprache":
                self._change_language("de" if texts.base_language() == "en" else "en")
                morph.voice.silence()
                self._has_greeted = False
                with texts.in_language(texts.base_language()):
                    self._ask_again()
            elif action == "taste" and self.step == "hallo":
                morph.voice.silence()
                self._choose_other_key()
            elif action == "abbrechen" and self.phase == "taste":
                morph.voice.silence()
                self._ask_again()
            # "Es tut sich nichts"
            elif action == "klemmt" and self.step == "hallo" and self._can_hear():
                morph.voice.silence()
                self._report_problem(
                    "stumm" if getattr(morph.ear, "deaf", lambda: False)() else "keine_taste"
                )
            elif action == "einstellung":
                open_microphone_settings(morph)
            elif action == "probe" and self.step == "stimme":
                if self._playing == int(value or 0):  # "Genug"
                    morph.voice.silence()
                    self._playing = 0
                elif value.isdigit() and 1 <= int(value) <= len(self._voices or ()):
                    self._play([int(value)])
                    self._playing = int(value)  # at once, not only when the sound arrives
            elif action == "wahl" and value:
                self._chosen(value, field)
            self._show()

    def _current_examples(self) -> list[str]:
        with texts.in_language(texts.base_language()):
            return self._examples()

    def _next_clicked(self, field: object) -> None:
        """ "Weiter" or Enter: what is new in the field counts first."""
        field = " ".join(field.split()) if isinstance(field, str) else None
        if (
            self.step == "name"
            and field
            and self.phase != "rufen"
            and self.state != "gut"
            and field.lower() != self._own_name().lower()
        ):
            self.d.voice.silence()
            self._rename(field, field.lower() == self.suggested_name.lower())
        elif (
            self.step == "anrede"
            and field is not None
            and self.state != "gut"
            and field != naming.user_name(self.d.config.values)
        ):
            self.d.voice.silence()
            if not field:  # back to no name
                naming._remember(self.d, "nutzer", "name", "")
            self._set_address(field, "", is_enough=True)
        else:
            self._next_requested()

    def _chosen(self, value: str, field: object = None) -> None:
        morph = self.d
        morph.voice.silence()
        if self.step == "name":
            self._rename(value.lstrip("!"), value.startswith("!"))
        elif self.step == "anrede" and value in ("du", "sie"):
            field = " ".join(field.split()) if isinstance(field, str) else ""
            self._set_address(
                field if field != naming.user_name(morph.config.values) else "", value
            )
        elif (
            self.step == "stimme" and value.isdigit() and 1 <= int(value) <= len(self._voices or ())
        ):
            self._take_voice(int(value))
        elif self.step == "aussehen" and value in config.APPEARANCES:
            self._set_look(value)
        elif self.step == "denken" and value in ("abo", "api", "lokal") and self.state != "gut":
            self._connect(value)

    # -- what the microphone reports --------------------------------------------------------------
    def no_microphone(self, reason: str) -> bool:
        """At the start: there is none ("kein_mikrofon"), or Windows blocks it ("gesperrt").

        True: the introduction is running and says so, keep waiting for it.
        """
        if not self.is_running:
            return False
        with self._lock, texts.in_language(texts.base_language()):
            is_new, self.reason = self.reason != reason, reason
            if is_new and self.step == "hallo":
                self._report_problem(reason)
        return True

    def ready(self) -> None:
        """The ear is listening now: if the step was waiting for that, it starts.

        Without a window nobody could answer so far, so ask again.
        """
        with self._lock, texts.in_language(texts.base_language()):
            was_waiting, self.reason = self.reason in ("laedt", "kein_mikrofon", "gesperrt"), ""
            if was_waiting and self.step == "hallo":
                self._enter()
            elif (
                was_waiting
                and self.is_running
                and self.is_window_open is False
                and not self.phase
                and self.state != "gut"
            ):
                self._ask_again()
            if self.is_running:
                self._show()

    def key_was_silent(self) -> None:
        """From the ear: the key was held and the microphone delivered only silence."""
        if self.step == "hallo" and self.state != "gut":
            with self._lock, texts.in_language(texts.base_language()):
                self._key_released_at = 0.0
                if self.reason != "stumm" or self.clock() - self._since > REPEAT_S:
                    self._report_problem("stumm")

    def key_was_unclear(self) -> bool:
        """From the ear: there was sound with the key but no word. True: it says so here."""
        if self.step != "hallo" or self.state == "gut":
            return False
        with self._lock, texts.in_language(texts.base_language()):
            self._key_released_at = 0.0
            if self.reason != "undeutlich" or self.clock() - self._since > REPEAT_S:
                self._report_problem("undeutlich")
        return True

    # -- the thread -------------------------------------------------------------------------------
    def _loop(self, run_number: int) -> None:
        while self.is_running and self._run_number == run_number:
            time.sleep(TICK_S)
            try:
                self.tick()
            except Exception as error:  # an error in one step must not block it
                self.d.log.write("fehler_kennenlernen", schritt=self.step, grund=repr(error)[:200])
                self._then = None

    def tick(self) -> None:
        with self._lock, texts.in_language(texts.base_language()):
            if not self.is_running:
                return
            morph, now = self.d, self.clock()
            is_quiet = not morph.voice.speaking.is_set()
            if self._window_gone_since and now - self._window_gone_since >= WINDOW_GONE_S:
                self._window_gone_since = 0.0
                self._continue_without_window()
            elif (
                self._then is not None and is_quiet and not morph.is_busy() and now >= self._then[0]
            ):
                (_, action), self._then = self._then, None
                action()
            elif tick := self.TICK.get(self.step):
                if not is_quiet:
                    # the time to answer only starts once it is silent
                    self._since = max(self._since, now) if self.phase != "zaehlt" else self._since
                tick(self, now)
            if not self.is_running:
                return
            if not is_quiet:
                self._since = max(self._since, now) if self.phase != "zaehlt" else self._since
                self._listening_until = self._listening_until and max(
                    self._listening_until, now + LISTEN_S
                )
            # the user closed the window and says nothing: not now, then
            elif (
                self.is_window_open is False
                and self._then is None
                and not morph.is_busy()
                and self._can_hear()
                and self.phase not in ("zaehlt", "karte")
                and now - self._since > ALONE_S
            ):
                self._finish("spaeter")
                return
            if (
                is_quiet
                and now < self._listening_until
                and not morph.is_busy()
                and self._can_hear()
                and morph._ear_should_listen()
            ):
                # it listens without the key, and the figure shows it
                morph._awake_until = max(getattr(morph, "_awake_until", 0), now + 1.0)
                morph.figure.awake(1.0)
            self._show()

    # what each step does when it begins, with a sentence, and ten times a second
    ENTER: ClassVar[dict[str, Callable[[Introduction], None]]] = {
        "hallo": _enter_hello,
        "name": _enter_name,
        "anrede": _enter_address,
        "stimme": _enter_voice,
        "aussehen": _enter_look,
        "denken": _enter_brain,
        "auftrag": _enter_task,
        "anhalten": _enter_stop,
        "nie": _enter_never,
    }
    ANSWER: ClassVar[dict[str, Callable[[Introduction, str, str, bool], bool]]] = {
        "hallo": _answer_hello,
        "name": _answer_name,
        "anrede": _answer_address,
        "stimme": _answer_voice,
        "aussehen": _answer_look,
        "denken": _answer_brain,
        "auftrag": _answer_task,
    }
    TICK: ClassVar[dict[str, Callable[[Introduction, float], None]]] = {
        "hallo": _tick_hello,
        "name": _tick_name,
        "stimme": _tick_voice,
        "denken": _tick_brain,
        "anhalten": _tick_stop,
    }


def wished_name(raw: str) -> str:
    """ "Vielleicht Nova", "Nova, bitte" mean "Nova".

    Empty if it cannot be a name ("Öffne Word", "Keine Ahnung").
    """
    name = re.sub(
        r"[\s,]+(?:bitte|please)$", "", SUGGESTION_PREFIX.sub("", raw).strip(" .!,?"), flags=re.I
    )
    return (
        name
        if 1 <= len(name.split()) <= 2
        and not (" " in name and norm(name).split()[0] in naming._never())
        else ""
    )


def parse_address(raw: str) -> tuple[str, str]:
    """(name, "du" or "sie" or "") from the answer to "Und wie heissen Sie?": "Alex", "Ich bin Alex,
    und du", "Sag du zu mir". Both empty: something else.
    """
    name = form = ""
    for part in re.split(r"\s*(?:[,.;!]|\bund\b|\band\b)\s*", raw.strip()):
        if not part:
            continue
        understood = naming.understood(part, norm(part))
        if understood and understood[0] != "dich":
            name, form = (understood[1], form) if understood[0] == "mich" else (name, understood[1])
            continue
        if match := _ADDRESS_FORM.search(part):
            form, part = (
                "du" if match["f"].lower().startswith("du") else "sie",
                part[: match.start()],
            )
        rest = _I_AM.sub("", part).strip()
        words = norm(rest).split()
        # "Hallo, ich bin Alex"
        if (
            not words
            or words[0] in ("ja", "gern", "gerne", "bitte", "yes", "please", "danke")
            or all(word in _POLITE_WORDS for word in words)
        ):
            continue
        if (
            name
            or understood
            or len(words) > 3
            or not all(word.isalpha() for word in words)
            or len(words) > 1
            and any(word in naming._never() for word in words)
        ):
            return "", ""
        name = rest
    return name, form


def open_microphone_settings(morph: Any) -> None:
    """The Windows page where programs are allowed to use the microphone.

    Only on a click of the user.
    """
    import os

    try:
        os.startfile("ms-settings:privacy-microphone")  # noqa: S606, a fixed address
    except (AttributeError, OSError) as error:  # not Windows, or the page has another name there
        morph.log.write("fehler_kennenlernen", grund=repr(error)[:200])
