"""What the user says while a task is running is noted and comes afterwards: nothing gets lost."""

import threading
import time

import pytest
from test_alltag import bau, blasen, fertig  # noqa: F401

from morph.tasks import everyday


def says_while_it_works(morph, *sentences):
    """All of them during one task; then the task is over."""
    morph.everyday._thread = held = threading.Thread(target=morph.everyday._catch_up, daemon=True)
    for sentence in sentences:
        assert morph.everyday.note_for_later(sentence, True)
    held.start()


def wait_until(condition, seconds=6.0):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if condition():
            return True
        time.sleep(0.01)
    return False


def test_a_task_said_before_the_introduction_is_not_its_first_sentence(bau):  # noqa: F811
    """Found by a random run: "Stell dich nochmals vor" and a task, both said while it was working.
    The introduction took the task for the sentence to try out the microphone."""
    morph = bau()
    says_while_it_works(morph, "Stell dich nochmals vor", "Klick auf Weiter, Nummer 37")
    assert wait_until(lambda: morph.introduction.is_running)
    time.sleep(0.3)
    assert morph.introduction.is_running and morph.claude.auftraege == []
    assert [noted[1] for noted in morph.everyday.noted] == ["Klick auf Weiter, Nummer 37"]
    morph.introduction._finish("abgebrochen")
    assert wait_until(lambda: morph.claude.auftraege == ["Klick auf Weiter, Nummer 37"])
    fertig(morph)


def test_what_is_said_during_the_introduction_still_comes(bau):  # noqa: F811
    morph = bau()
    morph.introduction.start()
    says_while_it_works(morph, "Klick auf Weiter")
    assert wait_until(lambda: not morph.everyday.noted)


def test_what_is_too_old_is_named_and_not_just_gone(bau, monkeypatch):  # noqa: F811
    """After ten minutes it asks about the first one only. What came after it was dropped without a
    word."""
    morph = bau()
    # below zero: the clock of Windows moves every 16 ms only, so they may be of the same moment
    monkeypatch.setattr(everyday, "STALE_S", -1.0)
    monkeypatch.setattr(everyday, "JUST_SAID_S", -1.0)
    says_while_it_works(morph, "Öffne Spotify", "Schreib Lea, ich komme später")
    assert wait_until(lambda: not morph.everyday.noted)
    fertig(morph)
    assert morph.claude.auftraege == []
    # in the same bubble as the question: one of its own was replaced after a millisecond
    asked = [
        message["text"]
        for message in morph.stage.post
        if message["art"] == "sage" and "Soll ich das jetzt machen?" in str(message.get("text"))
    ]
    assert asked and "Nicht mehr gemacht: Schreib Lea, ich komme später. " in asked[-1]
    assert "Öffne Spotify" in asked[-1]
    assert [line for line in morph.log.lines if line.get("grund") == "vorgemerkt, zu lange her"]


@pytest.mark.parametrize("mode", ["immer", "weckwort"])
def test_a_noted_sentence_is_never_taken_for_its_own_voice(bau, mode):  # noqa: F811
    """In the mode "always" it was dropped without a word if Morph was still reading out the end of
    its answer when the sentence had its turn."""
    morph = bau()
    morph.config["ohr"]["modus"] = mode
    morph.voice.speaking.set()  # still talking
    morph.everyday.noted.append(
        (time.monotonic(), "Schreib Lea, ich komme später", False, False, False)
    )
    morph.everyday._next()
    morph.voice.speaking.clear()
    fertig(morph)
    assert morph.claude.auftraege == ["Schreib Lea, ich komme später"]
