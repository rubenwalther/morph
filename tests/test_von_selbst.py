"""Mehr von selbst (vonselbst.py): Der Schalter ändert nur, was Claude mit dem Auftrag liest. Privat an, öffentlich aus, und aus heisst: kein Wort davon."""
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import einstellungen, konfig  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401


def test_bei_ihm_an_oeffentlich_aus():
    assert not konfig.versuch_auf_wunsch({}, "von_selbst") and not konfig.versuch_auf_wunsch({"versuche": {"von_selbst": "ja"}}, "von_selbst") and einstellungen.NACH_ID["versuche.von_selbst"].vorgabe is False


def test_der_schalter_gilt_ab_dem_naechsten_auftrag_und_aus_kostet_nichts(bau, monkeypatch):  # noqa: F811
    d = bau()
    d.k.werte.setdefault("versuche", {})["von_selbst"] = False
    monkeypatch.delitem(sys.modules, "dirigent.vonselbst", raising=False)
    d.von_selbst_stellen()
    assert "Schritt weiter" not in d.werkzeuge.wissen_text() and "dirigent.vonselbst" not in sys.modules
    einstellungen.setze(d, "versuche.von_selbst", True)
    text = d.werkzeuge.wissen_text()
    assert "abspielen" not in text and "es läuft" in text and "Vollbild" not in text and len(text) < 1000
    assert all(w in text for w in ("senden", "bestellen", "löschen", "installieren", "anmelden", "«nur»"))
    sagen(d, "Mach etwas Ungewöhnliches mit dem dritten Fenster")
    assert d.claude.auftraege
    einstellungen.setze(d, "versuche.von_selbst", False)
    assert d.werkzeuge.vonselbst is None and "Schritt weiter" not in d.werkzeuge.wissen_text()
