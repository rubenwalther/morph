"""Morph adjusts itself: whatever the user wants to be different about it, in whatever words, leads
to a setting or a habit, or goes on the wish list (experiment).

Most of this existed already: fixed sentences (understanding.py), the tool `einstellung`, habits.
This module adds what was missing:
- every setting without a fixed sentence (the pause before a click, the seconds on the cards,
  subtitles, cost limits ...), also "a bit more" and "less": was = wert
- undo: for every change Morph remembers what was there before, no matter whether it came from a
  sentence, from Claude, from the menu or from the window (check). "Zurück" undoes the last one
- wishes: if something does not exist yet, Morph says so and writes it down. The list is in the
  window under experiments (wuensche.json, only on this PC)

Morph never changes its own program code: there is no tool for it, and only what is in
settings_catalog.SETTINGS can be changed. Where a change allows Morph more or costs more, the
program asks first, even if it is only an undo. As before, changes are made after the task and by
the program, which says what is different now.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..common import settings_catalog
from ..common.configuration import write_atomically
from ..common.experiments import needs_real_key
from ..common.settings_catalog import SETTINGS_BY_ID, InvalidValueError, Setting, current_value
from ..common.texts import T
from ..common.texts import current_language as language_now

# how often it looks for changes; how many changes can be undone
CHECK_INTERVAL_S, CHANGES_KEPT = 1.0, 20
# this long after a change a bare "Zurück" means that change, if Morph did nothing else since
UNDO_MEANT_S = 180.0
MAX_WISHES, WISH_LENGTH = 60, 160
# Claude never touches these: technical names where a wrong word would make Morph silent or deaf,
# and the stop key
NEVER_BY_CLAUDE = frozenset(
    {
        "tasten.stopp",
        "mund.stimme",
        "mund.piper",
        "mund.stimme_de",
        "mund.stimme_en",
        "ohr.modell",
        "ohr.mikrofon",
        "ohr.weckwoerter",
        "gehirn.lokal_modell",
        "schwarm.gemini_modell",
        "schwarm.je_helfer",
        "ordner.wurzeln",
        # the last seven have a way of their own
        "ohr.name",
        "nutzer.name",
        "verbinden.an",
        "gehirn.weg",
        "gehirn.konto",
        "schwarm.weg",
        "ohr.frei_handeln",
    }
)
UNDO = re.compile(
    r"^(?:(?:nein|nee|ne|no|ach|ok|okay|oh|und|jetzt|bitte|please|doch|lieber|dann|"
    r"das\s+war\s+besser)\s+)*(?:"
    r"(?:wieder\s+)?zurück(?:\s+(?:damit|bitte))?|(?:mach|stell|nimm|dreh|änder)e?\s+(?:das|es|"
    r"die\s+änderung|die\s+umstellung)\s+(?:(?:bitte|doch|lieber|mal|sofort|gleich|"
    r"wieder)\s+)*(?:rückgängig|zurück|wie\s+(?:vorher|vorhin|davor|es\s+war))|"
    r"(?:(?:mach|stell)e?\s+(?:(?:das|es|ihn)\s+)?)?(?:bitte\s+|wieder\s+|lieber\s+|"
    r"so\s+)*wie\s+(?:vorher|vorhin|davor|es\s+(?:vorher\s+)?war)|vorher\s+war\s+(?:es\s+)?besser|"
    r"undo(?:\s+(?:that|it))?|(?:change|put|set|turn|switch)\s+(?:it|that)\s+back|"
    r"back\s+to\s+(?:how|what)\s+it\s+was|(?:like|as\s+it\s+was)\s+before)(?:\s+(?:bitte|please|"
    r"wieder))*$"
)
_MORE, _LESS = (
    re.compile(
        r"^\W*(?:etwas |viel |a bit |much )?(?:mehr|höher|länger|grösser|schneller|more|higher|"
        r"longer|\+)\W*$",
        re.I,
    ),
    re.compile(
        r"^\W*(?:etwas |viel |a bit |much )?(?:weniger|tiefer|kürzer|kleiner|langsamer|less|lower|"
        r"shorter|-)\W*$",
        re.I,
    ),
)
_ON, _OFF = (
    re.compile(r"^(?:an|ein|ja|true|on|yes|1)$", re.I),
    re.compile(r"^(?:aus|ab|nein|false|off|no|0)$", re.I),
)
# steps for "a bit more"
ROUND_STEPS = (
    0,
    0.25,
    0.5,
    0.75,
    1,
    1.5,
    2,
    3,
    4,
    5,
    8,
    10,
    15,
    20,
    30,
    40,
    60,
    80,
    100,
    120,
    150,
    200,
    300,
    400,
    600,
    800,
    1000,
    1600,
    2400,
    3600,
    5000,
    10000,
    20000,
    50000,
    100000,
    200000,
    400000,
    1000000,
)


def can_set(setting: Setting) -> bool:
    """May Claude change this setting by its id?"""
    return setting.id not in NEVER_BY_CLAUDE and setting.kind != "liste"


def only_by_value() -> list[Setting]:
    """The settings without a fixed sentence: only these are named in the description of the tool,
    all others have one.
    """
    return [
        setting
        for setting in settings_catalog.SETTINGS
        if can_set(setting)
        and not setting.tool_name
        and not any(choice.sentence[0] for choice in setting.choices)
    ]


def _possible_values(setting: Setting) -> str:
    if setting.kind == "zahl":
        return f"{setting.limits[0]} bis {setting.limits[1]}"
    if setting.kind == "schalter":
        return "an, aus"
    if setting.id == "ohr.woerter":
        return "ein Wort dazu"
    if setting.kind == "taste":
        return "f1 bis f24, rshift, rctrl ..."
    return ", ".join(str(choice.value) for choice in setting.choices)


def tool_description() -> str:
    """What is added to the description of the tool `einstellung`."""
    return (
        " Was keinen Satz in wert hat, stellen Sie mit was = wert um: die Kennung in name (dort "
        "steht, welche es gibt), in neu der Wert oder nur mehr oder weniger. was = zurueck nimmt "
        "die letzte Umstellung zurück. was = liste nennt alles samt jetzigem Wert und seine "
        "Wünsche. Will er etwas an Ihnen anders und es gibt dafür weder Satz noch Wert noch "
        "Gewohnheit (wie Sie "
        "arbeiten, antworten oder ablegen, ist immer eine), dann was = wunsch, sein Wunsch als "
        "kurzer Satz in name: Er kommt auf seine Wunschliste, und Sie sagen ehrlich, dass es noch "
        "nicht geht. «Lass das mit dem Licht», «Sei langsamer beim Klicken»: Suchen Sie, was er "
        "meint, statt nachzufragen."
    )


def setting_ids() -> str:
    """The ids that exist for was = wert."""
    return "Bei was = wert die Kennung, ohne Angabe dahinter: an oder aus. " + "; ".join(
        f"{setting.id} ({setting.name[0]}"
        f"{'' if setting.kind == 'schalter' else ', ' + _possible_values(setting)})"
        for setting in only_by_value()
    )


# -- values ---------------------------------------------------------------------------------------
def value_text(setting: Setting, value: Any) -> str:
    """What the user calls this value."""
    is_english = language_now() == "en"
    if name := next(
        (
            choice.name[is_english]
            for choice in setting.choices
            if choice.value == value and isinstance(choice.value, bool) == isinstance(value, bool)
        ),
        "",
    ):
        return name
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value) if str(value).strip() else T("umstellen.leer")


def interpret(setting: Setting, new: str, current: Any) -> Any:
    """The value that is meant: "0,8 Sekunden", "aus", "Gross", "mehr".

    InvalidValueError if nothing fits or it is at its limit already.
    """
    cleaned = " ".join(str(new if new is not None else "").split())
    direction = 1 if _MORE.match(cleaned) else -1 if _LESS.match(cleaned) else 0
    if setting.kind == "zahl":
        if direction:
            low, high = setting.limits
            steps = [x for x in ROUND_STEPS if low <= x <= high] + [high]
            value = float(str(current).replace(",", "."))
            if setting.id == "mund.tempo":
                target = round(value + 0.15 * direction, 2)
                target = min(max(target, low), high)
            else:
                target = (
                    next((x for x in steps if x > value + 1e-9), high)
                    if direction > 0
                    else next((x for x in reversed(steps) if x < value - 1e-9), low)
                )
            if abs(target - value) < 1e-9:
                raise InvalidValueError(
                    T(
                        "umstellen.anschlag",
                        name=setting.name[language_now() == "en"],
                        wert=value_text(setting, current),
                    )
                )
            return settings_catalog.validated(setting, target)
        match = re.search(r"-?\d+(?:[.,]\d+)?", cleaned.replace("'", "").replace("’", ""))
        return settings_catalog.validated(setting, match[0] if match else cleaned)
    if setting.kind == "schalter":
        is_on = _ON.match(cleaned) or direction > 0
        if not is_on and not (_OFF.match(cleaned) or direction < 0):
            raise InvalidValueError(T("kon.app.nein.wert"))
        return bool(is_on)
    if setting.kind == "wahl":
        if direction:
            index = (
                next((i for i, choice in enumerate(setting.choices) if choice.value == current), 0)
                + direction
            )
            if not 0 <= index < len(setting.choices):
                raise InvalidValueError(
                    T(
                        "umstellen.anschlag",
                        name=setting.name[language_now() == "en"],
                        wert=value_text(setting, current),
                    )
                )
            return setting.choices[index].value
        for choice in setting.choices:
            if cleaned.lower() in (
                str(choice.value).lower(),
                choice.name[0].lower(),
                choice.name[1].lower(),
            ):
                return choice.value
        return settings_catalog.validated(setting, cleaned)
    # names it should spell correctly: one is added, the others stay
    if setting.id == "ohr.woerter":
        known = [x.strip() for x in str(current or "").split(",") if x.strip()]
        return settings_catalog.validated(
            setting,
            ", ".join(
                dict.fromkeys([*known, *(x.strip() for x in cleaned.split(",") if x.strip())])
            ),
        )
    return settings_catalog.validated(
        setting, cleaned.lower() if setting.kind == "taste" else cleaned
    )


def would_allow_more(setting: Setting, old: Any, new: Any) -> bool:
    """Does the new value allow Morph more than the old one, or cost more?"""
    if any(
        choice.allows_more
        and choice.value == new
        and isinstance(choice.value, bool) == isinstance(new, bool)
        for choice in setting.choices
    ):
        return True
    if setting.raises in ("hoch", "tief") and setting.kind == "zahl":
        try:
            difference = float(new) - float(old)
        except (TypeError, ValueError):
            return True
        return difference > 0 if setting.raises == "hoch" else difference < 0
    return bool(setting.raises) and old != new


# -- wishes ---------------------------------------------------------------------------------------
class Wishes:
    """What the user would like to have and does not exist yet.

    Only text, only on this PC; nothing is ever run from it.
    """

    def __init__(self, path: Path | None = None, today: Any = dt.date.today) -> None:
        self.path, self.today, self._lock = path, today, threading.RLock()
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path else []
        except (OSError, ValueError):
            raw = []
        self.entries: list[dict[str, Any]] = [
            {
                "text": self._clean(entry["text"]),
                "seit": str(entry.get("seit") or ""),
                "mal": entry["mal"] if isinstance(entry.get("mal"), int) else 1,
            }
            for entry in (raw if isinstance(raw, list) else [])
            if isinstance(entry, dict)
            and isinstance(entry.get("text"), str)
            and self._clean(entry["text"])
        ][-MAX_WISHES:]

    @staticmethod
    def _clean(raw: object) -> str:
        text = " ".join(
            "".join(
                letter for letter in str(raw) if letter.isprintable() or letter.isspace()
            ).split()
        ).strip(' .!«»"')
        return text if len(text) <= WISH_LENGTH else text[:WISH_LENGTH].rsplit(" ", 1)[0] + " …"

    def add(self, text: str) -> dict | None:
        """The same wish again only counts up: this shows what matters to the user."""
        from ..content.documents import _terms

        wish = self._clean(text)
        if len(wish) < 4:
            return None
        with self._lock:
            wanted = set(_terms(wish))
            known = next(
                (
                    entry
                    for entry in self.entries
                    if entry["text"].lower() == wish.lower()
                    or wanted
                    and len(wanted & (present := set(_terms(entry["text"]))))
                    / len(wanted | present)
                    >= 0.75
                ),
                None,
            )
            if known is None:
                known = {"text": wish, "seit": self.today().isoformat(), "mal": 0}
                self.entries = [*self.entries, known][-MAX_WISHES:]
            known["mal"] += 1
            self._save()
            return known

    def remove(self, text: str) -> bool:
        with self._lock:
            before = len(self.entries)
            self.entries = [entry for entry in self.entries if entry["text"] != text]
            self._save()
            return len(self.entries) < before

    def _save(self) -> None:
        if self.path is not None:
            with contextlib.suppress(OSError):
                write_atomically(self.path, json.dumps(self.entries, ensure_ascii=False, indent=1))


# -- all together ---------------------------------------------------------------------------------
class SelfAdjusting:
    """d: the main program."""

    def __init__(
        self, morph: Any, data: Path | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.d, self.clock = morph, clock
        self.wishes = Wishes(data / "wuensche.json" if data else None)
        self._lock = threading.RLock()
        self._last_state: tuple[dict, list] | None = None
        self._next_check = 0.0
        # {"at", "values": {id: (old, new)}, "habits": (old, new) or None}, the latest one at the
        # end
        self.before: list[dict] = []

    # -- what has changed -------------------------------------------------------------------------
    def _state_now(self) -> tuple[dict, list]:
        values = self.d.config.values
        return {
            setting.id: current_value(setting, values)
            for setting in settings_catalog.SETTINGS
            if setting.kind != "liste"
        }, list(self.d.habits.entries)

    def check(self, at_once: bool = False) -> None:
        """From the key loop, once a second: if something changed, no matter who did it, remember
        what was there before. at_once: now instead of at the next round.
        """
        if not at_once and self.clock() < self._next_check:
            return
        self._next_check = self.clock() + CHECK_INTERVAL_S
        with self._lock:
            now, before = self._state_now(), self._last_state
            self._last_state = now
            if before is None or before == now:
                return
            values = {
                i: (before[0].get(i), value)
                for i, value in now[0].items()
                if i in before[0] and before[0][i] != value
            }
            self.before = [
                *self.before,
                {
                    "at": self.clock(),
                    "values": values,
                    "habits": (before[1], now[1]) if before[1] != now[1] else None,
                },
            ][-CHANGES_KEPT:]

    def means_undo(self, text: str) -> bool:
        """A bare "Zurück" or "Nein, lieber wie vorher": does it mean the last change?

        Only shortly after it, and only if Morph did nothing else since. Otherwise Claude decides.
        """
        from ..language.understanding import norm

        if not UNDO.match(norm(text)):
            return False
        self.check(at_once=True)
        last = self.before[-1]["at"] if self.before else None
        if last is None or self.clock() - last > UNDO_MEANT_S:
            return False
        deed = next(
            (
                candidate
                for candidate in reversed(self.d.tools.deeds.entries)
                if candidate.name != "fest"
            ),
            None,
        )
        return deed is None or deed.at < last

    def undo(self) -> str:
        """Undoes the last change and returns what Morph says.

        If the old value allowed more, it asks first.
        """
        self.check(at_once=True)
        with self._lock:
            if not self.before:
                return T("umstellen.nichts")
            last = self.before.pop()
        allowing_more = [
            SETTINGS_BY_ID[i]
            for i, (old, new) in last["values"].items()
            if would_allow_more(SETTINGS_BY_ID[i], new, old)
        ]
        if allowing_more:
            is_english = language_now() == "en"
            question = T(
                "umstellen.zurueck_frage",
                was=", ".join(
                    f"«{setting.name[is_english]}: "
                    f"{value_text(setting, last['values'][setting.id][0])}»"
                    for setting in allowing_more
                ),
            )
            from ..language.no_modes import FollowUp

            self.d.everyday._offer(
                FollowUp(
                    question,
                    lambda with_key: self.d.reply(self._undo(last)),
                    needs_real_key=any(
                        needs_real_key(i, old) for i, (old, _) in last["values"].items()
                    ),
                    question=question,
                ),
                question,
                level="immer",
            )
            return ""
        return self._undo(last)

    def _undo(self, last: dict) -> str:
        said = []
        for i, (old, new) in last["values"].items():
            setting = SETTINGS_BY_ID[i]
            # something else has been set in the meantime: leave it
            if current_value(setting, self.d.config.values) != new:
                continue
            try:
                settings_catalog.change(self.d, i, old, anyway=True)
                said.append(
                    T(
                        "umstellen.eins",
                        name=setting.name[language_now() == "en"],
                        wert=value_text(setting, old),
                    )
                )
            except InvalidValueError as error:
                said.append(str(error))
        if last["habits"] is not None and self.d.habits.entries == last["habits"][1]:
            self.d.habits.replace_all(last["habits"][0])
            said.append(T("umstellen.gewohnheit"))
        with self._lock:
            # the undo itself is not a new change: otherwise "Zurück" would only go back and forth
            self._last_state = self._state_now()
        self.d.log.write(
            "umgestellt_zurueck",
            was=list(last["values"]) + (["gewohnheit"] if last["habits"] else []),
        )
        return T("umstellen.zurueck", was=" ".join(said)) if said else T("umstellen.nichts")

    # -- from Claude ------------------------------------------------------------------------------
    def from_claude(self, was: str, name: str = "", neu: str = "") -> str:
        """For the tool `einstellung`: liste, wert, zurueck, wunsch.

        Raises ValueError with a sentence for Claude if it is not possible.
        """
        morph = self.d
        if was == "liste":
            return self.overview()
        if morph.chat.task_from_chat:
            return "Abgelehnt: Das stellt nur der Nutzer selbst um, nicht ein Chat."
        promise = (
            "Das Programm {was} gleich nach diesem Auftrag und sagt es dem Nutzer selbst. "
            "War das alles, antworten Sie nur mit OK, ohne Erklärung und ohne Frage."
        )
        if was == "zurueck":
            self.check(at_once=True)
            if not self.before:
                raise ValueError(
                    "Seit dem Start hat sich nichts geändert, das sich zurücknehmen liesse. Mit "
                    "was = liste sehen Sie, was gilt."
                )
            self._afterwards(
                lambda with_key: self._say(self.undo()), "einstellung", T("umstellen.zurueck_soll")
            )
            return promise.format(was="nimmt es zurück")
        if was == "wunsch":
            if (wish := self.wishes.add(name)) is None:
                raise ValueError("wunsch braucht in name den Wunsch als kurzen Satz.")
            morph.log.write("wunsch", laenge=len(wish["text"]), mal=wish["mal"])
            return (
                f"Notiert auf der Wunschliste"
                f"{' (zum ' + str(wish['mal']) + '. Mal)' if wish['mal'] > 1 else ''}: "
                f"«{wish['text']}». Sagen Sie dem Nutzer jetzt in einem Satz, dass Sie das noch "
                "nicht können und es auf seiner Wunschliste steht. "
                "Die Liste sieht er im Fenster unter Einstellungen, Experimente."
            )
        setting = SETTINGS_BY_ID.get(name.strip()) or next(
            (
                x
                for x in settings_catalog.SETTINGS
                if name.strip().lower() in (x.key.lower(), x.name[0].lower(), x.name[1].lower())
            ),
            None,
        )
        if setting is None or not can_set(setting):
            raise ValueError(
                f"Die Kennung '{name[:40]}' gibt es hier nicht. Es gibt: "
                + ", ".join(x.id for x in settings_catalog.SETTINGS if can_set(x))
            )
        old = current_value(setting, morph.config.values)
        try:
            value = interpret(setting, neu, old)
        except InvalidValueError as error:
            raise ValueError(
                f"{error} Möglich ist: {_possible_values(setting)}. Jetzt gilt: "
                f"{value_text(setting, old)}."
            ) from None
        if value == old:
            return (
                f"«{setting.name[0]}» steht schon auf {value_text(setting, old)}. Sagen Sie "
                f"es "
                f"dem Nutzer, oder suchen Sie, was er sonst meint."
            )
        # "Ja, mach mal" as the answer to "Soll ich es einschalten?": the task from before follows
        if (
            (experiments := getattr(morph, "not_yet_on", None)) is not None
            and experiments.is_waiting_for(setting.id)
            and value is True
        ):
            return str(experiments.from_claude(setting.id, "einschalten"))
        is_english = language_now() == "en"
        self._afterwards(
            lambda with_key: self._change(setting, value),
            "immer" if would_allow_more(setting, old, value) else "einstellung",
            T(
                "umstellen.soll",
                name=setting.name[is_english],
                alt=value_text(setting, old),
                neu=value_text(setting, value),
            ),
            needs_real_key=needs_real_key(setting.id, value),
        )
        return promise.format(was="stellt es um")

    def _afterwards(
        self, action: Any, level: str, question: str, needs_real_key: bool = False
    ) -> None:
        """needs_real_key: a spoken yes is not enough, only a click.

        Runs after the task (_change_after_task): at once if the task certainly came from the user,
        otherwise the program asks.
        """
        from ..language.no_modes import FollowUp

        follow_up = FollowUp(question, action, needs_real_key=needs_real_key, question=question)
        follow_up.level = level
        self.d._after_task = [*self.d._after_task, follow_up]

    def _say(self, sentence: str) -> None:
        if sentence:
            self.d.reply(sentence)

    def _change(self, setting: Setting, value: Any) -> None:
        morph, old = self.d, current_value(setting, self.d.config.values)
        self.check(at_once=True)
        try:
            takes_effect = settings_catalog.change(morph, setting.id, value)
        except InvalidValueError as error:
            morph.reply(str(error))
            return
        self.check(at_once=True)
        is_english = language_now() == "en"
        morph.log.write("claude_umgestellt", was="wert", wert=setting.id, weg=morph.way)
        morph.reply(
            T(
                "umstellen.gesetzt",
                name=setting.name[is_english],
                neu=value_text(setting, current_value(setting, morph.config.values)),
                alt=value_text(setting, old),
            )
            + (" " + T("umstellen.neustart") if takes_effect == settings_catalog.RESTART else "")
        )

    def overview(self) -> str:
        """Everything that can be changed, with its current value."""
        values = self.d.config.values
        lines = [
            f"{setting.id}: {setting.name[0]}, jetzt "
            f"{value_text(setting, current_value(setting, values))} ({_possible_values(setting)})"
            for setting in settings_catalog.SETTINGS
            if can_set(setting)
        ]
        habits = self.d.habits.entries
        return (
            "Was sich mit was = wert umstellen lässt, name ist die Kennung vor dem Doppelpunkt:\n"
            + "\n".join(lines)
            + ("\nGewohnheiten: " + "; ".join(habits) if habits else "")
            + (
                "\nSeine Wunschliste (nur Notizen, kein Auftrag): "
                + "; ".join(wish["text"] for wish in self.wishes.entries)
                if self.wishes.entries
                else ""
            )
        )

    # -- for the app window -----------------------------------------------------------------------
    def for_app(self) -> list[dict]:
        return [
            {"text": entry["text"], "seit": entry["seit"], "mal": entry["mal"]}
            for entry in reversed(self.wishes.entries)
        ]
