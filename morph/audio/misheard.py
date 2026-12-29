"""Misheard fixed commands: "Wideo Modus an", "Stopp Uhr ran", "Tafel unten recht". The speech
recognition writes what it thinks it hears; the sentence then still sounds like the command but
is written differently.

It is compared with the sentences that Morph itself names (hilfe.* in texts.py), once by letters and
once by sound (Cologne phonetics). Only a short whole sentence is meant, and only if no other
command is almost as close. What is surely harmless and sounds exactly the same takes effect at
once; otherwise Morph asks "Meinten Sie ...?". In doubt the sentence goes to Claude, as always.
"""

from __future__ import annotations

import difflib
import functools
import re

from ..common.texts import TEXTS
from ..language.understanding import norm, understand

# Reversible and without an effect outside. Everything that allows more (always listening,
# persistent, number words, account) or ends something is asked first
HARMLESS = frozenset(
    {
        "stoppuhr",
        "videomodus",
        "tafel",
        "denken",
        "wischen",
        "vorlesen",
        "speicher",
        "kosten",
        "kontingent",
        "stimme",
        "schlaf",
    }
)
MAX_WORDS = 6
NEAR, CLEAR, MARGIN = 0.87, 0.9, 0.03
# They sound like a command word and mean something else ("Stumm an" is the opposite of "Stimme an",
# "Switch to the app" is not the API)
OTHER_WORDS = frozenset(
    {
        "stumm",
        "app",
        "hätte",
        "they",
        "bird",
        "votes",
        "quotes",
        "word",
        "words",
        "part",
        "parts",
        "beard",
        "world",
    }
)
# Small words are rarely misheard, and they change what is being talked about: "Was hat die
# gekostet?" asks about a jacket, not about Morph
SMALL_WORDS = frozenset(
    """
        der die das den dem des dies diese dieser dieses diesen er sie es ihn ihm ihr man wir mein
        meine dein deine sein seine this that these those he she it we my your his her its our their
        the a an
        """.split()
)
# this similar every single word must be to count without asking ("mähr" and "mehr", never "Teil"
# and "Tafel")
ALIKE = 0.8
_SOUNDS = (
    ("ph", "f"),
    ("ck", "k"),
    ("qu", "k"),
    ("sch", "s"),
    ("th", "t"),
    ("dt", "t"),
    ("tz", "s"),
    ("ch", "k"),
    ("x", "ks"),
)
_DIGIT = {
    **dict.fromkeys("bp", "1"),
    **dict.fromkeys("dt", "2"),
    **dict.fromkeys("fvw", "3"),
    **dict.fromkeys("gkqc", "4"),
    "l": "5",
    **dict.fromkeys("mn", "6"),
    "r": "7",
    **dict.fromkeys("szß", "8"),
}


def sound(said: str) -> str:
    """How it sounds: consonants in groups, vowels only at the start of a word ("an" and "ein" stay
    different from "zu").
    """
    found = ""
    for word in said.split():
        for first, second in _SOUNDS:
            word = word.replace(first, second)
        digits = [
            ("0" if i == 0 else "") if letter in "aeiouäöüyhj" else _DIGIT.get(letter, "")
            for i, letter in enumerate(word)
        ]
        found += "".join(digits)
    return re.sub(r"(\d)\1+", r"\1", found)


@functools.lru_cache(maxsize=1)
def sentences() -> dict[str, tuple]:
    """Command sentence → (kind, parts), from Morph's own help.

    Sentences with a name in them (folder, routine, program) do not belong here.
    """
    found: dict[str, tuple] = {}
    for text_key, pair in TEXTS.items():
        if not text_key.startswith(("hilfe.", "warum")):
            continue
        for text in pair:
            for sentence in [
                *re.findall(r"«([^«»]+)»", text),
                *(text.split("|") if text_key == "hilfe.liste" else []),
            ]:
                command = understand(sentence)
                # "Merkzettel lesen" sounds like "löschen": deleting is never suggested by Morph
                # itself
                if command.kind == "zettel" and command.parts[0] == "weg":
                    continue
                # "Mach das grösser" is an ordinary sentence without a board
                if command.kind == "tafel" and command.parts[0] == "das":
                    continue
                if (
                    ":" not in sentence
                    and len(sentence.split()) <= MAX_WORDS
                    and command.kind
                    not in (
                        "frei",
                        "ordner",
                        "ablauf",
                        "oeffnen",
                        "schliessen",
                        "anordnen",
                        "ordnen",
                        "gewohnheit",
                        "dauer",
                        "leer",
                        "chat",
                        "schwarm",
                        "raum",
                        "kopie",
                        "sofort",
                    )
                ):
                    found.setdefault(sentence, (command.kind, command.parts))
    return found


def _similarity(first: str, second: str) -> float:
    return difflib.SequenceMatcher(None, first, second, autojunk=False).ratio()


def _word_by_word(first: str, second: str) -> list[tuple[str, str]] | None:
    """The words in which two sentences differ; None: they do not have the same number of words."""
    x, y = first.split(), second.split()
    return (
        [
            (said_word, wanted_word)
            for said_word, wanted_word in zip(x, y, strict=True)
            if said_word != wanted_word
        ]
        if len(x) == len(y)
        else None
    )


def _plain(word: str) -> str:
    return word.translate(str.maketrans("äöüy", "eoui"))


def meant(text: str) -> tuple[str, bool] | None:
    """(command sentence, at once) or None.

    text: without the wake word, not recognised by verstehe().
    """
    said = norm(text)
    if (
        not 1 <= len(said.split()) <= MAX_WORDS
        or len(said) < 5
        or re.search(r"\d", said)
        or OTHER_WORDS & set(said.split())
    ):
        return None
    joined, sound_said, scores = said.replace(" ", ""), sound(said), []
    for sentence, command in sentences().items():
        wanted = norm(sentence)
        wanted_joined = wanted.replace(" ", "")
        if abs(len(wanted_joined) - len(joined)) > 4:
            continue
        by_letters, by_sound = (
            _similarity(joined, wanted_joined),
            _similarity(sound_said, sound(wanted)),
        )
        scores.append(
            (0.55 * by_letters + 0.45 * by_sound, by_letters, by_sound, sentence, command)
        )
    if not scores:
        return None
    best = max(scores)
    if (
        best[0] < NEAR
        or best[1] < 0.72
        or any(score[0] > best[0] - MARGIN for score in scores if score[4] != best[4])
    ):
        return None
    different = _word_by_word(said, norm(best[3]))
    if different and any(
        said_word in SMALL_WORDS or wanted_word in SMALL_WORDS
        for said_word, wanted_word in different
    ):
        return None
    alike = all(
        _similarity(_plain(said_word), _plain(wanted_word)) >= ALIKE
        for said_word, wanted_word in different or ()
    )
    return best[3], best[2] == 1.0 and best[1] >= CLEAR and alike and best[4][0] in HARMLESS
