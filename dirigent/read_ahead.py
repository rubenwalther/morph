"""Thinking ahead: Claude reads everything while the user is still talking, and then only waits for
the sentence.

As soon as it is certain that a sentence is for Morph (the key and a voice, or the wake word at the
beginning), the prewarmed Claude Code gets its message: image, open windows, history, routines. Only
the task is missing. So it calls nothing but warte_bis with bedingung satz, and this call waits at
the gate in the tool service until the user has finished talking. The finished sentence is its
result.

Why not half the sentence (calculated from 362 spoken tasks in the log, 22.12.): a partial
transcript is recognised 0.45 s after the last word at the earliest, the finished sentence is there
after 0.39 s with the key and after 0.66 s with the wake word (median). Starting with a matching
partial transcript would gain 0.03 s on average with the key and 0.24 s without. Anything earlier is
a different sentence than in the end, and the plan for it would have to be thrown away. Here it only
matters whether a task is coming at all, and Claude never sees a sentence that does not count:
"links, nein, rechts" arrives in one piece, talk from the room never.

What happens before the sentence has no effect anywhere: no tool runs, no word is said or shown (the
lines of Claude Code stay unread in their queue), and the one call at the gate is never carried out
but answered. If something does not fit, the attempt is silently dropped and the task runs as usual
with the second prewarmed Claude Code. Without that second one there is no attempt, and there are
never more than two.

What is only known with the sentence comes with the sentence: the language of the answer, the rights
of the key, and whether the thinking step is enough (subscription_brain._level_suffices).
"""

from __future__ import annotations

import json
import queue
import threading
import time
from collections.abc import Callable
from typing import Any

# a prewarmed Claude Code must be this old to be certainly loaded (measured on the PC: 1.8 to 2.1 s)
READY_S = 2.5
# the sentence is there and Claude is just writing the one call: from its beginning the task waits
# at most this long
PATIENCE_S = 0.6
# an attempt waits this long for a task. If the sentence does not become one (a fixed command), it
# belongs to the next sentence
EXPIRES_S = 60.0
GATE_OPEN_S = 90.0  # a call stays at the gate at most this long
TOOL, CONDITION = "warte_bis", "satz"

REQUEST = (
    "Der Nutzer spricht gerade noch, sein Auftrag kommt gleich. Rufen Sie jetzt sofort und ohne "
    "ein Wort als Einziges mcp__dirigent__warte_bis mit bedingung: satz auf. "
    "Das Ergebnis kommt, sobald er ausgeredet hat, und enthält nach [Zuruf {code}] seinen "
    "Auftrag. Dann arbeiten Sie wie sonst."
)


def error_result(text: str) -> dict:
    return {"content": [{"type": "text", "text": text}], "isError": True}


STOPPED = error_result("Angehalten: Es kommt kein Auftrag. Nicht weitermachen.")


class Gate:
    """The calls of a Claude Code that started before the sentence wait here.

    None of them is ever carried out.
    """

    def __init__(self) -> None:
        self.arrived = threading.Event()  # its call is waiting here
        # it called something other than warte_bis: otherwise it would get the sentence as the
        # result of that call and take it for done
        self.wrong_call = ""
        self.since: float | None = None
        self._opened, self._lock = threading.Event(), threading.Lock()
        self._answer: dict | None = None

    def wait(self, name: str = TOOL, arguments: dict | None = None) -> dict:
        if name != TOOL or (arguments or {}).get("bedingung", CONDITION) != CONDITION:
            self.wrong_call = str(name)[:40]
            self.open(STOPPED)
        self.since = self.since or time.monotonic()
        self.arrived.set()
        self._opened.wait(GATE_OPEN_S)
        self.open(STOPPED)  # only after GATE_OPEN_S: no task takes it any more
        return self._answer or STOPPED

    def open(self, answer: dict) -> bool:
        """Only the first time counts: the emergency stop, the expiry and the finished sentence can
        come at the same time.
        """
        with self._lock:
            if self._answer is not None:
                return False
            self._answer = answer
        self._opened.set()
        return True


class Attempt:
    """A Claude Code that has everything except the task."""

    def __init__(
        self,
        process: Any,
        service: Any,
        clock: Callable[[], float] = time.monotonic,
        step: str | None = None,
    ) -> None:
        self.process, self.service, self.clock = process, service, clock
        self.step = step  # it has read on this thinking step
        self.gate = Gate()
        self.since = clock()
        self.sent_at: float | None = None  # when the message was out
        # what it knows already; with the sentence only comes what has changed since
        self.parts: list[str] = []
        self.image: dict | None = None  # toolbox.early_image
        self.folder_text = (
            ""  # the whole folder if it got it before the sentence (subscription_brain._up_front)
        )
        self.began_at: float | None = None  # since when Claude has been writing
        # this version does not change the thinking step: it reads on another one than we think
        self.step_refused = False
        # its first answer is written to the end; it ended without waiting
        self.is_finished = self.is_dead = False
        # ids of its calls before the sentence: the task does not count them
        self.calls: set[str] = set()

    def read(self, wait_s: float = 0.0) -> None:
        """Fetches what Claude Code has written so far. None of it is shown, said or counted."""
        while True:
            try:
                at, line = (
                    self.process.lines.get(timeout=wait_s)
                    if wait_s > 0
                    else self.process.lines.get_nowait()
                )
            except queue.Empty:
                return
            wait_s = 0.0
            if line is None:
                self.is_dead = True
                return
            self._line(line, at)

    def _line(self, raw: str, at: float) -> None:
        try:
            entry = json.loads(raw)
        except ValueError:
            return
        if not isinstance(entry, dict):
            return
        if entry.get("type") == "result":
            self.is_dead = True  # it answered without waiting: its turn is over
        elif entry.get("type") == "control_response":
            self.step_refused = (
                self.step_refused or (entry.get("response") or {}).get("subtype") == "error"
            )
        elif entry.get("type") == "system" and entry.get("subtype") == "init":
            self.is_dead = self.is_dead or any(
                isinstance(server, dict)
                and server.get("name") == self.service.name
                and server.get("status") == "failed"
                for server in entry.get("mcp_servers") or []
            )
        elif entry.get("type") == "assistant":
            self.began_at = self.began_at or at
            for block in (entry.get("message") or {}).get("content") or []:
                self._call(block)
        elif entry.get("type") == "stream_event" and isinstance(event := entry.get("event"), dict):
            if event.get("type") == "message_start":
                self.began_at = self.began_at or at
            self.is_finished = self.is_finished or event.get("type") == "message_stop"
            if event.get("type") == "content_block_start":
                self._call(event.get("content_block"))

    def _call(self, block: Any) -> None:
        if isinstance(block, dict) and block.get("type") == "tool_use":
            self.calls.add(str(block.get("id")))

    def is_waiting(self) -> bool:
        """Is exactly one call waiting at the gate, and will certainly no other one follow?

        A second one from the same answer would have been planned before the sentence and would run
        unchecked afterwards: then the whole attempt does not count.
        """
        return self.gate.arrived.is_set() and self.is_finished and len(self.calls) == 1

    def times(self, now: float) -> dict:
        """For the log: vor_s, how long before the task Claude had the message; gelesen_s, how long
        it took to reach the gate.
        """
        if self.sent_at is None:
            return {"vor_s": 0.0}
        times = {"vor_s": round(max(now - self.sent_at, 0.0), 2)}
        if self.gate.since is not None:
            times["gelesen_s"] = round(max(self.gate.since - self.sent_at, 0.0), 2)
        return times
