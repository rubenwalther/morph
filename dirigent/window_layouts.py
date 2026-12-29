"""Arrange windows: places for several windows on one screen, in real pixels of the work area
(without the taskbar).

Pure logic without Windows. Carrying it out (SetWindowPos per window) is in windows.set_rect.
Monitors come as dict {"bereich": (left, top, right, bottom), "arbeit": (left, top, right, bottom)}
in the order of Windows (EnumDisplayMonitors, the same as for the screenshots). What a screen is
called (links, rechts, oben, unten) follows only from how they really stand (screen_names).
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from typing import Any

LAYOUTS = ("nebeneinander", "untereinander", "raster", "drittel")
MAX_WINDOWS = 12
# parts of Windows, not work windows
NEVER_ARRANGE = {
    "textinputhost.exe",
    "shellexperiencehost.exe",
    "startmenuexperiencehost.exe",
    "searchhost.exe",
    "searchapp.exe",
    "lockapp.exe",
    "nvidia overlay.exe",
    "gamebar.exe",
    "widgets.exe",
}
MIN_WIDTH, MIN_HEIGHT = 200, 150


def _sections(start: int, length: int, count: int) -> list[tuple[int, int]]:
    """count sections without gaps (start, length); remainders of rounding are spread, no gap, no
    overlap.
    """
    borders = [start + length * i // count for i in range(count + 1)]
    return [(borders[i], borders[i + 1] - borders[i]) for i in range(count)]


def places(
    count: int, area: tuple[int, int, int, int], layout: str = "raster"
) -> list[tuple[int, int, int, int]]:
    """Places (left, top, width, height) for count windows on the work area (left, top, right,
    bottom).

    nebeneinander: columns; untereinander: rows; drittel: three columns per row; raster: cells as
    square as possible, on very wide screens (3440x1440) up to three side by side. In the last row
    the remaining windows share the whole width.
    """
    if count <= 0:
        return []
    left, top, right, bottom = area
    width, height = max(right - left, 1), max(bottom - top, 1)
    if layout == "nebeneinander":
        columns = count
    elif layout == "untereinander":
        columns = 1
    elif layout == "drittel":
        columns = 3
    else:
        is_wide = width / height >= 2.0
        columns = (
            count
            if count <= (3 if is_wide else 2)
            else math.ceil(math.sqrt(count * (width / height) / 1.6))
        )
        columns = max(1, min(columns, count))
    rows = math.ceil(count / columns)
    out = []
    for row, (y, row_height) in enumerate(_sections(top, height, rows)):
        in_row = min(columns, count - row * columns)
        if layout == "drittel" and in_row < columns:
            pieces = _sections(left, width, columns)[:in_row]  # thirds stay thirds
        else:
            pieces = _sections(left, width, in_row)
        out += [(x, y, cell_width, row_height) for x, cell_width in pieces]
    return out


def by_position(monitors: list[dict]) -> list[int]:
    """Indexes of the monitors from left to right (at the same place the upper one first)."""
    return sorted(
        range(len(monitors)), key=lambda i: (monitors[i]["bereich"][0], monitors[i]["bereich"][1])
    )


# -- what the screens are called ------------------------------------------------------------------
# A monitor above the other, shifted a little to the right, used to be called "der rechte": they
# were sorted only by the left edge
POSITION_WORDS = (
    ("links", r"links|linke\w*|left"),
    ("rechts", r"rechts|rechte\w*|right"),
    ("oben", r"oben|obere\w*|oberste\w*|top|upper|above"),
    ("unten", r"unten|untere\w*|unterste\w*|bottom|lower|below"),
    ("mitte", r"mitte|mittlere\w*|mittig|middle|center|centre"),
)
# this far (share of width or height) one must be shifted for "der rechte" to still mean one when
# two stand on top of each other
_SHIFT = 0.15


def _distance(first: dict, second: dict) -> tuple[float, float]:
    """How far second is away from first, from middle to middle, in half widths and heights of both:
    1 means they touch there.
    """
    (left, top, right, bottom), (left2, top2, right2, bottom2) = first["bereich"], second["bereich"]
    return (left2 + right2 - left - right) / max(right - left + right2 - left2, 1), (
        top2 + bottom2 - top - bottom
    ) / max(bottom - top + bottom2 - top2, 1)


def _side_by_side(first: dict, second: dict) -> bool:
    x, y = map(abs, _distance(first, second))
    return y < min(x, 0.9)


def _rows(monitors: list[dict]) -> list[list[int]]:
    """The screens row by row, from top to bottom and within a row from left to right."""
    rows: list[list[int]] = []
    for i in range(len(monitors)):
        touching = [
            row for row in rows if any(_side_by_side(monitors[i], monitors[j]) for j in row)
        ]
        rows = [row for row in rows if row not in touching] + [
            [i, *(j for row in touching for j in row)]
        ]
    middle_y = lambda i: monitors[i]["bereich"][1] + monitors[i]["bereich"][3]  # noqa: E731
    return sorted(
        ([*sorted(row, key=lambda i: monitors[i]["bereich"][0])] for row in rows),
        key=lambda row: sum(map(middle_y, row)) / len(row),
    )


def _position_in(count: int, i: int, first: str, last: str) -> str:
    return (
        ""
        if count == 1
        else first
        if i == 0
        else last
        if i == count - 1
        else "mitte"
        if count == 3
        else f"{i + 1}. von {first}"
    )


def screen_names(monitors: list[dict]) -> list[str]:
    """What each screen is called, every one differently: "links", "rechts", "oben", "unten",
    "mitte", with four in a square "links oben" and so on. With only one: "".

    Two on top of each other are called oben and unten, even if one stands a little to the right; if
    a third stands above two, they are called links, rechts and oben.
    """
    rows, out = _rows(monitors), [""] * len(monitors)
    horizontal = {
        i: _position_in(len(row), number, "links", "rechts")
        for row in rows
        for number, i in enumerate(row)
    }
    vertical = {
        i: _position_in(len(rows), number, "oben", "unten")
        for number, row in enumerate(rows)
        for i in row
    }
    for row in rows:
        for i in row:
            alone = (
                len(rows) == 1
                or horizontal[i]
                and sum(horizontal[j] == horizontal[i] for j in horizontal) == 1
                and horizontal[i] not in vertical.values()
            )
            out[i] = (
                horizontal[i]
                if alone
                else vertical[i]
                if not horizontal[i]
                else f"{horizontal[i]} {vertical[i]}"
            )
    return out


def position_words(word: str) -> frozenset[str]:
    """ "linken oberen", "top left" and "links oben" are the same: {"links", "oben"}."""
    return frozenset(
        name
        for name, pattern in POSITION_WORDS
        if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", (word or "").lower())
    )


def position_name(words: Iterable[str]) -> str:
    """{"oben", "links"} is "links oben", always in this order."""
    return " ".join(name for name in ("links", "rechts", "mitte", "oben", "unten") if name in words)


def by_name(monitors: list[dict], word: str, near: tuple[float, float] | None = None) -> int | None:
    """The screen the user means by "links", "oben" or "rechts unten".

    None: none stands like that here. If two have similar names ("links" with four), the one in the
    row of `near` counts.
    """
    if not (wanted := position_words(word)) or not monitors:
        return None
    if len(monitors) == 1:
        return 0
    # "2. von links" does not stand on the left: the user never means it by "links"
    names = [
        frozenset(() if " von " in name else re.findall(r"links|rechts|oben|unten|mitte", name))
        for name in screen_names(monitors)
    ]
    if fitting := [i for i, name in enumerate(names) if name == wanted] or [
        i for i, name in enumerate(names) if wanted <= name
    ]:
        here = screen_of(monitors, *near) if near is not None else main_screen(monitors)
        return min(
            fitting,
            key=lambda i: (
                i != here,
                not _side_by_side(monitors[i], monitors[here]) and i != here,
                i,
            ),
        )
    if len(wanted) > 1 or "mitte" in wanted:
        return None
    # they stand differently, but one clearly sticks out there with both edges: then it is clear
    # which one the user means
    side = next(iter(wanted))
    axis, direction = (
        (0 if wanted & {"links", "rechts"} else 1),
        -1 if side in ("links", "oben") else 1,
    )

    def sticks_out(i: int, j: int) -> bool:
        mine, theirs = monitors[i]["bereich"], monitors[j]["bereich"]
        at_edge, opposite = (
            direction * (mine[axis] - theirs[axis]),
            direction * (mine[axis + 2] - theirs[axis + 2]),
        )
        return (
            min(at_edge, opposite) >= 0
            and max(at_edge, opposite) >= _SHIFT * (mine[axis + 2] - mine[axis])
            and at_edge > 0
        )

    return next(
        (
            i
            for i in range(len(monitors))
            if all(sticks_out(i, j) for j in range(len(monitors)) if j != i)
        ),
        None,
    )


def neighbour(monitors: list[dict], here: int, side: str) -> int | None:
    """The next screen on this side ("links", "rechts", "oben", "unten"); None: there is none."""
    across, direction = side in ("links", "rechts"), 1 if side in ("rechts", "unten") else -1
    near = []
    for i, monitor in enumerate(monitors):
        if (
            i != here
            and _side_by_side(monitors[here], monitor) == across
            and (distance := _distance(monitors[here], monitor)[not across] * direction) > 0
        ):
            near.append((distance, i))
    return min(near)[1] if near else None


def screen_of(monitors: list[dict], x: float, y: float) -> int:
    """Index of the monitor the point is on; otherwise the nearest."""

    def distance_to(i: int) -> float:
        left, top, right, bottom = monitors[i]["bereich"]
        dx = 0 if left <= x < right else min(abs(x - left), abs(x - right))
        dy = 0 if top <= y < bottom else min(abs(y - top), abs(y - bottom))
        return dx + dy

    return min(range(len(monitors)), key=distance_to) if monitors else 0


def other_screen(monitors: list[dict], x: float, y: float) -> int:
    """The screen the mouse is NOT on (with several, the leftmost of them), else the only one."""
    if len(monitors) <= 1:
        return 0
    here = screen_of(monitors, x, y)
    others = [i for i in by_position(monitors) if i != here]
    return others[0]


def main_screen(monitors: list[dict]) -> int:
    """The main screen of Windows: the one with the corner (0, 0); otherwise the first."""
    return next(
        (i for i, monitor in enumerate(monitors) if tuple(monitor["bereich"][:2]) == (0, 0)), 0
    )


def work_screen(monitors: list[dict], choice: str) -> int | None:
    """[augen] bildschirm as an index into `monitors`: "haupt", "links", "rechts", "oben", "unten"
    (as they really stand) or a number. None for "maus" (the screen under the mouse), without
    monitors or if it does not exist (any more): then the screen under the mouse counts.
    """
    wanted = str(choice or "").strip().lower()
    if not monitors or wanted in ("", "maus"):
        return None
    if wanted.isdigit():
        return int(wanted) if int(wanted) < len(monitors) else None
    if wanted == "haupt":
        return main_screen(monitors)
    return by_name(monitors, wanted)


def target_on_screen(
    frame: tuple[int, int, int, int], area: tuple[int, int, int, int]
) -> tuple[int, int, int, int]:
    """Where a window (left, top, right, bottom) goes on another work area: same size (at most the
    area), centred. Returns (left, top, width, height).
    """
    left, top, right, bottom = area
    width, height = (
        min(max(frame[2] - frame[0], MIN_WIDTH), right - left),
        min(max(frame[3] - frame[1], MIN_HEIGHT), bottom - top),
    )
    return left + (right - left - width) // 2, top + (bottom - top - height) // 2, width, height


def screen_by_word(monitors: list[dict], word: str, mouse: tuple[float, float]) -> int | None:
    """'links', 'oben', 'rechts unten', 'erster', 'zweiter', 'dieser', 'anderer' or a number into an
    index; None if unknown.
    """
    if not monitors:
        return None
    wanted = (word or "").strip().lower()
    if wanted.isdigit():
        return int(wanted) if int(wanted) < len(monitors) else None
    if position_words(wanted):
        return by_name(monitors, wanted, mouse)
    if wanted.startswith("erst"):
        return 0
    if wanted.startswith("zweit"):
        return 1 if len(monitors) > 1 else None
    if wanted.startswith("haupt"):
        return main_screen(monitors)
    if wanted.startswith(("dies", "hier")):
        return screen_of(monitors, *mouse)
    if wanted.startswith("ander"):
        return other_screen(monitors, *mouse)
    return None


def middle_of(window: Any) -> tuple[float, float]:
    return (window.left + window.right) / 2, (window.top + window.bottom) / 2


def can_be_arranged(window: Any) -> bool:
    return (
        not window.minimized
        and (window.right - window.left) >= MIN_WIDTH
        and (window.bottom - window.top) >= MIN_HEIGHT
        and window.process.lower() not in NEVER_ARRANGE
    )


def choose(
    windows: list, titles: list[str], monitors: list[dict] | None = None, screen: int | None = None
) -> list:
    """Which windows are arranged.

    titles empty or 'alle': all normal windows on `screen`. Otherwise for each title all matching
    windows (part of title or program name), in the order of the titles, without duplicates. At most
    12.
    """
    names = [title.strip().lower() for title in titles if title and title.strip()]
    out, seen = [], set()
    if not names or names in (["alle"], ["*"], ["alle fenster"]):
        for window in windows:
            if can_be_arranged(window) and (
                screen is None or not monitors or screen_of(monitors, *middle_of(window)) == screen
            ):
                out.append(window)
        return out[:MAX_WINDOWS]
    for name in names:
        for window in windows:
            if window.hwnd in seen or window.process.lower() in NEVER_ARRANGE:
                continue
            if (
                name in window.title.lower()
                or name in window.process.lower()
                or name.replace(" ", "") in window.process.lower()
            ):
                out.append(window)
                seen.add(window.hwnd)
    return out[:MAX_WINDOWS]
