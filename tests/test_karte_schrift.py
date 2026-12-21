"""Entwurfskarte: normale Schrift für Texte, feste Breite für Befehle und Code, Tastennamen im Hinweis hervorgehoben."""
import queue
import threading

import pytest

import attrappen as at
from dirigent import freigabe, konfig, texte
from dirigent.protokoll import Protokoll


@pytest.mark.parametrize("aktion,ziel,soll", [
    ("Mail senden", "an dana@example.com", False), ("Tippen", "chrome.exe · Posteingang", False), ("Tippen", "", False),
    ("Tippen und Enter", "WindowsTerminal.exe · PowerShell", True), ("Tippen", "Code.exe · main.py", True),
    ("Tippen in «Terminal 1» und Enter", "chrome.exe · Codespace", True)])
def test_feste_schrift_nur_fuer_befehle_und_code(aktion, ziel, soll):
    assert freigabe.feste_schrift(aktion, ziel) is soll


@pytest.mark.parametrize("sprache,taste", [("de", "rechte Umschalttaste"), ("en", "right Shift key")])
def test_karte_nennt_die_tasten_zum_hervorheben(sprache, taste):
    texte.setze(sprache)
    b = at.Buehne()
    f = freigabe.Freigabe(b, at.Mund(), queue.Queue(), lambda: False, threading.Event(), 1, 0, Protokoll(None),
                          tastenname=lambda: texte.tastenname("rshift"))
    f.saetze.put(("nein", False, 0.0))
    f.frage("Mail", "an Dana", "Hallo")
    f.countdown("Tippen", "cmd.exe · Konsole", "dir", sekunden=1)
    karten = [p for p in b.post if p.get("art") == "karte"]
    assert karten[0]["tasten"][0] == taste and taste in karten[0]["hinweis"] and "Escape" in karten[0]["tasten"]
    assert [k["fest"] for k in karten] == [False, True]


def test_hinweis_kommt_nur_als_text_auf_die_seite():
    web = konfig.WURZEL / "dirigent" / "web"
    js, css = ((web / n).read_text(encoding="utf-8") for n in ("buehne.js", "buehne.css"))
    assert "innerHTML" not in js and "betont($('kh'), d.hinweis, d.tasten)" in js
    assert "var(--sans)" in css[css.index("#karte pre{"):css.index("}", css.index("#karte pre{"))]
    assert "var(--mono)" in css[css.index("#karte pre.fest{"):css.index("}", css.index("#karte pre.fest{"))]
