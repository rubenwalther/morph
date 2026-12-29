"""Morph recognises long tasks by itself, without anybody calling them that and without asking
first.

The one way to stay at it, however it is said: "Bleib dran", "... und hör nicht auf, bis es klappt",
"Zieh das durch", "Langer Auftrag: ...". Only the explicit persistent mode goes further, without a
limit for time and costs.

Every task begins as an ordinary one. It becomes a long one as soon as one of these is true: Claude
reports its steps with `stand` (usually in its first answer already, together with the first
action), it hits the time limit, or the user says "Bleib dran". If the sentence sounds like it
("alle Rechnungen ... in eine Tabelle"), Claude gets half a sentence along with it; if it takes
unexpectedly long, the program reminds Claude once. That never costs a round of its own.

Then it goes on in rounds (long_task.py, with its limits) until everything is done and the result
has been checked. This gives no rights: the task keeps those it had, and if the user is no longer
watching, every card waits. If it came without the key, Morph asks once at the end of the usual time
whether to stay at it.
"""

from __future__ import annotations

import re
import time
from typing import Any

from ..common.texts import T
from ..language.understanding import ONLY_MENTIONED
from .long_task import NO_WAY_OUT, Progress, gives_up

# this long and this many actions without a plan: then it is a longer task, and Claude is told once
REMIND_AFTER_S, REMIND_FROM = 40.0, 8
FRESH_S = 600.0  # this long after the end "Bleib dran" still means the last task

# What certainly sounds like several steps. In doubt it does not: Claude notices by itself too, and
# a short task should stay short
_WORK = (
    r"(?:sortier|umbenenn|benenn|durchgeh|geh|prüf|kontrollier|les|lies|zusammenfass|fass|"
    r"übersetz|konvertier|wandl|herunterlad|lad|kopier|verschieb|trag|eintrag|füll|ausfüll|"
    r"beantwort|bewert|"
    r"such|find|sammel|sammle|list|schreib|vergleich|recherchier|sort|renam|check|review|read|"
    r"summari[sz]|translat|convert|download|copy|mov|fill|answer|collect|compar|research|"
    r"go\s+through)\w*"
)
_MANY = (
    r"\b(?:alle[nr]?|jede[nrsm]?|sämtliche[nr]?|all(?:\s+(?:the|my|of))?|every|"
    r"each)\b(?!\s+(?:\w+\s+)?(?:fenster|tabs?|programme|bildschirme|windows|apps|screens|"
    r"zeichnungen|drawings)\b)"
)
_SIGNS = [
    re.compile(match, re.I)
    for match in (
        rf"\b{_WORK}\b.{{0,60}}{_MANY}\s+\w+",
        rf"{_MANY}\s+\w+.{{0,60}}\b{_WORK}\b",
        r"\b(?:nacheinander|eine[nrs]?\s+nach\s+(?:der|dem)\s+ander\w*|der\s+reihe\s+nach|"
        r"one\s+(?:by|after)\s+(?:one|the\s+other|another))\b",
        rf"\b{_WORK}\b.*\b(?:und|and)\b.*\b(?:in|als|into|as)\s+(?:eine[nr]?|die|meine|a|an|the|"
        rf"my)\s+(?:\w+\s+)?(?:tabelle|liste|excel\w*|übersicht|dokument|word\w*|table|list|"
        rf"spreadsheet|sheet|overview|document)\b",
        r"(?=(?:\S+\s+){14,}).*(?:\b(?:dann|danach|anschliessend|zum\s+schluss|then|after\s+that|"
        r"finally)\b.*){2,}",
    )
]
_ONLY_TALK = re.compile(
    r"\b(?:lies|read)\b.*\b(?:vor|aloud|out\s+loud)\b|^\W*(?:erklär|explain|was|wie|warum|wieso|"
    r"what|how|why)\w*\b",
    re.I,
)
HINT = (
    "\n(Hinweis des Programms: Das klingt nach mehreren Schritten. In Ihrer ersten Antwort ein "
    "halber Satz, was Sie vorhaben und dass es dauert, dazu `stand` mit den Schritten und gleich "
    "der erste Handgriff.)"
)
HINT_STAY = (
    "\n(Hinweis des Programms: Der Nutzer will, dass Sie dranbleiben, bis es geschafft ist. "
    "Klappt ein Weg nicht, nehmen Sie einen anderen, statt aufzuhören; braucht es mehrere "
    "Schritte, melden Sie sie mit `stand`.)"
)
REMINDER = (
    "[Hinweis des Programms] Dieser Auftrag wird länger: Rufen Sie zusammen mit dem "
    "nächsten Handgriff `stand` auf, mit dem, was erledigt und was noch offen ist. Sind es "
    "immer dieselben Handgriffe, machen Sie den Rest in einer `folge`."
)


def sounds_long(text: str) -> bool:
    return (
        len(text.split()) >= 5
        and not ONLY_MENTIONED.search(text)
        and not _ONLY_TALK.search(text)
        and any(sign.search(text) for sign in _SIGNS)
    )


class LongWork:
    """d: the main program.

    Everything here runs in the thread of the task; stay() and remind() come from outside.
    """

    def __init__(self, morph: Any) -> None:
        self.d = morph
        self.stays = False  # "Bleib dran" for this task
        self.question = ""  # "Soll ich dranbleiben?", after the closing sentence
        self._with_key, self._has_reminded, self._since, self._heard = False, True, 0.0, ""
        self._users_words = ""  # the user's last task if it was given with the key or typed
        # the entry in the history that a chat requested: a word of the user does not make Morph
        # stay at it, because they were never the user's words
        self._from_chat: tuple | None = None

    # -- a task -----------------------------------------------------------------------------------
    def _can(self) -> bool:
        morph = self.d
        return (
            getattr(morph, "long_task", None) is not None
            and morph.way != "lokal"
            and not getattr(morph, "_routine_running", False)
            and morph.tools.task.permission is None
            and not getattr(morph.chat, "task_from_chat", False)
        )

    def run_task(self, text: str, circled: Any = None, stays: bool = False) -> Any:
        """stays: the user already asked for it in this sentence (with the key or typed)."""
        morph = self.d
        self.stays, self.question, self._with_key = (
            False,
            "",
            getattr(morph, "_task_with_key", False) is True,
        )
        self._users_words = text.strip() if self._with_key else ""
        if circled is None and self._can() and morph._without_limits():
            return self._run_persistent(text)
        if (stream := getattr(morph, "stream", None)) is not None:
            stream.start_task(
                getattr(morph.voice, "shows_along", False)
                and morph.way != "lokal"
                and not morph.chat.task_from_chat
            )
        if not self._can():
            outcome = morph.brain.run_task(text, marking=circled)
            # otherwise it would be in the history for ten minutes as a sentence of the user
            if (
                getattr(morph.chat, "task_from_chat", False)
                and morph.brain.history
                and morph.brain.history[-1][1] == text
            ):
                morph.brain.history[-1] = (
                    morph.brain.history[-1][0],
                    f"(verlangte ein Chat, nicht er selbst) {text}",
                    *morph.brain.history[-1][2:],
                )
                self._from_chat = morph.brain.history[-1][:2]
            return outcome
        self.stays, self._has_reminded, self._since = stays, False, time.monotonic()
        morph.long_task.begin(text)
        is_finished = False
        try:
            hint = HINT_STAY if stays else HINT if sounds_long(text) else ""
            outcome = morph.brain.run_task(text + hint, marking=circled)
            if hint and morph.brain.history:
                morph.brain.history[-1] = (
                    morph.brain.history[-1][0],
                    text,
                    *morph.brain.history[-1][2:],
                )
            outcome = self._done_anyway(outcome) or (
                self._rounds(text, first=outcome)
                if self._goes_on(outcome)
                else self._done_anyway(outcome, checked=False) or outcome
            )
            is_finished = outcome.kind == "fertig"
            return outcome
        finally:
            self._has_reminded = True
            morph.long_task.let_go(is_finished)

    def _run_persistent(self, text: str) -> Any:
        """Persistent mode: every task until it is done, without a limit for time, rounds and costs
        per task.
        """
        morph = self.d
        if (stream := getattr(morph, "stream", None)) is not None:
            stream.start_task(False)  # many rounds: Morph only talks at the end
        history = list(morph.brain.history)
        try:
            outcome = self._awake(lambda: morph.long_task.run(text, persistent=True), history, text)
        finally:
            morph._show_persistent()
        if (rounds := len(morph.long_task.results)) > 1:
            morph.log.write(
                "persistent", art=outcome.kind, durchgaenge=rounds, usd=round(outcome.usd, 4)
            )
        return outcome

    def _awake(self, run: Any, history: list, text: str) -> Any:
        """Several rounds, and the PC does not fall asleep meanwhile.

        Returns a result like that of a single task; the history keeps the user's sentence, not the
        instructions per round.
        """
        from dataclasses import replace

        morph = self.d
        keep_awake = getattr(getattr(morph, "windows", None), "keep_awake", lambda an: None)
        morph.log.write("wach_halten", ok=keep_awake(True))  # ok False: Windows refused
        try:
            kind, sentence = run()
        finally:
            keep_awake(False)
        results = morph.long_task.results
        morph.brain.history = (history + [(time.monotonic(), text, sentence)])[-3:]
        api_values = [outcome.api_value for outcome in results if outcome.api_value is not None]
        totals = {
            name: sum(getattr(outcome, name) for outcome in results)
            for name in ("rounds", "usd", "seconds", "tokens_in", "tokens_out")
        }
        return replace(
            results[-1],
            kind=kind,
            text=sentence,
            api_value=sum(api_values) if api_values else None,
            **totals,
        )

    def _done_anyway(self, outcome: Any, checked: bool = True) -> Any:
        """Claude reported that everything is done, and then the round ended at a limit or with an
        error: there is nothing left to do, so it counts as done. Otherwise None.

        checked False: nothing is open any more, only the look at the result was missing. If it went
        on working after the report, the report no longer counts (long_task.is_outdated).
        """
        from dataclasses import replace

        morph, long_task = self.d, self.d.long_task
        progress = long_task.progress
        is_done = (
            progress.is_finished
            or not checked
            and outcome.kind != "abgelehnt"
            and (progress.done or progress.waiting)
            and not progress.open
        )
        if (
            outcome.kind in ("fertig", "gestoppt")
            or morph.stop.is_set()
            or not (long_task.is_ordinary and is_done)
            or long_task.is_outdated(outcome)
        ):
            return None
        self.question = ""
        morph.log.write(
            "getan_trotz",
            art=outcome.kind,
            erledigt=len(long_task.progress.done),
            wartet=len(long_task.progress.waiting),
        )
        kind, sentence = long_task.finish(outcome)
        # otherwise Claude would read with the next sentence that it had not been finished
        if morph.brain.history:
            morph.brain.history[-1] = (*morph.brain.history[-1][:2], sentence)
        return replace(outcome, kind=kind, text=sentence)

    def _goes_on(self, outcome: Any) -> bool:
        """After the first round: is there still something to do, and may Morph stay at it?"""
        morph, long_task = self.d, self.d.long_task
        if (
            morph.stop.is_set()
            or outcome.kind in ("gestoppt", "abgelehnt")
            or any(phrase in outcome.text for phrase in ("Kostengrenze", "Kontingent ist gerade"))
            or (outcome.kind == "grenze" and not outcome.rounds)
        ):
            return False
        if outcome.kind == "fehler" and any(phrase in outcome.text for phrase in NO_WAY_OUT):
            return False
        # the program is waiting next to it, and then it goes on by itself
        if outcome.kind == "fertig" and long_task.waits_for == "danach":
            return False
        has_open_steps = (
            long_task.is_ordinary
            and bool(long_task.progress.open)
            and not long_task.progress.is_finished
            and not long_task.is_quietly_done()
        )
        gave_up = (
            self.stays
            and outcome.kind == "fertig"
            and not (long_task.is_ordinary and not has_open_steps)
            and gives_up(outcome.text)
            and not long_task.may_ask_back()
        )
        if not (
            has_open_steps
            or outcome.kind == "grenze"
            or gave_up
            or outcome.kind == "fehler"
            and self.stays
        ):
            return False
        if self._with_key or self.stays:
            return True
        # if Claude asked something itself, that is the question
        self.question = "" if outcome.text.rstrip(' "»”)').endswith("?") else T("lang.soll_ich")
        return False

    def _rounds(self, text: str, first: Any = None, last: str = "") -> Any:
        """The rest in further rounds (long_task.py, with its limits)."""
        morph, long_task = self.d, self.d.long_task
        long_task.become_long()
        if first is not None and not morph.tools.activity.was_announced:
            morph.say_it_takes(T("lang.laenger"))
        self._heard = ""
        if (stream := getattr(morph, "stream", None)) is not None:
            # what could be heard of its last sentence already
            if first is not None and stream.has_spoken_in_task:
                self._heard = (
                    " ".join(first.text.split()).removesuffix(stream.remaining(first.text)).strip()
                )
            stream.start_task(False)  # many rounds: Morph only talks at the end
        try:
            outcome = self._awake(
                lambda: long_task.run(first=first, last=last),
                list(morph.brain.history)[: -1 if first is not None else None],
                text,
            )
        finally:
            if morph.is_persistent():  # the figure then shows which attempt it was
                morph._show_persistent()
        morph.log.write(
            "lang",
            art=outcome.kind,
            durchgaenge=len(long_task.results),
            offen=len(long_task.progress.open),
            erledigt=len(long_task.progress.done),
            wartet=len(long_task.progress.waiting),
        )
        return outcome

    def unsaid(self, text: str) -> str:
        """The part of the question that nobody has heard yet."""
        text = " ".join(text.split())
        return text.removeprefix(self._heard).strip() if self._heard else text

    # -- "Bleib dran" -----------------------------------------------------------------------------
    def stay(self) -> None:
        """While it is working: it applies to this task. It gives no additional rights."""
        self.stays = True

    def last_task(self, was_paused: bool = False) -> tuple[str, str, Progress | None] | None:
        """(task, what came of it, progress if something was left open) of the task that has just
        ended; None if it was too long ago.

        was_paused: the unfinished one, however long ago that is, even before a restart ("Langer
        Auftrag weiter").
        """
        history, progress = (
            getattr(getattr(self.d, "brain", None), "history", None),
            self.d.long_task.paused() if getattr(self.d, "long_task", None) is not None else None,
        )
        if was_paused:
            return (
                None
                if progress is None
                else (
                    progress.goal,
                    history[-1][2] if history and history[-1][1].strip() == progress.goal else "",
                    progress,
                )
            )
        if (
            not history
            or time.monotonic() - history[-1][0] > FRESH_S
            or tuple(history[-1][:2]) == self._from_chat
        ):
            return None
        return (
            history[-1][1],
            history[-1][2],
            progress if progress is not None and progress.goal == history[-1][1].strip() else None,
        )

    def was_left_unfinished(self) -> bool:
        """Did the last task stop before everything was done?"""
        before = self.last_task()
        return before is not None and before[2] is not None

    def go_on(self, sentence: str, was_paused: bool = False) -> Any:
        """ "Bleib dran" after the end: the last task goes on where it stopped.

        None if there is none.
        """
        morph = self.d
        if (before := self.last_task(was_paused)) is None or not self._can():
            return None
        goal, outcome_text, progress = before
        self.stays, self.question, self._has_reminded = True, "", True
        morph.long_task.begin(goal)
        morph.long_task.become_long(progress)
        if progress is not None:
            morph.long_task._previous = None  # this was the paused one itself
        if morph.brain.history and morph.brain.history[-1][1].strip() == goal.strip():
            morph.brain.history = morph.brain.history[:-1]
        # the words from then still count: which commands did the user name? If they came without
        # the key it may have been a video
        morph.tools.hear(goal if goal.strip() == self._users_words else sentence)
        is_finished = False
        try:
            outcome = self._rounds(
                goal,
                last=f"{outcome_text}\nDer Nutzer sagt dazu: «{sentence}» Sehen Sie nach, was "
                f"noch fehlt.".strip(),
            )
            is_finished = outcome.kind == "fertig"
            return outcome
        finally:
            morph.long_task.let_go(is_finished)

    # -- asked by the tools -----------------------------------------------------------------------
    def remind(self) -> str:
        """For Claude with the next result: it has been taking longer, and there is still no plan.

        At most once per task.
        """
        self.d.long_task.tick()
        tools = self.d.tools
        if (
            self._has_reminded
            or self.d.long_task.is_at_it
            or len(tools.done) < REMIND_FROM
            or time.monotonic() - self._since - tools.outside_time() < REMIND_AFTER_S
        ):
            return ""
        self._has_reminded = True
        self.d.log.write("lang_erinnert", handgriffe=len(tools.done))
        return REMINDER
