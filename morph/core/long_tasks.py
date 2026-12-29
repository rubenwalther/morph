"""Long tasks: recognising them, saying that it takes a while, and staying with them."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from ..audio.voice import ASIDE
from ..brain import effort
from ..common import configuration
from ..common.texts import T
from .console import say

if TYPE_CHECKING:
    from ..brain.api_brain import TaskResult


class LongTasks:
    """Continues a task until it is done or its limits are reached."""

    _said_it_takes, _task_since = True, 0.0

    def check_duration(self) -> None:
        """If Morph thinks for long without anything to see or hear, the bubble says why, once per
        task. Runs in the key loop.
        """
        if self.is_busy():
            self.long_task.tick()  # also in the middle of a single long step
        if self._said_it_takes or not self.is_busy():
            return
        tools, now = self.tools, time.monotonic()
        if (
            now - max(self._task_since, tools.round_ended_at) < effort.LONG_S
            or tools.acting_now
            or self.stop.is_set()
            or self.voice.speaking.is_set()
            or getattr(self.approval_card, "open", False)
            or tools.guide.is_waiting
            or self._is_resting()
        ):
            return
        self._said_it_takes = True
        key, values = effort.bubble_text(
            str(getattr(self.brain, "phase", "") or ""),
            None if self.way == "lokal" else self.thinking().level,
        )
        self.log.write(
            "dauert", was=key.rpartition(".")[2], sekunden=round(now - self._task_since, 1)
        )
        self.bubble(T(key, **values))

    def duration_announced(self) -> None:
        """Somebody else has said for this task already that it takes a while and what is planned.

        Only one of them speaks, the hint after eight seconds is silent.
        """
        self._said_it_takes = True

    def say_it_takes(self, sentence: str) -> None:
        """Say in half a sentence that it takes a while and what is planned, once per task.

        Afterwards every other hint about it is silent.
        """
        self.tools.activity.was_announced = True
        getattr(self, "duration_announced", lambda: None)()  # effort.py
        if sentence:
            with self.meant_as(ASIDE):
                self._speak(sentence)

    def _thinks_deeply(self) -> bool:
        """Does Morph think more deeply than usual right now?

        Then it is written below the figure, so that nobody has to guess why it takes so long.
        """
        level = None if self.way == "lokal" else self.thinking().level
        return effort.rank(level) > min(
            effort.rank(self.config["gehirn"].get("gruendlichkeit")), effort.rank("medium")
        )

    def _gets_long(self) -> None:
        """From long_task.tick: the task really takes longer now.

        If nothing is done yet and Claude wrote before its plan what it intends, its sentence
        counts; otherwise Morph says how far it is. Counting everything together sounded as if it
        began anew.
        """
        state, stream = self.long_task.progress, getattr(self, "stream", None)
        if not state.open:
            return
        values = {"n": len(state.open) + len(state.done), "was": state.open[0].rstrip(".")}
        sentence = stream.take_announcement() if stream is not None and not state.done else ""
        self.say_it_takes(
            sentence
            or (
                ""
                if stream is not None and stream.has_spoken_in_task
                else T("lang.mitten", k=len(state.done), **values)
                if state.done
                else T("lang.los", **values)
            )
        )

    def _ask_in_passing(self, question: str, default: str) -> None:
        self.everyday.ask_on_the_side(
            T("lang.frage", frage=question, vorauswahl=default.rstrip("."))
            if default
            else self.long_work.unsaid(question)
        )

    def _offer_to_keep_at_it(self) -> None:
        """If a long task came without the talk key, ask only here, at the end of the ordinary time.

        "Yes" or "Keep at it" is enough.
        """
        if (question := self.long_work.question) and not self.stop.is_set():
            self.long_work.question = ""
            self.everyday._offer("Bleib dran", question)

    # -- persistent mode --------------------------------------------------------------------------
    def is_persistent(self) -> bool:
        """Only on as a switch.

        "Don't stop until it works" means keeping at it, with limits (long_work.py).
        """
        return configuration.is_persistent(self.config)

    def _without_limits(self) -> bool:
        """Does the mode hold for the running task?

        Only if it came with the talk key or typed: a video can say the wake word too.
        """
        return self.is_persistent() and (
            getattr(self, "_task_with_key", False) is True or self._keeps_at_it
        )

    # they said something during such a task: it goes on, but no longer has the rights of the key
    _keeps_at_it = False

    def _show_persistent(self, number: int = 0, usd: float = 0.0) -> None:
        """The figure looks different while it is on, and shows while working how often it has tried
        already.
        """
        text = (
            ""
            if not number
            else T("persistent.schild", nr=number)
            + (f" · {usd:.2f} USD" if usd >= 0.01 and self.way == "api" else "")
        )
        self.stage.send({"art": "persistent", "an": self.is_persistent(), "text": text})

    def persistent_mode(self, on: bool, with_key: bool = True) -> str:
        """Fixed command "Persistent mode on" / "off", also in the menu; remembered in [dauer]
        immer. Returns the sentence for the user.

        "Off" ends it for the running task as well. Without the key only for this one: it loses the
        key's rights, the setting stays (a video must not change it).
        """
        if not on:
            ran = self._without_limits()
            if not with_key:
                self._task_with_key, self._keeps_at_it = self._task_with_key and not ran, False
                self._show_persistent()
                if not self.is_persistent():
                    return T("persistent.aus")
                if self.is_busy():
                    return T("persistent.aus_jetzt")
                self.everyday._offer(
                    "Persistent-Modus aus", T("soll.persistent.aus"), level="immer"
                )
                return ""
        self.config.values.setdefault("dauer", {})["immer"] = on
        if not configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "dauer", "immer", on
        ):
            say(T("kon.tabelle_fehlt", tabelle="dauer"))
        self.log.write("einstellung", art="persistent", wert=on)
        self._show_persistent()
        return (
            T("persistent.aus")
            if not on
            else T("persistent.an_kurz" if self.only_important() else "persistent.an")
            + (" " + T("persistent.lokal") if self.way == "lokal" else "")
        )

    def _think_harder(self, on: bool) -> None:
        """If a persistent task does not get on, think one level deeper for it; afterwards the
        user's setting holds again.
        """
        from ..language.understanding import LEVELS

        brain_settings = self.config["gehirn"]
        if on:
            self._level_before = (
                getattr(self, "_level_before", None) or brain_settings["gruendlichkeit"]
            )
            i = (
                LEVELS.index(brain_settings["gruendlichkeit"])
                if brain_settings["gruendlichkeit"] in LEVELS
                else 0
            )
            brain_settings["gruendlichkeit"] = LEVELS[min(i + 1, len(LEVELS) - 1)]
        elif getattr(self, "_level_before", None):
            brain_settings["gruendlichkeit"], self._level_before = self._level_before, None

    def _is_present(self) -> bool:
        """Has the user said or typed something in the last two minutes?

        Only then may a countdown run in persistent mode.
        """
        return time.monotonic() - getattr(self, "_last_seen", -1e9) < 120

    def _to_brain(self, text: str, marking: tuple[int, int, int, int] | None = None) -> TaskResult:
        """Give a task to Claude.

        If it is a long one, in persistent mode or on request, Morph keeps at it (long_work.py).
        """
        return self.long_work.run_task(text, marking, self._should_keep_at_it)

    # did they ask in this very sentence not to stop? With the key, typed or with the wake word
    # (then without the rights of the key)
    _should_keep_at_it = False

    def _keep_at_it(self, text: str, paused: bool = False) -> bool:
        """Go on where the last task stopped, for "Keep at it" (long_work.go_on), with the rights
        of this sentence.

        paused: the one that was left lying, also after a restart ("Go on with the long task").
        """
        if (before := self.long_work.last_task(paused)) is None:
            self.reply(T("dauer.keiner" if paused else "lang.woran"))
            return True
        self.hand.release()
        self._own_window_away()
        self.report_screen()
        # as deeply as the task demanded, not "Keep at it"
        self._choice = self._thinking_for(before[0])
        self.tools.activity.begin(before[0])
        self.say_it_takes(T("dauer.weiter"))
        if (result := self.long_work.go_on(text, paused)) is not None:
            self.log.write(
                "auftrag",
                art=result.kind,
                runden=result.rounds,
                usd=result.usd,
                sekunden=result.seconds,
            )
            self._show_end(result.kind, result.text)
        return True

    def _long_task_command(self, text: str, goal: str, continues: bool) -> None:
        """Carry out "Long task" without a goal, with the local model or with "go on".

        With a goal it is a task that Morph keeps at (run_task).
        """
        if self.way == "lokal":  # the local model does not know `stand` and is too weak for it
            self.reply(T("dauer.lokal"))
        elif continues:
            self._keep_at_it(text, paused=True)
        else:
            self.ask_user(T("dauer.was"))
