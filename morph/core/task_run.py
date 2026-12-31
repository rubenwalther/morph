"""One task from beginning to end: handing it to Claude, and what happens afterwards."""

from __future__ import annotations

import contextlib
import threading
import time
from typing import TYPE_CHECKING

from ..audio import language_choice, unanswered_calls
from ..audio.voice import wants_to_hear
from ..common import configuration
from ..common import texts as textmodul
from ..common.event_log import place_of
from ..common.texts import T, current_language, translate
from ..safety.free_hand import gives_more_rights
from ..tools.errors import Stopped
from .console import result_name, say
from .fixed_commands import QUESTIONS

if TYPE_CHECKING:
    from ..language.understanding import Command
    from ..safety.routine_permission import Permission, Plan

# from tasks this long on, the figure draws a check mark; for short ones it is annoying
CHECK_MARK_AFTER_S = 20.0


def is_only_ok(text: str) -> bool:
    """Claude has nothing to say: the result can be seen or heard anyway."""
    return text.strip(" .!").lower() in ("ok", "okay")


class TaskRun:
    """Runs a task, shows its end and cleans up after it."""

    def _go_on_building(self) -> bool:
        """Does this task begin while they are building together?

        Then what is on the board already stays.
        """
        building = self.tools.features.building_together
        return building is not None and building.goes_on()

    # -- tasks ------------------------------------------------------------------------------------
    def run_task(
        self,
        text: str,
        command: Command = None,
        marking: tuple[int, int, int, int] | None = None,
        short: str | None = None,
        teaches: str | bool = False,
        routine: bool = False,
        plan: Plan | None = None,
        permission: Permission | None = None,
        stops_before: int | None = None,
    ) -> None:
        """Start a task in a thread of its own.

        short: what stays of it in the conversation (instructions for routines are long). teaches:
        this task teaches Morph the routine of this name. routine: a learned routine with details it
        may ask for. plan: it is only talked through first. permission: the yes to this plan
        (routine_permission.py). stops_before: how many stops there had been when the user agreed.
        One since then wins.
        """
        # something noted, and an emergency stop has just come: it would not count otherwise
        if self.everyday.is_overtaken() or self.taken_back() or getattr(self, "_ended", False):
            return
        unanswered_calls.watch_of(self).something_follows()
        # "Long task: ...": the same way as "... and keep at it"
        if (
            keeps := command is not None
            and command.kind == "dauer"
            and bool(command.parts[0])
            and self.way != "lokal"
        ):
            text, command = command.parts[0], None
        # every other task ends the talking through: a later "Do it" then no longer means this plan
        self.plan = plan
        only_talk = bool(teaches or plan is not None)
        self.tools.task.just_shown = "" if self.chat.task_from_chat else self._just_shown()
        sentence_end, self._sentence_end_now = getattr(self, "_sentence_end_now", None), None
        # For countdown_nur_mit_taste: how this task came. Remembered at the start, not at the last
        # sentence: a sentence that comes during the task ("I'm still busy") changes nothing about
        # it. Unknown means: not with the key. A task for learning holds texts from other windows:
        # never with the rights of the key.
        self._task_with_key, self._with_key_now = (
            getattr(self, "_with_key_now", False) is True and not only_talk,
            False,
        )
        self._task_overheard, self._sentence_overheard = self._sentence_overheard, False
        self._keeps_at_it = False
        self._start_stopwatch(sentence_end)
        self._last_language = language = (
            textmodul.sentence_language()
            or language_choice.for_sentence(short or text, textmodul.base_language())
        )
        self._answer_language_known = False

        # answer, voice, board, card and question back: all of them ask texts.current_language()
        def in_this_language() -> None:
            textmodul.for_task(language)
            try:
                work()
            finally:
                textmodul.for_task(None)

        self._choice = thinking = self._thinking_for(self.once_more.meaning(short or text))

        entry = self.for_app.task_started(
            getattr(permission, "title", "") or short or text,
            marking is None
            and permission is None
            and not teaches
            and not self.chat.task_from_chat
            # "Once more" counts like the key: a "yes to everything"
            # from the room would only get its rights there
            and (self._task_with_key or not gives_more_rights(short or text)),
        )

        def work() -> None:
            threading.current_thread().eintrag = entry  # for app_feed.task_result
            self._task_asked_at = (
                time.monotonic()
                if wants_to_hear(short or text) or command is not None and command.kind in QUESTIONS
                else -1e9
            )
            try:
                # first: a fixed command must never inherit the permission of the last task
                self.tools.task.teaches_routine, self._routine_running = teaches, routine
                self.tools.task.plan, self.tools.task.permission = plan, permission
                # an earlier "do it yourself" was for the last one
                self.tools.note_free_hand(
                    ""
                    if only_talk or routine or permission is not None or self.chat.task_from_chat
                    else short or text,
                    self._task_with_key,
                    self.everyday.only_answers(short or text),
                )
                # "Yes to everything, but not Lea's": say at once that Morph will go on asking
                if (free_hand := self.tools._free_hand_said) is not None and free_hand.unclear:
                    self.bubble(T("blase.zu_allem_unklar"))
                # "Work through the note", "Explain point 2 to me"
                if getattr(self, "notes", None) is not None:
                    self.notes.begin("" if only_talk or self.chat.task_from_chat else short or text)
                self._own_window_away()
                if command is not None:
                    try:
                        if self.run_fixed(command):
                            # fixed commands have no bis_aktion_s: do not measure
                            self._show_stopwatch("bereit")
                            return
                    # halted, or the user took the mouse: no broken command and nothing for Claude
                    except Stopped:
                        if not self.stop.is_set():
                            self.bubble(T("stopp.maus"))
                        self._show_stopwatch("bereit")
                        return
                    # the fixed command is broken: then Claude should try
                    except Exception as error:  # noqa: BLE001
                        self.log.write("fehler_fest", grund=repr(error)[:300])
                        # never on as an ordinary task: that would have the countdown, and the user
                        # is not there
                        if command.kind in ("dauer", "bleib"):
                            self._show_end("fehler", T("programmfehler", name=type(error).__name__))
                            return
                if self.stop.is_set():
                    return
                # here Claude is needed, and the connection is still missing
                if self.connection_missing() and not self.chat.task_from_chat:
                    self.introduction.ask_for_way(T("kennen.denken.braucht"))
                    return
                # the words of a chat are never the user's, and theirs are none of a chat's business
                if self.chat.task_from_chat:
                    self.tools.said.clear()
                else:
                    # their words, not the instructions of a routine
                    self.tools.hear(
                        short or text,
                        belongs=self.everyday.answers_claude(short or text)
                        and not self.tools._called_someone,
                    )
                self.hand.release()
                # a new task: Morph's passing drawings go away; if the user points at them, they
                # stay
                if marking is None:
                    # what should stay stays until "wipe that away"
                    self.tools.wipe_passing(
                        "" if permission is not None else short or text,
                        answer=self.everyday.answers_claude(short or text)
                        or self._go_on_building(),
                    )
                if marking is None:
                    self.report_screen()
                else:
                    self.report_screen(marking)
                self._quota_empty = False  # a new try: if it is still empty, the end says so
                self._after_task = []
                self._task_since, self._said_it_takes = time.monotonic(), False
                self._task_in_short = short or ""
                self.tools.activity.begin(short or text)
                self.tools.activity.thinks()
                # they want it thorough and beautiful: first say that it takes a while
                if (
                    thinking.reason == "im Satz"
                    and thinking.wants_care
                    and not self.chat.task_from_chat
                ):
                    self.say_it_takes(T("sorgfalt.los"))
                # bis_aktion_s and bis_antwort_s in the entry tempo
                self.tools.task.sentence_ended_at = sentence_end
                # what the user said, as a subtitle in the video
                if configuration.shows_subtitles(self.config):
                    self.stage.send({"art": "prompt", "text": text})
                from ..language.understanding import wants_to_keep_going

                self._should_keep_at_it = keeps or bool(
                    (self._task_with_key or getattr(self, "_with_wake_name", False))
                    and not only_talk
                    and wants_to_keep_going(short or text)
                )
                # routines and chats never go through thinking ahead
                if only_talk or short or permission is not None or self.chat.task_from_chat:
                    self.drop_thinking_ahead("Ablauf oder Chat")
                if only_talk and getattr(self, "stream", None) is not None:
                    self.stream.start_task(False)
                users_own_task, again, meant = (
                    not (
                        only_talk or permission is not None or routine or self.chat.task_from_chat
                    ),
                    self.once_more,
                    self.once_more.meaning(short or text),
                )
                self.no_modes.before_task(meant, users_own_task)
                self.tools.resume.begin((short or text) if users_own_task else "")
                again.begin(text, is_users_own=users_own_task and not short and marking is None)
                result = (
                    self.brain.run_task(text, marking=marking)
                    if only_talk
                    else again.replay(self)
                    or self._everyday_reflex(text, users_own_task and not short and marking is None)
                    or self._to_brain(text, marking)
                )
                result = self._practise_on(result, text)
                again.finish(result)
                self.tools.resume.finish(result.kind, result.text)
                self.tools.task.asked_back_at = (
                    self.tools.clock()
                    if users_own_task
                    and result.kind == "fertig"
                    and result.text.rstrip(' "»”)').endswith("?")
                    else -1e9
                )
                # so that "go on" knows where it was
                if getattr(self, "_ends_quietly", False) and getattr(self.brain, "history", None):
                    self.brain.history[-1] = (
                        *self.brain.history[-1][:2],
                        self.tools.interrupted_text(),
                    )
                # "How was I?", "Another question like that", also after "Stop"
                if (transcript := self.tools.conversation.transcript()) and getattr(
                    self.brain, "history", None
                ):
                    self.brain.history[-1] = (
                        *self.brain.history[-1][:2],
                        f"{self.brain.history[-1][2]}\n{transcript}",
                    )
                # for a chat that gave this task (chat_connection.py)
                threading.current_thread().ergebnis = result
                if short and getattr(self.brain, "history", None):
                    self.brain.history[-1] = (
                        *self.brain.history[-1][:1],
                        short,
                        *self.brain.history[-1][2:],
                    )
                self._stopwatch_result(text, result)
                self.stage.send({"art": "wischen", "nur": "nutzer"})
                said = (
                    self._stop_sentence(result.text) if result.kind == "gestoppt" else result.text
                )
                self.log.write(
                    "auftrag",
                    art=result.kind,
                    runden=result.rounds,
                    usd=result.usd,
                    sekunden=result.seconds,
                    **({"grund": said} if result.kind != "fertig" else {}),
                )
                usage = (
                    T("kon.tokens", k=f"{result.tokens_in / 1000:.1f}", aus=result.tokens_out)
                    if result.tokens_in or result.tokens_out
                    else ""
                )
                account = (
                    f" {configuration.second_account_name(current_language())}"
                    if self.config["gehirn"].get("konto") == configuration.SECOND_ACCOUNT
                    else ""
                )
                money = (
                    T("kon.abo_gegenwert", konto=account, usd=f"{result.api_value:.3f}")
                    if result.api_value is not None
                    else T("kon.lokal_gratis")
                    if self.way == "lokal"
                    else f"{result.usd:.3f} USD"
                )
                # what Claude says stays word for word
                line = result.text if result.kind == "fertig" else translate(result.text)
                say(
                    T(
                        "kon.ergebnis",
                        art=result_name(result.kind),
                        runden=result.rounds,
                        s=result.seconds,
                        rest=", ".join(piece for piece in (usage, money) if piece),
                        text=line,
                    )
                )
                if getattr(self, "debug", False) and result.times:
                    from ..tasks.report import timing_sentence

                    say("  · " + timing_sentence({**result.times, "weg": self.way}))
                # "No, the other one", and Claude was already writing the end: that no longer
                # counts, the sentence's turn comes right away
                if (
                    superseded := result.kind == "fertig"
                    and self.tools._interjection_first
                    and self.everyday.interjection_waits()
                ):
                    self._ends_quietly = True
                self._show_end("gestoppt" if superseded else result.kind, result.text, said)
                if self.addons is not None and users_own_task:
                    self.addons.task_ended(result, meant)
                self._try_step("verbindung", lambda: self._remember_connection(result))
                self._offer_to_keep_at_it()
                self.no_modes.finished(result, meant, said, users_own_task)
                if plan is not None:
                    if result.kind != "fertig" or self.stop.is_set():
                        # if an old task is still ending, the waiting plan already belongs to the
                        # new one
                        if self.plan is plan:
                            self.plan = None
                    elif sentence := plan.finished(result.text, time.monotonic()):
                        self._say_afterwards(sentence)
                        self._show_plan_button()
                        self._plan_waits_for_silence(plan)
                if self.suggestions is not None:
                    self.suggestions.finished(result, users_own_task)
                # the figure draws a check mark if something happened: never after a mere OK to a
                # sentence that was meant for somebody else. Without a round the program did it
                # itself
                if (
                    result.kind == "fertig"
                    and (result.seconds >= CHECK_MARK_AFTER_S or is_only_ok(result.text))
                    and (self.tools.did_something or not result.rounds)
                ):
                    self.stage.send({"art": "geschafft"})
                # Claude's answer has replaced the bubble: the hint stays with it
                if getattr(self, "_mention_api", False):
                    self._mention_api = False
                    end = translate(result.text) if result.kind != "fertig" else result.text
                    self.bubble(f"{T('claude.api_kurz')}. {end}")
            # never end silently: the thread used to die without a word, and the figure went to
            # "resting"
            except Exception as error:  # noqa: BLE001
                self.log.write(
                    "programmfehler", grund=repr(error)[:300], wo="auftrag", stelle=place_of(error)
                )
                sentence = T("programmfehler", name=type(error).__name__)
                say(T("kon.fehler_zeile", satz=sentence))
                self.log.write("auftrag", art="fehler", grund=sentence)
                with contextlib.suppress(Exception):
                    self._show_end("fehler", sentence)
                if self.plan is plan:
                    self.plan = None
            finally:
                watch = getattr(self, "_stopwatch", None)
                if watch is not None and watch.get("laeuft"):
                    self._show_stopwatch("bereit")
                if self.tools.task.plan is plan:
                    self.tools.task.plan = None
                # also if they stopped before it really began: otherwise their next task would count
                # as a question about this plan
                if self.stop.is_set() and self.plan is plan:
                    self.plan = None
                # also after a stop and an error: Morph says what is gone already
                if permission is not None:
                    self._end_permission(permission)
                self.for_app.task_ended(entry, self.stop.is_set())
                self._tidy_up()

        self._stops_before = getattr(self, "_stops", 0)
        self.stop.clear()  # before the start: a stop afterwards surely counts for this task
        overtaken = stops_before is not None and stops_before != getattr(self, "_stops", 0)
        if self.taken_back() or self.everyday.is_overtaken() or overtaken:
            self.stop.set()  # it came in exactly this moment
        self.work = threading.Thread(target=in_this_language, daemon=True)
        self.work.start()

    def _end_permission(self, permission: Permission) -> None:
        """The yes was for this one run. Morph says what it has sent and deleted with it."""
        permission.end()
        if self.tools.task.permission is permission:
            self.tools.task.permission = None
        sentence = permission.summary()
        self.log.write("erlaubnis_ende", bilanz=sentence)
        if sentence:
            try:
                self._say_afterwards(sentence)
            except Exception as error:  # noqa: BLE001 - the tidying up afterwards has to run
                self.log.write("programmfehler", grund=repr(error)[:300], wo="bilanz")

    @staticmethod
    def _stop_sentence(reason: str) -> str:
        """What Morph says when a task was halted: always with the real reason."""
        # in the middle of an explanation: they were holding the key already when they said "Stop"
        # (Lessons._wait_for_sentence)
        if "Notstopp" in reason or reason.startswith("Unterbrochen"):
            return T("angehalten")
        if "Maus" in reason:
            return T("stopp.maus")
        return T("stopp.grund", grund=translate(reason.strip().rstrip(".")))

    def _tidy_up(self) -> None:
        """Tidy up after every task, however it ended.

        No card stays open, the ear listens again as before, the figure shows the real state, and on
        the subscription the next Claude Code is waiting already. Each step for itself.
        """
        self._after_waiting = False
        for step in (
            self._conversation_ends,
            self._close_card,
            self.chat.task_done,
            self._thinking_over,
            self.no_modes.after_task,
            self._reflexes_rest,
            self.tools.hide_work,
            self.tools.task_over,
            self._ear_back_on,
            self.warm_up,
            self.figure.check,
        ):
            try:
                step()
            except Exception as error:  # noqa: BLE001
                self.log.write(
                    "fehler_nach_auftrag",
                    schritt=getattr(step, "__name__", "?"),
                    grund=repr(error)[:200],
                )

    def _close_card(self) -> None:
        """If a card is still there after the task (subscription: Claude Code was gone already),
        nobody is waiting for it any more.

        Otherwise everything the user says would end up with it for up to 2 minutes.
        """
        if getattr(self.approval_card, "open", False):
            self.log.write("karte_nach_auftrag")
            self.stop.set()  # the card sees that at once and closes; the next task resets the stop

    _stops_before = 0  # how many emergency stops there had been when this task began

    def _show_end(self, kind: str, text: str, stopped: str | None = None) -> None:
        """Show the end of a task or of the helpers: bubble and voice; the figure follows.

        An error is red for a moment, a stop grey for a moment, an empty quota shows the moon.
        Sentences of the program (not of Claude) are written in German: in English through the
        templates in texts.py.
        """
        self._quota_empty = kind == "fehler" and "Kontingent ist gerade aufgebraucht" in text
        # what Claude says stays word for word
        if kind != "fertig" or text in ("Erledigt.", "Kein Ergebnis."):
            text = translate(text)
        quiet, self._ends_quietly = getattr(self, "_ends_quietly", False), False
        if kind == "fertig":
            # Morph talks where the window really is now
            self._try_step("geh_mit", lambda: self.tools.go_along())
        # the stop came in the very moment in which the answer or an error came: the user wants
        # silence
        if kind != "gestoppt" and getattr(self, "_stops", 0) != self._stops_before:
            kind, stopped = "gestoppt", None
        # they have interrupted it for a new sentence: what failed meanwhile is only in the log
        if quiet and kind != "fertig":
            kind, stopped = "gestoppt", None
        self.for_app.task_result(kind, translate(stopped) if stopped else text)
        # they are talking themselves right now: no "Stopped" in between, and their sentence's turn
        # comes right away
        if kind == "gestoppt" and quiet:
            self.bubble("")  # half a sentence does not stay there
            self.everyday.task_ended("fertig", "")
        elif kind == "gestoppt":
            self.figure.stopped()
            self.everyday.task_ended(kind, text)
            reason = translate(stopped) if stopped else T("angehalten")
            # they said stop themselves, mostly to say it anew right away: only show it, do not
            # interrupt
            if reason == T("angehalten"):
                self._show_stopped()
            else:
                self.bubble(T("blase.gestoppt"), red=True)
                self.voice.say(reason)
        # they see or hear it anyway (api_brain.SYSTEM): silent, only the check mark
        elif kind == "fertig" and is_only_ok(text):
            self.everyday.task_ended(kind, "")
            self.bubble("")
            if self._after_task:
                self._change_after_task()
        elif kind == "fertig":
            self.claude_speaks(text)
            stream = getattr(self, "stream", None)
            rest = (
                stream.remaining(text)
                if stream is not None and (stream.has_spoken_in_task or stream.silenced)
                else text
            )
            # the user interrupted: only show it, silently
            interrupted = (
                stream is not None
                and stream.silenced
                and (not rest or bool(self.tools.user.is_talking()))
            )
            # a question back? Then the answer is enough afterwards, without a wake word
            self.everyday.task_ended(kind, "" if interrupted else text)
            if interrupted:
                self.bubble(text)
                if not self.voice.speaking.is_set():
                    self.everyday.voice_done()
            elif rest:
                with self.meant_as(self._purpose_of_task(text)):
                    self._speak(rest)
            # everything said already while Claude was writing
            elif not self.voice.speaking.is_set():
                self.everyday.voice_done()
            if self._after_task:
                self._change_after_task()
        else:
            # otherwise the end of the task before would still count: if that was stopped, what they
            # have said meanwhile would be dropped
            self.everyday.task_ended(kind, "")
            self.figure.error()
            # the whole text: with the voice switched off it is all they learn
            self.bubble(text, red=True)
            with self.meant_as(self._purpose_of_task()):
                self.voice.say(text)
            # what still works now, Morph asks by itself right away
            if (
                self._quota_empty
                and self.way == "abo"
                and self.api_is_ready()
                and not self.chat.task_from_chat
            ):
                self.everyday._offer(
                    "Schalte auf API", T("soll.weg.api"), level="immer", says=self._say_afterwards
                )
            elif text == T("hirn.ueberlastet") and not self.chat.task_from_chat:
                self.everyday._offer(
                    "Nochmal", T("soll.nochmal"), level="", says=self._say_afterwards
                )
            elif text in (T("chat.f.weg"), T("chat.f.lang")):  # the question is in it already
                self.everyday._offer(
                    "Trenn dich vom Chat", text, level="", says=lambda sentence: None
                )
            elif text.endswith((T("lang.weiter_geht"), T("dauer.weiter_geht"))):
                self.everyday._offer("Bleib dran", text, level="", says=lambda sentence: None)

    def _remember_quota(self, state: object) -> None:
        """What Claude Code reports about the subscription after a task (rate_limit_event).

        Only remember it; it is asked for with "How much quota".
        """
        if isinstance(state, dict):
            self.subscription_state = state

    def is_busy(self) -> bool:
        return bool(self.work and self.work.is_alive())

    def is_only_talking(self) -> bool:
        """Is Morph just explaining something or saying its answer, without doing anything on the
        PC? Then it may be interrupted in the middle of a sentence.
        """
        stream = getattr(self, "stream", None)
        return self.is_busy() and bool(
            getattr(getattr(self, "tools", None), "explaining", False)
            or stream is not None
            and stream.is_only_talking
        )
