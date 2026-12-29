"""On which page is what Morph has written?

A browser is one program, but many pages. Earlier only the program counted: because Morph had
inserted something into a chat in one tab, a card "könnte senden" came at every click in a game in
another tab. That is why the page is remembered for every text, and what is surely on another one no
longer triggers anything.

Surely means: the title is another one (without counters: "(1) Slack" is "Slack"), and in addition
it is either another document for Windows or, if Windows does not say that, another host in the
address bar. The title alone is never enough: a page changes it itself. If Morph does not know, it
counts as the same page, and the card stays.

Windows is asked at a click only if a card would come otherwise; after typing it happens on the
side, so that nobody waits for it.
"""

from __future__ import annotations

import collections
import threading
from dataclasses import dataclass
from dataclasses import field as dataclass_field
from typing import TYPE_CHECKING

from ..safety.gatekeeper import Target, title_core

if TYPE_CHECKING:
    from ..tools.toolbox import Toolbox

MAX_PLACES = 200


@dataclass(eq=False)
class PagePlace:
    """A page on which Morph has written, or the one on which it is about to click."""

    title: str
    page: tuple = ()  # id that Windows gives the document as long as it exists; () means unknown
    # the host in the address bar; "" means: Windows does not say, None: not asked yet
    host: str | None = None


@dataclass(frozen=True)
class FieldTrace:
    """A field into which Morph has typed, to recognise it again.

    Only numbers and text, never the element itself: that belongs to the thread that fetched it.
    """

    field: tuple  # id from Windows as long as the field exists; () means unknown
    page: tuple  # the same for the web page around it; () means unknown
    title: str
    middle: tuple[int, int]
    # was the typed text really in it afterwards? Only then does "empty" also mean empty later
    readable: bool
    place: PagePlace | None = dataclass_field(default=None, compare=False)


def elsewhere(there: PagePlace | None, here: PagePlace | None) -> bool:
    """Are these surely two different pages?"""
    if (
        there is None
        or here is None
        or not there.title
        or not here.title
        or title_core(there.title) == title_core(here.title)
    ):
        return False
    if there.page and here.page:
        return there.page != here.page
    return bool(there.host and here.host) and there.host != here.host


class Pages:
    """Ask Windows at most once per action which page is in front (new_action), and remember where
    Morph has written (remember).
    """

    def __init__(self, w: Toolbox) -> None:
        self.w = w
        # per program: the pages that Windows knows; the last one on which something was written
        self._places: dict[str, list[PagePlace]] = {}
        self._last: dict[str, PagePlace] = {}
        self._here: tuple[tuple[str, str], PagePlace] | None = None
        self._point: tuple[int, int] | None = None
        # what is still to be looked up on the side
        self._to_look_up: collections.deque[tuple[PagePlace, Target]] = collections.deque()
        self.thread: threading.Thread | None = None

    def new_action(self, point: tuple[int, int] | None = None) -> None:
        """Before every action: another tab can be in front since the last one.

        point: where the click goes; without it, where the cursor is counts.
        """
        self._here, self._point = None, point

    def elsewhere(self, place: PagePlace | None, target: Target) -> bool:
        """Is what was written at this place surely not on the page of this action?"""
        if place is None or not target.title or title_core(place.title) == title_core(target.title):
            return False
        if self._here is None or self._here[0] != (target.process, target.title):
            self._here = (
                (target.process, target.title),
                PagePlace(
                    target.title,
                    self._ask("page_at", *self._point) if self._point else self._ask("front_page"),
                ),
            )
        here = self._here[1]
        if not (place.page and here.page) and place.host and here.host is None:
            here.host = self._address(target)
        return elsewhere(place, here)

    def place_of(self, target: Target) -> PagePlace:
        """The place where Morph is writing right now, without asking Windows: the one from just now
        if the title matches.
        """
        just_now = self._last.get(target.process.lower())
        return (
            just_now
            if just_now is not None and title_core(just_now.title) == title_core(target.title)
            else PagePlace(target.title)
        )

    def remember(self, target: Target, page: tuple = ()) -> PagePlace:
        """Something was just written here. What is still missing is looked up on the side."""
        process = target.process.lower()
        places = self._places.setdefault(process, [])
        # two tabs can have the same name too
        place = next((each for each in places if page and each.page == page), None)
        if place is None:
            place = PagePlace(target.title, page)
            places[:] = [*places[-MAX_PLACES:], place] if page else places
        place.title = target.title  # the same page may have another name by now
        self._last[process] = place
        if (
            place.host is None
            and process in self.w.rules.browser
            and hasattr(self.w.hands, "front_address")
        ):
            self._to_look_up.append((place, target))
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(
                    target=self._look_up, daemon=True, name="welche Seite"
                )
                self.thread.start()
        return place

    def _look_up(self) -> None:
        while self._to_look_up:
            place, target = self._to_look_up.popleft()
            try:
                if place.host is None and self._still_there(target):
                    page, host = (
                        place.page or self._ask("front_page"),
                        self.w.hands.front_address() or "",
                    )
                    if self._still_there(target):  # the same tab was in front before and after
                        place.page, place.host = place.page or page, host
            except Exception as error:  # then it stays unknown
                self.w.log.write("fehler", name="welche_seite", grund=repr(error)[:200])

    def _still_there(self, target: Target) -> bool:
        front = self.w.hands.front_target()
        return front.process == target.process and title_core(front.title) == title_core(
            target.title
        )

    def _address(self, target: Target) -> str:
        if target.process.lower() not in self.w.rules.browser:
            return ""
        try:
            # the address belongs to the window in front, the click may go into another one next to
            # it
            if not hasattr(self.w.hands, "front_address") or not self._still_there(target):
                return ""
            return self.w.hands.front_address() or ""
        except Exception as error:
            self.w.log.write("fehler", name="adresse_vorn", grund=repr(error)[:200])
            return ""

    def _ask(self, what: str, *point: int) -> tuple:
        ask = getattr(self.w.hands, what, None)
        try:
            return tuple(ask(*point) or ()) if ask is not None else ()
        except Exception as error:
            self.w.log.write("fehler", name=what, grund=repr(error)[:200])
            return ()
