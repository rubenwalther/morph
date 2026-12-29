"""Mehr von selbst (one_step_further.py): Der Schalter ändert nur, was Claude mit dem Auftrag liest. Privat an, öffentlich aus, und aus heisst: kein Wort davon."""
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.common import settings_catalog, configuration  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401


def test_bei_ihm_an_oeffentlich_aus():
    assert not configuration.experiment_on_request({}, "von_selbst") and not configuration.experiment_on_request({"versuche": {"von_selbst": "ja"}}, "von_selbst") and settings_catalog.SETTINGS_BY_ID["versuche.von_selbst"].default is False


def test_der_schalter_gilt_ab_dem_naechsten_auftrag_und_aus_kostet_nichts(bau, monkeypatch):  # noqa: F811
    d = bau()
    d.config.values.setdefault("versuche", {})["von_selbst"] = False
    monkeypatch.delitem(sys.modules, "morph.language.one_step_further", raising=False)
    d.set_up_one_step_further()
    assert "Schritt weiter" not in d.tools.knowledge_text() and "morph.language.one_step_further" not in sys.modules
    settings_catalog.change(d, "versuche.von_selbst", True)
    text = d.tools.knowledge_text()
    assert "abspielen" not in text and "es läuft" in text and "Vollbild" not in text and len(text) < 1000
    assert all(w in text for w in ("senden", "bestellen", "löschen", "installieren", "anmelden", "«nur»"))
    sagen(d, "Mach etwas Ungewöhnliches mit dem dritten Fenster")
    assert d.claude.auftraege
    settings_catalog.change(d, "versuche.von_selbst", False)
    assert d.tools.features.one_step_further is None and "Schritt weiter" not in d.tools.knowledge_text()
