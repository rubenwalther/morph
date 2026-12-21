"""Gemeinsam für alle Tests: Die Sprache von texte.T ist ein Schalter des Prozesses. haupt() setzt sie aus einstellungen.toml
(öffentlich "en"); damit kein Test sie an den nächsten weitergibt, gilt vor und nach jedem Test wieder Deutsch wie beim Import."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dirigent import einrichten, texte  # noqa: E402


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


def pytest_configure(config):
    config.addinivalue_line("markers", "echte_pruefung: ohne die Attrappen aus einrichten_ohne_netz")
