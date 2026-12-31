"""The language of the reflexes: a narrow selection of Python, calculated here by our own code.
Claude writes in it what is too fast to think about every time.

No foreign code ever runs. `ast` only reads the text; what is allowed is put together piece by piece
from finished functions of this file, everything else is an error with its line before anything
runs. That is why there is no exec, no eval, no import, no getattr on values and no names of Python
here. What a program can do is entirely in three lists: COMMANDS (calculating), METHODS (on lists,
dictionaries and text) and the senses and hands that reflexes.py passes in at the start.

Values are numbers, text, true or false, None, lists, tuples, dictionaries and ranges, never a
function or an object of Python. Limits per image (until the next warte): steps, calculating time
and newly used space; in addition, how much is kept across the images and how much memory Morph
really needs more since the start.

So that "Stopp" takes effect whatever it is calculating: every line, every pass and every key= has a
price according to what is in it (_price), and what gets more expensive with length pays by length.
So it checks after SLICE steps at the latest. What Python calculates in one piece even holds up the
thread that watches for the stop: that is why it is limited beforehand (huge numbers, long
sequences, long texts when sorting). Only a checked copy goes to a sense or a hand, and back as well
(_copy).
"""

from __future__ import annotations

import ast
import functools
import io
import math
import os
import re
import sys
import time
import tokenize
from collections.abc import Callable
from itertools import islice
from typing import Any

# source text: characters, lines, words per statement, brackets inside each other
MAX_CHARACTERS, MAX_LINES, MAX_WORDS, MAX_DEPTH = 14000, 500, 2000, 14
BIG = 2**53  # no number gets larger
LONG, MAX_TEXT = 20000, 2000  # this many entries has a sequence, this many characters a text
# this long at most is a text in a tuple that it searches for, sorts or takes as a key; this many
# entries has one that it sorts by size
SHORT, SORTS = 40, 16
DEEP = 40  # this often at most a function calls itself
# this many arguments has a function; this many calls deep every sense and every hand may still go
MAX_ARGUMENTS, HEADROOM = 12, 300
SLICE = 1500  # after this many steps it checks: stop? time up?
# per image; KEPT: what is still kept at the end of an image
MAX_STEPS, TIME_S, SPACE, KEPT = 24_000_000, 1.5, 3_000_000, 300_000
# this much more memory than at the start; this many bytes a unit of SPACE needs at most; this often
# it measures
HOLDS, PER_UNIT, MEASURES_S = 250_000_000, 128, 0.02


class ProgramError(Exception):
    """Something in the program is not right. A sentence for Claude, with the line."""

    def __init__(self, text: str, line: int = 0) -> None:
        super().__init__(text)
        self.text, self.line = text, line

    def __str__(self) -> str:
        return f"Zeile {self.line}: {self.text}" if self.line else self.text


class LimitError(ProgramError):
    """Calculated too much, kept too much, too deep: that does not get better in the next image."""


class CombinedError(ProgramError):
    """Everything that does not work in a text at once: otherwise every error would cost a round."""

    def __init__(self, errors: list[ProgramError]) -> None:
        self.errors = errors
        super().__init__(
            "; ".join(str(error) for error in errors[:8])
            + (f"; und {len(errors) - 8} weitere" if len(errors) > 8 else "")
        )


class _Empty:
    __slots__ = ()


EMPTY = _Empty()  # a name to which nothing has been assigned yet
NUMBER = frozenset({int, float, bool})
SIMPLE = frozenset({int, float, bool, str, type(None)})
SEQUENCE = frozenset({list, tuple})
BREAK, CONTINUE, RETURN = 1, 2, 3
_FROM_PYTHON = (
    TypeError,
    ValueError,
    IndexError,
    KeyError,
    ZeroDivisionError,
    OverflowError,
    RecursionError,
    MemoryError,
    AttributeError,
)
_FORMAT = re.compile(r"\.\d{1,2}f|0?\d{1,2}d?")
_KINDS = {
    int: "eine Zahl",
    float: "eine Zahl",
    bool: "True/False",
    str: "Text",
    type(None): "None",
    list: "eine Liste",
    tuple: "ein Tupel",
    dict: "ein Wörterbuch",
    range: "ein Bereich",
}


def _kind(value: Any) -> str:
    return _KINDS.get(type(value), "etwas ohne Wert")


# -- limits and values ----------------------------------------------------------------------------
@functools.cache
def _memory_counters() -> Any:
    """The structure is only built once: ctypes keeps every one that is pointed to for ever."""
    import ctypes

    class Counters(ctypes.Structure):  # PROCESS_MEMORY_COUNTERS_EX
        _fields_ = [("cb", ctypes.c_uint32), ("PageFaultCount", ctypes.c_uint32)] + [
            (name, ctypes.c_size_t)
            for name in (
                "PeakWorkingSetSize",
                "WorkingSetSize",
                "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage",
                "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage",
                "PagefileUsage",
                "PeakPagefileUsage",
                "PrivateUsage",
            )
        ]

    return Counters


def _memory_reader() -> Callable[[], int | None]:
    """Returns f() -> bytes that belong only to this process."""
    if sys.platform != "win32":
        page_size = os.sysconf("SC_PAGE_SIZE")

        def read() -> Any:
            with open("/proc/self/statm", "rb") as file:
                parts = file.read().split()
            return (int(parts[1]) - int(parts[2])) * page_size

        return read
    import ctypes

    Counters = _memory_counters()  # noqa: N806
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.argtypes, kernel32.GetCurrentProcess.restype = [], ctypes.c_void_p
    kernel32.K32GetProcessMemoryInfo.argtypes, kernel32.K32GetProcessMemoryInfo.restype = (
        [ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_uint32],
        ctypes.c_int,
    )
    this_process = kernel32.GetCurrentProcess()

    def read() -> Any:
        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        return (
            int(counters.PrivateUsage)
            if kernel32.K32GetProcessMemoryInfo(this_process, ctypes.byref(counters), counters.cb)
            else None
        )

    return read


_reader: Callable[[], int | None] | None = None


def memory_now() -> int | None:
    """How much memory does Morph need right now?

    None: that cannot be read here, then only SPACE and KEPT hold.
    """
    global _reader
    try:
        _reader = _reader or _memory_reader()
        return _reader() or None
    except (MemoryError, RecursionError):  # that was the program, not Windows
        raise
    except Exception:
        return None


class _Meter:
    """What a running program may still do. left[0]: steps until the next look at the clock."""

    def __init__(self) -> None:
        # frame: the names of every function that is running right now
        self.left: list[int] = [0]
        self.frames: list[list] = []
        self.since = 0.0
        self.outside_since: float | None = None
        self.check_stop, self.clock = (lambda: None), time.perf_counter
        self.begin()

    def begin(self, check_stop: Any = lambda: None, clock: Any = time.perf_counter) -> None:
        self.check_stop, self.clock, self.left[0] = check_stop, clock, SLICE
        self.frames.clear()
        self.images, self.total, self.longest, self.outside_since = 0, 0, 0.0, None
        self.space, self.used_before, self.measured_at, self.start = (
            SPACE,
            0,
            time.perf_counter(),
            memory_now(),
        )
        self.new_image()

    def new_image(self) -> None:
        now = self.clock()
        if self.images:
            # outside_since: since when it has been waiting instead of calculating
            self.longest = max(
                self.longest,
                (now if self.outside_since is None else self.outside_since) - self.since,
            )
        self.used_before += SPACE - self.space
        self.images, self.steps, self.space, self.since = self.images + 1, 0, SPACE, now

    def pulse(self) -> None:
        """Every SLICE steps and before every sense and every hand.

        In between is at most about a thousandth of a second, with the most expensive things a few
        hundredths.
        """
        steps = SLICE - self.left[0]
        self.steps, self.total, self.left[0] = self.steps + steps, self.total + steps, SLICE
        self.check_stop()  # raises if it is to stop
        self.measure()
        if self.steps > MAX_STEPS:
            raise LimitError(
                f"mehr als {MAX_STEPS} Schritte ohne warte(): eine Schleife, die nicht endet, "
                f"oder zu viel gerechnet"
            )
        if self.clock() - self.since > TIME_S:
            raise LimitError(
                f"rechnet länger als {TIME_S} s ohne warte(): eine Schleife, die nicht endet, "
                f"oder zu viel gerechnet"
            )

    def measure(self) -> None:
        """What does Morph really need more than at the start?

        SPACE only counts entries, and what is inside a function or in the middle of an expression
        nobody else sees. It was not more than the program can ever have used (then Morph loaded
        something itself), and if Morph gives something up, the new level holds.
        """
        now = time.perf_counter()
        if self.start is None or now - self.measured_at < MEASURES_S:
            return
        self.measured_at, memory = now, memory_now()
        if memory is None:
            return
        self.start = min(
            memory, max(self.start, memory - (self.used_before + SPACE - self.space) * PER_UNIT)
        )
        if memory - self.start > HOLDS:
            raise LimitError(
                f"das Programm hält zu viel im Speicher (über {HOLDS // 1_000_000} MB): alte "
                f"Einträge wegwerfen, weniger kopieren"
            )

    def cost(self, steps: int) -> None:
        self.left[0] -= steps
        if self.left[0] < 0:
            self.pulse()

    def use(self, entries: int) -> None:
        self.space -= entries + 4
        if self.space < 0:
            raise LimitError("zu viel Speicher in einem Bild: weniger kopieren")


def _checked_number(number: Any) -> Any:
    if -BIG < number < BIG:
        return number
    raise ProgramError("die Zahl wird zu gross")


def _size_of(text: str) -> int:
    """How much space a text uses: an image like 😀 needs four bytes per character."""
    return len(text) >> 3 if text.isascii() else len(text) >> 1


def _new(value: Any, meter: _Meter) -> Any:
    """A result that has just been made: only allowed kinds, never too long."""
    kind = type(value)
    if kind is int or kind is float:
        return _checked_number(value)
    if kind is bool or value is None:
        return value
    if kind is str:
        if len(value) > MAX_TEXT:
            raise ProgramError(f"Text länger als {MAX_TEXT} Zeichen")
        meter.use(_size_of(value))
        return value
    if kind in SEQUENCE or kind is dict:
        if len(value) > LONG:
            raise ProgramError(f"mehr als {LONG} Einträge")
        meter.use(len(value))
        return value
    raise ProgramError("das ergibt keinen Wert, mit dem man hier rechnen kann")


def _is_flat(value: Any) -> bool:
    """A number, a text or a short tuple of them, with short texts: then every comparison is done at
    once, whatever it is with. With long ones it would not be, and when sorting 300000 of them
    come in one piece.
    """
    return (
        type(value) in SIMPLE
        or type(value) in SEQUENCE
        and len(value) <= 64
        and all(
            type(entry) in SIMPLE and (type(entry) is not str or len(entry) <= SHORT)
            for entry in value
        )
    )


def _is_plain(value: Any) -> bool:
    """A sequence only of numbers and text, however long: Python compares two of them in one go."""
    return type(value) in SEQUENCE and SIMPLE.issuperset(map(type, value))


def _equal(one: Any, other: Any, meter: _Meter, depth: int = 0) -> bool:
    if type(one) in SIMPLE or type(other) in SIMPLE or type(one) is range:
        return bool(one == other)
    if type(one) is not type(other) or len(one) != len(other):
        return False
    meter.cost(1 + (len(one) >> 3))
    if _is_plain(one) or _is_plain(other):
        return bool(one == other)
    if depth > 6:
        raise ProgramError("zu tief verschachtelt zum Vergleichen")
    if type(one) is dict:
        return all(
            _has(key, other, meter) and _equal(value, other[key], meter, depth + 1)
            for key, value in one.items()
        )
    return all(_equal(x, y, meter, depth + 1) for x, y in zip(one, other, strict=False))


def _sortable(value: Any) -> Any:
    """For sorting and comparing with < and >: only numbers, short text or short flat sequences of
    them.
    """
    kind = type(value)
    if (
        kind in NUMBER
        or kind is str
        and len(value) <= 200
        or kind in SEQUENCE
        and len(value) <= SORTS
        and _is_flat(value)
    ):
        return value
    if kind is str or kind in SEQUENCE and _is_plain(value):
        raise ProgramError(
            f"der Grösse nach ordnen geht nur mit kurzem Text (bis 200 Zeichen) und kurzen Folgen "
            f"(bis {SORTS} Einträge, Text darin bis {SHORT} Zeichen)"
        )
    raise ProgramError(f"{_kind(value)} lässt sich nicht der Grösse nach ordnen")


def _all_sortable(items: Any, meter: _Meter) -> Any:
    """The same for a whole sequence. Only numbers: at once."""
    if type(items) is range or NUMBER.issuperset(map(type, items)):
        return items
    checked = []
    for item in items:
        meter.cost(3)
        checked.append(_sortable(item))
    return checked


def _key(value: Any) -> Any:
    if type(value) in SIMPLE or type(value) is tuple and _is_flat(value):
        return value
    raise ProgramError(
        f"{_kind(value)} geht nicht als Schlüssel eines Wörterbuchs"
        + (
            f" (höchstens 64 Einträge, Text darin bis {SHORT} Zeichen)"
            if type(value) is tuple and _is_plain(value)
            else ""
        )
    )


def _lookup(value: Any, dictionary: dict, meter: _Meter) -> Any:
    """The key, and what searching can cost: tuples can be chosen so that all land in the same place
    (-1 and -2 are the same there for Python). Then it searches through everything every time.
    """
    if type(value) is tuple:
        meter.cost(1 + (len(dictionary) >> 7))
    return _key(value)


def _has(key: Any, dictionary: dict, meter: _Meter) -> bool:
    return _lookup(key, dictionary, meter) in dictionary


def _items(value: Any, meter: _Meter, long: int = LONG) -> Any:
    """Everything one can walk over, `long` entries at most, and counted already."""
    kind = type(value)
    if kind in SEQUENCE or kind is range or kind is str or kind is dict:
        if len(value) > long:
            raise ProgramError(f"mehr als {long} Einträge")
        meter.cost(len(value) >> 3)
        return list(value) if kind is dict else value
    raise ProgramError(f"{_kind(value)} hat keine Einträge")


def _contains(item: Any, container: Any, meter: _Meter) -> bool:
    kind = type(container)
    if kind is dict:
        return _has(item, container, meter)
    if kind is range:
        return type(item) in (int, bool) and item in container
    if kind is str:
        if type(item) is not str:
            raise ProgramError("in einem Text steht nur Text")
        meter.cost(len(item) * len(container) >> 9)
        return item in container
    if kind not in SEQUENCE:
        raise ProgramError(f"{_kind(container)} hat keine Einträge")
    if not _is_flat(item):
        raise ProgramError("in sucht nur Zahlen, Text oder kurze Tupel davon")
    meter.cost(len(container) >> 2)
    return item in container


def _item_at(container: Any, i: Any, meter: _Meter) -> Any:
    kind = type(container)
    if kind is list or kind is tuple or kind is str:
        if type(i) is int:
            return container[i]
        raise ProgramError(f"eine Stelle ist eine ganze Zahl, nicht {_kind(i)}")
    if kind is dict:
        i = _lookup(i, container, meter)
        if i not in container:
            raise ProgramError(f"das Wörterbuch hat den Schlüssel {_short(i)} nicht")
        return container[i]
    raise ProgramError(f"{_kind(container)} hat keine Stellen")


def _set_item(container: Any, i: Any, value: Any, meter: _Meter) -> None:
    if type(container) is list:
        if type(i) is not int:
            raise ProgramError(f"eine Stelle ist eine ganze Zahl, nicht {_kind(i)}")
        container[i] = value
    elif type(container) is dict:
        if len(container) >= LONG:
            raise ProgramError(f"mehr als {LONG} Einträge")
        meter.use(4)
        container[_lookup(i, container, meter)] = value
    else:
        raise ProgramError(f"{_kind(container)} lässt sich nicht ändern")


def _short(value: Any, room: int = 160, depth: int = 0) -> str:
    """A value as a short text for notiz() and errors, never with repr."""
    kind = type(value)
    if kind is float:
        return f"{value:.4g}"
    if kind is str:
        text = value[:60].replace("\n", " ")
        return f"'{text}'"
    if kind in SIMPLE:
        return str(value)
    if kind is range:
        return f"range({value.start}, {value.stop})"
    if kind in SEQUENCE or kind is dict:
        parts = []
        for item in islice(value.items(), 40) if kind is dict else value[:40]:
            if room <= 0 or depth > 3:
                parts.append("...")
                break
            parts.append(
                _short(item[0], room, depth + 1) + ": " + _short(item[1], room, depth + 1)
                if kind is dict
                else _short(item, room, depth + 1)
            )
            room -= len(parts[-1]) + 2
        return ("{%s}" if kind is dict else "(%s)" if kind is tuple else "[%s]") % ", ".join(parts)
    return "?"


short = _short


def _copy(value: Any, meter: _Meter, where: str, depth: int = 0) -> Any:
    """What goes to a sense or a hand or comes from there: only allowed kinds down to the innermost,
    no number that is too large, and never the same list. Otherwise the program would change
    afterwards what a hand has checked already, or a sense from the inside.
    """
    kind = type(value)
    if kind in SIMPLE or kind is range:
        return _new(value, meter) if kind is not range else value
    if kind not in SEQUENCE and kind is not dict:
        raise ProgramError(f"{where}: das ergibt keinen Wert, mit dem man hier rechnen kann")
    if depth > 6 or len(value) > LONG:
        raise ProgramError(
            f"{where}: " + ("zu tief verschachtelt" if depth > 6 else f"mehr als {LONG} Einträge")
        )
    meter.cost(1 + (len(value) >> 3))
    if kind is dict:
        meter.use(8 * len(value))
        return {
            _key(_copy(key, meter, where, depth + 1)): _copy(item, meter, where, depth + 1)
            for key, item in value.items()
        }
    # a row of a grid: in one go
    if value and set(map(type, value)) == {int} and min(value) > -BIG and max(value) < BIG:
        meter.use(len(value))
        return value if kind is tuple else value[:]
    meter.use(len(value))
    copied = [_copy(item, meter, where, depth + 1) for item in value]
    return tuple(copied) if kind is tuple else copied


def measured(values: Any, at_most: int = KEPT, cost: Any = lambda count: None) -> int:
    """How much space do these values use together?

    Every sequence counts once, even if it is in many places. Stops as soon as it is too much. cost:
    the stop takes effect here too.
    """
    seen, open_, space = set(), [values], 0
    while open_:
        value = open_.pop()
        kind = type(value)
        if kind is str:
            space += _size_of(value)
        if kind not in SEQUENCE and kind is not dict or id(value) in seen:
            continue
        seen.add(id(value))
        space += len(value) + 4
        if space > at_most:
            return space
        cost(3 + (len(value) >> 2))
        for part in (value, value.values()) if kind is dict else (value,):
            if not NUMBER.issuperset(map(type, part)):  # only numbers: nothing more in it
                open_.extend(item for item in part if type(item) not in NUMBER)
    return space


# -- calculating: the commands that always exist --------------------------------------------------
def _round(meter: _Meter, number: Any, digits: Any = None) -> Any:
    if (
        type(number) not in NUMBER
        or digits is not None
        and (type(digits) is not int or not 0 <= digits <= 9)
    ):
        raise ProgramError("round braucht eine Zahl und höchstens neun Stellen")
    return round(number) if digits is None else round(number, digits)


def _int(meter: _Meter, value: Any = 0) -> Any:
    if type(value) is str and len(value) <= 20:
        try:
            return _checked_number(int(value.strip()))
        except ValueError:
            raise ProgramError("dieser Text ist keine ganze Zahl") from None
    if type(value) not in NUMBER:
        raise ProgramError(f"int braucht eine Zahl, nicht {_kind(value)}")
    return int(value)


def _float(meter: _Meter, value: Any = 0.0) -> Any:
    if type(value) not in NUMBER and not (type(value) is str and len(value) <= 30):
        raise ProgramError(f"float braucht eine Zahl, nicht {_kind(value)}")
    try:
        return _checked_number(float(value))
    except ValueError:
        raise ProgramError("dieser Text ist keine Zahl") from None


def _str(meter: _Meter, value: Any = "") -> Any:
    return str(value) if type(value) in SIMPLE else short(value, 600)


def _range(meter: _Meter, start: Any, stop: Any = None, step: Any = 1) -> Any:
    if (
        any(type(bound) not in (int, bool) for bound in (start, step))
        or stop is not None
        and type(stop) not in (int, bool)
    ):
        raise ProgramError("range braucht ganze Zahlen")
    return range(start) if stop is None else range(start, stop, step)


def _unpacked(values: Any, meter: _Meter) -> Any:
    if len(values) == 1:
        return _items(values[0], meter)
    return values


def _largest(meter: _Meter, *values: Any) -> Any:
    items = _unpacked(values, meter)
    return max(_all_sortable(items, meter))


def _smallest(meter: _Meter, *values: Any) -> Any:
    items = _unpacked(values, meter)
    return min(_all_sortable(items, meter))


def _sum(meter: _Meter, value: Any, start: Any = 0) -> Any:
    if type(start) not in NUMBER:
        raise ProgramError("sum zählt nur Zahlen zusammen")
    for item in _items(value, meter):
        if type(item) not in NUMBER:
            raise ProgramError(f"sum zählt nur Zahlen zusammen, darin ist {_kind(item)}")
        start += item
    return start


def _abs(meter: _Meter, number: Any) -> Any:
    if type(number) not in NUMBER:
        raise ProgramError(f"abs braucht eine Zahl, nicht {_kind(number)}")
    return abs(number)


def _len(meter: _Meter, value: Any) -> Any:
    if type(value) in SIMPLE and type(value) is not str:
        raise ProgramError(f"{_kind(value)} hat keine Länge")
    return len(value)


def _root(meter: _Meter, number: Any) -> Any:
    if type(number) not in NUMBER or number < 0:
        raise ProgramError("sqrt braucht eine Zahl ab 0")
    return number**0.5


def _math(function: Any, count: int) -> Any:
    """A calculation from math: only with ordinary numbers, and what it cannot do is an error in the
    program.
    """

    def calculate(meter: _Meter, *numbers: Any) -> Any:
        if any(type(number) not in NUMBER for number in numbers):
            raise ProgramError("das rechnet nur mit Zahlen")
        result = function(*numbers)
        if type(result) is int and abs(result) > BIG:
            raise ProgramError("die Zahl wird zu gross")
        return result

    return calculate, count, count


def _enumerate(meter: _Meter, value: Any, start: Any = 0) -> Any:
    items, start = _items(value, meter), _int(meter, start)
    _checked_number(start + len(items))
    meter.use(12 * len(items))  # for each entry a pair and a number
    return list(enumerate(items, start))


def _zip(meter: _Meter, *values: Any) -> Any:
    sequences = [_items(value, meter) for value in values]
    meter.use((len(values) * 5 + 6) * min(map(len, sequences)))
    return list(zip(*sequences, strict=False))


def _pairs(meter: _Meter, dictionary: Any) -> Any:
    meter.use(8 * len(dictionary))
    return list(dictionary.items())


# name -> (function with the meter first, how many arguments at least and at most)
COMMANDS = {
    "len": (_len, 1, 1),
    "abs": (_abs, 1, 1),
    "min": (_smallest, 1, 9),
    "max": (_largest, 1, 9),
    "sum": (_sum, 1, 2),
    "round": (_round, 1, 2),
    "int": (_int, 0, 1),
    "float": (_float, 0, 1),
    "str": (_str, 0, 1),
    "bool": (lambda meter, x=False: bool(x), 0, 1),
    "range": (_range, 1, 3),
    "sqrt": (_root, 1, 1),
    "list": (lambda meter, value=(): list(_items(value, meter)), 0, 1),
    "tuple": (lambda meter, value=(): tuple(_items(value, meter)), 0, 1),
    "dict": (lambda meter: {}, 0, 0),
    "floor": _math(math.floor, 1),
    "ceil": _math(math.ceil, 1),
    "hypot": _math(math.hypot, 2),
    "atan2": _math(math.atan2, 2),
    "sin": _math(math.sin, 1),
    "cos": _math(math.cos, 1),
    "sorted": (
        lambda meter, value, verkehrt=False: sorted(
            _all_sortable(_items(value, meter), meter), reverse=verkehrt is True
        ),
        1,
        1,
    ),
    "reversed": (lambda meter, value: list(_items(value, meter))[::-1], 1, 1),
    "enumerate": (_enumerate, 1, 2),
    "zip": (_zip, 1, 4),
    "any": (lambda meter, value: any(_items(value, meter)), 1, 1),
    "all": (lambda meter, value: all(_items(value, meter)), 1, 1),
}


def _append(meter: _Meter, list_: Any, value: Any) -> Any:
    if len(list_) >= LONG:
        raise ProgramError(f"mehr als {LONG} Einträge")
    meter.use(-3)  # exactly one
    list_.append(value)


def _extend(meter: _Meter, list_: Any, value: Any) -> Any:
    items = list(_items(value, meter))
    if len(list_) + len(items) > LONG:
        raise ProgramError(f"mehr als {LONG} Einträge")
    meter.use(len(items))
    list_.extend(items)


def _insert(meter: _Meter, list_: Any, i: Any, value: Any) -> Any:
    if type(i) is not int or len(list_) >= LONG:
        raise ProgramError(
            "insert braucht eine Stelle, und es passen höchstens 20000 Einträge hinein"
        )
    meter.cost(len(list_) >> 5)
    meter.use(-3)
    list_.insert(i, value)


def _pop(meter: _Meter, list_: Any, i: Any = -1) -> Any:
    if type(i) is not int or not list_:
        raise ProgramError("pop braucht eine Stelle in einer Liste, die nicht leer ist")
    meter.cost(len(list_) >> 5)
    return list_.pop(i)


def _index(meter: _Meter, sequence: Any, value: Any) -> Any:
    if not _contains(value, sequence, meter):
        raise ProgramError("index: Das steht nicht darin")
    return sequence.index(value)


def _count(meter: _Meter, sequence: Any, value: Any) -> Any:
    if type(sequence) is str and type(value) is not str or not _is_flat(value):
        raise ProgramError("count zählt nur Zahlen, Text oder kurze Tupel davon")
    meter.cost(len(sequence) * len(value) >> 9 if type(sequence) is str else len(sequence) >> 2)
    return sequence.count(value)


def _split(meter: _Meter, text: Any, separator: Any = None) -> Any:
    if separator is not None and (type(separator) is not str or not separator):
        raise ProgramError("split braucht einen Text")
    meter.cost(len(text) * len(separator or "") >> 9)
    pieces = text.split(separator)
    meter.use(7 * len(pieces))
    return pieces


def _join(meter: _Meter, separator: Any, value: Any) -> Any:
    items = [
        item if type(item) is str else str(item)
        for item in _items(value, meter)
        if type(item) in SIMPLE
    ]
    length = sum(map(len, items)) + len(separator) * len(items)
    if length > MAX_TEXT:
        raise ProgramError(f"join: Der Text wäre länger als {MAX_TEXT} Zeichen")
    meter.use(length >> 3)
    return separator.join(items)


def _checked_text(meter: _Meter, text: Any, other: Any) -> Any:
    if type(other) is not str:
        raise ProgramError("hier braucht es Text")
    return other


# (kind, name) -> (function, at least, at most). There are no more "attributes"; they only work as a
# call and only on exactly this kind
METHODS: dict[tuple[type, str], tuple[Callable[..., Any], int, int]] = {
    (list, "append"): (_append, 1, 1),
    (list, "extend"): (_extend, 1, 1),
    (list, "insert"): (_insert, 2, 2),
    (list, "pop"): (_pop, 0, 1),
    (list, "copy"): (lambda meter, value: value[:], 0, 0),
    (list, "index"): (_index, 1, 1),
    (tuple, "index"): (_index, 1, 1),
    (list, "count"): (_count, 1, 1),
    (tuple, "count"): (_count, 1, 1),
    (str, "count"): (_count, 1, 1),
    (dict, "get"): (lambda meter, d, node, sonst=None: d.get(_lookup(node, d, meter), sonst), 1, 2),
    (dict, "items"): (_pairs, 0, 0),
    (dict, "keys"): (lambda meter, d: list(d), 0, 0),
    (dict, "values"): (lambda meter, d: list(d.values()), 0, 0),
    (str, "lower"): (lambda meter, t: t.lower(), 0, 0),
    (str, "join"): (_join, 1, 1),
    (str, "strip"): (lambda meter, t: t.strip(), 0, 0),
    (str, "split"): (_split, 0, 1),
    (str, "isdigit"): (lambda meter, t: t.isdigit(), 0, 0),
    (str, "startswith"): (
        lambda meter, t, value: t.startswith(_checked_text(meter, t, value)),
        1,
        1,
    ),
    (str, "endswith"): (lambda meter, t, value: t.endswith(_checked_text(meter, t, value)), 1, 1),
}
METHOD_NAMES = frozenset(count for _, count in METHODS)


# -- from the text to finished functions ----------------------------------------------------------
def _before_parsing(source: str) -> None:
    """Before `ast`: nothing on which the reading itself would choke (a thousand brackets, an
    expression without an end).
    """
    if not isinstance(source, str) or not source.strip():
        raise ProgramError("das Programm ist leer")
    if len(source) > MAX_CHARACTERS or source.count("\n") > MAX_LINES:
        raise ProgramError(
            f"das Programm ist zu lang (höchstens {MAX_CHARACTERS} Zeichen und {MAX_LINES} Zeilen)"
        )
    if "\0" in source or "\f" in source or "\\\n" in source:
        raise ProgramError("Zeichen, die hier nicht vorkommen dürfen")
    depth = words = heavy = in_a_row = else_count = indents = 0
    try:
        for token in tokenize.generate_tokens(io.StringIO(source).readline):
            if token.type == tokenize.NEWLINE:
                words = heavy = in_a_row = 0
                continue
            if token.type in (tokenize.INDENT, tokenize.DEDENT):
                indents += 1 if token.type == tokenize.INDENT else -1
                if indents > MAX_DEPTH:
                    raise ProgramError(
                        "zu tief eingerückt: in Funktionen aufteilen", token.start[0]
                    )
                continue
            if token.type in (tokenize.NL, tokenize.COMMENT):
                continue
            words += 1
            # not what is inside an f"...": there a bracket is only a character
            word = token.string if token.type in (tokenize.OP, tokenize.NAME) else ""
            depth += (word in ("(", "[", "{")) - (word in (")", "]", "}"))
            heavy += word in ("**", "not", "lambda", "else", "~", ":=")
            in_a_row = in_a_row + 1 if word in ("-", "+", "~") else 0
            else_count += word == "elif"
            if (
                depth > MAX_DEPTH
                or words > MAX_WORDS
                or heavy > 40
                or in_a_row > 3
                or else_count > 80
            ):
                raise ProgramError(
                    "zu verschachtelt oder zu lang für eine Anweisung: aufteilen", token.start[0]
                )
    except (tokenize.TokenError, SyntaxError, ValueError, MemoryError) as error:
        line = getattr(error, "lineno", None) or (
            error.args[1][0]
            if len(error.args) > 1 and isinstance(error.args[1], tuple) and error.args[1]
            else 0
        )
        raise ProgramError(
            "so ist es kein Python (Klammer, Einrückung oder Anführungszeichen?)",
            line if isinstance(line, int) else 0,
        ) from None


_NOT_AVAILABLE = {
    ast.Import: "import (zeit, warte, sqrt, hypot, sin, cos, atan2 sind schon da; Zufall nicht)",
    ast.ImportFrom: "import (zeit, warte, sqrt, hypot, sin, cos, atan2 sind schon da; Zufall "
    "nicht)",
    ast.ClassDef: "class",
    ast.Try: "try (vorher fragen: if f: ...)",
    ast.With: "with",
    ast.Raise: "raise",
    ast.Assert: "assert",
    ast.Delete: "del",
    ast.Lambda: "lambda (ausser als key= in min, max, sorted)",
    ast.Await: "await",
    ast.Yield: "yield",
    ast.YieldFrom: "yield",
    ast.Nonlocal: "nonlocal",
    ast.Set: "Mengen (eine Liste oder ein Wörterbuch nehmen)",
    ast.SetComp: "Mengen (eine Liste oder ein Wörterbuch nehmen)",
    ast.DictComp: "Wörterbücher in einer Zeile (mit einer Schleife füllen)",
    ast.Starred: "der Stern vor einem Namen",
    ast.NamedExpr: ":=",
    ast.AsyncFunctionDef: "async",
    ast.AsyncFor: "async",
    ast.AsyncWith: "async",
    ast.Match: "match",
    ast.AnnAssign: "Typen an Namen",
    ast.TryStar: "try",
}


_INSTEAD = {
    "set": "eine Liste oder ein Wörterbuch",
    "tan": "sin und cos",
    "input": "text(feld)",
    "open": "notiz(...)",
    "map": "[... for x in ...]",
    "filter": "[x for x in ... if ...]",
    "divmod": "// und %",
    "pow": "**",
    "exit": "ende()",
    "quit": "ende()",
    "time": "zeit()",
}


class _Habits(ast.NodeTransformer):
    """What Claude writes out of habit and what only has a different name here: every third program
    failed because of it. It only changes the text that was read; what is carried out is still
    only what exists here.
    """

    MODULES = frozenset({"time", "math"})
    TIMES = frozenset({"time", "perf_counter", "monotonic"})

    def __init__(self, own_names: Any = frozenset()) -> None:
        # this is what the program itself calls something: that stays as it is
        self.own_names = own_names

    @staticmethod
    def _call(old: Any, name: str, args: list) -> Any:
        return ast.copy_location(
            ast.Call(ast.copy_location(ast.Name(name, ast.Load()), old), args, []), old
        )

    def visit_Import(self, node: Any) -> Any:
        return (
            ast.copy_location(ast.Pass(), node)
            if all(alias.name in self.MODULES and alias.asname is None for alias in node.names)
            else node
        )

    def visit_ImportFrom(self, node: Any) -> Any:
        return (
            ast.copy_location(ast.Pass(), node)
            if node.module in self.MODULES and all(alias.asname is None for alias in node.names)
            else node
        )

    def visit_Attribute(self, node: Any) -> Any:
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "math"
            and node.attr in ("pi", "inf")
        ):
            return ast.copy_location(ast.Constant(math.pi if node.attr == "pi" else 1e12), node)
        return self.generic_visit(node)

    def visit_Set(self, node: Any) -> Any:
        self.generic_visit(node)
        return ast.copy_location(ast.List(node.elts, ast.Load()), node)

    def visit_If(self, node: Any) -> Any:
        """if x := finde(...): first assign, then ask."""
        self.generic_visit(node)
        if isinstance(node.test, ast.NamedExpr):
            name, value = node.test.target, node.test.value
            node.test = ast.copy_location(ast.Name(name.id, ast.Load()), name)
            return [
                ast.copy_location(
                    ast.Assign([ast.copy_location(ast.Name(name.id, ast.Store()), name)], value),
                    node,
                ),
                node,
            ]
        return node

    def visit_Call(self, node: Any) -> Any:
        self.generic_visit(node)
        function = node.func
        if (
            isinstance(function, ast.Name)
            and function.id in self.own_names
            or isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id in self.own_names
        ):
            return node
        module, name = (
            (function.value.id, function.attr)
            if isinstance(function, ast.Attribute)
            and isinstance(function.value, ast.Name)
            and function.value.id in self.MODULES
            else ("", function.id if isinstance(function, ast.Name) else "")
        )
        if name == "print":
            return self._call(
                node,
                "notiz",
                [
                    node.args[0]
                    if len(node.args) == 1
                    else ast.copy_location(ast.Tuple(list(node.args), ast.Load()), node)
                ]
                if node.args
                else [ast.copy_location(ast.Constant(""), node)],
            )
        if name == "sleep" and len(node.args) == 1:
            return self._call(node, "warte", node.args)
        if module == "time" and name in self.TIMES and not node.args:
            return self._call(node, "zeit", [])
        if module == "math":
            return self._call(node, name, node.args)
        return node


def _price(*nodes: Any) -> int:
    """What it costs to calculate this once: one step, and one more for every four parts.

    It is settled when reading, so counting costs nothing when running.
    """
    return 1 + sum(1 for node in nodes for _ in ast.walk(node)) // 4


def _own_parts(node: Any) -> tuple:
    """What a statement calculates itself. Its body pays for itself, at every pass."""
    return (
        (node.test,)
        if isinstance(node, (ast.If, ast.While))
        else (node.iter,)
        if isinstance(node, ast.For)
        else (node,)
    )


class _Scope:
    """The names of a function (or of the main part), each with its slot."""

    def __init__(self, is_main: bool) -> None:
        # slot 0 is the return value; inner: names of a comprehension, only hold inside it
        self.is_main, self.size = is_main, 1
        self.slots: dict[str, int] = {}
        self.inner: list[dict[str, int]] = []
        self.foreign: set[str] = set()  # what this function declares as global
        self.loops = 0

    def add(self, name: str) -> int:
        self.slots.setdefault(name, self.size)
        self.size = max(self.size, self.slots[name] + 1)
        return self.slots[name]

    def hidden(self) -> int:
        self.size += 1
        return self.size - 1


class Program:
    """A program that has been read.

    `own`: name -> arguments of the senses and hands, such as {"klick": ("x", "y?")}; ? means: may
    be missing.
    """

    def __init__(
        self, source: str, own: dict[str, tuple[str, ...]] | None = None, words: Any = ()
    ) -> None:
        """words: names that also hold without quotation marks and then stand for themselves, such
        as the fields: klick(datei) means klick("datei"). Claude likes to write it like that.
        """
        self.source, self.own, self.words = source, dict(own or {}), frozenset(words)
        self.meter = _Meter()
        self.world: dict[str, Callable[..., Any]] = {}
        self.global_: list[Any] = []
        self.passes = 0  # how often the outermost while loop ran through without an error
        # forgive(error) -> True: this image is dropped, the program goes on; only in the outermost
        # while loop
        self.forgive: Callable[[ProgramError], bool] | None = None
        self._in_loop = False
        self.errors: list[ProgramError] = []
        self.functions: dict[str, dict] = {}
        self.uses: set[str] = set()  # these senses and hands occur in it
        # which fixed texts does a sense or a hand get as its first argument? (sitzt("Speichern"),
        # raster("feld"))
        self.texts: dict[str, list[str]] = {}
        _before_parsing(source)
        try:
            tree = ast.parse(source)
            tree = _Habits(
                {node.name for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)}
                | {
                    node.id
                    for node in ast.walk(tree)
                    if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
                }
            ).visit(tree)
            self._read(tree)
        except ProgramError:
            raise
        except SyntaxError as error:
            raise ProgramError(
                "so ist es kein Python: " + str(error.msg)[:80], error.lineno or 0
            ) from None
        except (RecursionError, MemoryError, ValueError):
            raise ProgramError("zu verschachtelt: aufteilen") from None
        if self.errors:
            raise CombinedError(self.errors) if len(self.errors) > 1 else self.errors[0]

    # -- running ----------------------------------------------------------------------------------
    def execute(
        self,
        world: dict | None = None,
        check_stop: Any = lambda: None,
        clock: Any = time.perf_counter,
        forgive: Any = None,
    ) -> None:
        """Once from top to bottom.

        world: name -> function for every sense and every hand. halt raises if it is to stop.
        forgive: see __init__.
        """
        self.forgive, self._in_loop, self.passes = forgive, False, 0
        self.world.clear()
        self.world.update(world or {})
        self.global_[:] = [None] + [EMPTY] * (self.scope.size - 1)
        self.meter.begin(check_stop, clock)
        try:
            self.main(self.global_)
        except RecursionError:
            raise ProgramError("zu verschachtelt") from None
        finally:
            self.meter.longest = max(
                self.meter.longest,
                (clock() if self.meter.outside_since is None else self.meter.outside_since)
                - self.meter.since,
            )
            # nothing stays behind: no value, no hand
            for names in (self.global_, *self.meter.frames):
                names.clear()
            self.meter.frames.clear()
            self.world.clear()

    def new_image(self) -> None:
        """A new image: the limits hold in full again. What is kept must not become more and
        more.
        """
        if measured([self.global_, *self.meter.frames], KEPT, self.meter.cost) > KEPT:
            raise LimitError("das Programm hebt immer mehr auf: alte Einträge wegwerfen")
        self.meter.new_image()

    # -- reading ----------------------------------------------------------------------------------
    def _refuse(self, node: Any, text: str) -> None:
        self.errors.append(ProgramError(text, getattr(node, "lineno", 0)))

    def _read(self, tree: ast.Module) -> None:
        self.scope = scope = _Scope(True)
        main = []
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                self._head(node)
            else:
                main.append(node)
        self._collect(main, scope)
        for function in self.functions.values():
            for inner in ast.walk(function["node"]):
                if isinstance(inner, ast.Global):
                    for name in inner.names:
                        if self._name_ok(name, inner):
                            scope.add(name)
        self.constants = self._constant_values(main)
        for function in self.functions.values():
            self._body(function)
        self.main = self._block(main, scope) if main else (lambda frame: None)

    def _constant_values(self, main: list) -> dict:
        """B, H = 10, 20 at the very outside and never again afterwards: that is a number
        everywhere, no looking up.
        """
        set_: dict[str, int] = {}
        for node in main:
            for name in ast.walk(node):
                if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store):
                    set_[name.id] = set_.get(name.id, 0) + 1
        foreign = {
            name
            for function in self.functions.values()
            for node_ in ast.walk(function["node"])
            if isinstance(node_, ast.Global)
            for name in node_.names
        }
        constants = {}
        for node in main:
            if isinstance(node, ast.Assign) and len(node.targets) == 1:
                target, given = node.targets[0], node.value
                for name, value in (
                    zip(target.elts, given.elts, strict=False)
                    if isinstance(target, ast.Tuple)
                    and isinstance(given, ast.Tuple)
                    and len(target.elts) == len(given.elts)
                    else [(target, given)]
                ):
                    if (
                        isinstance(name, ast.Name)
                        and isinstance(value, ast.Constant)
                        and type(value.value) is int
                        and abs(value.value) < BIG
                        and set_.get(name.id) == 1
                        and name.id not in foreign
                    ):
                        constants[name.id] = value.value
        return constants

    def _constant(self, node: Any, scope: _Scope) -> int | None:
        """The whole number if it is always the same one here."""
        if isinstance(node, ast.Constant) and type(node.value) is int and abs(node.value) < BIG:
            return node.value
        if (
            isinstance(node, ast.UnaryOp)
            and isinstance(node.op, ast.USub)
            and isinstance(node.operand, ast.Constant)
            and type(node.operand.value) is int
            and abs(node.operand.value) < BIG
        ):
            return -node.operand.value
        # in the main part itself it could still have no value
        if isinstance(node, ast.Name) and self._here(node, scope) is None and not scope.is_main:
            return self.constants.get(node.id)
        return None

    def _name_ok(self, name: str, node: Any) -> bool:
        if name.startswith("_") and name != "_" or not name.isidentifier():
            self._refuse(node, f"der Name {name[:30]} geht hier nicht")
            return False
        return True

    def _head(self, node: ast.FunctionDef) -> None:
        arguments = node.args
        if not self._name_ok(node.name, node):
            return
        if node.name in self.functions:
            self._refuse(node, f"{node.name} gibt es schon, anders nennen")
            return
        # what the program itself calls this covers what is built in: otherwise every new word here
        # would make old reflexes unusable
        self.own.pop(node.name, None)
        if (
            node.decorator_list
            or arguments.vararg
            or arguments.kwarg
            or arguments.kwonlyargs
            or arguments.posonlyargs
            or getattr(node, "type_params", None)
        ):
            self._refuse(node, "eine Funktion hat hier nur einfache Angaben: def name(a, b=1)")
            return
        # every call creates something for each: 500 arguments times 3000 calls would be 300 MB just
        # from reading
        if len(arguments.args) > MAX_ARGUMENTS:
            self._refuse(
                node, f"eine Funktion hat höchstens {MAX_ARGUMENTS} Angaben: eine Liste übergeben"
            )
            return
        defaults = []
        for default in arguments.defaults:
            try:
                value = ast.literal_eval(default)
            except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
                value = EMPTY
            if type(value) not in SIMPLE or type(value) in NUMBER and not -BIG < value < BIG:
                self._refuse(
                    default, "eine Vorgabe ist hier eine Zahl, ein Text, True, False oder None"
                )
                value = None
            defaults.append(value)
        scope = _Scope(False)
        for argument in arguments.args:
            if self._name_ok(argument.arg, argument):
                scope.add(argument.arg)
        self.functions[node.name] = {
            "node": node,
            "scope": scope,
            "arguments": [argument.arg for argument in arguments.args],
            "defaults": defaults,
            "does": [None],
            "blank": [],
        }

    def _body(self, function: dict) -> None:
        scope, node = function["scope"], function["node"]
        scope.foreign = {
            name
            for node_ in ast.walk(node)
            if isinstance(node_, ast.Global)
            for name in node_.names
        }
        if double := scope.foreign & set(function["arguments"]):
            self._refuse(node, f"{sorted(double)[0]} ist Angabe und global zugleich")
        self._collect(node.body, scope)
        function["does"][0] = self._block(node.body, scope)
        function["blank"][:] = [None] + [EMPTY] * (scope.size - 1)

    def _collect(self, nodes: list, scope: _Scope) -> None:
        """Which names get a value here?

        As in Python they then belong to the function, unless they are global.
        """
        foreign = scope.foreign
        levels = list(nodes)
        while levels:
            node = levels.pop(0)
            targets = (
                node.targets
                if isinstance(node, ast.Assign)
                else [node.target]
                if isinstance(node, (ast.AugAssign, ast.For))
                else []
            )
            for target in targets:
                for name_node in ast.walk(target):
                    if (
                        isinstance(name_node, ast.Name)
                        and isinstance(name_node.ctx, ast.Store)
                        and name_node.id not in foreign
                        and self._name_ok(name_node.id, name_node)
                    ):
                        scope.add(name_node.id)
            for part in ("body", "orelse"):
                levels += (
                    [
                        statement
                        for statement in getattr(node, part, [])
                        if isinstance(statement, ast.stmt)
                    ]
                    if isinstance(node, (ast.If, ast.For, ast.While))
                    else []
                )

    # -- statements -------------------------------------------------------------------------------
    def _block(self, nodes: list, scope: _Scope, every_time: tuple = ()) -> Any:
        """every_time: what a loop also calculates before every pass."""
        parts = [
            (step, node.lineno)
            for node in nodes
            if (step := self._statement(node, scope)) is not None
        ]
        left, pulse, price, lines = (
            self.meter.left,
            self.meter.pulse,
            sum(_price(*_own_parts(node)) for node in nodes) + sum(map(_price, every_time)),
            {id(step): line for step, line in parts},
        )
        steps = tuple(step for step, _ in parts)
        only_one = steps[0] if len(steps) == 1 else None

        def block(frame: list) -> Any:
            left[0] -= price
            if left[0] < 0:
                pulse()
            step = only_one
            try:
                for step in steps:
                    if (outcome := step(frame)) is not None:
                        return outcome
            except ProgramError as error:
                error.line = error.line or lines.get(id(step), 0)
                raise
            except _FROM_PYTHON as error:
                raise (
                    LimitError if isinstance(error, (RecursionError, MemoryError)) else ProgramError
                )(_translated(error), lines.get(id(step), 0)) from None

        return block

    def _statement(self, node: Any, scope: _Scope) -> Any:
        kind = type(node)
        if kind is ast.Expr:
            if isinstance(node.value, ast.Constant):  # a text as an explanation
                return None
            if not isinstance(node.value, ast.Call):
                self._refuse(node, "diese Zeile tut nichts")
                return None
            value = self._value(node.value, scope)

            def call(frame: list) -> Any:
                value(frame)

            return call
        if kind is ast.Assign:
            return self._assignment(node, scope)
        if kind is ast.AugAssign:
            return self._augmented(node, scope)
        if kind is ast.If:
            condition, then, otherwise = (
                self._value(node.test, scope),
                self._block(node.body, scope),
                self._block(node.orelse, scope) if node.orelse else None,
            )
            if otherwise is None:
                return lambda frame: then(frame) if condition(frame) else None
            return lambda frame: then(frame) if condition(frame) else otherwise(frame)
        if kind is ast.For:
            return self._loop(node, scope)
        if kind is ast.While:
            if node.orelse:
                self._refuse(node, "else an einer Schleife gibt es hier nicht")
            scope.loops += 1
            condition, body = (
                self._value(node.test, scope),
                self._block(node.body, scope, (node.test,)),
            )
            scope.loops -= 1

            def loop(frame: list) -> Any:
                if self.forgive is not None and not self._in_loop:
                    return outer_loop(frame)
                while condition(frame):
                    if (outcome := body(frame)) is not None and outcome != CONTINUE:
                        return None if outcome == BREAK else outcome

            def outer_loop(frame: list) -> Any:
                """The loop that carries the game: an empty list in one image costs this image, not
                the round.
                """
                self._in_loop = True
                try:
                    while True:
                        try:
                            if not condition(frame):
                                return None
                            if (outcome := body(frame)) is not None and outcome != CONTINUE:
                                return None if outcome == BREAK else outcome
                            self.passes += 1
                        except LimitError:
                            raise
                        except ProgramError as error:
                            error.line = error.line or node.lineno
                            if self.forgive is None or not self.forgive(error):
                                raise
                        except _FROM_PYTHON as error:  # in the condition itself
                            translated = ProgramError(_translated(error), node.lineno)
                            if self.forgive is None or not self.forgive(translated):
                                raise
                finally:
                    self._in_loop = False

            return loop
        if kind in (ast.Break, ast.Continue):
            if not scope.loops:
                self._refuse(node, "break und continue gehören in eine Schleife")
            outcome = BREAK if kind is ast.Break else CONTINUE
            return lambda frame: outcome
        if kind is ast.Return:
            if scope.is_main and node.value is not None:
                self._refuse(
                    node, "return mit einem Wert gehört in eine Funktion; aufhören: ende()"
                )
            value = self._value(node.value, scope) if node.value is not None else None

            def return_(frame: list) -> Any:
                frame[0] = value(frame) if value is not None else None
                return RETURN

            return return_
        if kind in (ast.Pass, ast.Global):
            return None
        self._refuse(
            node,
            "eine Funktion in einer Funktion oder Schleife gibt es hier nicht"
            if kind is ast.FunctionDef
            else f"{_NOT_AVAILABLE.get(kind, kind.__name__)} gibt es hier nicht",
        )
        return None

    def _target(self, target: Any, scope: _Scope) -> Any:
        """Returns f(frame, value) that puts the value there."""
        if isinstance(target, ast.Name):
            slot = self._slot(target, scope)
            if slot is None:
                return lambda frame, value: None
            i, is_own = slot
            if is_own:

                def put(frame: list, value: Any) -> Any:
                    frame[i] = value

                return put
            global_values = self.global_

            def put_outside(frame: list, value: Any) -> Any:
                global_values[i] = value

            return put_outside
        if isinstance(target, ast.Subscript) and not isinstance(target.slice, ast.Slice):
            container_of, i, meter = (
                self._value(target.value, scope),
                self._value(target.slice, scope),
                self.meter,
            )

            def put_into(frame: list, value: Any) -> Any:
                container, position = container_of(frame), i(frame)
                if type(container) is list and type(position) is int:
                    container[position] = value
                else:
                    _set_item(container, position, value, meter)

            return put_into
        if isinstance(target, (ast.Tuple, ast.List)):
            targets, count = (
                [self._target(element, scope) for element in target.elts],
                len(target.elts),
            )

            def distribute(frame: list, value: Any) -> Any:
                if type(value) not in SEQUENCE or len(value) != count:
                    raise ProgramError(
                        f"links stehen {count} Namen, rechts {_kind(value)}"
                        + (f" mit {len(value)}" if type(value) in SEQUENCE else "")
                    )
                for put, item in zip(targets, value, strict=False):
                    put(frame, item)

            return distribute
        self._refuse(
            target,
            "dorthin lässt sich nichts schreiben"
            if not isinstance(target, ast.Starred)
            else "der Stern vor einem Namen gibt es hier nicht",
        )
        return lambda frame, value: None

    def _assignment(self, node: ast.Assign, scope: _Scope) -> Any:
        value, targets = (
            self._value(node.value, scope),
            [self._target(target, scope) for target in node.targets],
        )
        if len(targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and (slot := self._slot(target, scope)) and slot[1]:
                i = slot[0]

                def put_here(frame: list) -> Any:
                    frame[i] = value(frame)

                return put_here
            put = targets[0]

            def assign(frame: list) -> Any:
                put(frame, value(frame))

            return assign

        def assign_all(frame: list) -> Any:
            result = value(frame)
            for put in targets:
                put(frame, result)

        return assign_all

    def _augmented(self, node: ast.AugAssign, scope: _Scope) -> Any:
        calculate, value, meter = (
            self._arithmetic(node.op, node),
            self._value(node.value, scope),
            self.meter,
        )
        if isinstance(node.target, ast.Name):
            read, put, is_plus = (
                self._name(node.target, scope),
                self._target(node.target, scope),
                isinstance(node.op, ast.Add),
            )
            here, constant = (
                self._here(node.target, scope),
                node.value.value if isinstance(node.value, ast.Constant) else None,
            )
            if is_plus and here is not None and type(constant) is int:  # n += 1

                def add_constant(frame: list) -> Any:
                    current = frame[here]
                    frame[here] = (
                        current + constant
                        if type(current) is int and -BIG + constant < current < BIG - constant
                        else calculate(read(frame), constant)
                    )

                return add_constant

            def add(frame: list) -> Any:
                current, added = read(frame), value(frame)
                if is_plus and type(current) is list:  # as in Python: the same list gets longer
                    _extend(meter, current, added)
                else:
                    put(frame, calculate(current, added))

            return add
        if isinstance(node.target, ast.Subscript) and not isinstance(node.target.slice, ast.Slice):
            container, position = (
                self._value(node.target.value, scope),
                self._value(node.target.slice, scope),
            )

            def add_inside(frame: list) -> Any:
                container_now, i = container(frame), position(frame)
                _set_item(
                    container_now,
                    i,
                    calculate(_item_at(container_now, i, meter), value(frame)),
                    meter,
                )

            return add_inside
        self._refuse(node, "dorthin lässt sich nichts schreiben")
        return None

    def _loop(self, node: ast.For, scope: _Scope) -> Any:
        if node.orelse:
            self._refuse(node, "else an einer Schleife gibt es hier nicht")
        iterable = self._value(node.iter, scope)
        scope.loops += 1
        put, body = self._target(node.target, scope), self._block(node.body, scope, (node.target,))
        scope.loops -= 1
        slot, meter = (
            self._slot(node.target, scope) if isinstance(node.target, ast.Name) else None,
            self.meter,
        )
        if slot and slot[1]:
            i = slot[0]

            def loop(frame: list) -> Any:
                items = iterable(frame)
                for frame[i] in (
                    items if type(items) is range or type(items) is list else _items(items, meter)
                ):
                    if (outcome := body(frame)) is not None and outcome != CONTINUE:
                        return None if outcome == BREAK else outcome

            return loop

        elements: list[Any] = node.target.elts if isinstance(node.target, ast.Tuple) else []
        pair: Any = (
            [self._slot(element, scope) for element in elements]
            if len(elements) == 2 and all(isinstance(element, ast.Name) for element in elements)
            else None
        )
        if pair and all(slot_ and slot_[1] for slot_ in pair):
            i, j = pair[0][0], pair[1][0]

            def loop_pairs(frame: list) -> Any:
                items = iterable(frame)
                for item in items if type(items) is list else _items(items, meter):
                    if type(item) is tuple and len(item) == 2:
                        frame[i], frame[j] = item
                    else:
                        put(frame, item)
                    if (outcome := body(frame)) is not None and outcome != CONTINUE:
                        return None if outcome == BREAK else outcome

            return loop_pairs

        def loop_each(frame: list) -> Any:
            items = iterable(frame)
            for item in (
                items if type(items) is range or type(items) is list else _items(items, meter)
            ):
                put(frame, item)
                if (outcome := body(frame)) is not None and outcome != CONTINUE:
                    return None if outcome == BREAK else outcome

        return loop_each

    # -- values -----------------------------------------------------------------------------------
    def _slot(self, node: ast.Name, scope: _Scope) -> tuple[int, bool] | None:
        """(slot, does it belong here?) for this name, otherwise None with an error."""
        for inner in reversed(scope.inner):
            if node.id in inner:
                return inner[node.id], True
        if node.id in scope.slots and node.id not in scope.foreign:
            return scope.slots[node.id], True
        if node.id in self.scope.slots:
            return self.scope.slots[node.id], scope.is_main
        if node.id in COMMANDS or node.id in self.own or node.id in self.functions:
            self._refuse(node, f"{node.id} ist ein Befehl und braucht Klammern")
        else:
            self._refuse(node, f"den Namen {node.id[:40]} gibt es hier nicht")
        return None

    def _name(self, node: ast.Name, scope: _Scope) -> Any:
        if (
            node.id in self.words
            and node.id not in self.scope.slots
            and self._here(node, scope) is None
        ):
            word = node.id
            return lambda frame: word
        slot = self._slot(node, scope)
        if slot is None:
            return lambda frame: None
        (i, is_own), name, global_values = slot, node.id, self.global_
        if is_own:

            def read(frame: list) -> Any:
                value = frame[i]
                if value is EMPTY:
                    raise ProgramError(f"{name} hat noch keinen Wert")
                return value

            return read

        def read_outside(frame: list) -> Any:
            value = global_values[i]
            if value is EMPTY:
                raise ProgramError(f"{name} hat noch keinen Wert")
            return value

        return read_outside

    def _here(self, node: Any, scope: _Scope) -> int | None:
        """The slot if this is a name of this function.

        Looking there works without a detour; what has no value yet is never a number or a list and
        is noticed because of that.
        """
        if not isinstance(node, ast.Name):
            return None
        for inner in reversed(scope.inner):
            if node.id in inner:
                return inner[node.id]
        return scope.slots.get(node.id) if node.id not in scope.foreign else None

    def _value(self, node: Any, scope: _Scope) -> Any:
        kind = type(node)
        if kind is ast.Constant:
            value = node.value
            if (
                type(value) not in SIMPLE
                or type(value) in (int, float)
                and not -BIG < value < BIG
                or type(value) is str
                and len(value) > MAX_TEXT
            ):
                self._refuse(node, "so ein Wert geht hier nicht")
                value = None
            return lambda frame: value
        if kind is ast.Name:
            return self._name(node, scope)
        if kind is ast.BinOp:
            return self._calculation(node, scope)
        if kind is ast.UnaryOp:
            value = self._value(node.operand, scope)
            if isinstance(node.op, ast.Not):
                return lambda frame: not value(frame)
            if isinstance(node.op, ast.USub):
                if (
                    isinstance(node.operand, ast.Constant)
                    and isinstance(node.operand.value, (int, float))
                    and not isinstance(node.operand.value, bool)
                ):
                    constant = -node.operand.value
                    return lambda frame: constant
                return lambda frame: -_number_only(value(frame))
            if isinstance(node.op, ast.UAdd):
                return lambda frame: _number_only(value(frame))
            self._refuse(node, "~ gibt es hier nicht")
            return value
        if kind is ast.BoolOp:
            return self._and_or(
                [self._value(operand, scope) for operand in node.values],
                isinstance(node.op, ast.And),
            )
        if kind is ast.Compare:
            return self._comparison(node, scope)
        if kind is ast.IfExp:
            condition, then, otherwise = (
                self._value(node.test, scope),
                self._value(node.body, scope),
                self._value(node.orelse, scope),
            )
            return lambda frame: then(frame) if condition(frame) else otherwise(frame)
        if kind in (ast.List, ast.Tuple):
            return self._sequence(node, scope)
        if kind is ast.Dict:
            return self._dictionary(node, scope)
        if kind is ast.Subscript:
            return self._subscript(node, scope)
        if kind is ast.Call:
            return self._call(node, scope)
        if kind in (ast.ListComp, ast.GeneratorExp):
            return self._comprehension(node, scope)
        if kind is ast.JoinedStr:
            return self._text(node, scope)
        if kind is ast.Attribute:
            self._refuse(node, f".{node.attr[:30]} gibt es hier nicht")
        else:
            self._refuse(node, f"{_NOT_AVAILABLE.get(kind, kind.__name__)} gibt es hier nicht")
        return lambda frame: None

    @staticmethod
    def _and_or(values: list, is_and: bool) -> Any:
        if len(values) == 2:
            one, other = values
            return (
                (lambda frame: one(frame) and other(frame))
                if is_and
                else (lambda frame: one(frame) or other(frame))
            )

        def joined(frame: list) -> Any:
            for value in values:
                result_ = value(frame)
                if bool(result_) is not is_and:
                    return result_
            return result_

        return joined

    def _arithmetic(self, op: Any, node: Any) -> Any:
        """f(a, b) for a kind of calculation, with all limits before it."""
        meter, kind = self.meter, type(op)
        if kind is ast.Add:

            def add(one: Any, other: Any) -> Any:
                # two allowed sequences together are at most twice as long: _new checks that
                sum_ = one + other
                if (type(sum_) is int or type(sum_) is float) and -BIG < sum_ < BIG:
                    return sum_
                return _new(sum_, meter)

            return add
        if kind is ast.Sub:
            return lambda one, other: _checked_number(one - other)
        if kind is ast.Mult:

            def multiply(one: Any, other: Any) -> Any:
                if type(one) in NUMBER and type(other) in NUMBER:
                    return _checked_number(one * other)
                sequence, times = (one, other) if type(other) in NUMBER else (other, one)
                if (
                    type(times) not in (int, bool)
                    or type(sequence) not in SEQUENCE
                    and type(sequence) is not str
                ):
                    raise ProgramError(f"{_kind(one)} mal {_kind(other)} geht nicht")
                if times > 0 and len(sequence) * times > (
                    MAX_TEXT if type(sequence) is str else LONG
                ):
                    raise ProgramError("die Folge wird zu lang")
                return _new(sequence * times, meter)

            return multiply
        if kind in (ast.Div, ast.FloorDiv, ast.Mod):

            def divide(one: Any, other: Any) -> Any:
                # also "%d" % x: with that one could build a huge text
                if type(one) not in NUMBER or type(other) not in NUMBER:
                    raise ProgramError(f"{_kind(one)} geteilt durch {_kind(other)} geht nicht")
                return _checked_number(
                    one / other
                    if kind is ast.Div
                    else one // other
                    if kind is ast.FloorDiv
                    else one % other
                )

            return divide
        if kind is ast.Pow:

            def power(one: Any, other: Any) -> Any:
                if (
                    type(one) not in NUMBER
                    or type(other) not in NUMBER
                    or not -8 <= other <= 8
                    or one < 0
                    and type(other) is float
                    and other != int(other)
                ):
                    raise ProgramError(
                        "hoch geht nur mit Zahlen, und der Exponent liegt zwischen -8 und 8"
                    )
                return _checked_number(one**other)

            return power
        self._refuse(node, "diese Rechenart gibt es hier nicht (es gibt + - * / // % **)")
        return lambda one, other: None

    def _calculation(self, node: ast.BinOp, scope: _Scope) -> Any:
        calculate, one, other = (
            self._arithmetic(node.op, node),
            self._value(node.left, scope),
            self._value(node.right, scope),
        )
        kind = type(node.op)
        if kind is ast.Add:  # the most frequent two without a detour
            meter = self.meter

            i, j, constant = (
                self._here(node.left, scope),
                self._here(node.right, scope),
                self._constant(node.right, scope),
            )
            if i is not None and constant is not None:  # x + 1

                def add_constant(frame: list) -> Any:
                    x = frame[i]
                    return (
                        x + constant
                        if type(x) is int and -BIG + constant < x < BIG - constant
                        else _new(one(frame) + constant, meter)
                    )

                return add_constant

            if j is not None:  # ... + dy

                def add_name(frame: list) -> Any:
                    x, y = one(frame), frame[j]
                    if type(x) is int and type(y) is int and -BIG < (sum_ := x + y) < BIG:
                        return sum_
                    return _new(x + other(frame), meter)

                return add_name

            def add(frame: list) -> Any:
                sum_ = one(frame) + other(frame)
                if type(sum_) is int and -BIG < sum_ < BIG:
                    return sum_
                return _new(sum_, meter)

            return add
        if kind is ast.Sub:

            def subtract(frame: list) -> Any:
                difference = one(frame) - other(frame)
                if -BIG < difference < BIG:
                    return difference
                raise ProgramError("die Zahl wird zu gross")

            return subtract
        return lambda frame: calculate(one(frame), other(frame))

    def _comparison(self, node: ast.Compare, scope: _Scope) -> Any:
        meter, comparisons, left_side = self.meter, [], self._value(node.left, scope)
        for op, right_side in zip(node.ops, node.comparators, strict=False):
            kind = type(op)
            if kind in (ast.Is, ast.IsNot):
                if not (isinstance(right_side, ast.Constant) and right_side.value is None):
                    self._refuse(node, "is gibt es nur mit None, sonst ==")
                comparisons.append(
                    (lambda one, other: one is None)
                    if kind is ast.Is
                    else (lambda one, other: one is not None)
                )
            elif kind in (ast.In, ast.NotIn):
                comparisons.append(
                    (lambda one, other: _contains(one, other, meter))
                    if kind is ast.In
                    else (lambda one, other: not _contains(one, other, meter))
                )
            elif kind in (ast.Eq, ast.NotEq):
                comparisons.append(
                    (
                        lambda one, other: (
                            one == other
                            if type(one) in SIMPLE or type(other) in SIMPLE
                            else _equal(one, other, meter)
                        )
                    )
                    if kind is ast.Eq
                    else (
                        lambda one, other: (
                            one != other
                            if type(one) in SIMPLE or type(other) in SIMPLE
                            else not _equal(one, other, meter)
                        )
                    )
                )
            else:
                comparisons.append(_ORDER[kind])
        values = [self._value(operand, scope) for operand in node.comparators]
        if len(comparisons) == 1:
            other, kind, constant = (
                values[0],
                type(node.ops[0]),
                self._constant(node.comparators[0], scope),
            )
            if constant is not None and kind in (ast.Eq, ast.NotEq):  # feld[y][x] == 0
                return (
                    (lambda frame: left_side(frame) == constant)
                    if kind is ast.Eq
                    else (lambda frame: left_side(frame) != constant)
                )
            i, j = self._here(node.left, scope), self._here(node.comparators[0], scope)
            if constant is not None and kind is ast.Lt:  # y < H
                compare = _ORDER[ast.Lt]
                if i is not None:

                    def name_less_than(frame: list) -> Any:
                        operand = frame[i]
                        return (
                            operand < constant
                            if type(operand) is int
                            else compare(left_side(frame), constant)
                        )

                    return name_less_than

                def less_than(frame: list) -> Any:
                    operand = left_side(frame)
                    return (
                        operand < constant if type(operand) is int else compare(operand, constant)
                    )

                return less_than
            if kind is ast.Lt and i is not None and j is not None:

                def less_than_name(frame: list) -> Any:
                    operand, y = frame[i], frame[j]
                    return (
                        operand < y
                        if type(operand) is int and type(y) is int
                        else _ORDER[ast.Lt](left_side(frame), other(frame))
                    )

                return less_than_name
            if kind is ast.Lt:

                def less(frame: list) -> Any:
                    operand, y = left_side(frame), other(frame)
                    return (
                        operand < y
                        if type(operand) in NUMBER and type(y) in NUMBER
                        else _ORDER[ast.Lt](operand, y)
                    )

                return less
            fits = comparisons[0]
            return lambda frame: fits(left_side(frame), other(frame))

        def chain(frame: list) -> Any:
            one = left_side(frame)
            for fits, value in zip(comparisons, values, strict=False):
                other = value(frame)
                if not fits(one, other):
                    return False
                one = other
            return True

        return chain

    def _sequence(self, node: Any, scope: _Scope) -> Any:
        values, use, count = (
            tuple(self._value(element, scope) for element in node.elts),
            self.meter.use,
            len(node.elts),
        )
        if isinstance(node, ast.List):

            def build_list(frame: list) -> Any:
                use(count)
                return [value(frame) for value in values]

            return build_list
        # (0, 1): always the same tuple
        if all(
            isinstance(element, ast.Constant)
            or isinstance(element, ast.UnaryOp)
            and isinstance(element.operand, ast.Constant)
            for element in node.elts
        ):
            constant = tuple(value([]) for value in values)
            return lambda frame: constant

        def build_tuple(frame: list) -> Any:
            use(count)
            return tuple([value(frame) for value in values])

        return build_tuple

    def _dictionary(self, node: ast.Dict, scope: _Scope) -> Any:
        if any(key is None for key in node.keys):
            self._refuse(node, "** in einem Wörterbuch gibt es hier nicht")
            return lambda frame: None
        pairs, use = (
            [
                (self._value(key, scope), self._value(value_, scope))
                for key, value_ in zip(node.keys, node.values, strict=False)
            ],
            self.meter.use,
        )

        def build_dictionary(frame: list) -> Any:
            use(2 * len(pairs))
            return {_key(key(frame)): value_(frame) for key, value_ in pairs}

        return build_dictionary

    def _subscript(self, node: ast.Subscript, scope: _Scope) -> Any:
        container, meter = self._value(node.value, scope), self.meter
        if isinstance(node.slice, ast.Slice):
            start, end, step = (
                self._value(bound, scope) if bound is not None else (lambda frame: None)
                for bound in (node.slice.lower, node.slice.upper, node.slice.step)
            )

            def slice_(frame: list) -> Any:
                value, bounds = container(frame), (start(frame), end(frame), step(frame))
                if (
                    type(value) not in SEQUENCE
                    and type(value) is not str
                    or any(bound is not None and type(bound) is not int for bound in bounds)
                ):
                    raise ProgramError(f"aus {_kind(value)} lässt sich so kein Stück nehmen")
                return _new(value[bounds[0] : bounds[1] : bounds[2]], meter)

            return slice_
        i, container_slot, index_slot = (
            self._value(node.slice, scope),
            self._here(node.value, scope),
            self._here(node.slice, scope),
        )
        # feld[y], both names of this function: the most frequent access of all
        if container_slot is not None and index_slot is not None:

            def name_at_name(frame: list) -> Any:
                value, bound = frame[container_slot], frame[index_slot]
                if type(value) is list and type(bound) is int:
                    return value[bound]
                return _item_at(container(frame), i(frame), meter)

            return name_at_name
        if index_slot is not None:

            def item_at_name(frame: list) -> Any:
                value, bound = container(frame), frame[index_slot]
                if type(value) is list and type(bound) is int:
                    return value[bound]
                return _item_at(value, i(frame), meter)

            return item_at_name

        def item(frame: list) -> Any:
            value, bound = container(frame), i(frame)
            if type(bound) is int and (type(value) is list or type(value) is tuple):
                return value[bound]
            return _item_at(value, bound, meter)

        return item

    def _text(self, node: ast.JoinedStr, scope: _Scope) -> Any:
        parts, meter = [], self.meter
        piece: Any
        for piece in node.values:
            if isinstance(piece, ast.Constant):
                parts.append((None, str(piece.value)))
                continue
            form = ""
            if piece.format_spec is not None:
                form = "".join(
                    str(spec.value) if isinstance(spec, ast.Constant) else "\0"
                    for spec in piece.format_spec.values
                )
                if not _FORMAT.fullmatch(form):  # {x:1000000000d} would be a huge text
                    self._refuse(piece, 'in f"..." geht als Form nur etwa :.2f oder :3d')
                    form = ""
            if piece.conversion not in (-1, None):
                self._refuse(piece, "!r und !s gibt es hier nicht")
            parts.append((self._value(piece.value, scope), form))

        def text(frame: list) -> Any:
            pieces = []
            for value, form in parts:
                if value is None:
                    pieces.append(form)
                    continue
                value_ = value(frame)
                if type(value_) in SEQUENCE or type(value_) is dict:
                    meter.cost(40)
                if form and type(value_) not in NUMBER:
                    raise ProgramError(f":{form} braucht eine Zahl")
                pieces.append(
                    format(value_, form)
                    if form
                    else value_[:MAX_TEXT]
                    if type(value_) is str
                    else _short(value_)
                )
            return _new("".join(pieces), meter)

        return text

    # -- comprehensions ---------------------------------------------------------------------------
    def _comprehension(self, node: Any, scope: _Scope, how: str = "liste", key: Any = None) -> Any:
        """A comprehension, also in sum(), any() and all(): there it stops as soon as the result is
        settled.
        """
        rings: list[Any] = []
        for generator in node.generators:
            if generator.is_async:
                self._refuse(node, "async gibt es hier nicht")
            iterable = self._value(generator.iter, scope)
            inner = {}
            for name_node in ast.walk(generator.target):
                if isinstance(name_node, ast.Name) and self._name_ok(name_node.id, name_node):
                    inner[name_node.id] = scope.hidden()
            scope.inner.append(inner)
            slot = (
                inner.get(generator.target.id) if isinstance(generator.target, ast.Name) else None
            )
            elements: list[Any] = (
                generator.target.elts if isinstance(generator.target, ast.Tuple) else []
            )
            pair: Any = (
                [inner.get(element.id) for element in elements]
                if len(elements) == 2 and all(isinstance(element, ast.Name) for element in elements)
                else None
            )
            rings.append(
                (
                    iterable,
                    slot,
                    None if slot is not None else self._target(generator.target, scope),
                    [self._value(condition_, scope) for condition_ in generator.ifs],
                )
            )
        element, price = (
            self._value(node.elt, scope),
            _price(
                node.elt,
                *(
                    condition_
                    for generator in node.generators
                    for condition_ in (generator.target, *generator.ifs)
                ),
                *(generator.iter for generator in node.generators[1:]),
            ),
        )
        del scope.inner[len(scope.inner) - len(node.generators) :]
        meter, left, pulse = self.meter, self.meter.left, self.meter.pulse

        def items_of(items: Any) -> Any:
            return (
                items
                if (type(items) is range or type(items) is list) and len(items) <= LONG
                else _items(items, meter)
            )

        # the ordinary case, without detours
        if len(rings) == 1 and rings[0][1] is not None and len(rings[0][3]) <= 1:
            iterable, i, _, conditions = rings[0]
            condition = conditions[0] if conditions else None
            if how in ("any", "all"):
                looks_for = how == "any"

                def test(frame: list) -> Any:
                    for frame[i] in items_of(iterable(frame)):
                        left[0] -= price
                        if left[0] < 0:
                            pulse()
                        if (condition is None or condition(frame)) and bool(
                            element(frame)
                        ) is looks_for:
                            return looks_for
                    return not looks_for

                return test

            def build_list(frame: list) -> Any:
                found = []
                for frame[i] in items_of(iterable(frame)):
                    left[0] -= price
                    if left[0] < 0:
                        pulse()
                    if condition is None or condition(frame):
                        found.append(element(frame))
                meter.use(len(found))
                return found

            return build_list

        # all(... for dx, dy in stein): this is how every game checks whether something fits
        if (
            len(rings) == 1
            and pair
            and None not in pair
            and how in ("any", "all")
            and not rings[0][3]
        ):
            (iterable, _, put, _), (i, j), looks_for = rings[0], pair, how == "any"

            def test_pairs(frame: list) -> Any:
                for item in items_of(iterable(frame)):
                    left[0] -= price
                    if left[0] < 0:
                        pulse()
                    if type(item) is tuple and len(item) == 2:
                        frame[i], frame[j] = item
                    else:
                        put(frame, item)
                    if bool(element(frame)) is looks_for:
                        return looks_for
                return not looks_for

            return test_pairs

        def run(frame: list, number: int, take: Any) -> bool:
            iterable, i, put, conditions = rings[number]
            for item in items_of(iterable(frame)):
                left[0] -= price
                if left[0] < 0:
                    pulse()
                if put is None:
                    frame[i] = item
                else:
                    put(frame, item)
                if all(condition(frame) for condition in conditions) and (
                    take(element(frame))
                    if number == len(rings) - 1
                    else run(frame, number + 1, take)
                ):
                    return True
            return False

        if how in ("any", "all"):
            looks_for = how == "any"
            return lambda frame: (
                run(frame, 0, lambda name_node_: bool(name_node_) is looks_for) is looks_for
            )

        def build_all(frame: list) -> Any:
            found = []

            def take(item: Any) -> bool:
                found.append(item)
                if len(found) > LONG:
                    raise ProgramError(f"mehr als {LONG} Einträge")
                return False

            run(frame, 0, take)
            meter.use(len(found))
            return found

        return build_all

    # -- calls ------------------------------------------------------------------------------------
    def _call(self, node: ast.Call, scope: _Scope) -> Any:
        if any(isinstance(argument, ast.Starred) for argument in node.args) or any(
            keyword.arg is None for keyword in node.keywords
        ):
            self._refuse(node, "* und ** in einem Aufruf gibt es hier nicht")
            return lambda frame: None
        if isinstance(node.func, ast.Attribute):
            return self._method(node, scope)
        if not isinstance(node.func, ast.Name):
            self._refuse(node, "aufrufen lässt sich nur ein Name")
            return lambda frame: None
        name = node.func.id
        if name in self.functions:
            return self._own_function(node, name, scope)
        if name in self.own:
            return self._sense_or_hand(node, name, scope)
        if name in COMMANDS:
            return self._command(node, name, scope)
        self._refuse(
            node,
            f"den Befehl {name[:40]} gibt es hier nicht"
            + (f", dafür {_INSTEAD[name]}" if name in _INSTEAD else ""),
        )
        return lambda frame: None

    def _in_order(self, node: ast.Call, names: list[str], scope: _Scope, needed: int) -> Any:
        """The arguments in the order of the names, None for each that is missing; None instead of
        the list if it does not work like that.
        """
        ordered: list = [None] * len(names)
        is_good = len(node.args) <= len(names)
        for i, argument in enumerate(node.args[: len(names)]):
            ordered[i] = self._value(argument, scope)
        for keyword in node.keywords:
            if keyword.arg not in names or ordered[names.index(keyword.arg)] is not None:
                is_good = False
            else:
                ordered[names.index(keyword.arg)] = self._value(keyword.value, scope)
        if not is_good or any(argument is None for argument in ordered[:needed]):
            function: Any = node.func
            wanted = ", ".join(name + ("" if i < needed else "?") for i, name in enumerate(names))
            self._refuse(node, f"{function.id} braucht so viel: {function.id}({wanted})")
            return None
        return ordered

    def _own_function(self, node: ast.Call, name: str, scope: _Scope) -> Any:
        function = self.functions[name]
        names, defaults = function["arguments"], function["defaults"]
        needed = len(names) - len(defaults)
        values = self._in_order(node, names, scope, needed)
        if values is None:
            return lambda frame: None
        for i, value in enumerate(values):
            if value is None:
                constant = defaults[i - needed]
                values[i] = lambda frame, constant=constant: constant
        values, do, blank, frames = (
            tuple(values),
            function["does"],
            function["blank"],
            self.meter.frames,
        )
        count = len(values)

        def call(frame: list) -> Any:
            inner = blank[:]
            inner[1 : count + 1] = [value(frame) for value in values]
            frames.append(inner)
            if len(frames) > DEEP:
                raise ProgramError(f"{name} ruft sich zu oft selbst (höchstens {DEEP} Mal)")
            do[0](inner)
            frames.pop()
            return inner[0]

        return call

    def _sense_or_hand(self, node: ast.Call, name: str, scope: _Scope) -> Any:
        arguments = self.own[name]
        names = [argument.rstrip("?") for argument in arguments]
        self.uses.add(name)
        if (
            node.args
            and isinstance(node.args[0], ast.Constant)
            and isinstance(node.args[0].value, str)
        ):
            self.texts.setdefault(name, []).append(node.args[0].value)
        elif node.args and isinstance(node.args[0], ast.Name) and node.args[0].id in self.words:
            self.texts.setdefault(name, []).append(node.args[0].id)
        values = self._in_order(
            node, names, scope, sum(not argument.endswith("?") for argument in arguments)
        )
        if values is None:
            return lambda frame: None
        while values and values[-1] is None:
            values.pop()
        values, world, meter = (
            [value or (lambda frame: None) for value in values],
            self.world,
            self.meter,
        )

        def do(frame: list) -> Any:
            arguments = [_copy(value(frame), meter, name) for value in values]
            meter.pulse()  # before every grip: is it to stop?
            _enough_headroom(name)
            image_ = meter.images
            since = meter.outside_since = meter.clock()
            try:
                result = world[name](*arguments)
            except _FROM_PYTHON as error:  # an error in reflexes.py, not in the program
                raise RuntimeError(f"{name}: {type(error).__name__}") from error
            if meter.images == image_:  # looking and pressing do not count as calculating
                meter.since += meter.clock() - since
            meter.outside_since = None
            return _copy(result, meter, name)

        return do

    def _command(self, node: ast.Call, name: str, scope: _Scope) -> Any:
        do, at_least, at_most = COMMANDS[name]
        meter = self.meter
        if (
            len(node.args) == 1
            and isinstance(node.args[0], ast.GeneratorExp)
            and name in ("any", "all")
            and not node.keywords
        ):
            return self._comprehension(node.args[0], scope, name)
        if node.keywords:
            return self._with_key(node, name, scope)
        if not at_least <= len(node.args) <= at_most:
            self._refuse(
                node,
                f"{name} braucht {at_least} bis {at_most} Angaben"
                if at_least != at_most
                else f"{name} braucht {at_least} Angabe{'n' if at_least != 1 else ''}",
            )
            return lambda frame: None
        values = [self._value(argument, scope) for argument in node.args]
        if name == "len":
            value = values[0]

            def length(frame: list) -> Any:
                value_ = value(frame)
                return len(value_) if type(value_) is list else _len(meter, value_)

            return length
        if name in ("min", "max") and len(values) == 2:
            (argument, other), is_min = values, name == "min"

            def of_two(frame: list) -> Any:
                x, y = argument(frame), other(frame)
                if type(x) in NUMBER and type(y) in NUMBER:
                    return (y if y < x else x) if is_min else (y if y > x else x)
                return do(meter, x, y)

            return of_two
        if name == "range" and len(values) == 1:
            value = values[0]

            def range_(frame: list) -> Any:
                x = value(frame)
                return range(x) if type(x) is int else _range(meter, x)

            return range_
        if name == "range":  # needs no space, however long it is
            return lambda frame: do(meter, *[value(frame) for value in values])
        if len(values) == 1:
            value = values[0]
            return lambda frame: _new(do(meter, value(frame)), meter)
        return lambda frame: _new(do(meter, *[value(frame) for value in values]), meter)

    def _with_key(self, node: ast.Call, name: str, scope: _Scope) -> Any:
        """min, max and sorted with key=lambda x: ..., in addition default= and reverse=."""
        meter, keywords = self.meter, {keyword.arg: keyword.value for keyword in node.keywords}
        allowed = {
            "min": {"key", "default"},
            "max": {"key", "default"},
            "sorted": {"key", "reverse"},
        }.get(name, set())
        if set(keywords) - allowed or len(node.args) != 1:
            self._refuse(
                node,
                f"{name} kennt diese Angabe nicht"
                if set(keywords) - allowed
                else f"{name} mit key braucht genau eine Folge",
            )
            return lambda frame: None
        items, by = self._value(node.args[0], scope), None
        if "key" in keywords:
            key_node = keywords["key"]
            if (
                isinstance(key_node, ast.Lambda)
                and len(key_node.args.args) == 1
                and not (
                    key_node.args.defaults
                    or key_node.args.vararg
                    or key_node.args.kwarg
                    or key_node.args.kwonlyargs
                    or key_node.args.posonlyargs
                )
                and self._name_ok(key_node.args.args[0].arg, key_node)
            ):
                i = scope.hidden()
                scope.inner.append({key_node.args.args[0].arg: i})
                keyword, price = self._value(key_node.body, scope), _price(key_node.body)
                scope.inner.pop()

                def by(frame: list, x: Any) -> Any:
                    meter.cost(price)
                    frame[i] = x
                    return keyword(frame)
            elif (
                isinstance(key_node, ast.Name)
                and key_node.id in self.functions
                and len(self.functions[key_node.id]["arguments"]) == 1
            ):
                i = scope.hidden()
                scope.inner.append({"key": i})
                keyword = self._own_function(
                    ast.copy_location(
                        ast.Call(
                            key_node, [ast.copy_location(ast.Name("key", ast.Load()), key_node)], []
                        ),
                        key_node,
                    ),
                    key_node.id,
                    scope,
                )
                scope.inner.pop()

                def by(frame: list, x: Any) -> Any:
                    frame[i] = x
                    return keyword(frame)
            else:
                self._refuse(
                    node, "key ist hier lambda x: ... oder eine eigene Funktion mit einer Angabe"
                )
        otherwise = self._value(keywords["default"], scope) if "default" in keywords else None
        reverse = (
            self._value(keywords["reverse"], scope)
            if "reverse" in keywords
            else (lambda frame: False)
        )

        def sort_(frame: list) -> Any:
            everything = list(_items(items(frame), meter))
            if not everything:
                if name == "sorted":
                    return []
                if otherwise is None:
                    raise ProgramError(f"{name} von nichts")
                return otherwise(frame)
            values = (
                [_sortable(by(frame, item)) for item in everything]
                if by is not None
                else _all_sortable(everything, meter)
            )
            numbers = range(len(everything))
            if name == "sorted":
                return _new(
                    [
                        everything[number]
                        for number in sorted(
                            numbers, key=values.__getitem__, reverse=bool(reverse(frame))
                        )
                    ],
                    meter,
                )
            return everything[(min if name == "min" else max)(numbers, key=values.__getitem__)]

        return sort_

    def _method(self, node: ast.Call, scope: _Scope) -> Any:
        attribute: Any = node.func
        name, meter = attribute.attr, self.meter
        if name not in METHOD_NAMES or node.keywords:
            self._refuse(node, f".{name[:30]} gibt es hier nicht")
            return lambda frame: None
        object_, values = (
            self._value(attribute.value, scope),
            [self._value(argument, scope) for argument in node.args],
        )
        if name == "append" and len(values) == 1:
            value = values[0]

            def append(frame: list) -> Any:
                list_ = object_(frame)
                if type(list_) is not list:
                    raise ProgramError(f"{_kind(list_)} hat kein append")
                _append(meter, list_, value(frame))

            return append

        def do(frame: list) -> Any:
            thing = object_(frame)
            if type(thing) is str:
                meter.cost(len(thing) >> 6)
            ability = METHODS.get((type(thing), name))
            if ability is None:
                raise ProgramError(f"{_kind(thing)} hat kein {name}")
            function, at_least, at_most = ability
            if not at_least <= len(values) <= at_most:
                raise ProgramError(f"{name} braucht {at_least} bis {at_most} Angaben")
            return (
                _new(function(meter, thing, *[value(frame) for value in values]), meter)
                if name not in ("pop", "get")
                else function(meter, thing, *[value(frame) for value in values])
            )

        return do


def _enough_headroom(name: str) -> None:
    """A program can nest itself so deeply that a hand only gets a few calls further.

    Then what reaches deep would fail first in it: maybe just the check whether «Kaufen» is there.
    """
    try:
        sys._getframe(sys.getrecursionlimit() - HEADROOM)
    except ValueError:  # it is not that deep yet
        return
    raise ProgramError(f"{name}: zu verschachtelt, zuerst ausrechnen und dann {name} rufen")


def _number_only(value: Any) -> Any:
    if type(value) in NUMBER:
        return value
    raise ProgramError(f"das braucht eine Zahl, nicht {_kind(value)}")


_ORDER = {
    ast.Lt: lambda a, b: _sortable(a) < _sortable(b),
    ast.LtE: lambda a, b: _sortable(a) <= _sortable(b),
    ast.Gt: lambda a, b: _sortable(a) > _sortable(b),
    ast.GtE: lambda a, b: _sortable(a) >= _sortable(b),
}


def keyword_for(error: BaseException) -> tuple[str, str]:
    """(word, place) for the log: the name of the error, with a sentence from here the function that
    said it, plus file and line in this code. Never the sentence itself: it contains what was in
    the program or on the screen.
    """
    from ..common.event_log import kind_of

    word, place, real = (
        "",
        "",
        error.__cause__
        or (error.__context__ if isinstance(error.__context__, _FROM_PYTHON) else None)
        if isinstance(error, ProgramError)
        else error,
    )
    tb = error.__traceback__
    while tb is not None:
        code = tb.tb_frame.f_code
        word, place = (
            code.co_name.strip("_") if code.co_name.isidentifier() else word,
            f"{os.path.basename(code.co_filename)}:{tb.tb_lineno}",
        )
        tb = tb.tb_next
    if real is not None:
        word = kind_of(real)
    return word, place


def _translated(error: Exception) -> str:
    """An error of Python in words, without repeating values from the program."""
    if isinstance(error, IndexError):
        return "diese Stelle gibt es nicht (Liste zu kurz?)"
    if isinstance(error, KeyError):
        return "diesen Schlüssel gibt es nicht"
    if isinstance(error, ZeroDivisionError):
        return "geteilt durch null"
    if isinstance(error, RecursionError):
        return "zu verschachtelt"
    if isinstance(error, MemoryError):
        return "zu viel Speicher"
    if isinstance(error, OverflowError):
        return "die Zahl wird zu gross"
    return "das passt nicht zusammen: " + " ".join(str(error).split())[:100]
