"""A fine, calm frame around the screen as long as video mode is running: so one sees that the
figure is being recorded right now.

It only belongs to whoever sits in front of it. It is excluded from every recording: it is not in
the video, and it is missing by itself on the images for Claude, so nothing has to be replaced
(underneath.py) and nothing blinks. That is why these are four narrow windows of their own and no
line on the page of the stage: that one can be seen in video mode, after all. They never take a
click. If one cannot be excluded or kept click-through, the whole frame is gone: rather no frame
than one in the video or in the way.

Called from the process of the stage (stage.main); the self-test says how it went (check video).
"""

from __future__ import annotations

from collections.abc import Callable
from ctypes import wintypes
from typing import Any

# mint, somewhat calmer than the light of the figure: visible on white and on black; real pixels
COLOUR, THICKNESS = "#4fc4b2", 2
EXCLUDED = 0x11  # WDA_EXCLUDEFROMCAPTURE
HWND_TOPMOST = wintypes.HWND(-1)


def strips(
    left: int, top: int, width: int, height: int, thickness: int = THICKNESS
) -> list[tuple[int, int, int, int]]:
    """Four strips (left, top, width, height) at the very edge of this screen.

    They do not overlap, otherwise the corners would be darker.
    """
    inner = height - 2 * thickness
    return [
        (left, top, width, thickness),
        (left, top + height - thickness, width, thickness),
        (left, top + thickness, thickness, inner),
        (left + width - thickness, top + thickness, thickness, inner),
    ]


class RecordingFrame:
    """build() -> an empty window without a frame (Qt); user32: Windows; click_through(user32, hwnd)
    -> "", "wieder" or "nein" (controls.keep_click_through).
    """

    def __init__(
        self, build: Callable[[], Any], user32: Any, click_through: Callable[[Any, int], str]
    ) -> None:
        self.build, self.user32, self.click_through = build, user32, click_through
        self.windows: list = []
        self.stands = self.has_failed = False

    def put_around(self, screen: tuple[int, int, int, int] | None) -> bool:
        """Around this screen (left, top, width, height in real pixels); None: away.

        Returns whether it stands now.
        """
        if screen is None or self.has_failed:
            return self._away()
        try:
            while len(self.windows) < 4:
                self.windows.append(self.build())
            for window, (left, top, width, height) in zip(
                self.windows, strips(*screen), strict=False
            ):
                hwnd = int(window.winId())
                # both before it is seen
                if (
                    not self.user32.SetWindowDisplayAffinity(hwnd, EXCLUDED)
                    or self.click_through(self.user32, hwnd) == "nein"
                ):
                    raise OSError("nicht ausgenommen")
                window.show()
                # Qt can build the window anew while showing it
                if not self.user32.SetWindowDisplayAffinity(hwnd, EXCLUDED):
                    raise OSError("nicht ausgenommen")
                # NOACTIVATE, SHOWWINDOW
                self.user32.SetWindowPos(hwnd, HWND_TOPMOST, left, top, width, height, 0x0050)
        # noqa: BLE001  it is decoration: neither the stage nor video mode depends on it
        except Exception:
            self.has_failed = True
            return self._away()
        self.stands = True
        return True

    def check(self) -> None:
        """With every look at the mouse: if the frame took it, nothing at the edge could be clicked
        any more, for example the cross of a large window.
        """
        if self.stands and any(
            self.click_through(self.user32, int(window.winId())) == "nein"
            for window in self.windows
        ):
            self.has_failed = True
            self._away()

    def _away(self) -> bool:
        self.stands = False
        for window in self.windows:
            window.hide()
        return False
