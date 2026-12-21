"""Bildgrösse für Claude und Umrechnung zwischen Bild und Bildschirm (echte Pixel)."""
from __future__ import annotations

import math
from dataclasses import dataclass

# Grenzen der hohen Auflösung wären 2576 und 4784. 1932 und 2800 lassen 1920x1080 unverändert durch.
MAX_KANTE, MAX_TOKENS = 1932, 2800
# Für die Bildschirmfotos (seit 21.12., [gehirn] bild_tokens): 3440x1440 wird 1708x715 (1586 Kacheln statt 2001 bei 1932x809),
# 1920x1080 wird 1484x835. Weniger Tokens je Bild, und jedes Bild bleibt im Gespräch und wird in jeder Runde mitgelesen.
BILD_TOKENS = 1600
TOKENS_GRENZEN = (400, 4784)


def bild_tokens(wert) -> int:
    """Einstellung [gehirn] bild_tokens, auf vernünftige Grenzen geklemmt; Unsinn gibt die Vorgabe."""
    if isinstance(wert, bool) or not isinstance(wert, (int, float)) or wert != wert:
        return BILD_TOKENS
    return int(min(max(wert, TOKENS_GRENZEN[0]), TOKENS_GRENZEN[1]))


def resized_size(width: int, height: int, max_edge: int = MAX_KANTE, max_tokens: int = MAX_TOKENS) -> tuple[int, int]:
    """Aus der Anthropic-Doku (vision-coordinates), unverändert bis auf die Vorgaben."""
    def fits(w, h):
        return (math.ceil(w / 28) * 28 <= max_edge and math.ceil(h / 28) * 28 <= max_edge
                and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens)
    if fits(width, height):
        return width, height
    if height > width:
        h, w = resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


@dataclass(frozen=True)
class Abbild:
    """Ein Bildschirm und sein verkleinertes Bild."""
    links: int
    oben: int
    breite: int
    hoehe: int
    bild_breite: int
    bild_hoehe: int

    @classmethod
    def von(cls, links: int, oben: int, breite: int, hoehe: int, max_tokens: int = MAX_TOKENS) -> "Abbild":
        return cls(links, oben, breite, hoehe, *resized_size(breite, hoehe, max_tokens=max_tokens))

    def zum_schirm(self, x: float, y: float) -> tuple[int, int]:
        x = min(max(float(x), 0.0), self.bild_breite - 1)
        y = min(max(float(y), 0.0), self.bild_hoehe - 1)
        return (self.links + min(round(x * self.breite / self.bild_breite), self.breite - 1),
                self.oben + min(round(y * self.hoehe / self.bild_hoehe), self.hoehe - 1))

    def zum_bild(self, x: float, y: float) -> tuple[int, int]:
        return (round((x - self.links) * self.bild_breite / self.breite),
                round((y - self.oben) * self.bild_hoehe / self.hoehe))

    def drin(self, x: float, y: float) -> bool:
        return self.links <= x < self.links + self.breite and self.oben <= y < self.oben + self.hoehe
