"""Windows: Fenster, Maus, Tastatur. Nur ctypes, keine Hooks.

Am PC unter Windows gelaufen (Stand 21.12.2026; geschrieben unter Linux, 20.12.2026). `uv run morph pruefen` testet jede
Stufe einzeln.
Warum keine Hooks: Ein Maus-Hook in Python bremst die Maus im ganzen System. Stattdessen werden nur drei Tasten abgefragt
(Sprechen, Stopp, Esc), und die Übernahme durch den Nutzer erkennt man daran, dass der Zeiger nicht mehr dort steht, wo der
Dirigent ihn hingesetzt hat. Der Dirigent kann die Sprechtaste selbst nie drücken (siehe VERBOTENE_TASTEN).
"""
from __future__ import annotations

import ctypes as C
import os
import re
import sys
import threading
import time
from ctypes import c_int32 as LONG, c_size_t as PTR, c_uint16 as WORD, c_uint32 as DWORD
from dataclasses import dataclass

IST_WINDOWS = sys.platform == "win32"


class MOUSEINPUT(C.Structure):
    _fields_ = [("dx", LONG), ("dy", LONG), ("mouseData", DWORD), ("dwFlags", DWORD), ("time", DWORD), ("dwExtraInfo", PTR)]


class KEYBDINPUT(C.Structure):
    _fields_ = [("wVk", WORD), ("wScan", WORD), ("dwFlags", DWORD), ("time", DWORD), ("dwExtraInfo", PTR)]


class _U(C.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(C.Structure):
    _fields_ = [("type", DWORD), ("u", _U)]


class RECT(C.Structure):
    _fields_ = [("left", LONG), ("top", LONG), ("right", LONG), ("bottom", LONG)]


class POINT(C.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class MSLLHOOKSTRUCT(C.Structure):
    _fields_ = [("pt", POINT), ("mouseData", DWORD), ("flags", DWORD), ("time", DWORD), ("dwExtraInfo", PTR)]


class MSG(C.Structure):
    _fields_ = [("hwnd", C.c_void_p), ("message", C.c_uint), ("wParam", C.c_size_t), ("lParam", C.c_ssize_t), ("time", DWORD),
                ("pt", POINT), ("lPrivate", DWORD)]


class MONITORINFO(C.Structure):
    _fields_ = [("cbSize", DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", DWORD)]


assert C.sizeof(INPUT) == (40 if C.sizeof(C.c_void_p) == 8 else 28), "INPUT hat die falsche Grösse"

VK = {"backspace": 8, "tab": 9, "enter": 13, "return": 13, "kp_enter": 13, "shift": 16, "ctrl": 17, "control": 17, "strg": 17,
      "alt": 18, "capslock": 20, "caps_lock": 20, "escape": 27, "esc": 27, "space": 32, "pageup": 33, "page_up": 33, "prior": 33,
      "pagedown": 34, "page_down": 34, "next": 34, "end": 35, "home": 36, "left": 37, "up": 38, "right": 39, "down": 40,
      "printscreen": 44, "print": 44, "insert": 45, "delete": 46, "del": 46, "entf": 46, "super": 91, "win": 91, "windows": 91,
      "cmd": 91, "meta": 91, "super_l": 91, "menu": 93, "plus": 0x6B, "kp_add": 0x6B, "minus": 0x6D, "kp_subtract": 0x6D, "comma": 0xBC, "period": 0xBE,
      "volumemute": 173, "volumedown": 174, "volumeup": 175, "playpause": 179, "medianext": 176, "pause": 19, "numlock": 0x90, "num_lock": 0x90,
      "scrolllock": 0x91, "scroll_lock": 0x91, "kp_multiply": 0x6A, "kp_divide": 0x6F, "kp_decimal": 0x6E,
      **{f"kp_{i}": 0x60 + i for i in range(10)},
      **{f"f{i}": 111 + i for i in range(1, 25)}, **{str(i): 48 + i for i in range(10)}, **{chr(97 + i): 65 + i for i in range(26)}}
ABFRAGE = {"rctrl": 0xA3, "lctrl": 0xA2, "ralt": 0xA5, "rshift": 0xA1, "insert": 0x2D, "pause": 19, "scrolllock": 145,
           "capslock": 20, "esc": 27, **{f"f{i}": 111 + i for i in range(1, 25)}}
# Als Sprechtaste geeignet: nichts, was Claude selbst drücken kann (lctrl, lshift) oder was etwas umschaltet (capslock).
SPRECHTASTEN = ("rshift", "rctrl", "ralt", "insert", "scrolllock", "pause", *(f"f{i}" for i in range(1, 25)))
SCHREIBT_MIT = ("rshift", "rctrl", "ralt")  # diese hält man auch beim Schreiben: Grossbuchstaben, Kürzel, "@"
NAMEN = {"rshift": "rechte Umschalttaste", "rctrl": "rechte Strg-Taste", "ralt": "Alt Gr", "insert": "Einfg",
         "scrolllock": "Rollen", "pause": "Pause"}
ERWEITERT = {33, 34, 35, 36, 37, 38, 39, 40, 44, 45, 46, 91, 93}
MODIFIKATOREN = {16, 17, 18, 91}


class TastenFehler(OSError):
    pass


class Mausweg:
    """Umkreisen: Solange die Sprechtaste gehalten ist, gehört die linke Maustaste dem Dirigenten. Klicks gehen nicht an
    Programme, der Zeiger bewegt sich normal, der Weg wird gesammelt. Eigene (eingespielte) Klicks laufen durch."""
    RUNTER, HOCH, BEWEGT = 0x0201, 0x0202, 0x0200

    def __init__(self):
        self._sperre = threading.Lock()
        self._strich: list[tuple[int, int]] = []
        self._fertig: list[list[tuple[int, int]]] = []
        self.unten = False
        self.aktiv = False
        self._faden = self._tid = self._hook = self._proc = None

    def ereignis(self, nachricht: int, x: int, y: int, injiziert: bool) -> bool:
        """Gibt True, wenn das Ereignis geschluckt wird (nicht an Programme geht). Reine Logik, ohne Windows testbar."""
        if not self.aktiv or injiziert:
            return False
        with self._sperre:
            if nachricht == self.RUNTER:
                self.unten, self._strich = True, [(x, y)]
                return True
            if nachricht == self.HOCH and self.unten:
                self.unten = False
                if self._strich:
                    self._fertig.append(self._strich)
                self._strich = []
                return True
            if nachricht == self.BEWEGT and self.unten:
                lx, ly = self._strich[-1]
                if abs(x - lx) + abs(y - ly) >= 3 and len(self._strich) < 2000:
                    self._strich.append((x, y))
        return False  # Bewegungen immer durchlassen, sonst steht der Zeiger

    def strich(self) -> list[tuple[int, int]]:
        with self._sperre:
            return list(self._strich)

    def fertige(self) -> list[list[tuple[int, int]]]:
        with self._sperre:
            aus, self._fertig = self._fertig, []
        return aus

    def an(self) -> None:
        self.aktiv = True
        if self._faden is None and IST_WINDOWS:
            bereit = threading.Event()
            self._faden = threading.Thread(target=self._schleife, args=(bereit,), daemon=True)
            self._faden.start()
            bereit.wait(1)

    def aus(self) -> None:
        self.aktiv = False
        with self._sperre:
            if self.unten and self._strich:
                self._fertig.append(self._strich)
            self.unten, self._strich = False, []
        if self._faden is not None and self._tid:
            user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)  # WM_QUIT beendet die Schleife und löst den Hook
        self._faden = None

    def _schleife(self, bereit) -> None:
        self._tid = kernel32.GetCurrentThreadId()

        def rueckruf(code, wparam, lparam):
            if code == 0:
                info = C.cast(lparam, C.POINTER(MSLLHOOKSTRUCT)).contents
                try:
                    if self.ereignis(wparam, info.pt.x, info.pt.y, bool(info.flags & 1)):
                        return 1
                except Exception:
                    pass
            return user32.CallNextHookEx(None, code, wparam, lparam)
        self._proc = HOOKPROC(rueckruf)  # Verweis halten, sonst räumt Python ihn weg
        self._hook = user32.SetWindowsHookExW(14, self._proc, kernel32.GetModuleHandleW(None), 0)  # WH_MOUSE_LL
        bereit.set()
        msg = MSG()
        while user32.GetMessageW(C.byref(msg), None, 0, 0) > 0:
            pass
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
        self._hook = None


class Sprechtaste:
    """Die Sprechtaste, mit Schutz gegen eine klemmende Taste: länger als `klemmt_nach` Sekunden am Stück gilt sie
    als nicht gedrückt, bis sie einmal losgelassen wurde."""

    def __init__(self, name: str, klemmt_nach: float = 46.0, lese=None):
        self.name, self.klemmt_nach, self._lese = name, klemmt_nach, lese
        self.seit: float | None = None
        self.klemmt = False

    def __call__(self) -> bool:
        an = (self._lese or gedrueckt)(self.name)
        if not an:
            self.seit, self.klemmt = None, False
            return False
        jetzt = time.monotonic()
        if self.seit is None:
            self.seit = jetzt
        if jetzt - self.seit > self.klemmt_nach:
            self.klemmt = True
        return not self.klemmt


ZEICHEN_NAMEN = {"slash": "/", "backslash": "\\", "semicolon": ";", "apostrophe": "'", "equal": "=", "bracketleft": "[",
                 "bracketright": "]", "grave": "`", "question": "?", "exclam": "!", "at": "@", "numbersign": "#", "dollar": "$",
                 "percent": "%", "asterisk": "*", "parenleft": "(", "parenright": ")", "underscore": "_", "colon": ":",
                 "quotedbl": '"', "less": "<", "greater": ">", "ampersand": "&", "bar": "|", "tilde": "~", "asciicircum": "^",
                 "braceleft": "{", "braceright": "}", "dead_circumflex": "^", "section": "\u00a7"}


def zeichen_taste(z: str) -> list[int]:
    """Ein Zeichen als Taste nach dem eingestellten Tastaturlayout (Schweizer Layout: '@' ist AltGr+2)."""
    if not IST_WINDOWS:
        return [0x10000 + ord(z)]  # nur zum Prüfen unter Linux, wird nie gesendet
    r = user32.VkKeyScanW(ord(z))
    if r == -1:
        raise TastenFehler(f"Das Zeichen '{z}' gibt es auf dieser Tastatur nicht; Text mit type tippen")
    zusatz = [c for bit, c in ((1, 16), (2, 17), (4, 18)) if (r >> 8) & bit]
    return zusatz + [r & 0xFF]


def zerlege(kombi: str, verboten=frozenset()) -> list[list[int]]:
    """'ctrl+shift+t' wird zu [[17, 16, 84]], 'a b' zu [[65], [66]]. Unbekanntes und die eigenen Tasten: Fehler."""
    folgen = []
    for teil in kombi.strip().split():
        codes = []
        for name in (["plus"] if teil == "+" else [t for t in re.split(r"\+(?!$)", teil)]):
            n = "plus" if name == "+" else name.lower()
            if n in VK:
                neu = [VK[n]]
            elif n in ZEICHEN_NAMEN or len(name) == 1:
                neu = zeichen_taste(ZEICHEN_NAMEN.get(n, name))
            else:
                raise TastenFehler(f"Taste '{name}' unbekannt. Beispiele: Return, ctrl+s, alt+Tab, super, Page_Down, F5, slash, kp_5")
            if any(c in verboten for c in neu):
                raise TastenFehler(f"Taste '{name}' gehört dem Nutzer (Sprechen oder Stopp)")
            codes += [c for c in neu if c not in codes]
        folgen.append(codes)
    if not folgen:
        raise TastenFehler("keine Taste angegeben")
    return folgen


def platz_rechteck(platz: str, arbeit: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Ziel (links, oben, breite, hoehe) für einen Platz auf der Arbeitsfläche (links, oben, rechts, unten)."""
    l, o, r, u = arbeit
    b, h = r - l, u - o
    mb, mh = b // 2, h // 2
    x, br = (l, mb) if "links" in platz else (l + mb, b - mb) if "rechts" in platz else (l, b)
    y, ho = (o, mh) if "oben" in platz else (o + mh, h - mh) if "unten" in platz else (o, h)
    return x, y, br, ho


@dataclass(frozen=True)
class Fenster:
    hwnd: int
    titel: str
    prozess: str
    links: int
    oben: int
    rechts: int
    unten: int
    klein: bool


if IST_WINDOWS:
    user32, kernel32, dwmapi, shell32 = (C.WinDLL(n, use_last_error=True) for n in ("user32", "kernel32", "dwmapi", "shell32"))
    H = C.c_void_p
    ENUM = C.WINFUNCTYPE(C.c_int, H, C.c_ssize_t)
    HOOKPROC = C.WINFUNCTYPE(C.c_ssize_t, C.c_int, C.c_size_t, C.c_ssize_t)
    MONITORENUMPROC = C.WINFUNCTYPE(C.c_int, H, H, C.POINTER(RECT), C.c_ssize_t)
    for lib, name, res, args in [
        (user32, "SendInput", C.c_uint, [C.c_uint, C.POINTER(INPUT), C.c_int]), (user32, "GetAsyncKeyState", C.c_short, [C.c_int]),
        (user32, "GetCursorPos", C.c_int, [C.POINTER(POINT)]), (user32, "GetLastInputInfo", C.c_int, [C.c_void_p]), (user32, "GetForegroundWindow", H, []),
        (user32, "SetForegroundWindow", C.c_int, [H]), (user32, "ShowWindow", C.c_int, [H, C.c_int]), (user32, "IsIconic", C.c_int, [H]),
        (user32, "IsWindowVisible", C.c_int, [H]), (user32, "EnumWindows", C.c_int, [ENUM, C.c_ssize_t]),
        (user32, "GetWindowTextW", C.c_int, [H, C.c_wchar_p, C.c_int]), (user32, "GetWindowRect", C.c_int, [H, C.POINTER(RECT)]),
        (user32, "GetWindowThreadProcessId", DWORD, [H, C.POINTER(DWORD)]), (user32, "WindowFromPoint", H, [POINT]),
        (user32, "GetAncestor", H, [H, C.c_uint]), (user32, "MonitorFromWindow", H, [H, DWORD]),
        (user32, "GetMonitorInfoW", C.c_int, [H, C.POINTER(MONITORINFO)]), (user32, "GetSystemMetrics", C.c_int, [C.c_int]),
        (user32, "SetWindowPos", C.c_int, [H, H, C.c_int, C.c_int, C.c_int, C.c_int, C.c_uint]),
        (user32, "SetProcessDpiAwarenessContext", C.c_int, [H]), (user32, "SetWindowDisplayAffinity", C.c_int, [H, DWORD]),
        (user32, "SetCursorPos", C.c_int, [C.c_int, C.c_int]), (user32, "PostMessageW", C.c_int, [H, C.c_uint, C.c_size_t, C.c_ssize_t]), (user32, "MapVirtualKeyW", C.c_uint, [C.c_uint, C.c_uint]),
        (user32, "AttachThreadInput", C.c_int, [DWORD, DWORD, C.c_int]), (user32, "BringWindowToTop", C.c_int, [H]),
        (kernel32, "GetCurrentThreadId", DWORD, []), (kernel32, "GetConsoleWindow", H, []), (kernel32, "SetThreadExecutionState", DWORD, [DWORD]), (kernel32, "GetModuleHandleW", H, [C.c_wchar_p]),
        (user32, "SetWindowsHookExW", H, [C.c_int, HOOKPROC, H, DWORD]), (user32, "UnhookWindowsHookEx", C.c_int, [H]),
        (user32, "CallNextHookEx", C.c_ssize_t, [H, C.c_int, C.c_size_t, C.c_ssize_t]),
        (user32, "GetMessageW", C.c_int, [C.POINTER(MSG), H, C.c_uint, C.c_uint]),
        (user32, "PostThreadMessageW", C.c_int, [DWORD, C.c_uint, C.c_size_t, C.c_ssize_t]), (kernel32, "SetConsoleTitleW", C.c_int, [C.c_wchar_p]), (user32, "VkKeyScanW", C.c_short, [C.c_wchar]),
        (user32, "VkKeyScanExW", C.c_short, [C.c_wchar, H]), (user32, "GetKeyboardLayout", H, [DWORD]), (user32, "GetKeyState", C.c_short, [C.c_int]), (user32, "GetClassNameW", C.c_int, [H, C.c_wchar_p, C.c_int]),
        (user32, "ToUnicodeEx", C.c_int, [C.c_uint, C.c_uint, C.POINTER(C.c_ubyte), C.c_wchar_p, C.c_int, C.c_uint, H]),
        (kernel32, "OpenProcess", H, [DWORD, C.c_int, DWORD]), (kernel32, "CloseHandle", C.c_int, [H]), (kernel32, "WaitForSingleObject", DWORD, [H, DWORD]),
        (kernel32, "QueryFullProcessImageNameW", C.c_int, [H, DWORD, C.c_wchar_p, C.POINTER(DWORD)]),
        (dwmapi, "DwmGetWindowAttribute", C.c_long, [H, DWORD, C.c_void_p, DWORD]), (shell32, "IsUserAnAdmin", C.c_int, []),
        (shell32, "SHQueryUserNotificationState", C.c_long, [C.POINTER(C.c_int)]),
        (user32, "EnumDisplayMonitors", C.c_int, [H, C.c_void_p, MONITORENUMPROC, C.c_ssize_t]), (user32, "IsZoomed", C.c_int, [H]), (user32, "GetWindowLongPtrW", C.c_ssize_t, [H, C.c_int]),
        (user32, "GetDpiForSystem", C.c_uint, []), (user32, "GetDpiForWindow", C.c_uint, [H])]:
        f = getattr(lib, name)
        f.restype, f.argtypes = res, args


def dpi_an() -> None:
    """Echte Pixel auf jedem Monitor. Muss vor allem anderen laufen."""
    user32.SetProcessDpiAwarenessContext(H(-4))


def ist_admin() -> bool:
    return bool(shell32.IsUserAnAdmin())


_NUR_EINER = None  # der Mutex bleibt offen, solange er läuft; Windows schliesst ihn mit dem Prozess, auch nach einem Absturz


def laeuft_schon(warte_s: float = 10.0) -> bool:
    """Läuft in dieser Anmeldung schon ein Dirigent? Einer, der sich gerade beendet, bekommt dafür Zeit. Im Zweifel nein: Das darf den Start nie verhindern."""
    global _NUR_EINER
    ende = time.monotonic() + warte_s
    try:
        anlegen = kernel32.CreateMutexW
        anlegen.restype, anlegen.argtypes = C.c_void_p, [C.c_void_p, C.c_int, C.c_wchar_p]
        while True:
            C.set_last_error(0)
            griff = anlegen(None, 0, "Local\\dirigent-laeuft")
            if not griff or C.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
                _NUR_EINER = griff
                return False
            kernel32.CloseHandle(griff)  # sonst hielte er selbst fest, worauf er wartet
            if time.monotonic() >= ende:
                return True
            time.sleep(0.3)
    except (AttributeError, OSError, NameError):
        return False


def vollbild_spiel() -> bool:
    z = C.c_int(0)
    return shell32.SHQueryUserNotificationState(C.byref(z)) == 0 and z.value == 3  # QUNS_RUNNING_D3D_FULL_SCREEN


def gedrueckt(name: str) -> bool:
    return bool(user32.GetAsyncKeyState(ABFRAGE[name]) & 0x8000)


def getippt(name: str) -> bool:
    """Seit der letzten Frage gedrückt, auch wenn die Taste schon wieder oben ist. Die Pause-Taste meldet Drücken und
    Loslassen auf vielen Tastaturen im selben Augenblick; gedrueckt() alle 20 ms verpasst sie dann."""
    return bool(user32.GetAsyncKeyState(ABFRAGE[name]) & 0x8001)


def prozess_von(hwnd) -> str:
    pid = DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, C.byref(pid))
    return prozess_von_pid(pid.value)


def prozess_von_pid(pid: int) -> str:
    return programmpfad_von_pid(pid).rsplit("\\", 1)[-1]


def programmpfad_von_pid(pid: int) -> str:
    """Der ganze Pfad der .exe; leer, wenn Windows ihn nicht verrät."""
    griff = kernel32.OpenProcess(0x1000, 0, pid)
    if not griff:
        return ""
    try:
        puffer, n = C.create_unicode_buffer(1024), DWORD(1024)
        return puffer.value if kernel32.QueryFullProcessImageNameW(griff, 0, puffer, C.byref(n)) else ""
    finally:
        kernel32.CloseHandle(griff)


def lebt(pid: int) -> bool:
    """Läuft dieses Programm noch? Windows gibt den Griff auch noch her, wenn es schon zu ist: Darum fragt er nach, ob es endete."""
    griff = kernel32.OpenProcess(0x100000, 0, pid)  # SYNCHRONIZE
    if not griff:
        return False
    try:
        return kernel32.WaitForSingleObject(griff, 0) == 0x102  # WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(griff)


def programmpfad(hwnd) -> str:
    pid = DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, C.byref(pid))
    return programmpfad_von_pid(pid.value)


def titel_von(hwnd) -> str:
    puffer = C.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, puffer, 512)
    return puffer.value


def fensterklasse(hwnd) -> str:
    puffer = C.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, puffer, 128)
    return puffer.value


def rahmen(hwnd) -> RECT:
    """Sichtbarer Rahmen ohne den unsichtbaren Rand von Windows 11."""
    r = RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, C.byref(r), C.sizeof(r)) != 0:
        user32.GetWindowRect(hwnd, C.byref(r))
    return r


def fuellt(hwnd, bereich: tuple[int, int, int, int]) -> bool:
    """Füllt dieses Fenster den ganzen Bildschirm, auch über der Taskleiste (Film, Spiel, Präsentation, F11)? Ein maximiertes Fenster behält seinen Titel und zählt nicht, der Desktop auch nicht."""
    if not hwnd or not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd) or fensterklasse(hwnd) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"):
        return False
    r = rahmen(hwnd)
    return r.left <= bereich[0] + 1 and r.top <= bereich[1] + 1 and r.right >= bereich[2] - 1 and r.bottom >= bereich[3] - 1 and user32.GetWindowLongPtrW(hwnd, -16) & 0x00C00000 != 0x00C00000  # WS_CAPTION


def wurzel(hwnd):
    return user32.GetAncestor(hwnd, 2) or hwnd


def alle_fenster(ohne_pids: set[int] = frozenset(), ohne_titel: bool = False) -> list[Fenster]:
    """Sichtbare Fenster mit Titel, vorderstes zuerst. ohne_titel: auch titellose (Popups), für das Schwärzen."""
    aus: list[Fenster] = []

    def eines(hwnd, _):
        verborgen, pid = C.c_int(0), DWORD(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, C.byref(verborgen), 4)
        user32.GetWindowThreadProcessId(hwnd, C.byref(pid))
        sichtbar = user32.IsWindowVisible(hwnd) and not verborgen.value and pid.value not in ohne_pids
        t = titel_von(hwnd) if sichtbar else ""
        if sichtbar and (t or ohne_titel) and t != "Program Manager":
            r = rahmen(hwnd)
            aus.append(Fenster(hwnd, t, prozess_von(hwnd), r.left, r.top, r.right, r.bottom, bool(user32.IsIconic(hwnd))))
        return 1
    user32.EnumWindows(ENUM(eines), 0)
    return aus


def verborgene() -> set[int]:
    """Fenster mit Titel, die es gibt, ohne dass man sie sieht: Discord, Spotify oder Steam, wenn sie nur neben der Uhr stecken. Ohne die leeren Rahmen, die Windows für Store-Apps bereithält."""
    aus: set[int] = set()

    def eines(hwnd, _):
        if not user32.IsWindowVisible(hwnd) and titel_von(hwnd) and prozess_von(hwnd).lower() != "applicationframehost.exe":
            aus.add(hwnd)
        return 1
    user32.EnumWindows(ENUM(eines), 0)
    return aus


def _explorer(hwnd, lies) -> list:
    """lies(tab) für jeden Tab dieses Explorer-Fensters (hwnd None: aller); None steht für einen, der sich nicht lesen lässt. [] wenn Windows nichts sagt."""
    try:
        import comtypes
        import comtypes.client
        try:
            comtypes.CoInitialize()
            eigen = True
        except OSError:  # der Faden ist schon anders angemeldet (RPC_E_CHANGED_MODE): geht trotzdem, dann aber nicht abmelden
            eigen = False
        try:
            fenster = comtypes.client.CreateObject("Shell.Application", dynamic=True).Windows()
            aus = []
            for i in range(fenster.Count):  # einzeln: Ein fremdes, störrisches Fenster verdirbt nicht die ganze Antwort
                try:
                    f = fenster.Item(i)
                    if f is None or hwnd is not None and int(f.HWND) != int(hwnd):
                        continue
                except Exception:
                    continue
                try:
                    aus.append(lies(f))
                except Exception:
                    aus.append(None)
            return aus
        finally:
            if eigen:
                comtypes.CoUninitialize()
    except Exception:
        return []


def explorer_pfad(hwnd) -> str:
    """Der Ordner, den dieses Explorer-Fenster gerade zeigt; '' wenn Windows es nicht sagt oder mehrere Tabs offen sind (dann gilt der Titel)."""
    pfade = {p or "" for p in _explorer(hwnd, lambda f: str(f.Document.Folder.Self.Path))}
    return next(iter(pfade)) if len(pfade) == 1 and os.path.isdir(next(iter(pfade))) else ""


def explorer_zeigen(pfad: str, unseres: int = 0, frist_s: float = 2.0, oeffne=None) -> int:
    """Bringt genau ein Explorer-Fenster mit diesem Ordner nach vorn: eines, das ihn schon zeigt, sonst das, in dem er zuletzt einen zeigte (unseres), sonst ein neues. Gibt das Fenster, 0: Es ging nicht.
    Fenster mit mehreren Tabs rührt er nicht an, ausser der gesuchte Ordner ist dort vorn (das sagt ihr Titel). NOCH NIE UNTER WINDOWS GELAUFEN."""
    gleich = lambda a, b: os.path.normcase(os.path.normpath(a)) == os.path.normcase(os.path.normpath(b))  # noqa: E731

    def alle() -> list[tuple[int, str]]:
        return [x for x in _explorer(None, lambda f: (int(f.HWND), str(f.Document.Folder.Self.Path))) if x]

    def zeigt(fenster) -> int:
        einzeln = [h for h, _ in fenster]
        name = os.path.basename(os.path.normpath(pfad)).lower()
        return next((h for h, p in fenster if gleich(p, pfad) and (einzeln.count(h) == 1 or name and titel_von(h).lower().startswith(name))), 0)
    da = alle()
    if not (hwnd := zeigt(da)):
        if unseres and [h for h, _ in da].count(unseres) == 1:
            _explorer(unseres, lambda f: f.Navigate2(pfad))
        else:
            (oeffne or os.startfile)(pfad)  # noqa: S606, ein Ordner, den dateien.py eben geprüft hat
        ende = time.monotonic() + frist_s
        while not (hwnd := zeigt(alle())) and time.monotonic() < ende:
            time.sleep(0.1)
    if hwnd:
        nach_vorn(hwnd)
    return hwnd


def datei_oeffnen(pfad: str) -> bool:
    """Mit dem Programm, das Windows für diese Endung kennt. Nur für Textdateien, die dateien.py eben selbst geschrieben und geprüft hat (dateien.SCHREIBT). NOCH NIE UNTER WINDOWS GELAUFEN."""
    os.startfile(pfad)  # noqa: S606
    return True


def vollbild() -> bool:
    """Läuft ein Spiel, ein Film oder eine Präsentation im Vollbild? Dann geht nichts davor auf."""
    z = C.c_int(0)
    return shell32.SHQueryUserNotificationState(C.byref(z)) == 0 and z.value in (2, 3, 4)  # QUNS_BUSY, RUNNING_D3D_FULL_SCREEN, PRESENTATION_MODE


def explorer_auswahl(hwnd) -> tuple[str, ...]:
    """Die ganzen Pfade von allem, was in diesem Explorer-Fenster gewählt ist; () wenn Windows es nicht sicher sagt. Bei mehreren Tabs ist unklar,
    welcher vorn ist."""
    def gewaehlt(f) -> tuple[str, ...]:
        liste = f.Document.SelectedItems()
        return tuple(str(liste.Item(i).Path) for i in range(liste.Count))
    tabs = _explorer(hwnd, gewaehlt)
    return tabs[0] or () if len(tabs) == 1 else ()


def wach_halten(an: bool) -> bool:
    """Langer Auftrag: Bildschirm und PC schlafen solange nicht ein. Gilt für den Faden, der es ruft; danach gilt wieder Ihre Einstellung.
    Gegen einen zugeklappten Deckel hilft es nicht. Gibt, ob Windows es angenommen hat."""
    try:
        return bool(kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 | 0x00000002 if an else 0)))  # ES_CONTINUOUS, SYSTEM und DISPLAY_REQUIRED
    except Exception:
        return False


class _FadenInfo(C.Structure):  # GUITHREADINFO
    _fields_ = [("cbSize", DWORD), ("flags", DWORD), *((n, C.c_void_p) for n in ("aktiv", "fokus", "fang", "menue", "zieht", "caret")), ("ort", RECT)]


def im_menue() -> bool:
    """Ist im vorderen Fenster gerade die Menüleiste oder das Fenstermenü dran? Dann schluckt es jeden Buchstaben, auch wenn man vom Menü nichts sieht (Konsole)."""
    try:
        i = _FadenInfo(cbSize=C.sizeof(_FadenInfo))
        return bool(user32.GetGUIThreadInfo(0, C.byref(i))) and bool(i.flags & 0x1C)  # GUI_INMENUMODE, GUI_SYSTEMMENUMODE, GUI_POPUPMENUMODE
    except (AttributeError, OSError, ValueError):
        return False


def zieht_fenster() -> bool:
    """Hält der Nutzer gerade irgendein Fenster an seiner Titelleiste oder am Rand? Dann baut die Bühne nichts an sich um (buehne.py)."""
    try:
        i = _FadenInfo(cbSize=C.sizeof(_FadenInfo))
        return bool(user32.GetGUIThreadInfo(0, C.byref(i))) and bool(i.flags & 0x02)  # GUI_INMOVESIZE
    except (AttributeError, OSError, ValueError):
        return False


def textcursor() -> tuple[int, int, int, int] | None:
    """Wo der Textcursor des vorderen Fensters steht, in echten Pixeln. None: Dieses Programm sagt es Windows nicht (Browser, VS Code)."""
    try:
        i = _FadenInfo(cbSize=C.sizeof(_FadenInfo))
        if not user32.GetGUIThreadInfo(0, C.byref(i)) or not i.caret or i.ort.bottom <= i.ort.top:
            return None
        ecken = []
        for x, y in ((i.ort.left, i.ort.top), (i.ort.right, i.ort.bottom)):
            p = POINT(x, y)
            if not user32.ClientToScreen(H(i.caret), C.byref(p)):
                return None
            ecken += [p.x, p.y]
        return tuple(ecken)
    except (AttributeError, OSError, ValueError, NameError):
        return None


def menue_zu() -> bool:
    """Schliesst ein Menü, in dem das vordere Fenster gerade steckt. True, wenn eines offen war. Sonst drückt er nichts."""
    if not im_menue():
        return False
    _sende([_taste(27), _taste(27, hoch=True)])
    time.sleep(0.05)
    return True


def nach_vorn(hwnd) -> bool:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if user32.GetForegroundWindow() == hwnd:
        return True
    # Windows lässt nur das Programm nach vorn, das die Eingabe hat. Darum kurz an dessen Eingabe anhängen.
    vorn = user32.GetForegroundWindow()
    fremd = user32.GetWindowThreadProcessId(vorn, None) if vorn else 0
    eigen = kernel32.GetCurrentThreadId()
    angehaengt = bool(fremd and fremd != eigen and user32.AttachThreadInput(eigen, fremd, 1))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if angehaengt:
            user32.AttachThreadInput(eigen, fremd, 0)
    time.sleep(0.05)
    if user32.GetForegroundWindow() == hwnd:
        return True
    # Rückfall: Alt kurz tippen. Kann in alten Programmen die Menüleiste aktivieren, darum nur im Notfall, und danach geht sie wieder zu.
    _sende([_taste(18), _taste(18, hoch=True)])
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.05)
    if user32.GetForegroundWindow() != hwnd:
        return False
    menue_zu()
    return True


def schliesse(hwnd) -> None:
    """Wie das X oben rechts: das Programm darf noch nach dem Speichern fragen."""
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def platziere(hwnd, platz: str) -> bool:
    if platz == "minimiert":
        return bool(user32.ShowWindow(hwnd, 6)) or True
    vorn = nach_vorn(hwnd)
    if platz == "maximiert":
        user32.ShowWindow(hwnd, 3)
    elif platz == "wiederherstellen":
        user32.ShowWindow(hwnd, 9)
    elif platz != "vorn":
        user32.ShowWindow(hwnd, 9)
        info = MONITORINFO(cbSize=C.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), C.byref(info))
        a = info.rcWork
        return _sichtbar_setzen(hwnd, *platz_rechteck(platz, (a.left, a.top, a.right, a.bottom)), 0x0014)
    return vorn


def _sichtbar_setzen(hwnd, x: int, y: int, b: int, h: int, flaggen: int, oben=None) -> bool:
    """Setzt den SICHTBAREN Rahmen auf (x, y, b, h) in echten Pixeln: Windows 11 hat einen unsichtbaren Rand um jedes Fenster."""
    aussen, innen = RECT(), rahmen(hwnd)
    user32.GetWindowRect(hwnd, C.byref(aussen))
    l, o, r, u = innen.left - aussen.left, innen.top - aussen.top, aussen.right - innen.right, aussen.bottom - innen.bottom
    if not (0 <= l < 40 and 0 <= o < 40 and 0 <= r < 40 and 0 <= u < 40):
        l = o = r = u = 0  # Rahmen nicht lesbar: lieber ohne Ausgleich
    return bool(user32.SetWindowPos(hwnd, oben, x - l, y - o, b + l + r, h + o + u, flaggen))


def auf_monitor(hwnd, arbeit: tuple[int, int, int, int]) -> bool:
    """Legt ein Fenster auf eine andere Arbeitsfläche (links, oben, rechts, unten; echte Pixel): Maximiertes bleibt maximiert,
    sonst gleiche Grösse (höchstens die Fläche), mittig, ohne den Fokus zu nehmen (Arbeitsbildschirm, [augen] bildschirm)."""
    from .ordnen import ziel_auf_schirm
    maximiert = bool(user32.IsZoomed(hwnd))
    if maximiert or user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE: ein maximiertes Fenster lässt sich sonst nicht verschieben
    r = rahmen(hwnd)
    ok = _sichtbar_setzen(hwnd, *ziel_auf_schirm((r.left, r.top, r.right, r.bottom), arbeit), 0x0014)  # NOZORDER, NOACTIVATE
    if maximiert:
        user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE, jetzt auf dem neuen Bildschirm
    return ok


def skala_vorn() -> float:
    """Wie gross Windows im vorderen Fenster alles zeichnet: 1.5 heisst 150 Prozent."""
    dpi = getattr(user32, "GetDpiForWindow", None)
    return ((dpi(user32.GetForegroundWindow()) if dpi is not None else 0) or 96) / 96


def monitore() -> list[dict]:
    """Alle Bildschirme in der Reihenfolge von Windows (wie bei den Bildschirmfotos): Bereich und Arbeitsfläche ohne Taskleiste,
    in echten Pixeln."""
    aus: list[dict] = []

    def einer(griff, _dc, _rect, _daten):
        info = MONITORINFO(cbSize=C.sizeof(MONITORINFO))
        if user32.GetMonitorInfoW(griff, C.byref(info)):
            m, a = info.rcMonitor, info.rcWork
            aus.append({"bereich": (m.left, m.top, m.right, m.bottom), "arbeit": (a.left, a.top, a.right, a.bottom)})
        return 1
    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(einer), 0)
    return aus


def setze_rechteck(hwnd, x: int, y: int, b: int, h: int, nach_oben: bool = True) -> tuple[int, int, int, int]:
    """Fenster auf (x, y, b, h) in echten Pixeln (sichtbarer Rahmen). Maximiertes oder minimiertes Fenster wird vorher normal.
    nach_oben: in der Reihenfolge nach oben, ohne den Fokus zu nehmen. Gibt zurück, wo es danach wirklich steht (fürs Protokoll)."""
    if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    flaggen = 0x0010 | (0 if nach_oben else 0x0004)  # SWP_NOACTIVATE, sonst auch SWP_NOZORDER
    if not _sichtbar_setzen(hwnd, x, y, b, h, flaggen, H(0) if nach_oben else None):  # H(0) = HWND_TOP
        raise OSError("Windows hat das Fenster nicht bewegt")
    r = rahmen(hwnd)
    if max(abs(r.left - x), abs(r.top - y), abs(r.right - r.left - b), abs(r.bottom - r.top - h)) > 8:
        # Auf einen Monitor mit anderer Skalierung verschoben, passt das Programm seine Grösse an: einmal nachsetzen
        _sichtbar_setzen(hwnd, x, y, b, h, flaggen | 0x0004)
        r = rahmen(hwnd)
    return r.left, r.top, r.right - r.left, r.bottom - r.top


# -- Eingaben ---------------------------------------------------------------------------------------------------------
def _scan(vk: int) -> int:
    return user32.MapVirtualKeyW(vk, 0) if IST_WINDOWS else 0  # manche Programme brauchen den Scancode


def _taste(vk: int, hoch: bool = False) -> INPUT:
    return INPUT(1, _U(ki=KEYBDINPUT(vk, _scan(vk), (2 if hoch else 0) | (1 if vk in ERWEITERT else 0), 0, 0)))


def _zeichen(einheit: int, hoch: bool = False) -> INPUT:
    return INPUT(1, _U(ki=KEYBDINPUT(0, einheit, 4 | (2 if hoch else 0), 0, 0)))


def _maus(flaggen: int, dx: int = 0, dy: int = 0, daten: int = 0) -> INPUT:
    return INPUT(0, _U(mi=MOUSEINPUT(dx, dy, daten & 0xFFFFFFFF, flaggen, 0, 0)))


class LASTINPUTINFO(C.Structure):
    _fields_ = [("cbSize", DWORD), ("dwTime", DWORD)]


def letzte_eingabe() -> int | None:
    """Wann Windows zuletzt eine Eingabe sah, von wem auch immer (Millisekunden seit dem Start). Setzt ein Programm oder Windows selbst den Zeiger, zählt das nicht dazu.
    None: Windows sagt es nicht."""
    try:
        info = LASTINPUTINFO(C.sizeof(LASTINPUTINFO), 0)
        return info.dwTime if user32.GetLastInputInfo(C.byref(info)) else None
    except Exception:  # hier gibt es das nicht (Linux, Attrappe)
        return None


_eigene_eingabe: int | None = None  # dieselbe Uhr: seine letzte eigene
EIGENE_MS = 60  # so viel später meldet Windows eine eigene Eingabe vielleicht noch als letzte
_sendet = 0  # so viele Fäden sind gerade in SendInput: Windows zählt die Eingabe schon, und _eigene_eingabe weiss es erst danach
_zaehlt = threading.Lock()


def _sende(liste: list[INPUT]) -> None:
    global _eigene_eingabe, _sendet
    feld = (INPUT * len(liste))(*liste)
    with _zaehlt:
        _sendet += 1
    try:
        if user32.SendInput(len(liste), feld, C.sizeof(INPUT)) != len(liste):
            raise OSError("Windows hat die Eingabe nicht angenommen (läuft das Fenster als Administrator?)")
        _eigene_eingabe = letzte_eingabe()
    finally:
        with _zaehlt:
            _sendet -= 1


def zeichen_folge(text: str) -> list[INPUT]:
    """Text als Tastendrücke. Zeilenumbruch und Tab als echte Tasten, der Rest als Unicode."""
    aus = []
    for z in text.replace("\r\n", "\n").replace("\r", "\n"):
        if z in "\n\t":
            vk = 13 if z == "\n" else 9
            aus += [_taste(vk), _taste(vk, True)]
        else:
            roh = z.encode("utf-16-le")
            for i in range(0, len(roh), 2):
                e = int.from_bytes(roh[i:i + 2], "little")
                aus += [_zeichen(e), _zeichen(e, True)]
    return aus


# -- Tippen in der klassischen Konsole (conhost.exe) ---------------------------------------------------------------------------------
# "Prüf dich" auf dem PC des Nutzers (Windows 11, Build 26300, 23.12.2026): Im eigenen Konsolenfenster kam «Get-Date» nicht an, ein einzelnes Zeichen auch nicht, eine echte Taste schon. Ein Zeichen schickt
# SendInput ohne Taste (KEYEVENTF_UNICODE); Windows macht daraus die Taste VK_PACKET, und erst das Programm macht daraus wieder ein Zeichen. Alle anderen Fenster tun das, diese Konsole offenbar
# nicht. Darum tippt er dort wie eine Hand: mit den Tasten der eingestellten Belegung. Gibt es ein Zeichen darauf nicht, geht der ganze Text als fertige Zeichen an das Fenster (WM_CHAR), so
# wie Windows sie der Konsole auch nach einer echten Taste schickt. Nie gemischt: Nachrichten überholen Tasten
KONSOLE = "ConsoleWindowClass"
WM_CHAR = 0x0102
UMSCHALT, STRG, ALT, FEST, LEER = 16, 17, 18, 20, 32


def klassische_konsole(hwnd) -> bool:
    """Das alte Konsolenfenster, nicht das Windows Terminal."""
    return bool(hwnd) and fensterklasse(hwnd) == KONSOLE


def belegung(hwnd) -> int:
    """Die Tastaturbelegung, die in diesem Fenster gilt. Ein Konsolenfenster nennt manchmal keine: dann die eigene, das ist die gewöhnliche des Nutzers."""
    return user32.GetKeyboardLayout(user32.GetWindowThreadProcessId(hwnd, None)) or user32.GetKeyboardLayout(0)


def tasten_folge(text: str, layout) -> list[list[INPUT]] | None:
    """Text als echte Tasten, je Zeichen eine Gruppe. None: Eines davon gibt es auf dieser Tastatur nicht, oder die Feststelltaste ist an (dann käme alles verkehrt)."""
    if user32.GetKeyState(FEST) & 1:
        return None
    aus = []
    for z in text.replace("\r\n", "\n").replace("\r", "\n"):
        if z in "\n\t":
            vk = 13 if z == "\n" else 9
            aus.append([_taste(vk), _taste(vk, True)])
            continue
        if ord(z) > 0xFFFF or (r := user32.VkKeyScanExW(z, layout)) == -1 or (r >> 8) & 0xF8:
            return None
        vk, dazu = r & 0xFF, [c for bit, c in ((1, UMSCHALT), (2, STRG), (4, ALT)) if (r >> 8) & bit]  # @ auf der Schweizer Tastatur ist AltGr+2, also Strg und Alt
        unten, puffer = (C.c_ubyte * 256)(), C.create_unicode_buffer(8)
        for c in (*dazu, vk):
            unten[c] = 0x80
        n = user32.ToUnicodeEx(vk, _scan(vk), unten, puffer, 8, 4, layout)  # 4: ohne die Tastatur zu verstellen. Unter 0: eine tote Taste (^, `, ~), die auf das nächste Zeichen wartet
        if puffer.value[:1] != z or n > 1:
            return None
        aus.append([_taste(c) for c in dazu] + [_taste(vk), _taste(vk, True)] + [_taste(c, True) for c in reversed(dazu)] + ([_taste(LEER), _taste(LEER, True)] if n < 0 else []))
    return aus


def sende_zeichen(hwnd, text: str) -> None:
    """Fertige Zeichen an ein Konsolenfenster, ohne Tastatur."""
    roh = text.replace("\r\n", "\n").replace("\n", "\r").encode("utf-16-le")
    for i in range(0, len(roh), 2):
        if not user32.PostMessageW(hwnd, WM_CHAR, int.from_bytes(roh[i:i + 2], "little"), 1):
            raise OSError("Windows hat die Eingabe nicht angenommen (läuft das Fenster als Administrator?)")


def maus_absolut(x: int, y: int, flaeche: tuple[int, int, int, int]) -> tuple[int, int]:
    """Echte Pixel zu 0..65535 über alle Monitore (links, oben, breite, hoehe)."""
    l, o, b, h = flaeche
    return ((x - l) * 65536 + 32768) // b, ((y - o) * 65536 + 32768) // h


class Hand:
    """Bewegt Maus und Tastatur. `verboten` sind die eigenen Tasten des Nutzers. Wem die Maus gehört: Bewegt der Nutzer sie, während Morph klickt, zieht oder tippt (ab maus_merken
    oder der eigenen Bewegung bis loslassen), ist das `uebernommen`, und er lässt sofort los. Dazwischen zählt nur `bewegt_vor`: Dann wartet er auf Ruhe.

    Was keine Hand ist, hält nichts an (24.12.2026: "Ich habe nicht mal die Maus bewegt"):
    - ein Stoss an den Tisch oder ein langsames Wandern: 24 Pixel sind bei einer feinen Maus nicht einmal ein halber Millimeter. Erst GRIFF Pixel binnen GRIFF_S sind eine Hand,
      sonst wandert die gemerkte Stelle mit.
    - ein Programm oder Windows, das den Zeiger setzt (Dialog, Spiel, Bildschirmwechsel): Da sah Windows keine Eingabe.
    - eine Bewegung, die ein anderer Faden von Morph gerade selbst macht, und eine Stelle, die Windows im Augenblick nicht nennt (Abfrage der Rechte, Sperrbildschirm).
    Nur unmittelbar bevor er selbst bewegt, gilt die feine Grenze: Er reisst sie nie aus einer Hand, die eben zugreift. Alles davon geht an `melde`, mit Weite, Zeit und Tempo."""
    ZITTERN = 4  # Pixel, die eine liegende Maus von selbst wandert
    GRIFF, GRIFF_S = 80, 1.0

    def __init__(self, sprechen: str, stopp: str, duldung: int = 24, sprechtaste=None):
        self.sprechen, self.duldung = sprechen, duldung
        self.sprechtaste = sprechtaste or (lambda: gedrueckt(sprechen))
        # Die Tasten des Nutzers. rctrl und pause kann er ohnehin nicht senden (nicht in VK); eine F-Taste als Sprechtaste schon.
        self.verboten = {ABFRAGE[sprechen], ABFRAGE[stopp]}
        self.zuletzt: tuple[int, int] | None = None
        self._genommen = False  # mitten in seiner Bewegung griff der Nutzer zu; gilt bis loslassen
        self._gesehen: tuple[int, int] | None = None  # wo die Maus beim letzten Blick stand
        self._bewegt = -1e9  # wann der Nutzer sie zuletzt bewegt hat
        self._eigene = threading.RLock()  # gehalten, solange er sie selbst bewegt: Das ist nie der Nutzer
        self._ort = (0, 0)  # was Windows zuletzt nannte
        self._seit = self._weg_seit = 0.0  # wann er die Stelle merkte; seit wann sie ein Stück daneben steht
        self._tick: int | None = None  # letzte Eingabe, als er sie merkte
        self._tat = -1e9  # wann der Nutzer zuletzt klickte, rollte oder tippte
        self._eingabe: tuple[int | None, float] = (None, -1e9)  # die letzte Eingabe, die nicht von ihm selbst kam, und wann er sie sah
        self.melde = lambda **was: None  # vom Hauptprogramm: ins Protokoll

    def blick(self) -> None:
        """Alle paar Millisekunden aus der Tastenschleife: Hat der Nutzer die Maus bewegt? Hält nie auf."""
        if not self._eigene.acquire(blocking=False):
            return
        try:
            ort, jetzt, tick, alt = self.cursor(), time.monotonic(), letzte_eingabe(), self._eingabe[0]
            fremd = tick is None or alt is not None and tick != alt and not _sendet and not (_eigene_eingabe is not None and tick <= _eigene_eingabe + EIGENE_MS)  # None: Windows sagt es nicht, dann ist jede Bewegung eine Hand
            if tick is not None:
                self._eingabe = tick, jetzt if fremd else self._eingabe[1]
            if self._gesehen is None:
                self._gesehen = ort
            elif max(abs(ort[0] - self._gesehen[0]), abs(ort[1] - self._gesehen[1])) > self.ZITTERN:
                self._gesehen, self._bewegt = ort, jetzt if fremd else self._bewegt
            elif fremd and tick is not None and ort == self._gesehen:
                self._tat = jetzt  # eine Eingabe, und die Maus steht: ein Klick, das Rad oder eine Taste
            self.uebernommen()  # führt die gemerkte Stelle nach, solange sie nur wandert
        finally:
            self._eigene.release()

    def bewegt_vor(self) -> float:
        """Vor wie vielen Sekunden der Nutzer die Maus zuletzt bewegt hat."""
        self.blick()
        return time.monotonic() - self._bewegt

    def benutzt_vor(self) -> float:
        """Vor wie vielen Sekunden der Nutzer zuletzt selbst etwas tat: die Maus bewegt, geklickt, gerollt oder getippt. Wie oft oder was, erfährt niemand."""
        return min(self.bewegt_vor(), time.monotonic() - self._eingabe[1])

    def tat_vor(self) -> float:
        """Vor wie vielen Sekunden er zuletzt klickte, rollte oder tippte: Danach sieht es vielleicht anders aus, nach blossem Bewegen nicht."""
        self.blick()
        return time.monotonic() - self._tat

    def cursor(self) -> tuple[int, int]:
        p = POINT()
        if user32.GetCursorPos(C.byref(p)) != 0:  # 0: gerade nicht zu haben. Das leere (0, 0) sähe sonst aus wie ein weiter Griff
            self._ort = p.x, p.y
        return self._ort

    def loslassen(self) -> None:
        """Vor einem Auftrag und nach jeder Handlung: Die Maus gehört wieder dem Nutzer, und wo sie steht, zählt nicht mehr."""
        self.zuletzt, self._genommen = None, False

    def maus_merken(self) -> None:
        """Vor einem Countdown und unmittelbar vor jedem Klick und Tippen: Bewegt der Nutzer die Maus ab jetzt, gehört sie ihm.
        Sonst zählte eine Bewegung erst, nachdem der Dirigent die Maus selbst einmal bewegt hat."""
        if self.zuletzt is None:
            self._merke(self.cursor())

    def _merke(self, ort: tuple[int, int]) -> None:
        self.zuletzt, self._seit, self._weg_seit, self._tick = ort, time.monotonic(), 0.0, letzte_eingabe()

    def uebernommen(self) -> bool:
        """Ab der ersten eigenen Bewegung oder ab maus_merken, bis loslassen: Hat der Nutzer sie genommen?"""
        if self._genommen:
            return True
        if self.zuletzt is None or not self._eigene.acquire(blocking=False):  # bewegt sie gerade ein anderer Faden von ihm, sieht der selbst nach
            return False
        try:
            return self._gegriffen(self.GRIFF, "in der Handlung")
        finally:
            self._eigene.release()

    def _gegriffen(self, grenze: int, wobei: str) -> bool:
        stelle, ort, jetzt = self.zuletzt, self.cursor(), time.monotonic()
        if stelle is None:
            return False
        weit = max(abs(ort[0] - stelle[0]), abs(ort[1] - stelle[1]))
        if weit <= self.duldung:
            self._weg_seit = 0.0
            return False
        tick, eigene = letzte_eingabe(), max((t for t in (self._tick, _eigene_eingabe) if t is not None), default=None)
        keine_eingabe = tick is not None and eigene is not None and tick <= eigene
        self._weg_seit = self._weg_seit or jetzt
        if not keine_eingabe and weit <= grenze and jetzt - self._weg_seit < self.GRIFF_S:
            return False  # noch unklar: Eine Hand ist gleich weiter, ein Stoss steht wieder still
        hand = not keine_eingabe and weit > grenze
        dauer = max(jetzt - self._seit, 0.0)
        self.melde(art="hand" if hand else "programm" if keine_eingabe else "gewandert", weit=weit, von=list(stelle), nach=list(ort), seit_merken_s=round(dauer, 2),
                   px_s=round(weit / max(jetzt - max(self._seit, self._weg_seit), 0.02)), ruht_s=round(jetzt - self._bewegt, 2) if self._bewegt > 0 else None,
                   eingabe=None if tick is None else not keine_eingabe, wobei=wobei)
        if hand:
            self._genommen = True
            return True
        self._merke(ort)
        return False

    def bereit(self) -> None:
        """Wartet, bis der Nutzer die Sprechtaste loslässt: sonst würde aus jedem Buchstaben ein Strg-Kürzel."""
        ende = time.monotonic() + 25
        while self.sprechtaste():
            if time.monotonic() > ende:
                raise OSError("Die Sprechtaste ist noch gedrückt")
            time.sleep(0.02)

    def bewege(self, x: int, y: int) -> None:
        with self._eigene:
            if self._genommen or self._gegriffen(self.duldung, "vor der Bewegung"):  # er griff im letzten Augenblick zu: nicht aus der Hand nehmen
                self._genommen = True
                raise OSError("Der Nutzer bewegt die Maus")
            try:
                self._bewege(x, y)
            finally:
                self._gesehen = self.cursor()

    def schiebe(self, dx: int, dy: int) -> None:
        """Ein Stück weit, von dort, wo die Maus steht: für Spiele, die sie festhalten und nur die Bewegung lesen. Wo sie danach steht, war er."""
        with self._eigene:
            if self._genommen or self._gegriffen(self.duldung, "vor der Bewegung"):
                self._genommen = True
                raise OSError("Der Nutzer bewegt die Maus")
            _sende([_maus(0x0001, dx, dy)])
            self._gesehen = self.cursor()
            self._merke(self._gesehen)

    def _bewege(self, x: int, y: int) -> None:
        fl = tuple(user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        dx, dy = maus_absolut(x, y, fl)
        _sende([_maus(0x0001 | 0x8000 | 0x4000, dx, dy)])
        time.sleep(0.01)
        cx, cy = self.cursor()
        if abs(cx - x) > 2 or abs(cy - y) > 2:  # bei Monitoren mit verschiedener Skalierung landet er manchmal daneben
            user32.SetCursorPos(x, y)
            time.sleep(0.01)
            cx, cy = self.cursor()
        if abs(cx - x) > 2 or abs(cy - y) > 2:
            time.sleep(0.03)
            self._merke((cx, cy))
            self._genommen = self._genommen or self.cursor() != (cx, cy)  # wandert sie weiter, ist es der Nutzer, sonst Windows
            raise OSError(f"Maus landete bei {cx},{cy} statt {x},{y}")
        self._merke((cx, cy))

    def klick(self, x: int, y: int, art: str, tasten: str = "") -> None:
        ab, auf = {"right_click": (0x0008, 0x0010), "middle_click": (0x0020, 0x0040)}.get(art, (0x0002, 0x0004))
        mal = {"double_click": 2, "triple_click": 3}.get(art, 1)
        halten = [c for folge in (zerlege(tasten, self.verboten) if tasten.strip() else []) for c in folge]
        if any(c not in MODIFIKATOREN for c in halten):
            raise TastenFehler("Beim Klicken gehen nur shift, ctrl, alt und super als Zusatz")
        self.bewege(x, y)
        _sende([_taste(c) for c in halten] + [_maus(f) for _ in range(mal) for f in (ab, auf)] + [_taste(c, True) for c in reversed(halten)])

    def klick_flink(self, x: int, y: int) -> None:
        """Für Reflexe (reflexe.py): ein Linksklick ohne Pause. SetCursorPos wirkt sofort, und erst wenn die Maus wirklich dort steht, drückt er. Landet sie daneben, geht es den gewöhnlichen, langsameren Weg."""
        with self._eigene:
            if self._genommen or self._gegriffen(self.duldung, "vor der Bewegung"):
                self._genommen = True
                raise OSError("Der Nutzer bewegt die Maus")
            for _ in range(2):  # zwischen Bildschirmen mit verschiedener Skalierung stimmt oft erst das zweite Mal
                user32.SetCursorPos(x, y)
                cx, cy = self.cursor()
                self._merke((cx, cy))  # auch daneben war es er selbst: Sonst hielte er die Stelle gleich für die Hand des Nutzers
                self._gesehen = (cx, cy)
                if abs(cx - x) <= self.ZITTERN and abs(cy - y) <= self.ZITTERN:  # liegt die Hand des Nutzers auf der Maus, wandert sie; so weit herum ist dieselbe glatte Fläche (reflexe.GLATT_PX)
                    _sende([_maus(0x0002), _maus(0x0004)])
                    return
            self.klick(x, y, "left_click")

    def ziehe(self, x0: int, y0: int, x1: int, y1: int) -> None:
        """Greift der Nutzer mitten im Ziehen zu, bricht er es mit Escape ab, bevor er loslässt: Sonst fiele die Datei dorthin, wo die Maus gerade ist."""
        self.bewege(x0, y0)
        _sende([_maus(0x0002)])
        weg_x = weg_y = 0  # zusammengezählt: Jeder Schritt holt die Maus zurück, eine langsame Hand fiele sonst nie auf
        try:
            for i in range(1, 13):
                self.bewege(x0 + (x1 - x0) * i // 12, y0 + (y1 - y0) * i // 12)
                time.sleep(0.01)
                x, y = self.cursor()
                soll = self.zuletzt or (x, y)  # None: Ein anderer Faden gab die Maus eben frei (Stopp), das ist keine Bewegung
                weg_x, weg_y = weg_x + x - soll[0], weg_y + y - soll[1]
                if max(abs(weg_x), abs(weg_y)) > self.ZITTERN:
                    self._genommen = True
                    self.melde(art="hand", weit=max(abs(weg_x), abs(weg_y)), von=list(soll), nach=[x, y], wobei="beim Ziehen")
                    raise OSError("Beim Ziehen bewegte der Nutzer die Maus, abgebrochen")
        except OSError:
            _sende([_taste(27), _taste(27, True)])
            time.sleep(0.02)  # das Programm muss Escape sehen, solange die Taste der Maus noch unten ist
            raise
        finally:
            _sende([_maus(0x0004)])

    def rolle(self, x: int, y: int, richtung: str, menge: int) -> None:
        self.bewege(x, y)
        flagge = 0x0800 if richtung in ("up", "down") else 0x1000
        schritt = 120 if richtung in ("up", "right") else -120
        _sende([_maus(flagge, daten=schritt)] * menge)

    def tippe(self, text: str, halt) -> None:
        if klassische_konsole(vorn := user32.GetForegroundWindow()):
            return self._in_konsole(vorn, text, halt)
        folge = zeichen_folge(text)
        for i in range(0, len(folge), 40):
            halt()
            _sende(folge[i:i + 40])
            time.sleep(0.004)

    def _in_konsole(self, hwnd, text: str, halt) -> None:
        """Angehalten wird nur zwischen zwei Zeichen: Sonst bliebe die Umschalttaste unten."""
        gruppen, stueck = tasten_folge(text, belegung(hwnd)), []
        if gruppen is None:
            for i in range(0, len(text), 20):
                halt()
                sende_zeichen(hwnd, text[i:i + 20])
                time.sleep(0.004)
            return
        for n, g in enumerate(gruppen, 1):
            stueck += g
            if len(stueck) >= 40 or n == len(gruppen):
                halt()
                _sende(stueck)
                stueck = []
                time.sleep(0.004)

    def taste(self, kombi: str, mal: int = 1) -> None:
        folgen = zerlege(kombi, self.verboten)
        for _ in range(mal):
            for codes in folgen:
                _sende([_taste(c) for c in codes] + [_taste(c, True) for c in reversed(codes)])
                time.sleep(0.01)

    def druecke(self, kombi: str) -> None:
        """Für Reflexe (reflexe.py): nur hinunter. Wer das ruft, lässt sie auch wieder los (lass), was immer geschieht."""
        _sende([_taste(c) for folge in zerlege(kombi, self.verboten) for c in folge])

    def lass(self, kombi: str) -> None:
        _sende([_taste(c, True) for folge in zerlege(kombi, self.verboten) for c in reversed(folge)])

    def halte(self, kombi: str, sekunden: float, halt=lambda: None) -> None:
        codes = [c for folge in zerlege(kombi, self.verboten) for c in folge]
        _sende([_taste(c) for c in codes])
        try:
            ende = time.monotonic() + sekunden
            while time.monotonic() < ende:
                halt()  # Notstopp lässt die Taste sofort los
                time.sleep(0.05)
        finally:
            _sende([_taste(c, True) for c in reversed(codes)])
