"""The board that is already up: moving it, making it larger or smaller, letting it step aside. On
request ("Mach das grösser", "Schieb das in die Mitte", "Wieder wie vorher"), with the mouse, and
by itself if something is shown below it or Claude needs more room.

The computing is done in board_placement.py, the moving on the stage (buehne.js, "verlege"): what is
up glides along with its board, grows with it and stays sharp. Nothing is drawn anew. What is still
to come in a running explanation has been planned already and moves along by way of _moved.
"""

from __future__ import annotations

import contextlib
import time
from typing import TYPE_CHECKING, Any

from ..desktop.screens import on_the_board
from .board import BOARD_FORMS
from .board_placement import (
    AT_THE_EDGE,
    BOARD_PLACES,
    FONT_STEPS,
    FULL_HD_HEIGHT,
    GOOD,
    MARGIN,
    PADDING,
    SIZES,
    TASKBAR,
    TIGHT,
    TOGETHER,
    arranged,
    board_size,
    box_around,
    box_at_place,
    fitted_into,
    inner_area,
    largest_font,
    limits_for,
    other_size,
    place_board,
    pointed_area,
    scaled_title_bar,
    stands_alone,
    step_aside,
    usable_height,
    usual_place,
    wanted_size,
)

if TYPE_CHECKING:  # if it is switched off ([buehne] tafel_ordnet), it is never loaded
    from .board_arrangement import Arrangement

# Width and height like board_placement.SIZES: the same board in another format
FORMATS = {"schmal": (0.42, 0.72), "hoch": (0.55, 0.92), "breit": (1.3, 0.56)}
POINTERS = ("kreis", "rahmen", "pfeil", "unterstrich")


def frame_of(shapes: list) -> list[float]:
    return [
        min(min(shape["x"], shape["x2"]) for shape in shapes),
        min(min(shape["y"], shape["y2"]) for shape in shapes),
        max(max(shape["x"], shape["x2"]) for shape in shapes),
        max(max(shape["y"], shape["y2"]) for shape in shapes),
    ]


def moved(shape: dict, mapping: tuple[float, float, float]) -> dict:
    """The same shape at its new place: new = factor * old + shift."""
    scale, dx, dy = mapping
    new = (
        shape
        | {
            key: round(scale * shape[key] + shift)
            for key, shift in (("x", dx), ("y", dy), ("x2", dx), ("y2", dy))
            if key in shape
        }
        | ({"gr": scale * shape["gr"]} if "gr" in shape else {})
    )
    return new | (
        {
            "punkte": [
                [round(scale * point[0] + dx), round(scale * point[1] + dy)]
                for point in shape["punkte"]
            ]
        }
        if shape["form"] == "freihand" and shape.get("punkte")
        else {}
    )


def one_after_another(
    mapping: tuple[float, float, float], before: tuple[float, float, float]
) -> tuple[float, float, float]:
    """First before, then mapping."""
    return (
        mapping[0] * before[0],
        mapping[0] * before[1] + mapping[1],
        mapping[0] * before[2] + mapping[2],
    )


def inverse(mapping: tuple[float, float, float]) -> tuple[float, float, float]:
    return 1 / mapping[0], -mapping[1] / mapping[0], -mapping[2] / mapping[0]


class BoardChanges:
    """For the toolbox. All boxes in image pixels of the screen the board is on."""

    # "Tafel unten rechts", "Tafel kleiner": the next ones too, until the restart or "Tafel normal"
    board_place, board_step = "", 0
    _known = frozenset()  # the numbers of what was already up when Claude began its explanation
    # changed since the planning: (how the board of the running explanation stands now, the mapping
    # for its content)
    _moved: tuple[dict, tuple] | None = None
    # its number, and how much room everything on it needs, including what is still to come
    _page: tuple[str, list[float]] | None = None
    _board_before: list[dict] = []  # for "Wieder wie vorher"; always a new list
    _changed_at = -1e9
    _arranged: Any = None  # (what for, Arrangement): computed last
    # what the running explanation is still going to draw on this page, the way it planned it; None
    # in the place of what is already up
    _coming: list = []
    # number in there -> the same shape where it goes now: the user dragged the board before it was
    # its turn
    _rearranged: dict[int, dict] = {}
    _sent_for: tuple | None = None  # what the stage last got it for

    def _boards(self) -> list[dict]:
        return [shape for _, _, shape in self._standing() if shape["form"] == "tafel"]

    def _shapes_on(self, board: dict) -> list[dict]:
        from ..tools.board_shapes import outline

        if board.get("nr") is None:
            return board["von"]
        return [
            shape
            for _, _, shape in self._standing()
            if shape["form"] != "tafel" and self._on_board(outline(shape), [board])
        ]

    def _meant_board(self) -> dict | None:
        """The board the user is talking about: the one below the mouse, otherwise the last one that
        was drawn on. If there are only single shapes, together they are one.
        """
        if self.view is None:
            return None
        if not (boards := self._boards()):
            shapes = [
                shape
                for _, _, shape in self._standing()
                if shape["form"] in BOARD_FORMS and "x2" in shape
            ]
            if not shapes:
                return None
            frame = frame_of(shapes)
            return {
                "form": "tafel",
                "text": "",
                "nr": None,
                "von": shapes,
                **dict(
                    zip(
                        ("x", "y", "x2", "y2"),
                        (
                            frame[0] - PADDING,
                            frame[1] - PADDING,
                            frame[2] + PADDING,
                            frame[3] + PADDING,
                        ),
                        strict=False,
                    )
                ),
            }
        try:
            x, y = self.view.to_image(*self.hands.cursor())
        except (AttributeError, OSError, TypeError, ValueError):
            x = y = -1
        if below := [
            board
            for board in boards
            if board["x"] <= x <= board["x2"] and board["y"] <= y <= board["y2"]
        ]:
            return below[-1]
        order = [shape.get("nr") for _, _, shape in self._standing()]
        return max(
            boards,
            key=lambda board: max(
                order.index(shape.get("nr")) for shape in [board, *self._shapes_on(board)]
            ),
        )

    def _plan_page(self, page: dict) -> None:
        """A new page of the explanation begins: what is still to come on it.

        _coming None: it cannot be rearranged because something points to a place or changes in its
        place later.
        """
        planned = [
            shape
            for _, (shapes, _) in sorted(page["je"].items())
            for shape in shapes
            if shape["form"] != "tafel"
        ]
        names = [
            str(shape["name"]).lower()
            for shape in [
                *planned,
                *(later for later in page.get("weiter", ()) if later["form"] != "tafel"),
            ]
            if shape.get("name")
        ]
        self._coming = (
            planned
            if len(names) == len(set(names))
            and all(
                shape["form"] in BOARD_FORMS and "x2" in shape and "mass" in shape
                for shape in planned
            )
            else None
        )
        self._rearranged = {}

    def _arrange_page(self, board: dict, box: list) -> bool:
        """The user has placed the board of the last page differently: the next one stands in the
        same place, and what comes onto it arranges itself by that space. False: only as a whole.
        """
        # if it fills the screen, the sentence needs room at the bottom (fitted_into)
        if (
            not self.options.arranges_board
            or not self._coming
            or box[3] > self.view.image_height - self._foot() - 60
        ):
            return False
        from .board_arrangement import Arrangement

        arrangement = Arrangement(
            [{**shape, "nr": f"+{i}"} for i, shape in enumerate(self._coming)],
            board.get("text", ""),
        )
        new_board, shapes = arranged(
            board,
            box,
            arrangement,
            usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT,
        )
        self._moved, self._rearranged = (
            (new_board, (1.0, 0.0, 0.0)),
            {
                int(shape["nr"][1:]): {key: value for key, value in shape.items() if key != "nr"}
                for shape in shapes
            },
        )
        return True

    def _where_now(self, shape: dict, mapping: tuple[float, float, float]) -> dict:
        """A planned shape of the running explanation, before it is drawn: where it belongs after
        the dragging.
        """
        i = next((i for i, planned in enumerate(self._coming or ()) if planned is shape), None)
        if i is None:
            return moved(shape, mapping) if mapping else shape
        self._coming = [
            None if number == i else planned for number, planned in enumerate(self._coming)
        ]
        return self._rearranged.get(i) or (moved(shape, mapping) if mapping else shape)

    def _explains_on(self, board: dict) -> bool:
        """Is an explanation running on this board right now?

        Then what is still to come on it has been planned already.
        """
        return bool(
            self.explaining
            and self._page
            and (board.get("lektion") or board.get("nr") == self._page[0])
        )

    def _needed_room(self, board: dict) -> list[float] | None:
        """What is on it, and with a running explanation also what is still to come: this decides
        how far the content can grow.
        """
        if self._page and self._explains_on(board) and self._page[1]:
            mapping = self._moved[1] if self._moved else (1.0, 0.0, 0.0)
            needed = self._page[1]
            return [
                mapping[0] * needed[0] + mapping[1],
                mapping[0] * needed[1] + mapping[2],
                mapping[0] * needed[2] + mapping[1],
                mapping[0] * needed[3] + mapping[2],
            ]
        return (
            frame_of(shapes)
            if (
                shapes := [
                    shape
                    for shape in self._shapes_on(board)
                    if shape["form"] in BOARD_FORMS and "x2" in shape
                ]
            )
            else None
        )

    def _put_board(
        self,
        board: dict,
        box: list,
        *,
        mapping: tuple[float, float, float] = None,
        title_mapping: tuple[float, float, float] | None = None,
        at_once: bool = False,
        remember: bool = True,
        send: bool = True,
        new_board: dict | None = None,
    ) -> dict:
        """Puts it into this box together with everything on it.

        mapping: exactly like this (the mouse dragged it, or back to how it was), otherwise the
        content grows as far as it can. at_once: what is being drawn right now is finished
        immediately. Call it with _board_lock held.
        """
        view, unit = self.view, usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT
        same_size = (
            abs((box[2] - box[0]) - (board["x2"] - board["x"])) < 2
            and abs((box[3] - box[1]) - (board["y2"] - board["y"])) < 2
        )
        if mapping is not None:
            scale = mapping[0]
            title_mapping = title_mapping or (
                scale,
                box[0] - scale * board["x"],
                box[1] - scale * board["y"],
            )
            new_board = new_board or {
                **board,
                **dict(zip(("x", "y", "x2", "y2"), map(round, box), strict=False)),
                "gross": board.get("gross", unit) * scale,
                **scaled_title_bar(board, scale),
            }
        elif same_size:
            mapping = title_mapping = (1.0, box[0] - board["x"], box[1] - board["y"])
            new_board = {**board, **dict(zip(("x", "y", "x2", "y2"), box, strict=False))}
        elif (arrangement := self._arrangement(board)) is not None and not (
            self.explaining and box[3] > view.image_height - self._foot() - 60
        ):
            return self._rearrange(board, box, arrangement, remember=remember, at_once=at_once)
        else:
            new_board, mapping, title_mapping = fitted_into(
                {"gross": unit, **board},
                box,
                self._needed_room(board),
                largest_font(box[3] - box[1], view.image_height, self._foot()),
                self._foot()
                if board.get("lektion") and box[3] > view.image_height - self._foot() - 60
                else 0,
            )
        mappings = {shape["nr"]: mapping for shape in self._shapes_on(board) if shape.get("nr")}
        if remember:
            self._board_before = [
                *self._board_before[-9:],
                {
                    "nr": board.get("nr"),
                    "alt": board,
                    "u": inverse(mapping),
                    "wo": self.board_place,
                    "um": self.board_step,
                },
            ]
            self._changed_at = time.monotonic()
            # this is how the user wanted it: it no longer changes by itself, and the next page
            # stands the same way
            new_board["gestellt"] = True
        numbers = set(mappings) | {board.get("nr")}
        self.drawings = [
            (
                since,
                duration,
                {**new_board, "nr": shape["nr"]}
                if shape.get("nr") == board.get("nr") and shape["form"] == "tafel"
                else moved(shape, mappings[shape["nr"]]),
            )
            if shape.get("nr") in numbers and "marke" not in shape
            else (since, duration, shape)
            for since, duration, shape in self.drawings
        ]
        if self._flow is not None and all(
            self._flow.board[key] == board[key] for key in ("x", "y", "x2", "y2")
        ):
            self._flow.move_to(new_board, mapping)
        if self._explains_on(board):
            self._moved = (
                new_board,
                one_after_another(mapping, self._moved[1] if self._moved else (1.0, 0.0, 0.0)),
            )
            self._rearranged = {i: moved(shape, mapping) for i, shape in self._rearranged.items()}
        if send:
            self.stage.send(
                {
                    "art": "verlege",
                    "nr": board.get("nr"),
                    "k": [*self._point(box[:2]), *self._point(box[2:])],
                    "titel": self._in_real_pixels(title_mapping),
                    "je": {n: self._in_real_pixels(way) for n, way in mappings.items()},
                    **({"eile": True} if at_once else {}),
                }
            )
        return new_board

    def _in_real_pixels(self, mapping: tuple[float, float, float]) -> list[float]:
        """A mapping in image pixels, in real pixels."""
        view = self.view
        return [
            round(mapping[0], 5),
            round(view.left * (1 - mapping[0]) + mapping[1] * view.width / view.image_width, 2),
            round(view.top * (1 - mapping[0]) + mapping[2] * view.height / view.image_height, 2),
        ]

    # -- The content arranges itself by the space (board_arrangement.py) --------------------------
    def _arrangement(self, board: dict) -> Arrangement | None:
        """How what is on it can be arranged, and with a running explanation also what is still to
        come ("+3": the fourth in _coming). None: larger or smaller as a whole, because Claude is
        still writing on it or something points to a particular place.
        """
        if (
            not self.options.arranges_board
            or board.get("nr") is None
            or self._flow is not None
            and self._growing_board() is not None
        ):
            return None
        shapes = self._shapes_on(board)
        if self.explaining:
            if not self._explains_on(board) or self._coming is None:
                return None
            shapes += [
                {**shape, "nr": f"+{i}"}
                for i, shape in enumerate(self._coming)
                if shape is not None
            ]
        if not shapes or any(
            shape["form"] not in BOARD_FORMS or "mass" not in shape or "x2" not in shape
            for shape in shapes
        ):
            return None
        identity = (
            board["nr"],
            board.get("text", ""),
            *(
                (shape.get("nr"), len(shape.get("mehr") or ()), len(shape.get("teile") or ()))
                for shape in shapes
            ),
        )
        if self._arranged is None or self._arranged[0] != identity:
            from .board_arrangement import Arrangement

            self._arranged = (identity, Arrangement(shapes, board.get("text", "")))
        # the plans still count; how and where each shape stands may have changed
        self._arranged[1].shapes = shapes
        return self._arranged[1]

    def _rearrange(
        self,
        board: dict,
        box: list,
        arrangement: Arrangement,
        *,
        choice: tuple[int, float] | None = None,
        remember: bool = True,
        at_once: bool = False,
        send: bool = True,
        if_needed: bool = False,
    ) -> dict:
        """Puts it into this box, and everything on it arranges itself by the space it has there.

        choice: (plan, factor) if the page has done that already. Call it with _board_lock held.
        """
        unit = usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT
        new_board, shapes = arranged(
            board, box, arrangement, unit, arrangement.number_of(board.get("plan")), choice
        )
        if if_needed and all(
            (mapping := self._glides(one, other)) is not None
            and abs(mapping[0] - 1) < 0.02
            and max(abs(one[key] - other[key]) for key in ("x", "y", "x2", "y2"))
            < 0.03 * (box[2] - box[0])
            or one["form"] == "graph"
            and all(abs(one[key] - other[key]) < 4 for key in ("x", "y", "x2", "y2"))
            for one, other in zip(arrangement.shapes, shapes, strict=False)
        ):
            return board  # it already stands like this
        return self._apply_arrangement(
            board, new_board, shapes, remember=remember, at_once=at_once, send=send
        )

    def _apply_arrangement(
        self,
        board: dict,
        new_board: dict,
        shapes: list[dict],
        *,
        remember: bool,
        at_once: bool,
        send: bool = True,
        leaving: list[str] | None = None,
    ) -> dict:
        """The same board as `new_board`, every shape in its place.

        On the stage, what keeps its version glides; what is laid out differently is drawn anew.
        leaving: what is about to be replaced makes room first.
        """
        earlier = {shape["nr"]: shape for shape in self._shapes_on(board)}
        if remember:
            self._board_before = [
                *self._board_before[-9:],
                {
                    "nr": board.get("nr"),
                    "alt": board,
                    "formen": list(earlier.values()),
                    "wo": self.board_place,
                    "um": self.board_step,
                },
            ]
            self._changed_at = time.monotonic()
            new_board["gestellt"] = True
        now = {
            shape["nr"]: {
                **shape,
                **{
                    key: earlier[shape["nr"]][key]
                    for key in ("bleibt", "lektion", "schirm")
                    if key in earlier[shape["nr"]]
                },
            }
            for shape in shapes
            if shape["nr"] in earlier
        }
        self.drawings = [
            (
                since,
                duration,
                {**new_board, "nr": shape["nr"]}
                if shape.get("nr") == board.get("nr") and shape["form"] == "tafel"
                else now.get(shape.get("nr"), shape),
            )
            for since, duration, shape in self.drawings
        ]
        if self._explains_on(board):  # the next steps know where to go too
            self._moved = (new_board, (1.0, 0.0, 0.0))
            self._rearranged = {
                int(shape["nr"][1:]): {key: v for key, v in shape.items() if key != "nr"}
                for shape in shapes
                if shape["nr"][0] == "+"
            }
        if send:
            ways, redrawn = {}, {}
            for number, shape in now.items():
                if (mapping := self._glides(earlier[number], shape)) is not None:
                    ways[number] = self._in_real_pixels(mapping)
                else:
                    redrawn[number] = self._for_stage([shape])[0]
            if (
                all(new_board.get(key) == board.get(key) for key in ("titelzeilen",))
                and "gr" in board
                and "gr" in new_board
            ):
                scale = new_board["gr"] / board["gr"]
                title_message = {
                    "titel": self._in_real_pixels(
                        (
                            scale,
                            new_board["x"]
                            + new_board["titelfeld"][0]
                            - scale * (board["x"] + board["titelfeld"][0]),
                            new_board["y"]
                            + new_board["titelfeld"][1]
                            - scale * (board["y"] + board["titelfeld"][1]),
                        )
                    )
                }
            else:
                title_message, redrawn[board["nr"]] = (
                    {},
                    self._for_stage([{**new_board, "nr": board["nr"]}])[0],
                )
            self.stage.send(
                {
                    "art": "verlege",
                    "nr": board.get("nr"),
                    "k": [
                        *self._point((new_board["x"], new_board["y"])),
                        *self._point((new_board["x2"], new_board["y2"])),
                    ],
                    **title_message,
                    "je": ways,
                    "neu": redrawn,
                    **({"eile": True} if at_once else {}),
                    **({"geht": leaving} if leaving else {}),
                }
            )
        return new_board

    @staticmethod
    def _glides(one: dict, other: dict) -> tuple[float, float, float] | None:
        """How `one` becomes `other` if it only glides and grows; None: it is laid out
        differently.
        """
        if (
            one.get("fassung", 0) != other.get("fassung", 0)
            or one.get("mass") != other.get("mass")
            or one["form"] == "graph"
            or bool(one.get("links")) != bool(other.get("links"))
            and one["form"] in ("formel", "matrix")
        ):
            return None

        def font_of(shape: dict) -> float:
            return float(
                shape.get("gr")
                or min(
                    (shape["x2"] - shape["x"]) / shape["mass"][0],
                    (shape["y2"] - shape["y"]) / shape["mass"][1],
                )
            )

        def middle_of(shape: dict) -> tuple[float, float]:
            return (shape["x"] + shape["x2"]) / 2, (shape["y"] + shape["y2"]) / 2

        scale = font_of(other) / max(font_of(one), 0.01)
        (x1, y1), (x2, y2) = middle_of(one), middle_of(other)
        return scale, x2 - scale * x1, y2 - scale * y1

    def send_arrangement(self, number: str) -> None:
        """The mouse is on it: tell the stage how what is on it arranges itself in every size.

        If the user drags the corner next, the stage computes it by itself, for every image.
        """
        with self._board_lock:
            board = next(
                (
                    shape
                    for shape in self._standing_on_screen()
                    if shape.get("nr") == number and shape["form"] == "tafel"
                ),
                None,
            )
            if board is None or (view := self._mapping_of(board.get("schirm"))) is None:
                return
            with self._corner_screen(view):
                if (arrangement := self._arrangement(board)) is None:
                    self.stage.send({"art": "einteilung", "nr": number})
                    return
                from .board_arrangement import TITLE_SIZE, in_version

                unit, messages = (
                    usable_height(view.image_height, self._foot()) / FULL_HD_HEIGHT,
                    [
                        {
                            "text": board.get("text", ""),
                            "gr": TITLE_SIZE,
                            "f": arrangement.changes[0],
                            "jetzt": self._title_version(board, arrangement),
                        }
                    ],
                )
                for i, shape in enumerate(arrangement.shapes, 1):
                    versions = [
                        self._for_stage(
                            [
                                {
                                    **in_version(
                                        shape,
                                        n,
                                        {
                                            key: value
                                            for key, value in version.items()
                                            if key != "_"
                                        },
                                    ),
                                    "x": 0,
                                    "y": 0,
                                    "x2": 9,
                                    "y2": 9,
                                }
                            ]
                        )[0]
                        for n, version in enumerate(arrangement.changes[i])
                    ]
                    # it is never laid out differently (a 3D model, a sketch): the stage already
                    # knows what it shows
                    if arrangement.details_from[i] == 1:
                        versions = [
                            {key: drawn[key] for key in ("m", "notizen") if key in drawn}
                            for drawn in versions
                        ]
                    messages.append(
                        {
                            "nr": shape["nr"],
                            "form": shape["form"],
                            "ab": arrangement.details_from[i],
                            "jetzt": shape.get("fassung", 0),
                            "f": [
                                {
                                    key: value
                                    for key, value in drawn.items()
                                    if key not in ("x", "y", "x2", "y2", "gr", "nr")
                                }
                                for drawn in versions
                            ],
                        }
                    )
                width, height = (board["x2"] - board["x"]) / unit, (board["y2"] - board["y"]) / unit
                self._sent_for = self._arranged[0]
                self.stage.send(
                    {
                        "art": "einteilung",
                        "nr": number,
                        "mass": unit * view.height / view.image_height,
                        "gemischt": arrangement.is_mixed,
                        "zuerst": board.get("zuerst") or width * height,
                        "jetzt": arrangement.number_of(board.get("plan")),
                        "teile": arrangement.parts,
                        "plaene": arrangement.plans,
                        "formen": messages,
                    }
                )

    @staticmethod
    def _title_version(board: dict, arrangement: Arrangement) -> int:
        return next(
            (
                n
                for n, version in enumerate(arrangement.changes[0])
                if version["titelzeilen"] == board.get("titelzeilen")
            ),
            -1,
        )

    # -- on request -------------------------------------------------------------------------------
    @on_the_board
    def move_board(self, place: str | None = None, by: int = 0) -> bool:
        """Fixed command "Tafel unten rechts", "Tafel kleiner": what is up moves, and the next
        boards go there too. place "": every one at its own place and in its own size again. Also
        works during an explanation. False if there is no board up.
        """
        with self._board_lock:
            board, before = self._meant_board(), (self.board_place, self.board_step)
            if place is not None:
                self.board_place, self._always_there, self._last_stand = place, None, None
                self.board_step = self.board_step if place else 0
            self.board_step = min(max(self.board_step + by, -2), 3)
            if board is None or place == "":  # "normal" counts from the next one on
                return board is not None
            if box := self._box_for(board, place or ("groesser" if by > 0 else "kleiner")):
                self._put_board(board, box, at_once=True)
                self._board_before[-1] |= {"wo": before[0], "um": before[1]}
            self._hold(60)
            return True

    @on_the_board
    def change_board(self, wish: str) -> bool:
        """ "Mach das grösser", "Nutz den ganzen Bildschirm", "Schieb das in die Mitte", "Wieder wie
        vorher": only this board. wish: "groesser", "kleiner", "ganz", "vorher", "schmal",
        "hoch", "breit" or a place (BOARD_PLACES). False: it did not work, or it already stands
        like that.
        """
        with self._board_lock:
            if wish == "vorher":
                return self._as_before()
            board = self._meant_board()
            if (
                board is None
                or (box := self._box_for(board, wish)) is None
                or all(
                    abs(one - board[key]) < 3
                    for one, key in zip(box, ("x", "y", "x2", "y2"), strict=False)
                )
            ):
                return False
            self._put_board(board, box, at_once=True)
            self._hold(60)  # the user is looking at it right now
            return True

    @on_the_board
    def can_rearrange(self) -> bool:
        """Can what is on the board the user is talking about be rearranged?"""
        with self._board_lock:
            return (board := self._meant_board()) is not None and self._arrangement(
                board
            ) is not None

    def _box_for(self, board: dict, wish: str) -> list | None:
        screen_width, screen_height, foot = (
            self.view.image_width,
            self.view.image_height,
            self._foot(),
        )
        if wish in BOARD_PLACES:
            return box_at_place(board, wish, screen_width, screen_height, foot)
        if wish == "ganz":
            return [round(value) for value in limits_for("ganz", screen_width, screen_height, foot)]
        if wish in FORMATS:
            return self._format(board, wish, screen_width, screen_height, foot)
        if (arrangement := self._arrangement(board)) is not None:
            unit, by = (
                usable_height(screen_height, foot) / FULL_HD_HEIGHT,
                1 if wish == "groesser" else -1,
            )
            first_area = (
                board.get("zuerst")
                or (board["x2"] - board["x"]) * (board["y2"] - board["y"]) / unit**2
            )

            def is_worth_it(width: float, height: float) -> bool:
                """Larger: something really gets larger there, or details are added.

                Smaller: it can still be read.
                """
                number, scale = arrangement.best_plan(width / unit, height / unit, -1, first_area)
                return (
                    scale * unit >= 1.12 * board.get("gross", unit)
                    or arrangement.plans[number][5] > (board.get("plan") or (0,) * 5)[4]
                    if by > 0
                    else arrangement.readable(
                        number, scale, width / unit, height / unit, first_area
                    )
                    >= 1
                )

            return other_size(board, None, by, screen_width, screen_height, foot, 0, is_worth_it)
        return other_size(
            {"gross": usable_height(screen_height, foot) / FULL_HD_HEIGHT, **board},
            self._needed_room(board),
            1 if wish == "groesser" else -1,
            screen_width,
            screen_height,
            foot,
            self._smallest_scale(board),
        )

    def _format(
        self, board: dict, wish: str, screen_width: int, screen_height: int, foot: int
    ) -> list | None:
        """Narrow, high or wide, around the same middle; large enough that everything can still be
        read. None: what is on it cannot be arranged.
        """
        if (arrangement := self._arrangement(board)) is None:
            return None
        usable, unit = (
            usable_height(screen_height, foot),
            usable_height(screen_height, foot) / FULL_HD_HEIGHT,
        )
        for factor in (1.0, 1.15, 1.3, 1.5, 1.75, 2.0):
            width, height = (
                min(FORMATS[wish][0] * usable * factor, screen_width - 2 * MARGIN),
                min(
                    FORMATS[wish][1] * usable * (factor if wish == "breit" else 1),
                    screen_height - MARGIN - TASKBAR,
                ),
            )
            number, scale = arrangement.best_plan(
                width / unit, height / unit, -1, board.get("zuerst", 0)
            )
            if (
                arrangement.readable(
                    number, scale, width / unit, height / unit, board.get("zuerst", 0)
                )
                >= 1
            ):
                break
        return box_around(
            ((board["x"] + board["x2"]) / 2, (board["y"] + board["y2"]) / 2),
            width,
            height,
            limits_for("mittel", screen_width, screen_height, foot),
        )

    def _has_boards(self) -> bool:
        return self.view is not None and bool(self._boards())

    def _smallest_scale(self, board: dict) -> float:
        """How small the content may still get and be readable."""
        unit = usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT
        return min(
            max(
                [
                    TIGHT * unit * wanted_size(shape)[1] / max(shape["y2"] - shape["y"], 1)
                    for shape in self._shapes_on(board)
                    if shape["form"] in BOARD_FORMS and "x2" in shape
                ]
                or [0.4]
            ),
            1.0,
        )

    def _as_before(self) -> bool:
        while self._board_before:
            step = self._board_before.pop()
            board = (
                next((other for other in self._boards() if other.get("nr") == step["nr"]), None)
                if step["nr"]
                else self._meant_board()
            )
            if board is None or board.get("nr") != step["nr"]:  # it is no longer up
                continue
            self.board_place, self.board_step, old = step["wo"], step["um"], step["alt"]
            if "formen" in step:  # it was arranged differently
                here, before = (
                    {shape["nr"] for shape in self._shapes_on(board)},
                    {**old, "gestellt": old.get("gestellt", False)},
                )
                if here <= {shape["nr"] for shape in step["formen"]} and not self.explaining:
                    self._apply_arrangement(
                        board,
                        before,
                        [shape for shape in step["formen"] if shape["nr"] in here],
                        remember=False,
                        at_once=True,
                    )
                # something has been added since: it stands there again, and everything arranges
                # itself on it
                else:
                    new_board = self._put_board(
                        board,
                        [old[key] for key in ("x", "y", "x2", "y2")],
                        at_once=True,
                        remember=False,
                    )
                    new_board["gestellt"] = before["gestellt"]
                self._changed_at = time.monotonic()
                return True
            self._put_board(
                board,
                [old[key] for key in ("x", "y", "x2", "y2")],
                mapping=step["u"],
                new_board={
                    **board,
                    **{
                        key: old[key]
                        for key in (
                            "x",
                            "y",
                            "x2",
                            "y2",
                            "kopf",
                            "gross",
                            "rand",
                            "gr",
                            "titelfeld",
                        )
                        if key in old
                    },
                    "gestellt": old.get("gestellt", False),
                },
                at_once=True,
                remember=False,
            )
            self._changed_at = time.monotonic()
            return True
        return False

    def board_was_changed(self) -> bool:
        """Has the user just changed a board that is still up? Then "Wieder wie vorher" is about
        it.
        """
        return time.monotonic() - self._changed_at < 300 and any(
            step["nr"] is None
            or any(shape.get("nr") == step["nr"] for shape in self._standing_on_screen())
            for step in self._board_before
        )

    def means_board_now(self) -> bool:
        """ "Mach das grösser": is there a board up that has just been talked about?

        A note that has been up for a long time is only meant if the mouse is on it. The same goes
        for every board if the user has pointed to a place in the program since: then that is
        probably meant, and it is Claude's turn.
        """
        now, mouse, pointed = time.monotonic(), None, self.pointed_after_board()
        with contextlib.suppress(AttributeError, OSError):
            mouse = self.hands.cursor()
        for since, duration, shape in list(self.drawings):
            if (
                "marke" in shape
                or now - since >= duration
                or shape["form"] not in BOARD_FORMS
                and shape["form"] != "tafel"
            ):
                continue
            if not pointed and (
                not shape.get("bleibt")
                or shape.get("lektion")
                or now - max(since, self._changed_at) < 180
            ):
                return True
            if (
                mouse
                and "x2" in shape
                and (view := self._mapping_of(shape.get("schirm"))) is not None
            ):
                (left, top), (right, bottom) = (
                    view.to_screen(shape["x"], shape["y"]),
                    view.to_screen(shape["x2"], shape["y2"]),
                )
                if left <= mouse[0] <= right and top <= mouse[1] <= bottom:
                    return True
        return False

    # -- with the mouse ---------------------------------------------------------------------------
    def board_was_dragged(self, number: str, frame: list, plan: list | None = None) -> bool:
        """The user has moved it with the mouse or dragged a corner; on the stage it already stands
        like that. frame: in real pixels. plan: how the stage arranged what is on it while
        dragging.
        """
        with self._board_lock:
            board = next(
                (shape for shape in self._standing_on_screen() if shape.get("nr") == number), None
            )
            view = self._mapping_of(board.get("schirm")) if board is not None else None
            if board is None or view is None:
                return False
            with self._corner_screen(view):
                if board["form"] != "tafel":
                    board = self._meant_board()
                if board is None:
                    return False
                box = [*view.to_image(*frame[:2]), *view.to_image(*frame[2:])]
                # only moved: it stays there, and there it may still grow
                board = {
                    **board,
                    "verschoben": self._was_moved(board, box)
                    and (not board.get("gestellt") or bool(board.get("verschoben"))),
                }
                if (
                    plan
                    and (arrangement := self._arrangement(board)) is not None
                    and plan[0] < len(arrangement.plans)
                ):
                    # otherwise something was added while dragging: then the stage is told how it
                    # stands now
                    is_same = self._sent_for == self._arranged[0]
                    self._rearrange(
                        board,
                        [round(value) for value in box],
                        arrangement,
                        choice=tuple(plan) if is_same else None,
                        send=not is_same,
                    )
                    self._hold(60)
                    return True
                scale = (box[2] - box[0]) / max(board["x2"] - board["x"], 1)
                # dragged into another format, and meanwhile something was added: the stage is told
                # how it stands now
                if abs(scale - (box[3] - box[1]) / max(board["y2"] - board["y"], 1)) > 0.03:
                    self._put_board(board, [round(value) for value in box])
                    self._hold(60)
                    return True
                if abs(scale - 1) < 0.01:
                    scale = 1.0
                self._put_board(
                    board,
                    box,
                    mapping=(scale, box[0] - scale * board["x"], box[1] - scale * board["y"]),
                    send=False,
                )
                self._hold(60)
            return True

    # -- by itself --------------------------------------------------------------------------------
    def _make_room(self, shapes: list[dict], also: list = ()) -> None:
        """Morph is about to point to a place in the program: if there is a board on it, the board
        steps aside, and if there is no other room for it, it gets smaller. also: what should be
        free as well if possible (the enlarged image beside the place).
        """
        view = self.view
        boxes = [
            box
            for shape in shapes
            if shape["form"] in POINTERS
            and (box := pointed_area(shape, view.image_width, view.image_height))
        ]
        with self._board_lock:
            for board in self._boards() if boxes else ():
                box = [board[key] for key in ("x", "y", "x2", "y2")]
                others = [
                    [other["x"] - 16, other["y"] - 16, other["x2"] + 16, other["y2"] + 16]
                    for other in self._boards()
                    if other is not board
                ]
                for keep_free in ([*boxes, *also], boxes) if also else (boxes,):
                    if any(
                        box[0] < other[2]
                        and other[0] < box[2]
                        and box[1] < other[3]
                        and other[1] < box[3]
                        for other in keep_free
                    ) and (
                        new_box := step_aside(
                            board, view.image_width, view.image_height, keep_free, others
                        )
                    ):
                        self._put_board(board, new_box, at_once=True, remember=False)
                        break

    def _more_room(self, board: dict) -> bool:
        """There is no more room for what is added: the board glides to the next size.

        The writing stays as it is, the new part comes beside it or below. If it is large already,
        what is on it moves together. False: smaller would no longer be easy to read, the user set
        it like this themselves, or its place is not free.
        """
        if (
            board.get("groesse") not in SIZES
            or board.get("nr") is None
            or board.get("gestellt")
            and not board.get("verschoben")
            or stands_alone(board)
            or self.board_step < 0
        ):
            return False
        unit = usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT
        if board["groesse"] in ("gross", "ganz"):
            if (shrink := max(0.8 * unit / board.get("gross", unit), 0.7)) > 0.95 or not (
                shapes := [
                    shape
                    for shape in self._shapes_on(board)
                    if shape["form"] in BOARD_FORMS and "x2" in shape
                ]
            ):
                return False
            (left, top, *_), (x, y) = inner_area(board), frame_of(shapes)[:2]
            if self._flow is not None and self._growing_board() is not None:
                x, y = left, top
            self._put_board(
                board,
                [board[key] for key in ("x", "y", "x2", "y2")],
                mapping=(shrink, left - shrink * x, top - shrink * y),
                title_mapping=(1.0, 0.0, 0.0),
                new_board={**board, "gross": board.get("gross", unit) * shrink},
                remember=False,
            )
            return True
        view, new_board = self.view, {"form": "tafel", "text": board.get("text", "")}
        others = [
            [other["x"] - 16, other["y"] - 16, other["x2"] + 16, other["y2"] + 16]
            for other in self._boards()
            if other is not board
        ]
        marks = [
            pointed
            for _, _, shape in self._without_faded()
            if "marke" in shape
            and shape.get("schirm") == self._here()
            and (pointed := pointed_area(shape, view.image_width, view.image_height))
        ]
        target = "mittel" if board["groesse"] in AT_THE_EDGE else "gross"
        place_board(
            new_board,
            [],
            view.image_width,
            view.image_height,
            self._foot(),
            self.board_place,
            0,
            target,
            others,
            marks,
            choice=(choice := None if board.get("verschoben") else self._growing(board)),
            middle=((board["x"] + board["x2"]) / 2, (board["y"] + board["y2"]) / 2)
            if board.get("verschoben")
            else None,
        )
        if (
            choice is not None
            and not choice.how
            or new_board["groesse"] != target
            or new_board["y2"] - new_board["y"]
            < 0.95 * board_size(target, view.image_width, view.image_height, self._foot())[1]
        ):
            return False
        (left, top, *_), (new_left, new_top, *_) = inner_area(board), inner_area(new_board)
        # what is on it moves to the top left: that is where it goes on
        if shapes := [
            shape
            for shape in self._shapes_on(board)
            if shape["form"] in BOARD_FORMS and "x2" in shape
        ]:
            left, top = frame_of(shapes)[:2]
        if self._flow is not None and self._growing_board() is not None:
            left, top = inner_area(board)[:2]
        self._put_board(
            board,
            [new_board[key] for key in ("x", "y", "x2", "y2")],
            mapping=(1.0, new_left - left, new_top - top),
            new_board={**board, **new_board, "gross": board.get("gross", new_board["gross"])},
            remember=False,
        )
        return True

    def _fit_in(
        self,
        board: dict,
        new_shapes: list[dict],
        from_scale: float = GOOD,
        instead: dict[int, dict] | None = None,
    ) -> list[dict] | None:
        """Something is added, and the way everything stands there is no room for it: what is on the
        board moves together and arranges itself anew. Returns the new shapes with their place.
        None: it would get too small for that (from_scale), the board has to grow. instead:
        position in new_shapes -> the shape it replaces; it comes in the order where that one
        stood.
        """
        if (
            stands_alone(board)
            or self._arrangement(board) is None
            or any(shape["form"] not in BOARD_FORMS or "x" in shape for shape in new_shapes)
        ):
            return None
        from .board_arrangement import Arrangement

        replaces = {old["nr"]: number for number, old in (instead or {}).items()}
        order: list[tuple[str, Any]] = [
            ("neu", replaces[shape["nr"]]) if shape["nr"] in replaces else ("steht", shape)
            for shape in self._shapes_on(board)
        ] + [
            ("neu", number) for number in range(len(new_shapes)) if number not in replaces.values()
        ]
        unit = usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT
        arrangement, width, height = (
            Arrangement(
                [new_shapes[entry] if kind == "neu" else entry for kind, entry in order],
                board.get("text", ""),
            ),
            (board["x2"] - board["x"]) / unit,
            (board["y2"] - board["y"]) / unit,
        )
        best, scale = arrangement.best_plan(width, height, -1, board.get("zuerst", 0))
        if (
            arrangement.readable(best, scale, width, height, board.get("zuerst", 0)) < 1
            or scale < from_scale
        ):
            return None
        new_board, shapes = arranged(
            board,
            [board[key] for key in ("x", "y", "x2", "y2")],
            arrangement,
            unit,
            -1,
            (best, scale),
        )
        self._apply_arrangement(
            board,
            new_board,
            [shape for (kind, _), shape in zip(order, shapes, strict=False) if kind == "steht"],
            remember=False,
            at_once=True,
            leaving=list(replaces),
        )
        placed = {
            entry: shape
            for (kind, entry), shape in zip(order, shapes, strict=False)
            if kind == "neu"
        }
        return [placed[number] for number in range(len(new_shapes))]

    def _fit_replacement(
        self, new_shapes: list[dict], old_shapes: dict[int, dict]
    ) -> list[dict] | None:
        """Another shape comes onto the board instead of an old one.

        If it is of a different kind or needs more than is free there, the whole board arranges
        itself anew with it, instead of the shape growing into the title and its neighbours. None:
        it fits exactly there, or the board does not arrange itself.
        """
        board = self._board_under(next(iter(old_shapes.values())))
        if (
            board is None
            or "x2" not in board
            or any(shape["form"] not in BOARD_FORMS or "x" in shape for shape in new_shapes)
            or any(
                old["form"] not in BOARD_FORMS or self._board_under(old) is not board
                for old in old_shapes.values()
            )
        ):
            return None
        others = [shape for shape in self._shapes_on(board) if shape not in old_shapes.values()]
        if len(old_shapes) == len(new_shapes) and all(
            new_shapes[i]["form"] == old["form"]
            and self._in_place_of(new_shapes[i], old, others) is not None
            for i, old in old_shapes.items()
        ):
            return None
        return self._fit_in(board, new_shapes, TOGETHER, old_shapes)

    def _straighten(self, board: dict) -> None:
        """Claude is done, and now it is known what is on the board: everything glides to the middle
        of it and gets as large as there is room for.
        """
        if (
            board.get("nr") is None
            or not board.get("gross")
            or not (
                shapes := [
                    shape
                    for shape in self._shapes_on(board)
                    if shape["form"] in BOARD_FORMS and "x2" in shape
                ]
            )
        ):
            return
        if (arrangement := self._arrangement(board)) is not None:
            unit = usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT
            self._rearrange(
                board,
                [board[key] for key in ("x", "y", "x2", "y2")],
                arrangement,
                choice=arrangement.faithful_plan(
                    (board["x2"] - board["x"]) / unit,
                    (board["y2"] - board["y"]) / unit,
                    board.get("zuerst", 0),
                ),
                remember=False,
                if_needed=True,
            )
            return
        frame, inner, unit = (
            frame_of(shapes),
            inner_area(board),
            usable_height(self.view.image_height, self._foot()) / FULL_HD_HEIGHT,
        )
        scale = min(
            (inner[2] - inner[0]) / max(frame[2] - frame[0], 1),
            (inner[3] - inner[1]) / max(frame[3] - frame[1], 1),
            max(FONT_STEPS[0] * unit / board["gross"], 1.0),
        )
        dx, dy = (
            (inner[0] + inner[2] - scale * (frame[0] + frame[2])) / 2,
            (inner[1] + inner[3] - scale * (frame[1] + frame[3])) / 2,
        )
        distance = max(
            abs(scale * frame[0] + dx - frame[0]),
            abs(scale * frame[1] + dy - frame[1]),
            abs(scale * frame[2] + dx - frame[2]),
            abs(scale * frame[3] + dy - frame[3]),
        )
        if scale >= 0.98 and distance > 0.03 * (inner[2] - inner[0]):
            self._put_board(
                board,
                [board[key] for key in ("x", "y", "x2", "y2")],
                mapping=(scale, dx, dy),
                title_mapping=(1.0, 0.0, 0.0),
                new_board={**board, "gross": board["gross"] * scale},
                remember=False,
            )

    def _on_new_screen(self, old_view: Any, board: dict) -> list:
        """Its box on the screen it has just come to: the same size and position in proportion, and
        if it stood at its usual place, it does so there too.
        """
        view, foot = self.view, self._foot()
        with self._corner_screen(old_view):
            old_foot = self._foot()
        ratio = usable_height(view.image_height, foot) / usable_height(
            old_view.image_height, old_foot
        )
        size, (width, height) = (
            board.get("groesse", ""),
            ((board["x2"] - board["x"]) * ratio, (board["y2"] - board["y"]) * ratio),
        )
        x, y = (board["x"] + board["x2"]) / 2, (board["y"] + board["y2"]) / 2
        if size in SIZES:
            usual = box_around(
                usual_place(size, old_view.image_width, old_view.image_height),
                *board_size(size, old_view.image_width, old_view.image_height, old_foot),
                limits_for(size, old_view.image_width, old_view.image_height, old_foot),
            )
            if all(
                abs(value - board[key]) < 4
                for value, key in zip(usual, ("x", "y", "x2", "y2"), strict=False)
            ):
                return box_around(
                    usual_place(size, view.image_width, view.image_height),
                    *board_size(size, view.image_width, view.image_height, foot),
                    limits_for(size, view.image_width, view.image_height, foot),
                )
        return box_around(
            (
                x / old_view.image_width * view.image_width,
                y / old_view.image_height * view.image_height,
            ),
            min(width, view.image_width - 28),
            min(height, view.image_height - 74),
            limits_for("ganz", view.image_width, view.image_height, foot),
        )
