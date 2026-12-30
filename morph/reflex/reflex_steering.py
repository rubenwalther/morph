"""Steering something: leading a figure towards one thing and away from another at the same time, in
one line. steuere(feld, ich, hin, weg) in reflex_language.

What was missing here was not the pressing but the measuring. That is why it measures everything
itself:
- With what? It presses one key at a time briefly and sees where the figure goes (drive): the same
  speed at once, with momentum, in steps, or an impulse after which it falls again. If it listens to
  no key, it tries the mouse.
- Where does the rest go? Every blob gets a track and from it a speed.
- What now? In every image it calculates a few hundred paths, about a second ahead, with the delay
  between key and image, and takes the one that collects the most and hits nothing.
- Over? If nothing moves any more or the figure is gone, it lets go of everything and starts a new
  game, if it knows how or finds out. What it learned about the keys still holds.

Every key and every click goes through the same checks as usual (Run._taste_ok, Run._klicke), and
every image first asks whether it is to stop. Places here: pixels in the field; times: when
something could be seen.
"""

from __future__ import annotations

import contextlib
import math
import re
from collections import deque
from typing import Any

import numpy as np

from . import reflex_button
from .reflexes import (
    BUTTON_ROLES,
    SAME,
    HaltError,
    _groups,
    blobs,
    colour_planes,
    most_frequent,
    near_colour,
)

OPPOSITE = {
    "right": "left",
    "left": "right",
    "down": "up",
    "up": "down",
    "d": "a",
    "a": "d",
    "s": "w",
    "w": "s",
}
WASD = {"right": "d", "left": "a", "down": "s", "up": "w"}  # what usually steers: arrows or these
HEADINGS = {
    "right": (1, 0),
    "left": (-1, 0),
    "down": (0, 1),
    "up": (0, -1),
    "d": (1, 0),
    "a": (-1, 0),
    "s": (0, 1),
    "w": (0, -1),
}
# from the key until one sees it: before it has measured it; it is never more
DELAY_S, MAX_DELAY_S = 0.06, 0.3
# this long it holds a key that works; this long it gives it until something can be seen; this long
# it goes on watching afterwards
TEST_S, MAX_TEST_S, AFTER_S = 0.17, 0.27, 0.13
# this far off may a colour be that was estimated from the image, if no other one named is closer
ESTIMATED = 95
TICK_S = 0.012  # it need not look faster than the screen draws
TEXT_FIELDS = frozenset({"edit", "combobox"})
HORIZON_S, STEP_S = 1.2, 0.05  # this far it calculates ahead, and this finely
SHOWS_PX = 4  # this differently from by itself must it move for it to have been the key
# for this long there is no figure, nothing moves at all, or it listens to no key: the game is over
GONE_S, STILL_S, DEAF_S = 0.7, 0.8, 1.2
# this many games in a row that are over again right away: then it is not down to practice
SHORT_S, MAX_SHORT = 2.0, 4
# if it collects nothing at all for this long although something is there, it tries out the keys
# once more
NO_TARGET_S, NOTHING_REACHED = 12.0, "sie erreichte noch nichts"
LEAVE_S = 3.0  # this long, plus one and a half times the way, it tries the same one
TAP_S = 0.055  # this quickly after one another it taps at most
# this long a step takes until it is over there
GLIDES = (0.004, 0.03, 0.05, 0.07, 0.09, 0.11, 0.13, 0.16, 0.19, 0.22)
# this long a movement takes until it follows or runs out
TAUS = np.array([0.004, 0.03, 0.06, 0.12, 0.25, 0.5, 1.0, 4.0])


def response(elapsed: Any, duration: float, tau: float) -> Any:
    """The way that a force of 1 has caused after s seconds if it acted for `duration` and movement
    runs out with tau.
    """
    elapsed = np.maximum(elapsed, 0.0)
    pushed, coasted = np.minimum(elapsed, duration), np.maximum(elapsed - duration, 0.0)
    speed = tau * (1 - np.exp(-pushed / tau))
    return tau * (pushed - speed) + speed * tau * (1 - np.exp(-coasted / tau))


class _GameOverError(Exception):
    """In the middle of trying out, the game was over."""


class Control:
    """What an input does.

    kind: zieht (as long as it is down, with or without momentum), schritt (every press the same
    way; tau: this long it glides across), stoss (a jerk upwards, then it falls again), richtung (it
    moves by itself, every press only changes where to).
    """

    def __init__(
        self, name: str, kind: str, x: float, y: float, tau: float = 0.004, is_certain: bool = True
    ) -> None:
        # x, y: pixels per second in which it ends; schritt: pixels; stoss: pixels per second right
        # after it
        self.name, self.kind, self.x, self.y, self.tau, self.is_certain = (
            name,
            kind,
            x,
            y,
            tau,
            is_certain,
        )

    def data(self) -> list:
        return [self.name, self.kind, round(self.x, 1), round(self.y, 1), round(self.tau, 3)]

    def words(self) -> str:
        strength = math.hypot(self.x, self.y)
        across, upright = "rechts" if self.x > 0 else "links", "unten" if self.y > 0 else "oben"
        direction = (
            across
            if abs(self.x) > 2.5 * abs(self.y)
            else upright
            if abs(self.y) > 2.5 * abs(self.x)
            else f"{upright} {across}"
        )
        return (
            f"{self.name} nach {direction} "
            + {
                "zieht": f"mit {strength:.0f} Pixeln je Sekunde"
                + (", mit Schwung" if self.tau > 0.1 else ""),
                "schritt": f"in Schritten zu {strength:.0f} Pixeln",
                "richtung": f"lenkt sie, sie zieht von selbst weiter mit {strength:.0f} Pixeln je "
                f"Sekunde",
                "stoss": f"mit einem Stoss von {strength:.0f} Pixeln je Sekunde, danach fällt sie",
            }[self.kind]
        )


def _control_from(entry: Any) -> Control:
    """From the saved list (Control.data): name, kind, x, y and, in newer ones, tau."""
    x, y, *tau = (float(value) for value in entry[2:5])
    name, kind = str(entry[0]), entry[1]
    return Control(name, kind, x, y, tau[0]) if tau else Control(name, kind, x, y)


class Track:
    """A blob across several images: box (left, top, right, bottom) and how fast it moves."""

    def __init__(self, group: str, at: float, box: Any, parts: Any, speed: Any = None) -> None:
        self.group, self.box, self.parts, self.speed, self.is_new = (
            group,
            box,
            parts,
            speed or (0.0, 0.0),
            speed is None,
        )
        self.was_touched = False
        # ignored_until: it leaves this target alone for this long
        self.positions, self.since, self.ignored_until = deque([(at, box)], maxlen=6), at, -1e9

    def position_at(self, at: float) -> tuple[float, float]:
        passed = at - self.positions[-1][0]
        return (self.box[0] + self.box[2]) / 2 + self.speed[0] * passed, (
            self.box[1] + self.box[3]
        ) / 2 + self.speed[1] * passed

    def saw(self, at: float, box: Any, parts: Any, width: int, height: int) -> None:
        """Speed from the edges that are not at the border of the field: what is only just coming in
        moves with its front edge.
        """
        last, old_speed = self.positions[-1], self.speed
        self.positions.append((at, box))
        self.box, self.parts = box, parts

        def speed_between(first: Any, second: Any) -> Any:
            passed = max(second[0] - first[0], 1e-3)
            edges = [(second[1][i] - first[1][i]) / passed for i in range(4)]
            is_free = [
                min(first[1][0], second[1][0]) > 2,
                min(first[1][1], second[1][1]) > 2,
                max(first[1][2], second[1][2]) < width - 2,
                max(first[1][3], second[1][3]) < height - 2,
            ]
            return tuple(
                (edges[i] + edges[i + 2]) / 2
                if is_free[i] == is_free[i + 2]
                else edges[i]
                if is_free[i]
                else edges[i + 2]
                for i in (0, 1)
            )

        now = speed_between(last, self.positions[-1])
        # bounced off or turned round: what was before no longer holds
        if (
            not self.is_new
            and len(self.positions) > 2
            and any(
                abs(now[i] - old_speed[i]) * (at - last[0])
                > 4 + 0.3 * abs(old_speed[i]) * (at - last[0])
                for i in (0, 1)
            )
        ):
            while len(self.positions) > 2:
                self.positions.popleft()
        earliest = next(position for position in self.positions if at - position[0] < 0.2)
        self.speed, self.is_new = (
            speed_between(earliest, self.positions[-1])
            if earliest is not self.positions[-1]
            else now,
            False,
        )


def split_into_boxes(
    mask: Any, left: int, top: int, depth: int = 5
) -> list[tuple[int, int, int, int]]:
    """A blob as a few full boxes: a wall around the corner or a frame is not as big as the box
    around it.
    """
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return []
    first_row, end_row, first_column, end_column = (
        int(ys.min()),
        int(ys.max()) + 1,
        int(xs.min()),
        int(xs.max()) + 1,
    )
    if (
        depth == 0
        or len(ys) > 0.62 * (end_row - first_row) * (end_column - first_column)
        or max(end_row - first_row, end_column - first_column) < 16
    ):
        return [(left + first_column, top + first_row, left + end_column, top + end_row)]
    inner = mask[first_row:end_row, first_column:end_column]
    if end_column - first_column >= end_row - first_row:
        half = (end_column - first_column) // 2
        return split_into_boxes(
            inner[:, :half], left + first_column, top + first_row, depth - 1
        ) + split_into_boxes(
            inner[:, half:], left + first_column + half, top + first_row, depth - 1
        )
    half = (end_row - first_row) // 2
    return split_into_boxes(
        inner[:half], left + first_column, top + first_row, depth - 1
    ) + split_into_boxes(inner[half:], left + first_column, top + first_row + half, depth - 1)


class Eyes:
    """Finds figure, targets and obstacles by colour.

    The named colours are estimated from an image: it takes the ones that are really there.
    """

    def __init__(self, figure: Any, towards: list, away: list) -> None:
        self.wanted = [
            ("ich", figure),
            *(("hin", colour) for colour in towards),
            *(("weg", colour) for colour in away),
        ]
        self.found: dict[int, tuple] = {}
        self.tolerance: dict[int, int] = {}
        # this far is the one found from the one named: if one turns up later that fits better, that
        # one holds
        self.vagueness: dict[int, float] = {}
        self.images = 0

    def _search_colours(self, image: Any) -> None:
        self.images += 1
        open_ = [
            i
            for i in range(len(self.wanted))
            if i not in self.found or self.vagueness.get(i, 0) > 25 and self.images % 8 == 0
        ]
        if not open_:
            return
        background = np.array(most_frequent(image)[0], np.int16)
        sample = image[::2, ::2].reshape(-1, 3).astype(np.int16)
        sample = sample[np.abs(sample - background).max(axis=1) > 24]
        if len(sample):
            distance = np.stack(
                [
                    np.abs(sample - np.array(colour, np.int16)).max(axis=1)
                    for _, colour in self.wanted
                ]
            )
            nearest = distance.argmin(axis=0)
            for i in open_:
                mine = sample[
                    (distance[i] <= SAME)
                    if (distance[i] <= SAME).sum() >= 6
                    else (distance[i] <= ESTIMATED) & (nearest == i)
                ]
                if len(mine) >= 6:
                    differences = np.abs(mine - np.array(self.wanted[i][1], np.int16)).max(axis=1)
                    if (now := float(np.percentile(differences, 10))) > self.vagueness.get(
                        i, 1e9
                    ) - 10:
                        continue
                    self.vagueness[i] = now
                    self.found[i] = tuple(
                        int(value)
                        for value in np.median(
                            mine[differences <= np.percentile(differences, 30) + 10], axis=0
                        )
                    )
        # if two are close together, only half of what is between belongs to each
        for i, colour in self.found.items():
            near = [
                max(
                    abs(one - other)
                    for one, other in zip(
                        colour, self.found.get(k, self.wanted[k][1]), strict=False
                    )
                )
                for k in range(len(self.wanted))
                if k != i and self.wanted[k][0] != self.wanted[i][0]
            ]
            self.tolerance[i] = min(SAME, max(min(near, default=99) // 2, 6))

    def look(self, image: Any) -> list[tuple[str, tuple, list, int]]:
        """[(class, box, parts, pixels)], the largest first."""
        self._search_colours(image)
        scale = max(1, round(min(image.shape[:2]) / 420))
        planes, result = colour_planes(image, scale), []
        masks: dict[str, Any] = {}
        for i, colour in self.found.items():
            near = near_colour(planes, colour, self.tolerance[i])
            group = self.wanted[i][0]
            masks[group] = masks[group] | near if group in masks else near
        for group, near_ in masks.items():
            core = (
                near_[1:-1, 1:-1]
                & near_[2:, 1:-1]
                & near_[:-2, 1:-1]
                & near_[1:-1, 2:]
                & near_[1:-1, :-2]
            )
            ys, xs = np.nonzero(core)
            if not len(ys):
                continue
            for top, bottom, left, right in _groups(core, ys, xs)[:40]:
                blob = core[top:bottom, left:right]
                blob_ys, blob_xs = np.nonzero(blob)
                box = tuple(
                    float(value) * scale
                    for value in (
                        left + blob_xs.min(),
                        top + blob_ys.min(),
                        left + blob_xs.max() + 3,
                        top + blob_ys.max() + 3,
                    )
                )
                is_full = (
                    len(blob_ys) > 0.62 * (np.ptp(blob_xs) + 1) * (np.ptp(blob_ys) + 1)
                    or group != "weg"
                )
                parts = (
                    [box]
                    if is_full
                    else [
                        tuple(
                            float(value) * scale
                            for value in (part_left, part_top, part_right + 2, part_bottom + 2)
                        )
                        for part_left, part_top, part_right, part_bottom in split_into_boxes(
                            blob, left, top
                        )
                    ]
                )
                result.append((group, box, parts, len(blob_ys)))
        return sorted(result, key=lambda entry: -entry[3])


class Steering:
    """A figure in a field for as long as the run lasts.

    known: what it knows about the keys from an earlier run.
    """

    def __init__(
        self,
        run: Any,
        field: Any,
        figure: Any,
        towards: list,
        away: list,
        spot: Any = None,
        with_keys: tuple | list = (),
        restart: Any = None,
        clearance: Any = None,
        known: dict | None = None,
    ) -> None:
        (
            self.run,
            self.field,
            self.ground,
            self.spot,
            self.with_keys,
            self.restart,
            self.clearance,
        ) = run, field, run.ground, spot, with_keys, restart, clearance
        self.eyes = Eyes(figure, towards, away)
        self.has_target, self.avoids = bool(towards) or spot is not None, bool(away)
        self.width, self.height = max(int(field.width), 1), max(int(field.height), 1)
        self.keys: dict[str, Control] = {}
        # mouse: (share across, share down, speed) if the figure follows it
        self.delay, self.fall = DELAY_S, 0.0
        self.mouse: Any = None
        self.floor_y: float | None = None
        # began_with: with what a new game began; new_name: what the button was called there
        self.has_learned = False
        self.began_with: Any = None
        self.new_name: str | None = None
        self.games: list[dict] = []
        self._reset_game()
        self.figure_width, self.figure_height = 0.0, 0.0
        # (class, side of the field: left, top, right, bottom) -> [turned round there, vanished
        # there]: a ball bounces off at the top and the sides and falls through at the bottom
        self.bounces: dict[tuple, list[int]] = {}
        self.impulses: list[float] = []
        self.delays: list[float] = []
        self.falls: list[float] = []
        self._learned_from: float | None = None
        self._pressed_at: float | None = None
        self._mouse_place: tuple[float, float] | None = None
        # could_steer: it has obeyed it once already
        self.arguments: Any = None
        self.clicked, self.could_steer = False, False
        self.other_keys: list[str] = []
        self.in_vain, self._adapted_at = 0, -1e9
        self.tapped_down: dict[str, Any] = {}
        self.moves_by_itself = False  # did it move already before it pressed anything?
        # did it already check at the beginning whether a closing window is still there?
        self._checked_at_start = False
        # further than this it did not come in steps although the field goes on; the area in which
        # it has already been (left, top, right, bottom); (when, key, where it would have been
        # without it, where it stood if no other key was under way)
        self.barrier = [-1e9, -1e9, 1e9, 1e9]
        self.reached: list[float] | None = None
        # how far out a step has really led (left, top, right, bottom); where the last tap did
        # nothing: (side, place)
        self.stepped_to = [1e9, 1e9, -1e9, -1e9]
        self._stood_at: tuple[int, float] | None = None
        self._step_from: Any = None
        self.learned_at, self.retries = self.ground.clock(), 0
        self.matches = 0, 0  # this often it moved as it thought, and this often not
        # button_there: Windows names a button in the middle of the field that was not there before
        self.tried_again, self.button_there = False, False
        self.step_s = TAP_S  # this long a step takes if it goes in steps
        # colour -> where it was last (orte), and where it newly turned up (zog)
        self.others: dict[Any, Any] = {}
        self._others_at = -1e9
        self.is_moving = False  # does anything in this game move by itself?
        self.tick = 0.05  # this long it takes from one image to the next
        self.ever_seen = False  # ever_seen: did it see the figure at all, even once?
        self._missing_tries, self._missing_at = 0, -1e9
        self._missing: list[str] = []  # these directions did not answer when it tried them out
        # it is pulled this way even without a key, in pixels per second: a current, a buoyancy
        self.drift = [0.0, 0.0]
        self.diagonal = 1.0  # this fast each axis moves when both move at the same time
        # the last images, coarse: what is newly there at the end it sees by comparing with them
        self.small_images: deque = deque(maxlen=12)
        # the next target that lies still, since when, and how far away it was then
        self._nearest: Any = None
        # for each colour that is neither in hin nor in weg: [colour, how often such a thing was
        # next to it in the middle of the game, how often at the end of a game, how often it touched
        # it and the game went on]
        self.beside: list[list] = []
        # for each ending that no obstacle explains yet: the entries that were next to it then
        self._unexplained: list[list[list]] = []
        # (when, entry): just touched. Whether that was harmless only shows afterwards
        self._touched: list[tuple] = []
        # this often it checked in the middle of the game; this many games ended without a known
        # obstacle being next to it
        self.checks, self.endings, self._beside_at = 0, 0, -1e9
        # what was next to it much more often at the end than otherwise: from now on it avoids that
        # too
        self.extras: list[tuple] = []
        if known:
            self._restore(known)

    def _reset_game(self) -> None:
        self.image_at: Any = None  # when the last image was made
        self.place: Any = None
        self.speed = 0.0, 0.0
        self.positions: deque = deque(maxlen=60)  # (at, x, y)
        self.tracks: list[Track] = []
        # (when, which keys down): by the clock
        self.key_history: deque = deque([(-1e9, frozenset())], maxlen=60)
        self.taps: deque = deque(maxlen=12)  # (when, name) of the impulses and steps
        self.collected, self.began, self.was_alive = 0, self.ground.clock(), False
        self.gone_since: float | None = None
        self.still_since: float | None = None
        self.deaf_since: float | None = None
        self.small_image: Any = None
        self.last_action: frozenset[str] = frozenset()
        self.nudges = 0
        self._flight: tuple[float, float, float] | None = None
        # the last images in which it was still alive: (at, image, place, room to the next obstacle)
        self.good_images: deque = deque(maxlen=4)

    # -- what it keeps ----------------------------------------------------------------------------
    def _restore(self, saved: dict) -> None:
        try:
            self.keys = {
                entry[0]: _control_from(entry)
                for entry in saved.get("tasten", ())
                if entry[1] in ("schritt", "stoss")
                or entry[1] in ("zieht", "richtung")
                and entry[0] != "klick"
            }
            self.delay, self.fall = (
                min(max(float(saved.get("verzug", DELAY_S)), 0.0), MAX_DELAY_S),
                float(saved.get("faellt", 0.0)),
            )
            self.diagonal, self.drift = (
                0.707 if saved.get("schraeg") == 0.707 else 1.0,
                [float(value) for value in saved.get("treibt") or (0, 0)][:2],
            )
            self.mouse = (
                tuple(float(value) for value in saved["maus"][:3]) if saved.get("maus") else None
            )
            self.floor_y = float(saved["boden_y"]) if saved.get("boden_y") is not None else None
            self.began_with = saved.get("neu") if type(saved.get("neu")) in (str, list) else None
            self.new_name = saved["neu_name"] if type(saved.get("neu_name")) is str else None
            self.extras = [
                tuple(int(value) for value in colour[:3]) for colour in saved.get("dazu") or ()
            ][:4]
            if saved.get("schranke") and saved.get("kam"):
                self.barrier, self.reached = (
                    [float(value) for value in (*saved[key], 0, 0, 0, 0)][:4]
                    for key in ("schranke", "kam")
                )
            self.eyes.wanted += [("weg", colour) for colour in self.extras]
            self.falls, self.impulses = (
                [self.fall] if self.fall else [],
                [control.y for control in self.keys.values() if control.kind == "stoss"],
            )
            if (
                not all(
                    math.isfinite(value)
                    for control in self.keys.values()
                    for value in (control.x, control.y, control.tau)
                )
                or not math.isfinite(self.fall)
                or any(control.tau <= 0 for control in self.keys.values())
            ):
                raise ValueError
            self.has_learned = bool(self.keys or self.mouse)
        # changed by hand: then it just learns it once more
        except (TypeError, ValueError, IndexError, KeyError):
            (
                self.keys,
                self.mouse,
                self.has_learned,
                self.fall,
                self.falls,
                self.impulses,
                self.floor_y,
                self.drift,
            ) = {}, None, False, 0.0, [], [], None, [0.0, 0.0]

    def data(self) -> dict | None:
        """For the next run: what the keys do here."""
        if not self.has_learned:
            return None
        return {
            "tasten": [control.data() for control in self.keys.values()],
            "verzug": round(self.delay, 3),
            "faellt": round(self.fall, 1),
            "maus": list(self.mouse) if self.mouse else None,
            "boden_y": self.floor_y,
            "neu": self.began_with
            if type(self.began_with) is str or self.began_with and self.began_with[0] != "knopf"
            else None,
            "neu_name": self.new_name,
            "dazu": [list(colour) for colour in self.extras],
            "schraeg": self.diagonal,
            "treibt": [round(value, 1) for value in self.drift],
            "schranke": self.barrier,
            "kam": self.reached,
        }

    def words(self) -> str:
        """For Claude: what did it find out?"""
        result = [control.words() for control in self.keys.values() if control.is_certain]
        if self.mouse:
            result.append(
                "die Figur folgt der Maus"
                + (
                    ""
                    if self.mouse[0] > 0.3 and self.mouse[1] > 0.3
                    else " nur waagrecht"
                    if self.mouse[0] > 0.3
                    else " nur senkrecht"
                )
            )
        return "; ".join(result)

    # -- seeing -----------------------------------------------------------------------------------
    def look(self) -> bool:
        """A new image: where is the figure, where does everything go? False: no figure to be
        seen.
        """
        run, ground = self.run, self.ground
        if self.image_at is not None and (rest := run._image_at + TICK_S - ground.clock()) > 0:
            run._sleep(rest)
        run._image = None
        image = run._piece(self.field)
        at = (run._image_at + run._image_until) / 2
        self._release_taps()
        self.height, self.width = image.shape[:2]
        with run._measure("finden"):
            seen = self.eyes.look(image)
            small = image[::6, ::6].astype(np.int16)
            is_different = (
                self.small_image is None
                or small.shape != self.small_image.shape
                or int((np.abs(small - self.small_image).max(axis=2) > 24).sum()) > 0
            )
            self.small_image = small
            if not self.small_images or at - self.small_images[-1][0] > 0.15:
                self.small_images.append((at, small))
            self.still_since = (
                None if is_different else self.still_since if self.still_since is not None else at
            )
            self._find_figure([entry for entry in seen if entry[0] == "ich"], at)
            self._update_tracks(
                [
                    entry
                    for entry in seen
                    if entry[0] != "ich" and not self._is_part_of_me(entry[1])
                ],
                at,
            )
            if self.image_at is not None:
                self.tick = 0.9 * self.tick + 0.1 * min(max(at - self.image_at, 0.012), 0.2)
            self.image_at = at
        self.was_alive = self.was_alive or is_different and at - self.began > 0.3
        if at - self._others_at > 0.35 and self.gone_since is None and self.still_since is None:
            self._others_at = at
            self._look_at_others(image)
        if self.gone_since is None and self.still_since is None and self.deaf_since is None:
            self.good_images.append(
                (
                    at,
                    image,
                    self.place,
                    self._room(),
                    [box for track in self.tracks for box in track.parts],
                )
            )
            if at - self._beside_at > 0.1 and self.avoids and self.was_alive:
                self._beside_at, self.checks = at, self.checks + 1
                for colour, touches in self._strangers(image, self.place, self.good_images[-1][4]):
                    (record := self._remember_beside(colour))[1] += 1
                    if touches:
                        self._touched.append((at, record))
                while self._touched and at - self._touched[0][0] > GONE_S:
                    self._touched.pop(0)[1][3] += 1
        return self.gone_since is None

    def _look_at_others(self, image: Any) -> None:
        """What is in the field that Claude did not name?

        On its image it was perhaps not visible just then (a ball that had already gone through), or
        it did not think it important.
        """
        now: dict = {}
        # all of them: forty coloured bricks are more conspicuous than the one ball
        for x, y, colour, size in blobs(image):
            if (
                size < 8
                or any(
                    _is_same_colour(colour, self.eyes.found.get(i, wanted))
                    for i, (_, wanted) in enumerate(self.eyes.wanted)
                )
                or self.place is not None
                and max(
                    abs(x - self.place[0]) - self.figure_width / 2,
                    abs(y - self.place[1]) - self.figure_height / 2,
                )
                < 4
            ):
                continue
            known = next(
                (known for known in (*self.others, *now) if _is_same_colour(known, colour)), colour
            )
            now.setdefault(known, []).append((x, y, size))
        for known, places in now.items():
            if known not in self.others and len(self.others) >= 16:
                continue
            record = self.others.setdefault(known, {"orte": places, "zog": []})
            # where there was nothing in this colour before
            record["zog"] = [
                *record["zog"],
                *(
                    place
                    for place in places
                    if all(
                        math.hypot(place[0] - earlier[0], place[1] - earlier[1]) > 6
                        for earlier in record["orte"]
                    )
                ),
            ][-40:]
            record["orte"] = places

    def what_else_is_there(self) -> str:
        """In words for Claude: only what moves."""
        result = []
        for colour, record in sorted(self.others.items(), key=lambda entry: -len(entry[1]["zog"])):
            if (
                len(moves := record["zog"]) >= 2
                and max(
                    max(place[i] for place in moves) - min(place[i] for place in moves)
                    for i in (0, 1)
                )
                > 15
            ):
                (left, right), (top, bottom) = (
                    (min(place[i] for place in moves), max(place[i] for place in moves))
                    for i in (0, 1)
                )
                harmless = max(
                    (entry_[3] for entry_ in self.beside if _is_same_colour(entry_[0], colour)),
                    default=0,
                )
                result.append(
                    f"{colour} ({max(place[2] for place in moves):.0f} Pixel gross, zwischen x "
                    f"{left + self.field.x:.0f} bis {right + self.field.x:.0f} und y "
                    f"{top + self.field.y:.0f} bis {bottom + self.field.y:.0f} im Fenster"
                    + (
                        f"; die Figur berührte es schon {harmless} Mal, ohne dass etwas geschah"
                        if harmless > 1
                        else ""
                    )
                    + ")"
                )
        return ", ".join(result[:4])

    def _is_part_of_me(self, box: Any) -> bool:
        """Is this entirely on the figure and smaller than it?

        Then it is a part of it: an eye, a mask, a window in the colour of an obstacle.
        """
        if self.place is None or self.gone_since is not None:
            return False
        margin = 3
        return bool(
            abs((box[0] + box[2]) / 2 - self.place[0]) + (box[2] - box[0]) / 2
            <= self.figure_width / 2 + margin
            and abs((box[1] + box[3]) / 2 - self.place[1]) + (box[3] - box[1]) / 2
            <= self.figure_height / 2 + margin
            and max(box[2] - box[0], box[3] - box[1])
            < 0.8 * max(self.figure_width, self.figure_height)
        )

    def _room(self) -> float:
        """How much room is there to the next obstacle?"""
        return min(
            (
                self._distance(box, self.place)
                for track in self.tracks
                if track.group == "weg"
                for box in track.parts
            ),
            default=999.0,
        )

    def _stays_clear(self, seconds: float, margin: float) -> bool:
        """Would nothing come closer than `margin` for this long if it let go of everything now?

        Whoever tries out a key does not dodge meanwhile.
        """
        (x, y), speed = self._ahead(self.ground.clock() + self.delay)
        coasting = max(
            (control.tau for control in self.keys.values() if control.kind == "zieht"), default=0.0
        )
        obstacles, _ = self._things(np.arange(0.0, seconds, 0.05, dtype=np.float32))
        x, y = x + speed[0] * coasting, y + speed[1] * coasting
        gaps = np.max(
            [
                obstacles[..., 0] - x - self.figure_width / 2,
                x - self.figure_width / 2 - obstacles[..., 2],
                obstacles[..., 1] - y - self.figure_height / 2,
                y - self.figure_height / 2 - obstacles[..., 3],
            ],
            axis=0,
        )
        return not gaps.size or float(gaps.min()) > margin

    def _strangers(self, image: Any, place: Any, known: Any) -> list[tuple[tuple, bool]]:
        """[(colour, does it touch it?)] of things right next to the figure that it does not know.

        A thing has an area: the soft edge of an obstacle or of the figure itself is a mixture of
        two colours and not a thing, and what sticks to a known thing or sits inside the figure (a
        window, a wheel) belongs to it. known: the boxes of targets and obstacles in this image.
        """
        reach = max(self.figure_width, self.figure_height) / 2 + 14
        top, left = max(int(place[1] - reach), 0), max(int(place[0] - reach), 0)
        part = image[top : int(place[1] + reach) + 1, left : int(place[0] + reach) + 1].astype(
            np.int16
        )
        if min(part.shape[:2]) < 5:
            return []
        strange = np.abs(part - np.array(most_frequent(image)[0], np.int16)).max(axis=2) > 48
        for i, (_, colour) in enumerate(self.eyes.wanted):
            strange &= (
                np.abs(part - np.array(self.eyes.found.get(i, colour), np.int16)).max(axis=2) > 56
            )
        core = (
            strange[1:-1, 1:-1]
            & strange[2:, 1:-1]
            & strange[:-2, 1:-1]
            & strange[1:-1, 2:]
            & strange[1:-1, :-2]
        )
        result, (ys, xs) = [], np.nonzero(core)
        for first_row, end_row, first_column, end_column in (
            _groups(core, ys, xs) if len(ys) >= 8 else ()
        ):
            box = left + first_column, top + first_row, left + end_column + 2, top + end_row + 2
            centre_x, centre_y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if (
                abs(centre_x - place[0]) < self.figure_width / 2
                and abs(centre_y - place[1]) < self.figure_height / 2
                or any(
                    box[0] < other[2] + 3
                    and box[2] > other[0] - 3
                    and box[1] < other[3] + 3
                    and box[3] > other[1] - 3
                    for other in known
                )
            ):
                continue
            pixels = part[1:-1, 1:-1][first_row:end_row, first_column:end_column][
                core[first_row:end_row, first_column:end_column]
            ]
            median = np.median(pixels, axis=0)
            if len(pixels) >= 8 and (np.abs(pixels - median).max(axis=1) <= 32).mean() > 0.6:
                result.append(
                    (
                        tuple(int(value) for value in median),
                        abs(centre_x - place[0]) < (self.figure_width + box[2] - box[0]) / 2 + 2
                        and abs(centre_y - place[1])
                        < (self.figure_height + box[3] - box[1]) / 2 + 2,
                    )
                )
        return result[:6]

    def _remember_beside(self, colour: Any) -> list:
        """The entry for this colour."""
        if (
            entry := next(
                (entry for entry in self.beside if _is_same_colour(entry[0], colour)), None
            )
        ) is None:
            self.beside = [*self.beside, entry := [colour, 0, 0, 0]][-24:]
        return entry

    def _usually_beside(self, entry: list) -> float:
        """How often is such a thing next to it when nothing happens?

        Estimated carefully as long as it has only checked a few times.
        """
        return float((entry[1] + 1) / (self.checks + 2))

    def _find_figure(self, candidates: list, at: float) -> None:
        """Of everything in its colour the one that lies where it must be now."""
        if not candidates:
            self.gone_since = self.gone_since if self.gone_since is not None else at
            return
        centre = lambda box: ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)  # noqa: E731
        if self.place is None:
            box = candidates[0][1]
        else:
            expected = self._ahead(at)[0] if self.has_learned else self.place
            large = [
                candidate for candidate in candidates if candidate[3] >= 0.25 * candidates[0][3]
            ] or candidates
            box = min(
                (candidate[1] for candidate in large),
                key=lambda box: math.hypot(
                    centre(box)[0] - expected[0], centre(box)[1] - expected[1]
                ),
            )
            # it does not jump this far: something lies on top of it
            if (
                math.hypot(centre(box)[0] - expected[0], centre(box)[1] - expected[1])
                > 0.3 * max(self.width, self.height)
                and self.gone_since is None
            ):
                self.gone_since = at
                return
        x, y = centre(box)
        if self.place is not None and self.image_at is not None and at > self.image_at:
            passed = at - self.image_at
            measured = ((x - self.place[0]) / passed, (y - self.place[1]) / passed)
            if self.has_learned:
                (expected_x, expected_y), (speed_x, speed_y) = self._ahead(at)
                error_x, error_y = x - expected_x, y - expected_y
                self.speed = (
                    (speed_x + 0.35 * error_x / passed, speed_y + 0.35 * error_y / passed)
                    if math.hypot(error_x, error_y) < 25
                    else measured
                )
                self._check_keys(measured, passed, at, x, y)
            else:
                self.speed = measured
        self.place, self.gone_since, self.ever_seen = (x, y), None, True
        self._check_step(at)
        width, height = box[2] - box[0], box[3] - box[1]
        # a part of it is sometimes covered
        self.figure_width, self.figure_height = (
            (width, height)
            if not self.figure_width
            else (max(0.9 * self.figure_width, width), max(0.9 * self.figure_height, height))
        )
        self.positions.append((at, x, y))
        if (
            self.has_learned
            and not self.fall
            and at - self._adapted_at > 0.8
            and len(self.positions) > 20
        ):
            self._adapted_at = at
            self._adapt(at)

    def _update_tracks(self, seen: list, at: float) -> None:
        free, new = list(self.tracks), []
        typical = {}
        for group in ("hin", "weg"):
            speeds = [
                track.speed
                for track in self.tracks
                if track.group == group and not track.is_new and len(track.positions) > 2
            ]
            typical[group] = (
                tuple(sorted(values)[len(values) // 2] for values in zip(*speeds, strict=False))
                if len(speeds) >= 2
                else None
            )
        pairs = sorted(
            (
                (
                    math.hypot(
                        (entry[1][0] + entry[1][2]) / 2 - (there := track.position_at(at))[0],
                        (entry[1][1] + entry[1][3]) / 2 - there[1],
                    ),
                    i,
                    k,
                )
                for i, entry in enumerate(seen)
                for k, track in enumerate(free)
                if track.group == entry[0]
            ),
            key=lambda pair: pair[0],
        )
        given, taken = {}, set()
        for distance, i, k in pairs:
            track, entry = free[k], seen[i]
            size = max(entry[1][2] - entry[1][0], entry[1][3] - entry[1][1])
            if (
                i in given
                or k in taken
                or distance > (22 + 0.4 * size if not track.is_new else 45 + 0.5 * size)
            ):
                continue
            given[i] = track
            taken.add(k)
        for i, entry in enumerate(seen):
            if i in given:
                track = given[i]
                earlier_speed = track.speed
                track.saw(at, entry[1], entry[2], self.width, self.height)
                for axis, limit in ((0, self.width), (1, self.height)):
                    if earlier_speed[axis] * track.speed[axis] < -400 and (
                        entry[1][axis] < 25
                        and earlier_speed[axis] < 0
                        or entry[1][axis + 2] > limit - 25
                        and earlier_speed[axis] > 0
                    ):
                        self.bounces.setdefault(
                            (track.group, axis if earlier_speed[axis] < 0 else axis + 2), [0, 0]
                        )[0] += 1
            else:
                track = Track(entry[0], at, entry[1], entry[2], typical[entry[0]])
            new.append(track)
        for k, track in enumerate(free):
            if k in taken:
                continue
            x, y = track.position_at(at)
            # this far it has come since
            moved_x, moved_y = (
                x - (track.box[0] + track.box[2]) / 2,
                y - (track.box[1] + track.box[3]) / 2,
            )
            if (
                track.group == "hin"
                and self.place is not None
                and self._distance(
                    (
                        track.box[0] + moved_x,
                        track.box[1] + moved_y,
                        track.box[2] + moved_x,
                        track.box[3] + moved_y,
                    ),
                    self._ahead(at)[0] if self.has_learned else self.place,
                )
                < 14 + 0.05 * math.hypot(*self.speed)
            ):
                self.collected += 1
            elif not (12 < x < self.width - 12 and 12 < y < self.height - 12):
                self.bounces.setdefault(
                    (
                        track.group,
                        min((x, 0), (y, 1), (self.width - x, 2), (self.height - y, 3))[1],
                    ),
                    [0, 0],
                )[1] += 1
            elif at - track.positions[-1][0] < 0.12:  # briefly covered or merged with another one
                new.append(track)
        for track in new:  # a target that lives on after the touch: a ball that it plays back
            if track.group == "hin" and self.place is not None:
                if (distance := self._distance(track.box, self.place)) < 4:
                    track.was_touched = True
                elif track.was_touched and distance > 15:
                    track.was_touched, self.collected = False, self.collected + 1
        self.tracks = new
        self.is_moving = self.is_moving or any(
            math.hypot(*track.speed) > 20 and len(track.positions) > 2 for track in new
        )
        self._leave_alone(at)

    def _leave_alone(self, at: float) -> None:
        """A target that does not move and that it does not get (a small picture next to the score,
        a coin behind a wall) does not hold it up for ever: after a few seconds it goes for the
        others first.
        """
        resting = [
            track
            for track in self.tracks
            if track.group == "hin" and at > track.ignored_until and math.hypot(*track.speed) < 15
        ]
        if self.place is None or not resting or not self.has_learned:
            self._nearest = None
            return
        track = min(resting, key=lambda track: self._distance(track.box, self.place))
        if self._nearest is None or self._nearest[0] is not track:
            self._nearest = track, at, self._distance(track.box, self.place)
        elif at - self._nearest[1] > LEAVE_S + 1.5 * max(self._nearest[2], 0) / max(
            self._pace(), 60.0
        ):
            track.ignored_until, self._nearest = at + 3 * LEAVE_S, None

    def _distance(self, box: Any, place: Any) -> float:
        return float(
            max(
                box[0] - place[0] - self.figure_width / 2,
                place[0] - self.figure_width / 2 - box[2],
                box[1] - place[1] - self.figure_height / 2,
                place[1] - self.figure_height / 2 - box[3],
            )
        )

    # -- how it moves -----------------------------------------------------------------------------
    def _keys_at(self, at: float) -> Any:
        """Which keys were acting at the moment that could be seen at this time?"""
        for when, keys in reversed(self.key_history):
            if when + self.delay <= at:
                return keys
        return frozenset()

    def _has(self, kind: str) -> bool:
        return any(control.kind == kind for control in self.keys.values())

    def _glide(self) -> float:
        """This long a step takes until it is over there."""
        return max(
            (control.tau for control in self.keys.values() if control.kind == "schritt"),
            default=0.0,
        )

    def _force(self, names: Any) -> tuple[float, float, float]:
        held = [
            self.keys[name]
            for name in names
            if name in self.keys and self.keys[name].kind == "zieht"
        ]
        tau = max(
            (control.tau for control in self.keys.values() if control.kind == "zieht"),
            default=0.004,
        )
        x, y = self._diagonal(
            sum(control.x for control in held), sum(control.y for control in held) + self.fall * tau
        )
        return x + self.drift[0], y + self.drift[1], tau

    def _diagonal(self, x: float, y: float) -> tuple[float, float]:
        return (x * self.diagonal, y * self.diagonal) if x and y and not self.fall else (x, y)

    def _ahead(
        self, at: float, place: Any = None, speed: Any = None, from_: float | None = None
    ) -> tuple[tuple[float, float], tuple[float, float]]:
        """Place and speed of the figure at a later time, with everything that it has already
        pressed, even if one does not see it yet.
        """
        (x, y), (speed_x, speed_y), now = (
            place or self.place,
            speed or self.speed,
            self.image_at if from_ is None else from_,
        )
        impulse, turns = (
            next((control for control in self.keys.values() if control.kind == "stoss"), None),
            self._has("richtung"),
        )
        while now < at - 1e-4:
            dt = min(0.02, at - now)
            push_x, push_y, tau = self._force(self._keys_at(now))
            if turns:
                # what was longer ago it can see from the figure
                pressed = next(
                    (
                        name
                        for when, name in reversed(self.taps)
                        if self.image_at - 0.12 < when + self.delay <= now and name in self.keys
                    ),
                    None,
                )
                push_x, push_y = (
                    (self.keys[pressed].x, self.keys[pressed].y) if pressed else (speed_x, speed_y)
                )
            decay = math.exp(-dt / tau)
            next_x, next_y = (
                push_x + (speed_x - push_x) * decay,
                push_y + (speed_y - push_y) * decay,
            )
            if impulse is not None:
                next_y = speed_y + self.fall * dt
                if any(
                    now <= when + self.delay < now + dt
                    for when, name in self.taps
                    if name in self.keys and self.keys[name].kind == "stoss"
                ):
                    next_y = impulse.y
            for when, name in self.taps:
                if (
                    name in self.keys
                    and self.keys[name].kind == "schritt"
                    and (
                        share := (
                            min(now + dt, when + self.delay + self.keys[name].tau)
                            - max(now, when + self.delay)
                        )
                        / self.keys[name].tau
                    )
                    > 0
                ):
                    x, y = x + self.keys[name].x * share, y + self.keys[name].y * share
            x, y, speed_x, speed_y = (
                x + (speed_x + next_x) / 2 * dt if tau > 0.02 else x + next_x * dt,
                y + (speed_y + next_y) / 2 * dt
                if tau > 0.02 or impulse is not None
                else y + next_y * dt,
                next_x,
                next_y,
            )
            if self.floor_y is not None and y >= self.floor_y:
                y, speed_y = self.floor_y, min(speed_y, 0.0)
            now += dt
        if self.mouse is not None and self._mouse_place is not None:
            x, y = self._towards_mouse(
                place or self.place,
                self._mouse_place,
                at - (self.image_at if from_ is None else from_),
            )
        return (
            min(max(x, self.figure_width / 2), self.width - self.figure_width / 2),
            min(max(y, self.figure_height / 2), self.height - self.figure_height / 2),
        ), (speed_x, speed_y)

    def _towards_mouse(self, place: Any, target: Any, duration: float) -> tuple[float, float]:
        target_x, target_y = (
            target[0] if self.mouse[0] > 0.3 else place[0],
            target[1] if self.mouse[1] > 0.3 else place[1],
        )
        distance = math.hypot(target_x - place[0], target_y - place[1])
        share = min(1.0, self.mouse[2] * max(duration, 0.0) / distance) if distance > 1 else 1.0
        return place[0] + (target_x - place[0]) * share, place[1] + (target_y - place[1]) * share

    def _check_step(self, at: float) -> None:
        """Did it tap it, and it stayed where it was although the field goes on a bit further?

        Then this is the outermost lane, and it does not dodge out there.
        """
        area = self.reached or [1e9, 1e9, -1e9, -1e9]
        self.reached = [
            min(area[0], self.place[0]),
            min(area[1], self.place[1]),
            max(area[2], self.place[0]),
            max(area[3], self.place[1]),
        ]
        if self._step_from is None:
            return
        when, name, before, stood = self._step_from
        control = self.keys.get(name)
        if control is not None and at < when + self.delay + control.tau + 0.08:
            return
        self._step_from = None
        if control is None or control.kind != "schritt":
            return
        axis = 0 if abs(control.x) > abs(control.y) else 1
        step = (control.x, control.y)[axis]
        moved, side, room = (
            (self.place[axis] - before[axis]) / step,
            axis if step < 0 else axis + 2,
            (self.place[axis] if step < 0 else (self.width, self.height)[axis] - self.place[axis]),
        )
        stayed = stood is not None and abs(self.place[axis] - stood[axis]) < 0.25 * abs(step)
        if moved > 0.7:
            further = min if step < 0 else max
            self.stepped_to[side] = further(self.stepped_to[side], self.place[axis])
        if (abs(moved) < 0.25 or stayed) and room < 1.7 * abs(step) and self._room() > 4:
            self._stands_at_edge(side, self.place[axis], abs(step))
        self.matches = (
            self.matches[0] + (moved > 0.7),
            self.matches[1] + (abs(moved) < 0.25 and room >= 1.7 * abs(step)),
        )
        if moved > 0.7 and (
            self.place[axis] < self.barrier[side] - 9
            if step < 0
            else self.place[axis] > self.barrier[side] + 9
        ):
            self.barrier[side] = -1e9 if step < 0 else 1e9

    def _stands_at_edge(self, side: int, place: float, step: float) -> None:
        """It tapped, and nothing happened. Games also swallow a tap now and then (a hit, an
        animation), therefore only the second time in the same place counts, and never where a step
        has already led further out.
        """
        outward = -1 if side < 2 else 1
        same = self._stood_at is not None and (
            self._stood_at[0] == side and abs(self._stood_at[1] - place) < 0.25 * step
        )
        self._stood_at = side, place
        if same and (self.stepped_to[side] - place) * outward < 0.5 * step:
            self.barrier[side] = place

    def _check_keys(self, measured: Any, dt: float, at: float, x: float, y: float) -> None:
        """Going on learning in the game: does it move as fast as expected?

        Not at all any more although there is room: then it does not listen any longer.
        """
        names = self._keys_at(at - dt / 2)
        if names != self._keys_at(at) or names != self._keys_at(at - dt) or not names:
            return
        push_x, push_y, tau = self._force(names)
        expected = math.hypot(push_x, push_y)
        if expected < 30 or self.fall:
            return
        at_border = (
            push_x < 0
            and x < self.figure_width / 2 + 6
            or push_x > 0
            and x > self.width - self.figure_width / 2 - 6
            or push_y < 0
            and y < self.figure_height / 2 + 6
            or push_y > 0
            and y > self.height - self.figure_height / 2 - 6
        )
        actual = (measured[0] * push_x + measured[1] * push_y) / expected
        self.matches = (
            self.matches[0] + (actual > 0.5 * expected),
            self.matches[1] + (actual <= 0.3 * expected and not at_border),
        )
        if actual > 0.3 * expected:
            self.deaf_since = None
            if (
                len(names) == 1
                and tau < 0.05
                and 0.4 * expected < actual < 2.5 * expected
                and (control := self.keys.get(next(iter(names)))) is not None
            ):
                control.x, control.y, control.is_certain = (
                    0.88 * control.x + 0.12 * measured[0],
                    0.88 * control.y + 0.12 * measured[1],
                    True,
                )
        elif not at_border and tau < 0.3 and self._room() > 8:  # at a wall it is up against it
            self.deaf_since = self.deaf_since if self.deaf_since is not None else at - dt

    def _adapt(self, at: float) -> None:
        """From the last one and a half seconds of the game: how fast does each key move it, and how
        much momentum does it have? When trying out there were only a few images.
        """
        positions = np.array([position for position in self.positions if at - position[0] < 1.6])
        if len(positions) < 15 or any(control.kind != "zieht" for control in self.keys.values()):
            return
        elapsed, step = positions[:, 0] - positions[0, 0], 0.01
        fine = np.arange(0.0, elapsed[-1] + step, step)
        held = [self._keys_at(positions[0, 0] + moment) for moment in fine]
        axes = [
            {
                name: 1 if (control.x, control.y)[axis] > 0 else -1
                for name, control in self.keys.items()
                if abs((control.x, control.y)[axis]) > abs((control.x, control.y)[1 - axis])
            }
            for axis in (0, 1)
        ]
        inputs = np.array(
            [[sum(signs.get(name, 0) for name in pressed) for pressed in held] for signs in axes],
            float,
        )
        both = (inputs != 0).all(axis=0)
        for axis, margin, limit in (
            (0, self.figure_width / 2, self.width),
            (1, self.figure_height / 2, self.height),
        ):
            mine, place = axes[axis], positions[:, 1 + axis]
            # at the border it does not move freely
            if (
                not mine
                or (inputs[axis] != 0).mean() < 0.15
                or place.min() < margin + 5
                or place.max() > limit - margin - 5
            ):
                continue
            # almost only diagonal: whether the diagonal speed is also the straight one cannot be
            # seen from that
            if both.mean() > 0.1 and ((inputs[axis] != 0) & ~both).mean() < 0.12:
                continue
            one = self.keys[next(iter(mine))]
            assumed = abs((one.x, one.y)[axis]), one.tau, self.diagonal
            # without: how well it can be explained if the keys do nothing at all
            best, without = None, 1e9
            # some games do not move faster diagonally
            for diagonal in (1.0, 0.707) if both.mean() > 0.1 else (self.diagonal,):
                force = np.where(both, inputs[axis] * diagonal, inputs[axis])
                speed, way, trail, decay = (
                    np.zeros(len(TAUS)),
                    np.zeros(len(TAUS)),
                    np.empty((len(fine), len(TAUS))),
                    np.exp(-step / TAUS),
                )
                for i, push in enumerate(force):
                    trail[i] = way
                    new_speed = push + (speed - push) * decay
                    way, speed = way + (push * step - TAUS * (new_speed - speed)), new_speed
                for k, tau in enumerate(TAUS):
                    coasting, follows = (
                        tau * (1 - np.exp(-elapsed / tau)),
                        np.interp(elapsed, fine, trail[:, k]),
                    )
                    drift = elapsed - coasting  # the way that a steady current of 1 causes
                    basis = np.stack([np.ones_like(elapsed), coasting], axis=1)
                    without = min(
                        without,
                        float(
                            (
                                (place - basis @ np.linalg.lstsq(basis, place, rcond=None)[0]) ** 2
                            ).mean()
                        )
                        ** 0.5,
                    )
                    # what it has assumed so far: does it explain the way?
                    if diagonal == assumed[2] and abs(tau - assumed[1]) < 0.002:
                        rest = place - assumed[0] * follows - self.drift[axis] * drift
                        so_far = (
                            float(
                                (
                                    (rest - basis @ np.linalg.lstsq(basis, rest, rcond=None)[0])
                                    ** 2
                                ).mean()
                            )
                            ** 0.5
                        )
                        if so_far < 2.5:
                            break
                    # with a current only if it clearly fits better
                    for basis, factor in (
                        (np.stack([np.ones_like(elapsed), coasting, follows], axis=1), 1.0),
                        (np.stack([np.ones_like(elapsed), coasting, follows, drift], axis=1), 1.5),
                    ):
                        solution = np.linalg.lstsq(basis, place, rcond=None)[0]
                        error = float(((place - basis @ solution) ** 2).mean()) ** 0.5
                        if solution[2] > 25 and (best is None or error * factor < best[4]):
                            best = (
                                error,
                                float(solution[2]),
                                float(tau),
                                diagonal,
                                error * factor,
                                float(solution[3])
                                if len(solution) > 3 and abs(solution[3]) < 400
                                else 0.0,
                            )
                else:
                    continue
                break
            else:
                if without < 2.5 and (inputs[axis] != 0).mean() > 0.3 and self._room() > 8:
                    # it pressed often, and it moved as if it had done nothing
                    self.deaf_since = at - DEAF_S - 0.01
                elif best is not None and best[0] < 2.5:
                    self.diagonal, self.drift[axis] = best[3], best[5]
                    for name in mine:
                        control = self.keys[name]
                        factor = best[1] / max(abs((control.x, control.y)[axis]), 1.0)
                        control.x, control.y, control.tau = (
                            control.x * factor,
                            control.y * factor,
                            best[2],
                        )

    # -- pressing ---------------------------------------------------------------------------------
    def _hold(self, names: Any) -> None:
        """Exactly these keys are down."""
        run, wanted = self.run, frozenset(names)
        # the user is speaking with a held key: hands off until that is done
        if self.ground.is_talking():
            wanted = frozenset()
        before = frozenset(run.held_keys) - self.tapped_down.keys()
        # always in the same order: with one of a set the same game would go differently each time
        for key in sorted(before - wanted):
            run._release(key)
        for name in sorted(wanted - before):
            combination, _ = run._allowed_key(name, is_held=True)
            run._note_grip(f"taste {combination}")
            run._press(combination)
            self._count(f"taste {combination}")
        if wanted != before:
            self.key_history.append((self.ground.clock(), wanted))

    def _tap(self, name: str) -> None:
        """Tap once; klick: into the middle of the field.

        It lets go with the next image: some games only check what is down right now, and that no
        more often than they draw.
        """
        run = self.run
        at = self.ground.clock()
        if name == "klick":
            x, y = self.field.middle()
            # if there is a button by now, it does not click: whether it is the right one it does
            # not know
            clicks, run.surface_only = run.outcome.clicks, True
            try:
                run._click_at(x / run.fx + run.ux, y / run.fy + run.uy, None, "left_click", "klick")
            finally:
                run.surface_only = False
            run.outcome.steered += run.outcome.clicks - clicks
        else:
            combination, _ = run._allowed_key(name)
            run._release(combination)
            run._note_grip(f"taste {combination}")
            at = self.ground.clock()
            if (
                self.place is not None
                and name in self.keys
                and self.keys[name].kind == "schritt"
                and (self._step_from is None or self._step_from[1] != name)
            ):
                # If a tap in the same direction is still under way, _ahead already expects its
                # effect. At the edge it has none: then it counts that the figure does not move.
                under_way = {
                    earlier
                    for when, earlier in self.taps
                    if at - when < self.delay + self.keys[name].tau + 0.08
                }
                stands = self.place if under_way <= {name} else None
                self._step_from = at, name, self._ahead(at + self.delay)[0], stands
            run._press(combination)
            self.tapped_down[combination] = at
            self._count(f"taste {combination}")
        self.taps.append((at, name))

    def _release_taps(self) -> None:
        for key, at in list(self.tapped_down.items()):
            if self.ground.clock() - at > 0.02:
                del self.tapped_down[key]
                self.run._release(key)

    def _count(self, kind: str) -> None:
        run = self.run
        run.outcome.hands += 1
        run.outcome.steered += 1
        run._grip_at = self.ground.clock()
        worked, failed = run.outcome.steered_by.get(kind, (0, 0))
        run.outcome.steered_by[kind] = worked + 1, failed

    def _point_mouse(self, x: float, y: float) -> None:
        run = self.run
        self._mouse_place = (min(max(x, 2), self.width - 3), min(max(y, 2), self.height - 3))
        self._mouse_at = self.ground.clock()
        self.ground.move(
            *run._on_screen(
                self.field.x + self._mouse_place[0], self.field.y + self._mouse_place[1]
            )
        )
        self._count("maus")

    # -- finding out what steers here -------------------------------------------------------------
    def forget(self) -> None:
        self._hold([])
        self.keys.clear()
        (
            self.mouse,
            self.fall,
            self.floor_y,
            self.other_keys,
            self.has_learned,
            self.deaf_since,
            self._missing,
            self.diagonal,
            self.drift,
        ) = None, 0.0, None, [], False, None, [], 1.0, [0.0, 0.0]
        self.matches = 0, 0

    def learn(self) -> bool | None:
        """One key after the other, briefly: what does it do to the figure?

        True: one can steer with it. False: it listens to nothing. None: the game ended meanwhile,
        so once more.
        """
        if self._in_text_field():  # there it would write instead of steering
            self._tap("klick")
            self._watch(0.15)
            if self._in_text_field():
                raise HaltError(
                    "wirkungslos",
                    "Der Cursor steht in einem Textfeld, darum drückte er keine Taste. Zuerst ins "
                    "Spiel klicken",
                )
        outside = self._outside()
        try:
            self._learn()
        except _GameOverError:
            if not self.keys or self.fall:
                self.forget()
                return None
            # it already knows one direction: it catches up on the other in the next game
            family = WASD.values() if next(iter(self.keys)) in WASD.values() else WASD
            self._missing, self.has_learned, self.could_steer, self.learned_at = (
                [name for name in family if name not in self.keys],
                True,
                True,
                self.ground.clock(),
            )
            return None
        if (
            outside is not None
            and self.keys
            and (afterwards := self._outside()) is not None
            and afterwards.shape == outside.shape
            and float((np.abs(afterwards - outside).max(axis=2) > 24).mean()) > 0.15
        ):
            raise HaltError(
                "wirkungslos",
                f"Diese Tasten rollen die ganze Seite, nicht nur die Figur "
                f"({', '.join(self.keys)}). Zuerst ins Spiel klicken, oder mit angeben, womit man "
                f"lenkt",
            )
        self.has_learned, self.deaf_since = bool(self.keys or self.mouse), None
        self.could_steer, self.learned_at = (
            self.could_steer or self.has_learned,
            self.ground.clock(),
        )
        return self.has_learned

    def _in_text_field(self) -> bool:
        return self.run.focus(fresh=True).role in TEXT_FIELDS

    def _outside(self) -> Any:
        """What is next to the field, coarsely; None if the field is almost the whole window."""
        run, field = self.run, self.field
        if field.width * field.height > 0.9 * run.window.width * run.window.height:
            return None
        run._image = None
        image = run._look(whole=True)[0]
        run._image = None
        mask = np.ones(image.shape[:2], bool)
        mask[
            max(int(field.y) - 4, 0) : int(field.y + field.height) + 4,
            max(int(field.x) - 4, 0) : int(field.x + field.width) + 4,
        ] = False
        return np.where(mask[::6, ::6, None], image[::6, ::6], 0).astype(np.int16)

    def _learn(self) -> None:
        """If it does not know which keys they are: first the arrows, then WASD, then the space bar,
        a click, the mouse.
        """
        keys = [name for name in self.with_keys if name not in ("maus", "klick")]
        self._watch(0.12)
        if math.hypot(*self.speed) > 40:
            self._watch(0.18)
            if self._moves_evenly():
                self.moves_by_itself = True
                # across it shows most clearly; in some games one must not turn round
                across = [
                    name
                    for name in self._safest_first(
                        [key for key in HEADINGS if key in keys] or list(WASD)
                    )
                    if abs(HEADINGS[name][0] * self.speed[0] + HEADINGS[name][1] * self.speed[1])
                    < 0.4 * math.hypot(*self.speed)
                ]
                for name in (
                    across[:1]
                    if keys
                    else [key for first in across[:1] for key in (first, WASD[first])]
                ):
                    if (control := self._test([name])) is not None and control.kind == "richtung":
                        self.keys[name] = control
                        return self._all_directions(name)
        if keys:
            for name in self._safest_first(keys):
                # the opposite of the other: whether it is right shows when steering
                if (
                    (opposite := OPPOSITE.get(name)) in keys
                    and opposite in self.keys
                    and self.keys[opposite].kind != "stoss"
                ):
                    self._add_opposite(opposite)
                elif (control := self._test([name])) is not None:
                    self.keys[name] = control
                    if control.kind == "richtung":
                        return self._all_directions(name)
            # if it was up against the border in that direction: the opposite is still a matter of
            # course
            for name in keys:
                if (
                    name not in self.keys
                    and (opposite := OPPOSITE.get(name)) in self.keys
                    and self.keys[opposite].kind in ("zieht", "schritt")
                ):
                    self._add_opposite(opposite)
        elif not self.with_keys:
            is_wasd, control = None, None
            # one across and one down; the opposite is a matter of course
            for name in (
                ()
                if self.speed[1] > 50
                else self._safest_first(["right", "left", "down", "up"])[:2]
            ):
                for as_wasd in (False, True) if is_wasd is None else (is_wasd,):
                    name = WASD[name] if as_wasd else name
                    if (control := self._test([name])) is not None or self.fall:
                        break
                if control is None:
                    if self.fall:
                        break
                    continue
                is_wasd, self.keys[name] = as_wasd, control
                if control.kind == "richtung":
                    return self._all_directions(name)
                if control.kind == "stoss":
                    break
                self._add_opposite(name)
            if self.keys and not self.fall:
                self._missing = [
                    name for name in (WASD.values() if is_wasd else WASD) if name not in self.keys
                ]
            if not self.keys and (control := self._test(["space", "up", "w"])) is not None:
                # which of them it was shows right away: if one does nothing, it is the next one
                self.keys["space"], self.other_keys = control, ["up", "w"]
        # before the click: a click also brings the mouse to a place, and the figure would follow it
        if (
            not self.keys
            and (not self.with_keys or "maus" in self.with_keys)
            and not (self.fall or self.speed[1] > 50)
        ):
            self._test_mouse()
        if (
            not self.keys
            and self.mouse is None
            and (not self.with_keys or "klick" in self.with_keys)
            and (control := self._test(["klick"])) is not None
        ):
            self.keys["klick"] = control
        if (
            not self.keys
            and self.mouse is None
            and (not self.with_keys or "maus" in self.with_keys)
        ):
            self._test_mouse()

    def _catch_up(self) -> None:
        """If it has only steered across or only up and down so far, it tries the other direction a
        few more times, alternately there and back (perhaps it was up against the border), then
        it believes it.
        """
        name = self._safest_first(self._missing)[0]
        self._missing_tries, self._missing_at = self._missing_tries + 1, self.ground.clock()
        others = (
            [key for key in self._missing if key != name]
            if self._missing_tries % 2
            else [key for key in OPPOSITE if key in (name, OPPOSITE[name])]
        )
        self._missing = []
        with contextlib.suppress(_GameOverError):
            # first let go and wait for that, otherwise it takes the figure coming to rest for the
            # answer
            if self.last_action:
                self._hold([])
                self._watch(self.delay + 0.05)
            if (control := self._test([name])) is not None and control.kind == "richtung":
                self.keys[name] = control
                self._all_directions(name)
            elif control is not None and control.kind != "stoss" and not self.fall:
                self.keys[name] = control
                self._add_opposite(name)
            elif self._missing_tries < 4:
                self._missing = others
            self.fall = 0.0

    def _add_opposite(self, name: str) -> None:
        control = self.keys[name]
        if control.kind == "zieht" and self.fall:  # a push against falling has none
            return
        self.keys[OPPOSITE[name]] = Control(
            OPPOSITE[name], control.kind, -control.x, -control.y, control.tau, is_certain=False
        )

    def _safest_first(self, names: list) -> list:
        """First to where nothing is in the way, and across and down alternately."""
        if self.place is None or not all(name in HEADINGS for name in names):
            return names

        def tightness(name: str) -> float:
            spot = self.place[0] + 60 * HEADINGS[name][0], self.place[1] + 60 * HEADINGS[name][1]
            wall = min(
                spot[0] + 40 * HEADINGS[name][0],
                spot[1] + 40 * HEADINGS[name][1],
                self.width - spot[0] - 40 * HEADINGS[name][0],
                self.height - spot[1] - 40 * HEADINGS[name][1],
            )
            return max(
                (
                    200 - self._distance(track.box, spot)
                    for track in self.tracks
                    if track.group == "weg"
                ),
                default=0,
            ) + (100 if wall < 20 else 0)

        across, upright = (
            sorted((name for name in names if HEADINGS[name][0]), key=tightness),
            sorted((name for name in names if HEADINGS[name][1]), key=tightness),
        )
        return (
            [entry for pair in zip(across, upright, strict=False) for entry in pair]
            + across[len(upright) :]
            + upright[len(across) :]
        )

    def _watch(self, duration: float) -> bool:
        """Just watch."""
        until, is_there = self.ground.clock() + duration, False
        while self.ground.clock() < until:
            is_there = self.look()
        return is_there

    def _test(self, names: list) -> Control | None:
        """Hold these keys briefly (or click) and look at what the figure does differently
        afterwards from what it does by itself. A step has to repeat itself: if it stopped
        because the game was over, it would look the same.
        """
        control = self._test_once(names)

        def is_wrong_way(control: Control | None) -> bool:
            # left would mean right here: that exists, but it was more likely still the movement
            # from before
            return (
                control is not None
                and control.kind == "zieht"
                and names[0] in HEADINGS
                and control.x * HEADINGS[names[0]][0] + control.y * HEADINGS[names[0]][1] < 0
            )

        if is_wrong_way(control) and not is_wrong_way(second := self._test_once(names)):
            control = second
        if control is not None and control.kind == "schritt":
            if (second := self._test_once(names)) is None:
                raise _GameOverError
            if second.kind != "schritt" or math.hypot(
                control.x - second.x, control.y - second.y
            ) > 0.3 * math.hypot(control.x, control.y):
                return second
            control.tau = max(control.tau, second.tau)
        return control

    def _settle(self) -> None:
        """If it is still gliding from the last test, it waits until it rests or moves evenly:
        otherwise it takes the running out for the answer to the next key. Not if something is
        coming towards it or it gets faster and faster (it is falling).
        """
        until = self.ground.clock() + 1.5
        while self.ground.clock() < until and self.place is not None and self._room() > 45:
            short = max(0.11, 2.2 * self.tick)
            recent, earlier = (
                [position for position in self.positions if self.image_at - position[0] < short],
                [
                    position
                    for position in self.positions
                    if short <= self.image_at - position[0] < 2.2 * short
                ],
            )
            if len(recent) > 1 and len(earlier) > 1:
                (earlier_x, earlier_y), (recent_x, recent_y) = (
                    (
                        (row[-1][1] - row[0][1]) / (row[-1][0] - row[0][0]),
                        (row[-1][2] - row[0][2]) / (row[-1][0] - row[0][0]),
                    )
                    for row in (earlier, recent)
                )
                if (
                    math.hypot(recent_x, recent_y) < 20
                    or math.hypot(recent_x - earlier_x, recent_y - earlier_y) < 12
                    or math.hypot(recent_x, recent_y) > math.hypot(earlier_x, earlier_y) + 12
                ):
                    return
            self.look()

    def _test_once(self, names: list) -> Control | None:
        ground = self.ground
        # first only move there: what the figure does afterwards is done by the click and not by the
        # mouse
        if names == ["klick"]:
            ground.move(*self.run._on_screen(*self.field.middle()))
            self._watch(0.1)
        self._settle()
        if (
            self.place is None
            or len(self.positions) < 2
            or self.image_at - self.positions[-1][0] > 0.1
        ):
            self._watch(0.1)
        if (
            self.place is None
            or self.gone_since is not None
            and ground.clock() - self.gone_since > 0.3
        ):
            raise _GameOverError
        earlier = [position for position in self.positions if self.image_at - position[0] < 0.12]
        start_at, start_x, start_y = self.positions[-1]
        speed_x, speed_y = (
            (
                (start_x - earlier[0][1]) / (start_at - earlier[0][0]),
                (start_y - earlier[0][2]) / (start_at - earlier[0][0]),
            )
            if len(earlier) > 1 and start_at > earlier[0][0]
            else (0.0, 0.0)
        )
        samples: list[Any] = []
        is_held, seen_after, duration, peak = names != ["klick"], None, None, 0.0
        # if the images come slowly, it takes more time for just as many
        hold, patience, after = (
            max(TEST_S, 2.6 * self.tick),
            max(MAX_TEST_S, 0.08 + 3.5 * self.tick),
            max(AFTER_S, 2.6 * self.tick),
        )
        if is_held:
            self._hold(names)
            from_ = self.key_history[-1][0]
        else:
            self._tap("klick")
            from_ = self.taps[-1][0]
        while True:
            if not self.look() and ground.clock() - self.gone_since > patience:
                raise _GameOverError
            at, x, y = self.positions[-1]
            if at > from_ and (not samples or at > samples[-1][0]):
                samples.append(
                    (
                        at,
                        x - start_x - speed_x * (at - start_at),
                        y - start_y - speed_y * (at - start_at),
                    )
                )
                peak = min(peak, samples[-1][2])
            passed = ground.clock() - from_
            if seen_after is None and samples and math.hypot(*samples[-1][1:]) >= SHOWS_PX:
                seen_after = passed
            if (
                is_held
                and duration is None
                and (passed > patience if seen_after is None else passed > seen_after + hold)
            ):
                self._hold([])
                duration = self.key_history[-1][0] - from_
            if seen_after is None:
                if passed > patience:
                    break
            elif (duration is not None or not is_held) and passed > (
                duration or seen_after
            ) + DELAY_S + after:
                recent = [sample[2] for sample in samples if sample[0] > at - 0.2]
                # it is still moving: momentum, or does it come back by itself?
                is_rising = peak < -12 and max(recent) - min(recent) > 1.6
                if not is_rising or speed_y > 60 or passed > 1.1 or samples[-1][2] > 6:
                    break
        self._hold([])
        if seen_after is None or len(samples) < 3:
            # with slow images it perhaps only answers now: that should not count as the answer to
            # the next key
            if self.tick > 0.06:
                self._watch(2 * self.tick)
            return None
        return self._interpret(
            names[0],
            np.array(samples) - (from_, 0, 0),
            duration or self.run.press_s,
            (speed_x, speed_y),
            start_y,
        )

    def _interpret(
        self, name: str, samples: Any, duration: float, before: Any, start_y: float = 0.0
    ) -> Control | None:
        """From the way that it moved afterwards: which kind explains it best, and with which delay?

        If it also falls by itself meanwhile, that does not belong to the key.
        """
        times, way = samples[:, 0], samples[:, 1:]
        is_click = name == "klick"  # a click cannot be held: it pulls and pushes nothing
        if (turned := self._changes_direction(name, times, way, duration, before)) is not None:
            return turned
        best: dict[str, Any] = {}
        is_falling = before[1] > 50
        peak = int(way[:, 1].argmin())
        # it stood still and stands there again: that is the ground
        is_at_rest = (
            abs(before[1]) < 8
            and len(way) - peak > 3
            and way[peak, 1] < -12
            and abs(way[-1, 1]) < 4
            and abs(way[-1, 1] - way[-3, 1]) < 1.6
        )
        if is_at_rest:  # the flight ends there
            end = peak + int((way[peak:, 1] > -2).argmax())
            times, way = times[:end], way[:end]
        for delay in np.arange(0.0, min(MAX_DELAY_S, float(times[-1])), 0.01):
            elapsed = np.maximum(times - delay, 0.0)
            fall = (times if is_falling else elapsed) ** 2 / 2
            for tau in TAUS:
                shape = response(elapsed, duration, tau)
                if (norm := float(shape @ shape)) < 1e-12:
                    continue
                # with momentum what it did before runs out too
                for rest in (
                    (way, way - np.outer(tau * (1 - np.exp(-times / tau)) - times, before))
                    if tau >= 0.25 and math.hypot(*before) > 20
                    else (way,)
                ):
                    fitted = shape @ rest / norm
                    self._keep_best(
                        best,
                        "zieht",
                        float(((rest - np.outer(shape, fitted)) ** 2).mean()),
                        (delay, fitted * tau, tau),
                    )
            for glide in GLIDES:  # a step: the same distance however long it presses
                shape = np.clip(elapsed / glide, 0.0, 1.0)
                if (norm := float(shape @ shape)) > 1e-12:
                    fitted = shape @ way / norm
                    self._keep_best(
                        best,
                        "schritt",
                        float(((way - np.outer(shape, fitted)) ** 2).mean()),
                        (delay, fitted, glide),
                    )
            for kind, shape in (("schub", response(elapsed, duration, 4.0)), ("stoss", elapsed)):
                if (elapsed > 0).sum() >= 4:
                    basis = np.stack([shape, fall], axis=1)
                    solution, *_ = np.linalg.lstsq(basis, way[:, 1], rcond=None)
                    self._keep_best(
                        best,
                        kind,
                        float(
                            ((way[:, 1] - basis @ solution) ** 2).mean() + (way[:, 0] ** 2).mean()
                        ),
                        (delay, (0.0, float(solution[0])), float(solution[1])),
                    )
        errors = {key: value[0] ** 0.5 for key, value in best.items()}
        if is_click:
            # the rest is compared with this: that nothing happened at all
            errors["zieht"] = float((way**2).sum(axis=1).mean()) ** 0.5
            best.pop("schub", None)
        # it was moving before: if that simply ran out, it was not this key
        if math.hypot(*before) > 20 and not is_falling:
            path, nothing = way + np.outer(times, before), 1e9
            for tau in TAUS[3:]:
                basis = np.stack([np.ones_like(times), tau * (1 - np.exp(-times / tau))], axis=1)
                nothing = min(
                    nothing,
                    float(
                        ((path - basis @ np.linalg.lstsq(basis, path, rcond=None)[0]) ** 2).mean()
                    )
                    ** 0.5,
                )
            if nothing < max(2.0, 1.25 * min(errors.values())):
                return None
        delay, move, glide = best["schritt"][1]
        # there it is, and the key is still down
        distance, is_across = (
            math.hypot(*move),
            (times > delay + glide) & (is_click or times < duration + 0.02),
        )
        if (
            distance > 8
            and (
                name not in HEADINGS
                or abs(move[0] * HEADINGS[name][0] + move[1] * HEADINGS[name][1]) > 0.7 * distance
            )
            and not is_falling
            and is_across.sum() >= 2
            and (is_click or duration > 0.12 and glide < duration - 0.03)
            and errors["schritt"] < max(2.0, 0.05 * distance)
            and errors["schritt"] + 0.5 < 0.8 * errors["zieht"]
        ):
            self.delay = self._blended(float(delay))
            return Control(name, "schritt", float(move[0]), float(move[1]), float(glide))
        # what falls comes back
        comes_back = way[-1, 1] - way[:, 1].min() > 5 or is_falling or is_at_rest
        kind = next(
            (
                sort
                for sort in sorted(
                    (sort for sort in ("stoss", "schub") if sort in best),
                    key=errors.__getitem__,
                )
                if comes_back
                and best[sort][1][1][1] < -60
                and best[sort][1][2] > 150
                and errors[sort] < 0.7 * errors["zieht"]
            ),
            "zieht",
        )
        delay, move, tau = best[kind][1]
        if is_click and kind == "zieht":
            return None
        # it is simply falling: that has nothing to do with this key
        if (
            kind == "zieht"
            and name in HEADINGS
            and HEADINGS[name][0]
            and abs(move[1]) > 3 * abs(move[0])
            and move[1] > 0
            and not is_falling
        ):
            self.fall = 900.0
            return None
        if math.hypot(*move) < 30:
            return None
        self.delay = self._blended(float(delay))
        if kind != "zieht":
            self.fall = tau
            self.floor_y = start_y if is_at_rest else None
            self.impulses, self.falls = [move[1] + before[1]], [tau]
            return (
                Control(name, "stoss", 0.0, move[1] + before[1])
                if kind == "stoss"
                else Control(name, "zieht", 0.0, 4.0 * move[1], 4.0)
            )
        x, y = (float(value) if abs(value) > 0.3 * max(abs(move)) else 0.0 for value in move)
        # across to it, it is a remainder from before, or something else pushed it
        if name in HEADINGS:
            if abs(x * HEADINGS[name][0] + y * HEADINGS[name][1]) < 0.4 * max(abs(x), abs(y)):
                return None
            x, y = x * abs(HEADINGS[name][0]), y * abs(HEADINGS[name][1])
        return Control(name, "zieht", x, y, float(tau))

    def _changes_direction(
        self, name: str, times: Any, way: Any, duration: float, before: Any
    ) -> Control | None:
        """Did it move by itself already, and has it been moving elsewhere just as fast since the
        key, also after letting go? Then the key only changes the direction.
        """
        fast = math.hypot(*before)
        if name not in HEADINGS or fast < 40:
            return None
        best = None
        for delay in np.arange(0.0, min(MAX_DELAY_S, float(times[-1])), 0.01):
            elapsed = np.maximum(times - delay, 0.0)
            if float(elapsed @ elapsed) > 1e-9:
                velocity = elapsed @ way / float(elapsed @ elapsed)
                error = float(((way - np.outer(elapsed, velocity)) ** 2).mean()) ** 0.5
                if best is None or error < best[0]:
                    best = error, float(delay), velocity
        if best is None or times[-1] < duration + best[1] + 0.06:
            return None
        error, delay, velocity = best
        x, y = velocity[0] + before[0], velocity[1] + before[1]
        pace, forwards = math.hypot(x, y), x * HEADINGS[name][0] + y * HEADINGS[name][1]
        if (
            error > max(2.5, 0.03 * fast)
            or math.hypot(*velocity) < 0.5 * fast
            or abs(pace - fast) > 0.3 * fast
            or forwards < 0.95 * pace
        ):
            return None
        self.delay = self._blended(delay)
        return Control(name, "richtung", pace * HEADINGS[name][0], pace * HEADINGS[name][1])

    def _all_directions(self, name: str) -> None:
        """If it knows it for one, the rest is a matter of course: the same speed in each."""
        speed = math.hypot(self.keys[name].x, self.keys[name].y)
        for key in WASD.values() if name in WASD.values() else WASD:
            if not self.with_keys or key in self.with_keys:
                self.keys[key] = Control(
                    key,
                    "richtung",
                    speed * HEADINGS[key][0],
                    speed * HEADINGS[key][1],
                    is_certain=key == name,
                )

    def _moves_evenly(self) -> bool:
        """Does it move evenly without it pressing anything? What falls gets faster."""
        recent, earlier = (
            [position for position in self.positions if self.image_at - position[0] < 0.13],
            [position for position in self.positions if 0.1 <= self.image_at - position[0] < 0.27],
        )
        if self.key_history[-1][1] or len(recent) < 2 or len(earlier) < 2:
            return False
        (earlier_x, earlier_y), (recent_x, recent_y) = (
            (
                (row[-1][1] - row[0][1]) / (row[-1][0] - row[0][0]),
                (row[-1][2] - row[0][2]) / (row[-1][0] - row[0][0]),
            )
            for row in (earlier, recent)
        )
        return (
            math.hypot(recent_x, recent_y) > 40
            and math.hypot(recent_x - earlier_x, recent_y - earlier_y)
            < 0.25 * math.hypot(recent_x, recent_y) + 12
        )

    def _blended(self, delay: float) -> float:
        return (
            min(delay, 0.12)
            if not self.keys
            else min((self.delay + delay) / 2, 1.3 * self.delay + 0.01)
        )

    @staticmethod
    def _keep_best(best: dict, kind: str, error: float, what: Any) -> None:
        if kind not in best or error < best[kind][0]:
            best[kind] = error, what

    def _test_mouse(self) -> None:
        """Does it follow the mouse?

        Twice to another place, and each time look whether it comes along.
        """
        if self.place is None:
            return
        followed: list[Any] = []
        speeds = []
        for share_x, share_y in ((0.3, 0.35), (0.7, 0.65)):
            start_x, start_y = self.place
            target_x, target_y = self.width * share_x, self.height * share_y
            self._point_mouse(target_x, target_y)
            from_, samples = self.ground.clock(), []
            while self.ground.clock() - from_ < 0.45:
                if self.look():
                    samples.append((self.image_at - from_, *self.place))
            if len(samples) < 2 or self.place is None:
                return
            followed.append(
                tuple(
                    (self.place[i] - (start_x, start_y)[i]) / away
                    if abs(away := (target_x, target_y)[i] - (start_x, start_y)[i]) > 30
                    else None
                    for i in (0, 1)
                )
            )
            distance = math.hypot(self.place[0] - start_x, self.place[1] - start_y)
            at = next(
                (
                    when
                    for when, x, y in samples
                    if math.hypot(x - start_x, y - start_y) > 0.7 * distance
                ),
                0.3,
            )
            speeds.append(0.7 * distance / max(at - DELAY_S, 0.016))
        shares = [
            max((entry[i] for entry in followed if entry[i] is not None), default=0.0)
            if all(entry[i] is None or entry[i] > 0.15 for entry in followed)
            else 0.0
            for i in (0, 1)
        ]
        if max(shares) > 0.3:
            self.mouse = (*shares, min(max(speeds), 6000.0))

    # -- deciding ---------------------------------------------------------------------------------
    def _things(self, times: Any) -> tuple[np.ndarray, np.ndarray]:
        """Where obstacles (time, piece, 4) and targets are at these times."""
        collected: dict[str, list] = {"weg": [], "hin": []}
        current = [
            track
            for track in self.tracks
            if track.group == "weg" or track.positions[-1][0] > track.ignored_until
        ]
        for track in current if any(track.group == "hin" for track in current) else self.tracks:
            for box in track.parts if track.group == "weg" else [track.box]:
                collected[track.group].append((*box, *track.speed, track.positions[-1][0]))
        if self.spot is not None:
            collected["hin"].append(
                (
                    self.spot[0] - 4,
                    self.spot[1] - 4,
                    self.spot[0] + 4,
                    self.spot[1] + 4,
                    0.0,
                    0.0,
                    self.image_at,
                )
            )
        finished = []
        for group in ("weg", "hin"):
            if not collected[group]:
                finished.append(np.zeros((len(times), 0, 4), np.float32))
                continue
            data = np.array(collected[group], np.float32)
            passed = times[:, None] - (data[:, 6] - self.image_at)[None, :]
            moved_x, moved_y = data[:, 4] * passed, data[:, 5] * passed
            # where they have bounced off so far, the path is folded back
            for moved, axis, limit in ((moved_x, 0, self.width), (moved_y, 1, self.height)):
                bounces_low, bounces_high = (
                    turned > vanished
                    for turned, vanished in (
                        self.bounces.get((group, axis + side), (0, 0)) for side in (0, 2)
                    )
                )
                if bounces_low:
                    border = -data[:, axis][None, :]
                    moved[:] = np.where(moved < border, 2 * border - moved, moved)
                if bounces_high:
                    border = limit - data[:, axis + 2][None, :]
                    moved[:] = np.where(moved > border, 2 * border - moved, moved)
            finished.append(
                np.stack(
                    [
                        data[:, 0] + moved_x,
                        data[:, 1] + moved_y,
                        data[:, 2] + moved_x,
                        data[:, 3] + moved_y,
                    ],
                    axis=2,
                )
            )
        return tuple(finished)

    def _costs(self, paths: Any, times: Any, dt: float = STEP_S) -> np.ndarray:
        """How good is each path (path, time, 2)?

        In seconds, smaller is better: hitting something costs the most, then the time to the next
        target.
        """
        obstacles, targets = self._things(times)
        path_count, time_count = paths.shape[:2]
        x, y, half_width, half_height = (
            paths[:, :, 0, None],
            paths[:, :, 1, None],
            self.figure_width / 2,
            self.figure_height / 2,
        )
        costs = np.zeros(path_count, np.float32)
        air = (
            float(self.clearance)
            if self.clearance is not None
            else 8 + 0.35 * max(self.figure_width, self.figure_height)
        )

        def gap_to(boxes: Any) -> Any:
            return np.maximum(
                np.maximum(
                    boxes[None, :, :, 0] - x - half_width, x - half_width - boxes[None, :, :, 2]
                ),
                np.maximum(
                    boxes[None, :, :, 1] - y - half_height, y - half_height - boxes[None, :, :, 3]
                ),
            )

        if obstacles.shape[1]:  # only what comes near at all in this time
            (left, top), (right, bottom), margin = (
                paths.min(axis=(0, 1)),
                paths.max(axis=(0, 1)),
                1.5 * air + 20,
            )
            obstacles = obstacles[
                :,
                (
                    (obstacles[:, :, 0] < right + half_width + margin)
                    & (obstacles[:, :, 2] > left - half_width - margin)
                    & (obstacles[:, :, 1] < bottom + half_height + margin)
                    & (obstacles[:, :, 3] > top - half_height - margin)
                ).any(axis=0),
            ]
        if obstacles.shape[1]:
            gaps = gap_to(obstacles).min(axis=2)
            hits = gaps < 1.5
            first = np.where(hits.any(axis=1), hits.argmax(axis=1), time_count)
            costs += np.where(first < time_count, 30 + 20 * (time_count - first) / time_count, 0)
            closeness = np.clip((air + 14 * times[None, :] - gaps) / air, 0, 1.6) ** 2
            costs += 2.2 * dt * (closeness * np.linspace(1.6, 0.5, time_count)[None, :]).sum(axis=1)
            if not self.has_target:
                costs -= 0.25 * np.clip(gaps.min(axis=1), 0, 150) / 150
        if targets.shape[1]:
            target_gaps = gap_to(targets)
            is_reached = target_gaps < 0
            # (path, target)
            first = np.where(is_reached.any(axis=1), is_reached.argmax(axis=1), time_count)
            pace = max(self._pace(), 60.0)
            at_end = np.hypot(
                (targets[-1, :, 0] + targets[-1, :, 2]) / 2 - paths[:, -1, 0, None],
                (targets[-1, :, 1] + targets[-1, :, 3]) / 2 - paths[:, -1, 1, None],
            )
            # if there is a wall in between, the way around it counts
            if (detour := self._detour(targets[0])) is not None:
                at_end = np.maximum(at_end, detour(paths[:, -1, 0], paths[:, -1, 1])[:, None])
                # closer already on the way: on the coarse grid «soon» would otherwise be as good as
                # «now», and it would never set off
                costs += 0.3 * detour(paths[:, 3::4, 0], paths[:, 3::4, 1]).mean(axis=1) / pace
            durations = np.where(first < time_count, first * dt, time_count * dt + at_end / pace)
            # it only moves on a line: what counts is where the target crosses it, not where it is
            # right now
            if (crossing := self._where_it_passes(times[0] - dt)) is not None:
                axis, places, arrivals = crossing
                way_there = np.abs(paths[:, -1, axis, None] - places[None, :]) / pace
                # close on average already: rather go there now than at the last moment
                durations = np.where(
                    first < time_count,
                    first * dt,
                    arrivals[None, :]
                    + 3 * np.maximum(time_count * dt + way_there - arrivals[None, :], 0)
                    + 0.5
                    * np.abs(paths[:, :, axis, None] - places[None, None, :]).mean(axis=1)
                    / pace,
                )
            durations = np.sort(durations, axis=1)
            costs += durations[:, 0]
            if durations.shape[1] > 1:
                costs += 0.3 * durations[:, 1]
        elif not self.has_target:  # only dodging: in the middle there is room on both sides
            costs += 0.35 * (
                np.abs(paths[:, -1, 0] - self.width / 2) / self.width
                + np.abs(paths[:, -1, 1] - self.height / 2) / self.height * (self.fall > 0)
            )
        return costs

    def _where_it_passes(self, from_: float) -> Any:
        """A paddle, a basket: if it only steers across (or only up and down), where and when does
        each target arrive at its height? (axis, places, seconds) or None. If it does not come
        within four seconds, the place after that holds.
        """
        moves = (
            [(self.mouse[0] > 0.3, self.mouse[1] > 0.3)]
            if self.mouse is not None
            else [(abs(control.x) > 1, abs(control.y) > 1) for control in self.keys.values()]
        )
        axes = [any(move[i] for move in moves) for i in (0, 1)]
        if (
            self.place is None
            or self.fall
            or self._missing
            or axes[0] == axes[1]
            or not any(
                track.group == "hin" and math.hypot(*track.speed) > 25 for track in self.tracks
            )
        ):
            return None
        axis = 0 if axes[0] else 1
        times = from_ + 0.05 * np.arange(1, 81, dtype=np.float32)
        _, targets = self._things(times)
        across = 1 - axis
        half = (self.figure_height if across else self.figure_width) / 2
        is_level = (targets[:, :, across] < self.place[across] + half) & (
            targets[:, :, across + 2] > self.place[across] - half
        )
        first = np.where(is_level.any(axis=0), is_level.argmax(axis=0), len(times) - 1)
        i = np.arange(targets.shape[1])
        return (
            axis,
            (targets[first, i, axis] + targets[first, i, axis + 2]) / 2,
            times[first] - from_ + np.where(is_level.any(axis=0), 0.0, 2.0),
        )

    def _detour(self, targets: Any) -> Any:
        """How far is it from anywhere to the next target, around everything that stands firmly?

        A function (x, y) -> pixels, calculated on a coarse grid; None if nothing is in the way.
        """
        solid = [
            box
            for track in self.tracks
            if track.group == "weg"
            and not track.is_new
            and math.hypot(*track.speed) < 8
            and self.image_at - track.since > 0.3
            for box in track.parts
            if max(box[2] - box[0], box[3] - box[1])
            > 1.5 * max(self.figure_width, self.figure_height)
        ]
        if not solid or self.mouse is not None:
            return None
        cell = max(0.7 * min(self.figure_width, self.figure_height), self.width / 60, 8.0)
        columns, rows = (
            np.arange(cell / 2, self.width, cell),
            np.arange(cell / 2, self.height, cell),
        )
        blocked = np.zeros((len(rows), len(columns)), bool)
        for left, top, right, bottom in solid:
            blocked |= (
                (rows > top - self.figure_height / 2 - 3)
                & (rows < bottom + self.figure_height / 2 + 3)
            )[:, None] & (
                (columns > left - self.figure_width / 2 - 3)
                & (columns < right + self.figure_width / 2 + 3)
            )[None, :]
        distance = np.full((len(rows) + 2, len(columns) + 2), 1e6)
        for left, top, right, bottom in targets:
            distance[1:-1, 1:-1][
                ((rows >= top - cell) & (rows <= bottom + cell))[:, None]
                & ((columns >= left - cell) & (columns <= right + cell))[None, :]
                & ~blocked
            ] = 0.0
        for _ in range(3 * (len(columns) + len(rows))):
            inner = distance[1:-1, 1:-1]
            new = np.minimum.reduce(
                [
                    inner,
                    distance[:-2, 1:-1] + cell,
                    distance[2:, 1:-1] + cell,
                    distance[1:-1, :-2] + cell,
                    distance[1:-1, 2:] + cell,
                    distance[:-2, :-2] + 1.41 * cell,
                    distance[:-2, 2:] + 1.41 * cell,
                    distance[2:, :-2] + 1.41 * cell,
                    distance[2:, 2:] + 1.41 * cell,
                ]
            )
            new[blocked] = 1e6
            if np.array_equal(new, inner):
                break
            distance[1:-1, 1:-1] = new
        distance = np.where(distance >= 1e6, 2 * (self.width + self.height), distance)
        return lambda at_x, at_y: distance[
            1 + np.clip((at_y / cell).astype(int), 0, len(rows) - 1),
            1 + np.clip((at_x / cell).astype(int), 0, len(columns) - 1),
        ]

    def _pace(self) -> float:
        if self.mouse is not None:
            return float(self.mouse[2])
        return max(
            (
                math.hypot(control.x, control.y) / (self.step_s if control.kind == "schritt" else 1)
                for control in self.keys.values()
                if control.kind != "stoss"
            ),
            default=200.0,
        )

    def decide(self) -> None:
        """Begin the best of all paths. With the next image it calculates anew."""
        if (
            self.place is None
            or self.gone_since is not None
            and self.ground.clock() - self.gone_since > 0.15
        ):
            return self._hold([])
        # everything is still standing: some games only begin with the first key
        if (
            self.still_since is not None
            and not self.was_alive
            and self.image_at - self.still_since > 0.5 * (1 + self.nudges)
        ):
            self.nudges += 1
            lifts = next(
                (
                    name
                    for name, control in self.keys.items()
                    if control.kind == "stoss" or self.fall and control.y < 0
                ),
                None,
            )
            self._hold([])
            # perhaps the closing window from last time is still there: exactly one button in it,
            # then that is the one
            if not self._checked_at_start:
                self._checked_at_start, field = True, self.field
                if (
                    only_one := reflex_button.the_only_one(
                        self.run, field.x, field.y, field.x + field.width, field.y + field.height
                    )[0]
                ) is not None:
                    self._begin_with(("knopf", *only_one), self.small_image)
                    self.nudges = 1
                    return None
            what = lifts or ("space" if self.nudges % 2 else "klick")
            # if the cursor is on a button, the key would press it
            return (
                None
                if what != "klick" and self.run.focus(fresh=True).role in BUTTON_ROLES
                else self._tap(what)
            )
        # the first time something got in the way
        if (
            self._missing
            and self.ground.clock() - self._missing_at > 2.0
            and (passed := self.ground.clock() - self.began) > 1.5
            and self._room() > max(90 - 20 * (passed - 1.5), 35)
            and self._stays_clear(0.9, max(40 - 8 * (passed - 1.5), 12))
        ):
            return self._catch_up()
        now = self.ground.clock() + self.delay
        (x, y), speed = self._ahead(now)
        if self.mouse is not None:
            return self._steer_by_mouse(x, y, now)
        if self.fall:
            return self._against_falling(x, y, speed, now)
        glide, turns = self._glide(), self._has("richtung")
        self.step_s = max(
            math.ceil(TAP_S / self.tick - 0.1) * self.tick,
            0.04,
            glide + 0.5 * self.tick if glide > 0.02 else 0,
        )
        # in the middle of a step: some games only take the next one afterwards
        if glide > 0.02 and self.taps and self.ground.clock() < self.taps[-1][0] + glide:
            return None
        # if it goes in steps, it also calculates in whole ones, and as fast as it really taps
        dt = self.step_s if self._has("schritt") else STEP_S
        steps = round(HORIZON_S / dt)
        times = now - self.image_at + dt * np.arange(1, steps + 1, dtype=np.float32)
        actions = self._actions()
        forces = np.array([self._force_of(action_) for action_ in actions], np.float32)
        if turns:  # doing nothing means here: on as now
            forces[0] = speed
        count, moments = len(actions), [1, 3, 6, 11, 17] if dt < 0.09 else [1, 2, 3, 4, 6]
        first = np.concatenate(
            [np.arange(count), np.repeat(np.arange(count), count * len(moments))]
        )
        then = np.concatenate(
            [np.arange(count), np.tile(np.repeat(np.arange(count), len(moments)), count)]
        )
        change = np.concatenate([np.full(count, steps), np.tile(np.array(moments), count * count)])
        good = (first != then) | (np.arange(len(first)) < count)
        if turns:
            # in some games one must not turn round on the spot
            good &= ((forces[first] * forces[then]).sum(axis=1) > -1) | (then == 0)
        first, then, change = first[good], then[good], change[good]
        then = np.where(then == 0, first, then) if turns else then
        tau = max(
            (control.tau for control in self.keys.values() if control.kind == "zieht"),
            default=0.004,
        )
        decay, paths = math.exp(-dt / tau), np.empty((len(first), steps, 2), np.float32)
        place, speeds = (
            np.tile(np.array([x, y], np.float32), (len(first), 1)),
            np.tile(np.array(speed if tau > 0.02 else (0, 0), np.float32), (len(first), 1)),
        )
        low, high = (
            np.array(
                [
                    max(self.figure_width / 2, self.barrier[0]),
                    max(self.figure_height / 2, self.barrier[1]),
                ],
                np.float32,
            ),
            np.array(
                [
                    min(self.width - self.figure_width / 2, self.barrier[2]),
                    min(self.height - self.figure_height / 2, self.barrier[3]),
                ],
                np.float32,
            ),
        )
        for k in range(steps):
            push = forces[np.where(k < change, first, then)]
            new_speeds = push + (speeds - push) * decay
            place = np.minimum(
                np.maximum(
                    place + (new_speeds if tau < 0.02 else (speeds + new_speeds) / 2) * dt, low
                ),
                high,
            )
            speeds, paths[:, k] = new_speeds, place
        # if a step takes longer, what is in the way meanwhile counts too
        if (parts := math.ceil(dt / STEP_S - 0.3)) > 1:
            before = np.concatenate(
                [np.broadcast_to(np.array([x, y], np.float32), (len(paths), 1, 2)), paths[:, :-1]],
                axis=1,
            )
            paths = np.stack(
                [before + (paths - before) * (i + 1) / parts for i in range(parts)], axis=2
            ).reshape(len(paths), steps * parts, 2)
            dt = dt / parts
            times = now - self.image_at + dt * np.arange(1, steps * parts + 1, dtype=np.float32)
        costs = self._costs(paths, times, dt)
        # where it has never been, it perhaps cannot get to: then it would still be standing here
        if glide and self.reached is not None:
            here = np.clip(
                paths,
                np.array(self.reached[:2], np.float32),
                np.array(self.reached[2:], np.float32),
            )
            if (is_beyond := (np.abs(here - paths) > 9).any(axis=(1, 2))).any():
                costs[is_beyond] = 0.65 * costs[is_beyond] + 0.35 * self._costs(
                    here[is_beyond], times, dt
                )
        if turns:  # it does not stop by itself: at the border it is usually over
            at_border = ((paths < low + 4) | (paths > high - 4)).any(axis=2)
            border_from = np.where(at_border.any(axis=1), at_border.argmax(axis=1), len(times))
            # this long after the last turn: if the border only comes later, it just turns away once
            # more before it
            room = (border_from - np.where(first != then, change * parts, 0)) * dt
            costs += np.where(
                border_from == len(times),
                0,
                np.where(room > 0.35, 0.6, 28 + 20 * (len(times) - border_from) / len(times)),
            )
        costs += (
            0.02 * np.array([action_ != self.last_action for action_ in actions])[first]
            + 0.004 * np.array([len(action_) for action_ in actions])[first]
        )
        action = actions[first[int(costs.argmin())]]
        self.last_action = action
        taps = [name for name in action if self.keys[name].kind in ("schritt", "richtung")]
        self._hold([name for name in action if name not in taps])
        for name in taps:
            if self.ground.clock() - max(
                (when for when, tapped in self.taps if tapped == name), default=-1e9
            ) >= (self.delay + self.tick if turns else max(glide, TAP_S) - 0.1 * self.tick):
                self._tap(name)

    def _actions(self) -> list[frozenset]:
        """What it can press at the same time: nothing, one, or two that steer differently."""
        controls = [control for control in self.keys.values() if control.kind != "stoss"]
        result = [frozenset(), *(frozenset([control.name]) for control in controls)]
        if self._has("richtung"):  # one at a time, and not the one it is already moving in
            (_, speed), pace = self._ahead(self.ground.clock() + self.delay), max(self._pace(), 1.0)
            return [
                frozenset(),
                *(
                    frozenset([control.name])
                    for control in controls
                    if control.kind == "richtung"
                    and abs(control.x * speed[0] + control.y * speed[1])
                    < 0.5 * pace * math.hypot(*speed)
                ),
            ]
        for i, one in enumerate(controls):
            for other in controls[i + 1 :]:
                if abs(one.x * other.x + one.y * other.y) < 0.5 * math.hypot(
                    one.x, one.y
                ) * math.hypot(other.x, other.y):
                    result.append(frozenset([one.name, other.name]))
        return result[:12]

    def _force_of(self, action: Any) -> tuple[float, float]:
        factors = [1 / self.step_s if self.keys[name].kind == "schritt" else 1.0 for name in action]
        x, y = self._diagonal(
            sum(self.keys[name].x * factor for name, factor in zip(action, factors, strict=False)),
            sum(self.keys[name].y * factor for name, factor in zip(action, factors, strict=False)),
        )
        return x + self.drift[0], y + self.drift[1]

    def _steer_by_mouse(self, x: float, y: float, now: float) -> None:
        steps = round(HORIZON_S / STEP_S)
        times = now - self.image_at + STEP_S * np.arange(1, steps + 1, dtype=np.float32)
        _, targets = self._things(times)
        places = [
            (self.width * (i + 0.5) / 12, self.height * (k + 0.5) / 8)
            for i in range(12 if self.mouse[0] > 0.3 else 1)
            for k in range(8 if self.mouse[1] > 0.3 else 1)
        ]
        places += [
            (x + radius * math.cos(angle), y + radius * math.sin(angle))
            for radius in (30, 70, 130)
            for angle in np.arange(0, 6.28, 0.785)
        ] + [(x, y)]
        places += [
            ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            for i in (2, 6, 12, 20)
            for box in targets[min(i, steps - 1)]
        ]
        spots = np.array(places, np.float32)
        spots = np.stack(
            [
                np.clip(spots[:, 0], self.figure_width / 2, self.width - self.figure_width / 2)
                if self.mouse[0] > 0.3
                else np.full(len(spots), x),
                np.clip(spots[:, 1], self.figure_height / 2, self.height - self.figure_height / 2)
                if self.mouse[1] > 0.3
                else np.full(len(spots), y),
            ],
            axis=1,
        )
        ways = spots - np.array([x, y], np.float32)
        distances = np.maximum(np.hypot(ways[:, 0], ways[:, 1]), 1e-3)
        shares = np.minimum(
            self.mouse[2] * STEP_S * np.arange(1, steps + 1)[None, :] / distances[:, None], 1.0
        )
        paths = np.array([x, y], np.float32) + ways[:, None, :] * shares[:, :, None]
        costs = self._costs(paths.astype(np.float32), times) + 0.05 * distances / max(
            self.width, self.height
        )
        i = int(costs.argmin())
        if (
            self._mouse_place is None
            or math.hypot(spots[i][0] - self._mouse_place[0], spots[i][1] - self._mouse_place[1])
            > 3
        ):
            self._point_mouse(float(spots[i][0]), float(spots[i][1]))

    def _against_falling(self, x: float, y: float, speed: Any, now: float) -> None:
        """It falls, and a key lifts it: a bit with every tap or as long as it is down.

        What is calculated is at which height to keep it, first here and then there: below the
        height it presses. If it stands on a ground, the only question is when it jumps.
        """
        control = next(
            (control for control in self.keys.values() if control.kind == "stoss"), None
        ) or min(self.keys.values(), key=lambda control: control.y)
        is_impulse = control.kind == "stoss"
        if is_impulse:
            self._learn_impulse(control)
        if self.floor_y is not None and self.place[1] > self.floor_y + 6:
            self.floor_y = None
        if self.other_keys and self._does_not_lift(control):
            del self.keys[control.name]
            control.name, self.in_vain = self.other_keys.pop(0), 0
            self.keys[control.name] = control
        dt, steps, half = 0.04, 45, self.figure_height / 2
        times = now - self.image_at + dt * np.arange(1, steps + 1, dtype=np.float32)
        if self.floor_y is not None:
            jump_at = np.arange(-1, 26)
            count = len(jump_at)
        else:
            level_count = min(max(round(self.height / 40), 8), 16)
            levels, moments = (
                np.linspace(half + 12, self.height - half - 8, level_count, dtype=np.float32),
                np.array([5, 11, 18]),
            )
            first, then, change = (
                np.repeat(levels, level_count * 3),
                np.tile(np.repeat(levels, 3), level_count),
                np.tile(moments, level_count * level_count),
            )
            count = len(first)
        heights, speeds, paths = (
            np.full(count, y, np.float32),
            np.full(count, speed[1], np.float32),
            np.empty((count, steps, 2), np.float32),
        )
        last, push, lead = np.full(count, -9.0), control.y / control.tau, dt if is_impulse else 0.2
        may_from = max(
            0,
            math.ceil(
                (max((when for when, _ in self.taps), default=-1e9) + TAP_S - self.ground.clock())
                / dt
            ),
        )
        at_once = np.zeros(count, bool)
        for k in range(steps):
            if self.floor_y is not None:
                taps = (jump_at == k) & (heights > self.floor_y - 4)
            else:
                taps = heights + speeds * lead > np.where(k < change, first, then)
            if is_impulse:
                taps &= (k - last >= 2) & (k >= may_from)
            last[taps] = k
            if k == 0:
                at_once = taps
            force = self.fall + (0 if is_impulse else np.where(taps, push, 0.0))
            speeds = (np.where(taps, control.y, speeds) if is_impulse else speeds) + force * dt
            heights = heights + (speeds - force * dt / 2) * dt
            if self.floor_y is not None:
                speeds, heights = (
                    np.where(heights >= self.floor_y, 0, speeds),
                    np.minimum(heights, self.floor_y),
                )
            paths[:, k, 0], paths[:, k, 1] = x, heights
        costs = self._costs(paths, times, dt)
        if self.floor_y is None:  # at the top and the bottom it is usually over too
            outside = (paths[:, :, 1] < half + 3) | (paths[:, :, 1] > self.height - half - 3)
            border_from = np.where(outside.any(axis=1), outside.argmax(axis=1), steps)
            costs += np.where(border_from < steps, 28 + 20 * (steps - border_from) / steps, 0)
        else:
            costs += 0.05 * (jump_at >= 0)
        presses = bool(at_once[int(costs.argmin())])
        if not is_impulse:
            self._hold([control.name] if presses else [])
        elif presses:
            self._tap(control.name)

    def _does_not_lift(self, control: Control) -> bool:
        """Did it press, and it kept falling anyway? Twice, then it is the wrong key."""
        at = (
            max((when for when, name in self.taps if name == control.name), default=None)
            if control.kind == "stoss"
            else next(
                (
                    when
                    for when, keys in self.key_history
                    if control.name in keys and self.image_at - when < 1.0
                ),
                None,
            )
        )
        if at is None or at == self._pressed_at or self.image_at - at - self.delay < 0.1:
            return False
        self._pressed_at = at
        flight = [(when, y) for when, _, y in self.positions if when > at + self.delay]
        # a push only slows down at first: does it go on falling as fast as if nothing were held?
        if control.kind != "stoss":
            if len(flight) < 6 or flight[-1][0] - flight[0][0] < 0.25:
                self._pressed_at = None
                return False
            times, y = np.array(flight).T
            acceleration = 2 * float(np.polyfit(times - times[0], y, 2)[0])
            self.in_vain = self.in_vain + 1 if acceleration > 0.5 * self.fall else -99
        elif len(flight) >= 2:
            self.in_vain = self.in_vain + 1 if flight[-1][1] - flight[0][1] > 4 else -99
        return self.in_vain >= 2

    def _learn_impulse(self, control: Control) -> None:
        """From every flight between two impulses: how fast does it fall, how strong was the
        impulse, and when after the tap did it come? The bend tells the last: where the path
        before and the one after cross.
        """
        tapped = [when for when, name in self.taps if name == control.name]
        from_ = max(
            (when for when in tapped if when < self.image_at - 0.1 - self.delay), default=None
        )
        if (
            from_ is None
            or self._learned_from == from_
            or any(from_ < when and when + self.delay < self.image_at for when in tapped)
        ):
            return
        flight = [(at - from_, y) for at, _, y in self.positions if at > from_ + self.delay + 0.025]
        if len(flight) < 4 or flight[-1][0] - flight[0][0] < 0.12:
            return
        times, y = np.array(flight).T
        if len(flight) >= 6 and times[-1] - times[0] > 0.2:
            (_, impulse, gravity), *_ = np.linalg.lstsq(
                np.stack([np.ones_like(times), times, times * times / 2], axis=1), y, rcond=None
            )
            if impulse < -40 and 0.4 * self.fall < gravity < 2.5 * self.fall:
                self.falls = [*self.falls, float(gravity)][-7:]
        gravity = float(np.median(self.falls or [self.fall]))
        (place, speed), *_ = np.linalg.lstsq(
            np.stack([np.ones_like(times), times], axis=1),
            y - gravity * times * times / 2,
            rcond=None,
        )
        before, self._flight = self._flight, (from_, float(place), float(speed))
        self._learned_from, self.fall = from_, gravity
        if before is not None and 0 < (passed := from_ - before[0]) < 1.5:
            # the old path, extended to the new tap
            old_height, old_speed = (
                before[1] + before[2] * passed + gravity * passed * passed / 2,
                before[2] + gravity * passed,
            )
            if (
                abs(old_speed - speed) > 120
                and -0.01 <= (bend := (place - old_height) / (old_speed - speed)) <= MAX_DELAY_S / 2
            ):
                self.delays, self.impulses = (
                    [*self.delays, max(bend, 0.0)][-7:],
                    [*self.impulses, float(speed + gravity * bend)][-7:],
                )
                self.delay = 0.7 * self.delay + 0.3 * float(np.median(self.delays))
                control.y = float(np.median(self.impulses))

    # -- the game ---------------------------------------------------------------------------------
    def why_over(self) -> str:
        """Why the game is over, otherwise ""."""
        at = self.ground.clock()
        if self.button_there:
            return "mitten im Feld steht jetzt ein Knopf"
        if self.gone_since is not None and at - self.gone_since > GONE_S:
            return "die Figur ist weg"
        # if only the figure moves here anyway, stillness does not mean anything yet
        if self.still_since is not None and at - self.still_since > (
            STILL_S if self.was_alive and self.is_moving else 4 * STILL_S
        ):
            return "es bewegt sich nichts mehr"
        if self.deaf_since is not None and at - self.deaf_since > DEAF_S:
            return "die Figur hört nicht mehr"
        if (
            self.has_target
            and self.has_learned
            and not self.collected
            and self.retries < 3
            and not (self.matches[0] >= 8 and self.matches[0] > 3 * self.matches[1])
            and at - max(self.learned_at, self.began or at) > NO_TARGET_S * (1 + self.retries)
            and any(track.group == "hin" for track in self.tracks)
        ):
            self.retries += 1
            return NOTHING_REACHED
        return ""

    def finish(self, why: str, score: float | None = None) -> None:
        run = self.run
        run.release_all()
        self.tapped_down.clear()
        run._sample, run._changed_at = None, self.ground.clock()
        if self.began is not None:
            end = min(
                moment
                for moment in (
                    self.gone_since,
                    self.still_since,
                    self.deaf_since,
                    self.ground.clock(),
                )
                if moment is not None
            )
            game = {
                "s": round(max(end - self.began, 0.0), 1),
                "ziele": self.collected if self.has_target and self.spot is None else None,
                "warum": why,
                "um": round(self.ground.clock() - run.began, 2),
            }
            self._touched = []
            if why and self.good_images and self.avoids:
                # in the very last one «Game over» may already cover it
                _, image, place, room, known = next(
                    (entry for entry in reversed(self.good_images) if entry[0] < end - 0.02),
                    self.good_images[0],
                )
                game["woran"] = (
                    "hindernis"
                    if room < 26
                    else next(
                        (f"{colour}" for colour in self._suspects(image, place, known)),
                        "rand"
                        if min(place[0], place[1], self.width - place[0], self.height - place[1])
                        < max(self.figure_width, self.figure_height) / 2 + 12
                        else "",
                    )
                )
            # at the beginning the end of last time was perhaps still there: that was no game
            if self.games or game["s"] >= 1.0 or not why:
                self.games.append(game)
        self.began = None

    def _suspects(self, image: Any, place: Any, known: Any) -> list[tuple]:
        """What was next to it at the end and rarely otherwise.

        The rarest comes first. If it was so often that it is no coincidence any more, it avoids it
        from now on. What it has touched already without the game being over was not it.
        """
        self.endings, self._touched = self.endings + 1, []
        there = list(
            {
                id(entry): entry
                for colour, _ in self._strangers(image, place, known)
                for entry in (self._remember_beside(colour),)
            }.values()
        )
        self._unexplained.append(there)
        for entry in there:
            entry[2] += 1
        possible = sorted((entry for entry in there if entry[3] <= 1), key=self._usually_beside)
        for entry in possible:
            if (
                self._is_no_coincidence(entry)
                and not any(_is_same_colour(entry[0], colour) for colour in self.extras)
                and len(self.extras) < 4
            ):
                self.extras.append(entry[0])
                self.eyes.wanted.append(("weg", entry[0]))
                self._explain_with(entry)
        return [entry[0] for entry in possible if self._usually_beside(entry) < 0.25]

    def _is_no_coincidence(self, entry: list) -> bool:
        """Was it next to it at the end much more often than it usually is?"""
        chance = self._usually_beside(entry)
        return (
            entry[2] >= 2
            and sum(
                math.comb(self.endings, k) * chance**k * (1 - chance) ** (self.endings - k)
                for k in range(entry[2], self.endings + 1)
            )
            < 0.02
        )

    def _explain_with(self, obstacle: list) -> None:
        """This was the obstacle in these endings: they say nothing about what else was there.

        A line between two lanes lies next to every crash with a car that comes while it changes.
        """
        for there in self._unexplained:
            if any(entry is obstacle for entry in there):
                for entry in there:
                    if entry is not obstacle:
                        entry[2] -= 1
        self._unexplained = [
            there for there in self._unexplained if not any(entry is obstacle for entry in there)
        ]

    def new_game(self) -> bool:
        """Starts a new one the way it last worked, the way Claude named it, with the only button
        that is newly there, or with what usually works: space bar, a click into the field. Never
        Enter of its own accord. True: it is running again.
        """
        run, tried = self.run, []
        self.ended_at = min(
            (
                moment
                for moment in (self.gone_since, self.still_since, self.deaf_since)
                if moment is not None
            ),
            default=self.ground.clock() - 1.0,
        )
        # the closing window is perhaps only just opening: what shows that it is running again is
        # the image with it, not the one from before
        run._sleep(0.1)
        run._image = None
        end_image = self.small_image = run._piece(self.field)[::6, ::6].astype(np.int16)
        for way in (
            self.began_with,
            self.restart,
            *([("knopf", *run.again, run.again_name)] if run.again and run.again_name else []),
        ):
            if way is not None and way not in tried:
                tried.append(way)
                if self._begin_with(way, end_image, way == self.restart):
                    return True
        # None: is there a button? Perhaps only after the space bar
        for way in (
            None,
            "space",
            None,
            "klick",
            *(control.name for control in self.keys.values() if control.kind == "stoss"),
            "r",
        ):
            if way is None:
                # that is the one, or there is none: after that it does not press anything else on
                # the off chance
                if (button := self._find_button()) is not None:
                    return self._begin_with(button, end_image)
            elif way not in tried:
                tried.append(way)
                if self._begin_with(way, end_image):
                    return True
        self.began = None
        return False

    def _begin_with(self, way: Any, end_image: Any, was_named: bool = False) -> bool:
        """An attempt to start a new game: a key, "klick" into the field, a place (x, y) or
        ("knopf", x, y on the screen, label). was_named: Claude named it from the image. If the
        button there is no longer called what it was last time, or there is a price on it, it
        leaves it. With a key it never presses a button that the cursor is on.
        """
        run, ground = self.run, self.ground
        self._reset_game()
        self.small_image, name = end_image, self.new_name
        try:
            if type(way) in (list, tuple) and way[0] == "knopf":
                before, run.button_only, began = run.button_only, True, run.began
                try:
                    run._new_round(*way[1:])
                finally:
                    run.button_only, run.began = before, began
            elif type(way) in (list, tuple):
                target = ground.target_at(*run._on_screen(*run._place(*way)))
                run.halt()
                if target.role in BUTTON_ROLES:
                    if (
                        reflex_button.has_price(target)
                        or name is not None
                        and reflex_button.label(target) != name
                    ):
                        return False
                    name = reflex_button.label(target)
                run._click_at(*way, None, "left_click", "klick")
            else:
                # a field for the name in the high score list, or a button that is already selected
                if way != "klick" and (
                    (cursor := run.focus(fresh=True)).role in TEXT_FIELDS
                    or cursor.role in BUTTON_ROLES
                    and (not was_named or reflex_button.has_price(cursor))
                ):
                    return False
                self._tap(way)
        except HaltError as error:
            # if something else stops it (stop, the page was locked), that holds
            if (
                error.reason != "gesperrt"
                and error.why != "anderer_knopf"
                or run.halted is not None
            ):
                raise
            return False  # it must not go this way: then another one
        if not self._is_alive_again(end_image):
            return False
        (
            self.began_with,
            self.new_name,
            run.outcome.button,
            run._ending_known,
            run._ending_number,
            self.button_there,
        ) = way, name, None, {}, 0, False
        self.began = ground.clock()
        return True

    def _find_button(self) -> tuple | None:
        """Where did something new appear at the end, and is there a button, exactly one?

        ("knopf", x, y, label), or None: none at all. If there are several, it stops: which one it
        is Claude sees from the image (reflex_button.py).
        """
        run, field = self.run, self.field
        left, top, right, bottom = field.x, field.y, field.x + self.width, field.y + self.height
        before = next(
            (image for at, image in reversed(self.small_images) if at < self.ended_at - 0.25), None
        )
        if (
            before is not None
            and self.small_image is not None
            and before.shape == self.small_image.shape
        ):
            differs = np.abs(before - self.small_image).max(axis=2) > 24
            ys, xs = np.nonzero(differs)
            # the largest piece of it; next to it something only moved on a little
            if len(ys) and (boxes := _groups(differs, ys, xs)):
                first_row, last_row, first_column, last_column = boxes[0]
                if last_row - first_row > 5 and last_column - first_column > 5:
                    left, right, top, bottom = (
                        left + 6 * first_column - 6,
                        left + 6 * last_column + 6,
                        top + 6 * first_row - 6,
                        top + 6 * last_row + 6,
                    )
        only_one, why = reflex_button.the_only_one(run, left, top, right, bottom)
        if why:
            raise HaltError(
                "steht",
                f"Die Partie ist aus. {why}. Geben Sie im programm den Knopf an, der nur eine "
                f'neue Partie beginnt, neu=(x, y), oder die Taste dafür, etwa neu="space": Dann '
                f"drückt er sie jedes Mal selbst",
                "knopf",
            )
        return only_one and ("knopf", *only_one)

    def _is_alive_again(self, end_image: Any) -> bool:
        """Is the figure there again, and does it look different from the end?"""
        until = self.ground.clock() + 1.0
        self.taps.clear()
        while self.ground.clock() < until:
            if (
                self.look()
                and self.small_image.shape == end_image.shape
                and float((np.abs(self.small_image - end_image).max(axis=2) > 24).mean()) > 0.004
            ):
                self._watch(0.05)
                return True
        return False


def _is_same_colour(one: Any, other: Any) -> bool:
    return bool(
        max(abs(value - other_value) for value, other_value in zip(one, other, strict=False)) <= 40
    )


def place_or_colour(run: Any, value: Any, field: Any) -> tuple[str, tuple]:
    """("farbe", (r, g, b)) or ("ort", (x, y) in the field)."""
    from .reflex_language import ProgramError

    is_numbers = type(value) in (tuple, list) and all(
        type(entry) in (int, float) for entry in value
    )
    if is_numbers and len(value) == 3:
        return "farbe", tuple(int(min(max(entry, 0), 255)) for entry in value)
    if type(value) is str or is_numbers and len(value) == 2:
        x, y = run._place(value) if type(value) is str else run._place(*value)
        return "ort", (x - field.x, y - field.y)
    raise ProgramError("steuere braucht Farben (r, g, b) aus dem Bild, oder einen Ort")


def colour_at(image: Any, x: float, y: float) -> tuple:
    """The colour of what is there, not that of the background."""
    background = np.array(most_frequent(image)[0], np.int16)
    part = (
        image[max(int(y) - 7, 0) : int(y) + 8, max(int(x) - 7, 0) : int(x) + 8]
        .reshape(-1, 3)
        .astype(np.int16)
    )
    pixels = part[np.abs(part - background).max(axis=1) > 30]
    if not len(pixels):
        from .reflex_language import ProgramError

        raise ProgramError(
            "dort, wo ich sein soll, ist nur Grund: ich ist die Farbe der Figur (r, g, b)"
        )
    return tuple(int(value) for value in np.median(pixels, axis=0))


def _colours_and_place(run: Any, value: Any, field: Any) -> tuple[list, tuple | None]:
    """hin and weg: a colour, several, or (only hin) a place."""
    if value is None:
        return [], None
    if (
        type(value) in (tuple, list)
        and value
        and all(type(entry) in (tuple, list, str) for entry in value)
    ):
        colours = [place_or_colour(run, entry, field) for entry in value]
        return [colour for kind, colour in colours if kind == "farbe"], next(
            (colour for kind, colour in colours if kind == "ort"), None
        )
    kind, colour = place_or_colour(run, value, field)
    return ([colour], None) if kind == "farbe" else ([], colour)


def steer(
    run: Any,
    field_name: Any,
    figure: Any,
    towards: Any = None,
    away: Any = None,
    with_keys: Any = None,
    restart: Any = None,
    clearance: Any = None,
    seconds: Any = None,
) -> Any:
    """Steers until the time is up or no new game begins any more; with `seconds` for that long,
    with 0 a single image. Returns the place of the figure as the program counts it, or None.
    """
    from .reflex_language import ProgramError

    ground, field = run.ground, run._field(field_name, ("stelle", "raster"))
    # nobody wants a single image: the loop around it is missing, so it takes that over
    if seconds == 0 and not re.search(r"\b(?:while|for)\b", run.program.source):
        seconds = None
    if (
        with_keys is not None
        and (with_keys := [with_keys] if type(with_keys) is str else list(with_keys))
        and any(type(name) is not str for name in with_keys)
        or type(clearance) not in (int, float, type(None))
        or type(seconds) not in (int, float, type(None))
    ):
        raise ProgramError(
            "steuere(feld, ich, hin?, weg?, mit?, neu?, abstand?, sekunden?): mit ist eine Liste "
            'von Tasten, "maus" oder "klick"; abstand und sekunden sind Zahlen'
        )
    with_keys = [
        (
            "maus"
            if name.lower() in ("maus", "mouse")
            else "klick"
            if name.lower() in ("klick", "click")
            else run._key_name(name)
        )
        for name in with_keys or ()
    ]
    # whether the grips work it sees here itself and more precisely: from the figure
    blind, grips, run.blind, run._has_grips = run.blind, run._has_grips, True, False
    try:
        steering = run.steering
        arguments = field_name, repr(figure), repr(towards), repr(away), repr(with_keys)
        if steering is None or steering.arguments != arguments:
            (targets, spot), (obstacles, _) = (
                _colours_and_place(run, towards, field),
                _colours_and_place(run, away, field),
            )
            kind, colour = place_or_colour(run, figure, field)
            if kind == "ort":
                colour = colour_at(run._piece(field), *colour)
            if type(restart) is str and restart in run.fields:  # the button as a field
                x, y = run.fields[restart].middle()
                restart = x / run.fx + run.ux, y / run.fy + run.uy
            steering = run.steering = Steering(
                run,
                field,
                colour,
                targets,
                obstacles,
                spot,
                with_keys,
                restart if type(restart) in (str, tuple, list) else None,
                clearance,
                run.steering_data if steering is None else steering.data(),
            )
            steering.arguments = arguments
        steering.field, steering.clearance = field, clearance
        end = None if seconds is None else ground.clock() + float(seconds)
        while True:
            _steer_one_image(steering)
            run.program.new_image()
            if end is not None and ground.clock() >= end:
                break
        return (
            None
            if steering.place is None or steering.gone_since is not None
            else (
                round((steering.place[0] + field.x) / run.fx + run.ux, 1),
                round((steering.place[1] + field.y) / run.fy + run.uy, 1),
            )
        )
    finally:
        run.blind, run._has_grips = blind, grips
        run.steering_data = (
            steering.data() or run.steering_data
            if (steering := run.steering) is not None
            else run.steering_data
        )


def _steer_one_image(steering: Steering) -> None:
    """Steer on by one image, and if the game is over, start the next one."""
    run, is_deaf = steering.run, False
    try:
        is_there = steering.look()
        if is_there and not steering.has_learned:
            if steering.learn() is False:
                # perhaps the game was over before it began: first a new one
                if steering.could_steer or not steering.tried_again:
                    is_deaf = steering.tried_again = True
                elif steering.clicked:
                    raise HaltError(
                        "wirkungslos",
                        (
                            "Die Figur zieht von selbst, und dass eine Taste ihre Richtung "
                            "ändert, war nicht zu sehen (versucht: "
                            + (
                                ", ".join(steering.with_keys)
                                or "Pfeile, WASD, Leertaste, Klick, Maus"
                            )
                            + "). Geben Sie mit mit=[...] die Tasten an, die auf der Seite stehen"
                        )
                        if steering.moves_by_itself
                        else "Die Figur hört auf keine Taste und nicht auf die Maus (versucht: "
                        + (", ".join(steering.with_keys) or "Pfeile, WASD, Leertaste, Klick, Maus")
                        + "). Stimmt die Farbe von ich, und läuft das Spiel schon?",
                    )
                else:
                    # some pages only take keys once one has clicked into them; some games only
                    # begin then
                    steering.clicked = True
                    steering._tap("klick")
                    steering._watch(0.15)
        elif is_there:
            steering.decide()
        else:
            steering._hold([])
        # having nothing to do is steering too
        if run.ground.clock() - run._grip_at > 3 and steering.was_alive:
            run._grip_at = run.ground.clock()
        # what the pill shows until it settles up per game at the end
        if (
            steering.has_target
            and steering.spot is None
            and not run.outcome.was_read
            and not run.program.uses & {"punkte", "sitzt"}
        ):
            run.outcome.points = steering.collected
        run._report()
        why = "die Figur hört nicht mehr" if is_deaf else steering.why_over()
    except HaltError as error:
        if (
            error.reason != "steht"
            or run.halted not in (None, error)
            or run.stop()
            or run.ground.esc()
        ):
            raise
        run._ending_rests = True
        # a button in the middle of the field, or nothing moves any more
        run.halted, why = None, error.text or "die Partie ist aus"
    if not why:
        return
    # all around it goes on: then it misunderstood the keys, or they do something else now. If it
    # does not listen to any, it is over
    if (
        not is_deaf
        and (steering.deaf_since is not None or why == NOTHING_REACHED)
        and steering.still_since is None
        and steering.gone_since is None
    ):
        steering.forget()
        return
    steering.finish(why)
    short_games = 0
    for game in reversed(steering.games):
        if game["s"] >= SHORT_S:
            break
        short_games += 1
    # if it has already gone on for longer once, the game is just hard
    if short_games > (
        MAX_SHORT if steering.has_learned and short_games == len(steering.games) else 3 * MAX_SHORT
    ):
        raise HaltError("steht", f"Jede Partie war gleich wieder aus: {why}", "kurz")
    run._ending_rests = True
    try:
        goes_on = steering.new_game()
    finally:
        run._ending_rests = False
    if not goes_on and not steering.ever_seen:
        raise HaltError(
            "steht",
            f"In der Farbe {steering.eyes.wanted[0][1]} (ich) war im Feld nie eine Figur zu "
            f"sehen, auch nicht nach Leertaste und Klick",
            "keine_figur",
        )
    # none ever worked: then it is probably not a question of the game
    if not goes_on and not steering.could_steer:
        steering.began, run.halted = run.ground.clock(), None
        return
    if not goes_on:
        raise HaltError(
            "steht",
            f"Die Partie ist aus ({why}), und er fand nicht heraus, wie eine neue beginnt: neu "
            f"mitgeben, die Taste oder den Ort des Knopfs",
            "neu",
        )


def settle_up(run: Any) -> None:
    """After the run: what did each game bring?

    If the score that the game shows holds, then that, otherwise what it collected, otherwise how
    long it lasted. What counts is the average per game: whoever loses more often is not better.
    """
    from ..common.texts import T

    steering, outcome = run.steering, run.outcome
    if steering.began is not None and (steering.was_alive or steering.has_learned):
        steering.finish("")
    outcome.games, outcome.learned_about, outcome.extras, outcome.also_there = (
        steering.games,
        steering.words(),
        list(steering.extras),
        steering.what_else_is_there(),
    )
    outcome.did_steer = True
    outcome.own_count = outcome.own_count if run.program.uses & {"punkte"} else None
    outcome.effective, outcome.misses = (outcome.effective or 0) + outcome.steered, outcome.misses
    outcome.controls |= outcome.steered_by
    count = len(outcome.games)
    if outcome.was_read and count > 1:
        per_game(outcome)
    elif not outcome.was_read and count and not (run.program.uses & {"punkte", "sitzt"}):
        outcome.points = average(
            outcome.games, "ziele" if steering.has_target and steering.spot is None else "s", 1
        )
        outcome.unit = "" if steering.has_target and steering.spot is None else T("reflex.sekunden")
        outcome.curve = []
    outcome.is_measurable = outcome.points is not None


def per_game(outcome: Any) -> None:
    """Several games in one run: from the curve of the points what each one brought; the points are
    then the average.
    """
    limits, gains = [game["um"] for game in outcome.games[:-1]] + [1e9], []
    for i, end in enumerate(limits):
        piece = [
            points for at, points in outcome.curve if (limits[i - 1] if i else -1.0) < at <= end
        ]
        gains.append(
            max(piece, default=0.0) - (min(outcome.at_start, piece[0]) if piece and not i else 0.0)
        )
    for game, gain in zip(outcome.games, gains, strict=False):
        game["stand"] = round(max(gain, 0.0), 2)
    outcome.points, outcome.at_start = average(outcome.games, "stand", 2), 0.0


def average(games: list[dict], what: str, digits: int) -> float:
    """The average per game.

    The last one was perhaps not over when the time was up: if it had not run as long as the others,
    it says nothing.
    """
    finished = [game for game in games if game["warum"]]
    counted = [
        game
        for game in games
        if game["warum"]
        or not finished
        or game["s"] >= sum(other["s"] for other in finished) / len(finished)
    ]
    return round(sum(game[what] for game in counted) / len(counted), digits)


def report(outcome: Any) -> str:
    """For Claude: what it learned about the game, what each game brought and what it ended by."""
    learned = outcome.learned_about or "Welche Taste die Figur bewegt, fand er nicht heraus"
    result = [f"Gesteuert, gemessen im Spiel: {learned}."]
    if outcome.games:
        numbers = [
            f"{game['stand']:g} Punkte in "
            if "stand" in game
            else f"{game['ziele']} eingesammelt in "
            if game["ziele"] is not None
            else ""
            for game in outcome.games
        ]
        values = [game.get("stand", game.get("ziele")) for game in outcome.games]
        total = (
            f", zusammen {sum(values):g}, am besten {max(values):g}"
            if len(values) > 1 and None not in values
            else ""
        )
        result.append(
            f"{len(outcome.games)} Partie{'n' if len(outcome.games) > 1 else ''}{total}: "
            + "; ".join(
                f"{number}{game['s']:g} s"
                for number, game in list(zip(numbers, outcome.games, strict=False))[:12]
            )
            + (
                "."
                if len(outcome.games) > 1
                else ", ohne zu verlieren."
                if not outcome.games[0]["warum"]
                else "."
            )
        )
        endings = [game.get("woran", "") for game in outcome.games if game["warum"]]
        if endings:
            strange = [ending for ending in endings if ending.startswith("(")]
            parts = [
                f"{count} Mal {how}"
                for count, how in (
                    (endings.count("hindernis"), "gleich neben etwas aus weg (abstand grösser?)"),
                    (endings.count("rand"), "am Rand"),
                    (
                        len(strange),
                        f"neben etwas anderem, das nicht in weg steht (nur daneben gesehen, ob es "
                        f"daran lag, ist nicht gemessen): {', '.join(dict.fromkeys(strange))}",
                    ),
                    (endings.count(""), "ohne dass ein Grund zu sehen war"),
                )
                if count
            ]
            result.append("Verloren: " + ", ".join(parts) + ".")
        if outcome.also_there:
            result.append(
                f"Im Feld bewegt sich auch, und steht weder in hin noch in weg: "
                f"{outcome.also_there}. Soll die Figur es treffen, gehört es in hin, soll sie es "
                f"meiden, in weg."
            )
        if outcome.extras:
            result.append(
                f"Am Ende war mehr als einmal etwas in {', '.join(map(str, outcome.extras))} "
                f"daneben und sonst kaum, darum weicht er dem jetzt auch aus. Das ist eine "
                f"Vermutung: Ob es hilft, zeigt erst ein Vergleich, und gelernt hat er damit noch "
                f"nichts."
            )
    return " ".join(result)
