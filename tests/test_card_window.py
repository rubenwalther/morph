"""While the figure stands on another screen, a card gets a window of its own where work is done,
and the board stays (card_window.py). Which buttons it has and what a click does: test_bedienung.py.
"""

import sys
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from test_alltag import sagen  # noqa: E402
from test_bildschirme import buero, d, liegt, zwei  # noqa: E402,F401

from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.overlay import card_window, second_stage  # noqa: E402
from morph.overlay.stage import Stage  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.self_checks import memory_watch  # noqa: E402

WORK, CARD = (0, 0, 1920, 1080), {"art": "karte", "aktion": "Klicken auf «Senden»", "ziel": "Gmail"}


class Offline(Stage):
    """The real stage without a process: what it would have written there is in `sent`."""

    def __init__(self):
        super().__init__(False)
        self.sent, self.alive, self.loading, self.ended = [], True, False, False

    def _hand_over(self, command):
        self.sent.append(command)

    def is_alive(self):
        return self.alive

    def is_missing(self):
        return self.loading or not self.alive

    def end(self):
        self.ended = True

    def kinds(self):
        return [command["art"] for command in self.sent]


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(memory_watch, "measure", lambda: memory_watch.Measured(20.0, 32.0))
    w = N(stage=Offline(), built=[], clicks=[], in_video=False, now=0.0, log=[])

    def build(log):
        w.built.append(Offline())
        return w.built[-1]

    w.cards = card_window.CardWindow(
        w.stage,
        N(write=lambda kind, **fields: w.log.append(kind)),
        w.clicks.append,
        lambda: w.in_video,
        build,
        lambda: w.now,
    )

    def ready():
        w.cards.prepare()
        until = time.monotonic() + 5
        while not w.cards.pids and w.cards._window is None and time.monotonic() < until:
            time.sleep(0.005)
        return w.built[-1]

    w.ready = ready
    return w


def test_a_card_stands_in_its_own_window_and_nothing_else_changes(world):
    world.stage.send({"art": "tafel", "ton": "hell"})
    window = world.ready()
    assert window.kinds() == ["tafel", "leihe", "schlaf"]  # looks the same, without a figure
    world.stage.sent.clear()
    assert world.cards.open_on(WORK)
    world.stage.send(CARD)
    world.stage.send({"art": "karte_weg"})
    world.cards.close_card()
    screen = {"art": "schirm", "links": 0, "oben": 0, "breite": 1920, "hoehe": 1080}
    assert window.sent[3] == screen
    assert window.kinds()[4:] == ["schlaf", "karte", "karte_weg", "schlaf"]
    assert world.stage.sent == [] and not world.cards.is_open
    world.stage.send(CARD)
    assert world.stage.kinds() == ["karte"]  # afterwards they stand on the stage again


def test_a_click_there_counts_for_exactly_this_card(world):
    window, done = world.ready(), []
    world.cards.open_on(WORK)
    world.stage.send(CARD)
    window.on_click({"was": "ja", "karte": 1})
    assert world.clicks == [{"was": "ja", "karte": 1}] and world.stage.card_is_open
    number = window.sent[-1]["karte"]
    assert world.stage.on_card(number, lambda: done.append("yes")) and done == ["yes"]
    assert not world.stage.on_card(number + 1, lambda: done.append("no")) and done == ["yes"]


def test_a_card_that_is_already_open_moves_with_its_number(world):
    window = world.ready()
    world.stage.send(CARD)
    number = world.stage.sent[-1]["karte"]
    world.cards.open_on(WORK)
    assert world.stage.kinds()[-1] == "karte_weg"
    assert window.sent[-1]["art"] == "karte" and window.sent[-1]["karte"] == number


def test_if_the_window_dies_the_card_goes_on_where_the_figure_is(world):
    window = world.ready()
    world.cards.open_on(WORK)
    world.stage.send(CARD)
    window.alive = False
    assert world.stage.card_is_missing()
    world.cards.check(True)
    assert world.stage.sent[-1]["art"] == "karte" and not world.stage.card_is_missing()
    assert world.log == ["kartenfenster_weg"] and world.cards.pids == set()


def test_a_restarted_stage_does_not_show_the_card_a_second_time(world):
    world.ready()
    world.cards.open_on(WORK)
    world.stage.send(CARD)
    assert "karte" not in [command["art"] for command in world.stage.already_known()]
    world.cards.close_card()
    assert "karte" in [command["art"] for command in world.stage.already_known()]


@pytest.mark.parametrize("why", ["loading", "dead", "video", "none"])
def test_without_a_window_the_stage_has_to_come(world, why):
    if why != "none":
        window = world.ready()
        window.loading, window.alive = why == "loading", why != "dead"
        world.in_video = why == "video"
    assert not world.cards.open_on(WORK) and world.stage.card_window is None


@pytest.mark.parametrize("why", ["video", "memory"])
def test_it_is_not_started_where_it_would_do_harm(world, why, monkeypatch):
    world.in_video = why == "video"
    if why == "memory":
        monkeypatch.setattr(memory_watch, "measure", lambda: memory_watch.Measured(0.5, 32.0))
    world.cards._start()
    assert world.built == []


def test_it_goes_when_nobody_needs_it_any_more(world):
    window = world.ready()
    for world.now, busy in ((500, True), (500 + card_window.REST_S, False)):
        world.cards.check(busy)
    assert not window.ended
    world.now += 1
    world.cards.check(False)
    until = time.monotonic() + 5
    while not window.ended and time.monotonic() < until:
        time.sleep(0.005)
    assert window.ended and world.cards.pids == set()


def test_only_what_is_different_is_said_again(world):
    world.stage.send({"art": "tafel", "ton": "hell"})
    window = world.ready()
    window.sent.clear()
    second_stage.look_the_same(window, world.stage)
    assert window.sent == []
    world.stage.send({"art": "tafel", "ton": "dunkel"})
    second_stage.look_the_same(window, world.stage)
    assert window.sent == [{"art": "tafel", "ton": "dunkel"}]


@pytest.mark.parametrize("is_ready", [True, False])
def test_in_a_whole_task_the_stage_stays_with_its_board(d, is_ready):  # noqa: F811
    asked, prepared = [], []
    d.tools.card_window = N(
        prepare=lambda: prepared.append(True),
        open_on=lambda screen: asked.append(screen) or is_ready,
        close_card=lambda: asked.append("closed"),
    )
    sagen(d, "Geh weg")
    assert prepared == []  # the figure was still here
    where = []
    d.approval_card.ask = lambda *a, **kw: (where.append(liegt(d)), True)[1]
    d.hands.target_at = lambda x, y: Target("chrome.exe", "Gmail", "Senden", "button")
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Mach das fertig")
    work = ScreenView.of(*d.eyes.schirme[0])
    assert asked == [(work.left, work.top, work.width, work.height), "closed"]
    assert prepared == [True] and where == [960 if is_ready else 0] and liegt(d) == 960
