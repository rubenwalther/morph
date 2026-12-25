"""Was an die Tafel kommt: prüft und ordnet die Angaben von Claude, bevor die Bühne zeichnet.

Claude schreibt nur, was gemeint ist (Knoten und Kanten, Spalten und Zeilen, eine Formel). Hier entsteht daraus, was die Bühne
braucht: gekürzte und umgebrochene Texte, Formeln als Baum, die Lage der Knoten in einem Netz, die natürliche Grösse jeder Form.
Reine Logik, ohne Bildschirm. Grosszügig bei Kleinigkeiten (LaTeX, Markdown, Zahlen als Text), streng nur, wenn sonst nichts
Sinnvolles entstünde: Jede Absage kostet den Nutzer eine Runde Warten.
"""
from __future__ import annotations

import math
import re
import textwrap
from itertools import pairwise

from .formel import EM, HOCH, baum, flach, ohne_dollar
from .formel import mass as formelmass
from .gelaende import Auflage, FlaechenFehler
from .rechnen import GROSS, AusdruckFehler, kurve, sichtbar

INHALT = ("matrix", "matrixprodukt", "formel", "kasten", "graph", "tabelle", "liste", "balken", "anteile", "zeitstrahl", "netz", "feld", "skizze", "modell", "code", "abbildung")
FARBEN = ("mint", "gelb", "rot", "blau", "weiss")  # Magenta gehört dem Nutzer
TEILE = ("linie", "pfeil", "kreis", "vieleck", "rechteck", "punkt", "bogen", "text")
KOERPER = {"quader": 2, "kugel": 1, "zylinder": 2, "drehkoerper": 2, "ring": 1, "platte": 3, "rohr": 2, "feder": 2, "schaufeln": 2, "zahnrad": 2, "flaeche": 2, "linie": 2, "pfeil": 2, "punkt": 1}  # im Modell; so viele punkte braucht jeder
ECKEN = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
MATRIX_MAX, PRODUKT_MAX = 12, 4
ALIAS = {"kasten": "quader", "rechteck": "quader", "kegel": "zylinder", "kreis": "kugel", "vieleck": "platte", "bogen": "rohr"}  # so darf ein Körper auch heissen
DREIECKE_MAX, MODELL_TEILE = 1_000_000, 90  # so viele Teile darf ein Modell haben, wenn einzelne genauer ausgebaut sind


class TafelFehler(ValueError):
    pass


# -- Umfärben auf Zuruf ("Mach die Hefe rot"), ohne Claude --------------------------------------------------------------------------------
FARBWORT = {"rot": "rot", "red": "rot", "blau": "blau", "blue": "blau", "gelb": "gelb", "yellow": "gelb", "orange": "gelb", "grün": "mint", "green": "mint", "mint": "mint", "türkis": "mint", "turquoise": "mint", "weiss": "weiss", "weiß": "weiss", "white": "weiss"}
ERSATZ = {"lila": "blau", "violett": "blau", "purple": "blau", "violet": "blau", "rosa": "rot", "pink": "rot", "magenta": "rot", "braun": "gelb", "brown": "gelb", "gold": "gelb", "grau": "weiss", "gray": "weiss", "grey": "weiss", "silber": "weiss"}  # hat die Tafel nicht: die nächste
_F, _FUELL, _ART = rf"(?P<f>{'|'.join([*FARBWORT, *ERSATZ])})", r"(?:(?:bitte|mal|doch|jetzt|in|ganz|please|lieber|wieder)\s+)*", r"(?:den|die|das|dem|der|the)"
_WAS, _ENDE = r"(?P<was>(?!(?:es|das|die|den|ihn|sie|it|this|that|alles|everything)\b)[\wäöüß][\wäöüß ]{1,38}?)", r"(?:\s+(?:an|ein|färben|machen|anmalen|haben|bitte|please|sein|werden))*$"
_TU = r"(?:(?:mach|mache|färb|färbe|mal|male|make|paint|color|colour|turn)\s+(?:(?:mir|bitte|mal|doch|jetzt)\s+)*|(?:kannst|könntest)\s+du\s+(?:(?:mir|bitte|mal)\s+)*|(?:can|could)\s+you\s+(?:please\s+)?(?:make|paint|color|colour|turn)\s+|ich\s+(?:will|möchte|hätte\s+gern)\s+)"
FARBSAETZE = tuple(re.compile(m) for m in (
    rf"^{_TU}(?:(?:{_ART}\s+)?(?:es|das|ding|teil|it|this|that|thing)\s+)?{_FUELL}{_F}\s+{_FUELL}(?:und\s+zwar\s+)?{_ART}\s+{_WAS}(?:\s+(?:bitte|please))*$",  # "Mach das Ding rot, bitte. Den Hefe-Teil."
    rf"^{_TU}(?:{_ART}\s+)?{_WAS}\s+{_FUELL}{_F}{_ENDE}",
    rf"^(?:{_ART}\s+)?{_WAS}\s+(?:soll(?:te)?|muss|should|must)\s+(?:be\s+)?{_FUELL}{_F}{_ENDE}",
    rf"^{_ART}\s+{_WAS}\s+{_FUELL}{_F}{_ENDE}"))


def farbwunsch(t: str) -> tuple[str, str, str] | None:
    """(was, Farbe der Tafel, sein Wort dafür, wenn es sie dort nicht gibt) aus einem Satz (weiche.norm). Ob an der Tafel etwas so heisst, prüft werkzeuge.faerbbar."""
    if re.search(r"\b(?:war|ist|sind|hat|is|was|are|welche\w*|warum|wieso)\b", t):
        return None
    for muster in FARBSAETZE:
        if m := muster.match(t):
            was = re.sub(rf"^{_ART}\s+", "", m["was"])
            if re.search(rf"\b{_ART}\b", was):  # "Schreib Anna, die Hefe soll rot sein"
                return None
            return was, FARBWORT.get(m["f"]) or ERSATZ[m["f"]], m["f"] if m["f"] in ERSATZ else ""
    return None


# -- Texte ---------------------------------------------------------------------------------------------------------------
def sauber(text, hoechstens: int = 60) -> str:
    """Ein kurzer Text für Kästen, Tabellen und Schilder: ohne Markdown und LaTeX, höchstens so lang."""
    t = str(text)[:600]
    if re.search(r"\\[A-Za-z{|]", t):
        t = flach(baum(t))
    t = ohne_dollar(t)
    for a, b in (("<=>", "⇔"), ("=>", "⇒"), ("->", "→"), ("<=", "≤"), (">=", "≥")):
        t = t.replace(a, b)
    t = re.sub(r"(?<![\dnkm)])!=(?!=)", "≠", re.sub(r"(?<=[\dnkm)])!=(?!=) ?", "! = ", t))  # n!=6 ist eine Fakultät, x!=0 nicht
    t = re.sub(r"\*\*|__|`+|^\s*(?:[-*•]|#+)\s+", "", t)
    t = re.sub(r"\^(?:\{([0-9n+\-−]+)\}|([+\-−]?[0-9]+|n))", lambda m: (m[1] or m[2]).translate(str.maketrans(HOCH)), t)
    t = "".join(c for c in t if c.isprintable() or c in "\u200d\ufe0f")  # beides hält zusammengesetzte Emojis zusammen
    t = re.sub(r"\s+", " ", t).strip()
    return t if len(t) <= hoechstens else t[:hoechstens - 1].rstrip() + "…"


def symbol(text) -> str:
    """Ein einzelnes Emoji; Wörter und Buchstaben sind keins."""
    t = "".join(str(text or "").split())[:8]
    return t if t and not re.search(r"[A-Za-z0-9<>&]", t) and any(ord(c) > 0x2000 for c in t) else ""


def umbruch(text: str, breite: int, zeilen: int) -> list[str]:
    """Bricht auf möglichst wenige, möglichst gleich lange Zeilen um; höchstens `zeilen`."""
    if len(text) <= breite:
        return [text] if text else []
    for n in range(2, zeilen + 1):
        for b in range(max(len(text) // n - 1, 4), breite + 1):
            z = textwrap.wrap(text, b, break_long_words=False)
            if len(z) <= n and max(map(len, z)) <= breite:
                return z
    z = _getrennt(text, breite)
    return z if len(z) <= zeilen else [*z[:zeilen - 1], z[zeilen - 1].rstrip(TRENN)[:breite - 1].rstrip() + "…"]


TRENN = "\u2010"  # der Trennstrich, den erst der Umbruch setzt. Er sieht aus wie jeder andere (tafel.js), und `zeilentext` macht aus den Zeilen wieder das Wort
# Damit beginnt eine Silbe: alle Mitlaute vor dem Selbstlaut, die man zusammen spricht, sonst nur der letzte. "ck", "tz" und "ch" gehören zusammen (Entwick-ler, Netz-werk, Nach-richt).
# Nach der Endung mit Fugen-s endet ein Teil eines zusammengesetzten Worts, dort trennt man am liebsten
_SILBE = re.compile(r"(?:sch[lmnrw]?|spl|s[pt]r?|sh|pf[lr]?|[bfgp][lr]|(?<!c)k[lr]|[dt]r|ch|ph|th|qu|kn|gn|(?<!t)zw|ck|[bcdfghjklmnpqrstvwxzß])(?=[aeiouyäöüéèà])", re.I)
_FUGE = re.compile(r"(?<=ungs|eits|afts|ions|täts|ings|tums)(?=\w)", re.I)


def _trennstelle(wort: str, breite: int) -> int:
    """Wo man ein Wort trennt, damit sein Anfang samt Strich in die Zeile passt; 0: nirgends (eine Adresse bekommt keinen Strich, der nicht zu ihr gehört)."""
    if re.search(r"[/\\@_]|\.\w", wort):
        return 0
    fugen = [m.start() for m in _FUGE.finditer(wort)]
    silben = [m.start() for a, b in pairwise([0, *fugen, len(wort)]) for m in _SILBE.finditer(wort, a, b) if m.start() > a]
    unklar = [s for s in silben if wort[s:s + 2].lower() in ("st", "sh")]  # Schnitt-stelle, aber Fens-ter; friend-ship, aber Kreis-haus: nur, wenn es sonst nirgends geht
    for wahl in ([s for s in fugen if s > breite * 0.6], [s for s in silben if s not in unklar], unklar, fugen):
        if gut := [s for s in wahl if 3 <= s < min(breite, len(wort) - 2) and re.search(r"[aeiouyäöü]", wort[:s], re.I)]:
            return max(gut)
    return 0


def _getrennt(text: str, breite: int) -> list[str]:
    """Wie textwrap, nur wird ein Wort, das breiter ist als die Zeile, zwischen zwei Silben getrennt statt irgendwo zerschnitten."""
    aus: list[str] = []
    for wort in text.split():
        for i, w in enumerate(re.findall(r"\S+?-(?=\w)|\S+", wort)):  # an einem Bindestrich darf es weitergehen
            naht = " " if aus and not i else ""
            if aus and len(aus[-1]) + len(naht) + len(w) <= breite:
                aus[-1] += naht + w
                continue
            if aus and len(w) > breite and (s := _trennstelle(w, breite - len(aus[-1]) - len(naht))):
                aus[-1] += naht + w[:s] + TRENN
                w = w[s:]
            while len(w) > breite:
                s = _trennstelle(w, breite)
                aus.append(w[:s] + TRENN if s else w[:breite])
                w = w[s or breite:]
            aus.append(w)
    return aus


def zeilentext(zeilen: list[str]) -> str:
    """Umgebrochene Zeilen wieder als ein Text."""
    return " ".join(zeilen).replace(TRENN + " ", "")


def kastentext(text: str) -> list[str]:
    """Zeilen für einen Merksatz: lieber breit als hoch; Code bricht nach jedem Strichpunkt."""
    if text.endswith(";") and "; " in text:
        return [z[:34] for z in re.split(r"(?<=;) ", text)[:4]]
    for zeilen, breite in ((1, 24), (2, 27), (3, 30)):
        for b in range(8, breite + 1):
            z = textwrap.wrap(text, b, break_long_words=False)
            if len(z) <= zeilen and max(map(len, z), default=0) <= breite:
                return z
    return umbruch(text, 34, 4)


def zahltext(werte: list[float], einheit: str) -> list[tuple[int, str]]:
    """(Nachkommastellen, Text) je Wert: Geld überall gleich genau, sonst jede Zahl, wie sie ist."""
    def stellen(v: float) -> int:
        return next(n for n in (0, 1, 2) if n == 2 or abs(round(v, n) - v) < 1e-9)
    alle = [stellen(v) for v in werte]
    if re.match(r"(?i)(chf|fr\.?|eur|usd|gbp|[€$£])", einheit) and max(alle, default=0):
        alle = [2] * len(werte)
    dahinter = "" if not einheit else "%" if einheit == "%" else " " + einheit
    return [(n, f"{v:,.{n}f}".replace(",", "’") + dahinter) for v, n in zip(werte, alle)]


# -- Netze: Lage der Knoten und Wege der Kanten, alles in Schriftgrössen -----------------------------------------------------
def _knotenmass(k: dict) -> tuple[float, float]:
    b = max([len(z) for z in k["zeilen"]] or [1]) * EM + 1.7
    return max(b, 3.2), max(len(k["zeilen"]), 0 if k["symbol"] else 1) * 1.3 + (1.75 if k["symbol"] else 0) + 1.0


def _schichten(n: int, kanten: list[tuple[int, int]]) -> list[int]:
    """Schicht je Knoten (längster Weg); Kanten, die einen Kreis schliessen, zählen nicht."""
    nach: list[list[int]] = [[] for _ in range(n)]
    for a, b in kanten:
        nach[a].append(b)
    zustand, vorwaerts = [0] * n, []

    def geh(a: int) -> None:
        zustand[a] = 1
        for b in nach[a]:
            if zustand[b] != 1:
                vorwaerts.append((a, b))
                if not zustand[b]:
                    geh(b)
        zustand[a] = 2
    for a in range(n):
        if not zustand[a]:
            geh(a)
    tiefe = [0] * n
    for _ in range(n):
        for a, b in vorwaerts:
            tiefe[b] = max(tiefe[b], tiefe[a] + 1)
    return tiefe


def _netzlage(knoten: list[dict], kanten: list[tuple[int, int]], art: str, worte: dict | None = None) -> list[tuple[float, float]]:
    """Mitte je Knoten. `worte`: Breite der Beschriftung je Kante, damit zwischen den Kästen Platz dafür ist. art "hoch" und "quer" (einteilung.py): dasselbe
    für eine schmale oder eine breite Tafel, von oben nach unten oder von links nach rechts. "eng2", "eng3": eine Kette in so vielen Spalten hin und her, ein Kreislauf in zwei oder
    ("eng1") in einer, mit einem Bogen zurück: für eine kleine Tafel am Rand."""
    lauf, art = (art, "") if art in ("hoch", "quer", "eng1", "eng2", "eng3") else ("", art)
    worte = {frozenset(k): b for k, b in (worte or {}).items()}

    def luecke(as_, bs, mindestens: float) -> float:
        return max([mindestens] + [min(worte.get(frozenset((a, b)), 0) + 1.5, 11) for a in as_ for b in bs if worte.get(frozenset((a, b)))])
    n, mass = len(knoten), [_knotenmass(k) for k in knoten]
    aus, ein = [0] * n, [0] * n
    for a, b in kanten:
        aus[a] += 1
        ein[b] += 1
    ring = n >= 3 and len(kanten) == n and all(x == 1 for x in aus + ein)
    if art not in ("reihe", "kreis", "baum"):
        kette = len(kanten) == n - 1 and max(aus + ein, default=0) <= 1
        art = "kreis" if ring else "reihe" if kette or not kanten else "schichten"
    if art == "kreis" and lauf[:3] == "eng":  # zwei Spalten: rechts hinunter, links wieder herauf
        folge = [0]
        while ring and len(folge) < n:
            folge.append(next(b for a, b in kanten if a == folge[-1]))
        folge += [i for i in range(n) if i not in folge]
        if lauf == "eng1":
            lage, y = [(0.0, 0.0)] * n, 0.0
            for i in folge:
                lage[i] = (0.0, y + mass[i][1] / 2)
                y += mass[i][1] + (3.0 if worte else 2.4)
            return lage
        rechts, links = folge[1:n // 2 + 1], [folge[0], *folge[:n // 2:-1]]
        breit, hoch = max(m[0] for m in mass), max(m[1] for m in mass) + 2.4
        weit, ganz = breit + min(max([3.0, *(b + 1.2 for b in worte.values())]), 7.0), (max(len(rechts), len(links)) - 1) * hoch
        return [next(((x, ganz * q.index(i) / max(len(q) - 1, 1)) for x, q in ((0.0, links), (weit, rechts)) if i in q)) for i in range(n)]
    if art == "kreis" and n >= 3:
        folge = [0]
        while ring and len(folge) < n:  # in der Reihenfolge der Pfeile, im Uhrzeigersinn
            weiter = next(b for a, b in kanten if a == folge[-1])
            if weiter in folge:
                break
            folge.append(weiter)
        folge += [i for i in range(n) if i not in folge]
        bm, hm = max(m[0] for m in mass), max(m[1] for m in mass)
        rx, ry = max(bm * n / 5.2, bm * 0.95 + 1.6, 6.0), max(hm * n / 5.2, hm * 1.05 + 1.2, 4.6)
        if n % 2:  # unten liegen zwei nebeneinander: Das Wort dazwischen braucht Platz
            rx = max(rx, (bm + max(worte.values(), default=0) + 1.4) / (2 * math.sin(math.pi / n)))
        lage = [(0.0, 0.0)] * n
        for i, k in enumerate(folge):
            w = -math.pi / 2 + 2 * math.pi * i / n
            lage[k] = (rx * math.cos(w), ry * math.sin(w))
        return lage
    if art == "reihe":
        folge, start = [], [i for i in range(n) if not ein[i]] or [0]
        offen = start + [i for i in range(n) if i not in start]
        while offen:
            i = offen.pop(0)
            if i in folge:
                continue
            folge.append(i)
            offen = [b for a, b in kanten if a == i and b not in folge] + offen
        if lauf == "hoch":
            lage, y = [(0.0, 0.0)] * n, 0.0
            for i in folge:
                lage[i] = (0.0, y + mass[i][1] / 2)
                y += mass[i][1] + (3.0 if worte else 2.4)
            return lage
        abstand = [luecke([a], [b], 3.4) for a, b in zip(folge, folge[1:])]
        ganz = sum(mass[i][0] for i in folge) + sum(abstand)
        reihen = math.ceil(n / int(lauf[3])) if lauf[:3] == "eng" else 1 if ganz <= 50 or lauf == "quer" else 2 if ganz <= 105 else 3
        je = math.ceil(n / reihen)
        spalte = [mass[i][0] for i in folge]
        weite = abstand if reihen == 1 else [max(abstand)] * (je - 1)
        # in Schlangenlinie: die zweite Reihe läuft zurück, der Pfeil geht einfach nach unten
        stufen, lage, y = [folge[r * je:(r + 1) * je] for r in range(reihen)], [(0.0, 0.0)] * n, 0.0
        if reihen > 1:
            spalte = [max([mass[r[s if q % 2 == 0 else je - 1 - s]][0] for q, r in enumerate(stufen) if (s if q % 2 == 0 else je - 1 - s) < len(r)] or [3.2]) for s in range(je)]
        for q, r in enumerate(stufen):
            hoch = max(mass[i][1] for i in r)
            for p, i in enumerate(r):
                s = p if q % 2 == 0 else je - 1 - p
                lage[i] = (sum(spalte[:s]) + sum(weite[:s]) + spalte[s] / 2, y + hoch / 2)
            y += hoch + 2.6
        return lage
    tiefe = _schichten(n, kanten)
    ebenen: list[list[int]] = [[i for i in range(n) if tiefe[i] == t] for t in range(max(tiefe) + 1)]
    for mal in range(6):  # jeder Knoten zur Mitte seiner Nachbarn: weniger Kreuzungen
        ordnung = ebenen if mal % 2 == 0 else ebenen[::-1]
        for vor, jetzt in zip(ordnung, ordnung[1:]):
            platz, bisher = {k: i / max(len(vor) - 1, 1) for i, k in enumerate(vor)}, {k: i / max(len(jetzt) - 1, 1) for i, k in enumerate(jetzt)}

            def mitte(k: int) -> float:
                nah = [platz[a if b == k else b] for a, b in kanten if (b == k and a in platz) or (a == k and b in platz)]
                return sum(nah) / len(nah) if nah else bisher[k]
            jetzt.sort(key=mitte)
    # von oben nach unten oder von links nach rechts: was besser in ein Querformat passt
    def lege(quer: bool) -> tuple[list, float, float]:
        laengs, breit = [], []
        for e in ebenen:
            breit.append(sum(mass[i][1 if quer else 0] for i in e) + (1.4 if quer else 1.8) * (len(e) - 1))
            laengs.append(max(mass[i][0 if quer else 1] for i in e))
        lage, y = [(0.0, 0.0)] * n, 0.0
        for nr, (e, b, h) in enumerate(zip(ebenen, breit, laengs)):
            x = -b / 2
            for i in e:
                m = mass[i][1 if quer else 0]
                lage[i] = (y + h / 2, x + m / 2) if quer else (x + m / 2, y + h / 2)
                x += m + (1.4 if quer else 1.8)
            danach = [i for spaeter in ebenen[nr + 1:nr + 2] for i in spaeter]
            y += h + (luecke(e, danach, 4.2) if quer else 3.3 if worte else 2.6)
        return lage, (y if quer else max(breit)), (max(breit) if quer else y)
    varianten = [lege(False), lege(True)]
    if lauf:
        return varianten[lauf == "quer"][0]
    if art == "baum":
        return varianten[0 if varianten[0][1] <= 54 else 1][0]
    return min(varianten, key=lambda v: abs(math.log(v[1] / max(v[2], 0.1) / 2.1)) + max(v[1] - 54, 0) / 10 + max(v[2] - 24, 0) / 6)[0]


def _rand(mitte, mass, ziel) -> tuple[float, float]:
    """Wo die Linie von der Mitte zum Ziel den Kasten verlässt, mit etwas Luft."""
    dx, dy = ziel[0] - mitte[0], ziel[1] - mitte[1]
    if not dx and not dy:
        return mitte
    t = min((mass[0] / 2 + 0.3) / abs(dx) if dx else 9e9, (mass[1] / 2 + 0.3) / abs(dy) if dy else 9e9)
    return mitte[0] + dx * t, mitte[1] + dy * t


def _hin_und_her(kanten: list[dict]) -> bool:
    """Drei oder mehr Nachrichten zwischen denselben zweien: Das ist ein Gespräch, kein Ablauf."""
    paare = [frozenset((k["von"], k["nach"])) for k in kanten if k["von"] != k["nach"]]
    return bool(paare) and max(map(paare.count, paare)) >= 3


def _gespraech(knoten: list[dict], kanten: list[dict]) -> dict:
    """Wer sagt wem was: die Beteiligten oben nebeneinander, darunter die Nachrichten der Reihe nach (Sequenzdiagramm)."""
    kanten = [k for k in kanten if k["von"] != k["nach"]]
    mass, kopf = [_knotenmass(k) for k in knoten], max(_knotenmass(k)[1] for k in knoten)
    abstand = [max((mass[i][0] + mass[i + 1][0]) / 2 + 1.4, 7.0) for i in range(len(knoten) - 1)]
    for k in kanten:
        a, b = sorted((k["von"], k["nach"]))
        fehlt = len(k["text"]) * EM * 0.86 + 1.6 - sum(abstand[a:b])
        for i in range(a, b) if fehlt > 0 else ():
            abstand[i] += fehlt / (b - a)
    x = [mass[0][0] / 2 + sum(abstand[:i]) for i in range(len(knoten))]
    ende = kopf + 1.9 * len(kanten) + 1.0
    wege = []
    for n, k in enumerate(kanten):
        a, b, y = x[k["von"]], x[k["nach"]], kopf + 1.9 * (n + 1)
        vz = 1 if b > a else -1
        p, q = [round(a + 0.15 * vz, 3), round(y, 3)], [round(b - 0.2 * vz, 3), round(y, 3)]
        wege.append({"a": p, "b": q, "c": [round((p[0] + q[0]) / 2, 3), round(y, 3)], "text": k["text"], "von": k["von"], "nach": k["nach"],
                     **({"tx": round((a + b) / 2, 3), "ty": round(y - 0.68, 3), "tb": round(abs(b - a) - 0.6, 3)} if k["text"] else {})})
    return {"b": round(x[-1] + mass[-1][0] / 2, 3), "h": round(ende, 3), "wege": wege, "faeden": [[round(v, 3), round(kopf, 3), round(ende, 3)] for v in x],
            "kaesten": [{**k, "l": round(v - m[0] / 2, 3), "o": round(kopf - m[1], 3), "b": round(m[0], 3), "h": round(m[1], 3)} for k, v, m in zip(knoten, x, mass)]}


def netz(knoten: list[dict], kanten: list[dict], art: str) -> dict:
    """Fertige Zeichnung in Schriftgrössen, linke obere Ecke bei 0,0: Kästen und Pfeile mit Biegung und Platz für ihre Wörter."""
    if art == "gespraech" or (art not in ("reihe", "kreis", "baum") and len(knoten) <= 5 and _hin_und_her(kanten)):
        return _gespraech(knoten, kanten)
    zusammen: dict = {}
    for k in kanten:  # zweimal derselbe Pfeil: einer mit beiden Wörtern
        texte = zusammen.setdefault((k["von"], k["nach"]), [])
        if k["text"] and k["text"] not in texte:
            texte.append(k["text"])
    kanten = [{"von": a, "nach": b, "text": sauber(", ".join(t), 34)} for (a, b), t in zusammen.items()]
    paare = list(zusammen)
    worte = {(k["von"], k["nach"]): len(k["text"]) * EM * 0.8 for k in kanten if k["text"]}
    lage, mass = _netzlage(knoten, [p for p in paare if p[0] != p[1]], art, worte), [_knotenmass(k) for k in knoten]
    kasten = [(x - b / 2, y - h / 2, x + b / 2, y + h / 2) for (x, y), (b, h) in zip(lage, mass)]
    mx, my = sum(x for x, _ in lage) / len(lage), sum(y for _, y in lage) / len(lage)
    wege, belegt = [], [tuple(k) for k in kasten]

    def punkt(a, c, b, t):
        return tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * r for p, q, r in zip(a, c, b))
    for (i, j), k in zip(paare, kanten):
        if i == j:
            continue
        rund = art == "kreis" or (len(knoten) >= 3 and len(set(paare)) == len(knoten) and len({a for a, _ in paare}) == len(knoten) and len({b for _, b in paare}) == len(knoten))
        beste, wenig = None, 1e9
        for biegung in ((0.0, 0.7, -0.7, 0.9, -0.9, 1.2) if art == "eng1" else (0.16, 0.0, -0.16, 0.3) if rund else (0.0, 0.14, -0.14, 0.28, -0.28, 0.45, -0.45)):
            if (j, i) in paare and biegung == 0:
                biegung = 0.14  # hin und zurück: zwei Bögen statt einer Linie mit zwei Spitzen
            (ax, ay), (bx, by) = lage[i], lage[j]
            dx, dy = bx - ax, by - ay
            vz = 1.0
            if rund:  # nach aussen, weg von der Mitte
                vz = 1.0 if ((ax + bx) / 2 - mx) * dy - ((ay + by) / 2 - my) * dx > 0 else -1.0
            c = ((ax + bx) / 2 + dy * biegung * vz, (ay + by) / 2 - dx * biegung * vz)
            a, b = _rand(lage[i], mass[i], c), _rand(lage[j], mass[j], c)
            proben = [punkt(a, c, b, t / 12) for t in range(1, 12)]
            stoss = sum(1 for q, (l, o, r, u) in enumerate(kasten) if q not in (i, j) for x, y in proben if l - 0.2 < x < r + 0.2 and o - 0.2 < y < u + 0.2)
            stoss += 0.5 * max(-3 + sum(1 for w in wege for t in range(1, 8) for x, y in proben[3:8] if math.dist((x, y), punkt(w["a"], w["c"], w["b"], t / 8)) < 0.5), 0)  # kreuzen ist erlaubt, aufeinander laufen nicht
            preis = stoss * 3 + abs(biegung) * 2
            if preis < wenig:
                beste, wenig = (a, c, b), preis
        a, c, b = beste
        wege.append({"a": a, "b": b, "c": c, "text": k["text"], "von": i, "nach": j})
    for weg in wege:  # erst alle Pfeile, dann die Wörter: Jedes sucht sich den Platz, an dem kein Pfeil liegt
        a, b, c = weg["a"], weg["b"], weg["c"]
        if weg["text"]:
            tb, best, wenig = len(weg["text"]) * EM * 0.8 + 0.5, None, 1e9
            for t in (0.5, 0.42, 0.58, 0.34, 0.66):
                px, py = punkt(a, c, b, t)
                nx, ny = b[1] - a[1], a[0] - b[0]
                laenge = math.hypot(nx, ny) or 1
                for s in (1, -1):
                    for weit in (0.75, 1.15):
                        x, y = px + nx / laenge * s * (weit + tb / 2 * abs(nx) / laenge), py + ny / laenge * s * weit
                        r = (x - tb / 2, y - 0.55, x + tb / 2, y + 0.55)
                        preis = sum(max(0, min(r[2], q[2]) - max(r[0], q[0])) * max(0, min(r[3], q[3]) - max(r[1], q[1])) for q in belegt) * 6
                        preis += sum(1 for w in wege for n in range(1, 10) for q in [punkt(w["a"], w["c"], w["b"], n / 10)] if r[0] < q[0] < r[2] and r[1] < q[1] < r[3])
                        preis += abs(t - 0.5) + (weit - 0.75) - 0.04 * math.dist((x, y), (mx, my))  # lieber aussen als zwischen den Pfeilen
                        if preis < wenig:
                            best, wenig = r, preis
            weg |= {"tx": (best[0] + best[2]) / 2, "ty": (best[1] + best[3]) / 2, "tb": tb}
            belegt.append(best)
    alle = belegt + [(min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)) for w in wege
                     for q in [[punkt(w["a"], w["c"], w["b"], t / 8) for t in range(9)]]]
    l, o, r, u = (f(q[i] for q in alle) for i, f in enumerate((min, min, max, max)))
    schieb = lambda p: [round(p[0] - l, 3), round(p[1] - o, 3)]  # noqa: E731
    return {"b": round(r - l, 3), "h": round(u - o, 3),
            "kaesten": [{**k, "l": round(q[0] - l, 3), "o": round(q[1] - o, 3), "b": round(m[0], 3), "h": round(m[1], 3)} for k, q, m in zip(knoten, kasten, mass)],
            "wege": [{**w, "a": schieb(w["a"]), "b": schieb(w["b"]), "c": schieb(w["c"]), **({"tx": round(w["tx"] - l, 3), "ty": round(w["ty"] - o, 3)} if w["text"] else {})}
                     for w in wege]}


# -- jede Form ------------------------------------------------------------------------------------------------------------
def zelle(text) -> str:
    return re.sub(r"\s+", " ", sauber(text, 60)).strip()[:14]


def produkt(a: list, b: list) -> list:
    """Matrixprodukt, gerundet gegen Reste wie 1.9000000000000001."""
    return [[round(sum(x * y for x, y in zip(zeile, spalte)), 10) for spalte in zip(*b)] for zeile in a]


def _spalten(zeilen) -> float:
    return sum(max(0.55, *(len(str(z[j])) * 0.52 for z in zeilen)) for j in range(len(zeilen[0]))) + 0.95 * (len(zeilen[0]) - 1) + 1.24


def _werte(f: dict, hoechstens: int, mit_zahl: bool) -> list[dict]:
    aus = []
    if len(f.get("werte", [])) > hoechstens:
        raise TafelFehler(f"{f['form']}: höchstens {hoechstens} werte, sonst wird es unlesbar; Kleines zusammenfassen")
    for w in f.get("werte", []):
        zahl = w.get("wert")
        if mit_zahl and (zahl is None or not abs(zahl) < GROSS):
            raise TafelFehler(f"{f['form']}: jeder Eintrag in werte braucht wert als Zahl")
        aus.append({"name": sauber(w.get("name", ""), 40), "text": sauber(w.get("text", ""), 60), "symbol": symbol(w.get("symbol")), "wert": zahl or 0,
                    **({"farbe": w["farbe"]} if "farbe" in w else {})})
    if not aus:
        raise TafelFehler(f"{f['form']} braucht werte, zum Beispiel [{{name: \"Miete\", wert: 1200}}]")
    return aus


def bereite(f: dict) -> dict:
    """Eine Form, geprüft und fertig zum Zeichnen; bei Tafel-Formen dazu "mass": Breite und Höhe in Schriftgrössen und die
    Schriftgrösse, die gut aussieht."""
    form, text = f["form"], sauber(f.get("text", ""), 90 if f["form"] == "kasten" else 60)
    g = {"form": form, "text": text, **{k: f[k] for k in ("x", "y", "x2", "y2", "farbe", "name", "punkte") if k in f}}
    if any(not abs(g[k]) < 1e9 for k in ("x", "y", "x2", "y2") if k in g):
        raise TafelFehler(f"{form}: Koordinaten sind Pixel im Bild")
    if form not in INHALT:
        return g
    titel = 1.7 if text else 0  # Überschrift über der Form
    if form == "code":
        return g | _code(f) | {"text": ""}
    if form == "formel":
        b = baum(f.get("text", ""))
        if not b:
            raise TafelFehler("formel braucht text")
        w, auf, ab = formelmass(b)
        g |= {"baum": b, "mass": (max(w, 1.0), auf + ab + 0.35, 32)}
    elif form == "kasten":
        s = symbol(f.get("symbol"))
        if not text and not s:
            raise TafelFehler("kasten braucht text")
        k = {"zeilen": kastentext(text), "symbol": s}
        b, h = _knotenmass(k)
        g |= {**k, "mass": (max(b + 0.6, 6), max(h, 2.6), 26)}
    elif form == "matrix":
        zeilen = [[zelle(z) for z in zeile] for zeile in f.get("zeilen", [])]
        if not zeilen or not zeilen[0] or len(zeilen[0]) > MATRIX_MAX or any(len(z) != len(zeilen[0]) for z in zeilen):
            raise TafelFehler(f"matrix braucht zeilen, alle gleich lang, höchstens {MATRIX_MAX} mal {MATRIX_MAX}")
        g |= {"zeilen": zeilen, "trennung": f.get("trennung", 0), "mass": (_spalten(zeilen) + (len(text) * 0.52 + 0.4 if text else 0), len(zeilen) * 1.5 + 0.3, 30)}
    elif form == "matrixprodukt":
        a, b = f.get("a", []), f.get("b", [])
        if any(not abs(v) < 1e9 for z in (*a, *b) for v in z):
            raise TafelFehler("matrixprodukt: Zahlen unter einer Milliarde")
        if not a or not b or not a[0] or not b[0] or max(len(a[0]), len(b[0])) > PRODUKT_MAX or any(len(z) != len(a[0]) for z in a) or any(len(z) != len(b[0]) for z in b):
            raise TafelFehler(f"matrixprodukt braucht a und b, Zeilen gleich lang, höchstens {PRODUKT_MAX} mal {PRODUKT_MAX}")
        if len(a[0]) != len(b):
            raise TafelFehler(f"a hat {len(a[0])} Spalten, b hat {len(b)} Zeilen: so gibt es kein Produkt")
        c = produkt(a, b)
        breite = sum(_spalten([[f"{v:g}" for v in z] for z in m]) for m in (a, b, c)) + 2.6
        g |= {"a": a, "b": b, "c": c, "mass": (max(breite, 12.5), max(len(a), len(b)) * 1.5 + 2.4 + (0.9 if text else 0), 34)}
    elif form == "graph":
        kurven, bereich = [], lambda k: (k["ausdruck"], k.get("von", -5), k.get("bis", 5))
        try:
            hoehen = [h for k in f.get("kurven", []) for h in (sichtbar(*bereich(k)) if k.get("ausdruck") else (p[1] for p in k.get("punkte", []) if len(p) == 2))] + [m["y"] for m in f.get("marken", [])]
            stuecke_je = [kurve(*bereich(k), feld=(min(hoehen), max(hoehen))) if k.get("ausdruck") else [k.get("punkte", [])] for k in f.get("kurven", [])]
        except AusdruckFehler as e:
            raise TafelFehler(f"graph: {e}") from None
        for k, stuecke in zip(f.get("kurven", []), stuecke_je):
            punkte = not k.get("ausdruck")
            kurven.append({"stuecke": stuecke, "punkte": punkte, "linie": not punkte or k.get("verbunden", not any(q.get("ausdruck") for q in f["kurven"])) is True, "text": sauber(k.get("text", ""), 30), "flaeche": k.get("flaeche") is True, **({"farbe": k["farbe"]} if "farbe" in k else {})})
        if not kurven or any(not k["stuecke"] or any(len(s) < 2 or any(len(p) != 2 for p in s) for s in k["stuecke"]) for k in kurven):
            raise TafelFehler("graph braucht kurven mit ausdruck, von und bis oder je mindestens zwei punkte [x, y]")
        marken = [{"x": m["x"], "y": m["y"], "text": sauber(m.get("text", ""), 30)} for m in f.get("marken", [])]
        if any(not abs(v) < GROSS for k in kurven for s in k["stuecke"] for p in s for v in p) or any(not abs(m[k]) < GROSS for m in marken for k in ("x", "y")):
            raise TafelFehler("graph: Werte unter einer Milliarde")
        g |= {"kurven": kurven, "marken": marken, "x_name": sauber(f.get("x_name", ""), 22), "y_name": sauber(f.get("y_name", ""), 22), "mass": (24, 16.5, 20)}
    elif form == "tabelle":
        if len(f.get("zeilen", [])) > 12 or any(len(z) > 8 for z in f.get("zeilen", [])):
            raise TafelFehler("tabelle: höchstens 12 Zeilen und 8 Spalten")
        roh = [[sauber(z, 60) for z in zeile] for zeile in f.get("zeilen", [])]
        roh = [z for z in roh if any(z)]
        if len(roh) < 2:
            raise TafelFehler("tabelle braucht zeilen: zuerst die Kopfzeile, dann mindestens eine Zeile")
        n = max(map(len, roh))
        je = max(12, min(26, 92 // n))
        zeilen = [[umbruch(z, je, 3) for z in zeile + [""] * (n - len(zeile))] for zeile in roh]
        spalten = [max([len(t) for z in zeilen for t in z[j]] + [2]) * EM + 1.3 for j in range(n)]
        hoehen = [max(len(z) for z in zeile + [[""]]) * 1.25 + 0.65 for zeile in zeilen]
        g |= {"zeilen": zeilen, "spalten": spalten, "hoehen": hoehen, "titel": titel, "mass": (sum(spalten), sum(hoehen) + titel, 23)}
    elif form == "liste":
        roh = [sauber(e, 110) for e in f.get("eintraege", [])[:12]]
        eintraege = [umbruch(e, 44, 3) for e in roh if e]
        if not eintraege:
            raise TafelFehler("liste braucht eintraege")
        g |= {"eintraege": eintraege, "art": f.get("art") if f.get("art") in ("zahlen", "haken") else "punkte", "titel": titel,
              "mass": (max(len(z) for e in eintraege for z in e) * EM + 2.2, sum(len(e) * 1.3 + 0.55 for e in eintraege) + titel, 25)}
    elif form in ("balken", "anteile"):
        werte = _werte(f, 12 if form == "balken" else 8, True)
        if form == "anteile" and (any(w["wert"] < 0 for w in werte) or not sum(w["wert"] for w in werte) > 0):
            raise TafelFehler("anteile braucht positive Werte")
        namen = max(len(w["name"]) for w in werte) * EM
        einheit = sauber(f.get("einheit", ""), 14)
        for w, (n, z) in zip(werte, zahltext([w["wert"] for w in werte], einheit)):
            w |= {"stellen": n, "zeige": z}
        zahl = max(len(w["zeige"]) for w in werte) * EM + 1.0
        g |= {"werte": werte, "einheit": einheit, "titel": titel, "namen": namen, "zahl": zahl,
              "mass": (namen + 13.5 + zahl + (zahl if any(w["wert"] < 0 for w in werte) else 0), len(werte) * 2.1 + 0.3 + titel, 24) if form == "balken" else (max(namen + 14.5, 18), max(len(werte) * 1.9, 9.5) + titel, 24)}
    elif form == "zeitstrahl":
        werte = _werte(f, 10, False)
        for w in werte:
            w["zeilen"] = umbruch(w.pop("text"), 18, 3)
        tief = max(len(w["zeilen"]) for w in werte)
        feld = max(5.6, max(max([len(z) for z in w["zeilen"]] + [len(w["name"])]) for w in werte) * EM + 1.2)
        # ab fünf Punkten abwechselnd oben und unten: So bleibt die Schrift gross
        wechsel = len(werte) >= 5
        hoch = tief * 1.25 + 1.6 + (1.7 if any(w["symbol"] for w in werte) else 0)
        g |= {"werte": werte, "wechsel": wechsel, "titel": titel, "feld": feld, "tief": tief,
              "mass": (feld * (len(werte) * 0.56 + 0.44 if wechsel else len(werte)), (2 * hoch if wechsel else hoch) + 1.8 + titel, 23)}
    elif form == "netz":
        knoten, nummer = [], {}
        for k in f.get("knoten", [])[:14]:
            t = sauber(k.get("text", "") or k["id"], 60)
            nummer.setdefault(k["id"], len(knoten))
            knoten.append({"id": k["id"][:24], "zeilen": umbruch(t, max(17, min(max(map(len, t.split()), default=1), 24)), 3), "symbol": symbol(k.get("symbol")), **({"farbe": k["farbe"]} if "farbe" in k else {})})
        if not knoten:
            raise TafelFehler("netz braucht knoten mit id und text")
        fehlt = [n for k in f.get("kanten", []) for n in (k["von"], k["nach"]) if n not in nummer]
        if fehlt:
            raise TafelFehler(f"netz: Kante zu unbekanntem Knoten '{fehlt[0][:24]}'")
        kanten = [{"von": nummer[k["von"]], "nach": nummer[k["nach"]], "text": sauber(k.get("text", ""), 44)} for k in f.get("kanten", [])[:24]]
        n = netz(knoten, kanten, f.get("art", ""))
        g |= {**n, "titel": titel, "mass": (n["b"], n["h"] + titel, 23)}
    elif form == "feld":
        zellen = [sauber(z, 12) for z in f.get("zellen", [])[:16]]
        if not zellen:
            raise TafelFehler("feld braucht zellen")
        zeiger = [{"index": z["index"], "text": sauber(z.get("text", ""), 16)} for z in f.get("zeiger", [])[:4] if 0 <= z["index"] < len(zellen)]
        b = max(2.1, max(map(len, zellen)) * EM + 0.9)
        g |= {"zellen": zellen, "zeiger": zeiger, "zellb": b, "titel": titel, "mass": (b * len(zellen), 2.1 + 1.1 + (2.2 if zeiger else 0) + titel, 26)}
    elif form == "skizze":
        g |= _skizze(f, titel)
    elif form == "modell":
        g |= _modell(f, titel)
    elif form == "abbildung":
        g |= _abbildung(f)
    hervor = [s for h in f.get("hervor", []) if (s := welche_stelle(g, h))]
    g["hervor"] = hervor
    return g


def _skizze(f: dict, titel: float) -> dict:
    teile, alle = [], []
    for t in f.get("teile", [])[:40]:
        punkte, r = [p for p in t.get("punkte", []) if len(p) == 2], t.get("r", 0)
        if any(not abs(v) < 1e6 for p in punkte for v in p) or not abs(r) < 1e6:
            raise TafelFehler("skizze: Koordinaten zwischen 0 und 100")
        noetig = {"linie": 2, "pfeil": 2, "rechteck": 2, "vieleck": 3, "bogen": 3}.get(t["art"], 1)
        if len(punkte) < noetig:
            raise TafelFehler(f"skizze: {t['art']} braucht {noetig} punkte")
        if t["art"] == "kreis" and not r > 0:
            raise TafelFehler("skizze: kreis braucht r")
        text = sauber(t.get("text", ""), 40)
        if t["art"] == "text" and not text:
            continue
        r, r2, winkel = (r, t.get("r2", r), t.get("winkel", 0)) if t["art"] == "kreis" else (0, 0, 0)
        if not 0 <= r2 < 1e6 or not abs(winkel) < 1e6:
            raise TafelFehler("skizze: r2 ist der zweite Radius einer Ellipse, winkel ihre Drehung in Grad")
        r2 = r2 or r
        teile.append({"art": t["art"], "punkte": punkte[:60], "r": r, "r2": r2, "winkel": winkel % 360, "text": text, "gefuellt": t.get("gefuellt") is True, "gestrichelt": t.get("gestrichelt") is True, **({"farbe": t["farbe"]} if "farbe" in t else {})})
        c, s = math.cos(math.radians(winkel)), math.sin(math.radians(winkel))
        ex, ey = math.hypot(r * c, r2 * s), math.hypot(r * s, r2 * c)
        alle += [q for x, y in punkte for q in ((x - ex, y - ey), (x + ex, y + ey))]
    if not teile:
        raise TafelFehler("skizze braucht teile")
    l, o, rr, u = min(p[0] for p in alle), min(p[1] for p in alle), max(p[0] for p in alle), max(p[1] for p in alle)
    b, h = max(rr - l, 1e-6), max(u - o, 1e-6)
    if b < h * 0.2:
        l, b = l - (h * 0.2 - b) / 2, h * 0.2
    if h < b * 0.12:
        o, h = o - (b * 0.12 - h) / 2, b * 0.12
    # so gross, dass die längere Seite rund 20 Schriftgrössen misst; Rand für Beschriftungen aussen. Viele Wörter brauchen mehr Tafel
    viele = max(0, sum(bool(t["text"]) for t in teile) - 5)
    mal = min(21 / b, 13.5 / h) * (1 + min(viele * 0.08, 0.6))
    rand = 2.4 + min(viele * 0.35, 2.4) if any(t["text"] for t in teile) else 0.6
    return {"teile": teile, "box": [l, o, b, h], "rand": rand, "titel": titel, "mass": (b * mal + 2 * rand, h * mal + 2 * rand * 0.7 + titel, 23)}


def teil(t: dict) -> dict:
    """Ein Körper eines Modells, geprüft. Fehlt etwas Unwichtiges, nimmt das Programm einen passenden Wert."""
    art = ALIAS.get(t["art"], t["art"])
    if art == "flaeche":
        return _flaeche(t)
    if art == "punkt" and t.get("r", 0) > 0:  # eine Stelle hat keine Grösse
        art = "kugel"
    punkte = [[*map(float, p), 0.0][:3] for p in t.get("punkte", [])[:600 if "eben" in t else 60] if len(p) in (2, 3)]
    um, schritt = [[*map(float, p), 0.0][:3] for p in t.get("um", []) if len(p) in (2, 3)], [*map(float, t.get("schritt", [])), 0.0, 0.0, 0.0][:3]
    zahlen = {k: float(t[k]) for k in ("r", "r2", "innen", "dicke", "winkel") if k in t}
    if any(not abs(v) < 1e6 for v in [*zahlen.values(), *schritt, *(t[k] for k in ("mal", "anzahl") if k in t), *(v for p in punkte + um for v in p)]):
        raise TafelFehler("modell: Koordinaten zwischen -100 und 100")
    if art not in KOERPER:
        raise TafelFehler(f"modell: {art} gibt es nicht. Möglich: {', '.join(KOERPER)}")
    if len(punkte) < KOERPER[art]:
        raise TafelFehler(f"modell: {art} braucht {KOERPER[art]} punkte [x, y, z]")
    if art not in ("kugel", "ring", "platte", "punkt") and all(math.dist(p, punkte[0]) < 1e-6 for p in punkte):
        raise TafelFehler(f"modell: Die punkte von {art} dürfen nicht aufeinander liegen")
    if art == "quader" and any(abs(a - b) < 1e-6 for a, b in zip(*punkte[:2])):
        raise TafelFehler("modell: quader braucht zwei gegenüberliegende Ecken, die sich in x, y und z unterscheiden")
    if art == "platte":  # ohne Fläche bliebe die Tafel leer
        eck = [[v - w for v, w in zip(p, punkte[0])] for p in punkte]
        flaeche = [sum(p[i - 2] * q[i - 1] - p[i - 1] * q[i - 2] for p, q in zip(eck, eck[1:])) for i in range(3)]
        if math.hypot(*flaeche) <= 1e-6 * max(math.hypot(*p) for p in eck) ** 2:
            raise TafelFehler("modell: Die punkte von platte liegen auf einer Linie, sie muss eine Fläche umranden")
    if art in ("kugel", "zylinder", "ring", "rohr", "feder", "schaufeln", "zahnrad") and not zahlen.get("r", 0) > 0 and not (art in ("zylinder", "schaufeln") and zahlen.get("r2", 0) > 0):
        raise TafelFehler(f"modell: {art} braucht r")
    r, innen = abs(zahlen.get("r", 0.0)), abs(zahlen.get("innen", 0.0))
    if art in ("rohr", "ring") and 0 < innen < r and len(punkte) == 2 and math.dist(*punkte) > 1e-6:  # so schreibt Claude ein gerades Stück Rohr und einen breiten Ring: aussen r, hohl bis innen
        art, zahlen = "zylinder", {k: v for k, v in zahlen.items() if k != "r2"}
    elif art == "ring" and 0 < innen < r:
        zahlen |= {"r": (r + innen) / 2, "r2": (r - innen) / 2}
    g = {"art": art, "punkte": punkte if art in ("platte", "rohr", "linie", "pfeil") else punkte[:2], **{k: abs(v) if k != "winkel" else v for k, v in zahlen.items()}}
    if art == "drehkoerper":
        profil = [[min(max(float(p[0]), 0.0), 1.0), abs(float(p[1]))] for p in t.get("profil", [])[:40] if len(p) == 2 and all(abs(v) < 1e6 for v in p)]
        if len(profil) < 2 or max(r for _, r in profil) <= 0:
            raise TafelFehler("modell: drehkoerper braucht profil [[0, r], ..., [1, r]] entlang der Achse")
        g["profil"] = profil if profil[0][0] <= profil[-1][0] else profil[::-1]  # von hinten angegeben: Die Bühne stülpte den Körper sonst um
    g["r"] = g.get("r", 0.0)
    if art == "ring" and "r2" not in g:  # eine Umlaufbahn ist ein Strich: Dick wie ein Rettungsring verschluckte sie ihren Planeten
        g |= {"r2": max(g["dicke"] / 2, 0.004 * g["r"])} if g.get("dicke") else {"r2": 0.01 * g["r"]} if re.search(r"bahn|orbit", str(t.get("text", "")), re.I) else {}
    if art == "schaufeln":
        # Nennt er innen, ist r die Spitze, wie bei jedem hohlen Körper. Auch r allein ist aussen: Als Nabe gelesen wurden die Blätter dreimal zu lang und ragten aus jedem Gehäuse
        nabe = g.pop("innen", 0.0) or (g["r"] if g.get("r2") else 0.25 * g["r"])
        g["r"], g["r2"] = sorted((nabe, max(g["r"], g.get("r2", 0.0)) if nabe != g["r"] else g["r2"]))
        g["anzahl"] = min(max(int(t.get("anzahl", 12)), 2), 48)
    if art == "zahnrad":
        g["anzahl"] = min(max(int(t.get("anzahl", 16)), 6), 80)
    if art == "feder":
        g["anzahl"] = min(max(float(t.get("anzahl", 6)), 0.5), 24)
    text, mal = sauber(t.get("text", ""), 32), min(max(int(t.get("mal", 1)), 1), 60)
    if mal > 1 and (len(um) == 2 and math.dist(*um) > 1e-6 or any(schritt)):
        g |= {"mal": mal, **({"um": um} if len(um) == 2 else {"schritt": schritt})}
    if t.get("lauf") in ("dreht", "pendelt", "fliesst", "steht"):  # wie es sich bewegt, wenn das Modell läuft (bewegung.py)
        g |= {"lauf": t["lauf"], **({"tempo": min(max(float(t["tempo"]), -20.0), 20.0)} if t.get("tempo") and abs(t["tempo"]) < 1e6 else {}), **({"um": um} if len(um) == 2 and math.dist(*um) > 1e-6 else {})}
    elif t.get("tempo") and abs(t["tempo"]) < 1e6:
        g["tempo"] = min(max(float(t["tempo"]), -20.0), 20.0)
    lage = {k: sauber(t[k], 32) for k in ("an", "seite", "von", "nach") if t.get(k)}  # woran es sitzt: zusammen.py hat es dorthin gerückt
    lage |= {k: t[k] for k in ("eben", "selbst") if k in t}
    return g | {"text": text, **{k: True for k in ("glas", "ganz") if t.get(k) is True}, **_farbe(t), **lage, **({"gruppe": t["gruppe"]} if t.get("gruppe") else {})}


def _flaeche(t: dict) -> dict:
    """Eine Fläche über einer Ebene; gerechnet wird sie in gelaende.py, zusammen mit allem, was darauf liegt."""
    if "hoehen" not in t:
        try:
            t = Auflage([t]).fertig(t)
        except FlaechenFehler as e:
            raise TafelFehler(f"modell: {e}") from None
    return {**{k: t[k] for k in ("art", "punkte", "hoehen", "rund", "dicke", "linien", "eben") if k in t}, "r": 0.0, "text": sauber(t.get("text", ""), 32), **({"ausdruck": str(t["ausdruck"])[:400]} if t.get("ausdruck") else {}),
            **{k: True for k in ("glas", "ganz") if t.get(k) is True}, **_farbe(t), **({"gruppe": t["gruppe"]} if t.get("gruppe") else {})}


def _farbe(t: dict) -> dict:
    """gewollt: Der Nutzer verlangte sie für dieses Teil, dann ist sie nie nur ein Ton (web/modell.js, farbe3)."""
    return {"farbe": t["farbe"], **({"gewollt": True} if t.get("gewollt") is True else {})} if t.get("farbe") in FARBEN else {}


def _modell(f: dict, titel: float) -> dict:
    """Ein räumliches Modell aus Grundkörpern."""
    teile, alle, dreiecke = [], [], 0
    roh = f.get("teile", [])[:MODELL_TEILE]
    try:
        auflage = Auflage(roh)
        roh = [auflage.fertig(t) for t in roh]
    except FlaechenFehler as e:
        raise TafelFehler(f"modell: {e}") from None
    for t in roh:
        g = teil(t)
        teile.append(g)
        art, punkte, schritt = g["art"], [[*map(float, p), 0.0][:3] for p in t["punkte"][:600 if "eben" in t else 60] if len(p) in (2, 3)], g.get("schritt", (0, 0, 0))
        # So viele Dreiecke baut modell.js etwa daraus; mit 40 Teilen mal 24 stünde die Bühne sonst sekundenlang still
        dreiecke += g.get("mal", 1) * {"kugel": 2600, "ring": 2560, "rohr": 384 * len(punkte), "feder": 400 * g.get("anzahl", 0), "schaufeln": 44 * g.get("anzahl", 0), "zahnrad": 56 * g.get("anzahl", 0), "drehkoerper": 224 * len(g.get("profil", ())), "flaeche": 4 * len(g.get("hoehen", ()))}.get(art, 450)
        if dreiecke > DREIECKE_MAX:
            raise TafelFehler("modell: zu fein, das Zeichnen dauerte zu lange. Weniger mal, anzahl oder punkte")
        breit = max(g["r"], g.get("r2", 0.0), *(r for _, r in g.get("profil", [[0, 0]])))
        for k in range(g.get("mal", 1) if art != "flaeche" else 0):
            alle += [[v + s[i] * breit + k * schritt[i] for i, v in enumerate(p)] for p in punkte for s in (ECKEN if breit else ((0, 0, 0),))]
    if not teile:
        raise TafelFehler("modell braucht teile")
    if auflage.land:
        alle += auflage.land.umriss()
    alle += [p for g in teile if g["art"] == "flaeche" and not auflage.land for p in g["punkte"]]
    from . import bewegung
    zu = bewegung.passend(teile)
    alle += [[v + s[i] * r for i, v in enumerate(p)] for g in teile if g["art"] == "drehkoerper" and zu for r in [max(r for _, r in g["profil"])] for p in g["punkte"] for s in ECKEN]  # so weit wurde ein Gehäuse
    gross = max(max(p[i] for p in alle) - min(p[i] for p in alle) for i in range(3)) or 1.0
    for g in teile:  # Striche, Punkte und Platten ohne Angabe: passend zur Grösse des Ganzen
        g["r"] = gross * (0.005 if "eben" in g else 0.006) if g["art"] in ("linie", "pfeil") else gross * 0.015 if g["art"] == "punkt" else g["r"]
        if g["art"] == "platte":
            g["dicke"] = max(g.get("dicke", gross * 0.03), gross * 0.004)
    blick = [float(v) for v in f.get("blick", []) if abs(v) <= 360]
    blick = blick if len(blick) == 2 else auflage.blick() if auflage.land else [-32.0, 22.0]
    schnitt = f.get("schnitt") if f.get("schnitt") in ("halb", "viertel") else "viertel" if (zu or any(t.get("umschliesst") and t.get("art") != "quader" for t in roh)) and "schnitt" not in f else ""  # sonst verschwände darin, worum es geht
    zoom = f["zoom"] if isinstance(f.get("zoom"), int) and 0 < f["zoom"] <= len(teile) else 0  # Nummer eines Teils, modelle.py hat den Namen aufgelöst
    mit = [n for n in f.get("mit", ()) if zoom and isinstance(n, int) and 0 < n <= len(teile)]  # was mit ihm zusammen von nahem zu sehen ist
    # Breite des Bildes aus der Lage der Eckpunkte: so nimmt ein langes Triebwerk eine breite, ein Turm eine hohe Tafel
    n = math.radians(blick[1])
    lagen = [math.radians(blick[0]) + s for s in (-0.3, 0, 0.3)]  # es schwingt noch etwas hin und her
    x = [p[0] * math.cos(d) + p[2] * math.sin(d) for p in alle for d in lagen]
    y = [p[0] * math.sin(n) * math.sin(d) + p[1] * math.cos(n) - p[2] * math.sin(n) * math.cos(d) for p in alle for d in lagen]
    b, h = max(max(x) - min(x), 1e-6), max(max(y) - min(y), 1e-6)
    if f.get("zerlegt") is True:  # die Teile liegen nebeneinander, oft in zwei Reihen
        b, h = b * 1.5, h * 1.25
    mal, namen = min(24 / b, 17 / h), [len(g["text"]) for g in teile if g["text"]]
    achsen = [sauber(f.get(k, ""), 22) for k in ("x_name", "y_name")] if auflage.land else []
    if auflage.land and len(namen) < 10:  # Auf einer Fläche stehen die Namen über ihren Stellen, ihr eigener darunter, und nichts daneben (modell.js)
        spalte, seiten, titel_dazu = 0.3, 1, 1.9 + 1.3 * any(g["text"] for g in teile if g["art"] == "flaeche") + 1.5 * any(achsen)
    else:
        spalte, seiten, titel_dazu = min(max(namen) * 0.5 + 1.6, 10) if namen else 0.3, 2 if len(namen) > 2 else 1, 0.0
    laeuft = bewegung.lauf(teile) if f.get("laeuft", bewegung.verlangt(teile)) else None  # Claude sagt, wie es sich bewegt: Dann soll man es auch sehen
    return {"teile": teile, **({"hinweis": auflage.hinweise} if auflage.hinweise else {}), **({"lauf": laeuft} if laeuft else {}), **({"achsen": achsen} if any(achsen) else {}), "blick_frei": len(f.get("blick", [])) != 2 and not auflage.land, "schnitt": schnitt, "zoom": zoom, "mit": mit, "zerlegt": f.get("zerlegt") is True, "blick": [blick[0], min(max(blick[1], -89.0), 89.0)], "titel": titel,
            "mass": (max(b * mal, 8.0) + seiten * spalte, max(h * mal + titel_dazu, 7.0, 0.0 if titel_dazu else len(namen) / seiten * 1.45) + titel, 23)}


def _abbildung(f: dict) -> dict:
    """Ein Ausschnitt aus einem Paper (papier.Papier.form gibt das Bild dazu). punkte: eine Stelle darin in Prozent, sie bekommt einen Rahmen."""
    bild = f.get("bild")
    if not isinstance(bild, dict):
        raise TafelFehler("abbildung geht nur mit einem Paper: zuerst `papier`, dann in text, welche, etwa \"Abbildung 3\"")
    v = max(bild["b"], 1) / max(bild["h"], 1)
    breit = min(max(math.sqrt(330 * v), 12), 34)  # etwa gleich viel Fläche, ob hoch oder breit
    g = {"bild": bild["daten"], "unter": sauber(bild["unter"], 60), "mass": (breit, breit / v + 1.7, 24)}
    ecken = [p for p in f.get("punkte", []) if len(p) == 2]
    if len(ecken) >= 2:
        x, y = sorted(min(max(p[0] / 100, 0.0), 1.0) for p in ecken[:2]), sorted(min(max(p[1] / 100, 0.0), 1.0) for p in ecken[:2])
        if x[1] - x[0] > 0.01 and y[1] - y[0] > 0.01:
            g["stelle"] = [round(z, 4) for z in (x[0], y[0], x[1], y[1])]
    return g


def _code(f: dict) -> dict:
    """Code bleibt, wie er ist: Einrückung, Unterstriche und Sterne inbegriffen."""
    roh = str(f.get("text", ""))[:1600].replace("\t", "    ").strip("\n")
    roh = re.sub(r"^\s*```\w*\n|\n?```\s*$", "", roh)
    zeilen = textwrap.dedent("\n".join("".join(c for c in z if c.isprintable()).rstrip() for z in roh.split("\n"))).strip("\n").split("\n")
    if not any(zeilen):
        raise TafelFehler("code braucht text mit Zeilenumbrüchen")
    if len(zeilen) > 16:
        zeilen = [*zeilen[:15], "…"]
    zeilen = [z if len(z) <= 60 else z[:59] + "…" for z in zeilen]
    g = {"zeilen": zeilen, "mass": (max(map(len, zeilen)) * 0.56 + 3.2, len(zeilen) * 1.45 + 1.1, 20)}
    return g | {"hervor": [s for h in f.get("hervor", []) if (s := welche_stelle({"form": "code", **g}, h))]}


def _abstand(a, b) -> float:
    """Lücke zwischen zwei Feldern; negativ, wenn sie sich überdecken."""
    return max(b[0] - a[2], a[0] - b[2], b[1] - a[3], a[1] - b[3])


def an_stelle(f: dict, alt: dict, andere: list, grenzen) -> tuple | None:
    """Feld für eine Form, die eine stehende ersetzt: an derselben Stelle und gleich gross geschrieben. Braucht sie mehr Platz, wächst sie dorthin, wo
    nichts steht (andere, in grenzen), sonst wird sie kleiner. None: Dort wäre sie nicht mehr lesbar. Listen und Tabellen wachsen nach unten, die
    ersten Zeilen bleiben liegen, wo sie sind."""
    r = (min(alt["x"], alt["x2"]), min(alt["y"], alt["y2"]), max(alt["x"], alt["x2"]), max(alt["y"], alt["y2"]))
    b0, h0, (mb, mh, wunsch) = r[2] - r[0], r[3] - r[1], f["mass"]
    gr = min(b0 / alt["mass"][0], h0 / alt["mass"][1]) if "mass" in alt else wunsch
    b, h, zeilen = mb * gr, mh * gr, f["form"] in ("liste", "tabelle", "code")
    g = _um(grenzen, r)
    passt = min(b0 / b, h0 / h, 1.0)  # so klein passt sie sicher: in das alte Feld
    for s in [s for s in (1.0, 0.92, 0.85, 0.78, 0.7, 0.62) if s > passt] + [passt]:
        for ax, ay in sorted(((ax, ay) for ax in (0, 0.5, 1) for ay in (0, 0.5, 1)), key=lambda q: abs(q[0] - (0 if zeilen else 0.5)) + abs(q[1] - (0 if zeilen else 0.5))):
            x, y = r[0] + ax * (b0 - b * s), r[1] + ay * (h0 - h * s)
            x, y = min(max(x, g[0]), max(g[2] - b * s, g[0])), min(max(y, g[1]), max(g[3] - h * s, g[1]))
            q = (x, y, x + b * s, y + h * s)
            if q[2] <= g[2] + 1 and q[3] <= g[3] + 1 and all(_abstand(q, a) >= min(_abstand(r, a), 34) - 1 for a in andere):
                return tuple(map(round, q)) if gr * s >= 0.36 * wunsch else None
    return None


def _um(a, b) -> tuple:
    return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])


def worte(f) -> list[str]:
    """Alles, was auf einer Form geschrieben steht: So merkt er, dass ein neuer Satz ihr gilt."""
    if isinstance(f, str):
        return [f]
    if isinstance(f, dict):
        return [w for k, v in f.items() if k in ("text", "name", "zeilen", "eintraege", "zellen", "werte", "teile", "gruppe", "kaesten", "kurven", "marken", "zeiger", "x_name", "y_name") for w in worte(v)]
    return [w for v in f for w in worte(v)] if isinstance(f, (list, tuple)) else []


def welche_stelle(f: dict, an: str) -> str:
    """Die Stelle, die Claude meint: "z2" oder beim Namen ("Netzentgelte"), wie sie an der Tafel steht. Beim Zählen liegt er leicht eine Zeile daneben (die Kopfzeile zählt mit), beim Namen nie.
    Leer: Die gibt es hier nicht."""
    an = str(an or "")
    if not an or gibt_stelle(f, an):
        return an
    form = f["form"]
    namen = {"netz": lambda: [(k["id"], zeilentext(k["zeilen"])) for k in f["kaesten"]], "tabelle": lambda: [(f"z{i}", zeilentext(z[0])) for i, z in enumerate(f["zeilen"], 1)],
             "liste": lambda: [(f"z{i}", zeilentext(z)) for i, z in enumerate(f["eintraege"], 1)], "graph": lambda: [(f"m{i}", m["text"]) for i, m in enumerate(f["marken"], 1)],
             "feld": lambda: [(f"z{i}", z) for i, z in enumerate(f["zellen"], 1)], "code": lambda: [(f"z{i}", z.strip()) for i, z in enumerate(f["zeilen"], 1)]}.get(
                 form, lambda: [(f"z{i}", w["name"]) for i, w in enumerate(f.get("werte") or (), 1)])()
    zellen = [(f"{i},{j}", zeilentext(z)) for i, zeile in enumerate(f["zeilen"], 1) for j, z in enumerate(zeile, 1) if j > 1] if form == "tabelle" else []
    an = " ".join(an.lower().split())
    genau = next((s for s, n in namen if n.lower() == an), "") or (treffer[0] if len(treffer := [s for s, n in zellen if n.lower() == an]) == 1 else "")
    return genau or next((s for s, n in namen if len(an) > 2 and (n.lower().startswith(an) or an.startswith(n.lower()) and len(n) > 2)), "")


def gibt_stelle(g: dict, h: str) -> bool:
    """Gibt es, was hervorgehoben werden soll? z2 Zeile oder Eintrag, s1 Spalte, 2,1 Zelle, diag Diagonale, sonst die id eines Knotens."""
    form, h = g["form"], str(h)
    if form == "netz":
        return any(k["id"] == h for k in g["kaesten"])
    if form == "graph":  # m1: die erste marke
        return bool(re.fullmatch(r"m\d", h)) and 1 <= int(h[1:]) <= len(g["marken"])
    if form == "modell":
        return any(w.lower() == h.lower() for t in g["teile"] for w in (t["text"], *t.get("gruppe", ())) if w) or bool(re.fullmatch(r"z\d{1,2}", h)) and 1 <= int(h[1:]) <= len(g["teile"])
    if not re.fullmatch(r"z\d{1,2}|s\d{1,2}|\d{1,2},\d{1,2}|diag", h):
        return False
    zeilen = {"matrix": "zeilen", "tabelle": "zeilen", "liste": "eintraege", "balken": "werte", "anteile": "werte", "zeitstrahl": "werte", "feld": "zellen", "code": "zeilen"}.get(form)
    if zeilen is None:
        return False
    n, m = len(g[zeilen]), len(g[zeilen][0]) if form in ("matrix", "tabelle") else 0
    if h == "diag":
        return form == "matrix"
    zahl = [int(x) for x in re.findall(r"\d+", h)]
    grenzen = (n, m) if "," in h else (n,) if h[0] == "z" else (m,)
    return all(1 <= z <= g_ for z, g_ in zip(zahl, grenzen))
