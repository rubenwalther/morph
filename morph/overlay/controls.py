"""Everything also works with the mouse: Send and No on the card, the cross at board, note, sentence
and mark, moving the board and dragging it larger, the three drops at the figure (settings or
stop, typing, microphone), dragging the figure itself away.

The stage takes no mouse for this, it always stays completely click-through (keep_click_through).
Instead the page reports where there are buttons right now (web/bedienung.js, "FLAECHEN:"), and only
as long as the mouse is near them or a card is waiting, the click catcher listens along to the left
mouse button through Windows (WH_MOUSE_LL, as with circling). If a click hits a button, it belongs
to Morph; every other one goes through. Because no window is clicked, the program in front keeps the
focus.

If a stage that takes the mouse ever stood still, nobody could get at their PC any more. Here that
cannot happen:

- An area is at most as large as a button, all together like a few of them (AT_MOST, SUM). What is
  larger does not count.
- Of a board only the piece around the mouse counts, likewise of card, sentence and helpers
  ("nichts"): a click on it is not to hit the window underneath unnoticed. If sentence or helpers
  open under the mouse, the clicks go on passing through until it was away once: Morph does not lie
  down over the work. The board closes at its cross even if the main program no longer answers.
- It only counts as long as the page reports it again and again (COUNTS_S). If the page hangs or
  crashes, every click goes through again at once.
- If the process ends, Windows takes the hook away. If it hangs, Windows passes over it after one
  second at the latest.

A yes (also "Nicht mehr fragen", which changes the setting afterwards) only comes from the user's
own hand: Windows says for every click whether it came from the mouse or was fed in by a program.
Fed in ones, so also every click of Morph itself, go through as if there were no button. On the card
it counts like the talk key, for exactly this card (Stage.on_card) and only once the card has stood
for a moment (REIF in bedienung.js): otherwise a click meant for a window would hit the card that
has just opened there.

On the collection card (collection_card.py, web/sammelkarte/bruecke.js) in addition: "posten", an
entry goes out or in again; "sammel", what the page does alone (opening, paging on); "zurueck", the
button "Rückgängig" afterwards.

Messages: page to stage {"f": [{"tue": {"was": "ja", "karte": 3}, "k": [l, o, r, u], "in": ms}],
"dpr": 1.25, "immer": true}; stage to main program {"art": "klick", "was": "ja", "karte": 3},
{"art": "eingabe", "offen": true} (with "verwehrt": Windows did not let the field come to the front)
and {"art": "getippt", "text": "..."}.

If the user has dragged a board (the page moves it itself), the page says at the end where it
stands: TAFEL:{"nr": "f3", "k": [l, o, r, u], "dpr": 1.25}, to the main program as a click "gelegt"
with "id" and "kasten" in real pixels.

If the user has dragged the figure, PLATZ:[0.25, 0.67] comes, its place as a share of the screen, to
the main program as a click "platz" with "wo".

If the user drags it or a board over the edge onto the next screen: HINUEBER:{"was": "figur", "bei":
[x, y]}, the mouse in real pixels, to the main program as a click "hinueber". That fetches the stage
there (screens.BoardPlace.over_there) while the user is still holding.
"""

from __future__ import annotations

import ctypes as C
import json
import math
import os
import queue
import re
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

from ..app import app_link
from ..common import configuration
from ..common.configuration import PACKAGE, data_folder
from ..common.texts import TEXTS, T, base_language

AREAS, BOARD, PLACE = "FLAECHEN:", "TAFEL:", "PLATZ:"
OVER_THERE = "HINUEBER:"
# the mouse is on a board: how what is on it arranges itself, in case the user drags at the corner
# in a moment
ARRANGEMENT = "EINTEILUNG:"
# the user said they would rather type: where the field belongs, written like FLAECHEN
TYPING = "EINTIPPEN:"
WHAT = frozenset(
    {
        "ja",
        "nein",
        "nichtmehr",
        "figur",
        "halt",
        "mikro",
        "tippen",
        "tippen_ab",
        "tippen_zu",
        "einstellungen",
        "tafel",
        "zettel",
        "blase",
        "marke",
        "chips",
        "stoppuhr",
        "fertig",
        "zieh",
        "gelegt",
        "einteilen",
        "platz",
        "posten",
        "sammel",
        "zurueck",
        "schau_zu",
        "hervor",
        "figur_weg",
        "pille",
        "reflexzug",
        "hinueber",
        "nichts",
    }
)
# the page does this alone; "nichts": the click hit an area that covers, but no button
ONLY_PAGE = frozenset({"figur", "chips", "zieh", "sammel", "pille", "reflexzug", "nichts"})
# with this the user allows something: here a click only counts if it surely comes from their hand
# and was meant for this card
AGREEING = frozenset({"ja", "nichtmehr"})
# page pixels: width and height of an area, all together (about three percent of a screen), and how
# many
AT_MOST, SUM, COUNT = (260, 100), 60_000, 24


@dataclass(frozen=True)
class Area:
    action: dict
    box: tuple[int, int, int, int]  # real pixels
    # before that it has not stood there long enough: a click still goes through
    from_then: float = 0.0
    is_round: bool = False

    def hits(self, x: int, y: int) -> bool:
        left, top, right, bottom = self.box
        if not (left <= x < right and top <= y < bottom):
            return False
        return (
            not self.is_round
            or ((x - (left + right) / 2) / ((right - left) / 2)) ** 2
            + ((y - (top + bottom) / 2) / ((bottom - top) / 2)) ** 2
            <= 1
        )

    def distance(self, x: int, y: int) -> float:
        left, top, right, bottom = self.box
        return math.hypot(max(left - x, 0, x - right), max(top - y, 0, y - bottom))


def _is_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
        and abs(value) < 1e6
    )


def _shares(where: object) -> list[float] | None:
    """A place as a share of the screen, across and down.

    Like this it exists on every one, also on a smaller one and if one is missing.
    """
    return (
        [round(float(value), 4) for value in where]
        if isinstance(where, list)
        and len(where) == 2
        and all(_is_number(value) and 0 <= value <= 1 for value in where)
        else None
    )


def read_place(text: str) -> list[float] | None:
    try:
        return _shares(json.loads(text))
    except ValueError:
        return None


def _clean(action: Any) -> dict | None:
    """What a button is to do, only known fields. None: no button."""
    if not isinstance(action, dict) or action.get("was") not in WHAT:
        return None
    found = {"was": action["was"]}
    if isinstance(action.get("karte"), int) and not isinstance(action["karte"], bool):
        found["karte"] = action["karte"]
    found |= {box: action[box][:80] for box in ("id", "name") if isinstance(action.get(box), str)}
    if isinstance(action.get("nrn"), list):
        found["nrn"] = [number for number in action["nrn"] if isinstance(number, str)][:300]
    if (
        isinstance(box := action.get("kasten"), list)
        and len(box) == 4
        and all(map(_is_number, box))
    ):
        found["kasten"] = box
    if (where := _shares(action.get("wo"))) is not None:
        found["wo"] = where
    if (plan := _read_plan(action.get("plan"))) is not None:
        found["plan"] = plan
    if isinstance(at := action.get("bei"), list) and len(at) == 2 and all(map(_is_number, at)):
        found["bei"] = [round(value) for value in at]
    return found


def _read_plan(plan: object) -> list | None:
    """After which plan the page has arranged what is on a board, and with which factor
    (board_arrangement.py).
    """
    return (
        [int(plan[0]), float(plan[1])]
        if isinstance(plan, list)
        and len(plan) == 2
        and all(map(_is_number, plan))
        and 0 <= plan[0] < 100
        and 0 < plan[1] < 10
        else None
    )


def read_areas(text: str, left: int, top: int, now: float) -> tuple[list[Area], bool]:
    """What the page reports, in real pixels, and whether a card is waiting.

    If something is wrong, nothing counts: then every click goes through.
    """
    try:
        data = json.loads(text)
        dpr, found, total = data["dpr"], [], 0.0
        if not _is_number(dpr) or not 0.25 <= dpr <= 8 or len(data["f"]) > COUNT:
            return [], False
        for entry in data["f"]:
            (x0, y0, x1, y1), action, wait = entry["k"], _clean(entry["tue"]), entry.get("in", 0)
            if (
                action is None
                or not all(map(_is_number, (x0, y0, x1, y1, wait)))
                or not (0 < x1 - x0 <= AT_MOST[0] and 0 < y1 - y0 <= AT_MOST[1])
            ):
                return [], False
            total += (x1 - x0) * (y1 - y0)
            if "kasten" in action:
                action["kasten"] = [
                    left + round(action["kasten"][0] * dpr),
                    top + round(action["kasten"][1] * dpr),
                    left + round(action["kasten"][2] * dpr),
                    top + round(action["kasten"][3] * dpr),
                ]
            found.append(
                Area(
                    action,
                    (
                        left + round(x0 * dpr),
                        top + round(y0 * dpr),
                        left + round(x1 * dpr),
                        top + round(y1 * dpr),
                    ),
                    now + max(wait, 0) / 1000,
                    entry.get("rund") is True,
                )
            )
    except (ValueError, TypeError, KeyError, AttributeError):
        return [], False
    return (found, bool(data.get("immer")) and bool(found)) if total <= SUM else ([], False)


def read_placed(text: str, left: int, top: int) -> dict | None:
    """Where the user has dragged a board, as a click for the main program. None: nonsense."""
    try:
        data = json.loads(text)
        number, corners, dpr = data["nr"], data["k"], data["dpr"]
        if (
            not isinstance(number, str)
            or not isinstance(corners, list)
            or len(corners) != 4
            or not all(map(_is_number, (*corners, dpr)))
            or not 0.25 <= dpr <= 8
            or not (corners[2] - corners[0] > 20 and corners[3] - corners[1] > 20)
        ):
            return None
    except (ValueError, TypeError, KeyError):
        return None
    plan = _read_plan(data.get("plan"))
    return {
        "was": "gelegt",
        "id": number[:80],
        "kasten": [
            left + round(corners[0] * dpr),
            top + round(corners[1] * dpr),
            left + round(corners[2] * dpr),
            top + round(corners[3] * dpr),
        ],
        **({"plan": plan} if plan else {}),
        **({"bei": [left, top]} if data.get("drueben") is True else {}),
    }


def read_over_there(text: str) -> dict | None:
    """The user is dragging the figure or a board over the edge: what, and where the mouse is (real
    pixels), as a click for the main program.
    """
    try:
        data = json.loads(text)
        what, at = data["was"], data["bei"]
    except (ValueError, TypeError, KeyError):
        return None
    return (
        {"was": "hinueber", "id": what, "bei": [round(value) for value in at]}
        if what in ("figur", "tafel")
        and isinstance(at, list)
        and len(at) == 2
        and all(map(_is_number, at))
        else None
    )


def read_arrangement(text: str) -> dict | None:
    try:
        number = json.loads(text)["nr"]
    except (ValueError, TypeError, KeyError):
        return None
    return {"was": "einteilen", "id": number[:80]} if isinstance(number, str) else None


class ClickCatcher:
    """Listens along to the left mouse button as long as there is a reason. event is pure logic;
    Windows only stands in _loop.

    report(how, area): "unten", "klick" (let go on the same button), "los" (beside it), "blind" and
    "sieht". Comes from the thread of the hook and has to return at once: the mouse stands still
    that long.
    """

    DOWN, UP, MOVED = 0x0201, 0x0202, 0x0200
    # this long a report of the page counts (it comes anew every 0.3 s); and this long after it a
    # pressed button still does
    COUNTS_S, HOLDS_S = 1.2, 5.0
    NEAR = 160  # real pixels: from here on it listens along
    # the second click of a double click: still belongs to the first one, but does nothing
    DOUBLE_S, DOUBLE_PX = 0.4, 14
    # if the yes opened under the resting mouse, or the user was just clicking into the window
    # underneath there: this long their next click is still meant for the window, unless they move
    # the mouse
    RESTS_S = 1.5
    # this long after a mouse movement that was fed in, a yes is no yes: then somebody has put the
    # mouse on the button for them
    FED_IN_S = 0.7
    # this many looks at which the mouse moves and the hook sees nothing (window with more rights);
    # then a pause
    BLIND_AFTER, AGAIN_S = 5, 3.0

    def __init__(
        self,
        report: Callable[[str, Any], object],
        windows: Any = None,
        clock: Callable[[], float] = time.monotonic,
        is_covered: Callable[[int, int], object] = lambda x, y: False,
    ) -> None:
        """is_covered(x, y): is a menu or a window lying over the stage there?

        Then the user sees that and means that.
        """
        self.report, self.windows, self.clock, self.is_covered = report, windows, clock, is_covered
        self.areas: tuple[Area, ...] = ()
        self._always, self._when = False, -1e9
        self._pressed: Area | None = None
        # the last click on a button; the last movement that was fed in
        self._last, self._fed_in = (-1e9, 0, 0), -1e9
        # which yes stands there right now; where the mouse rests meanwhile, and until when a click
        # there is not meant for it
        self._yes: list[dict] = []
        self._rests: tuple[float, float, float] = (0, 0, -1e9)
        # as long as it is listening along; a new run replaces the old one
        self._run: object | None = None
        self._place: tuple[int, int] | None = None
        self._seen, self._mute_until, self.blind, self._again_from = 0, 0, False, -1e9
        self._look_at = 0

    # -- from the stage (thread of Qt) ------------------------------------------------------------
    def set_areas(self, areas: Iterable[Area], always: bool = False) -> None:
        self.areas, self._always, self._when = tuple(areas), always, self.clock()
        yes = [area for area in self.areas if area.action["was"] in AGREEING]
        if self._place is not None and any(
            area.action not in self._yes and area.hits(*self._place) for area in yes
        ):
            self._rests = (*self._place, self._when + self.RESTS_S)
        self._yes = [area.action for area in yes]

    def is_holding(self) -> bool:
        """Is the user holding a button, the figure or a board right now?

        Then the stage looks for the mouse more often.
        """
        return self._pressed is not None

    def _is_needed(self) -> bool:
        # a click belongs to Morph until it is let go, otherwise the window underneath would only
        # see half of it
        if self._pressed is not None:
            return self.clock() - self._when < self.HOLDS_S
        if not self.areas or self.clock() - self._when > self.COUNTS_S or self._place is None:
            return False
        return self._always or any(area.distance(*self._place) <= self.NEAR for area in self.areas)

    def look(self, place: tuple[int, int], visible: bool = True) -> None:
        """Every few hundredths of a second: where the mouse is, and whether its pointer can be
        seen. In a game or under the finger it is there and yet not meant.
        """
        moved, self._place = place != self._place, place
        wanted = (visible or self._pressed is not None) and self._is_needed()
        if not wanted:
            self.stop()
        elif self._run is None:
            if self.clock() >= self._again_from:
                self._mute_until, self._look_at = 0, self._seen
                self._start()
        else:
            self._mute_until = (
                self._mute_until + 1
                if moved and self._seen == self._look_at
                else 0
                if self._seen != self._look_at
                else self._mute_until
            )
            self._look_at = self._seen
            if self._mute_until >= self.BLIND_AFTER:
                self._go_blind()

    def _go_blind(self) -> None:
        self._again_from = self.clock() + self.AGAIN_S
        self.stop()
        if not self.blind:
            self.blind = True
            self.report("blind", None)

    def stop(self) -> None:
        # the loop sees it after the next event or its clock and takes the hook away
        self._run, area, self._pressed = None, self._pressed, None
        if area is not None:  # otherwise the figure would go on hanging at the mouse
            self.report("los", area)

    # -- from the hook ----------------------------------------------------------------------------
    def event(self, message: int, x: int, y: int, is_real: bool) -> bool:
        """True: the click belongs to Morph and reaches no window.

        is_real: from the mouse, not fed in by a program.
        """
        now = self.clock()
        self._seen += 1
        if self.blind:
            self.blind = False
            self.report("sieht", None)
        if not is_real:  # Morph's own hand or another program: never a press of a button
            self._fed_in = now
            return False
        if message == self.UP:
            area, self._pressed = self._pressed, None
            if area is None:
                return False
            # the figure can have gone along with the mouse in the meantime
            here = next((pressed for pressed in self.areas if pressed.action == area.action), area)
            # not after the swallowed second click: otherwise none would arrive any more when
            # clicking on briskly
            if area.action["was"]:
                self._last = (now, x, y)
            self.report(
                "klick"
                if here.hits(x, y)
                and not (area.action["was"] in AGREEING and now - self._fed_in < self.FED_IN_S)
                else "los",
                area,
            )
            return True
        if message != self.DOWN:
            return False  # movements always go through, otherwise the pointer would stand still
        when, down_x, down_y = self._last
        if now - when < self.DOUBLE_S and max(abs(x - down_x), abs(y - down_y)) <= self.DOUBLE_PX:
            self._pressed = Area({"was": ""}, (0, 0, 1, 1))
            return True
        if now - self._when > self.COUNTS_S:
            return False
        area = next((area for area in self.areas if area.hits(x, y)), None)
        if area is None or self.is_covered(x, y):
            return False
        if (
            now < area.from_then
            or area.action["was"] in AGREEING
            and self._rests[:2] == (x, y)
            and now < self._rests[2]
        ):
            # the user goes on clicking in time at the same spot
            self._rests = (x, y, now + self.RESTS_S)
            return False
        self._pressed = area
        self.report("unten", area)
        return True

    # -- Windows ----------------------------------------------------------------------------------
    def _start(self) -> None:
        run = self._run = object()
        threading.Thread(target=self._loop, args=(run,), daemon=True).start()

    def _loop(self, run: object) -> None:
        """A hook needs a thread of its own with a message loop.

        Every 0.2 s it looks itself whether it is still needed: also when Qt is hanging.
        """
        windows = self.windows
        if windows is None:
            return
        user32 = windows.user32
        try:
            user32.SetTimer.restype, user32.SetTimer.argtypes = (
                C.c_size_t,
                [C.c_void_p, C.c_size_t, C.c_uint, C.c_void_p],
            )
            user32.KillTimer.restype, user32.KillTimer.argtypes = C.c_int, [C.c_void_p, C.c_size_t]

            def callback(code: int, wparam: int, lparam: int) -> int:
                if code == 0 and self._run is run:
                    try:
                        i = C.cast(lparam, C.POINTER(windows.MSLLHOOKSTRUCT)).contents
                        # LLMHF_INJECTED, LLMHF_LOWER_IL_INJECTED
                        if self.event(wparam, i.pt.x, i.pt.y, not i.flags & 3):
                            return 1
                    except Exception:  # noqa: BLE001  in doubt the click goes through
                        pass
                return user32.CallNextHookEx(None, code, wparam, lparam)

            proc = windows.HOOKPROC(callback)  # keep the reference, otherwise Python clears it away
            hook = user32.SetWindowsHookExW(14, proc, windows.kernel32.GetModuleHandleW(None), 0)
        except (AttributeError, OSError):
            hook = None
        # Windows or a protection program does not allow it: then there are no buttons, everything
        # else works
        if not hook:
            if self._run is run:
                self._go_blind()
            return
        clock = user32.SetTimer(None, 0, 200, None)
        try:
            msg = windows.MSG()
            while (
                self._run is run
                and self._is_needed()
                and user32.GetMessageW(C.byref(msg), None, 0, 0) > 0
            ):
                pass
        finally:
            user32.UnhookWindowsHookEx(hook)
            user32.KillTimer(None, clock)
            if self._run is run:
                self._run = None


class CatcherTrial:
    """For the self-test: a trial button, invisible and only for a few seconds.

    Morph clicks on it itself: the hook has to see it, the click has to go through anyway and must
    not trigger anything. A real click cannot be imitated, that is the whole point.
    """

    DURATION_S = 3.0

    def __init__(self, windows: Any, x: int, y: int) -> None:
        self.reported: list[str] = []
        self.catcher = ClickCatcher(lambda how, _area: self.reported.append(how), windows)
        self.catcher.COUNTS_S = self.DURATION_S
        self.catcher.set_areas(
            [Area({"was": "ja", "karte": 0}, (x - 20, y - 20, x + 20, y + 20))], always=True
        )
        self.catcher.look((x, y))

    def state(self) -> dict:
        return {
            "hoert": self.catcher._run is not None and "blind" not in self.reported,
            "sah": self.catcher._seen,
            "gemeldet": [how for how in self.reported if how not in ("blind", "sieht")],
        }


def keep_click_through(user32: Any, hwnd: int) -> str:
    """The stage lies over the whole screen: if it ever took the mouse, the PC could no longer be
    used. If it lacks the property (Qt rebuilt the window, a foreign program changed it), it gets
    it again. Gives "", "wieder" or "nein" (Windows does not accept it: then it has to go).
    """
    read, write, set_place = user32.GetWindowLongPtrW, user32.SetWindowLongPtrW, user32.SetWindowPos
    read.restype, read.argtypes = C.c_ssize_t, [C.c_void_p, C.c_int]
    write.restype, write.argtypes = C.c_ssize_t, [C.c_void_p, C.c_int, C.c_ssize_t]
    # WS_EX_TRANSPARENT, WS_EX_LAYERED: only with both the click goes through
    style_index, through = -20, 0x20 | 0x80000
    style = read(hwnd, style_index)
    if not style or style & through == through:  # 0: the window does not exist yet
        return ""
    write(hwnd, style_index, style | through | 0x08000000)  # WS_EX_NOACTIVATE
    # NOSIZE, NOMOVE, NOZORDER, NOACTIVATE, FRAMECHANGED: counts at once
    set_place(hwnd, None, 0, 0, 0, 0, 0x0037)
    return "wieder" if read(hwnd, style_index) & through == through else "nein"


def lies_above(windows: Any, hwnd: int, x: int, y: int) -> bool:
    """Did the click belong to a window that lies over the stage (menu, start menu, task manager
    "always on top")? Then it covers the button. It is looked for under the stage: what cannot be
    found there lies above it.
    """
    user32 = windows.user32
    user32.GetWindow.restype, user32.GetWindow.argtypes = C.c_void_p, [C.c_void_p, C.c_uint]
    target = windows.root(user32.WindowFromPoint(windows.POINT(x, y)))
    if not target:
        return False
    under = hwnd
    for _ in range(2000):
        under = user32.GetWindow(under, 2)  # GW_HWNDNEXT
        if not under:
            return True
        if under == target:
            return False
    return True


def pointer_is_visible(user32: Any) -> bool:
    """Can the mouse pointer be seen?

    Not in a game that hides it, and not under finger or pen. If Windows says nothing: no.
    """
    from ..desktop.pointer_shape import _Cursor

    try:
        info = _Cursor(cbSize=C.sizeof(_Cursor))
        return bool(user32.GetCursorInfo(C.byref(info))) and info.flags == 1
    except (OSError, AttributeError):
        return False


# -- typing ---------------------------------------------------------------------------------------
def colours(tone: str) -> dict[str, str]:
    """Ground, writing and pale writing of the input field, opaque: from buehne.css, so that the
    look stands in one place.
    """
    css = re.sub(
        r"/\*.*?\*/",
        "",
        (PACKAGE / "web" / "buehne.css").read_text(encoding="utf-8"),
        flags=re.S,
    )

    def rule(head: str) -> dict[str, str]:
        rest = css[css.index(head) + len(head) :]
        return dict(re.findall(r"--([\w-]+):([^;]+);", rest[: rest.index("\n}")]))

    values = rule(":root{") | (rule(':root[data-tafel="hell"]{') if tone == "hell" else {})

    def rgb(word: str) -> tuple[list[float], float]:
        if word.startswith("#"):
            word = word[1:] if len(word) == 7 else "".join(colour * 2 for colour in word[1:])
            return [int(word[i : i + 2], 16) for i in (0, 2, 4)], 1.0
        inside = re.search(r"\(([^)]+)\)", word)
        assert inside is not None, word  # the stylesheet only has #rgb and rgba(...)
        numbers = [float(x) for x in inside[1].split(",")]
        return numbers[:3], numbers[3]

    ground = rgb(values["grund-hoch"])[0]

    def opaque(name: str) -> str:
        colour, alpha = rgb(values[name])
        return "#" + "".join(
            f"{round(x * alpha + under * (1 - alpha)):02x}"
            for x, under in zip(colour, ground, strict=False)
        )

    return {
        "grund": opaque("grund-hoch"),
        "tinte": opaque("tinte"),
        "matt": opaque("matt"),
        "mint": opaque("mint"),
    }


class _Source(C.Structure):  # INPUT_MESSAGE_SOURCE
    _fields_ = [("geraet", C.c_uint32), ("von", C.c_uint32)]


def is_fed_in(user32: Any) -> bool:
    """Did the key that this window is getting right now come from a program (IMO_INJECTED) instead
    of from the keyboard?
    """
    try:
        source = _Source()
        return bool(user32.GetCurrentInputMessageSource(C.byref(source))) and source.von == 2
    except (AttributeError, OSError):
        return False


def build_input(windows: Any, report: Callable[..., object]) -> Any:
    """The field for typing: the only window of Morph that takes the focus, and it gives it back to
    the program in front. The round line around it is drawn by the stage (bedienung.css,
    #platte). report(kind, **fields) writes to the main program. windows: the module windows,
    None elsewhere.
    """
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QLineEdit

    def to_front(hwnd: int) -> bool:
        """This window to the front.

        If one with more rights stands in front, Windows refuses, sometimes with an error
        (windows._send).
        """
        try:
            return windows.bring_to_front(hwnd)
        except OSError:
            return False

    class Input(QLineEdit):
        def __init__(self) -> None:
            super().__init__()
            self.setWindowTitle("Dirigent Eingabe")
            self.setWindowFlags(
                Qt.FramelessWindowHint
                | Qt.WindowStaysOnTopHint
                | Qt.Tool
                | Qt.NoDropShadowWindowHint
            )
            self.setMaxLength(4000)
            self.open, self.before, self.foreign, self.until = False, 0, False, 0.0
            self.box: Sequence[int] | None = None
            self.sentence: dict | None = None
            self.returnPressed.connect(self.submit)

        def open_at(self, box: Sequence[int], tone: str, hint: str, writing: float = 1.0) -> None:
            look = colours(tone)
            self.setStyleSheet(
                f"QLineEdit{{background:{look['grund']};color:{look['tinte']};border:none;padding:0;"
                "font-family:'Segoe UI Variable Text','Segoe UI';"
                f"font-size:{round(15 * writing)}px;"
                f"selection-background-color:{look['mint']};selection-color:{look['grund']}}}"
            )
            self.setPlaceholderText(hint)
            if windows is not None:
                hwnd, before = int(self.winId()), windows.user32.GetForegroundWindow()
                self.before = before if before != hwnd else self.before
            self.show()
            self.box = None
            self.place_at(box)
            front = windows is None or to_front(hwnd)
            self.activateWindow()
            self.setFocus()
            # otherwise every letter including Enter would go into the program in front. With half a
            # sentence in it, it stays
            if not front and windows.user32.GetForegroundWindow() != hwnd:
                if not self.open:
                    self.hide()
                report("eingabe", offen=False, verwehrt=True)
                return
            if not self.open:
                self.open = True
                report("eingabe", offen=True)

        def place_at(self, box: Sequence[int]) -> None:
            """In real pixels, exactly into its area on the stage, topmost."""
            if box == self.box:
                return
            self.box, (left, top, right, bottom) = box, box
            if windows is None:
                self.setGeometry(left, top, right - left, bottom - top)
                return
            # twice: if it comes to a screen with another scaling, Qt converts the size the first
            # time
            for _ in range(2):
                # NOACTIVATE, SHOWWINDOW
                windows.user32.SetWindowPos(
                    int(self.winId()), windows.H(-1), left, top, right - left, bottom - top, 0x0050
                )

        def submit(self) -> None:
            if self.open:
                self.sentence = {"text": self.text().strip(), "eingespielt": self.foreign}
                self.close_field()

        def close_field(self) -> None:
            """Only once Enter or Escape is up again: otherwise the program in front would get the
            held key and perhaps send its own draft.
            """
            if not self.open:
                return
            self.open, self.foreign = False, False
            self.clear()
            self.until = time.monotonic() + 1.5
            self._let_go()

        def _let_go(self) -> None:
            if self.open:  # opened again in the meantime
                return
            if (
                windows is not None
                and time.monotonic() < self.until
                and any(windows.user32.GetAsyncKeyState(key_code) & 0x8000 for key_code in (13, 27))
            ):
                QTimer.singleShot(15, self._let_go)
                return
            # if the user has clicked somewhere else in the meantime, they stay there
            if (
                windows is not None
                and self.before
                and windows.user32.GetForegroundWindow() == int(self.winId())
            ):
                to_front(self.before)
            self.hide()
            report("eingabe", offen=False)
            sentence, self.sentence = self.sentence, None
            # only now: the first thing Morph looks at is which program is in front
            if sentence and sentence["text"]:
                report("getippt", **sentence)

        def keyPressEvent(self, event: Any) -> None:  # noqa: N802 (Qt name)
            if event.key() == Qt.Key_Escape:
                self.close_field()
            else:
                super().keyPressEvent(event)

        def closeEvent(self, event: Any) -> None:  # noqa: N802  (Alt+F4)
            event.ignore()
            self.close_field()

        def focusOutEvent(self, event: Any) -> None:  # noqa: N802
            super().focusOutEvent(event)
            # its own menu opens (right click, paste): the user is still here
            if event.reason() == Qt.PopupFocusReason:
                return
            # empty and clicked away: gone with it. With text it stays
            if self.open and not self.text():
                self.close_field()
            elif self.open:
                # the user goes on working somewhere else: Morph does not have to wait
                report("eingabe", offen=False)

        def focusInEvent(self, event: Any) -> None:  # noqa: N802
            super().focusInEvent(event)
            if self.open:
                report("eingabe", offen=True)

        def nativeEvent(self, kind: object, message: Any) -> tuple[bool, int]:  # noqa: N802
            if windows is not None:
                try:
                    # WM_KEYDOWN, WM_CHAR
                    if windows.MSG.from_address(int(message)).message in (
                        0x0100,
                        0x0102,
                    ) and is_fed_in(windows.user32):
                        self.foreign = True
                except (TypeError, ValueError, AttributeError):
                    pass
            return False, 0

    return Input()


# -- in the main program --------------------------------------------------------------------------
def read_line(line: str) -> dict | None:
    """A click, a typed sentence or whether the input field is open; None for every other line of
    the stage.
    """
    try:
        data = json.loads(line)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("art") == "klick":
        clean = _clean(data)
        return clean and {"art": "klick", **clean}
    if data.get("art") == "eingabe" and isinstance(data.get("offen"), bool):
        return {
            "art": "eingabe",
            "offen": data["offen"],
            **({"verwehrt": True} if data.get("verwehrt") is True else {}),
        }
    if data.get("art") == "getippt" and isinstance(data.get("text"), str) and data["text"].strip():
        return {
            "art": "getippt",
            "text": data["text"].strip()[:4000],
            "eingespielt": data.get("eingespielt") is True,
        }
    return None


def buttons_of(card: dict) -> dict[str, str]:
    """What is written on the buttons of a card.

    If it waits for a yes, it is called what it does: "Senden", "Löschen". If it runs off by itself,
    there is only the no. If it is unimportant (card_exemptions.py), "Nicht mehr fragen" is added:
    yes, and after that there are no more such cards.
    """
    extra = {"nichtmehr": T("bedien.nichtmehr")} if card.get("unwichtig") else {}
    if card.get("sekunden") or card.get("hinweis") == T("karte.hoert_zu"):
        return {"nein": T("bedien.abbrechen"), **extra}
    kind = next(
        (
            key.removeprefix("karte.frage.")
            for key in TEXTS
            if key.startswith("karte.frage.")
            and re.fullmatch(
                re.escape(T(key)).replace(re.escape("{name}"), ".+"), str(card.get("aktion")), re.S
            )
        ),
        "",
    )
    return {
        "ja": T(f"bedien.ja.{kind}") if f"bedien.ja.{kind}" in TEXTS else T("bedien.ja"),
        "nein": T("bedien.nein"),
        **extra,
    }


def shortcuts_on(card: dict) -> dict:
    """What is written small on the buttons ("zweimal ⇧", "Esc"), and the one sentence below that is
    enough: how to agree and to discard, the buttons say already. What else the hint says (why a
    yes did not count) stays, and another hint stays completely.
    """
    short, hint = {"nein": T("bedien.kurz.esc")}, str(card.get("hinweis") or "")
    for name in (one for text in card.get("tasten") or [] for one in (str(text), f"the {text}")):
        for key in ("karte.hinweis", "karte.hinweis_leicht", "karte.hinweis_stimme"):
            if (sentence := (piece := T(key, taste=name))[:1].upper() + piece[1:]) not in hint:
                continue
            sign = next(
                (
                    T(f"bedien.taste.{text}")
                    for text in ("rshift", "rctrl", "ralt", "insert", "scrolllock", "pause")
                    if T(f"taste.{text}") in name
                ),
                name.removeprefix("the "),
            )
            instead = (
                T("bedien.sagen")
                if key == "karte.hinweis_stimme"
                else T(
                    "bedien.aendern",
                    taste=name if name.startswith("the ") else name[:1].upper() + name[1:],
                )
            )
            return {
                "kurz": short | {"ja": T("bedien.kurz.zweimal", taste=sign)},
                "hinweis_kurz": hint.replace(sentence, instead),
            }
    return {"kurz": short}


def size_of(values: dict) -> dict[str, float | bool]:
    """[buehne] figur and schrift: how large the figure is and the writing on card, sentence, note
    and hints. If there is nonsense in the file, the usual size counts. klein: if it has nothing
    to do, the figure makes itself small at the edge. stamm: it has a fixed place at the bottom
    in the middle and always returns there. Aurora always has it.
    """
    part = values.get("buehne")
    is_on = {
        field: True
        for key, field in (("klein", "klein"), ("stammplatz", "stamm"))
        if isinstance(part, dict) and part.get(key) is True
    }
    return (
        {key: configuration.size_of(values, key) for key in ("figur", "schrift")}
        | is_on
        | ({"stamm": True} if configuration.skin(values)["wer"] == "aurora" else {})
    )


class Controls:
    """What a click does, what the figure shows about listening, how large it is and where it lives.

    morph: the main program.
    """

    PLACE = "figur_platz.json"  # in the folder of the data: where the user dragged it last
    # with it: "auf", the screen (corner) on which that was; "heim", the one on which it lives;
    # "stamm", whether it is the fixed place; "davor", where it lived before that existed
    HOME = "figur_heim.json"
    TYPES_AT_MOST_S = 180.0  # Morph does not wait longer for an open input field

    def __init__(self, morph: Any) -> None:
        self.morph = morph
        self._queue: queue.Queue[dict] = queue.Queue()
        self._thread: threading.Thread | None = None
        self._typing_since: float | None = None
        self._muted = False  # did the user switch the microphone off with the mouse?
        self._shown: tuple | None = None
        self._size: dict | None = None
        self._at_home: dict | None = None  # what is in HOME

    # -- how large, and where ---------------------------------------------------------------------
    def show_size(self) -> None:
        """At the start and with every look: whoever clicks something in the settings sees it at
        once. Only a change is sent.
        """
        now = size_of(getattr(getattr(self.morph, "config", None), "values", None) or {})
        if self._size is None:
            self._size = {"figur": 1.0, "schrift": 1.0}
            self._fixed_place_changed(now, True)
            if (where := self._remembered()) is not None:
                self.morph.stage.send(self._place_of(where))
        if now != self._size:
            changed, self._size = now.get("stamm") != self._size.get("stamm"), now
            if changed:
                self._fixed_place_changed(now)
            self.morph.stage.send({"art": "bedienung", **now})

    def _fixed_place_changed(self, now: dict, at_start: bool = False) -> None:
        """Just switched on, the fixed place begins at the bottom in the middle, even if the figure
        lay elsewhere before. If the user then drags it away, the new one is there. If they
        switch it off, it lives again where it lived before.
        """
        is_on = now.get("stamm", False)
        if is_on == self._home_data().get("stamm", False):
            return
        lived, on_screen, before = (
            self._remembered(),
            self._home_data().get("auf"),
            self._home_data().get("davor"),
        )
        where, there = (None, None) if is_on else before or (lived, on_screen)
        self._remember_home(
            stamm=is_on, auf=there, davor=(lived, on_screen) if is_on and lived else None
        )
        if where != lived:
            (data_folder() / self.PLACE).write_text(json.dumps(where), encoding="utf-8")
            if not at_start:
                self.morph.stage.send(self._place_of(where))
        if hasattr(tools := self._tools(), "stage_again"):
            tools.stage_again()  # it learns how high the taskbar is

    def _tools(self) -> Any:
        return getattr(self.morph, "tools", None)

    def _home_data(self) -> dict:
        if self._at_home is None:
            try:
                data = json.loads((data_folder() / self.HOME).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
            data = data if isinstance(data, dict) else {}

            def corner(value: Any) -> tuple | None:
                is_corner = (
                    isinstance(value, list)
                    and len(value) == 2
                    and all(
                        isinstance(number, int) and not isinstance(number, bool) for number in value
                    )
                )
                return tuple(value) if is_corner else None

            self._at_home = {
                key: value for key in ("auf", "heim") if (value := corner(data.get(key)))
            } | {"stamm": data.get("stamm") is True}
            if (
                isinstance(value := data.get("davor"), list)
                and len(value) == 2
                and (where := _shares(value[0]))
            ):
                self._at_home["davor"] = (where, corner(value[1]))
        return self._at_home

    def _remember_home(self, **new: Any) -> None:
        self._at_home = {
            key: value for key, value in (self._home_data() | new).items() if value is not None
        }
        (data_folder() / self.HOME).write_text(json.dumps(self._at_home), encoding="utf-8")

    def home(self) -> tuple | None:
        """The screen on which it lives (its corner), because the user dragged it there."""
        return self._home_data().get("heim")

    def lives_on(self, corner: tuple | None) -> None:
        self._remember_home(heim=corner)

    def chosen_by_user(self, corner: tuple) -> bool:
        """Does it stand on this screen where the user wants it?

        Then it does not look for anything else, whatever lies underneath. On another one the place
        only counts as long as it covers nothing.
        """
        home = self._home_data()
        return (
            home["auf"] == corner
            if "auf" in home
            else home.get("stamm", False) or self._remembered() is not None
        )

    def _place_of(self, where: list[float] | None) -> dict:
        return {
            "art": "platz",
            "wo": where,
            **({"auf": list(on_screen)} if (on_screen := self._home_data().get("auf")) else {}),
        }

    def _remembered(self) -> list[float] | None:
        try:
            return _shares(json.loads((data_folder() / self.PLACE).read_text(encoding="utf-8")))
        except (OSError, ValueError):
            return None

    def _figure_away(self, click: dict) -> None:
        """The cross at it: "Geh weg", only clicked.

        It is no stop, but from now on it is silent until it is called (going_away.Silence).
        """
        self.morph.go("weg", click=True)

    def _come_out(self, click: dict) -> None:
        """A click on the dome, the piece of it that peeps out at the edge: it is called back.

        If the user pulls it out by that, "platz" comes instead.
        """
        if self.morph.tools.was_sent_away():
            self.morph.go("her")

    def _placed(self, click: dict) -> None:
        """The user has dragged it away: it lives there now, also after a new start, and if it has
        to go to another screen, at the same spot there. If the user fetches it from the corner
        they sent it to, it is back.
        """
        if (where := _shares(click.get("wo"))) is not None:
            if (silence := getattr(self.morph, "quiet", None)) is not None:
                silence.end()
            # on the second stage, which only stands while Morph is practising (reflex_card.py): its
            # own one stays where it is
            if click.get("auf"):
                self._remember_home(auf=tuple(click["auf"]))
            elif hasattr(tools := self._tools(), "figure_placed"):
                tools.figure_placed()
                # if there is only one, the place counts everywhere
                self._remember_home(
                    auf=tuple(tools._lies_at[:2])
                    if tools._lies_at is not None and len(tools._all_screens()) > 1
                    else None
                )
            # it always lives at the bottom in the middle, at most the screen is new
            if (
                configuration.skin(getattr(getattr(self.morph, "config", None), "values", None))[
                    "wer"
                ]
                == "aurora"
            ):
                return
            # remembers it in case it has to start again
            self.morph.stage.send(self._place_of(where))
            (data_folder() / self.PLACE).write_text(json.dumps(where), encoding="utf-8")

    def _over_there(self, click: dict) -> None:
        if click.get("bei"):
            self.morph.tools.over_there(*click["bei"], click.get("id") == "tafel")

    # -- clicks -----------------------------------------------------------------------------------
    def take(self, click: dict) -> None:
        """From the reader of the stage: card and stop at once, everything else in turn in a thread
        of its own.
        """
        morph, what = self.morph, click.get("was", click["art"])
        if click["art"] == "eingabe":
            self._typing_since = time.monotonic() if click["offen"] else None
            if click.get("verwehrt"):
                morph.log.write("eingabe_verwehrt")
                morph.bubble(T("bedien.kein_fokus"), red=True)
            return
        counts = None
        if what in ("ja", "nein"):

            def decide() -> None:
                # a mere question, no approval
                if (does := getattr(morph.stage, "card_does", None)) is not None:
                    threading.Thread(target=does, args=(what,), daemon=True).start()
                else:
                    # as if said with the key held
                    morph.card_mail.put(("abschicken" if what == "ja" else "nein", True, 0.0))

            counts = morph.stage.on_card(click.get("karte"), decide)
        # first the yes to exactly this card; if it no longer stood there, the setting stays as it
        # was too
        elif what == "nichtmehr":

            def no_more() -> None:
                morph.approval_card.right_away = True
                morph.card_mail.put(("abschicken", True, 0.0))

            if counts := morph.stage.on_card(click.get("karte"), no_more):
                morph.stop_asking()
        # an entry on the collection card: out, or in again. In the same queue as the yes, so the
        # order in which the user clicked stays
        elif what == "posten":
            from ..safety.collection_card import CLICK

            counts = morph.stage.on_card(
                click.get("karte"),
                lambda: morph.card_mail.put((CLICK + str(click.get("id") or ""), True, 0.0)),
            )
        elif what == "halt":
            threading.Thread(target=morph.stop_key, daemon=True).start()
        else:
            self._queue.put(click)
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._in_turn, daemon=True)
                self._thread.start()
        if what != "einteilen":  # the stage asks this by itself as soon as the mouse is on a board
            morph.log.write("klick", was=what, **({"gilt": counts} if counts is not None else {}))

    def _in_turn(self) -> None:
        while True:
            click = self._queue.get()
            try:
                method = self.FOR_CLICK.get(click.get("was", click["art"]))
                if method is not None:
                    method(self, click)
            except Exception as error:  # noqa: BLE001
                self.morph.log.write(
                    "fehler_klick", was=click.get("was", click["art"]), grund=repr(error)[:200]
                )

    def is_typing(self) -> bool:
        """Is the user writing into the input field right now?

        Then Morph touches neither mouse nor keyboard.
        """
        return (
            self._typing_since is not None
            and time.monotonic() - self._typing_since < self.TYPES_AT_MOST_S
        )

    def stage_restarted(self) -> None:
        self._typing_since = self._shown = None

    def _typed(self, click: dict) -> None:
        morph = self.morph
        # not the user's keyboard, and Morph is working: perhaps it typed into it itself
        if click["eingespielt"] and morph.is_busy():
            morph.bubble(T("bedien.eingespielt"), red=True)
            return
        morph.take_sentence(click["text"], True)

    def _microphone(self, click: dict) -> None:
        """One click switches off, the next one on again, as in the window: to what stands under
        "Worauf er hört", never beyond that.
        """
        morph = self.morph
        if morph.ear is None:
            morph.bubble(T("mikrofon.keines"))
        elif self._listens_to() != "aus":
            self.microphone_off()
            morph.bubble(T("bedien.mikro.aus", taste=morph.approval_card.key_name))
        else:
            morph.figure.sleep(False)
            if not self._only_key():
                morph.ear.listening.set()
            morph.bubble(
                T("bedien.mikro.taste", taste=morph.approval_card.key_name)
                if self._only_key()
                else T("bedien.mikro.immer")
                if morph.always_listens() or getattr(morph, "listens_freely", lambda: False)()
                else T("bedien.mikro.an", weck=morph.wake_name())
            )

    def microphone_off(self) -> None:
        """Switched off with the mouse, at the figure or in the app."""
        if getattr(self.morph, "ear", None) is not None:
            self.morph.ear.listening.clear()
        self.morph.figure.sleep(True)
        self._muted = True  # otherwise a typed sentence alone would wake it

    def is_muted(self) -> bool:
        """Switched off with the mouse stays off, even if the user types something afterwards or
        holds the talk key. After "Schlaf" the key wakes it as before.
        """
        # "Wach auf" or "Hör immer zu" lifts it
        self._muted = self._muted and bool(self.morph.figure.asleep)
        return self._muted

    def _settings(self, click: dict) -> None:
        if app_link.is_app_connected():
            app_link.send("einstellungen")  # the menu opens right at the mouse (app._on_line)
        # after "Neue Fassung holen" the old app is still running in the taskbar: it would take the
        # call for an error
        else:
            self.morph.reply(
                T(
                    "app.alt"
                    if os.environ.get("DIRIGENT_APP_PID", "").isdigit()
                    else "eigene.ohne_app"
                )
            )

    def _board(self, click: dict) -> None:
        tools, numbers = self.morph.tools, click.get("nrn") or []
        if tools.explaining and any(
            shape.get("lektion") for _, _, shape in tools.drawings if shape.get("nr") in numbers
        ):
            # whoever closes the board does not want to hear the explanation any more either
            self.morph.fall_silent()
        tools._take_away(
            [shape for _, _, shape in list(tools.drawings) if shape.get("nr") in numbers]
        )
        # also what only the stage still knows
        self.morph.stage.send({"art": "wischen", "nrn": numbers})

    def _board_placed(self, click: dict) -> None:
        # let go on another screen (its corner)
        if click.get("id") and click.get("kasten") and click.get("bei"):
            self.morph.tools.board_over_there(click["id"], click["kasten"], tuple(click["bei"]))
        elif click.get("id") and click.get("kasten"):
            self.morph.tools.board_was_dragged(
                click["id"], click["kasten"], *([click["plan"]] if click.get("plan") else [])
            )

    def _arrange(self, click: dict) -> None:
        if click.get("id"):
            self.morph.tools.send_arrangement(click["id"])

    def _mark(self, click: dict) -> None:
        tools = self.morph.tools
        if tools.guide.is_on and tools.guide.mark == click.get("id"):
            tools.guide.hear("Schluss", True)  # the user is not doing the step along any more
        tools.marks.take_away([click.get("id")])

    def _note(self, click: dict) -> None:
        self.morph.notes.put_away(click.get("name", ""))
        self.morph.bubble(T("zettel.weg"))

    def _bubble(self, click: dict) -> None:
        if self.morph.voice.speaking.is_set():
            self.morph.fall_silent()
        self.morph.bubble("")

    def _undo(self, click: dict) -> None:
        """ "Rückgängig" beside what the collection card has just done: as if said."""
        self.morph.take_sentence(T("sammel.zurueck"), True)

    def _watching(self, click: dict) -> None:
        """ "Beenden" at the pill: it is no longer watching. What else it is working on goes on."""
        if (watcher := getattr(self.morph, "watcher", None)) is not None:
            watcher.close("klick")

    def _stopwatch(self, click: dict) -> None:
        self.morph.stopwatch(False)

    def _step_done(self, click: dict) -> None:
        with self.morph.exclusive_sentence():
            self.morph._end_recording()

    # what the page calls it -> what it does (_in_turn); everything else take does itself
    FOR_CLICK: ClassVar[dict[str, Callable[[Controls, dict], None]]] = {
        "figur_weg": _figure_away,
        "hervor": _come_out,
        "platz": _placed,
        "hinueber": _over_there,
        "getippt": _typed,
        "mikro": _microphone,
        "einstellungen": _settings,
        "tafel": _board,
        "gelegt": _board_placed,
        "einteilen": _arrange,
        "marke": _mark,
        "zettel": _note,
        "blase": _bubble,
        "zurueck": _undo,
        "schau_zu": _watching,
        "stoppuhr": _stopwatch,
        "fertig": _step_done,
    }

    # -- is it listening? -------------------------------------------------------------------------
    def _only_key(self) -> bool:
        """Set like this: then it is nothing special that the microphone is closed otherwise."""
        config = getattr(self.morph, "config", None)
        return config is not None and not (
            config["ohr"]["immer_zuhoeren"]
            or self.morph.always_listens()
            or getattr(self.morph, "listens_freely", lambda: False)()
        )

    def _listens_to(self) -> str:
        """name, frei, frei_name (freely, but in a call right now), immer, taste or aus.

        With "Nur auf die Taste" the microphone is always closed without the key: whether the user
        switched it off, only the figure knows then, and the window looks there too.
        """
        if self.morph.ear.listening.is_set():
            if (addressed := getattr(self.morph, "_addressed", None)) is not None:
                return "frei_name" if addressed.only_name() else "frei"
            return (
                "immer"
                if getattr(self.morph, "hears_everything", self.morph.always_listens)()
                else "name"
            )
        return "taste" if self._only_key() and not self.morph.figure.asleep else "aus"

    PLOP_S = 2.0  # this often it looks whether it may sound
    _plop_at, _plop_is_on = -1e9, False

    def _plop(self) -> None:
        """May it sound softly when Aurora comes home?

        The stage knows it beforehand: there would be no time to ask until it lands.
        """
        if (now := time.monotonic()) - self._plop_at < self.PLOP_S:
            return
        self._plop_at = now
        if (is_on := self._plop_allowed()) != self._plop_is_on:
            self._plop_is_on = is_on
            self.morph.stage.send({"art": "plopp", "an": is_on})

    def _plop_allowed(self) -> bool:
        """Never when it is silent, in a call, while the user is recording or listening to
        something. In doubt no.
        """
        morph, listener = self.morph, getattr(self.morph, "_listener", None)
        try:
            if (
                not configuration.plays_plop(morph.config)
                or not morph.voice.shows_along
                or getattr(morph, "recording", None) is not None
                or (morph.config.values.get("buehne") or {}).get("videomodus") is True
                or morph.user_is_talking()
            ):
                return False
            now = time.monotonic()
            return not (
                morph.in_a_meeting()
                or listener is not None
                and (
                    listener.call()
                    or listener.microphone_of_others(now - 1.0, now)
                    or listener.running()[0]
                )
            )
        except Exception:  # noqa: BLE001
            return False

    def check(self) -> None:
        """From the key loop: what really is, never what was set last. Only a change is sent."""
        morph, language = self.morph, base_language()
        hearing = getattr(morph, "ear", None)
        self.show_size()
        self._plop()
        how = (
            "weg"
            if hearing is None
            else "taub"
            if getattr(hearing, "deaf", lambda: False)()
            else self._listens_to()
        )
        now = (
            how,
            language,
            morph.wake_name() if how in ("name", "frei_name") else "",
            self.is_muted(),
        )
        if now == self._shown:
            return
        self._shown = now
        morph.stage.send(
            {
                "art": "lauscht",
                "wie": how,
                "stumm": now[3],
                "satz": T(f"bedien.hoert.{how}", language, weck=now[2]),
                "worte": {
                    text: T(f"bedien.{text}", language)
                    for text in (
                        "halt",
                        "tippen",
                        "einstellungen",
                        "fertig",
                        "platzhalter",
                        "zu_tafel",
                        "zu_zettel",
                        "zu_tippen_zu",
                        "zu_figur_weg",
                        "zu_sonst",
                    )
                }
                | {
                    "klick": T(f"bedien.klick.{how}", language, weck=now[2])
                    if f"bedien.klick.{how}" in TEXTS
                    else ""
                },
            }
        )
