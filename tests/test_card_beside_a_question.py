"""Morph has just asked something, and a card comes: a mere "yes" can be meant for the question."""

import queue
import threading
import time

import attrappen as at
import pytest
from program_parts import main_source
from test_alltag import bau, fertig  # noqa: F401

from morph.common import texts
from morph.common.event_log import EventLog
from morph.safety.approval_card import ApprovalCard


def answer(sentence, is_asking):
    said, voice = queue.Queue(), at.Mund()
    nothing = threading.Event()
    card = ApprovalCard(at.Buehne(), voice, said, lambda: False, nothing, 0.8, 1.0, EventLog(None))
    card.other_question = lambda: is_asking
    threading.Timer(0.1, lambda: said.put((sentence, True, 0))).start()
    return card.ask("Klick auf «Senden»", "outlook.exe", "Hallo", easy=True), voice.said


def test_a_mere_yes_does_not_send_while_another_question_is_open():
    sent, heard = answer("Ja", is_asking=True)
    assert sent is False and heard  # it says that it needs a clear word


@pytest.mark.parametrize("sentence", ["Abschicken", "Ja, abschicken"])
def test_the_clear_word_still_does(sentence):
    assert answer(sentence, is_asking=True)[0] is True


def test_without_another_question_a_yes_is_enough_as_before():
    assert answer("Ja", is_asking=False)[0] is True


def test_a_question_that_comes_while_the_card_is_open_counts_too():
    is_asking = [False]
    said, voice = queue.Queue(), at.Mund()
    card = ApprovalCard(
        at.Buehne(), voice, said, lambda: False, threading.Event(), 0.8, 1.0, EventLog(None)
    )
    card.other_question = lambda: is_asking[0]

    def ask_and_answer():
        is_asking[0] = True
        said.put(("Ja", True, 0))

    threading.Timer(0.1, ask_and_answer).start()
    assert card.ask("Klick auf «Senden»", "outlook.exe", "Hallo", easy=True) is False


def countdown(sentence):
    """The user presses the talk key during a countdown, to answer the other question."""
    said, voice, key = queue.Queue(), at.Mund(), [False]
    card = ApprovalCard(
        at.Buehne(), voice, said, lambda: key[0], threading.Event(), 0.8, 0.2, EventLog(None)
    )
    card.other_question = lambda: True

    def press_and_speak():
        key[0] = True
        time.sleep(0.15)
        key[0] = False
        said.put((sentence, True, time.monotonic()))

    threading.Timer(0.2, press_and_speak).start()
    yes = card.countdown(
        "Strg+Enter", "outlook.exe", "Hallo", seconds=1.0, easy=True, voice_counts=True
    )
    return yes, voice.said, card


def test_answering_the_question_pauses_the_countdown_and_is_no_refusal():
    yes, said, card = countdown("Ja")
    assert yes is False and texts.T("karte.abgebrochen") not in said and card.reason == "zeit"


def test_after_the_pause_the_clear_word_sends():
    assert countdown("Abschicken")[0] is True


def test_the_main_program_says_when_a_question_is_open(bau):  # noqa: F811
    assert "self.approval_card.other_question = lambda: self.everyday.is_asking()" in main_source()
    morph = bau()
    assert not morph.everyday.is_asking()
    morph.everyday._offer("Hör immer zu", "Soll ich das gleich tun?")
    assert morph.everyday.is_asking()
    morph.take_sentence("Nein", True)
    until = time.monotonic() + 3
    while morph.everyday.is_asking() and time.monotonic() < until:
        time.sleep(0.01)
    assert not morph.everyday.is_asking()


def test_a_new_task_takes_the_question_off_the_table(bau):  # noqa: F811
    """Otherwise every card of the next task would need the clear word."""
    morph = bau()
    morph.everyday._offer("Hör immer zu", "Soll ich das gleich tun?")
    morph.take_sentence("Schreib Lea, ich komme später", True)
    fertig(morph)
    assert morph.claude.auftraege and not morph.everyday.is_asking()


def test_the_question_counts_from_the_first_word_that_is_heard(bau):  # noqa: F811
    """While it is still being read out nobody has answered it yet, and a "yes" is meant for it."""
    morph = bau()
    morph.voice.speaking.set()
    morph.everyday.ask_on_the_side("Soll die Tabelle nach Datum sortiert sein?")
    assert morph.everyday.is_asking()
    morph.voice.speaking.clear()
    morph.everyday.voice_done()
    assert morph.everyday.is_asking()
