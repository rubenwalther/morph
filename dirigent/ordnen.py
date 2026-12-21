"""Fenster ordnen: Plätze für mehrere Fenster auf einem Bildschirm, in echten Pixeln der Arbeitsfläche (ohne Taskleiste).

Reine Logik ohne Windows, darum unter Linux testbar. Die Ausführung (SetWindowPos je Fenster) steht in windows.setze_rechteck.
Monitore kommen als dict {"bereich": (l, o, r, u), "arbeit": (l, o, r, u)} in der Reihenfolge von Windows (EnumDisplayMonitors,
dieselbe wie bei den Bildschirmfotos). "links" und "rechts" zählen nach der Lage, nicht nach dieser Reihenfolge.
"""
from __future__ import annotations

import math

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
    """[augen] bildschirm als Index in `monitore`: "haupt", "links", "rechts" (nach Lage, nicht nach Reihenfolge) oder eine
    Nummer. None bei "maus" (der Bildschirm unter der Maus, wie bisher), ohne Monitore oder bei einer Nummer, die es nicht
    (mehr) gibt: Dann gilt der Bildschirm unter der Maus."""
    w = str(wahl or "").strip().lower()
    if not monitore or w in ("", "maus"):
        return None
    if w.isdigit():
        return int(w) if int(w) < len(monitore) else None
    if w == "haupt":
        return hauptschirm(monitore)
    reihe = nach_lage(monitore)
    return reihe[0] if w == "links" else reihe[-1] if w == "rechts" else None


def ziel_auf_schirm(rahmen: tuple[int, int, int, int], arbeit: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    """Wohin ein Fenster (links, oben, rechts, unten) auf eine andere Arbeitsfläche kommt: gleiche Grösse (höchstens die
    Fläche), mittig. Gibt (links, oben, breite, hoehe)."""
    l, o, r, u = arbeit
    b, h = min(max(rahmen[2] - rahmen[0], MIN_B), r - l), min(max(rahmen[3] - rahmen[1], MIN_H), u - o)
    return l + (r - l - b) // 2, o + (u - o - h) // 2, b, h


def schirm_wort(monitore: list[dict], wort: str, maus: tuple[float, float]) -> int | None:
    """'links', 'rechts', 'erster', 'zweiter', 'dieser', 'anderer' oder eine Zahl in einen Index; None, wenn unbekannt."""
    if not monitore:
        return None
    w = (wort or "").strip().lower()
    reihe = nach_lage(monitore)
    if w.isdigit():
        return int(w) if int(w) < len(monitore) else None
    if w.startswith("link"):
        return reihe[0]
    if w.startswith("recht"):
        return reihe[-1]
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
