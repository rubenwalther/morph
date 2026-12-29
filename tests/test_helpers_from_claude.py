"""Claude sends browser helpers out: from the tool `schwarm` through the main program to their
leader."""

import inspect
import sys
import threading
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as stand_ins  # noqa: E402

from morph.common import configuration  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.core.orchestrator import Morph  # noqa: E402
from morph.helpers import swarm  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

TWO_PARTS = [
    {"titel": "A", "auftrag": "Preis bei A"},
    {"titel": "B", "auftrag": "Preis bei B", "start_url": "https://b.example"},
]


class Leader:
    """Takes the task like the real leader and starts no browser."""

    def __init__(self) -> None:
        self.got: dict = {}

    def run(self, *args: object, **options: object) -> types.SimpleNamespace:
        real = inspect.signature(swarm.Leader.run).bind(self, *args, **options)
        self.got = real.arguments
        return types.SimpleNamespace(
            kind="fertig", parts=[], seconds=1.0, usd=0.0, for_claude=lambda: "gefunden"
        )


def tools_with_main_program() -> tuple[Toolbox, Leader]:
    config, leader = configuration.read(), Leader()
    morph = object.__new__(Morph)
    morph.config, morph.way, morph._swarm_leader = config, "api", leader
    morph.client = object()  # there is a key for the API
    tools = Toolbox(
        stand_ins.Haende(),
        stand_ins.Augen(),
        stand_ins.Buehne(),
        stand_ins.Mund(),
        stand_ins.Freigabe(),
        config.rules,
        EventLog(None),
        stand_ins.stoppknopf(),
    )
    tools.new_image()
    tools.brain.run_helpers = morph.run_helpers
    return tools, leader


def test_claude_sends_helpers_out_with_parts_of_its_own() -> None:
    tools, leader = tools_with_main_program()
    answer = tools.run_round(
        [stand_ins.ruf("schwarm", auftrag="Vergleiche A und B", teile=TWO_PARTS, behalten=True)]
    )
    assert not answer[0].get("is_error"), answer[0]["content"]
    assert "gefunden" in answer[0]["content"]
    assert (leader.got["task"], leader.got["helpers"]) == ("Vergleiche A und B", 2)
    assert [part.task for part in leader.got["parts"]] == ["Preis bei A", "Preis bei B"]
    assert leader.got["keep_open"] is True


def test_without_a_wish_the_windows_close_again() -> None:
    tools, leader = tools_with_main_program()
    tools.run_round([stand_ins.ruf("schwarm", auftrag="Vergleiche A und B", teile=TWO_PARTS)])
    assert leader.got["keep_open"] is False


def test_a_card_that_has_to_wait_reaches_the_main_program() -> None:
    """Both sides have to use the same names: for a while they did not, and everything for which a
    helper's card has to wait ended in an error instead of a question.
    """
    config, asked = configuration.read(), []

    def ask(*args: object, **options: object) -> bool:
        real = inspect.signature(Morph._ask_for_helper).bind(None, *args, **options)
        asked.append(real.arguments)
        return True

    leader = swarm.Leader(
        lambda: None, config, None, config.rules, threading.Event(), EventLog(None), ask=ask
    )
    assert leader._ask_user(1, "Klick auf «Löschen»", "shop.example", "löscht etwas", True)
    assert asked[0]["must_wait"] is True
    assert leader._ask_user(1, "Klick auf «Weiter»", "shop.example", "Formular")
    assert "must_wait" not in asked[1]
