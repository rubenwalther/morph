"""The user said the name, and nothing followed: then the log says why ("ruf_ohne_folge"), in one
keyword and never with a word of what was said.

Reasons: nur_der_name (no sentence came afterwards), verhoert (with more sound it was not the name
after all), kein_satz (the recording became nothing), ohne_zeichen (the sentence arrived, and nobody
saw or heard anything of it), otherwise the reason with which the main program passed over it.
Whether something followed, the main program says itself (something_follows): it shows or says
something, a task begins, a command takes effect, it stops. In doubt nothing is written: the line is
to show a gap, not to claim one. "Call" here always means that the user says the name, never a phone
call.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

clock = time.monotonic
AWAKE_S = 9.0  # after the mere name Morph listens for eight seconds
LOST_S = 15.0  # this long after the name and without a running recording no sentence comes any more
# what Morph heard and prepared: not a consequence yet
ONLY_HEARD = frozenset(
    {
        "satz",
        "ignoriert",
        "name_gehoert",
        "verhoert_name",
        "ueberhoert",
        "hoersprache",
        "hoersprache_aus",
        "erkennung_spaet",
        "erkennung_langsam",
        "wie_taste",
        "vorab_bild",
        "vorab_bild_aus",
        "vorgewaermt",
        "vorwaermen_weg",
        "hingehoert",
        "frueh_gilt",
        "frueh_nicht",
    }
)
# Morph does these already in the middle of the sentence
DONE_MID_SENTENCE = frozenset({"notstopp", "notstopp_frueh", "frueh"})


def watch_of(morph: Any) -> NameWatch:
    own = morph.__dict__
    watch: NameWatch = own.get("_call_watch") or own.setdefault("_call_watch", NameWatch(morph))
    return watch


def show(morph: Any, text: str) -> None:
    """A short bubble as the answer to the user's sentence, only to be seen: it is a consequence
    too.
    """
    watch_of(morph).something_follows()
    morph.stage.send({"art": "sage", "text": text})


class NameWatch:
    def __init__(self, morph: Any) -> None:
        self.morph, self._lock = morph, threading.RLock()
        # (recording, when, last line before it): the name was said, the sentence is not there yet
        self._open_call: tuple | None = None
        # until when Morph waits for the sentence after the mere name
        self._awake_until: float | None = None
        self._thread: int | None = None
        self._followed = False

    def _since(self, last_line: dict | None) -> list[dict]:
        """What was added to the log since this line."""
        new_lines = []
        for line in reversed(self.morph.log.lines):
            if line is last_line:
                break
            new_lines.append(line)
        return new_lines[::-1]

    def _last_line(self) -> dict | None:
        return next(iter(self.morph.log.lines[-1:]), None)

    def _report(self, reason: str) -> None:
        self.morph.log.write("ruf_ohne_folge", grund=reason)

    def name_heard(self, number: int | None) -> None:
        """Heard in the middle of the sentence (Morph.called)."""
        with self._lock:
            if self._open_call is None or self._open_call[0] != number:
                self._open_call = number, clock(), self._last_line()

    def something_follows(self) -> None:
        """Morph does or shows something.

        Only what this sentence triggers counts, not what is running beside it.
        """
        if self._thread == threading.get_ident():
            self._followed = True

    @contextmanager
    def sentence(self, text: str, number: int | None) -> Iterator[None]:
        """Wraps the handing on of a sentence."""
        from ..language.understanding import without_wake_word

        rest = without_wake_word(text, self.morph.config["ohr"]["weckwoerter"])
        with self._lock:
            open_call, awake_until, self._open_call, self._awake_until = (
                self._open_call,
                self._awake_until,
                None,
                None,
            )
        mid_sentence = open_call is not None and number is not None and open_call[0] == number
        meant = (
            rest is not None or mid_sentence or awake_until is not None and clock() <= awake_until
        )
        # a card or a conversation takes it
        elsewhere = getattr(getattr(self.morph, "approval_card", None), "open", False) or getattr(
            getattr(getattr(self.morph, "tools", None), "conversation", None), "is_running", False
        )
        line_before, outer = self._last_line(), (self._thread, self._followed)
        self._thread, self._followed = threading.get_ident(), False
        try:
            yield
        finally:
            followed = self._followed
            self._thread, self._followed = outer
            if meant and not followed:
                new_lines = self._since(line_before)
                # that the name was misheard, the ear mostly notices while the sentence is still
                # running
                since_name = {
                    line["ereignis"]
                    for line in (
                        self._since(open_call[2]) if open_call and mid_sentence else new_lines
                    )
                }
                if not any(line["ereignis"] not in ONLY_HEARD for line in new_lines) and not (
                    mid_sentence and since_name & DONE_MID_SENTENCE
                ):
                    self._write_why(rest, new_lines, "verhoert_name" in since_name, elsewhere)

    def _write_why(
        self, rest: str | None, new_lines: list[dict], misheard_name: bool, elsewhere: bool
    ) -> None:
        if reason := next(
            (line.get("grund") for line in reversed(new_lines) if line["ereignis"] == "ignoriert"),
            None,
        ):
            self._report(reason)
        elif misheard_name and rest is None:
            self._report("verhoert")
        elif rest == "":
            self._awake_until = clock() + AWAKE_S
        elif not elsewhere:
            self._report("ohne_zeichen")

    def no_sentence(self, number: int | None) -> None:
        """From the ear: this recording becomes nothing."""
        with self._lock:
            open_call, self._open_call = (
                self._open_call,
                None
                if self._open_call is not None and self._open_call[0] == number
                else self._open_call,
            )
        if (
            open_call is not None
            and open_call[0] == number
            and not any(line["ereignis"] in DONE_MID_SENTENCE for line in self._since(open_call[2]))
        ):
            self._report("kein_satz")

    def tick(self) -> None:
        """From the key loop: did nothing come any more after the name?"""
        if self._awake_until is None and self._open_call is None:
            return
        ear, now = self.morph.ear, clock()
        if (
            self._awake_until is not None
            and now > self._awake_until
            and not (ear is not None and ear.talking())
        ):
            with self._lock:
                was_awake, self._awake_until = self._awake_until, None
            if was_awake is not None:
                self._report("nur_der_name")
        if (
            (open_call := self._open_call) is not None
            and now - open_call[1] > LOST_S
            and not (ear is not None and ear.is_recording(open_call[0]))
        ):
            self.no_sentence(open_call[0])
