"""What the tools know about who gave the running task, and what follows for approval cards.

The main program knows it (core/card_rights.py), the tools only ask. Almost everything is a
question, because the answer can change while a task runs.

Without an answer from the main program the strict one holds: someone else may be speaking, the
user may not be looking, every card waits. So a forgotten connection can cost a card too many, but
never one too few.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


def always() -> bool:
    return True


def never() -> bool:
    return False


def unknown_model() -> tuple[str, str]:
    return "", ""


@dataclass
class CardPolicy:
    """Whose task this is and how much of it may happen without asking."""

    # Can anybody but the user have a say: a connected chat, the room with "always listen",
    # something noted for later, a routine that runs on one yes?
    others_may_speak: Callable[[], bool] = always
    # The same, and also long tasks: does the user perhaps not see what happens?
    may_look_away: Callable[[], bool] = always
    # Did the task come with the talk key held, or typed?
    with_talk_key: Callable[[], bool] = never
    # Did it come without Morph's name and without the key, because it seemed to be meant
    # (free_talk.py)? Then Claude is told that it may have been for somebody else.
    without_name: Callable[[], bool] = never
    # Must every card wait for a yes, instead of counting down?
    always_wait: Callable[[], bool] = always
    # Settings, [freigabe] karten: cards only for what matters (card_exemptions.py)? None: nobody
    # said, so the card does not offer to change it either.
    only_important: Callable[[], bool] | None = None
    # Settings, [freigabe] erklaeren: does a card say in plain words what will happen?
    explains: Callable[[], bool] = always
    # May a spoken "yes" without the talk key be enough for a card? Whether it really counts is
    # checked for each sentence (core/card_rights.py).
    spoken_yes_counts: Callable[[], bool] = never
    # May "Morph, do it anyway" approve a card ([freigabe] ja_ohne_taste)?
    named_yes_counts: Callable[[], bool] = never
    # (model, way) of the brain, read afresh every time. Only a known strong model may count down.
    model_and_way: Callable[[], tuple[str, str]] = unknown_model
    # Does the task come from a connected chat? It never learns what the user had shown to them.
    from_chat: Callable[[], bool] = always
