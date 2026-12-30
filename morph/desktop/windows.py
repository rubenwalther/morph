"""Windows: windows, mouse, keyboard. Only ctypes, no hooks.

Why no hooks: a mouse hook in Python slows the mouse down in the whole system. Instead only three
keys are polled (talk, stop, Esc), and that the user has taken over is seen from the pointer no
longer being where Morph put it. (The one exception is MousePath, only while the talk key is held.)
Morph itself can never press the talk key (see Hand.forbidden). `uv run morph pruefen` tests each
step on its own.
"""

from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Iterable, Set
from dataclasses import dataclass
from typing import Any

ON_WINDOWS = sys.platform == "win32"

# the names Windows uses in its own documentation
LONG = ctypes.c_int32
PTR = ctypes.c_size_t
WORD = ctypes.c_uint16
DWORD = ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", LONG),
        ("dy", LONG),
        ("mouseData", DWORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", WORD),
        ("wScan", WORD),
        ("dwFlags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", PTR),
    ]


class _U(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", DWORD), ("u", _U)]


class RECT(ctypes.Structure):
    _fields_ = [("left", LONG), ("top", LONG), ("right", LONG), ("bottom", LONG)]


class POINT(ctypes.Structure):
    _fields_ = [("x", LONG), ("y", LONG)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", POINT),
        ("mouseData", DWORD),
        ("flags", DWORD),
        ("time", DWORD),
        ("dwExtraInfo", PTR),
    ]


class MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", DWORD),
        ("pt", POINT),
        ("lPrivate", DWORD),
    ]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", DWORD)]


assert ctypes.sizeof(INPUT) == (40 if ctypes.sizeof(ctypes.c_void_p) == 8 else 28), (
    "INPUT hat die falsche Grösse"
)

VK = {
    "backspace": 8,
    "tab": 9,
    "enter": 13,
    "return": 13,
    "kp_enter": 13,
    "shift": 16,
    "ctrl": 17,
    "control": 17,
    "strg": 17,
    "alt": 18,
    "capslock": 20,
    "caps_lock": 20,
    "escape": 27,
    "esc": 27,
    "space": 32,
    "pageup": 33,
    "page_up": 33,
    "prior": 33,
    "pagedown": 34,
    "page_down": 34,
    "next": 34,
    "end": 35,
    "home": 36,
    "left": 37,
    "up": 38,
    "right": 39,
    "down": 40,
    "printscreen": 44,
    "print": 44,
    "insert": 45,
    "delete": 46,
    "del": 46,
    "entf": 46,
    "super": 91,
    "win": 91,
    "windows": 91,
    "cmd": 91,
    "meta": 91,
    "super_l": 91,
    "menu": 93,
    "plus": 0x6B,
    "kp_add": 0x6B,
    "minus": 0x6D,
    "kp_subtract": 0x6D,
    "comma": 0xBC,
    "period": 0xBE,
    "volumemute": 173,
    "volumedown": 174,
    "volumeup": 175,
    "playpause": 179,
    "medianext": 176,
    "pause": 19,
    "numlock": 0x90,
    "num_lock": 0x90,
    "scrolllock": 0x91,
    "scroll_lock": 0x91,
    "kp_multiply": 0x6A,
    "kp_divide": 0x6F,
    "kp_decimal": 0x6E,
    **{f"kp_{i}": 0x60 + i for i in range(10)},
    **{f"f{i}": 111 + i for i in range(1, 25)},
    **{str(i): 48 + i for i in range(10)},
    **{chr(97 + i): 65 + i for i in range(26)},
}
POLL_CODES = {
    "rctrl": 0xA3,
    "lctrl": 0xA2,
    "ralt": 0xA5,
    "rshift": 0xA1,
    "insert": 0x2D,
    "pause": 19,
    "scrolllock": 145,
    "capslock": 20,
    "esc": 27,
    **{f"f{i}": 111 + i for i in range(1, 25)},
}
# Suitable as the talk key: nothing that Claude can press itself (lctrl, lshift) or that switches
# something (capslock).
TALK_KEYS = (
    "rshift",
    "rctrl",
    "ralt",
    "insert",
    "scrolllock",
    "pause",
    *(f"f{i}" for i in range(1, 25)),
)
# these are also held while typing: capital letters, shortcuts, "@"
ALSO_FOR_TYPING = ("rshift", "rctrl", "ralt")
KEY_NAMES = {
    "rshift": "rechte Umschalttaste",
    "rctrl": "rechte Strg-Taste",
    "ralt": "Alt Gr",
    "insert": "Einfg",
    "scrolllock": "Rollen",
    "pause": "Pause",
}
EXTENDED = {33, 34, 35, 36, 37, 38, 39, 40, 44, 45, 46, 91, 93}
MODIFIERS = {16, 17, 18, 91}


class UnusableKeyError(OSError):
    pass


class MousePath:
    """Circling: as long as the talk key is held, the left mouse button belongs to Morph.

    Clicks do not go to programs, the pointer moves as usual, the path is collected. Its own
    (injected) clicks go through.
    """

    DOWN, UP, MOVED = 0x0201, 0x0202, 0x0200

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._stroke: list[tuple[int, int]] = []
        self._finished: list[list[tuple[int, int]]] = []
        self.pressed = False
        self.active = False
        self._thread: threading.Thread | None = None
        self._tid: int | None = None
        self._hook: int | None = None
        self._proc: Any = None

    def on_event(self, message: int, x: int, y: int, injected: bool) -> bool:
        """Returns True if the event is swallowed (does not go to programs).

        Pure logic, can be tested without Windows.
        """
        if not self.active or injected:
            return False
        with self._lock:
            if message == self.DOWN:
                self.pressed, self._stroke = True, [(x, y)]
                return True
            if message == self.UP and self.pressed:
                self.pressed = False
                if self._stroke:
                    self._finished.append(self._stroke)
                self._stroke = []
                return True
            if message == self.MOVED and self.pressed:
                lx, ly = self._stroke[-1]
                if abs(x - lx) + abs(y - ly) >= 3 and len(self._stroke) < 2000:
                    self._stroke.append((x, y))
        return False  # always let movements through, otherwise the pointer stands still

    def stroke(self) -> list[tuple[int, int]]:
        with self._lock:
            return list(self._stroke)

    def take_finished(self) -> list[list[tuple[int, int]]]:
        with self._lock:
            out, self._finished = self._finished, []
        return out

    def switch_on(self) -> None:
        self.active = True
        if self._thread is None and ON_WINDOWS:
            ready = threading.Event()
            self._thread = threading.Thread(target=self._loop, args=(ready,), daemon=True)
            self._thread.start()
            ready.wait(1)

    def switch_off(self) -> None:
        self.active = False
        with self._lock:
            if self.pressed and self._stroke:
                self._finished.append(self._stroke)
            self.pressed, self._stroke = False, []
        if self._thread is not None and self._tid:
            # WM_QUIT ends the loop and releases the hook
            user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)
        self._thread = None

    def _loop(self, ready: threading.Event) -> None:
        self._tid = kernel32.GetCurrentThreadId()

        def callback(code: int, wparam: int, lparam: int) -> int:
            if code == 0:
                info = ctypes.cast(lparam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                try:
                    if self.on_event(wparam, info.pt.x, info.pt.y, bool(info.flags & 1)):
                        return 1
                except Exception:
                    pass
            return user32.CallNextHookEx(None, code, wparam, lparam)

        self._proc = HOOKPROC(callback)  # hold the reference, otherwise Python clears it away
        # WH_MOUSE_LL
        self._hook = user32.SetWindowsHookExW(14, self._proc, kernel32.GetModuleHandleW(None), 0)
        ready.set()
        msg = MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        if self._hook:
            user32.UnhookWindowsHookEx(self._hook)
        self._hook = None


class TalkKey:
    """The talk key, protected against a key that is stuck.

    Held for longer than `stuck_after` seconds in one go, it counts as not pressed until it has been
    released once.
    """

    def __init__(
        self, name: str, stuck_after: float = 46.0, read: Callable[[str], bool] | None = None
    ) -> None:
        self.name, self.stuck_after, self._read = name, stuck_after, read
        self.since: float | None = None
        self.is_stuck = False

    def __call__(self) -> bool:
        on = (self._read or is_pressed)(self.name)
        if not on:
            self.since, self.is_stuck = None, False
            return False
        now = time.monotonic()
        if self.since is None:
            self.since = now
        if now - self.since > self.stuck_after:
            self.is_stuck = True
        return not self.is_stuck


CHARACTER_NAMES = {
    "slash": "/",
    "backslash": "\\",
    "semicolon": ";",
    "apostrophe": "'",
    "equal": "=",
    "bracketleft": "[",
    "bracketright": "]",
    "grave": "`",
    "question": "?",
    "exclam": "!",
    "at": "@",
    "numbersign": "#",
    "dollar": "$",
    "percent": "%",
    "asterisk": "*",
    "parenleft": "(",
    "parenright": ")",
    "underscore": "_",
    "colon": ":",
    "quotedbl": '"',
    "less": "<",
    "greater": ">",
    "ampersand": "&",
    "bar": "|",
    "tilde": "~",
    "asciicircum": "^",
    "braceleft": "{",
    "braceright": "}",
    "dead_circumflex": "^",
    "section": "\u00a7",
}


def key_for_character(character: str) -> list[int]:
    """A character as a key, by the keyboard layout that is set (Swiss layout: '@' is AltGr+2)."""
    if not ON_WINDOWS:
        return [0x10000 + ord(character)]  # only for checking on Linux, is never sent
    # The character itself, not its number: declared as c_wchar, which holds no emoji on Windows.
    scan = user32.VkKeyScanW(character) if ord(character) <= 0xFFFF else -1
    if scan == -1:
        raise UnusableKeyError(
            f"Das Zeichen '{character}' gibt es auf dieser Tastatur nicht; Text mit type tippen"
        )
    modifiers = [code for bit, code in ((1, 16), (2, 17), (4, 18)) if (scan >> 8) & bit]
    return modifiers + [scan & 0xFF]


def parse_keys(keys: str, forbidden: Iterable[int] = frozenset()) -> list[list[int]]:
    """Turn 'ctrl+shift+t' into [[17, 16, 84]] and 'a b' into [[65], [66]].

    Something unknown and Morph's own keys: an error.
    """
    presses = []
    for combination in keys.strip().split():
        codes = []
        for name in (
            ["plus"]
            if combination == "+"
            else [piece for piece in re.split(r"\+(?!$)", combination)]
        ):
            lower = "plus" if name == "+" else name.lower()
            if lower in VK:
                codes_new = [VK[lower]]
            elif lower in CHARACTER_NAMES or len(name) == 1:
                codes_new = key_for_character(CHARACTER_NAMES.get(lower, name))
            else:
                raise UnusableKeyError(
                    f"Taste '{name}' unbekannt. Beispiele: Return, ctrl+s, alt+Tab, super, "
                    f"Page_Down, F5, slash, kp_5"
                )
            if any(code in forbidden for code in codes_new):
                raise UnusableKeyError(f"Taste '{name}' gehört dem Nutzer (Sprechen oder Stopp)")
            codes += [code for code in codes_new if code not in codes]
        presses.append(codes)
    if not presses:
        raise UnusableKeyError("keine Taste angegeben")
    return presses


def place_rect(place: str, area: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Target (left, top, width, height) for a place on the work area (left, top, right, bottom)."""
    left, top, right, bottom = area
    width, height = right - left, bottom - top
    half_width, half_height = width // 2, height // 2
    x, target_width = (
        (left, half_width)
        if "links" in place
        else (left + half_width, width - half_width)
        if "rechts" in place
        else (left, width)
    )
    y, target_height = (
        (top, half_height)
        if "oben" in place
        else (top + half_height, height - half_height)
        if "unten" in place
        else (top, height)
    )
    return x, y, target_width, target_height


@dataclass(frozen=True)
class Window:
    hwnd: int
    title: str
    process: str
    left: int
    top: int
    right: int
    bottom: int
    minimized: bool


if ON_WINDOWS:
    user32, kernel32, dwmapi, shell32 = (
        ctypes.WinDLL(name, use_last_error=True)
        for name in ("user32", "kernel32", "dwmapi", "shell32")
    )
    H = ctypes.c_void_p
    ENUM = ctypes.WINFUNCTYPE(ctypes.c_int, H, ctypes.c_ssize_t)
    HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t)
    MONITORENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_int, H, H, ctypes.POINTER(RECT), ctypes.c_ssize_t)
    for lib, name, res, args in [
        (user32, "SendInput", ctypes.c_uint, [ctypes.c_uint, ctypes.POINTER(INPUT), ctypes.c_int]),
        (user32, "GetAsyncKeyState", ctypes.c_short, [ctypes.c_int]),
        (user32, "GetCursorPos", ctypes.c_int, [ctypes.POINTER(POINT)]),
        (user32, "GetLastInputInfo", ctypes.c_int, [ctypes.c_void_p]),
        (user32, "GetForegroundWindow", H, []),
        (user32, "SetForegroundWindow", ctypes.c_int, [H]),
        (user32, "ShowWindow", ctypes.c_int, [H, ctypes.c_int]),
        (user32, "IsIconic", ctypes.c_int, [H]),
        (user32, "IsWindowVisible", ctypes.c_int, [H]),
        (user32, "EnumWindows", ctypes.c_int, [ENUM, ctypes.c_ssize_t]),
        (user32, "GetWindowTextW", ctypes.c_int, [H, ctypes.c_wchar_p, ctypes.c_int]),
        (user32, "GetWindowRect", ctypes.c_int, [H, ctypes.POINTER(RECT)]),
        (user32, "GetWindowThreadProcessId", DWORD, [H, ctypes.POINTER(DWORD)]),
        (user32, "WindowFromPoint", H, [POINT]),
        (user32, "GetAncestor", H, [H, ctypes.c_uint]),
        (user32, "MonitorFromWindow", H, [H, DWORD]),
        (user32, "GetMonitorInfoW", ctypes.c_int, [H, ctypes.POINTER(MONITORINFO)]),
        (user32, "GetSystemMetrics", ctypes.c_int, [ctypes.c_int]),
        (
            user32,
            "SetWindowPos",
            ctypes.c_int,
            [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint],
        ),
        (user32, "SetProcessDpiAwarenessContext", ctypes.c_int, [H]),
        (user32, "SetWindowDisplayAffinity", ctypes.c_int, [H, DWORD]),
        (user32, "SetCursorPos", ctypes.c_int, [ctypes.c_int, ctypes.c_int]),
        (
            user32,
            "PostMessageW",
            ctypes.c_int,
            [H, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t],
        ),
        (user32, "MapVirtualKeyW", ctypes.c_uint, [ctypes.c_uint, ctypes.c_uint]),
        (user32, "AttachThreadInput", ctypes.c_int, [DWORD, DWORD, ctypes.c_int]),
        (user32, "BringWindowToTop", ctypes.c_int, [H]),
        (kernel32, "GetCurrentThreadId", DWORD, []),
        (kernel32, "GetConsoleWindow", H, []),
        (kernel32, "SetThreadExecutionState", DWORD, [DWORD]),
        (kernel32, "GetModuleHandleW", H, [ctypes.c_wchar_p]),
        (user32, "SetWindowsHookExW", H, [ctypes.c_int, HOOKPROC, H, DWORD]),
        (user32, "UnhookWindowsHookEx", ctypes.c_int, [H]),
        (
            user32,
            "CallNextHookEx",
            ctypes.c_ssize_t,
            [H, ctypes.c_int, ctypes.c_size_t, ctypes.c_ssize_t],
        ),
        (
            user32,
            "GetMessageW",
            ctypes.c_int,
            [ctypes.POINTER(MSG), H, ctypes.c_uint, ctypes.c_uint],
        ),
        (
            user32,
            "PostThreadMessageW",
            ctypes.c_int,
            [DWORD, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t],
        ),
        (kernel32, "SetConsoleTitleW", ctypes.c_int, [ctypes.c_wchar_p]),
        (user32, "VkKeyScanW", ctypes.c_short, [ctypes.c_wchar]),
        (user32, "VkKeyScanExW", ctypes.c_short, [ctypes.c_wchar, H]),
        (user32, "GetKeyboardLayout", H, [DWORD]),
        (user32, "GetKeyState", ctypes.c_short, [ctypes.c_int]),
        (user32, "GetClassNameW", ctypes.c_int, [H, ctypes.c_wchar_p, ctypes.c_int]),
        (
            user32,
            "ToUnicodeEx",
            ctypes.c_int,
            [
                ctypes.c_uint,
                ctypes.c_uint,
                ctypes.POINTER(ctypes.c_ubyte),
                ctypes.c_wchar_p,
                ctypes.c_int,
                ctypes.c_uint,
                H,
            ],
        ),
        (kernel32, "OpenProcess", H, [DWORD, ctypes.c_int, DWORD]),
        (kernel32, "CloseHandle", ctypes.c_int, [H]),
        (kernel32, "WaitForSingleObject", DWORD, [H, DWORD]),
        (
            kernel32,
            "QueryFullProcessImageNameW",
            ctypes.c_int,
            [H, DWORD, ctypes.c_wchar_p, ctypes.POINTER(DWORD)],
        ),
        (dwmapi, "DwmGetWindowAttribute", ctypes.c_long, [H, DWORD, ctypes.c_void_p, DWORD]),
        (shell32, "IsUserAnAdmin", ctypes.c_int, []),
        (shell32, "SHQueryUserNotificationState", ctypes.c_long, [ctypes.POINTER(ctypes.c_int)]),
        (
            user32,
            "EnumDisplayMonitors",
            ctypes.c_int,
            [H, ctypes.c_void_p, MONITORENUMPROC, ctypes.c_ssize_t],
        ),
        (user32, "IsZoomed", ctypes.c_int, [H]),
        (user32, "GetWindowLongPtrW", ctypes.c_ssize_t, [H, ctypes.c_int]),
        (user32, "GetDpiForSystem", ctypes.c_uint, []),
        (user32, "GetDpiForWindow", ctypes.c_uint, [H]),
        (user32, "IsWindow", ctypes.c_int, [H]),
        (user32, "EnumChildWindows", ctypes.c_int, [H, ENUM, ctypes.c_ssize_t]),
        (user32, "ClientToScreen", ctypes.c_int, [H, ctypes.POINTER(POINT)]),
        (user32, "GetGUIThreadInfo", ctypes.c_int, [DWORD, ctypes.c_void_p]),
        (user32, "GetWindowDisplayAffinity", ctypes.c_int, [H, ctypes.POINTER(DWORD)]),
        (user32, "GetCurrentInputMessageSource", ctypes.c_int, [ctypes.c_void_p]),
    ]:
        function = getattr(lib, name)
        function.restype, function.argtypes = res, args


def use_real_pixels() -> None:
    """Real pixels on every monitor. Has to run before everything else."""
    user32.SetProcessDpiAwarenessContext(H(-4))


def is_admin() -> bool:
    return bool(shell32.IsUserAnAdmin())


# the mutex stays open while Morph runs; Windows closes it with the process, also after a crash
_only_one = None


def already_running(wait_s: float = 10.0) -> bool:
    """Is a Morph running already in this session?

    One that is just ending gets time for it. If in doubt no: this must never prevent the start.
    """
    global _only_one
    deadline = time.monotonic() + wait_s
    try:
        create = kernel32.CreateMutexW
        create.restype, create.argtypes = (
            ctypes.c_void_p,
            [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p],
        )
        while True:
            ctypes.set_last_error(0)
            handle = create(None, 0, "Local\\dirigent-laeuft")
            if not handle or ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
                _only_one = handle
                return False
            kernel32.CloseHandle(handle)  # otherwise it would itself hold what it is waiting for
            if time.monotonic() >= deadline:
                return True
            time.sleep(0.3)
    except (AttributeError, OSError, NameError):
        return False


def full_screen_game() -> bool:
    state = ctypes.c_int(0)
    # QUNS_RUNNING_D3D_FULL_SCREEN
    return shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value == 3


def is_pressed(name: str) -> bool:
    return bool(user32.GetAsyncKeyState(POLL_CODES[name]) & 0x8000)


def was_pressed(name: str) -> bool:
    """Has the key been pressed since the last question, even if it is up again already?

    On many keyboards the Pause key reports press and release in the same moment; is_pressed() every
    20 ms misses it then.
    """
    return bool(user32.GetAsyncKeyState(POLL_CODES[name]) & 0x8001)


def process_of(hwnd: int) -> str:
    pid = DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return process_of_pid(pid.value)


def process_of_pid(pid: int) -> str:
    return program_path_of_pid(pid).rsplit("\\", 1)[-1]


def program_path_of_pid(pid: int) -> str:
    """The whole path of the .exe; empty if Windows does not tell it."""
    handle = kernel32.OpenProcess(0x1000, 0, pid)
    if not handle:
        return ""
    try:
        buffer, length = ctypes.create_unicode_buffer(1024), DWORD(1024)
        return (
            buffer.value
            if kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(length))
            else ""
        )
    finally:
        kernel32.CloseHandle(handle)


def is_running(pid: int) -> bool:
    """Is this program still running?

    Windows also gives the handle when it is closed already: therefore ask whether it has ended.
    """
    handle = kernel32.OpenProcess(0x100000, 0, pid)  # SYNCHRONIZE
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT
    finally:
        kernel32.CloseHandle(handle)


def program_path(hwnd: int) -> str:
    pid = DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return program_path_of_pid(pid.value)


def title_of(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(512)
    user32.GetWindowTextW(hwnd, buffer, 512)
    return buffer.value


def window_class(hwnd: int) -> str:
    buffer = ctypes.create_unicode_buffer(128)
    user32.GetClassNameW(hwnd, buffer, 128)
    return buffer.value


def visible_frame(hwnd: int) -> RECT:
    """The visible frame without the invisible border of Windows 11."""
    rect = RECT()
    if dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
        user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return rect


def fills(hwnd: int, area: tuple[int, int, int, int]) -> bool:
    """Does this window fill the whole screen, also over the taskbar (film, game, presentation,
    F11)?

    A maximised window keeps its title and does not count, neither does the desktop.
    """
    if (
        not hwnd
        or not user32.IsWindowVisible(hwnd)
        or user32.IsIconic(hwnd)
        or window_class(hwnd) in ("Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd")
    ):
        return False
    rect = visible_frame(hwnd)
    # WS_CAPTION
    return (
        rect.left <= area[0] + 1
        and rect.top <= area[1] + 1
        and rect.right >= area[2] - 1
        and rect.bottom >= area[3] - 1
        and user32.GetWindowLongPtrW(hwnd, -16) & 0x00C00000 != 0x00C00000
    )


def root(hwnd: int) -> int:
    return user32.GetAncestor(hwnd, 2) or hwnd


def all_windows(without_pids: Set[int] = frozenset(), untitled: bool = False) -> list[Window]:
    """Visible windows with a title, the front one first.

    untitled: also those without one (popups), for blacking out.
    """
    out: list[Window] = []

    def one_window(hwnd: int, _: int) -> int:
        cloaked, pid = ctypes.c_int(0), DWORD(0)
        dwmapi.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), 4)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        visible = (
            user32.IsWindowVisible(hwnd) and not cloaked.value and pid.value not in without_pids
        )
        title = title_of(hwnd) if visible else ""
        if visible and (title or untitled) and title != "Program Manager":
            rect = visible_frame(hwnd)
            out.append(
                Window(
                    hwnd,
                    title,
                    process_of(hwnd),
                    rect.left,
                    rect.top,
                    rect.right,
                    rect.bottom,
                    bool(user32.IsIconic(hwnd)),
                )
            )
        return 1

    user32.EnumWindows(ENUM(one_window), 0)
    return out


def hidden_windows() -> set[int]:
    """Windows with a title that exist without being seen: Discord, Spotify or Steam when they only
    sit next to the clock.

    Without the empty frames that Windows keeps ready for store apps.
    """
    out: set[int] = set()

    def one_window(hwnd: int, _: int) -> int:
        if (
            not user32.IsWindowVisible(hwnd)
            and title_of(hwnd)
            and process_of(hwnd).lower() != "applicationframehost.exe"
        ):
            out.add(hwnd)
        return 1

    user32.EnumWindows(ENUM(one_window), 0)
    return out


def _explorer(hwnd: int | None, read: Callable[[Any], Any]) -> list:
    """Call read(tab) for every tab of this Explorer window (hwnd None: of all). None stands for one
    that cannot be read.

    [] if Windows says nothing.
    """
    try:
        import comtypes
        import comtypes.client

        try:
            comtypes.CoInitialize()
            initialised = True
        # COM is already initialised in this thread in another mode (RPC_E_CHANGED_MODE): it works
        # all the same, but then do not uninitialise it
        except OSError:
            initialised = False
        try:
            explorer_windows = comtypes.client.CreateObject(
                "Shell.Application", dynamic=True
            ).Windows()
            out = []
            # one by one: somebody else's stubborn window does not spoil the whole answer
            for i in range(explorer_windows.Count):
                try:
                    tab = explorer_windows.Item(i)
                    if tab is None or hwnd is not None and int(tab.HWND) != int(hwnd):
                        continue
                except Exception:
                    continue
                try:
                    out.append(read(tab))
                except Exception:
                    out.append(None)
            return out
        finally:
            if initialised:
                comtypes.CoUninitialize()
    except Exception:
        return []


def explorer_path(hwnd: int) -> str:
    """The folder this Explorer window shows right now.

    '' if Windows does not say it or several tabs are open (then the title counts).
    """
    paths = {path or "" for path in _explorer(hwnd, lambda tab: str(tab.Document.Folder.Self.Path))}
    return next(iter(paths)) if len(paths) == 1 and os.path.isdir(next(iter(paths))) else ""


def show_in_explorer(
    path: str,
    ours: int = 0,
    deadline_s: float = 2.0,
    open_with: Callable[[str], object] | None = None,
) -> int:
    """Bring exactly one Explorer window with this folder to the front. Returns the window, 0: it
    did not work.

    One that shows it already, otherwise the one in which Morph last showed one (ours), otherwise a
    new one. Explorer windows with several tabs are left alone unless the folder is in front there
    (their title says so).
    """

    def same(first: str, second: str) -> bool:
        normal = [os.path.normcase(os.path.normpath(each)) for each in (first, second)]
        return normal[0] == normal[1]

    def all_shown() -> list[tuple[int, str]]:
        return [
            x
            for x in _explorer(
                None, lambda tab: (int(tab.HWND), str(tab.Document.Folder.Self.Path))
            )
            if x
        ]

    def window_showing_it(shown_now: list[tuple[int, str]]) -> int:
        handles = [handle for handle, _ in shown_now]
        name = os.path.basename(os.path.normpath(path)).lower()
        return next(
            (
                handle
                for handle, shown_path in shown_now
                if same(shown_path, path)
                and (
                    handles.count(handle) == 1 or name and title_of(handle).lower().startswith(name)
                )
            ),
            0,
        )

    shown = all_shown()
    if not (hwnd := window_showing_it(shown)):
        if ours and [handle for handle, _ in shown].count(ours) == 1:
            _explorer(ours, lambda tab: tab.Navigate2(path))
        else:
            # noqa: S606, a folder that files.py has just checked
            (open_with or os.startfile)(path)
        deadline = time.monotonic() + deadline_s
        while not (hwnd := window_showing_it(all_shown())) and time.monotonic() < deadline:
            time.sleep(0.1)
    if hwnd:
        bring_to_front(hwnd)
    return hwnd


def open_file(path: str) -> bool:
    """Open a file with the program that Windows knows for this ending.

    Only for text files that files.py has just written and checked itself (files.WRITES).
    """
    os.startfile(path)  # noqa: S606
    return True


def full_screen() -> bool:
    """Is a game, a film or a presentation running in full screen?

    Then nothing opens in front of it.
    """
    state = ctypes.c_int(0)
    # QUNS_BUSY, RUNNING_D3D_FULL_SCREEN, PRESENTATION_MODE
    return shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value in (
        2,
        3,
        4,
    )


def explorer_selection(hwnd: int) -> tuple[str, ...]:
    """The whole paths of everything selected in this Explorer window; () if Windows does not say it
    for sure.

    With several tabs it is unclear which one is in front.
    """

    def selected(tab: Any) -> tuple[str, ...]:
        items = tab.Document.SelectedItems()
        return tuple(str(items.Item(i).Path) for i in range(items.Count))

    tabs = _explorer(hwnd, selected)
    return tabs[0] or () if len(tabs) == 1 else ()


def keep_awake(on: bool) -> bool:
    """Long task: screen and PC do not fall asleep meanwhile. Returns whether Windows accepted it.

    It holds for the thread that calls it; afterwards the user's setting holds again. It does not
    help against a closed lid.
    """
    try:
        # ES_CONTINUOUS, SYSTEM and DISPLAY_REQUIRED
        return bool(
            kernel32.SetThreadExecutionState(0x80000000 | (0x00000001 | 0x00000002 if on else 0))
        )
    except Exception:
        return False


class _ThreadInfo(ctypes.Structure):  # GUITHREADINFO
    _fields_ = [
        ("cbSize", DWORD),
        ("flags", DWORD),
        *(
            (name, ctypes.c_void_p)
            for name in ("active", "focus", "capture", "menu", "moved", "caret")
        ),
        ("place", RECT),
    ]


def in_menu() -> bool:
    """Is the menu bar or the window menu active in the front window right now?

    Then it swallows every letter, even if nothing can be seen of the menu (console).
    """
    try:
        info = _ThreadInfo(cbSize=ctypes.sizeof(_ThreadInfo))
        # GUI_INMENUMODE, GUI_SYSTEMMENUMODE, GUI_POPUPMENUMODE
        return bool(user32.GetGUIThreadInfo(0, ctypes.byref(info))) and bool(info.flags & 0x1C)
    except (AttributeError, OSError, ValueError):
        return False


def is_dragging_window() -> bool:
    """Is the user holding any window by its title bar or edge right now?

    Then the stage rebuilds nothing on itself (stage.py).
    """
    try:
        info = _ThreadInfo(cbSize=ctypes.sizeof(_ThreadInfo))
        # GUI_INMOVESIZE
        return bool(user32.GetGUIThreadInfo(0, ctypes.byref(info))) and bool(info.flags & 0x02)
    except (AttributeError, OSError, ValueError):
        return False


def text_cursor() -> tuple[int, int, int, int] | None:
    """Where the text cursor of the front window is, in real pixels.

    None: this program does not tell Windows (browser, VS Code).
    """
    try:
        info = _ThreadInfo(cbSize=ctypes.sizeof(_ThreadInfo))
        if (
            not user32.GetGUIThreadInfo(0, ctypes.byref(info))
            or not info.caret
            or info.place.bottom <= info.place.top
        ):
            return None
        corners = []
        for x, y in ((info.place.left, info.place.top), (info.place.right, info.place.bottom)):
            point = POINT(x, y)
            if not user32.ClientToScreen(H(info.caret), ctypes.byref(point)):
                return None
            corners += [point.x, point.y]
        return tuple(corners)
    except (AttributeError, OSError, ValueError, NameError):
        return None


def close_menu() -> bool:
    """Close a menu in which the front window is stuck.

    True if one was open. Otherwise nothing is pressed.
    """
    if not in_menu():
        return False
    _send([_key(27), _key(27, up=True)])
    time.sleep(0.05)
    return True


def bring_to_front(hwnd: int) -> bool:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)
    if user32.GetForegroundWindow() == hwnd:
        return True
    # Windows only lets the program with the input come to the front. Therefore attach to its input
    # for a moment.
    front = user32.GetForegroundWindow()
    foreign = user32.GetWindowThreadProcessId(front, None) if front else 0
    own = kernel32.GetCurrentThreadId()
    attached = bool(foreign and foreign != own and user32.AttachThreadInput(own, foreign, 1))
    try:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
    finally:
        if attached:
            user32.AttachThreadInput(own, foreign, 0)
    time.sleep(0.05)
    if user32.GetForegroundWindow() == hwnd:
        return True
    # Fallback: tap Alt briefly. In old programs it can activate the menu bar, therefore only as a
    # last resort, and afterwards it closes again.
    _send([_key(18), _key(18, up=True)])
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.05)
    if user32.GetForegroundWindow() != hwnd:
        return False
    close_menu()
    return True


def close_window(hwnd: int) -> None:
    """Like the X at the top right: the program may still ask about saving."""
    user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE


def place_window(hwnd: int, place: str) -> bool:
    if place == "minimiert":
        return bool(user32.ShowWindow(hwnd, 6)) or True
    came_to_front = bring_to_front(hwnd)
    if place == "maximiert":
        user32.ShowWindow(hwnd, 3)
    elif place == "wiederherstellen":
        user32.ShowWindow(hwnd, 9)
    elif place != "vorn":
        user32.ShowWindow(hwnd, 9)
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(user32.MonitorFromWindow(hwnd, 2), ctypes.byref(info))
        area = info.rcWork
        return _set_visible_frame(
            hwnd, *place_rect(place, (area.left, area.top, area.right, area.bottom)), 0x0014
        )
    return came_to_front


def _set_visible_frame(
    hwnd: int, x: int, y: int, width: int, height: int, flags: int, insert_after: Any = None
) -> bool:
    """Set the VISIBLE frame to (x, y, width, height) in real pixels: Windows 11 has an invisible
    border around every window.
    """
    outer, inner = RECT(), visible_frame(hwnd)
    user32.GetWindowRect(hwnd, ctypes.byref(outer))
    left, top, right, bottom = (
        inner.left - outer.left,
        inner.top - outer.top,
        outer.right - inner.right,
        outer.bottom - inner.bottom,
    )
    if not (0 <= left < 40 and 0 <= top < 40 and 0 <= right < 40 and 0 <= bottom < 40):
        # frame not readable: then rather without compensating for it
        left = top = right = bottom = 0
    return bool(
        user32.SetWindowPos(
            hwnd,
            insert_after,
            x - left,
            y - top,
            width + left + right,
            height + top + bottom,
            flags,
        )
    )


def move_to_monitor(hwnd: int, area: tuple[int, int, int, int]) -> bool:
    """Put a window on another work area (left, top, right, bottom; real pixels), without taking the
    focus.

    What is maximised stays maximised, otherwise the same size (at most the area), centred (work
    screen, [augen] bildschirm).
    """
    from .window_layouts import target_on_screen

    maximised = bool(user32.IsZoomed(hwnd))
    if maximised or user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE: a maximised window cannot be moved otherwise
    rect = visible_frame(hwnd)
    # NOZORDER, NOACTIVATE
    ok = _set_visible_frame(
        hwnd, *target_on_screen((rect.left, rect.top, rect.right, rect.bottom), area), 0x0014
    )
    if maximised:
        user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE, now on the new screen
    return ok


def front_scale() -> float:
    """How large Windows draws everything in the front window: 1.5 means 150 percent."""
    dpi = getattr(user32, "GetDpiForWindow", None)
    return ((dpi(user32.GetForegroundWindow()) if dpi is not None else 0) or 96) / 96


def monitors() -> list[dict]:
    """All screens in the order of Windows (as for the screenshots): area and work area without the
    taskbar, in real pixels.
    """
    out: list[dict] = []

    def one_monitor(handle: int, _dc: int, _rect: Any, _data: int) -> int:
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        if user32.GetMonitorInfoW(handle, ctypes.byref(info)):
            monitor, area = info.rcMonitor, info.rcWork
            out.append(
                {
                    "bereich": (monitor.left, monitor.top, monitor.right, monitor.bottom),
                    "arbeit": (area.left, area.top, area.right, area.bottom),
                }
            )
        return 1

    user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(one_monitor), 0)
    return out


def set_rect(
    hwnd: int, x: int, y: int, width: int, height: int, raise_it: bool = True
) -> tuple[int, int, int, int]:
    """Put a window at (x, y, width, height) in real pixels (visible frame). Returns where it really
    is afterwards (for the log).

    A maximised or minimised window becomes normal before. raise_it: up in the order, without taking
    the focus.
    """
    if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    flags = 0x0010 | (0 if raise_it else 0x0004)  # SWP_NOACTIVATE, otherwise SWP_NOZORDER as well
    # H(0) = HWND_TOP
    if not _set_visible_frame(hwnd, x, y, width, height, flags, H(0) if raise_it else None):
        raise OSError("Windows hat das Fenster nicht bewegt")
    rect = visible_frame(hwnd)
    if (
        max(
            abs(rect.left - x),
            abs(rect.top - y),
            abs(rect.right - rect.left - width),
            abs(rect.bottom - rect.top - height),
        )
        > 8
    ):
        # Moved to a monitor with another scaling, the program adapts its size: set it once more
        _set_visible_frame(hwnd, x, y, width, height, flags | 0x0004)
        rect = visible_frame(hwnd)
    return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


# -- input ----------------------------------------------------------------------------------------
def _scan(vk: int) -> int:
    return user32.MapVirtualKeyW(vk, 0) if ON_WINDOWS else 0  # some programs need the scan code


def _key(vk: int, up: bool = False) -> INPUT:
    return INPUT(
        1, _U(ki=KEYBDINPUT(vk, _scan(vk), (2 if up else 0) | (1 if vk in EXTENDED else 0), 0, 0))
    )


def _character(unit: int, up: bool = False) -> INPUT:
    return INPUT(1, _U(ki=KEYBDINPUT(0, unit, 4 | (2 if up else 0), 0, 0)))


def _mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> INPUT:
    return INPUT(0, _U(mi=MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)))


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", DWORD), ("dwTime", DWORD)]


def last_input() -> int | None:
    """When Windows last saw an input, from whomever (milliseconds since Windows started). None:
    Windows does not say it.

    If a program or Windows itself sets the pointer, that does not count.
    """
    try:
        info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
        return info.dwTime if user32.GetLastInputInfo(ctypes.byref(info)) else None
    except Exception:  # it does not exist here (Linux, stand-in)
        return None


_own_input: int | None = None  # the same clock: Morph's own last one
OWN_MS = 60  # so much later Windows may still report an input of Morph's own as the last one
# so many threads are in SendInput right now: Windows counts the input already, and _own_input only
# knows it afterwards
_sending = 0
_sending_lock = threading.Lock()


def _send(items: list[INPUT]) -> None:
    global _own_input, _sending
    inputs = (INPUT * len(items))(*items)
    with _sending_lock:
        _sending += 1
    try:
        if user32.SendInput(len(items), inputs, ctypes.sizeof(INPUT)) != len(items):
            raise OSError(
                "Windows hat die Eingabe nicht angenommen (läuft das Fenster als Administrator?)"
            )
        _own_input = last_input()
    finally:
        with _sending_lock:
            _sending -= 1


def character_inputs(text: str) -> list[INPUT]:
    """Text as key presses. Line break and tab as real keys, the rest as Unicode."""
    out = []
    for character in text.replace("\r\n", "\n").replace("\r", "\n"):
        if character in "\n\t":
            vk = 13 if character == "\n" else 9
            out += [_key(vk), _key(vk, True)]
        else:
            raw = character.encode("utf-16-le")
            for i in range(0, len(raw), 2):
                unit = int.from_bytes(raw[i : i + 2], "little")
                out += [_character(unit), _character(unit, True)]
    return out


# -- typing into the classic console (conhost.exe) ------------------------------------------------
# In the classic console window, characters do not arrive, a real key does (seen on Windows 11,
# build 26300). SendInput sends a character without a key (KEYEVENTF_UNICODE); Windows makes the key
# VK_PACKET out of it, and only the program makes it a character again. All other windows do that,
# this console does not. Therefore Morph types there like a hand: with the keys of the layout that
# is set. If a character does not exist on it, the whole text goes to the window as finished
# characters (WM_CHAR), just as Windows sends them to the console after a real key. Never mixed:
# messages overtake keys
CONSOLE = "ConsoleWindowClass"
WM_CHAR = 0x0102
SHIFT, CTRL, ALT, CAPS_LOCK, SPACE = 16, 17, 18, 20, 32


def is_classic_console(hwnd: int) -> bool:
    """The old console window, not the Windows Terminal."""
    return bool(hwnd) and window_class(hwnd) == CONSOLE


def keyboard_layout(hwnd: int) -> int:
    """The keyboard layout that holds in this window.

    A console window sometimes names none: then Morph's own one, which is the user's usual one.
    """
    return user32.GetKeyboardLayout(
        user32.GetWindowThreadProcessId(hwnd, None)
    ) or user32.GetKeyboardLayout(0)


def key_inputs(text: str, layout: int) -> list[list[INPUT]] | None:
    """Text as real keys, one group per character.

    None: one of them does not exist on this keyboard, or Caps Lock is on (then upper and lower case
    would arrive swapped).
    """
    if user32.GetKeyState(CAPS_LOCK) & 1:
        return None
    out = []
    for character in text.replace("\r\n", "\n").replace("\r", "\n"):
        if character in "\n\t":
            vk = 13 if character == "\n" else 9
            out.append([_key(vk), _key(vk, True)])
            continue
        if (
            ord(character) > 0xFFFF
            or (scan := user32.VkKeyScanExW(character, layout)) == -1
            or (scan >> 8) & 0xF8
        ):
            return None
        # @ on the Swiss keyboard is AltGr+2, so Ctrl and Alt
        vk, modifiers = (
            scan & 0xFF,
            [code for bit, code in ((1, SHIFT), (2, CTRL), (4, ALT)) if (scan >> 8) & bit],
        )
        down, buffer = (ctypes.c_ubyte * 256)(), ctypes.create_unicode_buffer(8)
        for code in (*modifiers, vk):
            down[code] = 0x80
        # 4: without changing the state of the keyboard. Below 0: a dead key (^, `, ~) that waits
        # for the next character
        count = user32.ToUnicodeEx(vk, _scan(vk), down, buffer, 8, 4, layout)
        if buffer.value[:1] != character or count > 1:
            return None
        out.append(
            [_key(code) for code in modifiers]
            + [_key(vk), _key(vk, True)]
            + [_key(code, True) for code in reversed(modifiers)]
            + ([_key(SPACE), _key(SPACE, True)] if count < 0 else [])
        )
    return out


def post_characters(hwnd: int, text: str) -> None:
    """Send finished characters to a console window, without the keyboard."""
    raw = text.replace("\r\n", "\n").replace("\n", "\r").encode("utf-16-le")
    for i in range(0, len(raw), 2):
        if not user32.PostMessageW(hwnd, WM_CHAR, int.from_bytes(raw[i : i + 2], "little"), 1):
            raise OSError(
                "Windows hat die Eingabe nicht angenommen (läuft das Fenster als Administrator?)"
            )


# -- typing into the Editor of Windows 11 ---------------------------------------------------------
# It asks for the character of a VK_PACKET only when it gets round to it, and then Windows names the
# newest one: of twenty characters sent together the first arrived and nineteen times the last
# (seen on 2026-12-28 in the user's own text). A real key carries what it is. What no key makes goes
# alone, and nothing follows until it has been read
NOTEPAD = "Notepad"
ALONE_S = 0.03


def absolute_position(x: int, y: int, area: tuple[int, int, int, int]) -> tuple[int, int]:
    """Real pixels to 0..65535 across all monitors (left, top, width, height)."""
    left, top, width, height = area
    return ((x - left) * 65536 + 32768) // width, ((y - top) * 65536 + 32768) // height


class Hand:
    """Moves mouse and keyboard. `forbidden` are the user's own keys.

    Whom the mouse belongs to: if the user moves it while Morph clicks, drags or types (from
    remember_mouse or its own movement until `release()`), that is `taken_over`, and Morph lets go
    at once. In between only `moved_ago` counts: then Morph waits for quiet.

    What is no hand halts nothing:
    - a bump against the table or a slow drift: with a fine mouse, 24 pixels are not even half a
      millimetre. Only GRAB pixels within GRAB_S are a hand, otherwise the remembered spot drifts
      along.
    - a program or Windows setting the pointer (dialog, game, change of screens): Windows saw no
      input there.
    - a movement that another thread of Morph is making itself right now, and a spot that Windows
      does not name at the moment (question about rights, lock screen).

    Only right before Morph itself moves does the fine limit hold: it never tears the mouse out of a
    hand that is just taking it. All of this goes to `report`, with distance, time and speed.
    """

    JITTER = 4  # pixels that a mouse lying still drifts by itself
    GRAB, GRAB_S = 80, 1.0

    def __init__(
        self,
        talk_key_name: str,
        stop_key_name: str,
        tolerance: int = 24,
        talk_key: Callable[[], bool] | None = None,
    ) -> None:
        self.talk_key_name, self.tolerance = talk_key_name, tolerance
        self.talk_key = talk_key or (lambda: is_pressed(talk_key_name))
        # The user's keys. rctrl cannot be sent anyway (not in VK); pause and an F key could be.
        self.forbidden = {POLL_CODES[talk_key_name], POLL_CODES[stop_key_name]}
        self.last_spot: tuple[int, int] | None = None
        # the user took the mouse in the middle of Morph's movement; holds until `release()`
        self._taken = False
        self._seen: tuple[int, int] | None = None  # where the mouse was at the last look
        self._moved_at = -1e9  # when the user last moved it
        # held while Morph moves it itself: that is never the user
        self._own_move = threading.RLock()
        self._spot = (0, 0)  # what Windows named last
        # when the spot was remembered; since when it has been a bit beside it
        self._since = self._away_since = 0.0
        self._tick: int | None = None  # the last input when it was remembered
        self._acted_at = -1e9  # when the user last clicked, scrolled or typed
        # the last input that did not come from Morph itself, and when it was seen
        self._input: tuple[int | None, float] = (None, -1e9)
        self.report = lambda **event: None  # from the main program: into the log

    def look(self) -> None:
        """Every few milliseconds from the key loop: has the user moved the mouse?

        Never holds anything up.
        """
        if not self._own_move.acquire(blocking=False):
            return
        try:
            spot, now, tick, before = self.cursor(), time.monotonic(), last_input(), self._input[0]
            # None: Windows does not say it, then every movement is a hand
            foreign = (
                tick is None
                or before is not None
                and tick != before
                and not _sending
                and not (_own_input is not None and tick <= _own_input + OWN_MS)
            )
            if tick is not None:
                self._input = tick, now if foreign else self._input[1]
            if self._seen is None:
                self._seen = spot
            elif max(abs(spot[0] - self._seen[0]), abs(spot[1] - self._seen[1])) > self.JITTER:
                self._seen, self._moved_at = spot, now if foreign else self._moved_at
            elif foreign and tick is not None and spot == self._seen:
                # an input, and the mouse stands still: a click, the wheel or a key
                self._acted_at = now
            self.taken_over()  # moves the remembered spot along as long as it only drifts
        finally:
            self._own_move.release()

    def moved_ago(self) -> float:
        """How many seconds ago the user last moved the mouse."""
        self.look()
        return time.monotonic() - self._moved_at

    def used_ago(self) -> float:
        """How many seconds ago the user last did something themselves: moved the mouse, clicked,
        scrolled or typed.

        Nobody learns how often or what.
        """
        return min(self.moved_ago(), time.monotonic() - self._input[1])

    def acted_ago(self) -> float:
        """How many seconds ago they last clicked, scrolled or typed: afterwards things may look
        different, after mere moving they do not.
        """
        self.look()
        return time.monotonic() - self._acted_at

    def cursor(self) -> tuple[int, int]:
        point = POINT()
        # 0: not available right now. The empty (0, 0) would otherwise look like a wide grab
        if user32.GetCursorPos(ctypes.byref(point)) != 0:
            self._spot = point.x, point.y
        return self._spot

    def release(self) -> None:
        """Before a task and after every action: the mouse belongs to the user again, and where it
        stands no longer counts.
        """
        self.last_spot, self._taken = None, False

    def remember_mouse(self) -> None:
        """Before a countdown and right before every click and typing: if the user moves the mouse
        from now on, it is theirs.

        Otherwise a movement would only count after Morph itself has moved the mouse once.
        """
        if self.last_spot is None:
            self._remember(self.cursor())

    def _remember(self, spot: tuple[int, int]) -> None:
        self.last_spot, self._since, self._away_since, self._tick = (
            spot,
            time.monotonic(),
            0.0,
            last_input(),
        )

    def taken_over(self) -> bool:
        """Has the user taken the mouse?

        Counts from Morph's first own movement or from remember_mouse, until `release()`.
        """
        if self._taken:
            return True
        # if another thread of Morph is moving it right now, that one looks itself
        if self.last_spot is None or not self._own_move.acquire(blocking=False):
            return False
        try:
            return self._grabbed(self.GRAB, "in der Handlung")
        finally:
            self._own_move.release()

    def _grabbed(self, limit: int, during: str) -> bool:
        remembered, spot, now = self.last_spot, self.cursor(), time.monotonic()
        if remembered is None:
            return False
        distance = max(abs(spot[0] - remembered[0]), abs(spot[1] - remembered[1]))
        if distance <= self.tolerance:
            self._away_since = 0.0
            return False
        tick, own = (
            last_input(),
            max(
                (moment for moment in (self._tick, _own_input) if moment is not None), default=None
            ),
        )
        no_input = tick is not None and own is not None and tick <= own
        self._away_since = self._away_since or now
        if not no_input and distance <= limit and now - self._away_since < self.GRAB_S:
            # still unclear: a hand is further away in a moment, a bump stands still again
            return False
        hand = not no_input and distance > limit
        duration = max(now - self._since, 0.0)
        self.report(
            art="hand" if hand else "programm" if no_input else "gewandert",
            weit=distance,
            von=list(remembered),
            nach=list(spot),
            seit_merken_s=round(duration, 2),
            px_s=round(distance / max(now - max(self._since, self._away_since), 0.02)),
            ruht_s=round(now - self._moved_at, 2) if self._moved_at > 0 else None,
            eingabe=None if tick is None else not no_input,
            wobei=during,
        )
        if hand:
            self._taken = True
            return True
        self._remember(spot)
        return False

    def wait_until_key_is_up(self) -> None:
        """Wait until the user lets go of the talk key: otherwise every letter would become a Ctrl
        shortcut.
        """
        deadline = time.monotonic() + 25
        while self.talk_key():
            if time.monotonic() > deadline:
                raise OSError("Die Sprechtaste ist noch gedrückt")
            time.sleep(0.02)

    def move(self, x: int, y: int) -> None:
        with self._own_move:
            # they took it at the last moment: do not take it out of their hand
            if self._taken or self._grabbed(self.tolerance, "vor der Bewegung"):
                self._taken = True
                raise OSError("Der Nutzer bewegt die Maus")
            try:
                self._move(x, y)
            finally:
                self._seen = self.cursor()

    def nudge(self, dx: int, dy: int) -> None:
        """Move it a bit from where it stands: for games that hold the mouse and only read the
        movement. Where it stands afterwards is Morph's doing, not the user's.
        """
        with self._own_move:
            if self._taken or self._grabbed(self.tolerance, "vor der Bewegung"):
                self._taken = True
                raise OSError("Der Nutzer bewegt die Maus")
            _send([_mouse(0x0001, dx, dy)])
            self._seen = self.cursor()
            self._remember(self._seen)

    def _move(self, x: int, y: int) -> None:
        desktop = tuple(user32.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        dx, dy = absolute_position(x, y, desktop)
        _send([_mouse(0x0001 | 0x8000 | 0x4000, dx, dy)])
        time.sleep(0.01)
        cx, cy = self.cursor()
        # with monitors of different scaling it sometimes lands beside it
        if abs(cx - x) > 2 or abs(cy - y) > 2:
            user32.SetCursorPos(x, y)
            time.sleep(0.01)
            cx, cy = self.cursor()
        if abs(cx - x) > 2 or abs(cy - y) > 2:
            time.sleep(0.03)
            self._remember((cx, cy))
            # if it drifts on, it is the user, otherwise Windows
            self._taken = self._taken or self.cursor() != (cx, cy)
            raise OSError(f"Maus landete bei {cx},{cy} statt {x},{y}")
        self._remember((cx, cy))

    def click(self, x: int, y: int, kind: str, keys: str = "") -> None:
        button_down, button_up = {
            "right_click": (0x0008, 0x0010),
            "middle_click": (0x0020, 0x0040),
        }.get(kind, (0x0002, 0x0004))
        times = {"double_click": 2, "triple_click": 3}.get(kind, 1)
        to_hold = [
            code
            for press in (parse_keys(keys, self.forbidden) if keys.strip() else [])
            for code in press
        ]
        if any(code not in MODIFIERS for code in to_hold):
            raise UnusableKeyError("Beim Klicken gehen nur shift, ctrl, alt und super als Zusatz")
        self.move(x, y)
        _send(
            [_key(code) for code in to_hold]
            + [_mouse(flag) for _ in range(times) for flag in (button_down, button_up)]
            + [_key(code, True) for code in reversed(to_hold)]
        )

    def quick_click(self, x: int, y: int) -> None:
        """For reflexes (reflexes.py): a left click without a pause.

        SetCursorPos works at once, and only when the mouse really stands there is the button
        pressed. If it lands beside it, the usual, slower way is taken.
        """
        with self._own_move:
            if self._taken or self._grabbed(self.tolerance, "vor der Bewegung"):
                self._taken = True
                raise OSError("Der Nutzer bewegt die Maus")
            # between screens of different scaling often only the second time is right
            for _ in range(2):
                user32.SetCursorPos(x, y)
                cx, cy = self.cursor()
                # also beside it, it was Morph itself: otherwise it would take the spot for the
                # user's hand
                self._remember((cx, cy))
                self._seen = (cx, cy)
                # if the user's hand lies on the mouse, it drifts; this far around is the same
                # smooth area (reflexes.SMOOTH_PX)
                if abs(cx - x) <= self.JITTER and abs(cy - y) <= self.JITTER:
                    _send([_mouse(0x0002), _mouse(0x0004)])
                    return
            self.click(x, y, "left_click")

    def drag(self, x0: int, y0: int, x1: int, y1: int) -> None:
        """Drag from one point to another.

        If the user takes the mouse in the middle of it, Morph cancels with Escape before letting
        go: otherwise the file would drop where the mouse is right now.
        """
        self.move(x0, y0)
        _send([_mouse(0x0002)])
        # added up: every step fetches the mouse back, so a slow hand would never show otherwise
        off_x = off_y = 0
        try:
            for i in range(1, 13):
                self.move(x0 + (x1 - x0) * i // 12, y0 + (y1 - y0) * i // 12)
                time.sleep(0.01)
                x, y = self.cursor()
                # None: another thread has just released the mouse (stop), that is no movement
                expected = self.last_spot or (x, y)
                off_x, off_y = off_x + x - expected[0], off_y + y - expected[1]
                if max(abs(off_x), abs(off_y)) > self.JITTER:
                    self._taken = True
                    self.report(
                        art="hand",
                        weit=max(abs(off_x), abs(off_y)),
                        von=list(expected),
                        nach=[x, y],
                        wobei="beim Ziehen",
                    )
                    raise OSError("Beim Ziehen bewegte der Nutzer die Maus, abgebrochen")
        except OSError:
            _send([_key(27), _key(27, True)])
            time.sleep(0.02)  # the program has to see Escape while the mouse button is still down
            raise
        finally:
            _send([_mouse(0x0004)])

    def scroll(self, x: int, y: int, direction: str, amount: int) -> None:
        self.move(x, y)
        flag = 0x0800 if direction in ("up", "down") else 0x1000
        step = 120 if direction in ("up", "right") else -120
        _send([_mouse(flag, data=step)] * amount)

    def type_text(self, text: str, check_stop: Callable[[], object]) -> None:
        if is_classic_console(front := user32.GetForegroundWindow()):
            return self._into_console(front, text, check_stop)
        if window_class(front) == NOTEPAD:
            return self._into_notepad(front, text, check_stop)
        inputs = character_inputs(text)
        for i in range(0, len(inputs), 40):
            check_stop()
            _send(inputs[i : i + 40])
            time.sleep(0.004)

    def _into_console(self, hwnd: int, text: str, check_stop: Callable[[], object]) -> None:
        """Halt only between two characters: otherwise the Shift key would stay down."""
        groups, piece = key_inputs(text, keyboard_layout(hwnd)), []
        if groups is None:
            for i in range(0, len(text), 20):
                check_stop()
                post_characters(hwnd, text[i : i + 20])
                time.sleep(0.004)
            return
        for number, group in enumerate(groups, 1):
            piece += group
            if len(piece) >= 40 or number == len(groups):
                check_stop()
                _send(piece)
                piece = []
                time.sleep(0.004)

    def _into_notepad(self, hwnd: int, text: str, check_stop: Callable[[], object]) -> None:
        layout = keyboard_layout(hwnd)
        keys: list[INPUT] = []

        def press_keys() -> None:
            nonlocal keys
            if keys:
                check_stop()
                _send(keys)
                keys = []
                time.sleep(0.004)

        for character in text.replace("\r\n", "\n").replace("\r", "\n"):
            if groups := key_inputs(character, layout):
                keys += groups[0]
                if len(keys) >= 40:
                    press_keys()
                continue
            press_keys()
            check_stop()
            inputs = character_inputs(character)
            for i in range(0, len(inputs), 2):  # an emoji consists of two
                _send(inputs[i : i + 2])
                time.sleep(ALONE_S)
        press_keys()

    def press(self, combination: str, times: int = 1) -> None:
        presses = parse_keys(combination, self.forbidden)
        for _ in range(times):
            for codes in presses:
                _send(
                    [_key(code) for code in codes] + [_key(code, True) for code in reversed(codes)]
                )
                time.sleep(0.01)

    def press_down(self, combination: str) -> None:
        """For reflexes (reflexes.py): only down.

        Whoever calls this also lets them go again (release_keys), whatever happens.
        """
        _send([_key(code) for press in parse_keys(combination, self.forbidden) for code in press])

    def release_keys(self, combination: str) -> None:
        _send(
            [
                _key(code, True)
                for press in parse_keys(combination, self.forbidden)
                for code in reversed(press)
            ]
        )

    def hold(
        self, combination: str, seconds: float, check_stop: Callable[[], object] = lambda: None
    ) -> None:
        codes = [code for press in parse_keys(combination, self.forbidden) for code in press]
        _send([_key(code) for code in codes])
        try:
            deadline = time.monotonic() + seconds
            while time.monotonic() < deadline:
                check_stop()  # the emergency stop releases the key at once
                time.sleep(0.05)
        finally:
            _send([_key(code, True) for code in reversed(codes)])
