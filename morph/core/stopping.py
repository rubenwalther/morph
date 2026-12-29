"""Stop: by voice, by the stop key or with Escape twice."""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import suppress

from ..audio import unanswered_calls
from ..common.texts import T
from ..desktop import phone_calls


class Stopping:
    """Halts whatever is running at this moment."""

    def stop_key(self, how: str = "knopf") -> None:
        self._stopped_at, self._stopped_how = time.monotonic(), how
        self.emergency_stop()

    def _is_practising_to_stop(self) -> bool:
        """Is Morph just counting while getting to know the user?

        Then Escape twice also halts it between two numbers, and if it only counts in the bubble.
        """
        return (
            introduction := getattr(self, "_introduction", None)
        ) is not None and introduction.counting

    def emergency_stop(self, only_task: bool = False) -> None:
        """Halt everything: "Stop", the stop key, Escape twice.

        only_task: "Forget it" and "No, I meant ..." only concern the task at hand. The focus and
        whatever Morph promised to watch beside it go on.

        The order matters. What is noted for later goes first: otherwise it would begin as soon as
        the running task ends, and clear the stop. _stops is counted before the stop is set: a task
        that is just starting clears the stop and then looks there (everyday.is_overtaken).

        Every step is guarded, so an error in one of them neither prevents the stop nor skips the
        others.
        """
        how, self._stopped_how = self._stopped_how, "sag"
        step = self._stop_step
        step("call watch", lambda: unanswered_calls.watch_of(self).something_follows())
        step("noted for later", self.everyday.stopped)
        self._stops = getattr(self, "_stops", 0) + 1
        self.stop.set()
        step("voice", self.voice.silence)  # silent at once, everything else after that
        if self.addons is not None and not only_task:
            step("add-ons", self.addons.halt)
        if getattr(self, "stream", None) is not None:
            step("stream", self.stream.interrupt)
        self._ends_quietly = False
        self.plan = None
        if hasattr(getattr(self, "circles", None), "take"):
            step("circled area", self.circles.take)  # or Morph would still ask "What is this?"
        permission = self.routine_permission()
        if permission is not None:
            step("permission", permission.end)  # for good, even if the next task clears the stop
        step("chat", self.chat.stop)  # waiting for a chat and listening for one end at once
        if self.watcher is not None and not only_task:
            step("watching", self._stop_watching)
        step("marks", lambda: self.tools.clear_pointers())
        if getattr(self, "folder", None) is not None:
            step("folder", self.folder.stop_reading)
        if getattr(self, "recording", None) is not None:
            step("recording", self._stop_recording)
        step("voice", self.voice.silence)
        step("figure", self.figure.stopped)
        step(
            "message", lambda: self._show_stopped(readable=self.quiet.is_on)
        )  # also when tucked away
        step("log", lambda: self.log.write("notstopp"))
        if self._addressed is not None:
            step("addressed", self._addressed.stopped)
        step("noted for later", self.everyday.stopped)
        if (introduction := getattr(self, "_introduction", None)) is not None:
            step(
                "introduction", lambda: introduction.stopped(how)
            )  # there, stopping is the exercise
        step("phone call", lambda: phone_calls.after_stop(self))  # if it rings somewhere, hang up
        # Last: if Windows is just starting the next Claude Code, this waits a moment.
        step("thinking ahead", lambda: self.drop_thinking_ahead("Stopp"))

    def _stop_step(self, name: str, step: Callable[[], object]) -> None:
        try:
            step()
        except Exception as error:  # noqa: BLE001
            with suppress(Exception):
                self.log.write("stop_step_failed", step=name, reason=repr(error)[:200])

    def _stop_watching(self) -> None:
        """End what runs beside the task, and remember what that was (_show_stopped)."""
        self.watcher.close("stopp")
        if self.watcher.stop_sentence:
            self._also_ended = (self.watcher.stop_sentence, time.monotonic())

    def _stop_recording(self) -> None:
        """ "Stop" while showing Morph a routine: stop looking and learn nothing."""
        if (recording := self._take_recording()) is not None:
            recording.finish(discard=True)
            self._show_recording(0)

    _also_ended = ("", -1e9)  # what the last stop ended as well (Watcher.stop_sentence), and when

    def _show_stopped(self, readable: bool = False) -> None:
        """Say "Stopped", and if Morph was waiting for something on the side, for what.

        Otherwise the user believes it will still get in touch. Comes twice, at the stop and when
        the task then really ends.
        """
        extra, moment = self._also_ended
        extra = extra if time.monotonic() - moment < 10 else ""
        self.bubble(
            f"{T('blase.gestoppt')}. {extra}" if extra else T("blase.gestoppt"),
            readable=readable or bool(extra),
        )
