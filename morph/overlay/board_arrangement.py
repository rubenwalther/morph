"""How the content of a board arranges itself by the space it has: one below the other on a narrow
board, side by side on a wide one, with details on a large one.

Every shape comes in a few versions (`versions_of`): the same list in shorter lines, the same net
from top to bottom, a timeline that runs downwards. A few plans are made of them
(`Arrangement.plans`): which shapes stand side by side, which below each other, and each in which
version. For a given box the plan wins that is written largest in it (`best_plan`), and `arrange`
puts everything in its place.

A board is built like this: at the top left the title, which states the insight, below it a sentence
as ordinary text, and large at the bottom the one thing to remember (a formula, a number); there may
be air in between. The picture on the right has the whole height, almost up to the edge. The writing
stays calm, as large as people like to read it: whatever space is left beyond that goes to the
drawing (STRETCH), not to its letters. What a shape looks like for that is made by `calm` out of
what board.prepare_shape has measured.

Details (`mehr`, the small field at the end of zeichne and erklaere) are only added if the board is
large and they are easy to read on it.

Everything is computed in points of Full HD (board_placement.FULL_HD_HEIGHT). If the user drags a
corner, this has to happen for every image: that is why `factor_of`, `measure`, `best_plan` and
`arrange` exist a second time in web/tafel.js, the same line by line; tests/test_einteilung.py
compares the two. Everything else exists only here.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Any

import numpy as np

from ..graphics.formula import EM
from ..graphics.formula import size_of as formelmass
from .board import BOARD_FORMS, HYPHEN, _node_size, joined_lines, net, wrap

MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 28.0, 26.0, 26.0  # from the edge of the board to the content
GAP_X, GAP_Y, TITLE_GAP = 34.0, 24.0, 12.0
TITLE_SIZE = 23.0  # the size of the title at factor 1
FULL_HEIGHT = 893.0  # the height of a board over the whole screen (board_placement.FULL_HD_HEIGHT)
SMALLEST = 12.0  # no writing gets smaller than this
# the size of text beside a picture on a board of this area; on a larger one it grows more slowly
# than the board
CALM, CALM_AREA = 1.05, 274_400.0
MAX_AT_FIRST = 1.4  # on a new board the writing gets at most this much larger than wanted
MIN_SCALE, MAX_SCALE, HALVINGS = 0.2, 4.6, 15
DETAILS_FROM = 480_000.0  # from this area on a board is large enough for details
PICTURES, HALF_PICTURES = (
    frozenset({"graph", "modell", "netz", "skizze"}),
    frozenset({"balken", "anteile", "zeitstrahl", "matrixprodukt", "tabelle"}),
)
# the smallest text of a shape, as a share of its font size (measured on the stage)
# otherwise 0.88: running text must not get as small as a number on an axis
SMALL_TEXT = {
    "graph": 0.7,
    "netz": 0.8,
    "feld": 0.66,
    "skizze": 0.72,
    "code": 0.8,
    "formel": 0.75,
    "tabelle": 0.86,
    "matrixprodukt": 0.66,
}
# font size of each shape at factor 1 (board.prepare_shape wants it larger, for boards on which
# every shape stands on its own)
CALM_SIZE = {
    "kasten": 17.0,
    "liste": 17.0,
    "tabelle": 16.5,
    "netz": 17.0,
    "balken": 17.0,
    "anteile": 17.0,
    "zeitstrahl": 16.5,
    "feld": 18.0,
    "skizze": 17.0,
    "modell": 18.0,
    "code": 15.5,
    "matrix": 24.0,
    "matrixprodukt": 26.0,
    "abbildung": 18.0,
}
# What stretches into more space without its writing growing: at most this many times as wide, as
# high, and the box never narrower and never wider than this many times its height
STRETCH = {
    "graph": (9.0, 9.0, 0.78, 3.2),
    "netz": (2.6, 2.6, 0.0, 99.0),
    "skizze": (4.0, 4.0, 0.0, 99.0),
    "modell": (4.0, 4.0, 0.0, 99.0),
    "balken": (2.4, 1.5, 0.0, 99.0),
    "anteile": (1.8, 1.8, 0.62, 99.0),
    "zeitstrahl": (3.0, 2.6, 0.0, 99.0),
    "tabelle": (1.6, 1.8, 0.0, 99.0),
}
# the height of a shape's heading if the board itself has no title, in font sizes: then it stands
# there like one
MAIN_TITLE = 2.5
# on a board that arranges itself a 3D model asks for this share of what it would like
MODEL_SHARE = 0.8
# in this order they stand below each other: the sentence, whatever else is text, what to remember,
# the picture
SENTENCE, TEXT, TAKEAWAY, SHOWS = 0, 1, 2, 3
LOPSIDED = 0.04
# another plan has to be this much better before anything is rearranged: otherwise it would jump
# back and forth at the limit
STAY = 1.06


def _smallest_text(shape: dict) -> float:
    # modell.js never writes its names smaller than SMALLEST: what counts here is that the picture
    # can still be made out
    if shape["form"] == "modell":
        return SMALLEST / CALM_SIZE["modell"] / 0.62 * MODEL_SHARE
    return SMALL_TEXT.get(shape["form"], 0.88)


# -- Calm: the same shape without a box and in calm writing ---------------------------------------
# a whole word (Prozent, Franken) stands small beside it
_UNIT = (
    r"(?:%|‰|°[CF]?|€|\$|×|x|-?mal|(?:km|m|cm|mm|kWh|Wh|kW|MW|GW|W|V|A|kg|g|t|l|dl|ml|s|ms|h|"
    r"min|Hz|kHz|MHz|GHz|N|J|kJ|Pa|bar|K|KB|MB|GB|TB)(?:/(?:h|s|m|s²|m²|m³|kWh))?[²³]?|m/s²|"
    r"CHF)"
)
KEY_NUMBER = re.compile(
    rf"^(?P<zahl>(?:(?:CHF|Fr\.|€|\$|£)\s?)?[≈~<>±+−-]?\s?\d(?:[\d.,’']*\d)?(?:\s?{_UNIT}(?![\w/])"
    rf")?)(?:\s*[:,]?\s+(?P<dazu>[^=→⇒]{{2,60}}))?$"
)


def _sentence(text: str, limit: int, font_size: float) -> dict:
    lines = wrap(text, limit, 8)
    return {
        "zeilen": lines,
        "mass": (
            max(map(len, lines)) * EM + 0.5,
            len(lines) * (1.48 if font_size < TITLE_SIZE else 1.26),
            font_size,
        ),
    }


def _key_number(match: re.Match, limit: int) -> dict:
    """A number to remember: three times as large as the text, and what it means small beside it."""
    number, explanation = match["zahl"].strip(), wrap((match["dazu"] or "").strip(), limit, 5)
    return {
        "zeilen": [number, *explanation],
        "mass": (
            len(number) * 1.7
            + 0.4
            + (max(map(len, explanation)) * EM * 0.9 + 0.8 if explanation else 0),
            max(3.2, len(explanation) * 1.2 + 0.4),
            CALM_SIZE["kasten"],
        ),
    }


def calm(shape: dict) -> dict:
    """The same shape as it looks on a board that arranges itself: a key sentence is a sentence and
    not a box, a number in it is written large, and no writing pushes itself forward.
    """
    if (
        "ruhig" in shape
        or "mass" not in shape
        or shape["form"] not in BOARD_FORMS
        or shape["form"] == "kasten"
        and not shape.get("zeilen")
        and not shape.get("symbol")
    ):
        return shape
    width, height, font_size = shape["mass"]
    # a short formula is written large, a long one should fit into its column
    new_size = (
        min(max(font_size * 9.5 / width, 23.0), font_size)
        if shape["form"] == "formel"
        else CALM_SIZE.get(shape["form"], font_size)
    )
    ready = {
        **shape,
        "mass": (width, height, new_size),
        "ruhig": round(new_size / font_size, 4),
        **({"dehnt": True} if shape["form"] in STRETCH else {}),
    }
    if shape["form"] == "kasten" and not shape["text"].endswith(";"):
        text = (shape["symbol"] + " " if shape["symbol"] else "") + shape["text"]
        match = KEY_NUMBER.match(shape["text"]) if not shape["symbol"] else None
        ready |= (
            {"schlicht": "zahl", **_key_number(match, 26)}
            if match
            else {"schlicht": "satz", **_sentence(text, 32, new_size)}
        )
        ready["symbol"] = ""
    elif shape["form"] == "graph":
        ready["mass"] = (15.5, 12.0, new_size)
    # like the graph it fills what is left: the text beside it keeps its size, even on a small board
    elif shape["form"] == "modell":
        title = shape.get("titel", 0.0)
        ready["mass"] = (width * MODEL_SHARE, (height - title) * MODEL_SHARE + title, new_size)
    return ready


def named(shapes: list[dict], title: str) -> list[dict]:
    """If a 3D model is the only picture below the title of the board, its name is not written there
    as well: the name is only for finding it again, and the picture gets the space.
    """
    is_only, found = (
        bool(title) and sum(shape["form"] in PICTURES | HALF_PICTURES for shape in shapes) == 1,
        [],
    )
    for shape in shapes:
        if (
            shape["form"] == "modell"
            and "mass" in shape
            and is_only != bool(shape.get("stumm"))
            and (shape.get("titel") or shape.get("stumm"))
            and not shape.get("haupt")
        ):
            shape, change = original_shape(shape), -shape["titel"] if is_only else shape["stumm"]
            width, height, font_size = shape["mass"]
            shape = {
                **shape,
                "titel": shape["titel"] + change,
                "stumm": max(-change, 0.0),
                "mass": (width, height + change, font_size),
            }
        found.append(shape)
    return found


def with_main_title(shape: dict) -> dict:
    """Its heading as large as the title of a board."""
    if (
        "ur" in shape
        or shape.get("haupt")
        or not shape.get("ruhig")
        or not shape.get("text")
        or not (shape.get("titel") or shape["form"] == "graph")
    ):
        return shape
    width, height, font_size = shape["mass"]
    if shape["form"] == "graph":
        return {**shape, "haupt": True, "mass": (width, height + 0.6, font_size)}
    lines, title_height = _title_lines({**shape, "haupt": True}, width)
    return {
        **shape,
        "haupt": True,
        "titel": title_height,
        "titelzeilen": lines,
        "mass": (
            max(width, max(map(len, lines)) * EM * 1.45),
            height - shape["titel"] + title_height,
            font_size,
        ),
    }


# -- Versions: the same shape for narrow, wide and high -------------------------------------------
def _unwrapped(lines: list[str]) -> str:
    """Wrapped lines as one text again; "Space-" and "Shuttle" belong together without a gap, "Vor-"
    and "und" do not.
    """
    return re.sub(
        r"(?<=\w-)\n(?=[A-ZÄÖÜ\d])", "", "\n".join(lines).replace(HYPHEN + "\n", "")
    ).replace("\n", " ")


def _title_lines(shape: dict, width: float) -> tuple[list[str], float]:
    """The heading of a shape, wrapped to this width (font sizes), and how high that makes it."""
    if not shape.get("titel"):
        return [], 0
    if shape.get("haupt"):
        lines = wrap(shape["text"], max(int(width / EM / 1.45), 16), 6)
        return lines, MAIN_TITLE + 1.55 * (len(lines) - 1)
    lines = wrap(shape["text"], max(int(width / EM / 1.08), 8), 5)
    return lines, 1.7 + 1.3 * (len(lines) - 1)


def _with_title(shape: dict, changes: dict, width: float, height: float, font_size: float) -> dict:
    lines, title_height = _title_lines(shape, width)
    return {
        **changes,
        **({"titel": title_height, "titelzeilen": lines} if lines else {}),
        "mass": (width, height + title_height, font_size),
    }


def _list(shape: dict) -> list[dict]:
    found: list[dict] = []
    texts, font_size = [_unwrapped(lines) for lines in shape["eintraege"]], shape["mass"][2]
    for limit in (60, 32, 24, 17):
        wrapped = [wrap(text, limit, 8) for text in texts]
        if wrapped == shape["eintraege"] or found and wrapped == found[-1]["eintraege"]:
            continue
        found.append(
            _with_title(
                shape,
                {"eintraege": wrapped},
                max(len(line) for entry in wrapped for line in entry) * EM + 2.2,
                sum(len(entry) * 1.3 + 0.55 for entry in wrapped),
                font_size,
            )
        )
    return found


def _box(shape: dict) -> list[dict]:
    text = _unwrapped(shape["zeilen"])
    found: list[dict] = []
    if shape.get("schlicht") == "zahl" and (match := KEY_NUMBER.match(shape["text"])):
        version = _key_number(match, 16)
        return [version] if version["zeilen"] != shape["zeilen"] else []
    if shape.get("schlicht"):
        for limit in (64, 46, 26, 20):
            version = _sentence(text, limit, shape["mass"][2])
            if version["zeilen"] != shape["zeilen"] and not (
                found and version["zeilen"] == found[-1]["zeilen"]
            ):
                found.append(version)
        return found
    for limit in (58, 24, 15) if text and not text.endswith(";") else ():
        wrapped = wrap(text, limit, 8)
        if wrapped != shape["zeilen"] and not (found and wrapped == found[-1]["zeilen"]):
            width, height = _node_size({"zeilen": wrapped, "symbol": shape["symbol"]})
            found.append(
                {
                    "zeilen": wrapped,
                    "mass": (max(width + 0.6, 6), max(height, 2.6), shape["mass"][2]),
                }
            )
    return found


def _formula(shape: dict) -> list[dict]:
    """A long calculation a = b = c in lines, each with its equals sign."""
    if shape["mass"][0] < 11 or any(
        isinstance(node, list) and node[0] == "gitter" and not node[1].strip()
        for node in shape["baum"]
    ):
        return []
    pieces: list[list] = [[]]
    depth = 0
    for node in shape["baum"]:
        if not isinstance(node, str):
            pieces[-1].append(node)
            continue
        begin = 0
        for i, character in enumerate(node):
            depth += (character in "([{") - (character in ")]}")
            if character in "=≈⇒≤≥→" and depth <= 0 and (pieces[-1] or node[begin:i].strip()):
                if piece_text := node[begin:i].strip():
                    pieces[-1].append(piece_text + " " if len(pieces) > 1 else piece_text)
                pieces.append([])
                begin = i
        if rest := node[begin:].strip():
            pieces[-1].append(rest + (" " if rest[-1] in "=≈⇒≤≥→+-−·" else ""))
    pieces = [piece for piece in pieces if piece]
    if len(pieces) < 3:
        return []
    tree = [
        ["gitter", "", "", "rl", [[pieces[0], pieces[1]], *([[], piece] for piece in pieces[2:])]]
    ]
    width, above, below = formelmass(tree)
    return [{"baum": tree, "mass": (max(width, 1.0), above + below + 0.35, shape["mass"][2])}]


def _table(shape: dict) -> list[dict]:
    cells = [[_unwrapped(lines) for lines in row] for row in shape["zeilen"]]
    font_size = shape["mass"][2]
    found: list[dict] = []
    column_count = len(cells[0])
    longest_words = [
        min(max((len(word) for row in cells for word in row[column].split()), default=1), 24)
        for column in range(column_count)
    ]
    for limit in (60, 16, 11):
        # no cell breaks in the middle of a word
        wrapped = [
            [wrap(cell, max(limit, longest_words[column]), 6) for column, cell in enumerate(row)]
            for row in cells
        ]
        if wrapped == shape["zeilen"] or found and wrapped == found[-1]["zeilen"]:
            continue
        widths = [
            max([len(line) for row in wrapped for line in row[column]] + [2]) * EM + 1.3
            for column in range(column_count)
        ]
        heights = [max(len(cell) for cell in row + [[""]]) * 1.25 + 0.65 for row in wrapped]
        # nobody likes to read every cell in three lines
        line_counts = [len(cell) for row in wrapped for cell in row]
        tightness = 1 - (
            0.3 * sum(lines > 2 for lines in line_counts)
            + 0.08 * sum(lines == 2 for lines in line_counts)
        ) / len(line_counts)
        found.append(
            _with_title(
                shape,
                {
                    "zeilen": wrapped,
                    "spalten": widths,
                    "hoehen": heights,
                    "knapp": round(tightness, 3),
                },
                sum(widths),
                sum(heights),
                font_size,
            )
        )
    # as narrow as a note: every row becomes a small block, the headers on the left, the values on
    # the right
    if column_count >= 3:
        header = [wrap(cell, 12, 2) for cell in cells[0]]
        rows = [[wrap(cell, 18, 5) for cell in row] for row in cells[1:]]
        left = max(len(line) for lines in header[1:] for line in lines + [""]) * EM * 0.86 + 1.1
        right = max(len(line) for row in rows for lines in row for line in lines + [""]) * EM + 0.4
        block_heights = [
            [
                1.25 * max(len(row[0]), 1) + 0.5,
                *(
                    max(len(header[column]) * 1.1, len(row[column]) * 1.22, 1.22) + 0.12
                    for column in range(1, column_count)
                ),
            ]
            for row in rows
        ]
        found.append(
            _with_title(
                shape,
                {"block": {"kopf": header, "werte": rows, "links": left, "hoehen": block_heights}},
                left + right + 0.5,
                sum(sum(row) + 0.75 for row in block_heights),
                font_size,
            )
        )
    return found


def _bars(shape: dict) -> list[dict]:
    values, font_size, has_negative = (
        shape["werte"],
        shape["mass"][2],
        any(entry["wert"] < 0 for entry in shape["werte"]),
    )
    height = len(values) * 2.1 + 0.3
    found = [
        _with_title(
            shape,
            {},
            shape["namen"] + 24 + shape["zahl"] * (2 if has_negative else 1),
            height,
            font_size,
        )
    ]
    # the names above the bars
    found.append(
        _with_title(
            shape,
            {"oben": True},
            max(shape["namen"] + 0.8, 8.0 + shape["zahl"] * (2 if has_negative else 1)),
            len(values) * 3.05 + 0.2,
            font_size,
        )
    )
    return found


def _shares(shape: dict) -> list[dict]:
    return [
        _with_title(
            shape,
            {"unten": True},
            max(shape["namen"] + 6.2, 10.0),
            10.2 + len(shape["werte"]) * 1.75,
            shape["mass"][2],
        )
    ]


def _timeline(shape: dict) -> list[dict]:
    values, font_size, found = shape["werte"], shape["mass"][2], []
    if shape["wechsel"]:  # on a wide board everything below the line
        found.append(
            _with_title(
                shape,
                {"wechsel": False},
                shape["feld"] * len(values),
                shape["tief"] * 1.25
                + 3.4
                + (1.7 if any(entry["symbol"] for entry in values) else 0),
                font_size,
            )
        )
    if len(values) >= 6:  # upright in two columns: the line goes on at the top
        entries = [
            {**entry, "zeilen": wrap(_unwrapped(entry["zeilen"]), 30, 6)} for entry in values
        ]
        half, height_of = (
            (len(entries) + 1) // 2,
            lambda column: sum(1.35 + 1.22 * len(entry["zeilen"]) + 0.7 for entry in column),
        )
        column_width = (
            max(
                max(
                    [len(line) for line in entry["zeilen"]]
                    + [len(entry["name"]) + (3 if entry["symbol"] else 0)]
                )
                for entry in entries
            )
            * EM
            + 2.4
        )
        found.append(
            _with_title(
                shape,
                {"werte": entries, "wechsel": False, "hoch": True, "spalten": 2},
                2 * column_width + 2.0,
                max(height_of(entries[:half]), height_of(entries[half:])),
                font_size,
            )
        )
    for limit in (30, 18):  # upright: the line runs downwards, the text stands to the right of it
        entries = [
            {**entry, "zeilen": wrap(_unwrapped(entry["zeilen"]), limit, 6)} for entry in values
        ]
        width = (
            max(
                max(
                    [len(line) for line in entry["zeilen"]]
                    + [len(entry["name"]) + (3 if entry["symbol"] else 0)]
                )
                for entry in entries
            )
            * EM
            + 2.4
        )
        found.append(
            _with_title(
                shape,
                {"werte": entries, "wechsel": False, "hoch": True},
                width,
                sum(1.35 + 1.22 * len(entry["zeilen"]) + 0.7 for entry in entries),
                font_size,
            )
        )
    return found


def _net(shape: dict) -> list[dict]:
    if shape.get("faeden") or len(shape["kaesten"]) < 2 or not shape["wege"]:
        return []
    nodes = [
        {key: value for key, value in node.items() if key not in ("l", "o", "b", "h")}
        for node in shape["kaesten"]
    ]
    edges = [
        {"von": path["von"], "nach": path["nach"], "text": path["text"]} for path in shape["wege"]
    ]
    found: list[dict] = []
    is_chain = len({(edge["von"], edge["nach"]) for edge in edges}) <= len(nodes) and all(
        sum(edge[end] == i for edge in edges) <= 1
        for end in ("von", "nach")
        for i in range(len(nodes))
    )
    for kind in (
        "hoch",
        "quer",
        *(
            ("eng2", "eng3" if len(edges) < len(nodes) else "eng1")
            if is_chain and len(nodes) >= 4
            else ()
        ),
    ):
        drawing = net(nodes, edges, kind)
        if kind[:3] == "eng":
            # the straight way is easier to read: only where there is no room for it
            drawing["knapp"] = 0.78
        if abs(drawing["b"] - shape["b"]) + abs(drawing["h"] - shape["h"]) > 0.6 and not any(
            abs(drawing["b"] - earlier["b"]) + abs(drawing["h"] - earlier["h"]) < 0.6
            for earlier in found
        ):
            found.append(_with_title(shape, drawing, drawing["b"], drawing["h"], shape["mass"][2]))
    return found


def _cells(shape: dict) -> list[dict]:
    found, count = [], len(shape["zellen"])
    below = 3.3 if shape["zeiger"] else 1.1
    for row_count in (2, 3, 4):
        per_row = math.ceil(count / row_count)
        if (
            count >= 6
            and per_row >= 3
            and (row_count == 2 or per_row < math.ceil(count / (row_count - 1)))
        ):
            found.append(
                _with_title(
                    shape,
                    {"je": per_row},
                    shape["zellb"] * per_row,
                    row_count * (2.1 + below) + (row_count - 1) * 0.3,
                    shape["mass"][2],
                )
            )
    return found


def _code(shape: dict) -> list[dict]:
    """Long lines go on indented; `nummern` still counts the lines as they are in the editor."""
    found: list[dict] = []
    for limit in (46, 34):
        lines, numbers = [], []
        for number, line in enumerate(shape["zeilen"], 1):
            indent, rest = len(line) - len(line.lstrip()), line
            while len(rest) > limit:
                cut = max(
                    (
                        match.end()
                        for match in re.finditer(r"[ ,;(\[{.]", rest[:limit])
                        if match.end() > indent + 8
                    ),
                    default=limit,
                )
                lines.append(rest[:cut].rstrip())
                numbers.append(number)
                rest = " " * min(indent + 4, limit // 2) + rest[cut:].lstrip()
                number = 0
            lines.append(rest)
            numbers.append(number)
        if lines != shape["zeilen"] and not (found and lines == found[-1]["zeilen"]):
            found.append(
                {
                    "zeilen": lines,
                    "nummern": numbers,
                    "mass": (
                        max(map(len, lines)) * 0.56 + 3.2,
                        len(lines) * 1.45 + 1.1,
                        shape["mass"][2],
                    ),
                }
            )
    return found


def _graph(shape: dict) -> list[dict]:
    """Where there is little space, the curve lies flat.

    If there is a single one that only rises or only falls, on a very narrow board it becomes a
    ruler: the points lie on one line, as far apart as their values.
    """
    found, marks = (
        [{"mass": (14.0, 6.6, shape["mass"][2]), "knapp": 0.8}],
        sorted(shape["marken"], key=lambda mark: mark["y"]),
    )
    if (
        len(shape["kurven"]) == 1
        and shape["kurven"][0]["linie"]
        and len(shape["kurven"][0]["stuecke"]) == 1
        and len(marks) >= 2
        and all(mark["text"] for mark in marks)
    ):
        ys = [point[1] for point in shape["kurven"][0]["stuecke"][0]]
        span = max(max(ys), marks[-1]["y"]) - min(min(ys), marks[0]["y"], 0)
        if (
            (
                all(one <= other for one, other in zip(ys, ys[1:], strict=False))
                or all(one >= other for one, other in zip(ys, ys[1:], strict=False))
            )
            and span > 0
            and all(
                (other["y"] - one["y"]) / span * 13
                > (len(one["text"]) + len(other["text"])) * 0.21 + 0.5
                for one, other in zip(marks, marks[1:], strict=False)
            )
        ):
            found.append(
                {
                    "mass": (14.0, 4.6 + (1.6 if shape["text"] else 0), shape["mass"][2]),
                    "lineal": True,
                    "knapp": 0.7,
                }
            )
    return found


OTHER_VERSIONS = {
    "liste": _list,
    "kasten": _box,
    "formel": _formula,
    "tabelle": _table,
    "balken": _bars,
    "anteile": _shares,
    "zeitstrahl": _timeline,
    "netz": _net,
    "feld": _cells,
    "code": _code,
    "graph": _graph,
}


# -- Details --------------------------------------------------------------------------------------
# their places lie below each other: details stand to the right of them, each at its height
NOTES_BESIDE = frozenset({"liste", "tabelle", "balken", "anteile", "code", "matrix"})
NOTE_SIZE = 14.5  # their size at factor 1, the same on every shape
# stands in the middle of its place; everything else begins on the left, where the title begins too
CENTRED = PICTURES - {"graph"} | {"matrixprodukt"}


def _with_notes(shape: dict, version: dict, scale: float) -> dict:
    """The same version with its details: to the right, each at the height of its place, or below.

    mal: this shape gets this much larger than the text; details have the same size everywhere.
    """
    width, height, font_size = version["mass"]
    note_scale = NOTE_SIZE / font_size / scale
    is_beside = (
        shape["form"] in NOTES_BESIDE
        and any(note["an"] for note in shape["mehr"])
        and not version.get("block")
    )
    if is_beside:
        notes = [{"an": note["an"], "zeilen": wrap(note["text"], 26, 5)} for note in shape["mehr"]]
        notes_width = (
            max(len(line) for note in notes for line in note["zeilen"]) * EM * note_scale + 1.9
        )
        notes_height = sum(len(note["zeilen"]) * 1.24 * note_scale + 0.5 for note in notes)
        return {
            **version,
            "notizen": {
                "wo": "neben",
                "s": round(note_scale, 4),
                "n": notes,
                "b": width,
                "h": height,
                "platz": notes_width,
            },
            "mass": (width + notes_width, max(height, notes_height), font_size),
        }
    columns = (
        1
        if len(shape["mehr"]) == 1 or width < 15
        else 2
        if width < 27 or len(shape["mehr"]) == 2
        else 3
        if width < 40 or len(shape["mehr"]) == 3
        else 4
    )
    column_width = max(width / columns, 9.0)
    notes = []
    for note in shape["mehr"]:  # what it is about stands above it
        limit = max(int((column_width - 1.2) / EM / note_scale), 12)
        name = wrap(_place_name(shape, note["an"]), limit, 2)
        notes.append(
            {"an": note["an"], "kopf": len(name), "zeilen": [*name, *wrap(note["text"], limit, 5)]}
        )
    rows = [notes[i : i + columns] for i in range(0, len(notes), columns)]
    notes_height = (
        sum(max(len(note["zeilen"]) for note in row) * 1.24 * note_scale + 0.6 for row in rows)
        + 0.7
    )
    return {
        **version,
        "notizen": {
            "wo": "unter",
            "s": round(note_scale, 4),
            "n": notes,
            "spalten": columns,
            "b": width,
            "h": height,
            "platz": notes_height,
        },
        "mass": (max(width, column_width * columns), height + notes_height, font_size),
    }


def _place_name(shape: dict, place: str) -> str:
    numbers = [int(digits) for digits in re.findall(r"\d+", place)][:1]
    if shape["form"] == "netz":
        return next(
            (joined_lines(node["zeilen"]) for node in shape["kaesten"] if node["id"] == place), ""
        )
    if shape["form"] == "modell":
        return place if not re.fullmatch(r"z\d+", place) else shape["teile"][numbers[0] - 1]["text"]
    if shape["form"] == "graph" and place[:1] == "m":
        return str(shape["marken"][numbers[0] - 1]["text"])
    if shape["form"] in ("zeitstrahl", "balken", "anteile") and numbers:
        return str(shape["werte"][numbers[0] - 1]["name"])
    if shape["form"] == "feld" and numbers:
        return str(shape["zellen"][numbers[0] - 1])
    if shape["form"] == "tabelle" and numbers:
        return joined_lines(shape["zeilen"][numbers[0] - 1][0])
    return ""


def add_details(details: Any, shapes: list[dict]) -> None:
    """Attaches what Claude added at the end: to the shape it named, otherwise to the one that has
    such a place, otherwise to the last one.
    """
    from .board import clean, which_place

    content = [shape for shape in shapes if shape["form"] in BOARD_FORMS]
    for detail in (details or [])[:6]:
        text, place, wanted = (
            clean(detail.get("text", ""), 110),
            str(detail.get("an") or ""),
            str(detail.get("zu") or "").lower(),
        )
        if not text or not content:
            continue
        meant = [
            shape
            for shape in content
            if wanted
            and wanted
            in (
                str(shape.get("name", "")).lower(),
                shape["form"],
                str(shape.get("text", "")).lower(),
            )
        ]
        target = (
            meant[0]
            if meant
            else next(
                (shape for shape in reversed(content) if place and which_place(shape, place)),
                content[-1],
            )
        )
        existing = target.setdefault("mehr", [])
        if len(existing) < 4 and all(other["text"] != text for other in existing):
            existing.append({"an": which_place(target, place), "text": text})


# -- Parts and plans ------------------------------------------------------------------------------
def original_shape(shape: dict) -> dict:
    """The shape as board.prepare_shape measured it, without version and place."""
    if "ur" not in shape:
        return shape
    shape = {key: value for key, value in shape.items() if key not in ("ur", "fassung")} | shape[
        "ur"
    ]
    return {key: value for key, value in shape.items() if value is not None}


def versions_of(shape: dict, with_details: bool = False, scale: float = 1.0) -> list[dict]:
    """What changes with each version, the ordinary one first.

    with_details: after them the same ones with details (scale: see _with_notes).
    """
    shape = original_shape(calm(shape))
    every = [{"mass": shape["mass"]}]
    if not shape.get("fest") and (other_versions := OTHER_VERSIONS.get(shape["form"])):
        every += other_versions(shape)
    return every + (
        [{**_with_notes(shape, version, scale), "_": 1} for version in every]
        if with_details and shape.get("mehr")
        else []
    )


def in_version(shape: dict, number: int, changes: dict) -> dict:
    """The shape in this version; `ur` knows what it was like before."""
    shape = original_shape(shape)
    return (
        shape
        if not number
        else {**shape, **changes, "ur": {key: shape.get(key) for key in changes}, "fassung": number}
    )


def factor_of(kind: int, scale: float, caps: Sequence[float]) -> float:
    """How large a part gets if the largest one is written with factor `scale`.

    kind: 0 title (always a little larger than the text), 1 text beside a picture, 2 picture or what
    stands alone, 3 graph.
    """
    return (
        min(max(1.1 * min(scale, caps[1]), 0.8), caps[0]) if kind == 0 else min(scale, caps[kind])
    )


def caps_for(
    width: float, height: float, is_mixed: bool, first_area: float
) -> tuple[float, float, float, float]:
    """How large title, text, picture and the writing on a graph get at most on this board.

    first_area: its area when it came into being; if the board grows, so do these. If there is a
    picture, the text stays calm: the picture needs the space.
    """
    text_cap = (
        CALM
        * (min(width * height, first_area) / CALM_AREA) ** 0.175
        * max(width * height / first_area, 1.0) ** 0.25
    )
    highest = min(
        MAX_AT_FIRST * (width * height / first_area) ** 0.45,
        1.2 + 2.2 * min(height / FULL_HEIGHT, 1.0),
        max(1.3, 1.22 * text_cap),
    )
    text_cap = min(text_cap, highest)
    return (
        1.7,
        text_cap if is_mixed else min(1.2 * text_cap, highest),
        min(1.2 * text_cap, highest) if is_mixed else highest,
        text_cap if is_mixed else min(1.15 * text_cap, highest),
    )


def measure(
    plan: Sequence, parts: Sequence[dict], scale: float, caps: Sequence[float]
) -> tuple[float, float]:
    """How much width and height this plan needs without the margin if the largest part is written
    with factor `scale`.
    """
    header, is_across, groups, versions = plan[0], plan[1], plan[2], plan[3]
    air = min(max(scale, 0.6), 1.3)
    gap_x, gap_y, width, height = GAP_X * air, GAP_Y * air, 0.0, 0.0
    title_width = title_height = 0.0
    if header:
        factor = factor_of(0, scale, caps)
        title_width, title_height = (
            parts[0]["f"][versions[0]][0] * factor,
            parts[0]["f"][versions[0]][1] * factor,
        )
    for n, group in enumerate(groups):
        group_width = group_height = 0.0
        for i in group:
            factor = factor_of(parts[i]["c"], scale, caps)
            part_width, part_height = (
                parts[i]["f"][versions[i]][0] * factor,
                parts[i]["f"][versions[i]][1] * factor,
            )
            group_width, group_height = (
                (max(group_width, part_width), group_height + part_height)
                if is_across
                else (group_width + part_width, max(group_height, part_height))
            )
        if is_across:
            group_height += gap_y * (len(group) - 1)
            if header == 2 and n == 0:
                group_width, group_height = (
                    max(group_width, title_width),
                    group_height + title_height + TITLE_GAP,
                )
            width, height = width + group_width, max(height, group_height)
        else:
            width, height = (
                max(width, group_width + gap_x * (len(group) - 1)),
                height + group_height,
            )
    if is_across:
        width += gap_x * (len(groups) - 1)
    else:
        height += gap_y * (len(groups) - 1)
    return (
        (max(width, title_width), height + title_height + TITLE_GAP)
        if header == 1
        else (width, height)
    )


def scale_for(
    plan: Sequence, parts: Sequence[dict], width: float, height: float, caps: Sequence[float]
) -> float:
    """The largest factor with which this plan fits into a box of width by height."""
    inner_width, low, high = (
        width - 2 * MARGIN_X,
        MIN_SCALE,
        min(MAX_SCALE, max(caps[part["c"]] for part in parts[1:])),
    )
    height -= MARGIN_TOP + MARGIN_BOTTOM
    needed_width, needed_height = measure(plan, parts, high, caps)
    if needed_width <= inner_width and needed_height <= height:
        return high
    for _ in range(HALVINGS):
        middle = (low + high) / 2
        needed_width, needed_height = measure(plan, parts, middle, caps)
        if needed_width <= inner_width and needed_height <= height:
            low = middle
        else:
            high = middle
    return low


def legibility(plan: Sequence, parts: Sequence[dict], scale: float, caps: Sequence[float]) -> float:
    """From 1 on all writing in it is large enough."""
    versions = plan[3]
    return float(
        min(
            factor_of(parts[i]["c"], scale, caps) / parts[i]["f"][versions[i]][2]
            for group in plan[2]
            for i in group
        )
    )


def best_plan(
    plans: Sequence[Sequence],
    parts: Sequence[dict],
    width: float,
    height: float,
    caps: Sequence[float],
    current: int = -1,
) -> tuple[int, float]:
    """(plan, factor) for a box of width by height.

    With details only if the board is large and nothing suffers from it. current: this one is in
    force and only gives way to one that is clearly better.
    """
    choice, best_score, best_scale = -1, -1.0, 0.0
    for with_details in (1, 0):
        if with_details and width * height < DETAILS_FROM * (
            0.92 if current >= 0 and plans[current][5] else 1.0
        ):
            continue
        for i, plan in enumerate(plans):
            if plan[5] != with_details:
                continue
            # only with this would it beat the best one so far: usually one look shows that it
            # cannot
            needed = best_score / plan[4] / (STAY if i == current else 1.0)
            if choice >= 0 and (
                needed >= MAX_SCALE
                or (measured := measure(plan, parts, needed, caps))[0] > width - 2 * MARGIN_X
                or measured[1] > height - MARGIN_TOP - MARGIN_BOTTOM
            ):
                continue
            scale = scale_for(plan, parts, width, height, caps)
            readable = legibility(plan, parts, scale, caps)
            if with_details and (readable < 1 or scale < 1.0):
                continue
            needed_width, needed_height = measure(plan, parts, scale, caps)
            # how much everything crowds to one side
            imbalance = min(
                abs(
                    math.log(
                        max(needed_width, 1.0)
                        * (height - MARGIN_TOP - MARGIN_BOTTOM)
                        / max(needed_height, 1.0)
                        / (width - 2 * MARGIN_X)
                    )
                ),
                1.5,
            )
            score = (
                scale
                * plan[4]
                * (1 - LOPSIDED * imbalance)
                * (readable * readable if readable < 1 else 1.0)
                * (STAY if i == current else 1.0)
            )
            if score > best_score + 1e-9:
                choice, best_score, best_scale = i, score, scale
        if choice >= 0:
            break
    return choice, best_scale


def _stretch(
    part: dict, width: float, height: float, part_width: float, part_height: float
) -> tuple[float, float]:
    """How much of a box of width by height a part takes whose own size is part_width by
    part_height.
    """
    if not part["d"]:
        return part_width, part_height
    max_x, max_y, narrowest, widest = part["d"]
    width, height = (
        min(max(width, part_width), max_x * part_width),
        min(max(height, part_height), max_y * part_height),
    )
    if narrowest:
        height = max(min(height, width / narrowest), part_height)
    return max(min(width, widest * height), part_width), height


def _place_column(
    placed: dict,
    group: Sequence[int],
    parts: Sequence[dict],
    versions: Sequence[int],
    scale: float,
    caps: Sequence[float],
    x: float,
    y: float,
    width: float,
    height: float,
    gap_y: float,
    is_centred: bool,
    at_foot: bool,
) -> None:
    """One below the other into a box: what can stretch takes the rest, then the gaps get a little
    larger. at_foot: what to remember stands at the very bottom.
    """
    factors = [factor_of(parts[i]["c"], scale, caps) for i in group]
    widths, heights = (
        [parts[i]["f"][versions[i]][0] * factor for i, factor in zip(group, factors, strict=False)],
        [parts[i]["f"][versions[i]][1] * factor for i, factor in zip(group, factors, strict=False)],
    )
    rest, stretching = (
        height - sum(heights) - gap_y * (len(group) - 1),
        [n for n, i in enumerate(group) if parts[i]["d"]],
    )
    for n in stretching:
        widths[n], heights[n] = _stretch(
            parts[group[n]],
            width,
            heights[n] + max(rest, 0.0) / len(stretching),
            widths[n],
            heights[n],
        )
    rest, first_at_foot = height - sum(heights) - gap_y * (len(group) - 1), len(group)
    while at_foot and first_at_foot and parts[group[first_at_foot - 1]]["r"] == TAKEAWAY:
        first_at_foot -= 1
    gap = (
        gap_y
        if first_at_foot < len(group)
        else gap_y + max(min(rest / max(len(group) - 1, 1), 0.6 * gap_y), 0.0)
    )
    if is_centred or all(parts[i]["m"] for i in group):
        y += max(height - sum(heights) - gap * (len(group) - 1), 0.0) / 2
    for n, i in enumerate(group):
        if n == first_at_foot:
            y += max(rest, 0.0)
        is_left = not (is_centred or parts[i]["m"])
        placed[i] = (
            x if is_left else x + (width - widths[n]) / 2,
            y,
            widths[n],
            heights[n],
            factors[n],
            is_left,
        )
        y += heights[n] + gap


def arrange(
    plan: Sequence,
    parts: Sequence[dict],
    width: float,
    height: float,
    scale: float,
    caps: Sequence[float],
) -> dict[int, tuple]:
    """Every part in its place on a board of width by height: number -> (left, top, width, height,
    factor, aligned to the left?). 0 is the title.
    """
    header, is_across, groups, versions = plan[0], plan[1], plan[2], plan[3]
    air = min(max(scale, 0.6), 1.3)
    gap_x, gap_y, placed, y, inner_width, title_height = (
        GAP_X * air,
        GAP_Y * air,
        {},
        MARGIN_TOP,
        width - 2 * MARGIN_X,
        0.0,
    )
    if header:
        factor = factor_of(0, scale, caps)
        title_height = parts[0]["f"][versions[0]][1] * factor
        placed[0] = (
            MARGIN_X,
            MARGIN_TOP,
            parts[0]["f"][versions[0]][0] * factor,
            title_height,
            factor,
            True,
        )
    if header == 1:
        y += title_height + TITLE_GAP
    room = height - y - MARGIN_BOTTOM
    if is_across and len(groups) > 1:
        widths = [
            max(
                parts[i]["f"][versions[i]][0] * factor_of(parts[i]["c"], scale, caps) for i in group
            )
            for group in groups
        ]
        if header == 2:
            widths[0] = max(widths[0], placed[0][2])
        rest, has_picture, x = (
            inner_width - sum(widths) - gap_x * (len(groups) - 1),
            [any(parts[i]["b"] for i in group) for group in groups],
            MARGIN_X,
        )
        if any(has_picture):  # columns with pictures take what is left
            widths = [
                own + (rest / sum(has_picture) if grows else 0.0)
                for own, grows in zip(widths, has_picture, strict=False)
            ]
        else:
            gap_x += min(max(rest, 0.0) / len(groups), gap_x)
        for n, group in enumerate(groups):
            top = title_height + TITLE_GAP if header == 2 and n == 0 else 0.0
            _place_column(
                placed,
                group,
                parts,
                versions,
                scale,
                caps,
                x,
                y + top,
                widths[n],
                room - top,
                gap_y,
                False,
                n == 0 and any(has_picture) and not has_picture[0],
            )
            x += widths[n] + gap_x
        return placed
    # everything below each other; what stands there all alone and without a heading goes to the
    # middle
    if is_across or all(len(group) == 1 for group in groups):
        group = [i for group_ in groups for i in group_]
        _place_column(
            placed,
            group,
            parts,
            versions,
            scale,
            caps,
            MARGIN_X,
            y,
            inner_width,
            room,
            gap_y,
            not header and not any(parts[i]["k"] for i in group),
            False,
        )
        return placed
    heights, widths = [], []
    for group in groups:
        heights.append(
            max(
                parts[i]["f"][versions[i]][1] * factor_of(parts[i]["c"], scale, caps) for i in group
            )
        )
        widths.append(
            sum(
                parts[i]["f"][versions[i]][0] * factor_of(parts[i]["c"], scale, caps) for i in group
            )
            + gap_x * (len(group) - 1)
        )
    stretches = [any(parts[i]["d"] for i in group) for group in groups]
    rest = room - sum(heights) - gap_y * (len(groups) - 1)
    if any(stretches) and rest > 0:
        heights = [
            own + (min(rest / sum(stretches), 0.8 * own) if grows else 0.0)
            for own, grows in zip(heights, stretches, strict=False)
        ]
        rest = room - sum(heights) - gap_y * (len(groups) - 1)
    gap = gap_y + max(min(rest / max(len(groups) - 1, 1), 0.6 * gap_y), 0.0)
    for n, group in enumerate(groups):
        wide = [bool(parts[i]["d"]) for i in group]
        spare, x = max(inner_width - widths[n], 0.0), MARGIN_X
        distance = (
            gap_x + min(spare / (len(group) + 1), 0.8 * gap_x)
            if len(group) > 1 and not any(wide)
            else gap_x
        )
        for i, is_wide in zip(group, wide, strict=False):
            factor = factor_of(parts[i]["c"], scale, caps)
            part_width, part_height = (
                parts[i]["f"][versions[i]][0] * factor,
                parts[i]["f"][versions[i]][1] * factor,
            )
            if is_wide:
                part_width, part_height = _stretch(
                    parts[i], part_width + spare / sum(wide), heights[n], part_width, part_height
                )
            placed[i] = (
                x,
                y + (heights[n] - part_height) / 2
                if parts[i]["r"] == TAKEAWAY or parts[i]["m"]
                else y,
                part_width,
                part_height,
                factor,
                not parts[i]["m"],
            )
            x += part_width + distance
        y += heights[n] + gap
    return placed


def _partitions(count: int) -> list[list[list[int]]]:
    """Every way to divide 1 to n into groups, in order; with many shapes only the even ones."""
    if count > 6:
        return [
            [
                list(range(begin, min(begin + per_group, count + 1)))
                for begin in range(1, count + 1, per_group)
            ]
            for per_group in range(1, count + 1)
            if per_group <= 4 or per_group == count
        ]
    found = []
    for bits in range(1 << (count - 1)):
        groups = [[1]]
        for i in range(2, count + 1):
            if bits >> (i - 2) & 1:
                groups.append([i])
            else:
                groups[-1].append(i)
        found.append(groups)
    return found


def _best_candidates(candidates: list) -> list:
    """Only what is not worse in both width and height than something that looks at least as good
    (candidate[3]); at most twelve, well spread.
    """
    candidates.sort(key=lambda candidate: (candidate[0], candidate[1]))
    found: list = []
    for candidate in candidates:
        if not any(
            kept[1] <= candidate[1] + 0.5 and kept[3] >= candidate[3] - 0.004 for kept in found
        ):
            found.append(candidate)
    return (
        found if len(found) <= 12 else [found[round(i * (len(found) - 1) / 11)] for i in range(12)]
    )


class Arrangement:
    """All versions and plans for the shapes of one board.

    shapes: measured (board.prepare_shape); title: that of the board.
    """

    def __init__(self, shapes: list[dict], title: str = "", with_details: bool = True) -> None:
        self.title = title
        self.shapes = shapes
        shapes = self.shapes
        # for each part, what changes with each version; 0 is the title
        self.changes: list[list[dict]] = [[]]
        self.parts: list[dict] = [
            {"c": 0, "b": False, "d": None, "m": False, "r": 0, "k": False, "f": []}
        ]
        # one or two nodes without an edge are not a picture yet
        is_picture = [
            shape["form"] in PICTURES
            and (shape["form"] != "netz" or bool(shape["wege"]) or len(shape["kaesten"]) > 3)
            for shape in shapes
        ]
        has_pictures, half_pictures = (
            any(is_picture),
            {shape["form"] for shape in shapes} & HALF_PICTURES,
        )
        self.is_mixed = (
            has_pictures
            and not all(is_picture)
            or bool(half_pictures)
            and not has_pictures
            and any(shape["form"] not in HALF_PICTURES for shape in shapes)
        )
        if title:
            for limit in (90, 34, 26, 20, 15):
                lines = wrap(title, limit, 4)
                if not self.changes[0] or lines != self.changes[0][-1]["titelzeilen"]:
                    self.changes[0].append({"titelzeilen": lines})
                    self.parts[0]["f"].append(
                        [
                            max(map(len, lines)) * 0.53 * TITLE_SIZE + 4,
                            len(lines) * 1.24 * TITLE_SIZE,
                            0.8,
                        ]
                    )
        for shape, shows in zip(shapes, is_picture, strict=False):
            takes_room = shows or shape["form"] in HALF_PICTURES and not has_pictures
            versions = versions_of(
                shape,
                with_details,
                1.1 if takes_room and self.is_mixed and shape["form"] != "graph" else 1.0,
            )
            self.changes.append(versions)
            smallest = SMALLEST / _smallest_text(shape)
            role = (
                TAKEAWAY
                if shape["form"] in ("formel", "matrix") or shape.get("schlicht") == "zahl"
                else SENTENCE
                if shape.get("schlicht")
                else SHOWS
                if takes_room or shape["form"] in HALF_PICTURES and shape["form"] != "tabelle"
                else TEXT
            )
            self.parts.append(
                {
                    "c": 3
                    if shape["form"] == "graph"
                    else 2
                    if takes_room or not self.is_mixed
                    else 1,
                    "b": takes_room,
                    "d": STRETCH.get(shape["form"]),
                    "m": shape["form"] in CENTRED and (shows or shape["form"] != "netz"),
                    "r": role,
                    "k": bool(
                        shape.get("titel")
                        or shape["form"] in ("graph", "tabelle", "liste", "zeitstrahl")
                    ),
                    "f": [
                        [
                            version["mass"][0] * version["mass"][2],
                            version["mass"][1] * version["mass"][2],
                            smallest / version["mass"][2],
                        ]
                        for version in versions
                    ],
                }
            )
        # they stand in this order, whatever order Claude wrote them in
        self.order = sorted(range(1, len(self.parts)), key=lambda i: self.parts[i]["r"])
        # from here on come the versions with details
        self.details_from = [
            0,
            *(sum("_" not in version for version in versions) for versions in self.changes[1:]),
        ]
        self.plans = self._plans(False)
        if with_details and any(shape.get("mehr") for shape in shapes):
            self.plans += self._plans(True)

    @property
    def shapes(self) -> list[dict]:
        return self._shapes

    @shapes.setter
    def shapes(self, shapes: list[dict]) -> None:
        self._shapes = named([calm(shape) for shape in shapes], self.title)
        # a sentence all alone is the title
        if (
            not self.title
            and len(shapes) == 1
            and (shape := self._shapes[0]).get("schlicht") == "satz"
            and "ur" not in shape
            and not shape.get("haupt")
        ):
            self._shapes = [
                {**shape, "haupt": True, **_sentence(_unwrapped(shape["zeilen"]), 26, TITLE_SIZE)}
            ]
        # if the board has no title, a heading takes its place: the one at the top left
        if not self.title and not any(shape.get("haupt") for shape in self._shapes):
            with_heading = [
                i
                for i, shape in enumerate(self._shapes)
                if shape.get("text") and (shape.get("titel") or shape["form"] == "graph")
            ]
            if (
                with_heading := [
                    i
                    for i in with_heading
                    if self._shapes[i]["form"] not in PICTURES | HALF_PICTURES - {"tabelle"}
                ]
                or with_heading
            ):
                self._shapes[with_heading[0]] = with_main_title(self._shapes[with_heading[0]])

    def _plans(self, with_details: bool) -> list[tuple]:
        count, raw = len(self.shapes), []
        choices: list[Any] = [None] + [
            range(self.details_from[i], len(self.changes[i]))
            if with_details and len(self.changes[i]) > self.details_from[i]
            else range(self.details_from[i])
            for i in range(1, count + 1)
        ]
        partitions = [
            ([[self.order[i - 1] for i in group] for group in partition], 1.0)
            for partition in _partitions(count)
        ]
        stacks: dict[tuple, list] = {}

        def stack(group: Sequence[int], is_across: bool) -> list:
            if (known := stacks.get((is_across, *group))) is not None:
                return known
            candidates: list[tuple] = [(0.0, 0.0, {}, 1.0)]
            for i in group:
                combined = []
                for width, height, versions, score in candidates:
                    for choice in choices[i]:
                        part_width, part_height, _ = self.parts[i]["f"][choice]
                        # shorter lines only if the picture gets clearly larger for it
                        usual_width = self.parts[i]["f"][
                            self.details_from[i] if choice >= self.details_from[i] else 0
                        ][0]
                        new_score = (
                            score
                            * self.changes[i][choice].get("knapp", 1.0)
                            * (
                                0.86
                                if self.changes[i][choice].get("block")
                                else 1.0
                                if choice in (0, self.details_from[i])
                                else 0.99 - 0.1 * max(1 - part_width / usual_width, 0)
                            )
                        )
                        combined.append(
                            (
                                max(width, part_width),
                                height + part_height + (GAP_Y if versions else 0),
                                {**versions, i: choice},
                                new_score,
                            )
                            if is_across
                            else (
                                width + part_width + (GAP_X if versions else 0),
                                max(height, part_height),
                                {**versions, i: choice},
                                new_score,
                            )
                        )
                candidates = _best_candidates(combined)
            stacks[is_across, *group] = candidates
            return candidates

        for groups, good in partitions:
            for is_across in (True, False):
                if is_across and (len(groups) == 1 or len(groups) > 4):
                    continue
                candidates: list[tuple] = [(0.0, 0.0, {}, good)]
                for group in groups:
                    candidates = _best_candidates(
                        [
                            (
                                width + group_width + (GAP_X if versions else 0),
                                max(height, group_height),
                                versions | group_versions,
                                score * group_score,
                            )
                            if is_across
                            else (
                                max(width, group_width),
                                height + group_height + (GAP_Y if versions else 0),
                                versions | group_versions,
                                score * group_score,
                            )
                            for width, height, versions, score in candidates
                            for group_width, group_height, group_versions, group_score in stack(
                                tuple(group), is_across
                            )
                        ]
                    )
                # text and picture in the same column or row: then the picture does not have the
                # whole height
                mixed_groups = sum(len({self.parts[i]["b"] for i in group}) > 1 for group in groups)
                if mixed_groups:
                    candidates = [
                        (width, height, versions, score * (0.86 if is_across else 0.95))
                        for width, height, versions, score in candidates
                    ]
                is_beside = (
                    is_across
                    and not any(self.parts[i]["b"] for i in groups[0])
                    and any(self.parts[i]["b"] for i in groups[-1])
                )
                for width, height, versions, score in candidates:
                    if not self.title:
                        raw.append((width, height, 0, is_across, groups, versions, score))
                        continue
                    for title_version, (title_width, title_height, _) in enumerate(
                        self.parts[0]["f"]
                    ):
                        title_lines = self.changes[0][title_version]["titelzeilen"]
                        # a title stands in one or two lines, with every word whole
                        calmness = 0.82 ** (
                            max(len(title_lines) - 2, 0)
                            + sum(line[-1:] in (HYPHEN, "…") for line in title_lines)
                        )
                        if title_version and title_width < 0.5 * width and not is_beside:
                            continue
                        raw.append(
                            (
                                max(width, title_width),
                                height + title_height + TITLE_GAP,
                                1,
                                is_across,
                                groups,
                                {**versions, 0: title_version},
                                score * calmness * (1 - 0.006 * title_version),
                            )
                        )
                        if is_beside:
                            left_width = max(self.parts[i]["f"][versions[i]][0] for i in groups[0])
                            left_height = (
                                sum(self.parts[i]["f"][versions[i]][1] + GAP_Y for i in groups[0])
                                - GAP_Y
                                + title_height
                                + TITLE_GAP
                            )
                            if title_width <= max(1.35 * left_width, 280):
                                raw.append(
                                    (
                                        width - left_width + max(left_width, title_width),
                                        max(height, left_height),
                                        2,
                                        is_across,
                                        groups,
                                        {**versions, 0: title_version},
                                        score * calmness * (1.18 - 0.012 * title_version),
                                    )
                                )
        # only those that are the best or almost the best on some board (aspect ratio, area). The
        # writing does not get larger than wanted: where it already is that large, what counts is
        # how well it stands
        sizes = np.array([(width, height, score) for width, height, *_, score in raw])
        kept: list[int] = []
        for area in (
            (620_000.0, 900_000.0, 1_700_000.0)
            if with_details
            else (120_000.0, 200_000.0, 330_000.0, 600_000.0, 1_100_000.0)
        ):
            cap = max(caps_for(math.sqrt(area), math.sqrt(area), self.is_mixed, area)[1:])
            for ratio in np.geomspace(0.28, 5.0, 26):
                width, height = (
                    math.sqrt(area * ratio) - 2 * MARGIN_X,
                    math.sqrt(area / ratio) - MARGIN_TOP - MARGIN_BOTTOM,
                )
                scores = (
                    np.minimum(np.minimum(width / sizes[:, 0], height / sizes[:, 1]), cap)
                    * sizes[:, 2]
                )
                for i in np.argsort(-scores, kind="stable")[:2]:
                    if int(i) not in kept and scores[i] > 0.93 * scores.max():
                        kept.append(int(i))
        plans = []
        for i in kept[:30]:
            _, _, header, is_across, groups, versions, score = raw[i]
            plan = (
                header,
                is_across,
                [list(group) for group in groups],
                [versions.get(number, 0) for number in range(count + 1)],
                round(score, 4),
                int(with_details),
            )
            if plan not in plans:
                plans.append(plan)
        return plans

    def caps_for(
        self, width: float, height: float, first_area: float = 0.0
    ) -> tuple[float, float, float, float]:
        return caps_for(width, height, self.is_mixed, first_area or width * height)

    def best_plan(
        self, width: float, height: float, current: int = -1, first_area: float = 0.0
    ) -> tuple[int, float]:
        return best_plan(
            self.plans, self.parts, width, height, self.caps_for(width, height, first_area), current
        )

    def faithful_plan(
        self, width: float, height: float, first_area: float = 0.0
    ) -> tuple[int, float]:
        """Like best_plan, but what has just been drawn keeps its version as long as that does not
        make it much smaller: it should glide to its place and not rebuild itself at once.
        """
        number, scale = self.best_plan(width, height, -1, first_area)
        caps, now = (
            self.caps_for(width, height, first_area),
            [shape.get("fassung", 0) for shape in self.shapes],
        )
        same = [
            (scale_for(plan, self.parts, width, height, caps) * plan[4], -i)
            for i, plan in enumerate(self.plans)
            if plan[3][1:] == now
        ]
        if (
            same
            and self.plans[number][3][1:] != now
            and max(same)[0] >= 0.85 * scale * self.plans[number][4]
        ):
            number = -max(same)[1]
            scale = scale_for(self.plans[number], self.parts, width, height, caps)
        return number, scale

    def readable(
        self, number: int, scale: float, width: float, height: float, first_area: float = 0.0
    ) -> float:
        return legibility(
            self.plans[number], self.parts, scale, self.caps_for(width, height, first_area)
        )

    def number_of(self, plan: Sequence | None) -> int:
        """Which of them is in force; -1: none any more, something was added or taken away."""
        return next(
            (
                i
                for i, other in enumerate(self.plans)
                if plan and list(map(as_lists, other[:4])) == list(map(as_lists, plan[:4]))
            ),
            -1,
        )

    def lay_out(
        self,
        board_width: float,
        board_height: float,
        number: int,
        scale: float,
        first_area: float = 0.0,
    ) -> tuple[dict, list[dict]]:
        """(what changes about the title, the shapes) in points from the corner of the board: each
        with x, y, x2, y2, its font size gr and in its version.
        """
        plan = self.plans[number]
        places = arrange(
            plan,
            self.parts,
            board_width,
            board_height,
            scale,
            self.caps_for(board_width, board_height, first_area),
        )
        title, shapes = {"plan": (*plan[:4], plan[5])}, []
        if 0 in places:
            x, y, width, height, factor, _ = places[0]
            title |= {
                **self.changes[0][plan[3][0]],
                "gr": TITLE_SIZE * factor,
                "titelfeld": (x, y, width, height),
            }
        for i, shape in enumerate(self.shapes, 1):
            x, y, width, height, factor, is_left = places[i]
            ready = in_version(
                shape,
                plan[3][i],
                {key: value for key, value in self.changes[i][plan[3][i]].items() if key != "_"},
            )
            font_size = ready["mass"][2]
            # its measure is what it really takes up: if it stretches differently, it is laid out
            # anew (board_changes._glides)
            if self.parts[i]["d"]:
                ready = {
                    **ready,
                    "ur": {"mass": ready["mass"], **ready.get("ur", {})},
                    "mass": (
                        round(width / factor / font_size, 2),
                        round(height / factor / font_size, 2),
                        font_size,
                    ),
                }
            shapes.append(
                {
                    **ready,
                    "x": x,
                    "y": y,
                    "x2": x + width,
                    "y2": y + height,
                    "gr": font_size * factor,
                    "frei": True,
                    "links": is_left,
                }
            )
        return title, shapes


def as_lists(value: Any) -> Any:
    return [as_lists(item) for item in value] if isinstance(value, (list, tuple)) else value
