"""One colour for everything of the app's window that can be seen, and what happened to it while the
user was dragging it.

A window consists of five layers, and each can stand there alone for a moment: when shown for the
first time, when enlarged, on a screen with another scale, when reloading. If each has a colour of
its own, it flashes black or white then. That is why all have the same background, in dark and in
light (the board "Von Hand" is dark in the app):
- page: html and body, --grund in web/buehne.css; the tone is already in the address
  (web/app/anfang.js), so it is right from the first image on
- web view: QWebEnginePage.setBackgroundColor, until the page is there and where it has not painted
  yet
- Qt window: the palette (Window). No stylesheet: that did not paint reliably with a class of its
  own, and the dialogs in front of it inherited it
- window class: its brush, and what Windows lets erase (WM_ERASEBKGND) before Qt has finished the
  first image
- frame: the title bar of Windows 11, and dark or light for the signs on it; Windows 10 knows only
  the second

What cannot be reached here: if the window gets larger, Windows shows in the new strip, until Qt has
painted, the colour of the Direct3D surface (black). Qt does not give access to it.

app_window.py calls it; for the checks on the desk, user32, dwmapi and gdi32 come from outside.
"""

from __future__ import annotations

import ctypes
import time
from collections.abc import Callable
from typing import Any

# like --grund in web/buehne.css (test_fensterfarbe.py)
BACKGROUND = {"dunkel": "#1f1f1f", "hell": "#ffffff"}
INK = {"dunkel": "#efefef", "hell": "#1a1a1a"}

WM_SIZE, WM_ERASE, WM_SETTING, WM_THEME = 0x0005, 0x0014, 0x001A, 0x031A
# WM_ENTERSIZEMOVE, WM_EXITSIZEMOVE, WM_DPICHANGED
WM_DRAG_BEGINS, WM_DRAG_ENDS, WM_SCALE = 0x0231, 0x0232, 0x02E0


def tone_of(appearance: object) -> str:
    """From [buehne] aussehen: "hell" or "dunkel"."""
    return "hell" if appearance == "hell" else "dunkel"


def colour_ref(colour: str) -> int:
    """ "#rrggbb" as a COLORREF (0x00bbggrr)."""
    red, green, blue = (int(colour[i : i + 2], 16) for i in (1, 3, 5))
    return blue << 16 | green << 8 | red


class _Rect(ctypes.Structure):  # RECT
    _fields_ = [(count, ctypes.c_long) for count in ("left", "top", "right", "bottom")]


class WindowFrame:
    """The two layers that belong to Windows: window class and title bar.

    If this version of Windows cannot do some of it, it stays as it was.
    """

    def __init__(self, user32: Any, dwmapi: Any, gdi32: Any) -> None:
        self.user32, self.dwmapi, self.gdi32 = user32, dwmapi, gdi32
        # one per colour, two in all: the window class keeps it, so it stays until the end
        self._brushes: dict[int, int] = {}
        handle_type, int_type = ctypes.c_void_p, ctypes.c_int
        for lib, name, res, args in (
            (gdi32, "CreateSolidBrush", handle_type, [ctypes.c_uint]),
            (user32, "FillRect", int_type, [handle_type, handle_type, handle_type]),
            (user32, "GetClientRect", int_type, [handle_type, handle_type]),
            (user32, "SetClassLongPtrW", handle_type, [handle_type, int_type, handle_type]),
            (
                dwmapi,
                "DwmSetWindowAttribute",
                ctypes.c_long,
                [handle_type, ctypes.c_uint, handle_type, ctypes.c_uint],
            ),
            (user32, "IsWindowArranged", int_type, [handle_type]),
        ):
            try:
                function = getattr(lib, name)
                function.restype, function.argtypes = res, args
            except AttributeError:  # this version of Windows does not know it
                pass

    def brush(self, tone: str) -> int:
        colour = colour_ref(BACKGROUND[tone])
        if colour not in self._brushes:
            self._brushes[colour] = self.gdi32.CreateSolidBrush(colour)
        return self._brushes[colour]

    def paint(self, hwnd: int, tone: str) -> None:
        # DWMWA_USE_IMMERSIVE_DARK_MODE, DWMWA_CAPTION_COLOR (from Windows 11 on)
        for number, value in ((20, int(tone == "dunkel")), (35, colour_ref(BACKGROUND[tone]))):
            self.dwmapi.DwmSetWindowAttribute(hwnd, number, ctypes.byref(ctypes.c_int(value)), 4)
        self.user32.SetClassLongPtrW(hwnd, -10, self.brush(tone))  # GCLP_HBRBACKGROUND

    def fill(self, hwnd: int, canvas: int, tone: str) -> bool:
        """Windows wants the background erased.

        Qt would do nothing, and until its first image there would be whatever was in memory.
        """
        rect = _Rect()
        return bool(
            canvas
            and self.user32.GetClientRect(hwnd, ctypes.byref(rect))
            and self.user32.FillRect(canvas, ctypes.byref(rect), self.brush(tone))
        )

    def is_docked(self, hwnd: int) -> bool:
        """Did the user put it at the edge or into a grid of Windows 11?

        Then its size must be left alone.
        """
        try:
            return bool(self.user32.IsWindowArranged(hwnd))
        except (AttributeError, OSError):
            return False


def frame_of_this_pc() -> WindowFrame | None:
    """The one of this PC; None where there is no Windows."""
    import sys

    if sys.platform != "win32":
        return None
    from ..desktop import windows as w

    return WindowFrame(w.user32, w.dwmapi, ctypes.WinDLL("gdi32"))


class DragChanges:
    """What happened to the window while it was dragged: another scale, another size. If it flashes
    on the PC, the log says what changed in the same moment. Only keywords and numbers.

    report(what, numbers): "gezogen" after every drag; "skala" if the scale changed otherwise
    (Windows switched over, screen plugged in); "neu" if Qt created the window anew (app_window.py).
    where(): how to recognise the screen it is on.
    """

    AT_MOST = 6  # so many changes of the scale are listed one by one

    def __init__(
        self,
        report: Callable[[str, dict], object],
        where: Callable[[], object] = lambda: None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.report, self.where, self.clock = report, where, clock
        self.is_dragged = False
        self._scale = 0  # percent, last seen
        self._began, self._sizes = 0.0, 0
        self._dimensions: int | None = None
        self._changes: list[list[int]] = []
        self._came_from: object = None

    def _reset(self) -> None:
        self._began, self._sizes, self._dimensions, self._changes, self._came_from = (
            self.clock(),
            0,
            None,
            [],
            self.where(),
        )

    def opened_with(self, percent: int) -> None:
        """The scale the window opened with: otherwise the first change does not know where it came
        from.
        """
        self._scale = self._scale or percent

    def take(self, message: int, wparam: int, lparam: int) -> None:
        if message == WM_DRAG_BEGINS:
            self._reset()
            self.is_dragged = True
        elif message == WM_SCALE:
            new, old = round((wparam & 0xFFFF) / 96 * 100), self._scale
            self._scale = new
            if self.is_dragged:
                self._changes.append([old, new])
            elif old != new:
                self.report("skala", {"von": old, "nach": new})
        elif message == WM_SIZE and self.is_dragged:
            self._sizes, self._dimensions = self._sizes + (lparam != self._dimensions), lparam
        elif message == WM_DRAG_ENDS and self.is_dragged:
            self.is_dragged = False
            out: dict[str, Any] = {
                "ms": round((self.clock() - self._began) * 1000),
                "groesse": self._sizes,
                "skala": len(self._changes),
                "schirm": self.where() != self._came_from,
            }
            if self._changes:
                out["wechsel"] = self._changes[: self.AT_MOST]
            self.report("gezogen", out)
