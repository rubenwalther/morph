"""Lehrer-Modus: Satz und Zeichnung gehören zusammen, die Tafel wird einmal geplant, Stopp gilt sofort."""
import threading
import time

import pytest

import attrappen as at
from morph.common import configuration
from morph.tools import toolbox
from morph.tools import errors
from morph.common.event_log import EventLog
from morph.tools.toolbox import Toolbox
from test_kern import hirn

A = {"form": "matrix", "name": "A", "text": "A =", "zeilen": [["1", "2"], ["3", "4"]]}
SCHRITTE = [{"satz": "Das ist unsere Matrix A.", "formen": [A]}, {"satz": "Wir nehmen die erste Zeile.", "hebe": [{"name": "A", "hervor": ["z1"]}]},
            {"satz": "Und rechnen mal fünf und sieben.", "formen": [{"form": "formel", "name": "r", "text": "1 · 5 + 2 · 7 = 19"}], "hebe": [{"name": "r"}]}]
FRAGE = "Was kommt unten rechts heraus?"


@pytest.fixture(autouse=True)
def ohne_warten(monkeypatch):
    monkeypatch.setattr(toolbox.Toolbox, "_speak_and_wait", lambda self, satz, m: (self.stage.send({"art": "sage", "text": satz}), self.voice.say(satz)))


def bau(mund=None):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), mund or at.Mund(), at.Freigabe(), configuration.read().rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def test_je_schritt_erst_zeichnen_dann_heben_dann_sprechen():
    w = bau()
    e = w.run_round([at.ruf("erklaere", titel="Zeile mal Spalte", schritte=SCHRITTE, frage=FRAGE)])[0]
    arten = [p["art"] for p in w.stage.post if p["art"] != "schritt"]
    assert "is_error" not in e and FRAGE in e["content"]
    assert arten == ["wischen", "unterricht", "wischen", "zeichne", "sage", "hebe", "sage", "zeichne", "hebe", "sage"]
    assert [(p["n"], p["fokus"]) for p in w.stage.post if p["art"] == "schritt"] == [(1, True), (2, True), (3, True), (4, False)]  # am Schluss ist alles wieder hell
    assert w.voice.said == [s["satz"] for s in SCHRITTE]
    erste, zweite = [p for p in w.stage.post if p["art"] == "zeichne"]
    t, m, r = erste["formen"][0], erste["formen"][1], zweite["formen"][0]
    assert (t["form"], t["text"], m["name"]) == ("tafel", "Zeile mal Spalte", "A") and erste["lektion"] and erste["bleibt"]
    assert t["x"] < r["x"] and r["x2"] < t["x2"] and r["y2"] < t["y2"]  # die Tafel ist von Anfang an gross genug für alles


def test_die_tafel_ueberlebt_die_antwort_des_nutzers_aber_nicht_die_naechste_erklaerung():
    w = bau()
    w.run_round([at.ruf("erklaere", schritte=SCHRITTE, frage=FRAGE)])
    w.new_task()
    assert w.stage.post[-1] == {"art": "unterricht", "an": False}  # der nächste Satz gehört wieder zur Figur
    w.wipe_passing()
    assert "matrix" in w.drawings_text() and "Inhalt 1 2; 3 4" in w.drawings_text()
    w.run_round([at.ruf("erklaere", schritte=SCHRITTE[:1], frage=FRAGE)])
    assert len([z for z in w.drawings if z[2]["form"] == "matrix"]) == 1


@pytest.mark.parametrize("schritte,frage", [
    ([], FRAGE), (SCHRITTE, " "), ([{"satz": " "}], FRAGE), ([{"satz": "a", "formen": [{"form": "matrix"}]}], FRAGE)])
def test_fehler_vor_dem_ersten_strich(schritte, frage):
    w = bau()
    e = w.run_round([at.ruf("erklaere", schritte=schritte, frage=frage)])[0]
    assert e["is_error"] and not any(p["art"] in ("zeichne", "sage") for p in w.stage.post) and w.voice.said == []


@pytest.mark.parametrize("hebe,bleibt", [
    ([{"name": "B"}], None), ([{"name": "A", "hervor": ["z3", "<b>", "z1"]}], [{"name": "A", "hervor": ["z1"]}]), ([{"name": "A", "hervor": ["z9"]}], [{"name": "A", "hervor": []}])])
def test_was_es_nicht_gibt_wird_nicht_gehoben_und_kostet_keine_runde(hebe, bleibt):
    w = bau()
    e = w.run_round([at.ruf("erklaere", schritte=[{"satz": "a", "formen": [A], "hebe": hebe}], frage=FRAGE)])[0]
    assert "is_error" not in e and [p["ziele"] for p in w.stage.post if p["art"] == "hebe"] == ([bleibt] if bleibt else [])


def test_wird_die_tafel_voll_blaettert_er_um_und_nimmt_mit_worauf_er_noch_zeigt():
    gross = {"form": "tabelle", "zeilen": [["Kopf"] * 4] * 9}
    schritte = [{"satz": f"Schritt {n}.", "formen": [{**gross, "name": f"T{n}"}]} for n in range(6)] + [{"satz": "Zurück zum Anfang.", "hebe": [{"name": "T0", "hervor": ["z1"]}]}]
    w = bau()
    e = w.run_round([at.ruf("erklaere", titel="Viel", schritte=schritte, frage=FRAGE)])[0]
    post = w.stage.post
    seiten = [i for i, p in enumerate(post) if p == {"art": "wischen", "nur": "lektion"}]
    assert "is_error" not in e and len(seiten) >= 2
    letzte = [f.get("name") for p in post[seiten[-1]:] if p["art"] == "zeichne" for f in p["formen"]]
    assert "T0" in letzte and post[-3]["art"] == "hebe"  # was auf einer früheren Tafel stand, kommt nochmals mit
    gezeigt = {f.get("name") for p in post if p["art"] == "zeichne" for f in p["formen"]}
    assert gezeigt >= {f"T{n}" for n in range(6)} and w.voice.said == [s["satz"] for s in schritte]


def test_im_unterricht_steht_die_grosse_tafel_in_der_mitte():
    w = bau()
    w.run_round([at.ruf("erklaere", schritte=SCHRITTE[:1], frage=FRAGE)])
    t = next(z[2] for z in w.drawings if z[2]["form"] == "tafel")
    v = bau()
    v.run_round([at.ruf("zeichne", formen=[A], bleiben=True)])
    n = next(z[2] for z in v.drawings if z[2]["form"] == "tafel")
    mitte = w.view.image_width / 2
    assert t["groesse"] == "gross" and abs((t["x"] + t["x2"]) / 2 - mitte) <= 1
    assert n["groesse"] in ("streifen", "notiz") and n["x"] > mitte and n["x2"] - n["x"] < (t["x2"] - t["x"]) / 2  # eine Notiz ist kleiner und steht am Rand


def test_ein_fehler_laesst_die_letzte_erklaerung_stehen():
    w = bau()
    w.run_round([at.ruf("erklaere", schritte=SCHRITTE, frage=FRAGE)])
    vorher, w.stage.post[:] = list(w.drawings), []
    e = w.run_round([at.ruf("erklaere", schritte=[{"satz": "a", "formen": [{"form": "kreis"}]}], frage=FRAGE)])[0]
    assert e["is_error"] and w.drawings == vorher and w.stage.post == []


def test_am_bildschirm_erklaeren_braucht_keine_tafel():
    w = bau()
    w.run_round([at.ruf("erklaere", schritte=[{"satz": "Hier.", "formen": [{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50}]}], frage=FRAGE)])
    assert [f["form"] for p in w.stage.post if p["art"] == "marken" for f in p["setze"]] == ["kreis"] and not any(p["art"] == "zeichne" for p in w.stage.post)


def test_ueber_die_api_schliesst_er_mit_der_frage(tmp_path):
    h = hirn(tmp_path, at.Klient(at.antwort(at.ruf("erklaere", schritte=SCHRITTE, frage=FRAGE))), bau())
    e = h.run_task("erkläre mir Matrixmultiplikation")
    assert (e.kind, e.text, e.rounds) == ("fertig", FRAGE, 1)


class Sprecher(at.Mund):
    is_on, muted = True, False

    def __init__(self, dauer):
        super().__init__()
        self.speaking, self.dauer, self.still_gerufen = threading.Event(), dauer, False

    def say(self, t):
        super().say(t)
        def rede():
            time.sleep(0.05)
            self.speaking.set()
            time.sleep(self.dauer)
            self.speaking.clear()
        threading.Thread(target=rede, daemon=True).start()

    def silence(self): self.still_gerufen = True


def test_der_naechste_schritt_wartet_auf_das_ende_des_satzes(monkeypatch):
    monkeypatch.undo()
    w = bau(Sprecher(0.25))
    t = time.monotonic()
    w._speak_and_wait("Kurz.", 0.0)
    assert 0.28 <= time.monotonic() - t < 1.2
    t = time.monotonic()
    w._speak_and_wait("Kurz.", 0.6)  # die Zeichnung braucht länger als der Satz
    assert time.monotonic() - t >= 0.6


def test_stumm_wartet_er_die_lesezeit_und_stopp_gilt_sofort(monkeypatch):
    monkeypatch.undo()
    m = Sprecher(9)
    m.muted = True
    w = bau(m)
    t = time.monotonic()
    w._speak_and_wait("Kurz.", 0.0)
    assert 1.3 <= time.monotonic() - t < 2
    threading.Timer(0.2, w.stop.set).start()
    t = time.monotonic()
    with pytest.raises(errors.Stopped):
        w._speak_and_wait("Ein langer Satz, der lange dauert. " * 5, 0.0)
    assert time.monotonic() - t < 0.5 and m.still_gerufen and w.stage.post[-1] == {"art": "anhalten"}
