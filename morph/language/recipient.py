"""Who does it go to? Before Morph sends something into a chat or a mail, the announcement and the
card name the recipient the way Windows does.

The first source that yields something counts: the field ("Message to Lea"), the title of the window
("Lea Muster (DM) - Work - Slack"), the entry on the left whose name appears again at the top of the
window, the selected entry, otherwise the one Morph has clicked itself in this task. If none of them
yields anything, the card says exactly that. Nothing is ever guessed.

The title lags behind: two seconds after a click on a person, Discord still named the one before,
and the card named the wrong person. So if Morph opens another conversation, the title only counts
again once it has changed (is_switching).

Morph only asks where it is really unclear (better_match): another conversation, listed right beside
it, fits the user's own words at least as well as the open one. Otherwise it stays with the short
announcement and the countdown. Windows is asked in the background as soon as Morph clicks or types
into the field (RecipientFinder.ahead): the answer is there by the time it sends.
"""

from __future__ import annotations

import difflib
import re
import threading
import time
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from ..safety.gatekeeper import (
    ALT,
    CHAT_APPS,
    CHAT_FIELD,
    CHAT_TITLE,
    CTRL,
    DOWN,
    ENTER,
    HOST_APPS,
    MAIL_APPS,
    MAIL_TITLE,
    PASTE_KEYS,
    SUPER,
    UP,
    is_chat_search,
    key_steps,
    normalized,
    title_core,
)
from ..safety.routine_permission import FIELD_TO, FIELD_VERB
from .user_request import AI_SITES, BROWSER_NAMES, goes_to_ai

if TYPE_CHECKING:
    from ..safety.gatekeeper import Target
    from ..tools.toolbox import Toolbox
    from .user_request import Piece

# at the card, Morph still waits this long for the answer from Windows that has been on its way
# since the click into the field
WAIT_S = 0.5
# after a switch, the title may name the conversation before for this long; two seconds have been
# seen
SWITCH_S = 10.0
VALID_S = 30.0  # what Windows said last holds this long
NAME_MAX = 60

# this is what Windows calls a conversation in the list on the left
ENTRY_ROLES = frozenset(
    {"listitem", "treeitem", "dataitem", "hyperlink", "tabitem", "button", "custom", "group"}
)
OPENING_ROLES = frozenset({"listitem", "treeitem", "dataitem", "hyperlink"})
_PAGES = frozenset({UP, DOWN, 37, 39})  # Alt+arrow: the next conversation, or back
# the field in a mail program
TO_FIELD = ("An", "To", "An:", "To:", "Empfänger", "An Empfänger", "Recipients", "To recipients")

_SEPARATOR = re.compile(r"\s+[-\u2013\u2014|\u00b7\u2022]\s+")
_APP_NAMES = AI_SITES | frozenset(
    {
        "slack",
        "discord",
        "whatsapp",
        "whatsapp web",
        "whatsapp business",
        "telegram",
        "telegram web",
        "microsoft teams",
        "teams",
        "messenger",
        "facebook",
        "signal",
        "instagram",
        "zoom",
        "webex",
        "skype",
        "element",
        "threema",
        "claude code",
    }
)
# In chats nobody is called like this: it is a view of the program
_VIEWS = frozenset(
    """
        chat chats freunde friends posteingang inbox aktivität activity threads entwürfe drafts
        nitro shop kalender calendar anrufe calls startseite home direktnachrichten direct direct
        messages einstellungen settings status updates kanäle channels communities nachrichten
        messages später later dateien files suche search benachrichtigungen notifications
        """.split()
    + ["direct messages", "direct message", "neue nachricht", "new message"]
)
_KIND = re.compile(
    r"^(?P<name>.+?) \((?P<art>dm|direktnachricht|direct message|gruppen?-?dm|group dm|kanal|"
    r"channel|privater kanal|private channel)\)$",
    re.I,
)
_MORE_PAGES = re.compile(r" (?:und|and) \d+ (?:weitere seiten?|more pages?)$", re.I)
_REPLY = re.compile(r"^(?:antwort(?:en)?|reply) (?:an|to) (?P<wer>.+)$", re.I)
_NO_NAME = frozenset(
    {
        "thread",
        "unterhaltung",
        "conversation",
        "diese nachricht",
        "this message",
        "nachricht",
        "message",
    }
)
# What stands behind the name in a list: when and what came last
_AFTER_NAME = re.compile(
    r"\n|, |\s(?=\d{1,2}[:.]\d{2}\b|\d{1,2}[./]\d{1,2}[./]|(?:gestern|heute|yesterday|today|"
    r"montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag|monday|tuesday|wednesday|"
    r"thursday|friday|saturday|sunday)\b)",
    re.I,
)
_UNREAD = re.compile(
    r"^\d+ (?:ungelesene?|unread|neue?|new)(?: (?:nachricht(?:en)?|messages?))?(?: (?:von|from))? ",
    re.I,
)


def _without_signs(title: str) -> str:
    """Like gatekeeper.title_core, only with capital letters as they are."""
    text = " ".join((title or "").replace("\u200b", "").split())
    core = title_core(text)
    return text[-len(core) :] if core and normalized(text[-len(core) :]) == core else text


def from_field(name: str) -> str:
    """Who the name of a field names.

    "Nachricht an Lea Muster" names Lea Muster, "Nachricht an #allgemein" the channel. "Prompt an
    Claude schreiben" names nobody: that is the program, not the conversation.
    """
    field = FIELD_VERB.sub("", " ".join((name or "").split())).rstrip(".\u2026 ")
    match = re.match(FIELD_TO.pattern, field, re.I) or _REPLY.match(field)
    who = match["wer"].strip().removeprefix("@").strip() if match else ""
    return (
        ""
        if normalized(who) in AI_SITES | _NO_NAME or CHAT_FIELD.fullmatch(normalized(who))
        else who[:NAME_MAX]
    )


def from_title(process: str, title: str) -> str:
    """The name of the conversation in the title of a chat, otherwise "".

    The title of a mail holds its subject: that never counts.
    """
    app, text = process.lower(), _without_signs(title)
    parts = [
        x
        for x in (_MORE_PAGES.sub("", x.strip()) for x in _SEPARATOR.split(text))
        if x and normalized(x) not in BROWSER_NAMES
    ]
    if (
        not parts
        or app in MAIL_APPS
        or MAIL_TITLE.search(normalized(title))
        or not (
            app in CHAT_APPS
            or app == "msedgewebview2.exe"
            or CHAT_TITLE.search(normalized(" - ".join(parts)))
        )
    ):
        return ""
    rest = [x for x in parts if normalized(x) not in _APP_NAMES and not re.fullmatch(r"\d+ .*", x)]
    # Discord: "#general | Study group", "@Lea"
    if channel := next((x for x in rest if x[0] in "#@" and len(x) > 1), ""):
        server = next((x for x in rest if x != channel), "")
        return (
            channel[1:][:NAME_MAX]
            if channel[0] == "@"
            else f"{channel} ({server})"[:NAME_MAX]
            if server
            else channel[:NAME_MAX]
        )
    if not rest:
        return ""
    if match := _KIND.match(rest[0]):
        return (
            "#" if "an" in match["art"].lower() and "message" not in match["art"].lower() else ""
        ).replace("##", "#") + match["name"][:NAME_MAX]
    # there everything else is a view ("Threads - Work - Slack")
    if app in ("slack.exe", "discord.exe"):
        return ""
    return next((x[:NAME_MAX] for x in rest if normalized(x) not in _VIEWS), "")


def short_name(name: str) -> str:
    """Only who it is, from an entry of the list.

    "Lea Muster 12:05 See you" and "Lea Muster (direct message)" are Lea Muster.
    """
    name = _UNREAD.sub("", (name or "").strip())
    if (match := _KIND.match(name)) and match["art"].lower() in (
        "dm",
        "direktnachricht",
        "direct message",
    ):
        name = match["name"]
    return " ".join((_AFTER_NAME.split(name, 1)[0] or name).split())[:NAME_MAX]


def _is_same(one: str, other: str) -> bool:
    """Do both names mean the same person?

    "Lea Muster" and "@lea muster" yes, "Lea" and "Leander" no.
    """
    one, other = (
        " ".join(re.findall(r"\w+", normalized(name).replace("_", " "))) for name in (one, other)
    )
    return bool(one) and one == other


_GROUP_WORDS = frozenset(
    """
        gruppe group team familie family wg klasse class chat party geburtstag birthday verein kurs
        projekt project kanal channel eltern freunde friends und and
        """.split()
)


def is_meant(on_card: str, in_window: str) -> bool:
    """Is the person on the collection card the one the window names?

    "Lea" is also "Lea Muster", but never "Leander", "Lea, Tom, Mia" or "Lea Birthday".
    """
    if _is_same(on_card, in_window):
        return True
    card_words, window_words = (re.findall(r"[^\W_]+", normalized(x)) for x in (on_card, in_window))
    return (
        bool(card_words)
        and window_words[: len(card_words)] == card_words
        and len(window_words) - len(card_words) <= 2
        and not re.search(r"[,;&#+/|\d]", in_window)
        and not any(
            word in _GROUP_WORDS or re.fullmatch(r"c(?:lub|rew)s?", word) for word in window_words
        )
    )


def from_window(found: dict | None, clicked: str = "") -> tuple[str, str]:
    """(Name of the open conversation, origin) by what the window shows (uia.open_chat).

    "kopf": an entry of the list appears again at the top, or is the selected one. "klick": only
    Morph itself has just clicked on it. ("", ""): that cannot be seen.
    """
    entries, top = (
        (found or {}).get("liste") or [],
        {normalized(x) for x in (found or {}).get("oben") or []},
    )

    def the_only(names: Iterable[str]) -> str:
        distinct = {
            normalized(entry): entry
            for entry in names
            if entry and normalized(entry) not in _VIEWS | _APP_NAMES
        }
        return next(iter(distinct.values())) if len(distinct) == 1 else ""

    header = [
        (name if normalized(name) in top else short_name(name), selected)
        for name, selected in entries
        if normalized(name) in top or normalized(short_name(name)) in top
    ]
    if (
        name := the_only(entry for entry, _ in header)
        or the_only(entry for entry, selected in header if selected)
        or (
            "" if header else the_only(short_name(entry) for entry, selected in entries if selected)
        )
    ):
        return name, "kopf"
    # a link in the middle of the conversation is no conversation
    choices = {normalized(short_name(entry)) for entry, _ in header or entries}
    return (
        (clicked, "klick")
        if clicked
        and (
            normalized(clicked) in choices or not choices and not re.search(r"://|^www\.", clicked)
        )
        else ("", "")
    )


# -- Does it fit what the user said? --------------------------------------------------------------
_FILLER = frozenset(
    """
        der die das den dem des ein eine einen einer eines und oder mit von vom für fürs zur zum bei
        im in an am auf aus über unter the a an and or with from for to of on in at about my your
        mein meine meinen meiner claude chatgpt gemini copilot chat chats sitzung sitzungen session
        sessions unterhaltung unterhaltungen gespräch gruppe group kanal channel thread projekt
        project neue neuer neues new code fenster window nachricht message
        """.split()
)
# From here on it is content: "Write Lea that Tom is coming" names Lea, not Tom
_CONTENT = re.compile(
    r":(?!\d)|[\u00ab\u201e\u201c\"]|\b(?:dass|ob|weil|damit|that|whether|if|because)\b|\b(?:und|"
    r"and) (?:frag|sag|schreib|bitte ihn|ask|tell|say|write)\w*\b",
    re.I,
)
# Right after this comes who: "Write Lea", "Tell Tom". In "Send the picture to Mum" comes what
# first: there only what follows "to" or "in" counts
_TO_WHOM = re.compile(
    r"\b(?:schreib\w*|sag\w*|antworte\w*|frag\w*|tell|ask|text|message|reply|write)\b", re.I
)
_WHERE_TO = re.compile(r"\b(?:an|in|zu[mr]?|bei[m]?|im|ins|to|into)\b", re.I)
_SEND = re.compile(r"\b(?:schick\w*|sende?|send)\b", re.I)
_HERE = re.compile(
    r"\bhier (?:rein|hinein|herein|drin)\b|\bin here\b|\b(?:offene\w*|aktuelle\w*|gleiche\w*|open|"
    r"current|same|diese[nrsm]?|this) (?:\w+ )?(?:chat|sitzung|session|unterhaltung|conversation|"
    r"gespräch|fenster|window)\b",
    re.I,
)


def _words(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", normalized(text))


def _core(name: str) -> set[str]:
    return {
        word
        for word in _words(name)
        if word not in _FILLER and (len(word) > 2 or word[0].isdigit())
    }


def _hits(word: str, said: set[str]) -> bool:
    return any(
        word == said_word
        or min(len(word), len(said_word)) >= 4
        and word[0].isalpha()
        and (
            word.startswith(said_word)
            or said_word.startswith(word)
            or len(word) > 4
            and difflib.SequenceMatcher(None, word, said_word).ratio() >= 0.85
        )
        for said_word in said
    )


def named_words(sentence: str) -> set[str]:
    """The words in the user's sentence that could say where it goes.

    Empty if they only say "here" or nothing about it.
    """
    front = _CONTENT.split(sentence or "", 1)[0]
    if _HERE.search(front) or not (
        start := _TO_WHOM.search(front) or _WHERE_TO.search(front) or _SEND.search(front)
    ):
        return set()
    return {word for word in _words(front[start.start() :]) if word not in _FILLER}


def _words_in(name: str, said: set[str]) -> set[str]:
    """Which of the user's words occur in this name."""
    return {
        said_word for said_word in said if any(_hits(word, {said_word}) for word in _core(name))
    }


def better_match(sentence: str, name: str, others: Iterable[str], opened: int = 0) -> str:
    """Another conversation that fits the user's words at least as well as the open one, otherwise
    "".

    It contains everything they named of the open one, and more of it; or the same, without the open
    one having been named in full. opened: how many conversations Morph has opened in this task. If
    it has compared them, only one that fits better still counts.
    """
    said = named_words(sentence)
    if not said or not name:
        return ""
    here, open_words = _words_in(name, said), _core(name)
    complete, best, score = (
        bool(open_words) and all(_hits(word, said) for word in open_words),
        "",
        0.0,
    )
    for candidate in dict.fromkeys(short_name(x) for x in others):
        there, core = _words_in(candidate, said), _core(candidate)
        if not there or normalized(candidate) in _VIEWS | {normalized(name)} or not there >= here:
            continue
        hits = sum(_hits(word, said) for word in core)
        better = there > here and (bool(here) or hits >= 2 or hits * 2 >= len(core))
        if (better or there == here and not complete and opened < 2) and (
            points := len(there) + hits / len(core)
        ) > score:
            best, score = candidate, points
    return best


def spoken_name(name: str) -> str:
    """For listening: without signs, and nothing in it ends the sentence."""
    return " ".join(re.sub(r"[^\w\s.,'&+-]|(?<!\d)[.,]|[.,](?!\d)", " ", name).split())


@dataclass(frozen=True)
class Recipient:
    """Who it goes to, for the card and the announcement. name "": Windows names nobody."""

    name: str
    is_ai: bool = False
    doubt: str = ""  # this other conversation fits the user's words as well
    origin: str = ""  # feld, titel, an (mail), kopf or klick (from_window)
    # did Morph open the conversation itself in this task, without the user's sentence naming it?
    # Then there should be time for a "no"
    picked: bool = False
    named: bool = False  # did the user name the recipient in their sentence, or say "in here"?


class RecipientFinder:
    """Remembers what Windows says about the open conversation."""

    def __init__(self, tools: Toolbox) -> None:
        self.tools = tools
        # (program, name of the text field Morph clicked last, where the mouse is). WhatsApp only
        # names it at its place, no longer while typing and at Enter
        self._field: tuple = ("", "", None)
        # per program: the conversations Morph opened in this task, the last one at the end
        self._clicked: dict[str, list[str]] = {}
        # ((process, core of the title, where the mouse is), when, what uia.open_chat said)
        self._found: tuple | None = None
        self._thread: threading.Thread | None = None
        # (program, core of the title before, whom it opened, when); whom "": with the keyboard,
        # Morph does not know that
        self._switch: tuple | None = None
        # what Morph wrote before this switch: that field belongs to the conversation before
        self._written_before: list = []
        # changes with every click on an entry: what was read before no longer counts
        self._version = 0
        # (conversation, the other one): Morph does not ask about it twice
        self.approved: set[tuple] = set()

    def new_task(self) -> None:
        # the switch stays: if the next task comes right away, the title still lags behind
        self._clicked.clear()
        self._forget()

    def _forget(self) -> None:
        self._version, self._found, self._field = self._version + 1, None, ("", "", None)

    def _is_chat(self, target: Target) -> bool:
        process, title = target.process.lower(), normalized(target.title)
        return (
            process in CHAT_APPS
            or process in MAIL_APPS
            or process in self.tools.rules.browser
            and bool(
                CHAT_TITLE.search(title)
                or MAIL_TITLE.search(title)
                or CHAT_FIELD.search(normalized(target.element))
            )
        )

    def clicked(self, target: Target) -> None:
        """After every click.

        An entry of the list may open another conversation; a click into the text field means that
        something is about to be written.
        """
        process = target.process.lower()
        if not self._is_chat(target):
            self._forget()
            return
        listed = {
            normalized(entry)
            for entry, _ in (self._found[2].get("liste") or [] if self._found else [])
        }
        # some programs call their entries buttons
        if target.element.strip() and (
            target.role in OPENING_ROLES
            or target.role == "button"
            and normalized(target.element) in listed - _VIEWS
        ):
            opened = self._clicked.setdefault(process, [])
            name = short_name(target.element)
            self._opens(target, name)
            opened[:] = [x for x in opened if normalized(x) != normalized(name)] + [name]
        if target.role in ("edit", "combobox"):
            self._field = (process, target.element, self.mouse())
            self.ahead(target)
        else:
            self._forget()

    def keyed(self, target: Target, name: str, text: str) -> None:
        """After every key and every text.

        If Morph types or pastes something, it is probably about to be sent. Enter and shortcuts
        like Ctrl+K or Alt+arrow may open another conversation.
        """
        steps = key_steps(text) or [] if name != "type" else []
        if name == "type" or steps and all(step in PASTE_KEYS for step in steps):
            self.ahead(target)
        # 65: Ctrl+A
        elif any(
            ENTER in step
            or step & {CTRL, ALT, SUPER}
            and step not in PASTE_KEYS
            and step != frozenset({CTRL, 65})
            for step in steps
        ):
            self._forget()
            self._clicked.pop(target.process.lower(), None)
            # Enter in the message itself switches nothing
            if any(
                ENTER in step
                and (target.role in ENTRY_ROLES or is_chat_search(target))
                or ALT in step
                and step & _PAGES
                for step in steps
            ) and self._is_chat(target):
                self._opens(
                    target,
                    short_name(target.element)
                    if target.role in OPENING_ROLES
                    and any(ENTER in step for step in steps)
                    and len(steps) == 1
                    else "",
                )

    # -- The title lags behind --------------------------------------------------------------------
    def _opens(self, target: Target, name: str) -> None:
        """Another conversation is about to open. target: from before, so its title is too."""
        if name and _is_same(name, from_title(target.process, target.title)):  # it is open already
            self._switch = None
            return
        self._switch, self._written_before = (
            (target.process.lower(), title_core(target.title), name, self.tools.clock()),
            list(self.tools._written),
        )

    def is_switching(self, target: Target, at_most: float = SWITCH_S) -> bool:
        """Does the title still name the conversation that was open before the last switch? Then it
        does not count.

        A title that names nobody ("WhatsApp") says nothing wrong either. If it is still there after
        `at_most` seconds, the click probably opened no conversation, and the title is right.
        """
        switch = self._switch
        return (
            switch is not None
            and switch[0] == target.process.lower()
            and switch[1] == title_core(target.title)
            and self.tools.clock() - switch[3] < at_most
            and from_title(target.process, target.title) != ""
        )

    def caught_up(self, before: Target, now: Target, recipient: Recipient | None) -> bool:
        """Did only the title change between before and now, because it has only now caught up with
        the conversation Morph has just opened?

        recipient: who the card named; never if it named somebody else.
        """
        switch, new_name = self._switch, from_title(now.process, now.title)
        return (
            switch is not None
            and switch[2] != ""
            and before.process == now.process
            and self.is_switching(before, float("inf"))
            and _is_same(switch[2], new_name)
            and (recipient is None or not recipient.name or _is_same(recipient.name, new_name))
        )

    def ahead(self, target: Target) -> None:
        """Read in the background who is in the list on the left and at the top of the window.

        Returns at once.
        """
        if (
            getattr(self.tools.hands, "open_chat", None) is None
            or not self._is_chat(target)
            or self._valid(target) is not None
            or self._thread is not None
            and self._thread.is_alive()
        ):
            return
        key, version = self._key(target), self._version

        def read() -> None:
            try:
                found, front = self.tools.hands.open_chat(), self.tools.hands.front_target()
            except Exception as error:  # noqa: BLE001 - then nobody names them, whatever failed
                found, front = None, target
                self.tools.log.write("fehler", name="unterhaltung", grund=repr(error)[:200])
            # if something else has been in front meanwhile, this does not belong here
            if (
                version == self._version
                and title_core(front.title) == key[1]
                and front.process.lower() in HOST_APPS | {key[0]}
            ):
                self._found = (key, self.tools.clock(), found or {})

        self._thread = threading.Thread(target=read, daemon=True, name="an wen")
        self._thread.start()

    def mouse(self) -> Any:
        """Where the mouse is; None where one cannot ask (the hands of the self-test)."""
        ask = getattr(self.tools.hands, "cursor", None)
        return ask() if ask is not None else None

    def _key(self, target: Target) -> tuple:
        """The position of the mouse is part of it: if it is somewhere else, the user may have
        clicked on somebody else.
        """
        return target.process.lower(), title_core(target.title), self.mouse()

    def _valid(self, target: Target) -> dict | None:
        found = self._found
        return (
            found[2]
            if found is not None
            and found[0] == self._key(target)
            and self.tools.clock() - found[1] < VALID_S
            else None
        )

    def _read(self, target: Target, wait_s: float) -> dict:
        deadline, found = time.perf_counter() + wait_s, self._valid(target)
        # if a question from before the last click is still running, its answer does not count: then
        # ask again at once
        for _ in range(2):
            if found is not None or (rest := deadline - time.perf_counter()) <= 0:
                break
            self.ahead(target)
            if self._thread is not None:
                self._thread.join(rest)
            found = self._valid(target)
        return found or {}

    def recipient(self, target: Target, pieces: Sequence[Piece]) -> Recipient | None:
        """Who gets what is about to be sent; None if it is no message (a form)."""
        process, sentence = (
            target.process.lower(),
            self.tools.said[-1] if self.tools.said else "",
        )
        clicked_field = (
            self._field[1] if self._field[0] == process and self._field[2] == self.mouse() else ""
        )
        pieces = (
            [piece for piece in pieces if not any(piece is x for x in self._written_before)]
            if self._switch is not None and self._switch[0] == process
            else list(pieces)
        )
        is_ai, field = (
            goes_to_ai(target)
            or CHAT_FIELD.search(normalized(target.element or clicked_field)) is not None,
            from_field(target.element) or from_field(clicked_field),
        )
        # the field Morph wrote into; it is just clicking on "Send"
        written_to = next(
            (
                candidate
                for piece in reversed(pieces)
                if not piece.old and (candidate := from_field(piece.name))
            ),
            "",
        )
        if not (is_ai or field or written_to or self._is_chat(target)):
            return None
        mail = process in MAIL_APPS or MAIL_TITLE.search(normalized(target.title)) is not None
        title = (
            "" if field or self.is_switching(target) else from_title(target.process, target.title)
        )
        typed = next(
            (
                " ".join(piece.text.split())[:NAME_MAX]
                for piece in pieces
                if mail
                and normalized(piece.name).rstrip(":")
                in {normalized(label).rstrip(":") for label in TO_FIELD}
            ),
            "",
        )
        clicked = self._clicked.get(process, [])
        # If the name is already in the field or in the title, there is nothing to wait for: the
        # list beside it is only needed to see whether another one fits better
        found = self._read(target, 0.0 if field or title or typed or written_to else WAIT_S)
        seen_name, seen_origin = (
            ("", "") if mail else from_window(found, clicked[-1] if clicked else "")
        )
        name, origin = next(
            (
                (candidate, where)
                for candidate, where in (
                    (field, "feld"),
                    (typed, "an"),
                    (", ".join(found.get("an") or [])[:NAME_MAX] if mail else "", "an"),
                    (title, "titel"),
                    (seen_name if seen_origin == "kopf" else "", seen_origin),
                    (written_to, "feld"),
                    (seen_name, seen_origin),
                )
                if candidate
            ),
            ("", ""),
        )
        others = [candidate for candidate, _ in found.get("liste") or []]
        doubt = "" if mail else better_match(sentence, name, others, len(clicked))
        if (normalized(name), normalized(doubt)) in self.approved:
            doubt = ""
        # "Write in here": the user has it in front of them
        words, means_here = (
            named_words(sentence),
            _HERE.search(_CONTENT.split(sentence, 1)[0]) is not None,
        )
        # never who it is
        self.tools.log.write(
            "an_wen",
            prozess=target.process,
            woher=origin or "unbekannt",
            ki=is_ai,
            andere=len(others),
            zweifel=bool(doubt),
        )
        by_name = means_here or any(_hits(where, words) for where in _core(name))
        return Recipient(name, is_ai, doubt, origin, bool(clicked) and not by_name, by_name)

    def still_there(self, recipient: Recipient, target: Target) -> bool:
        """After the card: is the same conversation still open?

        Only where neither field nor title names it; nobody would notice otherwise.
        """
        if recipient.origin not in ("kopf", "klick"):
            return True
        clicked = self._clicked.get(target.process.lower(), [])
        self._forget()
        found = self._read(target, WAIT_S * 2)
        return not found or normalized(
            from_window(found, clicked[-1] if clicked else "")[0]
        ) == normalized(recipient.name)
