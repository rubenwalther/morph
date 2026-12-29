"""Er bleibt dran, sagt nur, was gemessen ist, und merkt, wenn die Partie aus ist (24.12.2026, ein Spiel mit Steuern, Wachsen und Sterben: 60 Sekunden mit Tasten ins Leere, und danach hiess es gelernt)."""
import numpy as np
import pytest

from morph.safety.gatekeeper import Target
from test_reflex_erkunden import Teilt
from test_reflex_ueben import FELD, GANZ, LANGSAM, Figur, Punkte, baue, ueb

LENKT = 'while True:\n    f = flecken("feld", (30, 90, 200))\n    if f:\n        tasten(["d"] if int(zeit() * 2) % 2 else ["a"])\n    warte_neu("feld", 0.05)'


class Flimmert(Figur):
    """Im ganzen Fenster flimmert alles: Ob eine Taste etwas tut, ist nicht zu sehen."""
    def bild(self):
        self.weiter()
        return np.random.default_rng(int(self.clock() * 60)).integers(0, 255, (70, 100, 3), np.uint8).repeat(10, axis=0).repeat(10, axis=1)


KLEIN = [{"name": "ich", "art": "stelle", "x": 500, "y": 300, "x2": 620, "y2": 420}]
TIPPT = 'while True:\n    c = farbe("ich")\n    taste("w" if c[0] > 100 else "space")\n    warte(0.05)'


def test_ohne_gemessene_wirkung_ist_nichts_gelernt_und_ein_kleines_feld_bricht_nach_sekunden_ab():
    w = Flimmert()
    r, wz, _ = baue(w)
    gefeiert = []
    r.on_learned = lambda x, versuche, sonst: bool(gefeiert.append(1)) or True
    text = wz.do("sofort", "Fliegen", felder=KLEIN, programm=TIPPT, hoechstens_s=60)
    assert "GEMESSEN IST NICHTS" in text and "Er sieht nur 124 mal 124 Pixel" in text and "Das kann er" not in text and "Das genügt noch nicht" in text
    assert not r.all_reflexes and not gefeiert and r._at_once_runs[1][-1].seconds < 7
    assert "genügte nicht" in r.go_on()  # hört Claude jetzt auf, geht es trotzdem weiter
    text = wz.do("ueben", "Fliegen", felder=KLEIN, programm=TIPPT, gut="weiter zu fliegen", hoechstens_s=60)
    assert "Das zählt nicht als Versuch" in text and not r.practising["versuche"]


def test_auch_ein_grosses_feld_ohne_messung_heisst_nicht_gelernt_ausser_der_nutzer_sagt_es():
    w = Flimmert()
    r, wz, _ = baue(w)
    gefeiert = []
    r.on_learned = lambda x, versuche, sonst: bool(gefeiert.append(1)) or True
    text = wz.do("sofort", "Fliegen", felder=[{**GANZ[0], "name": "ich"}], programm=TIPPT, hoechstens_s=8)
    assert r._at_once_runs[1][-1].seconds > 7.9 and "GEMESSEN IST NICHTS" in text and not r.all_reflexes and not gefeiert
    assert "Gemerkt" in wz.do("ergebnis", "Fliegen", urteil="gut") and r.all_reflexes["fliegen"]["kann"] and gefeiert


class Stirbt(Teilt):
    """Nach fünf Sekunden ist die Partie aus: Die Figur steht, ringsum zieht alles weiter, und mitten im Fenster liegt ein Knopf."""
    def __init__(self):
        super().__init__()
        self.beginnt, self.partien, self.gedrueckt = self.clock(), 1, 0

    def _aus(self): return self.clock() - self.beginnt > 5

    def weiter(self):
        if not self._aus():
            super().weiter()

    def target_at(self, x, y):
        da = self._aus() and 380 <= x - self.f[0] < 620 and 290 <= y - self.f[1] < 360
        return Target(self.prozess_, self.titel_, "Nochmal", "button") if da else super().target_at(x, y)

    def clicked(self, x, y):
        self.gedrueckt += 1
        if self._aus() and 380 <= x < 620 and 290 <= y < 360:
            self.beginnt, self.partien, self.place = self.clock(), self.partien + 1, [300.0, 300.0]

    def bild(self):
        b = super().bild()
        if self._aus():
            b[290:360, 380:620] = (60, 60, 60)
            b[315:335, 420:580:8] = 255
        return b


def test_ist_die_partie_aus_hoert_er_auf_und_beginnt_die_naechste_runde_selbst():
    w = Stirbt()
    r, wz, _ = baue(w)
    text = ueb(wz, LENKT, GANZ, gut="länger zu leben", hoechstens_s=60)
    assert "Mitten im Spielfeld steht jetzt ein Knopf" in text and r.practising["versuche"][0].seconds < 9.5 and "start brauchen Sie nicht" in text and w.gedrueckt == 0
    text = ueb(wz, LENKT.replace("0.05", "0.06"), hoechstens_s=60)
    assert w.partien == 2 and w.gedrueckt == 1 and len(r.practising["versuche"]) == 2 and 4 < r.practising["versuche"][1].seconds < 9.5
    w.beginnt, w.partien = w.clock(), 3  # diesmal drückte Claude ihn selbst: Dann klickt er nicht mitten ins laufende Spiel
    ueb(wz, LENKT.replace("0.05", "0.07"), hoechstens_s=60)
    assert w.gedrueckt == 1 and w.partien == 3 and len(r.practising["versuche"]) == 3


def test_ein_knopf_der_schon_immer_da_war_beendet_nichts():
    w = Teilt()
    w.target_at = lambda x, y: Target(w.prozess_, w.titel_, "Menü", "button")
    r, wz, _ = baue(w)
    ueb(wz, LENKT, GANZ, gut="weiter zu kommen", hoechstens_s=9)
    assert r.practising["versuche"][0].ending == "zeit" and r.practising["versuche"][0].seconds > 8.9


def test_was_besser_wurde_sagt_er_kurz_und_sonst_nichts():
    w = Punkte()
    r, wz, _ = baue(w)
    zaehlt = 'n = 0\nwhile True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n        n = n + 3\n        punkte(n)\n    warte({w})'
    ueb(wz, zaehlt.format(w=0.6), gut="mehr zu treffen", hoechstens_s=8, einheit="Punkte")
    n = len(r.gehoert)
    ueb(wz, zaehlt.format(w=0.1), hoechstens_s=8)
    assert len(r.gehoert) == n + 1 and r.gehoert[-1].startswith("Das war besser: ") and " statt " in r.gehoert[-1]
    ueb(wz, zaehlt.format(w=0.5), hoechstens_s=8)
    assert len(r.gehoert) == n + 1


def test_sagt_der_nutzer_etwas_gilt_es_ab_der_naechsten_runde_und_nicht_erst_nach_minuten():
    w = Punkte()
    r, wz, _ = baue(w)
    ab = w.clock()
    wz.tools.user.interjection_waits = lambda: w.clock() - ab > 12
    text = ueb(wz, LANGSAM.format(w=0.1).replace("while True:", "n = 0\nwhile True:\n    n = n + 2.5\n    punkte(n)"), gut="mehr zu treffen", hoechstens_s=60)
    assert w.clock() - ab < 17 and "Der Nutzer sagte währenddessen etwas" in text and len(r.practising["versuche"]) == 1
    from test_reflex_drehen import P
    w = Punkte()
    r, wz, _ = baue(w)
    ab = w.clock()
    wz.tools.user.interjection_waits = lambda: w.clock() - ab > 30
    text = ueb(wz, P, gut="schneller zu treffen", hoechstens_s=10)
    assert w.clock() - ab < 40 and "Der Nutzer sagte etwas: Es steht dabei und gilt ab jetzt" in text


class Sprintet(Figur):
    """Die Leertaste tut nur etwas, während die Figur läuft: Sie springt ein Stück weiter."""
    def key(self, kombi):
        if kombi == "space" and (d := ("d" in self.held_keys) - ("a" in self.held_keys)):
            self.place[0] = min(max(self.place[0] + 180 * d, 40), 900)


def test_eine_faehigkeit_die_nur_in_bewegung_wirkt_findet_er_auch():
    w = Sprintet()
    w.place = [450.0, 300.0]
    r, wz, _ = baue(w)
    r.explores = True
    text = ueb(wz, LENKT, GANZ, gut="weiter zu kommen", hoechstens_s=3)
    assert "space: während er a oder d hält, " in text and "zieht" in text.split("space: ")[1][:120] and not w.held_keys
