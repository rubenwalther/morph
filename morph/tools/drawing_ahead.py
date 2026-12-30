"""Drawing while Claude is still writing the call (see live_drawing.py)."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from ..desktop.screens import on_the_board
from ..overlay.board import BOARD_FORMS, BoardError, prepare_shape
from ..overlay.board_placement import AT_THE_EDGE, BOARD_PLACES, TOGETHER
from .board_shapes import STAYS_S
from .errors import WrongInput
from .tool_list import _SHAPE
from .validation import _is_number, check_schema

if TYPE_CHECKING:
    from ..brain.live_drawing import PartialInput

# this much room for a model that only comes into being part by part: enough for every one, so that
# its field never moves; the second for a surface with the names above it
MODEL_FIELD = ((38, 16), (25, 22))


class DrawingAhead:
    """Draws the first shapes early and adds the rest when the call is complete."""

    # -- drawn ahead, while Claude is still writing (live_drawing.py) ------------------------------
    def may_draw_ahead(self) -> bool:
        """Whether drawing ahead is allowed: the same limits as in run_tool.

        The call itself only comes when Claude has finished writing.
        """
        return not (
            self.stop.is_set()
            or self.task.teaches_routine
            or self.task.plan is not None
            or self.view is None
            or self.user.talks_over()
        )

    def drew_ahead(self, name: str) -> None:
        """The first shape can be seen: that is the first action of this task (stopwatch, log)."""
        self.first_tool = self.first_tool or name
        if self.first_action_at is None:
            self._first_action(self.clock())

    def _undo_ahead(self, call: PartialInput | None, error: BaseException) -> None:
        """The call itself did not go through: leave no half drawing.

        What was explained already stays, and Claude learns it.
        """
        if call is not None and call.name == "zeichne":
            self.take_ahead(call)
        if self._explained_steps and isinstance(error, WrongInput):
            error.args = (
                f"{error}. Die ersten {len(self._explained_steps)} Schritte hat der Nutzer schon "
                f"gehört. Schicken Sie `erklaere` nochmals ganz, mit diesen Schritten "
                f"unverändert: Sie werden übersprungen.",
            )
        self.end_lesson()

    def take_ahead(self, call: PartialInput) -> None:
        numbers = {shape["nr"] for shape in call.placed}
        self._take_away([shape for _, _, shape in self._standing() if shape.get("nr") in numbers])

    def _only_board(self, shapes: list) -> list[dict]:
        """Check and measure as usual, but only board shapes without coordinates of their own.

        Everything else depends on something that is still to come. A model is only remembered when
        it is complete.
        """
        for shape in shapes:
            check_schema(shape, _SHAPE, "formen")
            if (
                shape["form"] not in BOARD_FORMS
                and shape["form"] != "tafel"
                or {"x", "y", "x2", "y2", "vorlage", "ohne", "zoom"} & set(shape)
            ):
                raise WrongInput("wartet auf den Aufruf")
        try:
            return [
                self._prepare_shape(shape) if shape["form"] == "abbildung" else prepare_shape(shape)
                for shape in shapes
            ]
        except BoardError as error:
            raise WrongInput(str(error)) from None

    def _start_ahead(self, call: PartialInput, raw: list) -> None:
        """Put the first shapes on a new board that also has room for what comes next.

        If there is a board already, only the call itself goes on drawing there.
        """
        where, fresh_board = (
            str(call.details.get("wo") or ""),
            call.details.get("vorher_wischen") is True,
        )
        if self._on_the_board() and not fresh_board or where and where not in BOARD_PLACES:
            raise WrongInput("wartet auf den Aufruf")
        from ..overlay.board_arrangement import named

        title = raw.pop(0)["text"] if raw[0]["form"] == "tafel" else ""
        if self._is_this_board(title):  # only what is different about it changes
            raise WrongInput("wartet auf den Aufruf")
        shapes = self._new_flow(named(raw, title), title, fresh_board, where)
        if fresh_board:
            self._new_topic()
        duration: Any = call.details.get("dauer_s")
        stay = call.details.get("bleiben") is True
        self._place_ahead(
            call,
            shapes,
            STAYS_S
            if stay
            else min(max(float(duration) if _is_number(duration) else 0, 120), STAYS_S),
            stay,
        )

    def _place_ahead(self, call: PartialInput, shapes: list, seconds: float, stay: bool) -> None:
        shapes = [dict(shape) for shape in shapes]
        drawn = self._for_stage(shapes)
        self._place(shapes, drawn, {}, seconds, stay)
        call.placed += shapes
        call.drawn += drawn

    @on_the_board
    def begin_ahead(self, call: PartialInput, shapes: list) -> bool:
        self._start_ahead(call, self._only_board(shapes))
        call.raw = shapes
        return True

    @on_the_board
    def add_ahead(self, call: PartialInput, shapes: list) -> bool:
        """Add shapes to the same board.

        False: they do not fit any more, then the call itself arranges everything.
        """
        if not self._add_shapes(call, self._only_board(shapes)):
            return False
        call.raw = [*call.raw, *shapes]
        return True

    def _add_shapes(self, call: PartialInput, raw: list) -> bool:
        """A board that stepped aside to the edge does not grow back over what the user is looking
        at, as long as more is to come: the call itself knows how much room it needs.
        """
        i = self._growing_board()
        if i is None or any(shape["form"] == "tafel" for shape in raw) or self._replaced(raw):
            return False
        while (placed := self._flow.lay_out(raw)) is None:
            board = self.drawings[i][2]
            if board["groesse"] in AT_THE_EDGE or not self._more_room(board):
                return False
        # _place gives them the time of the board
        self._place_ahead(call, placed, 120, bool(self.drawings[i][2].get("bleibt")))
        return True

    def _take_in(self, call: PartialInput, shapes: list) -> bool:
        """The call is complete, and its last shapes have no room beside what is up: the board
        arranges itself anew with them where it stands and grows only if it has to, instead of
        being drawn a second time somewhere else.
        """
        self._flow = None  # nobody is writing on it any more
        raw = self._only_board(shapes)
        while (board := self._board_of(call)) is not None:
            if (placed := self._fit_in(board, raw, TOGETHER)) is not None:
                self._place_ahead(call, placed, 120, bool(board.get("bleibt")))
                return True
            if board["groesse"] in ("gross", "ganz") or not self._more_room(board):
                break
        return False

    def _board_of(self, call: PartialInput) -> dict | None:
        """The board that was begun for this call, as it stands now; None: it is gone."""
        number = call.placed[0]["nr"]
        return next((shape for _, _, shape in self.drawings if shape.get("nr") == number), None)

    @on_the_board
    def model_ahead(self, call: PartialInput, before: list, shape: dict) -> bool:
        """Draw a model that Claude is still writing.

        Its field is large enough from the beginning: it never moves, and the model in it glides to
        the right size.
        """
        model = self._only_board([shape])[0]
        if call.model is None:
            field = MODEL_FIELD[any(part["art"] == "flaeche" for part in model["teile"])]
            model |= {
                "mass": (
                    max(model["mass"][0], field[0]),
                    max(model["mass"][1], field[1]),
                    model["mass"][2],
                )
            }
            if not call.raw:
                self._start_ahead(call, [*self._only_board(before), model])
            else:  # title and sentence are there already
                from ..overlay.board_arrangement import named

                part = next((part for part in call.placed if part["form"] == "tafel"), {})
                if not self._add_shapes(
                    call,
                    named(
                        [
                            *(
                                placed_shape
                                for placed_shape in call.placed
                                if placed_shape["form"] != "tafel"
                            ),
                            model,
                        ],
                        part.get("text", ""),
                    )[-1:],
                ):
                    return False
            call.raw, call.model = before, {"stelle": len(before), "gezeigt": model["teile"]}
        else:
            # what is there already stays exactly so, otherwise the stage would build it anew each
            # time. What lies on a surface belongs to exactly this one, though
            if not any(part["art"] == "flaeche" for part in model["teile"]):
                model["teile"] = [
                    *call.model["gezeigt"],
                    *model["teile"][len(call.model["gezeigt"]) :],
                ]
            if not self._continue_model(call, {"teile": model["teile"]}):
                return False
        call.model |= {"teile": len(shape["teile"]), "gezeigt": model["teile"], "ab": call.clock()}
        return True

    def _continue_model(
        self, call: PartialInput, change: dict, highlighted: Iterable[Any] = ()
    ) -> bool:
        """Change the model in its place. False: it is not there any more ("Wipe it away")."""
        i = self._model()
        if i is None or self.drawings[i][2].get("nr") != call.placed[-1]["nr"]:
            return False
        self._note_change(i, change)
        self.stage.send(
            {
                "art": "raum",
                "aendern": change,
                **({"hervor": list(highlighted)} if highlighted else {}),
            }
        )
        return True

    @on_the_board
    def finish_model_ahead(self, call: PartialInput, shape: dict) -> bool:
        model = self._only_board([shape])[0]
        change = {
            key: model[key]
            for key in (
                "text",
                "teile",
                "zoom",
                "schnitt",
                "zerlegt",
                "blick",
                "blick_frei",
                *(key for key in ("farbe", "achsen", "hinweis") if key in model),
            )
        }
        if not self._continue_model(call, change, model.get("hervor") or ()):
            return False
        call.placed[-1] |= change
        call.raw = [*call.raw, shape]
        return True

    def _finish_drawing(
        self,
        call: PartialInput,
        shapes: list,
        wipe_first: bool,
        seconds: float,
        stay: bool,
        where: str,
        more: list | None = None,
    ) -> str | None:
        """The call itself, and a part is there already: add the rest, checked as always.

        None: it does not fit together.
        """
        done = len(call.raw)
        if (
            shapes[:done] != call.raw
            or where != str(call.details.get("wo") or "")
            or bool(stay) != (call.details.get("bleiben") is True)
        ):
            return None
        try:
            if call.model is not None and done == call.model["stelle"]:
                if (
                    len(shapes) <= done
                    or shapes[done].get("form") != "modell"
                    or not self.finish_model_ahead(call, shapes[done])
                ):
                    return None
                done += 1
            rest = shapes[done:]
            if rest and not self.add_ahead(call, rest) and not self._take_in(call, rest):
                return None
        except WrongInput:  # the ordinary way says exactly what is wrong
            return None
        numbers = {shape["nr"] for shape in call.placed}
        # wiped away meanwhile
        if {shape.get("nr") for shape in self._on_the_board()} & numbers != numbers:
            return None
        if wipe_first and call.details.get("vorher_wischen") is not True:
            self._take_away(
                [
                    shape
                    for _, _, shape in self._standing()
                    if shape.get("nr") not in numbers
                    and (not shape.get("bleibt") or shape.get("lektion"))
                ]
            )
        for shape in shapes:
            if shape["form"] == "modell":
                self._prepare_shape(shape)  # remembers it, now it is complete
        self._hold(STAYS_S if stay else min(max(float(seconds), 5), STAYS_S))
        self._attach_details(more, numbers)
        # finished with it: now everything arranges itself by the room there is
        self._flow = None
        if (board := self._board_of(call)) is not None:
            self._straighten(board)
        return self._drawn_text(
            [drawing[2] for drawing in self.drawings if drawing[2].get("nr") in numbers],
            call.drawn,
            {},
            [],
            False,
            stay,
        )

    def _attach_details(self, more: list | None, numbers: set) -> None:
        """Attach the details to what is there already.

        They can only be seen when the board is large (board_arrangement.py).
        """
        if more and self.options.arranges_board:
            from ..overlay.board_arrangement import add_details

            self.drawings = [
                (since, duration, dict(shape))
                if shape.get("nr") in numbers
                else (since, duration, shape)
                for since, duration, shape in self.drawings
            ]
            add_details(
                more, [shape for _, _, shape in self.drawings if shape.get("nr") in numbers]
            )
