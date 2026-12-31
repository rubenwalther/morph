"""A question's card is taken away at the very moment it appears: it must not stay for ever."""

import threading

from test_alltag import bau  # noqa: F401


def test_a_card_that_is_taken_away_while_it_appears_does_not_stay(bau):  # noqa: F811
    morph = bau()
    everyday, send, on_stage, takers = morph.everyday, morph.stage.send, [], []

    def send_slowly(command):
        """Exactly now somebody else takes the question off the table (check_buttons)."""
        if command["art"] == "karte" and not takers:
            taker = threading.Thread(target=everyday.remove_buttons)
            takers.append(taker)
            taker.start()
            taker.join(0.3)
        if command["art"] in ("karte", "karte_weg"):
            on_stage.append(command["art"])
        send(command)

    morph.stage.send = send_slowly
    everyday._show_buttons("Hör immer zu", "Soll ich?")
    takers[0].join(3)
    assert on_stage == ["karte", "karte_weg"] and everyday._buttons is None


def test_the_next_question_keeps_its_card(bau):  # noqa: F811
    """The key loop has just found that question A is over, and B appears in the same moment."""
    morph = bau()
    everyday = morph.everyday
    everyday._show_buttons("Hör immer zu", "Soll ich A?")
    judged = everyday._buttons
    everyday._show_buttons("Mach das Mikrofon aus", "Soll ich B?")
    everyday.remove_buttons(judged)
    assert everyday._buttons is not None and everyday._buttons[0] == "Mach das Mikrofon aus"
    assert not [message for message in morph.stage.post if message["art"] == "karte_weg"]
    everyday.remove_buttons()
    assert everyday._buttons is None


def test_a_real_card_that_came_in_between_stays(bau):  # noqa: F811
    morph = bau()
    everyday, card = morph.everyday, morph.approval_card
    everyday._show_buttons("Hör immer zu", "Soll ich?")
    with card._one_at_a_time:  # a real card is up, and the question goes on another thread
        taker = threading.Thread(target=everyday.remove_buttons)
        taker.start()
        taker.join(3)
        assert everyday._buttons is None
        assert not [message for message in morph.stage.post if message["art"] == "karte_weg"]


def test_a_stop_takes_every_question_off_the_screen(bau):  # noqa: F811
    """A card of its own ("Soll ich mich beenden?") belongs to no offer. It stayed for a minute
    after "Stopp", and a click on it still counted."""
    morph, agreed = bau(), []
    everyday = morph.everyday
    everyday._show_buttons("Beenden", "Soll ich mich beenden?", alone=True)
    card = [message for message in morph.stage.post if message["art"] == "karte"][-1]
    everyday._accept = lambda *answer: agreed.append(answer)
    morph.emergency_stop()
    assert everyday._buttons is None
    assert [m["art"] for m in morph.stage.post if m["art"].startswith("karte")][-1] == "karte_weg"
    card["tut"]("ja")
    assert agreed == []
