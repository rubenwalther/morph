"""The spoken yes to a whole routine, without the talk key.

One yes lets a routine send and delete without a card, so it has to be the user's own. The rules:

- Morph first says what will go out or be deleted, and how often at most. A yes counts only if it
  began after that announcement had been heard to its end, and within ANSWER_WINDOW_S.
- Within that time the yes needs no name, but then it has to be a clear one: "okay" and "right" are
  said to other people too. It has to stand alone: "yes, but ..." is a correction.
- Nothing else on the PC may have said it: no video, no call and not Morph's own voice. While music
  plays, it needs Morph's name.
- Then Morph repeats in one sentence what it will do and waits for STOP_PAUSE_S of quiet. Whatever
  is said until then, except another yes, calls the start off.

All of this holds only with "cards only for what matters" (settings, [freigabe] karten). With cards
for everything, and with "always listen" or a connected chat, a yes needs the key, typing or a
click. Those start the routine at once, as they always did (routines.py).
"""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from ..common import texts
from ..common.texts import T
from ..language.understanding import (
    is_rather_not,
    is_to_wait,
    is_yes_to_plan,
    is_yes_without_key,
    no_to_offer,
    norm,
    without_wake_word,
)
from ..safety.free_hand import stop_asking
from ..safety.routine_permission import OPEN_S, PendingStart
from .shared import Shared

if TYPE_CHECKING:
    from ..safety.routine_permission import Plan

ANSWER_WINDOW_S = 20.0  # so long a yes counts after the announcement
JUST_BEFORE_S = 3.0  # a yes that began so shortly before its end was meant for it: say it again
STOP_PAUSE_S = 2.0  # so long it has to be quiet before the routine starts
START_PATIENCE_S = 40.0  # if it never gets quiet, the routine does not start
QUESTION_OPEN_S = 60.0  # so long another question of Morph's waits for its answer
LOOK_AGAIN_S = 0.05
ECHO_S = 1.0  # so long Morph's own voice can still be heard in the room
YES_WORDS = ("ja", "jawohl", "yes")
BRAKES = frozenset({"nein", "nicht", "warte", "halt", "stopp", "no", "not", "wait", "stop"})


class PlanConsent(Shared):
    """Decides whether a spoken yes starts the routine that has just been talked through."""

    # -- The announcement ----------------------------------------------------------------------
    def _plan_waits_for_silence(self, plan: Plan) -> None:
        """The program is announcing the plan. The time for the yes begins when the voice ends."""
        plan.announced_at, plan.awaits_silence = None, True
        plan.voice_cuts = self._voice_cuts()
        self._plan_announced()  # with the voice switched off, the sentence is already there

    def _plan_announced(self) -> None:
        """Called whenever the voice ends: was that the end of the announcement?"""
        plan = self.plan
        if plan is None or not plan.awaits_silence or self.voice.speaking.is_set():
            return
        plan.awaits_silence = False
        if plan.voice_cuts != self._voice_cuts():
            return  # cut short, so nobody heard it to its end
        plan.announced_at = time.monotonic()
        if self._plan_takes_voice(plan):
            self._listen_without_name(ANSWER_WINDOW_S)

    def _voice_cuts(self) -> int:
        return getattr(self.voice, "cuts", 0)

    def _listen_without_name(self, seconds: float) -> None:
        if self.ear is None or not self._ear_should_listen():
            return
        self._awake_from = time.monotonic()
        self._awake_until = self._awake_from + seconds
        self.figure.awake(seconds)

    # -- What is said to it --------------------------------------------------------------------
    def _plan_takes_voice(self, plan: Plan) -> bool:
        """Can this plan be answered by voice alone at all?"""
        return (
            plan.rules is not None
            and time.monotonic() - plan.since <= OPEN_S
            and self.only_important()
            and not self.always_listens()
            and not self.chat.needs_cards()
        )

    def _plan_question_is_latest(self, plan: Plan) -> bool:
        """Does an answer now belong to the plan, and not to something Morph asked after it?

        Asked at the same moment counts as after it: the clock of Windows moves in steps of 16 ms.
        """
        offer = self.everyday.offer
        asked_at = max(self._open_question[1], -1e9 if offer is None else offer[0])
        return asked_at < plan.since or time.monotonic() - asked_at > QUESTION_OPEN_S

    def _plan_hears(self, text: str, with_key: bool, own_voice: bool) -> bool:
        """Every sentence while a plan waits. True: it was an answer to it, and is settled here."""
        plan = self.plan
        if plan is None or self.is_busy():
            return False
        after_name = without_wake_word(text, self.config["ohr"]["weckwoerter"])
        sentence = text if after_name is None else after_name
        began = getattr(self.ear, "began_at", {}).get(getattr(self, "_sentence_number", None))
        if plan.starting is not None:
            return self._heard_before_start(plan, sentence, began, with_key, own_voice)
        if (
            with_key
            or began is None
            or self._sentence_overheard
            or not self._plan_takes_voice(plan)
        ):
            return False
        if not self._plan_question_is_latest(plan):
            return False
        if after_name is None:
            return self._unnamed_answer(plan, sentence, began, own_voice)
        return self._named_answer(plan, sentence, began, own_voice)

    def _named_answer(self, plan: Plan, sentence: str, began: float, own_voice: bool) -> bool:
        if not is_yes_to_plan(sentence) or stop_asking(sentence):
            return False
        reason = self._why_not_the_user(sentence, began, True, own_voice)
        in_time = self._in_answer_window(plan, began)
        self._log_plan_yes(plan, True, reason, in_time)
        if reason or not in_time:
            self._ask_plan_again(plan, reason, announce=not in_time)
        else:
            self._start_plan_soon(plan, sentence)
        return True

    def _unnamed_answer(self, plan: Plan, sentence: str, began: float, own_voice: bool) -> bool:
        """Whatever does not count is only shown: perhaps it was not the user at all."""
        ready = plan.announced_at
        if ready is None or not ready - JUST_BEFORE_S <= began < ready + ANSWER_WINDOW_S:
            return False
        words = norm(sentence).split()
        if began < ready and own_voice and words and words[-1] in YES_WORDS:
            reason = T("karte.zugleich")  # without a headset both voices are in one recording
        elif not is_yes_to_plan(sentence):
            return False
        else:
            reason = self._why_not_the_user(sentence, began, False, own_voice)
            if not reason and began < ready:
                reason = T("plan.too_early")
            elif not reason and not self._is_clear_yes(sentence):
                reason = T("plan.clear_yes")
        self._log_plan_yes(plan, False, reason, began >= ready)
        if reason:
            self.bubble(reason, readable=True)
            self._show_plan_button()
        else:
            self._start_plan_soon(plan, sentence)
        return True

    @staticmethod
    def _is_clear_yes(sentence: str) -> bool:
        return is_yes_without_key(sentence) and norm(sentence).split()[0] in YES_WORDS

    @staticmethod
    def _in_answer_window(plan: Plan, began: float) -> bool:
        ready = plan.announced_at
        return ready is not None and ready <= began < ready + ANSWER_WINDOW_S

    def _log_plan_yes(self, plan: Plan, named: bool, reason: str, in_time: bool) -> None:
        counts = in_time and not reason
        routine = plan.routine["name"]
        self.log.write(
            "plan_yes", ablauf=routine, counts=counts, named=named, in_time=in_time, reason=reason
        )

    def _why_not_the_user(self, sentence: str, began: float, named: bool, own_voice: bool) -> str:
        """What the user is told if something else may have said this yes. Empty: it was theirs."""
        source, program = self._surely_the_user(sentence, own_voice)
        if not source:
            source, program = self._in_a_call()
        listener = self.approval_card.listener
        if not source and not named and listener is not None:
            sound, playing = listener.in_the_room(began)
            if sound == "musik":
                source, program = sound, playing
        name = program.removesuffix(".exe").capitalize()
        match source:
            case "":
                return ""
            case "stimme":
                return T("karte.zugleich")
            case "ton":
                return T("karten.ton", programm=name)
            case "musik":
                return T("karten.musik", programm=name)
            case "anruf":
                return T("plan.in_call", programm=name)
        return T("karten.ton_unklar", taste=self.approval_card.key_name)

    def _ask_plan_again(self, plan: Plan, reason: str, announce: bool) -> None:
        """The user meant yes, but it does not count. Say why and listen once more."""
        if self.voice.speaking.is_set():
            self.fall_silent()
        plan.since = time.monotonic()
        parts = [reason or T("plan.ask_again")]
        if announce:
            parts.append(plan.announcement())
        self.reply(" ".join(parts))
        self._show_plan_button()
        self._plan_waits_for_silence(plan)

    # -- The start -----------------------------------------------------------------------------
    def _start_plan_soon(self, plan: Plan, text: str) -> None:
        """The yes counts. Repeat in one sentence what will happen, then leave time for a "stop"."""
        if self.voice.speaking.is_set():
            self.fall_silent()
        self._last_seen = time.monotonic()
        plan.starting = start = PendingStart(text, getattr(self, "_stops", 0), self._voice_cuts())
        self.reply(plan.confirmation())
        wait_and_start = texts.keeping_language(self._start_plan_after_pause)
        threading.Thread(target=wait_and_start, args=(plan, start), daemon=True).start()

    def _heard_before_start(
        self, plan: Plan, sentence: str, began: float | None, with_key: bool, own_voice: bool
    ) -> bool:
        """Something was said between the yes and the start."""
        if is_yes_to_plan(sentence):
            return not with_key  # it has counted already; with the key it starts at once
        if not with_key and began is not None and self._only_own_voice(sentence, began, own_voice):
            return False
        plan.starting = None
        self.log.write("plan_not_started", why="something was said")
        if no_to_offer(sentence) == "" or is_rather_not(sentence):
            self.plan = None
            self.reply(T("plan.verworfen"))
            return True
        if is_to_wait(sentence):
            plan.since = time.monotonic()
            self.bubble(T("karte.ich_warte"), readable=True)
            self._plan_waits_for_silence(plan)
            return True
        self._say_not_started(plan)
        if began is not None:
            self._awake_from = min(
                self._awake_from, began
            )  # it may be a correction, without the name
        return False

    def _only_own_voice(self, sentence: str, began: float, own_voice: bool) -> bool:
        """Is this just Morph's confirmation, coming back through the microphone?

        The recognition may get some words of the echo wrong, so most of them are enough. In doubt
        it was somebody else, and the start is called off.
        """
        if not (own_voice or self.voice.speaking.is_set()):
            return False
        spoken = set(norm(" ".join(self.voice.words_since(began - ECHO_S))).split())
        heard = norm(sentence).split()
        foreign = [word for word in heard if word not in spoken]
        return len(foreign) * 2 < len(heard) and not BRAKES.intersection(foreign)

    def _say_not_started(self, plan: Plan) -> None:
        self.bubble(T("plan.not_started"), readable=True)
        self._show_plan_button()
        self._plan_waits_for_silence(plan)

    def _start_plan_after_pause(self, plan: Plan, start: PendingStart) -> None:
        quiet = False
        try:
            quiet = self._quiet_before_start(plan, start)
        finally:  # after an error it does not start, and says so
            self._start_plan_if(quiet, plan, start)

    def _start_plan_if(self, quiet: bool, plan: Plan, start: PendingStart) -> None:
        with self._sentence_lock:  # like a sentence: otherwise a second task could begin beside it
            if self.plan is not plan or plan.starting is not start or self._ended:
                return  # stopped, declined, corrected, or started with the key in the meantime
            plan.starting = None
            self._awake_until = 0
            self.figure.no_longer_awake()
            taken = self.is_busy() or self.approval_card.open or self.chat.needs_cards()
            begun = False
            try:
                if quiet and not taken:
                    self._sentence_number = self._sentence_end_now = None
                    self._sentence_overheard, self._with_key_now = False, True
                    self._plan_begins(plan, start.text, stops_before=start.stops)
                    begun = True
            finally:
                if not begun:
                    self.log.write("plan_not_started", quiet=quiet, taken=taken)
                    self._say_not_started(plan)

    def _quiet_before_start(self, plan: Plan, start: PendingStart) -> bool:
        """Wait until nobody has spoken for STOP_PAUSE_S. False: called off, or it never got quiet.

        A "stop" becomes a sentence only a moment after the word, so whatever the ear is still
        working on counts as speaking.
        """
        give_up_at = time.monotonic() + START_PATIENCE_S
        quiet_since: float | None = None
        while plan.starting is start and time.monotonic() < give_up_at:
            now = time.monotonic()
            if self._voice_cuts() != start.voice_cuts or self._stopps_since(start):
                return False  # somebody talked over it, or closed the bubble
            if self.voice.speaking.is_set() or self._someone_may_speak():
                quiet_since = None
            elif quiet_since is None:
                quiet_since = now
                self._listen_without_name(STOP_PAUSE_S)
            elif now - quiet_since >= STOP_PAUSE_S:
                return True
            time.sleep(LOOK_AGAIN_S)
        return False

    def _stopps_since(self, start: PendingStart) -> bool:
        return getattr(self, "_stops", 0) != start.stops

    def _someone_may_speak(self) -> bool:
        """Also true while the microphone delivers nothing: then nobody would hear a "stop"."""
        return self.ear is None or self.ear.deaf() or self.ear.talking() or self.user_is_talking()
