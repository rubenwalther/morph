"""Recognising routines by their meaning, and offering to remember what is repeated. Without Claude,
and without having to say "Ablauf".

- meant_routines(): "Leg die Vorlesung ab wie immer" means the learned routine "Vorlesung ablegen".
  It is only certain if the verb and all things from the name match and the sentence says nothing
  the routine does not know: "Mach meine Mails auf wie immer" is never "Alte Mails löschen", and
  "Schick den Bericht an Lea" never the fixed mail to the boss. Then it is Claude's turn, and Claude
  learns that the routine exists (similar_routines). A question, a negation or a remark never starts
  one.
- RepeatedTasks: if something with several steps went equally well twice, Morph asks a single time
  whether to remember it. A no is final. On disk there are only checksums of the words and actions,
  never what was said (wiederholt.json in the data folder).
"""

from __future__ import annotations

import contextlib
import difflib
import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any

from ..common.configuration import write_atomically
from ..content.documents import _word_stem
from ..language.understanding import FILLER_WORDS, norm

AS_ALWAYS = re.compile(
    r"\b(?:so\s+)?wie\s+(?:immer|sonst(?:\s+(?:auch|immer))?|üblich|gewohnt|gehabt|gewöhnlich|"
    r"(?:das\s+|beim\s+|am\s+)?letzte[sn]?\s+mal|neulich|letztens|besprochen|vereinbart|(?:ich|"
    r"wir)\s+(?:(?:es|das|dir)\s+){0,2}(?:gezeigt|beigebracht|vorgemacht|"
    r"gemacht)(?:\s+(?:habe?n?))?|du\s+(?:es|das)\s+(?:gelernt\s+hast|kennst|immer\s+machst))\b"
    r"|\b(?:same\s+)?(?:as|like)\s+(?:always|usual|last\s+time|the\s+last\s+time|before|"
    r"we\s+did(?:\s+last\s+time)?|i\s+(?:showed|taught)\s+you)\b|\bthe\s+usual\s+way\b"
)
_FILLERS = frozenset(
    """
        der die das den dem des ein eine einen einem einer mein meine meinen meiner von vom zu zum
        zur mit für auf in im ins an am und auch noch wieder bitte so es dann hier da mir dir uns
        heute the a an my this that of to for with and it now again in on into please me kannst
        könntest würdest du can could you jetzt nun schnell einmal ok okay gut hey
        """.split()
)
# separable: "leg ... ab" is "ablegen"
_PREFIXES = frozenset(
    """
        ab auf aus ein an um zu vor weg hoch runter rauf raus rein zusammen herunter hinunter zurück
        durch nach fertig bereit los her hin
        """.split()
)
_GENERAL = frozenset(
    "mach mache tu tue erledige erledig starte start führe führ do run make".split()
)
# This is how a task begins that wants something else, even if all words of a routine are in it
# ("Schreib Tim, er soll die Rechnung ablegen")
_OTHER_TASK = re.compile(
    r"^(?:was|wie|warum|wieso|wann|wo|wer|wem|welche\w*|ist|sind|war|hat|hast|habe|gibt|soll\w*|"
    r"muss\w*|ich|er|sie|wir|wenn|falls|erklär\w*|zeig\w*|sag\w*|schreib|schreibe|frag|such|suche|"
    r"find|finde|lies|erinner\w*|"
    r"what|how|why|when|where|who|which|is|are|was|did|does|has|i|he|she|we|if|explain|show|tell|"
    r"say|ask|write|find|search|remind)\b"
)
_NEGATED = re.compile(
    r"\b(?:nicht|nichts|kein\w*|nie|niemals|ohne|statt|not|no|never|without|instead|don\s?t)\b"
)


# These words explain themselves if the routine asks for a time every time (angaben: "Monat")
_TIME_WORD = re.compile(
    r"^(?:\d+|januar|februar|märz|april|mai|juni|juli|august|september|oktober|november|dezember|"
    r"january|february|march|june|july|october|december|montag|dienstag|mittwoch|donnerstag|"
    r"freitag|samstag|sonntag|monday|tuesday|"
    r"wednesday|thursday|friday|saturday|sunday|gestern|yesterday|letzte[nrsm]?|diese[nrsm]?|"
    r"nächste[nrsm]?|vorige[nrsm]?|last|next|monats?|month|woche|week|jahr(?:es)?|year|kw|quartal|"
    r"quarter)$"
)
_TIME_DETAIL = re.compile(r"monat|datum|woche|tag|jahr|quartal|zeit|month|date|week|day|year", re.I)
# "Schick mir den Bericht": here "mir" is a recipient, otherwise a filler word
_SENDS_TO = re.compile(r"^(?:schick|sende?|mail|schreib|bring|gib|send|write|give|forward|leit)")
_FINAL = re.compile(
    r"lösch|entfern|leer|wegwerf|schick|send|verschick|mail|kündig|bezahl|überweis|bestell|delete|"
    r"remove|empty|send|submit|pay|order",
    re.I,
)


def _stems(text: str) -> list[str]:
    words = norm(text).split()
    stems = [_word_stem(word) for word in words if word not in _FILLERS and not word.isdigit()]
    prefixes = [word for word in words if word in _PREFIXES]
    # "leg ... ab" -> "ableg"; only the verb at the front belongs to it
    stem = [word for word in words if word not in _FILLERS and word not in _PREFIXES][:1]
    return stems + [_word_stem(prefix + _shortened(stem[0])) for prefix in prefixes if stem]


def _shortened(verb: str) -> str:
    return verb.rstrip("e") if len(verb) > 3 else verb


def _verb(words: list[str]) -> str:
    """The verb in the name: the last word in German ("Rechnung ablegen"), the first in English
    ("file an invoice").
    """
    if len(words) > 1 and re.search(r"(?:en|ern|eln)$", words[-1]):
        return words[-1]
    return (
        words[0]
        if len(words) > 1 and re.search(r"\b(?:a|an|the|my)\b", " ".join(words[1:2]))
        else ""
    )


def _words(text: str) -> list[str]:
    return [word for word in norm(text).split() if word not in _FILLERS]


class _Sentence:
    """A sentence that requests something, taken apart; command False: a question, a negation or a
    remark, which never starts a routine.
    """

    def __init__(self, text: str) -> None:
        whole = norm(text)
        match = AS_ALWAYS.search(whole)  # before the filler words: "letztes Mal"
        normalized = " ".join(
            FILLER_WORDS.sub(
                " ", whole[: match.start()] + " " + whole[match.end() :] if match else whole
            ).split()
        )
        normalized = re.sub(
            r"^(?:(?:und|and|ok|okay|hey|so|kannst|könntest|würdest|can|could|you|du|mir|bitte|"
            r"also|dann|noch)\s+)+",
            "",
            normalized,
        )
        self.as_always, self.normalized, self.words = (
            match is not None,
            normalized,
            normalized.split(),
        )
        self.command = (
            bool(normalized)
            and "?" not in text
            and len(text) <= 220
            and not _NEGATED.search(whole)
            and len(self.words) <= (16 if match else 12)
        )

    def verb_match(self, verb: str) -> tuple[str, set[str]]:
        """What the sentence says about a routine with this verb: ("genannt", the words that are the
        verb), ("allgemein", ...) for "mach", "" for something else.

        "auf", "zu", "hin" belong to the verb: "Mach die Mails auf" is no "mach".
        """
        first, prefixes = (
            self.words[0],
            [
                word
                for i, word in enumerate(self.words)
                if word in _PREFIXES and not (word == "ein" and i < len(self.words) - 1)
            ],
        )
        if verb and self.words[-1] == verb:  # "Die Rechnung ablegen"
            return "genannt", {verb}
        if verb and _word_stem(first) == _word_stem(verb) and self.words[-1] not in _PREFIXES:
            return "genannt", {first}
        for prefix in prefixes:  # "Leg ... ab" is "ablegen", "Leg ... hin" is not
            if verb and _word_stem(prefix + _shortened(first)) == _word_stem(verb):
                return "genannt", {first, prefix}
        if first in ("führ", "führe") and self.words[-1] in ("aus", "durch"):
            return "allgemein", {first, self.words[-1]}
        if first in _GENERAL:
            return ("", set()) if prefixes else ("allgemein", {first})
        return "", set()


def _verb_and_things(routine: dict) -> tuple[str, set[str]]:
    """(verb, the things in the name as stems)."""
    words = norm(routine["name"]).split()
    verb = _verb(words)
    return verb, {_word_stem(word) for word in words if word not in _FILLERS and word != verb}


def _unknown_words(sentence: _Sentence, routine: dict, verb_words: set[str]) -> list[str]:
    """What the sentence says and the routine does not know: "an Lea zur Kontrolle", "alle", "3"."""
    verb, things = _verb_and_things(routine)
    known = {
        _word_stem(word)
        for text in (
            routine["titel"],
            routine["wofuer"],
            *routine["schritte"],
            *routine.get("angaben", ()),
        )
        for word in _words(text)
    }
    allows_time = any(_TIME_DETAIL.search(x) for x in routine.get("angaben", ()))
    to_me = (
        {"mir", "uns", "me", "us"}
        if _SENDS_TO.match(sentence.words[0]) or _SENDS_TO.match(verb)
        else set()
    )
    return [
        word
        for word in sentence.words
        if (word not in _FILLERS or word in to_me)
        and word not in verb_words
        and _word_stem(word) not in things | known
        and not (allows_time and _TIME_WORD.match(word))
    ]


def meant_routines(routines: Any, text: str) -> list[dict]:
    """The routines this sentence certainly means: one, two or three equally good ones (then Morph
    asks) or none.

    All things from the name have to be there, the verb has to match, and nothing may be left over
    that the routine does not know. In doubt none: Claude then learns about it (similar_routines).
    routines: LearnedRoutines.entries.values().
    """
    routines, sentence = list(routines), _Sentence(text)
    if not routines or not sentence.command:
        return []
    named: list[dict] = []
    general: list[dict] = []
    stems = {_word_stem(word) for word in sentence.words}
    for routine in routines:
        verb, things = _verb_and_things(routine)
        if not things or not things <= stems:
            continue
        how, verb_words = sentence.verb_match(verb)
        # only the name: "Und jetzt noch die Vorlesung wie immer"
        if (
            not how
            and (sentence.as_always or len(things) > 1)
            and not _OTHER_TASK.match(sentence.normalized)
            and {_word_stem(word) for word in _words(sentence.normalized)} == things
        ):
            how = "allgemein"
        if (
            not how
            or how == "allgemein"
            and not sentence.as_always
            and verb
            or _unknown_words(sentence, routine, verb_words)
        ):
            continue
        (named if how == "genannt" or not verb else general).append(routine)
    matches = named or general
    # "Mach die Mails wie immer" never starts deleting or sending without asking
    if len(matches) == 1 and not named and _FINAL.search(_verb_and_things(matches[0])[0]):
        return []
    return matches if len(matches) <= 3 else []


def similar_routines(routines: Any, text: str) -> list[tuple[str, str]]:
    """(title, what the sentence says about it) of the routines that are close but not certainly
    meant: for Claude.
    """
    sentence = _Sentence(text)
    if not sentence.command or _OTHER_TASK.match(sentence.normalized):
        return []
    similar = []
    for routine in routines:
        verb, things = _verb_and_things(routine)
        how, verb_words = sentence.verb_match(verb)
        if things & {_word_stem(word) for word in sentence.words} and (
            sentence.as_always or how == "genannt"
        ):
            similar.append(
                (
                    routine["titel"],
                    " ".join(_unknown_words(sentence, routine, verb_words)) or sentence.normalized,
                )
            )
    return similar[:2]


# -- went well twice ------------------------------------------------------------------------------
STEPS_FROM, REMEMBERED, DAYS = 3, 40, 45


def _digest(word: str) -> str:
    return hashlib.sha256(f"morph:{word}".encode()).hexdigest()[:10]


class RepeatedTasks:
    def __init__(self, path: Path | None = None, now: Any = time.time) -> None:
        self.path, self.now, self._lock = path, now, threading.Lock()
        self.entries: list[dict] = []  # {"worte": [...], "folge": [...], "zeit", "gefragt"}
        with contextlib.suppress(OSError, ValueError):
            raw = json.loads(path.read_text(encoding="utf-8")) if path else []
            self.entries = (
                [
                    entry
                    for entry in raw
                    if isinstance(entry, dict)
                    and all(isinstance(entry.get(k), list) for k in ("worte", "folge"))
                ][-REMEMBERED:]
                if isinstance(raw, list)
                else []
            )

    def succeeded(self, sentence: str, done: list[str], may_ask: Any = lambda: True) -> bool:
        """A task went well.

        True: it was the second time, and Morph has never asked about it. From then on it counts as
        asked, whatever the answer is. may_ask: if a question does not fit right now, it stays for
        the next time.
        """
        words, sequence = (
            sorted({_digest(stem) for stem in _stems(sentence)}),
            [_digest(self._core(deed)) for deed in done],
        )
        if len(sequence) < STEPS_FROM or len(set(sequence)) < 2 or len(words) < 2:
            return False
        with self._lock:
            similar = [entry for entry in self.entries if self._is_same(entry, words, sequence)]
            should_ask = (
                any(self.now() - float(entry.get("zeit") or 0) < DAYS * 86400 for entry in similar)
                and not any(entry.get("gefragt") for entry in similar)
                and may_ask()
            )
            self.entries = [
                *[entry for entry in self.entries if entry not in similar],
                {
                    "worte": words,
                    "folge": sequence,
                    "zeit": self.now(),
                    "gefragt": should_ask or any(entry.get("gefragt") for entry in similar),
                },
            ][-REMEMBERED:]
            self._save()
            return should_ask

    def was_wrong(self) -> None:
        """The user objected right afterwards ("Nein, ich meinte ..."): the last time does not count
        as a success.
        """
        with self._lock:
            if (
                self.entries
                and not self.entries[-1].get("gefragt")
                and self.now() - float(self.entries[-1].get("zeit") or 0) < 180
            ):
                self.entries.pop()
                self._save()

    @staticmethod
    def _core(deed: str) -> str:
        """What is the same about an action both times: the tool and the name of the button, not the
        typed text.
        """
        name = deed.split("(", 1)[0]
        thing = (
            re.search(r"OK: \w* ?'([^']+)'", deed)
            or (re.search(r"(?:name|titel|url): ([^,)]+)", deed) if name not in ("type",) else None)
            or (re.search(r"text: ([^,)]+)", deed) if name == "key" else None)
        )
        return f"{name}:{norm(thing[1]) if thing else ''}"

    @staticmethod
    def _is_same(entry: dict, words: list[str], sequence: list[str]) -> bool:
        ours, theirs = set(entry["worte"]), set(words)
        return (
            len(ours & theirs) >= 2
            and len(ours & theirs) / len(ours | theirs) >= 0.5
            and difflib.SequenceMatcher(None, entry["folge"], sequence, autojunk=False).ratio()
            >= 0.5
        )

    def _save(self) -> None:
        if self.path is None:
            return
        with contextlib.suppress(OSError):
            write_atomically(self.path, json.dumps(self.entries))
