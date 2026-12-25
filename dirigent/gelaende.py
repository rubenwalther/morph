"""Flächen über einer Ebene für die 3D-Modelle der Tafel: ein Berg, eine Fehlerfläche, eine Membran, ein Potential, zwei Grössen und was aus ihnen wird.

Claude schreibt nur einen Ausdruck in x und y oder ein paar Stützpunkte [x, y, Höhe], und was darauf liegt (Wege, Punkte, Dinge) mit [x, y]: Die Höhe weiss das
Programm. Körper, die darauf stehen oder darüber schweben, tragen eigene Koordinaten in denselben Zahlen: [x, Höhe, y]. Hier entsteht daraus ein Netz aus Ringen (es
bleibt beim Drehen gleich gross und hat einen runden Rand), ein Massstab für alles zusammen, in dem man das Auf und Ab sieht, der Weg Schritt für Schritt über die
Fläche und die Seite, von der man am meisten davon sieht. Ein Haus am gestreckten Hang behält dabei seine Form und steht so hoch über dem Boden, wie seine Zahlen es sagen. Gezeichnet wird in web/modell.js, wie jeder andere Körper.

Reine Rechnung mit numpy, ein paar Millisekunden je Fläche; was schon gerechnet ist, liegt noch da.
"""
from __future__ import annotations

import functools
import json
import math

import numpy as np

from .rechnen import AusdruckFehler, ueber_ebene

RINGE, SEKTOREN = 30, 96  # so fein ist das Netz: Ringe von der Mitte nach aussen, Ecken je Ring
FEIN = 10_000  # die Höhen gehen als ganze Zahlen zur Bühne, 0 bis so viel; -1: Dort gibt es die Fläche nicht
RUNDUNGEN = (2.0, 2.6, 3.4, 5.0, 9.0, 24.0)  # Hochzahl des Umrisses |x|^n + |y|^n = 1: 2 ist rund, die letzte fast ein Rechteck
RELIEF, FLACH, STEIL = 0.46, 0.16, 0.6  # so hoch wird das Auf und Ab, gemessen an der Breite, wenn es von sich aus flacher oder steiler wäre
HANG, HANG_MAX = 1.0, 1.7  # und höchstens so steil werden die meisten Hänge: Viele Wellen nebeneinander sähen sonst aus wie Stacheln
GLEICH = (0.003, 4.0)  # sind die Körper so hoch, gemessen an der Breite der Ebene, zählen ihre Höhe und die Ebene in denselben Einheiten, und sie behalten ihre Form. Sonst (Kilometer und Meter) gilt für sie dieselbe Streckung wie für die Fläche
GANZ = 0.9  # höher als so viel mal die Breite wird mit ihr zusammen nichts gestreckt, auch nicht, was darüber schwebt
LINIEN = 12  # etwa so viele Höhenlinien
SCHRITTE, SCHRITT_MIN, SCHRITT_MAX = 20, 0.075, 0.26  # bergab: höchstens so viele Punkte sieht man, zwei nie näher und nie weiter auseinander als so viel vom halben Durchmesser
FEINER = 0.025  # so genau wird der Weg dahinter gerechnet
EBEN = 0.012  # fast eben: so wenig fällt es auf einem halben Durchmesser, gemessen am Auf und Ab des Ganzen. Vielleicht ist es ein Gipfel oder Sattel, vielleicht der flache Rand vor dem Tal
UNTEN = 1e-4  # was am Ende eines Wegs nur noch um so wenig fällt, gehört nicht mehr dazu
ZWISCHEN = 8  # so viele Stücke hat der Weg zwischen zwei Punkten
NEIGUNGEN = ((38.0, 0.0), (50.0, 0.15), (58.0, 0.3))  # so schräg von oben schaut man auf eine Fläche; steiler nur, wenn man so mehr davon sieht


WEICH = ("linie", "pfeil", "punkt", "rohr", "bogen")  # Wege und Stellen: Bei ihnen zählt jeder Punkt für sich
LOSE = ("punkt", "linie", "pfeil", "kugel")  # was Claude auch mit [x, y, Höhe] angeben könnte
MASSE = ("punkte", "um", "schritt", "r", "r2", "innen", "dicke", "profil")  # was an einem Körper mit eigenen Koordinaten ein Ort oder eine Länge ist


class FlaechenFehler(ValueError):
    pass


def _paare(punkte, n: int) -> list[list[float]]:
    return [[float(v) for v in p] for p in punkte or () if len(p) == n and all(abs(v) < 1e9 for v in p)]


def _spline(stuetzen: list[list[float]], mitte, halb):
    """Die glatteste Fläche durch ein paar Punkte (dünne Platte), begrenzt auf wenig mehr als ihre Höhen."""
    p = np.array(stuetzen)
    q, h = (p[:, :2] - mitte) / halb, p[:, 2]
    q, i = np.unique(np.round(q, 9), axis=0, return_index=True)  # zweimal dieselbe Stelle: die erste
    h, n = h[i], len(q)

    def kern(d2):
        return np.where(d2 > 0, d2 * np.log(np.maximum(d2, 1e-300)), 0.0)
    a = np.zeros((n + 3, n + 3))
    a[:n, :n] = kern(((q[:, None] - q[None]) ** 2).sum(-1))
    a[:n, n:] = np.c_[np.ones(n), q]
    a[n:, :n] = a[:n, n:].T
    w = np.linalg.lstsq(a, np.r_[h, 0, 0, 0], rcond=1e-10)[0]
    luft = 0.1 * (h.max() - h.min())

    def hoehe(x, y):
        x, y = np.asarray(x, float), np.asarray(y, float)
        s = np.stack([(x - mitte[0]) / halb[0], (y - mitte[1]) / halb[1]], -1)
        aus = kern(((s[..., None, :] - q) ** 2).sum(-1)) @ w[:n] + w[n] + s @ w[n + 1:]
        return np.clip(aus, h.min() - luft, h.max() + luft)
    return hoehe


def _schoen(v: float) -> float:
    """Die nächste runde Zahl: 1, 2, 2.5 oder 5 mal eine Zehnerpotenz."""
    z = 10.0 ** math.floor(math.log10(v))
    return min((1, 2, 2.5, 5, 10), key=lambda m: abs(m * z - v)) * z


class Land:
    """Alle Flächen eines Modells in einem gemeinsamen Massstab. auf: die Stellen [x, y] dessen, was darauf liegt; sie gehören ins Bild. dinge: die Körper mit eigenen
    Koordinaten [x, Höhe, y]; auch sie gelten in diesem Massstab. Je Ding: punkte, r, auf (die Nummer der Fläche, auf der es steht, oder -1), weich (ein Weg, kein Körper) und lose
    (kann auch [x, y, Höhe] heissen)."""

    def __init__(self, flaechen: list[dict], auf: list[list[float]], dinge: list[dict] = ()):
        self.f, ecken = [], []
        for t in flaechen:
            stuetzen, rand = _paare(t.get("punkte"), 3), _paare(t.get("punkte"), 2)
            if text := str(t.get("ausdruck") or "").strip():
                try:
                    self.f.append(ueber_ebene(text))
                except AusdruckFehler as e:
                    raise FlaechenFehler(str(e)) from None
                p = rand if len(rand) > 1 else [q[:2] for q in stuetzen] if len(stuetzen) > 1 else [[-1, -1], [1, 1]] if not auf else [*auf, [0, 0]]
                ecken += self._bereich(p, 0.0 if len(rand) > 1 else 0.15)
            elif len(stuetzen) >= 3:
                p = self._bereich([q[:2] for q in stuetzen], 0.12)
                (x0, y0), (x1, y1) = p
                self.f.append(_spline(stuetzen, np.array([(x0 + x1) / 2, (y0 + y1) / 2]), np.array([(x1 - x0) / 2, (y1 - y0) / 2])))
                ecken += p
            else:
                raise FlaechenFehler("flaeche braucht ausdruck in x und y und als punkte zwei Ecken des Ausschnitts, oder mindestens drei punkte [x, y, Höhe]")
        (x0, y0), (x1, y1) = self._bereich(ecken, 0.0)
        # Wer die Tiefe zählt wie sonst im Modell, mit z zum Betrachter, setzte alles neben die Fläche: Liegt es nur so herum auf ihr, war es so gemeint
        def drauf(vz: float) -> int:
            return sum(x0 <= sum(q[0] for q in d["punkte"]) / len(d["punkte"]) <= x1 and y0 <= vz * sum(q[2] for q in d["punkte"]) / len(d["punkte"]) <= y1 for d in [d for d in dinge if not d["lose"]] or dinge)
        self.kehrt = -1.0 if drauf(-1.0) > drauf(1.0) else 1.0
        auf = [*auf, *([q[0] + s * d["r"], self.kehrt * q[2] + z * d["r"]] for d in dinge if d["auf"] >= 0 and not d["lose"] for q in d["punkte"] for s in (-1, 1) for z in (-1, 1))]
        a, b = (x1 - x0) / 2, (y1 - y0) / 2
        for x, y in auf:  # Was darauf liegt, soll nicht über den Rand hinaus: Liegt es nur wenig daneben, wächst der Ausschnitt
            x0, x1, y0, y1 = max(min(x0, x), x0 - 0.5 * a), min(max(x1, x), x1 + 0.5 * a), max(min(y0, y), y0 - 0.5 * b), min(max(y1, y), y1 + 0.5 * b)
        self.mitte, self.halb = np.array([(x0 + x1) / 2, (y0 + y1) / 2]), np.array([(x1 - x0) / 2, (y1 - y0) / 2])
        u = np.abs((np.array(auf or [[self.mitte[0], self.mitte[1]]]) - self.mitte) / self.halb).clip(0, 0.985)
        self.rund = next((n for n in RUNDUNGEN if (u ** n).sum(-1).max() <= 0.93 ** n), RUNDUNGEN[-1])
        # Das Netz: Ringe um die Mitte, in Anteilen des halben Durchmessers
        w = np.arange(SEKTOREN) / SEKTOREN * 2 * np.pi
        r = (np.abs(np.cos(w)) ** self.rund + np.abs(np.sin(w)) ** self.rund) ** (-1 / self.rund)
        q = np.arange(1, RINGE + 1)[:, None] / RINGE
        self.netz = np.concatenate([[[0.0, 0.0]], np.stack([q * r * np.cos(w), q * r * np.sin(w)], -1).reshape(-1, 2)])
        ort = self.mitte + self.netz * self.halb
        self.grenzen, werte = [], []
        for f in self.f:
            h = f(ort[:, 0], ort[:, 1])
            if np.isfinite(h).sum() < SEKTOREN:
                raise FlaechenFehler("flaeche: In diesem Ausschnitt gibt es kaum einen Wert. Andere Ecken oder ein anderer Ausdruck")
            self.grenzen.append(self._ohne_pol(f, ort, h))
            werte.append(np.clip(h, *self.grenzen[-1]))
        self.tief, self.hoch = min(np.nanmin(h) for h in werte), max(np.nanmax(h) for h in werte)
        # Der Massstab, einer für alles: Passt es von sich aus, gelten die Zahlen, wie Claude sie schrieb. Sonst wird die Ebene 100 breit, und die Höhe so, dass man das Auf und Ab sieht
        dinge = [d for d in dinge if not (d["lose"] and self.trifft(max(d["auf"], 0), d["punkte"]))]
        a, b = self.halb
        schmal = 1.0 if 0.4 <= b / a <= 2.5 else 0.8 * a / b
        breit, hub = 2 * max(a, b * schmal), self.hoch - self.tief
        hoehen = [max(q[1] for q in d["punkte"]) - min(q[1] for q in d["punkte"]) + 2 * d["r"] * d["lose"] for d in dinge if not d["weich"]]
        self.eigen = bool(hoehen) and max(hub / breit, *(h / breit for h in hoehen)) <= GLEICH[1] and max(hoehen) >= GLEICH[0] * breit
        schmal = 1.0 if self.eigen else schmal
        breit = 2 * max(a, b * schmal)
        tief, hoch = (self.tief, self.hoch) if self.eigen else self._ganz_hoch(dinge)
        hang = max((self._hang(f, g, breit, schmal) for f, g in zip(self.f, self.grenzen)), default=0.0)  # so steil ist es, wenn nichts gestreckt wird
        gut = (hub <= 1e-9 * breit or FLACH <= hub / breit <= STEIL and hang <= HANG_MAX) and hoch - tief <= GANZ * breit
        if gut and schmal == 1.0 and max(np.abs(ort).max(), abs(tief), abs(hoch)) < 1e5 and breit > 1e-3:
            self.mass, self.ab = np.array([1.0, 1.0, 1.0]), np.zeros(3)  # je Einheit in x, Höhe und y; und was dort 0 ist
        else:
            s = 100 / breit
            self.mass = np.array([s, s if gut else s * min(RELIEF * breit / max(hub, 1e-300), HANG / max(hang, 1e-300), GANZ * breit / max(hoch - tief, 1e-300)), s * schmal])
            self.ab = np.array([self.mitte[0], (self.tief + self.hoch) / 2, self.mitte[1]])
        self.breit = float(breit * self.mass[0])
        self.stellen = max(0, 5 - math.floor(math.log10(self.breit)))
        self.werte = werte

    def _ganz_hoch(self, dinge: list[dict]) -> tuple[float, float]:
        """Von wo bis wo alles zusammen reicht. Was auf einer Fläche steht, zählt ab dort: Seine eigene Höhe rückt erst zusammen.py zurecht, und daran soll sich der Massstab nicht ändern."""
        tief, hoch = self.tief, self.hoch
        for d in dinge:
            h = [q[1] for q in d["punkte"]]
            if d["auf"] >= 0:
                unter = self.hoehe(d["auf"], self.drin([[q[0], self.kehrt * q[2]] for q in d["punkte"]]))
                hoch = max(hoch, (float(np.nanmin(unter)) if np.isfinite(unter).any() else self.hoch) + max(h) - min(h))
            else:
                tief, hoch = min(tief, *h), max(hoch, *h)
        return tief, hoch

    def trifft(self, nr: int, p) -> bool:
        """Sind das Stellen [x, y, Höhe] auf dieser Fläche?"""
        q = np.asarray(p, float)
        nah = np.abs(self.hoehe(nr, q[:, :2]) - q[:, 2]) <= 0.03 * max(self.hoch - self.tief, 1e-9)
        return bool(nah.all() and (np.abs((q[:, :2] - self.mitte) / self.halb) <= 1.05).all())

    @staticmethod
    def _bereich(p, luft: float) -> list[list[float]]:
        x, y = [q[0] for q in p], [q[1] for q in p]
        x0, x1, y0, y1 = min(x), max(x), min(y), max(y)
        a, b = x1 - x0, y1 - y0
        a, b = a or b or 2.0, b or a or 2.0
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        return [[mx - a * (0.5 + luft), my - b * (0.5 + luft)], [mx + a * (0.5 + luft), my + b * (0.5 + luft)]]

    def _hang(self, f, grenzen, breit: float, schmal: float) -> float:
        """Wie steil neun Zehntel der Fläche höchstens sind (Höhe je Weg)."""
        u = np.linspace(-0.95, 0.95, 40)
        x, y = np.meshgrid(self.mitte[0] + u * self.halb[0], self.mitte[1] + u * self.halb[1])
        d, z = np.gradient(np.clip(f(x, y), *grenzen), y[:, 0] * schmal, x[0])
        s = np.hypot(d, z)
        return float(np.quantile(s[np.isfinite(s)], 0.9)) if np.isfinite(s).any() else 0.0

    def _ohne_pol(self, f, ort, h) -> tuple[float, float]:
        """Zwischen welchen Höhen man die Fläche zeigt. Läuft sie an einer Stelle ins Unendliche (1/r), sähe man sonst nur einen Stachel; ein schmaler Gipfel bleibt ganz."""
        gut = h[np.isfinite(h)]
        lo, hi = float(gut.min()), float(gut.max())
        if hi - lo <= 0:
            return lo, hi
        grenzen = []
        for ende, grenze, vz in ((np.nanargmin(h), lo, -1), (np.nanargmax(h), hi, 1)):
            nah = np.linspace(-1, 1, 21) * 1.2 / RINGE
            x, y = np.meshgrid(ort[ende][0] + nah * self.halb[0], ort[ende][1] + nah * self.halb[1])
            genauer = f(x, y)
            weiter = vz * (np.nanmax(vz * genauer) if np.isfinite(genauer).any() else vz * grenze)
            if abs(weiter - grenze) > 0.35 * (hi - lo) or abs(grenze) >= 1e8:
                grenze = float(np.quantile(gut, 0.985 if vz > 0 else 0.015))
            grenzen.append(grenze)
        return min(grenzen), max(grenzen)

    # -- Von der Ebene ins Modell -------------------------------------------------------------------------------------------------
    def hoehe(self, nr: int, p) -> np.ndarray:
        """Die Höhe an den Stellen [x, y], wie Claude sie schrieb."""
        p = np.asarray(p, float)
        return np.clip(self.f[nr](p[..., 0], p[..., 1]), *self.grenzen[nr])

    def ort(self, nr: int, p) -> list[list[float]]:
        """Stellen auf der Fläche in den Koordinaten des Modells: x nach rechts, y nach oben, und das y der Ebene nach hinten."""
        p = np.asarray(p, float).reshape(-1, 2)
        h = self.hoehe(nr, p)
        h = np.where(np.isfinite(h), h, self.tief)
        q = (np.stack([p[:, 0], h, p[:, 1]], -1) - self.ab) * self.mass * [1, 1, -1]
        return [[round(float(v), self.stellen) + 0.0 for v in z] for z in q]

    def versatz(self, nr: int, p) -> np.ndarray:
        """Über den Stellen [x, y]: Wo im Modell liegt dort die Höhe 0 eines Körpers, der seine Form behält? So steht er gleich hoch über dem Boden wie in Claudes Zahlen."""
        h = self.hoehe(nr, self.drin(p))
        h = np.where(np.isfinite(h), h, self.tief)
        return (h - self.ab[1]) * self.mass[1] - h * self.mass[0]

    def hin(self, p, nr: int = 0, versatz: float | None = None) -> list[list[float]]:
        """Orte [x, Höhe, y], wie Claude sie schrieb, in den Koordinaten des Modells. versatz: für alle derselbe, sonst zählt der Boden unter jedem."""
        p = np.asarray(p, float).reshape(-1, 3)
        q = (p * [1, 1, self.kehrt] - self.ab) * self.mass * [1, 1, -1]
        if self.eigen:
            q[:, 1] = p[:, 1] * self.mass[0] + (self.versatz(nr, p[:, [0, 2]] * [1, self.kehrt]) if versatz is None else versatz)
        return (np.round(q, self.stellen + 2) + 0.0).tolist()

    def her(self, q, nr: int = 0, versatz: float | None = None) -> list[list[float]]:
        """Und zurück."""
        q = np.asarray(q, float).reshape(-1, 3)
        p = (q * [1, 1, -1] / self.mass + self.ab) * [1, 1, self.kehrt]
        if self.eigen:
            p[:, 1] = (q[:, 1] - (self.versatz(nr, p[:, [0, 2]] * [1, self.kehrt]) if versatz is None else versatz)) / self.mass[0]
        return [[float(f"{v:.7g}") + 0.0 for v in z] for z in p]

    def umriss(self) -> list[list[float]]:
        """Ein paar Punkte aller Flächen, am Rand ganz: So gross ist, was man sieht."""
        netz = self.mitte + np.concatenate([self.netz[::5], self.netz[-SEKTOREN:]]) * self.halb
        return [p for n in range(len(self.f)) for p in self.ort(n, netz)]

    def eben(self, x: float, z: float) -> list[float]:
        """Umgekehrt: Über welcher Stelle [x, y] liegt das im Modell?"""
        return [x / self.mass[0] + self.ab[0], -z / self.mass[2] + self.ab[2]]

    def drin(self, p) -> list[list[float]]:
        """Was über den Rand hinausliegt, rückt an ihn heran."""
        u = (np.asarray(p, float).reshape(-1, 2) - self.mitte) / self.halb
        weit = (np.abs(u) ** self.rund).sum(-1) ** (1 / self.rund)
        return (self.mitte + u * np.minimum(1, 0.985 / np.maximum(weit, 1e-9))[:, None] * self.halb).tolist()

    def flaeche(self, nr: int, t: dict) -> dict:
        """Das fertige Teil: der Kasten darum, die Höhen auf den Ringen, die Höhenlinien."""
        h, spanne = self.werte[nr], self.hoch - self.tief
        ganz = [-1 if not np.isfinite(v) else round((v - self.tief) / spanne * FEIN) if spanne > 0 else 0 for v in h]
        ecken = [[(v - ab) * m for v, ab, m in zip(e, self.ab, self.mass)] for e in ((self.mitte[0] - self.halb[0], self.tief, self.mitte[1] - self.halb[1]), (self.mitte[0] + self.halb[0], self.hoch, self.mitte[1] + self.halb[1]))]
        punkte = [[ecken[0][0], ecken[0][1], -ecken[1][2]], [ecken[1][0], ecken[1][1], -ecken[0][2]]]  # die Ebene liegt mit ihrem y nach hinten
        stufe = _schoen(spanne / LINIEN) if spanne > 1e-9 * max(abs(self.hoch), 1e-9) else 0.0
        return {**{k: v for k, v in t.items() if k not in ("r", "r2", "innen", "profil", "mal", "schritt", "um", "an", "seite", "von", "nach")}, "eben": t.get("punkte") or [], "punkte": [[round(float(v), self.stellen) + 0.0 for v in p] for p in punkte],
                "hoehen": ganz, "rund": self.rund, "dicke": round(abs(float(t.get("dicke") or 0.022 * self.breit)), self.stellen),
                **({"linien": [round(float(stufe * self.mass[1]), self.stellen + 2), round(float(-self.ab[1] * self.mass[1]), self.stellen)]} if stufe else {})}

    # -- Wege ---------------------------------------------------------------------------------------------------------------------
    @functools.lru_cache(maxsize=16)  # noqa: B019  solange das Land da ist
    def _bergab(self, nr: int, start: tuple) -> list[list[float]]:
        hub, d = max(self.hoch - self.tief, 1e-12), 1e-3
        kreuz = np.array([[0, 0], [d, 0], [-d, 0], [0, d], [0, -d]])

        def g(u):
            return self.hoehe(nr, self.mitte + np.asarray(u) * self.halb) / hub

        def steil(u):  # Höhe und Gefälle
            h = g(u + kreuz)
            return h[0], np.array([h[1] - h[2], h[3] - h[4]]) / (2 * d)

        def weit(v) -> float:
            return float((np.abs(v) ** self.rund).sum() ** (1 / self.rund))
        u0 = (np.array(self.drin(start)[0]) - self.mitte) / self.halb
        if not np.isfinite(g(u0)):
            return [list(start)]
        w = np.linspace(0, 2 * np.pi, 24, endpoint=False)
        ringsum = 0.04 * np.stack([np.cos(w), np.sin(w)], -1)

        def hinunter(u, hoch, s):  # genau auf einem Gipfel oder Sattel: dorthin, wo es zuerst hinuntergeht; None: Es ist ein Tal, oder ringsum gleich steil
            h = np.where(np.isfinite(v := g(u + ringsum)), v, np.inf)
            return u + ringsum[h.argmin()] if h.min() < hoch - 0.06 * float(np.hypot(*s)) - 1e-4 else None
        u, weg, klein, (hoch, s) = u0, [u0], FEINER, steil(u0)
        steigung = [float(np.hypot(*s))]
        for _ in range(300):
            if not np.isfinite(s).all():
                break
            n = float(np.hypot(*s))
            if n < EBEN and (v := hinunter(u, hoch, s)) is not None:
                if weit(v) > 0.985:
                    break
                if len(weg) == 1:  # auf dem Gipfel selbst beginnt er noch nicht
                    weg.clear()
                    steigung.clear()
                h, s2 = steil(v)
            elif n < 1e-9:  # ganz eben
                break
            else:  # auch wo es kaum fällt: Vor dem Tal liegt oft ein flacher Rand
                v = u - s / n * klein
                if weit(v) > 0.985 or not np.isfinite(g(v)):  # Es fliesst über den Rand hinaus: bis dorthin
                    k = next((k for k in np.linspace(1, 0, 21) if weit(u + k * (v - u)) <= 0.985 and np.isfinite(g(u + k * (v - u)))), 0.0)
                    weg.append(u + k * (v - u))
                    steigung.append(n)
                    break
                h, s2 = steil(v)
                if h > hoch - 1e-9 or s @ s2 < 0:  # in einer engen Rinne geht es hin und her: Was sich dabei aufhebt, fällt weg, übrig bleibt die Richtung der Rinne
                    q = -(s / n + s2 / max(float(np.hypot(*s2)), 1e-12))
                    v = u + q / max(float(np.hypot(*q)), 1e-12) * klein
                    h, s2 = steil(v)
                    if np.hypot(*q) < 0.02 or weit(v) > 0.985 or not h < hoch - 1e-9:
                        klein /= 2
                        if klein < 0.003:  # unten
                            break
                        continue
            weg.append(v)
            steigung.append(float(np.hypot(*s2)))
            u, hoch, s = v, h, s2
        hoehen = g(np.array(weg))
        ende = next((i for i, h in enumerate(hoehen) if h - hoehen[-1] <= UNTEN), 0) + 1  # im Tal selbst rutschte er sonst noch ein wenig umher
        weg, steigung = weg[:ende], steigung[:ende]
        # Wo es steil ist, macht er grosse Schritte, wo es flach wird, kleine; so dicht, dass man statt Punkten einen Balken sähe, liegen sie nie
        je, abstand = SCHRITT_MAX / max(*steigung, 1e-9), SCHRITT_MIN
        while True:
            aus, lang = weg[:1], 0.0
            for i in range(1, len(weg)):
                lang += float(np.hypot(*(weg[i] - weg[i - 1])))
                if lang >= min(max(steigung[i] * je, abstand), max(SCHRITT_MAX, abstand)) and np.hypot(*(weg[i] - weg[-1])) >= abstand:
                    aus.append(weg[i])
                    lang = 0.0
            aus += weg[1:][-1:]
            if len(aus) <= SCHRITTE:
                return [(self.mitte + v * self.halb).tolist() for v in aus]
            abstand *= 1.15

    def bergab(self, nr: int, start) -> list[list[float]]:
        """Von einer Stelle aus Schritt für Schritt dem steilsten Gefälle nach, wie Wasser, eine Kugel oder ein Netz, das lernt: Je flacher es wird, desto kürzer die Schritte."""
        return self._bergab(nr, tuple(float(v) for v in start))

    def weg(self, nr: int, knoten) -> list[list[float]]:
        """Geschwungen durch diese Punkte, überall auf der Fläche, in den Koordinaten des Modells: zwischen zweien je ZWISCHEN Stücke."""
        k = np.array(knoten, float)
        p = np.concatenate([k[:1], k, k[-1:]])
        aus = []
        for i in range(len(k) - 1):
            a, b, c, d = p[i:i + 4]
            s = np.arange(ZWISCHEN)[:, None] / ZWISCHEN
            aus.append(0.5 * (2 * b + (c - a) * s + (2 * a - 5 * b + 4 * c - d) * s ** 2 + (3 * b - a - 3 * c + d) * s ** 3))
        return self.ort(nr, self.drin(np.concatenate([*aus, k[-1:]])))

    # -- Von wo man schaut ----------------------------------------------------------------------------------------------------------
    def _hoch3(self, nr: int, x, z):
        """Höhe der Fläche im Modell über (x, z), aus dem Netz abgelesen; -inf neben ihr."""
        u, v = ((x / self.mass[0] + self.ab[0]) - self.mitte[0]) / self.halb[0], ((-z / self.mass[2] + self.ab[2]) - self.mitte[1]) / self.halb[1]
        weit = (np.abs(u) ** self.rund + np.abs(v) ** self.rund) ** (1 / self.rund)
        r, s = np.clip(np.round(weit * RINGE).astype(int), 0, RINGE), np.round(np.arctan2(v, u) / (2 * np.pi) * SEKTOREN).astype(int) % SEKTOREN
        h = self.werte[nr][np.where(r > 0, 1 + (r - 1) * SEKTOREN + s, 0)]
        return np.where((weit <= 1) & np.isfinite(h), (h - self.ab[1]) * self.mass[1], -np.inf)

    @functools.lru_cache(maxsize=4)  # noqa: B019  der Blick desselben Bildes, solange das Land da ist
    def _blick(self, was: str) -> list[float]:
        return self._suche_blick(*json.loads(was))

    def blick(self, wege: list, stellen: list) -> list[float]:
        return self._blick(json.dumps([wege, stellen]))

    def _suche_blick(self, wege: list[list[list[float]]], stellen: list[list[float]]) -> list[float]:
        """(Drehung, Neigung) in Grad: So verdeckt kein Berg, worum es geht, und ein Weg läuft quer durchs Bild, von links nach rechts, wie man liest: bergab von oben nach unten, bergauf von unten nach oben."""
        netz = self.mitte + self.netz[1::13] * self.halb
        grund = np.concatenate([np.array(self.ort(n, netz)) for n in range(len(self.f))])
        weg, orte = np.array([p for w in wege for p in w[::max(len(w) // 24, 1)]]).reshape(-1, 3), np.array(stellen).reshape(-1, 3)
        alle, best, wahl = np.concatenate([grund, weg, orte]), -1e9, [-32.0, NEIGUNGEN[0][0]]
        teile = [(slice(0, len(grund)), 1.0), (slice(len(grund), len(grund) + len(weg)), 2.0), (slice(len(grund) + len(weg), None), 2.5)]  # Was einen Namen hat, will man am meisten sehen
        auf, t = self.breit * 0.012, np.linspace(0.025, 1.0, 24)[:, None] * self.breit
        for grad in range(-180, 180, 15):
            d = math.radians(grad)
            x = (alle[:, 0] * math.cos(d) + alle[:, 2] * math.sin(d)) / self.breit
            quer = -0.0004 * abs(grad + 32) + (0.5 * float(np.ptp(x[len(grund):])) if len(alle) > len(grund) else 0.0)
            quer += sum(0.5 / len(wege) * float((w[-1][0] - w[0][0]) * math.cos(d) + (w[-1][2] - w[0][2]) * math.sin(d)) / self.breit for w in wege)
            for neigung, kostet in NEIGUNGEN:
                neig = math.radians(neigung)
                hoch = lambda p: (p[0] * math.sin(neig) * math.sin(d) + p[1] * math.cos(neig) - p[2] * math.sin(neig) * math.cos(d)) / self.breit  # noqa: E731, B023
                q = alle[None] + np.array([0, auf, 0]) + t[..., None] * np.array([-math.cos(neig) * math.sin(d), math.sin(neig), math.cos(neig) * math.cos(d)])
                frei = ~np.any([(self._hoch3(n, q[..., 0], q[..., 2]) > q[..., 1]).any(0) for n in range(len(self.f))], 0)
                punkte = quer - kostet + sum(0.9 / len(wege) * float(hoch(w[0]) - hoch(w[-1])) * (1 if w[0][1] >= w[-1][1] else -1) for w in wege) + sum(mal * float(frei[s].mean()) for s, mal in teile if frei[s].size)
                if punkte > best:
                    best, wahl = punkte, [float(grad), neigung]
        return wahl


def hoehe_im_netz(t: dict, x: float, z: float) -> float | None:
    """Die Höhe einer fertigen Fläche über einer Stelle im Modell; None: Dort ist sie nicht."""
    (x0, y0, z0), (x1, y1, z1) = t["punkte"]
    u, v = (2 * x - x0 - x1) / ((x1 - x0) or 1), -(2 * z - z0 - z1) / ((z1 - z0) or 1)
    weit = (abs(u) ** t["rund"] + abs(v) ** t["rund"]) ** (1 / t["rund"])
    if weit > 1 + 1e-9:
        return None
    r, s = min(weit, 1.0) * RINGE, (math.atan2(v, u) / (2 * math.pi) % 1.0) * SEKTOREN
    ecke = lambda i, j: t["hoehen"][1 + (i - 1) * SEKTOREN + j % SEKTOREN if i else 0]  # noqa: E731
    i, j = min(int(r), RINGE - 1), int(s)
    h = [ecke(i, j), ecke(i, j + 1), ecke(i + 1, j), ecke(i + 1, j + 1)]
    if min(h) < 0:
        return None
    a, b = r - i, s - j
    return y0 + (y1 - y0) / FEIN * ((1 - a) * ((1 - b) * h[0] + b * h[1]) + a * ((1 - b) * h[2] + b * h[3]))


@functools.lru_cache(maxsize=24)
def _land(roh: str) -> Land:
    return Land(*json.loads(roh))


def _liegt(t: dict) -> bool:
    """Nur [x, y] angegeben: Das liegt auf der Fläche."""
    p = t.get("punkte") or ()
    return t.get("art") != "flaeche" and "eben" not in t and "selbst" not in t and bool(p) and all(len(q) == 2 for q in p)


class Auflage:
    """Was in einem Modell auf welcher Fläche liegt oder steht. Ohne Fläche (land None) bleibt jedes Teil, wie es ist."""

    def __init__(self, teile: list[dict]):
        self.nummer = {id(t): i for i, t in enumerate(t for t in teile if t.get("art") == "flaeche" and "hoehen" not in t)}
        self.namen = [str(t.get("text") or "").strip().lower() for t in teile if id(t) in self.nummer]
        self.land, self.wege, self.stellen, self.hinweise = None, [], [], []
        if self.nummer:
            flaechen = [{k: t[k] for k in ("ausdruck", "punkte") if t.get(k)} for t in teile if id(t) in self.nummer]
            self.land = _land(json.dumps([flaechen, [p for t in teile if _liegt(t) for p in _paare(t["punkte"], 2)], [d for t in teile if (d := self._ding(t))]]))
        self.gruppiere(teile)

    def gruppiere(self, teile: list[dict]) -> None:
        """Was sich berührt, gehört zusammen: Wand, Dach und Kamin behalten am Hang ihre Lage zueinander, für alle gilt der Boden unter ihrer Mitte. Ob die Teile schon im Massstab des Modells
        stehen, sieht man an selbst."""
        self.versatz, haufen = {}, []
        for t in teile if self.land is not None and self.land.eigen else ():
            if t["art"] in WEICH or t.get("von") or t.get("nach") or not ("selbst" in t or self.frei(t)) or (d := self._ding(t)) is None:
                continue
            k = [[f(q[a] for q in d["punkte"]) + s * d["r"] for a in range(3)] for f, s in ((min, -1), (max, 1))]
            neu, luft = [k, [t]], 0.004 * self.land.breit / (1 if "selbst" in t else float(self.land.mass[0]))
            for h in [h for h in haufen if all(h[0][0][a] <= k[1][a] + luft and k[0][a] <= h[0][1][a] + luft for a in range(3))]:
                haufen.remove(h)
                neu = [[list(map(min, neu[0][0], h[0][0])), list(map(max, neu[0][1], h[0][1]))], neu[1] + h[1]]
            haufen.append(neu)
        for (l, h), dabei in haufen:
            x, z, hier, breit, land = (l[0] + h[0]) / 2, (l[2] + h[2]) / 2, "selbst" in dabei[0], max(h[0] - l[0], h[2] - l[2]), self.land
            if h[1] - l[1] <= 0.1 * breit and breit >= 0.25 * land.breit / (1 if hier else float(land.mass[0])) and all(self._auf(t) < 0 for t in dabei):  # ein See: Sein Spiegel ist eine Höhe im Gelände, und das Ufer liegt dort, wo es so hoch ist
                spiegel = h[1] / float(land.mass[1]) + float(land.ab[1]) if hier else h[1]
                weg = float((spiegel - land.ab[1]) * land.mass[1] - spiegel * land.mass[0])
            else:
                weg = float(land.versatz(max(0, *map(self._auf, dabei)), [land.eben(x, z) if hier else [x, land.kehrt * z]])[0])
            self.versatz |= {id(t): round(weg, 9) for t in dabei}

    def _auf(self, t: dict) -> int:
        """Die Nummer der Fläche, an der es laut an sitzt, sonst -1."""
        return self.namen.index(an) if (an := self._an(t)) and an in self.namen else -1

    def _welche(self, t: dict) -> int:
        return self.namen.index(an) if (an := self._an(t)) in self.namen else 0

    @staticmethod
    def _an(t: dict) -> str:
        return str(t.get("an") or "").strip().lower()

    def _ding(self, t: dict) -> dict | None:
        """Ein Körper mit eigenen Koordinaten, so viel davon, wie der Massstab wissen muss: die Ecken seines Kastens samt Wiederholungen."""
        p = [[*map(float, q), 0.0][:3] for q in t.get("punkte") or () if len(q) in (2, 3) and all(abs(v) < 1e9 for v in q)]
        if t.get("art") == "flaeche" or "eben" in t or not p or _liegt(t):
            return None
        lose, r = t.get("art") in LOSE, max(abs(float(t.get(k) or 0)) for k in ("r", "r2"))
        if not lose:
            weit = [float(v) * (min(max(int(t.get("mal") or 1), 1), 60) - 1) for v in [*(t.get("schritt") or ()), 0, 0, 0][:3]]
            l, h = ([f(f(q[k], q[k] + weit[k]) for q in p) for k in range(3)] for f in (min, max))
            p = [[x, y, z] for x in (l[0], h[0]) for z in (l[2], h[2]) for y in (l[1], h[1])]
        return {"punkte": p, "r": r, "auf": self._auf(t), "weich": t.get("art") in WEICH, "lose": lose}

    def liegt(self, t: dict) -> bool:
        return self.land is not None and (_liegt(t) or self._mit_hoehe(t) is not None)

    def _mit_hoehe(self, t: dict) -> dict | None:
        """Nannte Claude zu einer Stelle auch gleich die Höhe [x, y, Höhe], und sie stimmt, dann liegt es dort: Als Koordinaten im Raum gelesen schwebte es irgendwo daneben."""
        p = t.get("punkte") or ()
        if t.get("art") not in LOSE or "eben" in t or "selbst" in t or not p or len(_paare(p, 3)) != len(p) or not self.land.trifft(self._welche(t), p):
            return None
        return {**t, "punkte": [[float(v) for v in q[:2]] for q in p]}

    def frei(self, t: dict) -> bool:
        """Hat es eigene Koordinaten [x, Höhe, y], oder bekommt es sie erst (von, nach)?"""
        return self.land is not None and "selbst" not in t and "eben" not in t and id(t) not in self.nummer and t.get("art") != "flaeche" and not self.liegt(t)

    def traegt(self, t: dict) -> bool:
        """Steht es mit eigenen Koordinaten im Raum und sagt, dass es an einer Fläche sitzt?"""
        return self.land is not None and not self.liegt(t) and id(t) not in self.nummer and self._auf(t) >= 0

    def _umgerechnet(self, t: dict, hin: bool, wie: dict | None = None) -> dict:
        """Alle Orte und Längen eines Körpers in den Massstab der Fläche oder zurück. Dicken gelten, wie sie auf der Ebene gälten. wie: das Teil, zu dessen Gruppe er gehört."""
        land, ort, nr, versatz = self.land, self.land.hin if hin else self.land.her, max(self._auf(t), 0), self.versatz.get(id(t if wie is None else wie))
        m, hoch = float(land.mass[0]), float(land.mass[0 if land.eigen else 1])
        je, flach = m if hin else 1 / m, min(m, hoch) if hin else 1 / min(m, hoch)  # eine Platte liegt meist: Ihre Dicke ist eine Höhe
        mal = lambda v, s: float(f"{float(v) * s:.7g}")  # noqa: E731
        aus = {k: ort([[*map(float, p), 0.0][:3] for p in t[k] if len(p) in (2, 3)], nr, versatz) for k in ("punkte", "um") if t.get(k)}
        if t.get("schritt"):
            s, n = [*map(float, t["schritt"]), 0.0, 0.0, 0.0][:3], min(int(t.get("mal") or 1), 60) - 1
            if hin and land.eigen and self._auf(t) >= 0 and n > 0 and t.get("punkte"):  # eine Reihe von Masten am Hang: Jeder steht auf dem Boden
                p = [*map(float, t["punkte"][0]), 0.0][:3]
                a, e = land.hin([p, [v + w * n for v, w in zip(p, s)]], nr)
                aus["schritt"] = [(w - v) / n for v, w in zip(a, e)]
            else:
                aus["schritt"] = [mal(v, f) for v, f in zip(s, (je, hoch if hin else 1 / hoch, -land.kehrt * float(land.mass[2]) if hin else -land.kehrt / float(land.mass[2])))]
        aus |= {k: mal(t[k], flach if k == "dicke" and t.get("art") in ("platte", "vieleck") else je) for k in ("r", "r2", "innen", "dicke") if t.get(k)}
        return aus | ({"profil": [[p[0], mal(p[1], je)] if len(p) == 2 else p for p in t["profil"]]} if t.get("profil") else {})

    def hin(self, t: dict, wie: dict | None = None) -> dict:
        """Ein Körper mit eigenen Koordinaten im Massstab der Fläche: Alles steht dort, wo seine Zahlen es sagen. selbst: wie Claude es angab."""
        return {**t, **self._umgerechnet(t, True, wie), "selbst": {k: t[k] for k in MASSE if k in t}} if self.frei(t) else t

    def her(self, t: dict) -> dict:
        """Und zurück in Claudes Zahlen."""
        return {k: v for k, v in {**t, **self._umgerechnet(t, False)}.items() if k != "selbst"}

    def fertig(self, t: dict) -> dict:
        """Das Teil mit Koordinaten des Modells. eben: wie Claude es angab."""
        if self.land is None:
            return t
        if (nr := self.nummer.get(id(t))) is not None:
            return self.land.flaeche(nr, t)
        if self.frei(t) or "selbst" in t:
            t = self.hin(t)
            if t.get("art") not in ("linie", "pfeil") and len(p := _paare(t.get("punkte"), 3)):  # auch das will man sehen
                self.stellen.append([sum(q[k] for q in p) / len(p) for k in range(3)])
            return t
        t = self._mit_hoehe(t) or t
        nr, p = self._welche(t), self.land.drin(_paare(t.get("punkte"), 2))
        if not p:
            return t
        masse = {k: round(abs(float(t[k])) * float(self.land.mass[0]), self.land.stellen) for k in ("r", "r2") if t.get(k)}  # wie die Ebene, auf der es liegt
        if t["art"] in ("linie", "pfeil", "rohr", "bogen"):
            knoten = self.land.bergab(nr, p[0]) if len(p) == 1 else p
            if len(knoten) > 1:
                weg = self.land.weg(nr, knoten)
                self.wege.append(weg)
                return {**t, **masse, "eben": t["punkte"], "punkte": weg}
            # Diesen Weg gibt es nicht: Dort steht nur ein Punkt, alles andere bleibt, und Claude erfährt es
            self.hinweise.append(f"{t['art']} «{t.get('text') or 'ohne Namen'}»: Von [{t['punkte'][0][0]:g}, {t['punkte'][0][1]:g}] aus geht es nirgends hinunter, dort steht darum kein Weg. Er braucht einen anderen Anfang oder mehrere punkte.")
            return {"art": "punkt", "eben": t["punkte"], "punkte": self.land.ort(nr, p)}
        orte = self.land.ort(nr, p)
        r = masse.get("r", 0.0) if t["art"] in ("kugel", "kreis", "punkt") else 0.0
        self.stellen += [[x, y + 2 * r, z] for x, y, z in orte[:1]]  # sieht man es oben, sieht man es
        return {**t, **masse, "eben": t["punkte"], "punkte": [[x, round(y + r, self.land.stellen), z] for x, y, z in orte]}

    def darauf(self, t: dict, kasten) -> float:
        """So hoch liegt die Fläche unter einem Ding mit diesem Kasten: der tiefste Punkt unter seinem Grundriss, damit nichts in der Luft hängt."""
        (x0, _, z0), (x1, _, z1) = kasten
        stellen = self.land.drin([self.land.eben(x, z) for x, z in ((x0, z0), (x1, z0), (x0, z1), (x1, z1), ((x0 + x1) / 2, (z0 + z1) / 2))])
        return min(p[1] for p in self.land.ort(self._welche(t), stellen))

    def blick(self) -> list[float]:
        return self.land.blick(self.wege, self.stellen)
