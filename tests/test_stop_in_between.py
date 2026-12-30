"""The user stops or interrupts at exactly the moment in which something begins or ends."""

import pytest
from test_alltag import bau  # noqa: F401

from morph.tasks import learned_routines


class Recording:
    """Only what the start and the end of a recording need."""

    def __init__(self, name, *_, **__):
        self.name, self.is_running, self.is_too_long = name, False, False
        self.started = self.finished = 0

    def start(self):
        self.started, self.is_running = self.started + 1, True

    def finish(self, discard=False):
        self.finished, self.is_running = self.finished + 1, False
        return []


@pytest.fixture
def recorder(bau, monkeypatch):  # noqa: F811
    made = []
    monkeypatch.setattr(
        learned_routines, "Recording", lambda *a, **k: made.append(Recording(*a, **k)) or made[-1]
    )
    morph = bau()
    morph.recordings = made
    return morph


def test_a_stop_before_it_begins_to_watch_ends_the_recording(recorder):
    """It has just said "Ich schaue zu", and the user presses the stop key."""
    reply = recorder.reply

    def reply_and_stop(*sentence):
        reply(*sentence)
        recorder.emergency_stop()

    recorder.reply = reply_and_stop
    recorder._start_recording("Rechnung ablegen")
    assert recorder.recording is None
    assert not recorder.recordings[0].is_running


def test_without_a_stop_it_watches(recorder):
    recorder._start_recording("Rechnung ablegen")
    assert recorder.recording is recorder.recordings[0] and recorder.recording.is_running


@pytest.mark.parametrize("kind", ["fehler", "grenze"])
def test_an_error_after_the_user_has_interrupted_is_not_read_out(bau, kind):  # noqa: F811
    """Their new sentence comes next; what went wrong with the old task is in the log."""
    morph = bau()
    morph.stop_quietly()
    morph._show_end(kind, "Programmfehler: RuntimeError. Details im Protokoll.")
    assert morph.voice.said == [] and not morph._ends_quietly


def test_an_error_without_an_interruption_still_is(bau):  # noqa: F811
    morph = bau()
    morph._ends_quietly = False
    morph._show_end("fehler", "Ich erreiche Claude nicht, ist das Internet da?")
    assert len(morph.voice.said) == 1
