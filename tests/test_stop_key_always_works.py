"""The stop key and Escape twice work whatever happens to the many other things that are looked
after in the background: one that fails every time, and one that hangs."""

import threading
import time
from types import SimpleNamespace

import pytest
from test_alltag import bau  # noqa: F401


class Keyboard:
    """Like GetAsyncKeyState: a short tap is reported once, even if the key is up again."""

    def __init__(self):
        self.tapped, self.held, self.over = set(), set(), threading.Event()

    def tap(self, key):
        self.tapped.add(key)

    def was_pressed(self, key):
        if self.over.is_set():
            raise SystemExit  # this is how the loops end here
        pressed = key in self.tapped or key in self.held
        self.tapped.discard(key)
        return pressed

    def is_pressed(self, key):
        if self.over.is_set():
            raise SystemExit
        return key in self.held

    def full_screen_game(self):
        return False


def nothing(*_):
    return None


@pytest.fixture
def watched(bau):  # noqa: F811
    morph, keyboard, stops = bau(), Keyboard(), []
    morph.windows, morph.is_busy = keyboard, lambda: True
    morph.mouse_path = SimpleNamespace(
        take_finished=list, pressed=False, switch_on=nothing, switch_off=nothing
    )
    morph.hand = SimpleNamespace(look=nothing)
    morph.emergency_stop = lambda **_: stops.append(time.monotonic())
    morph.keyboard, morph.stops = keyboard, stops
    yield morph
    keyboard.over.set()
    time.sleep(0.05)


def start(morph):
    threading.Thread(target=morph.watch_keys, daemon=True).start()
    time.sleep(0.3)


def fails(*_, **__):
    raise RuntimeError("broken")


def test_every_short_tap_stops_while_something_else_fails_all_the_time(watched):
    watched.figure.check = fails
    start(watched)
    for number in range(1, 6):
        watched.keyboard.tap("pause")
        time.sleep(0.33)
        assert len(watched.stops) == number


def test_the_stop_does_not_wait_for_something_that_hangs(watched):
    released = threading.Event()
    watched.for_app.check = lambda: released.wait(5)
    start(watched)
    pressed = time.monotonic()
    watched.keyboard.tap("pause")
    time.sleep(0.5)
    released.set()
    assert watched.stops and watched.stops[0] - pressed < 0.4


def escape_twice(keyboard):
    for _ in range(2):
        keyboard.held.add("esc")
        time.sleep(0.12)
        keyboard.held.discard("esc")
        time.sleep(0.12)


def test_escape_twice_works_while_something_else_fails_all_the_time(watched):
    watched.figure.check = fails
    start(watched)
    escape_twice(watched.keyboard)
    assert len(watched.stops) == 1


def test_if_it_is_unclear_whether_something_is_running_escape_twice_stops(watched):
    watched.is_busy = fails
    start(watched)
    escape_twice(watched.keyboard)
    assert len(watched.stops) == 1


def test_a_look_at_the_mouse_that_fails_takes_no_press_away(watched):
    watched.hand.look = fails
    start(watched)
    for number in range(1, 4):
        watched.keyboard.tap("pause")
        time.sleep(0.33)
        assert len(watched.stops) == number
    escape_twice(watched.keyboard)
    assert len(watched.stops) == 4
    watched.keyboard.held.add("pause")
    time.sleep(0.6)
    assert len(watched.stops) == 5  # held, and still only once


def test_keys_that_cannot_be_read_at_the_very_beginning_are_watched_all_the_same(watched):
    read, calls = watched.keyboard.was_pressed, []

    def fails_at_first(key):
        calls.append(key)
        return fails() if len(calls) == 1 else read(key)

    watched.keyboard.was_pressed = fails_at_first
    start(watched)
    watched.keyboard.tap("pause")
    time.sleep(0.33)
    assert len(watched.stops) == 1


def test_an_error_that_stays_does_not_fill_the_log(watched):
    lines = []
    watched.log.write = lambda event, **data: lines.append(event)
    watched.figure.check = watched.hand.look = fails
    start(watched)
    time.sleep(0.7)
    assert 1 <= lines.count("fehler_tasten") <= 2


def test_what_was_pressed_before_the_start_does_not_count(watched):
    watched.keyboard.tap("pause")
    start(watched)
    assert watched.stops == []


def test_a_key_that_is_held_stops_once(watched):
    start(watched)
    watched.keyboard.held.add("pause")
    time.sleep(0.4)
    assert len(watched.stops) == 1
