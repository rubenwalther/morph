"""Wohin auf dem Bildschirm? Ordnet Tafel-Formen (matrix, formel, kasten, graph ...), bevor die Bühne sie zeichnet.

Claude nennt ein Feld oder lässt es weg. Hier wird daraus ein Platz, an dem es wirklich gut aussieht:
  gross genug     zu kleine Felder wachsen, bis die Schrift lesbar ist
  nichts darüber  Felder schieben sich auseinander; neue Notizen weichen denen aus, die schon stehen
  auf dem Schirm  nie über den Rand und nicht unter die Taskleiste; was zu gross ist, wird als Ganzes kleiner
  wo es leer ist  ohne Feld sucht er im letzten Bildschirmfoto die ruhigste Stelle, am liebsten rechts der Mitte
Sagt der Nutzer, wohin ("Tafel unten rechts"), gilt das vor allem anderen. Steht eine Tafel, schreibt er auf ihr weiter, solange Platz ist. Pfeile bleiben an ihren Kästen. Alles in Bildpixeln, reine Logik.
"""
from __future__ import annotations

import io
from functools import lru_cache

import numpy as np

from .tafel import INHALT, bereite

RAND, UNTEN, LUFT, POLSTER = 14, 60, 12, 18  # Bildschirmrand, Taskleiste, Abstand zwischen Feldern, Rand der dunklen Platte
ABSTAND = 16  # zwischen zwei Tafeln
KOPF = 72  # Titelzeile einer Tafel
RASTER = 24  # so fein sucht er nach Platz


# Wohin die Tafel soll: Anteil der Breite und der Höhe. Eine Ecke heisst auch: höchstens rund ein Viertel des Bildschirms
ORTE = {"oben links": (0, 0), "oben": (0.5, 0), "oben rechts": (1, 0), "links": (0, 0.5), "mitte": (0.5, 0.5), "rechts": (1, 0.5),
        "unten links": (0, 1), "unten": (0.5, 1), "unten rechts": (1, 1)}


def gebiet(wo: str, schirm) -> list[float]:
    a, c = ORTE[wo]
    l, o, r, u = schirm
    b, h = (r - l) * (1 if a == 0.5 else 0.5), (u - o) * (1 if c == 0.5 else 0.58)
    return [l + a * (r - l - b), o + c * (u - o - h), l + a * (r - l - b) + b, o + c * (u - o - h) + h]


def umzug(rahmen, wo: str, breite: int, hoehe: int, fuss: int = 0, mal: float = 1.0, kleinst: float = 0.4) -> tuple[float, float, float]:
    """Wie eine stehende Tafel (Rahmen in Bildpixeln) dorthin kommt: (Faktor, dx, dy), neu = Faktor * alt + d. Ohne `wo` bleibt ihre Mitte."""
    schirm = [RAND, RAND, breite - RAND, hoehe - UNTEN - fuss]
    b, h = max(rahmen[2] - rahmen[0], 1), max(rahmen[3] - rahmen[1], 1)
    ziel = gebiet(wo, schirm) if wo else schirm
    s = min(mal, (ziel[2] - ziel[0]) / b, (ziel[3] - ziel[1]) / h)
    if s < kleinst:  # im Viertel wäre es nicht mehr lesbar: dann darf sie grösser sein, bleibt aber in ihrer Ecke
        s = min(kleinst, (schirm[2] - schirm[0]) / b, (schirm[3] - schirm[1]) / h)
    a, c = ORTE[wo] if wo else (0.5, 0.5)
    x, y = (schirm[0] + a * (schirm[2] - schirm[0] - b * s), schirm[1] + c * (schirm[3] - schirm[1] - h * s)) if wo else \
        ((rahmen[0] + rahmen[2] - b * s) / 2, (rahmen[1] + rahmen[3] - h * s) / 2)
    x, y = min(max(x, schirm[0]), max(schirm[2] - b * s, schirm[0])), min(max(y, schirm[1]), max(schirm[3] - h * s, schirm[1]))
    return s, x - s * rahmen[0], y - s * rahmen[1]


def wunsch(f: dict) -> tuple[float, float]:
    """Wie gross die Form gern wäre (tafel.bereite misst sie)."""
    b, h, gr = f.get("mass") or bereite(f)["mass"]
    return b * gr, h * gr


def _feld(f: dict) -> list[float] | None:
    if any(k not in f for k in ("x", "y", "x2", "y2")):
        return None
    return [min(f["x"], f["x2"]), min(f["y"], f["y2"]), max(f["x"], f["x2"]), max(f["y"], f["y2"])]


def _setze(f: dict, r) -> None:
    f["x"], f["y"], f["x2"], f["y2"] = (round(v) for v in r)


def _um(rs) -> list[float]:
    rs = list(rs)
    return [min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs)]


def _dicker(r, p) -> list[float]:
    return [r[0] - p, r[1] - p, r[2] + p, r[3] + p]


def _trifft(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _drin(innen, aussen) -> bool:
    x, y = (innen[0] + innen[2]) / 2, (innen[1] + innen[3]) / 2
    return aussen[0] <= x <= aussen[2] and aussen[1] <= y <= aussen[3]


@lru_cache(maxsize=1)
def unruhe(jpeg: bytes | None, breite: int, hoehe: int):
    """Integralbild der Kanten im Bildschirmfoto (Achtel-Auflösung): wie viel an einer Stelle steht. None, wenn das Bild fehlt."""
    try:
        from PIL import Image
        bild = Image.open(io.BytesIO(jpeg)).convert("L").resize((max(breite // 4, 8), max(hoehe // 4, 8)))
        a = np.asarray(bild, dtype=np.float32)
        kanten = np.abs(np.diff(a, axis=0, append=a[-1:])) + np.abs(np.diff(a, axis=1, append=a[:, -1:]))
        h, b = (kanten.shape[0] // 2) * 2, (kanten.shape[1] // 2) * 2
        k = np.minimum(kanten[:h, :b].reshape(h // 2, 2, b // 2, 2).mean(axis=(1, 3)) / 40, 1)
        return np.pad(k.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    except Exception:  # nur zum Aussuchen: ohne Bild entscheidet die Lage allein
        return None


def suche(b: float, h: float, grenzen, belegt, ziel, karte=None, treu: float = 1.0):
    """Linke obere Ecke für ein Feld b x h: frei von `belegt`, ruhig im Bild, nah an `ziel` (Mitte). `treu`: wie sehr die Nähe
    zählt. None, wenn nirgends Platz ist, ohne etwas zu verdecken."""
    x0, y0, x1, y1 = grenzen
    if x1 - x0 < b - 0.5 or y1 - y0 < h - 0.5:
        return None
    xs = np.unique(np.append(np.arange(x0, x1 - b + 0.5, RASTER), [max(x1 - b, x0), np.clip(ziel[0] - b / 2, x0, max(x1 - b, x0))]))
    ys = np.unique(np.append(np.arange(y0, y1 - h + 0.5, RASTER), [max(y1 - h, y0), np.clip(ziel[1] - h / 2, y0, max(y1 - h, y0))]))
    X, Y = np.meshgrid(xs, ys)
    frei = np.ones(X.shape, bool)
    for r in belegt:
        frei &= ~((X < r[2]) & (X + b > r[0]) & (Y < r[3]) & (Y + h > r[1]))
    if not frei.any():
        return None
    kosten = treu * np.hypot(X + b / 2 - ziel[0], Y + h / 2 - ziel[1]) / max(x1 - x0, y1 - y0)
    if karte is not None:
        n, m = karte.shape[0] - 1, karte.shape[1] - 1
        l, r = np.clip((X / 8).astype(int), 0, m), np.clip(((X + b) / 8).astype(int), 0, m)
        o, u = np.clip((Y / 8).astype(int), 0, n), np.clip(((Y + h) / 8).astype(int), 0, n)
        kosten = kosten + 6 * (karte[u, r] - karte[o, r] - karte[u, l] + karte[o, l]) / np.maximum((r - l) * (u - o), 1)
    i = np.unravel_index(np.argmin(np.where(frei, kosten, np.inf)), X.shape)
    return float(X[i]), float(Y[i])


def _reihe(formen, breite: float, gross: float = 1.0) -> None:
    """Formen ohne Feld wie Text setzen: nebeneinander, bei Bedarf in die nächste Zeile, jede Zeile auf ihrer Mitte."""
    zeilen, x = [[]], 0.0
    for f in formen:
        b, h = (v * gross for v in wunsch(f))
        if zeilen[-1] and x + b > breite:
            zeilen.append([])
            x = 0.0
        zeilen[-1].append((f, x, b, h))
        x += b + LUFT + 6
    y, ganz = 0.0, max(z[-1][1] + z[-1][2] for z in zeilen)
    for z in zeilen:
        hoch, rand = max(h for *_, h in z), (ganz - z[-1][1] - z[-1][2]) / 2  # jede Zeile in der Mitte
        for f, x, b, h in z:
            _setze(f, (rand + x, y + (hoch - h) / 2, rand + x + b, y + (hoch + h) / 2))
        y += hoch + LUFT + 6


class Fluss:
    """Eine Tafel, an der Claude noch schreibt (mitzeichnen.py). Was steht, bleibt genau, wo es steht: Das Nächste kommt daneben oder in die nächste
    Zeile, und die Tafel wächst nach rechts und unten mit, höchstens bis `feld`."""

    def __init__(self, feld, titel: str = "", gross: float = 1.0, fest: bool = False):
        self.feld, self.gross = list(feld), gross
        self.x, self.y, self.hoch = feld[0] + 28, feld[1] + (KOPF if titel else 26), 0.0
        breit = min(feld[0] + max(240, len(titel) * 15 + 150 if titel else 0), feld[2])
        self.tafel = list(feld) if fest else [feld[0], feld[1], breit, self.y + 26]

    def lege(self, formen: list[dict]) -> list[dict] | None:
        """Dieselben Formen mit ihrem Platz; None, wenn sie nicht mehr lesbar dazupassen (dann ist nichts geändert)."""
        vorher, aus = (self.x, self.y, self.hoch, self.tafel), []
        for f in formen:
            b, h = (v * self.gross for v in wunsch(f))
            m = min(1.0, (self.feld[2] - self.feld[0] - 56) / b)
            b, h = b * m, h * m
            if self.x > self.feld[0] + 28 and self.x + b > self.feld[2] - 28:
                self.x, self.y, self.hoch = self.feld[0] + 28, self.y + self.hoch + LUFT + POLSTER, 0.0
            if m < 0.6 or self.y + h > self.feld[3] - 26:
                self.x, self.y, self.hoch, self.tafel = vorher
                return None
            aus.append(dict(f))
            oben = self.y + max(self.hoch - h, 0) / 2
            _setze(aus[-1], (self.x, oben, self.x + b, oben + h))
            self.x, self.hoch = self.x + b + LUFT + POLSTER, max(self.hoch, h)
            self.tafel = [*self.tafel[:2], round(max(self.tafel[2], self.x - LUFT - POLSTER + 28)), round(max(self.tafel[3], self.y + self.hoch + 26))]
        return aus


def _auseinander(formen) -> None:
    for _ in range(40):
        ruhig = True
        for i, f in enumerate(formen):
            for g in formen[i + 1:]:
                a, b = _feld(f), _feld(g)
                dx = min(a[2], b[2]) - max(a[0], b[0]) + LUFT / 2
                dy = min(a[3], b[3]) - max(a[1], b[1]) + LUFT / 2
                if dx <= 0.5 or dy <= 0.5 or not _trifft(a, b):
                    continue
                ruhig = False
                if dx <= dy:
                    s = dx / 2 * (1 if a[0] + a[2] <= b[0] + b[2] else -1)
                    _setze(f, (a[0] - s, a[1], a[2] - s, a[3])), _setze(g, (b[0] + s, b[1], b[2] + s, b[3]))
                else:
                    s = dy / 2 * (1 if a[1] + a[3] <= b[1] + b[3] else -1)
                    _setze(f, (a[0], a[1] - s, a[2], a[3] - s)), _setze(g, (b[0], b[1] + s, b[2], b[3] + s))
        if ruhig:
            return


def _gruppen(formen) -> list[list[dict]]:
    """Was nah beieinander liegt, bleibt zusammen (dieselbe Platte auf der Bühne)."""
    gruppen = [[f] for f in formen]
    i = 0
    while i < len(gruppen):
        for j in range(i + 1, len(gruppen)):
            if _trifft(_dicker(_um(map(_feld, gruppen[i])), POLSTER + 40), _dicker(_um(map(_feld, gruppen[j])), POLSTER)):
                gruppen[i] += gruppen.pop(j)
                i = -1
                break
        i += 1
    return gruppen


def textfeld(f: dict) -> list[float]:
    return [f["x"], f["y"], f["x"] + len(f.get("text", "")) * 8.2 + 26, f["y"] + 30]


def belegtes(formen) -> tuple[list, list]:
    """(Felder, die frei bleiben müssen; stehende Tafeln) aus früheren Zeichnungen."""
    tafeln = [_feld(f) for f in formen if f["form"] == "tafel" and _feld(f)]
    felder = [_dicker(_feld(f), POLSTER + ABSTAND) for f in formen if f["form"] in INHALT and _feld(f)]
    return felder + [textfeld(f) for f in formen if f["form"] == "text" and f.get("text")], tafeln


def ordne(formen: list[dict], breite: int, hoehe: int, frueher=(), jpeg: bytes | None = None, fuss: int = 0, gross: float = 1.0, wo: str = "", mal: float = 1.0) -> list[dict]:
    """Gibt dieselben Formen mit gut gewählten Feldern zurück (Bildpixel). `fuss`: so viel bleibt unten zusätzlich frei (für den
    gesprochenen Satz unter der Tafel), `gross`: Formen ohne Feld um so viel grösser als sonst. `wo` (ORTE) und
    `mal`: wohin und wie gross der Nutzer die Tafel will."""
    formen = [dict(f) for f in formen]
    for f in formen:  # weit daneben heisst nur "dort am Rand": sonst rechnet die Suche mit riesigen Flächen
        f.update({k: min(max(f[k], -g), 2 * g) for k, g in (("x", breite), ("y", hoehe), ("x2", breite), ("y2", hoehe)) if k in f})
    inhalt = [f for f in formen if f["form"] in INHALT]
    tafel = next((f for f in formen if f["form"] == "tafel"), None)
    schirm = [RAND, RAND, breite - RAND, hoehe - UNTEN - fuss]
    belegt, stehend = belegtes(frueher)
    if inhalt or tafel:
        karte = unruhe(jpeg, breite, hoehe) if jpeg else None
        # Pfeile merken sich, an welchem Feld sie hängen: Rückt der Kasten, kommt die Spitze mit
        ohne = [f for f in inhalt if _feld(f) is None]
        vorher = [(f, _feld(f)) for f in inhalt if _feld(f)]
        haken = []
        for p in (f for f in formen if f["form"] in ("pfeil", "linie", "unterstrich", "kreis", "rahmen", "text") and "x" in f):
            for kx, ky in (("x", "y"), ("x2", "y2")):
                if kx in p and ky in p and (nah := [(f, r) for f, r in vorher if _drin([p[kx], p[ky]] * 2, _dicker(r, 34))]):
                    f, r = min(nah, key=lambda q: abs((q[1][0] + q[1][2]) / 2 - p[kx]) + abs((q[1][1] + q[1][3]) / 2 - p[ky]))
                    haken.append((p, kx, ky, f, r))
        for f, r in vorher:  # zu klein zum Lesen: um die Mitte wachsen
            b, h = wunsch(f)
            b, h = max(r[2] - r[0], b * 0.58), max(r[3] - r[1], h * 0.58)
            mx, my = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            _setze(f, (mx - b / 2, my - h / 2, mx + b / 2, my + h / 2))
        _auseinander([f for f, _ in vorher])
        if ohne:
            _reihe(ohne, max(breite * (0.55 if gross == 1 else 0.6), 640), gross)
        bloecke = _gruppen([f for f, _ in vorher]) + ([ohne] if ohne else [])
        if tafel is not None:  # eine Tafel fasst alles zusammen, was auf ihr liegt
            alt = _feld(tafel)
            auf = [b for b in bloecke if b is ohne or alt is None or any(_drin(_feld(f), alt) for f in b)]
            if alt and ohne and len(auf) > 1:  # was kein Feld hat, kommt unter das, was schon eines hat
                oben = _um(_feld(f) for b in auf if b is not ohne for f in b)
                for f in ohne:
                    r = _feld(f)
                    _setze(f, (r[0] + oben[0], r[1] + oben[3] + 30, r[2] + oben[0], r[3] + oben[3] + 30))
            elif alt and ohne:
                for f in ohne:
                    r = _feld(f)
                    _setze(f, (r[0] + alt[0] + 24, r[1] + alt[1] + KOPF + 6, r[2] + alt[0] + 24, r[3] + alt[1] + KOPF + 6))
            innen = _um(_feld(f) for b in auf for f in b) if auf else None
            kopf = KOPF if tafel.get("text") else 22
            r = [innen[0] - 28, innen[1] - kopf, innen[2] + 28, innen[3] + 26] if innen else alt and _um([alt, [alt[0], alt[1], alt[0] + 240, alt[1] + 150]]) or [0, 0, breite * 0.5, hoehe * 0.6]
            _setze(tafel, _um([r, alt]) if alt else r)
            bloecke = [b for b in bloecke if b not in auf] + [[tafel] + [f for b in auf for f in b]]
        for block in bloecke:
            frei_waehlen = not any(f is g for f in block for g, _ in vorher) and not (tafel in block and alt)
            wohin = wo if wo in ORTE and (frei_waehlen or tafel in block) else ""
            frei_waehlen, skala = frei_waehlen or bool(wohin), mal if frei_waehlen or tafel in block else 1.0
            polster = 0 if tafel is not None and tafel in block else POLSTER
            r = _dicker(_um(map(_feld, block)), polster)
            auf_tafel = [t for t in stehend if frei_waehlen or _drin(r, t)] if tafel not in block else []
            hindernis = belegt + [t for t in stehend if t not in auf_tafel]
            ort = None
            for grenzen, sperren in [(_dicker(t, -10), belegt) for t in auf_tafel] + ([(gebiet(wohin, schirm), hindernis + auf_tafel)] if wohin else []) + [(schirm, hindernis + auf_tafel), (schirm, belegt), (schirm, [])]:
                b, h = max(r[2] - r[0], 1), max(r[3] - r[1], 1)
                m = min(skala, (grenzen[2] - grenzen[0]) / b, (grenzen[3] - grenzen[1]) / h)
                if m < 0.6 * min(skala, 1) and grenzen is not schirm:
                    continue
                ziel = ((breite * 0.66, hoehe * 0.44) if grenzen is schirm else (grenzen[0] + b / 2, grenzen[1] + KOPF + h / 2)) if frei_waehlen \
                    else ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
                if wohin and grenzen not in [_dicker(t, -10) for t in auf_tafel]:
                    ziel = tuple(schirm[i] + ORTE[wohin][i] * (schirm[i + 2] - schirm[i] - q) + q / 2 for i, q in ((0, b * m), (1, h * m)))
                ort = suche(b * m, h * m, grenzen, sperren, ziel, karte if frei_waehlen and not wohin and grenzen is schirm else None, 0.9 if frei_waehlen else 1.0)
                if ort is not None:
                    break
            for f in block:
                q = _feld(f)
                _setze(f, (ort[0] + (q[0] - r[0]) * m, ort[1] + (q[1] - r[1]) * m, ort[0] + (q[2] - r[0]) * m, ort[1] + (q[3] - r[1]) * m))
            belegt = belegt + ([_feld(tafel)] if tafel is not None and tafel in block else [_dicker(_feld(f), POLSTER + ABSTAND) for f in block])
        for p, kx, ky, f, r in haken:
            n = _feld(f)
            for k, i in ((kx, 0), (ky, 1)):
                a, z = r[i], r[i + 2]
                # innen verhältnisgleich, aussen mit demselben Abstand zum Rand
                p[k] = round(n[i] + (p[k] - a) if p[k] < a else n[i + 2] + (p[k] - z) if p[k] > z else n[i] + (p[k] - a) / max(z - a, 1) * (n[i + 2] - n[i]))
    if tafel is None:  # einzelne Schilder: nicht übereinander und nicht über den Rand
        for f in (f for f in formen if f["form"] == "text" and f.get("text") and "x" in f and "y" in f):
            r = textfeld(f)
            if any(_trifft(r, q) for q in belegt) or r[2] > schirm[2] or r[3] > schirm[3] or r[0] < 0 or r[1] < 0:
                ort = suche(r[2] - r[0], r[3] - r[1], schirm, belegt, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))
                if ort is not None:
                    f["x"], f["y"] = round(ort[0]), round(ort[1])
            belegt = belegt + [textfeld(f)]
    return formen
