"""Calculates curves from an expression in x ("x^2 - 2", "sin(x)/x"): Claude writes twelve
characters instead of forty points, which is most of the waiting time for a graph. Likewise
surfaces from one in x and y (height_over_plane). Never eval: only numbers, the names, the basic
operations and a fixed list of functions.
"""

from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Callable
from functools import lru_cache
from itertools import groupby
from typing import Any

import numpy as np

FUNCTIONS: dict[str, Callable] = {
    n: getattr(math, n)
    for n in ("sin", "cos", "tan", "exp", "sqrt", "atan", "sinh", "cosh", "tanh")
} | {"log": math.log, "ln": math.log, "abs": abs}
CONSTANTS = {"pi": math.pi, "π": math.pi, "e": math.e}
OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
SAMPLES = 81
# the same ones for many places at once
ARRAY_FUNCTIONS: dict[str, Callable] = {
    n: getattr(np, n) for n in ("sin", "cos", "tan", "exp", "sqrt", "sinh", "cosh", "tanh")
} | {"atan": np.arctan, "log": np.log, "ln": np.log, "abs": np.abs}
HUGE = 1e9  # above this there is nothing left to tell apart on the screen


class ExpressionError(ValueError):
    pass


def _compile(
    node: ast.AST, names: tuple[str, ...] = ("x",), functions: dict[str, Callable] = FUNCTIONS
) -> Callable[..., Any]:
    """Turns the checked tree into a function of x (or x and y). Everything unknown is an error."""
    if isinstance(node, ast.Expression):
        return _compile(node.body, names, functions)
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, (int, float))
        and not isinstance(node.value, bool)
    ):
        value = float(node.value)  # floats: 9**9**9 overflows instead of keeping the computer busy
        return lambda *arguments: value
    if isinstance(node, ast.Name):
        if node.id in names:
            index = names.index(node.id)
            return lambda *arguments: arguments[index]
        if node.id in CONSTANTS:
            constant = CONSTANTS[node.id]
            return lambda *arguments: constant
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner, sign = (
            _compile(node.operand, names, functions),
            -1.0 if isinstance(node.op, ast.USub) else 1.0,
        )
        return lambda *arguments: sign * inner(*arguments)
    if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
        left, right, operation = (
            _compile(node.left, names, functions),
            _compile(node.right, names, functions),
            OPERATORS[type(node.op)],
        )
        return lambda *arguments: operation(left(*arguments), right(*arguments))
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in functions
        and len(node.args) == 1
        and not node.keywords
    ):
        function, inner = functions[node.func.id], _compile(node.args[0], names, functions)
        return lambda *arguments: function(inner(*arguments))
    raise ExpressionError(f"nur {', '.join(names)}, Zahlen, + - * / ^ und " + ", ".join(FUNCTIONS))


def _read(
    expression: str, names: tuple[str, ...] = ("x",), functions: dict[str, Callable] = FUNCTIONS
) -> Callable[..., Any]:
    """An expression as people write it ("2x²"), as a function."""
    text = (
        expression.strip()
        .replace("^", "**")
        .replace("·", "*")
        .replace("−", "-")
        .replace("²", "**2")
        .replace("³", "**3")
    )
    # 2x, 3sin(x), 2(x+1); 1e-3 stays a number
    text = re.sub(r"(?<![\w.])((?>\d+(?:\.\d+)?(?:[eE][+-]?\d+)?))\s*(?=[A-Za-zπ(])", r"\1*", text)
    text = re.sub(r"\)\s*(?=[A-Za-zπ\d(])", ")*", text)
    text = re.sub(rf"\b({'|'.join(names)})\s*(?=\()", r"\1*", text)
    if len(names) > 1:
        # xy
        text = re.sub(rf"\b[{''.join(names)}]{{2,3}}\b", lambda match: "*".join(match[0]), text)
    try:
        return _compile(ast.parse(text, mode="eval"), names, functions)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as error:
        raise (
            error
            if isinstance(error, ExpressionError)
            else ExpressionError(f"'{expression[:30]}' ist kein Ausdruck in {' und '.join(names)}")
        ) from None


def height_over_plane(expression: str) -> Callable[[Any, Any], Any]:
    """The height over a plane as a function of x and y, for many places at once (numpy).

    Where it is not defined it gives nan. r is the distance from the middle.
    """
    if not expression.strip() or len(expression) > 400:
        raise ExpressionError("ausdruck in x und y mit höchstens 400 Zeichen")
    alone = r"(?<![A-Za-z_]){}(?![A-Za-z_])"
    # in the model the second direction of the plane is called z
    if re.search(alone.format("z"), expression) and not re.search(alone.format("y"), expression):
        expression = re.sub(alone.format("z"), "y", expression)
    function = _read(expression, ("x", "y", "r"), ARRAY_FUNCTIONS)

    def height(x: Any, y: Any) -> Any:
        x, y = np.asarray(x, float), np.asarray(y, float)

        def compute(x: Any, y: Any) -> Any:
            return np.array(np.broadcast_to(function(x, y, np.hypot(x, y)), x.shape), float)

        with np.errstate(all="ignore"):
            try:
                result = compute(x, y)
                # sin(r)/r in the middle: right beside it the value exists
                if np.isnan(result).any():
                    result = np.where(np.isnan(result), compute(x + 1e-7, y + 1.3e-7), result)
            except (ArithmeticError, ValueError, TypeError):
                return np.full(x.shape, np.nan)
        # finite at a pole, where there is no value it stays nan
        return np.clip(result, -HUGE, HUGE)

    return height


def _value_at(function: Callable[..., Any], x: float) -> float | None:
    """The value at one place; None: there is nothing here."""
    try:
        y = function(x)
    except (ArithmeticError, ValueError, TypeError):
        return None
    return y if isinstance(y, float) and y == y else None


def _poles(function: Callable[..., Any], xs: list, points: list) -> dict[int, float]:
    """{i: x}: between place i and the next one the curve goes to infinity at x.

    Only a look from close up shows that, not the height of the points that happen to lie beside it:
    to a peak that ends every zooming in adds less, at a pole it does not stop.
    """
    poles, ys = {}, sorted(point[1] for point in points if point)
    middle = ys[len(ys) // 2]
    for i, point in enumerate(points):
        beside = [*points[max(i - 1, 0) : i], *points[i + 1 : i + 2]]
        for sign in (1, -1):
            if (
                point is None
                or any(other and sign * other[1] > sign * point[1] for other in beside)
                or all(other and other[1] == point[1] for other in beside)
            ):
                continue  # only where it is highest or lowest can it go on beside it
            left, right, x, heights = (
                xs[max(i - 1, 0)],
                xs[min(i + 1, len(xs) - 1)],
                point[0],
                [sign * point[1]],
            )
            while len(heights) < 12 and heights[-1] < HUGE:
                nearby = [
                    (sign * y, other)
                    for other in (left + (right - left) * j / 20 for j in range(21))
                    if (y := _value_at(function, other)) is not None
                ]
                height, x = max([(heights[-1], x), *nearby])
                heights.append(height)
                left, right = (
                    max(left, x - (right - left) / 20),
                    min(right, x + (right - left) / 20),
                )
            if heights[-1] >= HUGE or heights[-1] - heights[-4] > 1e-3 * abs(
                heights[-1] - sign * middle
            ) + 1e-9 * abs(heights[-1]):
                poles[i if x > point[0] else i - 1] = x
    return poles


@lru_cache(maxsize=64)  # the limits and the pieces of a graph come from the same points
def _sampled(expression: str, start: float, stop: float, count: int) -> tuple:
    """(function, points; None: there is nothing here, poles)."""
    text = expression.strip()
    if (
        not text
        or len(text) > 80
        or not (abs(start) < HUGE and abs(stop) < HUGE)
        or stop - start < 1e-9
    ):
        raise ExpressionError("ausdruck in x mit höchstens 80 Zeichen, von kleiner als bis")
    function, xs = _read(text), [start + (stop - start) * i / (count - 1) for i in range(count)]
    points = [
        (x, y) if (y := _value_at(function, x)) is not None and abs(y) < HUGE else None for x in xs
    ]
    if sum(point is not None for point in points) < 2:
        raise ExpressionError(
            f"'{expression[:30]}' ist zwischen {start:g} und {stop:g} nicht definiert"
        )
    return function, points, _poles(function, xs, points)


def visible_range(
    expression: str, start: float, stop: float, count: int = SAMPLES
) -> tuple[float, float]:
    """From where to where the curve goes in height.

    All of it where it ends; only a part of the way if it goes to infinity or is far higher than
    elsewhere at its beginning or end.
    """
    _, points, poles = _sampled(expression, start, stop, count)
    ys = sorted(point[1] for point in points if point)
    bottom, top = ys[len(ys) // 10], ys[-1 - len(ys) // 10]
    spread = top - bottom
    margin = 1.5 * spread or max(1.0, abs(top))
    low, high = bottom - margin, top + margin
    for sign, typical, limit in ((-1, bottom, low), (1, top, high)):
        for is_beyond, run in groupby(
            range(count),
            lambda indexes: (
                points[indexes] is not None and sign * points[indexes][1] > sign * limit
            ),
        ):
            indexes = list(run)
            if not is_beyond or any(j in poles for j in (indexes[0] - 1, *indexes)):
                continue  # what runs into a pole ends nowhere
            y, peak = max((sign * points[j][1], j) for j in indexes)
            if peak not in (0, count - 1) or y - sign * typical <= 25 * spread:
                low, high = min(low, sign * y), max(high, sign * y)
    return max(low, ys[0]), min(high, ys[-1])


def _branch(
    function: Callable[..., Any], point: tuple, pole: float, low: float, high: float, near: float
) -> list:
    """From a point on towards the pole, exactly up to the edge of what is visible.

    near: what is closer to the pole is the same line on the screen.
    """
    found: list = []
    x, y = point
    while abs(x - pole) > near and (y2 := _value_at(function, x2 := (x + pole) / 2)) is not None:
        if not low <= y2 <= high:
            limit = high if y2 > high else low
            return found if y == limit else [*found, (x + (limit - y) / (y2 - y) * (x2 - x), limit)]
        x, y = x2, y2
        found.append((x, y))
    y = _value_at(function, pole + (point[0] - pole) * 1e-9)
    return found if y is None or low <= y <= high else [*found, (pole, high if y > high else low)]


def curve(
    expression: str,
    start: float,
    stop: float,
    count: int = SAMPLES,
    field: tuple[float, float] | None = None,
) -> list[list[list[float]]]:
    """The curve in pieces.

    Where it is not defined or goes to infinity, one piece ends and a new one begins: a line never
    connects the two branches of 1/x. field: the graph reaches this far in height because of the
    other curves and marks, no piece is missing within it.
    """
    (function, points, poles), (low, high) = (
        _sampled(expression, start, stop, count),
        visible_range(expression, start, stop, count),
    )
    if field:
        low, high = min(low, field[0]), max(high, field[1])

    def is_visible(point: tuple | None) -> bool:
        return point is not None and low <= point[1] <= high

    def towards_pole(begin: tuple | None, pole: float) -> list:
        if begin is None or not is_visible(begin):
            return []
        return _branch(function, begin, pole, low, high, (stop - start) / 2000)

    pieces: list[list] = []
    piece: list = []
    previous: tuple | None = None
    for i, point in enumerate([*points, None]):
        if i - 1 in poles:
            pieces.append(piece + towards_pole(previous, poles[i - 1]))
            piece = towards_pole(point, poles[i - 1])[::-1]
        # exactly up to the edge of what is visible
        elif (
            previous is not None and point is not None and is_visible(point) != is_visible(previous)
        ):
            limit = high if max(point[1], previous[1]) > high else low
            share = (limit - previous[1]) / (point[1] - previous[1])
            piece.append((previous[0] + share * (point[0] - previous[0]), limit))
        if is_visible(point):
            piece.append(point)
        else:
            pieces.append(piece)
            piece = []
        previous = point
    return [
        [[round(x, 6), round(y, 6)] for x, y in segment] for segment in pieces if len(segment) > 1
    ]
