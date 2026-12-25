"""Gebaute 3D-Modelle bleiben erhalten: Claude holt sie über ihren Titel wieder, ändert einzelne Teile oder zeigt eines aus der Nähe, statt
alles neu zu bauen. Gespeichert wird auf dem PC (modelle.json im Datenordner), genau so, wie Claude sie angegeben hat.

Reine Logik. Prüfen tut tafel.py, zeichnen die Bühne.
"""
from __future__ import annotations

import copy
import difflib
import json
import math
import os
import re
import threading
import time
from pathlib import Path

from . import bewegung, verwandt
from .tafel import ALIAS, FARBEN, MODELL_TEILE, TafelFehler, bereite, sauber, worte
from .zusammen import LAGE, ersetze, fuer_sich, setze

HOECHSTENS = 60
BLEIBT = ("form", "text", "teile", "schnitt", "blick", "farbe")  # was zum Modell gehört; Name, Zoom und Zerlegen gelten nur für das eine Bild
_ARTIKEL = re.compile(r"\b(?:der|die|das|den|dem|des|ein|eine|einen|einer|vom|von|the|a|an|of|modell|model|3d|in)\b")


def kern(t: str) -> str:
    return re.sub(r"\s+", " ", _ARTIKEL.sub(" ", re.sub(r"[^\w\s]", " ", str(t).lower()))).strip()


def finde(wort: str, namen: list[str]) -> str | None:
    """Der Name, der gemeint ist: gleich, enthalten oder verhört ("Brennkamer")."""
    if (gleich := next((n for n in namen if n.lower() == str(wort).strip().lower()), None)) is not None:  # auch "A" und "Modell", von denen kern() nichts übrig lässt
        return gleich
    w = kern(wort)
    if not w:
        return None
    kerne = {n: kern(n) for n in namen if kern(n)}
    for passt in (lambda k: k == w, lambda k: w in k.split() or k in w.split(), lambda k: len(w) > 3 and w in k or len(k) > 3 and k in w):
        if treffer := [n for n, k in kerne.items() if passt(k)]:
            return min(treffer, key=len)
    nah = difflib.get_close_matches(w, list(kerne.values()), 1, 0.78)
    return next((n for n, k in kerne.items() if nah and k == nah[0]), None)


def finde_titel(wort: str, titel: list[str]) -> str | None:
    """Wie finde, für die Namen gemerkter Modelle: auch über verwandte Wörter ("Triebwerk" ist der «Turbofan»), und strenger, wo ein Wort nur im anderen steckt: "Auto" ist nicht der «Automat»,
    ein Raketentriebwerk nicht der Turbofan, der «Triebwerk» heisst. titel: das zuletzt gebrauchte zuerst."""
    w, kerne = kern(wort), {t: kern(t) for t in titel}
    name = finde(wort, titel)
    if name is None or name.lower() == str(wort).strip().lower() or w == kerne[name] or w in kerne[name].split() or kerne[name] in w.split():
        return name or verwandt.finde(w, kerne)
    if anderes := verwandt.finde(w, kerne):
        return anderes
    k, da, dort = kerne[name], verwandt.sachen(w), verwandt.sachen(kerne[name], True)
    kurz, lang = sorted((w, k), key=len)
    steckt = kurz in lang and not re.search(rf"{re.escape(kurz)}\w{{0,2}}\b", lang)
    return None if steckt or da and dort and not verwandt.passt(da[0], dort[0]) else name


def nummer(name: str, teile: list) -> int | None:
    """Stelle eines Teils: sein text oder z7 (das siebte). Heisst ein Zahnrad selbst Z1, ist dieses gemeint."""
    name = sauber(name, 32)
    if (gleich := next((i for i, t in enumerate(teile) if name and str(t.get("text", "")).lower() == name.lower()), None)) is not None:
        return gleich
    if (m := re.fullmatch(r"z(\d{1,2})", str(name).strip().lower())) and 1 <= int(m[1]) <= len(teile):
        return int(m[1]) - 1
    gemeint = finde(name, teilnamen(teile))
    return next((i for i, t in enumerate(teile) if gemeint and (t.get("text") == gemeint or gemeint in t.get("gruppe", ()))), None)


def teilnamen(teile: list) -> list[str]:
    """Alles, was an einem Modell einen Namen hat, auch was genauer ausgebaut ist und aus feineren Teilen besteht."""
    return list(dict.fromkeys(w for t in teile for w in (*t.get("gruppe", ()), t.get("text")) if w))


def nummern(name: str, teile: list) -> list[int]:
    """Wie nummer, aber alle Teile von etwas, das genauer ausgebaut ist: "Faulturm" sind dann sein Behälter, sein Rührer und seine Pumpe."""
    namen = [g for t in teile for g in t.get("gruppe", ())]
    ganz = next((g for g in namen if g.lower() == sauber(name).lower()), None)
    if ganz is None and (i := nummer(name, teile)) is not None:
        if finde(name, [w for w in (teile[i].get("text"),) if w]) or re.fullmatch(r"z\d{1,2}", str(name).strip().lower()):
            return [i]
        ganz = finde(name, teile[i].get("gruppe", ()))
    return [i for i, t in enumerate(teile) if ganz and ganz in t.get("gruppe", ())]


_RUECKFRAGE = re.compile(r"\b(?:erklär\w*|genauer|näher|versteh\w*|verstanden|(?:dies\w*|das|den|welche\w*) teil\w*|\w*zoome\w*|zoom (?:\w+ )?(?:auf|in|an|zu[mr]?|rein|ran|raus|näher|on|into|out)|innen|detail\w*|wie (?:geht|funktioniert) (?:das|es|er|sie)|"
                         r"explain\w*|closer|(?:this|that|which) part|understand|understood|get it|inside|how does (?:it|this|that))\b")


def meint(satz: str, titel: str, namen: list[str]) -> bool:
    """Geht es im neuen Auftrag wohl noch um das Modell, das dasteht? Dann bleibt es stehen, bis Claude so weit ist."""
    t = kern(satz)
    if any(len(k) > 2 and re.search(rf"\b{re.escape(k)}(?:e|en|er|es|ern|n|s)?\b", t) for k in map(kern, [titel, *namen])):  # "Turbinen" meint die Turbine, "Radio" nicht das Rad
        return True
    if (da := verwandt.sachen(kern(titel), True)) and any(verwandt.passt(da[0], x) for x in verwandt.sachen(t)):  # "Dreh das Triebwerk", und da steht der Turbofan
        return True
    return bool(_RUECKFRAGE.search(satz.lower())) and len(satz.split()) <= 40


_ZUR_TAFEL = re.compile(  # Worte für die Tafel selbst und Fragen nach dem, was gerade erklärt wurde
    r"\b(?:tafel|zeichn\w*|skizz\w*|diagramm\w*|schaubild|kästchen|kasten|pfeile?|kreis\w*|zeilen?|spalten?|überschrift|warum|wieso|weshalb|beispiel\w*|stimmt das|noch ?mals?|detail\w*|genauer|ausführlicher|schöner|nicer|prettier|(?:ergänz|erweiter|beschrift|radier)\w*|"
    r"was (?:heisst|heißt|bedeutet|meinst)|was ist (?:das|dies\w*|hier)|und (?:was|wie|wo|wer|wenn|dann|jetzt|hier)|"
    r"board|draw\w*|sketch\w*|diagram\w*|box(?:es)?|arrows?|circles?|rows?|columns?|why|example|again|what does|what is (?:that|this|it)|and (?:what|how|where|who|if|then|now))\b", re.I)
_AENDERN = re.compile(r"\b(?:änder|veränder|korrigier|ersetz|färb|füg|streich|entfern|lösch|wisch|nimm|mach|change|add|remove|erase|delete|replace|correct|edit|make|take)\w*\b", re.I)
_DARAN = re.compile(r"\b(?:dazu|davon|daran|darauf|hinzu|dort|it|this|that|these|here)\b|\b(?:[Dd]as|[Ee]s|[Dd]en|[Dd]ie|[Dd]ies\w*)\b(?!\s+(?:[a-zäöü]+\s+)?[A-ZÄÖÜ])")  # "Lösch das", nicht "Lösch die Mail"
_ANDERES = re.compile(r"^(?:bitte |jetzt |kannst du |please |can you )*(?:öffne|starte|spiel|schliess|schließ|klick|such|google|schick|send|open|start|play|close|click|search)\w*\b", re.I)


# "Öffne Word und füg das Modell ein", "Schneid es aus und lad es hoch": Was er mitnehmen will, darf nicht vorher weggewischt werden
_KOPIEREN = re.compile(r"\b(?:kopier\w*|(?:ein|hinzu)?füge?n?|(?:aus)?schneide?n?|(?:hoch)?lade?n?|(?:ab)?speicher\w*|druck\w*|copy|paste|insert|upload|attach|cut|save|print)\b", re.I)
_SCHICKEN = re.compile(r"\b(?:schick|send|leg|pack|häng|put|bild|foto|screenshot|picture)\w*\b", re.I)
_STEHT_DA = re.compile(r"\b(?:tafel|zeichnung|skizze|(?:3\W?d\W?)?mod(?:ell|el)|diagramm?|schaubild|board|drawing|sketch)\b", re.I)


def meint_tafel(satz: str, formen: list[dict]) -> bool:
    """Geht es im neuen Auftrag um das, was auf der Tafel steht ("Und warum?", "Mach das rot", "Was ist mit der Hefe?")? Dann bleibt sie stehen, und
    Claude ergänzt sie. Lieber einmal zu lange stehen lassen als wegwischen, wovon der Nutzer gerade redet."""
    satz = satz.strip()
    if len(satz.split()) <= 40 and (_KOPIEREN.search(satz) and (_STEHT_DA.search(satz) or _DARAN.search(satz)) or _SCHICKEN.search(satz) and _STEHT_DA.search(satz)):
        return True
    if bewegung.meint(satz, formen) or _ANDERS.match(kurz := re.sub(r"[^\w\s]", "", satz).lower().strip()) or _WOHIN.match(kurz):
        return True
    if len(satz.split()) <= 40 and not _ANDERES.search(satz) and (_ZUR_TAFEL.search(satz) or _AENDERN.search(satz) and _DARAN.search(satz)):
        return True
    return any(meint(satz, f.get("text", ""), [w for w in worte(f) if len(kern(w)) > 3 and len(w.split()) < 5]) for f in formen)


# "Kürzer bitte", "Einfacher": So redet man nur über das, was gerade da ist
_ANDERS = re.compile(r"^(?:(?:bitte|und|etwas|viel|noch|ein|bisschen|a|bit|much|das|es|it|geht|jetzt|now|please|mal|erklär|mach|sag|say|make|explain)\s+)*(?:kürzer|länger|einfacher|knapper|leichter|langsamer|verständlicher|deutlicher|ausführlicher|grösser|größer|kleiner|"
                     r"shorter|longer|simpler|easier|slower|clearer|bigger|smaller|briefly)(?:\s+(?:bitte|please|erklären|machen))*$")


# "Ganz nach unten", "Weiter nach links": Steht eine Tafel da, meint es wohl sie (sofort.gilt gibt den Satz darum an Claude)
_WOHIN = re.compile(r"^(?:(?:und|jetzt|mach|schieb|es|sie|noch|bitte|ein|bisschen|etwas|weiter|ganz|mehr|a|bit|further|all|the|way|to)\s+)*(?:nach\s+(?:unten|oben|links|rechts)|(?:down|up|left|right))(?:\s+(?:bitte|please))?$")

_ERKLAER = re.compile(r"\b(?:erklär\w*|explain\w*)\b(?:\s+(?:mir|uns|bitte|mal|doch|me|us|to me|please))*", re.I)


def fragt_weiter(satz: str, formen: list[dict]) -> bool:
    """Strenger als meint_tafel: Geht eine neue Erklärung an derselben Tafel weiter? "Erklär mir das genauer" ja, "Erklär mir die Mitose" nur, wenn sie
    dort steht."""
    rest = _ERKLAER.sub("", satz).strip()
    return meint_tafel(rest, formen) or rest != satz.strip() and len(rest.split()) < 5 and bool(_DARAN.search(rest))


class Modelle:
    def __init__(self, pfad: Path | None = None, uhr=time.time):
        self.pfad, self.uhr = pfad, uhr
        self.alle: dict[str, dict] = {}  # Titel → {"form": ..., "wann": ...}
        self._sperre = threading.RLock()
        self._lade()

    def titel(self) -> list[str]:
        """Zuletzt gebraucht zuerst."""
        with self._sperre:
            return sorted(self.alle, key=lambda t: -self.alle[t]["wann"])

    def vorlage(self, f: dict) -> str | None:
        with self._sperre:
            return finde_titel(sauber(f.get("vorlage", "")), self.titel())

    def loese(self, f: dict) -> tuple[dict, dict]:
        """(so wird es gemerkt, so wird es gezeigt). Mit vorlage: das gemerkte Modell, ein Teil mit gleichem text ändert das alte (was
        nicht genannt ist, bleibt), neue kommen dazu, ohne blendet Teile nur aus. Mit statt stehen die teile, für sich gebaut, am Platz der alten.
        Woran etwas sitzt (an, von, nach), rechnet zusammen.py aus, bevor es gemerkt wird."""
        voll, name, nah = copy.deepcopy(f), None, []
        voll |= {"text": sauber(voll["text"])} if voll.get("text") else {}  # wie auf der Tafel: So findet er Titel und Teile wieder, wie er sie dort liest
        for t in voll.get("teile", []):
            t |= {"text": sauber(t["text"], 32)} if t.get("text") else {}
        statt = [n for n in voll.pop("statt", []) if n.strip()] if voll.get("teile") else []
        neu = set(range(len(voll.get("teile", []))))
        vorlage = voll.pop("vorlage", "").strip() or (self._mit(statt[0]) if statt else "")
        if statt and not vorlage:
            raise TafelFehler("modell: statt ersetzt ein Teil eines gemerkten Modells, und keines hat so ein Teil. vorlage nennen")
        if vorlage and not statt and len(voll.get("teile", [])) > 2 and not voll.get("ohne") and finde(sauber(vorlage), self.titel()) is None:
            vorlage = ""  # ein ganzes neues Modell, und als vorlage ein Name, den es nicht gibt (Opus, 23.12.): Es ist trotzdem alles da
        if vorlage:
            with self._sperre:
                name = finde_titel(sauber(vorlage), self.titel())
                if name is None:
                    raise TafelFehler(f"modell: Kein Modell «{vorlage[:40]}» gemerkt. " + (f"Es gibt: {', '.join(self.titel()[:20])}" if self.alle else "Bitte ganz angeben."))
                alt = copy.deepcopy(self.alle[name]["form"])
            teile, neu = alt["teile"], set()
            if not statt and len(voll.get("teile", [])) > 2 and voll.get("ohne") and not any(nummern(t.get("text", ""), teile) for t in voll["teile"]):
                weg = [i for n in voll["ohne"] for i in nummern(n, teile)]
                if weg and fuer_sich(teile, weg, voll["teile"], nummern):  # "ohne Kläranlage", und dafür ihre Becken um 0 herum: So meint es Haiku, wenn etwas genauer werden soll
                    statt = voll.pop("ohne")
            if statt:
                weg = [nummern(n, teile) for n in statt]
                if not all(weg):
                    raise TafelFehler("modell: statt nennt einen text, den kein Teil hat. " + _namen(teile))
                eigen = [teile[w[0]].get("text") or n for n, w in zip(statt, weg)]
                namen = [next((g for g in teile[w[0]].get("gruppe", ()) if kern(n) != kern(e) and nummern(g, teile) == w), e) for n, w, e in zip(statt, weg, eigen)]
                gruppe, je = ", ".join(dict.fromkeys(namen))[:60], None
                if len(set(namen)) > 1 and set(gemeint := [finde(t.get("text", ""), namen) for t in voll["teile"]]) >= set(namen):  # drei Zeiger durch drei schönere ersetzt: Jeder behält seinen eigenen Namen, statt dass alle drei ein Schild teilen
                    je = {n: w for n, w in zip(namen, weg)}, gemeint
                teile, neu = ersetze(teile, sorted({i for w in weg for i in w}), voll["teile"], gruppe, nummern, je)
                if not voll.get("zerlegt"):  # auseinandergenommen liegen sie nicht mehr beieinander
                    if je is None:
                        voll["zoom"] = voll.get("zoom") or gruppe
                    elif not voll.get("zoom"):
                        nah = [teile[i] for i in sorted(neu)]
            for t in voll.get("teile", []) if not statt else ():
                gleich = [i for i, a in enumerate(teile) if t.get("text") and str(a.get("text", "")).lower() == str(t["text"]).lower()]
                if gleich:
                    alt_teil = dict(teile[gleich[0]])
                    if not t.get("punkte") or _dieselben(t["punkte"], alt_teil.get("punkte", [])):  # abgeschrieben aus der Liste, die er bekam
                        t.pop("punkte", None)
                    else:  # Es soll dorthin, ausser er sagt nochmals, woran es sitzt
                        alt_teil = {k: v for k, v in alt_teil.items() if k not in ("an", "seite", "von", "nach", "enden")}
                    if t.get("farbe") and t["farbe"] != alt_teil.get("farbe"):  # umgefärbt wird, was der Nutzer so will: Dann ist es auch wirklich rot
                        t["gewollt"] = True
                    art = lambda x: ALIAS.get(x, x)  # noqa: E731  "kasten" und "quader" sind dasselbe: Was nicht genannt ist, bleibt
                    teile[gleich[0]] = {**alt_teil, **t} if art(t.get("art", alt_teil["art"])) == art(alt_teil["art"]) else {**({"farbe": alt_teil["farbe"]} if "farbe" in alt_teil else {}), **t}
                    neu |= {gleich[0]} if any(alt_teil.get(k) != teile[gleich[0]].get(k) for k in LAGE) else set()
                elif not t.get("punkte") and not t.get("von") and not t.get("nach") and (ganze := nummern(t.get("text", ""), teile)):  # "Mach den Faulturm rot", wenn er aus feineren Teilen besteht
                    for i in ganze:
                        teile[i] |= {k: t[k] for k in ("farbe", "glas", "ganz") if k in t} | ({"gewollt": True} if t.get("farbe") and t["farbe"] != teile[i].get("farbe") else {})
                elif t not in teile:  # derselbe Aufruf nochmals, nachdem etwas anderes darin falsch war
                    neu.add(len(teile))
                    teile.append(t)
            voll = {**alt, **{k: v for k, v in voll.items() if k != "teile" and v not in ("", None)}, "teile": teile}
        if len(voll.get("teile", [])) > MODELL_TEILE:  # gezeichnet würden nur die ersten
            raise TafelFehler(f"modell: höchstens {MODELL_TEILE} teile, das wären {len(voll['teile'])}. Als eigenes Modell mit neuem text und ohne, oder nur den Ausschnitt genauer bauen")
        setze(voll.get("teile", []), neu, nummern, not statt)
        if name is not None and (doppelt := [i for i in neu if not voll["teile"][i].get("text") and any(voll["teile"][i] == t for j, t in enumerate(voll["teile"]) if j not in neu)]):
            voll["teile"] = [t for i, t in enumerate(voll["teile"]) if i not in doppelt]
        if voll.get("teile"):  # dasselbe Teil nochmals unter einem anderen Namen: "Stunden" und "Stundenzeiger"
            voll["teile"], heisst = bewegung.ohne_doppelte(voll["teile"])
            jetzt = lambda n: heisst.get(str(n).strip().lower(), n)  # noqa: E731
            voll |= {k: [jetzt(n) for n in voll[k]] if isinstance(voll[k], list) else jetzt(voll[k]) for k in ("zoom", "ohne", "hervor") if voll.get(k)}
        if voll.get("schnitt") == "keiner":
            voll["schnitt"] = ""
        if any(t.get("umschliesst") and not t.get("punkte") for t in voll.get("teile", ())):
            raise TafelFehler("modell: umschliesst nennt einen text, den kein Teil hat. " + _namen(voll["teile"]))
        gezeigt = {**voll, "laeuft": bewegung.verlangt(f.get("teile", []))}  # nur, wenn Claude es in diesem Aufruf sagt, nicht jedes Mal, wenn das Modell wieder kommt
        if voll.get("ohne"):
            weg = [nummern(n, voll.get("teile", [])) for n in voll["ohne"]]
            if not all(weg):
                raise TafelFehler("modell: ohne nennt einen text, den kein Teil hat. " + _namen(voll.get("teile", [])))
            gezeigt["teile"] = [t for i, t in enumerate(voll["teile"]) if not any(i in w for w in weg)]
            if name is not None and voll.get("text", name).lower() != name.lower():  # "Elektromotor ohne Gehäuse" ist ein eigenes Modell und hat keines
                voll["teile"] = copy.deepcopy(gezeigt["teile"])
        if voll.get("zoom"):
            nrn = nummern(voll["zoom"], gezeigt.get("teile", []))
            if not nrn:
                raise TafelFehler("modell: zoom nennt einen text, den kein Teil hat. " + _namen(gezeigt.get("teile", [])))
            gezeigt |= {"zoom": nrn[0] + 1, "mit": [n + 1 for n in nrn[1:]]}
        elif nrn := [i for i, t in enumerate(gezeigt.get("teile", []), 1) if any(t is u for u in nah)]:  # hin zu allen, die neu sind
            gezeigt |= {"zoom": nrn[0], "mit": nrn[1:]}
        return voll, gezeigt

    def _mit(self, teil: str) -> str:
        """Das zuletzt gebrauchte Modell, in dem es so ein Teil gibt: falls Claude die vorlage zu nennen vergass."""
        with self._sperre:
            return next((t for t in self.titel() if nummern(teil, self.alle[t]["form"]["teile"])), "")

    def merke(self, voll: dict) -> str:
        """Unter seinem Titel, eine spätere Fassung ersetzt die frühere. "" ohne Titel oder bei einem einzelnen Körper."""
        titel = re.sub(r"\s+", " ", str(voll.get("text", ""))).strip()[:60]
        if not titel or len(voll.get("teile", [])) < 2:
            return ""
        with self._sperre:
            for t in [t for t in self.alle if t.lower() == titel.lower()]:
                del self.alle[t]
            self.alle[titel] = {"form": {k: copy.deepcopy(voll[k]) for k in BLEIBT if k in voll}, "wann": self.uhr()}
            for t in self.titel()[HOECHSTENS:]:
                del self.alle[t]
            self._sichere()
        return titel

    def text(self) -> str:
        """Für Claude, je Auftrag."""
        with self._sperre:
            if not self.alle:
                return ""
            zeilen = [t + (f" ({', '.join(teilnamen(self.alle[t]['form']['teile']))[:160]})" if n < 4 else "") for n, t in enumerate(self.titel()[:12])]
        return "Gemerkte 3D-Modelle (modell mit vorlage): " + "; ".join(zeilen)

    # -- Datei --------------------------------------------------------------------------------------------------------
    def _lade(self) -> None:
        if self.pfad is None or not self.pfad.exists():
            return
        try:
            roh = json.loads(self.pfad.read_text(encoding="utf-8"))
            self.alle = {str(t)[:60]: gut for t, m in roh.items() if (gut := _brauchbar(m))}
            self.alle = {t: self.alle[t] for t in self.titel()[:HOECHSTENS]}
        except (OSError, ValueError, AttributeError, RecursionError):  # beschädigt: neu anfangen, die alte Datei bleibt daneben liegen
            self.alle = {}
            try:
                os.replace(self.pfad, self.pfad.with_suffix(".defekt.json"))
            except OSError:
                pass

    def _sichere(self) -> None:
        if self.pfad is None:
            return
        try:
            neu = self.pfad.with_suffix(".neu")
            neu.write_text(json.dumps(self.alle, ensure_ascii=False), encoding="utf-8")
            os.replace(neu, self.pfad)
        except OSError:  # Platte voll oder gesperrt: Das Modell steht trotzdem auf der Tafel
            pass


def _brauchbar(m) -> dict | None:
    """Ein Eintrag aus der Datei, auf das gekürzt, was zum Modell gehört; None, wenn er sich nicht zeichnen lässt. Sonst scheiterte an einem
    verdorbenen später jeder Auftrag, oder er risse die anderen mit."""
    try:
        f, wann = {k: m["form"][k] for k in BLEIBT if k in m["form"]}, float(m["wann"])
        if f["form"] != "modell" or not 2 <= len(f["teile"]) <= MODELL_TEILE or not all(isinstance(w, str) for t in f["teile"] for w in (t.get("text", ""), *t.get("gruppe", ()))) or not isinstance(f.get("text", ""), str):
            return None
        for d in (f, *f["teile"]):
            if "farbe" in d and d["farbe"] not in FARBEN:
                del d["farbe"]
        bereite(f)
        f["teile"] = bewegung.ohne_doppelte(f["teile"])[0]  # was früher doppelt gemerkt wurde
        return {"form": f, "wann": wann if math.isfinite(wann) else 0.0}
    except (TafelFehler, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None


def _dieselben(a: list, b: list) -> bool:
    return len(a) == len(b) and all(abs(x - y) <= 0.051 for p, q in zip(a, b) for x, y in zip([*p, 0][:3], [*q, 0][:3]))


def _namen(teile: list) -> str:
    return "Teile: " + (", ".join(teilnamen(teile)) or "keines beschriftet")


def beschreibe(teile: list, hoechstens: int = 100_000) -> str:
    """Die Teile mit ihren Massen, kurz: So kann Claude an einem Modell weiterbauen, das nicht mehr im Gespräch steht. Wird es länger als hoechstens
    Zeichen, stehen vom Rest nur noch die Namen da."""
    zahl = lambda v: f"{round(float(v), 1):g}"  # noqa: E731
    aus = []
    for i, t in enumerate(teile, 1):
        t = {**t, **t.get("selbst", {})}  # neben einer Fläche in Claudes Zahlen, nicht in denen des Bildes
        masse = [f"{k} {zahl(t[k])}" for k in ("r", "r2", "innen", "dicke", "mal", "anzahl", "winkel") if t.get(k)]
        if t.get("schritt"):
            masse.append("schritt " + " ".join(map(zahl, t["schritt"])))
        if t.get("um"):
            masse.append("um " + " ".join("[" + " ".join(map(zahl, p)) + "]" for p in t["um"]))
        masse += [f"lauf {t['lauf']}"] if t.get("lauf") else []
        masse += [f"tempo {zahl(t['tempo'])}"] if t.get("tempo") else []
        masse += ([t["farbe"]] if "farbe" in t else []) + [k for k in ("glas", "ganz") if t.get(k)]
        if t.get("profil"):
            masse.append("profil " + " ".join(f"{zahl(p[0] * 100)}%:{zahl(p[1])}" for p in t["profil"][:6]))
        if t.get("ausdruck"):
            masse.insert(0, f"ausdruck {t['ausdruck']}")
        punkte = [" ".join(f"{float(v):.4g}" for v in p) for p in t.get("eben") or t["punkte"]] if t.get("eben") or t.get("selbst") else [" ".join(map(zahl, p)) for p in t.get("punkte", [])]
        masse += [" ".join(f"{k} {t[k]}" for k in ("an", "seite", "von", "nach") if t.get(k))] if any(t.get(k) for k in ("an", "von", "nach")) else []
        masse = [f"umschliesst {', '.join(map(str, t['umschliesst']))}"] if t.get("umschliesst") else masse
        masse += [f"Teil von {t['gruppe'][-1]}"] if t.get("gruppe") else []
        zeile = f"z{i} {t.get('text') or '(ohne Namen)'}: {t['art']} [{'] ['.join(punkte[:4])}{' ...' if len(punkte) > 4 else ''}]" + (", " + ", ".join(masse) if masse else "")
        if sum(len(z) + 2 for z in aus) + len(zeile) > hoechstens:
            return "; ".join(aus) + "; ausserdem " + ", ".join(f"z{n} {u['text']}" for n, u in enumerate(teile[i - 1:], i) if u.get("text"))
        aus.append(zeile)
    return "; ".join(aus)
