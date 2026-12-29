"""Was ist ein Ziel, was tat der Handgriff, und wann ist die Runde aus: die Fälle, in denen er sich irrte."""
import random

import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.safety.gatekeeper import Target
from morph.reflex.reflex_language import Program
from morph.reflex.reflex_effect import Effect

JEDES = 'while True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n    warte_bis("feld", 0.2)'
ROT, BLAU = (220, 40, 40), (40, 90, 230)


class Ziele(sw.Welt):
    """Rote Punkte, einer nach dem andern; nach `runde` Treffern ist es aus, und in der Mitte steht ein Knopf mit Aufschrift für die nächste Runde. knopf: Windows kennt ihn als Knopf. zierde: Überschriften, die nie etwas tun."""
    titel_ = "Spiel - Google Chrome"

    def __init__(self, runde=12, knopf=False, zierde=0, langsam=0.03, verloren=0, bunt=(ROT,)):
        super().__init__()
        self.run_round, self.knopf, self.zierde, self.langsam, self.verloren, self.bunt, self.w = runde, knopf, zierde, langsam, verloren, bunt, random.Random(3)
        self.richtig = self.falsch = self.neue = self.auf_knopf = 0
        self.aus, self.ab, self.folgt = False, 0.0, None
        self._new()

    def _new(self): self.x, self.y = self.w.randrange(150, 850), self.w.randrange(230, 560)

    def weiter(self):
        if self.folgt is not None and self.clock() >= self.folgt:
            self.folgt = None
            self.richtig += 1
            self.aus = self.richtig % self.run_round == 0
            self._new()

    def clicked(self, x, y):
        self.weiter()
        if self.aus:
            if 400 <= x < 600 and 320 <= y < 380:
                self.auf_knopf, self.neue, self.aus = self.auf_knopf + 1, self.neue + 1, False
            return
        if max(abs(x - self.x), abs(y - self.y)) > 14 or self.folgt is not None:
            self.falsch += 1
        elif self.verloren:
            self.verloren -= 1
        else:
            self.folgt = self.clock() + self.langsam

    def target_at(self, x, y):
        x, y = x - self.f[0], y - self.f[1]
        return Target(self.prozess_, self.titel_, "Neue Runde", "button") if self.knopf and self.aus and 400 <= x < 600 and 320 <= y < 380 else super().target_at(x, y)

    def bild(self):
        b = np.full((700, 1000, 3), 250, np.uint8)
        for i in range(self.zierde):
            for j in range(9):  # wie Buchstaben: schmale Striche
                b[120:150, 150 + 180 * i + 12 * j:157 + 180 * i + 12 * j] = 60
        if self.aus:
            b[320:380, 400:600] = BLAU
            for j in range(9):
                b[338:362, 440 + 14 * j:447 + 14 * j] = 255
        else:
            b[self.y - 12:self.y + 12, self.x - 12:self.x + 12] = self.bunt[self.richtig // 4 % len(self.bunt)]
        return b


def lauf(w, quelle=JEDES, sekunden=8.0):
    felder = {"feld": R.Field("feld", "stelle", 100, 100, 800, 500)}
    return R.Run(w, w.window(7), felder, Program(quelle, R.ABILITIES, felder), w.rules, lambda: False, at_most_s=sekunden)


@pytest.mark.parametrize("knopf", [True, False])
@pytest.mark.parametrize("runde", [3, 12])
def test_weiss_er_wie_ziele_aussehen_drueckt_er_nie_den_knopf_fuer_eine_neue_runde(knopf, runde):
    """Ein gemerkter Reflex kennt seine Ziele schon vor dem ersten Treffer. Der Knopf ist einer für Windows, oder nur gemalt."""
    w = Ziele(runde, knopf)
    einer = lauf(w)
    einer.knows([[list(ROT)], 24.0])
    v = einer.execute()
    assert w.richtig == runde and w.auf_knopf == 0 and w.falsch == 0, v


@pytest.mark.parametrize("knopf", [True, False])
def test_auch_mit_ziel_in_vielen_farben_nicht(knopf):
    w = Ziele(16, knopf, bunt=(ROT, (30, 160, 70), (240, 180, 20), (150, 60, 200)))
    v = lauf(w, sekunden=12).execute()
    assert w.richtig == 16 and w.auf_knopf == 0, v


def test_ging_der_erste_klick_verloren_versucht_er_das_ziel_nochmals():
    """Vier Überschriften stehen daneben. Ein einziger Fehlschlag macht das Ziel nicht zu einem, das nicht wirkt."""
    w = Ziele(1000, zierde=4, verloren=1)
    v = lauf(w, sekunden=6).execute()
    assert w.richtig > 20 and v.ending == "zeit", v


def test_antwortet_die_seite_langsam_gilt_der_erste_klick_nicht_als_verloren():
    w = Ziele(1000, zierde=4, langsam=0.45)
    v = lauf(w, sekunden=12).execute()
    assert w.richtig > 10 and v.ending == "zeit", v


def test_zweimal_auf_dasselbe_ziel_ist_ein_treffer():
    einfach, doppelt = Ziele(1000), Ziele(1000)
    a = lauf(einfach, 'while True:\n    f = flecken("feld", (220, 40, 40))\n    if f:\n        klick(f[0])\n    warte(0.1)', 3).execute()
    b = lauf(doppelt, 'while True:\n    f = flecken("feld", (220, 40, 40))\n    if f:\n        klick(f[0])\n        klick(f[0])\n        klick(f[0])\n    warte(0.1)', 3).execute()
    assert abs(a.effective - einfach.richtig) <= 1 and abs(b.effective - doppelt.richtig) <= 1


def test_blinkt_daneben_etwas_zaehlt_trotzdem_was_seine_taste_bewegt():
    """Seine Figur ändert bei jedem Griff zwei Blöcke, daneben blinkt eine Anzeige von zehn, dauernd."""
    w, t, figur = Effect(), 0.0, 0

    def bild():
        b = np.full((330, 330, 3), 200, np.uint8)
        if int(t / 0.05) % 2:
            b[20:60, 200:300] = 20
        x = 40 + 18 * (figur % 10)
        b[220:235, x:x + 18] = (200, 0, 0)
        return b
    for _ in range(4):
        w.see(bild(), t, 0.35)
        t += 0.05
    for _ in range(R.TESTS):
        w.hand("taste space", t - 0.03)
        figur += 1
        for _ in range(3):
            w.see(bild(), t, 0.35)
            t += 0.05
    assert w.controls["taste space"][0] == R.TESTS
    if not w.check("taste space"):
        w.keep_still(True)
        for _ in range(8):
            w.see(bild(), t, 0.35)
            t += 0.05
        w.keep_still(False, "taste space")
    assert w.controls["taste space"][:2] == [R.TESTS, 0]
    w.hand("taste space", t - 0.03)  # und von jetzt an zählt das Blinken allein nicht mehr
    for _ in range(12):
        w.see(bild(), t, 0.35)
        t += 0.05
    assert w.controls["taste space"][:2] == [R.TESTS, 1]


class Folge(sw.Welt):
    """Neun Felder. Einige leuchten nacheinander kurz auf, dann ist der Spieler dran: dieselbe Reihenfolge. Stimmt sie, kommt eine längere."""
    titel_, HELL, DUNKEL = "Spiel - Google Chrome", (250, 220, 60), (60, 70, 90)

    def __init__(self, an=0.35):
        super().__init__()
        self.an, self.w, self.stufe, self.fehler, self.blitz = an, random.Random(5), 0, 0, (-1, 0.0)
        self._new()

    def _new(self):
        self.stufe += 1
        self.folge = [self.w.randrange(9) for _ in range(self.stufe + 2)]
        self.ab, self.nun = self.clock() + 0.8, 0

    def _zeigt(self):
        i, rest = divmod(self.clock() - self.ab, 1.4 * self.an)
        return self.folge[int(i)] if 0 <= i < len(self.folge) and rest < self.an else -1

    def clicked(self, x, y):
        k = int(x - 300) // 130 + 3 * (int(y - 150) // 130)
        if self.clock() < self.ab + 1.4 * self.an * len(self.folge):
            return
        self.blitz = k, self.clock() + 0.15
        if k != self.folge[self.nun]:
            self.fehler += 1
            return self._new()
        self.nun += 1
        if self.nun == len(self.folge):
            self._new()

    def bild(self):
        b = np.full((700, 1000, 3), 30, np.uint8)
        zeigt, (blitz, bis) = self._zeigt(), self.blitz
        for k in range(9):
            x, y = 300 + 130 * (k % 3), 150 + 130 * (k // 3)
            b[y + 5:y + 125, x + 5:x + 125] = self.HELL if k == zeigt or k == blitz and self.clock() < bis else self.DUNKEL
        return b


def test_was_ein_spiel_vormacht_merkt_sich_das_programm_selbst():
    """Mit einzelnen Bildschirmfotos war das zu langsam (24.12.2026). Zuschauen, bis eine Weile nichts mehr leuchtet, dann wiederholen."""
    w = Folge()
    felder = {"feld": R.Field("feld", "raster", 300, 150, 390, 390, 3, 3)}
    quelle = """
def leuchtet():
    for z in range(3):
        for s in range(3):
            if aehnlich(farbe("feld", s, z), (250, 220, 60)):
                return (s, z)
    return None

while True:
    gesehen, zuletzt, still = [], None, zeit()
    while not gesehen or zeit() - still < 0.6:
        jetzt = leuchtet()
        if jetzt != zuletzt and jetzt:
            gesehen.append(jetzt)
        if jetzt:
            still = zeit()
        zuletzt = jetzt
        warte_neu("feld", 0.1)
    for s, z in gesehen:
        klick("feld", s, z)
        warte(0.2)
"""
    v = R.Run(w, w.window(7), felder, Program(quelle, R.ABILITIES, felder), w.rules, lambda: False, at_most_s=30).execute()
    assert w.stufe >= 4 and w.fehler == 0 and v.ending == "zeit", (w.stufe, w.fehler, v)


def test_tasten_der_reihe_nach_ohne_hinzusehen_sind_kein_gelernter_reflex():
    """Das echte Claude steuerte eine Figur mit halte("w", 0.05), einmal je Aufruf, und jedes davon hiess gelernt (24.12.2026)."""
    from test_reflex_ueben import GANZ, Figur, baue
    w = Figur()
    r, wz, _ = baue(w)
    gefeiert = []
    r.on_learned = lambda x, versuche, sonst: bool(gefeiert.append(1)) or True
    text = wz.do("sofort", "Laufen", programm='halte("d", 0.5)\nhalte("s", 0.2)')
    assert w.place[0] > 400 and not r.all_reflexes and not gefeiert and "sieht nicht hin" in text and "steuere(" in text and "Das kann er" not in text
    davor = list(w.done)
    text = wz.do("sofort", "Laufen", programm='halte("a", 0.1)')  # beim zweiten Mal läuft es nicht mehr, und die Schleife steht gleich da
    assert w.done == davor and text.startswith("Nicht gelaufen") and R.DECIDE in text and R.STEER in text and R.DECIDE in R.TOOL["input_schema"]["properties"]["programm"]["description"]
    text = wz.do("sofort", "Laufen", felder=GANZ, programm='for i in range(9):\n    f = flecken("feld", (30, 90, 200))\n    if f:\n        tasten(["a"] if f[0][0] > 300 else ["d"])\n    warte_neu("feld", 0.1)')
    assert "laufen" in r.all_reflexes and "sieht nicht hin" not in text


def test_tat_er_gar_nichts_steht_da_was_er_wirklich_sah():
    """Das echte Claude suchte Wagen und Paket in zwei Feldern mit derselben Box, ohne Farbe: Beides war dasselbe, und er drückte nie (24.12.2026)."""
    from test_reflex_ueben import Figur, baue
    w = Figur()
    _, wz, _ = baue(w)
    box = {"art": "stelle", "x": 200, "y": 150, "x2": 1000, "y2": 650}
    text = wz.do("sofort", "Laufen", felder=[{"name": "wagen", **box}, {"name": "paket", **box}], hoechstens_s=2, programm='while True:\n    a, b = flecken("wagen"), flecken("paket")\n    if a and b and abs(a[0][0] - b[0][0]) > 8:\n        halte("d", 0.1)\n    warte(0.1)')
    assert "Er griff kein einziges Mal zu" in text and "(30, 90, 200) bei (400, 350), 38 Pixel" in text and "in paket" not in text and "Zwei felder mit derselben Box" in text


@pytest.mark.parametrize("anteil", [0.05, 0.4, 0.53, 0.75, 0.92, 1.0])
def test_eine_genannte_farbe_darf_das_ganze_feld_fuellen(anteil):
    """Mit einem engen Feld, wie der Bericht es rät, füllt das Ziel oft mehr als die Hälfte (24.12.2026: sechs von sieben Programmen lagen darum fest)."""
    b = np.full((500, 600, 3), 245, np.uint8)
    h, s = int(500 * anteil ** .5), int(600 * anteil ** .5)
    b[(500 - h) // 2:(500 + h) // 2, (600 - s) // 2:(600 + s) // 2] = ROT
    (x, y, farbe, g), = R.blobs(b, ROT)
    assert abs(x - 300) <= 2 and abs(y - 250) <= 2 and farbe == ROT and abs(g - max(h, s)) <= 4


def test_zusammenhaengendes_bleibt_eines_und_getrenntes_getrennt():
    b = np.full((400, 600, 3), 245, np.uint8)
    b[50:350, 50:80] = b[50:350, 200:230] = b[320:350, 50:230] = ROT  # ein U
    b[100:130, 110:140] = b[100:130, 300:330] = ROT
    assert sorted(round(g) for *_, g in R.blobs(b, ROT)) == [28, 28, 298]


def test_fuellt_eine_farbe_das_feld_steht_das_da_und_nicht_dass_nichts_da_sei():
    class Voll(sw.Welt):
        titel_ = "Spiel - Google Chrome"

        def bild(self): return np.full((700, 1000, 3), ROT, np.uint8)
    from test_reflex_ueben import baue
    r, wz, _ = baue(Voll())
    text = wz.do("sofort", "Warten", felder=[{"name": "feld", "art": "stelle", "x": 200, "y": 150, "x2": 700, "y2": 550}], programm=JEDES, hoechstens_s=2)
    assert "(220, 40, 40) füllt 100 von 100 des Felds" in text and "nennen Sie diese Farbe" in text and r.gehoert[-1].startswith("Eine Farbe füllt dort fast das ganze Feld.")


def test_wer_fragt_ob_es_besser_geht_hat_das_ueben_verlangt():
    text = R.TOOL["description"]
    assert "ist diese Bitte" in text and "«besser»: tu: ueben" in R.ADDITION
    from test_reflex_ueben import FELD as WO, LANGSAM, Punkte, baue
    r, wz, _ = baue(Punkte())
    wz.do("sofort", "Ziele", felder=WO, programm=LANGSAM.format(w=0.1), hoechstens_s=3)
    r.after_task()
    assert "gleich weiter mit tu: ueben" in wz.do("laufen", "Ziele")
