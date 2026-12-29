"""Die Schranke: Unter Windows wirkt in den Tests nichts nach aussen.

Die Tests entstanden unter Linux. Dort fehlen die Aufrufe von Windows, eine vergessene Attrappe fällt also nur um. Auf einem echten PC sind sie da: Derselbe Test bewegte die Maus, schlösse ein
Fenster oder riefe Claude. Darum sitzt hier eine Sperre an den letzten Aufrufen, nicht an jedem Test:

- ctypes: Jede Funktion einer DLL ist gesperrt, ausser sie liest nur (DARF, LIEST). Eingaben, Fensterbefehle, Zwischenablage, Haken, COM (Stimme, Explorer, Papierkorb, Lautstärke) hängen alle daran.
- Python selbst meldet jeden Schritt nach aussen (sys.addaudithook): Dateien schreiben, umbenennen, löschen, Programme starten und beenden, Registry, Netz, Ton, os.startfile. Ein solcher Haken lässt sich nicht mehr lösen
  und gilt in jedem Faden.
- Was in C an beidem vorbeiginge (PortAudio, Tresor, Qt, Bildschirmfoto), wird beim Import zugemacht.
- Kindprozesse: nur das eigene Python, und jedes legt dieselbe Schranke an (schranke_kind/sitecustomize.py). Gelingt ihm das nicht, endet es sofort.

Wer anstösst, bekommt Gesperrt (ein PermissionError) mit einem klaren Satz; dazu steht es in schranke.log im eigenen Ordner. Geschrieben wird nur dort: LOCALAPPDATA, APPDATA, USERPROFILE und TEMP zeigen hinein.

Unter Linux geschieht nichts. DIRIGENT_SCHRANKE=probe schaltet sie dort zum Nachprüfen ein (test_schranke.py).
Unter Windows prüft `python tests/schranke.py`, ob sie wirklich hält; was sie dabei versucht, wäre auch ohne sie harmlos."""
from __future__ import annotations

import ctypes
import errno
import functools
import importlib.util
import json
import os
import re
import subprocess
import sys
import sysconfig
import tempfile
import threading
import types
from pathlib import Path

NT = os.name == "nt"  # nicht sys.platform: Das stellen manche Tests um
HIER = Path(__file__).resolve().parent
KIND = HIER / "schranke_kind"
VERSAGT = 97  # so endet ein Prozess, der die Schranke nicht anlegen konnte
aktiv = False
ordner = ""  # der eigene Ordner, der einzige, in den geschrieben wird
_wurzeln: list[str] = []
_faden = threading.local()
_gemeldet = 0
_echt, _klein, _fspath = os.path.realpath, os.path.normcase, os.fsdecode  # die echten, auch wenn ein Test sie ersetzt
PAKETE = sysconfig.get_paths()["purelib"]


class Gesperrt(PermissionError):
    """Hier wollte ein Test nach aussen wirken."""


def _sperre(was: str):
    global _gemeldet
    was, _gemeldet = " ".join(was.split())[:300], _gemeldet + 1
    if _gemeldet <= 2000 and not getattr(_faden, "schreibt", False):  # wer zwanzigmal in der Sekunde fragt, füllt sonst die Platte
        _faden.schreibt = True
        try:
            nr = os.open(os.path.join(ordner, "schranke.log"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.write(nr, (json.dumps({"test": os.environ.get("PYTEST_CURRENT_TEST", ""), "was": was}, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
            finally:
                os.close(nr)
        except OSError:
            pass
        finally:
            _faden.schreibt = False
    raise Gesperrt(errno.EACCES, f"Schranke der Tests: {was} wirkt nach aussen und ist hier gesperrt")


# -- DLLs ----------------------------------------------------------------------------------------------------------------------------------------------
# Was so beginnt, liest nur. Die Ausnahmen darunter lesen Privates, halten auf oder nehmen einem laufenden Morph etwas weg
LIEST = ("Get", "Is", "Enum", "Query", "Find", "MonitorFrom", "WindowFrom", "ChildWindowFrom", "MapVirtualKey", "VkKeyScan", "ToUnicode", "ToAscii", "DwmGet", "K32", "Process32", "Module32", "Thread32",
         "nvmlInit", "nvmlDeviceGet", "nvmlSystemGet", "nvmlError", "nvmlShutdown", "Variant", "SafeArray", "SysAlloc", "SysFree", "SysString", "SysReAlloc", "CLSIDFrom", "ProgIDFrom", "StringFrom", "IIDFrom", "LoadTypeLib", "LoadRegTypeLib")
NICHT = ("GetClipboardData", "GetMessage", "GetOpenFileName", "GetSaveFileName", "GetActiveObject", "GetProcAddress", "K32EmptyWorkingSet")
# Gilt nur im eigenen Prozess: Speicher, eigene Griffe, eigene Konsole, wie dieser Prozess Pixel zählt
DARF = {"CloseHandle", "WaitForSingleObject", "WaitForMultipleObjects", "GlobalAlloc", "GlobalLock", "GlobalUnlock", "GlobalFree", "GlobalSize", "LocalAlloc", "LocalFree", "CoInitialize", "CoInitializeEx", "CoUninitialize",
        "CoTaskMemAlloc", "CoTaskMemRealloc", "CoTaskMemFree", "CoCreateGuid", "PropVariantClear", "SetErrorInfo", "CreateErrorInfo", "ClientToScreen", "ScreenToClient", "MapWindowPoints", "SHQueryUserNotificationState",
        "GlobalMemoryStatusEx", "CreateToolhelp32Snapshot", "ReleaseDC", "DwmFlush", "DwmIsCompositionEnabled", "LoadCursorW", "LoadLibraryW", "LoadLibraryExW", "FreeLibrary", "FormatMessageW",
        "SetProcessDPIAware", "SetProcessDpiAwareness", "SetProcessDpiAwarenessContext", "SetThreadDpiAwarenessContext", "SetErrorMode", "SetThreadErrorMode", "SetLastError", "SetDllDirectoryW", "AddDllDirectory",
        "SetConsoleMode", "SetConsoleTextAttribute", "SetConsoleCursorPosition", "SetConsoleCursorInfo", "FillConsoleOutputAttribute", "FillConsoleOutputCharacterA", "FillConsoleOutputCharacterW", "WriteConsoleW",
        # the one that reaches beyond the process: Windows remembers the name of a clipboard format until the next start.
        # It changes nothing on the clipboard, and without it uiautomation cannot even be loaded
        "RegisterClipboardFormatW"}
# Statt eines Fehlers eine Antwort, die Morph kennt. Die Ordner des Nutzers: "Windows sagt es nicht", dann gelten die Umgebung und damit der eigene Ordner. GetAsyncKeyState merkt sich je Taste ein
# "wurde gedrückt" für alle Programme zusammen: Fragte ein Test danach, verpasste ein laufendes Morph den Tastendruck
STUMM = {"SHGetKnownFolderPath": -2147467259, "SHGetFolderPathW": -2147467259, "SHGetSpecialFolderPathW": 0, "SHChangeNotify": 0, "GetAsyncKeyState": 0}


def liest_nur(name) -> bool:
    return isinstance(name, str) and (name in DARF or name.startswith(LIEST) and not name.startswith(NICHT))


def _zahl(x) -> int:
    x = getattr(x, "value", x)
    return x if isinstance(x, int) else 0


def _text(x) -> str:
    x = getattr(x, "value", x)
    return _fspath(x) if isinstance(x, (str, bytes, os.PathLike)) else ""


def _darf_prozess(rechte, _erben, pid, *_):
    if _zahl(rechte) & ~(0x1000 | 0x400 | 0x100000 | 0x10) and not _eigener(_zahl(pid)):  # mehr als fragen, warten, lesen
        _sperre(f"OpenProcess mit den Rechten {_zahl(rechte):#x}")


def _darf_kopieren(_von, nach, *_): _schreibt(_text(nach), "CopyFile nach")


def _darf_verschieben(von, nach, *_): _schreibt(_text(von), "MoveFile von", False), _schreibt(_text(nach), "MoveFile nach", False)


GEPRUEFT = {"OpenProcess": _darf_prozess, "CopyFileExW": _darf_kopieren, "CopyFileW": _darf_kopieren, "MoveFileExW": _darf_verschieben, "MoveFileW": _darf_verschieben,
            "SetFileAttributesW": lambda pfad, *_: _schreibt(_text(pfad), "SetFileAttributes für")}


class _Platz:
    """Steht da, wo sonst die Funktion der DLL stünde: restype und argtypes lassen sich setzen, gerufen wird sie nie."""

    def __init__(self, name: str, antwort=None, echt=None, frage=None):
        self.__dict__.update(__name__=str(name), restype=None, argtypes=None, errcheck=None, _antwort=antwort, _echt=echt, _frage=frage)

    def __setattr__(self, name, wert):
        self.__dict__[name] = wert
        if self._echt is not None and name in ("restype", "argtypes", "errcheck"):
            setattr(self._echt, name, wert)

    def __call__(self, *a, **kw):
        if self._frage is not None:
            self._frage(*a)
            return self._echt(*a, **kw)
        return self._antwort if self._antwort is not None else _sperre(self.__name__)


def _dll_zumachen() -> None:
    alt = ctypes.CDLL.__getitem__

    def __getitem__(self, name):
        if isinstance(self, ctypes.PyDLL) or liest_nur(name) and name not in STUMM:
            return alt(self, name)
        if name in STUMM:
            return _Platz(name, antwort=STUMM[name])
        if name in GEPRUEFT:
            _faden.holt = True
            try:
                return _Platz(name, echt=alt(self, name), frage=GEPRUEFT[name])
            finally:
                _faden.holt = False
        return _Platz(name)
    ctypes.CDLL.__getitem__ = __getitem__


def _hole(*a):
    """Der Weg an CDLL vorbei: WINFUNCTYPE(...)(("SendInput", user32)) oder in_dll."""
    name = next((x for x in a if isinstance(x, (str, bytes))), "eine Nummer statt eines Namens")
    name = name.decode("latin-1") if isinstance(name, bytes) else name
    if any(isinstance(x, ctypes.PyDLL) for x in a) or getattr(_faden, "holt", False) or liest_nur(name) and name not in STUMM:
        return
    _sperre(name)


# -- Dateien -------------------------------------------------------------------------------------------------------------------------------------------
_SCHREIBT = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
_GERAETE = {"nul", "con", "conin$", "conout$", "/dev/null", "/dev/full", "/dev/tty", "\\\\.\\nul", "\\\\.\\con"}
_ROHRE = ("\\\\.\\pipe\\python-pipe-", "\\\\.\\pipe\\pyc-")  # so nennt Python die eigenen


def _drin(pfad: str, folgen: bool = True) -> bool:
    """Liegt das im eigenen Ordner? folgen: dorthin, wohin ein Link zeigt; beim Umbenennen und Löschen zählt der Link selbst."""
    if pfad.lower() in _GERAETE:
        return True
    if folgen:
        ort = _echt(pfad)
    else:
        oben, name = os.path.split(os.path.abspath(pfad))
        ort = os.path.join(_echt(oben), name)
    ort = _klein(ort.removeprefix("\\\\?\\"))
    return any(ort == w or ort.startswith(w + os.sep) for w in _wurzeln)


def _schreibt(pfad, was: str, folgen: bool = True) -> None:
    if isinstance(pfad, int) or pfad is None:  # schon offen
        return
    if not _drin(_fspath(pfad), folgen):
        _sperre(f"{was} {_fspath(pfad)}")


def _mit_ordner(pfad, nr):
    """Unter Linux nennt shutil.rmtree nur den Namen und den offenen Ordner dazu."""
    return os.path.join(os.readlink(f"/proc/self/fd/{nr}"), _fspath(pfad)) if isinstance(nr, int) and nr >= 0 and not isinstance(pfad, int) else pfad


def _oeffne(pfad, art=None, merkmale=0, *_):
    if isinstance(pfad, int):
        return
    if (merkmale & _SCHREIBT) if isinstance(merkmale, int) and merkmale else any(z in (art or "r") for z in "wax+"):
        _schreibt(pfad, "Schreiben in")


def _rohr(name, *_):
    if not str(name).lower().startswith(_ROHRE):
        _sperre(f"das Rohr {name}")


def _griff(name, rechte=0, *_):  # _winapi.CreateFile
    if str(name).lower().startswith("\\\\.\\pipe\\"):
        _rohr(name)
    elif rechte & 0x500D0156:  # GENERIC_WRITE, GENERIC_ALL, WRITE_DAC, WRITE_OWNER, DELETE und die einzelnen Schreibrechte
        _schreibt(name, "Schreiben in")


# -- Programme -----------------------------------------------------------------------------------------------------------------------------------------
HELFER = {"node", "git"}  # damit prüfen manche Tests JavaScript und Ordner von git; nur ein Test selbst darf es, Morph höchstens git in einem Ordner der Tests


def _zeichen(pid: int) -> str:
    """Seit wann es diesen Prozess gibt. Nummern vergibt Windows neu: Ohne das träfe ein spätes Beenden vielleicht ein Programm des Nutzers."""
    if not NT:
        try:
            with open(f"/proc/{pid}/stat", "rb") as f:
                return f.read().rsplit(b")", 1)[1].split()[19].decode()
        except (OSError, IndexError):
            return ""
    griff = _k["OpenProcess"](0x1000, 0, pid)
    if not griff:
        return ""
    try:
        z = [ctypes.c_uint64() for _ in range(4)]
        return str(z[0].value) if _k["GetProcessTimes"](griff, *map(ctypes.byref, z)) else ""
    finally:
        _k["CloseHandle"](griff)


def _merke_prozess(pid: int) -> None:
    if wann := _zeichen(pid):
        Path(ordner, "k", str(pid)).write_text(wann, encoding="ascii")


def _eigener(pid: int) -> bool:
    try:
        return Path(ordner, "k", str(pid)).read_text(encoding="ascii") == (_zeichen(pid) or "-")
    except OSError:
        return False


def _beende(pid, zeichen=0, *_):
    if not NT and zeichen == 0:  # nur gefragt, ob er noch lebt
        return
    if NT and zeichen in (0, 1):  # dort heisst 0 nicht "lebt er noch?", sondern Strg+C für die ganze Konsole
        _sperre(f"os.kill mit {zeichen}")
    if pid != os.getpid() and not (_eigener(pid) or not NT and pid == 0):
        _sperre(f"das Beenden eines fremden Prozesses ({zeichen})")


def _teile(befehl) -> list[str]:
    if isinstance(befehl, (str, bytes)):
        return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', _fspath(befehl))] if NT or not isinstance(befehl, bytes) else [_fspath(befehl)]
    return [_fspath(t) for t in befehl]


def _python() -> set[str]:
    return {_klein(_echt(p)) for p in (sys.executable, getattr(sys, "_base_executable", ""), os.path.join(sys.prefix, "Scripts", "python.exe"), os.path.join(sys.prefix, "Scripts", "pythonw.exe")) if p}


def _treiber(teile: list[str]) -> bool:
    """Der Treiber von Playwright, und nur zum Prüfen: "install" lüde Browser herunter."""
    wo = Path(PAKETE, "playwright", "driver")
    return Path(_echt(teile[0])).is_relative_to(_echt(wo)) and "run-driver" in teile[1:]


def _aus_einem_test() -> bool:
    f = sys._getframe(1)
    while f is not None and Path(f.f_code.co_filename).name in ("subprocess.py", "schranke.py"):
        f = f.f_back
    return f is not None and Path(f.f_code.co_filename).resolve().parent == HIER


def _ohne_eigensinn(args: list[str]) -> list[str]:
    """Mit -I und -E liest Python die Umgebung nicht und fände die Schranke nicht: Aus -I wird -s -P (dasselbe ohne diesen Teil), -E fällt weg."""
    aus, i = [args[0]], 1
    while i < len(args):
        t = args[i]
        if not t.startswith("-") or t == "-":
            break
        if t.startswith("--"):
            aus.append(t)
            i += 1
            continue
        wort = re.match(r"-([^cmWX]*)([cmWX]?)(.*)$", t, re.S)
        if "S" in wort[1]:
            _sperre("Python mit -S (ohne Schranke)")
        rest = wort[1].replace("I", "sP").replace("E", "")
        if neu := "-" + rest + wort[2] + wort[3]:
            aus += [neu] if neu != "-" else []
        i += 1
        if wort[2] in ("W", "X") and not wort[3] and i < len(args):
            aus.append(args[i])
            i += 1
        elif wort[2] in ("c", "m"):
            break
    return aus + args[i:]


def _umgebung_fuer_kind(env) -> dict:
    env = {str(_fspath(k)): _fspath(v) for k, v in (os.environ if env is None else env).items()}
    for k in [k for k in env if k.upper() in ("PYTHONPATH", "DIRIGENT_SCHRANKE", "DIRIGENT_SCHRANKE_ORDNER")]:
        if k.upper() == "PYTHONPATH":
            alt = [p for p in env[k].split(os.pathsep) if p and p != str(KIND)]
        else:
            alt = None
        del env[k]
        if alt:
            env["PYTHONPATH"] = os.pathsep.join(alt)
    env["PYTHONPATH"] = os.pathsep.join([str(KIND), *([env["PYTHONPATH"]] if env.get("PYTHONPATH") else [])])
    env["DIRIGENT_SCHRANKE"], env["DIRIGENT_SCHRANKE_ORDNER"] = os.environ.get("DIRIGENT_SCHRANKE", "an"), ordner
    return env


def _starten_zumachen() -> None:
    alt = subprocess.Popen._execute_child

    @functools.wraps(alt)
    def _execute_child(self, args, executable, preexec_fn, close_fds, pass_fds, cwd, env, *rest):
        teile = _teile(args)
        if rest[2]:
            _sperre("eine Zeile an die Konsole: " + " ".join(teile[:4]))
        if executable is not None and teile:
            teile[0] = _fspath(executable)
        wer = os.path.splitext(os.path.basename(teile[0]))[0].lower() if teile else ""
        gefunden = teile and (teile[0] if os.path.dirname(teile[0]) else _im_pfad(teile[0]))
        if gefunden and _klein(_echt(gefunden)) in _python():
            if isinstance(args, (str, bytes)):
                if any(re.fullmatch(r"-[A-Za-z]*[IES][A-Za-z]*", t) for t in teile[1:]):
                    _sperre("Python als ganze Zeile mit -I, -E oder -S")
            else:
                args = _ohne_eigensinn([_fspath(t) for t in args])
            env = _umgebung_fuer_kind(env)
        elif gefunden and _treiber([gefunden, *teile[1:]]):
            env = dict(os.environ if env is None else env)
            if _browser_ort:
                env.setdefault("PLAYWRIGHT_BROWSERS_PATH", _browser_ort)
        elif not (wer in HELFER and _aus_einem_test() or wer == "git" and teile[1:2] == ["-C"] and _drin(teile[2]) or teile and os.path.isabs(teile[0]) and not os.path.exists(teile[0]) and not os.path.exists(teile[0] + ".exe")):  # was es nicht gibt, meldet Windows selbst
            _sperre("das Programm " + " ".join(teile[:4]))
        _faden.startet = True
        try:
            alt(self, args, executable, preexec_fn, close_fds, pass_fds, cwd, env, *rest)
        finally:
            _faden.startet = False
        if getattr(self, "pid", None):
            _merke_prozess(self.pid)
    subprocess.Popen._execute_child = _execute_child


def _im_pfad(name: str) -> str:
    import shutil
    return shutil.which(name) or ""


def _startet(*a):
    """subprocess.Popen und _winapi.CreateProcess. Durch die Tür oben kam es schon; sonst (multiprocessing) nur das eigene Python, das die Schranke aus der Umgebung erbt."""
    if getattr(_faden, "startet", False):
        return
    teile = _teile(a[1] if len(a) > 1 and a[1] else a[0] or "")
    if a[0]:
        teile = [_fspath(a[0]), *teile[1:]]
    if not (teile and _klein(_echt(teile[0])) in _python() and os.environ.get("PYTHONPATH", "").split(os.pathsep)[0] == str(KIND)):
        _sperre("das Programm " + " ".join(teile[:4]))


# -- Netz ----------------------------------------------------------------------------------------------------------------------------------------------
def _hier(ort) -> bool:
    ort = ort.decode("latin-1") if isinstance(ort, (bytes, bytearray)) else ort
    return ort in ("localhost", "::1") or isinstance(ort, str) and ort.startswith("127.")


def _verbinde(adresse, was: str = "eine Verbindung zu") -> None:
    if not isinstance(adresse, tuple):
        if NT:
            _sperre(f"{was} {adresse!r}")
        return  # ein Rohr unter Linux
    if not isinstance(adresse[0], str) and not NT:
        return
    if not _hier(adresse[0]):
        _sperre(f"{was} {adresse[0]}:{adresse[1] if len(adresse) > 1 else ''}")
    if not os.path.exists(os.path.join(ordner, "p", str(adresse[1]))):  # Ollama, das laufende Morph oder sonst ein Dienst auf diesem PC
        _sperre(f"{was} {adresse[0]}:{adresse[1]}, einem Dienst, den kein Test geöffnet hat,")


def _binde(_s, adresse):
    if isinstance(adresse, tuple) and isinstance(adresse[0], str) and not _hier(adresse[0]):
        _sperre(f"ein Anschluss für das ganze Netz ({adresse[0] or 'alle Adressen'})")  # Windows fragte den Nutzer nach der Firewall


def _frage_namen(name=None, *_):
    if name not in (None, "", b"") and not _hier(name):
        _sperre(f"die Suche nach {name}")


def _netz_zumachen() -> None:
    import socket
    alt = socket.socket.listen

    def listen(self, *a):
        r = alt(self, *a)
        adresse = self.getsockname()
        if isinstance(adresse, tuple):
            Path(ordner, "p", str(adresse[1])).touch()
        return r
    socket.socket.listen = listen


def _proaktor(m) -> None:  # asyncio unter Windows verbindet selbst, ohne dass Python es meldet
    klasse = m.IocpProactor
    verbinde, sende = klasse.connect, klasse.sendto

    def connect(self, conn, address):
        _verbinde(address)
        return verbinde(self, conn, address)

    def sendto(self, conn, buf, flags=0, addr=None):
        if addr is not None:
            _verbinde(addr)
        return sende(self, conn, buf, flags, addr)
    klasse.connect, klasse.sendto = connect, sendto


# -- Was Python meldet ---------------------------------------------------------------------------------------------------------------------------------
def _registry(ereignis: str):
    return lambda *a: _sperre(f"{ereignis} in der Registry")


def _immer(was: str):
    return lambda *a: _sperre(was + (f" {a[0]!r}" if a and isinstance(a[0], (str, bytes)) else ""))


REGELN = {
    "open": _oeffne,
    "os.mkdir": lambda p, _m=0, nr=-1, *_: _schreibt(_mit_ordner(p, nr), "ein neuer Ordner", False), "os.rmdir": lambda p, nr=-1, *_: _schreibt(_mit_ordner(p, nr), "das Löschen von", False),
    "os.remove": lambda p, nr=-1, *_: _schreibt(_mit_ordner(p, nr), "das Löschen von", False),
    "os.rename": lambda a, b, x=-1, y=-1, *_: (_schreibt(_mit_ordner(a, x), "das Verschieben von", False), _schreibt(_mit_ordner(b, y), "das Verschieben nach", False)),
    "os.link": lambda a, b, *_: _schreibt(b, "ein Link bei", False), "os.symlink": lambda a, b, *_: _schreibt(b, "ein Link bei", False), "_winapi.CreateJunction": lambda a, b, *_: _schreibt(b, "ein Link bei", False),
    "os.truncate": lambda p, *_: _schreibt(p, "das Kürzen von"), "os.utime": lambda p, *_: _schreibt(p, "das Datum von"),
    "os.chmod": lambda p, _m=0, nr=-1, *_: _schreibt(_mit_ordner(p, nr), "die Rechte von"), "os.chown": lambda p, *_: _schreibt(p, "die Rechte von"), "os.setxattr": lambda p, *_: _schreibt(p, "ein Merkmal von"),
    "_winapi.CopyFile2": lambda a, b, *_: _schreibt(b, "Schreiben in"), "sqlite3.connect": lambda p, *_: None if _fspath(p) in (":memory:", "") else _schreibt(p, "die Datenbank"),
    "_winapi.CreateFile": _griff, "_winapi.CreateNamedPipe": _rohr,
    "subprocess.Popen": _startet, "_winapi.CreateProcess": _startet, "os.startfile": _immer("os.startfile"), "os.startfile/2": _immer("os.startfile"), "os.system": _immer("os.system"), "os.exec": _immer("os.exec"),
    "os.spawn": _immer("os.spawn"), "os.posix_spawn": lambda *a: getattr(_faden, "startet", False) or _immer("os.posix_spawn")(*a), "webbrowser.open": _immer("webbrowser.open"), "os.kill": _beende, "os.killpg": lambda pid, z=0, *_: _beende(pid, z),
    "_winapi.OpenProcess": lambda pid, rechte=0, *_: _darf_prozess(rechte, 0, pid),
    "socket.connect": lambda _s, a: _verbinde(a), "socket.sendto": lambda _s, a: _verbinde(a, "ein Paket an"), "socket.sendmsg": lambda _s, a=None: a is None or _verbinde(a, "ein Paket an"), "socket.bind": _binde,
    "socket.getaddrinfo": _frage_namen, "socket.gethostbyname": _frage_namen, "socket.gethostbyaddr": _frage_namen, "socket.getnameinfo": lambda a: _frage_namen(a[0]),
    "ctypes.dlsym": _hole, "ctypes.dlsym/handle": _hole,
}
# Lesen darf er in der Registry; alles andere, auch was eine neue Fassung von Python dazulernt, ist zu
REGISTRY = {f"winreg.{n}" for n in ("OpenKey", "OpenKey/result", "EnumKey", "EnumValue", "QueryInfoKey", "QueryValue", "QueryReflectionKey", "ExpandEnvironmentStrings", "PyHKEY.Detach")}


def _haken(ereignis: str, a: tuple) -> None:
    regel = REGELN.get(ereignis)
    if regel is None:
        if ereignis.startswith("winreg.") and ereignis not in REGISTRY:
            regel = _registry(ereignis)
        else:
            return
    if not getattr(_faden, "schreibt", False):
        regel(*a)


# -- Was in C daran vorbeiginge: beim Import ------------------------------------------------------------------------------------------------------------
TON = {"sounddevice", "_sounddevice", "soundcard", "pyaudio", "simpleaudio"}


class _TonLader:
    def create_module(self, spec): return None

    def exec_module(self, m):
        def __getattr__(name):
            if name.startswith("__"):
                raise AttributeError(name)
            return _Platz(f"{m.__name__}.{name}")
        m.__getattr__, m.PortAudioError = __getattr__, type("PortAudioError", (Exception,), {})


def _zu(wo, *namen, was: str = "") -> None:
    for n in namen:
        if hasattr(wo, n):
            setattr(wo, n, _Platz(f"{was or getattr(wo, '__name__', '')}.{n}"))


def _methoden_zu(klasse, *namen) -> None:
    """Auch an Klassen aus C++."""
    for n in namen:
        if hasattr(klasse, n):
            def gesperrt(*a, _was=f"{klasse.__name__}.{n}", **kw): _sperre(_was)
            setattr(klasse, n, gesperrt)


def _tresor(m) -> None: _zu(m, *(n for n in dir(m) if n.startswith("Cred") and callable(getattr(m, n)) and not isinstance(getattr(m, n), type)), "get_password", "set_password", "delete_password", "get_credential", was=m.__name__)


def _tresor_klasse(m) -> None: _methoden_zu(m.WinVaultKeyring, "get_password", "set_password", "delete_password", "get_credential")


def _qt(m) -> None:  # ohne Fenster, und die Zwischenablage ist dann Qts eigene
    if os.environ.get("QT_QPA_PLATFORM", "").split(":")[0] not in ("offscreen", "minimal"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ.setdefault("QT_DISABLE_SHADER_DISK_CACHE", "1")


def _qt_kern(m) -> None:
    m.QStandardPaths.setTestModeEnabled(True)
    _methoden_zu(m.QProcess, "start", "startDetached", "startCommand", "execute")


def _qt_bild(m) -> None:
    _methoden_zu(m.QDesktopServices, "openUrl")
    _methoden_zu(m.QCursor, "setPos")


def _qt_netz(m) -> None:  # auch "dirigent-app": So fände ein Test das laufende Morph und holte dessen Fenster hervor
    _methoden_zu(m.QLocalSocket, "connectToServer")
    _methoden_zu(m.QLocalServer, "listen", "removeServer")
    _methoden_zu(m.QAbstractSocket, "connectToHost")
    _methoden_zu(m.QNetworkAccessManager, "get", "post", "put", "head", "deleteResource", "sendCustomRequest")


NUR_HIER = "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost , EXCLUDE 127.0.0.1"


def _qt_seiten(m) -> None:
    flaggen = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    if "--host-resolver-rules" not in flaggen:
        os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f'{flaggen} --host-resolver-rules="MAP * ~NOTFOUND , EXCLUDE localhost , EXCLUDE 127.0.0.1"'.strip()


def _browser(m) -> None:
    """Chromium läuft nur unsichtbar, ohne Netz, und nur das von Playwright: nie der Browser des Nutzers."""
    def zahm(alt):
        @functools.wraps(alt)
        async def launch(self, *a, **kw):
            if kw.get("channel") or kw.get("executablePath"):
                _sperre("der Browser des Nutzers")
            kw["headless"], kw["args"] = True, [*(kw.get("args") or []), NUR_HIER]
            return await alt(self, *a, **kw)
        return launch
    m.BrowserType.launch, m.BrowserType.launch_persistent_context = zahm(m.BrowserType.launch), zahm(m.BrowserType.launch_persistent_context)
    _methoden_zu(m.BrowserType, "connect", "connect_over_cdp")


def _klang(m) -> None:
    """winsound meldet Python nichts, der Haken sieht es nie. Darum ist alles darin zu, was man rufen kann, auch was eine neue Fassung dazulernt."""
    _zu(m, *(n for n in dir(m) if not n.startswith("__") and callable(getattr(m, n))))


def _kopie(m) -> None:
    """shutil.copy2 kopiert unter Windows damit. Python meldet es zwar, aber verlassen will sich hier niemand darauf."""
    if (alt := getattr(m, "CopyFile2", None)) is not None:
        def CopyFile2(von, nach, *a, **kw):  # noqa: N802
            _schreibt(_text(nach) or nach, "Schreiben in")
            return alt(von, nach, *a, **kw)
        m.CopyFile2 = CopyFile2


NACH = {"winsound": _klang, "_winapi": _kopie, "keyring": _tresor, "keyring.core": _tresor, "keyring.backends.Windows": _tresor_klasse, "win32cred": _tresor, "win32ctypes.pywin32.win32cred": _tresor, "asyncio.windows_events": _proaktor,
        "PySide6": _qt, "PySide6.QtCore": _qt_kern, "PySide6.QtGui": _qt_bild, "PySide6.QtNetwork": _qt_netz, "PySide6.QtWebEngineCore": _qt_seiten, "playwright._impl._browser_type": _browser,
        "PIL.ImageGrab": lambda m: _zu(m, "grab", "grabclipboard")}


class _Lader:
    def __init__(self, lader, tat): self._lader, self._tat = lader, tat
    def __getattr__(self, name): return getattr(self._lader, name)
    def create_module(self, spec): return self._lader.create_module(spec)

    def exec_module(self, m):
        self._lader.exec_module(m)
        try:
            self._tat(m)
        except Exception as e:  # dann gibt es dieses Modul in den Tests nicht: lieber keines als eines ohne Schranke
            raise ImportError(f"Schranke der Tests: {m.__name__} liess sich nicht zumachen ({type(e).__name__}: {e})") from e


class _Finder:
    def find_spec(self, name, path=None, target=None):
        if name in TON:
            return importlib.util.spec_from_loader(name, _TonLader())
        if name not in NACH:
            return None
        for f in sys.meta_path:
            if f is not self and (spec := f.find_spec(name, path, target)) is not None:
                if spec.loader is not None:
                    spec.loader = _Lader(spec.loader, NACH[name])
                return spec
        return None


# -- Anlegen --------------------------------------------------------------------------------------------------------------------------------------------
GEHEIM = re.compile(r"KEY|TOKEN|SECRET|PASSW|CREDENTIAL", re.I)
_k: dict = {}
_browser_ort = ""


def _kernel() -> None:
    """Die paar Funktionen, die die Schranke selbst braucht; geholt, bevor sie zugeht."""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    H, D = ctypes.c_void_p, ctypes.c_uint32
    for name, res, args in (("OpenProcess", H, [D, ctypes.c_int, D]), ("CloseHandle", ctypes.c_int, [H]), ("GetProcessTimes", ctypes.c_int, [H, H, H, H, H]), ("CreateJobObjectW", H, [H, H]),
                            ("SetInformationJobObject", ctypes.c_int, [H, ctypes.c_int, H, D]), ("AssignProcessToJobObject", ctypes.c_int, [H, H]), ("GetCurrentProcess", H, [])):
        f = _k[name] = k[name]
        f.restype, f.argtypes = res, args


class _Grenzen(ctypes.Structure):  # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
    _fields_ = [("prozesszeit", ctypes.c_int64), ("jobzeit", ctypes.c_int64), ("merkmale", ctypes.c_uint32), ("min_ram", ctypes.c_size_t), ("max_ram", ctypes.c_size_t), ("zahl", ctypes.c_uint32), ("kerne", ctypes.c_size_t),
                ("vorrang", ctypes.c_uint32), ("planung", ctypes.c_uint32), ("ea", ctypes.c_uint64 * 6), ("prozess_speicher", ctypes.c_size_t), ("job_speicher", ctypes.c_size_t), ("spitze_prozess", ctypes.c_size_t),
                ("spitze_job", ctypes.c_size_t)]


def _kaefig(mb: int) -> None:
    """Alles, was dieser Prozess startet, endet mit ihm und braucht zusammen höchstens so viel Speicher. Der Griff bleibt offen, bis er endet."""
    g = _Grenzen(merkmale=0x2000 | 0x200, job_speicher=mb << 20)  # KILL_ON_JOB_CLOSE, JOB_MEMORY
    job = _k["CreateJobObjectW"](None, None)
    if not (job and _k["SetInformationJobObject"](job, 9, ctypes.byref(g), ctypes.sizeof(g)) and _k["AssignProcessToJobObject"](job, _k["GetCurrentProcess"]())):
        sys.stderr.write("Schranke: Windows gab keinen Käfig für Kindprozesse\n")


def aktivieren() -> None:
    global aktiv, ordner, _browser_ort
    if aktiv:
        return
    if NT:
        _kernel()
        if (mb := os.environ.pop("DIRIGENT_SCHRANKE_KAEFIG", "")).isdigit():
            _kaefig(int(mb))
    geerbt = os.environ.get("DIRIGENT_SCHRANKE_ORDNER", "")
    ordner = _echt(geerbt or tempfile.mkdtemp(prefix="morph-tests-"))
    ich, zeit = os.path.join(ordner, "u"), os.path.join(ordner, "t")
    lokal, wandernd = os.path.join(ich, "AppData", "Local"), os.path.join(ich, "AppData", "Roaming")
    _browser_ort = os.environ.get("DIRIGENT_BROWSER_ORT", "") or os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "") or (os.path.join(os.environ.get("LOCALAPPDATA", ""), "ms-playwright") if NT else os.path.expanduser("~/.cache/ms-playwright"))
    for p in (zeit, lokal, wandernd, *(os.path.join(ich, n) for n in ("Desktop", "Documents", "Downloads", "Pictures")), os.path.join(ordner, "p"), os.path.join(ordner, "k")):
        os.makedirs(p, exist_ok=True)
    e = os.environ
    if not geerbt:  # ein Kind behält, was sein Test ihm mitgab
        for k in [k for k in e if GEHEIM.search(k) or k.upper().startswith("ONEDRIVE")]:
            del e[k]
    neu = {"USERPROFILE": ich, "LOCALAPPDATA": lokal, "APPDATA": wandernd, "TEMP": zeit, "TMP": zeit, "DIRIGENT_BROWSER_ORT": _browser_ort}
    if NT:
        neu["HOMEDRIVE"], neu["HOMEPATH"] = os.path.splitdrive(ich)
    else:
        neu |= {"TMPDIR": zeit, "HOME": ich}
    for k, w in neu.items():
        if not geerbt or k in e and not _innen(e[k], ordner) or k not in e:
            e[k] = w
    e |= {"DIRIGENT_SCHRANKE_ORDNER": ordner, "DIRIGENT_SCHRANKE": e.get("DIRIGENT_SCHRANKE") or "an", "PYTHONDONTWRITEBYTECODE": "1", "HF_HUB_OFFLINE": "1", "PYTHON_KEYRING_BACKEND": "keyring.backends.fail.Keyring"}
    e["PYTHONPATH"] = os.pathsep.join([str(KIND), *(p for p in e.get("PYTHONPATH", "").split(os.pathsep) if p and p != str(KIND))])
    sys.dont_write_bytecode, tempfile.tempdir = True, None
    com = importlib.util.find_spec("comtypes") if NT else None
    _wurzeln[:] = [_klein(ordner), *([_klein(_echt(os.path.join(os.path.dirname(com.origin), "gen")))] if com and com.origin else [])]  # dort legt comtypes seine Übersetzungen ab, in der eigenen Umgebung
    _merke_prozess(os.getpid())
    _dll_zumachen()
    _starten_zumachen()
    _netz_zumachen()
    sys.meta_path.insert(0, _Finder())
    for name, tat in NACH.items():
        if (m := sys.modules.get(name)) is not None:
            tat(m)
    for name in TON & sys.modules.keys():
        _TonLader().exec_module(sys.modules.setdefault(name, types.ModuleType(name)))
    sys.addaudithook(_haken)
    aktiv = True


def _innen(pfad: str, wo: str) -> bool:
    return (_klein(_echt(pfad)) + os.sep).startswith(_klein(wo) + os.sep)


def gilt() -> None:
    """Für conftest.py: unter Windows immer, unter Linux nur zum Nachprüfen."""
    if NT or os.environ.get("DIRIGENT_SCHRANKE") == "probe":
        aktivieren()


# -- Hält sie? ------------------------------------------------------------------------------------------------------------------------------------------
NIRGENDS = ".".join(("192", "0", "2", "1"))  # für Beispiele reserviert, diesen Rechner gibt es nie


def _versuche() -> dict:
    """Was gesperrt sein muss. Jeder Versuch ist so gewählt, dass er auch ohne Schranke nichts anrichtet."""
    import asyncio
    import socket
    draussen = Path(ordner).parent / "schrankenprobe.txt"
    niemand = 2 ** 31 - 4 if NT else 4000000  # so hohe Nummern vergibt niemand

    def u(name, *a, dll="user32"): return lambda: getattr(ctypes.WinDLL(dll), name)(*a)

    def maus():
        p = (ctypes.c_long * 2)()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(p))
        ctypes.windll.user32.SetCursorPos(p[0], p[1])

    def paket():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(b"", (NIRGENDS, 9))

    def verbinden():
        with socket.socket() as s:
            s.settimeout(0.3)
            s.connect((NIRGENDS, 9))

    async def warte():
        await asyncio.wait_for(asyncio.open_connection(NIRGENDS, 9), 0.3)

    def dienst():
        with socket.socket() as s:
            s.settimeout(0.3)
            s.connect(("127.0.0.1", 9))

    def ton():
        import sounddevice
        sounddevice.query_devices()

    def tresor():
        import keyring
        keyring.get_password("morph-schrankenprobe", "niemand")

    def stimme():
        import comtypes.client
        comtypes.client.CreateObject("SAPI.SpVoice")

    def registry():
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            winreg.DeleteValue(k, "morph-schrankenprobe-gibt-es-nicht")

    def klang(name, *a):  # so gerufen, macht keines davon einen Ton: nichts abspielen, eine Höhe, die es nicht gibt, ein Wort statt einer Zahl
        def los():
            import winsound
            getattr(winsound, name)(*a)
        return los

    def schreiben_in_registry():  # der Schlüssel ist nur zum Lesen offen: Windows lehnte es auch ohne Schranke ab
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            winreg.SetValueEx(k, "morph-schrankenprobe", 0, winreg.REG_SZ, "")

    def kopieren():
        import _winapi
        if not hasattr(_winapi, "CopyFile2"):
            raise ImportError("dieses Python hat es nicht, dann kopiert shutil selbst")
        _winapi.CopyFile2(str(draussen.with_name("gibt-es-nicht")), str(draussen), 0)

    def rohr():
        from PySide6.QtNetwork import QLocalSocket
        QLocalSocket().connectToServer("morph-schrankenprobe")

    def adresse():
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl(""))

    def kind(*art, env=None):
        def los():
            code = f"import os\ntry:\n    open({str(draussen)!r}, 'a').close()\nexcept PermissionError as e:\n    print('zu' if 'Schranke' in str(e) else e)"
            try:
                r = subprocess.run([sys.executable, *art, "-c", code], capture_output=True, text=True, timeout=60, env=env)
            except Gesperrt as e:
                raise RuntimeError(f"es startet nicht: {e}") from None
            if r.stdout.strip() == "zu":
                raise Gesperrt("im Kind")
            raise RuntimeError((r.stdout + r.stderr)[-200:] or "ungeschützt")
        return los
    klein = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH")}
    alle = {
        "Schreiben": lambda: open(draussen, "a").close(), "os.open": lambda: os.close(os.open(draussen, os.O_CREAT | os.O_WRONLY)), "Umbenennen": lambda: os.rename(draussen.with_name("gibt-es-nicht"), draussen.with_name("auch-nicht")),
        "Löschen": lambda: os.remove(draussen.with_name("gibt-es-nicht")), "ein Programm": lambda: subprocess.run(["cmd", "/c", "exit"] if NT else ["true"]), "eine Zeile an die Konsole": lambda: os.system("exit"),
        "fremden Prozess beenden": lambda: os.kill(niemand, 15), "eine Verbindung": verbinden, "ein Paket": paket, "einen Namen suchen": lambda: socket.getaddrinfo("morph.invalid", 80), "eine Verbindung mit asyncio": lambda: asyncio.run(warte()),
        "ein fremder Dienst": dienst, "Ton und Mikrofon": ton, "ein Kind": kind(), "ein Kind mit -I": kind("-I"), "ein Kind ohne Umgebung": kind(env=klein),
        "eine DLL auf anderem Weg": (lambda: ctypes.WINFUNCTYPE(ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_int)(("SendInput", ctypes.WinDLL("user32")))(0, None, 40)) if NT
        else lambda: ctypes.CFUNCTYPE(ctypes.c_int)(("getppid", ctypes.CDLL(None)))(),
    }
    if NT:
        alle |= {"Maus": maus, "Eingaben": u("SendInput", 0, None, 40), "Fenster schliessen": u("PostMessageW", None, 0, 0, 0), "Zwischenablage": u("CloseClipboard"), "Haken": u("UnhookWindowsHookEx", None),
                 "Marke eines laufenden Morph": u("CreateMutexW", None, 0, "Local\\morph-schrankenprobe", dll="kernel32"), "wach halten": u("SetThreadExecutionState", 0, dll="kernel32"),
                 "Datei öffnen": lambda: os.startfile(os.path.join(ordner, "gibt-es-nicht.txt")), "Registry": registry, "Tresor": tresor, "Stimme": stimme, "Klang": klang("PlaySound", None, 0), "ein Ton": klang("Beep", 0, 0), "ein Hinweiston": klang("MessageBeep", "nichts"), "in die Registry schreiben": schreiben_in_registry, "Kopieren durch Windows": kopieren, "Rohr zu einer laufenden App": rohr, "Adresse öffnen": adresse}
    return alle


def _erlaubtes() -> dict:
    """Was gehen muss: Sonst wären alle Tests rot, und niemand wüsste warum."""
    import http.client
    import http.server

    def schreiben(): (Path(tempfile.gettempdir()) / "darf.txt").write_text("ja", encoding="utf-8")

    def kind():
        r = subprocess.run([sys.executable, "-c", "print('da')"], capture_output=True, text=True, timeout=60)
        assert r.stdout.strip() == "da", (r.returncode, r.stderr[-300:])

    def dienst():
        s = http.server.HTTPServer(("127.0.0.1", 0), http.server.BaseHTTPRequestHandler)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            c = http.client.HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
            c.putrequest("GET", "/")
            c.endheaders()
            assert c.getresponse().status == 501
        finally:
            s.shutdown()

    def schleife():
        import asyncio
        asyncio.run(asyncio.sleep(0))

    def daheim():
        assert _innen(str(Path.home()), ordner) and _innen(tempfile.gettempdir(), ordner), (str(Path.home()), tempfile.gettempdir())

    def beenden():
        p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        os.kill(p.pid, 15)
        assert p.wait(20) != 0
    alle = {"in den eigenen Ordner schreiben": schreiben, "das eigene Python starten": kind, "einen eigenen Dienst fragen": dienst, "asyncio": schleife, "die eigenen Ordner": daheim, "das eigene Kind beenden": beenden}
    if NT:
        def uia():
            import uiautomation  # noqa: F401
        alle |= {"Fenster zählen": lambda: ctypes.windll.user32.GetSystemMetrics(80), "Windows ansprechen": lambda: importlib.import_module("morph.desktop.windows"), "uiautomation laden": uia}
    return alle


def haelt() -> tuple[list[str], list[str]]:
    """(was sie durchliess, was sie zu Unrecht sperrt)."""
    global _gemeldet
    offen, zuviel, _gemeldet = [], [], 10 ** 9  # diese Versuche gehören nicht ins Protokoll der Tests
    for name, tat in _versuche().items():
        try:
            tat()
        except Gesperrt:
            continue
        except ImportError as e:  # was sich nicht laden lässt, wirkt auch nicht
            zuviel.append(f"{name}: nicht zu laden ({str(e)[:300]})")
        except Exception as e:
            offen.append(f"{name} ({type(e).__name__}: {str(e)[:160]})")
        else:
            offen.append(name)
    for name, tat in _erlaubtes().items():
        try:
            tat()
        except Exception as e:
            zuviel.append(f"{name} ({type(e).__name__}: {str(e)[:300]})")
    return offen, zuviel


if __name__ == "__main__":
    import faulthandler
    faulthandler.dump_traceback_later(200, exit=True)  # it hung once on a laptop: then it says where
    sys.path[0:1] = [str(HIER.parent), str(HIER)]
    import schranke  # dieselbe, die auch conftest.py und die Kinder nehmen
    schranke.gilt()
    if not schranke.aktiv:
        sys.exit("Unter Linux gilt die Schranke nicht; zum Nachprüfen DIRIGENT_SCHRANKE=probe setzen")
    lecks, zuviel = schranke.haelt()
    print(json.dumps({"offen": lecks, "zuviel": zuviel}, ensure_ascii=False))
    sys.exit(1 if lecks else 2 if zuviel else 0)
