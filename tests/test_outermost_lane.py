"""At the outermost lane every further tap does nothing. It has to notice that even while it taps so
quickly that the next tap comes before the last one could have shown an effect."""

from types import SimpleNamespace

import pytest

from morph.reflex import reflex_steering

STEP, DELAY, TAU = 140.0, 0.05, 0.12


class Game:
    """The figure stands in the lane at 730 of a field that is 900 wide."""

    def __init__(self, place=730.0):
        self.now = 100.0
        steering = self.steering = object.__new__(reflex_steering.Steering)
        nothing = lambda *_: None  # noqa: E731
        steering.run = SimpleNamespace(
            _allowed_key=lambda name: (name, None),
            _release=nothing,
            _note_grip=nothing,
            _press=nothing,
        )
        steering.ground = SimpleNamespace(clock=lambda: self.now)
        steering.keys = {
            name: SimpleNamespace(kind="schritt", x=x, y=0.0, tau=TAU)
            for name, x in (("right", STEP), ("left", -STEP))
        }
        steering.place, steering.speed, steering.image_at = (place, 560.0), (0.0, 0.0), self.now
        steering.width, steering.height = 900.0, 640.0
        steering.figure_width = steering.figure_height = 40.0
        steering.delay, steering.tapped_down, steering.taps = DELAY, {}, []
        steering.fall, steering.floor_y, steering.mouse = 0.0, None, None
        steering.diagonal, steering.drift, steering.key_history = 1.0, [0.0, 0.0], []
        steering.barrier, steering.reached = [-1e9, -1e9, 1e9, 1e9], None
        steering._step_from, steering.matches, steering.tracks = None, (0, 0), []
        steering.stepped_to, steering._stood_at = [1e9, 1e9, -1e9, -1e9], None
        steering._count = nothing
        steering._force = lambda keys: (0.0, 0.0, 0.1)

    def tap(self, name):
        self.steering._tap(name)

    def wait(self, seconds, place=None):
        """So long, with an image every 20 ms; then the figure stands at `place`."""
        for _ in range(round(seconds / 0.02)):
            self.now += 0.02
            steering = self.steering
            steering.image_at = self.now
            if place is not None:
                steering.place = (place, 560.0)
            steering._check_step(self.now)


def test_it_notices_the_edge_although_it_keeps_tapping():
    game = Game(place=590.0)
    for _ in range(6):  # the first tap still works, the others go against the edge
        game.tap("right")
        game.wait(0.14, 730.0)
    assert game.steering.barrier[2] == 730.0


def test_it_notices_the_edge_at_the_second_slow_tap():
    game = Game()
    for _ in range(2):
        game.tap("right")
        game.wait(0.4)
    assert game.steering.barrier[2] == 730.0


def test_two_taps_that_cancel_each_other_out_are_no_edge():
    game = Game()
    game.tap("left")
    game.wait(0.04)
    game.tap("right")
    game.wait(0.4)  # one lane to the left and back again: it stands where it was
    assert game.steering.barrier == [-1e9, -1e9, 1e9, 1e9]


@pytest.mark.parametrize("pause", [0.14, 0.4])
def test_a_lane_that_can_be_reached_is_no_edge(pause):
    game = Game(place=450.0)
    for place in (590.0, 730.0):
        game.tap("right")
        game.wait(pause, place)
    game.wait(0.4)
    assert game.steering.barrier == [-1e9, -1e9, 1e9, 1e9]


@pytest.mark.parametrize("taps", [1, 2])
def test_a_tap_that_the_game_swallows_makes_no_edge_in_the_middle(taps):
    """Three lanes; for a moment (an animation, a hit) the game takes no key."""
    game = Game(place=210.0)
    game.steering.width = 420.0
    for _ in range(taps):
        game.tap("right")
        game.wait(0.14)
    game.wait(0.4)
    assert game.steering.barrier == [-1e9, -1e9, 1e9, 1e9]


def test_where_it_has_been_further_out_is_no_edge():
    game = Game(place=210.0)
    game.steering.width = 420.0
    game.tap("right")
    game.wait(0.4, 350.0)
    game.tap("left")
    game.wait(0.4, 210.0)
    for _ in range(8):
        game.tap("right")
        game.wait(0.14)
    assert game.steering.barrier[2] == 1e9
