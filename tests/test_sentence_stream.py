"""What the older tests do not cover (see test_zwischengedanken.py and test_stimme.py)."""

import threading
import time

import pytest
from test_alltag import bau  # noqa: F401
from test_stimme import reden

from morph.brain.sentence_stream import SentenceStream, says_the_same

DELETED = "Ich habe die Datei {}gelöscht, sie liegt jetzt im Papierkorb und lässt sich zurückholen."
SENT = "Ich habe die Mail an {} geschickt, sie ging gerade eben ohne Anhang hinaus."
BUTTON = "You should {}click the red button before you close this window."
MARKET = "Der Kurs der Aktie ist heute im Vergleich zu gestern deutlich {} und bleibt hoch."


@pytest.mark.parametrize(
    "first, second",
    [
        (DELETED.format(""), DELETED.format("niemals ")),
        (DELETED.format(""), DELETED.format("nicht ")),
        (BUTTON.format(""), BUTTON.format("don't ")),
        (SENT.format("Tim"), SENT.format("Tom")),
        (MARKET.format("gestiegen"), MARKET.format("gesunken")),
        ("Draussen sind es heute 5 Grad.", "Draussen sind es heute -5 Grad."),
        ("Der Wert ist < 3.", "Der Wert ist > 3."),
        ("Das Fenster ist jetzt offen.", "Das Fenster ist jetzt offen?"),
        ("Hund beisst Mann.", "Mann beisst Hund."),
        ("", ""),
        ("...", "!"),
    ],
)
def test_a_changed_word_makes_a_different_sentence(first, second):
    assert not says_the_same(first, second)
    assert not says_the_same(second, first)


@pytest.mark.parametrize(
    "first, second",
    [
        ("Der Betrag steht jetzt in Ihrer Tabelle.", "der Betrag steht jetzt in Ihrer Tabelle!"),
        ("Er beträgt 84 Franken, der Rest folgt.", "Er beträgt 84 Franken, und der Rest folgt."),
        ('The file is called "notes".', "The file is called notes."),
    ],
)
def test_punctuation_capitals_and_an_added_and_do_not_matter(first, second):
    assert says_the_same(first, second)
    assert says_the_same(second, first)


def test_a_corrected_result_is_spoken_and_a_repeated_one_is_not():
    spoken = []
    stream = SentenceStream(spoken.append)
    stream.start_task()
    stream.start_reply()
    stream.add_text(SENT.format("Tim"))
    stream.on_tool_call("zeige")
    stream.start_reply()

    assert stream.remaining(SENT.format("Tim")) == ""
    assert stream.remaining(SENT.format("Tom")) == SENT.format("Tom")


def test_two_streams_do_not_share_what_was_spoken():
    """Before the first task, all streams used to share one list."""
    first = SentenceStream(print)
    second = SentenceStream(print)

    first.mark_as_spoken("The train leaves at eight.")

    assert first.has_spoken_in_task
    assert not second.has_spoken_in_task


def test_nothing_is_spoken_after_an_interruption_until_the_next_reply():
    spoken = []
    stream = SentenceStream(spoken.append)
    stream.start_task()
    stream.start_reply()
    stream.interrupt()

    stream.add_text("The first sentence is here. ")
    stream.on_tool_call("zeige")
    assert spoken == []

    stream.start_reply()
    stream.add_text("The next one is spoken.")
    stream.on_tool_call("zeige")
    assert spoken == ["The next one is spoken."]


@pytest.mark.parametrize(
    "spoken_first, closing_text, expected",
    [
        ("Der Preis ist 8", "Der Preis ist 80 Franken.", "Der Preis ist 80 Franken."),
        ("Der Preis ist 8 Franken.", "Der Preis ist 8 Franken. Kaufen?", "Kaufen?"),
        ("Fertig", "Fertig.", ""),
    ],
)
def test_what_was_spoken_is_only_cut_off_between_words(spoken_first, closing_text, expected):
    stream = SentenceStream(print)
    stream.start_task()
    stream.mark_as_spoken(spoken_first)

    assert stream.remaining(closing_text) == expected


# -- Announcement, silence and interruption ---------------------------------------------------


@pytest.mark.parametrize(
    "written",
    [
        "Ich vergleiche zuerst die Preise.",
        "Eins ist rot und gross. Zwei ist blau und klein. Drei ist gelb und rund. Vier folgt",
    ],
)
def test_a_plan_that_was_spoken_at_once_is_not_announced_again(written):
    """The text before the first progress report was the answer to a question, or very long."""
    spoken = []
    stream = SentenceStream(spoken.append)
    stream.start_task()
    stream.expect_answer()
    stream.start_reply()
    stream.add_text(written)
    stream.on_tool_call("stand")
    assert " ".join(spoken) == written

    stream.start_reply()

    assert stream.take_announcement() == ""


def test_a_plan_that_nobody_heard_is_still_announced():
    stream = SentenceStream(print)
    stream.start_task()
    stream.start_reply()
    stream.add_text("Ich vergleiche zuerst die Preise.")
    stream.on_tool_call("stand")
    stream.start_reply()

    assert stream.take_announcement() == "Ich vergleiche zuerst die Preise."
    assert stream.take_announcement() == ""


@pytest.mark.parametrize("answer_has_begun", [True, False])
def test_silent_mode_lasts_even_if_an_answer_was_expected(answer_has_begun):
    spoken = []
    stream = SentenceStream(spoken.append)
    stream.start_task()
    stream.expect_answer()
    if answer_has_begun:
        stream.start_reply()

    stream.show_only()
    stream.start_reply()
    stream.add_text("Das sind 84 Franken.")
    stream.on_tool_call("zeige")

    assert spoken == []
    assert not stream.enabled


def test_an_empty_announcement_does_not_count_as_speech():
    """It used to postpone the next progress report by up to half a minute."""
    now = [0.0]
    spoken = []
    stream = SentenceStream(spoken.append, clock=lambda: now[0])
    stream.start_task()
    stream.start_reply()
    stream.add_text("Ich beginne.")
    stream.on_tool_call("zeige")
    now[0] = 25.0
    stream.start_reply()
    assert stream.take_announcement() == ""

    now[0] = 40.0
    stream.start_reply()
    stream.add_text("Acht sind geprüft.")
    stream.on_tool_call("stand")

    assert spoken == ["Ich beginne.", "Acht sind geprüft."]


def test_an_interruption_stops_before_the_next_sentence():
    """Also when it comes from another thread while several sentences are being spoken."""
    spoken = []
    interruption = []

    def say(sentence):
        spoken.append(sentence)
        thread = threading.Thread(target=stream.interrupt)
        thread.start()
        interruption.append(thread)
        time.sleep(0.05)

    stream = SentenceStream(say)
    stream.start_task()
    stream.start_reply()
    stream.add_text("Der erste Satz ist da. Der zweite Satz ist da.")
    stream.on_tool_call("zeige")
    interruption[0].join(2)

    assert spoken == ["Der erste Satz ist da."]
    assert stream.silenced


@pytest.mark.parametrize("how", ["fall_silent", "stop_quietly", "stop_key"])
def test_morph_falls_silent_at_once_when_the_user_talks(bau, how):  # noqa: F811
    """Even if the thread with Claude's text is busy, for example reading a browser tab."""
    morph = reden(bau)
    morph.work = threading.Thread(target=time.sleep, args=(2,), daemon=True)
    morph.work.start()
    busy = threading.Event()
    morph.stream.prepare_audio = lambda _sentence: (busy.set(), time.sleep(0.5))
    morph.stream.start_task()
    morph.stream.start_reply()
    text = "Ein ganzer Satz ist fertig. Und"
    threading.Thread(target=morph.stream.add_text, args=(text,), daemon=True).start()
    assert busy.wait(1)
    silent_after = []
    still = morph.voice.silence
    start = time.monotonic()
    morph.voice.silence = lambda: (silent_after.append(time.monotonic() - start), still())

    getattr(morph, how)()

    assert silent_after[0] < 0.25  # well below the half second that the other thread takes
    assert silent_after[-1] >= 0.4  # and once more when nothing can follow
