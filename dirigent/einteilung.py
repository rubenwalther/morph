"""Wie sich der Inhalt einer Tafel nach ihrem Platz ordnet: schmal untereinander, breit nebeneinander, gross mit Einzelheiten.

Jede Form gibt es in ein paar Fassungen (`fassungen`): dieselbe Liste in kürzeren Zeilen, dasselbe Netz von oben nach unten, ein Zeitstrahl, der
hinunterläuft. Daraus entstehen wenige Pläne (`Einteilung.plaene`): welche Formen nebeneinander stehen, welche untereinander, und jede in welcher Fassung.
Für ein Feld gewinnt der Plan, der darin am grössten geschrieben ist (`bester`), und `setze` stellt alles hin.

So ist eine Tafel gebaut: links oben der Titel, er sagt die Erkenntnis, darunter ein Satz als gewöhnlicher Text, unten gross das eine, das man behalten soll (eine
Formel, eine Zahl), dazwischen darf Luft sein. Das Bild hat rechts die ganze Höhe bis fast an den Rand. Die Schrift bleibt ruhig, so gross, wie man sie gern liest: Was
darüber hinaus an Platz da ist, nimmt die Zeichnung (DEHNT), nicht ihre Buchstaben. Wie eine Form dafür aussieht, macht `ruhig` aus dem, was tafel.bereite vermass.

Einzelheiten (`mehr`, das kleine Feld am Schluss von zeichne und erklaere) kommen erst dazu, wenn die Tafel gross ist und sie darauf gut zu lesen sind.

Gerechnet wird in Punkten von Full HD (platz.MASS). Zieht der Nutzer an der Ecke, muss das in jedem Bild geschehen: Darum stehen `faktor`, `messe`,
`bester` und `setze` ein zweites Mal in web/tafel.js, Zeile für Zeile gleich; tests/test_einteilung.py vergleicht die beiden. Alles andere gibt es nur hier.
"""
from __future__ import annotations

import math
import re

import numpy as np

from .formel import EM
from .formel import mass as formelmass
from .tafel import INHALT, TRENN, _knotenmass, netz, umbruch, zeilentext

RAND_X, RAND_O, RAND_U = 28.0, 26.0, 26.0  # vom Rand der Tafel zum Inhalt
LUFT_X, LUFT_Y, UNTER_TITEL = 34.0, 24.0, 12.0
TITEL_GR = 23.0  # so gross ist der Titel bei Faktor 1
VOLL = 893.0  # so hoch ist eine Tafel über den ganzen Bildschirm (platz.MASS)
KLEINST = 12.0  # kleiner wird keine Schrift
RUHE, RUHE_BEI = 1.05, 274_400.0  # so gross wird Text neben einem Bild auf einer Tafel dieser Fläche; auf einer grösseren wächst er langsamer als sie
ANFANGS = 1.4  # so viel grösser als gewünscht wird die Schrift auf einer neuen Tafel höchstens
P_KLEIN, P_GROSS, HALBIEREN = 0.2, 4.6, 15
MEHR_AB = 480_000.0  # ab dieser Fläche ist eine Tafel gross genug für Einzelheiten
BILD, HALB = frozenset({"graph", "modell", "netz", "skizze"}), frozenset({"balken", "anteile", "zeitstrahl", "matrixprodukt", "tabelle"})
# der kleinste Text einer Form, als Anteil ihrer Schriftgrösse (gemessen an der Bühne)
KLEINE = {"graph": 0.7, "netz": 0.8, "feld": 0.66, "skizze": 0.72, "code": 0.8, "formel": 0.75, "tabelle": 0.86, "matrixprodukt": 0.66}  # sonst 0.88: Fliesstext darf nicht so klein werden wie eine Zahl an der Achse
# Schriftgrösse je Form bei Faktor 1 (tafel.bereite wünscht sie grösser, für Tafeln, auf denen jede Form für sich steht)
RUHIG = {"kasten": 17.0, "liste": 17.0, "tabelle": 16.5, "netz": 17.0, "balken": 17.0, "anteile": 17.0, "zeitstrahl": 16.5, "feld": 18.0, "skizze": 17.0, "modell": 18.0, "code": 15.5, "matrix": 24.0, "matrixprodukt": 26.0, "abbildung": 18.0}
# Was sich in mehr Platz ausdehnt, ohne dass die Schrift wächst: höchstens so viel mal so breit, so hoch, und das Feld nie schmaler und nie breiter als so viel mal seine Höhe
DEHNT = {"graph": (9.0, 9.0, 0.78, 3.2), "netz": (2.6, 2.6, 0.0, 99.0), "skizze": (4.0, 4.0, 0.0, 99.0), "modell": (4.0, 4.0, 0.0, 99.0), "balken": (2.4, 1.5, 0.0, 99.0), "anteile": (1.8, 1.8, 0.62, 99.0), "zeitstrahl": (3.0, 2.6, 0.0, 99.0), "tabelle": (1.6, 1.8, 0.0, 99.0)}
HAUPT = 2.5  # so hoch ist die Überschrift einer Form, wenn die Tafel selbst keinen Titel hat, in Schriftgrössen: Dann steht sie da wie einer
RAUM = 0.8  # so viel von dem, was ein 3D-Modell gern hätte, verlangt es auf einer Tafel, die sich ordnet
SATZ, TEXT, MERK, ZEIGT = 0, 1, 2, 3  # in dieser Reihenfolge stehen sie untereinander: der Satz, was sonst Text ist, was man behalten soll, das Bild
SCHIEF = 0.04
BLEIBEN = 1.06  # so viel besser muss ein anderer Plan sein, bevor umgeordnet wird: Sonst spränge es an der Grenze hin und her


def _kleinste(f: dict) -> float:
    if f["form"] == "modell":  # seine Namen schreibt modell.js nie kleiner als KLEINST: Hier zählt, dass man das Bild noch erkennt
        return KLEINST / RUHIG["modell"] / 0.62 * RAUM
    return KLEINE.get(f["form"], 0.88)


# -- Ruhig: dieselbe Form ohne Kasten und in ruhiger Schrift ---------------------------------------------------------------------------------------
_EINHEIT = r"(?:%|‰|°[CF]?|€|\$|×|x|-?mal|(?:km|m|cm|mm|kWh|Wh|kW|MW|GW|W|V|A|kg|g|t|l|dl|ml|s|ms|h|min|Hz|kHz|MHz|GHz|N|J|kJ|Pa|bar|K|KB|MB|GB|TB)(?:/(?:h|s|m|s²|m²|m³|kWh))?[²³]?|m/s²|CHF)"  # ein ganzes Wort (Prozent, Franken) steht klein daneben
MERKZAHL = re.compile(rf"^(?P<zahl>(?:(?:CHF|Fr\.|€|\$|£)\s?)?[≈~<>±+−-]?\s?\d(?:[\d.,’']*\d)?(?:\s?{_EINHEIT}(?![\w/]))?)(?:\s*[:,]?\s+(?P<dazu>[^=→⇒]{{2,60}}))?$")


def _satz(text: str, breite: int, gr: float) -> dict:
    z = umbruch(text, breite, 8)
    return {"zeilen": z, "mass": (max(map(len, z)) * EM + 0.5, len(z) * (1.48 if gr < TITEL_GR else 1.26), gr)}


def _merkzahl(m: re.Match, breite: int) -> dict:
    """Eine Zahl, die man behalten soll: dreimal so gross wie der Text, was sie bedeutet klein daneben."""
    zahl, dazu = m["zahl"].strip(), umbruch((m["dazu"] or "").strip(), breite, 5)
    return {"zeilen": [zahl, *dazu], "mass": (len(zahl) * 1.7 + 0.4 + (max(map(len, dazu)) * EM * 0.9 + 0.8 if dazu else 0), max(3.2, len(dazu) * 1.2 + 0.4), RUHIG["kasten"])}


def ruhig(f: dict) -> dict:
    """Dieselbe Form, wie sie auf einer Tafel steht, die sich ordnet: Ein Merksatz ist ein Satz und kein Kasten, eine Zahl darin steht gross da, und keine Schrift drängt sich vor."""
    if "ruhig" in f or "mass" not in f or f["form"] not in INHALT or f["form"] == "kasten" and not f.get("zeilen") and not f.get("symbol"):
        return f
    b, h, gr = f["mass"]
    neu = min(max(gr * 9.5 / b, 23.0), gr) if f["form"] == "formel" else RUHIG.get(f["form"], gr)  # eine kurze Formel steht gross da, eine lange soll in ihre Spalte passen
    g = {**f, "mass": (b, h, neu), "ruhig": round(neu / gr, 4), **({"dehnt": True} if f["form"] in DEHNT else {})}
    if f["form"] == "kasten" and not f["text"].endswith(";"):
        text = (f["symbol"] + " " if f["symbol"] else "") + f["text"]
        m = MERKZAHL.match(f["text"]) if not f["symbol"] else None
        g |= {"schlicht": "zahl", **_merkzahl(m, 26)} if m else {"schlicht": "satz", **_satz(text, 32, neu)}
        g["symbol"] = ""
    elif f["form"] == "graph":
        g["mass"] = (15.5, 12.0, neu)
    elif f["form"] == "modell":  # wie der Graph füllt es, was übrig ist: Der Text daneben behält seine Grösse, auch wenn die Tafel klein ist
        titel = f.get("titel", 0.0)
        g["mass"] = (b * RAUM, (h - titel) * RAUM + titel, neu)
    return g


def benannt(formen: list[dict], titel: str) -> list[dict]:
    """Ist ein 3D-Modell das einzige Bild unter dem Titel der Tafel, steht sein Name nicht auch noch da: Er ist nur zum Wiederfinden da, und das Bild bekommt den Platz."""
    allein, aus = bool(titel) and sum(f["form"] in BILD | HALB for f in formen) == 1, []
    for f in formen:
        if f["form"] == "modell" and "mass" in f and allein != bool(f.get("stumm")) and (f.get("titel") or f.get("stumm")) and not f.get("haupt"):
            f, um = urform(f), -f["titel"] if allein else f["stumm"]
            b, h, gr = f["mass"]
            f = {**f, "titel": f["titel"] + um, "stumm": max(-um, 0.0), "mass": (b, h + um, gr)}
        aus.append(f)
    return aus


def mit_haupttitel(f: dict) -> dict:
    """Ihre Überschrift so gross wie der Titel einer Tafel."""
    if "ur" in f or f.get("haupt") or not f.get("ruhig") or not f.get("text") or not (f.get("titel") or f["form"] == "graph"):
        return f
    b, h, gr = f["mass"]
    if f["form"] == "graph":
        return {**f, "haupt": True, "mass": (b, h + 0.6, gr)}
    zeilen, t = _titelzeilen({**f, "haupt": True}, b)
    return {**f, "haupt": True, "titel": t, "titelzeilen": zeilen, "mass": (max(b, max(map(len, zeilen)) * EM * 1.45), h - f["titel"] + t, gr)}


# -- Fassungen: dieselbe Form für schmal, breit und hoch ------------------------------------------------------------------------------------------
def _wieder_ganz(zeilen: list[str]) -> str:
    """Umgebrochene Zeilen wieder als ein Text; "Space-" und "Shuttle" gehören ohne Lücke zusammen, "Vor-" und "und" nicht."""
    return re.sub(r"(?<=\w-)\n(?=[A-ZÄÖÜ\d])", "", "\n".join(zeilen).replace(TRENN + "\n", "")).replace("\n", " ")


def _titelzeilen(f: dict, breite: float) -> tuple[list[str], float]:
    """Die Überschrift einer Form, umgebrochen auf diese Breite (Schriftgrössen), und wie hoch sie damit ist."""
    if not f.get("titel"):
        return [], 0
    if f.get("haupt"):
        z = umbruch(f["text"], max(int(breite / EM / 1.45), 16), 6)
        return z, HAUPT + 1.55 * (len(z) - 1)
    z = umbruch(f["text"], max(int(breite / EM / 1.08), 8), 5)
    return z, 1.7 + 1.3 * (len(z) - 1)


def _mit_titel(f: dict, neu: dict, b: float, h: float, gr: float) -> dict:
    zeilen, t = _titelzeilen(f, b)
    return {**neu, **({"titel": t, "titelzeilen": zeilen} if zeilen else {}), "mass": (b, h + t, gr)}


def _liste(f: dict) -> list[dict]:
    aus, texte, gr = [], [_wieder_ganz(e) for e in f["eintraege"]], f["mass"][2]
    for breite in (60, 32, 24, 17):
        e = [umbruch(t, breite, 8) for t in texte]
        if e == f["eintraege"] or aus and e == aus[-1]["eintraege"]:
            continue
        aus.append(_mit_titel(f, {"eintraege": e}, max(len(z) for q in e for z in q) * EM + 2.2, sum(len(q) * 1.3 + 0.55 for q in e), gr))
    return aus


def _kasten(f: dict) -> list[dict]:
    text, aus = _wieder_ganz(f["zeilen"]), []
    if f.get("schlicht") == "zahl":
        neu = _merkzahl(MERKZAHL.match(f["text"]), 16)
        return [neu] if neu["zeilen"] != f["zeilen"] else []
    if f.get("schlicht"):
        for breite in (64, 46, 26, 20):
            neu = _satz(text, breite, f["mass"][2])
            if neu["zeilen"] != f["zeilen"] and not (aus and neu["zeilen"] == aus[-1]["zeilen"]):
                aus.append(neu)
        return aus
    for breite in (58, 24, 15) if text and not text.endswith(";") else ():
        z = umbruch(text, breite, 8)
        if z != f["zeilen"] and not (aus and z == aus[-1]["zeilen"]):
            b, h = _knotenmass({"zeilen": z, "symbol": f["symbol"]})
            aus.append({"zeilen": z, "mass": (max(b + 0.6, 6), max(h, 2.6), f["mass"][2])})
    return aus


def _formel(f: dict) -> list[dict]:
    """Eine lange Rechnung a = b = c in Zeilen, jede mit ihrem Gleichheitszeichen."""
    if f["mass"][0] < 11 or any(isinstance(k, list) and k[0] == "gitter" and not k[1].strip() for k in f["baum"]):
        return []
    teile, tiefe = [[]], 0
    for k in f["baum"]:
        if not isinstance(k, str):
            teile[-1].append(k)
            continue
        ab = 0
        for i, c in enumerate(k):
            tiefe += (c in "([{") - (c in ")]}")
            if c in "=≈⇒≤≥→" and tiefe <= 0 and (teile[-1] or k[ab:i].strip()):
                if s := k[ab:i].strip():
                    teile[-1].append(s + " " if len(teile) > 1 else s)
                teile.append([])
                ab = i
        if rest := k[ab:].strip():
            teile[-1].append(rest + (" " if rest[-1] in "=≈⇒≤≥→+-−·" else ""))
    teile = [t for t in teile if t]
    if len(teile) < 3:
        return []
    baum = [["gitter", "", "", "rl", [[teile[0], teile[1]], *([[], t] for t in teile[2:])]]]
    b, auf, ab_ = formelmass(baum)
    return [{"baum": baum, "mass": (max(b, 1.0), auf + ab_ + 0.35, f["mass"][2])}]


def _tabelle(f: dict) -> list[dict]:
    zellen, gr, aus = [[_wieder_ganz(z) for z in zeile] for zeile in f["zeilen"]], f["mass"][2], []
    n = len(zellen[0])
    wort = [min(max((len(w) for zeile in zellen for w in zeile[j].split()), default=1), 24) for j in range(n)]
    for je in (60, 16, 11):
        z = [[umbruch(c, max(je, wort[j]), 6) for j, c in enumerate(zeile)] for zeile in zellen]  # mitten im Wort bricht keine Zelle
        if z == f["zeilen"] or aus and z == aus[-1]["zeilen"]:
            continue
        spalten = [max([len(t) for q in z for t in q[j]] + [2]) * EM + 1.3 for j in range(n)]
        hoehen = [max(len(c) for c in q + [[""]]) * 1.25 + 0.65 for q in z]
        viele = [len(c) for q in z for c in q]  # jede Zelle in drei Zeilen liest niemand gern
        knapp = 1 - (0.3 * sum(k > 2 for k in viele) + 0.08 * sum(k == 2 for k in viele)) / len(viele)
        aus.append(_mit_titel(f, {"zeilen": z, "spalten": spalten, "hoehen": hoehen, "knapp": round(knapp, 3)}, sum(spalten), sum(hoehen), gr))
    if n >= 3:  # so schmal wie ein Zettel: Aus jeder Zeile wird ein kleiner Block, links die Köpfe, rechts die Werte
        kopf = [umbruch(c, 12, 2) for c in zellen[0]]
        werte = [[umbruch(c, 18, 5) for c in zeile] for zeile in zellen[1:]]
        links = max(len(z) for k in kopf[1:] for z in k + [""]) * EM * 0.86 + 1.1
        rechts = max(len(z) for q in werte for k in q for z in k + [""]) * EM + 0.4
        je = [[1.25 * max(len(q[0]), 1) + 0.5, *(max(len(kopf[j]) * 1.1, len(q[j]) * 1.22, 1.22) + 0.12 for j in range(1, n))] for q in werte]
        aus.append(_mit_titel(f, {"block": {"kopf": kopf, "werte": werte, "links": links, "hoehen": je}}, links + rechts + 0.5, sum(sum(q) + 0.75 for q in je), gr))
    return aus


def _balken(f: dict) -> list[dict]:
    werte, gr, tief = f["werte"], f["mass"][2], any(w["wert"] < 0 for w in f["werte"])
    h = len(werte) * 2.1 + 0.3
    aus = [_mit_titel(f, {}, f["namen"] + 24 + f["zahl"] * (2 if tief else 1), h, gr)]
    aus.append(_mit_titel(f, {"oben": True}, max(f["namen"] + 0.8, 8.0 + f["zahl"] * (2 if tief else 1)), len(werte) * 3.05 + 0.2, gr))  # die Namen über den Balken
    return aus


def _anteile(f: dict) -> list[dict]:
    return [_mit_titel(f, {"unten": True}, max(f["namen"] + 6.2, 10.0), 10.2 + len(f["werte"]) * 1.75, f["mass"][2])]


def _zeitstrahl(f: dict) -> list[dict]:
    werte, gr, aus = f["werte"], f["mass"][2], []
    if f["wechsel"]:  # auf einer breiten Tafel alles unter dem Strahl
        aus.append(_mit_titel(f, {"wechsel": False}, f["feld"] * len(werte), f["tief"] * 1.25 + 3.4 + (1.7 if any(w["symbol"] for w in werte) else 0), gr))
    if len(werte) >= 6:  # hochkant in zwei Spalten: Der Strahl geht oben weiter
        neu = [{**w, "zeilen": umbruch(_wieder_ganz(w["zeilen"]), 30, 6)} for w in werte]
        halb, hoch = (len(neu) + 1) // 2, lambda l: sum(1.35 + 1.22 * len(w["zeilen"]) + 0.7 for w in l)
        je = max(max([len(z) for z in w["zeilen"]] + [len(w["name"]) + (3 if w["symbol"] else 0)]) for w in neu) * EM + 2.4
        aus.append(_mit_titel(f, {"werte": neu, "wechsel": False, "hoch": True, "spalten": 2}, 2 * je + 2.0, max(hoch(neu[:halb]), hoch(neu[halb:])), gr))
    for breite in (30, 18):  # hochkant: Der Strahl läuft hinunter, der Text steht rechts davon
        neu = [{**w, "zeilen": umbruch(_wieder_ganz(w["zeilen"]), breite, 6)} for w in werte]
        b = max(max([len(z) for z in w["zeilen"]] + [len(w["name"]) + (3 if w["symbol"] else 0)]) for w in neu) * EM + 2.4
        aus.append(_mit_titel(f, {"werte": neu, "wechsel": False, "hoch": True}, b, sum(1.35 + 1.22 * len(w["zeilen"]) + 0.7 for w in neu), gr))
    return aus


def _netz(f: dict) -> list[dict]:
    if f.get("faeden") or len(f["kaesten"]) < 2 or not f["wege"]:
        return []
    knoten = [{k: v for k, v in q.items() if k not in ("l", "o", "b", "h")} for q in f["kaesten"]]
    kanten = [{"von": w["von"], "nach": w["nach"], "text": w["text"]} for w in f["wege"]]
    aus = []
    ketten = len({(k["von"], k["nach"]) for k in kanten}) <= len(knoten) and all(sum(k[ende] == i for k in kanten) <= 1 for ende in ("von", "nach") for i in range(len(knoten)))
    for lage in ("hoch", "quer", *(("eng2", "eng3" if len(kanten) < len(knoten) else "eng1") if ketten and len(knoten) >= 4 else ())):
        n = netz(knoten, kanten, lage)
        if lage[:3] == "eng":
            n["knapp"] = 0.78  # der gerade Weg liest sich leichter: nur, wo er keinen Platz hat
        if abs(n["b"] - f["b"]) + abs(n["h"] - f["h"]) > 0.6 and not any(abs(n["b"] - a["b"]) + abs(n["h"] - a["h"]) < 0.6 for a in aus):
            aus.append(_mit_titel(f, n, n["b"], n["h"], f["mass"][2]))
    return aus


def _feld(f: dict) -> list[dict]:
    aus, n = [], len(f["zellen"])
    unten = 3.3 if f["zeiger"] else 1.1
    for reihen in (2, 3, 4):
        je = math.ceil(n / reihen)
        if n >= 6 and je >= 3 and (reihen == 2 or je < math.ceil(n / (reihen - 1))):
            aus.append(_mit_titel(f, {"je": je}, f["zellb"] * je, reihen * (2.1 + unten) + (reihen - 1) * 0.3, f["mass"][2]))
    return aus


def _code(f: dict) -> list[dict]:
    """Lange Zeilen laufen eingerückt weiter; `nummern` zählt weiter die Zeilen, wie sie im Editor stehen."""
    aus = []
    for breite in (46, 34):
        zeilen, nummern = [], []
        for nr, z in enumerate(f["zeilen"], 1):
            rein, rest = len(z) - len(z.lstrip()), z
            while len(rest) > breite:
                schnitt = max((m.end() for m in re.finditer(r"[ ,;(\[{.]", rest[:breite]) if m.end() > rein + 8), default=breite)
                zeilen.append(rest[:schnitt].rstrip())
                nummern.append(nr)
                rest = " " * min(rein + 4, breite // 2) + rest[schnitt:].lstrip()
                nr = 0
            zeilen.append(rest)
            nummern.append(nr)
        if zeilen != f["zeilen"] and not (aus and zeilen == aus[-1]["zeilen"]):
            aus.append({"zeilen": zeilen, "nummern": nummern, "mass": (max(map(len, zeilen)) * 0.56 + 3.2, len(zeilen) * 1.45 + 1.1, f["mass"][2])})
    return aus


def _graph(f: dict) -> list[dict]:
    """Wo wenig Platz ist, liegt die Kurve flach. Steht eine einzige da, die nur steigt oder nur fällt, wird sie ganz schmal zum Lineal: Die Punkte liegen auf einem Strich, so weit auseinander wie ihre Werte."""
    aus, marken = [{"mass": (14.0, 6.6, f["mass"][2]), "knapp": 0.8}], sorted(f["marken"], key=lambda m: m["y"])
    if len(f["kurven"]) == 1 and f["kurven"][0]["linie"] and len(f["kurven"][0]["stuecke"]) == 1 and len(marken) >= 2 and all(m["text"] for m in marken):
        y = [p[1] for p in f["kurven"][0]["stuecke"][0]]
        spanne = max(max(y), marken[-1]["y"]) - min(min(y), marken[0]["y"], 0)
        if (all(a <= b for a, b in zip(y, y[1:])) or all(a >= b for a, b in zip(y, y[1:]))) and spanne > 0 and \
                all((b["y"] - a["y"]) / spanne * 13 > (len(a["text"]) + len(b["text"])) * 0.21 + 0.5 for a, b in zip(marken, marken[1:])):
            aus.append({"mass": (14.0, 4.6 + (1.6 if f["text"] else 0), f["mass"][2]), "lineal": True, "knapp": 0.7})
    return aus


ANDERS = {"liste": _liste, "kasten": _kasten, "formel": _formel, "tabelle": _tabelle, "balken": _balken, "anteile": _anteile, "zeitstrahl": _zeitstrahl, "netz": _netz, "feld": _feld, "code": _code, "graph": _graph}


# -- Einzelheiten --------------------------------------------------------------------------------------------------------------------------------
NEBEN = frozenset({"liste", "tabelle", "balken", "anteile", "code", "matrix"})  # ihre Stellen liegen untereinander: Einzelheiten stehen rechts daneben, jede auf ihrer Höhe
NOTIZ = 14.5  # so gross sind sie bei Faktor 1, an jeder Form gleich
MITTIG = BILD - {"graph"} | {"matrixprodukt"}  # steht mitten in seinem Platz; alles andere beginnt links, wo auch der Titel beginnt


def _mit_notizen(f: dict, fassung: dict, mal: float) -> dict:
    """Dieselbe Fassung mit ihren Einzelheiten: rechts daneben, jede auf der Höhe ihrer Stelle, oder darunter. mal: So viel grösser als der Text wird diese Form; Einzelheiten sind überall gleich gross."""
    b, h, gr = fassung["mass"]
    klein = NOTIZ / gr / mal
    neben = f["form"] in NEBEN and any(n["an"] for n in f["mehr"]) and not fassung.get("block")
    if neben:
        n = [{"an": q["an"], "zeilen": umbruch(q["text"], 26, 5)} for q in f["mehr"]]
        breit = max(len(z) for q in n for z in q["zeilen"]) * EM * klein + 1.9
        hoch = sum(len(q["zeilen"]) * 1.24 * klein + 0.5 for q in n)
        return {**fassung, "notizen": {"wo": "neben", "s": round(klein, 4), "n": n, "b": b, "h": h, "platz": breit}, "mass": (b + breit, max(h, hoch), gr)}
    spalten = 1 if len(f["mehr"]) == 1 or b < 15 else 2 if b < 27 or len(f["mehr"]) == 2 else 3 if b < 40 or len(f["mehr"]) == 3 else 4
    je = max(b / spalten, 9.0)
    n = []
    for q in f["mehr"]:  # wovon die Rede ist, steht darüber
        zeichen = max(int((je - 1.2) / EM / klein), 12)
        name = umbruch(_stellenname(f, q["an"]), zeichen, 2)
        n.append({"an": q["an"], "kopf": len(name), "zeilen": [*name, *umbruch(q["text"], zeichen, 5)]})
    reihen = [n[i:i + spalten] for i in range(0, len(n), spalten)]
    hoch = sum(max(len(q["zeilen"]) for q in r) * 1.24 * klein + 0.6 for r in reihen) + 0.7
    return {**fassung, "notizen": {"wo": "unter", "s": round(klein, 4), "n": n, "spalten": spalten, "b": b, "h": h, "platz": hoch}, "mass": (max(b, je * spalten), h + hoch, gr)}


def _stellenname(f: dict, an: str) -> str:
    zahl = [int(z) for z in re.findall(r"\d+", an)][:1]
    if f["form"] == "netz":
        return next((zeilentext(k["zeilen"]) for k in f["kaesten"] if k["id"] == an), "")
    if f["form"] == "modell":
        return an if not re.fullmatch(r"z\d+", an) else f["teile"][zahl[0] - 1]["text"]
    if f["form"] == "graph" and an[:1] == "m":
        return f["marken"][zahl[0] - 1]["text"]
    if f["form"] in ("zeitstrahl", "balken", "anteile") and zahl:
        return f["werte"][zahl[0] - 1]["name"]
    if f["form"] == "feld" and zahl:
        return f["zellen"][zahl[0] - 1]
    if f["form"] == "tabelle" and zahl:
        return zeilentext(f["zeilen"][zahl[0] - 1][0])
    return ""


def einzelheiten(mehr, formen: list[dict]) -> None:
    """Hängt an, was Claude am Schluss dazu schrieb: an die genannte Form, sonst an die, die eine solche Stelle hat, sonst an die letzte."""
    from .tafel import sauber, welche_stelle
    inhalt = [f for f in formen if f["form"] in INHALT]
    for m in (mehr or [])[:6]:
        text, an, zu = sauber(m.get("text", ""), 110), str(m.get("an") or ""), str(m.get("zu") or "").lower()
        if not text or not inhalt:
            continue
        genannt = [f for f in inhalt if zu and zu in (str(f.get("name", "")).lower(), f["form"], str(f.get("text", "")).lower())]
        ziel = genannt[0] if genannt else next((f for f in reversed(inhalt) if an and welche_stelle(f, an)), inhalt[-1])
        da = ziel.setdefault("mehr", [])
        if len(da) < 4 and all(q["text"] != text for q in da):
            da.append({"an": welche_stelle(ziel, an), "text": text})


# -- Teile und Pläne -------------------------------------------------------------------------------------------------------------------------------
def urform(f: dict) -> dict:
    """Die Form, wie tafel.bereite sie vermass, ohne Fassung und Platz."""
    if "ur" not in f:
        return f
    f = {k: v for k, v in f.items() if k not in ("ur", "fassung")} | f["ur"]
    return {k: v for k, v in f.items() if v is not None}


def fassungen(f: dict, mit: bool = False, mal: float = 1.0) -> list[dict]:
    """Was sich je Fassung ändert, die gewöhnliche zuerst. mit: dahinter dieselben mit Einzelheiten (mal: _mit_notizen)."""
    f = urform(ruhig(f))
    alle = [{"mass": f["mass"]}]
    if not f.get("fest") and (anders := ANDERS.get(f["form"])):
        alle += anders(f)
    return alle + ([{**_mit_notizen(f, q, mal), "_": 1} for q in alle] if mit and f.get("mehr") else [])


def in_fassung(f: dict, nr: int, neu: dict) -> dict:
    """Die Form in dieser Fassung; `ur` weiss, wie sie davor war."""
    f = urform(f)
    return f if not nr else {**f, **neu, "ur": {k: f.get(k) for k in neu}, "fassung": nr}


def faktor(c: int, p: float, deckel) -> float:
    """So gross wird ein Teil, wenn das Grösste mit Faktor p geschrieben ist. c: 0 Titel (immer etwas grösser als der Text), 1 Text neben einem Bild, 2 Bild oder was allein steht, 3 Graph."""
    return min(max(1.1 * min(p, deckel[1]), 0.8), deckel[0]) if c == 0 else min(p, deckel[c])


def deckel(w: float, h: float, gemischt: bool, zuerst: float) -> tuple[float, float, float, float]:
    """Wie gross Titel, Text, Bild und die Schrift an einem Graphen auf dieser Tafel höchstens werden. zuerst: ihre Fläche, als sie entstand; wächst sie, wächst auch das. Steht ein
    Bild dabei, bleibt der Text ruhig: Den Platz braucht das Bild."""
    text = RUHE * (min(w * h, zuerst) / RUHE_BEI) ** 0.175 * max(w * h / zuerst, 1.0) ** 0.25
    oben = min(ANFANGS * (w * h / zuerst) ** 0.45, 1.2 + 2.2 * min(h / VOLL, 1.0), max(1.3, 1.22 * text))
    text = min(text, oben)
    return 1.7, text if gemischt else min(1.2 * text, oben), min(1.2 * text, oben) if gemischt else oben, text if gemischt else min(1.15 * text, oben)


def messe(plan, teile, p: float, d) -> tuple[float, float]:
    """So viel Breite und Höhe braucht dieser Plan ohne Rand, wenn das Grösste mit Faktor p geschrieben ist."""
    kopf, quer, gruppen, v = plan[0], plan[1], plan[2], plan[3]
    q = min(max(p, 0.6), 1.3)
    lx, ly, b, h = LUFT_X * q, LUFT_Y * q, 0.0, 0.0
    tb = th = 0.0
    if kopf:
        m = faktor(0, p, d)
        tb, th = teile[0]["f"][v[0]][0] * m, teile[0]["f"][v[0]][1] * m
    for n, g in enumerate(gruppen):
        gb = gh = 0.0
        for i in g:
            m = faktor(teile[i]["c"], p, d)
            ib, ih = teile[i]["f"][v[i]][0] * m, teile[i]["f"][v[i]][1] * m
            gb, gh = (max(gb, ib), gh + ih) if quer else (gb + ib, max(gh, ih))
        if quer:
            gh += ly * (len(g) - 1)
            if kopf == 2 and n == 0:
                gb, gh = max(gb, tb), gh + th + UNTER_TITEL
            b, h = b + gb, max(h, gh)
        else:
            b, h = max(b, gb + lx * (len(g) - 1)), h + gh
    if quer:
        b += lx * (len(gruppen) - 1)
    else:
        h += ly * (len(gruppen) - 1)
    return (max(b, tb), h + th + UNTER_TITEL) if kopf == 1 else (b, h)


def groesse(plan, teile, w: float, h: float, d) -> float:
    """Der grösste Faktor, mit dem dieser Plan in ein Feld w mal h passt."""
    b, u, o = w - 2 * RAND_X, P_KLEIN, min(P_GROSS, max(d[t["c"]] for t in teile[1:]))
    h -= RAND_O + RAND_U
    x, y = messe(plan, teile, o, d)
    if x <= b and y <= h:
        return o
    for _ in range(HALBIEREN):
        m = (u + o) / 2
        x, y = messe(plan, teile, m, d)
        if x <= b and y <= h:
            u = m
        else:
            o = m
    return u


def lesbar(plan, teile, p: float, d) -> float:
    """Ab 1 ist jede Schrift darin gross genug."""
    v = plan[3]
    return min(faktor(teile[i]["c"], p, d) / teile[i]["f"][v[i]][2] for g in plan[2] for i in g)


def bester(plaene, teile, w: float, h: float, d, jetzt: int = -1) -> tuple[int, float]:
    """(Plan, Faktor) für ein Feld w mal h. Mit Einzelheiten nur, wenn die Tafel gross ist und nichts darunter leidet. jetzt: Dieser gilt noch, er weicht erst einem deutlich besseren."""
    wahl, punkte, beste_p = -1, -1.0, 0.0
    for mit in (1, 0):
        if mit and w * h < MEHR_AB * (0.92 if jetzt >= 0 and plaene[jetzt][5] else 1.0):
            continue
        for i, plan in enumerate(plaene):
            if plan[5] != mit:
                continue
            muss = punkte / plan[4] / (BLEIBEN if i == jetzt else 1.0)  # erst damit schlüge er den besten bisher: Meist zeigt schon ein Blick, dass er das nicht schafft
            if wahl >= 0 and (muss >= P_GROSS or (m := messe(plan, teile, muss, d))[0] > w - 2 * RAND_X or m[1] > h - RAND_O - RAND_U):
                continue
            p = groesse(plan, teile, w, h, d)
            q = lesbar(plan, teile, p, d)
            if mit and (q < 1 or p < 1.0):
                continue
            x, y = messe(plan, teile, p, d)
            schief = min(abs(math.log(max(x, 1.0) * (h - RAND_O - RAND_U) / max(y, 1.0) / (w - 2 * RAND_X))), 1.5)  # wie sehr sich alles auf eine Seite drängt
            s = p * plan[4] * (1 - SCHIEF * schief) * (q * q if q < 1 else 1.0) * (BLEIBEN if i == jetzt else 1.0)
            if s > punkte + 1e-9:
                wahl, punkte, beste_p = i, s, p
        if wahl >= 0:
            break
    return wahl, beste_p


def _dehne(t, b: float, h: float, ib: float, ih: float) -> tuple[float, float]:
    """So viel von einem Feld b mal h nimmt ein Teil, das von sich aus ib mal ih gross ist."""
    if not t["d"]:
        return ib, ih
    dx, dy, eng, weit = t["d"]
    b, h = min(max(b, ib), dx * ib), min(max(h, ih), dy * ih)
    if eng:
        h = max(min(h, b / eng), ih)
    return max(min(b, weit * h), ib), h


def _spalte(aus: dict, g, teile, v, p: float, d, x: float, y: float, b: float, h: float, ly: float, mitte: bool, fuss: bool) -> None:
    """Untereinander in ein Feld: Was sich dehnen lässt, nimmt sich den Rest, dann werden die Lücken etwas grösser. fuss: Was man behalten soll, steht am Schluss ganz unten."""
    m = [faktor(teile[i]["c"], p, d) for i in g]
    bs, hs = [teile[i]["f"][v[i]][0] * q for i, q in zip(g, m)], [teile[i]["f"][v[i]][1] * q for i, q in zip(g, m)]
    rest, dehnt = h - sum(hs) - ly * (len(g) - 1), [n for n, i in enumerate(g) if teile[i]["d"]]
    for n in dehnt:
        bs[n], hs[n] = _dehne(teile[g[n]], b, hs[n] + max(rest, 0.0) / len(dehnt), bs[n], hs[n])
    rest, k = h - sum(hs) - ly * (len(g) - 1), len(g)
    while fuss and k and teile[g[k - 1]]["r"] == MERK:
        k -= 1
    luft = ly if k < len(g) else ly + max(min(rest / max(len(g) - 1, 1), 0.6 * ly), 0.0)
    if mitte or all(teile[i]["m"] for i in g):
        y += max(h - sum(hs) - luft * (len(g) - 1), 0.0) / 2
    for n, i in enumerate(g):
        if n == k:
            y += max(rest, 0.0)
        l = not (mitte or teile[i]["m"])
        aus[i] = (x if l else x + (b - bs[n]) / 2, y, bs[n], hs[n], m[n], l)
        y += hs[n] + luft


def setze(plan, teile, w: float, h: float, p: float, d) -> dict[int, tuple]:
    """Jedes Teil an seinen Platz auf einer Tafel w mal h: Nummer -> (links, oben, Breite, Höhe, Faktor, linksbündig?). 0 ist der Titel."""
    kopf, quer, gruppen, v = plan[0], plan[1], plan[2], plan[3]
    q = min(max(p, 0.6), 1.3)
    lx, ly, aus, y, b, th = LUFT_X * q, LUFT_Y * q, {}, RAND_O, w - 2 * RAND_X, 0.0
    if kopf:
        m = faktor(0, p, d)
        th = teile[0]["f"][v[0]][1] * m
        aus[0] = (RAND_X, RAND_O, teile[0]["f"][v[0]][0] * m, th, m, True)
    if kopf == 1:
        y += th + UNTER_TITEL
    raum = h - y - RAND_U
    if quer and len(gruppen) > 1:
        breiten = [max(teile[i]["f"][v[i]][0] * faktor(teile[i]["c"], p, d) for i in g) for g in gruppen]
        if kopf == 2:
            breiten[0] = max(breiten[0], aus[0][2])
        rest, bilder, x = b - sum(breiten) - lx * (len(gruppen) - 1), [any(teile[i]["b"] for i in g) for g in gruppen], RAND_X
        if any(bilder):  # Bildspalten nehmen, was übrig ist
            breiten = [s + (rest / sum(bilder) if j else 0.0) for s, j in zip(breiten, bilder)]
        else:
            lx += min(max(rest, 0.0) / len(gruppen), lx)
        for n, g in enumerate(gruppen):
            oben = th + UNTER_TITEL if kopf == 2 and n == 0 else 0.0
            _spalte(aus, g, teile, v, p, d, x, y + oben, breiten[n], raum - oben, ly, False, n == 0 and any(bilder) and not bilder[0])
            x += breiten[n] + lx
        return aus
    if quer or all(len(g) == 1 for g in gruppen):  # alles untereinander; was ganz allein und ohne Überschrift dasteht, in der Mitte
        g = [i for q_ in gruppen for i in q_]
        _spalte(aus, g, teile, v, p, d, RAND_X, y, b, raum, ly, not kopf and not any(teile[i]["k"] for i in g), False)
        return aus
    hoehen, breiten = [], []
    for g in gruppen:
        hoehen.append(max(teile[i]["f"][v[i]][1] * faktor(teile[i]["c"], p, d) for i in g))
        breiten.append(sum(teile[i]["f"][v[i]][0] * faktor(teile[i]["c"], p, d) for i in g) + lx * (len(g) - 1))
    dehnt = [any(teile[i]["d"] for i in g) for g in gruppen]
    rest = raum - sum(hoehen) - ly * (len(gruppen) - 1)
    if any(dehnt) and rest > 0:
        hoehen = [s + (min(rest / sum(dehnt), 0.8 * s) if j else 0.0) for s, j in zip(hoehen, dehnt)]
        rest = raum - sum(hoehen) - ly * (len(gruppen) - 1)
    luft = ly + max(min(rest / max(len(gruppen) - 1, 1), 0.6 * ly), 0.0)
    for n, g in enumerate(gruppen):
        weit = [bool(teile[i]["d"]) for i in g]
        uebrig, x = max(b - breiten[n], 0.0), RAND_X
        abstand = lx + min(uebrig / (len(g) + 1), 0.8 * lx) if len(g) > 1 and not any(weit) else lx
        for i, z in zip(g, weit):
            m = faktor(teile[i]["c"], p, d)
            ib, ih = teile[i]["f"][v[i]][0] * m, teile[i]["f"][v[i]][1] * m
            if z:
                ib, ih = _dehne(teile[i], ib + uebrig / sum(weit), hoehen[n], ib, ih)
            aus[i] = (x, y + (hoehen[n] - ih) / 2 if teile[i]["r"] == MERK or teile[i]["m"] else y, ib, ih, m, not teile[i]["m"])
            x += ib + abstand
        y += hoehen[n] + luft
    return aus


def _teilungen(n: int) -> list[list[list[int]]]:
    """Alle Arten, 1 bis n der Reihe nach in Gruppen zu teilen; bei vielen Formen nur die gleichmässigen."""
    if n > 6:
        return [[list(range(a, min(a + je, n + 1))) for a in range(1, n + 1, je)] for je in range(1, n + 1) if je <= 4 or je == n]
    aus = []
    for bits in range(1 << (n - 1)):
        g = [[1]]
        for i in range(2, n + 1):
            if bits >> (i - 2) & 1:
                g.append([i])
            else:
                g[-1].append(i)
        aus.append(g)
    return aus


def _front(l: list) -> list:
    """Nur, was nicht in Breite und Höhe zugleich schlechter ist als etwas, das mindestens so gut aussieht (q[3]); höchstens zwölf, gut verteilt."""
    l.sort(key=lambda q: (q[0], q[1]))
    aus: list = []
    for q in l:
        if not any(a[1] <= q[1] + 0.5 and a[3] >= q[3] - 0.004 for a in aus):
            aus.append(q)
    return aus if len(aus) <= 12 else [aus[round(i * (len(aus) - 1) / 11)] for i in range(12)]


class Einteilung:
    """Alle Fassungen und Pläne für die Formen einer Tafel. formen: vermessen (tafel.bereite); titel: der Tafel."""

    def __init__(self, formen: list[dict], titel: str = "", mit: bool = True):
        self.titel = titel
        self.formen = formen
        formen = self.formen
        self.neu: list[list[dict]] = [[]]  # je Teil, was sich je Fassung ändert; 0 ist der Titel
        self.teile: list[dict] = [{"c": 0, "b": False, "d": None, "m": False, "r": 0, "k": False, "f": []}]
        ist_bild = [f["form"] in BILD and (f["form"] != "netz" or bool(f["wege"]) or len(f["kaesten"]) > 3) for f in formen]  # ein, zwei Knoten ohne Weg sind noch keins
        bilder, halbe = any(ist_bild), {f["form"] for f in formen} & HALB
        self.gemischt = bilder and not all(ist_bild) or bool(halbe) and not bilder and any(f["form"] not in HALB for f in formen)
        if titel:
            for zeichen in (90, 34, 26, 20, 15):
                z = umbruch(titel, zeichen, 4)
                if not self.neu[0] or z != self.neu[0][-1]["titelzeilen"]:
                    self.neu[0].append({"titelzeilen": z})
                    self.teile[0]["f"].append([max(map(len, z)) * 0.53 * TITEL_GR + 4, len(z) * 1.24 * TITEL_GR, 0.8])
        for f, zeigt in zip(formen, ist_bild):
            bild = zeigt or f["form"] in HALB and not bilder
            fs = fassungen(f, mit, 1.1 if bild and self.gemischt and f["form"] != "graph" else 1.0)
            self.neu.append(fs)
            klein = KLEINST / _kleinste(f)
            rolle = MERK if f["form"] in ("formel", "matrix") or f.get("schlicht") == "zahl" else SATZ if f.get("schlicht") else ZEIGT if bild or f["form"] in HALB and f["form"] != "tabelle" else TEXT
            self.teile.append({"c": 3 if f["form"] == "graph" else 2 if bild or not self.gemischt else 1, "b": bild, "d": DEHNT.get(f["form"]), "m": f["form"] in MITTIG and (zeigt or f["form"] != "netz"), "r": rolle, "k": bool(f.get("titel") or f["form"] in ("graph", "tabelle", "liste", "zeitstrahl")), "f": [[q["mass"][0] * q["mass"][2], q["mass"][1] * q["mass"][2], klein / q["mass"][2]] for q in fs]})
        self.folge = sorted(range(1, len(self.teile)), key=lambda i: self.teile[i]["r"])  # so stehen sie da, in welcher Reihenfolge Claude sie auch schrieb
        self.ab = [0, *(sum("_" not in q for q in fs) for fs in self.neu[1:])]  # ab hier kommen die Fassungen mit Einzelheiten
        self.plaene = self._plaene(False)
        if mit and any(f.get("mehr") for f in formen):
            self.plaene += self._plaene(True)

    @property
    def formen(self) -> list[dict]:
        return self._formen

    @formen.setter
    def formen(self, formen: list[dict]) -> None:
        self._formen = benannt([ruhig(f) for f in formen], self.titel)
        if not self.titel and len(formen) == 1 and (f := self._formen[0]).get("schlicht") == "satz" and "ur" not in f and not f.get("haupt"):  # ein Satz ganz allein ist der Titel
            self._formen = [{**f, "haupt": True, **_satz(_wieder_ganz(f["zeilen"]), 26, TITEL_GR)}]
        if not self.titel and not any(f.get("haupt") for f in self._formen):  # ohne Titel der Tafel steht eine Überschrift an seiner Stelle: die links oben
            mit = [i for i, f in enumerate(self._formen) if f.get("text") and (f.get("titel") or f["form"] == "graph")]
            if mit := [i for i in mit if self._formen[i]["form"] not in BILD | HALB - {"tabelle"}] or mit:
                self._formen[mit[0]] = mit_haupttitel(self._formen[mit[0]])

    def _plaene(self, mit: bool) -> list[tuple]:
        n, roh = len(self.formen), []
        wahl = [None] + [range(self.ab[i], len(self.neu[i])) if mit and len(self.neu[i]) > self.ab[i] else range(self.ab[i]) for i in range(1, n + 1)]
        teilungen = [([[self.folge[i - 1] for i in q] for q in g], 1.0) for g in _teilungen(n)]
        stapel: dict[tuple, list] = {}

        def fuege(g, quer: bool) -> list:
            if (schon := stapel.get((quer, *g))) is not None:
                return schon
            l = [(0.0, 0.0, {}, 1.0)]
            for i in g:
                zusammen = []
                for b, h, v, gut in l:
                    for k in wahl[i]:
                        ib, ih, _ = self.teile[i]["f"][k]
                        gewohnt = self.teile[i]["f"][self.ab[i] if k >= self.ab[i] else 0][0]  # kürzere Zeilen nur, wenn das Bild dafür deutlich grösser wird
                        gu = gut * self.neu[i][k].get("knapp", 1.0) * (0.86 if self.neu[i][k].get("block") else 1.0 if k in (0, self.ab[i]) else 0.99 - 0.1 * max(1 - ib / gewohnt, 0))
                        zusammen.append((max(b, ib), h + ih + (LUFT_Y if v else 0), {**v, i: k}, gu) if quer else (b + ib + (LUFT_X if v else 0), max(h, ih), {**v, i: k}, gu))
                l = _front(zusammen)
            stapel[quer, *g] = l
            return l
        for gruppen, gut in teilungen:
            for quer in (True, False):
                if quer and (len(gruppen) == 1 or len(gruppen) > 4):
                    continue
                l = [(0.0, 0.0, {}, gut)]
                for g in gruppen:
                    l = _front([(b + gb + (LUFT_X if v else 0), max(h, gh), v | gv, gu * gg) if quer else (max(b, gb), h + gh + (LUFT_Y if v else 0), v | gv, gu * gg)
                                for b, h, v, gu in l for gb, gh, gv, gg in fuege(tuple(g), quer)])
                gemischte = sum(len({self.teile[i]["b"] for i in g}) > 1 for g in gruppen)  # Text und Bild in derselben Spalte oder Zeile: Dann hat das Bild nicht die ganze Höhe
                if gemischte:
                    l = [(b, h, v, gu * (0.86 if quer else 0.95)) for b, h, v, gu in l]
                seitlich = quer and not any(self.teile[i]["b"] for i in gruppen[0]) and any(self.teile[i]["b"] for i in gruppen[-1])
                for b, h, v, gu in l:
                    if not self.titel:
                        roh.append((b, h, 0, quer, gruppen, v, gu))
                        continue
                    for t, (tb, th, _) in enumerate(self.teile[0]["f"]):
                        tz = self.neu[0][t]["titelzeilen"]
                        ruhe = 0.82 ** (max(len(tz) - 2, 0) + sum(z[-1:] in (TRENN, "…") for z in tz))  # ein Titel steht in einer oder zwei Zeilen, jedes Wort ganz
                        if t and tb < 0.5 * b and not seitlich:
                            continue
                        roh.append((max(b, tb), h + th + UNTER_TITEL, 1, quer, gruppen, {**v, 0: t}, gu * ruhe * (1 - 0.006 * t)))
                        if seitlich:
                            lb = max(self.teile[i]["f"][v[i]][0] for i in gruppen[0])
                            lh = sum(self.teile[i]["f"][v[i]][1] + LUFT_Y for i in gruppen[0]) - LUFT_Y + th + UNTER_TITEL
                            if tb <= max(1.35 * lb, 280):
                                roh.append((b - lb + max(lb, tb), max(h, lh), 2, quer, gruppen, {**v, 0: t}, gu * ruhe * (1.18 - 0.012 * t)))
        # nur die, die auf irgendeiner Tafel (Seitenverhältnis, Fläche) die besten oder fast die besten sind. Grösser als gewünscht wird die Schrift nicht: Wo sie schon so gross ist, zählt, wie gut es steht
        masse = np.array([(b, h, gu) for b, h, *_, gu in roh])
        behalten: list[int] = []
        for flaeche in ((620_000.0, 900_000.0, 1_700_000.0) if mit else (120_000.0, 200_000.0, 330_000.0, 600_000.0, 1_100_000.0)):
            hoechstens = max(deckel(math.sqrt(flaeche), math.sqrt(flaeche), self.gemischt, flaeche)[1:])
            for verhaeltnis in np.geomspace(0.28, 5.0, 26):
                b, h = math.sqrt(flaeche * verhaeltnis) - 2 * RAND_X, math.sqrt(flaeche / verhaeltnis) - RAND_O - RAND_U
                s = np.minimum(np.minimum(b / masse[:, 0], h / masse[:, 1]), hoechstens) * masse[:, 2]
                for i in np.argsort(-s, kind="stable")[:2]:
                    if int(i) not in behalten and s[i] > 0.93 * s.max():
                        behalten.append(int(i))
        aus = []
        for i in behalten[:30]:
            _, _, kopf, quer, gruppen, v, gu = roh[i]
            plan = (kopf, quer, [list(g) for g in gruppen], [v.get(k, 0) for k in range(n + 1)], round(gu, 4), int(mit))
            if plan not in aus:
                aus.append(plan)
        return aus

    def deckel(self, w: float, h: float, zuerst: float = 0.0) -> tuple[float, float, float, float]:
        return deckel(w, h, self.gemischt, zuerst or w * h)

    def bester(self, w: float, h: float, jetzt: int = -1, zuerst: float = 0.0) -> tuple[int, float]:
        return bester(self.plaene, self.teile, w, h, self.deckel(w, h, zuerst), jetzt)

    def treu(self, w: float, h: float, zuerst: float = 0.0) -> tuple[int, float]:
        """Wie bester, aber was eben gezeichnet wurde, behält seine Fassung, solange es damit nicht viel kleiner wird: Es soll an seinen Platz gleiten und sich nicht gleich wieder umbauen."""
        nr, p = self.bester(w, h, -1, zuerst)
        d, wie = self.deckel(w, h, zuerst), [f.get("fassung", 0) for f in self.formen]
        gleiche = [(groesse(q, self.teile, w, h, d) * q[4], -i) for i, q in enumerate(self.plaene) if q[3][1:] == wie]
        if gleiche and self.plaene[nr][3][1:] != wie and max(gleiche)[0] >= 0.85 * p * self.plaene[nr][4]:
            nr = -max(gleiche)[1]
            p = groesse(self.plaene[nr], self.teile, w, h, d)
        return nr, p

    def lesbar(self, nr: int, p: float, w: float, h: float, zuerst: float = 0.0) -> float:
        return lesbar(self.plaene[nr], self.teile, p, self.deckel(w, h, zuerst))

    def nummer(self, plan) -> int:
        """Welcher davon eben gilt; -1: keiner mehr, es kam etwas dazu oder ging etwas."""
        return next((i for i, q in enumerate(self.plaene) if plan and list(map(list_, q[:4])) == list(map(list_, plan[:4]))), -1)

    def lege(self, w: float, h: float, nr: int, p: float, zuerst: float = 0.0) -> tuple[dict, list[dict]]:
        """(was sich am Titel ändert, die Formen) in Punkten ab der Ecke der Tafel: jede mit x, y, x2, y2, ihrer Schriftgrösse gr und in ihrer Fassung."""
        plan = self.plaene[nr]
        ort = setze(plan, self.teile, w, h, p, self.deckel(w, h, zuerst))
        titel, formen = {"plan": (*plan[:4], plan[5])}, []
        if 0 in ort:
            x, y, b, hoch, m, _ = ort[0]
            titel |= {**self.neu[0][plan[3][0]], "gr": TITEL_GR * m, "titelfeld": (x, y, b, hoch)}
        for i, f in enumerate(self.formen, 1):
            x, y, b, hoch, m, links = ort[i]
            g = in_fassung(f, plan[3][i], {k: v for k, v in self.neu[i][plan[3][i]].items() if k != "_"})
            gr = g["mass"][2]
            if self.teile[i]["d"]:  # ihr Mass ist, was sie wirklich einnimmt: Dehnt sie sich anders, setzt sie sich neu (brett._gleitet)
                g = {**g, "ur": {"mass": g["mass"], **g.get("ur", {})}, "mass": (round(b / m / gr, 2), round(hoch / m / gr, 2), gr)}
            formen.append({**g, "x": x, "y": y, "x2": x + b, "y2": y + hoch, "gr": gr * m, "frei": True, "links": links})
        return titel, formen


def list_(q):
    return [list_(v) for v in q] if isinstance(q, (list, tuple)) else q
