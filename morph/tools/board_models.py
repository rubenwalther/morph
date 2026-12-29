"""Fixed commands for a 3D model on the board: turn, cut, open, colour."""

from __future__ import annotations

import re
import time
from typing import Any

from ..desktop.screens import on_the_board
from ..graphics import motion
from ..graphics.saved_models import find_name as finde_modell
from ..graphics.saved_models import part_indexes, part_names
from ..overlay.board import joined_lines

TURN_SPEED = {
    "schneller": 1.6,
    "langsamer": 1 / 1.6,
    "viel schneller": 2.5,
    "viel langsamer": 1 / 2.5,
}

# (turn, tilt) in degrees
VIEWS = {
    "oben": (0.0, 80.0),
    "unten": (0.0, -60.0),
    "vorne": (0.0, 8.0),
    "hinten": (180.0, 10.0),
    "links": (90.0, 8.0),
    "rechts": (-90.0, 8.0),
    "schraeg": (-32.0, 22.0),
}


class BoardModels:
    """Changes the model that is on the board, without Claude."""

    def _model(self) -> int | None:
        """The position of the model drawn last that is still there."""
        now = time.monotonic()
        return next(
            (
                i
                for i in range(len(self.drawings) - 1, -1, -1)
                if self.drawings[i][2]["form"] == "modell"
                and now - self.drawings[i][0] < self.drawings[i][1]
            ),
            None,
        )

    def has_model(self, what: str = "", value: str = "") -> bool:
        """Is there a model that this command can mean?

        what "ganz": only if it is open, otherwise "Put it together" means something else. "zoom":
        only to a part that exists, and back only if it is close up.
        """
        with self._board_lock:
            if (i := self._model()) is None:
                return False
            shape = self.drawings[i][2]
            if what == "zoom":
                return (
                    bool(shape.get("zoom"))
                    if not value
                    else bool(finde_modell(value, part_names(shape["teile"])))
                )
            return what != "ganz" or bool(shape.get("schnitt") or shape.get("zerlegt"))

    @on_the_board
    def change_model(self, what: str, value: Any = "") -> bool:
        """Carry out a fixed command such as "Turn it", "Cut it open", "From above" or "Let it run".

        The model on the board changes, without Claude and without a new drawing.
        """
        change = {
            "schneide": {"schnitt": "viertel", "zerlegt": False},
            "zerlege": {"schnitt": "", "zerlegt": True},
            "ganz": {"schnitt": "", "zerlegt": False},
        }.get(what, {})
        if what == "von":
            change = {"blick": list(VIEWS[value]), "blick_frei": value == "schraeg"}
        with self._board_lock:
            if (i := self._model()) is None:
                return False
            shape = self.drawings[i][2]
            if what == "laufe":  # value: the order from motion.command_for
                if not value.get("an") and not value.get("nur"):
                    self.turned_at = -1e9  # that also ends the round of "Turn it"
                # otherwise it was only turning ("Turn it", "Hold it"), there is nothing to remember
                if value.get("an") or shape.get("lauf"):
                    self._note_change(i, {"lauf": motion.remember(shape.get("lauf"), value)})
                self.stage.send(
                    {
                        "art": "raum",
                        "aendern": {"lauf": value},
                        "dauer_ms": self._keep_longer(i, motion.RUN_S + 30),
                    }
                )
                self._hold(motion.RUN_S + 30)
                return True
            if what == "zoom":
                numbers = (
                    [
                        number + 1
                        for number in part_indexes(
                            finde_modell(value, part_names(shape["teile"])) or "", shape["teile"]
                        )
                    ]
                    if value
                    else []
                )
                self._note_change(i, {"zoom": numbers[0] if numbers else 0, "mit": numbers[1:]})
                self.stage.send(
                    {"art": "raum", "zoom": numbers, "dauer_ms": self._keep_longer(i, 60)}
                )
                return True
            # back to what was there before taking it apart: cut open stays cut open
            if what == "ganz" and shape.get("zerlegt"):
                change["schnitt"] = shape.get("vorher", "")
            note = (
                {"vorher": shape.get("schnitt", "")}
                if what == "zerlege" and not shape.get("zerlegt")
                else {}
            )
            # from close up only this one part could be seen: first back, then apart
            if what == "zerlege" and shape.get("zoom"):
                change["zoom"] = 0
            if what == "drehe":
                self.turned_at = time.monotonic()
                note = (
                    {
                        "tempo": 1.0
                        if value == "normal"
                        else min(
                            max(shape.get("tempo", 1.0) * TURN_SPEED.get(value, 1.0), 0.2), 4.0
                        )
                    }
                    if value
                    else {}
                )
            self._note_change(i, {**change, **note})
            self.stage.send(
                {
                    "art": "raum",
                    **(
                        {"aendern": change}
                        if change
                        else {
                            "drehe": True,
                            **({"tempo": round(note["tempo"], 2)} if value else {}),
                        }
                    ),
                    "dauer_ms": self._keep_longer(i, 60),
                }
            )
            self._hold(60)
        return True

    def _thing_called(self, what: str) -> tuple[int, str, tuple] | None:
        """The one thing on the board with this name.

        Returns (position in the list, "kaesten" or "teile" or "", numbers in there: several if a
        model is built in more detail there). None: there is none, or more than one.
        """
        candidates, standing = [], {id(drawing) for drawing in self._standing()}
        for i, drawing in enumerate(self.drawings):
            shape = drawing[2]
            if id(drawing) not in standing or not shape.get("nr") or shape["form"] == "tafel":
                continue
            candidates += [
                (name, (i, "", ()))
                for name in (shape.get("text"), shape.get("name"), shape["form"])
                if name
            ]
            for part_list in ("kaesten", "teile"):
                for number, part in enumerate(shape.get(part_list) or ()):
                    candidates += [
                        (
                            name,
                            (
                                i,
                                part_list,
                                tuple(
                                    index
                                    for index, other in enumerate(shape[part_list])
                                    if name in other.get("gruppe", ())
                                )
                                or (number,),
                            ),
                        )
                        for name in (
                            joined_lines(part["zeilen"])
                            if part.get("zeilen")
                            else part.get("text"),
                            part.get("id"),
                            *part.get("gruppe", ()),
                        )
                        if name
                    ]
        wanted = (
            re.sub(
                r"[\s-]*\b(?:teil|knoten|feld|kästchen|part|node)$", "", str(what).strip().lower()
            )
            or what
        )
        name = finde_modell(wanted, [number for number, _ in candidates])
        places = {where for number, where in candidates if name and number.lower() == name.lower()}
        return places.pop() if len(places) == 1 else None

    @on_the_board
    def can_colour(self, what: str) -> bool:
        with self._board_lock:
            return self.view is not None and self._thing_called(what) is not None

    @on_the_board
    def colour(self, what: str, colour: str) -> bool:
        """Carry out a fixed command such as "Make the yeast red": exactly that changes in its
        place, without Claude.
        """
        with self._board_lock:
            if self.view is None or (place := self._thing_called(what)) is None:
                return False
            i, part_list, numbers = place
            shape = self.drawings[i][2]
            change: dict[str, Any] = (
                {
                    part_list: [
                        {**part, "farbe": colour} if index in numbers else part
                        for index, part in enumerate(shape[part_list])
                    ]
                }
                if part_list
                else {"farbe": colour}
            )
            if shape["form"] == "modell":
                change = (
                    {
                        part_list: [
                            {**part, "gewollt": True} if index in numbers else part
                            for index, part in enumerate(change[part_list])
                        ]
                    }
                    if part_list
                    else change
                )
                # remembered as well: if it gets more detailed later, the colour stays
                if (
                    part_list
                    and self.features.models is not None
                    and shape["text"] in self.features.models.entries
                ):
                    self.features.models.remember(
                        self.features.models.resolve(
                            {
                                "form": "modell",
                                "vorlage": shape["text"],
                                "teile": [
                                    {"text": shape[part_list][index]["text"], "farbe": colour}
                                    for index in numbers
                                    if shape[part_list][index]["text"]
                                ],
                            }
                        )[0]
                    )
                self._note_change(i, change)
                self.stage.send(
                    {"art": "raum", "aendern": change, "dauer_ms": self._keep_longer(i, 60)}
                )
                self._hold(60)
                return True
            # in the other versions too (board_arrangement.py)
            if part_list in (original := shape.get("ur") or {}) and original[part_list]:
                change["ur"] = {
                    **original,
                    part_list: [
                        {**part, "farbe": colour} if index in numbers else part
                        for index, part in enumerate(original[part_list])
                    ],
                }
            # measured already: it stays exactly where it is
            shapes = [
                {
                    key: value
                    for key, value in shape.items()
                    if key not in ("nr", "bleibt", "lektion", "schirm")
                }
                | change
            ]
            self._place(shapes, self._for_stage(shapes), {0: shape}, 60, False)
        return True
