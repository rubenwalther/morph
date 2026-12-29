"""The button for a new round: which one does a reflex press without anybody looking?

The one that Claude named in the image, as long as it is still called the same. Or the only one that
is new at the end. If there are several, if it does not see everything, or if there is a number on
it (a price, an amount), it stops and Claude decides by the image: where it is does not say which
one is right. If there is a price on it, it never presses it. In addition the gatekeeper holds for
each as always.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

import numpy as np

from ..safety.gatekeeper import BUTTON_ROLES, Target

SEARCHES_S = 5.0  # for this long it asks at most


def label(target: Target) -> str:
    """What it is called; numbers in it may change. That is how it recognises it again."""
    return re.sub(r"\d+", "#", " ".join((target.visible or target.element).split()).lower())[:80]


def _words(target: Target) -> str:
    from .reflexes import _clean

    return f"«{_clean(target.visible or target.element, 40) or 'ohne Aufschrift'}»"


def _has_number(target: Target) -> bool:
    return any(character.isdigit() for character in target.element + target.visible)


def has_price(target: Target) -> bool:
    """Is there a price on it? A currency sign, whichever, and a number."""
    return _has_number(target) and any(
        unicodedata.category(character) == "Sc" for character in target.element + target.visible
    )


def _candidates(
    image: Any, left: int, top: int, right: int, bottom: int, depth: int = 4
) -> list[tuple[int, int]]:
    """Where could a button be?

    In the middle of everything that stands out there, and in everything larger (a closing window, a
    bar) the same once more. Letters of a line count as one thing: it asks at the front and at the
    back.
    """
    from .reflexes import _groups, most_frequent

    piece = image[top:bottom, left:right]
    if piece.shape[0] < 6 or piece.shape[1] < 6:
        return []
    there = (
        np.abs(piece.astype(np.int16) - np.array(most_frequent(piece)[0], np.int16)).max(axis=2)
        > 30
    )
    ys, xs = np.nonzero(there)
    boxes = _groups(there, ys, xs) if len(ys) else []
    if len(ys) and not boxes:  # a photo, nothing but crumbs: then simply at equal distances
        return [(x, y) for y in range(top + 18, bottom, 36) for x in range(left + 45, right, 90)]
    rows: list[list] = []  # each [top, bottom, left, right, first box, last]
    for box in sorted(boxes, key=lambda box: box[2]):
        row = next(
            (
                row
                for row in rows
                if min(row[1], box[1]) - max(row[0], box[0])
                > 0.5 * min(row[1] - row[0], box[1] - box[0])
                and -3 <= box[2] - row[3] < 12
            ),
            None,
        )
        if row is None:
            rows.append([*box, box, box])
        else:
            row[:4], row[5] = (
                [min(row[0], box[0]), max(row[1], box[1]), row[2], max(row[3], box[3])],
                box,
            )
    places = []
    for row_top, row_bottom, row_left, row_right, first, last in rows:
        if row_bottom - row_top < 6 or row_right - row_left < 6:
            continue
        places += [
            (
                left + min((box[2] + box[3]) // 2, piece.shape[1] - 1),
                top + min((box[0] + box[1]) // 2, piece.shape[0] - 1),
            )
            for box in ((first,) if first is last else (first, last))
        ]
        if (
            depth
            and row_right - row_left > 60
            and row_bottom - row_top > 24
            and (row_right - row_left) * (row_bottom - row_top) < 0.98 * there.size
        ):
            places += _candidates(
                image,
                left + row_left,
                top + row_top,
                min(left + row_right, right),
                min(top + row_bottom, bottom),
                depth - 1,
            )
    return places


def all_buttons(
    run: Any, left: float, top: float, right: float, bottom: float, before: Any = None
) -> list[tuple[int, int, Target]] | None:
    """Every button in this piece of the window once, with a place on the screen; with two it knows
    enough. before: the whole window as it looked before; what has stayed the same does not
    belong to the end. None: it did not get everywhere.
    """
    floor = run.ground
    run._image = None
    image = run._look(whole=True)[0]
    height, width = image.shape[:2]
    left, top, right, bottom = (
        max(int(left), 0),
        max(int(top), 0),
        min(int(right), width),
        min(int(bottom), height),
    )
    before = before if before is not None and before.shape == image.shape else None
    buttons: dict[Any, Any] = {}
    asked: list[Any] = []
    until = floor.clock() + SEARCHES_S
    # from the middle
    for x, y in sorted(
        set(_candidates(image, left, top, right, bottom)),
        key=lambda point: (
            abs(point[0] - (left + right) / 2) / max(right - left, 1)
            + abs(point[1] - (top + bottom) / 2) / max(bottom - top, 1)
        ),
    ):
        if any(abs(x - point) < 6 and abs(y - point_y) < 6 for point, point_y in asked):
            continue
        around = np.s_[max(y - 8, 0) : y + 9, max(x - 12, 0) : x + 13]
        if (
            before is not None
            and int(
                (np.abs(image[around].astype(np.int16) - before[around]).max(axis=2) > 24).sum()
            )
            < 4
        ):
            continue
        asked.append((x, y))
        screen_x, screen_y = run._on_screen(x, y)
        if floor.clock() > until or not floor.belongs_to(
            floor.window_at(screen_x, screen_y), run.window.hwnd
        ):
            return None
        target = floor.target_at(screen_x, screen_y)
        run.halt()
        if target.role not in BUTTON_ROLES:
            continue
        name = label(target)
        # without a label only the place says whether it is the same one
        if not any(
            known_name == name
            and (known_name or abs(point - screen_x) + abs(point_y - screen_y) < 90)
            for known_name, point, point_y in buttons
        ):
            buttons[name, screen_x, screen_y] = target
            if len(buttons) > 1:
                break
    return [(screen_x, screen_y, target) for (_, screen_x, screen_y), target in buttons.items()]


def the_only_one(
    run: Any, left: float, top: float, right: float, bottom: float, before: Any = None
) -> tuple[tuple[int, int, str] | None, str]:
    """((x, y, label), "") or (None, why Claude has to decide).

    If there is none there at all, both are empty.
    """
    buttons = all_buttons(run, left, top, right, bottom, before)
    if buttons is None:
        return None, "Ob dort mehr als ein Knopf steht, konnte er nicht sicher sehen"
    if not buttons:
        return None, ""
    if len(buttons) > 1:
        names = " und ".join(_words(button[2]) for button in buttons)
        return None, (
            f"Dort steht mehr als ein Knopf ({names}), und welcher nur eine neue Partie beginnt, "
            "sieht man am Bild"
        )
    screen_x, screen_y, target = buttons[0]
    if why := run._click_reason(target, "left_click"):
        return None, f"Den Knopf {_words(target)} drückt er nicht: {why}"
    if has_price(target):
        return (
            None,
            f"Auf dem einzigen Knopf dort steht ein Preis ({_words(target)}), den drückt er nie",
        )
    if _has_number(target):
        return (
            None,
            f"Auf dem einzigen Knopf dort steht eine Zahl ({_words(target)}), vielleicht ein "
            f"Preis. Ob er nur eine neue Partie beginnt, sieht man am Bild",
        )
    return (screen_x, screen_y, label(target)), ""


def is_the_field(run: Any, field: Any, target: Target) -> bool:
    """Some pages call the whole playing area a button.

    Then a click into it is no click on the button of a closing window.
    """
    if has_price(target):
        return False
    return all(
        (
            target_there := run.ground.target_at(
                *run._on_screen(field.x + x_share * field.width, field.y + y_share * field.height)
            )
        ).role
        == target.role
        and label(target_there) == label(target)
        for x_share, y_share in ((0.1, 0.1), (0.9, 0.12), (0.5, 0.93))
    )
