"""The stopwatch at the edge of the screen: from the end of a sentence to the first action."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Any

from ..audio import unanswered_calls
from ..common import texts as textmodul
from ..common.texts import T

if TYPE_CHECKING:
    from ..brain.api_brain import TaskResult


class Stopwatch:
    """Measures and shows how fast Morph reacts."""

    def stopwatch(self, on: bool) -> str:
        """Fixed command "Stopwatch on" / "Stopwatch off".

        At the left edge of the screen: the time from the end of the sentence to the first action,
        below it the last tasks and the median. The number is bis_aktion_s from
        Toolbox.since_sentence_end, the same as in the log. The stage is kept out of screenshots:
        Claude does not see the stopwatch (neither does a screen recording on Windows, though).
        """
        self._stopwatch = (
            {"liste": [], "laeuft": False, "nr": None, "auftrag": False} if on else None
        )
        self.log.write("stoppuhr", an=on)
        if on:
            self._show_stopwatch("bereit")
            return T("uhr.an")
        self.stage.send({"art": "stoppuhr", "an": False})
        return T("uhr.aus")

    def _show_stopwatch(self, state: str, **more: Any) -> None:
        import statistics

        watch = getattr(self, "_stopwatch", None)
        if watch is None:
            return
        watch["laeuft"] = state == "laeuft"
        watch["zuletzt"] = (state, more)  # for new labels after a change of language
        values = [entry["s"] for entry in watch["liste"]]
        median = round(statistics.median(values), 2) if values else None
        self.stage.send(
            {
                "art": "stoppuhr",
                "an": True,
                "zustand": state,
                "liste": watch["liste"][-8:],
                "anzahl": len(values),
                "median": median,
                "titel": T("uhr.titel", textmodul.base_language()),
                "median_text": T(
                    "uhr.median", textmodul.base_language(), wert=f"{median:.2f} s", n=len(values)
                )
                if values
                else "",
                **more,
            }
        )

    def sentence_ended(
        self, with_key: bool, own: bool, number: int | None, sentence_end: float
    ) -> None:
        """A recording has ended, not recognised yet (from the thread of the ear). Returns at once.

        If the stopwatch is on and a task is likely, it runs from the end of the sentence.
        """
        if not with_key and number is not None:
            self._coming_number = (
                number
                if number == self._speaking_number or not own and self._still_awake(number)
                else None
            )
        watch = getattr(self, "_stopwatch", None)
        if watch is None or self.is_busy() or getattr(self.approval_card, "open", False):
            return
        if with_key or (
            not own
            and (
                getattr(self, "_likely_number", None) == number
                or self.always_listens()
                or self._surely_awake()
            )
        ):
            watch.update(nr=number, auftrag=False)
            self._show_stopwatch(
                "laeuft", seit_ms=round(max(time.monotonic() - sentence_end, 0.0) * 1000)
            )

    def no_sentence(self, number: int | None) -> None:
        """From the ear: no sentence comes out of this recording (too short, nothing recognised).

        If the stopwatch was running for it, it stops.
        """
        self._early_done("", False, number)
        unanswered_calls.watch_of(self).no_sentence(number)
        if number is not None and number == self._coming_number:
            self._coming_number = self._speaking_number = None
        watch = getattr(self, "_stopwatch", None)
        if (
            watch is not None
            and watch.get("laeuft")
            and watch.get("nr") == number
            and not watch.get("auftrag")
        ):
            self._show_stopwatch("bereit")

    def _start_stopwatch(self, sentence_end: float | None) -> None:
        """A task from a spoken sentence begins: the stopwatch runs, or has been running, from the
        end of the sentence.
        """
        watch = getattr(self, "_stopwatch", None)
        if watch is None:
            return
        if sentence_end is None:  # typed: do not measure
            if watch.get("laeuft"):
                self._show_stopwatch("bereit")
            return
        watch.update(nr=getattr(self, "_sentence_number", None), auftrag=True)
        self._show_stopwatch(
            "laeuft", seit_ms=round(max(time.monotonic() - sentence_end, 0.0) * 1000)
        )

    def _halt_stopwatch(self, value: float) -> None:
        """From the tools when the first action begins, with bis_aktion_s
        (Toolbox.since_sentence_end).
        """
        watch = getattr(self, "_stopwatch", None)
        if watch is not None and watch.get("laeuft"):
            self._show_stopwatch("halt", wert=value)

    def _stopwatch_result(self, text: str, result: TaskResult) -> None:
        """After the task: bis_aktion_s from the log entry tempo goes into the list (for mere
        answers it only stops now).
        """
        watch = getattr(self, "_stopwatch", None)
        value = (result.times or {}).get("bis_aktion_s") if watch is not None else None
        if watch is None:
            return
        if value is None:
            self._show_stopwatch("bereit")
            return
        watch["liste"].append(
            {"text": " ".join(text.split())[:34], "s": value, "fertig": result.kind == "fertig"}
        )
        self._show_stopwatch("halt", wert=value)
