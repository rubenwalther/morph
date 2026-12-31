"""If a library takes the whole program down (code 3221225477), absturz.txt, absturz_buehne.txt or
absturz_app.txt says where the thread was in which it happened. Only file names and line numbers, no
texts.

faulthandler writes this, and on Windows it reports every exception a library raises, including
those COM catches itself right away: 0x80010108 (the other side is gone), 0x8001010d (not possible
right now). On one PC 31 of these were listed as "Windows fatal exception", 411 KB, without a single
crash. This cannot be turned off, and nothing can be filtered in the middle of a crash. So the
program cleans up the file while it is alive, because then it was not a crash: at the start for the
previous run, and every minute after that.
"""

from __future__ import annotations

import atexit
import contextlib
import os
import re
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import TextIO

MAX_CHARS = 120_000  # characters; the latest crashes are kept, about eight
# nothing may be added for this long before the file is touched: faulthandler may be writing
QUIET_S = 2.0
INTERVAL_S = 60.0
_SECTION_START = re.compile(r"(?m)^(?=--- |Windows fatal exception|Fatal Python error)")
_CODE = re.compile(r"Windows fatal exception: code 0x([0-9a-f]{8})", re.I)
_NO_GOODBYE = " (von COM, wohl abgefangen; das Programm endete danach ohne Abschied)"
_file = None


def _is_harmless(block: str) -> bool:
    """Does it have a code of COM and its relatives (0x8001....

    to 0x80FF....)? Real crashes have others: access violation, 0xc0000409, 0x80000003.
    """
    match = _CODE.match(block)
    return match is not None and 0x8001 <= int(match[1], 16) >> 16 <= 0x80FF


def _readable(block: str) -> str:
    """In a file of an older version, which wrote down every thread, the one in which it happened
    comes first; otherwise it is somewhere among thirty waiting ones.
    """
    heading, *threads = block.rstrip("\n").split("\n\n")
    return (
        "\n\n".join(
            [heading, *sorted(threads, key=lambda thread: not thread.startswith("Current thread"))]
        )
        + "\n"
    )


def clean(text: str, is_running: bool = False) -> str:
    """Keeps only what was a crash or may have been one, the oldest at the top.

    is_running: the last section belongs to the program that is still alive.
    """
    runs: list[list[str]] = []  # per start: its line, then everything after it
    for part in filter(None, _SECTION_START.split(text)):
        if part.startswith("--- Start") or not runs:
            runs.append([])
        runs[-1].append(part)
    kept_runs: list[str] = []
    for number, run in enumerate(runs, 1):
        is_current = is_running and number == len(runs)
        kept = [
            _readable(block)
            for block in run
            if not block.startswith("--- ") and not _is_harmless(block)
        ]
        # the last thing this program wrote, without saying goodbye: if nobody caught it after all,
        # it would not be mentioned anywhere
        if not is_current and _is_harmless(run[-1]):
            # every start comes by here, but the remark belongs there once
            kept.append(f"{run[-1].splitlines()[0].removesuffix(_NO_GOODBYE)}{_NO_GOODBYE}\n")
        if kept or is_current:
            kept_runs.append(
                "".join([block for block in run[:1] if block.startswith("--- ")] + kept)
            )
    newest: list[str] = []
    total = 0
    for part in reversed(kept_runs):
        if newest and total + len(part) > MAX_CHARS:
            break
        newest.append(part[:MAX_CHARS])
        total += len(newest[-1])
    return "".join(reversed(newest))


def clean_file(file: TextIO, is_running: bool = True) -> bool:
    """Rewrites the open file if there is something to remove.

    faulthandler continues writing to the same file.
    """
    size = os.fstat(file.fileno()).st_size
    text = Path(file.name).read_text(encoding="utf-8", errors="replace")
    if (cleaned := clean(text, is_running)) == text:
        return False
    if is_running:
        time.sleep(QUIET_S)
        if os.fstat(file.fileno()).st_size != size:
            return False
    file.seek(0)
    file.truncate()
    file.write(cleaned)
    file.flush()
    return True


def _watch(file: TextIO) -> None:
    while True:
        time.sleep(INTERVAL_S)
        # being read by another program, or Morph is shutting down
        with contextlib.suppress(OSError, ValueError):
            clean_file(file)


def enable(path: Path) -> None:
    """From now on a crash leaves its trace here. Without it the program runs just the same."""
    global _file
    import faulthandler

    try:
        file = open(path, "a", encoding="utf-8")  # noqa: SIM115  stays open while Morph is running
        with contextlib.suppress(OSError, ValueError):
            clean_file(file, is_running=False)
        file.write(f"--- Start {time.strftime('%d.%m.%Y %H:%M:%S')}\n")
        file.flush()
        # Never all threads: the others go on running while this is written, and on Windows it is
        # written for every exception that COM catches. One of them then reads a frame that is gone
        # by then, and the log itself has brought the program down (2026-12-30)
        faulthandler.enable(file, all_threads=False)
        _file = file
    except (OSError, ValueError, RuntimeError):
        return
    atexit.register(finish)
    if sys.platform == "win32":  # only there does faulthandler also report what gets caught
        threading.Thread(target=_watch, args=(file,), daemon=True, name="absturz").start()


def finish() -> None:
    """The program ends by itself: whatever is still in there was not a crash."""
    global _file
    file, _file = _file, None
    if file is not None:
        with contextlib.suppress(OSError, ValueError):
            file.write("--- Ende\n")
            file.flush()
