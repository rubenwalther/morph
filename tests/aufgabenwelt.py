"""Fünf verschiedene Aufgaben für Reflexe, an einem gerechneten Bildschirm: ein Raster, ein bewegtes Ziel, eine Reaktion auf einen Farbwechsel, angezeigte Zeichen nachtippen und schrumpfende Kreise.
Eine Änderung am Reflex zählt nur, wenn sie über alle hinweg hilft; an einer allein passt man ihn nur an diese eine an.

Der Bildschirm antwortet wie ein wirklicher: Die Seite zeichnet erst zum nächsten Bild (hz), zu sehen ist es ein Bild später, und ein Foto kostet Zeit (foto_s, dazu mpx_s je Million Pixel) und zeigt, was in seiner
Mitte dastand. Unter Windows waren es am 24.12.2026 rund 25 bis 30 ms je Foto. Warten und Fotografieren wird übersprungen, Rechnen kostet wirkliche Zeit (spielwelt.Welt): Darum zählen die Zahlen auch, wenn der
Rechner nebenher anderes tut, und ein Lauf über zehn Sekunden dauert ein, zwei.

    python3 tests/aufgabenwelt.py [Sekunden 10] [Aufgabe ...]      misst alle, bei 60, 120 und 144 Hz, mit langsamen und schnellen Fotos
"""
import math
import random
import sys
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import spielwelt as sw  # noqa: E402
from morph.reflex import reflexes as R  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402

GRUND, LINIE, BUNT, GRUEN = 255, 213, (31, 111, 255), (40, 180, 70)


class Aufgabe(sw.Welt):
    """Ein Feld von B mal H Pixeln. `merke` sagt, was die Seite gerade weiss; `gezeigt` sind die Bilder, die sie davon zeichnete, mit der Zeit, ab der man sie sieht."""
    prozess_, titel_, X, Y, B, H = "chrome.exe", "Aufgabe - Google Chrome", 40, 40, 900, 640

    def __init__(self, hz=60, foto_s=0.028, mpx_s=0.0, saat=1):
        super().__init__(links=0, oben=0, breite=1000, hoehe=700)
        self.takt, self.foto_s, self.mpx_s, self.w = 1 / hz, foto_s, mpx_s, random.Random(saat)
        self.richtig = self.falsch = self.verpasst = 0
        self.times, self.wann_falsch = [], []  # wie lange er brauchte; wann er danebengriff
        self.gezeigt = []
        self.beginne(self.clock())
        self.zeichne(-1e9)

    # -- der Bildschirm --
    def zeichne(self, jetzt):
        """Die Seite änderte etwas: Zu sehen ist es nach dem nächsten Bild und einem weiteren."""
        ab = jetzt if jetzt < 0 else (math.floor(jetzt / self.takt) + 2) * self.takt
        self.gezeigt = [*self.gezeigt[-60:], (ab, self.merke())]

    def photo(self, l, o, b, h):
        dauert = self.foto_s + self.mpx_s * b * h / 1e6
        self.sleep(dauert / 2)
        t = self.clock()
        zu_sehen = next(z for ab, z in reversed(self.gezeigt) if ab <= t)
        bild = np.full((700, 1000, 3), GRUND, np.uint8)
        self.male(bild[self.Y:self.Y + self.H, self.X:self.X + self.B], zu_sehen, (math.floor(t / self.takt) - 1) * self.takt)
        self.sleep(dauert / 2)
        self.saw_an_image()
        return bild[o:o + h, l:l + b]

    def quick_click(self, x, y): self.click(x, y, "flink")

    def target_at(self, x, y):
        self.sleep(0.07)
        return Target(self.prozess_, self.titel_, "", "document")

    def clicked(self, x, y): self.getroffen(x - self.X, y - self.Y, self.clock())

    def daneben(self, jetzt):
        self.falsch += 1
        self.wann_falsch.append(jetzt)

    # -- was jede Aufgabe selbst sagt --
    def beginne(self, jetzt): raise NotImplementedError
    def merke(self): raise NotImplementedError
    def male(self, b, z, t): raise NotImplementedError
    def getroffen(self, x, y, jetzt): self.daneben(jetzt)
    def felder(self): return [{"name": "feld", "art": "stelle", "x": self.X, "y": self.Y, "x2": self.X + self.B, "y2": self.Y + self.H}]


def kreis(b, x, y, r, farbe):
    o, u, l, re = max(int(y - r), 0), min(int(y + r) + 2, b.shape[0]), max(int(x - r), 0), min(int(x + r) + 2, b.shape[1])
    if r > 0 and o < u and l < re:
        yy, xx = np.ogrid[o:u, l:re]
        b[o:u, l:re][(yy - y) ** 2 + (xx - x) ** 2 <= r * r] = farbe


class Raster(Aufgabe):
    """30 mal 30 Kacheln, eine ist bunt. Nach jedem Treffer eine andere."""
    B = H = 630
    n = 30

    def beginne(self, jetzt): self.ziel = (3, 4)
    def merke(self): return self.ziel

    def male(self, b, z, t):
        q = self.B // self.n
        b[::q] = b[:, ::q] = LINIE
        b[z[1] * q + 1:z[1] * q + q, z[0] * q + 1:z[0] * q + q] = BUNT

    def getroffen(self, x, y, jetzt):
        q, alt = self.B // self.n, self.ziel
        if (int(x // q), int(y // q)) != alt:
            return self.daneben(jetzt)
        self.richtig += 1
        while self.ziel == alt:
            self.ziel = self.w.randrange(self.n), self.w.randrange(self.n)
        self.zeichne(jetzt)


class Bewegt(Aufgabe):
    """Eine Scheibe zieht mit 500 Pixeln je Sekunde durchs Feld und prallt am Rand ab. Getroffen, ist sie anderswo und zieht in eine andere Richtung."""
    R_, V = 20, 500

    def beginne(self, jetzt):
        w = self.w.uniform(0, 2 * math.pi)
        self.z = (self.w.uniform(60, self.B - 60), self.w.uniform(60, self.H - 60), self.V * math.cos(w), self.V * math.sin(w), jetzt)

    def place(self, z, t):
        def prallt(p, v, bis):
            weit = bis - 2 * self.R_
            p = (p + v * max(t - z[4], 0) - self.R_) % (2 * weit)
            return self.R_ + min(p, 2 * weit - p)
        return prallt(z[0], z[2], self.B), prallt(z[1], z[3], self.H)

    def merke(self): return self.z
    def male(self, b, z, t): kreis(b, *self.place(z, t), self.R_, BUNT)

    def getroffen(self, x, y, jetzt):
        a, b = self.place(self.z, jetzt)
        if math.hypot(x - a, y - b) > self.R_:
            return self.daneben(jetzt)
        self.richtig += 1
        self.beginne(jetzt)
        self.zeichne(jetzt)


class Farbwechsel(Aufgabe):
    """Eine Fläche wird irgendwann grün. Dann klicken; davor ist zu früh. Gemessen wird, wie lange es dauerte."""
    B, H = 400, 300

    def beginne(self, jetzt): self.gruen, self.um = False, jetzt + 0.6
    def merke(self): return self.gruen
    def male(self, b, z, t): b[:] = GRUEN if z else (120, 120, 120)

    def weiter(self):
        if self.gezeigt and not self.gruen and self.clock() >= self.um:
            self.gruen = True
            self.zeichne(self.um)

    def getroffen(self, x, y, jetzt):
        if not self.gruen:
            return self.daneben(jetzt)
        self.times.append(jetzt - self.um)
        self.richtig += 1
        self.gruen, self.um = False, jetzt + self.w.uniform(0.3, 0.9)
        self.zeichne(jetzt)


ZEICHEN = {"a": ["01110", "10001", "11111", "10001", "10001"], "s": ["01111", "10000", "01110", "00001", "11110"], "d": ["11110", "10001", "10001", "10001", "11110"], "f": ["11111", "10000", "11110", "10000", "10000"]}


class Tippen(Aufgabe):
    """In der Mitte steht a, s, d oder f, und dieselbe Taste ist gefragt. Links die vier Zeichen zum Vergleichen."""
    B, H = 600, 300

    def beginne(self, jetzt): self.zeichen = "a"
    def merke(self): return self.zeichen

    def male(self, b, z, t):
        for i, (n, form) in enumerate([*ZEICHEN.items(), (z, ZEICHEN[z])]):
            x, y = (20, 20 + 60 * i) if i < 4 else (300, 120)
            for r, zeile in enumerate(form):
                for s, da in enumerate(zeile):
                    if da == "1":
                        b[y + r * 8:y + r * 8 + 8, x + s * 8:x + s * 8 + 8] = 30

    def key(self, kombi):
        jetzt, alt = self.clock(), self.zeichen
        if kombi != alt:
            return self.daneben(jetzt)
        self.richtig += 1
        while self.zeichen == alt:
            self.zeichen = self.w.choice("asdf")
        self.zeichne(jetzt)

    def felder(self):
        X, Y = self.X, self.Y
        return [{"name": n, "art": "bild", "x": X + 20, "y": Y + 20 + 60 * i, "x2": X + 60, "y2": Y + 60 + 60 * i} for i, n in enumerate(ZEICHEN)] + [{"name": "mitte", "art": "stelle", "x": X + 270, "y": Y + 90, "x2": X + 370, "y2": Y + 190}]


class Kreise(Aufgabe):
    """Alle 50 ms erscheint irgendwo ein Kreis und schrumpft in 1.2 s auf nichts. Mehrere stehen zugleich da."""
    ALLE_S, DAUER, GROSS = 0.05, 1.2, 30

    def beginne(self, jetzt): self.kreise, self.naechster = [], jetzt
    def merke(self): return tuple(self.kreise)
    def r(self, k, t): return self.GROSS * max(1 - max(t - k[2], 0) / self.DAUER, 0)

    def male(self, b, z, t):
        for k in z:
            kreis(b, k[0], k[1], self.r(k, t), BUNT)

    def weiter(self):
        while self.gezeigt and self.clock() >= self.naechster:
            um, self.naechster = self.naechster, self.naechster + self.ALLE_S
            weg = [k for k in self.kreise if um - k[2] >= self.DAUER]
            self.verpasst += len(weg)
            self.kreise = [k for k in self.kreise if k not in weg]
            for _ in range(50):
                k = self.w.uniform(40, self.B - 40), self.w.uniform(40, self.H - 40), um
                if all(math.hypot(k[0] - a, k[1] - b) > 70 for a, b, _ in self.kreise):
                    self.kreise.append(k)
                    break
            self.zeichne(um)

    def getroffen(self, x, y, jetzt):
        k = next((k for k in self.kreise if math.hypot(x - k[0], y - k[1]) <= self.r(k, jetzt)), None)
        if k is None:
            return self.daneben(jetzt)
        self.richtig += 1
        self.kreise.remove(k)
        self.zeichne(jetzt)


AUFGABEN = {"raster": Raster, "bewegt": Bewegt, "farbe": Farbwechsel, "tippen": Tippen, "kreise": Kreise}
# So schreibt es Claude, der nur das Muster von bisher kennt: greifen, dann warten, bis sich das Feld änderte und steht
BISHER = {
    "raster": """
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
        warte_bis("feld", 0.3)
    else:
        warte(0.01)
""",
    "farbe": """
while True:
    if aehnlich(farbe("feld"), (40, 180, 70)):
        klick("feld")
        warte_bis("feld", 0.5)
    else:
        warte(0.01)
""",
    "tippen": """
while True:
    for n in ["a", "s", "d", "f"]:
        if finde(n, "mitte"):
            taste(n)
            warte_bis("mitte", 0.3)
            break
    warte(0.01)
"""}
BISHER["bewegt"] = BISHER["kreise"] = BISHER["raster"]
# Und so mit den allgemeinen Kniffen: auf eine Änderung am Ort warten statt auf Zeit oder Ruhe, und vorausschauen, wo etwas sich bewegt
NEU = {
    "raster": """
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
        warte_neu(f[0], 0.3)
    else:
        warte_neu("feld", 0.3)
""",
    "bewegt": """
alt, griff = None, -1
while True:
    f, t = flecken("feld"), bildzeit()
    if f:
        x, y = f[0]
        if alt and t > alt[2] and t > griff + 0.035 and abs(x - alt[0]) + abs(y - alt[1]) < 100:
            v = (zeit() - t + 0.02) / (t - alt[2])
            klick(x + max(min((x - alt[0]) * v, 8), -8), y + max(min((y - alt[1]) * v, 8), -8))
            griff = zeit()
        alt = (x, y, t)
    warte_neu("feld", 0.3)
""",
    "farbe": """
while True:
    if aehnlich(farbe("feld"), (40, 180, 70)):
        klick("feld")
    warte_neu("feld", 2)
""",
    "tippen": """
while True:
    for n in ["a", "s", "d", "f"]:
        if finde(n, "mitte"):
            taste(n)
            break
    warte_neu("mitte", 0.3)
""",
    "kreise": """
while True:
    f = flecken("feld")
    if f:
        klick(f[0])
    else:
        warte_neu("feld", 0.3)
"""}


def lauf(name: str, programm: str, sekunden=10.0, **wie):
    """Ein Lauf wie bei laufen und sofort, ohne die Sammlung darum herum."""
    from morph.reflex.reflex_language import Program
    welt = AUFGABEN[name](**wie)
    r = R.Reflexes(None, lambda: welt)
    felder = r.fields_from(welt.felder(), welt.window(7), sw.abbild(welt))
    r._remember_images({"felder": felder}, welt, welt.window(7))
    ab = welt.richtig, welt.falsch, welt.verpasst
    einer = R.Run(welt, welt.window(7), felder, Program(programm, R.ABILITIES, felder), welt.rules, lambda: False, sekunden, learns=True)

    def frischt_auf(jetzt):  # unter Windows tut das ein eigener Faden (_flaechen_wache)
        for f in einer._surfaces.values():
            if jetzt - f["seit"] > R.SURFACE_S / 4:
                f["seit"] = jetzt
    welt.beim = frischt_auf
    bogen = einer.execute()
    return bogen, {"richtig": welt.richtig - ab[0], "falsch": welt.falsch - ab[1], "verpasst": welt.verpasst - ab[2], "ms": round(1000 * float(np.median(welt.times))) if welt.times else None}, welt


def zeile(name, bogen, st) -> str:
    n = max(bogen.hands, 1)
    return (f"{name:7} {st['richtig'] / bogen.seconds:5.1f} Treffer/s {st['falsch']:4} daneben" + (f" {st['verpasst']} verpasst" if st["verpasst"] else "") + (f" Reaktion {st['ms']} ms" if st["ms"] else "") +
            f" {bogen.images / n:.1f} Fotos/Griff {bogen.ending} {bogen.text[:60]}; ms je Griff: " + ", ".join(f"{k} {1000 * v / n:.1f}" for k, v in bogen.times.items()))


def haupt(sekunden: float, namen: list[str], arten=(("bisher", BISHER), ("neu", NEU)), hzs=(60, 120, 144), fotos=(0.028, 0.004)):
    for hz in hzs:
        for foto in fotos:
            print(f"-- {hz} Hz, Foto {1000 * foto:.0f} ms", flush=True)
            for name in namen:
                for wie, programme in arten:
                    if name in programme:
                        laeufe = [lauf(name, programme[name], sekunden, hz=hz, foto_s=foto, saat=s) for s in (1, 2, 3)]
                        bogen, st, _ = sorted(laeufe, key=lambda x: x[1]["richtig"] - x[1]["falsch"])[1]
                        print(f"{wie:7}" + zeile(name, bogen, st), flush=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    haupt(float(a[0]) if a else 10.0, a[1:] or list(AUFGABEN))
