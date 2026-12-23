"""Fable als experimentelles Modell: nur der Nutzer schaltet es ein, es wartet immer auf ein Ja und rechnet mit seinem Preis."""
from types import SimpleNamespace as N

import pytest

from dirigent import app, kosten, texte, weiche
from dirigent.werkzeuge import EIGENE_NAMEN, OPUS


@pytest.mark.parametrize("satz", ["Nimm Fable", "Nimm Fabel", "Wechsel bitte auf Fable", "Use Fable", "Switch to Fable", "Use Fable please"])
def test_stimme_schaltet_auf_fable(satz):
    b = weiche.verstehe(satz)
    assert (b.art, b.teile) == ("modell", ("fable",))


@pytest.mark.parametrize("satz", ["Nimm die Fabel vom Fuchs und lies sie", "Lies mir eine Fabel vor", "Such die Fabel vom Raben", "Stell mir die Fable vor", "Read me a fable"])
def test_eine_fabel_ist_kein_modell(satz):
    assert weiche.verstehe(satz).art != "modell"


def test_claude_kann_fable_nicht_selbst_einschalten():
    assert "fable" not in EIGENE_NAMEN["einstellung"]["properties"]["wert"]["enum"]
    assert "fable" not in OPUS  # der Countdown gilt nur mit Opus: Fable wartet immer auf ein Ja


def test_preis_und_menue():
    n = N(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert kosten.preis("claude-fable-5-2", n) == 48 == 2 * kosten.preis(OPUS[0], n)
    werte = {"gehirn": {"weg": "api", "modell": "claude-fable-5-2"}}
    assert ", Fable," in app.stand_text(werte, True) and app.aktive_eintraege(werte)["Modell"] == "Fable (experimentell)"
    assert app.menue_text("Fable (experimentell)", "en") == "Fable (experimental)"
    assert "doppelt" in texte.T("modell.fable")
