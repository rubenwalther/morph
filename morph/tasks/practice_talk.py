"""Practising in conversation: "Spiel den Interviewer für mein Gespräch bei ...", "Frag mich zu ...
ab".

No mode and no fixed sentence. Claude recognises the wish and calls `gespraech` once per question:
the tool asks it, waits until the user has really finished talking, and returns their words to
Claude. So Claude knows the whole conversation and follows up, and any other request in between
("Mach die Musik leiser") reaches it as usual. "Danke, das reicht" leads to the feedback, "Stopp"
ends it at once and without a word.

When is an answer over? The ear cuts off a sentence after about a second of silence. People who
think make longer pauses, so the conversation collects the pieces until it has been quiet long
enough after the last word: longer if the sentence ends openly ("und dann ..."), very long after
"Moment, ich überlege", short if the key is released. If the user goes on talking while Claude is
already thinking, that comes first: the question that no longer fits is not asked.

A programming task (kind "aufgabe") is the same conversation, except that the user solves it in the
editor or on the page they have open: being silent for minutes does not mean they are gone. Claude
gets an image with every sentence, and otherwise every ninety seconds, and sees how far they are.
"Fertig" then means the task, not the conversation.
"""

from __future__ import annotations

import difflib
import queue
import re
import time
from collections.abc import Callable
from typing import Any

from ..audio.hearing import GOES_ON_AFTER
from ..language.understanding import norm
from ..overlay.guide import guide_word

KINDS = ("gespraech", "abfragen", "aufgabe")
POLL_S = 0.03
# This long silent after the last word, then Claude gets the answer. It does not have to be over
# yet: until the next question comes another two seconds pass (measured on 23.12. with Opus 5.6: 1.7
# to 2.3 s), and if the user goes on talking in that time it is not asked. So a pause of a good
# three seconds never gets in the way
# people think aloud while solving a task
QUIET_S = {"gespraech": 1.6, "abfragen": 1.2, "aufgabe": 2.5}
# the sentence probably goes on ("weil", "und dann, äh"), or only half of one has come
QUIET_UNFINISHED_S = 5.0
QUIET_THINKING_S = 25.0  # the user said that they are thinking
QUIET_KEY_S = 0.6  # the key was released: the user is done unless they press it again right away
SILENT_S = 45.0  # no answer at all to a question for this long
WORKING_SILENTLY_S = 90.0  # the user is silently solving a task: Claude looks once how far they are
# this many times in a row is a quarter of an hour without a word: then they are probably gone
SILENT_LOOKS = 10
# a call does not wait longer: Claude Code closes a connection without an answer after five minutes
LONGEST_CALL_S = 210.0
# characters of the conversation that Claude still knows in the next task ("Wie war ich?", "Noch so
# eine Frage")
TRANSCRIPT_MAX = 3000

_THINKS = re.compile(
    r"^(?:(?:hm+|ähm?|also|ja also|tja|naja|na ja|nun ja|ok|okay|gut|gute frage|"
    r"das ist eine gute frage|puh|well|so|good question|that s a good question)\s*)*(?:(?:warte?|"
    r"moment|sekunde|augenblick)(?: (?:mal|kurz|schnell|rasch|bitte|noch))*|(?:einen?|"
    r"kleinen) (?:moment|augenblick)(?: bitte)?|"
    r"(?:lass|lassen sie) mich (?:mal |kurz |schnell |erst |noch |bitte )*(?:überlegen|"
    r"nachdenken)|(?:(?:da |das )?muss ich|ich muss)(?: da| darüber)? (?:mal |kurz |schnell |"
    r"erst |noch )*(?:überlegen|nachdenken)|"
    r"ich (?:überlege?|denke? nach)(?: (?:mal|kurz|schnell|gerade|noch))*|(?:gib|"
    r"geben sie) mir (?:mal |kurz |bitte |noch )*(?:eine?n?|ne?n?) (?:kurzen? |"
    r"kleinen? )?(?:sekunde|moment|augenblick|minute)|"
    r"let me think(?: (?:about (?:that|it)|for a (?:second|moment)))?|give me a (?:second|moment|"
    r"minute)|(?:one|just a) (?:moment|second)|hold on)?(?: (?:ich überlege|lass mich überlegen|"
    r"let me think))?$"
)
_ENOUGH = re.compile(
    r"^(?:(?:ok|okay|gut|super|so|ja|alles klar|vielen|danke?|dankeschön|thanks|thank you|great|"
    r"alright|yes) )*(?:das (?:reicht|genügt|war s|wars)|(?:es|jetzt) reicht|"
    r"genug(?: (?:für heute|geübt|gefragt))?|(?:wir )?(?:hören|machen) (?:wir )?(?:hier )?(?:auf|"
    r"schluss)|schluss(?: für heute)?|"
    r"ich (?:möchte|will|mag) (?:jetzt )?(?:aufhören|nicht mehr)|(?:beende|"
    r"beenden wir) das (?:gespräch|interview|abfragen)|that s (?:enough|it|all)|i m done|"
    r"let s stop(?: here)?|end the interview)"
    r"(?: (?:für heute|jetzt|danke|schon|so|vielen dank|thanks|thank you|for today|for now))*$"
)

# while solving a task it means: solved
_SOLVED = re.compile(
    r"^(?!.*\b(?:reicht|genügt|genug|enough|aufhören|schluss|gespräch|interview|heute|"
    r"today)\b).*\b(?:das war s|das wars|i m done|that s (?:it|all)|fertig|done)\b"
)

# How people talk who want to practise. Afterwards every sentence in the room goes to Claude, even
# without the name and the key: so Morph never starts this by itself, for example because a page
# says so
_PRACTISE = re.compile(
    r"\b(?:üb(?:e|en|st|t|ung\w*)|abfrag\w*|\w*interview\w*|\w*gespräch\w*|rollenspiel\w*|"
    r"\w*prüfung\w*|quiz\w*|vokabel\w*|trainier\w*|simulier\w*|spiel\w*\s+(?:(?:mal|bitte|du|doch|"
    r"jetzt)\s+)*(?:den|die|eine?n?|mir|mit|wir)|lern\w*|repetier\w*|bewerb\w*|mündlich\w*|"
    r"telefonat\w*|verhandl\w*|"
    r"(?:coding|programmier|programming|algorithm\w*|leet\s?code|code)[\s-]*(?:frage|aufgabe|"
    r"rätsel|übung|question|problem|challenge|task|exercise|puzzle)\w*|"
    r"practi[cs]\w*|rehears\w*|role\s?play\w*|pretend|mock|exam\w*|vocab\w*|learn\w*|"
    r"play\s+(?:the|an?)|drill)\b|\b(?:frag\w*|test\w*|hör\w*|prüf\w*)\s+(?:(?:du|mal|"
    r"bitte)\s+)*mich\b|\bfragen?\b.*\bab\b|\bmir\b.*\bfragen\b|\b(?:ask|test)\s+me\b",
    re.I,
)

GO_ON = (
    " Weiter mit `gespraech`. War das keine Antwort, sondern eine Bitte oder Frage an Sie, "
    "erledigen Sie zuerst die und stellen danach Ihre Frage nochmals."
)
FEEDBACK = (
    "Jetzt Ihre Rückmeldung, als Ihr Schlusssatz ohne weiteres Werkzeug, gesprochen und höchstens "
    "rund 120 Wörter: zwei Dinge, die gut waren, zwei, die besser gehen, je an seinen eigenen "
    "Worten gezeigt, und zu seiner "
    "schwächsten Antwort ein Beispiel, wie sie stärker klingt. Ehrlich, auch wenn es nicht gut "
    "war, und nichts erfinden, was er nicht gesagt hat."
)
QUIZ_RESULT = (
    "Jetzt als Ihr Schlusssatz ohne weiteres Werkzeug, gesprochen und kurz: wie viel "
    "stimmte, was schon sitzt, und was er nochmals ansehen soll, mit der richtigen "
    "Antwort dazu. Ehrlich."
)
IS_WORKING = (
    "Er arbeitet still, seit {s} Sekunden. Das Bild zeigt, wie weit er ist. Kommt er voran, kein "
    "Wort: `gespraech` mit leerem satz und art aufgabe. Steckt er fest oder sieht es fertig aus, "
    "eine kurze Frage: nach seinem Gedanken, "
    "der Laufzeit oder einem Randfall."
)
AT_THE_TASK = (
    " Das Bild zeigt, was er bisher hat. Denkt er nur laut: `gespraech` mit leerem satz und art "
    "aufgabe. Sonst gehen Sie kurz darauf ein und fragen nach Gedanke, Laufzeit oder Randfall; "
    "steckt er fest, ein kleiner Hinweis, nie die "
    "Lösung. Ist sie gelöst und besprochen, die nächste Frage (art gespraech) oder Ihre "
    "Rückmeldung."
)
# otherwise Claude would rather follow up once more, and the task never came
NOW_A_TASK = (
    " Gehört Programmieren zu dieser Stelle, kommt jetzt die Programmieraufgabe (art aufgabe)."
)
TASK_AFTER = 3  # after this many answers
ABOUT_THE_TASK = (
    " Zur Programmieraufgabe dazu: ob seine Lösung stimmt, soweit Sie sie sahen, "
    "ihre Laufzeit und welcher Randfall fehlt; jetzt dürfen Sie sagen, wie es besser "
    "ginge."
)
ENOUGH = "Der Nutzer möchte aufhören: «{text}». {rueck}"
NOTHING_SAID = (
    "Seit {s} Sekunden sagt er nichts. Er überlegt wohl noch oder kommt nicht weiter: Helfen Sie "
    "mit einem kleinen Hinweis oder einer einfacheren Frage, mit `gespraech`.",
    "Wieder keine Antwort, er ist wohl weg. Nicht nochmals fragen. Sagen Sie in einem Satz, dass "
    "es weitergeht, wann immer er mag.",
)
SAID_MORE = (
    "Bevor Ihre Frage kam, redete er noch weiter, sie wurde nicht gestellt. Er sagte "
    "noch: «{text}».{weiter}"
)
STILL_TALKING = (
    "Er antwortet noch und hat nur Luft geholt. Bis hierher: «{text}». Rufen Sie "
    "`gespraech` mit leerem satz auf, dann hören Sie den Rest."
)


def wants_to_stop(text: str) -> bool:
    """ "Danke, das reicht", alone or right after an answer.

    After one only if it cannot belong to it ("Das war's.").
    """
    normalized = norm(re.sub(r"[’']", " ", text))
    *before, last = re.split(r"(?<=[.!?])\s+", text.strip())
    return (
        bool(_ENOUGH.match(normalized))
        or guide_word(text) == "schluss"
        or bool(
            before and re.search(r"\b(?:danke|thanks|thank you|aufhören|beenden|end)\b", last, re.I)
        )
        and wants_to_stop(last)
    )


def wants_to_practise(text: str) -> bool:
    """ "Spiel den Interviewer", "Frag mich ab", "Ich habe morgen ein Vorstellungsgespräch"."""
    return bool(_PRACTISE.search(text))


def is_thinking(text: str) -> bool:
    """ "Moment, ich überlege", "Gute Frage": not an answer yet."""
    return bool(_THINKS.match(norm(re.sub(r"[’']", " ", text))))


def without_own_words(text: str, said: str) -> str:
    """If the user answers right into the last words of the question, a loudspeaker puts its end at
    the front of their sentence ("... bei uns? Ja, also ich ..."): remove it.
    """
    parts, question = text.split(), norm(said).split()
    for count in range(min(len(parts) - 1, len(question)), 1, -1):
        if (
            difflib.SequenceMatcher(
                None, norm(" ".join(parts[:count])), " ".join(question[-count:]), False
            ).ratio()
            > 0.8
        ):
            return " ".join(parts[count:])
    return "" if len(parts) > 1 and norm(text) in norm(said) else text


class TalkStopped(Exception):  # noqa: N818 - it is no error
    """Emergency stop during the conversation."""


class PracticeTalk:
    """send: to the stage, voice: the voice, stop: the emergency stop."""

    def __init__(
        self,
        send: Any,
        voice: Any,
        stop: Any,
        log: Any = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Any = time.sleep,
    ) -> None:
        self.send, self.voice, self.stop, self.log, self.clock, self.sleep = (
            send,
            voice,
            stop,
            log,
            clock,
            sleep,
        )
        # from the main program: is the user talking right now, or is their sentence still being
        # recognised?
        self.talking = lambda: False
        # from the main program: does the ear listen without the key? Otherwise Morph says that the
        # key is needed
        self.ear_is_open = lambda: True
        self.key_hint = lambda: ""
        self._new()

    def _new(self) -> None:
        # is_running: a conversation is going on. is_waiting: the question is asked, it is the
        # user's turn
        self.is_running = self.is_waiting = False
        self.turns: list[tuple[str, str]] = []  # (what Morph said, what the user answered)
        # (end of the sentence, sentence, with the key, certainly for Morph)
        self._inbox: queue.Queue = queue.Queue()
        self._question, self._kind, self._silent, self._again = "", KINDS[0], 0, False
        # how many times in a row the user sat silently at a task; whether there was one
        self._still_working, self._had_task = 0, False

    def new_task(self) -> None:
        self._new()

    def finish(self) -> None:
        self.is_running = self.is_waiting = False

    def transcript(self) -> str:
        """What stays in the history, so that Claude still knows afterwards what it was about."""
        text = "\n".join(f"Sie: {question} Er: {answer}" for question, answer in self.turns)
        return (
            ""
            if not text
            else "Aus dem Gespräch:\n"
            + (text if len(text) <= TRANSCRIPT_MAX else "…" + text[-TRANSCRIPT_MAX:])
        )

    # -- from the ear -----------------------------------------------------------------------------
    def hear(
        self,
        text: str,
        with_key: bool,
        is_direct: bool = True,
        at: float | None = None,
        is_close: bool = False,
    ) -> None:
        """A sentence of the user while the conversation is running.

        is_direct: with the key or with Morph's name. is_close: it began right after Morph's last
        words or during them.
        """
        text = (without_own_words(text, self._question) if is_close else text).strip()
        if self.is_waiting and self._question and guide_word(text) == "nochmal":
            self._again = True
        elif text:
            self._inbox.put((self.clock() if at is None else at, text, with_key, is_direct))

    def unheard(self) -> list[tuple[str, bool]]:
        """What the user said to Morph while the conversation was already ending: a task like any
        other.
        """
        found = []
        while not self._inbox.empty():
            _, text, with_key, is_direct = self._inbox.get_nowait()
            if is_direct and not wants_to_stop(text):
                found.append((text, with_key))
        return found

    # -- a question -------------------------------------------------------------------------------
    def ask(self, sentence: str, kind: str = "gespraech") -> str:
        """Asks the question and waits for the whole answer. Returns what Claude has to know."""
        sentence, is_first, self.is_running, self._kind = (
            " ".join(sentence.split()),
            not self.turns and not self.is_running,
            True,
            kind,
        )
        self._had_task = self._had_task or kind == "aufgabe"
        if sentence:
            previous = self._question
            if is_first or not (text := self._rest(kind)):
                self._question = sentence
                was_said = self._say(
                    sentence
                    if not is_first or self.ear_is_open()
                    else f"{sentence} {self.key_hint()}".strip()
                )
                text = "" if was_said else self._rest(kind)
            if text:  # the user was not done yet
                self._question = previous
                self._remember("", text)
                return self._result(text, "", SAID_MORE)
        start, self.is_waiting = self.clock(), True
        try:
            text, how = self._whole_answer(start, kind)
        finally:
            self.is_waiting = False
        self._remember(sentence, text)
        if self.log is not None:  # never what the user said
            self.log.write(
                "gespraech",
                nr=len(self.turns),
                woerter=len(text.split()),
                sekunden=round(self.clock() - start, 1),
                wie=how or "antwort",
            )
        return self._result(text, how)

    def _rest(self, kind: str) -> str:
        """What the user said since their answer seemed to be over."""
        return (
            self._whole_answer(self.clock(), kind, rest_only=True)[0]
            if self.talking() or not self._inbox.empty()
            else ""
        )

    def _remember(self, sentence: str, text: str) -> None:
        if not sentence and self.turns:
            question, answer = self.turns[-1]
            self.turns[-1] = (question, f"{answer} {text}".strip())
        else:
            self.turns.append((sentence, text))

    def _result(
        self, text: str, how: str, template: str = "Der Nutzer antwortet: «{text}».{weiter}"
    ) -> str:
        if not text and self._kind == "aufgabe" and self._still_working + 1 < SILENT_LOOKS:
            self._still_working += 1
            return IS_WORKING.format(s=round(WORKING_SILENTLY_S))
        if not text:
            self._silent = 2 if self._kind == "aufgabe" else self._silent + 1
            if self._silent > 1:
                self.finish()
            return NOTHING_SAID[min(self._silent, 2) - 1].format(s=round(SILENT_S))
        self._silent = self._still_working = 0
        if self._is_over(text):
            self.finish()
            return ENOUGH.format(
                text=text,
                rueck=QUIZ_RESULT
                if self._kind == "abfragen"
                else FEEDBACK + (ABOUT_THE_TASK if self._had_task else ""),
            )
        now_a_task = (
            NOW_A_TASK
            if self._kind == "gespraech" and not self._had_task and len(self.turns) == TASK_AFTER
            else ""
        )
        return (
            STILL_TALKING.format(text=text)
            if how == "redet noch"
            else template.format(
                text=text, weiter=AT_THE_TASK if self._kind == "aufgabe" else GO_ON + now_a_task
            )
        )

    def _is_over(self, text: str) -> bool:
        """Does the user want to stop? In a task "Fertig" or "I'm done" means that it is solved."""
        return wants_to_stop(text) and not (
            self._kind == "aufgabe" and _SOLVED.search(norm(re.sub(r"[’']", " ", text)))
        )

    def _say(self, sentence: str) -> bool:
        """False: the user went on talking before a word of it could be heard, the question no
        longer fits.
        """

        def show(_: str = "") -> None:  # stays there while the user answers
            self.send({"art": "sage", "text": sentence, "haelt": True})

        voice = self.voice
        is_loud = getattr(voice, "is_on", True) and not getattr(voice, "muted", False)
        if is_loud and getattr(voice, "shows_along", False):
            voice.say(sentence, show=show)
        else:
            show()
            if is_loud:
                voice.say(sentence)
        speaking, sounding, has_begun = (
            getattr(voice, "speaking", None),
            getattr(voice, "sounding", None),
            False,
        )
        # if the user presses the key or calls Morph, the voice falls silent by itself (fall_silent)
        while is_loud and speaking is not None and speaking.is_set():
            self._check_stop()
            has_begun = has_begun or sounding is not None and sounding.is_set()
            # the voice was still waiting because the user was talking
            if getattr(voice, "is_waiting", False) and not self._inbox.empty():
                voice.silence()
                return has_begun
            self.sleep(POLL_S)
        return True

    def _check_stop(self) -> None:
        if self.stop.is_set():
            self.finish()
            raise TalkStopped

    def _whole_answer(self, start: float, kind: str, rest_only: bool = False) -> tuple[str, str]:
        """(the whole answer, how it ended: "", "nichts" or "redet noch").

        rest_only: the user said something already, maybe nothing more comes.
        """
        parts = []
        while True:
            self._check_stop()
            if self._again:
                self._again = False
                self._say(self._question)
                start = self.clock()
            try:
                parts.append(self._inbox.get_nowait())
                continue
            except queue.Empty:
                pass
            now, is_talking = self.clock(), self.talking()
            if now - start > LONGEST_CALL_S:
                return (self._text(parts), "redet noch") if parts else ("", "nichts")
            if not is_talking:
                if parts and now - parts[-1][0] > self._quiet_needed(parts, kind):
                    return self._text(parts), ""
                if not parts and (
                    rest_only
                    or now - start > (WORKING_SILENTLY_S if kind == "aufgabe" else SILENT_S)
                ):
                    return "", "nichts"
            self.sleep(POLL_S)

    @staticmethod
    def _text(parts: list) -> str:
        return " ".join(text for _, text, *_ in parts)

    def _quiet_needed(self, parts: list, kind: str) -> float:
        """How long it has to be quiet after the last word for the answer to be over."""
        _, last, with_key, _ = parts[-1]
        if self._is_over(last) or with_key and not is_thinking(last):
            return QUIET_KEY_S
        if is_thinking(last):
            return QUIET_THINKING_S
        words = norm(last).split()
        if (
            words
            and words[-1] in GOES_ON_AFTER
            or last.rstrip().endswith((",", "-", "–", "…", "...", ":"))
        ):
            return QUIET_UNFINISHED_S
        return QUIET_S.get(kind, QUIET_S["gespraech"])
