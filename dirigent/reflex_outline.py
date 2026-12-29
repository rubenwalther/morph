"""Is a field still where the reflex learned it? Otherwise where, and how large? For every kind of
field, without knowing what is in it.

Occasion: after reloading, the playing field was somewhere else, and the reflex clicked beside it
for 70 seconds. That is why it checks before the first action (reflexes.Lauf._find_fields).

All that is remembered of each field is its outline: where there are edges in it and around it, in
at most 96 cells on the long side and sixteen steps, plus two profiles of the edges for placing it
exactly. No image can be recovered from that and no text read. Colours do not count (light or dark
is the same field), and what changes in the field while it plays soon no longer counts (learn).
"""

from __future__ import annotations

import base64
from collections.abc import Iterable
from typing import Any

# this fine is the outline on the long side; this many values a profile has at most
CELLS, PROFILE = 96, 600
RIM, RIM_PX = 0.12, 40  # this much around it belongs to it
STRONG = 40  # from here on an edge is an edge
# above that it is the field, below it is not; in between the first action decides
SAME, OTHER = 0.6, 0.4
# the best place has to be this much better than the second one, otherwise it does not guess
LEAD = 0.06
BARE = 0.1  # this little edge: nothing can be recognised by that
# zoomed differently or a window of a different size
SCALES = (1.0, 0.9, 1.1, 0.8, 1.25, 0.75, 1.33, 0.67, 1.5, 0.5, 2.0)


def _edges(image: Any) -> tuple:
    """Pixel by pixel, how strongly it changes to the right and downwards.

    (horizontal, vertical), each 0 to STRONG.
    """
    import numpy as np

    grey = image[:, :, 1].astype(np.int16)
    grey += (image[:, :, 0] >> 1).astype(np.int16) + (image[:, :, 2] >> 1)
    grey >>= 1
    to_the_right, downwards = np.zeros_like(grey), np.zeros_like(grey)
    to_the_right[:, 1:] = np.minimum(np.abs(grey[:, 1:] - grey[:, :-1]), STRONG)
    downwards[1:] = np.minimum(np.abs(grey[1:] - grey[:-1]), STRONG)
    return to_the_right, downwards


def _sums(edges: Any) -> Any:
    """Summed up: from this every cell in every size can be read with four looks."""
    import numpy as np

    height, width = edges[0].shape
    sums = np.zeros((height + 1, width + 1), np.int64)
    np.cumsum(np.cumsum(edges[0] + edges[1], axis=0, dtype=np.int64), axis=1, out=sums[1:, 1:])
    return sums


def _cells(sums: Any, rows: int, columns: int) -> Any:
    """How much edge lies in each cell, 0 to 1.

    A single fine line counts almost as much as a strong one: otherwise it would recognise a grid by
    what happens to be in it.
    """
    import numpy as np

    height, width = sums.shape[0] - 1, sums.shape[1] - 1
    ys, xs = (
        np.linspace(0, size, parts + 1).round().astype(int)
        for size, parts in ((height, rows), (width, columns))
    )
    corners = sums[np.ix_(ys, xs)]
    full = (corners[1:, 1:] - corners[:-1, 1:] - corners[1:, :-1] + corners[:-1, :-1]).astype(
        np.float32
    )
    side = np.sqrt(np.maximum(np.outer(np.diff(ys), np.diff(xs)), 1)).astype(np.float32)
    return np.minimum(full / (side * STRONG), 1.0)


def _profile(edges: Any) -> Any:
    """Where vertical and where horizontal edges are, exact to the pixel (to two in large
    fields).
    """
    import numpy as np

    profiles = []
    for line in (edges[0].mean(axis=0), edges[1].mean(axis=1)):
        step = -(-len(line) // PROFILE)
        profiles.append(np.add.reduceat(line, np.arange(0, len(line), step)))
    return profiles


def _pack(grid: Any) -> str:
    import numpy as np

    nibbles = np.clip((grid.reshape(-1) * 15).round(), 0, 15).astype(np.uint8)
    nibbles = np.append(nibbles, np.zeros(len(nibbles) % 2, np.uint8))
    return base64.b64encode((nibbles[::2] << 4 | nibbles[1::2]).tobytes()).decode()


def _unpack(text: str, rows: int, columns: int) -> Any:
    import numpy as np

    raw = np.frombuffer(base64.b64decode(text), np.uint8)
    return (
        np.stack([raw >> 4, raw & 15], 1).reshape(-1)[: rows * columns].reshape(rows, columns) / 15
    ).astype(np.float32)


def _eight_bits(profile: Any) -> str:
    import numpy as np

    return base64.b64encode(
        np.clip(profile / max(float(profile.max()), 1e-6) * 255, 0, 255).astype(np.uint8).tobytes()
    ).decode()


def _frame(place: Any, width: int, height: int) -> tuple[int, int, int, int]:
    """The field with what is around it, as far as it lies in the window."""
    x, y, place_width, place_height = place
    beside, above = max(RIM * place_width, RIM_PX), max(RIM * place_height, RIM_PX)
    return (
        max(0, round(x - beside)),
        max(0, round(y - above)),
        min(width, round(x + place_width + beside)),
        min(height, round(y + place_height + above)),
    )


def outline(image: Any, place: tuple[float, float, float, float]) -> dict | None:
    """place: x, y, width, height of the field in this image (the whole window).

    None: there is nothing here by which to recognise it.
    """
    import numpy as np

    left, top, right, bottom = _frame(place, image.shape[1], image.shape[0])
    if right - left < 24 or bottom - top < 24:
        return None
    edges = _edges(image[top:bottom, left:right])
    scale = max((right - left) / CELLS, (bottom - top) / CELLS, 1.0)
    rows, columns = max(8, round((bottom - top) / scale)), max(8, round((right - left) / scale))
    cells = _cells(_sums(edges), rows, columns)
    across, down = _profile(edges)
    # what is inside the field probably changes; its rim and what is around it rather not
    steady = np.ones_like(cells)
    thickness = max(2, round(0.04 * max(rows, columns)))
    inner_top, inner_bottom, inner_left, inner_right = (
        round(value / scale)
        for value in (
            place[1] - top,
            place[1] - top + place[3],
            place[0] - left,
            place[0] - left + place[2],
        )
    )
    steady[
        inner_top + thickness : max(inner_bottom - thickness, inner_top + thickness),
        inner_left + thickness : max(inner_right - thickness, inner_left + thickness),
    ] = 0.25
    if _is_bare(cells, steady):
        return None
    return {
        "mass": [rows, columns],
        "rand": [round(place[0] - left, 1), round(place[1] - top, 1), right - left, bottom - top],
        "feld": [round(place[2], 1), round(place[3], 1)],
        "kanten": _pack(cells),
        "fest": _pack(steady),
        "px": _eight_bits(across),
        "py": _eight_bits(down),
    }


def _is_bare(cells: Any, steady: Any) -> bool:
    """Is there enough in what stays to recognise it again?"""
    weight = 0.05 + 0.95 * steady
    mean = float((weight * cells).sum() / weight.sum())
    return bool((float((weight * (cells - mean) ** 2).sum()) / cells.size) ** 0.5 < BARE)


def is_valid(outline_: Any) -> bool:
    """From a file: is everything about it right?"""
    try:
        rows, columns = outline_["mass"]
        return (
            8 <= rows <= CELLS + 1
            and 8 <= columns <= CELLS + 1
            and len(outline_["rand"]) == 4
            and min(outline_["feld"]) > 0
            and _unpack(outline_["kanten"], rows, columns).shape
            == _unpack(outline_["fest"], rows, columns).shape
            == (rows, columns)
            and all(0 < len(base64.b64decode(outline_[key])) <= PROFILE for key in ("px", "py"))
        )
    except Exception:
        return False


def _cutout(outline_: dict, place: Any) -> tuple[float, float, float, float]:
    """Where its frame would be if the field were at this place."""
    left_part, top_part, frame_width, frame_height = outline_["rand"]
    x_scale, y_scale = (
        place[2] / max(outline_["feld"][0], 1),
        place[3] / max(outline_["feld"][1], 1),
    )
    return (
        place[0] - left_part * x_scale,
        place[1] - top_part * y_scale,
        frame_width * x_scale,
        frame_height * y_scale,
    )


def _similarity(pattern: Any, cells: Any, weight: Any) -> float:
    total = weight.sum()
    pattern_part, cells_part = (
        pattern - (weight * pattern).sum() / total,
        cells - (weight * cells).sum() / total,
    )
    divisor = (
        float(
            (weight * pattern_part * pattern_part).sum() * (weight * cells_part * cells_part).sum()
        )
        ** 0.5
    )
    return float((weight * pattern_part * cells_part).sum()) / divisor if divisor > 1e-6 else 0.0


def _pattern(outline_: dict) -> tuple:
    rows, columns = outline_["mass"]
    return _unpack(outline_["kanten"], rows, columns), 0.05 + 0.95 * _unpack(
        outline_["fest"], rows, columns
    )


def compare(outline_: dict, image: Any, place: Any) -> tuple[float, tuple[float, float]]:
    """(how similar, how far beside it in pixels): is the field at this place, maybe shifted by a
    little?
    """
    import numpy as np

    pattern, weight = _pattern(outline_)
    rows, columns = pattern.shape
    left, top, frame_width, frame_height = _cutout(outline_, place)
    cell_width, cell_height = frame_width / columns, frame_height / rows
    # this many cells around it: a small field has quickly shifted by more than its own
    around = min(max(3, round(9 / min(cell_width, cell_height))), 5)
    area = [
        round(left - around * cell_width),
        round(top - around * cell_height),
        round(left + frame_width + around * cell_width),
        round(top + frame_height + around * cell_height),
    ]
    full = [np.zeros((area[3] - area[1], area[2] - area[0]), np.int16) for _ in (0, 1)]
    from_x, from_y, to_x, to_y = (
        max(area[0], 0),
        max(area[1], 0),
        min(area[2], image.shape[1]),
        min(area[3], image.shape[0]),
    )
    if to_x - from_x < 16 or to_y - from_y < 16:
        return 0.0, (0.0, 0.0)
    for part, edge in zip(full, _edges(image[from_y:to_y, from_x:to_x]), strict=False):
        part[from_y - area[1] : to_y - area[1], from_x - area[0] : to_x - area[0]] = edge
    cells = _cells(_sums(full), rows + 2 * around, columns + 2 * around)
    best, shift_x, shift_y = max(
        (
            _similarity(
                pattern,
                cells[around + y : around + y + rows, around + x : around + x + columns],
                weight,
            ),
            x,
            y,
        )
        for y in range(-around, around + 1)
        for x in range(-around, around + 1)
    )
    fine = []
    for remembered, line, edge, shift, count in (
        (outline_["px"], full[0].mean(axis=0), cell_width, shift_x, columns),
        (outline_["py"], full[1].mean(axis=1), cell_height, shift_y, rows),
    ):
        fine.append(
            _fine_offset(
                np.frombuffer(base64.b64decode(remembered), np.uint8).astype(np.float32),
                line,
                around * edge,
                shift * edge,
                count * edge,
                edge,
            )
        )
    return best, (fine[0], fine[1])


def _fine_offset(
    remembered: Any, line: Any, rim: float, rough: float, length: float, cell: float
) -> float:
    """Exact to the pixel, along one axis, near the rough place."""
    import numpy as np

    kernel = max(1, round(length / len(remembered)))
    places = np.linspace(0, length, len(remembered), endpoint=False) + (kernel - 1) / 2
    if kernel > 1:
        line = np.convolve(line, np.ones(kernel) / kernel, "same")
    remembered_part = remembered - remembered.mean()
    best = (-2.0, rough)
    for shift in range(-round(1.5 * cell) - 1, round(1.5 * cell) + 2):
        line_part = np.interp(places + rim + rough + shift, np.arange(len(line)), line)
        line_part = line_part - line_part.mean()
        similarity = float((remembered_part * line_part).sum()) / (
            float((remembered_part * remembered_part).sum() * (line_part * line_part).sum()) ** 0.5
            + 1e-6
        ) - 0.0005 * abs(shift)
        best = max(best, (similarity, rough + shift))
    return float(best[1])


def search(
    outline_: dict, image: Any, scales: Iterable[float] = SCALES
) -> tuple[float, tuple[float, float, float, float]] | None:
    """The field anywhere in the window, also smaller or larger.

    (how similar, x, y, width, height), or None: nowhere, or equally good in several places. Takes a
    few tenths of a second, so only if it is no longer at the old place.
    """
    import numpy as np

    pattern, weight = _pattern(outline_)
    rows, columns = pattern.shape
    left_part, top_part, frame_width, frame_height = outline_["rand"]
    sums, hits = _sums(_edges(image)), []
    for scale in scales:
        cell_width, cell_height = frame_width * scale / columns, frame_height * scale / rows
        image_rows, image_columns = (
            round(image.shape[0] / cell_height),
            round(image.shape[1] / cell_width),
        )
        if (
            image_rows < rows - 2
            or image_columns < columns - 2
            or image_rows > 1500
            or image_columns > 1500
        ):
            continue
        # at the rim of the window a cell of it may be missing
        cells = np.pad(_cells(sums, image_rows, image_columns), 3)
        similarities = _similarity_map(pattern, cells, weight)
        y, x = np.unravel_index(int(similarities.argmax()), similarities.shape)
        best = float(similarities[y, x])
        others = similarities.copy()
        others[
            max(0, y - rows // 4 - 1) : y + rows // 4 + 2,
            max(0, x - columns // 4 - 1) : x + columns // 4 + 2,
        ] = -1
        second = float(others.max()) if others.size else -1.0
        hits.append(
            (
                best,
                second,
                (x - 3) * cell_width + left_part * scale,
                (y - 3) * cell_height + top_part * scale,
                scale,
            )
        )
        # a small one is more expensive to search, and a large one still looks similar when it is
        # half beside it
        if (
            best > 0.85
            and best - second > 2 * LEAD
            or best > SAME
            and best - second > 5 * LEAD
            and frame_width * frame_height < 0.02 * image.shape[0] * image.shape[1]
        ):
            break
    if not hits:
        return None
    best, second, x, y, scale = max(hits)
    if best < SAME - 0.15 or best - second < LEAD:
        return None
    field_width, field_height = outline_["feld"]
    candidates = []
    # sizes in between, around the same centre
    for factor in (1.0,) if best > 0.85 else (1.0, 0.94, 0.97, 1.03, 1.06):
        place = (
            x + field_width * scale * (1 - factor) / 2,
            y + field_height * scale * (1 - factor) / 2,
            field_width * scale * factor,
            field_height * scale * factor,
        )
        similarity, (shift_x, shift_y) = compare(outline_, image, place)
        candidates.append(
            (similarity, (place[0] + shift_x, place[1] + shift_y, place[2], place[3]))
        )
    similarity, (left, top, width, height) = max(candidates)
    if similarity < SAME:
        return None
    return similarity, (float(left), float(top), float(width), float(height))


def _similarity_map(pattern: Any, cells: Any, weight: Any) -> Any:
    """The similarity for every position, like _similarity, in one go."""
    import numpy as np

    image_rows, image_columns = cells.shape
    rows, columns = pattern.shape
    shape = [1 << (size - 1).bit_length() for size in (image_rows, image_columns)]
    size = float(weight.sum())
    pattern_part = pattern - float((weight * pattern).sum()) / size
    transformed, squares = np.fft.rfft2(cells, shape), np.fft.rfft2(cells * cells, shape)

    def correlate(transformed_: Any, kernel: Any) -> Any:
        return np.fft.irfft2(transformed_ * np.conj(np.fft.rfft2(kernel, shape)), shape)[
            : image_rows - rows + 1, : image_columns - columns + 1
        ]

    upper, sum_, sum_squares = (
        correlate(transformed, weight * pattern_part),
        correlate(transformed, weight),
        correlate(squares, weight),
    )
    lower = np.sqrt(
        np.maximum(sum_squares - sum_ * sum_ / size, 1e-6)
        * float((weight * pattern_part * pattern_part).sum())
    )
    return np.where(lower > 0.05 * size**0.5, upper / np.maximum(lower, 1e-6), 0.0)


def learn(outline_: dict, image: Any, place: Any) -> dict | None:
    """The same outline after a run that worked: what looks different now belongs to the game and
    not to the field. None: if nothing is left by which to recognise it, it rather does not check
    it at all.
    """
    import numpy as np

    new = outline(image, place)
    if new is None or new["mass"] != outline_["mass"]:
        return outline_
    rows, columns = outline_["mass"]
    old, now, steady = (
        _unpack(outline_["kanten"], rows, columns),
        _unpack(new["kanten"], rows, columns),
        _unpack(outline_["fest"], rows, columns),
    )
    steady = np.where(np.abs(old - now) > 0.2, 0.0, steady)
    return None if _is_bare(old, steady) else outline_ | {"fest": _pack(steady)}
