"""Vier kleine Spiele zum Steuern und Treffen, am gerechneten Bildschirm aus aufgabenwelt.py (Bildtakt, Fotozeit, Verzug wie am wirklichen):
sammeln (vier Richtungen, Tasten gehalten, Bewegtem ausweichen), steigen (tippen, um zu steigen, Lücken), ausweichen (nur seitlich, von oben fällt etwas), scheiben (Bewegtes anklicken, Fehlgriffe zählen).
Dieselben vier stehen als Seite in steuerspiele.py; hier geht es schnell und immer gleich.

    python3 tests/steuerwelt.py [Sekunden 30] [Spiel ...]      misst alle: vorher (so, wie es Claude nach dem alten Muster schrieb) und jetzt
"""
import math
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import aufgabenwelt as aw  # noqa: E402
import spielwelt as sw  # noqa: E402
from morph.reflex import reflexes as R  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402

FIGUR, ZIEL, FELS, WAND = (40, 110, 240), (250, 200, 30), (220, 50, 50), (60, 170, 80)


def kasten(b, x, y, br, h, farbe):
    o, u, l, r = max(int(y - h / 2), 0), min(int(y + h / 2), b.shape[0]), max(int(x - br / 2), 0), min(int(x + br / 2), b.shape[1])
    if o < u and l < r:
        b[o:u, l:r] = farbe


class Spiel(aw.Aufgabe):
    """Rechnet in Bildern: Jedes Bild ein Schritt, und was man sieht, ist wie im Browser ein Bild später da. Nach dem Verlieren steht alles still, bis jemand die Taste für ein neues Spiel drückt."""
    NEU, verzug_s = "space", 0.0
    CALCULATES_S = 0.008  # measured: 6 to 10 ms per image

    def __init__(self, **wie):
        self.getippt, self.partien, self.beste, self.aus, self.gehalten = [], [], 0, False, {}
        super().__init__(**wie)

    def beginne(self, jetzt):
        self.tick, self.since, self.punkte, self.aus = math.floor(jetzt / self.takt), jetzt, 0, False
        self.neu()

    def neu(self): raise NotImplementedError
    def schritt(self, dt): raise NotImplementedError

    def verloren(self):
        self.aus, self.beste = True, max(self.beste, self.punkte)
        self.partien.append((self.punkte, round(self.clock() - self.since, 2)))

    def weiter(self):
        if not self.gezeigt:
            return
        while (self.tick + 1) * self.takt <= self.clock():
            self.tick += 1
            if not self.aus:
                self.schritt(self.takt)
            self.zeichne(self.tick * self.takt - 1e-6)

    def zeichne(self, jetzt):
        ab = jetzt if jetzt < 0 else (math.floor(jetzt / self.takt) + 2) * self.takt
        self.gezeigt = [*self.gezeigt[-30:], (ab, self.merke())]

    def key(self, kombi):
        if self.aus and kombi == self.NEU:
            self.beginne(self.clock())
        elif not self.aus:
            self.getippt.append(kombi)

    def target_at(self, x, y): return Target(self.prozess_, self.titel_, "", "document")  # unter Windows fragt ein eigener Faden, das Steuern wartet nicht darauf

    def hat(self, *namen): return any(n in self.held_keys for n in namen)

    def merke(self): return self.aus, self.punkte, self.dinge()
    def dinge(self): raise NotImplementedError

    def male(self, b, z, t):
        aus, punkte, dinge = z
        b[:] = (24, 26, 34)
        for art, x, y, br, h, farbe in dinge:
            aw.kreis(b, x, y, br / 2, farbe) if art == "rund" else kasten(b, x, y, br, h, farbe)
        if aus:
            kasten(b, self.B / 2, self.H / 2, 360, 120, (235, 235, 240))
            kasten(b, self.B / 2, self.H / 2 + 20, 120, 8, (60, 60, 70))
        for i in range(min(punkte, 40)):  # so viele Striche wie Punkte, neben dem Feld
            b[4:12, 6 + 6 * i:9 + 6 * i] = (200, 200, 210)

    def stand(self): return {"summe": sum(p for p, _ in self.partien) + (0 if self.aus else self.punkte), "beste": max(self.beste, self.punkte), "partien": len(self.partien) + (not self.aus), "je": [p for p, _ in self.partien] + ([] if self.aus else [self.punkte])}


class Sammeln(Spiel):
    """Pfeile oder WASD, gehalten. Gelbes einsammeln, Rotem ausweichen, das umherzieht und abprallt."""
    V, N = 260, 5

    def neu(self):
        self.x, self.y = self.B / 2, self.H / 2
        self.muenzen = [self._frei() for _ in range(3)]
        self.rot = [[60 + self.w.random() * 120, 60 + i * 120, self.w.choice((-1, 1)) * self.w.uniform(110, 210), self.w.choice((-1, 1)) * self.w.uniform(80, 190)] for i in range(self.N)]

    def _frei(self): return [self.w.uniform(40, self.B - 40), self.w.uniform(50, self.H - 40)]

    def schritt(self, dt):
        dx, dy = self.hat("right", "d") - self.hat("left", "a"), self.hat("down", "s") - self.hat("up", "w")
        n = math.hypot(dx, dy) or 1
        self.x, self.y = min(max(self.x + dx / n * self.V * dt, 12), self.B - 12), min(max(self.y + dy / n * self.V * dt, 12), self.H - 12)
        for r in self.rot:
            for i, bis in ((0, self.B), (1, self.H)):
                r[i] += r[i + 2] * dt
                if r[i] < 14 or r[i] > bis - 14:
                    r[i + 2], r[i] = -r[i + 2], min(max(r[i], 14), bis - 14)
            if abs(r[0] - self.x) < 22 and abs(r[1] - self.y) < 22:
                return self.verloren()
        for i, m in enumerate(self.muenzen):
            if math.hypot(m[0] - self.x, m[1] - self.y) < 22:
                self.muenzen[i], self.punkte = self._frei(), self.punkte + 1

    def dinge(self): return tuple([("rund", *m, 20, 20, ZIEL) for m in self.muenzen] + [("eck", r[0], r[1], 26, 26, FELS) for r in self.rot] + [("rund", self.x, self.y, 24, 24, FIGUR)])


class Steigen(Spiel):
    """Er fällt; jedes Tippen auf die Leertaste gibt ihm denselben Stoss nach oben. Durch die Lücken."""
    FAELLT, STOSS, V, LUECKE = 1500, -430, 190, 175

    def neu(self):
        self.y, self.v, self.los = self.H * 0.45, 0.0, False
        self.rohre = [[self.B * 0.75 + i * 290, self.w.uniform(170, self.H - 170), False] for i in range(5)]

    def schritt(self, dt):
        if "space" in self.getippt:
            self.v, self.los = self.STOSS, True
        self.getippt = []
        if not self.los:
            return
        self.v += self.FAELLT * dt
        self.y += self.v * dt
        for r in self.rohre:
            r[0] -= self.V * dt
            if not r[2] and r[0] < 200 - 45:
                r[2], self.punkte = True, self.punkte + 1
            if abs(r[0] - 200) < 35 + 13 and abs(self.y - r[1]) > self.LUECKE / 2 - 13:
                return self.verloren()
        if self.rohre[0][0] < -60:
            self.rohre = [*self.rohre[1:], [self.rohre[-1][0] + 290, self.w.uniform(170, self.H - 170), False]]
        if not 13 < self.y < self.H - 13:
            self.verloren()

    def dinge(self):
        aus = []
        for x, mitte, _ in self.rohre:
            oben, unten = mitte - self.LUECKE / 2, mitte + self.LUECKE / 2
            aus += [("eck", x, oben / 2, 70, oben, WAND), ("eck", x, (unten + self.H) / 2, 70, self.H - unten, WAND)]
        return (*aus, ("rund", 200, self.y, 28, 28, ZIEL))


class Ausweichen(Spiel):
    """Links und rechts, gehalten. Von oben fällt es immer dichter; was vorbeifällt, zählt."""
    V = 380

    def neu(self): self.x, self.von_oben, self.naechster, self.t = self.B / 2, [], 0.4, 0.0

    def schritt(self, dt):
        self.t += dt
        self.x = min(max(self.x + (self.hat("right", "d") - self.hat("left", "a")) * self.V * dt, 20), self.B - 20)
        if self.t >= self.naechster:
            self.naechster += max(0.26, 0.55 - 0.008 * self.t)
            self.von_oben.append([self.w.uniform(20, self.B - 20) if self.w.random() < 0.6 else min(max(self.x + self.w.uniform(-60, 60), 20), self.B - 20), -20, self.w.uniform(220, 360)])
        for r in self.von_oben:
            r[1] += r[2] * dt
            if abs(r[0] - self.x) < 36 and abs(r[1] - (self.H - 40)) < 30:
                return self.verloren()
        weg = [r for r in self.von_oben if r[1] > self.H + 20]
        self.punkte += len(weg)
        self.von_oben = [r for r in self.von_oben if r not in weg]

    def dinge(self): return (*(("eck", r[0], r[1], 36, 36, FELS) for r in self.von_oben), ("eck", self.x, self.H - 40, 40, 26, FIGUR))


class Scheiben(Spiel):
    """Vier Scheiben ziehen umher und prallen ab. Ein Klick darauf zählt, einer daneben auch."""
    N, V, R_ = 4, (240, 480), 14
    CALCULATES_S = 0.005  # it only looks and clicks

    def neu(self): self.da = [self._one_at_a_time() for _ in range(self.N)]

    def _one_at_a_time(self):
        w, v = self.w.uniform(0, 6.283), self.w.uniform(*self.V)
        return [self.w.uniform(60, self.B - 60), self.w.uniform(60, self.H - 60), v * math.cos(w), v * math.sin(w)]

    def schritt(self, dt):
        for s in self.da:
            for i, bis in ((0, self.B), (1, self.H)):
                s[i] += s[i + 2] * dt
                if s[i] < self.R_ or s[i] > bis - self.R_:
                    s[i + 2], s[i] = -s[i + 2], min(max(s[i], self.R_), bis - self.R_)

    def getroffen(self, x, y, jetzt):
        i = next((i for i, s in enumerate(self.da) if math.hypot(x - s[0], y - s[1]) <= self.R_), None)
        if i is None:
            return self.daneben(jetzt)
        self.richtig, self.punkte, self.da[i] = self.richtig + 1, self.punkte + 1, self._one_at_a_time()

    def dinge(self): return tuple(("rund", s[0], s[1], 2 * self.R_, 2 * self.R_, ZIEL) for s in self.da)


SPIELE = {"sammeln": Sammeln, "steigen": Steigen, "ausweichen": Ausweichen, "scheiben": Scheiben}

# So schrieb es Claude nach dem alten Muster (tasten([...]) je Bild, Farben aus dem Bild), ohne etwas zu messen
VORHER = {
    "sammeln": """
nah = stell("nah", 60, 30, 120)
while True:
    f, m, r, gehalten = flecken("feld", (40, 110, 240)), flecken("feld", (250, 200, 30)), flecken("feld", (220, 50, 50)), []
    if f:
        x, y = f[0]
        weg = [p for p in r if abs(p[0] - x) + abs(p[1] - y) < nah * 2]
        if weg:
            p = min(weg, key=lambda p: abs(p[0] - x) + abs(p[1] - y))
            gehalten.append("left" if p[0] > x else "right")
            gehalten.append("up" if p[1] > y else "down")
        elif m:
            p = min(m, key=lambda p: abs(p[0] - x) + abs(p[1] - y))
            if abs(p[0] - x) > 8:
                gehalten.append("right" if p[0] > x else "left")
            if abs(p[1] - y) > 8:
                gehalten.append("down" if p[1] > y else "up")
    tasten(gehalten)
    warte_neu("feld", 0.1)
""",
    "steigen": """
while True:
    f, w = flecken("feld", (250, 200, 30)), flecken("feld", (60, 170, 80))
    if f:
        x, y = f[0]
        vorn = sorted([p for p in w if p[0] > x - 40])[:2]
        mitte = sum([p[1] for p in vorn]) / len(vorn) if len(vorn) == 2 else 320
        if y > mitte + 20:
            taste("space")
    warte_neu("feld", 0.1)
""",
    "ausweichen": """
nah = stell("nah", 60, 30, 120)
while True:
    f, r, gehalten = flecken("feld", (40, 110, 240)), flecken("feld", (220, 50, 50)), []
    if f:
        x, y = f[0]
        weg = [p for p in r if abs(p[0] - x) < nah and p[1] > y - 260]
        if weg:
            p = max(weg, key=lambda p: p[1])
            gehalten.append("left" if p[0] > x and x > 60 or x > 840 else "right")
    tasten(gehalten)
    warte_neu("feld", 0.1)
""",
    "scheiben": """
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
        warte_neu(f[0], 0.3)
    else:
        warte_neu("feld", 1)
"""}
JETZT = {
    "sammeln": 'steuere("feld", ich=(40, 110, 240), hin=(250, 200, 30), weg=(220, 50, 50))',
    "steigen": 'steuere("feld", ich=(250, 200, 30), weg=(60, 170, 80))',
    "ausweichen": 'steuere("feld", ich=(40, 110, 240), weg=(220, 50, 50))',
    "scheiben": VORHER["scheiben"]}


def lauf(name: str, programm: str, sekunden=30.0, spiele=None, vorher=None, lernt=True, **wie):
    """Ein Lauf wie bei sofort, ohne die Sammlung. vorher(Lauf): was noch einzustellen ist."""
    from morph.reflex.reflex_language import Program
    welt = (spiele or SPIELE)[name](**wie)
    r = R.Reflexes(None, lambda: welt)
    felder = r.fields_from(welt.felder(), welt.window(7), sw.abbild(welt))
    einer = R.Run(welt, welt.window(7), felder, Program(programm, R.ABILITIES, felder), welt.rules, lambda: False, sekunden, learns=lernt)

    def frischt_auf(jetzt):
        for f in einer._surfaces.values():
            if jetzt - f["seit"] > R.SURFACE_S / 4:
                f["seit"] = jetzt
    welt.beim = frischt_auf
    if vorher is not None:
        vorher(einer)
    bogen = einer.execute()
    return bogen, welt.stand() | {"richtig": welt.richtig, "falsch": welt.falsch}, welt


def zeile(name, bogen, st) -> str:
    n = max(bogen.hands, 1)
    return (f"{name:10} Summe {st['summe']:4} beste {st['beste']:3} in {st['partien']:2} Partien {str(st['je'][:12]):44}" + (f" daneben {st['falsch']}" if st["falsch"] else "")
            + f" {bogen.seconds:.0f} s {bogen.ending} {bogen.text[:90]}; {bogen.hands} Griffe, {bogen.images / max(bogen.seconds, 0.1):.0f} Bilder/s; ms je Griff: " + ", ".join(f"{k} {1000 * v / n:.0f}" for k, v in bogen.times.items() if v / n > 0.0005))


def haupt(sekunden: float, namen, arten, saaten=(1, 2, 3), fotos=(0.028,), hz=60):
    for foto in fotos:
        print(f"-- {hz} Hz, Foto {1000 * foto:.0f} ms, {sekunden:.0f} s", flush=True)
        for name in namen:
            for wie, programme in arten:
                for s in saaten:
                    bogen, st, _ = lauf(name, programme[name], sekunden, hz=hz, foto_s=foto, saat=s)
                    print(f"{wie:7}" + zeile(name, bogen, st), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    arten = [("vorher", VORHER), ("jetzt", JETZT)]
    if a and a[0] in ("vorher", "jetzt"):
        nur = a.pop(0)
        arten = [x for x in arten if x[0] == nur]
    haupt(float(a[0]) if a else 30.0, a[1:] or list(SPIELE), arten)
