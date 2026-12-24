"""Eine Datei in den Papierkorb von Windows, und nie daran vorbei (für dateien.Platte.wirf).

Windows löscht ohne ein Wort endgültig, wenn eine Datei nicht in den Papierkorb passt oder er abgeschaltet ist. Darum fragt es hier vor jeder Datei zurück (IFileOperationProgressSink.PreDeleteItem) und sagt dabei,
ob sie in den Papierkorb kommt; sonst bricht der Aufruf ab, und sie bleibt liegen. Danach nennt es den Platz im Papierkorb, von dort holt "Mach das rückgängig" sie zurück.
Ein eigener Faden, weil die Shell ihr eigenes COM-Apartment braucht. Kein Fenster, keine Rückfrage von Windows: Gefragt hat vorher die Karte.
"""
from __future__ import annotations

import errno
import threading

E_ABORT, S_OK = -2147467260, 0
IN_DEN_KORB = 0x80  # TSF_DELETE_RECYCLE_IF_POSSIBLE: Fehlt es, löschte Windows endgültig
# FOF_SILENT, FOF_NOCONFIRMATION, FOF_ALLOWUNDO, FOF_NOCONFIRMMKDIR, FOF_NOERRORUI, FOFX_RECYCLEONDELETE, FOFX_EARLYFAILURE
MERKMALE = 0x4 | 0x10 | 0x40 | 0x200 | 0x400 | 0x80000 | 0x100000
FRIST_S = 60.0  # länger hängt nur etwas, das nicht antwortet (ein Virenscanner)
_fertig: tuple | None = None


def _schnittstellen() -> tuple:
    """Die drei Schnittstellen der Shell, in der Reihenfolge von shobjidl_core.h. Es zählt jede Zeile: COM ruft nach der Nummer, nicht nach dem Namen."""
    global _fertig
    if _fertig is not None:
        return _fertig
    import ctypes as C
    from ctypes.wintypes import BOOL, DWORD, HWND, LPCWSTR, UINT

    from comtypes import COMMETHOD, GUID, HRESULT, COMObject, IUnknown
    P, W = C.POINTER, LPCWSTR

    def m(name, *felder):
        return COMMETHOD([], HRESULT, name, *((["in"], f, f"p{i}") for i, f in enumerate(felder)))

    class IShellItem(IUnknown):
        _iid_ = GUID("{43826D1E-E718-42EE-BC55-A1E261C37BFE}")
        _methods_ = [m("BindToHandler", C.c_void_p, C.c_void_p, C.c_void_p, C.c_void_p), m("GetParent", C.c_void_p), m("GetDisplayName", C.c_int, P(C.c_void_p))]
    Ding = P(IShellItem)

    class Senke(IUnknown):
        _iid_ = GUID("{04B0F1A7-9490-44BC-96E1-4296A31252E2}")
        _methods_ = [m("StartOperations"), m("FinishOperations", C.c_long), m("PreRenameItem", DWORD, Ding, W), m("PostRenameItem", DWORD, Ding, W, C.c_long, Ding), m("PreMoveItem", DWORD, Ding, Ding, W),
                     m("PostMoveItem", DWORD, Ding, Ding, W, C.c_long, Ding), m("PreCopyItem", DWORD, Ding, Ding, W), m("PostCopyItem", DWORD, Ding, Ding, W, C.c_long, Ding), m("PreDeleteItem", DWORD, Ding),
                     m("PostDeleteItem", DWORD, Ding, C.c_long, Ding), m("PreNewItem", DWORD, Ding, W), m("PostNewItem", DWORD, Ding, W, W, DWORD, C.c_long, Ding), m("UpdateProgress", UINT, UINT),
                     m("ResetTimer"), m("PauseTimer"), m("ResumeTimer")]

    class IFileOperation(IUnknown):
        _iid_ = GUID("{947AAB5F-0A5C-4C13-B4D6-4BF7836FC9F8}")
        _methods_ = [m("Advise", P(Senke), P(DWORD)), m("Unadvise", DWORD), m("SetOperationFlags", DWORD), m("SetProgressMessage", W), m("SetProgressDialog", C.c_void_p), m("SetProperties", C.c_void_p),
                     m("SetOwnerWindow", HWND), m("ApplyPropertiesToItem", Ding), m("ApplyPropertiesToItems", C.c_void_p), m("RenameItem", Ding, W, P(Senke)), m("RenameItems", C.c_void_p, W),
                     m("MoveItem", Ding, Ding, W, P(Senke)), m("MoveItems", C.c_void_p, Ding), m("CopyItem", Ding, Ding, W, P(Senke)), m("CopyItems", C.c_void_p, Ding), m("DeleteItem", Ding, P(Senke)),
                     m("DeleteItems", C.c_void_p), m("NewItem", Ding, DWORD, W, W, P(Senke)), m("PerformOperations"), m("GetAnyOperationsAborted", P(BOOL))]

    def pfad_von(ding) -> str:
        text = C.c_void_p()
        ding.GetDisplayName(0x80058000 - (1 << 32), C.byref(text))  # SIGDN_FILESYSPATH
        try:
            return C.wstring_at(text.value) if text.value else ""
        finally:
            frei = C.WinDLL("ole32").CoTaskMemFree
            frei.argtypes, frei.restype = [C.c_void_p], None
            frei(text)

    class Waechter(COMObject):
        _com_interfaces_ = [Senke]

        def __init__(self):
            super().__init__()
            self.gefragt, self.passt, self.ergebnis, self.ort = False, False, None, ""

        def StartOperations(self, this): return S_OK
        def FinishOperations(self, this, *_): return S_OK
        def PreRenameItem(self, this, *_): return S_OK
        def PostRenameItem(self, this, *_): return S_OK
        def PreMoveItem(self, this, *_): return S_OK
        def PostMoveItem(self, this, *_): return S_OK
        def PreCopyItem(self, this, *_): return S_OK
        def PostCopyItem(self, this, *_): return S_OK
        def PreNewItem(self, this, *_): return S_OK
        def PostNewItem(self, this, *_): return S_OK
        def UpdateProgress(self, this, *_): return S_OK
        def ResetTimer(self, this): return S_OK
        def PauseTimer(self, this): return S_OK
        def ResumeTimer(self, this): return S_OK

        def PreDeleteItem(self, this, merkmale, ding):
            self.gefragt, self.passt = True, bool(merkmale & IN_DEN_KORB)
            return S_OK if self.passt else E_ABORT

        def PostDeleteItem(self, this, merkmale, ding, ergebnis, neu):
            self.ergebnis = ergebnis
            try:
                self.ort = pfad_von(neu) if neu else ""
            except Exception:  # dann findet sie der Zettel im Papierkorb (dateien.Platte.im_korb)
                self.ort = ""
            return S_OK
    _fertig = IShellItem, Senke, IFileOperation, Waechter
    return _fertig


def _wirf(pfad: str) -> str:
    import ctypes as C

    import comtypes
    from comtypes import GUID
    IShellItem, Senke, IFileOperation, Waechter = _schnittstellen()
    finde = C.WinDLL("shell32").SHCreateItemFromParsingName
    finde.argtypes, finde.restype = [C.c_wchar_p, C.c_void_p, C.c_void_p, C.c_void_p], C.c_long
    ding = C.POINTER(IShellItem)()
    if (hr := finde(pfad, None, C.byref(IShellItem._iid_), C.byref(ding))) < 0:
        raise C.WinError(hr & 0xFFFF)
    tat = comtypes.CoCreateInstance(GUID("{3AD05575-8857-4850-9277-11B85BDB8E09}"), interface=IFileOperation, clsctx=comtypes.CLSCTX_ALL)
    waechter, fehler = Waechter(), None
    tat.SetOperationFlags(MERKMALE)
    tat.DeleteItem(ding, waechter.QueryInterface(Senke))  # der Wächter hängt an genau dieser Datei: Liesse er sich nicht anhängen, geschähe nichts
    try:
        tat.PerformOperations()
    except comtypes.COMError as e:  # auch das eigene E_ABORT
        fehler = e.hresult
    if waechter.gefragt and not waechter.passt:
        raise OSError(errno.ENOTSUP, "nicht in den Papierkorb")
    hr = fehler if fehler is not None else waechter.ergebnis
    if hr is None or hr < 0:
        raise C.WinError(hr & 0xFFFF) if hr is not None and (hr >> 16) & 0x1FFF == 7 else PermissionError(errno.EACCES, "Windows lehnte es ab")
    return waechter.ort


def wirf(pfad: str) -> str:
    """Wo sie jetzt im Papierkorb liegt ("" wenn Windows es nicht nennt). OSError: Es ging nicht; ENOTSUP heisst, sie passt nicht hinein und liegt noch da."""
    aus: list = []

    def tue() -> None:
        try:
            import comtypes
            comtypes.CoInitializeEx(comtypes.COINIT_APARTMENTTHREADED)
            try:
                aus.append(_wirf(pfad))
            finally:
                comtypes.CoUninitialize()
        except OSError as e:
            aus.append(e)
        except Exception as e:  # noqa: BLE001  COMError ist kein OSError, und in seinem Text kann der Name der Datei stehen
            aus.append(OSError(errno.EIO, type(e).__name__))
    faden = threading.Thread(target=tue, daemon=True, name="papierkorb")
    faden.start()
    faden.join(FRIST_S)
    if not aus:
        raise OSError(errno.EBUSY, "Windows antwortet nicht")
    if isinstance(aus[0], Exception):
        raise aus[0]
    return aus[0]
