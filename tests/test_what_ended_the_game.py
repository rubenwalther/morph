"""Which thing next to the figure ended the game? It avoids that one from then on, and names it."""

from types import SimpleNamespace

import pytest

from morph.reflex.reflex_steering import Steering

YELLOW, LINE, BLUE = (231, 180, 22), (138, 143, 148), (40, 80, 200)


@pytest.fixture
def steering():
    """It has looked 100 times what is next to the figure in the middle of a game."""
    one = object.__new__(Steering)
    one.beside, one.extras, one._unexplained, one._touched = [], [], [], []
    one.checks, one.endings = 100, 0
    one.eyes = SimpleNamespace(wanted=[])
    return one


def ends_beside(steering, *colours):
    steering._strangers = lambda image, place, known: [(colour, True) for colour in colours]
    return steering._suspects(None, None, None)


def usually_beside(steering, colour, times):
    steering._remember_beside(colour)[1] = times


def test_a_line_beside_every_crash_is_not_the_obstacle(steering):
    """The cars come while it changes the lane: the line between the lanes is always there too."""
    usually_beside(steering, YELLOW, 1)
    usually_beside(steering, LINE, 4)
    for _ in range(3):
        ends_beside(steering, LINE, YELLOW)
    assert steering.extras == [YELLOW] and steering.eyes.wanted == [("weg", YELLOW)]


def test_the_rarest_thing_is_named_first(steering):
    usually_beside(steering, YELLOW, 1)
    usually_beside(steering, LINE, 9)
    assert ends_beside(steering, LINE, YELLOW) == [YELLOW, LINE]


def test_a_second_obstacle_is_still_found_by_its_own_crashes(steering):
    for _ in range(2):
        ends_beside(steering, YELLOW, BLUE)
    assert len(steering.extras) == 1
    other = BLUE if steering.extras == [YELLOW] else YELLOW
    ends_beside(steering, other)
    assert len(steering.extras) == 1  # once is a coincidence
    ends_beside(steering, other)
    assert set(steering.extras) == {YELLOW, BLUE}
