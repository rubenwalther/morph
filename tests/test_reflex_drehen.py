"""An den Zahlen eines Programms dreht Morph selbst (reflexdrehen): kurze Abschnitte, abwechselnd mit dem besten, und erst zweimal besser ist besser."""
import random

import pytest

from morph.reflex import reflex_tuning as D, reflexes as R
from test_reflex_mass import FELD_OBEN, Waechst
from test_reflex_ueben import FELD, Punkte, baue, ueb

P = 'pause = stell("pause", 0.6, 0.05, 1.0)\nwhile True:\n    f = flecken("feld", (240, 150, 40))\n    if f:\n        klick(f[0])\n        warte(pause)\n    else:\n        warte(0.01)'


def test_er_findet_die_zahlen_im_programm_und_schreibt_neue_hinein():
    q = 'ä = "ü"; a = stell("abstand", 120, 40, 300)\nx = a * stell("vör", -0.1, -1, 0.5) + stell("frei", a, 0, 1) + stell("zwei", 1, 0, 2) + stell("zwei", 1, 0, 2) + stell("weit", 9, 0, 5)'
    assert [(s.name, s.value, s.is_whole) for s in D.dials(q)] == [("abstand", 120, True), ("vör", -0.1, False)]  # ein gerechneter Wert, ein Name zweimal, ein Wert ausserhalb: nicht
    neu = D.with_values(q, {"abstand": 185, "vör": 0.25})
    assert 'stell("abstand", 185, 40, 300)' in neu and 'stell("vör", 0.25, -1, 0.5)' in neu and neu.count("\n") == 1 and neu.startswith('ä = "ü"')
    assert not D.dials("x = = 1") and D.with_values("x = 1", {"a": 2}) == "x = 1"


@pytest.mark.parametrize("rauschen, wenigstens", [(0.0, 8.0), (0.25, 6.3)])
def test_die_suche_wird_besser_und_faellt_nicht_auf_zufall_herein(rauschen, wenigstens):
    """Das Beste liegt bei 230 und 0.3 und brächte 10; am Anfang sind es 4.2. Dazu wird das Spiel mit der Zeit leichter."""
    def wahr(v): return 10 - 8 * abs(v["abstand"] - 230) / 260 - 6 * abs(v["vor"] - 0.3) / 0.5
    enden = []
    for saat in range(200):
        w, s = random.Random(saat), D.Search(D.dials('stell("abstand", 120, 40, 300)\nstell("vor", 0.1, 0, 0.5)'))
        for t in range(24):
            if (v := s.next_values()) is None:
                break
            s.measured(wahr(v) * (1 + 0.05 * t) * max(w.gauss(1, rauschen), 0))
        enden.append(wahr(s.values))
    assert sum(enden) / len(enden) > wenigstens and sum(x < 4.2 for x in enden) <= 4


def test_bringt_keine_zahl_etwas_bleibt_alles_und_einmal_ist_genug_wenn_es_klar_schlechter_ist():
    s, n = D.Search(D.dials('stell("a", 50, 0, 100)')), 0
    while (v := s.next_values()) is not None:
        s.measured(10.0 - abs(v["a"] - 50))
        n += 1
    assert s.values == {"a": 50} and not [x for x in s.results if x[3]] and n < 14


def test_nach_einer_runde_dreht_er_selbst_weiter_und_der_nutzer_sieht_jeden_abschnitt():
    w = Punkte()
    r, wz, _ = baue(w)
    gesendet = []
    r.send = gesendet.append
    text = ueb(wz, P, gut="schneller zu treffen", hoechstens_s=20)
    assert "Morph drehte selbst weiter" in text and "pause 0.6 → " in text and "besser" in text and "Ändern Sie als Nächstes den Ansatz" in text
    neu = D.dials(r.practising["bester"][1])[0].value
    assert neu < 0.4 and f'stell("pause", {neu:g}, 0.05, 1.0)' in text and len(r.practising["versuche"]) == 1 and "Prozent mehr" in r.gehoert[-1]
    balken = [x for x in gesendet if x.get("was") == "versuch"]
    assert len(balken) > 8 and [x["nr"] for x in balken] == list(range(1, len(balken) + 1)) and all(x["abschnitt"] for x in balken[1:])
    assert [len(x["davor"]) for x in gesendet if x.get("was") == "uebt"] == list(range(len(balken))) and any(x["anders"].startswith("pause ") for x in gesendet if x.get("was") == "uebt")
    n = len(balken)
    text = wz.do("ueben", "Ziele")  # ohne programm: nur weiterdrehen
    assert len(r.practising["versuche"]) == 1 and D.dials(r.practising["bester"][1])[0].value <= neu and ("Abschnitte zu 5 s" in text or "Alles ist durchprobiert" in text or "drehte er nicht" in text) and n
    r.finish()
    assert f'stell("pause", {D.dials(r.all_reflexes["ziele"]["programm"])[0].value:g}' in r.all_reflexes["ziele"]["programm"] and D.dials(r.all_reflexes["ziele"]["programm"])[0].value <= neu


def test_mit_einem_stand_zaehlt_der_zuwachs_auch_mitten_im_spiel():
    w = Waechst()
    w._new = lambda: setattr(w, "ziel", (w.w.randrange(80, 600), w.w.randrange(120, 560)))
    r, wz, _ = baue(w)
    text = ueb(wz, 'n = 0\n' + P.replace("while True:", "while True:\n    n = n + 7\n    punkte(n)"), FELD_OBEN, gut="mehr Punkte zu holen", hoechstens_s=12)
    assert "gemessen am Zuwachs je Sekunde (stand)" in text and D.dials(r.practising["bester"][1])[0].value < 0.4


def test_ohne_mass_dreht_er_nicht_und_sagt_was_fehlt():
    r, wz, _ = baue(Punkte())
    zeit = P.replace("while True:", "while True:\n    punkte(int(zeit() * 10))")
    text = ueb(wz, zeit, gut="besser zu werden", hoechstens_s=12)
    assert "An stell(...) drehte er nicht, denn es fehlt ein Mass" in text
    assert "schreiben Sie als stell(" in ueb(wz, P.replace('stell("pause", 0.6, 0.05, 1.0)', "0.4"), gut="besser zu werden", hoechstens_s=5)


def test_stopp_mitten_im_drehen_haelt_alles_an_und_das_beste_bis_dahin_bleibt():
    from morph.tools.errors import Stopped
    w = Punkte()
    r, wz, _ = baue(w)
    ab = w.clock()
    wz.tools.stop.is_set = lambda: w.clock() - ab > 70
    with pytest.raises(Stopped):
        ueb(wz, P, gut="schneller zu treffen", hoechstens_s=10)
    assert w.clock() - ab < 73 and "ziele" in r.all_reflexes and D.dials(r.all_reflexes["ziele"]["programm"])[0].value < 0.6


class Partien(Punkte):
    """Nach 7 Sekunden ist die Partie aus; ein Knopf unten rechts beginnt die nächste."""
    def __init__(self):
        super().__init__()
        self.beginnt, self.partien = self.clock(), 1

    def _aus(self): return self.clock() - self.beginnt > 7

    def clicked(self, x, y):
        if self._aus():
            if 800 <= x < 950 and 500 <= y < 560:
                self.beginnt, self.partien = self.clock(), self.partien + 1
            return
        super().clicked(x, y)

    def bild(self):
        import numpy as np
        if not self._aus():
            return super().bild()
        b = np.full((700, 1000, 3), (24, 28, 34), np.uint8)
        b[500:560, 800:950] = (60, 60, 200)
        b[520:540, 830:920:6] = 255
        return b


def test_ist_die_partie_aus_drueckt_er_vor_dem_naechsten_abschnitt_den_knopf_den_claude_nannte():
    w = Partien()
    r, wz, _ = baue(w)
    text = ueb(wz, P, gut="schneller zu treffen", hoechstens_s=20, start={"x": 975, "y": 580})
    assert w.partien > 5 and "Morph drehte selbst weiter" in text and D.dials(r.practising["bester"][1])[0].value < 0.6
    w = Partien()
    r, wz, _ = baue(w)
    text = ueb(wz, P, gut="schneller zu treffen", hoechstens_s=20)
    assert w.partien == 1 and "er weiss nicht, wo der Knopf für eine neue ist" in text
