"""Abtippen und merken (reflex_reading.py): das Wort in einem Feld lesen und tippen, Gleiches an seiner nummer erkennen, Karten aufdecken."""
import random

import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.reflex import reflex_reading as L
from morph.reflex import reflex_patterns as M
from morph.safety.gatekeeper import Target
from morph.reflex.reflex_language import Program


class Woerter(sw.Welt):
    """In der Mitte steht ein Wort. Ist es getippt, steht 0.12 s später das nächste da; bis dahin sind die getippten Buchstaben grau."""
    LISTE = "haus aus Baum wolke wolke tisch".split()

    def __init__(self, lesbar=True, typ="text", hoert=True):
        super().__init__()
        self.readable, self.role, self.hoert, self.nr, self.i, self.wechselt, self.falsch, self.geschafft = lesbar, typ, hoert, 0, 0, None, 0, 0

    @property
    def word(self): return self.LISTE[self.nr % len(self.LISTE)]

    def weiter(self):
        if self.wechselt is not None and self.clock() >= self.wechselt:
            self.nr, self.i, self.wechselt = self.nr + 1, 0, None

    def key(self, kombi):
        z = kombi.removeprefix("shift+").upper() if kombi.startswith("shift+") else kombi
        if not self.hoert:
            return
        if self.wechselt is not None or z != self.word[self.i]:
            self.falsch += 1
            return
        self.i += 1
        if self.i == len(self.word):
            self.geschafft, self.wechselt = self.geschafft + 1, self.clock() + 0.12

    def target_at(self, x, y):
        self.weiter()
        return Target(self.prozess_, self.titel_, self.word if self.readable else "Seite", self.role if self.readable else "document")

    def bild(self):
        b = np.full((700, 1000, 3), 245, np.uint8)
        for k, z in enumerate(self.word):
            b[300:340, 400 + 30 * k:424 + 30 * k] = (150, 150, 160) if k < self.i else (30, 30, 40 + ord(z) % 60)
        b[600:620, 100:100 + 4 * (self.nr % 100)] = (90, 90, 200)
        return b


WORT = {"wort": R.Field("wort", "stelle", 380, 280, 300, 80)}


def lauf(welt, quelle, felder, sekunden):
    return R.Run(welt, welt.window(7), dict(felder), Program(quelle, R.ABILITIES, felder), welt.rules, at_most_s=sekunden).execute()


def test_woerter_abtippen_ist_eine_zeile_und_dasselbe_wort_zweimal_haelt_ihn_nicht_auf():
    w = Woerter()
    v = lauf(w, M.TYPE, WORT, 12.0)
    assert w.geschafft >= 8 and w.falsch == 0 and v.ending == "zeit" and v.points == w.geschafft and v.unit == "Wörter", (w.geschafft, w.falsch, v.text)
    assert R.Reflexes.went_well(v)
    assert ("runter", "shift+b") in [g[:2] for g in w.done]  # Baum gross


def test_kennt_windows_den_text_nicht_sagt_die_absage_wie_es_trotzdem_geht():
    w = Woerter(lesbar=False)
    v = lauf(w, M.TYPE, WORT, 20.0)
    assert v.ending == "fehler" and "Lesen Sie die Wörter selbst im Bild" in v.text and "for w in" in v.text and not w.geschafft
    w = Woerter(lesbar=False)
    v = lauf(w, 'for w in ["haus", "aus", "Baum", "wolke", "wolke"]:\n    tippe(w, wo="wort")', WORT, 20.0)
    assert w.geschafft == 5 and w.falsch == 0 and v.points == 5, (w.geschafft, w.falsch, v.points)


def test_kommt_nichts_an_hoert_er_auf_und_in_ein_passwortfeld_schreibt_er_nie():
    w = Woerter(hoert=False)
    v = lauf(w, M.TYPE, WORT, 40.0)
    assert v.ending == "wirkungslos" and "klicken" in v.text and len([g for g in w.done if g[0] == "runter"]) <= 3 * 5
    w = Woerter()
    w.fokus_ = Target(w.prozess_, w.titel_, "Passwort", "edit", password=True)
    v = lauf(w, M.TYPE, WORT, 5.0)
    assert v.ending == "gesperrt" and not [g for g in w.done if g[0] == "runter"]


def test_fehlt_das_feld_tippt_er_nicht_ewig_dessen_namen():
    w = Woerter()
    v = lauf(w, M.TYPE, {}, 10.0)
    assert v.ending == "fehler" and "Feld «wort» gibt es nicht" in v.text and len([g for g in w.done if g[0] == "runter"]) == 8


FORMEN = [lambda n: n % 5 == 0, lambda n: (n // 40) % 6 < 3, lambda n: (n % 40) > 20, lambda n: n % 40 > n // 40, lambda n: abs(n % 40 - 20) < 6, lambda n: abs(n // 40 - 20) < 6, lambda n: (n % 40 - 20) ** 2 + (n // 40 - 20) ** 2 < 200, lambda n: (n % 40 - 20) ** 2 + (n // 40 - 20) ** 2 > 250]


class Paare(sw.Welt):
    """Vier mal vier Karten, je zwei gleich. Zwei verschiedene drehen sich nach 0.9 s wieder um; bis dahin nimmt es keinen Klick."""
    def __init__(self, saat=1):
        super().__init__()
        self.karten = [*range(8), *range(8)]
        random.Random(saat).shuffle(self.karten)
        self.open, self.weg, self.zu, self.clicks, self.umsonst = [], set(), 0.0, 0, 0

    def weiter(self):
        if len(self.open) == 2 and self.clock() > self.zu:
            self.open = []

    def clicked(self, x, y):
        s, z = int((x - 200) // 140), int((y - 60) // 140)
        i = z * 4 + s
        self.clicks += 1
        if not (0 <= s < 4 and 0 <= z < 4) or len(self.open) == 2 or i in self.open or i in self.weg:
            self.umsonst += 1
            return
        self.open.append(i)
        if len(self.open) == 2:
            a, b = self.open
            if self.karten[a] == self.karten[b]:
                self.weg |= {a, b}
                self.open = []
            else:
                self.zu = self.clock() + 0.9

    def bild(self):
        b = np.full((700, 1000, 3), (24, 26, 34), np.uint8)
        for i, k in enumerate(self.karten):
            x, y = 210 + 140 * (i % 4), 70 + 140 * (i // 4)
            offen = i in self.weg or i in self.open
            b[y:y + 120, x:x + 120] = (244, 240, 228) if offen else (80, 86, 155)
            if offen:
                n = np.arange(1600).reshape(40, 40)
                b[y + 20:y + 100, x + 20:x + 100][np.kron(np.vectorize(FORMEN[k])(n), np.ones((2, 2), bool)).astype(bool)] = (30, 30, 40)  # alle gleich dunkel: An der Farbe erkennt man sie nicht
        return b


KARTEN = {"karten": R.Field("karten", "raster", 200, 60, 560, 560, 4, 4)}


@pytest.mark.parametrize("saat", [1, 2, 3])
def test_paare_aufdecken_mit_dem_muster(saat):
    w = Paare(saat)
    v = lauf(w, M.REMEMBER, KARTEN, 60.0)
    assert len(w.weg) == 16 and v.ending == "fertig" and w.umsonst == 0 and w.clicks <= 30, (w.clicks, w.umsonst, v.text)


def test_gleiches_hat_dieselbe_nummer_auch_wenn_es_ein_wenig_verrutscht_ist():
    w = Paare()
    w.weg = set(range(16))
    v = lauf(w, 'notiz([nummer("karten", s, z) for z in range(4) for s in range(4)])', KARTEN, 5.0)
    nummern = eval(v.notes[0])
    assert all((nummern[a] == nummern[b]) == (w.karten[a] == w.karten[b]) for a in range(16) for b in range(16))


@pytest.mark.parametrize("x, y, b", [(200, 60, 560), (215, 72, 540), (190, 55, 580)])
def test_ein_ungefaehr_benanntes_raster_genuegt(x, y, b):
    """Claude schätzt die Box aus dem Bild; am 25.12.2026 lag sie 10 bis 15 Pixel daneben, und jede Karte galt als eine andere."""
    w = Paare(2)
    v = lauf(w, M.REMEMBER, {"karten": R.Field("karten", "raster", x, y, b, b, 4, 4)}, 60.0)
    assert len(w.weg) == 16 and w.clicks <= 30, (w.clicks, v.text)


def zeichen(art, farbe, grund=(255, 255, 255), g=60, x=50.0, y=50.0):
    """Eine Form in dieser Farbe, mit weichem Rand wie im Browser, 100 mal 100."""
    yy, xx = np.mgrid[0:100, 0:100].astype(float)
    u, v, r = xx - x, yy - y, g / 2
    d = {"kreis": r - np.hypot(u, v), "eck": r - np.maximum(abs(u), abs(v)), "raute": (r - abs(u) - abs(v)) * .7, "drei": np.minimum(r * .95 - v, (v + r - 2 * abs(u)) * .45), "ring": np.minimum(r - np.hypot(u, v), np.hypot(u, v) - r * .55)}[art]
    a = np.clip(d + .5, 0, 1)[:, :, None]
    return np.round(np.array(grund) * (1 - a) + np.array(farbe) * a).astype(np.uint8)


class Zwillinge(sw.Welt):
    """Fünf mal vier Karten, zehn Bilder: je Farbe ein Kreis und ein Quadrat, gleich gross. Zwei verschiedene drehen sich nach einer Sekunde wieder um; gefundene bleiben liegen oder verschwinden."""
    FARBEN = [(192, 57, 43), (36, 113, 163), (212, 172, 13), (30, 132, 73), (125, 60, 152)]

    def __init__(self, saat=1, bleibt=True, schon=(), ruecken=lambda i: (44, 95, 93), bilder=None):
        super().__init__()
        self.karten, self.bilder = [*range(10), *range(10)], bilder or [zeichen(a, f) for a in ("kreis", "eck") for f in self.FARBEN]
        random.Random(saat).shuffle(self.karten)
        self.bleibt, self.ruecken, self.open, self.weg, self.zu, self.clicks, self.umsonst = bleibt, ruecken, [], {i for i, k in enumerate(self.karten) if k in schon}, 0.0, 0, 0

    def passt(self, a, b): return self.karten[a] == self.karten[b]

    def weiter(self):
        if len(self.open) == 2 and self.clock() > self.zu:
            self.open = []

    def clicked(self, x, y):
        s, z, i = int((x - 150) // 140), int((y - 60) // 140), int((y - 60) // 140) * 5 + int((x - 150) // 140)
        self.clicks += 1
        if not (0 <= s < 5 and 0 <= z < 4) or len(self.open) == 2 or i in self.open or i in self.weg:
            self.umsonst += 1
            return
        self.open.append(i)
        if len(self.open) == 2:
            if self.passt(*self.open):
                self.weg |= set(self.open)
                self.open = []
            else:
                self.zu = self.clock() + 1.0

    def bild(self):
        self.weiter()
        b = np.full((700, 1000, 3), (233, 238, 240), np.uint8)
        for i, k in enumerate(self.karten):
            x, y, offen = 160 + 140 * (i % 5), 70 + 140 * (i // 5), i in self.weg or i in self.open
            if not (i in self.weg and not self.bleibt):
                b[y:y + 120, x:x + 120] = (255, 255, 255) if offen else self.ruecken(i)
                if offen:
                    b[y + 10:y + 110, x + 10:x + 110] = self.bilder[k]
        return b


ZWANZIG = {"karten": R.Field("karten", "raster", 150, 60, 700, 560, 5, 4)}


@pytest.mark.parametrize("bleibt", [True, False])
@pytest.mark.parametrize("saat", [1, 2, 3])
def test_gleiche_farbe_andere_form_ist_ein_anderes_bild(saat, bleibt):
    """Ein Kreis und ein Quadrat in derselben Farbe bekamen dieselbe Nummer: drei bis sechs von zehn Paaren, und trotzdem hiess es «fertig»."""
    w = Zwillinge(saat, bleibt)
    v = lauf(w, M.REMEMBER, ZWANZIG, 60.0)
    assert len(w.weg) == 20 and v.ending == "fertig" and w.umsonst == 0 and w.clicks <= 40, (len(w.weg), w.clicks, w.umsonst, v.ending, v.text)


@pytest.mark.parametrize("bleibt", [True, False])
def test_liegen_schon_paare_offen_nimmt_er_nur_den_rest(bleibt):
    """Der zweite Anlauf hielt sofort an, weil er auf offene Karten klickte."""
    w = Zwillinge(4, bleibt, schon=(0, 1, 2, 5, 6, 9))
    v = lauf(w, M.REMEMBER, ZWANZIG, 60.0)
    assert len(w.weg) == 20 and w.umsonst == 0 and w.clicks <= 16 and v.ending == "fertig", (len(w.weg), w.clicks, v.text)


def test_auch_wenn_jede_rueckseite_anders_aussieht():
    w = Zwillinge(5, ruecken=lambda i: (30 + 11 * i, 200 - 9 * i, 60 + 60 * (i % 3)))
    v = lauf(w, M.REMEMBER, ZWANZIG, 60.0)
    assert len(w.weg) == 20 and v.ending == "fertig", (len(w.weg), v.text)


def test_was_er_faelschlich_fuer_ein_paar_hielt_bemerkt_er_und_sieht_genauer_hin():
    fast = [zeichen("eck", f, g=60) for f in Zwillinge.FARBEN]
    for b in fast:  # dieselben Quadrate mit einer kleinen, blassen Kerbe
        b[40:52, 40:52] = b[40:52, 40:52] * 0.8 + 0.2 * 255
    w = Zwillinge(6, bilder=[zeichen("eck", f, g=60) for f in Zwillinge.FARBEN] + fast)
    v = lauf(w, M.REMEMBER, ZWANZIG, 90.0)
    assert len(w.weg) == 20 and v.ending == "fertig", (len(w.weg), w.clicks, v.text)


def test_bleibt_etwas_zu_heisst_es_nicht_fertig():
    class Nie(Zwillinge):  # zwei Karten haben kein Gegenstück
        def passt(self, a, b): return super().passt(a, b) and self.karten[a] != 3
    w = Nie(7)
    v = lauf(w, M.REMEMBER, ZWANZIG, 90.0)
    assert len(w.weg) == 18 and v.ending == "steht" and "2 Karten sind noch zu" in v.text, (len(w.weg), v.ending, v.text)


def test_verdeckt_braucht_ein_raster():
    v = lauf(Zwillinge(), 'verdeckt("feld")', {"feld": R.Field("feld", "stelle", 150, 60, 700, 560)}, 5.0)
    assert v.ending == "fehler" and "raster" in v.text


@pytest.mark.parametrize("grund, farbe", [((255, 255, 255), (30, 132, 73)), ((30, 34, 44), (212, 172, 13)), ((255, 255, 255), (190, 205, 235))])
def test_formen_trennt_er_auch_gross_und_blass(grund, farbe):
    """Ein grosses Zeichen füllt mehr als sein Grund, ein blasses hebt sich kaum ab; dasselbe Zeichen darf ein paar Pixel anderswo liegen."""
    class Lauf:
        is_strict = False
    arten = ("kreis", "eck", "raute", "drei", "ring")
    for g in (40, 60, 80):
        a = [L._feature(zeichen(x, farbe, grund, g)) for x in arten]
        b = [L._feature(zeichen(x, farbe, grund, g, 54.0, 47.0)) for x in arten]
        assert all(L._is_same(Lauf, a[i], b[k]) == (i == k) for i in range(5) for k in range(5)), (g, [[round(L._difference(x, y)) for y in b] for x in a])


def test_merkmale_sind_gleich_wo_auch_immer_das_zeichen_steht():
    a = np.full((100, 100, 3), 240, np.uint8)
    b = a.copy()
    a[30:70, 40:60] = b[36:76, 28:48] = 20
    assert L._difference(L._feature(a), L._feature(b)) < 1
    b[:] = 240
    b[40:60, 30:70] = 20
    assert L._difference(L._feature(a), L._feature(b)) > 40
    assert L._difference(L._feature(a), L._feature(np.full((100, 100, 3), 240, np.uint8))) == 255
