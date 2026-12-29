"""Facts about a single shape on the board: weight, drawing time, outline and name."""

from __future__ import annotations

from ..graphics.saved_models import part_names
from ..overlay.board import BOARD_FORMS, joined_lines

# shapes per board in a lesson: more is too much at once; formulas and key sentences count half
SHAPES_PER_PAGE = 5


def weight(shape: dict) -> float:
    return (
        0
        if shape["form"] not in BOARD_FORMS
        else 0.5
        if shape["form"] in ("formel", "kasten")
        else 1
    )


def drawing_time(shape: dict) -> float:
    """About how long the stage draws a shape; the next step waits for it."""
    seconds = {
        "netz": len(shape.get("kaesten", ())) * 0.24 + len(shape.get("wege", ())) * 0.16,
        "tabelle": len(shape.get("zeilen", ())) * 0.35,
        "liste": len(shape.get("eintraege", ())) * 0.4,
        "zeitstrahl": len(shape.get("werte", ())) * 0.4,
        "skizze": len(shape.get("teile", ())) * 0.2,
        "modell": 2.2
        + min(len(shape.get("teile", ())) * 0.4, 3.2)
        + 0.9 * (shape.get("zerlegt") is True),
        "matrixprodukt": 7.0,
        "graph": 2.4,
        "balken": 1.4,
        "anteile": 1.5,
        "matrix": 1.1,
        "tafel": 0.7,
        "code": len(shape.get("zeilen", ())) * 0.25,
    }
    return seconds.get(shape["form"], 0.6) + 0.3


def in_short(shape: dict) -> str:
    """What a shape on the board says, for Claude's next task ("and the second line?")."""
    if shape["form"] == "matrix":
        parts = [" ".join(cell) for cell in shape["zeilen"]]
    elif shape["form"] == "tabelle":
        parts = [" | ".join(joined_lines(cell) for cell in row) for row in shape["zeilen"]]
    elif shape["form"] == "liste":
        parts = [joined_lines(entry) for entry in shape["eintraege"]]
    elif shape["form"] == "netz":
        parts = [joined_lines(box["zeilen"]) for box in shape["kaesten"]]
    elif shape["form"] in ("balken", "anteile"):
        parts = [f"{value['name']} {value['wert']:g}" for value in shape["werte"]]
    elif shape["form"] == "zeitstrahl":
        parts = [f"{value['name']} {joined_lines(value['zeilen'])}" for value in shape["werte"]]
    # the names of the parts, so that Claude can highlight one of them later
    elif shape["form"] in ("skizze", "modell"):
        parts = part_names(shape["teile"])
        if shape.get("zoom"):
            number = shape["zoom"]
            close_up = shape["teile"][number - 1]["text"] or f"Teil {number}"
            parts = [f"von nahem {close_up}", *parts]
    elif shape["form"] in ("feld", "code"):
        parts = shape["zellen" if shape["form"] == "feld" else "zeilen"]
    elif shape["form"] == "abbildung":
        parts = [shape["unter"]]
    else:
        return ""
    return "; ".join(parts)[:300]


def outline(shape: dict) -> dict:
    """The same drawing with a frame, also for text and freehand: shows on which board it is."""
    if shape["form"] == "freihand" and shape.get("punkte"):
        return shape | {
            "x": min(point[0] for point in shape["punkte"]),
            "y": min(point[1] for point in shape["punkte"]),
            "x2": max(point[0] for point in shape["punkte"]),
            "y2": max(point[1] for point in shape["punkte"]),
        }
    return (
        {"x": -1, "y": -1}
        | shape
        | {"x2": shape.get("x2", shape.get("x", -1)), "y2": shape.get("y2", shape.get("y", -1))}
    )


def name_of(shape: dict) -> str:
    """The name by which Claude changes or removes a drawing that is on the screen."""
    return str(shape.get("name") or shape.get("nr") or shape.get("marke") or shape["form"])


STAYS_S = 86400  # drawings that stay: until "wipe it away", at most one day
