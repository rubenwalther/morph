"""The dials of a reflex: numbers that Morph turns itself without asking Claude every time.

The program says `abstand = stell("abstand", 120, 40, 300)`: name, value, from, to. After a round
Morph plays short stretches, alternately with the best and with a new value, and compares every new
one only with its neighbours before and after: if the game itself gets harder or easier, that hits
both equally. There is chance in every game, so a value only holds once it has won twice. It is
clearly worse after one time. This is only the search; playing, measuring and showing is up to the
core (reflexes.Reflexes.tune).
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any

MAX_DIALS = 6
# by this much of the range it turns first; it does not search more finely than that
STEP, SMALLEST = 0.25, 0.05
# a new one has to be better by this much of the best so that it is no chance, and worse by this
# much so that once is enough
CLEAR = 0.12


@dataclass(frozen=True)
class Dial:
    name: str
    value: float
    low: float
    high: float
    line: int  # where the value is in the program: line from 1, start and end in bytes
    start: int
    end: int

    @property
    def is_whole(self) -> bool:
        return all(type(value) is int for value in (self.value, self.low, self.high))

    def fitting(self, value: float) -> float:
        value = min(max(value, self.low), self.high)
        return round(value) if self.is_whole else float(f"{value:.4g}")


def _number(node: Any) -> Any:
    """The number that is written there; None: it is something else."""
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        return None if (number := _number(node.operand)) is None else -number
    return (
        node.value if isinstance(node, ast.Constant) and type(node.value) in (int, float) else None
    )


def dials(source: str) -> list[Dial]:
    """What can be turned in this program: each with a fixed name, a fixed value and a range.

    If a name is there twice, neither counts: then nobody would know which one.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    found: dict[str, Dial | None] = {}
    for node in sorted(
        (
            node
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "stell"
        ),
        key=lambda node: (node.lineno, node.col_offset),
    ):
        if (
            len(node.args) != 4
            or not isinstance(node.args[0], ast.Constant)
            or type(node.args[0].value) is not str
        ):
            continue
        name, value, low, high = (
            node.args[0].value,
            *(_number(argument) for argument in node.args[1:]),
        )
        node_of_value = node.args[1]
        is_good = (
            None not in (value, low, high)
            and low < high
            and low <= value <= high
            and node_of_value.lineno == node_of_value.end_lineno
        )
        found[name] = (
            Dial(
                name,
                value,
                low,
                high,
                node_of_value.lineno,
                node_of_value.col_offset,
                node_of_value.end_col_offset or 0,
            )
            if is_good and name not in found
            else None
        )
    return [dial for dial in found.values() if dial is not None][:MAX_DIALS]


def with_values(source: str, values: dict[str, float]) -> str:
    """The same program with these values."""
    lines = source.split("\n")
    for dial in sorted(dials(source), key=lambda dial: (-dial.line, -dial.start)):
        if dial.name in values:
            line_bytes = lines[dial.line - 1].encode()
            lines[dial.line - 1] = (
                line_bytes[: dial.start]
                + f"{values[dial.name]:g}".encode()
                + line_bytes[dial.end :]
            ).decode()
    return "\n".join(lines)


class Search:
    """Which value is next, and what holds?

    `next_values()` gives the values for the next stretch, `measured(gain)` takes what it brought.
    It knows nothing about what is measured; more is better.
    """

    def __init__(self, dials: list[Dial], tried: set | None = None) -> None:
        # values: the best so far
        self.dials, self.values = (
            {dial.name: dial for dial in dials},
            {dial.name: dial.value for dial in dials},
        )
        self.steps = dict.fromkeys(self.dials, STEP)
        # (name, value, the other values) that have been tried already
        self.tried = tried if tried is not None else set()
        self.open = [(name, direction) for name in self.dials for direction in (1, -1)]
        self.candidate: Any = None  # (name, value, direction)
        self.base: list[float] = []  # the last two stretches with the best
        # what the candidate has brought so far, each with the stretch of the best before it
        self.news: list[float] = []
        # results: (name, old value, new value, holds, old average, new average)
        self.turn = "basis"
        self.results: list[tuple[str, float, float, bool, float, float]] = []
        self._pairs: list[tuple[float, float]] = []

    def _take(self) -> bool:
        """The next candidate. False: there is none left that is worth it."""
        while self.open:
            name, direction = self.open.pop(0)
            dial, now = self.dials[name], self.values[name]
            value = dial.fitting(now + direction * self.steps[name] * (dial.high - dial.low))
            mark = (
                name,
                value,
                tuple(
                    sorted(
                        (other, its_value)
                        for other, its_value in self.values.items()
                        if other != name
                    )
                ),
            )
            if value != now and mark not in self.tried:
                self.tried.add(mark)
                self.candidate, self._pairs = (name, value, direction), []
                return True
        if finer := [
            name
            for name in self.dials
            if self.steps[name] / 2 >= SMALLEST
            and (self.dials[name].high - self.dials[name].low > 2 or not self.dials[name].is_whole)
        ]:
            for name in finer:
                self.steps[name] /= 2
            self.open = [(name, direction) for name in finer for direction in (1, -1)]
            return self._take()
        return False

    def next_values(self) -> dict[str, float] | None:
        """The values for the next stretch; None: there is nothing left to try."""
        if self.turn == "basis":
            return dict(self.values)
        if self.candidate is None and not self._take():
            return None
        return self.values | {self.candidate[0]: self.candidate[1]}

    def measured(self, gain: float) -> None:
        if self.turn == "basis":
            self.base = [*self.base, gain][-2:]
            self.turn = "neu"
            # the candidate ran between two stretches of the best: that is what it is compared with
            if self.news:
                self._pairs.append((sum(self.base) / len(self.base), self.news.pop()))
                self._decide()
            return
        self.news.append(gain)
        self.turn = "basis"
        # clearly worse: not another stretch for it
        if (
            gain < self.base[-1] - 2 * CLEAR * max(abs(self.base[-1]), 1e-9) - 1e-9
            and not self._pairs
        ):
            self._pairs.append((self.base[-1], self.news.pop()))
            self.turn = "neu"
            self._decide()

    def _decide(self) -> None:
        name, value, direction = self.candidate
        wins = sum(new_gain > base + CLEAR * max(abs(base), 1e-9) for base, new_gain in self._pairs)
        old, new = (sum(pair[i] for pair in self._pairs) / len(self._pairs) for i in (0, 1))
        if wins >= 2:
            self.results.append((name, self.values[name], value, True, old, new))
            self.values[name] = value
            # on in the same direction as long as it gets better
            self.open.insert(0, (name, direction))
            self.base = [new]
            self.candidate = None
        elif len(self._pairs) - wins >= (1 if wins == 0 else 2):
            self.results.append((name, self.values[name], value, False, old, new))
            self.candidate = None
