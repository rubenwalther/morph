"""Ein nachgebauter Schreibtisch für Reflexe: ein Fenster mit einem Blockspiel oder einer Klickfolge, gemalt in echte Pixel. Die Hände wirken wirklich, und Windows antwortet mit Verzug.
Die Uhr ist echt, nur Warten wird übersprungen: Was ein Reflex rechnet, kostet ihn also Zeit im Spiel, und ein Test dauert trotzdem nur Sekunden."""
import random
import time
from types import SimpleNamespace as N

import numpy as np

from dirigent.konfig import WURZEL, lies_regeln
from dirigent.pfoertner import Lage
from dirigent.reflexe import Fenster

REGELN = lies_regeln(WURZEL / "regeln.toml")


class Welt:
    """Wie reflexe.Boden, ohne Windows und ohne Fäden."""
    faeden = False
    prozess_, titel_ = "chrome.exe", "Seite - Google Chrome"

    def __init__(self, links=100, oben=50, breite=1000, hoehe=700):
        self.regeln, self.f, self._davor = REGELN, [links, oben, breite, hoehe], 0.0
        self.vorn_, self.maus_weg, self.esc_, self.redet = 7, False, False, False
        self.unten, self.getan, self.fokus_, self.schwarz = set(), [], Lage(self.prozess_, self.titel_, "", "document"), []
        self.fragen = 0
        self.beim = lambda jetzt: None  # was von aussen geschieht, während er läuft

    # -- Uhr --
    def uhr(self): return time.perf_counter() + self._davor
    def schlafe(self, s):
        self._davor += max(s, 0.0)
        self.weiter()
        self.beim(self.uhr())
    def weiter(self): pass

    # -- Fenster --
    def vorn(self): return self.vorn_
    def gehoert(self, hwnd, haupt): return hwnd == haupt
    def titel(self, hwnd): return self.titel_ if hwnd == 7 else "Anderes Fenster"
    def prozess(self, hwnd): return self.prozess_ if hwnd == 7 else "notepad.exe"
    def fenster(self, hwnd): return Fenster(hwnd, self.prozess(hwnd), self.titel(hwnd), *self.f)
    def eigenes(self, hwnd): return False
    def alle(self): return [self.fenster(7), self.fenster(8)]
    def nach_vorn(self, hwnd):
        self.vorn_ = hwnd
        return True
    def stelle(self, f, breite, hoehe):
        self.f = [f.links, f.oben, breite, hoehe]
        return self.fenster(f.hwnd)
    def fenster_bei(self, x, y): return self.vorn_

    # -- sehen --
    def bild(self): raise NotImplementedError
    def foto(self, l, o, b, h):
        self.weiter()
        ganz = np.zeros((self.f[1] + self.f[3] + 200, self.f[0] + self.f[2] + 200, 3), np.uint8)
        ganz[self.f[1]:self.f[1] + self.f[3], self.f[0]:self.f[0] + self.f[2]] = self.bild()[:self.f[3], :self.f[2]]
        return ganz[o:o + h, l:l + b].copy()
    def gesperrte(self): return self.schwarz
    def fertig(self): pass
    def lage_fokus(self):
        self.fragen += 1
        return self.fokus_
    def lage_bei(self, x, y): return Lage(self.prozess_, self.titel_, "", "document")

    # -- Hände --
    def runter(self, kombi):
        assert kombi not in self.unten
        self.weiter()
        self.unten.add(kombi)
        self.getan.append(("runter", kombi, round(self.uhr(), 3)))
        self.taste(kombi)
    def hoch(self, kombi):
        self.unten.discard(kombi)
        self.getan.append(("hoch", kombi, round(self.uhr(), 3)))
    def taste(self, kombi): pass
    def klick(self, x, y, art):
        self.weiter()
        self.getan.append((art, x, y))
        self.geklickt(x - self.f[0], y - self.f[1])
    def geklickt(self, x, y): pass
    def bewege(self, x, y): self.getan.append(("bewege", x, y))
    def ziehe(self, x0, y0, x1, y1): self.getan.append(("ziehe", x0, y0, x1, y1))
    def maus_merken(self): self.maus_weg = False
    def maus_genommen(self): return self.maus_weg
    def maus_frei(self): pass
    def esc(self): return self.esc_
    def spricht(self): return self.redet


STEINE = [((0, 240, 240), [[(0, 0), (1, 0), (2, 0), (3, 0)], [(1, 0), (1, 1), (1, 2), (1, 3)]]), ((240, 220, 0), [[(0, 0), (1, 0), (0, 1), (1, 1)]]),
          ((170, 40, 230), [[(1, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (2, 1), (1, 2)], [(0, 1), (1, 1), (2, 1), (1, 2)], [(1, 0), (0, 1), (1, 1), (1, 2)]]),
          ((240, 140, 0), [[(2, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (1, 2), (2, 2)], [(0, 1), (1, 1), (2, 1), (0, 2)], [(0, 0), (1, 0), (1, 1), (1, 2)]]),
          ((40, 80, 240), [[(0, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (2, 0), (1, 1), (1, 2)], [(0, 1), (1, 1), (2, 1), (2, 2)], [(1, 0), (1, 1), (0, 2), (1, 2)]]),
          ((30, 200, 60), [[(1, 0), (2, 0), (0, 1), (1, 1)], [(1, 0), (1, 1), (2, 1), (2, 2)]]), ((230, 30, 30), [[(0, 0), (1, 0), (1, 1), (2, 1)], [(2, 0), (1, 1), (2, 1), (1, 2)]])]


class Blockspiel(Welt):
    """10 mal 20, wie im Netz: Pfeile schieben und drehen, Leertaste lässt fallen. Der Stein sinkt alle 0.45 s, jede volle Reihe macht es etwas schneller."""
    titel_, B, H, C, X, Y = "Blockspiel - Google Chrome", 10, 20, 26, 360, 90

    def __init__(self, saat=1, **wo):
        super().__init__(**wo)
        self.w = random.Random(saat)
        self.neu()

    def neu(self):
        self.feld, self.reihen, self.steine, self.aus = [[None] * self.B for _ in range(self.H)], 0, 0, False
        self.sinkt = self.uhr()
        self._naechster()

    def _naechster(self):
        self.farbe, self.lagen = self.w.choice(STEINE)
        self.dreh, self.x, self.y, self.steine = 0, 3, 0, self.steine + 1
        self.aus = self.aus or not self._geht(0, 3, 0)

    def _geht(self, dreh, x, y):
        return all(0 <= x + a < self.B and y + b < self.H and (y + b < 0 or self.feld[y + b][x + a] is None) for a, b in self.lagen[dreh % len(self.lagen)])

    def _liegt(self):
        for a, b in self.lagen[self.dreh % len(self.lagen)]:
            self.feld[self.y + b][self.x + a] = self.farbe
        rest = [z for z in self.feld if None in z]
        self.reihen += self.H - len(rest)
        self.feld = [[None] * self.B for _ in range(self.H - len(rest))] + rest
        self._naechster()

    def weiter(self):
        takt = max(0.12, 0.45 - 0.01 * self.reihen)
        while not self.aus and self.uhr() - self.sinkt > takt:
            self.sinkt += takt
            if self._geht(self.dreh, self.x, self.y + 1):
                self.y += 1
            else:
                self._liegt()

    def taste(self, kombi):
        if kombi == "r" or self.aus and kombi in ("Return", "enter"):  # wie fast überall: R jederzeit, Enter nach dem Ende
            return self.neu()
        if self.aus:
            return
        if kombi in ("left", "right") and self._geht(self.dreh, self.x + (d := 1 if kombi == "right" else -1), self.y):
            self.x += d
        elif kombi == "up" and self._geht(self.dreh + 1, self.x, self.y):
            self.dreh += 1
        elif kombi == "down" and self._geht(self.dreh, self.x, self.y + 1):
            self.y += 1
        elif kombi == "space":
            while self._geht(self.dreh, self.x, self.y + 1):
                self.y += 1
            self._liegt()
            self.sinkt = self.uhr()

    def bild(self):
        b = np.full((700, 1000, 3), (24, 26, 34), np.uint8)
        X, Y, C = self.X, self.Y, self.C
        b[Y - 4:Y + self.H * C + 4, X - 4:X + self.B * C + 4] = (90, 94, 110)
        b[Y:Y + self.H * C, X:X + self.B * C] = (12, 13, 18)
        stein = [(self.x + a, self.y + c, self.farbe) for a, c in self.lagen[self.dreh % len(self.lagen)]] if not self.aus else []
        for x, y, f in [*((x, y, f) for y, z in enumerate(self.feld) for x, f in enumerate(z) if f), *stein]:
            if y >= 0:
                b[Y + y * C + 1:Y + (y + 1) * C - 1, X + x * C + 1:X + (x + 1) * C - 1] = f
                b[Y + y * C + 1:Y + y * C + 4, X + x * C + 1:X + (x + 1) * C - 1] = [min(255, v + 60) for v in f]  # ein Glanz oben, wie bei jedem solchen Spiel
        if self.aus:
            b[300:340, 420:560] = (200, 40, 40)
        for x in range(40, 90):  # links am Rand, wie auf jeder solchen Seite: eine Taste mit einem R darauf
            b[620:664, x] = (70, 74, 88)
        for y, zeile in enumerate(("1111 ", "1   1", "1   1", "1111 ", "1 1  ", "1  1 ", "1   1")):
            for x, z in enumerate(zeile):
                if z == "1":
                    b[628 + y * 4:632 + y * 4, 55 + x * 4:59 + x * 4] = 235
        return b


class Klickfolge(Welt):
    """«Als PDF sichern»: fünf Knöpfe hintereinander, und jeder erscheint erst eine Weile nach dem Klick davor. Wer zu früh klickt, trifft nichts."""
    prozess_, titel_ = "tabellen.exe", "Umsatz.xlsx - Tabellen"
    KNOEPFE = [("Datei", 40, 30, 60, 26), ("Exportieren", 40, 180, 160, 28), ("PDF", 420, 260, 90, 30), ("Querformat", 420, 330, 130, 30), ("Fertigstellen", 640, 460, 120, 34)]
    VERZUG = [0.0, 0.15, 0.4, 0.25, 0.3]

    def __init__(self, **wo):
        super().__init__(**wo)
        self.fokus_ = Lage(self.prozess_, self.titel_, "Blatt", "custom")
        self.zurueck()

    def zurueck(self):
        self.schritt, self.seit, self.fehl = 0, -1e9, 0

    def da(self, i):
        return i <= self.schritt and (i < self.schritt or self.uhr() - self.seit >= self.VERZUG[i]) if i < len(self.KNOEPFE) else False

    def geklickt(self, x, y):
        for i in range(len(self.KNOEPFE) - 1, -1, -1):
            _, l, o, b, h = self.KNOEPFE[i]
            if self.da(i) and l <= x < l + b and o <= y < o + h:
                if i == self.schritt:
                    self.schritt, self.seit = i + 1, self.uhr()
                return
        self.fehl += 1

    def taste(self, kombi):
        if kombi == "Escape":
            self.zurueck()

    def lage_bei(self, x, y):
        for i, (name, l, o, b, h) in enumerate(self.KNOEPFE):
            if self.da(i) and l <= x - self.f[0] < l + b and o <= y - self.f[1] < o + h:
                return Lage(self.prozess_, self.titel_, name, "button")
        return Lage(self.prozess_, self.titel_, "Blatt", "custom")

    def bild(self):
        b = np.full((700, 1000, 3), 245, np.uint8)
        b[60:700, 0:1000:80] = 215
        for i, (_, l, o, br, h) in enumerate(self.KNOEPFE):
            if self.da(i):
                b[o:o + h, l:l + br] = (60, 120, 200) if i % 2 else (230, 232, 238)
                b[o + h // 2 - 2:o + h // 2 + 2, l + 10:l + br - 10] = 30
        if self.schritt == len(self.KNOEPFE):
            b[640:680, 300:700] = (40, 160, 90)
        return b


def abbild(welt):
    """Das Bild, wie Claude es sähe: hier so gross wie der Schirm."""
    from dirigent.koordinaten import Abbild
    return Abbild(0, 0, 1484, 835, 1484, 835)


def werkzeuge(welt):
    """Gerade so viel von werkzeuge.Werkzeuge, wie reflexe.Werkzeug braucht."""
    import threading
    return N(abbild=abbild(welt), stopp=threading.Event(), _vorbei=lambda: False, _maus_frei=lambda: None)


# So schreibt es Claude (nach einem seiner Programme gekürzt): Stein finden, jede Lage durchrechnen, hinschieben, fallen lassen
BLOCKSPIEL = """B, H = 10, 20
FORMEN = [
 [[(0,0),(1,0),(2,0),(3,0)], [(0,0),(0,1),(0,2),(0,3)]],
 [[(0,0),(1,0),(0,1),(1,1)]],
 [[(1,0),(0,1),(1,1),(2,1)], [(0,0),(0,1),(1,1),(0,2)], [(0,0),(1,0),(2,0),(1,1)], [(1,0),(0,1),(1,1),(1,2)]],
 [[(2,0),(0,1),(1,1),(2,1)], [(0,0),(0,1),(0,2),(1,2)], [(0,0),(1,0),(2,0),(0,1)], [(0,0),(1,0),(1,1),(1,2)]],
 [[(0,0),(0,1),(1,1),(2,1)], [(0,0),(1,0),(0,1),(0,2)], [(0,0),(1,0),(2,0),(2,1)], [(1,0),(1,1),(0,2),(1,2)]],
 [[(1,0),(2,0),(0,1),(1,1)], [(0,0),(0,1),(1,1),(1,2)]],
 [[(0,0),(1,0),(1,1),(2,1)], [(1,0),(0,1),(1,1),(0,2)]],
]

def stein(feld):
    # der fallende Stein: die obersten vier zusammenhängenden Zellen
    for y in range(4):
        for x in range(B):
            if feld[y][x]:
                f, offen, zellen = feld[y][x], [(x, y)], []
                while offen:
                    a, b = offen.pop()
                    if (a, b) in zellen or not (0 <= a < B and 0 <= b < H) or feld[b][a] != f:
                        continue
                    zellen.append((a, b))
                    offen += [(a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)]
                return zellen if len(zellen) == 4 else None
    return None

def form_von(zellen):
    mx, my = min(x for x, y in zellen), min(y for x, y in zellen)
    norm = sorted((x - mx, y - my) for x, y in zellen)
    for i, lagen in enumerate(FORMEN):
        for j, l in enumerate(lagen):
            if sorted(l) == norm:
                return i, j, mx
    return None

def bewerte(feld):
    loecher, hoehen = 0, []
    for x in range(B):
        y = 0
        while y < H and feld[y][x] == 0:
            y += 1
        hoehen.append(H - y)
        for k in range(y, H):
            if feld[k][x] == 0:
                loecher += 1
    return -0.51 * sum(hoehen) - 0.8 * loecher - 0.18 * sum(abs(hoehen[i] - hoehen[i + 1]) for i in range(B - 1))

def beste(feld, lagen):
    best = None
    for nr, form in enumerate(lagen):
        breit = max(dx for dx, dy in form) + 1
        for x in range(B - breit + 1):
            y = -1
            while all(y + 1 + dy < H and feld[y + 1 + dy][x + dx] == 0 for dx, dy in form):
                y += 1
            if y < 0:
                continue
            neu = [z.copy() for z in feld]
            for dx, dy in form:
                neu[y + dy][x + dx] = 1
            voll = sum(1 for z in neu if 0 not in z)
            neu = [[0] * B for i in range(voll)] + [z for z in neu if 0 in z]
            w = bewerte(neu) + 0.76 * voll
            if best is None or w > best[0]:
                best = (w, nr, x, y, voll)
    return best

reihen = 0
taste("r")
warte(0.05)
while True:
    feld = raster("brett")
    z = stein(feld)
    if z is None:
        warte(0.02)
        if zeit() > 3 and any(feld[0]):
            break
        continue
    f = form_von(z)
    if f is None:
        warte(0.02)
        continue
    leer = [r.copy() for r in feld]
    for x, y in z:
        leer[y][x] = 0
    i, j, x0 = f
    b = beste(leer, FORMEN[i])
    if b is None:
        break
    drehen = (b[1] - j) % len(FORMEN[i])
    taste("up", drehen)
    warte(0.02)
    jetzt = stein(raster("brett"))
    if jetzt:
        x0 = min(x for x, y in jetzt)
    taste("right" if b[2] > x0 else "left", abs(b[2] - x0))
    zeige("brett", b[2], b[3])
    taste("space")
    reihen += b[4]
    punkte(reihen)
    warte(0.03)
"""
