"""What the real page does while the stage takes a picture of its drawings, and how a card looks in
the window that shows nothing else (stage_picture.py, card_window.py).
"""

import json

import pytest
from buehne_im_browser import ImBrowser
from test_bedienung_seite import browser  # noqa: F401

BOARD = {"form": "tafel", "nr": "f1", "text": "Newton", "x": 60, "y": 120, "x2": 460, "y2": 420}


@pytest.fixture
def page(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    shown = ImBrowser(browser, 1000, 700)
    yield shown
    assert not shown.fehler
    shown.pg.close()


def ask(page, **what):
    page.js("""(() => { window.HEARD = []; const log = console.log;
      console.log = text => { if (String(text).startsWith('ANTWORT:'))
        HEARD.push(JSON.parse(text.slice(8))); log(text); }; })()""")
    page.send(art="foto", nr=5, **what)
    page.warte(150)
    return next(answer for answer in page.js("HEARD") if answer["art"] == "foto")


def is_seen(page, selector):
    return page.js(
        """selector => { const style = getComputedStyle(document.querySelector(selector));
      return style.visibility === 'visible' && +style.opacity > .98; }""",
        selector,
    )


def box_of(page, selector):
    return page.js(
        """selector => { const box = document.querySelector(selector)
      .getBoundingClientRect(); return [box.left, box.top, box.right, box.bottom]; }""",
        selector,
    )


def test_only_what_covers_the_drawing_steps_aside_and_is_back_at_once(page):
    page.send(art="zeichne", dauer_ms=60000, formen=[BOARD])
    page.send(art="karte", karte=1, aktion="Senden", ziel="An: Tim", inhalt="Hallo")
    page.warte(2500)
    left, top, right, bottom = map(round, box_of(page, ".brett"))
    assert box_of(page, "#karte")[0] < right < box_of(page, "#figur")[0]  # the card is over it
    answer = ask(page, nrn=["f1"])
    assert answer["ok"] and answer["farbe"].startswith("#")
    assert answer["kasten"] == [left - 12, top - 12, right + 12, bottom + 12]
    assert [is_seen(page, what) for what in (".brett", "#karte", "#figur")] == [True, False, True]
    page.js("befehl({ art: 'foto', fertig: true })")
    assert all(is_seen(page, what) for what in (".brett", "#karte", "#figur"))


def test_what_stepped_aside_is_back_before_the_next_frame_without_fading_in(page):
    """On a busy PC the frame came too late, and the card faded in as if it were new."""
    page.send(art="zeichne", dauer_ms=60000, formen=[BOARD])
    page.send(art="karte", karte=1, aktion="Senden", ziel="An: Tim", inhalt="Hallo")
    page.warte(2500)
    ask(page, nrn=["f1"])
    before, after, fading = page.js("""(() => { const card = document.getElementById('karte');
      const opacity = () => +getComputedStyle(card).opacity, before = opacity();
      befehl({ art: 'foto', fertig: true });
      return [before, opacity(), !!document.querySelector('.beiseite,.starr') ||
        card.getAnimations().some(moving => moving.transitionProperty === 'opacity')]; })()""")
    assert [before, after, fading] == [0, 1, False]


def test_a_note_in_a_corner_counts_too(page):
    """The element around the notes has no size of its own."""
    notes = [{"text": "Milch"}, {"text": "Brot"}]
    note = {"name": "x", "titel": "Heute", "art": "haken", "eintraege": notes}
    page.send(art="zettel", an=True, zettel=[note])
    page.warte(900)
    ask(page, kasten=[round(value) for value in box_of(page, ".zettelkarte")])
    assert page.js("+getComputedStyle(document.getElementById('zettel')).opacity") == 0
    page.send(art="foto", fertig=True)


def test_a_part_of_the_screen_ends_where_the_stage_ends(page):
    answer = ask(page, kasten=[900, 600, 1400, 900])
    assert answer["ok"] and answer["kasten"] == [900, 600, 1000, 700]
    page.send(art="foto", fertig=True)
    assert ask(page, kasten=[1000, 0, 1500, 700])["grund"] == "nichts da"
    assert ask(page, nrn=["f9"])["grund"] == "nichts da"


def test_the_card_stands_alone_in_its_window(page):
    page.send(art="leihe", an=True, karte=True)
    page.send(art="schlaf", an=True)
    page.warte(200)
    page.send(art="schlaf", an=False)
    for action in ("Klicken auf «Senden»", "Löschen von «Entwurf»"):
        page.send(
            art="karte",
            karte=3,
            aktion=action,
            ziel="Gmail",
            inhalt="Hallo",
            knoepfe={"ja": "Ja", "nein": "Abbrechen"},
        )
        page.warte(900)
        left, top, right, bottom = box_of(page, "#karte")
        assert is_seen(page, "#karte") and right - left > 200, json.dumps([left, right])
        assert left >= 0 and top >= 0 and right <= 1000 and bottom <= 700
        assert not is_seen(page, "#figur") and {"ja", "nein"} <= set(page.knoepfe())
        page.send(art="karte_weg")
        page.warte(400)
        assert not is_seen(page, "#karte") and not is_seen(page, "#figur")
