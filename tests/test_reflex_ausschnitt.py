"""Ein Foto des ganzen Fensters dauert unter Windows das Vierfache eines Spielfelds (24.12.2026: 62 gegen 15 ms). Darum fotografiert ein Reflex nur, was sein Programm braucht, auch wenn Claude kein feld nannte."""
import random

import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.safety.gatekeeper import Target
from morph.reflex.reflex_language import Program


class Tafel(sw.Welt):
    """Ein Feld von 200 mal 160 irgendwo im Fenster wechselt bei jeder richtigen Taste die Farbe; dazu eine Marke. Ein Foto kostet je Fläche."""
    titel_ = "Spiel - Google Chrome"
    FARBEN = {"a": (220, 40, 40), "s": (40, 160, 60), "d": (40, 80, 220)}

    def __init__(self, x=640, y=420, saat=1):
        super().__init__(links=0, oben=0, breite=1000, hoehe=700)
        self.x, self.y, self.w, self.dran, self.richtig, self.falsch, self.fotos, self.aus = x, y, random.Random(saat), "a", 0, 0, [], False
        self.marke, self.gezeigt = (100, 100), [(-1e9, "a")]

    def photo(self, l, o, b, h):
        self.fotos.append((b, h))
        self.sleep(0.015 + 0.066 * b * h / 1e6)
        return super().photo(l, o, b, h)

    def bild(self):
        b = np.full((700, 1000, 3), 240, np.uint8)
        zu_sehen = next(z for ab, z in reversed(self.gezeigt) if ab <= self.clock())
        b[self.y:self.y + 160, self.x:self.x + 200] = self.FARBEN[zu_sehen]
        mx, my = self.marke
        b[my:my + 20, mx:mx + 20] = 20
        b[my + 6:my + 14, mx + 6:mx + 14] = (250, 200, 0)
        return b

    def key(self, kombi):
        if self.aus:
            return
        if kombi != self.dran:
            self.falsch += 1
            return
        self.richtig += 1
        self.dran = self.w.choice([k for k in "asd" if k != kombi])
        self.gezeigt = [*self.gezeigt[-20:], (self.clock() + 0.02, self.dran)]

    def quick_click(self, x, y): self.click(x, y, "flink")
    def target_at(self, x, y): return Target(self.prozess_, self.titel_, "", "document")


def lauf(w, programm, felder=None, sekunden=6.0):
    einer = R.Run(w, w.window(7), felder or {}, Program(programm, R.ABILITIES, felder or {}), w.rules, at_most_s=sekunden)
    return einer.execute(), einer


NACH_FARBE = """
while True:
    f = farbe(700, 480)
    if aehnlich(f, (220, 40, 40)):
        taste("a")
    elif aehnlich(f, (40, 160, 60)):
        taste("s")
    elif aehnlich(f, (40, 80, 220)):
        taste("d")
    warte_neu((700, 480), 0.3)
"""


def test_ohne_felder_sieht_er_bald_nur_noch_dorthin_wo_sich_etwas_tut():
    w = Tafel()
    v, einer = lauf(w, NACH_FARBE)
    l, o, r, u = einer._narrowed
    assert v.ending == "zeit" and w.falsch == 0 and l <= 640 and o <= 420 and r >= 840 and u >= 580 and (r - l) * (u - o) < 0.2 * 700000
    assert sum(b * h == 700000 for b, h in w.fotos) < 40 and w.richtig > 100  # mit dem ganzen Fenster je Bild wären es höchstens 80


def test_tut_sich_dort_nichts_mehr_sieht_er_wieder_das_ganze_fenster_an():
    w = Tafel()

    def beim(jetzt):
        if w.richtig >= 30 and w.x == 640:
            w.x, w.y, w.umzug = 100, 300, len(w.fotos)  # das Spiel ist jetzt anderswo
    w.beim = beim
    v, einer = lauf(w, NACH_FARBE.replace('    warte_neu((700, 480), 0.3)', '    else:\n        taste("a")\n    warte_neu((700, 480), 0.05)'), sekunden=9.0)
    assert max(w.fotos[w.umzug - 5:w.umzug]) < (1000, 700) and (1000, 700) in w.fotos[w.umzug:]


def test_orte_neben_den_feldern_kommen_mit_aufs_selbe_bild():
    w = Tafel()
    v, einer = lauf(w, NACH_FARBE.replace("    f = farbe(700, 480)", '    f = farbe(700, 480)\n    g = farbe("knopf")'), {"knopf": R.Field("knopf", "stelle", 620, 380, 12, 12)})
    kleine = [f for f in w.fotos if f != (1000, 700)]
    assert w.falsch == 0 and len(w.fotos) - len(kleine) <= 3 and max(b * h for b, h in kleine) < 30000 and w.richtig > 120


@pytest.mark.parametrize("springt", [False, True])
def test_ein_bild_das_bleibt_sucht_er_zuerst_wo_es_war(springt):
    w = Tafel(x=300, y=300)
    muster = R.pack(w.bild()[100:120, 100:120].copy())
    orte = [(100 + 90 * i % 800, 80 + 130 * i % 500) for i in range(40)]
    if springt:
        w.beim = lambda jetzt: setattr(w, "marke", orte[int(jetzt * 50) % 40])
    v, einer = lauf(w, 'n = 0\nwhile True:\n    p = finde("marke")\n    if p:\n        n = n + 1\n        punkte(n)\n    warte(0.02)', {"marke": R.Field("marke", "bild", 100, 100, 20, 20, image=muster)}, 4.0)
    ganze = sum(f == (1000, 700) for f in w.fotos)
    assert v.points > 0.8 * (len(w.fotos) - ganze if not springt else ganze) and (ganze > 0.6 * len(w.fotos) if springt else ganze <= 3)
