"""What Morph is doing right now, in a single place. Whoever does something reports its step here,
and whoever wants to know asks here.

Below the figure there is always just one line, small and pale, at most 40 characters (message
"stand" to the stage):
- plan(): the steps of a longer task ("2 von 5: Preise vergleichen"). They come first.
- does(): otherwise what it is doing ("öffnet Spotify"). What it types is never shown.
- thought(): what Claude wrote next to an action ("Der Ordner ist verdeckt"), as much of it as fits.
  It is never said aloud (sentence_stream.py).
- thinks(): between two actions, and only if it thinks harder than usual: then nobody wonders why it
  takes time. sentence() is the immediate answer to "Was machst du gerade?", without Claude and
  without interrupting the work. deeds.py remembers what Morph has done, not this module. step() is
  the step of a sequence (sequence.py), for this answer. Then there is the message "denkt": is
  Claude thinking, or is it doing, showing or explaining something? The figure only does a
  somersault now and then while it is thinking.
- was_announced: Morph has already said in this task that it takes time. Then every other hint about
  it stays silent.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from typing import Any

from .texts import T

WHAT_MAX, LINE_MAX, TASK_MAX = 60, 40, 80  # spoken; below the figure; how much of the task it names
# tool -> key "activity.does.<...>"; what is missing here does not change the line
_DOES = {
    **{
        n: n
        for n in (
            "oeffne",
            "fenster",
            "ordne",
            "type",
            "scroll",
            "zeichne",
            "erklaere",
            "merkzettel",
            "befehl",
            "schwarm",
            "gespraech",
            "dateien",
            "anruf",
            "nachlesen",
            "papier",
            "reflex",
        )
    },
    "webseite": "oeffne",
    "key": "type",
    "hold_key": "type",
    "text_aendern": "type",
    **dict.fromkeys(
        (
            "left_click",
            "right_click",
            "middle_click",
            "double_click",
            "triple_click",
            "klick_element",
        ),
        "klick",
    ),
    "left_click_drag": "zieht",
    "bild_einfuegen": "bild",
    "ausschnitt": "bild",
    **dict.fromkeys(("screenshot", "zoom", "elemente", "bildschirm", "markierung"), "sieht"),
    **dict.fromkeys(("ordner", "anleitung"), "liest"),
    **dict.fromkeys(("wait", "warte_bis"), "wartet"),
}


def duration_text(seconds: float) -> str:
    whole_seconds = max(round(seconds), 1)
    return (
        T("abo.sekunden", n=whole_seconds)
        if whole_seconds < 90
        else T("abo.minuten", n=round(whole_seconds / 60))
    )


class Activity:
    def __init__(
        self, send: Any = lambda befehl: None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.send, self.clock = send, clock
        # reports come from the task, the tool service and the helpers
        self._lock = threading.Lock()
        self._shown, self._is_thinking = "", False
        # from the main program: does it think harder than usual for this task?
        self.is_thorough = lambda: False
        self.last_deed = lambda: ""  # from the tools: what it last did in this task, in words
        self._clear()

    def _clear(self) -> None:
        self._task, self._doing, self._thought = "", "", ""
        self._plan, self._step, self.was_announced, self.since = (
            ("", 0, 0),
            ("", 0, 0),
            False,
            self.clock(),
        )

    def begin(self, task: str = "") -> None:
        """A new task, in the user's words."""
        with self._lock:
            self._clear()
            self._task = " ".join(task.split()).strip(' .!?«»"')
            self._show()
        self._head(bool(self._task))

    def finish(self) -> None:
        self.begin()

    def does(self, tool_name: str, thing: str = "") -> None:
        """At every action, before it happens.

        thing: with what, as Claude calls it; never what it types.
        """
        self._head(False)
        if tool_name not in _DOES:
            return
        with self._lock:
            self._doing = self.describe(tool_name, thing)
            self._show()

    def place(self, text: str) -> None:
        """Which folder it is in ("Downloads, 48 Dateien"). Stays until it does something else."""
        with self._lock:
            self._doing = " ".join(text.split())
            self._show()

    def thought(self, text: str) -> None:
        """The first sentence or part of one that fits into the line; if none fits, what it is doing
        stays. Applies until it is Claude's turn again.
        """
        sentence = " ".join(re.split(r"(?<=[.!?:])\s", text.strip())[0].split()).rstrip(" .:")
        parts = sentence.split(", ")
        short = next(
            (
                candidate
                for count in range(len(parts), 0, -1)
                if len(candidate := ", ".join(parts[:count])) <= LINE_MAX
            ),
            "",
        )
        with self._lock:
            self._thought = short if len(short.split()) > 1 else ""
            self._show()

    @staticmethod
    def describe(tool_name: str, thing: str = "") -> str:
        kind, thing = _DOES.get(tool_name, ""), " ".join(str(thing).split())
        if tool_name == "webseite":  # only the site, never the whole address
            thing = re.sub(r"^https?://(?:www\.)?|[/?#].*$", "", thing)
        if not kind or not thing and kind in ("oeffne", "fenster"):
            return ""
        return T(
            f"gerade.tut.{kind}.ohne"
            if kind in ("klick", "nachlesen", "papier") and not thing
            else f"gerade.tut.{kind}",
            ding=thing,
        )

    def thinks(self) -> None:
        """It is Claude's turn again."""
        self._head(True)
        with self._lock:
            previous, self._thought = self._thought, ""
            if self.is_thorough():
                self._doing = T("gerade.tut.gruendlich")
            elif not previous:
                return
            self._show()

    def plan(self, open_steps: Any, done: Any = (), waiting: Any = ()) -> None:
        """The steps of a longer task; the first open one is the one it is working on.

        What waits for the user counts too, otherwise the number would shrink.
        """
        with self._lock:
            open_steps, finished = list(open_steps), len(done) + len(waiting)
            self._plan = (
                (
                    " ".join(str(open_steps[0]).split()).rstrip(".")[:WHAT_MAX],
                    finished + 1,
                    finished + len(open_steps),
                )
                if open_steps
                else ("", 0, 0)
            )
            self._show()

    def step(self, what: str = "", number: int = 0, total: int = 0) -> None:
        self._step = (" ".join(what.split())[:WHAT_MAX], number, total)

    def line(self) -> str:
        what, number, total = self._plan
        line = (
            T("gerade.zeile", nr=number, von=total, was=what)
            if what and total > 1
            else what or self._thought or self._doing
        )
        return line if len(line) <= LINE_MAX else line[: LINE_MAX - 1].rstrip() + "…"

    def sentence(self) -> str:
        """ "" means: there is nothing more precise to say than "Ich arbeite noch daran"."""
        (what, number, total), duration = self._plan, duration_text(self.clock() - self.since)
        if what:
            return T(
                "gerade.schritt" if total > 1 else "gerade.eins",
                nr=number,
                von=total,
                was=what,
                zeit=duration,
            )
        what, number, total = self._step
        if what:
            return T("gerade.handgriff", nr=number, von=total, was=what, zeit=duration)
        if not self._task:
            return ""
        short = (
            self._task
            if len(self._task) <= TASK_MAX
            else self._task[:TASK_MAX].rsplit(" ", 1)[0] + " …"
        )
        deed = str(self.last_deed() or "").rstrip(".")
        return T("gerade.auftrag", auftrag=short, zeit=duration) + (
            " " + T("gerade.zuletzt", tat=deed) if deed else ""
        )

    def _head(self, is_on: bool) -> None:
        if is_on != self._is_thinking:
            self._is_thinking = is_on
            self.send({"art": "denkt", "an": is_on})

    def _show(self) -> None:
        if (text := self.line()) != self._shown:
            self._shown = text
            self.send({"art": "stand", "text": text})
