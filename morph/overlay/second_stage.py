"""A second stage beside the first one: the same page in a process of its own, on another screen.

The stage is a single window and cannot be in two places. What has to stand somewhere else for a
while gets one of these: the card of a reflex (reflex_card.py) and a card that needs the user
(card_window.py). It draws nothing with the graphics card and is not started again if it dies.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# what it has to know from the first one to look the same
TAKES_OVER = frozenset({"tafel", "bedienung", "skin", "aussehen", "platz"})


def new_stage(log: Any) -> Any:
    from .stage import Stage

    return Stage(True, log, watch=False, model_mode="aus")


def connect(second: Any, first: Any, on_click: Callable[[Any], None]) -> None:
    """Its clicks arrive there, its process counts as Morph's own, and it looks like the first."""
    second.on_click = on_click
    second.on_pid = getattr(first, "on_pid", second.on_pid)
    look_the_same(second, first)


def look_the_same(second: Any, first: Any) -> None:
    known = second.already_known()
    for message in first.already_known():
        if message["art"] in TAKES_OVER and message not in known:
            second.send(message)


def lie_on(stage: Any, screen: tuple[int, int, int, int]) -> None:
    """screen: left, top, width, height in real pixels."""
    left, top, width, height = screen
    stage.send({"art": "schirm", "links": left, "oben": top, "breite": width, "hoehe": height})
