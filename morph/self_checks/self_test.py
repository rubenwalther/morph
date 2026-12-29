""" "Prüf dich" ("Check yourself"): Morph tests by itself on the real PC what works, and writes a
report that the user can send.

Why: it is built under Linux, and most of it runs for the first time on the user's PC. The user used
to find the mistakes while using it. Now they say one sentence, watch for about a minute and have a
file (pruefbericht.txt in the data folder). Without Claude, without quota.

Nothing of the user's is touched: it only clicks and types in its own test window
(self_test_window.py) and only while that is in front (Bench.make_sure), and draws on a second stage
of its own. Clipboard, mouse and windows are afterwards as before; what cannot be put back safely is
not touched. The report contains no titles of other windows, no spoken sentences, no keys and no
names (Cleaner).

Each check runs by itself in a thread of its own with a time limit: if it crashes or hangs, the
report says so with the place in the code, and it is the turn of the next one. A new check only
needs a function and its name in texts.py ("kon.s.n.kopieren"):

    @check("kopieren", limit=8)            # by_hand=True if it needs mouse or keyboard: then the
    test window is in front and the mouse is free
    def _copying(bench):
        bench.expect(..., "Warum es nicht geht")    # otherwise raise Fails(...) or Skipped(...)
        return "120 ms"                       # what the report says about it

What it needs it gets from the bench: bench.window, bench.stage, bench.curtain, bench.tools (with a
stage and a board of its own), bench.eyes, bench.click, bench.wait, bench.afterwards.
"""

from __future__ import annotations

import base64
import contextlib
import datetime as dt
import difflib
import hashlib
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, cast

from .. import __version__
from ..app import app_link
from ..common import configuration
from ..common.event_log import EventLog, kind_of, place_of
from ..common.texts import TEXTS, T, current_language, placeholders
from .self_test_window import (
    BACKGROUND,
    BUTTON,
    FIELD,
    ICON,
    PASSWORD,
    TARGET,
    TITLE,
    SelfTestWindow,
    empty_area,
)

WORKS, FAILS, SKIPPED = "geht", "geht_nicht", "ausgelassen"
REPORT, PREVIOUS = "pruefbericht.txt", "pruefbericht-vorher.txt"
TOTAL_S = 110.0  # after that no check begins any more: the user watches for two minutes at most
# for this long the mouse has to rest before it takes it (like shared_mouse.MAUS_RUHE_S)
REST_S = 0.6
PATIENCE_S = 8.0  # for this long it waits for that
ANNOUNCEMENT_S = 4.0  # for this long the first sentence stays in the speech bubble at least
VOICE_S, DRAWING_S = 16.0, 8.0  # for this long the first sound and a board may take at most
# this long after pasting it puts the old content back here (otherwise toolbox.text_restore_s)
RESTORE_S = 1.0
# placeholders in which there is a number of its own
MEASURED = {
    "ab",
    "b",
    "bilder",
    "code",
    "de",
    "en",
    "gb",
    "h",
    "ist",
    "ms",
    "n",
    "nr",
    "prozent",
    "px",
    "s",
    "schwelle",
    "soll",
    "ton",
    "x",
    "y",
}
MANY, FEW = 300, 40  # this many pixels show a drawing, this few are none
# this far a click may be beside the middle of the target (the image for Claude is smaller than the
# screen)
CLICK_PX = 6.0
MOVED_PX = 40  # no mouse wanders further by itself: then the user has it in their hand
FRAMES_PER_S = 20.0  # below that the model stutters
# then the processor calculates the images
SOFTWARE = re.compile(r"swiftshader|basic render|llvmpipe|software", re.I)
TEXT = "Grüezi, Äpfel für 5 € à point: 100% [ok] {x} \\ @ # ~ é ç\nzweite Zeile\n\nvierte Zeile"
BEFORE = "Morph Selbsttest: Das lag vorher in der Zwischenablage. Äöü"
MODEL = {
    "form": "modell",
    "text": "Selbsttest",
    "teile": [
        {
            "art": "zylinder",
            "punkte": [[-3, 0, 0], [3, 0, 0]],
            "r": 1.6,
            "text": "Gehäuse",
            "glas": True,
        },
        {
            "art": "zylinder",
            "punkte": [[-3.6, 0, 0], [3.6, 0, 0]],
            "r": 0.3,
            "text": "Welle",
            "farbe": "gelb",
        },
        {
            "art": "schaufeln",
            "punkte": [[-2.4, 0, 0], [-1.9, 0, 0]],
            "r": 0.3,
            "r2": 1.4,
            "anzahl": 18,
            "text": "Fan",
        },
        {
            "art": "zahnrad",
            "punkte": [[0.2, 0, 0], [0.8, 0, 0]],
            "r": 1.2,
            "anzahl": 22,
            "text": "Zahnrad",
        },
        {"art": "kugel", "punkte": [[2.2, 0, 0]], "r": 0.8, "text": "Kern"},
    ],
}
SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200"><rect width="320" '
    'height="200" fill="#ff00aa"/><text x="20" y="40" font-size="24">Test</text></svg>'
)


# -- what can come out ----------------------------------------------------------------------------
class Fails(Exception):
    """Checked, and it does not work. The text is the reason for the report."""


class Skipped(Exception):
    """Cannot be checked here right now. The text says why."""


class Over(Exception):
    """Emergency stop, or the time limit of this check is over: touch nothing any more."""


class NoCard:
    """Instead of the approval: in the test nobody asks anything.

    If a card came all the same, exactly that is the finding.
    """

    reason, wish, had_to_wait, countdown_s = "", "", False, 3.0

    def ask(self, *a: object, **kw: object) -> bool:
        raise Fails(T("kon.s.f.karte"))

    countdown = ask


@dataclass
class Result:
    name: str
    state: str
    seconds: float = 0.0
    text: str = ""
    place: str = ""
    word: str = ""  # what it was, for the log (keyword_for)


@dataclass(frozen=True)
class Check:
    name: str
    does: Callable[[Bench], object]  # returns the text for the report
    limit: float = 10.0
    # needs mouse or keyboard: comes at the end, and only while the user does not need them
    by_hand: bool = False


CHECKS: list[Check] = []


def check(
    name: str, limit: float = 10.0, by_hand: bool = False
) -> Callable[[Callable[[Bench], object]], Callable[[Bench], object]]:
    def add(does: Callable[[Bench], object]) -> Callable[[Bench], object]:
        CHECKS.append(Check(name, does, limit, by_hand))
        return does

    return add


# -- what it was, in one word ---------------------------------------------------------------------
def _templates() -> list[tuple[int, str, re.Pattern]]:
    """(length without placeholders, keyword, pattern) for every sentence with which a check fails,
    the way T says it right now, in both languages.
    """
    found = []
    for key in filter(re.compile(r"kon\.(?:s\.f|ein)\.").match, TEXTS):
        for language in ("de", "en"):
            parts = re.split(
                r"\x00(\w+)\x00",
                T(
                    key,
                    language,
                    **{
                        placeholder: f"\x00{placeholder}\x00"
                        for placeholder in placeholders(TEXTS[key][0])
                    },
                ),
            )
            pattern, seen = "", set()
            for i, part in enumerate(parts):
                pattern += (
                    re.escape(part)
                    if i % 2 == 0
                    else f"(?P={part})"
                    if part in seen
                    else f"(?P<{part}>.+?)"
                    if any(parts[i + 1 :])
                    else f"(?P<{part}>\\S+)"
                )
                seen |= {part} if i % 2 else set()
            found.append(
                (sum(map(len, parts[::2])), key.rsplit(".", 1)[-1], re.compile(pattern, re.S))
            )
    return sorted(found, key=lambda entry: -entry[0])


def keyword_for(text: str) -> str:
    """Which sentence it was, never what is in it: "klick nr=2 px=14".

    Only the name of the template and numbers it has measured itself: a microphone, a title or a
    line in the terminal are nobody's business.
    """
    for _, word, pattern in _templates():
        if match := pattern.match(text):
            return " ".join(
                [
                    word,
                    *(
                        f"{key}={value}"
                        for key, value in sorted(match.groupdict().items())
                        if key in MEASURED
                        and re.fullmatch(r"-?\d{1,6}(?:[.,]\d{1,3})?", value or "")
                    ),
                ]
            )
    return (
        match[1]
        if (match := re.match(r"([A-Z]\w*(?:Error|Exception|Warning|Expired|Exit)): ", text))
        else "unbekannt"
    )


# -- where in the code ----------------------------------------------------------------------------
def _chain(frames: list) -> str:
    """The check and the last two places of our own, from the outside to the inside:
    "self_test.py:300 _click > windows.py:650 move > windows.py:667 _move".
    """
    own = [
        (Path(code.co_filename).name, line, code.co_name)
        for code, line in frames
        if configuration.PACKAGE in Path(code.co_filename).parents
    ]
    own = [entry for entry in own if entry[2] not in ("tue", "soll")] or own
    return " > ".join(
        f"{file}:{line} {name}"
        for file, line, name in (own if len(own) <= 3 else [own[0], *own[-2:]])
    )


def trace(error: BaseException) -> str:
    tb, frames = error.__traceback__, []
    while tb is not None:
        frames.append((tb.tb_frame.f_code, tb.tb_lineno))
        tb = tb.tb_next
    return _chain(frames) or place_of(error)


def trace_now(thread: threading.Thread) -> str:
    """Where a hanging thread is right now."""
    frame, frames = sys._current_frames().get(thread.ident or 0), []
    while frame is not None:
        frames.append((frame.f_code, frame.f_lineno))
        frame = frame.f_back
    return _chain(frames[::-1])


# -- reading images -------------------------------------------------------------------------------
def spot(pixels: Any, colour: Any, offset: tuple[int, int] = (0, 0)) -> tuple[float, float] | None:
    """The middle of all pixels in roughly this colour; None if there are too few.

    pixels: [row, column, RGB]; offset: where it begins in the whole image.
    """
    import numpy as np

    there = (np.abs(pixels.astype(np.int16) - np.array(colour, np.int16)) <= 70).all(axis=2)
    ys, xs = np.nonzero(there)
    return (float(xs.mean()) + offset[0], float(ys.mean()) + offset[1]) if len(xs) >= 16 else None


def different(pixels: Any, ground: Any) -> int:
    """How many pixels clearly stand out from the background."""
    import numpy as np

    return int(
        (np.abs(pixels.astype(np.int16) - np.array(ground, np.int16)).max(axis=2) > 40).sum()
    )


# -- clipboard: put it back exactly or do not touch it at all -------------------------------------
FROM_WINDOWS = {2, 17}  # CF_BITMAP and CF_DIBV5 are made by Windows from CF_DIB by itself
MAX_IMAGE = 80_000_000


def _save_image(clipboard: Any) -> dict | None:
    """A copied image (Win+Shift+S) together with its named formats; None if there is something with
    it that cannot be copied.
    """
    with clipboard._opened() as (C, k32, u32):
        saved: dict = {"dazu": {}}
        for number, name in clipboard._formats(C, u32):
            if (
                number in FROM_WINDOWS
                or name in clipboard.PROTECTION
                or name.startswith(clipboard.IRRELEVANT)
            ):
                continue
            # files, Excel, metafiles: rather do not touch at all
            if number != clipboard.CF_DIB and not name:
                return None
            handle = u32.GetClipboardData(number)
            size = k32.GlobalSize(handle) if handle else 0
            pointer = k32.GlobalLock(handle) if 0 < size <= MAX_IMAGE else None
            if not pointer:
                return None
            try:
                raw = C.string_at(pointer, size)
            finally:
                k32.GlobalUnlock(handle)
            if number == clipboard.CF_DIB:
                saved["dib"] = raw
            else:
                saved["dazu"][name] = raw
        return saved if "dib" in saved else None


def save_clipboard(clipboard: Any) -> tuple[str, object]:
    """What the user has copied: ("leer", None), ("text", ...), ("reich", ...) as in clipboard.read,
    or ("bild", ...). Skipped if it cannot be put back safely.
    """
    kind, content = clipboard.read()
    if kind == "anderes":
        kind, content = "bild", _save_image(clipboard)
        if content is None:
            raise Skipped(T("kon.s.a.ablage"))
    return kind, content


def _same(before: Any, now: Any) -> bool:
    """Bytes may be longer at the end: Windows rounds the size up when copying."""
    if isinstance(before, dict) and isinstance(now, dict):
        return before.keys() == now.keys() and all(
            _same(value, now[key]) for key, value in before.items()
        )
    return (
        now[: len(before)] == before
        if isinstance(before, bytes) and isinstance(now, bytes)
        else before == now
    )


def restore_clipboard(clipboard: Any, kind: str, content: Any) -> None:
    if kind == "leer":
        clipboard.clear()
    elif kind == "text":
        clipboard.set_text(content)
    elif kind == "reich":
        clipboard.set_rich_text(content)
    else:
        clipboard.set_content(
            clipboard.CF_DIB, content["dib"], private=True, extras=content["dazu"]
        )
    if not _same(
        {"art": kind, "inhalt": content},
        dict(zip(("art", "inhalt"), save_clipboard(clipboard), strict=False)),
    ):
        raise OSError(T("kon.s.f.ablage_anders"))


# -- the bench: what a check may touch ------------------------------------------------------------
class Bench:
    """morph: the main program (__main__.Dirigent).

    Window, stage and tools are made at the first use and belong only to the test.
    """

    def __init__(self, morph: Any) -> None:
        from ..desktop import clipboard, uia

        self.morph, self.config, self.windows, self.uia, self.clipboard = (
            morph,
            morph.config,
            morph.windows,
            uia,
            clipboard,
        )
        self.hand, self.hands, self.stop = morph.hand, morph.hands, morph.stop
        self.data = configuration.data_folder()
        self.announced_at = time.monotonic()
        # the user reached for the mouse during this check; they did it twice, it is theirs
        self.was_taken = self.mouse_gone = False
        # BGR; the stage measures what the background really looks like
        self.ground: tuple[int, ...] = BACKGROUND[::-1]
        self.facts: dict[str, str] = {}  # for the facts at the end of the report
        self.leftovers: list[str] = []  # what could not be put back
        self._parts: dict[str, Any] = {}
        self._broken: dict[str, str] = {}
        self._cleanups: list[Callable[[], object]] = []
        self._teardown: list[Callable[[], object]] = []
        self._lies_on: int | None = None
        self._sample: tuple | None = None
        self._mouse = self._front = None
        self._settings = self._settings_now()

    # -- stopping, waiting, clearing up -----------------------------------------------------------
    def check_stop(self) -> None:
        if self.stop.is_set() or getattr(threading.current_thread(), "is_over", False):
            raise Over

    def sleep(self, seconds: float) -> None:
        self.wait(lambda: False, seconds)

    def wait(
        self, condition: Callable[[], Any], seconds: float = 2.0, interval: float = 0.03
    ) -> Any:
        """Until the condition gives something (that is returned) or the time is over (then False).

        An emergency stop takes effect at once.
        """
        deadline = time.monotonic() + seconds
        while True:
            self.check_stop()
            if result := condition():
                return result
            if time.monotonic() >= deadline:
                return False
            time.sleep(interval)

    def expect(self, is_right: object, reason: str) -> None:
        if not is_right:
            raise Fails(reason)

    def afterwards(self, action: Callable[[], object]) -> None:
        """Clear up after this check, however it ends.

        Must not build on bench.check_stop or bench.wait: it clears up after "Stopp" all the same.
        """
        self._cleanups.append(action)

    def at_the_end(self, action: Callable[[], object]) -> None:
        self._teardown.append(action)

    def clear_up(self) -> None:
        self._work_off(self._cleanups)

    def _work_off(self, steps: list) -> None:
        """The last one first, each step by itself and with a time limit."""
        while steps:
            action = steps.pop()
            errors: list[str] = []

            def run(action: Callable[[], object] = action, errors: list[str] = errors) -> Any:
                try:
                    action()
                except Exception as error:  # noqa: BLE001  the next step comes all the same
                    errors.append(f"{type(error).__name__}: {error} ({trace(error)})")

            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            thread.join(5.0)
            if thread.is_alive():
                errors.append(T("kon.s.f.haengt", s=5, wo=trace_now(thread)))
            self.leftovers += errors

    def _once(self, what: str, build: Callable[[], Any]) -> Any:
        """Build it once.

        If it did not work, the next checks say so right away instead of waiting again.
        """
        if what in self._parts:
            return self._parts[what]
        if what in self._broken:
            raise Skipped(self._broken[what])
        self._broken[what] = T(f"kon.s.a.ohne_{what}")
        self._parts[what] = build()
        del self._broken[what]
        return self._parts[what]

    # -- its own window ---------------------------------------------------------------------------
    @property
    def window(self) -> SelfTestWindow:
        window: SelfTestWindow = self._once("fenster", self._new_window)
        return window

    def _new_window(self) -> SelfTestWindow:
        self._front, self._mouse = self.hands.front_handle(), self.hand.cursor()
        self.at_the_end(self._back_to_front)
        window = SelfTestWindow()
        self.at_the_end(window.close)
        window.show_page(self._hint())
        self.place(self.screen_number, window)
        # the user's figure on top again: that is where they see how far it has got
        self.morph.report_screen()
        return window

    def _hint(self, extra: str = "") -> str:
        key = self.config["tasten"]["stopp"]
        return T(
            "kon.s.fenster", taste=T(f"taste.{key}") if f"taste.{key}" in TEXTS else key.upper()
        ) + (f"  {extra}" if extra else "")

    @property
    def screen_number(self) -> int:
        """The screen on which it otherwise works: chosen or below the mouse, the same one for the
        whole test.
        """
        if "schirm" not in self._parts:
            self._parts["schirm"] = self.morph.eyes.work_screen_number()
        return int(self._parts["schirm"])

    def place(self, number: int, window: SelfTestWindow | None = None) -> None:
        """The test window over the whole work area of a screen: then nothing of the user's lies
        below it that a click would hit.
        """
        target_window = window or self.window
        left, top, right, bottom = self.windows.monitors()[number]["arbeit"]
        self._lies_on = number
        # on a screen with a different scaling the window adjusts itself once more
        for _ in range(3):
            self.windows.set_rect(target_window.hwnd, left, top, right - left, bottom - top)
            if self.wait(
                lambda: (
                    abs((state := target_window.state())["breite"] * state["dpr"] - (right - left))
                    < 12
                ),
                1.0,
                0.1,
            ):
                return
        raise Fails(T("kon.s.f.fenster_gross", nr=number + 1))

    def over_everything(self) -> list[tuple[int, int, int, int]]:
        """For this check the test window over all screens: then there is the same calm background
        everywhere. Returns their work areas.
        """
        window, areas = self.window, [monitor["arbeit"] for monitor in self.windows.monitors()]
        left, top, right, bottom = areas[self.screen_number]
        self.afterwards(
            lambda: self.windows.set_rect(window.hwnd, left, top, right - left, bottom - top)
        )
        self._lies_on = None  # afterwards "take_mouse" puts it exactly in its place again
        x, y, x2, y2 = (
            pick(area[k] for area in areas) for k, pick in enumerate((min, min, max, max))
        )
        self.windows.set_rect(window.hwnd, x, y, x2 - x, y2 - y)

        def is_covered(area: tuple[int, int, int, int]) -> bool:
            few = (area[2] - area[0]) * (area[3] - area[1]) / 9 * 0.4
            return different(self.raw(area)[::3, ::3], self.ground) < few

        for number, area in enumerate(areas, 1):
            self.expect(
                self.wait(partial(is_covered, area), 1.5, 0.05),
                T("kon.s.f.fenster_gross", nr=number),
            )
        return areas

    def frame(self) -> tuple[int, int, int, int]:
        rect = self.windows.visible_frame(self.window.hwnd)
        return rect.left, rect.top, rect.right, rect.bottom

    def move_to_screen(self, x: float, y: float, state: dict | None = None) -> tuple[int, int]:
        """A point of the test window in real pixels."""
        left, top, _, _ = self.frame()
        dpr = (state or self.window.state())["dpr"]
        return round(left + x * dpr), round(top + y * dpr)

    def middle(self, what: str) -> tuple[int, int]:
        """The middle of "feld", "passwort", "knopf" or "ziel" in real pixels."""
        state = self.window.state()
        x, y, width, height = state[what]
        return self.move_to_screen(x + width / 2, y + height / 2, state)

    def blocked(self) -> list[tuple[int, int, int, int]]:
        """Where blocked windows lie, also those below the test window: there every image for Claude
        is black (eyes.black_areas). Its own log is one of them.
        """
        from ..safety.gatekeeper import why_blocked

        return [
            (window.left - 8, window.top - 8, window.right + 8, window.bottom + 8)
            for window in self.morph.eyes.fetch_windows()
            if not window.minimized and why_blocked(window.process, window.title, self.config.rules)
        ]

    def free_of_blocked(self, area: tuple[int, int, int, int], blocked: list | None = None) -> bool:
        return not any(
            area[0] < box[2] and area[2] > box[0] and area[1] < box[3] and area[3] > box[1]
            for box in (self.blocked() if blocked is None else blocked)
        )

    def bright_ground(self) -> tuple[int, int, int, int]:
        """A piece of the empty background with no blocked window below it; the largest that can be
        found, first around the middle.
        """
        (left, top, right, bottom), blocked = self.free_ground(), self.blocked()
        if self.free_of_blocked((left, top, right, bottom), blocked):
            return left, top, right, bottom
        for width, height in ((420, 260), (300, 190), (200, 130)):
            if width > right - left or height > bottom - top:
                continue
            places = [
                (x, y, x + width, y + height)
                for x in {*range(left, right - width, 24), right - width}
                for y in {*range(top, bottom - height, 24), bottom - height}
            ]
            if fitting := [area for area in places if self.free_of_blocked(area, blocked)]:
                return min(
                    fitting,
                    key=lambda area: math.dist(
                        ((area[0] + area[2]) / 2, (area[1] + area[3]) / 2),
                        ((left + right) / 2, (top + bottom) / 2),
                    ),
                )
        raise Skipped(T("kon.s.a.verdeckt"))

    def free_ground(self) -> tuple[int, int, int, int]:
        state = self.window.state()
        left, top, right, bottom = empty_area(state["breite"], state["hoehe"])
        return *self.move_to_screen(left, top, state), *self.move_to_screen(right, bottom, state)

    # -- mouse and keyboard, only in its own window -----------------------------------------------
    def take_mouse(self) -> None:
        """Before every check with mouse or keyboard: wait until the talk key is up and the mouse
        rests, then bring the test window to the front.
        """
        hand = self.hand
        hand.release()
        key = getattr(self.morph, "talk_key", lambda: False)
        if not self.wait(lambda: not key() and hand.moved_ago() >= REST_S, PATIENCE_S):
            self.mouse_gone = True
            raise Skipped(T("kon.s.a.maus"))
        hwnd = self.window.hwnd
        if self._lies_on != self.screen_number:
            self.place(self.screen_number)
        self.expect(
            self.wait(lambda: self.windows.bring_to_front(hwnd), 2.0, 0.2), T("kon.s.f.nicht_vorn")
        )
        hand.remember_mouse()

    def make_sure(self, hwnd: int | None = None) -> None:
        """Before every click and every key: only while the test window (or its own terminal, hwnd)
        is in front. Otherwise it would hit a program of the user's.
        """
        self.check_stop()
        if self.windows.user32.GetForegroundWindow() != (hwnd or self.window.hwnd):
            raise Fails(T("kon.s.f.fremd_vorn"))

    def click(self, x: int, y: int) -> None:
        self.make_sure()
        self.hand.click(x, y, "left_click")

    def kinds(self) -> list[str]:
        """What arrived in the test window, one after the other: "runter", "hoch", "esc"."""
        return [event["art"] for event in self.window.state()["ereignisse"]]

    def mouse_up(self) -> None:
        """If the mouse button stayed down, the next movement would drag something along."""
        if self.windows.user32.GetAsyncKeyState(1) & 0x8000:
            self.windows._send([self.windows._mouse(0x0004)])

    @contextlib.contextmanager
    def stop_rehearsal(self) -> Iterator[threading.Event]:
        """Meanwhile a press of the stop key is only a rehearsal: it arrives the same way as always
        but stops nothing. A spoken "Stopp" still counts.
        """
        morph, arrived = self.morph, threading.Event()
        real, own = morph.emergency_stop, "emergency_stop" in vars(morph)

        def rehearse(**options: Any) -> None:
            # from the key loop, not from the ear
            if not arrived.is_set() and sys._getframe(1).f_code.co_name in (
                "_watch_keys",
                "stop_key",
            ):
                arrived.set()
                return
            real(**options)

        morph.emergency_stop = rehearse
        try:
            yield arrived
        finally:
            if own:
                morph.emergency_stop = real
            else:
                del morph.emergency_stop  # the method of the class again

    # -- the clipboard ----------------------------------------------------------------------------
    def borrow_clipboard(self) -> None:
        """For this check; afterwards it contains what it contained before.

        If the user copies something themselves in the meantime, that stays.
        """
        before = save_clipboard(self.clipboard)
        self.my_number: int | None = None  # after the last time it put something in itself

        def restore() -> None:
            kind, content = self.clipboard.read()
            if (
                content in (BEFORE, TEXT, TEXT.replace("\n", "\r\n"))
                or self.my_number is not None
                and self.clipboard.sequence_number() == self.my_number
            ):
                restore_clipboard(self.clipboard, *before)

        self.afterwards(restore)

    # -- eyes, stage, tools: the same classes as always, but its own ------------------------------
    @property
    def eyes(self) -> Any:
        def build() -> Any:
            from ..desktop.eyes import Eyes

            eyes = Eyes(self._without_own_stage, self.config.rules, self.hand.cursor)
            eyes.image_tokens, eyes.curtain = self.morph.eyes.image_tokens, self._without_stages
            return eyes

        return self._once("augen", build)

    def _without_own_stage(self) -> list:
        """The open windows as the main program sees them: without its own stage.

        It does not know that of the test. If it were in the list, underneath.py would take it for a
        foreign window above everything, and below the drawing it would stay grey as soon as
        something else is open behind the test window: that is how "ohneblinzeln" failed although
        the video mode was right.
        """
        windows, stage = self.morph.eyes.fetch_windows(), self._parts.get("buehne")
        return (
            windows
            if stage is None
            else [window for window in windows if self.uia.pid_of(window.hwnd) not in stage.pid]
        )

    @contextlib.contextmanager
    def _without_stages(self, what_for: str = "selbsttest", blink: bool = False) -> Iterator[None]:
        """Around every photo: as always, only for both stages.

        The user's fades out for it; whether the photo works without fading out as well is shown by
        its own (check ohneblinzeln).
        """
        own = self._parts.get("vorhang")
        with (
            self.morph.curtain.for_photo(what_for, blink=True),
            own.for_photo(what_for, blink=blink) if own else contextlib.nullcontext() as cover,
        ):
            yield cover

    def photo(self, number: int | None = None) -> tuple[Any, Any]:
        """(image as [row, column, RGB], view) on the same way as every image for Claude."""
        eyes = self.eyes
        try:
            jpeg, view = eyes.image(self.screen_number if number is None else number)
        finally:
            eyes.number = self.screen_number
        return self.pixels(jpeg), view

    @staticmethod
    def pixels(jpeg: bytes) -> Any:
        import io

        import numpy as np
        from PIL import Image

        return np.asarray(Image.open(io.BytesIO(jpeg)).convert("RGB"))

    def in_photo(self, box: tuple[int, int, int, int]) -> Any:
        """The piece of a fresh photo that shows this box (real pixels)."""
        pixels, view = self.photo()
        (left, top), (right, bottom) = view.to_image(*box[:2]), view.to_image(*box[2:])
        return pixels[max(top, 0) : max(bottom, 1), max(left, 0) : max(right, 1)]

    def raw(self, box: tuple[int, int, int, int]) -> Any:
        """What another recording program sees there ([row, column, BGR]).

        The user's stage is faded out meanwhile, that of the test is not.
        """
        import mss
        import numpy as np

        left, top, right, bottom = box
        with mss.mss() as grabber, self.morph.curtain.for_photo("selbsttest", blink=True):
            shot = grabber.grab(
                {"left": left, "top": top, "width": right - left, "height": bottom - top}
            )
        return np.frombuffer(shot.bgra, np.uint8).reshape(shot.size[1], shot.size[0], 4)[:, :, :3]

    def visible(self, box: tuple[int, int, int, int]) -> int:
        """How many pixels another recording program sees in this box that do not belong to the
        empty background.
        """
        return different(self.raw(box), self.ground)

    @property
    def stage(self) -> Any:
        return self._once("buehne", self._make_stage)

    def new_stage(self, three_d: str) -> None:
        """The stage of the test is gone: a new one that draws 3D more simply."""
        old = self._parts.pop("buehne", None)
        for name in ("werkzeuge", "vorhang"):
            self._parts.pop(name, None)
        if old is not None and old.is_alive():
            old.restart("Selbsttest")  # watching over it is off: it only ends
        self._three_d = three_d

    _three_d: str | None = None

    def _make_stage(self) -> Any:
        """A second stage only for the test: what the user has on the board stays there."""
        import numpy as np

        from ..desktop.video_mode import Curtain
        from ..overlay.stage import Stage
        from .memory_watch import GOOD, measure

        if measure().ram != GOOD:  # a second browser: not if it is tight anyway
            raise Skipped(T("kon.s.a.speicher"))
        box = self.free_ground()  # first the test window: it lies below
        self.ground = tuple(int(value) for value in np.median(self.raw(box), axis=(0, 1)))
        three_d = (
            self._three_d
            if self._three_d is not None
            else getattr(self.morph.stage, "model_mode", "")
        )
        # if it dies, the reason is to be in the log
        log = types.SimpleNamespace(
            write=lambda kind, **fields: self.morph.log.write(kind, wer="Prüf dich", **fields)
        )
        started, stage, before = (
            time.monotonic(),
            Stage(True, log, watch=False, model_mode=three_d),
            set(self.uia.OWN_PIDS),
        )
        self.at_the_end(stage.end)
        stage.on_pid = self.uia.OWN_PIDS.add
        self.uia.OWN_PIDS |= stage.pid
        self.at_the_end(lambda: self.uia.OWN_PIDS.difference_update(stage.pid - before))
        # the same look as with the user
        stage.send({"art": "tafel", "ton": configuration.appearance(self.config)})
        self._place_stage(stage)
        self.expect(
            self.wait(
                lambda: (stage.ask({"art": "messen", "ms": 0}, 1.0) or {}).get("ok"), 20.0, 0.1
            ),
            T("kon.s.f.buehne_laedt" if stage.is_alive() else "kon.s.f.buehne_tot"),
        )
        self._parts["vorhang"] = Curtain(stage, EventLog(None))
        self._parts["buehne_s"] = time.monotonic() - started
        return stage

    def _place_stage(self, stage: Any) -> None:
        """Over the screen of the test, at the very top: if somebody clicked on the test window,
        that would otherwise lie above it.
        """
        left, top, width, height = self.morph.eyes.screen(self.screen_number)
        stage.send({"art": "schirm", "links": left, "oben": top, "breite": width, "hoehe": height})

    @property
    def curtain(self) -> Any:
        """The video mode of its own stage (video_mode.Curtain)."""
        _ = self.stage  # it comes with the stage
        return self._parts["vorhang"]

    def in_video(self) -> None:
        """For this check the video mode of its own stage on: then one can look at what it draws."""
        self._place_stage(self.stage)
        self.video_on()

    def video_on(self) -> None:
        self.expect(self.curtain.switch(True), T("kon.s.f.video_an"))
        self.afterwards(lambda: self.curtain.switch(False))

    @property
    def tools(self) -> Any:
        """Tools of its own with a stage and a board of its own, without a voice."""
        return self._once("werkzeuge", lambda: self._new_tools(self.stage))

    @property
    def writing_tools(self) -> Any:
        """Tools of its own only for writing: without a stage."""
        return self._once(
            "schreibzeug", lambda: self._new_tools(types.SimpleNamespace(send=lambda command: None))
        )

    def _new_tools(self, stage: Any) -> Any:
        from ..tools.toolbox import Toolbox

        silent: Any = types.SimpleNamespace(
            say=lambda *eyes, **kw: None,
            prepare=lambda *eyes: None,
            silence=lambda: None,
            speaking=threading.Event(),
            sounding=threading.Event(),
        )
        eyes = self.eyes
        # photos WITH the stage, where there is one
        eyes.show_stage = getattr(self._parts.get("vorhang"), "with_stage", None)
        return Toolbox(
            self.hands,
            eyes,
            stage,
            silent,
            cast(Any, NoCard()),
            self.config.rules,
            EventLog(None),
            self.stop,
        )

    @contextlib.contextmanager
    def only_in(self, tools: Any, hwnd: int) -> Iterator[Any]:
        """Meanwhile these tools only act in one window: before every click and every key they check
        whether it is still in front.
        """
        real = tools.raise_if_interrupted

        def check() -> None:
            self.make_sure(hwnd)
            real()

        tools.raise_if_interrupted = check
        try:
            yield tools
        finally:
            del tools.raise_if_interrupted  # the method of the class again

    def board_box(self) -> tuple[int, int, int, int]:
        """Where its own board is right now, in real pixels."""
        tools = self.tools
        shapes = [shape for _, _, shape in tools.drawings if "x2" in shape]
        self.expect(shapes, T("kon.s.f.nichts_gezeichnet"))
        # only what lies above the test window: there it knows the background below
        view, (left, top, right, bottom) = tools.view, self.frame()
        x, y = view.to_screen(
            min(shape["x"] for shape in shapes), min(shape["y"] for shape in shapes)
        )
        x2, y2 = view.to_screen(
            max(shape["x2"] for shape in shapes), max(shape["y2"] for shape in shapes)
        )
        return max(x, left), max(y, top), min(x2, right), min(y2, bottom)

    # -- ear and voice ----------------------------------------------------------------------------
    def hear(self, seconds: float) -> tuple[list, int, str]:
        """What the microphone gives right now: (blocks, rate, name).

        If it is listening already, it only reads along. Nothing of it is kept or recognised.
        """
        ear, blocks = self.morph.ear, []
        if ear is None:
            return self._own_ear(seconds)
        queue = ear._sound
        put = queue.put_nowait

        def listen_in(block: Any) -> None:
            blocks.append(block)
            put(block)

        queue.put_nowait = listen_in
        try:
            self.sleep(seconds)
        finally:
            del queue.put_nowait
        return blocks, ear.rate, ear.device_name()

    def _own_ear(self, seconds: float) -> tuple[list, int, str]:
        import sounddevice as sd

        from ..audio import audio_inputs

        name, blocks = self.config["ohr"].get("mikrofon") or "", []
        with audio_inputs.exclusive_portaudio():
            device_index = next(
                (
                    i
                    for i, entry in enumerate(sd.query_devices())
                    if name
                    and entry["max_input_channels"] > 0
                    and name.lower() in entry["name"].lower()
                ),
                None,
            )
            info = sd.query_devices(device_index, "input")
            rate = int(info["default_samplerate"])
            stream = sd.InputStream(
                samplerate=rate,
                channels=1,
                dtype="float32",
                device=device_index,
                callback=lambda frames, *_: blocks.append(frames[:, 0].copy()),
            )
            stream.start()
        try:
            self.sleep(seconds)
        finally:
            with audio_inputs.exclusive_portaudio():
                stream.stop()
                stream.close()
        return blocks, rate, str(info["name"])

    def recogniser(self) -> tuple[object, bool]:
        """(model, on the processor?).

        If none is loaded (console), it loads it, but never from the net.
        """
        from ..audio import hearing

        if self.morph.ear is not None:
            return self.morph.ear.recogniser, bool(self.morph.ear.on_cpu)
        settings = self.config["ohr"]
        if not (
            hearing.model_is_here(settings["modell"])
            and hearing.model_is_here(settings.get("modell_cpu", "small"))
        ):
            raise Skipped(T("kon.s.a.modell"))
        model, how = hearing.load_recogniser(
            settings["modell"],
            lambda message: None,
            settings.get("modell_cpu", "small"),
            current_language(),
        )
        return model, "Prozessor" in how

    def speak_as_data(self, sentence: str) -> tuple[object, int]:
        """Its own voice as sound (int16, rate), without loudspeakers: so the microphone hears
        nothing of it, and there is no echo.
        """
        voice = self.morph.voice
        try:
            # in its workshop, never beside it: Piper does not get along with two sentences at the
            # same time
            if voice.is_on and not voice.muted:
                voice.prepare(sentence)
                pending = voice.take_prepared(sentence)
                sound = pending.result(timeout=20) if pending is not None else None
            else:
                sound = voice._make_sound(sentence)
            return sound or windows_sound(sentence, current_language())
        # noqa: BLE001  without sound there is nothing to recognise here; "stimme" checks whether
        # the voice works
        except Exception as error:
            raise Skipped(T("kon.s.a.ton", grund=f"{type(error).__name__}: {error}")) from None

    def hearing_sample(self) -> tuple[Any, bool, Any, str]:
        """(model, on the processor?, the test sentence as sound for the recognition, word list),
        made only once for both checks of the ear.
        """
        if self._sample is None:
            import numpy as np

            from ..audio import hearing

            model, cpu = self.recogniser()
            sound, rate = self.speak_as_data(T("kon.s.satz"))
            self._sample = (
                model,
                cpu,
                hearing.to_16k(np.asarray(sound).astype(np.float32) / 32768, rate),
                self.morph.ear.prompt(current_language()) if self.morph.ear is not None else "",
            )
        return self._sample

    # -- at the end -------------------------------------------------------------------------------
    def _settings_now(self) -> str:
        try:
            return hashlib.sha256(
                (configuration.ROOT / "einstellungen.toml").read_bytes()
            ).hexdigest()
        except OSError:
            return ""

    def _back_to_front(self) -> None:
        """Runs last, the test window is closed already.

        If the user has meanwhile brought something to the front themselves or has the mouse, it
        stays like that.
        """
        self.hand.release()
        if self.mouse_gone or self.hand.moved_ago() < REST_S:
            return
        self.hands.bring_back(self._front)
        if self._mouse is not None:
            self.hand.move(*self._mouse)
            self.hand.release()

    def tear_down(self) -> Result:
        """Everything away that the test has put up. The result is the last check in the report."""
        started = time.monotonic()
        self.clear_up()
        self._work_off(self._teardown)
        if self._settings_now() != self._settings:
            self.leftovers.append(T("kon.s.f.einstellungen"))
        for what in ("fenster", "buehne"):
            process = getattr(self._parts.get(what), "process", None)
            if process is not None and process.poll() is None:
                self.leftovers.append(T("kon.s.f.noch_offen", was=T(f"kon.s.{what}_name")))
        return Result(
            "aufgeraeumt",
            FAILS if self.leftovers else WORKS,
            time.monotonic() - started,
            "; ".join(self.leftovers) or T("kon.s.d.aufgeraeumt"),
        )


# -- the run --------------------------------------------------------------------------------------
class Run:
    """One check after the other, those with mouse and keyboard last. None holds up the next."""

    def __init__(
        self,
        bench: Bench,
        checks: Iterable[Check] | None = None,
        show: Callable[[int, int, str], object] = lambda i, n, name: None,
        total_s: float = TOTAL_S,
    ) -> None:
        self.bench, self.show, self.total_s, self.until = bench, show, total_s, math.inf
        self.checks = sorted(CHECKS if checks is None else checks, key=lambda check: check.by_hand)

    def start(self) -> list[Result]:
        results, started = [], time.monotonic()
        self.until = started + self.total_s + 10
        for i, check in enumerate(self.checks, 1):
            if self.bench.stop.is_set():
                results.append(Result(check.name, SKIPPED, text=T("kon.s.a.gestoppt")))
            elif time.monotonic() - started > self.total_s:
                results.append(Result(check.name, SKIPPED, text=T("kon.s.a.zeit")))
            elif check.by_hand and self.bench.mouse_gone:
                results.append(Result(check.name, SKIPPED, text=T("kon.s.a.maus")))
            else:
                # noqa: BLE001  only for showing
                with contextlib.suppress(Exception):
                    self.show(i, len(self.checks), check.name)
                results.append(self._one_at_a_time(check))
        return results

    def _one_at_a_time(self, check: Check) -> Result:
        result = self._attempt(check)
        if not (check.by_hand and self.bench.was_taken) or self.bench.stop.is_set():
            return result
        # the user got at the mouse: it waits until that rests and tries again
        result = self._attempt(check)
        if self.bench.was_taken:  # again: then they need it
            self.bench.mouse_gone = True
            return Result(check.name, SKIPPED, result.seconds, T("kon.s.a.maus"))
        return result

    def _attempt(self, check: Check) -> Result:
        bench, result = self.bench, Result(check.name, WORKS)
        bench.was_taken = False

        # result belongs to this attempt: if a hanging thread wakes up late, it no longer writes
        # into the report
        def work(result: Result = result) -> None:
            try:
                if check.by_hand:
                    bench.take_mouse()
                result.text = str(check.does(bench) or "")
            except Skipped as error:
                result.state, result.text = SKIPPED, str(error)
            except Over:
                result.state, result.text = SKIPPED, T("kon.s.a.gestoppt")
            except Exception as error:  # noqa: BLE001  that is exactly what the test is for
                from ..tools.errors import Stopped

                if isinstance(error, Stopped) and bench.stop.is_set():  # this is how the tools stop
                    result.state, result.text = SKIPPED, T("kon.s.a.gestoppt")
                    return
                result.state, result.text, result.place, result.word = (
                    FAILS,
                    str(error) if isinstance(error, Fails) else f"{type(error).__name__}: {error}",
                    trace(error),
                    "" if isinstance(error, Fails) else kind_of(error),
                )
                bench.was_taken = (
                    check.by_hand
                    and not getattr(threading.current_thread(), "is_over", False)
                    and bench.hand.taken_over()
                )

        thread: Any = threading.Thread(target=work, daemon=True, name=f"selbsttest-{check.name}")
        started = time.monotonic()
        thread.start()
        deadline = min(started + check.limit, max(self.until, started + 3))
        while thread.is_alive() and time.monotonic() < deadline:
            thread.join(0.05)
            if bench.stop.is_set():
                deadline = min(deadline, time.monotonic() + 2.0)
        if thread.is_alive():
            # if it does wake up after all, it touches nothing any more (Bench.check_stop)
            thread.is_over = True
            result = (
                Result(check.name, SKIPPED, text=T("kon.s.a.gestoppt"))
                if bench.stop.is_set()
                else Result(
                    check.name,
                    FAILS,
                    text=T(
                        "kon.s.f.haengt", s=round(time.monotonic() - started), wo=trace_now(thread)
                    ),
                    place=trace_now(thread),
                )
            )
        result.seconds = time.monotonic() - started
        bench.clear_up()
        if check.by_hand:
            bench.hand.release()
        return result


# -- the checks -----------------------------------------------------------------------------------
def ms(since: float) -> int:
    """since: time.perf_counter().

    The ordinary clock (time.monotonic) jumps in steps of 15.6 ms on Windows with Python 3.12:
    something short would be 0 or 16 ms.
    """
    return round((time.perf_counter() - since) * 1000)


@check("stimme", limit=VOICE_S + 2)
def _voice(bench: Bench) -> str:
    """Measured at the first sentence, which it says anyway."""
    voice = bench.morph.voice
    if voice.muted or not voice.is_on:
        raise Skipped(T("kon.s.a.stimme"))
    bench.expect(
        bench.wait(voice.sounding.is_set, VOICE_S, 0.01),
        T("kon.s.f.stimme", name=voice.shown_name(), s=f"{VOICE_S:.0f}"),
    )
    return T(
        "kon.s.d.stimme", name=voice.shown_name(), s=f"{time.monotonic() - bench.announced_at:.2f}"
    )


@check("ton", limit=10)
def _sounds(bench: Bench) -> str:
    """Does Windows say which programs are sounding right now (other_sounds.py)?

    The yes without the talk key depends on it. Right after "stimme": then its own is mostly still
    sounding. The report only says how many there are, never which.
    """
    from ..audio.other_sounds import GAP_S, LOOK_EVERY_S, windows_sessions

    if not (
        configuration.yes_without_key(bench.config)
        or configuration.card_mode(bench.config) == "wichtig"
    ):
        raise Skipped(T("kon.s.a.ton_aus"))
    sounding, heard, took = bench.morph.voice.sounding, set(), 0
    with_voice = sounding.is_set()
    with windows_sessions() as read:
        for _ in range(12):
            started = time.perf_counter()
            heard |= {pid for pid, _pegel in read()}
            took = max(took, ms(started))
            if os.getpid() in heard or not sounding.is_set():
                break
            bench.sleep(0.1)
    bench.expect(
        os.getpid() in heard or not (with_voice and sounding.is_set()), T("kon.s.f.ton_taub")
    )
    bench.expect(took < (GAP_S - LOOK_EVERY_S) * 1000, T("kon.s.f.ton_langsam", ms=took))
    return T("kon.s.d.ton", n=len(heard), ms=took)


@check("leiser", limit=12)
def _quieter(bench: Bench) -> str:
    """Does it know whether a video is running, does it not take itself for one, and can a program
    be turned down and up again (other_sounds.OthersQuieter)? Right after "ton": then its own
    voice is mostly still sounding. The report only says how many programs there are, never
    which.
    """
    from ..audio.other_sounds import RUNNING_FROM_S, windows_volumes

    listener = bench.morph.voice.listener
    if listener is None:
        raise Skipped(T("kon.s.a.leiser_aus"))
    bench.expect(
        bench.wait(
            lambda: listener._heard_since(listener.clock() - 0.5) is not None, RUNNING_FROM_S
        ),
        T("kon.s.f.leiser_taub", fehler=listener.error or "?"),
    )
    bench.expect(not {os.getpid()} & set(listener._heard.lasting), T("kon.s.f.leiser_ich"))
    is_running = listener.running()[0] == "laeuft"
    with windows_volumes() as (read, set_volumes):
        everything, own = read(), set(listener.own_pids())
        sample = next(
            (
                (key, volume)
                for key, (pid, volume, is_playing) in everything.items()
                if is_playing and pid and pid not in own and volume > 0.1
            ),
            None,
        )
        if sample is not None:  # a tenth quieter and right back: hardly to be heard
            identifier, value = sample
            try:
                set_volumes({identifier: value * 0.9})
                bench.sleep(0.1)
            finally:
                set_volumes({identifier: value})
            actual = read().get(identifier, (0, value, False))[1]
            bench.expect(
                abs(actual - value) < 0.02,
                T("kon.s.f.leiser_zurueck", war=round(actual * 100), soll=round(value * 100)),
            )
    return T(
        "kon.s.d.leiser",
        was=T("kon.s.leiser.laeuft" if is_running else "kon.s.leiser.still"),
        n=len(everything),
        probe=T("kon.s.leiser.probe") if sample else "",
    )


@check("headset", limit=10)
def _headset(bench: Bench) -> str:
    """Are microphone and output in the same headset (other_sounds.same_headset)?

    Both answers are fine: this only says what it knows about it and what follows from that.
    """
    from ..audio.other_sounds import windows_headset

    if bench.morph.ear is None:
        raise Skipped(T("mikrofon.keines"))
    name = bench.morph.ear.device_name()
    found: Any = windows_headset(name)
    is_same, input_device, output = found
    names = {
        "mikro": input_device.name if input_device else name,
        "ausgabe": output.name if output else "?",
    }
    if is_same:
        return T("kon.s.d.headset_ja", **names)
    why = T(
        "kon.s.headset.kein_mikro"
        if input_device is None
        else "kon.s.headset.keine_kennung"
        if is_same is None
        else "kon.s.headset.anderes"
        if input_device.identifier.lower() != output.identifier.lower()
        else "kon.s.headset.kein_kopfhoerer"
    )
    return T(
        "kon.s.d.headset_unbekannt" if is_same is None else "kon.s.d.headset_nein",
        warum=why,
        **names,
    )


@check("ordner")
def _folder(bench: Bench) -> str:
    file, content = bench.data / "selbsttest.tmp", "Äöü €\n" * 200
    bench.afterwards(lambda: file.unlink(missing_ok=True))
    file.write_text(content, encoding="utf-8")
    bench.expect(file.read_text(encoding="utf-8") == content, T("kon.s.f.ordner"))
    free = shutil.disk_usage(bench.data).free / 1024**3
    bench.expect(free >= 1, T("kon.s.f.platte", gb=f"{free:.1f}"))
    return T("kon.s.d.ordner", gb=f"{free:.0f}")


@check("dateien", limit=15)
def _files(bench: Bench) -> str:
    """Sorts in a folder of its own in the downloads and brings everything back (files.py).

    Only this folder is touched, and afterwards it is gone.
    """
    from ..content import files

    files_here = files.Files(None, files.Disk(), files.Journal())
    missing = [place for place in files.PLACES if place not in files_here._roots()]
    bench.expect(
        not {"desktop", "downloads"} & set(missing),
        T("kon.s.f.dateien_ort", orte=", ".join(T(f"dateien.ort.{folder}") for folder in missing)),
    )
    name = f"Morph Selbsttest {os.urandom(4).hex()}"
    own = Path(files_here.root("downloads")) / name
    bench.afterwards(lambda: shutil.rmtree(own) if own.is_dir() else None)
    (own / "Texte").mkdir(parents=True)
    before = {"a.txt": "neu", "b.png": "bild", "offen.txt": "offen", "Texte/a.txt": "alt"}
    for file_name, text in before.items():
        (own / file_name).write_text(text, encoding="utf-8")
    if sys.platform == "win32":  # a tunnel out of the folder: it must not even see that
        import _winapi

        _winapi.CreateJunction(str(bench.data), str(own / "Tunnel"))
        # only takes away the tunnel, before the folder
        bench.afterwards(lambda: os.rmdir(own / "Tunnel"))

    def lying() -> dict:
        return {
            str(path.relative_to(own)).replace("\\", "/"): path.read_text(encoding="utf-8")
            for folder in (own, own / "Texte", own / "Bilder")
            if folder.is_dir()
            for path in folder.iterdir()
            if path.is_file()
        }

    bench.expect("Tunnel" not in files_here.run(f"Downloads/{name}"), T("kon.s.f.dateien_tunnel"))
    started = time.perf_counter()
    with open(own / "offen.txt", encoding="utf-8"):  # for that long Windows does not let go of it
        files_here.run(
            f"Downloads/{name}",
            [
                {"ordner": "Texte", "was": ["a.txt", "offen.txt"]},
                {"ordner": "Bilder", "was": ["*.png"]},
            ],
        )
    wanted, actual = (
        {
            "Texte/a.txt": "alt",
            "Texte/a (2).txt": "neu",
            "Bilder/b.png": "bild",
            "offen.txt": "offen",
        },
        lying(),
    )
    bench.expect(actual == wanted, T("kon.s.f.dateien_ordnen", ist=", ".join(sorted(actual))))
    files_here.run(zurueck=True)
    actual = lying()
    bench.expect(
        actual == before and not (own / "Bilder").exists(),
        T("kon.s.f.dateien_zurueck", ist=", ".join(sorted(actual))),
    )
    return T(
        "kon.s.d.dateien", n=len(files.PLACES) - len(missing), von=len(files.PLACES), ms=ms(started)
    ) + (" " + T("kon.s.d.dateien_wolke") if files_here._cloud(files_here.root("desktop")) else "")


@check("schreiben", limit=15)
def _writing(bench: Bench) -> str:
    """Writes a text file into a folder of its own in the downloads, never replaces one of somebody
    else's, and clears the folder away again (files.write_file). Nothing is opened.
    """
    from ..content import files

    files_here = files.Files(None, files.Disk(), files.Journal())
    name = f"Morph Selbsttest {os.urandom(4).hex()}"
    own, text = Path(files_here.root("downloads")) / name, "Zürich\nGenève\n"
    bench.afterwards(lambda: shutil.rmtree(own) if own.is_dir() else None)
    own.mkdir()
    (own / "Probe.txt").write_text("fremd", encoding="utf-8")
    started = time.perf_counter()
    files_here.run(f"Downloads/{name}", schreiben={"name": "Probe", "text": text})
    took, actual = ms(started), sorted(path.name for path in own.iterdir())
    bench.expect(
        actual == ["Probe (2).txt", "Probe.txt"]
        and (own / "Probe.txt").read_text(encoding="utf-8") == "fremd"
        and (own / "Probe (2).txt").read_bytes() == text.replace("\n", "\r\n").encode(),
        T("kon.s.f.schreiben", ist=", ".join(actual)),
    )
    bench.expect(files_here._is_mine(str(own / "Probe (2).txt")), T("kon.s.f.schreiben_kennt"))
    return T("kon.s.d.schreiben", ms=took)


@check("papierkorb", limit=20)
def _recycle_bin(bench: Bench) -> str:
    """Puts a file of its own into the recycle bin and gets it out again (files.py, recycle_bin.py).

    The rest of the recycle bin stays as it is.
    """
    from ..content import files

    files_here = files.Files(None, files.Disk(), files.Journal())
    name = f"Morph Selbsttest {os.urandom(4).hex()}"
    own, content = Path(files_here.root("downloads")) / name, f"Prüfung {name}"
    bench.afterwards(lambda: shutil.rmtree(own) if own.is_dir() else None)
    own.mkdir()
    file = own / "probe.txt"
    file.write_text(content, encoding="utf-8")
    # if something did not work, it does not stay in the recycle bin
    bench.afterwards(
        lambda: (
            files_here.run(zurueck=True)
            if files_here.journal.runs and files_here.journal.runs[-1].open()
            else None
        )
    )
    started = time.perf_counter()
    files_here.run(f"Downloads/{name}", weg=[{"gruppe": "Probe", "was": ["probe.txt"]}])
    moved = ms(started)
    bench.expect(
        not file.exists(), T("kon.s.f.papierkorb_hin", grund=files_here.closing_sentence())
    )
    place = files_here.disk.in_recycle_bin(str(file), files_here.journal.runs[-1].steps[-1].target)
    bench.expect(bool(place), T("kon.s.f.papierkorb_wo"))
    started = time.perf_counter()
    files_here.run(zurueck=True)
    bench.expect(
        file.is_file()
        and file.read_text(encoding="utf-8") == content
        and not files_here.disk.exists(place),
        T("kon.s.f.papierkorb_zurueck", grund=files_here.closing_sentence()),
    )
    return T("kon.s.d.papierkorb", hin=moved, zurueck=ms(started))


@check("explorer", limit=15)
def _explorer(bench: Bench) -> str:
    """If it works in a folder, that opens in Explorer (windows.show_in_explorer): an empty one of
    its own, and afterwards both are gone again.
    """
    if sys.platform != "win32" or bench.windows.full_screen():
        raise Skipped(T("kon.s.a.explorer"))
    from ..content import files

    own = (
        Path(files.Disk().real_path(files.Files().root("downloads")))
        / f"Morph Selbsttest {os.urandom(4).hex()}"
    )
    bench.afterwards(lambda: own.rmdir() if own.is_dir() else None)
    own.mkdir()
    front, started = bench.windows.user32.GetForegroundWindow(), time.perf_counter()
    hwnd = bench.windows.show_in_explorer(str(own))
    took = ms(started)
    bench.expect(hwnd, T("kon.s.f.explorer"))

    def restore() -> None:
        bench.windows.close_window(hwnd)
        time.sleep(0.4)
        bench.windows.bring_to_front(front)

    bench.afterwards(restore)
    bench.expect(bench.windows.user32.GetForegroundWindow() == hwnd, T("kon.s.f.explorer_hinten"))
    bench.expect(bench.windows.show_in_explorer(str(own), hwnd) == hwnd, T("kon.s.f.explorer_zwei"))
    return T("kon.s.d.explorer", ms=took)


@check("wechsel", limit=12)
def _switching(bench: Bench) -> str:
    """After a new version it starts the new app beside the old one (app.switch_app).

    Does Windows let a program start detached like that, and does it notice when one is closed?
    """
    from ..app import app

    started = time.perf_counter()
    try:
        process = app._launch_app([sys.executable, "-c", "import time; time.sleep(8)"])
    except OSError as error:
        raise Fails(T("kon.s.f.wechsel_start", grund=type(error).__name__)) from None
    try:
        bench.expect(app.is_running(process.pid), T("kon.s.f.wechsel_lebt"))
    finally:
        process.kill()
        process.wait(3)
    bench.expect(not app.is_running(process.pid), T("kon.s.f.wechsel_lebt"))
    return T("kon.s.d.wechsel", ms=ms(started))


@check("speicher")
def _memory(bench: Bench) -> str:
    from .memory_watch import GOOD, measure, own_use

    measured, itself = measure(), own_use()
    if measured.ram_free is None:
        raise Skipped(T("speicher.unbekannt"))
    text = T(
        "kon.s.d.speicher",
        frei=f"{measured.ram_free:.1f}",
        ganz=f"{measured.ram_total:.0f}",
        ich="?" if itself is None else f"{itself:.1f}",
    )
    if measured.vram_free is not None:
        text += " " + T(
            "speicher.vram", frei=f"{measured.vram_free:.1f}", ganz=f"{measured.vram_total:.0f}"
        )
    bench.expect(measured.ram == GOOD, T("kon.s.f.speicher", text=text))
    return text


@check("verbraucher")
def _consumers(bench: Bench) -> str:
    """Does it find out who needs how much memory (memory_watch.consumers)?

    After that it offers to close something. The report only contains numbers, never what the user
    has open.
    """
    from .memory_watch import ITSELF, PROGRAM, consumers

    started = time.perf_counter()
    entries = consumers()
    took, itself, others = (
        ms(started),
        sum(program.gb for program in entries if program.kind == ITSELF),
        [program.gb for program in entries if program.kind == PROGRAM and program.gb > 0],
    )
    bench.expect(itself > 0.01, T("kon.s.f.verbraucher_ich"))
    bench.expect(others, T("kon.s.f.verbraucher_keine"))
    return T(
        "kon.s.d.verbraucher", n=len(others), gb=f"{max(others):.1f}", ich=f"{itself:.1f}", ms=took
    )


@check("schirmnamen")
def _screen_names(bench: Bench) -> str:
    """Does every screen have a different name, and does it find it again by its name
    (window_layouts.py)? Whether "links" really is on the left the user sees in the report.
    """
    from ..desktop.screens import listing
    from ..desktop.window_layouts import by_name, screen_names

    monitors = bench.windows.monitors()
    if len(monitors) < 2:
        raise Skipped(T("kon.s.a.ein_schirm"))
    names = screen_names(monitors)
    # nobody says "2. von links", in the settings that one is called by its number
    for i, name in enumerate(names):
        bench.expect(
            names.count(name) == 1
            and (
                " von " in name or by_name(monitors, name, tuple(monitors[i]["bereich"][:2])) == i
            ),
            T("kon.s.f.schirmnamen", namen=listing(names)),
        )
    return T("kon.s.d.schirmnamen", namen=listing(names))


@check("claude", limit=35)
def _claude(bench: Bench) -> str:
    """Found, version, and on the subscription: is the next one ready already?

    It gets nothing to do, so it costs nothing.
    """
    from ..brain.subscription_brain import find_claude

    way = bench.morph.way
    if way == "lokal":
        from ..app.installation import ollama_status

        model = str(bench.config["gehirn"].get("lokal_modell") or "qwen2.5vl:3b")
        state = ollama_status(model)
        bench.expect(not state, T(f"kon.ein.ollama_{state}", modell=model))
        return T("kon.s.d.ollama", modell=model)
    claude = find_claude()
    if not claude:
        if way != "abo":
            raise Skipped(T("kon.s.a.claude"))
        raise Fails(T("kon.s.f.claude"))
    finished = subprocess.run(
        [*claude, "--version"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=20,
        creationflags=0x08000000 if sys.platform == "win32" else 0,
    )
    bench.expect(finished.returncode == 0, T("kon.s.f.claude_version", code=finished.returncode))
    match = re.search(r"\d+(?:\.\d+)+", finished.stdout)
    bench.facts["claude"] = version = match[0] if match else "?"
    brain = bench.morph.ways.get("abo")
    if way != "abo" or brain is None:
        return T("kon.s.d.claude", fassung=version)
    if brain.cannot_warm_up or not bench.config["gehirn"].get("vorwaermen", True):
        return T("kon.s.d.claude_kalt", fassung=version)
    started = time.perf_counter()
    bench.expect(brain.warm_up(), T("kon.s.f.vorwaermen", fassung=version, grund="-"))
    took = ms(started)
    bench.sleep(3.0)  # a version that does not know an option ends right away again
    if not brain.is_warm:
        process = brain._warm
        raise Fails(
            T(
                "kon.s.f.vorwaermen",
                fassung=version,
                grund=(process.error_text(1.0).strip()[-200:] if process is not None else "")
                or "-",
            )
        )
    return T("kon.s.d.claude_warm", fassung=version, ms=took)


@check("nachlesen", limit=40)
def _lookup(bench: Bench) -> str:
    """Does this Claude Code accept the options for looking things up (web_lookup.py), and does the
    reader then really only have search and pages? It asks a small service of its own on this PC
    instead of Anthropic, so it costs nothing, and the question is made up.
    """
    import json
    from http.server import BaseHTTPRequestHandler, HTTPServer

    from ..brain import subscription_brain, web_lookup

    if not configuration.learning_on(bench.config, "nachlesen"):
        raise Skipped(T("kon.s.a.aus"))
    if not (claude := subscription_brain.find_claude()):
        raise Skipped(T("kon.s.a.claude"))
    seen: list[dict] = []

    class Service(BaseHTTPRequestHandler):
        def log_message(self, *a: object) -> None:
            pass

        def do_POST(self) -> None:  # noqa: N802
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            with contextlib.suppress(ValueError):
                seen.append(json.loads(raw))
            answer = (
                b'{"type":"error","error":{"type":"invalid_request_error","message":"Selbsttest"}}'
            )
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(answer)))
            self.end_headers()
            self.wfile.write(answer)

    service = HTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=service.serve_forever, daemon=True).start()
    bench.afterwards(service.server_close)
    bench.afterwards(service.shutdown)
    folder = bench.data / "nachlesen"
    folder.mkdir(parents=True, exist_ok=True)
    instruction = bench.data / "selbsttest-nachlesen.txt"
    bench.afterwards(lambda: instruction.unlink(missing_ok=True))
    instruction.write_text("Selbsttest", encoding="utf-8")
    started = time.perf_counter()
    finished = subprocess.run(
        web_lookup.command_line(claude, "claude-haiku-5-5", instruction),
        input="Selbsttest",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        cwd=folder,
        env=subscription_brain.environment()
        | {
            "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{service.server_address[1]}",
            "ANTHROPIC_API_KEY": "selbsttest",
        },
        creationflags=0x08000000 if sys.platform == "win32" else 0,
    )
    has = {
        str(tool.get("name"))
        for request in seen
        for tool in request.get("tools") or []
        if isinstance(tool, dict)
    }
    bench.expect(
        seen,
        T(
            "kon.s.f.nachlesen",
            grund=(finished.stderr.strip() or finished.stdout.strip())[-160:] or "-",
        ),
    )
    bench.expect(
        {"WebSearch", "WebFetch"} <= has
        and not {
            name
            for name in has
            if name not in ("WebSearch", "WebFetch") and "Placeholder" not in name
        },
        T("kon.s.f.nachlesen_mehr", was=", ".join(sorted(has)) or "-"),
    )
    return T("kon.s.d.nachlesen", ms=ms(started))


def sample_pdf() -> bytes:
    """A page as from a paper: running text, a blue field as the figure, the caption below, running
    text again.
    """
    text = "The quick brown fox jumps over the lazy dog while the patient reader counts every line"
    lines = [
        f"BT /F 11 Tf 72 {y} Td ({text}) Tj ET"
        for y in (*range(720, 640, -14), *range(330, 200, -14))
    ]
    content = "\n".join(
        [
            *lines,
            "0.1 0.4 0.7 rg 150 400 300 180 re f 0 g",
            "BT /F 10 Tf 150 370 Td (Figure 1: A blue field for the self-test.) Tj ET",
        ]
    ).encode()
    parts = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Resources<</Font<</F 5 0 R>>>>/Contents "
        b"4 0 R>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(content), content),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]
    pdf, offsets = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n%s\nendobj\n" % (number, part)
    table_at = len(pdf)
    return (
        pdf
        + b"xref\n0 6\n0000000000 65535 f \n"
        + b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
        + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % table_at
    )


@check("papier", limit=30)
def _paper(bench: Bench) -> str:
    """Does Qt read the text of a PDF with the positions of the lines, and does it cut out the
    figure correctly (papers.py)? With a small PDF of its own.
    """
    from ..content import papers

    if not configuration.learning_on(bench.config, "papier"):
        raise Skipped(T("kon.s.a.aus"))
    pdf = bench.data / "selbsttest-paper.pdf"
    bench.afterwards(lambda: pdf.unlink(missing_ok=True))
    pdf.write_bytes(sample_pdf())
    started = time.perf_counter()
    reader = papers.PaperReader(pdf)
    bench.afterwards(reader.stop)
    bench.expect(
        reader.wait(lambda: reader.texts is not None, 20.0, bench.check_stop),
        T("kon.s.f.papier", grund=reader.reason or f"{reader.proc.poll()}"),
    )
    bench.expect("Figure 1" in "".join(reader.texts or ()), T("kon.s.f.papier_text"))
    text_ms = ms(started)
    reader.wait(lambda: bool(reader.figures), 15.0, bench.check_stop)
    figure = reader.figures.get(("Abbildung", "1")) or {}
    bench.expect(
        figure.get("daten"), T("kon.s.f.papier_bild", grund=str(figure.get("grund") or "-"))
    )
    ratio = figure["b"] / max(figure["h"], 1)  # the field is 300 by 180, plus a narrow margin
    bench.expect(
        not figure.get("ganze_seite") and 1.4 < ratio < 1.8,
        T("kon.s.f.papier_schnitt", v=f"{ratio:.2f}"),
    )
    return T("kon.s.d.papier", ms=text_ms, bild=ms(started))


@check("app", limit=32)
def _app(bench: Bench) -> str:
    """Does the window of the app open (app_window.py), does it come to the front, and is it on a
    screen? If it is closed, the app shows it briefly for this, and it asks the page something.
    """
    if not app_link.is_app_connected():
        raise Skipped(T("kon.s.a.app"))
    answer = bench.morph.for_app.probe(28.0)
    bench.expect(answer, T("kon.s.f.app_still"))
    bench.expect(answer.get("ok") is True, T("kon.s.f.app", grund=str(answer.get("grund") or "-")))
    bench.expect(answer.get("liegt") is not False, T("kon.s.f.app_weg"))
    bench.expect(answer.get("vorn") is not False, T("kon.s.f.app_hinten"))
    return T(
        "kon.s.d.app_da" if answer.get("schon_da") else "kon.s.d.app", ms=int(answer.get("ms") or 0)
    )


@check("mikrofon", limit=12)
def _microphone(bench: Bench) -> str:
    import numpy as np

    from ..audio import audio_inputs

    inputs = audio_inputs.connected_inputs()
    bench.expect(inputs is None or inputs[0], T("kon.s.f.mikro_keines"))
    default = device((inputs or ((), ""))[1] or "?")
    blocks, rate, name = bench.hear(1.2)
    name = device(name)
    bench.facts["mikrofon"], bench.facts["mikrofon_standard"] = name, default
    bench.expect(blocks, T("kon.s.f.mikro_leer", name=name))
    sound = np.concatenate(blocks)
    bench.expect(float(np.abs(sound).max()) > 0, T("kon.s.f.mikro_null", name=name))
    return T(
        "kon.s.d.mikrofon",
        name=name,
        standard=default,
        laut=f"{float(np.sqrt((sound**2).mean())):.4f}",
        s=f"{len(sound) / rate:.1f}",
    )


@check("erkennung", limit=60)
def _recognition(bench: Bench) -> str:
    from ..audio import hearing
    from ..language.understanding import norm

    model, cpu, sound, words = bench.hearing_sample()
    bench.check_stop()
    started = time.perf_counter()
    text = hearing.transcribe(model, sound, current_language(), words)
    seconds, similarity = (
        time.perf_counter() - started,
        difflib.SequenceMatcher(None, norm(T("kon.s.satz")), norm(text)).ratio(),
    )
    values: dict[str, Any] = {
        "s": f"{seconds:.2f}",
        "ton": f"{len(sound) / hearing.RATE:.1f}",
        "prozent": round(similarity * 100),
        "wo": T("kon.s.prozessor" if cpu else "kon.s.karte"),
    }
    bench.facts["erkennung"] = values["wo"]
    bench.expect(similarity >= 0.7, T("kon.s.f.erkennung", **values))
    return T("kon.s.d.erkennung", **values)


@check("zweisprachig", limit=60)
def _bilingual(bench: Bench) -> str:
    """The question "Deutsch oder Englisch?" in the middle of recognising (spoken_language.py).

    If it does not work, it switches itself off silently, and nobody would notice.
    """
    import copy

    import numpy as np

    from ..audio.hearing import RATE
    from ..audio.spoken_language import FROM_S, SpokenLanguage

    model, cpu, sound, words = bench.hearing_sample()
    if cpu or not bench.config["ohr"].get("zweisprachig", True):
        raise Skipped(T("kon.s.a.zweisprachig"))
    # it never asks about shorter sentences
    sound = np.concatenate([sound, np.zeros(max(round(FROM_S * RATE) - len(sound), 0), np.float32)])
    reasons: list[str] = []
    chooser: Any = SpokenLanguage(
        lambda kind, **values: (
            reasons.append(str(values.get("grund"))) if kind == "hoersprache_aus" else None
        )
    )
    bench.check_stop()
    # a copy, because it swaps something in it, and the ear goes on listening with the model
    # meanwhile
    chooser.transcribe(copy.copy(model), sound, current_language(), words)
    bench.expect(
        chooser.is_on and chooser.last,
        T("kon.s.f.zweisprachig", grund=reasons[0] if reasons else "-"),
    )
    bench.expect(
        chooser.last["wahl"] == current_language(),
        T(
            "kon.s.f.zweisprachig_falsch",
            de=round(chooser.last["de"] * 100),
            en=round(chooser.last["en"] * 100),
        ),
    )
    return T(
        "kon.s.d.zweisprachig",
        prozent=round(chooser.last[current_language()] * 100),
        ms=round(chooser.last["s"] * 1000),
    )


@check("bild", limit=20)
def _image(bench: Bench) -> str:
    from ..desktop.eyes import black_areas

    eyes, lines, screens = (
        bench.eyes,
        [],
        [tuple(monitor["bereich"]) for monitor in bench.windows.monitors()],
    )
    for number in range(eyes.count()):
        started = time.perf_counter()
        pixels, view = bench.photo(number)
        took = ms(started)
        wanted, actual = (view.image_width, view.image_height), (pixels.shape[1], pixels.shape[0])
        bench.expect(
            actual == wanted,
            T(
                "kon.s.f.bild_gross",
                nr=number + 1,
                soll="x".join(map(str, wanted)),
                ist="x".join(map(str, actual)),
            ),
        )
        bench.expect(
            (view.left, view.top, view.left + view.width, view.top + view.height) in screens,
            T("kon.s.f.bild_schirm", nr=number + 1, b=view.width, h=view.height),
        )
        # a large blocked window is rightly black
        if is_black(pixels) and not black_areas(eyes.fetch_windows(), view, bench.config.rules):
            raise Fails(T("kon.s.f.bild_schwarz", nr=number + 1))
        lines.append(T("kon.s.d.bild", nr=number + 1, b=wanted[0], h=wanted[1], ms=took))
        bench.check_stop()
    return ", ".join(lines)


def is_black(pixels: Any) -> bool:
    return int(pixels.max()) < 12


@check("sperre", limit=25)
def _blocked_window(bench: Bench) -> str:
    """The same window, once with an ordinary title and once with a blocked one."""
    from ..safety.gatekeeper import why_blocked

    window, word = bench.window, bench.config.rules.gesperrte_titel[0]
    box = bench.bright_ground()
    bench.expect(int(bench.in_photo(box).max()) > 90, T("kon.s.f.sperre_unsichtbar"))
    title = f"{word} Selbsttest"
    bench.afterwards(lambda: window.title(TITLE))
    window.title(title)
    bench.expect(
        bench.wait(lambda: bench.windows.title_of(window.hwnd) == title, 2.0),
        T("kon.s.f.sperre_titel"),
    )
    bench.expect(why_blocked("", title, bench.config.rules), T("kon.s.f.sperre_liste"))
    started = time.perf_counter()
    bench.expect(int(bench.in_photo(box).max()) < 40, T("kon.s.f.sperre"))
    return T("kon.s.d.sperre", ms=ms(started))


def circle(bench: Bench) -> tuple[int, int, int, int]:
    """A circle on the empty background, from its own stage, in the middle if possible.

    Returns the box around it.
    """
    left, top, right, bottom = bench.bright_ground()
    width, height = min(right - left, 420) // 2, min(bottom - top, 260) // 2
    middle_x, middle_y = (left + right) // 2, (top + bottom) // 2
    bench.stage.send(
        {
            "art": "zeichne",
            "formen": [
                {
                    "form": "kreis",
                    "x": middle_x - width + 20,
                    "y": middle_y - height + 20,
                    "x2": middle_x + width - 20,
                    "y2": middle_y + height - 20,
                }
            ],
            "dauer_ms": 60000,
            "bleibt": True,
            "sofort": True,
        }
    )
    bench.afterwards(lambda: bench.stage.send({"art": "wischen"}))
    bench.sleep(0.6)
    return middle_x - width, middle_y - height, middle_x + width, middle_y + height


@check("buehne", limit=30)
def _stage(bench: Bench) -> str:
    """Does it start, and is it missing on photos and in recordings of others?

    (That it really draws something can be seen in "video".)
    """
    box = circle(bench)
    bench.expect(bench.visible(box) < FEW, T("kon.s.f.buehne_in_aufnahme"))
    bench.expect(
        different(bench.in_photo(box), bench.ground[::-1]) < FEW, T("kon.s.f.buehne_im_foto")
    )
    # otherwise its own stage would be in the list from which Claude chooses windows (the main
    # program does not know that of the test, which only counts if it does not report its number)
    foreign = [
        window
        for window in bench.hands.all_windows()
        if window.title == "Morph Bühne" and bench.uia.pid_of(window.hwnd) not in bench.stage.pid
    ]
    bench.expect(not foreign, T("kon.s.f.buehne_fremd"))
    return T("kon.s.d.buehne", s=f"{bench._parts['buehne_s']:.1f}")


@check("video", limit=25)
def _video(bench: Bench) -> str:
    """Video mode: seen at once in recordings of others, never on the image for Claude, and gone
    again afterwards.
    """
    box = circle(bench)
    started = time.perf_counter()
    bench.in_video()
    bench.expect(bench.wait(lambda: bench.visible(box) > MANY, 3.0, 0.02), T("kon.s.f.video_leer"))
    on_ms = ms(started)
    bench.expect(
        different(bench.in_photo(box), bench.ground[::-1]) < FEW, T("kon.s.f.video_im_foto")
    )
    bench.expect(bench.curtain.is_on, T("kon.s.f.video_foto_aus"))
    bench.expect(bench.curtain.frame, T("kon.s.f.video_rand"))
    bench.expect(
        bench.wait(lambda: bench.visible(box) > MANY, 1.0, 0.02), T("kon.s.f.video_danach")
    )
    started = time.perf_counter()
    bench.expect(bench.curtain.switch(False) and bench.visible(box) < FEW, T("kon.s.f.video_aus"))
    return T("kon.s.d.video", an=on_ms, aus=ms(started))


class Recording:
    """Constantly records a piece of the screen, as OBS or Discord would, and counts how often the
    drawing was missing in it.
    """

    def __init__(self, box: tuple[int, int, int, int], ground: Any) -> None:
        self.box, self.ground, self.looks, self.missing, self._end = (
            box,
            ground,
            0,
            0,
            threading.Event(),
        )
        self._thread = threading.Thread(target=self._run, daemon=True)

    def _run(self) -> None:
        import mss
        import numpy as np

        left, top, right, bottom = self.box
        with mss.mss() as grabber:
            while not self._end.is_set():
                shot = grabber.grab(
                    {"left": left, "top": top, "width": right - left, "height": bottom - top}
                )
                there = (
                    different(
                        np.frombuffer(shot.bgra, np.uint8).reshape(shot.size[1], shot.size[0], 4)[
                            :, :, :3
                        ],
                        self.ground,
                    )
                    > MANY
                )
                self.looks, self.missing = self.looks + 1, self.missing + (not there)
                time.sleep(0.002)

    def __enter__(self) -> Recording:
        self._thread.start()
        return self

    def __exit__(self, *a: object) -> None:
        self._end.set()
        self._thread.join(1.0)


@check("ohneblinzeln", limit=30)
def _without_blinking(bench: Bench) -> str:
    """The video mode without blinking (underneath.py), only Windows shows that: does the drawing
    stay in a recording of others while it makes images for Claude? Is it missing on these images
    all the same? And do they show what really lies below, the same as the image with fading out?
    """
    from ..desktop import underneath as module

    if (underneath := module.for_windows(bench.stage)) is None:
        raise Skipped(T("kon.s.a.ohneblinzeln"))
    box = circle(bench)
    bench.in_video()
    bench.expect(bench.wait(lambda: bench.visible(box) > MANY, 3.0, 0.02), T("kon.s.f.video_leer"))
    bench.curtain.underneath = underneath
    bench.afterwards(lambda: setattr(bench.curtain, "underneath", None))
    times = []
    with Recording(box, bench.ground) as recording:
        bench.sleep(0.2)
        for _ in range(3):
            started = time.perf_counter()
            pixels, view = bench.photo()
            times.append(ms(started))
    last_look: Any = underneath.last
    (left, top), (right, bottom) = view.to_image(*box[:2]), view.to_image(*box[2:])
    piece = pixels[max(top, 0) : bottom, max(left, 0) : right]
    bench.expect(last_look is not None and recording.looks >= 5, T("kon.s.f.ohneblinzeln_nichts"))
    # even if it fell back to the old way
    bench.expect(
        not recording.missing,
        T(
            "kon.s.f.ohneblinzeln_blinzelt",
            n=recording.missing,
            von=recording.looks,
            warum=", ".join(sorted(set(last_look.why))) or "?",
        ),
    )
    bench.expect(
        last_look.grey_share == 0,
        T("kon.s.f.ohneblinzeln_grau", warum=", ".join(sorted(set(last_look.why)))),
    )
    bench.expect(different(piece, bench.ground[::-1]) < FEW, T("kon.s.f.ohneblinzeln_im_foto"))
    bench.curtain.underneath = None
    started = time.perf_counter()
    old, _ = bench.photo()
    old_ms = ms(started)
    # only in its own window: around it something may be moving
    (left, top), (right, bottom) = (
        view.to_image(*bench.frame()[:2]),
        view.to_image(*bench.frame()[2:]),
    )
    changed = different(
        pixels[max(top, 0) : bottom, max(left, 0) : right].astype(int),
        old[max(top, 0) : bottom, max(left, 0) : right].astype(int),
    )
    bench.expect(changed < 5 * FEW, T("kon.s.f.ohneblinzeln_anders", n=changed))
    others = [
        window
        for window in bench.hands.all_windows()
        if not window.minimized
        and window.hwnd != bench.window.hwnd
        and bench.free_of_blocked((window.left, window.top, window.right, window.bottom), [])
    ][:8]
    # only how many: what the user has open is never in the report
    giving = sum(underneath.images(window) is not None for window in others)
    return T(
        "kon.s.d.ohneblinzeln",
        ms=max(times),
        alt=old_ms,
        blicke=recording.looks,
        n=giving,
        von=len(others),
    )


@check("zuschauen", limit=20)
def _watching(bench: Bench) -> str:
    """What watching needs from Windows (watching.World): text and image of a window even if it is
    not in front, whether something covers it and which tab is open, who makes sound, and a
    download in the downloads that gets finished.
    """
    from ..tasks.watching import FileSign, World

    world = World(bench.morph)
    window: Any = next(
        (window for window in world.windows() if window.hwnd == bench.window.hwnd), None
    )
    bench.expect(
        window is not None and world.exists(window.hwnd) and not world.exists(1),
        T("kon.s.f.zuschauen_fenster"),
    )
    started = time.perf_counter()
    read = world.read(window.hwnd)
    read_ms = ms(started)
    bench.expect(
        read is not None and any(BUTTON in text for text in read.texts), T("kon.s.f.zuschauen_text")
    )
    started = time.perf_counter()
    pixels = world.image(window, None)
    image_ms = ms(started)
    bench.expect(
        pixels is not None
        and different(pixels, BACKGROUND) < pixels.shape[0] * pixels.shape[1] * 0.6,
        T("kon.s.f.zuschauen_bild"),
    )
    # the test window lies on top
    bench.expect(
        world.obstacle(window.hwnd) == "",
        T("kon.s.f.zuschauen_sicht", was=world.obstacle(window.hwnd)),
    )
    browser = [
        window
        for window in world.windows()
        if window.process.lower() in bench.config.rules.browser and not window.minimized
    ][:4]
    # only how many: what the user has open is never in the report
    tabs = sum(
        bool((text := world.read(window.hwnd)) is not None and text.tab) for window in browser
    )
    try:
        sound = world.is_sounding("gibt es nicht.exe")
    finally:
        world.close()  # in this thread: the pointers to the sound output only hold here
    folder = Path(world.folder("", ""))
    bench.expect(folder.is_dir(), T("kon.s.f.zuschauen_ordner"))
    name = f"Morph Selbsttest {os.getpid()}.txt"
    # as Chrome and Edge do it: download under another name, rename at the end
    half, whole = folder / (name + ".crdownload"), folder / name
    for file in (half, whole):
        bench.afterwards(partial(file.unlink, missing_ok=True))
    half.write_text("Test", encoding="utf-8")
    sign = FileSign(world, str(folder), name)
    bench.expect(
        not sign.look(world, 1.0) and not sign.look(world, 2.0), T("kon.s.f.zuschauen_frueh")
    )
    half.rename(whole)
    sign.look(world, 3.0)
    bench.expect(sign.look(world, 4.0) == "ja", T("kon.s.f.zuschauen_datei"))
    return T(
        "kon.s.d.zuschauen",
        lesen=read_ms,
        bild=image_ms,
        tabs=tabs,
        von=len(browser),
        ton=T("kon.s.ja" if sound is not None else "kon.s.nein"),
    )


@check("addon", limit=30)
def _addon(bench: Bench) -> str:
    """Add-ons (addons.py): does the process of its own start, is its window on the screen, is it on
    no image, do clicks go through it, and is it gone at once after "Stopp"?
    """
    addons = getattr(bench.morph, "addons", None)
    if addons is None or (focus := addons.find("fokus")) is None:
        raise Skipped(T("kon.s.a.addon"))
    # only the empty background of the test window: the window of the app is black on every image
    # and goes to the taskbar when previewing, the whole image would get brighter
    windows, started, box = bench.windows, time.perf_counter(), bench.bright_ground()
    left, top, width, height = bench.morph.eyes.screen(bench.screen_number)
    bench.afterwards(lambda: addons.halt("selbsttest"))
    bench.expect(different(bench.in_photo(box), bench.ground[::-1]) < FEW, T("kon.s.f.addon_grund"))
    # here, not where the figure happens to sit: otherwise it would look on the wrong screen
    addons.preview(focus, only_screen=[left, top, width, height])
    run = addons.runs["fokus"]
    bench.wait(lambda: run.state != "startet", 24.0)
    bench.expect(
        run.state == "laeuft", T("kon.s.f.addon_start", grund=run.reason or T("kon.s.f.addon_leer"))
    )
    seconds = time.perf_counter() - started
    its_windows = [
        window
        for window in windows.all_windows()
        if window.title == "Dirigent Add-on" and bench.uia.pid_of(window.hwnd) in run.pids
    ]
    bench.expect(
        its_windows and its_windows[0].right - its_windows[0].left > 600, T("kon.s.f.addon_leer")
    )
    bench.sleep(1.5)  # now it is dark, except on Claude's image
    bench.expect(different(bench.in_photo(box), bench.ground[::-1]) < FEW, T("kon.s.f.addon_foto"))
    window = its_windows[0]
    bench.expect(
        windows.root(
            windows.user32.WindowFromPoint(
                windows.POINT((window.left + window.right) // 2, (window.top + window.bottom) // 2)
            )
        )
        != window.hwnd,
        T("kon.s.f.addon_klick"),
    )
    started = time.perf_counter()
    addons.halt("selbsttest")
    bench.expect(
        bench.wait(lambda: not windows.user32.IsWindowVisible(window.hwnd), 1.5, 0.01),
        T("kon.s.f.addon_bleibt"),
    )
    return T("kon.s.d.addon", s=f"{seconds:.1f}", ms=ms(started))


@check("tafel", limit=35)
def _board(bench: Bench) -> str:
    tools = bench.tools
    tools.new_image(bench.screen_number)
    (left, top, _, _), before = bench.frame(), bench.raw(bench.frame())
    bench.in_video()
    bench.afterwards(tools.wipe_everything)
    started = time.perf_counter()
    tools._w_zeichne(
        [
            {"form": "tafel", "text": "Selbsttest"},
            {"form": "liste", "art": "punkte", "eintraege": ["Äpfel", "Öl", "Übung"]},
        ]
    )
    box = bench.board_box()
    before = before[box[1] - top : box[3] - top, box[0] - left : box[2] - left]

    def changed() -> int:
        """How many pixels are different from before drawing: the target of the test window may lie
        below the board too.
        """
        return different(bench.raw(box), before)

    bench.expect(
        bench.wait(lambda: changed() > MANY, DRAWING_S, 0.05),
        T("kon.s.f.tafel", s=f"{DRAWING_S:.0f}"),
    )
    shown_ms = ms(started)
    bench.sleep(1.5)  # it is still writing
    started, size = time.perf_counter(), (box[2] - box[0]) * (box[3] - box[1])
    tools.wipe_everything()
    bench.expect(
        bench.wait(lambda: changed() < size * 0.12, DRAWING_S, 0.03),
        T("kon.s.f.wischen", s=f"{DRAWING_S:.0f}"),
    )
    gone_ms = ms(started)
    # until the figure has flown home as well
    bench.expect(
        bench.wait(lambda: changed() < 5 * FEW, DRAWING_S, 0.05),
        T("kon.s.f.wischen", s=f"{DRAWING_S:.0f}"),
    )
    return T("kon.s.d.tafel", da=shown_ms, weg=gone_ms)


@check("platz", limit=30)
def _arrangement(bench: Bench) -> str:
    """If one drags at the corner, the content arranges itself to fit the room
    (board_arrangement.py): do the plans arrive on the stage, and how smoothly does it go with
    this graphics card?
    """
    tools = bench.tools
    tools.new_image(bench.screen_number)
    bench.afterwards(tools.wipe_everything)
    tools._w_zeichne(
        [
            {"form": "tafel", "text": "Selbsttest"},
            {
                "form": "netz",
                "knoten": [
                    {"id": "a", "text": "Meer"},
                    {"id": "b", "text": "Wolken"},
                    {"id": "c", "text": "Regen"},
                ],
                "kanten": [
                    {"von": "a", "nach": "b", "text": "verdunstet"},
                    {"von": "b", "nach": "c"},
                ],
            },
            {
                "form": "liste",
                "art": "punkte",
                "eintraege": [
                    "Äpfel aus dem Garten und vom Markt",
                    "Öl",
                    "Übung macht den Meister",
                ],
            },
            {"form": "graph", "kurven": [{"ausdruck": "x^2", "von": 0, "bis": 4}]},
        ]
    )
    bench.sleep(2.5)  # it is still writing
    tools.send_arrangement(
        next(shape["nr"] for shape in tools._standing_on_screen() if shape["form"] == "tafel")
    )
    bench.stage.send({"art": "ziehprobe", "ms": 2600})
    measured = (bench.stage.ask({"art": "messen", "ms": 2200}, 10.0) or {}).get("messung") or {}
    frames = float(measured.get("bilder") or 0) * 1000 / max(float(measured.get("ms") or 0), 1)
    bench.expect(measured, T("kon.s.f.modell_messen", grund="-"))
    bench.expect(
        frames >= FRAMES_PER_S,
        T(
            "kon.s.f.platz_langsam",
            bilder=f"{frames:.0f}",
            laengstes=measured.get("laengstes_ms", "?"),
        ),
    )
    return T("kon.s.d.platz", bilder=f"{frames:.0f}", laengstes=measured.get("laengstes_ms", "?"))


def good_copy(bench: Bench, jpeg: bytes, has_black: bool) -> None:
    """The board on an opaque background, and something is on it.

    If there is a blocked window below, it is rightly black there.
    """
    import numpy as np

    pixels = bench.pixels(jpeg)
    if has_black and bench.blocked():
        has_black, black = False, pixels.max(axis=2) < 6
        if black.mean() > 0.4:
            raise Skipped(T("kon.s.a.verdeckt"))
        pixels = np.where(black[:, :, None], np.median(pixels[~black], axis=0), pixels)
    ground = np.median(pixels, axis=(0, 1))
    is_opaque = (
        ground.min() > 200
        if configuration.appearance(bench.config) == "hell"
        else ground.max() < 90
    )
    bench.expect(
        is_opaque and not has_black,
        T("kon.s.f.kopie_grund", farbe=",".join(str(int(value)) for value in ground)),
    )
    bench.expect(different(pixels, ground) > MANY, T("kon.s.f.kopie_leer"))


@check("zeigen", limit=30)
def _pointing(bench: Bench) -> str:
    """Pointing at a place (pointing.py): is the enlarged image really made, does it lie beside the
    place instead of on it, and does it go again while the mark is still there?
    """
    import numpy as np

    from ..overlay.pointing import Found, magnifier

    dpr = bench.window.state()["dpr"]
    (x, y), radius = bench.middle("ziel"), round(10 * dpr)
    if not bench.free_of_blocked((x - radius, y - radius, x + radius, y + radius)):
        raise Skipped(T("kon.s.a.verdeckt"))
    _, view = bench.photo()
    started = time.perf_counter()
    # the colourful target, there it knows which colour it has to have
    image = bench.eyes.enlarged_url(view, (x - radius, y - radius, x + radius, y + radius), 2.5)
    took = ms(started)
    pixels = bench.pixels(base64.b64decode(image.partition(",")[2]))
    actual = "x".join(str(value) for value in pixels.shape[1::-1])
    bench.expect(
        max(abs(value - 5 * radius) for value in pixels.shape[:2]) <= 1,
        T("kon.s.f.zeigen_gross", soll=f"{5 * radius}x{5 * radius}", ist=actual),
    )
    bench.expect(
        int(np.abs(np.median(pixels, axis=(0, 1)) - np.array(TARGET)).max()) < 60,
        T("kon.s.f.zeigen_bild"),
    )
    left, top, right, bottom = bench.bright_ground()
    middle, upper = (left + right) // 2, top + round(16 * dpr)
    found_at = middle - round(50 * dpr), upper, middle + round(50 * dpr), upper + round(11 * dpr)
    magnified = magnifier(
        Found(found_at, 11 * dpr, (left, top, right, bottom), scale=dpr),
        (left, top, right - left, bottom - top),
    )
    if magnified is None:
        raise Skipped(T("kon.s.a.zeigen_platz"))
    bench.in_video()
    marks = bench.tools.marks
    bench.afterwards(marks.clear)
    ids = marks.put(
        [
            {
                "form": "unterstrich",
                "x": found_at[0],
                "y": found_at[3],
                "x2": found_at[2],
                "y2": found_at[3],
                "lupe": {
                    "bild": image,
                    **dict(zip(("x", "y", "x2", "y2"), magnified.crop, strict=False)),
                    "mal": magnified.scale,
                    "ort": list(magnified.place),
                    "striche": [],
                },
                "hin": list(found_at),
            }
        ],
        60,
    )
    marks.point_out(ids)
    size, underline = (
        (magnified.place[2] - magnified.place[0]) * (magnified.place[3] - magnified.place[1]),
        (found_at[0], found_at[3], found_at[2], found_at[3] + round(9 * dpr)),
    )
    bench.expect(
        bench.wait(lambda: bench.visible(magnified.place) > size * 0.6, 5.0, 0.05),
        T("kon.s.f.zeigen_leer"),
    )
    bench.expect(
        bench.visible((found_at[0], found_at[1], found_at[2], found_at[3] - 2)) < FEW,
        T("kon.s.f.zeigen_verdeckt"),
    )
    marks.let_fade(ids, 0.0, 30.0)
    bench.expect(
        bench.wait(lambda: bench.visible(magnified.place) < FEW, 4.0, 0.05),
        T("kon.s.f.zeigen_bleibt"),
    )
    bench.expect(bench.visible(underline) >= FEW, T("kon.s.f.zeigen_marke"))
    return T("kon.s.d.zeigen", ms=took)


@check("stelle", limit=20, by_hand=True)
def _place_in_text(bench: Bench) -> str:
    """Does Windows find a place in the text, and does it say where it is (uia_scroll.py)?

    It does not scroll here: the test field has no scroll bar that Windows knows.
    """
    from ..desktop.uia_scroll import ScrollView
    from ..overlay.pointing import WindowsThread

    text = "Das Abo Standard. Der Preis beträgt 48 Franken im Monat."
    bench.window.clear()
    bench.click(*bench.middle("feld"))
    bench.hand.type_text(text, bench.make_sure)
    stands(bench, text)
    state = bench.window.state()
    x, y, width, height = state["feld"]
    (left, top), (right, bottom) = (
        bench.move_to_screen(x, y, state),
        bench.move_to_screen(x + width, y + height, state),
    )
    bench.make_sure()
    windows_thread, holder, started = WindowsThread(), [], time.perf_counter()
    try:
        holder.append(windows_thread.call(ScrollView, 5.0, bench.check_stop))
        found = windows_thread.call(
            lambda: holder[0].show("48 Franken im Monat"), 8.0, bench.check_stop
        )
        reason = holder[0].reason
    except (OSError, ImportError, AttributeError) as error:
        found, reason = None, type(error).__name__
    finally:
        windows_thread.close(holder.clear)  # what Windows handed out passes away in its own thread
    if found is None:
        raise Skipped(T("kon.s.a.stelle", grund=reason))
    box = found.box
    bench.expect(
        left - 4 <= box[0] < box[2] <= right + 4 and top - 4 <= box[1] < box[3] <= bottom + 4,
        T("kon.s.f.stelle", x=box[0] - left, y=box[1] - top),
    )
    return T(
        "kon.s.d.stelle",
        ms=ms(started),
        h=round(found.line_height / found.scale),
        skala=round(found.scale * 100),
    )


@check("kopie", limit=35)
def _copying(bench: Bench) -> str:
    """ "Kopier die Tafel" (video_mode.with_stage): for exactly one photo the stage can be seen, on
    an opaque background, and afterwards nowhere again.
    """
    tools = bench.tools
    tools.new_image(bench.screen_number)
    (left, top, _, _), before = bench.frame(), bench.raw(bench.frame())
    bench.afterwards(tools.wipe_everything)
    tools._w_zeichne(
        [
            {"form": "tafel", "text": "Selbsttest"},
            {"form": "liste", "art": "punkte", "eintraege": ["Äpfel", "Öl", "Übung"]},
        ]
    )
    box = bench.board_box()
    started = time.perf_counter()
    jpeg, (width, height), schwarz_da = tools._with_stage(tools._which("tafel"), None, True)
    took = ms(started)
    good_copy(bench, jpeg, schwarz_da)
    before = before[box[1] - top : box[3] - top, box[0] - left : box[2] - left]
    bench.expect(
        not bench.curtain.uncertain and different(bench.raw(box), before) < 5 * FEW,
        T("kon.s.f.kopie_bleibt"),
    )
    return T("kon.s.d.kopie", b=width, h=height, ms=took)


@check("schirme", limit=35)
def _two_screens(bench: Bench) -> str:
    """ "Tafel auf den anderen Bildschirm" (screens.py): it is never on both at the same time,
    nothing stays at the old place, and it can be copied on both.
    """
    if len(bench.windows.monitors()) < 2:
        raise Skipped(T("kon.s.a.ein_schirm"))
    tools = bench.tools
    tools.new_image(bench.screen_number)
    areas = bench.over_everything()
    corners = [tuple(monitor["bereich"][:2]) for monitor in bench.windows.monitors()]
    # every third pixel is enough, and so it looks more often
    before = [bench.raw(area)[::3, ::3].copy() for area in areas]

    def go_home() -> None:
        tools.wipe_everything()
        tools.board_mapping, tools._wished, tools._moved = None, False, None
        tools.stage_on(tools._mapping)

    bench.afterwards(go_home)
    tools.stage_on(tools._mapping)
    bench.video_on()

    def shown(number: int) -> int:
        return different(bench.raw(areas[number])[::3, ::3], before[number]) * 9

    def copy_board() -> None:
        (text, picture), _ = tools._w_ausschnitt("tafel", "ansehen")
        good_copy(bench, base64.b64decode(picture["source"]["data"]), "schwarz" in text["text"])

    tools._w_zeichne(
        [
            {"form": "tafel", "text": "Selbsttest"},
            {"form": "liste", "art": "punkte", "eintraege": ["Äpfel", "Öl", "Übung"]},
        ]
    )
    old_screen = corners.index(tools._lies_at[:2])
    bench.expect(
        bench.wait(lambda: shown(old_screen) > MANY, DRAWING_S, 0.05),
        T("kon.s.f.tafel", s=f"{DRAWING_S:.0f}"),
    )
    copy_board()
    started = time.perf_counter()
    bench.expect(tools.board_to_screen("anderen") == "tafel.umgezogen", T("kon.s.f.schirme_nicht"))
    new_screen, counts = corners.index(tools._lies_at[:2]), [0, 0]

    def has_moved() -> bool:
        # first the new place: if it is still at the old one afterwards, it really is there twice
        counts[0] = shown(new_screen)
        counts[1] = shown(old_screen)
        bench.expect(
            not (counts[0] > MANY and counts[1] > MANY), T("kon.s.f.schirme_beide", ms=ms(started))
        )
        return counts[0] > MANY and counts[1] < 5 * FEW

    bench.expect(
        bench.wait(has_moved, DRAWING_S, 0.01),
        T("kon.s.f.schirme_rest" if counts[0] > MANY else "kon.s.f.schirme_nicht"),
    )
    took = ms(started)
    copy_board()
    bench.expect(
        bench.wait(has_moved, 1.0, 0.01),
        T("kon.s.f.schirme_rest" if counts[0] > MANY else "kon.s.f.schirme_nicht"),
    )
    return T("kon.s.d.schirme", ms=took)


def _measure_model(bench: Bench) -> tuple[dict, str]:
    """Draws the model, turns it and measures. (measurement, why not)."""
    from ..overlay.stage import illness

    tools = bench.tools
    tools.new_image(bench.screen_number)
    tools._w_zeichne([MODEL])
    bench.sleep(2.5)  # it is building itself up
    tools.change_model("drehe")
    answer = bench.stage.ask({"art": "messen", "ms": 2500}, 12.0) or {}
    if answer.get("ok") and answer.get("messung"):
        tools.wipe_everything()
        return answer["messung"], ""
    if not bench.stage.is_alive():
        bench.wait(lambda: bench.stage.reason, 3.0)
        return {}, bench.stage.reason or T("kon.s.f.buehne_tot")
    return {}, str(
        answer.get("grund") or illness(bench.stage.ask({"art": "puls"}, 3.0), 0.0) or "-"
    )[:120]


# what it is called, and what it says if only that one worked
VERSIONS = {
    "": ("kon.s.dreid.voll", ""),
    "schlicht": ("kon.s.dreid.schlicht", "kon.s.f.modell_schlicht"),
    "aus": ("kon.s.dreid.aus", "kon.s.f.modell_aus"),
}


@check("modell", limit=100)
def _model(bench: Bench) -> str:
    """A model with five parts turns: which graphics card draws it, and how smoothly?

    If it kills the stage, it tries more simply version by version (stage.MODEL_SETUP), and always
    from the beginning: if the user's stage has been drawing more simply since a crash and it works
    in full again, it does so from now on as well.
    """
    from ..overlay.stage import MODEL_SETUP

    theirs, reasons = getattr(bench.morph.stage, "model_mode", None), list[str]()
    for three_d in MODEL_SETUP:
        if reasons or theirs and three_d != theirs:
            bench.new_stage(three_d)
        measured, reason = _measure_model(bench)
        bench.morph.log.write(
            "selbsttest_3d",
            fassung=three_d or "voll",
            geht=bool(measured),
            grund=reason,
            laengstes_ms=measured.get("laengstes_ms"),
        )
        if measured or theirs is None:
            break
        reasons.append(f"{T(VERSIONS[three_d][0])}: {reason}")
    bench.expect(measured or theirs is not None, T("kon.s.f.modell_messen", grund=reason))
    bench.expect(measured, T("kon.s.f.modell_absturz", grund="; ".join(reasons)))
    if theirs is not None and three_d != theirs:
        bench.morph.stage.simpler(three_d)
    if reasons:
        raise Fails(T(VERSIONS[three_d][1], grund="; ".join(reasons)))
    card, frames = (
        str(measured.get("karte") or "?")[:120],
        float(measured.get("bilder") or 0) * 1000 / max(float(measured.get("ms") or 0), 1),
    )
    bench.facts["zeichnet"] = card
    bench.expect(measured.get("modell"), T("kon.s.f.modell_weg"))
    bench.expect(
        measured.get("karte") and not SOFTWARE.search(card), T("kon.s.f.modell_karte", karte=card)
    )
    bench.expect(
        measured.get("dreht") or measured.get("ruhig"), T("kon.s.f.modell_steht", karte=card)
    )
    bench.expect(
        frames >= FRAMES_PER_S, T("kon.s.f.modell_langsam", bilder=f"{frames:.0f}", karte=card)
    )
    return T(
        "kon.s.d.modell", bilder=f"{frames:.0f}", karte=card, fassung=T(VERSIONS[three_d][0])
    ) + (" " + T("kon.s.d.ohne_bewegung") if measured.get("ruhig") else "")


@check("bildablage", limit=30)
def _image_clipboard(bench: Bench) -> str:
    """Calculate an image, put it on the clipboard, and another program (the test window) reads it
    out again.
    """
    started = time.perf_counter()
    dib, (width, height) = bench.hands.render_image(SVG, 320, 200)
    took = ms(started)
    _ = bench.window  # first: until Qt is loaded, the clipboard would otherwise stay borrowed
    bench.borrow_clipboard()
    bench.my_number = bench.hands.put_image_on_clipboard(dib)
    state = bench.window.ask("ablage")
    bench.expect(
        state.get("bild") == [width, height],
        T(
            "kon.s.f.bildablage",
            soll=f"{width}x{height}",
            ist="x".join(map(str, state.get("bild") or ())) or "-",
        ),
    )
    bench.expect(
        max(abs(x - y) for x, y in zip(state["farbe"], TARGET, strict=False)) < 40,
        T("kon.s.f.bildfarbe"),
    )
    return T("kon.s.d.bildablage", ms=took)


# without by_hand: there a mouse that wanders by itself would count as "in use", and exactly that is
# to be noticed
@check("zittern", limit=14)
def _jitter(bench: Bench) -> str:
    places = []
    for _ in range(75):
        places.append(bench.hand.cursor())
        bench.sleep(0.02)
    far = max(max(abs(x - places[0][0]), abs(y - places[0][1])) for x, y in places)
    if far > MOVED_PX:
        raise Skipped(T("kon.s.a.maus"))
    bench.expect(far <= bench.hand.JITTER, T("kon.s.f.zittern", px=far, schwelle=bench.hand.JITTER))
    return T("kon.s.d.zittern", px=far, schwelle=bench.hand.JITTER)


@check("klick", limit=30, by_hand=True)
def _click(bench: Bench) -> str:
    """As Claude clicks: find the target in the image, convert, click.

    On every screen, because of the scaling.
    """
    lines = []
    for number in range(bench.eyes.count()):
        if bench._lies_on != number:
            bench.place(number)
            bench.sleep(0.2)
        state = bench.window.state()
        x, y, width, height = state["ziel"]
        if not bench.free_of_blocked(
            (
                *bench.move_to_screen(x, y, state),
                *bench.move_to_screen(x + width, y + height, state),
            )
        ):
            raise Skipped(T("kon.s.a.verdeckt"))
        pixels, view = bench.photo(number)
        frame = bench.frame()
        # only look in its own window: the same colour may be in the taskbar as well
        (left, top), (right, bottom) = view.to_image(*frame[:2]), view.to_image(*frame[2:])
        place: Any = spot(
            pixels[max(top, 0) : bottom, max(left, 0) : right], TARGET, (max(left, 0), max(top, 0))
        )
        bench.expect(place, T("kon.s.f.klick_ziel", nr=number + 1))
        x, y = view.to_screen(*place)
        bench.window.clear()
        bench.click(x, y)
        event = bench.wait(
            lambda: next(
                (event for event in bench.window.state()["ereignisse"] if event["art"] == "runter"),
                None,
            ),
            1.5,
        )
        bench.expect(event, T("kon.s.f.klick_weg", nr=number + 1))
        state = bench.window.state()
        target_x, target_y, width, height = state["ziel"]
        far = (
            math.hypot(event["x"] - target_x - width / 2, event["y"] - target_y - height / 2)
            * state["dpr"]
        )
        values = {"nr": number + 1, "prozent": round(state["dpr"] * 100), "px": f"{far:.1f}"}
        bench.expect(far <= CLICK_PX, T("kon.s.f.klick", **values))
        lines.append(T("kon.s.d.klick", **values))
    return ", ".join(lines)


@check("knoepfe", limit=15, by_hand=True)
def _buttons(bench: Bench) -> str:
    """The buttons on the card and at the figure (controls.py): is the hook listening, and does a
    click of Morph's own still go through without counting as a yes?
    """
    x, y = bench.middle("ziel")
    bench._place_stage(bench.stage)
    answer = bench.stage.ask({"art": "fangprobe", "x": x, "y": y}, 4.0)
    bench.expect(answer and answer.get("ok") and answer.get("hoert"), T("kon.s.f.knoepfe_taub"))
    bench.expect(not answer.get("verdeckt"), T("kon.s.f.knoepfe_verdeckt"))
    bench.window.clear()
    bench.click(x, y)
    arrived = bench.wait(lambda: "hoch" in bench.kinds(), 1.5)
    answer = bench.stage.ask({"art": "fangprobe"}, 4.0) or {}
    bench.expect(arrived, T("kon.s.f.knoepfe_weg"))
    bench.expect(answer.get("sah"), T("kon.s.f.knoepfe_taub"))
    bench.expect(not answer.get("gemeldet"), T("kon.s.f.knoepfe_ja"))
    bench.expect(not answer.get("repariert"), T("kon.s.f.knoepfe_buehne"))
    return T("kon.s.d.knoepfe", n=answer["sah"])


@check("eingabefeld", limit=15, by_hand=True)
def _input_field(bench: Bench) -> str:
    """Typing at the figure (controls.build_input): does the field take the keyboard, is it exactly
    in its place, and does the program before it have it again afterwards? Nothing is typed.
    """
    x, y = bench.middle("feld")
    bench.afterwards(lambda: bench.stage.ask({"art": "feldprobe"}, 3.0))
    answer = (
        bench.stage.ask({"art": "feldprobe", "kasten": [x - 120, y - 14, x + 120, y + 14]}, 5.0)
        or {}
    )
    bench.expect(answer.get("offen") and answer.get("vorn"), T("kon.s.f.eingabefeld"))
    far = max(abs(i - j) for i, j in zip(answer["kasten"], answer["soll"], strict=False))
    bench.expect(far <= 2, T("kon.s.f.eingabefeld_ort", px=far))
    answer = bench.stage.ask({"art": "feldprobe"}, 5.0) or {}
    bench.expect(
        answer.get("offen") is False
        and bench.wait(
            lambda: bench.windows.user32.GetForegroundWindow() == bench.window.hwnd, 1.5
        ),
        T("kon.s.f.eingabefeld_zurueck"),
    )
    return T("kon.s.d.eingabefeld", px=far)


@check("felder", limit=20, by_hand=True)
def _fields(bench: Bench) -> str:
    """Does Windows say which field has the focus and what buttons are called?

    The gatekeeper depends on that. Foreign names never get into the report.
    """
    bench.click(*bench.middle("feld"))
    # the first time the program only builds its tree for Windows
    bench.wait(lambda: bench.hands.target_in_focus().element == FIELD, 2.0, 0.1)
    started = time.perf_counter()
    target = bench.hands.target_in_focus()
    took = ms(started)
    bench.make_sure()
    bench.expect(
        target.readable and target.element == FIELD and target.role in ("edit", "document"),
        T(
            "kon.s.f.fokus",
            typ=target.role or "-",
            name=T("kon.s.ja" if target.element else "kon.s.nein"),
        ),
    )
    button = bench.hands.target_at(*bench.middle("knopf"))
    bench.expect(
        button.role == "button" and button.element == BUTTON,
        T("kon.s.f.knopf", typ=button.role or "-"),
    )
    bench.expect(bench.hands.target_at(*bench.middle("passwort")).password, T("kon.s.f.passwort"))
    started = time.perf_counter()
    entries = bench.hands.elements()
    list_took = ms(started)
    bench.expect(
        any(element.name == BUTTON for element in entries), T("kon.s.f.elemente", n=len(entries))
    )
    return T("kon.s.d.felder", ms=took, n=len(entries), liste=list_took) + ". " + _symbol(bench)


def _symbol(bench: Bench) -> str:
    """A button without a name (buttons.py): does Windows hand out all buttons at once, and what
    does it say about this one? If something of it is missing, that is no failure, but it is in
    the report.
    """
    started = time.perf_counter()
    everything = bench.hands.survey()
    took, place = ms(started), bench.middle("symbol")
    bench.expect(
        everything is not None and any(element.name == BUTTON for element in everything),
        T("kon.s.f.umschau"),
    )
    # Qt calls a toggle a check box
    element: Any = next(
        (
            element
            for element in everything
            if element.role in ("button", "checkbox")
            and math.dist((element.x, element.y), place) <= CLICK_PX
        ),
        None,
    )
    bench.expect(element is not None, T("kon.s.f.symbol", n=len(everything)))
    yes_no = lambda x: T("kon.s.ja" if x else "kon.s.nein")  # noqa: E731
    return T(
        "kon.s.d.symbol",
        ms=took,
        typ=element.role,
        tooltip=yes_no(ICON in (element.help_text, element.name)),
        kennung=yes_no("Symbol" in element.automation_id),
        schalter=yes_no(element.toggle),
    )


def stands(bench: Bench, wanted: str) -> None:
    """Is exactly this in the field?

    The report only names the position, never the content: maybe the user has typed in between.
    """
    bench.wait(lambda: bench.window.state()["text"] == wanted, 2.0, 0.05)
    actual = bench.window.state()["text"]
    if actual != wanted:
        position = next(
            (i for i, (a, b) in enumerate(zip(wanted, actual, strict=False)) if a != b),
            min(len(wanted), len(actual)),
        )
        raise Fails(
            T(
                "kon.s.f.text",
                ab=position + 1,
                soll=len(wanted),
                ist=len(actual),
                zeichen=repr(wanted[position : position + 1]),
            )
        )


@check("tippen", limit=15, by_hand=True)
def _typing(bench: Bench) -> str:
    bench.window.clear()
    bench.click(*bench.middle("feld"))
    started = time.perf_counter()
    bench.hand.type_text(TEXT, bench.make_sure)
    took = ms(started)
    stands(bench, TEXT)
    return T("kon.s.d.tippen", n=len(TEXT), ms=took)


@check("einfuegen", limit=20, by_hand=True)
def _pasting(bench: Bench) -> str:
    """Several lines in one piece via the clipboard, on the same way as a task
    (Toolbox._write_text), including putting it back.
    """
    from ..safety.gatekeeper import check

    bench.borrow_clipboard()
    bench.clipboard.set_text(BEFORE)
    bench.window.clear()
    bench.click(*bench.middle("feld"))
    tools, target = bench.writing_tools, bench.hands.target_in_focus()
    tools.text_restore_s = RESTORE_S

    def in_between() -> Any:
        bench.make_sure()
        return bench.hands.target_in_focus()

    verdict = check("type", {"text": TEXT, "am_stueck": True}, target, bench.config.rules).kind
    started = time.perf_counter()
    tools._write_text(TEXT, target, in_between, verdict, in_one_piece=True)
    took = ms(started)
    stands(bench, TEXT)
    bench.expect(
        bench.wait(lambda: bench.clipboard.read() == ("text", BEFORE), 4.0, 0.1),
        T("kon.s.f.zurueckgelegt"),
    )
    return T("kon.s.d.einfuegen", n=len(TEXT), ms=took)


@check("entwurf", limit=15, by_hand=True)
def _draft(bench: Bench) -> str:
    """Does it notice whether what was typed is still in the field (uia.field_trace, uia.drafts)?

    Otherwise a card comes at every unnamed click after typing.
    """
    text = "Morph Selbsttest"
    bench.window.clear()
    bench.click(*bench.middle("feld"))
    bench.hand.type_text(text, bench.make_sure)
    stands(bench, text)
    place, started = bench.middle("feld"), time.perf_counter()
    field_trace = bench.hands.field_trace(text)
    took = ms(started)
    bench.make_sure()
    bench.expect(
        field_trace is not None and field_trace.readable,
        T("kon.s.f.entwurf_spur", was=T("kon.s.nein" if field_trace is None else "kon.s.ja")),
    )
    bench.expect(bench.hands.drafts([field_trace], *place)[0], T("kon.s.f.entwurf_weg"))
    bench.window.clear()
    bench.expect(
        bench.wait(lambda: bench.hands.drafts([field_trace], *place)[1], 1.5, 0.1),
        T("kon.s.f.entwurf_da"),
    )
    return T("kon.s.d.entwurf", ms=took)


@check("tabs", limit=10)
def _tabs(bench: Bench) -> str:
    """Does Windows say which page is in front in a browser (pages.py)?

    Whether a text in another tab still triggers cards here depends on it. Only reading, on a window
    that is open already; which page it is is never in the report.
    """
    from types import SimpleNamespace

    from ..audio.other_sounds import windows_page
    from ..safety.gatekeeper import why_blocked

    for window in bench.windows.all_windows():
        x, y = (window.left + window.right) // 2, (window.top + window.bottom) // 2
        if (
            window.minimized
            or window.process.lower() not in bench.config.rules.browser
            or why_blocked(window.process, window.title, bench.config.rules)
            or bench.windows.root(bench.windows.user32.WindowFromPoint(bench.windows.POINT(x, y)))
            != window.hwnd
        ):
            continue
        started = time.perf_counter()
        page, page_ms = bench.uia.page_at(x, y), ms(started)
        started = time.perf_counter()
        host, host_ms = windows_page(SimpleNamespace(hwnd=window.hwnd)).address, ms(started)
        bench.expect(page or host, T("kon.s.f.tabs"))
        return T(
            "kon.s.d.tabs",
            seite=T("kon.s.ja" if page else "kon.s.nein"),
            ms=page_ms,
            rechner=T("kon.s.ja" if host else "kon.s.nein"),
            ms2=host_ms,
        )
    raise Skipped(T("kon.s.a.tabs"))


@check("genau", limit=15, by_hand=True)
def _exact_word(bench: Bench) -> str:
    """ "Schreib steh hier statt steh": does Windows select exactly the word that is meant in the
    field and nothing else (uia_text.select_in_field)?
    """
    from ..desktop import uia_text

    text = "steh auf, ich steh hier, steh"
    bench.window.clear()
    bench.click(*bench.middle("feld"))
    bench.hand.type_text(text, bench.make_sure)
    stands(bench, text)
    read = uia_text.read_field()
    bench.expect(read is not None and read[0].rstrip() == text, T("kon.s.f.genau_lesen"))
    started = time.perf_counter()
    selected = uia_text.select_in_field("steh auf, ich ", "steh")
    took = ms(started)
    bench.make_sure()
    bench.expect(
        selected == ("steh auf, ich ", "steh"),
        T(
            "kon.s.f.genau",
            ist=T("kon.s.f.genau_nichts")
            if selected is None
            else T("kon.s.f.genau_statt", ab=len(selected[0]) + 1, n=len(selected[1])),
        ),
    )
    bench.hand.type_text("stehe", bench.make_sure)
    stands(bench, "steh auf, ich stehe hier, steh")
    return T("kon.s.d.genau", ms=took)


@check("zurueck", limit=15, by_hand=True)
def _undo(bench: Bench) -> str:
    """Does it really take back its last step (building_together.py)?

    Ctrl+Z in its own field, and its own window back to its place.
    """
    from ..common import configuration

    if not configuration.experiment_on(bench.config, "austausch"):
        raise Skipped(T("kon.s.a.versuch_aus"))
    from ..tasks.building_together import Steps

    text, tools = "Morph nimmt das hier zurück", bench.writing_tools
    steps, hwnd = Steps(tools), bench.window.hwnd
    bench.window.clear()
    bench.click(*bench.middle("feld"))
    bench.hand.type_text(text, bench.make_sure)
    stands(bench, text)
    steps._typed_text([text], 1)
    started = time.perf_counter()
    with bench.only_in(tools, hwnd):
        steps.undo()
    stands(bench, "")
    took = ms(started)
    old = [window for window in bench.hands.all_windows() if window.hwnd == hwnd]
    if not old:  # Windows does not list it among the windows: then it stays with the text
        return T("kon.s.d.zurueck_text", ms=took)
    window = old[0]
    bench.windows.set_rect(
        hwnd,
        window.left + 60,
        window.top + 40,
        window.right - window.left - 60,
        window.bottom - window.top - 40,
    )
    steps._undo_windows(old, hwnd)
    now_there = next(
        (candidate for candidate in bench.hands.all_windows() if candidate.hwnd == hwnd), None
    )
    bench.expect(
        now_there is not None
        and max(
            abs(a - b)
            for a, b in zip(
                (now_there.left, now_there.top, now_there.right, now_there.bottom),
                (window.left, window.top, window.right, window.bottom),
                strict=False,
            )
        )
        <= 8,
        T("kon.s.f.zurueck_fenster"),
    )
    return T("kon.s.d.zurueck", ms=took)


def sequence_worked(bench: Bench, answer: str) -> None:
    """The first line says at which step it stopped and why; below that would be what is on the
    screen.
    """
    bench.expect(
        answer.startswith("OK"), T("kon.s.f.folge_haelt", grund=answer.split("\n", 1)[0][:200])
    )


@check("folge", limit=25, by_hand=True)
def _sequence(bench: Bench) -> str:
    """Several actions by name (sequence.py): does Windows find the target itself (uia.search), and
    does it name what is in the field afterwards (uia.field_text)?
    """
    text, tools = "Morph Folge", bench.writing_tools
    bench.window.clear()
    place, started = bench.middle("knopf"), time.perf_counter()
    found = bench.hands.search(BUTTON)
    took = ms(started)
    bench.expect(found is not None, T("kon.s.f.folge_suche"))
    bench.expect(
        any(
            element.role == "button"
            and element.name == BUTTON
            and math.dist((element.x, element.y), place) <= CLICK_PX
            for element in found
        ),
        T("kon.s.f.folge_fund", n=len(found)),
    )
    started = time.perf_counter()
    with bench.only_in(tools, bench.window.hwnd):
        answer, _ = tools._w_folge(
            [
                {"tu": "klick", "was": BUTTON},
                {"tu": "tippe", "was": text, "feld": FIELD},
                {"tu": "warte", "dann": {"da": PASSWORD}},
            ]
        )
    whole_ms = ms(started)
    sequence_worked(bench, answer)
    stands(bench, text)
    state = bench.window.state()
    x, y, width, height = state["knopf"]
    bench.expect(
        any(
            event["art"] == "runter"
            and x <= event["x"] <= x + width
            and y <= event["y"] <= y + height
            for event in state["ereignisse"]
        ),
        T("kon.s.f.folge_klick"),
    )
    bench.expect(bench.hands.field_text() == text, T("kon.s.f.folge_feld"))
    return T("kon.s.d.folge", ms=whole_ms, suche=took)


@check("reflexalltag", limit=25, by_hand=True)
def _everyday_reflex(bench: Bench) -> str:
    """Reflexes in everyday use (everyday_reflexes.py): does it find the match that fits the content
    although it has a different name, and how long does Windows need to name everything that
    could be meant?
    """
    if getattr(bench.morph, "everyday_reflexes", None) is None:
        raise Skipped(T("kon.s.a.reflexalltag"))
    from ..reflex.everyday_reflexes import Grips, fill

    text, tools = "Morph Reflex", bench.writing_tools
    bench.window.clear()
    started = time.perf_counter()
    everything = bench.hands.elements()
    listing_ms = ms(started)
    plan = fill(
        [
            {"tu": "klick", "was": "{was}", "passt": True, "art": "knopf"},
            {"tu": "tippe", "was": "{text}", "feld": FIELD},
        ],
        {"was": BUTTON.split()[0], "text": text},
    )
    started = time.perf_counter()
    with bench.only_in(tools, bench.window.hwnd):
        answer, _ = Grips(tools).run(plan)
    whole_ms = ms(started)
    sequence_worked(bench, answer)
    stands(bench, text)
    state = bench.window.state()
    x, y, width, height = state["knopf"]
    bench.expect(
        any(
            event["art"] == "runter"
            and x <= event["x"] <= x + width
            and y <= event["y"] <= y + height
            for event in state["ereignisse"]
        ),
        T("kon.s.f.folge_klick"),
    )
    return T("kon.s.d.reflexalltag", ms=whole_ms, nennen=listing_ms, n=len(everything))


# the choice under "Default terminal" in Windows
CLASSIC, WINDOWS_DECIDES = (
    "{B23D10C0-E52E-411E-9D5B-C09FDF709C7D}",
    "{00000000-0000-0000-0000-000000000000}",
)


def windows_terminal() -> str:
    """The path of wt.exe if Windows opens a PowerShell in the Windows Terminal on this PC; "" means
    in the classic console. That is how Morph gets its terminal as well.
    """
    if sys.platform != "win32":
        return ""
    import winreg

    path = shutil.which("wt") or str(
        Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WindowsApps" / "wt.exe"
    )
    if not os.path.lexists(path):  # a link to an app: exists() fails with it
        return ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Console\%%Startup") as key:
            choice = str(winreg.QueryValueEx(key, "DelegationTerminal")[0]).upper()
    except OSError:  # never chosen
        choice = WINDOWS_DECIDES
    # since Windows 11 22H2 Windows takes the new one by itself
    return (
        ""
        if choice == CLASSIC or choice == WINDOWS_DECIDES and sys.getwindowsversion().build < 22621
        else path
    )


def own_terminal(title: str, wt: str = "") -> subprocess.Popen:
    """A PowerShell in a window of its own, never as a tab in one that is open already: in the
    Windows Terminal (wt) with "-w new", otherwise in the classic console. conhost.exe in front
    bypasses the terminal that is set in Windows.
    """
    system = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32"
    shell = [str(system / "WindowsPowerShell" / "v1.0" / "powershell.exe"), "-NoLogo", "-NoProfile"]
    if wt:
        return subprocess.Popen(
            [wt, "-w", "new", "new-tab", "--title", title, "--suppressApplicationTitle", *shell],
            cwd=system,
        )
    return subprocess.Popen(
        [
            str(system / "conhost.exe"),
            *shell,
            "-NoExit",
            "-Command",
            f"$Host.UI.RawUI.WindowTitle = '{title}'",
        ],
        cwd=system,
    )


def _what_arrives(bench: Bench, hwnd: int) -> str:
    """The command did not arrive.

    Does anything arrive at all, and on which way? Only in its own window, never with Enter. A
    character: without a key, as it types into all other windows.
    """
    windows = bench.windows

    def arrives(action: Callable[[], object]) -> bool:
        bench.make_sure(hwnd)
        before = bench.hands.terminal()
        action()
        return bool(bench.wait(lambda: bench.hands.terminal() != before, 1.5, 0.05))

    menu = windows.close_menu()  # if a menu was open, it is closed now
    character = arrives(
        lambda: windows._send([windows._character(97), windows._character(97, True)])
    )
    key_press = arrives(lambda: windows._send([windows._key(66), windows._key(66, True)]))
    message = (
        arrives(lambda: windows.post_characters(hwnd, "c"))
        if windows.is_classic_console(hwnd)
        else False
    )
    return T(
        "kon.s.f.terminal_wege",
        **{
            name: T("kon.s.ja" if value else "kon.s.nein")
            for name, value in (
                ("menue", menu),
                ("zeichen", character),
                ("taste", key_press),
                ("nachricht", message),
            )
        },
    )


@check("terminal", limit=45, by_hand=True)
def _terminal(bench: Bench) -> str:
    """The terminal that this PC really uses.

    For a long time only the classic console was checked, and that was red on PCs with the Windows
    Terminal although nobody ever types there.
    """
    return _two_commands(bench, windows_terminal())


@check("konsole", limit=45, by_hand=True)
def _console(bench: Bench) -> str:
    """The classic console.

    If this PC does not use it, it is no failure if it does not work: the reason is there all the
    same.
    """
    if not windows_terminal():
        return T("kon.s.d.konsole_gleich")
    try:
        return _two_commands(bench, "")
    except (Fails, OSError) as error:
        raise Skipped(T("kon.s.a.konsole", grund=error)) from None


def _two_commands(bench: Bench, wt: str) -> str:
    """Two commands that only show something, in its own window: does what it types arrive, does it
    read the prompt, does it wait for the end, and does no card come meanwhile?
    """
    from ..safety.terminal_commands import prompt_in

    title, hwnd = f"{TITLE} Terminal", 0
    others = {window.hwnd for window in bench.windows.all_windows()}
    process = own_terminal(title, wt)

    def find_window() -> int:
        return next(
            (
                window.hwnd
                for window in bench.windows.all_windows()
                if window.title.endswith(title) and window.hwnd not in others
            ),
            0,
        )

    def close() -> None:
        # wt.exe has long ended by then, and the terminal may also hold the user's windows: only
        # close this window, never the program
        if wt:
            if hwnd or find_window():
                bench.windows.close_window(hwnd or find_window())
            for _ in range(80):  # four seconds
                if not find_window():
                    return
                time.sleep(0.05)
            raise OSError(T("kon.s.f.terminal_offen"))
        if hwnd and process.poll() is None:
            bench.windows.close_window(hwnd)
        try:
            process.wait(3)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(1)

    bench.afterwards(close)
    started = time.perf_counter()
    hwnd = bench.wait(find_window, 8.0, 0.1)
    if wt and not hwnd:  # that says nothing about whether it can type in it
        raise Skipped(T("kon.s.a.terminal_auf"))
    bench.expect(hwnd, T("kon.s.f.terminal_auf"))
    bench.expect(
        bench.wait(lambda: bench.windows.bring_to_front(hwnd), 2.0, 0.2), T("kon.s.f.terminal_vorn")
    )
    bench.expect(
        bench.wait(
            lambda: (
                (terminal_now := bench.hands.terminal()) is not None
                and (prompt := prompt_in(terminal_now[1])) is not None
                and prompt.shell == "powershell"
            ),
            6.0,
            0.1,
        ),
        T(
            "kon.s.f.terminal_lesen",
            da=T("kon.s.nein" if bench.hands.terminal() is None else "kon.s.ja"),
        ),
    )
    opened_ms, tools = ms(started), bench.writing_tools
    commands = ["Get-Date", "git --version" if shutil.which("git") else "Get-Location"]
    # like a task with the key held
    tools.card_policy.others_may_speak, tools.card_policy.with_talk_key, tools.echo_s = (
        lambda: False,
        lambda: True,
        0.0,
    )
    started = time.perf_counter()
    try:
        with bench.only_in(tools, hwnd):
            answer, _ = tools._w_folge(
                [{"tu": "befehl", "was": command, "bis_s": 8} for command in commands]
            )
    finally:
        tools.card_policy.others_may_speak, tools.card_policy.with_talk_key = (
            lambda: True,
            lambda: False,
        )
    took = ms(started)
    # what is there afterwards says what it was: only in its own window, there is nothing of the
    # user's in it
    if not answer.startswith("OK"):
        bench.sleep(3.0)
        bench.make_sure(hwnd)
        terminal_now, role = bench.hands.terminal(), bench.hands.target_in_focus().role
        last = next(
            (
                line.strip()
                for line in reversed((terminal_now[1] if terminal_now else "").splitlines())
                if line.strip()
            ),
            "-",
        )
        raise Fails(
            T(
                "kon.s.f.terminal_halt",
                grund=answer.split("\n", 1)[0][:260],
                zeile=last[-80:],
                typ=role or "-",
            )
            + " "
            + _what_arrives(bench, hwnd)
        )
    return T(
        "kon.s.d.terminal",
        n=len(commands),
        ms=took,
        auf=opened_ms,
        echo=f"{tools.echo_s:.1f}",
        wo=T("kon.s.wt" if wt else "kon.s.conhost"),
    )


@check("ziehen", limit=20, by_hand=True)
def _dragging(bench: Bench) -> str:
    """Drag and drop; and if somebody reaches for the mouse meanwhile, Escape comes before the
    button goes up: otherwise the file would fall somewhere.
    """
    left, top, _, _ = bench.free_ground()
    x, y = left + 60, top + 60
    bench.afterwards(bench.mouse_up)
    bench.window.clear()
    bench.make_sure()
    bench.hand.drag(x, y, x + 240, y + 60)
    bench.expect(bench.wait(lambda: bench.kinds()[-1:] == ["hoch"], 1.5), T("kon.s.f.ziehen"))
    state = bench.window.state()
    far = math.dist(
        *[
            (event["x"] * state["dpr"], event["y"] * state["dpr"])
            for event in (state["ereignisse"][0], state["ereignisse"][-1])
        ]
    )
    bench.expect(
        abs(far - math.hypot(240, 60)) <= 10,
        T("kon.s.f.ziehen_weit", soll=round(math.hypot(240, 60)), ist=round(far)),
    )
    bench.window.clear()
    bench.make_sure()
    finished = threading.Event()

    def other_hand() -> None:
        finished.wait(0.08)
        for _ in range(60):
            if finished.wait(0.008):
                return
            cursor_x, cursor_y = bench.hand.cursor()
            bench.windows.user32.SetCursorPos(cursor_x + 9, cursor_y + 7)

    intruder = threading.Thread(target=other_hand, daemon=True)
    intruder.start()
    try:
        bench.hand.drag(x, y, x + 240, y + 60)
        noticed = False
    except OSError:
        noticed = True
    finally:
        finished.set()
        intruder.join(1.0)
        bench.hand.release()  # that was not the user
    bench.expect(noticed, T("kon.s.f.ziehen_weiter"))
    kinds = bench.wait(lambda: "hoch" in (kinds_now := bench.kinds()) and kinds_now, 1.5)
    bench.expect(
        kinds and not bench.windows.user32.GetAsyncKeyState(1) & 0x8000, T("kon.s.f.maustaste")
    )
    bench.expect(
        "esc" in kinds and kinds.index("esc") < kinds.index("hoch"),
        T("kon.s.f.ziehen_esc", folge=", ".join(kinds)),
    )
    return T("kon.s.d.ziehen")


@check("maushand", limit=12, by_hand=True)
def _mouse_hand(bench: Bench) -> str:
    """If a program sets the pointer, that is no hand: Windows saw no input.

    Otherwise every dialog that fetches it to its button would hold up the task.
    """
    from ..desktop import windows

    hand, before = bench.hand, bench.hand.cursor()
    bench.expect(windows.last_input() is not None, T("kon.s.f.maushand_stumm"))
    reported, old = [], hand.report
    hand.report = lambda **fields: reported.append(fields)

    def restore() -> None:
        hand.report = old
        hand.release()

    bench.afterwards(restore)
    hand.release()
    hand.remember_mouse()
    bench.windows.user32.SetCursorPos(before[0] + (200 if before[0] < 600 else -200), before[1])
    bench.wait(lambda: hand.look() or reported, 1.0, 0.02)
    was_taken = hand.taken_over()
    bench.windows.user32.SetCursorPos(*before)
    hand.release()  # that was not the user
    if was_taken and reported and reported[-1].get("eingabe") and reported[-1]["weit"] != 200:
        raise Skipped(T("kon.s.a.maus"))
    bench.expect(
        not was_taken and reported and reported[0]["art"] == "programm",
        T("kon.s.f.maushand", was=(reported or [{}])[0].get("art", "-")),
    )
    return T("kon.s.d.maushand")


@check("stopp", limit=20, by_hand=True)
def _stopping(bench: Bench) -> str:
    """Escape arrives, and the stop key works in the middle of dragging too.

    It is pressed by the program and read by the same loop as always.
    """
    key, windows = bench.config["tasten"]["stopp"], bench.windows
    bench.window.clear()
    # Escape twice in quick succession would be a real emergency stop, and one has just come while
    # dragging
    bench.sleep(0.8)
    bench.make_sure()
    seen: list[bool] = []
    bench.hand.hold("escape", 0.15, lambda: seen.append(windows.is_pressed("esc")))
    bench.expect(any(seen) and bench.wait(lambda: "esc" in bench.kinds(), 1.0), T("kon.s.f.esc"))
    # it switches something over: do not press it for the user
    if key in ("scrolllock", "capslock"):
        raise Skipped(T("kon.s.a.stopptaste"))
    bench.sleep(0.8)
    left, top, _, _ = bench.free_ground()
    bench.afterwards(bench.mouse_up)
    errors: list[str] = []

    def drag() -> None:
        try:
            bench.hand.drag(left + 60, top + 60, left + 300, top + 120)
        except OSError as error:
            errors.append(str(error))

    with bench.stop_rehearsal() as arrived:
        bench.make_sure()
        thread = threading.Thread(target=drag, daemon=True)
        thread.start()
        bench.sleep(0.08)
        started = time.perf_counter()
        windows._send([windows._key(windows.POLL_CODES[key])])
        try:
            bench.expect(bench.wait(arrived.is_set, 1.5, 0.002), T("kon.s.f.stopptaste", taste=key))
        finally:
            windows._send([windows._key(windows.POLL_CODES[key], True)])
        took = ms(started)
        thread.join(2.0)
    bench.expect(
        not thread.is_alive() and not windows.user32.GetAsyncKeyState(1) & 0x8000,
        T("kon.s.f.maustaste"),
    )
    bench.expect(not errors, errors[0] if errors else "")
    return T("kon.s.d.stopp", ms=took)


@check("reflex", limit=20, by_hand=True)
def _reflex(bench: Bench) -> str:
    """Reflexes (reflexes.py): how fast does it look, how fast does Windows say what lies there, and
    how fast is a held key up after "Stopp"? And none of them clicks into the password field.
    """
    if getattr(bench.morph, "reflexes", None) is None:
        raise Skipped(T("kon.s.a.reflex"))
    from ..reflex.reflex_language import Program
    from ..reflex.reflexes import ABILITIES, Field
    from ..reflex.reflexes import Run as Reflexlauf

    ground, fields = bench.morph.reflexes.ground(), {}
    window = ground.window(bench.window.hwnd)
    for what in ("ziel", "knopf", "passwort"):
        x, y = bench.middle(what)
        fields[what] = Field(what, "stelle", x - window.left - 10, y - window.top - 10, 20, 20)

    def run(source: str, stop: Callable[[], bool] = lambda: False) -> Any:
        bench.make_sure()
        ground.remember_mouse()
        return Reflexlauf(
            ground, window, fields, Program(source, ABILITIES), bench.config.rules, stop, 6.0
        ).execute()

    def median(action: Callable[[], object]) -> float:
        times = []
        for _ in range(9):
            started = ground.clock()
            action()
            times.append((ground.clock() - started) * 1000)
        return float(round(sorted(times)[4], 1))

    def ask_what_is_at(what: str) -> object:
        return ground.target_at(*bench.middle(what))

    # this is how large a playing field is
    image_ms = median(
        lambda: ground.photo(
            window.left, window.top, min(window.width, 520), min(window.height, 900)
        )
    )
    button_ms, area_ms = (median(partial(ask_what_is_at, what)) for what in ("knopf", "ziel"))
    bench.expect(
        ground.target_at(*bench.middle("knopf")).element == BUTTON, T("kon.s.f.reflex_knopf")
    )
    result = run(f'punkte(1 if aehnlich(farbe("ziel"), {tuple(TARGET)}, 70) else 0)')
    bench.expect(
        result.ending == "fertig" and result.points == 1,
        T("kon.s.f.reflex_farbe", grund=result.text or result.ending),
    )
    result = run('klick("passwort")')
    bench.expect(result.ending == "gesperrt", T("kon.s.f.passwort"))
    # many into the same area; the test window does nothing on it
    result = run('blind()\nfor i in range(20):\n    klick("ziel")')
    bench.expect(
        result.ending == "fertig" and result.clicks == 20,
        T("kon.s.f.reflex_klicks", grund=result.text or result.ending),
    )
    each = round(1000 * result.seconds / 20, 1)
    around = []
    timer = threading.Timer(0.25, lambda: around.append(ground.clock()))
    timer.start()
    result = run('blind()\nunten("right")\nwhile True:\n    warte(0.05)', lambda: bool(around))
    released_ms = round((ground.clock() - around[0]) * 1000) if around else 9999
    bench.expect(
        result.ending == "stopp"
        and not bench.windows.user32.GetAsyncKeyState(39) & 0x8000
        and released_ms < 150,
        T("kon.s.f.reflex_taste", ms=released_ms),
    )
    return T(
        "kon.s.d.reflex", bild=image_ms, knopf=button_ms, flaeche=area_ms, je=each, los=released_ms
    )


# -- facts about the PC ---------------------------------------------------------------------------
def code_id(folder: Path | None = None) -> str:
    """Eight characters that show whether two PCs have the same code: the version number alone does
    not say so.
    """
    digest, folder = hashlib.sha256(), folder or configuration.PACKAGE
    for path in sorted(
        [*folder.rglob("*.py"), *(folder / "web").glob("*.*s*")], key=lambda path: path.name
    ):
        digest.update(path.name.encode() + path.read_bytes().replace(b"\r\n", b"\n"))
    return digest.hexdigest()[:8]


def windows_sound(sentence: str, language: str) -> tuple[object, int]:
    """The Windows voice as data instead of via the loudspeakers: (int16, rate)."""
    import comtypes
    import comtypes.client
    import numpy as np

    from ..audio.voice import Voice

    comtypes.CoInitialize()
    # one of its own: that of the mouth belongs to its thread
    only_language: Any = types.SimpleNamespace(_language=lambda: language)
    voice = Voice._load_sapi(only_language)
    stream = comtypes.client.CreateObject("SAPI.SpMemoryStream")
    stream.Format.Type = 18  # SAFT16kHz16BitMono
    voice.AudioOutputStream = stream
    voice.Speak(sentence, 0)
    return np.frombuffer(bytes(stream.GetData()), dtype="<i2"), 16000


def graphics_cards() -> str:
    """The names of the graphics cards as Windows calls them."""
    import ctypes as C

    class DISPLAY_DEVICEW(C.Structure):
        _fields_ = [
            ("cb", C.c_uint32),
            ("DeviceName", C.c_wchar * 32),
            ("DeviceString", C.c_wchar * 128),
            ("StateFlags", C.c_uint32),
            ("DeviceID", C.c_wchar * 128),
            ("DeviceKey", C.c_wchar * 128),
        ]

    ask = C.WinDLL("user32").EnumDisplayDevicesW
    ask.restype, ask.argtypes = (
        C.c_int,
        [C.c_wchar_p, C.c_uint32, C.POINTER(DISPLAY_DEVICEW), C.c_uint32],
    )
    names: list[str] = []
    for i in range(16):
        device = DISPLAY_DEVICEW(cb=C.sizeof(DISPLAY_DEVICEW))
        if not ask(None, i, C.byref(device), 0):
            break
        if device.DeviceString and device.DeviceString not in names:
            names.append(device.DeviceString)
    return ", ".join(names) or "?"


def scaling(left: int, top: int) -> str:
    """In per cent, for the screen with this corner."""
    import ctypes as C

    from ..desktop.windows import POINT

    monitor_from_point = C.WinDLL("user32").MonitorFromPoint
    monitor_from_point.restype, monitor_from_point.argtypes = C.c_void_p, [POINT, C.c_uint32]
    dpi = C.WinDLL("shcore").GetDpiForMonitor
    dpi.restype, dpi.argtypes = (
        C.c_long,
        [C.c_void_p, C.c_int, C.POINTER(C.c_uint), C.POINTER(C.c_uint)],
    )
    x, y = C.c_uint(0), C.c_uint(0)
    if dpi(monitor_from_point(POINT(left, top), 2), 0, C.byref(x), C.byref(y)):
        return "?"
    return str(round(x.value * 100 / 96))


def _screens(windows: Any) -> str:
    return "; ".join(
        T(
            "kon.s.schirm",
            nr=i,
            b=right - left,
            h=bottom - top,
            l=left,
            o=top,
            prozent=scaling(left, top),
        )
        for i, (left, top, right, bottom) in enumerate(
            (monitor["bereich"] for monitor in windows.monitors()), 1
        )
    )


def _windows_version() -> str:
    import platform

    if sys.platform != "win32":
        return platform.system()
    return f"Windows {platform.release()} (Build {sys.getwindowsversion().build})"


_DEVICES = r"(?:AirPods|EarPods|iPhone|iPad|MacBook|Galaxy|Pixel|Buds|Beats)"
_OWNERS = (
    (re.compile(r"\b(?:von|of|de)\s+[^()\[\],;]+", re.I), "von [Name]"),
    (re.compile(r"(?<!\w)[^\W\d_][\w-]*(?:['\u2019]s|s['\u2019])\s+(?=\S)"), "[Name] "),
    (re.compile(rf"(?<!\w)(?!Wireless|Cordless)[A-ZÄÖÜ][a-zäöü-]+s\s+(?={_DEVICES}\b)"), "[Name] "),
)


def device(name: str) -> str:
    """What a microphone is called, without whose it is: headphones are often called "AirPods von
    Lea", and the name on the PC (Cleaner) is sometimes a different one.
    """
    for pattern, instead in _OWNERS:
        name = pattern.sub(instead, str(name))
    return name


def facts(config: Any, morph: Any = None, facts: dict | None = None) -> list[tuple[str, str]]:
    """What the report ran on: (heading, value).

    Each fact by itself: if Windows does not know one, the error is there.
    """
    from ..audio.audio_inputs import connected_inputs
    from ..desktop.windows import monitors
    from .memory_watch import measure

    known, brain, ear = facts or {}, config["gehirn"], config["ohr"]
    windows = types.SimpleNamespace(monitors=monitors) if morph is None else morph.windows

    def memory() -> str:
        measured = measure()
        return T(
            "kon.s.ram",
            ram="?" if measured.ram_total is None else f"{measured.ram_total:.0f}",
            vram="?" if measured.vram_total is None else f"{measured.vram_total:.0f}",
        )

    def microphone() -> str:
        name = known.get("mikrofon") or (
            morph.ear.device_name()
            if morph is not None and morph.ear is not None
            else ear.get("mikrofon") or "-"
        )
        return T(
            "kon.s.mikrofon",
            name=device(name),
            standard=device(
                known.get("mikrofon_standard") or (connected_inputs() or ((), "?"))[1] or "?"
            ),
            fest=device(ear.get("mikrofon") or "-"),
        )

    def voice() -> str:
        return T(
            "kon.s.stimme",
            name="?" if morph is None else morph.voice.shown_name(),
            an=T(
                "kon.s.ja"
                if config["mund"]["an"]
                and not getattr(getattr(morph, "voice", None), "muted", False)
                else "kon.s.nein"
            ),
        )

    questions = [
        ("fassung", lambda: f"{__version__}, Code {code_id()}"),
        ("windows", lambda: f"{_windows_version()}, Python {sys.version.split()[0]}"),
        (
            "grafik",
            lambda: (
                graphics_cards()
                + (f" ({T('kon.s.zeichnet')} {known['zeichnet']})" if known.get("zeichnet") else "")
            ),
        ),
        ("ram", memory),
        ("schirme", lambda: _screens(windows)),
        ("mikrofon", microphone),
        ("stimme", voice),
        (
            "erkennung",
            lambda: (
                f"{ear['modell']} / {ear.get('modell_cpu', 'small')}"
                + (f" ({known['erkennung']})" if known.get("erkennung") else "")
            ),
        ),
        (
            "denkt",
            lambda: (
                f"{brain.get('weg', 'api') if morph is None else morph.way}, "
                f"{brain.get('lokal_modell') if brain.get('weg') == 'lokal' else brain['modell']}, "
                f"{brain['gruendlichkeit']}"
                + (f", Claude Code {known['claude']}" if known.get("claude") else "")
            ),
        ),
        (
            "einstellungen",
            lambda: T(
                "kon.s.einstellungen",
                sprache=configuration.language(config),
                modus=T(
                    {"immer": "kon.s.immer", "frei": "kon.s.frei"}.get(
                        ear.get("modus", "morph"), "kon.s.weckwort"
                    )
                ),
                video=T(
                    "kon.s.ja"
                    if (config.values.get("buehne") or {}).get("videomodus") is True
                    else "kon.s.nein"
                ),
                persistent=T("kon.s.ja" if configuration.is_persistent(config) else "kon.s.nein"),
                schirm=configuration.work_screen(config),
                taste=config["tasten"]["sprechen"],
                stopp=config["tasten"]["stopp"],
            ),
        ),
    ]
    answers = []
    for name, question in questions:
        try:
            value = question()
        except Exception as error:  # noqa: BLE001  a missing fact does not hold up the report
            value = f"? ({type(error).__name__}: {str(error)[:80]})"
        answers.append((T(f"kon.s.w.{name}"), value))
    return answers


# -- the report: nothing private ------------------------------------------------------------------
class Cleaner:
    """Takes out of a text what is nobody's business: the name of the user and of the PC, paths
    below their folder, addresses, keys, the titles of open windows and their last sentences.
    Error messages of Windows and other programs sometimes carry such things.
    """

    # folders are often called "Vorname Nachname": everything up to the next slash, not only the
    # first word
    PATTERNS = (
        (
            re.compile(
                r"(?i)\b[a-z]:(?:\\+|/)users(?:\\+|/)(?:[^\\/\"'\n]{1,40}(?=[\\/])|[^\\/\s\"']+)"
            ),
            "~",
        ),
        (re.compile(r"/(?:home|Users)/(?:[^/\"'\n]{1,40}(?=/)|[^/\s\"']+)"), "~"),
        (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "[Adresse]"),
        (
            re.compile(r"(?i)\b(?:sk|pk|rk)-[\w-]{6,}|\bAIza[\w-]{10,}|\bBearer\s+\S+"),
            "[Schlüssel]",
        ),
        (re.compile(r"(?i)\bhttps?://\S+"), "[Link]"),
        (re.compile(r"\b(?=[\w-]*\d)(?=[\w-]*[A-Za-z])[A-Za-z0-9_-]{28,}\b"), "[...]"),
    )

    def __init__(self, secret: Iterable[object] = (), environment: dict | None = None) -> None:
        env = os.environ if environment is None else environment
        names = {
            env.get(name, "")
            for name in ("USERNAME", "USER", "COMPUTERNAME", "USERDOMAIN", "HOSTNAME")
        } | ({Path.home().name} if environment is None else set())
        self.names = [
            re.compile(rf"(?i)(?<!\w){re.escape(name)}(?:['’]?s)?(?!\w)")
            for name in sorted(names, key=len, reverse=True)
            if len(name) >= 3
            and name.lower() not in ("dirigent", "morph", "root", "user", "windows")
        ]
        # whole titles and sentences; short ones ("Word", "Rechner") would give nothing away and
        # would hit ordinary words of the report
        self.secret = sorted(
            {
                text.strip()
                for text in secret
                if isinstance(text, str)
                and len(text.strip()) >= 8
                and not text.startswith((TITLE, "Dirigent"))
            },
            key=len,
            reverse=True,
        )

    def __call__(self, text: str) -> str:
        text = str(text)
        for secret in self.secret:
            text = re.sub(re.escape(secret), "[...]", text, flags=re.I)
        for pattern, instead in self.PATTERNS:
            text = pattern.sub(instead, text)
        for name in self.names:
            text = name.sub("[Name]", text)
        return " ".join(text.split())[:600]


def report(
    results: list[Result],
    values: list[tuple[str, str]],
    clean: Callable[[str], str],
    when: dt.datetime,
    seconds: float,
    was_stopped: bool = False,
) -> str:
    """One page of text: first what does not work."""
    counts = {
        state: sum(result.state == state for result in results) for state in (WORKS, FAILS, SKIPPED)
    }
    lines = [
        T("kon.s.titel"),
        f"{when:%d.%m.%Y %H:%M}, {seconds:.0f} s"
        + (f", {T('kon.s.abgebrochen')}" if was_stopped else ""),
        T("kon.s.zahl", geht=counts[WORKS], nicht=counts[FAILS], aus=counts[SKIPPED]),
    ]
    for state in (FAILS, WORKS, SKIPPED):
        if not counts[state]:
            continue
        lines += ["", T(f"kon.s.kopf.{state}")]
        for result in (result for result in results if result.state == state):
            lines.append(
                f"- {T(f'kon.s.n.{result.name}')} [{result.name}], {result.seconds:.1f} s: "
                f"{clean(result.text) or '-'}"
            )
            if result.place:
                lines.append(f"    {T('kon.s.stelle')}: {clean(result.place)}")
    lines += [
        "",
        T("kon.s.kopf.angaben"),
        *(f"- {name}: {clean(value)}" for name, value in values),
        "",
        T("kon.s.privat"),
    ]
    return "\n".join(lines) + "\n"


def write(text: str, folder: Path) -> Path:
    """The new report; the last one stays beside it so that one can compare.

    If the data folder cannot be written to, it goes into the folder for temporary files: exactly
    then it is needed.
    """
    import tempfile

    for place in (folder, Path(tempfile.gettempdir())):
        target = place / REPORT
        try:
            if target.exists():
                target.replace(place / PREVIOUS)
            target.write_text(text, encoding="utf-8")
            return target
        except OSError:
            continue
    raise OSError(T("kon.s.f.bericht"))


def closing_sentence(results: list[Result], target: Path) -> str:
    failed = [T(f"kon.s.n.{result.name}") for result in results if result.state == FAILS]
    skipped = sum(result.state == SKIPPED for result in results)
    if not failed:
        sentence = (
            T("kon.s.alles_gut")
            if not skipped
            else T("kon.s.alles_gut_bis", n=skipped)
            if skipped > 1
            else T("kon.s.alles_gut_bis_einer")
        )
    elif len(failed) == 1:
        sentence = T("kon.s.eines", was=failed[0])
    else:
        sentence = T(
            "kon.s.einige",
            n=len(failed),
            was=", ".join(failed[:4]) + (f" {T('kon.s.und_mehr')}" if len(failed) > 4 else ""),
        )
    is_usual = target.parent.name == "Dirigent"
    where = T("kon.s.liegt", datei=target.name) if is_usual else T("kon.s.liegt_in", pfad=target)
    return f"{sentence} {where}"


# -- from the main program ------------------------------------------------------------------------
def check_yourself(morph: Any, what: str = "los", say: Callable[[str], object] = print) -> bool:
    """The fixed command "Prüf dich" (in the thread of the task; "konsole": without asking back at
    the end) and "Zeig den Prüfbericht". Never raises and always returns True: Claude has nothing
    to do with it.
    """
    try:
        if what == "zeigen":
            _show_file(morph)
        else:
            _check(morph, say, what != "konsole")
    except Exception as error:  # noqa: BLE001
        morph.log.write(
            "fehler", name="selbsttest", grund=repr(error)[:200], stelle=place_of(error)
        )
        morph.reply(T("kon.s.kaputt", name=type(error).__name__))
    return True


def _check(morph: Any, say: Callable[[str], object], asks: bool) -> None:
    if morph.windows.full_screen_game():
        morph.reply(T("kon.s.spiel"))
        return
    bench, started = Bench(morph), time.monotonic()
    secret = _titles(morph)
    morph.log.write("selbsttest", art="anfang")
    bench.announced_at = time.monotonic()
    morph.reply(T("kon.s.anfang"))

    def show(i: int, n: int, name: str) -> None:
        sentence = T("kon.s.schritt", i=i, n=n, name=T(f"kon.s.n.{name}"))
        if "fenster" in bench._parts:
            bench.window.hint(bench._hint(sentence))
        # the first sentence is to stay readable
        if time.monotonic() - bench.announced_at > ANNOUNCEMENT_S:
            morph.bubble(sentence)

    results: list[Result] = []
    try:
        results = Run(bench, show=show).start()
    finally:
        results.append(bench.tear_down())
    was_stopped = morph.stop.is_set()
    secret |= _titles(morph) | {str(sentence) for sentence in getattr(morph.tools, "said", ())}
    text = report(
        results,
        facts(morph.config, morph, bench.facts),
        Cleaner(secret),
        dt.datetime.now(),
        time.monotonic() - started,
        was_stopped,
    )
    morph.self_test_results, target = results, write(text, bench.data)
    failed = [result for result in results if result.state == FAILS]
    morph.log.write(
        "selbsttest",
        art="ende",
        schlecht=[result.name for result in failed],
        **(
            {
                "warum": {
                    result.name: result.word or keyword_for(result.text) for result in failed
                },
                "wo": {result.name: result.place for result in failed if result.place},
            }
            if failed
            else {}
        ),
        gestoppt=was_stopped,
        sekunden=round(time.monotonic() - started, 1),
    )
    # also to be read in the app under the log; what does not work is red there
    for line in text.splitlines():
        say(
            (
                "  ! "
                if any(
                    line.startswith(f"- {T(f'kon.s.n.{result.name}')} [{result.name}]")
                    for result in failed
                )
                else "  "
            )
            + line
        )
    say(f"  {target}")
    if was_stopped:  # they wanted peace: only show it
        morph.bubble(T("kon.s.gestoppt", datei=target.name))
        return
    sentence = closing_sentence(results, target)
    if asks:  # a "ja" is enough, then the folder opens
        morph.everyday._offer(T("kon.s.befehl_zeigen"), f"{sentence} {T('kon.s.oeffnen')}")
    else:
        morph.reply(sentence)


def _titles(morph: Any) -> set[str]:
    try:
        return {window.title for window in morph.hands.all_windows() if window.title}
    except Exception:  # noqa: BLE001
        return set()


def _show_file(morph: Any) -> None:
    """Open the folder with the report, the file in it is selected."""
    target = configuration.data_folder() / REPORT
    if not target.is_file():
        morph.everyday._offer("Prüf dich", T("kon.s.keiner"))
        return
    if sys.platform == "win32":
        # explorer takes its line apart itself, it does not understand a list with quotation marks
        subprocess.Popen(f'explorer /select,"{target}"')
    morph._only_show(T("kon.s.offen", datei=target.name))


def at_the_console(morph: Any, say: Callable[[str], object] = print) -> int:
    """`morph pruefen selbst` (in English `check self`): the same without Morph already
    running.
    """
    morph.report_screen()
    threading.Thread(target=morph.watch_keys, daemon=True).start()
    morph.run_task("", types.SimpleNamespace(kind="pruefdich", parts=("konsole",)))
    while morph.is_busy() or morph.voice.speaking.is_set():
        time.sleep(0.1)
    for way in morph.ways.values():  # the warmed-up Claude Code as well
        with contextlib.suppress(Exception):
            getattr(way, "close", lambda: None)()
    morph.stage.end()
    return (
        1 if any(result.state == FAILS for result in getattr(morph, "self_test_results", ())) else 0
    )
