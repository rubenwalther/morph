"""Was Windows anders macht als Linux und als die Attrappen: Dateien in alten Kodierungen, Dateien, die ein anderes Programm gerade offen hält."""
import json
import os
import types

import pytest

from dirigent import ordner, uia, zettel
from dirigent.gelernt import Wiederholt
from dirigent.unterlagen import Unterlagen


@pytest.mark.parametrize("roh, text", [
    ("Grüsse für Zoë, 5 €".encode("cp1252"), "Grüsse für Zoë, 5 €"),  # ein alter Editor
    ("Grüsse für Zoë, 5 €\r\n".encode("utf-16"), "Grüsse für Zoë, 5 €\r\n"),  # "Get-Content x > y.txt" in Windows PowerShell 5.1
    ("Grüsse".encode("utf-8-sig"), "Grüsse"), ("Grüsse für Zoë, 5 €".encode(), "Grüsse für Zoë, 5 €"),
    ("Zoë €".encode()[:-1], "Zoë "), (b"", "")])  # beim Lesen mitten im letzten Zeichen abgeschnitten: der Rest bleibt richtig
def test_textdateien_wie_windows_sie_schreibt(tmp_path, roh, text):
    assert ordner.als_text(roh) == text
    datei = tmp_path / "notiz.txt"
    datei.write_bytes(roh)
    assert "".join(ordner.lies(datei)).strip() == text.strip()


def _haelt_offen(monkeypatch):
    """Ein Virenscanner oder eine Sicherung hat die Datei offen: Überschreiben geht, Ersetzen nicht."""
    def nein(von, nach): raise PermissionError(13, "Der Prozess kann nicht auf die Datei zugreifen", str(nach))
    monkeypatch.setattr(os, "replace", nein)


def test_was_er_sich_merkt_bleibt_auch_wenn_windows_die_datei_festhaelt(tmp_path, monkeypatch):
    """Sonst wäre "Setz Milch auf den Einkaufszettel" nach dem nächsten Start still wieder weg."""
    z = zettel.Merkzettel(tmp_path / "merkzettel.json", lambda b: None)
    u, g = Unterlagen(tmp_path / "unterlagen.json"), Wiederholt(tmp_path / "gelernt.json")
    z.setze("einkauf", eintraege=["Brot"])
    _haelt_offen(monkeypatch)
    z.setze("einkauf", dazu=["Milch"])
    u.merke("Numerik", tmp_path)
    g.alle.append({"worte": ["a"], "folge": ["b"]})
    g._sichere()
    neu = zettel.Merkzettel(tmp_path / "merkzettel.json", lambda b: None)
    assert [e["text"] for e in neu.zettel["einkauf"]["eintraege"]] == ["Brot", "Milch"]
    assert Unterlagen(tmp_path / "unterlagen.json").alle and json.loads((tmp_path / "gelernt.json").read_text(encoding="utf-8")) == g.alle
    assert not list(tmp_path.glob("*.neu"))


def test_beim_fensterwechsel_gibt_es_einen_augenblick_lang_kein_vorderes_fenster(monkeypatch):
    """Geht ein Dialog zu, nennt Windows kurz gar keines. Eine Folge hielt dann an: "Ein anderes Fenster ist dazwischengekommen", und "Öffne ..." hielt es für das neue Fenster."""
    antworten = [None, None, None]
    monkeypatch.setattr(uia.w, "user32", types.SimpleNamespace(GetForegroundWindow=lambda: antworten.pop(0) if antworten else 7), raising=False)
    monkeypatch.setattr(uia, "_pid", lambda h: 70 if h else 0)
    monkeypatch.setattr(uia, "_auto", lambda: types.SimpleNamespace(GetFocusedControl=lambda: None))
    monkeypatch.setattr(uia.w, "prozess_von", lambda h: "winword.exe" if h == 7 else "")
    monkeypatch.setattr(uia.w, "titel_von", lambda h: "Bericht - Word" if h == 7 else "")
    assert uia.lage_vorn().prozess == "winword.exe"
    antworten[:] = [None, None]
    assert uia.lage_fokus().prozess == "winword.exe"
    antworten[:] = [None] * 1000  # wirklich keines (Sperrbildschirm): Er wartet nicht ewig
    assert uia.lage_vorn().prozess == ""
