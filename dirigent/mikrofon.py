"""Welche Mikrofone da sind und welches Windows gerade als Standard nimmt.

PortAudio (sounddevice) liest die Geräte nur einmal beim Start: Ein neu angestecktes Mikrofon gibt es für das Programm nicht, bis es
neu anfängt. Windows selbst weiss es sofort (winmm). Darum fragt die Wache Windows alle zwei Sekunden und meldet jede Änderung;
`neu_einlesen` lässt PortAudio danach neu beginnen. Die Namen sind dieselben wie dort (Windows kürzt sie auf 31 Zeichen).
"""
from __future__ import annotations

import sys
import threading
import time

TAKT_S = 2.0
SPERRE = threading.RLock()  # hält, wer PortAudio neu beginnt oder eine Wiedergabe startet: beides zugleich stürzt ab


def da() -> tuple[tuple[str, ...], str] | None:
    """(Namen aller Mikrofone, Name des Standards). None: Windows antwortet nicht (oder es ist kein Windows)."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Caps(ctypes.Structure):
        _fields_ = [("mid", wintypes.WORD), ("pid", wintypes.WORD), ("version", wintypes.UINT), ("name", wintypes.WCHAR * 32),
                    ("formate", wintypes.DWORD), ("kanaele", wintypes.WORD), ("frei", wintypes.WORD)]
    try:
        winmm, namen = ctypes.windll.winmm, []
        for i in range(winmm.waveInGetNumDevs()):
            c = Caps()
            namen.append(c.name.strip() if winmm.waveInGetDevCapsW(ctypes.c_size_t(i), ctypes.byref(c), ctypes.sizeof(c)) == 0 else "")
        nr, flags = wintypes.DWORD(0xFFFFFFFF), wintypes.DWORD()  # DRVM_MAPPER_PREFERRED_GET an WAVE_MAPPER
        for mapper in (0xFFFFFFFF, -1):  # auf 64 Bit ist WAVE_MAPPER die 32-Bit-Zahl; -1 zur Sicherheit als zweiter Versuch
            if winmm.waveInMessage(ctypes.c_void_p(mapper), 0x2015, ctypes.byref(nr), ctypes.byref(flags)) == 0 and nr.value < len(namen):
                break
        return tuple(namen), namen[nr.value] if nr.value < len(namen) else ""
    except (OSError, AttributeError, ValueError):
        return None


def neu_einlesen() -> None:
    """PortAudio neu beginnen, damit es neue Geräte sieht. Vorher müssen alle Ströme zu sein, auch die Wiedergabe."""
    import sounddevice as sd
    try:
        sd._terminate()
    except Exception:  # schon zu, weil der letzte Anfang scheiterte: Sonst ginge danach nie wieder etwas, auch keine Stimme
        pass
    sd._initialize()


class Wache:
    """Meldet Änderungen, sobald sie zweimal nacheinander gleich gelesen wurden (Windows meldet ein Headset in mehreren Schritten)."""

    def __init__(self, melde, lies=da):
        self.melde, self.lies = melde, lies
        self.stand = lies()
        self._eben = self.stand

    def pruefe(self) -> bool:
        neu = self.lies()
        if neu is None or neu != self._eben:
            self._eben = neu if neu is not None else self._eben
            return False
        if neu == self.stand:
            return False
        vorher, self.stand = self.stand or ((), ""), neu
        self.melde([n for n in neu[0] if n and n not in vorher[0]], [n for n in vorher[0] if n and n not in neu[0]], neu[1])
        return True

    def start(self) -> None:
        def lauf():
            while True:
                time.sleep(TAKT_S)
                try:
                    self.pruefe()
                except Exception:  # die Wache darf nie sterben, nur weil ein Treiber gerade umbaut
                    pass
        if self.stand is not None:
            threading.Thread(target=lauf, daemon=True, name="mikrofon-wache").start()


def gleich(a: str, b: str) -> bool:
    """Dasselbe Gerät? Windows kürzt Namen je nach Schnittstelle auf 31 Zeichen."""
    return a[:31].strip().lower() == b[:31].strip().lower()


def finde(gesagt: str, namen) -> str:
    """Der Name, der am besten zum Gesagten passt ("Webcam", "das Headset"), sonst leer."""
    worte = [w for w in gesagt.lower().replace("-", " ").split() if len(w) > 2]
    punkte = {n: sum(w in n.lower().replace("-", " ") for w in worte) for n in namen if n}
    bestes = max(punkte, key=punkte.get, default="")
    return bestes if bestes and punkte[bestes] and list(punkte.values()).count(punkte[bestes]) == 1 else ""
