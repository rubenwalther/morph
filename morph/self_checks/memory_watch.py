"""The memory watch: Morph must never fill up the PC.

Three things can get really large: speech recognition and a local model on the graphics card (VRAM),
the local model and the browsers of the helpers in main memory (RAM). That is why it measures before
something large starts, and keeps an eye on it while it runs:
  before   if a local model no longer fits, it says so instead of trying; the swarm only gets as
  many helpers as there is room for; if the graphics card is full already, it listens on the
  processor right away
  low      it gives up what it does not need right now (local model, warmed-up Claude Code), and
  says so once
  full     it also closes helpers, the last one first

It says that it is the main memory of the PC, who needs most, even if that is Morph itself, and
offers to close a program (consumers, to_close). It is only closed after a yes and as with the X at
the top right: the program may still ask about saving.

On Windows the commit limit is counted as well (RAM and page file together): once it is used up,
programs crash even if there still seems to be free RAM. It only measures with what the system
brings along (kernel32, nvml), without additional packages.
"""

from __future__ import annotations

import ctypes as C
import os
import re
import sys
import threading
import time
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

GB = 1024**3
LOW_GB, FULL_GB = 1.5, 0.7  # free main memory
LOW_SHARE = 0.08  # on large PCs the share counts
COMMIT_LOW_GB, COMMIT_FULL_GB = 2.5, 1.2  # what Windows can still hand out in all
VRAM_LOW_GB = 0.4
# assumed for each browser window (not measured, see "pruefen speicher"); this much stays for
# everything else
HELPER_GB, RESERVE_GB = 0.7, 2.0
SUBSCRIPTION_HELPER_GB = 1.1  # plus a Claude Code of its own for each helper
RECOGNISER_GB = 1.3  # large-v3-turbo as int8_float16, with some air
INTERVAL_S, CLOSE_INTERVAL_S = 15.0, 3.0
SAY_AGAIN_S = 900
LOG_S = 600  # how often the state goes into the log
STAGE_JUMP_GB = 0.25  # and at once if the stage has changed by this much
GOOD, LOW, FULL = "gut", "knapp", "voll"


@dataclass(frozen=True)
class Measured:
    """In GB; None means unknown (no NVIDIA, another system)."""

    ram_free: float | None = None
    ram_total: float | None = None
    commit_free: float | None = None
    vram_free: float | None = None
    vram_total: float | None = None

    @property
    def only_promises(self) -> bool:
        """Is there enough free main memory, and only what Windows can still promise is short (main
        memory and page file together)?
        """
        return self.ram != GOOD and Measured(self.ram_free, self.ram_total).ram == GOOD

    @property
    def ram(self) -> str:
        free, commit = self.ram_free, self.commit_free
        if (free is not None and free < FULL_GB) or (
            commit is not None and commit < COMMIT_FULL_GB
        ):
            return FULL
        if (free is not None and free < max(LOW_GB, LOW_SHARE * (self.ram_total or 0))) or (
            commit is not None and commit < COMMIT_LOW_GB
        ):
            return LOW
        return GOOD

    @property
    def vram(self) -> str:
        return LOW if self.vram_free is not None and self.vram_free < VRAM_LOW_GB else GOOD


class _MEMORYSTATUSEX(C.Structure):
    _fields_ = [("dwLength", C.c_uint32), ("dwMemoryLoad", C.c_uint32)] + [
        (n, C.c_uint64)
        for n in (
            "ullTotalPhys",
            "ullAvailPhys",
            "ullTotalPageFile",
            "ullAvailPageFile",
            "ullTotalVirtual",
            "ullAvailVirtual",
            "ullAvailExtendedVirtual",
        )
    ]


class _NVMLMEMORY(C.Structure):
    _fields_ = [("total", C.c_ulonglong), ("free", C.c_ulonglong), ("used", C.c_ulonglong)]


def _ram() -> tuple[float | None, float | None, float | None]:
    """(free, total, still to be handed out) in GB."""
    if sys.platform == "win32":
        status = _MEMORYSTATUSEX()
        status.dwLength = C.sizeof(status)
        kernel32 = C.WinDLL("kernel32", use_last_error=True)
        kernel32.GlobalMemoryStatusEx.argtypes, kernel32.GlobalMemoryStatusEx.restype = (
            [C.POINTER(_MEMORYSTATUSEX)],
            C.c_int,
        )
        if not kernel32.GlobalMemoryStatusEx(C.byref(status)):
            return None, None, None
        return status.ullAvailPhys / GB, status.ullTotalPhys / GB, status.ullAvailPageFile / GB
    try:
        values = {
            line.split(":")[0]: int(line.split()[1]) * 1024
            for line in Path("/proc/meminfo").read_text().splitlines()
            if line.split()[1:2] and line.split()[1].isdigit()
        }
        return values["MemAvailable"] / GB, values["MemTotal"] / GB, None
    except (OSError, KeyError, ValueError):
        return None, None, None


class _GraphicsCard:
    """NVML, the library of the NVIDIA driver (also behind nvidia-smi).

    Without it everything stays None.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._nvml: Any = None
        self._handle: Any = None
        self._is_off = False

    def _load(self) -> None:
        if sys.platform == "win32":
            places = [
                "nvml.dll",
                os.path.join(
                    os.environ.get("PROGRAMFILES", r"C:\Program Files"),
                    "NVIDIA Corporation",
                    "NVSMI",
                    "nvml.dll",
                ),
            ]
            load = C.WinDLL
        else:
            places, load = ["libnvidia-ml.so.1"], C.CDLL
        for place in places:
            try:
                nvml = load(place)
                break
            except OSError:
                continue
        else:
            raise OSError("kein nvml")
        handle = C.c_void_p()
        nvml.nvmlDeviceGetHandleByIndex_v2.argtypes = [C.c_uint, C.POINTER(C.c_void_p)]
        nvml.nvmlDeviceGetMemoryInfo.argtypes = [C.c_void_p, C.POINTER(_NVMLMEMORY)]
        if nvml.nvmlInit_v2() or nvml.nvmlDeviceGetHandleByIndex_v2(0, C.byref(handle)):
            raise OSError("nvml antwortet nicht")
        self._nvml, self._handle = nvml, handle

    def measure(self) -> tuple[float | None, float | None]:
        with self._lock:
            if self._is_off:
                return None, None
            try:
                if self._nvml is None:
                    self._load()
                memory = _NVMLMEMORY()
                if self._nvml.nvmlDeviceGetMemoryInfo(self._handle, C.byref(memory)):
                    return None, None
                return memory.free / GB, memory.total / GB
            except (OSError, AttributeError):
                self._is_off = True  # no NVIDIA card: do not try again every few seconds
                return None, None


_card = _GraphicsCard()


def measure() -> Measured:
    try:
        ram = _ram()
    except Exception:  # measuring must never hold anything up
        ram = (None, None, None)
    return Measured(*ram, *_card.measure())


def helpers_that_fit(measured: Measured, wanted: int, on_subscription: bool = False) -> int:
    """How many helpers the swarm may start now; 0 means none at all. Unknown: as many as wanted."""
    free = min(
        (value for value in (measured.ram_free, measured.commit_free) if value is not None),
        default=None,
    )
    if free is None:
        return wanted
    each = SUBSCRIPTION_HELPER_GB if on_subscription else HELPER_GB
    room = int((free - RESERVE_GB) / each)
    return min(wanted, room) if room >= 1 else 1 if free >= LOW_GB + each else 0


def model_fits(measured: Measured, size_gb: float) -> bool:
    """Does a local model fit into graphics card and main memory together?

    What does not go onto the card, Ollama puts into the RAM.
    """
    if measured.ram_free is None or not size_gb:
        return True
    return size_gb * 1.15 + 0.5 <= max((measured.vram_free or 0) - 0.3, 0) + max(
        measured.ram_free - RESERVE_GB, 0
    )


def card_has_room_for_recogniser(measured: Measured) -> bool:
    return measured.vram_free is None or measured.vram_free >= RECOGNISER_GB


def own_use(in_ram: bool = True) -> float | None:
    """What Morph with app, stage, Claude Code and windows of the helpers takes up, in GB (own
    memory, without what is shared).

    As in the Task Manager: only what really is in main memory, and without the programs it has
    opened for the user. in_ram=False: everything Windows has promised it, also what is paged out
    or was never touched; with speech recognition on the graphics card that is much more.
    """
    try:
        own = own_processes(_process_list(), os.getpid(), _path_of)
        return sum(_private_bytes(pid, in_ram) for pid in own) / GB
    except Exception:
        return None


def stage_use(stage: Callable[[], set[int]]) -> float | None:
    """What the stage with its web page takes up in main memory, in GB; stage: its processes."""
    try:
        roots = stage()
        own = _with_children(_process_list(), roots, _path_of) if roots else set()
        return sum(_private_bytes(pid, in_ram=True) for pid in own) / GB if own else None
    except Exception:
        return None


def own_processes(
    running: list[tuple[int, int, str]], own_pid: int, path_of: Callable[[int], str]
) -> set[int]:
    """Morph's own processes among all of them (pid, parent, name): what it started itself, but not
    a Spotify that it has opened.
    """
    app_pid = os.environ.get("DIRIGENT_APP_PID", "")
    roots = {own_pid, *([int(app_pid)] if app_pid.isdigit() else [])}
    return _with_children(running, roots, path_of)


def _with_children(
    running: list[tuple[int, int, str]], roots: set[int], path_of: Callable[[int], str]
) -> set[int]:
    parents = {pid: parent for pid, parent, _ in running}
    exe = {pid: _stem(name) for pid, _, name in running}
    mine = set(roots)
    for _ in range(12):  # no family tree is this deep
        new = {
            pid
            for pid, parent in parents.items()
            if parent in mine
            and pid not in mine
            and (_OWN.match(exe[pid]) or "playwright" in path_of(pid).lower())
        }
        if not new:
            break
        mine |= new
    return mine


# -- who needs most? ------------------------------------------------------------------------------
# This is what people call the programs; what is missing here is called like its file
EVERYDAY_NAMES = {
    "chrome": "Chrome",
    "msedge": "Edge",
    "firefox": "Firefox",
    "brave": "Brave",
    "opera": "Opera",
    "vivaldi": "Vivaldi",
    "arc": "Arc",
    "code": "VS Code",
    "cursor": "Cursor",
    "devenv": "Visual Studio",
    "idea64": "IntelliJ",
    "pycharm64": "PyCharm",
    "webstorm64": "WebStorm",
    "clion64": "CLion",
    "studio64": "Android Studio",
    "ms-teams": "Teams",
    "teams": "Teams",
    "winword": "Word",
    "excel": "Excel",
    "powerpnt": "PowerPoint",
    "outlook": "Outlook",
    "olk": "Outlook",
    "onenote": "OneNote",
    "onedrive": "OneDrive",
    "whatsapp.root": "WhatsApp",
    "whatsapp": "WhatsApp",
    "photoshop": "Photoshop",
    "afterfx": "After Effects",
    "adobe premiere pro": "Premiere Pro",
    "illustrator": "Illustrator",
    "acrobat": "Acrobat",
    "obs64": "OBS",
    "steamwebhelper": "Steam",
    "steam": "Steam",
    "epicgameslauncher": "Epic Games",
    "javaw": "Java",
    "java": "Java",
    "vmmem": "Linux (WSL)",
    "vmmemwsl": "Linux (WSL)",
    "wslservice": "Linux (WSL)",
    "msmpeng": "Windows Defender",
    "vlc": "VLC",
    "notion": "Notion",
    "discord": "Discord",
    "spotify": "Spotify",
    "slack": "Slack",
    "zoom": "Zoom",
    "signal": "Signal",
    "telegram": "Telegram",
    "claude": "Claude",
    "chatgpt": "ChatGPT",
    "githubdesktop": "GitHub Desktop",
    "docker desktop": "Docker",
    "com.docker.backend": "Docker",
}
# Parts of Windows: the user can do nothing about them, so they are not named
_WINDOWS = re.compile(
    r"^(?:system|registry|secure system|memory compression|idle|svchost|dwm|csrss|smss|wininit|"
    r"winlogon|services|lsass|lsaiso|explorer|fontdrvhost|sihost|taskhostw|dllhost|conhost|ctfmon|"
    r"spoolsv|audiodg|wmiprvse|runtimebroker|"
    r"searchhost|searchindexer|searchapp|startmenuexperiencehost|shellexperiencehost|shellhost|"
    r"textinputhost|applicationframehost|systemsettings|lockapp|widgets|widgetservice|"
    r"securityhealth\w*|nissrv|nvcontainer|nvdisplay\.container)$"
)
# what Morph starts itself; a Spotify that it has opened does not belong to it
_OWN = re.compile(
    r"^(?:pythonw?|dirigent|morph|claude|node|uvx?|qtwebengineprocess|chrome-headless-shell|"
    r"headless_shell|cmd|conhost|powershell|pwsh|bash|git)$"
)
ITSELF, MODEL, PROGRAM = "ich", "modell", "programm"
NAMED, FROM_GB = 3, 0.3  # how many it names, and only what really makes a difference


@dataclass(frozen=True)
class Consumer:
    """A program with everything that belongs to it.

    kind: "ich" (Morph with figure, Claude Code and helpers), "modell" (the local model in Ollama)
    or "programm".
    """

    exe: str  # without ".exe", in lower case
    gb: float
    kind: str = PROGRAM

    @property
    def name(self) -> str:
        return EVERYDAY_NAMES.get(self.exe) or " ".join(
            word[:1].upper() + word[1:]
            for word in re.split(
                r"[\s_]+", re.sub(r"(?:[\s_-]?(?:x64|x86|win64|64|32))$", "", self.exe)
            )
            if word
        )


def _stem(exe: str) -> str:
    return exe.lower().removesuffix(".exe")


def consumers(
    processes: Callable[[], list[tuple[int, int, str]]] | None = None,
    private_bytes: Callable[[int], int] | None = None,
    own_pid: int | None = None,
    path_of: Callable[[int], str] | None = None,
) -> list[Consumer]:
    """Who takes up how much main memory, the largest first, without parts of Windows.

    A browser is one program, even with forty processes; what runs as a web page inside a program
    (msedgewebview2) counts as part of it. What cannot be measured (rights of others) is missing.
    Counted as in the Task Manager: that is where the user looks it up.
    """
    running = (_process_list if processes is None else processes)()
    private_bytes = private_bytes or (lambda pid: _private_bytes(pid, in_ram=True))
    own_pid, path_of = os.getpid() if own_pid is None else own_pid, path_of or _path_of
    parents, exe = (
        {pid: parent for pid, parent, _ in running},
        {pid: _stem(name) for pid, _, name in running},
    )
    mine = own_processes(running, own_pid, path_of)
    sums: dict[tuple[str, str], int] = {}
    for pid, name in exe.items():
        host, seen = pid, set()
        while exe.get(host) == "msedgewebview2" and host not in seen:
            seen.add(host)
            host = parents.get(host, 0)
        name = exe.get(host, name)
        kind = (
            ITSELF
            if pid in mine or host in mine
            else MODEL
            if name.startswith(("ollama", "llama-server"))
            else PROGRAM
        )
        if kind == PROGRAM and _WINDOWS.match(name):
            continue
        key = (kind, "" if kind == ITSELF else "ollama" if kind == MODEL else name)
        sums[key] = sums.get(key, 0) + private_bytes(pid)
    same: dict[tuple[str, str], Consumer] = {}  # "ms-teams" and "teams" are the same to the user
    for (kind, name), raw in sums.items():
        consumer = Consumer(name, raw / GB, kind)
        old = same.get((kind, consumer.name))
        same[(kind, consumer.name)] = (
            consumer
            if old is None
            else Consumer(
                old.exe if old.gb >= consumer.gb else consumer.exe, old.gb + consumer.gb, kind
            )
        )
    return sorted(same.values(), key=lambda consumer: -consumer.gb)


def the_largest(programs: list[Consumer], at_most: int = NAMED) -> list[Consumer]:
    """The two or three that make the difference: what hardly counts beside the largest is left
    out.
    """
    return [
        program
        for program in programs[:at_most]
        if program.gb >= FROM_GB and program.gb >= programs[0].gb * 0.12
    ]


def to_close(
    programs: list[Consumer],
    windows: Iterable,
    front: str = "",
    never: Collection[str] = frozenset(),
    is_blocked: Callable[[Any], bool] = lambda window: False,
) -> Consumer | None:
    """Which program it offers to close: the largest with a window that it can close as with the X.

    Rather not the one the user is working in right now (front), unless another would gain next to
    nothing. Never itself, a terminal or something of which one window is blocked (bank, passwords).
    """
    open_windows: dict[str, list] = {}
    for window in windows:
        open_windows.setdefault(_stem(window.process), []).append(window)
    closable = [
        program
        for program in programs
        if program.kind == PROGRAM
        and program.gb >= FROM_GB
        and program.exe in open_windows
        and f"{program.exe}.exe" not in never
        and not any(is_blocked(window) for window in open_windows[program.exe])
    ]
    if not closable:
        return None
    other = next((program for program in closable if program.exe != _stem(front)), None)
    return other if other is not None and other.gb >= closable[0].gb * 0.3 else closable[0]


# "Warum?" right after the message, and the same as a full question at any time
WHY = re.compile(
    r"^(?:(?:und|aber|ja|hä|moment|and|but|wait|ok|okay)\s+)*(?:warum|wieso|weshalb|weswegen|why|"
    r"how\s+come|wie\s+kommt\s+das|woran\s+liegt\s+(?:das|es)|was\s+(?:braucht|frisst|"
    r"belegt)\s+(?:denn\s+)?so\s+viel|wer\s+(?:braucht|frisst)\s+so\s+viel|"
    r"what\s?(?:s|\s+is)\s+(?:using|eating|taking)\s+(?:it|so\s+much|all\s+(?:of\s+)?(?:it|"
    r"that)))(?:\s+(?:das|denn|is\s+(?:that|it)|though|so|ist\s+(?:das|er)(?:\s+so)?|voll|full|"
    r"knapp))*$"
)

# "Was heisst das jetzt mit dem Speicher?", "Welcher Speicher?", "What should I do?": only right
# after the message. For everything else Claude knows what was shown (core/memory_messages.py,
# _just_shown)
WHAT_DOES_IT_MEAN = re.compile(
    r"^(?:(?:und|aber|ja|hä|moment|and|but|wait|ok|okay)\s+)*(?:was\s+(?:hei(?:ss|ß)t|"
    r"bedeutet)\s+(?:das|dies)|was\s+soll\s+das\s+hei(?:ss|ß)en|was\s+(?:meinst\s+du|"
    r"meinen\s+sie)(?:\s+damit)?|welche[rn]\s+(?:arbeits)?speicher(?:\s+(?:meinst\s+du|"
    r"meinen\s+sie))?|"
    r"was\s+(?:soll|kann|muss)\s+ich\s+(?:(?:da|jetzt|nun|dagegen)\s+)*(?:tun|machen)|"
    r"what\s+does\s+(?:that|this|it)\s+mean|what\s+do\s+you\s+mean(?:\s+by\s+that)?|(?:which|"
    r"what)\s+(?:memory|ram)(?:\s+do\s+you\s+mean)?|"
    r"what\s+(?:should|can|do|must)\s+i\s+do(?:\s+about\s+(?:it|that))?)(?:\s+(?:jetzt|nun|denn|"
    r"genau|now|exactly|then|(?:mit|zu)\s+(?:dem|meinem)\s+(?:arbeits)?speicher|(?:with|"
    r"about)\s+(?:the|my)\s+(?:memory|ram)))*$"
)


def _path_of(pid: int) -> str:
    """Where the program is, otherwise empty: only this tells a browser of the helpers from an
    ordinary one.
    """
    try:
        if sys.platform != "win32":
            return os.readlink(f"/proc/{pid}/exe")
        from ..desktop import windows

        return windows.program_path_of_pid(pid)
    except Exception:
        return ""


# Not inside the functions: in Python 3.12 ctypes keeps every structure that is pointed to for ever
class _ProcessEntry(C.Structure):
    """PROCESSENTRY32W"""

    _fields_ = [
        ("dwSize", C.c_uint32),
        ("cntUsage", C.c_uint32),
        ("th32ProcessID", C.c_uint32),
        ("th32DefaultHeapID", C.c_size_t),
        ("th32ModuleID", C.c_uint32),
        ("cntThreads", C.c_uint32),
        ("th32ParentProcessID", C.c_uint32),
        ("pcPriClassBase", C.c_int32),
        ("dwFlags", C.c_uint32),
        ("szExeFile", C.c_wchar * 260),
    ]


class _ProcessCounters(C.Structure):
    """PROCESS_MEMORY_COUNTERS_EX2; Windows has known the last two fields since autumn 2023."""

    _fields_ = (
        [("cb", C.c_uint32), ("PageFaultCount", C.c_uint32)]
        + [
            (n, C.c_size_t)
            for n in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
                "PrivateUsage",
                "PrivateWorkingSetSize",
            )
        ]
        + [("SharedCommitUsage", C.c_uint64)]
    )


def _process_list() -> list[tuple[int, int, str]]:
    """(number, number of the parent, file of the program) of everything that is running."""
    if sys.platform != "win32":
        found = []
        for folder in Path("/proc").iterdir():
            if folder.name.isdigit():
                try:
                    before, after = (folder / "stat").read_text().rsplit(")", 1)
                    found.append((int(folder.name), int(after.split()[1]), before.split("(", 1)[1]))
                except (OSError, ValueError, IndexError):
                    continue
        return found

    kernel32 = C.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.argtypes, kernel32.CreateToolhelp32Snapshot.restype = (
        [C.c_uint32, C.c_uint32],
        C.c_void_p,
    )
    arguments: list[Any] = [C.c_void_p, C.POINTER(_ProcessEntry)]
    kernel32.Process32FirstW.argtypes, kernel32.Process32FirstW.restype = arguments, C.c_int
    kernel32.Process32NextW.argtypes, kernel32.Process32NextW.restype = arguments, C.c_int
    kernel32.CloseHandle.argtypes = [C.c_void_p]
    handle = kernel32.CreateToolhelp32Snapshot(0x2, 0)
    found, entry = [], _ProcessEntry()
    entry.dwSize = C.sizeof(entry)
    try:
        ok = kernel32.Process32FirstW(handle, C.byref(entry))
        while ok:
            found.append((entry.th32ProcessID, entry.th32ParentProcessID, entry.szExeFile))
            ok = kernel32.Process32NextW(handle, C.byref(entry))
    finally:
        kernel32.CloseHandle(handle)
    return found


def promised_bytes(pid: int) -> int:
    """What Windows has promised a process, also what is paged out or was never touched."""
    return _private_bytes(pid)


def _private_bytes(pid: int, in_ram: bool = False) -> int:
    """Own memory, without what is shared, including what is paged out.

    in_ram: only what of it really is in main memory, as in the Task Manager under "Processes".
    """
    if sys.platform != "win32":
        try:
            return sum(
                int(line.split()[1]) * 1024
                for line in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines()
                if line.startswith("Private_" if in_ram else ("Private_", "Swap:"))
            )
        except (OSError, ValueError):
            return 0

    kernel32 = C.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes, kernel32.OpenProcess.restype = (
        [C.c_uint32, C.c_int, C.c_uint32],
        C.c_void_p,
    )
    kernel32.CloseHandle.argtypes = [C.c_void_p]
    kernel32.K32GetProcessMemoryInfo.argtypes, kernel32.K32GetProcessMemoryInfo.restype = (
        [C.c_void_p, C.POINTER(_ProcessCounters), C.c_uint32],
        C.c_int,
    )
    handle = kernel32.OpenProcess(0x1000, 0, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return 0
    try:
        # an older Windows may only take the short form
        for size in (C.sizeof(_ProcessCounters), _ProcessCounters.PrivateWorkingSetSize.offset):
            line = _ProcessCounters()
            line.cb = size
            if kernel32.K32GetProcessMemoryInfo(handle, C.byref(line), size):
                return int(in_ram and line.PrivateWorkingSetSize or line.PrivateUsage)
        return 0
    finally:
        kernel32.CloseHandle(handle)


class MemoryWatch:
    """Has a look every few seconds.

    relieve(level, measured) gives up what it can; say(level, measured) at most every 15 minutes. If
    say returns False, it was not a good moment (it is still working), and next time it tries again.
    """

    def __init__(
        self,
        relieve: Callable[[str, Measured], object],
        say: Callable[[str, Measured], object],
        log: Any = None,
        is_tight: Callable[[], object] = lambda: False,
        measure: Callable[[], Measured] = measure,
        clock: Callable[[], float] = time.monotonic,
        stage: Callable[[], set[int]] = set,
    ) -> None:
        self.relieve, self.say, self.log, self.is_tight, self.measure, self.clock = (
            relieve,
            say,
            log,
            is_tight,
            measure,
            clock,
        )
        self.stage, self._stage_logged = (
            stage,
            0.0,
        )  # its processes, and what it had last in the log
        self.level, self.last = GOOD, Measured()
        self._said: dict[str, float] = {}
        self._logged_at = -1e9
        self._end = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._run, daemon=True, name="speicher").start()

    def close(self) -> None:
        self._end.set()

    def _run(self) -> None:
        while not self._end.wait(
            CLOSE_INTERVAL_S if self.level != GOOD or self._is_tight() else INTERVAL_S
        ):
            try:
                self.look()
            except Exception as error:  # the watch itself must never disturb
                self._log("speicher_fehler", reason=repr(error)[:200])

    def _is_tight(self) -> bool:
        try:
            return bool(self.is_tight())
        except Exception:
            return False

    def look(self) -> str:
        measured = self.last = self.measure()
        level = (
            FULL if measured.ram == FULL else LOW if LOW in (measured.ram, measured.vram) else GOOD
        )
        before, self.level, now = self.level, level, self.clock()
        stage_gb = stage_use(self.stage)
        # its web page sometimes grows by gigabytes: the log is to show at which moment
        jumped = abs((stage_gb or 0.0) - self._stage_logged) >= STAGE_JUMP_GB
        if level != before or jumped or now - self._logged_at >= LOG_S:
            self._logged_at, self._stage_logged = now, stage_gb or 0.0
            rounded = {
                key: round(value, 2)
                for key, value in (
                    ("ram_frei", measured.ram_free),
                    ("zusage_frei", measured.commit_free),
                    ("vram_frei", measured.vram_free),
                    ("morph", own_use()),
                    ("morph_zugesagt", own_use(in_ram=False)),
                    ("buehne", stage_gb),
                )
                if value is not None
            }
            self._log("speicher", stufe=level, **rounded)
        if level == GOOD:
            return level
        self.relieve(level, measured)
        # a full graphics card alone is no reason to worry
        is_time = measured.ram != GOOD and now - self._said.get(level, -1e9) >= SAY_AGAIN_S
        if is_time and self.say(level, measured) is not False:
            self._said[level] = now
        return level

    def _log(self, event: str, **fields: Any) -> None:
        if self.log:
            self.log.write(event, **fields)
