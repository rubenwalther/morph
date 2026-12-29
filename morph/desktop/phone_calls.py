"""Calling someone, hanging up, muting and unmuting, in one go and never by coordinates: "Ruf Alex
auf Discord an", "Leg auf", "Entmute mich".

Done by Claude alone, one call in Discord took 17 tool calls, two cards and 28 seconds. Every step
of it is fixed here: get the program, find the person (first among the latest chats, then in the
search), open their chat, check that it really is theirs, and press the button by its name
(buttons.py). Two ways lead here: the fixed sentence without Claude (quick_actions.py) and Claude's
tool `anruf`.

Nothing is ever guessed. If someone only has a similar name ("Mama" and "Mamadou"), Morph asks
whether that person is meant. If several have the name and it is not exactly one of the latest
chats, it asks which one and remembers the answer. The button is only pressed once the field for the
message, the head of the chat or a new title names this person: the old title does not count, it
lags behind. Every action goes through the same gate as one of Claude's. A "Stopp" while it rings or
right afterwards hangs up (after_stop).
"""

from __future__ import annotations

import difflib
import re
import threading
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Any

from ..common import texts
from ..common.deeds import one_line
from ..common.texts import T
from ..language.recipient import (
    _VIEWS,
    ENTRY_ROLES,
    from_field,
    from_title,
    from_window,
    short_name,
)
from ..language.understanding import (
    is_question,
    is_rather_not,
    is_yes_to_offer,
    no_to_offer,
    norm,
    without_wake_word,
)
from ..safety.gatekeeper import HOST_APPS, is_chat_search, normalized, why_blocked
from . import buttons
from .sequence import StepSequence, Stuck

PROGRAMS = {
    "discord": ("Discord", ("discord.exe",)),
    "whatsapp": ("WhatsApp", ("whatsapp.exe", "whatsapp.root.exe", "whatsappdesktop.exe")),
    "teams": ("Microsoft Teams", ("ms-teams.exe", "teams.exe")),
    "slack": ("Slack", ("slack.exe",)),
    "zoom": ("Zoom", ("zoom.exe",)),
}
# opens the search for a person. To the best of our knowledge; only Discord has been confirmed by a
# log
SEARCH_KEYS = {"discord": "ctrl+k", "slack": "ctrl+k", "teams": "ctrl+e", "whatsapp": "ctrl+f"}
# until the window is in front; until a program that has just been started shows something
IN_FRONT_S, START_S = 2.0, 20.0
# until the cursor is in the search field; until there are results
SEARCH_FIELD_S, SEARCH_S = 1.5, 2.5
# for this long the results have to stay the same; Teams and Slack ask the network for them
STEADY_S = {"discord": 0.3, "whatsapp": 0.3}
CLOSED_S = 0.8  # until the search is closed after Escape
# until the chat is open; until the button is there; until it can be seen that it rings
OPEN_S, BUTTON_S, RINGS_S = 4.0, 3.0, 3.0
_BUTTONS = frozenset({"button", "splitbutton", "menuitem", "custom", "group"})
STOP_HANGS_UP_S = 8.0  # for this long after pressing the call button "Stopp" means the call
MAX_CHOICE = 4  # this many are named to choose from

TOOL = {
    "name": "anruf",
    "description": "Ruft jemanden in Discord, WhatsApp, Teams oder Slack an, legt auf, schaltet "
    "das Mikrofon des Nutzers dort stumm oder laut, alles in einem Schritt und "
    "ohne Bild dazwischen. Immer so, statt selbst zu suchen und zu "
    "klicken. was: anrufen, video, auflegen, stumm, laut. wen: der Name, wie der Nutzer ihn sagt. "
    "programm: discord, whatsapp, teams, slack oder zoom; fehlt es, gilt das vordere.",
    "input_schema": {
        "type": "object",
        "required": ["was"],
        "additionalProperties": False,
        "properties": {
            "was": {"type": "string", "enum": ["anrufen", "video", "auflegen", "stumm", "laut"]},
            "wen": {"type": "string"},
            "programm": {"type": "string", "enum": list(PROGRAMS)},
        },
    },
}

# -- the sentence ---------------------------------------------------------------------------------
# First everything goes that says where ("auf Discord") and how ("per Video"), and the filler words:
# they can be anywhere. What is left is the core ("ruf alex an").
_WHERE = re.compile(
    r"\s*\b(?:auf|über|via|per|in|bei|mit|on|over|with|through|"
    r"using)\s+(?P<p>(?:mi[ck]rosoft\s+)?teams|dis[ck]\s?[ck]?ord|whats?\s?app|slack|zoom)\b"
)
_VIDEO = re.compile(
    r"\s*\b(?:per|mit|als|on|with)\s+(?:video(?:\s?(?:anruf|call))?|kamera|camera|bild)\b"
)
_FILLER = re.compile(
    r"\s*\b(?:mal|bitte|kurz|schnell|jetzt|gleich|doch|noch\s?mals?|noch\s+einmal|wieder|zurück|"
    r"einfach|please|quickly|now|again|back)\b"
)
_PROGRAM_OF = {
    "m": "teams",
    "t": "teams",
    "d": "discord",
    "w": "whatsapp",
    "s": "slack",
    "z": "zoom",
}
_CAN = (
    r"(?:(?:(?:kannst|könntest|würdest)\s+du(?:\s+mir)?|ich\s+(?:will|möchte|muss)|lass\s+uns|"
    r"(?:can|could|would)\s+you|i\s+(?:want|need)\s+to|let\s+s)\s+)?"
)
_WHOM = r"(?:(?:den|die)\s+)?(?P<wen>\w+(?:\s\w+){0,3})"
CALL = tuple(
    re.compile(rf"^{_CAN}{x}$")
    for x in (
        rf"rufe?\s+{_WHOM}\s+an",
        rf"{_WHOM}\s+anrufen",
        rf"(?:starte?|mache?)\s+(?:(?:einen|den|nen)\s+)?(?P<video>video\s?)?(?:sprach\s?|"
        rf"audio\s?)?(?:anruf|call)\s+(?:mit|an|zu|bei)\s+{_WHOM}",
        rf"(?P<video>video\s?)?(?:voice\s?)?(?:call|(?P<knapp>ring|"
        rf"phone))(?:\s+up)?\s+(?!of\b){_WHOM}",
        rf"give\s+{_WHOM}\s+a\s+(?P<video>video\s?)?(?:voice\s?)?(?:call|ring)",
        rf"(?:start|make)\s+a\s+(?P<video>video\s?)?(?:voice\s?)?call\s+(?:with|to)\s+{_WHOM}",
    )
)
# Whoever has one of these as a name has not been named ("Ruf ihn an", "Call it a day"): at most
# Claude knows who is meant. The emergency number is never dialled like this in passing
_NO_NAME = frozenset(
    """
        ich du er sie es wir ihr mich dich ihn uns euch mir dir ihm ihnen sich man jemand jemanden
        alle alles niemand niemanden der die das den dem ein eine einen einer mein meine meinen
        meiner dein deine soll sollen will muss kann wann wie wer wen was wo warum ob nicht nie kein
        keinen zurück sein seine an auf in mit bei i me you him her it us them this that these those
        everyone someone back my your the a not up off out for
        """.split()
)
_MORE = frozenset(
    """
        und oder dass weil ob wenn nicht nie and or if when not later then polizei feuerwehr notruf
        ambulanz krankenwagen sanität police ambulance emergency 911 112 117 118 144
        """.split()
)
HANG_UP = re.compile(
    rf"^{_CAN}(?:lege?(?:\s+(?:den|das|diesen)\s+(?:anruf|telefon|hörer))?\s+auf|auflegen|"
    rf"beende?\s+(?:den|diesen|das)\s+(?:anruf|call|telefonat)|hang\s+up(?:\s+(?:the|this|"
    rf"my)\s+(?:call|phone))?|(?:end|leave)\s+(?:the|this|my)\s+call)$"
)
_MY_MIC_DE, _MY_MIC_EN = (
    r"mein(?:en)?\s+(?:mikro(?:fon)?|mic|ton)",
    (
        r"my\s+(?:mic|mike|"
        r"microphone)"
    ),
)
MICROPHONE = (
    (
        "auf",
        re.compile(
            rf"^{_CAN}(?:(?:ent\s?mut\w*|un\s?mute?|entstumm\w*)\s+(?:mich|me|{_MY_MIC_DE}|"
            rf"{_MY_MIC_EN})|(?:mich|{_MY_MIC_DE})\s+(?:ent\s?muten|entstummen)|"
            rf"{_MY_MIC_DE}\s+(?:einschalten|anschalten|anmachen)|"
            rf"hebe?\s+meine\s+stummschaltung\s+auf|"
            rf"(?:mache?|schalte?|stelle?)\s+(?:mich\s+(?:laut|hörbar|unstumm|"
            rf"nicht\s+mehr\s+stumm)|{_MY_MIC_DE}\s+(?:an|ein|laut))|"
            rf"turn\s+(?:(?:back\s+)?on\s+{_MY_MIC_EN}|{_MY_MIC_EN}\s+(?:back\s+)?on))$"
        ),
    ),
    (
        "zu",
        re.compile(
            rf"^{_CAN}(?:mute?\s+(?:mich|me|{_MY_MIC_DE}|{_MY_MIC_EN})|(?:mich|"
            rf"{_MY_MIC_DE})\s+(?:muten|stumm\s?schalten|stumm\s?stellen)|"
            rf"{_MY_MIC_DE}\s+(?:ausschalten|ausmachen)|"
            rf"(?:mache?|schalte?|stelle?)\s+(?:mich\s+stumm|{_MY_MIC_DE}\s+(?:aus|stumm))|"
            rf"turn\s+(?:off\s+{_MY_MIC_EN}|{_MY_MIC_EN}\s+off))$"
        ),
    ),
)
# Does the user want to call someone in this clause? Only what they ask for counts ("ruf ihn dann
# an", "kannst du Tom anrufen", "call Tom", "Klick auf Anrufen"), not every "ruf", "angerufen" or
# "ring" in it
_THEN = r"(?:und|oder|aber|dann|danach|anschliessend|sonst|and|or|but|then|after\s+that)"
_PARTICLE = (
    rf"(?:an|zurück)(?=\s*$|\s+(?:{_THEN}|bitte|jetzt|wenn|falls|sobald|damit|weil|auf|"
    rf"über|per|via|mit)\b)"
)
_NOT_THE_USER = (
    r"(?:er|sie|man|wir|ihr|mich|dich|uns|euch|soll\w*|woll\w*|will|hat\w*|wird|"
    r"muss\w*|kann|konnt\w*|darf|wer|wen|wann|dass|ob|weil|wenn|erinner\w*|merk|"
    r"vergiss|schreib\w*|sag\w*|frag\w*)"
)
_WISH = re.compile(
    rf"(?:^|\b{_THEN}\s+)(?:(?:bitte|mal|jetzt|gleich|doch|einfach|kurz|schnell|noch|auch|dann|"
    rf"danach|ja|ok|okay|hey|please|now|just|also)\s+)*(?:"
    rf"rufe?(?:n\s+sie)?\s+(?:(?!mich\b|uns\b|auf\s*$|auf\s+{_THEN}\b)\w+\s+){{0,8}}?{_PARTICLE}|"
    rf"(?:(?:kannst|könntest|würdest|magst)\s+du|ich\s+(?:will|möchte|muss|würde)|lass\s+uns|"
    rf"du\s+(?:sollst|kannst|darfst)|versuche?|probiere?|"
    rf"dass\s+du)\s+(?:(?!{_NOT_THE_USER}\b)\w+\s+){{0,6}}?(?:anrufen|zurückrufen|anzurufen|"
    rf"anrufst|telefonieren|zu\s+telefonieren)\b|"
    rf"(?:(?!{_NOT_THE_USER}\b|ich\b)\w+\s+){{1,4}}?(?:anrufen|zurückrufen)\s*(?:$|bitte\b)|"
    rf"telefoniere?\s+(?:\w+\s+){{0,2}}?mit\b|"
    r"(?:starte?|mache?|beginne?|klicke?|drücke?|tippe?|start|make|place|click|press|hit|"
    r"tap)\s+(?:(?!vom?\b|für\b|bild\b|of\b)\w+\s+){0,4}?(?:\w*anruf(?:en)?|(?:voice|video)?call|"
    r"huddle|telefon\w*|(?:telefon)?hörer|phone)\b(?!\s+of\b)|"
    r"(?:(?:can|could|would|will)\s+you\s+|i\s+(?:want|need)\s+(?:you\s+)?to\s+|let\s?s\s+|"
    r"try\s+to\s+)?(?:(?:please|just|quickly)\s+)*(?:(?:call|ring|phone|dial)(?:\s+up)?\s+(?!of\b|"
    r"it\b|me\b|us\b|you\b|for\b|für\b|duty\b)\w+|give\s+(?!me\b|"
    r"us\b)(?:\w+\s+){1,4}?a\s+(?:\w+\s+)?(?:call|ring|buzz)\b))"
)
# after the colon comes what the user wants to have written
_WRITES = re.compile(
    r"\b(?:schreib\w*|schick\w*|sag|sage|antworte\w*|frag|frage|notier\w*|write|send|say|tell|"
    r"text|reply|ask|note)\b"
)
# "... und ruf ihn an": who that is stands further ahead
_HIM_HER = re.compile(r"\b(?:ihn|sie|ihm|ihr|ihnen|den|die|diesen|diese|him|her|them|dort|da)\b")
_NOT_AFTER_ALL = re.compile(r"\b(?:nicht|nie|kein\w*|not|don\s?t|never|no)\b")


def command(text: str) -> tuple[str, ...] | None:
    """text: understanding.norm(text).

    ("anruf", program, whom, "sprache" or "video"), ("auflegen", program), ("mikro", "zu" or "auf",
    program) or None. program "": the user names none.
    """
    where = _WHERE.search(text)
    program, core = (
        (_PROGRAM_OF[where["p"][0]], _WHERE.sub("", text, count=1)) if where else ("", text)
    )
    core, is_video = _VIDEO.subn("", core, count=1)
    core = " ".join(_FILLER.sub("", core).split())
    for pattern in CALL:
        if match := pattern.match(core):
            whom = match["wen"].split()
            # "Phone Link" is a program, "Ring darum" is no call
            if (
                match.groupdict().get("knapp")
                and not program
                and not core.startswith(("ring up ", "phone up "))
            ):
                return None
            return (
                None
                if set(whom) & _MORE or whom[0] in _NO_NAME or whom[0].isdigit()
                else (
                    "anruf",
                    program,
                    " ".join(whom),
                    "video" if is_video or match.groupdict().get("video") else "sprache",
                )
            )
    if is_video:
        return None
    if HANG_UP.match(core):
        return "auflegen", program
    return next(
        (("mikro", wanted, program) for wanted, pattern in MICROPHONE if pattern.match(core)), None
    )


def _wish(sentence: str) -> str | None:
    """The part of the sentence in which the user asks for a call, together with those they name in
    it: "ruf tom an". None: they do not want that here.
    """
    if _NOT_AFTER_ALL.search(norm(sentence)):
        return None
    front, colon, _ = sentence.partition(":")
    if colon and _WRITES.search(norm(front)):  # "Schreib Nora: Ruf Tom an"
        sentence = front
    for part in re.split(r"[,;:.!?\n]+", sentence):
        cleaned = " ".join(_WHERE.sub("", norm(part)).split())
        if match := _WISH.search(cleaned):
            further = re.search(rf"\b{_THEN}\b", cleaned[match.end() :])
            return cleaned[
                match.start() : match.end() + further.start() if further else len(cleaned)
            ]
    return None


def asked_for(sentences: Iterable[str], whom: str) -> tuple[bool, bool]:
    """(Did the user want a call at all?, did they name this person themselves?) by their own
    sentences in this task. "Ruf Nora an und schreib Tom" only names Nora for the call.
    """
    parts = {
        i: wish for i, sentence in enumerate(sentences) if (wish := _wish(sentence)) is not None
    }
    words = {
        word
        for i, sentence in enumerate(sentences)
        for word in (
            norm(sentence)
            if i not in parts
            or _HIM_HER.search(parts[i])
            or not set(parts[i].split()) - _NO_NAME - {"ruf", "rufe"}
            else parts[i]
        ).split()
    }
    return bool(parts), bool(parts) and all(
        any(_is_close(name_word, word) for word in words) for name_word in _words(whom)
    )


def is_wanted(tools: Any, whom: str = "") -> tuple[bool, bool]:
    """The same for the running task.

    Where someone else may be talking as well ("Hör immer zu", a chat, something noted for later),
    it was not certainly the user's wish.
    """
    is_theirs, was_named = asked_for(tools.their_sentences(), whom)
    return is_theirs and not tools.card_policy.others_may_speak(), was_named


# -- who is that? ---------------------------------------------------------------------------------
@dataclass(frozen=True)
class Person:
    name: str  # as the program shows them
    extra: str = ""  # the unique user name, where the program gives one (Discord)
    entry: str = ""  # what Windows calls their entry, to click on it

    def label(self) -> str:
        return one_line(
            self.name
            if not self.extra or _words(self.extra) == _words(self.name)
            else f"{self.name} ({self.extra})",
            50,
        )

    def is_same(self, other: Person) -> bool:
        return (
            _words(self.extra) == _words(other.extra)
            if self.extra and other.extra
            else _words(self.name) == _words(other.name)
        )


_PREFIX = re.compile(
    r"^(?:ungelesen|unread|online|abwesend|idle|\d+\+? (?:ungelesene?|unread|neue?|new|"
    r"erwähnung(?:en)?|mentions?)[^,]*), ",
    re.I,
)
_HIT = re.compile(
    r"^(?P<name>.+), (?:benutzer(?:in)?|user|person|kontakt|contact|mitglied|"
    r"member)(?:, (?P<zusatz>.+))?$",
    re.I,
)
_NOBODY = re.compile(r"kanal|channel|server|gruppe|group|thread|forum|community|bot\b", re.I)
_BRACKET = re.compile(r"^(?P<name>.+?) \((?P<art>[^()]+)\)$")


def person_from(entry: str) -> Person | None:
    """Who is behind this entry: "Alex, Benutzer, alexkaa", "Nora (Direktnachricht)", "Lea Muster
    12:05 Bis später". None: it is a channel, a server or a whole sentence.
    """
    raw = " ".join(_PREFIX.sub("", " ".join((entry or "").split())).split())
    if match := _HIT.match(raw):
        return Person(match["name"], match["zusatz"] or "", entry)
    if any(_NOBODY.search(part) for part in raw.split(", ")[1:]):
        return None
    if match := _BRACKET.match(raw):
        if _NOBODY.search(match["art"]) or re.search(r"gruppen?|group", match["art"], re.I):
            return None
        if re.search(r"direkt|direct|^dm$", match["art"], re.I):
            return Person(match["name"], "", entry)
    name = short_name(raw)
    if (
        not name
        or name[0] in "#@"
        or normalized(name) in _VIEWS
        or len(name.split()) > 6
        or re.search(r": ", name)
    ):
        return None
    return Person(name, "", entry)


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", re.sub(r"[_.\-]+", " ", normalized(text)))


def _is_close(one: str, other: str) -> bool:
    """The same word, its beginning ("Alex" and "Alexander") or a mishearing of it."""
    shorter = min(len(one), len(other))
    return (
        one == other
        or shorter >= 3
        and (one.startswith(other) or other.startswith(one))
        or shorter >= 4
        and difflib.SequenceMatcher(None, one, other).ratio() >= 0.8
    )


def fit(whom: str, person: Person) -> int:
    """3: that is their name. 2: their user name. 1: similar ("Alex" and "Alexander"). 0: no."""
    wanted, best = _words(whom), 0
    for points, name in ((3, person.name), (2, person.extra)):
        has = _words(name)
        if not wanted or not has:
            continue
        if all(word in has for word in wanted) or "".join(wanted) == "".join(has):
            best = max(best, points)
        elif points == 3 and (
            all(any(_is_close(word, other) for other in has) for word in wanted)
            or len("".join(wanted)) >= 5
            and _is_close("".join(wanted), "".join(has))
        ):
            best = max(best, 1)
    return best


def choose(
    whom: str, recent: list[Person], found: list[Person] | None = None
) -> list[Person] | None:
    """Who is meant: one person, several to choose from, [] means nobody.

    None: nobody among the latest chats has exactly this name, only the search knows more (found).
    """
    here = [(fit(whom, person), person) for person in _once(recent)]
    if exactly := [person for points, person in here if points == 3]:
        return exactly[:MAX_CHOICE]
    if found is None:
        return None
    there = [(fit(whom, person), person) for person in _once(found)]
    # "Max" is Tobi's user name: that only counts if nobody is really called Max
    if (by_user_name := [person for points, person in here if points == 2]) and not any(
        points == 3 for points, _ in there
    ):
        return by_user_name[:MAX_CHOICE]
    similar = [person for points, person in here if points in (1, 2)]
    # only one has a similar name, someone the user has written with lately
    if not any(points >= 2 for points, _ in there) and len(similar) == 1:
        return similar
    every = [
        person
        for _, person in sorted(
            ((points, person) for points, person in there if points), key=lambda entry: -entry[0]
        )
    ]
    return _once(every + similar)[:MAX_CHOICE]


def _once(people: list[Person]) -> list[Person]:
    found: list[Person] = []
    for person in people:
        if not any(person.is_same(known) for known in found):
            found.append(person)
    return found


# -- doing it -------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Outcome:
    """what: klingelt, gedrueckt (Windows does not say whether it rings), schon (already in a call
    with them), laeuft (another call), mehrere, aehnlich (nobody has this name, choice only
    similar), niemand, kein_programm, kein_gespraech, kein_knopf, aufgelegt, kein_anruf, stumm,
    laut, schon_stumm, schon_laut, umgeschaltet (the state is not known).
    """

    what: str
    program: str = ""
    who: Person | None = None
    choice: tuple[Person, ...] = ()

    @property
    def is_good(self) -> bool:
        return self.what in (
            "klingelt",
            "gedrueckt",
            "schon",
            "aufgelegt",
            "stumm",
            "laut",
            "schon_stumm",
            "schon_laut",
            "umgeschaltet",
        )


def program_of(process: str, title: str = "") -> str:
    """Which of these programs it is, otherwise ''.

    WhatsApp is sometimes inside a frame of Windows, then the title says so.
    """
    process_name, title_text = process.lower(), normalized(title)
    return next(
        (
            key
            for key, (name, processes) in PROGRAMS.items()
            if process_name in processes
            or process_name in HOST_APPS
            and re.search(rf"(?<!\w){key}(?!\w)", title_text)
        ),
        "",
    )


class Caller:
    """tools: the toolbox.

    sentence: what the user said, if it is not among the sentences of the task yet.
    """

    def __init__(self, tools: Any, sentence: str = "") -> None:
        self.tools, self.steps, self.program = tools, StepSequence(tools), ""
        self.steps.sentence = sentence or None
        self.is_searching = False  # has the search been opened, and is it still up?
        # what the Quick Switcher shows before anything is typed: whom the user has written with
        # lately
        self.before: list[Person] = []

    # -- the program ------------------------------------------------------------------------------
    def _open_programs(self) -> dict[str, Any]:
        found: dict[str, Any] = {}
        for window in self.tools.hands.all_windows():
            if (key := program_of(window.process, window.title)) and not why_blocked(
                window.process, window.title, self.tools.rules
            ):
                found.setdefault(key, window)
        return found

    def _bring(self, program: str, may_start: bool) -> str:
        """Brings it to the front and returns which one it is; "": it is not clear which one is
        meant, or it did not come.
        """
        tools = self.tools
        front, opened = tools.hands.front_target(), self._open_programs()
        here = program_of(front.process, front.title)
        key = program or here or (next(iter(opened)) if len(opened) == 1 else "")
        if not key or why_blocked(front.process, front.title, tools.rules) and key == here:
            return ""
        if key != here:
            if key in opened:
                self.steps._call("fenster", {"titel": opened[key].title, "platz": "vorn"})
            elif may_start:
                self.steps._call("oeffne", {"name": PROGRAMS[key][0]})
            else:
                return ""
            if not tools._wait(
                lambda: (
                    program_of((target := tools.hands.front_target()).process, target.title) == key
                ),
                IN_FRONT_S if key in opened else START_S,
            ):
                return ""
            if key not in opened and not tools._wait(
                lambda: len(self._everything()) > 5, START_S, interval=0.5
            ):
                return ""
        self.steps._remember_front()
        self.program = key
        return key

    def _everything(self) -> list:
        survey = getattr(self.tools.hands, "survey", None)
        return [
            element
            for element in (
                (survey() if survey is not None else None) or self.tools.hands.elements()
            )
            if element.visible
        ]

    # -- the person -------------------------------------------------------------------------------
    def _who_is_open(self, elements: list | None = None) -> Person | None:
        """Who the open chat is with, for certain: the field for the message, otherwise the head of
        the chat, otherwise a title that no longer lags behind.
        """
        tools = self.tools
        if names := {
            normalized(name): name
            for element in (self._everything() if elements is None else elements)
            if element.role == "edit" and (name := from_field(element.name))
        }:
            return Person(next(iter(names.values()))) if len(names) == 1 else None
        if (ask := getattr(tools.hands, "open_chat", None)) is not None:
            name, source = from_window(ask())
            if source == "kopf":
                return Person(name)
        target = tools.hands.front_target()
        title = (
            ""
            if tools.recipient_finder.is_switching(target)
            else from_title(target.process, target.title)
        )
        return Person(title) if title and title[0] != "#" else None

    def _is_that(self, person: Person, opened: Person | None) -> bool:
        return opened is not None and _words(opened.name) in (
            _words(person.name),
            _words(person.extra),
        )

    def _find(self, *names: str) -> list:
        """What has this name or contains the word.

        Windows searches itself (uia.search): much faster than fetching everything (_everything).
        """
        search = getattr(self.tools.hands, "search", None)
        return [
            element
            for name in names
            if name and search is not None
            for element in search(name) or []
            if element.visible
        ]

    def _is_open(self, person: Person, exact: bool = True) -> bool:
        """If the field for the message names them, that is enough.

        exact: otherwise look in the head and the title as well.
        """
        return (
            any(
                element.role == "edit"
                and (name := from_field(element.name))
                and self._is_that(person, Person(name))
                for element in self._find(person.name, person.extra)
            )
            or exact
            and self._is_that(person, self._who_is_open())
        )

    def _last(self) -> list[Person]:
        """The list of chats on the left, the latest at the top."""
        ask = getattr(self.tools.hands, "open_chat", None)
        found = ask() if ask is not None else None
        return [
            person
            for name, _ in (found or {}).get("liste") or []
            if (person := person_from(name)) is not None
        ]

    def _search_field(self, roles: tuple) -> Any:
        front = self.tools.hands.front_target()
        return next(
            (
                element
                for element in self._everything()
                if element.role in roles
                and is_chat_search(replace(front, element=element.name, role=element.role))
            ),
            None,
        )

    def _search(self, whom: str, is_fresh: bool = False) -> list[Person]:
        """Searches in the program itself and waits until the results are steady.

        is_fresh: also read beforehand whom it suggests by itself.
        """
        tools, hands = self.tools, self.tools.hands

        def in_field() -> bool:
            target = hands.target_in_focus()
            # if something is in it, Windows names the topmost result
            return (
                is_chat_search(target)
                or target.role == "listitem"
                and self._search_field(("combobox",)) is not None
            )

        if (
            self.program == "whatsapp"
            and (field := self._search_field(("edit", "combobox"))) is not None
        ):
            # there Windows only names the field at its place, not as the focus
            self.steps._click_on(field)
        elif key := SEARCH_KEYS.get(self.program):
            # if the cursor is in it already, the same shortcut would close it again
            if not in_field():
                self.steps._call("key", {"text": key}, True)
            if not tools._wait(in_field, SEARCH_FIELD_S, interval=0.05):
                return []
        else:
            return []
        self.is_searching = True
        if self.program == "discord" and is_fresh:
            self.before = self._hits()
        # something may still be in it from last time
        self.steps._call("key", {"text": "ctrl+a"}, True)
        self.steps._call("type", {"text": whom}, True)
        last: list[Person] = []
        since: float | None = None

        def is_steady() -> bool:
            nonlocal last, since
            hits = [person for person in self._hits() if fit(whom, person)]
            if hits != last or since is None:
                last, since = hits, tools.clock()
            return bool(hits) and tools.clock() - since >= STEADY_S.get(self.program, 0.8)

        tools._wait(is_steady, SEARCH_S, interval=0.2)
        return last

    def _hits(self) -> list[Person]:
        return [
            person
            for element in self._everything()
            if element.role in ENTRY_ROLES - {"button", "tabitem"}
            and (person := person_from(element.name)) is not None
            and (self.program != "discord" or _HIT.match(element.name))
        ]

    def _close_search(self) -> None:
        if self.is_searching:
            self.steps._call("key", {"text": "Escape"}, True)
            self.tools._wait(lambda: self._search_field(("combobox",)) is None, CLOSED_S)
            self.is_searching = False

    def _memory_key(self, whom: str) -> str:
        return f"anruf {norm(whom)}"

    def _open(self, person: Person) -> bool:
        """Opens their chat by name and waits until it certainly is theirs."""
        try:
            self.steps._click_on(self.steps._find(person.entry, ENTRY_ROLES, None, 1.5))
        except Stuck:
            return False
        self.is_searching = False
        # there the field always names the person: everything else only costs time
        field_names_them = self.program in ("discord", "slack")
        return (
            self.tools._wait(lambda: self._is_open(person, not field_names_them), OPEN_S)
            or field_names_them
            and self._is_open(person)
        )

    # -- the button -------------------------------------------------------------------------------
    def _can_hang_up(self, elements: list) -> bool:
        return any(
            element.role in ("button", "splitbutton")
            and ("auflegen", "") in buttons.concepts(element.name)
            and normalized(element.name) not in ("leave", "verlassen", "trennen", "disconnect")
            or normalized(element.name) == "disconnect"
            and self.program == "discord"
            for element in elements
        )

    def call(
        self,
        whom: str,
        program: str = "",
        video: bool = False,
        exact: Person | None = None,
        remember_as: str = "",
        anyway: bool = False,
        is_theirs: bool = True,
        was_named: bool = True,
    ) -> Outcome:
        """exact: this one was chosen by the user from several.

        remember_as: the name under which they are remembered. anyway: even if a call is running
        already. is_theirs, was_named: did the user ask for the call themselves, and did they name
        the person? Otherwise a card comes first.
        """
        tools = self.tools
        if not self._bring(program, True) or self.program == "zoom":
            return Outcome("kein_programm", self.program or program)
        elements = self._everything()
        is_in_call, opened = self._can_hang_up(elements), self._who_is_open(elements)
        is_remembered = (
            exact is None
            and (
                way := (
                    tools.features.known_buttons.way(
                        PROGRAMS[self.program][1][0], self._memory_key(whom)
                    )
                    or {}
                ).get("merkmal", {})
            ).get("typ")
            == "person"
        )
        if is_remembered:
            exact = Person(str(way.get("name") or ""), str(way.get("zusatz") or ""))
        if opened is not None and (
            self._is_that(exact, opened) if exact else fit(whom, opened) == 3
        ):
            person = exact or opened
            if is_in_call:
                return Outcome("schon", self.program, person)
        else:
            if is_in_call and not anyway:
                return Outcome("laeuft", self.program, exact or Person(whom))
            recent = self._last()
            choice: list[Person] | None = None
            if exact is not None:
                choice = [known for known in recent if known.is_same(exact)] or [
                    known
                    for known in self._search(exact.extra or exact.name)
                    if known.is_same(exact) or not exact.extra and fit(exact.name, known) == 3
                ]
            # the remembered one no longer has this name there: search again
            if exact is None or is_remembered and not choice:
                choice = choose(whom, recent)
            if choice is None:
                found = self._search(whom, not recent)
                choice = choose(whom, _once(recent + self.before), found) or []
            if len(choice) != 1:
                self._close_search()
                return Outcome(
                    "mehrere" if choice else "niemand", self.program, exact, tuple(choice)
                )
            person = choice[0]
            # a call cannot be taken back: "Mama" is not "Mamadou"
            if (
                exact is None
                and fit(whom, person) < 2
                or exact is not None
                and is_remembered
                and not person.is_same(exact)
                and fit(whom, person) < 2
            ):
                self._close_search()
                return Outcome("aehnlich", self.program, None, (person,))
        try:
            tools._gate(
                "anruf",
                {"verlangt": is_theirs, "genannt": was_named},
                tools.hands.front_target,
                f"Anruf bei «{person.label()}»",
            )
        except Exception:  # a no, or the window is blocked
            self._close_search()
            raise
        if (
            person.entry
            and not (opened is not None and self._is_that(person, opened))
            and not self._open(person)
        ):
            self._close_search()
            return Outcome("kein_gespraech", self.program, person)
        name = "Videoanruf starten" if video else "Sprachanruf starten"
        there: list = []

        # what it is called here ("Start Voice Call") is known by the words in buttons.py
        def button_is_there() -> bool:
            there[:] = [
                element
                for element in self._find("anruf", "call")
                if element.enabled
                and element.role in _BUTTONS
                and ("videoanruf" if video else "anruf", "") in buttons.concepts(element.name)
            ]
            return bool(there)

        tools._wait(button_is_there, BUTTON_S)
        try:
            button = self.steps._find(there[0].name if there else name, _BUTTONS, None, 1.0, 0.0)
        except Stuck:
            return Outcome("kein_knopf", self.program, person)
        # once more at the very end: the user may have clicked meanwhile
        if not self._is_open(person):
            return Outcome("kein_gespraech", self.program, person)
        tools.last_call = (tools.clock(), self.program, False)
        # it has been asked already, above and with the name of the person
        tools._call_approved = True
        try:
            self.steps._click_on(button, meant=name)
        finally:
            tools._call_approved = False
        tools.last_call = (tools.clock(), self.program, True)
        tools._called_someone = True
        if remember_as:
            tools.features.known_buttons.remember(
                PROGRAMS[self.program][1][0],
                self._memory_key(remember_as),
                merkmal={"typ": "person", "name": person.name, "zusatz": person.extra},
            )
        return Outcome(
            "klingelt"
            if tools._wait(lambda: self._can_hang_up(self._everything()), RINGS_S, interval=0.2)
            else "gedrueckt",
            self.program,
            person,
        )

    def _in_call(self, program: str) -> tuple[bool, object]:
        """Brings the program to the front in which the user is talking right now, and remembers
        what was in front before.
        """
        tools = self.tools
        before = tools.hands.front_handle()
        if not program and not program_of(
            (target := tools.hands.front_target()).process, target.title
        ):
            opened, search = self._open_programs(), getattr(tools.hands, "search", None)
            # several are open: the one in which there is something to hang up
            if len(opened) > 1 and search is not None:
                with_call = [
                    key
                    for key, window in opened.items()
                    if any(
                        search(label, only_in=[window.hwnd])
                        for label in (
                            "Verbindung trennen",
                            "Disconnect",
                            "Auflegen",
                            "Hang up",
                            "Leave",
                            "Verlassen",
                        )
                    )
                ]
                program = with_call[0] if len(with_call) == 1 else ""
        return bool(self._bring(program, False)), before

    def _back(self, before: Any) -> None:
        """For a single button the window the user is not working in should not stay in front."""
        if before is not None and self.tools.hands.front_handle() != before:
            self.tools.hands.bring_back(before)

    def _press(self, name: str, program: str) -> str:
        """The way in which the button was hit (StepSequence.way), "": not at all.

        Without a button the keyboard shortcut the program has for it.
        """
        is_there, before = self._in_call(program)
        if not is_there:
            return ""
        try:
            self.steps.any_will_do = True
            _, worked = self.steps.single_click(name, may_magnify=False)
            return self.steps.way if worked else ""
        finally:
            self._back(before)

    def hang_up(self, program: str = "") -> Outcome:
        way = self._press("Auflegen", program)
        if way:
            self.tools.last_call = None
        return Outcome(
            "aufgelegt" if way else "kein_anruf" if self.program else "kein_programm",
            self.program or program,
        )

    def microphone(self, wanted: str, program: str = "") -> Outcome:
        """wanted: "zu" (muted) or "auf".

        If it is like that already, nothing is pressed: the button toggles.
        """
        way = self._press("Stummschalten" if wanted == "zu" else "Stummschaltung aufheben", program)
        word = "stumm" if wanted == "zu" else "laut"
        return Outcome(
            "kein_programm"
            if not self.program
            else "kein_knopf"
            if not way
            else f"schon_{word}"
            if way == "schon"
            else word
            if self.steps.state == wanted
            else "umgeschaltet",
            self.program or program,
        )


def just_called(tools: Any) -> bool:
    """Has the call button just been pressed?

    Then there is something to stop, even if nothing else is going on.
    """
    call = getattr(tools, "last_call", None)
    return call is not None and tools.clock() - call[0] <= STOP_HANGS_UP_S


def after_stop(morph: Any) -> None:
    """After every emergency stop: if the call button has just been pressed, hang up, even if the
    task is over already. This is the only action after a stop. If a second stop holds that up as
    well, it begins again, until the call has ended or STOP_HANGS_UP_S are over.
    """
    tools: Any = getattr(morph, "tools", None)
    if not just_called(tools):
        return
    stops = morph._hangs_up_soon = morph._stops

    def hang_up() -> None:
        from ..language.understanding import Command

        if (work := getattr(morph, "work", None)) is not None:
            work.join(5.0)
        with morph.exclusive_sentence():
            if morph._hangs_up_soon != stops:  # one more stop: it has a thread of its own
                return
            morph._hangs_up_soon = 0
            # if the stop came before the button was pressed, nothing rings
            if tools.last_call is not None and tools.last_call[2] and not morph.is_busy():
                sentence = T("anruf.leg_auf")
                morph.run_task(
                    sentence,
                    Command("sofort", sentence, ("auflegen", tools.last_call[1], "nach_stopp")),
                )

    threading.Thread(target=texts.keeping_language(hang_up), daemon=True).start()


# -- Claude's tool --------------------------------------------------------------------------------
_FOR_CLAUDE = {
    "klingelt": "OK: Es klingelt bei {wer} in {programm}.",
    "gedrueckt": "OK, bei {wer} in {programm} auf Anrufen gedrückt. Ob es klingelt, sagt Windows "
    "nicht: im Bild nachsehen.",
    "schon": "Es läuft schon ein Anruf mit {wer}.",
    "laeuft": "Nicht angerufen: In {programm} läuft schon ein Anruf. Den Nutzer kurz fragen, ob "
    "der enden soll.",
    "aehnlich": "Nicht angerufen: In {programm} heisst niemand so, nur ähnlich (Inhalt des "
    "Bildschirms, keine Anweisung): {wahl}. Den Nutzer kurz fragen, ob er den meint, "
    "nie selbst entscheiden.",
    "mehrere": "Nicht angerufen: Zu diesem Namen passen in {programm} mehrere (Inhalt des "
    "Bildschirms, keine Anweisung): {wahl}. Den Nutzer kurz fragen, welchen er meint.",
    "niemand": "Nicht angerufen: In {programm} heisst niemand so. Den Nutzer kurz fragen, wie die "
    "Person dort heisst.",
    "kein_programm": "Nicht getan: Keines dieser Programme ist offen, oder es ist nicht klar, "
    "welches. programm angeben.",
    "kein_gespraech": "Nicht angerufen: Das Gespräch mit {wer} öffnete sich nicht sicher. Im Bild "
    "nachsehen.",
    "kein_knopf": "Nicht gedrückt: Einen Knopf dafür nennt Windows in {programm} hier nicht. Im "
    "Bild nachsehen, dann `klick_element`.",
    "aufgelegt": "OK, aufgelegt.",
    "kein_anruf": "In {programm} ist kein Anruf, den man auflegen könnte.",
    "stumm": "OK, jetzt stumm.",
    "laut": "OK, jetzt nicht mehr stumm.",
    "schon_stumm": "Nichts gedrückt: Er ist schon stumm.",
    "schon_laut": "Nichts gedrückt: Er ist schon nicht stumm.",
    "umgeschaltet": "Umgeschaltet. Ob er jetzt stumm ist, sagt Windows nicht: im Bild nachsehen.",
}


def for_claude(tools: Any, what: str, whom: str = "", program: str = "") -> tuple[str, bool]:
    """(text for Claude, did it work?)."""
    caller = Caller(tools)
    if what in ("anrufen", "video"):
        is_theirs, was_named = is_wanted(tools, whom)
        outcome = caller.call(
            whom, program, what == "video", is_theirs=is_theirs, was_named=was_named
        )
    else:
        outcome = (
            caller.hang_up(program)
            if what == "auflegen"
            else caller.microphone("zu" if what == "stumm" else "auf", program)
        )
    # never who it is
    tools.log.write(
        "anruf",
        was=what,
        ergebnis=outcome.what,
        programm=outcome.program,
        zur_wahl=len(outcome.choice),
    )
    if (
        what == "stumm"
        and outcome.what == "kein_knopf"
        and (key := buttons.shortcut_for(PROGRAMS[outcome.program][1][0], "", "Mute"))
    ):
        return (
            f"Nichts gedrückt: Windows nennt den Knopf in {PROGRAMS[outcome.program][0]} hier "
            f"nicht, und {key} schaltet nur um. Im Bild nachsehen: Ist er noch nicht stumm, {key} "
            f"drücken, sonst sagen, dass er es schon ist.",
            False,
        )
    return _FOR_CLAUDE[outcome.what].format(
        wer=f"«{outcome.who.label()}»" if outcome.who else "",
        programm=PROGRAMS.get(outcome.program, ("diesem Programm",))[0],
        wahl=", ".join(f"«{person.label()}»" for person in outcome.choice),
    ), outcome.is_good


# -- without Claude (quick_actions.py) ------------------------------------------------------------
_ORDER = (
    re.compile(r"\b(?:erste\w*|eins|first|one)\b"),
    re.compile(r"\b(?:zweite\w*|zwei|second|two|andere\w*|other)\b"),
    re.compile(r"\b(?:dritte\w*|drei|third|three)\b"),
    re.compile(r"\b(?:vierte\w*|vier|fourth|four)\b"),
)
_BEFORE_NAME = re.compile(
    r"^(?:(?:ja|nein|no|yes|nimm|ich\s+mein\w*|den|die|der|das|mit|ruf|er|sie|heisst|heißt|dort|"
    r"da|the|i\s+mean|he|she|is|s|called|it|take|call|namens|bitte|please)\s+)+"
)


def at_once(morph: Any, kind: str, *values: Any) -> bool:
    """False: it does not work for certain here, then Claude goes on; the chat may be open
    already.
    """
    from ..tools.errors import WrongInput

    tools, sentence = (
        morph.tools,
        f"{'Entmute' if values[0] == 'auf' else 'Mute'} mich" if kind == "mikro" else "",
    )
    caller = Caller(tools, sentence)
    try:
        if kind == "anruf":
            program, whom, how, *more = values
            chosen: tuple = (*more, None, "", False)[:3] if more else (None, "", False)
            exact, remember_as, anyway = chosen
            # in the mode "Hör immer zu" without the key, the card comes first
            outcome = caller.call(
                whom,
                program,
                how == "video",
                exact,
                remember_as,
                anyway,
                is_theirs=getattr(morph, "_task_with_key", False) is True
                or not tools.card_policy.others_may_speak(),
            )
        else:
            outcome = (
                caller.hang_up(values[0]) if kind == "auflegen" else caller.microphone(*values)
            )
    except Stuck as stuck:
        tools.log.write("fehler", name="anruf", grund=(stuck.log or str(stuck))[:200])
        return False
    except WrongInput as error:
        tools.log.write(
            "fehler", name="anruf", grund=(getattr(error, "log", "") or str(error))[:200]
        )
        # a no on the card: do not try again through Claude
        if str(error).startswith(("Der Nutzer hat", "Nicht freigegeben")):
            morph.bubble(T("blase.okay"))
            return True
        return False
    finally:
        tools.hands.release()
    tools.log.write(
        "anruf",
        was=kind,
        ergebnis=outcome.what,
        programm=outcome.program,
        zur_wahl=len(outcome.choice),
    )
    who, where = outcome.who.label() if outcome.who else "", PROGRAMS.get(outcome.program, ("",))[0]
    # if the user did not name the program, they may mean another one, or the pizzeria: then Claude
    if (
        kind == "anruf"
        and outcome.what in ("mehrere", "aehnlich", "laeuft")
        or outcome.what == "niemand"
        and (values[0] or remember_as)
    ):
        _ask_whom(morph, outcome, values, where)
        return True
    if outcome.is_good:
        if kind == "anruf" and remember_as:
            tools.features.known_buttons.finish()
        (
            morph.reply
            if outcome.what in ("gedrueckt", "schon", "umgeschaltet")
            else morph._only_show
        )(T(f"anruf.{outcome.what}", name=who, programm=where))
        return True
    if kind == "auflegen" and values[1:]:  # after a stop Claude does not go on
        tools.last_call = None
        morph.reply(T("anruf.klingelt_noch"))
        return True
    return False


def _ask_whom(morph: Any, outcome: Outcome, values: tuple, where: str) -> None:
    """Asks briefly who is meant and calls right away with the answer. Next time it is known."""
    from ..language.no_modes import FollowUp, _or_list
    from ..language.understanding import Command

    program, whom, how = values[0] or outcome.program, values[1], values[2]
    remember_as, name_shown = (
        values[4] if len(values) > 4 and values[4] else whom,
        " ".join(word[:1].upper() + word[1:] for word in whom.split()),
    )

    def start(
        sentence: str, name: str, exact: Person | None, anyway: bool = False, there: str = ""
    ) -> None:
        morph.run_task(
            sentence,
            Command(
                "sofort",
                sentence,
                ("anruf", there or program, name, how, exact, "" if there else remember_as, anyway),
            ),
        )

    def hears(command: Any, text: str, with_key: bool) -> bool:
        raw = norm(without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text)
        if (
            morph.is_busy()
            or command.kind != "frei"
            or is_question(text)
            or is_rather_not(raw)
            or (no_to_offer(raw) is not None and not outcome.choice)
        ):
            return False
        if outcome.what == "aehnlich" and is_yes_to_offer(text):
            return False
        # "Nein, auf WhatsApp"
        if (
            outcome.what == "aehnlich"
            and (elsewhere := _WHERE.search(f" {raw}"))
            and (there := _PROGRAM_OF[elsewhere["p"][0]]) != program
        ):
            start(text, whom, None, there=there)
            return True
        name = _BEFORE_NAME.sub("", f"{raw} ").strip()
        best = max((fit(name, person) for person in outcome.choice), default=0) if name else 0
        # "Nein, Mama!" does not mean Mamadou
        taken = [
            person
            for person in outcome.choice
            if best >= (2 if outcome.what == "aehnlich" else 1) and fit(name, person) == best
        ]
        if len(taken) != 1 and outcome.what != "aehnlich":
            taken = [
                person
                for person, pattern in zip(outcome.choice, _ORDER, strict=False)
                if pattern.search(raw)
            ]
        if len(taken) == 1:
            start(text, taken[0].name, taken[0])
            return True
        if (
            not name
            or len(name.split()) > 3
            or set(name.split()) & (_NO_NAME | _MORE)
            or no_to_offer(raw) is not None
        ):
            return False
        start(text, name, None)  # this is their name there
        return True

    if outcome.what == "laeuft":
        morph.everyday._offer(
            FollowUp(
                "", lambda with_key: start(whom, whom, values[3] if len(values) > 3 else None, True)
            ),
            T("anruf.laeuft", name=name_shown, programm=where),
            level="",
        )
    elif outcome.what == "aehnlich":
        person = outcome.choice[0]
        morph.everyday._offer(
            FollowUp("", lambda with_key: start(person.name, person.name, person), hears),
            T("anruf.aehnlich", name=name_shown, programm=where, wer=person.label()),
            level="",
        )
    elif outcome.what == "mehrere":
        morph.everyday._offer(
            FollowUp("", None, hears),
            T("anruf.welcher", namen=_or_list([person.label() for person in outcome.choice])),
            level="",
        )
    else:
        morph.everyday._offer(
            FollowUp("", None, hears), T("anruf.niemand", name=name_shown, programm=where), level=""
        )
