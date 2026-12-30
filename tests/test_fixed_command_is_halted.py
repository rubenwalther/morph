"""A fixed command that the user halts is over: it is not broken, and Claude does not take over."""

import pytest
from test_alltag import bau, blasen, fertig  # noqa: F401

from morph.tools.errors import MouseTaken, Stopped


def broken(morph):
    return [line for line in morph.log.lines if line["ereignis"] == "fehler_fest"]


def test_the_user_takes_the_mouse_while_windows_are_arranged(bau, monkeypatch):  # noqa: F811
    morph = bau()

    def mouse_is_taken(command):
        raise MouseTaken("Sie haben die Maus")

    monkeypatch.setattr(morph, "_run_fixed", mouse_is_taken)
    morph.take_sentence("Ordne die Fenster nebeneinander", True)
    fertig(morph)
    assert morph.claude.auftraege == [] and "Sie haben die Maus" in blasen(morph)
    assert not broken(morph)


def test_the_stop_key_while_windows_are_arranged(bau, monkeypatch):  # noqa: F811
    """Found by a random run (start 24)."""
    morph = bau()

    def is_stopped(command):
        morph.stop.set()
        raise Stopped("Notstopp")

    monkeypatch.setattr(morph, "_run_fixed", is_stopped)
    morph.take_sentence("Ordne die Fenster nebeneinander", True)
    fertig(morph)
    assert morph.claude.auftraege == [] and "Sie haben die Maus" not in blasen(morph)
    assert not broken(morph)


@pytest.mark.parametrize("error", [RuntimeError("really broken"), KeyError("hwnd")])
def test_what_is_really_broken_still_goes_to_claude(bau, monkeypatch, error):  # noqa: F811
    morph = bau()

    def breaks(command):
        raise error

    monkeypatch.setattr(morph, "_run_fixed", breaks)
    morph.take_sentence("Ordne die Fenster nebeneinander", True)
    fertig(morph)
    assert morph.claude.auftraege == ["Ordne die Fenster nebeneinander"] and broken(morph)
