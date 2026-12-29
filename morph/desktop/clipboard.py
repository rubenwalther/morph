"""The Windows clipboard for text (CF_UNICODETEXT) and images (CF_DIB). Only ctypes.

For inserting text quickly (tool type, from about 20 characters on): read what the user had there,
put Morph's own text in, put the old content back after inserting. Morph's text is marked as "not
into the history, not into the cloud" (formats CanIncludeInClipboardHistory and
CanUploadToCloudClipboard with 0, and the third one in PROTECTION, according to Microsoft's
documentation of the clipboard history). Outside Windows every function raises OSError: then the
text is typed.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

CF_UNICODETEXT, CF_DIB = 13, 8
# Which formats may lie beside the text so that it can be put back: CF_TEXT, CF_OEMTEXT, CF_LOCALE
# arise by themselves; HTML and RTF (a copy from browser, mail, Word without objects) are put back
# as well. Everything else (Excel, files, OLE) is left alone.
BY_ITSELF = frozenset({1, 7, 16, CF_UNICODETEXT})
WITH_FORMAT = ("HTML Format", "Rich Text Format")
PROTECTION = (
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
    # in two parts: the check of the public version takes so many letters in a row for a key
    "ExcludeClipboardContent" + "FromMonitorProcessing",
)
# extras without which the content is the same: from the browsers, and the two wrappers that many
# programs also put around plain text
IRRELEVANT = ("Chromium ", "chromium/", "text/", "WebKit ", "DataObject", "Ole Private Data")
MAX_FORMAT = 4_000_000  # do not copy larger pieces
_api = None


def _load_windows() -> tuple[Any, Any, Any]:
    global _api
    if sys.platform != "win32":
        raise OSError("Die Zwischenablage gibt es hier nur unter Windows.")
    if _api is None:
        import ctypes
        from ctypes import wintypes as wintypes

        k32, u32 = (
            ctypes.WinDLL("kernel32", use_last_error=True),
            ctypes.WinDLL("user32", use_last_error=True),
        )
        # without restype, ctypes cuts 64-bit handles down to 32 bits
        for lib, name, res, args in [
            (k32, "GlobalAlloc", wintypes.HGLOBAL, [wintypes.UINT, ctypes.c_size_t]),
            (k32, "GlobalLock", wintypes.LPVOID, [wintypes.HGLOBAL]),
            (k32, "GlobalUnlock", wintypes.BOOL, [wintypes.HGLOBAL]),
            (k32, "GlobalFree", wintypes.HGLOBAL, [wintypes.HGLOBAL]),
            (k32, "GlobalSize", ctypes.c_size_t, [wintypes.HGLOBAL]),
            (
                u32,
                "CreateWindowExW",
                wintypes.HWND,
                [
                    wintypes.DWORD,
                    wintypes.LPCWSTR,
                    wintypes.LPCWSTR,
                    wintypes.DWORD,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    ctypes.c_int,
                    wintypes.HWND,
                    wintypes.HMENU,
                    wintypes.HINSTANCE,
                    wintypes.LPVOID,
                ],
            ),
            (u32, "DestroyWindow", wintypes.BOOL, [wintypes.HWND]),
            (u32, "OpenClipboard", wintypes.BOOL, [wintypes.HWND]),
            (u32, "EmptyClipboard", wintypes.BOOL, []),
            (u32, "CloseClipboard", wintypes.BOOL, []),
            (u32, "SetClipboardData", wintypes.HANDLE, [wintypes.UINT, wintypes.HANDLE]),
            (u32, "GetClipboardData", wintypes.HANDLE, [wintypes.UINT]),
            (u32, "IsClipboardFormatAvailable", wintypes.BOOL, [wintypes.UINT]),
            (u32, "CountClipboardFormats", ctypes.c_int, []),
            (u32, "RegisterClipboardFormatW", wintypes.UINT, [wintypes.LPCWSTR]),
            (u32, "GetClipboardSequenceNumber", wintypes.DWORD, []),
            (u32, "EnumClipboardFormats", wintypes.UINT, [wintypes.UINT]),
            (
                u32,
                "GetClipboardFormatNameW",
                ctypes.c_int,
                [wintypes.UINT, wintypes.LPWSTR, ctypes.c_int],
            ),
        ]:
            function = getattr(lib, name)
            function.restype, function.argtypes = res, args
        _api = (ctypes, k32, u32)
    return _api


@contextmanager
def _opened() -> Iterator[tuple[Any, Any, Any]]:
    """Open the clipboard with an invisible window as its owner (with NULL, SetClipboardData may
    fail).
    """
    ctypes, k32, u32 = _load_windows()
    owner = u32.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, None, None, None, None)
    try:
        for _ in range(40):  # another program may have the clipboard open for a moment
            if u32.OpenClipboard(owner):
                break
            time.sleep(0.025)
        else:
            raise OSError("Die Zwischenablage ist gerade besetzt.")
        try:
            yield ctypes, k32, u32
        finally:
            u32.CloseClipboard()
    finally:
        if owner:
            u32.DestroyWindow(owner)


def _global(ctypes: Any, k32: Any, raw: bytes) -> Any:
    memory = k32.GlobalAlloc(0x0002, max(len(raw), 1))  # GMEM_MOVEABLE
    if not memory:
        raise OSError("Kein Speicher für die Zwischenablage.")
    address = k32.GlobalLock(memory)
    if not address:
        k32.GlobalFree(memory)
        raise OSError("Speicher für die Zwischenablage liess sich nicht sperren.")
    ctypes.memmove(address, raw, len(raw))
    k32.GlobalUnlock(memory)
    return memory


def set_content(
    format_number: int, raw: bytes, private: bool = False, extras: dict[str, bytes] | None = None
) -> int:
    """Replace the content of the clipboard. Returns the new sequence number.

    private: not into history and cloud. extras: more formats by their names (HTML, RTF).
    """
    with _opened() as (ctypes, k32, u32):
        if not u32.EmptyClipboard():
            raise OSError("Die Zwischenablage liess sich nicht leeren.")
        memory = _global(ctypes, k32, raw)
        # afterwards the memory belongs to Windows
        if not u32.SetClipboardData(format_number, memory):
            k32.GlobalFree(memory)
            raise OSError(f"SetClipboardData scheiterte (Fehler {ctypes.get_last_error()}).")
        for name, content in (extras or {}).items():
            number = u32.RegisterClipboardFormatW(name)
            if number:
                extra = _global(ctypes, k32, content)
                if not u32.SetClipboardData(number, extra):
                    k32.GlobalFree(extra)
        if private:
            for name in PROTECTION:
                number = u32.RegisterClipboardFormatW(name)
                if number:
                    try:
                        extra = _global(ctypes, k32, (0).to_bytes(4, "little"))  # DWORD 0: no
                        if not u32.SetClipboardData(number, extra):
                            k32.GlobalFree(extra)
                    except OSError:
                        pass  # it works without the mark as well
    return sequence_number()


def set_text(text: str) -> int:
    return set_content(CF_UNICODETEXT, (text + "\0").encode("utf-16-le"), private=True)


def set_rich_text(content: dict) -> int:
    """Put text with formatting back, as `read` gave it: {"text": ..., "dazu": {"HTML Format":
    bytes, ...}}.
    """
    return set_content(
        CF_UNICODETEXT,
        (content["text"] + "\0").encode("utf-16-le"),
        private=True,
        extras=content["dazu"],
    )


def judge_formats(formats: list[tuple[int, str]]) -> str:
    """What is on the clipboard, by its formats (number, name)?

    "leer", "text" (only text), "reich" (text with HTML or RTF) or "anderes" (images, files, Excel,
    OLE): that could not be put back completely.
    """
    if not formats:
        return "leer"
    names = [name for number, name in formats if number not in BY_ITSELF]
    if not any(number == CF_UNICODETEXT for number, _ in formats) or any(
        name not in WITH_FORMAT and name not in PROTECTION and not name.startswith(IRRELEVANT)
        for name in names
    ):
        return "anderes"
    return "reich" if any(name in WITH_FORMAT for name in names) else "text"


def _formats(ctypes: Any, u32: Any) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    number = 0
    while (number := u32.EnumClipboardFormats(number)) and len(out) < 200:
        buffer = ctypes.create_unicode_buffer(256)
        out.append(
            (
                number,
                buffer.value
                if number >= 0xC000 and u32.GetClipboardFormatNameW(number, buffer, 256)
                else "",
            )
        )
    return out


def _bytes(ctypes: Any, k32: Any, u32: Any, number: int) -> bytes | None:
    handle = u32.GetClipboardData(number)
    size = k32.GlobalSize(handle) if handle else 0
    address = k32.GlobalLock(handle) if 0 < size <= MAX_FORMAT else None
    if not address:
        return None
    try:
        return ctypes.string_at(address, size)
    finally:
        k32.GlobalUnlock(handle)


def read() -> tuple[str, object]:
    """("text", content), ("reich", {"text", "dazu"}) for text with HTML or RTF, ("leer", None) or
    ("anderes", None).

    "anderes" are images, files, Excel and the like: something would be missing when putting it
    back, so Morph rather types then.
    """
    with _opened() as (ctypes, k32, u32):
        formats = _formats(ctypes, u32)
        verdict = judge_formats(formats)
        if verdict == "anderes":
            return "anderes", None
        extras = {}
        for number, name in formats if verdict == "reich" else []:
            if name in WITH_FORMAT:
                raw = _bytes(ctypes, k32, u32, number)
                if raw is None:
                    return "anderes", None
                extras[name] = raw
        if u32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            handle = u32.GetClipboardData(CF_UNICODETEXT)
            if not handle:
                return "anderes", None
            address = k32.GlobalLock(handle)
            if not address:
                return "anderes", None
            try:
                text = ctypes.wstring_at(address, k32.GlobalSize(handle) // 2).split("\0", 1)[0]
                return ("reich", {"text": text, "dazu": extras}) if extras else ("text", text)
            finally:
                k32.GlobalUnlock(handle)
        if u32.CountClipboardFormats() == 0:
            return "leer", None
        return "anderes", None


def clear() -> int:
    with _opened() as (ctypes, k32, u32):
        u32.EmptyClipboard()
    return sequence_number()


def sequence_number() -> int:
    """The sequence number of the clipboard: changes with every new content (also if the user copies
    themselves).
    """
    _ctypes, _k32, u32 = _load_windows()
    return int(u32.GetClipboardSequenceNumber())
