"""Which microphones are there and which one does Windows take as the default right now.

PortAudio (sounddevice) reads the devices only once at the start: a newly plugged-in microphone does
not exist for the program until it starts anew. Windows itself knows at once (winmm). That is why
the watch asks Windows every two seconds and reports every change; `read_anew` then lets PortAudio
start anew. The names are the same as there (Windows cuts them to 31 characters).
"""

from __future__ import annotations

import contextlib
import sys
import threading
import time
from collections.abc import Callable, Iterable, Iterator

LOOK_EVERY_S = 2.0
_PORTAUDIO_LOCK = threading.RLock()


@contextlib.contextmanager
def exclusive_portaudio() -> Iterator[None]:
    """For restarting PortAudio or starting a playback: both at the same time would crash."""
    with _PORTAUDIO_LOCK:
        yield


def connected_inputs() -> tuple[tuple[str, ...], str] | None:
    """(names of all microphones, name of the default one).

    None: Windows does not answer (or it is not Windows).
    """
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Caps(ctypes.Structure):
        _fields_ = [
            ("mid", wintypes.WORD),
            ("pid", wintypes.WORD),
            ("version", wintypes.UINT),
            ("name", wintypes.WCHAR * 32),
            ("formats", wintypes.DWORD),
            ("channels", wintypes.WORD),
            ("reserved", wintypes.WORD),
        ]

    try:
        winmm, names = ctypes.windll.winmm, []
        for i in range(winmm.waveInGetNumDevs()):
            caps = Caps()
            names.append(
                caps.name.strip()
                if winmm.waveInGetDevCapsW(
                    ctypes.c_size_t(i), ctypes.byref(caps), ctypes.sizeof(caps)
                )
                == 0
                else ""
            )
        # DRVM_MAPPER_PREFERRED_GET to WAVE_MAPPER
        number, flags = wintypes.DWORD(0xFFFFFFFF), wintypes.DWORD()
        # on 64 bits WAVE_MAPPER is the 32-bit number; -1 as a second try to be safe
        for mapper in (0xFFFFFFFF, -1):
            if winmm.waveInMessage(
                ctypes.c_void_p(mapper), 0x2015, ctypes.byref(number), ctypes.byref(flags)
            ) == 0 and number.value < len(names):
                break
        return tuple(names), names[number.value] if number.value < len(names) else ""
    except (OSError, AttributeError, ValueError):
        return None


def read_anew() -> None:
    """Start PortAudio anew so that it sees new devices.

    All streams have to be closed before, the playback too.
    """
    import sounddevice as sd

    # already closed because the last start failed: otherwise nothing would ever work again
    # afterwards, no voice either
    with contextlib.suppress(Exception):
        sd._terminate()
    sd._initialize()


class InputWatch:
    """Reports changes as soon as they were read the same way twice in a row (Windows reports a
    headset in several steps).
    """

    def __init__(
        self,
        report: Callable[[list[str], list[str], str], object],
        read: Callable[[], tuple[tuple[str, ...], str] | None] = connected_inputs,
    ) -> None:
        self.report, self.read = report, read
        self.state = read()
        self._just_read = self.state

    def check(self) -> bool:
        new = self.read()
        if new is None or new != self._just_read:
            self._just_read = new if new is not None else self._just_read
            return False
        if new == self.state:
            return False
        before, self.state = self.state or ((), ""), new
        self.report(
            [name for name in new[0] if name and name not in before[0]],
            [name for name in before[0] if name and name not in new[0]],
            new[1],
        )
        return True

    def start(self) -> None:
        def run() -> None:
            while True:
                time.sleep(LOOK_EVERY_S)
                # the watch must never die only because a driver is rebuilding something right now
                with contextlib.suppress(Exception):
                    self.check()

        if self.state is not None:
            threading.Thread(target=run, daemon=True, name="mikrofon-wache").start()


def same_device(first: str, second: str) -> bool:
    """The same device? Windows cuts names to 31 characters depending on the interface."""
    return first[:31].strip().lower() == second[:31].strip().lower()


def find(said: str, names: Iterable[str]) -> str:
    """The name that fits best to what was said ("Webcam", "das Headset"), otherwise empty."""
    words = [word for word in said.lower().replace("-", " ").split() if len(word) > 2]
    points = {
        name: sum(word in name.lower().replace("-", " ") for word in words)
        for name in names
        if name
    }
    best = max(points, key=lambda name: points[name], default="")
    return best if best and points[best] and list(points.values()).count(points[best]) == 1 else ""
