"""Targets that move: where are they when the click arrives, did it hit, and which one is still the
same?

Until then a reflex clicked where the target was in the image, and at the click the image is already
some hundredths of a second old. Afterwards it saw the target a little further on and clicked right
away again, although the page had only not shown the first click yet. That is why every spot gets a
track over the images: from it come aiming ahead, "clicked already" and the verdict whether it was a
hit (the track ends) or not (it goes on).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

# this many pixels per second: below that it lies still, and the place in the image is right
MOVES_FROM = 25.0
# this far the screen lags behind the page: which of them hits shows while clicking
LAGS = (0.02, 0.035, 0.005, 0.05)
# for this long after a click the page may still show the target from before: until it knows how
# fast the page answers
PATIENCE_S, MAX_PATIENCE_S = 0.22, 0.6


class Track:
    def __init__(
        self,
        at: float,
        x: float,
        y: float,
        colour: Any,
        size: float,
        speed: tuple[float, float] | None = None,
    ) -> None:
        self.x, self.y, self.colour, self.size, self.at, self.speed = (
            x,
            y,
            colour,
            size,
            at,
            speed or (0.0, 0.0),
        )
        # click: when it clicked on it and does not know yet whether it hit
        self.positions, self.images = [(at, x, y)], 1
        self.click: float | None = None
        # how often in a row it moved on the same way as before: otherwise a new target right beside
        # it looks like one that is wandering about
        self.steady = 0

    @property
    def is_moving(self) -> bool:
        return self.images > 1 and math.hypot(*self.speed) > MOVES_FROM

    def position_at(self, at: float) -> tuple[float, float]:
        return self.x + self.speed[0] * (at - self.at), self.y + self.speed[1] * (at - self.at)

    def saw(self, at: float, x: float, y: float, size: float) -> None:
        passed = max(at - self.at, 1e-3)
        now = (x - self.x) / passed, (y - self.y) / passed
        speed = math.hypot(*now)
        self.steady = (
            self.steady + 1
            if self.images > 1
            and speed > MOVES_FROM
            and math.hypot(now[0] - self.speed[0], now[1] - self.speed[1]) * passed
            < 3 + 0.35 * speed * passed
            else 0
        )
        # bounced off
        if (
            self.images > 1
            and math.hypot(now[0] - self.speed[0], now[1] - self.speed[1]) * passed
            > 5 + 0.35 * math.hypot(*self.speed) * passed
        ):
            self.positions = self.positions[-1:]
        self.positions = [position for position in self.positions if at - position[0] < 0.25][
            -5:
        ] or [(self.at, self.x, self.y)]
        self.positions.append((at, x, y))
        (first_at, first_x, first_y), distance = (
            self.positions[0],
            max(at - self.positions[0][0], 1e-3),
        )
        self.speed = (x - first_x) / distance, (y - first_y) / distance
        # if it flies in a curve or brakes, the speed of now counts, not the average one
        if len(self.positions) >= 4:
            middle = self.positions[len(self.positions) // 2]
            before, after = max(middle[0] - first_at, 1e-3), max(at - middle[0], 1e-3)
            for i in (0, 1):
                speed_before, speed_after = (
                    (middle[1 + i] - (first_x, first_y)[i]) / before,
                    ((x, y)[i] - middle[1 + i]) / after,
                )
                if abs(speed_after - speed_before) * after > 2.5:
                    corrected = speed_after + (speed_after - speed_before) * after / (
                        before + after
                    )
                    self.speed = (
                        (corrected, self.speed[1]) if i == 0 else (self.speed[0], corrected)
                    )
        if math.hypot(x - first_x, y - first_y) < 2.5:  # a pixel back and forth is no movement
            self.speed = 0.0, 0.0
        # a jump, and since then it lies still: this is a new target right beside the old one
        for i in range(1, len(self.positions) - 2):
            jump_at, jump_x, jump_y = self.positions[i]
            if (way := math.hypot(x - jump_x, y - jump_y)) < 2.5 and math.hypot(*self.speed) * (
                at - jump_at
            ) > way + 2.5:
                self.positions, self.speed, self.steady = self.positions[i:], (0.0, 0.0), 0
                break
        self.x, self.y, self.at, self.size, self.images = x, y, at, size, self.images + 1


class Tracker:
    """All the spots the program looks for. similar(a, b): the same colour?"""

    def __init__(self, similar: Callable[[Any, Any], bool]) -> None:
        self.similar, self.at = similar, -1e9
        self.tracks: list[Track] = []
        # how far to aim ahead -> [hit, missed]
        self.lags: dict[float, list[float]] = {
            lag: [1.0 if i else 2.0, 1.0] for i, lag in enumerate(LAGS)
        }
        self.open: list[dict] = []  # clicks on moving targets whose effect cannot be seen yet
        self.hits = self.misses = 0
        self.answers: list[float] = []  # how long it took from the click until the target was gone
        self.saw_moving = False
        self.speeds: list[float] = []  # how fast the last targets moved

    def look(
        self,
        at: float,
        spots: list,
        verdict: Callable[[dict, bool, float], object] = lambda k, traf, um: None,
    ) -> None:
        """spots: (x, y, colour, size) from the image taken at `at`."""
        if at <= self.at:
            return
        pairs = []
        for i, spot in enumerate(spots):
            for k, track in enumerate(self.tracks):
                (x, y), passed = track.position_at(at), at - track.at
                distance = math.hypot(spot[0] - x, spot[1] - y)
                if (
                    distance
                    <= (
                        10 + 0.35 * track.size + 120 * passed
                        if track.images > 1
                        else 12 + 0.5 * track.size + 700 * passed
                    )
                    and self.similar(spot[2], track.colour)
                    and 0.5 < spot[3] / max(track.size, 1) < 2
                ):
                    pairs.append((distance, i, k))
        given, taken = {}, set()
        for _, i, k in sorted(pairs):
            if i not in given and k not in taken:
                given[i] = self.tracks[k]
                taken.add(k)
        bouncing = sorted(
            (math.hypot(spot[0] - track.x, spot[1] - track.y), i, k)
            for i, spot in enumerate(spots)
            if i not in given
            for k, track in enumerate(self.tracks)
            if k not in taken and track.is_moving and self.similar(spot[2], track.colour)
        )
        # not where it wanted to go, but as far as it got: it has bounced off
        for distance, i, k in bouncing:
            track = self.tracks[k]
            if (
                i not in given
                and k not in taken
                and distance <= 6 + 1.3 * math.hypot(*track.speed) * (at - track.at)
                and at - track.at < 0.15
            ):
                given[i] = track
                taken.add(k)
        new = []
        for i, spot in enumerate(spots):
            if i in given:
                track = given[i]
                track.saw(at, spot[0], spot[1], spot[3])
            else:
                track = Track(at, *spot)
            if track.images == 3:
                self.speeds = [*self.speeds, math.hypot(*track.speed)][-12:]
            # if the images came slowly, it has to be right twice: once, three new targets also lie
            # in a row by chance
            self.saw_moving = (
                self.saw_moving or track.steady > (at - self.at > 0.07) and track.is_moving
            )
            new.append(track)
        for k, track in enumerate(self.tracks):
            # covered for a moment
            if k not in taken and at - track.at < 0.12 and track.click is None:
                new.append(track)
        self.tracks, self.at = new, at
        self._judge(at, spots, verdict)

    def _judge(
        self, at: float, spots: list, verdict: Callable[[dict, bool, float], object]
    ) -> None:
        still_open = []
        for click in self.open:
            track = click["spur"]
            if at <= click["um"]:
                still_open.append(click)
            # another one is moving over it right now: that says nothing
            elif track.at < at and any(
                math.hypot(spot[0] - x, spot[1] - y) < 1.3 * track.size
                and self.similar(spot[2], track.colour)
                for x, y in (track.position_at(at),)
                for spot in spots
            ):
                continue
            elif track.at < at:  # the track ends: hit
                self._count(click, True)
                self.answers = [*self.answers, at - click["um"]][-9:]
                verdict(click, True, at)
            elif at - click["um"] > self.patience():  # it goes on
                track.click = None
                self._count(click, False)
                verdict(click, False, at)
            else:
                still_open.append(click)
        self.open = still_open

    def _count(self, click: dict, was_hit: bool) -> None:
        self.lags[click["stufe"]][0 if was_hit else 1] += 1
        self.hits, self.misses = self.hits + was_hit, self.misses + (not was_hit)

    def patience(self) -> float:
        answers = sorted(self.answers)
        # if it gives up too early, it clicks again where there is nothing any more
        return (
            min(max(2.5 * answers[len(answers) // 2] + 0.03, 0.11), MAX_PATIENCE_S)
            if len(answers) >= 3
            else PATIENCE_S
        )

    def find(self, x: float, y: float) -> Track | None:
        """The track that ends exactly at this place: it comes from the same image."""
        return next(
            (track for track in self.tracks if abs(track.x - x) < 1.0 and abs(track.y - y) < 1.0),
            None,
        )

    def is_leisurely(self, track: Track, takes: float) -> bool:
        """Does everything here move so slowly that a new target is still under the click without
        aiming ahead? Then it does not have to see first where it is going.
        """
        return (
            len(speeds := sorted(self.speeds)) >= 3
            and speeds[round(0.8 * (len(speeds) - 1))] * takes < 0.27 * track.size
        )

    def moves(self, track: Track) -> bool:
        return track.is_moving and (track.steady > 0 or self.saw_moving)

    def forget(self, x: float, y: float) -> None:
        """Here it clicked on something that lies still: what appears near it afterwards is another
        one.
        """
        self.tracks = [track for track in self.tracks if track is not self.find(x, y)]

    def was_clicked(self, x: float, y: float) -> bool:
        return (track := self.find(x, y)) is not None and track.click is not None

    def best_lag(self) -> float:
        return max(self.lags, key=lambda lag: self.lags[lag][0] / sum(self.lags[lag]))

    @staticmethod
    def is_inside(track: Track, frame: tuple[float, float, float, float]) -> tuple[bool, bool]:
        """Is it entirely inside the field horizontally and vertically?

        If it is only just coming in, only a part of it can be seen: then its centre is closer to
        the rim than half its diameter without turning round there.
        """
        left, top, right, bottom = frame
        # what bounces off at the rim gets exactly this close to it; the size is only measured to a
        # few pixels
        half = 0.44 * track.size - 1
        return left + half <= track.x <= right - half, top + half <= track.y <= bottom - half

    def aim(
        self, track: Track, arrives: float, lag: float, frame: tuple[float, float, float, float]
    ) -> tuple[float, float]:
        """Where is the target when the click arrives at `arrives`?

        At the rim of the field (left, top, right, bottom) it bounces off, otherwise it would be
        gone there.
        """
        x, y = track.position_at(arrives + lag)
        left, top, right, bottom = frame
        half = track.size / 2
        is_across, is_down = self.is_inside(track, frame)
        if is_across:
            x = (
                2 * (left + half) - x
                if x < left + half
                else 2 * (right - half) - x
                if x > right - half
                else x
            )
        if is_down:
            y = (
                2 * (top + half) - y
                if y < top + half
                else 2 * (bottom - half) - y
                if y > bottom - half
                else y
            )
        return min(max(x, left + 1), right - 2), min(max(y, top + 1), bottom - 2)

    def clicked(self, track: Track, at: float, lag: float, **more: Any) -> None:
        track.click = at
        self.open.append({"spur": track, "um": at, "stufe": lag, **more})
