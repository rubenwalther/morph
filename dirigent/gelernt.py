"""Abläufe am Sinn erkennen, und anbieten, sich Wiederholtes zu merken. Ohne Claude, ohne dass man "Ablauf" sagen muss.

- gemeint(): "Leg die Vorlesung ab wie immer" meint den gelernten Ablauf "Vorlesung ablegen". Sicher ist es nur, wenn das Verb und alle Dinge aus dem Namen passen
  und der Satz nichts sagt, was der Ablauf nicht kennt: "Mach meine Mails auf wie immer" ist nie "Alte Mails löschen", und "Schick den Bericht an Lea" nie der feste
  Versand an die Chefin. Dann ist Claude dran, und er erfährt, dass es den Ablauf gibt (aehnlich). Eine Frage, eine Verneinung oder eine Bemerkung startet nie einen.
- Wiederholt: Ging etwas mit mehreren Schritten zweimal gleich gut, fragt er ein einziges Mal, ob er es sich merken soll. Ein Nein gilt für immer. Auf der Platte
  stehen dafür nur Prüfsummen der Wörter und Handgriffe, nie was gesagt wurde (wiederholt.json im Datenordner).
"""
from __future__ import annotations

import difflib
import hashlib
import json
import re
import threading
import time
from pathlib import Path

from .konfig import _schreibe_ganz
from .ordner import _wortstamm
from .weiche import FUELLWOERTER, norm

WIE_IMMER = re.compile(r"\b(?:so\s+)?wie\s+(?:immer|sonst(?:\s+(?:auch|immer))?|üblich|gewohnt|gehabt|gewöhnlich|(?:das\s+|beim\s+|am\s+)?letzte[sn]?\s+mal|neulich|letztens|besprochen|vereinbart|(?:ich|wir)\s+(?:(?:es|das|dir)\s+){0,2}(?:gezeigt|beigebracht|vorgemacht|gemacht)(?:\s+(?:habe?n?))?|du\s+(?:es|das)\s+(?:gelernt\s+hast|kennst|immer\s+machst))\b"
                       r"|\b(?:same\s+)?(?:as|like)\s+(?:always|usual|last\s+time|the\s+last\s+time|before|we\s+did(?:\s+last\s+time)?|i\s+(?:showed|taught)\s+you)\b|\bthe\s+usual\s+way\b")
_FUELL = frozenset("der die das den dem des ein eine einen einem einer mein meine meinen meiner von vom zu zum zur mit für auf in im ins an am und auch noch wieder bitte so es dann hier da mir dir uns heute the a an my this that of to for with and "
                   "it now again in on into please me kannst könntest würdest du can could you jetzt nun schnell einmal ok okay gut hey".split())
_VORNE = frozenset("ab auf aus ein an um zu vor weg hoch runter rauf raus rein zusammen herunter hinunter zurück durch nach fertig bereit los her hin".split())  # abtrennbar: "leg ... ab" ist "ablegen"
_ALLGEMEIN = frozenset("mach mache tu tue erledige erledig starte start führe führ do run make".split())
# Damit beginnt ein Auftrag, der etwas anderes will, auch wenn alle Wörter eines Ablaufs darin stehen ("Schreib Tim, er soll die Rechnung ablegen")
_ANDERER = re.compile(r"^(?:was|wie|warum|wieso|wann|wo|wer|wem|welche\w*|ist|sind|war|hat|hast|habe|gibt|soll\w*|muss\w*|ich|er|sie|wir|wenn|falls|erklär\w*|zeig\w*|sag\w*|schreib|schreibe|frag|such|suche|find|finde|lies|erinner\w*|"
                      r"what|how|why|when|where|who|which|is|are|was|did|does|has|i|he|she|we|if|explain|show|tell|say|ask|write|find|search|remind)\b")
_VERNEINT = re.compile(r"\b(?:nicht|nichts|kein\w*|nie|niemals|ohne|statt|not|no|never|without|instead|don\s?t)\b")


# Diese Wörter erklären sich selbst, wenn der Ablauf jedes Mal nach einer Zeit fragt (angaben: "Monat")
_ZEIT = re.compile(r"^(?:\d+|januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|january|february|march|june|july|october|december|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|monday|tuesday|"
                   r"wednesday|thursday|friday|saturday|sunday|gestern|yesterday|letzte[nrsm]?|diese[nrsm]?|nächste[nrsm]?|vorige[nrsm]?|last|next|monats?|month|woche|week|jahr(?:es)?|year|kw|quartal|quarter)$")
_ZEIT_ANGABE = re.compile(r"monat|datum|woche|tag|jahr|quartal|zeit|month|date|week|day|year", re.I)
# "Schick mir den Bericht": Dann ist "mir" ein Empfänger, sonst ein Füllwort
_AN = re.compile(r"^(?:schick|sende?|mail|schreib|bring|gib|send|write|give|forward|leit)")
_ENDGUELTIG = re.compile(r"lösch|entfern|leer|wegwerf|schick|send|verschick|mail|kündig|bezahl|überweis|bestell|delete|remove|empty|send|submit|pay|order", re.I)


def _staemme(text: str) -> list[str]:
    worte = norm(text).split()
    aus = [_wortstamm(w) for w in worte if w not in _FUELL and not w.isdigit()]
    vorne = [w for w in worte if w in _VORNE]
    # "leg ... ab" -> "ableg"; nur das Verb vorn gehört dazu
    kern = [w for w in worte if w not in _FUELL and w not in _VORNE][:1]
    return aus + [_wortstamm(v + _kurz(kern[0])) for v in vorne if kern]


def _kurz(verb: str) -> str:
    return verb.rstrip("e") if len(verb) > 3 else verb


def _verb(worte: list[str]) -> str:
    """Das Tun-Wort im Namen: deutsch das letzte ("Rechnung ablegen"), englisch das erste ("file an invoice")."""
    if len(worte) > 1 and re.search(r"(?:en|ern|eln)$", worte[-1]):
        return worte[-1]
    return worte[0] if len(worte) > 1 and re.search(r"\b(?:a|an|the|my)\b", " ".join(worte[1:2])) else ""


def _worte(text: str) -> list[str]:
    return [w for w in norm(text).split() if w not in _FUELL]


class _Satz:
    """Ein Satz, der etwas verlangt, zerlegt; befehl False: eine Frage, eine Verneinung oder eine Bemerkung, damit startet nie ein Ablauf."""

    def __init__(self, text: str):
        ganz = norm(text)
        m = WIE_IMMER.search(ganz)  # vor den Füllwörtern: "letztes Mal"
        t = " ".join(FUELLWOERTER.sub(" ", ganz[:m.start()] + " " + ganz[m.end():] if m else ganz).split())
        t = re.sub(r"^(?:(?:und|and|ok|okay|hey|so|kannst|könntest|würdest|can|could|you|du|mir|bitte|also|dann|noch)\s+)+", "", t)
        self.immer, self.t, self.worte = m is not None, t, t.split()
        self.befehl = bool(t) and "?" not in text and len(text) <= 220 and not _VERNEINT.search(ganz) and len(self.worte) <= (16 if m else 12)

    def tut(self, verb: str) -> tuple[str, set[str]]:
        """Was der Satz zu einem Ablauf mit diesem Verb sagt: ("genannt", welche Wörter das Verb sind), ("allgemein", ...) bei "mach", "" bei etwas anderem.
        "auf", "zu", "hin" gehören zum Verb: "Mach die Mails auf" ist kein "mach"."""
        erstes, vorne = self.worte[0], [w for i, w in enumerate(self.worte) if w in _VORNE and not (w == "ein" and i < len(self.worte) - 1)]
        if verb and self.worte[-1] == verb:  # "Die Rechnung ablegen"
            return "genannt", {verb}
        if verb and _wortstamm(erstes) == _wortstamm(verb) and self.worte[-1] not in _VORNE:
            return "genannt", {erstes}
        for v in vorne:  # "Leg ... ab" ist "ablegen", "Leg ... hin" nicht
            if verb and _wortstamm(v + _kurz(erstes)) == _wortstamm(verb):
                return "genannt", {erstes, v}
        if erstes in ("führ", "führe") and self.worte[-1] in ("aus", "durch"):
            return "allgemein", {erstes, self.worte[-1]}
        if erstes in _ALLGEMEIN:
            return ("", set()) if vorne else ("allgemein", {erstes})
        return "", set()


def _ablauf(a: dict) -> tuple[str, set[str]]:
    """(Verb, die Dinge im Namen als Stämme)."""
    worte = norm(a["name"]).split()
    verb = _verb(worte)
    return verb, {_wortstamm(w) for w in worte if w not in _FUELL and w != verb}


def _fremd(s: _Satz, a: dict, verbworte: set[str]) -> list[str]:
    """Was der Satz sagt und der Ablauf nicht kennt: "an Lea zur Kontrolle", "alle", "3"."""
    verb, dinge = _ablauf(a)
    kennt = {_wortstamm(w) for t in (a["titel"], a["wofuer"], *a["schritte"], *a.get("angaben", ())) for w in _worte(t)}
    zeit = any(_ZEIT_ANGABE.search(x) for x in a.get("angaben", ()))
    an_mich = {"mir", "uns", "me", "us"} if _AN.match(s.worte[0]) or _AN.match(verb) else set()
    return [w for w in s.worte if (w not in _FUELL or w in an_mich) and w not in verbworte and _wortstamm(w) not in dinge | kennt and not (zeit and _ZEIT.match(w))]


def gemeint(alle, text: str) -> list[dict]:
    """Die Abläufe, die dieser Satz sicher meint: einer, zwei oder drei gleich gute (dann fragt er) oder keiner. Alle Dinge aus dem Namen müssen dastehen, das Verb muss
    passen, und nichts darf übrig bleiben, das der Ablauf nicht kennt. Im Zweifel keiner: Claude erfährt dann von ihm (aehnlich). alle: ablaeufe.Ablaeufe.alle.values()."""
    alle, s = list(alle), _Satz(text)
    if not alle or not s.befehl:
        return []
    genannt, allgemein, staemme = [], [], {_wortstamm(w) for w in s.worte}
    for a in alle:
        verb, dinge = _ablauf(a)
        if not dinge or not dinge <= staemme:
            continue
        wie, verbworte = s.tut(verb)
        if not wie and (s.immer or len(dinge) > 1) and not _ANDERER.match(s.t) and {_wortstamm(w) for w in _worte(s.t)} == dinge:  # nur der Name: "Und jetzt noch die Vorlesung wie immer"
            wie = "allgemein"
        if not wie or wie == "allgemein" and not s.immer and verb or _fremd(s, a, verbworte):
            continue
        (genannt if wie == "genannt" or not verb else allgemein).append(a)
    treffer = genannt or allgemein
    if len(treffer) == 1 and not genannt and _ENDGUELTIG.search(_ablauf(treffer[0])[0]):  # "Mach die Mails wie immer" startet nie ungefragt ein Löschen oder Senden
        return []
    return treffer if len(treffer) <= 3 else []


def aehnlich(alle, text: str) -> list[tuple[str, str]]:
    """(Titel, was der Satz dazu sagt) der Abläufe, die nahe liegen, aber nicht sicher gemeint sind: für Claude."""
    s = _Satz(text)
    if not s.befehl or _ANDERER.match(s.t):
        return []
    aus = []
    for a in alle:
        verb, dinge = _ablauf(a)
        wie, verbworte = s.tut(verb)
        if dinge & {_wortstamm(w) for w in s.worte} and (s.immer or wie == "genannt"):
            aus.append((a["titel"], " ".join(_fremd(s, a, verbworte)) or s.t))
    return aus[:2]


# -- Zweimal gut gelaufen ----------------------------------------------------------------------------------------------------------------------------
SCHRITTE_AB, MERKT, TAGE = 3, 40, 45


def _summe(wort: str) -> str:
    return hashlib.sha256(f"morph:{wort}".encode()).hexdigest()[:10]


class Wiederholt:
    def __init__(self, pfad: Path | None = None, jetzt=time.time):
        self.pfad, self.jetzt, self._sperre = pfad, jetzt, threading.Lock()
        self.alle: list[dict] = []  # {"worte": [...], "folge": [...], "zeit", "gefragt"}
        try:
            roh = json.loads(pfad.read_text(encoding="utf-8")) if pfad else []
            self.alle = [e for e in roh if isinstance(e, dict) and all(isinstance(e.get(k), list) for k in ("worte", "folge"))][-MERKT:] if isinstance(roh, list) else []
        except (OSError, ValueError):
            pass

    def gelungen(self, satz: str, getan: list[str], darf=lambda: True) -> bool:
        """Ein Auftrag lief gut. True: Es war das zweite Mal, und danach hat er noch nie gefragt. Ab dann gilt es als gefragt, wie die Antwort auch ausfällt. darf: Passt eine Frage gerade nicht, bleibt sie für das nächste Mal."""
        worte, folge = sorted({_summe(s) for s in _staemme(satz)}), [_summe(self._kern(g)) for g in getan]
        if len(folge) < SCHRITTE_AB or len(set(folge)) < 2 or len(worte) < 2:
            return False
        with self._sperre:
            aehnlich = [e for e in self.alle if self._gleich(e, worte, folge)]
            fragen = any(self.jetzt() - float(e.get("zeit") or 0) < TAGE * 86400 for e in aehnlich) and not any(e.get("gefragt") for e in aehnlich) and darf()
            self.alle = [*[e for e in self.alle if e not in aehnlich], {"worte": worte, "folge": folge, "zeit": self.jetzt(), "gefragt": fragen or any(e.get("gefragt") for e in aehnlich)}][-MERKT:]
            self._sichere()
            return fragen

    def war_falsch(self) -> None:
        """Er widersprach gleich danach ("Nein, ich meinte ..."): Das letzte Mal zählt nicht als gelungen."""
        with self._sperre:
            if self.alle and not self.alle[-1].get("gefragt") and self.jetzt() - float(self.alle[-1].get("zeit") or 0) < 180:
                self.alle.pop()
                self._sichere()

    @staticmethod
    def _kern(getan: str) -> str:
        """Was an einem Handgriff beide Male gleich ist: das Werkzeug und der Name des Knopfs, nicht der getippte Text."""
        name = getan.split("(", 1)[0]
        ding = re.search(r"OK: \w* ?'([^']+)'", getan) or (re.search(r"(?:name|titel|url): ([^,)]+)", getan) if name not in ("type",) else None) or (re.search(r"text: ([^,)]+)", getan) if name == "key" else None)
        return f"{name}:{norm(ding[1]) if ding else ''}"

    @staticmethod
    def _gleich(e: dict, worte: list[str], folge: list[str]) -> bool:
        a, b = set(e["worte"]), set(worte)
        return len(a & b) >= 2 and len(a & b) / len(a | b) >= 0.5 and difflib.SequenceMatcher(None, e["folge"], folge, autojunk=False).ratio() >= 0.5

    def _sichere(self) -> None:
        if self.pfad is None:
            return
        try:
            _schreibe_ganz(self.pfad, json.dumps(self.alle))
        except OSError:
            pass
