"""What the user circles: from mouse strokes an area that the next task gets along with it.

Pure logic without Windows, testable everywhere. The strokes come from the stage in real screen
pixels (stage.Stage.on_circled). A collector holds them until the sentence that belongs to them is
recognised; then they become a rectangle, converted into the image for Claude, with a cutout as the
second image.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from ..desktop.coordinates import MAX_TOKENS, ScreenView

MARGIN = 12  # pixels around the stroke, so that labels at the edge come along
SMALLEST = 40  # smallest rectangle: an underline or a dot becomes a readable cutout
KEEPS_S = 60.0  # older strokes no longer count
STANDARD_QUESTION = "Was ist das?"


def rectangle(
    strokes: Iterable[Iterable[Sequence[int]]], screen: tuple[int, int, int, int]
) -> tuple[int, int, int, int] | None:
    """Hull of all strokes in screen pixels (left, top, right, bottom), with a margin, a minimum
    size and clamped to the monitor (left, top, width, height). None without points or if nothing
    lies on the monitor.
    """
    points = [point for stroke in strokes for point in stroke]
    if not points:
        return None
    left, top, width, height = screen
    x0: float
    x1: float
    y0: float
    y1: float
    x0, x1 = min(point[0] for point in points) - MARGIN, max(point[0] for point in points) + MARGIN
    y0, y1 = min(point[1] for point in points) - MARGIN, max(point[1] for point in points) + MARGIN
    if x1 - x0 < SMALLEST:
        middle = (x0 + x1) / 2
        x0, x1 = middle - SMALLEST / 2, middle + SMALLEST / 2
    if y1 - y0 < SMALLEST:
        middle = (y0 + y1) / 2
        y0, y1 = middle - SMALLEST / 2, middle + SMALLEST / 2
    x0, x1 = max(x0, left), min(x1, left + width - 1)
    y0, y1 = max(y0, top), min(y1, top + height - 1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    return round(x0), round(y0), round(x1), round(y1)


def in_image(
    on_screen: tuple[int, int, int, int], mapping: ScreenView
) -> tuple[int, int, int, int]:
    """The rectangle in the pixels of the image that Claude gets (clamped to the image)."""
    (x0, y0), (x1, y1) = mapping.to_image(*on_screen[:2]), mapping.to_image(*on_screen[2:])

    def clamp(value: int, count: int) -> int:
        return min(max(value, 0), count - 1)

    return (
        clamp(x0, mapping.image_width),
        clamp(y0, mapping.image_height),
        clamp(x1, mapping.image_width),
        clamp(y1, mapping.image_height),
    )


def hint(area: tuple[int, int, int, int], with_cutout: bool) -> str:
    x0, y0, x1, y1 = area
    sentence = (
        f"Der Nutzer hat auf dem Bildschirm einen Bereich umkreist: im Bild von x {x0} bis {x1} "
        f"und y {y0} bis {y1}. "
        "Sein Auftrag bezieht sich auf diesen Bereich."
    )
    if with_cutout:
        return sentence + " Der vergrösserte Ausschnitt liegt als zweites Bild bei."
    return (
        sentence
        + f" Sehen Sie ihn sich zuerst an: screenshot, dann zoom mit region [{x0}, {y0}, {x1}, "
        f"{y1}]."
    )


def question(text: str) -> str:
    """If the user only circled something and said nothing, the standard question counts."""
    from ..common.texts import T

    return text.strip() or T("markierung.frage")


def addition(tools: Any, on_screen: tuple[int, int, int, int]) -> tuple[str, bytes | None]:
    """For the API way (api_brain.ApiBrain._first_message), AFTER toolbox.new_image() has set the
    mapping: text of the hint and the enlarged cutout (JPEG) or None if cutting it out fails.
    """
    area = in_image(on_screen, tools.view)
    try:
        jpeg = tools.eyes.cutout(tools.view, area)
    except Exception:  # noqa: BLE001  (a missing cutout must not stop the task)
        jpeg = None
    return hint(area, jpeg is not None), jpeg


def addition_text(
    on_screen: tuple[int, int, int, int],
    screen: tuple[int, int, int, int],
    max_tokens: int | None = None,
) -> str:
    """For the subscription and the local way, which fetch their image themselves: only text, with
    the image coordinates of the next image from the same monitor (the mapping is worked out as
    in eyes.image, with the same limit bild_tokens).
    """
    return hint(
        in_image(on_screen, ScreenView.of(*screen, max_tokens=max_tokens or MAX_TOKENS)), False
    )


class Collector:
    """Holds the user's strokes from pressing the talk key until the task.

    Thread-safe (reading thread of the stage and hearing).
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock, self._lock = clock, threading.Lock()
        self._strokes: list[tuple[float, list[tuple[int, int]]]] = []

    def renew(self) -> None:
        with self._lock:
            self._strokes = []

    def add(self, points: Iterable[tuple[int, int]]) -> None:
        with self._lock:
            self._strokes.append((self._clock(), list(points)))

    def has_any(self) -> bool:
        with self._lock:
            return any(self._clock() - said <= KEEPS_S for said, _ in self._strokes)

    def take(self) -> list[list[tuple[int, int]]]:
        """All fresh strokes, afterwards the collector is empty (a task uses them up)."""
        with self._lock:
            now = self._clock()
            fresh = [sentence for said, sentence in self._strokes if now - said <= KEEPS_S]
            self._strokes = []
            return fresh
