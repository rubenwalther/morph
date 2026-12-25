"""Gemeinsam für alle Tests: Die Sprache von texte.T ist ein Schalter des Prozesses. haupt() setzt sie aus einstellungen.toml
(öffentlich "en"); damit kein Test sie an den nächsten weitergibt, gilt vor und nach jedem Test wieder Deutsch wie beim Import."""
import sys
from pathlib import Path

import pytest
import schranke

schranke.gilt()  # unter Windows: Kein Test wirkt nach aussen. Vor dirigent, denn dort holt schon der Import die Funktionen von Windows
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dirigent import einrichten, kennenlernen, konfig, namen, texte  # noqa: E402


@pytest.fixture(autouse=True)
def sprache_zuruecksetzen():
    texte.setze("de")
    yield
    texte.setze("de")


@pytest.fixture(autouse=True)
def einrichten_ohne_netz(monkeypatch, request):
    """Das Einrichten fragt sonst wirklich nach: Anthropic (Schlüssel), claude --version, Ollama auf diesem PC. In den Tests gilt
    alles als in Ordnung; wer den Fehlerfall prüft, setzt die Funktion selbst (echt: Marke echte_pruefung)."""
    if request.node.get_closest_marker("echte_pruefung"):
        return
    monkeypatch.setattr(einrichten, "pruefe_schluessel", lambda wert: "")
    monkeypatch.setattr(einrichten, "claude_antwortet", lambda befehl: True)
    monkeypatch.setattr(einrichten, "ollama_stand", lambda modell, url="": "")


@pytest.fixture(autouse=True)
def ohne_eigenen_namen(monkeypatch, request):
    """Name und Anrede sind wie die Sprache ein Schalter des Prozesses. Und in den Tests lernt er niemanden von selbst kennen (sonst redete er überall dazwischen);
    wer das prüft, setzt die Marke kennenlernen."""
    texte.setze_person()
    if not request.node.get_closest_marker("kennenlernen"):
        monkeypatch.setattr(kennenlernen.Kennenlernen, "beim_start", lambda self: False)
        monkeypatch.setattr(kennenlernen.Kennenlernen, "nach_bereit", lambda self: None)
    yield
    texte.setze_person()
    namen.anwenden({})




def pytest_configure(config):
    config.addinivalue_line("markers", "kennenlernen: mit dem Gespräch beim ersten Start")
    config.addinivalue_line("markers", "echte_pruefung: ohne die Attrappen aus einrichten_ohne_netz")


@pytest.fixture(autouse=True)
def werkzeug_austausch_aus():
    """Das Werkzeug `austausch` (Experiment) ist auch ein Schalter des Prozesses: Wer den ganzen Dirigenten baut, schaltet es an. Kein Test gibt das weiter. Ebenso `stellen` in `zeige`."""
    yield
    if (w := sys.modules.get("dirigent.werkzeuge")) is not None and "austausch" in w.EIGENE_NAMEN:
        w.austausch_schalten(False)
    if w is not None and "stellen" in w.EIGENE_NAMEN["zeige"]["properties"]:
        w.zeigen_schalten(False)
