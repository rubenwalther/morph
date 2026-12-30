"""A correction ends only the waiting that Claude asked for (`wait`, `warte_bis`), not one of the
short waits before the next tool: from there it ended the call as a program error."""

import types

import attrappen as at
from test_sicherheit import werkzeuge_mit_hand


def corrected_while_it_talks():
    """The tools after a finished `wait`, while the user corrects Morph and is still talking."""
    tools, _, hands = werkzeuge_mit_hand()
    tools.run_round([at.ruf("wait", duration=0)])
    tools.user.interjection_waits = lambda: True
    tools.user.interjections = lambda: ["Der Nutzer sagt gerade: «Nein, die andere»."]
    tools.features.building_together = types.SimpleNamespace(
        holds_back=lambda name: tools._wait(lambda: False, 0.05)
    )
    tools.corrected()
    return tools, hands


def test_the_next_tool_is_held_back_and_learns_the_sentence():
    tools, hands = corrected_while_it_talks()
    answer = tools.run_round([at.ruf("oeffne", name="Word")])[0]
    assert answer["is_error"] and "«Nein, die andere»" in str(answer["content"])
    assert hands.taten() == []


def test_the_waiting_claude_asked_for_still_ends_at_once():
    tools, _, _ = werkzeuge_mit_hand()
    tools.user.interjection_waits = lambda: True
    tools.corrected()
    started = tools.clock()
    answer = tools.run_round([at.ruf("wait", duration=5)])[0]
    assert "berichtigt" in str(answer["content"]) and tools.clock() - started < 1
