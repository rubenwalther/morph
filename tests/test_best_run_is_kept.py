"""Whatever happens after the best run of a reflex, its program is kept.

The game is an aim trainer like the one of Human Benchmark: a button for a new round, a target to
begin, 30 targets, and at the end the time per target. Less is better there.
"""

import random
import types

import numpy as np
import pytest
import spielwelt

from morph.reflex import reflexes

FIELD = [{"name": "field", "art": "stelle", "x": 110, "y": 100, "x2": 1090, "y2": 740}]
AGAIN = {"x": 600, "y": 700}
TARGETS = 30


class AimTrainer(spielwelt.Welt):
    titel_ = "Aim Trainer - Google Chrome"

    def __init__(self) -> None:
        super().__init__()
        self.chance = random.Random(1)
        self.phase, self.left, self.begun = "ready", TARGETS, 0.0
        self.shown: list[int] = []  # what stood on the screen after each game: ms per target
        self._next_target()

    def _next_target(self):
        self.target = self.chance.randrange(80, 900), self.chance.randrange(100, 560)

    def clicked(self, x, y):
        if self.phase == "over":
            if abs(x - (AGAIN["x"] - 100)) < 60 and abs(y - (AGAIN["y"] - 50)) < 20:
                self.phase, self.left = "ready", TARGETS
                self._next_target()
            return
        if max(abs(x - self.target[0]), abs(y - self.target[1])) > 24:
            return
        if self.phase == "ready":
            self.phase, self.begun = "running", self.clock()
        else:
            self.left -= 1
            if not self.left:
                self.phase = "over"
                self.shown.append(round((self.clock() - self.begun) / TARGETS * 1000))
                return
        self._next_target()

    def target_at(self, x, y):
        on_button = self.phase == "over" and abs(x - AGAIN["x"]) < 60 and abs(y - AGAIN["y"]) < 20
        if on_button:
            return spielwelt.Target(self.prozess_, self.titel_, "Try again", "button")
        return super().target_at(x, y)

    def bild(self):
        image = np.full((700, 1000, 3), (43, 135, 209), np.uint8)
        if self.phase == "over":
            image[630:670, 440:560] = (255, 209, 84)
        else:
            x, y = self.target
            image[y - 24 : y + 24, x - 24 : x + 24] = (149, 195, 232)
        return image


def program(pause, name):
    return f"""# {name}
n = 0
while n < {TARGETS + 1}:
    f = flecken("field", (149, 195, 232))
    if f:
        klick(f[0])
        n = n + 1
        warte({pause})
    else:
        warte(0.01)"""


SLOW, FAST, OTHER = program(0.085, "slow"), program(0.06, "fast"), program(0.11, "other")


class Player:
    """Claude at the tool `reflex`, in one task or several."""

    def __init__(self, path) -> None:
        self.path, self.game, self.ms = path, AimTrainer(), 0
        self.starts_anew()

    def starts_anew(self):
        """Morph was ended without a goodbye and starts again."""
        self.known = reflexes.Reflexes(self.path, lambda: self.game, lambda message: None)
        self.known.explores = False
        self.tool = reflexes.ReflexTool(spielwelt.werkzeuge(self.game), self.known)

    def does(self, what, source="", name="Aim Trainer", **more):
        if what in ("ueben", "sofort"):
            more |= {"felder": FIELD, "start": AGAIN, "hoechstens_s": 30}
        games = len(self.game.shown)
        text = self.tool.do(what, name, programm=source, **more)
        self.ms = self.game.shown[-1] if len(self.game.shown) > games else 0
        return text

    def tells_the_result(self, sign=-1, name="Aim Trainer"):
        """Less time is better, so Claude is asked to give a negative number."""
        return self.tool.do("ergebnis", name, ergebnis=sign * self.ms)

    def ends_the_task(self):
        self.known.after_task()

    def keeps(self, name="Aim Trainer"):
        reflex = self.known.find(name)
        return None if reflex is None else reflex["programm"].split("\n")[0][2:]

    def knows_the_slow_one(self):
        self.does("ueben", SLOW)
        self.tells_the_result()
        self.ends_the_task()
        assert self.keeps() == "slow"


@pytest.fixture
def player(tmp_path):
    return Player(tmp_path / "reflexe.json")


def test_two_programs_in_one_task(player):
    player.does("ueben", SLOW)
    slow = player.ms
    player.tells_the_result()
    player.does("ueben", FAST)
    assert 0 < player.ms < slow
    player.tells_the_result()
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_a_known_reflex_is_repeated_and_then_beaten(player):
    player.knows_the_slow_one()
    player.does("ueben")
    player.tells_the_result()
    player.does("ueben", FAST)
    player.tells_the_result()
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_a_known_reflex_is_beaten_at_once(player):
    player.knows_the_slow_one()
    player.does("ueben", FAST)
    if player.keeps() != "fast":
        player.does("ueben", FAST)
    player.tells_the_result()
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_a_run_without_practising_comes_after_the_best_one(player):
    player.does("ueben", SLOW)
    player.tells_the_result()
    player.does("ueben", FAST)
    player.tells_the_result()
    player.does("sofort", OTHER)
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_the_stored_one_is_shown_after_the_best_one(player):
    player.knows_the_slow_one()
    player.does("ueben", FAST)
    player.does("ueben", FAST)
    player.tells_the_result()
    player.does("laufen")
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_practising_goes_on_under_another_name(player):
    player.does("ueben", FAST)
    player.tells_the_result()
    player.does("ueben", OTHER, name="Aim Trainer faster")
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_claude_gives_the_time_as_a_positive_number(player):
    player.does("ueben", SLOW, einheit="ms")
    player.tells_the_result(+1)
    player.does("ueben", FAST)
    player.tells_the_result(+1)
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_without_a_unit_claude_is_asked_whether_less_is_better(player):
    player.does("ueben", SLOW)
    assert "weniger besser" in player.tells_the_result(+1)


@pytest.mark.parametrize("where", ["ueben", "ergebnis"])
def test_the_unit_that_comes_only_with_the_second_round_counts_for_the_first_too(player, where):
    """It asks for the unit itself after the first round. Then 96 must not beat 71 ms."""
    player.does("ueben", SLOW)
    slow = player.ms
    player.tells_the_result(+1)
    player.does("ueben", FAST, **({"einheit": "ms"} if where == "ueben" else {}))
    unit = {"einheit": "ms"} if where == "ergebnis" else {}
    text = player.tool.do("ergebnis", "Aim Trainer", ergebnis=player.ms, **unit)
    assert "Versuch 2 ist der beste" in text
    player.does("ueben", OTHER)  # and from now on without the unit as well
    assert "Versuch 2 ist der beste" in player.tells_the_result(+1)
    player.ends_the_task()
    assert player.keeps() == "fast" and player.known.find("Aim Trainer")["zuerst"] == -slow


def test_a_time_that_was_stored_as_a_positive_number_can_be_beaten(player):
    player.does("ueben", SLOW)
    player.tells_the_result(+1)
    player.ends_the_task()
    assert player.known.find("Aim Trainer")["ergebnis"] > 0
    player.does("sofort", FAST)
    player.tool.do("ergebnis", "Aim Trainer", ergebnis=player.ms, einheit="ms")
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_points_that_were_stored_with_their_unit_do_not_become_a_time(player):
    player.does("ueben", SLOW, einheit="Punkte")
    player.tells_the_result(+1)
    player.ends_the_task()
    before = player.known.find("Aim Trainer")["ergebnis"]
    player.does("sofort", OTHER)
    player.tool.do("ergebnis", "Aim Trainer", ergebnis=player.ms, einheit="ms")
    assert player.known.find("Aim Trainer")["ergebnis"] == before > 0


@pytest.mark.parametrize(
    ("points", "at_start", "unit", "result"),
    [(71, 0, "ms", -71), (71, 96, "ms", -71), (71, 0, "", 71), (71, 40, "Punkte", 31)],
)
def test_what_it_reads_itself_counts_downwards_for_a_time_too(points, at_start, unit, result):
    outcome = types.SimpleNamespace(points=points, at_start=at_start)
    assert reflexes._result_read(outcome, unit) == result


def test_seconds_can_also_be_how_long_one_survived():
    assert reflexes._is_reaction_time("ms je Ziel") and reflexes._is_reaction_time("Millisekunden")
    assert not reflexes._is_reaction_time("Sekunden") and not reflexes._is_reaction_time("Punkte")


def test_morph_ends_before_the_task_does(player):
    player.does("ueben", SLOW)
    player.tells_the_result()
    player.does("ueben", FAST)
    player.tells_the_result()
    player.starts_anew()
    assert player.keeps() == "fast"


def test_it_starts_a_new_round_itself_when_the_last_one_still_shows(player):
    player.knows_the_slow_one()
    assert player.game.phase == "over"
    player.does("laufen")
    assert player.ms


def test_three_runs_without_practising(player):
    for source in (SLOW, FAST, OTHER):
        player.does("sofort", source)
        player.tells_the_result()
    player.ends_the_task()
    assert player.keeps() == "fast"


def test_the_first_value_is_that_of_the_first_round_and_not_of_an_interim_state(player):
    player.does("ueben", SLOW, einheit="ms")
    slow = player.ms
    player.tells_the_result()
    player.does("ueben", FAST)
    player.tells_the_result()
    player.ends_the_task()
    reflex = player.known.find("Aim Trainer")
    assert (reflex["zuerst"], reflex["jetzt"]) == (-slow, -player.ms)
