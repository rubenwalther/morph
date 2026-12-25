"""Setzt ein 3D-Modell zusammen: Ein Sprachmodell trifft die Lage vieler Teile im Raum schlecht, darum sagt Claude nur, woran ein Teil sitzt (an,
seite) oder was eine Leitung verbindet (von, nach), und das Programm rückt es bündig dorthin.

Reine Rechnung, ein paar Millisekunden je Modell. Ohne diese Angaben bleibt alles, wo es ist, mit einer Ausnahme: Steht eine Szene auf einem Boden,
sinkt, was knapp darüber schwebt, darauf, und Rohre, die knapp vor einem Teil enden, reichen bis zu ihm. Planeten, Atome, Maschinen, Wolken und
Luftblasen haben keinen solchen Boden oder schweben höher: Sie bleiben unberührt. Im Zweifel verschiebt es nichts.
"""
from __future__ import annotations

import contextlib
import copy
import math
import re
from collections.abc import Callable

from .gelaende import Auflage, FlaechenFehler, hoehe_im_netz
from .tafel import TafelFehler, teil

SEITEN = {"rechts": (0, 1), "links": (0, -1), "oben": (1, 1), "unten": (1, -1), "vorne": (2, 1), "hinten": (2, -1)}  # (Achse, Richtung)
STRICH, BIEGSAM, GERADE = ("linie", "pfeil", "punkt"), ("rohr", "bogen", "linie", "pfeil"), ("zylinder", "feder")
LAGE = ("art", "punkte", "r", "r2", "innen", "dicke", "winkel", "anzahl", "profil", "mal", "schritt", "um", "an", "seite", "von", "nach", "umschliesst", "ausdruck")  # was die Lage oder Form eines Teils ändert
NAH, FAST = 0.003, 0.04  # gemessen am Ganzen: so nah berührt es sich, so wenig fehlt, wenn etwas nur ungenau gesetzt ist


# -- Körper: Kasten darum herum und nächster Punkt auf der Haut -----------------------------------------------------------------
def _plus(a, b, s=1.0): return [a[0] + b[0] * s, a[1] + b[1] * s, a[2] + b[2] * s]
def _mal(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def _kreuz(a, b): return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def _eins(a):
    l = math.hypot(*a) or 1.0
    return [a[0] / l, a[1] / l, a[2] / l]


def _quer(u):
    x = _eins(_kreuz([0, 1, 0] if abs(u[1]) < 0.9 else [1, 0, 0], u))
    return x, _kreuz(u, x)


def _am_rand(p, ecken) -> tuple[float, tuple]:
    """Abstand eines Punkts von einem Vieleck in der Ebene (innen negativ) und der nächste Punkt auf dessen Rand."""
    x, y = p
    best, ort, innen = math.inf, ecken[0], False
    ax, ay = ecken[-1]
    for bx, by in ecken:
        ex, ey, wx, wy = ax - bx, ay - by, x - bx, y - by
        l = ex * ex + ey * ey
        s = min(max((wx * ex + wy * ey) / l, 0.0), 1.0) if l else 0.0
        d = (wx - ex * s) ** 2 + (wy - ey * s) ** 2
        if d < best:
            best, ort = d, (bx + ex * s, by + ey * s)
        if (by > y) != (ay > y) and x < (ax - bx) * (y - by) / (ay - by) + bx:
            innen = not innen
        ax, ay = bx, by
    return -math.sqrt(best) if innen else math.sqrt(best), ort


class _Strang:
    """Kugel, Rohr und Strich: ein Weg mit einem Radius darum."""
    def __init__(self, punkte, r):
        self.punkte, self.r = punkte, r
        self.kasten = [[min(p[k] for p in punkte) - r for k in range(3)], [max(p[k] for p in punkte) + r for k in range(3)]]

    def mitte(self, p) -> list:
        """Der nächste Punkt in seinem Inneren: Dorthin zielt eine Leitung."""
        best, ort = math.inf, self.punkte[0]
        for a, b in zip(self.punkte, self.punkte[1:] or self.punkte):
            e = _plus(b, a, -1)
            q = _plus(a, e, min(max(_mal(_plus(p, a, -1), e) / (_mal(e, e) or 1.0), 0.0), 1.0))
            if (d := math.dist(p, q)) < best:
                best, ort = d, q
        return ort

    def naechster(self, p):
        q = self.mitte(p)
        d = math.dist(p, q)
        return d - self.r, _plus(q, _plus(p, q, -1) if d else [0, 1, 0], self.r / (d or 1.0))


class _Rund:
    """Zylinder, Kegel, Ring, Rad: ein Umriss [Weg auf der Achse, Radius], der sich um die Achse dreht."""
    def __init__(self, a, u, umriss, hohl, rand):
        self.a, self.u, self.umriss = a, u, umriss if hohl else [*umriss, *((s, -r) for s, r in reversed(umriss))]
        lage = [(_plus(a, u, s), abs(r)) for s, r in umriss]
        self.kasten = [[f(q[k] + vz * r * math.sqrt(max(1 - u[k] ** 2, 0.0)) for q, r in lage) for k in range(3)] for f, vz in ((min, -1), (max, 1))]
        von, bis = min(s for s, _ in umriss), max(s for s, _ in umriss)
        self.innen = von + min((bis - von) / 4, rand), bis - min((bis - von) / 4, rand)

    def _hier(self, p):
        w = _plus(p, self.a, -1)
        s = _mal(w, self.u)
        weg = _plus(w, self.u, -s)
        r = math.hypot(*weg)
        return s, r, [v / r for v in weg] if r > 1e-9 else _quer(self.u)[0]

    def mitte(self, p):
        return _plus(self.a, self.u, min(max(self._hier(p)[0], self.innen[0]), self.innen[1]))

    def naechster(self, p):
        s, r, weg = self._hier(p)
        d, (s, r) = _am_rand((s, r), self.umriss)
        return d, _plus(_plus(self.a, self.u, s), weg, r)


class _Flach:
    """Quader und Platte: ein Vieleck mit Dicke."""
    def __init__(self, o, x, y, ecken, halb, rand):
        self.o, self.x, self.y, self.n, self.ecken, self.halb = o, x, y, _eins(_kreuz(x, y)), ecken, halb
        alle = [self._ort(a, b, c) for a, b in ecken for c in (-halb, halb)]
        self.kasten = [[f(q[k] for q in alle) for k in range(3)] for f in (min, max)]
        self.innen = [(l + min((h - l) / 4, rand), h - min((h - l) / 4, rand)) for l, h in ((min(e[k] for e in ecken), max(e[k] for e in ecken)) for k in (0, 1))]

    def _ort(self, a, b, c):
        return _plus(_plus(_plus(self.o, self.x, a), self.y, b), self.n, c)

    def _hier(self, p):
        w = _plus(p, self.o, -1)
        return _mal(w, self.x), _mal(w, self.y), _mal(w, self.n)

    def mitte(self, p):
        a, b, c = self._hier(p)
        a, b = (min(max(v, l), h) for v, (l, h) in zip((a, b), self.innen))
        if _am_rand((a, b), self.ecken)[0] > 0:  # ein Vieleck, dem dort eine Ecke fehlt
            a, b = (sum(e[k] for e in self.ecken) / len(self.ecken) for k in (0, 1))
        return self._ort(a, b, min(max(c, -self.halb / 2), self.halb / 2))

    def naechster(self, p):
        a, b, c = self._hier(p)
        d, (qa, qb) = _am_rand((a, b), self.ecken)
        hoch = abs(c) - self.halb
        if d <= 0 and hoch <= 0:
            return max(d, hoch), self._ort(a, b, math.copysign(self.halb, c)) if hoch > d else self._ort(qa, qb, c)
        q = self._ort(*((qa, qb) if d > 0 else (a, b)), min(max(c, -self.halb), self.halb))
        return math.dist(p, q), q


class _Flaeche:
    """Eine Fläche über einer Ebene (gelaende.py), abgelesen aus ihrem fertigen Netz."""
    def __init__(self, t: dict):
        self.t, self.kasten = t, [list(t["punkte"][0]), list(t["punkte"][1])]
        self.kasten[0][1] -= t["dicke"]

    def _auf(self, x: float, z: float) -> tuple[float, float, float]:
        """Der nächste Punkt, unter dem es sie gibt, und ihre Höhe dort."""
        l, h = self.kasten
        x, z = min(max(x, l[0]), h[0]), min(max(z, l[2]), h[2])
        for k in range(12):  # auf die Mitte zu, falls dort ein Loch oder schon der Rand ist
            q = (1 - k / 12) * x + k / 24 * (l[0] + h[0]), (1 - k / 12) * z + k / 24 * (l[2] + h[2])
            if (y := hoehe_im_netz(self.t, *q)) is not None:
                return q[0], y, q[1]
        return x, h[1], z

    def mitte(self, p) -> list:
        x, y, z = self._auf(p[0], p[2])
        return [x, y - self.t["dicke"] / 2, z]

    def naechster(self, p):
        x, y, z = self._auf(p[0], p[2])
        if math.dist((x, z), (p[0], p[2])) < 1e-6 * (self.kasten[1][0] - self.kasten[0][0]):
            return (p[1] - y if p[1] >= y else max(y - self.t["dicke"] - p[1], -self.t["dicke"] / 2)), [x, y, z]
        return math.dist(p, (x, y, z)), [x, y, z]


def _koerper(t: dict, gross: float) -> list:
    """Ein geprüftes Teil samt Wiederholungen."""
    art, p, r, rand = t["art"], t["punkte"], t["r"], gross * 0.05  # so weit weg von der Kante trifft eine Leitung auf
    if art == "flaeche":
        return [_Flaeche(t)]
    if art in ("kugel", "ring") and len(p) < 2:
        p = [p[0], _plus(p[0], [0, 0, 1] if art == "ring" else [0, 1, 0])]
    um, aus = t.get("um") if t.get("mal", 1) > 1 else None, []  # ohne mal ist es nur die Achse, um die es sich dreht
    achse = _eins(_plus(um[1], um[0], -1)) if um else None
    for k in range(t.get("mal", 1)):
        def ort(q):
            if not um:
                return _plus(q, t["schritt"], k) if k else q  # noqa: B023
            w, v = 2 * math.pi * k / t["mal"], _plus(q, um[0], -1)  # noqa: B023
            return _plus(um[0], _plus(_plus([c * math.cos(w) for c in v], _kreuz(achse, v), math.sin(w)), achse, _mal(achse, v) * (1 - math.cos(w))))
        q = [ort(x) for x in p] if k else p
        if art in ("rohr", *STRICH):
            aus.append(_Strang(q, r if art == "rohr" else gross * 0.006))
        elif art == "kugel" and not ("r2" in t and len(t["punkte"]) > 1 and math.dist(*q) > 1e-9):
            aus.append(_Strang(q[:1], r))
        elif art == "quader":
            o, halb = [(a + b) / 2 for a, b in zip(*p)], [abs(a - b) / 2 for a, b in zip(*p)]
            m = ort(o)
            aus.append(_Flach(m, *(_plus(ort(_plus(o, e)), m, -1) for e in ([1, 0, 0], [0, 1, 0])), [(-halb[0], -halb[1]), (halb[0], -halb[1]), (halb[0], halb[1]), (-halb[0], halb[1])], halb[2], rand))
        elif art == "platte":
            x, y = _quer(_eins([sum(c[i] for c in (_kreuz(_plus(a, q[0], -1), _plus(b, q[0], -1)) for a, b in zip(q, q[1:]))) for i in range(3)]))
            aus.append(_Flach(q[0], x, y, [(_mal(_plus(e, q[0], -1), x), _mal(_plus(e, q[0], -1), y)) for e in q], t.get("dicke", gross * 0.03) / 2, rand))
        else:
            u, l, innen, r2 = _eins(_plus(q[1], q[0], -1)), math.dist(*q), t.get("innen", 0.0), t.get("r2", r)
            a = q[0]
            if art == "kugel":  # Ellipsoid
                a, umriss, hohl = _plus(q[0], u, -r2), [(r2 - r2 * math.cos(w * math.pi / 8), r * math.sin(w * math.pi / 8)) for w in range(9)], False
            elif art == "ring":
                r2 = t.get("r2") or r * 0.15
                umriss, hohl = [(r2 * math.cos(w * math.pi / 4), r + r2 * math.sin(w * math.pi / 4)) for w in range(8)], True
            elif art == "drehkoerper":
                umriss, hohl = [(s * l, v) for s, v in t["profil"]], bool(t.get("dicke"))
                umriss += [(s, max(v - t["dicke"], 0.0)) for s, v in reversed(umriss)] if hohl else []
            else:
                if art == "schaufeln":
                    innen, aussen = r, (r2, r2)
                elif art == "zahnrad":
                    zahn = 2 * r / t["anzahl"]
                    innen, aussen = (r - zahn, (r2, r2)) if r2 > r else (innen, (r + zahn, r + zahn))
                elif art == "feder":
                    draht = t.get("r2") or r * 0.12
                    innen, aussen = r - draht, (r + draht, r + draht)
                else:
                    aussen = (r, r2)
                umriss, hohl = [(0.0, aussen[0]), (l, aussen[1])], innen > 0
                umriss += [(l, min(innen, aussen[1])), (0.0, min(innen, aussen[0]))] if hohl else []
            aus.append(_Rund(a, u, umriss, hohl, rand))
    return aus


class _Ding:
    """Ein Teil oder mehrere, die zusammengehören."""
    def __init__(self, koerper: list):
        self.koerper = koerper
        self.kasten = [[f(k.kasten[i][a] for k in koerper) for a in range(3)] for i, f in enumerate((min, max))]
        self.mitte = [(a + b) / 2 for a, b in zip(*self.kasten)]
        self.mass = [b - a for a, b in zip(*self.kasten)]
        self.raum = math.prod(self.mass)

    def naechster(self, p, weg=(0, 0, 0)):
        """Abstand (innen negativ) und nächster Punkt auf der Haut; weg: so weit ist das Ding gerade verschoben."""
        x, y, z = _plus(p, weg, -1)
        best, ort = math.inf, None
        for k in self.koerper:
            (lx, ly, lz), (hx, hy, hz) = k.kasten
            if ort is None or best <= 0 or max(lx - x, x - hx, ly - y, y - hy, lz - z, z - hz) < best:  # sonst ist schon sein Kasten weiter weg
                d, q = k.naechster((x, y, z))
                if d < best:
                    best, ort = d, q
        return best, _plus(ort, weg)

    def ziel(self, p):
        return min(self.koerper, key=lambda k: k.naechster(p)[0]).mitte(p)


def _kastenluecke(a, b, weg=(0, 0, 0)) -> float:
    return max(max(b.kasten[0][k] - a.kasten[1][k] - weg[k], a.kasten[0][k] + weg[k] - b.kasten[1][k]) for k in range(3))


def _luecke(a: _Ding, b: _Ding, weg=(0, 0, 0), grenze: float = math.inf) -> tuple[float, list]:
    """Wie weit a (um weg verschoben) von b entfernt ist und der kürzeste Weg dorthin. Zwischen beiden hin und her, bis es nicht mehr kürzer wird."""
    best, zu = math.inf, [0.0, 0.0, 0.0]
    if _kastenluecke(a, b, weg) > grenze:
        return best, zu
    dazwischen = [(max(a.kasten[0][k] + weg[k], b.kasten[0][k]) + min(a.kasten[1][k] + weg[k], b.kasten[1][k])) / 2 for k in range(3)]
    for p in (dazwischen, b.mitte, _plus(a.mitte, weg), *(k.mitte(dazwischen) for k in b.koerper[1:7])):
        vorher = math.inf
        for _ in range(40):
            d, q = a.naechster(p, weg)
            q = p if d <= 0 else q
            d, p = b.naechster(q)
            if d <= 0:
                return 0.0, [0.0, 0.0, 0.0]
            if d > vorher * 0.999:
                break
            vorher = d
        if d < best:
            best, zu = d, _plus(p, q, -1)
    return best, zu


def _bis(a: _Ding, b: _Ding, richtung, hoechstens: float, genau: float, weg=(0, 0, 0)) -> float | None:
    """So weit kommt a in dieser Richtung, bis es b berührt. None: Es kommt dort nicht an."""
    s = 0.0
    for _ in range(30):
        d, _w = _luecke(a, b, _plus(weg, richtung, s), hoechstens - s + genau)
        if d <= genau:
            return s
        s += d
        if s > hoechstens:
            return None
    return s


def _haut(b: _Ding, von, richtung, weit: float, genau: float) -> list | None:
    """Wo ein Strahl auf b trifft."""
    s = 0.0
    for _ in range(80):
        p = _plus(von, richtung, s)
        d, _q = b.naechster(p)
        if d <= genau:
            return p
        s += d
        if s > weit:
            return None
    return None


# -- Zusammensetzen ---------------------------------------------------------------------------------------------------------------
@contextlib.contextmanager
def _im_modell(teile: list[dict], dazu: list[dict] = ()):
    """Neben einer Fläche haben die Körper Claudes Zahlen, die Fläche einen Massstab (gelaende.py). Hier rechnen alle in ihrem, danach stehen wieder seine Zahlen da: genau die von vorher, wo sich
    nichts bewegte. dazu: neue Teile, die erst hier hineinkommen; wer schon in diesem Massstab steht, trägt selbst."""
    try:
        auflage = Auflage(teile)
        davor = [(t, dict(t), auflage.hin(t)) for t in teile] if auflage.land else []
    except FlaechenFehler:  # sagt danach tafel.py
        auflage, davor = Auflage([]), []
    davor = [(t, alt, neu) for t, alt, neu in davor if neu is not t]
    for t, _, neu in davor:
        t.update(neu)
    try:
        yield auflage
    finally:
        auflage.gruppiere(alle := [t for t in [*teile, *dazu] if "selbst" in t])  # sitzt das Dach jetzt auf dem Haus, gehört es zu ihm
        for t in alle:
            alt, jetzt = next((alt for u, alt, _ in davor if u is t), {}), auflage.her(t)
            neu = auflage.hin(alt, t) if alt else {}
            t.pop("selbst")
            t.update({k: alt[k] if k in alt and v == neu.get(k) else jetzt.get(k, v) for k, v in t.items()})


class _Bau:
    def __init__(self, teile: list[dict], finde: Callable, auflage: Auflage | None = None):
        self.teile, self.finde, self.dinge, self.auflage = teile, finde, {}, auflage or Auflage([])
        fertig = [self.auflage.fertig(t) for t in teile]
        ecken = [_plus([*p, 0.0][:3], [s * max(abs(float(t.get(k, 0))) for k in ("r", "r2"))] * 3) for t in fertig for p in t.get("punkte", []) if len(p) in (2, 3) for s in (-1, 1)]
        gross = max(max(p[k] for p in ecken) - min(p[k] for p in ecken) for k in range(3)) if ecken else 1.0
        self.gross = gross if 0 < gross < 1e9 else 1.0
        self.genau, self.stellen = self.gross * NAH, max(0, 4 - math.floor(math.log10(self.gross)))
        for i in range(len(teile)):
            self.miss(i)

    def miss(self, i: int) -> None:
        try:  # was sich nicht zeichnen lässt, meldet danach tafel.py
            self.dinge[i] = _Ding(_koerper(teil(self.auflage.fertig(self.teile[i])), self.gross))
        except (TafelFehler, ValueError, KeyError, TypeError, IndexError, OverflowError, ZeroDivisionError):
            self.dinge.pop(i, None)

    def schiebe(self, i: int, weg) -> None:
        if self.auflage.liegt(self.teile[i]):  # bleibt an seiner Stelle auf der Fläche
            return
        for k in ("punkte", "um"):
            if self.teile[i].get(k):
                self.teile[i][k] = [[round(v, self.stellen) for v in _plus([*p, 0.0][:3], weg)] for p in self.teile[i][k]]
        self.miss(i)

    def genannt(self, name, i: int) -> list[int]:
        """Die Teile, die so heissen, nie das Teil selbst."""
        return [j for j in self.finde(name, [{} if j == i else t for j, t in enumerate(self.teile)]) if j in self.dinge] if name else []

    def ding(self, nrn: list[int]) -> _Ding:
        return self.dinge[nrn[0]] if len(nrn) == 1 else _Ding([k for j in nrn for k in self.dinge[j].koerper])

    # -- was Claude dazu sagt --
    def folge(self, neu: set[int]) -> None:
        """Erst, woran etwas sitzt, dann es selbst. Was an etwas Verschobenem sitzt, geht mit."""
        fertig, offen, bewegt = set(), set(), set(neu)
        huellen = {i: [j for name in t["umschliesst"] for j in self.finde(name, [{} if j == i else x for j, x in enumerate(self.teile)])] for i, t in enumerate(self.teile) if t.get("umschliesst")}

        def geh(i: int) -> None:
            if i in fertig or i in offen:
                return
            offen.add(i)
            t = self.teile[i]
            woran = {k: self.genannt(t.get(k), i) for k in ("an", "von", "nach")}
            darin = [*huellen.get(i, ()), *(j for j in huellen if i in huellen and j != i and self._kleiner(huellen, j, i))]
            alle = {j for l in (*woran.values(), darin) for j in l}
            for j in alle:
                geh(j)
            if darin := [j for j in dict.fromkeys(darin) if j in self.dinge]:
                self.umhuelle(i, darin)
                bewegt.add(i)
            woran = {k: [j for j in l if j in self.dinge] for k, l in woran.items()}
            offen.discard(i)
            fertig.add(i)
            for k, l in woran.items():  # Nummern verschieben sich, wenn etwas dazukommt: Gemerkt wird der Name
                if l and re.fullmatch(r"z\d{1,2}", t[k].strip().lower()):
                    t[k] = self.teile[l[0]].get("text", "")
            if self.auflage.liegt(t):  # Seine Höhe weiss die Fläche
                pass
            elif i in self.dinge and self.auflage.traegt(t):
                if abs(hoch := self.auflage.darauf(t, self.dinge[i].kasten) - self.dinge[i].kasten[0][1]) > self.genau / 2:
                    for j in self.samt(i, set(woran["an"]), neu):
                        self.schiebe(j, [0.0, hoch, 0.0])
                        bewegt.add(j)
            elif i in bewegt or alle & bewegt:
                if t["art"] in (*BIEGSAM, *GERADE) and (woran["von"] or woran["nach"]):
                    self.verbinde(i, woran["von"], woran["nach"])
                    bewegt.add(i)
                elif woran["an"] and i in self.dinge and t["art"] in BIEGSAM and not t.get("seite"):
                    self.ende_an(i, self.ding(woran["an"]))
                elif woran["an"] and i in self.dinge:
                    if math.hypot(*(weg := self.platz(self.dinge[i], self.ding(woran["an"]), t.get("seite")))) > self.genau / 2:
                        for j in [i, *self.haengt_an(i, set(woran["an"]), neu)]:
                            self.schiebe(j, weg)
                            bewegt.add(j)
        for i in range(len(self.teile)):
            geh(i)

    def _kleiner(self, huellen: dict[int, list[int]], j: int, i: int) -> bool:
        """Zwei Gehäuse um dasselbe liegen ineinander, nicht aufeinander: Liegt j in i? Aussen ist, was das Grössere umschliesst."""
        if i in huellen[j] or not set(huellen[j]) & set(huellen[i]):
            return False
        gross = lambda n: max((max(abs(r) for _, r in k.umriss) for m in huellen[n] if m in self.dinge and m not in huellen for k in self.dinge[m].koerper if isinstance(k, _Rund)), default=0.0)  # noqa: E731
        return (gross(j), -len(huellen[j]), -j) < (gross(i), -len(huellen[i]), -i)

    def umhuelle(self, i: int, nrn: list[int]) -> None:
        """Ein Gehäuse nennt nur, was darin ist. Achse, Länge, Weite und Wand rechnet das Programm, darum kann nichts herausragen. Rund um das, was sich dreht, sonst ein durchsichtiger Kasten."""
        t, koerper = self.teile[i], [k for j in nrn for k in self.dinge[j].koerper]
        rund = [k for k in koerper if isinstance(k, _Rund)]
        for k in ("r", "r2", "innen", "dicke", "profil", "mal", "schritt", "um"):
            t.pop(k, None)
        if t["art"] == "quader" or not rund:
            l, h = _Ding(koerper).kasten
            luft = 0.05 * max(b - a for a, b in zip(l, h))
            t |= {"art": "quader", "punkte": [[round(v, self.stellen) for v in p] for p in (_plus(l, [luft] * 3, -1), _plus(h, [luft] * 3))], "glas": True}  # ein Kasten lässt sich nicht aushöhlen
            return self.miss(i)
        fuehrt = max(rund, key=lambda k: max(abs(r) for _, r in k.umriss))
        a, u = fuehrt.a, fuehrt.u

        def ort(p) -> tuple[float, float]:
            w = _plus(p, a, -1)
            return (s := _mal(w, u)), math.hypot(*_plus(w, u, -s))
        strecken = []  # (von, bis, so weit von der Achse)
        for k in koerper:
            if isinstance(k, _Rund) and abs(_mal(k.u, u)) > 0.995 and ort(k.a)[1] < 0.02 * self.gross:
                w = [ort(_plus(k.a, k.u, s))[0] for s, _ in k.umriss]
                strecken.append((min(w), max(w), max(abs(r) for _, r in k.umriss)))
            else:
                w = [ort([k.kasten[x][0], k.kasten[y][1], k.kasten[z][2]]) for x in (0, 1) for y in (0, 1) for z in (0, 1)]
                strecken.append((min(s for s, _ in w), max(s for s, _ in w), max(r for _, r in w)))
        weit, von, bis = max(r for *_, r in strecken), min(s for s, *_ in strecken), max(s for _, s, _ in strecken)
        wand, luft = 0.05 * weit, max(0.06 * (bis - von), 0.06 * weit)
        strecken = [(x - luft, y + luft, 1.08 * r + wand) for x, y, r in strecken]
        profil = [[s, max(r for x, y, r in strecken if x <= s <= y)] for s in sorted({s for x, y, _ in strecken for s in (x, y)})]
        hoch = [r for _, r in profil]
        profil = [[s, max(r, min(max(hoch[:n + 1]), max(hoch[n:])))] for n, (s, r) in enumerate(profil)]  # keine Taille zwischen zwei weiten Stellen
        von, bis = von - luft, bis + luft
        if bis - von < 0.9 * weit:  # flach wie eine Pumpe: vorn und hinten zu, bis auf ein Loch für die Welle. Ein langes ist ein Kanal und bleibt offen
            von, bis = von - luft, bis + luft
            profil = [[von, 0.3 * weit], *profil, [bis, 0.3 * weit]]
        t |= {"art": "drehkoerper", "punkte": [[round(v, self.stellen) for v in _plus(a, u, s)] for s in (von, bis)], "profil": [[round((s - von) / (bis - von), 4), round(r, self.stellen)] for s, r in profil], "dicke": round(wand, self.stellen + 1)}
        self.miss(i)

    def samt(self, i: int, ausser: set[int], neu: set[int]) -> list[int]:
        """Hebt das Gelände ein Haus, hebt es alles mit, was am Haus sitzt: Dach, Kamin und Fenster bleiben zueinander, wie Claude sie setzte."""
        aus = [i]
        for k in aus:
            aus += [j for j, t in enumerate(self.teile) if j not in aus and j not in ausser and j in self.dinge and k in self.genannt(t.get("an"), j)]
        return list(dict.fromkeys(m for k in aus for m in (k, *self.haengt_an(k, ausser, neu))))

    def haengt_an(self, i: int, ausser: set[int], neu: set[int]) -> list[int]:
        """Kleines, das es berührt und nicht sagt, woran es sitzt (ein Fenster am Haus), geht mit."""
        aus, raum = [], self.dinge[i].raum
        offen = [i]
        while offen:
            k = offen.pop()
            for j, d in self.dinge.items():
                t = self.teile[j]
                if j in neu and j != i and j not in aus and j not in ausser and d.raum < raum and not any(t.get(x) for x in ("an", "von", "nach")) and t["art"] not in BIEGSAM and _luecke(self.dinge[k], d, grenze=self.genau)[0] <= self.genau:
                    aus.append(j)
                    offen.append(j)
        return aus

    def platz(self, a: _Ding, b: _Ding, seite) -> list:
        """Der Weg, auf dem a an b kommt: bündig an dieser Seite, sonst auf dem kürzesten Weg."""
        if seite not in SEITEN and seite != "innen" and self.passt_auf(a, b):
            seite = "oben"
        if seite not in SEITEN and seite != "innen":
            steckt = any(all(x.kasten[0][k] <= y.mitte[k] <= x.kasten[1][k] for k in range(3)) for x, y in ((a, b), (b, a)))  # ein Ring um die Welle
            return [0.0] * 3 if steckt else _luecke(a, b)[1]
        achse, richtung = SEITEN.get(seite, (None, 1))
        weg = [0.0] * 3
        for k in range(3):
            if k == achse:
                continue
            l, h, bl, bh = a.kasten[0][k], a.kasten[1][k], b.kasten[0][k], b.kasten[1][k]
            da, dort, gemeinsam = h - l, bh - bl, min(h, bh) - max(l, bl)
            if seite == "innen":
                gut = gemeinsam >= 0.99 * da
            elif k == 1 and abs(l - bl) <= 0.15 * min(da, dort):  # beide stehen auf derselben Höhe
                gut = True
            else:  # etwa gleich breit (Dach und Haus) oder breiter (Rad und Welle): genau in die Mitte. Kleines auf Grossem bleibt, wo es Claude haben will
                gut = da < 0.85 * dort and gemeinsam >= 0.7 * da
            if gut:
                continue
            if seite != "innen" and da < 0.85 * dort and gemeinsam > -da:
                weg[k] = max(bl - l, 0.0) or min(bh - h, 0.0)
            else:
                weg[k] = (bl + bh - l - h) / 2
        if achse is not None:
            weg[achse] = b.kasten[1][achse] - a.kasten[0][achse] if richtung > 0 else b.kasten[0][achse] - a.kasten[1][achse]
            hin = [-richtung * (k == achse) for k in range(3)]
            weg = _plus(weg, hin, _bis(a, b, hin, a.mass[achse] + b.mass[achse], self.gross * 1e-4, weg) or 0.0)  # an einem Kegel noch etwas näher
        return weg

    def ans_teil(self, b: _Ding, her, r: float, spitz: bool = False) -> list:
        """Das Ende einer Leitung, die von her kommt: auf der Haut von b, ein wenig hinein, damit nichts klafft."""
        ziel = b.ziel(her)
        hin = _eins(_plus(ziel, her, -1))
        p = _haut(b, her, hin, math.dist(her, ziel) + self.genau, self.gross * 1e-4)
        if p is None:  # hohl, der Strahl geht hindurch
            p = b.naechster(her)[1]
            hin = _eins(_plus(p, her, -1))
        return p if spitz else _plus(p, hin, min(r, max(min(b.mass) / 2, self.genau)))

    def verbinde(self, i: int, von: list[int], nach: list[int]) -> None:
        t, a, b = self.teile[i], self.ding(von) if von else None, self.ding(nach) if nach else None
        weg = [[*map(float, p), 0.0][:3] for p in t.get("punkte", []) if len(p) in (2, 3)]
        if t.get("enden"):  # die beiden Enden sind gerechnet, dazwischen liegt, was Claude angab
            weg = weg[bool(von):len(weg) - bool(nach)]
        if t["art"] in GERADE:  # eine Achse, nichts dazwischen
            weg = [] if a and b else weg[-1:] if a else weg[:1]
        weg = [p for p in weg if all(d is None or d.naechster(p)[0] > self.genau for d in (a, b))]
        r = 0.0 if t["art"] in STRICH else abs(float(t.get("r", 0)))
        if weg:
            neu = ([self.ans_teil(a, weg[0], r)] if a else []) + weg + ([self.ans_teil(b, weg[-1], r, t["art"] == "pfeil")] if b else [])
        elif a and b:
            q = a.ziel(b.ziel(a.mitte))
            p = b.ziel(q)
            neu = [self.ans_teil(a, p, r), self.ans_teil(b, a.ziel(p), r, t["art"] == "pfeil")]
            if _mal(_plus(neu[1], neu[0], -1), _plus(p, q, -1)) <= 0:  # sie berühren sich schon
                neu = [q, p]
        else:
            return
        neu = [[round(v, self.stellen) for v in p] for p in neu]
        if max(math.dist(p, neu[0]) for p in neu) < 1e-6:  # von einem Teil zu ihm selbst: kein Weg
            return
        if t.get("enden") and len(neu) == len(t["punkte"]) and all(math.dist(p, q) <= self.genau / 2 for p, q in zip(neu, t["punkte"])):
            return
        t["punkte"], t["enden"] = neu, True
        self.miss(i)

    def ende_an(self, i: int, b: _Ding) -> None:
        """Eine Leitung, die an etwas sitzt: Ihr näheres Ende reicht dorthin, das andere bleibt."""
        t = self.teile[i]
        if _luecke(self.dinge[i], b, grenze=self.genau)[0] <= self.genau:
            return
        t["punkte"] = [[*p, 0.0][:3] for p in t["punkte"]]
        nr = min((0, -1), key=lambda n: b.naechster(t["punkte"][n])[0])
        t["punkte"][nr] = [round(v, self.stellen) for v in self.ans_teil(b, t["punkte"][nr], abs(float(t.get("r", 0))), t["art"] == "pfeil")]
        self.miss(i)

    # -- was nur fast stimmt --
    def boden(self) -> int | None:
        """Die flache Platte zuunterst, auf der alles steht. Maschinen, Moleküle und Planeten haben keine."""
        fest = {i: d for i, d in self.dinge.items() if self.teile[i]["art"] not in STRICH}
        if len(fest) < 3:
            return None
        l, h = ([f(d.kasten[n][k] for d in fest.values()) for k in range(3)] for n, f in enumerate((min, max)))
        for i, d in fest.items():
            flach = d.mass[1] <= 0.12 * max(d.mass[0], d.mass[2]) and self.teile[i].get("mal", 1) == 1 and teil(self.teile[i])["art"] in ("quader", "platte", "zylinder")
            if flach and all(d.mass[k] >= 0.6 * (h[k] - l[k]) for k in (0, 2)) and d.kasten[1][1] <= (l[1] + h[1]) / 2:
                return i
        return None

    def frei(self, i: int) -> bool:
        """Darf es sich bewegen, ohne dass Claude es sagt? Kugeln und Gläsernes schweben oft mit Absicht, Leitungen haben eigene Regeln."""
        t = self.teile[i]
        return teil(t)["art"] not in ("kugel", "rohr", *STRICH) and not t.get("glas") and not any(t.get(k) for k in ("an", "von", "nach"))

    def passt_auf(self, a: _Ding, b: _Ding) -> bool:
        """Wie ein Dach aufs Haus: etwa gleich breit, unten so hoch wie das andere oben, höchstens knapp daneben."""
        return abs(a.kasten[0][1] - b.kasten[1][1]) <= self.gross * FAST and all(0.8 * b.mass[k] <= a.mass[k] <= 1.6 * b.mass[k] and abs(a.mitte[k] - b.mitte[k]) <= 0.6 * (a.mass[k] + b.mass[k]) for k in (0, 2))

    def setze_auf(self, neu: set[int], boden: int) -> set[int]:
        """Das Dach neben dem Haus: Was in der Luft hängt, gerade so hoch, wie etwas etwa gleich Breites daneben oder darunter ist, gehört obendrauf."""
        d, nah, bewegt = self.dinge, self.gross * FAST, set()
        for i in sorted(i for i in d if i in neu and i != boden and self.frei(i)):
            a = d[i]
            if a.kasten[0][1] - d[boden].kasten[1][1] <= nah or all(a.mass[k] > 0.8 * d[boden].mass[k] for k in (0, 2)):  # so gross wie der Boden: eine Schicht über der anderen
                continue
            ziele = [j for j, b in d.items() if j not in (i, boden) and teil(self.teile[j])["art"] not in ("kugel", "rohr", *STRICH) and self.passt_auf(a, b)]
            if len(ziele) != 1:
                continue
            j, b = ziele[0], d[ziele[0]]
            gemeinsam = math.prod(max(min(a.kasten[1][k], b.kasten[1][k]) - max(a.kasten[0][k], b.kasten[0][k]), 0) / a.mass[k] for k in (0, 2))
            steht = gemeinsam >= 0.5 and _luecke(a, b, grenze=self.genau)[0] <= self.genau
            anderswo = any(k not in (i, j) and (c.raum > 0.3 * a.raum and _luecke(a, c, grenze=self.genau)[0] <= self.genau  # es hängt an etwas anderem, oder dort steht schon etwas
                                                or abs(c.kasten[0][1] - b.kasten[1][1]) <= nah and all(b.kasten[0][x] < c.mitte[x] < b.kasten[1][x] for x in (0, 2))) for k, c in d.items())
            if not steht and not anderswo:
                weg = self.platz(a, b, "oben")
                for k in [i, *self.haengt_an(i, {j}, neu)]:
                    self.schiebe(k, weg)
                    bewegt.add(k)
        return bewegt

    def sinke(self, neu: set[int], boden: int) -> set[int]:
        """Was knapp über dem Boden oder einem Teil schwebt, sinkt darauf, zusammen mit allem, was es berührt."""
        d, art = self.dinge, {i: teil(self.teile[i])["art"] for i in self.dinge}
        fest = [i for i in d if art[i] not in ("rohr", *STRICH) and not (self.teile[i].get("von") or self.teile[i].get("nach"))]
        haufen = {i: {i} for i in fest}
        for n, i in enumerate(fest):
            for j in fest[n + 1:]:
                if haufen[i] is not haufen[j] and _luecke(d[i], d[j], grenze=self.genau)[0] <= self.genau:
                    haufen[i] |= haufen[j]
                    for k in haufen[j]:
                        haufen[k] = haufen[i]
        bewegt = set()
        for h in sorted({id(h): h for h in haufen.values()}.values(), key=lambda h: min(d[i].kasten[0][1] for i in h)):
            ganz = _Ding([k for i in h for k in d[i].koerper])
            if boden in h or not h <= neu or all(art[i] == "kugel" for i in h) or any(self.teile[i].get("glas") for i in h) or any(ganz.mass[k] > 0.35 * d[boden].mass[k] for k in (0, 2)):
                continue
            grenze = min(self.gross * FAST, max(ganz.mass) / 2)
            unter = [j for j in fest if j not in h and all(min(ganz.kasten[1][k], d[j].kasten[1][k]) - max(ganz.kasten[0][k], d[j].kasten[0][k]) >= 0.4 * min(ganz.mass[k], d[j].mass[k]) for k in (0, 2))]
            tief = [s for j in unter for s in [_bis(ganz, d[j], (0, -1, 0), grenze, self.gross * 1e-4)] if s is not None]
            if tief and min(tief) > self.genau:
                for i in h:
                    self.schiebe(i, (0, -min(tief), 0))
                bewegt |= h
        return bewegt

    def reiche(self, neu: set[int], boden: int | None, weit: float) -> None:
        """Rohrenden und schlanke Stäbe, denen nur wenig (höchstens weit) bis zum nächsten Teil fehlt."""
        for i in sorted(neu & set(self.dinge)):
            t = self.teile[i]
            g = teil(t)
            stab = g["art"] == "zylinder" and math.dist(*g["punkte"]) > 1.5 * g["r"] and not g.get("innen") and g.get("r2", g["r"]) == g["r"]
            if t.get("von") or t.get("nach") or g.get("mal") or g["art"] != "rohr" and not stab:
                continue
            for nr, davor in ((0, 1), (-1, -2)):
                ende, r = g["punkte"][nr], g["r"]
                andere = [d for j, d in self.dinge.items() if j not in (i, boden) and self.teile[j]["art"] not in STRICH and not self.teile[j].get("glas") and _kastenluecke(self.dinge[i], d) <= weit]
                hin = _eins(_plus(ende, g["punkte"][davor], -1))
                abstand = []  # (Lücke, liegt es nach vorn?, Teil)
                for d in andere:
                    a, q = d.naechster(ende)
                    vorn = _mal(_plus(q, ende, -1), hin)
                    abstand.append((a if vorn > a / 2 else a - r, vorn > -a / 4, d))  # seitlich liegt schon seine Wand an, nach vorn endet es flach
                if not abstand or min(a for a, _, _ in abstand) <= self.genau:
                    continue
                treffer = [p for _, _, d in abstand for p in [_haut(d, ende, hin, weit, self.gross * 1e-4)] if p]
                nah = min(((a, n) for n, (a, vorn, _) in enumerate(abstand) if vorn and a <= weit), default=None)
                if treffer:
                    p = _plus(min(treffer, key=lambda q: math.dist(q, ende)), hin, min(r, self.genau * 3))
                elif nah and not stab:
                    p = self.ans_teil(abstand[nah[1]][2], ende, r)
                else:
                    continue
                t["punkte"][nr] = g["punkte"][nr] = [round(v, self.stellen) for v in p]
            self.miss(i)


def setze(teile: list[dict], neu: set[int], finde: Callable, lose: bool = True) -> None:
    """Rückt die Teile an ihren Platz, an Ort und Stelle. neu: Nummern der neuen oder geänderten; die übrigen bewegen sich nur, wenn das, woran sie
    sitzen, sich bewegt. finde(name, teile): die Nummern der Teile, die so heissen. lose: auch, was nur fast stimmt."""
    if not neu:
        return
    with _im_modell(teile) as auflage:
        bau = _Bau(teile, finde, auflage)
        if any(t.get(k) for t in teile for k in ("an", "von", "nach", "umschliesst")):
            bau.folge(neu)
        if lose and (boden := bau.boden()) is not None:
            if bewegt := bau.setze_auf(neu, boden) | bau.sinke(neu, boden):
                bau.folge(bewegt)
            bau.reiche(neu, boden, bau.gross * FAST)


def fuer_sich(teile: list[dict], weg: list[int], neue: list[dict], finde: Callable) -> bool:
    """Liegen die neuen Teile ganz woanders als die alten? Dann sind sie für sich um 0 herum gebaut und sollen an deren Platz."""
    neue = copy.deepcopy(neue)
    setze(neue, set(range(len(neue))), finde, False)
    with _im_modell(teile) as auflage:
        neue = [auflage.hin(t) for t in neue] if auflage.land else neue
        alt, neu = ([k for i, d in _Bau(l, finde, auflage).dinge.items() if i in nrn for k in d.koerper] for l, nrn in ((teile, weg), (neue, range(len(neue)))))
    return bool(alt and neu) and any(not l <= m <= h for m, l, h in zip(_Ding(neu).mitte, *_Ding(alt).kasten))


def ersetze(teile: list[dict], weg: list[int], neue: list[dict], name: str, finde: Callable, je: tuple[dict, list] | None = None) -> tuple[list[dict], set[int]]:
    """Statt der Teile weg stehen dort die neuen, feineren: Sie sind für sich gebaut, irgendwie gross um 0 herum, und kommen genau an diesen Platz.
    je: Mehrere wurden ersetzt, und die neuen heissen wieder so: (wer welche Nummern hatte, je neuem Teil sein Name; ohne Namen gehört es zum nächsten).
    Gibt alle Teile und die Nummern der neuen zurück."""
    with _im_modell(teile, neue) as auflage:
        return _ersetze(teile, weg, neue, name, finde, je, auflage)


def _ersetze(teile: list[dict], weg: list[int], neue: list[dict], name: str, finde: Callable, je: tuple[dict, list] | None, auflage: Auflage) -> tuple[list[dict], set[int]]:
    alt = _Bau(teile, finde, auflage)
    platz = _Ding([k for i in weg if i in alt.dinge for k in alt.dinge[i].koerper]) if any(i in alt.dinge for i in weg) else None
    setze(neue, set(range(len(neue))), finde, False)
    klein, steht = _Bau(neue, finde), False
    if platz and klein.dinge:
        ganz = klein.ding(list(klein.dinge))
        andere = [d for j, d in alt.dinge.items() if j not in weg and teile[j]["art"] not in BIEGSAM]
        # Es steht auf etwas, oder auf derselben Höhe wie etwas anderes; Räder auf einer Achse haben auch die Mitte gemeinsam
        steht = any(type(d.koerper[0]) is _Flaeche and _luecke(platz, d, grenze=2 * alt.genau)[0] <= 2 * alt.genau or abs(d.kasten[1][1] - platz.kasten[0][1]) <= 2 * alt.genau and _luecke(platz, d, grenze=2 * alt.genau)[0] <= 2 * alt.genau or abs(d.kasten[0][1] - platz.kasten[0][1]) <= alt.genau < abs(d.mitte[1] - platz.mitte[1]) for d in andere)
        passt = [p / max(g, klein.genau) for p, g in zip(platz.mass, ganz.mass)]
        s, naechste, _ = sorted((passt[0], passt[1] * (2 if steht else 1), passt[2]))  # was am Boden steht, darf höher werden als vorher
        gemeinsam = lambda l, h, d: math.prod(max(min(b, y) - max(a, x), 0.0) for a, b, x, y in zip(l, h, *d.kasten))  # noqa: E731
        lang = 0 if passt[0] <= passt[2] else 2
        # Drei Becken in einer Reihe sind länger als das eine: Ist daneben frei, dürfen sie hinausreichen, auf beide Seiten oder auf eine. Nur was steht; in einer Maschine zählt der genaue Platz
        for mehr, seite in [(m, x) for m in (2.0, 1.6, 1.3) for x in (0, 1, -1) if steht and s * m <= naechste] + [(1.0, 0)]:
            hin = [m - s * mehr * g for m, g in zip(platz.mitte, ganz.mitte)]
            hin[lang] += seite * (s * mehr * ganz.mass[lang] - platz.mass[lang]) / 2
            if steht:
                hin[1] = platz.kasten[0][1] - s * mehr * ganz.kasten[0][1]
            dort = [[s * mehr * v + h for v, h in zip(ecke, hin)] for ecke in ganz.kasten]
            if mehr == 1.0 or all(gemeinsam(*dort, d) <= gemeinsam(*platz.kasten, d) + 1e-9 * platz.raum for d in andere):
                s *= mehr
                break
        for t in neue:
            if t.get("art") in ("platte", "vieleck"):
                t.setdefault("dicke", klein.gross * 0.03)
            for k in ("punkte", "um"):
                if t.get(k):
                    t[k] = [[round(v * s + h, alt.stellen + 1) for v, h in zip([*p, 0.0][:3], hin)] for p in t[k]]
            t |= {k: round(t[k] * s, alt.stellen + 2) for k in ("r", "r2", "innen", "dicke") if k in t}
            t |= {"schritt": [v * s for v in t["schritt"]]} if t.get("schritt") else {}
            t |= {"profil": [[a, r * s] for a, r in t["profil"]]} if t.get("profil") else {}
            t |= {"selbst": {}} if auflage.land else {}  # steht jetzt im Massstab der Fläche
    aussen = lambda name, weg: next((g[:g.index(name)] if name in g else g for i in weg for g in [teile[i].get("gruppe", [])] if g), [])  # noqa: E731  ein Teil eines schon genaueren Teils
    fertig = _Bau(neue, finde).dinge if je else {}
    for i, t in enumerate(neue):
        n, w = name, weg
        if je:
            n = je[1][i] or min(je[0], key=lambda n: min((math.dist(alt.dinge[k].mitte, fertig[i].mitte) for k in je[0][n] if k in alt.dinge and i in fertig), default=math.inf))  # noqa: B023
            w = je[0][n]
        t["gruppe"] = [*aussen(n, w), n]
    enden = []  # Leitungen ohne von und nach, die am alten Teil endeten, finden danach das neue
    for i, t in enumerate(teile):
        if platz and i not in weg and i in alt.dinge and t["art"] in BIEGSAM and not (t.get("von") or t.get("nach")) and not auflage.liegt(t):
            enden += [(t, nr) for nr in (0, -1) if platz.naechster([*t["punkte"][nr], 0.0][:3])[0] <= abs(float(t.get("r", 0))) + alt.genau]
    ab = min(weg)
    aus, nrn = teile[:ab] + neue + [t for i, t in enumerate(teile) if i > ab and i not in weg], set(range(ab, ab + len(neue)))
    bau = _Bau(aus, finde, auflage)
    if da := [i for i in nrn if i in bau.dinge]:
        dort = bau.ding(da)
        for t, nr in enden:
            ende, r = [*t["punkte"][nr], 0.0][:3], abs(float(t.get("r", 0)))
            if dort.naechster(ende)[0] > r + bau.genau:
                t["punkte"][nr] = [round(v, bau.stellen) for v in bau.ans_teil(dort, ende, r)]
        if steht:
            bau.reiche(nrn, bau.boden(), max(dort.mass) * FAST * 1.5)
    return aus, nrn
