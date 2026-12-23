"""Welche Form und Grösse der Mauszeiger von Windows gerade hat, damit sich die Haut um ihn legen kann (web/zeiger.js).

Gefragt wird im Prozess der Bühne, zusammen mit der Lage der Maus, und nur, wenn [buehne] zeiger an ist: Wer klickt, wartet nie darauf. Es wird nur gelesen;
der Zeiger selbst bleibt, wie er ist.
"""
from __future__ import annotations

import ctypes as C
import sys
import time

FORMEN = {32512: "pfeil", 32650: "pfeil", 32651: "pfeil", 32649: "hand", 32513: "strich"}  # IDC_ARROW, IDC_APPSTARTING, IDC_HELP, IDC_HAND, IDC_IBEAM
UNBEKANNT, VERSTECKT = "perle", "weg"  # Doppelpfeile, Fadenkreuz, eigene Zeiger eines Programms; und beim Tippen blendet Windows ihn oft aus
FRISCH_S = 5.0  # so lange gelten die Kennungen und die eingestellte Grösse


class _Punkt(C.Structure):
    _fields_ = [("x", C.c_long), ("y", C.c_long)]


class _Zeiger(C.Structure):
    _fields_ = [("cbSize", C.c_uint32), ("flags", C.c_uint32), ("hCursor", C.c_void_p), ("ptScreenPos", _Punkt)]


def _windows():
    u = C.WinDLL("user32")
    u.GetCursorInfo.restype, u.GetCursorInfo.argtypes = C.c_int, [C.POINTER(_Zeiger)]
    u.LoadCursorW.restype, u.LoadCursorW.argtypes = C.c_void_p, [C.c_void_p, C.c_void_p]
    return u


def _grundgroesse() -> int:
    """Einstellungen, Barrierefreiheit, Mauszeiger: 32 ist die übliche Grösse, 256 die grösste."""
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Cursors") as k:
        return int(winreg.QueryValueEx(k, "CursorBaseSize")[0])


class Zeigerform:
    def __init__(self, user32=None, groesse=_grundgroesse, uhr=time.monotonic):
        self.an, self.user32, self.groesse, self.uhr = False, user32, groesse, uhr
        self._kennt: dict[int, str] = {}
        self._gross, self._seit = 1.0, -1e9

    def lies(self) -> dict:
        """{"form": ..., "gross": ...}; leer, wenn die Haut aus ist oder es kein Windows gibt. Klemmt etwas, ist es die Perle: Die passt zu jedem Zeiger."""
        if not self.an or self.user32 is None and sys.platform != "win32":
            return {}
        try:
            self.user32 = self.user32 or _windows()
            if self.uhr() - self._seit > FRISCH_S:
                self._frage_nach()
            z = _Zeiger(cbSize=C.sizeof(_Zeiger))
            if not self.user32.GetCursorInfo(C.byref(z)):  # etwa am Sperrbildschirm
                return {"form": VERSTECKT, "gross": self._gross}
            return {"form": self._kennt.get(z.hCursor or 0, UNBEKANNT) if z.flags & 1 else VERSTECKT, "gross": self._gross}
        except (OSError, AttributeError, ValueError):
            return {"form": UNBEKANNT, "gross": 1.0}

    def _frage_nach(self) -> None:
        self._seit = self.uhr()
        self._kennt = {h: form for nr, form in FORMEN.items() if (h := self.user32.LoadCursorW(None, nr))}
        try:
            self._gross = min(max(self.groesse() / 32, 1.0), 8.0)
        except (OSError, ImportError, ValueError, TypeError):  # nie verstellt: Dann gibt es den Eintrag nicht
            self._gross = 1.0
