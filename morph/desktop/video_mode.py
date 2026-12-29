"""Video mode: the stage (figure, drawings, stopwatch) can be seen in screen recordings like OBS or
the Xbox Game Bar, but never on the screenshots for Claude.

Normally the window of the stage is excluded from all recordings with
SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE = 0x11): Claude does not see it, but OBS and Game
Bar do not either. In video mode it is set to WDA_NONE (0). Before each screenshot of its own (eyes:
image, image while talking, comparison, zoom, waiting for calm) the stage excludes itself again
(0x11, then wait for two finished frames, DwmFlush) and confirms that with an answering line; only
then the photo is taken, afterwards it goes back to 0. In the recording the figure blinks briefly at
that (videomodus_blink_ms in the log). Without a confirmation within TIME_LIMIT_S: no photo, an
error, video mode off (safe instead of wrong).

It is hidden through the same affinity as in normal mode, not through the opacity: the stage is a
transparent window with an alpha layer of its own, and SetLayeredWindowAttributes on it can make the
background opaque. So a photo in video mode is taken exactly like every photo in normal mode.
Measured on the PC: in 1103 photos every "unsichtbar" came in time, mostly after 31 ms, after 141 ms
at the latest.

Without blinking (underneath.py, experiment "versuche.ohne_blinzeln"): the stage stays, and what it
covers comes from the window underneath. Then for_photo gives a cover with which eyes.py clears up
the raw image. The way from above stays the fallback (blink=True) if that does not work or too much
would stay grey.

It is switched at once, also in the middle of a task: if a photo is being taken right now, the
switching waits until it is finished (and the other way round), never both at the same time. The
counterpart to hiding is with_stage: for exactly one photo the stage is visible, so that Claude can
look at its drawings and copy them (tool ausschnitt).
"""

from __future__ import annotations

import contextlib
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

TIME_LIMIT_S = 0.3  # at most this long a photo waits for "unsichtbar"
# this long for "sichtbar": for that the page first paints a ground under the drawing
PHOTO_LIMIT_S = 1.5
# this is what the stage answers to "decke" as long as it is changing the screen
IS_MOVING = "zieht um"
START_S = 15.0  # this long the stage may take to load at the start


class StageVisibleError(OSError):
    """The stage has not confirmed that it is hidden before a photo: no photo (OSError: Claude gets
    a tool error).
    """


class NoReplacementError(OSError):
    """Without blinking this image does not work (underneath.py): the stage does not say where it
    paints, or too much would stay grey. Then it hides itself as before.
    """


class Curtain:
    """Main program side of video mode.

    stage: ask(command, time_limit) -> answer or None, send(command), is_alive(). gone(reason): is
    called when video mode goes off because of an error (main program: remember, say).
    """

    def __init__(
        self,
        stage: Any,
        log: Any = None,
        gone: Callable[[str], object] | None = lambda reason: None,
        clock: Callable[[], float] = time.monotonic,
        time_limit_s: float = TIME_LIMIT_S,
    ) -> None:
        self.stage, self.log, self.gone, self.clock, self.time_limit_s = (
            stage,
            log,
            gone,
            clock,
            time_limit_s,
        )
        self.is_on = False
        # the stage can be visible in photos right now: video mode on or its end unconfirmed
        self.uncertain = False
        # one photo after the other, and never switch while one is being taken; nested in the same
        # thread, hide only once
        self._lock = threading.RLock()
        self._depth = 0
        self._showing = False  # a photo WITH the stage is being taken right now
        # without blinking: underneath.Underneath, from the main program; None: as up to 9.1
        self.underneath: Any = None
        self._cover = None  # as long as such a photo is being taken
        self._switched = 0
        # does the fine frame around the screen stand (recording_frame.py)? The stage says so when
        # switching on
        self.frame = False

    def _write(self, kind: str, **fields: Any) -> None:
        if self.log is not None:
            self.log.write(kind, **fields)

    @staticmethod
    def _ok(answer: object) -> bool:
        return isinstance(answer, dict) and answer.get("ok") is True

    def _is_alive(self) -> bool:
        is_alive = getattr(self.stage, "is_alive", None)
        return bool(is_alive()) if is_alive is not None else True

    def _exclude_again(self) -> bool:
        """Exclude the stage again (0x11).

        Only with a confirmation it counts as safe; without a stage there is nothing to see.
        """
        if not self._is_alive():
            self.uncertain = False
            return True
        ok = self._ok(self.stage.ask({"art": "videomodus", "an": False}, self.time_limit_s))
        if ok:
            self.uncertain = False
        return ok

    def switch(self, is_on: bool) -> bool:
        """Video mode on or off.

        True if the stage has confirmed it. Without a confirmation when switching on it stays off.
        Counts at once, also in the middle of a task: if a photo is being taken right now, it is
        finished first (fractions of a second at most).
        """
        with self._lock:
            self._switched += 1
            if is_on:
                if not self._is_alive():
                    self._write("videomodus", an=False, grund="keine Bühne")
                    return False
                # even before the answer: from now on every photo only with a confirmation
                self.uncertain, self.is_on = True, True
                answer = self.stage.ask({"art": "videomodus", "an": True}, self.time_limit_s)
                if not self._ok(answer):
                    self.is_on = False
                    self._exclude_again()
                    self._write("videomodus", an=False, grund=self._reason(answer))
                    return False
                self.frame = answer.get("rand") is True
                self._write("videomodus", an=True, rand=self.frame)
                return True
            self.is_on = False
            ok = self._exclude_again()
            self._write("videomodus", an=False, bestaetigt=ok)
            return ok

    def at_start(self, time_limit_s: float = START_S) -> bool:
        """Video mode was remembered, but the stage is still loading.

        Until it answers it stays excluded as otherwise too, and no photo waits for it. If the user
        switches it themselves in this time, that counts.
        """
        before = self._switched
        # without the lock, and it changes nothing
        answer = self.stage.ask({"art": "videomodus", "an": False}, time_limit_s)
        if not self._ok(answer):
            self._write("videomodus", an=False, grund=self._reason(answer))
            return False
        with self._lock:
            return before == self._switched and self.switch(True)

    @staticmethod
    def _reason(answer: dict | None) -> str:
        return "keine Antwort" if answer is None else str(answer.get("grund", "abgelehnt"))[:80]

    @contextlib.contextmanager
    def for_photo(self, purpose: str = "bild", blink: bool = False) -> Iterator[Any]:
        """Around every screenshot of its own: in video mode hide before it (with a confirmation),
        show again after it.

        Gives None: the stage is not on it. Or a cover (underneath.py): it is on it, and the raw
        image only counts once the cover has cleared it up. blink: hide in any case.
        """
        with self._lock:
            if self._showing:
                raise StageVisibleError(
                    "Gerade entsteht ein Bild mit Bühne, darum kein gewöhnliches."
                )
            if self._cover is not None and not blink:  # nested: it is still standing there
                yield self._cover
                return
            if (
                self.underneath is not None
                and self.is_on
                and not blink
                and not self._depth
                and self._is_alive()
            ):
                yield from self._with_cover(purpose)
                return
            if self._depth or not self.uncertain or not self._is_alive():
                self._depth += 1
                try:
                    yield
                finally:
                    self._depth -= 1
                return
            started = self.clock()
            answer = self.stage.ask({"art": "verbergen"}, self.time_limit_s)
            waited_ms = round((self.clock() - started) * 1000)
            if not self._ok(answer):
                reason, was_on = self._reason(answer), self.is_on
                self._write("videomodus_fehler", grund=reason, wofuer=purpose, warte_ms=waited_ms)
                self.is_on = False
                self._exclude_again()
                try:
                    # otherwise only a photo with the stage was not confirmed to its end
                    if was_on and self.gone is not None:
                        self.gone(reason)
                except Exception as error:  # the reporting may never cover up the error
                    self._write(
                        "videomodus_fehler", grund=f"melden: {error!r}"[:120], wofuer=purpose
                    )
                raise StageVisibleError(
                    "Die Bühne hat das Ausblenden nicht bestätigt. Kein Bild gemacht"
                    + (", der Videomodus ist jetzt aus" if was_on else "")
                    + ". Bitte nochmals versuchen."
                )
            if not self.is_on:
                # excluded with a confirmation and no "zeigen" after it: safe again
                self.uncertain = False
            self._depth += 1
            try:
                yield
            finally:
                self._depth -= 1
                if self.is_on:
                    self.stage.send({"art": "zeigen"})
                self._write(
                    "videomodus_blink",
                    videomodus_blink_ms=round((self.clock() - started) * 1000),
                    warte_ms=waited_ms,
                    wofuer=purpose,
                )

    def _with_cover(self, purpose: str) -> Iterator[Any]:
        started = self.clock()
        try:  # for a mere comparison the page does not have to have finished painting
            self._cover = self.underneath.begin(
                self.time_limit_s, settled=purpose not in ("ruhe", "vergleich", "stelle")
            )
        except OSError as error:
            self._write("video_foto_fehler", grund=str(error)[:120], wofuer=purpose)
            raise
        try:
            yield self._cover
        finally:
            state, self._cover = self._cover.stats, None
            if purpose not in ("ruhe", "schaut"):  # these come several times a second
                self._write(
                    "video_foto",
                    ms=round((self.clock() - started) * 1000),
                    wofuer=purpose,
                    **(
                        {
                            "grau_prozent": round(state.grey_share * 100, 2),
                            "stellen": state.spots,
                            "fenster": state.windows,
                        }
                        if state
                        else {}
                    ),
                    **({"warum": sorted(set(state.why))[:4]} if state and state.why else {}),
                )

    @contextlib.contextmanager
    def with_stage(self, what: dict | None = None, purpose: str = "ausschnitt") -> Iterator[Any]:
        """The counterpart to for_photo: for exactly one photo the stage is visible, afterwards it
        is as before again, also after an error. what: for the page, for example {"nrn": [...]}
        (buehne.js foto). Gives its answer, with the position of the drawings (kasten) in real
        pixels.
        """
        with self._lock:
            # in the middle of an ordinary photo it would be seen on it
            if self._depth or self._showing or self._cover is not None:
                raise OSError("Gerade entsteht ein anderes Bild.")
            if not self._is_alive():
                raise OSError("Die Bühne läuft nicht, darum gibt es kein Bild der Zeichnungen.")
            # from here on every ordinary photo needs a confirmation until the end is confirmed
            started, self.uncertain, self._showing = self.clock(), True, True
            try:
                answer = self.stage.ask({"art": "foto", "an": True, **(what or {})}, PHOTO_LIMIT_S)
                if not self._ok(answer):
                    self._write("buehne_foto_fehler", grund=self._reason(answer), wofuer=purpose)
                    raise OSError(
                        f"Die Bühne liess sich nicht fotografieren: {self._reason(answer)}."
                    )
                yield answer
            finally:
                self._showing = False
                ok = self._ok(self.stage.ask({"art": "foto", "an": False}, self.time_limit_s))
                if ok and not self.is_on:
                    self.uncertain = False
                self._write(
                    "buehne_foto",
                    ms=round((self.clock() - started) * 1000),
                    bestaetigt=ok,
                    wofuer=purpose,
                )
