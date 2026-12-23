"""Windows-Zwischenablage für Text (CF_UNICODETEXT) und Bilder (CF_DIB). Nur ctypes. Einfügen und Zurücklegen von Text liefen am PC (Stand 22.12.2026).

Für das schnelle Einfügen von Text (Werkzeug type, ab etwa 20 Zeichen): lesen, was der Nutzer dort hatte, eigenen Text hineinlegen,
nach dem Einfügen zurücklegen. Eigener Text wird als "nicht in den Verlauf, nicht in die Cloud" markiert (Formate
CanIncludeInClipboardHistory und CanUploadToCloudClipboard mit 0, dazu das dritte in SCHUTZ, laut Microsoft-Dokumentation zum
Zwischenablage-Verlauf).
Ausserhalb von Windows wirft jede Funktion OSError: dann wird getippt.
"""
from __future__ import annotations

import sys
import time
from contextlib import contextmanager

CF_UNICODETEXT, CF_DIB = 13, 8
# Welche Formate neben dem Text liegen dürfen, damit er sich zurücklegen lässt: CF_TEXT, CF_OEMTEXT, CF_LOCALE entstehen von selbst;
# HTML und RTF (Kopie aus Browser, Mail, Word ohne Objekte) kommen mit zurück. Alles andere (Excel, Dateien, OLE) lässt er in Ruhe.
VON_SELBST = frozenset({1, 7, 16, CF_UNICODETEXT})
MIT_FORMAT = ("HTML Format", "Rich Text Format")
SCHUTZ = ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard", "ExcludeClipboardContent" "FromMonitorProcessing")
# Beiwerk, ohne das der Inhalt derselbe bleibt: von den Browsern, und die zwei Hüllen, die viele Programme auch um reinen Text legen
EGAL = ("Chromium ", "chromium/", "text/", "WebKit ", "DataObject", "Ole Private Data")
MAX_FORMAT = 4_000_000  # grössere Stücke nicht kopieren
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
                (u32, "RegisterClipboardFormatW", W.UINT, [W.LPCWSTR]), (u32, "GetClipboardSequenceNumber", W.DWORD, []),
                (u32, "EnumClipboardFormats", W.UINT, [W.UINT]), (u32, "GetClipboardFormatNameW", C.c_int, [W.UINT, W.LPWSTR, C.c_int])]:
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


def setze(format_nr: int, roh: bytes, privat: bool = False, dazu: dict[str, bytes] | None = None) -> int:
    """Ersetzt den Inhalt der Zwischenablage. privat: nicht in Verlauf und Cloud. dazu: weitere Formate nach Namen (HTML, RTF).
    Gibt die neue Folgenummer zurück."""
    with _offen() as (C, k32, u32):
        if not u32.EmptyClipboard():
            raise OSError("Die Zwischenablage liess sich nicht leeren.")
        speicher = _global(C, k32, roh)
        if not u32.SetClipboardData(format_nr, speicher):  # danach gehört der Speicher Windows
            k32.GlobalFree(speicher)
            raise OSError(f"SetClipboardData scheiterte (Fehler {C.get_last_error()}).")
        for name, inhalt in (dazu or {}).items():
            nr = u32.RegisterClipboardFormatW(name)
            if nr:
                extra = _global(C, k32, inhalt)
                if not u32.SetClipboardData(nr, extra):
                    k32.GlobalFree(extra)
        if privat:
            for name in SCHUTZ:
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


def setze_reich(inhalt: dict) -> int:
    """Text mit Formatierung zurücklegen, wie `lies` ihn gab: {"text": ..., "dazu": {"HTML Format": bytes, ...}}."""
    return setze(CF_UNICODETEXT, (inhalt["text"] + "\0").encode("utf-16-le"), privat=True, dazu=inhalt["dazu"])


def formate_urteil(formate: list[tuple[int, str]]) -> str:
    """Was liegt in der Zwischenablage, nach ihren Formaten (Nummer, Name)? "leer", "text" (nur Text), "reich" (Text mit HTML oder
    RTF) oder "anderes" (Bilder, Dateien, Excel, OLE): Das liesse sich nicht ganz zurücklegen."""
    if not formate:
        return "leer"
    namen = [n for nr, n in formate if nr not in VON_SELBST]
    if not any(nr == CF_UNICODETEXT for nr, _ in formate) or any(
            n not in MIT_FORMAT and n not in SCHUTZ and not n.startswith(EGAL) for n in namen):
        return "anderes"
    return "reich" if any(n in MIT_FORMAT for n in namen) else "text"


def _formate(C, u32) -> list[tuple[int, str]]:
    aus, nr = [], 0
    while (nr := u32.EnumClipboardFormats(nr)) and len(aus) < 200:
        puffer = C.create_unicode_buffer(256)
        aus.append((nr, puffer.value if nr >= 0xC000 and u32.GetClipboardFormatNameW(nr, puffer, 256) else ""))
    return aus


def _bytes(C, k32, u32, nr: int) -> bytes | None:
    griff = u32.GetClipboardData(nr)
    groesse = k32.GlobalSize(griff) if griff else 0
    ort = k32.GlobalLock(griff) if 0 < groesse <= MAX_FORMAT else None
    if not ort:
        return None
    try:
        return C.string_at(ort, groesse)
    finally:
        k32.GlobalUnlock(griff)


def lies() -> tuple[str, object]:
    """("text", Inhalt), ("reich", {"text", "dazu"}) für Text mit HTML oder RTF, ("leer", None) oder ("anderes", None) für Bilder,
    Dateien, Excel und Ähnliches: Dort würde beim Zurücklegen etwas fehlen, also tippt er dann lieber."""
    with _offen() as (C, k32, u32):
        formate = _formate(C, u32)
        urteil = formate_urteil(formate)
        if urteil == "anderes":
            return "anderes", None
        dazu = {}
        for nr, name in formate if urteil == "reich" else []:
            if name in MIT_FORMAT:
                roh = _bytes(C, k32, u32, nr)
                if roh is None:
                    return "anderes", None
                dazu[name] = roh
        if u32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            griff = u32.GetClipboardData(CF_UNICODETEXT)
            if not griff:
                return "anderes", None
            ort = k32.GlobalLock(griff)
            if not ort:
                return "anderes", None
            try:
                text = C.wstring_at(ort, k32.GlobalSize(griff) // 2).split("\0", 1)[0]
                return ("reich", {"text": text, "dazu": dazu}) if dazu else ("text", text)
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
