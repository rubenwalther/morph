"""Find a spot in the front window, scroll there and put everything back afterwards (pointing.py).

Without mouse and keys: Windows searches the text (TextPattern, like uia_text.py) and scrolls it
into view (ScrollPattern, ScrollIntoView). If the program only knows single text items, ScrollItem
scrolls them into view. To be expected:
- Chrome, Edge, Brave, Firefox and programs made of web parts: works, also in areas that scroll on
  their own. A PDF in the browser: as soon as it names its text.
- Word, Outlook, Notepad: works. Google Docs, games and images: nothing, the text is painted there
  (then only the mouse wheel remains, pointing.py).

It remembers for every area how far it was scrolled, and only puts back what is still as it left it:
if somebody has scrolled differently meanwhile, that stays.

A view belongs entirely to its thread (pointing.WindowsThread): what Windows gives only counts
there. Here things are only read and scrolled, never clicked, selected or typed.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Callable
from typing import Any

from ..overlay.pointing import Found, find_text, hull, intersection, is_inside, lines_from
from . import uia, uia_text
from . import windows as w
from .uia_text import END, MAX, START

SCROLL_PATTERN, SCROLL_ITEM_PATTERN = 10004, 10017  # UIA_ScrollPatternId, UIA_ScrollItemPatternId
NO_SCROLL = -1.0  # UIA_ScrollPatternNoScroll: this direction stays
# this long the page glides at least and at most, and so often it is moved on meanwhile: one should
# see whether it goes up or down
GLIDE_S, GLIDE_MAX_S, STEP_S = 0.25, 1.5, 0.012
# TextUnit_Paragraph; where there is no scroll bar, it goes in so many stages
PARAGRAPH, STAGES = 4, 14
SETTLE_S = 0.6  # this long it may take until Windows names the new position
SAME_PERCENT = 0.3  # percent: so far an area may be off and still counts as where it was left


class Scroller:
    """An area that can be scrolled up and down."""

    def __init__(self, control: Any, pattern: Any) -> None:
        self.control, self.pattern = control, pattern
        self.start = self.wanted = self.position()

    def position(self) -> float:
        return float(self.pattern.CurrentVerticalScrollPercent)

    def box(self) -> tuple[int, int, int, int]:
        rect = self.control.BoundingRectangle
        return rect.left, rect.top, rect.right, rect.bottom

    def _hidden_part(self) -> tuple[float, float]:
        """(so high is the visible part, so much is scrolled away), in pixels."""
        visible = float(self.pattern.CurrentVerticalViewSize)
        _, top, _, bottom = self.box()
        return float(bottom - top), (bottom - top) * (
            100.0 / visible - 1.0
        ) if 0 < visible < 100 else 0.0

    def percent_for(self, pixel: float) -> float:
        """So many percent move the content up by so many pixels."""
        hidden = self._hidden_part()[1]
        return pixel / hidden * 100.0 if hidden > 0 else 0.0

    def roughly_at(self, share: float) -> float:
        """Roughly where something is that comes after this share of the whole text (0 to 1), in
        percent.
        """
        visible, hidden = self._hidden_part()
        return (share * (visible + hidden) - 0.38 * visible) / hidden * 100.0 if hidden > 0 else 0.0

    def glide_to(self, target: float, go_on: Callable[[], bool] = lambda: True) -> None:
        """Glide there: the further, the longer, with a gentle start and a gentle end."""
        start, target = self.position(), min(max(target, 0.0), 100.0)
        visible, hidden = self._hidden_part()
        duration = min(
            GLIDE_S + 0.3 * (abs(target - start) / 100 * hidden / max(visible, 1.0)) ** 0.5,
            GLIDE_MAX_S,
        )
        # On Windows with Python 3.12, monotonic() advances only every 16 ms, too coarse for
        # gliding.
        started, progress = time.perf_counter(), 0.0
        while progress < 1.0 and go_on():
            progress = min((time.perf_counter() - started) / duration, 1.0) if duration > 0 else 1.0
            self.pattern.SetScrollPercent(
                NO_SCROLL,
                start
                + (target - start)
                * (4 * progress**3 if progress < 0.5 else 1 - (2 - 2 * progress) ** 3 / 2),
            )
            time.sleep(STEP_S)
        self.wanted = self.position()

    def is_untouched(self) -> bool:
        return abs(self.position() - self.wanted) <= SAME_PERCENT


class ScrollView:
    """The front window while Morph is pointing in it."""

    def __init__(self) -> None:
        self.hwnd = w.user32.GetForegroundWindow()
        self.auto = uia._auto()
        self.root: Any = (
            None
            if self.hwnd in uia.OWN_HWNDS or uia.pid_of(self.hwnd) in uia.APP_PIDS | uia.OWN_PIDS
            else self.auto.ControlFromHandle(self.hwnd)
        )
        self.scrollers: dict[tuple, Scroller] = {}
        dpi = getattr(w.user32, "GetDpiForWindow", None)
        # how large Windows draws everything there
        self.scale = ((dpi(self.hwnd) if dpi is not None else 0) or 96) / 96
        self.reason = ""  # for the log: why nothing could be shown
        # (control, pattern, whole range, text), the largest document first
        self._texts: list[tuple] | None = None
        # without a scroll bar: (pattern, what was at the top, what is at the top since it scrolled,
        # how many paragraphs lie in between)
        self._anchor: tuple | None = None

    def address(self) -> str:
        """What is in the address bar: on a blocked page nothing is shown."""
        return (
            ""
            if self.root is None
            else uia_text.address_bar(self.auto, self.root, time.monotonic() + 1.5)
        )

    # -- finding ----------------------------------------------------------------------------------
    def show(
        self,
        wording: str,
        before_scroll: Callable[[], object] = lambda: None,
        go_on: Callable[[], bool] = lambda: True,
    ) -> Found | None:
        """The spot, if it exists and can be seen afterwards, in real pixels.

        before_scroll: called right before it scrolls. go_on: False means stop at once.
        """
        if self.root is None:
            self.reason = "eigenes Fenster"
            return None
        self.reason = (
            "nicht im Text"
            if any(text.strip() for *_, text in self._documents())
            else "Windows nennt keinen Text"
        )
        for _, pattern, whole, text in self._documents():
            if not (spots := find_text(text, wording)):
                continue
            start, end = self._nearest(pattern, whole, spots)
            if (piece := self._range(whole, text[:start], text[start:end])) is None:
                self.reason = "gefunden, aber Windows gibt die Stelle nicht her"
                continue
            if (
                found := self._go_to(pattern, piece, before_scroll, go_on, whole, text, start)
            ) is not None:
                return found
            self.reason = "gefunden, aber nicht zu sehen"
        return self._single_items(wording, before_scroll, go_on)

    def _documents(self) -> list[tuple]:
        if self._texts is None:
            self._texts = []
            for control in uia_text.candidates(self.auto, self.root):
                try:
                    if pattern := control.GetPattern(uia_text.TEXT_PATTERN):
                        pattern = getattr(pattern, "pattern", pattern)
                        whole = pattern.DocumentRange
                        self._texts.append(
                            (
                                control,
                                pattern,
                                whole,
                                uia_text.plain_breaks(whole.GetText(MAX) or ""),
                            )
                        )
                except Exception:  # COM: this element does not answer
                    continue
        return self._texts

    @staticmethod
    def _nearest(pattern: Any, whole: Any, spots: list[tuple[int, int]]) -> tuple[int, int]:
        """If the wording is there several times: the spot nearest to what the user sees now."""
        if len(spots) < 2:
            return spots[0]
        try:
            visible = pattern.GetVisibleRanges()
            seen_from, seen_to = (
                uia_text.characters_before(whole, visible.GetElement(0), START),
                uia_text.characters_before(whole, visible.GetElement(visible.Length - 1), END),
            )
        except Exception:  # only which one first
            return spots[0]
        return min(spots, key=lambda spot: max(seen_from - spot[0], spot[1] - seen_to, 0))

    @staticmethod
    def _range(whole: Any, before: str, old: str) -> Any:
        """This piece of text as Windows has it. If the whole cannot be taken, its first line."""
        for find in (uia_text.find_by_search, uia_text.find_by_counting):
            try:
                piece = find(whole, before, old)
                if piece is not None and uia_text.squeezed(
                    piece.GetText(MAX) or ""
                ) == uia_text.squeezed(old):
                    return piece
            except Exception:  # this program cannot do it: the other way
                continue
        first_line = next(line for line in old.split("\n") if line.strip())
        try:
            return uia_text.nth_match(
                whole,
                first_line,
                (before + old).count(first_line, 0, len(before) + old.index(first_line)),
            )
        except Exception:
            return None

    @staticmethod
    def _boxes(piece: Any) -> list[tuple]:
        """Where this piece of text is right now, in real pixels."""
        numbers = [round(value) for value in (piece.GetBoundingRectangles() or ())]
        return [
            (left, top, left + width, top + height)
            for left, top, width, height in zip(*[iter(numbers)] * 4, strict=False)
            if width > 0 and height > 0
        ]

    # -- for the reading bar (reading_bar.py): nothing scrolls here --------------------------------
    def texts(self) -> list[str]:
        """What Windows names as text in the front window, the largest document first.

        Nothing in Morph's own window.
        """
        return [] if self.root is None else [text for *_, text in self._documents()]

    def nearest(self, number: int, spots: list[tuple[int, int]]) -> tuple[int, int]:
        """Of several spots in this text the one nearest to what the user sees right now."""
        _, pattern, whole, _ = self._documents()[number]
        return self._nearest(pattern, whole, spots)

    def visible_part(self, number: int, start: int, end: int) -> Found | None:
        """What of this piece of the text can be seen right now?"""
        _, _, whole, text = self._documents()[number]
        if (piece := self._range(whole, text[:start], text[start:end])) is None or not (
            boxes := self._boxes(piece)
        ):
            return None
        visible = self._visible_area(
            self._scrollers_around(
                self.auto.Control.CreateControlFromElement(piece.GetEnclosingElement())
            )
        )
        lines = lines_from(
            part
            for box in boxes
            if is_inside(box, visible) and (part := intersection(box, visible)) is not None
        )
        return (
            Found(
                hull(lines),
                min(box[3] - box[1] for box in boxes),
                visible,
                False,
                lines,
                self.scale,
            )
            if lines
            else None
        )

    # -- going there ------------------------------------------------------------------------------
    def _scrollers_around(self, control: Any) -> list[Scroller]:
        """What scrolls around it, the innermost first.

        Every area is remembered the first time, before anything in it is changed.
        """
        out, element = [], control
        for _ in range(80):
            if element is None:
                break
            try:
                if (pattern := element.GetPattern(SCROLL_PATTERN)) and (
                    pattern := getattr(pattern, "pattern", pattern)
                ).CurrentVerticallyScrollable:
                    runtime_id = tuple(element.GetRuntimeId())
                    out.append(
                        self.scrollers.get(runtime_id)
                        or self.scrollers.setdefault(runtime_id, Scroller(element, pattern))
                    )
            except Exception:  # nothing that it knows scrolls here
                pass
            if uia.type_of(element) == "window":
                break
            element = element.GetParentControl()
        return out

    def _visible_area(self, scrollers: list[Scroller]) -> tuple[int, int, int, int]:
        """Where content can be seen: the window, and in it every area that holds the spot."""
        rect = w.visible_frame(self.hwnd)
        out = (rect.left, rect.top, rect.right, rect.bottom)
        for scroller in scrollers:
            out = intersection(out, scroller.box()) or out
        return out

    def _settled(self, measure: Callable[[], list[tuple]]) -> list[tuple]:
        end, boxes = time.monotonic() + SETTLE_S, measure()
        while time.monotonic() < end:
            time.sleep(0.05)
            if (now := measure()) == boxes and boxes:
                break
            boxes = now
        return boxes

    def _go_to(
        self,
        pattern: Any,
        piece: Any,
        before_scroll: Callable[[], object],
        go_on: Callable[[], bool],
        whole: Any,
        text: str,
        offset: int,
    ) -> Found | None:
        element = self.auto.Control.CreateControlFromElement(piece.GetEnclosingElement())
        scrollers = self._scrollers_around(element)

        def measure() -> list[tuple]:
            return self._boxes(piece)

        if not scrollers and self._anchor is None:
            # if this fails it could not go back afterwards, so nothing is scrolled here at all
            with contextlib.suppress(Exception):
                self._anchor = (pattern, pattern.GetVisibleRanges().GetElement(0).Clone(), None, 0)

        def bring() -> None:
            if self._anchor is not None:
                here = pattern.GetVisibleRanges().GetElement(0).Clone()
                distance = text.count("\n", 0, offset) - text.count(
                    "\n", 0, uia_text.characters_before(whole, here, START)
                )
                self._leaf_through(here, distance, go_on)
                if not go_on():
                    return
            piece.ScrollIntoView(True)
            if self._anchor is not None:
                self._anchor = (
                    pattern,
                    self._anchor[1],
                    pattern.GetVisibleRanges().GetElement(0).Clone(),
                    self._anchor[3] + distance,
                )

        rect = element.BoundingRectangle
        return self._fetch(
            measure,
            (rect.left, rect.top, rect.right, rect.bottom),
            bring if scrollers or self._anchor is not None else None,
            scrollers,
            before_scroll,
            go_on,
            offset / max(len(text), 1),
        )

    @staticmethod
    def _leaf_through(
        start: Any, paragraphs: int, go_on: Callable[[], bool] = lambda: True
    ) -> None:
        """Without a scroll bar that it knows (Word): in stages from paragraph to paragraph, so that
        one sees where it goes.

        If the program cannot do that, it just jumps.
        """
        stages = min(abs(paragraphs), STAGES)
        try:
            for i in range(1, stages):
                if not go_on():
                    return
                text_range = start.Clone()
                text_range.Move(PARAGRAPH, round(paragraphs * i / stages))
                text_range.ScrollIntoView(True)
                time.sleep(4 * STEP_S)
        except Exception:
            return

    def _fetch(
        self,
        measure: Callable[[], list[tuple]],
        roughly: tuple,
        bring: Callable[[], object] | None,
        scrollers: list[Scroller],
        before_scroll: Callable[[], object],
        go_on: Callable[[], bool],
        share: float | None = None,
    ) -> Found | None:
        """If the first line can be seen, everything stays as it is.

        Otherwise the innermost area glides there, and where that is not enough, Windows fetches it
        itself.
        """
        visible, scrolled = self._visible_area(scrollers), False
        boxes = measure()
        if not (boxes and is_inside(boxes[0], visible)):
            before_scroll()
            scrolled = True
            # the paragraph it is in; the whole document does not say where to go
            where = (
                boxes[0]
                if boxes
                else roughly
                if roughly[3] - roughly[1] < visible[3] - visible[1]
                else None
            )
            if scrollers and where is not None and go_on():
                self._to_middle(scrollers[0], where, visible, go_on)
                boxes = self._settled(measure)
            # only how far back in the text it is: first there, then exactly
            elif scrollers and share is not None and go_on():
                scrollers[0].glide_to(scrollers[0].roughly_at(share), go_on)
                if boxes := self._settled(measure):
                    self._to_middle(scrollers[0], boxes[0], visible, go_on)
                    boxes = self._settled(measure)
            if go_on() and bring is not None and not (boxes and is_inside(boxes[0], visible)):
                bring()
                boxes = self._settled(measure)
                for box in scrollers:
                    box.wanted = box.position()
                if scrollers and boxes:  # at the very top it might lie under a header that stays
                    self._to_middle(scrollers[0], boxes[0], visible, go_on)
                    boxes = self._settled(measure)
        lines = lines_from(part for box in boxes if (part := intersection(box, visible)))
        if not lines or not is_inside(boxes[0], visible):
            return None
        return Found(
            hull(lines),
            min(box[3] - box[1] for box in boxes),
            visible,
            scrolled,
            lines,
            self.scale,
        )

    @staticmethod
    def _to_middle(
        scroller: Scroller, line: tuple, visible: tuple, go_on: Callable[[], bool]
    ) -> None:
        """A little above the middle: what belongs to it is mostly below."""
        distance = line[1] - (visible[1] + 0.38 * (visible[3] - visible[1]))
        if abs(distance) > 4 and (percent := scroller.percent_for(distance)):
            scroller.glide_to(scroller.position() + percent, go_on)

    def _single_items(
        self, wording: str, before_scroll: Callable[[], object], go_on: Callable[[], bool]
    ) -> Found | None:
        """Without a text pattern: the element whose name holds the wording."""
        try:
            items = uia_text.all_of_type(self.root.Element, uia_text.TEXT_ITEM)
        except uia_text.UnsureError:  # too many
            return None
        item = next((item for item in items if find_text(item.CurrentName or "", wording)), None)
        if item is None:
            return None
        control = self.auto.Control.CreateControlFromElement(item)

        def measure() -> list[tuple]:
            rect = control.BoundingRectangle
            return (
                [(rect.left, rect.top, rect.right, rect.bottom)]
                if rect.right > rect.left and rect.bottom > rect.top and not control.IsOffscreen
                else []
            )

        scrollers, item_pattern = (
            self._scrollers_around(control),
            control.GetPattern(SCROLL_ITEM_PATTERN),
        )
        rect = control.BoundingRectangle
        return self._fetch(
            measure,
            (rect.left, rect.top, rect.right, rect.bottom),
            getattr(item_pattern, "pattern", item_pattern).ScrollIntoView
            if item_pattern and scrollers
            else None,
            scrollers,
            before_scroll,
            go_on,
        )

    # -- back -------------------------------------------------------------------------------------
    def is_untouched(self) -> bool:
        """Is everything still as it was left?

        A scroll bar, a finger and the page itself count too: the question is where it is, not who
        did it.
        """
        if not all(scroller.is_untouched() for scroller in self.scrollers.values()):
            return False
        if self._anchor is None or self._anchor[2] is None:
            return True
        pattern, _, left_it, _ = self._anchor
        return pattern.GetVisibleRanges().GetElement(0).CompareEndpoints(START, left_it, START) == 0

    def go_back(self) -> bool:
        """Put everything back where it was.

        False: somebody has scrolled themselves meanwhile, then it stays as it is.
        """
        if not self.is_untouched():
            return False
        moved = [
            scroller
            for scroller in self.scrollers.values()
            if abs(scroller.wanted - scroller.start) > 0.01
        ]
        for scroller in reversed(moved):  # the outer one first, and it glides on the way back too
            scroller.glide_to(scroller.start)
        if self._anchor is not None and self._anchor[2] is not None:
            pattern, first, _, distance = self._anchor
            self._leaf_through(pattern.GetVisibleRanges().GetElement(0).Clone(), -distance)
            first.ScrollIntoView(True)
            self._anchor = (pattern, first, None, 0)
        return True
