"""Did an action do anything? For reflexes (reflexes.Lauf), without knowing what it is about: no
game, no page and no colour is named here.

Occasion: while practising, a reflex clicked into nothing for 68 seconds, three times as fast as the
good one, and because only actions per second counted, that looked better. That is why for every
action: either it had an effect, or it counts against it. And because some things only take clicks
and some only keys, each control counts by itself.

The image before the action is compared with those after it, roughly, in small blocks:
- What changes by itself, even when it is doing nothing (a clock, an advertisement, a film), does
  not count. It knows that from the time before it started (before_start), otherwise from a short
  cross-check: once for each control it keeps still for four tenths of a second, and if the same
  thing goes on moving there just as often, it was not its hand. (A piece that also falls by itself
  moves much more often under its hand.)
- If an action is meant for a place (a cell, x and y), something should happen there. If always only
  the same small corner elsewhere changes, that is a counter, maybe the one for missed clicks: does
  not count.
- If almost everything moves by itself, it does not know. Then it does not claim anything either.
  This module never makes images itself; it sees what the run photographs anyway.
"""

from __future__ import annotations

from typing import Any

SAMPLES, BLOCK = 110, 6  # this many points on the shorter side it looks at, in blocks of 6 by 6
DIFFERENT = 24  # a point is different if it is this much lighter or darker
# if this much of the whole is different from the game, something else is probably there
REPLACED = 0.12
# if this much of the whole, and this much more than usual, changes at once, something is over. This
# many changes it knows before that
UPHEAVAL, UPHEAVAL_TIMES, UPHEAVAL_FROM = 0.1, 5.0, 12
UNREST = 0.35  # if more of it moves by itself, nothing can be said
# after this many actions it recognises that only a corner changes; this much of the whole is still
# one
COUNTER_FROM, CORNER = 4, 0.1


class Effect:
    def __init__(self) -> None:
        # control ("klick", "taste left") -> [had an effect, without effect, of these the last ones
        # in a row]
        self.controls: dict[str, list[int]] = {}
        self.hits = self.misses = self.in_a_row = 0  # in_a_row: without effect, over all controls
        self.unclear = False  # too much moves by itself
        # how long it last took until one saw something; and every time
        self.answer = 0.0
        self.answers: list[float] = []
        self._last: Any = None  # (rough image, when)
        self._pending: list[dict] = []
        self._by_itself: Any = None  # these blocks move by themselves, that is certain
        self._hand_at = -1e9
        # with these controls it is certain that the effect came from them
        self.checked: set[str] = set()
        # these blocks moved by themselves before it started; None: it does not know
        self._beforehand: Any = None
        # how often it looked without doing anything, and how much of it changed meanwhile
        self._unrest = [0, 0.0]
        # control -> which blocks changed after it, as long as that was never where it aimed
        self._evidence: dict[str, list] = {}
        self._aims: set[str] = set()  # these controls are meant for a place
        self._stillness: Any = None  # during the cross-check: what has moved since
        self._still_since = 0.0
        self.moves_by_itself = False  # something stirs here even without it
        self.there = 0  # how often it had an effect exactly where it aimed
        # these are not counted because nobody can say whether they have an effect
        self.excluded: set[str] = set()
        # and for each control: if it otherwise always has its effect exactly there, a change
        # elsewhere is not its doing
        self._there_by_control: dict[str, int] = {}
        self._amounts: list[float] = []  # how much otherwise changes at once
        self.upheaval = None  # the rough image before suddenly much more changed than ever before
        self._in_game = None  # this is how it looked at the last action that had an effect
        self.first = self.last_hit = None  # the first action and the last one that had an effect
        # and from which image each piece of evidence comes: three from the same one are only one
        self._evidence_at: dict[str, list[float]] = {}
        self._stirrings: list[float] = []  # when something last changed
        self._since: dict[str, float] = {}  # control -> its first action

    # -- what the run reports ---------------------------------------------------------------------
    def hand(self, control: str, at: float, place: tuple[float, float] | None = None) -> None:
        """An action is done. place: in pixels of this cutout if something is to happen there."""
        self._hand_at = at
        self._since.setdefault(control, at)
        if place is not None and control not in self.controls:
            self._aims.add(control)
        if self._last is not None:
            self._pending = [
                *self._pending,
                {"art": control, "um": at, "vor": self._last[0], "stelle": place},
            ][-40:]

    def exactly_there(self, control: str) -> None:
        self.there, self._there_by_control[control] = (
            self.there + 1,
            self._there_by_control.get(control, 0) + 1,
        )

    def count(self, control: str, had_effect: bool, after_s: float = 0.0) -> None:
        """The result of an action, from here or from somebody who knows it better
        (Lauf._wie_wirkte_es).
        """
        counts = self.controls.setdefault(control, [0, 0, 0])
        if had_effect:
            counts[0], counts[2], self.in_a_row, self.hits = counts[0] + 1, 0, 0, self.hits + 1
            if self._last is not None:
                self._in_game, self.last_hit = self._last
            self.answer = after_s if not self.answer else 0.7 * self.answer + 0.3 * after_s
            self.answers = [*self.answers[-99:], after_s]
        else:
            counts[1], counts[2], self.in_a_row, self.misses = (
                counts[1] + 1,
                counts[2] + 1,
                self.in_a_row + 1,
                self.misses + 1,
            )

    def before_start(self, before: Any, now: Any) -> None:
        """Two images of the same cutout between which nobody did anything and at least a second
        passed: what is different moves by itself. If almost everything is different, something
        new has begun in the meantime.
        """
        if before.shape == now.shape:
            changed = self._blocks(*(self._small(image) for image in (before, now)))
            self._beforehand = changed if changed.mean() < 0.2 else None
            self.moves_by_itself = self.moves_by_itself or bool(changed.any())

    def check(self, control: str) -> bool:
        """Did that really come from its hand?

        True: decided, with what it saw before. False: that needs the cross-check (keep_still).
        """
        own = self._blocks_of(control)
        if self._beforehand is None or own is None:
            return False
        outside = (own & ~self._grown(self._beforehand, 1)).any()
        if outside and not self._is_corner(own | self._beforehand):
            self.checked.add(control)
        elif not outside and self._per_s(self._since[control], self._last[1]) <= 3:
            self._take_back(control, own | self._beforehand)
            self.checked.add(control)
        else:
            return False
        return True

    def _blocks_of(self, control: str) -> Any:
        import numpy as np

        evidence = self._evidence.get(control, [])
        return np.logical_or.reduce(evidence) if evidence else None

    def _per_s(self, start: float, end: float) -> float:
        """How often something changed in this time, per second."""
        return sum(start < time <= end for time in self._stirrings) / max(end - start, 0.05)

    def keep_still(self, is_on: bool, control: str = "") -> None:
        """The cross-check: it is doing nothing right now.

        Afterwards it is certain whether the effects of this control came by themselves; then they
        do not count, and count against it.
        """
        if is_on:
            self._stillness, self._still_since = 0, self._last[1]
            return
        moved, self._stillness, own = self._stillness, None, self._blocks_of(control)
        self.checked.add(control)
        # almost everything moves by itself here: neither for nor against
        if type(moved) is not int and float(moved.mean()) > UNREST:
            self.moves_by_itself = True
            self._unrest = [2, 2 * float(moved.mean())]
            self.unclear = True
            self.does_not_know(control)
            return
        self.moves_by_itself = self.moves_by_itself or type(moved) is not int and bool(moved.any())
        if type(moved) is int or own is None or not moved.any():
            return
        evidence = self._evidence[control]
        # it is always the same blocks; what wanders about was somewhere else at every action
        is_blinking = len(
            {at for at in self._evidence_at.get(control, [])[-len(evidence) :]}
        ) >= 3 and 2 * sum(
            (blocks & moved).sum() >= 0.7 * moved.sum() for blocks in evidence
        ) >= len(evidence)
        # and after every action something beside it changed as well: that was its doing, and it no
        # longer pays attention to the blinking
        if is_blinking and all((blocks & ~self._grown(moved, 1)).any() for blocks in evidence):
            self._by_itself = (
                self._grown(moved, 1)
                if self._by_itself is None
                else self._by_itself | self._grown(moved, 1)
            )
            return
        as_often = self._per_s(self._since[control], self._still_since) <= 2 * self._per_s(
            self._still_since, self._last[1]
        )
        if as_often and (
            self._is_corner(own | moved) or (own & self._grown(moved, 2)).sum() >= 0.7 * own.sum()
        ):
            self._take_back(control, own | moved)

    @staticmethod
    def _is_corner(blocks: Any) -> bool:
        """Does all of that lie in the same small corner: a bar, a running number?"""
        import numpy as np

        ys, xs = np.nonzero(blocks)
        return bool(len(ys)) and (np.ptp(ys) + 1) * (np.ptp(xs) + 1) <= CORNER * blocks.size

    def _take_back(self, control: str, blocks: Any) -> None:
        """That was not its hand: what counted for it counts against it, and it no longer looks
        there.
        """
        self._by_itself = (
            self._grown(blocks, 2)
            if self._by_itself is None
            else self._by_itself | self._grown(blocks, 2)
        )
        self._evidence.pop(control, None)
        yes, no, _ = self.controls[control]
        self.controls[control], self.hits, self.misses, self.in_a_row = (
            [0, yes + no, yes + no],
            self.hits - yes,
            self.misses + yes,
            self.in_a_row + yes,
        )

    def only_a_counter(self, control: str) -> bool:
        """It aims, but always only the same corner elsewhere has changed."""
        if (
            control not in self._aims
            or len(self._evidence.get(control, [])) < COUNTER_FROM
            or not self._is_corner(own := self._blocks_of(control))
        ):
            return False
        self._take_back(control, own)
        return True

    def does_not_know(self, control: str) -> None:
        """What this control does cannot be seen: what counted until now counts neither for nor
        against.
        """
        yes, no, _ = self.controls.pop(control, (0, 0, 0))
        self.hits, self.misses, self.in_a_row = self.hits - yes, self.misses - no, 0
        self._pending = [action for action in self._pending if action["art"] != control]
        self._evidence.pop(control, None)

    def holds(self, control: str) -> None:
        """Its effect was seen elsewhere in the window: what counted against it until now counts for
        it.
        """
        yes, no, _ = self.controls.get(control, (0, 0, 0))
        self.controls[control], self.hits, self.misses, self.in_a_row = (
            [yes + no, 0, 0],
            self.hits + no,
            self.misses - no,
            0,
        )
        self._pending = [action for action in self._pending if action["art"] != control]
        self.checked.add(control)

    def differs_from_game(self) -> bool:
        """Does the cutout now look completely different from the last action that had an effect?"""
        if (
            self._in_game is None
            or self._last is None
            or self._in_game.shape != self._last[0].shape
        ):
            return False
        changed = self._blocks(self._in_game, self._last[0])
        return (
            float((changed if self._by_itself is None else changed & ~self._by_itself).mean())
            > REPLACED
        )

    def as_before_again(self) -> bool:
        """After an upheaval: does it look as before again (it only flickered)? Then it goes on."""
        if (
            self.upheaval is None
            or self._last is None
            or self.upheaval.shape != self._last[0].shape
        ):
            self.upheaval = None
            return True
        if float(self._blocks(self.upheaval, self._last[0]).mean()) > UPHEAVAL:
            return False
        self.upheaval = None
        return True

    def forget_pending(self) -> None:
        """Everything looks different now (the field was somewhere else): begin comparing anew."""
        self._last, self._pending, self._by_itself, self.in_a_row = None, [], None, 0
        for counts in self.controls.values():
            counts[2] = 0

    def other_cutout(self) -> None:
        """From now on the run photographs another piece of the window: what it remembered block by
        block no longer fits.
        """
        self.forget_pending()
        self._beforehand = self.upheaval = None
        self._evidence.clear()
        self._amounts.clear()

    def open(self, control: str = "") -> int:
        return sum(action["art"] == control or not control for action in self._pending)

    def places(self, control: str) -> list:
        """Where actions of this kind have just been whose effect cannot be seen yet (None: no
        place).
        """
        return [action["stelle"] for action in self._pending if action["art"] == control]

    def see(self, image: Any, at: float, patience: float) -> None:
        """A new image of the same cutout, taken at `at`."""
        step, small = self._step(image), self._small(image)
        if self._last is not None and self._last[0].shape != small.shape:
            self.forget_pending()
        if self._last is None:
            self._last = small, at
            return
        before, when = self._last
        just_changed = self._blocks(before, small)
        if just_changed.any():
            self._stirrings, share = [*self._stirrings, at][-200:], float(just_changed.mean())
            if (
                len(self._amounts) >= UPHEAVAL_FROM
                and share > UPHEAVAL
                and share > UPHEAVAL_TIMES * sorted(self._amounts)[int(0.9 * len(self._amounts))]
            ):
                self.upheaval = self.upheaval if self.upheaval is not None else before
            else:
                self._amounts = [*self._amounts, share][-60:]
        if self._stillness is not None:
            if self._hand_at < when - 2 * max(self.answer, 0.04):
                self._stillness = self._stillness | just_changed
        elif self._hand_at < when - patience and at > when:  # in between it did nothing
            self._unrest[0] += 1
            self._unrest[1] += float(just_changed.mean())
        self._last = small, at
        if not self._pending:
            return
        quiet = None if self._by_itself is None else ~self._by_itself
        self.unclear = self._unrest[0] >= 2 and self._unrest[1] / self._unrest[0] > UNREST
        still_pending, by_image = [], dict[float, list]()
        for action in self._pending:
            if action["um"] >= at:  # the image is older than the action
                still_pending.append(action)
                continue
            # several actions between two images have the same one before them
            if (changed := by_image.get(id(action["vor"]))) is None:
                changed = by_image[id(action["vor"])] = self._blocks(action["vor"], small)
            blocks = changed if quiet is None else changed & quiet
            had_effect, there = self._had_effect(action, blocks, small, step)
            if (
                had_effect
                and not there
                and action["stelle"] is not None
                and self._there_by_control.get(action["art"], 0) >= 3
            ):
                had_effect = False
                if at - action["um"] < patience:
                    still_pending.append(action)
                    continue
            if there:
                self.exactly_there(action["art"])
                self.checked.add(action["art"])
                self._evidence[action["art"]] = []
                self._aims.discard(action["art"])
            elif had_effect:
                self._evidence[action["art"]] = [*self._evidence.get(action["art"], []), blocks][
                    -8:
                ]
                self._evidence_at[action["art"]] = [*self._evidence_at.get(action["art"], []), at][
                    -8:
                ]
            if not had_effect and at - action["um"] < patience:
                still_pending.append(action)
                continue
            if (there or not self.unclear) and action["art"] not in self.excluded:
                self.count(action["art"], had_effect, at - action["um"])
        self._pending = still_pending

    # -- comparing --------------------------------------------------------------------------------
    @staticmethod
    def _step(image: Any) -> int:
        return max(2, round(min(image.shape[:2]) / SAMPLES))

    def _small(self, image: Any) -> Any:
        step = self._step(image)
        return image[::step, ::step]

    @staticmethod
    def _grown(blocks: Any, n: int) -> Any:
        """The same blocks and n around them."""
        grown = blocks.copy()
        for _ in range(n):
            down = grown.copy()
            down[1:] |= grown[:-1]
            down[:-1] |= grown[1:]
            across = down.copy()
            across[:, 1:] |= down[:, :-1]
            across[:, :-1] |= down[:, 1:]
            grown = across
        return grown

    @staticmethod
    def _blocks(before: Any, after: Any) -> Any:
        """Which blocks differ. A single point (a blinking caret) is nothing yet."""
        import numpy as np

        different = Effect._different(before, after)
        height, width = (
            -(-different.shape[0] // BLOCK) * BLOCK,
            -(-different.shape[1] // BLOCK) * BLOCK,
        )
        full = np.zeros((height, width), bool)
        full[: different.shape[0], : different.shape[1]] = different
        return full.reshape(height // BLOCK, BLOCK, width // BLOCK, BLOCK).sum(axis=(1, 3)) >= 2

    @staticmethod
    def _different(before: Any, after: Any) -> Any:
        """Point by point: different? In one of the three colours is enough."""
        import numpy as np

        different = None
        for k in (0, 1, 2):
            one, other = before[:, :, k], after[:, :, k]
            changed = np.maximum(one, other) - np.minimum(one, other) > DIFFERENT
            different = changed if different is None else different | changed
        return different

    def _had_effect(self, action: dict, blocks: Any, small: Any, step: int) -> tuple[bool, bool]:
        """(had an effect, and exactly where it aimed)."""
        if action["stelle"] is None:
            return bool(blocks.any()), False
        x, y = int(action["stelle"][0] / step), int(action["stelle"][1] / step)
        corner = (slice(max(y - 1, 0), y + 2), slice(max(x - 1, 0), x + 2))
        part = self._different(action["vor"][corner], small[corner])
        if part.size and part.mean() > 0.3:
            return True, True
        return bool(blocks.any()), False

    # -- in words ---------------------------------------------------------------------------------
    def dead(self) -> list[str]:
        """Controls that have never had an effect."""
        return [name for name, (yes, no, _) in self.controls.items() if not yes and no]

    def report(self) -> str:
        return ", ".join(
            f"{name} {yes} von {yes + no}" for name, (yes, no, _) in self.controls.items()
        )
