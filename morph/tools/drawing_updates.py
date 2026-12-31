"""Changing what is already on the board instead of drawing it a second time."""

from __future__ import annotations

import time
from collections.abc import Iterable

from ..graphics import motion
from ..graphics.saved_models import describe_parts
from ..overlay.board import BOARD_FORMS, BoardError, in_place_of, prepare_shape
from ..overlay.board_placement import MARGIN, TASKBAR, TITLE_BAR, inner_area
from .board_shapes import STAYS_S, name_of, outline
from .errors import WrongInput

# twice under the same title means the same thing; two matrices "A =" do not
ONCE_PER_TITLE = (
    "tafel",
    "modell",
    "liste",
    "tabelle",
    "netz",
    "zeitstrahl",
    "skizze",
    "balken",
    "anteile",
)


class DrawingUpdates:
    """Finds the shape a new one replaces and puts it in the same place."""

    def _covers_old(self, shapes: list, without: Iterable[str] = ()) -> list[dict]:
        """What has to make room for new shapes when there was no free room left.

        Only what fades soon anyway. If a new shape reaches onto a board that it does not belong to,
        that board goes with everything on it.
        """
        old_shapes = [
            shape
            for _, _, shape in self._standing()
            if (not shape.get("bleibt") or shape.get("lektion"))
            and shape.get("nr")
            and shape["nr"] not in without
        ]

        def overlap(standing: dict, second: dict) -> float:
            return max(
                min(standing["x2"], second["x2"]) - max(standing["x"], second["x"]), 0
            ) * max(min(standing["y2"], second["y2"]) - max(standing["y"], second["y"]), 0)

        new_shapes = [
            shape for shape in shapes if shape["form"] in BOARD_FORMS or shape["form"] == "tafel"
        ]
        gone = [
            standing
            for standing in old_shapes
            if standing["form"] in BOARD_FORMS
            and any(
                overlap(fresh, standing)
                > 0.15 * min(overlap(fresh, fresh), overlap(standing, standing))
                for fresh in new_shapes
            )
        ]
        boards = [
            standing
            for standing in old_shapes
            if standing["form"] == "tafel"
            and any(
                0.05 * overlap(fresh, fresh)
                < overlap(fresh, standing)
                < (9 if fresh["form"] == "tafel" else 0.95) * overlap(fresh, fresh)
                for fresh in new_shapes
            )
        ]
        return (
            gone
            + boards
            + [
                shape
                for shape in old_shapes
                if shape not in gone
                and shape not in boards
                and any(self._on_board(outline(shape), [board]) for board in boards)
            ]
        )

    @staticmethod
    def _overlap(first: dict, second: dict) -> bool:
        def overlap(first: dict, second: dict) -> float:
            return max(min(first["x2"], second["x2"]) - max(first["x"], second["x"]), 0) * max(
                min(first["y2"], second["y2"]) - max(first["y"], second["y"]), 0
            )

        return (
            first["form"] in BOARD_FORMS
            and second["form"] in BOARD_FORMS
            and "x2" in first
            and "x2" in second
            and overlap(first, second) > 0.15 * min(overlap(first, first), overlap(second, second))
        )

    @staticmethod
    def _is_the_same(standing_shape: dict, shape: dict) -> bool:
        """Does it say exactly what is there already?"""
        ignored = {"steht"}
        # it stands the way it found room on the board (board_arrangement.py)
        if standing_shape.get("ruhig"):
            from ..overlay.board_arrangement import calm, original_shape

            standing_shape, shape, ignored = (
                original_shape(standing_shape),
                calm(shape),
                {
                    "steht",
                    "mass",
                    "titel",
                    "titelzeilen",
                    *(("zeilen",) if standing_shape.get("schlicht") else ()),
                },
            )
        return all(
            standing_shape.get(key) == value for key, value in shape.items() if key not in ignored
        )

    def _is_unchanged(self, standing_shape: dict, shape: dict) -> bool:
        """The user need not watch this being drawn again. A board counts by its title."""
        return (
            standing_shape["form"] == shape["form"]
            and "x" not in shape
            and (
                standing_shape.get("text", "").lower() == shape["text"].lower()
                if shape["form"] == "tafel"
                else shape["form"] in BOARD_FORMS and self._is_the_same(standing_shape, shape)
            )
        )

    def _is_this_board(self, title: str) -> bool:
        """Is a board with this title there already?"""
        return bool(title) and any(
            board.get("text", "").lower() == title.lower() for board in self._boards()
        )

    def _clear_for(self, shapes: list) -> bool:
        """Claude wipes first and sends the same board again: only what is no longer on it goes.

        False: it is another one.
        """
        if not any(
            shape["form"] == "tafel" and self._is_this_board(shape["text"]) for shape in shapes
        ):
            return False
        stay = {shape["nr"] for shape in self._replaced(shapes).values()}
        self._take_away(
            [
                shape
                for _, _, shape in self.drawings
                if shape.get("nr") not in stay and (not shape.get("bleibt") or shape.get("lektion"))
            ]
        )
        return True

    def _replaced(self, shapes: list) -> dict[int, dict]:
        """Which shape replaces one that is there: the same name, or the same thing under the same
        title again. Otherwise it would be there twice.

        The number of a drawing ("f1") is its name only if it has no other (name_of). Claude likes
        to call a formula "f1" as well: that must not take the board away, which has the number f1.
        """
        standing, replaced = [shape for _, _, shape in self._standing() if shape.get("nr")], {}
        for i, shape in enumerate(shapes):
            left_over, name = (
                [
                    standing_shape
                    for standing_shape in standing
                    if standing_shape not in replaced.values()
                ],
                str(shape.get("name", "")).strip().lower(),
            )
            old = next(
                (
                    standing_shape
                    for standing_shape in left_over
                    if name == name_of(standing_shape).lower()
                    and (shape["form"] == "tafel") == (standing_shape["form"] == "tafel")
                ),
                None,
            )
            if (
                old is None
                and not name
                and (shape["form"] in BOARD_FORMS or shape["form"] == "tafel")
                and "x" not in shape
            ):
                old = next(
                    (
                        standing_shape
                        for standing_shape in left_over
                        if standing_shape["form"] == shape["form"]
                        and (
                            shape["form"] in ONCE_PER_TITLE
                            and shape["text"]
                            and standing_shape.get("text", "").lower() == shape["text"].lower()
                            or shape["form"] != "tafel"
                            and self._is_the_same(standing_shape, shape)
                        )
                    ),
                    None,
                )
            if old is not None:
                replaced[i] = old
        return replaced

    def _board_under(self, shape: dict) -> dict | None:
        return next(
            (
                board
                for _, _, board in self._standing()
                if board["form"] == "tafel"
                and board is not shape
                and self._on_board(outline(shape), [board])
            ),
            None,
        )

    def _in_place_of(self, shape: dict, old: dict, others: list) -> dict | None:
        """Put the shape exactly where the old one is; None if there is no readable room or it
        should go elsewhere.
        """
        if shape["form"] not in BOARD_FORMS and shape["form"] != "tafel":
            return {**{key: old[key] for key in ("x", "y", "x2", "y2") if key in old}, **shape}
        if "x" in shape or "x2" not in old:
            return None
        if old.get("ruhig"):
            from ..overlay.board_arrangement import calm, named

            shape = calm(shape)
            if old.get("stumm"):
                shape = named([shape], "ja")[0]
        place = {key: old[key] for key in ("x", "y", "x2", "y2")}
        if shape["form"] == "tafel" or old["form"] == "tafel":
            return {**shape, **place} if shape["form"] == old["form"] else None
        board, view = self._board_under(old), self.view
        taken = [
            (other["x"], other["y"], other["x2"], other["y2"])
            for other in others
            if other["form"] in BOARD_FORMS and "x2" in other
        ] + (
            list(self.features.notes.boxes(view.image_width, view.image_height))
            if self.features.notes
            else []
        )
        if board and "titelfeld" in board and board.get("text"):
            x, y, width, height = board["titelfeld"]
            taken.append(
                (board["x"] + x, board["y"] + y, board["x"] + x + width, board["y"] + y + height)
            )
        if board and board.get("groesse"):  # its size is fixed
            limits = inner_area(board)
        # a board whose place Claude named grows to the right and downwards; left and top stay,
        # because its title is there
        else:
            left, top = (
                (board["x"] + 18, board["y"] + (TITLE_BAR if board.get("text") else 18))
                if board
                else (MARGIN, MARGIN)
            )
            limits = (left, top, view.image_width - MARGIN - 18, view.image_height - TASKBAR - 18)
        where = in_place_of(shape, old, taken, limits)
        return (
            {
                **shape,
                **dict(zip(("x", "y", "x2", "y2"), where, strict=False)),
                **({"frei": True} if board and board.get("groesse") else {}),
            }
            if where
            else None
        )

    def _prepare_shape(self, shape: dict) -> dict:
        """Prepare a shape, after completing a model with a template from memory.

        If it is on the board already, the stage does not build it up again but goes on there
        (steht: under which title).
        """
        if shape["form"] == "abbildung" and self.features.papers is not None:
            return self.features.papers.board_shape(shape)
        if shape["form"] != "modell" or self.features.models is None:
            return prepare_shape(shape)
        full, shown = self.features.models.resolve(shape)
        prepared, template = prepare_shape(shown), self.features.models.template(shape)
        self.features.models.remember(full)
        with self._board_lock:  # "Wipe it away" comes from another thread
            present = self.drawings[i][2]["text"] if (i := self._model()) is not None else ""
        return (
            {**prepared, "steht": present}
            if present and present in (prepared["text"], template)
            else prepared
        )

    def _keep_longer(self, i: int, seconds: float) -> int:
        """The model i and what was drawn with it stay at least this much longer; returns the rest
        in milliseconds.
        """
        since, duration, _ = self.drawings[i]
        now = time.monotonic()
        rest = max(duration - (now - since), seconds)
        self.drawings = [
            (now, rest, drawing[2]) if abs(drawing[0] - since) < 1 else drawing
            for drawing in self.drawings
        ]
        return int(rest * 1000)

    def _rebuild(self, shape: dict, seconds: float, stay: bool) -> str | None:
        """The same model is on the board already: change it in its place. None if it is not there.

        What Claude does not name stays as it is, even if the user has cut it open meanwhile.
        """
        if (i := self._model()) is None or not shape.get("vorlage"):
            return None
        try:
            full, shown = self.features.models.resolve(shape)
            prepared = prepare_shape(shown)
        except BoardError as error:
            raise WrongInput(str(error)) from None
        old = self.drawings[i][2]
        if (
            self.features.models.template(shape) != old["text"]
            or stay
            and not old.get("bleibt")
            or old.get("schirm") != (self.view and (self.view.left, self.view.top))
        ):
            return None
        change = {
            key: prepared[key]
            for key in (
                "text",
                "teile",
                "zoom",
                "mit",
                *(key for key in ("schnitt", "zerlegt", "farbe") if key in shape),
                *(("blick", "blick_frei") if "blick" in shape else ()),
            )
        }
        # the way to the finer parts only works on the assembled model
        if len(prepared["mit"]) and old.get("zerlegt") and "zerlegt" not in change:
            change["zerlegt"] = False
        rest = self._keep_longer(i, STAYS_S if stay else min(max(float(seconds), 5), STAYS_S))
        self._note_change(i, change)
        self.stage.send(
            {
                "art": "raum",
                "aendern": change,
                "dauer_ms": rest,
                **(
                    {"hervor": prepared["hervor"]}
                    if prepared["hervor"] and not prepared["zoom"]
                    else {}
                ),
            }
        )
        self._hold(min(max(float(seconds), 5), STAYS_S))
        self.features.models.remember(full)
        return (
            f"OK, am stehenden Modell geändert. Teile: {describe_parts(prepared['teile'])}."
            + motion.collisions(prepared["teile"])
            + "".join(f" {hint}" for hint in prepared.get("hinweis", ()))
        )

    def _note_change(self, i: int, change: dict) -> None:
        since, duration, shape = self.drawings[i]
        motion.keep_running(shape, change, self.said)
        self.drawings[i] = (since, duration, {**shape, **change})
