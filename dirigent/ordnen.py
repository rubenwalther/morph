"""Fenster ordnen: Plätze für mehrere Fenster auf einem Bildschirm, in echten Pixeln der Arbeitsfläche (ohne Taskleiste).

Reine Logik ohne Windows, darum unter Linux testbar. Die Ausführung (SetWindowPos je Fenster) steht in windows.setze_rechteck.
Monitore kommen als dict {"bereich": (l, o, r, u), "arbeit": (l, o, r, u)} in der Reihenfolge von Windows (EnumDisplayMonitors,
dieselbe wie bei den Bildschirmfotos). Wie ein Bildschirm heisst (links, rechts, oben, unten), folgt allein daraus, wie sie wirklich stehen (schirm_namen).
"""
from __future__ import annotations

import math
import re

ANORDNUNGEN = ("nebeneinander", "untereinander", "raster", "drittel")
MAX_FENSTER = 12
NICHT_ORDNEN = {"textinputhost.exe", "shellexperiencehost.exe", "startmenuexperiencehost.exe", "searchhost.exe", "searchapp.exe",
                "lockapp.exe", "nvidia overlay.exe", "gamebar.exe", "widgets.exe"}  # Teile von Windows, keine Arbeitsfenster
MIN_B, MIN_H = 200, 150


def _teile(start: int, laenge: int, n: int) -> list[tuple[int, int]]:
    """n lückenlose Abschnitte (Anfang, Länge); Rundungsreste verteilen sich, keine Lücke, kein Überlapp."""
    grenzen = [start + laenge * i // n for i in range(n + 1)]
    return [(grenzen[i], grenzen[i + 1] - grenzen[i]) for i in range(n)]


def plaetze(n: int, arbeit: tuple[int, int, int, int], art: str = "raster") -> list[tuple[int, int, int, int]]:
    """Plätze (links, oben, breite, hoehe) für n Fenster auf der Arbeitsfläche (links, oben, rechts, unten).
    nebeneinander: Spalten; untereinander: Zeilen; drittel: drei Spalten je Zeile; raster: möglichst quadratische Zellen,
    auf sehr breiten Bildschirmen (3440x1440) bis drei nebeneinander. In der letzten Zeile teilen sich die übrigen Fenster
    die ganze Breite."""
    if n <= 0:
        return []
    l, o, r, u = arbeit
    b, h = max(r - l, 1), max(u - o, 1)
    if art == "nebeneinander":
        spalten = n
    elif art == "untereinander":
        spalten = 1
    elif art == "drittel":
        spalten = 3
    else:
        breit = b / h >= 2.0
        spalten = n if n <= (3 if breit else 2) else math.ceil(math.sqrt(n * (b / h) / 1.6))
        spalten = max(1, min(spalten, n))
    zeilen = math.ceil(n / spalten)
    aus = []
    for z, (y, zh) in enumerate(_teile(o, h, zeilen)):
        in_zeile = min(spalten, n - z * spalten)
        if art == "drittel" and in_zeile < spalten:
            stuecke = _teile(l, b, spalten)[:in_zeile]  # Drittel bleiben Drittel
        else:
            stuecke = _teile(l, b, in_zeile)
        aus += [(x, y, zb, zh) for x, zb in stuecke]
    return aus


def nach_lage(monitore: list[dict]) -> list[int]:
    """Indizes der Monitore von links nach rechts (bei gleicher Lage oben zuerst)."""
    return sorted(range(len(monitore)), key=lambda i: (monitore[i]["bereich"][0], monitore[i]["bereich"][1]))


# -- Wie die Bildschirme heissen -------------------------------------------------------------------------------------------------------------
# Ein Monitor über dem anderen, etwas nach rechts versetzt, hiess früher "der rechte": Sortiert wurde nur nach dem linken Rand (Test mit dem Kollegen, 23.12.2026)
LAGEWORTE = (("links", r"links|linke\w*|left"), ("rechts", r"rechts|rechte\w*|right"), ("oben", r"oben|obere\w*|oberste\w*|top|upper|above"), ("unten", r"unten|untere\w*|unterste\w*|bottom|lower|below"),
             ("mitte", r"mitte|mittlere\w*|mittig|middle|center|centre"))
_VERSATZ = 0.15  # so weit (Anteil der Breite oder Höhe) muss einer verschoben sein, damit "der rechte" auch bei zweien übereinander noch einen meint


def _abstand(a: dict, b: dict) -> tuple[float, float]:
    """Wie weit b von a weg ist, von Mitte zu Mitte, in halben Breiten und Höhen beider: 1 heisst, sie berühren sich dort."""
    (l, o, r, u), (l2, o2, r2, u2) = a["bereich"], b["bereich"]
    return (l2 + r2 - l - r) / max(r - l + r2 - l2, 1), (o2 + u2 - o - u) / max(u - o + u2 - o2, 1)


def _nebeneinander(a: dict, b: dict) -> bool:
    x, y = map(abs, _abstand(a, b))
    return y < min(x, 0.9)


def _reihen(monitore: list[dict]) -> list[list[int]]:
    """Die Bildschirme Reihe für Reihe, von oben nach unten und darin von links nach rechts."""
    reihen: list[list[int]] = []
    for i in range(len(monitore)):
        dazu = [r for r in reihen if any(_nebeneinander(monitore[i], monitore[j]) for j in r)]
        reihen = [r for r in reihen if r not in dazu] + [[i, *(j for r in dazu for j in r)]]
    mitte_y = lambda i: monitore[i]["bereich"][1] + monitore[i]["bereich"][3]  # noqa: E731
    return sorted(([*sorted(r, key=lambda i: monitore[i]["bereich"][0])] for r in reihen), key=lambda r: sum(map(mitte_y, r)) / len(r))


def _reihenfolge(n: int, i: int, erster: str, letzter: str) -> str:
    return "" if n == 1 else erster if i == 0 else letzter if i == n - 1 else "mitte" if n == 3 else f"{i + 1}. von {erster}"


def schirm_namen(monitore: list[dict]) -> list[str]:
    """Je Bildschirm, wie er heisst, jeder anders: "links", "rechts", "oben", "unten", "mitte", bei vieren im Viereck "links oben" und so weiter. Bei nur einem: "".
    Zwei übereinander heissen oben und unten, auch wenn einer etwas nach rechts versetzt steht; steht über zweien ein dritter, heissen sie links, rechts und oben."""
    reihen, aus = _reihen(monitore), [""] * len(monitore)
    waag = {i: _reihenfolge(len(r), n, "links", "rechts") for r in reihen for n, i in enumerate(r)}
    senk = {i: _reihenfolge(len(reihen), n, "oben", "unten") for n, r in enumerate(reihen) for i in r}
    for r in reihen:
        for i in r:
            allein = len(reihen) == 1 or waag[i] and sum(waag[j] == waag[i] for j in waag) == 1 and waag[i] not in senk.values()
            aus[i] = waag[i] if allein else senk[i] if not waag[i] else f"{waag[i]} {senk[i]}"
    return aus


def lageworte(wort: str) -> frozenset[str]:
    """"linken oberen", "top left" und "links oben" sind dasselbe: {"links", "oben"}."""
    return frozenset(name for name, muster in LAGEWORTE if re.search(rf"(?<!\w)(?:{muster})(?!\w)", (wort or "").lower()))


def lagename(worte) -> str:
    """{"oben", "links"} ist "links oben", immer in dieser Reihenfolge."""
    return " ".join(name for name in ("links", "rechts", "mitte", "oben", "unten") if name in worte)


def nach_namen(monitore: list[dict], wort: str, bei: tuple[float, float] | None = None) -> int | None:
    """Der Bildschirm, den er mit "links", "oben" oder "rechts unten" meint. None: So steht hier keiner. Heissen zwei ähnlich ("links" bei vieren), gilt der in der Reihe von `bei`."""
    if not (will := lageworte(wort)) or not monitore:
        return None
    if len(monitore) == 1:
        return 0
    # "2. von links" steht nicht links: Ihn meint er mit "links" nie
    namen = [frozenset(() if " von " in n else re.findall(r"links|rechts|oben|unten|mitte", n)) for n in schirm_namen(monitore)]
    if passt := [i for i, n in enumerate(namen) if n == will] or [i for i, n in enumerate(namen) if will <= n]:
        hier = schirm_von(monitore, *bei) if bei is not None else hauptschirm(monitore)
        return min(passt, key=lambda i: (i != hier, not _nebeneinander(monitore[i], monitore[hier]) and i != hier, i))
    if len(will) > 1 or "mitte" in will:
        return None
    seite = next(iter(will))  # sie stehen anders, aber einer ragt mit beiden Rändern deutlich dorthin: Dann ist klar, welchen er meint
    vorn, sinn = (0 if will & {"links", "rechts"} else 1), -1 if seite in ("links", "oben") else 1

    def ragt(i: int, j: int) -> bool:
        a, b = monitore[i]["bereich"], monitore[j]["bereich"]
        am_rand, gegenueber = sinn * (a[vorn] - b[vorn]), sinn * (a[vorn + 2] - b[vorn + 2])
        return min(am_rand, gegenueber) >= 0 and max(am_rand, gegenueber) >= _VERSATZ * (a[vorn + 2] - a[vorn]) and am_rand > 0
    return next((i for i in range(len(monitore)) if all(ragt(i, j) for j in range(len(monitore)) if j != i)), None)


def nachbar(monitore: list[dict], jetzt: int, seite: str) -> int | None:
    """Der nächste Bildschirm auf dieser Seite ("links", "rechts", "oben", "unten"); None: Dort ist keiner."""
    quer, sinn = seite in ("links", "rechts"), 1 if seite in ("rechts", "unten") else -1
    nah = []
    for i, m in enumerate(monitore):
        if i != jetzt and _nebeneinander(monitore[jetzt], m) == quer and (weit := _abstand(monitore[jetzt], m)[not quer] * sinn) > 0:
            nah.append((weit, i))
    return min(nah)[1] if nah else None


def schirm_von(monitore: list[dict], x: float, y: float) -> int:
    """Index des Monitors, auf dem der Punkt liegt; sonst der nächste."""
    def abstand(i):
        l, o, r, u = monitore[i]["bereich"]
        dx = 0 if l <= x < r else min(abs(x - l), abs(x - r))
        dy = 0 if o <= y < u else min(abs(y - o), abs(y - u))
        return dx + dy
    return min(range(len(monitore)), key=abstand) if monitore else 0


def anderer_schirm(monitore: list[dict], x: float, y: float) -> int:
    """Der Bildschirm, auf dem die Maus NICHT ist (bei mehreren der nächste von links), sonst der einzige."""
    if len(monitore) <= 1:
        return 0
    hier = schirm_von(monitore, x, y)
    andere = [i for i in nach_lage(monitore) if i != hier]
    return andere[0]


def hauptschirm(monitore: list[dict]) -> int:
    """Der Hauptbildschirm von Windows: der mit der Ecke (0, 0); sonst der erste."""
    return next((i for i, m in enumerate(monitore) if tuple(m["bereich"][:2]) == (0, 0)), 0)


def arbeitsschirm(monitore: list[dict], wahl: str) -> int | None:
    """[augen] bildschirm als Index in `monitore`: "haupt", "links", "rechts", "oben", "unten" (wie sie wirklich stehen) oder eine
    Nummer. None bei "maus" (der Bildschirm unter der Maus, wie bisher), ohne Monitore oder wenn es ihn nicht (mehr) gibt:
    Dann gilt der Bildschirm unter der Maus."""
    w = str(wahl or "").strip().lower()
    if not monitore or w in ("", "maus"):
        return None
    if w.isdigit():
        return int(w) if int(w) < len(monitore) else None
    if w == "haupt":
        return hauptschirm(monitore)
    return nach_namen(monitore, w)


def ziel_auf_schirm(rahmen: tuple[int, int, int, int], arbeit: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Wohin ein Fenster (links, oben, rechts, unten) auf eine andere Arbeitsfläche kommt: gleiche Grösse (höchstens die
    Fläche), mittig. Gibt (links, oben, breite, hoehe)."""
    l, o, r, u = arbeit
    b, h = min(max(rahmen[2] - rahmen[0], MIN_B), r - l), min(max(rahmen[3] - rahmen[1], MIN_H), u - o)
    return l + (r - l - b) // 2, o + (u - o - h) // 2, b, h


def schirm_wort(monitore: list[dict], wort: str, maus: tuple[float, float]) -> int | None:
    """'links', 'oben', 'rechts unten', 'erster', 'zweiter', 'dieser', 'anderer' oder eine Zahl in einen Index; None, wenn unbekannt."""
    if not monitore:
        return None
    w = (wort or "").strip().lower()
    if w.isdigit():
        return int(w) if int(w) < len(monitore) else None
    if lageworte(w):
        return nach_namen(monitore, w, maus)
    if w.startswith("erst"):
        return 0
    if w.startswith("zweit"):
        return 1 if len(monitore) > 1 else None
    if w.startswith("haupt"):
        return hauptschirm(monitore)
    if w.startswith(("dies", "hier")):
        return schirm_von(monitore, *maus)
    if w.startswith("ander"):
        return anderer_schirm(monitore, *maus)
    return None


def mitte(f) -> tuple[float, float]:
    return (f.links + f.rechts) / 2, (f.oben + f.unten) / 2


def ordnungsfaehig(f) -> bool:
    return not f.klein and (f.rechts - f.links) >= MIN_B and (f.unten - f.oben) >= MIN_H and f.prozess.lower() not in NICHT_ORDNEN


def waehle(fenster: list, titel: list[str], monitore: list[dict] | None = None, schirm: int | None = None) -> list:
    """Welche Fenster geordnet werden. titel leer oder 'alle': alle normalen Fenster auf `schirm`. Sonst je Titel alle
    passenden Fenster (Teil von Titel oder Programmname), in der Reihenfolge der Titel, ohne doppelte. Höchstens 12."""
    namen = [t.strip().lower() for t in titel if t and t.strip()]
    aus, gesehen = [], set()
    if not namen or namen in (["alle"], ["*"], ["alle fenster"]):
        for f in fenster:
            if ordnungsfaehig(f) and (schirm is None or not monitore or schirm_von(monitore, *mitte(f)) == schirm):
                aus.append(f)
        return aus[:MAX_FENSTER]
    for name in namen:
        for f in fenster:
            if f.hwnd in gesehen or f.prozess.lower() in NICHT_ORDNEN:
                continue
            if name in f.titel.lower() or name in f.prozess.lower() or name.replace(" ", "") in f.prozess.lower():
                aus.append(f)
                gesehen.add(f.hwnd)
    return aus[:MAX_FENSTER]
