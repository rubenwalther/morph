"""Does the recognition hear German or English right now? Without computing the expensive encoding a
second time.

Whisper is always told what it hears. If it is told German and somebody speaks English, it silently
writes the sentence down in German. Letting it decide on its own (language=None) does not work
either: a Swiss accent then easily becomes Dutch, and faster-whisper computes the encoding twice for
it, probably most of the time of a short sentence. That is why it is done like this: with
multilingual=True, faster-whisper asks the model for the language in the middle of recognising, on
the encoding it already has anyway. This one question goes through a wrapper, and the wrapper knows
only two answers: the set language or, if the model is very sure, the other one. Technical terms,
names and an accent are not enough for that.

Only on the graphics card and only from two seconds of sound on ("Open Spotify" stays as it is). If
faster-whisper does not know the switch, something goes wrong or the question costs too much, it
switches itself off, and everything is as before. Modelled on version 1.2.1 of faster-whisper. To
measure it on the PC: uv run morph pruefen erkennung, and the lines "hoersprache" in the log.
"""

from __future__ import annotations

import copy
import time
from collections.abc import Callable
from typing import Any

# so much sound it needs: anything shorter is too uncertain, and short sentences are not to change
# anyway
FROM_S = 2.0
# the other language at least this likely, the set one at most this
OTHER_AT_LEAST, SET_AT_MOST = 0.85, 0.10
# if the question takes longer three times in a row, it is not worth it
EXPENSIVE_S, EXPENSIVE_TIMES = 0.06, 3
# so many measurements after the start are in the log, afterwards only what stands out
FIRST_ONES = 10


class _Model:
    """The model of faster-whisper, unchanged except for the answer to "Which language is this?"."""

    def __init__(self, real: Any, choose: Callable[[Any, Any], str]) -> None:
        self._real, self._choose = real, choose

    def __getattr__(self, name: str) -> Any:
        return getattr(self._real, name)

    def detect_language(self, encoded: Any) -> list:
        return [[(f"<|{self._choose(self._real, encoded)}|>", 1.0)]]


class SpokenLanguage:
    def __init__(
        self,
        report: Callable[..., object] = lambda kind, **fields: None,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.report, self.clock = report, clock
        self.is_on = True
        self.last: dict[str, Any] | None = None  # the last measurement (wahl, de, en, s)
        self._expensive = self._asked = 0
        self._set_language = "de"
        self._choice: str | None = None

    def transcribe(self, model: Any, sound: Any, language: str, prompt: str) -> str:
        """Like hearing.transcribe, only that a sentence clearly in the other language is written in
        its own language.
        """
        from .hearing import RATE, memory_is_full, transcribe

        if not self.is_on or len(sound) < FROM_S * RATE or getattr(model, "model", None) is None:
            return transcribe(model, sound, language, prompt)
        self._set_language, self._choice, self.last = language, None, None
        try:
            # exchanged only in the copy (the same weights): the model itself stays as it is,
            # whatever goes wrong
            wrapper = copy.copy(model)
            wrapper.model = _Model(model.model, self._choose)
            return transcribe(wrapper, sound, language, prompt, multilingual=True)
        except Exception as error:
            if memory_is_full(error):  # the ear handles that itself
                raise
            self._switch_off(f"{type(error).__name__}: {error}"[:200])
        return transcribe(model, sound, language, prompt)

    def _choose(self, real: Any, encoded: Any) -> str:
        # a long sentence has several windows of 30 s: it does not change within them
        if self._choice is not None:
            return self._choice
        start = self.clock()
        probability = {
            token[2:-2]: float(share) for token, share in real.detect_language(encoded)[0]
        }
        seconds, other = self.clock() - start, "en" if self._set_language == "de" else "de"
        here, there = probability.get(self._set_language, 0.0), probability.get(other, 0.0)
        self._choice = (
            other if there >= OTHER_AT_LEAST and here <= SET_AT_MOST else self._set_language
        )
        self.last = {
            "wahl": self._choice,
            "de": round(probability.get("de", 0.0), 2),
            "en": round(probability.get("en", 0.0), 2),
            "s": round(seconds, 3),
        }
        self._asked += 1
        if self._asked <= FIRST_ONES or self._choice != self._set_language or here < 0.5:
            self.report("hoersprache", **self.last)
        self._expensive = self._expensive + 1 if seconds > EXPENSIVE_S else 0
        if self._expensive >= EXPENSIVE_TIMES:
            self._switch_off(f"dauert {seconds:.3f} s")
        return self._choice

    def _switch_off(self, reason: str) -> None:
        self.is_on = False
        self.report("hoersprache_aus", grund=reason)
