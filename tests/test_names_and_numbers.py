"""Morph numbers what it draws: f1, f2, f3. Claude likes to call a formula "f1" too, and then the
board with this number was taken away, together with everything on it.
"""

import pytest
from test_kern import bau
from test_mitzeichnen import Schreiber
from test_tafel_aendern import da, feld, gesendet

TITLE = {"form": "tafel", "text": "Kraft"}
NEWTON = {"form": "kasten", "name": "newton", "text": "Kraft ändert Bewegung"}
NAMELESS = {"form": "kasten", "text": "Masse ist träge"}


def formula(name):
    return {"form": "formel", "name": name, "text": "F = m a"}


def board(*shapes):
    w = bau()
    w._w_zeichne([TITLE, *shapes])
    w.stage.post.clear()
    return w


@pytest.mark.parametrize("name", ["f1", "f2", "F1"])
def test_a_formula_with_the_number_of_a_drawing_joins_the_board(name):
    w = board(NEWTON)
    assert [shape["nr"] for shape in da(w).values()] == ["f1", "f2"]
    place = feld(da(w)["tafel"])
    answer = w._w_zeichne([formula(name)])[0]
    assert set(da(w)) == {"tafel", "newton", name} and "ersetzt" not in answer
    assert feld(da(w)["tafel"]) == place and not gesendet(w, "wischen")


def test_a_drawing_without_a_name_is_still_changed_by_its_number():
    """That is what Morph told Claude to call it."""
    w = board(NAMELESS)
    answer = w._w_zeichne([{**NAMELESS, "name": "f2", "text": "Masse bleibt gleich"}])[0]
    assert "An ihrer Stelle ersetzt: f2" in answer
    assert set(da(w)) == {"tafel", "f2"}


def test_an_explanation_keeps_its_board_too():
    steps = [
        {"satz": "Kraft ändert Bewegung.", "formen": [NEWTON]},
        {"satz": "So heisst das Gesetz.", "formen": [formula("f1")]},
    ]
    lesson = {"titel": "Kraft", "frage": "Klar?", "schritte": steps}
    s = Schreiber(lesson, name="erklaere", an=False)
    s.ruft()
    assert set(da(s.w)) == {"tafel", "newton", "f1"}
    assert not [shape for shape in s.formen() if shape.get("ersetzt")]
