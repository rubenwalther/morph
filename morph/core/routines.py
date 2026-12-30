"""Routines the user has shown or explained: talking them through and recording them."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from ..common import texts as textmodul
from ..common.texts import T

if TYPE_CHECKING:
    from ..language.understanding import Command
    from ..safety.routine_permission import Plan
    from ..tasks.learned_routines import Recording

# whoever ends the recording of a routine takes it alone (Morph._take_recording)
RECORDING_LOCK = threading.Lock()


class Routines:
    """Plans, records and runs a routine."""

    # -- folder mode and routines -----------------------------------------------------------------
    def _knowledge_command(self, command: Command, text: str) -> None:
        """Carry out the fixed commands for them.

        Searching in the file system takes a moment, therefore a thread of its own.
        """
        if command.kind == "ordner":
            self._folder_run += command.parts[0] != "stand"
            threading.Thread(
                target=textmodul.keeping_language(self._folder_command),
                args=(*command.parts[:2], self._folder_run, command.parts[2:] == ("ganz",)),
                daemon=True,
            ).start()
            return
        if command.kind == "gewohnheit":
            what, name = command.parts
            if what == "liste":
                everything = self.habits.entries
                self.reply(
                    T(
                        "gewohnheit.liste",
                        liste="; ".join(f"{i}. {habit}" for i, habit in enumerate(everything, 1)),
                    )
                    if everything
                    else T("gewohnheit.keine")
                )
            elif what == "weg":
                removed = self.habits.remove(name)
                if removed or not self.habits.entries:
                    self.reply(
                        T("gewohnheit.weg", was=removed[:120]) if removed else T("gewohnheit.keine")
                    )
                else:
                    self.ask_user(
                        T(
                            "gewohnheit.unklar",
                            liste="; ".join(
                                f"{i}. {habit}" for i, habit in enumerate(self.habits.entries, 1)
                            ),
                        )
                    )
            else:
                self.reply(T("gewohnheit.dazu") if self.habits.add(name) else T("gewohnheit.voll"))
            return
        what, name, more = command.parts
        from ..tasks import learned_routines as routines

        if what == "liste":
            everything = list(self.routines.entries.values())
            self.reply(
                T(
                    "ablauf.liste",
                    n=len(everything),
                    namen=", ".join(routine["titel"] for routine in everything[:12]),
                )
                if everything
                else T("ablauf.keine")
            )
        elif what == "weg":
            self.reply(
                T("ablauf.weg", name=name)
                if self.routines.remove(name)
                else T("ablauf.unbekannt", name=name)
            )
        elif what == "zurueck":
            title = self.routines.restore(name)
            self.reply(
                T("ablauf.zurueck", name=title) if title else T("ablauf.unbekannt", name=name)
            )
        elif self.way == "lokal":
            self.reply(T("ablauf.lokal"))
        elif what == "erklaeren":
            self.run_task(routines.explained_task(name, more), short=text, teaches=name)
        elif what == "merken":
            done = self.tools.done or self.tools.done_before
            if not done:
                self.reply(T("ablauf.nichts_getan"))
                return
            self.run_task(routines.remembering_task(name, done), short=text, teaches=name)
        elif what == "lernen":
            self._start_recording(name)
        elif what == "welcher":
            self.no_modes.ask_which_routine(name.split("|"), text)
        else:
            routine, extra = self.routines.split_name(name)
            # recognised by its meaning: Claude gets the whole sentence as well
            extra = more or extra
            # "routine of a lecture": none that was learned, so an ordinary task
            if routine is None:
                self.run_task(text)
                return
            count = len(routine["schritte"])
            self._speak(
                T(
                    "ablauf.erkannt" if count > 1 else "ablauf.erkannt_eins",
                    name=routine["titel"],
                    n=count,
                )
            )
            # only with the key there is the one yes, so only then the plan first
            if getattr(self, "_with_key_now", False) is True and not self.chat.needs_cards():
                from ..safety.routine_permission import Plan

                self._start_plan(Plan(routine, extra), text)
                return
            self.routines.count_run(routine["name"])
            self.run_task(
                self.routines.instructions(routine, extra),
                short=text,
                routine=bool(routine["angaben"]),
            )

    def _start_plan(self, plan: Plan, text: str) -> None:
        """Talk the routine through, do nothing yet."""
        from ..tasks.learned_routines import planning_task

        self.run_task(
            planning_task(
                self.routines.instructions(plan.routine, plan.extra), plan.before, plan.words
            ),
            short=text,
            plan=plan,
        )

    def _show_plan_button(self) -> None:
        """Yes and no to the plan also to click on, while it holds."""
        from ..language.no_modes import FollowUp
        from ..safety.routine_permission import OPEN_S

        plan = self.plan

        def agreed(with_key: bool) -> None:
            if self.plan is plan:
                self._handle_sentence("Ja", True)

        self.everyday._show_buttons(
            FollowUp("", agreed, on_answer=lambda *_: False),
            T("plan.stimmt"),
            alone=True,
            until=time.monotonic() + OPEN_S,
        )

    def _plan_answer(
        self,
        command: Command,
        text: str,
        with_key: bool,
        surely_user: bool,
        sentence_end: float | None,
    ) -> bool:
        """A routine has been talked through and is waiting: what does this sentence mean for it?

        A yes with the key held (or typed) starts it, a no discards it, any other free sentence is a
        question back or a correction, and after that a new yes is needed. Fixed commands go their
        usual way.

        A yes without the key was already dealt with in plan_consent.py, if it can count at all.
        surely_user: the sentence was certainly theirs, not one from a video.
        """
        from ..language.understanding import (
            is_rather_not,
            is_to_wait,
            is_yes_to_plan,
            no_to_offer,
            norm,
        )
        from ..safety.routine_permission import OPEN_S

        plan = self.plan
        if plan is None or self.is_busy():
            return False
        if time.monotonic() - plan.since > OPEN_S or self.chat.needs_cards():
            self.plan = None
            return False
        if not self._plan_question_is_latest(plan):
            return False  # Morph has asked something else since then
        if is_to_wait(text) or norm(text) in ("noch nicht", "not yet"):
            plan.since, plan.starting = time.monotonic(), None
            self.bubble(T("karte.ich_warte"))
            return True
        if command.kind == "lassen" or no_to_offer(text) == "" or is_rather_not(text):
            self.plan = None
            self.tools.wipe_passing()
            self.reply(T("plan.verworfen"))
            return True
        if command.kind != "frei":
            return False
        if plan.rules is None or not is_yes_to_plan(text):
            if (
                plan.rules is not None
                and self.only_important()
                and not (surely_user or self._with_wake_name)
            ):
                self.log.write("ignoriert", grund="correction of a plan, perhaps from a video")
                return True
            from ..safety.routine_permission import Plan

            self._start_plan(Plan(plan.routine, plan.extra, plan, text), text)
        elif not with_key:
            self.log.write("ignoriert", grund="Ja zum Ablauf ohne Taste")
            self.reply(T("angebot.klick"))
            self._show_plan_button()
        # said before the plan existed
        elif self.everyday.is_replaying or (sentence_end is not None and sentence_end < plan.since):
            self.reply(T("plan.nochmals"))
            self._show_plan_button()
        else:
            self._plan_begins(plan, text)
        return True

    def _plan_begins(self, plan: Plan, text: str, stops_before: int | None = None) -> None:
        """The user said yes: run the routine with the permission that was announced."""
        from ..safety.routine_permission import Permission
        from ..tasks.learned_routines import starting_task

        routine, rules = plan.routine, plan.rules or ()
        self.log.write("plan_ja", ablauf=routine["name"], regeln=[str(rule) for rule in rules])
        self.routines.count_run(routine["name"])
        permission = Permission(rules, self.stop)
        permission.title = routine["titel"]
        steps = self.routines.instructions(routine, plan.extra)
        task = starting_task(steps, plan.told, plan.words, [rule.sentence() for rule in rules])
        self.run_task(
            task,
            short=text,
            routine=bool(routine["angaben"]),
            permission=permission,
            stops_before=stops_before,
        )

    def _start_recording(self, name: str) -> None:
        from ..desktop import uia
        from ..tasks.learned_routines import Recording, WindowsPC

        if not name:
            self.ask_user(T("ablauf.wie_heisst"))
            return
        self.recording = recording = Recording(
            name,
            WindowsPC(self.windows, uia, self.talk_key),
            self.config.rules,
            report=lambda count: self._show_recording(count),
        )
        self.log.write("ablauf_aufnahme", an=True)
        self._show_recording(0)
        self.reply(T("ablauf.schau", name=name))
        with RECORDING_LOCK:  # a stop may have taken it away in the meantime (_take_recording)
            if self.recording is recording:
                recording.start()

    def _show_recording(self, count: int) -> None:
        recording = self.recording
        self.stage.send(
            {
                "art": "aufnahme",
                "an": recording is not None,
                "text": T("ablauf.schild", name=recording.name[:40], n=count)
                if recording is not None
                else "",
            }
        )
        if recording is not None and recording.is_running and recording.is_too_long:

            def time_is_up() -> None:
                # as after a sentence: otherwise a second task might begin beside it
                with self._sentence_lock:
                    self._end_recording()

            threading.Thread(target=time_is_up, daemon=True).start()

    def _recording_sentence(self, text: str) -> bool:
        """What the user says while showing something: end, discard, otherwise an explanation for
        it.
        """
        from ..language.understanding import RECORDING_DISCARD, norm
        from ..tasks.learned_routines import says_done

        if self.recording is None:
            return False
        text_norm = norm(text)
        if says_done(text_norm):
            self._end_recording()
        elif text_norm in RECORDING_DISCARD:
            self._end_recording(discard=True)
        else:
            self.recording.note(text)
            self.bubble(T("ablauf.notiert"))
        return True

    def _take_recording(self) -> Recording | None:
        """Whoever ends it (sentence, emergency stop, time limit) gets it, and only one: otherwise
        the same thing would be learned twice.
        """
        with RECORDING_LOCK:
            recording, self.recording = self.recording, None
        return recording

    def _end_recording(self, discard: bool = False) -> None:
        stops, recording = getattr(self, "_stops", 0), self._take_recording()
        if recording is None:
            return
        steps = recording.finish(discard)
        if stops != getattr(self, "_stops", 0):  # a stop while it was still evaluating
            self._show_recording(0)
            return
        self._show_recording(0)
        self.log.write("ablauf_aufnahme", an=False, schritte=len(steps), verworfen=discard)
        if discard or not steps:
            self.reply(T("ablauf.verworfen" if discard else "ablauf.leer"))
            return
        from ..tasks.learned_routines import learning_task

        self.bubble(T("ablauf.verstehe"))
        self.run_task(
            learning_task(recording.name, steps),
            short=T("ablauf.verlauf", name=recording.name),
            teaches=recording.name,
        )
