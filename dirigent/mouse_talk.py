""" "Warte noch", "Ich brauche sie noch fünf Minuten", "Jetzt darfst du": what a short sentence says
about mouse and keyboard while Morph is working.

Only a shortcut for sentences that say nothing else: then it counts at once, even if Claude is
thinking right now. Everything else ("Warte, nimm lieber das andere Bild") goes to Claude like every
other call, and Claude has the tool `maus` for it. Nobody has to learn this by heart.
"""

from __future__ import annotations

import re

from .understanding import norm

# said without a number: "ich brauche sie noch"; "gleich"; "ein paar Minuten"
STILL_S, SOON_S, A_FEW = 120.0, 60.0, 3
_NUMBER = {
    word: number
    for number, words in {
        0.5: "halbe halben half",
        1: "ein eine einen einer one a",
        2: "zwei zwo two",
        3: "drei three",
        4: "vier four",
        5: "fünf five",
        6: "sechs six",
        7: "sieben seven",
        8: "acht eight",
        9: "neun nine",
        10: "zehn ten",
        15: "fünfzehn fifteen",
        20: "zwanzig twenty",
        30: "dreissig dreißig thirty",
    }.items()
    for word in words.split()
}
_DURATION = re.compile(
    r"\b(?:(\d{1,3})|(ein\s+paar|paar|a\s+few|few|a\s+couple(?:\s+of)?)|(\w+))\s+(sekunden?|sek|"
    r"seconds?|sec|minuten?|minütchen|min|minutes?|stunden?|hours?)\b"
)
_STILL = re.compile(
    r"\b(?:warte?n?|gleich|moment|momentchen|augenblick|sekunde|minute|noch|später|brauch\w*|wait|"
    r"hold|second|minute|moment|still|later|need|soon)\b"
)
_FREE = re.compile(
    r"\b(?:darfst|kannst|nimm|weiter|weitermachen|los|frei|fertig|go|ahead|continue|yours|done|"
    r"take)\b|\b(?:hast|have)\b.*\b(?:maus|mouse|sie|it)\b"
)
_NOT = re.compile(r"\b(?:nicht|nich|don\s?t|not|never|nie)\b")
_FILLER = frozenset(
    """
        sorry hey ey ich i brauche brauch brauchs brauchte sie es die der den das maus tastatur
        mouse keyboard noch kurz schnell rasch bitte mal selber selbst gerade grad jetzt erst zuerst
        nein ne nee bin am dran für fürs so etwa ungefähr circa etwas bisschen länger bis dann danke
        okay ok gut ja jo jep lass mir mich hab habe du kannst darfst haben nehmen nimm wieder und
        auch deine dein dir gehört ist hast weiter weitermachen machen mach los frei fertig warte
        wart warten gleich moment momentchen augenblick einen eine ein paar in nach von wegen passt
        schon später nicht wait hold on a the still need it for just please now you can may go ahead
        continue have take done am m im with yours is my your more few couple of second seconds
        minute minutes moment moments soon later not yet to use yes okay alright sekunde sekunden
        sek minuten min minute minütchen stunde stunden hour hours
        """.split()
) | frozenset(_NUMBER)


def duration(text: str) -> float | None:
    """ "noch fünf Minuten" in seconds; None without a time."""
    if (match := _DURATION.search(norm(text))) is None:
        return None
    number = float(match[1]) if match[1] else A_FEW if match[2] else _NUMBER.get(match[3])
    if number is None:
        return None
    return number * (
        1 if match[4].startswith("se") else 3600 if match[4].startswith(("st", "h")) else 60
    )


def interpret(text: str, is_topic: bool) -> tuple[str, float] | None:
    """("noch", seconds) or ("frei", 0), and None if the sentence says something else or more.

    is_topic: is it about that right now (toolbox.mouse_is_the_topic)? Otherwise the sentence has to
    name the mouse.
    """
    said = norm(text)
    words = said.split()
    if (
        not words
        or len(words) > 14
        or not (is_topic or re.search(r"\b(?:maus|mouse)\b", said))
        or any(word not in _FILLER and not word.isdigit() for word in words)
    ):
        return None
    seconds = duration(said)
    if seconds is not None or _STILL.search(said) or _NOT.search(said) and _FREE.search(said):
        return "noch", seconds if seconds is not None else SOON_S if re.search(
            r"\b(?:gleich|moment\w*|augenblick|sekunde|second|kurz)\b", said
        ) else STILL_S
    return ("frei", 0.0) if _FREE.search(said) else None
