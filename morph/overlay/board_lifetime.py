"""When does what is on the board disappear?

Up to v8 every new sentence wiped it at once unless it sounded like the board. That guessed wrong
too often: "Das stimmt nicht", "Mach da noch einen Generator dran", and the model was gone before
Claude even answered. Now such a sentence only makes a note. What Claude then really does decides:
  it goes on drawing (same name, a template, something on the same topic)    everything stays, the
  new part is added
  it draws or explains something else                                        the old drawing goes
  right before the new one appears
  it acts in a window that the board covers                                  the board goes
  it only answers in words                                                   the board stays until
  its time is up It is certain in two cases, and there it stays as it was: if the sentence sounds
  like the board (saved_models.means_board), it stays. If it clearly asks for something else ("Öffne
  Spotify"), it goes at once.

The same applies to the spot Morph last pointed at: "Übersetz mir das" or "Und was heisst das?" is
about exactly that. It goes as soon as Claude shows, draws or does something else in a window,
otherwise shortly after the last word of the answer.
"""

from __future__ import annotations

import re
import time
from typing import Any

from ..graphics.saved_models import _ABOUT_IT as ABOUT_IT
from ..graphics.saved_models import _SOMETHING_ELSE as SOMETHING_ELSE
from ..graphics.saved_models import core_of, words_on
from .board import BOARD_FORMS

# if the sentence is about the board, it stays at least this long: Claude needs a moment before it
# goes on drawing
HOLD_S = 60
MARK_STAYS_S = 4.0  # an earlier mark stays this long after the last word of the answer
# Claude gets this many characters about the parts of a model if the sentence does not sound like it
# is about them
SHORT_PARTS = 500
# Does the sentence point at something on the board ("Das stimmt nicht", "da noch einen dran")? Only
# decides if Claude draws something without a name and without a relation to it
_REFERS = re.compile(
    r"\b(?:da|dran|drauf|drin|noch|nicht so|so nicht|fehl(?:t|en|er)\w*|falsch\w*|richtig\w*|"
    r"stimmt|verbinde\w*|zusammen\w*|teile?n?|anders|besser|there|too|also|missing|wrong|right|"
    r"fix|another|connect\w*|parts?)\b",
    re.I,
)

# methods of the tools object that draw while Claude is still writing (tools/drawing_ahead.py)
DRAW_AHEAD = frozenset({"begin_ahead", "add_ahead", "model_ahead", "finish_model_ahead"})


def names_shape(sentence: str, shape: dict) -> bool:
    """Does the sentence name something that is on this drawing? "Was macht die Turbine genau?" """
    stem_text = core_of(sentence)
    names = [
        shape.get("text", ""),
        *(word for word in words_on(shape) if len(core_of(word)) > 3 and len(word.split()) < 5),
    ]
    return any(
        len(stem) > 2 and re.search(rf"\b{re.escape(stem)}(?:e|en|er|es|ern|n|s)?\b", stem_text)
        for stem in map(core_of, names)
    )


class BoardLifetime:
    """For the tools (through screens.BoardPlace): what waits for its verdict after the last
    sentence.
    """

    # numbers of the drawings that go as soon as something else really comes
    _noted: frozenset = frozenset()
    # the board of an earlier explanation: it only goes if Morph works in a window below it
    _old_lesson: frozenset = frozenset()
    _talks_about_it = False  # did the sentence sound as if it was about the board?

    # from the other parts of the tools object
    marks: Any
    stage: Any
    voice: Any
    said: Any
    drawings: list
    _board_lock: Any
    _corner_screen: Any
    _drop_lesson: Any
    _has_been: Any
    _hold: Any
    _is_same: Any
    _mapping: Any
    _mapping_of: Any
    _on_board: Any
    _standing_on_screen: Any
    _take_away: Any
    _thread_place: Any
    _wished: Any
    _work_frame: Any

    def note_for_later(self, sentence: str) -> bool:
        """A new task, and meint_tafel does not say yes.

        True: the board stays for now. False: it goes at once.
        """
        shown = [
            shape
            for shape in self._standing_on_screen()
            if shape.get("nr") and not shape.get("bleibt")
        ]
        self._noted, self._talks_about_it = (
            frozenset(),
            bool(_REFERS.search(sentence) or ABOUT_IT.search(sentence)),
        )
        if not shown or not sentence.strip() or SOMETHING_ELSE.search(sentence.strip()):
            return False
        self._noted = frozenset(shape["nr"] for shape in shown)
        for screen in (
            {shape.get("schirm") for shape in shown}
            if self._talks_about_it or len(sentence.split()) <= 3
            else ()
        ):
            with self._corner_screen(self._mapping_of(screen) or self._thread_place):
                self._hold(HOLD_S)
        return True

    # -- the mark from before ---------------------------------------------------------------------
    _old_marks: frozenset = frozenset()  # marks that were there before this sentence
    _marks_quiet_since: float = 0.0  # since when Morph has been silent

    def marks_wait(self, sentence: str, only_shown: bool = False) -> bool:
        """A new sentence: maybe it is about the spot Morph has just shown.

        False: the mark goes at once. only_shown: the sentence sounds like the board, then a circle
        drawn by Claude belongs to it and stays too; only the spot from `zeige` goes after the
        answer.
        """
        self._old_marks = (
            frozenset()
            if not sentence.strip() or SOMETHING_ELSE.search(sentence.strip())
            else frozenset(self.marks.still_shown() if only_shown else self.marks.passing())
        )
        self.marks.hold(self._old_marks, HOLD_S)
        return bool(self._old_marks)

    def remove_old_marks(self) -> None:
        ids, self._old_marks = self._old_marks, frozenset()
        if ids:
            self.marks.take_away(ids)
            with self._board_lock:
                self.drawings = [
                    drawing for drawing in self.drawings if drawing[2].get("marke") not in ids
                ]

    def marks_after_answer(self) -> None:
        """From the key loop: the answer is over and Morph showed nothing new."""
        if not self._old_marks:
            return
        speaking = getattr(self.voice, "speaking", None)
        if self._has_been is not None or speaking is not None and speaking.is_set():
            self._marks_quiet_since = time.monotonic()
        elif time.monotonic() - self._marks_quiet_since > MARK_STAYS_S:
            self.remove_old_marks()

    def _waiting_shapes(self) -> list[dict]:
        return (
            [shape for shape in self._standing_on_screen() if shape.get("nr") in self._noted]
            if self._noted
            else []
        )

    def judge_board(self, name: str, shapes: list[dict], names: list[str]) -> None:
        """Before every drawing and explanation (@an_der_tafel).

        shapes: what comes; names: what it points at. While streaming only the beginning is known:
        if it is not clear yet nothing changes, and the whole call decides.
        """
        if not (standing := self._waiting_shapes()):
            return
        is_streaming = name in DRAW_AHEAD
        # it points at spots in the image, where the board cannot be seen
        if (
            name == "_w_zeichne"
            and shapes
            and all(
                shape.get("form") not in BOARD_FORMS
                and shape.get("form") != "tafel"
                and "x" in shape
                for shape in shapes
            )
        ):
            if self._talks_about_it or not any(
                {"x2", "y2"} <= set(shape)
                and self._on_board(
                    shape,
                    [
                        drawing
                        for drawing in standing
                        if drawing.get("schirm") == self._image_place()
                    ],
                )
                for shape in shapes
            ):
                return
            belongs: bool | None = False
        else:
            belongs = self._belongs_to_board(shapes, names, standing, is_streaming)
        if belongs is None:
            return
        if belongs:
            self._noted, self._about_board = frozenset(), True
            return
        if not self._wished:
            self.board_mapping = None  # something new goes where Morph is working
        # an explanation cleans up by itself after it has been planned (lessons.py)
        if name in ("_w_erklaere", "explain_further"):
            self._noted = frozenset()
        else:
            self._remove_noted()

    def _belongs_to_board(
        self, shapes: list[dict], names: list[str], standing: list[dict], is_streaming: bool
    ) -> bool | None:
        """None: not clear yet."""
        lowered = {str(name).strip().lower() for name in names}
        # the background without a title belongs to what is on it
        standing = [shape for shape in standing if shape["form"] != "tafel" or shape.get("text")]
        if any(
            lowered
            & {str(shape.get(k, "")).lower() for k in ("name", "nr", "text") if shape.get(k)}
            for shape in standing
        ):
            return True
        model = next((shape for shape in standing if shape["form"] == "modell"), None)
        # the model is built from scratch: it should grow like any other instead of appearing only
        # when everything is written
        if (
            is_streaming
            and standing == [model]
            and any(
                new_shape.get("form") == "modell" and self._is_same(new_shape, model)
                for new_shape in shapes
            )
        ):
            return False
        if (
            any(self._is_same(new_shape, shape) for new_shape in shapes for shape in standing)
            or model is not None
            and any(new_shape.get("statt") and not new_shape.get("vorlage") for new_shape in shapes)
        ):
            return True
        # another model, a board with a new title
        if any(
            new_shape.get("form") == "modell"
            or new_shape.get("form") == "tafel"
            and str(new_shape.get("text") or "").strip()
            for new_shape in shapes
        ):
            return False
        if is_streaming and not shapes:
            return None
        topic = " ".join(
            word
            for new_shape in shapes
            for word in (str(new_shape.get("text") or ""), *words_on(new_shape))
        )
        return any(names_shape(topic, shape) for shape in standing) or self._talks_about_it

    def is_other_topic(self, title: str) -> bool:
        """Does the sentence itself name what the explanation is about, and nothing of it is on the
        board ("Wie hängen Strom und Spannung zusammen?" next to a wind turbine)?
        """
        return (
            bool(title and self.said)
            and names_shape(self.said[-1], {"form": "tafel", "text": title})
            and not any(names_shape(title, shape) for shape in self._standing_on_screen())
        )

    def _image_place(self) -> tuple | None:
        return (self._mapping.left, self._mapping.top) if self._mapping is not None else None

    def has_worked(self) -> None:
        """Morph has just acted in a window.

        If the board covers it, it goes; also if Windows does not know the window.
        """
        standing, old_lesson = (
            self._waiting_shapes(),
            [shape for shape in self._standing_on_screen() if shape.get("nr") in self._old_lesson]
            if self._old_lesson
            else [],
        )
        if not standing and not old_lesson:
            return
        if (frame := self._work_frame) is not None:
            _, left, top, right, bottom = frame

            def covers(shape: dict) -> bool:
                if (mapping := self._mapping_of(shape.get("schirm"))) is None or "x2" not in shape:
                    return True
                (x, y), (x2, y2) = (
                    mapping.to_screen(shape["x"], shape["y"]),
                    mapping.to_screen(shape["x2"], shape["y2"]),
                )
                wide, high = min(x2, right) - max(x, left), min(y2, bottom) - max(y, top)
                return bool(wide > 8 and high > 8)

            standing, old_lesson = (
                standing if any(map(covers, standing)) else [],
                old_lesson if any(map(covers, old_lesson)) else [],
            )
        if standing:
            self._remove_noted()
        # otherwise after an explanation the board would cover the mail Morph is writing for another
        # five minutes
        if old_lesson:
            self._old_lesson = frozenset()
            self.marks.clear("lektion")
            self._drop_lesson()

    def _remove_noted(self) -> None:
        with self._board_lock:
            gone, self._noted = self._waiting_shapes(), frozenset()
            if not gone:
                return
            if all(
                shape in gone for shape in self._standing_on_screen() if not shape.get("bleibt")
            ):
                self.stage.send({"art": "wischen", "nur": "dirigent"})
                numbers = {shape["nr"] for shape in gone}
                self.drawings = [
                    drawing for drawing in self.drawings if drawing[2].get("nr") not in numbers
                ]
            else:  # something was added in this task already
                self._take_away(gone)

    def noted_text(self) -> str:
        """For Claude, below the list of what is on the board."""
        return (
            (
                "Meint der Auftrag das, zeichnen Sie daran weiter: gleicher name, bei modell "
                "vorlage; alles Übrige bleibt stehen. Zeichnen Sie etwas anderes, räumt das "
                "Programm "
                "das Alte selbst weg."
            )
            if self._waiting_shapes()
            else ""
        )

    def parts_length(self) -> int:
        return SHORT_PARTS if self._noted and not self._talks_about_it else 1800
