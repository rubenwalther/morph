"""Before practising it tries out what has any effect here at all: space, arrows, a few letters,
click, place of the mouse, each once, and what had an effect once more.

A game rarely gives away its abilities in the image. What the user or the page says about them
Claude knows already; the rest is here, measured against what moves without it: whether more happens
afterwards, whether there are more or other spots, whether one changes direction. In words for
Claude, because when an ability helps towards the goal is a question for Claude and for the dials
(reflex_tuning).

Only in the playing field, only single harmless keys, never into a text field, for EXPLORE_S at
most. Every action goes through the same checks as always (Lauf._taste_ok, Lauf._klicke).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator
from typing import Any

from .reflexes import HaltError, blobs

# never Enter, Tab, Escape, function keys or anything with Ctrl, Alt, Windows: that leaves the game
# or submits something
INPUTS = ("space", "left", "right", "up", "down", "w", "a", "s", "d", "e", "q", "f", "x")
# what usually steers, each with its opposite: so that it does not get stuck at the rim
STEERS = (("a", "d"), ("left", "right"), ("w", "s"), ("up", "down"))
TEXT_FIELD = frozenset({"edit", "combobox"})
# in all; this long a key is down, and for this long it watches afterwards; this often it first only
# watches for the same time
EXPLORE_S, HOLDS_S, WATCHES_S, CALM_LOOKS = 12.0, 0.24, 0.26, 3
# this much more stirring than usual is noticed; a spot has to move this much differently from usual
MORE, FAR_PX = 1.8, 14


def same(one: Any, other: Any) -> bool:
    return max(abs(int(p) - int(q)) for p, q in zip(one, other, strict=False)) <= 32


class Glimpse:
    """What happened in the field in a short stretch of time.

    by_colour: colour -> (how many spots more, how much larger the largest, how far it moved: to the
    right, downwards; its size before).
    """

    def __init__(self, stirring: float, before: list, after: list) -> None:
        self.stirring = stirring
        self.by_colour: dict[tuple, tuple] = {}
        for _, _, colour, _ in before:  # the most noticeable ones first
            colour = tuple(int(value) for value in colour)
            if any(same(colour, known) for known in self.by_colour) or len(self.by_colour) >= 8:
                continue
            before_, after_ = (
                [spot for spot in before if same(spot[2], colour)],
                [spot for spot in after if same(spot[2], colour)],
            )
            if not after_:
                self.by_colour[colour] = (
                    -len(before_),
                    0.0,
                    0.0,
                    0.0,
                    max(spot[3] for spot in before_),
                )
                continue
            largest = max(before_, key=lambda spot: spot[3])
            nearest = min(
                after_,
                key=lambda spot: (
                    math.hypot(spot[0] - largest[0], spot[1] - largest[1])
                    + 2 * abs(spot[3] - largest[3])
                ),
            )
            self.by_colour[colour] = (
                len(after_) - len(before_),
                max(spot[3] for spot in after_) / max(largest[3], 1.0),
                nearest[0] - largest[0],
                nearest[1] - largest[1],
                largest[3],
            )


def where_to(dx: float, dy: float) -> str:
    across, down = (
        "nach rechts" if dx > 0 else "nach links",
        "nach unten" if dy > 0 else "nach oben",
    )
    return (
        across
        if abs(dx) > 2.2 * abs(dy)
        else down
        if abs(dy) > 2.2 * abs(dx)
        else f"{across} und {down.removeprefix('nach ')}"
    )


def noticeable(calm: list[Glimpse], glimpse: Glimpse) -> dict[tuple, str]:
    """What lay outside what happens here without it?

    (kind, colour, where to) -> in words. Only what is the same the second time was no chance.
    """
    found: dict[tuple, str] = {}
    stirring = max(calm_look.stirring for calm_look in calm)
    if glimpse.stirring > MORE * stirring + 0.004:
        found["regung", None, ""] = (
            f"es bewegt sich {glimpse.stirring / stirring:.1f} Mal so viel wie sonst"
            if stirring > 0.002
            else "etwas bewegt sich, sonst stand alles still"
        )
    for colour, (more, factor, dx, dy, size) in glimpse.by_colour.items():
        otherwise = [
            entry
            for calm_look in calm
            for known, entry in calm_look.by_colour.items()
            if same(known, colour)
        ]
        # not always to be seen, or it gets more, larger or smaller by itself as well: nothing can
        # be said about that
        if len(otherwise) < len(calm) or any(
            entry[0] or abs(entry[1] - 1) > 0.1 for entry in otherwise
        ):
            continue
        (min_more, max_more), (min_factor, max_factor), (min_x, max_x), (min_y, max_y) = (
            (min(entry[i] for entry in otherwise), max(entry[i] for entry in otherwise))
            for i in range(4)
        )
        if (
            more > max_more + 1
            or more < min_more - 1
            or more != 0
            and min_more == max_more == 0
            and size > 20
        ):
            found["zahl", colour, more > 0] = (
                f"{abs(more)} {'mehr' if more > 0 else 'weniger'} von der Farbe {colour}"
            )
        if factor and size > 12 and (factor < 0.85 * min_factor or factor > 1.18 * max_factor):
            found["groesse", colour, factor > 1] = (
                f"das Grösste in der Farbe {colour} wird {'kleiner' if factor < 1 else 'grösser'} "
                f"({size:.0f} → {size * factor:.0f} Pixel)"
            )
        # this far outside what it also moves by itself
        beyond_x, beyond_y = dx - min(max(dx, min_x), max_x), dy - min(max(dy, min_y), max_y)
        # if it moves without it as well, it has to be a clear jump
        spread, own_move = (
            max(max_x - min_x, max_y - min_y),
            max(abs(min_x), abs(max_x), abs(min_y), abs(max_y)),
        )
        if factor and math.hypot(beyond_x, beyond_y) > FAR_PX + 1.5 * spread + 0.4 * own_move:
            found["zieht", colour, where_to(beyond_x, beyond_y)] = (
                f"das in der Farbe {colour} ({size:.0f} Pixel) zieht {where_to(beyond_x, beyond_y)}"
            )
    return found


class Explorer:
    """Runs in place of a program in a run (reflexes.Lauf).

    result: input -> in words what was different afterwards; "" for nothing noticeable.
    """

    uses: frozenset[str] = frozenset()
    texts: dict[str, list[str]] = {}

    def __init__(self, run: Any, known: set[str]) -> None:
        self.run, self.known = run, known
        self.result: dict[str, str] = {}
        self.stopped_by, self.is_over = "", False
        self.meter, self.passes = run.program.meter, 0

    def new_image(self) -> None:
        pass

    # -- looking ----------------------------------------------------------------------------------
    def _field(self) -> Any:
        field = max(
            (field_ for field_ in self.run.fields.values() if field_.kind != "bild"),
            key=lambda field_: field_.width * field_.height,
            default=None,
        )
        return self.run._look()[0] if field is None else self.run._piece(field)

    def _look(self, seconds: float, action: Callable[[], object] | None = None) -> Glimpse:
        import numpy as np

        run, floor = self.run, self.run.ground
        run._image = None
        first = self._field()
        before, start, small, stirrings = blobs(first), floor.clock(), None, []
        step = max(2, round(min(first.shape[:2]) / 90))
        small = first[::step, ::step].astype(np.int16)
        if action is not None:
            action()
        while floor.clock() - start < seconds:
            run._sleep(0.05)
            run._image = None
            image = self._field()
            now = image[::step, ::step].astype(np.int16)
            if now.shape == small.shape:
                stirrings.append(float((np.abs(now - small).max(axis=2) > 24).mean()))
            small = now
        after = blobs(image)
        self._last_stirring = max(stirrings, default=0.0)
        return Glimpse(sum(stirrings) / max(len(stirrings), 1), before, after)

    def _outside(self) -> Any:
        """What stands beside the field: if that changes, the whole page scrolled."""
        import numpy as np

        run = self.run
        image = run._look(whole=True)[0]
        run._image = None
        mask = np.ones(image.shape[:2], bool)
        for field in run.fields.values():
            mask[
                max(int(field.y) - 4, 0) : int(field.y + field.height) + 4,
                max(int(field.x) - 4, 0) : int(field.x + field.width) + 4,
            ] = False
        return np.where(mask[::6, ::6, None], image[::6, ::6], 0).astype(np.int16)

    # -- doing ------------------------------------------------------------------------------------
    def _press(self, name: str) -> Callable[[], None]:
        run = self.run

        def press() -> None:
            keys, _ = run._allowed_key(name)
            run._press(keys)
            try:
                run._sleep(HOLDS_S)
            finally:
                run._release(keys)

        return press

    def _inputs(self) -> Iterator[tuple[str, Callable[[], object]]]:
        run, field = (
            self.run,
            max(
                (field_ for field_ in self.run.fields.values() if field_.kind != "bild"),
                key=lambda field_: field_.width * field_.height,
                default=None,
            ),
        )
        if run.focus(fresh=True).role in TEXT_FIELD:
            self.stopped_by = "Der Cursor steht in einem Textfeld, darum drückte er keine Taste"
        else:
            steering = {name for pair in STEERS for name in pair}
            own = [name for name in INPUTS if name in steering & self.known][:2]
            for name in own:  # what the program wants to steer with: is that right at all?
                yield name, self._press(name)
            does_steer = any(" zieht " in self.result.get(name, "") for name in own)
            for name in INPUTS:
                # if it steers with some of them already, the others mostly do the same
                if name not in self.known and not (does_steer and name in steering):
                    yield name, self._press(name)
        if field is not None:
            x, y = field.middle()

            def point(px: float, py: float) -> tuple[float, float]:
                # the way a program calculates
                return px / run.fx + run.ux, py / run.fy + run.uy

            if not {"klick", "maus"} & self.known:
                yield (
                    "maus links im Feld",
                    lambda: run._mouse(*point(field.x + 0.15 * field.width, y)),
                )
                yield (
                    "maus rechts im Feld",
                    lambda: run._mouse(*point(field.x + 0.85 * field.width, y)),
                )
            if "klick" not in self.known:
                yield (
                    "klick in die Mitte",
                    lambda: run._click_at(*point(x, y), None, "left_click", "klick"),
                )

    def execute(
        self, world: Any = None, stop: Any = None, clock: Any = None, forgive: Any = None
    ) -> None:
        """Called instead of a program; stopping raises as always."""
        import numpy as np

        run, floor = self.run, self.run.ground
        start, each_s, quiet_times = floor.clock(), HOLDS_S + WATCHES_S, 0
        effective: list[Any] = []
        calm, outside = [self._look(each_s) for _ in range(CALM_LOOKS)], self._outside()
        is_alive = min(calm_look.stirring for calm_look in calm) > 0.0005
        try:
            for name, action in self._inputs():
                if floor.clock() - start > EXPLORE_S - (len(effective) + 2) * each_s:
                    break
                noticed = noticeable(calm, self._look(each_s, action))
                now = self._outside()
                if (
                    now.shape == outside.shape
                    and float((np.abs(now - outside).max(axis=2) > 24).mean()) > 0.15
                ):
                    self.result[name] = (
                        "rollt oder ändert die ganze Seite, nicht das Spiel: nicht brauchen"
                    )
                    self.stopped_by = "Danach lag vielleicht alles anders, darum hörte er auf"
                    return
                self.result[name] = ""
                quiet_times = quiet_times + 1 if self._last_stirring == 0 and is_alive else 0
                # everything moved here, and now nothing does any more: it died doing it
                if quiet_times >= 2:
                    self.is_over = True
                    break
                if noticed:
                    # if there is not enough time for a second try, it stays like this
                    self.result[name] = "nur einmal gesehen, " + self._words(noticed, noticed)
                    effective.append((name, action, noticed))
                run._sleep(0.05)
            # once more, the other way round: chance rarely repeats itself, and what was only the
            # consequence of the key before now has another one before it. What does more than steer
            # first: afterwards the time may be up
            for name, action, noticed in (
                ()
                if self.is_over
                else sorted(
                    reversed(effective),
                    key=lambda entry: not {kind for kind, _, _ in entry[2]} & {"zahl", "groesse"},
                )
            ):
                if floor.clock() - start > EXPLORE_S:
                    break
                again = noticeable(calm, self._look(each_s, action))
                self.result[name] = self._words(noticed, again)
                run._sleep(0.1)
            self._while_moving(each_s, start, calm)
        except HaltError as error:
            if error.reason not in ("gesperrt", "steht"):
                raise
            self.stopped_by = f"Er hörte auf: {error.text}"
        if is_alive and not self.is_over:
            # something moved here before, now nothing does any more: the game is probably over
            self.is_over = self._look(0.4).stirring == 0

    def _while_moving(self, each_s: float, start: float, standing: list[Glimpse]) -> None:
        """Some abilities only show while the figure is moving (a sprint, a jump).

        If it knows what steers already, it tries the rest once more meanwhile.
        """
        run, floor = self.run, self.run.ground
        pair = next(
            (
                pair_
                for pair_ in STEERS
                if any(" zieht " in self.result.get(name, "") for name in pair_)
            ),
            None,
        )
        remaining = [name for name, words in self.result.items() if not words and name in INPUTS]
        if (
            pair is None
            or not remaining
            or self.is_over
            or run.focus(fresh=True).role in TEXT_FIELD
        ):
            return

        def meanwhile(steering: str, name: str = "") -> Callable[[], None]:
            def press() -> None:
                keys, _ = run._allowed_key(steering)
                run._press(keys)
                if name:
                    run._sleep(0.05)
                    self._press(name)()

            return press

        def look_while(i: int, name: str = "") -> Glimpse:
            try:
                return self._look(each_s, meanwhile(pair[i % 2], name))
            finally:
                run.release_all()

        calm = [[look_while(i + 2 * colour) for colour in range(2)] for i in range(2)]
        # these colours get more, fewer, larger or smaller without it as well
        changing = [
            colour
            for calm_look in standing
            for colour, entry in calm_look.by_colour.items()
            if entry[0] or abs(entry[1] - 1) > 0.1
        ]
        for name in remaining:
            if floor.clock() - start > EXPLORE_S + 3:
                return
            first = noticeable(calm[0], look_while(0, name))
            again = noticeable(calm[1], look_while(1, name)) if first else {}
            # the direction is the other one the second time
            kinds = {
                (colour[0], colour[1])
                for colour in first
                if colour[0] == "regung"
                or not any(same(colour[1], changing_colour) for changing_colour in changing)
            } & {(colour[0], colour[1]) for colour in again}
            if kinds:
                self.result[name] = f"während er {pair[0]} oder {pair[1]} hält, " + ", ".join(
                    dict.fromkeys(
                        words_
                        for colour, words_ in again.items()
                        if (colour[0], colour[1]) in kinds
                    )
                )

    @staticmethod
    def _words(noticed: dict, again: dict) -> str:
        return ", ".join(
            again[key]
            for kind in ("zahl", "groesse", "zieht", "regung")
            for key in noticed
            if key[0] == kind and key in again
        )

    def words(self) -> list[str]:
        """For Claude and for the reflex: what had an effect, one sentence each."""
        return [f"{name}: {text}" for name, text in self.result.items() if text]
