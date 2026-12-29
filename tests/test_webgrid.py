"""Sofort-Reflex an einem nachgebauten WebGrid (webgrid.py nennt die Formel): Claude schreibt ein kurzes Programm, und es läuft gleich. Dazu die Prüfung vor dem Klick, die für viele Klicks in dieselbe Fläche
billiger ist, und wo sie es nicht sein darf. Mit einem wirklichen Browser misst python3 tests/webgrid.py."""
import random

import numpy as np
import pytest

import spielwelt as sw
import webgrid as wg
from morph.reflex import reflexes as R
from morph.safety.gatekeeper import Target

BLAU = (31, 111, 255)


class Gitter(sw.Welt):
    """N mal N Kacheln zu 24 Pixel, eine ist blau. Die neue erscheint ein Bild nach dem Klick."""
    titel_, X, Y = "WebGrid - Google Chrome", 100, 60

    def __init__(self, n=20, saat=1):
        super().__init__()
        self.n, self.w, self.richtig, self.falsch, self.ab, self.gefragt, self.dazu = n, random.Random(saat), 0, 0, -1e9, 0, None
        self.ziel = self.old = (3, 4)

    def clicked(self, x, y):
        k = int(x - self.X) // 24, int(y - self.Y) // 24
        if k != self.ziel:
            self.falsch += 1
            return
        self.richtig += 1
        self.old, self.ab = self.ziel, self.clock() + 0.016
        while (neu := (self.w.randrange(self.n), self.w.randrange(self.n))) == self.old:
            pass
        self.ziel = neu

    def quick_click(self, x, y): self.click(x, y, "flink")

    def target_at(self, x, y):
        self.gefragt += 1
        self.sleep(0.07)
        return Target(self.prozess_, self.titel_, "Jetzt kaufen", "button") if self.dazu else Target(self.prozess_, self.titel_, "", "document")

    def bild(self):
        b = np.full((700, 1000, 3), 255, np.uint8)
        e = self.n * 24
        b[self.Y:self.Y + e + 1:24, self.X:self.X + e] = b[self.Y:self.Y + e, self.X:self.X + e + 1:24] = 213
        s, z = self.old if self.clock() < self.ab else self.ziel
        b[self.Y + z * 24 + 1:self.Y + z * 24 + 24, self.X + s * 24 + 1:self.X + s * 24 + 24] = BLAU
        if self.dazu:
            self.dazu(b, self.Y + z * 24, self.X + s * 24)
        return b


FELD = [{"name": "feld", "art": "stelle", "x": 200, "y": 110, "x2": 681, "y2": 591}]


def baue(welt):
    gesendet = []
    r = R.Reflexes(None, lambda: welt, gesendet.append)
    return r, R.ReflexTool(sw.werkzeuge(welt), r), gesendet


def test_die_formel():
    assert wg.bits(30, 60, 0, 60.0) == 9.8 and wg.bits(30, 60, 10, 60.0) == 8.2 and wg.bits(30, 1, 9, 5) == 0.0


def test_sofort_trifft_jede_kachel_ohne_zu_ueben_und_kann_es_danach():
    w = Gitter()
    r, wz, gesendet = baue(w)
    text = wz.do("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=8)
    assert w.falsch == 0 and w.richtig > 60 and "je Sekunde" in text and "Das kann er ab jetzt ohne Sie" in text
    assert w.gefragt < w.richtig / 4  # nicht vor jedem Klick, aber immer wieder
    was = [g["was"] for g in gesendet]
    assert was[0] == "laeuft" and was[-2:] == ["ende", "kann"] and "uebt" not in was and r.all_reflexes["webgrid"]["kann"] and r.all_reflexes["webgrid"]["einheit"] == "Treffer je Sekunde" and r.practising is None
    w.sleep(0.5)
    ab = w.clock()
    r.execute("WebGrid")
    assert 7 < w.clock() - ab < 10  # so lange wie beim ersten Mal, nicht bis jemand anhält
    w.sleep(0.5)  # sonst steht beim ersten Blick noch die Kachel da, die er eben traf
    w.sleep(0.2)
    n = w.richtig
    w.beim = lambda jetzt: setattr(w, "esc_", w.richtig > n + 20)
    _, v = r.execute("WebGrid")  # beim nächsten Mal ohne Claude, bis jemand anhält
    assert v.ending == "esc" and w.falsch == 0


def test_genuegt_es_nicht_sagt_er_es_und_merkt_nichts():
    w = Gitter()
    r, wz, _ = baue(w)
    assert "genügt noch nicht" in wz.do("sofort", "WebGrid", felder=FELD, programm="warte(0.1)") and not r.all_reflexes
    assert "gleich nochmals sofort" in wz.do("sofort", "WebGrid", felder=FELD, programm="import os") and not r.all_reflexes


def knopf_mit_schrift(b, o, l):  # so sieht "Kaufen" aus: weisse Striche auf demselben Blau
    b[o - 6:o + 30, l - 30:l + 54] = BLAU
    b[o + 4:o + 20, l - 18:l + 44:4] = 255  # die Mitte selbst bleibt blau: Nur die Farbe dort genügte nicht


def roter_knopf(b, o, l): b[o - 6:o + 30, l - 30:l + 54] = (200, 30, 30)


@pytest.mark.parametrize("dazu", [knopf_mit_schrift, roter_knopf])
def test_taucht_mitten_darin_ein_knopf_auf_fragt_er_wieder_und_klickt_ihn_nie(dazu):
    w = Gitter()
    _, wz, _ = baue(w)

    def beim(jetzt):
        if w.richtig == 30 and w.dazu is None:
            w.dazu, w.before = dazu, len(w.done)
    w.beim = beim
    text = wz.do("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=16)
    assert ("hielt an: Klick" in text or "bis sich nichts mehr tat" in text) and w.richtig == 30 and w.falsch == 0 and len(w.done) <= w.before + 1


@pytest.mark.parametrize("was", ["titel", "fenster", "zeit"])
def test_die_antwort_von_eben_gilt_nur_solange_alles_gleich_ist(was):
    w = Gitter()
    boden = w
    lauf = R.Run(boden, w.window(7), {"feld": R.Field("feld", "stelle", 100, 60, 481, 481)}, None, w.rules)
    lauf.began = w.clock()
    lauf.look_there()

    def klick():
        s, z = w.ziel
        lauf._click((100 + s * 24 + 12, 60 + z * 24 + 12))
        w.sleep(0.02)
        lauf._image = None
    klick()
    klick()
    assert w.gefragt == 1 and [g[0] for g in w.done] == ["left_click", "flink"]
    if was == "titel":
        w.titel_ = "WebGrid (2) - Google Chrome"
        klick()
        assert w.gefragt == 2
    elif was == "zeit":
        w.sleep(1.1)
        klick()
        assert w.gefragt == 2
    else:
        w.window_at = lambda x, y: 8
        with pytest.raises(R.HaltError):
            klick()


@pytest.mark.parametrize("typ", ["button", "hyperlink", "edit", "listitem", ""])
def test_ein_bedienelement_ist_nie_eine_flaeche(typ):
    assert not R.Run._is_surface(Target("chrome.exe", "Seite", "", typ)) and R.Run._is_surface(Target("chrome.exe", "Seite", "", "document")) and not R.Run._is_surface(Target("chrome.exe", "Seite", "", "document", password=True))


def test_flecken_findet_was_sich_abhebt_und_keine_linien():
    b = np.full((400, 600, 3), 40, np.uint8)
    b[::20] = b[:, ::20] = 90  # Raster
    b[101:119, 201:219], b[301:339, 41:79] = (255, 200, 0), (90, 60, 60)
    (x, y), (x2, y2) = R.standing_out(b)
    assert abs(x - 210) <= 2 and abs(y - 110) <= 2 and abs(x2 - 60) <= 2 and abs(y2 - 320) <= 2
    assert len(R.standing_out(b, (90, 60, 60))) == 1 and R.standing_out(np.full((50, 50, 3), 7, np.uint8)) == []


# -- So gemein wie Windows (24.12.2026: 0 von 0 beim Nutzer; mit einem wirklichen Browser misst es tests/webgrid_gemein.py) -----------------------------------------------------------------
class Gemein(Gitter):
    """Neben dem Raster stehen Zahlen, die mitzählen, der Titel ändert sich, ein Bild dauert, die neue Kachel lässt auf sich warten, es geht erst nach Start los."""
    foto_s, traege_s, start, zahlen, titelt = 0.055, 0.1, True, True, True

    def title(self, hwnd): return f"{self.richtig * 0.7:.1f} BPS - WebGrid - Google Chrome" if self.titelt and hwnd == 7 else super().title(hwnd)

    def photo(self, *wo):
        self.sleep(self.foto_s / 2)
        b = super().photo(*wo).copy()
        self.sleep(self.foto_s / 2)
        return b

    def target_at(self, x, y):
        lage = super().target_at(x, y)
        return Target(lage.process, self.title(7), "Start", "button") if self.start else Target(lage.process, self.title(7), "", "image")

    def clicked(self, x, y):
        if self.start:
            self.start = not (self.X + 190 <= x < self.X + 290 and self.Y + 200 <= y < self.Y + 240)
            return
        if x >= self.X + self.n * 24 or self.clock() < self.ab:
            self.daneben = getattr(self, "daneben", 0) + 1
            return
        super().clicked(x, y)
        self.ab = self.clock() + self.traege_s

    def bild(self):
        b = super().bild()
        if self.start:
            b[self.Y:self.Y + self.n * 24, self.X:self.X + self.n * 24] = 255
            b[self.Y + 200:self.Y + 240, self.X + 190:self.X + 290] = 17
        if self.zahlen:
            for i in range(3):
                b[200:260, 620 + i * 60:660 + i * 60] = 0
                b[212:248, 632 + i * 60:648 + i * 60] = 255 if (self.richtig >> i) & 1 else 0
        return b


BREIT = [{"name": "feld", "art": "stelle", "x": 190, "y": 100, "x2": 960, "y2": 600}]


def test_mit_allem_zusammen_trifft_er_noch_und_nie_zweimal_dieselbe_kachel():
    w = Gemein()
    r, wz, _ = baue(w)
    text = wz.do("sofort", "WebGrid", felder=BREIT, programm=wg.PROGRAMM, hoechstens_s=12)
    assert w.falsch == 0 and w.richtig > 40 and getattr(w, "daneben", 0) <= 2 and "Das kann er ab jetzt ohne Sie" in text, (w.richtig, w.falsch, getattr(w, "daneben", 0), text)
    assert w.gefragt < w.richtig  # der Titel zählt mit, und es ist immer noch dieselbe Seite


def test_eine_andere_seite_im_selben_fenster_fragt_windows_neu():
    w = Gitter()
    r, wz, _ = baue(w)
    w.title = lambda hwnd: ("WebGrid" if w.richtig < 10 else "Etwas anderes") + " - Google Chrome"
    vor = []
    alt = w.target_at
    w.target_at = lambda x, y: vor.append(w.richtig) or alt(x, y)
    wz.do("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=3)
    assert vor[0] == 0 and min(v for v in vor if v) in (10, 11) and w.richtig > 20


def test_aendert_sich_nichts_sagt_er_es_und_kann_es_nicht():
    """Klickt er nur auf eine Aufschrift, ist das kein Erfolg, auch wenn das Programm bis zum Schluss lief."""
    w = Gitter()
    w.clicked = lambda x, y: None
    r, wz, _ = baue(w)
    gehoert, ab = [], w.clock()
    r.say = gehoert.append
    text = wz.do("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=20)
    assert gehoert[-1].startswith("Dort tat sich nichts, darum habe ich gleich aufgehört. Bis dahin") and gehoert[-1].endswith("Ich sehe nach.") and "genügt noch nicht" in text and "klick 0 von" in text and not r.all_reflexes
    assert w.clock() - ab < 3  # und nicht die ganze Zeit


def test_was_auf_einen_klick_nichts_tat_kommt_zuletzt_auch_in_derselben_farbe():
    w = Gitter()
    w.dazu = None
    alt = w.bild
    def bild():
        b = alt()
        b[100:180, 700:780] = BLAU  # ein Zeichen neben dem Spiel, grösser als jede Kachel
        return b
    w.bild = bild
    r, wz, _ = baue(w)
    wz.do("sofort", "WebGrid", felder=[{**FELD[0], "x2": 900}], programm=wg.PROGRAMM, hoechstens_s=6)
    assert w.richtig > 40 and w.falsch <= 2  # ausserhalb des Rasters zählt die Attrappe als falsch


def test_landet_der_zeiger_einmal_daneben_versucht_er_es_nochmals():
    w = Gitter()
    r, wz, _ = baue(w)
    n = []
    alt = w.click
    def klick(*a):
        n.append(1)
        if len(n) % 7 == 0:
            raise OSError("Maus landete bei 1,1 statt 2,2")
        alt(*a)
    w.click = klick
    text = wz.do("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=4)
    assert w.falsch == 0 and w.richtig > 30 and "Das kann er ab jetzt" in text


def test_ein_feld_das_den_rand_nur_knapp_verfehlt_gilt_ein_raster_nicht():
    w = Gitter()
    r, wz, _ = baue(w)
    wz.do("sofort", "WebGrid", felder=[{**FELD[0], "x": 90, "y2": 765}], programm=wg.PROGRAMM, hoechstens_s=2)
    f = r.all_reflexes["webgrid"]["felder"][0]
    assert f["x"] == 0 and f["y"] + f["h"] == 700
    gehoert = []
    r.say = gehoert.append
    r.after_task()
    for felder in ([{**FELD[0], "x": -300}], [{**FELD[0], "art": "raster", "spalten": 20, "zeilen": 20, "x": 90}]):
        with pytest.raises(R.ReflexError):
            wz.do("sofort", "Anderes", felder=felder, programm=wg.PROGRAMM)
    assert gehoert == ["Ich schreibe mir einen Reflex.", "Er konnte noch nicht anlaufen. Ich sehe nach."]


# -- Warten auf eine Änderung, ohne feste Zeit: an fünf verschiedenen Aufgaben (aufgabenwelt.py) --
@pytest.mark.parametrize("name, foto_s, mindestens", [("raster", 0.028, 11), ("raster", 0.004, 18), ("farbe", 0.028, 1), ("tippen", 0.028, 10), ("kreise", 0.028, 14)])
def test_er_wartet_auf_die_aenderung_statt_auf_zeit_und_greift_nie_doppelt(name, foto_s, mindestens):
    import aufgabenwelt as aw
    v, st, w = aw.lauf(name, aw.NEU[name], 5.0, foto_s=foto_s)
    assert v.ending == "zeit" and st["falsch"] <= (2 if name == "kreise" else 0) and st["richtig"] > mindestens * 5 * 0.8, (st, v.times)  # ein Kreis verschwindet auch von selbst: Hält den Rechner etwas auf, ist er schon weg


def test_wer_vorhaelt_trifft_auch_was_sich_bewegt():
    import aufgabenwelt as aw
    ohne, mit = (aw.lauf("bewegt", p["bewegt"], 6.0)[1] for p in (aw.BISHER, aw.NEU))
    assert mit["richtig"] - mit["falsch"] > ohne["richtig"] - ohne["falsch"] and mit["richtig"] > 2 * mit["falsch"]


def test_warte_neu_vergleicht_mit_dem_letzten_bild_und_sagt_ob_sich_etwas_tat():
    from morph.reflex.reflex_language import Program
    w = Gitter()
    lauf = R.Run(w, w.window(7), {"feld": R.Field("feld", "stelle", 100, 60, 481, 481)}, Program("""
notiz(warte_neu("feld", 0.1))
f = flecken("feld")
klick(f[0])
ab = zeit()
notiz(warte_neu(f[0], 0.3))
notiz(zeit() - ab < 0.15)
notiz(f[0] in flecken("feld"))
notiz(warte_neu(f[0], 0.05))
notiz(zeit() >= bildzeit())
""", R.ABILITIES), w.rules, at_most_s=9).execute()
    assert lauf.ending == "fertig" and lauf.notes == ["False", "True", "True", "False", "False", "True"], (lauf.text, lauf.notes)


def test_dauert_ein_foto_lang_lernt_er_wann_sich_das_hinsehen_lohnt():
    import aufgabenwelt as aw
    v, st, _ = aw.lauf("raster", aw.NEU["raster"], 8.0, hz=60, foto_s=0.028)
    assert v.images / v.hands < 1.5 and st["falsch"] == 0  # am Anfang braucht er zwei Fotos je Klick


def test_in_der_beschreibung_steht_keine_zahl_die_sich_als_grenze_liest():
    text = R.TOOL["description"]
    assert "je Sekunde" not in text and "feste Grenze gibt es nicht" in text and "Kachel" not in text and "WebGrid" not in text


def test_haelt_etwas_den_rechner_auf_gilt_ein_altes_bild_nicht_als_klick_ohne_wirkung():
    """Das Foto entsteht gleich nach dem Klick und zeigt noch die alte Kachel, und ausgewertet wird es erst eine halbe Sekunde später."""
    w, schon = Gitter(), []
    foto = w.photo

    def stockt(*wo):
        bild = foto(*wo)
        if w.richtig % 7 == 3 and w.richtig not in schon:
            schon.append(w.richtig)
            w._davor += 0.5  # die Uhr läuft weiter, das Bild bleibt
        return bild
    w.photo = stockt
    _, wz, _ = baue(w)
    wz.do("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM, hoechstens_s=20)
    assert w.falsch == 0 and w.richtig > 40


class Ringe(Gitter):
    """Eine Zielscheibe aus Ringen auf blauem Grund, jedes Mal anderswo: Nirgends um die Mitte ist sie glatt."""
    titel_ = "Aim Trainer - Google Chrome"

    def neu(self): return self.w.randrange(160, 620), self.w.randrange(120, 520)

    def __init__(self, saat=1):
        super().__init__(saat=saat)
        self.ziel = self.old = self.neu()

    def clicked(self, x, y):
        if (x - self.ziel[0]) ** 2 + (y - self.ziel[1]) ** 2 > 45 ** 2:
            self.falsch += 1
            return
        self.richtig, self.old, self.ab, self.ziel = self.richtig + 1, self.ziel, self.clock() + 0.016, self.neu()

    def bild(self):
        b = np.full((700, 1000, 3), (43, 135, 209), np.uint8)
        x, y = self.old if self.clock() < self.ab else self.ziel
        yy, xx = np.mgrid[-45:46, -45:46]
        weit = np.hypot(yy, xx)
        for r, farbe in ((45, (149, 195, 232)), (34, (43, 135, 209)), (24, (255, 255, 255)), (13, (43, 135, 209)), (4, (255, 255, 255))):
            b[y - 45:y + 46, x - 45:x + 46][weit <= r] = farbe
        if self.dazu:
            self.dazu(b, y, x)
        return b


def ringe(w, s=6.0):
    from morph.reflex.reflex_language import Program
    return R.Run(w, w.window(7), {"feld": R.Field("feld", "stelle", 100, 60, 581, 521)}, Program("""
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
        warte_neu(f[0], 0.3)
    else:
        warte_neu("feld", 0.2)
""", R.ABILITIES), w.rules, at_most_s=s).execute()


def test_eine_zielscheibe_mit_ringen_fragt_er_nicht_bei_jedem_klick_neu():
    """Beim Nutzer kostete die Frage an Windows 90 von 140 ms je Ziel: Die Scheibe hat Ringe, und als dieselbe Fläche galt nur, was glatt ist."""
    w = Ringe()
    b = ringe(w)
    assert w.falsch == 0 and w.richtig > 60 and w.gefragt < 0.4 * w.richtig, (w.richtig, w.falsch, w.gefragt, b.text)


def test_sieht_die_scheibe_anders_aus_fragt_er_und_haelt_beim_kaufen_an():
    w = Ringe()

    def aufschrift(b, y, x): b[y - 7:y + 8, x - 12:x + 13] = (20, 20, 20)
    alt = w.clicked

    def geklickt(x, y):
        alt(x, y)
        if w.richtig == 12:
            w.dazu = aufschrift
    w.clicked = geklickt
    b = ringe(w)
    assert w.richtig == 12 and b.ending != "zeit" and w.gefragt >= 2, (w.richtig, b.ending, b.text)
