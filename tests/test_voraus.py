"""Vorausdenken (morph/brain/read_ahead.py): Claude liest schon, während der Nutzer noch spricht, und wartet an der Schranke auf den Satz.

Claude Code ist hier ein Faden, den der Test Schritt für Schritt führt: Er schreibt Zeilen in dieselbe Schlange und ruft denselben
Werkzeug-Dienst auf wie der echte. Kein Test hofft auf die Uhr; wo gewartet wird, dann auf ein Ereignis. Einmal läuft das Ganze auch mit
echten Prozessen (ganz unten)."""
import base64
import json
import queue
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain, read_ahead  # noqa: E402
from morph.tasks import report  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.brain.sentence_stream import SentenceStream  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

from test_alltag import bau as bau_alltag  # noqa: E402,F401
from test_alltag import fertig as ruhig  # noqa: E402

K = configuration.read()


class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t


class Augen(at.Augen):
    """Wie windows: Ein Bild lässt sich vorab machen und später prüfen."""
    number, geaendert, vorabs = 0, False, 0

    def ahead(self, nummer):
        self.vorabs += 1
        return b"\xff\xd8vorab%d" % self.vorabs, ScreenView.of(*self.schirme[nummer]), ("merkmal",)

    def is_unchanged(self, nummer, abbild, merkmal): return not self.geaendert


class Prozess:
    """Ein Claude Code ohne Prozess."""
    nr = 0

    def __init__(self, key, clock):
        type(self).nr += 1
        self.run_id, self.key, self.since, self.takes_stream = f"lauf{self.nr}", key, clock(), True
        self.lines, self.clock, self.bekam, self.tot, self.beendet = queue.Queue(), clock, [], False, threading.Event()
        self.geschickt = threading.Event()
        self.proc = N(returncode=0)

    level = None
    def stelle(self, stufe): return ""  # die Denkstufe eines Wartenden umstellen
    def is_alive(self): return not self.tot
    def error_text(self, wait_s=0.0): return ""

    def send(self, tool_input):
        if self.tot:
            return False
        self.bekam.append(json.loads(tool_input.splitlines()[-1])["message"]["content"] if self.takes_stream else [{"type": "text", "text": tool_input}])
        self.geschickt.set()
        return True

    def end(self):
        self.tot = True
        self.beendet.set()
        self.lines.put((self.clock(), None))

    # -- was Claude Code schreibt
    def zeile(self, **e): self.lines.put((self.clock(), json.dumps(e)))
    def teil(self, **t): self.zeile(type="stream_event", event=t)
    def text(self): return self.bekam[-1][-1]["text"]


class Claude:
    """Führt einen Prozess: eine Antwort mit Aufrufen, wie Claude Code sie in Stücken schreibt."""
    def __init__(self, hirn, p): self.h, self.p, self.nr, self.ergebnisse = hirn, p, 0, []

    def antwortet(self, *rufe, text="", ende=True):
        p = self.p
        p.teil(type="message_start")
        if text:
            p.teil(type="content_block_start", index=0, content_block={"type": "text", "text": ""})
            p.teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": text})
        bloecke = [{"type": "text", "text": text}] if text else []
        for name, _ in rufe:
            self.nr += 1
            b = {"type": "tool_use", "id": f"{p.run_id}-{self.nr}", "name": f"mcp__dirigent__{name}", "input": {}}
            p.teil(type="content_block_start", index=1, content_block=b)
            bloecke.append(b)
        p.zeile(type="assistant", message={"content": bloecke})
        if ende:
            p.teil(type="message_stop")

    def ruft(self, name, **eingabe):
        e = self.h.service.call(name, eingabe, self.p.run_id)
        self.ergebnisse.append(e)
        self.p.zeile(type="user", message={"content": [{"type": "tool_result"}]})
        return e

    def fertig(self, satz="OK"): self.p.zeile(type="result", subtype="success", is_error=False, result=satz)

    def wartet(self):
        """Die erste Antwort beim Vorausdenken: warte_bis satz. Der Aufruf steht danach an der Schranke, in einem eigenen Faden."""
        self.antwortet(("warte_bis", {}))
        self.thread = threading.Thread(target=self.ruft, args=("warte_bis",), kwargs={"bedingung": "satz"}, daemon=True)
        self.thread.start()
        assert self.h.voraus_an_der_schranke.wait(5)

    def macht(self, *taten, satz="OK"):
        """Sobald der Satz da ist: die Aufrufe, dann das Ende."""
        def los():
            self.thread.join(10)
            for name, eingabe in taten:
                self.antwortet((name, eingabe))
                self.ruft(name, **eingabe)
            self.fertig(satz)
        f = threading.Thread(target=los, daemon=True)
        f.start()
        return f


@pytest.fixture
def bau(tmp_path, monkeypatch):
    gebaut = []

    def neu(reserve=True, **gehirn):
        uhr, k = Uhr(), configuration.Config({**K.values, "gehirn": {**K["gehirn"], **gehirn}}, K.rules)
        p = EventLog(tmp_path / "p.jsonl")
        w = Toolbox(at.Haende(), Augen(), at.Buehne(), at.Mund(), at.Freigabe(True), K.rules, p, at.stoppknopf())
        h = subscription_brain.SubscriptionBrain(w, k, p, tmp_path, report=lambda s: w.stage.send({"art": "sage", "text": s}), claude=["claude"])
        h.clock, h.prozesse = uhr, []
        h.stream = SentenceStream(w.voice.say)

        def starte(claude, level, takes_stream):
            q = Prozess(h._key(claude, level), uhr)
            q.takes_stream = takes_stream
            h.prozesse.append(q)
            return q
        monkeypatch.setattr(h, "_start", starte)
        h.voraus_an_der_schranke = threading.Event()
        echt = read_ahead.Gate.wait

        def warte(s, *a):
            h.voraus_an_der_schranke.set()
            return echt(s, *a)
        monkeypatch.setattr(read_ahead.Gate, "wait", warte)
        h.warm_up()
        if reserve:
            h.warm_up(reserve=True)
        uhr.t += 10  # beide sind geladen
        gebaut.append(h)
        return h, w, p
    yield neu
    for h in gebaut:
        h.close()


def auftrag(h, text, **kw):
    """Wie das Hauptprogramm: im eigenen Faden. Gibt (Faden, Ergebnis-Liste)."""
    aus = []
    h.tools.stop.clear()
    h.stream.start_task(True)
    f = threading.Thread(target=lambda: aus.append(h.run_task(text, **kw)), daemon=True)
    f.start()
    return f, aus


def fertig(f, aus):
    f.join(15)
    assert not f.is_alive() and aus
    return aus[0]


def gib(h, text, *taten, satz="OK"):
    """Ein Auftrag auf dem gewöhnlichen Weg: Der Prozess, der ihn bekommt, führt ihn aus."""
    davor = [q for q in h.prozesse if q.geschickt.is_set()]
    f, aus = auftrag(h, text)
    q = None
    bis = time.monotonic() + 10
    while q is None and time.monotonic() < bis and f.is_alive():
        q = next((x for x in h.prozesse if x.geschickt.is_set() and x not in davor), None)
    c = Claude(h, q)
    for name, eingabe in taten:
        c.antwortet((name, eingabe))
        c.ruft(name, **eingabe)
    c.fertig(satz)
    return fertig(f, aus), q


def ereignisse(p, name): return [z for z in p.lines if z["ereignis"] == name]


def texte(e): return " ".join(b.get("text", "") for b in e["content"])


KLICK = ("left_click", {"coordinate": [10, 10]})


# -- 1. Der gute Fall ---------------------------------------------------------------------------------------------------------
def test_claude_liest_vor_dem_satz_und_handelt_erst_danach(bau):
    h, w, p = bau()
    h.history = [(time.monotonic(), "Öffne Word", "Word ist offen.")]
    assert h.can_think_ahead() and h.think_ahead()
    q = h.prozesse[0]
    bild, text = q.bekam[0]
    assert base64.b64decode(bild["source"]["data"]) == b"\xff\xd8vorab1"
    assert "Offene Fenster:" in text["text"] and "Öffne Word" in text["text"] and "warte_bis mit bedingung: satz" in text["text"]
    assert "Auftrag:" not in text["text"]
    c = Claude(h, q)
    c.wartet()
    # Bis hierher ist nirgends etwas geschehen: keine Tat, kein Wort, keine Blase, kein Auftrag im Protokoll oder Verlauf
    assert w.hands.taten() == [] and w.voice.said == [] and w.stage.post == [] and len(h.history) == 1
    assert not any(ereignisse(p, n) for n in ("aufruf", "tempo", "ende", "auftrag"))
    fuehrt = c.macht(KLICK, satz="Geklickt.")
    e = fertig(*auftrag(h, "Klick auf Senden, nein, auf Speichern"))
    fuehrt.join(5)
    satz = texte(c.ergebnisse[0])
    assert f"[Zuruf {w.interjection_code}]" in satz and satz.endswith("Auftrag: Klick auf Senden, nein, auf Speichern") and not c.ergebnisse[0]["isError"]
    assert "Offene Fenster" not in satz and len(c.ergebnisse[0]["content"]) == 1  # nichts doppelt: Bild und Lage kennt er schon
    assert (e.kind, e.text, e.rounds) == ("fertig", "Geklickt.", 1) and [t[0] for t in w.hands.taten()] == ["left_click"]
    assert [v[1:] for v in h.history][-1] == ("Klick auf Senden, nein, auf Speichern", "Geklickt.")
    assert [z["ergebnis"] for z in ereignisse(p, "voraus")] == ["genutzt"] and len(ereignisse(p, "ende")) == 1
    t = ereignisse(p, "tempo")[0]
    assert t["voraus"] is True and t["mit_bild"] is True and t["erstes_werkzeug"] == "left_click"
    assert len(q.bekam) == 1 and not any(x.bekam for x in h.prozesse[1:])  # der zweite blieb unberührt


def bis(bedingung, s=10.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.003)
    assert bedingung()


def test_nie_mehr_als_zwei_auch_wenn_einer_schon_liest(bau):
    h, w, p = bau()
    assert h.think_ahead()
    for _ in range(3):  # wer auch immer nochmals vorwärmt
        h.warm_up()
        h.warm_up(reserve=True)
    assert len(h.prozesse) == 2 and h._warm is h.prozesse[1] and h._reserve is None and h._attempt.process is h.prozesse[0]
    h.drop_attempt("Stopp")
    h.warm_up(reserve=True)
    assert len(h.prozesse) == 3 and h.prozesse[0].beendet.wait(5)


def test_waehrend_der_arbeit_laedt_schon_der_fuer_den_naechsten_satz(bau):
    h, w, p = bau()
    assert h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    f, aus = auftrag(h, "Klick")
    bis(lambda: h._reserve is not None)
    assert f.is_alive() and len(h.prozesse) == 3 and h._warm is h.prozesse[1]
    c.macht()
    fertig(f, aus)
    h.warm_up()
    h.warm_up(reserve=True)
    assert len(h.prozesse) == 3
    h.clock.t += 5
    assert h.can_think_ahead() and h.think_ahead() and h.prozesse[1].bekam  # der nächste Satz, sofort danach


def test_was_vor_dem_satz_geschrieben_wurde_hoert_und_sieht_niemand(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.antwortet(("warte_bis", {}), text="Ich höre zu. Einen Moment.")
    c.thread = threading.Thread(target=c.ruft, args=("warte_bis",), kwargs={"bedingung": "satz"}, daemon=True)
    c.thread.start()
    assert h.voraus_an_der_schranke.wait(5)
    c.macht(satz="Erledigt ist es.")
    e = fertig(*auftrag(h, "Klick"))
    assert e.text == "Erledigt ist es." and e.rounds == 0 and w.voice.said == []
    assert not any("höre" in str(b) for b in w.stage.post)


def test_die_antwort_danach_ist_schon_beim_schreiben_zu_hoeren(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    f, aus = auftrag(h, "Wie spät ist es?")
    c.thread.join(10)
    satz = "Es ist jetzt genau acht Uhr abends. Draussen ist es schon dunkel. Drinnen brennt das Licht. Zeit für das Abendessen."
    c.antwortet(text=satz)
    bis = time.monotonic() + 10
    while not w.voice.said and time.monotonic() < bis:
        time.sleep(0.005)
    assert w.voice.said[:1] == ["Es ist jetzt genau acht Uhr abends."] and f.is_alive()
    c.fertig(satz)
    fertig(f, aus)


# -- 2. Der Bildschirm und die Lage haben sich geändert ------------------------------------------------------------------------
def test_anderer_bildschirm_dann_kommt_das_neue_bild_mit_dem_satz(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    w.eyes.geaendert = True
    w.hands.open = [N(process="chrome.exe", title="Neu - Google Chrome")]
    c.macht(KLICK)
    fertig(*auftrag(h, "Klick"))
    erg = c.ergebnisse[0]["content"]
    assert [b["type"] for b in erg] == ["text", "image"] and base64.b64decode(erg[1]["data"]) == b"\xff\xd8bild"
    assert "Neu - Google Chrome" in erg[0]["text"] and "neue Bild" in erg[0]["text"]
    assert ereignisse(p, "voraus")[0]["neues_bild"] is True


def test_kein_neues_bild_moeglich_dann_holt_er_es_sich(bau, monkeypatch):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    w.eyes.geaendert = True
    monkeypatch.setattr(w, "new_image", lambda nummer=None: (_ for _ in ()).throw(OSError("kein Bild")))
    c.macht()
    fertig(*auftrag(h, "Klick"))
    assert len(c.ergebnisse[0]["content"]) == 1 and "Zuerst mcp__dirigent__screenshot" in texte(c.ergebnisse[0])


def test_koordinaten_gelten_fuer_das_bild_vom_sprechen(bau):
    h, w, p = bau()
    w.view = ScreenView.of(0, 0, 800, 600)  # vom letzten Auftrag, ein anderer Bildschirm
    h.think_ahead()
    assert w.view.width == 800  # vor dem Satz ändert sich für niemanden etwas
    c = Claude(h, h.prozesse[0])
    c.wartet()
    c.macht(KLICK)
    fertig(*auftrag(h, "Klick"))
    assert w.hands.taten()[0][:3] == ("left_click", *ScreenView.of(0, 0, 2560, 1440).to_screen(10, 10))


# -- 3. Nie langsamer als ohne: verwerfen und mit dem zweiten beginnen ---------------------------------------------------------
def verworfen(h, p, grund):
    z = ereignisse(p, "voraus")
    assert [x["ergebnis"] for x in z] == ["verworfen"] and grund in z[0]["grund"]
    assert h.prozesse[0].beendet.wait(5) and h.service.gates == {}


def test_claude_hat_noch_nicht_begonnen(bau):
    h, w, p = bau()
    h.think_ahead()
    e, q = gib(h, "Klick", KLICK)
    assert e.kind == "fertig" and q is h.prozesse[1] and "Auftrag: Klick" in q.text() and [t[0] for t in w.hands.taten()] == ["left_click"]
    verworfen(h, p, "kaum begonnen")
    assert "voraus" not in ereignisse(p, "tempo")[0]


def test_claude_schreibt_gerade_dann_wartet_er_einen_augenblick(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.antwortet(("warte_bis", {}), ende=False)  # der Aufruf ist unterwegs
    f, aus = auftrag(h, "Klick")
    c.thread = threading.Thread(target=c.ruft, args=("warte_bis",), kwargs={"bedingung": "satz"}, daemon=True)
    c.thread.start()
    assert h.voraus_an_der_schranke.wait(5) and c.ergebnisse == [] and f.is_alive()  # solange die Antwort nicht zu Ende ist, könnte noch ein Aufruf kommen
    c.p.teil(type="message_stop")
    c.macht(KLICK)
    assert fertig(f, aus).kind == "fertig" and [z["ergebnis"] for z in ereignisse(p, "voraus")] == ["genutzt"]


def test_claude_denkt_zu_lange_nach(bau):
    h, w, p = bau()
    h.think_ahead()
    h.prozesse[0].teil(type="message_start")
    h.clock.t += read_ahead.PATIENCE_S + 0.1  # seither überlegt er
    e, q = gib(h, "Klick", KLICK)
    assert e.kind == "fertig" and q is h.prozesse[1]
    verworfen(h, p, "zu langsam")


@pytest.mark.parametrize("fall", ["antwortet", "stirbt", "ohne_dienst"])
def test_claude_wartet_nicht(bau, fall):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    if fall == "antwortet":  # schneller, als der Nutzer spricht, und ohne zu warten
        c.antwortet(text="Womit kann ich helfen?")
        c.fertig("Womit kann ich helfen?")
    elif fall == "stirbt":
        c.p.end()
    else:
        c.p.zeile(type="system", subtype="init", mcp_servers=[{"name": "dirigent", "status": "failed"}])
    e, q = gib(h, "Klick", KLICK, satz="Geklickt.")
    assert e.text == "Geklickt." and q is h.prozesse[1] and w.voice.said == []
    verworfen(h, p, "nicht gewartet")


def test_zwei_aufrufe_auf_einmal_gelten_nicht(bau):
    """Der zweite wäre vor dem Satz geplant und liefe nach der Schranke ungeprüft los."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.antwortet(("warte_bis", {}), KLICK)
    c.thread = threading.Thread(target=c.ruft, args=("warte_bis",), kwargs={"bedingung": "satz"}, daemon=True)
    c.thread.start()
    assert h.voraus_an_der_schranke.wait(5)
    f, aus = auftrag(h, "Klick")
    assert h.prozesse[1].geschickt.wait(5)
    c.thread.join(5)
    spaet = c.ruft("left_click", coordinate=[99, 99])  # während der neue Auftrag schon läuft
    assert c.ergebnisse[0]["isError"] and spaet["isError"] and w.hands.taten() == []
    neu = Claude(h, h.prozesse[1])
    neu.antwortet(KLICK)
    neu.ruft("left_click", coordinate=[10, 10])
    neu.fertig()
    fertig(f, aus)
    assert len(w.hands.taten()) == 1
    verworfen(h, p, "mehr als ein Aufruf")


def test_ein_anderer_aufruf_vor_dem_satz_wird_nie_ausgefuehrt(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.antwortet(KLICK)
    c.thread = threading.Thread(target=c.ruft, args=("left_click",), kwargs={"coordinate": [99, 99]}, daemon=True)
    c.thread.start()
    assert h.voraus_an_der_schranke.wait(5)
    e, q = gib(h, "Öffne nichts")
    # Den Satz als Ergebnis dieses Klicks zu bekommen hiesse für Claude, der Klick sei getan
    assert c.ergebnisse[0]["isError"] and "Öffne nichts" not in texte(c.ergebnisse[0])
    assert w.hands.taten() == [] and e.rounds == 0 and q is h.prozesse[1] and "Auftrag: Öffne nichts" in q.text()
    verworfen(h, p, "anderer Aufruf: left_click")


def test_warte_bis_auf_etwas_anderes_gilt_auch_nicht(bau):
    h, w, p = bau()
    h.think_ahead()
    e = h.service.call("warte_bis", {"bedingung": "ruhig"}, h.prozesse[0].run_id)
    assert e["isError"] and w.eyes.ruhen == 0 and h._attempt.gate.wrong_call == "warte_bis"


def test_kommt_der_satz_zu_spaet_darf_der_alte_nichts_mehr(bau, monkeypatch):
    """Die Schranke war schon zu (OFFEN_S). Bis Windows ihn beendet hat, hätte er sonst als laufender Auftrag gegolten (Befund 2)."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    monkeypatch.setattr(h.prozesse[0], "end", lambda: None)  # taskkill braucht noch
    v = h._take_attempt(["claude"], "low")
    v.gate.open(read_ahead.STOPPED)
    assert not h._hand_over_sentence(v, "Klick", subscription_brain.Run(print))
    assert c.ruft("left_click", coordinate=[1, 1])["isError"] and w.hands.taten() == [] and h.service.run_id == ""


def test_meldet_er_sich_nach_der_schranke_nicht_mehr_uebernimmt_der_zweite(bau, monkeypatch):
    """Eingeschlafene Verbindung: Er hing bis zur Zeitgrenze, 5 bis 20 Minuten (Befund 4)."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    monkeypatch.setattr(c, "ruft", lambda name, **e: h.service.call(name, e, c.p.run_id))  # keine Zeile danach
    c.wartet()
    f, aus = auftrag(h, "Klick")
    c.thread.join(10)
    bis(lambda: h.service.current_reply is not None)  # ab jetzt läuft die Uhr
    h.clock.t += subscription_brain.ACKNOWLEDGED_WITHIN_S + 0.1
    assert h.prozesse[1].geschickt.wait(5)
    neu = Claude(h, h.prozesse[1])
    neu.fertig("Geklickt.")
    assert fertig(f, aus).text == "Geklickt." and ereignisse(p, "voraus")[-1]["grund"] == "stumm"
    assert not h.without_image and not h.cannot_warm_up


def test_antwortet_er_gleich_an_der_schranke_darf_claude_danach_lange_brauchen(bau):
    """Seine erste Zeile kann schon da sein, bevor der Auftrag zu lesen beginnt: Sie zählt trotzdem als Lebenszeichen."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    echt = h._refill
    h._refill = lambda: None
    v = h._take_attempt(["claude"], "low")
    lauf = subscription_brain.Run(print)
    assert h._hand_over_sentence(v, "Klick", lauf)
    c.thread.join(5)  # die Zeile mit seinem Ergebnis steht da
    h.clock.t += 0.01
    aus = []
    f = threading.Thread(target=lambda: aus.append(h._read(v.process, None, lauf, h.clock.t, 300)), daemon=True)
    f.start()
    bis(lambda: h.service.current_reply is not None and v.process.lines.empty())
    h.clock.t += subscription_brain.ACKNOWLEDGED_WITHIN_S * 3
    f.join(0.3)
    assert f.is_alive() and not aus
    c.fertig("Fertig.")
    f.join(5)
    assert aus == [""] and lauf.result["result"] == "Fertig."
    h._refill = echt


def test_schneller_gilt_fuer_die_stufe_auf_der_er_wirklich_denkt(bau, monkeypatch):
    """Vor dem Satz galt "max", der Satz ist leicht: Er denkt trotzdem auf max, und "Schneller!" muss das abbrechen (Befund 6)."""
    h, w, p = bau()
    stufe, eilig = ["max"], [False]
    monkeypatch.setattr(h, "_level", lambda: stufe[0])
    w.user.wants_it_fast = lambda: eilig[0]
    h.warm_up(reserve=True)
    h.clock.t += 5
    assert h.think_ahead()
    c = Claude(h, h._attempt.process)
    c.p.level = "max"
    c.wartet()
    stufe[0] = "low"
    f, aus = auftrag(h, "Mach das Fenster zu")
    c.thread.join(5)
    eilig[0] = True
    bis(lambda: ereignisse(p, "abgekuerzt"))
    q = next(x for x in h.prozesse if x is not c.p and x.geschickt.wait(5))
    Claude(h, q).fertig("Zu.")
    assert fertig(f, aus).text == "Zu."


def test_stellt_diese_fassung_die_stufe_nicht_um_merkt_er_es_auch_beim_vorausdenken(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.p.zeile(type="control_response", response={"subtype": "error"})
    c.wartet()
    e, q = gib(h, "Klick")
    assert e.kind == "fertig" and q is not h.prozesse[0] and h.cannot_switch_level
    verworfen(h, p, "Denkstufe nicht umgestellt")


def test_ein_altes_bild_gilt_nie_fuer_den_naechsten_satz(bau):
    """Aus dem ersten Satz wurde ein fester Befehl, dann tippte er eine Zeile: So wenig fällt beim Vergleichen nicht auf (Befund 10)."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    h.clock.t += subscription_brain.IMAGE_HOLDS_S + 1
    c.macht()
    fertig(*auftrag(h, "Korrigier den Satz"))
    assert [b["type"] for b in c.ergebnisse[0]["content"]] == ["text", "image"] and ereignisse(p, "voraus")[0]["neues_bild"] is True


def test_die_blase_sagt_nie_er_starte_erst(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.p.zeile(type="system", subtype="init", mcp_servers=[])
    c.wartet()
    f, aus = auftrag(h, "Klick")
    c.thread.join(5)
    assert h.phase == ""
    c.fertig()
    fertig(f, aus)
    assert h.phase == "" and h._current_run is None


def test_nie_zwei_aufnahmen_zugleich(bau):
    """Ein ganz kurzer Satz: Er ist da, während das Bild fürs Vorausdenken noch entsteht. Der Auftrag nimmt dieses (Befund 3)."""
    h, w, p = bau()
    drin, weiter, zugleich, n = threading.Event(), threading.Event(), [], [0]
    vorab, bild = w.eyes.ahead, w.eyes.image

    def langsam(nummer):
        n[0] += 1
        drin.set()
        weiter.wait(5)
        aus = vorab(nummer)
        n[0] -= 1
        return aus
    w.eyes.ahead = langsam
    w.eyes.image = lambda nr=None: (zugleich.append(n[0]), bild(nr))[1]
    f = threading.Thread(target=h.think_ahead, daemon=True)
    f.start()
    assert drin.wait(5)
    auf, aus = auftrag(h, "Klick")
    time.sleep(0.1)
    weiter.set()
    assert h.prozesse[1].geschickt.wait(5)
    Claude(h, h.prozesse[1]).fertig()
    fertig(auf, aus)
    f.join(5)
    assert not any(zugleich) and h._attempt is None and not h.prozesse[0].bekam


def test_waehrend_eines_gewoehnlichen_auftrags_laedt_der_naechste_schon(bau):
    """Jeder fünfte Satz kam im Protokoll weniger als 10 s nach dem letzten Auftrag: Dann war nur einer da, und Claude las erst nach dem Satz (Befund 5)."""
    h, w, p = bau()
    f, aus = auftrag(h, "Klick")
    assert h.prozesse[0].geschickt.wait(5)
    bis(lambda: h._reserve is not None)
    assert len(h.prozesse) == 3 and f.is_alive()  # einer arbeitet, zwei warten, wie nach dem Vorausdenken
    h.clock.t += 5
    Claude(h, h.prozesse[0]).fertig()
    fertig(f, aus)
    assert h.can_think_ahead()


def test_war_keiner_in_reserve_bleibt_es_dabei(bau):
    """Knapper Speicher oder Vorausdenken aus: Dann hält das Hauptprogramm nur einen bereit."""
    h, w, p = bau(reserve=False)
    gib(h, "Klick")
    assert len(h.prozesse) == 1


def test_er_stirbt_mit_dem_satz_in_der_hand(bau):
    """Schranke auf, und Claude Code ist weg, bevor er etwas tat: einmal von vorn, warm, und nur eine Handlung."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    f, aus = auftrag(h, "Klick")
    c.thread.join(10)
    c.p.end()
    assert h.prozesse[1].geschickt.wait(5)
    neu = Claude(h, h.prozesse[1])
    neu.antwortet(KLICK)
    neu.ruft("left_click", coordinate=[10, 10])
    neu.fertig("Geklickt.")
    e = fertig(f, aus)
    assert e.text == "Geklickt." and len(w.hands.taten()) == 1 and "Auftrag: Klick" in h.prozesse[1].text()
    assert len(ereignisse(p, "ende")) == 1 and len(h.history) == 1


def test_stirbt_er_nach_einer_handlung_dann_nie_nochmals(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    f, aus = auftrag(h, "Klick")
    c.thread.join(10)
    c.antwortet(KLICK)
    c.ruft("left_click", coordinate=[10, 10])
    c.p.end()
    assert fertig(f, aus).kind == "fehler" and len(w.hands.taten()) == 1 and not h.prozesse[1].bekam


# -- 4. Stopp, Wechsel, Ende ---------------------------------------------------------------------------------------------------
def test_stopp_mitten_im_satz(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    w.stop.set()
    h.drop_attempt("Stopp")
    c.thread.join(5)
    assert c.ergebnisse[0]["isError"] and w.hands.taten() == [] and h.history == []
    verworfen(h, p, "Stopp")
    assert c.ruft("left_click", coordinate=[1, 1])["isError"] and w.hands.taten() == []  # auch später nichts mehr
    e, q = gib(h, "Klick", KLICK)  # der nächste Satz geht wie immer
    assert e.kind == "fertig" and q is h.prozesse[1]


@pytest.mark.parametrize("runde", range(8))
def test_schranke_und_notstopp_zugleich(bau, runde):
    """Wer zuerst kommt, gilt, und zwar ganz: entweder der Satz oder nichts. Gehandelt wird in keinem Fall."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    los = threading.Barrier(2)

    def stopp():
        los.wait(5)
        w.stop.set()
        h.drop_attempt("Stopp")
    s = threading.Thread(target=stopp, daemon=True)
    s.start()
    aus = []
    h.stream.start_task(True)
    f = threading.Thread(target=lambda: (los.wait(5), aus.append(h.run_task("Klick"))), daemon=True)
    f.start()
    s.join(5)
    c.thread.join(5)
    assert len(c.ergebnisse) == 1
    c.antwortet(KLICK)
    assert c.ruft("left_click", coordinate=[1, 1])["isError"]
    assert fertig(f, aus).kind == "gestoppt" and w.hands.taten() == []
    assert len(ereignisse(p, "voraus")) == 1 and h.service.gates == {}


def test_nur_die_erste_antwort_der_schranke_zaehlt():
    for _ in range(50):
        s, sieger, los = read_ahead.Gate(), [], threading.Barrier(4)

        def oeffne(n):
            los.wait(5)
            if s.open({"n": n}):
                sieger.append(n)
        faeden = [threading.Thread(target=oeffne, args=(n,)) for n in range(4)]
        for f in faeden:
            f.start()
        for f in faeden:
            f.join(5)
        assert len(sieger) == 1 and s.wait() == {"n": sieger[0]}


@pytest.mark.parametrize("was", ["modell", "sprache", "weg"])
def test_wechsel_waehrend_er_noch_spricht(bau, was):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    if was == "modell":
        h.config["gehirn"]["modell"] = "claude-haiku-5-5"
        h.warm_up()
    else:  # "Switch to English" und "Schalte auf die API": __main__ ruft verwerfen
        h.write_instructions()
        h.discard()
    c.thread.join(5)
    assert c.ergebnisse[0]["isError"] and h.prozesse[0].beendet.wait(5) and h._attempt is None
    h.warm_up()
    e, q = gib(h, "Klick", KLICK)
    assert e.kind == "fertig" and q.key == h._key(["claude"], h._level()) and q not in h.prozesse[:2]


def test_verlangt_der_satz_mehr_nachdenken_beginnt_er_auf_der_richtigen_stufe(bau, monkeypatch):
    """"Überleg gut und ...": Welche Stufe gilt, sagt jemand anderes, und erst wenn der Satz da ist. Hier wird nur nachgefragt."""
    h, w, p = bau()
    stufe = ["low"]
    monkeypatch.setattr(h, "_level", lambda: stufe[0])
    h.warm_up(reserve=True)
    h.clock.t += 5
    assert h.think_ahead()
    c = Claude(h, h._attempt.process)
    c.wartet()
    stufe[0] = "high"  # jetzt steht der Satz fest
    f, aus = auftrag(h, "Überleg gut und erklär es mir")
    c.thread.join(5)
    assert c.ergebnisse[0]["isError"]
    bis(lambda: any(q.geschickt.is_set() and q is not c.p for q in h.prozesse))
    neu = next(q for q in h.prozesse if q.geschickt.is_set() and q is not c.p)
    assert neu.key == h._key(["claude"], "high") and "Auftrag: Überleg gut" in neu.text()
    Claude(h, neu).fertig()
    assert fertig(f, aus).kind == "fertig" and [z["grund"] for z in ereignisse(p, "voraus")] == ["andere Denkstufe"]


def test_ein_leichter_satz_nimmt_wer_schon_alles_gelesen_hat(bau, monkeypatch):
    h, w, p = bau()
    stufe = ["high"]
    monkeypatch.setattr(h, "_level", lambda: stufe[0])
    h.warm_up()
    h.warm_up(reserve=True)
    h.clock.t += 5
    assert h.think_ahead()
    c = Claude(h, h._attempt.process)
    c.wartet()
    stufe[0] = "low"  # "Mach das Fenster zu"
    c.macht(KLICK)
    assert fertig(*auftrag(h, "Mach das Fenster zu")).kind == "fertig" and [z["ergebnis"] for z in ereignisse(p, "voraus")] == ["genutzt"]


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_die_antwortsprache_kommt_erst_mit_dem_satz(bau, monkeypatch, sprache):
    from morph.common import texts as texte_
    monkeypatch.setattr(subscription_brain, "language_line", lambda sp: [f"Antwortsprache: {sp}"])
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    assert "Antwortsprache" not in c.p.text()
    texte_.set_language(sprache)
    c.macht()
    fertig(*auftrag(h, "Klick"))
    assert f"Antwortsprache: {sprache}" in texte(c.ergebnisse[0])


def test_eine_folge_beginnt_nie_an_der_schranke(bau):
    """Auch ein Werkzeug, das es hier noch gar nicht gibt: An der Schranke wird jeder Aufruf beantwortet und keiner ausgeführt."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    folge = {"schritte": [{"werkzeug": "left_click", "coordinate": [10, 10]}, {"werkzeug": "key", "text": "Return"}]}
    c.antwortet(("folge", {}))
    c.thread = threading.Thread(target=c.ruft, args=("folge",), kwargs=folge, daemon=True)
    c.thread.start()
    assert h.voraus_an_der_schranke.wait(5)
    gib(h, "Klick zweimal")
    assert w.hands.taten() == [] and not ereignisse(p, "aufruf") and c.ergebnisse[0]["isError"] and "Klick zweimal" not in texte(c.ergebnisse[0])


def test_wechsel_ohne_vorwaermen_faellt_beim_satz_auf(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    h.config["gehirn"]["modell"] = "claude-haiku-5-5"
    f, aus = auftrag(h, "Klick")
    c.thread.join(5)
    assert c.ergebnisse[0]["isError"]
    bis = time.monotonic() + 5
    while not h.prozesse[-1].geschickt.is_set() and time.monotonic() < bis:
        time.sleep(0.005)
    Claude(h, h.prozesse[-1]).fertig()
    assert fertig(f, aus).kind == "fertig"
    verworfen(h, p, "veraltet")


def test_beenden_raeumt_alles_auf(bau):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    h.close()
    c.thread.join(5)
    assert all(q.beendet.is_set() for q in h.prozesse) and c.ergebnisse[0]["isError"]
    assert not h.think_ahead() and h.warm_up() is False and h.warm_up(reserve=True) is False and len(h.prozesse) == 2


def test_beenden_waehrend_das_bild_noch_entsteht(bau, monkeypatch):
    """Der Versuch läuft gerade an, da ist Schluss: Danach startet nichts mehr, und nichts bleibt übrig."""
    h, w, p = bau()
    drin, weiter, echt = threading.Event(), threading.Event(), w.early_image
    monkeypatch.setattr(w, "early_image", lambda: (drin.set(), weiter.wait(5), echt())[2])
    f = threading.Thread(target=h.think_ahead, daemon=True)
    f.start()
    assert drin.wait(5)
    h.close()
    weiter.set()
    f.join(5)
    assert all(q.beendet.is_set() for q in h.prozesse) and len(h.prozesse) == 2 and h._attempt is None


def test_der_satz_kommt_waehrend_das_bild_noch_entsteht(bau, monkeypatch):
    h, w, p = bau()
    drin, weiter, echt = threading.Event(), threading.Event(), w.early_image
    monkeypatch.setattr(w, "early_image", lambda: (drin.set(), weiter.wait(5), echt())[2])
    v = threading.Thread(target=h.think_ahead, daemon=True)
    v.start()
    assert drin.wait(5)
    e, q = gib(h, "Klick", KLICK)
    assert e.kind == "fertig" and q is h.prozesse[1]
    weiter.set()
    v.join(5)
    verworfen(h, p, "kaum begonnen")
    assert not h.prozesse[0].bekam  # auch das Bild ging dann nicht mehr hinaus


# -- 5. Wann es keinen Versuch gibt, und was aus einem ohne Auftrag wird -------------------------------------------------------
def test_ohne_zweiten_kein_versuch(bau):
    h, _, _ = bau(reserve=False)
    assert not h.can_think_ahead() and not h.think_ahead() and not h.prozesse[0].bekam


def test_ein_kaum_geladener_zweiter_zaehlt_nicht(bau):
    h, _, _ = bau(reserve=False)
    h.warm_up(reserve=True)
    assert not h.can_think_ahead()
    h.clock.t += read_ahead.READY_S
    assert h.can_think_ahead()


@pytest.mark.parametrize("ohne", ["without_partial", "without_image"])
def test_ohne_strom_oder_bild_kein_versuch(bau, ohne):
    h, _, _ = bau()
    setattr(h, ohne, True)
    assert not h.can_think_ahead() and not h.think_ahead()


def test_kein_bild_dann_wird_nichts_abgeschickt(bau, monkeypatch):
    h, w, p = bau()
    monkeypatch.setattr(w.eyes, "ahead", lambda nummer: (_ for _ in ()).throw(OSError("gesperrt")), raising=False)
    assert not h.think_ahead() and not h.prozesse[0].bekam
    verworfen(h, p, "kein Bild")
    assert gib(h, "Klick", KLICK)[0].kind == "fertig"


def test_aus_einem_satz_ohne_auftrag_wird_der_versuch_fuer_den_naechsten(bau):
    """"Morph, Tafel kleiner" ist ein fester Befehl: Claude weiss nichts vom Satz und wartet einfach auf den nächsten."""
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    assert not h.can_think_ahead()  # nie zwei zugleich
    c.macht(KLICK)
    assert fertig(*auftrag(h, "Klick")).kind == "fertig" and c.p.bekam and not h.prozesse[1].bekam


def test_kommt_kein_auftrag_verfaellt_er_still(bau, monkeypatch):
    h, w, p = bau()
    uhren = []
    monkeypatch.setattr(subscription_brain.threading, "Timer", lambda s, f, a: uhren.append((s, f, a)) or N(start=lambda: None, daemon=True))
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    (sekunden, ruf, argumente), = uhren
    assert sekunden == read_ahead.EXPIRES_S
    ruf(*argumente)
    c.thread.join(5)
    verworfen(h, p, "kein Auftrag")
    assert h._warm is not None and h._reserve is not None  # der nächste Satz findet wieder zwei
    h.clock.t += 5
    assert h.think_ahead()  # der nächste Versuch; die alte Uhr trifft ihn nicht mehr
    neu = h._attempt
    ruf(*argumente)
    assert neu is not None and h._attempt is neu


@pytest.mark.parametrize("fall", ["markierung", "langer Auftrag"])
def test_markierung_und_langer_auftrag_beginnen_neu(bau, fall):
    h, w, p = bau()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    if fall == "langer Auftrag":
        w.features.long_task = N(is_running=True, results=[], is_further_round=False)
    w.eyes.screen = lambda: (0, 0, 2560, 1440)
    f, aus = auftrag(h, "Was ist das?", **({"marking": (1, 1, 50, 50)} if fall == "markierung" else {}))
    assert h.prozesse[1].geschickt.wait(5)
    Claude(h, h.prozesse[1]).fertig()
    assert fertig(f, aus).kind == "fertig" and "Auftrag: Was ist das?" in h.prozesse[1].text()
    verworfen(h, p, "Markierung" if fall == "markierung" else fall)


def test_aufrufe_eines_beendeten_claude_code_wirken_nie_im_naechsten_auftrag(bau):
    """Auch ohne Vorausdenken: Was ein eben beendeter Claude Code noch abgeschickt hatte, darf nicht im neuen Auftrag laufen."""
    h, w, p = bau(vorausdenken=False)
    _, alt = gib(h, "Klick", KLICK)
    f, aus = auftrag(h, "Lies nur vor")
    assert h.prozesse[1].geschickt.wait(5)
    assert h.service.call("left_click", {"coordinate": [50, 50]}, alt.run_id)["isError"]
    Claude(h, h.prozesse[1]).fertig()
    fertig(f, aus)
    assert len(w.hands.taten()) == 1


def test_warte_bis_satz_in_einem_gewoehnlichen_auftrag_haengt_nicht(bau):
    h, w, p = bau(vorausdenken=False)
    e, q = gib(h, "Klick", ("warte_bis", {"bedingung": "satz"}))
    assert e.kind == "fertig"


# -- 6. Das Ohr: wann es sich lohnt, ohne die Grafikkarte mehr zu belasten ----------------------------------------------------
BLOCK_S = 480 / hearing.RATE


def hoere(bloecke, lohnt=True, beginnt=None, mitschreiben=True, text="Morph, öffne"):
    """bloecke: (Lautstärke, Taste), je 30 ms auf fester Uhr. Gibt das Ohr mit bestellten Teilstücken und Meldungen."""
    zustand, uhr = {"an": False}, Uhr()
    k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "weckwoerter": ["morph"]}
    erkenner = N(transcribe=lambda ton, **kw: ([N(text=text, no_speech_prob=0.0)], None))
    o = hearing.Ear(erkenner, k, lambda: zustand["an"])
    o.listening.set()
    o._clock, o.transcribes_along, o.worth_early, o.gemeldet, o.bestellt, o.is_asked = uhr, mitschreiben, lambda: o.is_asked.append(1) or lohnt, [], [], []
    o.on_speaking = lambda nr: o.gemeldet.append((nr, round(uhr.t - 1000.0, 2))) or (beginnt is None or beginnt(len(o.gemeldet)))
    echt = o._order_part
    o._order_part = lambda stueck, pause, eigen: (o.bestellt.append((round(o._recording["n"] / hearing.RATE, 2), pause)), echt(stueck, pause, eigen))

    def naechster():
        if not bloecke:
            raise SystemExit
        wert, zustand["an"] = bloecke.pop(0)
        uhr.t += BLOCK_S
        return np.full(480, wert, np.float32)
    o._sound = N(get=naechster)
    with pytest.raises(SystemExit):
        o._loop()
    return o


def laut(s, taste=False): return [(0.05, taste)] * round(s / BLOCK_S)
def rede(s): return ([(0.05, False)] * 8 + [(0.003, False)] * 2) * round(s / BLOCK_S / 10)  # zwischen den Wörtern ist es kurz leise
def leise(s, taste=False): return [(0.0, taste)] * round(s / BLOCK_S)


def test_fluessig_gesprochen_kommt_vor_dem_satzende_nur_ein_teilstueck():
    """Der Befund von heute: Ohne Pause gibt es bei einem langen Satz ein einziges Teilstück, dann erst wieder nach dem letzten Wort."""
    assert hoere(rede(6) + leise(1), lohnt=False).bestellt == [(1.5, False), (6.15, True)]


def test_lohnt_es_sich_kommt_dasselbe_teilstueck_frueher_nicht_eines_mehr():
    assert hoere(rede(6) + leise(1)).bestellt == [(1.02, False), (6.15, True)]


def test_nie_in_einer_luecke_sonst_wartete_das_satzende_darauf():
    """Das Wort endet bei 0.99 s: Ein Teilstück genau dann hielte das der Pause auf, und damit das Satzende und "Stopp"."""
    assert hoere(laut(0.99) + leise(1)).bestellt == [(1.2, True)]
    assert hoere(laut(0.99) + leise(0.12) + laut(1) + leise(1)).bestellt[0] == (1.14, False)  # erst wieder in der Stimme


def test_mit_pause_und_auf_dem_prozessor_wie_bisher():
    assert [p for _, p in hoere(laut(0.6) + leise(0.3) + laut(3) + leise(1)).bestellt] == [True, True]
    assert hoere(laut(6) + leise(1), mitschreiben=False).bestellt == []


def test_das_hauptprogramm_wird_nur_kurz_gefragt():
    o = hoere(laut(6) + leise(1), lohnt=False)
    assert len(o.is_asked) <= 0.5 / BLOCK_S + 1  # zwischen 1.0 und 1.5 s, nicht die ganze Aufnahme lang


def test_mit_taste_genuegt_die_stimme_auch_ohne_grafikkarte():
    o = hoere(laut(3, True) + leise(0.3), mitschreiben=False)
    assert o.gemeldet == [(1, 0.6)] and o.bestellt == []
    assert hoere(leise(3, True) + leise(0.3)).gemeldet == []  # gehalten, aber still: Er schreibt nur gross
    assert hoere(laut(0.4, True) + leise(0.3)).gemeldet == []  # kurz angetippt
    assert hoere(laut(3) + leise(1)).gemeldet == []  # ohne Taste erst mit dem Weckwort


def test_mit_taste_nochmals_fragen_solange_etwas_laeuft():
    o = hoere(laut(3, True) + leise(0.3), beginnt=lambda n: n >= 3)
    assert len(o.gemeldet) == 3 and o.gemeldet[-1][1] == pytest.approx(1.2, abs=0.1)


def test_ein_fehler_dort_haelt_das_ohr_nie_auf():
    fehler = []
    o = hearing.Ear(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: True, on_error=fehler.append)
    o._clock = Uhr()
    o.on_speaking = lambda nr: 1 / 0
    o._new(True)
    for _ in range(40):
        o._along([np.full(480, 0.05, np.float32)], np.full(480, 0.05, np.float32), 0.05, 0.004, False)
    assert len(fehler) == 1


# -- 7. Das Hauptprogramm: nur, wenn der Satz sicher ihm gilt ------------------------------------------------------------------
class Hirn:
    """Der Abo-Weg, so weit ihn das Hauptprogramm dafür braucht."""
    def __init__(self, log):
        self.versuche, self.weg, self.auftraege, self.history, self.log = 0, [], [], [], log
        self.da, self.bereit = threading.Event(), True

    def can_think_ahead(self): return self.bereit
    def loading_left_s(self): return 0.0
    def warm_up(self, reserve=False): return True
    def think_ahead(self): self.versuche += 1; self.da.set(); return True
    def drop_attempt(self, reason): self.weg.append(reason)

    def run_task(self, text, marking=None):
        from morph.brain.api_brain import TaskResult
        self.auftraege.append(text)
        self.history.append((time.monotonic(), text, "OK"))
        return TaskResult("fertig", "OK", 1, 0.0, 0.1)


@pytest.fixture
def d(bau_alltag):
    d = bau_alltag()
    d.way, d.brain = "abo", Hirn(d.log)
    d.ways["abo"] = d.brain
    d.abo = d.brain
    return d


def spricht(d, text, taste=False, eigen=False, nr=1):
    """Wie teilstueck vom Ohr. Gibt, ob Claude schon anfangen soll."""
    los = []
    echt = d.think_ahead
    d.think_ahead = lambda number=None: los.append(d.can_think_ahead()) or los[-1]
    try:
        d.partial_sentence(text, taste, eigen, nr)
    finally:
        d.think_ahead = echt
    return bool(los and los[0])


@pytest.mark.parametrize("text, taste, eigen, modus, soll", [
    ("Morph, öffne", False, False, "morph", True), ("Öffne mir bitte", True, False, "morph", True), ("Morph", False, False, "morph", True),
    ("Öffne mir bitte den", False, False, "morph", False),  # Gerede im Zimmer
    ("Öffne mir bitte den", False, False, "immer", False), ("Morph, öffne", False, False, "immer", True),
    ("Morph, öffne", False, True, "morph", False), ("Morph, öffne", False, True, "immer", False)])  # seine eigene Stimme
def test_nur_wenn_der_satz_sicher_ihm_gilt(d, text, taste, eigen, modus, soll):
    d.config["ohr"]["modus"] = modus
    assert spricht(d, text, taste, eigen) is soll


def test_die_antwort_auf_seine_frage_braucht_kein_weckwort(d):
    d._awake_until = time.monotonic() + 60
    assert spricht(d, "Nimm lieber das zweite") is True
    d.config["ohr"]["modus"] = "immer"  # dort kann es auch der Fernseher sein
    assert spricht(d, "Nimm lieber das zweite") is False


@pytest.mark.parametrize("fall", ["schalter", "api", "lokal", "beschaeftigt", "karte", "plan", "aufnahme", "umkreist", "persistent", "chat", "speicher", "beendet", "nicht_geladen"])
def test_wann_es_keinen_versuch_gibt(d, fall, monkeypatch):
    assert spricht(d, "Morph, öffne")
    if fall == "schalter":
        d.config["gehirn"]["vorausdenken"] = False
    elif fall in ("api", "lokal"):
        d.way = fall
    elif fall == "beschaeftigt":
        d.work = N(is_alive=lambda: True)
    elif fall == "karte":
        d.approval_card.open = True
    elif fall == "plan":
        d.plan = N(since=0)
    elif fall == "aufnahme":
        d.recording = N()
    elif fall == "umkreist":
        d.circles = N(has_any=lambda: True)
    elif fall == "persistent":
        d.config.values.setdefault("dauer", {})["immer"] = True
    elif fall == "chat":
        d.chat.session = N(id="x", title="x")
    elif fall == "speicher":
        d.memory = N(last=N(ram="knapp"))
    elif fall == "beendet":
        d._ended = True
    else:
        d.abo.bereit = False
    assert not d.can_think_ahead() and not d.think_ahead(1) and d.abo.versuche == 0


def test_der_versuch_haelt_ohr_und_erkenner_nicht_auf(d):
    laeuft = threading.Event()
    d.abo.think_ahead = lambda: laeuft.wait(10)
    d.partial_sentence("Morph, öffne", False, False, 1)  # kommt sofort zurück, sonst hinge der Test hier
    laeuft.set()


def test_nur_der_fertige_satz_wird_ein_auftrag(d):
    """Teilstücke kommen nie bei Claude an, auch nicht der verbesserte Anfang."""
    for t in ("Morph, stell das Fenster nach links", "Morph, stell das Fenster nach links, nein"):
        d.partial_sentence(t, False, False, 1)
    assert d.abo.da.wait(5) and d.abo.auftraege == []
    d.take_sentence("Morph, stell das Fenster da nach links, nein, doch nach rechts zu den Notizen", False, number=1)
    ruhig(d)
    assert d.abo.auftraege == ["stell das Fenster da nach links, nein, doch nach rechts zu den Notizen"] and d.abo.weg == []


@pytest.mark.parametrize("satz, taste", [("Morph, stopp", False), ("Stopp", True)])
def test_stopp_am_schluss_verwirft(d, satz, taste):
    d.partial_sentence("Morph, öffne", taste, False, 1)
    d.take_sentence(satz, taste, number=1)
    assert d.abo.weg == ["Stopp"] and d.abo.auftraege == []


def test_fester_befehl_am_schluss_kein_auftrag_und_nichts_im_protokoll(d):
    d.partial_sentence("Morph, was kostet", False, False, 1)
    d.take_sentence("Morph, wisch weg", False, number=1)
    ruhig(d)
    assert d.abo.auftraege == [] and not any(z["ereignis"] in ("auftrag", "ende", "tempo") for z in d.log.lines)


def test_ablauf_und_chat_gehen_nie_ueber_den_versuch(d):
    d.run_task("Lange Anweisung zu einem Ablauf", short="Mach den Ablauf")
    ruhig(d)
    assert d.abo.weg == ["Ablauf oder Chat"]
    d.chat.task_from_chat = True
    d.run_task("Text aus einem Chat")
    ruhig(d)
    assert len(d.abo.weg) == 2


def test_die_rechte_kommen_erst_mit_dem_fertigen_satz(d):
    d.partial_sentence("Schreib Tom", True, False, 1)
    d.take_sentence("Morph, schreib Tom, dass ich später komme", False, number=1)
    ruhig(d)
    assert d._task_with_key is False and d.only_card()


# -- 8. Mit echten Prozessen über den echten Dienst ------------------------------------------------------------------------------
ERSATZ = r'''
import json, sys, time, urllib.request
args = sys.argv[1:]
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["dirigent"]
assert "--include-partial-messages" in args and args[args.index("--tools") + 1] == ""
def aus(**e): print(json.dumps(e), flush=True)
def teil(**t): aus(type="stream_event", event=t)
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}}).encode(),
                               headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r, timeout=60))["result"]
nr = 0
def ruft(name, **a):
    global nr
    nr += 1
    b = {"type": "tool_use", "id": f"t{nr}", "name": "mcp__dirigent__" + name, "input": {}}
    teil(type="message_start"); teil(type="content_block_start", index=0, content_block=b)
    aus(type="assistant", message={"content": [{**b, "input": a}]}); teil(type="message_stop")
    r = tool(name, **a)
    aus(type="user", message={"content": [{"type": "tool_result", "tool_use_id": b["id"]}]})
    return r
aus(type="system", subtype="init", mcp_servers=[{"name": "dirigent", "status": "connected"}])
n = json.loads(sys.stdin.readline())
aus(**n)
text = n["message"]["content"][-1]["text"]
if "bedingung: satz" in text:
    text = ruft("warte_bis", bedingung="satz")["content"][0]["text"]
auftrag = text.split("Auftrag: ")[-1]
ruft("left_click", coordinate=[10, 10])
aus(type="result", subtype="success", is_error=False, result="Fertig: " + auftrag)
time.sleep(30)
'''


def test_mit_echten_prozessen_und_echtem_dienst(tmp_path, monkeypatch):
    monkeypatch.setattr(read_ahead, "READY_S", 0.0)
    skript = tmp_path / "claude_ersatz.py"
    skript.write_text(ERSATZ)
    p = EventLog(tmp_path / "p.jsonl")
    w = Toolbox(at.Haende(), Augen(), at.Buehne(), at.Mund(), at.Freigabe(True), K.rules, p, at.stoppknopf())
    h = subscription_brain.SubscriptionBrain(w, K, p, tmp_path, claude=[sys.executable, str(skript)])
    h.stream = SentenceStream(w.voice.say)
    try:
        assert h.warm_up() and h.warm_up(reserve=True) and h.think_ahead()
        v = h._attempt
        assert v.gate.arrived.wait(20) and w.hands.taten() == []
        e = h.run_task("Klick links, nein, rechts")
        assert e.text == "Fertig: Klick links, nein, rechts" and e.rounds == 1 and [t[0] for t in w.hands.taten()] == ["left_click"]
        assert h.think_ahead()  # der zweite Satz sofort danach, mit dem nächsten
        v = h._attempt
        assert v.gate.arrived.wait(20)
        assert h.run_task("Noch einer").text == "Fertig: Noch einer" and len(w.hands.taten()) == 2
        assert [z["ergebnis"] for z in ereignisse(p, "voraus")] == ["genutzt", "genutzt"]
    finally:
        h.close()
    assert not list((tmp_path / "abo").glob("mcp-*.json"))


# -- 9. Lohnt es sich? Am PC zu messen ---------------------------------------------------------------------------------------------
def test_bericht_vergleicht_mit_und_ohne_vorsprung():
    def eins(s, **mehr): return [{"ereignis": "tempo", "bis_aktion_s": s, **mehr}, {"ereignis": "ende", "art": "fertig", "weg": "abo"}]
    zeilen = [{"ereignis": "stoppuhr", "an": True}, {"ereignis": "voraus", "ergebnis": "genutzt"}, *eins(2.0, voraus=True), {"ereignis": "voraus", "ergebnis": "verworfen", "grund": "kaum begonnen"}, *eins(3.0)]
    assert "Vorausdenken: 1 von 2 Versuchen genutzt. Bis zur ersten Aktion im Median mit Vorsprung 2.00 s, ohne 3.00 s." in report.measurement_text(zeilen)
    assert "Vorausdenken" not in report.measurement_text([zeilen[0], *eins(3.0)])
    assert "bevor Sie ausgeredet hatten" in report.timing_sentence({"gesamt_s": 2.0, "voraus": True})


# -- der ganze Ordner (documents.py) ----------------------------------------------------------------------------------------------------------------
def mit_ordner(w, tmp_path, weiter=True):
    from morph.content.documents import DocumentFolder
    d = tmp_path / "Physik"
    d.mkdir(exist_ok=True)
    (d / "dreh.md").write_text("Der Drehimpuls bleibt erhalten.", encoding="utf-8")
    w.features.folder = DocumentFolder(None)
    w.features.folder.open(d, at_once=True, was_requested=True)
    w.features.folder.goes_on = weiter
    return w.features.folder


def test_den_ordner_liest_claude_schon_waehrend_der_nutzer_fragt(bau, tmp_path):
    h, w, p = bau()
    o = mit_ordner(w, tmp_path)
    assert h.think_ahead()
    vorne, bild, text = h.prozesse[0].bekam[0]
    assert "Drehimpuls bleibt erhalten" in vorne["text"] and vorne["cache_control"] == {"type": "ephemeral", "ttl": "1h"} and bild["type"] == "image" and "Der ganze Ordner 'Physik' steht am Anfang" in text["text"]
    c = Claude(h, h.prozesse[0])
    c.wartet()
    fuehrt = c.macht(satz="Er bleibt erhalten.")
    o.is_asked = True
    e = fertig(*auftrag(h, "Was ist der Drehimpuls?"))
    fuehrt.join(5)
    assert e.text == "Er bleibt erhalten." and [z["ergebnis"] for z in ereignisse(p, "voraus")] == ["genutzt"] and "UNTERLAGEN" not in texte(c.ergebnisse[0])  # nichts doppelt


@pytest.mark.parametrize("weiter, gefragt, grund", [(True, False, "der Ordner gehört nicht dazu"), (False, True, "der Ordner fehlt")])
def test_ein_anderer_auftrag_sieht_die_unterlagen_nie_und_die_frage_dazu_immer(bau, tmp_path, weiter, gefragt, grund):
    h, w, p = bau()
    o = mit_ordner(w, tmp_path, weiter)
    assert h.think_ahead()
    c = Claude(h, h.prozesse[0])
    c.wartet()
    o.is_asked = gefragt
    f, aus = auftrag(h, "Was ist der Drehimpuls?" if gefragt else "Schreib Tim, dass ich später komme")
    c.thread.join(5)
    assert c.ergebnisse[0]["isError"]
    bis(lambda: any(q.geschickt.is_set() and q is not c.p for q in h.prozesse))
    neu = next(q for q in h.prozesse if q.geschickt.is_set() and q is not c.p)
    assert ("Drehimpuls bleibt" in str(neu.bekam)) == gefragt and "cache_control" not in str(neu.bekam[0][1:])
    Claude(h, neu).fertig()
    assert fertig(f, aus).kind == "fertig" and [z["grund"] for z in ereignisse(p, "voraus")] == [grund]


@pytest.mark.parametrize("meldung, danach", [("API Error: 400 messages.0.content.0.cache_control.ttl: a ttl='1h' cache_control block must not come after a ttl='5m' cache_control block", "5m"),
                                             ("API Error: 400 prompt is too long: 250000 tokens > 200000 maximum", "")])
def test_lehnt_die_schnittstelle_den_ordner_ab_antwortet_er_trotzdem(bau, tmp_path, meldung, danach):
    h, w, p = bau(reserve=False)
    o = mit_ordner(w, tmp_path)
    o.is_asked = True
    f, aus = auftrag(h, "Was ist der Drehimpuls?")
    bis(lambda: h.prozesse[0].geschickt.is_set())
    assert "Drehimpuls bleibt" in h.prozesse[0].bekam[0][0]["text"]
    h.prozesse[0].zeile(type="result", subtype="success", is_error=True, result=meldung)
    bis(lambda: any(q.geschickt.is_set() for q in h.prozesse[1:]))
    neu = next(q for q in h.prozesse[1:] if q.geschickt.is_set())
    assert "Zuerst `ordner` mit suche" in str(neu.bekam) or "Drehimpuls bleibt" in str(neu.bekam)  # kalt sucht er, vorgewärmt steht er wieder vorne
    Claude(h, neu).fertig("Er bleibt erhalten.")
    e = fertig(f, aus)
    assert e.text == "Er bleibt erhalten." and h._folder_ttl == danach and [z["name"] for z in ereignisse(p, "zusatz_weg")] == ["ordner"]


def test_kalt_sucht_claude_selbst(bau, tmp_path):
    h, w, _ = bau(reserve=False)
    o = mit_ordner(w, tmp_path)
    o.is_asked = True
    h.discard()
    _, q = gib(h, "Was ist der Drehimpuls?")
    assert not q.takes_stream and "Zuerst `ordner` mit suche" in q.text() and "steht am Anfang" not in q.text()
