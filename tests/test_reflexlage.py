"""Nie ins Leere klicken: Vor dem ersten Handgriff sieht der Reflex nach, ob seine Felder noch dort liegen, für jede Art Feld (reflex_outline.py)."""
import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R, reflex_outline as L
from test_reflex_ueben import LANGSAM, baue

GROSS = {"raster": (600, 480), "flaeche": (600, 480), "knopf": (120, 40)}


def seite(art="raster", x=300, y=150, z=1.0, inhalt=1, dunkel=False, b=1400, h=900):
    """Eine gewöhnliche Seite: Text am Rand, darin das Feld, jedes Mal mit anderem Inhalt."""
    fest, w = np.random.default_rng(5), np.random.default_rng(inhalt)
    a = np.full((h, b, 3), 250, np.uint8)
    for i in range(12):
        a[10:22, 20 + i * 40:20 + i * 40 + int(fest.integers(10, 36))] = 60
        a[60 + i * 30:68 + i * 30, 20:20 + int(fest.integers(60, 200))] = 90
    B, H, c = round(600 * z), round(480 * z), 24 * z
    if art == "raster":
        a[y:y + H, x:x + B] = 235
        for i in range(26):
            a[y:y + H, min(int(x + i * c), x + B - 1)] = 190
            a[min(int(y + i * c), y + H - 1), x:x + B] = 190
        for i, j in w.integers(0, 20, (40, 2)):
            a[int(y + j * c) + 1:int(y + (j + 1) * c), int(x + i * c) + 1:int(x + (i + 1) * c)] = w.integers(0, 200, 3)
    elif art == "flaeche":
        a[y:y + H, x:x + B] = 30
        for i, j in zip(w.integers(0, B - 30, 8), w.integers(0, H - 30, 8)):
            a[y + j:y + j + 30, x + i:x + i + 30] = w.integers(60, 255, 3)
        a[y + H + 8:y + H + 20, x:x + round(200 * z)] = 80
    elif art == "knopf":
        a[y:y + round(40 * z), x:x + round(120 * z)] = (40, 100, 220)
        a[y + round(14 * z):y + round(26 * z), x + round(30 * z):x + round(90 * z):max(1, round(8 * z))] = 255
    return 255 - a if dunkel else a


@pytest.mark.parametrize("art", GROSS)
def test_findet_jede_art_feld_wieder_auch_verschoben_anders_gross_und_dunkel(art):
    b, h = GROSS[art]
    u = L.outline(seite(art), (300, 150, b, h))
    assert L.is_valid(u) and sum(len(str(v)) for v in u.values()) < 13_000
    for bild in (seite(art, inhalt=7), seite(art, inhalt=7, dunkel=True)):
        g, um = L.compare(u, bild, (300, 150, b, h))
        assert g > 0.8 and max(map(abs, um)) < 0.6
    g, um = L.compare(u, seite(art, 306, 146, inhalt=3), (300, 150, b, h))
    assert g > L.SAME and abs(um[0] - 6) < 1.5 and abs(um[1] + 4) < 1.5
    for x, y, z in ((520, 260, 1.0), (340, 180, 1.25), (700, 300, 0.75)):
        bild = seite(art, x, y, z, inhalt=4)
        assert L.compare(u, bild, (300, 150, b, h))[0] < L.OTHER
        g, ort = L.search(u, bild)
        assert max(abs(p - q) for p, q in zip(ort, (x, y, b * z, h * z))) < 4, (ort, (x, y, z))
    assert L.search(u, seite("nichts")) is None


def test_zweimal_dasselbe_ist_nicht_sicher_und_eine_leere_flaeche_kein_umriss():
    u = L.outline(seite("knopf"), (300, 150, 120, 40))
    a = seite("knopf", 700, 300)
    a[600:640, 700:820] = a[300:340, 700:820]
    assert L.search(u, a) is None
    assert L.outline(np.full((600, 900, 3), 250, np.uint8), (200, 200, 300, 200)) is None
    assert not L.is_valid({"mass": [9, 9]}) and not L.is_valid(None) and not L.is_valid(u | {"kanten": "x"})


class Seite(sw.Welt):
    """Ein Feld mit bunten Zielen irgendwo auf einer Seite; beim Neuladen liegt es woanders."""
    titel_ = "Irgendetwas - Google Chrome"

    def __init__(self, wo=(300, 150, 1.0)):
        super().__init__(breite=1400, hoehe=900)
        self.w, self.wo, self.treffer, self.daneben, self.weg = np.random.default_rng(1), wo, 0, 0, False
        self._new()

    def _new(self): self.ziel = int(self.w.integers(1, 19)), int(self.w.integers(1, 15))
    def quick_click(self, x, y): self.click(x, y, "flink")

    def clicked(self, x, y):
        (l, o, z), c = self.wo, 30
        if (int((x - l) / z) // c, int((y - o) / z) // c) == self.ziel and not self.weg:
            self.treffer += 1
            self._new()
        else:
            self.daneben += 1

    def bild(self):
        l, o, z = self.wo
        a = seite("nichts" if self.weg else "flaeche", l, o, z, inhalt=9)
        if not self.weg:
            (s, r), c = self.ziel, 30 * z
            a[o + 4:o + round(476 * z), l + 4:l + round(596 * z)] = 30
            a[round(o + r * c) + 2:round(o + (r + 1) * c) - 2, round(l + s * c) + 2:round(l + (s + 1) * c) - 2] = (250, 120, 30)
        return a


FELD = [{"name": "feld", "art": "stelle", "x": 400, "y": 200, "x2": 1000, "y2": 680}]
SOFORT = LANGSAM.replace(", (240, 150, 40)", "").format(w=0.05)


@pytest.mark.parametrize("wo", [(300, 150, 1.0), (560, 330, 1.0), (420, 200, 1.25)])
def test_liegt_das_feld_anderswo_findet_er_es_selbst_und_merkt_es_sich(wo, tmp_path):
    w = Seite()
    r, wz, _ = baue(w)
    r.path = tmp_path / "r.json"
    wz.do("sofort", "Ziele", felder=FELD, programm=SOFORT, hoechstens_s=3)
    assert w.treffer > 10 and w.daneben == 0 and r.all_reflexes["ziele"]["felder"][0]["umriss"]
    r2 = R.Reflexes(r.path, lambda: w)  # nach einem Neustart
    w.sleep(1)
    w.wo, n = wo, w.treffer
    _, v = r2.execute("Ziele", at_most_s=3)
    assert w.daneben == 0 and w.treffer > n + 10 and v.ending == "zeit"
    f = r2.all_reflexes["ziele"]["felder"][0]
    assert max(abs(f["x"] - wo[0]), abs(f["y"] - wo[1]), abs(f["b"] - 600 * wo[2])) < 5


def test_findet_er_es_nicht_klickt_er_gar_nicht_und_claude_sagt_ihm_wo():
    w = Seite()
    r, wz, _ = baue(w)
    wz.do("sofort", "Ziele", felder=FELD, programm=SOFORT, hoechstens_s=3)
    w.sleep(1)
    w.weg, n = True, len(w.done)
    text = wz.do("laufen", "Ziele")
    assert len(w.done) == n and "liegt nicht mehr dort" in text and "mit felder an den neuen Orten" in text and r.gehoert[-1] == "Das Feld liegt nicht mehr dort, wo ich es kenne. Ich sehe nach."
    w.weg, w.wo, w.f = False, (600, 200, 0.6), [100, 50, 1400, 900]  # viel kleiner: Claude sieht es im Bild
    text = wz.do("laufen", "Ziele", felder=[{"name": "feld", "art": "stelle", "x": 700, "y": 250, "x2": 1060, "y2": 538}], hoechstens_s=3)
    assert "lief, bis die Zeit um war" in text and w.daneben == 0
    with pytest.raises(R.ReflexError):
        wz.do("laufen", "Ziele", felder=[{"name": "anderes", "art": "stelle", "x": 700, "y": 250, "x2": 1060, "y2": 538}])


def test_verrutscht_es_mitten_im_lauf_haelt_er_an_und_findet_es_wieder():
    w = Seite()
    r, wz, _ = baue(w)
    wz.do("sofort", "Ziele", felder=FELD, programm=SOFORT, hoechstens_s=3)
    w.sleep(1)
    n = w.treffer
    w.beim = lambda jetzt: setattr(w, "wo", (420, 260, 1.0)) if w.treffer > n + 15 else None
    r.execute("Ziele", at_most_s=8)
    assert w.treffer > n + 60 and w.daneben <= 12


def test_auch_orte_als_zahlen_im_programm_wandern_mit():
    w = Seite()
    r, wz, _ = baue(w)
    fest = "for i in range(4):\n    klick(500 + 60 * i, 300)\n    warte(0.05)"
    w.clicked = lambda x, y: orte.append((x, y)) or setattr(w, "ziel", (int(w.w.integers(1, 19)), int(w.w.integers(1, 15))))
    orte = []
    wz.do("sofort", "Vier", felder=FELD, programm=fest, hoechstens_s=3)
    davor, orte = orte[:4], []
    w.sleep(1)
    w.wo = (420, 260, 1.0)
    r.execute("Vier", at_most_s=3)
    assert [(round(x - a), round(y - b)) for (x, y), (a, b) in zip(orte, davor)] == [(120, 110)] * 4


def test_zieht_die_ganze_welt_unter_der_figur_durch_heisst_das_nicht_verrutscht():
    """Ein Spiel füllt das Fenster, und sein Grund wandert mit: Am Umriss erkennt er dieses Feld nie wieder, also verlässt er sich nicht darauf (24.12.2026, im Browser nachgestellt)."""
    import numpy as np

    import spielwelt as sw
    from morph.reflex import reflexes as R

    class Wandert(sw.Welt):
        titel_ = "Spiel - Google Chrome"
        punkte = np.random.default_rng(2).integers(0, 3400, (900, 2))

        def __init__(self):
            super().__init__()
            self.x = self.y = 900.0
            self.um = None

        def weiter(self):
            jetzt = self.clock()
            dt, self.um = min(jetzt - (self.um or jetzt), 0.1), jetzt
            self.x = min(max(self.x + (("d" in self.held_keys) - ("a" in self.held_keys)) * 300 * dt, 0), 2500)
            self.y = min(max(self.y + (("s" in self.held_keys) - ("w" in self.held_keys)) * 300 * dt, 0), 1900)

        def sleep(self, s):
            super().sleep(s)
            self.weiter()

        def bild(self):
            self.weiter()
            b = np.full((700, 1000, 3), 245, np.uint8)
            b[int(-self.y / 2 % 40)::40] = b[:, int(-self.x / 2 % 40)::40] = 225
            for px, py in self.punkte - (int(self.x), int(self.y)):
                if 8 < px < 990 and 8 < py < 690:
                    b[py - 7:py + 7, px - 7:px + 7] = (240, 160, 30)
            b[330:370, 480:520] = (30, 90, 200)
            return b
    w = Wandert()
    r = R.Reflexes(None, lambda: w, lambda m: None)
    r.explores = False
    wz = R.ReflexTool(sw.werkzeuge(w), r)
    ganz = [{"name": "feld", "art": "stelle", "x": 100, "y": 50, "x2": 1099, "y2": 749}]
    quelle = 'while True:\n    f = flecken("feld", (30, 90, 200))\n    if f:\n        tasten(["d"] if int(zeit()) % 4 < 2 else ["a"])\n    warte_neu("feld", 0.1)'
    wz.do("ueben", "Wandern", felder=ganz, programm='while True:\n    f = flecken("feld", (1, 2, 3))\n    if f:\n        taste("d")\n    warte(0.1)', hoechstens_s=3)  # er tut nichts: Daraus lernt er auch nichts
    w.x = w.y = 1300.0
    text = wz.do("ueben", "Wandern", programm=quelle, hoechstens_s=5)
    assert "verrutscht" not in text and "liegt nicht mehr dort" not in text, text
    r.after_task()
    r.all_reflexes.clear()
    assert "Das kann er" in wz.do("sofort", "Wandern", felder=ganz, programm=quelle, hoechstens_s=6)
    r.after_task()
    w.x, w.y = 2100.0, 300.0
    _, v = r.execute("wandern", at_most_s=4)
    assert v.ending == "zeit" and v.hands >= 2
