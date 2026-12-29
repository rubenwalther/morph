"""Documents without having to switch anything on: "Was steht in meinen Numerik-Unterlagen zur
QR-Zerlegung?"

Which folders the user has confirmed before, and what they call them (unterlagen.json in the data
folder, only on this PC). The first time Morph asks "Meinen Sie den Ordner Numerik?" and needs the
key for the yes, because afterwards it reads the files and gives parts of them to Claude. From then
on the sentence is enough. "Vergiss den Ordner Numerik" takes it back.

It stays open for the follow-up questions and lets go by itself: whether a sentence still belongs to
the subject is decided by the sentence (intents.asks_on) and the words that occur in the documents.
A task in between ("Schreib Tim, ich komme später") gets nothing of it. Whoever says "Ordner-Modus"
gets it as always: then the folder counts until it is switched off. documents.py can read and
search.
"""

from __future__ import annotations

import contextlib
import difflib
import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..brain.effort import kind_of
from ..common.configuration import write_atomically
from ..content.documents import _terms, _words
from ..language.intents import asks_on, study_request

MAX_FOLDERS = 40
LET_GO_AFTER_S = 1200.0  # this long after the last question about it Morph lets go of it
STILL_KNOWS_S = 7200.0  # Claude still knows for this long afterwards that it had been loaded
MAX_OTHER_TASKS = 3  # and after this many tasks in a row that were about something else
FREQUENT = 0.4  # a word that is on this many of the pages says nothing about what it is about
QUESTION_WORDS = frozenset(
    _terms(
        "steht stehen unterlagen unterlage skript script folien sagen sagt erklär erkläre zeig "
        "frag such suche find lern lerne gibt heisst bedeutet genau beispiel nochmal nochmals "
        "macht machen tut geht funktioniert braucht brauche kommt eigentlich "
        "what say says documents notes slides find look tell show learn does do mean example "
        "again work works need"
    )
)


def fits(name: str, path: Path) -> bool:
    """Does this folder have the name the user says?

    "Analysis zwei" is "Analysis II". A mere similarity does not count: otherwise Morph would ask
    about some folder during an ordinary task.
    """
    wanted, present, parent = _words(name), _words(path.name), _words(path.parent.name)
    if not wanted or not present:
        return False
    return (
        all(word in present + parent for word in wanted)
        and any(word in present for word in wanted)
        or difflib.SequenceMatcher(None, "".join(wanted), "".join(present)).ratio() >= 0.82
    )


class KnownFolders:
    def __init__(
        self,
        path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], float] = time.time,
    ) -> None:
        self.path, self.clock, self.now = path, clock, now
        # for everything below; never while asking the disk: a disconnected network drive does not
        # answer for up to a minute on Windows
        self._lock = threading.RLock()
        self._asked: set[str] = set()  # a thread is still asking for these paths (is_reachable)
        self.entries: list[dict] = []  # {"pfad", "namen": [...], "zuletzt"}
        self._load()
        # does the open folder only count as long as it is about it? False: the user switched it on
        # explicitly
        self.by_itself = False
        # Claude loaded it, in whatever words the user wanted it: it goes along with every question,
        # but only as long as it is needed
        self.for_a_while = False
        self._put_away = ("", -1e9)
        self._used_at, self._other_tasks = 0.0, 0
        self.question = ""  # the last question about it: "Und warum?" goes on searching with it

    # -- what it knows already --------------------------------------------------------------------
    def remember(self, name: str, path: Path) -> None:
        """The user has confirmed this folder."""
        normalized, path_text = " ".join(_words(name)), str(path)
        with self._lock:
            entry = next((other for other in self.entries if other["pfad"] == path_text), None)
            if entry is None:
                entry = {"pfad": path_text, "namen": [], "zuletzt": 0.0}
                self.entries = [*self.entries, entry][-MAX_FOLDERS:]
            for other in self.entries:  # from now on the same name means this one
                other["namen"] = [x for x in other["namen"] if x != normalized or other is entry]
            entry["namen"], entry["zuletzt"] = (
                list(dict.fromkeys([*entry["namen"], *([normalized] if normalized else [])]))[-8:],
                self.now(),
            )
            self._save()

    def known(self, name: str) -> Path | None:
        """The confirmed folder the user calls this; None if none or several match.

        Only what is remembered: is_reachable() says whether it still exists.
        """
        wanted = _words(name)
        if not wanted:
            return None
        with self._lock:
            exact = [
                entry
                for entry in self.entries
                if " ".join(wanted) in entry["namen"] or _words(Path(entry["pfad"]).name) == wanted
            ]
            matches = exact or [
                entry
                for entry in self.entries
                if set(wanted) <= set(_words(Path(entry["pfad"]).name))
                or any(set(wanted) <= set(known_name.split()) for known_name in entry["namen"])
            ]
            paths = list(dict.fromkeys(entry["pfad"] for entry in matches))
        return Path(paths[0]) if len(paths) == 1 else None

    def is_reachable(self, path: Path, deadline_s: float = 1.0) -> bool | None:
        """Does the folder exist right now?

        None: the drive does not answer. It asks in a thread of its own, and for a path that still
        hangs not a second time.
        """
        path_text, answers, has_answered = str(path), [], threading.Event()
        with self._lock:
            if path_text in self._asked:
                return None
            self._asked.add(path_text)

        def ask() -> None:
            try:
                answers.append(path.is_dir())
            except OSError:
                answers.append(False)
            with self._lock:
                self._asked.discard(path_text)
            has_answered.set()

        threading.Thread(target=ask, daemon=True, name="unterlagen").start()
        return answers[0] if has_answered.wait(deadline_s) else None

    def has_vanished(self, path: Path) -> None:
        """The folder certainly no longer exists: its name means nothing any more, and the next time
        Morph asks again.
        """
        with self._lock:
            self.entries = [entry for entry in self.entries if entry["pfad"] != str(path)]
            self._save()

    def knows_folder(self, path: Path) -> bool:
        with self._lock:
            return any(entry["pfad"] == str(path) for entry in self.entries)

    def names(self, longest: int = 3) -> list[str]:
        """The ones used last, by the names of the folders."""
        with self._lock:
            return [
                Path(entry["pfad"]).name
                for entry in sorted(self.entries, key=lambda entry: -entry["zuletzt"])[:longest]
            ]

    def from_title(self, title: str) -> Path | None:
        """Is something open in front that is named after one of these folders ("Analysis II
        Skript.pdf")?
        """
        title_words = set(_words(title))
        with self._lock:
            matches = {
                entry["pfad"]
                for entry in self.entries
                if (folder_words := set(_words(Path(entry["pfad"]).name)))
                and folder_words <= title_words
            }
        return Path(next(iter(matches))) if len(matches) == 1 else None

    def forget(self, name: str) -> str:
        """Returns the name of the forgotten folder or ""."""
        wanted = set(_words(name))
        with self._lock:
            forgotten = [
                entry
                for entry in self.entries
                if wanted
                and (
                    wanted <= set(_words(Path(entry["pfad"]).name))
                    or any(wanted <= set(known_name.split()) for known_name in entry["namen"])
                )
            ]
            if len(forgotten) != 1:
                return ""
            self.entries, self._put_away = (
                [entry for entry in self.entries if entry is not forgotten[0]],
                ("", -1e9),
            )
            self._save()
            return Path(forgotten[0]["pfad"]).name

    # -- staying and letting go -------------------------------------------------------------------
    def used(self, question: str = "") -> None:
        with self._lock:
            self._used_at, self._other_tasks = self.clock(), 0
            self.question = question or self.question

    def belongs(self, text: str, folder: Any) -> bool:
        """Is this sentence still about the subject of the open folder?

        Only a lookup in the words that were read already, so it is immediate.
        """
        if study_request(text) is not None:
            return True
        if kind_of(text) == "leicht" or not (how := asks_on(text)):
            return False
        words = [term for term in dict.fromkeys(_terms(text)) if term not in QUESTION_WORDS]
        if not words:
            return how == "anschluss"
        pages_read, frequency = folder.occurrences(words)
        pages = max(pages_read, 1)
        present = [word for word, count in frequency.items() if count]
        # also "Was ist eine Matrix?", although the word is on every page
        if len(present) == len(words):
            return True
        return len(present) > len(words) / 2 and any(
            count <= max(FREQUENT * pages, 3) for word, count in frequency.items() if count
        )

    def lets_go(self, text: str, gehoert_dazu: bool) -> bool:
        """After every sentence: should Morph let go of the folder now?

        A simple action in between does not count.
        """
        with self._lock:
            if gehoert_dazu:
                self.used()
                return False
            if not self.by_itself:
                return self.has_expired()
            self._other_tasks += kind_of(text) != "leicht"
            return self._other_tasks >= MAX_OTHER_TASKS or self.has_expired()

    def has_expired(self) -> bool:
        with self._lock:
            return (
                self.by_itself or self.for_a_while
            ) and self.clock() - self._used_at > LET_GO_AFTER_S

    def put_away(self, name: str) -> None:
        """It lets go of it.

        If Claude had loaded it, it still knows for a while that it existed: then any question about
        it is enough, in whatever words, and Claude gets it back.
        """
        with self._lock:
            self._put_away = (name, self.clock()) if self.for_a_while else ("", -1e9)
            self.by_itself = self.for_a_while = False

    def put_away_text(self) -> str:
        with self._lock:
            name, at = self._put_away
        return (
            f"Vorhin war sein Ordner '{name}' geladen, jetzt ist er weggelegt. Will er etwas "
            f"daraus, laden Sie ihn wieder (`ordner`, tu: laden); sonst lassen Sie es weg."
            if name and self.clock() - at < STILL_KNOWS_S
            else ""
        )

    # -- file -------------------------------------------------------------------------------------
    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8")) if self.path else []
        except (OSError, ValueError):  # missing or broken: it simply asks again
            raw = []
        for entry in raw if isinstance(raw, list) else []:
            if (
                isinstance(entry, dict)
                and isinstance(entry.get("pfad"), str)
                and isinstance(entry.get("namen"), list)
            ):
                self.entries.append(
                    {
                        "pfad": entry["pfad"],
                        "namen": [str(known_name) for known_name in entry["namen"]][:8],
                        "zuletzt": float(entry["zuletzt"])
                        if isinstance(entry.get("zuletzt"), (int, float))
                        else 0.0,
                    }
                )
        self.entries = self.entries[-MAX_FOLDERS:]

    def _save(self) -> None:
        if self.path is None:
            return
        with contextlib.suppress(OSError):  # it still applies until Morph is closed
            write_atomically(self.path, json.dumps(self.entries, ensure_ascii=False, indent=1))
