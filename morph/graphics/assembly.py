"""Puts a 3D model together: a language model is bad at placing many parts in space, so Claude only
says what a part is attached to (an, seite) or what a pipe connects (von, nach), and the program
moves it there flush.

Pure calculation, a few milliseconds for each model. Without these entries everything stays where it
is, with one exception: if a scene stands on a ground, what floats just above it sinks onto it, and
pipes that end just before a part reach up to it. Planets, atoms, machines, clouds and air bubbles
have no such ground or float higher: they stay untouched. If in doubt nothing is moved.
"""

from __future__ import annotations

import contextlib
import copy
import math
import re
from collections.abc import Callable, Iterator, Sequence
from typing import Any

from ..overlay.board import BoardError, body
from .terrain import Overlay, SurfaceError, height_in_mesh

# (axis, direction)
SIDES = {
    "rechts": (0, 1),
    "links": (0, -1),
    "oben": (1, 1),
    "unten": (1, -1),
    "vorne": (2, 1),
    "hinten": (2, -1),
}
STROKES, FLEXIBLE, STRAIGHT = (
    ("linie", "pfeil", "punkt"),
    ("rohr", "bogen", "linie", "pfeil"),
    ("zylinder", "feder"),
)
# what changes the position or shape of a part
POSITION_FIELDS = (
    "art",
    "punkte",
    "r",
    "r2",
    "innen",
    "dicke",
    "winkel",
    "anzahl",
    "profil",
    "mal",
    "schritt",
    "um",
    "an",
    "seite",
    "von",
    "nach",
    "umschliesst",
    "ausdruck",
)
# measured by the whole: this close it touches, and this little is missing if something was only
# placed imprecisely
CLOSE, ALMOST = 0.003, 0.04


# -- bodies: the box around them and the nearest point on their skin ------------------------------
def _add(one: Sequence[float], other: Sequence[float], factor: float = 1.0) -> list[float]:
    return [one[0] + other[0] * factor, one[1] + other[1] * factor, one[2] + other[2] * factor]


def _dot(one: Sequence[float], other: Sequence[float]) -> float:
    return one[0] * other[0] + one[1] * other[1] + one[2] * other[2]


def _cross(one: Sequence[float], other: Sequence[float]) -> list[float]:
    return [
        one[1] * other[2] - one[2] * other[1],
        one[2] * other[0] - one[0] * other[2],
        one[0] * other[1] - one[1] * other[0],
    ]


def _unit(vector: Sequence[float]) -> list[float]:
    length = math.hypot(*vector) or 1.0
    return [vector[0] / length, vector[1] / length, vector[2] / length]


def _across(axis: Sequence[float]) -> tuple[list[float], list[float]]:
    x = _unit(_cross([0, 1, 0] if abs(axis[1]) < 0.9 else [1, 0, 0], axis))
    return x, _cross(axis, x)


def _on_edge(point: Sequence[float], corners: Sequence) -> tuple[float, tuple]:
    """Distance of a point from a polygon in the plane (negative inside) and the nearest point on
    its edge.
    """
    x, y = point
    best, spot, is_inside = math.inf, corners[0], False
    ax, ay = corners[-1]
    for bx, by in corners:
        ex, ey, wx, wy = ax - bx, ay - by, x - bx, y - by
        length = ex * ex + ey * ey
        share = min(max((wx * ex + wy * ey) / length, 0.0), 1.0) if length else 0.0
        distance = (wx - ex * share) ** 2 + (wy - ey * share) ** 2
        if distance < best:
            best, spot = distance, (bx + ex * share, by + ey * share)
        if (by > y) != (ay > y) and x < (ax - bx) * (y - by) / (ay - by) + bx:
            is_inside = not is_inside
        ax, ay = bx, by
    return -math.sqrt(best) if is_inside else math.sqrt(best), spot


class _Strand:
    """Ball, pipe and line: a path with a radius around it."""

    def __init__(self, points: Sequence, radius: float) -> None:
        self.points, self.radius = points, radius
        self.box = [
            [min(point[k] for point in points) - radius for k in range(3)],
            [max(point[k] for point in points) + radius for k in range(3)],
        ]

    def middle(self, point: Sequence[float]) -> list:
        """The nearest point inside it: this is what a pipe aims at."""
        best = math.inf
        spot: list[float] = self.points[0]
        for begin, finish in zip(self.points, self.points[1:] or self.points, strict=False):
            edge = _add(finish, begin, -1)
            candidate = _add(
                begin,
                edge,
                min(max(_dot(_add(point, begin, -1), edge) / (_dot(edge, edge) or 1.0), 0.0), 1.0),
            )
            if (distance := math.dist(point, candidate)) < best:
                best, spot = distance, candidate
        return spot

    def nearest(self, point: Sequence[float]) -> tuple[float, list[float]]:
        inside = self.middle(point)
        distance = math.dist(point, inside)
        return distance - self.radius, _add(
            inside,
            _add(point, inside, -1) if distance else [0, 1, 0],
            self.radius / (distance or 1.0),
        )


class _Round:
    """Cylinder, cone, ring, wheel: an outline [way along the axis, radius] that turns around the
    axis.
    """

    def __init__(
        self,
        begin: Sequence[float],
        axis: Sequence[float],
        outline: list,
        is_hollow: bool,
        margin: float,
    ) -> None:
        self.begin, self.axis, self.outline = (
            begin,
            axis,
            outline
            if is_hollow
            else [*outline, *((along, -radius) for along, radius in reversed(outline))],
        )
        rings = [(_add(begin, axis, along), abs(radius)) for along, radius in outline]
        self.box = [
            [
                choose(
                    centre[k] + sign * radius * math.sqrt(max(1 - axis[k] ** 2, 0.0))
                    for centre, radius in rings
                )
                for k in range(3)
            ]
            for choose, sign in ((min, -1), (max, 1))
        ]
        start, stop = min(along for along, _ in outline), max(along for along, _ in outline)
        self.inner = start + min((stop - start) / 4, margin), stop - min((stop - start) / 4, margin)

    def _here(self, point: Sequence[float]) -> tuple:
        offset = _add(point, self.begin, -1)
        along = _dot(offset, self.axis)
        outward = _add(offset, self.axis, -along)
        radius = math.hypot(*outward)
        return (
            along,
            radius,
            [value / radius for value in outward] if radius > 1e-9 else _across(self.axis)[0],
        )

    def middle(self, point: Sequence[float]) -> list[float]:
        return _add(
            self.begin, self.axis, min(max(self._here(point)[0], self.inner[0]), self.inner[1])
        )

    def nearest(self, point: Sequence[float]) -> tuple[float, list[float]]:
        along, radius, outward = self._here(point)
        distance, (along, radius) = _on_edge((along, radius), self.outline)
        return distance, _add(_add(self.begin, self.axis, along), outward, radius)


class _Flat:
    """Box and plate: a polygon with a thickness."""

    def __init__(
        self,
        origin: Sequence[float],
        x: Sequence[float],
        y: Sequence[float],
        corners: Sequence,
        half: float,
        margin: float,
    ) -> None:
        self.origin, self.x, self.y, self.normal, self.corners, self.half = (
            origin,
            x,
            y,
            _unit(_cross(x, y)),
            corners,
            half,
        )
        every = [
            self._at(across, upwards, depth)
            for across, upwards in corners
            for depth in (-half, half)
        ]
        self.box = [
            [choose(point[k] for point in every) for k in range(3)] for choose in (min, max)
        ]
        self.inner = [
            (low + min((high - low) / 4, margin), high - min((high - low) / 4, margin))
            for low, high in (
                (min(corner[k] for corner in corners), max(corner[k] for corner in corners))
                for k in (0, 1)
            )
        ]

    def _at(self, across: float, upwards: float, depth: float) -> list[float]:
        return _add(_add(_add(self.origin, self.x, across), self.y, upwards), self.normal, depth)

    def _here(self, point: Sequence[float]) -> tuple:
        offset = _add(point, self.origin, -1)
        return _dot(offset, self.x), _dot(offset, self.y), _dot(offset, self.normal)

    def middle(self, point: Sequence[float]) -> list[float]:
        across, upwards, depth = self._here(point)
        across, upwards = (
            min(max(value, low), high)
            for value, (low, high) in zip((across, upwards), self.inner, strict=False)
        )
        # a polygon that has a corner missing there
        if _on_edge((across, upwards), self.corners)[0] > 0:
            across, upwards = (
                sum(corner[k] for corner in self.corners) / len(self.corners) for k in (0, 1)
            )
        return self._at(across, upwards, min(max(depth, -self.half / 2), self.half / 2))

    def nearest(self, point: Sequence[float]) -> tuple[float, list[float]]:
        across, upwards, depth = self._here(point)
        distance, (edge_across, edge_upwards) = _on_edge((across, upwards), self.corners)
        above = abs(depth) - self.half
        if distance <= 0 and above <= 0:
            return max(distance, above), self._at(
                across, upwards, math.copysign(self.half, depth)
            ) if above > distance else self._at(edge_across, edge_upwards, depth)
        spot = self._at(
            *((edge_across, edge_upwards) if distance > 0 else (across, upwards)),
            min(max(depth, -self.half), self.half),
        )
        return math.dist(point, spot), spot


class _Surface:
    """A surface over a plane (terrain.py), read from its finished mesh."""

    def __init__(self, surface: dict) -> None:
        self.surface, self.box = surface, [list(surface["punkte"][0]), list(surface["punkte"][1])]
        self.box[0][1] -= surface["dicke"]

    def _on_it(self, x: float, z: float) -> tuple[float, float, float]:
        """The nearest point below which it exists, and its height there."""
        low, high = self.box
        x, z = min(max(x, low[0]), high[0]), min(max(z, low[2]), high[2])
        for k in range(12):  # towards the middle, in case there is a hole or already the border
            place = (
                (1 - k / 12) * x + k / 24 * (low[0] + high[0]),
                (1 - k / 12) * z + k / 24 * (low[2] + high[2]),
            )
            if (y := height_in_mesh(self.surface, *place)) is not None:
                return place[0], y, place[1]
        return x, high[1], z

    def middle(self, point: Sequence[float]) -> list:
        x, y, z = self._on_it(point[0], point[2])
        return [x, y - self.surface["dicke"] / 2, z]

    def nearest(self, point: Sequence[float]) -> tuple[float, list[float]]:
        x, y, z = self._on_it(point[0], point[2])
        if math.dist((x, z), (point[0], point[2])) < 1e-6 * (self.box[1][0] - self.box[0][0]):
            return (
                point[1] - y
                if point[1] >= y
                else max(y - self.surface["dicke"] - point[1], -self.surface["dicke"] / 2)
            ), [x, y, z]
        return math.dist(point, (x, y, z)), [x, y, z]


def _bodies(part: dict, extent: float) -> list:
    """A checked part including its repetitions."""
    # a pipe meets it this far away from the edge
    kind, points, radius, margin = part["art"], part["punkte"], part["r"], extent * 0.05
    if kind == "flaeche":
        return [_Surface(part)]
    if kind in ("kugel", "ring") and len(points) < 2:
        points = [points[0], _add(points[0], [0, 0, 1] if kind == "ring" else [0, 1, 0])]
    # without mal it is only the axis it turns around
    around = part.get("um") if part.get("mal", 1) > 1 else None
    axis = _unit(_add(around[1], around[0], -1)) if around else [0.0, 0.0, 0.0]
    found: list = []
    for k in range(part.get("mal", 1)):

        def turned(point: Sequence[float]) -> list[float]:
            if not around:
                return _add(point, part["schritt"], k) if k else list(point)  # noqa: B023
            angle, offset = 2 * math.pi * k / part["mal"], _add(point, around[0], -1)  # noqa: B023
            return _add(
                around[0],
                _add(
                    _add(
                        [value * math.cos(angle) for value in offset],
                        _cross(axis, offset),
                        math.sin(angle),
                    ),
                    axis,
                    _dot(axis, offset) * (1 - math.cos(angle)),
                ),
            )

        placed = [turned(point) for point in points] if k else points
        if kind in ("rohr", *STROKES):
            found.append(_Strand(placed, radius if kind == "rohr" else extent * 0.006))
        elif kind == "kugel" and not (
            "r2" in part and len(part["punkte"]) > 1 and math.dist(*placed) > 1e-9
        ):
            found.append(_Strand(placed[:1], radius))
        elif kind == "quader":
            centre, half = (
                [(one + other) / 2 for one, other in zip(*points, strict=False)],
                [abs(one - other) / 2 for one, other in zip(*points, strict=False)],
            )
            middle = turned(centre)
            found.append(
                _Flat(
                    middle,
                    _add(turned(_add(centre, [1, 0, 0])), middle, -1),
                    _add(turned(_add(centre, [0, 1, 0])), middle, -1),
                    [
                        (-half[0], -half[1]),
                        (half[0], -half[1]),
                        (half[0], half[1]),
                        (-half[0], half[1]),
                    ],
                    half[2],
                    margin,
                )
            )
        elif kind == "platte":
            x, y = _across(
                _unit(
                    [
                        sum(
                            normal[i]
                            for normal in (
                                _cross(_add(one, placed[0], -1), _add(other, placed[0], -1))
                                for one, other in zip(placed, placed[1:], strict=False)
                            )
                        )
                        for i in range(3)
                    ]
                )
            )
            found.append(
                _Flat(
                    placed[0],
                    x,
                    y,
                    [
                        (_dot(_add(corner, placed[0], -1), x), _dot(_add(corner, placed[0], -1), y))
                        for corner in placed
                    ],
                    part.get("dicke", extent * 0.03) / 2,
                    margin,
                )
            )
        else:
            lengthwise, length, inner, second_radius = (
                _unit(_add(placed[1], placed[0], -1)),
                math.dist(*placed),
                part.get("innen", 0.0),
                part.get("r2", radius),
            )
            one = placed[0]
            if kind == "kugel":  # ellipsoid
                one, outline, is_hollow = (
                    _add(placed[0], lengthwise, -second_radius),
                    [
                        (
                            second_radius - second_radius * math.cos(step * math.pi / 8),
                            radius * math.sin(step * math.pi / 8),
                        )
                        for step in range(9)
                    ],
                    False,
                )
            elif kind == "ring":
                second_radius = part.get("r2") or radius * 0.15
                outline, is_hollow = (
                    [
                        (
                            second_radius * math.cos(step * math.pi / 4),
                            radius + second_radius * math.sin(step * math.pi / 4),
                        )
                        for step in range(8)
                    ],
                    True,
                )
            elif kind == "drehkoerper":
                outline, is_hollow = (
                    [(along * length, radius_there) for along, radius_there in part["profil"]],
                    bool(part.get("dicke")),
                )
                outline += (
                    [
                        (along, max(radius_there - part["dicke"], 0.0))
                        for along, radius_there in reversed(outline)
                    ]
                    if is_hollow
                    else []
                )
            else:
                if kind == "schaufeln":
                    inner, outer = radius, (second_radius, second_radius)
                elif kind == "zahnrad":
                    tooth = 2 * radius / part["anzahl"]
                    inner, outer = (
                        (radius - tooth, (second_radius, second_radius))
                        if second_radius > radius
                        else (inner, (radius + tooth, radius + tooth))
                    )
                elif kind == "feder":
                    wire = part.get("r2") or radius * 0.12
                    inner, outer = radius - wire, (radius + wire, radius + wire)
                else:
                    outer = (radius, second_radius)
                outline, is_hollow = [(0.0, outer[0]), (length, outer[1])], inner > 0
                outline += (
                    [(length, min(inner, outer[1])), (0.0, min(inner, outer[0]))]
                    if is_hollow
                    else []
                )
            found.append(_Round(one, lengthwise, outline, is_hollow, margin))
    return found


class _Thing:
    """One part or several that belong together."""

    def __init__(self, bodies: list) -> None:
        self.bodies = bodies
        self.box = [
            [choose(piece.box[i][j] for piece in bodies) for j in range(3)]
            for i, choose in enumerate((min, max))
        ]
        self.middle = [(low + high) / 2 for low, high in zip(*self.box, strict=False)]
        self.size = [high - low for low, high in zip(*self.box, strict=False)]
        self.volume: float = math.prod(self.size)

    def nearest(
        self, point: Sequence[float], shift: Sequence[float] = (0, 0, 0)
    ) -> tuple[float, list[float]]:
        """Distance (negative inside) and nearest point on the skin; shift: the thing is moved by
        this much right now.
        """
        x, y, z = _add(point, shift, -1)
        best = math.inf
        spot: Any = None
        for piece in self.bodies:
            (lx, ly, lz), (hx, hy, hz) = piece.box
            # otherwise its box alone is further away
            if (
                spot is None
                or best <= 0
                or max(lx - x, x - hx, ly - y, y - hy, lz - z, z - hz) < best
            ):
                distance, found = piece.nearest((x, y, z))
                if distance < best:
                    best, spot = distance, found
        return best, _add(spot, shift)

    def aim(self, point: Sequence[float]) -> list[float]:
        closest = min(self.bodies, key=lambda piece: piece.nearest(point)[0])
        return list(closest.middle(point))


def _box_gap(one: _Thing, other: _Thing, shift: Sequence[float] = (0, 0, 0)) -> float:
    gap: float = max(
        max(other.box[0][k] - one.box[1][k] - shift[k], one.box[0][k] + shift[k] - other.box[1][k])
        for k in range(3)
    )
    return gap


def _gap(
    one: _Thing, other: _Thing, shift: Sequence[float] = (0, 0, 0), limit: float = math.inf
) -> tuple[float, list]:
    """How far one (moved by shift) is from other, and the shortest way there.

    Back and forth between the two until it gets no shorter.
    """
    best, way = math.inf, [0.0, 0.0, 0.0]
    if _box_gap(one, other, shift) > limit:
        return best, way
    between = [
        (
            max(one.box[0][k] + shift[k], other.box[0][k])
            + min(one.box[1][k] + shift[k], other.box[1][k])
        )
        / 2
        for k in range(3)
    ]
    for point in (
        between,
        other.middle,
        _add(one.middle, shift),
        *(piece.middle(between) for piece in other.bodies[1:7]),
    ):
        previous = math.inf
        for _ in range(40):
            distance, found = one.nearest(point, shift)
            found = point if distance <= 0 else found
            distance, point = other.nearest(found)
            if distance <= 0:
                return 0.0, [0.0, 0.0, 0.0]
            if distance > previous * 0.999:
                break
            previous = distance
        if distance < best:
            best, way = distance, _add(point, found, -1)
    return best, way


def _distance_until(
    one: _Thing,
    other: _Thing,
    direction: Sequence[float],
    at_most: float,
    exact: float,
    shift: Sequence[float] = (0, 0, 0),
) -> float | None:
    """How far one gets in this direction until it touches other. None: it does not arrive there."""
    moved = 0.0
    for _ in range(30):
        distance, _w = _gap(one, other, _add(shift, direction, moved), at_most - moved + exact)
        if distance <= exact:
            return moved
        moved += distance
        if moved > at_most:
            return None
    return moved


def _skin(
    thing: _Thing, start: Sequence[float], direction: Sequence[float], at_most: float, exact: float
) -> list | None:
    """Where a ray meets the thing."""
    travelled = 0.0
    for _ in range(80):
        point = _add(start, direction, travelled)
        distance, _q = thing.nearest(point)
        if distance <= exact:
            return point
        travelled += distance
        if travelled > at_most:
            return None
    return None


# -- putting together -----------------------------------------------------------------------------
@contextlib.contextmanager
def _in_model_scale(parts: list[dict], added: Sequence[dict] = ()) -> Iterator[Overlay]:
    """Beside a surface the bodies have Claude's numbers and the surface has a scale (terrain.py).

    In here everything is calculated in that scale, afterwards Claude's numbers are back: exactly
    the ones from before where nothing has moved. added: new parts that only come in here; what is
    in this scale already carries selbst.
    """
    try:
        overlay = Overlay(parts)
        before = (
            [(part, dict(part), overlay.to_model(part)) for part in parts]
            if overlay.terrain
            else []
        )
    except SurfaceError:  # board.py says so afterwards
        overlay, before = Overlay([]), []
    before = [(part, old, new) for part, old, new in before if new is not part]
    for part, _, new in before:
        part.update(new)
    try:
        yield overlay
    finally:
        # if the roof sits on the house now, it belongs to it
        overlay.group(every := [part for part in [*parts, *added] if "selbst" in part])
        for part in every:
            old, now = (
                next((old for other, old, _ in before if other is part), {}),
                overlay.from_model(part),
            )
            new = overlay.to_model(old, part) if old else {}
            part.pop("selbst")
            part.update(
                {
                    key: old[key] if key in old and value == new.get(key) else now.get(key, value)
                    for key, value in part.items()
                }
            )


class _Build:
    def __init__(self, parts: list[dict], find: Callable, overlay: Overlay | None = None) -> None:
        self.parts, self.find, self.overlay = parts, find, overlay or Overlay([])
        self.things: dict[int, _Thing] = {}  # by the number of the part
        finished = [self.overlay.finished(part) for part in parts]
        corners = [
            _add(
                [*point, 0.0][:3],
                [sign * max(abs(float(part.get(key, 0))) for key in ("r", "r2"))] * 3,
            )
            for part in finished
            for point in part.get("punkte", [])
            if len(point) in (2, 3)
            for sign in (-1, 1)
        ]
        extent = (
            max(
                max(point[k] for point in corners) - min(point[k] for point in corners)
                for k in range(3)
            )
            if corners
            else 1.0
        )
        self.extent = extent if 0 < extent < 1e9 else 1.0
        self.exact, self.decimals = (
            self.extent * CLOSE,
            max(0, 4 - math.floor(math.log10(self.extent))),
        )
        for i in range(len(parts)):
            self.measure(i)

    def measure(self, i: int) -> None:
        try:  # what cannot be drawn is reported by board.py afterwards
            self.things[i] = _Thing(
                _bodies(body(self.overlay.finished(self.parts[i])), self.extent)
            )
        except (
            BoardError,
            ValueError,
            KeyError,
            TypeError,
            IndexError,
            OverflowError,
            ZeroDivisionError,
        ):
            self.things.pop(i, None)

    def shift(self, i: int, shift: Sequence[float]) -> None:
        if self.overlay.lies_on(self.parts[i]):  # stays at its place on the surface
            return
        for key in ("punkte", "um"):
            if self.parts[i].get(key):
                self.parts[i][key] = [
                    [round(value, self.decimals) for value in _add([*point, 0.0][:3], shift)]
                    for point in self.parts[i][key]
                ]
        self.measure(i)

    def named(self, name: Any, i: int) -> list[int]:
        """The parts with this name, never the part itself."""
        return (
            [
                j
                for j in self.find(
                    name, [{} if j == i else part for j, part in enumerate(self.parts)]
                )
                if j in self.things
            ]
            if name
            else []
        )

    def thing(self, numbers: list[int]) -> _Thing:
        return (
            self.things[numbers[0]]
            if len(numbers) == 1
            else _Thing([piece for j in numbers for piece in self.things[j].bodies])
        )

    # -- what Claude says about it ----------------------------------------------------------------
    def follow(self, new: set[int]) -> None:
        """First what something is attached to, then the thing itself.

        What is attached to something that moved goes along.
        """
        done: set[int] = set()
        waiting: set[int] = set()
        moved = set(new)
        housings = {
            i: [
                j
                for name in part["umschliesst"]
                for j in self.find(
                    name, [{} if j == i else other for j, other in enumerate(self.parts)]
                )
            ]
            for i, part in enumerate(self.parts)
            if part.get("umschliesst")
        }

        def visit(i: int) -> None:
            if i in done or i in waiting:
                return
            waiting.add(i)
            part = self.parts[i]
            attached = {key: self.named(part.get(key), i) for key in ("an", "von", "nach")}
            inside = [
                *housings.get(i, ()),
                *(
                    j
                    for j in housings
                    if i in housings and j != i and self._lies_inside(housings, j, i)
                ),
            ]
            every = {j for numbers in (*attached.values(), inside) for j in numbers}
            for j in every:
                visit(j)
            if inside := [j for j in dict.fromkeys(inside) if j in self.things]:
                self.enclose(i, inside)
                moved.add(i)
            attached = {
                key: [j for j in numbers if j in self.things] for key, numbers in attached.items()
            }
            waiting.discard(i)
            done.add(i)
            # numbers shift when something is added: the name is what is remembered
            for key, numbers in attached.items():
                if numbers and re.fullmatch(r"z\d{1,2}", part[key].strip().lower()):
                    part[key] = self.parts[numbers[0]].get("text", "")
            if self.overlay.lies_on(part):  # the surface knows its height
                pass
            elif i in self.things and self.overlay.is_carried(part):
                if (
                    abs(
                        lift := self.overlay.height_below(part, self.things[i].box)
                        - self.things[i].box[0][1]
                    )
                    > self.exact / 2
                ):
                    for j in self.together_with(i, set(attached["an"]), new):
                        self.shift(j, [0.0, lift, 0.0])
                        moved.add(j)
            elif i in moved or every & moved:
                if part["art"] in (*FLEXIBLE, *STRAIGHT) and (attached["von"] or attached["nach"]):
                    self.connect(i, attached["von"], attached["nach"])
                    moved.add(i)
                elif (
                    attached["an"]
                    and i in self.things
                    and part["art"] in FLEXIBLE
                    and not part.get("seite")
                ):
                    self.attach_end(i, self.thing(attached["an"]))
                elif (
                    attached["an"]
                    and i in self.things
                    and (
                        math.hypot(
                            *(
                                shift := self.way_to(
                                    self.things[i], self.thing(attached["an"]), part.get("seite")
                                )
                            )
                        )
                        > self.exact / 2
                    )
                ):
                    for j in [i, *self.hanging_on(i, set(attached["an"]), new)]:
                        self.shift(j, shift)
                        moved.add(j)

        for i in range(len(self.parts)):
            visit(i)

    def _lies_inside(self, housings: dict[int, list[int]], j: int, i: int) -> bool:
        """Two housings around the same thing lie inside each other, not on top of each other: is j
        inside i? Outside is the one that encloses the larger thing.
        """
        if i in housings[j] or not set(housings[j]) & set(housings[i]):
            return False

        def radius_of(number: int) -> float:
            return max(
                (
                    max(abs(radius) for _, radius in piece.outline)
                    for member in housings[number]
                    if member in self.things and member not in housings
                    for piece in self.things[member].bodies
                    if isinstance(piece, _Round)
                ),
                default=0.0,
            )

        return (radius_of(j), -len(housings[j]), -j) < (radius_of(i), -len(housings[i]), -i)

    def enclose(self, i: int, numbers: list[int]) -> None:
        """A housing only names what is inside.

        Axis, length, width and wall are calculated by the program, so nothing can stick out. Round
        around what turns, otherwise a transparent box.
        """
        part, bodies = self.parts[i], [piece for j in numbers for piece in self.things[j].bodies]
        round_bodies = [piece for piece in bodies if isinstance(piece, _Round)]
        for key in ("r", "r2", "innen", "dicke", "profil", "mal", "schritt", "um"):
            part.pop(key, None)
        if part["art"] == "quader" or not round_bodies:
            low, high = _Thing(bodies).box
            margin = 0.05 * max(upper - lower for lower, upper in zip(low, high, strict=False))
            # a box cannot be hollowed out
            part |= {
                "art": "quader",
                "punkte": [
                    [round(value, self.decimals) for value in point]
                    for point in (_add(low, [margin] * 3, -1), _add(high, [margin] * 3))
                ],
                "glas": True,
            }
            return self.measure(i)
        leading = max(
            round_bodies, key=lambda piece: max(abs(radius) for _, radius in piece.outline)
        )
        begin, axis = leading.begin, leading.axis

        def position_of(point: Sequence[float]) -> tuple[float, float]:
            offset = _add(point, begin, -1)
            return (along := _dot(offset, axis)), math.hypot(*_add(offset, axis, -along))

        sections = []  # (start, stop, how far from the axis)
        for piece in bodies:
            if (
                isinstance(piece, _Round)
                and abs(_dot(piece.axis, axis)) > 0.995
                and position_of(piece.begin)[1] < 0.02 * self.extent
            ):
                positions = [
                    position_of(_add(piece.begin, piece.axis, along))[0]
                    for along, _ in piece.outline
                ]
                sections.append(
                    (
                        min(positions),
                        max(positions),
                        max(abs(radius) for _, radius in piece.outline),
                    )
                )
            else:
                positions_of_corners = [
                    position_of([piece.box[x][0], piece.box[y][1], piece.box[z][2]])
                    for x in (0, 1)
                    for y in (0, 1)
                    for z in (0, 1)
                ]
                sections.append(
                    (
                        min(along for along, _ in positions_of_corners),
                        max(along for along, _ in positions_of_corners),
                        max(radius for _, radius in positions_of_corners),
                    )
                )
        widest, start, stop = (
            max(radius for *_, radius in sections),
            min(along for along, *_ in sections),
            max(along for _, along, _ in sections),
        )
        wall, margin = 0.05 * widest, max(0.06 * (stop - start), 0.06 * widest)
        sections = [(x - margin, y + margin, 1.08 * radius + wall) for x, y, radius in sections]
        profile = [
            [along, max(radius for x, y, radius in sections if x <= along <= y)]
            for along in sorted({along for x, y, _ in sections for along in (x, y)})
        ]
        radii = [radius for _, radius in profile]
        # no waist between two wide places
        profile = [
            [along, max(radius, min(max(radii[: n + 1]), max(radii[n:])))]
            for n, (along, radius) in enumerate(profile)
        ]
        start, stop = start - margin, stop + margin
        # flat like a pump: closed at the front and back except for a hole for the shaft. A long one
        # is a channel and stays open
        if stop - start < 0.9 * widest:
            start, stop = start - margin, stop + margin
            profile = [[start, 0.3 * widest], *profile, [stop, 0.3 * widest]]
        part |= {
            "art": "drehkoerper",
            "punkte": [
                [round(value, self.decimals) for value in _add(begin, axis, along)]
                for along in (start, stop)
            ],
            "profil": [
                [round((along - start) / (stop - start), 4), round(radius, self.decimals)]
                for along, radius in profile
            ],
            "dicke": round(wall, self.decimals + 1),
        }
        self.measure(i)

    def together_with(self, i: int, except_for: set[int], new: set[int]) -> list[int]:
        """If the terrain lifts a house, it lifts everything attached to the house as well: roof,
        chimney and window stay together the way Claude placed them.
        """
        found = [i]
        for member in found:
            found += [
                j
                for j, part in enumerate(self.parts)
                if j not in found
                and j not in except_for
                and j in self.things
                and member in self.named(part.get("an"), j)
            ]
        return list(
            dict.fromkeys(
                moving
                for member in found
                for moving in (member, *self.hanging_on(member, except_for, new))
            )
        )

    def hanging_on(self, i: int, except_for: set[int], new: set[int]) -> list[int]:
        """Small things it touches that do not say what they are attached to (a window on the house)
        go along.
        """
        found, volume = [], self.things[i].volume
        waiting = [i]
        while waiting:
            member = waiting.pop()
            for j, thing in self.things.items():
                part = self.parts[j]
                if (
                    j in new
                    and j != i
                    and j not in found
                    and j not in except_for
                    and thing.volume < volume
                    and not any(part.get(key) for key in ("an", "von", "nach"))
                    and part["art"] not in FLEXIBLE
                    and _gap(self.things[member], thing, limit=self.exact)[0] <= self.exact
                ):
                    found.append(j)
                    waiting.append(j)
        return found

    def way_to(self, one: _Thing, other: _Thing, side: str | None) -> list:
        """The way on which one gets to other: flush on this side, otherwise the shortest way."""
        if side not in SIDES and side != "innen" and self.fits_on(one, other):
            side = "oben"
        if side not in SIDES and side != "innen":
            # a ring around the shaft
            is_stuck = any(
                all(outer.box[0][k] <= inner.middle[k] <= outer.box[1][k] for k in range(3))
                for outer, inner in ((one, other), (other, one))
            )
            return [0.0] * 3 if is_stuck else _gap(one, other)[1]
        axis, direction = SIDES.get(side, (None, 1))
        shift = [0.0] * 3
        for k in range(3):
            if k == axis:
                continue
            low, high, other_low, other_high = (
                one.box[0][k],
                one.box[1][k],
                other.box[0][k],
                other.box[1][k],
            )
            own_width, other_width, common = (
                high - low,
                other_high - other_low,
                min(high, other_high) - max(low, other_low),
            )
            if side == "innen":
                is_good = common >= 0.99 * own_width
            # both stand on the same height
            elif k == 1 and abs(low - other_low) <= 0.15 * min(own_width, other_width):
                is_good = True
            # about the same width (roof and house) or wider (wheel and shaft): exactly to the
            # middle. Small things on large ones stay where Claude wants them
            else:
                is_good = own_width < 0.85 * other_width and common >= 0.7 * own_width
            if is_good:
                continue
            if side != "innen" and own_width < 0.85 * other_width and common > -own_width:
                shift[k] = max(other_low - low, 0.0) or min(other_high - high, 0.0)
            else:
                shift[k] = (other_low + other_high - low - high) / 2
        if axis is not None:
            shift[axis] = (
                other.box[1][axis] - one.box[0][axis]
                if direction > 0
                else other.box[0][axis] - one.box[1][axis]
            )
            towards = [-direction * (k == axis) for k in range(3)]
            # a little closer still on a cone
            shift = _add(
                shift,
                towards,
                _distance_until(
                    one,
                    other,
                    towards,
                    one.size[axis] + other.size[axis],
                    self.extent * 1e-4,
                    shift,
                )
                or 0.0,
            )
        return shift

    def end_at(
        self, thing: _Thing, start: Sequence[float], radius: float, is_tip: bool = False
    ) -> list:
        """The end of a pipe that comes from start: on the skin of the thing, a little inside, so
        that there is no gap.
        """
        target = thing.aim(start)
        towards = _unit(_add(target, start, -1))
        spot = _skin(
            thing, start, towards, math.dist(start, target) + self.exact, self.extent * 1e-4
        )
        if spot is None:  # hollow, the ray goes through
            spot = thing.nearest(start)[1]
            towards = _unit(_add(spot, start, -1))
        return (
            spot
            if is_tip
            else _add(spot, towards, min(radius, max(min(thing.size) / 2, self.exact)))
        )

    def connect(self, i: int, starts: list[int], ends: list[int]) -> None:
        part, one, other = (
            self.parts[i],
            self.thing(starts) if starts else None,
            self.thing(ends) if ends else None,
        )
        path = [
            [*map(float, point), 0.0][:3]
            for point in part.get("punkte", [])
            if len(point) in (2, 3)
        ]
        if part.get("enden"):  # the two ends have been calculated, between them is what Claude gave
            path = path[bool(starts) : len(path) - bool(ends)]
        if part["art"] in STRAIGHT:  # an axis, nothing in between
            path = [] if one and other else path[-1:] if one else path[:1]
        path = [
            point
            for point in path
            if all(thing is None or thing.nearest(point)[0] > self.exact for thing in (one, other))
        ]
        radius = 0.0 if part["art"] in STROKES else abs(float(part.get("r", 0)))
        if path:
            new_path = (
                ([self.end_at(one, path[0], radius)] if one else [])
                + path
                + ([self.end_at(other, path[-1], radius, part["art"] == "pfeil")] if other else [])
            )
        elif one and other:
            first = one.aim(other.aim(one.middle))
            point = other.aim(first)
            new_path = [
                self.end_at(one, point, radius),
                self.end_at(other, one.aim(point), radius, part["art"] == "pfeil"),
            ]
            # they touch already
            if _dot(_add(new_path[1], new_path[0], -1), _add(point, first, -1)) <= 0:
                new_path = [first, point]
        else:
            return
        new_path = [[round(value, self.decimals) for value in point] for point in new_path]
        # from a part to itself: no path
        if max(math.dist(point, new_path[0]) for point in new_path) < 1e-6:
            return
        if (
            part.get("enden")
            and len(new_path) == len(part["punkte"])
            and all(
                math.dist(point, first) <= self.exact / 2
                for point, first in zip(new_path, part["punkte"], strict=False)
            )
        ):
            return
        part["punkte"], part["enden"] = new_path, True
        self.measure(i)

    def attach_end(self, i: int, thing: _Thing) -> None:
        """A pipe that is attached to something: its nearer end reaches there, the other one
        stays.
        """
        part = self.parts[i]
        if _gap(self.things[i], thing, limit=self.exact)[0] <= self.exact:
            return
        part["punkte"] = [[*point, 0.0][:3] for point in part["punkte"]]
        number = min((0, -1), key=lambda end_number: thing.nearest(part["punkte"][end_number])[0])
        part["punkte"][number] = [
            round(value, self.decimals)
            for value in self.end_at(
                thing, part["punkte"][number], abs(float(part.get("r", 0))), part["art"] == "pfeil"
            )
        ]
        self.measure(i)

    # -- what is only almost right ----------------------------------------------------------------
    def ground(self) -> int | None:
        """The flat plate at the very bottom that everything stands on.

        Machines, molecules and planets have none.
        """
        solid = {
            i: thing for i, thing in self.things.items() if self.parts[i]["art"] not in STROKES
        }
        if len(solid) < 3:
            return None
        low, high = (
            [choose(thing.box[side][k] for thing in solid.values()) for k in range(3)]
            for side, choose in enumerate((min, max))
        )
        for i, thing in solid.items():
            is_flat = (
                thing.size[1] <= 0.12 * max(thing.size[0], thing.size[2])
                and self.parts[i].get("mal", 1) == 1
                and body(self.parts[i])["art"] in ("quader", "platte", "zylinder")
            )
            if (
                is_flat
                and all(thing.size[k] >= 0.6 * (high[k] - low[k]) for k in (0, 2))
                and thing.box[1][1] <= (low[1] + high[1]) / 2
            ):
                return int(i)
        return None

    def may_move(self, i: int) -> bool:
        """May it move without Claude saying so?

        Balls and things of glass often float on purpose, pipes have rules of their own.
        """
        part = self.parts[i]
        return (
            body(part)["art"] not in ("kugel", "rohr", *STROKES)
            and not part.get("glas")
            and not any(part.get(key) for key in ("an", "von", "nach"))
        )

    def fits_on(self, one: _Thing, other: _Thing) -> bool:
        """Like a roof on a house: about the same width, its bottom as high as the other's top, at
        most just beside it.
        """
        return abs(one.box[0][1] - other.box[1][1]) <= self.extent * ALMOST and all(
            0.8 * other.size[k] <= one.size[k] <= 1.6 * other.size[k]
            and abs(one.middle[k] - other.middle[k]) <= 0.6 * (one.size[k] + other.size[k])
            for k in (0, 2)
        )

    def put_on_top(self, new: set[int], ground: int) -> set[int]:
        """The roof beside the house: what hangs in the air, just as high as something of about the
        same width beside or below it, belongs on top.
        """
        things, close, moved = self.things, self.extent * ALMOST, set()
        for i in sorted(i for i in things if i in new and i != ground and self.may_move(i)):
            thing = things[i]
            # as large as the ground: one layer above another
            if thing.box[0][1] - things[ground].box[1][1] <= close or all(
                thing.size[k] > 0.8 * things[ground].size[k] for k in (0, 2)
            ):
                continue
            targets = [
                j
                for j, target in things.items()
                if j not in (i, ground)
                and body(self.parts[j])["art"] not in ("kugel", "rohr", *STROKES)
                and self.fits_on(thing, target)
            ]
            if len(targets) != 1:
                continue
            j, target = targets[0], things[targets[0]]
            common = math.prod(
                max(
                    min(thing.box[1][k], target.box[1][k]) - max(thing.box[0][k], target.box[0][k]),
                    0,
                )
                / thing.size[k]
                for k in (0, 2)
            )
            stands = common >= 0.5 and _gap(thing, target, limit=self.exact)[0] <= self.exact
            # it hangs on something else, or there is something there already
            elsewhere = any(
                k not in (i, j)
                and (
                    other.volume > 0.3 * thing.volume
                    and _gap(thing, other, limit=self.exact)[0] <= self.exact
                    or abs(other.box[0][1] - target.box[1][1]) <= close
                    and all(
                        target.box[0][axis] < other.middle[axis] < target.box[1][axis]
                        for axis in (0, 2)
                    )
                )
                for k, other in things.items()
            )
            if not stands and not elsewhere:
                shift = self.way_to(thing, target, "oben")
                for k in [i, *self.hanging_on(i, {j}, new)]:
                    self.shift(k, shift)
                    moved.add(k)
        return moved

    def sink(self, new: set[int], ground: int) -> set[int]:
        """What floats just above the ground or a part sinks onto it, together with everything it
        touches.
        """
        things, kinds = self.things, {i: body(self.parts[i])["art"] for i in self.things}
        solid = [
            i
            for i in things
            if kinds[i] not in ("rohr", *STROKES)
            and not (self.parts[i].get("von") or self.parts[i].get("nach"))
        ]
        heaps = {i: {i} for i in solid}
        for n, i in enumerate(solid):
            for j in solid[n + 1 :]:
                if (
                    heaps[i] is not heaps[j]
                    and _gap(things[i], things[j], limit=self.exact)[0] <= self.exact
                ):
                    heaps[i] |= heaps[j]
                    for k in heaps[j]:
                        heaps[k] = heaps[i]
        moved = set()
        for heap in sorted(
            {id(heap): heap for heap in heaps.values()}.values(),
            key=lambda heap: min(things[i].box[0][1] for i in heap),
        ):
            whole = _Thing([piece for i in heap for piece in things[i].bodies])
            if (
                ground in heap
                or not heap <= new
                or all(kinds[i] == "kugel" for i in heap)
                or any(self.parts[i].get("glas") for i in heap)
                or any(whole.size[k] > 0.35 * things[ground].size[k] for k in (0, 2))
            ):
                continue
            limit = min(self.extent * ALMOST, max(whole.size) / 2)
            below = [
                j
                for j in solid
                if j not in heap
                and all(
                    min(whole.box[1][k], things[j].box[1][k])
                    - max(whole.box[0][k], things[j].box[0][k])
                    >= 0.4 * min(whole.size[k], things[j].size[k])
                    for k in (0, 2)
                )
            ]
            depths = [
                depth
                for j in below
                for depth in [
                    _distance_until(whole, things[j], (0, -1, 0), limit, self.extent * 1e-4)
                ]
                if depth is not None
            ]
            if depths and min(depths) > self.exact:
                for i in heap:
                    self.shift(i, (0, -min(depths), 0))
                moved |= heap
        return moved

    def reach(self, new: set[int], ground: int | None, at_most: float) -> None:
        """Ends of pipes and slim rods that are only a little (at most this much) short of the next
        part.
        """
        for i in sorted(new & set(self.things)):
            part = self.parts[i]
            body_shape = body(part)
            is_rod = (
                body_shape["art"] == "zylinder"
                and math.dist(*body_shape["punkte"]) > 1.5 * body_shape["r"]
                and not body_shape.get("innen")
                and body_shape.get("r2", body_shape["r"]) == body_shape["r"]
            )
            if (
                part.get("von")
                or part.get("nach")
                or body_shape.get("mal")
                or body_shape["art"] != "rohr"
                and not is_rod
            ):
                continue
            for number, neighbour in ((0, 1), (-1, -2)):
                end, radius = body_shape["punkte"][number], body_shape["r"]
                others = [
                    thing
                    for j, thing in self.things.items()
                    if j not in (i, ground)
                    and self.parts[j]["art"] not in STROKES
                    and not self.parts[j].get("glas")
                    and _box_gap(self.things[i], thing) <= at_most
                ]
                towards = _unit(_add(end, body_shape["punkte"][neighbour], -1))
                distances = []  # (gap, does it lie ahead?, part)
                for thing in others:
                    gap, spot = thing.nearest(end)
                    ahead = _dot(_add(spot, end, -1), towards)
                    # at the side its wall already touches, ahead it ends flat
                    distances.append(
                        (gap if ahead > gap / 2 else gap - radius, ahead > -gap / 4, thing)
                    )
                if not distances or min(gap for gap, _, _ in distances) <= self.exact:
                    continue
                hits = [
                    hit
                    for _, _, thing in distances
                    for hit in [_skin(thing, end, towards, at_most, self.extent * 1e-4)]
                    if hit
                ]
                closest = min(
                    (
                        (gap, index)
                        for index, (gap, ahead, _) in enumerate(distances)
                        if ahead and gap <= at_most
                    ),
                    default=None,
                )
                if hits:
                    hit = _add(
                        min(hits, key=lambda spot: math.dist(spot, end)),
                        towards,
                        min(radius, self.exact * 3),
                    )
                elif closest and not is_rod:
                    hit = self.end_at(distances[closest[1]][2], end, radius)
                else:
                    continue
                part["punkte"][number] = body_shape["punkte"][number] = [
                    round(value, self.decimals) for value in hit
                ]
            self.measure(i)


def assemble(parts: list[dict], new: set[int], find: Callable, loose: bool = True) -> None:
    """Moves the parts to their places, in place.

    new: numbers of the new or changed ones; the others only move if what they are attached to
    moves. find(name, parts): the numbers of the parts with this name. loose: also what is only
    almost right.
    """
    if not new:
        return
    with _in_model_scale(parts) as overlay:
        build = _Build(parts, find, overlay)
        if any(part.get(key) for part in parts for key in ("an", "von", "nach", "umschliesst")):
            build.follow(new)
        if loose and (ground := build.ground()) is not None:
            if moved := build.put_on_top(new, ground) | build.sink(new, ground):
                build.follow(moved)
            build.reach(new, ground, build.extent * ALMOST)


def built_elsewhere(
    parts: list[dict], removed: list[int], new_parts: list[dict], find: Callable
) -> bool:
    """Are the new parts somewhere else entirely than the old ones?

    Then they were built on their own around 0 and should go to the old ones' place.
    """
    new_parts = copy.deepcopy(new_parts)
    assemble(new_parts, set(range(len(new_parts))), find, False)
    with _in_model_scale(parts) as overlay:
        new_parts = [overlay.to_model(part) for part in new_parts] if overlay.terrain else new_parts
        old, new = (
            [
                piece
                for i, thing in _Build(group, find, overlay).things.items()
                if i in numbers
                for piece in thing.bodies
            ]
            for group, numbers in ((parts, removed), (new_parts, range(len(new_parts))))
        )
    return bool(old and new) and any(
        not low <= middle <= high
        for middle, low, high in zip(_Thing(new).middle, *_Thing(old).box, strict=False)
    )


def replace_parts(
    parts: list[dict],
    removed: list[int],
    new_parts: list[dict],
    name: str,
    find: Callable,
    each: tuple[dict, list] | None = None,
) -> tuple[list[dict], set[int]]:
    """Instead of the removed parts the new, finer ones stand there: they were built on their own,
    in some size around 0, and go exactly to this place. each: several were replaced, and the new
    ones have the same names again: (who had which numbers, for each new part its name; without a
    name it belongs to the nearest one). Returns all parts and the numbers of the new ones.
    """
    with _in_model_scale(parts, new_parts) as overlay:
        return _replace_parts(parts, removed, new_parts, name, find, each, overlay)


def _replace_parts(
    parts: list[dict],
    removed: list[int],
    new_parts: list[dict],
    name: str,
    find: Callable,
    each: tuple[dict, list] | None,
    overlay: Overlay,
) -> tuple[list[dict], set[int]]:
    old = _Build(parts, find, overlay)
    room = (
        _Thing([piece for i in removed if i in old.things for piece in old.things[i].bodies])
        if any(i in old.things for i in removed)
        else None
    )
    assemble(new_parts, set(range(len(new_parts))), find, False)
    small, stands = _Build(new_parts, find), False
    if room and small.things:
        whole = small.thing(list(small.things))
        others = [
            thing
            for j, thing in old.things.items()
            if j not in removed and parts[j]["art"] not in FLEXIBLE
        ]
        # It stands on something, or on the same height as something else; wheels on an axle also
        # have the same middle
        stands = any(
            type(thing.bodies[0]) is _Surface
            and _gap(room, thing, limit=2 * old.exact)[0] <= 2 * old.exact
            or abs(thing.box[1][1] - room.box[0][1]) <= 2 * old.exact
            and _gap(room, thing, limit=2 * old.exact)[0] <= 2 * old.exact
            or abs(thing.box[0][1] - room.box[0][1])
            <= old.exact
            < abs(thing.middle[1] - room.middle[1])
            for thing in others
        )
        ratios = [
            available / max(needed, small.exact)
            for available, needed in zip(room.size, whole.size, strict=False)
        ]
        # what stands on the ground may get higher than before
        scale, next_ratio, _ = sorted((ratios[0], ratios[1] * (2 if stands else 1), ratios[2]))

        def common(low: Sequence[float], high: Sequence[float], thing: _Thing) -> float:
            """The volume a box and a thing have in common."""
            return math.prod(
                max(min(high[k], thing.box[1][k]) - max(low[k], thing.box[0][k]), 0.0)
                for k in range(3)
            )

        long_axis = 0 if ratios[0] <= ratios[2] else 2
        # Three basins in a row are longer than the one: if there is room beside it, they may reach
        # out, to both sides or to one. Only what stands; in a machine the exact place counts
        for more, side in [
            (factor, x)
            for factor in (2.0, 1.6, 1.3)
            for x in (0, 1, -1)
            if stands and scale * factor <= next_ratio
        ] + [(1.0, 0)]:
            offset = [
                room_middle - scale * more * whole_middle
                for room_middle, whole_middle in zip(room.middle, whole.middle, strict=False)
            ]
            offset[long_axis] += (
                side * (scale * more * whole.size[long_axis] - room.size[long_axis]) / 2
            )
            if stands:
                offset[1] = room.box[0][1] - scale * more * whole.box[0][1]
            box_there = [
                [scale * more * value + shift for value, shift in zip(corner, offset, strict=False)]
                for corner in whole.box
            ]
            if more == 1.0 or all(
                common(box_there[0], box_there[1], thing)
                <= common(room.box[0], room.box[1], thing) + 1e-9 * room.volume
                for thing in others
            ):
                scale *= more
                break
        for part in new_parts:
            if part.get("art") in ("platte", "vieleck"):
                part.setdefault("dicke", small.extent * 0.03)
            for key in ("punkte", "um"):
                if part.get(key):
                    part[key] = [
                        [
                            round(value * scale + shift, old.decimals + 1)
                            for value, shift in zip([*point, 0.0][:3], offset, strict=False)
                        ]
                        for point in part[key]
                    ]
            part |= {
                key: round(part[key] * scale, old.decimals + 2)
                for key in ("r", "r2", "innen", "dicke")
                if key in part
            }
            part |= (
                {"schritt": [value * scale for value in part["schritt"]]}
                if part.get("schritt")
                else {}
            )
            part |= (
                {"profil": [[along, radius * scale] for along, radius in part["profil"]]}
                if part.get("profil")
                else {}
            )
            part |= {"selbst": {}} if overlay.terrain else {}  # is now in the scale of the surface

    def outer_groups(name: str, removed: list[int]) -> list[str]:
        """The groups around it, if it is a part of one that has been refined already."""
        for i in removed:
            if groups := parts[i].get("gruppe", []):
                return list(groups[: groups.index(name)] if name in groups else groups)
        return []

    ready = _Build(new_parts, find).things if each else {}
    for i, part in enumerate(new_parts):
        group_name, replaced = name, removed
        if each:
            group_name = each[1][i] or min(
                each[0],
                key=lambda known: min(
                    (
                        math.dist(old.things[k].middle, ready[i].middle)
                        for k in each[0][known]
                        if k in old.things and i in ready
                    ),
                    default=math.inf,
                ),
            )
            replaced = each[0][group_name]
        part["gruppe"] = [*outer_groups(group_name, replaced), group_name]
    ends = []  # Pipes without von and nach that ended at the old part find the new one afterwards
    for i, part in enumerate(parts):
        if (
            room
            and i not in removed
            and i in old.things
            and part["art"] in FLEXIBLE
            and not (part.get("von") or part.get("nach"))
            and not overlay.lies_on(part)
        ):
            ends += [
                (part, number)
                for number in (0, -1)
                if room.nearest([*part["punkte"][number], 0.0][:3])[0]
                <= abs(float(part.get("r", 0))) + old.exact
            ]
    begin = min(removed)
    found, numbers = (
        parts[:begin]
        + new_parts
        + [part for i, part in enumerate(parts) if i > begin and i not in removed],
        set(range(begin, begin + len(new_parts))),
    )
    build = _Build(found, find, overlay)
    if present := [i for i in numbers if i in build.things]:
        new_thing = build.thing(present)
        for part, number in ends:
            end, radius = [*part["punkte"][number], 0.0][:3], abs(float(part.get("r", 0)))
            if new_thing.nearest(end)[0] > radius + build.exact:
                part["punkte"][number] = [
                    round(value, build.decimals) for value in build.end_at(new_thing, end, radius)
                ]
        if stands:
            build.reach(numbers, build.ground(), max(new_thing.size) * ALMOST * 1.5)
    return found, numbers
