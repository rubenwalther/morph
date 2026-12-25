"""Frei reden auf den echten Seiten: der Punkt an der Figur (er erscheint, verschwindet, verdeckt nichts und bewegt nichts), das Mikrofonzeichen, und die Einstellung im Fenster. Ohne Browser überspringt sich das."""
import re
import time

import pytest

from buehne_im_browser import ImBrowser
from test_app_seiten import seite
from test_bedienung_seite import browser  # noqa: F401

PUNKT = """(() => { const e = document.getElementById('merkt'), s = getComputedStyle(e), r = e.getBoundingClientRect(), f = document.getElementById('figur').getBoundingClientRect();
  return { da: s.visibility === 'visible' && r.width > 0, wie: e.className, x: r.left + r.width / 2, y: r.top + r.height / 2, breite: r.width, fx: f.left + f.width / 2, fy: f.top + f.height / 2, grund: s.backgroundColor, fang: s.pointerEvents,
           ruhig: s.animationName === 'none' && !parseFloat(s.transitionDuration) }; })()"""


@pytest.mark.parametrize("ton, figur, ohne_grafik", [("dunkel", 1, False), ("hell", 1, True), ("dunkel", 1.5, False)])  # der flüssige Körper und der gezeichnete ohne Grafikkarte
def test_der_punkt_sitzt_am_rand_der_figur_und_geht_von_selbst(browser, ton, figur, ohne_grafik):  # noqa: F811
    s = ImBrowser(browser, ton=ton, werte={"figur": figur}, ruhig=True, ohne_grafik=ohne_grafik)
    s.sende(art="bedienung", figur=figur, schrift=1)
    s.warte(300)
    assert not s.js(PUNKT)["da"]
    vorher = s.js(PUNKT)
    s.sende(art="merkt", wie="ring", s=4)
    ring = s.js(PUNKT)
    s.sende(art="merkt", wie="voll", s=1)
    voll = s.js(PUNKT)
    assert ring["da"] and voll["da"] and (ring["wie"], voll["wie"]) == ("ring", "voll") and ring["grund"] != voll["grund"] and ring["ruhig"] and ring["fang"] == "none"
    assert (ring["fx"], ring["fy"]) == (vorher["fx"], vorher["fy"])  # an ihm bewegt sich deswegen nichts
    weit = ((ring["x"] - ring["fx"]) ** 2 + (ring["y"] - ring["fy"] - 6 * figur) ** 2) ** .5
    assert 34 * figur < weit < 44 * figur and ring["breite"] == 10 and ring["x"] > ring["fx"] and ring["y"] < ring["fy"]
    assert s.js("!document.querySelector('#blase.da,#karte.da')")  # kein Wort dazu
    s.warte(1300)
    assert not s.js(PUNKT)["da"]
    s.sende(art="merkt", wie="ring", s=4)
    s.sende(art="merkt", wie="")
    assert not s.js(PUNKT)["da"] and not s.fehler


def test_unsinn_zeigt_nichts(browser):  # noqa: F811
    s = ImBrowser(browser, ruhig=True)
    for wie in ("rot", None, 3):
        s.sende(art="merkt", wie=wie)
        assert not s.js(PUNKT)["da"]
    assert not s.fehler


def test_klein_an_der_tafel_sitzt_er_naeher_und_weggeschickt_ist_er_weg(browser):  # noqa: F811
    s = ImBrowser(browser, ruhig=True)
    s.sende(art="merkt", wie="voll", s=10)
    gross = s.js(PUNKT)
    s.js("document.getElementById('figur').classList.add('klein')")
    klein = s.js(PUNKT)
    assert klein["da"] and klein["x"] - klein["fx"] < (gross["x"] - gross["fx"]) * .7
    s.js("document.getElementById('figur').classList.add('versteckt')")
    assert not s.js(PUNKT)["da"] and not s.fehler


def test_die_wahl_im_fenster(browser):  # noqa: F811
    """"Frei" steht unter "Worauf er hört", mit dem Satz, dass Text hinausgeht. Der Schalter zum Handeln erscheint erst dann und ist aus."""
    pg = seite(browser, "einstellungen/zuhoeren")
    pg.wait_for_selector("input[value=frei]")
    text = pg.inner_text("body")
    assert "Er merkt, wann er gemeint ist" in text and "gehen kurz als Text an Claude, auch solange er nur zeigt" in text and "Ohne Namen handeln" not in pg.inner_text("body")
    pg.check("input[value=frei]")
    pg.wait_for_function("document.body.innerText.includes('Ohne Namen handeln')")
    schalter = pg.locator('label.reihe:has-text("Ohne Namen handeln") input')
    assert not schalter.is_checked() and "wartet immer eine Karte" in pg.inner_text("body")
    pg.check("input[value=name]")
    pg.wait_for_function("!document.body.innerText.includes('Ohne Namen handeln')")
    pg.close()


@pytest.mark.parametrize("sprache, satz", [("de", "Ein Punkt an mir zeigt, wann ich mich gemeint fühle"), ("en", "A dot next to me shows when I think you mean me")])
def test_die_startseite_sagt_was_er_tut(browser, sprache, satz):  # noqa: F811
    pg = seite(browser, "start", f"mikrofon=frei&hoert=frei&sprache={sprache}")
    ende = time.monotonic() + 5
    while satz not in (t := re.sub(r"\s+", " ", pg.inner_text("body"))) and time.monotonic() < ende:
        time.sleep(0.05)
    assert satz in t
    pg.close()
