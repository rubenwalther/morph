"""What Morph is called and how it addresses the user. One place for everything that hangs on it:
the wake word with its mishearings, the sentences (texts.py), the app and what Claude knows about
itself (api_brain.system_prompt).

- [ohr] name: the chosen name. Empty: the first word in [ohr] weckwoerter, as always.
- [ohr] name_vorher: what Morph still listens to until the new name has been recognised once.
  Afterwards it empties this itself (name_heard).
- [ohr] name_klingt: how the recognition has also written the name ("nowa"), learned when being
  called, never guessed.
- [nutzer] name and anrede ("sie" or "du").

A name is bad as a wake word if it is short (the recognition misses it) or sounds like an everyday
word (then every conversation wakes Morph). check() says so and suggests something better; whoever
wants it all the same may have it. Only words with which sentences begin ("Ich", "Mach", "Stopp")
never work.
"""

from __future__ import annotations

import dataclasses
import difflib
import functools
import re
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ..language.understanding import Command

NAME_MAX, USER_MAX = 14, 40  # characters
# two syllables or more, sound like no everyday word
SUGGESTIONS = (
    "Nova",
    "Atlas",
    "Kepler",
    "Aurora",
    "Watson",
    "Luna",
    "Oskar",
    "Melina",
    "Hektor",
    "Merlin",
)
LONGER = {
    "max": "Maxwell",
    "sam": "Samson",
    "leo": "Leonardo",
    "ben": "Benson",
    "tom": "Tomasso",
    "ava": "Avalon",
    "bob": "Bobby",
    "mia": "Mialena",
    "karl": "Karlson",
    "kim": "Kimura",
    "lia": "Lianna",
    "ada": "Adalina",
}
# With what sentences to Morph begin: as a name, every sentence would be taken for a call (or a stop
# for its name). In addition all the small words from language_choice.py
NEVER = frozenset(
    """
        stopp stop halt ja nein jo nee ok okay hey hallo hi hello danke bitte warte moment abbrechen
        abschicken senden schick weiter zurück fertig yes no thanks please wait cancel send next
        done warum wieso wann wer wohin nochmal nochmals schneller langsamer lauter leiser ruhe
        still wake up
        """.split()
)
# Said in the room, in the video or as the name of a program. The sound is compared too
EVERYDAY = frozenset(
    """
        auto haus hund katze mama papa mutter vater bruder schwester baby kind leute mann frau essen
        wasser kaffee musik video film spiel bild datei ordner fenster browser internet computer
        rechner handy telefon tastatur maus bildschirm seite text wort name nummer zeit tag woche
        monat jahr uhr morgen abend nacht montag dienstag mittwoch donnerstag freitag samstag
        sonntag schule uni arbeit chef lehrer professor freund freundin alter digga bro krass genau
        klar super toll schön gut schlecht richtig falsch lange kurz viel wenig neu alt gross klein
        immer niemals vielleicht natürlich eigentlich sofort später gleich fast mail nachricht
        termin kalender liste aufgabe frage antwort problem fehler idee geld karte konto bank
        strasse stadt zürich berlin deutschland schweiz google claude siri alexa cortana chatgpt
        gemini copilot word excel paint chrome edge brave firefox spotify discord slack teams zoom
        youtube steam windows office outlook normal standard langweilig irgendwas irgendeiner egal
        keiner anders boring something anything house car dog cat mother father brother sister child
        people man woman food water coffee music movie game picture file folder window phone
        keyboard mouse screen page word number time day week month year morning evening night monday
        tuesday wednesday thursday friday saturday sunday school work boss teacher friend dude
        really maybe actually always never later soon money card account street city right wrong
        great nice cool
        """.split()
)

# With this somebody agrees or begins a sentence: if Morph were called that, "Passt, schick es ab"
# from the room would be a call and perhaps the yes to a card
SENTENCE_STARTS = frozenset(
    """
        passt stimmt sicher gerne gern jawohl bestimmt unbedingt trotzdem egal leider entschuldigung
        verstanden einverstanden perfekt prima abgemacht selbstverständlich logisch absolut
        hoffentlich übrigens ausserdem deshalb darum jedenfalls sorry sure certainly definitely
        absolutely exactly perfect agreed alright anyway unfortunately however hopefully
        """.split()
)


# -- sound ----------------------------------------------------------------------------------------
_SOUNDS = tuple(
    (re.compile(pattern), replacement)
    for pattern, replacement in (
        (r"tsch|dsch|dj|^ch(?=[aeiou])", "C"),
        (r"j", "y"),
        (r"sch|sh", "S"),
        (r"ph|v|w", "f"),
        (r"th|dt", "t"),
        (r"ck|qu|q", "k"),
        (r"c(?=[eiy])", "s"),
        (r"c(?!h)", "k"),
        (r"x", "ks"),
        (r"tz|z|ß", "s"),
        (r"e[iy]|a[iy]", "A"),
        (r"i[eh]|ee|ea|y", "i"),
        (r"oo|ou|uh", "u"),
        (r"ä|ae|eh", "e"),
        (r"ah", "a"),
        (r"oh", "o"),
        (r"oe", "ö"),
        (r"ue", "ü"),
        (r"(?<=[aeiouöüA])h", ""),
        (r"er$", "a"),
        (r"b$", "p"),
        (r"d$", "t"),
        (r"g$", "k"),
        (r"(.)\1+", r"\1"),
    )
)


@functools.lru_cache(maxsize=4096)
def sound(word: str) -> str:
    """How it sounds roughly, read in German: "Nowa", "Nofa" and "Nova" become the same, "Nora"
    stays different. Finer than misheard.sound, because a short name has only few consonants.
    """
    lower = word.lower()
    for pattern, replacement in _SOUNDS:
        lower = pattern.sub(replacement, lower)
    return lower


class WakeWords(list):
    """What Morph listens to right now, the first one is its name.

    A list as before; plus what only Morph knows.
    """

    name = ""  # written as the user called it; empty: no name of its own
    default: tuple[str, ...] = ()  # what is in [ohr] weckwoerter
    variants: frozenset = frozenset()  # learned mishearings
    is_new = False  # the name has never been recognised yet


def _split(value: object) -> list[str]:
    return [
        piece for piece in (piece.strip().lower() for piece in str(value or "").split(",")) if piece
    ]


def _section(values: dict, name: str) -> dict:
    section = values.get(name)
    return section if isinstance(section, dict) else {}


def wake_words(values: dict) -> WakeWords:
    """From [ohr]: Morph's name, and as long as it is new, the old one too.

    Without a name of its own exactly the list from the settings.
    """
    hearing = _section(values, "ohr")
    listed = hearing.get("weckwoerter") or []
    default = tuple(
        getattr(listed, "default", ()) or (str(word) for word in listed if str(word).strip())
    )
    name, earlier = str(hearing.get("name") or "").strip(), _split(hearing.get("name_vorher"))
    words = WakeWords(dict.fromkeys([name.lower(), *earlier] if name else [*default, *earlier]))
    words.name, words.default, words.variants, words.is_new = (
        name,
        default,
        frozenset(_split(hearing.get("name_klingt"))) if name else frozenset(),
        bool(earlier),
    )
    return words


@functools.lru_cache(maxsize=4096)
def _is_like(word: str, name: str) -> bool:
    """A word that exists in everyday life counts only if it sounds the same: otherwise "mein" would
    wake one called Melina.
    """
    return (
        sound(word) == sound(name)
        or word not in _everyday()
        and difflib.SequenceMatcher(None, word, name).ratio() >= 0.8
    )


def is_wake_word(word: str, words: Sequence[str]) -> bool:
    """Is this word (in lower case, without punctuation marks) one of the wake words or a typical
    mishearing of one?
    """
    return word in getattr(words, "variants", ()) or any(
        _is_like(word, str(wake_word)) for wake_word in words
    )


def words_of_name(parts: list[str], i: int, words: Sequence[str]) -> int:
    """How many words from parts[i] on are Morph's name: 0 (none), 1, or 2 ("Ke pler": the
    recognition sometimes separates unknown names).
    """
    if is_wake_word(parts[i], words):
        return 1
    name = getattr(words, "name", "").lower()
    return 2 if name and i + 1 < len(parts) and parts[i] + parts[i + 1] == name else 0


# -- is the name any good? ------------------------------------------------------------------------
@dataclasses.dataclass(frozen=True)
class NameCheck:
    name: str  # how it is written; empty if there was none
    # empty: good. Otherwise: leer_, zwei, zeichen, lang, nie, nutzer (does not work), kurz, alltag
    # (works, but is no good idea)
    reason: str = ""
    sounds_like: str = ""  # with alltag: which word
    better: tuple[str, ...] = ()

    @property
    def works(self) -> bool:
        return self.reason in ("", "kurz", "alltag")


def clean(name: object) -> str:
    """ " nova!" becomes "Nova"; own capital letters ("McCoy") stay."""
    cleaned = re.sub(r"\s+", " ", re.sub(r"[^\w\s'’-]|_", " ", str(name or ""))).strip(" '’-")
    return cleaned[:1].upper() + cleaned[1:]


def syllables(word: str) -> int:
    return len(re.findall(r"[aeiouyäöü]+", word.lower()))


@functools.lru_cache(maxsize=1)
def _never() -> frozenset:
    from ..audio.language_choice import _ENGLISH, _GERMAN

    return NEVER | _GERMAN | _ENGLISH


@functools.lru_cache(maxsize=1)
def _everyday() -> frozenset:
    return EVERYDAY | SENTENCE_STARTS | _never()


# "Langweilig" was probably no name; "Ludwig" and "Craig" are names
_ADJECTIVE_ENDING = re.compile(r"(?:lich|isch|haft|(?<![wa])ig)$")


def _sounds_like(name: str) -> str:
    if len(name) > 5 and _ADJECTIVE_ENDING.search(name):
        return name
    # first the word itself
    everyday_words = sorted(
        (word for word in _everyday() if len(word) > 2), key=lambda word: word != name
    )
    return next(
        (
            word
            for word in everyday_words
            if sound(word) == sound(name)
            or difflib.SequenceMatcher(None, word, name).ratio() >= 0.84
        ),
        "",
    )


def check(name: str, user_name: str = "", current_names: Iterable[str] = ()) -> NameCheck:
    """Is the name any good as a wake word?

    current_names: what Morph already listens to, that is not suggested again. user_name: if both
    have the same name, every call for the user would be a wake word.
    """
    cleaned = clean(name)
    lower, reason, similar_to = cleaned.lower(), "", ""
    if not cleaned:
        reason = "leer_"
    elif " " in cleaned:
        reason = "zwei"
    elif not cleaned.isalpha():
        reason = "zeichen"
    elif len(cleaned) > NAME_MAX:
        reason = "lang"
    elif lower in _never():
        reason = "nie"
    elif user_name and any(_is_like(lower, part) for part in user_name.lower().split()):
        reason = "nutzer"
    elif similar_to := _sounds_like(lower):
        reason = "alltag"
    elif len(lower) < 4 or syllables(lower) < 2 and len(lower) < 5:
        reason = "kurz"
    return NameCheck(
        cleaned, reason, similar_to, better(cleaned, user_name, current_names) if reason else ()
    )


def better(
    name: str = "", user_name: str = "", current_names: Iterable[str] = (), count: int = 3
) -> tuple[str, ...]:
    """Names that are good: first what comes close to the wanted one ("Max": Maxwell; "Nova Prime":
    Nova).
    """
    close = [LONGER.get(name.lower(), "")] + (
        [part for part in name.split() if len(part) > 3] if " " in name else []
    )
    found: list[str] = []
    for candidate in [*close, *SUGGESTIONS]:
        candidate = clean(candidate)
        if (
            candidate
            and candidate not in found
            and candidate.lower() not in [str(known).lower() for known in current_names]
            and not has_catch(candidate, user_name)
        ):
            found.append(candidate)
    return tuple(found[:count])


def has_catch(name: str, user_name: str) -> bool:
    """Does this suggestion have a catch itself?"""
    lower = name.lower()
    return (
        " " in name
        or not name.isalpha()
        or len(name) > NAME_MAX
        or lower in _never()
        or len(lower) < 4
        or bool(_sounds_like(lower))
        or bool(user_name)
        and any(_is_like(lower, part) for part in user_name.lower().split())
    )


def learn(heard: str, name: str) -> str:
    """Morph asked the user to call it, and the recognition wrote something similar ("Noah" instead
    of "Nova"): the word it will listen to as well from now on. "": it was something else, or an
    everyday word that it must never listen to.
    """
    words = [
        word
        for word in re.sub(r"[^\w\s]", " ", heard.lower()).split()
        if word not in ("hey", "hallo", "ok", "okay", "hi", "hello")
    ]
    if not words or words[0] in _everyday() or len(words[0]) < 3:
        return ""
    return (
        words[0]
        if difflib.SequenceMatcher(None, sound(words[0]), sound(name)).ratio() >= 0.6
        else ""
    )


# -- what the user says about it ------------------------------------------------------------------
_FROM_NOW = (
    r"(?:(?:ab\s+(?:jetzt|sofort|heute)|von\s+jetzt\s+an|jetzt|nun|bitte|einfach|künftig|"
    r"lieber|doch|wieder|from\s+now\s+on|now|please|just)[\s,]+)*"
)
_A_NAME = r"(?P<n>[^\W\d_][\w'’.-]*(?:\s+[^\W\d_][\w'’.-]*){0,2})"
_ANYWAY = r"(?P<trotz>(?:trotzdem|anyway|still)\s+)?"
_CALL_MORPH = tuple(
    re.compile(rf"^\s*{_FROM_NOW}(?:{pattern})\s*[.!]*\s*$", re.I)
    for pattern in (
        rf"(?:ich\s+)?(?:nenne?|taufe?)\s+(?:ich\s+)?dich\s+{_FROM_NOW}{_ANYWAY}{_A_NAME}",
        rf"(?:du\s+heisst|du\s+heißt|heiss|heiß|heisse|heisst\s+du|"
        rf"heißt\s+du)\s+{_FROM_NOW}{_ANYWAY}{_A_NAME}",
        rf"dein\s+(?:neuer\s+)?name\s+(?:ist|sei|lautet)\s+{_FROM_NOW}{_ANYWAY}{_A_NAME}",
        rf"(?:ich\s+(?:will|möchte|werde)|darf\s+ich|kann\s+ich)"
        rf"\s+dich\s+{_FROM_NOW}{_A_NAME}\s+nennen",
        rf"du\s+sollst\s+{_FROM_NOW}{_A_NAME}\s+heissen",
        rf"hör(?:e)?\s+{_FROM_NOW}auf\s+den\s+namen\s+{_A_NAME}",
        rf"(?:i(?:'ll|\s+will|\s+want\s+to|'d\s+like\s+to)?\s+)?(?:call|name)\s+(?:you|"
        rf"yourself)\s+{_FROM_NOW}{_ANYWAY}{_A_NAME}",
        rf"your\s+(?:new\s+)?name\s+is\s+{_FROM_NOW}{_A_NAME}",
        rf"you(?:'re|\s+are)\s+called\s+{_FROM_NOW}{_A_NAME}",
    )
)
_CALL_USER = tuple(
    re.compile(rf"^\s*{_FROM_NOW}(?:{pattern})\s*[.!]*\s*$", re.I)
    for pattern in (
        rf"(?:nenne?|nennen\s+sie)\s+mich\s+{_FROM_NOW}{_A_NAME}",
        rf"sage?\s+{_FROM_NOW}{_A_NAME}\s+zu\s+mir",
        rf"(?:hallo\s*,?\s+)?ich\s+heisse\s+{_A_NAME}",
        rf"(?:hallo\s*,?\s+)?ich\s+heiße\s+{_A_NAME}",
        rf"mein\s+(?:vor)?name\s+ist\s+{_A_NAME}",
        rf"(?:du\s+(?:kannst|darfst)|sie\s+(?:können|dürfen))"
        rf"\s+mich\s+{_FROM_NOW}{_A_NAME}\s+nennen",
        rf"you\s+(?:can|may)\s+call\s+me\s+{_FROM_NOW}{_A_NAME}",
        rf"call\s+me\s+{_FROM_NOW}{_A_NAME}",
        rf"(?:hi\s*,?\s+|hello\s*,?\s+)?my\s+(?:first\s+)?name\s+is\s+{_A_NAME}",
    )
)
_SAY_DU = re.compile(
    rf"^{_FROM_NOW}(?:du(?:z|tz)e?\s+mich|(?:du\s+(?:kannst|darfst)|sie\s+(?:können|"
    rf"dürfen))\s+(?:mich\s+(?:ruhig\s+|gern\s+)?duzen|(?:ruhig\s+|"
    rf"gern\s+)?du\s+(?:zu\s+mir\s+)?sagen)|sage?\s+{_FROM_NOW}du(?:\s+zu\s+mir)?|"
    rf"(?:wir\s+(?:können|sollten|wollen)|lass\s+uns)\s+(?:uns\s+)?(?:duzen|du\s+sagen)|"
    rf"(?:wir\s+sind|lass\s+uns)\s+per\s+du(?:\s+sein)?|per\s+du)[.!]*$",
    re.I,
)
_SAY_SIE = re.compile(
    rf"^{_FROM_NOW}(?:siez\w*\s+mich|(?:du\s+(?:kannst|sollst|darfst))\s+mich\s+{_FROM_NOW}siezen|"
    rf"sage?\s+{_FROM_NOW}sie\s+zu\s+mir|(?:wir\s+sind|lass\s+uns)\s+per\s+sie(?:\s+sein)?|"
    rf"per\s+sie)[.!]*$",
    re.I,
)
# The same as a question: the user wants it to happen, not instructions for it
_REQUEST = tuple(
    (whom, re.compile(rf"^\s*{pattern}\s*[.!?]*\s*$", re.I))
    for whom, pattern in (
        (
            "du",
            r"(?:(?:kannst|könntest|würdest|magst|willst|darfst)\s+du\s+mich|(?:können|könnten|"
            r"wollen|sollen)\s+wir\s+uns)\s+(?:(?:bitte|auch|einfach|lieber|ab\s+jetzt|"
            r"nicht)\s+)*duzen",
        ),
        (
            "sie",
            r"(?:kannst|könntest|würdest|magst|willst)\s+du\s+mich\s+(?:(?:bitte|auch|einfach|"
            r"lieber|wieder|ab\s+jetzt)\s+)*siezen",
        ),
        (
            "dich",
            rf"(?:(?:darf|kann|könnte|soll)\s+ich\s+dich|(?:kannst|könntest|"
            rf"willst)\s+du\s+dich)\s+{_FROM_NOW}{_A_NAME}\s+nennen",
        ),
        ("mich", rf"(?:kannst|könntest|würdest)\s+du\s+mich\s+{_FROM_NOW}{_A_NAME}\s+nennen"),
    )
)
# The user wants to rename Morph but does not say to what
RENAME = re.compile(
    r"\b(?:umbenennen|umtaufen|rename|(?:anderer?|anderen|neuen|eigenen|different|another|"
    r"new)\s+name[ns]?|anders\s+(?:heissen|nennen)|(?:name|namen)\s+(?:\w+\s+)?(?:ändern|wechseln|"
    r"geben)|ändere?\s+(?:ich\s+)?deinen\s+namen|change\s+your\s+name)\b"
)
# otherwise it is about something else, and every sentence comes by here
_COULD_BE = re.compile(r"\b(?:nenn|tauf|hei(?:ss|ß)|name|call|du[zt]|siez|per\b|sag|hör)")
_AT_THE_END = re.compile(
    r"(?:[\s,]+(?:bitte|please|from\s+now\s+on|ab\s+(?:jetzt|sofort)))+\s*[.!]*\s*$", re.I
)
# "Nenn mich nicht so", "Ich heisse dich willkommen"
_NO_NAME = frozenset(
    """
        nicht so mal du sie es das den dem not that this it anders wie einfach nie keine kein auch
        schon doch noch willkommen
        """.split()
)
# Only if Morph is meant: "Starte das Setup" means the downloaded program, "Zeig mir die Einführung"
# the one in the script, and "Stell dich vor" is said in front of guests
SET_YOURSELF_UP = re.compile(
    r"^(?:(?:bitte|please)\s+)?(?:richte?\s+dich\s+(?:(?:neu|nochmals?|noch\s+(?:einmal|mal)|"
    r"wieder|frisch|komplett|ganz)\s+)*ein|stell\s+dich\s+(?:mir\s+)?(?:nochmals?|neu|"
    r"noch\s+(?:einmal|mal))\s+vor|"
    r"(?:starte?|beginne?|zeige?(?:\s+mir)?|mach|öffne|"
    r"wiederhole?)\s+(?:nochmals?\s+)?deine[n]?\s+(?:einrichtung|einführung|ersten\s+start|"
    r"setup)(?:\s+(?:neu|nochmals?))?|"
    r"set\s+yourself\s+up(?:\s+again)?|(?:start|run|repeat|show(?:\s+me)?)\s+your\s+(?:setup|"
    r"introduction|intro)(?:\s+again)?|introduce\s+yourself\s+again|"
    r"(?:kannst|könntest|willst|magst)\s+du\s+dich\s+(?:(?:jetzt|bitte|mal)\s+)*(?:nochmals?|neu|"
    r"noch\s+(?:einmal|mal))\s+(?:bei\s+mir\s+|mir\s+)?(?:vorstellen|einrichten)|"
    r"(?:(?:können|wollen|sollen)\s+wir|lass\s+uns|machen\s+wir|mache?|starte?|ich\s+(?:will|"
    r"möchte))\s+(?:(?:jetzt|doch|mal|nun|nochmals?)\s+)*(?:das|unser|"
    r"mit\s+dem)\s+kennenlernen(?:\s+(?:machen|weitermachen|nachholen|starten|jetzt|nochmals?))*|"
    r"let\s?s\s+get\s+to\s+know\s+each\s+other)(?:\s+(?:bitte|please))?$"
)


def understood(text: str, said: str) -> tuple[str, ...] | None:
    """A whole sentence about names and forms of address: ("dich", name), ("dich", name,
    "trotzdem"), ("mich", name), ("anrede", "du" or "sie"); None: something else.

    text: as said, without the wake word before it (the spelling of the name counts); said:
    norm(text).
    """
    if not _COULD_BE.search(said) or not 2 <= len(said.split()) <= 12:
        return None
    if hit := next(
        ((whom, match) for whom, pattern in _REQUEST if (match := pattern.match(text))), None
    ):
        whom, match = hit
        if whom in ("du", "sie"):
            return "anrede", whom
        name = match["n"].strip(" .")
        return None if any(word in _NO_NAME for word in name.lower().split()) else (whom, name)
    if text.rstrip().endswith("?"):
        return None
    text, said = _AT_THE_END.sub("", text), _AT_THE_END.sub("", said)
    # "Siez mich doch lieber wieder"
    without = " ".join(
        re.sub(r"\b(?:wieder|ruhig|gerne?|einfach|doch|lieber|jetzt|ab)\b", " ", said).split()
    )
    if _SAY_DU.match(without):
        return "anrede", "du"
    if _SAY_SIE.match(without):
        return "anrede", "sie"
    for whom, patterns in (("dich", _CALL_MORPH), ("mich", _CALL_USER)):
        for pattern in patterns:
            if match := pattern.match(text):
                name = match["n"].strip(" .")
                if any(word in _NO_NAME for word in name.lower().split()) or (
                    whom == "mich" and name.lower() in ("du", "sie")
                ):
                    return None
                return (
                    ("dich", name, "trotzdem")
                    if whom == "dich" and match.groupdict().get("trotz")
                    else (whom, name)
                )
    return None


def quits(text: str, words: Sequence[str]) -> bool:
    """ "Nova beenden", "Beende Nova", "Quit Nova": with a name of its own, "Dirigent beenden" is
    called that.
    """
    name = getattr(words, "name", "").lower()
    return (
        bool(name)
        and re.fullmatch(
            rf"(?:hey )?(?:{re.escape(name)} (?:bitte )?(?:beenden|ausschalten|quit|exit)|"
            rf"(?:beende|quit|exit|close|schalte?) {re.escape(name)}(?: aus)?)",
            " ".join(re.findall(r"\w+", text.lower())),
        )
        is not None
    )


# -- what counts right now, for all who have no settings at hand (texts.T, api_brain.system_prompt)
# ------
_PERSONA = {"de": "", "en": ""}


def own_name(values: dict) -> str:
    """The chosen name, empty without one."""
    hearing = _section(values, "ohr")
    return str(hearing.get("name") or "").strip()


def user_name(values: dict) -> str:
    section = _section(values, "nutzer")
    return " ".join(str(section.get("name") or "").split())[:USER_MAX]


def says_du(values: dict) -> bool:
    section = _section(values, "nutzer")
    return str(section.get("anrede") or "").strip().lower() == "du"


def call_name(values: dict) -> str:
    """What Morph is called by, for sentences: its name, otherwise the first wake word."""
    words = wake_words(values)
    return words.name or (words[0].capitalize() if words else "")


def apply(values: dict) -> None:
    """At the start and after every change: the sentences (texts.T) and the instruction to Claude
    (persona) know the name and the form of address.
    """
    from . import texts

    own, user, informal = own_name(values), user_name(values), says_du(values)
    texts.set_person(own, informal)
    parts = []
    if own:
        parts.append(
            f"Sie heissen {own}: So nennt Sie der Nutzer, auch wo unten ein anderer Name steht. "
            f"Fragt er, wer Sie sind, nennen Sie diesen."
        )
    if user:
        parts.append(f"Der Nutzer heisst {user}. Sprechen Sie ihn nur selten so an.")
    _PERSONA["en"] = " ".join(parts)
    if informal:
        parts.append(
            "Duzen Sie ihn: Was er auf Deutsch von Ihnen hört und liest, steht in der Du-Form, "
            "auch wo unten die Sie-Form verlangt ist."
        )
    _PERSONA["de"] = " ".join(parts)


def persona(language: str) -> str:
    """What Claude has to know about the name and the form of address, for the beginning of the
    instruction; empty as long as nothing is chosen.
    """
    return _PERSONA["en" if language == "en" else "de"]


_FORMER_NAMES = re.compile(
    r"\bdes Dirigent(?:en)\b|\b(?:[Dd]er |[Dd]en |[Dd]em )?(?:Dirigent(?:en)?|Morph|"
    r"Morph)\b(?![-/\\.]\w)"
)


@functools.lru_cache(maxsize=2048)
def with_name(template: str, name: str) -> str:
    """A sentence of the program with its chosen name: "Morph arbeitet hier" becomes "Nova
    arbeitet hier", "des Dirigenten" becomes "von Nova".
    """
    return _FORMER_NAMES.sub(
        lambda match: f"von {name}" if match[0].startswith("des ") else name, template
    )


# -- changing -------------------------------------------------------------------------------------
def _remember(morph: Any, table: str, key: str, value: str) -> None:
    from . import configuration

    morph.config.values.setdefault(table, {})[key] = value
    configuration.save_value(configuration.ROOT / "einstellungen.toml", table, key, value)


def _put_in_force(morph: Any, restart_claude: bool = True) -> None:
    """From now on everywhere: wake word, sentences and the instruction to Claude.

    A prewarmed Claude Code still has the old one and is started anew.
    """
    morph.config["ohr"]["weckwoerter"] = wake_words(morph.config.values)
    apply(morph.config.values)
    if restart_claude:
        subscription = getattr(morph, "ways", {}).get("abo")
        if subscription is not None:
            subscription.write_instructions()
            subscription.discard()
        morph.warm_up()


def rename(morph: Any, name: str) -> None:
    """Morph is called this now.

    It goes on listening to the old name until it has recognised the new one once: otherwise it
    could perhaps not be called at all any more.
    """
    hearing = morph.config["ohr"]
    now = wake_words(morph.config.values)
    cleaned = clean(name)
    if cleaned.lower() == (now[0] if now else ""):
        return
    # "Heiss wieder Morph": the default, without a name of its own
    back = cleaned.lower() in [word.lower() for word in now.default]
    earlier = [
        word for word in now if word != cleaned.lower() and not (back and word in now.default)
    ]
    # never the name itself
    morph.log.write("einstellung", art="name", wert="vorgabe" if back else "eigener")
    _remember(morph, "ohr", "name", "" if back else cleaned)
    _remember(morph, "ohr", "name_vorher", ", ".join(earlier))
    _remember(morph, "ohr", "name_klingt", "")
    hearing["name"] = "" if back else cleaned
    _put_in_force(morph)


def name_heard(morph: Any, text: str) -> None:
    """From the main program, with every sentence: was the new name said?

    Then the recognition has managed it once, and the old one does not work any more.
    """
    words = morph.config["ohr"]["weckwoerter"]
    if not getattr(words, "is_new", False):
        return
    from ..language.understanding import norm

    parts = norm(text).split()
    if parts[:1] and parts[0] in ("hey", "hallo", "ok", "okay", "hi", "hello"):
        parts = parts[1:]
    alone = WakeWords(words[:1])
    alone.name, alone.variants = words.name, words.variants
    if not parts or not words_of_name(parts, 0, alone):
        return
    _remember(morph, "ohr", "name_vorher", "")
    morph.log.write("name_erkannt")
    _put_in_force(morph, restart_claude=False)


def remember_sound(morph: Any, word: str) -> None:
    """From now on Morph listens to this spelling too (learn)."""
    already = _split(morph.config["ohr"].get("name_klingt"))
    if word and word not in already:
        _remember(morph, "ohr", "name_klingt", ", ".join([*already, word][-6:]))
        _put_in_force(morph, restart_claude=False)


def objection(checked: NameCheck) -> str:
    """Why the name is no good idea, and what would be better, in one sentence to be heard."""
    from .texts import T

    reason = (
        "klingt"
        if checked.reason == "alltag" and checked.sounds_like != checked.name.lower()
        else checked.reason.rstrip("_")
    )
    return T(f"name.{reason}", name=checked.name, wort=checked.sounds_like) + (
        " " + T("name.besser", namen=T("name.oder").join(checked.better[:2]))
        if checked.better
        else ""
    )


# that is how the user talks about setting Morph up
FROM_THE_START = re.compile(
    r"\b(?:ein)?richte?\w*\s+dich|\beinricht|\beinführ|\bvorstell|\bstell\w*\s+dich|"
    r"kennen\s?\w*lern|\bset\s?(?:yourself\s+)?up\b|introduc|get\s+to\s+know",
    re.I,
)


def named(name: str, sentences: Iterable[str]) -> bool:
    """Did the user say this name themselves, word for word or sounding the same ("Nowa" for Nova)?

    Otherwise perhaps a page has talked Claude into it.
    """
    own_words = [
        word for sentence in sentences for word in re.findall(r"\w+", str(sentence).lower())
    ]
    words = re.findall(r"\w+", name.lower())
    return bool(words) and all(
        any(word == own_word or sound(word) == sound(own_word) for own_word in own_words)
        for word in words
    )


def written_name(name: str) -> str:
    """How the user's name is written: "alex" becomes "Alex", "McCoy" stays."""
    return " ".join(
        word[:1].upper() + word[1:] for word in " ".join(name.split())[:USER_MAX].split(" ")
    )


def fixed_sentence(morph: Any, command: Command) -> bool:
    """The fixed sentences: "Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir"."""
    from .texts import T

    what, value, *anyway = command.parts
    if what == "anrede":
        _remember(morph, "nutzer", "anrede", value)
        morph.log.write("einstellung", art="anrede", wert=value)
        _put_in_force(morph)
        morph.reply(T(f"anrede.{value}"))
    elif what == "mich":
        name = written_name(value)
        _remember(morph, "nutzer", "name", name)
        morph.log.write("einstellung", art="nutzername", laenge=len(name))
        _put_in_force(morph)
        morph.reply(T("name.freut", name=name))
    else:
        checked = check(value, user_name(morph.config.values), morph.config["ohr"]["weckwoerter"])
        if checked.name.lower() in [
            str(word).lower() for word in wake_words(morph.config.values)[:1]
        ]:
            morph.reply(T("name.schon", name=checked.name))
        elif not checked.works:
            morph.reply(objection(checked))
        elif checked.reason and not anyway:
            morph.everyday._offer(
                T("name.trotzdem_satz", name=checked.name),
                f"{objection(checked)} {T('name.trotzdem', name=checked.name)}",
            )
        else:
            old = morph.wake_name()
            rename(morph, checked.name)
            morph.reply(
                T("name.gewaehlt", name=checked.name, alt=old)
                if morph.config["ohr"]["weckwoerter"].is_new
                else T("name.wieder", name=checked.name)
            )
    return True
