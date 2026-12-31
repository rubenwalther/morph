"""Explaining step by step: speaking a sentence and drawing at the same time."""

from __future__ import annotations

import time
from collections.abc import Iterable
from typing import Any

from ..desktop.screens import on_the_board
from ..graphics.saved_models import part_indexes
from ..overlay.board import BOARD_FORMS, BoardError, which_place
from ..overlay.board_changes import frame_of, inverse
from ..overlay.board_placement import fitted_into, pointed_area, stands_alone
from ..overlay.sticky_marks import POINTING_SHAPES
from .board_shapes import SHAPES_PER_PAGE, drawing_time, name_of, weight
from .errors import Stopped, WrongInput
from .results import Answer
from .tool_list import OWN_SCHEMAS
from .validation import check_schema

# the board stays this long after an explanation, also beyond the user's next question
LESSON_S = 300
# if they try something out during the explanation: silent for this long, then once "Shall I go on?"
ASK_AFTER_S = 8.0
GIVE_UP_AFTER_S = 120.0  # and this long after that until the explanation ends by itself
# after the key is let go, an interrupted explanation waits this long for a sentence, then it ends
INTERRUPTED_S = 1.5
READING_S = 0.055  # per character when the voice is off: this long it takes to read


class Lessons:
    """Runs a lesson, waits for the user and continues after an interruption."""

    @on_the_board
    def _w_erklaere(
        self,
        schritte: list,
        frage: str,
        titel: str = "",
        wo: str = "",
        spur: bool = False,
        mehr: list | None = None,
        sinn: str = "",
        bei: list | None = None,
    ) -> Answer:
        """Teacher mode: for each step Morph speaks the sentence and draws at the same time.

        The board is planned as a whole beforehand, so that nothing moves while Morph speaks. The
        user may use the mouse meanwhile; an emergency stop ends it at once.
        """
        if not schritte or not frage.strip() or any(not step["satz"].strip() for step in schritte):
            raise WrongInput(
                "erklaere braucht schritte mit je einem satz und eine frage zum Schluss"
            )
        # what they have heard already while Claude was still writing
        start = (
            len(self._explained_steps)
            if self.already_explained(schritte[: len(self._explained_steps)])
            else 0
        )
        try:
            if start < len(schritte):
                self.remove_old_marks()
                self._lesson(schritte, titel, wo, spur, start)
        finally:
            self.end_lesson()
        self._explained_steps = []
        with self._board_lock:
            self._flow = None
            if (
                boards := [shape for shape in self._boards() if shape.get("lektion")]
                if self.view is not None
                else []
            ):
                self._attach_details(
                    mehr, {shape.get("nr") for shape in self._shapes_on(boards[-1])}
                )
                self._straighten(boards[-1])
        # at the end everything is bright again
        self.stage.send(
            {"art": "schritt", "n": len(schritte) + 1, "von": len(schritte), "fokus": False}
        )
        self._zoom_out()
        self.hands.release()
        return (
            f"OK, in {len(schritte)} Schritten erklärt, die Tafel steht noch rund "
            f"{LESSON_S // 60} Minuten. Schliessen Sie jetzt nur noch mit genau dieser Frage: "
            f"{frage.strip()}",
            False,
        )

    def _lesson(
        self,
        steps: list,
        title: str,
        where: str,
        trace: bool,
        start: int = 0,
        unfinished: bool = False,
    ) -> None:
        """Show and speak the steps from `start`; those before are on the board already.

        unfinished: Claude is still writing the next ones, so a new board leaves room for them.
        """
        all_steps, steps = steps, steps[start:]
        try:
            per_step = [
                [self._prepare_shape(shape) for shape in step.get("formen", [])] for step in steps
            ]
        except BoardError as error:
            raise WrongInput(str(error)) from None
        self._moved = self._page = None
        if not start:
            self._known = {shape.get("nr") for shape in self._on_the_board()}
        # The board must not cover what Morph points at in the program, not even one that is there
        # already. It can only point at the board itself where it knows the position: it does not
        # see the board in the image
        given = [
            shape
            for shapes in per_step
            for shape in shapes
            if shape["form"] in BOARD_FORMS and {"x", "x2", "y", "y2"} <= set(shape)
        ]
        known = [shape for shape in self._on_the_board() if shape.get("nr") in self._known]
        spots = [
            shape
            for shapes in per_step
            for shape in shapes
            if shape["form"] in POINTING_SHAPES
            and {"x", "x2", "y", "y2"} <= set(shape)
            and not self._on_board(shape, given)
            and not self._at_content(shape, known)
        ]
        free = []
        if spots and self._mapping is not None:
            with self._in_image():
                self._make_room(spots)
            # on another screen it is in nobody's way
            if self._here() == (self._mapping.left, self._mapping.top):
                free = [
                    area
                    for shape in spots
                    if (area := pointed_area(shape, self.view.image_width, self.view.image_height))
                ]
        present = {
            name_of(shape): shape
            for shape in self._on_the_board()
            if shape["form"] in BOARD_FORMS and shape.get("nr")
        }
        new_names = {shape.get("name") for shapes in per_step for shape in shapes}
        # what is there already, and when it is first pointed at
        shown = {
            highlight["name"]: index
            for index, step in reversed(list(enumerate(steps)))
            for highlight in step.get("hebe", [])
            if highlight["name"] in present and highlight["name"] not in new_names
        }
        continuation = (
            self._for_board(per_step, where)
            if present
            and not start
            and (shown or self._about_board and not self.is_other_topic(title))
            else None
        )
        fitting = self._as_far_as_room(per_step) if start and self._on_the_board() else None
        # this many steps still fit on the board Morph is working on
        count = len(fitting["je"]) if fitting else 0
        # no room: a new board, and what is pointed at from the old one comes along
        if continuation is None:
            for name in shown:
                if (
                    index := next(
                        (
                            index
                            for index, step in enumerate(steps)
                            if index >= count
                            and any(highlight["name"] == name for highlight in step.get("hebe", []))
                        ),
                        None,
                    )
                ) is not None:
                    per_step[index] = [
                        {
                            key: value
                            for key, value in present[name].items()
                            if key
                            not in ("x", "y", "x2", "y2", "nr", "bleibt", "lektion", "schirm")
                        }
                        | {"name": name},
                        *per_step[index],
                    ]
            present = present if fitting else {}
        named = present | {
            shape["name"]: shape for shapes in per_step for shape in shapes if shape.get("name")
        }
        # leaving out what is unknown or not drawn yet costs less than a round
        highlights = [
            [
                highlight
                for highlight in step.get("hebe", [])
                if highlight["name"] in present
                or any(
                    shape.get("name") == highlight["name"]
                    for shapes in per_step[: index + 1]
                    for shape in shapes
                )
            ]
            for index, step in enumerate(steps)
        ]
        # first plan, then wipe: after an error the last explanation stays
        if continuation is not None:
            pages = [continuation]
            self._hold(LESSON_S)
        elif fitting:
            pages = [fitting]
            for page in (
                self._pages(per_step[count:], highlights[count:], title, where, unfinished, free)
                if count < len(per_step)
                else ()
            ):
                pages.append(
                    {
                        **page,
                        "ab": page["ab"] + count,
                        "je": {index + count: value for index, value in page["je"].items()},
                    }
                )
        else:
            pages = self._pages(per_step, highlights, title, where, unfinished, free)
        self._explanation_state = self._explanation_state if start else ""
        self._raise_if_stopped()  # planning takes a moment: after a stop everything stays as it is
        if not start:
            if continuation is None:
                self.wipe_passing()
            self.marks.clear("lektion")
            # the sentence stands below the board, and the figure makes itself small
            self.stage.send({"art": "unterricht", "an": True})
            self._teaching = True
            self.interrupted.clear()
            self._lingers_since = None
        sentences = [step["satz"].strip()[:300] for step in steps]
        self.speech.claude_speaks(" ".join(sentences))
        self.explaining = True
        self._run_steps(
            steps,
            sentences,
            pages,
            named,
            highlights,
            spots,
            trace,
            start,
            0 if unfinished else len(all_steps),
        )

    def _as_far_as_room(self, per_step: list) -> dict | None:
        """As many of the next steps as fit on the board that is there; None: not one."""
        for count in range(len(per_step), 0, -1):
            if (page := self._into_flow(per_step[:count])) is not None:
                self._flow = page.get("fluss")
                return page
        return None

    def end_lesson(self) -> None:
        self.explaining, self._lingers_since, self._page, self._coming, self._rearranged = (
            False,
            None,
            None,
            [],
            {},
        )
        self.interrupted.clear()

    def already_explained(self, steps: list) -> bool:
        return bool(steps) and self._explained_steps[: len(steps)] == steps

    @on_the_board
    def explain_further(self, steps: list, title: str, where: str, trace: bool, start: int) -> None:
        """From drawing ahead: the last of these steps, while Claude is already writing the next
        ones.
        """
        schema = OWN_SCHEMAS["erklaere"]["properties"]
        check_schema(steps[start], schema["schritte"]["items"], "schritte")
        if not steps[start]["satz"].strip() or where and where not in schema["wo"]["enum"]:
            raise WrongInput("erklaere")
        self._lesson(steps, title, where, trace, start, unfinished=True)
        self._explained_steps = steps

    def interrupted_text(self) -> str:
        """For the conversation: where Morph was when the user interrupted."""
        return f"(vom Nutzer unterbrochen{self._explanation_state})"

    def _run_steps(
        self,
        steps: list,
        sentences: list[str],
        pages: list,
        named: dict,
        highlights: list,
        window_spots: list,
        trace: bool,
        start: int = 0,
        total: int = 0,
    ) -> None:
        """Go through the steps.

        window_spots: what points at a spot in the program. start: so many steps came before. total:
        how many there are altogether, 0: Claude is still writing.
        """
        prepare = getattr(self.voice, "prepare", lambda text: None)
        with self._outside_time():
            for index, step in enumerate(steps):
                self._explanation_state = (
                    f" beim Schritt {start + index + 1}{f' von {total}' if total else ''}: "
                    f'"{sentences[index]}".'
                    + (
                        f' Noch nicht gesagt: "{" ".join(sentences[index + 1 :])[:900]}"'
                        if index + 1 < len(sentences)
                        else ""
                    )
                )
                fresh_page = next((area for area in pages if area["ab"] == index), None)
                if fresh_page is not None:  # the last explanation or the full board makes room
                    if not fresh_page.get("weiter"):
                        if (
                            start + index
                            and self._moved is None
                            and (
                                earlier_board := next(
                                    (
                                        board
                                        for board in reversed(self._boards())
                                        if board.get("lektion") and board.get("gestellt")
                                    ),
                                    None,
                                )
                            )
                        ):
                            # they put it there while Claude was still writing the next steps
                            self._moved = (earlier_board, (1.0, 0.0, 0.0))
                        self._drop_lesson()
                    page = fresh_page
                    with self._board_lock:
                        whole_shapes = [
                            shape
                            for shape in (
                                *(
                                    shape
                                    for shapes, _ in fresh_page["je"].values()
                                    for shape in shapes
                                ),
                                *fresh_page.get("weiter", ()),
                            )
                            if shape["form"] in BOARD_FORMS and "x2" in shape
                        ]
                        self._page = (
                            (fresh_page.get("brett") or {}).get("nr") or "",
                            frame_of(whole_shapes) if whole_shapes else [],
                        )
                        self._plan_page(fresh_page)
                        # moved or enlarged since the pages were planned: the next one stands there
                        # as well
                        if self._moved is not None:
                            board = fresh_page.get("brett") or next(
                                (
                                    shape
                                    for shapes, _ in fresh_page["je"].values()
                                    for shape in shapes
                                    if shape["form"] == "tafel"
                                ),
                                None,
                            )
                            expected = [self._moved[0][key] for key in ("x", "y", "x2", "y2")]
                            if board is None or not self._arrange_page(board, expected):
                                self._moved = (
                                    fitted_into(board, expected, self._page[1] or None)[:2]
                                    if board is not None
                                    else None
                                )
                planned, drawn = page["je"][index]

                # points at a window, not at the board
                def is_spot(shape: dict) -> bool:
                    return any(
                        all(
                            shape.get(key) == area.get(key)
                            for key in ("form", "x", "y", "x2", "y2")
                        )
                        for area in window_spots
                    )

                spots = [shape for shape in planned if is_spot(shape)]
                # "hebe" for an earlier spot: the mark glides back there
                spots += [
                    named[highlight["name"]]
                    for highlight in highlights[index]
                    if is_spot(named[highlight["name"]])
                    and highlight["name"] not in {shape.get("name") for shape in spots}
                ]
                drawn = [
                    for_stage
                    for shape, for_stage in zip(planned, drawn, strict=False)
                    if not is_spot(shape)
                ]
                planned = [shape for shape in planned if not is_spot(shape)]
                board_highlights = [
                    highlight
                    for highlight in highlights[index]
                    if not is_spot(named[highlight["name"]])
                ]
                self.stage.send(
                    {
                        "art": "schritt",
                        "n": start + index + 1,
                        "von": total,
                        "fokus": bool(drawn or board_highlights),
                    }
                )
                # the next step without zoom: all of it can be seen again
                if not board_highlights and not any(shape["form"] == "modell" for shape in drawn):
                    self._zoom_out()
                if not board_highlights and any(
                    shape["form"] == "matrixprodukt" for shape in drawn
                ):
                    # the product highlights by itself: let go of old spots
                    self.stage.send({"art": "hebe", "ziele": []})
                with self._board_lock:
                    if self._moved is None:
                        for shape in planned:
                            self._where_now(shape, None)  # will be there in a moment
                    if drawn and self._moved is not None:
                        expected, transform = self._moved
                        new_board = next(
                            (shape for shape in planned if shape["form"] == "tafel"), None
                        )
                        planned = [
                            {
                                **shape,
                                **{
                                    key: expected[key]
                                    for key in (
                                        "x",
                                        "y",
                                        "x2",
                                        "y2",
                                        "kopf",
                                        "rand",
                                        "gr",
                                        "titelfeld",
                                        "titelzeilen",
                                        "plan",
                                        "gross",
                                        "zuerst",
                                    )
                                    if key in expected
                                },
                                "gestellt": True,
                            }
                            if shape["form"] == "tafel"
                            else self._where_now(shape, transform)
                            for shape in planned
                        ]
                        drawn = self._for_stage(planned)
                    if drawn:
                        present = {
                            name_of(shape): shape
                            for _, _, shape in self.drawings
                            if (shape.get("lektion") or "weiter" in page)
                            and shape.get("nr")
                            and shape["form"] != "tafel"  # its number is no name (_replaced)
                        }
                        for shape, for_stage in zip(planned, drawn, strict=False):
                            shape["nr"] = for_stage["nr"] = f"f{next(self._numbers)}"
                            # on the next page "As it was before" holds as well
                            if shape["form"] == "tafel" and self._moved is not None:
                                self._board_before = [
                                    *self._board_before[-9:],
                                    {
                                        "nr": shape["nr"],
                                        "alt": new_board,
                                        "u": inverse(self._moved[1]),
                                        "wo": self.board_place,
                                        "um": self.board_step,
                                        **({"formen": []} if self._rearranged else {}),
                                    },
                                ]
                            # the same name in a later step: it changes in its place
                            if shape.get("name") in present:
                                for_stage["ersetzt"] = present[shape["name"]]["nr"]
                        replaced = {for_stage.get("ersetzt") for for_stage in drawn} - {None}
                        self.drawings = [
                            drawing
                            for drawing in self.drawings
                            if drawing[2].get("nr") not in replaced
                        ]
                        self.stage.send(
                            {
                                "art": "zeichne",
                                "formen": drawn,
                                "dauer_ms": (LESSON_S + 60 * len(steps)) * 1000,
                                "bleibt": True,
                                "lektion": True,
                            }
                        )
                    self.drawings += [
                        (
                            time.monotonic(),
                            LESSON_S,
                            {**shape, "bleibt": True, "lektion": True, "schirm": self._here()},
                        )
                        for shape in planned
                    ]
                    # one mark travels with the sentences instead of adding circle after circle
                    if spots:
                        with self._in_image():
                            self._set_marks(
                                spots, self._for_stage(spots), LESSON_S, trace, in_lesson=True
                            )
                focused = [
                    {
                        "name": highlight["name"],
                        "hervor": [
                            step
                            for word in highlight.get("hervor", [])
                            if (step := which_place(named[highlight["name"]], word))
                        ],
                        **({"zoom": True} if highlight.get("zoom") is True else {}),
                    }
                    for highlight in board_highlights
                ]
                if focused:
                    self.stage.send({"art": "hebe", "ziele": focused})
                    with self._board_lock:
                        # so that "Zoom out" knows whether it is close up
                        if (i := self._model()) is not None:
                            model = self.drawings[i][2]
                            # never index: := in the expression would hold for the whole loop
                            close_up = next(
                                (
                                    numbers
                                    for drawing in focused
                                    if drawing.get("zoom")
                                    and drawing["hervor"]
                                    and drawing["name"] == model.get("name")
                                    and (
                                        numbers := [
                                            board + 1
                                            for board in part_indexes(
                                                drawing["hervor"][0], model["teile"]
                                            )
                                        ]
                                    )
                                ),
                                [0],
                            )
                            self._note_change(i, {"zoom": close_up[0], "mit": close_up[1:]})
                prepare(sentences[index])
                if index + 1 < len(sentences):
                    # the sound of the next sentence is being made already, so that voice and
                    # drawing come together
                    prepare(sentences[index + 1])
                self._speak_and_wait(
                    sentences[index],
                    sum(drawing_time(shape) for shape in drawn) + (0.6 if spots else 0.0),
                )

    def _for_board(self, per_step: list, where: str) -> dict | None:
        """The user asks about what is there: the picture stays, and only the new things are added
        or change in their place.

        Returns a page as from _pages; None if there is no room for it or Claude wants another
        board.
        """
        everything, standing = (
            [(index, shape) for index, shapes in enumerate(per_step) for shape in shapes],
            self._on_the_board(),
        )
        titles = {shape.get("text", "").lower() for shape in standing if shape["form"] == "tafel"}
        if where or any(
            shape["form"] == "tafel" and shape["text"].lower() not in titles
            for _, shape in everything
        ):
            return None
        everything = [
            (index, dict(shape)) for index, shape in everything if shape["form"] != "tafel"
        ]
        first_index = {}  # the same name in several steps: one place
        for i, (_, shape) in enumerate(everything):
            first_index.setdefault(shape.get("name") or i, i)
        order = sorted(first_index.values())
        raw = [everything[i][1] for i in order]
        replaced = self._replaced(raw)
        dropped = {old_shape["nr"] for old_shape in replaced.values()}
        others = [
            shape for shape in standing if shape["nr"] not in dropped and shape["form"] != "tafel"
        ]
        if (
            sum(weight(shape) for shape in [*others, *raw] if shape["form"] in BOARD_FORMS)
            > SHAPES_PER_PAGE
        ):
            return None
        places = {}
        for j, old in replaced.items():
            raw[j]["name"] = name_of(old)
            if (
                place := self._in_place_of(
                    raw[j],
                    old,
                    others
                    + list(places.values())
                    + [
                        old_shape
                        for key, old_shape in replaced.items()
                        if key != j and key not in places
                    ],
                )
            ) is not None:
                places[j] = place
        fresh = [j for j in range(len(raw)) if j not in places]
        try:
            placed = (
                self._prepare_shapes(
                    [raw[j] for j in fresh], False, True, 0.36, "", dropped, places.values()
                )[0]
                if fresh
                else []
            )
        except WrongInput:
            return None
        boards = [
            shape for shape in standing if shape["form"] == "tafel" and not stands_alone(shape)
        ]
        beside = any(shape["form"] == "tafel" for shape in standing) and not all(
            self._on_board(shape, boards) for shape in placed if shape["form"] in BOARD_FORMS
        )
        # the board grows and stays what it is
        if beside and boards and self._more_room(boards[-1]):
            return self._for_board(per_step, where)
        if beside or self._covers_old(placed, dropped):
            return None
        places |= dict(zip(fresh, placed, strict=False))
        own_place = {
            i: {key: places[j][key] for key in ("x", "y", "x2", "y2") if key in places[j]}
            for j, i in enumerate(order)
        }
        by_step: dict[int, tuple] = {index: ([], []) for index in range(len(per_step))}
        for i, (index, shape) in enumerate(everything):
            j = first_index[shape.get("name") or i] if i not in own_place else i
            by_step[index][0].append(
                places[order.index(i)] if i in own_place else {**shape, **own_place[j]}
            )
        return {
            "ab": 0,
            "je": {
                index: (shapes, self._for_stage(shapes)) for index, (shapes, _) in by_step.items()
            },
            "weiter": standing,
            "brett": next(
                (shape for shape in reversed(standing) if shape["form"] == "tafel"), None
            ),
        }

    def _drop_lesson(self) -> None:
        with self._board_lock:
            self.stage.send({"art": "wischen", "nur": "lektion"})
            self.drawings = [
                drawing
                for drawing in self.drawings
                if not drawing[2].get("lektion") or "marke" in drawing[2]
            ]

    def _zoom_out(self) -> None:
        """If the lesson zoomed in on a part, zoom out again."""
        with self._board_lock:
            if (
                (i := self._model()) is not None
                and self.drawings[i][2].get("lektion")
                and self.drawings[i][2].get("zoom")
            ):
                self._note_change(i, {"zoom": 0})
                self.stage.send({"art": "raum", "zoom": []})

    def _pages(
        self,
        per_step: list,
        highlights: list,
        title: str,
        where: str = "",
        room_left: bool = False,
        pointed_at: Iterable[Any] = (),
    ) -> list[dict]:
        """Spread the shapes over as few boards as possible, all of the same size in the same place.

        If a step does not fit readably any more, a new board begins; what is shown again there
        comes along. Per page: from which step, and for each step (image pixels, for the stage).
        room_left: more is coming, the board leaves room for it. pointed_at: areas in the program
        that it must not cover.
        """

        def plan_page(steps: list) -> dict:
            all_shapes = [shape for _, shapes in steps for shape in shapes]
            # right away as they will stand afterwards: that measures how much room they need
            if self.options.arranges_board:
                from ..overlay.board_arrangement import calm

                all_shapes = [shape if "x" in shape else calm(shape) for shape in all_shapes]
            counts = [len(shapes) for _, shapes in steps]
            if any(shape["form"] in BOARD_FORMS for shape in all_shapes) and not any(
                shape["form"] == "tafel" for shape in all_shapes
            ):
                all_shapes, counts = (
                    [{"form": "tafel", "text": title[:60]}, *all_shapes],
                    [counts[0] + 1, *counts[1:]],
                )
            # the same name in several steps: one place, large enough for every version
            same_name = {}
            for i, shape in enumerate(all_shapes):
                if shape.get("name") and "mass" in shape and "x" not in shape:
                    same_name.setdefault(shape["name"], []).append(i)
            same_name = {group[0]: group for group in same_name.values() if len(group) > 1}
            later = {j for group in same_name.values() for j in group[1:]}
            to_place = [
                {
                    **shape,
                    "mass": (
                        max(all_shapes[j]["mass"][0] for j in same_name[i]),
                        max(all_shapes[j]["mass"][1] for j in same_name[i]),
                        shape["mass"][2],
                    ),
                    "fest": True,
                }
                if i in same_name
                else shape
                for i, shape in enumerate(all_shapes)
                if i not in later
            ]
            without = {count[2].get("nr") for count in self.drawings if count[2].get("lektion")}
            if (
                room_left
                and to_place
                and to_place[0]["form"] == "tafel"
                and all(shape["form"] in BOARD_FORMS and "x" not in shape for shape in to_place[1:])
            ):
                planned = self._new_flow(
                    [
                        shape if "mass" in shape else self._prepare_shape(shape)
                        for shape in to_place[1:]
                    ],
                    to_place[0]["text"],
                    True,
                    where,
                    without,
                    "gross",
                    pointed_at,
                )
                ready = self._for_stage(planned)
            else:
                planned, ready = (
                    self._prepare_shapes(
                        to_place,
                        True,
                        True,
                        0.62 if len(steps) > 1 else 0.36,
                        where,
                        without,
                        kind="gross",
                        pointed_at=pointed_at,
                    )
                    if all_shapes
                    else ([], [])
                )
            if same_name:
                rest = iter(planned)
                planned = [None if i in later else next(rest) for i in range(len(all_shapes))]
                for i, group in same_name.items():
                    own_place = {key: planned[i][key] for key in ("x", "y", "x2", "y2")}
                    first = planned[i]
                    # every version written in the same size, even if one does not fill the field
                    if first.get("ruhig"):
                        own_place |= {
                            "gr": first.get("gr") or (first["x2"] - first["x"]) / first["mass"][0],
                            "frei": True,
                            "links": first.get("links", True),
                        }
                    for j in group:
                        planned[j] = {
                            **all_shapes[j],
                            **own_place,
                            **(
                                {
                                    "gr": own_place["gr"]
                                    * all_shapes[j]["mass"][2]
                                    / first["mass"][2]
                                }
                                if "gr" in own_place
                                else {}
                            ),
                        }
                ready = self._for_stage(planned)
            by_step, i = {}, 0
            for (index, _), count in zip(steps, counts, strict=False):
                by_step[index], i = (planned[i : i + count], ready[i : i + count]), i + count
            return {"ab": steps[0][0], "je": by_step}

        pages: list = []
        open_steps, plan = [], None
        for index, shapes in enumerate(per_step):
            here = {shape.get("name") for _, area in open_steps for shape in area} | {
                shape.get("name") for shape in shapes
            }
            # what is to be pointed at but was on an earlier board comes along again
            missing = [
                highlight
                for highlight in dict.fromkeys(highlight["name"] for highlight in highlights[index])
                if highlight not in here
            ]
            shapes = [
                *(
                    {
                        shape["name"]: shape
                        for area in per_step[:index]
                        for shape in area
                        if shape.get("name") in missing
                    }.values()
                ),
                *shapes,
            ]
            try:
                if (
                    open_steps
                    and shapes
                    and sum(
                        weight(shape)
                        for area in (*(area for _, area in open_steps), shapes)
                        for shape in area
                    )
                    > SHAPES_PER_PAGE
                ):
                    raise WrongInput("volle Tafel")
                plan, open_steps = (
                    plan_page([*open_steps, (index, shapes)]),
                    [*open_steps, (index, shapes)],
                )
            except WrongInput:
                if not open_steps:
                    raise
                pages.append(plan)
                present = {shape.get("name") for shape in shapes}
                carried = [
                    shape
                    for shape in dict.fromkeys(highlight["name"] for highlight in highlights[index])
                    if shape not in present
                ]
                old = list(
                    {
                        shape["name"]: shape
                        for area in per_step[:index]
                        for shape in area
                        if shape.get("name") in carried
                    }.values()
                )
                open_steps = [(index, [*old, *shapes])]
                try:
                    plan = plan_page(open_steps)
                except WrongInput:
                    open_steps = [(index, shapes)]
                    plan = plan_page(open_steps)
        pages.append(plan)
        return pages

    def _speak_and_wait(self, sentence: str, at_least: float) -> None:
        """Speak the sentence and return when it is over and the drawing is there.

        Without a voice, that is when one has read it. If the user interrupts, Morph is silent and
        waits for what comes; if the explanation goes on, it says the sentence again from the
        beginning.
        """
        while not self._speak_once(sentence, at_least):
            self._wait_for_sentence()
            self._linger()
            at_least = 0.0  # it is drawn already
        self._linger()

    def linger(self) -> None:
        """The user is trying something out on the board ("Turn it"): the step is theirs until they
        say "Go on".
        """
        if self.explaining:
            self._lingers_since = time.monotonic()

    def go_on(self) -> bool:
        """After "Go on": True if the explanation was just waiting for the user."""
        waited, self._lingers_since = self.explaining and self._lingers_since is not None, None
        self.interrupted.clear()
        return waited

    def _linger(self) -> None:
        """Wait as long as the user takes part.

        After ASK_AFTER_S of silence Morph asks once quietly, after GIVE_UP_AFTER_S they are
        probably gone: then the explanation ends, the board stays, and "Go on" takes it up again.
        """
        asked = False
        while (since := self._lingers_since) is not None:
            if self.stop.is_set():
                self.stage.send({"art": "anhalten"})
                raise Stopped("Unterbrochen")
            if self.interrupted.is_set():
                self._wait_for_sentence()
            elif self.user.is_talking() or self.voice_speaks():
                self._lingers_since = time.monotonic() if self._lingers_since is not None else None
            elif time.monotonic() - since > (GIVE_UP_AFTER_S if asked else ASK_AFTER_S):
                if asked:
                    self._lingers_since = None
                    self.speech.end_quietly()
                    raise Stopped("Unterbrochen")
                asked = True
                self._lingers_since = time.monotonic()
                self.speech.ask_to_go_on()
            time.sleep(0.03)

    def voice_speaks(self) -> bool:
        speaking = getattr(self.voice, "speaking", None)
        return speaking is not None and speaking.is_set()

    def _wait_for_sentence(self) -> None:
        if hasattr(self.voice, "silence"):
            self.voice.silence()
        since = time.monotonic()
        while self.interrupted.is_set():
            if self.user.is_talking():
                since = time.monotonic()
            # only tapped: they wanted silence
            if not self.stop.is_set() and time.monotonic() - since > INTERRUPTED_S:
                self.speech.end_quietly()
            if self.stop.is_set():
                self.stage.send({"art": "anhalten"})
                raise Stopped("Unterbrochen")
            time.sleep(0.03)

    def _speak_once(self, sentence: str, at_least: float) -> bool:
        voice, start = self.voice, time.monotonic()

        # always the whole sentence of the step
        def show(_: str) -> None:
            return self.stage.send({"art": "sage", "text": sentence})

        if getattr(voice, "shows_along", False):
            voice.say(sentence, show=show)
        else:
            show(sentence)
            voice.say(sentence)
        speaking, pending = getattr(voice, "speaking", None), getattr(voice, "_post", None)
        reading = max(1.4, len(sentence) * READING_S)
        aloud = (
            speaking is not None
            and getattr(voice, "is_on", True)
            and not getattr(voice, "muted", False)
        )
        begun = False
        while True:
            if self.stop.is_set():
                voice.silence() if hasattr(voice, "silence") else None
                # otherwise the stage goes on drawing what it has got already
                self.stage.send({"art": "anhalten"})
                raise Stopped("Notstopp")
            if self.interrupted.is_set():
                return False
            elapsed = time.monotonic() - start
            # turned silent midway: the rest is read
            aloud = aloud and not getattr(voice, "muted", False)
            talking = (
                aloud
                and speaking is not None
                and (speaking.is_set() or (pending is not None and not pending.empty()))
            )
            begun = begun or talking
            # the voice takes a moment to start; if nothing comes within 1.5 s, the reading time
            # counts
            over = (
                (not talking if begun else elapsed > max(reading, 1.5))
                if aloud
                else elapsed > reading
            )
            if elapsed >= at_least and (over or elapsed > 3 * reading + 8):
                return True
            time.sleep(0.03)
