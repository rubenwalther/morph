"""Wer etwas steuert, bekommt mit genau demselben Programm einmal 3 und einmal 9 Punkte. «Besser» und «gelernt» heisst es nur, wenn der Unterschied grösser ist, als Zufall erklärt (reflex_chance.py)."""
import random

import pytest

import steuerwelt as st
from morph.reflex import reflex_chance as Z
from morph.reflex.reflexes import Outcome, Reflexes
from test_reflex_partien import feld, werkzeug
from test_reflex_steuern import AUSWEICHEN, SAMMELN


def runde(je, sekunden, was="ziele", kurve=(), steuerte=True):
    """je Partie (wert, Sekunden); die letzte lief noch, als die Zeit um war, wenn sekunden noch übrig sind."""
    partien = [{"s": s, "warum": "aus", "ziele": w if was == "ziele" else None, "um": 0.0} | ({"stand": w} if was == "stand" else {}) for w, s in je]
    if sum(s for _, s in je) >= sekunden:
        partien[-1]["warum"] = ""
    v = Outcome("zeit", seconds=sekunden, curve=list(kurve), games=partien, did_steer=steuerte)
    v.points = Z.average([v])
    return v


def zufaellig(w, verlust_s=12.0, rate=0.4, dauer=60.0):
    je, t = [], 0.0
    while t < dauer - 0.5:
        s = min(max(w.expovariate(1 / verlust_s), 0.5), dauer - t)
        je.append((sum(w.random() < rate * 0.05 for _ in range(int(s / 0.05))), s))
        t += s
    return runde(je, t)


def test_gleich_gute_runden_gelten_fast_nie_als_besser_und_viel_bessere_meistens():
    w = random.Random(4)
    gleich = sum(Z.clearly_better([zufaellig(w)], [zufaellig(w)]) for _ in range(600))
    doppelt = sum(Z.clearly_better([zufaellig(w, rate=0.9)], [zufaellig(w)]) for _ in range(200))
    zaeh = sum(Z.clearly_better([zufaellig(w, verlust_s=60.0) for _ in "ab"], [zufaellig(w, verlust_s=6.0) for _ in "ab"]) for _ in range(100))
    assert gleich <= 12 and doppelt >= 120 and zaeh >= 60, (gleich, doppelt, zaeh)


def test_grosse_punktzahlen_zaehlen_nicht_als_viele_ereignisse():
    """Hundert Punkte je Münze: 3000 gegen 2600 sind vier Münzen mehr, nicht vierhundert."""
    kurve = lambda n: [(float(i), 100.0 * i) for i in range(n + 1)]  # noqa: E731
    a, b = runde([(3000, 60.0)], 60.0, "stand", kurve(30)), runde([(2600, 60.0)], 60.0, "stand", kurve(26))
    assert not Z.clearly_better([a], [b]) and Z.clearly_better([a], [runde([(900, 60.0)], 60.0, "stand", kurve(9))])


def test_wer_oefter_verliert_ist_nicht_besser_weil_er_schneller_sammelt():
    a, b = runde([(6, 5.0)] * 12, 61.0), runde([(5, 30.0)] * 2, 61.0)
    assert a.points > b.points and not Z.clearly_better([a], [b])


def test_ohne_partien_gilt_es_nicht():
    v = Outcome("zeit", "", "", 10.0, 5, {}, [], [], [])
    assert Z.measure(v) == "" and not Z.comparable(v, v)


def uebe(je_runde, programme, basis=False):
    """Wie versuche() zählt, ohne zu spielen."""
    r = Reflexes(None, lambda: None)
    u = {"entwurf": {"ziel": None, "einheit": "Punkte"}, "versuche": [], "alle": [], "bester": None, "basis": basis}
    for v, q in zip(je_runde, programme):
        u["versuche"].append(v)
        u["alle"].append((v, q, {}))
        if u["bester"] is None or r._stays(u, q):
            u["bester"] = u["alle"][-1]
    return r, u


def test_dasselbe_programm_ist_nie_besser_als_es_selbst():
    """«Das war besser: 5.5 statt 3 Punkte», und wortgleich dasselbe Programm brachte in der nächsten Runde 2."""
    r, u = uebe([runde([(3, 20.0)] * 3, 61.0), runde([(40, 61.0)], 60.0)], ["a = 1\nende()", "a = 1  # gleich\n\nende()"])
    assert not r.improved(u) and not r._clearly_better(u, u["alle"][1][1], u["alle"][0][1]) and u["bester"][0] is u["versuche"][0]
    satz = []
    r.say = satz.append
    r.practised(u)
    assert satz and "nicht besser geworden" in satz[0]


def test_eine_richtige_aenderung_geht_nicht_wegen_etwas_pech_verloren():
    """Das Programm, das eine Sorte Hindernisse zusätzlich mied, nahm er wegen 11.2 gegen 11.86 zurück."""
    alt, neu = runde([(12, 9.0)] * 6, 61.0), runde([(11, 9.0)] * 6, 61.0)
    r, u = uebe([alt, neu], ["a()", "b()"])
    assert u["bester"][1] == "b()" and not r.improved(u)
    r, u = uebe([alt, runde([(2, 4.0)] * 15, 61.0)], ["a()", "b()"])
    assert u["bester"][1] == "a()"  # klar schlechter
    r, u = uebe([alt, neu, runde([(9, 9.0)] * 6, 61.0), runde([(7, 9.0)] * 6, 61.0), runde([(6, 9.0)] * 6, 61.0)], ["a()", "b()", "c()", "d()", "e()"])
    assert u["bester"][1] in ("b()", "c()")  # und Schritt für Schritt nach unten geht es auch nicht
    r, u = uebe([alt, neu], ["a()", "b()"], basis=True)
    assert u["bester"][1] == "a()"  # was er schon konnte, ersetzt nur etwas, das wenigstens gleich viel bringt


def test_eine_klare_verbesserung_heisst_weiter_so():
    r, u = uebe([runde([(2, 5.0)] * 12, 61.0), runde([(30, 61.0)], 60.0)], ["a()", "b()"])
    satz = []
    r.say = satz.append
    assert r.improved(u) and "von 2 auf 30" in r.practised(u)
    r, u = uebe([runde([(6, 20.0)] * 3, 61.0), runde([(9, 30.0)] * 2, 61.0)], ["a()", "b()"])
    assert not r.improved(u) and "Das kann noch Zufall sein" in r.practised(u)


@pytest.mark.parametrize("K, programm", [(st.Sammeln, SAMMELN), (st.Ausweichen, AUSWEICHEN)])
def test_vier_runden_mit_demselben_programm_feiert_er_nicht(K, programm):
    class Schwer(K):  # jede Partie anders lang, wie in einem wirklichen Spiel
        def neu(self):
            super().neu()
            self.schluss = self.clock() + self.w.expovariate(1 / 6)

        def schritt(self, dt):
            super().schritt(dt)
            if not self.aus and self.clock() > self.schluss:
                self.verloren()
    w = Schwer(saat=3)
    r, wz, runden = werkzeug(w)
    gelernt = []
    r.on_learned = lambda e, versuche, sonst: gelernt.append(versuche) or True
    for i in range(5):
        text = wz.do("ueben", "Spiel", felder=feld(w), programm=programm + f"  # Runde {i}", vorhaben="wie bisher", hoechstens_s=15)
        if "hören Sie hier auf" in text:
            break
    r.after_task()
    assert not gelernt and not [x for x in r.gehoert if "Das war besser" in x] and "Sagen Sie nicht, er habe etwas gelernt" in text, (r.gehoert, [x["wert"] for x in runden])
    assert len({x["wert"] for x in runden}) > 1 and not any(x["besser"] for x in runden[1:])
