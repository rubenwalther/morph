"""Steht fest, dass es geklappt hat, fragt niemand Claude nochmals nur für ein OK (Protokoll vom 23.12.: 0.7 bis 2.1 s je Auftrag)."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import api_brain  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.tool_list import OWN_SCHEMAS  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

from test_abo_tempo import antwortet, beginne, ruft  # noqa: E402
from test_voraus import bau, ereignisse, fertig  # noqa: E402,F401

SPOTIFY = {"titel": "chrome", "platz": "maximiert", "fertig": True}


def test_fenster_vorn_ist_das_ende(bau):  # noqa: F811
    h, w, p = bau()
    w.hands.open = [N(process="chrome.exe", title="Graz - Google Chrome")]
    c, f, aus = beginne(h, "Hol Chrome nach vorn und mach es ganz gross")
    [r] = antwortet(c, "fenster")
    assert not ruft(c, r, "fenster", **SPOTIFY)["isError"]
    e = fertig(f, aus)
    assert (e.kind, e.text, e.rounds) == ("fertig", "OK", 1) and ereignisse(p, "tempo")[0]["eigenes_ende"] is True


def test_mehrere_in_einer_antwort_enden_erst_mit_dem_letzten(bau):  # noqa: F811
    h, w, p = bau()
    w.hands.open = [N(process="chrome.exe", title="Graz - Google Chrome")]
    c, f, aus = beginne(h, "Öffne den Rechner und leg Chrome links hin")
    a, b = antwortet(c, "oeffne", "fenster")
    h.service.call("oeffne", {"name": "Rechner"}, c.p.run_id, a)
    f.join(0.1)
    assert f.is_alive()
    ruft(c, b, "fenster", **SPOTIFY)
    assert fertig(f, aus).text == "OK"


@pytest.mark.parametrize("fall", ["ohne_fertig", "nicht_gefunden", "zuruf", "klick_davor", "falsches_vorn", "langer_auftrag"])
def test_im_zweifel_sieht_claude_selbst_nach(bau, fall):  # noqa: F811
    h, w, p = bau()
    w.hands.open = [N(process="chrome.exe", title="Graz - Google Chrome")]
    c, f, aus = beginne(h, "Hol Chrome nach vorn")
    if fall == "zuruf":
        w.user.interjections = lambda: ["Nein, das andere"]
    if fall == "langer_auftrag":
        w.features.long_task = N(is_running=True, takes_progress=True)
    if fall == "falsches_vorn":  # eine Meldung schob sich vor den Rechner
        oeffne = w.hands.launch
        w.hands.launch = lambda n: (oeffne(n), setattr(w.hands, "vorn", Target("update.exe", "Neue Version verfügbar")))[0]
        [r] = antwortet(c, "oeffne")
        h.service.call("oeffne", {"name": "Rechner", "fertig": True}, c.p.run_id, r)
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
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), configuration.read().rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def test_eine_seite_die_nicht_kommt_ist_nicht_fertig():
    w = werkzeuge()
    t = [0.0]
    w.clock, w.sleep = lambda: t[0], lambda s: t.__setitem__(0, t[0] + max(s, 0.01))
    w.hands.vorn = Target("chrome.exe", "Neuer Tab")
    w.run_round([at.ruf("webseite", url="https://de.wikipedia.org/wiki/Graz", fertig=True)])
    assert not w.succeeded
    w.hands.vorn = Target("chrome.exe", "Graz – Wikipedia - Google Chrome")
    w.run_round([at.ruf("webseite", url="https://de.wikipedia.org/wiki/Graz", fertig=True)])
    assert w.succeeded
    w.run_round([at.ruf("left_click", True, coordinate=[10, 10])])
    assert not w.succeeded  # gilt nur für den letzten Aufruf


def test_auf_dem_api_weg_ebenso():
    w, K = werkzeuge(), configuration.read()
    w.hands.open = [N(process="chrome.exe", title="Graz - Google Chrome")]
    klient = at.Klient(at.antwort(at.ruf("fenster", **SPOTIFY)))  # eine zweite Antwort gibt es nicht
    buch = N(task_total=0.0, new_task=lambda: None, check_limits=lambda: None, add=lambda u: None)
    e = api_brain.ApiBrain(klient, w, K, buch, EventLog(None)).run_task("Hol Chrome nach vorn")
    assert (e.kind, e.text, e.rounds) == ("fertig", "OK", 1)


def test_auf_dem_api_weg_zaehlt_jeder_aufruf():
    w, buch = werkzeuge(), N(task_total=0.0, new_task=lambda: None, check_limits=lambda: None, add=lambda u: None)
    w.hands.open = [N(process="chrome.exe", title="Graz - Google Chrome")]
    oeffne = w.hands.launch
    w.hands.launch = lambda n: (oeffne(n), setattr(w.hands, "vorn", Target("update.exe", "Neue Version verfügbar")))[0]
    klient = at.Klient(at.antwort(N(type="tool_use", id="tu_a", name="oeffne", input={"name": "Rechner"}), at.ruf("fenster", **SPOTIFY)), at.antwort(at.text("Eine Meldung liegt davor.")))
    e = api_brain.ApiBrain(klient, w, configuration.read(), buch, EventLog(None)).run_task("Öffne den Rechner und leg Chrome links hin")
    assert e.text == "Eine Meldung liegt davor."


@pytest.mark.parametrize("name", ["oeffne", "webseite", "fenster"])
def test_claude_weiss_davon(name):
    assert "fertig" in OWN_SCHEMAS[name]["properties"] and "fertig" not in OWN_SCHEMAS[name]["required"]
