"""Corrections from the review of the split: the stop, the cards, and what a chat may change."""

from types import SimpleNamespace

import attrappen as at
import pytest
from test_alltag import bau as build  # noqa: F401
from test_countdown import SONNET
from test_countdown import bau as tools_with

from morph.audio import unanswered_calls
from morph.common import configuration
from morph.safety.collection_card import Collection, Item
from morph.safety.gatekeeper import Target
from morph.tools import errors
from morph.tools.card_policy import CardPolicy


def fail(*args, **kwargs):
    raise RuntimeError("broken")


# -- The stop ----------------------------------------------------------------------------------
BREAK = {
    "call watch": lambda morph: setattr(
        unanswered_calls.watch_of(morph), "something_follows", fail
    ),
    "noted for later": lambda morph: setattr(morph.everyday, "stopped", fail),
    "voice": lambda morph: setattr(morph.voice, "silence", fail),
    "add-ons": lambda morph: setattr(morph, "addons", SimpleNamespace(halt=fail)),
    "chat": lambda morph: setattr(morph.chat, "stop", fail),
    "folder": lambda morph: setattr(morph.folder, "stop_reading", fail),
    "figure": lambda morph: setattr(morph.figure, "stopped", fail),
    "log": lambda morph: setattr(morph.log, "write", fail),
}


@pytest.mark.parametrize("part", BREAK)
def test_an_error_in_one_step_never_prevents_the_stop(build, part):  # noqa: F811
    morph = build()
    morph.addons = None
    last_steps = []
    morph.drop_thinking_ahead = lambda why: last_steps.append(why)
    BREAK[part](morph)
    morph.emergency_stop()
    assert morph.stop.is_set() and last_steps == ["Stopp"]
    if part != "log":
        failed = [z for z in morph.log.lines if z["ereignis"] == "stop_step_failed"]
        assert part in {z["step"] for z in failed}


def test_the_order_of_the_stop_stays(build):  # noqa: F811
    """What is noted for later goes before the stop is set, and _stopps is counted before it too."""
    morph = build()
    seen = []
    stop_noted, set_stop = morph.everyday.stopped, morph.stop.set
    morph.everyday.stopped = lambda: (seen.append("noted"), stop_noted())
    morph.stop.set = lambda: (seen.append(("set", morph._stops)), set_stop())
    before = getattr(morph, "_stops", 0)
    morph.emergency_stop()
    assert seen[:2] == ["noted", ("set", before + 1)]


# -- What follows from who gave the task ---------------------------------------------------------
def test_without_an_answer_from_the_main_program_the_strict_one_holds():
    policy = CardPolicy()
    assert policy.others_may_speak() and policy.may_look_away() and policy.always_wait()
    assert policy.from_chat()
    assert not (policy.with_talk_key() or policy.spoken_yes_counts() or policy.named_yes_counts())
    assert policy.only_important is None and policy.model_and_way() == ("", "")


def test_a_chat_never_watches_even_if_nothing_else_is_connected():
    tools = tools_with(SONNET)
    tools.features.watcher = SimpleNamespace(do=lambda *args, **kwargs: "watching")
    with pytest.raises(errors.WrongInput):
        tools._w_zuschauen("bilder")
    tools.card_policy.from_chat = lambda: False
    assert tools._w_zuschauen("bilder")[0] == "watching"


def test_after_claude_changed_the_model_the_card_holds_for_the_whole_long_task():
    tools = tools_with(SONNET)
    tools.switched_model = True
    tools.features.long_task = SimpleNamespace(
        is_further_round=True
    )  # the next pass of the same long task
    tools.new_task()
    assert tools.switched_model
    tools.features.long_task.is_further_round = False
    tools.new_task()
    assert not tools.switched_model


CHANGES = [
    ("modell", "opus"),
    ("weg", "api"),
    ("konto", configuration.SECOND_ACCOUNT),
    ("satz", "nimm opus"),
    ("befehl", "nimm opus"),
]


@pytest.mark.parametrize("from_chat", [True, False])
@pytest.mark.parametrize("what, value", CHANGES)
def test_a_chat_changes_no_setting(build, what, value, from_chat):  # noqa: F811
    morph = build()
    morph.way = "abo" if what == "weg" else "api"
    morph.warm_up = lambda: None
    changed = []
    morph.change_setting = lambda *args: (changed.append(args), "Umgestellt")[1]
    morph.chat.task_from_chat = from_chat
    answer = morph.claude_changes(what, value)
    assert answer.startswith("Abgelehnt") is from_chat
    if from_chat:
        assert changed == [] and not getattr(morph, "_after_task", [])


# -- The cards clean up after themselves -----------------------------------------------------------
SEND = Target("chrome.exe", "Gmail", "Senden", "button")


def ask(tools, card):
    if card == "gatekeeper":
        tools._gate("left_click", {"punkt": (1, 1)}, lambda: SEND, "Klick", "Senden")
    elif card == "collection":
        messages = Collection("nachrichten", (Item("Lea", text="Hallo"),))
        tools.collection_card("nachrichten", {}, messages, "")
    else:
        tools._w_freigabe("Senden", "Gmail", "Hallo Lea")


@pytest.mark.parametrize("error", [errors.Stopped("Stopp"), RuntimeError("stage gone")])
@pytest.mark.parametrize("card", ["gatekeeper", "collection", "draft"])
def test_after_an_error_the_figure_leaves_the_card(card, error):
    tools = tools_with(SONNET)
    figure = []
    tools.to_the_card = figure.append

    def broken(*args, **kwargs):
        assert tools.approval_card.covers_card is not None
        raise error

    tools.approval_card.ask = tools.approval_card.countdown = broken
    with pytest.raises(type(error)):
        ask(tools, card)
    assert figure == [True, False] and tools.approval_card.covers_card is None


def test_an_answered_card_cleans_up_too():
    tools = tools_with(SONNET)
    figure = []
    tools.to_the_card = figure.append
    tools.hands.unter[tools.view.to_screen(20, 20)] = SEND
    tools.run_round([at.ruf("left_click", True, coordinate=[20, 20])])
    assert len(tools.approval_card.fragen) == 1
    assert figure == [True, False] and tools.approval_card.covers_card is None
