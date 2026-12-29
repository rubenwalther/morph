"""Gemeinsam für alle Tests: Die Sprache von texts.T ist ein Schalter des Prozesses. haupt() setzt sie aus einstellungen.toml
(öffentlich "en"); damit kein Test sie an den nächsten weitergibt, gilt vor und nach jedem Test wieder Deutsch wie beim Import."""
import sys
from pathlib import Path

import pytest
import schranke

schranke.gilt()  # unter Windows: Kein Test wirkt nach aussen. Vor dirigent, denn dort holt schon der Import die Funktionen von Windows
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.app import installation, first_try, introduction  # noqa: E402
from morph.common import configuration, naming, texts  # noqa: E402


@pytest.fixture(autouse=True)
def sprache_zuruecksetzen():
    texts.set_language("de")
    yield
    texts.set_language("de")


@pytest.fixture(autouse=True)
def einrichten_ohne_netz(monkeypatch, request):
    """Das Einrichten fragt sonst wirklich nach: Anthropic (Schlüssel), claude --version, Ollama auf diesem PC. In den Tests gilt
    alles als in Ordnung; wer den Fehlerfall prüft, setzt die Funktion selbst (echt: Marke echte_pruefung)."""
    if request.node.get_closest_marker("echte_pruefung"):
        return
    monkeypatch.setattr(installation, "check_key", lambda wert: "")
    monkeypatch.setattr(installation, "claude_starts", lambda befehl: True)
    monkeypatch.setattr(installation, "ollama_status", lambda modell, url="": "")


@pytest.fixture(autouse=True)
def ohne_eigenen_namen(monkeypatch, request):
    """Name und Anrede sind wie die Sprache ein Schalter des Prozesses. Und in den Tests lernt er niemanden von selbst kennen (sonst redete er überall dazwischen);
    wer das prüft, setzt die Marke kennenlernen."""
    texts.set_person()
    if not request.node.get_closest_marker("kennenlernen"):
        monkeypatch.setattr(introduction.Introduction, "at_startup", lambda self: False)
        monkeypatch.setattr(introduction.Introduction, "offer_when_ready", lambda self: None)
    if not request.node.get_closest_marker("erstprobe"):
        monkeypatch.setattr(first_try.FirstTry, "at_startup", lambda self: False)
    yield
    texts.set_person()
    naming.apply({})




def pytest_configure(config):
    config.addinivalue_line("markers", "kennenlernen: mit dem Gespräch beim ersten Start")
    config.addinivalue_line("markers", "erstprobe: mit den drei Schritten beim ersten Start")
    config.addinivalue_line("markers", "schlank: mit dem, was bei neuen Nutzern zuerst aus ist")
    config.addinivalue_line("markers", "echte_pruefung: ohne die Attrappen aus einrichten_ohne_netz")


@pytest.fixture(autouse=True)
def werkzeug_austausch_aus():
    """Das Werkzeug `austausch` (Experiment) ist auch ein Schalter des Prozesses: Wer den ganzen Dirigenten baut, schaltet es an. Kein Test gibt das weiter. Ebenso `stellen` in `zeige`."""
    yield
    if (w := sys.modules.get("morph.tools.tool_list")) is not None and "austausch" in w.OWN_SCHEMAS:
        w.switch_building_together(False)
    if w is not None and "stellen" in w.OWN_SCHEMAS["zeige"]["properties"]:
        w.switch_pointing(False)
    if w is not None:  # und was experiments.py weglegt oder dazustellt
        for name in list(w.PUT_AWAY):
            w.switch_built_in(name, True)
        w.switch_tool({"name": "noch_aus"}, False)


@pytest.fixture(autouse=True)
def alles_eingeschaltet(monkeypatch, request):
    """In der öffentlichen Fassung ist in einstellungen.toml manches zuerst aus ([versuche] schlank). Geprüft wird überall mit allem; wer das andere prüft, setzt die Marke schlank."""
    if not request.node.get_closest_marker("schlank"):
        monkeypatch.setattr(configuration, "starts_lean", lambda k: False)
