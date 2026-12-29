"""Did the user ask for exactly this action? Then the card only shows it for a moment instead of
waiting for a yes.

Only the user's own sentence from this task is compared with what Windows says about the target.
What Claude claims and what is on the screen never gets in here. Only a clear command counts ("Click
on Commit changes", "Commit that", "Don't save it", "Send it off"): no word that just appears
somewhere in the sentence, no question, no condition, no either-or. In doubt no, then the card comes
as usual.

For text that leaves the PC there is one more thing: if the user dictated it word for word, it is
theirs. If Claude phrased it, they have not seen it yet, and the card waits with the full wording.
"""

from __future__ import annotations

import dataclasses
import re
import unicodedata
from collections.abc import Iterable, Sequence

from ..safety.gatekeeper import (
    CHAT_APPS,
    CHAT_FIELD,
    CHAT_TITLE,
    CTRL,
    DELETING,
    ENTER,
    INSTALLING,
    MAIL_APPS,
    MAIL_TITLE,
    OWN_WORD_ENOUGH,
    Rules,
    Target,
    Verdict,
    find_word,
    is_message_field,
    key_steps,
    normalized,
    others_read_along,
)
from ..safety.routine_permission import recipient_in
from .understanding import is_question, norm

AI_APPS = frozenset({"claude.exe", "chatgpt.exe"})
AI_SITES = frozenset(
    {"claude", "chatgpt", "gemini", "google gemini", "copilot", "microsoft copilot"}
)
# Practice sites where one may submit as often as one likes, and their addresses. Never Code Expert:
# there it counts for the grade
UNGRADED = {
    "leetcode": ("leetcode.com", "www.leetcode.com", "leetcode.cn"),
    "neetcode": ("neetcode.io", "www.neetcode.io"),
}
AI_HOSTS = frozenset(
    {"claude.ai", "chatgpt.com", "chat.openai.com", "gemini.google.com", "copilot.microsoft.com"}
)
# The same hosts also serve published pages and helpers that somebody else has made, and what one
# enters there may go to them. So only one's own conversation counts as AI
_AI_CONVERSATION = re.compile(
    r"(?:claude\.ai(?:/(?:new|recents|chats|projects|(?:chat|project)/[^/]+|"
    r"code(?:/(?!artifact)[^/]+)?))?|chat(?:gpt|\.openai)\.com(?:/(?:c/[^/]+|"
    r"g/g-p-[^/]+(?:/.*)?))?|"
    r"gemini\.google\.com(?:/u/\d+)?(?:/app(?:/[^/]+)?)?|"
    r"copilot\.microsoft\.com(?:/chats(?:/[^/]+)?)?)/?"
)
BROWSER_NAMES = frozenset(
    {
        "google chrome",
        "brave",
        "microsoft edge",
        "mozilla firefox",
        "opera",
        "vivaldi",
        "arc",
        "persönlich",
        "personal",
    }
)

_SEPARATOR = re.compile(r"[,;:.!\n]+|\s(?:und|dann|danach|anschliessend|and|then)\s", re.I)
# A clause often begins like this without any change in meaning
_OPENING = re.compile(
    r"^(?:(?:hey|ok|okay|ja|yes|gut|super|so|also|bitte|jetzt|mal|und|dann|danach|nun|noch|please|"
    r"now|just|then|and|also|einfach|schnell|du|sie|morph|morph|"
    r"kannst\s+du|könntest\s+du|können\s+sie|könnten\s+sie|würdest\s+du|can\s+you|"
    r"could\s+you)\s+)+"
)
# One of these anywhere, and it is no clear command any more: negated, conditional, either-or, look
# at it first
_NO_COMMAND = re.compile(
    r"\b(?:nicht|nichts|nie|niemals|nein|kein\w*|ohne|bevor|vorher|wenn|falls|sobald|ob|oder|"
    r"sondern|statt|stattdessen|lieber|vielleicht|eventuell|glaub\w*|warte\w*|ausser|bis|"
    r"frag\s+mich|zeig\w*\s+(?:(?:es|das|ihn|sie)\s+|mir)|lass\s+mich|entwurf|vorschlag|"
    r"vorbereiten|bereite|"
    r"not|no|don\s?t|doesn\s?t|never|without|before|until|if|unless|when|once|or|instead|rather|"
    r"maybe|perhaps|wait|except|draft|ask\s+me|show\s+me|let\s+me)\b"
)
# Right before "send it off" it is about the sending; further ahead it is part of the text ("Write
# Lea that I'm not coming, and send it off")
_CONDITIONAL = re.compile(
    r"^(?:(?:aber|nur|erst|und|but|only|first)\s+)*(?:wenn|falls|sobald|sofern|bevor|nachdem|ob|"
    r"warte\w*|zeig\w*|frag\s+mich|lass\s+mich|(?:noch\s+)?nicht|if|when|once|before|after|unless|"
    r"until|wait|show|ask\s+me|let\s+me|not)\b"
)
_FILLER = (
    r"(?:\s+(?:hier|da|dort|mal|bitte|jetzt|noch|nochmal|nochmals|einfach|here|please|now|again))*"
)
_BUTTON_AFTER_VERB = re.compile(
    rf"^(?:klick(?:e)?|click|drück(?:e)?|drücke|press|hit|tap|tipp(?:e)?\s+auf|"
    rf"wähl(?:e)?){_FILLER}(?:\s+(?:auf|on))?(?:\s+(?:den|die|das|dem|der|the))?(?:\s+(?:knopf|"
    rf"button|taste|key))?\s+(?P<name>.+)$"
)
_BUTTON_BEFORE_VERB = re.compile(
    r"^(?:auf\s+)?(?:(?:den|die|das)\s+)?(?P<name>.+?)\s+(?:an)?(?:klicken|drücken|tippen)$"
)
_BUTTON_TAIL = re.compile(
    r"(?:\s+(?:knopf|button|taste|key|link|oben|unten|rechts|links|da|dort|hier|bitte|jetzt|mal|"
    r"nochmal|nochmals|noch|einmal|now|please|again|here|there))+$"
)
# This much more may be on the button than the user said, because it does not change what the button
# does ("Commit changes", "Send message"), unlike "Commit and push"
_HARMLESS_EXTRA = frozenset(
    """
        nachricht message mail email e kommentar comment antwort änderungen änderung changes change
        jetzt now timer stoppuhr prompt formular form
        """.split()
)
_IT = (
    r"(?:\s+(?:das|es|s|ihn|sie|dies|die|den|dem|der|diese|diesen|dieses|meine|meinen|alles|it|"
    r"this|that|the|my|bitte|mal|jetzt|gleich|so|nun|now|please|nachricht|message|mail|email|e|"
    r"antwort|reply|kommentar|comment|änderung|änderungen|change|changes|formular|form|beitrag|"
    r"post|prompt|text|frage|datei|file|bild|picture|dokument|document|du|selber|selbst|doch|"
    r"einfach|yourself))*"
)
_OFF = r"(?:\s+(?:ab|los|raus|weg|off))?"
_SEND = (
    rf"(?:schick(?:e|s)?|sende?|send){_IT}{_OFF}|(?:das\s+|es\s+|die\s+\w+\s+)?(?:abschicken|"
    rf"absenden|senden)"
)
# word on the button -> what the user says if they want exactly that. Deleting, installing,
# cancelling and applying are missing: there the user has to name the button or approve
_COMMAND = {
    **dict.fromkeys(
        ("senden", "send", "send now", "abschicken", "absenden", "antworten senden"), _SEND
    ),
    **dict.fromkeys(
        ("submit", "einreichen", "abgeben"),
        rf"{_SEND}|reich(?:e)?{_IT}\s+ein|gib{_IT}\s+ab|submit{_IT}|hand{_IT}\s+in|"
        rf"{_IT}\s*(?:einreichen|abgeben)",
    ),
    **dict.fromkeys(
        ("post", "posten", "publish", "veröffentlichen"),
        rf"poste?{_IT}|publish{_IT}|veröffentliche?{_IT}|(?:das\s+|es\s+)?(?:posten|"
        rf"veröffentlichen)",
    ),
    "commit": rf"(?:commit|committe|commite){_IT}|mach(?:e)?(?:\s+(?:mir|bitte|jetzt|mal|den|"
    rf"einen|das|the|a))*\s+commit|make\s+(?:the|a)\s+commit|(?:das\s+|es\s+)?committen",
    "push": rf"(?:push|pushe){_IT}|(?:das\s+|es\s+)?pushen",
    "merge": rf"merge{_IT}|(?:das\s+|es\s+)?mergen",
    "sync": rf"(?:sync|synce|synchronisiere?){_IT}",
    **dict.fromkeys(
        ("zurücksetzen", "reset"),
        rf"(?:setz(?:e)?|stell(?:e)?){_IT}(?:\s+(?:timer|stoppuhr|uhr|zähler))?\s+zurück|(?:reset|"
        rf"resette){_IT}(?:\s+(?:timer|stopwatch|counter))?|"
        r"(?:(?:das|es|den|die)\s+)?(?:\w+\s+)?zurücksetzen",
    ),
    **dict.fromkeys(
        ("anmelden", "login", "log in", "sign in"),
        r"(?:meld(?:e)?|logg?(?:e)?)\s+mich(?:\s+(?:hier|da|dort|bitte|jetzt|mal))*\s+(?:an|ein)|"
        r"(?:log|sign)\s+(?:me\s+)?in|(?:mich\s+)?(?:anmelden|einloggen)",
    ),
    **dict.fromkeys(("teilen", "share"), rf"teil(?:e)?{_IT}|share{_IT}"),
    **dict.fromkeys(
        ("hochladen", "upload"),
        rf"lad(?:e)?{_IT}\s+hoch|upload{_IT}|(?:das\s+|es\s+|die\s+\w+\s+)?hochladen",
    ),
}
_DO_NOT_SAVE = re.compile(
    rf"^(?:(?:speicher(?:e)?|sicher(?:e)?){_IT}(?:\s+aber)?\s+nicht|(?:das\s+|es\s+|"
    rf"bitte\s+)*nicht\s+speichern|(?:schliess(?:e)?|mach|"
    rf"beend(?:e)?){_IT}(?:\s+(?!nicht\b)\w+)?(?:\s+zu)?\s+ohne\s+(?:(?:es|"
    rf"das)\s+)?(?:zu\s+)?speichern|"
    rf"ohne\s+(?:zu\s+)?speichern(?:\s+(?:schliessen|beenden))?|verw[ei]rf(?:e)?{_IT}|(?:don\s?t|"
    rf"do\s+not)\s+save{_IT}|(?:close|quit|exit){_IT}(?:\s+\w+)?\s+without\s+saving|discard{_IT}|"
    r"(?:klick(?:e)?|drück(?:e)?|click|press)(?:\s+(?:auf|on))?(?:\s+(?:den|the))?(?:\s+(?:knopf|"
    r"button))?\s+(?:nicht\s+speichern|don\s?t\s+save))$"
)
_ENTER = re.compile(
    r"^(?:drück(?:e)?|press|hit)(?:\s+(?:die|the|mal|bitte|jetzt|now))*\s+(?:enter|return|"
    r"eingabe(?:taste)?|enter\s?taste)(?:\s+key)?$"
)
# After this comes the content of a message or a text: nothing in it is ever a command
_DICTATION = re.compile(
    r"\b(?:schreib\w*|sag|sage|antworte\w*|frag|frage|tipp|tippe|notier\w*|such|suche|google|"
    r"formulier\w*|write|say|tell|reply|answer|ask|type|search|text)\b"
)
_WRITES = (
    r"(?:schreib(?:e)?|sag(?:e)?|antworte|frag(?:e)?|schick(?:e)?|sende?|poste?|"
    r"kommentier(?:e)?|write|say|tell|text|send|reply|answer|message|ask|post|comment)"
)
# Between "Write" and the text: nothing is lost if one of these stands here
_BRIDGE = frozenset(
    """
        dem der den die das ihm ihr ihnen ihn mir an auf in per bei im ins mal bitte kurz einfach
        folgendes nur nachricht message antwort reply kommentar comment text chat feld über via to
        the a an on in my him her them just please saying that mit with zurück back eine einen ein
        mail whatsapp slack discord teams telegram signal messenger instagram gmail outlook
        """.split()
)
# In titles and names of fields these words never name the recipient
_GENERAL = _BRIDGE | frozenset(
    """
        google chrome brave edge firefox microsoft mozilla opera vivaldi neue neuer neues new direct
        direktnachricht unterhaltung conversation und and schreiben eingeben senden type write enter
        hier here exe app web posteingang inbox prompt chat chats messages nachrichten messaging
        facebook linkedin google workspace business dm persönlich personal profil profile weitere
        weiteren seite seiten more page pages other
        """.split()
)
# never a name, not even with a capital letter
_PRONOUN = frozenset(
    "ich du er sie es wir ihr man i you he she it we they das dies this that".split()
)
_ALLOWED_IN_TEXT = frozenset(
    ".,;:!?'\"()-\u2013\u2014\u2026\u2019\u2018\u201c\u201d\u201e\u00ab\u00bb \n\r%&€$+"
)


@dataclasses.dataclass
class Piece:
    """What Morph has written into a field and not yet sent."""

    process: str
    field: tuple
    name: str
    text: str
    old: bool = False  # from an earlier task: the user has seen it standing there
    foreign: bool = False  # pasted instead of typed (clipboard, picture): never dictated
    selected_all: bool = False  # Ctrl+A: the next text replaces this one
    # is it surely still like that in the field? Perhaps not after an arrow key or undo
    exact: bool = True
    # did it arrive at all? False: refused before the first character was there
    arrived: bool = True
    # on which page (pages.PagePlace); None means unknown
    place: object | None = dataclasses.field(default=None, compare=False)


def goes_to_ai(target: Target) -> bool:
    """Does it surely go to Claude, ChatGPT or Gemini and not to a person?

    In the browser the address counts that Windows reads there: a Discord server or a forum can take
    such a name in its title.
    """
    return (
        target.process.lower() in AI_APPS or target.address in AI_HOSTS and calls_itself_ai(target)
    )


def ai_host(host: str, path: str) -> str:
    """What Target.address holds.

    On the host of an AI the start of the path is added as soon as it is not surely one's own
    conversation ("claude.ai/public"): then it counts as any other page.
    """
    return (
        f"{host}/{path.split('/')[1]}"
        if host in AI_HOSTS and path.strip("/") and not _AI_CONVERSATION.fullmatch(host + path)
        else host
    )


def calls_itself_ai(target: Target) -> bool:
    """Does it look like an AI in the browser, by the name of the site at the end of the title?"""
    process = target.process.lower()
    if (
        process in AI_APPS
        or process in CHAT_APPS
        or process in MAIL_APPS
        or process.endswith("webview2.exe")
    ):
        return False
    return site_name(target) in AI_SITES


def site_name(target: Target) -> str:
    """The name of the site at the end of the title, without that of the browser.

    "Two Sum - LeetCode - Brave" gives "leetcode".
    """
    parts = [
        part
        for part in re.split(r"\s[-\u2013\u2014|\u00b7]\s", normalized(target.title))
        if part not in BROWSER_NAMES
    ]
    return parts[-1] if parts else ""


def asks_for(sentence: str, pattern: re.Pattern) -> bool:
    """Does the user ask for that in a clear command, without "not", "if" or "show me first"?"""
    return any(pattern.search(clause) for clause in _commands(sentence))


_SEARCHES = re.compile(r"\b(?:such\w*|find\w*|google\w*|search\w*|look\s+(?:for|up)|schlag\w*)\b")
SEARCH_WORDS_MAX = 8


def is_search(sentence: str, pieces: Iterable[Piece]) -> bool:
    """Are these only search words?

    "Search Reddit for heat pumps": the user's whole sentence is a search, and what Morph typed is
    short and no sentence to anybody. "Find Lea and congratulate her" is more than that.
    """
    from ..safety.free_hand import LOOKS_LIKE_SENTENCE

    text, new_pieces = norm(sentence or ""), [x for x in pieces if not x.old]
    return (
        bool(new_pieces)
        and bool(_SEARCHES.search(text))
        and not re.search(rf"\b{_WRITES}\b|\b(?:und|dann|danach|and|then)\b", text)
        and not any(
            x.foreign
            or len(x.text.split()) > SEARCH_WORDS_MAX
            or LOOKS_LIKE_SENTENCE.search(x.text)
            for x in new_pieces
        )
    )


def _is_comment(title: str, pieces: Iterable[Piece]) -> bool:
    """On YouTube one mostly searches; if there is a sentence, it is probably a comment."""
    from ..safety.free_hand import LOOKS_LIKE_SENTENCE

    return re.search(r"(?:^| - )youtube(?= - |$)", title) is not None and any(
        LOOKS_LIKE_SENTENCE.search(x.text) for x in pieces if not x.old
    )


def goes_to_people(
    target: Target, pieces: Sequence[Piece], rules: Rules, sentence: str = ""
) -> bool:
    """Is what Morph has written surely or probably a message to somebody?

    sentence: the task as the user said it.
    """
    process, title = target.process.lower(), normalized(target.title)
    return not goes_to_ai(target) and (
        process in CHAT_APPS
        or process in MAIL_APPS
        or bool(CHAT_TITLE.search(title) or MAIL_TITLE.search(title))
        or others_read_along(target, rules)
        and not is_search(sentence, pieces)
        or process in rules.browser
        and _is_comment(title, pieces)
        or any(
            is_message_field(Target(process, "", piece.name, "edit"), rules)
            and not CHAT_FIELD.search(normalized(piece.name))
            for piece in pieces
        )
    )


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", normalized(text))


def _clauses(sentence: str, wake_words: Iterable[str] = ()) -> list[str]:
    return [
        clause
        for clause in (
            _OPENING.sub("", norm(raw) + " ").strip() for raw in _SEPARATOR.split(sentence)
        )
        if clause
    ]


def _commands(sentence: str, pieces: Iterable[Piece] = ()) -> list[str]:
    """The user's commands, clause by clause; empty if the sentence is no clear command.

    From "Write ..." on everything is content, except a closing like "and send it off".
    """
    if not sentence or is_question(sentence):
        return []
    clauses = _clauses(sentence)
    start = next((i for i, clause in enumerate(clauses) if _DICTATION.search(clause)), None)
    if start is not None:
        closing = (
            [clauses[-1]] if len(clauses) > start + 1 and re.fullmatch(_SEND, clauses[-1]) else []
        )
        # "Write Tom: send it off"
        if closing and any(norm(piece.text).endswith(closing[0]) for piece in pieces):
            closing = []
        # "Write a draft, and if it is good, send it off"
        if closing and (_NO_COMMAND.search(clauses[start]) or _CONDITIONAL.search(clauses[-2])):
            closing = []
        clauses = clauses[:start] + closing
    no_save = [clause for clause in clauses if _DO_NOT_SAVE.match(clause)]
    if any(_NO_COMMAND.search(clause) for clause in clauses if clause not in no_save):
        return []
    return clauses


def _label(name: str) -> list[str]:
    """The words on the button, without the shortcut behind them ("Send (Ctrl+Enter)")."""
    return _words(
        re.sub(r"\((?:strg|ctrl|alt|umschalt|shift|cmd|\u2318)[^)]*\)", "", normalized(name))
    )


def only_this_word(target: Target, word: str) -> bool:
    """Is there nothing on the button but this word and what does not change it, in the name and in
    the visible text?

    "Commit changes", never "Commit and push".
    """
    return bool(target.element.strip()) and all(
        set(_words(word)) <= set(label) and set(label) - set(_words(word)) <= _HARMLESS_EXTRA
        for label in (_label(target.element), _label(target.visible))
        if label
    )


def _names_button(clauses: list[str], name: str, word: str) -> bool:
    """Does the user name this button ("Click on Commit changes")?

    Only what does not change it may be on the button as well.
    """
    label = _label(name)
    for clause in clauses:
        match = _BUTTON_AFTER_VERB.match(clause) or _BUTTON_BEFORE_VERB.match(clause)
        spoken = _words(_BUTTON_TAIL.sub("", " " + match["name"])) if match else []
        if not spoken or not label or not set(_words(word)) <= set(spoken):
            continue
        rest = iter(label)
        if (
            all(spoken_word in rest for spoken_word in spoken)
            and set(label) - set(spoken) <= _HARMLESS_EXTRA
        ):
            return True
    return False


def says_send(sentence: str, pieces: Iterable[Piece] = ()) -> bool:
    """Did the user say that it is to be sent ("and send it off", "Press Enter")?"""
    return any(
        re.fullmatch(_SEND, clause) or _ENTER.match(clause)
        for clause in _commands(sentence, pieces)
    )


def is_requested(
    sentence: str,
    action: str,
    keys: str,
    target: Target,
    verdict: Verdict,
    pieces: Iterable[Piece] = (),
) -> bool:
    """Does the user's own sentence name exactly this action?

    pieces: what Morph has written here, only so that it is not taken for a command.
    """
    clauses = _commands(sentence, pieces)
    if not clauses:
        return False
    if action == "key":
        steps = key_steps(keys) or []
        return (
            verdict.sends == "ja"
            and not verdict.waits
            and len(steps) == 1
            and ENTER in steps[0]
            and steps[0] <= {ENTER, CTRL}
            and says_send(sentence, pieces)
        )
    if action not in ("left_click", "klick_element") or keys:
        return False
    # At worst the click sends, and that is exactly what the user asked for. But if the spot is
    # called something else ("Start video call"), they did not mean it
    if verdict.sends == "vielleicht":
        return (
            not verdict.waits
            and says_send(sentence, pieces)
            and (
                target.role in ("document", "pane", "window", "")
                or not _words(f"{target.element} {target.visible}")
            )
        )
    if not verdict.word:
        return False
    name, visible = normalized(target.element), normalized(target.visible)
    # the button is called something else than it looks like
    if (
        visible
        and _words(visible) != _words(name)
        and not (set(_words(visible)) <= set(_words(name)) and verdict.word in visible)
    ):
        return False
    delicate = {word for word in DELETING | INSTALLING if find_word(f"{name} {visible}", (word,))}
    if delicate - OWN_WORD_ENOUGH or verdict.waits and not delicate:
        return False
    if _names_button(clauses, name, verdict.word):
        return True
    pattern = _COMMAND.get(verdict.word)
    # "Commit that" never means "Commit and push"
    too_much = set(_label(name)) - set(_words(verdict.word)) - _HARMLESS_EXTRA
    if verdict.word in ("nicht speichern", "don't save", "dont save", "discard"):
        return not too_much and any(_DO_NOT_SAVE.match(clause) for clause in clauses)
    return (
        pattern is not None
        and not too_much
        and any(re.fullmatch(pattern, clause) for clause in clauses)
    )


def already_seen(
    pieces: Sequence[Piece], approved: str, target: Target | None = None, card: str = ""
) -> bool:
    """Did the card the user has just said yes to show exactly what Morph has written?

    It may not have held more than a few words besides ("Message to Lea: ..."), and no "not" that is
    missing in the field. target and card: if the chat names somebody who was nowhere on the card,
    the yes was for somebody else.
    """
    if target is not None and (
        missing := {
            x
            for x in _words(
                recipient_in(target) or (target.title if _names_someone(target) else "")
            )
            if x not in _GENERAL and len(x) > 1
        }
    ):
        on_the_card = _words(card)
        if not any(
            x == y or min(len(x), len(y)) >= 4 and (x.startswith(y) or y.startswith(x))
            for x in missing
            for y in on_the_card
        ):
            return False
    rest, texts = norm(approved), [norm(x.text) for x in pieces if x.text.strip()]
    # after an arrow key or undo there may be something else
    if not texts or any(x.foreign or not x.exact for x in pieces):
        return False
    for text in texts:
        if not text or not re.search(rf"(?<!\w){re.escape(text)}(?!\w)", rest):
            return False
        rest = rest.replace(text, " ", 1)
    return len(rest.split()) <= 8 and not _NO_COMMAND.search(rest)


def how_dictated(sentence: str, pieces: Sequence[Piece], target: Target) -> str:
    """Did the user say this text word for word and thereby ask for it to go out?

    "ganz": yes, and the field names the person they named. "fast": yes, only Windows does not say
    who it goes to. "": no, or not certain. The whole text is required: if one word is missing
    ("not"), it is not theirs any more.
    """
    if (
        len(pieces) != 1
        or pieces[0].foreign
        or pieces[0].old
        or not pieces[0].exact
        or not sentence
    ):
        return ""
    text = pieces[0].text
    # emoji, @, #, /: the user did not say that
    if any(
        char not in _ALLOWED_IN_TEXT
        and not char.isalnum()
        and unicodedata.category(char) not in ("Mn", "Mc")
        for char in text
    ):
        return ""
    said, typed = norm(sentence).split(), norm(text).split()
    if not typed:
        return ""
    who = recipient_in(target)
    names = set(_words(who) if who else _words(f"{target.element} {target.title}")) - _GENERAL
    for i in range(len(said) - len(typed), 0, -1):
        if said[i : i + len(typed)] != typed:
            continue
        head, rest = (
            _OPENING.sub("", " ".join(said[:i]) + " ").split(),
            " ".join(said[i + len(typed) :]),
        )
        rest = _OPENING.sub("", rest + " ").strip()
        if (
            rest
            and not re.fullmatch(_SEND, rest)
            or not head
            or not re.fullmatch(_WRITES, head[0])
            or _NO_COMMAND.search(" ".join(head))
        ):
            continue
        if not _is_complete(sentence, i - len(head), i, bool(who)):
            return ""
        between = [x for x in head[1:] if x not in _BRIDGE]
        named = [x for x in between if x in names]
        unknown = [x for x in between if x not in names]
        # the subject of a mail does not name the recipient
        if (
            named
            and not unknown
            and not re.search(r",|\+|&|\b(?:und|and)\b", who)
            and (who or _in_chat(target))
        ):
            return "ganz"
        # the field or the window names somebody else, or the start of their text is missing
        if who and unknown or len(unknown) > 2 or unknown and _names_someone(target):
            return ""
        return "fast"
    return ""


def _in_chat(target: Target) -> bool:
    return target.process.lower() in CHAT_APPS or bool(CHAT_TITLE.search(normalized(target.title)))


def _names_someone(target: Target) -> bool:
    """Does the title of a chat say who it is open with ("Tom Meier (DM) - Work - Slack")?

    WhatsApp names nobody there.
    """
    return _in_chat(target) and any(
        x not in _GENERAL | AI_SITES and not x.isdigit() for x in _words(target.title)
    )


def _is_complete(sentence: str, verb: int, text: int, who: bool) -> bool:
    """Does the typed text begin where theirs begins? verb and text: the how manieth word.

    After a colon or comma everything is their text ("Write: at most 100 francs" is not "100
    francs"). Without punctuation only a name stands between "Write" and the text, and it has a
    capital letter.
    """
    count, border, words = 0, None, []
    for match in re.finditer(r"\w+|[:,](?=\s)", sentence):
        if match[0] in ":,":
            if verb < count <= text and (border is None or match[0] == ":"):
                border = count
        else:
            words.append(match[0])
            count += 1
    if border is not None:
        return all(x.lower() in _BRIDGE for x in words[border:text])
    return who or all(
        x.lower() in _BRIDGE or x[0].isupper() and x.lower() not in _PRONOUN
        for x in words[verb + 1 : text]
    )
