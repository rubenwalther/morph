"""What moves on a 3D model when it is to run ("Lass es laufen", "Lass die Turbine drehen"), and how
everything works together.

The program recognises blades, gears, shafts, wheels, pistons and pipes by itself: by the shape, by
the name and by what sits on what (assembly.py). Claude only says what cannot be known that way
(lauf and tempo for each part). The result is a plan, one entry for each part, and the stage plays
it without Claude (modell.js, bewege): a rotation about an axis (all the way round, or a bit and
back like a balance wheel), a back and forth, or marks that travel along the pipe, and what the part
follows meanwhile.

Pure calculation, and only when something is to run: ordinary drawing costs nothing extra. If in
doubt a part stands still.
"""

from __future__ import annotations

import math
import re
import time
from collections.abc import Callable, Iterable, Sequence
from typing import Any

from ..overlay.board import body
from .assembly import _across, _add, _Build, _cross, _dot, _gap, _unit

KINDS = ("dreht", "pendelt", "fliesst", "steht")
RUN_S = 60  # it runs for this long, then it runs down (modell.js LAUF_MS)
SPEEDS = {"schneller": 1.6, "langsamer": 1 / 1.6, "viel schneller": 2.5, "viel langsamer": 1 / 2.5}


# -- recognised by the name -----------------------------------------------------------------------
def _ends_with(words: str) -> re.Pattern:
    return re.compile(rf"(?:{words})(?:e|n|en|er|s|es)?\b")


_ADDITION = re.compile(
    r"\s(?:der|des|die|den|dem|im|in|mit|von|vom|für|am|an|auf|und|zum|zur|of|with|for|and|the|on|"
    r"to)\b|[,(:/]"
)
# looks like a runner and stands still
GUIDE = _ends_with(
    r"stator|leit(?:schaufel|rad|räder|apparat|kranz|gitter)|guide\s?(?:vane|wheel)|stator\s?vane"
)
STANDS = _ends_with(
    r"stator|leit(?:schaufel|rad|räder|apparat|kranz|gitter)|gehäuse|mantel|hülle|verkleidung|"
    r"ständer|düse|lager|lagerung|au(?:ss|ß)enring|fundament|boden|sockel|rahmen|gestell|halter|"
    r"halterung|"
    r"(?<!planeten)träger|deckel|kammer|motor|generator|getriebe|pumpe|turm|mast|gondel|tank|"
    r"becken|behälter|bremse|sattel|block|zylinder|kopf|gabel|(?:fahr|motor|lenk|steuer)rad|"
    r"(?:rund|glas|steh|mess|erlenmeyer)kolben|"
    r"guide\s?vane|stator\s?vane|housing|casing|case|cover|shell|cowl|cowling|nozzle|bearing|"
    r"outer\s?(?:ring|race)|base|frame|mount|stand|combustor|chamber|tower|nacelle|caliper|brake|"
    r"engine|pump|gearbox|cylinder|head|steering\s?wheel|flask"
)
TURNS = _ends_with(
    r"welle|achse|rad|räder|rotor|läufer|anker|fan|propeller|(?:schiffs|luft)schraube|schnecke|"
    r"spindel|walze|rolle|trommel|nabe|spinner|(?:nasen)?konus|nasenkegel|scheibe|turbine|"
    r"verdicht|kompressor|rührer|rührwerk|ventilator|"
    r"schaufel|(?:rotor|propeller|lüfter|turbinen|rühr)(?:bl(?:att|ätter)|flügel)|innenring|"
    r"reifen|felge|karussell|kreisel|ritzel|zahnkranz|kupplung|shaft|axle|spindle|wheel|gear|"
    r"pinion|sprocket|drum|roller|disk|disc|hub|nose\s?cone|blade|compressor|stirrer|mixer|"
    r"agitator|"
    r"impeller|inner\s?(?:ring|race)|tire|tyre|rim|flywheel|pulley|worm|crankshaft|camshaft"
)
# several of them each turn about an axis of their own
WHEEL = _ends_with(r"rad|räder|reifen|felge|rolle|walze|wheel|tire|tyre|roller|pulley")
CRANK = _ends_with(
    r"kurbel(?:zapfen|wange|arm|kröpfung|scheibe)?|wange|kröpfung|hubzapfen|exzenter|nocke|"
    r"gegengewicht|pedal|crank(?:\s?(?:pin|web|arm|throw))?|cam|counterweight|eccentric"
)
ROD = _ends_with(r"pleuel(?:stange)?|schubstange|con(?:necting)?[\s-]?rod")
PISTON = _ends_with(r"kolben|stössel|piston|plunger")
CRANKSHAFT, SHAFT = _ends_with(r"kurbelwelle|crank\s?shaft"), _ends_with(r"welle|shaft")
PISTON_PART = re.compile(r"\b(?:kolben|piston)")  # piston rod, piston ring, piston pin
CARRIER = _ends_with(r"planetenträger|steg|carrier")
CAGE = _ends_with(r"käfig|cage")
BALLS = _ends_with(r"kugel|wälzkörper|rolle|nadel|ball|roller|needle")
FLOW = _ends_with(
    r"rohr|röhre|leitung|kanal|kanäle|schlauch|schläuche|ader|arterie|vene|aorta|kapillare|gefäss|"
    r"gefäß|fluss|bach|zulauf|ablauf|umlauf|vorlauf|rücklauf|(?:zu|ab)fluss|kreislauf|strom|"
    r"strömung|wasser|dampf|luft|gas|blut|öl|abgas|"
    r"auspuff|anschluss|verbindung|schlamm|pipe|pipeline|duct|tube|hose|line|artery|arteries|vein|"
    r"vessel|capillary|canal|river|flow|stream|inlet|outlet|intake|exhaust|water|steam|air|fuel|"
    r"blood|sewer|drain"
)
NO_FLOW = _ends_with(
    r"geländer|griff|henkel|bügel|stange|strebe|kabel|draht|seil|bein|fühler|tentakel|geissel|"
    r"schwanz|rahmen|gabel|lenker|bindung|strang|stränge|rückgrat|antenne|wurzel|zweig|stiel|nerv|"
    r"axon|faser|handle|rail|rope|cable|wire|leg|frame|"
    r"strand|backbone|flagellum|flagella|bond|fibre|fiber|nerve|root|stem|dampfer"
)
SUN, MOON = _ends_with(r"sonne|sun|stern|star"), _ends_with(r"mond|moon")
PLANET = _ends_with(
    r"merkur|venus|erde|mars|jupiter|saturn|uranus|neptun|pluto|planet|komet|mercury|earth|"
    r"neptune|comet"
)
HAND = _ends_with(r"zeiger|hand")
# how fast compared with the second hand
TIME_UNITS = (
    (re.compile(r"sekunde|second"), 1.0),
    (re.compile(r"minute|(?:gro(?:ss|ß)|lang)er?\s|long\s|big\s"), 1 / 60),
    (re.compile(r"stunde|hour|(?:klein|kurz)er?\s|short\s|little\s"), 1 / 720),
)
# this is what Claude calls the hands as well
ONLY_TIME = re.compile(
    r"(?:(?:der|die|the)\s+)?(?:stunden?|hours?|minuten?|minutes?|sekunden?|seconds?)"
)
DIAL = re.compile(r"zifferblatt|\bdial\b|(?:clock|watch)\s?face")
BALANCE = _ends_with(
    r"unruh(?:reif|ring|rad|feder|spirale|welle|schenkel|speiche|schraube)?|spiralfeder|"
    r"balance\s?(?:wheel|spring|staff)|hairspring"
)
ESCAPEMENT = re.compile(r"unruh|hemmung|escapement|balance\s?wheel")
# only in a watch: the "Anker" of an electric motor turns
PALLET = _ends_with(
    r"anker(?:gabel)?|ankerpaletten?|pallet(?:\s?fork)?|(?:pallet|escapement)\s?(?:lever|anchor)"
)
PENDULUM = _ends_with(
    r"pendel(?:stange|stab|scheibe|linse|gewicht|kugel|arm)?|pendulum(?:\s?(?:rod|bob|arm|"
    r"weight))?"
)
# what swings back and forth: (how far to each side, how often compared with one turn of the
# fastest)
SWINGS = {"unruh": (1.9, 2.6), "anker": (0.16, 2.6), "pendel": (0.3, 2.0), "": (0.5, 2.0)}


def _named_like(pattern: re.Pattern, text: str) -> int:
    """Where the pattern last fits in the main word (its end), 0: not at all.

    "Rotor der Pumpe" is a rotor, "pump impeller" a runner.
    """
    main_word = _ADDITION.split(text.lower(), maxsplit=1)[0]
    return max((match.end() for match in pattern.finditer(main_word)), default=0)


# -- the plan -------------------------------------------------------------------------------------
class _Plan:
    def __init__(self, parts: list[dict], extra: dict[int, str]) -> None:
        self.parts, self.extra = parts, extra
        self.build = _Build(parts, lambda name, part: [])
        self.things, self.extent, self.exact = (
            self.build.things,
            self.build.extent,
            self.build.exact,
        )
        self.axes: dict[int, tuple] = {}
        # hands of a clock and how fast they are compared with the second hand
        self.hands: dict[int, float] = {}
        # their common axis, and from which side one reads the clock
        self.clock: Any = None
        self.front = 1
        self._find_hands()
        # what hangs on something and swings -> (the thread or rod it belongs to, how far from the
        # vertical it was drawn)
        self.hanging: dict[int, tuple[int, float]] = {}
        # what cannot swing there -> (the thread, rod or spring, the way both go instead)
        self.along: dict[int, tuple[int, list[float]]] = {}
        self._find_loads()
        self.has_escapement = bool(self.hands) or any(
            ESCAPEMENT.search(self.text(i).lower()) for i in self.things
        )
        self.kind = [self._kind_of(i) if i in self.things else "" for i in range(len(parts))]
        self.plan: list[Any] = [None] * len(parts)  # a dict for every part that moves
        self._parent = list(range(len(parts)))  # what runs together
        # (piston, rod, what drives it, axis, ends of the rod, direction of the piston, crank arm)
        self.cranks: list[tuple] = []

    # -- questions about one part -----------------------------------------------------------------
    def text(self, i: int) -> str:
        return str(self.parts[i].get("text", ""))

    def is_named(self, pattern: re.Pattern, i: int) -> bool:
        return bool(_named_like(pattern, self.text(i)))

    def _kind_of(self, i: int) -> str:
        part = self.parts[i]
        if i in self.hands:
            return "dreht"
        if self._swings(i, self.extra.get(i) or part.get("lauf") or ""):
            return "schwingt"
        # the disc at the bottom of the pendulum is no wheel
        if self.is_named(PENDULUM, i) and part.get("lauf") != "dreht":
            return ""
        if wanted := self.extra.get(i) or part.get("lauf"):
            # these go with what they sit on
            return (
                wanted
                if wanted not in ("dreht", "pendelt")
                or not (self.is_named(ROD, i) or wanted == "dreht" and self.is_named(CRANK, i))
                else ""
            )
        if part["art"] in ("linie", "pfeil"):
            return ""
        if part["art"] in ("schaufeln", "zahnrad"):
            return "steht" if self.is_named(GUIDE, i) else "dreht"
        stands, turns = _named_like(STANDS, self.text(i)), _named_like(TURNS, self.text(i))
        if _named_like(PISTON, self.text(i)) > stands and part["art"] in (
            "zylinder",
            "quader",
            "drehkoerper",
        ):
            return "pendelt"
        if stands > turns or stands and stands == turns:
            return "steht"
        if (
            turns
            and not self.is_named(CRANK, i)
            and (
                part.get("mal", 1) > 1
                and "um" in part
                or part["art"] in ("zylinder", "drehkoerper", "ring", "kugel", "feder")
                or part["art"] == "rohr"
                and len(part["punkte"]) > 2
            )
        ):
            return "dreht"
        is_long = (
            part["art"] == "rohr"
            or part["art"] == "zylinder"
            and math.dist(*part["punkte"]) > 2 * part["r"]
        )
        if (
            is_long
            and not self.is_named(NO_FLOW, i)
            and not self.is_named(ROD, i)
            and (
                self.is_named(FLOW, i)
                or part["art"] == "rohr"
                and part.get("von")
                and part.get("nach")
            )
        ):
            return "fliesst"
        return ""

    # -- clocks and what swings back and forth ----------------------------------------------------
    def _find_hands(self) -> None:
        """By the name, or because long parts turn about the same axis at different speeds.

        Afterwards all of them turn about one common axis.
        """
        long_parts = [
            i
            for i in self.things
            if self.parts[i].get("mal", 1) == 1
            and self.parts[i].get("lauf") != "steht"
            and self.parts[i]["art"]
            in ("platte", "quader", "linie", "pfeil", "zylinder", "drehkoerper")
        ]
        is_clock = any(
            self.is_named(HAND, i) or DIAL.search(self.text(i).lower()) or self.is_named(BALANCE, i)
            for i in self.things
        )
        self.hands = {
            i: ratio
            for i in long_parts
            if (
                self.is_named(HAND, i)
                or (is_clock or "um" in self.parts[i])
                and ONLY_TIME.fullmatch(self.text(i).strip().lower())
            )
            and (
                ratio := next(
                    (ratio for unit, ratio in TIME_UNITS if unit.search(self.text(i).lower())), None
                )
            )
        }
        if not self.hands:
            unnamed = [
                i
                for i in long_parts
                if (part := self.parts[i]).get("lauf") == "dreht"
                and part.get("tempo")
                and "um" in part
                and not self.text(i)
                and self.distance(self.things[i].middle, self.axis(i))
                > 0.15 * self.reach_from(i, self.axis(i))
            ]
            unnamed = [i for i in unnamed if self.same_axis(self.axis(unnamed[0]), self.axis(i))]
            speed = sorted({abs(self.parts[i]["tempo"]) for i in unnamed}, reverse=True)
            steps = (
                (1.0, 1 / 60, 1 / 720)
                if len(speed) == 3 and speed[0] > 5 * speed[2]
                else (1 / 60, 1 / 720)
                if len(speed) == 2 and 8 < speed[0] / speed[1] < 27
                else (1.0, 1 / 60)
                if len(speed) == 2 and 27 <= speed[0] / speed[1] < 100
                else ()
            )
            self.hands = {
                i: steps[speed.index(abs(self.parts[i]["tempo"]))] for i in unnamed if steps
            }
        if not self.hands:
            return
        fastest = max(self.hands.values())
        self.hands = {i: ratio / fastest for i, ratio in self.hands.items()}
        round_parts = sorted(
            (
                i
                for i in self.things
                if i not in self.hands
                and self.parts[i]["art"] in ("ring", "zylinder", "drehkoerper", "zahnrad")
                and self.parts[i].get("mal", 1) == 1
            ),
            key=lambda i: -self.things[i].volume,
        )
        own = [self.axis(i) for i in self.hands if "um" in self.parts[i]]
        direction = (
            own[0][1] if own else self.axis(round_parts[0])[1] if round_parts else [0.0, 0.0, 1.0]
        )
        places = (
            [axis[0] for axis in own]
            + [self.axis(i)[0] for i in round_parts if abs(_dot(self.axis(i)[1], direction)) > 0.99]
            + [end for i in self.hands for end in self.ends(i)]
        )

        def hands_near(place: Any) -> int:
            # how many hands reach this axis
            return sum(
                self.things[i].nearest(
                    _add(place, direction, _dot(_add(self.things[i].middle, place, -1), direction))
                )[0]
                <= 0.04 * self.extent
                for i in self.hands
            )

        # if equally many, the first one: what Claude itself named as the axis
        self.clock = max(places, key=hands_near), direction
        for i in self.hands:
            self.axes[i] = self.clock
        dial = next((i for i in self.things if DIAL.search(self.text(i).lower())), None)
        # the hands lie behind the dial: one reads them from the other side
        if (
            dial is not None
            and _dot(
                _add(self.things[dial].middle, self.things[min(self.hands)].middle, -1), direction
            )
            > self.exact
        ):
            self.front = -1

    def _find_loads(self) -> None:
        """What hangs on a thread, a rod or a spring and should go back and forth.

        On something firm both swing about the upper end; on a spring, over a pulley or in a guide
        the load goes the way of what it hangs on. Claude seldom calls that a pendulum ("Faden",
        "Kugel"), and without this every part would slide along its own longest side.
        """
        for i, part in enumerate(self.parts):
            if (
                i not in self.things
                or part["art"] not in ("linie", "zylinder", "quader", "feder")
                or not self._may_hang(i)
                or self.is_named(ROD, i)
            ):
                continue
            low, high = sorted(self.ends(i), key=lambda end: end[1])
            length, is_spring = math.dist(low, high), part["art"] == "feder"
            if not is_spring and (
                high[1] - low[1] < 0.6 * length or length < 6 * self._thickness(i)
            ):
                continue
            load = self._load_at(low, i)
            if is_spring and not self._is_wanted(i, load):  # it lies: the load is at the other end
                low, high, load = high, low, self._load_at(high, i)
            if not load or not self._is_wanted(i, load):
                continue
            if not is_spring and self._can_swing(i, low, high, load):
                self._hang(i, low, high, load)
            else:
                for j in load:
                    self.along[j] = i, _unit(_add(high, low, -1))

    def _is_wanted(self, thread: int, load: list[int]) -> bool:
        return "pendelt" in {self._wish(j) for j in (thread, *load)}

    def _load_at(self, point: list, thread: int) -> list[int]:
        """Without what is firm there, unless it is to move."""
        return [
            j
            for j in self._at_point(point, thread)
            if self.parts[j]["art"] != "feder"
            and self._may_hang(j)
            and (self._wish(j) or not self.is_named(STANDS, j))
        ]

    def _can_swing(self, i: int, low: list, high: list, load: list[int]) -> bool:
        above = self._at_point(high, i)
        if any(self._moves(j) for j in above) or set(self._at_point(low, i)) - set(load):
            return False
        # in a guide, a cylinder or a shaft there is no room for it
        return not any(
            all(thing.box[0][k] <= self.things[j].middle[k] <= thing.box[1][k] for k in range(3))
            for other, thing in self.things.items()
            if other not in (i, *above, *load)
            for j in (i, *load)
        )

    def _hang(self, i: int, low: list, high: list, load: list[int]) -> None:
        together = [i, *load]
        angle, direction = 0.0, [0.0, 0.0, 1.0]
        other = next((self.hanging[j][0] for j in load if j in self.hanging), None)
        across = _cross(_add(low, high, -1), [0.0, -1.0, 0.0])
        aside = math.hypot(*across) / math.dist(low, high)
        # on two threads it swings about the line between their upper ends
        if other is not None and math.dist(top := self.axes[other][0], high) > self.exact:
            direction = _unit(_add(high, top, -1))
            together += [j for j, (thread, _) in self.hanging.items() if thread == other]
        elif aside > 0.05:
            angle, direction = math.asin(min(aside, 1.0)), _unit(across)
        for j in together:
            self.axes[j], self.hanging[j] = (high, direction), (i, angle)

    def _wish(self, i: int) -> str:
        return self.extra.get(i) or self.parts[i].get("lauf") or ""

    def _may_hang(self, i: int) -> bool:
        part = self.parts[i]
        return (
            self._wish(i) in ("", "pendelt")
            and "um" not in part
            and part.get("mal", 1) == 1
            and part["art"] != "pfeil"
            and not self.is_named(PISTON, i)
            and not PISTON_PART.search(self.text(i).lower())
        )

    def _moves(self, i: int) -> bool:
        """Something that turns, slides or gives way: nothing swings on it."""
        return (
            self._wish(i) not in ("", "steht")
            or self.parts[i]["art"] in ("feder", "zahnrad", "schaufeln")
            or _named_like(TURNS, self.text(i)) > _named_like(STANDS, self.text(i))
        )

    def _at_point(self, point: list, without: int) -> list[int]:
        return [
            j
            for j, thing in self.things.items()
            if j != without and thing.nearest(point)[0] <= 10 * self.exact
        ]

    def _thickness(self, i: int) -> float:
        part = self.parts[i]
        if part["art"] == "zylinder":
            return float(2 * part["r"])
        return float(sorted(self.things[i].size)[1]) if part["art"] == "quader" else 0.0

    def _swings(self, i: int, wanted: str) -> bool:
        """A balance wheel, a pendulum, a lever: it turns a bit and back again instead of going
        round or sliding.
        """
        part = self.parts[i]
        if i in self.hanging:
            return True
        if wanted in ("steht", "fliesst") or part.get("mal", 1) > 1:
            return False
        if self.is_named(BALANCE, i) or self.has_escapement and self.is_named(PALLET, i):
            # otherwise it would turn about its vertical
            if self.is_named(PALLET, i) and "um" not in part and part["art"] == "quader":
                self.axes[i] = (
                    self.things[i].middle,
                    self.clock[1] if self.clock else [0.0, 0.0, 1.0],
                )
            return part["art"] not in ("linie", "pfeil", "rohr", "kugel") and not (
                part["art"] == "feder" and not wanted
            )
        if self.is_named(PENDULUM, i):
            low, high = sorted(self.ends(i), key=lambda p: p[1])
            if "um" in part:
                return True
            # the disc at the bottom goes with the rod
            if high[1] - low[1] < 0.6 * math.dist(low, high) or high[1] - low[1] < 1.5 * max(
                self.things[i].size[0], self.things[i].size[2]
            ):
                return False
            self.axes[i] = high, [0.0, 0.0, 1.0]
            return True
        if (
            wanted != "pendelt"
            or self.is_named(PISTON, i)
            or self.is_named(ROD, i)
            or PISTON_PART.search(self.text(i).lower())
        ):
            return False
        # the staff of the balance wheel as well
        if part["art"] in ("ring", "zahnrad", "schaufeln") or any(
            self.is_named(BALANCE, j) and j != i and self.same_axis(self.axis(i), self.axis(j))
            for j in self.things
            if self.has_escapement
        ):
            return True
        # along its axis: it slides
        return "um" in part and not (
            part["art"] in ("zylinder", "drehkoerper", "feder", "quader")
            and abs(_dot(self.direction(i), self.axis(i)[1])) > 0.99
            and self.distance(self.things[i].middle, self.axis(i)) < 0.02 * self.extent
        )

    def _swing(self, i: int) -> dict:
        how = (
            "unruh"
            if self.is_named(BALANCE, i)
            else "pendel"
            if self.is_named(PENDULUM, i) or i in self.hanging
            else "anker"
            if self.has_escapement and self.is_named(PALLET, i)
            else ""
        )
        angle, rate = SWINGS[how]
        if not how and (speed := abs(self.parts[i].get("tempo", 1.0))):
            rate *= min(max(speed, 0.25), 2.0)
        axis = self.axis(i)
        # drawn aside, it begins there and swings just as far to the other side
        _, aside = self.hanging.get(i, (i, 0.0))
        return {
            "um": axis,
            "schwingt": aside or angle,
            **({"mitte": aside, "ab": -math.pi / 2} if aside else {}),
            "w": rate,
            "z": 1,
            **(
                {"folgt": True}
                if self.distance(self.things[i].middle, axis) > 0.2 * self.reach_from(i, axis)
                else {}
            ),
        }

    def axis(self, i: int) -> tuple[list, list]:
        """What it turns about: (point, direction).

        All of them face the same way, no matter from which side Claude gave their axis.
        """
        if i not in self.axes:
            part = self.parts[i]
            kind, points, about = part["art"], part["punkte"], part.get("um")
            if about and not (
                part.get("mal", 1) > 1
                and (kind in ("zahnrad", "schaufeln") or self.is_named(WHEEL, i))
            ):
                start, end = about
            elif kind == "kugel":
                start, end = (
                    points[0],
                    points[1]
                    if len(points) > 1 and math.dist(*points) > 1e-9
                    else _add(points[0], [0, 1, 0]),
                )
            elif kind == "ring":
                start, end = (
                    points[0],
                    points[1]
                    if len(points) > 1 and math.dist(*points) > 1e-9
                    else _add(points[0], [0, 0, 1]),
                )
            elif kind == "quader":
                start = [(one + other) / 2 for one, other in zip(*points, strict=False)]
                end = _add(start, [0, 1, 0])
            elif kind == "platte":
                start = [sum(point[k] for point in points) / len(points) for k in range(3)]
                end = _add(
                    start,
                    _unit(
                        [
                            sum(
                                normal[k]
                                for normal in (
                                    _cross(_add(one, points[0], -1), _add(other, points[0], -1))
                                    for one, other in zip(points, points[1:], strict=False)
                                )
                            )
                            for k in range(3)
                        ]
                    ),
                )
            else:
                start, end = (
                    points[0],
                    points[-1] if math.dist(points[0], points[-1]) > 1e-9 else points[1],
                )
            direction = _unit(_add(end, start, -1))
            self.axes[i] = (
                start,
                direction if max(direction, key=abs) > 0 else [-one for one in direction],
            )
        return self.axes[i]

    def distance(self, point: Sequence[float], axis: Sequence) -> float:
        """How far a point lies beside an axis."""
        offset = _add(point, axis[0], -1)
        return math.hypot(*_add(offset, axis[1], -_dot(offset, axis[1])))

    def same_axis(self, one: Any, other: Any) -> bool:
        return _dot(one[1], other[1]) > 0.995 and self.distance(other[0], one) < 0.02 * self.extent

    def is_near(self, i: int, j: int, factor: float = 1.0) -> bool:
        return (
            _gap(self.things[i], self.things[j], limit=self.exact * factor)[0]
            <= self.exact * factor
        )

    def reach_from(self, i: int, axis: Sequence) -> float:
        """How far it reaches from this axis."""
        part = self.parts[i]
        if self.same_axis(axis, self.axis(i)) and part["art"] not in (
            "quader",
            "platte",
            "rohr",
            "kugel",
        ):
            return max(
                part["r"],
                part.get("r2", 0.0) if part["art"] != "ring" else part["r"] + part.get("r2", 0.0),
                *(radius for _, radius in part.get("profil", ())),
                0.0,
            )
        low, high = self.things[i].box
        return max(
            self.distance([(low, high)[a][0], (low, high)[b][1], (low, high)[c][2]], axis)
            for a in (0, 1)
            for b in (0, 1)
            for c in (0, 1)
        )

    # -- what runs together -----------------------------------------------------------------------
    def group(self, i: int) -> int:
        while self._parent[i] != i:
            i = self._parent[i]
        return i

    def join(self, i: int, j: int) -> None:
        first, second = sorted((self.group(i), self.group(j)))
        self._parent[second] = first

    # -- turning ----------------------------------------------------------------------------------
    def turn(self) -> None:
        # a hub as a sphere does not say what it turns about: it goes with what it sits on
        for i, part in enumerate(self.parts):
            if (
                self.kind[i] == "dreht"
                and part["art"] == "kugel"
                and len(part["punkte"]) < 2
                and "um" not in part
                and not part.get("lauf")
                and i not in self.extra
            ):
                self.kind[i] = ""
        wheels = [i for i, kind in enumerate(self.kind) if kind == "dreht"]
        set_of = {i: i for i in wheels}  # what sits together on the same axis turns the same

        def head(i: int) -> int:
            while set_of[i] != i:
                i = set_of[i]
            return i

        # also without a name
        shafts = [
            i
            for i in self.things
            if i not in wheels
            and not self.kind[i]
            and self.parts[i]["art"] == "zylinder"
            and "mal" not in self.parts[i]
        ]
        for n, i in enumerate(wheels):
            for j in wheels[n + 1 :]:
                if (
                    head(i) != head(j)
                    and not self.each_alone(i)
                    and not self.each_alone(j)
                    and self.same_axis(self.axis(i), self.axis(j))
                    and not self._different(i, j)
                    and (self.sits_on(i, j) or self._one_shaft(i, j, shafts))
                ):
                    set_of[max(head(i), head(j))] = min(head(i), head(j))
        wanted: dict[int, float] = {}
        for i in wheels:
            if self.parts[i].get("tempo"):
                wanted.setdefault(head(i), self.parts[i]["tempo"])
        speeds, orbits = self._gear_speeds(wheels, head, wanted)
        wheels = [i for i in wheels if self.kind[i] == "dreht"]
        for i in wheels:
            part, each_alone = self.parts[i], self.each_alone(i)
            is_round = part["art"] in ("zylinder", "drehkoerper", "ring", "kugel") and not part.get(
                "um"
            )
            self.plan[i] = {
                "um": self.axis(i),
                "w": speeds[head(i)],
                **({"je": True} if each_alone else {}),
                **(
                    {"bahn": orbits[i][0], "wb": orbits[i][1], "folgt": True} if i in orbits else {}
                ),
                **({"strich": self.axis(i)} if is_round else {}),
                "z": part["anzahl"]
                if part["art"] in ("schaufeln", "zahnrad")
                else part.get("mal", 1)
                if part.get("um")
                else 1,
            }
            if i in self.hands or part.get("um") and part.get("mal", 1) == 1:
                self.plan[i]["folgt"] = True
            self.join(i, head(i))
        swinging = [i for i, kind in enumerate(self.kind) if kind == "schwingt"]
        # the crossbar of the balance wheel often has no name: it swings with it
        for i in sorted(
            swinging, key=lambda i: not (self.is_named(BALANCE, i) or self.is_named(PENDULUM, i))
        ):
            leader = next(
                (
                    j
                    for j in swinging
                    if self.plan[j]
                    and (self.is_named(BALANCE, j) or self.is_named(PENDULUM, j))
                    and self.same_axis(self.axis(j), self.axis(i))
                ),
                None,
            )
            self.plan[i] = self._swing(i) | (
                {key: self.plan[leader][key] for key in ("schwingt", "w")}
                if leader is not None
                else {}
            )
        for i, (rod, _) in self.hanging.items():
            self.join(i, rod)
        self._take_along(swinging + wheels)

    def each_alone(self, i: int) -> bool:
        """Several of them, and each turns about its own axis: wheels of a car, planet gears."""
        part = self.parts[i]
        if part.get("mal", 1) < 2:
            return False
        axis = self.axis(i)
        if "um" in part:
            return not (
                self.distance(part["um"][0], axis) < 0.02 * self.extent
                and self.distance(part["um"][1], axis) < 0.02 * self.extent
            )
        return self.distance(_add(axis[0], part["schritt"]), axis) > 0.02 * self.extent

    def sits_on(self, i: int, j: int) -> bool:
        """On the same axis: does one sit on the other?

        Claude often leaves a gap between shaft and blades. A ring gear runs around the gear inside
        it.
        """
        one, other = self.parts[i], self.parts[j]
        if self.is_near(i, j):
            return True
        if (
            any(part["art"] == "zahnrad" and part.get("r2", 0) > part["r"] for part in (one, other))
            or one["art"] == other["art"] == "zahnrad"
        ):
            return False
        direction = self.axis(i)[1]
        (low, high), (other_low, other_high) = (
            sorted(
                sum(corner[k] * direction[k] for k in range(3))
                for corner in self.things[number].box
            )
            for number in (i, j)
        )
        return min(high, other_high) > max(low, other_low) - (
            0.05 * self.extent if self.is_named(SHAFT, i) or self.is_named(SHAFT, j) else 0
        )

    def _one_shaft(self, i: int, j: int, shafts: list[int]) -> bool:
        """Two wheels one behind the other that do not touch: Claude gave both the same speed, or a
        shaft goes through both. On the axis of the hands several shafts lie inside each other.
        """
        if self.parts[i].get("tempo") and self.parts[i].get("tempo") == self.parts[j].get("tempo"):
            return True
        rotor = [
            number
            for number in (i, j)
            if self.parts[number]["art"] == "schaufeln"
            or self.parts[number].get("mal", 1) > 1
            and "um" in self.parts[number]
        ]
        # the gear behind the rotor of a wind turbine: the shaft in between is inside the nacelle
        if len(rotor) == 1 and self.parts[i + j - rotor[0]]["art"] == "zahnrad":
            return True
        return not (self.clock and self.same_axis(self.axis(i), self.clock)) and any(
            self.parts[number]["r"]
            < min(self.reach_from(i, self.axis(i)), self.reach_from(j, self.axis(j)))
            and self.same_axis(self.axis(number), self.axis(i))
            and self.is_near(number, i)
            and self.is_near(number, j)
            for number in shafts
        )

    def _different(self, i: int, j: int) -> bool:
        """Claude gave each a speed of its own: two shafts inside each other.

        And a hand only goes with its own kind, never with the wheel behind it.
        """
        if i in self.hands or j in self.hands:
            return self.hands.get(i) != self.hands.get(j)
        one, other = self.parts[i].get("tempo"), self.parts[j].get("tempo")
        return bool(one and other and one != other)

    def mesh(self, i: int, j: int, deeper: float = 0.0) -> tuple[float, list] | None:
        """Do two gears mesh?

        (how much faster j turns, direction from i to where they mesh). deeper: this much too close
        still counts.
        """
        one, other, (point, direction), (other_point, other_direction) = (
            self.parts[i],
            self.parts[j],
            self.axis(i),
            self.axis(j),
        )
        if one["art"] != "zahnrad" or other["art"] != "zahnrad":
            return None
        way = _add(other_point, point, -1)
        if abs(_dot(direction, other_direction)) > 0.99:
            across = _add(way, direction, -_dot(way, direction))
            distance, ends = (
                math.hypot(*across),
                [
                    sorted(_dot(_add(end, point, -1), direction) for end in part["punkte"])
                    for part in (one, other)
                ],
            )
            if (
                min(ends[0][1], ends[1][1]) - max(ends[0][0], ends[1][0]) < -0.01 * self.extent
                or distance < 1e-9
            ):
                return None
            rings = [part.get("r2", 0) > part["r"] for part in (one, other)]
            wanted = abs(one["r"] - other["r"]) if any(rings) else one["r"] + other["r"]
            # the module: this is how high a tooth stands above the pitch circle
            tooth = 2 * max(one["r"] / one["anzahl"], other["r"] / other["anzahl"])
            if (
                all(rings)
                or any(rings)
                and rings[0] != (one["r"] > other["r"])
                or not -max(2 * tooth, 0.06 * wanted, deeper * wanted)
                <= distance - wanted
                <= max(2 * tooth, 0.06 * wanted)
            ):
                return None
            towards = _unit(across)
            # seen from the small gear, they mesh on the side where the centre of the ring gear is
            # not
            if rings[1]:
                towards = [-x for x in towards]
            return (1 if any(rings) else -1) * math.copysign(
                1, _dot(direction, other_direction)
            ) * one["anzahl"] / other["anzahl"], towards
        if abs(_dot(direction, other_direction)) > 0.8 or not self.is_near(i, j, 3):
            return None

        def on_edge(middle: Any, normal: Any, radius: float, target: Any) -> list[float]:
            # bevel gears: where they mesh both run equally fast in the same direction
            return _add(
                middle,
                _unit(
                    _add(_add(target, middle, -1), normal, -_dot(_add(target, middle, -1), normal))
                ),
                radius,
            )

        contact = [
            (x + y) / 2
            for x, y in zip(
                on_edge(point, direction, one["r"], other_point),
                on_edge(other_point, other_direction, other["r"], point),
                strict=False,
            )
        ]
        same_way = _dot(
            _cross(direction, _add(contact, point, -1)),
            _cross(other_direction, _add(contact, other_point, -1)),
        )
        return (
            (
                math.copysign(one["anzahl"] / other["anzahl"], same_way),
                _unit(_add(contact, point, -1)),
            )
            if abs(same_way) > 1e-9
            else None
        )

    def _gear_speeds(
        self, wheels: list[int], head: Callable[[int], int], wanted: dict
    ) -> tuple[dict, dict]:
        """How fast each set turns, and which gears travel around another one meanwhile (planetary
        gear with a fixed ring gear).
        """
        gears = [
            i
            for i, carrier in enumerate(self.parts)
            if carrier["art"] == "zahnrad" and i in self.things
        ]
        links = [
            (i, j, meshed[0])
            for n, i in enumerate(gears)
            for j in gears[n + 1 :]
            if (meshed := self.mesh(i, j))
        ]
        speeds, orbits, carriers = (
            {},
            {},
            [i for i in wheels if self.is_named(CARRIER, i)]
            + [
                i
                for i in self.things
                if self.is_named(CARRIER, i) and i not in wheels and self.kind[i] != "steht"
            ],
        )
        for ring in [i for i in gears if self.parts[i].get("r2", 0) > self.parts[i]["r"]]:
            planets = [j if i == ring else i for i, j, _ in links if ring in (i, j)]
            sun = next(
                (
                    wheel
                    for wheel in gears
                    if wheel != ring
                    and wheel not in planets
                    and self.same_axis(self.axis(ring), self.axis(wheel))
                    and any({wheel, planet} == {i, j} for planet in planets for i, j, _ in links)
                ),
                None,
            )
            if (
                sun is None
                or self.kind[sun] != "dreht"
                or not (self.kind[ring] == "steht" or carriers)
                or any(self.kind[planet] != "dreht" for planet in planets)
            ):
                continue
            sun_teeth, ring_teeth, sun_speed = (
                self.parts[sun]["anzahl"],
                self.parts[ring]["anzahl"],
                wanted.get(head(sun), 1.0),
            )
            carrier_speed = sun_speed * sun_teeth / (sun_teeth + ring_teeth)
            speeds[head(sun)] = sun_speed
            self.kind[ring] = "steht"
            for planet in planets:
                speeds[head(planet)] = (
                    -(sun_speed - carrier_speed) * sun_teeth / self.parts[planet]["anzahl"]
                )
                orbits[planet] = (self.axis(sun), carrier_speed)
                self.join(planet, sun)
            for carrier in carriers:
                self.kind[carrier] = "dreht"
                self.plan[carrier] = {"um": self.axis(sun), "w": carrier_speed, "z": 1}
                self.join(carrier, sun)
        links = [
            (i, j, factor)
            for i, j, factor in links
            if self.kind[i] == self.kind[j] == "dreht" and i not in orbits and j not in orbits
        ]
        for i, j, _ in links:
            self.join(i, j)
        for start in dict.fromkeys(
            [*(current for current in wanted if current not in speeds), *(head(i) for i in wheels)]
        ):
            if start in speeds:
                continue
            # first only the ratio: two gears that mesh always turn in opposite directions and
            # according to their teeth, whatever else Claude says
            ratios, queue = {start: 1.0}, [start]
            for current in queue:
                for i, j, factor in links:
                    for one, other, gear_ratio in ((i, j, factor), (j, i, 1 / factor)):
                        if (
                            head(one) == current
                            and head(other) not in ratios
                            and head(other) not in speeds
                        ):
                            ratios[head(other)] = ratios[current] * gear_ratio
                            queue.append(head(other))
            scale = self._speed(
                ratios,
                wanted,
                {current: [i for i in wheels if head(i) == current] for current in ratios},
            )
            speeds |= {current: ratio * scale for current, ratio in ratios.items()}
        for i in wheels:
            if i not in speeds and i in carriers and self.plan[i]:
                speeds[head(i)] = self.plan[i]["w"]
        return speeds, orbits

    def _speed(self, ratios: dict, wanted: dict, wheels: dict) -> float:
        """What turns the ratio into the speed: what Claude said first, otherwise the fastest wheel
        is the measure. In a clock the hands set it.
        """
        scale = next((wanted[head] / ratios[head] for head in wanted if head in ratios), None)
        if self.clock is None:
            return float(scale) if scale else 1 / max(map(abs, ratios.values()))
        everything = [(head, i) for head, members in wheels.items() for i in members]
        hand = next(
            (self.hands[i] / ratios[head] for head, i in everything if i in self.hands), None
        )
        second = next(
            (
                1 / ratios[head]
                for head, i in everything
                if self.is_named(WHEEL, i)
                and TIME_UNITS[0][0].search(self.text(i).lower())
                and any(TIME_UNITS[0][0].search(self.text(j).lower()) for j in self.hands)
            ),
            None,
        )
        # its measure is its own fastest hand
        if (
            scale
            and not hand
            and (
                j := next(
                    (
                        j
                        for j, ratio in self.hands.items()
                        if ratio == 1 and self.parts[j].get("tempo")
                    ),
                    None,
                )
            )
            is not None
        ):
            scale /= abs(self.parts[j]["tempo"])
        for head, i in everything:  # a wheel to which Claude gave the same speed as to a hand
            for j in sorted(self.hands, key=lambda j: -self.hands[j]):
                if (
                    not hand
                    and not second
                    and self.parts[i].get("tempo")
                    and abs(self.parts[i]["tempo"]) == abs(self.parts[j].get("tempo", 0))
                ):
                    second = self.hands[j] / ratios[head]
        scale = abs(hand or second or scale or 1 / max(map(abs, ratios.values())))
        # what sits on the axis of the hands turns clockwise like them
        centre = next(
            (head for head, i in everything if self.same_axis(self.axis(i), self.clock)),
            next(iter(ratios)),
        )
        return math.copysign(scale, -self.front * ratios[centre])

    def _take_along(self, wheels: list[int]) -> None:
        """What sits on something that turns goes round with it: cone, spokes, bolts, crank pins."""
        open_ = [
            i
            for i in wheels
            if self.plan[i] and "bahn" not in self.plan[i] and not self.plan[i].get("je")
        ]
        free = [
            i
            for i in self.things
            if not self.kind[i]
            and self.plan[i] is None
            and self.parts[i]["art"] not in ("linie", "pfeil")
        ]
        from .saved_models import part_indexes

        while open_:
            carrier = open_.pop(0)
            axis, speed = self.plan[carrier]["um"], self.plan[carrier]["w"]
            for i in list(free):
                if not (why := self._attached(i, carrier, axis, part_indexes)):
                    continue
                part = self.parts[i]
                self.plan[i] = {
                    "um": axis,
                    "w": speed * (0.4 if why == "waelzt" else 1),
                    "z": part.get("mal", 1) if part.get("um") else 1,
                    **(
                        {"schwingt": self.plan[carrier]["schwingt"]}
                        if "schwingt" in self.plan[carrier]
                        else {}
                    ),
                }
                if (
                    part["art"] in ("zylinder", "drehkoerper", "ring", "kugel")
                    and "um" not in part
                    and self.same_axis(axis, self.axis(i))
                ):
                    self.plan[i]["strich"] = axis
                # it lies entirely beside the axis
                elif (
                    part.get("mal", 1) == 1
                    and (way := self.distance(self.things[i].middle, axis))
                    > self.reach_from(i, axis) - way
                ):
                    self.plan[i]["folgt"] = True
                self.join(i, carrier)
                free.remove(i)
                if why != "waelzt":
                    open_.append(i)

    def _attached(self, i: int, carrier: int, axis: Sequence, part_indexes: Callable) -> str:
        part = self.parts[i]
        is_round = (
            part["art"] in ("zylinder", "drehkoerper", "ring")
            and "um" not in part
            and self.same_axis(axis, self.axis(i))
        )
        is_ring_of = (
            part.get("mal", 1) > 2
            and "um" in part
            and all(self.distance(point, axis) < 0.02 * self.extent for point in part["um"])
        )
        if self.is_named(ROD, i) or self.is_named(FLOW, i) and part["art"] == "rohr":
            return ""
        if (
            self.is_named(BALANCE, i)
            and self.is_named(BALANCE, carrier)
            or self.is_named(PENDULUM, i)
            and self.is_named(PENDULUM, carrier)
        ):
            return "sitzt" if self.is_near(i, carrier, 5) or is_round else ""
        if self.plan[carrier].get("folgt") and not part.get("an"):
            return ""
        # the hour marks do not go round with the wheel behind them
        if self.clock and (
            carrier in self.hands
            or is_ring_of
            and self.reach_from(i, axis) > 1.05 * self.reach_from(carrier, axis)
        ):
            return ""
        # ball bearing: they roll between the ring that turns and the one that stands
        if (
            is_ring_of
            and self.is_named(BALLS, i)
            or self.is_named(CAGE, i)
            and (is_round or is_ring_of)
        ):
            return "waelzt" if self.is_near(i, carrier, 3) or self.is_named(CAGE, i) else ""
        if part.get("an") and carrier in part_indexes(
            part["an"], [{} if j == i else x for j, x in enumerate(self.parts)]
        ):
            return "an"
        # there is often a gap between shaft and pin because the crank webs are missing
        if self.is_named(CRANK, i) and "um" not in part and not self.plan[carrier].get("folgt"):
            (start, end), (other_start, other_end) = (
                sorted(
                    _dot(corner, axis[1])
                    for corner in (
                        [(low, high)[value > 0][x] for x, value in enumerate(axis[1])],
                        [(high, low)[value > 0][x] for x, value in enumerate(axis[1])],
                    )
                )
                for low, high in (self.things[i].box, self.things[carrier].box)
            )
            if (
                min(end, other_end) > max(start, other_start)
                and abs(_dot(self.axis(i)[1], axis[1])) > 0.99
                and self.distance(self.things[i].middle, axis) < 4 * self.reach_from(carrier, axis)
            ):
                return "sitzt"
        # the drawn orbit does not go along with the planet
        if self.plan[carrier].get("folgt") or not self.is_near(i, carrier):
            return ""
        if self.is_named(CRANK, i) or is_ring_of or self.is_named(TURNS, i):
            return "sitzt"
        hub = (
            self.parts[carrier]["r"]
            if self.parts[carrier]["art"] == "schaufeln"
            else self.reach_from(carrier, axis)
        )
        return (
            "nabe"
            if is_round
            and self.reach_from(i, axis) <= 1.2 * hub
            or not self.text(i)
            and self.reach_from(i, axis) <= 1.05 * self.reach_from(carrier, axis)
            else ""
        )

    # -- back and forth ---------------------------------------------------------------------------
    def ends(self, i: int) -> list[list]:
        part = self.parts[i]
        if part["art"] in ("quader", "platte"):
            (low, high), middle = self.things[i].box, self.things[i].middle
            longest = max(range(3), key=lambda axis_number: high[axis_number] - low[axis_number])
            return [
                [
                    value if axis_number != longest else corner[longest]
                    for axis_number, value in enumerate(middle)
                ]
                for corner in (low, high)
            ]
        return [part["punkte"][0], part["punkte"][-1]]

    def reciprocate(self) -> None:
        rods = [
            i
            for i in self.things
            if self.is_named(ROD, i) and not self.kind[i] and self.parts[i]["art"] != "pfeil"
        ]
        drivers = [
            i
            for i, entry in enumerate(self.plan)
            if entry and "w" in entry and not entry.get("je") and "bahn" not in entry
        ]
        for i in [i for i, kind in enumerate(self.kind) if kind == "pendelt"]:
            part = self.parts[i]
            rod: Any = min(
                (
                    candidate
                    for candidate in rods
                    if self.plan[candidate] is None and self.is_near(candidate, i, 10)
                ),
                key=lambda candidate: _gap(self.things[candidate], self.things[i])[0],
                default=None,
            )
            turner = min(
                (
                    candidate
                    for candidate in drivers
                    if rod is not None and self.is_near(rod, candidate, 10)
                ),
                key=lambda candidate: (
                    not self.is_named(CRANK, candidate),
                    _gap(self.things[rod], self.things[candidate])[0],
                ),
                default=None,
            )
            if turner is None or not self._crank(i, rod, turner):
                self._free_stroke(i, part)
                if rod is not None:
                    self.plan[rod] = {"mit": i, "folgt": True}
                    self.join(rod, i)
            for j in self.things:  # piston rod, piston ring, piston pin
                if (
                    self.plan[j] is None
                    and not self.kind[j]
                    and j != rod
                    and PISTON_PART.search(self.text(j).lower())
                    and self.is_near(i, j, 3)
                ):
                    self.plan[j] = {"mit": i, "folgt": True}
                    self.join(j, i)

        # a rod or a rope and what hangs on it go equally far
        for i, (thread, _) in self.along.items():
            strokes = [
                entry for j in (i, thread) if (entry := self.plan[j]) is not None and "hin" in entry
            ]
            if strokes and self.parts[thread]["art"] != "feder":
                shorter = min(strokes, key=lambda entry: math.hypot(*entry["hin"]))
                self.plan[i], self.plan[thread] = dict(shorter), dict(shorter)
                self.join(i, thread)

    def _crank(self, i: int, rod: int, turner: int) -> bool:
        """Piston, rod, crank: the piston travels exactly as far as the crank pin pushes it."""
        axis, pin, joint = self.plan[turner]["um"], *self.ends(rod)
        if self.things[turner].nearest(pin)[0] > self.things[turner].nearest(joint)[0]:
            pin, joint = joint, pin
        direction = self.direction(i)
        if abs(_dot(direction, axis[1])) > 0.2:
            return False
        length, offset = math.dist(pin, joint), _add(pin, axis[0], -1)
        arm = math.hypot(*_add(offset, axis[1], -_dot(offset, axis[1])))
        out, sideways = (
            _unit(_add(offset, axis[1], -_dot(offset, axis[1]))),
            _cross(axis[1], _unit(_add(offset, axis[1], -_dot(offset, axis[1])))),
        )
        for n in range(24):  # does the rod reach all the way round? Otherwise it would jam
            reach = _add(
                _add(_add(joint, pin, -1), out, arm * (1 - math.cos(n * math.pi / 12))),
                sideways,
                -arm * math.sin(n * math.pi / 12),
            )
            if math.hypot(*_add(reach, direction, -_dot(reach, direction))) > 0.98 * length:
                return False
        if arm < 0.015 * self.extent:
            return False
        self.plan[i] = {"schub": [direction, turner, pin, joint], "folgt": True}
        self.plan[rod] = {"stab": [turner, pin, i, joint], "folgt": True}
        self.join(i, turner)
        self.join(rod, turner)
        self.cranks.append((i, rod, turner, axis, pin, joint, direction, arm))
        return True

    def direction(self, i: int) -> list:
        part = self.parts[i]
        if i in self.along:
            return self.along[i][1]
        if part["art"] in ("quader", "platte"):
            start, end = self.ends(i)
            return _unit(_add(end, start, -1))
        return self.axis(i)[1]

    def _free_stroke(self, i: int, part: dict) -> None:
        """Without a crank: as far as there is room in the cylinder, otherwise about a third of its
        length.
        """
        direction, thing = self.direction(i), self.things[i]

        def span(thing: Any) -> list[float]:
            return sorted(sum(corner[a] * direction[a] for a in range(3)) for corner in thing.box)

        (low, high), reach = span(thing), 0.35 * max(thing.size)
        centre = 0.0
        for j, other in self.things.items():
            if (
                j != i
                and self.kind[j] not in ("dreht", "pendelt", "fliesst")
                and all(other.box[0][a] <= thing.middle[a] <= other.box[1][a] for a in range(3))
                and self.distance(other.middle, (thing.middle, direction)) < 0.1 * max(other.size)
            ):
                other_low, other_high = span(other)
                if (air := (other_high - other_low) - (high - low)) > 0.2 * (high - low):
                    centre, reach = (other_low + other_high - low - high) / 2, 0.42 * air
                    break
        phase = math.asin(min(max(-centre / reach, -1.0), 1.0))  # it begins where it stands
        self.plan[i] = {
            "hin": [value * reach for value in direction],
            "w": part.get("tempo") or 1.0,
            "ab": phase,
            "folgt": True,
        }

    # -- planets ----------------------------------------------------------------------------------
    def orbit(self) -> None:
        spheres = [
            i
            for i in self.things
            if self.parts[i]["art"] == "kugel" and not self.kind[i] and self.plan[i] is None
        ]
        rings = [
            i
            for i in self.things
            if self.parts[i]["art"] == "ring"
            and not self.kind[i]
            and self.parts[i].get("r2", 1e9) <= 0.06 * self.parts[i]["r"]
        ]
        orbits: dict[int, tuple] = {}

        def centre(i: int) -> Any:
            return self.parts[i]["punkte"][0]

        for i in spheres:
            part = self.parts[i]
            for ring in rings:  # orbits, also the shells of an atom
                axis, offset = self.axis(ring), _add(centre(i), centre(ring), -1)
                height = _dot(offset, axis[1])
                if math.hypot(
                    math.hypot(*_add(offset, axis[1], -height)) - self.parts[ring]["r"], height
                ) <= max(0.6 * part["r"], 0.04 * self.parts[ring]["r"]):
                    orbits[i] = (axis, self.parts[ring]["r"])
                    break
        sun = next((i for i in spheres if self.is_named(SUN, i)), None)
        for i in spheres:  # without a drawn orbit the name is enough
            if (
                sun not in (None, i)
                and i not in orbits
                and self.is_named(PLANET, i)
                and math.dist(centre(i), centre(sun)) > self.parts[sun]["r"]
            ):
                orbits[i] = ((centre(sun), [0.0, 1.0, 0.0]), math.dist(centre(i), centre(sun)))
        for i in spheres:
            if (
                self.is_named(MOON, i)
                and i not in orbits
                and (
                    earth := min(
                        (
                            planet
                            for planet in orbits
                            if math.dist(centre(i), centre(planet)) < 6 * self.parts[planet]["r"]
                        ),
                        key=lambda planet: math.dist(centre(i), centre(planet)),
                        default=None,
                    )
                )
                is not None
            ):
                self.plan[i] = {
                    "um": (centre(earth), [0.0, 1.0, 0.0]),
                    "w": 1.0,
                    "mit": earth,
                    "folgt": True,
                    "z": 1,
                }
                self.join(i, earth)
        from_claude = [
            i
            for i, entry in enumerate(self.plan)
            if entry
            and entry.get("folgt")
            and "um" in entry
            and self.parts[i]["art"] == "kugel"
            and i not in orbits
            and "mit" not in entry
        ]
        if not orbits and not from_claude:
            return
        innermost, first = (
            min((ring for _, ring in orbits.values()), default=1.0),
            min(orbits, default=0),
        )
        for i, (axis, ring) in orbits.items():  # further out it goes more slowly (Kepler)
            self.plan[i] = {
                "um": axis,
                "w": self.parts[i].get("tempo") or max((innermost / ring) ** 1.5, 0.05),
                "z": self.parts[i].get("mal", 1),
                "folgt": True,
            }
            self.join(i, first)
        for j in self.things:  # the rings of Saturn, the continents of the Earth
            if (
                self.plan[j] is None
                and not self.kind[j]
                and self.parts[j]["art"] not in ("linie", "pfeil")
                and j not in rings
                or j in rings
                and any(
                    math.dist(centre(j), centre(i)) < self.parts[i]["r"]
                    for i in (*orbits, *from_claude)
                )
            ) and (
                planet := next(
                    (
                        i
                        for i in (*orbits, *from_claude)
                        if i != j
                        and math.dist(self.things[j].middle, centre(i)) < 1.3 * self.parts[i]["r"]
                    ),
                    None,
                )
            ) is not None:
                self.plan[j] = {"mit": planet, "folgt": True}
                self.join(j, planet)

    # -- everything -------------------------------------------------------------------------------
    def make(self) -> list[dict | None]:
        if any(kind in ("dreht", "schwingt") for kind in self.kind):
            self.turn()
        self.reciprocate()
        self.orbit()
        for i, kind in enumerate(self.kind):
            if kind == "fliesst":
                self.plan[i] = {"fliesst": self.parts[i].get("tempo") or 1.0}
        # on a wheel the point of its label stays where it is; on an arm, a carrier or three blades
        # something else would soon be there: it goes along
        for i, entry in enumerate(self.plan):
            if (
                entry
                and "um" in entry
                and not entry.get("folgt")
                and "schwingt" not in entry
                and (
                    self.parts[i]["art"] in ("quader", "platte", "rohr")
                    or 1 < self.parts[i].get("mal", 1) <= 6
                    and "um" in self.parts[i]
                )
            ):
                entry["zeigt"] = True
        # a clock runs as a whole: if one part stopped alone, the ratio would no longer be right
        if self.hands:
            for i, entry in enumerate(self.plan):
                if entry and "um" in entry:
                    self.join(i, min(self.hands))
        # in a clock the hands are the measure, the escape wheel may run ahead of them
        fastest = max(
            (
                abs(entry.get(key, 0))
                for entry in self.plan
                if entry and "schwingt" not in entry
                for key in ("w", "wb")
            ),
            default=0,
        ) / (2.5 if self.hands else 1)
        # tempo is a ratio: the fastest needs a few seconds for one turn, the rest accordingly
        # longer
        for entry in self.plan:
            for key in ("w", "wb"):
                if entry and key in entry and fastest > 1 and "schwingt" not in entry:
                    entry[key] /= fastest
        fastest_flow = max(
            (abs(entry["fliesst"]) for entry in self.plan if entry and "fliesst" in entry),
            default=0,
        )
        for entry in self.plan:
            if entry and "fliesst" in entry and fastest_flow > 1:
                entry["fliesst"] /= fastest_flow
        decimals = self.build.decimals + 2

        def rounded(value: Any) -> Any:
            return (
                [rounded(number) for number in value]
                if isinstance(value, (list, tuple))
                else round(value, decimals)
                if isinstance(value, float)
                else value
            )

        exact_keys = (
            "w",
            "wb",
            "ab",
            "mitte",
            "fliesst",
            "schwingt",
        )  # no dimensions of the model: exact
        return [
            None
            if entry is None
            else {
                key: round(value, 9)
                if key in exact_keys
                else [
                    entry[key][0] and rounded(entry[key][0]),
                    [round(number, 6) for number in entry[key][1]],
                ]
                if key in ("um", "bahn", "strich")
                else [
                    [round(number, 6) for number in value[0]],
                    value[1],
                    rounded(value[2]),
                    rounded(value[3]),
                ]
                if key == "schub"
                else rounded(value)
                for key, value in entry.items()
            }
            | {"zug": self.group(i)}
            for i, entry in enumerate(self.plan)
        ]


def make_plan(parts: list[dict], extra: dict[int, str] | None = None) -> list[Any]:
    """For each part (checked, from board.py) how it moves, or None.

    extra: what the user themselves wants of a part ({number: "dreht"}). zug: what has the same
    number belongs together and only runs together.
    """
    try:
        return _Plan(parts, extra or {}).make()
    # rather it stands still than that the task fails because of it
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError):
        return [None] * len(parts)


# -- so that nothing passes through anything else -------------------------------------------------
def fit_together(parts: list[dict]) -> bool:
    """In place, before drawing: a few per cent of the dimensions, already in the model at rest.

    Only costs something where there are gears, a rod or blades in a housing. True: a housing now
    encloses what stuck out before, then one can only see it cut open.
    """
    is_closed = False
    try:
        turnable = [part for part in parts if part["art"] == "zahnrad" and "winkel" not in part]
        for exact in (False, True) if any(part["art"] == "zahnrad" for part in parts) else ():
            _make_room(parts, exact)
            snap_gears(parts)
            # often that is enough; otherwise again, and this time what is only slightly off is
            # moved as well
            if exact or not any(train.collides() for train in _trains(_Plan(parts, {}))):
                break
            for part in turnable:
                part.pop("winkel", None)
        _shorten_shafts(parts)
        if any(
            "zeiger" in (name := part.get("text", "").lower())
            or "hand" in name
            or part.get("lauf") == "dreht"
            and "um" in part
            for part in parts
        ):
            _layer_hands(parts)
        if any(
            "pleuel" in (name := part.get("text", "").lower())
            or "schubstange" in name
            or "rod" in name
            for part in parts
        ):
            _add_cranks(parts)
            _clear_crank_drive(parts)
        is_closed = _room_for_blades(parts)
        _shorten_blades(parts)
    # then the way Claude gave it
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError):
        pass
    return is_closed


# -- what is there twice --------------------------------------------------------------------------
# Claude sometimes sends a part again under another name ("Stunden", later "Stundenzeiger"), and the
# program added it: then every hand of a clock had a twin. The same part is what has the same
# purpose and sits in the same place; for the hands of a clock it is enough that they turn about the
# same thing. Two wheels stand side by side and stay two
def _time_unit(name: str) -> int:
    """1 second, 2 minute, 3 hour hand; 0: no hand.

    Stricter than HAND: "Sekundenzeiger-Welle" and "Stundenzeiger 2" are something else.
    """
    text = name.strip().lower()
    if (
        not ONLY_TIME.fullmatch(text)
        and not re.search(r"(?:zeiger|hand)$", text)
        and not re.match(r"(?:zeiger|hand)\W", text)
        or re.search(r"\d", text)
    ):
        return 0
    return next(
        (unit for unit, (pattern, _) in enumerate(TIME_UNITS, 1) if pattern.search(text)), 0
    )


def _same_purpose(one: str, other: str) -> bool:
    """Are they named after the same thing?

    "Gehäuse" and "Motorgehäuse", "Hours" and "Stundenzeiger", but not "Kolben" and "Kolbenring".
    """
    one, other = sorted((one.strip().lower(), other.strip().lower()), key=len)
    if _time_unit(one) or _time_unit(other):
        return _time_unit(one) == _time_unit(other)
    return one == other or len(one) > 3 and other.endswith(one)


def _same_place(plan: _Plan, i: int, j: int) -> bool:
    if i not in plan.things or j not in plan.things:
        return False
    thing, other_thing, part, other_part = (
        plan.things[i],
        plan.things[j],
        plan.parts[i],
        plan.parts[j],
    )
    if i in plan.hands and j in plan.hands:
        # what this hand turns about, and how long it is from there
        def hub_of(key: int, thing: Any) -> tuple[list, float]:
            about = plan.parts[key].get("um")
            centre = (
                about[0]
                if about
                else thing.nearest(
                    _add(
                        plan.clock[0],
                        plan.clock[1],
                        _dot(_add(thing.middle, plan.clock[0], -1), plan.clock[1]),
                    )
                )[1]
            )
            return centre, plan.reach_from(key, (centre, plan.clock[1]))

        # replaced hands often sit slightly beside it and are smaller
        (centre, length), (other_centre, short) = sorted(
            (hub_of(i, thing), hub_of(j, other_thing)), key=lambda size: -size[1]
        )
        return (
            plan.distance(other_centre, (centre, plan.clock[1])) <= 0.5 * length
            and short > 0.4 * length
        )
    if (
        part["art"] != other_part["art"]
        or part.get("mal", 1) != other_part.get("mal", 1)
        or any(
            abs(part.get(key, 0) - other_part.get(key, 0))
            > 0.12 * max(part.get(key, 0), other_part.get(key, 0), part["r"], other_part["r"])
            for key in ("r", "r2", "innen")
        )
    ):
        return False
    play = 0.003 * plan.extent
    if any(
        abs(centre - other_centre) > 0.3 * max(size, other_size) + play
        or abs(size - other_size) > 0.12 * max(size, other_size) + play
        for centre, other_centre, size, other_size in zip(
            thing.middle, other_thing.middle, thing.size, other_thing.size, strict=False
        )
    ):
        return False

    def farthest(points: Any, other_points: Any) -> float:
        # two crossed struts have the same box
        return max(
            min(math.dist(point, other_point) for other_point in other_points) for point in points
        )

    return bool(
        part["art"] == "quader"
        or max(
            farthest(part["punkte"], other_part["punkte"]),
            farthest(other_part["punkte"], part["punkte"]),
        )
        <= 0.12 * max(*thing.size, *other_thing.size) + play
    )


def without_duplicates(parts: list[dict]) -> tuple[list[dict], dict[str, str]]:
    """(each part only once, old name in lower case → the one that holds now).

    The later one holds; what it does not say (colour, movement, axis) it has from the earlier one.
    With names the full one wins: "Stundenzeiger" over "Stunden". Only costs something where two are
    named after the same thing.
    """
    names = [str(part.get("text") or "") for part in parts]
    pairs = [
        (i, j)
        for j in range(len(parts))
        for i in range(j)
        if names[i] and names[j] and _same_purpose(names[i], names[j])
    ]
    if not pairs:
        return parts, {}
    try:
        plan = _Plan([body(part) for part in parts], {})
        replaced = {}
        for i, j in reversed(pairs):
            if i not in replaced and j not in replaced and _same_place(plan, i, j):
                replaced[i] = j
    # board.py says afterwards what is wrong with it
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        ZeroDivisionError,
        OverflowError,
        AttributeError,
    ):
        return parts, {}
    renamed: dict[str, Any] = {}
    for i, j in replaced.items():
        part = parts[j]
        part |= {
            key: parts[i][key]
            for key in ("farbe", "lauf", "tempo", "um")
            if key in parts[i] and key not in part and (key != "um" or i in plan.hands)
        }
        if ONLY_TIME.fullmatch(part["text"].strip().lower()) and not ONLY_TIME.fullmatch(
            names[i].strip().lower()
        ):
            part["text"] = names[i]
        renamed |= {name.lower(): j for name in (names[i], names[j])}
    renamed = {
        name: parts[j]["text"] for name, j in renamed.items() if name != parts[j]["text"].lower()
    }
    kept = [part for i, part in enumerate(parts) if i not in replaced]
    for part in kept:
        part |= {
            key: renamed[part[key].strip().lower()]
            for key in ("an", "von", "nach")
            if isinstance(part.get(key), str) and part[key].strip().lower() in renamed
        }
    return kept, renamed


def _is_ring(part: dict) -> bool:
    # a ring gear: the teeth point inwards
    return bool(part.get("r2", 0) > part["r"])


def _module(part: dict) -> float:
    # this is how high a tooth stands above the pitch circle
    return float(2 * part["r"] / part["anzahl"])


class _Train:
    """All simple gears on axes with the same direction, seen from the front: for each axis a point
    where its gears sit. And what they are inside of.
    """

    def __init__(self, plan: _Plan, wheels: list[int]) -> None:
        self.plan, self.parts, self.axis = plan, plan.parts, plan.axis(wheels[0])[1]
        self.x, self.y = _across(self.axis)
        # this much solve may calculate, about a tenth of a second
        self.wheels, self.budget = wheels, 150_000
        self.heights = {i: self.span(i) for i in plan.things}
        self.place = {i: self.flat(plan.axis(i)[0]) for i in wheels}
        # which gears sit on the same axis: the same number
        self.axle_of: dict[int, int] = {i: i for i in wheels}
        for n, i in enumerate(wheels):
            for j in wheels[n + 1 :]:
                distance, larger = (
                    math.dist(self.place[i], self.place[j]),
                    max(self.parts[i]["r"], self.parts[j]["r"]),
                )
                # a pinion without a name of its own that sits on a wheel, only beside it
                is_loose = (
                    distance < 0.4 * larger
                    and not (plan.text(i) and plan.text(j))
                    and -0.02 * plan.extent < self.overlap(i, j) <= 0.02 * plan.extent
                )
                if distance < 0.02 * plan.extent or is_loose:
                    self.axle_of |= {
                        wheel: self.axle_of[i]
                        for wheel, axle in self.axle_of.items()
                        if axle == self.axle_of[j]
                    }
        self.groups = {
            axle: [i for i in wheels if self.axle_of[i] == axle]
            for axle in dict.fromkeys(self.axle_of.values())
        }
        self.shells = [shell for shell in map(self._shell_of, plan.things) if shell]
        # as long as Claude is still drawing, the hands are often missing: then it is the middle of
        # the housing
        self.hub: Any = (
            self.flat(plan.clock[0])
            if plan.clock and abs(_dot(self.axis, plan.clock[1])) > 0.99
            else next((shell[1] for shell in self.shells if shell[0] == "rund"), None)
            if any(CENTRE_WHEEL.search(plan.text(i).lower()) for i in wheels)
            else None
        )
        # the minute wheel sits on the axis of the hands
        clock_axles = {
            axle
            for axle, members in self.groups.items()
            if self.hub
            and any(
                self.is_at_hub(i, 0.02 * plan.extent)
                or CENTRE_WHEEL.search(plan.text(i).lower())
                and self.is_at_hub(i, 0.6 * self.parts[i]["r"])
                for i in members
            )
        }
        rotor_axes = [
            plan.axis(i)
            for i in plan.things
            if self.parts[i]["art"] == "schaufeln"
            or "um" in self.parts[i]
            and self.parts[i].get("mal", 1) > 1
            and not plan.clock
        ]
        # on the axis of the rotor blades it stays as well
        self.fixed = clock_axles | {
            axle
            for axle, members in self.groups.items()
            if any(plan.same_axis(plan.axis(i), axis) for i in members for axis in rotor_axes)
        }
        self.middle: dict[int, Any] = {
            axle: self.hub
            if axle in clock_axles
            else self.place[max(members, key=lambda i: self.parts[i]["r"])]
            for axle, members in self.groups.items()
        }
        pairs = []
        for n, i in enumerate(wheels):
            for j in wheels[n + 1 :]:
                if (
                    self.axle_of[i] != self.axle_of[j]
                    and (height := self.overlap(i, j)) > 0.01 * plan.extent
                ):
                    pairs.append(
                        (
                            abs(
                                math.dist(self.place[i], self.place[j]) / self.distance_for(i, j)
                                - 1
                            )
                            + 0.5
                            - 0.5
                            * height
                            / min(
                                self.heights[wheel][1] - self.heights[wheel][0] for wheel in (i, j)
                            ),
                            i,
                            j,
                        )
                    )
        self.pairs = [(i, j) for _, i, j in sorted(pairs)]
        # what is to mesh, and how far it is apart (1: exactly right)
        self.meshing: dict[tuple, float] = {}
        # for each two axes one pair that meshes; a second one only works with the same distance
        # between the axes
        self.linked: dict[frozenset, tuple] = {}
        # wheels on one shaft turn the same, only on the axis of the hands each by itself
        trains, turns = (
            {i: axle if axle not in self.fixed else i for i, axle in self.axle_of.items()},
            dict.fromkeys(wheels, 1.0),
        )
        # what is most likely to mesh first; a circle of three gears would jam: there the last pair
        # does not mesh
        for i, j in self.pairs:
            ratio, gear_ratio, axles = (
                math.dist(self.place[i], self.place[j]) / self.distance_for(i, j),
                self.parts[i]["anzahl"] / self.parts[j]["anzahl"],
                frozenset((self.axle_of[i], self.axle_of[j])),
            )
            smaller, larger = sorted(self.parts[wheel]["r"] for wheel in (i, j))
            if (
                (linked := self.linked.get(axles))
                and abs(self.distance_for(i, j) / self.distance_for(*linked) - 1) > 0.1
                or ratio < (0.3 if smaller < 0.5 * larger else 0.45)
                or not plan.mesh(i, j, 0.7)
            ):
                continue
            if trains[i] == trains[j]:
                if abs(-turns[i] * gear_ratio / turns[j] - 1) > 0.02:
                    continue
            else:
                shape, way = -turns[i] * gear_ratio / turns[j], trains[j]
                for wheel in wheels:
                    if trains[wheel] == way:
                        trains[wheel], turns[wheel] = trains[i], turns[wheel] * shape
            self.meshing[i, j] = ratio
            self.linked.setdefault(axles, (i, j))
        self.rims = [
            i
            for i in plan.things
            if plan.is_named(BALANCE, i)
            and self.parts[i]["art"] in ("ring", "zylinder", "drehkoerper")
            and abs(_dot(plan.axis(i)[1], self.axis)) > 0.99
        ]

    def flat(self, point: Sequence[float]) -> tuple[float, float]:
        return _dot(point, self.x), _dot(point, self.y)

    def is_at_hub(self, i: int, reach: float) -> bool:
        return math.dist(self.place[i], self.hub) <= reach

    def span(self, i: int) -> list[float]:
        """From where to where it reaches along the axes."""
        part = self.parts[i]
        if (
            part["art"] in ("zahnrad", "zylinder", "schaufeln", "drehkoerper")
            and "mal" not in part
            and abs(_dot(_unit(_add(part["punkte"][1], part["punkte"][0], -1)), self.axis)) > 0.99
        ):
            return sorted(_dot(point, self.axis) for point in part["punkte"])
        low, high = self.plan.things[i].box
        return [
            pick(
                _dot([(low, high)[a][0], (low, high)[b][1], (low, high)[c][2]], self.axis)
                for a in (0, 1)
                for b in (0, 1)
                for c in (0, 1)
            )
            for pick in (min, max)
        ]

    def overlap(self, i: int, j: int) -> float:
        """How far they lie in the same plane; negative: that much air is between them."""
        return min(self.heights[i][1], self.heights[j][1]) - max(
            self.heights[i][0], self.heights[j][0]
        )

    def distance_for(self, i: int, j: int) -> float:
        return float(self.parts[i]["r"] + self.parts[j]["r"])

    def clearance(self, i: int, j: int) -> float:
        """Two gears that do not mesh stay this far apart: more than meshing still accepts."""
        return max(
            2.3 * max(_module(self.parts[i]), _module(self.parts[j])),
            0.075 * self.distance_for(i, j),
        )

    def _shell_of(self, i: int) -> tuple | None:
        """A housing around the wheels: ("rund", centre, inner radius, number) or ("eckig", (left,
        bottom), (right, top), number).
        """
        part, plan = self.parts[i], self.plan
        inside = [wheel for wheel in self.wheels if self.overlap(i, wheel) > 0]
        if (
            i in self.wheels
            or not inside
            or "mal" in part
            or plan.is_named(BALANCE, i)
            or not (plan.is_named(STANDS, i) or part["art"] == "ring" or part.get("innen"))
        ):
            return None
        largest = max(self.parts[wheel]["r"] for wheel in inside)
        if (
            part["art"] in ("ring", "zylinder", "drehkoerper")
            and abs(_dot(plan.axis(i)[1], self.axis)) > 0.99
        ):
            inner = (
                part["r"] - part.get("r2", 0.15 * part["r"])
                if part["art"] == "ring"
                else part.get("innen") or (0.97 * part["r"] if part.get("glas") else 0)
                if part["art"] == "zylinder"
                else min(radius for _, radius in part["profil"]) - part["dicke"]
                if part.get("dicke")
                else 0
            )
            centre = self.flat(plan.axis(i)[0])
            if inner > 1.2 * largest and sum(
                math.dist(centre, self.place[wheel]) < inner for wheel in inside
            ) > 0.6 * len(inside):
                return "rund", centre, inner, i
        if (
            part["art"] == "quader"
            and plan.is_named(STANDS, i)
            and all(max(map(abs, one)) > 0.99 for one in (self.axis, self.x, self.y))
        ):
            one, other = (self.flat(corner) for corner in plan.things[i].box)
            low, high = tuple(map(min, one, other)), tuple(map(max, one, other))
            if min(high[0] - low[0], high[1] - low[1]) > 2.4 * largest and all(
                low[axis_number] < self.place[wheel][axis_number] < high[axis_number]
                for wheel in inside
                for axis_number in (0, 1)
            ):
                return "eckig", low, high, i
        return None

    def layers(self) -> dict[int, float]:
        """If two axes already mesh with one pair, their other gears have to get past each other:
        this is how far one moves away along the axis.
        """
        found: dict[int, float] = {}
        for i, j in self.pairs:
            link = self.linked.get(frozenset((self.axle_of[i], self.axle_of[j])))
            if (
                not link
                or (i, j) in self.meshing
                or self.distance_for(*link) >= self.distance_for(i, j) + self.clearance(i, j)
            ):
                continue
            free = [
                wheel
                for wheel in (i, j)
                if wheel not in found and not any(wheel in pair for pair in self.meshing)
            ] or [wheel for wheel in (i, j) if wheel not in found and wheel not in link]
            if free:
                wheel, other = free[0], j if free[0] == i else i
                above = sum(self.heights[wheel]) >= sum(self.heights[other])
                found[wheel] = (
                    self.heights[other][1] - self.heights[wheel][0]
                    if above
                    else self.heights[other][0] - self.heights[wheel][1]
                ) + (0.006 if above else -0.006) * self.plan.extent
        return found

    def too_far(self, shell: Any, place: Any, radius: float) -> list[float]:
        """The way on which a circle is entirely inside the housing again."""
        if shell[0] == "rund":
            way = [middle - own for middle, own in zip(shell[1], place, strict=False)]
            distance = math.hypot(*way)
            return (
                [step * (distance + radius - shell[2]) / distance for step in way]
                if distance + radius > shell[2] and distance > 1e-9
                else [0.0, 0.0]
            )
        return [
            max(low + radius - own, 0.0) or min(high - radius - own, 0.0)
            for low, high, own in zip(shell[1], shell[2], place, strict=False)
        ]

    def collides(self) -> list[tuple[int, int]]:
        """What visibly passes through something here: two gears deeper than their teeth, or a gear
        and the housing.
        """
        found = [
            (i, j)
            for i, j in self.pairs
            if math.dist(self.place[i], self.place[j])
            < self.distance_for(i, j)
            - max(
                1.5 * max(_module(self.parts[i]), _module(self.parts[j])),
                0.04 * self.distance_for(i, j),
            )
        ]
        return [
            pair
            for pair in found
            if min(math.dist(self.place[pair[0]], self.place[pair[1]]), 1e9)
            > 0.02 * self.plan.extent
        ] + [
            (i, shell[3])
            for i in self.wheels
            for shell in self.shells
            if self.overlap(i, shell[3]) > 0.01 * self.plan.extent
            and math.hypot(
                *self.too_far(
                    shell, self.place[i], self.parts[i]["r"] + 1.1 * _module(self.parts[i])
                )
            )
            > 0.004 * self.plan.extent
        ]

    def solve(self, scale: float) -> dict | None:
        """The axes move until everything is right: what meshes touches at the pitch circle, the
        rest has air. scale: all gears are this much smaller. None: it does not work that way.
        """
        hub = next((shell[1] for shell in self.shells if shell[0] == "rund"), None) or [
            sum(own[k] for own in self.place.values()) / len(self.place) for k in (0, 1)
        ]
        # besides the axles there are the rims: ("reif", number)
        places: dict[Any, list[float]] = {
            axle: [
                centre + (value - centre) * scale
                for value, centre in zip(middle, hub, strict=False)
            ]
            if axle not in self.fixed
            else list(middle)
            for axle, middle in self.middle.items()
        }
        # exactly on top of each other they would never get past one another
        places |= {
            axle: [own + 0.002 * (n + 1) * self.plan.extent / len(places) for own in middle]
            for n, (axle, middle) in enumerate(places.items())
            if axle not in self.fixed
        }
        places |= {("reif", i): list(self.flat(self.plan.axis(i)[0])) for i in self.rims}
        radii: dict[Any, float] = {i: self.parts[i]["r"] * scale for i in self.wheels}
        outer: dict[Any, float] = {
            i: radii[i] + 1.1 * _module(self.parts[i]) * scale for i in self.wheels
        } | {("reif", i): self.plan.reach_from(i, self.plan.axis(i)) for i in self.rims}
        axle_of: dict[Any, Any] = self.axle_of | {("reif", i): ("reif", i) for i in self.rims}
        weight: dict[Any, float] = {
            axle: 0.0 if axle in self.fixed else 1 / sum(outer[i] ** 2 for i in members)
            for axle, members in (
                self.groups | {("reif", i): [("reif", i)] for i in self.rims}
            ).items()
        }
        conditions: list[tuple[Any, Any, float, bool]] = [
            (
                i,
                j,
                radii[i]
                + radii[j]
                + (0 if (i, j) in self.meshing else self.clearance(i, j) * scale),
                (i, j) in self.meshing,
            )
            for i, j in self.pairs
            if (i, j) in self.meshing
            or frozenset((self.axle_of[i], self.axle_of[j])) not in self.linked
        ]
        conditions += [
            (i, ("reif", j), outer[i] + outer["reif", j] + 0.01 * self.plan.extent, False)
            for i in self.wheels
            for j in self.rims
            if self.overlap(i, j) > 0
        ]

        def edge(shell: tuple) -> Any:
            return 0.015 * (
                shell[2]
                if shell[0] == "rund"
                else min(high - low for low, high in zip(shell[1], shell[2], strict=False))
            )

        walls = [
            (k, shell, outer[k] + edge(shell))
            for k in outer
            for shell in self.shells
            if self.overlap(k[1] if isinstance(k, tuple) else k, shell[3]) > 0
        ]
        before = math.inf
        for round_number in range(400):
            self.budget -= len(conditions) + len(walls)
            # sixty gears in one heap: rather it stays as it is than that the board waits
            if self.budget < 0:
                return None
            worst = 0.0
            for i, j, wanted, exact in conditions:
                axle, other_axle = axle_of[i], axle_of[j]
                way = [
                    other - own
                    for own, other in zip(places[axle], places[other_axle], strict=False)
                ]
                distance, both = math.hypot(*way), weight[axle] + weight[other_axle]
                if both == 0 or not exact and distance >= wanted:
                    continue
                way, distance = (way, distance) if distance > 1e-9 else ([1.0, 0.0], 1.0)
                factor = (distance - wanted) / distance / both
                worst = max(worst, abs(distance - wanted))
                for k in (0, 1):
                    places[axle][k] += way[k] * factor * weight[axle]
                    places[other_axle][k] -= way[k] * factor * weight[other_axle]
            for k, shell, found in walls:
                axle, way = axle_of[k], self.too_far(shell, places[axle_of[k]], found)
                worst = max(worst, math.hypot(*way))
                if weight[axle]:
                    places[axle] = [
                        own + step for own, step in zip(places[axle], way, strict=False)
                    ]
            if worst < 0.0005 * self.plan.extent:
                return places
            if round_number % 40 == 39:
                if worst > 0.8 * before:  # it is not getting any better
                    return None
                before = worst
        return None


CENTRE_WHEEL = re.compile(
    r"minutenrad|stundenrad|zentral?rad|viertelrohr|(?:cent(?:er|re)|minute|hour)\s?wheel|"
    r"cannon\s?pinion"
)


def _trains(plan: _Plan) -> list[_Train]:
    """The gear trains of a model, one for each direction of the axes.

    What stands around a ring gear or several times in a circle is a planetary gear and has an order
    of its own.
    """
    gears = [i for i in plan.things if plan.parts[i]["art"] == "zahnrad"]
    rings = [i for i in gears if _is_ring(plan.parts[i]) or "mal" in plan.parts[i]]
    free, found = (
        [
            i
            for i in gears
            if i not in rings
            and not any(
                plan.mesh(i, ring, 0.4) or plan.same_axis(plan.axis(i), plan.axis(ring))
                for ring in rings
            )
        ],
        [],
    )
    while free:
        parallel = [i for i in free if abs(_dot(plan.axis(i)[1], plan.axis(free[0])[1])) > 0.99]
        free = [i for i in free if i not in parallel]
        found.append(_Train(plan, parallel))
    return found


def _make_room(parts: list[dict], exact: bool = False) -> None:
    """Gears that are deep inside each other or in the housing: they move apart until they mesh with
    their teeth, together with their shafts. If there is not enough room in the housing, the
    whole train gets a little smaller. What is only slightly off is done by snap_gears. If it
    finds no solution, everything stays as it was.
    """
    for _ in range(3):
        plan = _Plan(parts, {})
        trains = _trains(plan)
        layers = [
            (i, way, train.axis)
            for train in trains
            for i, way in train.layers().items()
            if abs(way) < 0.12 * plan.extent
        ]
        for i, way, axis_direction in layers:
            parts[i]["punkte"] = [_add(point, axis_direction, way) for point in parts[i]["punkte"]]
        if not layers:
            break
    for train in trains:
        is_off = any(
            math.dist(train.place[i], train.middle[train.axle_of[i]]) > 0.02 * plan.extent
            for i in train.wheels
        )
        is_jammed = [
            (i, j)
            for i, j in train.pairs
            if (i, j) in train.meshing
            and train.meshing[i, j] < 0.88
            or (i, j) not in train.meshing
            and math.dist(train.place[i], train.place[j]) < 0.88 * train.distance_for(i, j)
        ]
        if (
            not is_off
            and not is_jammed
            and not any(exact or j not in train.wheels for _, j in train.collides())
        ):
            continue
        scale, place = next(
            (
                (scale, own)
                for scale in (1 - 0.04 * target for target in range(11))
                if (own := train.solve(scale))
            ),
            (1.0, None),
        )
        if place is None:
            continue
        moves: dict[int, tuple[Any, bool]] = {}  # number: (way, does it get smaller?)
        for axle, members in train.groups.items():
            largest = max(parts[i]["r"] for i in members)
            for i in members:
                moves[i] = (
                    [
                        target - own
                        for target, own in zip(place[axle], train.place[i], strict=False)
                    ],
                    True,
                )
            for i in plan.things:  # shafts, drums and what sits on them go along
                part = parts[i]
                if (
                    i in moves
                    or i in train.wheels
                    or i in plan.hands
                    or train.hub
                    and math.dist(train.hub, train.flat(plan.things[i].middle)) < 0.02 * plan.extent
                    or i in train.rims
                    or any(shell[3] == i for shell in train.shells)
                    or "mal" in part
                    or part["art"] in ("linie", "pfeil", "rohr")
                ):
                    continue
                nearest = min(
                    members,
                    key=lambda key: math.dist(train.place[key], train.flat(plan.things[i].middle)),
                )
                beside = math.dist(train.place[nearest], train.flat(plan.things[i].middle))
                on_axis = (
                    part["art"] in ("zylinder", "drehkoerper", "ring", "feder", "kugel")
                    and beside < max(0.02 * plan.extent, 0.06 * largest)
                    and plan.reach_from(i, plan.axis(nearest)) < 1.3 * largest
                )
                if (
                    on_axis
                    or not plan.text(i)
                    and beside < 0.8 * largest
                    and plan.reach_from(i, plan.axis(nearest)) < 1.1 * largest
                    and plan.is_near(i, nearest)
                ):
                    moves[i] = (moves[nearest][0], on_axis and part.get("r", 0) > 0.4 * largest)
        for i in train.rims:
            rim_way = [
                target - own
                for target, own in zip(place["reif", i], train.flat(plan.axis(i)[0]), strict=False)
            ]
            moves |= {
                key: (rim_way, False)
                for key in plan.things
                if key == i
                or key not in moves
                and key not in train.wheels
                and key not in plan.hands
                and "mal" not in parts[key]
                and not any(shell[3] == key for shell in train.shells)
                and math.dist(
                    train.flat(plan.things[key].middle), train.flat(plan.things[i].middle)
                )
                < 0.3 * parts[i]["r"]
                and plan.reach_from(key, plan.axis(i)) < 1.2 * plan.reach_from(i, plan.axis(i))
            }
        for i, (way, shrinks) in moves.items():
            shift = _add([value * way[0] for value in train.x], train.y, way[1])
            parts[i] |= {
                key: [_add(point, shift) for point in parts[i][key]]
                for key in ("punkte", "um")
                if parts[i].get(key)
            }
            if shrinks and scale < 1:
                parts[i] |= {
                    key: parts[i][key] * scale for key in ("r", "r2", "innen") if key in parts[i]
                } | (
                    {"profil": [[axle, largest * scale] for axle, largest in parts[i]["profil"]]}
                    if "profil" in parts[i]
                    else {}
                )


def _layer_hands(parts: list[dict]) -> None:
    """The hands of a clock pass neither through each other nor through the hour marks: the hour
    hand at the bottom, the second hand at the top, and the axis reaches up to it.
    """
    plan = _Plan(parts, {})
    if not plan.hands:
        return
    axis, forwards = plan.clock, [plan.front * value for value in plan.clock[1]]

    def span(i: Any) -> list[float]:
        return sorted(_dot(corner, forwards) for corner in plan.things[i].box)

    floor, air, before = -math.inf, 0.004 * plan.extent, max(span(i)[1] for i in plan.hands)
    for i in sorted(plan.hands, key=lambda i: (plan.hands[i], span(i)[0])):
        (low, high), reach, lift = span(i), plan.reach_from(i, axis), 0.0
        for _ in range(5):
            new = max(floor - low, lift)
            for j in plan.things:
                other_low, other_high = span(j)
                if (
                    j in plan.hands
                    or parts[j].get("glas")
                    or parts[j]["art"] in ("linie", "pfeil")
                    or other_low >= high + new - air / 2
                    or other_high <= low + new + air / 2
                ):
                    continue
                point = _add(
                    axis[0],
                    axis[1],
                    _dot(
                        _add(
                            [
                                value
                                * (max(other_low, low + new) + min(other_high, high + new))
                                / 2
                                for value in forwards
                            ],
                            axis[0],
                            -1,
                        ),
                        axis[1],
                    ),
                )
                distance = plan.things[j].nearest(point)[0]
                # the axis and the hub on which it sits are not in its way
                if distance < 0.98 * reach and not (
                    distance <= 0 and plan.reach_from(j, axis) < 0.35 * reach
                ):
                    new = max(new, other_high + air - low)
            if new <= lift:
                break
            lift = new
        if lift > 0.15 * plan.extent:  # that is no small slip any more
            lift = 0.0
        if lift > 0:
            parts[i] |= {
                end: [_add(point, forwards, lift) for point in parts[i][end]]
                for end in ("punkte", "um")
                if parts[i].get(end)
            }
            plan.build.measure(i)
        floor = max(floor, high + lift + air)
    top = max(span(i)[1] for i in plan.hands)
    shaft = min(
        (
            i
            for i in plan.things
            if parts[i]["art"] == "zylinder"
            and "mal" not in parts[i]
            and plan.same_axis(axis, plan.axis(i))
            and span(i)[0] < before
        ),
        key=lambda i: parts[i]["r"],
        default=None,
    )
    if top > before and shaft is not None and before - 0.1 * plan.extent < span(shaft)[1] < top:
        part, end = (
            parts[shaft],
            max((0, 1), key=lambda end: _dot(parts[shaft]["punkte"][end], forwards)),
        )
        part["punkte"][end] = _add(part["punkte"][end], forwards, top + air - span(shaft)[1])


def collisions(parts: list[dict]) -> str:
    """For Claude, in short: what still passes through something after the program has put right
    what it could. Empty: nothing.
    """
    if not any(part["art"] == "zahnrad" for part in parts):
        return ""
    try:
        plan = _Plan(parts, {})

        def name(i: int) -> str:
            return plan.text(i) or f"z{i + 1}"

        pairs = list(
            dict.fromkeys(
                f"{name(i)} und {name(j)}" for train in _trains(plan) for i, j in train.collides()
            )
        )
    except (ValueError, KeyError, TypeError, IndexError, ZeroDivisionError, OverflowError):
        return ""
    return (
        f" Es stecken noch ineinander: {', '.join(pairs[:4])}. Beim nächsten Ändern "
        f"auseinanderrücken oder in eine andere Ebene setzen."
        if pairs
        else ""
    )


def snap_gears(parts: list[dict]) -> None:
    """Gears that mesh touch exactly at the pitch circle, and tooth meets gap.

    A gear whose winkel Claude named is not turned. Three gears in a circle, each of which meshes
    with each, would jam: the last one moves around the one before it until it no longer touches the
    other.
    """
    gears = [i for i, part in enumerate(parts) if part["art"] == "zahnrad"]
    if len(gears) < 2:
        return
    plan = _Plan([parts[i] for i in gears], {})

    def parallel(i: int, j: int) -> bool:
        return abs(_dot(plan.axis(i)[1], plan.axis(j)[1])) > 0.99

    done: set[int] = set()
    # each gear train by itself: in a clock they are only connected by their shafts
    for start in range(len(gears)):
        if start not in done:
            done |= _snap_train(parts, gears, plan, start, parallel)


def _snap_train(
    parts: list[dict],
    gears: list[int],
    plan: _Plan,
    start: int,
    parallel: Callable[[int, int], bool],
) -> set[int]:
    fixed: dict[int, int | None] = {start: None}
    turns = {start: 1.0}
    for _ in gears:
        for i in sorted(fixed):
            for j in range(len(gears)):
                if j in fixed or not (meshed := plan.mesh(i, j, 0.12)):
                    continue
                one, other = plan.parts[i], plan.parts[j]
                if parallel(i, j):
                    distance = plan.distance(plan.axis(j)[0], plan.axis(i))
                    if len(fixed) == 1 and not _is_ring(one) and not _is_ring(other):
                        factor = distance / (one["r"] + other["r"])
                        one["r"], other["r"] = one["r"] * factor, other["r"] * factor
                    elif (
                        0.88
                        < (
                            radius := one["r"] + distance
                            if _is_ring(other)
                            else one["r"] - distance
                            if _is_ring(one)
                            else distance - one["r"]
                        )
                        / other["r"]
                        < 1.12
                    ):
                        other |= {"r": radius} | (
                            {"r2": other["r2"] + radius - other["r"]} if _is_ring(other) else {}
                        )
                    teeth = round(one["anzahl"] * other["r"] / one["r"])
                    # coarse teeth in fine ones: nothing meshes like that
                    if (
                        abs(other["anzahl"] / teeth - 1) > 0.12
                        and 6 <= teeth <= 80
                        and not re.search(rf"\b{other['anzahl']}\b", other.get("text", ""))
                    ):
                        other["anzahl"] = teeth
                        meshed = plan.mesh(i, j, 0.12) or meshed
                fixed[j], turns[j] = i, turns[i] * meshed[0]
                for other_gear in fixed:
                    if (
                        other_gear not in (i, j)
                        and parallel(j, other_gear)
                        and not _is_ring(other)
                        and not _is_ring(plan.parts[other_gear])
                        and (other_mesh := plan.mesh(other_gear, j))
                        and abs(turns[other_gear] * other_mesh[0] / turns[j] - 1) > 0.02
                    ):
                        _move_around(parts, gears[j], gears[i], gears[other_gear], plan.axis(j)[1])
                        plan.axes.pop(j, None)
                        plan.build.measure(j)
                meshed = plan.mesh(i, j) or meshed
                if (
                    "winkel" in other
                    or abs(one["r"] / one["anzahl"] * other["anzahl"] / other["r"] - 1) > 0.15
                    or not parallel(i, j)
                ):
                    continue
                towards = meshed[1]
                # in a ring gear they mesh on the same side for both
                other_side = (
                    towards
                    if _is_ring(one) or _is_ring(other)
                    else [-direction_of for direction_of in towards]
                )

                # (angle of this direction, the direction across it), measured as in modell.js
                def measured(part: dict, direction: Any) -> tuple[float, list[float]]:
                    axis_direction = _unit(_add(part["punkte"][1], part["punkte"][0], -1))
                    x, y = _across(axis_direction)
                    return math.atan2(_dot(direction, y), _dot(direction, x)), _cross(
                        axis_direction, direction
                    )

                (angle, tangent), (other_angle, other_tangent) = (
                    measured(one, towards),
                    measured(other, other_side),
                )
                position = (
                    (angle - math.radians(one.get("winkel", 0.0))) / (2 * math.pi) * one["anzahl"]
                )
                target = position + 0.5 if _dot(tangent, other_tangent) > 0 else 0.5 - position
                other["winkel"] = round(
                    math.degrees(other_angle - (target % 1) * 2 * math.pi / other["anzahl"])
                    % (360 / other["anzahl"]),
                    4,
                )
    return set(fixed)


def _shorten_shafts(parts: list[dict]) -> None:
    """If the shaft of one gear reaches into the teeth of another, it ends before them.

    It keeps its own gear.
    """
    gears = [part for part in parts if part["art"] == "zahnrad" and "mal" not in part]
    for part in parts if len(gears) > 1 else ():
        # a housing around the gears is no shaft
        if (
            part["art"] != "zylinder"
            or "mal" in part
            or part["r"] > 0.7 * max(gear["r"] for gear in gears)
        ):
            continue
        start, direction = part["punkte"][0], _unit(_add(part["punkte"][1], part["punkte"][0], -1))

        def place(point: Any) -> float:
            return _dot(_add(point, start, -1), direction)

        def beside(gear: dict) -> float:
            return math.hypot(
                *_add(_add(gear["punkte"][0], start, -1), direction, -place(gear["punkte"][0]))
            )

        parallel = [
            gear
            for gear in gears
            if abs(_dot(_unit(_add(gear["punkte"][1], gear["punkte"][0], -1)), direction)) > 0.99
        ]
        own: list[Any] = [
            sorted(map(place, gear["punkte"]))
            for gear in parallel
            if beside(gear) < 0.05 * gear["r"]
        ]
        x, y = 0.0, place(part["punkte"][1])
        own = [(low, high) for low, high in own if low < y and high > x]
        if not own:
            continue
        low, high = min(span[0] for span in own), max(span[1] for span in own)
        for gear in parallel:
            other_low, other_high = sorted(map(place, gear["punkte"]))
            if (
                gear.get("r2", 0) > gear["r"]
                or not 0.05 * gear["r"]
                < beside(gear)
                < gear["r"] * (1 + 2 / gear["anzahl"]) + part["r"]
                or other_low >= y
                or other_high <= x
            ):
                continue
            if other_high <= low:
                x = max(x, (other_high + low) / 2)
            elif other_low >= high:
                y = min(y, (other_low + high) / 2)
        if x > 0 or y < place(part["punkte"][1]):
            part["punkte"] = [_add(start, direction, x), _add(start, direction, y)]


def _move_around(parts: list[dict], j: int, around: int, away: int, axis_direction: list) -> None:
    """Gear j travels around the gear `around` until it no longer touches `away`.

    Its shaft goes along.
    """
    own, centre, avoided = (parts[i]["punkte"][0] for i in (j, around, away))
    air = parts[j]["r"] + parts[away]["r"] + 5 * parts[j]["r"] / parts[j]["anzahl"]

    def rotated(point: Any, angle: float) -> list[float]:
        return _add(
            centre,
            _add(
                _add(
                    [math.cos(angle) * value for value in _add(point, centre, -1)],
                    _cross(axis_direction, _add(point, centre, -1)),
                    math.sin(angle),
                ),
                axis_direction,
                _dot(axis_direction, _add(point, centre, -1)) * (1 - math.cos(angle)),
            ),
        )

    def distance_across(value: Any) -> float:
        return math.hypot(*_add(value, axis_direction, -_dot(value, axis_direction)))

    side = (
        1
        if distance_across(_add(rotated(own, 0.05), avoided, -1))
        > distance_across(_add(own, avoided, -1))
        else -1
    )
    angle = next(
        (
            side * n * 0.02
            for n in range(1, 80)
            if distance_across(_add(rotated(own, side * n * 0.02), avoided, -1)) >= air
        ),
        None,
    )
    if angle is None:
        return
    shift = _add(rotated(own, angle), own, -1)
    for part in parts:
        if (
            part is parts[j]
            or part["art"] in ("zylinder", "drehkoerper", "ring")
            and distance_across(_add(part["punkte"][0], own, -1)) < 0.05 * parts[j]["r"]
            and "um" not in part
        ):
            part["punkte"] = [_add(point, shift) for point in part["punkte"]]


def _add_cranks(parts: list[dict]) -> None:
    """Claude mostly draws pistons, a line as the rod and a straight crankshaft.

    Like that it cannot move anything: here it gets its crank throw (two webs, a pin between them),
    the stroke fits into the cylinder, and the line becomes a rod that reaches from the pin into the
    piston.
    """
    plan = _Plan(parts, {})
    pistons = [
        i
        for i in plan.things
        if plan.is_named(PISTON, i)
        and not plan.is_named(STANDS, i)
        and parts[i]["art"] in ("zylinder", "quader", "drehkoerper")
        and "mal" not in parts[i]
    ]
    rods = [
        i
        for i in plan.things
        if plan.is_named(ROD, i)
        and parts[i]["art"] in ("linie", "zylinder", "rohr", "quader")
        and "mal" not in parts[i]
    ]
    shafts = [
        i
        for i in plan.things
        if (plan.is_named(CRANKSHAFT, i) or plan.is_named(SHAFT, i))
        and parts[i]["art"] == "zylinder"
        and "mal" not in parts[i]
    ]
    if not pistons or not rods or not shafts or any(plan.is_named(CRANK, i) for i in plan.things):
        return
    shaft_index = min(shafts, key=lambda i: (not plan.is_named(CRANKSHAFT, i), i))
    shaft, axis = parts[shaft_index], plan.axis(shaft_index)
    direction_of_shaft, shaft_radius, gaps, pins, reaches = axis[1], shaft["r"], [], [], []
    for piston in pistons:
        direction, middle = plan.direction(piston), plan.things[piston].middle
        rod_index = min(
            (rod for rod in rods), key=lambda rod: plan.things[rod].nearest(middle)[0], default=None
        )
        across = _add(middle, axis[0], -1)
        if rod_index is None or abs(_dot(direction, direction_of_shaft)) > 0.2:
            continue
        rods.remove(rod_index)
        direction = direction if _dot(across, direction) > 0 else [-value for value in direction]
        side, rod = _cross(direction_of_shaft, direction), parts[rod_index]
        # the shaft does not lie below the piston
        if abs(_dot(across, side)) > 0.25 * plan.reach_from(piston, (middle, direction)):
            continue

        def height_of(point: Any) -> float:
            # from the axis of the shaft
            return _dot(_add(point, axis[0], -1), direction)

        def span(i: Any) -> list[float]:
            return (
                sorted(height_of(corner) for corner in parts[i]["punkte"])
                if parts[i]["art"] == "zylinder"
                else sorted(height_of(corner) for corner in plan.things[i].box)
            )

        (low, high), radius = (
            span(piston),
            plan.reach_from(piston, (middle, direction))
            if parts[piston]["art"] == "quader"
            else max(parts[piston]["r"], *(x for _, x in parts[piston].get("profil", ())), 0.0),
        )
        length, mid_height = high - low, (low + high) / 2
        sleeves: list[Any] = [
            span(i)
            for i in plan.things
            if i != piston
            and parts[i]["art"] in ("zylinder", "drehkoerper")
            and plan.same_axis(
                (
                    middle,
                    direction if max(direction, key=abs) > 0 else [-value for value in direction],
                ),
                plan.axis(i),
            )
            and plan.reach_from(i, (middle, direction)) > radius
        ]
        sleeves = [(x, y) for x, y in sleeves if x < mid_height < y]
        bottom, top = (
            max((x for x, _ in sleeves), default=-math.inf),
            min((y for _, y in sleeves), default=math.inf),
        )
        thickness = (
            rod["r"]
            if rod["art"] in ("zylinder", "rohr")
            else rod["dicke"] / 2
            if rod.get("dicke")
            else 0.18 * radius
        )
        thickness = min(max(thickness, 0.1 * radius), 0.3 * radius)
        # as much stroke as there is room; mostly about as much as the piston is wide
        for n in range(40):
            arm = 0.9 * radius * 0.95**n
            web, air = arm + 1.5 * thickness, 0.3 * thickness
            highest, lowest = (
                top - 0.04 * length - length / 2,
                max(bottom + 0.3 * length, web + air + length / 2),
            )
            # where the middle of the piston is at the very top
            top_dead_centre = max(min(mid_height + arm, highest), min(lowest + 2 * arm, highest))
            if top_dead_centre - 2 * arm >= lowest - 1e-9 and top_dead_centre - arm > 2.4 * arm:
                break
        else:
            continue
        rod_length = top_dead_centre - arm
        # it stays where Claude drew it if it gets there
        new = min(max(mid_height, top_dead_centre - 1.96 * arm), top_dead_centre - 0.04 * arm)
        parts[piston]["punkte"] = [
            _add(point, direction, new - mid_height) for point in parts[piston]["punkte"]
        ]
        angle = math.acos(min(max((arm**2 + new**2 - rod_length**2) / (2 * arm * new), -1.0), 1.0))
        on_right = (
            1 if sum(_dot(_add(point, axis[0], -1), side) for point in rod["punkte"]) >= 0 else -1
        )
        # on the axis of the shaft, below the piston
        on_shaft = _add(_add(middle, direction, -height_of(middle)), direction_of_shaft, 0.0)
        on_shaft = _add(
            axis[0], direction_of_shaft, _dot(_add(on_shaft, axis[0], -1), direction_of_shaft)
        )
        pin = _add(
            _add(on_shaft, direction, arm * math.cos(angle)), side, on_right * arm * math.sin(angle)
        )
        for x in ("lauf", "tempo", "dicke", "r2", "innen", "von", "nach", "an", "seite"):
            rod.pop(x, None)
        rod |= {"art": "zylinder", "punkte": [pin, _add(on_shaft, direction, new)], "r": thickness}
        half, disc = thickness + air, max(1.1 * thickness, 0.12 * radius)
        place = _dot(_add(on_shaft, axis[0], -1), direction_of_shaft)
        gaps.append((place - half, place + half, (disc, web), (disc, web)))
        pins.append(
            {
                "punkte": [
                    _add(pin, direction_of_shaft, -half - disc / 2),
                    _add(pin, direction_of_shaft, half + disc / 2),
                ],
                "r": 1.2 * thickness,
            }
        )
        reaches += [place - half - 3 * disc, place + half + 3 * disc]
        shaft_radius = min(shaft_radius, 0.5 * arm)
    if not pins:
        return
    low_end, high_end = sorted(
        float(_dot(_add(point, axis[0], -1), direction_of_shaft)) for point in shaft["punkte"]
    )
    for part in parts:  # a flywheel as a mere ring would float around the shaft
        if (
            part["art"] == "ring"
            and plan.same_axis(axis, plan.axis(parts.index(part)))
            and part["r"] - part.get("r2", 0.15 * part["r"]) > shaft_radius
            and "mal" not in part
        ):
            half = part.pop("r2", 0.15 * part["r"])
            part |= {
                "art": "zylinder",
                "punkte": [
                    _add(part["punkte"][0], direction_of_shaft, -half),
                    _add(part["punkte"][0], direction_of_shaft, half),
                ],
                "r": part["r"] + half,
            }
    shaft["r"] = shaft_radius
    _interrupt(
        shaft,
        axis,
        min(low_end, *reaches),
        max(high_end, *reaches),
        sorted(gaps),
        _dot(_add(shaft["punkte"][0], axis[0], -1), direction_of_shaft),
    )
    shaft["zapfen"] = pins


def _clear_crank_drive(parts: list[dict]) -> None:
    """Once per turn the rod passes through the axis of the crankshaft: nothing may be there.

    The shaft ends at its web or is interrupted between two webs, and piston and cylinder stay clear
    of the webs.
    """
    plan = _Plan(parts, {})
    plan.make()
    # for each shaft, where it is interrupted: (from, to, disc on the left, disc on the right)
    gaps: dict[int, list] = {}
    for piston, rod, turner, axis, pin, joint, direction, arm in plan.cranks:
        part, direction_of_shaft, group, round_kinds = (
            parts[rod],
            axis[1],
            plan.group(turner),
            ("zylinder", "drehkoerper"),
        )
        thickness = (
            part["r"]
            if part["art"] not in ("quader", "platte")
            else sum(
                abs(value) * size
                for value, size in zip(direction_of_shaft, plan.things[rod].size, strict=False)
            )
            / 2
        )

        def place(point: Any) -> float:
            # how far along the axis
            return _dot(_add(point, axis[0], -1), direction_of_shaft)

        def width_of(i: int) -> tuple:
            return (
                tuple(sorted(place(point) for point in parts[i]["punkte"]))
                if parts[i]["art"] in round_kinds
                else tuple(sorted(place(point) for point in plan.things[i].box))
            )

        air = max(0.25 * thickness, 0.004 * plan.extent)
        start, end = (
            min(place(pin), place(joint)) - thickness - air,
            max(place(pin), place(joint)) + thickness + air,
        )
        turning_along = [
            i
            for i, point in enumerate(plan.plan)
            if point
            and "um" in point
            and plan.group(i) == group
            and i != rod
            and plan.same_axis(axis, point["um"])
            and "mal" not in parts[i]
        ]
        crank_pin = min(
            (
                i
                for i in turning_along
                if parts[i]["art"] == "zylinder"
                and plan.things[i].nearest(pin)[0] <= 2 * plan.exact
                and plan.distance(parts[i]["punkte"][0], axis) > 0.5 * arm
            ),
            key=lambda i: plan.reach_from(i, axis),
            default=None,
        )
        round_ = [
            i
            for i in turning_along
            if i != crank_pin
            and parts[i]["art"] in round_kinds
            and plan.same_axis(axis, plan.axis(i))
        ]
        webs = [
            i
            for i in turning_along
            if i != crank_pin
            and plan.reach_from(i, axis) >= 0.7 * arm
            and (plan.is_named(CRANK, i) or crank_pin is not None and plan.is_near(i, crank_pin, 3))
        ]
        shafts = [
            i
            for i in round_
            if i not in webs
            and width_of(i)[0] < end
            and width_of(i)[1] > start
            and plan.reach_from(i, axis) < 0.95 * arm
        ]
        extent = max(
            (plan.reach_from(i, axis) for i in webs),
            default=plan.reach_from(turner, axis)
            if parts[turner].get("zapfen")
            else arm + (parts[crank_pin]["r"] if crank_pin is not None else thickness),
        )
        sides: dict[int, float] = {}
        for i in webs:
            low, high = width_of(i)
            if low < end and high > start:  # it is in the way
                # exactly in the middle: it becomes two, with the rod between them
                if i in round_ and start < (low + high) / 2 < end:
                    web_thickness = max((high - low) / 2, thickness)
                    _interrupt(
                        parts[i],
                        axis,
                        start - web_thickness,
                        end + web_thickness,
                        [(start, end, None, None)],
                        place(parts[i]["punkte"][0]),
                    )
                    sides |= {-1: start - web_thickness / 2, 1: end + web_thickness / 2}
                    continue
                shift = start - high if low + high < start + end else end - low
                parts[i]["punkte"] = [
                    _add(point, direction_of_shaft, shift) for point in parts[i]["punkte"]
                ]
                low, high = low + shift, high + shift
            side = -1 if low + high < start + end else 1
            sides[side] = (
                max(sides.get(side, -math.inf), (low + high) / 2)
                if side < 0
                else min(sides.get(side, math.inf), (low + high) / 2)
            )
        if crank_pin is not None and sides:  # the pin reaches into each web
            low, high = width_of(crank_pin)
            _stretch(
                parts[crank_pin],
                direction_of_shaft,
                min(low, sides.get(-1, low)),
                max(high, sides.get(1, high)),
                place,
            )
        for i in shafts:
            web_thickness = max(0.8 * thickness, 0.3 * plan.reach_from(i, axis))
            # there is no web: the shaft itself gets two, otherwise the pin would float
            disc = None if sides or crank_pin is None else (web_thickness, extent)
            low, high = (
                sides.get(-1, None if sides else start),
                sides.get(1, None if sides else end),
            )
            gaps.setdefault(i, []).append(
                (
                    -math.inf if low is None else low,
                    math.inf if high is None else high,
                    disc,
                    axis,
                    place,
                )
            )
        _clear_piston(
            parts,
            plan,
            piston,
            rod,
            axis,
            pin,
            joint,
            direction,
            arm,
            thickness,
            extent if webs or parts[turner].get("zapfen") else arm + thickness,
            [i for i in webs if i in round_],
        )
    for i, low in gaps.items():
        axis, place = low[0][3], low[0][4]
        x, y = sorted(place(point) for point in parts[i]["punkte"])
        x, y = (
            max([x, *(high for value, high, *_ in low if value == -math.inf)]),
            min([y, *(value for value, high, *_ in low if high == math.inf)]),
        )
        if y - x > 0.02 * plan.extent:
            _interrupt(
                parts[i],
                axis,
                x,
                y,
                sorted(
                    (value, high, web_thickness, web_thickness)
                    for value, high, web_thickness, *_ in low
                    if math.isfinite(value) and math.isfinite(high) and x < value < high < y
                ),
                place(parts[i]["punkte"][0]),
            )


def _stretch(part: dict, direction: list, start: float, end: float, place: Any) -> None:
    """A body along the axis now reaches from start to end, in the same direction as before."""
    one, other = part["punkte"][:2]
    x, y = (start, end) if place(one) < place(other) else (end, start)
    part["punkte"] = [
        _add(one, direction, x - place(one)),
        _add(other, direction, y - place(other)),
    ]


def _interrupt(
    part: dict, axis: Sequence, start: float, end: float, gaps: list, offset: float
) -> None:
    """A cylinder on the axis that reaches from start to end and is missing in the gaps; disc
    (thickness, radius) stands at its ends there.
    """
    if part["art"] != "zylinder" and gaps:
        return
    start_point, direction = part["punkte"][0], axis[1]
    part["punkte"] = [
        _add(start_point, direction, start - offset),
        _add(start_point, direction, end - offset),
    ]
    if not gaps:
        return
    radius, length = part["r"], end - start
    profile = [[0.0, radius]]
    for low, high, left, right in gaps:
        for place, disc, sign in ((low, left, -1), (high, right, 1)):
            corners = (
                [
                    [place + sign * disc[0], radius],
                    [place + sign * disc[0], disc[1]],
                    [place, disc[1]],
                    [place, 0.0],
                ]
                if disc
                else [[place, radius], [place, 0.0]]
            )
            profile += [
                [(x - start) / length, y] for x, y in (corners if sign < 0 else corners[::-1])
            ]
    part |= {"art": "drehkoerper", "profil": [*profile, [1.0, radius]], "r": 0.0}
    for key in ("r2", "innen"):
        part.pop(key, None)


def _clear_piston(
    parts: list[dict],
    plan: _Plan,
    piston: int,
    rod: int,
    axis: Sequence,
    pin: Any,
    joint: Any,
    direction: Any,
    arm: float,
    thickness: float,
    web: float,
    webs: list[int],
) -> None:
    """At the bottom the piston stays above the webs and in the cylinder, and the rod does not graze
    its rim.
    """
    piston_part, direction_of_shaft = parts[piston], axis[1]
    if piston_part["art"] != "zylinder":
        return
    direction = (
        direction
        if _dot(_add(joint, axis[0], -1), direction) > 0
        else [-direction_of for direction_of in direction]
    )

    def height(point: Any) -> Any:
        return _dot(_add(point, axis[0], -1), direction)

    across = _cross(direction_of_shaft, direction)
    length, positions = math.dist(pin, joint), []
    for n in range(48):  # (how high the piston is then, where the pin is)
        angle = n * math.pi / 24
        pin_offset = (arm * math.sin(angle), arm * math.cos(angle))
        beside = _dot(_add(joint, axis[0], -1), across) - pin_offset[0]
        positions.append((pin_offset[1] + math.sqrt(max(length**2 - beside**2, 0.0)), pin_offset))
    lowest, highest = (
        min(height_ for height_, _ in positions) - height(joint),
        max(height_ for height_, _ in positions) - height(joint),
    )
    bottom, top = sorted(height(point) for point in piston_part["punkte"])
    air = max(0.02 * plan.extent, 0.25 * thickness)
    missing = web + air - (bottom + lowest)
    if missing > 0:  # first the webs a little smaller, then the piston a little shorter
        for i in webs:
            new = (
                max(parts[i]["r"] - missing, arm + 0.6 * thickness)
                if parts[i]["art"] == "zylinder"
                else 0
            )
            web = min(web, max(new, 0)) if new else web
            parts[i] |= {"r": new} if new else {}
        missing = web + air - (bottom + lowest)
        if 0 < missing < 0.4 * (top - bottom):
            _stretch(piston_part, direction, bottom + missing, top, height)
            bottom += missing
    for i, part in enumerate(parts):
        if (
            part["art"] == "zylinder"
            and not part.get("innen")
            and plan.is_named(STANDS, i)
            and piston_part["r"] < 0.98 * part["r"]
            and plan.distance(joint, plan.axis(i)) < 0.1 * part["r"]
            and (lambda x, y: x < bottom < y)(*sorted(height(point) for point in part["punkte"]))
        ):
            # a solid cylinder with a piston in it is meant to be hollow
            part["innen"] = min(1.03 * piston_part["r"], 0.98 * part["r"])
        if (
            part["art"] != "zylinder"
            or i in (piston, rod)
            or not part.get("innen")
            or abs(_dot(plan.axis(i)[1], direction)) < 0.99
            or plan.distance(joint, plan.axis(i)) > 0.1 * part["r"]
            or part["r"] < piston_part["r"]
        ):
            continue
        if 0.85 * piston_part["r"] < part["innen"] < 1.01 * piston_part["r"]:
            piston_part["r"] = 0.97 * part["innen"]
        x, y = sorted(height(point) for point in part["punkte"])
        # so far down that it still guides it at the bottom
        x = max(min(x, bottom + lowest + 0.3 * (top - bottom)), min(x, web + air))

        def is_tight(x: float) -> bool:
            return any(
                abs(pin_offset[0]) * (height_ - x) / (height_ - pin_offset[1]) + thickness * 1.1
                > part["innen"]
                for height_, pin_offset in positions
                if height_ > x > pin_offset[1]
            )

        while is_tight(x) and x < bottom + lowest + 0.7 * (top - bottom):
            x += 0.01 * plan.extent
        _stretch(part, direction, x, max(y, top + highest + 0.01 * plan.extent), height)


# -- blades and what stands around them -----------------------------------------------------------
# Claude often gives housings as a solid body, and in a size into which its blades do not fit. Then
# only one thing is certain, what never passes through anything: what turns has room in what stands
# still
_VESSEL_WORDS = (
    r"behälter|tank|becken|gefä(?:ss|ß)|becher|topf|schüssel|kessel|trog|container|"
    r"vessel|bowl|jar|beaker|tub|pot"
)
VESSEL = _ends_with(_VESSEL_WORDS)  # something turns inside it, never in front of it
SHELL = _ends_with(
    rf"gehäuse|mantel|hülle|verkleidung|haube|housing|casing|case|cover|shell|cowl|cowling|shroud|"
    rf"nacelle|{_VESSEL_WORDS}"
)
# how much air a shell leaves, how thick its wall is; up to this much too long, blades get shorter,
# beyond that the shell gets wider
AIR, WALL, SHORTER = 1.04, 0.06, 1.25


def _width_at(part: dict, position: float) -> float:
    """How far a cylinder or a body of revolution reaches at this point of its axis (0 to 1)."""
    return (
        _radius_at(part["profil"], position)
        if part["art"] == "drehkoerper"
        else part["r"] + (part.get("r2", part["r"]) - part["r"]) * position
    )


def _tip(part: dict) -> float:
    """This is how far the corners of the twisted blades reach: a little further than r2."""
    half, twist = math.dist(*part["punkte"][:2]) / 2, math.radians(part.get("winkel", 30.0)) * 1.4
    return math.hypot(
        part["r2"],
        half * abs(math.sin(twist)) + min(half * 0.32, part["r2"] * 1.2 / part["anzahl"]) / 2,
    )


def _rings_of(parts: list[dict]) -> list[tuple]:
    """Every ring of blades: (part, middle, direction, half depth)."""
    found = []
    for part in parts:
        if part["art"] == "schaufeln" and ("um" not in part or part.get("mal", 1) == 1):
            start, end = part["punkte"][:2]
            direction, half = _unit(_add(end, start, -1)), math.dist(start, end) / 2
            found += [
                (
                    part,
                    _add(_add(start, direction, half), part.get("schritt", (0, 0, 0)), k),
                    direction,
                    half,
                )
                for k in range(part.get("mal", 1))
            ]
    return found


def _room_for_blades(parts: list[dict]) -> bool:
    """What stands around blades encloses them or ends before them.

    A solid shell becomes hollow, one that is much too tight wider, and what sits on its outside
    moves along. A large ring at the end of a single shell into which everything else fits stands in
    front of it: the propeller, the rotor in front of the nacelle. True: a shell has become wider.
    """
    rings_of_blades, widened = _rings_of(parts), list[Any]()
    if not rings_of_blades:
        return False
    round_ = [
        part
        for part in parts
        if part["art"] in ("zylinder", "drehkoerper")
        and "mal" not in part
        and part.get("lauf") not in ("dreht", "pendelt")
        and not (
            _named_like(TURNS, part.get("text", "")) > _named_like(STANDS, part.get("text", ""))
        )
    ]
    shells = [
        part
        for part in round_
        if _named_like(SHELL, part.get("text", ""))
        and _named_like(SHELL, part["text"]) >= _named_like(TURNS, part["text"])
    ]
    # as it was given, before anything gets wider
    inside = {
        id(shell): [x for x in shells if x is not shell and _lies_inside(x, shell)]
        for shell in round_
    }
    # from the inside to the outside: what lies outside follows what has become wider inside
    for shell in sorted(round_, key=lambda part: max(_width_at(part, x / 8) for x in range(9))):
        start, direction, length, on_axis = _on_the_axis(shell, rings_of_blades)
        # a ring whose middle is already outside only reaches in a little
        for is_before in (True, False) if not _named_like(VESSEL, shell.get("text", "")) else ():
            way = [
                ring[1] + 1.15 * ring[2] if is_before else ring[1] - 1.15 * ring[2]
                for ring in on_axis
                if (ring[1] < 0 if is_before else ring[1] > length)
                and ring[3]
                > (
                    shell.get("innen")
                    or (
                        _width_at(shell, 0 if is_before else 1) - shell["dicke"]
                        if shell.get("dicke")
                        else 0
                    )
                )
            ]
            if way:
                _shorten(
                    shell, max(way) if is_before else min(way), is_before, start, direction, length
                )
                start, direction, length, on_axis = _on_the_axis(shell, rings_of_blades)
        # if a shell inside it has become wider, that needs room as well
        inner_shells = _inner_shells(
            [x for x in inside[id(shell)] if any(x is y for y in widened)], start, direction, length
        )
        if not on_axis and all(
            radius <= 0.97 * _width_at(shell, x) for x, _, radius in inner_shells
        ):
            continue
        # whatever it is called: the blades are inside it
        is_shell = any(shell is x for x in shells) or all(
            ring[3] <= SHORTER * _width_at(shell, min(max(ring[1] / length, 0), 1))
            for ring in on_axis
        )
        shells_inside = inside[id(shell)] if is_shell else []
        outside = [
            ring
            for ring in on_axis
            if ring[3] > SHORTER * _width_at(shell, min(max(ring[1] / length, 0), 1))
        ]
        in_front = [
            ring
            for ring in outside
            if not 0.2 * length < ring[1] < 0.8 * length
            and not shells_inside
            and not _named_like(VESSEL, shell.get("text", ""))
        ]
        # it ends before them
        if in_front and (not is_shell or len(in_front) == len(outside)) or not is_shell:
            for part, position, half, _ in (
                in_front
                if is_shell
                else [ring for ring in on_axis if not 0.3 * length < ring[1] < 0.7 * length]
            ):
                start, direction, length, _ = _on_the_axis(shell, ())
                position = (
                    _dot(_add(_add(*part["punkte"][:2]), [2 * x for x in start], -1), direction) / 2
                    if "mal" not in part
                    else position
                )
                _shorten(
                    shell,
                    position + 1.15 * half if position < length / 2 else position - 1.15 * half,
                    position < length / 2,
                    start,
                    direction,
                    length,
                )
            start, direction, length, on_axis = _on_the_axis(shell, rings_of_blades)
            # what stays inside it still needs room there
            on_axis, outside = (
                [
                    ring
                    for ring in on_axis
                    if ring[3] <= SHORTER * _width_at(shell, min(max(ring[1] / length, 0), 1))
                ],
                [],
            )
            if not is_shell or not on_axis:
                continue
        old = dict(
            shell,
            punkte=[start, _add(start, direction, length)],
            **({"profil": [list(point) for point in shell["profil"]]} if "profil" in shell else {}),
        )
        needed, is_solid = (
            [
                (min(max(ring[1] / length, 0), 1), ring[2] / length, AIR * ring[3])
                for ring in on_axis
            ]
            + inner_shells,
            not shell.get("innen") and not shell.get("dicke"),
        )
        if not outside and all(
            radius <= 0.97 * _width_at(shell, x) for x, _, radius in inner_shells
        ):
            inner = max(radius_needed for _, _, radius_needed in needed)
            outer = min(_width_at(shell, x) for x, _, _ in needed)
            hollow = shell.get("innen") or outer - shell.get("dicke", outer)
            # given as solid and meant to be hollow
            if is_solid and not (shell.get("glas") and inner <= (1 - WALL) * outer):
                if shell["art"] == "zylinder":
                    shell["innen"] = min(max(inner, 0.88 * outer), (1 - WALL) * outer)
                else:
                    shell["dicke"] = max(min(outer - inner, 0.12 * outer), WALL * outer)
                _close_ends(parts, shell, needed, start, direction, length)
            # hollow, but with such thick walls that they would be stuck in the wall
            elif 0 < hollow < 0.88 * inner / AIR:
                shell |= (
                    {"innen": min(inner, (1 - WALL) * outer)}
                    if shell["art"] == "zylinder"
                    else {"dicke": max(outer - inner, WALL * outer)}
                )
            continue
        wall = WALL * max(radius_needed for _, _, radius_needed in needed)
        profile = sorted(
            [
                [x, _width_at(shell, x)]
                for x in {0.0, 1.0, *(point[0] for point in shell.get("profil", ()))}
            ]
            + [
                [min(max(x + sign * half * 1.3, 0.0), 1.0), 0.0]
                for x, half, _ in needed
                for sign in (-1, 1)
            ]
        )
        for point in profile:
            point[1] = max(
                point[1] or _width_at(old, point[0]),
                *(
                    radius_needed + wall
                    for x, half, radius_needed in needed
                    if abs(point[0] - x) <= 1.31 * half
                ),
                0.0,
            )
        # before the first and after the last ring it stays this wide: no step at the rim
        first, last = min(needed), max(needed)
        for point in profile:
            point[1] = max(
                point[1],
                first[2] + wall if point[0] < first[0] < 0.25 else 0,
                last[2] + wall if point[0] > last[0] > 0.75 else 0,
            )
        shell |= {
            "art": "drehkoerper",
            "profil": [
                point
                for i, point in enumerate(profile)
                if not i or point[0] - profile[i - 1][0] > 1e-6
            ],
            "dicke": max(
                wall, shell.get("dicke", 0.0) if shell.get("dicke", 0) < 2 * wall else wall
            ),
            "r": 0.0,
        }
        shell.pop("innen", None)
        shell.pop("r2", None)
        _move_along(parts, old, shell)
        if is_solid:
            _close_ends(parts, shell, needed, start, direction, length)
        widened.append(shell)
    return bool(widened)


def _close_ends(
    parts: list[dict], shell: dict, needed: list[tuple], start: list, direction: list, length: float
) -> None:
    """A flat housing (pump, gearbox) stays closed at the front and back even when it is hollow,
    except for a hole for what leads into it there. A long one is a duct and stays open.
    """
    extent = max(_width_at(shell, x / 8) for x in range(9))
    if length > 0.9 * extent:
        return
    profile = (
        [list(point) for point in shell["profil"]]
        if shell["art"] == "drehkoerper"
        else [[0.0, shell["r"]], [1.0, shell.get("r2", shell["r"])]]
    )
    wall = shell.get("dicke") or min(_width_at(shell, 0), _width_at(shell, 1)) - shell["innen"]
    for end in (0.0, 1.0):
        entering = [
            part["r"]
            for part in parts
            if part is not shell
            and part["art"] in ("zylinder", "rohr")
            and len(part["punkte"]) == 2
            and any(
                math.dist(
                    _add(start, direction, end * length),
                    _add(start, direction, _dot(_add(point, start, -1), direction)),
                )
                < 0.6 * length
                for point in part["punkte"]
            )
            and all(
                math.hypot(
                    *_add(offset := _add(point, start, -1), direction, -_dot(offset, direction))
                )
                < 0.05 * extent
                for point in part["punkte"]
            )
            and min(_dot(_add(point, start, -1), direction) / length for point in part["punkte"])
            < end + 0.05
            and max(_dot(_add(point, start, -1), direction) / length for point in part["punkte"])
            > end - 0.05
        ]
        # this much room there is up to the first ring
        free = min(abs(x - end) - 1.15 * half for x, half, _ in needed)
        hole = max(
            [1.08 * radius + wall for radius in entering if radius < 0.6 * extent],
            default=0.3 * extent,
        )
        if free > 0.03 and hole < 0.8 * extent:
            depth, edge = min(free, 0.12), _width_at(shell, end)
            profile = [point for point in profile if abs(point[0] - end) > depth] + [
                [end, hole],
                [abs(end - depth), max(edge, _width_at(shell, abs(end - depth)))],
            ]
    shell |= {"art": "drehkoerper", "profil": sorted(profile), "dicke": wall, "r": 0.0}
    shell.pop("innen", None)
    shell.pop("r2", None)


def _on_the_axis(shell: dict, rings_of_blades: Iterable[tuple]) -> tuple[list, list, float, list]:
    """Start, direction and length of the body, and which rings turn on its axis inside it: (part,
    how far along the axis, half depth, tip). A shaft or hub on which they sit does not count.
    """
    start, end = shell["punkte"][:2]
    direction, length, on_axis = _unit(_add(end, start, -1)), math.dist(start, end), []
    for part, middle, ring_direction, half in rings_of_blades:
        offset = _add(middle, start, -1)
        position = _dot(offset, direction)
        if (
            abs(_dot(ring_direction, direction)) > 0.995
            and math.hypot(*_add(offset, direction, -position)) < 0.05 * part["r2"]
            and -1.15 * half < position < length + 1.15 * half
            and _width_at(shell, min(max(position / length, 0), 1)) > 1.1 * part["r"]
        ):
            on_axis.append((part, position, half, _tip(part)))
    return start, direction, length, on_axis


def _inner_shells(shells: list[dict], start: list, direction: list, length: float) -> list[tuple]:
    """How far the shells reach inside this one, at nine points on their axis: (point, half width,
    room).
    """
    found = []
    for shell in shells:
        start_at, end_at = (
            _dot(_add(point, start, -1), direction) / length for point in shell["punkte"][:2]
        )
        found += [
            (
                start_at + (end_at - start_at) * k / 8,
                abs(end_at - start_at) / 16,
                1.03 * _width_at(shell, k / 8),
            )
            for k in range(9)
            if 0 <= start_at + (end_at - start_at) * k / 8 <= 1
        ]
    return found


def _lies_inside(inner: dict, outer: dict) -> bool:
    """Does this shell lie inside that one, on the same axis?"""
    start, end = outer["punkte"][:2]
    direction, length, middle = (
        _unit(_add(end, start, -1)),
        math.dist(start, end),
        [(one + other) / 2 for one, other in zip(*inner["punkte"][:2], strict=False)],
    )
    offset = _add(middle, start, -1)
    position = _dot(offset, direction)
    return (
        0 < position < length
        and math.hypot(*_add(offset, direction, -position))
        < 0.1 * _width_at(outer, position / length)
        and _width_at(inner, 0.5) < _width_at(outer, position / length)
    )


def _shorten(
    shell: dict, limit: float, at_front: bool, start: list, direction: list, length: float
) -> None:
    """The body only begins there or ends there (limit: how far along its axis).

    At least a quarter of it remains.
    """
    limit = (
        min(max(limit, 0.0), 0.75 * length) if at_front else max(min(limit, length), 0.25 * length)
    )
    low, high = (limit, length) if at_front else (0.0, limit)
    if shell["art"] == "drehkoerper":
        centre = [point for point in shell["profil"] if low / length < point[0] < high / length]
        shell["profil"] = [
            [(x * length - low) / (high - low), radius]
            for x, radius in [
                [low / length, _width_at(shell, low / length)],
                *centre,
                [high / length, _width_at(shell, high / length)],
            ]
        ]
    elif "r2" in shell:
        shell["r"], shell["r2"] = _width_at(shell, low / length), _width_at(shell, high / length)
    shell["punkte"] = [_add(start, direction, low), _add(start, direction, high)]


def _move_along(parts: list[dict], old: dict, new: dict) -> None:
    """What sat on the outside of the old shell sits on the new one afterwards."""
    start, end = old["punkte"]
    direction, length = _unit(_add(end, start, -1)), math.dist(start, end)

    # where on the axis, how far beside it, in which direction
    def place(point: Sequence[float]) -> tuple[float, float, list]:
        offset = _add(point, start, -1)
        position = _dot(offset, direction)
        across = _add(offset, direction, -position)
        return position / length, math.hypot(*across), _unit(across)

    def growth(position: float) -> float:
        return _width_at(new, min(max(position, 0), 1)) - _width_at(old, min(max(position, 0), 1))

    for part in parts:
        if part is new or part["art"] in ("schaufeln", "flaeche"):
            continue
        points = part["punkte"]
        middle = (
            [
                (one + other) / 2
                for one, other in zip(
                    points[0], points[1] if len(points) == 2 else points[0], strict=False
                )
            ]
            if len(points) < 3
            else [sum(point[i] for point in points) / len(points) for i in range(3)]
        )
        position, distance, outwards = place(middle)
        if not -0.02 < position < 1.02 or (wider := growth(position)) <= 0:
            continue
        outer = _width_at(old, min(max(position, 0), 1))
        is_along_axis = (
            len(points) >= 2
            and part["art"] in ("zylinder", "drehkoerper", "ring", "zahnrad", "feder")
            and abs(_dot(_unit(_add(points[1], points[0], -1)), direction)) > 0.995
        )
        if is_along_axis and distance < 0.05 * outer:
            if (
                _width_at(part, 0.5) if part["art"] in ("zylinder", "drehkoerper") else part["r"]
            ) > 0.95 * outer:
                for key in ("r", "innen") + (("r2",) if part["art"] == "zylinder" else ()):
                    if part.get(key):
                        part[key] += wider
                if "profil" in part:
                    part["profil"] = [[x, radius + wider] for x, radius in part["profil"]]
        elif part["art"] in ("rohr", "linie", "pfeil"):  # only the end that sat on it
            part["punkte"] = [
                _add(point, radius, growth(x))
                if 0.9 * outer < offset < 1.05 * (outer + wider)
                else point
                for point in points
                for x, offset, radius in [place(point)]
            ]
        elif distance > 0.9 * outer:
            part["punkte"] = [_add(point, outwards, wider) for point in points]


def _shorten_blades(parts: list[dict]) -> None:
    """Blades that only just stick out through their housing get a little shorter."""
    shells = [
        part
        for part in parts
        if (
            part["art"] == "zylinder"
            and part.get("innen")
            or part["art"] == "drehkoerper"
            and part.get("dicke")
        )
        and "mal" not in part
    ]
    for part in parts if shells else ():
        if part["art"] != "schaufeln" or "um" in part:
            continue
        start, end = part["punkte"]
        direction, half = _unit(_add(end, start, -1)), math.dist(start, end) / 2
        for k in range(part.get("mal", 1)):
            middle = _add(_add(start, direction, half), part.get("schritt", (0, 0, 0)), k)
            for shell in shells:
                shell_start, shell_end = shell["punkte"][:2]
                shell_direction, length = (
                    _unit(_add(shell_end, shell_start, -1)),
                    math.dist(shell_start, shell_end),
                )
                offset = _add(middle, shell_start, -1)
                if (
                    abs(_dot(direction, shell_direction)) < 0.995
                    or math.hypot(*_add(offset, shell_direction, -_dot(offset, shell_direction)))
                    > 0.02 * part["r2"]
                ):
                    continue
                positions = [
                    position
                    for position in (
                        _dot(offset, shell_direction) + factor * half
                        for factor in (-1, -0.5, 0, 0.5, 1)
                    )
                    if 0 <= position <= length
                ]
                inner = [
                    shell["innen"]
                    if shell["art"] == "zylinder"
                    else _radius_at(shell["profil"], position / length) - shell["dicke"]
                    for position in positions
                ]
                if inner and _tip(part) / SHORTER * (1 - WALL) * 0.99 < min(inner) < 1.01 * _tip(
                    part
                ):
                    part["r2"] = max(part["r2"] * 0.98 * min(inner) / _tip(part), part["r"] * 1.05)


def _radius_at(profile: list, position: float) -> float:
    for (low, radius), (high, other_radius) in zip(profile, profile[1:], strict=False):
        if low <= position <= high:
            return float(
                radius + (other_radius - radius) * (position - low) / (high - low)
                if high > low
                else min(radius, other_radius)
            )
    return float(profile[-1][1])


# -- on the board: what belongs to the shape while a model is running -----------------------------
def run_order(
    parts: list[dict],
    extra: dict[int, str] | None = None,
    groups: list[int] | None = None,
    speed: float = 1.0,
) -> dict | None:
    """For the stage: it runs. groups: only these; empty: everything. None: nothing moves here."""
    plan = make_plan(parts, extra)
    if not any(plan):
        return None
    return {
        "an": True,
        "plan": plan,
        "tempo": round(speed, 2),
        **({"nur": groups} if groups else {}),
        **({"dazu": {str(number): way for number, way in extra.items()}} if extra else {}),
    }


def is_wanted(parts: list[dict]) -> bool:
    """Does Claude want it to run? Only then does it name lauf."""
    return any(part.get("lauf") in KINDS[:3] for part in parts)


_WISH = re.compile(
    r"\b(?:lauf|läuf|dreh|rotier|beweg|kreisen|kreist|umkreis|flie(?:ss|ß)|ström|pendel|schwing|"
    r"anim|funktionier|aktion|betrieb|start|schalt|arbeit|run|spin|turn|rotat|mov|flow|orbit|work|"
    r"action)",
    re.I,
)


def was_wished(sentences: Sequence[str]) -> bool:
    """Did the user want to see movement?

    Small models give lauf even for "Wie ist ein Triebwerk aufgebaut?", and then it is to stand
    still.
    """
    return not sentences or bool(_WISH.search(sentences[-1]))


def begin(shape: dict, sentences: Sequence[str]) -> None:
    """Before a newly drawn model goes to the stage: it only runs if the user wanted that.

    What is running already (bis) stays as it is.
    """
    if (motion := shape.get("lauf")) and "bis" not in motion:
        if was_wished(sentences):
            shape["lauf"] = remember(None, motion)
        else:
            del shape["lauf"]


def keep_running(shape: dict, new: dict, sentences: Sequence[str] = ()) -> None:
    """The model `shape` changes to `new` while it is running (it is still growing, a part gets more
    exact or red): afterwards the plan fits the parts again. If Claude only now says how
    something moves, it starts running.
    """
    if shape.get("form") != "modell" or "teile" not in new or "lauf" in new:
        return
    old: Any = shape.get("lauf")
    starts = (
        was_wished(sentences)
        and is_wanted(new["teile"])
        and [part.get("lauf") for part in new["teile"]]
        != [part.get("lauf") for part in shape["teile"]]
    )
    if old or starts:
        order = run_order(
            new["teile"],
            {
                int(number): way
                for number, way in (old or {}).get("dazu", {}).items()
                if int(number) < len(new["teile"])
            },
            speed=(old or {}).get("tempo", 1.0),
        )
        # None: goes on running if it is running right now
        new["lauf"] = {
            **(order or {"plan": [None] * len(new["teile"])}),
            "an": True if starts and order else False if (old or {}).get("an") is False else None,
            **({"bis": time.monotonic() + RUN_S} if starts else {"bis": old.get("bis", 0)}),
        }


# -- what the user says about it ------------------------------------------------------------------
_IT = (
    r"(?:es|s|das|die|den|ihn|sie|alles|it|this|that|everything|(?:das|the)\s+(?:(?:ganze|"
    r"whole)\s+)?(?:modell|model|ding|thing|ganze))"
)
_NAME = (
    r"(?:(?:den|die|das|dem|der|the)\s+)?(?P<{n}>(?!(?:es|s|sie|ihn|alles|it|this|that|"
    r"everything|mir|me)\b)[\wäöüß][\wäöüß\s-]{{1,38}}?)"
)
_RUN = (
    r"(?:laufen|arbeiten|rennen|ausführen|abspielen|sich\s+bewegen|bewegen|in\s+bewegung|"
    r"losgehen|loslaufen|weiterlaufen|run|move|go|work)"
)
_TURN = (
    r"(?:(?:sich\s+)?(?:drehen|rotieren|kreisen|bewegen|rollen)|laufen|arbeiten|spin|rotate|"
    r"turn|run|move|work)"
)
_FLOW = r"(?:fliessen|fließen|strömen|laufen|flow|run)"
_AGAIN = r"(?:wieder|weiter|nochmals|noch\s+einmal|einmal|again)"
_SPEED = (
    r"(?P<viel>viel\s+|deutlich\s+|much\s+|a\s+lot\s+|way\s+)?(?P<t>schneller|langsamer|"
    r"faster|slower|more\s+slowly|more\s+quickly|slow(?:\s+(?:it|this|that))?\s+down|"
    r"speed(?:\s+(?:it|this|that))?\s+up|normal(?:\s+schnell)?|at\s+normal\s+speed)"
)
_BEFORE = (
    r"^(?:(?:und|and|so|okay|ok|ja|yes|jetzt|now|nun|dann|then)\s+)*(?:(?:kannst|"
    r"könntest)\s+du\s+(?=.*\b(?:lassen|einschalten|anschalten|starten|ausführen|abspielen|"
    r"anhalten|stoppen|ausschalten)$)|(?:can|could)\s+you\s+)?"
)
ON = (
    re.compile(
        rf"{_BEFORE}(?:(?:lasse?|lasst|let|make)\s+{_IT}(?:\s+{_AGAIN})?\s+{_RUN}|"
        rf"{_IT}(?:\s+{_AGAIN})?\s+(?:laufen|arbeiten)\s+lassen|lasse?\s+laufen|"
        rf"(?:{_AGAIN}\s+)?laufen\s+lassen)$"
    ),
    re.compile(
        rf"{_BEFORE}(?:(?:schalte?|stelle?|mache?)\s+{_IT}(?:\s+{_AGAIN})?\s+(?:ein|an)|"
        rf"(?:starte?|start|run)\s+{_IT}(?:\s+(?:up|{_AGAIN}))?|(?:turn|"
        rf"switch)\s+{_IT}\s+(?:back\s+)?on|(?:turn|switch)\s+on\s+{_IT}|{_IT}\s+(?:einschalten|"
        rf"anschalten|starten|ausführen|abspielen)|führe?\s+{_IT}\s+aus|(?:zeige?|"
        rf"show)\s+(?:mir\s+|me\s+)?(?:wie|how)\s+{_IT}\s+(?:sich\s+)?(?:dreht|bewegt|läuft|runs|"
        rf"moves|spins|turns)|"
        rf"(?:setze?|set)\s+{_IT}\s+in\s+(?:bewegung|gang|motion)|"
        rf"{_IT}\s+soll\s+(?:sich\s+)?{_RUN})$"
    ),
)
NAME_ON = tuple(
    (re.compile(rf"{_BEFORE}{m}$"), what)
    for m, what in (
        (
            rf"(?:lasse?|let|make)\s+{_NAME.format(n='n')}(?:\s+{_AGAIN})?\s+(?:fliessen|fließen|"
            rf"strömen|flow)",
            "fliesst",
        ),
        (rf"(?:lasse?|let|make)\s+{_NAME.format(n='n')}(?:\s+{_AGAIN})?\s+{_TURN}", "dreht"),
        (
            rf"(?:schalte?|mache?|stelle?)\s+{_NAME.format(n='n')}(?:\s+{_AGAIN})?\s+(?:ein|an)",
            "dreht",
        ),
        (rf"(?:turn|switch)\s+on\s+{_NAME.format(n='n')}", "dreht"),
        (rf"(?:turn|switch)\s+{_NAME.format(n='n')}\s+on", "dreht"),
        (rf"(?:starte?|drehe?|rotiere?|spin|rotate|turn|run)\s+{_NAME.format(n='n')}", "dreht"),
        (rf"{_NAME.format(n='n')}\s+soll\s+(?:sich\s+)?{_TURN}", "dreht"),
        (rf"{_NAME.format(n='n')}\s+(?:fliessen|fließen|strömen)\s+lassen", "fliesst"),
        (rf"{_NAME.format(n='n')}\s+{_TURN}\s+lassen", "dreht"),
    )
)
OFF = re.compile(
    rf"{_BEFORE}(?:halte?\s+{_IT}\s+(?:wieder\s+)?an|(?:{_IT}\s+)?(?:anhalten|stoppen)|"
    rf"{_IT}\s+ausschalten|(?:schalte?|stelle?|mache?)\s+{_IT}\s+(?:wieder\s+)?(?:aus|ab)|(?:halt|"
    rf"pause|freeze)\s+{_IT}|(?:turn|switch)\s+{_IT}\s+off|(?:turn|switch)\s+off\s+{_IT}|"
    rf"stopp?e?\s+{_IT}|lasse?\s+{_IT}\s+(?:wieder\s+)?(?:stehen|anhalten|ruhen)|"
    rf"(?:make|let)\s+{_IT}\s+(?:stop|stand\s+still)|"
    rf"{_IT}\s+soll\s+(?:wieder\s+)?(?:stehen(?:\s*bleiben)?|anhalten|aufhören)|(?:nicht\s+mehr|"
    rf"hör\s+auf\s+zu)\s+drehen|bleib\s+stehen|pause|pausiere?|freeze|hold\s+(?:it|still))$"
)
NAME_OFF = tuple(
    re.compile(rf"{_BEFORE}{m}$")
    for m in (
        rf"halte?\s+{_NAME.format(n='n')}\s+(?:wieder\s+)?an",
        rf"stopp?e?\s+{_NAME.format(n='n')}",
        rf"(?:schalte?|stelle?|mache?)\s+{_NAME.format(n='n')}\s+(?:wieder\s+)?(?:aus|ab)",
        rf"(?:turn|switch)\s+off\s+{_NAME.format(n='n')}",
        rf"(?:turn|switch)\s+{_NAME.format(n='n')}\s+off",
        rf"{_NAME.format(n='n')}\s+anhalten",
        rf"lass\s+{_NAME.format(n='n')}\s+(?:stehen|anhalten)",
    )
)
# two more places in the same pattern
_SPEED_B, _SPEED_C = (
    _SPEED.replace("<viel>", f"<viel_{x}>").replace("<t>", f"<t_{x}>") for x in "bc"
)
_A_BIT = (
    r"(?:(?:noch|etwas|ein\s+bisschen|bisschen|ein\s+wenig|wieder|a\s+bit|a\s+little|even)\s+)*"
)
FASTER = tuple(
    re.compile(rf"{_BEFORE}{m}$")
    for m in (
        rf"(?:(?:(?:mache?|make|go)\s+)?{_A_BIT}{_SPEED}|(?:geht|kann|"
        rf"läuft)\s+{_IT}\s+(?:auch\s+)?{_A_BIT}{_SPEED_B}(?:\s+(?:laufen|gehen|drehen))?|"
        rf"(?:kannst|könntest)\s+du\s+{_IT}\s+{_A_BIT}{_SPEED_C}\s+(?:machen|drehen|"
        rf"laufen\s+lassen))",
        rf"(?:lasse?|let|make)\s+(?:{_IT}|{_NAME.format(n='n')})\s+(?:sich\s+)"
        rf"?{_A_BIT}{_SPEED}\s+{_TURN}",
        rf"(?:lasse?|let|make)\s+(?:{_IT}|{_NAME.format(n='n')})\s+(?:run|spin|turn|move|go|"
        rf"rotate)\s+{_A_BIT}{_SPEED}",
        rf"(?:mache?|make|run|spin|turn|drehe?|rotate)\s+{_IT}\s+{_A_BIT}{_SPEED}",
        rf"(?:lauf|laufe|run|{_RUN})\s+{_A_BIT}{_SPEED}",
        rf"{_IT}\s+soll\s+(?:sich\s+)?{_A_BIT}{_SPEED}\s+{_TURN}",
    )
)
TOO = re.compile(
    rf"^(?:{_IT}\s+(?:läuft|dreht\s+sich|ist|geht|runs|turns|spins|is)\s+)?(?:(?P<viel>viel\s+|"
    rf"much\s+|way\s+)?(?:zu|too)|nicht\s+so|not\s+so)\s+(?P<s>schnell|langsam|fast|slow)$"
)


def sentence_about(sentence: str) -> tuple[str, str, str] | None:
    """(what, name, how) from the spoken sentence: ("an", "turbine", "dreht"), ("aus", "", ""),
    ("tempo", "", "viel schneller"), ("bloss", "", "schneller") for a "Schneller!" that can also
    mean something else. None: it is not about this. Whether it counts is decided by what is on
    the board (command_for).
    """
    from ..language.understanding import FILLER_WORDS, norm

    text = norm(sentence)
    if len(text.split()) > 12:
        return None
    without_fillers = " ".join(FILLER_WORDS.sub(" ", text).split())
    # "Halt es an": otherwise "halt" is a filler word
    return _interpret(without_fillers) or _interpret(
        re.sub(r"\b(?:bitte|please|jetzt|mal)\s+|\s+(?:bitte|please|jetzt|mal)$", "", text)
    )


def _interpret(text: str) -> tuple[str, str, str] | None:
    for n, pattern in enumerate(FASTER):
        if match := pattern.match(text):
            groups = {
                key[0]: value for key, value in match.groupdict().items() if value and key != "n"
            }
            word = groups["t"]
            how = (
                "normal"
                if "normal" in word
                else ("viel " if "v" in groups else "")
                + (
                    "schneller"
                    if word in ("schneller", "faster", "more quickly") or word.startswith("speed")
                    else "langsamer"
                )
            )
            return "tempo" if n else "bloss", (match.groupdict().get("n") or "").strip(), how
    if match := TOO.match(text):
        return (
            "bloss",
            "",
            ("viel " if match["viel"] else "")
            + ("langsamer" if match["s"] in ("schnell", "fast") else "schneller"),
        )
    if OFF.match(text):
        return "aus", "", ""
    if any(pattern.match(text) for pattern in ON):
        return "an", "", ""
    for pattern in NAME_OFF:
        if match := pattern.match(text):
            return "aus", match["n"].strip(), ""
    for pattern, what in NAME_ON:
        if match := pattern.match(text):
            return "an", match["n"].strip(), what
    return None


_MOVES = re.compile(
    r"\b(?:lauf\w*|läuft|laufen|dreh\w*|rotier\w*|beweg\w*|ausführen|abspielen|anhalten|"
    r"einschalten|anschalten|flie(?:ss|ß)\w*|run|runs|running|spin\w*|turn\w*|rotat\w*|mov\w*|"
    r"flow\w*)\b"
)
_POINTS_AT_IT = re.compile(
    r"\b(?:es|das|sie|ihn|sich|it|this|that)\b(?!\s+(?:licht|musik|video|light|music))"
)


def is_about(sentence: str, shapes: list[dict]) -> bool:
    """Is it about the model on the board moving?

    Then it stays there, even if the sentence goes to Claude ("Kannst du sie bitte ausführen?").
    """
    models = [shape for shape in shapes if shape.get("form") == "modell"]
    if not models or len(sentence.split()) > 12:
        return False
    from ..language.understanding import norm
    from .saved_models import find_name, part_names

    text = norm(sentence)
    if meant := sentence_about(sentence):
        return not meant[1] or any(
            find_name(meant[1], [shape.get("text", ""), *part_names(shape["teile"])])
            for shape in models
        )
    return bool(_MOVES.search(text) and _POINTS_AT_IT.search(text))


def is_running(shape: dict, since: float = 0.0) -> bool:
    """Is the model (still) running right now?"""
    motion: Any = shape.get("lauf")
    return (
        bool(motion)
        and motion.get("an") is not False
        and time.monotonic() < motion.get("bis", since + RUN_S + 6)
    )


TURN_S = 6.5  # for this long it turns once round after "Dreh es" (RUNDE_MS in modell.js)


def _is_turning(tools: Any, shape: dict) -> bool:
    """Is it still turning from "Dreh es"?

    The stage does not report it, and if they said it twice, it is two turns: rather yes for a
    little too long.
    """
    return bool(time.monotonic() - tools.turned_at < 2 * TURN_S / shape.get("tempo", 1.0) + 1)


def is_moving(tools: Any) -> bool:
    """Is a model on the board running or turning right now? Waits for no lock."""
    return any(
        shape.get("form") == "modell" and (is_running(shape, since) or _is_turning(tools, shape))
        for since, _, shape in list(tools.drawings)
    )


def command_for(morph: Any, command: Any, text: str) -> Any:
    """Entry point in the main program: if the sentence means the model on the board, it becomes the
    fixed command ("raum", ("laufe", ...)), otherwise the command stays as it is.
    """
    from ..language.understanding import without_wake_word

    if command.kind not in ("frei", "raum"):
        return command
    if (
        meant := sentence_about(without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text)
    ) is None or (tools := getattr(morph, "tools", None)) is None:
        return command
    with tools.exclusive_board():
        if (i := tools._model()) is None:
            return command
        since, _, shape = tools.drawings[i]
    what, name, how = meant
    turns, last_change = is_running(shape, since), (shape.get("lauf") or {}).get("ab", since)
    # "Dreh es" turns the whole thing; if the parts are running, a speed is about them
    if (command.kind == "raum" or what == "bloss") and not (
        turns and what in ("tempo", "bloss") and tools.turned_at < last_change
    ):
        return command
    # "Schneller!" is about the task Claude is working on right now
    if what == "bloss" and morph.is_busy() and time.monotonic() - last_change > 20:
        return command
    if (
        what == "aus"
        and not turns
        and not (_is_turning(tools, shape) and not name)
        or (order := decide(shape, "tempo" if what == "bloss" else what, name, how, turns)) is None
    ):
        return command
    return type(command)("raum", text, ("laufe", order))


def remember(old: dict | None, new: dict) -> dict:
    """What stays with the shape after the stage has got the task anew."""
    if new.get("an"):
        return {
            **{key: value for key, value in new.items() if key != "weiter"},
            "ab": time.monotonic(),
            "bis": time.monotonic() + RUN_S,
        }
    # if only one part was stopped, the rest goes on running
    return {**(old or {}), "an": bool(new.get("nur"))}


def stop(tools: Any) -> None:
    """Emergency stop: the model stands still too, whether it was running or turning after "Dreh
    es". Waits for no lock.
    """
    was_moving = is_moving(tools)
    for since, _, shape in list(tools.drawings):
        if shape.get("form") == "modell" and is_running(shape, since):
            shape["lauf"] = {**shape["lauf"], "an": False}
    tools.turned_at = -1e9
    if was_moving:
        tools.stage.send({"art": "raum", "aendern": {"lauf": {"an": False}}})


def decide(shape: dict, what: str, name: str, how: str, turns: bool) -> dict | None:
    """What the stage is to do, or None: nothing moves here, or there is nothing with that name."""
    from .saved_models import find_name, part_indexes, part_names

    old, parts = shape.get("lauf") or {}, shape["teile"]
    if what == "aus" and not name:
        return {"an": False}
    extra, numbers = (
        {
            int(number): way
            for number, way in old.get("dazu", {}).items()
            if int(number) < len(parts)
        },
        [],
    )
    if name:
        numbers = (
            part_indexes(meant, parts) if (meant := find_name(name, part_names(parts))) else []
        )
        if not numbers and not find_name(name, [shape.get("text", "")]) and how != "fliesst":
            return None
    plan = make_plan(parts, extra)
    # they want exactly this to turn, even if it would not occur to the program
    if numbers and not any(plan[i] for i in numbers):
        if what != "an":
            return None
        extra |= {i: how for i in numbers}
        plan = make_plan(parts, extra)
    # "Lass das Wasser fliessen": everything that flows
    if name and not numbers and how == "fliesst":
        numbers = [i for i, entry in enumerate(plan) if entry and "fliesst" in entry]
    groups = sorted({plan[i]["zug"] for i in numbers if plan[i]})
    if not any(plan) or numbers and not groups or name and not numbers and how == "fliesst":
        return None
    if what == "aus":
        return {"an": False, "nur": groups}
    speed = old.get("tempo", 1.0)
    if what == "tempo":
        speed = 1.0 if how == "normal" else min(max(speed * SPEEDS[how], 0.2), 4.0)
        groups = [] if turns else groups
    order: Any = run_order(parts, extra, groups, speed)
    return {
        **order,
        "an": True,
        **({"weiter": True} if what == "tempo" and turns else {}),
    }
