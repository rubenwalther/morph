"""Finding room for shapes, also on a board that is still being written."""

from __future__ import annotations

import copy
import time
from collections.abc import Iterable
from typing import Any

from ..overlay.board import BOARD_FORMS, BoardError
from ..overlay.board_changes import FORMATS
from ..overlay.board_placement import (
    AT_THE_EDGE,
    FULL_HD_HEIGHT,
    GOOD,
    TASKBAR,
    Flow,
    board_size,
    place_shapes,
    pointed_area,
    usable_height,
    wanted_size,
)
from ..overlay.sticky_marks import POINTING_SHAPES
from .board_shapes import SHAPES_PER_PAGE, weight
from .errors import WrongInput
from .results import Answer

FOOT = 86  # image pixels below the board for the spoken sentence
# font sizes: a new board leaves this much room for what Claude is still writing
ROOM_LEFT = (17, 9)


class BoardLayout:
    """Places shapes and moves on to the next page when a board is full."""

    def _w_tafel(
        self, groesse: str = "", wo: str = "", fertig: bool = False, immer: bool | None = None
    ) -> Answer:
        """What the user does with the mouse at the corner, on request (board_changes.py).

        immer: all further boards should stand where this one is now, after moving it; false: again
        wherever there is room.
        """
        if immer is not None:
            text = str(self._w_tafel(groesse, wo)[0]) if groesse or wo else "OK."
            if not self.board_always(immer):
                raise WrongInput("Es steht keine Tafel da")
            return text + (
                " Die nächsten kommen auch dorthin."
                if immer
                else " Jede nächste sucht sich wieder selbst den Platz."
            ), False
        if not groesse and not wo:
            raise WrongInput("tafel braucht groesse, wo oder immer")
        if not self.means_board_now() and not self._has_boards():
            raise WrongInput("Es steht keine Tafel da")
        done = [word for word in (groesse, wo) if word and self.change_board(word)]
        if groesse in FORMATS and groesse not in done and not self.can_rearrange():
            raise WrongInput(
                "Umordnen geht hier nicht, weil auf dieser Tafel etwas auf eine Stelle zeigt oder "
                "Sie noch daran schreiben. groesser, kleiner, ganz und wo gehen"
            )
        if not done:
            return "Sie steht schon so" + (
                ", kleiner könnte man sie nicht mehr lesen." if groesse == "kleiner" else "."
            ), False
        if len(done) == 2 and len(self._board_before) >= 2:  # one wish, one "As it was before"
            self._board_before = [*self._board_before[:-2], self._board_before[-2]]
        return "OK, umgestellt, und alles darauf hat sich nach dem Platz geordnet.", False

    def _prepare_shapes(
        self,
        shapes: list,
        wipe_first: bool,
        sentence_below: bool = False,
        readable: float = 0.36,
        where: str = "",
        without: Iterable[str] = (),
        added: Iterable[dict] = (),
        kind: str = "",
        pointed_at: Iterable[Any] = (),
        arranges: bool | None = None,
        only_own: bool = False,
    ) -> tuple[list, list]:
        """Check the shapes, find room for them (board_placement.py) and convert them to the screen.

        Returns them in image pixels and for the stage. without: numbers of drawings that are about
        to disappear. added: shapes that are about to come and have their place already. kind:
        "gross" for an explanation. pointed_at: areas in the program that must stay free, in
        addition to the marks that are there.
        """
        if self.view is None:
            raise WrongInput("Zuerst ein Bild machen (screenshot)")
        if sum(shape["form"] == "tafel" for shape in shapes) > 1:
            raise WrongInput("nur eine tafel je Aufruf")
        # new objects: the input is part of the conversation with Claude already and must not change
        try:
            shapes = [shape if "mass" in shape else self._prepare_shape(shape) for shape in shapes]
        except BoardError as error:
            raise WrongInput(str(error)) from None
        view, screen, shapes_before = self.view, (self.view.left, self.view.top), shapes
        now = time.monotonic()
        standing = [
            drawing[2]
            for drawing in self.drawings
            if now - drawing[0] < drawing[1]
            and drawing[2].get("schirm") == screen
            and (drawing[2].get("bleibt") and not drawing[2].get("lektion") or not wipe_first)
            and drawing[2].get("nr", "") not in without
        ] + list(added)
        if self.features.notes:  # notes are at the top right: draw nothing over them
            standing = standing + [
                {"form": "kasten", "x": left, "y": top, "x2": mark, "y2": bottom}
                for left, top, mark, bottom in self.features.notes.boxes(
                    view.image_width, view.image_height
                )
            ]
        marks = [
            mark
            for shape in standing
            if "marke" in shape
            and (mark := pointed_area(shape, view.image_width, view.image_height))
        ]
        since, new_board = (
            time.perf_counter(),
            any(shape["form"] == "tafel" and "x" not in shape for shape in shapes),
        )
        choice = (
            None
            if where or self.board_place or not new_board
            else self._board_choice(
                shapes,
                kind,
                [*pointed_at, *(shape for shape in shapes if shape["form"] in POINTING_SHAPES)],
                only_own,
            )
        )
        closed_off = (
            [[near[0] - 12, near[1] - 12, near[2] + 12, near[3] + 12]]
            if (near := self._beside_here()) and new_board
            else []
        )
        shapes = place_shapes(
            shapes,
            view.image_width,
            view.image_height,
            standing,
            self._foot() if sentence_below else 0,
            where or self.board_place,
            self.board_step,
            kind,
            [*pointed_at, *marks, *closed_off],
            self.options.arranges_board if arranges is None else arranges,
            choice,
            self._stays_there() if new_board and not where else None,
        )
        if any(
            shape["y2"] - shape["y"]
            < min(readable / shape.get("ruhig", 1), 0.8)
            * min(usable_height(view.image_height, self._foot()) / FULL_HD_HEIGHT, 1)
            * wanted_size(shape)[1]
            for shape in shapes
            if shape["form"] in BOARD_FORMS
        ):
            # only because it gets out of the way: then rather in its own size
            if choice is not None and not only_own:
                return self._prepare_shapes(
                    shapes_before,
                    wipe_first,
                    sentence_below,
                    readable,
                    where,
                    without,
                    added,
                    kind,
                    pointed_at,
                    arranges,
                    True,
                )
            raise WrongInput(
                "Das ist zu viel auf einmal, es wäre nicht mehr lesbar: weniger Formen, kleinere "
                "Matrizen oder mehrere Schritte"
            )
        if (
            choice is not None
            and (board := next((shape for shape in shapes if shape["form"] == "tafel"), None))
            is not None
        ):
            self._remember_stand(board, choice, since)
        return shapes, self._for_stage(shapes)

    def _new_flow(
        self,
        shapes: list,
        title: str,
        wipe_first: bool,
        where: str,
        without: Iterable[str] = (),
        kind: str = "",
        pointed_at: Iterable[Any] = (),
        only_own: bool = False,
    ) -> list:
        """Begin a board that Claude is still writing. Returns the board and the shapes with their
        place.

        This fixes its size: so large that what comes next has room too. Whatever is added later is
        placed by self._flow.
        """
        view, empty = self.view, {"form": "kasten", "text": "", "mass": (*ROOM_LEFT, 23)}
        scale = usable_height(view.image_height, self._foot()) / FULL_HD_HEIGHT
        board = self._prepare_shapes(
            [
                {"form": "tafel", "text": title},
                *shapes,
                *([empty] if len(shapes) < SHAPES_PER_PAGE else []),
            ],
            wipe_first,
            True,
            0.0,
            where,
            without,
            kind=kind or ("" if any(shape["form"] == "modell" for shape in shapes) else "mittel"),
            pointed_at=pointed_at,
            arranges=False,
            only_own=only_own,
        )[0][0]
        grows = kind == "" and board.get("groesse") == "mittel"
        # the first size in which everything fits, and so many shapes after it
        for size, spare in (
            *(() if self.options.arranges_board else ((1.2, 2), (1.2, 1))),
            (1.0, 2),
            (1.0, 1),
            (GOOD, 0),
            *(
                ()
                if grows
                else ((0.9, 1), (0.8, 0))
                if self.options.arranges_board
                else ((0.8, 1), (0.8, 0), (0.62, 0))
            ),
        ):
            self._flow = flow = Flow(board, size * scale, self.options.arranges_board)
            if (placed := flow.lay_out(shapes)) is not None and (
                not spare or copy.copy(flow).lay_out([empty] * spare) is not None
            ):
                break
        if placed is None and grows:
            return self._new_flow(
                shapes, title, wipe_first, where, without, "gross", pointed_at, only_own
            )
        too_narrow = placed is None and board["groesse"] in AT_THE_EDGE
        too_wide = not kind and board["groesse"] == "gross"  # nothing smaller had a place
        if (too_narrow or too_wide) and self._purpose_of(shapes, kind) != "haupt":
            # The call itself knows everything that goes on the board and finds a narrow place for
            # it. A wide board now would only cover what the user is looking at
            raise WrongInput("wartet auf den Aufruf")
        # only because it gets out of the way
        if (
            placed is None
            and not only_own
            and board["x2"] - board["x"]
            < 0.97
            * board_size(kind or "mittel", view.image_width, view.image_height, self._foot())[0]
        ):
            return self._new_flow(shapes, title, wipe_first, where, without, kind, pointed_at, True)
        if placed is None:  # too large for the board: as usual
            raise WrongInput("wartet auf den Aufruf")
        board["gross"] = size * scale
        return [board, *placed]

    def _growing_board(self) -> int | None:
        """The position in the list of the board Claude is writing on right now; None if it has gone
        meanwhile.
        """
        return next(
            (
                i
                for i, drawing in enumerate(self.drawings)
                if self._flow is not None
                and drawing[2]["form"] == "tafel"
                and all(drawing[2][key] == self._flow.board[key] for key in ("x", "y", "x2", "y2"))
            ),
            None,
        )

    def _into_flow(self, steps: list) -> dict | None:
        """Put the next steps of an explanation on the same board: a page as from _for_board.

        None: no room left.
        """
        if (i := self._growing_board()) is None:
            return self._for_board(steps, "")
        flow, standing, per_step = copy.copy(self._flow), self._on_the_board(), {}
        places = {
            str(shape.get("name") or shape["nr"]).lower(): shape
            for shape in standing
            if shape["form"] != "tafel"
        }
        if (
            sum(weight(shape) for shape in standing)
            + sum(
                weight(shape)
                for shapes in steps
                for shape in shapes
                if str(shape.get("name", "")).lower() not in places
            )
            > SHAPES_PER_PAGE
        ):
            return None
        title = next(
            (shape.get("text", "").lower() for shape in standing if shape["form"] == "tafel"), ""
        )
        for index, shapes in enumerate(steps):
            done = []
            for shape in shapes:
                if shape["form"] == "tafel":
                    if shape["text"].lower() != title:
                        return None
                    continue
                name = str(shape.get("name", "")).lower()
                here = shape if shape["form"] not in BOARD_FORMS or "x" in shape else None
                if here is None and name in places:
                    here = self._in_place_of(
                        shape, places[name], [other for key, other in places.items() if key != name]
                    )
                if here is None:
                    if (placed := flow.lay_out([shape])) is None:
                        return None
                    here = placed[0]
                if name:
                    places[name] = here
                done.append(here)
            per_step[index] = (done, self._for_stage(done))
        return {
            "ab": 0,
            "je": per_step,
            "weiter": standing,
            "fluss": flow,
            "brett": self.drawings[i][2],
        }

    def _foot(self) -> int:
        """How much stays free below the board: the spoken sentence stands there (image pixels)."""
        return max(FOOT, round(0.16 * self.view.image_height) - TASKBAR)

    def _redraw(self) -> None:
        """Draw everything on the board of this screen again, finished at once: it has just come
        from another one.
        """
        now, standing = time.monotonic(), self._standing()
        self.stage.send({"art": "wischen", "nur": "alle"})
        groups: dict[tuple, list] = {}
        for since, duration, shape in standing:
            groups.setdefault(
                (
                    shape.get("bleibt") is True,
                    shape.get("lektion") is True,
                    round(duration - (now - since)),
                ),
                [],
            ).append(shape)
        for (stays, lesson, rest), shapes in groups.items():
            raw = [
                {
                    key: value
                    for key, value in shape.items()
                    if key not in ("bleibt", "lektion", "schirm")
                }
                for shape in shapes
            ]
            self.stage.send(
                {
                    "art": "zeichne",
                    "formen": self._for_stage(raw),
                    "dauer_ms": max(rest, 1) * 1000,
                    "bleibt": stays,
                    "sofort": True,
                    **({"lektion": True} if lesson else {}),
                }
            )
