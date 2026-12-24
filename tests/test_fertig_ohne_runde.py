"""Steht fest, dass es geklappt hat, fragt niemand Claude nochmals nur für ein OK (Protokoll vom 23.12.: 0.7 bis 2.1 s je Auftrag)."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import hirn, konfig  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import EIGENE_NAMEN, Werkzeuge  # noqa: E402

from test_abo_tempo import antwortet, beginne, ruft  # noqa: E402
from test_voraus import bau, ereignisse, fertig  # noqa: E402,F401

SPOTIFY = {"titel": "chrome", "platz": "maximiert", "fertig": True}


def test_fenster_vorn_ist_das_ende(bau):  # noqa: F811
    h, w, p = bau()
    w.haende.offen = [N(prozess="chrome.exe", titel="Graz - Google Chrome")]
    c, f, aus = beginne(h, "Hol Chrome nach vorn und mach es ganz gross")
    [r] = antwortet(c, "fenster")
    assert not ruft(c, r, "fenster", **SPOTIFY)["isError"]
    e = fertig(f, aus)
    assert (e.art, e.text, e.runden) == ("fertig", "OK", 1) and ereignisse(p, "tempo")[0]["eigenes_ende"] is True


def test_mehrere_in_einer_antwort_enden_erst_mit_dem_letzten(bau):  # noqa: F811
    h, w, p = bau()
    w.haende.offen = [N(prozess="chrome.exe", titel="Graz - Google Chrome")]
    c, f, aus = beginne(h, "Öffne den Rechner und leg Chrome links hin")
    a, b = antwortet(c, "oeffne", "fenster")
    h.dienst.rufe("oeffne", {"name": "Rechner"}, c.p.kennung, a)
    f.join(0.1)
    assert f.is_alive()
    ruft(c, b, "fenster", **SPOTIFY)
    assert fertig(f, aus).text == "OK"


@pytest.mark.parametrize("fall", ["ohne_fertig", "nicht_gefunden", "zuruf", "klick_davor", "falsches_vorn", "langer_auftrag"])
def test_im_zweifel_sieht_claude_selbst_nach(bau, fall):  # noqa: F811
    h, w, p = bau()
    w.haende.offen = [N(prozess="chrome.exe", titel="Graz - Google Chrome")]
    c, f, aus = beginne(h, "Hol Chrome nach vorn")
    if fall == "zuruf":
        w.zurufe = lambda: ["Nein, das andere"]
    if fall == "langer_auftrag":
        w.dauer = N(laeuft=True, nimmt_stand=True)
    if fall == "falsches_vorn":  # eine Meldung schob sich vor den Rechner
        oeffne = w.haende.oeffne
        w.haende.oeffne = lambda n: (oeffne(n), setattr(w.haende, "vorn", Lage("update.exe", "Neue Version verfügbar")))[0]
        [r] = antwortet(c, "oeffne")
        h.dienst.rufe("oeffne", {"name": "Rechner", "fertig": True}, c.p.kennung, r)
    elif fall == "klick_davor":
        a, r = antwortet(c, "left_click", "fenster")
        ruft(c, a, "left_click", coordinate=[10, 10])
        ruft(c, r, "fenster", **SPOTIFY)
    else:
        [r] = antwortet(c, "fenster")
        ruft(c, r, "fenster", **{**SPOTIFY, **({"fertig": False} if fall == "ohne_fertig" else {"titel": "gibtsnicht"} if fall == "nicht_gefunden" else {})})
    f.join(0.2)
    assert f.is_alive() and not aus
    c.fertig("Jetzt aber.")
    assert fertig(f, aus).text == "Jetzt aber."


def werkzeuge():
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def test_eine_seite_die_nicht_kommt_ist_nicht_fertig():
    w = werkzeuge()
    t = [0.0]
    w.uhr, w.schlafe = lambda: t[0], lambda s: t.__setitem__(0, t[0] + max(s, 0.01))
    w.haende.vorn = Lage("chrome.exe", "Neuer Tab")
    w.runde([at.ruf("webseite", url="https://de.wikipedia.org/wiki/Graz", fertig=True)])
    assert not w.steht
    w.haende.vorn = Lage("chrome.exe", "Graz – Wikipedia - Google Chrome")
    w.runde([at.ruf("webseite", url="https://de.wikipedia.org/wiki/Graz", fertig=True)])
    assert w.steht
    w.runde([at.ruf("left_click", True, coordinate=[10, 10])])
    assert not w.steht  # gilt nur für den letzten Aufruf


def test_auf_dem_api_weg_ebenso():
    w, K = werkzeuge(), konfig.lies()
    w.haende.offen = [N(prozess="chrome.exe", titel="Graz - Google Chrome")]
    klient = at.Klient(at.antwort(at.ruf("fenster", **SPOTIFY)))  # eine zweite Antwort gibt es nicht
    buch = N(auftrag=0.0, neuer_auftrag=lambda: None, pruefen=lambda: None, buchen=lambda u: None)
    e = hirn.Hirn(klient, w, K, buch, Protokoll(None)).auftrag("Hol Chrome nach vorn")
    assert (e.art, e.text, e.runden) == ("fertig", "OK", 1)


def test_auf_dem_api_weg_zaehlt_jeder_aufruf():
    w, buch = werkzeuge(), N(auftrag=0.0, neuer_auftrag=lambda: None, pruefen=lambda: None, buchen=lambda u: None)
    w.haende.offen = [N(prozess="chrome.exe", titel="Graz - Google Chrome")]
    oeffne = w.haende.oeffne
    w.haende.oeffne = lambda n: (oeffne(n), setattr(w.haende, "vorn", Lage("update.exe", "Neue Version verfügbar")))[0]
    klient = at.Klient(at.antwort(N(type="tool_use", id="tu_a", name="oeffne", input={"name": "Rechner"}), at.ruf("fenster", **SPOTIFY)), at.antwort(at.text("Eine Meldung liegt davor.")))
    e = hirn.Hirn(klient, w, konfig.lies(), buch, Protokoll(None)).auftrag("Öffne den Rechner und leg Chrome links hin")
    assert e.text == "Eine Meldung liegt davor."


@pytest.mark.parametrize("name", ["oeffne", "webseite", "fenster"])
def test_claude_weiss_davon(name):
    assert "fertig" in EIGENE_NAMEN[name]["properties"] and "fertig" not in EIGENE_NAMEN[name]["required"]
