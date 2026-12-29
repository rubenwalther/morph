"""Morph wird selbst besser (24.12.2026: Er hörte nach einem schlechten Versuch auf, behauptete, mehr gehe nicht, und hielt schnelle Klicks ins Leere für Fortschritt). Hier übt jemand, der nichts vom Spiel
weiss, an verschiedenartigen Aufgaben: Ziele anklicken, eine Figur mit Tasten führen, ein Spiel, das nur Tasten oder nur Klicks annimmt. Die Attrappen sind neu und heissen nach nichts."""
import random

import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.reflex.reflex_effect import Effect


class Punkte(sw.Welt):
    """Ziele an zufälligen Orten; nach einem Treffer kommt nach einer Weile das nächste. Daneben läuft eine Uhr, und ein Zähler zählt die Fehlklicks."""
    titel_ = "Ziele - Google Chrome"

    def __init__(self, traege=0.03, saat=1):
        super().__init__()
        self.w, self.traege, self.treffer, self.daneben, self.ab, self.versatz = random.Random(saat), traege, 0, 0, -1e9, (0, 0)
        self._new()

    def _new(self): self.ziel = self.w.randrange(80, 600), self.w.randrange(120, 600)

    def clicked(self, x, y):
        if self.clock() >= self.ab and max(abs(x - self.versatz[0] - self.ziel[0]), abs(y - self.versatz[1] - self.ziel[1])) <= 14:
            self.treffer += 1
            self.ab = self.clock() + self.traege
            self._new()
        else:
            self.daneben += 1

    def quick_click(self, x, y): self.click(x, y, "flink")

    def bild(self):
        b = np.full((700, 1000, 3), (24, 28, 34), np.uint8)
        if self.clock() >= self.ab:
            x, y = self.ziel[0] + self.versatz[0], self.ziel[1] + self.versatz[1]
            b[max(y - 14, 0):y + 14, max(x - 14, 0):x + 14] = (240, 150, 40)
        b[20:60, 700:700 + 8 * (int(self.clock() * 10) % 30)] = 200  # die Uhr
        b[70:110, 700:700 + 6 * (self.daneben % 40)] = (200, 60, 60)
        return b


FELD = [{"name": "feld", "art": "stelle", "x": 110, "y": 160, "x2": 1090, "y2": 740}]
LANGSAM = 'while True:\n    f = flecken("feld", (240, 150, 40))\n    if f:\n        klick(f[0])\n        warte({w})\n    else:\n        warte(0.01)'


def baue(welt):
    gesendet, runden = [], []
    r = R.Reflexes(None, lambda: welt, gesendet.append)
    r.on_round = lambda e, alle: runden.append(dict(alle[-1]))
    r.explores, r.gehoert = False, []  # das Ausprobieren davor prüft test_reflex_erkunden
    r.say = r.gehoert.append
    return r, R.ReflexTool(sw.werkzeuge(welt), r), runden


def ueb(wz, programm, felder=FELD, **mehr): return wz.do("ueben", "Ziele", felder=felder, programm=programm, **mehr)


def test_ohne_eigenes_mass_zaehlt_was_wirkt_und_ins_leere_zaehlt_dagegen():
    w = Punkte()
    r, wz, runden = baue(w)
    text = ueb(wz, LANGSAM.format(w=0.4), hoechstens_s=60)
    assert "Netto" in text and runden[0]["einheit"] == "Treffer je Sekunde" and 1.5 < runden[0]["wert"] < 3 and "Üben Sie jetzt gleich weiter" in text
    ab = w.clock()
    text = ueb(wz, 'while True:\n    klick(130 + 9 * int(zeit() * 100 % 90), 300)\n    warte(0.01)')  # sehr schnell, fast immer ins Leere
    assert w.clock() - ab < 4 and "zählt nicht als Versuch" in text and "Ohne jede Wirkung: klick" in text and len(runden) == 1  # gleich angehalten, und es verdrängt nichts
    ueb(wz, LANGSAM.format(w=0.15), vorhaben="Ich warte nur noch halb so lange")
    assert runden[1]["besser"] and runden[1]["wert"] > 1.5 * runden[0]["wert"] and runden[1]["beste"] == runden[1]["wert"] and r.gehoert[1] == "Ich übe jetzt «Ziele» und zähle, was jede Runde bringt." and r.gehoert[2:] == [f"Das war besser: {runden[1]['wert']:g} statt {runden[0]['wert']:g} Treffer je Sekunde."]
    text = ueb(wz, LANGSAM.format(w=0.5), vorhaben="Ich warte länger")
    assert not runden[2]["besser"] and runden[2]["beste"] == runden[1]["wert"] and "zurückgenommen" in text and "warte(0.15)" in text
    ueb(wz, LANGSAM.format(w=0.3), vorhaben="Ich warte etwas länger als eben")
    assert r.gehoert[-1] == "Ich warte etwas länger als eben."  # nur, wenn die Runde davor nichts brachte
    r.finish()  # der Auftrag ist aus: Er kann es, mit dem besten Programm
    assert r.all_reflexes["ziele"]["kann"] and "warte(0.15)" in r.all_reflexes["ziele"]["programm"] and w.daneben < 12


def test_ein_gelernter_misst_sich_zuerst_selbst_und_wird_nur_durch_besseres_ersetzt():
    w = Punkte()
    r, wz, runden = baue(w)
    gelernt = []
    r.on_learned = lambda x, versuche, sonst: bool(gelernt.append(versuche)) or True
    wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.format(w=0.2), hoechstens_s=30)
    assert len(gelernt) == 1 and r.all_reflexes["ziele"]["dauer"] == 30
    text = ueb(wz, LANGSAM.format(w=0.05))
    assert text.startswith("Zuerst der gelernte") and [x["nr"] for x in runden] == [1, 2] and runden[1]["besser"]
    r.finish()
    assert "warte(0.05)" in r.all_reflexes["ziele"]["programm"] and r.all_reflexes["ziele"]["dauer"] == 30 and len(gelernt) == 2 and len(gelernt[1]) == 2
    ueb(wz, LANGSAM.format(w=0.6))
    r.finish()
    assert "warte(0.05)" in r.all_reflexes["ziele"]["programm"] and len(gelernt) == 2  # nichts Besseres, kein Augenblick


class Figur(sw.Welt):
    """Eine Figur auf einem Feld. Sie geht, solange ihre Tasten unten sind, auch schräg. tasten: worauf sie hört."""
    titel_ = "Feld"

    def __init__(self, tasten=("w", "a", "s", "d"), klickt=False):
        super().__init__()
        self.prozess_, self.tasten_, self.klickt, self.place, self.um = "spiel.exe", tasten, klickt, [300.0, 300.0], None

    def weiter(self):
        jetzt = self.clock()
        dt, self.um = min(jetzt - (self.um or jetzt), 0.1), jetzt
        for t, (dx, dy) in zip(self.tasten_, ((0, -1), (-1, 0), (0, 1), (1, 0))):
            if t in self.held_keys:
                self.place = [min(max(self.place[0] + dx * 400 * dt, 40), 900), min(max(self.place[1] + dy * 400 * dt, 40), 640)]

    def clicked(self, x, y):
        if self.klickt:
            self.place = [x, y]

    def sleep(self, s):
        super().sleep(s)
        self.weiter()

    def bild(self):
        self.weiter()
        b = np.full((700, 1000, 3), 230, np.uint8)
        x, y = (int(v) for v in self.place)
        b[y - 20:y + 20, x - 20:x + 20] = (30, 90, 200)
        b[640:690, 20:20 + 5 * (int(self.clock() * 20) % 40)] = 90  # etwas, das sich von selbst bewegt
        return b


GANZ = [{"name": "feld", "art": "stelle", "x": 100, "y": 50, "x2": 1099, "y2": 749}]


def test_zwei_tasten_zugleich_halten_und_loslassen():
    w = Figur()
    r, wz, _ = baue(w)
    text = ueb(wz, 'unten("w")\nunten("d")\nwarte(0.4)\nlos("w")\nwarte(0.3)\nlos()\nx = farbe("feld")\nsitzt("da", True)', GANZ)
    assert w.place[0] > 520 and 100 < w.place[1] < 200 and not w.held_keys and "taste w 1 von 1" in text, (w.place, text)


@pytest.mark.parametrize("programm, tot", [('while True:\n    taste("left")\n    warte(0.05)', "taste left"), ('unten("up")\nwarte(5)\nunten("down")\nwarte(9)', ""), ('while True:\n    klick(400, 400)\n    warte(0.05)\n    klick(500, 300)\n    warte(0.05)', "klick")])
def test_nimmt_es_diese_bedienung_nicht_an_hoert_er_gleich_auf_und_sagt_welche(programm, tot):
    w = Figur()
    r, wz, _ = baue(w)
    ab = w.clock()
    text = ueb(wz, programm, GANZ, hoechstens_s=60)
    if tot:
        assert w.clock() - ab < 3 and f"Ohne jede Wirkung: {tot}." in text and "andere Bedienung" in text and "zählt nicht als Versuch" in text and len(w.done) <= 2 * 6
    w2 = Figur(klickt=True)  # dasselbe Programm, wo es geht
    r, wz, _ = baue(w2)
    if tot == "klick":
        assert "ohne jede Wirkung" not in ueb(wz, programm, GANZ).lower()


def test_sieht_man_es_nicht_sagt_das_programm_es_selbst():
    w = Figur()
    r, wz, _ = baue(w)
    ueb(wz, 'blind()\nfor i in range(20):\n    taste("left")\n    warte(0.05)', GANZ)
    assert sum(g[0] == "runter" for g in w.done) == 20


def test_ein_knopf_darf_ausserhalb_seiner_felder_wirken():
    w = Figur()
    w.n = 0
    alt = w.bild
    def bild():
        b = alt()
        b[20:60, 600:600 + 8 * (w.n % 45)] = 0
        return b
    w.bild = bild
    w.clicked = lambda x, y: setattr(w, "n", w.n + 1)
    r, wz, _ = baue(w)
    ueb(wz, 'for i in range(20):\n    klick("knopf")\n    warte(0.05)', [{"name": "knopf", "art": "stelle", "x": 150, "y": 600, "x2": 260, "y2": 640}])
    assert w.n == 20


def test_wer_vorher_schon_hinsah_braucht_keine_gegenprobe():
    """Während Claude schreibt, tut niemand etwas: Was sich da bewegt, bewegt sich von selbst."""
    w = Figur()
    r, wz, _ = baue(w)
    r.is_writing()
    w.sleep(1.5)
    ab = w.clock()
    text = ueb(wz, 'while True:\n    taste("left")\n    warte(0.05)', GANZ)
    assert "Ohne jede Wirkung: taste left" in text and w.clock() - ab < 2 and r._quiet is not None
    assert r.practising["entwurf"]["geht_nicht"] == ["taste left"]
    assert "Hier wirkte bisher nie: taste left. Es wirkt: taste w" in ueb(wz, 'for i in range(6):\n    unten("w")\n    warte(0.1)\n    los()\n    warte(0.1)', GANZ)
    r.finish()  # und das bleibt im Reflex
    assert r.all_reflexes["ziele"]["geht"] == ["taste w"] and r._read_entry(r.all_reflexes["ziele"])["geht_nicht"] == ["taste left"]


def test_nach_stopp_weiss_claude_was_war_und_muss_nicht_raten():
    w = Punkte()
    r, wz, _ = baue(w)
    from morph.tools.errors import Stopped
    wz.tools.stop.is_set = lambda: w.treffer >= 5
    with pytest.raises(Stopped):
        ueb(wz, LANGSAM.format(w=0.1))
    r.after_task()
    text = r.text()
    assert "5 Handgriffe, davon 4 mit" in text and "der Nutzer sagte Stopp" in text and "Vermutung" in text
    r._last_run = (r.now() - 3600, r._last_run[1])
    assert "Vermutung" not in r.text()


# -- Wirkung für sich ---------------------------------------------------------------------------------------------------------------------------------------
def test_was_sich_von_selbst_bewegt_ist_keine_wirkung_und_ein_film_heisst_ich_weiss_es_nicht():
    def bild(t, x=None, film=False):
        b = np.random.default_rng(int(t * 100)).integers(0, 255, (400, 400, 3), np.uint8) if film else np.full((400, 400, 3), 200, np.uint8)
        b[0:30, 0:int(t * 40) % 200 + 1] = 0
        if x:
            b[200:240, x:x + 40] = 0
        return b
    for vorher in (True, False):  # mit dem Bild von vorher, oder mit der Gegenprobe
        wirkung = Effect()
        if vorher:
            wirkung.before_start(bild(0), bild(1.1))
        wirkung.see(bild(1.2), 1.2, 0.35)
        for i in range(3):
            wirkung.hand("a", 1.21 + i * 0.4)
            wirkung.see(bild(1.6 + i * 0.4), 1.6 + i * 0.4, 0.35)
        assert wirkung.controls["a"][0] == 3
        if not wirkung.check("a"):
            wirkung.keep_still(True)
            for i in range(25, 32):
                wirkung.see(bild(i * 0.1), i * 0.1, 0.35)
            wirkung.keep_still(False, "a")
        assert wirkung.controls["a"] == [0, 3, 3] and wirkung.dead() == ["a"]  # nur der Balken lief
        wirkung.hand("b", 3.3)
        wirkung.see(bild(3.4, 100), 3.4, 0.35)
        assert wirkung.controls["b"] == [1, 0, 0]
    wirkung = Effect()
    for i in range(12):
        wirkung.see(bild(i * 0.1, film=True), i * 0.1, 0.35)
    wirkung.hand("a", 1.2)
    for i in range(13, 20):
        wirkung.see(bild(i * 0.1, film=True), i * 0.1, 0.35)
    assert wirkung.unclear and wirkung.hits + wirkung.misses == 0


# -- Eine Runde endet, wenn die Aufgabe endet -----------------------------------------------------------------------------------------------------------------
class Runden(Punkte):
    """Eine Runde dauert 6 Sekunden, dann steht das Ergebnis da, mit einem Knopf für die nächste, in derselben Farbe wie die Ziele und mitten im Feld. Wer weiterklickt, steckt in der nächsten Runde."""
    def __init__(self, dauer=6.0, gleich_los=True, art="button", **mehr):
        super().__init__(**mehr)
        self.dauer, self.kind, self.runden, self.bis, self.je = dauer, art, 1 if gleich_los else 0, 0.0, []
        self.bis = self.clock() + dauer if gleich_los else -1.0

    def spielt(self): return self.clock() < self.bis

    def clicked(self, x, y):
        if self.spielt():
            return super().clicked(x, y)
        if 440 <= x <= 560 and 330 <= y <= 370:
            self.je.append(self.treffer)
            self.runden, self.treffer, self.bis = self.runden + 1, 0, self.clock() + 0.4 + self.dauer
            self.ab = self.clock() + 0.4

    def target_at(self, x, y):
        x, y = x - self.f[0], y - self.f[1]
        return sw.Target(self.prozess_, self.titel_, "Nochmals", self.kind) if not self.spielt() and 440 <= x <= 560 and 330 <= y <= 370 else super().target_at(x, y)

    def bild(self):
        b = super().bild()
        if not self.spielt():
            b[100:700] = (24, 28, 34)
            b[200:500, 250:750] = (60, 64, 80)
            b[230:290, 400:600:6] = 250
            b[330:370, 440:560] = (240, 150, 40)
            b[344:356, 470:530:5] = 255
        return b


@pytest.mark.parametrize("art", ["button", "document"])  # auch wenn Windows den Knopf nicht als solchen nennt
def test_ist_die_runde_aus_hoert_er_auf_bevor_er_eine_neue_anfaengt(art):
    w = Runden(art=art)
    r, wz, _ = baue(w)
    text = wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.replace(", (240, 150, 40)", "").format(w=0.05), hoechstens_s=70)
    assert w.runden == 1 and w.clock() - w.bis < 3 and w.treffer > 30, text
    assert "Klicks in 6 Sekunden" in r.gehoert[-1] and "Das kann er ab jetzt" in text  # ohne das Warten danach
    n = len(w.done)
    r.execute("Ziele")  # und steht noch das Ergebnis da, fängt er auch dann keine an
    assert w.runden == 1 and len(w.done) - n <= 1


def test_beim_ueben_beginnt_jede_runde_absichtlich_und_wird_ganz_gemessen():
    w = Runden(gleich_los=False)
    r, wz, runden = baue(w)
    start = {"x": 600, "y": 400}
    for i, warte in enumerate((0.3, 0.1, 0.02)):
        text = ueb(wz, LANGSAM.format(w=warte), start=start)
        assert w.runden == i + 1 and "start an ({x, y})" in text and "zu Ende" in text, text
    assert [x["besser"] for x in runden] == [True] * 3 and runden[2]["wert"] > 2 * runden[0]["wert"] and w.daneben == 0


def test_ein_flackern_oder_ein_neuer_hintergrund_ist_kein_ende():
    w = Punkte()
    alt = w.bild
    def bild():
        b, t = alt(), w.clock() - ab
        if t % 1.5 < 0.06:
            b[:] = 255
        elif t > 4:
            b[(b == (24, 28, 34)).all(axis=2)] = (70, 40, 90)
        return b
    ab, w.bild = w.clock(), bild
    r, wz, _ = baue(w)
    wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.replace(", (240, 150, 40)", "").format(w=0.05), hoechstens_s=8)
    assert w.treffer > 50 and w.daneben <= 3


def test_was_nur_zu_schritten_gehoert_stoert_ein_programm_nicht():
    """Das echte Opus gab beim ersten Üben auch saetze an (24.12.2026): Es endete mit einem Programmfehler, zweimal, und er übte gar nicht."""
    from types import SimpleNamespace as N
    from contextlib import nullcontext
    from morph.reflex import everyday_reflexes as ra
    w = Punkte()
    r, wz, runden = baue(w)
    wz.tools._outside_time = nullcontext
    k = ra.Core(wz.tools, r)
    text = k.do(tu="ueben", name="Ziele", felder=FELD, programm=LANGSAM.format(w=0.3), saetze=["Spiel das für mich", "Triff die Ziele"], inhalt={"x": "y"}, als="reflex")
    assert "Netto" in text and len(runden) == 1 and r.practising["entwurf"]["rufe"] == ["spiel das für mich", "triff die ziele"]


# -- Was das Spiel selbst anzeigt, gilt vor den Handgriffen je Sekunde ------------------------------------------------------------------------------------------
def test_das_ergebnis_aus_dem_bild_entscheidet_welches_programm_bleibt():
    """Das echte Opus an einem Spiel mit falschen Zielen (24.12.2026): 151 schnelle Klicks brachten 4 Punkte, 65 langsamere 65, und gemerkt blieb der schnelle."""
    w = Punkte()
    r, wz, _ = baue(w)
    schnell, klug = LANGSAM.format(w=0.02), LANGSAM.format(w=0.25)
    wz.do("sofort", "Ziele", felder=FELD, programm=schnell, hoechstens_s=3)
    w.sleep(1)
    text = wz.do("sofort", "Ziele", felder=FELD, programm=klug, hoechstens_s=3, ergebnis=4)
    assert "tu: ergebnis" in text and "0.25" in r.all_reflexes["ziele"]["programm"]  # langsamer, aber Claude schrieb es, nachdem es die 4 sah
    assert "Der beste Lauf hatte 65" in wz.do("ergebnis", "Ziele", ergebnis=65)
    x = r.all_reflexes["ziele"]
    assert "0.25" in x["programm"] and (x["zuerst"], x["jetzt"], x["ergebnis"], x["einheit"]) == (4, 65, 65, "Punkte") and x["kann"] and len(x["versuche"]) == 2
    r.after_task()  # morgen, ein schlechterer Lauf: Der gute bleibt
    wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.format(w=0.01), hoechstens_s=3)
    assert "Der gespeicherte bleibt" in wz.do("ergebnis", "Ziele", ergebnis=30)


def test_auch_beim_ueben_ordnet_das_ergebnis_die_versuche_neu():
    w = Punkte()
    r, wz, runden = baue(w)
    ueb(wz, LANGSAM.format(w=0.05), einheit="Blasen")
    text = ueb(wz, LANGSAM.format(w=0.3), ergebnis=10, start={"x": 1000, "y": 640})
    assert not runden[-1]["besser"] and "Versuch 1 ist der beste, mit 10" in text
    text = ueb(wz, LANGSAM.format(w=0.31), ergebnis=40, start={"x": 1000, "y": 640})
    assert "Versuch 2 ist der beste, mit 40" in text and r.practising["bester"][0] is r.practising["versuche"][1]
    wz.do("ergebnis", "Ziele", ergebnis=35)
    assert [x["wert"] for x in r.practising["runden"]] == [10, 40, 35] and [x["beste"] for x in r.practising["runden"]] == [10, 40, 40] and r.practising["ohne"] == 1
    r.finish()
    assert "0.3)" in r.all_reflexes["ziele"]["programm"] and r.all_reflexes["ziele"]["jetzt"] == 40 and r.all_reflexes["ziele"]["zuerst"] == 10 and r.all_reflexes["ziele"]["kann"]


def test_kommen_lange_keine_ziele_mehr_hoert_er_auf():
    w = Punkte()
    r, wz, _ = baue(w)
    alt = w.clicked
    w.clicked = lambda x, y: (alt(x, y), setattr(w, "ab", 1e12) if w.treffer == 25 else None)
    ab = w.clock()
    text = wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.replace(", (240, 150, 40)", "").format(w=0.05), hoechstens_s=60)
    assert w.treffer == 25 and w.clock() - ab < 13 and "bis sich nichts mehr tat" in text


# -- Was der unabhängige Prüfer am 24.12. abends an fremden Aufgaben fand -------------------------------------------------------------------------------------------
class Tuer(sw.Welt):
    """Ein einziger Handgriff ist nötig: Der Knopf öffnet etwas."""
    titel_, auf = "Tür", False
    def clicked(self, x, y): self.auf = self.auf or (300 <= x <= 420 and 200 <= y <= 260)
    def bild(self):
        b = np.full((700, 1000, 3), 230, np.uint8)
        b[200:260, 300:420] = 90 if self.auf else 40
        if self.auf:
            b[300:600, 200:800] = 120
        return b


def test_ein_einziger_noetiger_handgriff_genuegt_und_ein_wirkungsloser_nicht():
    feld = [{"name": "tuer", "art": "stelle", "x": 400, "y": 250, "x2": 520, "y2": 310}]
    for wo, geht in (('"tuer"', True), ("700, 700", False)):
        w = Tuer()
        r, wz, _ = baue(w)
        text = wz.do("sofort", "Tür auf", felder=feld, programm=f"klick({wo})")
        assert ("Das kann er ab jetzt" in text) == geht == ("tür auf" in r.all_reflexes), text


def test_selbst_gezaehlte_handgriffe_sind_kein_mass_und_ein_schlechterer_ersetzt_nie_den_besseren():
    w = Punkte()
    r, wz, runden = baue(w)
    wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.format(w=0.1), hoechstens_s=3)
    zaehlt = "n = 0\n" + LANGSAM.format(w=0.5).replace("klick(f[0])", "klick(f[0])\n        n += 1\n        punkte(n)")
    text = ueb(wz, zaehlt, ziel=5, einheit="Treffer")  # ein leichtes Ziel, das er selbst zählt
    assert "zählte nur die eigenen Handgriffe" in text and "Er kann es: gemerkt" not in text and not runden[-1]["besser"]
    r.finish()
    assert "0.1)" in r.all_reflexes["ziele"]["programm"]


def test_viele_kurze_tipper_werden_als_das_erkannt_und_tasten_haelt_genau_diese():
    w = Figur()
    r, wz, _ = baue(w)
    text = ueb(wz, 'while True:\n    taste("d", 1)\n    warte(0.05)', GANZ)
    assert "Er tippte" in text and "tasten([...])" in text
    w = Figur()
    r, wz, _ = baue(w)
    text = ueb(wz, 'tasten(["w", "d"])\nwarte(0.4)\ntasten(["d"])\nwarte(0.3)\ntasten([])\nwarte(0.1)', GANZ)
    assert w.place[0] > 520 and 100 < w.place[1] < 200 and not w.held_keys and "Er tippte" not in text
    assert [g[:2] for g in w.done] == [("runter", "w"), ("runter", "d"), ("hoch", "w"), ("hoch", "d")]


def test_ohne_name_geht_es_auch():
    w = Punkte()
    r, wz, _ = baue(w)
    wz.do("sofort", felder=FELD, programm=LANGSAM.format(w=0.1), hoechstens_s=2)
    assert list(r.all_reflexes) == ["ziele"]  # so heisst das Fenster


def test_die_schleife_gehoert_morph_und_endet_von_selbst():
    w = Punkte()
    r, wz, _ = baue(w)
    assert r.go_on() == ""
    ueb(wz, LANGSAM.format(w=0.1))
    text = r.go_on()
    assert "tu ueben, name Ziele" in text and "warte(0.1)" in text and "0 von 4 Runden" in text and "Vom Programm" in text
    assert r.go_on() == ""  # Claude tat darauf nichts: kein zweites Mal
    for i in range(4):
        ueb(wz, LANGSAM.format(w=0.2 + i / 10))
        assert bool(r.go_on()) == (i < 3)
    assert r.all_reflexes["ziele"]["kann"] and "0.1)" in r.all_reflexes["ziele"]["programm"]


# -- 24.12.2026, 19:42 unter Windows: Nach zwei Sekunden und 20 Treffern sah er sechs Sekunden lang nur noch zu, obwohl das nächste Ziel dastand, und hörte auf -----------------------------------
@pytest.mark.parametrize("was", ["klick_kommt_nicht_an", "blinkt_daneben", "andere_farbe", "andere_groesse", "ungefaehre_antwort", "flackert_leer"])
def test_mitten_im_spiel_hoert_er_nicht_auf(was):
    w = Punkte()
    geklickt, bild, lage, zufall = w.clicked, w.bild, w.target_at, random.Random(3)
    if was in ("klick_kommt_nicht_an", "blinkt_daneben"):
        w.clicked = lambda x, y: zufall.random() < 0.15 or geklickt(x, y)

    def male():
        b = bild()
        if was == "blinkt_daneben" and int(w.clock() * 3) % 2:  # etwas Grosses, Buntes, das von selbst kommt und geht: Darauf wirkt ein Klick scheinbar
            b[400:440, 300:560] = (95, 217, 198)
        elif was == "andere_farbe" and w.treffer >= 15:
            b[(b == (240, 150, 40)).all(axis=2)] = (150, 60, 230)
        elif was == "andere_groesse" and w.treffer >= 15:
            x, y = w.ziel
            b[y - 37:y + 37, x - 37:x + 37] = (240, 150, 40)
        elif was == "flackert_leer" and w.clock() % 2 < 0.4:
            b[:] = 255
        return b
    w.bild = male
    if was == "ungefaehre_antwort":
        w.target_at = lambda x, y: sw.Target(w.prozess_, w.titel_, "Nochmals", "button") if w.treffer > 6 and zufall.random() < 0.4 else lage(x, y)
        R.SURFACE_S, alt = 0.0, R.SURFACE_S  # er fragt vor jedem Klick
    r, wz, _ = baue(w)
    try:
        text = wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.replace(", (240, 150, 40)", "").format(w=0.05), hoechstens_s=15)
    finally:
        if was == "ungefaehre_antwort":
            R.SURFACE_S = alt
    assert "bis die Zeit um war" in text and w.treffer > 45, (w.treffer, text[:300])


class Wechsel(sw.Welt):
    """Ein Ziel nach dem andern, und alle paar Treffer sehen sie anders aus: andere Farbe, andere Grösse. schlecht: Jedes dritte ist rot und falsch; weg ist es nach dem Klick trotzdem."""
    FARBEN = [(31, 111, 255), (40, 170, 80), (240, 180, 20), (150, 60, 200)]

    def __init__(self, je=5, schlecht=False):
        super().__init__()
        self.je, self.schlecht, self.w, self.richtig, self.falsch, self.ab = je, schlecht, random.Random(1), 0, 0, 0.0
        self.neu()

    def neu(self):
        n = self.richtig // self.je if not self.schlecht else 0
        self.rot = self.schlecht and (self.richtig + self.falsch) % 3 == 2
        self.bunt, self.r = (230, 60, 40) if self.rot else self.FARBEN[n % 4], (12, 28, 8, 45)[n % 4]
        self.x, self.y = self.w.randrange(160, 620), self.w.randrange(160, 540)

    def clicked(self, x, y):
        if self.clock() < self.ab or max(abs(x - self.x), abs(y - self.y)) > self.r:
            self.falsch += 1
            return
        self.falsch, self.richtig = self.falsch + self.rot, self.richtig + (not self.rot)
        self.ab = self.clock() + 0.15
        self.neu()

    def bild(self):
        b = np.full((700, 1000, 3), 255, np.uint8)
        if self.clock() >= self.ab:
            b[self.y - self.r:self.y + self.r, self.x - self.r:self.x + self.r] = self.bunt
        return b


JEDES = 'while True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n    warte_bis("feld", 0.2)'


def test_wechseln_die_ziele_farbe_und_groesse_spielt_auch_ein_gelernter_weiter():
    """24.12.2026: Ein gespeicherter hielt nach 11 s an ("Es kam kein Ziel mehr, das so aussieht wie die bisherigen"), obwohl weiter Ziele kamen."""
    w = Wechsel()
    r, wz, _ = baue(w)
    wz.do("sofort", "Ziele", felder=FELD, programm=JEDES, hoechstens_s=3)
    r.after_task()
    vorher = w.richtig
    _, v = r.execute("ziele", at_most_s=14)
    assert v.ending == "zeit" and w.richtig - vorher >= 15 and w.falsch <= 3


def test_greift_er_nach_jeder_farbe_steht_das_im_bericht():
    """24.12.2026: 22 richtig, 12 falsch, und Claude sagte, er drücke nur bei Grün."""
    w = Wechsel(schlecht=True)
    r, wz, _ = baue(w)
    text = wz.do("sofort", "Ziele", felder=FELD, programm=JEDES, hoechstens_s=6)
    assert w.falsch > 2 and "Er klickte auf verschiedene Farben: (31, 111, 255)" in text and "(230, 60, 40)" in text and "Ob es das Richtige war, steht nur im Bild" in text


def test_hat_ein_neuer_reflex_noch_luft_soll_claude_das_ueben_anbieten_und_nach_einem_nein_nie_mehr(monkeypatch):
    from types import SimpleNamespace as N

    from morph.language import offers
    from morph.tools import tool_list
    monkeypatch.setattr(tool_list, "OWN_SCHEMAS", {**tool_list.OWN_SCHEMAS, "reflex": {}})
    w = Punkte()
    r, wz, _ = baue(w)
    v = wz.tools.features.suggestions = offers.Offers(N(way="abo", log=N(write=lambda *a, **k: None)))
    v.would_disturb = lambda: ""  # hier läuft nichts, was dagegen spräche
    text = wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.format(w=0.6), hoechstens_s=8)
    assert "was: reflex:ueben" in text and "hat noch Luft" in text
    assert "reflex:ueben" not in wz.do("sofort", "Ziele", felder=FELD, programm=LANGSAM.format(w=0.5), hoechstens_s=8)  # nur beim ersten Mal
    assert v.report("reflex:ueben", "Soll ich das noch üben?").startswith("OK, das Programm fragt")
    v.refused = ["reflex:ueben"]
    assert "reflex:ueben" not in wz.do("sofort", "Andere", felder=FELD, programm=LANGSAM.format(w=0.6), hoechstens_s=8)
    assert v.report("reflex:ueben", "Soll ich das noch üben?") == "OK, diesmal nicht."
