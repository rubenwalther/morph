"""The list of steps at the top right says what it is about, in a few words.

It used to carry the first 38 characters of what the user had said, word for word: "Kannst du mir
bitte mal den Chip etwas s". Claude names the matter with its first report, which it sends anyway;
until then the list has a plain title of its own.
"""

import threading

import pytest

from morph.common import texts
from morph.overlay.sticky_notes import OWN_NOTE, StickyNotes
from morph.tasks.long_task import LongTask

SAID = "Kannst du mir bitte mal den Chip etwas schöner machen und die Beschriftung nach rechts"
STEPS = ["Chip neu zeichnen", "Schrift verschieben", "Farben anpassen"]


@pytest.fixture(autouse=True)
def german():
    texts.set_language("de")
    yield
    texts.set_language("de")


def title(notes) -> str:
    return notes.by_name[OWN_NOTE]["titel"]


def test_the_title_comes_from_claude_and_stays():
    notes = StickyNotes()
    notes.begin(SAID)
    notes.steps_wanted = True
    notes.progress(STEPS, [], title="Chip verschönern")
    assert title(notes) == "Chip verschönern"
    notes.progress(STEPS[1:], STEPS[:1])
    assert title(notes) == "Chip verschönern"


@pytest.mark.parametrize("named", ["", None, 7, "   "])
def test_without_a_title_it_never_repeats_what_was_said(named):
    notes = StickyNotes()
    notes.begin(SAID)
    notes.steps_wanted = True
    notes.progress(STEPS, [], title=named)
    assert title(notes) == "Meine Schritte"
    notes.progress(STEPS, [], title="Chip verschönern")  # named a little later
    assert title(notes) == "Chip verschönern"


def test_a_long_title_is_cut_at_a_word():
    notes = StickyNotes()
    notes.begin(SAID)
    notes.steps_wanted = True
    notes.progress(STEPS, [], title="Den Chip auf der Tafel sehr viel schöner und grösser zeichnen")
    assert title(notes) == "Den Chip auf der Tafel sehr…"


def test_the_list_of_a_long_task_has_the_same_title():
    notes = StickyNotes()
    long_task = LongTask(None, threading.Event(), notes)
    long_task.progress.goal = SAID
    long_task.report(STEPS, [], ["Freigabe"], titel="Chip verschönern")
    assert title(notes) == "Chip verschönern"
    long_task.report(STEPS[1:], STEPS[:1], ["Freigabe"])
    assert title(notes) == "Chip verschönern"


def test_a_long_task_without_a_title_has_the_plain_one():
    notes = StickyNotes()
    long_task = LongTask(None, threading.Event(), notes)
    long_task.progress.goal = SAID
    long_task.report(STEPS, [], ["Freigabe"])
    assert title(notes) == "Meine Schritte"
