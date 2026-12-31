"""A board that Claude is still writing stays where it is.

If the last shapes had no room beside the others, the whole board was wiped away and drawn a second
time, sometimes in another place. It happened beside a window that fills half of the screen. Over a
window that fills all of it, a mere side note came large in the middle, because the first shape had
no room in the narrow column at the edge.
"""

from types import SimpleNamespace

import numpy as np
import pytest
from test_mitzeichnen import Schreiber, bis
from test_tafel_aendern import da, feld, gesendet

from morph.overlay.board_spot import CELL, LastLook

TITLE = {"form": "tafel", "text": "Kraft"}
STEPS = {
    "form": "liste",
    "name": "schritte",
    "text": "Vorgehen",
    "eintraege": ["Kräfte einzeichnen", "Achsen wählen", "Summe bilden", "Nach a auflösen"],
}
HINT = {"form": "kasten", "name": "hinweis", "text": "Reibung wirkt immer gegen die Bewegung"}
CURVE = {
    "form": "graph",
    "name": "kurve",
    "kurven": [{"ausdruck": "x^2", "von": 0, "bis": 5}],
}
LAW = {"form": "formel", "name": "gesetz", "text": "F = m a"}
MORE = {**STEPS, "name": "fehler", "text": "Häufige Fehler"}


def script_over(share):
    """A window full of writing that takes this share of the width, nothing beside it."""

    def put_up(w):
        view = w.view
        window = SimpleNamespace(
            hwnd=7,
            left=view.left,
            top=view.top,
            right=view.left + round(view.width * share),
            bottom=view.top + view.height,
            title="Skript",
            process="acrobat.exe",
            minimized=False,
        )
        rows, columns = -(-view.image_height // CELL), -(-view.image_width // CELL)
        filled = np.zeros((rows, columns), np.float32)
        filled[:, : round(columns * share)] = 1
        w.hands.open = [window]
        w.eyes.last_look = LastLook(view, [window], filled)

    return put_up


def claude(shapes, share, purpose="nebenbei"):
    call = {"sinn": purpose, "formen": shapes, "dauer_s": 300, "fertig": True}
    return Schreiber(call, vorher=script_over(share))


def write(shapes, share=0.5):
    """Claude writes the call: the title and two shapes are up, the next one has just begun."""
    s = claude(shapes, share)
    s.schreibt('{"form"', mal=4)
    bis(lambda: len(s.steht()) == 3)
    return s


@pytest.mark.parametrize("last", [[CURVE], [CURVE, LAW]])
def test_the_last_shapes_join_the_board_instead_of_a_second_one(last):
    s = write([TITLE, STEPS, HINT, *last])
    before = {name: shape["nr"] for name, shape in da(s.w).items()}
    place = feld(da(s.w)["tafel"])
    s.schreibt()
    answer = s.ruft()
    after = da(s.w)
    assert not answer.get("is_error") and set(after) == {
        "tafel",
        *(shape["name"] for shape in (STEPS, HINT, *last)),
    }
    assert {name: after[name]["nr"] for name in before} == before
    assert feld(after["tafel"]) == place and not gesendet(s.w, "wischen")


def test_everything_on_it_is_readable_and_nothing_overlaps():
    s = write([TITLE, STEPS, HINT, CURVE])
    s.schreibt().ruft()
    shapes = da(s.w)
    board = shapes.pop("tafel")
    for name, shape in shapes.items():
        assert board["x"] <= shape["x"] < shape["x2"] <= board["x2"], name
        assert board["y"] <= shape["y"] < shape["y2"] <= board["y2"], name
        for other, one in shapes.items():
            assert other == name or not (
                min(shape["x2"], one["x2"]) > max(shape["x"], one["x"])
                and min(shape["y2"], one["y2"]) > max(shape["y"], one["y"])
            ), (name, other)


def test_over_a_full_window_a_side_note_waits_for_its_narrow_place():
    s = claude([TITLE, CURVE, LAW, HINT], share=1)
    s.schreibt('{"form"', mal=4)
    bis(lambda: s.m._current.thread is not None and not s.m._current.thread.is_alive())
    assert s.steht() == []
    s.schreibt().ruft()
    assert place_in_width(s.w) > 0.75 and len(s.steht()) == 4


def test_the_thing_itself_is_large_in_the_middle_at_once():
    s = claude([TITLE, CURVE, LAW, HINT], share=1, purpose="haupt")
    s.schreibt('{"form"', mal=3)
    bis(lambda: s.steht()[:2] == ["tafel", "graph"])
    assert abs(place_in_width(s.w) - 0.5) < 0.01


def test_a_narrow_board_does_not_spread_over_the_window_while_more_is_to_come():
    s = write([TITLE, HINT, STEPS, CURVE, MORE], share=1)
    place = feld(da(s.w)["tafel"])
    assert place_in_width(s.w) > 0.75
    s.schreibt().ruft()
    assert feld(da(s.w)["tafel"]) == place and len(da(s.w)) == 5


def place_in_width(w):
    """Where the middle of the board is: 0 at the left edge of the screen, 1 at the right."""
    left, _, right, _ = feld(da(w)["tafel"])
    return (left + right) / 2 / w.view.image_width
