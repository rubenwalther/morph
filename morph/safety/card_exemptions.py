"""What needs no card with "Cards: only for what matters" ([freigabe] karten = "wichtig").

Pure logic without Windows. Here, and only here, it says what then goes ahead without a card and
without a countdown: what can be taken back and concerns nobody else. It is a list of what surely
does not matter. Whatever is not on it, also anything nobody here knows, matters and gets its card
as always:

- text to others that the user neither dictated nor explicitly asked to send
- deleting, overwriting, closing without saving
- paying, ordering, cancelling a contract
- installing, starting something downloaded, more rights
- addresses with extras on unknown sites
- commands in a terminal that terminal_commands.py and safe_file_commands.py do not surely know as
  reading or reversible

What is blocked stays blocked, the gatekeeper decides that first.

The list may only be used in a task that surely comes from the user: talk key, keyboard, click, or
Morph's name under the conditions of card_rights.py. Never for connected chats, never with "always
listen", and never if the user wants to be asked in this task. The tools check that
(tools/task_rights.py).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from ..language.understanding import norm
from ..language.user_request import UNGRADED, asks_for, goes_to_ai, site_name
from .free_hand import FreeHand, is_harmless_draft, is_reversible, is_tidying_draft, kinds_in
from .gatekeeper import Rules, Target, Verdict, normalized

if TYPE_CHECKING:
    from ..language.recipient import Recipient
    from ..language.user_request import Piece

# Instead of True: said without the talk key, but it counts as if it had been held
# (core/card_rights.py). Where the real key is needed, the code says "is True"
LIKE_KEY = "wie"


class _Overheard(int):
    """Counts as "without the key" in every condition and can still be recognised."""

    def __repr__(self) -> str:
        return "FREI"


# Instead of False: said without Morph's name and without the key, and Morph understood from the
# situation that it was meant (free_talk.py). The sentence carries this along everywhere: cards then
# always wait, and it never gives more rights. Checked with "is OVERHEARD"
OVERHEARD = _Overheard(0)
# This is how one says that Morph should ask about exactly this task. Then it shows every card as
# usual
_ASK_ME = re.compile(
    r"\b(?:frage?|fragst)\s+(?:(?:mich|mir|aber|bitte|zuerst|erst|vorher|jedes\s+mal|immer|noch|"
    r"dann|doch|lieber|bei\s+mir)\s+)*(?:nach\b|vorher|zuerst|erst|bevor|jedes\s+mal|immer|wenn|"
    r"ob\s+(?:das|es|ich|du|ok))|"
    r"\bfrage?\s+(?:bei\s+)?mich\b(?!\s+(?:\w+\s+)*(?:ab|aus)\b|\s+(?:was|etwas|nicht|nichts|"
    r"nie)\b)|\bzeige?\s+(?:(?:mir|es|das|sie|ihn|den|die|bitte|aber|entwurf)\s+)*(?:zuerst|"
    r"vorher|erst|bevor)\b(?=\s*$|\s+(?:den\s+entwurf|was|wie|es|und|dann|du|bevor)\b)|\b(?:erst|"
    r"zuerst|vorher)\s+fragen\b|\b(?:lass|will)\s+(?:mich|ich)\s+(?:es\s+|das\s+)?(?:zuerst|"
    r"vorher|erst)\b|"
    r"\bbevor\s+du\s+(?:etwas|was|es|das|irgendetwas)\b|\b(?:nicht|"
    r"nichts)\s+(?:\w+\s+){0,2}ohne\s+(?:zu\s+|mich\s+zu\s+|mein\s+)?(?:fragen|ja|okay|ok)\b|"
    r"\b(?:ask|check\s+with)\s+me\b(?!\s+(?:again|anymore|every|all))|\bshow\s+(?:me|it|"
    r"them)\b(?:\s+\w+){0,4}\s+(?:first|before)\b|\bbefore\s+you\s+(?:do|send|move|change)\b|"
    r"\bwithout\s+(?:my\s+(?:ok|okay|yes)|checking)\b"
)


def wants_to_be_asked(sentence: str) -> bool:
    """Does the user want to be asked first: "Clean up, but ask me before you move anything"?

    Never "Don't ask", and never "Ask Lea".
    """
    from .free_hand import stop_asking

    text = re.sub(
        r"\b(?:don\s?t|do\s+not|nicht|never|stop|quit|without)\s+(?:\w+\s+)?ask(?:ing)?\b(?:\s+me)"
        r"?",
        " ",
        norm(sentence or ""),
    )
    return bool(_ASK_ME.search(text)) and not stop_asking(sentence)


@dataclass(frozen=True)
class Case:
    """An action the gatekeeper asks about, and what the tools know about it."""

    action: str
    keys: str
    target: Target
    verdict: Verdict
    pieces: list[Piece] = field(
        default_factory=list
    )  # what Morph has written here and not yet sent
    # the user's "yes to everything", with what they excluded
    free_hand: FreeHand = field(default_factory=FreeHand)
    terminal: bool = False  # only opens an ordinary terminal
    # does the user's own sentence name exactly this action? When sending: "and send it"
    asked_for: bool = False
    dictated: str = ""  # see user_request.how_dictated: "ganz", "fast" or ""
    seen: bool = False  # the user has just said yes on a card to exactly this text
    recipient: Recipient | None = None  # who it goes to (recipient.Recipient)
    repeated: bool = False  # from "Again"
    sentence: str = ""  # the user's last sentence in this task
    # () -> bool: does the window have nothing but "OK"?
    only_ok: Callable[[], bool] = staticmethod(lambda: False)


def why_no_card(case: Case, rules: Rules) -> str:
    """Why this action needs no card (for the log), otherwise "": then it matters."""
    verdict = case.verdict
    if case.free_hand.unclear or case.target.password:
        return ""
    if case.terminal:
        # what runs there afterwards is checked command by command
        return "terminal" if case.free_hand.covers({"terminal", "starten"}) else ""
    # deleting, installing, starting, addresses with extras, pasting into a terminal
    if verdict.waits:
        return ""
    if verdict.harmless:
        return "harmlos"
    if is_programming(case, rules):
        return "programmieren"
    if verdict.sends == "ja" or case.dictated:
        return _why_send(case)
    if case.repeated or not case.free_hand.covers(
        {"anmelden" if verdict.word in ("login", "log in", "sign in") else "bestaetigen"}
    ):
        return ""
    # on GitHub the others see it at once: that is no commit on this PC, but already the push
    if verdict.word == "commit" and case.target.process.lower() in rules.browser:
        return "verlangt" if case.asked_for else ""
    if is_reversible(case.action, case.keys, case.target, verdict, case.pieces, rules):
        return "umkehrbar"
    if (
        verdict.word == "ok"
        and case.action in ("left_click", "klick_element")
        and not case.keys
        and case.target.process.lower() not in rules.browser
        and case.only_ok()
    ):
        return "nur ok"  # a notice one can only take note of: there is nothing to decide
    return ""


# "Solve the exercise and test it": running the code is part of programming, and nobody reads a
# solution on a practice site. Morph should never get stuck on what does not matter
EDITORS = frozenset(
    {
        "code.exe",
        "code - insiders.exe",
        "cursor.exe",
        "windsurf.exe",
        "pycharm64.exe",
        "idea64.exe",
        "clion64.exe",
        "webstorm64.exe",
        "devenv.exe",
    }
)
PRACTICE_SITES = frozenset(
    {"leetcode", "neetcode", "hackerrank", "codeforces", "codewars", "code expert", "codeexpert"}
)
_CONTEST = re.compile(r"contest|wettkampf|wettbewerb|assessment|interview|prüfung|exam", re.I)
_RUN_WORDS = frozenset(
    """
        run ausführen starten code python java file datei test tests all alle cell zelle current
        aktuelle ohne without debugging debug
        """.split()
)
_SUBMIT_WORDS = frozenset("submit einreichen abgeben code solution lösung".split())


def _asks_to(first: str, last: str, more: str) -> re.Pattern:
    r"""A clause whose verb is one of these.

    The position counts, not the word: "test" and "run" are also things ("Delete the test", "Rename
    the run function"). As a command the verb comes first ("Test it", "Run it") or, after "Kannst
    du" and the like, last ("das mal testen", "f\u00fchr das aus").
    """
    trailing = r"(?: (?:bitte|mal|jetzt|gleich|nochmal|please|now|again))*$"
    return re.compile(
        rf"^(?:{first})\b|^(?:das|den|die|es|ihn|sie|mir|uns|soll|sollst|musst|lass|(?:dies|mein|"
        rf"all|ein)\w*)\b.*\b(?:{last}){trailing}|\b(?:you|want|need|like|try) to (?:{first})\b|"
        rf"(?:{more}){trailing}"
    )


_SOLVE = r"lös(?:e|en|t|st)?|solve"
_WANTS_RUN = _asks_to(
    rf"{_SOLVE}|test(?:e|en|et)?|prob(?:e|ier\w*)?|try(?! to\b)|run|lauf(?:e|t)?|debugg?(?:e|en)?|"
    rf"programmier(?:e|en|t|st)?",
    "lösen|testen|(?:aus)?probieren|ausführen|laufen lassen|debuggen|programmieren",
    r"^lass\b.*\blaufen|.*\bzum laufen(?: bringen)?|^(?:let|make|have)\b.*\brun|^führ(?:e|en|"
    r"t)?\b.*\baus",
)
_WANTS_SUBMIT = _asks_to(
    rf"{_SOLVE}|submit",
    "lösen|einreichen|abgeben",
    r"^let s submit(?: it| this| that)?|^reich(?:e|en|t)?\b.*\bein|^gib\b.*\bab",
)


def is_programming(case: Case, rules: Rules) -> bool:
    """ "Run" and "Submit" while programming.

    "Run" in an editor if the user wants something solved, tested or run; "Run" on a practice site
    always; "Submit" there only if the user has it solved or submitted.
    """
    process, site, words = (
        case.target.process.lower(),
        site_name(case.target),
        set(re.findall(r"\w+", normalized(f"{case.target.element} {case.target.visible}"))),
    )
    if (
        case.action not in ("left_click", "klick_element")
        or case.keys
        or case.repeated
        or not case.free_hand.covers({"bestaetigen"})
        or "senden" in case.free_hand.except_for
    ):
        return False
    practising = process in rules.browser and site in PRACTICE_SITES
    if case.verdict.word in ("run", "ausführen"):
        return words <= _RUN_WORDS and (
            practising or process in EDITORS and asks_for(case.sentence, _WANTS_RUN)
        )
    return (
        case.verdict.word in ("submit", "einreichen", "abgeben")
        and words <= _SUBMIT_WORDS
        and practising
        and case.target.address in UNGRADED.get(site, ())
        and not _CONTEST.search(case.target.title)
        and asks_for(case.sentence, _WANTS_SUBMIT)
    )


# Part of the frame of every window: nothing is decided with it
_WINDOW_FRAME = frozenset(
    {
        "schliessen",
        "schließen",
        "close",
        "minimieren",
        "minimize",
        "maximieren",
        "maximize",
        "wiederherstellen",
        "verkleinern",
        "restore",
        "system",
        "hilfe",
        "help",
        "app",
        "anwendung",
        "application",
    }
)


def only_ok(elements: Iterable[Any]) -> bool:
    """Apart from its frame, does this window have only one button "OK" and nothing to choose or
    fill in?

    Then leaving is the only thing one can do there. elements: what uia.elements() returns.
    """
    remaining = [
        element
        for element in elements
        if not (
            element.role in ("button", "menuitem", "menubar", "titlebar", "splitbutton")
            and normalized(element.name) in _WINDOW_FRAME
        )
    ]
    return (
        len(remaining) == 1
        and remaining[0].role == "button"
        and normalized(remaining[0].name) == "ok"
    )


# Claude has a "Publish" as well: everybody sees that
_ONLY_SENDS = frozenset(
    {"", "senden", "send", "send now", "abschicken", "absenden", "submit", "antworten senden"}
)


def _why_send(case: Case) -> str:
    """Sending goes ahead only if the text or the sending comes from the user and it is certain
    where it goes.

    At Claude or ChatGPT it concerns nobody else.
    """
    new_pieces = [x for x in case.pieces if not x.old]
    if (
        case.repeated
        or "senden" in case.free_hand.except_for
        or case.free_hand.only
        or any(x.foreign for x in case.pieces)
        or case.recipient is not None
        and bool(case.recipient.doubt or case.recipient.picked)
    ):
        # the user may never have seen what was pasted, and where Claude picked the conversation,
        # the user first sees which one
        return ""
    if goes_to_ai(case.target):
        return (
            "an eine KI"
            if case.verdict.sends == "ja" and new_pieces and case.verdict.word in _ONLY_SENDS
            else ""
        )
    if not getattr(case.recipient, "name", ""):  # Windows names nobody
        return ""
    # "Write Tom: ..." means send, not publish, cancel or apply
    if case.verdict.word not in _ONLY_SENDS and not case.asked_for:
        return ""
    return (
        "diktiert"
        if case.dictated == "ganz" or case.seen
        else "verlangt"
        if case.asked_for and getattr(case.recipient, "named", False)
        else ""
    )


def commands_need_no_card(commands: list, free_hand: FreeHand) -> bool:
    """Does Morph surely know each of these commands as reading, or as mere tidying up that can be
    taken back?

    What the user only named word for word is not reversible because of that.
    """
    return bool(commands) and all(
        x.kind == "liest" or x.tidies is not None and free_hand.covers(x.tidies.kinds)
        for x in commands
    )


def draft_needs_no_card(text: str, free_hand: FreeHand) -> bool:
    """Claude's own card (`freigabe`): only muting, the view, closing a window, or sorting files."""
    return (
        not (free_hand.unclear or kinds_in(text) & free_hand.except_for)
        and is_harmless_draft(text)
        or is_tidying_draft(text, free_hand)
    )
