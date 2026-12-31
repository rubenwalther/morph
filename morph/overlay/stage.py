"""The stage as a process of its own: a transparent window over the whole screen that one clicks
through.

It gets JSON lines on its standard input and shows things. If it crashes, Morph goes on without a
figure. The window never takes the mouse. Clicks on its buttons (card, cross, controls at the
figure) are caught by controls.py, and what a click does, the main program decides: {"art": "klick",
...} on the standard output. The window is excluded from screenshots: Claude sees neither the figure
nor drawings. In video mode (video_mode.py) it is visible for recordings and excludes
itself for a moment before each photo of its own; commands with "nr" are answered with {"art":
"antwort", "nr": ..., "ok": ...} on the standard output. A picture of its drawings ("foto", tool
ausschnitt) it renders itself and hands over with the answer, the screen is not needed for that.

There is only this one window: with two screens it moves to where something is to be seen (Move).
"""

from __future__ import annotations

import base64
import collections
import contextlib
import hashlib
import json
import math
import os
import queue
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

from ..common.configuration import PACKAGE
from ..desktop.video_mode import IS_MOVING
from ..reflex.reflex_signs import read as read_signs
from . import controls

WEB = PACKAGE / "web"
STROKE_PREFIX = "UMKREIS:"
ANSWER = "ANTWORT:"  # the page answers to "fertig" and "foto" (buehne.js melde)
SIGNS = "ZEICHEN:"  # what of a reflex could not be seen, and why (web/reflexe.js, reflex_signs.py)
WHERE = "WO:"  # as long as an add-on is running (addons.py): where the figure is
# card and sign of a reflex: no room beside the game, or the user dragged them somewhere
# (web/reflexe.js)
REFLEX = "REFLEX:"
# a surface on the graphics card was lost or is back again, and once, what the card is called
# (web/buehne.js grafik)
GRAPHICS = "GRAFIK:"
MAX_POINTS = 4000
# at the latest then the stage is seen at its new place, even if the page does not say that it has
# painted there (main, cloak)
CLOAK_MS = 250
PICTURE_SETTLES_MS = 34  # two pictures of the screen
# this often it looks at the mouse: while the user is dragging something, with the skin around the
# pointer or a button nearby, and otherwise
BEAT_DRAGGING_MS, BEAT_MS, BEAT_CALM_MS = 16, 40, 120
# how it draws three-dimensional models: as usual; exactly what v8 asked of the graphics card
# (modell.js); without a graphics card, as a still image
MODEL_SETUP = ("", "schlicht", "aus")
# For the self-test: frames per second, the graphics card, and whether the model on the board moves.
# The graphics card is asked with a context of its own, which is given back at once: it belongs to
# the figure and to the models
MEASURE = """(() => {
  const gl = DAUER ? document.createElement('canvas').getContext('webgl2') : null;
  const info = gl && gl.getExtension('WEBGL_debug_renderer_info');
  const onBoard = [...document.querySelectorAll('#tafel > *')];
  const found = onBoard.findLast(e => e.model && !e.classList.contains('weg'));
  const angle = () => (found ? found.model.snapshot().turn : 0);
  const from = angle();
  const start = performance.now();
  const name = info ? info.UNMASKED_RENDERER_WEBGL : gl && gl.RENDERER;
  const m = window.messung = {
    laengstes_ms: 0,
    karte: gl ? String(gl.getParameter(name)) : '',
    bilder: 0,
    ms: 0,
    modell: !!found,
    dreht: false,
    ruhig: matchMedia('(prefers-reduced-motion: reduce)').matches,
  };
  if (gl) gl.getExtension('WEBGL_lose_context')?.loseContext();
  let last = start;
  const beat = () => {
    const now = performance.now();
    m.bilder++;
    m.laengstes_ms = Math.max(m.laengstes_ms, Math.round(now - last));
    last = now;
    m.ms = now - start;
    m.dreht ||= Math.abs(angle() - from) > .02;
    if (m.ms < DAUER) requestAnimationFrame(beat);
  };
  requestAnimationFrame(beat);
})()"""


# what can be seen at the figure itself: if it stands beside the practice card on the other screen,
# this belongs there (reflex_card.py)
SHOWN_BY_FIGURE = frozenset({"zustand", "pegel", "sage", "denkt"})
# what it rebuilds at its window (log "buehne_umbau"): another screen, a property set again, made
# anew by Qt, changed over for recordings
REBUILDING = (
    "umzug",
    "stil",
    "neues_fenster",
    "aufnahme",
    # it was not where it is to be (soll, ist, liegt: now again); the page was not ready in
    # time while moving (bei: "umzug" not empty yet, "passt" not in the new size yet)
    "lage",
    "frist",
    "kontext_weg",
    "kontext_da",
    "grafikkarte",
)  # from the page (GRAPHICS)
# what has a surface of its own on the graphics card on the page
SURFACES = ("figur", "modell", "lupe")


def read_rebuild(data: dict) -> dict | None:
    """A line for the log, from the process of the stage or from the page: only keywords and
    numbers, and the name of the graphics card. None: nothing of the kind.
    """
    if (what := data.get("was")) not in REBUILDING:
        return None
    found = {key: int(data[key]) for key in ("lebend", "mal") if _is_number(data.get(key))} | {
        key: data[key]
        for key, allowed in (("flaeche", SURFACES), ("bei", ("umzug", "passt")))
        if data.get(key) in allowed
    }
    found |= {
        key: [int(value) for value in data[key]]
        for key in ("soll", "ist")
        if isinstance(data.get(key), (list, tuple))
        and len(data[key]) == 4
        and all(map(_is_number, data[key]))
    }
    if isinstance(data.get("liegt"), bool):
        found["liegt"] = data["liegt"]
    if what == "grafikkarte":
        found["karte"] = " ".join(str(data.get("karte") or "").split())[:120]
    return {"was": what, **found}


class Rebuilds:
    """What the stage rebuilds at itself, for the log.

    Single things are written down at once. If the same thing comes again quickly, it becomes one
    line with the number (mal), and twice as much time passes each time until the next one: if a
    foreign program took a property away from it with every look at the mouse, nothing else would be
    in the log any more. While dragging and otherwise it counts separately, so that the first
    rebuilding while dragging always stands there at its time.
    """

    PAUSE_S, AT_MOST_S = 2.0, 3600.0

    def __init__(
        self, say: Callable[..., object], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.say, self.clock = say, clock
        # [last line, pause after it, how often since, how long it waited at most, what else belongs
        # to it (read_rebuild), from the last time]
        self._entries: dict[tuple, list] = {}

    def take(self, what: str, dragged: bool, waited_ms: int = 0, **more: Any) -> None:
        entry = self._entries.setdefault(
            (what, dragged, more.get("flaeche"), more.get("bei")),
            [float("-inf"), self.PAUSE_S, 0, 0, {}],
        )
        entry[2:] = entry[2] + 1, max(entry[3], waited_ms), more
        self.catch_up()

    def catch_up(self) -> None:
        """Now and then by itself too: otherwise the last one would be missing."""
        now = self.clock()
        for (what, dragged, *_), entry in self._entries.items():
            last, pause, times, ms, more = entry
            if times and now - last >= pause:
                entry[:] = (
                    now,
                    min(2 * pause, self.AT_MOST_S) if times > 1 else self.PAUSE_S,
                    0,
                    0,
                    {},
                )
                self.say(
                    was=what,
                    gezogen=dragged,
                    wartete_ms=ms,
                    **more,
                    **({"mal": times} if times > 1 else {}),
                )


def recording_state(user32: Any, hwnd: int) -> int | None:
    """What Windows applies for recordings of this window right now (Visibility.value); None: it
    does not say.
    """
    import ctypes as C

    value = C.c_uint(0xFFFFFFFF)
    try:
        return (
            value.value
            if user32.GetWindowDisplayAffinity(C.c_void_p(hwnd), C.byref(value))
            and value.value != 0xFFFFFFFF
            else None
        )
    except (AttributeError, OSError):
        return None


def to_screen(
    points: Iterable[Sequence[float]], left: int, top: int, dpr: float
) -> list[list[int]]:
    """Page pixels of the stage into real screen pixels (the stage is at left/top, Chromium counts
    in page pixels).
    """
    dpr = dpr if isinstance(dpr, (int, float)) and 0.25 <= dpr <= 8 else 1.0
    return [[left + round(x * dpr), top + round(y * dpr)] for x, y in points]


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and abs(value) < 1e6
    )


def read_circled_line(line: str) -> list[tuple[int, int]] | None:
    """One line from the stage: the points of a stroke or None (broken, another kind, too large)."""
    try:
        data = json.loads(line)
    except (ValueError, TypeError):
        return None
    points = data.get("punkte") if isinstance(data, dict) and data.get("art") == "umkreis" else None
    if not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS:
        return None
    if not all(
        isinstance(pair, list) and len(pair) == 2 and all(map(_is_number, pair)) for pair in points
    ):
        return None
    return [(int(x), int(y)) for x, y in points]


def read_where(text: object, left: int = 0, top: int = 0) -> tuple[float, float, float] | None:
    """Centre and radius of the figure in real pixels, from a message of the page ({"x", "y", "r",
    "dpr"}) or of the stage ({"art": "wo", ...}, then converted already).
    """
    try:
        data = json.loads(str(text))
        x, y, radius = (data[factor] for factor in ("x", "y", "r"))
    except (ValueError, TypeError, KeyError):
        return None
    if not all(map(_is_number, (x, y, radius))) or "art" in data and data["art"] != "wo":
        return None
    dpr = data["dpr"] if _is_number(data.get("dpr")) and 0.25 <= data["dpr"] <= 8 else 1.0
    return round(left + x * dpr, 1), round(top + y * dpr, 1), round(radius * dpr, 1)


def read_page_answer(text: str, left: int, top: int) -> dict | None:
    """What the page answers to "fertig" or "foto": {"nr", "von", "ok", "kasten" in real pixels,
    "farbe"}; None if the line is broken.
    """
    try:
        data = json.loads(text)
        found = {"nr": data["nr"], "von": str(data["art"]), "ok": data.get("ok") is True}
    except (ValueError, TypeError, KeyError):
        return None
    if not isinstance(found["nr"], int) or isinstance(found["nr"], bool):
        return None
    if data.get("grund"):
        found["grund"] = str(data["grund"])[:80]
    # where it is painting right now (underneath.py): if one entry is wrong, the whole answer does
    # not count, otherwise one spot would be missing
    if isinstance(data.get("decke"), list):
        if not all(
            isinstance(entry, list)
            and len(entry) == 5
            and isinstance(entry[0], str)
            and all(map(_is_number, entry[1:]))
            for entry in data["decke"]
        ):
            return {**found, "ok": False, "grund": "unlesbar"}
        found |= {
            "decke": [
                [number[:60], left + round(x0), top + round(y0), left + round(x1), top + round(y1)]
                for number, x0, y0, x1, y1 in data["decke"]
            ],
            "ruhig": data.get("ruhig") is True,
        }
    factor = data.get("kasten")
    # already in pixels of the stage, from its corner
    if isinstance(factor, list) and len(factor) == 4 and all(map(_is_number, factor)):
        found |= {
            "kasten": [
                left + round(factor[0]),
                top + round(factor[1]),
                left + round(factor[2]),
                top + round(factor[3]),
            ],
            "farbe": str(data.get("farbe") or "")[:20],
        }
    return found


class Visibility:
    """Can the window of the stage be seen in recordings?

    Normally never. In video mode always, except during a photo for Claude.
    """

    def __init__(self) -> None:
        self.video = self.hidden = False

    @property
    def value(self) -> int:
        """For SetWindowDisplayAffinity: WDA_NONE (0) or WDA_EXCLUDEFROMCAPTURE (0x11)."""
        return 0 if self.video and not self.hidden else 0x11

    def video_mode(self, is_on: bool) -> None:
        self.video, self.hidden = is_on, False

    def hide(self, is_on: bool) -> None:
        self.hidden = is_on


def set_firmly(
    put: Callable[[], object],
    actual: Callable[[], tuple | None],
    wanted: tuple[int, int, int, int],
    attempts: int = 4,
) -> bool:
    """Set a window to (left, top, width, height) until it really is there.

    If it comes to a screen with another scaling, Windows suggests a converted size, and Qt takes it
    over: the stage would then reach over the edge onto the other screen.
    """
    for _ in range(attempts):
        put()
        if actual() in (wanted, None):  # None: Windows does not say
            return True
    return False


class Taskbar:
    """Only for Aurora (web/aurora_buehne.js): where on the screen of the stage does the taskbar
    begin, and is something filling everything there right now, the taskbar too? Aurora lives
    above it, and in fullscreen it goes into the edge.
    """

    EVERY_S = 0.4

    def __init__(self, windows: Any) -> None:
        # windows: windows.py. is_on: is the figure Aurora?
        self.windows, self.is_on = windows, False
        self._full, self._when = 0, -1e9
        self._said: dict | None = None

    def renew(self) -> None:
        """The page knows nothing of it yet: newly loaded, moved, or Aurora has just come."""
        self._said, self._when = None, -1e9

    def look(self, screen: tuple[int, int, int, int] | None, now: float) -> dict | None:
        """What the page has to be told; None: nothing new. screen: left, top, width, height."""
        if not self.is_on or screen is None or now - self._when < self.EVERY_S:
            return None
        self._when = now
        area = (screen[0], screen[1], screen[0] + screen[2], screen[1] + screen[3])
        monitor = next(
            (
                monitor
                for monitor in self.windows.monitors()
                if tuple(monitor["bereich"][:2]) == area[:2]
            ),
            None,
        )
        front = self.windows.user32.GetForegroundWindow()
        if front:
            rect = self.windows.visible_frame(front)
            if (
                area[0] <= (rect.left + rect.right) // 2 < area[2]
                and area[1] <= (rect.top + rect.bottom) // 2 < area[3]
            ):
                # otherwise the user is working on the other screen: here what was last in front
                # still counts
                self._full = front
        says = {
            "art": "leiste",
            "links": screen[0],
            "oben": screen[1],
            "unten": monitor["arbeit"][3] if monitor else area[3],
            "voll": bool(self._full) and self.windows.fills(self._full, area),
        }
        if says == self._said:
            return None
        self._said = says
        return says


class Move:
    """The stage comes to another screen, and nothing is seen twice, at the wrong place or in the
    wrong size meanwhile. In turn:

        "umzug"   the page fades everything out, finishes what it is drawing, and reports
        put       only now the window moves
        "passt"   the page reports as soon as it has the size and scaling of the new screen
        "schirm"  it shows what belongs here

    Everything else waits in turn until then. If the page does not answer, it goes on anyway after
    the time limit. If the stage stays where it is, it only comes to the top again. If the user is
    holding a foreign window with the mouse (hand), the stage waits until they let go: a window over
    the whole screen that appears anew beside the dragged one is seen as a flash. Until then
    (waiting) it stands there as always and does not move: what does not depend on where it is goes
    to the page at once, the rest after the move. Pure logic: put(command), is_there(command),
    to_page(command), later(seconds, action) and hand() come from main.
    """

    EMPTY_S, FITS_S, ATTEMPTS = 1.5, 0.9, 3
    # it does not wait longer: the user can talk and go on dragging meanwhile
    HAND_S, LOOK_S = 2.0, 0.08
    # Which commands count at once while waiting
    WITHOUT_PLACE = frozenset(
        (
            "aufnahme",
            "chat",
            "chips",
            "decke",
            "denkt",
            "geschafft",
            "lauscht",
            "modus",
            "pegel",
            "persistent",
            "prompt",
            "rand",
            "stoppuhr",
            "zustand",
        )
    )
    # in real pixels, after the move the page works them out anew. Only not as long as a new mark is
    # still waiting: the page knows that one only afterwards
    ABOUT_MARKS = frozenset(("marke_lage", "marke_sicht", "marken_weg"))
    # is about what stands there already, and never overtakes something that is waiting
    AT_THE_START = frozenset(("anhalten", "sage"))

    def __init__(
        self,
        put: Callable[[dict], object],
        is_there: Callable[[dict], bool],
        to_page: Callable[[dict], object],
        later: Callable[[float, Callable], object],
        hand: Callable[[], object] = lambda: False,
    ) -> None:
        self.put, self.is_there, self.to_page, self.later, self.hand = (
            put,
            is_there,
            to_page,
            later,
            hand,
        )
        # the page did not answer within its time limit (bei: "umzug" or "passt")
        self.too_late = lambda at_step: None
        self.waited_s = 0.0  # during the last move
        self.waiting = False  # for the user's hand; until then the stage lies where it was
        self.here: Any = None
        self._after: Any = None  # where it is moving right now or will move in a moment
        self._queue: collections.deque = collections.deque()  # (action, kind, is_urgent)
        self._number, self._attempt, self._look = 0, 0, 0
        self._afterwards: tuple[int, Callable[[], object]] | None = None

    @property
    def is_moving(self) -> bool:
        return self._after is not None and not self.waiting

    def then(self, action: Callable, kind: str = "", is_urgent: bool = False) -> None:
        """At once, or after the move in the same order.

        kind: the command (WITHOUT_PLACE). is_urgent: somebody is waiting for it with a time limit,
        so it no longer waits for the user's hand.
        """
        if self.waiting and self._at_once(kind):
            action()
        elif self._after is not None or self._queue:
            self._queue.append((action, kind, is_urgent))
            if self.waiting and is_urgent:
                self._wait()
        else:
            action()

    def _at_once(self, kind: str) -> bool:
        if kind in self.ABOUT_MARKS:
            return all(waiting_kind != "marken" for _, waiting_kind, _ in self._queue)
        return kind in self.WITHOUT_PLACE or kind in self.AT_THE_START and not self._queue

    def screen(self, command: dict) -> None:
        # while still in the user's hand the window came back or to a third screen: only the last
        # one counts, otherwise the stage would go all the ways again afterwards
        if self.waiting and not self._queue:
            self._after, self.waiting = None, False
            self._look += 1
            self._begin(command, self.waited_s)
        else:
            self.then(lambda: self._begin(command))

    def answer(self, number: object, too_late: str = "") -> None:
        """From the page or from the clock: the first one counts."""
        if self._afterwards is not None and self._afterwards[0] == number:
            afterwards, self._afterwards = self._afterwards[1], None
            if too_late:
                self.too_late(too_late)
            afterwards()

    def _begin(self, command: dict, waited_s: float = 0.0) -> None:
        target = tuple(int(command[action]) for action in ("links", "oben", "breite", "hoehe"))
        if self.here in (None, target):  # at the start nothing can be seen yet
            self.here = target
            self.put(command)
            self.to_page(command)
            return
        self._after, self._attempt, self.waited_s = command, 0, waited_s
        self._wait()

    def _wait(self) -> None:
        self._look += 1
        if (
            self.waited_s < self.HAND_S
            and not any(is_urgent for _, _, is_urgent in self._queue)
            and self.hand()
        ):
            was, self.waiting, look = self.waiting, True, self._look
            self.waited_s += self.LOOK_S
            self.later(self.LOOK_S, lambda: self._wait() if look == self._look else None)
            # what still stands behind this one from the last move: some of that counts at once too,
            # otherwise it would later overtake its own successor
            if not was:
                all_of_them, self._queue = self._queue, collections.deque()
                for action, kind, is_urgent in all_of_them:
                    self._safely(lambda: self.then(action, kind, is_urgent))
            return
        self.waiting, self.here = (
            False,
            tuple(int(self._after[its_kind]) for its_kind in ("links", "oben", "breite", "hoehe")),
        )
        self._ask({"art": "umzug"}, self.EMPTY_S, self._put_down)

    def _put_down(self) -> None:
        self._attempt += 1
        try:
            self.put(self._after)
        finally:  # otherwise it would never get out of the move again
            self._ask(
                {"art": "passt", "breite": self.here[2], "hoehe": self.here[3]},
                self.FITS_S,
                self._arrived,
            )

    def _arrived(self) -> None:
        # Windows has moved it again in the meantime
        if not self.is_there(self._after) and self._attempt < self.ATTEMPTS:
            return self._put_down()
        command, self._after = self._after, None
        self._queue.appendleft((lambda: self.to_page(command), "schirm", False))
        while self._queue and self._after is None:
            self._safely(self._queue.popleft()[0])

    @staticmethod
    def _safely(action: Callable) -> None:
        try:
            action()
        # a command that does not work does not hold up the others: what stayed here would stop
        # everything after it for ever
        except Exception as error:
            print(f"BUEHNE: {type(error).__name__}: {error}", file=sys.stderr, flush=True)

    def _ask(self, command: dict, time_limit: float, afterwards: Callable[[], object]) -> None:
        self._number += 1
        number, self._afterwards = self._number, (self._number, afterwards)
        # first the clock: it goes even if the page takes nothing any more
        self.later(time_limit, lambda: self.answer(number, command["art"]))
        self.to_page({**command, "nr": number})


def read_answer_line(line: str) -> dict | None:
    """An answer of the stage to a command with a number (video mode), otherwise None."""
    try:
        data = json.loads(line)
    except (ValueError, TypeError):
        return None
    if (
        not isinstance(data, dict)
        or data.get("art") != "antwort"
        or not isinstance(data.get("nr"), int)
        or isinstance(data.get("nr"), bool)
    ):
        return None
    return data


def _lean(script: str) -> str:
    """A script without its indentation and without lines that are only a comment.

    Qt takes a page of at most 2 MB, counted percent-encoded, where every space is three characters.
    A longer one stays empty without any message. For the page nothing changes: the only texts over
    several lines are shaders and a stylesheet, where leading spaces mean nothing.
    """
    return re.sub(r"(?m)^//.*\n", "", re.sub(r"(?m)^[ \t]+", "", script))


def with_script_names(html: str) -> str:
    """A name of its own for every script of the page.

    Qt loads the page as one address of 1.7 million characters (data:...), and a script without a
    name is called like its page. Every message to the main program (console.log) carries the name
    of its script, and Chromium keeps the last thousand of them: 3.2 MB each, up to several
    gigabytes.
    """
    pieces = html.split("</script>")
    named = [
        f"{piece}\n//# sourceURL=stage-{number}.js\n"
        for number, piece in enumerate(pieces[:-1], start=1)
    ]
    return "</script>".join([*named, pieces[-1]])


def page(model_mode: str = "") -> str:
    """model_mode: how three-dimensional models are drawn (Stage.MODEL_MODES)."""

    def read(name: str) -> str:
        text = (WEB / name).read_text(encoding="utf-8")
        return _lean(text) if name.endswith(".js") else text

    html = read("buehne.html")
    for mark, name in (
        ("/*CSS*/", "buehne.css"),
        ("/*MARKEN_CSS*/", "marken.css"),
        ("/*FIGUREN_CSS*/", "figuren.css"),
        ("/*BEDIENUNG_CSS*/", "bedienung.css"),
        ("/*SAMMELKARTE_CSS*/", "sammelkarte/sammelkarte.css"),
        ("/*BRUECKE_CSS*/", "sammelkarte/bruecke.css"),
        ("/*SCHAUEN_CSS*/", "schauen.css"),
        ("/*REFLEXE_CSS*/", "reflexe.css"),
        ("/*BLOB*/", "morph-blob.js"),
        ("/*MORPH*/", "morph.js"),
        ("/*AURORA*/", "aurora.js"),
        ("/*TAFEL*/", "tafel.js"),
        ("/*MODELL*/", "modell.js"),
        ("/*BUEHNE*/", "buehne.js"),
        ("/*MARKEN*/", "marken.js"),
        ("/*AURORA_BUEHNE*/", "aurora_buehne.js"),
        ("/*AURORA_ARBEIT*/", "aurora_arbeit.js"),
        ("/*AURORA_LUPE*/", "aurora_lupe.js"),
        ("/*AURORA_STAB*/", "aurora_stab.js"),
        ("/*AURORA_BOGEN*/", "aurora_bogen.js"),
        ("/*FIGUREN*/", "figuren.js"),
        ("/*SAMMELKARTE*/", "sammelkarte/sammelkarte.js"),
        ("/*BRUECKE*/", "sammelkarte/bruecke.js"),
        ("/*ZEIGER*/", "zeiger.js"),
        ("/*SCHAUEN*/", "schauen.js"),
        ("/*REFLEXE*/", "reflexe.js"),
        ("/*SYMBOLE*/", "app/symbole.js"),
        ("/*BEDIENUNG*/", "bedienung.js"),
    ):
        html = html.replace(mark, read(name).replace("</script", "<\\/script"))
    # the page may not load anything
    for mark, name in (
        ("{{HAND}}", "PatrickHand-latin.woff2"),
        ("{{HAND_EXT}}", "PatrickHand-latin-ext.woff2"),
        ("{{INTER}}", "Inter-Morph.woff2"),
    ):
        html = html.replace(
            mark, "data:font/woff2;base64," + base64.b64encode((WEB / name).read_bytes()).decode()
        )
    html = html.replace("{{DREID}}", model_mode if model_mode in Stage.MODEL_MODES else "")
    return with_script_names(html)


# What a newly started stage has to know in order to look as before; per kind the last command
# counts. Drawings do not belong to it: perhaps it died of one
REMEMBERED = {
    "schirm": "links",
    "tafel": "ton",
    "bedienung": "",
    "skin": "wer",
    "platz": "",
    "zeiger": "an",
    "zustand": "zustand",
    "deckt": "wie",
    "persistent": "an",
    "wo": "an",
    "leihe": "an",
    "modus": "",
    "aussehen": "",
    "zettel": "",
    "chat": "an",
    "aufnahme": "an",
    "schlaf": "an",
    "abseits": "an",
    "lauscht": "",
    "karte": "aktion",
    "reflexplatz": "wo",
    "plopp": "an",
}
PULSE = """(() => {
  const body = document.body, figure = document.getElementById('figur'), lost = window.ausfall;
  window.ausfall = { bilder: 0, ms: 0, weg: 0 };
  return JSON.stringify({
    ausfall: lost,
    leer: body.style.opacity === '0',
    foto: !!document.querySelector('.beiseite'),
    figur: !!figure && +getComputedStyle(figure).opacity > .02,
  });
})()"""


def is_model(command: dict) -> bool:
    """Does this command draw a three-dimensional model or move one?"""
    return (
        command.get("art") == "raum"
        or command.get("art") == "zeichne"
        and any(
            isinstance(shape, dict) and shape.get("form") == "modell"
            for shape in command.get("formen") or []
        )
    )


ENDINGS = {
    0xC0000005: "Zugriff auf fremden Speicher",
    0x80000003: "Chromium brach ab",
    0xE0000008: "kein Speicher mehr",
    0xC0000409: "von Windows abgebrochen",
    0xC0000374: "Speicher zerstört",
    0xC00000FD: "Stapel voll",
}


def how_it_ended(code: int) -> str:
    """The return value for the log; what Windows means by it stands beside it."""
    code &= 0xFFFFFFFF
    return f"Prozess beendet, Code {code}" + (
        f" (0x{code:X}{', ' + ENDINGS[code] if code in ENDINGS else ''})"
        if code >= 0x80000000
        else ""
    )


def illness(state: dict | None, loading_s: float) -> str:
    """What the stage says about itself ("puls"): empty if it is healthy, otherwise the reason for
    the log. loading_s: this long it has been running.
    """
    if state is None:
        return "Prozess antwortet nicht"
    if not state.get("geladen"):
        return "Seite lädt nicht" if loading_s > Stage.LOADS_S else ""
    for name, text in (
        ("seite_s", "Seite antwortet nicht"),
        ("zieht_s", "Umzug hängt"),
        ("leer_s", "bleibt leer"),
    ):
        if (seconds := state.get(name) or 0) > Stage.HANGS_S:
            return f"{text} seit {seconds:.0f} s"
    return ""


class Stage:
    """The sending side in the main program. Never blocks while sending; without a stage, commands
    are lost silently.

    If the stage dies or hangs, this starts it again (watch), and why is in the log: otherwise the
    figure would be gone and nobody would notice. If it happened shortly after a three-dimensional
    model, the new one draws in a simpler way (MODEL_MODES); that counts until something changes in
    the part for models.
    """

    MODEL_MODES = MODEL_SETUP
    # not more often: then it is something that a new start does not cure
    RESTARTS, WITHIN_S = 4, 900.0
    PULSE_S, HANGS_S, LOADS_S, AFTER_MODEL_S = 5.0, 20.0, 120.0, 45.0
    DROPOUT_S = 60.0  # at most this often the log says that frames were dropped
    SLEPT_S = 15.0  # this much longer than planned a round took: the PC was asleep (or stood still)

    def __init__(
        self,
        is_on: bool = True,
        log: Any = None,
        watch: bool = True,
        model_mode: str | None = None,
        memory_file: Path | None = None,
    ) -> None:
        self.process: Any = None
        self.log, self.watch, self.memory_file = log, watch, memory_file
        self.model_mode = model_mode if model_mode is not None else self._remembered()
        self.reason = ""  # why it went away last
        # the main program catches up on what the new one cannot know, and says so
        self.on_restart = lambda reason: None
        self.on_off = lambda reason: None  # it stays away
        self._state: dict[str, dict] = {}
        self._restarts: list[float] = []
        # dropped frames, the longest one, lost surfaces (_dropped_out)
        self._is_off, self._off_since = [0, 0, 0], -1e9
        self._closing = self._lost = False
        self._model_at, self._started, self._last = -1e9, 0.0, ""
        # whoever exchanges the process. Writing happens outside: if the stage hangs, whoever wants
        # to start it again would otherwise hang too
        self._exchange = threading.RLock()
        self._first: list[dict] = []  # a new one gets this before everything else (already_known)
        self._is_on, self._ready, self._unwell = is_on, False, False
        self._watcher: threading.Thread | None = None
        # the main program sets here what happens with the user's strokes
        self.on_circled = lambda points: None
        # centre and radius of the figure in real pixels, where it last came to rest
        # (screens.figure_text)
        self.figure_place: tuple[float, float, float] | None = None
        # where the figure is, as long as somebody wants to know ({"art": "wo", "an": True})
        self.on_where = lambda x, y, right: None
        # beside the game there is no room for the card of a reflex, or the user dragged it away
        # (reflex_card.py)
        self.on_reflex_card = lambda data: None
        # and here, who has to know the real process number (see pid)
        self.on_pid = lambda pid: None
        # as long as the figure stands in a second stage: what it shows goes there
        self.on_figure = None
        # and here, what a click on a button or a typed sentence does (controls.Controls.take)
        self.on_click = lambda key: None
        # cards stand in this other window and not here (card_window.py)
        self.card_window: Stage | None = None
        # every card has a number: a click only counts for the one on which it happened
        self._card_count, self._open_card, self._card_lock = 0, 0, threading.Lock()
        self._pid = 0
        self._outbox: queue.Queue = queue.Queue(maxsize=500)
        self._answers: dict[int, dict] = {}  # answers of the stage by number (ask)
        self._answer_came = threading.Condition()
        self._number = 0
        if is_on and self._start():
            threading.Thread(target=self._write_queue, daemon=True).start()
            self._begin_to_watch()

    def _begin_to_watch(self) -> None:
        if self.watch:
            watcher = threading.Thread(target=self._watch, daemon=True)
            self._watcher = watcher
            watcher.start()

    def is_missing(self) -> bool:
        """It is supposed to be there and is not right now: dead, loading, or not moving.

        Then the user does not see a card either (card_is_missing).
        """
        return (
            self._is_on
            and not self._closing
            and (not self.is_alive() or not self._ready or self._unwell)
        )

    def _start(self) -> bool:
        try:
            process = subprocess.Popen(
                [sys.executable, "-m", "morph.overlay.stage"],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "DIRIGENT_3D": self.model_mode},
                # no console window
                creationflags=0x08000000 if sys.platform == "win32" else 0,
            )
        except OSError as error:
            self._report(error)
            return False
        self.process, self._pid, self._started, self._ready, self._unwell = (
            process,
            0,
            time.monotonic(),
            False,
            False,
        )
        threading.Thread(target=self._read_lines, args=(process,), daemon=True).start()
        return True

    def _report(self, error: object, **more: Any) -> None:
        if self.log:
            self.log.write("buehne_weg", grund=str(error), **more)

    # -- it dies or hangs -------------------------------------------------------------------------
    def _watch(self) -> None:
        """Asks every few seconds how it is.

        The reader reports at once if it died; here it is noticed if it only hangs or stays empty.
        """
        ill, silent, when = 0, 0, time.monotonic()
        me = threading.current_thread()
        while not self._closing and not self._lost and self._watcher in (None, me):
            time.sleep(self.PULSE_S)
            # one round: wait, then ask for at most this long
            slept, when = time.monotonic() - when - 2 * self.PULSE_S, time.monotonic()
            # Everything is just waking up. What was before says nothing any more, and the stage
            # needs a moment: starting a new one would take it away from the user right now
            if slept > self.SLEPT_S:
                ill = silent = 0
                self._started += slept
                if self.log:
                    self.log.write("aufgewacht", schlief_s=round(slept))
                continue
            process = self.process
            if self._closing or process is None or process.poll() is not None:
                ill = silent = 0
                continue
            state = self.ask({"art": "puls"}, self.PULSE_S)
            reason = illness(state, time.monotonic() - self._started)
            self._dropped_out(state)
            ill, silent = (ill + 1 if reason and state else 0), (silent + 1 if state is None else 0)
            self._unwell = bool(reason) and self.process is process
            # twice in a row: after the PC has slept, the times are wrong once
            if ill >= 2 or silent * 2 * self.PULSE_S > self.HANGS_S:
                ill = silent = 0
                self.restart(reason, process)

    def _dropped_out(self, state: dict | None) -> None:
        """Did something drop out on the stage (PULSE, buehne.js ausfall)?

        Then it is in the log, with the free memory of the graphics card at the same moment and the
        last command.
        """
        dropouts = (state or {}).get("ausfall")
        if isinstance(dropouts, dict):
            count, ms, lost = (
                int(dropouts[key]) if _is_number(dropouts.get(key)) else 0
                for key in ("bilder", "ms", "weg")
            )
            self._is_off = [
                self._is_off[0] + count,
                max(self._is_off[1], ms),
                self._is_off[2] + lost,
            ]
        now = time.monotonic()
        if (
            not (self._is_off[0] or self._is_off[2])
            or not self._is_off[2]
            and now - self._off_since < self.DROPOUT_S
        ):
            return
        (count, ms, lost), self._is_off, self._off_since = self._is_off, [0, 0, 0], now
        if self.log:
            from ..self_checks.memory_watch import measure

            most = measure()
            self.log.write(
                "buehne_bild",
                ausgefallen=count,
                laengstes_ms=ms,
                grafik_weg=lost,
                zuletzt=self._last,
                vram_frei=most.vram_free and round(most.vram_free, 2),
                vram=most.vram,
            )

    def restart(self, reason: str, process: Any = None) -> None:
        """Ends exactly this process and starts a new stage."""
        process = process or self.process
        if process is None:
            return
        # the reader perhaps notices its end first and would otherwise only know the code
        process.absicht = reason
        pid = self._pid if process is self.process else 0

        # Under Windows process is only a starter (see pid): first the real stage, as long as the
        # starter is still waiting and its number surely belongs to it
        def end_real_stage() -> None:
            if pid and pid != process.pid and process.poll() is None:
                os.kill(pid, 9 if sys.platform != "win32" else 15)

        for end in (end_real_stage, process.kill):
            with contextlib.suppress(OSError):
                end()
        self._died(process, reason)

    def start_again(self, reason: str) -> bool:
        """At the user's wish: a new one, even if it stayed away after many crashes."""
        self._restarts.clear()
        if self.is_alive():
            self.restart(reason)
        else:
            with self._exchange:
                # it has just come back by itself
                if self._closing or self.is_alive() or not self._start():
                    return self.is_alive()
                self._lost = False
                self._catch_up()
                self._begin_to_watch()
        return self.is_alive()

    def simpler(self, model_mode: str) -> None:
        """The self-test found out how three-dimensional models work on this PC: like this from now
        on, also after the next start (also completely again, if that works).
        """
        if model_mode in self.MODEL_MODES and model_mode != self.model_mode:
            self.model_mode = model_mode
            self._remember()
            if self.is_alive():
                # on purpose: otherwise a model from a moment ago would count as the cause, and it
                # would become even simpler
                self._model_at = -1e9
                self.restart(f"3D ab jetzt {model_mode or 'voll'}, laut Selbsttest")

    def already_known(self) -> list[dict]:
        """What a second stage has to be told as well, to look like this one."""
        known = [
            command
            for command in list(self._state.values())
            if command["art"] != "karte" or self.card_window is None
        ]
        return sorted(known, key=lambda command: list(REMEMBERED).index(command["art"]))

    def _catch_up(self) -> None:
        """The new one first learns how it was.

        What was still in the queue was meant for the old one: what lasts is in _state, and a
        drawing is not to kill it again right away.
        """
        try:
            while True:
                self._outbox.get_nowait()
        except queue.Empty:
            pass
        self._first = self.already_known()
        try:
            self._outbox.put_nowait((self.process, {}))  # only wakes the writer
            if self._closing:
                self._outbox.put_nowait(None)
        except queue.Full:  # then it is awake already
            pass

    def _died(self, process: Any, reason: str) -> None:
        reason = getattr(process, "absicht", "") or reason
        with self._exchange:
            # on purpose, or the new one is running already
            if self._closing or process is not self.process:
                return
            now, self.reason = time.monotonic(), reason
            after_s = now - self._model_at
            self._report(
                reason,
                zuletzt=self._last,
                dreid=self.model_mode or "voll",
                nach_3d_s=round(after_s) if after_s < 3600 else None,
                lief_s=round(now - self._started),
            )
            if after_s < self.AFTER_MODEL_S and self.model_mode != self.MODEL_MODES[-1]:
                self.model_mode = self.MODEL_MODES[self.MODEL_MODES.index(self.model_mode) + 1]
                self._remember()
            self._restarts = [lines for lines in self._restarts if now - lines < self.WITHIN_S]
            self.process = None
            if not self.watch:
                pass
            elif len(self._restarts) >= self.RESTARTS or not self._start():
                self._lost = True
            else:
                self._restarts.append(now)
                self._model_at = -1e9
                self._catch_up()
        with self._answer_came:
            self._answer_came.notify_all()  # whoever is waiting for the old one waits no longer
        if self.watch:
            try:
                (self.on_off if self._lost else self.on_restart)(reason)
            except Exception as error:  # noqa: BLE001
                self._report(error)

    def _identifier(self) -> str:
        return hashlib.sha256((WEB / "modell.js").read_bytes().replace(b"\r\n", b"\n")).hexdigest()[
            :12
        ]

    def _remembered(self) -> str:
        """How three-dimensional models work on this PC, as long as modell.js is the same: a new
        version tries it completely again.
        """
        try:
            data = (
                json.loads(self.memory_file.read_text(encoding="utf-8")) if self.memory_file else {}
            )
            return (
                data["dreid"]
                if isinstance(data, dict)
                and data.get("modell") == self._identifier()
                and data.get("dreid") in self.MODEL_MODES
                else ""
            )
        except (OSError, ValueError, KeyError):
            return ""

    def _remember(self) -> None:
        if self.memory_file:
            with contextlib.suppress(OSError):
                self.memory_file.write_text(
                    json.dumps({"dreid": self.model_mode, "modell": self._identifier()}),
                    encoding="utf-8",
                )

    @property
    def pid(self) -> set[int]:
        """Under Windows python.exe of a virtual environment is only a starter: the window belongs
        to its child, and only the stage itself knows that one's number. Otherwise it would stand
        in Claude's list as a foreign window ("python.exe: Morph Bühne").
        """
        return (
            ({self.process.pid} | ({self._pid} if self._pid else set())) if self.process else set()
        )

    @property
    def screen(self) -> dict | None:
        """The screen it lies on: left, top, width, height in real pixels."""
        return self._state.get("schirm")

    @property
    def card_is_open(self) -> bool:
        """Is a card there right now, for an approval or for a mere question?

        Then none of Morph's other windows lies down over it (reflex_card.py, addons.py).
        """
        return bool(self._open_card)

    @property
    def card_screen(self) -> dict | None:
        """The screen on which cards stand."""
        return (self.card_window or self).screen

    def card_is_missing(self) -> bool:
        """The user does not see a card right now (approval_card.py)."""
        return (self.card_window or self).is_missing()

    def cards_go_to(self, window: Stage | None) -> None:
        """From now on cards stand in this window; None: here again.

        One that is open right now moves there with its number: a click on it counts as before.
        """
        before, self.card_window = self.card_window or self, window
        after, card = window or self, self._state.get("karte")
        if before is not after and card is not None:
            before._hand_over({"art": "karte_weg"})
            after._hand_over(card)

    @property
    def stays_away(self) -> bool:
        """It went away too often and is not started again."""
        return self._lost

    def is_alive(self) -> bool:
        process = self.process
        return process is not None and process.poll() is None

    def ask(self, command: dict, time_limit: float) -> dict | None:
        """Sends the command with a number and waits at most time_limit seconds for the answering
        line of the stage with the same number. None: no stage or no answer in time.
        """
        if not self.is_alive():
            return None
        with self._answer_came:
            self._number += 1
            number = self._number
        self.send({**command, "nr": number})
        end, process = time.monotonic() + time_limit, self.process
        with self._answer_came:
            while number not in self._answers:
                rest = end - time.monotonic()
                # the one that was asked no longer exists
                if (
                    rest <= 0
                    or self.process is not process
                    or process is not None
                    and process.poll() is not None
                ):
                    return None
                self._answer_came.wait(rest)
            return self._answers.pop(number)

    def on_card(self, number: object, action: Callable) -> bool:
        """action() if card number is still there.

        Both in one go: if it closes at the same moment, the yes never lands on the next one. That
        one first clears old sentences away (ApprovalCard._clear) and only then gets its number.
        """
        with self._card_lock:
            if not number or number != self._open_card:
                return False
            action()
            return True

    def _give_number(self, card: dict) -> dict:
        """does: this card belongs to a mere question (everyday.Everyday._show_buttons), not to an
        approval: what a click on it does stands here. Escape and the key do not count there, so
        they are not written on the buttons either.
        """
        does, card = (
            card.get("tut"),
            {numbered: value for numbered, value in card.items() if numbered != "tut"},
        )
        with self._card_lock:
            self._card_count += 1
            self._open_card, self.card_does, number = self._card_count, does, self._card_count
        return {
            **card,
            "karte": number,
            "knoepfe": controls.buttons_of(card),
            **(controls.shortcuts_on(card) if does is None else {}),
        }

    def send(self, command: dict) -> None:
        kind = command.get("art")
        if kind == "karte":
            command = self._give_number(command)
        elif kind == "karte_weg":
            with self._card_lock:
                self._open_card = 0
        if kind in REMEMBERED and (not REMEMBERED[kind] or REMEMBERED[kind] in command):
            self._state[kind] = command
        elif kind == "karte_weg":
            self._state.pop("karte", None)
        if is_model(command):
            self._model_at = time.monotonic()
        if kind not in ("puls", "pegel"):
            self._last = str(kind)
        if (with_number := self.on_figure) is not None and kind in SHOWN_BY_FIGURE:
            with_number(command)
        window = self.card_window if kind in ("karte", "karte_weg") else None
        (window or self)._hand_over(command)

    def _hand_over(self, command: dict) -> None:
        """To the process of this stage, without waiting for it."""
        if process := self.process:
            with contextlib.suppress(queue.Full):
                self._outbox.put_nowait((process, command))

    def _read_lines(self, process: Any) -> None:
        """The user's strokes from the stage; broken lines are skipped, an error in the callback
        does not stop the reading.
        """
        if process is None or process.stdout is None:
            return
        reason = ""
        for line in process.stdout:
            answer = read_answer_line(line)
            # the page has crashed; in a moment the process ends too
            if answer is not None and answer["nr"] == -1:
                reason = str(answer.get("grund", ""))[:120]
                continue
            if answer is not None and answer["nr"] == -2:  # errors and warnings of the page
                if self.log:
                    self.log.write(
                        "buehne_meldung",
                        meldung=str(answer.get("meldung", ""))[:180],
                        dreid=self.model_mode or "voll",
                    )
                continue
            if answer is not None and answer["nr"] == -3:
                if self.log and (missing := read_signs(json.dumps(answer))) is not None:
                    self.log.write("reflex_zeichen", **missing)
                continue
            # it rebuilt something at its window: keyword and number
            if answer is not None and answer["nr"] == -4:
                if self.log and (rebuild := read_rebuild(answer)) is not None:
                    self.log.write(
                        "buehne_umbau",
                        **{
                            "was": rebuild.pop("was"),
                            "gezogen": answer.get("gezogen") is True,
                            "wartete_ms": int(answer["wartete_ms"])
                            if _is_number(answer.get("wartete_ms"))
                            else 0,
                        },
                        **rebuild,
                    )
                continue
            # its first sign of life, and again when the page stands
            if answer is not None and answer["nr"] == 0:
                if answer.get("geladen"):
                    self._ready = self._ready or process is self.process
                    if self.log:
                        self.log.write(
                            "buehne_da",
                            nach_s=round(time.monotonic() - self._started, 1),
                            qt=str(answer.get("qt", ""))[:20],
                            chromium=str(answer.get("chromium", ""))[:30],
                            dreid=self.model_mode or "voll",
                        )
                    continue
                self._pid = answer["pid"] if isinstance(answer.get("pid"), int) else 0
                self.on_pid(self._pid)
                continue
            if answer is not None:
                with self._answer_came:
                    self._answers[answer["nr"]] = answer
                    # never keep for ever what came too late
                    for old in [count for count in self._answers if count < answer["nr"] - 50]:
                        del self._answers[old]
                    self._answer_came.notify_all()
                continue
            points, clicked = read_circled_line(line), controls.read_line(line)
            try:
                if points:
                    self.on_circled(points)
                elif clicked and process is self.process:
                    self.on_click(clicked)
                elif line.startswith('{"art": "reflexkarte"') and process is self.process:
                    self.on_reflex_card(json.loads(line))
                elif (
                    line.startswith('{"art": "wo"')
                    and process is self.process
                    and (where := read_where(line)) is not None
                ):
                    self.figure_place = where
                    self.on_where(*where)
            except Exception as error:  # noqa: BLE001
                self._report(error)
        if self._closing:
            return
        try:
            code = process.wait(5)
        except subprocess.TimeoutExpired:
            code = None
        self._died(
            process,
            reason or ("Ausgabe zu, Prozess läuft noch" if code is None else how_it_ended(code)),
        )

    def _write(self, meant_for: Any, command: dict) -> None:
        """meant_for: the stage the command went to.

        A new one never gets what was meant for the old one.
        """
        with self._exchange:
            process, first, self._first = self.process, self._first, []
        if process is None:
            return
        try:
            for entry in (*first, *([command] if command and meant_for is process else [])):
                process.stdin.write(json.dumps(entry, ensure_ascii=False) + "\n")
            process.stdin.flush()
        except (OSError, ValueError):  # it has just died: the reader notices and starts it again
            pass

    def _write_queue(self) -> None:
        while (outbox := self._outbox.get()) is not None:
            self._write(*outbox)

    def end(self) -> None:
        self._closing = True
        if self.process:
            with contextlib.suppress(queue.Full):
                self._outbox.put_nowait(None)
            try:
                self.process.stdin.close()
                self.process.wait(timeout=2)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                self.process.terminate()


def main() -> int:
    import signal

    # Ctrl+C ends the main program, the stage follows silently
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    from PySide6.QtCore import QBuffer, QObject, QRect, Qt, QTimer, Signal
    from PySide6.QtGui import QColor, QCursor
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    class Outbox(QObject):
        line_came = Signal(str)
        input_ended = Signal()
        clicked = Signal(object)  # from the thread of the click catcher: (how, area)

    app = QApplication(sys.argv[:1])
    image = QWebEngineView()
    image.setWindowTitle("Morph Bühne")
    kind_ = (
        Qt.FramelessWindowHint
        | Qt.WindowStaysOnTopHint
        | Qt.Tool
        | Qt.WindowTransparentForInput
        | Qt.WindowDoesNotAcceptFocus
        | Qt.NoDropShadowWindowHint
    )
    image.setWindowFlags(kind_)
    image.setAttribute(Qt.WA_TranslucentBackground)
    image.setAttribute(Qt.WA_ShowWithoutActivating)
    image.setAttribute(Qt.WA_TransparentForMouseEvents)
    state: dict[str, Any] = {
        "bereit": False,
        "maus": None,
        "ausgenommen": None,
        "links": 0,
        "oben": 0,
        "ort": None,
        "takt": 0,
        "ton": "dunkel",
        "schrift": 1.0,
        "hinweis": "",
        "eingabe": None,
        "repariert": 0,
        "probe": None,
        "hwnd": 0,
        "schirm": None,
        "karte": False,
        "huelle": False,
        "lage": None,
    }
    visibility = Visibility()
    from ..desktop.pointer_shape import PointerShape
    from ..desktop.recording_frame import COLOUR, RecordingFrame

    pointer_shape = PointerShape()
    sys.stdout.reconfigure(  # type: ignore[union-attr]
        encoding="utf-8"
    )
    crash_trace()
    # for "puls": since when the page owes an answer, the move has lasted, nothing can be seen
    pulse: dict[str, float | None] = {"seite": None, "zieht": None, "leer": None}
    looked = [time.monotonic()]  # look_after, last
    # what of this the page has reported since the last "puls" (buehne.js)
    dropouts = {"bilder": 0, "ms": 0, "weg": 0}
    reported: set[str] = set()

    class Page(QWebEnginePage):
        """Catches the console line with the user's stroke and hands it on to the main program in
        real pixels.
        """

        def javaScriptConsoleMessage(self, level: Any, text: Any, line: int, source: str) -> None:  # noqa: N802 (Qt name)
            if isinstance(text, str) and text.startswith(ANSWER):
                from_page(text[len(ANSWER) :])
                return
            if isinstance(text, str) and text.startswith(controls.AREAS):
                catcher.set_areas(
                    *(
                        ((), False)
                        if move.is_moving
                        else controls.read_areas(
                            text[len(controls.AREAS) :],
                            state["links"],
                            state["oben"],
                            time.monotonic(),
                        )
                    )
                )
                look_for_catcher()
                # if the user drags the figure away or the stage to the other screen, the field goes
                # along with its area
                if (field := state["eingabe"]) is not None and field.open:
                    for hit in catcher.areas:
                        if hit.action["was"] == "tippen_ab" and hit.action.get("kasten"):
                            field.place_at(hit.action["kasten"])
                return
            # the user has dragged a board
            if isinstance(text, str) and text.startswith(controls.BOARD):
                if (
                    placed := controls.read_placed(
                        text[len(controls.BOARD) :], state["links"], state["oben"]
                    )
                ) and not move.is_moving:
                    report("klick", **placed)
                return
            if isinstance(text, str) and text.startswith(controls.ARRANGEMENT):
                if (
                    question := controls.read_arrangement(text[len(controls.ARRANGEMENT) :])
                ) and not move.is_moving:
                    report("klick", **question)
                return
            # and over the edge at that
            if isinstance(text, str) and text.startswith(controls.OVER_THERE):
                if (
                    there := controls.read_over_there(text[len(controls.OVER_THERE) :])
                ) is not None and not move.is_moving:
                    report("klick", **there)
                return
            # the user has dragged the figure
            if isinstance(text, str) and text.startswith(controls.PLACE):
                if (share := controls.read_place(text[len(controls.PLACE) :])) is not None:
                    report("klick", was="platz", wo=share)
                return
            if isinstance(text, str) and text.startswith(SIGNS):
                if (missing := read_signs(text[len(SIGNS) :])) is not None:
                    answer(-3, **missing)
                return
            if isinstance(text, str) and text.startswith(GRAPHICS):
                try:
                    data = read_rebuild(json.loads(text[len(GRAPHICS) :]))
                except (ValueError, AttributeError):
                    return
                if data is not None:
                    data.pop("mal", None)  # only the stage itself counts this (Rebuilds)
                    rebuilt(**data)
                return
            if isinstance(text, str) and text.startswith(REFLEX):
                try:
                    data = json.loads(text[len(REFLEX) :])
                except ValueError:
                    return
                if isinstance(data, dict) and not move.is_moving:
                    report(
                        "reflexkarte",
                        **{key: data[key] for key in ("eng", "wo", "schmal") if key in data},
                    )
                return
            if isinstance(text, str) and text.startswith(WHERE):
                if (
                    spot := read_where(text[len(WHERE) :], state["links"], state["oben"])
                ) is not None and not move.is_moving:
                    report("wo", x=spot[0], y=spot[1], r=spot[2])
                return
            if isinstance(text, str) and text.startswith(controls.TYPING):
                for hit in controls.read_areas(
                    text[len(controls.TYPING) :], state["links"], state["oben"], time.monotonic()
                )[0][:1]:
                    type_in(hit.action.get("kasten") or hit.box)
                return
            if not isinstance(text, str) or not text.startswith(STROKE_PREFIX):
                number = getattr(level, "value", level)
                if (
                    isinstance(text, str)
                    and isinstance(number, int)
                    and number >= 1
                    and "GPU stall" not in text
                    and len(reported) < 20
                    and text[:180] not in reported
                ):
                    # warnings and errors, each once: otherwise nobody would learn that something in
                    # the page did not work
                    reported.add(text[:180])
                    answer(-2, meldung=f"{text[:160]} (Zeile {line})")
                return
            try:
                data = json.loads(text[len(STROKE_PREFIX) :])
                points = [
                    pair
                    for pair in data["punkte"]
                    if isinstance(pair, list) and len(pair) == 2 and all(map(_is_number, pair))
                ][:MAX_POINTS]
                found = {
                    "art": "umkreis",
                    "punkte": to_screen(
                        points, state["links"], state["oben"], data.get("dpr", 1.0)
                    ),
                }
            except (ValueError, KeyError, TypeError):
                return
            if found["punkte"]:
                sys.stdout.write(json.dumps(found) + "\n")
                sys.stdout.flush()

    page_object = Page(image)
    image.setPage(page_object)

    def crashed(status: Any, code: Any) -> None:
        """The part of Chromium that draws the page is gone, and with it figure and board.

        The main program starts a new stage.
        """
        answer(
            -1,
            grund=f"Seite abgestürzt: {getattr(status, 'name', status)}, Code "
            f"{int(code) & 0xFFFFFFFF}",
        )
        # Qt can hang while clearing up if the page is gone already
        end = threading.Timer(3.0, os._exit, (3,))
        end.daemon = True
        end.start()
        app.quit()

    if (crash_signal := getattr(page_object, "renderProcessTerminated", None)) is not None:
        crash_signal.connect(crashed)
    page_object.setBackgroundColor(QColor(0, 0, 0, 0))
    try:
        from PySide6.QtWebEngineCore import QWebEngineSettings

        # nobody clicks here: otherwise Aurora's plop would stay silent (web/aurora_buehne.js)
        page_object.settings().setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False
        )
    except (ImportError, AttributeError):  # then it just stays silent
        pass
    waiting: list[dict] = []

    def report(kind: str, **fields: Any) -> None:
        sys.stdout.write(json.dumps({"art": kind, **fields}) + "\n")
        sys.stdout.flush()

    outbox = Outbox()
    if sys.platform == "win32":
        from ..desktop import windows
    taskbar = Taskbar(windows if sys.platform == "win32" else None)
    catcher = controls.ClickCatcher(
        lambda how, area: outbox.clicked.emit((how, area)),
        windows if sys.platform == "win32" else None,
        is_covered=lambda x, y: controls.lies_above(windows, state["hwnd"], x, y),
    )

    def foreign_drag() -> bool:
        """Is the user holding another window with the mouse, the app for example, and nothing of
        the stage?
        """
        return (
            sys.platform == "win32"
            and not catcher.is_holding()
            and getattr(windows, "is_dragging_window", bool)() is True
        )

    rebuilds = Rebuilds(lambda **fields: answer(-4, **fields))

    def rebuilt(was: str, wartete_s: float = 0.0, **mehr: Any) -> None:
        """For the log (REBUILDING): that is how one sees on the PC whether the stage rebuilt itself
        when another window flashed.
        """
        rebuilds.take(was, foreign_drag(), round(wartete_s * 1000), **mehr)

    def clicked(what: tuple) -> None:
        """A button was pressed or let go.

        The page shows it, the main program decides; only the input field is opened by the stage
        itself.
        """
        how, area = what
        action = area.action if area is not None else {}
        # bei: in the middle of a move the page would otherwise not learn where the user let go
        to_page(
            {
                "art": "finger",
                "wie": how,
                "tue": action,
                **({"bei": read_mouse()} if move.is_moving else {}),
            }
        )
        if how != "klick" or not action["was"]:
            return
        if action["was"] == "tippen" and action.get("kasten"):
            type_in(action["kasten"])
        elif action["was"] in ("tippen_ab", "tippen_zu"):
            if state["eingabe"] is not None:
                state["eingabe"].submit() if action["was"] == "tippen_ab" else state[
                    "eingabe"
                ].close_field()
        elif action["was"] not in controls.ONLY_PAGE:
            report("klick", **action)

    def type_in(box: Sequence[int]) -> None:
        def from_field(kind: str, **fields: Any) -> None:
            if kind == "eingabe":
                to_page({"art": "eingabe", "an": state["eingabe"].open})
            report(kind, **fields)

        if state["eingabe"] is None:
            state["eingabe"] = controls.build_input(
                windows if sys.platform == "win32" else None, from_field
            )
        state["eingabe"].open_at(box, state["ton"], state["hinweis"], state["schrift"])
        set_affinity()  # visible in video mode, otherwise on no photo, like the stage

    def look_for_catcher() -> None:
        """Tells the click catcher where the mouse is.

        If a button is nearby, the stage looks more often.
        """
        # if the user is dragging a foreign window, the click catcher does not listen along:
        # otherwise every movement of the mouse would first go through this process, and the window
        # would jerk
        if state["ort"] is not None:
            catcher.look(
                state["ort"],
                bool(catcher.areas)
                and not foreign_drag()
                and (sys.platform != "win32" or controls.pointer_is_visible(windows.user32)),
            )
        beat = (
            BEAT_DRAGGING_MS
            if catcher.is_holding()
            else BEAT_MS
            if pointer_shape.is_on or catcher.areas
            else BEAT_CALM_MS
        )
        if beat != state["takt"]:
            state["takt"] = beat
            clock.start(beat)

    def catcher_trial(command: dict) -> None:
        """Self-test: with x and y the trial begins, without them it answers what it saw, and
        whether the stage stayed click-through until then.
        """
        if sys.platform != "win32":
            answer(command.get("nr"), ok=False, grund="nur unter Windows")
        elif _is_number(command.get("x")) and _is_number(command.get("y")):
            x, y = int(command["x"]), int(command["y"])
            # exactly that would hold up a click by hand
            state["probe"], is_covered = (
                controls.CatcherTrial(windows, x, y),
                controls.lies_above(windows, state["hwnd"], x, y),
            )
            QTimer.singleShot(
                250,
                lambda: answer(
                    command.get("nr"),
                    **state["probe"].state(),
                    ok=True,
                    verdeckt=is_covered,
                    repariert=state["repariert"],
                ),
            )
        elif state["probe"] is not None:
            answer(
                command.get("nr"), **state["probe"].state(), ok=True, repariert=state["repariert"]
            )
            state["probe"].catcher.stop()
            state["probe"] = None

    def field_trial(command: dict) -> None:
        """Self-test: with kasten the input field opens there and moves into its area on the page at
        once, without it closes again. Both times: if it is open, does it have the keyboard, and
        where does it really lie (soll: where it would have to lie)?
        """
        if sys.platform != "win32":
            answer(command.get("nr"), ok=False, grund="nur unter Windows")
            return
        if command.get("kasten"):
            type_in([int(entry) for entry in command["kasten"]])
        elif state["eingabe"] is not None:
            state["eingabe"].close_field()
        else:
            answer(command.get("nr"), ok=False, grund="nie offen")
            return

        def say() -> None:
            field = state["eingabe"]
            x0, y0, wide, tall = window_rect(field) or (0, 0, 0, 0)
            answer(
                command.get("nr"),
                ok=True,
                offen=field.open,
                vorn=windows.user32.GetForegroundWindow() == int(field.winId()),
                kasten=[x0, y0, x0 + wide, y0 + tall],
                soll=field.box,
            )

        QTimer.singleShot(250, say)

    def stay_click_through() -> None:
        """With every look at the mouse: if the stage took it, no click would work on the PC any
        more. If that cannot be cured, the stage ends; the main program starts a new one.
        """
        before, state["hwnd"] = state["hwnd"], int(image.winId())
        # Qt made it anew: Windows then knows nothing about it any more, neither that it belongs on
        # no recording nor where it lies
        if before and before != state["hwnd"]:
            if state["huelle"]:
                cloak(True)
            set_affinity()
            if state["schirm"] is not None:
                put(dict(zip(("links", "oben", "breite", "hoehe"), state["schirm"], strict=False)))
            rebuilt("neues_fenster")
        how = controls.keep_click_through(windows.user32, state["hwnd"])
        if how == "wieder":
            rebuilt("stil")
            state["repariert"] += 1
            if state["repariert"] <= 3:  # otherwise it would fill the log
                answer(-2, meldung="Die Bühne nahm die Maus an, jetzt wieder durchklickbar")
        elif how:
            answer(-1, grund="Die Bühne liess sich nicht durchklickbar halten")
            image.hide()
            os._exit(4)

    def tell_taskbar(screen: tuple | None) -> None:
        try:
            says = (
                taskbar.look(screen, time.monotonic())
                if sys.platform == "win32" and state["bereit"]
                else None
            )
        # Windows does not say: then it lives as if there were no taskbar
        except (AttributeError, OSError):
            says = None
        if says is not None:
            to_page(says)

    def to_page(command: dict) -> None:
        image.page().runJavaScript(f"window.befehl({json.dumps(command)})")

    def set_affinity() -> bool:
        """Windows: excluded from recordings or not (Visibility.value).

        Returns whether Windows accepted it. Elsewhere there is no exclusion: False.
        """
        if sys.platform != "win32":
            return False
        from ..desktop import windows as w

        value = visibility.value
        hwnd = int(image.winId())
        # if it counts already, the window is left in peace
        ok = recording_state(w.user32, hwnd) == value
        if not ok:
            ok = bool(w.user32.SetWindowDisplayAffinity(hwnd, value))
            if foreign_drag():
                rebuilt("aufnahme")
        state["ausgenommen"] = ok and value == 0x11
        if (
            state["eingabe"] is not None
            and recording_state(w.user32, field := int(state["eingabe"].winId())) != value
        ):
            w.user32.SetWindowDisplayAffinity(field, value)
        return ok

    def cloak(is_on: bool) -> None:
        """Cloaked, the window exists as always, and the page paints into it, only Windows does not
        show it (DWMWA_CLOAK). So it is only seen once it is in place and the page is there. If
        Windows cannot do that, it is as without it.
        """
        if sys.platform != "win32":
            return
        import ctypes as C

        try:
            if (
                windows.dwmapi.DwmSetWindowAttribute(
                    C.c_void_p(int(image.winId())), 13, C.byref(C.c_int(is_on)), 4
                )
                == 0
            ):
                # otherwise: it was not cloaked, or it still is, and look_after tries again
                state["huelle"] = is_on
        except (AttributeError, OSError):
            pass

    def uncloak() -> None:
        if state["huelle"] and state["bereit"] and not move.is_moving:
            cloak(False)

    def frame_strip() -> Any:
        """One of the four narrow windows of the recording frame."""
        from PySide6.QtWidgets import QWidget

        hit = QWidget()
        hit.setWindowTitle("Morph Rand")
        hit.setWindowFlags(kind_)
        hit.setAttribute(Qt.WA_ShowWithoutActivating)
        hit.setStyleSheet(f"background:{COLOUR}")
        return hit

    recording_frame = (
        RecordingFrame(frame_strip, windows.user32, controls.keep_click_through)
        if sys.platform == "win32"
        else None
    )

    def place_frame() -> bool:
        """In video mode around the screen on which the stage lies, otherwise away."""
        return recording_frame is not None and recording_frame.put_around(
            state["schirm"] if visibility.video else None
        )

    def wait_for_frames(count: int = 2) -> bool:
        """Waits until Windows has finished putting n frames together (DwmFlush): only then the new
        affinity counts for photos.
        """
        import ctypes as C

        flush = C.WinDLL("dwmapi").DwmFlush
        flush.argtypes, flush.restype = [], C.c_long
        return all(flush() == 0 for _ in range(count))

    def answer(number: object, **fields: Any) -> None:
        if isinstance(number, int) and not isinstance(number, bool):
            sys.stdout.write(json.dumps({"art": "antwort", "nr": number, **fields}) + "\n")
            sys.stdout.flush()

    def window_rect(window: Any = image) -> tuple[int, int, int, int] | None:
        """Where the window really is (left, top, width, height); None if Windows does not say."""
        from ..desktop import windows as w

        try:
            rect = w.RECT()
            return (
                (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
                if w.user32.GetWindowRect(int(window.winId()), w.ctypes.byref(rect))
                else None
            )
        except (AttributeError, OSError):
            return None

    def is_there(command: dict) -> bool:
        return sys.platform != "win32" or window_rect() in (area(command), None)

    def area(command: dict) -> tuple[int, int, int, int]:
        """One pixel shorter than the screen, otherwise Windows takes the stage for a fullscreen
        game.
        """
        return (
            int(command["links"]),
            int(command["oben"]),
            int(command["breite"]),
            int(command["hoehe"]) - 1,
        )

    def curtain(command: dict) -> None:
        """Video mode (video_mode.py): "videomodus" on/off, "verbergen" before a photo
        (with an answer only once the stage is really excluded), "zeigen" after it.
        """
        kind = command.get("art")
        if kind == "videomodus":
            visibility.video_mode(bool(command.get("an")))
            if sys.platform != "win32":  # off: nothing to do; on: only works under Windows
                answer(
                    command.get("nr"),
                    ok=not visibility.video,
                    **({"grund": "nur unter Windows"} if visibility.video else {}),
                )
                return
            ok = set_affinity() and (visibility.video or wait_for_frames())
            answer(
                command.get("nr"),
                ok=ok,
                rand=place_frame(),
                **({} if ok else {"grund": "SetWindowDisplayAffinity"}),
            )
        elif kind == "verbergen":
            visibility.hide(True)
            if sys.platform != "win32":
                answer(command.get("nr"), ok=False, grund="nur unter Windows")
                return
            ok = set_affinity() and state["ausgenommen"] and wait_for_frames()
            answer(command.get("nr"), ok=bool(ok), **({} if ok else {"grund": "nicht ausgenommen"}))
        elif kind == "zeigen":
            visibility.hide(False)
            if sys.platform == "win32":
                set_affinity()

    def hand_over_picture(data: dict) -> None:
        """The picture of the drawings for the main program (desktop/stage_picture.py), rendered
        once more for it alone: nothing about the window changes.
        """
        left, top, right, bottom = data["kasten"]
        scale = image.devicePixelRatioF()
        part = QRect(
            round((left - state["links"]) / scale),
            round((top - state["oben"]) / scale),
            round((right - left) / scale),
            round((bottom - top) / scale),
        )
        buffer = QBuffer()
        buffer.open(QBuffer.OpenModeFlag.WriteOnly)
        ok = image.grab(part).save(buffer, "PNG")
        to_page({"art": "foto", "fertig": True})
        answer(
            data["nr"],
            ok=ok,
            kasten=data["kasten"],
            farbe=data["farbe"],
            bild=base64.b64encode(buffer.data().data()).decode("ascii"),
        )

    def from_page(text: str) -> None:
        """The page has finished drawing, or it has made room for the picture of the drawings."""
        data = read_page_answer(text, state["links"], state["oben"])
        if data is None:
            return
        # Only what the page painted is empty. Until Windows shows it, one pass of Qt and one frame
        # go by: before that the old picture would lie over there for a moment
        if data["von"] == "umzug" and sys.platform == "win32":

            def shown() -> None:
                wait_for_frames(1)
                move.answer(data["nr"])

            QTimer.singleShot(16, shown)
            return
        if data["von"] in ("umzug", "passt"):
            # ok False: the page itself waited in vain for the new size
            move.answer(data["nr"], "" if data["ok"] else data["von"])
            return
        if data["von"] == "sichtbar":
            uncloak()
            return
        ok = data["ok"]
        if ok and data["von"] == "foto":
            # what stepped aside is only gone once Qt has fetched the picture from the page
            QTimer.singleShot(PICTURE_SETTLES_MS, lambda: hand_over_picture(data))
            return
        if ok and data["von"] == "decke":
            # the input field is a window of its own
            if (field := state["eingabe"]) is not None and field.open and sys.platform == "win32":
                x0, y0, wide, tall = window_rect(field) or (state["links"], state["oben"], 0, 0)
                data["decke"].append(["eingabe", x0, y0, x0 + wide, y0 + tall])
            if data.pop("ruhig", False) and sys.platform == "win32":
                wait_for_frames(1)  # what the page painted can now be seen as well
            answer(data["nr"], ok=True, decke=data["decke"])
            return
        answer(
            data["nr"],
            **{key: entry for key, entry in data.items() if key == "grund"},
            ok=bool(ok),
        )

    def put(command: dict) -> None:
        """Puts the window on a monitor in real pixels, topmost.

        If it moves, it is cloaked meanwhile (until arrival).
        """
        state["links"], state["oben"], before = (
            int(command["links"]),
            int(command["oben"]),
            state["schirm"],
        )
        state["schirm"] = tuple(int(command[key]) for key in ("links", "oben", "breite", "hoehe"))
        place_frame()
        if sys.platform == "win32":
            from ..desktop import windows as w

            if before not in (None, state["schirm"]):
                cloak(True)
            hwnd, wanted = int(image.winId()), area(command)
            if not set_firmly(
                lambda: w.user32.SetWindowPos(hwnd, w.H(-1), *wanted, 0x0050), window_rect, wanted
            ):
                print(
                    "BUEHNE: Windows legt das Fenster nicht genau auf den Bildschirm",
                    file=sys.stderr,
                    flush=True,
                )
                rebuilt("lage", soll=wanted, ist=window_rect(), liegt=False)
            if not set_affinity():
                print(
                    "BUEHNE: Das Fenster lässt sich nicht von Bildschirmfotos ausnehmen",
                    file=sys.stderr,
                    flush=True,
                )
            # otherwise the stage would lie over what the user is writing right now
            if (field := state["eingabe"]) is not None and field.open:
                field.raise_()
            if before not in (None, state["schirm"]):
                rebuilt("umzug", move.waited_s)
        else:
            image.setGeometry(
                command["links"], command["oben"], command["breite"], command["hoehe"]
            )

    def arrival(command: dict) -> None:
        """Like to_page.

        Before "schirm" comes where the mouse is now: during the move the page did not learn it, and
        what the user is dragging is to lie under it at once. And for Aurora, where the taskbar
        begins here and whether a film is running: said earlier, the new front would also count for
        the old screen while waiting for the user's hand, and Aurora would appear there.
        """
        if command.get("art") == "schirm" and state["maus"] is not None:
            state["ort"] = read_mouse()
            state["maus"] = (state["ort"], state["maus"][1])
            to_page({"art": "maus", "x": state["ort"][0], "y": state["ort"][1], **state["maus"][1]})
        if command.get("art") == "schirm":
            taskbar.renew()
            tell_taskbar(state["schirm"])
        to_page(command)
        if command.get("art") == "schirm" and state["huelle"]:
            to_page({"art": "sichtbar", "nr": 0})
            QTimer.singleShot(CLOAK_MS, uncloak)

    def ask_for_picture(command: dict) -> None:
        if not state["bereit"]:
            answer(command.get("nr"), ok=False, grund="lädt noch")
            return
        if part := command.get("kasten"):  # for the page from the corner of the stage
            corner = (state["links"], state["oben"]) * 2
            part = [value - start for value, start in zip(part, corner, strict=True)]
        to_page({**command, "kasten": part})

    # a card never waits: its time to think is running already
    move = Move(
        put,
        is_there,
        arrival,
        lambda seconds, action: QTimer.singleShot(round(seconds * 1000), action),
        lambda: not state["karte"] and foreign_drag(),
    )
    move.too_late = lambda at_step: rebuilt("frist", bei=at_step)

    def accept(line: str) -> None:
        try:
            command = json.loads(line)
        except ValueError:
            return
        if not isinstance(command, dict):
            return
        if command.get("art") in ("videomodus", "verbergen", "zeigen"):
            curtain(command)  # at once, even before the page is loaded
            return
        if command.get("art") == "foto":
            # if it is moving right now, nothing could be seen yet
            move.then(lambda: ask_for_picture(command), is_urgent=True)
            return
        if command.get("art") in ("karte", "karte_weg"):
            state["karte"] = command["art"] == "karte"
        if command.get("art") == "tafel":
            state["ton"] = str(command.get("ton"))
        if command.get("art") == "bedienung" and _is_number(command.get("schrift")):
            state["schrift"] = min(max(float(command["schrift"]), 1.0), 1.3)
        if command.get("art") == "skin":
            taskbar.is_on = command.get("wer") == "aurora"
            taskbar.renew()
        if command.get("art") == "lauscht":
            state["hinweis"] = str((command.get("worte") or {}).get("platzhalter") or "")
        # only with the skin around the mouse pointer it asks more often for the mouse and for its
        # shape
        if command.get("art") == "zeiger" and "an" in command:
            pointer_shape.is_on = bool(command["an"])
            look_for_catcher()
        if command.get("art") == "messen":
            move.then(lambda: measure(command), is_urgent=True)
            return
        # where it paints (underneath.py): in the middle of a move nobody knows
        if command.get("art") == "decke" and (move.is_moving or not state["bereit"]):
            answer(command.get("nr"), ok=False, grund=IS_MOVING if state["bereit"] else "lädt noch")
            return
        if command.get("art") in ("fangprobe", "feldprobe"):
            (catcher_trial if command["art"] == "fangprobe" else field_trial)(command)
            return
        if command.get("art") == "puls":
            now = time.monotonic()
            answer(
                command.get("nr"),
                ok=True,
                geladen=state["bereit"],
                ausfall=dict(dropouts),
                **{
                    f"{key}_s": round(now - since, 1) if since is not None else 0
                    for key, since in pulse.items()
                },
            )
            dropouts.update(bilder=0, ms=0, weg=0)
            return
        if state["bereit"]:
            show(command)
        else:
            # the window is in the right place already when the page is loaded
            if command.get("art") == "schirm":
                put(command)
            waiting.append(command)

    def show(command: dict) -> None:
        if command.get("art") == "schirm":
            move.screen(command)
        else:
            # only a question of the main program has a number (Stage.ask)
            move.then(
                lambda: to_page(command),
                str(command.get("art")),
                is_urgent=isinstance(command.get("nr"), int)
                or command.get("art") in ("karte", "anhalten"),
            )

    def measure(command: dict) -> None:
        """ "messen" for the self-test: count for ms, then answer.

        With ms 0 the answer only means: the page stands.
        """
        if not state["bereit"]:
            answer(command.get("nr"), ok=False, grund="lädt noch")
            return
        duration = min(max(int(command.get("ms") or 0), 0), 10_000)
        page_shown = image.page()
        page_shown.runJavaScript(MEASURE.replace("DAUER", str(duration)))

        def take_answer(text: Any) -> None:
            good = isinstance(text, str) and text.startswith("{")
            answer(
                command.get("nr"),
                ok=good,
                **({"messung": json.loads(text)} if good else {"grund": "die Seite sagt nichts"}),
            )

        def fetch() -> None:
            question = "JSON.stringify(window.messung || null)"
            try:
                page_shown.runJavaScript(question, 0, take_answer)
            except TypeError:  # older versions of PySide6 do not know the world (0) at this place
                page_shown.runJavaScript(question, take_answer)

        QTimer.singleShot(duration + 120, fetch)

    def loaded(ok: bool) -> None:
        state["bereit"] = ok
        if ok:
            answer(0, geladen=True, **versions())
        for command in waiting:
            show(command)
        waiting.clear()

    def read_mouse() -> tuple[int, int]:
        if sys.platform != "win32":
            return QCursor.pos().x(), QCursor.pos().y()
        from ..desktop import windows as w

        point = w.POINT()
        w.user32.GetCursorPos(w.ctypes.byref(point))
        return point.x, point.y

    def mouse() -> None:
        place = read_mouse()
        if recording_frame is not None:
            recording_frame.check()
        if sys.platform == "win32":
            stay_click_through()
        state["ort"] = place
        look_for_catcher()
        if not move.is_moving:
            tell_taskbar(state["schirm"])
        shape = pointer_shape.read()  # empty as long as [buehne] zeiger is off
        if state["bereit"] and not move.is_moving and (place, shape) != state["maus"]:
            state["maus"] = (place, shape)
            to_page({"art": "maus", "x": place[0], "y": place[1], **shape})

    outbox.line_came.connect(accept)
    outbox.clicked.connect(clicked)
    outbox.input_ended.connect(app.quit)  # main program gone: window gone too

    def read_input() -> None:
        for line in sys.stdin:
            outbox.line_came.emit(line)
        outbox.input_ended.emit()

    sys.stdin.reconfigure(  # type: ignore[union-attr]
        encoding="utf-8"
    )
    clock = QTimer()
    clock.timeout.connect(mouse)
    look_for_catcher()

    def still_in_place() -> None:
        """Windows also moves windows by itself: when a screen wakes up, comes or goes.

        If its screen still exists like this, the stage comes back. Otherwise the main program says
        where to; and if Windows insists, the stage does not ask again every three seconds.
        """
        if (
            sys.platform != "win32"
            or state["schirm"] is None
            or not state["bereit"]
            or move.is_moving
            or foreign_drag()
        ):
            return
        left, top, width, height = state["schirm"]
        wanted, actual = (left, top, width, height - 1), window_rect()
        if actual == wanted:
            state["lage"] = None
        if actual in (wanted, None, state["lage"]) or not any(
            tuple(one["bereich"]) == (left, top, left + width, top + height)
            for one in windows.monitors()
        ):
            return
        put(dict(zip(("links", "oben", "breite", "hoehe"), state["schirm"], strict=False)))
        now = window_rect()
        state["lage"] = now if now != wanted else None
        if now == wanted:  # otherwise it stands there already (put)
            rebuilt("lage", soll=wanted, ist=actual, liegt=True)

    def look_after() -> None:
        """Every three seconds: is the page still moving, and has it not stayed empty by accident
        (move, photo)?
        """
        now = time.monotonic()
        # the PC was asleep: from here on everything counts anew
        if now - looked[0] > Stage.SLEPT_S:
            pulse.update({key: now for key, since in pulse.items() if since is not None})
        looked[0] = now
        rebuilds.catch_up()
        pulse["zieht"] = (pulse["zieht"] or now) if move.is_moving else None

        def take_answer(text: Any) -> None:
            try:
                data = json.loads(text)
            except (ValueError, TypeError):
                return
            pulse["seite"] = None
            if isinstance(counts := data.get("ausfall"), dict) and all(
                _is_number(counts.get(key)) for key in dropouts
            ):
                dropouts.update(
                    bilder=dropouts["bilder"] + int(counts["bilder"]),
                    ms=max(dropouts["ms"], int(counts["ms"])),
                    weg=dropouts["weg"] + int(counts["weg"]),
                )
            empty = data.get("leer") or data.get("foto") or not data.get("figur")
            pulse["leer"] = (
                (pulse["leer"] or time.monotonic()) if empty and not move.is_moving else None
            )

        if not state["bereit"]:
            return
        # only an open question counts: if this clock does not get its turn under load, that does
        # not look like hanging
        pulse["seite"] = pulse["seite"] or now
        try:
            image.page().runJavaScript(PULSE, 0, take_answer)
        except TypeError:  # like with "messen"
            image.page().runJavaScript(PULSE, take_answer)

    guard = QTimer()
    # uncloak: in case a "schirm" never came or Windows did not give it up the first time
    for action in (look_after, uncloak, still_in_place):
        guard.timeout.connect(action)
    guard.start(3000)
    image.loadFinished.connect(loaded)
    image.setHtml(page(os.environ.get("DIRIGENT_3D", "")))

    def before_seen() -> None:
        """Before it is seen for the first time: on no recording, and cloaked until it is in place
        and the page is there.
        """
        if sys.platform == "win32" and state["hwnd"] != int(image.winId()):
            state["hwnd"] = int(image.winId())
            cloak(True)
            set_affinity()

    before_seen()
    image.show()
    before_seen()  # Qt can build it anew while showing it
    threading.Thread(target=read_input, daemon=True).start()
    return app.exec()


def versions() -> dict:
    """Which Qt and which Chromium in it: an error can come or go with a new version."""
    try:
        import PySide6
        from PySide6.QtWebEngineCore import qWebEngineChromiumVersion

        return {"qt": str(PySide6.__version__), "chromium": str(qWebEngineChromiumVersion())}
    except (ImportError, AttributeError):
        return {}


def crash_trace(name: str = "absturz_buehne.txt") -> None:
    """If a library takes the process down, this file says where it happened (crash_log.py).

    Also for the app.
    """
    from ..common.configuration import data_folder
    from ..common.crash_log import enable

    with contextlib.suppress(OSError):
        enable(data_folder() / name)


def report_number() -> None:
    """First of all, even before Qt loads: its own process number (see Stage.pid)."""
    print(json.dumps({"art": "antwort", "nr": 0, "pid": os.getpid()}), flush=True)


if __name__ == "__main__":
    report_number()
    sys.exit(main())
