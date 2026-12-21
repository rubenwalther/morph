"""Umkreisungen des Nutzers: aus Mausstrichen ein Bereich, den der nächste Auftrag mitbekommt.

Reine Logik ohne Windows, überall testbar. Die Striche kommen von der Bühne in echten Bildschirm-Pixeln
(buehne.Buehne.bei_umkreis). Ein Sammler hält sie, bis der Satz dazu erkannt ist; dann wird daraus ein Rechteck,
im Bild für Claude umgerechnet, mit einem Ausschnitt als zweitem Bild.
"""
from __future__ import annotations

import threading
import time

from .koordinaten import MAX_TOKENS, Abbild

RAND = 12          # Pixel rund um den Strich, damit Beschriftungen am Rand mitkommen
MINDEST = 40       # kleinstes Rechteck: ein Unterstrich oder ein Punkt wird zu einem lesbaren Ausschnitt
HALTBAR_S = 60.0   # ältere Striche gelten nicht mehr
STANDARDFRAGE = "Was ist das?"


def rechteck(striche, schirm: tuple[int, int, int, int]) -> tuple[int, int, int, int] | None:
    """Hülle aller Striche in Bildschirm-Pixeln (links, oben, rechts, unten), mit Rand, Mindestgrösse und an den
    Monitor (links, oben, breite, hoehe) geklemmt. None ohne Punkte oder wenn nichts auf dem Monitor liegt."""
    punkte = [p for s in striche for p in s]
    if not punkte:
        return None
    l, o, b, h = schirm
    x0, x1 = min(p[0] for p in punkte) - RAND, max(p[0] for p in punkte) + RAND
    y0, y1 = min(p[1] for p in punkte) - RAND, max(p[1] for p in punkte) + RAND
    if x1 - x0 < MINDEST:
        mitte = (x0 + x1) / 2
        x0, x1 = mitte - MINDEST / 2, mitte + MINDEST / 2
    if y1 - y0 < MINDEST:
        mitte = (y0 + y1) / 2
        y0, y1 = mitte - MINDEST / 2, mitte + MINDEST / 2
    x0, x1 = max(x0, l), min(x1, l + b - 1)
    y0, y1 = max(y0, o), min(y1, o + h - 1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return round(x0), round(y0), round(x1), round(y1)


def im_bild(rechteck_schirm: tuple[int, int, int, int], abbild: Abbild) -> tuple[int, int, int, int]:
    """Das Rechteck in den Pixeln des Bildes, das Claude bekommt (geklemmt aufs Bild)."""
    (x0, y0), (x1, y1) = abbild.zum_bild(*rechteck_schirm[:2]), abbild.zum_bild(*rechteck_schirm[2:])
    def klemme(v, n):
        return min(max(v, 0), n - 1)
    return (klemme(x0, abbild.bild_breite), klemme(y0, abbild.bild_hoehe),
            klemme(x1, abbild.bild_breite), klemme(y1, abbild.bild_hoehe))


def hinweis(bereich: tuple[int, int, int, int], mit_ausschnitt: bool) -> str:
    x0, y0, x1, y1 = bereich
    satz = (f"Der Nutzer hat auf dem Bildschirm einen Bereich umkreist: im Bild von x {x0} bis {x1} und y {y0} bis {y1}. "
            "Sein Auftrag bezieht sich auf diesen Bereich.")
    if mit_ausschnitt:
        return satz + " Der vergrösserte Ausschnitt liegt als zweites Bild bei."
    return satz + f" Sehen Sie ihn sich zuerst an: screenshot, dann zoom mit region [{x0}, {y0}, {x1}, {y1}]."


def frage(text: str) -> str:
    """Hat der Nutzer nur umkreist und nichts gesagt, gilt die Standardfrage."""
    from .texte import T
    return text.strip() or T("markierung.frage")


def zusatz(werkzeuge, rechteck_schirm) -> tuple[str, bytes | None]:
    """Für den API-Weg (hirn.Hirn._erste), NACHDEM werkzeuge.neues_bild() das Abbild gesetzt hat:
    Hinweistext und der vergrösserte Ausschnitt (JPEG) oder None, wenn das Ausschneiden scheitert."""
    bereich = im_bild(rechteck_schirm, werkzeuge.abbild)
    try:
        jpeg = werkzeuge.augen.ausschnitt(werkzeuge.abbild, bereich)
    except Exception:  # noqa: BLE001  (ein fehlender Ausschnitt darf den Auftrag nicht stoppen)
        jpeg = None
    return hinweis(bereich, jpeg is not None), jpeg


def zusatz_text(rechteck_schirm, schirm: tuple[int, int, int, int], max_tokens: int | None = None) -> str:
    """Für Abo- und lokalen Weg, die ihr Bild selbst holen: nur Text, mit den Bildkoordinaten des nächsten Bildes
    vom selben Monitor (Abbild wird wie in augen.bild berechnet, mit derselben Grenze bild_tokens)."""
    return hinweis(im_bild(rechteck_schirm, Abbild.von(*schirm, max_tokens=max_tokens or MAX_TOKENS)), False)


class Sammler:
    """Hält die Striche des Nutzers vom Drücken der Sprechtaste bis zum Auftrag. Fadensicher (Bühnen-Lesefaden und Ohr)."""

    def __init__(self, uhr=time.monotonic):
        self._uhr, self._sperre = uhr, threading.Lock()
        self._striche: list[tuple[float, list[tuple[int, int]]]] = []

    def neu(self) -> None:
        with self._sperre:
            self._striche = []

    def dazu(self, punkte) -> None:
        with self._sperre:
            self._striche.append((self._uhr(), list(punkte)))

    def hat(self) -> bool:
        with self._sperre:
            return any(self._uhr() - t <= HALTBAR_S for t, _ in self._striche)

    def nimm(self) -> list[list[tuple[int, int]]]:
        """Alle frischen Striche, danach ist der Sammler leer (ein Auftrag verbraucht sie)."""
        with self._sperre:
            jetzt = self._uhr()
            frisch = [s for t, s in self._striche if jetzt - t <= HALTBAR_S]
            self._striche = []
            return frisch
