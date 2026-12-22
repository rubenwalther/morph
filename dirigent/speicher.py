"""Speicher-Wächter: Morph darf den PC nie vollmachen.

Drei Dinge können wirklich gross werden: die Spracherkennung und ein lokales Modell auf der Grafikkarte (VRAM), das lokale Modell und
die Browser der Helfer im Arbeitsspeicher (RAM). Darum wird hier gemessen, bevor etwas Grosses startet, und laufend danebengesehen:
  vorher   passt ein lokales Modell nicht mehr hinein, sagt er es, statt es zu versuchen; der Schwarm bekommt nur so viele Helfer, wie
           Platz haben; ist die Grafikkarte schon voll, hört er gleich auf dem Prozessor
  knapp    er gibt her, was er gerade nicht braucht (lokales Modell, vorgewärmter Claude Code), und sagt es einmal
  voll     dazu schliesst er Helfer, den letzten zuerst
Gezählt wird unter Windows auch die Zusage (RAM und Auslagerungsdatei zusammen): Ist sie aufgebraucht, stürzen Programme ab, auch wenn
noch RAM frei scheint. Gemessen wird nur mit Bordmitteln (kernel32, nvml), ohne zusätzliche Pakete.
"""
from __future__ import annotations

import ctypes as C
import os
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

GB = 1024 ** 3
KNAPP_GB, VOLL_GB = 1.5, 0.7  # freier Arbeitsspeicher
KNAPP_ANTEIL = 0.08  # auf grossen PCs zählt der Anteil
ZUSAGE_KNAPP_GB, ZUSAGE_VOLL_GB = 2.5, 1.2  # was Windows insgesamt noch vergeben kann
VRAM_KNAPP_GB = 0.4
HELFER_GB, RESERVE_GB = 0.7, 2.0  # Annahme je Browserfenster (nicht gemessen, siehe "pruefen speicher"); so viel bleibt für alles andere
HELFER_ABO_GB = 1.1  # dazu je Helfer ein eigener Claude Code
ERKENNER_GB = 1.3  # large-v3-turbo als int8_float16, mit Luft
TAKT_S, TAKT_ENG_S = 15.0, 3.0
NOCHMALS_SAGEN_S = 900
SCHREIBEN_S = 600  # so oft steht der Stand im Protokoll
GUT, KNAPP, VOLL = "gut", "knapp", "voll"


@dataclass(frozen=True)
class Messung:
    """In GB; None heisst unbekannt (kein NVIDIA, anderes System)."""
    ram_frei: float | None = None
    ram_ganz: float | None = None
    zusage_frei: float | None = None
    vram_frei: float | None = None
    vram_ganz: float | None = None

    @property
    def ram(self) -> str:
        f, z = self.ram_frei, self.zusage_frei
        if (f is not None and f < VOLL_GB) or (z is not None and z < ZUSAGE_VOLL_GB):
            return VOLL
        if (f is not None and f < max(KNAPP_GB, KNAPP_ANTEIL * (self.ram_ganz or 0))) or (z is not None and z < ZUSAGE_KNAPP_GB):
            return KNAPP
        return GUT

    @property
    def vram(self) -> str:
        return KNAPP if self.vram_frei is not None and self.vram_frei < VRAM_KNAPP_GB else GUT


class _MEMORYSTATUSEX(C.Structure):
    _fields_ = [("dwLength", C.c_uint32), ("dwMemoryLoad", C.c_uint32)] + [(n, C.c_uint64) for n in (
        "ullTotalPhys", "ullAvailPhys", "ullTotalPageFile", "ullAvailPageFile", "ullTotalVirtual", "ullAvailVirtual", "ullAvailExtendedVirtual")]


class _NVMLMEMORY(C.Structure):
    _fields_ = [("total", C.c_ulonglong), ("free", C.c_ulonglong), ("used", C.c_ulonglong)]


def _ram() -> tuple[float | None, float | None, float | None]:
    """(frei, ganz, noch zu vergeben) in GB."""
    if sys.platform == "win32":
        s = _MEMORYSTATUSEX()
        s.dwLength = C.sizeof(s)
        kernel32 = C.WinDLL("kernel32", use_last_error=True)
        kernel32.GlobalMemoryStatusEx.argtypes, kernel32.GlobalMemoryStatusEx.restype = [C.POINTER(_MEMORYSTATUSEX)], C.c_int
        if not kernel32.GlobalMemoryStatusEx(C.byref(s)):
            return None, None, None
        return s.ullAvailPhys / GB, s.ullTotalPhys / GB, s.ullAvailPageFile / GB
    try:
        d = {z.split(":")[0]: int(z.split()[1]) * 1024 for z in Path("/proc/meminfo").read_text().splitlines() if z.split()[1:2] and z.split()[1].isdigit()}
        return d["MemAvailable"] / GB, d["MemTotal"] / GB, None
    except (OSError, KeyError, ValueError):
        return None, None, None


class _Grafikkarte:
    """NVML, die Bibliothek des NVIDIA-Treibers (steckt auch hinter nvidia-smi). Ohne sie bleibt alles None."""

    def __init__(self):
        self._sperre, self._nv, self._griff, self._aus = threading.Lock(), None, None, False

    def _lade(self):
        if sys.platform == "win32":
            orte = ["nvml.dll", os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "NVIDIA Corporation", "NVSMI", "nvml.dll")]
            lade = C.WinDLL
        else:
            orte, lade = ["libnvidia-ml.so.1"], C.CDLL
        for ort in orte:
            try:
                nv = lade(ort)
                break
            except OSError:
                continue
        else:
            raise OSError("kein nvml")
        griff = C.c_void_p()
        nv.nvmlDeviceGetHandleByIndex_v2.argtypes = [C.c_uint, C.POINTER(C.c_void_p)]
        nv.nvmlDeviceGetMemoryInfo.argtypes = [C.c_void_p, C.POINTER(_NVMLMEMORY)]
        if nv.nvmlInit_v2() or nv.nvmlDeviceGetHandleByIndex_v2(0, C.byref(griff)):
            raise OSError("nvml antwortet nicht")
        self._nv, self._griff = nv, griff

    def messe(self) -> tuple[float | None, float | None]:
        with self._sperre:
            if self._aus:
                return None, None
            try:
                if self._nv is None:
                    self._lade()
                m = _NVMLMEMORY()
                if self._nv.nvmlDeviceGetMemoryInfo(self._griff, C.byref(m)):
                    return None, None
                return m.free / GB, m.total / GB
            except (OSError, AttributeError):
                self._aus = True  # keine NVIDIA-Karte: nicht alle paar Sekunden neu versuchen
                return None, None


_karte = _Grafikkarte()


def messe() -> Messung:
    try:
        ram = _ram()
    except Exception:  # Messen darf nie etwas aufhalten
        ram = (None, None, None)
    return Messung(*ram, *_karte.messe())


def helfer_passen(m: Messung, gewuenscht: int, abo: bool = False) -> int:
    """Wie viele Helfer der Schwarm jetzt starten darf; 0 heisst gar keinen. Unbekannt: so viele wie gewünscht."""
    frei = min((x for x in (m.ram_frei, m.zusage_frei) if x is not None), default=None)
    if frei is None:
        return gewuenscht
    je = HELFER_ABO_GB if abo else HELFER_GB
    platz = int((frei - RESERVE_GB) / je)
    return min(gewuenscht, platz) if platz >= 1 else 1 if frei >= KNAPP_GB + je else 0


def modell_passt(m: Messung, groesse_gb: float) -> bool:
    """Passt ein lokales Modell in Grafikkarte und Arbeitsspeicher zusammen? Was nicht auf die Karte geht, legt Ollama in den RAM."""
    if m.ram_frei is None or not groesse_gb:
        return True
    return groesse_gb * 1.15 + 0.5 <= max((m.vram_frei or 0) - 0.3, 0) + max(m.ram_frei - RESERVE_GB, 0)


def karte_frei_fuer_erkenner(m: Messung) -> bool:
    return m.vram_frei is None or m.vram_frei >= ERKENNER_GB


def eigener_verbrauch() -> float | None:
    """Was Morph samt Bühne, Claude Code und Helferfenstern belegt, in GB (eigener Speicher, ohne Geteiltes)."""
    try:
        kinder: dict[int, list[int]] = {}
        for pid, eltern in _prozesse():
            kinder.setdefault(eltern, []).append(pid)
        alle, offen = set(), [os.getpid()]
        while offen:
            p = offen.pop()
            if p not in alle:
                alle.add(p)
                offen += kinder.get(p, [])
        return sum(_privat(p) for p in alle) / GB
    except Exception:
        return None


def _prozesse() -> list[tuple[int, int]]:
    if sys.platform != "win32":
        aus = []
        for p in Path("/proc").iterdir():
            if p.name.isdigit():
                try:
                    aus.append((int(p.name), int((p / "stat").read_text().rsplit(")", 1)[1].split()[1])))
                except (OSError, ValueError, IndexError):
                    continue
        return aus

    class PROCESSENTRY32W(C.Structure):
        _fields_ = [("dwSize", C.c_uint32), ("cntUsage", C.c_uint32), ("th32ProcessID", C.c_uint32), ("th32DefaultHeapID", C.c_size_t), ("th32ModuleID", C.c_uint32),
                    ("cntThreads", C.c_uint32), ("th32ParentProcessID", C.c_uint32), ("pcPriClassBase", C.c_int32), ("dwFlags", C.c_uint32), ("szExeFile", C.c_wchar * 260)]
    k = C.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.argtypes, k.CreateToolhelp32Snapshot.restype = [C.c_uint32, C.c_uint32], C.c_void_p
    for f in (k.Process32FirstW, k.Process32NextW):
        f.argtypes, f.restype = [C.c_void_p, C.POINTER(PROCESSENTRY32W)], C.c_int
    k.CloseHandle.argtypes = [C.c_void_p]
    griff = k.CreateToolhelp32Snapshot(0x2, 0)
    aus, e = [], PROCESSENTRY32W()
    e.dwSize = C.sizeof(e)
    try:
        ok = k.Process32FirstW(griff, C.byref(e))
        while ok:
            aus.append((e.th32ProcessID, e.th32ParentProcessID))
            ok = k.Process32NextW(griff, C.byref(e))
    finally:
        k.CloseHandle(griff)
    return aus


def _privat(pid: int) -> int:
    if sys.platform != "win32":
        try:
            return sum(int(z.split()[1]) * 1024 for z in Path(f"/proc/{pid}/smaps_rollup").read_text().splitlines() if z.startswith(("Private_", "Swap:")))
        except (OSError, ValueError):
            return 0

    class ZAEHLER(C.Structure):  # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [("cb", C.c_uint32), ("PageFaultCount", C.c_uint32)] + [(n, C.c_size_t) for n in ("PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]
    k = C.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.argtypes, k.OpenProcess.restype = [C.c_uint32, C.c_int, C.c_uint32], C.c_void_p
    k.CloseHandle.argtypes = [C.c_void_p]
    k.K32GetProcessMemoryInfo.argtypes, k.K32GetProcessMemoryInfo.restype = [C.c_void_p, C.POINTER(ZAEHLER), C.c_uint32], C.c_int
    griff = k.OpenProcess(0x1000, 0, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not griff:
        return 0
    try:
        z = ZAEHLER()
        z.cb = C.sizeof(z)
        return z.PrivateUsage if k.K32GetProcessMemoryInfo(griff, C.byref(z), z.cb) else 0
    finally:
        k.CloseHandle(griff)


class Waechter:
    """Sieht alle paar Sekunden nach. entlaste(stufe, messung) gibt her, was geht; sage(stufe, messung) höchstens alle 15 Minuten."""

    def __init__(self, entlaste, sage, protokoll=None, eng=lambda: False, messen=messe, uhr=time.monotonic):
        self.entlaste, self.sage, self.protokoll, self.eng, self.messen, self.uhr = entlaste, sage, protokoll, eng, messen, uhr
        self.stufe, self.letzte = GUT, Messung()
        self._gesagt: dict[str, float] = {}
        self._geschrieben = -1e9
        self._ende = threading.Event()

    def start(self) -> None:
        threading.Thread(target=self._lauf, daemon=True, name="speicher").start()

    def ende(self) -> None:
        self._ende.set()

    def _lauf(self) -> None:
        while not self._ende.wait(TAKT_ENG_S if self.stufe != GUT or self._eng() else TAKT_S):
            try:
                self.schau()
            except Exception as e:  # der Wächter darf selbst nie stören
                self._schreibe("speicher_fehler", grund=repr(e)[:200])

    def _eng(self) -> bool:
        try:
            return bool(self.eng())
        except Exception:
            return False

    def schau(self) -> str:
        m = self.letzte = self.messen()
        stufe = VOLL if m.ram == VOLL else KNAPP if KNAPP in (m.ram, m.vram) else GUT
        vorher, self.stufe, jetzt = self.stufe, stufe, self.uhr()
        if stufe != vorher or jetzt - self._geschrieben >= SCHREIBEN_S:
            self._geschrieben = jetzt
            rund = {k: round(v, 2) for k, v in (("ram_frei", m.ram_frei), ("zusage_frei", m.zusage_frei), ("vram_frei", m.vram_frei), ("morph", eigener_verbrauch())) if v is not None}
            self._schreibe("speicher", stufe=stufe, **rund)
        if stufe == GUT:
            return stufe
        self.entlaste(stufe, m)
        if m.ram != GUT and jetzt - self._gesagt.get(stufe, -1e9) >= NOCHMALS_SAGEN_S:  # eine volle Grafikkarte allein ist kein Grund zur Sorge
            self._gesagt[stufe] = jetzt
            self.sage(stufe, m)
        return stufe

    def _schreibe(self, was: str, **mehr) -> None:
        if self.protokoll:
            self.protokoll.schreibe(was, **mehr)
