"""War das besser, oder nur Glück? Wer etwas steuert, bekommt mit genau demselben Programm einmal 3 und einmal 9 Punkte.

Eine Runde sind eine oder mehrere Partien. Zwei Dinge lassen sich daran zählen: wie oft er verlor und wie viel er in der gespielten Zeit einsammelte. Wären zwei Fassungen gleich gut, verteilten sich beide nach der Spielzeit
auf sie. Erst was davon so weit abweicht, wie es unter hundert Mal kaum einmal von selbst käme, gilt als Unterschied. Runden mit demselben Programm zählen zusammen: Je mehr er spielte, desto kleinere Unterschiede sieht er.
"""
from __future__ import annotations

import math
from statistics import median

SELTEN = 0.01  # so selten darf es von selbst so kommen, für jede der beiden Zählungen
FAST = 0.8  # so gut im Schnitt genügt, damit von zwei Fassungen, die sich nicht trennen lassen, die neuere gilt: Sie wurde ja aus einem Grund geändert


def mass(v) -> str:
    """Was eine Partie wert ist: stand (die Zahl, die das Spiel zeigt), ziele (selbst gezählt), s (wie lange er durchhielt); leer: hier gibt es keine Partien."""
    p = v.partien[0] if v.partien else None
    return "" if p is None else "stand" if "stand" in p else "ziele" if p.get("ziele") is not None else "s" if v.steuerte else ""


def vergleichbar(a, b) -> bool:
    return bool(mass(a)) and mass(a) == mass(b)


def _einheit(laeufe) -> float:
    """In so grossen Schritten wächst die Anzeige: Hundert Punkte für eine Münze sind ein Ereignis, nicht hundert."""
    mehr = [b - a for v in laeufe for (_, a), (_, b) in zip(v.kurve, v.kurve[1:]) if b > a]
    return max(median(mehr), 1e-9) if mehr else 1.0


def _summe(laeufe, was: str, einheit: float) -> tuple[float, int, int]:
    """(gespielte Sekunden, verlorene Partien, Eingesammeltes)"""
    partien = [p for v in laeufe for p in v.partien]
    return sum(max(p["s"], 0.1) for p in partien), sum(bool(p["warum"]) for p in partien), round(sum(p[was] for p in partien) / einheit) if was != "s" else 0


def _mindestens(k: int, n: int, p: float) -> float:
    """Wie wahrscheinlich landen von n, die mit p hierher fallen, mindestens k hier?"""
    if k <= 0:
        return 1.0
    if n > 3000:  # so viele: die Glockenkurve genügt
        return 0.5 * math.erfc((k - 0.5 - n * p) / math.sqrt(2 * n * p * (1 - p)))
    lp, lq = math.log(p), math.log1p(-p)
    return min(1.0, sum(math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * lp + (n - i) * lq) for i in range(k, n + 1)))


def schnitt(laeufe) -> float:
    """Der Durchschnitt je Partie über alle diese Runden."""
    from .reflexsteuern import im_schnitt
    was = mass(laeufe[0])
    return im_schnitt([p for v in laeufe for p in v.partien], was, 1 if was != "stand" else 2)


def deutlich(a: list, b: list) -> bool:
    """Sind die Runden a besser als b, und zwar mehr, als Zufall erklärt?"""
    was = mass(a[0])
    if schnitt(a) <= schnitt(b):
        return False
    e = _einheit([*a, *b]) if was == "stand" else 1.0
    (ta, da, na), (tb, db, nb) = _summe(a, was, e), _summe(b, was, e)
    anteil = ta / (ta + tb)
    seltener_aus, mehr_geholt = _mindestens(db, da + db, 1 - anteil), _mindestens(na, na + nb, anteil)
    oefter_aus, weniger_geholt = _mindestens(da, da + db, anteil), _mindestens(nb, na + nb, 1 - anteil)
    return min(seltener_aus, mehr_geholt) < SELTEN and min(oefter_aus, weniger_geholt) >= SELTEN
