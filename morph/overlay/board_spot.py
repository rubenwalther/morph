"""Where does the board disturb least? Morph looks at what counts on the screen right now and picks
the board's place by that.

What counts (ScreenWeight), from the image and the windows it has anyway:
- never on top of      where the user is writing, a running video, the place the board belongs to,
  an open card
- if possible not on   the filled parts of the front window, less so those of other windows, and
  least of all empty areas; around the mouse it counts more Of an image only this is kept: which
  cells have something in them (fill_of), never the image itself.

Claude says what the board is for (sinn), the program works out the place:
- daneben    belongs to something on the screen: beside that place, never on the other screen
- haupt      is the thing itself: large in the middle, even on top of a page, but not on top of a
  video or where the user is writing
- nebenbei   or nothing said: free space here, otherwise the other screen if there is nothing
  important on it, otherwise smaller at the edge What the user says ("Tafel unten rechts") goes
  before everything and also counts for the next one. If they drag one away with the mouse, that
  counts for this one and everything still to come on it; the next one picks its own place again,
  unless the user wants it to stay that way ("bleib da"): Claude understands that and says so with
  `tafel` (immer).

Once it is up, it stays, even if something changes below it. Only if the user begins to write below
it does it glide aside, once (board_in_the_way). The figure does not sit down on text either. The
stage learns what is below it (tell_content) with every drawing and at the end of every task, and
while it rests Morph looks for itself as soon as another window lies below it or something appears
there (free_figure).

If Morph knows nothing (no window, no image), in video mode and during a presentation, the fixed
place of each size counts (board_placement.py).
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from ..desktop.screens import on_the_board
from .board import BOARD_FORMS
from .board_placement import (
    AT_THE_EDGE,
    BETWEEN_BOARDS,
    GRID,
    MARGIN,
    SHORT_FORMS,
    SIZES,
    TASKBAR,
    board_size,
    limits_for,
    usual_place,
)
from .going_away import is_free

PURPOSES = ("daneben", "haupt", "nebenbei")
# this is what the site is called in the title of the window
VIDEO_SITE = re.compile(
    r"\b(?:youtube|netflix|twitch|disney\+?|prime video|vimeo|play suisse|play srf|zattoo|"
    r"crunchyroll|plex)\b",
    re.I,
)
PLAYERS = frozenset(
    {
        "vlc.exe",
        "mpc-hc64.exe",
        "mpc-be64.exe",
        "mpv.exe",
        "potplayermini64.exe",
        "microsoft.media.player.exe",
        "video.ui.exe",
        "wmplayer.exe",
        "netflix.exe",
    }
)

CELL = 16  # a cell is this many image pixels wide and high
# what counts there, empty and filled: in the front window, in the others; and icons on the desktop
FRONT, BEHIND, DESKTOP = (0.06, 0.94), (0.02, 0.4), 0.12
MOUSE_PX, MOUSE_EXTRA = 130, 0.8  # around the mouse, what is there counts this much more
# this much of the board may lie on something in the front window: first not a word, then a corner
# at most
NOTHING, HARDLY = 0.002, 0.03
# this much of it may lie below the board on average: it does not disturb; it only covers what the
# user is not working on right now
FREE, LIGHT = 0.07, 0.45
SMALLER = (0.92, 0.84, 0.76)  # before it goes somewhere else, it may get this much smaller
# how often Morph asks which window is below the resting figure; how often it looks at the piece
# below it; and how often, at most, at the whole screen
FIGURE_S, FIGURE_PIECE_S, FIGURE_PHOTO_S = 1.0, 3.0, 5.0
IS_FILLED = 0.15  # this much of the piece has to be filled for something to be there
# how long the place counts where the user last wrote; how often Morph checks whether the board is
# in the way; how long the next one comes to the same place
WRITES_S, LOOKS_S, STOOD_S = 90.0, 0.4, 180.0


def fill_of(image: Any) -> np.ndarray:
    """Which cells have something in them? 0 to 1 for each cell, from a photo (PIL)."""
    return filled_cells(np.asarray(image.convert("L").reduce(2), np.int16))


def filled_cells(brightness: np.ndarray) -> np.ndarray:
    """brightness: half the size of the image.

    Text counts as an area: gaps between lines and words are not free.
    """
    cell = CELL // 2
    margin = np.zeros(brightness.shape, bool)
    margin[:, 1:] = np.abs(brightness[:, 1:] - brightness[:, :-1]) > 12
    margin[1:] |= np.abs(brightness[1:] - brightness[:-1]) > 12
    rows, columns = -(-brightness.shape[0] // cell), -(-brightness.shape[1] // cell)
    padded = np.zeros((rows * cell, columns * cell), np.float32)
    padded[: brightness.shape[0], : brightness.shape[1]] = margin
    density = np.clip(padded.reshape(rows, cell, columns, cell).mean((1, 3)) / 0.06, 0, 1)
    return -_spread(-_spread(density, 2), 2)


def _spread(density: np.ndarray, reach: int) -> np.ndarray:
    """The largest value within reach of n cells; outside, the edge goes on counting."""
    for axis in (0, 1):
        padded = np.pad(
            density, [(reach, reach) if i == axis else (0, 0) for i in (0, 1)], mode="edge"
        )
        density = np.max(
            [
                np.take(padded, range(k, k + density.shape[axis]), axis)
                for k in range(2 * reach + 1)
            ],
            axis=0,
        )
    return density


@dataclass
class LastLook:
    """What is kept of the last photo (eyes.py): which screen, which windows, front one first, and
    where there is something.
    """

    view: Any  # ScreenView
    windows: list
    density: np.ndarray | None = None
    # blocked windows, in image pixels: Morph does not know what is in them, so they count in full
    blocked: list = field(default_factory=list)


def _in_image(view: Any, box: Sequence[float]) -> list[float]:
    return [
        (box[0] - view.left) * view.image_width / view.width,
        (box[1] - view.top) * view.image_height / view.height,
        (box[2] - view.left) * view.image_width / view.width,
        (box[3] - view.top) * view.image_height / view.height,
    ]


def _cells_of(box: Sequence[float], shape: tuple[int, ...]) -> tuple[slice, slice]:
    return slice(
        max(int(box[1] // CELL), 0), min(max(int(-(-box[3] // CELL)), 0), shape[0])
    ), slice(max(int(box[0] // CELL), 0), min(max(int(-(-box[2] // CELL)), 0), shape[1]))


def _real_windows(windows: Any) -> list:
    return [
        window
        for window in windows or ()
        if not getattr(window, "minimized", False)
        and bool(getattr(window, "title", ""))
        and all(
            isinstance(getattr(window, key, None), (int, float))
            for key in ("left", "top", "right", "bottom")
        )
    ]


def is_video(window: Any) -> bool:
    return window.process.lower() in PLAYERS or bool(VIDEO_SITE.search(window.title))


class ScreenWeight:
    """A screen and how much each part of it counts right now. Everything in image pixels."""

    def __init__(
        self,
        width: int,
        height: int,
        weight: np.ndarray,
        taboo: Iterable[Sequence[float]] = (),
        edges: Iterable[Sequence[float]] = (),
        important: np.ndarray | None = None,
    ) -> None:
        self.width, self.height, self.weight, self.taboo = (
            width,
            height,
            weight,
            [list(box) for box in taboo],
        )
        self.edges = [list(box) for box in edges]  # edges of the windows it can line up with
        # the front one, if it is on this screen; important: where there is something in it
        self.front_edges = self.edges[:1] if important is not None else []
        self._weight_sum, self._important_sum = (
            np.pad(table.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
            for table in (
                weight.astype(float),
                np.zeros(weight.shape) if important is None else important.astype(float),
            )
        )

    @classmethod
    def of(
        cls,
        view: Any,
        windows: Iterable | None,
        density: np.ndarray | None = None,
        blocked: Iterable[Sequence[float]] = (),
        mouse: tuple[float, float] | None = None,
        writes_at: Sequence[float] | None = None,
        video: bool = False,
        card: Sequence[float] | None = None,
    ) -> ScreenWeight:
        """view: the screen (ScreenView); windows in real pixels, front one first; writes_at: the
        box the user is typing in; video: can one be heard right now?
        """
        shape = -(-view.image_height // CELL), -(-view.image_width // CELL)
        if density is not None and density.shape != shape:
            density = None
        filled = density.copy() if density is not None else np.full(shape, 0.7, np.float32)
        for box in blocked:
            filled[_cells_of(box, shape)] = 1.0
        weight, is_free, taboo, edges = (
            (DESKTOP * density if density is not None else np.zeros(shape, np.float32)),
            np.ones(shape, bool),
            [],
            [],
        )
        important = None
        for i, window in enumerate(_real_windows(windows)):
            box = _in_image(view, (window.left, window.top, window.right, window.bottom))
            cells = _cells_of(box, shape)
            if not (uncovered := is_free[cells]).size or not uncovered.any():
                continue
            empty, extra = FRONT if i == 0 else BEHIND
            if i == 0:
                important = np.zeros(shape, bool)
                important[cells] = filled[cells] > 0.5
            weight[cells] = np.where(uncovered, empty + extra * filled[cells], weight[cells])
            if video and is_video(window) and uncovered.mean() > 0.5:
                taboo.append(_video_area(window, box))
            is_free[cells] = False
            edges.append(box)
        if mouse is not None and view.contains(*mouse):
            x, y = _in_image(view, (*mouse, *mouse))[:2]
            cells = _cells_of((x - MOUSE_PX, y - MOUSE_PX, x + MOUSE_PX, y + MOUSE_PX), shape)
            weight[cells] = weight[cells] * (1 + MOUSE_EXTRA)
        if writes_at is not None and view.contains(
            (writes_at[0] + writes_at[2]) / 2, (writes_at[1] + writes_at[3]) / 2
        ):
            taboo.append(writing_area(_in_image(view, writes_at)))
        if card is not None:
            taboo.append(list(card))
        return cls(view.image_width, view.image_height, weight, taboo, edges, important)

    def as_map(self) -> str:
        """For the figure on the stage: 0 to 9 for each cell, row by row."""
        weights = np.minimum(self.weight, 1.0)
        for box in self.taboo:
            weights[_cells_of(box, weights.shape)] = 1.0
        return "".join(map(str, (weights * 9 + 0.05).astype(int).ravel()))

    def disturbs(self, box: Sequence[float], important: bool = False) -> float:
        """How much counts on average below this box, 0 to about 1.

        important: how much of that is what the front window shows.
        """
        rows, columns = _cells_of(box, self.weight.shape)
        count = max((rows.stop - rows.start) * (columns.stop - columns.start), 1)
        table = self._important_sum if important else self._weight_sum
        return (
            float(
                table[rows.stop, columns.stop]
                - table[rows.start, columns.stop]
                - table[rows.stop, columns.start]
                + table[rows.start, columns.start]
            )
            / count
        )

    def _means(
        self, table: np.ndarray, grid_x: np.ndarray, grid_y: np.ndarray, width: float, height: float
    ) -> np.ndarray:
        """The average from this summed table for every position."""
        rows, columns = self.weight.shape
        left, right = (
            np.clip((grid_x // CELL).astype(int), 0, columns),
            np.clip(np.ceil((grid_x + width) / CELL).astype(int), 0, columns),
        )
        top, bottom = (
            np.clip((grid_y // CELL).astype(int), 0, rows),
            np.clip(np.ceil((grid_y + height) / CELL).astype(int), 0, rows),
        )
        return (
            table[bottom, right] - table[top, right] - table[bottom, left] + table[top, left]
        ) / np.maximum((right - left) * (bottom - top), 1)

    def find(
        self,
        width: float,
        height: float,
        limits: Sequence[float],
        blocked: Iterable[Sequence[float]],
        target: Sequence[float],
        at_most: float,
        centred: bool = False,
        spares: float = 1.0,
        price: float = 240.0,
    ) -> tuple[float, float] | None:
        """Top left corner for a box of width by height: nothing forbidden below it, at most this
        much on average, and as close to the target (middle) as possible. None: there is no such
        place. centred: if it stands between two things, then in the middle between them instead
        of close to one. spares: this much of it may lie on what the front window shows. price:
        it goes this many image pixels further to cover nothing instead of everything.
        """
        x0, y0, x1, y1 = limits
        if x1 - x0 < width - 0.5 or y1 - y0 < height - 0.5:
            return None
        blocked = [
            *blocked,
            *([box[0] - 12, box[1] - 12, box[2] + 12, box[3] + 12] for box in self.taboo),
        ]
        edges = [
            *blocked,
            *(
                [
                    box[0] - BETWEEN_BOARDS,
                    box[1] - BETWEEN_BOARDS,
                    box[2] + BETWEEN_BOARDS,
                    box[3] + BETWEEN_BOARDS,
                ]
                for box in self.edges
            ),
        ]

        def positions(
            start: float, stop: float, length: float, middle: float, side: int
        ) -> np.ndarray:
            found = [
                *np.arange(start, stop - length + 0.5, GRID),
                stop - length,
                middle - length / 2,
                *(box[side + 2] for box in edges),
                *(box[side] - length for box in edges),
            ]
            return np.unique(np.clip(found, start, max(stop - length, start)))

        grid_x, grid_y = np.meshgrid(
            positions(x0, x1, width, target[0], 0), positions(y0, y1, height, target[1], 1)
        )
        is_free, values = (
            np.ones(grid_x.shape, bool),
            self._means(self._weight_sum, grid_x, grid_y, width, height),
        )
        for box in blocked:
            is_free &= ~(
                (grid_x < box[2] - 0.5)
                & (grid_x + width > box[0] + 0.5)
                & (grid_y < box[3] - 0.5)
                & (grid_y + height > box[1] + 0.5)
            )
        is_free &= values <= at_most
        if spares < 1:
            is_free &= self._means(self._important_sum, grid_x, grid_y, width, height) <= spares
        # beside means beside: not with a strip across the edge of a window, that is where its
        # scroll bar is
        if at_most <= FREE or spares < 1:
            for box in self.edges if at_most <= FREE else self.front_edges:
                overlap = (
                    np.clip(
                        np.minimum(grid_x + width, box[2]) - np.maximum(grid_x, box[0]), 0, None
                    )
                    * np.clip(
                        np.minimum(grid_y + height, box[3]) - np.maximum(grid_y, box[1]), 0, None
                    )
                    / (width * height)
                )
                is_free &= (overlap < 0.002) | (overlap > 0.3)
        if not is_free.any():
            return None
        distance = np.hypot(grid_x + width / 2 - target[0], grid_y + height / 2 - target[1])
        best = np.unravel_index(
            np.argmin(np.where(is_free, distance + price * values, np.inf)), grid_x.shape
        )
        x, y = float(grid_x[best]), float(grid_y[best])
        # it had to make way: how far could it still go at this height?
        if centred and abs(x + width / 2 - target[0]) > 1:
            row, limit = best[0], max(values[best] + 0.01, 0.02)
            possible = is_free[row] & (values[row] <= limit)
            left = right = best[1]
            while left > 0 and possible[left - 1]:
                left -= 1
            while right < len(possible) - 1 and possible[right + 1]:
                right += 1
            x = float(grid_x[row, left] + grid_x[row, right]) / 2
        return x, y


def _video_area(window: Any, box: Sequence[float]) -> list[float]:
    """Where in the window the video is running: everywhere in a player, at the top left on a page,
    with suggestions and comments beside it.
    """
    if window.process.lower() in PLAYERS:
        return list(box)
    width, height = box[2] - box[0], box[3] - box[1]
    return [box[0], box[1], box[0] + 0.72 * width, box[1] + 0.82 * height]


def writing_area(box: Sequence[float]) -> list[float]:
    """Where the user is writing: the cursor with the sentence before it and the next two lines, or
    the whole field.
    """
    height = max(box[3] - box[1], 14)
    return (
        [box[0] - 16, box[1] - 10, box[2] + 16, box[3] + 10]
        if box[2] - box[0] > 40
        else [box[0] - 200, box[1] - 1.5 * height, box[2] + 200, box[3] + 2.5 * height]
    )


def _area_of(size: str | tuple[str, float]) -> float:
    """Of a fixed size or of (size, factor)."""
    name, factor = (size, 1.0) if isinstance(size, str) else size
    return SIZES[name][0] * SIZES[name][1] * factor * factor


class SpotChoice:
    """For board_placement.place_board: in which order sizes and places are tried."""

    SPARES = {"frei": NOTHING, "kleiner": NOTHING, "beinah": HARDLY, "leicht": HARDLY}

    def __init__(
        self,
        screen: ScreenWeight,
        purpose: str = "",
        beside: Sequence[float] | None = None,
        last_stand: tuple | None = None,
        only_own_size: bool = False,
        at_most: float | None = None,
        spares: bool = False,
    ) -> None:
        self.spares = spares
        (
            self.screen,
            self.purpose,
            self.beside,
            self.last_stand,
            self.only_own_size,
            self.at_most,
        ) = screen, purpose, beside, last_stand or (), only_own_size, at_most
        # for the log, how it came to its place; and (size, how much it was allowed to cover), so
        # that the next one stays there
        self.how, self.step = "", ("", 0.0)

    def steps(
        self, own_size: str, smaller_sizes: Callable[[], Iterable], narrow_sizes: list
    ) -> Iterator[tuple[str, list, float]]:
        """(name for the log, sizes, how much it may cover), the best first."""
        if self.at_most is not None:
            yield "waechst", [own_size], self.at_most
            return
        # the same kind of board was up just now: the next one comes to the same place if that still
        # works
        if (
            self.last_stand
            and (size := self.last_stand[0])
            and (size if isinstance(size, str) else size[0]) == own_size
        ):
            yield "stand", [size], self.last_stand[2]
        yield "frei", [own_size], FREE
        if self.only_own_size:
            yield "beinah", [own_size], FREE
            yield "leicht", [own_size], LIGHT
            yield "mitte", [own_size], 9.0
            return
        almost = [(own_size, factor) for factor in SMALLER] if own_size not in AT_THE_EDGE else []
        yield "kleiner", almost, FREE
        yield "beinah", [own_size, *almost], FREE
        if self.purpose == "haupt":
            yield "leicht", [own_size, *almost], LIGHT
            yield "mitte", [own_size, *almost], 9.0
        # only now: measuring every size takes time
        smaller = [*smaller_sizes(), *narrow_sizes]
        yield "kleiner", smaller, FREE
        yield "beinah", smaller, FREE
        yield "leicht", [own_size, *almost, *smaller], LIGHT
        yield "rand", smaller or [own_size], LIGHT
        for at_most in (0.6, 0.8, 9.0):  # there is no good place: small, and where there is least
            yield (
                "rand",
                [size for size in smaller if _area_of(size) <= 0.75 * _area_of(own_size)]
                or smaller
                or [own_size],
                at_most,
            )

    def place(
        self,
        how: str,
        name: str,
        board_width: float,
        board_height: float,
        width: int,
        height: int,
        foot: int,
        blocked: Iterable[Sequence[float]],
        at_most: float,
    ) -> tuple[float, float] | None:
        limits = limits_for(name, width, height, foot)
        if self.beside is not None:
            return self.screen.find(
                board_width,
                board_height,
                limits,
                blocked,
                ((self.beside[0] + self.beside[2]) / 2, (self.beside[1] + self.beside[3]) / 2),
                at_most,
                spares=self.SPARES.get(how, 1.0),
                price=900.0,
            )
        if how == "stand":
            x, y = self.last_stand[1]
            spot = self.screen.find(board_width, board_height, limits, blocked, (x, y), at_most)
            return (
                spot
                if spot is not None
                and max(abs(spot[0] + board_width / 2 - x), abs(spot[1] + board_height / 2 - y)) < 4
                else None
            )
        return self.screen.find(
            board_width,
            board_height,
            limits,
            blocked,
            self.last_stand[1] if how == "waechst" else usual_place(name, width, height),
            at_most,
            centred=name not in AT_THE_EDGE and how != "waechst",
            spares=self.SPARES.get(how, HARDLY if self.spares else 1.0),
            price=0.0 if how == "mitte" else 240.0,
        )


def rough_size(shapes: list[dict], kind: str) -> str:
    """Roughly which size the board will get, before it has been measured: for the question on which
    screen.
    """
    content = [shape for shape in shapes if shape.get("form") in BOARD_FORMS]
    return (
        kind
        if kind in SIZES
        else "gross"
        if any(shape["form"] == "modell" for shape in content)
        else "notiz"
        if len(content) == 1 and content[0]["form"] in SHORT_FORMS
        else "mittel"
    )


class BoardSpot:
    """For the toolbox: what it has to know for this, and what it remembers."""

    _purpose: tuple[str, list | None] = ("", None)  # what Claude said about this board
    _wants_that_place = False  # and did it name the place the user said?
    # (screen, middle as a share): the user wants all of them there, until "Tafel wo Platz ist" or
    # the restart
    _always_there: tuple[tuple, tuple[float, float]] | None = None
    # (screen, when, (size, middle, how much it was allowed to cover)): where the last one was
    _last_stand: tuple | None = None
    _writes_at: tuple | None = None  # (box in real pixels, when)
    _in_the_way: tuple | None = None  # (number of the board, keys the first time)
    _looked_at = -1e9
    _told_content: dict | None = None  # what the stage got last

    # -- what Morph knows -------------------------------------------------------------------------
    def remember_purpose(self, tool_input: Any) -> None:
        """sinn, bei and wo from a call, even one Claude is still writing."""
        given = tool_input if isinstance(tool_input, dict) else {}
        beside: Any = given.get("bei")
        self._wants_that_place = bool(given.get("wo"))
        is_valid = (
            isinstance(beside, (list, tuple))
            and len(beside) == 4
            and all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in beside
            )
        )
        self._purpose = (
            given["sinn"] if given.get("sinn") in PURPOSES else "daneben" if is_valid else "",
            [
                min(beside[0], beside[2]),
                min(beside[1], beside[3]),
                max(beside[0], beside[2]),
                max(beside[1], beside[3]),
            ]
            if is_valid
            else None,
        )

    def _purpose_of(
        self, shapes: list[dict], kind: str, pointed_at: Iterable[Sequence[float]] = ()
    ) -> str:
        """If Claude said nothing: if the board points to a place, it belongs there; an explanation
        and a model are the thing itself.
        """
        return self._purpose[0] or (
            "daneben"
            if pointed_at
            else "haupt"
            if kind == "gross" or any(shape.get("form") == "modell" for shape in shapes)
            else ""
        )

    def ask_writing_spot(self) -> None:
        """Where is the user writing?

        Some programs answer slowly: asked in a thread of its own, so the answer is ready when
        Claude draws.
        """
        if (
            (ask := getattr(self.hands, "writing_spot", None)) is None
            or (thread := self.__dict__.get("_writing_thread")) is not None
            and thread.is_alive()
        ):
            return

        def run() -> None:
            try:
                place = ask()
            except Exception:  # noqa: BLE001  then it is not known
                place = None
            self._writes_at = (tuple(place), time.monotonic()) if place else None

        self._writing_thread = threading.Thread(target=run, daemon=True, name="schreibstelle")
        self._writing_thread.start()

    def _foremost_first(self, windows: list) -> list:
        """The front window first, as Windows means it.

        Some things lie invisibly on top of everything (the overlay of a graphics card) and would
        otherwise be the front window.
        """
        foremost = getattr(self.hands, "foremost", lambda: None)()
        i = next(
            (
                i
                for i, window in enumerate(windows)
                if foremost and getattr(window, "hwnd", None) == foremost[0]
            ),
            0,
        )
        if not i:
            return windows
        front = windows[i]
        above = [
            window
            for window in windows[:i]
            if not (
                window.left <= front.left + 8
                and window.top <= front.top + 8
                and window.right >= front.right - 8
                and window.bottom >= front.bottom - 8
            )
        ]
        return [front, *above, *windows[i + 1 :]]

    def _screen_weight(
        self,
        view: Any,
        windows: Iterable | None = None,
        with_mouse: bool = True,
        look: LastLook | None = None,
    ) -> ScreenWeight | None:
        """What counts on this screen.

        None: nothing is known, or the fixed place counts. look: instead of the last photo.
        """
        try:
            if view is None or self.figure.board_is_fixed():
                return None
            seen: Any = look or getattr(self.eyes, "last_look", None)
            is_here = seen is not None and (seen.view.left, seen.view.top) == (view.left, view.top)
            windows = self._foremost_first(
                _real_windows(
                    windows
                    if windows is not None
                    else seen.windows
                    if is_here and seen.windows
                    else self.hands.all_windows()
                )
            )
            if not windows and not (is_here and seen.density is not None):
                return None
            writes_at = (
                self._writes_at[0]
                if self._writes_at and time.monotonic() - self._writes_at[1] < WRITES_S
                else None
            )
            card = (
                [
                    view.image_width * 0.68,
                    view.image_height * 0.55,
                    view.image_width,
                    view.image_height,
                ]
                if self.figure.card_is_open()
                else None
            )
            return ScreenWeight.of(
                view,
                windows,
                seen.density if is_here else None,
                seen.blocked if is_here else (),
                self.hands.cursor() if with_mouse else None,
                writes_at,
                self.figure.video_plays(),
                card,
            )
        except Exception as error:  # noqa: BLE001  without all this it stands where it used to
            self.log.write("fehler", name="tafelwahl", grund=repr(error)[:200])
            return None

    def tell_content(self, look: LastLook | None = None, again: bool = False) -> None:
        """The same map for the stage, before anything is drawn or shown: the figure beside it does
        not sit down on text either. In video mode and if nothing is known, it stands where it
        always did. look: Morph has just looked because something changed below it (free_figure).
        Then it also goes away if it sits on text. again: even if it is still true, because the
        figure only counts it for a minute.
        """
        if (view := look.view if look is not None else self.view) is None:
            return
        # without a photo of this screen it is not known where there is text on it
        seen = look or getattr(self.eyes, "last_look", None)
        screen = (
            self._screen_weight(view, with_mouse=False, look=look)
            if seen is not None
            and seen.density is not None
            and (seen.view.left, seen.view.top) == (view.left, view.top)
            else None
        )
        message = (
            {
                "art": "inhalt",
                "links": view.left,
                "oben": view.top,
                "feld": [
                    CELL * view.width / view.image_width,
                    CELL * view.height / view.image_height,
                ],
                "spalten": screen.weight.shape[1],
                "voll": screen.as_map(),
            }
            if screen is not None
            else None
        )
        if message != self._told_content or message is not None and (again or look is not None):
            self._told_content = message
            self.stage.send(
                {**message, **({"frei": True} if look is not None else {})}
                if message
                else {"art": "inhalt", "spalten": 0}
            )

    # -- the figure while it rests ----------------------------------------------------------------
    # (what was below it last, what has been checked for already, when that was last done)
    _below_figure: tuple = (None, None, -1e9)
    _piece: tuple = (True, -1e9)  # (was there something at the last look, and when was that)
    _figure_checked_at = -1e9
    _figure_thread = None

    def free_figure(self) -> None:
        """From the key loop: if another window now lies below the resting figure, or something
        suddenly appears where there was nothing a moment ago (the user scrolled, a page loaded),
        Morph checks once whether the figure covers text, even beside a board. Not while it works
        or explains, while the user drags a board across, while a game or a film fills the
        screen, and never where the user has put the figure themselves. In a thread of its own:
        the emergency stop depends on the loop.
        """
        now = time.monotonic()
        if (
            now - self._figure_checked_at < FIGURE_S
            or self._figure_thread is not None
            and self._figure_thread.is_alive()
        ):
            return
        self._figure_checked_at, lies_at = now, self._lies_at
        if (
            lies_at is None
            or getattr(self.stage, "figure_place", None) is None
            or self._has_been is not None
            or self._is_small
            or self._fetched_here
            and self._after_board is None
            and self._away != self._home
            or self.figure.card_is_open()
            or self.figure.chosen_by_user(lies_at[:2])
            or getattr(self, "explaining", False)
            or self._holds_board()
        ):
            return
        self._figure_thread = threading.Thread(
            target=self._look_below_figure, args=(lies_at,), daemon=True, name="figur_frei"
        )
        self._figure_thread.start()

    def _look_below_figure(self, lies_at: tuple) -> None:
        try:
            x, y, radius = self.stage.figure_place
            view, (lay, done, since) = self._as_mapping(lies_at), self._below_figure
            if (
                not view.contains(x, y)
                or self.figure.board_is_fixed()
                or self.figure.screen_is_filled()
            ):
                return
            window = next(
                (
                    window
                    for window in _real_windows(self.hands.all_windows())
                    if window.left <= x < window.right and window.top <= y < window.bottom
                ),
                None,
            )
            here = (
                (
                    round(x),
                    round(y),
                    getattr(window, "hwnd", 0),
                    window.title,
                    window.left,
                    window.top,
                    window.right,
                    window.bottom,
                )
                if window is not None
                else None
            )
            if here != lay:  # only just now: Morph checks once it stays that way
                self._below_figure = (here, done, since)
            elif (
                here is not None
                and time.monotonic() - since > FIGURE_PHOTO_S
                and (here != done or self._was_added(view, x, y, radius))
                and (look := self.eyes.look_there(view)) is not None
            ):
                self._below_figure, self._piece = (
                    (here, here, time.monotonic()),
                    (self._is_filled(view, x, y, radius) is not False, time.monotonic()),
                )
                if self._lies_at == lies_at and self._has_been is None:
                    self.tell_content(look)
        except Exception as error:  # noqa: BLE001  then it stays where it is
            self._below_figure = (None, self._below_figure[1], time.monotonic())
            self.log.write("fehler", name="figur_frei", grund=repr(error)[:200])

    def _is_filled(self, view: Any, x: float, y: float, radius: float) -> bool | None:
        """Is there something in the piece of screen below it?

        Only this piece, and only counted. None: not possible right now.
        """
        area = (
            max(x - radius, view.left),
            max(y - radius, view.top),
            min(x + radius, view.left + view.width),
            min(y + radius, view.top + view.height),
        )
        try:
            step = max(round(2 * view.width / view.image_width), 1)
            return (
                float(
                    filled_cells(
                        self.eyes.watch(area)[::step, ::step].mean(2).astype(np.int16)
                    ).mean()
                )
                > IS_FILLED
            )
        except OSError:
            return None

    def _was_added(self, view: Any, x: float, y: float, radius: float) -> bool:
        """The same window as at the last check: is there something below the figure now where there
        was nothing before? If there already was something and it stayed, there was no more room
        anywhere.
        """
        was_filled, since = self._piece
        if (
            time.monotonic() - since <= FIGURE_PIECE_S
            or (is_filled := self._is_filled(view, x, y, radius)) is None
        ):
            return False
        self._piece = (is_filled, time.monotonic())
        return is_filled and not was_filled

    # -- a new board ------------------------------------------------------------------------------
    def _beside_here(self) -> list | None:
        """The place it belongs to, if that is on this screen: it stays free."""
        beside, view, mapping = self._purpose[1], self.view, self._mapping
        return (
            beside
            if beside is not None
            and view is not None
            and mapping is not None
            and (view.left, view.top) == (mapping.left, mapping.top)
            else None
        )

    def _board_choice(
        self,
        shapes: list[dict],
        kind: str,
        pointed_at: Iterable[Sequence[float]] = (),
        only_own_size: bool = False,
    ) -> SpotChoice | None:
        view = self.view
        if (screen := self._screen_weight(view)) is None:
            return None
        last = self._last_stand
        last_stand = (
            last[2]
            if last
            and last[0] == (view.left, view.top)
            and time.monotonic() - last[1] < STOOD_S
            and self._beside_here() is None
            else None
        )
        return SpotChoice(
            screen,
            self._purpose_of(shapes, kind, pointed_at),
            self._beside_here(),
            last_stand,
            only_own_size,
        )

    def _stays_there(self) -> tuple[float, float] | None:
        """Here the user wants all boards on this screen (middle, image pixels)."""
        view = self.view
        return (
            (
                self._always_there[1][0] * view.image_width,
                self._always_there[1][1] * view.image_height,
            )
            if self._always_there and self._always_there[0] == (view.left, view.top)
            else None
        )

    @on_the_board
    def board_always(self, is_on: bool) -> bool:
        """ "Bleib da", "immer hier": the next ones come where the current one is.

        is_on False: each one picks its own place again. False: there is none up.
        """
        if not is_on:
            self._always_there, self.board_place = None, ""
            return True
        if (board := self._meant_board()) is None:
            return False
        view = self.view
        self._always_there, self.board_place = (
            (
                (view.left, view.top),
                (
                    (board["x"] + board["x2"]) / 2 / view.image_width,
                    (board["y"] + board["y2"]) / 2 / view.image_height,
                ),
            ),
            "",
        )
        return True

    @staticmethod
    def _was_moved(board: dict, box: list) -> bool:
        """Did the user only move it, not drag a corner? Then it may still grow there."""
        return abs((box[2] - box[0]) - (board["x2"] - board["x"])) < 0.02 * (
            board["x2"] - board["x"]
        ) and abs((box[3] - box[1]) - (board["y2"] - board["y"])) < 0.02 * (
            board["y2"] - board["y"]
        )

    def _growing(self, board: dict) -> SpotChoice | None:
        """It needs more room: only where it does not cover much more than it does now.

        None: anywhere.
        """
        if self.board_place or (screen := self._screen_weight(self.view)) is None:
            return None
        box = [board[key] for key in ("x", "y", "x2", "y2")]
        last_stand = ("", ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), 0.0)
        return (
            SpotChoice(screen, last_stand=last_stand, at_most=9.0)
            if self._purpose[0] == "haupt"
            else SpotChoice(
                screen,
                last_stand=last_stand,
                at_most=max(screen.disturbs(box) + 0.1, FREE),
                spares=screen.disturbs(box, True) <= 0.03,
            )
        )

    def _remember_stand(self, board: dict, choice: SpotChoice, since: float) -> None:
        view, how = self.view, choice.how
        self._last_stand = (
            (view.left, view.top),
            time.monotonic(),
            (
                choice.step[0],
                ((board["x"] + board["x2"]) / 2, (board["y"] + board["y2"]) / 2),
                choice.step[1],
            ),
        )
        # planning often happens several times
        if (
            new := (
                how,
                self._purpose[0],
                (view.left, view.top),
                board["x"],
                board["y"],
                board["x2"],
                board["y2"],
            )
        ) != self.__dict__.get("_told_how"):
            self._told_how = new
            self.log.write(
                "tafel_ort",
                wie=how,
                sinn=self._purpose[0],
                groesse=board.get("groesse", ""),
                ms=round((time.perf_counter() - since) * 1000, 1),
            )

    def _screen_with_room(self, shapes: list[dict], kind: str) -> tuple | None:
        """There is no free place for it here, and on another screen it disturbs nobody: the corner
        of that screen. None: it stays here.
        """
        here = self._mapping
        if (
            self.board_place
            or self._always_there
            or self._purpose_of(shapes, kind) == "daneben"
            or len(every := self._all_screens()) < 2
            or (screen := self._screen_weight(here)) is None
        ):
            return None
        size, is_main = rough_size(shapes, kind), self._purpose_of(shapes, kind) == "haupt"

        def fits(screen: ScreenWeight, view: Any, at_most: float) -> bool:
            with self._corner_screen(view):
                foot = self._foot()
            width, height = board_size(size, view.image_width, view.image_height, foot)
            factors = (1.0,) if size in AT_THE_EDGE else (1.0, *SMALLER)
            return any(
                screen.find(
                    width * factor,
                    height * factor,
                    limits_for(size, view.image_width, view.image_height, foot),
                    (),
                    usual_place(size, view.image_width, view.image_height),
                    at_most,
                )
                is not None
                for factor in factors
            )

        if fits(screen, here, 9.0 if is_main else FREE):
            return None
        windows, mouse = (
            self._foremost_first(_real_windows(self.hands.all_windows())),
            self.hands.cursor(),
        )
        work_areas = {
            tuple(monitor["bereich"]): monitor.get("arbeit") for monitor in self.hands.monitors()
        }
        front = next(iter(windows), None)
        for other_screen in sorted(
            (
                other_screen
                for other_screen in every
                if tuple(other_screen[:2]) != (here.left, here.top)
            ),
            key=lambda other_screen: (
                abs(other_screen[0] - here.left) + abs(other_screen[1] - here.top)
            ),
        ):
            left, top, width, height = other_screen
            monitor = {
                "bereich": (left, top, left + width, top + height),
                "arbeit": work_areas.get((left, top, left + width, top + height)),
            }
            view = self._as_mapping(other_screen)
            if (
                is_free(
                    monitor,
                    mouse,
                    (front.left, front.top, front.right, front.bottom) if front else None,
                    windows,
                )
                and (there := self._screen_weight(view, windows)) is not None
                and fits(there, view, LIGHT)
            ):
                return left, top
        return None

    # -- one that is already up -------------------------------------------------------------------
    def board_in_the_way(self) -> bool:
        """From the key loop: if the user begins to write below the board, it glides aside, each one
        at most once. What the user put there themselves stays.
        """
        if not self.drawings or (now := time.monotonic()) - self._looked_at < LOOKS_S:
            return False
        self._looked_at = now
        try:
            return self._dodge()
        except Exception as error:  # noqa: BLE001  the emergency stop depends on the same loop
            self.log.write("fehler", name="tafel_im_weg", grund=repr(error)[:200])
            return False

    def _dodge(self) -> bool:
        if (
            self._acting
            or self.board_place
            or not hasattr(self.hands, "writing_spot")
            or (view := self._where_is_it()) is None
            or not self._board_lock.acquire(blocking=False)
        ):
            return False
        try:
            with self._corner_screen(view):
                board = next(
                    (
                        board
                        for board in reversed(self._boards())
                        if not board.get("gestellt") and not board.get("wich")
                    ),
                    None,
                )
                if board is None or self.figure.board_is_fixed():
                    return False
                keys = self.hands.world.inputs().keys
                if self._in_the_way is None or self._in_the_way[0] != board["nr"]:
                    self._in_the_way = (board["nr"], keys)
                if keys == self._in_the_way[1]:  # nothing typed since it has been up
                    return False
                if self._writes_at is None or self._writes_at[1] < self._looked_at - 2 * LOOKS_S:
                    self.ask_writing_spot()
                    return False
                box = writing_area(_in_image(view, self._writes_at[0]))
                middle = (max(box[0], 0) + min(box[2], view.image_width)) / 2, (box[1] + box[3]) / 2
                if not (
                    board["x"] < middle[0] < board["x2"] and board["y"] < middle[1] < board["y2"]
                ):
                    self._in_the_way = (board["nr"], keys)
                    return False
                new_box = self._beside(board, box)
                if new_box is None:
                    self._in_the_way = (board["nr"], keys)
                    return False
                self._put_board({**board, "wich": True}, new_box, at_once=True, remember=False)
                self.log.write("tafel_weicht", grund="schreibt darunter")
                return True
        finally:
            self._board_lock.release()

    def _beside(self, board: dict, box: list) -> list[int] | None:
        """Where it goes: as close as possible, where there is little, and smaller only if
        necessary.
        """
        view = self.view
        if (screen := self._screen_weight(view)) is None:
            return None
        width, height, target = (
            board["x2"] - board["x"],
            board["y2"] - board["y"],
            ((board["x"] + board["x2"]) / 2, (board["y"] + board["y2"]) / 2),
        )
        others = [
            [
                other["x"] - BETWEEN_BOARDS,
                other["y"] - BETWEEN_BOARDS,
                other["x2"] + BETWEEN_BOARDS,
                other["y2"] + BETWEEN_BOARDS,
            ]
            for other in self._boards()
            if other.get("nr") != board.get("nr")
        ]
        for at_most in (FREE, LIGHT, 9.0):
            for factor in (1.0, 0.85, 0.7, 0.55):
                if (
                    spot := screen.find(
                        width * factor,
                        height * factor,
                        [MARGIN, MARGIN, view.image_width - MARGIN, view.image_height - TASKBAR],
                        [box, *others],
                        target,
                        at_most,
                        spares=HARDLY if at_most <= FREE else 1.0,
                    )
                ) is not None:
                    return [
                        round(spot[0]),
                        round(spot[1]),
                        round(spot[0] + width * factor),
                        round(spot[1] + height * factor),
                    ]
        return None
