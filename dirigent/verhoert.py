"""Verhörte feste Befehle: "Wideo Modus an", "Stopp Uhr ran", "Tafel unten recht". Die Spracherkennung schreibt, was sie zu hören glaubt; der Satz
klingt dann noch wie der Befehl, steht aber anders da.

Verglichen wird mit den Sätzen, die Morph selbst nennt (hilfe.* in texte.py), einmal nach Buchstaben und einmal nach dem Klang (Kölner
Phonetik). Gemeint ist nur ein kurzer ganzer Satz, und nur, wenn kein anderer Befehl fast gleich nahe liegt. Was sicher harmlos ist und genau gleich
klingt, geht sofort; sonst fragt Morph "Meinten Sie ...?". Im Zweifel geht der Satz an Claude, wie immer.
"""
from __future__ import annotations

import difflib
import functools
import re

from .texte import TEXTE
from .weiche import norm, verstehe

# Umkehrbar und ohne Wirkung nach aussen. Alles, was mehr freigibt (immer zuhören, Persistent, Zahlwörter, Konto) oder beendet, fragt er zuerst
HARMLOS = frozenset({"stoppuhr", "videomodus", "tafel", "denken", "wischen", "vorlesen", "speicher", "kosten", "kontingent", "stimme", "schlaf"})
WOERTER_MAX = 6
NAH, KLAR, ABSTAND = 0.87, 0.9, 0.03
# Klingen wie ein Befehlswort und heissen etwas anderes ("Stumm an" ist das Gegenteil von "Stimme an", "Switch to the app" nicht die API)
ANDERE = frozenset({"stumm", "app", "hätte", "they", "bird", "votes", "quotes", "word", "words", "part", "parts", "beard", "world"})
# Kleine Wörter hört die Erkennung selten falsch, und sie ändern, wovon die Rede ist: "Was hat die gekostet?" fragt nach einer Jacke, nicht nach ihm
KLEINE = frozenset("der die das den dem des dies diese dieser dieses diesen er sie es ihn ihm ihr man wir mein meine dein deine sein seine "
                   "this that these those he she it we my your his her its our their the a an".split())
GLEICH = 0.8  # so ähnlich muss jedes einzelne Wort sein, damit es ohne Nachfrage gilt ("mähr" und "mehr", nie "Teil" und "Tafel")
_LAUT = (("ph", "f"), ("ck", "k"), ("qu", "k"), ("sch", "s"), ("th", "t"), ("dt", "t"), ("tz", "s"), ("ch", "k"), ("x", "ks"))
_ZIFFER = {**dict.fromkeys("bp", "1"), **dict.fromkeys("dt", "2"), **dict.fromkeys("fvw", "3"), **dict.fromkeys("gkqc", "4"), "l": "5", **dict.fromkeys("mn", "6"), "r": "7", **dict.fromkeys("szß", "8")}


def laut(t: str) -> str:
    """So klingt es: Mitlaute in Gruppen, Selbstlaute nur am Wortanfang ("an" und "ein" bleiben verschieden von "zu")."""
    aus = ""
    for wort in t.split():
        for a, b in _LAUT:
            wort = wort.replace(a, b)
        roh = [("0" if i == 0 else "") if c in "aeiouäöüyhj" else _ZIFFER.get(c, "") for i, c in enumerate(wort)]
        aus += "".join(roh)
    return re.sub(r"(\d)\1+", r"\1", aus)


@functools.lru_cache(maxsize=1)
def saetze() -> dict[str, tuple]:
    """Befehlssatz → (Art, Teile), aus der eigenen Hilfe. Sätze mit einem Namen darin (Ordner, Ablauf, Programm) gehören nicht hierher."""
    aus: dict[str, tuple] = {}
    for schluessel, paar in TEXTE.items():
        if not schluessel.startswith(("hilfe.", "warum")):
            continue
        for text in paar:
            for satz in [*re.findall(r"«([^«»]+)»", text), *(text.split("|") if schluessel == "hilfe.liste" else [])]:
                b = verstehe(satz)
                if b.art == "zettel" and b.teile[0] == "weg":  # "Merkzettel lesen" klingt wie "löschen": Löschen schlägt er nie selbst vor
                    continue
                if b.art == "tafel" and b.teile[0] == "das":  # "Mach das grösser" ist ohne Tafel ein gewöhnlicher Satz
                    continue
                if ":" not in satz and len(satz.split()) <= WOERTER_MAX and b.art not in ("frei", "ordner", "ablauf", "oeffnen", "schliessen", "anordnen", "ordnen", "gewohnheit", "dauer", "leer", "chat", "schwarm", "raum", "kopie", "sofort"):
                    aus.setdefault(satz, (b.art, b.teile))
    return aus


def _aehnlich(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _wort_fuer_wort(a: str, b: str) -> list[tuple[str, str]] | None:
    """Die Wörter, in denen sich zwei Sätze unterscheiden; None: Sie haben nicht gleich viele."""
    x, y = a.split(), b.split()
    return [(v, w) for v, w in zip(x, y) if v != w] if len(x) == len(y) else None


def _schlicht(wort: str) -> str:
    return wort.translate(str.maketrans("äöüy", "eoui"))


def meinte(text: str) -> tuple[str, bool] | None:
    """(Befehlssatz, sofort) oder None. text: ohne Weckwort, von verstehe() nicht erkannt."""
    t = norm(text)
    if not 1 <= len(t.split()) <= WOERTER_MAX or len(t) < 5 or re.search(r"\d", t) or ANDERE & set(t.split()):
        return None
    eng, klang, wert = t.replace(" ", ""), laut(t), []
    for satz, was in saetze().items():
        s = norm(satz)
        e = s.replace(" ", "")
        if abs(len(e) - len(eng)) > 4:
            continue
        b, k = _aehnlich(eng, e), _aehnlich(klang, laut(s))
        wert.append((0.55 * b + 0.45 * k, b, k, satz, was))
    if not wert:
        return None
    beste = max(wert)
    if beste[0] < NAH or beste[1] < 0.72 or any(w[0] > beste[0] - ABSTAND for w in wert if w[4] != beste[4]):
        return None
    anders = _wort_fuer_wort(t, norm(beste[3]))
    if anders and any(v in KLEINE or w in KLEINE for v, w in anders):
        return None
    gleich = all(_aehnlich(_schlicht(v), _schlicht(w)) >= GLEICH for v, w in anders or ())
    return beste[3], beste[2] == 1.0 and beste[1] >= KLAR and gleich and beste[4][0] in HARMLOS
