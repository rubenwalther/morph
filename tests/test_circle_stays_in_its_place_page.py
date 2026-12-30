"""On the real page: what the user has circled belongs to a place on the screen.

If the stage goes to the other screen meanwhile, the circle must not turn up there as well; in the
lower right corner of it, on 2026-12-30.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import buehne_im_browser as stage_in_browser  # noqa: E402
from test_bedienung_seite import browser  # noqa: E402, F401

MAIN = {"links": 0, "oben": 0, "breite": 1280, "hoehe": 760}
LEFT = {"links": -1280, "oben": 0, "breite": 1280, "hoehe": 760}
STROKE = [[400, 200], [600, 200], [600, 400], [400, 400]]
SHOWN = """() => [...document.querySelectorAll('g.nutzer')].map(group => {
  const box = group.getBoundingClientRect();
  return getComputedStyle(group).display === 'none' || !box.width ? null
    : [Math.round(box.left / 10) * 10, Math.round(box.top / 10) * 10];
})"""


@pytest.fixture
def page(browser):  # noqa: F811
    shown = stage_in_browser.ImBrowser(browser)
    shown.warte(300)
    yield shown
    shown.zu()


def test_it_is_hidden_on_the_other_screen_and_back_in_its_place_afterwards(page):
    page.send(art="nutzer_strich", punkte=STROKE, fertig=True)
    page.warte(100)
    before = page.js(SHOWN)
    assert before[0] is not None
    page.send(art="schirm", **LEFT)
    page.warte(900)
    assert page.js(SHOWN) == [None]
    page.send(art="schirm", **MAIN)
    page.warte(900)
    assert page.js(SHOWN) == before


def test_finished_before_the_stage_has_come_it_still_lands_in_its_place(page):
    page.send(art="schirm", **LEFT)
    page.warte(900)
    page.send(art="nutzer_strich", punkte=STROKE, fertig=True)
    assert page.js(SHOWN) == [None]
    page.send(art="schirm", **MAIN)
    page.warte(900)
    assert page.js(SHOWN)[0] is not None
