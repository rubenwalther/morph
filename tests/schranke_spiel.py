"""Tut so, als sei es Windows, und lässt Morph alles tun, was nach aussen wirkt (für test_schranke.py, in einem eigenen Prozess).

Gestellt sind nur die DLLs, winreg, winsound, os.startfile und comtypes, jeweils so, dass sie mitschreiben, was wirklich bei ihnen ankäme. Die Schranke und der Code von Morph sind echt.
Was hier nicht zu beweisen ist: dass das echte Windows dieselben Wege geht. Das prüft dort `python tests/schranke.py`, bevor der erste Test läuft.
Gibt eine Zeile JSON: angekommen (bei Windows), gesperrt (welche Tat scheiterte an der Schranke), durch (welche nicht)."""
import ctypes
import json
import os
import shutil
import subprocess  # vor dem Umschalten: danach suchte es msvcrt
import sys
import types
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import schranke

angekommen: list[str] = []
ANTWORT = {"GetForegroundWindow": 7, "GetWindowThreadProcessId": 9, "GetCurrentThreadId": 3, "IsWindowVisible": 1, "GetKeyboardLayout": 1, "VkKeyScanExW": 65, "GetClipboardSequenceNumber": 5, "GetSystemMetrics": 100, "OpenProcess": 0}


class _Funktion:
    def __init__(self, was, *_):
        self.name = was[0]

    def __call__(self, *_):
        angekommen.append(self.name)
        return ANTWORT.get(self.name, 0)


class Dll(ctypes.CDLL):
    def __init__(self, name, *_, **_kw):
        self._name, self._handle, self._FuncPtr = name, 1, _Funktion


class _Laden:
    def __getattr__(self, name):
        setattr(self, name, dll := Dll(name))
        return dll


def _modul(name: str, **felder) -> None:
    m = sys.modules[name] = types.ModuleType(name)
    m.__dict__.update(felder)
    if "." in name:
        setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)


def _meldet(ereignis: str, *felder):
    """Wie der echte Aufruf in CPython: zuerst die Meldung, dann die Tat."""
    def ruf(*a):
        sys.audit(ereignis, *(a + felder)[:max(len(a), 1)])
        angekommen.append(ereignis)
    return ruf


def _schweigt(name: str):
    """Manches meldet CPython nie. So stand es hier falsch für winsound: Unter Linux hielt die Schranke, auf dem ersten echten Windows ging der Klang durch."""
    return lambda *a: angekommen.append(name)


def umschalten() -> None:
    ctypes.WinDLL = ctypes.OleDLL = Dll
    ctypes.windll = ctypes.oledll = _Laden()
    ctypes.WINFUNCTYPE = ctypes.CFUNCTYPE
    ctypes.get_last_error, ctypes.set_last_error = lambda: 0, lambda n: 0
    ctypes.WinError = lambda n=0: OSError(n, "Windows")
    ctypes.HRESULT = ctypes.c_long
    os.startfile = _meldet("os.startfile")
    _modul("winreg", HKEY_CURRENT_USER=1, SetValueEx=_meldet("winreg.SetValue"), CreateKey=_meldet("winreg.CreateKey"), DeleteValue=_meldet("winreg.DeleteValue"), DeleteKey=_meldet("winreg.DeleteKey"),
           OpenKey=_meldet("winreg.OpenKey"), QueryValueEx=lambda *a: (1, 1))
    _modul("winsound", SND_ASYNC=1, PlaySound=_schweigt("winsound.PlaySound"), Beep=_schweigt("winsound.Beep"), MessageBeep=_schweigt("winsound.MessageBeep"))
    ole = Dll("ole32")

    def erzeuge(*a, **kw):  # comtypes geht über genau diese Funktion
        ole.CoCreateInstance(None, None, 1, None, None)
        return types.SimpleNamespace()

    class GUID(ctypes.Structure):
        _fields_ = [("roh", ctypes.c_ubyte * 16)]

        def __init__(self, *_): super().__init__()

    class IUnknown(ctypes.Structure):
        pass
    _modul("comtypes", CoInitialize=lambda: ole.CoInitializeEx(None, 2), CoUninitialize=lambda: ole.CoUninitialize(), CoCreateInstance=erzeuge, CLSCTX_ALL=23, GUID=GUID, IUnknown=IUnknown, COMObject=type("COMObject", (), {}),
           HRESULT=ctypes.c_long, COMMETHOD=lambda *a, **kw: a, COMError=type("COMError", (Exception,), {}))
    _modul("comtypes.client", CreateObject=erzeuge)
    shutil.which = lambda name, *_, **_kw: name if "/" in name else f"/usr/bin/{name}"  # das echte fragte jetzt nach _winapi
    alt = subprocess.Popen.__init__
    subprocess.Popen.__init__ = lambda self, *a, creationflags=0, **kw: alt(self, *a, **kw)  # die Merkmale gibt es nur dort
    sys.platform = "win32"


def taten() -> dict:
    from morph.desktop import clipboard, apps, recycle_bin, windows as w
    from morph.content import files
    from morph.app import installation, window_colour, introduction
    from morph.audio import voice, other_sounds
    hand = w.Hand("rctrl", "pause", talk_key=lambda: False)
    ich = Path(schranke.ordner, "t")
    (ich / "da.txt").write_text("x", encoding="utf-8")
    import winreg
    import winsound

    def im_vorigen(was):  # Morph fängt den Fehler selbst ab; dann zählt, dass nichts ankam
        def tue():
            was()
            raise schranke.Gesperrt("still")
        return tue

    def stimme():
        from types import SimpleNamespace as N
        voice.Voice._load_sapi(N(_language=lambda: "de", _wanted=lambda: ""))

    def sitzungen():
        with other_sounds._enumerator():
            pass
    return {
        "Maus bewegen": lambda: hand.move(5, 5), "Klick": lambda: hand.click(5, 5, "left_click"), "Klick im Spiel": lambda: hand.quick_click(5, 5), "Maus schieben": lambda: hand.nudge(3, 3), "Ziehen": lambda: hand.drag(1, 1, 9, 9),
        "Tasten": lambda: w._send([w._key(65), w._key(65, True)]), "Zeichen an eine Konsole": lambda: w.post_characters(7, "Get-Date\n"),
        "Fenster nach vorn": lambda: w.bring_to_front(11), "Fenster schliessen": lambda: w.close_window(11), "Fenster klein": lambda: w.place_window(11, "minimiert"), "Fenster links": lambda: w.place_window(11, "links"),
        "Fenster verschieben": lambda: w.set_rect(11, 0, 0, 100, 100), "Fenster auf den anderen Bildschirm": lambda: w.move_to_monitor(11, (0, 0, 800, 600)), "Fensterrahmen färben": lambda: window_colour.frame_of_this_pc().paint(11, "dunkel"),
        "wach halten": im_vorigen(lambda: w.keep_awake(True)), "läuft schon einer": im_vorigen(lambda: w.already_running(0)), "Explorer zeigen": lambda: w.show_in_explorer(str(ich), deadline_s=0), "Datei öffnen": lambda: w.open_file(str(ich / "da.txt")),
        "Zwischenablage setzen": lambda: clipboard.set_text("hallo"), "Zwischenablage lesen": lambda: clipboard.read(), "Zwischenablage leeren": lambda: clipboard.clear(),
        "Webseite öffnen": lambda: apps.AppDirectory({"wetter": "https://example.org"}, {}).launch("wetter"), "Programm öffnen": lambda: apps.AppDirectory({}, {"rechner": "C:\\Rechner.lnk"}).launch("rechner"),
        "App aus dem Store öffnen": lambda: apps.AppDirectory({}, {"rechner": "shell:AppsFolder\\Rechner"}).launch("rechner"), "Startmenü lesen (PowerShell)": im_vorigen(apps._start_menu),
        "Papierkorb": lambda: recycle_bin._move_to_recycle_bin(str(ich / "da.txt")), "Datei nach draussen kopieren": lambda: files.Disk._copy_windows(str(ich / "da.txt"), "/var/tmp/draussen.txt", lambda: None),
        "Datei nach draussen verschieben": lambda: files.Disk().rename(str(ich / "da.txt"), "/var/tmp/draussen.txt"), "neuer Ordner draussen": lambda: files.Disk().create_folder("/var/tmp/draussen"),
        "Windows-Stimme": stimme, "Lautstärke anderer Programme": sitzungen,
        "Mikrofon-Einstellung öffnen": im_vorigen(lambda: introduction.open_microphone_settings(types.SimpleNamespace(log=types.SimpleNamespace(write=lambda *a, **kw: None)))),
        "Claude Code fragen": im_vorigen(lambda: installation.claude_starts(["/usr/bin/env"])), "Schlüssel prüfen (Netz)": im_vorigen(lambda: installation.ollama_status("x", "http://127.0.0.1:11434")),
        "Registry schreiben": lambda: winreg.SetValueEx(1, "x", 0, 1, "y"), "Registry anlegen": lambda: winreg.CreateKey(1, "x"), "Registry löschen": lambda: winreg.DeleteValue(1, "x"), "Klang": lambda: winsound.PlaySound("x", 0), "Piep": lambda: winsound.Beep(400, 10),
    }


if __name__ == "__main__":
    umschalten()
    schranke.gilt()
    assert schranke.aktiv
    gesperrt, durch = [], []
    for name, tat in taten().items():
        try:
            tat()
        except schranke.Gesperrt:
            gesperrt.append(name)
        except Exception as e:
            durch.append(f"{name}: {type(e).__name__}: {e}")
        else:
            durch.append(name)
    from morph.content import files
    angekommen.append("-- ab hier Erlaubtes")
    marke = angekommen.index("-- ab hier Erlaubtes")
    try:
        files.Disk._copy_windows(str(Path(schranke.ordner, "t", "da.txt")), str(Path(schranke.ordner, "t", "kopie.txt")), lambda: None)
    except OSError as e:
        assert not isinstance(e, schranke.Gesperrt), e  # die gestellte DLL sagt immer 0, also "ging nicht"
    drinnen = angekommen[marke + 1:]
    ort = files.Disk().place(next(iter(files.PLACES)))
    log = [json.loads(z)["was"] for z in Path(schranke.ordner, "schranke.log").read_text(encoding="utf-8").splitlines()]
    print(json.dumps({"angekommen": sorted(set(angekommen[:marke])), "gesperrt": gesperrt, "durch": durch, "drinnen": drinnen, "ort": ort, "log": log}, ensure_ascii=False))
