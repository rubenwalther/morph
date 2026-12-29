"""Was that better, or only luck? Whoever steers something gets 3 points once and 9 once with
exactly the same program.

A round is one or several games. Two things can be counted in them: how often it lost and how much
it collected in the time played. If two versions were equally good, both would be spread over them
according to the time played. Only what differs from that as much as it would hardly happen by
itself once in a hundred times counts as a difference. Rounds with the same program count together:
the more it plays, the smaller the differences it sees.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from statistics import median
from typing import Any

RARE = 0.01  # this rarely may it happen by itself, for each of the two counts
# this good on average is enough for the newer of two versions that cannot be told apart to hold:
# after all it was changed for a reason
ALMOST = 0.8


def measure(round_: Any) -> str:
    """What a game is worth: stand (the number the game shows), ziele (counted itself), s (how long
    it lasted); empty: there are no games here.
    """
    game = round_.games[0] if round_.games else None
    return (
        ""
        if game is None
        else "stand"
        if "stand" in game
        else "ziele"
        if game.get("ziele") is not None
        else "s"
        if round_.did_steer
        else ""
    )


def comparable(one: Any, other: Any) -> bool:
    return bool(measure(one)) and measure(one) == measure(other)


def _unit(rounds: Iterable) -> float:
    """The display grows in steps this large: a hundred points for a coin are one event, not a
    hundred.
    """
    steps = [
        after - before
        for round_ in rounds
        for (_, before), (_, after) in zip(round_.curve, round_.curve[1:], strict=False)
        if after > before
    ]
    return max(median(steps), 1e-9) if steps else 1.0


def _totals(rounds: Iterable, what: str, unit: float) -> tuple[float, int, int]:
    """(seconds played, games lost, collected)"""
    games = [game for round_ in rounds for game in round_.games]
    return (
        sum(max(game["s"], 0.1) for game in games),
        sum(bool(game["warum"]) for game in games),
        round(sum(game[what] for game in games) / unit) if what != "s" else 0,
    )


def _at_least(count: int, total: int, chance: float) -> float:
    """How likely is it that of n that fall here with chance p at least k do so?"""
    if count <= 0:
        return 1.0
    if total > 3000:  # this many: the bell curve is enough
        return 0.5 * math.erfc(
            (count - 0.5 - total * chance) / math.sqrt(2 * total * chance * (1 - chance))
        )
    log_chance, log_rest = math.log(chance), math.log1p(-chance)
    return min(
        1.0,
        sum(
            math.exp(
                math.lgamma(total + 1)
                - math.lgamma(i + 1)
                - math.lgamma(total - i + 1)
                + i * log_chance
                + (total - i) * log_rest
            )
            for i in range(count, total + 1)
        ),
    )


def average(rounds: list) -> float:
    """The average per game over all these rounds."""
    from .reflex_steering import average

    what = measure(rounds[0])
    return average(
        [game for round_ in rounds for game in round_.games], what, 1 if what != "stand" else 2
    )


def clearly_better(better: list, worse: list) -> bool:
    """Are the rounds in better better than those in worse, and by more than chance explains?"""
    what = measure(better[0])
    if average(better) <= average(worse):
        return False
    unit = _unit([*better, *worse]) if what == "stand" else 1.0
    (better_s, better_lost, better_got), (worse_s, worse_lost, worse_got) = (
        _totals(better, what, unit),
        _totals(worse, what, unit),
    )
    share = better_s / (better_s + worse_s)
    lost_less, got_more = (
        _at_least(worse_lost, better_lost + worse_lost, 1 - share),
        _at_least(better_got, better_got + worse_got, share),
    )
    lost_more, got_less = (
        _at_least(better_lost, better_lost + worse_lost, share),
        _at_least(worse_got, better_got + worse_got, 1 - share),
    )
    return min(lost_less, got_more) < RARE and min(lost_more, got_less) >= RARE
