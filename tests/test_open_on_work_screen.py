""" "Open X" with a chosen work screen: a program that does not exist is no error of Morph."""

from test_alltag import bau, blasen, fertig  # noqa: F401

from morph.tools.errors import WrongInput


def test_a_program_that_does_not_exist_goes_to_claude_and_the_user_hears_why(bau, monkeypatch):  # noqa: F811
    """Found by a random run (start 16): the log said that the fixed command had broken, and the
    user saw nothing."""
    morph = bau()

    def not_there(name, asked_for=False):
        raise WrongInput("nicht gefunden")

    monkeypatch.setattr(morph.tools, "fixed_screen", lambda monitors: 0)
    monkeypatch.setattr(morph.tools, "open_program", not_there)
    morph.take_sentence("Öffne Spotify", True)
    fertig(morph)
    assert morph.claude.auftraege == ["Öffne Spotify"] and "nicht gefunden" in blasen(morph)
    assert not [line for line in morph.log.lines if line["ereignis"] == "fehler_fest"]
