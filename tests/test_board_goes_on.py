"""If Claude sends a whole board again, only what is different about it changes: nobody has to watch
the same board being drawn a second time.
"""

import pytest
from test_mitzeichnen import Schreiber, bis
from test_tafel_aendern import LISTE, MERKE, NETZ, A, da, feld, gesendet, tafel

BREAD = {"form": "tafel", "text": "Brot"}
LONGER = {**LISTE, "eintraege": ["Mehl", "Wasser", "Salz"]}


def numbers(w):
    return {name: shape["nr"] for name, shape in da(w).items()}


def places(w):
    return {name: feld(shape) for name, shape in da(w).items()}


@pytest.mark.parametrize("wipe", [True, False])
def test_the_same_board_again_changes_nothing(wipe):
    w = tafel()
    before = numbers(w)
    answer = w._w_zeichne([BREAD, NETZ, MERKE, LISTE], vorher_wischen=wipe)[0]
    assert numbers(w) == before and answer.startswith("OK")
    assert not gesendet(w, "wischen") and not gesendet(w, "zeichne")


@pytest.mark.parametrize("wipe", [True, False])
def test_only_what_is_different_is_drawn(wipe):
    w = tafel()
    before, stood = numbers(w), places(w)
    w._w_zeichne([BREAD, NETZ, MERKE, LONGER], vorher_wischen=wipe)
    drawn = [shape for message in gesendet(w, "zeichne") for shape in message["formen"]]
    assert [shape.get("ersetzt") for shape in drawn] == [before["zutaten"]]
    assert not gesendet(w, "wischen")
    assert {name: number for name, number in numbers(w).items() if name != "zutaten"} == {
        name: number for name, number in before.items() if name != "zutaten"
    }
    assert places(w)["ablauf"] == stood["ablauf"] and places(w)["merke"] == stood["merke"]


def test_what_is_no_longer_on_it_goes_and_what_is_new_joins():
    w = tafel()
    before = numbers(w)
    new = {"form": "kasten", "name": "ofen", "text": "Ofen auf 230 Grad"}
    w._w_zeichne([BREAD, NETZ, LISTE, new], vorher_wischen=True)
    assert set(da(w)) == {"tafel", "ablauf", "zutaten", "ofen"}
    assert [message.get("nrn") for message in gesendet(w, "wischen")] == [[before["merke"]]]
    assert [f["nr"] for m in gesendet(w, "zeichne") for f in m["formen"]] == [numbers(w)["ofen"]]


def test_other_things_beside_it_are_wiped_as_asked():
    w = tafel()
    w._w_zeichne([{"form": "kreis", "name": "K", "x": 5, "y": 5, "x2": 60, "y2": 60}])
    w._w_zeichne([BREAD, NETZ, MERKE, LISTE], vorher_wischen=True)
    assert "K" not in da(w) and len(w.drawings) == 4


def test_if_it_is_to_stay_from_now_on_it_does():
    w = tafel()
    w._w_zeichne([BREAD, NETZ, MERKE, LISTE], bleiben=True)
    assert len(w.drawings) == 4 and all(shape.get("bleibt") for shape in da(w).values())
    w.wipe_passing()
    assert set(da(w)) == {"tafel", "ablauf", "merke", "zutaten"}


def test_if_it_is_to_stand_somewhere_else_it_goes_there():
    w = tafel()
    w._w_zeichne([BREAD, NETZ, MERKE, LISTE], vorher_wischen=True, wo="unten rechts")
    middle = w.view.image_width / 2
    assert len(w.drawings) == 4 and all(place[0] > middle for place in places(w).values())


@pytest.mark.parametrize(
    "shapes", [[{**BREAD, "text": "Motor"}, NETZ], [A], [{**BREAD, "text": ""}, A]]
)
def test_another_topic_still_begins_with_an_empty_board(shapes):
    w = tafel()
    before = set(numbers(w).values())
    w._w_zeichne(shapes, vorher_wischen=True)
    assert not before & set(numbers(w).values())


def test_while_claude_is_still_writing_the_same_board_stays_too():
    """With "wipe first" at the front the board would be gone before anyone knows what comes."""
    call = {"vorher_wischen": True, "formen": [BREAD, NETZ, MERKE, LONGER]}
    s = Schreiber(call, vorher=lambda w: w._w_zeichne([BREAD, NETZ, MERKE, LISTE]))
    before = numbers(s.w)
    s.schreibt(', {"form": "liste"')
    bis(lambda: s.m._current is None or s.m._current.thread is not None)
    assert numbers(s.w) == before
    s.schreibt().ruft()
    after = numbers(s.w)
    assert {name for name in before if after[name] != before[name]} == {"zutaten"}
