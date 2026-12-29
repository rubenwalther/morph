"""Which shape and size the mouse pointer of Windows has right now, so that the skin can lie down
around it (web/zeiger.js).

It is asked in the process of the stage, together with the position of the mouse, and only if
[buehne] zeiger is on: whoever clicks never waits for it. It is only read; the pointer itself stays
as it is.
"""

from __future__ import annotations

import ctypes as C
import sys
import time
from collections.abc import Callable
from typing import Any

# IDC_ARROW, IDC_APPSTARTING, IDC_HELP, IDC_HAND, IDC_IBEAM
SHAPES = {32512: "pfeil", 32650: "pfeil", 32651: "pfeil", 32649: "hand", 32513: "strich"}
# double arrows, crosshair, a program's own pointers; and while typing Windows often hides it
UNKNOWN, HIDDEN = "perle", "weg"
FRESH_S = 5.0  # this long the identifiers and the set size count


class _Point(C.Structure):
    _fields_ = [("x", C.c_long), ("y", C.c_long)]


class _Cursor(C.Structure):
    _fields_ = [
        ("cbSize", C.c_uint32),
        ("flags", C.c_uint32),
        ("hCursor", C.c_void_p),
        ("ptScreenPos", _Point),
    ]


def _user32() -> Any:
    user32 = C.WinDLL("user32")
    user32.GetCursorInfo.restype, user32.GetCursorInfo.argtypes = C.c_int, [C.POINTER(_Cursor)]
    user32.LoadCursorW.restype, user32.LoadCursorW.argtypes = C.c_void_p, [C.c_void_p, C.c_void_p]
    return user32


def _basic_size() -> int:
    """Settings, accessibility, mouse pointer: 32 is the usual size, 256 the largest."""
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as key:
        return int(winreg.QueryValueEx(key, "CursorBaseSize")[0])


class PointerShape:
    def __init__(
        self,
        user32: Any = None,
        size: Callable[[], int] = _basic_size,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.is_on, self.user32, self.size, self.clock = False, user32, size, clock
        self._known: dict[int, str] = {}
        self._size, self._since = 1.0, -1e9

    def read(self) -> dict:
        """{"form": ..., "gross": ...}; empty if the skin is off or there is no Windows.

        If something is stuck, it is the pearl: that one fits every pointer.
        """
        if not self.is_on or self.user32 is None and sys.platform != "win32":
            return {}
        try:
            self.user32 = self.user32 or _user32()
            if self.clock() - self._since > FRESH_S:
                self._ask_for()
            info = _Cursor(cbSize=C.sizeof(_Cursor))
            if not self.user32.GetCursorInfo(C.byref(info)):  # on the lock screen for example
                return {"form": HIDDEN, "gross": self._size}
            return {
                "form": self._known.get(info.hCursor or 0, UNKNOWN) if info.flags & 1 else HIDDEN,
                "gross": self._size,
            }
        except (OSError, AttributeError, ValueError):
            return {"form": UNKNOWN, "gross": 1.0}

    def _ask_for(self) -> None:
        self._since = self.clock()
        self._known = {
            handle: shape
            for number, shape in SHAPES.items()
            if (handle := self.user32.LoadCursorW(None, number))
        }
        try:
            self._size = min(max(self.size() / 32, 1.0), 8.0)
        # never changed: then the entry does not exist
        except (OSError, ImportError, ValueError, TypeError):
            self._size = 1.0
