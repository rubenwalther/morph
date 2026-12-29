"""Gewohnheiten, Korrekturen, und dass er von selbst dranbleibt, wenn der Nutzer es so sagt."""
import json

import pytest

import attrappen as at
from morph.common import configuration
from morph.tasks.habits import MAX_HABITS, Habits, is_correction, log_correction
from morph.brain.api_brain import TaskResult
from morph.language.understanding import only_with_key, understand, wants_to_keep_going
from test_kern import bau
from test_persistent import _d


@pytest.mark.parametrize("satz, teile", [
    ("Ab jetzt immer: antworte kurz", ("dazu", "antworte kurz")), ("From now on always answer in English", ("dazu", "answer in English")), ("Welche Gewohnheiten hast du?", ("liste", "")),
    ("Vergiss die Gewohnheit 2", ("weg", "2")), ("Vergiss alle Gewohnheiten", ("weg", "alle"))])
def test_befehle(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("gewohnheit", teile) and only_with_key(b, False) == ("" if teile[0] == "liste" else "immer")


def test_andere_befehle_bleiben():
    assert understand("Ab jetzt gründlich denken").kind == "denken" and understand("Hör ab jetzt immer zu").kind == "ohr" and understand("Merk dir Milch").kind == "frei"


def test_merken_und_vergessen(tmp_path):
    p = tmp_path / "g.json"
    g = Habits(p)
    assert g.add("Antworte kurz") and g.add("antworte KURZ") and g.add("Dateien nach Downloads") and g.entries == ["Antworte kurz", "Dateien nach Downloads"]
    assert "Dateien nach Downloads" in Habits(p).text() and "Pförtner" in g.text()
    assert g.remove("Nummer 1") == "Antworte kurz" and g.remove("downloads") == "Dateien nach Downloads" and g.remove("7") is None and g.text() == ""
    for i in range(MAX_HABITS):
        g.add(f"g{i}")
    assert not g.add("zu viel") and g.remove("g") is None and g.remove("alle")
    p.write_text("{kaputt", encoding="utf-8")
    assert Habits(p).entries == [] and (tmp_path / "g.kaputt").exists()  # aufgehoben statt überschrieben


def test_claude_bekommt_sie_mit():
    w = bau()
    w.features.habits = Habits(None)
    w.features.habits.add("Antworte kurz")
    assert "- Antworte kurz" in w.knowledge_text()


@pytest.mark.parametrize("satz, ja", [("Das war falsch, ich meinte den anderen Ordner", True), ("Nein, ich meinte Chrome", True), ("That's not what I meant", True), ("Öffne Chrome", False), ("Ich wollte nur Danke sagen", False)])
def test_korrektur_erkennen(satz, ja):
    assert is_correction(satz) is ja


def test_korrektur_wird_notiert(tmp_path):
    p = tmp_path / "k.jsonl"
    log_correction(p, "öffne den Ordner", "Offen.", ["oeffne(name: Ordner)"], "nein, den anderen")
    assert json.loads(p.read_text(encoding="utf-8"))["gemeint"] == "nein, den anderen"


@pytest.mark.parametrize("satz", ["Mach so lange, bis du es gefunden hast", "Such mir das Dokument, bis du es findest", "Probier es so lange, bis es klappt", "Such die Rechnung und gib nicht auf",
                                  "Finde das Bild, egal wie lange es dauert", "Keep trying until it works", "Find the file and don't stop until you have it", "Räum den Ordner auf, bis alles fertig ist"])
def test_will_dranbleiben(satz):
    assert wants_to_keep_going(satz)


@pytest.mark.parametrize("satz", ["Warte, bis der Download fertig ist", "Sag mir Bescheid, bis wann das fertig sein muss", "Wie lange dauert es bis Zürich?", "Schreib Anna, dass ich bis morgen fertig bin",
                                  "Schreib: Ich warte so lange, bis du kommst", "Spiel Musik bis zehn Uhr", "Verschieb das Treffen bis Freitag"])
def test_will_nicht_dranbleiben(satz):
    assert not wants_to_keep_going(satz)


def _los(d, satz, taste):
    d._start_stopwatch = d._show_stopwatch = d._stopwatch_result = lambda *a: None
    d._with_key_now = taste
    d.run_task(satz)
    d.work.join(5)


def test_ein_auftrag_bleibt_von_selbst_dran_und_danach_ist_es_wieder_aus():
    d, gesehen = _d([TaskResult("fertig", "Nicht gefunden."), TaskResult("fertig", "Da ist es.")], an=False)
    _los(d, "Such die Rechnung, bis du sie findest", True)
    assert len(gesehen) == 2 and "dass Sie dranbleiben" in gesehen[0] and "PERSISTENT" not in str(gesehen) and not d.is_persistent() and not configuration.is_persistent(d.config)
    d, gesehen = _d([TaskResult("fertig", "Nicht gefunden.")], an=False)
    _los(d, "Such die Rechnung, bis du sie findest", False)  # über das Weckwort könnte es auch ein Video gesagt haben
    assert len(gesehen) == 1 and at
