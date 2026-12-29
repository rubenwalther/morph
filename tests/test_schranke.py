"""Die Schranke (schranke.py): Unter Windows wirkt kein Test nach aussen. Bewiesen wird sie hier unter Linux, so weit das geht: einmal mit echten Dateien, Programmen und Verbindungen, einmal mit einem
gestellten Windows, das mitschreibt, was bei ihm ankäme (schranke_spiel.py). Das echte Windows prüft sie selbst: python tests/schranke.py."""
import ast
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest
import schranke

HIER = Path(__file__).resolve().parent
KIND = {k: v for k, v in os.environ.items() if not k.startswith("DIRIGENT_SCHRANKE") and k != "PYTHONPATH"} | {"DIRIGENT_SCHRANKE": "probe"}


def lauf(*befehl, **mehr):
    """Into files, not pipes: on Windows a grandchild that stays holds a pipe open, and then not even the time limit ends the waiting."""
    with tempfile.TemporaryFile("w+", encoding="utf-8") as out, tempfile.TemporaryFile("w+", encoding="utf-8") as err:
        try:
            code = subprocess.run([sys.executable, *map(str, befehl)], env=KIND | mehr, stdin=subprocess.DEVNULL, stdout=out, stderr=err, timeout=240).returncode
        except subprocess.TimeoutExpired:
            code = None
        out.seek(0), err.seek(0)
        said, errors = out.read(), err.read()
    assert code is not None, f"no end after 240 s\n{said[-1500:]}\n{errors[-3000:]}"
    return subprocess.CompletedProcess(befehl, code, said, errors)


def test_sie_haelt_und_sperrt_nicht_zu_viel():
    """Dieselbe Probe, die auf einem Windows-PC vor dem ersten Test läuft."""
    r = lauf(HIER / "schranke.py")
    urteil = json.loads(r.stdout.splitlines()[-1])
    assert urteil == {"offen": [], "zuviel": []} and r.returncode == 0, r.stderr


@pytest.mark.skipif(schranke.aktiv, reason="nur von einem Prozess aus, in dem sie selbst nicht gilt")
def test_unter_linux_geschieht_ohne_sie_nichts():
    code = "import subprocess, ctypes, sys, os; v = (subprocess.Popen._execute_child, ctypes.CDLL.__getitem__, dict(os.environ), list(sys.meta_path)); import conftest, schranke; print(schranke.aktiv, v == (subprocess.Popen._execute_child, ctypes.CDLL.__getitem__, dict(os.environ), list(sys.meta_path)))"
    r = subprocess.run([sys.executable, "-c", code], env={k: v for k, v in KIND.items() if k != "DIRIGENT_SCHRANKE"}, cwd=HIER, capture_output=True, text=True, timeout=120)
    assert r.stdout.split() == ["False", "True"], r.stderr


@pytest.fixture(scope="module")
def spiel():
    if schranke.aktiv:
        pytest.skip("das gestellte Windows braucht es nur, wo die Schranke selbst nicht gilt")
    r = lauf(HIER / "schranke_spiel.py")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout.splitlines()[-1])


def test_morph_tut_alles_und_bei_windows_kommt_nur_lesen_an(spiel):
    assert spiel["durch"] == [] and len(spiel["gesperrt"]) >= 38
    # Jedes Wort hier ist eine Funktion, die nur nachsieht. Steht einmal etwas anderes da, hat die Schranke ein Loch
    assert set(spiel["angekommen"]) <= {"CoInitializeEx", "CoUninitialize", "DwmGetWindowAttribute", "GetCurrentThreadId", "GetCursorPos", "GetForegroundWindow", "GetKeyState", "GetLastInputInfo", "GetSystemMetrics", "GetWindowRect",
                                        "GetWindowThreadProcessId", "IsIconic", "IsZoomed", "MapVirtualKeyW"}


@pytest.mark.parametrize("was", ["SendInput", "SetCursorPos", "PostMessageW", "ShowWindow", "SetWindowPos", "AttachThreadInput", "DwmSetWindowAttribute", "CreateWindowExW", "SetThreadExecutionState", "CreateMutexW", "CoCreateInstance",
                                 "SHCreateItemFromParsingName", "CopyFile nach /", "das Verschieben nach /", "ein neuer Ordner /", "webbrowser.open", "os.startfile", "das Programm explorer.exe", "das Programm powershell",
                                 "das Programm /usr/bin/env --version", "127.0.0.1:11434", "winreg.SetValue", "winreg.CreateKey", "winreg.DeleteValue", "winsound.PlaySound", "winsound.Beep"])
def test_jede_tat_wurde_wirklich_versucht(was, spiel):
    """Sonst bewiese das Spiel nur, dass Morph nichts tat."""
    assert any(was in z for z in spiel["log"])


def test_im_eigenen_ordner_darf_windows_kopieren(spiel):
    assert spiel["drinnen"] == ["CopyFileExW"] and spiel["ort"] == ""  # und wo der Desktop des Nutzers liegt, erfährt kein Test


def test_jede_funktion_von_windows_im_code_ist_eingeteilt():
    """Alles, was Morph aus einer DLL holt, liest nur, oder es ist zu. Kommt etwas Neues dazu, das nach Lesen aussieht, steht es hier: Dann einmal nachsehen, ob es wirklich nur liest."""
    namen = set()
    for p in sorted((HIER.parent / "dirigent").rglob("*.py")):
        for k in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(k, ast.Attribute) and isinstance(k.value, (ast.Name, ast.Attribute)) and (k.value.id if isinstance(k.value, ast.Name) else k.value.attr) in (
                    "user32", "u32", "kernel32", "k32", "dwmapi", "shell32", "shell", "ole32", "ole", "gdi32", "gdi", "winmm", "k", "u", "dwm") and k.attr[:1].isupper():
                namen.add(k.attr)
            if isinstance(k, ast.Tuple) and len(k.elts) == 4 and isinstance(k.elts[1], ast.Constant) and isinstance(k.elts[1].value, str) and k.elts[1].value[:1].isupper():  # die Tabellen in windows.py und clipboard.py
                namen.add(k.elts[1].value)
    offen = {n for n in namen if schranke.liest_nur(n) and n not in schranke.STUMM}
    assert len(namen) > 90 and {"SendInput", "SetWindowsHookExW", "OpenClipboard", "GetClipboardData", "GetMessageW", "PrintWindow", "SetWindowPos"} <= namen - offen
    assert {n for n in offen if not n.startswith(("Get", "Is", "Enum"))} <= {
        "ClientToScreen", "CloseHandle", "CoTaskMemFree", "CreateToolhelp32Snapshot", "DwmFlush", "DwmGetWindowAttribute", "GlobalAlloc", "GlobalFree", "GlobalLock", "GlobalMemoryStatusEx", "GlobalSize", "GlobalUnlock",
        "K32GetProcessMemoryInfo", "LoadCursorW", "MapVirtualKeyW", "MonitorFromPoint", "MonitorFromWindow", "Process32FirstW", "Process32NextW", "PropVariantClear", "QueryFullProcessImageNameW", "RegisterClipboardFormatW", "ReleaseDC",
        "SHQueryUserNotificationState", "SetProcessDpiAwarenessContext", "ToUnicodeEx", "VkKeyScanExW", "VkKeyScanW", "WaitForSingleObject", "WindowFromPoint"}


@pytest.mark.parametrize("befehl, neu", [(["-I", "-m", "x", "-I"], ["-sP", "-m", "x", "-I"]), (["-IB", "-c", "a"], ["-sPB", "-c", "a"]), (["-E", "a.py", "-E"], ["a.py", "-E"]), (["-X", "utf8", "-W", "ignore", "-I", "a.py"], ["-X", "utf8", "-W", "ignore", "-sP", "a.py"]),
                                         (["-Xutf8", "-u", "-"], ["-Xutf8", "-u", "-"]), (["-cprint(1)", "-I"], ["-cprint(1)", "-I"]), (["--version"], ["--version"])])
def test_auch_ein_kind_das_die_umgebung_nicht_lesen_will_bekommt_sie(befehl, neu):
    assert schranke._ohne_eigensinn(["python", *befehl]) == ["python", *neu]


@pytest.mark.skipif(schranke.aktiv, reason="nur von einem Prozess aus, in dem sie selbst nicht gilt")
def test_kann_ein_kind_sie_nicht_anlegen_endet_es(tmp_path):
    """Python meldet einen Fehler in sitecustomize nur und liefe weiter: dann ohne Schranke."""
    (tmp_path / "schranke.py").write_text("raise RuntimeError('kaputt')")
    (tmp_path / "schranke_kind").mkdir()
    (tmp_path / "schranke_kind" / "sitecustomize.py").write_text((HIER / "schranke_kind" / "sitecustomize.py").read_text(encoding="utf-8"), encoding="utf-8")
    r = subprocess.run([sys.executable, "-c", "print('ungeschützt')"], env=KIND | {"PYTHONPATH": str(tmp_path / "schranke_kind")}, capture_output=True, text=True, timeout=60)
    assert r.returncode == schranke.VERSAGT and r.stdout == "" and "kaputt" in r.stderr


# Was es unter Linux nicht gibt, hier mit den Meldungen, die Python laut seiner Beschreibung schickt, und mit nachgebauten Modulen
FREMD = '''
import asyncio, os, sys, types
from pathlib import Path
import schranke
schranke.gilt()
def zu(tat):
    try: tat()
    except schranke.Gesperrt: return True
    return False
wo = Path(schranke.ordner)
assert zu(lambda: sys.audit("_winapi.CreateProcess", None, "notepad.exe x", None)) and zu(lambda: sys.audit("_winapi.CreateProcess", "C:\\\\claude.exe", "claude", None))
assert not zu(lambda: sys.audit("_winapi.CreateProcess", None, f'"{sys.executable}" -c "from multiprocessing.spawn import spawn_main"', None))
assert zu(lambda: sys.audit("_winapi.CreateFile", "/etc/x", 0x40000000, 0, 3, 0)) and not zu(lambda: sys.audit("_winapi.CreateFile", "/etc/x", 0x80000000, 0, 3, 0))
assert zu(lambda: sys.audit("_winapi.CreateNamedPipe", "\\\\\\\\.\\\\pipe\\\\discord-ipc-0", 1, 1)) and not zu(lambda: sys.audit("_winapi.CreateNamedPipe", "\\\\\\\\.\\\\pipe\\\\python-pipe-1-2-x", 1, 1))
assert zu(lambda: sys.audit("_winapi.CreateJunction", str(wo), "/var/tmp/tunnel")) and zu(lambda: sys.audit("_winapi.OpenProcess", 1, 1)) and not zu(lambda: sys.audit("_winapi.OpenProcess", 1, 0x1000))
assert zu(lambda: sys.audit("winreg.SaveKey", 1, "x")) and zu(lambda: sys.audit("winreg.WasNeues", 1)) and not zu(lambda: sys.audit("winreg.OpenKey", 1, "x", 1))
# Ein Link aus dem eigenen Ordner hinaus zählt als draussen, der Link selbst nicht
os.symlink("/var/tmp", wo / "t" / "tunnel")
assert zu(lambda: open(wo / "t" / "tunnel" / "x", "w")) and zu(lambda: os.mkdir(wo / "t" / "tunnel" / "y")) and not zu(lambda: os.remove(wo / "t" / "tunnel"))
# Fremde Bibliotheken, nachgebaut
class Sock:
    def connectToServer(self, n): raise AssertionError("verbunden")
class Tresor:
    def get_password(self, *a): raise AssertionError("gelesen")
class Typ:
    async def launch(self, **kw): return kw
    async def launch_persistent_context(self, **kw): return kw
    async def connect(self, **kw): raise AssertionError("verbunden")
def baue(name, **f):
    m = types.ModuleType(name); m.__dict__.update(f); schranke.NACH[name](m); return m
netz = baue("PySide6.QtNetwork", QLocalSocket=Sock, QLocalServer=type("S", (), {"listen": lambda s, n: 1}), QAbstractSocket=type("A", (), {}), QNetworkAccessManager=type("N", (), {}))
assert zu(lambda: netz.QLocalSocket().connectToServer("dirigent-app")) and zu(lambda: netz.QLocalServer().listen("x"))
assert zu(lambda: baue("keyring.backends.Windows", WinVaultKeyring=Tresor).WinVaultKeyring().get_password("a", "b"))
assert zu(lambda: baue("win32ctypes.pywin32.win32cred", CredRead=lambda *a: 1).CredRead("x")) and zu(lambda: baue("keyring", get_password=lambda *a: 1).get_password("a", "b"))
assert zu(lambda: baue("PIL.ImageGrab", grab=lambda: 1).grab())
b = baue("playwright._impl._browser_type", BrowserType=Typ).BrowserType()
kw = asyncio.run(b.launch(args=["--a"], headless=False))
assert kw["headless"] is True and kw["args"][0] == "--a" and "~NOTFOUND" in kw["args"][1]
assert zu(lambda: asyncio.run(b.launch(channel="chrome"))) and zu(lambda: b.connect(x=1))
class Proaktor:
    def connect(self, c, a): return "da"
    def sendto(self, c, b, f=0, addr=None): return "da"
p = baue("asyncio.windows_events", IocpProactor=Proaktor).IocpProactor()
assert zu(lambda: p.connect(None, (schranke.NIRGENDS, 9))) and zu(lambda: p.sendto(None, b"", 0, (schranke.NIRGENDS, 9))) and p.sendto(None, b"") == "da"
os.environ["QT_QPA_PLATFORM"] = "windows"; baue("PySide6"); assert os.environ["QT_QPA_PLATFORM"] == "offscreen"
# winsound meldet nichts: zu ist, was man darin rufen kann, die Zahlen bleiben
k = baue("winsound", PlaySound=lambda *a: 1, Beep=lambda *a: 1, MessageBeep=lambda *a: 1, WasNeues=lambda *a: 1, SND_ASYNC=1)
assert all(zu(lambda: getattr(k, n)(None, 0)) for n in ("PlaySound", "Beep", "MessageBeep", "WasNeues")) and k.SND_ASYNC == 1
kopiert = []
a = baue("_winapi", CopyFile2=lambda von, nach, art=0: kopiert.append(nach))
assert zu(lambda: a.CopyFile2("a", "/var/tmp/draussen.txt", 0)) and not zu(lambda: a.CopyFile2("a", str(wo / "t" / "b"), 0)) and kopiert == [str(wo / "t" / "b")]
import sounddevice
for n in ("InputStream", "play", "rec", "query_devices"): assert zu(lambda: getattr(sounddevice, n)())
print("alles zu")
'''


@pytest.mark.skipif(schranke.aktiv, reason="nur von einem Prozess aus, in dem sie selbst nicht gilt")
def test_was_nur_windows_meldet_und_was_in_c_vorbeiginge():
    r = lauf("-c", FREMD, PYTHONPATH=str(HIER))
    assert r.stdout.strip() == "alles zu", r.stderr


@pytest.mark.skipif(schranke.aktiv, reason="nur von einem Prozess aus, in dem sie selbst nicht gilt")
@pytest.mark.parametrize("art", ["eingebaut", "eigene Datei"])
def test_ein_modul_aus_c_ist_auch_zu_wenn_es_erst_spaeter_geladen_wird(art):
    """winsound ist je nach Python eingebaut oder eine eigene Datei. Hier steht ein anderes Modul aus C dafür, das noch niemand geladen hat."""
    text = """import importlib, importlib.util, sys
from pathlib import Path
import schranke
schranke.gilt()
def ruft(n): return [k for k in dir(importlib.import_module(n)) if not k.startswith("__")]
if ART == "eingebaut":
    namen = [n for n in sys.builtin_module_names if n not in sys.modules and n in ("_symtable", "_tokenize", "atexit", "syslog", "_typing", "faulthandler", "pwd")]
else:
    namen = [n for n in ("syslog", "termios", "_bisect", "_heapq", "_csv", "_lsprof", "_curses", "_elementtree", "mmap", "resource") if n not in sys.modules and n not in sys.builtin_module_names and importlib.util.find_spec(n) and (importlib.util.find_spec(n).origin or "").endswith(".so")]
if not namen:
    print("keines"); raise SystemExit
schranke.NACH[namen[0]] = schranke.NACH["winsound"]
m = importlib.import_module(namen[0])
tun = [k for k in dir(m) if not k.startswith("__") and callable(getattr(m, k))]
def zu(k):
    try: getattr(m, k)()
    except schranke.Gesperrt: return True
    return False
assert tun and all(zu(k) for k in tun), (namen[0], tun)
print("alles zu")
"""
    r = lauf("-c", text.replace("ART", repr(art), 1), PYTHONPATH=str(HIER))
    if r.stdout.strip() == "keines":
        pytest.skip("dieses Python hat keines, das noch frei ist")
    assert r.stdout.strip() == "alles zu", r.stdout + r.stderr
