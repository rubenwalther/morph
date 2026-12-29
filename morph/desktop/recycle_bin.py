"""A file into the recycle bin of Windows, and never past it (for files.Disk.recycle).

Windows deletes for good without a word if a file does not fit into the recycle bin or the bin is
switched off. That is why Windows has to ask back here before every file
(IFileOperationProgressSink.PreDeleteItem) and say whether the file goes into the recycle bin; if
not, the call is aborted and the file stays. Afterwards Windows names the place in the recycle bin,
from there "Mach das rückgängig" fetches it back. A thread of its own, because the shell needs its
own COM apartment. No window, no question from Windows: the card has asked before.
"""

from __future__ import annotations

import errno
import threading
from typing import Any

E_ABORT, S_OK = -2147467260, 0
# TSF_DELETE_RECYCLE_IF_POSSIBLE: if it is missing, Windows would delete for good
INTO_THE_BIN = 0x80
# FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOCONFIRMMKDIR, FOF_NOERRORUI,
# FOFX_RECYCLEONDELETE, FOFX_EARLYFAILURE
FLAGS = 0x4 | 0x10 | 0x40 | 0x200 | 0x400 | 0x80000 | 0x100000
DEADLINE_S = 60.0  # only something that does not answer hangs longer (a virus scanner)
_ready: tuple | None = None


def _interfaces() -> tuple:
    """The three interfaces of the shell, in the order of shobjidl_core.h.

    Every line counts: COM calls by number, not by name.
    """
    global _ready
    if _ready is not None:
        return _ready
    import ctypes
    from ctypes.wintypes import BOOL, DWORD, HWND, LPCWSTR, UINT

    from comtypes import COMMETHOD, GUID, HRESULT, COMObject, IUnknown

    P, W = ctypes.POINTER, LPCWSTR

    def method(name: str, *fields: Any) -> Any:
        return COMMETHOD(
            [], HRESULT, name, *((["in"], kind, f"p{i}") for i, kind in enumerate(fields))
        )

    class IShellItem(IUnknown):
        _iid_ = GUID("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")
        _methods_ = [
            method(
                "BindToHandler", ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
            ),
            method("GetParent", ctypes.c_void_p),
            method("GetDisplayName", ctypes.c_int, P(ctypes.c_void_p)),
        ]

    Item = P(IShellItem)

    class Sink(IUnknown):
        _iid_ = GUID("{04B0F1A7-9490-44BC-96E1-4296A31252E2}")
        _methods_ = [
            method("StartOperations"),
            method("FinishOperations", ctypes.c_long),
            method("PreRenameItem", DWORD, Item, W),
            method("PostRenameItem", DWORD, Item, W, ctypes.c_long, Item),
            method("PreMoveItem", DWORD, Item, Item, W),
            method("PostMoveItem", DWORD, Item, Item, W, ctypes.c_long, Item),
            method("PreCopyItem", DWORD, Item, Item, W),
            method("PostCopyItem", DWORD, Item, Item, W, ctypes.c_long, Item),
            method("PreDeleteItem", DWORD, Item),
            method("PostDeleteItem", DWORD, Item, ctypes.c_long, Item),
            method("PreNewItem", DWORD, Item, W),
            method("PostNewItem", DWORD, Item, W, W, DWORD, ctypes.c_long, Item),
            method("UpdateProgress", UINT, UINT),
            method("ResetTimer"),
            method("PauseTimer"),
            method("ResumeTimer"),
        ]

    class IFileOperation(IUnknown):
        _iid_ = GUID("{947AAB5F-0A5C-4C13-B4D6-4BF7836FC9F8}")
        _methods_ = [
            method("Advise", P(Sink), P(DWORD)),
            method("Unadvise", DWORD),
            method("SetOperationFlags", DWORD),
            method("SetProgressMessage", W),
            method("SetProgressDialog", ctypes.c_void_p),
            method("SetProperties", ctypes.c_void_p),
            method("SetOwnerWindow", HWND),
            method("ApplyPropertiesToItem", Item),
            method("ApplyPropertiesToItems", ctypes.c_void_p),
            method("RenameItem", Item, W, P(Sink)),
            method("RenameItems", ctypes.c_void_p, W),
            method("MoveItem", Item, Item, W, P(Sink)),
            method("MoveItems", ctypes.c_void_p, Item),
            method("CopyItem", Item, Item, W, P(Sink)),
            method("CopyItems", ctypes.c_void_p, Item),
            method("DeleteItem", Item, P(Sink)),
            method("DeleteItems", ctypes.c_void_p),
            method("NewItem", Item, DWORD, W, W, P(Sink)),
            method("PerformOperations"),
            method("GetAnyOperationsAborted", P(BOOL)),
        ]

    def path_of(item: Any) -> str:
        text = ctypes.c_void_p()
        item.GetDisplayName(0x80058000 - (1 << 32), ctypes.byref(text))  # SIGDN_FILESYSPATH
        try:
            return ctypes.wstring_at(text.value) if text.value else ""
        finally:
            free = ctypes.WinDLL("ole32").CoTaskMemFree
            free.argtypes, free.restype = [ctypes.c_void_p], None
            free(text)

    class Watcher(COMObject):
        _com_interfaces_ = [Sink]

        def __init__(self) -> None:
            super().__init__()
            self.asked, self.fits, self.place = False, False, ""
            self.result: int | None = None

        def StartOperations(self, this: Any) -> int:
            return S_OK

        def FinishOperations(self, this: Any, *_: Any) -> int:
            return S_OK

        def PreRenameItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PostRenameItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PreMoveItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PostMoveItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PreCopyItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PostCopyItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PreNewItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def PostNewItem(self, this: Any, *_: Any) -> int:
            return S_OK

        def UpdateProgress(self, this: Any, *_: Any) -> int:
            return S_OK

        def ResetTimer(self, this: Any) -> int:
            return S_OK

        def PauseTimer(self, this: Any) -> int:
            return S_OK

        def ResumeTimer(self, this: Any) -> int:
            return S_OK

        def PreDeleteItem(self, this: Any, flags: int, item: Any) -> int:
            self.asked, self.fits = True, bool(flags & INTO_THE_BIN)
            return S_OK if self.fits else E_ABORT

        def PostDeleteItem(self, this: Any, flags: int, item: Any, result: int, new: Any) -> int:
            self.result = result
            try:
                self.place = path_of(new) if new else ""
            # then it is found by the note that Windows writes next to it in the recycle bin
            # (files.Disk.in_recycle_bin)
            except Exception:
                self.place = ""
            return S_OK

    _ready = IShellItem, Sink, IFileOperation, Watcher
    return _ready


def _move_to_recycle_bin(path: str) -> str:
    import ctypes

    import comtypes
    from comtypes import GUID

    IShellItem, Sink, IFileOperation, Watcher = _interfaces()
    find = ctypes.WinDLL("shell32").SHCreateItemFromParsingName
    find.argtypes, find.restype = (
        [ctypes.c_wchar_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p],
        ctypes.c_long,
    )
    item = ctypes.POINTER(IShellItem)()
    if (code := find(path, None, ctypes.byref(IShellItem._iid_), ctypes.byref(item))) < 0:
        raise ctypes.WinError(code & 0xFFFF)
    operation = comtypes.CoCreateInstance(
        GUID("{3AD05575-8857-4850-9277-11B85BDB8E09}"),
        interface=IFileOperation,
        clsctx=comtypes.CLSCTX_ALL,
    )
    watcher, error = Watcher(), None
    operation.SetOperationFlags(FLAGS)
    # the watcher is attached to exactly this file: if it could not be attached, nothing would
    # happen
    operation.DeleteItem(item, watcher.QueryInterface(Sink))
    try:
        operation.PerformOperations()
    except comtypes.COMError as com_error:  # also our own E_ABORT
        error = com_error.hresult
    if watcher.asked and not watcher.fits:
        raise OSError(errno.ENOTSUP, "nicht in den Papierkorb")
    code = error if error is not None else watcher.result
    if code is None or code < 0:
        raise (
            ctypes.WinError(code & 0xFFFF)
            if code is not None and (code >> 16) & 0x1FFF == 7
            else PermissionError(errno.EACCES, "Windows lehnte es ab")
        )
    return watcher.place


def move_to_recycle_bin(path: str) -> str:
    """Where it is now in the recycle bin ("" if Windows does not say).

    OSError: it did not work; ENOTSUP means it does not fit in and is still there.
    """
    out: list = []

    def run() -> None:
        try:
            import comtypes

            comtypes.CoInitializeEx(comtypes.COINIT_APARTMENTTHREADED)
            try:
                out.append(_move_to_recycle_bin(path))
            finally:
                comtypes.CoUninitialize()
        except OSError as error:
            out.append(error)
        # COMError is not an OSError, and its text may contain the name of the file
        except Exception as error:
            out.append(OSError(errno.EIO, type(error).__name__))

    thread = threading.Thread(target=run, daemon=True, name="papierkorb")
    thread.start()
    thread.join(DEADLINE_S)
    if not out:
        raise OSError(errno.EBUSY, "Windows antwortet nicht")
    if isinstance(out[0], Exception):
        raise out[0]
    return out[0]
