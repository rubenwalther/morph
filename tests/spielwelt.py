"""Ein nachgebauter Schreibtisch für Reflexe: ein Fenster mit einem Blockspiel oder einer Klickfolge, gemalt in echte Pixel. Die Hände wirken wirklich, und Windows antwortet mit Verzug.

The clock of this world is its own. Waiting costs no real time, and what a reflex calculates costs it time in the game: the same on every PC (Welt.clock).
Until 2026-12-30 that was the real time it took, so the same game was won here and lost on a busy or slow machine, such as the one of GitHub."""
import random
import time
from types import SimpleNamespace as N

import numpy as np

from morph.common.configuration import ROOT, read_rules
from morph.safety.gatekeeper import Target
from morph.reflex.reflexes import Window
from program_parts import tool_groups

REGELN = read_rules(ROOT / "regeln.toml")


class Welt:
    """Wie reflexes.Ground, ohne Windows und ohne Fäden."""
    threads = False
    prozess_, titel_ = "chrome.exe", "Seite - Google Chrome"

    # so much it calculates with every image: looking and clicking took 5 ms on a laptop from 2016 (measured 2026-12-30; steering takes longer, see
    # steuerwelt.py). Of that so much passes each time it looks at the clock, and looking takes a moment too: whoever only waits for a time gets there
    CALCULATES_S, STEP_S, LOOK_S = 0.005, 0.001, 0.00002

    def __init__(self, links=100, oben=50, breite=1000, hoehe=700):
        self.rules, self.f = REGELN, [links, oben, breite, hoehe]
        self._now, self._still_calculates = 1000.0, 0.0
        self.vorn_, self.maus_weg, self.esc_, self.talking = 7, False, False, False
        self.held_keys, self.done, self.fokus_, self.schwarz = set(), [], Target(self.prozess_, self.titel_, "", "document"), []
        self.fragen = 0
        self.beim = lambda jetzt: None  # was von aussen geschieht, während er läuft

    # -- Uhr --
    def clock(self):
        step = min(self._still_calculates, self.STEP_S)
        self._still_calculates -= step
        self._now += step + self.LOOK_S
        return self._now
    def saw_an_image(self):
        """What the last image gave it to calculate is done by now, and the next one begins."""
        self._now, self._still_calculates = self._now + self._still_calculates, self.CALCULATES_S
    def sleep(self, s):
        self._now, self._still_calculates = self._now + self._still_calculates + max(s, 0.0), 0.0
        self.weiter()
        self.beim(self.clock())
    def weiter(self): pass

    # -- Fenster --
    def front(self): return self.vorn_
    def belongs_to(self, hwnd, main): return hwnd == main
    def title(self, hwnd): return self.titel_ if hwnd == 7 else "Anderes Fenster"
    def process(self, hwnd): return self.prozess_ if hwnd == 7 else "notepad.exe"
    def window(self, hwnd): return Window(hwnd, self.process(hwnd), self.title(hwnd), *self.f)
    def is_own(self, hwnd): return False
    def all_windows(self): return [self.window(7), self.window(8)]
    def bring_to_front(self, hwnd):
        self.vorn_ = hwnd
        return True
    def place_window(self, window, width, height):
        self.f = [window.left, window.top, width, height]
        return self.window(window.hwnd)
    def window_at(self, x, y): return self.vorn_

    # -- sehen --
    def bild(self): raise NotImplementedError
    def photo(self, left, top, width, height):
        self.saw_an_image()
        self.weiter()
        ganz = np.zeros((self.f[1] + self.f[3] + 200, self.f[0] + self.f[2] + 200, 3), np.uint8)
        ganz[self.f[1]:self.f[1] + self.f[3], self.f[0]:self.f[0] + self.f[2]] = self.bild()[:self.f[3], :self.f[2]]
        return ganz[top:top + height, left:left + width].copy()
    def blocked_areas(self): return self.schwarz
    def finish(self): pass
    def target_in_focus(self):
        self.fragen += 1
        return self.fokus_
    def target_at(self, x, y): return Target(self.prozess_, self.titel_, "", "document")

    # -- Hände --
    def press(self, combination):
        assert combination not in self.held_keys
        self.weiter()
        self.held_keys.add(combination)
        self.done.append(("runter", combination, round(self.clock(), 3)))
        self.key(combination)
    def release(self, combination):
        self.held_keys.discard(combination)
        self.done.append(("hoch", combination, round(self.clock(), 3)))
    def key(self, kombi): pass
    def click(self, x, y, kind):
        self.weiter()
        self.done.append((kind, x, y))
        self.clicked(x - self.f[0], y - self.f[1])
    def clicked(self, x, y): pass
    def move(self, x, y): self.done.append(("bewege", x, y))
    def drag(self, x0, y0, x1, y1): self.done.append(("ziehe", x0, y0, x1, y1))
    def remember_mouse(self): self.maus_weg = False
    def mouse_was_taken(self): return self.maus_weg
    def mouse_is_free(self): pass
    def esc(self): return self.esc_
    def is_talking(self): return self.talking


def in_real_time(world):
    """The same world with the real clock, for tests in which something really runs side by side."""
    return type(world.__name__, (world,), {"clock": staticmethod(time.perf_counter), "sleep": staticmethod(time.sleep)})


STEINE = [((0, 240, 240), [[(0, 0), (1, 0), (2, 0), (3, 0)], [(1, 0), (1, 1), (1, 2), (1, 3)]]), ((240, 220, 0), [[(0, 0), (1, 0), (0, 1), (1, 1)]]),
          ((170, 40, 230), [[(1, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (2, 1), (1, 2)], [(0, 1), (1, 1), (2, 1), (1, 2)], [(1, 0), (0, 1), (1, 1), (1, 2)]]),
          ((240, 140, 0), [[(2, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (1, 1), (1, 2), (2, 2)], [(0, 1), (1, 1), (2, 1), (0, 2)], [(0, 0), (1, 0), (1, 1), (1, 2)]]),
          ((40, 80, 240), [[(0, 0), (0, 1), (1, 1), (2, 1)], [(1, 0), (2, 0), (1, 1), (1, 2)], [(0, 1), (1, 1), (2, 1), (2, 2)], [(1, 0), (1, 1), (0, 2), (1, 2)]]),
          ((30, 200, 60), [[(1, 0), (2, 0), (0, 1), (1, 1)], [(1, 0), (1, 1), (2, 1), (2, 2)]]), ((230, 30, 30), [[(0, 0), (1, 0), (1, 1), (2, 1)], [(2, 0), (1, 1), (2, 1), (1, 2)]])]


class Blockspiel(Welt):
    """10 mal 20, wie im Netz: Pfeile schieben und drehen, Leertaste lässt fallen. Der Stein sinkt alle 0.45 s, jede volle Reihe macht es etwas schneller."""
    titel_, B, H, ctypes, X, Y = "Blockspiel - Google Chrome", 10, 20, 26, 360, 90

    def __init__(self, saat=1, **wo):
        super().__init__(**wo)
        self.w = random.Random(saat)
        self.neu()

    def neu(self):
        self.field, self.reihen, self.steine, self.aus = [[None] * self.B for _ in range(self.H)], 0, 0, False
        self.sinkt = self.clock()
        self._naechster()

    def _naechster(self):
        self.farbe, self.lagen = self.w.choice(STEINE)
        self.dreh, self.x, self.y, self.steine = 0, 3, 0, self.steine + 1
        self.aus = self.aus or not self._geht(0, 3, 0)

    def _geht(self, dreh, x, y):
        return all(0 <= x + a < self.B and y + b < self.H and (y + b < 0 or self.field[y + b][x + a] is None) for a, b in self.lagen[dreh % len(self.lagen)])

    def _liegt(self):
        for a, b in self.lagen[self.dreh % len(self.lagen)]:
            self.field[self.y + b][self.x + a] = self.farbe
        rest = [z for z in self.field if None in z]
        self.reihen += self.H - len(rest)
        self.field = [[None] * self.B for _ in range(self.H - len(rest))] + rest
        self._naechster()

    def weiter(self):
        takt = max(0.12, 0.45 - 0.01 * self.reihen)
        while not self.aus and self.clock() - self.sinkt > takt:
            self.sinkt += takt
            if self._geht(self.dreh, self.x, self.y + 1):
                self.y += 1
            else:
                self._liegt()

    def key(self, kombi):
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
            self.sinkt = self.clock()

    def bild(self):
        b = np.full((700, 1000, 3), (24, 26, 34), np.uint8)
        X, Y, C = self.X, self.Y, self.ctypes
        b[Y - 4:Y + self.H * C + 4, X - 4:X + self.B * C + 4] = (90, 94, 110)
        b[Y:Y + self.H * C, X:X + self.B * C] = (12, 13, 18)
        stein = [(self.x + a, self.y + c, self.farbe) for a, c in self.lagen[self.dreh % len(self.lagen)]] if not self.aus else []
        for x, y, f in [*((x, y, f) for y, z in enumerate(self.field) for x, f in enumerate(z) if f), *stein]:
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
        self.fokus_ = Target(self.prozess_, self.titel_, "Blatt", "custom")
        self.zurueck()

    def zurueck(self):
        self.schritt, self.since, self.fehl = 0, -1e9, 0

    def da(self, i):
        return i <= self.schritt and (i < self.schritt or self.clock() - self.since >= self.VERZUG[i]) if i < len(self.KNOEPFE) else False

    def clicked(self, x, y):
        for i in range(len(self.KNOEPFE) - 1, -1, -1):
            _, l, o, b, h = self.KNOEPFE[i]
            if self.da(i) and l <= x < l + b and o <= y < o + h:
                if i == self.schritt:
                    self.schritt, self.since = i + 1, self.clock()
                return
        self.fehl += 1

    def key(self, kombi):
        if kombi == "Escape":
            self.zurueck()

    def target_at(self, x, y):
        for i, (name, l, o, b, h) in enumerate(self.KNOEPFE):
            if self.da(i) and l <= x - self.f[0] < l + b and o <= y - self.f[1] < o + h:
                return Target(self.prozess_, self.titel_, name, "button")
        return Target(self.prozess_, self.titel_, "Blatt", "custom")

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
    from morph.desktop.coordinates import ScreenView
    return ScreenView(0, 0, 1484, 835, 1484, 835)


def werkzeuge(welt):
    """Gerade so viel von toolbox.Toolbox, wie reflexes.ReflexTool braucht."""
    import threading
    return N(view=abbild(welt), stop=threading.Event(), _is_over=lambda: False, _wait_for_mouse=lambda: None, **tool_groups())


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
