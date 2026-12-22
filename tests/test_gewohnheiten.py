"""Gewohnheiten, Korrekturen, und dass er von selbst dranbleibt, wenn der Nutzer es so sagt."""
import json

import pytest

import attrappen as at
from dirigent import konfig
from dirigent.gewohnheiten import MAX, Gewohnheiten, ist_korrektur, merke_korrektur
from dirigent.hirn import Ergebnis
from dirigent.weiche import nur_mit_taste, verstehe, will_dranbleiben
from test_kern import bau
from test_persistent import _d


@pytest.mark.parametrize("satz, teile", [
    ("Ab jetzt immer: antworte kurz", ("dazu", "antworte kurz")), ("From now on always answer in English", ("dazu", "answer in English")), ("Welche Gewohnheiten hast du?", ("liste", "")),
    ("Vergiss die Gewohnheit 2", ("weg", "2")), ("Vergiss alle Gewohnheiten", ("weg", "alle"))])
def test_befehle(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("gewohnheit", teile) and nur_mit_taste(b, False) == ("" if teile[0] == "liste" else "immer")


def test_andere_befehle_bleiben():
    assert verstehe("Ab jetzt gründlich denken").art == "denken" and verstehe("Hör ab jetzt immer zu").art == "ohr" and verstehe("Merk dir Milch").art == "frei"


def test_merken_und_vergessen(tmp_path):
    p = tmp_path / "g.json"
    g = Gewohnheiten(p)
    assert g.dazu("Antworte kurz") and g.dazu("antworte KURZ") and g.dazu("Dateien nach Downloads") and g.alle == ["Antworte kurz", "Dateien nach Downloads"]
    assert "Dateien nach Downloads" in Gewohnheiten(p).text() and "Pförtner" in g.text()
    assert g.weg("Nummer 1") == "Antworte kurz" and g.weg("downloads") == "Dateien nach Downloads" and g.weg("7") is None and g.text() == ""
    for i in range(MAX):
        g.dazu(f"g{i}")
    assert not g.dazu("zu viel") and g.weg("g") is None and g.weg("alle")
    p.write_text("{kaputt", encoding="utf-8")
    assert Gewohnheiten(p).alle == [] and (tmp_path / "g.kaputt").exists()  # aufgehoben statt überschrieben


def test_claude_bekommt_sie_mit():
    w = bau()
    w.gewohnheiten = Gewohnheiten(None)
    w.gewohnheiten.dazu("Antworte kurz")
    assert "- Antworte kurz" in w.wissen_text()


@pytest.mark.parametrize("satz, ja", [("Das war falsch, ich meinte den anderen Ordner", True), ("Nein, ich meinte Chrome", True), ("That's not what I meant", True), ("Öffne Chrome", False), ("Ich wollte nur Danke sagen", False)])
def test_korrektur_erkennen(satz, ja):
    assert ist_korrektur(satz) is ja


def test_korrektur_wird_notiert(tmp_path):
    p = tmp_path / "k.jsonl"
    merke_korrektur(p, "öffne den Ordner", "Offen.", ["oeffne(name: Ordner)"], "nein, den anderen")
    assert json.loads(p.read_text(encoding="utf-8"))["gemeint"] == "nein, den anderen"


@pytest.mark.parametrize("satz", ["Mach so lange, bis du es gefunden hast", "Such mir das Dokument, bis du es findest", "Probier es so lange, bis es klappt", "Such die Rechnung und gib nicht auf",
                                  "Finde das Bild, egal wie lange es dauert", "Keep trying until it works", "Find the file and don't stop until you have it", "Räum den Ordner auf, bis alles fertig ist"])
def test_will_dranbleiben(satz):
    assert will_dranbleiben(satz)


@pytest.mark.parametrize("satz", ["Warte, bis der Download fertig ist", "Sag mir Bescheid, bis wann das fertig sein muss", "Wie lange dauert es bis Zürich?", "Schreib Anna, dass ich bis morgen fertig bin",
                                  "Schreib: Ich warte so lange, bis du kommst", "Spiel Musik bis zehn Uhr", "Verschieb das Treffen bis Freitag"])
def test_will_nicht_dranbleiben(satz):
    assert not will_dranbleiben(satz)


def _los(d, satz, taste):
    d._stoppuhr_los = d._stoppuhr_zeigen = d._stoppuhr_ergebnis = lambda *a: None
    d._mit_taste_jetzt = taste
    d.auftrag(satz)
    d.arbeit.join(5)


def test_ein_auftrag_bleibt_von_selbst_dran_und_danach_ist_es_wieder_aus():
    d, gesehen = _d([Ergebnis("fertig", "Nicht gefunden."), Ergebnis("fertig", "Da ist es.")], an=False)
    _los(d, "Such die Rechnung, bis du sie findest", True)
    assert len(gesehen) == 2 and "PERSISTENT-MODUS" in gesehen[0] and not d.persistent() and not konfig.persistent(d.k)
    assert [p["an"] for p in d.buehne.post if p.get("art") == "persistent"][-1] is False
    d, gesehen = _d([Ergebnis("fertig", "Nicht gefunden.")], an=False)
    _los(d, "Such die Rechnung, bis du sie findest", False)  # über das Weckwort könnte es auch ein Video gesagt haben
    assert len(gesehen) == 1 and at
