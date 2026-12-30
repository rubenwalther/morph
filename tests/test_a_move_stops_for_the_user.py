"""Reading along, Morph makes the moves itself on request. If the user takes the mouse, it stops.

test_mitlesen.py also counts it as good if somebody has won by then, and so it did not notice that
the mouse was never asked about (reflex/reading_along.py).
"""

import pytest
from test_alltag import antwort, blasen, sagen
from test_alltag import bau as alltag_bau  # noqa: F401
from test_mitlesen import VierGewinnt, bis, mitlesen
from test_mitlesen import bau as reading_along  # noqa: F401


@pytest.fixture
def game():
    return VierGewinnt(3)


@pytest.fixture
def morph(reading_along, game):  # noqa: F811
    """It reads along in a game that has just begun."""
    morph = reading_along(game)
    morph.claude.antworten = [mitlesen(game), antwort("Ich lese mit.")]
    sagen(morph, "Lies bei dem Spiel mit")
    return morph


def clicks(game):
    return [deed for deed in game.done if deed[0] == "left_click"]


def test_if_the_user_takes_the_mouse_during_a_move_it_only_shows_from_then_on(morph, game):
    # as soon as Morph has noted where the mouse is, the user moves it away
    game.remember_mouse = lambda: setattr(game, "maus_weg", True)
    sagen(morph, "Mach du")
    assert bis(lambda: "ich zeige nur noch" in blasen(morph), 10)
    assert not game.sieger and len(clicks(game)) <= 1
    assert not morph.everyday_reflexes.reader.itself
    assert morph.everyday_reflexes.is_reading_along  # it goes on reading


def test_between_its_moves_the_mouse_belongs_to_the_user(morph, game):
    game.maus_weg = True  # the user moves the mouse all the time, only not during a move
    sagen(morph, "Mach du")
    assert bis(lambda: len(clicks(game)) >= 2, 20)
    assert "ich zeige nur noch" not in blasen(morph)
