"""Der Knopf für eine neue Runde: Welchen drückt ein Reflex, ohne dass jemand hinsieht?

Den, den Claude am Bild nannte, solange er noch gleich heisst. Oder den einzigen, der am Schluss neu dasteht. Stehen dort mehrere, sieht er nicht alles, oder steht eine Zahl darauf (ein Preis, eine Menge), hält er an und
Claude entscheidet am Bild: Welcher der richtige ist, sagt nicht, wo er liegt. Steht ein Preis darauf, drückt er ihn nie. Dazu gilt für jeden wie immer der Pförtner.
"""
from __future__ import annotations

import re
import unicodedata

import numpy as np

from .pfoertner import KNOPF_TYPEN, Lage

SUCHT_S = 5.0  # so lange fragt er höchstens


def aufschrift(lage: Lage) -> str:
    """Wie er heisst; Zahlen darin dürfen sich ändern. Daran erkennt er ihn wieder."""
    return re.sub(r"\d+", "#", " ".join((lage.sichtbar or lage.element).split()).lower())[:80]


def _worte(lage: Lage) -> str:
    from .reflexe import _text
    return f"«{_text(lage.sichtbar or lage.element, 40) or 'ohne Aufschrift'}»"


def _zahl(lage: Lage) -> bool:
    return any(z.isdigit() for z in lage.element + lage.sichtbar)


def kostet(lage: Lage) -> bool:
    """Steht ein Preis darauf? Ein Währungszeichen, gleich welches, und eine Zahl."""
    return _zahl(lage) and any(unicodedata.category(z) == "Sc" for z in lage.element + lage.sichtbar)


def _stellen(bild, l: int, o: int, r: int, u: int, tief: int = 4) -> list[tuple[int, int]]:
    """Wo könnte ein Knopf sein? In der Mitte von allem, was sich dort abhebt, und in allem Grösseren (ein Schlussfenster, eine Leiste) nochmals dasselbe. Buchstaben einer Zeile gelten als eines: gefragt wird vorn und hinten."""
    from .reflexe import _gruppen, haeufigste
    stueck = bild[o:u, l:r]
    if stueck.shape[0] < 6 or stueck.shape[1] < 6:
        return []
    da = np.abs(stueck.astype(np.int16) - np.array(haeufigste(stueck)[0], np.int16)).max(axis=2) > 30
    ys, xs = np.nonzero(da)
    kaesten = _gruppen(da, ys, xs) if len(ys) else []
    if len(ys) and not kaesten:  # ein Foto, lauter Krümel: dann eben in gleichen Abständen
        return [(x, y) for y in range(o + 18, u, 36) for x in range(l + 45, r, 90)]
    zeilen: list[list] = []  # je [oben, unten, links, rechts, erster Kasten, letzter]
    for k in sorted(kaesten, key=lambda k: k[2]):
        z = next((z for z in zeilen if min(z[1], k[1]) - max(z[0], k[0]) > 0.5 * min(z[1] - z[0], k[1] - k[0]) and -3 <= k[2] - z[3] < 12), None)
        if z is None:
            zeilen.append([*k, k, k])
        else:
            z[:4], z[5] = [min(z[0], k[0]), max(z[1], k[1]), z[2], max(z[3], k[3])], k
    aus = []
    for zo, zu, zl, zr, erster, letzter in zeilen:
        if zu - zo < 6 or zr - zl < 6:
            continue
        aus += [(l + min((k[2] + k[3]) // 2, stueck.shape[1] - 1), o + min((k[0] + k[1]) // 2, stueck.shape[0] - 1)) for k in ((erster,) if erster is letzter else (erster, letzter))]
        if tief and zr - zl > 60 and zu - zo > 24 and (zr - zl) * (zu - zo) < 0.98 * da.size:
            aus += _stellen(bild, l + zl, o + zo, min(l + zr, r), min(o + zu, u), tief - 1)
    return aus


def alle(L, l: float, o: float, r: float, u: float, davor=None) -> list[tuple[int, int, Lage]] | None:
    """Jeder Knopf in diesem Stück des Fensters einmal, mit einem Ort am Schirm; bei zweien weiss er genug. davor: das ganze Fenster, wie es vorher aussah; was gleich blieb, gehört nicht zum Schluss. None: Er kam nicht überall hin."""
    b = L.boden
    L._bild = None
    bild = L._hinsehen(ganz=True)[0]
    h, br = bild.shape[:2]
    l, o, r, u = max(int(l), 0), max(int(o), 0), min(int(r), br), min(int(u), h)
    davor = davor if davor is not None and davor.shape == bild.shape else None
    aus, gefragt, bis = {}, [], b.uhr() + SUCHT_S
    for x, y in sorted(set(_stellen(bild, l, o, r, u)), key=lambda p: abs(p[0] - (l + r) / 2) / max(r - l, 1) + abs(p[1] - (o + u) / 2) / max(u - o, 1)):  # von der Mitte aus
        if any(abs(x - p) < 6 and abs(y - q) < 6 for p, q in gefragt):
            continue
        fleck = np.s_[max(y - 8, 0):y + 9, max(x - 12, 0):x + 13]
        if davor is not None and int((np.abs(bild[fleck].astype(np.int16) - davor[fleck]).max(axis=2) > 24).sum()) < 4:
            continue
        gefragt.append((x, y))
        px, py = L._am_schirm(x, y)
        if b.uhr() > bis or not b.gehoert(b.fenster_bei(px, py), L.fenster.hwnd):
            return None
        lage = b.lage_bei(px, py)
        L.halt()
        if lage.typ not in KNOPF_TYPEN:
            continue
        name = aufschrift(lage)
        if not any(n == name and (n or abs(p - px) + abs(q - py) < 90) for n, p, q in aus):  # ohne Aufschrift sagt nur der Ort, ob es derselbe ist
            aus[name, px, py] = lage
            if len(aus) > 1:
                break
    return [(px, py, lage) for (_, px, py), lage in aus.items()]


def der_eine(L, l: float, o: float, r: float, u: float, davor=None) -> tuple[tuple[int, int, str] | None, str]:
    """((x, y, Aufschrift), "") oder (None, warum Claude entscheiden muss). Steht dort gar keiner, sind beide leer."""
    da = alle(L, l, o, r, u, davor)
    if da is None:
        return None, "Ob dort mehr als ein Knopf steht, konnte er nicht sicher sehen"
    if not da:
        return None, ""
    if len(da) > 1:
        return None, f"Dort steht mehr als ein Knopf ({' und '.join(_worte(x[2]) for x in da)}), und welcher nur eine neue Partie beginnt, sieht man am Bild"
    px, py, lage = da[0]
    if warum := L._klick_grund(lage, "left_click"):
        return None, f"Den Knopf {_worte(lage)} drückt er nicht: {warum}"
    if kostet(lage):
        return None, f"Auf dem einzigen Knopf dort steht ein Preis ({_worte(lage)}), den drückt er nie"
    if _zahl(lage):
        return None, f"Auf dem einzigen Knopf dort steht eine Zahl ({_worte(lage)}), vielleicht ein Preis. Ob er nur eine neue Partie beginnt, sieht man am Bild"
    return (px, py, aufschrift(lage)), ""


def ist_das_feld(L, feld, lage: Lage) -> bool:
    """Manche Seite nennt die ganze Spielfläche einen Knopf. Dann ist ein Klick hinein kein Klick auf den Knopf eines Schlussfensters."""
    if kostet(lage):
        return False
    return all((x := L.boden.lage_bei(*L._am_schirm(feld.x + fx * feld.b, feld.y + fy * feld.h))).typ == lage.typ and aufschrift(x) == aufschrift(lage) for fx, fy in ((0.1, 0.1), (0.9, 0.12), (0.5, 0.93)))
