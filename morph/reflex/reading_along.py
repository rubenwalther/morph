"""Reading along: a reflex that only shows. It continuously reads from the window (board, numbers,
text), calculates and marks the next step on the screen until "Stopp". On request it makes the
step itself.

Without it, the user would have to copy every position by hand into a small script that helps them
in a game against somebody.

It reads and calculates with the core (reflexes.Run, reflex_language.py), so locally, without Claude
and without an image on the disk. Such a program has no hands: with zug(von, nach) it says what
would be next. What becomes of that is decided here: a mark on the screen (sticky_marks.py) or, if
the user wants it like that, the click, with the same barrier as for every reflex. As long as it
only shows, the mouse belongs entirely to the user. If another window is in front, it rests and is
there again as soon as this one comes back. It does not check the rules of a game; it does not help
to get past a protection against cheating, and it does not hide.

It runs in a thread of its own so that one can go on talking to Morph meanwhile. "Stopp", Escape and
the stop key end it like everything else. Only loads if the core is there.
"""

from __future__ import annotations

import re
import threading
from dataclasses import replace
from typing import Any

from ..common.texts import T
from ..language.understanding import norm
from ..overlay.sticky_marks import Marks
from .reflexes import ABILITIES, STRANGE_SHARE, Field, HaltError, Run, window_reason

HANDS = frozenset(
    {
        "taste",
        "halte",
        "druecke",
        "lass",
        "klick",
        "doppelklick",
        "ziehe",
        "wechsel",
        "warte_bis",
        "sitzt",
    }
)
READING_ABILITIES = {k: v for k, v in ABILITIES.items() if k not in HANDS} | {
    "zug": ("von?", "nach?", "text?", "ziehen?")
}
HOURS = 6
# this often it checks whether the window is back; this long after an error; this many in a row,
# then it is broken
RESTS_S, AGAIN_S, MAX_ERRORS = 0.2, 1.0, 3
# this long one sees the mark before it clicks itself; this long it waits afterwards until something
# happens on the board
BEFORE_MOVE_S, STILL_S = 0.35, 4.0
# this long the tool waits for the first move so that Claude can compare it with the image
TEST_S = 4.0
MARK_S = 3600.0
# numbers of its own: the marks of `zeige` and the guide never get in their way
_FIRST_NUMBER = 700_000

# What the user says in between. Only shortcuts: everything else Claude understands, who switches it
# with `reflex`, tu: mitlesen
_YOURSELF = re.compile(
    r"^(?:(?:ja|ok|okay|und|jetzt|bitte|komm|los|hey)\s+)*(?:(?:mach|spiel|zieh|"
    r"klick)\w*\s+(?:du\b|(?:das|es|den\s+zug|die\s+züge|ihn)?\s*(?:selber|selbst)|(?:jetzt\s+|"
    r"mal\s+)*(?:du|für\s+mich))|übernimm|you\s+play|play\s+(?:it\s+)?(?:yourself|for\s+me)|"
    r"take\s+over|"
    r"(?:you\s+)?(?:do|make)\s+(?:it|the\s+moves?)\s*(?:yourself)?)(?:\s+(?:mal|jetzt|weiter|"
    r"bitte|selber|selbst|für|mich|now|please))*$"
)
_ONLY_SHOW = re.compile(
    r"^(?:(?:nein|ok|okay|und|jetzt|bitte|halt|lieber)\s+)*(?:(?:zeig\w*|zeige)\s+(?:es\s+|mir\s+|"
    r"mir\s+es\s+)?(?:nur|bloss|wieder)|nur\s+zeigen|(?:ich|lass\s+mich)\s+(?:(?:spiel|mach|zieh|"
    r"klick)\w*\s+)?(?:es\s+)?(?:wieder\s+)?(?:selber|selbst)(?:\s+(?:spielen|machen))?|"
    r"just\s+show(?:\s+me)?|(?:i\s+ll|let\s+me)\s+play)(?:\s+(?:jetzt|bitte|weiter|mir|es|now|"
    r"please))*$"
)
_ENOUGH = re.compile(
    r"^(?:(?:ja|ok|okay|und|jetzt|bitte|so|gut|danke|das|nein)\s+)*(?:(?:hör|"
    r"hoer)\s+(?:mal\s+)?auf|(?:das\s+)?reicht|genug|lass\s+(?:es|das|gut)(?:\s+(?:sein|jetzt|"
    r"mal))*|sei\s+(?:mal\s+)?fertig|(?:mach|nimm)\s+(?:das|es|"
    r"die\s+marke\w*)\s+(?:wieder\s+)?weg|"
    r"nicht\s+mehr\s+(?:mitlesen|zeigen|helfen)|(?:mitlesen|lies)\s+(?:aus|nicht\s+mehr\s+mit)|"
    r"that\s+s\s+enough|enough|stop\s+(?:reading|helping|showing)\b.*)(?:\s+(?:damit|jetzt|bitte|"
    r"mit\s+\w+|now|please))*$"
)


class _Ground:
    """The same ground as in the core, only that the mouse belongs to the user, except at the moment
    in which it clicks itself.
    """

    def __init__(self, ground: Any) -> None:
        self._ground, self.is_moving = ground, False

    def __getattr__(self, name: Any) -> Any:
        return getattr(self._ground, name)

    def mouse_was_taken(self) -> bool:
        return self.is_moving and self._ground.mouse_was_taken()

    def mouse_is_free(self) -> None:
        if self.is_moving:
            self._ground.mouse_is_free()


class _WithMove:
    """A program of the core that knows `zug` in addition."""

    def __init__(self, program: Any, move: Any) -> None:
        self._program, self._move = program, move

    def __getattr__(self, name: Any) -> Any:
        return getattr(self._program, name)

    def execute(self, world: Any, check_stop: Any, clock: Any, forgive: Any = None) -> None:
        self._program.execute({**world, "zug": self._move}, check_stop, clock, forgive)


class ReadingRun(Run):
    """A run of the core without an end and without hands."""

    def __init__(
        self,
        reader: Reader,
        ground: Any,
        window: Any,
        fields: Any,
        program: Any,
        rules: Any,
        stop: Any,
        scale: Any,
    ) -> None:
        # _open_move: the move that is next right now, as long as it has not made it itself
        self.reader: Any = reader
        self._made: Any = None
        self._open_move: Any = None
        super().__init__(
            ground,
            window,
            fields,
            _WithMove(program, self._move),
            rules,
            stop,
            HOURS * 3600,
            scale=scale,
        )

    def _look(self, whole: bool = False) -> Any:
        """If the user moved the window, it goes on reading at the new place.

        If it has another size, everything in it is somewhere else.
        """
        if self._image is None:
            now = self.ground.window(self.window.hwnd)
            width, height = self.reader.reflex["kern"]["groesse"]
            if max(abs(now.width - width), abs(now.height - height)) > 12:
                raise HaltError("anders", "Das Fenster ist jetzt anders gross")
            if (now.left, now.top) != (self.window.left, self.window.top):
                self.window = replace(self.window, left=now.left, top=now.top)
                self.reader._board_at(self.window)
                self.reader.forget_mark()
        return super()._look(whole)

    def _grid(self, name: Any) -> Any:
        """It learns new colours on the way, because at the beginning a board is often empty.

        But if suddenly almost everything looks different, it is no longer this board.
        """
        field = self._field(name, ("raster",))
        colours_before = [list(colour) for colour in field.colours]
        numbers = super()._grid(name)
        if (
            len(colours_before) > 1
            and sum(1 for row in numbers for number in row if number >= len(colours_before))
            > STRANGE_SHARE * field.columns * field.rows
        ):
            field.colours[:] = colours_before
            raise HaltError("anders", f"Das Feld {field.name} sieht ganz anders aus")
        return numbers

    def _box(self, place: Any) -> tuple[int, int, int, int]:
        """What is marked, on the screen: the field, the cell, or a small square around the
        point.
        """
        from .reflex_language import ProgramError

        window_left, window_top = self.window.left, self.window.top
        name = (
            place
            if type(place) is str
            else place[0]
            if type(place) in (tuple, list) and place and type(place[0]) is str
            else None
        )
        if name is not None:
            field = self._field(name)
            if type(place) is str:
                return (
                    round(window_left + field.x),
                    round(window_top + field.y),
                    round(window_left + field.x + field.width),
                    round(window_top + field.y + field.height),
                )
            if len(place) != 3 or field.kind != "raster":
                raise ProgramError(f'eine Zelle ist ("{name[:20]}", spalte, zeile)')
            x, y = self._place(place)
            half_width, half_height = field.width / field.columns / 2, field.height / field.rows / 2
        else:
            (x, y), half_width, half_height = self._place(place), 18, 18
        self._on_screen(x, y)
        return (
            round(window_left + x - half_width),
            round(window_top + y - half_height),
            round(window_left + x + half_width),
            round(window_top + y + half_height),
        )

    def _move(
        self, from_: Any = None, to: Any = None, text: Any = None, is_drag: Any = None
    ) -> bool:
        """zug(ort), zug(von, nach): that is the next step.

        zug(): none right now. True if it has made it itself.
        """
        if from_ is None:
            self._open_move = None
            self.reader.show((), "")
            return False
        places = (self._box(from_), *([self._box(to)] if to is not None else []))
        self.reader.show(places, str(text or "")[:40])
        self._open_move = (from_, to, places, is_drag is True)
        return self._make_it()

    def _wait(self, seconds: Any = 0.02) -> None:
        """If the user only now says "Mach du", the move is there already, and the program does not
        call it again.
        """
        self._make_it()
        super()._wait(seconds)

    def _board(self) -> tuple:
        """What it looks like now, coarsely: from that it sees whether anything has happened since
        its click.
        """
        self._image = None
        fields = [field for field in self.fields.values() if field.kind == "raster"]
        return tuple(
            int(value)
            for part in ([self._piece(field) for field in fields] or [self._look()[0]])
            for value in part[::16, ::16].reshape(-1)
        )

    def _make_it(self) -> bool:
        """Make the move itself, once.

        If nothing happens on the board after that, it tries it once more after a while, never more
        often: otherwise it would click twice while the page catches up.
        """
        if self._open_move is None or not self.reader.moves_itself():
            return False
        from_, to, places, is_drag = self._open_move
        board, now = self._board(), self.ground.clock()
        if (
            (made := self._made) is not None
            and made[0] == places
            and made[1] == board
            and (now - made[2] < STILL_S or made[3] > 1)
        ):
            return True
        times = made[3] + 1 if made is not None and made[0] == places and made[1] == board else 1
        self._sleep(BEFORE_MOVE_S if times == 1 else 0.0)
        if not self.reader.moves_itself():
            return False
        from ..tools.errors import Stopped

        try:
            # it reads the board again itself in a moment; it never takes the mouse out of the
            # user's hand
            self.reader.tools._wait_for_mouse(look=False, patience=8.0)
        except Stopped as error:
            raise HaltError("maus", str(error)) from None
        self._made = (places, board, self.ground.clock(), times)
        self.ground.is_moving = True
        self.ground.remember_mouse()
        try:
            if to is not None and is_drag:
                self._drag(from_, to)
            else:
                for place in (from_, to) if to is not None else (from_,):
                    self._click(place)
            self.look_there()  # did the user reach for the mouse themselves meanwhile?
            self.halt()
        finally:
            self.ground.mouse_is_free()
            self.ground.is_moving = False
        self.reader.made += 1
        if self._board() != board:  # it is made; what is next now the program says
            self._open_move = None
        return True


class Reader:
    """One reading along that is running.

    everyday: everyday_reflexes.EverydayReflexes, reflex: its entry in the collection with art
    "zeigt" and kern {prozess, fenster, groesse, mass, felder, programm}.
    """

    def __init__(self, everyday: Any, reflex: dict, itself: bool = False) -> None:
        self.everyday, self.morph, self.tools, self.reflex, self.itself = (
            everyday,
            everyday.morph,
            everyday.tools,
            reflex,
            itself,
        )
        self.core = everyday.core.reflexes
        self.ground = _Ground(self.core.ground())
        self.fields = {entry["name"]: Field.from_data(entry) for entry in reflex["kern"]["felder"]}
        from .reflex_language import Program

        # raises ProgramError, with the line
        self.program = Program(reflex["kern"]["programm"], READING_ABILITIES)
        self.marks = Marks(self.morph.stage.send, self.tools.marks.world, self.morph.log)
        self.marks._number = _FIRST_NUMBER
        self.moves, self.made, self.last = 0, 0, ((), "")
        self.done, self.first, self.reason, self.text = threading.Event(), threading.Event(), "", ""
        self.run: ReadingRun | None = None
        self.board: list[int] | None = None
        self._stops = getattr(self.morph, "_stops", 0)
        self._thread: threading.Thread | None = None

    # -- on and off -------------------------------------------------------------------------------
    def begin(self) -> None:
        """ReflexError if the window for it is missing."""
        self._board_at(self.core._window_for(self.reflex["kern"]))
        self._sign()
        self._thread = threading.Thread(target=self._execute, daemon=True, name="mitlesen")
        self._thread.start()

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self.done.is_set()

    def halt(self, wait_s: float = 0.5) -> None:
        self.reason = self.reason or "aus"
        self.done.set()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(wait_s)

    def was_stopped(self) -> bool:
        """An emergency stop since then, or somebody switched it off."""
        return self.done.is_set() or getattr(self.morph, "_stops", 0) != self._stops

    def moves_itself(self) -> bool:
        """If Morph is working on something else right now, the mouse belongs there."""
        return self.itself and not self.morph.is_busy()

    # -- what one sees ----------------------------------------------------------------------------
    def _sign(self) -> None:
        """Next to the figure as long as it is reading along: what, and that "Stopp" ends it.

        The same pill as for a running reflex.
        """
        words = {
            "laeuft": T("mitlesen.selbst" if self.itself else "mitlesen.zeigt"),
            "stopp": T("mitlesen.stopp"),
            "punkte": "{n}",
            "einheit": "",
        }
        self.morph.show_reflex(
            {
                "art": "reflex",
                "was": "laeuft",
                "titel": self.reflex["titel"],
                "worte": words,
                "meidet": self.board,
            }
        )

    def _board_at(self, window: Any) -> None:
        """Where it reads, on the screen: figure and sign stand beside it, never on it."""
        self.board = self.core._avoids(window, self.fields)

    def show(self, places: tuple, text: str) -> None:
        """Exactly this step is marked.

        If it is there already, nothing happens; a new one glides across.
        """
        if (places, text) == self.last:
            return
        self.last = (places, text)
        if not places:
            return self.marks.clear()
        boxes = [
            {"form": "rahmen", "x": left, "y": top, "x2": right, "y2": bottom, "farbe": "tuerkis"}
            for left, top, right, bottom in places[-1:]
        ]
        if len(places) == 2:
            (left, top, right, bottom), (left2, top2, right2, bottom2) = places
            boxes.append(
                {
                    "form": "pfeil",
                    "x": (left + right) // 2,
                    "y": (top + bottom) // 2,
                    "x2": (left2 + right2) // 2,
                    "y2": (top2 + bottom2) // 2,
                    "farbe": "tuerkis",
                }
            )
        if text:
            boxes[0]["text"] = text
        for box in boxes:
            box["neben"] = self.board
        self.marks.put(boxes, MARK_S)
        self.moves += 1
        self.first.set()

    def forget_mark(self) -> None:
        self.last = ((), "")

    # -- the thread -------------------------------------------------------------------------------
    def _front(self) -> Any:
        """The window if it is in front and still the same one, otherwise None: then it rests."""
        ground, entry = self.ground, self.reflex["kern"]
        try:
            window = ground.window(ground.front())
        except Exception:  # Windows is just switching
            return None
        return (
            window
            if self.core._fits(entry, window.process, window.title)
            and not window_reason(window.process, window.title, ground.rules)
            else None
        )

    def _execute(self) -> None:
        errors, ground = 0, self.ground
        try:
            while not self.was_stopped():
                if (window := self._front()) is None:
                    self.show((), "")
                    ground.sleep(RESTS_S)
                    continue
                moves_before = self.moves
                self._board_at(window)
                self.run = ReadingRun(
                    self,
                    ground,
                    window,
                    self.fields,
                    self.program,
                    ground.rules,
                    self.was_stopped,
                    tuple(self.reflex["kern"]["mass"]),
                )
                outcome = self.run.execute()
                if self.was_stopped() or outcome.ending in ("stopp", "esc"):
                    break
                # in the middle of its click the user reached for the mouse themselves
                if outcome.ending == "maus":
                    self.set_itself(False)
                    self.morph._only_show(T("mitlesen.maus"))
                # the gatekeeper does not let it click here: showing works all the same
                elif outcome.ending == "gesperrt":
                    if self.itself:
                        self.set_itself(False)
                        self.morph._only_show(T("mitlesen.gesperrt"))
                    ground.sleep(RESTS_S)
                elif outcome.ending in ("fertig", "zeit"):
                    self.reason = "fertig"
                    break
                elif outcome.ending in ("anders", "fehler"):
                    errors = 1 if self.moves > moves_before else errors + 1
                    self.text = outcome.text
                    self.show((), "")
                    if errors >= MAX_ERRORS or outcome.ending == "fehler" and not self.moves:
                        self.reason = "gebrochen"
                        break
                    # a window on top, something faded in at the end of the game: in a moment it is
                    # perhaps there again
                    ground.sleep(AGAIN_S)
        except Exception as error:  # never die silently
            self.reason, self.text = "gebrochen", f"{type(error).__name__}"
            self.morph.log.write("fehler_selbst", wo="mitlesen", grund=repr(error)[:200])
        finally:
            self.done.set()
            self.first.set()
            self.marks.clear()
            self.morph.show_reflex({"art": "reflex", "was": "weg"})
            self.morph.log.write(
                "mitlesen",
                zuege=self.moves,
                selbst=self.made,
                ende=self.reason or "stopp",
                laengstes_ms=self.run.outcome.longest_ms if self.run is not None else 0,
            )
            self.everyday.reading_ended(self)

    # -- what the user wants in between -----------------------------------------------------------
    def set_itself(self, itself: bool) -> None:
        if itself != self.itself:
            self.itself = itself
            self._sign()

    def hears(self, text: str) -> str:
        """The sentence for it, "" means: that meant something else."""
        plain = norm(text)
        if _ENOUGH.match(plain):
            self.halt()
            return T("mitlesen.aus")
        if _ONLY_SHOW.match(plain):
            self.set_itself(False)
            return T("mitlesen.zeige_nur")
        if _YOURSELF.match(plain):
            self.set_itself(True)
            return T("mitlesen.mache_selbst")
        return ""

    def report(self) -> str:
        """For Claude after the start: what it reads and what it shows first."""
        outcome = self.run.outcome if self.run is not None else None
        lines = []
        if self.last[0]:
            view = self.tools.view
            lines.append(
                "Er zeigt jetzt auf "
                + " und ".join(
                    str(
                        tuple(
                            round(value)
                            for value in (*view.to_image(left, top), *view.to_image(right, bottom))
                        )
                    )
                    if view is not None
                    else str((left, top, right, bottom))
                    for left, top, right, bottom in self.last[0]
                )
                + (f", «{self.last[1]}»" if self.last[1] else "")
                + "."
            )
        if outcome is not None and outcome.notes:
            lines.append("notiz: " + " | ".join(outcome.notes)[:1500])
        return "\n".join(lines)


def what_it_reads(reader: Reader) -> list[str]:
    """What the grids look like, in numbers: from that Claude sees whether the fields are right."""
    return (
        reader.core.seen({"felder": reader.fields, "fenster": reader.run.window})
        if reader.run is not None
        else []
    )
