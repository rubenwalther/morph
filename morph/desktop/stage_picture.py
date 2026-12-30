"""The stage hands over its own picture, so that Claude can look at its drawings and copy them.

The window of the stage is excluded from every screenshot. For a picture of the drawings it does not
have to become visible: the stage renders what it shows once more for itself (QWidget.grab). Only
its own drawings are on that, everything else is transparent, and on the screen nothing changes.
"""

from __future__ import annotations

import base64
import binascii
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

LIMIT_S = 1.5  # this long the stage may take: it may be moving to another screen right now
NOTHING_THERE = "nichts da"  # what the page answers if nothing of it lies there (web/buehne.js)


@dataclass(frozen=True)
class StagePicture:
    png: bytes  # with transparency
    box: tuple[int, int, int, int]  # where it lies: left, top, right, bottom in real pixels
    ground: str  # the colour of the board, for what is transparent


class StagePhotographer:
    """stage: ask(command, time_limit) -> answer or None, is_alive()."""

    def __init__(self, stage: Any, log: Any = None, clock: Callable[[], float] = time.monotonic):
        self.stage, self.log, self.clock = stage, log, clock

    def drawings(self, numbers: list[str]) -> StagePicture:
        """Exactly these drawings, with a little room around them."""
        return self._picture(self._ask({"nrn": numbers}))

    def part(self, left: int, top: int, right: int, bottom: int) -> StagePicture | None:
        """Whatever is drawn on this part of the screen (real pixels).

        None: the stage is on another screen right now, so nothing is drawn on this one.
        """
        answer = self._ask({"kasten": [left, top, right, bottom]})
        return None if answer.get("grund") == NOTHING_THERE else self._picture(answer)

    def _ask(self, what: dict) -> dict:
        if not self.stage.is_alive():
            raise OSError("Die Bühne läuft nicht, darum gibt es kein Bild der Zeichnungen.")
        started = self.clock()
        answer = self.stage.ask({"art": "foto", **what}, LIMIT_S) or {"grund": "keine Antwort"}
        if self.log is not None:
            took_ms = round((self.clock() - started) * 1000)
            self.log.write("buehne_foto", ms=took_ms, ok=answer.get("ok") is True)
        return answer

    def _picture(self, answer: dict) -> StagePicture:
        """OSError, with a sentence for Claude, if there is no picture."""
        try:
            if answer.get("ok") is not True:
                raise ValueError(answer.get("grund", "abgelehnt"))
            return StagePicture(
                base64.b64decode(answer["bild"], validate=True),
                tuple(answer["kasten"]),
                str(answer["farbe"]),
            )
        except (KeyError, TypeError, ValueError, binascii.Error) as error:
            reason = str(error)[:80]
            if self.log is not None:
                self.log.write("buehne_foto_fehler", grund=reason)
            raise OSError(f"Die Bühne liess sich nicht fotografieren: {reason}.") from None
