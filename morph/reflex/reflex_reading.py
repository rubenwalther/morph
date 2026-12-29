"""Reading and typing, looking and remembering: what a reflex needs for words and for memory tasks
(reflexes.ABILITIES: tippe, nummer, deck_auf).

tippe: a text, or a field in which a word stands. Then it reads that, types it and next time waits
until another one stands there. Whether it arrived it sees by the field changing. nummer: what a
place looks like, as a number: the same thing has the same one. That is how a program remembers
images without knowing them. deck_auf: click, wait until what is below lies open, and its nummer. If
two different ones are still open, it first waits until they are closed again. verdeckt: which cells
of a grid are still closed. With that a memory game only ends when really nothing is closed any
more.

Every key goes through the same checks by itself as always (Lauf._taste_ok), every click too
(Lauf._klicke).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from .reflexes import Field, HaltError, _groups, most_frequent

# for this long it waits for a new word; if the same one stands there for this long, it is meant
# again; this fast something has to happen after typing
READS_S, AGAIN_S, EFFECT_S = 5.0, 1.5, 1.5
IN_VAIN = 3  # this many words in a row after which nothing happened
# here Windows names the title of the page, not what stands there
NO_WORD = frozenset({"document", "window", "pane", "image"})
# this many points per side it compares; this similar on average is the same image if it fills the
# whole cell; and this if it is a character on a background
FINE, SAME, SURE = 40, 9.0, 20.0
# in addition no place may differ this far, measured by the distance between character and
# background: a circle and a square in the same colour are almost the same on average, but not at
# the corners
SHAPE = 0.34
# for this long it waits until two different ones are closed again; until one lies open
CLOSED_S, OPEN_S = 4.0, 1.5
AGAIN = 3  # this often in a row it goes through everything that is still closed without a new pair


def read(run: Any, field: Field) -> str:
    """What stands there, as Windows says it, without the title of the page."""
    from ..safety.gatekeeper import is_protected

    target = run.ground.target_at(*run._on_screen(*field.middle()))
    run.halt()
    if is_protected(target):
        raise HaltError(
            "gesperrt", "Dort steht ein Feld für Passwort oder Karte. Das liest kein Reflex"
        )
    if target.role in NO_WORD and not target.visible:
        return ""
    return " ".join(
        next((text for text in (target.visible, target.value, target.element) if text), "").split()
    )


def key_for(character: str) -> str:
    return (
        "space"
        if character == " "
        else f"shift+{character.lower()}"
        if len(character.lower()) == 1 and character != character.lower()
        else character
    )


def type_word(
    run: Any, what: Any, afterwards: Any = None, where: Any = None, seconds: Any = None
) -> str:
    from .reflex_language import ProgramError

    if (
        type(what) is not str
        or type(afterwards) not in (str, type(None))
        or type(where) not in (str, type(None))
        or type(seconds) not in (int, float, type(None))
    ):
        raise ProgramError(
            'tippe("wort"): der Name eines Felds, in dem ein Wort steht, oder der Text selbst; '
            "danach, wenn nötig, eine Taste"
        )
    floor, field = run.ground, run.fields.get(what)
    word = what
    if field is not None:
        last, start, since, empty = run.typed.get(what, ("", -1e9)), floor.clock(), None, 0
        deadline = start + min(max(float(READS_S if seconds is None else seconds), 0.1), 60.0)
        while True:
            word = read(run, field)
            # a remainder of the old one means: it is still crossing out what has been typed
            if (
                word
                and word != last[0]
                and (
                    not last[0].endswith(word) or since is not None and floor.clock() - since > 0.4
                )
                or word
                and floor.clock() - last[1] > AGAIN_S
            ):
                break
            if word and word != last[0]:
                since = since if since is not None else floor.clock()
            empty += not word
            if empty > 8 and not run.words:
                raise ProgramError(
                    f"was in {what} steht, kennt Windows hier nicht als Text. Lesen Sie die "
                    f'Wörter selbst im Bild und geben Sie sie mit: for w in ["eins", "zwei"]: '
                    f'tippe(w, wo="{what}")'
                )
            if floor.clock() > deadline:
                return ""
            run._sleep(0.02)
    # the same text again and again: probably a field was meant that does not exist
    elif where is None:
        run.typed["", what] = times = run.typed.get(("", what), 0) + 1
        if times > 2:
            raise ProgramError(
                f"ein Feld «{what[:30]}» gibt es nicht, darum tippte er das Wort selbst, schon "
                f"{times - 1} Mal. Steht dort, was er tippen soll, geben Sie es als felder mit: "
                f"name {what[:30]}, art stelle, Box eng um das Wort"
            )
    if len(word) > 2000:
        raise ProgramError("tippe: höchstens 2000 Zeichen")
    field = field or (run._field(where) if where is not None else None)
    before = _piece(run, field) if field is not None else None
    # a single letter often has no effect that one sees; whether the word arrived it sees by the
    # field
    was_blind, run.blind = run.blind, True
    try:
        for character in word:
            run._key(key_for(character))
        if afterwards:
            run._key(afterwards)
    finally:
        run.blind = was_blind
    if field is None:
        return word
    if what not in run.fields:
        _until_the_next(run, field, before)
        return word
    run.typed[what] = word, floor.clock()
    until = floor.clock() + EFFECT_S
    while floor.clock() < until:
        if run._is_much(*run._difference(before, _piece(run, field))):
            run.words, run.in_vain = run.words + 1, 0
            return word
        run._sleep(0.01)
    run.in_vain += 1
    if run.in_vain >= IN_VAIN:
        raise HaltError(
            "wirkungslos",
            f"Er tippte {IN_VAIN} Mal, was in {what} steht, und dort änderte sich nichts: Zuerst "
            f'ins Spiel oder ins Eingabefeld klicken, oder danach eine Taste: tippe("{what}", '
            f'"space")',
            "ohne_wirkung",
        )
    return word


def _until_the_next(run: Any, field: Field, before: Any) -> None:
    """It knows the words but cannot read anything there: when is the next one there?

    Some games first cross out what has been typed and then change, some change right away. The
    first words show that: for this long it still waits after the last change whether another one
    comes.
    """
    floor, start = run.ground, run.ground.clock()
    last, at = before, None
    waits = 0.45 if len(run.changes_to) < 3 else min(1.5 * max(run.changes_to[-5:]) + 0.05, 0.6)
    first = None
    while floor.clock() - (at or start) < (waits if at is not None else EFFECT_S):
        now = _piece(run, field)
        if run._is_much(*run._difference(last, now)):
            at, last, first = floor.clock(), now, first or floor.clock()
        run._sleep(0.005)
    if at is None:
        run.in_vain += 1
        if run.in_vain >= IN_VAIN:
            raise HaltError(
                "wirkungslos",
                f"Er tippte {IN_VAIN} Wörter, und im Feld {field.name} änderte sich nichts: "
                f"Zuerst ins Spiel oder ins Eingabefeld klicken",
                "ohne_wirkung",
            )
        return
    run.changes_to.append(at - first)
    run.words, run.in_vain = run.words + 1, 0


def _piece(run: Any, field: Field) -> Any:
    run._image = None
    return run._piece(field).copy()


def _area(run: Any, place: Any, y: Any, row: Any) -> Field:
    """The piece around this place: the whole field, the cell without its rim, or a small square."""
    if type(place) in (tuple, list) and y is None:
        place, y, row = (*place, None, None)[:3]
    if type(place) is str:
        field = run._field(place)
        if y is None:
            whole: Field = field
            return whole
        x, y = run._place(place, y, row)
        width, height = 0.84 * field.width / field.columns, 0.84 * field.height / field.rows
        return Field("", "stelle", x - width / 2, y - height / 2, width, height)
    x, y = run._place(place, y, row)
    return Field("", "stelle", x - 24, y - 24, 48, 48)


def _small(image: Any, fine: int = FINE) -> Any:
    """fine by fine points, each the average of its piece."""
    height, width = image.shape[:2]
    ys, xs = (
        np.linspace(0, height, fine + 1).astype(int),
        np.linspace(0, width, fine + 1).astype(int),
    )
    sums = np.zeros((height + 1, width + 1, 3))
    sums[1:, 1:] = image.astype(float).cumsum(axis=0).cumsum(axis=1)
    top, bottom, left, right = (
        np.minimum(ys[:-1], height - 1),
        np.maximum(ys[1:], ys[:-1] + 1),
        np.minimum(xs[:-1], width - 1),
        np.maximum(xs[1:], xs[:-1] + 1),
    )
    bottom, right = np.minimum(bottom, height), np.minimum(right, width)
    pieces = (
        sums[np.ix_(bottom, right)]
        - sums[np.ix_(top, right)]
        - sums[np.ix_(bottom, left)]
        + sums[np.ix_(top, left)]
    )
    return pieces / ((bottom - top)[:, None] * (right - left)[None, :])[:, :, None]


def _ground(image: Any) -> Any:
    """What the character stands on: the most frequent colour, unless it reaches the rim nowhere.

    Then it is the character itself, large enough to fill more than its background.
    """
    colour = most_frequent(image)[0]
    rim = np.concatenate(
        [
            image[:4].reshape(-1, 3),
            image[-4:].reshape(-1, 3),
            image[:, :4].reshape(-1, 3),
            image[:, -4:].reshape(-1, 3),
        ]
    )[None]
    return (
        colour
        if (np.abs(rim.astype(np.int16) - np.array(colour, np.int16)).max(axis=2) <= 40).mean()
        >= 0.1
        else most_frequent(rim)[0]
    )


def _feature(image: Any) -> tuple:
    """(background, width, height, image) of what stands in the middle of the background, without
    the rim: Claude only estimates a grid roughly, then the same character sits a little
    differently in every cell. If nothing is on it, the image is None. If it fills everything (a
    photo), the whole piece counts.
    """
    ground = np.array(_ground(image), float)
    there = np.abs(image.astype(float) - ground).max(axis=2) > 40
    ys, xs = np.nonzero(there)
    if len(ys) < 0.002 * there.size:
        return ground, 0, 0, None
    height, width = there.shape
    inner = [
        box
        for box in _groups(there, ys, xs)
        if box[0] > 2
        and box[2] > 2
        and box[1] < height - 2
        and box[3] < width - 2
        and max(box[1] - box[0], box[3] - box[2]) >= 6
    ]
    if not inner:
        return (
            (ground, 0, 0, None)
            if there[height // 4 : height - height // 4, width // 4 : width - width // 4].mean()
            < 0.01
            else (ground, width, height, _small(image))
        )
    top, bottom, left, right = (
        min(box[0] for box in inner),
        max(box[1] for box in inner),
        min(box[2] for box in inner),
        max(box[3] for box in inner),
    )
    ys, xs = np.nonzero(there[top:bottom, left:right])  # the boxes are only exact to three points
    top, bottom, left, right = (
        top + ys.min(),
        top + ys.max() + 1,
        left + xs.min(),
        left + xs.max() + 1,
    )
    return ground, int(right - left), int(bottom - top), _small(image[top:bottom, left:right], 24)


def _difference(one: tuple, other: tuple) -> float:
    """How different two features are, 0 to 255."""
    if np.abs(one[0] - other[0]).max() > 40 or (one[3] is None) != (other[3] is None):
        return 255.0
    if one[3] is None:
        return float(np.abs(one[0] - other[0]).max()) / 8
    if one[3].shape != other[3].shape or any(
        abs(one_image - other_image) > 4 + 0.08 * max(one_image, other_image)
        for one_image, other_image in zip(one[1:3], other[1:3], strict=False)
    ):
        return 100.0
    one_image, other_image = one[3], other[3]
    return min(
        float(
            np.abs(
                one_image[1:-1, 1:-1]
                - other_image[
                    1 + dy : len(other_image) - 1 + dy, 1 + dx : len(other_image) - 1 + dx
                ]
            ).mean()
        )
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
    )


def _deviation(one: tuple, other: tuple) -> float:
    """How far do two characters differ where they are most different?

    1: as far as character and background. The seam at which the same character lies a little
    differently is narrow and disappears in the average over three by three points.
    """
    one_image, other_image = one[3], other[3]
    contrast = max(
        float(np.percentile(np.abs(feature[3] - feature[0]).max(axis=2), 90))
        for feature in (one, other)
    )
    deviations = []
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            difference = np.pad(
                one_image[1:-1, 1:-1]
                - other_image[
                    1 + dy : len(other_image) - 1 + dy, 1 + dx : len(other_image) - 1 + dx
                ],
                ((1, 1), (1, 1), (0, 0)),
                mode="edge",
            )
            soft = (
                sum(
                    difference[
                        1 + i : difference.shape[0] - 1 + i, 1 + k : difference.shape[1] - 1 + k
                    ]
                    for i in (-1, 0, 1)
                    for k in (-1, 0, 1)
                )
                / 9
            )
            deviations.append(float(np.sort(np.abs(soft).max(axis=2).ravel())[-12:].mean()))
    return min(deviations) / max(contrast, 20.0)


def _is_same(run: Any, one: tuple, other: tuple) -> bool:
    # strict: two that it took for the same did not stay there
    distance, strictness = _difference(one, other), 0.5 if run.is_strict else 1.0
    if one[3] is None or other[3] is None or one[3].shape != other[3].shape or len(one[3]) == FINE:
        return distance < SAME * strictness
    return distance < SURE * strictness and _deviation(one, other) < SHAPE * strictness


def number_of(run: Any, place: Any, y: Any = None, row: Any = None) -> int:
    feature = _feature(run._piece(_area(run, place, y, row)))
    if number := _known(run, feature):
        return number
    if len(run.seen_cards) >= 200:
        return 0
    run.seen_cards.append(feature)
    return len(run.seen_cards)


def _known(run: Any, feature: tuple) -> int:
    """Its number, 0: never seen yet."""
    differences = [(_difference(feature, known), i) for i, known in enumerate(run.seen_cards)]
    return next(
        (i + 1 for _, i in sorted(differences) if _is_same(run, feature, run.seen_cards[i])), 0
    )


def _wait_until_closed(run: Any) -> None:
    """If two that do not belong together are still open, wait until they are closed again."""
    if len(run.open) < 2:
        return
    (
        floor,
        ((first_field, first_number, first_closed), (second_field, second_number, second_closed)),
    ) = run.ground, run.open[-2:]
    start, since = floor.clock(), None
    while first_number != second_number and floor.clock() < start + CLOSED_S:
        run._image = None
        now = [_feature(run._piece(field)) for field in (first_field, second_field)]
        if _known(run, now[0]) != first_number and _known(run, now[1]) != second_number:
            since = since or floor.clock()
            # they are still turning, or look a little different closed than before
            if (
                all(
                    _is_same(run, feature, closed)
                    for feature, closed in zip(now, (first_closed, second_closed), strict=False)
                )
                or floor.clock() - since > 0.3
            ):
                run.covers_after = max(run.covers_after, floor.clock() - run.opened_at)
                break
        run._sleep(0.02)
    if first_number == second_number:
        run.equal_cards.append(
            (first_field, second_field, run.open[-2][2], run.open[-1][2], floor.clock())
        )
    run.open = []


def _check_pairs(run: Any, all_: bool = False) -> None:
    """What it took for a pair has to stay open.

    If it is closed again, only two different ones looked alike: from now on it compares more
    strictly.
    """
    waits = 1.4 * run.covers_after + 0.2 if run.covers_after else 1.5
    for pair in list(run.equal_cards):
        if not all_ and run.ground.clock() - pair[4] < waits:
            continue
        if (rest := pair[4] + waits - run.ground.clock()) > 0:
            run._sleep(rest)
        run._image = None
        run.equal_cards.remove(pair)
        if all(
            closed is not None and _is_same(run, _feature(run._piece(field)), closed)
            for field, closed in ((pair[0], pair[2]), (pair[1], pair[3]))
        ):
            run.is_strict = True
        else:
            run.pairs += 1


def uncover(run: Any, place: Any, y: Any = None, row: Any = None) -> int:
    floor, field = run.ground, _area(run, place, y, row)
    # that one is open already
    if (
        len(run.open) == 1
        and max(abs(run.open[0][0].x - field.x), abs(run.open[0][0].y - field.y)) < 2
    ):
        return int(run.open[0][1])
    _wait_until_closed(run)
    _check_pairs(run)
    closed = _feature(_piece(run, field))
    for _ in range(3):
        before = _piece(run, field)
        run._click_at(place, y, row, "left_click", "klick")
        run.program.new_image()
        if run._look_until(
            lambda: run._is_much(*run._difference(before, run._piece(field))),
            _stands(run, field),
            floor.clock() + OPEN_S,
            2,
        ):
            break
    number = number_of(run, place, y, row)
    run._sleep(0.05)  # is it only just turning over?
    run._image = None
    if (number_later := number_of(run, place, y, row)) != number:
        run._look_until(lambda: True, _stands(run, field), floor.clock() + OPEN_S, 3)
        number_later = number_of(run, place, y, row)
    # both have vanished at the same time: then they belonged together
    if (
        len(run.open) == 1
        and run.seen_cards[run.open[0][1] - 1][3] is not None
        and _feature(run._piece(run.open[0][0]))[3] is None
        and _feature(run._piece(field))[3] is None
    ):
        number_later = run.open[0][1]
    run.open, run.opened_at = [*run.open, (field, number_later, closed)][-4:], floor.clock()
    run.program.new_image()
    return number_later


def covered(run: Any, field: Any) -> list:
    """The cells of a grid that are still closed, as places (field, column, row).

    The first time it remembers what each one looks like closed; pairs that are open and empty
    places do not count even then.
    """
    from .reflex_language import ProgramError

    grid = run._field(field, ("raster",))
    if not grid.columns or not grid.rows:
        raise ProgramError(
            "verdeckt braucht ein raster: das Feld um alle Karten, mit spalten und zeilen"
        )
    _wait_until_closed(run)
    _check_pairs(run, all_=True)
    if grid.x > 12:  # beside the cards: below the mouse some look different
        run.ground.move(*run._on_screen(grid.x - 8, grid.y + grid.height / 2))
        run._sleep(0.1)
    run._image = None
    now = {
        (column, row): _feature(run._piece(_area(run, field, column, row)))
        for row in range(grid.rows)
        for column in range(grid.columns)
    }
    if (closed_then := run.covered_card.get(field)) is None:
        closed_then = run.covered_card[field] = _what_is_closed(run, grid, now)
        run.pairs, run.without = 0, 0
        return [(field, *cell) for cell in closed_then]
    closed = [
        (field, *cell) for cell, feature in closed_then.items() if _is_same(run, now[cell], feature)
    ]
    new_pairs, run.pairs = run.pairs, 0
    # everything lies there again as at the beginning: that is the next round already
    if len(closed) == len(closed_then) and 4 * new_pairs >= len(closed_then):
        return []
    run.without = 0 if new_pairs else run.without + 1
    if closed and run.without >= AGAIN:
        raise HaltError(
            "steht",
            f"{len(closed)} Karten sind noch zu, und er fand darunter kein Paar mehr. Decken Sie "
            f"zwei davon selbst auf und sehen Sie nach, was dort geschieht",
            "ohne_paar",
        )
    # the one that is open right now comes first
    single = [
        cell
        for cell in now
        if len(run.open) == 1
        and (area := _area(run, field, *cell))
        and max(abs(run.open[0][0].x - area.x), abs(run.open[0][0].y - area.y)) < 2
    ]
    return closed + [(field, *cell) for cell in single if closed]


def _what_is_closed(run: Any, field: Field, now: dict) -> dict:
    """What is closed at the beginning: backs all look the same, open pairs only two by two, and
    where nothing lies any more it looks as between the cards. If each looks different (numbers
    on the back), all of them are meant.
    """
    image, cell_width, cell_height = (
        run._piece(field),
        field.width / field.columns,
        field.height / field.rows,
    )
    gaps = [
        image[:, min(int(i * cell_width), image.shape[1] - 1)] for i in range(1, field.columns)
    ] + [image[min(int(i * cell_height), image.shape[0] - 1)] for i in range(1, field.rows)]
    gap = np.array(most_frequent(np.concatenate(gaps)[None])[0], float) if gaps else None
    empty = {
        cell
        for cell, feature in now.items()
        if feature[3] is None and gap is not None and np.abs(feature[0] - gap).max() < 12
    }
    there = {cell: feature for cell, feature in now.items() if cell not in empty} or now
    groups: list[list] = []
    for cell, feature in there.items():
        group = next((group for group in groups if _is_same(run, feature, there[group[0]])), None)
        group.append(cell) if group is not None else groups.append([cell])
    groups.sort(key=len, reverse=True)
    return {cell: there[cell] for cell in groups[0]} if len(groups[0]) > 2 else there


def _stands(run: Any, field: Field) -> Callable[[], bool]:
    last = None

    def stands() -> bool:
        nonlocal last
        before, last = last, run._piece(field).copy()
        return before is not None and not run._is_much(*run._difference(before, last))

    return stands
