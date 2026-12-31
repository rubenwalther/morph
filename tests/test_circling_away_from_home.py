"""The figure lives on one screen, and the user circles something on the other one.

The stage has to be where the circle is drawn, or nobody sees it. On 2026-12-30 it went there with
every piece of the stroke and back home fifty times a second in between: 51 moves in seven seconds
in the log of the PC, and no circle to be seen.
"""

import re

import pytest
from test_probelauf import HaendeSchirm, augen, fenster, werkzeuge
from test_schirme import HAUPT, LINKS, TABELLE, bau, zeichne

from morph.common import configuration
from morph.core.orchestrator import Morph
from morph.desktop import screens
from morph.desktop.coordinates import ScreenView
from morph.overlay.circled_area import Collector, in_image

HOME, OTHER = HAUPT[:2], LINKS[:2]


@pytest.fixture
def tools(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(screens.time, "monotonic", lambda: now[0])
    tools = bau()
    tools.now = now
    tools.stage_on(tools._mapping_of(HOME))
    tools._home = tools._away = HOME
    tools._fetched_here = True
    tools.stage.post.clear()
    return tools


def moves(tools) -> list[int]:
    return [sent["links"] for sent in tools.stage.post if sent["art"] == "schirm"]


def circle(tools, seconds: float = 2.0) -> None:
    """As the key loop does it: fifty looks a second, with a piece of the stroke every 0.05 s."""
    for step in range(int(seconds * 50)):
        tools.now[0] += 0.02
        if step % 3 == 0:
            tools.circled_at(OTHER[0] + 200 + step, OTHER[1] + 300)
        tools.away_again()
    tools.circled_at(OTHER[0] + 200, OTHER[1] + 300)


def begin_task(tools, sentence="", circled=None):
    """As Morph.run_task does it, with the work screen that the user has set."""
    morph = object.__new__(Morph)
    morph.tools, morph.eyes, morph.stage = tools, tools.eyes, tools.stage
    tools.figure.in_a_task = lambda: True
    tools.hear(sentence)
    morph.report_screen(circled)


def test_the_stage_comes_once_and_stays_while_the_circle_is_drawn(tools):
    circle(tools)
    assert moves(tools) == [OTHER[0]]


def test_it_stays_while_the_circle_can_be_seen_and_then_goes_home(tools):
    circle(tools)
    for _ in range(20):  # the user is still saying what they want to know
        tools.now[0] += 1
        tools.away_again()
    assert moves(tools) == [OTHER[0]]
    tools.now[0] += screens.STROKE_SHOWN_S
    tools.away_again()
    tools.away_again()
    assert moves(tools) == [OTHER[0], HOME[0]]


def test_the_task_about_the_circle_happens_beside_it(tools):
    """The sentence becomes a task at once: it must not send the stage home, with the circle."""
    circle(tools)
    begin_task(tools, "What is this?", (OTHER[0] + 200, OTHER[1] + 300, OTHER[0] + 400, 500))
    tools.now[0] += 3
    tools.away_again()
    tools.task_over()
    tools.now[0] += 5
    tools.away_again()
    assert set(moves(tools)) == {OTHER[0]}
    tools.now[0] += screens.STROKE_SHOWN_S
    tools.away_again()
    assert moves(tools)[-1] == HOME[0]


@pytest.fixture
def set_to_the_left(tools):
    """As on the PC of the user: the work screen is the left one, the circle is on the main one."""
    tools.eyes.follow_pointer = lambda: setattr(tools.eyes, "number", tools.eyes.bei(*OTHER))
    tools.eyes.switch_to = lambda x, y: setattr(tools.eyes, "number", tools.eyes.bei(x, y))
    tools._home = tools._away = OTHER
    tools.stage_on(tools._mapping_of(OTHER))
    tools.stage.post.clear()
    return tools


CIRCLED = (HOME[0] + 900, HOME[1] + 300, HOME[0] + 1300, HOME[1] + 600)


def circle_on_the_main_screen(tools) -> None:
    for step in range(20):
        tools.now[0] += 0.05
        tools.circled_at(CIRCLED[0] + 20 * step, CIRCLED[1])
    tools.circled_at(CIRCLED[0], CIRCLED[1])


@pytest.mark.parametrize("sentence", ["What is this?", "Was ist das hier?", "Mach das links gross"])
def test_the_circle_counts_and_not_the_work_screen_that_is_set(set_to_the_left, sentence):
    """The stage went to the other screen, and Claude got the picture of that one: the area lay
    outside of it and had no width.
    """
    tools = set_to_the_left
    circle_on_the_main_screen(tools)
    begin_task(tools, sentence, CIRCLED)
    assert set(moves(tools)) == {HOME[0]} and tools.eyes.screen()[:2] == HOME
    left, top, right, bottom = in_image(CIRCLED, ScreenView.of(*tools.eyes.screen()))
    assert right - left > 100 and bottom - top > 50
    tools.now[0] += 5
    tools.away_again()
    tools.task_over()
    tools.away_again()
    assert set(moves(tools)) == {HOME[0]}


def test_afterwards_the_work_screen_counts_again(set_to_the_left):
    tools = set_to_the_left
    circle_on_the_main_screen(tools)
    begin_task(tools, "What is this?", CIRCLED)
    tools.task_over()
    begin_task(tools, "What time is it?")
    assert moves(tools)[-1] == OTHER[0] and tools.eyes.screen()[:2] == OTHER


def test_a_board_that_stands_on_the_other_screen_is_not_what_is_meant(set_to_the_left):
    tools = set_to_the_left
    begin_task(tools, "Draw me a table")
    tools.new_image()
    zeichne(tools, {"form": "tafel", "text": "Table"}, TABELLE)
    tools.task_over()
    circle_on_the_main_screen(tools)
    begin_task(tools, "And what does this mean?", CIRCLED)
    assert moves(tools)[-1] == HOME[0]


def test_a_later_task_begins_at_home_again(tools):
    circle(tools)
    tools.now[0] += screens.STROKE_SHOWN_S + 1
    tools.away_again()
    tools.eyes.mouse = tools.hands.mouse = OTHER[0] + 200, OTHER[1] + 300
    tools.figure.in_a_task = lambda: True
    tools.eyes.follow_pointer()
    tools.stage_for_task()
    assert moves(tools)[-1] == HOME[0]


def test_where_it_lives_nothing_moves_at_all(tools):
    for step in range(100):
        tools.now[0] += 0.02
        tools.circled_at(HOME[0] + 200 + step, HOME[1] + 300)
        tools.away_again()
    assert moves(tools) == []


def test_the_page_shows_the_stroke_for_just_as_long():
    page = (configuration.PACKAGE / "web" / "buehne.js").read_text(encoding="utf-8")
    shown = re.search(r"USER_STROKE_MS = (\d+)", page)
    assert shown and int(shown[1]) == screens.STROKE_SHOWN_S * 1000


# -- the whole way, with the real eyes and the screens and the setting of the user -----------------
MAIN_SCREEN, LEFT_SCREEN = (0, 0, 3440, 1440), (-1680, 397, 1680, 1050)


@pytest.fixture
def works_on_the_left():
    """`bildschirm = "links"`, and the browser the user circles something in is on the main one."""
    left, main = (
        {"bereich": (x, y, x + width, y + height), "arbeit": (x, y, x + width, y + height - 48)}
        for x, y, width, height in (LEFT_SCREEN, MAIN_SCREEN)
    )
    hands = HaendeSchirm()
    hands.monitore_liste = [main, left]
    hands.open = [fenster(7, "brave.exe", "Wikipedia - Brave", 0, 0, 3440, 1392)]
    tools = werkzeuge(hands)
    tools.eyes = augen([main, left], "links")
    tools.eyes.follow_pointer()
    tools.stage_on(tools._as_mapping(LEFT_SCREEN))
    return tools


STROKE = [(900, 300), (1300, 300), (1300, 600), (900, 600)]


def area_of_the_circle(tools) -> tuple[int, int, int, int] | None:
    """As Morph asks for it when the sentence that belongs to the circle is there."""
    morph = object.__new__(Morph)
    morph.tools, morph.eyes, morph.circles = tools, tools.eyes, Collector()
    morph.circles.add(STROKE)
    return morph.take_circled_area()


def circle_and_ask(tools, sentence="What is this?") -> tuple[int, int, int, int]:
    """From the strokes of the mouse to the beginning of the task; returns the circled area."""
    tools.circled_at(*STROKE[-1])
    area = area_of_the_circle(tools)
    assert area is not None
    begin_task(tools, sentence, area)
    return area


def test_claude_is_told_about_the_circled_screen_and_not_about_the_set_one(works_on_the_left):
    tools = works_on_the_left
    assert "Arbeitsbildschirm" in tools.work_screen_text()
    area = circle_and_ask(tools)
    assert tools.eyes.screen() == MAIN_SCREEN and area == (888, 288, 1312, 612)
    left, top, right, bottom = in_image(area, ScreenView.of(*tools.eyes.screen()))
    assert right - left > 100 and bottom - top > 50
    assert "Arbeitsbildschirm" not in tools.work_screen_text()


def test_what_claude_opens_for_it_comes_beside_the_circle(works_on_the_left):
    """It went to the set screen, while Claude and the figure stayed at the circle."""
    tools = works_on_the_left
    circle_and_ask(tools, "Open the page about this")
    tools.hands.open.insert(0, fenster(9, "mspaint.exe", "Paint", -1500, 500, -200, 1200))
    tools.hands.vorn_hwnd = 9
    assert tools._front_to_work_screen(old_windows={7}) is True
    assert [did for did in tools.hands.taten() if did[0] == "auf_schirm"] == [
        ("auf_schirm", "Paint", (0, 0, 3440, 1392))
    ]


def test_the_window_with_the_circle_stays_where_it_is(works_on_the_left):
    tools = works_on_the_left
    tools.hands.open[0] = fenster(7, "mspaint.exe", "Drawing - Paint", 0, 0, 3440, 1392)
    tools.hands.vorn_hwnd = 7
    circle_and_ask(tools)
    tools._front_to_work_screen(old_windows={7})
    assert [did for did in tools.hands.taten() if did[0] == "auf_schirm"] == []


def test_the_next_task_is_on_the_set_screen_again(works_on_the_left):
    tools = works_on_the_left
    circle_and_ask(tools)
    tools.task_over()
    begin_task(tools, "What time is it?")
    assert tools.eyes.screen() == LEFT_SCREEN and "Arbeitsbildschirm" in tools.work_screen_text()


def test_a_circle_drawn_while_a_task_begins_does_not_turn_its_eyes_away(works_on_the_left):
    """The user speaks, presses the key again and circles something, and only now the sentence
    becomes a task: Claude got the picture of the circle and the words about the other screen.
    """
    tools = works_on_the_left
    begin_task(tools, "What time is it?")
    tools.circled_at(*STROKE[-1])
    assert tools.eyes.screen() == LEFT_SCREEN


def test_a_task_in_between_does_not_make_the_circle_disappear(works_on_the_left):
    """It turned the eyes to the set screen, and there nothing was circled."""
    tools = works_on_the_left
    tools.circled_at(*STROKE[-1])
    begin_task(tools, "What time is it?")
    assert area_of_the_circle(tools) == (888, 288, 1312, 612)
