"""One rule for the state of the figure.

The state is no longer set anywhere and then forgotten. It follows from what is really happening
right now:

    confirm    as long as a card with a draft is open
    listening  as long as the talk key is held, and without it as soon as Morph's name was said in
    the running sentence, until the sentence is over
    error      0.8 seconds after an error
    speaking   exactly as long as the voice sounds (never without sound)
    stopped    1.5 seconds after an emergency stop
    idle       in guided mode, as long as Morph is waiting for the user's click, and when the quota
    is empty
    thinking   as long as a task is running, the recognition is writing down a sentence for Morph or
    the voice is getting ready
    listening  8 seconds after its name alone (longer only if the user is speaking already then)
    stopped    as long as it is asleep ("schlaf")
    idle       otherwise

The main program calls `check()` every 20 ms (key loop); only a change is sent. Pure logic, testable
without Windows: all inputs are calls, the clock can be replaced.
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable

ERROR_S = 0.8
STOPPED_S = 1.5
AWAKE_S = 8.0


def _is_true(question: Callable[[], object]) -> bool:
    try:
        return bool(question())
    except Exception:  # a broken source may never hold the figure up
        return False


class Figure:
    def __init__(
        self,
        send: Callable[[dict], object],
        key: Callable[[], object] = lambda: False,
        task: Callable[[], object] = lambda: False,
        sounding: Callable[[], object] = lambda: False,
        card: Callable[[], object] = lambda: False,
        preparing: Callable[[], object] = lambda: False,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.send, self.key, self.task, self.sounding, self.card, self.preparing, self.clock = (
            send,
            key,
            task,
            sounding,
            card,
            preparing,
            clock,
        )
        self.awake_until = self.error_until = self.stopped_until = 0.0
        self.asleep = False
        self.loading = False
        # from the main program: is the user talking to Morph without the key right now?
        self.is_meant = lambda: False
        # from the main program: the task is running, but it is the turn of the user (or of the
        # clock)
        self.is_waiting = lambda: False
        # from the main program: does Morph only listen for its name until it is called
        # (going_away.Silence)? Then it does not show an open ear either
        self.is_silent = lambda: False
        self.last: str | None = None
        self._lock = threading.Lock()

    # -- events -----------------------------------------------------------------------------------
    def awake(self, seconds: float = AWAKE_S) -> None:
        """Only the name was said: Morph listens to the next sentence, for at most `seconds`."""
        self.awake_until = self.clock() + seconds
        self.check()

    def send_again(self) -> None:
        """The page perhaps shows something else than was sent last (a card sets it to "confirm" by
        itself): send the state again.
        """
        self.last = None
        self.check()

    def no_longer_awake(self) -> None:
        self.awake_until = 0.0
        self.check()

    def error(self) -> None:
        self.error_until = self.clock() + ERROR_S
        self.check()

    def stopped(self) -> None:
        self.stopped_until = self.clock() + STOPPED_S
        self.awake_until = 0.0
        self.check()

    def sleep(self, is_on: bool) -> None:
        self.asleep = bool(is_on)
        self.check()

    # -- the rule ---------------------------------------------------------------------------------
    def state(self) -> str:
        now = self.clock()
        if _is_true(self.card):
            return "confirm"
        if _is_true(self.key) or _is_true(self.is_meant):
            return "listening"
        if now < self.error_until:
            return "error"
        if _is_true(self.sounding):
            return "speaking"
        if now < self.stopped_until:
            return "stopped"
        if _is_true(self.is_waiting):
            return "idle"
        if self.loading or _is_true(self.task) or _is_true(self.preparing):
            return "thinking"
        if now < self.awake_until and not _is_true(self.is_silent):
            return "listening"
        if self.asleep:
            return "stopped"
        return "idle"

    def check(self) -> str:
        """Sends the state to the stage if it has changed. Returns it."""
        with self._lock:
            state = self.state()
            if state != self.last:
                self.last = state
                with contextlib.suppress(Exception):
                    self.send({"art": "zustand", "zustand": state})
            return state
