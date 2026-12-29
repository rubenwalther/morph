"""Screenshots for Claude, also the early one taken while the user still speaks."""

from __future__ import annotations

import threading
import time
from collections.abc import Sequence

from .errors import WrongInput

# an image taken while the user speaks is valid for the task only up to this age, and only if
# nothing has changed
EARLY_MAX_S = 2.0
# this fresh it must be when Claude gets it during speaking already (read_ahead.py), otherwise a new
# one
EARLY_FRESH_S = 0.3
# if the early image is just being taken, the task waits at most this long for it
EARLY_WAIT_S = 0.5


class ScreenImages:
    """Takes the screenshots of a task and translates image positions to the screen."""

    # -- image ------------------------------------------------------------------------------------
    def new_image(self, number: int | None = None) -> bytes:
        start = time.monotonic()
        try:
            self._image_at = self.clock()
            jpeg, self.view = self.eyes.image(number)
            self._look_again = False
            self.ask_writing_spot()  # for the place of a board
        finally:
            self.times["bild_s"] += time.monotonic() - start
        return jpeg

    # -- first image already while the user speaks ------------------------------------------------
    def prepare_in_background(self) -> None:
        """Prepare image and window state in a thread of its own and return at once.

        If one is being taken already, do nothing.
        """
        with self._early_lock:
            if self._early_thread is not None and self._early_thread.is_alive():
                return
            self._early_thread = threading.Thread(target=self.prepare, daemon=True)
            self._early_thread.start()

    def prepare(self) -> None:
        """Take the early image of the screen under the mouse and note the windows.

        It goes through eyes.ahead, so it is blacked out like every image. Nothing changes on
        Morph's screen and nothing about the view that clicks refer to; only the task sets that.
        """
        try:
            self._wake()
            eyes = self.eyes
            number = (
                eyes.work_screen_number()
                if hasattr(eyes, "work_screen_number")
                else eyes.pointer_screen()
                if hasattr(eyes, "pointer_screen")
                else (getattr(eyes, "number", 0) or 0)
            )
            start = self.clock()
            jpeg, view, fingerprint = eyes.ahead(number)
            self._early = {
                "jpeg": jpeg,
                "abbild": view,
                "nummer": number,
                "t": start,
                "merkmal": fingerprint,
                "fenster": self._window_text(),
            }
        # only speed: an error here must never hold anything up, the task then takes an image itself
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler_vorab_bild", grund=repr(error)[:200])

    def _check_early(self, early: dict | None) -> str:
        """Return "" if the early image holds, otherwise the reason why not."""
        if early is None:
            return "keines"
        if self.clock() - early["t"] > EARLY_MAX_S:
            return "zu alt"
        if early["nummer"] != (getattr(self.eyes, "number", 0) or 0):
            return "anderer Bildschirm"
        if not hasattr(self.eyes, "is_unchanged") or not self.eyes.is_unchanged(
            early["nummer"], early["abbild"], early["merkmal"]
        ):
            return "Bildschirm geändert"
        return ""

    def first_image(self) -> bytes:
        """Return the first image of a task (in the thread of the task, after schirm_melden).

        The early one, if it is at most EARLY_MAX_S old, comes from the same screen and nothing has
        changed since (pixels and windows); otherwise a new one. An early image counts only once.
        """
        start = time.monotonic()
        thread = self._early_thread
        if thread is not None and thread.is_alive():
            thread.join(EARLY_WAIT_S)
        early, self._early = self._early, None
        try:
            reason = self._check_early(early)
        except Exception as error:  # noqa: BLE001 - whatever failed, it takes a new image
            reason = f"Prüfung: {type(error).__name__}"
        self.times["bild_s"] += time.monotonic() - start
        if not reason:
            self.view, self._first_window, self._image_at = (
                early["abbild"],
                early["fenster"],
                early["t"],
            )
            self.log.write("vorab_bild", genutzt=True, alter_s=round(self.clock() - early["t"], 2))
            return early["jpeg"]
        if early is not None:
            self.log.write("vorab_bild", genutzt=False, grund=reason)
        self._first_window = None
        return self.new_image()

    def early_image(self) -> dict | None:
        """The same early image for Claude while the user still speaks (read_ahead.py).

        None if it failed.
        """
        thread = self._early_thread
        if thread is not None and thread.is_alive():
            thread.join(EARLY_WAIT_S)
        if (early := self._early) is None or self.clock() - early["t"] > EARLY_FRESH_S:
            self._early = None
            self.prepare()
            early = self._early
        return early

    def early_image_holds(self, early: dict) -> bool:
        """The sentence is complete: does the image Claude got still show the screen?

        If so, its coordinates count.
        """
        start = time.monotonic()
        try:
            # its age does not matter here, only whether it is still right
            holds = not self._check_early(early | {"t": self.clock()})
        except Exception:  # noqa: BLE001 - whatever failed, the early image is not used
            holds = False
        self.task_times["bild_s"] = round(
            self.task_times.get("bild_s", 0.0) + time.monotonic() - start, 3
        )
        if holds:
            self.view, self._first_window, self._early = early["abbild"], early["fenster"], None
        return holds

    def first_window_text(self) -> str:
        """Return the windows for the text of the task: those of the early image, once, or fresh
        ones.
        """
        text, self._first_window = self._first_window, None
        return text if text is not None else self._window_text()

    def _point(self, position: Sequence[float]) -> tuple[int, int]:
        if self.view is None:
            raise WrongInput("Zuerst ein Bild machen (screenshot)")
        return self.view.to_screen(*position)

    def _follow_front(
        self, wait: float = 0.0, before: object = None, old_windows: set | None = None
    ) -> str:
        """If the front window is on another screen, image and stage move there.

        With `before`: wait at most `wait` seconds until another window is in front.
        """
        self._wake()
        if not hasattr(self.hands, "front_centre") or not hasattr(self.eyes, "switch_to"):
            return ""
        area = self._fixed_area()
        # it has been fetched once already and is somewhere else all the same: Morph goes there
        # (below)
        if (
            area is not None
            and getattr(self.hands, "front_handle", lambda: None)() in self._already_moved
        ):
            area = old_windows = None
        # a work screen is chosen: the window comes to it; image and stage never move
        if area is not None:
            if self._front_to_work_screen(old_windows):
                return " (auf den Arbeitsbildschirm geholt)"
            try:
                centre = self.hands.front_centre()
            except (AttributeError, OSError):
                return ""
            left, top, width, height = area
            if centre is None or (
                left <= centre[0] < left + width and top <= centre[1] < top + height
            ):
                return ""
            return (
                " (das vordere Fenster liegt auf einem anderen Bildschirm und bleibt dort; Sie "
                "arbeiten weiter auf dem "
                "Arbeitsbildschirm. Seiten mit `webseite` öffnen, sie kommen in ein eigenes "
                "Browserfenster hier)"
            )
        # Windows opens a program where it was last: fetch the new window instead of changing the
        # screen
        if self._front_to_work_screen(old_windows):
            return " (auf diesen Bildschirm geholt)"
        end = time.monotonic() + wait
        while time.monotonic() < end:
            if before is not None and self.hands.front_handle() != before:
                time.sleep(0.05)  # the new window is in front, but perhaps not in its place yet
                break
            time.sleep(0.05)
        try:
            centre = self.hands.front_centre()
            if centre is None or not self.eyes.switch_to(*centre):
                return ""
        except (AttributeError, OSError):
            return ""
        jpeg = self.new_image()
        self.works_on(self.view, moved=True)
        where = self.screen_name(self.view)
        return (
            f" (das Fenster liegt auf dem anderen Bildschirm{f' ({where})' if where else ''}, ich "
            f"sehe jetzt diesen)"
            if jpeg
            else ""
        )
