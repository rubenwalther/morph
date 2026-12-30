"""Runs every test file in a process of its own and repeats the red ones alone.

    uv run --with pytest python tests/run_all.py                 all files, half as many at once as
                                                                 the PC has cores
    uv run --with pytest python tests/run_all.py reflex card     only files with one of these words
    uv run --with pytest python tests/run_all.py --at-once 1     one after the other

In a single process the tests disturb each other: threads that one of them leaves behind slow down
those that run in real time. A file that is red beside others and green alone is listed as shaky.
The run is red if a file is red alone too, or cannot be repeated.

The reflex tests play whole games. The games have a clock of their own (tests/spielwelt.py), so a
slow machine plays the same game as a fast one. So that Python also goes through its sets in the
same order everywhere, every file gets the same hash seed; set PYTHONHASHSEED to try another one.
A few of them test threads and need the real clock. That is why the tests that failed in these files
get two more tries, and the run names them.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIMIT_S = 2700  # some of the files with a real browser take more than 20 minutes on a laptop
NOTHING_COLLECTED = 5  # pytest found no test: fine only if the file says why it leaves itself out
COUNTS = re.compile(r"(\d+) (passed|failed|skipped|errors?)")
FAILED = re.compile(r"^FAILED (\S.*?)(?: - .*)?$", re.M)
IN_REAL_TIME, MORE_TRIES = "reflex", 2  # in the name of the file


@dataclass(frozen=True)
class Outcome:
    """What one test file did in its own process."""

    file: Path
    is_green: bool
    counts: dict[str, int]
    seconds: float
    output: str


def run_file(file: Path, only: list[str] | None = None) -> Outcome:
    """only: the names of single tests, as pytest writes them ("tests/test_x.py::test_y")."""
    start = time.monotonic()
    chosen = only or [str(file)]
    command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *chosen]
    try:
        done = subprocess.run(
            command,
            cwd=HERE.parent,
            env={"PYTHONHASHSEED": "0", **os.environ},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=LIMIT_S,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as error:
        shown = error.stdout or b""
        text = shown if isinstance(shown, str) else shown.decode("utf-8", "replace")
        text += f"\nstopped after {LIMIT_S} s"
        return Outcome(file, False, {}, time.monotonic() - start, text)
    last_line = done.stdout.strip().rpartition("\n")[2]
    counts = {word.rstrip("s"): int(number) for number, word in COUNTS.findall(last_line)}
    left_out = done.returncode == NOTHING_COLLECTED and counts.get("skipped", 0) > 0
    is_green = done.returncode == 0 or left_out
    return Outcome(file, is_green, counts, time.monotonic() - start, done.stdout)


def play_again(red: Outcome) -> tuple[Outcome, list[str]]:
    """Give the failed tests of a file in real time two more tries: (the outcome, their names).

    Anything else that went wrong, an error or the time limit, stays red.
    """
    names = FAILED.findall(red.output)
    if IN_REAL_TIME not in red.file.stem or len(names) != red.counts.get("failed"):
        return red, []
    failed = names
    for _ in range(MORE_TRIES):
        again = run_file(red.file, failed)
        if again.is_green:
            passed = red.counts.get("passed", 0) + len(names)
            counts = {**red.counts, "passed": passed, "failed": 0}
            return Outcome(red.file, True, counts, red.seconds + again.seconds, again.output), names
        failed = FAILED.findall(again.output) or failed
    return red, []


def chosen_files(words: list[str]) -> list[Path]:
    """The largest first: otherwise the longest file would start last."""
    files = [
        file
        for file in HERE.glob("test_*.py")
        if not words or any(word in file.stem for word in words)
    ]
    return sorted(files, key=lambda file: file.stat().st_size, reverse=True)


def run_side_by_side(files: list[Path], at_once: int) -> list[Outcome]:
    outcomes = []
    with ThreadPoolExecutor(at_once) as pool:
        for future in as_completed([pool.submit(run_file, file) for file in files]):
            outcome = future.result()
            outcomes.append(outcome)
            state = "ok " if outcome.is_green else "RED"
            print(
                f"[{len(outcomes):3}/{len(files)}] {state} {outcome.file.stem}"
                f" ({outcome.seconds:.0f} s)",
                flush=True,
            )
    return outcomes


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0] if __doc__ else "")
    parser.add_argument("words", nargs="*", help="only files with one of these words in the name")
    parser.add_argument("--at-once", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    chosen = parser.parse_args(arguments)
    files = chosen_files(chosen.words)
    if not files:
        print("no test file with this name")
        return 2
    start = time.monotonic()
    outcomes = run_side_by_side(files, chosen.at_once)
    really_red, shaky, played_again = [], [], []
    for first in [outcome for outcome in outcomes if not outcome.is_green]:
        again = run_file(first.file)
        if again.is_green:
            shaky.append(again)
        else:
            again, names = play_again(again)
            played_again += names
            if not again.is_green:
                really_red.append(again)
        outcomes[outcomes.index(first)] = again
    for outcome in really_red:
        print(f"\n===== {outcome.file.name} =====\n{outcome.output[-6000:]}")
    total = {
        word: sum(outcome.counts.get(word, 0) for outcome in outcomes)
        for word in ("passed", "failed", "error", "skipped")
    }
    print(f"\n{len(files)} files in {(time.monotonic() - start) / 60:.0f} min:", end=" ")
    print(", ".join(f"{number} {word}" for word, number in total.items() if number))
    if shaky:
        print("red beside others, green alone:", ", ".join(red.file.stem for red in shaky))
    for name in played_again:
        print("green only at the second or third try alone:", name)
    if really_red:
        print("RED:", ", ".join(red.file.stem for red in really_red))
    return 1 if really_red else 0


if __name__ == "__main__":
    sys.exit(main())
