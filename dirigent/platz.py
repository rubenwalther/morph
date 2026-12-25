"""Wohin auf dem Bildschirm? Ordnet Tafel-Formen (matrix, formel, kasten, graph ...), bevor die Bühne sie zeichnet.

Eine Tafel hat eine von wenigen festen Grössen (GROESSEN) und jede Grösse ihren Platz: Notizen am rechten Rand, Zeichnungen, Erklärungen und 3D-Modelle in der Mitte. So kommt
dieselbe Art Tafel immer gleich gross an denselben Ort; der Inhalt wird so gross geschrieben, wie er hineinpasst. Davon rückt sie nur ab, wenn
  sie etwas verdeckte  worauf die Zeichnung im Programm darunter zeigt, bleibt frei. Dann steht sie daneben, und reicht der Platz nicht, eine Nummer kleiner
  dort schon eine ist  die nächste kommt daneben
  der Nutzer es sagt   "Tafel unten rechts", "Tafel kleiner"
Nennt Claude selbst ein Feld, gilt das: Zu kleine wachsen, bis die Schrift lesbar ist, und schieben sich auseinander. Steht eine Tafel, schreibt er auf ihr weiter, solange Platz ist.
Pfeile bleiben an ihren Kästen. Alles in Bildpixeln, reine Logik.
"""
from __future__ import annotations

from itertools import chain

import numpy as np

from .tafel import INHALT, bereite

RAND, UNTEN, LUFT, POLSTER = 14, 60, 12, 18  # Bildschirmrand, Taskleiste, Abstand zwischen Feldern, Rand der dunklen Platte
ABSTAND = 16  # zwischen zwei Tafeln
KOPF, SEITE, OBEN, SOHLE = 72, 28, 26, 26  # Titelzeile einer Tafel, ihr Rand links und rechts, oben ohne Titel, unten
RASTER = 24  # so fein sucht er nach Platz

# Breite und Höhe je Tafel, als Anteil der Höhe, die der Bildschirm für sie hat (nutzhoehe): So sieht sie auf jedem Bildschirm gleich aus. "ganz" füllt ihn
GROESSEN = {"streifen": (0.435, 0.2), "notiz": (0.435, 0.36), "spalte": (0.435, 0.8), "mittel": (0.84, 0.58), "gross": (1.19, 0.89), "ganz": (99, 99)}
LEITER = ("streifen", "notiz", "mittel", "gross", "ganz")  # "Grösser" und "Kleiner" gehen hier eine Stufe weiter
AM_RAND = ("streifen", "notiz", "spalte")
KURZ = frozenset({"liste", "kasten", "formel", "matrix", "code", "feld"})  # eines davon allein ist eine Notiz am Rand; alles andere ist eine Zeichnung
MASS = 893  # so viel Höhe hat Full HD: Dort ist die Schrift genau so gross, wie tafel.bereite sie wünscht
GUT, KNAPP = 0.95, 0.6  # ab hier ist die Schrift gross genug, und so klein darf sie werden, wenn die Tafel ausweichen muss
SCHRIFT = (1.6, 1.45, 1.3, 1.2, 1.1, 1.0, 0.92, 0.84, 0.76, 0.68, 0.62, 0.56, 0.5, 0.44, 0.38, 0.32, 0.26)


# Wohin die Tafel soll: Anteil der Breite und der Höhe. Eine Ecke heisst auch: höchstens rund ein Viertel des Bildschirms
ORTE = {"oben links": (0, 0), "oben": (0.5, 0), "oben rechts": (1, 0), "links": (0, 0.5), "mitte": (0.5, 0.5), "rechts": (1, 0.5),
        "unten links": (0, 1), "unten": (0.5, 1), "unten rechts": (1, 1)}


def gebiet(wo: str, schirm) -> list[float]:
    a, c = ORTE[wo]
    l, o, r, u = schirm
    b, h = (r - l) * (1 if a == 0.5 else 0.5), (u - o) * (1 if c == 0.5 else 0.58)
    return [l + a * (r - l - b), o + c * (u - o - h), l + a * (r - l - b) + b, o + c * (u - o - h) + h]


def nutzhoehe(hoehe: int, fuss: int) -> float:
    return max(hoehe - RAND - UNTEN - fuss, 100)


def tafelmass(groesse: str, breite: int, hoehe: int, fuss: int) -> tuple[float, float]:
    b, h = GROESSEN[groesse]
    u = nutzhoehe(hoehe, fuss)
    return min(b * u, breite - 2 * RAND), min(h * u, hoehe - RAND - UNTEN)


def grenzen_fuer(groesse: str, breite: int, hoehe: int, fuss: int) -> list[float]:
    """Darin steht sie. Unter den grossen bleibt Platz für den gesprochenen Satz."""
    return [RAND, RAND, breite - RAND, hoehe - UNTEN - (0 if groesse in AM_RAND or groesse == "ganz" else fuss)]


def stammplatz(groesse: str, breite: int, hoehe: int) -> tuple[float, float]:
    """Die Mitte ihres Platzes: am rechten Rand oder mitten auf dem Bildschirm (über der Taskleiste)."""
    return (breite if groesse in AM_RAND else breite / 2), (hoehe - UNTEN) / 2


def riesig(hoch: float, hoehe: int, fuss: int) -> float:
    """So gross wird die Schrift auf einer so hohen Tafel höchstens, wenn der Nutzer sie grösser haben will: auf jeder Stufe noch etwas mehr, aber nie drei Wörter über den halben Bildschirm."""
    return (1.2 + 2.2 * hoch / (hoehe - RAND - UNTEN)) * nutzhoehe(hoehe, fuss) / MASS


def innen(t: dict) -> list[float]:
    """Wo auf der Tafel der Inhalt steht: unter dem Titel, mit Rand. kopf: So hoch ist ihre Titelzeile, der Rand geht mit."""
    l, o, r, u = _feld(t)
    q = t.get("rand", t.get("kopf", KOPF) / KOPF)
    return [l + SEITE * q, o + (t.get("kopf", KOPF * q) if t.get("text") else OBEN * q), r - SEITE * q, u - SOHLE * q]


def kopf_mit(t: dict, s: float) -> dict:
    """Titelzeile und Rand dieser Tafel, wenn sie als Ganzes s-mal so gross wird."""
    return {"kopf": t.get("kopf", KOPF) * s, **({"rand": t["rand"] * s} if "rand" in t else {}), **({"gr": t["gr"] * s, "titelfeld": [v * s for v in t["titelfeld"]]} if "titelfeld" in t else {})}


def abbildung(alt: dict, neu, inhalt=None, schrift: float = 99.0, fuss: float = 0.0) -> tuple[dict, tuple[float, float, float], tuple[float, float, float]]:
    """Dieselbe Tafel im Feld `neu`: (Tafel, u für den Inhalt, u für den Titel), je neu = Faktor * alt + d. Der Inhalt (sonst alles, was darauf Platz hat) wächst mit, so
    weit er kann, und steht in der Mitte; der Titel bleibt oben links. schrift: grösser wird sie nicht; fuss: so viel bleibt auf der Tafel unten frei."""
    r = _feld(alt)
    q = min(max(min((neu[2] - neu[0]) / max(r[2] - r[0], 1), (neu[3] - neu[1]) / max(r[3] - r[1], 1)), 0.4), 2.2)
    t = {**alt, **kopf_mit(alt, q)}
    _setze(t, neu)
    i, w = inhalt or innen(alt), innen(t)
    w[3] -= fuss
    s = min((w[2] - w[0]) / max(i[2] - i[0], 1), (w[3] - w[1]) / max(i[3] - i[1], 1), schrift / alt.get("gross", 1.0))
    if "gross" in t:
        t["gross"] *= s
    return t, (s, (w[0] + w[2] - s * (i[0] + i[2])) / 2, (w[1] + w[3] - s * (i[1] + i[3])) / 2), (q, neu[0] - q * r[0], neu[1] - q * r[1])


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


def _gesetzt(formen) -> None:
    """Hier hat platz.py die Schriftgrösse gewählt: Die Bühne schreibt genau so gross, ihre eigene Obergrenze gilt nur für Felder, die Claude nannte."""
    for f in formen:
        f["frei"] = True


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


def suche(b: float, h: float, grenzen, belegt, ziel, reihen=((), ())):
    """Linke obere Ecke für ein Feld b x h: frei von `belegt`, so nah an `ziel` (Mitte) wie möglich. None, wenn nirgends Platz ist, ohne etwas zu verdecken. reihen: linke und obere
    Kanten, mit denen es bündig stehen könnte."""
    x0, y0, x1, y1 = grenzen
    if x1 - x0 < b - 0.5 or y1 - y0 < h - 0.5:
        return None
    xs = np.unique(np.append(np.arange(x0, x1 - b + 0.5, RASTER), [max(x1 - b, x0), np.clip(ziel[0] - b / 2, x0, max(x1 - b, x0))]))
    ys = np.unique(np.append(np.arange(y0, y1 - h + 0.5, RASTER), [max(y1 - h, y0), np.clip(ziel[1] - h / 2, y0, max(y1 - h, y0))]))
    xs, ys = np.unique([*xs, *(x for x in reihen[0] if x0 <= x <= x1 - b)]), np.unique([*ys, *(y for y in reihen[1] if y0 <= y <= y1 - h)])
    X, Y = np.meshgrid(xs, ys)
    frei = np.ones(X.shape, bool)
    for r in belegt:
        frei &= ~((X < r[2]) & (X + b > r[0]) & (Y < r[3]) & (Y + h > r[1]))
    if not frei.any():
        return None
    kosten = np.hypot(X + b / 2 - ziel[0], Y + h / 2 - ziel[1])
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
        x += b + (LUFT + 6) * gross
    y, ganz = 0.0, max(z[-1][1] + z[-1][2] for z in zeilen)
    for z in zeilen:
        hoch, rand = max(h for *_, h in z), (ganz - z[-1][1] - z[-1][2]) / 2  # jede Zeile in der Mitte
        for f, x, b, h in z:
            _setze(f, (rand + x, y + (hoch - h) / 2, rand + x + b, y + (hoch + h) / 2))
        y += hoch + (LUFT + 6) * gross


def _hinein(formen, tafel: dict, mass: float) -> float:
    """Setzt die Formen so gross wie möglich mitten auf die Tafel. Gibt die Schriftgrösse, 0: Sie passen auch klein nicht. mass: So gross ist die Schrift sonst."""
    l, o, r, u = innen(tafel)
    for m in SCHRIFT:
        _reihe(formen, r - l + 0.5, m * mass)
        q = _um(map(_feld, formen))
        if q[2] - q[0] <= r - l + 1 and q[3] - q[1] <= u - o + 1:
            dx, dy = (l + r - q[0] - q[2]) / 2, (o + u - q[1] - q[3]) / 2
            for f in formen:
                _setze(f, (f["x"] + dx, f["y"] + dy, f["x2"] + dx, f["y2"] + dy))
            _gesetzt(formen)
            return m * mass
    return 0.0


def arten(formen, art: str = "") -> tuple[str, ...]:
    """Welche Grössen für diesen Inhalt in Frage kommen, die kleinste zuerst. art: Eine Erklärung ("gross") ist immer gross, auch wenn ihr erster Schritt kurz ist."""
    if art or any(f["form"] == "modell" for f in formen):
        return (art or "gross",)
    return ("streifen", "notiz", "spalte", "mittel", "gross") if len(formen) == 1 and formen[0]["form"] in KURZ else ("mittel", "gross")


def stufe(groesse: str, um: int) -> str:
    return LEITER[min(max(LEITER.index("notiz" if groesse == "spalte" else groesse) + um, 0), len(LEITER) - 1)]


def eingeteilt(tafel: dict, feld, e, mass: float, jetzt: int = -1, wahl=None) -> tuple[dict, list[dict]]:
    """Die Tafel in diesem Feld und ihre Formen darauf, geordnet nach dem Platz, den sie dort haben (einteilung.py). wahl: (Plan, Faktor), sonst der beste."""
    from .einteilung import RAND_O, UNTER_TITEL
    w, h = (feld[2] - feld[0]) / mass, (feld[3] - feld[1]) / mass
    zuerst = tafel.get("zuerst") or w * h
    nr, p = wahl or e.bester(w, h, jetzt, zuerst)
    titel, formen = e.lege(w, h, nr, p, zuerst)
    t = {k: v for k, v in tafel.items() if k not in ("titelzeilen", "titelfeld", "gr")} | titel | {"gross": p * mass, "zuerst": zuerst, "rand": mass, "kopf": KOPF * mass, "klein": min([f.get("ruhig", 1.0) for f in formen] or [1.0])}
    if "titelfeld" in t:
        t |= {"gr": t["gr"] * mass, "titelfeld": [v * mass for v in t["titelfeld"]], "kopf": (RAND_O + t["titelfeld"][3] + UNTER_TITEL) * mass}
    _setze(t, feld)
    for f in formen:
        _setze(f, (feld[0] + f["x"] * mass, feld[1] + f["y"] * mass, feld[0] + f["x2"] * mass, feld[1] + f["y2"] * mass))
        f["gr"] *= mass
    return t, formen


def lege_tafel(tafel: dict, formen: list[dict], breite: int, hoehe: int, fuss: int = 0, wo: str = "", um: int = 0, art: str = "", belegt=(), zeigt=(), teilt: bool = True, wahl=None, mitte=None) -> None:
    """Eine neue Tafel für diese Formen, in einer festen Grösse an ihrem Platz. belegt: was schon dasteht; zeigt: was im Programm darunter frei bleiben muss, das geht vor.
    teilt: Der Inhalt ordnet sich nach dem Platz (einteilung.py), sonst stehen die Formen in Zeilen wie Text. wahl: was auf dem Bildschirm gerade zählt (tafelwahl.Wahl), dann sucht sie sich
    ihren Platz danach; mitte: dorthin zog der Nutzer die letzte."""
    mass = nutzhoehe(hoehe, fuss) / MASS
    mal: dict[str, tuple] = {}
    lesbar: dict = {}  # je Grösse: ab 1 ist jede Schrift darauf gross genug
    e = None
    if formen and teilt:
        from .einteilung import Einteilung
        e = Einteilung([f if "mass" in f else bereite(f) for f in formen], tafel.get("text", ""))

    def mass_von(g) -> tuple[float, float]:
        b, h = tafelmass(g[0], breite, hoehe, fuss) if isinstance(g, tuple) else tafelmass(g, breite, hoehe, fuss)
        return (b * g[1], h * g[1]) if isinstance(g, tuple) else (b, h)

    def probiere(g) -> float:
        if g not in mal:
            b, h = mass_von(g)
            t, da = {**tafel, "x": 0, "y": 0, "x2": round(b), "y2": round(h), "kopf": KOPF * mass, "groesse": g if isinstance(g, str) else g[0]}, [dict(f) for f in formen]
            if e is not None:
                t, da = eingeteilt(t, (0, 0, round(b), round(h)), e, mass)
                lesbar[g] = e.lesbar(e.nummer(t["plan"]), t["gross"] / mass, b / mass, h / mass)
                if lesbar[g] < 1:
                    t["gross"] = min(t["gross"], 0.99 * KNAPP * mass)  # ein Text darauf wäre zu klein: Diese Grösse kommt nur, wenn es keine andere gibt
            else:
                t["gross"] = _hinein(da, t, mass) if da else mass
            mal[g] = t["gross"], t, da
        return mal[g][0]
    moeglich = arten(formen, art) if formen or art else ("mittel",)
    eigene = next((g for g in moeglich if probiere(g) >= GUT * mass), max(moeglich, key=probiere))
    if um:
        eigene = stufe(eigene, um)
        while probiere(eigene) < KNAPP * mass and eigene not in ("gross", "ganz"):  # kleiner als lesbar will er sie nicht
            eigene = stufe(eigene, 1)
    ecke = wo if wo in ORTE and wo != "mitte" else ""
    flaeche = lambda g: GROESSEN[g][0] * GROESSEN[g][1]  # noqa: E731
    kleinere = lambda: (g for g in sorted(GROESSEN, key=flaeche, reverse=True) if flaeche(g) < flaeche(eigene) and probiere(g) >= KNAPP * mass)  # noqa: E731  erst, wenn an ihrem Platz etwas steht: Meist ist er frei
    enge = [("mittel", m) for m in (0.9, 0.8, 0.7, 0.6, 0.5, 0.4)] if eigene not in AM_RAND else []  # keine feste Grösse hat neben der Stelle Platz: Dann passt sie sich an, statt sie zu verdecken
    ort, klein = None, (0.7 if art else KNAPP) * mass  # eine Erklärung hat mehrere Schritte: Zu klein begänne bald die nächste Tafel
    if mitte is not None:
        ort, g = suche(*mass_von(eigene), grenzen_fuer(eigene, breite, hoehe, fuss), [*belegt, *zeigt], mitte), eigene
    elif wahl is not None and not ecke and wo != "mitte":
        for wie, groessen, hoechstens in wahl.stufen(eigene, kleinere, enge):
            for g in groessen:
                if g != eigene and probiere(g) < klein:
                    continue
                if (ort := wahl.ort(wie, g if isinstance(g, str) else g[0], *mass_von(g), breite, hoehe, fuss, [*belegt, *zeigt], hoechstens)) is not None:
                    wahl.wie, wahl.stufe = wie, (g, hoechstens)
                    break
            if ort is not None:
                break
        else:  # nirgends hat sie so Platz, wie man sie gern liest: lieber etwas kleiner geschrieben als über ein Video oder dort, wo er schreibt
            breiter = [("spalte", m) for m in (1.12, 1.24, 1.36)]  # neben einem Video ist es hoch und schmal
            for g in sorted((q for q in [*GROESSEN, *enge, *breiter] if q != "ganz"), key=lambda q: (-min(probiere(q) and lesbar.get(q, mal[q][0] / mass), 1.0), mass_von(q)[0] * mass_von(q)[1])):
                if (ort := wahl.ort("rand", g if isinstance(g, str) else g[0], *mass_von(g), breite, hoehe, fuss, [*belegt, *zeigt], 9.0)) is not None:
                    wahl.wie, wahl.stufe = "rand", (g, 9.0)
                    break
    for sperren, groessen in () if ort is not None else (([*belegt, *zeigt], lambda: chain([eigene], kleinere())), (list(zeigt), lambda: chain([eigene], kleinere(), enge)), ([], lambda: [eigene])):
        groessen = list(groessen()) if ecke else groessen()
        for g in groessen:
            (b, h), name = mass_von(g), g[0] if isinstance(g, tuple) else g
            probiere(g)
            rand = grenzen_fuer(name, breite, hoehe, fuss)
            ziel = (breite / 2, (hoehe - UNTEN) / 2) if wo == "mitte" else stammplatz(name, breite, hoehe)
            if ecke:
                rand = grenzen_fuer("gross", breite, hoehe, fuss)
                platz = gebiet(ecke, rand)
                if (b > platz[2] - platz[0] + 1 or h > platz[3] - platz[1] + 1) and g != groessen[-1]:
                    continue  # eine Ecke heisst auch: höchstens rund ein Viertel des Bildschirms
                ziel = tuple(rand[i] + ORTE[ecke][i] * (rand[i + 2] - rand[i]) for i in (0, 1))
            if (ort := suche(b, h, rand, sperren, ziel)) is not None:
                break
        if ort is not None:
            break
    _, t, da = mal[g]
    tafel.update(t)
    _setze(tafel, (ort[0], ort[1], ort[0] + t["x2"], ort[1] + t["y2"]))
    for f, q in zip(formen, da):
        f.clear()
        f.update(q)
        _setze(f, (q["x"] + tafel["x"], q["y"] + tafel["y"], q["x2"] + tafel["x"], q["y2"] + tafel["y"]))
    _gesetzt(formen)


def zur_seite(tafel: dict, breite: int, hoehe: int, zeigt, belegt=()) -> list[float] | None:
    """Wohin eine stehende Tafel geht, damit frei wird, worauf er gerade zeigt: so nah wie möglich, nur wenn nötig kleiner. None: Es gibt keinen Platz."""
    r = _feld(tafel)
    for m in (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.42):
        b, h = (r[2] - r[0]) * m, (r[3] - r[1]) * m
        for sperren in ([*zeigt, *belegt], list(zeigt)):
            if (ort := suche(b, h, [RAND, RAND, breite - RAND, hoehe - UNTEN], sperren, ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2))) is not None:
                return [round(ort[0]), round(ort[1]), round(ort[0] + b), round(ort[1] + h)]
    return None


def andere_groesse(tafel: dict, inhalt, um: int, breite: int, hoehe: int, fuss: int, klein: float, lohnt=None) -> list[float] | None:
    """Das Feld derselben Tafel eine Stufe grösser oder kleiner, um dieselbe Mitte. Eine Stufe ist erst eine, wenn der Inhalt dabei wirklich wächst oder schrumpft. klein: Darunter
    wäre er nicht mehr lesbar. lohnt(b, h): statt dessen, wenn sich der Inhalt nach dem Platz ordnet. None: Es geht nicht weiter."""
    r = _feld(tafel)
    felder = []
    for g in GROESSEN:
        b, h = tafelmass(g, breite, hoehe, fuss)
        if lohnt is not None:
            if (b * h / max((r[2] - r[0]) * (r[3] - r[1]), 1) - 1) * um > 0.12 and lohnt(b, h):
                felder.append((b * h, b * h, g, b, h))
            continue
        s = abbildung(tafel, [0, 0, b, h], inhalt, riesig(h, hoehe, fuss))[1][0]
        if (b * h / max((r[2] - r[0]) * (r[3] - r[1]), 1) - 1) * um > 0.05 and (s >= 1.12 if um > 0 else klein / tafel.get("klein", 1.0) <= s <= 0.9):
            felder.append((b * h, s, g, b, h))
    if not felder:
        return None
    *_, g, b, h = min(felder) if um > 0 else max(felder, key=lambda q: (round(q[1], 2), -q[0]))  # kleiner: so wenig wie möglich, und ohne leeren Platz
    rand = grenzen_fuer(g, breite, hoehe, fuss)
    m = stammplatz(g, breite, hoehe) if g not in AM_RAND else ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    if um > 0 and abs((r[0] + r[2]) / 2 - breite / 2) > 0.1 * breite and g not in ("gross", "ganz"):  # er hat sie an den Rand gestellt: Dort bleibt sie, solange sie dort Platz hat
        m = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
    return feld_um(m, b, h, rand)


def feld_um(mitte, b: float, h: float, rand) -> list[float]:
    x, y = min(max(mitte[0] - b / 2, rand[0]), max(rand[2] - b, rand[0])), min(max(mitte[1] - h / 2, rand[1]), max(rand[3] - h, rand[1]))
    return [round(x), round(y), round(x + b), round(y + h)]


def feld_am_ort(tafel: dict, wo: str, breite: int, hoehe: int, fuss: int) -> list[float]:
    """Dieselbe Tafel in dieser Ecke, an diesem Rand oder in der Mitte (ORTE): gleich gross, wenn sie dort Platz hat, sonst die grösste, die hineinpasst."""
    r, rand = _feld(tafel), grenzen_fuer("gross", breite, hoehe, fuss)
    platz = gebiet(wo, rand)
    b, h = r[2] - r[0], r[3] - r[1]
    if wo == "mitte":
        b, h = min(b, breite - 2 * RAND), min(h, hoehe - RAND - UNTEN)
        return feld_um((breite / 2, (hoehe - UNTEN) / 2), b, h, rand if h <= rand[3] - rand[1] else grenzen_fuer("ganz", breite, hoehe, fuss))
    if b > platz[2] - platz[0] + 1 or h > platz[3] - platz[1] + 1:
        b, h = max((m for g in GROESSEN for m in [tafelmass(g, breite, hoehe, fuss)] if m[0] <= platz[2] - platz[0] + 1 and m[1] <= platz[3] - platz[1] + 1), key=lambda m: min(m[0] / b, m[1] / h))
    a, c = ORTE[wo]
    return feld_um((rand[0] + a * (rand[2] - rand[0]), rand[1] + c * (rand[3] - rand[1])), b, h, rand)


class Fluss:
    """Eine Tafel, an der Claude noch schreibt (mitzeichnen.py). Was steht, bleibt genau, wo es steht: Das Nächste kommt daneben oder in die nächste Zeile. ruhig: Danach ordnet sie sich
    (einteilung.py), darum sieht jede Form von Anfang an so aus wie dort."""

    def __init__(self, tafel: dict, gross: float, ruhig: bool = False):
        self.tafel, self.gross, self.hoch, self.ruhig = tafel, gross, 0.0, ruhig
        self.x, self.y = innen(tafel)[:2]

    def lege(self, formen: list[dict]) -> list[dict] | None:
        """Dieselben Formen mit ihrem Platz; None, wenn sie nicht mehr lesbar dazupassen (dann ist nichts geändert)."""
        vorher, aus, luft, (links, _, rechts, unten) = (self.x, self.y, self.hoch), [], (LUFT + POLSTER) * min(self.gross, 1.2), innen(self.tafel)
        if self.ruhig:
            from .einteilung import ruhig
            formen = [ruhig(f) for f in formen]
        for f in formen:
            b, h = (v * self.gross for v in wunsch(f))
            m = min(1.0, (rechts - links) / b)
            b, h = b * m, h * m
            if self.x > links and self.x + b > rechts + 1:
                self.x, self.y, self.hoch = links, self.y + self.hoch + luft, 0.0
            if m < 0.6 or self.y + h > unten + 1:
                self.x, self.y, self.hoch = vorher
                return None
            aus.append(dict(f))
            oben = self.y + max(self.hoch - h, 0) / 2
            _setze(aus[-1], (self.x, oben, self.x + b, oben + h))
            aus[-1]["frei"] = True
            self.x, self.hoch = self.x + b + luft, max(self.hoch, h)
        return aus

    def zieh_um(self, tafel: dict, u) -> None:
        """Die Tafel wurde grösser oder steht anderswo: Er schreibt dort weiter."""
        s, dx, dy = u
        self.tafel, self.gross, self.x, self.y, self.hoch = tafel, self.gross * s, s * self.x + dx, s * self.y + dy, s * self.hoch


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
    felder = [_dicker(_feld(f), POLSTER + ABSTAND) for f in formen if f["form"] in INHALT and _feld(f)]
    return felder + [textfeld(f) for f in formen if f["form"] == "text" and f.get("text")], [f for f in formen if f["form"] == "tafel" and _feld(f)]


def zeigt_auf(f: dict, breite: int, hoehe: int) -> list[float] | None:
    """Was frei bleiben muss, wenn ein Kreis, Rahmen, Pfeil oder Strich auf eine Stelle im Programm zeigt. None: Er zeigt auf nichts Bestimmtes, etwa ein Rahmen um das ganze Fenster."""
    if (r := _feld(f)) is None:
        return None
    if f["form"] == "pfeil":  # gemeint ist, was an der Spitze liegt
        r = _um([r, [f["x2"] - 70, f["y2"] - 40, f["x2"] + 70, f["y2"] + 40]])
    r = _dicker(r, 30)
    r[1] -= 36 if f.get("text") else 0  # darüber steht ihr Schild
    return r if (r[2] - r[0]) * (r[3] - r[1]) < 0.3 * breite * hoehe else None


def fuer_sich(tafel: dict) -> bool:
    """Eine Notiz, die stehen bleiben soll: Auf sie kommt nichts anderes, und sie wächst nicht."""
    return bool(tafel.get("bleibt")) and not tafel.get("lektion") and tafel.get("groesse") in AM_RAND


def dazu(tafel: dict, formen: list[dict], stehen) -> bool:
    """Setzt die Formen dorthin, wo auf der stehenden Tafel noch Platz ist, so gross geschrieben wie das andere dort oder etwas kleiner. False: Sie passen nicht dazu."""
    l, o, r, u = innen(tafel)
    belegt = [_dicker(_feld(f), LUFT + 6) for f in stehen if f["form"] in INHALT and _feld(f)]
    for m in (1.0, 0.9, 0.8, 0.7):
        _reihe(formen, r - l + 0.5, m * tafel.get("gross", 1.0))
        q = _um(map(_feld, formen))
        b, h = q[2] - q[0], q[3] - q[1]
        reihen = [*(v[0] + LUFT + 6 for v in belegt), *(v[2] for v in belegt)], [*(v[1] + LUFT + 6 for v in belegt), *(v[3] for v in belegt)]
        if (ort := suche(b, h, (l, o, r, u), belegt, (l + b / 2, o + h / 2), reihen)) is not None:
            for f in formen:
                _setze(f, (f["x"] - q[0] + ort[0], f["y"] - q[1] + ort[1], f["x2"] - q[0] + ort[0], f["y2"] - q[1] + ort[1]))
            _gesetzt(formen)
            return True
    return False


def ordne(formen: list[dict], breite: int, hoehe: int, frueher=(), fuss: int = 0, wo: str = "", um: int = 0, art: str = "", zeigt=(), teilt: bool = True, wahl=None, mitte=None) -> list[dict]:
    """Gibt dieselben Formen mit gut gewählten Feldern zurück (Bildpixel). `fuss`: so viel bleibt unten zusätzlich frei (für den gesprochenen Satz unter der Tafel).
    `wo` (ORTE) und `um`: wohin der Nutzer die Tafel will, und um wie viele Stufen grösser oder kleiner als sonst. `art`: "gross" für eine Erklärung. `zeigt`: Felder im Programm
    darunter, auf die gezeigt wird; was in denselben Formen auf eine Stelle zeigt, kommt dazu. wahl, mitte: siehe lege_tafel."""
    formen = [dict(f) for f in formen]
    if teilt:
        from .einteilung import ruhig
        formen = [f if "x" in f else ruhig(f) for f in formen]
    for f in formen:  # weit daneben heisst nur "dort am Rand": sonst rechnet die Suche mit riesigen Flächen
        f.update({k: min(max(f[k], -g), 2 * g) for k, g in (("x", breite), ("y", hoehe), ("x2", breite), ("y2", hoehe)) if k in f})
    inhalt = [f for f in formen if f["form"] in INHALT]
    tafel = next((f for f in formen if f["form"] == "tafel"), None)
    schirm = [RAND, RAND, breite - RAND, hoehe - UNTEN - fuss]
    belegt, stehend = belegtes(frueher)
    if inhalt or tafel:
        # Pfeile merken sich, an welchem Feld sie hängen: Rückt der Kasten, kommt die Spitze mit
        ohne = [f for f in inhalt if _feld(f) is None]
        vorher = [(f, _feld(f)) for f in inhalt if _feld(f)]
        alt = _feld(tafel) if tafel is not None else None
        haken = []
        for p in (f for f in formen if f["form"] in ("pfeil", "linie", "unterstrich", "kreis", "rahmen", "text") and "x" in f):
            for kx, ky in (("x", "y"), ("x2", "y2")):
                if kx in p and ky in p and (nah := [(f, r) for f, r in vorher if _drin([p[kx], p[ky]] * 2, _dicker(r, 34))]):
                    f, r = min(nah, key=lambda q: abs((q[1][0] + q[1][2]) / 2 - p[kx]) + abs((q[1][1] + q[1][3]) / 2 - p[ky]))
                    haken.append((p, kx, ky, f, r))
        frei = [*zeigt, *(r for p in formen if p["form"] in ("kreis", "rahmen", "pfeil", "unterstrich") and not any(h[0] is p for h in haken)
                          and not any(_drin(_feld(p) or [-9e9] * 4, _feld(f)) for f in frueher if f["form"] in INHALT and _feld(f)) and (r := zeigt_auf(p, breite, hoehe)))]
        for f, r in vorher:  # zu klein zum Lesen: um die Mitte wachsen
            b, h = wunsch(f)
            b, h = max(r[2] - r[0], b * 0.58), max(r[3] - r[1], h * 0.58)
            mx, my = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
            _setze(f, (mx - b / 2, my - h / 2, mx + b / 2, my + h / 2))
        _auseinander([f for f, _ in vorher])
        bloecke = _gruppen([f for f, _ in vorher])
        if tafel is not None and (alt or vorher):  # Claude sagte, wo: Sie fasst alles zusammen, was auf ihr liegt
            auf = [b for b in bloecke if alt is None or any(_drin(_feld(f), alt) for f in b)]
            if ohne:  # was kein Feld hat, kommt unter das, was schon eines hat
                _reihe(ohne, max(breite * 0.55, 640))
                oben = _um(_feld(f) for b in auf for f in b) if auf else None
                dx, dy = (oben[0], oben[3] + 30) if oben else (alt[0] + 24, alt[1] + KOPF + 6)
                for f in ohne:
                    r = _feld(f)
                    _setze(f, (r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy))
                auf.append(ohne)
            kopf = KOPF if tafel.get("text") else 22
            r = _um(_feld(f) for b in auf for f in b) if auf else None
            r = [r[0] - 28, r[1] - kopf, r[2] + 28, r[3] + 26] if r else _um([alt, [alt[0], alt[1], alt[0] + 240, alt[1] + 150]])
            _setze(tafel, _um([r, alt]) if alt else r)
            bloecke = [b for b in bloecke if b not in auf] + [[tafel] + [f for b in auf for f in b]]
        for block in bloecke:
            wohin = wo if wo in ORTE and tafel in block else ""
            r = _dicker(_um(map(_feld, block)), 0 if tafel is not None and tafel in block else POLSTER)
            tafeln = [_feld(t) for t in stehend]
            auf_tafel = [t for t in tafeln if _drin(r, t)] if tafel not in block else []
            hindernis = belegt + [t for t in tafeln if t not in auf_tafel]
            ort = None
            for grenzen, sperren in [(_dicker(t, -10), belegt) for t in auf_tafel] + ([(gebiet(wohin, schirm), hindernis)] if wohin else []) + [(schirm, hindernis + auf_tafel), (schirm, belegt), (schirm, [])]:
                b, h = max(r[2] - r[0], 1), max(r[3] - r[1], 1)
                m = min(1.0, (grenzen[2] - grenzen[0]) / b, (grenzen[3] - grenzen[1]) / h)
                if m < 0.6 and grenzen is not schirm:
                    continue
                ziel = tuple(schirm[i] + ORTE[wohin][i] * (schirm[i + 2] - schirm[i] - q) + q / 2 for i, q in ((0, b * m), (1, h * m))) if wohin else ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
                if (ort := suche(b * m, h * m, grenzen, sperren, ziel)) is not None:
                    break
            for f in block:
                q = _feld(f)
                _setze(f, (ort[0] + (q[0] - r[0]) * m, ort[1] + (q[1] - r[1]) * m, ort[0] + (q[2] - r[0]) * m, ort[1] + (q[3] - r[1]) * m))
            belegt = belegt + ([_feld(tafel)] if tafel is not None and tafel in block else [_dicker(_feld(f), POLSTER + ABSTAND) for f in block])
        if (ohne or tafel is not None) and not (tafel is not None and (alt or vorher)):  # eine neue Tafel in einer festen Grösse, oder dazu, was auf der stehenden Platz hat
            if tafel is not None or not any(dazu(t, ohne, frueher) for t in reversed(stehend) if not fuer_sich(t)):
                lege_tafel(tafel if tafel is not None else {"form": "tafel", "text": ""}, ohne, breite, hoehe, fuss, wo, um, art, belegt + [_dicker(_feld(t), ABSTAND) for t in stehend], frei, teilt, wahl, mitte)
            belegt = belegt + [_dicker(_feld(f), POLSTER + ABSTAND) for f in ([tafel] if tafel is not None else ohne)]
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
