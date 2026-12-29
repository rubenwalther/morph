"""Fable als experimentelles Modell: nur der Nutzer schaltet es ein, es wartet immer auf ein Ja und rechnet mit seinem Preis."""
from types import SimpleNamespace as N

import pytest

from morph.app import app
from morph.common import costs, texts
from morph.language import understanding
from morph.tools.approval import OPUS
from morph.tools.tool_list import OWN_SCHEMAS


@pytest.mark.parametrize("satz", ["Nimm Fable", "Nimm Fabel", "Wechsel bitte auf Fable", "Use Fable", "Switch to Fable", "Use Fable please"])
def test_stimme_schaltet_auf_fable(satz):
    b = understanding.understand(satz)
    assert (b.kind, b.parts) == ("modell", ("fable",))


@pytest.mark.parametrize("satz", ["Nimm die Fabel vom Fuchs und lies sie", "Lies mir eine Fabel vor", "Such die Fabel vom Raben", "Stell mir die Fable vor", "Read me a fable"])
def test_eine_fabel_ist_kein_modell(satz):
    assert understanding.understand(satz).kind != "modell"


def test_claude_kann_fable_nicht_selbst_einschalten():
    assert "fable" not in OWN_SCHEMAS["einstellung"]["properties"]["wert"]["enum"]
    assert "fable" not in OPUS  # der Countdown gilt nur mit Opus: Fable wartet immer auf ein Ja


def test_preis_und_menue():
    n = N(input_tokens=1_000_000, output_tokens=1_000_000, cache_read_input_tokens=0, cache_creation_input_tokens=0)
    assert costs.price("claude-fable-5-2", n) == 48 == 2 * costs.price(OPUS[0], n)
    werte = {"gehirn": {"weg": "api", "modell": "claude-fable-5-2"}}
    assert ", Fable," in app.status_text(werte, True) and app.checked_entries(werte)["Modell"] == "Fable (experimentell)"
    assert app.menu_text("Fable (experimentell)", "en") == "Fable (experimental)"
    assert "doppelt" in texts.T("modell.fable")
