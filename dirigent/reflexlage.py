"""Liegt ein Feld noch dort, wo der Reflex es gelernt hat? Sonst wo, und wie gross? Für jede Art Feld, ohne zu wissen, was darin ist.

Anlass (24.12.2026): Nach einem Neuladen lag das Spielfeld woanders, und der Reflex klickte 70 Sekunden daneben. Darum sieht er vor dem ersten Handgriff nach (reflexe.Lauf._finde_felder).

Gemerkt wird von jedem Feld nur sein Umriss: wo in ihm und rundherum Kanten sind, in höchstens 96 Kästchen auf der langen Seite und sechzehn Stufen, dazu zwei Profile der Kanten für das genaue Anlegen.
Daraus lässt sich kein Bild zurückgewinnen und kein Text lesen. Farben zählen nicht (hell oder dunkel ist dasselbe Feld), und was sich im Feld ändert, während er spielt, zählt bald nicht mehr (lerne).
"""
from __future__ import annotations

import base64

KAESTCHEN, PROFIL = 96, 600  # so fein ist der Umriss auf der langen Seite; so viele Werte hat ein Profil höchstens
RAND, RAND_PX = 0.12, 40  # so viel rundherum gehört dazu
STARK = 40  # ab hier ist eine Kante eine Kante
GLEICH, FREMD = 0.6, 0.4  # darüber ist es das Feld, darunter ist es das nicht; dazwischen entscheidet der erste Handgriff
VORSPRUNG = 0.06  # so viel besser muss die beste Stelle sein als die zweite, sonst rät er nicht
KAHL = 0.1  # so wenig Kante: Daran erkennt man nichts
MASSE = (1.0, 0.9, 1.1, 0.8, 1.25, 0.75, 1.33, 0.67, 1.5, 0.5, 2.0)  # anders gezoomt oder ein anders grosses Fenster


def _kante(bild):
    """Punkt für Punkt, wie stark es sich nach rechts und nach unten ändert. (waagrecht, senkrecht), je 0 bis STARK."""
    import numpy as np
    g = bild[:, :, 1].astype(np.int16)
    g += (bild[:, :, 0] >> 1).astype(np.int16) + (bild[:, :, 2] >> 1)
    g >>= 1
    rechts, runter = np.zeros_like(g), np.zeros_like(g)
    rechts[:, 1:] = np.minimum(np.abs(g[:, 1:] - g[:, :-1]), STARK)
    runter[1:] = np.minimum(np.abs(g[1:] - g[:-1]), STARK)
    return rechts, runter


def _summe(kante):
    """Aufsummiert: Daraus ist jedes Kästchen in jeder Grösse mit vier Blicken gelesen."""
    import numpy as np
    h, b = kante[0].shape
    aus = np.zeros((h + 1, b + 1), np.int64)
    np.cumsum(np.cumsum(kante[0] + kante[1], axis=0, dtype=np.int64), axis=1, out=aus[1:, 1:])
    return aus


def _kaestchen(summe, hoehe: int, breite: int):
    """Wie viel Kante in jedem Kästchen liegt, 0 bis 1. Eine einzelne feine Linie zählt fast so viel wie eine kräftige: Sonst erkennte er ein Raster an dem, was gerade darin liegt."""
    import numpy as np
    h, b = summe.shape[0] - 1, summe.shape[1] - 1
    ys, xs = (np.linspace(0, n, m + 1).round().astype(int) for n, m in ((h, hoehe), (b, breite)))
    ecken = summe[np.ix_(ys, xs)]
    voll = (ecken[1:, 1:] - ecken[:-1, 1:] - ecken[1:, :-1] + ecken[:-1, :-1]).astype(np.float32)
    seite = np.sqrt(np.maximum(np.outer(np.diff(ys), np.diff(xs)), 1)).astype(np.float32)
    return np.minimum(voll / (seite * STARK), 1.0)


def _profile(kante):
    """Wo senkrechte und wo waagrechte Kanten sind, auf den Pixel genau (bei grossen Feldern auf zwei)."""
    import numpy as np
    aus = []
    for p in (kante[0].mean(axis=0), kante[1].mean(axis=1)):
        s = -(-len(p) // PROFIL)
        aus.append(np.add.reduceat(p, np.arange(0, len(p), s)))
    return aus


def _packe(feld) -> str:
    import numpy as np
    n = np.clip((feld.reshape(-1) * 15).round(), 0, 15).astype(np.uint8)
    n = np.append(n, np.zeros(len(n) % 2, np.uint8))
    return base64.b64encode((n[::2] << 4 | n[1::2]).tobytes()).decode()


def _entpacke(text: str, h: int, b: int):
    import numpy as np
    roh = np.frombuffer(base64.b64decode(text), np.uint8)
    return (np.stack([roh >> 4, roh & 15], 1).reshape(-1)[:h * b].reshape(h, b) / 15).astype(np.float32)


def _acht(p) -> str:
    import numpy as np
    return base64.b64encode(np.clip(p / max(float(p.max()), 1e-6) * 255, 0, 255).astype(np.uint8).tobytes()).decode()


def _rahmen(ort, breite: int, hoehe: int) -> tuple[int, int, int, int]:
    """Das Feld mit dem, was rundherum steht, soweit es im Fenster liegt."""
    x, y, b, h = ort
    u, v = max(RAND * b, RAND_PX), max(RAND * h, RAND_PX)
    return max(0, round(x - u)), max(0, round(y - v)), min(breite, round(x + b + u)), min(hoehe, round(y + h + v))


def umriss(bild, ort: tuple[float, float, float, float]) -> dict | None:
    """ort: x, y, Breite, Höhe des Feldes in diesem Bild (das ganze Fenster). None: Hier gibt es nichts, woran man es erkennt."""
    import numpy as np
    l, o, r, u = _rahmen(ort, bild.shape[1], bild.shape[0])
    if r - l < 24 or u - o < 24:
        return None
    kante = _kante(bild[o:u, l:r])
    k = max((r - l) / KAESTCHEN, (u - o) / KAESTCHEN, 1.0)
    h, b = max(8, round((u - o) / k)), max(8, round((r - l) / k))
    kanten = _kaestchen(_summe(kante), h, b)
    px, py = _profile(kante)
    fest = np.ones_like(kanten)  # was im Feld liegt, ändert sich wohl; sein Rand und was rundherum steht, eher nicht
    dick = max(2, round(0.04 * max(h, b)))
    y0, y1, x0, x1 = (round(v / k) for v in (ort[1] - o, ort[1] - o + ort[3], ort[0] - l, ort[0] - l + ort[2]))
    fest[y0 + dick:max(y1 - dick, y0 + dick), x0 + dick:max(x1 - dick, x0 + dick)] = 0.25
    if _kahl(kanten, fest):
        return None
    return {"mass": [h, b], "rand": [round(ort[0] - l, 1), round(ort[1] - o, 1), r - l, u - o], "feld": [round(ort[2], 1), round(ort[3], 1)], "kanten": _packe(kanten), "fest": _packe(fest), "px": _acht(px), "py": _acht(py)}


def _kahl(kanten, fest) -> bool:
    """Steht in dem, was bleibt, genug, um es wiederzuerkennen?"""
    w = 0.05 + 0.95 * fest
    mitte = float((w * kanten).sum() / w.sum())
    return (float((w * (kanten - mitte) ** 2).sum()) / kanten.size) ** 0.5 < KAHL


def gueltig(u) -> bool:
    """Aus einer Datei: stimmt daran alles?"""
    try:
        h, b = u["mass"]
        return 8 <= h <= KAESTCHEN + 1 and 8 <= b <= KAESTCHEN + 1 and len(u["rand"]) == 4 and min(u["feld"]) > 0 and _entpacke(u["kanten"], h, b).shape == _entpacke(u["fest"], h, b).shape == (h, b) and all(0 < len(base64.b64decode(u[k])) <= PROFIL for k in ("px", "py"))
    except Exception:
        return False


def _ausschnitt(u: dict, ort) -> tuple[float, float, float, float]:
    """Wo sein Rahmen läge, wenn das Feld an diesem Ort wäre."""
    dx, dy, rb, rh = u["rand"]
    fx, fy = ort[2] / max(u["feld"][0], 1), ort[3] / max(u["feld"][1], 1)
    return ort[0] - dx * fx, ort[1] - dy * fy, rb * fx, rh * fy


def _aehnlich(t, i, w) -> float:
    import numpy as np
    n = w.sum()
    a, b = t - (w * t).sum() / n, i - (w * i).sum() / n
    teiler = float((w * a * a).sum() * (w * b * b).sum()) ** 0.5
    return float((w * a * b).sum()) / teiler if teiler > 1e-6 else 0.0


def _muster(u: dict):
    h, b = u["mass"]
    return _entpacke(u["kanten"], h, b), 0.05 + 0.95 * _entpacke(u["fest"], h, b)


def gleiche(u: dict, bild, ort) -> tuple[float, tuple[float, float]]:
    """(wie ähnlich, wie weit daneben in Pixeln): Liegt das Feld an diesem Ort, vielleicht ein kleines Stück verschoben?"""
    import numpy as np
    t, w = _muster(u)
    h, b = t.shape
    l, o, rb, rh = _ausschnitt(u, ort)
    kx, ky = rb / b, rh / h
    n = min(max(3, round(9 / min(kx, ky))), 5)  # so viele Kästchen rundherum: Ein kleines Feld ist schnell um mehr als seine eigenen verrutscht
    a = [round(l - n * kx), round(o - n * ky), round(l + rb + n * kx), round(o + rh + n * ky)]
    voll = [np.zeros((a[3] - a[1], a[2] - a[0]), np.int16) for _ in (0, 1)]
    x0, y0, x1, y1 = max(a[0], 0), max(a[1], 0), min(a[2], bild.shape[1]), min(a[3], bild.shape[0])
    if x1 - x0 < 16 or y1 - y0 < 16:
        return 0.0, (0.0, 0.0)
    for v, k in zip(voll, _kante(bild[y0:y1, x0:x1])):
        v[y0 - a[1]:y1 - a[1], x0 - a[0]:x1 - a[0]] = k
    i = _kaestchen(_summe(voll), h + 2 * n, b + 2 * n)
    beste, dx, dy = max((_aehnlich(t, i[n + y:n + y + h, n + x:n + x + b], w), x, y) for y in range(-n, n + 1) for x in range(-n, n + 1))
    fein = []
    for p, achse, k, um, lang in ((u["px"], voll[0].mean(axis=0), kx, dx, b), (u["py"], voll[1].mean(axis=1), ky, dy, h)):
        fein.append(_fein(np.frombuffer(base64.b64decode(p), np.uint8).astype(np.float32), achse, n * k, um * k, lang * k, k))
    return beste, (fein[0], fein[1])


def _fein(gemerkt, p, rand: float, grob: float, lang: float, k: float) -> float:
    """Auf den Pixel genau, entlang einer Achse, in der Nähe der groben Stelle."""
    import numpy as np
    kern = max(1, round(lang / len(gemerkt)))
    orte = np.linspace(0, lang, len(gemerkt), endpoint=False) + (kern - 1) / 2
    if kern > 1:
        p = np.convolve(p, np.ones(kern) / kern, "same")
    a = gemerkt - gemerkt.mean()
    beste = (-2.0, grob)
    for um in range(-round(1.5 * k) - 1, round(1.5 * k) + 2):
        b = np.interp(orte + rand + grob + um, np.arange(len(p)), p)
        b = b - b.mean()
        g = float((a * b).sum()) / (float((a * a).sum() * (b * b).sum()) ** 0.5 + 1e-6) - 0.0005 * abs(um)
        beste = max(beste, (g, grob + um))
    return float(beste[1])


def suche(u: dict, bild, masse=MASSE) -> tuple[float, tuple[float, float, float, float]] | None:
    """Das Feld irgendwo im Fenster, auch kleiner oder grösser. (wie ähnlich, x, y, Breite, Höhe), oder None: nirgends, oder an mehreren Stellen gleich gut. Dauert einige Zehntel, darum nur, wenn es am
    alten Ort nicht mehr liegt."""
    import numpy as np
    t, w = _muster(u)
    h, b = t.shape
    dx, dy, rb, rh = u["rand"]
    summe, funde = _summe(_kante(bild)), []
    for z in masse:
        kx, ky = rb * z / b, rh * z / h
        H, B = round(bild.shape[0] / ky), round(bild.shape[1] / kx)
        if H < h - 2 or B < b - 2 or H > 1500 or B > 1500:
            continue
        i = np.pad(_kaestchen(summe, H, B), 3)  # am Rand des Fensters fehlt ihm vielleicht ein Kästchen
        karte = _karte(t, i, w)
        y, x = np.unravel_index(int(karte.argmax()), karte.shape)
        bester = float(karte[y, x])
        rest = karte.copy()
        rest[max(0, y - h // 4 - 1):y + h // 4 + 2, max(0, x - b // 4 - 1):x + b // 4 + 2] = -1
        zweiter = float(rest.max()) if rest.size else -1.0
        funde.append((bester, zweiter, (x - 3) * kx + dx * z, (y - 3) * ky + dy * z, z))
        if bester > 0.85 and bester - zweiter > 2 * VORSPRUNG or bester > GLEICH and bester - zweiter > 5 * VORSPRUNG and rb * rh < 0.02 * bild.shape[0] * bild.shape[1]:  # ein kleines ist teurer zu suchen, und ein grosses sieht halb daneben noch ähnlich aus
            break
    if not funde:
        return None
    bester, zweiter, x, y, z = max(funde)
    if bester < GLEICH - 0.15 or bester - zweiter < VORSPRUNG:
        return None
    bb, hh = u["feld"]
    aus = []
    for f in (1.0,) if bester > 0.85 else (1.0, 0.94, 0.97, 1.03, 1.06):  # dazwischen liegende Grössen, um dieselbe Mitte
        ort = x + bb * z * (1 - f) / 2, y + hh * z * (1 - f) / 2, bb * z * f, hh * z * f
        g, (ax, ay) = gleiche(u, bild, ort)
        aus.append((g, (ort[0] + ax, ort[1] + ay, ort[2], ort[3])))
    g, ort = max(aus)
    return (g, tuple(float(v) for v in ort)) if g >= GLEICH else None


def _karte(t, i, w):
    """Für jede Lage die Ähnlichkeit, wie _aehnlich, in einem Zug."""
    import numpy as np
    H, B = i.shape
    h, b = t.shape
    form = [1 << (n - 1).bit_length() for n in (H, B)]
    n = float(w.sum())
    a = t - float((w * t).sum()) / n
    fi, fq = np.fft.rfft2(i, form), np.fft.rfft2(i * i, form)

    def mal(f, kern):
        return np.fft.irfft2(f * np.conj(np.fft.rfft2(kern, form)), form)[:H - h + 1, :B - b + 1]
    oben, si, sq = mal(fi, w * a), mal(fi, w), mal(fq, w)
    unten = np.sqrt(np.maximum(sq - si * si / n, 1e-6) * float((w * a * a).sum()))
    return np.where(unten > 0.05 * n ** 0.5, oben / np.maximum(unten, 1e-6), 0.0)


def lerne(u: dict, bild, ort) -> dict | None:
    """Derselbe Umriss nach einem Lauf, der ging: Was jetzt anders aussieht, gehört zum Spiel und nicht zum Feld. None: Bleibt nichts übrig, woran man es erkennt, prüft er es lieber gar nicht."""
    import numpy as np
    neu = umriss(bild, ort)
    if neu is None or neu["mass"] != u["mass"]:
        return u
    h, b = u["mass"]
    alt, jetzt, fest = _entpacke(u["kanten"], h, b), _entpacke(neu["kanten"], h, b), _entpacke(u["fest"], h, b)
    fest = np.where(np.abs(alt - jetzt) > 0.2, 0.0, fest)
    return None if _kahl(alt, fest) else u | {"fest": _packe(fest)}
