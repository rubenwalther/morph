"""Bewegliche Ziele (reflexspur.py): vorhalten nach dem gemessenen Tempo, nicht nachklicken, Fehlgriffe ehrlich zählen und beim Vergleich zweier Fassungen mitrechnen."""
import math

import pytest

import aufgabenwelt as aw
import spielwelt as sw
import steuerwelt as st
from dirigent import reflexe as R
from dirigent import reflexmuster as M
from dirigent.reflexspur import Verfolger

GLEICH = lambda a, b: max(abs(p - q) for p, q in zip(a, b)) <= 32  # noqa: E731
GELB = (250, 200, 30)


def test_mit_dem_kurzen_muster_trifft_er_was_umherzieht_und_klickt_nicht_nach():
    """Vorher, mit demselben programm, waren es in 30 s rund 50 Treffer und 570 Fehlgriffe."""
    v, stand, w = st.lauf("scheiben", M.TREFFEN, 12.0)
    assert w.richtig > 50 and w.falsch <= 0.1 * w.richtig, (w.richtig, w.falsch)
    assert abs(v.gewirkt - w.richtig) <= 0.1 * w.richtig and -3 <= v.fehl - w.falsch <= 0.05 * w.richtig and v.messbar, (v.gewirkt, w.richtig, v.fehl, w.falsch)  # gezählt ist, was wirklich war, im Zweifel zu seinen Ungunsten (28 Läufe: 1 zu wenig bis 7 zu viel von 225); zog ein anderes darüber, zählt es nicht
    assert "von selbst vor" in v.diagnose() or "px_s" not in v.mass


def test_nimmt_das_spiel_gar_keine_klicks_an_merkt_er_dass_alles_danebengeht():
    class Taub(st.Scheiben):
        def getroffen(self, x, y, jetzt): self.daneben(jetzt)
    v, stand, w = st.lauf("t", M.TREFFEN, 20.0, spiele={"t": Taub})
    assert v.fehl >= 10 and (v.gewirkt or 0) <= 0.05 * v.fehl and not R.Reflexe.ging(v), (v.ende, v.gewirkt, v.fehl, w.falsch)


@pytest.mark.parametrize("name", ["raster", "kreise"])
def test_was_still_liegt_wird_nie_fuer_etwas_ziehendes_gehalten(name):
    v, stand, _ = aw.lauf(name, aw.NEU[name], 6.0)
    assert stand["falsch"] <= 3 and v.mass.get("vorgehalten", [0, 0])[1] == 0


@pytest.mark.parametrize("weg", [
    [(0.0, 493, 631), (0.069, 502, 615), (0.102, 502, 614), (0.138, 502, 614), (0.172, 503, 615), (0.205, 503, 614)],
    [(0.0, 493, 631), (0.131, 502, 614), (0.165, 502, 615), (0.198, 502, 614), (0.231, 502, 614)],
    [(0.0, 264, 444), (0.177, 249, 459), (0.212, 250, 458), (0.247, 250, 459), (0.280, 249, 459)]])
def test_ein_neues_ziel_gleich_neben_dem_alten_zieht_nicht(weg):
    """So stand es in wirklichen Läufen da: ein Sprung, danach ein Pixel hin und her. Er hielt darauf vor und griff daneben."""
    v = Verfolger(GLEICH)
    for um, x, y in weg:
        v.sieh(1 + um, [(x, y, GELB, 52)])
        assert not v.zieht(v.finde(x, y)) and not v.sah_ziehen, um
    langsam = Verfolger(GLEICH)
    for i in range(12):  # dreissig Pixel je Sekunde, auf ganze gerundet: Das zieht wirklich
        x = round(100 + 30 * 0.034 * i)
        langsam.sieh(1 + 0.034 * i, [(x, 200, GELB, 52)])
    assert langsam.finde(x, 200).v[0] == pytest.approx(30, abs=8)


def test_kommen_die_bilder_schnell_genuegen_drei_um_zu_wissen_dass_etwas_zieht():
    """Ein Klick auf etwas scheinbar Stillstehendes vergisst dessen Spur. Verlangte er immer vier Bilder, käme der Beweis kaum zustande, und er griffe geworfenen Zielen hundertmal hinterher."""
    def ab_wann(abstand):
        v = Verfolger(GLEICH)
        for i in range(8):
            v.sieh(1 + abstand * i, [(100 + 400 * abstand * i, 200, GELB, 40)])
            if v.sah_ziehen:
                return i + 1
    assert ab_wann(0.034) == 3 and ab_wann(0.1) == 4  # kommen sie langsam, liegen auch drei neue Ziele einmal zufällig in einer Reihe


def test_die_spur_kennt_tempo_abprallen_und_wer_neu_ist():
    v = Verfolger(GLEICH)
    for i in range(5):
        v.sieh(1 + 0.03 * i, [(100 + 9 * i, 200, GELB, 28), (400, 300, GELB, 28)])
    zieht, still = v.finde(136, 200), v.finde(400, 300)
    assert v.zieht(zieht) and not v.zieht(still) and zieht.v[0] == pytest.approx(300, abs=20)
    x, y = v.ziele(zieht, 1.12 + 0.05, 0.02, (0, 0, 900, 600))
    assert x == pytest.approx(136 + 300 * 0.07, abs=3) and y == pytest.approx(200, abs=1)
    x, _ = v.ziele(zieht, 1.12 + 0.05, 0.02, (0, 0, 160, 600))  # der Rand des Felds: Dort prallt es ab
    assert x < 147
    v.sieh(1.15, [(127, 200, GELB, 28), (400, 300, GELB, 28)])  # umgekehrt
    v.sieh(1.18, [(118, 200, GELB, 28), (400, 300, GELB, 28)])
    assert v.finde(118, 200) is zieht and zieht.v[0] < -200


def test_nach_dem_klick_gilt_es_als_dasselbe_bis_feststeht_ob_er_traf():
    v, urteile = Verfolger(GLEICH), []
    sieh = lambda um, *orte: v.sieh(um, [(x, 200, GELB, 28) for x in orte], lambda k, traf, um: urteile.append((k["name"], traf)))  # noqa: E731
    for i in range(4):
        sieh(1 + 0.03 * i, 100 + 9 * i, 500 - 9 * i)
    a, b = v.finde(127, 200), v.finde(473, 200)
    v.geklickt(a, 1.10, 0.02, name="a")
    v.geklickt(b, 1.10, 0.02, name="b")
    sieh(1.12, 136, 464)
    assert v.schon(136, 200) and v.schon(464, 200) and not urteile  # noch zeigt die Seite vielleicht das Alte
    sieh(1.15, 145)
    assert urteile == [("b", True)] and v.schon(145, 200)
    for i in range(8):
        sieh(1.18 + 0.03 * i, 154 + 9 * i)
    assert urteile == [("b", True), ("a", False)] and not v.schon(154 + 9 * 7, 200) and (v.getroffen, v.daneben) == (1, 1)


def test_ein_neues_ziel_gleich_neben_dem_alten_ist_kein_ziehendes():
    v = Verfolger(GLEICH)
    v.sieh(1.0, [(100, 100, GELB, 28)])
    v.vergiss(100, 100)
    v.sieh(1.03, [(112, 108, GELB, 28)])
    assert not v.zieht(v.finde(112, 108)) and v.finde(112, 108).bilder == 1
    v.sieh(1.06, [(122, 100, GELB, 28)])  # auch ohne zu wissen, dass das alte weg ist, genügt ein Sprung nicht
    assert not v.zieht(v.finde(122, 100))


def test_fehlgriffe_zaehlen_beim_vergleich_zweier_fassungen_mit():
    b = lambda punkte, ja, nein, **mehr: R.Bogen("zeit", sekunden=20, punkte=punkte, gewirkt=ja, fehl=nein, haende=ja + nein, **mehr)  # noqa: E731
    sauber, wild = b(50, 50, 2), b(55, 55, 128)
    assert R.Reflexe._besser(sauber, wild) and not R.Reflexe._besser(wild, sauber)  # das Spiel zählt sie nicht, er schon
    for x in (sauber, wild):
        x.ergebnis, x.gelesen = x.punkte, True
    assert R.Reflexe._mehr(sauber, wild) and R.Reflexe._bester([wild, sauber]) is sauber
    assert R.Reflexe._mehr(b(90, 90, 40, ergebnis=90), b(50, 50, 0, ergebnis=50)) and R.Reflexe._mehr(wild, sauber, ziel=100)  # viel besser bleibt besser, und nannte der Nutzer eine Zahl, gilt die
    r = R.Reflexe(None, lambda: sw.Welt())
    alt = {"name": "x", "programm": "a", "urteil": "", "ergebnis": 55, "daneben": 0.7, "frueher": [{"programm": "b", "urteil": "", "ergebnis": 50, "daneben": 0.04}]}
    r.alle["x"] = alt
    assert r._waehle("x") and r.alle["x"]["programm"] == "b"


def test_was_eben_erst_hereinkommt_prallt_nicht_ab():
    """Zu sehen ist nur ein Teil davon, seine Mitte liegt darum näher am Rand, als ein ganzes Ziel es je wäre. Er hielt das für Abprallen und klickte einen halben Durchmesser daneben, bei jedem zweiten neuen."""
    v = Verfolger(GLEICH)
    v.sieh(1.0, [(300, 593, GELB, 32), (500, 300, GELB, 32)])
    assert v.ziele(v.finde(300, 593), 1.05, 0.02, (0, 0, 900, 600)) == (300, 593)
    for i in range(1, 5):
        v.sieh(1.0 + 0.03 * i, [(300, 593 - 3 * i, GELB, 32), (500, 300 + 60 * i, GELB, 32)])
    assert v.ziele(v.finde(300, 581), 1.17, 0.02, (0, 0, 900, 600))[1] < 581
    assert v.ziele(v.finde(500, 540), 1.17, 0.02, (0, 0, 900, 600))[1] < 584  # das andere ist ganz da: Das prallt ab


class Ballone(st.Spiel):
    """Grosse Ziele, die gemächlich von unten hereinkommen. Eine Frage an Windows dauert so lange wie ein, zwei Fotos."""
    R_, uia_s = 16, 0.045

    def neu(self): self.da = [self._einer(self.w.uniform(100, 580)) for _ in range(4)]
    def _einer(self, y): return [self.w.uniform(60, self.B - 60), y, self.w.uniform(50, 120)]

    def schritt(self, dt):
        for i, s in enumerate(self.da):
            s[1] -= s[2] * dt
            if s[1] < -20:
                self.da[i] = self._einer(self.H + 18)

    def lage_bei(self, x, y):
        self.gefragt = getattr(self, "gefragt", 0) + 1
        self.schlafe(self.uia_s)
        return super().lage_bei(x, y)

    def getroffen(self, x, y, jetzt):
        i = next((i for i, s in enumerate(self.da) if math.hypot(x - s[0], y - s[1]) <= self.R_), None)
        if i is None:
            return self.daneben(jetzt)
        self.richtig, self.punkte, self.da[i] = self.richtig + 1, self.punkte + 1, self._einer(self.H + 18)

    def dinge(self): return tuple(("rund", s[0], s[1], 2 * self.R_, 2 * self.R_, st.ZIEL) for s in self.da)


@pytest.mark.parametrize("saat", [1, 2])
def test_grosse_gemaechliche_ziele_kosten_nicht_bei_jedem_klick_eine_frage(saat):
    """Der vorausgerechnete Ort lag im Bild fast immer auf der Kante des Ziels, und dort galt nicht mehr, was Windows eben sagte: 50 ms je Klick statt 1 bis 14, und ein Drittel weniger Treffer als ganz ohne Vorhalten."""
    v, stand, w = st.lauf("Ballone", M.TREFFEN, 12.0, spiele={"Ballone": Ballone}, saat=saat)
    klicks = w.richtig + w.falsch
    assert w.falsch <= 0.12 * klicks and klicks >= 70 and w.gefragt <= 0.5 * klicks, (w.richtig, w.falsch, w.gefragt)
