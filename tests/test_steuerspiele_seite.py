"""Dieselben Spiele in einem wirklichen Chromium (steuerspiele.py): Steuern, Neustart mit dem Knopf der Seite, Treffen, Abtippen, Paare. Die Schwellen sind niedrig, damit ein voller Rechner nichts rot macht."""
import shutil

import pytest

pytest.importorskip("playwright.sync_api")
if shutil.which("Xvfb") is None:
    pytest.skip("Xvfb fehlt", allow_module_level=True)

import steuerspiele as sp
import steuerwelt as st
from morph.reflex import reflex_patterns as M


@pytest.fixture(scope="module")
def schirm():
    s = sp.Schirm(nr=93)
    yield s
    s.zu()


@pytest.mark.parametrize("name, mindestens", [("sammeln", 5), ("steigen", 3), ("ausweichen", 8)])
def test_steuern_in_einer_zeile(schirm, name, mindestens):
    for _ in range(2):  # auf einem vollen Rechner geht eine Partie auch einmal gleich verloren
        v, stand, einer = sp.lauf(schirm, name, st.JETZT[name], 14.0, mehr=(sp.STAND,))
        if stand["beste"] >= mindestens:
            break
    assert stand["beste"] >= mindestens and v.was_read and not einer.held_keys, (stand, v.text, v.learned_about)  # den Stand las er selbst


def test_nach_dem_verlieren_drueckt_er_den_knopf_der_seite(schirm):
    schirm.seite.evaluate("() => { window.dreist = setInterval(() => { if (!window.stand.aus && performance.now() - window.stand.seit > 4000) window.verliere(); }, 100); }")
    try:
        v, stand, einer = sp.lauf(schirm, "ausweichen", st.JETZT["ausweichen"], 20.0, mehr=(sp.STAND,))
    finally:
        schirm.seite.evaluate("() => clearInterval(window.dreist)")
    assert len(stand["partien"]) >= 2 and len(v.games) >= 3 and v.ending == "zeit", (stand, v.games, v.text)


def test_treffen_abtippen_und_paare(schirm):
    v, stand, _ = sp.lauf(schirm, "scheiben", M.HIT, 8.0)
    assert stand["punkte"] >= 25 and stand["daneben"] <= 0.3 * stand["punkte"], stand
    v, stand, _ = sp.lauf(schirm, "woerter", M.TYPE, 8.0, mehr=(sp.WORT,))
    assert stand["punkte"] >= 8 and stand["daneben"] <= 4 and v.points >= stand["punkte"] - 2, stand
    v, stand, _ = sp.lauf(schirm, "paare", M.REMEMBER, 60.0, mehr=(sp.KARTEN,))
    assert stand["beste"] == 8 and stand["daneben"] <= 2 and stand["zuege"] <= 32, stand
