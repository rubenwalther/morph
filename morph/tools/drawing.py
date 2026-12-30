"""Drawing: checking the shapes, putting them on the stage and pointing at places."""

from __future__ import annotations

import time

from ..desktop.screens import on_the_board
from ..graphics import motion
from ..graphics.saved_models import describe_parts
from ..overlay.board import BOARD_FORMS, BoardError, prepare_shape
from ..overlay.board_placement import TITLE_BAR, TOGETHER, stands_alone
from ..overlay.pointing import SHOWS_S
from .board_shapes import SHAPES_PER_PAGE, STAYS_S, name_of, weight
from .errors import WrongInput
from .results import Answer
from .tool_list import OWN_SCHEMAS


class Drawing:
    """Carries out the drawing and pointing tools."""

    def _for_stage(self, shapes: list) -> list:
        drawn, view = [], self.view
        for shape in shapes:
            motion.begin(shape, self.said)
            for_stage = {
                key: value
                for key, value in shape.items()
                if key
                not in (
                    "mass",
                    "x",
                    "y",
                    "x2",
                    "y2",
                    "punkte",
                    "gross",
                    "groesse",
                    "gestellt",
                    "ur",
                    "fassung",
                    "mehr",
                    "fest",
                    "plan",
                    "titelfeld",
                    "zuerst",
                    "gr",
                    "hinweis",
                )
            }
            factor = view.height / view.image_height
            if "gr" in shape:  # the size of the writing, in real pixels
                for_stage["gr"] = round(shape["gr"] * factor, 2)
            if "mass" in shape:
                # the stage writes as large as fits into the field
                for_stage["m"] = [round(value, 3) for value in shape["mass"][:2]]
            if shape["form"] == "freihand":
                if len(shape.get("punkte", [])) < 2 or any(
                    len(position) != 2 for position in shape["punkte"]
                ):
                    raise WrongInput("freihand braucht mindestens zwei punkte [x, y]")
                for_stage["punkte"] = [list(self._point(position)) for position in shape["punkte"]]
            else:
                needed = ("x", "y") if shape["form"] == "text" else ("x", "y", "x2", "y2")
                if any(key not in shape for key in needed):
                    raise WrongInput(f"{shape['form']} braucht {', '.join(needed)}")
                for_stage["x"], for_stage["y"] = self._point((shape["x"], shape["y"]))
                if "x2" in needed:
                    for_stage["x2"], for_stage["y2"] = self._point((shape["x2"], shape["y2"]))
            if shape["form"] == "tafel":
                # room for the title in real pixels
                for_stage["kopf"] = round(shape.get("kopf", TITLE_BAR) * factor)
                if "titelfeld" in shape:
                    for_stage["titel"] = {
                        "z": for_stage.pop("titelzeilen"),
                        "gr": for_stage.pop("gr"),
                        **{
                            key: round(value * factor, 2)
                            for key, value in zip("xyb", shape["titelfeld"], strict=False)
                        },
                    }
            drawn.append(for_stage)
        return drawn

    @on_the_board
    def _w_zeichne(
        self,
        formen: list,
        vorher_wischen: bool = False,
        dauer_s: float = 60,
        bleiben: bool = False,
        fertig: bool = False,
        wo: str = "",
        spur: bool = False,
        mehr: list | None = None,
        sinn: str = "",
        bei: list | None = None,
    ) -> Answer:
        """sinn and bei have been read by _waehle_ort already (board_spot.py)."""
        ahead, self._ahead = self._ahead, None
        if self.features.building_together is not None:
            formen = self.features.building_together.steps.whole_shapes(formen)
        mehr = mehr if self.options.arranges_board else None
        with self._board_lock:  # if the board is just moving, this waits
            if ahead is not None:
                if text := self._finish_drawing(
                    ahead, formen, vorher_wischen, dauer_s, bleiben, wo, mehr
                ):
                    return text, False
                # it does not fit together: arrange everything anew, as usual
                self.take_ahead(ahead)
            formen = [self._in_old_place(shape) for shape in formen]
            if (pointers := self._pointers(formen)) is not None:
                return self._point_at(
                    pointers,
                    vorher_wischen,
                    STAYS_S if bleiben else min(max(float(dauer_s), 5), STAYS_S),
                    bleiben,
                    spur,
                )
            return self._draw(formen, vorher_wischen, dauer_s, bleiben, wo, mehr)

    def _in_old_place(self, shape: dict) -> dict:
        """ "Make the circle red": a circle, an arrow or a text with a name that is there already
        needs no coordinates.
        """
        if (
            shape["form"] in BOARD_FORMS
            or shape["form"] == "tafel"
            or not shape.get("name")
            or "x" in shape
            or shape.get("punkte")
        ):
            return shape
        old = next(
            (
                candidate
                for candidate in self._named(shape["name"])
                if candidate["form"] not in BOARD_FORMS
                and shape["name"].lower()
                in (
                    str(candidate.get("name", "")).lower(),
                    candidate.get("nr"),
                    str(candidate.get("marke", "")).lower(),
                )
            ),
            None,
        )
        return (
            {
                **{key: old[key] for key in ("x", "y", "x2", "y2", "punkte", "text") if key in old},
                **shape,
            }
            if old
            else shape
        )

    def _point_at(
        self, pointers: list, wipe_first: bool, seconds: float, stay: bool, trace: bool
    ) -> Answer:
        shapes, drawn = self._prepare_shapes(pointers, wipe_first)
        if wipe_first:  # only the drawings: the last mark glides over anyway
            self.stage.send({"art": "wischen", "nur": "dirigent"})
            self.drawings = [
                drawing
                for drawing in self.drawings
                if drawing[2].get("bleibt") or "marke" in drawing[2]
            ]
        leads = (
            not stay
            and not trace
            and "stellen" in OWN_SCHEMAS["zeige"]["properties"]
            and not (self.guide.is_on or self.guide.only_shows)
        )
        walk = self.pointing.for_mark(drawn) if leads else None
        ids = self._set_marks(shapes, drawn, seconds, trace, stays=stay)
        if walk is not None:  # not only marking it: lead the user there (pointing.py)
            walk.lead_there(ids)
            self.marks.let_fade(ids, min(seconds, SHOWS_S), seconds)
        return "OK" + (
            ", bleibt stehen, solange die Stelle stimmt, bis der Nutzer 'wisch weg' sagt."
            if stay
            else ""
        ), False

    def _draw(
        self,
        shapes: list,
        wipe_first: bool,
        seconds: float,
        stay: bool,
        where: str,
        more: list | None = None,
    ) -> Answer:
        if (
            not where
            and [shape["form"] for shape in shapes if shape["form"] != "tafel"] == ["modell"]
            and (
                text := self._rebuild(
                    next(shape for shape in shapes if shape["form"] == "modell"), seconds, stay
                )
            )
        ):
            return text, False
        if self.view is None:
            raise WrongInput("Zuerst ein Bild machen (screenshot)")
        describe = [
            shape.get("vorlage")
            for shape in shapes
            if shape["form"] == "modell" and shape.get("vorlage")
        ]
        try:  # prepare only once: several sizes are tried
            raw = [self._prepare_shape(shape) for shape in shapes]
            if more:
                from ..overlay.board_arrangement import add_details

                add_details(more, raw)
        except BoardError as error:
            raise WrongInput(str(error)) from None
        self.remove_old_marks()
        # somewhere else it has to be drawn again
        wipe_first = wipe_first and not (not where and self._clear_for(raw))
        seconds = STAYS_S if stay else min(max(float(seconds), 5), STAYS_S)
        replaced = {
            i: old_shape
            for i, old_shape in self._replaced(raw).items()
            if not wipe_first or old_shape.get("bleibt") and not old_shape.get("lektion")
        }
        # named again as it is there already: it stays untouched
        if doubled := [
            i
            for i, old_shape in replaced.items()
            if self._is_unchanged(old_shape, raw[i])
            and (not where or raw[i]["form"] == "tafel")
            and (not stay or old_shape.get("bleibt"))
        ]:
            self._hold(seconds)
            replaced = {i: old_shape for i, old_shape in replaced.items() if i not in doubled}
            remaining = [i for i in range(len(raw)) if i not in doubled]
            raw, replaced = (
                [raw[i] for i in remaining],
                {remaining.index(i): old_shape for i, old_shape in replaced.items()},
            )
            if not raw:
                return "OK, diese Tafel steht schon.", False
        dropped, gone, grown, arranged = (
            {old_shape["nr"] for old_shape in replaced.values()},
            [],
            False,
            None,
        )

        def arrange() -> list:
            return self._prepare_shapes(
                [raw[i] for i in fresh],
                wipe_first,
                any(raw[i]["form"] in BOARD_FORMS for i in fresh),
                0.36,
                where,
                dropped | {shape["nr"] for shape in gone},
                fixed.values(),
            )[0]

        fixed, fresh = {}, list(range(len(raw)))
        if replaced and not where and not wipe_first:
            arranged = self._fit_replacement(raw, replaced)
        while arranged is None:
            fixed, new_board = (
                {},
                any(shape["form"] == "tafel" and i not in replaced for i, shape in enumerate(raw)),
            )
            # a new board takes in what was changed as well
            for i, old in replaced.items() if not where and not new_board else ():
                others = (
                    [
                        shape
                        for _, _, shape in self._standing()
                        if shape.get("nr") not in dropped
                        and (shape.get("bleibt") and not shape.get("lektion") or not wipe_first)
                    ]
                    + list(fixed.values())
                    + [
                        old_shape
                        for other, old_shape in replaced.items()
                        if other != i and other not in fixed
                    ]
                )
                if (own_place := self._in_place_of(raw[i], old, others)) is not None:
                    fixed[i] = own_place
            fresh = [i for i in range(len(raw)) if i not in fixed]
            free = [
                index
                for index, i in enumerate(fresh)
                if raw[i]["form"] in BOARD_FORMS and "x" not in raw[i]
            ]
            if not free or new_board:
                break
            boards = (
                [one_board for one_board in self._boards() if not stands_alone(one_board)]
                if not where and not wipe_first
                else []
            )
            placed = arrange() if boards else []
            if boards and all(
                self._on_board(placed[index], boards)
                and not any(
                    self._overlap(placed[index], shape)
                    for shape in self._on_the_board()
                    if shape["nr"] not in dropped
                )
                for index in free
            ):
                break  # they have room on the board that is there already
            if (
                boards
                and not replaced
                and len(free) == len(raw)
                and (stay or not boards[-1].get("bleibt") or boards[-1].get("lektion"))
                and (arranged := self._fit_in(boards[-1], raw)) is not None
            ):
                break  # what is on it moves together for them
            # if it is still small, it grows for them
            if (
                boards
                and sum(
                    weight(shape)
                    for shape in [
                        *(shape for shape in self._on_the_board() if shape["nr"] not in dropped),
                        *raw,
                    ]
                )
                <= SHAPES_PER_PAGE
                and (stay or not boards[-1].get("bleibt") or boards[-1].get("lektion"))
                and self._more_room(boards[-1])
            ):
                replaced, grown = (
                    {
                        i: next(
                            shape
                            for _, _, shape in self._standing()
                            if shape.get("nr") == old_shape["nr"]
                        )
                        for i, old_shape in replaced.items()
                    },
                    True,
                )
                continue
            if (
                boards
                and not replaced
                and len(free) == len(raw)
                and (stay or not boards[-1].get("bleibt") or boards[-1].get("lektion"))
                and (arranged := self._fit_in(boards[-1], raw, TOGETHER) or None)
            ):
                break
            # a board of its own, also without a title: then it has its fixed size and its place
            raw, fresh = (
                [prepare_shape({"form": "tafel", "text": ""}), *raw],
                [0, *(i + 1 for i in fresh)],
            )
            replaced, fixed = (
                {i + 1: old_shape for i, old_shape in replaced.items()},
                {i + 1: own_place for i, own_place in fixed.items()},
            )
            break
        while arranged is None:
            for _ in range(4):
                placed = arrange() if fresh else []
                if wipe_first or not (
                    in_the_way := self._covers_old(
                        placed, dropped | {shape["nr"] for shape in gone}
                    )
                ):
                    break
                # nobody can read things on top of each other: what is in the way goes, and then
                # there may be more room
                gone += in_the_way
            if not any(
                self._overlap(shape, own_place)
                for i, shape in zip(fresh, placed, strict=False)
                if "x" not in raw[i]
                for own_place in fixed.values()
            ):
                break
            # there was no room next to what was changed: then that moves too
            fixed, fresh, gone = {}, list(range(len(raw))), []
        places = {
            **fixed,
            **dict(zip(fresh, placed if arranged is None else arranged, strict=False)),
        }
        shapes = [dict(places[i]) for i in range(len(raw))]
        drawn = self._for_stage(shapes)
        if wipe_first:
            self._new_topic()
        elif gone:
            self._take_away(gone)
        self._place(shapes, drawn, replaced, seconds, stay)
        if grown and (
            board := next(
                (
                    one_board
                    for shape in shapes
                    if shape["form"] in BOARD_FORMS and (one_board := self._board_under(shape))
                ),
                None,
            )
        ):
            self._straighten(board)
            current = {shape.get("nr"): shape for _, _, shape in self._standing()}
            shapes = [current.get(shape["nr"], shape) for shape in shapes]
        return self._drawn_text(shapes, drawn, replaced, gone, bool(describe), stay), False

    def _drawn_text(
        self,
        shapes: list,
        drawn: list,
        replaced: dict[int, dict],
        gone: list,
        describe: bool,
        stay: bool,
    ) -> str:
        """For Claude: what stands where."""
        where = ", ".join(
            f"{shape['form']} «{name_of(shape)}» {shape['x']},{shape['y']} bis "
            f"{shape['x2']},{shape['y2']}"
            for shape in shapes
            if shape["form"] in BOARD_FORMS
        )
        removed = ", ".join(
            name_of(shape) for shape in gone if shape["form"] != "tafel" or shape.get("text")
        )
        report = (
            (f" Platz: {where}." if where else "")
            + (
                f" An ihrer Stelle ersetzt: {', '.join(name_of(shapes[i]) for i in replaced)}. "
                f"Der Rest steht noch."
                if replaced
                else ""
            )
            + (f" Dafür war kein Platz mehr, weg sind: {removed}." if gone else "")
        )
        report += "".join(
            " Ergebnis des Produkts: "
            + "; ".join(" ".join(f"{value:g}" for value in row) for row in for_stage["c"])
            + "."
            for for_stage in drawn
            if "c" in for_stage
        )
        report += "".join(
            f" Modell «{shape['text']}» gemerkt."
            + (f" Teile: {describe_parts(shape['teile'])}." if describe else "")
            for shape in shapes
            if shape["form"] == "modell" and shape["text"] in self.features.models.entries
        )
        report += "".join(
            motion.collisions(shape["teile"])
            + "".join(f" {hint}" for hint in shape.get("hinweis", ()))
            for shape in shapes
            if shape["form"] == "modell"
        )
        return (
            "OK, bleibt stehen, bis der Nutzer 'wisch weg' sagt (höchstens 24 Stunden)."
            if stay
            else "OK"
        ) + report

    def _place(self, shapes: list, drawn: list, replaced: dict, seconds: float, stay: bool) -> None:
        """Put shapes on the stage and into the list.

        What was changed, and what is added to a board that is there, stays as long as what it
        belongs to.
        """
        now, screen = time.monotonic(), (self.view.left, self.view.top)
        if (
            any(shape["form"] in BOARD_FORMS or shape["form"] == "tafel" for shape in shapes)
            or replaced
        ):
            self._hold(seconds)
        groups: list[tuple[tuple, list]] = []
        for i, (shape, for_stage) in enumerate(zip(shapes, drawn, strict=False)):
            shape["nr"] = for_stage["nr"] = f"f{next(self._numbers)}"
            like = replaced.get(i) or self._board_under(shape) or {}
            kind = (bool(stay or like.get("bleibt")), bool(like.get("lektion")) and not stay)
            rest = next(
                (
                    round(left_over)
                    for drawing in self.drawings
                    if drawing[2] is like
                    and (left_over := drawing[1] - (now - drawing[0])) > seconds + 1
                ),
                seconds,
            )
            if i in replaced:
                for_stage["ersetzt"] = replaced[i]["nr"]
                # it grows with it on the stage
                if (
                    shape["form"] in BOARD_FORMS
                    and (board := self._board_under(replaced[i]))
                    and board["x"] <= shape["x"] <= board["x2"]
                    and board["y"] <= shape["y"] <= board["y2"]
                    and not board.get("groesse")
                ):
                    board |= {
                        "x2": max(board["x2"], shape["x2"] + 18),
                        "y2": max(board["y2"], shape["y2"] + 18),
                    }
            if not groups or groups[-1][0] != (kind, rest):
                groups.append(((kind, rest), []))
            groups[-1][1].append((shape, for_stage))
        dropped = {old_shape["nr"] for old_shape in replaced.values()}
        self.drawings = [
            drawing for drawing in self.drawings if drawing[2].get("nr") not in dropped
        ]
        for ((stays, lesson), rest), pairs in groups:
            self.stage.send(
                {
                    "art": "zeichne",
                    "formen": [for_stage for _, for_stage in pairs],
                    "dauer_ms": int(rest * 1000),
                    "bleibt": stays,
                    **({"lektion": True} if lesson else {}),
                }
            )
            self.drawings += [
                (
                    now,
                    rest,
                    {
                        **shape,
                        "bleibt": stays,
                        **({"lektion": True} if lesson else {}),
                        "schirm": screen,
                    },
                )
                for shape, _ in pairs
            ]

    def _w_zeige(
        self,
        x: float | None = None,
        y: float | None = None,
        text: str = "",
        stellen: list | None = None,
        zurueck: bool = False,
        fertig: bool = False,
        lesestab: bool | None = None,
    ) -> Answer:
        """Point at something.

        With stellen: glide there, mark it, show small things large next to it and speak
        (pointing.py). lesestab: the glass under the mouse, on or off. Otherwise only the figure
        flies there.
        """
        if lesestab is not None:
            answer = (
                self.reading_bar.follow()
                if lesestab
                else "OK, er ist weg."
                if self.reading_bar.end()
                else "OK, es war keiner da."
            )
            if not stellen:
                return answer, False
        if stellen:
            self._remove_noted()  # under the last board the user would not see the spot
            return self.pointing.run(stellen, zurueck), False
        if x is None or y is None or not text.strip():
            raise WrongInput("zeige braucht stellen, oder x, y und text")
        # like a circle at this spot: if the board covers it, the board goes
        self.judge_board("_w_zeichne", [{"form": "kreis", "x": x, "y": y, "x2": x, "y2": y}], [])
        if self.view is not None:  # one that is meant to stay makes room
            self._make_room(
                [{"form": "kreis", "x": x - 20, "y": y - 20, "x2": x + 20, "y2": y + 20}]
            )
        self._fly_figure(*self._point((x, y)), text=text[:160])
        return "OK", False
