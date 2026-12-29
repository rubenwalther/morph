"""One yes for a whole routine: talk it through first, then it runs without further cards for what
was agreed.

The yes covers rules that Claude proposes BEFORE the start, that the program announces in its own
words and that are frozen afterwards. Only this module checks whether an action falls under them,
and only by what Windows says and what the tools have typed themselves. What it cannot see for
certain is not covered: then the card comes as always. There are exactly two kinds of rules:

- senden: Enter in a chat program whose message field names the recipient ("Message to Lea Muster").
  Not in the browser (a page names its fields as it likes), not in mail programs (Windows does not
  say who the mail goes to), not in channels ("#general" exists on every server). The content has to
  come entirely from this run: field emptied with Ctrl+A, text typed, Enter, nothing in between.
- loeschen: Delete in the Explorer for files of one folder that were created after the yes. What was
  there before is never deleted without a card.

It ends with the run, with the emergency stop, when the user takes the mouse, or after VALID_S. What
is forbidden never gets here, the gatekeeper decides that first.
"""

from __future__ import annotations

import os
import re
import stat
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from ..common.texts import T
from ..tasks.learned_routines import SECRET, _text, _unless_secret
from .gatekeeper import (
    CTRL,
    DEL,
    ENTER,
    Target,
    Verdict,
    field_id,
    is_user_folder,
    key_steps,
    normalized,
)

RULES_MAX, TIMES_MAX = 4, 20
VALID_S = 900  # a yes holds at most this long, even if the routine is still running
OPEN_S = 180  # a plan that has been talked through waits this long for the yes
# Only programs that are exactly that: hosts like ApplicationFrameHost show any of them, and Claude
# or ChatGPT go on acting by themselves
CHATS = {
    "slack.exe": "slack",
    "discord.exe": "discord",
    "whatsapp.exe": "whatsapp",
    "whatsapp.root.exe": "whatsapp",
    "whatsappdesktop.exe": "whatsapp",
    "telegram.exe": "telegram",
    "ms-teams.exe": "teams",
    "teams.exe": "teams",
    "signal.exe": "signal",
    "messenger.exe": "messenger",
    "element.exe": "element",
    "threema.exe": "threema",
    "skype.exe": "skype",
}
FIELD_TO = re.compile(
    r"^(?:(?:(?:schreib\w*|sende) )?(?:eine )?nachricht an|(?:(?:type|write|"
    r"send) )?(?:a )?message(?: to)?|type to) (?P<wer>.+)$"
)
# in lower case: "Nachricht an Lea senden" (send), but "Nachricht an Lea Senden" is a name
FIELD_VERB = re.compile(r" (?:eingeben|schreiben|senden)\.?$")
# this is how the Explorer shows them, on the disk they have other names
GERMAN_NAMES = {"dokumente": "Documents", "bilder": "Pictures", "musik": "Music"}


class PlanError(ValueError):
    """A sentence for Claude: why this rule does not work."""


@dataclass(frozen=True)
class Rule:
    kind: str  # "senden" or "loeschen"
    # "slack", "teams", ... or "explorer.exe": the new and the old Teams have different names and
    # are the same
    program: str
    # what is compared: the recipient as the field names them, or the full path of the folder
    target: str
    shown: str  # what the user hears and reads for it
    times: int  # at most this many messages or files

    def __str__(self) -> str:  # for the log
        return f"{self.kind} {self.program} «{self.shown}» höchstens {self.times}"

    def sentence(self) -> str:
        return T(
            f"plan.{self.kind}",
            programm=program_name(self.program),
            ziel=self.shown,
            mal=self.times,
        )


def program_name(program: str) -> str:
    return {"whatsapp": "WhatsApp"}.get(program, program.split(".")[0].capitalize())


def recipient_in(target: Target) -> str:
    """Who a chat program sends the text in this field to. "" means that cannot be seen for certain.

    Whether it is the agreed program is checked by covers().
    """
    if not target.readable or target.password or target.role not in ("edit", "combobox"):
        return ""
    match = FIELD_TO.match(normalized(FIELD_VERB.sub("", target.element.strip())).rstrip("."))
    return _who(match["wer"]) if match else ""


def _who(name: str) -> str:
    who = normalized(name).removeprefix("@").strip()
    return "" if who.startswith("#") else who


def _folder(path: str) -> str:
    """The real path, or "" if it is no ordinary folder of the user (shared, startup, Morph's)."""
    path = path.strip().strip("\"'«»").replace("\\", "/")
    if not path:
        return ""
    if not os.path.isabs(path):
        first, _, rest = path.partition("/")
        path = os.path.join(os.path.expanduser("~"), first, rest)
        if not os.path.isdir(path):
            path = os.path.join(
                os.path.expanduser("~"), GERMAN_NAMES.get(first.lower(), first), rest
            )
    try:
        return os.path.realpath(path) if is_user_folder(path) else ""
    except (OSError, ValueError):  # ValueError: another drive
        return ""


def _comparable(path: str) -> str:
    return os.path.normcase(os.path.realpath(path))


def rule_from(proposal: dict) -> Rule:
    """Turn Claude's proposal into a rule that the program can really check."""
    times = proposal.get("mal", 1)
    if not isinstance(times, int) or not 1 <= times <= TIMES_MAX:
        raise PlanError(f"mal: 1 bis {TIMES_MAX}")
    if proposal["art"] == "senden":
        program = normalized(proposal.get("programm", ""))
        group = (
            CHATS.get(program)
            or CHATS.get(program + ".exe")
            or (program if program in CHATS.values() else "")
        )
        if not group:
            raise PlanError(
                f"In {program} sieht das Programm nicht sicher, an wen etwas geht. Diese Regel "
                f"weglassen und im Plan sagen, dass dort eine Karte kommt."
            )
        shown = _text(proposal["ziel"], 60).removeprefix("@")
        if not _who(shown):
            raise PlanError(
                "Für Kanäle und ohne Namen gibt es keine Regel: weglassen und im Plan sagen, dass "
                "dort eine Karte kommt."
            )
        return Rule("senden", group, _who(shown), shown, times)
    if not (path := _folder(proposal["ziel"])):
        raise PlanError(
            "Diesen Ordner gibt es nicht, oder er ist geteilt oder kein gewöhnlicher Ordner des "
            "Nutzers. Den ganzen Pfad nennen (etwa Downloads/Export) oder die Regel weglassen; "
            "dann kommt dort eine Karte."
        )
    # Shown as the folder is spelled; only the comparison uses the lower case form of Windows.
    parts = os.path.relpath(path, os.path.realpath(os.path.expanduser("~"))).split(os.sep)
    return Rule("loeschen", "explorer.exe", _comparable(path), _text(" / ".join(parts), 120), times)


@dataclass(frozen=True)
class PendingStart:
    """A spoken yes that counted: the routine starts after a moment of quiet.

    See core/plan_consent.py.
    """

    text: str
    stops: int  # how many emergency stops there had been by then
    voice_cuts: int  # and how often the voice had been cut short


class Plan:
    """A routine that is being talked through.

    rules is None: Claude has proposed nothing yet, so there is nothing to agree to.
    """

    def __init__(
        self, routine: dict, extra: str = "", before: Plan | None = None, word: str = ""
    ) -> None:
        """before and word: the plan the user has just said something about, and what they said.

        Only the words of that plan remain, never its rules.
        """
        self.routine, self.extra = routine, extra
        self.words: tuple[str, ...] = (*before.words, word) if before is not None else ()
        self.before = before.told if before is not None else ""
        self.rules: tuple[Rule, ...] | None = None
        self.told: str = ""
        self.since = -1e9  # since when a yes is meant for this plan
        # For the yes without the talk key (core/plan_consent.py):
        self.awaits_silence = False  # the program is announcing it right now
        self.announced_at: float | None = None  # when the announcement had been heard to its end
        self.voice_cuts = 0  # how often the voice had been cut short when the announcement began
        self.starting: PendingStart | None = None  # the yes counted, and it starts in a moment

    def propose(self, rules: list[dict]) -> list[str]:
        """Check the proposals and return what the program announces for them.

        Raises PlanError, and then there are no rules.
        """
        self.rules = None
        proposed = tuple(rule_from(rule) for rule in rules)
        if len({(rule.kind, rule.program, rule.target) for rule in proposed}) < len(proposed):
            raise PlanError("Zwei Regeln für dasselbe Ziel: zu einer zusammenfassen.")
        self.rules = proposed
        return [rule.sentence() for rule in proposed]

    def finished(self, told: str, now: float) -> str:
        """Claude has told the plan. Returns what the program adds.

        "" if Claude wants to know something first: then there is nothing to agree to yet. Without a
        proposal there are no rules, and after the yes it runs with cards.
        """
        self.told, self.since = told, now
        if told.rstrip(' "»”)').endswith("?") or self.rules is None and "?" in told:
            # otherwise the user's "yes" to this question would count for the whole run
            self.rules = None
            return ""
        self.rules = self.rules or ()
        return self.announcement()

    def announcement(self) -> str:
        allowed = (
            T("plan.darf", liste="; ".join(rule.sentence() for rule in self.rules))
            if self.rules
            else T("plan.darf_nichts")
        )
        return f"{allowed} {T('plan.stimmt')}"

    def confirmation(self) -> str:
        """What Morph repeats after a spoken yes, before it starts."""
        if not self.rules:
            return T("plan.starting_with_cards")
        return T("plan.starting", liste="; ".join(rule.sentence() for rule in self.rules))


class Permission:
    """The yes to a plan, for exactly one run."""

    title = ""  # the name of the routine: otherwise the app would only show "Yes" under "Recent"

    def __init__(
        self,
        rules: tuple[Rule, ...],
        stop: threading.Event,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self.rules, self.stop, self.clock = tuple(rules), stop, clock
        self._left = {rule: rule.times for rule in self.rules}
        self._until, self._since = clock() + VALID_S, wall_clock()
        self._ended = False
        self.cards = 0  # how much the user approved with a card in this run
        self.missing = ""  # why the last action was not covered, for the log

    def end(self) -> None:
        self._ended = True

    @property
    def valid(self) -> bool:
        if self.stop.is_set() or self.clock() >= self._until:
            self._ended = True  # for good: the next task clears the stop again
        return not self._ended

    def covers(
        self,
        action: str,
        data: dict,
        target: Target,
        verdict: Verdict,
        selection: Callable[[], Sequence[str]] = tuple,
    ) -> Rule | None:
        """The rule this action falls under, otherwise None. Counts it down at once.

        selection(): what is selected in the Explorer in front.
        """
        self.missing = "gilt nicht mehr"
        if not self.valid:
            return None
        self.missing = "keine Regel dafür"
        if action != "key" or (data.get("repeat") or 1) != 1:
            return None
        steps = key_steps(data.get("text", ""))
        if steps == [frozenset({ENTER})]:
            kind, destination, count = "senden", self._sends_to(data, target, verdict), 1
        elif steps == [frozenset({DEL})]:
            kind, (destination, count) = "loeschen", self._deletes_in(target, verdict, selection)
        else:
            return None
        process = target.process.lower()
        rule = next(
            (
                rule
                for rule in self.rules
                if destination
                and (rule.kind, rule.program, rule.target)
                == (kind, CHATS.get(process, process), destination)
            ),
            None,
        )
        if rule is None:
            return None
        if self._left[rule] < count:
            self.missing = "schon so oft wie vereinbart"
            return None
        self._left[rule] -= count
        return rule

    def _sends_to(self, data: dict, target: Target, verdict: Verdict) -> str:
        if verdict.waits or not verdict.reason.startswith("Enter "):
            return ""
        field, text = data.get("rein") or (None, "")
        if field != field_id(target) or not text.strip():
            self.missing = "Inhalt nicht sicher bekannt"
            return ""
        # "/msg #all ..." goes to other people
        if text.lstrip().startswith("/") or SECRET.search(text) or _unless_secret(text) != text:
            self.missing = "Befehl oder etwas Geheimes im Text"
            return ""
        return recipient_in(target)

    def _deletes_in(
        self, target: Target, verdict: Verdict, selection: Callable[[], Sequence[str]]
    ) -> tuple[str, int]:
        # in the tree on the left, Delete removes the folder, not the selection
        if verdict.reason != "löscht Dateien" or not target.readable or target.role != "listitem":
            return "", 0
        try:
            paths = selection()
            folders = {_comparable(os.path.dirname(path)) for path in paths}
            if len(folders) != 1 or not all(self._is_new(path) for path in paths):
                self.missing = "Datei von vorher oder Auswahl unklar"
                return "", 0
        except (OSError, ValueError):
            return "", 0
        return folders.pop(), len(paths)

    def _is_new(self, path: str) -> bool:
        """An ordinary file that did not exist before the yes.

        Moving and renaming do not change the time of creation under Windows.
        """
        stat_result = os.lstat(path)
        return stat.S_ISREG(stat_result.st_mode) and created_at(stat_result) >= self._since

    def summary(self) -> str:
        """What Morph sent and deleted in this run without a card, and how much the user approved
        with one.
        """
        parts = [
            T(
                f"plan.getan.{rule.kind}",
                programm=program_name(rule.program),
                ziel=rule.shown,
                n=rule.times - self._left[rule],
            )
            for rule in self.rules
            if self._left[rule] < rule.times
        ]
        done = (
            T("plan.getan", liste="; ".join(parts))
            if parts
            else T("plan.getan_nichts")
            if self.rules
            else ""
        )
        return " ".join(
            sentence
            for sentence in (done, T("plan.getan_karten", n=self.cards) if self.cards else "")
            if sentence
        )


def created_at(stat_result: os.stat_result) -> float:
    return getattr(stat_result, "st_birthtime", stat_result.st_ctime)


def field_content_after(
    name: str, text: str, times: float, target: Target, inside: tuple | None
) -> tuple | None:
    """What this field surely holds: (field, text), since everything in it was selected with Ctrl+A
    and overwritten.

    Any other action in between (pasting, a click, an arrow key) makes it uncertain, then None.
    """
    field = field_id(target)
    if name == "key" and times == 1 and key_steps(text) == [frozenset({CTRL, 65})]:
        return field, ""
    if (
        name == "type"
        and inside is not None
        and inside[0] == field
        and not re.search(r"[\r\n\t]", text)
    ):
        return field, inside[1] + text
    return None
