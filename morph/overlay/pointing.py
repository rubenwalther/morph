"""Shows what it is about while Morph talks about it (tool `zeige` with stellen; switch [versuche]
zeigen, on by default).

If Claude answers something from a place on a page, in a PDF or in a long text, it names the place
by its wording. The program
1. glides there if it cannot be seen, so that one notices whether it goes up or down: without the
   mouse through Windows (uia_scroll.py). If a program does not name its text, with the mouse wheel
   to the image that `dokument` took there,
2. marks the place on the page itself, with the same marks as `zeichne` (sticky_marks.py,
   web/marken.js), and out of it grows an enlarged image and settles beside it, never on the place;
   an arrow connects the two. Only a heading or a slide does without the image. The figure always
   stands beside it and points to it: a line on a full page is never enough. If the user asks for
   the same place again right away, it was not clear enough, and the image gets larger. Nothing
   changes in the program,
3. speaks the sentence with it, like an explanation at the board: one may talk into it, and "Stopp"
   counts at once,
4. leaves it there until it could be read in peace, and as long as the mouse is on it. If the user
   clicks or scrolls, that counts at once. Then the next sentence goes to the next place. In the end
   the page stays there: whoever asks where something is wants to be there afterwards. Only if
   Claude takes it for a piece of information in passing (zurueck) does it glide back to where it
   was, unless the user has scrolled or clicked meanwhile.

Never in the way: during a film, a game or a talk, on blocked pages and while the user is typing or
scrolling, it only says its sentences. Claude decides by the meaning whether showing helps; nothing
here depends on words.

Security: it only reads, scrolls and draws, it never clicks, types or sends. The wording is nothing
but text to search for. The image of the magnifier only goes to the stage, blocked things are black
on it.
"""

from __future__ import annotations

import queue
import re
import threading
import time
import unicodedata
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from .sticky_marks import overlap

if TYPE_CHECKING:
    from ..content.open_document import ScrolledView
    from ..desktop.coordinates import ScreenView

MAX_PLACES, MAX_SENTENCE = 6, 600
# Windows may take this long to find a place and glide there; and to put everything back
GO_S, BACK_S = 9.0, 6.0
# if the user typed or scrolled this short a time ago, it waits a little (perhaps it was only the
# talk key); if that goes on, it shows nothing
ACTED_S, ACTED_WAIT_S = 1.0, 1.2
# Height of a line in pixels at 100 percent scaling. The enlarged image is the normal case: a line
# of running text (18 pixels) cannot be found on a full page, not even underlined (on 3440 x 1440).
# Only what is higher than SMALL, a heading or a slide, is seen by itself. The wider the screen, the
# smaller text looks: that is why it counts too
SMALL, SMALL_WIDE = 26.0, 0.009
TARGET_HEIGHT, TARGET_HEIGHT_WIDE = 34.0, 0.0125  # this high it gets in the image beside it
MIN_SCALE, MAX_SCALE = 1.6, 3.0  # less would show no more than the page itself, more gets blurred
# if the user asks for the same place again this soon, the image gets this much larger each time, up
# to this size
AGAIN_S, AGAIN_SCALE, MAX_AGAIN_SCALE = 180.0, 1.4, 4.0
# something without text (an image, an area) that takes up this much of the screen is found anyway
THING_WIDTH, THING_HEIGHT = 0.4, 0.25
SHOWS_S = 12.0  # if `zeichne` circles something, image and figure stay beside it for this long
MAGNIFIER_WIDTH, MAGNIFIER_HEIGHT = 0.72, 0.5  # the image may cover at most this much of the screen
# it lies this far from the place (room for the arrow) and from the edge of the screen, at 100
# percent
GAP, MARGIN = 46, 14
# after the last word a place stays at least this long before the next one comes; the last one this
# long; longer for a long wording
BETWEEN_S, AFTERWARDS_S, MAX_AFTERWARDS_S, PER_CHARACTER_S = 1.5, 4.0, 14.0, 0.06
# a button or an icon gets a round glass with Aurora, at least this large; it is none if it is
# longer than this much to one
ROUND_SIZE, ROUND_UP_TO = 200, 2.2
MAX_SHORT_ANSWER = 80  # the answer on the label at the edge of the image may be this long
MAX_UNDERLINES = 3  # it underlines this many lines one by one; a longer passage gets a frame
MAX_MOUSE_S = 120.0  # if the mouse is on it, it waits at most this long with the next place
# the mark stays on the page this much longer than the image; while Morph is talking it has no end
MARK_S, LONG_S = 45.0, 900.0
THEIRS = "Der Nutzer rollt oder klickt selbst, darum bleibt alles, wie er es hat"
_LEFT_LYING: list = []  # Walk._close_thread
# the beginning must have this many characters (without white space) if only it can be found
MIN_PREFIX = 24

_SAME_CHARACTERS = str.maketrans(
    {
        **dict.fromkeys("\u201c\u201d\u201e\u201f\u00ab\u00bb\u2033", '"'),
        **dict.fromkeys("\u2018\u2019\u201a\u201b\u2039\u203a\u2032", "'"),
        **dict.fromkeys("\u2010\u2011\u2012\u2013\u2014\u2212", "-"),
    }
)


@dataclass(frozen=True)
class Found:
    """Where something is, in real pixels."""

    box: tuple[int, int, int, int]
    line_height: float  # height of a line; 0 means unknown
    view: tuple[int, int, int, int]  # the part of the window in which content can be seen
    has_scrolled: bool = False
    # every line of the wording for itself, from top to bottom: if it wraps, it is at the far right
    # and at the far left, and a frame around both would span half the page
    lines: tuple = ()
    scale: float = 1.0  # scaling of Windows there: 1.5 means 150 percent


def intersection(one: Sequence[float], other: Sequence[float]) -> tuple | None:
    """Where two rectangles overlap."""
    left, top, right, bottom = (
        max(one[0], other[0]),
        max(one[1], other[1]),
        min(one[2], other[2]),
        min(one[3], other[3]),
    )
    return (left, top, right, bottom) if right > left and bottom > top else None


def hull(boxes: Iterable[Sequence]) -> tuple:
    return (
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    )


def lines_from(boxes: Iterable[Sequence]) -> tuple:
    """Windows often names several pieces per line (a bold word): what is at the same height is one
    line.
    """
    found: list[tuple] = []
    for box in sorted(boxes, key=lambda box: (box[1], box[0])):
        if found and min(found[-1][3], box[3]) - max(found[-1][1], box[1]) > 0.5 * min(
            found[-1][3] - found[-1][1], box[3] - box[1]
        ):
            found[-1] = hull((found[-1], box))
        else:
            found.append(tuple(box))
    return tuple(found)


def is_inside(line: Sequence[float], view: Any) -> bool:
    """Can this line be seen? Up and down all of it, sideways a piece is enough."""
    common = intersection(line, view)
    return common is not None and common[3] - common[1] >= 0.9 * (line[3] - line[1])


def _squeezed(text: str) -> tuple[str, list[int]]:
    """The text without white space and invisible characters, lower case, with plain quotation marks
    and dashes; and where each character is in the original.
    """
    characters, where = [], []
    # swaps one character for one, the positions stay
    for i, character in enumerate(text.translate(_SAME_CHARACTERS)):
        if (
            character.isspace()
            or ord(character) > 127
            and unicodedata.category(character) in ("Cf", "Co", "Cn")
        ):
            continue
        for folded in character.casefold():
            characters.append(folded)
            where.append(i)
    return "".join(characters), where


def find_text(text: str, wording: str, at_most: int = 40) -> list[tuple[int, int]]:
    """Where the wording is in the text (beginning, end).

    Line breaks, spacing, upper and lower case and the kind of quotation marks do not count. If not
    all of it is there (Claude shortened it with "..." or copied the end a little differently), a
    beginning that is long enough will do.
    """
    whole, where = _squeezed(text)
    parts = [part for part in re.split(r"\u2026|\.{3,}|\[\.*\]", wording) if part.strip()]
    attempts = [_squeezed(wording)[0], *(_squeezed(part)[0] for part in parts[:1])]
    words = wording.split()
    attempts += [
        _squeezed(" ".join(words[:length]))[0] for length in (len(words) * 2 // 3, len(words) // 2)
    ]
    for i, attempt in enumerate(attempts):
        if not attempt or i and len(attempt) < MIN_PREFIX:
            continue
        found: list[tuple[int, int]] = []
        begin = 0
        while len(found) < at_most and (begin := whole.find(attempt, begin)) >= 0:
            found.append((where[begin], where[begin + len(attempt) - 1] + 1))
            begin += len(attempt)
        if found:
            return found
    return []


@dataclass(frozen=True)
class Magnifier:
    """An enlarged image beside a place, everything in real pixels."""

    crop: tuple[int, int, int, int]
    scale: float
    place: tuple[int, int, int, int]


def reading_time(wording: str) -> float:
    """This long one needs in peace after Morph has finished talking."""
    return min(max(2.0 + PER_CHARACTER_S * len(wording), AFTERWARDS_S), MAX_AFTERWARDS_S)


def small_up_to(screen: tuple[int, int, int, int], scale: float) -> float:
    """A line may be this high on this screen and still counts as small."""
    return max(SMALL * scale, SMALL_WIDE * screen[2])


def is_large_enough(found: Found, screen: tuple[int, int, int, int]) -> bool:
    box = found.box
    if found.line_height:
        return found.line_height > small_up_to(screen, found.scale)
    return box[2] - box[0] > THING_WIDTH * screen[2] or box[3] - box[1] > THING_HEIGHT * screen[3]


def magnifier(
    found: Found,
    screen: tuple[int, int, int, int],
    wants_large: bool | None = None,
    times_before: int = 0,
    is_round: bool = False,
) -> Magnifier | None:
    """None: the text is really large, or there is no room beside it.

    is_round: a square cutout, the middle is the place. screen: where it may lie (left, top, width,
    height). wants_large: what Claude says about it. times_before: how often it was asked for just
    now.
    """
    left, top, screen_width, screen_height = screen
    if (
        wants_large is False
        or not wants_large
        and not times_before
        and is_large_enough(found, screen)
    ):
        return None
    box, gap, margin = found.box, GAP * found.scale, MARGIN * found.scale
    # a circle around something in the image: nobody knows how high the writing in it is
    line_height = found.line_height or min(box[3] - box[1], small_up_to(screen, found.scale))
    wanted = min(
        min(
            max(
                max(TARGET_HEIGHT * found.scale, TARGET_HEIGHT_WIDE * screen_width) / line_height,
                MIN_SCALE,
            ),
            MAX_SCALE,
        )
        * AGAIN_SCALE**times_before,
        MAX_AGAIN_SCALE,
    )
    sides = {
        "unten": (MAGNIFIER_WIDTH * screen_width, top + screen_height - margin - box[3] - gap),
        "oben": (MAGNIFIER_WIDTH * screen_width, box[1] - top - margin - gap),
        "rechts": (left + screen_width - margin - box[2] - gap, MAGNIFIER_HEIGHT * screen_height),
        "links": (box[0] - left - margin - gap, MAGNIFIER_HEIGHT * screen_height),
    }
    best = None
    for side, (width, height) in sides.items():
        width, height = (
            min(width, MAGNIFIER_WIDTH * screen_width),
            min(height, MAGNIFIER_HEIGHT * screen_height),
        )
        scale = min(
            wanted,
            width / (box[2] - box[0] + line_height),
            height / (box[3] - box[1] + line_height),
        )
        # preferably below: that is where the eye goes anyway
        if scale >= MIN_SCALE - 0.01 and (best is None or scale > 1.15 * best[0]):
            best = scale, side, width, height
    if best is None:
        return None
    scale, side, max_width, max_height = best
    # something around it, so that one sees where one is: a line above and below, and at least about
    # fifty characters wide
    width, height = (
        min(max(box[2] - box[0] + 3 * line_height, 26 * line_height), max_width / scale),
        min(box[3] - box[1] + 3.4 * line_height, max_height / scale),
    )
    if is_round:
        width = height = min(
            max(
                max(box[2] - box[0], box[3] - box[1]) + 2.2 * line_height,
                ROUND_SIZE * found.scale / scale,
            ),
            max_width / scale,
            max_height / scale,
        )
    limit = intersection(found.view, (left, top, left + screen_width, top + screen_height)) or (
        left,
        top,
        left + screen_width,
        top + screen_height,
    )

    def span(middle: float, length: float, start: float, stop: float) -> tuple[int, int]:
        length = min(length, stop - start)
        begin = min(max(middle - length / 2, start), stop - length)
        return round(begin), round(begin + length)

    middle_x, middle_y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    (x, x2), (y, y2) = (
        span(middle_x, width, limit[0], limit[2]),
        span(middle_y, height, limit[1], limit[3]),
    )
    if x2 - x <= 8 or y2 - y <= 8:
        return None
    image_width, image_height = (x2 - x) * scale, (y2 - y) * scale
    image_left: float
    image_right: float
    image_top: float
    if side in ("unten", "oben"):
        (image_left, image_right), image_top = (
            span((x + x2) / 2, image_width, left + margin, left + screen_width - margin),
            box[3] + gap if side == "unten" else box[1] - gap - image_height,
        )
    else:
        (image_top, _), image_left = (
            span(middle_y, image_height, top + margin, top + screen_height - margin),
            box[2] + gap if side == "rechts" else box[0] - gap - image_width,
        )
        image_right = image_left + image_width
    return Magnifier(
        (x, y, x2, y2),
        round(scale, 3),
        (round(image_left), round(image_top), round(image_right), round(image_top + image_height)),
    )


def spoken_sentences(tool_input: Any) -> str:
    """The closing sentence if everything is said with this call: its sentences.

    They have been spoken already (sentence_stream.mark_as_spoken).
    """
    if (
        not isinstance(tool_input, dict)
        or tool_input.get("fertig") is not True
        or not isinstance(tool_input.get("stellen"), list)
    ):
        return ""
    return " ".join(
        place["satz"].strip()[:MAX_SENTENCE]
        for place in tool_input["stellen"]
        if isinstance(place, dict) and isinstance(place.get("satz"), str) and place["satz"].strip()
    )


class WindowsThread:
    """A thread for one call: what Windows hands out only counts in the thread in which it came into
    being, and a program that does not answer only holds up this one.
    """

    def __init__(self) -> None:
        self._post: queue.Queue = queue.Queue()
        self.hangs = False
        threading.Thread(target=self._run, daemon=True, name="zeigen").start()

    def _run(self) -> None:
        while (job := self._post.get()) is not None:
            action, results, is_done = job
            try:
                results.append(action())
            except Exception as error:
                # what Windows handed out has to go here too, not only with the error in the other
                # thread
                error.__context__ = None
                results.append(error.with_traceback(None))
            is_done.set()

    def call(
        self,
        action: Callable[[], Any],
        timeout_s: float,
        check_stop: Callable[[], object] = lambda: None,
    ) -> Any:
        """The result; raises what went wrong in it.

        check_stop: called while waiting, raises on a stop.
        """
        if self.hangs:
            raise OSError("Das Programm antwortet nicht")
        results: list = []
        is_done, deadline = threading.Event(), time.monotonic() + timeout_s
        self._post.put((action, results, is_done))
        while not is_done.wait(0.02):
            check_stop()
            if time.monotonic() > deadline:
                self.hangs = True
                raise OSError("Das Programm antwortet nicht")
        if isinstance(results[0], Exception):
            raise results[0]
        return results[0]

    def close(self, last_action: Callable[[], object] = lambda: None) -> None:
        """last_action: still runs in it, after that it is at its end."""
        self._post.put((last_action, [], threading.Event()))
        self._post.put(None)


class Pointing:
    """tools: toolbox.Toolbox. One call of `zeige` with stellen."""

    def __init__(self, tools: Any) -> None:
        self.tools = tools
        # (when, window title, words of the wording, box, how often already)
        self._shown: list[tuple] = []

    def times_asked(self, front: tuple, wording: str, box: tuple) -> int:
        """How often it went to this place in the last few minutes: if the user asks for it again
        right away, it was not clear enough. Claude seldom copies the wording exactly the same.
        """
        now, words = time.monotonic(), frozenset(re.findall(r"\w+", wording.casefold()))
        self._shown = [shown for shown in self._shown if now - shown[0] < AGAIN_S]

        def is_same(shown: tuple) -> bool:
            if shown[1] != front[1]:
                return False
            return (
                len(words & shown[2]) >= 0.5 * min(len(words), len(shown[2]))
                if words and shown[2]
                else overlap(box, shown[3]) > 0.3
            )

        earlier = [shown for shown in self._shown if is_same(shown)]
        times = max((shown[4] for shown in earlier), default=-1) + 1
        self._shown = [shown for shown in self._shown if shown not in earlier] + [
            (now, front[1], words, box, times)
        ]
        return times

    def run(self, places: list, goes_back: bool = False) -> str:
        from ..tools.errors import WrongInput

        tools = self.tools
        if not places or not any(place.get("satz", "").strip() for place in places):
            raise WrongInput(
                "stellen braucht je einen satz: Er wird gesprochen, während die Stelle zu sehen "
                "ist."
            )
        if tools.guide.is_on or tools.guide.only_shows:
            raise WrongInput("Im geführten Modus zeigen Sie mit `fuehre`.")
        sentences = [place.get("satz", "").strip()[:MAX_SENTENCE] for place in places]
        tools.speech.claude_speaks(" ".join(sentences))
        # the sound is being made while it scrolls there
        getattr(tools.voice, "prepare", lambda text: None)(sentences[0] or " ".join(sentences))
        walk, why = self._walk()
        tools.interrupted.clear()
        # as at the board: talking into it stops it, and "Weiter" works
        tools.explaining, tools._lingers_since = True, None
        missing, where_it_is = [], ""
        try:
            # it talks for this long, that does not count towards the limit of the task
            with tools._outside_time():
                for n, place in enumerate(places):
                    tools._raise_if_stopped()
                    tools._explanation_state = f' bei: "{sentences[n]}".' + (
                        f' Noch nicht gesagt: "{" ".join(sentences[n + 1 :])[:900]}"'
                        if n + 1 < len(sentences)
                        else ""
                    )
                    if n + 1 < len(sentences) and sentences[n + 1]:
                        getattr(tools.voice, "prepare", lambda text: None)(sentences[n + 1])
                    is_shown = walk is not None and walk.go_to(place)
                    since = time.monotonic()
                    if not is_shown and any(k in place for k in ("wortlaut", "x", "ausschnitt")):
                        missing.append(n + 1)
                    if sentences[n]:
                        tools._speak_and_wait(sentences[n], 0.0)
                        tools.speech.already_said(sentences[n])
                    if walk is not None and is_shown:
                        walk.linger(place, since, n + 1 == len(places), goes_back)
            tools._explanation_state = ""
        finally:
            tools.end_lesson()
            if walk is not None:
                where_it_is = walk.finish(goes_back, reading_time(places[-1].get("wortlaut", "")))
        if walk is None:
            tools.log.write("zeigen", gezeigt=False, grund=why)
        why = why or (walk.why if walk is not None else "")
        if not missing:
            return f"OK, gesagt und gezeigt. {where_it_is}".strip()
        which = (
            "Gezeigt wurde nichts"
            if len(missing) == len(places)
            else f"Nicht gezeigt: Stelle {', '.join(map(str, missing))}"
        )
        why = why or "Der Wortlaut war dort nicht zu finden"
        return (
            f"OK, alle Sätze sind gesagt. {which}: {why}. Nicht nochmals sagen. {where_it_is}"
        ).strip()

    def for_mark(self, drawn: list[dict]) -> Walk | None:
        """`zeichne` circles exactly one place on a window: that is pointing too, with the same
        image beside it and the same arrow. Adds to the shape; None: only the mark stays.
        """
        tools, shape = self.tools, drawn[0]
        if (
            len(drawn) != 1
            or shape["form"] not in ("kreis", "rahmen", "unterstrich")
            or tools._is_watching()
        ):
            return None
        view, left, top, right, bottom = (
            tools.view,
            min(shape["x"], shape["x2"]),
            min(shape["y"], shape["y2"]),
            max(shape["x"], shape["x2"]),
            max(shape["y"], shape["y2"]),
        )
        if shape["form"] == "unterstrich" and bottom - top < 6:  # the text is above it
            top = bottom - round(max(SMALL_WIDE * view.width, 18))
        if right - left < 4 or bottom - top < 4:
            return None
        walk = Walk.__new__(Walk)
        walk.tools, walk._marks = tools, []
        target = tools.hands.front_target()
        walk.times_before = self.times_asked(
            (None, target.title, target.process), "", (left, top, right, bottom)
        )
        scale, why = walk.add_magnifier(
            Found(
                (left, top, right, bottom),
                0.0,
                tools.window_frame()
                or (view.left, view.top, view.left + view.width, view.top + view.height),
            ),
            view,
            drawn,
        )
        tools.log.write(
            "zeigen",
            weg="zeichne",
            schirm=[view.width, view.height],
            kasten=[right - left, bottom - top],
            form=shape["form"],
            nochmal=walk.times_before,
            lupe=scale,
            **({"ohne_lupe": why} if why else {}),
        )
        return walk

    def _walk(self) -> tuple[Walk | None, str]:
        """The walk through the front window, or why it shows nothing right now."""
        from ..tools.errors import WrongInput

        tools = self.tools
        if tools._is_watching():
            return None, "Der Nutzer schaut gerade etwas, spielt oder präsentiert"
        acted_ago = getattr(tools.hands, "acted_ago", lambda: 1e9)
        if tools._their_time() or not tools._wait(
            lambda: acted_ago() >= ACTED_S, ACTED_WAIT_S, interval=0.05
        ):
            return None, "Der Nutzer benutzt Maus und Tastatur gerade selbst"
        try:
            return Walk(tools, tools.document._front()), ""
        except WrongInput as error:  # blocked, or Morph's own window is in front
            return None, str(error).rstrip(".")


class Walk:
    """From place to place in one window, and everything back again."""

    def __init__(self, tools: Any, identifier: tuple) -> None:
        from ..tools.errors import Stopped, WrongInput

        self.tools, self.front = tools, identifier
        self.times_before = 0  # how often the user has asked for this place just now
        # is_free: the user has not done anything yet, and the window is still there; is_theirs:
        # they scrolled or clicked themselves
        self.is_free, self.is_theirs, self.why = True, False, ""
        self.has_shown = self.has_scrolled = False
        self.wheel: ScrolledView | None = None
        # if the place from before is still up, it goes before it scrolls, or glides to the new one
        self._marks: list[str] = tools.marks.still_shown()
        # what Claude saw last and when: its coordinates count for that
        self._claudes_image = (
            getattr(tools.eyes, "number", None),
            tools.view,
            tools._image_at,
            tools._look_again,
        )
        if tools.view is None:
            tools.new_image()
        self.thread: Any = None  # WindowsThread, together with scroll_view
        self.scroll_view: Any = None
        if (open_view := getattr(tools.hands, "scroll_view", None)) is not None:
            self.thread, is_ready = WindowsThread(), False
            try:
                self.scroll_view = self.thread.call(open_view, GO_S, tools._raise_if_stopped)
                if identifier[2].lower() in tools.rules.browser and self._is_blocked(
                    self.thread.call(self.scroll_view.address, GO_S, tools._raise_if_stopped)
                ):
                    raise WrongInput("Diese Seite ist gesperrt.")
                is_ready = True
            except (Stopped, WrongInput):
                raise
            # Windows hands out nothing here: then it only shows what Claude names with coordinates
            except Exception as error:
                self._report(error)
            finally:
                if not is_ready:
                    self._close_thread()
        self._remember_inputs()

    def _close_thread(self) -> None:
        """What Windows handed out goes away in the thread in which it came into being: released
        elsewhere it might crash the whole program. If the thread hangs, it is left lying for
        good.
        """
        if self.thread is None:
            return
        holder, self.scroll_view = [self.scroll_view], None
        if self.thread.hangs:
            _LEFT_LYING.append(holder)
        self.thread.close(holder.clear)
        self.thread = None

    def _is_blocked(self, address: str) -> bool:
        from ..safety.gatekeeper import blocked_site_in

        return bool(
            blocked_site_in(re.sub(r"^\w+://", "", address or "").split("/")[0], self.tools.rules)
        )

    def _report(self, error: Exception) -> None:
        self.tools.log.write("fehler", name="zeigen", grund=repr(error)[:200])

    # -- who is scrolling here? -------------------------------------------------------------------
    def _inputs(self) -> tuple | None:
        """How often the user clicked, scrolled and paged.

        That a key was pressed does not count: that is mostly the talk key or the stop key.
        """
        world = getattr(self.tools.hands, "world", None)
        if world is None:
            return None
        counts = world.inputs()
        return counts.clicks, counts.wheel, counts.paging, counts.clicked_at

    def _remember_inputs(self) -> None:
        self._inputs_before = self._inputs()

    def _user_acted(self) -> bool:
        """Did the user click into this window or scroll?

        Windows only guesses a wheel (sticky_marks.WindowWorld), and the stop key looks like that
        too: that is why it only counts once the page has really moved.
        """
        now, before = self._inputs(), self._inputs_before
        if now is None or before is None or now[:3] == before[:3]:
            return False
        # not onto the stage (the cross at the mark), not elsewhere
        if now[0] != before[0] and self.tools.hands.world.window_at(*now[3]) == self.front[0]:
            return True
        if now[1:3] != before[1:3] and not self._is_untouched():
            return True
        self._inputs_before = now
        return False

    def _goes_on(self) -> bool:
        """While gliding, many times a second: a stop ends it, and if the user scrolls or clicks,
        the page is theirs.
        """
        now = self._inputs()
        if (
            now is not None
            and self._inputs_before is not None
            and now[:2] != self._inputs_before[:2]
        ):
            self.is_free, self.is_theirs, self.why = False, True, THEIRS
        return not self.is_theirs and not self.tools.stop.is_set()

    def let_read(self, seconds: float) -> None:
        """Morph has finished talking, the place still stays: for this long, and as long as the
        mouse is on it. If the user talks, clicks or scrolls, it is over at once.
        """
        tools, since = self.tools, time.monotonic()
        while (passed := time.monotonic() - since) < MAX_MOUSE_S and (
            passed < seconds or tools.marks.under_mouse(self._marks)
        ):
            tools._raise_if_stopped()
            if (
                tools.interrupted.is_set()
                or tools.user.is_talking()
                or not self._still_here()
                or self._marks
                and not any(tools.marks.shape(mark_id) for mark_id in self._marks)
            ):
                return
            time.sleep(0.05)

    def linger(self, place: dict, since: float, is_last: bool, goes_back: bool) -> None:
        """Everything has been said about the place: time to read it. since: when it came up."""
        needed = reading_time(place.get("wortlaut", ""))
        if not is_last:
            self.let_read(max(BETWEEN_S, needed - (time.monotonic() - since)))
        elif self.goes_back(goes_back):
            self.let_read(needed)

    def _is_untouched(self) -> bool:
        """Is the content still where it left it?"""
        try:
            return (
                self.wheel.is_unchanged()
                if self.wheel is not None
                else self.scroll_view is not None
                and self.thread.call(self.scroll_view.is_untouched, BACK_S)
            )
        except Exception as error:  # the program does not answer: if in doubt it was the user
            self._report(error)
            return False

    def _still_here(self) -> bool:
        """May it still scroll here? Once no means no, to the end of this call."""
        if not self.is_theirs and self._user_acted():
            self.is_free, self.is_theirs, self.why = False, True, THEIRS
        elif self.is_free and not self._in_front():
            self.is_free, self.why = False, "Ein anderes Fenster kam nach vorn"
        return self.is_free

    def _in_front(self) -> bool:
        front_handle = getattr(self.tools.hands, "front_handle", None)
        return front_handle is None or front_handle() == self.front[0]

    # -- there ------------------------------------------------------------------------------------
    def go_to(self, place: dict) -> bool:
        """Shows a place. False: it cannot be seen, and nothing points to something wrong."""
        from ..tools.errors import MouseTaken, Stopped

        tools, found = self.tools, None
        if not self._still_here():
            self._remove_marks()
            return False
        try:
            wording = str(place.get("wortlaut") or "").strip()[:2000]
            if wording and self.scroll_view is not None:
                found = self.thread.call(
                    lambda: self.scroll_view.show(wording, self._remove_marks, self._goes_on),
                    GO_S,
                    tools._raise_if_stopped,
                )
            if found is None and all(key in place for key in ("x", "y", "x2", "y2")):
                found = self._by_coordinates(place)
            if found is None:
                tools.log.write(
                    "zeigen",
                    gefunden=False,
                    grund=getattr(self.scroll_view, "reason", "") or "keine Stelle genannt",
                    rollbar=len(getattr(self.scroll_view, "scrollers", ())),
                    prozess=self.front[2],
                )
                self._remove_marks()
                return False
            self.times_before = tools.pointing.times_asked(self.front, wording, found.box)
            self._show(
                found,
                place.get("gross"),
                " ".join(str(place.get("kurz") or "").split())[:MAX_SHORT_ANSWER],
            )
            tools.remember_shown(wording, str(place.get("satz") or ""))
        # only for showing: the user hears the answer all the same. A stop always counts, taking the
        # mouse does not
        except Exception as error:
            if isinstance(error, Stopped) and not isinstance(error, MouseTaken):
                raise
            self._report(error)
            self._remove_marks()
            return False
        self.has_shown = True
        return True

    def _by_coordinates(self, place: dict) -> Found | None:
        """A place Claude names with coordinates: in the last image, or in one of the images
        `dokument` scrolled through.
        """
        from ..content.open_document import ScrolledView

        tools, points = (
            self.tools,
            (
                min(place["x"], place["x2"]),
                min(place["y"], place["y2"]),
                max(place["x"], place["x2"]),
                max(place["y"], place["y2"]),
            ),
        )
        if place.get("ausschnitt"):
            self._remove_marks()
            if self.wheel is None:
                self.wheel = ScrolledView.open(tools.document, self.front)
            box = (
                self.wheel.go_to(int(place["ausschnitt"]), points)
                if self.wheel is not None
                else None
            )
            self._remember_inputs()  # Windows counts its own wheel as input too
            tools._let_go()  # while talking the mouse belongs to the user again
            if self.wheel is None or box is None:
                return None
            return Found(box, 0.0, self.wheel.box_on_screen(), True)
        # the coordinates count for the image from before: if it has scrolled since, it first goes
        # back
        if self.scroll_view is not None:
            self.thread.call(self.scroll_view.go_back, BACK_S, tools._raise_if_stopped)
        view: ScreenView = self._claudes_image[1] or tools.view
        left, top, right, bottom = (*view.to_screen(*points[:2]), *view.to_screen(*points[2:]))
        frame = tools.window_frame() or (
            view.left,
            view.top,
            view.left + view.width,
            view.top + view.height,
        )
        return (
            Found((left, top, right, bottom), 0.0, frame) if right > left and bottom > top else None
        )

    def _show(self, found: Found, wants_large: bool | None, short: str = "") -> None:
        tools, box = self.tools, found.box
        middle = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        # the window is on the other screen: the stage goes with it
        if (
            not tools.view.contains(*middle)
            and hasattr(tools.eyes, "switch_to")
            and tools.eyes.switch_to(*middle)
        ):
            tools.new_image()
            tools.works_on(tools.view, moved=True)
        view = tools.view
        if not view.contains(*middle):
            raise OSError("Die Stelle liegt auf keinem Bildschirm, den er kennt")
        # Aurora is on its way while the image beside it is being made
        tools.busy_sign.soon("meint", feld=box)
        if found.has_scrolled:
            tools.eyes.wait_until_still(0.4)
            if (last_look := getattr(tools.eyes, "last_look", None)) is not None:
                # what was where is no longer right until it looks again for the image beside it
                last_look.density = None
        tools._raise_if_stopped()
        lines = found.lines if 1 <= len(found.lines) <= MAX_UNDERLINES else ()
        shapes = [
            {"form": "unterstrich", "x": black[0], "y": black[3], "x2": black[2], "y2": black[3]}
            for black in lines
        ] or [
            {
                "form": "rahmen" if found.lines else "kreis",
                "x": box[0],
                "y": box[1],
                "x2": box[2],
                "y2": box[3],
            }
        ]
        scale, why = self.add_magnifier(found, view, shapes, wants_large, short)
        ids = tools._set_marks(
            [
                {
                    "form": shape["form"],
                    **dict(zip(("x", "y"), view.to_image(shape["x"], shape["y"]), strict=False)),
                    **dict(
                        zip(("x2", "y2"), view.to_image(shape["x2"], shape["y2"]), strict=False)
                    ),
                }
                for shape in shapes
            ],
            shapes,
            LONG_S,
            False,
        )
        self._marks = ids
        self.lead_there(ids)
        self.has_scrolled = self.has_scrolled or found.has_scrolled
        tools.log.write(
            "zeigen",
            gerollt=found.has_scrolled,
            zeile=round(found.line_height, 1),
            skala=round(found.scale, 2),
            schirm=[view.width, view.height],
            kasten=[box[2] - box[0], box[3] - box[1]],
            zeilen=len(found.lines),
            form=shapes[0]["form"],
            gross=wants_large,
            nochmal=self.times_before,
            lupe=scale,
            **({"ohne_lupe": why} if why else {}),
            **(
                {"schwarz": black}
                if scale
                and (black := getattr(tools.eyes, "magnifier_black", None))
                and black["ganz"] > 0.02
                else {}
            ),
            prozess=self.front[2],
        )

    def lead_there(self, ids: list[str]) -> None:
        """A line on a full page is never enough: the figure stands beside it and points to it with
        its tip as long as Morph talks about it, and the mark breathes once.
        """
        self.tools.marks.point_out(ids)
        self.tools.stage.send({"art": "fuehrung", "marke": ids[-1], "puls": True})

    def add_magnifier(
        self,
        found: Found,
        view: Any,
        shapes: list[dict],
        wants_large: bool | None = None,
        short: str = "",
    ) -> tuple[float, str]:
        """Makes leading there out of marks.

        An arrow always points to the last one (hin), and where the text is not really large, an
        enlarged image lies beside it: of the whole, and if that does not fit, of its longest line
        or the beginning of that. short: the answer in a few words, it is a label at the edge of the
        image. Returns how much larger, and why if there is none.
        """
        tools, area = self.tools, self._work_area(view)
        attempts = [(len(shapes) - 1, found.box)]
        if found.lines:
            i = max(range(len(found.lines)), key=lambda i: found.lines[i][2] - found.lines[i][0])
            left, top, right, bottom = found.lines[i]
            attempts += [
                (min(i, len(shapes) - 1), (left, top, right, bottom)),
                (
                    min(i, len(shapes) - 1),
                    (
                        left,
                        top,
                        min(
                            right,
                            round(
                                left + MAGNIFIER_WIDTH * area[2] / MIN_SCALE - 1.1 * (bottom - top)
                            ),
                        ),
                        bottom,
                    ),
                ),
            ]
        chosen, box = attempts[1 if len(shapes) > 1 else 0]
        (left, top, right, bottom), glass = found.box, None
        is_round = (
            tools.busy_sign.counts()
            and not found.lines
            and shapes[0]["form"] == "kreis"
            and max(right - left, bottom - top) <= ROUND_UP_TO * min(right - left, bottom - top)
        )
        why = (
            "Claude will keines"
            if wants_large is False
            else "der Text ist gross"
            if not wants_large and not self.times_before and is_large_enough(found, area)
            else ""
            if hasattr(tools.eyes, "enlarged_url")
            else "diese Augen können es nicht"
        )
        if not why:
            possible = [
                (i, candidate, glass)
                for i, candidate in attempts
                if (
                    glass := magnifier(
                        replace(found, box=candidate),
                        area,
                        wants_large,
                        self.times_before,
                        is_round,
                    )
                )
                is not None
            ]
            # rather one line clearly than everything only a little larger
            chosen, box, glass = next(
                (x for x in possible if x[2].scale >= 0.8 * max(y[2].scale for y in possible)),
                (chosen, box, None),
            )
            why = "" if glass is not None else "kein Platz"
        if glass is not None:
            try:
                x, y, x2, y2 = glass.crop
                # a frame or circle around everything in the image; otherwise lines below the lines
                # of text in it
                is_whole = (
                    box == found.box and len(shapes) == 1 and shapes[0]["form"] != "unterstrich"
                )
                strokes = (
                    [(shape["x"], shape["y"], shape["x2"], shape["y2"]) for shape in shapes]
                    if is_whole
                    else [
                        stroke
                        for line in found.lines or (box,)
                        if (stroke := (max(line[0], x), line[3], min(line[2], x2), line[3]))[2]
                        > stroke[0]
                        and y < stroke[3] <= y2
                    ]
                )
                shapes[chosen]["lupe"] = {
                    "bild": tools.eyes.enlarged_url(view, glass.crop, glass.scale),
                    "x": x,
                    "y": y,
                    "x2": x2,
                    "y2": y2,
                    "mal": glass.scale,
                    "ort": list(glass.place),
                    "strichform": shapes[chosen]["form"] if is_whole else "unterstrich",
                    "striche": [list(stroke) for stroke in strokes],
                    "felder": [
                        [max(line[0], x), max(line[1], y), min(line[2], x2), min(line[3], y2)]
                        for line in found.lines
                        if min(line[2], x2) > max(line[0], x) and min(line[3], y2) > max(line[1], y)
                    ],
                    **({"rund": True} if is_round else {}),
                    **({"antwort": short} if short else {}),
                }
            except Exception as error:  # then only arrow and figure
                self._report(error)
                glass, why = None, f"Fehler: {type(error).__name__}"
        shapes[chosen]["hin"] = list(box)
        shapes.append(shapes.pop(chosen))  # drawn last: the figure stays beside it
        return (glass.scale, "") if glass is not None else (0, why)

    def _work_area(self, view: Any) -> tuple[int, int, int, int]:
        """The screen without the taskbar."""
        try:
            for monitor in self.tools.hands.monitors():
                left, top, right, bottom = monitor["arbeit"]
                if view.contains((left + right) // 2, (top + bottom) // 2):
                    return left, top, right - left, bottom - top
        except Exception as error:
            self._report(error)
        return view.left, view.top, view.width, view.height

    def _remove_marks(self) -> None:
        """Also from the thread for Windows, right before it scrolls: a mark never points to
        something wrong.
        """
        ids, self._marks = set(self._marks), []
        if ids:
            self.tools.marks.take_away(ids)
            with self.tools.exclusive_board():
                self.tools.drawings = [
                    drawing for drawing in self.tools.drawings if drawing[2].get("marke") not in ids
                ]

    # -- back -------------------------------------------------------------------------------------
    def goes_back(self, goes_back: bool) -> bool:
        """goes_back: this is what Claude wants.

        If it enlarged the window for scrolling, it always goes back: Morph changed that, and in the
        smaller window something else would be there anyway.
        """
        return goes_back or self.wheel is not None and self.wheel.is_enlarged

    def finish(self, goes_back: bool, reading_s: float) -> str:
        """Everything is said, or the user stopped it: here nothing stops it any more.

        Tells Claude where the page is now.
        """
        tools, was_stopped, sentence = self.tools, self.tools.stop.is_set(), ""
        try:
            self._still_here()
            # if it was stopped on the way, it has not arrived anywhere
            if self.goes_back(goes_back) or was_stopped and not self.has_shown:
                self._remove_marks()
                if self.wheel is not None:
                    # the window as large as before, even if the user has scrolled meanwhile: it was
                    # Morph that enlarged it
                    self.wheel.close(may_scroll=not self.is_theirs and self._in_front())
                # without the mouse, so also if another window is in front by now
                if self.scroll_view is not None and not self.is_theirs:
                    self.thread.call(self.scroll_view.go_back, BACK_S)
            elif was_stopped:
                self._remove_marks()
            # the task is over, the place still stays: sticky_marks.py clears it away when it has
            # been read
            else:
                tools.marks.let_fade(self._marks, reading_s, reading_s + MARK_S)
                with tools.exclusive_board():
                    tools.drawings = [
                        (time.monotonic(), reading_s + MARK_S, drawing[2])
                        if drawing[2].get("marke") in self._marks
                        else drawing
                        for drawing in tools.drawings
                    ]
                if self.has_scrolled:  # before the next click Claude needs a new image
                    sentence, tools._look_again = "Die Seite steht jetzt dort.", True
        except Exception as error:  # then the page is still at the last place; the task goes on
            self._report(error)
        finally:
            self._close_thread()
            number, view, image_at, look_again = self._claudes_image
            # Claude's coordinates count for the image it knows
            if view is not None and tools.view is not view:
                tools.eyes.number, tools.view, tools._image_at, tools._look_again = (
                    number,
                    view,
                    image_at,
                    look_again or tools._look_again,
                )
        return sentence
