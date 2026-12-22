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

from .tafel import ALIAS, FARBEN, TafelFehler, bereite, sauber, worte

HOECHSTENS, TEILE_MAX = 60, 40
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


def nummer(name: str, teile: list) -> int | None:
    """Stelle eines Teils: sein text oder z7 (das siebte). Heisst ein Zahnrad selbst Z1, ist dieses gemeint."""
    name = sauber(name, 32)
    if (gleich := next((i for i, t in enumerate(teile) if name and str(t.get("text", "")).lower() == name.lower()), None)) is not None:
        return gleich
    if (m := re.fullmatch(r"z(\d{1,2})", str(name).strip().lower())) and 1 <= int(m[1]) <= len(teile):
        return int(m[1]) - 1
    gemeint = finde(name, [t["text"] for t in teile if t.get("text")])
    return next((i for i, t in enumerate(teile) if gemeint and t.get("text") == gemeint), None)


_RUECKFRAGE = re.compile(r"\b(?:erklär\w*|genauer|näher|versteh\w*|verstanden|(?:dies\w*|das|den|welche\w*) teil\w*|\w*zoome\w*|zoom (?:\w+ )?(?:auf|in|an|zu[mr]?|rein|ran|raus|näher|on|into|out)|innen|wie (?:geht|funktioniert) (?:das|es|er|sie)|"
                         r"explain\w*|closer|(?:this|that|which) part|understand|understood|get it|inside|how does (?:it|this|that))\b")


def meint(satz: str, titel: str, namen: list[str]) -> bool:
    """Geht es im neuen Auftrag wohl noch um das Modell, das dasteht? Dann bleibt es stehen, bis Claude so weit ist."""
    t = kern(satz)
    if any(len(k) > 2 and re.search(rf"\b{re.escape(k)}(?:e|en|er|es|ern|n|s)?\b", t) for k in map(kern, [titel, *namen])):  # "Turbinen" meint die Turbine, "Radio" nicht das Rad
        return True
    return bool(_RUECKFRAGE.search(satz.lower())) and len(satz.split()) <= 40


_ZUR_TAFEL = re.compile(  # Worte für die Tafel selbst und Fragen nach dem, was gerade erklärt wurde
    r"\b(?:tafel|zeichn\w*|skizz\w*|diagramm\w*|schaubild|kästchen|kasten|pfeile?|kreis\w*|zeilen?|spalten?|überschrift|warum|wieso|weshalb|beispiel\w*|stimmt das|noch ?mals?|(?:ergänz|erweiter|beschrift|radier)\w*|"
    r"was (?:heisst|heißt|bedeutet|meinst)|was ist (?:das|dies\w*|hier)|und (?:was|wie|wo|wer|wenn|dann|jetzt|hier)|"
    r"board|draw\w*|sketch\w*|diagram\w*|box(?:es)?|arrows?|circles?|rows?|columns?|why|example|again|what does|what is (?:that|this|it)|and (?:what|how|where|who|if|then|now))\b", re.I)
_AENDERN = re.compile(r"\b(?:änder|veränder|korrigier|ersetz|färb|füg|streich|entfern|lösch|wisch|nimm|mach|change|add|remove|erase|delete|replace|correct|edit|make|take)\w*\b", re.I)
_DARAN = re.compile(r"\b(?:dazu|davon|daran|darauf|hinzu|dort|it|this|that|these|here)\b|\b(?:[Dd]as|[Ee]s|[Dd]en|[Dd]ie|[Dd]ies\w*)\b(?!\s+(?:[a-zäöü]+\s+)?[A-ZÄÖÜ])")  # "Lösch das", nicht "Lösch die Mail"
_ANDERES = re.compile(r"^(?:bitte |jetzt |kannst du |please |can you )*(?:öffne|starte|spiel|schliess|schließ|klick|such|google|schick|send|open|start|play|close|click|search)\w*\b", re.I)


def meint_tafel(satz: str, formen: list[dict]) -> bool:
    """Geht es im neuen Auftrag um das, was auf der Tafel steht ("Und warum?", "Mach das rot", "Was ist mit der Hefe?")? Dann bleibt sie stehen, und
    Claude ergänzt sie. Lieber einmal zu lange stehen lassen als wegwischen, wovon der Nutzer gerade redet."""
    satz = satz.strip()
    if len(satz.split()) <= 40 and not _ANDERES.search(satz) and (_ZUR_TAFEL.search(satz) or _AENDERN.search(satz) and _DARAN.search(satz)):
        return True
    return any(meint(satz, f.get("text", ""), [w for w in worte(f) if len(kern(w)) > 3 and len(w.split()) < 5]) for f in formen)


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
            return finde(sauber(f.get("vorlage", "")), list(self.alle))

    def loese(self, f: dict) -> tuple[dict, dict]:
        """(so wird es gemerkt, so wird es gezeigt). Mit vorlage: das gemerkte Modell, ein Teil mit gleichem text ändert das alte (was
        nicht genannt ist, bleibt), neue kommen dazu, ohne blendet Teile nur aus."""
        voll, name = copy.deepcopy(f), None
        voll |= {"text": sauber(voll["text"])} if voll.get("text") else {}  # wie auf der Tafel: So findet er Titel und Teile wieder, wie er sie dort liest
        for t in voll.get("teile", []):
            t |= {"text": sauber(t["text"], 32)} if t.get("text") else {}
        if (vorlage := voll.pop("vorlage", "")).strip():
            with self._sperre:
                name = finde(sauber(vorlage), list(self.alle))
                if name is None:
                    raise TafelFehler(f"modell: Kein Modell «{vorlage[:40]}» gemerkt. " + (f"Es gibt: {', '.join(self.titel()[:20])}" if self.alle else "Bitte ganz angeben."))
                alt = copy.deepcopy(self.alle[name]["form"])
            teile = alt["teile"]
            for t in voll.get("teile", []):
                gleich = [i for i, a in enumerate(teile) if t.get("text") and str(a.get("text", "")).lower() == str(t["text"]).lower()]
                if gleich:
                    alt_teil = teile[gleich[0]]
                    art = lambda x: ALIAS.get(x, x)  # noqa: E731  "kasten" und "quader" sind dasselbe: Was nicht genannt ist, bleibt
                    teile[gleich[0]] = {**alt_teil, **t} if art(t.get("art", alt_teil["art"])) == art(alt_teil["art"]) else {**({"farbe": alt_teil["farbe"]} if "farbe" in alt_teil else {}), **t}
                elif t not in teile:  # derselbe Aufruf nochmals, nachdem etwas anderes darin falsch war
                    teile.append(t)
            voll = {**alt, **{k: v for k, v in voll.items() if k != "teile" and v not in ("", None)}, "teile": teile}
        if len(voll.get("teile", [])) > TEILE_MAX:  # gezeichnet würden nur die ersten
            raise TafelFehler(f"modell: höchstens {TEILE_MAX} teile, das wären {len(voll['teile'])}. Als eigenes Modell mit neuem text und ohne, oder nur den Ausschnitt genauer bauen")
        if voll.get("schnitt") == "keiner":
            voll["schnitt"] = ""
        gezeigt = dict(voll)
        if voll.get("ohne"):
            weg = {nummer(n, voll.get("teile", [])) for n in voll["ohne"]}
            if None in weg:
                raise TafelFehler("modell: ohne nennt einen text, den kein Teil hat. " + _namen(voll.get("teile", [])))
            gezeigt["teile"] = [t for i, t in enumerate(voll["teile"]) if i not in weg]
            if name is not None and voll.get("text", name).lower() != name.lower():  # "Elektromotor ohne Gehäuse" ist ein eigenes Modell und hat keines
                voll["teile"] = copy.deepcopy(gezeigt["teile"])
        if voll.get("zoom"):
            nr = nummer(voll["zoom"], gezeigt.get("teile", []))
            if nr is None:
                raise TafelFehler("modell: zoom nennt einen text, den kein Teil hat. " + _namen(gezeigt.get("teile", [])))
            gezeigt["zoom"] = nr + 1
        return voll, gezeigt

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
            zeilen = [t + (f" ({', '.join(x['text'] for x in self.alle[t]['form']['teile'] if x.get('text'))[:160]})" if n < 4 else "") for n, t in enumerate(self.titel()[:12])]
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
        if f["form"] != "modell" or not 2 <= len(f["teile"]) <= TEILE_MAX or not all(isinstance(t.get("text", ""), str) for t in f["teile"]) or not isinstance(f.get("text", ""), str):
            return None
        for d in (f, *f["teile"]):
            if "farbe" in d and d["farbe"] not in FARBEN:
                del d["farbe"]
        bereite(f)
        return {"form": f, "wann": wann if math.isfinite(wann) else 0.0}
    except (TafelFehler, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None


def _namen(teile: list) -> str:
    return "Teile: " + (", ".join(t["text"] for t in teile if t.get("text")) or "keines beschriftet")


def beschreibe(teile: list) -> str:
    """Die Teile mit ihren Massen, kurz: So kann Claude an einem Modell weiterbauen, das nicht mehr im Gespräch steht."""
    zahl = lambda v: f"{round(float(v), 1):g}"  # noqa: E731
    aus = []
    for i, t in enumerate(teile, 1):
        masse = [f"{k} {zahl(t[k])}" for k in ("r", "r2", "innen", "dicke", "mal", "anzahl", "winkel") if t.get(k)]
        if t.get("schritt"):
            masse.append("schritt " + " ".join(map(zahl, t["schritt"])))
        if t.get("um"):
            masse.append("um " + " ".join("[" + " ".join(map(zahl, p)) + "]" for p in t["um"]))
        masse += ([t["farbe"]] if "farbe" in t else []) + [k for k in ("glas", "ganz") if t.get(k)]
        if t.get("profil"):
            masse.append("profil " + " ".join(f"{zahl(p[0] * 100)}%:{zahl(p[1])}" for p in t["profil"][:6]))
        punkte = [" ".join(map(zahl, p)) for p in t.get("punkte", [])]
        aus.append(f"z{i} {t.get('text') or '(ohne Namen)'}: {t['art']} [{'] ['.join(punkte[:4])}{' ...' if len(punkte) > 4 else ''}]" + (", " + ", ".join(masse) if masse else ""))
    return "; ".join(aus)
