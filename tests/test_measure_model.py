"""Python looks at the 3D models of the page by the names of the page: the self-test measures them
("Prüf dich"), and a change from dark to light draws them again. After the translation both still
used the old name, and nothing failed until the self-test ran on Windows."""

import json
import re

import pytest
from test_bedienung_seite import browser  # noqa: F401
from test_grafik_seite import neu, zeichne  # noqa: F401

from morph.overlay import stage


@pytest.fixture
def page_with_model(neu):  # noqa: F811
    page = neu()
    zeichne(page)
    return page


def test_the_self_test_sees_the_model_and_that_it_turns(page_with_model):
    page = page_with_model
    page.send(art="raum", drehe=True)
    page.js(stage.MEASURE.replace("DAUER", "900"))
    page.warte(1500)
    measured = json.loads(page.js("JSON.stringify(window.messung)"))
    assert measured["modell"] is True and measured["dreht"] is True and measured["bilder"] > 3


def test_a_change_to_light_draws_the_model_again(page_with_model):
    page = page_with_model
    page.js(
        "(() => { const model = [...document.querySelectorAll('#tafel > *')]"
        ".find(element => element.model).model, redraw = model.redraw;"
        " window.drawnAgain = 0; model.redraw = () => { window.drawnAgain++; redraw(); }; })()"
    )
    page.send(art="tafel", ton="hell")
    page.warte(300)
    assert page.js("window.drawnAgain") >= 1


def test_no_page_asks_an_element_for_its_model_by_the_old_name():
    """`form.modell` is data from Python and keeps its name, an element has `model`."""
    asks = re.compile(r"\b(?:e|element|node|group|found|old)\??\.modell\b")
    for path in sorted(stage.WEB.glob("*.js")):
        assert not asks.search(path.read_text(encoding="utf-8")), path.name
    assert not asks.search(stage.MEASURE)
