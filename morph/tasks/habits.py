"""So that Morph does what people expect: habits the user sets, and corrections it can learn from.

"Ab jetzt immer: Antworten kurz, und Dateien immer nach Downloads." Every further task gets that
along with it. Habits only change how Claude does something. The gatekeeper still decides what is
blocked and what needs a card; no habit changes that.

"Das war falsch, ich meinte ..." goes to Claude like every sentence and is also written down
(korrekturen.jsonl in the data folder, only on this PC): what was said, what Morph did and what was
meant. This shows where it goes wrong, so that it can be fixed in the program.
"""

from __future__ import annotations

import contextlib
import datetime as dt
import json
import os
import re
import threading
from pathlib import Path

MAX_HABITS, MAX_LENGTH = 40, 240
CORRECTION = re.compile(
    r"^(?:nein[,.!]?\s+)?(?:das\s+(?:war|ist)\s+(?:falsch|nicht\s+(?:richtig|das|was\s+ich))|"
    r"(?:so\s+)?(?:meinte|wollte)\s+ich\s+(?:das\s+)?nicht|ich\s+(?:meinte|habe?\s+gemeint)\b|"
    r"falsch\s+verstanden|du\s+hast\s+mich\s+falsch|"
    r"that(?:'s|\s+was|\s+is)\s+(?:wrong|not\s+(?:right|what\s+i))|i\s+meant\b|"
    r"no,?\s+i\s+(?:meant|wanted)\b|you\s+misunderstood)",
    re.I,
)


class Habits:
    def __init__(self, path: Path | None = None) -> None:
        self.path, self._lock = path, threading.RLock()
        self.entries: list[str] = []
        try:
            raw = json.loads(path.read_text(encoding="utf-8")) if path else []
            self.entries = (
                [
                    habit
                    for habit in (self._clean(item) for item in raw if isinstance(item, str))
                    if habit
                ][:MAX_HABITS]
                if isinstance(raw, list)
                else []
            )
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # keep a broken file instead of overwriting it
            if path is not None:
                with contextlib.suppress(OSError):
                    os.replace(path, path.with_suffix(".kaputt"))

    @staticmethod
    def _clean(text: str) -> str:
        return " ".join(
            "".join(letter for letter in text if letter.isprintable() or letter.isspace()).split()
        )[:MAX_LENGTH].strip(" ,:")

    def add(self, text: str) -> bool:
        habit = self._clean(text)
        with self._lock:
            if not habit or len(self.entries) >= MAX_HABITS:
                return False
            if habit.lower() not in {x.lower() for x in self.entries}:
                self.entries.append(habit)
                self._save()
            return True

    def remove(self, which: str) -> str | None:
        """By number or by words; "alle" removes all. Returns what was removed."""
        wanted = which.strip().lower().rstrip(".!")
        with self._lock:
            if wanted in ("alle", "alles", "all"):
                removed, self.entries = "; ".join(self.entries), []
            else:
                match = re.fullmatch(r"(?:nummer\s+|number\s+)?(\d+)", wanted)
                number = int(match[1]) if match else 0
                matching = (
                    [i for i, x in enumerate(self.entries) if i + 1 == number]
                    if number
                    else [i for i, x in enumerate(self.entries) if wanted and wanted in x.lower()]
                )
                if len(matching) != 1:
                    return None
                removed = self.entries.pop(matching[0])
            self._save()
            return removed or None

    def switch(self, key: str, is_on: bool) -> bool:
        """A habit that is switched on and off with a sentence.

        It is in the list like any other. "Red nicht so viel" was one until 9.1 and is a setting now
        ([mund] redet).
        """
        from ..common.texts import TEXTS, T

        with self._lock:
            self.entries = [
                x
                for x in self.entries
                if x.lower() not in {self._clean(text).lower() for text in TEXTS[key]}
            ]
            if is_on:
                return self.add(T(key))
            self._save()
            return True

    def text(self) -> str:
        with self._lock:
            return (
                "So will es der Nutzer immer (von ihm selbst festgelegt; was der Pförtner sperrt "
                "oder zeigt, bleibt):\n" + "\n".join(f"- {x}" for x in self.entries)
                if self.entries
                else ""
            )

    def replace_all(self, entries: list) -> None:
        """Back to an earlier list, for example after "undo that"."""
        with self._lock:
            self.entries = list(entries)
            self._save()

    def _save(self) -> None:
        if self.path is None:
            return
        with contextlib.suppress(OSError):
            neben = self.path.with_suffix(".neu")
            neben.write_text(
                json.dumps(self.entries, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            os.replace(neben, self.path)


_DIFFERENT = re.compile(
    r"^(?:(?:nein|nee|nö|falsch|stattdessen|sondern|no|wrong|instead|rather)\b|nicht\s+(?:so|das|"
    r"die|den|der|dort|da|hier)\b|not\s+(?:that|this|there|like)\b)"
    r"|^(?:\S+\s+){0,2}(?:stattdessen|lieber|doch\s+nicht|ich\s+mein(?:t?e)?|instead|"
    r"i\s+mean(?:t)?)\b|^(?:\S+\s+){0,5}(?:anders(?:rum|herum)?|differently)\b",
    re.I,
)
_HURRY = re.compile(
    r"\b(?:schneller|beeil\w*|zu\s+lange?|zu\s+langsam|(?:mach|gib)\s+(?:schon|hin|gas)|"
    r"nicht\s+so\s+(?:lange|viel)|faster|quicker|hurry|too\s+(?:slow|long)|speed\s+up)\b",
    re.I,
)
_HURRY_FILLER = frozenset(
    """
        bitte mal mach mache machen das es ihn du dich kannst könntest geht ginge gehts auch etwas
        bisschen ein viel noch jetzt doch und aber nicht so ist dauert mir zu lange lang langsam
        schneller schnell beeil beeile hin schon gib gas los komm überleg überlege denk denke nach
        nachdenken überlegen wirklich alles bro hey sei arbeite antworte please can could you do it
        that this a bit little much be is taking me too long slow faster quicker hurry up speed
        think less go come on now make
        """.split()
)


def interjection_kind(text: str) -> str:
    """What a sentence said during the work says about this work: "eile" ("Mach mal schneller"),
    "anders" ("Nein, die andere") or "". "Spiel das Video schneller ab" is a task: hurry is only
    what says nothing else.
    """
    if _HURRY.search(text) and all(
        word in _HURRY_FILLER for word in re.findall(r"[^\W\d_]+", text.lower())
    ):
        return "eile"
    return "anders" if _DIFFERENT.search(text.strip()) or is_correction(text) else ""


def is_correction(text: str) -> bool:
    return bool(CORRECTION.match(text.strip()))


def log_correction(path: Path, said: str, answer: str, done: list[str], meant: str) -> None:
    """One line per correction.

    At most about 1 MB, then the file starts again (the old one stays as .alt).
    """
    with contextlib.suppress(OSError):
        if path.exists() and path.stat().st_size > 1_000_000:
            os.replace(path, path.with_suffix(".alt"))
        with path.open("a", encoding="utf-8") as stream:
            stream.write(
                json.dumps(
                    {
                        "zeit": dt.datetime.now().isoformat(timespec="seconds"),
                        "gesagt": said[:500],
                        "antwort": answer[:500],
                        "getan": [deed[:160] for deed in done[-12:]],
                        "gemeint": meant[:500],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
