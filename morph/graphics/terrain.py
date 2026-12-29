"""Surfaces over a plane for the 3D models on the board: a mountain, a loss surface, a membrane, a
potential, two quantities and what becomes of them.

Claude only writes an expression in x and y or a few supporting points [x, y, height], and what lies
on it (paths, points, things) with [x, y]: the program knows the height. Bodies that stand on it or
float above it have coordinates of their own in the same numbers: [x, height, y]. Here this becomes
a mesh of rings (it keeps its size when it turns, and has a round border), one scale for everything
together in which the ups and downs can be seen, the path step by step across the surface, and the
side from which most of it can be seen. A house on a stretched slope keeps its shape and stands as
high above the ground as its numbers say. The drawing is done in web/modell.js, like every other
body.

Pure calculation with numpy, a few milliseconds for each surface; what has been calculated already
is kept.
"""

from __future__ import annotations

import functools
import json
import math
from collections.abc import Callable, Sequence
from typing import Any

import numpy as np

from .curves import ExpressionError, height_over_plane

RINGS, SECTORS = 30, 96  # how fine the mesh is: rings from the middle outwards, corners per ring
# the heights go to the stage as whole numbers, 0 to this; -1: the surface does not exist there
FINE = 10_000
# exponent of the outline |x|^n + |y|^n = 1: 2 is round, the last one almost a rectangle
ROUNDNESSES = (2.0, 2.6, 3.4, 5.0, 9.0, 24.0)
# how high the ups and downs get, measured by the width, if they would be flatter or steeper on
# their own
RELIEF, FLAT, STEEP = 0.46, 0.16, 0.6
# and at most this steep most slopes get: otherwise many waves side by side would look like spikes
SLOPE, MAX_SLOPE = 1.0, 1.7
# if the bodies are this high, measured by the width of the plane, their height and the plane count
# in the same units and they keep their shape. Otherwise (kilometres and metres) they are stretched
# like the surface
SAME_SCALE = (0.003, 4.0)
# nothing is stretched higher than this many times the width together with it, not even what floats
# above it
WHOLE = 0.9
CONTOURS = 12  # about this many contour lines
# downhill: at most this many points can be seen, two of them never closer and never further apart
# than this much of half the diameter
STEPS, MIN_STEP, MAX_STEP = 20, 0.075, 0.26
FINER = 0.025  # how precisely the path behind them is calculated
# almost level: it falls this little over half a diameter, measured by the ups and downs of the
# whole. Perhaps it is a peak or a saddle, perhaps the flat edge before the valley
LEVEL = 0.012
BOTTOM = 1e-4  # what only falls by this little at the end of a path no longer belongs to it
BETWEEN = 8  # the path has this many pieces between two points
# how slanted the view from above onto a surface is; steeper only if more of it can be seen that way
TILTS = ((38.0, 0.0), (50.0, 0.15), (58.0, 0.3))


# paths and places: with these every point counts for itself
SOFT = ("linie", "pfeil", "punkt", "rohr", "bogen")
LOOSE = ("punkt", "linie", "pfeil", "kugel")  # what Claude could also give with [x, y, height]
# what is a place or a length on a body with coordinates of its own
MEASURES = ("punkte", "um", "schritt", "r", "r2", "innen", "dicke", "profil")


class SurfaceError(ValueError):
    pass


def _points_of(points: Any, n: int) -> list[list[float]]:
    return [
        [float(value) for value in point]
        for point in points or ()
        if len(point) == n and all(abs(value) < 1e9 for value in point)
    ]


def _spline(
    supports: list[list[float]], middle: np.ndarray, half: np.ndarray
) -> Callable[[Any, Any], np.ndarray]:
    """The smoothest surface through a few points (thin plate), limited to little more than their
    heights.
    """
    points = np.array(supports)
    places, heights = (points[:, :2] - middle) / half, points[:, 2]
    # the same place twice: the first one
    places, i = np.unique(np.round(places, 9), axis=0, return_index=True)
    heights, count = heights[i], len(places)

    def kernel(d2: Any) -> np.ndarray:
        return np.where(d2 > 0, d2 * np.log(np.maximum(d2, 1e-300)), 0.0)

    matrix = np.zeros((count + 3, count + 3))
    matrix[:count, :count] = kernel(((places[:, None] - places[None]) ** 2).sum(-1))
    matrix[:count, count:] = np.c_[np.ones(count), places]
    matrix[count:, :count] = matrix[:count, count:].T
    weights = np.linalg.lstsq(matrix, np.r_[heights, 0, 0, 0], rcond=1e-10)[0]
    margin = 0.1 * (heights.max() - heights.min())

    def height_at(x: Any, y: Any) -> np.ndarray:
        x, y = np.asarray(x, float), np.asarray(y, float)
        scaled = np.stack([(x - middle[0]) / half[0], (y - middle[1]) / half[1]], -1)
        found = (
            kernel(((scaled[..., None, :] - places) ** 2).sum(-1)) @ weights[:count]
            + weights[count]
            + scaled @ weights[count + 1 :]
        )
        return np.clip(found, heights.min() - margin, heights.max() + margin)

    return height_at


def _round_number(value: float) -> float:
    """The next round number: 1, 2, 2.5 or 5 times a power of ten."""
    power = 10.0 ** math.floor(math.log10(value))
    return min((1, 2, 2.5, 5, 10), key=lambda factor: abs(factor * power - value)) * power


class Terrain:
    """All surfaces of a model in one common scale.

    lying: the places [x, y] of what lies on them; they belong in the picture. things: the bodies
    with coordinates of their own [x, height, y]; they count in this scale too. For each thing:
    punkte, r, auf (the number of the surface it stands on, or -1), weich (a path, not a body) and
    lose (can also mean [x, y, height]).
    """

    def __init__(
        self, surfaces: list[dict], lying: list[list[float]], things: Sequence[dict] = ()
    ) -> None:
        self.functions, corners = [], []
        for surface in surfaces:
            supports, border = (
                _points_of(surface.get("punkte"), 3),
                _points_of(surface.get("punkte"), 2),
            )
            if text := str(surface.get("ausdruck") or "").strip():
                try:
                    self.functions.append(height_over_plane(text))
                except ExpressionError as error:
                    raise SurfaceError(str(error)) from None
                points = (
                    border
                    if len(border) > 1
                    else [point[:2] for point in supports]
                    if len(supports) > 1
                    else [[-1, -1], [1, 1]]
                    if not lying
                    else [*lying, [0, 0]]
                )
                corners += self._range(points, 0.0 if len(border) > 1 else 0.15)
            elif len(supports) >= 3:
                points = self._range([point[:2] for point in supports], 0.12)
                (x0, y0), (x1, y1) = points
                self.functions.append(
                    _spline(
                        supports,
                        np.array([(x0 + x1) / 2, (y0 + y1) / 2]),
                        np.array([(x1 - x0) / 2, (y1 - y0) / 2]),
                    )
                )
                corners += points
            else:
                raise SurfaceError(
                    "flaeche braucht ausdruck in x und y und als punkte zwei Ecken des "
                    "Ausschnitts, oder mindestens drei punkte [x, y, Höhe]"
                )
        (x0, y0), (x1, y1) = self._range(corners, 0.0)

        # Whoever counts the depth as elsewhere in a model, with z towards the viewer, would put
        # everything beside the surface: if that way it lies on it, that is what was meant
        def on_it(sign: float) -> int:
            return sum(
                x0 <= sum(point[0] for point in thing["punkte"]) / len(thing["punkte"]) <= x1
                and y0
                <= sign * sum(point[2] for point in thing["punkte"]) / len(thing["punkte"])
                <= y1
                for thing in [thing for thing in things if not thing["lose"]] or things
            )

        self.y_sign = -1.0 if on_it(-1.0) > on_it(1.0) else 1.0
        lying = [
            *lying,
            *(
                [point[0] + side_x * thing["r"], self.y_sign * point[2] + side_y * thing["r"]]
                for thing in things
                if thing["auf"] >= 0 and not thing["lose"]
                for point in thing["punkte"]
                for side_x in (-1, 1)
                for side_y in (-1, 1)
            ),
        ]
        half_width, half_depth = (x1 - x0) / 2, (y1 - y0) / 2
        # What lies on it should not go beyond the border: if it is only a little outside, the
        # section grows
        for x, y in lying:
            x0, x1, y0, y1 = (
                max(min(x0, x), x0 - 0.5 * half_width),
                min(max(x1, x), x1 + 0.5 * half_width),
                max(min(y0, y), y0 - 0.5 * half_depth),
                min(max(y1, y), y1 + 0.5 * half_depth),
            )
        self.middle, self.half = (
            np.array([(x0 + x1) / 2, (y0 + y1) / 2]),
            np.array([(x1 - x0) / 2, (y1 - y0) / 2]),
        )
        shares = np.abs(
            (np.array(lying or [[self.middle[0], self.middle[1]]]) - self.middle) / self.half
        ).clip(0, 0.985)
        self.roundness = next(
            (
                exponent
                for exponent in ROUNDNESSES
                if (shares**exponent).sum(-1).max() <= 0.93**exponent
            ),
            ROUNDNESSES[-1],
        )
        # The mesh: rings around the middle, in shares of half the diameter
        angles = np.arange(SECTORS) / SECTORS * 2 * np.pi
        radii = (
            np.abs(np.cos(angles)) ** self.roundness + np.abs(np.sin(angles)) ** self.roundness
        ) ** (-1 / self.roundness)
        rings = np.arange(1, RINGS + 1)[:, None] / RINGS
        self.mesh = np.concatenate(
            [
                [[0.0, 0.0]],
                np.stack(
                    [rings * radii * np.cos(angles), rings * radii * np.sin(angles)], -1
                ).reshape(-1, 2),
            ]
        )
        places = self.middle + self.mesh * self.half
        self.limits, every_height = [], []
        for function in self.functions:
            values = function(places[:, 0], places[:, 1])
            if np.isfinite(values).sum() < SECTORS:
                raise SurfaceError(
                    "flaeche: In diesem Ausschnitt gibt es kaum einen Wert. Andere Ecken oder ein "
                    "anderer Ausdruck"
                )
            self.limits.append(self._without_pole(function, places, values))
            every_height.append(np.clip(values, *self.limits[-1]))
        self.low, self.high = (
            min(np.nanmin(values) for values in every_height),
            max(np.nanmax(values) for values in every_height),
        )
        # The scale, one for everything: if it fits as it is, the numbers count as Claude wrote
        # them. Otherwise the plane becomes 100 wide, and the height so that the ups and downs can
        # be seen
        things = [
            thing
            for thing in things
            if not (thing["lose"] and self.matches(max(thing["auf"], 0), thing["punkte"]))
        ]
        half_width, half_depth = self.half
        depth_scale = (
            1.0 if 0.4 <= half_depth / half_width <= 2.5 else 0.8 * half_width / half_depth
        )
        width, rise = 2 * max(half_width, half_depth * depth_scale), self.high - self.low
        thing_heights = [
            max(point[1] for point in thing["punkte"])
            - min(point[1] for point in thing["punkte"])
            + 2 * thing["r"] * thing["lose"]
            for thing in things
            if not thing["weich"]
        ]
        self.keeps_shape = (
            bool(thing_heights)
            and max(rise / width, *(thing_height / width for thing_height in thing_heights))
            <= SAME_SCALE[1]
            and max(thing_heights) >= SAME_SCALE[0] * width
        )
        depth_scale = 1.0 if self.keeps_shape else depth_scale
        width = 2 * max(half_width, half_depth * depth_scale)
        low, high = (self.low, self.high) if self.keeps_shape else self._whole_height(things)
        # how steep it is if nothing is stretched
        slope = max(
            (
                self._slope(function, limits, width, depth_scale)
                for function, limits in zip(self.functions, self.limits, strict=False)
            ),
            default=0.0,
        )
        is_good = (
            rise <= 1e-9 * width or FLAT <= rise / width <= STEEP and slope <= MAX_SLOPE
        ) and high - low <= WHOLE * width
        if (
            is_good
            and depth_scale == 1.0
            and max(np.abs(places).max(), abs(low), abs(high)) < 1e5
            and width > 1e-3
        ):
            # per unit in x, height and y; and what is 0 there
            self.scale, self.origin = np.array([1.0, 1.0, 1.0]), np.zeros(3)
        else:
            scale = 100 / width
            self.scale = np.array(
                [
                    scale,
                    scale
                    if is_good
                    else scale
                    * min(
                        RELIEF * width / max(rise, 1e-300),
                        SLOPE / max(slope, 1e-300),
                        WHOLE * width / max(high - low, 1e-300),
                    ),
                    scale * depth_scale,
                ]
            )
            self.origin = np.array([self.middle[0], (self.low + self.high) / 2, self.middle[1]])
        self.width = float(width * self.scale[0])
        self.decimals = max(0, 5 - math.floor(math.log10(self.width)))
        self.heights = every_height

    def _whole_height(self, things: list[dict]) -> tuple[float, float]:
        """From where to where everything together reaches.

        What stands on a surface counts from there: its own height is only put right by assembly.py,
        and the scale should not change because of that.
        """
        low, high = self.low, self.high
        for thing in things:
            heights = [point[1] for point in thing["punkte"]]
            if thing["auf"] >= 0:
                below = self.height(
                    thing["auf"],
                    self.contains(
                        [[point[0], self.y_sign * point[2]] for point in thing["punkte"]]
                    ),
                )
                high = max(
                    high,
                    (float(np.nanmin(below)) if np.isfinite(below).any() else self.high)
                    + max(heights)
                    - min(heights),
                )
            else:
                low, high = min(low, *heights), max(high, *heights)
        return low, high

    def matches(self, number: int, points: Any) -> bool:
        """Are these places [x, y, height] on this surface?"""
        places = np.asarray(points, float)
        close = np.abs(self.height(number, places[:, :2]) - places[:, 2]) <= 0.03 * max(
            self.high - self.low, 1e-9
        )
        return bool(
            close.all() and (np.abs((places[:, :2] - self.middle) / self.half) <= 1.05).all()
        )

    @staticmethod
    def _range(points: Sequence, margin: float) -> list[list[float]]:
        xs, ys = [point[0] for point in points], [point[1] for point in points]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        width, depth = x1 - x0, y1 - y0
        width, depth = width or depth or 2.0, depth or width or 2.0
        middle_x, middle_y = (x0 + x1) / 2, (y0 + y1) / 2
        return [
            [middle_x - width * (0.5 + margin), middle_y - depth * (0.5 + margin)],
            [middle_x + width * (0.5 + margin), middle_y + depth * (0.5 + margin)],
        ]

    def _slope(
        self,
        function: Callable[[Any, Any], Any],
        limits: tuple[float, float],
        width: float,
        depth_scale: float,
    ) -> float:
        """How steep nine tenths of the surface are at most (height per way)."""
        shares = np.linspace(-0.95, 0.95, 40)
        x, y = np.meshgrid(
            self.middle[0] + shares * self.half[0], self.middle[1] + shares * self.half[1]
        )
        along_y, along_x = np.gradient(
            np.clip(function(x, y), *limits), y[:, 0] * depth_scale, x[0]
        )
        slopes = np.hypot(along_y, along_x)
        return (
            float(np.quantile(slopes[np.isfinite(slopes)], 0.9))
            if np.isfinite(slopes).any()
            else 0.0
        )

    def _without_pole(
        self, function: Callable[[Any, Any], Any], places: np.ndarray, heights: np.ndarray
    ) -> tuple[float, float]:
        """Between which heights the surface is shown.

        If it goes to infinity somewhere (1/r), there would only be a spike to see; a narrow peak
        stays whole.
        """
        valid = heights[np.isfinite(heights)]
        low, high = float(valid.min()), float(valid.max())
        if high - low <= 0:
            return low, high
        limits = []
        for extreme, limit, sign in (
            (np.nanargmin(heights), low, -1),
            (np.nanargmax(heights), high, 1),
        ):
            nearby = np.linspace(-1, 1, 21) * 1.2 / RINGS
            x, y = np.meshgrid(
                places[extreme][0] + nearby * self.half[0],
                places[extreme][1] + nearby * self.half[1],
            )
            closer = function(x, y)
            further = sign * (
                np.nanmax(sign * closer) if np.isfinite(closer).any() else sign * limit
            )
            if abs(further - limit) > 0.35 * (high - low) or abs(limit) >= 1e8:
                limit = float(np.quantile(valid, 0.985 if sign > 0 else 0.015))
            limits.append(limit)
        return min(limits), max(limits)

    # -- from the plane into the model ------------------------------------------------------------
    def height(self, number: int, points: Any) -> np.ndarray:
        """The height at the places [x, y], as Claude wrote it."""
        points = np.asarray(points, float)
        return np.clip(self.functions[number](points[..., 0], points[..., 1]), *self.limits[number])

    def place(self, number: int, points: Any) -> list[list[float]]:
        """Places on the surface in the coordinates of the model: x to the right, y upwards, and the
        y of the plane to the back.
        """
        points = np.asarray(points, float).reshape(-1, 2)
        heights = self.height(number, points)
        heights = np.where(np.isfinite(heights), heights, self.low)
        placed = (
            (np.stack([points[:, 0], heights, points[:, 1]], -1) - self.origin)
            * self.scale
            * [1, 1, -1]
        )
        return [[round(float(value), self.decimals) + 0.0 for value in point] for point in placed]

    def offset(self, number: int, points: Any) -> np.ndarray:
        """Above the places [x, y]: where in the model is the height 0 of a body that keeps its
        shape? So it stands as high above the ground as in Claude's numbers.
        """
        heights = self.height(number, self.contains(points))
        heights = np.where(np.isfinite(heights), heights, self.low)
        return (heights - self.origin[1]) * self.scale[1] - heights * self.scale[0]

    def to_model(
        self, points: Any, number: int = 0, offset: float | None = None
    ) -> list[list[float]]:
        """Places [x, height, y] as Claude wrote them, in the coordinates of the model.

        offset: the same for all, otherwise the ground below each one counts.
        """
        points = np.asarray(points, float).reshape(-1, 3)
        placed = (points * [1, 1, self.y_sign] - self.origin) * self.scale * [1, 1, -1]
        if self.keeps_shape:
            placed[:, 1] = points[:, 1] * self.scale[0] + (
                self.offset(number, points[:, [0, 2]] * [1, self.y_sign])
                if offset is None
                else offset
            )
        rounded: list[list[float]] = (np.round(placed, self.decimals + 2) + 0.0).tolist()
        return rounded

    def from_model(
        self, placed: Any, number: int = 0, offset: float | None = None
    ) -> list[list[float]]:
        """And back."""
        placed = np.asarray(placed, float).reshape(-1, 3)
        points = (placed * [1, 1, -1] / self.scale + self.origin) * [1, 1, self.y_sign]
        if self.keeps_shape:
            points[:, 1] = (
                placed[:, 1]
                - (
                    self.offset(number, points[:, [0, 2]] * [1, self.y_sign])
                    if offset is None
                    else offset
                )
            ) / self.scale[0]
        return [[float(f"{value:.7g}") + 0.0 for value in point] for point in points]

    def outline(self) -> list[list[float]]:
        """A few points of all surfaces, complete at the border: this is how large what can be seen
        is.
        """
        mesh = self.middle + np.concatenate([self.mesh[::5], self.mesh[-SECTORS:]]) * self.half
        return [
            point for number in range(len(self.functions)) for point in self.place(number, mesh)
        ]

    def on_plane(self, x: float, z: float) -> list[float]:
        """The other way round: above which place [x, y] is this in the model?"""
        return [x / self.scale[0] + self.origin[0], -z / self.scale[2] + self.origin[2]]

    def contains(self, points: Any) -> list[list[float]]:
        """What lies beyond the border moves up to it."""
        shares = (np.asarray(points, float).reshape(-1, 2) - self.middle) / self.half
        distance = (np.abs(shares) ** self.roundness).sum(-1) ** (1 / self.roundness)
        moved: list[list[float]] = (
            self.middle
            + shares * np.minimum(1, 0.985 / np.maximum(distance, 1e-9))[:, None] * self.half
        ).tolist()
        return moved

    def surface(self, number: int, part: dict) -> dict:
        """The finished part: the box around it, the heights on the rings, the contour lines."""
        heights, span = self.heights[number], self.high - self.low
        whole = [
            -1
            if not np.isfinite(value)
            else round((value - self.low) / span * FINE)
            if span > 0
            else 0
            for value in heights
        ]
        corners = [
            [
                (value - origin) * scale
                for value, origin, scale in zip(corner, self.origin, self.scale, strict=False)
            ]
            for corner in (
                (self.middle[0] - self.half[0], self.low, self.middle[1] - self.half[1]),
                (self.middle[0] + self.half[0], self.high, self.middle[1] + self.half[1]),
            )
        ]
        # the y of the plane points to the back
        points = [
            [corners[0][0], corners[0][1], -corners[1][2]],
            [corners[1][0], corners[1][1], -corners[0][2]],
        ]
        step = _round_number(span / CONTOURS) if span > 1e-9 * max(abs(self.high), 1e-9) else 0.0
        return {
            **{
                key: value
                for key, value in part.items()
                if key
                not in (
                    "r",
                    "r2",
                    "innen",
                    "profil",
                    "mal",
                    "schritt",
                    "um",
                    "an",
                    "seite",
                    "von",
                    "nach",
                )
            },
            "eben": part.get("punkte") or [],
            "punkte": [
                [round(float(value), self.decimals) + 0.0 for value in point] for point in points
            ],
            "hoehen": whole,
            "rund": self.roundness,
            "dicke": round(abs(float(part.get("dicke") or 0.022 * self.width)), self.decimals),
            **(
                {
                    "linien": [
                        round(float(step * self.scale[1]), self.decimals + 2),
                        round(float(-self.origin[1] * self.scale[1]), self.decimals),
                    ]
                }
                if step
                else {}
            ),
        }

    # -- paths ------------------------------------------------------------------------------------
    @functools.lru_cache(maxsize=16)  # noqa: B019  as long as the terrain is there
    def _downhill(self, number: int, start: tuple) -> list[list[float]]:
        rise, delta = max(self.high - self.low, 1e-12), 1e-3
        cross = np.array([[0, 0], [delta, 0], [-delta, 0], [0, delta], [0, -delta]])

        def height_of(place: Any) -> Any:
            return self.height(number, self.middle + np.asarray(place) * self.half) / rise

        def steepness_at(place: Any) -> tuple[Any, np.ndarray]:  # height and slope
            heights = height_of(place + cross)
            return heights[0], np.array([heights[1] - heights[2], heights[3] - heights[4]]) / (
                2 * delta
            )

        def distance_out(place: Any) -> float:
            return float((np.abs(place) ** self.roundness).sum() ** (1 / self.roundness))

        first_place = (np.array(self.contains(start)[0]) - self.middle) / self.half
        if not np.isfinite(height_of(first_place)):
            return [list(start)]
        angles = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        around = 0.04 * np.stack([np.cos(angles), np.sin(angles)], -1)

        # exactly on a peak or saddle: to where it goes down first; None: it is a valley, or equally
        # steep all around
        def way_down(place: np.ndarray, height: float, slope: np.ndarray) -> np.ndarray | None:
            heights = np.where(np.isfinite(values := height_of(place + around)), values, np.inf)
            return (
                place + around[heights.argmin()]
                if heights.min() < height - 0.06 * float(np.hypot(*slope)) - 1e-4
                else None
            )

        place, path, step, (height, slope) = (
            first_place,
            [first_place],
            FINER,
            steepness_at(first_place),
        )
        slopes = [float(np.hypot(*slope))]
        for _ in range(300):
            if not np.isfinite(slope).all():
                break
            steepness = float(np.hypot(*slope))
            if steepness < LEVEL and (next_place := way_down(place, height, slope)) is not None:
                if distance_out(next_place) > 0.985:
                    break
                if len(path) == 1:  # it does not begin on the peak itself
                    path.clear()
                    slopes.clear()
                next_height, next_slope = steepness_at(next_place)
            elif steepness < 1e-9:  # completely level
                break
            else:  # also where it hardly falls: before the valley there is often a flat edge
                next_place = place - slope / steepness * step
                # it flows over the border: up to there
                if distance_out(next_place) > 0.985 or not np.isfinite(height_of(next_place)):
                    share = next(
                        (
                            share
                            for share in np.linspace(1, 0, 21)
                            if distance_out(place + share * (next_place - place)) <= 0.985
                            and np.isfinite(height_of(place + share * (next_place - place)))
                        ),
                        0.0,
                    )
                    path.append(place + share * (next_place - place))
                    slopes.append(steepness)
                    break
                next_height, next_slope = steepness_at(next_place)
                # in a narrow channel it goes to and fro: what cancels out is dropped, what remains
                # is the direction of the channel
                if next_height > height - 1e-9 or slope @ next_slope < 0:
                    turned = -(
                        slope / steepness + next_slope / max(float(np.hypot(*next_slope)), 1e-12)
                    )
                    next_place = place + turned / max(float(np.hypot(*turned)), 1e-12) * step
                    next_height, next_slope = steepness_at(next_place)
                    if (
                        np.hypot(*turned) < 0.02
                        or distance_out(next_place) > 0.985
                        or not next_height < height - 1e-9
                    ):
                        step /= 2
                        if step < 0.003:  # at the bottom
                            break
                        continue
            path.append(next_place)
            slopes.append(float(np.hypot(*next_slope)))
            place, height, slope = next_place, next_height, next_slope
        heights = height_of(np.array(path))
        # otherwise it would slide about a little in the valley itself
        end = (
            next(
                (i for i, next_height in enumerate(heights) if next_height - heights[-1] <= BOTTOM),
                0,
            )
            + 1
        )
        path, slopes = path[:end], slopes[:end]
        # Where it is steep it takes large steps, where it gets flat small ones; they are never so
        # close that a bar would be seen instead of points
        per_slope, distance = MAX_STEP / max(*slopes, 1e-9), MIN_STEP
        while True:
            kept, length = path[:1], 0.0
            for i in range(1, len(path)):
                length += float(np.hypot(*(path[i] - path[i - 1])))
                if (
                    length >= min(max(slopes[i] * per_slope, distance), max(MAX_STEP, distance))
                    and np.hypot(*(path[i] - path[-1])) >= distance
                ):
                    kept.append(path[i])
                    length = 0.0
            kept += path[1:][-1:]
            if len(kept) <= STEPS:
                return [(self.middle + next_place * self.half).tolist() for next_place in kept]
            distance *= 1.15

    def downhill(self, number: int, start: Sequence[float]) -> list[list[float]]:
        """From a place on, step by step down the steepest slope, like water, a ball or a network
        that learns: the flatter it gets, the shorter the steps.
        """
        return self._downhill(number, tuple(float(value) for value in start))

    def path(self, number: int, nodes: Sequence) -> list[list[float]]:
        """Curved through these points, on the surface everywhere, in the coordinates of the model:
        BETWEEN pieces between every two.
        """
        given = np.array(nodes, float)
        padded = np.concatenate([given[:1], given, given[-1:]])
        found = []
        for i in range(len(given) - 1):
            before, begin, finish, after = padded[i : i + 4]
            shares = np.arange(BETWEEN)[:, None] / BETWEEN
            found.append(
                0.5
                * (
                    2 * begin
                    + (finish - before) * shares
                    + (2 * before - 5 * begin + 4 * finish - after) * shares**2
                    + (3 * begin - before - 3 * finish + after) * shares**3
                )
            )
        return self.place(number, self.contains(np.concatenate([*found, given[-1:]])))

    # -- where to look from -----------------------------------------------------------------------
    def _model_height(self, number: int, x: Any, z: Any) -> np.ndarray:
        """Height of the surface in the model above (x, z), read from the mesh; -inf beside it."""
        share_x, share_y = (
            ((x / self.scale[0] + self.origin[0]) - self.middle[0]) / self.half[0],
            ((-z / self.scale[2] + self.origin[2]) - self.middle[1]) / self.half[1],
        )
        distance = (np.abs(share_x) ** self.roundness + np.abs(share_y) ** self.roundness) ** (
            1 / self.roundness
        )
        ring, sector = (
            np.clip(np.round(distance * RINGS).astype(int), 0, RINGS),
            np.round(np.arctan2(share_y, share_x) / (2 * np.pi) * SECTORS).astype(int) % SECTORS,
        )
        heights = self.heights[number][np.where(ring > 0, 1 + (ring - 1) * SECTORS + sector, 0)]
        return np.where(
            (distance <= 1) & np.isfinite(heights),
            (heights - self.origin[1]) * self.scale[1],
            -np.inf,
        )

    # the view of the same image, as long as the terrain is there
    @functools.lru_cache(maxsize=4)  # noqa: B019
    def _view(self, question: str) -> list[float]:
        return self._find_view(*json.loads(question))

    def view(self, paths: list, places: list) -> list[float]:
        return self._view(json.dumps([paths, places]))

    def _find_view(self, paths: list[list[list[float]]], places: list[list[float]]) -> list[float]:
        """(turn, tilt) in degrees: so no mountain hides what it is about, and a path runs across
        the picture from left to right, as people read: downhill from top to bottom, uphill from
        bottom to top.
        """
        mesh = self.middle + self.mesh[1::13] * self.half
        ground = np.concatenate(
            [np.array(self.place(number, mesh)) for number in range(len(self.functions))]
        )
        on_paths, marked = (
            np.array(
                [point for path in paths for point in path[:: max(len(path) // 24, 1)]]
            ).reshape(-1, 3),
            np.array(places).reshape(-1, 3),
        )
        every, best_score, choice = (
            np.concatenate([ground, on_paths, marked]),
            -1e9,
            [-32.0, TILTS[0][0]],
        )
        # what has a name matters most
        groups = [
            (slice(0, len(ground)), 1.0),
            (slice(len(ground), len(ground) + len(on_paths)), 2.0),
            (slice(len(ground) + len(on_paths), None), 2.5),
        ]
        lift, distances = self.width * 0.012, np.linspace(0.025, 1.0, 24)[:, None] * self.width
        for degrees in range(-180, 180, 15):
            turn = math.radians(degrees)
            xs = (every[:, 0] * math.cos(turn) + every[:, 2] * math.sin(turn)) / self.width
            across = -0.0004 * abs(degrees + 32) + (
                0.5 * float(np.ptp(xs[len(ground) :])) if len(every) > len(ground) else 0.0
            )
            across += sum(
                0.5
                / len(paths)
                * float(
                    (path[-1][0] - path[0][0]) * math.cos(turn)
                    + (path[-1][2] - path[0][2]) * math.sin(turn)
                )
                / self.width
                for path in paths
            )
            for tilt, cost in TILTS:
                tilt_radians = math.radians(tilt)
                # the way up in the picture, and the way towards the viewer
                upwards = [
                    math.sin(tilt_radians) * math.sin(turn),
                    math.cos(tilt_radians),
                    -math.sin(tilt_radians) * math.cos(turn),
                ]
                towards = [
                    -math.cos(tilt_radians) * math.sin(turn),
                    math.sin(tilt_radians),
                    math.cos(tilt_radians) * math.cos(turn),
                ]
                rays = (
                    every[None] + np.array([0, lift, 0]) + distances[..., None] * np.array(towards)
                )
                is_free = ~np.any(
                    [
                        (self._model_height(number, rays[..., 0], rays[..., 2]) > rays[..., 1]).any(
                            0
                        )
                        for number in range(len(self.functions))
                    ],
                    0,
                )
                score = (
                    across
                    - cost
                    + sum(
                        0.9
                        / len(paths)
                        * float(np.dot(np.subtract(path[0], path[-1]), upwards))
                        / self.width
                        * (1 if path[0][1] >= path[-1][1] else -1)
                        for path in paths
                    )
                    + sum(
                        weight * float(is_free[group].mean())
                        for group, weight in groups
                        if is_free[group].size
                    )
                )
                if score > best_score:
                    best_score, choice = score, [float(degrees), tilt]
        return choice


def height_in_mesh(surface: dict, x: float, z: float) -> float | None:
    """The height of a finished surface above a place in the model; None: it is not there."""
    (x0, y0, z0), (x1, y1, z1) = surface["punkte"]
    share_x, share_y = (2 * x - x0 - x1) / ((x1 - x0) or 1), -(2 * z - z0 - z1) / ((z1 - z0) or 1)
    distance = (abs(share_x) ** surface["rund"] + abs(share_y) ** surface["rund"]) ** (
        1 / surface["rund"]
    )
    if distance > 1 + 1e-9:
        return None
    ring, sector = (
        min(distance, 1.0) * RINGS,
        (math.atan2(share_y, share_x) / (2 * math.pi) % 1.0) * SECTORS,
    )

    def corner(i: int, j: int) -> float:
        return float(surface["hoehen"][1 + (i - 1) * SECTORS + j % SECTORS if i else 0])

    i, j = min(int(ring), RINGS - 1), int(sector)
    heights = [corner(i, j), corner(i, j + 1), corner(i + 1, j), corner(i + 1, j + 1)]
    if min(heights) < 0:
        return None
    share_out, share_round = ring - i, sector - j
    height: float = y0 + (y1 - y0) / FINE * (
        (1 - share_out) * ((1 - share_round) * heights[0] + share_round * heights[1])
        + share_out * ((1 - share_round) * heights[2] + share_round * heights[3])
    )
    return height


@functools.lru_cache(maxsize=24)
def _terrain(raw: str) -> Terrain:
    return Terrain(*json.loads(raw))


def _lies_on(part: dict) -> bool:
    """Only [x, y] given: this lies on the surface."""
    points = part.get("punkte") or ()
    return (
        part.get("art") != "flaeche"
        and "eben" not in part
        and "selbst" not in part
        and bool(points)
        and all(len(point) == 2 for point in points)
    )


class Overlay:
    """What lies or stands on which surface in a model.

    Without a surface (land None) every part stays as it is.
    """

    def __init__(self, parts: list[dict]) -> None:
        self.number_of = {
            id(part): i
            for i, part in enumerate(
                part for part in parts if part.get("art") == "flaeche" and "hoehen" not in part
            )
        }
        self.names = [
            str(part.get("text") or "").strip().lower()
            for part in parts
            if id(part) in self.number_of
        ]
        self.terrain: Any = None  # Terrain, if there is a surface
        self.paths: list[list] = []
        self.places: list[list[float]] = []
        self.hints: list[str] = []
        if self.number_of:
            surfaces = [
                {key: part[key] for key in ("ausdruck", "punkte") if part.get(key)}
                for part in parts
                if id(part) in self.number_of
            ]
            self.terrain = _terrain(
                json.dumps(
                    [
                        surfaces,
                        [
                            point
                            for part in parts
                            if _lies_on(part)
                            for point in _points_of(part["punkte"], 2)
                        ],
                        [thing for part in parts if (thing := self._thing(part))],
                    ]
                )
            )
        self.group(parts)

    def group(self, parts: list[dict]) -> None:
        """What touches belongs together: wall, roof and chimney keep their position to each other
        on the slope, and for all of them the ground below their middle counts. Whether the parts
        are in the scale of the model already can be seen by selbst.
        """
        self.offsets: dict[int, float] = {}
        heaps: list[list] = []
        for part in parts if self.terrain is not None and self.terrain.keeps_shape else ():
            if (
                part["art"] in SOFT
                or part.get("von")
                or part.get("nach")
                or not ("selbst" in part or self.is_free(part))
                or (thing := self._thing(part)) is None
            ):
                continue
            box = [
                [
                    choose(point[axis] for point in thing["punkte"]) + sign * thing["r"]
                    for axis in range(3)
                ]
                for choose, sign in ((min, -1), (max, 1))
            ]
            heap: list = [box, [part]]
            margin = (
                0.004
                * self.terrain.width
                / (1 if "selbst" in part else float(self.terrain.scale[0]))
            )
            for other in [
                other
                for other in heaps
                if all(
                    other[0][0][axis] <= box[1][axis] + margin
                    and box[0][axis] <= other[0][1][axis] + margin
                    for axis in range(3)
                )
            ]:
                heaps.remove(other)
                heap = [
                    [
                        list(map(min, heap[0][0], other[0][0])),
                        list(map(max, heap[0][1], other[0][1])),
                    ],
                    heap[1] + other[1],
                ]
            heaps.append(heap)
        for (low, high), members in heaps:
            x, z, is_in_model, width, terrain = (
                (low[0] + high[0]) / 2,
                (low[2] + high[2]) / 2,
                "selbst" in members[0],
                max(high[0] - low[0], high[2] - low[2]),
                self.terrain,
            )
            # a lake: its surface is a height in the terrain, and the shore is where the terrain is
            # that high
            if (
                high[1] - low[1] <= 0.1 * width
                and width >= 0.25 * terrain.width / (1 if is_in_model else float(terrain.scale[0]))
                and all(self._rests_on(part) < 0 for part in members)
            ):
                water_level = (
                    high[1] / float(terrain.scale[1]) + float(terrain.origin[1])
                    if is_in_model
                    else high[1]
                )
                shift = float(
                    (water_level - terrain.origin[1]) * terrain.scale[1]
                    - water_level * terrain.scale[0]
                )
            else:
                shift = float(
                    terrain.offset(
                        max(0, *map(self._rests_on, members)),
                        [terrain.on_plane(x, z) if is_in_model else [x, terrain.y_sign * z]],
                    )[0]
                )
            self.offsets |= {id(part): round(shift, 9) for part in members}

    def _rests_on(self, part: dict) -> int:
        """The number of the surface it is attached to according to an, otherwise -1."""
        return (
            self.names.index(wanted)
            if (wanted := self._attached_to(part)) and wanted in self.names
            else -1
        )

    def _which(self, part: dict) -> int:
        return self.names.index(wanted) if (wanted := self._attached_to(part)) in self.names else 0

    @staticmethod
    def _attached_to(part: dict) -> str:
        return str(part.get("an") or "").strip().lower()

    def _thing(self, part: dict) -> dict | None:
        """A body with coordinates of its own, as much of it as the scale has to know: the corners
        of its box including repetitions.
        """
        points = [
            [*map(float, point), 0.0][:3]
            for point in part.get("punkte") or ()
            if len(point) in (2, 3) and all(abs(value) < 1e9 for value in point)
        ]
        if part.get("art") == "flaeche" or "eben" in part or not points or _lies_on(part):
            return None
        is_loose, radius = (
            part.get("art") in LOOSE,
            max(abs(float(part.get(key) or 0)) for key in ("r", "r2")),
        )
        if not is_loose:
            reach = [
                float(value) * (min(max(int(part.get("mal") or 1), 1), 60) - 1)
                for value in [*(part.get("schritt") or ()), 0, 0, 0][:3]
            ]
            low, high = (
                [
                    choose(choose(point[k], point[k] + reach[k]) for point in points)
                    for k in range(3)
                ]
                for choose in (min, max)
            )
            points = [
                [x, y, z]
                for x in (low[0], high[0])
                for z in (low[2], high[2])
                for y in (low[1], high[1])
            ]
        return {
            "punkte": points,
            "r": radius,
            "auf": self._rests_on(part),
            "weich": part.get("art") in SOFT,
            "lose": is_loose,
        }

    def lies_on(self, part: dict) -> bool:
        return self.terrain is not None and (_lies_on(part) or self._with_height(part) is not None)

    def _with_height(self, part: dict) -> dict | None:
        """If Claude gave the height [x, y, height] of a place as well and it is right, then it lies
        there: read as coordinates in space it would float somewhere beside it.
        """
        points = part.get("punkte") or ()
        if (
            part.get("art") not in LOOSE
            or "eben" in part
            or "selbst" in part
            or not points
            or len(_points_of(points, 3)) != len(points)
            or not self.terrain.matches(self._which(part), points)
        ):
            return None
        return {**part, "punkte": [[float(value) for value in point[:2]] for point in points]}

    def is_free(self, part: dict) -> bool:
        """Does it have coordinates of its own [x, height, y], or does it only get them (von,
        nach)?
        """
        return (
            self.terrain is not None
            and "selbst" not in part
            and "eben" not in part
            and id(part) not in self.number_of
            and part.get("art") != "flaeche"
            and not self.lies_on(part)
        )

    def is_carried(self, part: dict) -> bool:
        """Does it stand in space with coordinates of its own and say that it is attached to a
        surface?
        """
        return (
            self.terrain is not None
            and not self.lies_on(part)
            and id(part) not in self.number_of
            and self._rests_on(part) >= 0
        )

    def _converted(self, part: dict, forward: bool, like: dict | None = None) -> dict:
        """All places and lengths of a body into the scale of the surface or back.

        Thicknesses count as they would on the plane. like: the part whose group it belongs to.
        """
        terrain, convert, number, offset = (
            self.terrain,
            self.terrain.to_model if forward else self.terrain.from_model,
            max(self._rests_on(part), 0),
            self.offsets.get(id(part if like is None else like)),
        )
        scale, height_scale = (
            float(terrain.scale[0]),
            float(terrain.scale[0 if terrain.keeps_shape else 1]),
        )
        # a plate usually lies flat: its thickness is a height
        per_length, per_thickness = (
            scale if forward else 1 / scale,
            min(scale, height_scale) if forward else 1 / min(scale, height_scale),
        )

        def times(value: float, factor: float) -> float:
            return float(f"{float(value) * factor:.7g}")

        found = {
            key: convert(
                [[*map(float, point), 0.0][:3] for point in part[key] if len(point) in (2, 3)],
                number,
                offset,
            )
            for key in ("punkte", "um")
            if part.get(key)
        }
        if part.get("schritt"):
            step, count = (
                [*map(float, part["schritt"]), 0.0, 0.0, 0.0][:3],
                min(int(part.get("mal") or 1), 60) - 1,
            )
            # a row of masts on a slope: every one stands on the ground
            if (
                forward
                and terrain.keeps_shape
                and self._rests_on(part) >= 0
                and count > 0
                and part.get("punkte")
            ):
                point = [*map(float, part["punkte"][0]), 0.0][:3]
                begin, finish = terrain.to_model(
                    [
                        point,
                        [
                            value + stride * count
                            for value, stride in zip(point, step, strict=False)
                        ],
                    ],
                    number,
                )
                found["schritt"] = [
                    (stride - value) / count for value, stride in zip(begin, finish, strict=False)
                ]
            else:
                found["schritt"] = [
                    times(value, factor)
                    for value, factor in zip(
                        step,
                        (
                            per_length,
                            height_scale if forward else 1 / height_scale,
                            -terrain.y_sign * float(terrain.scale[2])
                            if forward
                            else -terrain.y_sign / float(terrain.scale[2]),
                        ),
                        strict=False,
                    )
                ]
        found |= {
            key: times(
                part[key],
                per_thickness
                if key == "dicke" and part.get("art") in ("platte", "vieleck")
                else per_length,
            )
            for key in ("r", "r2", "innen", "dicke")
            if part.get(key)
        }
        return found | (
            {
                "profil": [
                    [point[0], times(point[1], per_length)] if len(point) == 2 else point
                    for point in part["profil"]
                ]
            }
            if part.get("profil")
            else {}
        )

    def to_model(self, part: dict, like: dict | None = None) -> dict:
        """A body with coordinates of its own in the scale of the surface: everything is where its
        numbers say. selbst: as Claude gave it.
        """
        return (
            {
                **part,
                **self._converted(part, True, like),
                "selbst": {key: part[key] for key in MEASURES if key in part},
            }
            if self.is_free(part)
            else part
        )

    def from_model(self, part: dict) -> dict:
        """And back into Claude's numbers."""
        return {
            key: value
            for key, value in {**part, **self._converted(part, False)}.items()
            if key != "selbst"
        }

    def finished(self, part: dict) -> dict:
        """The part with coordinates of the model. eben: as Claude gave it."""
        if self.terrain is None:
            return part
        if (number := self.number_of.get(id(part))) is not None:
            return dict(self.terrain.surface(number, part))
        if self.is_free(part) or "selbst" in part:
            part = self.to_model(part)
            # this should be seen as well
            if part.get("art") not in ("linie", "pfeil") and len(
                points := _points_of(part.get("punkte"), 3)
            ):
                self.places.append(
                    [sum(point[k] for point in points) / len(points) for k in range(3)]
                )
            return part
        part = self._with_height(part) or part
        number, points = self._which(part), self.terrain.contains(_points_of(part.get("punkte"), 2))
        if not points:
            return part
        # like the plane it lies on
        measures = {
            key: round(abs(float(part[key])) * float(self.terrain.scale[0]), self.terrain.decimals)
            for key in ("r", "r2")
            if part.get(key)
        }
        if part["art"] in ("linie", "pfeil", "rohr", "bogen"):
            nodes = self.terrain.downhill(number, points[0]) if len(points) == 1 else points
            if len(nodes) > 1:
                path = self.terrain.path(number, nodes)
                self.paths.append(path)
                return {**part, **measures, "eben": part["punkte"], "punkte": path}
            # This path does not exist: only a point is put there, everything else stays, and Claude
            # is told
            self.hints.append(
                f"{part['art']} «{part.get('text') or 'ohne Namen'}»: Von "
                f"[{part['punkte'][0][0]:g}, {part['punkte'][0][1]:g}] aus geht es nirgends "
                f"hinunter, dort steht darum kein Weg. Er braucht einen anderen Anfang oder "
                f"mehrere punkte."
            )
            return {
                "art": "punkt",
                "eben": part["punkte"],
                "punkte": self.terrain.place(number, points),
            }
        places = self.terrain.place(number, points)
        radius = measures.get("r", 0.0) if part["art"] in ("kugel", "kreis", "punkt") else 0.0
        # if the top of it can be seen, it can be seen
        self.places += [[x, y + 2 * radius, z] for x, y, z in places[:1]]
        return {
            **part,
            **measures,
            "eben": part["punkte"],
            "punkte": [[x, round(y + radius, self.terrain.decimals), z] for x, y, z in places],
        }

    def height_below(self, part: dict, box: Sequence) -> float:
        """How high the surface is below a thing with this box: the lowest point below its outline,
        so that nothing hangs in the air.
        """
        (x0, _, z0), (x1, _, z1) = box
        places = self.terrain.contains(
            [
                self.terrain.on_plane(x, z)
                for x, z in ((x0, z0), (x1, z0), (x0, z1), (x1, z1), ((x0 + x1) / 2, (z0 + z1) / 2))
            ]
        )
        return float(min(point[1] for point in self.terrain.place(self._which(part), places)))

    def view(self) -> list[float]:
        return list(self.terrain.view(self.paths, self.places))
