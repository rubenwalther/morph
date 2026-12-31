"""Where on the screen? Arranges the shapes of a board (matrix, formel, kasten, graph ...) before
the stage draws them.

A board has one of a few fixed sizes (SIZES), and every size has its place: notes at the right edge,
drawings, explanations and 3D models in the middle. So the same kind of board always comes in the
same size at the same place; the content is written as large as it fits. It only moves away from
there if
  it would cover something   what the drawing points to in the program below stays free. Then the
  board stands beside it, and if there is not enough room, one size smaller
  there already is one       the next one comes beside it
  the user says so           "Tafel unten rechts", "Tafel kleiner" If Claude names a box itself,
  that counts: boxes that are too small grow until the writing is readable, and push each other
  apart. If a board is up, Morph goes on writing on it as long as there is room. Arrows stay
  attached to their boxes. Everything in image pixels, pure logic.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Sequence
from itertools import chain
from typing import Any

import numpy as np

from .board import BOARD_FORMS, prepare_shape

# edge of the screen, taskbar, distance between boxes, margin of the dark plate
MARGIN, TASKBAR, GAP, PADDING = 14, 60, 12, 18
BETWEEN_BOARDS = 16  # between two boards
# title bar of a board, its margin on the left and right, at the top without a title, at the bottom
TITLE_BAR, SIDE, TOP, BOTTOM = 72, 28, 26, 26
GRID = 24  # the grid on which it looks for room

# Width and height of each board, as a share of the height the screen has for it (usable_height): so
# it looks the same on every screen. "ganz" fills it
SIZES = {
    "streifen": (0.435, 0.2),
    "notiz": (0.435, 0.36),
    "spalte": (0.435, 0.8),
    "mittel": (0.84, 0.58),
    "gross": (1.19, 0.89),
    "ganz": (99, 99),
}
# "Grösser" and "Kleiner" go one step further here
LADDER = ("streifen", "notiz", "mittel", "gross", "ganz")
AT_THE_EDGE = ("streifen", "notiz", "spalte")
# one of these alone is a note at the edge; everything else is a drawing
SHORT_FORMS = frozenset({"liste", "kasten", "formel", "matrix", "code", "feld"})
# the height Full HD has for it: there the writing is exactly as large as board.prepare_shape wants
# it
FULL_HD_HEIGHT = 893
# from here on the writing is large enough, and this small it may get if the board has to make way
GOOD, TIGHT = 0.95, 0.6
# and this small if everything on a board moves together for something new
TOGETHER = 0.75
FONT_STEPS = (
    1.6,
    1.45,
    1.3,
    1.2,
    1.1,
    1.0,
    0.92,
    0.84,
    0.76,
    0.68,
    0.62,
    0.56,
    0.5,
    0.44,
    0.38,
    0.32,
    0.26,
)


# Where the board should go: share of the width and the height. A corner also means: at most about a
# quarter of the screen
BOARD_PLACES = {
    "oben links": (0, 0),
    "oben": (0.5, 0),
    "oben rechts": (1, 0),
    "links": (0, 0.5),
    "mitte": (0.5, 0.5),
    "rechts": (1, 0.5),
    "unten links": (0, 1),
    "unten": (0.5, 1),
    "unten rechts": (1, 1),
}


def area_at(place: str, screen: Sequence[float]) -> list[float]:
    share_x, share_y = BOARD_PLACES[place]
    left, top, right, bottom = screen
    width, height = (
        (right - left) * (1 if share_x == 0.5 else 0.5),
        (bottom - top) * (1 if share_y == 0.5 else 0.58),
    )
    return [
        left + share_x * (right - left - width),
        top + share_y * (bottom - top - height),
        left + share_x * (right - left - width) + width,
        top + share_y * (bottom - top - height) + height,
    ]


def usable_height(height: int, foot: int) -> float:
    return max(height - MARGIN - TASKBAR - foot, 100)


def board_size(size: str, width: int, height: int, foot: int) -> tuple[float, float]:
    share_x, share_y = SIZES[size]
    usable = usable_height(height, foot)
    return min(share_x * usable, width - 2 * MARGIN), min(
        share_y * usable, height - MARGIN - TASKBAR
    )


def limits_for(size: str, width: int, height: int, foot: int) -> list[float]:
    """It stands within these. Below the large ones there is room for the spoken sentence."""
    return [
        MARGIN,
        MARGIN,
        width - MARGIN,
        height - TASKBAR - (0 if size in AT_THE_EDGE or size == "ganz" else foot),
    ]


def usual_place(size: str, width: int, height: int) -> tuple[float, float]:
    """The middle of its place: at the right edge or in the middle of the screen (above the
    taskbar).
    """
    return (width if size in AT_THE_EDGE else width / 2), (height - TASKBAR) / 2


def largest_font(board_height: float, height: int, foot: int) -> float:
    """How large the writing gets at most on a board of this height if the user wants it larger: a
    little more on every step, but never three words across half the screen.
    """
    return (
        (1.2 + 2.2 * board_height / (height - MARGIN - TASKBAR))
        * usable_height(height, foot)
        / FULL_HD_HEIGHT
    )


def inner_area(board: dict) -> list[float]:
    """Where on the board the content stands: below the title, with a margin.

    kopf: the height of its title bar, the margin goes along with it.
    """
    left, top, right, bottom = _box(board)
    scale = board.get("rand", board.get("kopf", TITLE_BAR) / TITLE_BAR)
    return [
        left + SIDE * scale,
        top + (board.get("kopf", TITLE_BAR * scale) if board.get("text") else TOP * scale),
        right - SIDE * scale,
        bottom - BOTTOM * scale,
    ]


def scaled_title_bar(board: dict, scale: float) -> dict:
    """Title bar and margin of this board if it gets `scale` times as large as a whole."""
    return {
        "kopf": board.get("kopf", TITLE_BAR) * scale,
        **({"rand": board["rand"] * scale} if "rand" in board else {}),
        **(
            {
                "gr": board["gr"] * scale,
                "titelfeld": [value * scale for value in board["titelfeld"]],
            }
            if "titelfeld" in board
            else {}
        ),
    }


def fitted_into(
    old: dict,
    box: Sequence[float],
    content: Sequence[float] | None = None,
    max_font: float = 99.0,
    foot: float = 0.0,
) -> tuple[dict, tuple[float, float, float], tuple[float, float, float]]:
    """The same board in `box`: (board, mapping for the content, mapping for the title), each new =
    factor * old + shift. The content (otherwise everything there is room for on it) grows along
    as far as it can and stands in the middle; the title stays at the top left. max_font: the
    writing does not get larger; foot: this much stays free at the bottom of the board.
    """
    old_box = _box(old)
    title_scale = min(
        max(
            min(
                (box[2] - box[0]) / max(old_box[2] - old_box[0], 1),
                (box[3] - box[1]) / max(old_box[3] - old_box[1], 1),
            ),
            0.4,
        ),
        2.2,
    )
    board = {**old, **scaled_title_bar(old, title_scale)}
    _put(board, box)
    source, goal = content or inner_area(old), inner_area(board)
    goal[3] -= foot
    scale = min(
        (goal[2] - goal[0]) / max(source[2] - source[0], 1),
        (goal[3] - goal[1]) / max(source[3] - source[1], 1),
        max_font / old.get("gross", 1.0),
    )
    if "gross" in board:
        board["gross"] *= scale
    return (
        board,
        (
            scale,
            (goal[0] + goal[2] - scale * (source[0] + source[2])) / 2,
            (goal[1] + goal[3] - scale * (source[1] + source[3])) / 2,
        ),
        (title_scale, box[0] - title_scale * old_box[0], box[1] - title_scale * old_box[1]),
    )


def wanted_size(shape: dict) -> tuple[float, float]:
    """How large the shape would like to be (board.prepare_shape measures it)."""
    width, height, font_size = shape.get("mass") or prepare_shape(shape)["mass"]
    return width * font_size, height * font_size


def _box(shape: dict) -> list[float]:
    """[] if it has none."""
    if any(key not in shape for key in ("x", "y", "x2", "y2")):
        return []
    return [
        min(shape["x"], shape["x2"]),
        min(shape["y"], shape["y2"]),
        max(shape["x"], shape["x2"]),
        max(shape["y"], shape["y2"]),
    ]


def _put(shape: dict, box: Sequence[float]) -> None:
    shape["x"], shape["y"], shape["x2"], shape["y2"] = (round(value) for value in box)


def _mark_placed(shapes: Iterable[dict]) -> None:
    """The font size was chosen here: the stage writes exactly that large, its own upper limit only
    counts for boxes Claude named.
    """
    for shape in shapes:
        shape["frei"] = True


def _hull(boxes: Iterable[Sequence[float]]) -> list[float]:
    boxes = list(boxes)
    return [
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    ]


def _grown(box: Sequence[float], by: float) -> list[float]:
    return [box[0] - by, box[1] - by, box[2] + by, box[3] + by]


def _overlaps(one: Sequence[float], other: Sequence[float]) -> bool:
    return one[0] < other[2] and other[0] < one[2] and one[1] < other[3] and other[1] < one[3]


def _is_inside(inner: Sequence[float], outer: Sequence[float]) -> bool:
    x, y = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    return outer[0] <= x <= outer[2] and outer[1] <= y <= outer[3]


def find_corner(
    width: float,
    height: float,
    limits: Sequence[float],
    occupied: Iterable[Sequence[float]],
    target: Sequence[float],
    edges: Sequence = ((), ()),
) -> tuple[float, float] | None:
    """Top left corner for a box of width by height: clear of `occupied`, as close to `target`
    (middle) as possible. None if there is no room anywhere without covering something. edges:
    left and top edges it could line up with.
    """
    x0, y0, x1, y1 = limits
    if x1 - x0 < width - 0.5 or y1 - y0 < height - 0.5:
        return None
    xs = np.unique(
        np.append(
            np.arange(x0, x1 - width + 0.5, GRID),
            [max(x1 - width, x0), np.clip(target[0] - width / 2, x0, max(x1 - width, x0))],
        )
    )
    ys = np.unique(
        np.append(
            np.arange(y0, y1 - height + 0.5, GRID),
            [max(y1 - height, y0), np.clip(target[1] - height / 2, y0, max(y1 - height, y0))],
        )
    )
    xs, ys = (
        np.unique([*xs, *(x for x in edges[0] if x0 <= x <= x1 - width)]),
        np.unique([*ys, *(y for y in edges[1] if y0 <= y <= y1 - height)]),
    )
    grid_x, grid_y = np.meshgrid(xs, ys)
    is_free = np.ones(grid_x.shape, bool)
    for box in occupied:
        is_free &= ~(
            (grid_x < box[2])
            & (grid_x + width > box[0])
            & (grid_y < box[3])
            & (grid_y + height > box[1])
        )
    if not is_free.any():
        return None
    cost = np.hypot(grid_x + width / 2 - target[0], grid_y + height / 2 - target[1])
    i = np.unravel_index(np.argmin(np.where(is_free, cost, np.inf)), grid_x.shape)
    return float(grid_x[i]), float(grid_y[i])


def _in_rows(shapes: Sequence[dict], max_width: float, scale: float = 1.0) -> None:
    """Sets shapes without a box like text: side by side, in the next row if needed, every row on
    its middle.
    """
    rows: list[list[tuple]] = [[]]
    x = 0.0
    for shape in shapes:
        width, height = (value * scale for value in wanted_size(shape))
        if rows[-1] and x + width > max_width:
            rows.append([])
            x = 0.0
        rows[-1].append((shape, x, width, height))
        x += width + (GAP + 6) * scale
    y, whole = 0.0, max(row[-1][1] + row[-1][2] for row in rows)
    for row in rows:
        # every row in the middle
        row_height, margin = (
            max(height for *_, height in row),
            (whole - row[-1][1] - row[-1][2]) / 2,
        )
        for shape, x, width, height in row:
            _put(
                shape,
                (
                    margin + x,
                    y + (row_height - height) / 2,
                    margin + x + width,
                    y + (row_height + height) / 2,
                ),
            )
        y += row_height + (GAP + 6) * scale


def _fit_inside(shapes: Sequence[dict], board: dict, scale: float) -> float:
    """Puts the shapes in the middle of the board, as large as possible.

    Returns the font size, 0: they do not fit even when small. unit: the usual size of the writing.
    """
    left, top, right, bottom = inner_area(board)
    for step in FONT_STEPS:
        _in_rows(shapes, right - left + 0.5, step * scale)
        box = _hull(map(_box, shapes))
        if box[2] - box[0] <= right - left + 1 and box[3] - box[1] <= bottom - top + 1:
            dx, dy = (left + right - box[0] - box[2]) / 2, (top + bottom - box[1] - box[3]) / 2
            for shape in shapes:
                _put(shape, (shape["x"] + dx, shape["y"] + dy, shape["x2"] + dx, shape["y2"] + dy))
            _mark_placed(shapes)
            return step * scale
    return 0.0


def possible_sizes(shapes: Sequence[dict], kind: str = "") -> tuple[str, ...]:
    """Which sizes come into question for this content, the smallest first.

    kind: an explanation ("gross") is always large, even if its first step is short.
    """
    if kind or any(shape["form"] == "modell" for shape in shapes):
        return (kind or "gross",)
    return (
        ("streifen", "notiz", "spalte", "mittel", "gross")
        if len(shapes) == 1 and shapes[0]["form"] in SHORT_FORMS
        else ("mittel", "gross")
    )


def size_step(size: str, by: int) -> str:
    return LADDER[
        min(max(LADDER.index("notiz" if size == "spalte" else size) + by, 0), len(LADDER) - 1)
    ]


def arranged(
    board: dict,
    box: Sequence[float],
    arrangement: Any,
    unit: float,
    current: int = -1,
    choice: tuple[int, float] | None = None,
) -> tuple[dict, list[dict]]:
    """The board in this box and its shapes on it, arranged by the space they have there
    (board_arrangement.py). choice: (plan, factor), otherwise the best one.
    """
    from .board_arrangement import MARGIN_TOP, TITLE_GAP

    width, height = (box[2] - box[0]) / unit, (box[3] - box[1]) / unit
    first_area = board.get("zuerst") or width * height
    number, scale = choice or arrangement.best_plan(width, height, current, first_area)
    title_changes, shapes = arrangement.lay_out(width, height, number, scale, first_area)
    new_board = (
        {
            key: value
            for key, value in board.items()
            if key not in ("titelzeilen", "titelfeld", "gr")
        }
        | title_changes
        | {
            "gross": scale * unit,
            "zuerst": first_area,
            "rand": unit,
            "kopf": TITLE_BAR * unit,
            "klein": min([shape.get("ruhig", 1.0) for shape in shapes] or [1.0]),
        }
    )
    if "titelfeld" in new_board:
        new_board |= {
            "gr": new_board["gr"] * unit,
            "titelfeld": [value * unit for value in new_board["titelfeld"]],
            "kopf": (MARGIN_TOP + new_board["titelfeld"][3] + TITLE_GAP) * unit,
        }
    _put(new_board, box)
    for shape in shapes:
        _put(
            shape,
            (
                box[0] + shape["x"] * unit,
                box[1] + shape["y"] * unit,
                box[0] + shape["x2"] * unit,
                box[1] + shape["y2"] * unit,
            ),
        )
        shape["gr"] *= unit
    return new_board, shapes


def place_board(
    board: dict,
    shapes: list[dict],
    width: int,
    height: int,
    foot: int = 0,
    place: str = "",
    by: int = 0,
    kind: str = "",
    occupied: Iterable[Sequence[float]] = (),
    pointed_at: Iterable[Sequence[float]] = (),
    arranges: bool = True,
    choice: Any = None,
    middle: Sequence[float] | None = None,
) -> None:
    """A new board for these shapes, in a fixed size at its place.

    occupied: what is already up; pointed_at: what has to stay free in the program below, this goes
    first. arranges: the content arranges itself by the space (board_arrangement.py), otherwise the
    shapes stand in rows like text. choice: what counts on the screen right now
    (board_spot.SpotChoice), then it looks for its place by that; middle: this is where the user
    dragged the last one.
    """
    unit = usable_height(height, foot) / FULL_HD_HEIGHT
    tried: dict[str | tuple[str, float], tuple] = {}
    readability: dict = {}  # for each size: from 1 on all writing on it is large enough
    arrangement = None
    if shapes and arranges:
        from .board_arrangement import Arrangement

        arrangement = Arrangement(
            [shape if "mass" in shape else prepare_shape(shape) for shape in shapes],
            board.get("text", ""),
        )

    def size_of(size: str | tuple[str, float]) -> tuple[float, float]:
        name, factor = (size, 1.0) if isinstance(size, str) else size
        board_width, board_height = board_size(name, width, height, foot)
        return board_width * factor, board_height * factor

    def try_size(size: str | tuple[str, float]) -> float:
        if size not in tried:
            board_width, board_height = size_of(size)
            trial, trial_shapes = (
                {
                    **board,
                    "x": 0,
                    "y": 0,
                    "x2": round(board_width),
                    "y2": round(board_height),
                    "kopf": TITLE_BAR * unit,
                    "groesse": size if isinstance(size, str) else size[0],
                },
                [dict(shape) for shape in shapes],
            )
            if arrangement is not None:
                trial, trial_shapes = arranged(
                    trial, (0, 0, round(board_width), round(board_height)), arrangement, unit
                )
                readability[size] = arrangement.readable(
                    arrangement.number_of(trial["plan"]),
                    trial["gross"] / unit,
                    board_width / unit,
                    board_height / unit,
                )
                if readability[size] < 1:
                    # a text on it would be too small: this size only comes if there is no other
                    trial["gross"] = min(trial["gross"], 0.99 * TIGHT * unit)
            else:
                trial["gross"] = _fit_inside(trial_shapes, trial, unit) if trial_shapes else unit
            tried[size] = trial["gross"], trial, trial_shapes
        return float(tried[size][0])

    possible = possible_sizes(shapes, kind) if shapes or kind else ("mittel",)
    own_size = next(
        (size for size in possible if try_size(size) >= GOOD * unit), max(possible, key=try_size)
    )
    if by:
        own_size = size_step(own_size, by)
        # the user does not want it smaller than readable
        while try_size(own_size) < TIGHT * unit and own_size not in ("gross", "ganz"):
            own_size = size_step(own_size, 1)
    corner = place if place in BOARD_PLACES and place != "mitte" else ""

    def area_of(size: str) -> float:
        return SIZES[size][0] * SIZES[size][1]

    def smaller_sizes() -> Iterator[str]:
        # one by one, only once something is at its place: usually it is free
        for size in sorted(SIZES, key=area_of, reverse=True):
            if area_of(size) < area_of(own_size) and try_size(size) >= TIGHT * unit:
                yield size

    # no fixed size has room beside the place: then it adapts instead of covering it
    narrow_sizes = (
        [("mittel", factor) for factor in (0.9, 0.8, 0.7, 0.6, 0.5, 0.4)]
        if own_size not in AT_THE_EDGE
        else []
    )
    # an explanation has several steps: too small, and the next board would soon begin
    size: Any  # its name, or (name, factor)
    spot: Any = None
    min_font = (0.7 if kind else TIGHT) * unit
    if middle is not None:
        spot, size = (
            find_corner(
                *size_of(own_size),
                limits_for(own_size, width, height, foot),
                [*occupied, *pointed_at],
                middle,
            ),
            own_size,
        )
    elif choice is not None and not corner and place != "mitte":
        for how, sizes, at_most in choice.steps(own_size, smaller_sizes, narrow_sizes):
            for size in sizes:
                if size != own_size and try_size(size) < min_font:
                    continue
                if (
                    spot := choice.place(
                        how,
                        size if isinstance(size, str) else size[0],
                        *size_of(size),
                        width,
                        height,
                        foot,
                        [*occupied, *pointed_at],
                        at_most,
                    )
                ) is not None:
                    choice.how, choice.step = how, (size, at_most)
                    break
            if spot is not None:
                break
        # nowhere is there enough room for the size people like to read: rather written a little
        # smaller than on top of a video or where the user is writing
        else:
            # beside a video it is high and narrow
            wider = [("spalte", factor) for factor in (1.12, 1.24, 1.36)]

            def by_legibility(other: Any) -> tuple[float, float]:
                font = try_size(other)
                other_width, other_height = size_of(other)
                legible = readability.get(other, font / unit) if font else 0.0
                return -min(legible, 1.0), other_width * other_height

            all_sizes: list[Any] = [*SIZES, *narrow_sizes, *wider]
            for size in sorted(
                (other for other in all_sizes if other != "ganz"), key=by_legibility
            ):
                if (
                    spot := choice.place(
                        "rand",
                        size if isinstance(size, str) else size[0],
                        *size_of(size),
                        width,
                        height,
                        foot,
                        [*occupied, *pointed_at],
                        9.0,
                    )
                ) is not None:
                    choice.how, choice.step = "rand", (size, 9.0)
                    break
    attempts: list[tuple[list, Callable[[], Iterable]]] = [
        ([*occupied, *pointed_at], lambda: chain([own_size], smaller_sizes())),
        (list(pointed_at), lambda: chain([own_size], smaller_sizes(), narrow_sizes)),
        ([], lambda: [own_size]),
    ]
    for blocked, sizes_for in attempts if spot is None else ():
        in_turn: Any = list(sizes_for()) if corner else sizes_for()
        for size in in_turn:
            (board_width, board_height), name = (
                size_of(size),
                size[0] if isinstance(size, tuple) else size,
            )
            try_size(size)
            limits = limits_for(name, width, height, foot)
            target = (
                (width / 2, (height - TASKBAR) / 2)
                if place == "mitte"
                else usual_place(name, width, height)
            )
            if corner:
                limits = limits_for("gross", width, height, foot)
                area = area_at(corner, limits)
                if (
                    board_width > area[2] - area[0] + 1 or board_height > area[3] - area[1] + 1
                ) and size != in_turn[-1]:
                    continue  # a corner also means: at most about a quarter of the screen
                share_x, share_y = BOARD_PLACES[corner]
                target = (
                    limits[0] + share_x * (limits[2] - limits[0]),
                    limits[1] + share_y * (limits[3] - limits[1]),
                )
            if (
                spot := find_corner(board_width, board_height, limits, blocked, target)
            ) is not None:
                break
        if spot is not None:
            break
    _, trial, trial_shapes = tried[size]
    board.update(trial)
    _put(board, (spot[0], spot[1], spot[0] + trial["x2"], spot[1] + trial["y2"]))
    for shape, other in zip(shapes, trial_shapes, strict=False):
        shape.clear()
        shape.update(other)
        _put(
            shape,
            (
                other["x"] + board["x"],
                other["y"] + board["y"],
                other["x2"] + board["x"],
                other["y2"] + board["y"],
            ),
        )
    _mark_placed(shapes)


def step_aside(
    board: dict,
    width: int,
    height: int,
    pointed_at: Iterable[Sequence[float]],
    occupied: Iterable[Sequence[float]] = (),
) -> list[float] | None:
    """Where a board that is up goes so that what Morph is pointing at becomes free: as close as
    possible, smaller only if necessary. None: there is no room.
    """
    box = _box(board)
    for factor in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.42):
        board_width, board_height = (box[2] - box[0]) * factor, (box[3] - box[1]) * factor
        for blocked in ([*pointed_at, *occupied], list(pointed_at)):
            if (
                spot := find_corner(
                    board_width,
                    board_height,
                    [MARGIN, MARGIN, width - MARGIN, height - TASKBAR],
                    blocked,
                    ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2),
                )
            ) is not None:
                return [
                    round(spot[0]),
                    round(spot[1]),
                    round(spot[0] + board_width),
                    round(spot[1] + board_height),
                ]
    return None


def other_size(
    board: dict,
    content: Sequence[float] | None,
    by: int,
    width: int,
    height: int,
    foot: int,
    min_scale: float,
    is_worth_it: Callable[[float, float], bool] | None = None,
) -> list[float] | None:
    """The box of the same board one step larger or smaller, around the same middle.

    It only counts as a step if the content really grows or shrinks with it. min_scale: below this
    it could no longer be read. is_worth_it(width, height): used instead if the content arranges
    itself by the space. None: it goes no further.
    """
    box = _box(board)
    candidates = []
    for size in SIZES:
        board_width, board_height = board_size(size, width, height, foot)
        if is_worth_it is not None:
            if (
                board_width * board_height / max((box[2] - box[0]) * (box[3] - box[1]), 1) - 1
            ) * by > 0.12 and is_worth_it(board_width, board_height):
                candidates.append(
                    (
                        board_width * board_height,
                        board_width * board_height,
                        size,
                        board_width,
                        board_height,
                    )
                )
            continue
        scale = fitted_into(
            board,
            [0, 0, board_width, board_height],
            content,
            largest_font(board_height, height, foot),
        )[1][0]
        if (
            board_width * board_height / max((box[2] - box[0]) * (box[3] - box[1]), 1) - 1
        ) * by > 0.05 and (
            scale >= 1.12 if by > 0 else min_scale / board.get("klein", 1.0) <= scale <= 0.9
        ):
            candidates.append((board_width * board_height, scale, size, board_width, board_height))
    if not candidates:
        return None
    # smaller: as little as possible, and without empty space
    *_, size, board_width, board_height = (
        min(candidates)
        if by > 0
        else max(candidates, key=lambda candidate: (round(candidate[1], 2), -candidate[0]))
    )
    limits = limits_for(size, width, height, foot)
    middle = (
        usual_place(size, width, height)
        if size not in AT_THE_EDGE
        else ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    )
    # the user has put it at the edge: there it stays as long as it has room there
    if (
        by > 0
        and abs((box[0] + box[2]) / 2 - width / 2) > 0.1 * width
        and size not in ("gross", "ganz")
    ):
        middle = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    return box_around(middle, board_width, board_height, limits)


def box_around(
    middle: Sequence[float], width: float, height: float, limits: Sequence[float]
) -> list[float]:
    x, y = (
        min(max(middle[0] - width / 2, limits[0]), max(limits[2] - width, limits[0])),
        min(max(middle[1] - height / 2, limits[1]), max(limits[3] - height, limits[1])),
    )
    return [round(x), round(y), round(x + width), round(y + height)]


def box_at_place(board: dict, place: str, width: int, height: int, foot: int) -> list[float]:
    """The same board in this corner, at this edge or in the middle (BOARD_PLACES): in the same size
    if there is room for it, otherwise the largest that fits in.
    """
    box, limits = _box(board), limits_for("gross", width, height, foot)
    area = area_at(place, limits)
    board_width, board_height = box[2] - box[0], box[3] - box[1]
    if place == "mitte":
        board_width, board_height = (
            min(board_width, width - 2 * MARGIN),
            min(board_height, height - MARGIN - TASKBAR),
        )
        return box_around(
            (width / 2, (height - TASKBAR) / 2),
            board_width,
            board_height,
            limits
            if board_height <= limits[3] - limits[1]
            else limits_for("ganz", width, height, foot),
        )
    if board_width > area[2] - area[0] + 1 or board_height > area[3] - area[1] + 1:
        board_width, board_height = max(
            (
                candidate
                for size in SIZES
                for candidate in [board_size(size, width, height, foot)]
                if candidate[0] <= area[2] - area[0] + 1 and candidate[1] <= area[3] - area[1] + 1
            ),
            key=lambda candidate: min(candidate[0] / board_width, candidate[1] / board_height),
        )
    share_x, share_y = BOARD_PLACES[place]
    return box_around(
        (
            limits[0] + share_x * (limits[2] - limits[0]),
            limits[1] + share_y * (limits[3] - limits[1]),
        ),
        board_width,
        board_height,
        limits,
    )


class Flow:
    """A board Claude is still writing on (live_drawing.py).

    What is up stays exactly where it is: the next thing comes beside it or into the next row.
    is_calm: it arranges itself afterwards (board_arrangement.py), so every shape looks from the
    start as it will look there.
    """

    def __init__(self, board: dict, scale: float, is_calm: bool = False) -> None:
        self.board, self.scale, self.row_height, self.is_calm = board, scale, 0.0, is_calm
        self.x, self.y = inner_area(board)[:2]

    def lay_out(self, shapes: list[dict]) -> list[dict] | None:
        """The same shapes with their place; None if they no longer fit in readably (then nothing
        has changed).
        """
        before, placed, gap, (left, _, right, bottom) = (
            (self.x, self.y, self.row_height),
            [],
            (GAP + PADDING) * min(self.scale, 1.2),
            inner_area(self.board),
        )
        if self.is_calm:
            from .board_arrangement import calm

            shapes = [calm(shape) for shape in shapes]
        for shape in shapes:
            width, height = (value * self.scale for value in wanted_size(shape))
            shrink = min(1.0, (right - left) / width)
            width, height = width * shrink, height * shrink
            if self.x > left and self.x + width > right + 1:
                self.x, self.y, self.row_height = left, self.y + self.row_height + gap, 0.0
            if shrink < 0.6 or self.y + height > bottom + 1:
                self.x, self.y, self.row_height = before
                return None
            placed.append(dict(shape))
            top = self.y + max(self.row_height - height, 0) / 2
            _put(placed[-1], (self.x, top, self.x + width, top + height))
            placed[-1]["frei"] = True
            self.x, self.row_height = self.x + width + gap, max(self.row_height, height)
        return placed

    def move_to(self, board: dict, mapping: Sequence[float]) -> None:
        """The board got larger or stands somewhere else: the writing goes on there."""
        scale, dx, dy = mapping
        self.board, self.scale, self.x, self.y, self.row_height = (
            board,
            self.scale * scale,
            scale * self.x + dx,
            scale * self.y + dy,
            scale * self.row_height,
        )


def _push_apart(shapes: Sequence[dict]) -> None:
    for _ in range(40):
        is_settled = True
        for i, shape in enumerate(shapes):
            for neighbour in shapes[i + 1 :]:
                one, other = _box(shape), _box(neighbour)
                dx = min(one[2], other[2]) - max(one[0], other[0]) + GAP / 2
                dy = min(one[3], other[3]) - max(one[1], other[1]) + GAP / 2
                if dx <= 0.5 or dy <= 0.5 or not _overlaps(one, other):
                    continue
                is_settled = False
                if dx <= dy:
                    by = dx / 2 * (1 if one[0] + one[2] <= other[0] + other[2] else -1)
                    _put(shape, (one[0] - by, one[1], one[2] - by, one[3]))
                    _put(neighbour, (other[0] + by, other[1], other[2] + by, other[3]))
                else:
                    by = dy / 2 * (1 if one[1] + one[3] <= other[1] + other[3] else -1)
                    _put(shape, (one[0], one[1] - by, one[2], one[3] - by))
                    _put(neighbour, (other[0], other[1] + by, other[2], other[3] + by))
        if is_settled:
            return


def _groups(shapes: Sequence[dict]) -> list[list[dict]]:
    """What lies close together stays together (the same plate on the stage)."""
    groups = [[shape] for shape in shapes]
    i = 0
    while i < len(groups):
        for j in range(i + 1, len(groups)):
            if _overlaps(
                _grown(_hull(map(_box, groups[i])), PADDING + 40),
                _grown(_hull(map(_box, groups[j])), PADDING),
            ):
                groups[i] += groups.pop(j)
                i = -1
                break
        i += 1
    return groups


def label_box(shape: dict) -> list[float]:
    return [
        shape["x"],
        shape["y"],
        shape["x"] + len(shape.get("text", "")) * 8.2 + 26,
        shape["y"] + 30,
    ]


def occupied_areas(shapes: Iterable[dict]) -> tuple[list, list]:
    """(boxes that have to stay free, boards that are up) from earlier drawings."""
    boxes = [
        _grown(_box(shape), PADDING + BETWEEN_BOARDS)
        for shape in shapes
        if shape["form"] in BOARD_FORMS and _box(shape)
    ]
    return boxes + [
        label_box(shape) for shape in shapes if shape["form"] == "text" and shape.get("text")
    ], [shape for shape in shapes if shape["form"] == "tafel" and _box(shape)]


def pointed_area(shape: dict, width: int, height: int) -> list[float] | None:
    """What has to stay free if a circle, frame, arrow or line points to a place in the program.

    None: it does not point to anything in particular, like a frame around the whole window.
    """
    if not (box := _box(shape)):
        return None
    if shape["form"] == "pfeil":  # what is meant is what lies at the tip
        box = _hull([box, [shape["x2"] - 70, shape["y2"] - 40, shape["x2"] + 70, shape["y2"] + 40]])
    box = _grown(box, 30)
    box[1] -= 36 if shape.get("text") else 0  # its label stands above it
    return box if (box[2] - box[0]) * (box[3] - box[1]) < 0.3 * width * height else None


def stands_alone(board: dict) -> bool:
    """A note that is meant to stay up: nothing else is put on it, and it does not grow."""
    return (
        bool(board.get("bleibt"))
        and not board.get("lektion")
        and board.get("groesse") in AT_THE_EDGE
    )


def add_to_board(board: dict, shapes: list[dict], standing: Iterable[dict]) -> bool:
    """Puts the shapes where there is still room on the board that is up, written as large as the
    rest there or a little smaller. False: they do not fit in.
    """
    left, top, right, bottom = inner_area(board)
    occupied = [
        _grown(_box(shape), GAP + 6)
        for shape in standing
        if shape["form"] in BOARD_FORMS and _box(shape)
    ]
    for step in (1.0, 0.9, 0.8, 0.7):
        _in_rows(shapes, right - left + 0.5, step * board.get("gross", 1.0))
        box = _hull(map(_box, shapes))
        width, height = box[2] - box[0], box[3] - box[1]
        edges = (
            [*(other[0] + GAP + 6 for other in occupied), *(other[2] for other in occupied)],
            [*(other[1] + GAP + 6 for other in occupied), *(other[3] for other in occupied)],
        )
        if (
            spot := find_corner(
                width,
                height,
                (left, top, right, bottom),
                occupied,
                (left + width / 2, top + height / 2),
                edges,
            )
        ) is not None:
            for shape in shapes:
                _put(
                    shape,
                    (
                        shape["x"] - box[0] + spot[0],
                        shape["y"] - box[1] + spot[1],
                        shape["x2"] - box[0] + spot[0],
                        shape["y2"] - box[1] + spot[1],
                    ),
                )
            _mark_placed(shapes)
            return True
    return False


def place_shapes(
    shapes: list[dict],
    width: int,
    height: int,
    earlier: Sequence[dict] = (),
    foot: int = 0,
    place: str = "",
    by: int = 0,
    kind: str = "",
    pointed_at: Iterable[Sequence[float]] = (),
    arranges: bool = True,
    choice: Any = None,
    middle: Sequence[float] | None = None,
) -> list[dict]:
    """Returns the same shapes with well-chosen boxes (image pixels).

    `foot`: this much stays free in addition at the bottom (for the spoken sentence below the
    board). `place` (BOARD_PLACES) and `by`: where the user wants the board, and how many steps
    larger or smaller than usual. `kind`: "gross" for an explanation. `pointed_at`: boxes in the
    program below that are being pointed at; whatever points to a place in these shapes is added.
    choice, middle: see place_board.
    """
    shapes = [dict(shape) for shape in shapes]
    if arranges:
        from .board_arrangement import calm

        shapes = [shape if "x" in shape else calm(shape) for shape in shapes]
    # far off to the side only means "there at the edge": otherwise the search computes with huge
    # areas
    for shape in shapes:
        shape.update(
            {
                key: min(max(shape[key], -limit), 2 * limit)
                for key, limit in (("x", width), ("y", height), ("x2", width), ("y2", height))
                if key in shape
            }
        )
    content = [shape for shape in shapes if shape["form"] in BOARD_FORMS]
    board = next((shape for shape in shapes if shape["form"] == "tafel"), None)
    screen = [MARGIN, MARGIN, width - MARGIN, height - TASKBAR - foot]
    occupied, standing = occupied_areas(earlier)
    if content or board:
        # Arrows remember which box they are attached to: if the box moves, the tip comes along
        without_box = [shape for shape in content if not _box(shape)]
        placed = [(shape, _box(shape)) for shape in content if _box(shape)]
        old_box = _box(board) if board is not None else []
        hooks = []
        for pointer in (
            shape
            for shape in shapes
            if shape["form"] in ("pfeil", "linie", "unterstrich", "kreis", "rahmen", "text")
            and "x" in shape
        ):
            for key_x, key_y in (("x", "y"), ("x2", "y2")):
                if (
                    key_x in pointer
                    and key_y in pointer
                    and (
                        near := [
                            (shape, box)
                            for shape, box in placed
                            if _is_inside([pointer[key_x], pointer[key_y]] * 2, _grown(box, 34))
                        ]
                    )
                ):
                    shape, box = min(
                        near,
                        key=lambda entry: (
                            abs((entry[1][0] + entry[1][2]) / 2 - pointer[key_x])
                            + abs((entry[1][1] + entry[1][3]) / 2 - pointer[key_y])
                        ),
                    )
                    hooks.append((pointer, key_x, key_y, shape, box))
        keep_free = [
            *pointed_at,
            *(
                pointed
                for pointer in shapes
                if pointer["form"] in ("kreis", "rahmen", "pfeil", "unterstrich")
                and not any(hook[0] is pointer for hook in hooks)
                and not any(
                    _is_inside(_box(pointer) or [-9e9] * 4, _box(shape))
                    for shape in earlier
                    if shape["form"] in BOARD_FORMS and _box(shape)
                )
                and (pointed := pointed_area(pointer, width, height))
            ),
        ]
        for shape, box in placed:  # too small to read: grow around the middle
            shape_width, shape_height = wanted_size(shape)
            shape_width, shape_height = (
                max(box[2] - box[0], shape_width * 0.58),
                max(box[3] - box[1], shape_height * 0.58),
            )
            middle_x, middle_y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            _put(
                shape,
                (
                    middle_x - shape_width / 2,
                    middle_y - shape_height / 2,
                    middle_x + shape_width / 2,
                    middle_y + shape_height / 2,
                ),
            )
        _push_apart([shape for shape, _ in placed])
        blocks = _groups([shape for shape, _ in placed])
        # Claude said where: the board encloses everything that lies on it
        if board is not None and (old_box or placed):
            on_board = [
                block
                for block in blocks
                if not old_box or any(_is_inside(_box(shape), old_box) for shape in block)
            ]
            if without_box:  # what has no box comes below what already has one
                _in_rows(without_box, max(width * 0.55, 640))
                above = (
                    _hull(_box(shape) for block in on_board for shape in block)
                    if on_board
                    else None
                )
                dx, dy = (
                    (above[0], above[3] + 30)
                    if above
                    else (old_box[0] + 24, old_box[1] + TITLE_BAR + 6)
                )
                for shape in without_box:
                    box = _box(shape)
                    _put(shape, (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy))
                on_board.append(without_box)
            title_bar = TITLE_BAR if board.get("text") else 22
            around = _hull(_box(shape) for block in on_board for shape in block) if on_board else []
            box = (
                [around[0] - 28, around[1] - title_bar, around[2] + 28, around[3] + 26]
                if around
                else _hull([old_box, [old_box[0], old_box[1], old_box[0] + 240, old_box[1] + 150]])
            )
            _put(board, _hull([box, old_box]) if old_box else box)
            blocks = [block for block in blocks if block not in on_board] + [
                [board] + [shape for block in on_board for shape in block]
            ]
        for block in blocks:
            goal = place if place in BOARD_PLACES and board in block else ""
            box = _grown(
                _hull(map(_box, block)), 0 if board is not None and board in block else PADDING
            )
            boards = [_box(other_board) for other_board in standing]
            boards_below = (
                [other_board for other_board in boards if _is_inside(box, other_board)]
                if board not in block
                else []
            )
            obstacles = occupied + [
                other_board for other_board in boards if other_board not in boards_below
            ]
            spot: Any = None
            for limits, blocked in (
                [(_grown(other_board, -10), occupied) for other_board in boards_below]
                + ([(area_at(goal, screen), obstacles)] if goal else [])
                + [(screen, obstacles + boards_below), (screen, occupied), (screen, [])]
            ):
                shape_width, shape_height = max(box[2] - box[0], 1), max(box[3] - box[1], 1)
                shrink = min(
                    1.0,
                    (limits[2] - limits[0]) / shape_width,
                    (limits[3] - limits[1]) / shape_height,
                )
                if shrink < 0.6 and limits is not screen:
                    continue
                target = (
                    tuple(
                        screen[i]
                        + BOARD_PLACES[goal][i] * (screen[i + 2] - screen[i] - length)
                        + length / 2
                        for i, length in ((0, shape_width * shrink), (1, shape_height * shrink))
                    )
                    if goal
                    else ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
                )
                if (
                    spot := find_corner(
                        shape_width * shrink, shape_height * shrink, limits, blocked, target
                    )
                ) is not None:
                    break
            for shape in block:
                shape_box = _box(shape)
                _put(
                    shape,
                    (
                        spot[0] + (shape_box[0] - box[0]) * shrink,
                        spot[1] + (shape_box[1] - box[1]) * shrink,
                        spot[0] + (shape_box[2] - box[0]) * shrink,
                        spot[1] + (shape_box[3] - box[1]) * shrink,
                    ),
                )
            occupied = occupied + (
                [_box(board)]
                if board is not None and board in block
                else [_grown(_box(shape), PADDING + BETWEEN_BOARDS) for shape in block]
            )
        # a new board in a fixed size, or added to it what there is room for on the one that is up
        if (without_box or board is not None) and not (board is not None and (old_box or placed)):
            if board is not None or not any(
                add_to_board(other_board, without_box, earlier)
                for other_board in reversed(standing)
                if not stands_alone(other_board)
            ):
                place_board(
                    board if board is not None else {"form": "tafel", "text": ""},
                    without_box,
                    width,
                    height,
                    foot,
                    place,
                    by,
                    kind,
                    occupied
                    + [_grown(_box(other_board), BETWEEN_BOARDS) for other_board in standing],
                    keep_free,
                    arranges,
                    choice,
                    middle,
                )
            occupied = occupied + [
                _grown(_box(shape), PADDING + BETWEEN_BOARDS)
                for shape in ([board] if board is not None else without_box)
            ]
        for pointer, key_x, key_y, shape, box in hooks:
            new_box = _box(shape)
            for key, i in ((key_x, 0), (key_y, 1)):
                low, high = box[i], box[i + 2]
                # inside in proportion, outside with the same distance to the edge
                pointer[key] = round(
                    new_box[i] + (pointer[key] - low)
                    if pointer[key] < low
                    else new_box[i + 2] + (pointer[key] - high)
                    if pointer[key] > high
                    else new_box[i]
                    + (pointer[key] - low) / max(high - low, 1) * (new_box[i + 2] - new_box[i])
                )
    if board is None:  # single labels: not on top of each other and not over the edge
        for shape in (
            shape
            for shape in shapes
            if shape["form"] == "text" and shape.get("text") and "x" in shape and "y" in shape
        ):
            box = label_box(shape)
            if (
                any(_overlaps(box, other_box) for other_box in occupied)
                or box[2] > screen[2]
                or box[3] > screen[3]
                or box[0] < 0
                or box[1] < 0
            ):
                spot = find_corner(
                    box[2] - box[0],
                    box[3] - box[1],
                    screen,
                    occupied,
                    ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2),
                )
                if spot is not None:
                    shape["x"], shape["y"] = round(spot[0]), round(spot[1])
            occupied = occupied + [label_box(shape)]
    return shapes
