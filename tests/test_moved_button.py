"""The user confirms a button on the card, and meanwhile it moves: Morph finds it again by its name
instead of hitting what is at the old spot now."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as stand_ins  # noqa: E402

from morph.common import configuration  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.desktop.uia import Element  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

BEFORE, AFTER = (400, 300), (400, 380)


class OneButton(stand_ins.Haende):
    """A window with one button. Windows calls it by the same number wherever it is."""

    def __init__(self, enabled: bool = True) -> None:
        super().__init__()
        self.place, self.enabled = BEFORE, enabled

    def target_at(self, x: int, y: int) -> Target:
        is_button = (x, y) == self.place
        name, role, number = (
            ("Alle löschen", "button", (1, 2)) if is_button else ("Hilfe", "text", (3, 4))
        )
        return Target("notes.exe", "Notes", name, role, visible=name, nr=number)

    def search(self, name: str) -> list[Element]:
        x, y = self.place
        return [
            Element("button", "Alle löschen", x, y, (x - 50, y - 10, x + 50, y + 10), self.enabled)
        ]


class YesWhileItMoves(stand_ins.Freigabe):
    """The card: the button moves while it is open, then the user says yes."""

    def __init__(self, hands: OneButton) -> None:
        super().__init__(True)
        self.hands = hands

    def ask(self, *what: object, **how: object) -> object:
        self.hands.place = AFTER
        return super().ask(*what, **how)


def click_the_button(hands: OneButton) -> dict:
    tools = Toolbox(
        hands,
        stand_ins.Augen(((0, 0, 1000, 700),)),  # small enough that the picture is not scaled
        stand_ins.Buehne(),
        stand_ins.Mund(),
        YesWhileItMoves(hands),
        configuration.read().rules,
        EventLog(None),
        stand_ins.stoppknopf(),
    )
    tools.new_image()
    return tools.run_round([stand_ins.ruf("left_click", True, coordinate=list(BEFORE))])[0]


def test_a_confirmed_button_that_moved_is_hit_where_it_is_now() -> None:
    hands = OneButton()
    answer = click_the_button(hands)
    assert not answer.get("is_error"), answer
    assert [done[:3] for done in hands.taten() if done[0] == "left_click"] == [
        ("left_click", *AFTER)
    ]


def test_a_button_that_is_switched_off_by_now_is_not_hit() -> None:
    hands = OneButton(enabled=False)
    click_the_button(hands)
    assert not [done for done in hands.taten() if done[0] == "left_click"]
