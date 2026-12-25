""""Warte noch", "Ich brauche sie noch fünf Minuten", "Jetzt darfst du": Was ein kurzer Satz über Maus und Tastatur sagt, während Morph arbeitet.

Nur eine Abkürzung für Sätze, die nichts anderes sagen: Dann gilt es sofort, auch wenn Claude gerade denkt. Alles andere ("Warte, nimm lieber das andere Bild") geht wie jeder Zuruf an Claude, und der
hat dafür das Werkzeug `maus`. Auswendig lernen muss das niemand."""
from __future__ import annotations

import re

from .weiche import norm

NOCH_S, GLEICH_S, EIN_PAAR = 120.0, 60.0, 3  # ohne Zahl gesagt: "ich brauche sie noch"; "gleich"; "ein paar Minuten"
_ZAHL = {w: n for n, worte in {0.5: "halbe halben half", 1: "ein eine einen einer one a", 2: "zwei zwo two", 3: "drei three", 4: "vier four", 5: "fünf five", 6: "sechs six", 7: "sieben seven", 8: "acht eight",
                              9: "neun nine", 10: "zehn ten", 15: "fünfzehn fifteen", 20: "zwanzig twenty", 30: "dreissig dreißig thirty"}.items() for w in worte.split()}
_DAUER = re.compile(r"\b(?:(\d{1,3})|(ein\s+paar|paar|a\s+few|few|a\s+couple(?:\s+of)?)|(\w+))\s+(sekunden?|sek|seconds?|sec|minuten?|minütchen|min|minutes?|stunden?|hours?)\b")
_NOCH = re.compile(r"\b(?:warte?n?|gleich|moment|momentchen|augenblick|sekunde|minute|noch|später|brauch\w*|wait|hold|second|minute|moment|still|later|need|soon)\b")
_FREI = re.compile(r"\b(?:darfst|kannst|nimm|weiter|weitermachen|los|frei|fertig|go|ahead|continue|yours|done|take)\b|\b(?:hast|have)\b.*\b(?:maus|mouse|sie|it)\b")
_NICHT = re.compile(r"\b(?:nicht|nich|don\s?t|not|never|nie)\b")
_FUELL = frozenset("sorry hey ey ich i brauche brauch brauchs brauchte sie es die der den das maus tastatur mouse keyboard noch kurz schnell rasch bitte mal selber selbst gerade grad jetzt erst zuerst nein ne nee bin am dran für fürs so etwa "
                   "ungefähr circa etwas bisschen länger bis dann danke okay ok gut ja jo jep lass mir mich hab habe du kannst darfst haben nehmen nimm wieder und auch deine dein dir gehört ist hast weiter weitermachen machen mach "
                   "los frei fertig warte wart warten gleich moment momentchen augenblick einen eine ein paar in nach von wegen passt schon später nicht "
                   "wait hold on a the still need it for just please now you can may go ahead continue have take done am m im with yours is my your more few couple of second seconds minute minutes moment moments soon later not yet to use yes okay alright "
                   "sekunde sekunden sek minuten min minute minütchen stunde stunden hour hours".split()) | frozenset(_ZAHL)


def dauer(text: str) -> float | None:
    """"noch fünf Minuten" in Sekunden; None ohne Zeitangabe."""
    if (m := _DAUER.search(norm(text))) is None:
        return None
    n = float(m[1]) if m[1] else EIN_PAAR if m[2] else _ZAHL.get(m[3])
    if n is None:
        return None
    return n * (1 if m[4].startswith("se") else 3600 if m[4].startswith(("st", "h")) else 60)


def deute(text: str, thema: bool) -> tuple[str, float] | None:
    """("noch", Sekunden) oder ("frei", 0), und None, wenn der Satz etwas anderes sagt oder mehr. thema: Geht es gerade darum (werkzeuge.maus_thema)? Sonst muss er die Maus nennen."""
    t = norm(text)
    worte = t.split()
    if not worte or len(worte) > 14 or not (thema or re.search(r"\b(?:maus|mouse)\b", t)) or any(w not in _FUELL and not w.isdigit() for w in worte):
        return None
    s = dauer(t)
    if s is not None or _NOCH.search(t) or _NICHT.search(t) and _FREI.search(t):
        return "noch", s if s is not None else GLEICH_S if re.search(r"\b(?:gleich|moment\w*|augenblick|sekunde|second|kurz)\b", t) else NOCH_S
    return ("frei", 0.0) if _FREI.search(t) else None
