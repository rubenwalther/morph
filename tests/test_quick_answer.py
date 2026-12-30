"""Whoever answers Morph's question at once is heard, also over its last word.

Found in a log of 2026-12-29: 38 sentences right after a task led to nothing, without a line about
it. The recording still contained Morph's voice, so the whole answer counted as its echo.
"""

import threading
import time

import pytest
from test_alltag import antwort, bau, fertig  # noqa: F401

QUESTION = "Welche, Analysis oder Physik?"


def asked(d, is_still_speaking=False):
    """Morph has just asked back; it began to be heard two seconds ago."""
    began = time.monotonic() - 2.0
    d.claude.antworten = [antwort(QUESTION)]
    d.claude.warte = threading.Event()
    d.take_sentence("Morph, öffne die Übung", False)
    d.voice.speaking.set()
    d.claude.warte.set()
    fertig(d)
    until = None if is_still_speaking else time.monotonic() - 0.2
    d.voice.said[:] = [(began, QUESTION)]
    d.voice.words_since = lambda when: [QUESTION] if until is None or until >= when else []
    d.voice.quiet_since = lambda: until
    if not is_still_speaking:
        d.voice.speaking.clear()
        d._speaking_changed(False)
    return d


_numbers = iter(range(9000, 9999))


def hear(d, sentence, began_ago, ended_ago=0.0, own=True):
    number, now = next(_numbers), time.monotonic()
    d.ear.began_at = {number: now - began_ago}
    d.take_sentence(sentence, False, own=own, number=number, sentence_end=now - ended_ago)
    fertig(d)
    return d.claude.auftraege[1:]


@pytest.mark.parametrize("is_still_speaking", [True, False])
@pytest.mark.parametrize("sentence", ["Die zweite bitte", "Nimm lieber Physik", "Egal"])
def test_an_answer_over_the_last_word_counts(bau, sentence, is_still_speaking):  # noqa: F811
    d = asked(bau(), is_still_speaking)
    assert hear(d, sentence, began_ago=0.8) == [sentence]


def test_one_word_of_the_question_counts_once_morph_is_quiet(bau):  # noqa: F811
    """No echo lasts that long: whoever still speaks then is the user."""
    d = asked(bau())
    d.voice.quiet_since = lambda: time.monotonic() - 1.2
    assert hear(d, "Physik", began_ago=1.5, ended_ago=0.1) == ["Physik"]


@pytest.mark.parametrize("is_still_speaking", [True, False])
@pytest.mark.parametrize("echo", ["Analysis oder Physik?", "Physik", "Welche Analysis"])
def test_its_own_echo_is_still_no_answer(bau, echo, is_still_speaking):  # noqa: F811
    d = asked(bau(), is_still_speaking)
    assert hear(d, echo, began_ago=1.0, ended_ago=0.1) == []


def test_what_began_long_before_the_question_was_meant_for_somebody_else(bau):  # noqa: F811
    d = asked(bau())
    assert hear(d, "Und dann war ich in der Migros", began_ago=9.0) == []


def test_without_a_question_nothing_changes(bau):  # noqa: F811
    d = bau()
    d.take_sentence("Morph, öffne die Übung", False)
    fertig(d)
    d.voice.words_since, d.voice.quiet_since = lambda when: ["Erledigt."], lambda: None
    assert hear(d, "Nimm lieber Physik", began_ago=0.8) == []


def test_such_an_answer_never_gives_more_rights(bau):  # noqa: F811
    d = asked(bau())
    hear(d, "Nimm lieber Physik", began_ago=0.8)
    assert d._with_key_now is False and d._task_with_key is False
