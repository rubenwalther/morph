"""Windows-Zwischenablage für Text (CF_UNICODETEXT) und Bilder (CF_DIB). Nur ctypes. UNTER WINDOWS NOCH NIE GELAUFEN.

Für das schnelle Einfügen von Text (Werkzeug type, ab etwa 20 Zeichen): lesen, was der Nutzer dort hatte, eigenen Text hineinlegen,
nach dem Einfügen zurücklegen. Eigener Text wird als "nicht in den Verlauf, nicht in die Cloud" markiert (Formate
CanIncludeInClipboardHistory und CanUploadToCloudClipboard mit 0, laut Microsoft-Dokumentation zum Zwischenablage-Verlauf).
Ausserhalb von Windows wirft jede Funktion OSError: dann wird getippt.
"""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager

CF_UNICODETEXT, CF_DIB = 13, 8
_api = None


def _windows():
    global _api
    if sys.platform != "win32":
        raise OSError("Die Zwischenablage gibt es hier nur unter Windows.")
    if _api is None:
        import ctypes as C
        from ctypes import wintypes as W
        k32, u32 = C.WinDLL("kernel32", use_last_error=True), C.WinDLL("user32", use_last_error=True)
        # Ohne restype schneidet ctypes 64-Bit-Handles auf 32 Bit ab
        for lib, name, res, args in [
                (k32, "GlobalAlloc", W.HGLOBAL, [W.UINT, C.c_size_t]), (k32, "GlobalLock", W.LPVOID, [W.HGLOBAL]),
                (k32, "GlobalUnlock", W.BOOL, [W.HGLOBAL]), (k32, "GlobalFree", W.HGLOBAL, [W.HGLOBAL]),
                (k32, "GlobalSize", C.c_size_t, [W.HGLOBAL]),
                (u32, "CreateWindowExW", W.HWND, [W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, C.c_int, C.c_int, C.c_int, C.c_int,
                                                   W.HWND, W.HMENU, W.HINSTANCE, W.LPVOID]),
                (u32, "DestroyWindow", W.BOOL, [W.HWND]), (u32, "OpenClipboard", W.BOOL, [W.HWND]),
                (u32, "EmptyClipboard", W.BOOL, []), (u32, "CloseClipboard", W.BOOL, []),
                (u32, "SetClipboardData", W.HANDLE, [W.UINT, W.HANDLE]), (u32, "GetClipboardData", W.HANDLE, [W.UINT]),
                (u32, "IsClipboardFormatAvailable", W.BOOL, [W.UINT]), (u32, "CountClipboardFormats", C.c_int, []),
                (u32, "RegisterClipboardFormatW", W.UINT, [W.LPCWSTR]), (u32, "GetClipboardSequenceNumber", W.DWORD, [])]:
            f = getattr(lib, name)
            f.restype, f.argtypes = res, args
        _api = (C, k32, u32)
    return _api


@contextmanager
def _offen():
    """Öffnet die Zwischenablage mit einem unsichtbaren Fenster als Besitzer (mit NULL darf SetClipboardData scheitern)."""
    C, k32, u32 = _windows()
    fenster = u32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    try:
        for _ in range(40):  # ein anderes Programm kann die Zwischenablage kurz offen haben
            if u32.OpenClipboard(fenster):
                break
            time.sleep(0.025)
        else:
            raise OSError("Die Zwischenablage ist gerade besetzt.")
        try:
            yield C, k32, u32
        finally:
            u32.CloseClipboard()
    finally:
        if fenster:
            u32.DestroyWindow(fenster)


def _global(C, k32, roh: bytes):
    speicher = k32.GlobalAlloc(0x0002, max(len(roh), 1))  # GMEM_MOVEABLE
    if not speicher:
        raise OSError("Kein Speicher für die Zwischenablage.")
    ort = k32.GlobalLock(speicher)
    if not ort:
        k32.GlobalFree(speicher)
        raise OSError("Speicher für die Zwischenablage liess sich nicht sperren.")
    C.memmove(ort, roh, len(roh))
    k32.GlobalUnlock(speicher)
    return speicher


def setze(format_nr: int, roh: bytes, privat: bool = False) -> int:
    """Ersetzt den Inhalt der Zwischenablage. privat: nicht in Verlauf und Cloud. Gibt die neue Folgenummer zurück."""
    with _offen() as (C, k32, u32):
        if not u32.EmptyClipboard():
            raise OSError("Die Zwischenablage liess sich nicht leeren.")
        speicher = _global(C, k32, roh)
        if not u32.SetClipboardData(format_nr, speicher):  # danach gehört der Speicher Windows
            k32.GlobalFree(speicher)
            raise OSError(f"SetClipboardData scheiterte (Fehler {C.get_last_error()}).")
        if privat:
            for name in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
                nr = u32.RegisterClipboardFormatW(name)
                if nr:
                    try:
                        extra = _global(C, k32, (0).to_bytes(4, "little"))  # DWORD 0: nein
                        if not u32.SetClipboardData(nr, extra):
                            k32.GlobalFree(extra)
                    except OSError:
                        pass  # ohne die Markierung geht es trotzdem
    return nummer()


def setze_text(text: str) -> int:
    return setze(CF_UNICODETEXT, (text + "\0").encode("utf-16-le"), privat=True)


def lies() -> tuple[str, str | None]:
    """("text", Inhalt), ("leer", None) oder ("anderes", None) für Bilder, Dateien und Ähnliches."""
    with _offen() as (C, k32, u32):
        if u32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            griff = u32.GetClipboardData(CF_UNICODETEXT)
            if not griff:
                return "anderes", None
            ort = k32.GlobalLock(griff)
            if not ort:
                return "anderes", None
            try:
                return "text", C.wstring_at(ort, k32.GlobalSize(griff) // 2).split("\0", 1)[0]
            finally:
                k32.GlobalUnlock(griff)
        if u32.CountClipboardFormats() == 0:
            return "leer", None
        return "anderes", None


def leere() -> int:
    with _offen() as (C, k32, u32):
        u32.EmptyClipboard()
    return nummer()


def nummer() -> int:
    """Folgenummer der Zwischenablage: ändert sich bei jedem neuen Inhalt (auch wenn der Nutzer selbst kopiert)."""
    _C, _k32, u32 = _windows()
    return int(u32.GetClipboardSequenceNumber())
