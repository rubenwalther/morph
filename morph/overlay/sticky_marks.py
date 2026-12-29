"""Marks that point at something belong to what they point at: to the window and, where Windows
tells, to the control underneath.

A mark (circle, frame, arrow, underline) must never point at something wrong. Better that it is
gone:
  the window moves                 it moves along
  covered                          it disappears and comes back as soon as the spot is free
  minimised or resized             with an element: likewise; without one: gone
  closed, another title            gone (another tab, another page)
  scrolled or paged                with an element: waits until it rests and goes along;
                                   without one: gone

For this a thread of its own looks at most ten times a second, and only while a mark can be seen. No
hooks: a hook in Python slows down the mouse in the whole system. That the mouse wheel was turned
follows from Windows reporting an input although the pointer rests and no key is pressed. Only THAT
something happened is counted, never which key, and nothing is kept.

The stage (web/marken.js) only shows what is decided here. Marks and the rules are pure logic,
WindowWorld is Windows.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Any

# they point at a spot; lines and freehand are drawings
POINTING_SHAPES = ("kreis", "rahmen", "pfeil", "unterstrich")
LOOK_EVERY_S = 0.1  # it looks at most this often
LOOK_CALMLY_S = 0.25  # when nothing has moved for a minute (drawings may stand for hours)
# this often it asks a resting element for its place: that costs more than asking for the window
ASK_ELEMENT_EVERY_S = 0.4
AT_REST_S = 0.25  # this long an element must rest after scrolling before the mark comes back
HIDDEN_AT_MOST_S = 30.0  # this long a covered mark waits, then it is gone
MAX_TRACES = 5  # at most this many earlier spots stay as a faint trace
AFTER_MOUSE_S = 1.5  # this long a shown spot still stays after the mouse has left it
SIMILAR_FROM = 0.35  # so far mark and element must overlap for the mark to mean the element


def box_of(shape: dict) -> tuple[int, int, int, int]:
    return (
        min(shape["x"], shape["x2"]),
        min(shape["y"], shape["y2"]),
        max(shape["x"], shape["x2"]),
        max(shape["y"], shape["y2"]),
    )


def target_points(shape: dict) -> list[tuple[int, int]]:
    """Where the thing lies that the mark means: for an arrow the tip, for an underline the line
    above it, otherwise the middle and four points around it.
    """
    left, top, right, bottom = box_of(shape)
    middle_x, middle_y = (left + right) // 2, (top + bottom) // 2
    if shape["form"] == "pfeil":
        return [(shape["x2"], shape["y2"])]
    if shape["form"] == "unterstrich":
        return [
            (middle_x, middle_y - 8),
            (left + (right - left) // 5, middle_y - 8),
            (right - (right - left) // 5, middle_y - 8),
        ]
    quarter_width, quarter_height = (right - left) // 4, (bottom - top) // 4
    return [
        (middle_x, middle_y),
        (middle_x - quarter_width, middle_y - quarter_height),
        (middle_x + quarter_width, middle_y - quarter_height),
        (middle_x - quarter_width, middle_y + quarter_height),
        (middle_x + quarter_width, middle_y + quarter_height),
    ]


def moved_along(shape: dict, old: tuple, new: tuple) -> dict:
    """The shape after a move from rectangle old to new: every edge stays with its edge."""

    def moved(value: int, old_start: int, old_end: int, new_start: int, new_end: int) -> int:
        return round(
            new_start + value - old_start
            if abs(value - old_start) <= abs(value - old_end)
            else new_end + value - old_end
        )

    return {
        **shape,
        "x": moved(shape["x"], old[0], old[2], new[0], new[2]),
        "x2": moved(shape["x2"], old[0], old[2], new[0], new[2]),
        "y": moved(shape["y"], old[1], old[3], new[1], new[3]),
        "y2": moved(shape["y2"], old[1], old[3], new[1], new[3]),
    }


def overlap(first: tuple, second: tuple) -> float:
    """How much two rectangles overlap: intersection by union."""
    shared = max(min(first[2], second[2]) - max(first[0], second[0]), 0) * max(
        min(first[3], second[3]) - max(first[1], second[1]), 0
    )
    union = (
        (first[2] - first[0]) * (first[3] - first[1])
        + (second[2] - second[0]) * (second[3] - second[1])
        - shared
    )
    return shared / union if union > 0 else 0.0


def _size_of(rect: tuple) -> tuple[int, int]:
    return rect[2] - rect[0], rect[3] - rect[1]


def _largest_difference(first: tuple, second: tuple) -> int:
    return max(abs(a - b) for a, b in zip(first, second, strict=False))


def steady_title(title: str) -> str:
    """The title without what changes in it by itself: "(3) Gmail" becomes "(4) Gmail", "*notiz.txt"
    means not saved.
    """
    return re.sub(r"^[\s*●•]*(?:\(\d+\+?\)\s*)?|[\s*●•]+$", "", title or "").casefold()


@dataclass(frozen=True)
class WindowState:
    """A window at this moment (real pixels).

    minimized: also when it is on another virtual desktop.
    """

    frame: tuple[int, int, int, int]
    title: str = ""
    minimized: bool = False


@dataclass(frozen=True)
class MarkedElement:
    """A control. certain: it is itself the target (overlaps with the mark, or is a button or
    field). Otherwise it only carries the spot, for example a paragraph in which a word is
    underlined.
    """

    control: Any
    rect: tuple[int, int, int, int]
    name: str = ""
    certain: bool = True


@dataclass
class Mark:
    id: str
    shape: dict
    until: float
    stays: bool = False
    in_lesson: bool = False
    guided: bool = False  # in guided mode: clicks and keys of the user are wanted there
    faint: bool = False
    hwnd: int | None = None
    frame: Any = None  # of the window: (left, top, right, bottom), None without one
    title: str = ""
    element: Any = None  # a MarkedElement, None if there is none to hold on to
    # never looked at yet: the thread of its own searches the element (COM pointers only count in
    # their own thread)
    unseen: bool = True
    hidden_because: str = ""  # why it cannot be seen right now
    hidden_since: float = 0.0
    covered: int = 0
    ask_from: float = 0.0
    at_rest_from: float = 0.0
    moved_at: float = -1e9
    scrolled_at: float = 0.0
    to_check: bool = False
    # Does Morph show a spot with it that it is talking about (pointing.py)? Then every click of the
    # user takes it away, and as long as the user's mouse is on it, it stays
    points_out: bool = False
    # where the enlarged image for it lies, measured from x and y of the shape
    enlarged: tuple | None = None
    enlarged_until: float = float("inf")
    near: bool = False  # are image and figure still next to it?
    # where the mouse was when it appeared: only once it has moved does the user mean something by
    # it
    mouse: tuple | None = None


@dataclass
class InputCounts:
    """What the user has done since the start, only as a number.

    The places are the last ones, nothing else is kept.
    """

    clicks: int = 0
    clicked_at: tuple[int, int] = (0, 0)
    keys: int = 0  # any key except Shift, Ctrl, Alt
    finishing: int = 0  # Enter or Tab: the input is probably finished
    paging: int = 0  # Page up and down, arrows, space, Enter ...: the content may have moved
    wheel: int = 0
    wheel_at: tuple[int, int] = (0, 0)


class Marks:
    """All marks: put, let glide, follow the window, take away.

    world None (Linux, tests): they do not stick.
    """

    def __init__(
        self,
        send: Callable[[dict], object],
        world: Any = None,
        log: Any = None,
        clock: Callable[[], float] = time.monotonic,
        threaded: bool = True,
    ) -> None:
        self.send, self.world, self.log, self.clock = send, world, log, clock
        # screens.py: here now lies the middle of a mark whose window has moved, perhaps to the
        # other screen
        self.on_move = lambda x, y: None
        self._marks: dict[str, Mark] = {}
        self._number = 0
        self._lock = threading.RLock()
        self._something_there = threading.Event()
        self._threaded = threaded and world is not None
        self._thread: threading.Thread | None = None
        self._counted = InputCounts()
        # when something last happened: after a while a calmer pace is enough
        self._changed_at = 0.0

    # -- putting them -----------------------------------------------------------------------------
    def put(
        self,
        shapes: list[dict],
        duration_s: float,
        stays: bool = False,
        in_lesson: bool = False,
        trace: bool = False,
        guided: bool = False,
    ) -> list[str]:
        """Show exactly these spots (real pixels).

        What stands already and is not meant to stay glides there; what is left over fades. trace:
        the spots so far stay faintly. Returns the ids in the order of the shapes.
        """
        now = self.clock()
        with self._lock:
            self._expire(now)
            earlier = (
                []
                if stays
                else [mark for mark in self._marks.values() if not mark.stays and not mark.faint]
            )
            sources = earlier[-len(shapes) :] if shapes else []
            fresh = []
            for i, shape in enumerate(shapes):
                self._number += 1
                mark = Mark(
                    f"m{self._number}", dict(shape), now + duration_s, stays, in_lesson, guided
                )
                fresh.append((mark, sources[i].id if i < len(sources) else ""))
            faint = [mark.id for mark in earlier] if trace else []
            gone = [] if trace else [mark.id for mark in earlier if mark not in sources]
            for mark in earlier:
                if trace:
                    mark.faint = True
                else:
                    del self._marks[mark.id]
            traces = [mark.id for mark in self._marks.values() if mark.faint]
            too_many = [
                mark_id
                for mark_id in traces[:-MAX_TRACES]
                if mark_id not in {source for _, source in fresh}
            ]
            for mark_id in too_many:
                del self._marks[mark_id]
            for mark, _ in fresh:
                self._attach(mark)
                self._marks[mark.id] = mark
            self.send(
                {
                    "art": "marken",
                    "setze": [
                        {**mark.shape, "id": mark.id, **({"aus": origin} if origin else {})}
                        for mark, origin in fresh
                    ],
                    "leise": faint,
                    "weg": gone + too_many,
                    "dauer_ms": int(duration_s * 1000),
                }
            )
        self._wake()
        return [mark.id for mark, _ in fresh]

    def _attach(self, mark: Mark) -> None:
        """Which window lies underneath? The one under most of the mark's points."""
        if self.world is None:
            return
        try:
            hits = [
                handle
                for handle in (self.world.window_at(*point) for point in target_points(mark.shape))
                if handle
            ]
            mark.hwnd = max(set(hits), key=hits.count) if hits else None
            state = self.world.state_of(mark.hwnd) if mark.hwnd else None
        except Exception as error:  # only for sticking: a mark without a hold is better than none
            self._report("marke_anheften", error)
            state = None
        if state is None:
            mark.hwnd = None
        else:
            mark.frame, mark.title = state.frame, steady_title(state.title)

    # -- showing a spot (pointing.py)
    # ---------------------------------------------------------------
    def point_out(self, ids: Iterable[str]) -> None:
        with self._lock:
            for mark in (self._marks[i] for i in ids if i in self._marks):
                mark.points_out, mark.near, mark.mouse = True, True, self._pointer()
                if (picture := mark.shape.get("lupe")) is not None:
                    mark.enlarged = tuple(
                        value - mark.shape["xy"[i % 2]] for i, value in enumerate(picture["ort"])
                    )

    def still_shown(self) -> list[str]:
        """What is still there of a spot that Morph was talking about just now."""
        with self._lock:
            return [mark.id for mark in self._marks.values() if mark.points_out]

    def let_fade(self, ids: Iterable[str], enlarged_s: float, mark_s: float) -> None:
        """Morph has finished talking: the enlarged image stays this long, the mark on the page
        longer.
        """
        with self._lock:
            for mark in (self._marks[i] for i in ids if i in self._marks):
                mark.enlarged_until, mark.until = self.clock() + enlarged_s, self.clock() + mark_s

    def passing(self) -> list[str]:
        """What is still there of the last spots and neither belongs to an explanation nor is meant
        to stay.
        """
        with self._lock:
            return [
                mark.id for mark in self._marks.values() if not mark.stays and not mark.in_lesson
            ]

    def hold(self, ids: Iterable[str], seconds: float) -> None:
        """A spot that Morph was talking about stays at least this long (for the others the stage
        has its own clock). An enlarged image for it goes as planned.
        """
        with self._lock:
            for mark in (
                self._marks[i] for i in ids if i in self._marks and self._marks[i].points_out
            ):
                mark.until = max(mark.until, self.clock() + seconds)

    def under_mouse(self, ids: Iterable[str]) -> bool:
        """Has the user moved the mouse onto one of these spots or its image?"""
        with self._lock:
            return any(self._mouse_on(self._marks[i]) for i in ids if i in self._marks)

    def _pointer(self) -> tuple | None:
        ask = getattr(self.world, "pointer", None)
        return tuple(ask()) if ask is not None else None

    def _mouse_on(self, mark: Mark) -> bool:
        if mark.hidden_because or (pointer := self._pointer()) is None or pointer == mark.mouse:
            return False
        mark.mouse = None
        left, top, right, bottom = box_of(mark.shape)
        # for an underline the text is above it
        areas = [(left - 12, top - 28, right + 12, bottom + 12)] + (
            [tuple(value + mark.shape["xy"[i % 2]] for i, value in enumerate(mark.enlarged))]
            if mark.enlarged
            else []
        )
        return any(
            area_left <= pointer[0] <= area_right and area_top <= pointer[1] <= area_bottom
            for area_left, area_top, area_right, area_bottom in areas
        )

    def _linger(self, now: float) -> None:
        for mark in self._marks.values():
            # as long as Morph talks about it, it stays anyway
            if not mark.points_out or mark.enlarged_until == float("inf"):
                continue
            if self._mouse_on(mark):
                mark.until, mark.enlarged_until = (
                    max(mark.until, now + AFTER_MOUSE_S),
                    max(mark.enlarged_until, now + AFTER_MOUSE_S),
                )
            elif now >= mark.enlarged_until:
                self._drop_enlarged(mark)

    def _drop_enlarged(self, mark: Mark) -> None:
        if mark.near:  # also without an image: then the figure goes home again
            mark.near, mark.enlarged = False, None
            mark.shape.pop("lupe", None)
            self.send({"art": "lupe_weg", "id": mark.id})

    # -- taking away and looking ------------------------------------------------------------------
    def clear(self, only: str = "") -> None:
        """only "fluechtig": what is not meant to stay; "lektion": what belongs to the explanation;
        empty: all.
        """
        fits = {
            "": lambda mark: True,
            "fluechtig": lambda mark: not mark.stays and not mark.in_lesson,
            "lektion": lambda mark: mark.in_lesson,
        }[only]
        with self._lock:
            ids = [mark.id for mark in self._marks.values() if fits(mark)]
            for i in ids:
                del self._marks[i]
            if ids:
                self.send({"art": "marken_weg", "ids": ids})

    def emergency_clear(self) -> None:
        """Everything gone at once, also waves and traces.

        Always sends, even without a mark: the stage shall be empty for sure.
        """
        with self._lock:
            self._marks.clear()
            self.send({"art": "marken_weg", "sofort": True})

    def take_away(self, ids: Iterable[str]) -> None:
        with self._lock:
            # a spot over two lines has two strokes: it goes as a whole
            if any((mark := self._marks.get(i)) is not None and mark.points_out for i in ids):
                ids = [*ids, *(i for i, mark in self._marks.items() if mark.points_out)]
            gone = [i for i in ids if self._marks.pop(i, None)]
            if gone:
                self.send({"art": "marken_weg", "ids": gone})

    def forget_passing(self) -> None:
        """The stage clears them away itself (tick at the end of a guided tour): only do not follow
        them any more.
        """
        with self._lock:
            self._marks = {
                i: mark for i, mark in self._marks.items() if mark.stays or mark.in_lesson
            }

    def _expire(self, now: float) -> None:
        self._linger(now)
        for mark in [mark for mark in self._marks.values() if now >= mark.until]:
            del self._marks[mark.id]  # the stage has its own clock for that
            # but not for this one: how long it stays depends on the user's mouse
            if mark.points_out:
                self.send({"art": "marken_weg", "ids": [mark.id]})

    def shape(self, mark_id: str) -> dict | None:
        """Where the mark is now (real pixels); None if it no longer exists."""
        with self._lock:
            mark = self._marks.get(mark_id)
            return dict(mark.shape) if mark is not None and self.clock() < mark.until else None

    def visible(self, mark_id: str) -> bool:
        with self._lock:
            mark = self._marks.get(mark_id)
            return mark is not None and not mark.hidden_because

    # -- the thread of its own --------------------------------------------------------------------
    def _wake(self) -> None:
        if not self._threaded:
            return
        # what the user did before does not count for this mark
        if not self._something_there.is_set():
            self._counted = self.world.inputs()
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, daemon=True, name="marken")
            self._thread.start()
        self._changed_at = self.clock()
        self._something_there.set()

    def _run(self) -> None:
        while True:
            self._something_there.wait()  # without a mark it sleeps completely
            try:
                self.look()
            except Exception as error:
                self._report("marken_blick", error)
                time.sleep(1.0)
            with self._lock:
                if not self._marks:
                    self._something_there.clear()
            time.sleep(LOOK_EVERY_S if self.clock() - self._changed_at < 60 else LOOK_CALMLY_S)

    def _report(self, where: str, error: Exception) -> None:
        if self.log is not None:
            self.log.write("fehler", name=where, grund=repr(error)[:200])

    def look(self) -> None:
        """Look once. Windows is asked without the lock, so that a slow program never holds up the
        task.
        """
        now = self.clock()
        with self._lock:
            self._expire(now)
            open_marks = [mark for mark in self._marks.values() if mark.hwnd]
        if not open_marks or self.world is None:
            return
        counts, old = self.world.inputs(), self._counted
        self._counted = counts
        scrolled = {self.world.window_at(*counts.wheel_at)} if counts.wheel != old.wheel else set()
        paged = {self.world.front()} if counts.paging != old.paging else set()
        clicked = (
            {self.world.window_at(*counts.clicked_at)} if counts.clicks != old.clicks else set()
        )
        states = {
            handle: self.world.state_of(handle) for handle in {mark.hwnd for mark in open_marks}
        }
        for mark in open_marks:
            action = (
                "rad"
                if mark.hwnd in scrolled
                else ""
                if mark.guided
                else "tasten"
                if mark.hwnd in paged
                else "klick"
                if mark.hwnd in clicked
                else ""
            )
            if mark.points_out and action:  # the user clicks or scrolls: that counts at once
                with self._lock:
                    self._drop_enlarged(mark)
            before = dict(mark.shape)
            try:
                verdict = (
                    "weg"
                    if mark.points_out and action == "klick"
                    else self._verdict(mark, states[mark.hwnd], action, now)
                )
            except Exception as error:  # a program does not answer: in doubt the mark is gone
                self._report("marke_pruefen", error)
                verdict = "weg"
            self._apply(mark, verdict, before, now)

    def _verdict(self, mark: Mark, state: WindowState | None, action: str, now: float) -> str:
        """ "da", "weg" or a reason why it must not be seen right now.

        Writes the new place into mark.shape.
        """
        if state is None:
            return "weg"
        if mark.unseen:
            mark.unseen, mark.element = False, self.world.element_at(mark.hwnd, mark.shape)
            mark.ask_from = now + ASK_ELEMENT_EVERY_S
        if state.minimized:
            return "minimiert" if mark.element else "weg"
        # back again: the element can be somewhere else meanwhile
        if mark.hidden_because == "minimiert":
            mark.frame, mark.to_check, mark.ask_from = state.frame, True, 0.0
        same_size = all(
            abs((state.frame[i + 2] - state.frame[i]) - (mark.frame[i + 2] - mark.frame[i])) <= 2
            for i in (0, 1)
        )
        moved = max(abs(a - b) for a, b in zip(state.frame, mark.frame, strict=False)) > 0
        other_title = steady_title(state.title) != mark.title
        old, mark.frame, mark.title = mark.frame, state.frame, steady_title(state.title)
        if mark.element is None:
            if action or other_title or not same_size:
                return "weg"
            if moved:
                mark.shape = moved_along(mark.shape, old, state.frame)
        else:
            verdict = self._with_element(
                mark,
                old,
                state.frame,
                same_size,
                moved,
                other_title or bool(action),
                action == "rad",
                now,
            )
            if verdict != "da":
                return verdict
        return self._cover_verdict(mark)

    def _with_element(
        self,
        mark: Mark,
        old: tuple,
        new: tuple,
        same_size: bool,
        moved: bool,
        unsure: bool,
        by_wheel: bool,
        now: float,
    ) -> str:
        # the whole window moves: along at once, Windows reports the element a little later
        if moved and same_size:
            element = mark.element
            rect = tuple(
                value + shift
                for value, shift in zip(
                    element.rect, (new[0] - old[0], new[1] - old[1]) * 2, strict=False
                )
            )
            mark.shape, mark.element, mark.moved_at, mark.ask_from = (
                moved_along(mark.shape, element.rect, rect),
                MarkedElement(element.control, rect, element.name, element.certain),
                now,
                0.0,
            )
            return "da"
        mark.to_check = mark.to_check or unsure or not same_size
        mark.scrolled_at = mark.scrolled_at or (now if by_wheel else 0.0)
        if (
            unsure
            or not same_size
            or mark.scrolled_at
            or now >= mark.ask_from
            or now < mark.at_rest_from + AT_REST_S
        ):
            mark.ask_from = now + ASK_ELEMENT_EVERY_S
            rect = self.world.element_rect(mark.element)
            if rect is None:
                return "weg"
            if rect == ():
                mark.to_check = True
                return "ausser Sicht"
            if _largest_difference(rect, mark.element.rect) > 1 and now - mark.moved_at > 0.3:
                element = mark.element
                if (
                    not element.certain
                    and _largest_difference(_size_of(rect), _size_of(element.rect)) > 2
                ):
                    # the paragraph has been wrapped anew: nobody knows where the word is now
                    return "weg"
                mark.shape, mark.element, mark.at_rest_from, mark.to_check = (
                    moved_along(mark.shape, element.rect, rect),
                    MarkedElement(element.control, rect, element.name, element.certain),
                    now + AT_REST_S,
                    True,
                )
                mark.scrolled_at = 0.0
            # this long Windows may take until it reports the new place
            elif mark.scrolled_at and now - mark.scrolled_at > 0.3:
                if not mark.element.certain:
                    # scrolled, but the element stands still: then its content has moved
                    return "weg"
                mark.scrolled_at = 0.0
        if mark.scrolled_at and not mark.element.certain:
            return "rollt"
        if now < mark.at_rest_from:
            return "rollt"
        if mark.to_check:
            if not self.world.element_hit(mark.element, *target_points(mark.shape)[0]):
                return "nicht zu sehen"  # for example scrolled under a fixed header
            mark.to_check = False
        return "da"

    def _cover_verdict(self, mark: Mark) -> str:
        points = target_points(mark.shape)
        foreign = sum(self.world.window_at(*point) != mark.hwnd for point in points)
        mark.covered = mark.covered + 1 if 2 * foreign > len(points) else 0
        # only at the second look: a tooltip often just passes by
        return "verdeckt" if mark.covered >= 2 or (mark.covered and mark.hidden_because) else "da"

    def _apply(self, mark: Mark, verdict: str, before: dict, now: float) -> None:
        with self._lock:
            if self._marks.get(mark.id) is not mark:
                return  # glided away or wiped meanwhile
            if verdict not in ("da", "weg"):
                mark.hidden_since = mark.hidden_since if mark.hidden_because else now
                if now - mark.hidden_since > HIDDEN_AT_MOST_S:
                    verdict = "weg"
            if verdict == "weg":
                del self._marks[mark.id]
                self.send({"art": "marken_weg", "ids": [mark.id]})
                return
            if mark.shape != before:
                self._changed_at = now
                if not mark.faint:
                    left, top, right, bottom = box_of(mark.shape)
                    self.on_move((left + right) / 2, (top + bottom) / 2)
                self.send(
                    {
                        "art": "marke_lage",
                        "id": mark.id,
                        **{key: mark.shape[key] for key in ("x", "y", "x2", "y2")},
                        **({"fluechtig": True} if mark.faint else {}),
                    }
                )
            if bool(mark.hidden_because) != (verdict != "da"):
                self.send({"art": "marke_sicht", "id": mark.id, "an": verdict == "da"})
            mark.hidden_because = "" if verdict == "da" else verdict


# -- Windows --------------------------------------------------------------------------------------
# page up, page down, end, home, arrow up and down, space, Enter
PAGING_KEYS = (0x21, 0x22, 0x23, 0x24, 0x26, 0x28, 0x20, 0x0D)
FINISHING_KEYS = (0x0D, 0x09)
# Shift, Ctrl, Alt, Caps Lock, Windows, Num, Scroll
MODIFIER_KEYS = {0x10, 0x11, 0x12, 0x14, 0x5B, 0x5C, 0x90, 0x91, *range(0xA0, 0xA6)}
# their content scrolls, not they themselves
CONTENT_SCROLLS = {
    "document",
    "window",
    "pane",
    "list",
    "tree",
    "table",
    "datagrid",
    "tab",
    "scrollbar",
    "menubar",
    "toolbar",
}


@dataclass
class _InputLook:
    tick: int = -1
    place: tuple[int, int] = (0, 0)
    # what was pressed at the last look: Windows reports letting go as an input too
    held_keys: frozenset = frozenset()
    counts: InputCounts = field(default_factory=InputCounts)


class WindowWorld:
    """What marks and the guided mode need to know from Windows.

    w: morph.desktop.windows, uia: morph.desktop.uia. stop_key: its code, it is never asked
    for, because that would take the press away from the emergency stop loop (GetAsyncKeyState
    reports "pressed since" only once).
    """

    def __init__(self, w: Any, uia: Any, stop_key: int = 19) -> None:
        self.w, self.uia = w, uia
        self._look, self._lock = _InputLook(), threading.Lock()
        # the front window and its program: that is not asked anew twenty-five times a second
        self._program = (0, "")
        self._keys = [code for code in range(5, 255) if code != stop_key]

    # -- windows ----------------------------------------------------------------------------------
    def window_at(self, x: int, y: int) -> int | None:
        handle = self.w.user32.WindowFromPoint(self.w.POINT(int(x), int(y)))
        handle = self.w.root(handle) if handle else None
        return int(handle) if handle and self.uia.pid_of(handle) not in self.uia.OWN_PIDS else None

    def front(self) -> int:
        return int(self.w.user32.GetForegroundWindow() or 0)

    def pointer(self) -> tuple[int, int]:
        point = self.w.POINT()
        self.w.user32.GetCursorPos(self.w.ctypes.byref(point))
        return point.x, point.y

    def front_identity(self) -> tuple[int, str, str]:
        """(window, title, program) for "has something happened?"."""
        handle = self.front()
        if handle != self._program[0]:
            self._program = (handle, self.w.process_of(handle) if handle else "")
        return handle, self.w.title_of(handle) if handle else "", self._program[1]

    def state_of(self, hwnd: int) -> WindowState | None:
        w, user32 = self.w, self.w.user32
        if not user32.IsWindowVisible(hwnd):  # 0 for a closed window as well
            return None
        cloaked = w.ctypes.c_int(0)
        w.dwmapi.DwmGetWindowAttribute(hwnd, 14, w.ctypes.byref(cloaked), 4)
        area = w.visible_frame(hwnd)
        return WindowState(
            (area.left, area.top, area.right, area.bottom),
            w.title_of(hwnd),
            bool(user32.IsIconic(hwnd) or cloaked.value),
        )

    # -- elements (UI Automation), only in the thread of the marks --------------------------------
    def element_at(self, hwnd: int, shape: dict) -> MarkedElement | None:
        auto, control = self.uia._auto(), None
        try:
            control = auto.ControlFromPoint(*target_points(shape)[0])
            if control is None or control.ProcessId in self.uia.OWN_PIDS:
                return None
            state, box, first = self.state_of(hwnd), box_of(shape), None
            best: tuple[float, MarkedElement | None] = (0.0, None)
            # from the smallest outwards: the one that overlaps best with the mark
            for _ in range(8):
                area = control.BoundingRectangle
                rect, role = (
                    (area.left, area.top, area.right, area.bottom),
                    self.uia.type_of(control),
                )
                element = MarkedElement(control, rect, control.Name or "", True)
                share = overlap(box, rect)
                best = max(best, (share, element), key=lambda each: each[0])
                if (
                    first is None
                    and state
                    and role not in CONTENT_SCROLLS
                    and 4 * (area.right - area.left) * (area.bottom - area.top)
                    <= (state.frame[2] - state.frame[0]) * (state.frame[3] - state.frame[1])
                ):
                    first = MarkedElement(
                        control,
                        rect,
                        element.name,
                        f"{role.capitalize()}Control".casefold()
                        in {kind.casefold() for kind in self.uia.INTERESTING},
                    )
                parent = control.GetParentControl()
                if parent is None or role == "window":
                    break
                control = parent
            return (
                best[1]
                if best[0] >= SIMILAR_FROM and shape["form"] in ("kreis", "rahmen")
                else first
            )
        except Exception:  # COM error: then it only sticks to the window
            return None

    def element_rect(self, element: MarkedElement) -> tuple | None:
        """Rectangle, () if scrolled out of sight, None if the element no longer exists or has
        another name now.
        """
        try:
            if (element.control.Name or "") != element.name:
                return None
            area = element.control.BoundingRectangle
            if element.control.IsOffscreen or area.right <= area.left or area.bottom <= area.top:
                return ()
            return area.left, area.top, area.right, area.bottom
        except Exception:
            return None

    def element_hit(self, element: MarkedElement, x: int, y: int) -> bool:
        """Is the element or a part of it really at this spot?"""
        auto = self.uia._auto()
        try:
            control = auto.ControlFromPoint(int(x), int(y))
            for _ in range(8):
                if control is None:
                    return False
                if auto.ControlsAreSame(control, element.control):
                    return True
                control = control.GetParentControl()
        except Exception:
            pass
        return False

    # -- inputs, only counted ---------------------------------------------------------------------
    def _last_input(self) -> int:
        ctypes = self.w.ctypes

        class LASTINPUTINFO(ctypes.Structure):  # type: ignore[name-defined, misc]
            _fields_ = [("cbSize", self.w.DWORD), ("dwTime", self.w.DWORD)]

        info = LASTINPUTINFO(ctypes.sizeof(LASTINPUTINFO), 0)
        self.w.user32.GetLastInputInfo(ctypes.byref(info))
        return info.dwTime

    def inputs(self) -> InputCounts:
        """For the marks and the guided mode together, from two threads: Windows reports every press
        only to the first one who asks.
        """
        ask = self.w.user32.GetAsyncKeyState
        with self._lock:
            look, old = self._look, self._look.counts
            tick = self._last_input()
            if tick == look.tick:
                return old
            point = self.w.POINT()
            self.w.user32.GetCursorPos(self.w.ctypes.byref(point))
            place, counts = (point.x, point.y), InputCounts(**vars(old))
            pressed = {code: how for code in (1, 2, 4, *self._keys) if (how := ask(code)) & 0x8001}
            newly = {code for code, how in pressed.items() if how & 1 or code not in look.held_keys}
            first_time, were_down = look.tick == -1, look.held_keys
            look.tick, look.held_keys = (
                tick,
                frozenset(code for code, how in pressed.items() if how & 0x8000),
            )
            if not first_time:
                if newly & {1, 2, 4}:
                    counts.clicks, counts.clicked_at = counts.clicks + 1, place
                newly -= MODIFIER_KEYS | {1, 2, 4}
                counts.keys += bool(newly)
                counts.paging += bool(newly & set(PAGING_KEYS))
                counts.finishing += bool(newly & set(FINISHING_KEYS))
                if place == look.place and not pressed and not were_down:
                    # input without pointer movement and without a key: the wheel (or two fingers on
                    # the touchpad)
                    counts.wheel, counts.wheel_at = counts.wheel + 1, place
            look.place, look.counts = place, counts
            return counts
