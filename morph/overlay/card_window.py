"""A card on the screen on which work is done, while the figure stands on another one.

If the user sent the figure to another screen, its boards and lists stand there too. A card belongs
where the user is looking. If the stage came over for it, everything on it would come and go with
every single question, and the board would be gone for that long. So the card gets a second stage
(second_stage.py) that shows nothing else.

It takes a moment to load. That is why it is started with the task and not with the card, and goes
when nobody has needed it for a while. Where it is not there (still loading, too little memory,
video mode), the stage comes over itself as before (screens.to_the_card).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from typing import Any

from .second_stage import connect, lie_on, look_the_same, new_stage

REST_S = 180.0  # this long after the last task it stays: the next one is often close behind


class CardWindow:
    """stage: the first stage. in_video: then there is no second one, because in the recording one
    wants to see what is there where one is recording.
    """

    def __init__(
        self,
        stage: Any,
        log: Any,
        on_click: Callable[[Any], None],
        in_video: Callable[[], bool],
        build: Callable[[Any], Any] = new_stage,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.stage, self.log, self._on_click, self._in_video = stage, log, on_click, in_video
        self._build, self._clock = build, clock
        self._window: Any = None
        self._lock = threading.Lock()  # around starting and ending it
        self._needed_at = clock()

    @property
    def pids(self) -> set[int]:
        """This window belongs to Morph as well: it is in no list and on no image."""
        return self._window.pid if self._window is not None else set()

    @property
    def is_open(self) -> bool:
        return self._window is not None and self.stage.card_window is self._window

    def prepare(self) -> None:
        """A task begins while the figure is away. Never holds it up."""
        self._needed_at = self._clock()
        if self._window is None:
            threading.Thread(target=self._start, daemon=True, name="kartenfenster").start()

    def _start(self) -> None:
        from ..self_checks.memory_watch import FULL, measure

        with self._lock:
            if self._window is None and not self._in_video() and measure().ram != FULL:
                window = self._build(self.log)
                connect(window, self.stage, self._on_click)
                # the figure is not here, only what it has to show
                window.send({"art": "leihe", "an": True, "karte": True})
                window.send({"art": "schlaf", "an": True})
                self._window = window

    def open_on(self, screen: tuple[int, int, int, int]) -> bool:
        """From now on cards stand on this screen. False: it cannot, the stage has to come."""
        window = self._window
        if window is None or window.is_missing() or self._in_video():
            self.prepare()  # for the next one
            return False
        look_the_same(window, self.stage)
        lie_on(window, screen)
        window.send({"art": "schlaf", "an": False})
        self.stage.cards_go_to(window)
        return True

    def close_card(self) -> None:
        """The card has been answered: from now on they stand on the stage again."""
        if self.is_open:
            self.stage.cards_go_to(None)
            self._window.send({"art": "schlaf", "an": True})

    def check(self, is_busy: bool) -> None:
        """From the key loop. If it is not there, this is one comparison."""
        window = self._window
        if window is None:
            return
        if is_busy or self.is_open:
            self._needed_at = self._clock()
        if not window.is_alive():
            # a card that was open there goes on where the figure is
            self.stage.cards_go_to(None)
            self.log.write("kartenfenster_weg", grund=str(getattr(window, "reason", ""))[:120])
            self.end()
        elif self._clock() - self._needed_at > REST_S:
            self.end()

    def end(self) -> None:
        with self._lock:
            window, self._window = self._window, None
        if window is not None:
            threading.Thread(target=window.end, daemon=True).start()
