"""Whoever changes the times of a card in the settings gets them at once, with the next card."""

import queue
import sys
import threading
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as stand_ins  # noqa: E402

from morph.common import settings_catalog  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402

FIELD_OF = {
    "freigabe.countdown_s": "countdown_s",
    "freigabe.bedenkzeit_s": "second_thoughts_s",
    "freigabe.warten_s": "wait_s",
}


def new_card() -> ApprovalCard:
    return ApprovalCard(
        stand_ins.Buehne(),
        stand_ins.Mund(),
        queue.Queue(),
        lambda: False,
        threading.Event(),
        120,
        5,
        EventLog(None),
    )


@pytest.mark.parametrize("setting", FIELD_OF)
def test_a_new_time_counts_for_the_next_card(setting: str) -> None:
    card = new_card()
    known = set(vars(card))
    morph = types.SimpleNamespace(approval_card=card)
    settings_catalog._apply(morph, settings_catalog.SETTINGS_BY_ID[setting], 7)
    assert getattr(card, FIELD_OF[setting]) == 7
    assert set(vars(card)) == known  # and nothing is set that nobody reads
