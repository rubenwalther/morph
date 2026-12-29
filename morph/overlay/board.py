"""What gets onto the board: checks and arranges what Claude gives before the stage draws it.

Claude only writes what is meant (nodes and edges, columns and rows, a formula). Here that becomes
what the stage needs: shortened and wrapped texts, formulas as a tree, the positions of the nodes in
a net, the natural size of every shape. Logic only, without a screen. Generous with small things
(LaTeX, Markdown, numbers as text), strict only if nothing sensible would come out otherwise: every
refusal costs the user a round of waiting.
"""

from __future__ import annotations

import math
import re
import textwrap
from collections.abc import Callable, Iterable, Sequence
from itertools import pairwise
from typing import Any

from ..graphics.curves import HUGE, ExpressionError, curve, visible_range
from ..graphics.formula import EM, SUPERSCRIPT, flat_text, parse, size_of, without_dollars
from ..graphics.terrain import Overlay, SurfaceError

BOARD_FORMS = (
    "matrix",
    "matrixprodukt",
    "formel",
    "kasten",
    "graph",
    "tabelle",
    "liste",
    "balken",
    "anteile",
    "zeitstrahl",
    "netz",
    "feld",
    "skizze",
    "modell",
    "code",
    "abbildung",
)
COLOURS = ("mint", "gelb", "rot", "blau", "weiss")  # magenta belongs to the user
SKETCH_PARTS = ("linie", "pfeil", "kreis", "vieleck", "rechteck", "punkt", "bogen", "text")
# in the model; each needs this many punkte
BODIES = {
    "quader": 2,
    "kugel": 1,
    "zylinder": 2,
    "drehkoerper": 2,
    "ring": 1,
    "platte": 3,
    "rohr": 2,
    "feder": 2,
    "schaufeln": 2,
    "zahnrad": 2,
    "flaeche": 2,
    "linie": 2,
    "pfeil": 2,
    "punkt": 1,
}
CORNERS = [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
MAX_MATRIX, MAX_PRODUCT = 12, 4
# a body may also be called this
ALIASES = {
    "kasten": "quader",
    "rechteck": "quader",
    "kegel": "zylinder",
    "kreis": "kugel",
    "vieleck": "platte",
    "bogen": "rohr",
}
# a model may have this many parts if some of them are built in more detail
MAX_TRIANGLES, MAX_MODEL_PARTS = 1_000_000, 90


class BoardError(ValueError):
    pass


# -- recolouring on call ("Mach die Hefe rot"), without Claude ------------------------------------
COLOUR_WORDS = {
    "rot": "rot",
    "red": "rot",
    "blau": "blau",
    "blue": "blau",
    "gelb": "gelb",
    "yellow": "gelb",
    "orange": "gelb",
    "grün": "mint",
    "green": "mint",
    "mint": "mint",
    "türkis": "mint",
    "turquoise": "mint",
    "weiss": "weiss",
    "weiß": "weiss",
    "white": "weiss",
}
# the board does not have these: the nearest one
NEAREST_COLOUR = {
    "lila": "blau",
    "violett": "blau",
    "purple": "blau",
    "violet": "blau",
    "rosa": "rot",
    "pink": "rot",
    "magenta": "rot",
    "braun": "gelb",
    "brown": "gelb",
    "gold": "gelb",
    "grau": "weiss",
    "gray": "weiss",
    "grey": "weiss",
    "silber": "weiss",
}
_COLOUR, _FILLER, _ARTICLE = (
    rf"(?P<f>{'|'.join([*COLOUR_WORDS, *NEAREST_COLOUR])})",
    r"(?:(?:bitte|mal|doch|jetzt|in|ganz|please|lieber|wieder)\s+)*",
    r"(?:den|die|das|dem|der|the)",
)
_WHAT, _ENDING = (
    r"(?P<was>(?!(?:es|das|die|den|ihn|sie|it|this|that|alles|"
    r"everything)\b)[\wäöüß][\wäöüß ]{1,38}?)",
    r"(?:\s+(?:an|ein|färben|machen|anmalen|haben|bitte|please|sein|werden))*$",
)
_DO = (
    r"(?:(?:mach|mache|färb|färbe|mal|male|make|paint|color|colour|turn)\s+(?:(?:mir|bitte|mal|"
    r"doch|jetzt)\s+)*|(?:kannst|könntest)\s+du\s+(?:(?:mir|bitte|mal)\s+)*|(?:can|"
    r"could)\s+you\s+(?:please\s+)?(?:make|paint|color|colour|turn)\s+|ich\s+(?:will|möchte|"
    r"hätte\s+gern)\s+)"
)
COLOUR_SENTENCES = tuple(
    re.compile(m)
    for m in (
        # "Mach das Ding rot, bitte. Den Hefe-Teil."
        rf"^{_DO}(?:(?:{_ARTICLE}\s+)?(?:es|das|ding|teil|it|this|that|"
        rf"thing)\s+)?{_FILLER}{_COLOUR}\s+{_FILLER}(?:und\s+zwar\s+)"
        rf"?{_ARTICLE}\s+{_WHAT}(?:\s+(?:bitte|please))*$",
        rf"^{_DO}(?:{_ARTICLE}\s+)?{_WHAT}\s+{_FILLER}{_COLOUR}{_ENDING}",
        rf"^(?:{_ARTICLE}\s+)?{_WHAT}\s+(?:soll(?:te)?|muss|should|"
        rf"must)\s+(?:be\s+)?{_FILLER}{_COLOUR}{_ENDING}",
        rf"^{_ARTICLE}\s+{_WHAT}\s+{_FILLER}{_COLOUR}{_ENDING}",
    )
)


def wanted_colour(text: str) -> tuple[str, str, str] | None:
    """(what, colour of the board, the user's word for it if the board does not have that colour)
    from a sentence (understanding.norm). Whether something on the board has that name is checked
    by Toolbox.can_colour.
    """
    if re.search(r"\b(?:war|ist|sind|hat|is|was|are|welche\w*|warum|wieso)\b", text):
        return None
    for pattern in COLOUR_SENTENCES:
        if match := pattern.match(text):
            thing = re.sub(rf"^{_ARTICLE}\s+", "", match["was"])
            if re.search(rf"\b{_ARTICLE}\b", thing):  # "Schreib Anna, die Hefe soll rot sein"
                return None
            return (
                thing,
                COLOUR_WORDS.get(match["f"]) or NEAREST_COLOUR[match["f"]],
                match["f"] if match["f"] in NEAREST_COLOUR else "",
            )
    return None


# -- texts ----------------------------------------------------------------------------------------
def clean(text: object, at_most: int = 60) -> str:
    """A short text for boxes, tables and labels: without Markdown and LaTeX, at most this long."""
    cleaned = str(text)[:600]
    if re.search(r"\\[A-Za-z{|]", cleaned):
        cleaned = flat_text(parse(cleaned))
    cleaned = without_dollars(cleaned)
    for typed, shown in (("<=>", "⇔"), ("=>", "⇒"), ("->", "→"), ("<=", "≤"), (">=", "≥")):
        cleaned = cleaned.replace(typed, shown)
    # n!=6 is a factorial, x!=0 is not
    cleaned = re.sub(
        r"(?<![\dnkm)])!=(?!=)", "≠", re.sub(r"(?<=[\dnkm)])!=(?!=) ?", "! = ", cleaned)
    )
    cleaned = re.sub(r"\*\*|__|`+|^\s*(?:[-*•]|#+)\s+", "", cleaned)
    cleaned = re.sub(
        r"\^(?:\{([0-9n+\-−]+)\}|([+\-−]?[0-9]+|n))",
        lambda match: (match[1] or match[2]).translate(str.maketrans(SUPERSCRIPT)),
        cleaned,
    )
    # these two hold composed emojis together
    cleaned = "".join(
        character for character in cleaned if character.isprintable() or character in "\u200d\ufe0f"
    )
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned if len(cleaned) <= at_most else cleaned[: at_most - 1].rstrip() + "…"


def emoji(text: object) -> str:
    """A single emoji; words and letters are none."""
    stripped = "".join(str(text or "").split())[:8]
    return (
        stripped
        if stripped
        and not re.search(r"[A-Za-z0-9<>&]", stripped)
        and any(ord(character) > 0x2000 for character in stripped)
        else ""
    )


def wrap(text: str, width: int, lines: int) -> list[str]:
    """Wraps into as few lines of as equal a length as possible; at most `lines`."""
    if len(text) <= width:
        return [text] if text else []
    for n in range(2, lines + 1):
        for limit in range(max(len(text) // n - 1, 4), width + 1):
            wrapped = textwrap.wrap(text, limit, break_long_words=False)
            if len(wrapped) <= n and max(map(len, wrapped)) <= width:
                return wrapped
    wrapped = _hyphenated(text, width)
    return (
        wrapped
        if len(wrapped) <= lines
        else [*wrapped[: lines - 1], wrapped[lines - 1].rstrip(HYPHEN)[: width - 1].rstrip() + "…"]
    )


# the hyphen that only wrapping puts in. It looks like any other (tafel.js), and `joined_lines`
# makes the word out of the lines again
HYPHEN = "\u2010"
# A syllable begins with this: all consonants before the vowel that are spoken together, otherwise
# only the last one. "ck", "tz" and "ch" belong together (Entwick-ler, Netz-werk, Nach-richt). After
# an ending with a linking s a part of a compound word ends, that is the favourite place for a
# hyphen
_SYLLABLE = re.compile(
    r"(?:sch[lmnrw]?|spl|s[pt]r?|sh|pf[lr]?|[bfgp][lr]|(?<!c)k[lr]|[dt]r|ch|ph|th|qu|kn|gn|"
    r"(?<!t)zw|ck|[bcdfghjklmnpqrstvwxzß])(?=[aeiouyäöüéèà])",
    re.I,
)
_JOINT = re.compile(r"(?<=ungs|eits|afts|ions|täts|ings|tums)(?=\w)", re.I)


def _hyphen_position(word: str, width: int) -> int:
    """Where to divide a word so that its beginning and the hyphen fit into the line; 0: nowhere (an
    address gets no hyphen that is not part of it).
    """
    if re.search(r"[/\\@_]|\.\w", word):
        return 0
    joints = [match.start() for match in _JOINT.finditer(word)]
    syllables = [
        match.start()
        for begin, end_of in pairwise([0, *joints, len(word)])
        for match in _SYLLABLE.finditer(word, begin, end_of)
        if match.start() > begin
    ]
    # Schnitt-stelle, but Fens-ter; friend-ship, but Kreis-haus: only if there is no other place
    doubtful = [
        position for position in syllables if word[position : position + 2].lower() in ("st", "sh")
    ]
    for choice in (
        [position for position in joints if position > width * 0.6],
        [position for position in syllables if position not in doubtful],
        doubtful,
        joints,
    ):
        if good := [
            position
            for position in choice
            if 3 <= position < min(width, len(word) - 2)
            and re.search(r"[aeiouyäöü]", word[:position], re.I)
        ]:
            return max(good)
    return 0


def _hyphenated(text: str, width: int) -> list[str]:
    """Like textwrap, only that a word wider than the line is divided between two syllables instead
    of being cut anywhere.
    """
    found: list[str] = []
    for word in text.split():
        # after a hyphen it may go on
        for i, piece in enumerate(re.findall(r"\S+?-(?=\w)|\S+", word)):
            joint = " " if found and not i else ""
            if found and len(found[-1]) + len(joint) + len(piece) <= width:
                found[-1] += joint + piece
                continue
            if (
                found
                and len(piece) > width
                and (position := _hyphen_position(piece, width - len(found[-1]) - len(joint)))
            ):
                found[-1] += joint + piece[:position] + HYPHEN
                piece = piece[position:]
            while len(piece) > width:
                position = _hyphen_position(piece, width)
                found.append(piece[:position] + HYPHEN if position else piece[:width])
                piece = piece[position or width :]
            found.append(piece)
    return found


def joined_lines(lines: list[str]) -> str:
    """Wrapped lines as one text again."""
    return " ".join(lines).replace(HYPHEN + " ", "")


def box_lines(text: str) -> list[str]:
    """Lines for a key sentence: rather wide than high; code breaks after every semicolon."""
    if text.endswith(";") and "; " in text:
        return [wrapped[:34] for wrapped in re.split(r"(?<=;) ", text)[:4]]
    for lines, width in ((1, 24), (2, 27), (3, 30)):
        for limit in range(8, width + 1):
            wrapped = textwrap.wrap(text, limit, break_long_words=False)
            if len(wrapped) <= lines and max(map(len, wrapped), default=0) <= width:
                return wrapped
    return wrap(text, 34, 4)


def number_texts(values: list[float], unit: str) -> list[tuple[int, str]]:
    """(decimal places, text) for each value: money equally exact everywhere, otherwise every number
    as it is.
    """

    def decimals(value: float) -> int:
        return next(
            count for count in (0, 1, 2) if count == 2 or abs(round(value, count) - value) < 1e-9
        )

    every = [decimals(value) for value in values]
    if re.match(r"(?i)(chf|fr\.?|eur|usd|gbp|[€$£])", unit) and max(every, default=0):
        every = [2] * len(values)
    suffix = "" if not unit else "%" if unit == "%" else " " + unit
    return [
        (count, f"{value:,.{count}f}".replace(",", "’") + suffix)
        for value, count in zip(values, every, strict=False)
    ]


# -- nets: positions of the nodes and paths of the edges, everything in font sizes ----------------
def _node_size(node: dict) -> tuple[float, float]:
    width = max([len(line) for line in node["zeilen"]] or [1]) * EM + 1.7
    return max(width, 3.2), max(len(node["zeilen"]), 0 if node["symbol"] else 1) * 1.3 + (
        1.75 if node["symbol"] else 0
    ) + 1.0


def _layers(count: int, edges: list[tuple[int, int]]) -> list[int]:
    """The layer of every node (longest path); edges that close a circle do not count."""
    following: list[list[int]] = [[] for _ in range(count)]
    for node, other in edges:
        following[node].append(other)
    state, forward = [0] * count, []

    def visit(node: int) -> None:
        state[node] = 1
        for other in following[node]:
            if state[other] != 1:
                forward.append((node, other))
                if not state[other]:
                    visit(other)
        state[node] = 2

    for node in range(count):
        if not state[node]:
            visit(node)
    depth = [0] * count
    for _ in range(count):
        for node, other in forward:
            depth[other] = max(depth[other], depth[node] + 1)
    return depth


def _net_layout(
    nodes: list[dict], edges: list[tuple[int, int]], kind: str, label_widths: dict | None = None
) -> list[tuple[float, float]]:
    """The middle of every node.

    `label_widths`: the width of the label of each edge, so that there is room for it between the
    boxes. kind "hoch" and "quer" (board_arrangement.py): the same for a narrow or a wide board,
    from top to bottom or from left to right. "eng2", "eng3": a chain back and forth in this many
    columns, a cycle in two or ("eng1") in one, with an arc back: for a small board at the edge.
    """
    run, kind = (kind, "") if kind in ("hoch", "quer", "eng1", "eng2", "eng3") else ("", kind)
    label_widths = {frozenset(edge): other for edge, other in (label_widths or {}).items()}

    def gap(these: Iterable[int], those: Iterable[int], at_least: float) -> float:
        return max(
            [at_least]
            + [
                min(label_widths.get(frozenset((one, other)), 0) + 1.5, 11)
                for one in these
                for other in those
                if label_widths.get(frozenset((one, other)))
            ]
        )

    count, sizes = len(nodes), [_node_size(node) for node in nodes]
    outgoing, incoming = [0] * count, [0] * count
    for one, other in edges:
        outgoing[one] += 1
        incoming[other] += 1
    is_ring = count >= 3 and len(edges) == count and all(x == 1 for x in outgoing + incoming)
    if kind not in ("reihe", "kreis", "baum"):
        is_chain = len(edges) == count - 1 and max(outgoing + incoming, default=0) <= 1
        kind = "kreis" if is_ring else "reihe" if is_chain or not edges else "schichten"
    if kind == "kreis" and run[:3] == "eng":  # two columns: down on the right, up again on the left
        order = [0]
        while is_ring and len(order) < count:
            order.append(next(other for one, other in edges if one == order[-1]))
        order += [i for i in range(count) if i not in order]
        if run == "eng1":
            positions, y = [(0.0, 0.0)] * count, 0.0
            for i in order:
                positions[i] = (0.0, y + sizes[i][1] / 2)
                y += sizes[i][1] + (3.0 if label_widths else 2.4)
            return positions
        right, left = order[1 : count // 2 + 1], [order[0], *order[: count // 2 : -1]]
        width, row_height = max(size[0] for size in sizes), max(size[1] for size in sizes) + 2.4
        column_distance, whole = (
            width + min(max([3.0, *(other + 1.2 for other in label_widths.values())]), 7.0),
            (max(len(right), len(left)) - 1) * row_height,
        )
        return [
            next(
                (
                    (x, whole * side.index(i) / max(len(side) - 1, 1))
                    for x, side in ((0.0, left), (column_distance, right))
                    if i in side
                )
            )
            for i in range(count)
        ]
    if kind == "kreis" and count >= 3:
        order = [0]
        while is_ring and len(order) < count:  # in the order of the arrows, clockwise
            following = next(other for one, other in edges if one == order[-1])
            if following in order:
                break
            order.append(following)
        order += [i for i in range(count) if i not in order]
        max_width, max_height = max(size[0] for size in sizes), max(size[1] for size in sizes)
        rx, ry = (
            max(max_width * count / 5.2, max_width * 0.95 + 1.6, 6.0),
            max(max_height * count / 5.2, max_height * 1.05 + 1.2, 4.6),
        )
        if count % 2:  # at the bottom two lie side by side: the word between them needs room
            rx = max(
                rx,
                (max_width + max(label_widths.values(), default=0) + 1.4)
                / (2 * math.sin(math.pi / count)),
            )
        positions = [(0.0, 0.0)] * count
        for i, node in enumerate(order):
            angle = -math.pi / 2 + 2 * math.pi * i / count
            positions[node] = (rx * math.cos(angle), ry * math.sin(angle))
        return positions
    if kind == "reihe":
        order, start = [], [i for i in range(count) if not incoming[i]] or [0]
        waiting = start + [i for i in range(count) if i not in start]
        while waiting:
            i = waiting.pop(0)
            if i in order:
                continue
            order.append(i)
            waiting = [other for one, other in edges if one == i and other not in order] + waiting
        if run == "hoch":
            positions, y = [(0.0, 0.0)] * count, 0.0
            for i in order:
                positions[i] = (0.0, y + sizes[i][1] / 2)
                y += sizes[i][1] + (3.0 if label_widths else 2.4)
            return positions
        gaps = [gap([one], [other], 3.4) for one, other in zip(order, order[1:], strict=False)]
        whole = sum(sizes[i][0] for i in order) + sum(gaps)
        rows = (
            math.ceil(count / int(run[3]))
            if run[:3] == "eng"
            else 1
            if whole <= 50 or run == "quer"
            else 2
            if whole <= 105
            else 3
        )
        per_row = math.ceil(count / rows)
        column_widths = [sizes[i][0] for i in order]
        column_gaps = gaps if rows == 1 else [max(gaps)] * (per_row - 1)
        # in a winding line: the second row runs back, the arrow simply goes down
        steps, positions, y = (
            [order[row * per_row : (row + 1) * per_row] for row in range(rows)],
            [(0.0, 0.0)] * count,
            0.0,
        )
        if rows > 1:
            column_widths = [
                max(
                    [
                        sizes[row[column if side % 2 == 0 else per_row - 1 - column]][0]
                        for side, row in enumerate(steps)
                        if (column if side % 2 == 0 else per_row - 1 - column) < len(row)
                    ]
                    or [3.2]
                )
                for column in range(per_row)
            ]
        for side, row in enumerate(steps):
            row_height = max(sizes[i][1] for i in row)
            for place, i in enumerate(row):
                column = place if side % 2 == 0 else per_row - 1 - place
                positions[i] = (
                    sum(column_widths[:column])
                    + sum(column_gaps[:column])
                    + column_widths[column] / 2,
                    y + row_height / 2,
                )
            y += row_height + 2.6
        return positions
    depth = _layers(count, edges)
    levels: list[list[int]] = [
        [i for i in range(count) if depth[i] == level] for level in range(max(depth) + 1)
    ]
    for pass_number in range(6):  # every node to the middle of its neighbours: fewer crossings
        ordering = levels if pass_number % 2 == 0 else levels[::-1]
        for previous, current in zip(ordering, ordering[1:], strict=False):
            positions_before, positions_now = (
                {node: i / max(len(previous) - 1, 1) for i, node in enumerate(previous)},
                {node: i / max(len(current) - 1, 1) for i, node in enumerate(current)},
            )

            def middle(node: int) -> float:
                neighbours = [
                    positions_before[one if other == node else other]
                    for one, other in edges
                    if (other == node and one in positions_before)
                    or (one == node and other in positions_before)
                ]
                return sum(neighbours) / len(neighbours) if neighbours else positions_now[node]

            current.sort(key=middle)

    # from top to bottom or from left to right: whatever fits better into a landscape format
    def arrange(is_sideways: bool) -> tuple[list, float, float]:
        lengths, widths = [], []
        for members in levels:
            widths.append(
                sum(sizes[i][1 if is_sideways else 0] for i in members)
                + (1.4 if is_sideways else 1.8) * (len(members) - 1)
            )
            lengths.append(max(sizes[i][0 if is_sideways else 1] for i in members))
        positions, y = [(0.0, 0.0)] * count, 0.0
        for number, (members, across, along) in enumerate(
            zip(levels, widths, lengths, strict=False)
        ):
            x = -across / 2
            for i in members:
                size = sizes[i][1 if is_sideways else 0]
                positions[i] = (
                    (y + along / 2, x + size / 2) if is_sideways else (x + size / 2, y + along / 2)
                )
                x += size + (1.4 if is_sideways else 1.8)
            next_level = [i for later in levels[number + 1 : number + 2] for i in later]
            y += along + (
                gap(members, next_level, 4.2) if is_sideways else 3.3 if label_widths else 2.6
            )
        return positions, (y if is_sideways else max(widths)), (max(widths) if is_sideways else y)

    variants = [arrange(False), arrange(True)]
    if run:
        return variants[run == "quer"][0]
    if kind == "baum":
        return variants[0 if variants[0][1] <= 54 else 1][0]
    return min(
        variants,
        key=lambda variant: (
            abs(math.log(variant[1] / max(variant[2], 0.1) / 2.1))
            + max(variant[1] - 54, 0) / 10
            + max(variant[2] - 24, 0) / 6
        ),
    )[0]


def _edge_point(
    middle: tuple[float, float], size: tuple[float, float], target: tuple[float, float]
) -> tuple[float, float]:
    """Where the line from the middle to the target leaves the box, with a little air."""
    dx, dy = target[0] - middle[0], target[1] - middle[1]
    if not dx and not dy:
        return middle
    share = min(
        (size[0] / 2 + 0.3) / abs(dx) if dx else 9e9, (size[1] / 2 + 0.3) / abs(dy) if dy else 9e9
    )
    return middle[0] + dx * share, middle[1] + dy * share


def _is_conversation(edges: list[dict]) -> bool:
    """Three or more messages between the same two: that is a conversation, not a process."""
    pairs = [
        frozenset((edge["von"], edge["nach"])) for edge in edges if edge["von"] != edge["nach"]
    ]
    return bool(pairs) and max(map(pairs.count, pairs)) >= 3


def _conversation(nodes: list[dict], edges: list[dict]) -> dict:
    """Who says what to whom: the participants side by side at the top, below them the messages in
    their order (sequence diagram).
    """
    edges = [edge for edge in edges if edge["von"] != edge["nach"]]
    sizes = [_node_size(node) for node in nodes]
    head = max(height for _, height in sizes)
    distances = [max((sizes[i][0] + sizes[i + 1][0]) / 2 + 1.4, 7.0) for i in range(len(nodes) - 1)]
    for edge in edges:
        first, second = sorted((edge["von"], edge["nach"]))
        missing = len(edge["text"]) * EM * 0.86 + 1.6 - sum(distances[first:second])
        for i in range(first, second) if missing > 0 else ():
            distances[i] += missing / (second - first)
    x_of = [sizes[0][0] / 2 + sum(distances[:i]) for i in range(len(nodes))]
    end = head + 1.9 * len(edges) + 1.0
    paths = []
    for number, edge in enumerate(edges):
        first, second, y = x_of[edge["von"]], x_of[edge["nach"]], head + 1.9 * (number + 1)
        sign = 1 if second > first else -1
        begin, finish = (
            [round(first + 0.15 * sign, 3), round(y, 3)],
            [round(second - 0.2 * sign, 3), round(y, 3)],
        )
        paths.append(
            {
                "a": begin,
                "b": finish,
                "c": [round((begin[0] + finish[0]) / 2, 3), round(y, 3)],
                "text": edge["text"],
                "von": edge["von"],
                "nach": edge["nach"],
                **(
                    {
                        "tx": round((first + second) / 2, 3),
                        "ty": round(y - 0.68, 3),
                        "tb": round(abs(second - first) - 0.6, 3),
                    }
                    if edge["text"]
                    else {}
                ),
            }
        )
    return {
        "b": round(x_of[-1] + sizes[-1][0] / 2, 3),
        "h": round(end, 3),
        "wege": paths,
        "faeden": [[round(x, 3), round(head, 3), round(end, 3)] for x in x_of],
        "kaesten": [
            {
                **node,
                "l": round(x - size[0] / 2, 3),
                "o": round(head - size[1], 3),
                "b": round(size[0], 3),
                "h": round(size[1], 3),
            }
            for node, x, size in zip(nodes, x_of, sizes, strict=False)
        ],
    }


def net(nodes: list[dict], edges: list[dict], kind: str) -> dict:
    """The finished drawing in font sizes, its top left corner at 0,0: boxes and arrows with a bend
    and room for their words.
    """
    if kind == "gespraech" or (
        kind not in ("reihe", "kreis", "baum") and len(nodes) <= 5 and _is_conversation(edges)
    ):
        return _conversation(nodes, edges)
    merged: dict = {}
    for edge in edges:  # the same arrow twice: one with both words
        labels = merged.setdefault((edge["von"], edge["nach"]), [])
        if edge["text"] and edge["text"] not in labels:
            labels.append(edge["text"])
    edges = [
        {"von": begin, "nach": finish, "text": clean(", ".join(labels), 34)}
        for (begin, finish), labels in merged.items()
    ]
    pairs = list(merged)
    label_widths = {
        (edge["von"], edge["nach"]): len(edge["text"]) * EM * 0.8 for edge in edges if edge["text"]
    }
    positions, sizes = (
        _net_layout(nodes, [pair for pair in pairs if pair[0] != pair[1]], kind, label_widths),
        [_node_size(node) for node in nodes],
    )
    boxes = [
        (x - width / 2, y - height / 2, x + width / 2, y + height / 2)
        for (x, y), (width, height) in zip(positions, sizes, strict=False)
    ]
    middle_x, middle_y = (
        sum(x for x, _ in positions) / len(positions),
        sum(y for _, y in positions) / len(positions),
    )
    paths: list[dict] = []
    taken: list[tuple[float, ...]] = [*boxes]

    def point_on(
        begin: tuple[float, float],
        control: tuple[float, float],
        end_of: tuple[float, float],
        share: float,
    ) -> tuple[float, float]:
        def between(first: float, middle: float, last: float) -> float:
            return (1 - share) ** 2 * first + 2 * share * (1 - share) * middle + share**2 * last

        return (
            between(begin[0], control[0], end_of[0]),
            between(begin[1], control[1], end_of[1]),
        )

    for (i, j), edge in zip(pairs, edges, strict=False):
        if i == j:
            continue
        is_round = kind == "kreis" or (
            len(nodes) >= 3
            and len(set(pairs)) == len(nodes)
            and len({begin for begin, _ in pairs}) == len(nodes)
            and len({finish for _, finish in pairs}) == len(nodes)
        )
        best, lowest = None, 1e9
        for bend in (
            (0.0, 0.7, -0.7, 0.9, -0.9, 1.2)
            if kind == "eng1"
            else (0.16, 0.0, -0.16, 0.3)
            if is_round
            else (0.0, 0.14, -0.14, 0.28, -0.28, 0.45, -0.45)
        ):
            if (j, i) in pairs and bend == 0:
                bend = 0.14  # there and back: two arcs instead of one line with two tips
            (ax, ay), (bx, by) = positions[i], positions[j]
            dx, dy = bx - ax, by - ay
            sign = 1.0
            if is_round:  # outwards, away from the middle
                sign = (
                    1.0
                    if ((ax + bx) / 2 - middle_x) * dy - ((ay + by) / 2 - middle_y) * dx > 0
                    else -1.0
                )
            control = ((ax + bx) / 2 + dy * bend * sign, (ay + by) / 2 - dx * bend * sign)
            begin, finish = (
                _edge_point(positions[i], sizes[i], control),
                _edge_point(positions[j], sizes[j], control),
            )
            samples = [point_on(begin, control, finish, part / 12) for part in range(1, 12)]
            collisions: float = sum(
                1
                for other, (left, top, right, bottom) in enumerate(boxes)
                if other not in (i, j)
                for x, y in samples
                if left - 0.2 < x < right + 0.2 and top - 0.2 < y < bottom + 0.2
            )
            # crossing is allowed, running on top of each other is not
            collisions += 0.5 * max(
                -3
                + sum(
                    1
                    for laid in paths
                    for part in range(1, 8)
                    for x, y in samples[3:8]
                    if math.dist((x, y), point_on(laid["a"], laid["c"], laid["b"], part / 8)) < 0.5
                ),
                0,
            )
            price = collisions * 3 + abs(bend) * 2
            if price < lowest:
                best, lowest = (begin, control, finish), price
        if best is None:
            continue
        begin, control, finish = best
        paths.append(
            {"a": begin, "b": finish, "c": control, "text": edge["text"], "von": i, "nach": j}
        )
    # first all arrows, then the words: each looks for the place where there is no arrow
    for path in paths:
        begin, finish, control = path["a"], path["b"], path["c"]
        if path["text"]:
            label_width, best_place, lowest = len(path["text"]) * EM * 0.8 + 0.5, None, 1e9
            for part in (0.5, 0.42, 0.58, 0.34, 0.66):
                point_x, point_y = point_on(begin, control, finish, part)
                normal_x, normal_y = finish[1] - begin[1], begin[0] - finish[0]
                length = math.hypot(normal_x, normal_y) or 1
                for side in (1, -1):
                    for distance in (0.75, 1.15):
                        x, y = (
                            point_x
                            + normal_x
                            / length
                            * side
                            * (distance + label_width / 2 * abs(normal_x) / length),
                            point_y + normal_y / length * side * distance,
                        )
                        label = (x - label_width / 2, y - 0.55, x + label_width / 2, y + 0.55)
                        price = (
                            sum(
                                max(0, min(label[2], other[2]) - max(label[0], other[0]))
                                * max(0, min(label[3], other[3]) - max(label[1], other[1]))
                                for other in taken
                            )
                            * 6
                        )
                        price += sum(
                            1
                            for laid in paths
                            for n in range(1, 10)
                            for other in [point_on(laid["a"], laid["c"], laid["b"], n / 10)]
                            if label[0] < other[0] < label[2] and label[1] < other[1] < label[3]
                        )
                        # rather outside than between the arrows
                        price += (
                            abs(part - 0.5)
                            + (distance - 0.75)
                            - 0.04 * math.dist((x, y), (middle_x, middle_y))
                        )
                        if price < lowest:
                            best_place, lowest = label, price
            if best_place is None:
                continue
            path |= {
                "tx": (best_place[0] + best_place[2]) / 2,
                "ty": (best_place[1] + best_place[3]) / 2,
                "tb": label_width,
            }
            taken.append(best_place)
    every = taken + [
        (
            min(point[0] for point in other),
            min(point[1] for point in other),
            max(point[0] for point in other),
            max(point[1] for point in other),
        )
        for laid in paths
        for other in [[point_on(laid["a"], laid["c"], laid["b"], part / 8) for part in range(9)]]
    ]
    left, top, right, bottom = (
        min(other[0] for other in every),
        min(other[1] for other in every),
        max(other[2] for other in every),
        max(other[3] for other in every),
    )

    def shifted(point: tuple[float, float]) -> list[float]:
        return [round(point[0] - left, 3), round(point[1] - top, 3)]

    return {
        "b": round(right - left, 3),
        "h": round(bottom - top, 3),
        "kaesten": [
            {
                **node,
                "l": round(other[0] - left, 3),
                "o": round(other[1] - top, 3),
                "b": round(size[0], 3),
                "h": round(size[1], 3),
            }
            for node, other, size in zip(nodes, boxes, sizes, strict=False)
        ],
        "wege": [
            {
                **laid,
                "a": shifted(laid["a"]),
                "b": shifted(laid["b"]),
                "c": shifted(laid["c"]),
                **(
                    {"tx": round(laid["tx"] - left, 3), "ty": round(laid["ty"] - top, 3)}
                    if laid["text"]
                    else {}
                ),
            }
            for laid in paths
        ],
    }


# -- every shape ----------------------------------------------------------------------------------
def cell(text: object) -> str:
    return re.sub(r"\s+", " ", clean(text, 60)).strip()[:14]


def matrix_product(left: list, right: list) -> list:
    """The matrix product, rounded against remainders like 1.9000000000000001."""
    return [
        [
            round(sum(x * y for x, y in zip(line, column, strict=False)), 10)
            for column in zip(*right, strict=False)
        ]
        for line in left
    ]


def _matrix_width(lines: list) -> float:
    return (
        sum(max(0.55, *(len(str(line[j])) * 0.52 for line in lines)) for j in range(len(lines[0])))
        + 0.95 * (len(lines[0]) - 1)
        + 1.24
    )


def _entries(shape: dict, at_most: int, needs_number: bool) -> list[dict]:
    found = []
    if len(shape.get("werte", [])) > at_most:
        raise BoardError(
            f"{shape['form']}: höchstens {at_most} werte, sonst wird es unlesbar; Kleines "
            f"zusammenfassen"
        )
    for entry in shape.get("werte", []):
        number = entry.get("wert")
        if needs_number and (number is None or not abs(number) < HUGE):
            raise BoardError(f"{shape['form']}: jeder Eintrag in werte braucht wert als Zahl")
        found.append(
            {
                "name": clean(entry.get("name", ""), 40),
                "text": clean(entry.get("text", ""), 60),
                "symbol": emoji(entry.get("symbol")),
                "wert": number or 0,
                **({"farbe": entry["farbe"]} if "farbe" in entry else {}),
            }
        )
    if not found:
        raise BoardError(
            f'{shape["form"]} braucht werte, zum Beispiel [{{name: "Miete", wert: 1200}}]'
        )
    return found


def prepare_shape(shape: dict) -> dict:
    """A shape, checked and ready to be drawn; for board shapes also "mass": width and height in
    font sizes and the font size that looks good.
    """
    form = shape["form"]
    text = clean(shape.get("text", ""), 90 if form == "kasten" else 60)
    ready = {
        "form": form,
        "text": text,
        **{
            key: shape[key]
            for key in ("x", "y", "x2", "y2", "farbe", "name", "punkte")
            if key in shape
        },
    }
    if any(not abs(ready[key]) < 1e9 for key in ("x", "y", "x2", "y2") if key in ready):
        raise BoardError(f"{form}: Koordinaten sind Pixel im Bild")
    if form not in BOARD_FORMS:
        return ready
    if form == "code":
        return ready | _code(shape) | {"text": ""}
    title = 1.7 if text else 0  # heading above the shape
    ready |= _PREPARE[form](shape, text, title)
    ready["hervor"] = [
        place for wanted in shape.get("hervor", []) if (place := which_place(ready, wanted))
    ]
    return ready


def _formula(shape: dict) -> dict:
    tree = parse(shape.get("text", ""))
    if not tree:
        raise BoardError("formel braucht text")
    width, above, below = size_of(tree)
    return {"baum": tree, "mass": (max(width, 1.0), above + below + 0.35, 32)}


def _box(shape: dict, text: str) -> dict:
    mark = emoji(shape.get("symbol"))
    if not text and not mark:
        raise BoardError("kasten braucht text")
    content = {"zeilen": box_lines(text), "symbol": mark}
    width, height = _node_size(content)
    return {**content, "mass": (max(width + 0.6, 6), max(height, 2.6), 26)}


def _matrix(shape: dict, text: str) -> dict:
    rows = [[cell(entry) for entry in row] for row in shape.get("zeilen", [])]
    if (
        not rows
        or not rows[0]
        or len(rows[0]) > MAX_MATRIX
        or any(len(row) != len(rows[0]) for row in rows)
    ):
        raise BoardError(
            f"matrix braucht zeilen, alle gleich lang, höchstens {MAX_MATRIX} mal {MAX_MATRIX}"
        )
    width = _matrix_width(rows) + (len(text) * 0.52 + 0.4 if text else 0)
    return {
        "zeilen": rows,
        "trennung": shape.get("trennung", 0),
        "mass": (width, len(rows) * 1.5 + 0.3, 30),
    }


def _product(shape: dict, text: str) -> dict:
    """Two matrices and what comes out when they are multiplied."""
    left, right = shape.get("a", []), shape.get("b", [])
    if any(not abs(value) < 1e9 for row in (*left, *right) for value in row):
        raise BoardError("matrixprodukt: Zahlen unter einer Milliarde")
    if (
        not left
        or not right
        or not left[0]
        or not right[0]
        or max(len(left[0]), len(right[0])) > MAX_PRODUCT
        or any(len(row) != len(left[0]) for row in left)
        or any(len(row) != len(right[0]) for row in right)
    ):
        raise BoardError(
            f"matrixprodukt braucht a und b, Zeilen gleich lang, höchstens {MAX_PRODUCT} mal "
            f"{MAX_PRODUCT}"
        )
    if len(left[0]) != len(right):
        raise BoardError(
            f"a hat {len(left[0])} Spalten, b hat {len(right)} Zeilen: so gibt es kein Produkt"
        )
    result = matrix_product(left, right)
    width = sum(
        _matrix_width([[f"{value:g}" for value in row] for row in matrix])
        for matrix in (left, right, result)
    )
    height = max(len(left), len(right)) * 1.5 + 2.4 + (0.9 if text else 0)
    return {"a": left, "b": right, "c": result, "mass": (max(width + 2.6, 12.5), height, 34)}


def _graph(shape: dict) -> dict:
    given, marks = shape.get("kurven", []), shape.get("marken", [])

    def span(one: dict) -> tuple[str, float, float]:
        return one["ausdruck"], one.get("von", -5), one.get("bis", 5)

    def reach(one: dict) -> Iterable[float]:
        """The heights that have to be seen of it."""
        if one.get("ausdruck"):
            return visible_range(*span(one))
        return [point[1] for point in one.get("punkte", []) if len(point) == 2]

    try:
        heights = [height for one in given for height in reach(one)] + [mark["y"] for mark in marks]
        pieces_each = [
            curve(*span(one), field=(min(heights), max(heights)))
            if one.get("ausdruck")
            else [one.get("punkte", [])]
            for one in given
        ]
    except ExpressionError as error:
        raise BoardError(f"graph: {error}") from None
    has_expression = any(one.get("ausdruck") for one in given)
    curves = [
        {
            "stuecke": pieces,
            "punkte": not one.get("ausdruck"),
            "linie": bool(one.get("ausdruck")) or one.get("verbunden", not has_expression) is True,
            "text": clean(one.get("text", ""), 30),
            "flaeche": one.get("flaeche") is True,
            **({"farbe": one["farbe"]} if "farbe" in one else {}),
        }
        for one, pieces in zip(given, pieces_each, strict=True)
    ]
    if not curves or any(
        not one["stuecke"]
        or any(
            len(piece) < 2 or any(len(point) != 2 for point in piece) for piece in one["stuecke"]
        )
        for one in curves
    ):
        raise BoardError(
            "graph braucht kurven mit ausdruck, von und bis oder je mindestens zwei punkte [x, y]"
        )
    marked = [
        {"x": mark["x"], "y": mark["y"], "text": clean(mark.get("text", ""), 30)} for mark in marks
    ]
    if any(
        not abs(value) < HUGE
        for one in curves
        for piece in one["stuecke"]
        for point in piece
        for value in point
    ) or any(not abs(mark[axis]) < HUGE for mark in marked for axis in ("x", "y")):
        raise BoardError("graph: Werte unter einer Milliarde")
    return {
        "kurven": curves,
        "marken": marked,
        "x_name": clean(shape.get("x_name", ""), 22),
        "y_name": clean(shape.get("y_name", ""), 22),
        "mass": (24, 16.5, 20),
    }


def _table(shape: dict, title: float) -> dict:
    given = shape.get("zeilen", [])
    if len(given) > 12 or any(len(row) > 8 for row in given):
        raise BoardError("tabelle: höchstens 12 Zeilen und 8 Spalten")
    cleaned = [[clean(entry, 60) for entry in row] for row in given]
    cleaned = [row for row in cleaned if any(row)]
    if len(cleaned) < 2:
        raise BoardError("tabelle braucht zeilen: zuerst die Kopfzeile, dann mindestens eine Zeile")
    count = max(map(len, cleaned))
    longest = max(12, min(26, 92 // count))
    # every cell is a list of lines
    rows = [
        [wrap(entry, longest, 3) for entry in row + [""] * (count - len(row))] for row in cleaned
    ]
    widths = [
        max([len(line) for row in rows for line in row[column]] + [2]) * EM + 1.3
        for column in range(count)
    ]
    heights = [max(len(lines) for lines in row + [[""]]) * 1.25 + 0.65 for row in rows]
    return {
        "zeilen": rows,
        "spalten": widths,
        "hoehen": heights,
        "titel": title,
        "mass": (sum(widths), sum(heights) + title, 23),
    }


def _list(shape: dict, title: float) -> dict:
    cleaned = [clean(entry, 110) for entry in shape.get("eintraege", [])[:12]]
    entries = [wrap(entry, 44, 3) for entry in cleaned if entry]
    if not entries:
        raise BoardError("liste braucht eintraege")
    return {
        "eintraege": entries,
        "art": shape.get("art") if shape.get("art") in ("zahlen", "haken") else "punkte",
        "titel": title,
        "mass": (
            max(len(line) for lines in entries for line in lines) * EM + 2.2,
            sum(len(lines) * 1.3 + 0.55 for lines in entries) + title,
            25,
        ),
    }


def _bars(shape: dict, title: float) -> dict:
    """Bars (balken) or shares of a whole (anteile)."""
    form = shape["form"]
    values = _entries(shape, 12 if form == "balken" else 8, True)
    amounts = [entry["wert"] for entry in values]
    has_negative = any(amount < 0 for amount in amounts)
    if form == "anteile" and (has_negative or not sum(amounts) > 0):
        raise BoardError("anteile braucht positive Werte")
    unit = clean(shape.get("einheit", ""), 14)
    for entry, (decimals, shown) in zip(values, number_texts(amounts, unit), strict=True):
        entry |= {"stellen": decimals, "zeige": shown}
    names = max(len(entry["name"]) for entry in values) * EM
    numbers = max(len(entry["zeige"]) for entry in values) * EM + 1.0
    return {
        "werte": values,
        "einheit": unit,
        "titel": title,
        "namen": names,
        "zahl": numbers,
        "mass": (
            names + 13.5 + numbers + (numbers if has_negative else 0),
            len(values) * 2.1 + 0.3 + title,
            24,
        )
        if form == "balken"
        else (max(names + 14.5, 18), max(len(values) * 1.9, 9.5) + title, 24),
    }


def _timeline(shape: dict, title: float) -> dict:
    values = _entries(shape, 10, False)
    for entry in values:
        entry["zeilen"] = wrap(entry.pop("text"), 18, 3)
    lines = max(len(entry["zeilen"]) for entry in values)
    longest = max(len(line) for entry in values for line in (*entry["zeilen"], entry["name"]))
    width = max(5.6, longest * EM + 1.2)
    # from five points on alternately above and below: so the writing stays large
    alternates = len(values) >= 5
    height = lines * 1.25 + 1.6 + (1.7 if any(entry["symbol"] for entry in values) else 0)
    return {
        "werte": values,
        "wechsel": alternates,
        "titel": title,
        "feld": width,
        "tief": lines,
        "mass": (
            width * (len(values) * 0.56 + 0.44 if alternates else len(values)),
            (2 * height if alternates else height) + 1.8 + title,
            23,
        ),
    }


def _net(shape: dict, title: float) -> dict:
    nodes: list[dict] = []
    index_of: dict[str, int] = {}
    for node in shape.get("knoten", [])[:14]:
        text = clean(node.get("text", "") or node["id"], 60)
        longest_word = max(map(len, text.split()), default=1)
        index_of.setdefault(node["id"], len(nodes))
        nodes.append(
            {
                "id": node["id"][:24],
                "zeilen": wrap(text, max(17, min(longest_word, 24)), 3),
                "symbol": emoji(node.get("symbol")),
                **({"farbe": node["farbe"]} if "farbe" in node else {}),
            }
        )
    if not nodes:
        raise BoardError("netz braucht knoten mit id und text")
    for edge in shape.get("kanten", []):
        for end in (edge["von"], edge["nach"]):
            if end not in index_of:
                raise BoardError(f"netz: Kante zu unbekanntem Knoten '{end[:24]}'")
    edges = [
        {
            "von": index_of[edge["von"]],
            "nach": index_of[edge["nach"]],
            "text": clean(edge.get("text", ""), 44),
        }
        for edge in shape.get("kanten", [])[:24]
    ]
    drawing = net(nodes, edges, shape.get("art", ""))
    return {**drawing, "titel": title, "mass": (drawing["b"], drawing["h"] + title, 23)}


def _cells(shape: dict, title: float) -> dict:
    """An array of cells with pointers below them."""
    cells = [clean(entry, 12) for entry in shape.get("zellen", [])[:16]]
    if not cells:
        raise BoardError("feld braucht zellen")
    pointers = [
        {"index": pointer["index"], "text": clean(pointer.get("text", ""), 16)}
        for pointer in shape.get("zeiger", [])[:4]
        if 0 <= pointer["index"] < len(cells)
    ]
    width = max(2.1, max(map(len, cells)) * EM + 0.9)
    return {
        "zellen": cells,
        "zeiger": pointers,
        "zellb": width,
        "titel": title,
        "mass": (width * len(cells), 2.1 + 1.1 + (2.2 if pointers else 0) + title, 26),
    }


def _sketch(shape: dict, title: float) -> dict:
    parts, every = [], []
    for part in shape.get("teile", [])[:40]:
        points, radius = (
            [point for point in part.get("punkte", []) if len(point) == 2],
            part.get("r", 0),
        )
        if (
            any(not abs(value) < 1e6 for point in points for value in point)
            or not abs(radius) < 1e6
        ):
            raise BoardError("skizze: Koordinaten zwischen 0 und 100")
        needed = {"linie": 2, "pfeil": 2, "rechteck": 2, "vieleck": 3, "bogen": 3}.get(
            part["art"], 1
        )
        if len(points) < needed:
            raise BoardError(f"skizze: {part['art']} braucht {needed} punkte")
        if part["art"] == "kreis" and not radius > 0:
            raise BoardError("skizze: kreis braucht r")
        text = clean(part.get("text", ""), 40)
        if part["art"] == "text" and not text:
            continue
        radius, second_radius, angle = (
            (radius, part.get("r2", radius), part.get("winkel", 0))
            if part["art"] == "kreis"
            else (0, 0, 0)
        )
        if not 0 <= second_radius < 1e6 or not abs(angle) < 1e6:
            raise BoardError(
                "skizze: r2 ist der zweite Radius einer Ellipse, winkel ihre Drehung in Grad"
            )
        second_radius = second_radius or radius
        parts.append(
            {
                "art": part["art"],
                "punkte": points[:60],
                "r": radius,
                "r2": second_radius,
                "winkel": angle % 360,
                "text": text,
                "gefuellt": part.get("gefuellt") is True,
                "gestrichelt": part.get("gestrichelt") is True,
                **({"farbe": part["farbe"]} if "farbe" in part else {}),
            }
        )
        cosine, sine = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        extent_x, extent_y = (
            math.hypot(radius * cosine, second_radius * sine),
            math.hypot(radius * sine, second_radius * cosine),
        )
        every += [
            corner
            for x, y in points
            for corner in ((x - extent_x, y - extent_y), (x + extent_x, y + extent_y))
        ]
    if not parts:
        raise BoardError("skizze braucht teile")
    left, top, right, bottom = (
        min(point[0] for point in every),
        min(point[1] for point in every),
        max(point[0] for point in every),
        max(point[1] for point in every),
    )
    width, height = max(right - left, 1e-6), max(bottom - top, 1e-6)
    if width < height * 0.2:
        left, width = left - (height * 0.2 - width) / 2, height * 0.2
    if height < width * 0.12:
        top, height = top - (width * 0.12 - height) / 2, width * 0.12
    # so large that the longer side measures about 20 font sizes; margin for labels outside. Many
    # words need more board
    many = max(0, sum(bool(part["text"]) for part in parts) - 5)
    scale = min(21 / width, 13.5 / height) * (1 + min(many * 0.08, 0.6))
    margin = 2.4 + min(many * 0.35, 2.4) if any(part["text"] for part in parts) else 0.6
    return {
        "teile": parts,
        "box": [left, top, width, height],
        "rand": margin,
        "titel": title,
        "mass": (width * scale + 2 * margin, height * scale + 2 * margin * 0.7 + title, 23),
    }


def body(part: dict) -> dict:
    """A body of a model, checked.

    If something unimportant is missing, the program takes a fitting value.
    """
    kind = ALIASES.get(part["art"], part["art"])
    if kind == "flaeche":
        return _surface(part)
    if kind == "punkt" and part.get("r", 0) > 0:  # a point has no size
        kind = "kugel"
    points = [
        [*map(float, point), 0.0][:3]
        for point in part.get("punkte", [])[: 600 if "eben" in part else 60]
        if len(point) in (2, 3)
    ]
    axis, step = (
        [[*map(float, point), 0.0][:3] for point in part.get("um", []) if len(point) in (2, 3)],
        [*map(float, part.get("schritt", [])), 0.0, 0.0, 0.0][:3],
    )
    numbers = {
        key: float(part[key]) for key in ("r", "r2", "innen", "dicke", "winkel") if key in part
    }
    if any(
        not abs(value) < 1e6
        for value in [
            *numbers.values(),
            *step,
            *(part[key] for key in ("mal", "anzahl") if key in part),
            *(value for point in points + axis for value in point),
        ]
    ):
        raise BoardError("modell: Koordinaten zwischen -100 und 100")
    if kind not in BODIES:
        raise BoardError(f"modell: {kind} gibt es nicht. Möglich: {', '.join(BODIES)}")
    if len(points) < BODIES[kind]:
        raise BoardError(f"modell: {kind} braucht {BODIES[kind]} punkte [x, y, z]")
    if kind not in ("kugel", "ring", "platte", "punkt") and all(
        math.dist(point, points[0]) < 1e-6 for point in points
    ):
        raise BoardError(f"modell: Die punkte von {kind} dürfen nicht aufeinander liegen")
    if kind == "quader" and any(
        abs(one - other) < 1e-6 for one, other in zip(*points[:2], strict=False)
    ):
        raise BoardError(
            "modell: quader braucht zwei gegenüberliegende Ecken, die sich in x, y und z "
            "unterscheiden"
        )
    if kind == "platte":  # without an area the board would stay empty
        corners = [
            [value - origin for value, origin in zip(point, points[0], strict=False)]
            for point in points
        ]
        normal = [
            sum(
                point[i - 2] * next_point[i - 1] - point[i - 1] * next_point[i - 2]
                for point, next_point in zip(corners, corners[1:], strict=False)
            )
            for i in range(3)
        ]
        if math.hypot(*normal) <= 1e-6 * max(math.hypot(*point) for point in corners) ** 2:
            raise BoardError(
                "modell: Die punkte von platte liegen auf einer Linie, sie muss eine Fläche "
                "umranden"
            )
    if (
        kind in ("kugel", "zylinder", "ring", "rohr", "feder", "schaufeln", "zahnrad")
        and not numbers.get("r", 0) > 0
        and not (kind in ("zylinder", "schaufeln") and numbers.get("r2", 0) > 0)
    ):
        raise BoardError(f"modell: {kind} braucht r")
    radius, inner = abs(numbers.get("r", 0.0)), abs(numbers.get("innen", 0.0))
    # this is how Claude writes a straight piece of pipe and a wide ring: outside r, hollow up to
    # innen
    if (
        kind in ("rohr", "ring")
        and 0 < inner < radius
        and len(points) == 2
        and math.dist(*points) > 1e-6
    ):
        kind, numbers = "zylinder", {key: value for key, value in numbers.items() if key != "r2"}
    elif kind == "ring" and 0 < inner < radius:
        numbers |= {"r": (radius + inner) / 2, "r2": (radius - inner) / 2}
    body_shape: dict[str, Any] = {
        "art": kind,
        "punkte": points if kind in ("platte", "rohr", "linie", "pfeil") else points[:2],
        **{key: abs(value) if key != "winkel" else value for key, value in numbers.items()},
    }
    if kind == "drehkoerper":
        profile = [
            [min(max(float(point[0]), 0.0), 1.0), abs(float(point[1]))]
            for point in part.get("profil", [])[:40]
            if len(point) == 2 and all(abs(value) < 1e6 for value in point)
        ]
        if len(profile) < 2 or max(radius for _, radius in profile) <= 0:
            raise BoardError(
                "modell: drehkoerper braucht profil [[0, r], ..., [1, r]] entlang der Achse"
            )
        # given from the back: otherwise the stage would turn the body inside out
        body_shape["profil"] = profile if profile[0][0] <= profile[-1][0] else profile[::-1]
    body_shape["r"] = body_shape.get("r", 0.0)
    # an orbit is a line: as thick as a lifebelt it would swallow its planet
    if kind == "ring" and "r2" not in body_shape:
        body_shape |= (
            {"r2": max(body_shape["dicke"] / 2, 0.004 * body_shape["r"])}
            if body_shape.get("dicke")
            else {"r2": 0.01 * body_shape["r"]}
            if re.search(r"bahn|orbit", str(part.get("text", "")), re.I)
            else {}
        )
    if kind == "schaufeln":
        # If innen is given, r is the tip, as with every hollow body. r on its own is the outside
        # too: read as a hub, the blades became three times too long and stuck out of every housing
        hub = body_shape.pop("innen", 0.0) or (
            body_shape["r"] if body_shape.get("r2") else 0.25 * body_shape["r"]
        )
        body_shape["r"], body_shape["r2"] = sorted(
            (
                hub,
                max(body_shape["r"], body_shape.get("r2", 0.0))
                if hub != body_shape["r"]
                else body_shape["r2"],
            )
        )
        body_shape["anzahl"] = min(max(int(part.get("anzahl", 12)), 2), 48)
    if kind == "zahnrad":
        body_shape["anzahl"] = min(max(int(part.get("anzahl", 16)), 6), 80)
    if kind == "feder":
        body_shape["anzahl"] = min(max(float(part.get("anzahl", 6)), 0.5), 24)
    text, count = clean(part.get("text", ""), 32), min(max(int(part.get("mal", 1)), 1), 60)
    if count > 1 and (len(axis) == 2 and math.dist(*axis) > 1e-6 or any(step)):
        body_shape |= {"mal": count, **({"um": axis} if len(axis) == 2 else {"schritt": step})}
    # how it moves when the model is running (motion.py)
    if part.get("lauf") in ("dreht", "pendelt", "fliesst", "steht"):
        body_shape |= {
            "lauf": part["lauf"],
            **(
                {"tempo": min(max(float(part["tempo"]), -20.0), 20.0)}
                if part.get("tempo") and abs(part["tempo"]) < 1e6
                else {}
            ),
            **({"um": axis} if len(axis) == 2 and math.dist(*axis) > 1e-6 else {}),
        }
    elif part.get("tempo") and abs(part["tempo"]) < 1e6:
        body_shape["tempo"] = min(max(float(part["tempo"]), -20.0), 20.0)
    # what it is attached to: assembly.py has moved it there
    attached = {
        key: clean(part[key], 32) for key in ("an", "seite", "von", "nach") if part.get(key)
    }
    attached |= {key: part[key] for key in ("eben", "selbst") if key in part}
    return body_shape | {
        "text": text,
        **{key: True for key in ("glas", "ganz") if part.get(key) is True},
        **_colour_of(part),
        **attached,
        **({"gruppe": part["gruppe"]} if part.get("gruppe") else {}),
    }


def _surface(part: dict) -> dict:
    """A surface over a plane; it is calculated in terrain.py, together with everything that lies
    on it.
    """
    if "hoehen" not in part:
        try:
            part = Overlay([part]).finished(part)
        except SurfaceError as error:
            raise BoardError(f"modell: {error}") from None
    return {
        **{
            key: part[key]
            for key in ("art", "punkte", "hoehen", "rund", "dicke", "linien", "eben")
            if key in part
        },
        "r": 0.0,
        "text": clean(part.get("text", ""), 32),
        **({"ausdruck": str(part["ausdruck"])[:400]} if part.get("ausdruck") else {}),
        **{key: True for key in ("glas", "ganz") if part.get(key) is True},
        **_colour_of(part),
        **({"gruppe": part["gruppe"]} if part.get("gruppe") else {}),
    }


def _colour_of(part: dict) -> dict:
    """gewollt: the user asked for it for this part, then it is never only a shade (web/modell.js,
    farbe3).
    """
    return (
        {"farbe": part["farbe"], **({"gewollt": True} if part.get("gewollt") is True else {})}
        if part.get("farbe") in COLOURS
        else {}
    )


def _model(shape: dict, title: float) -> dict:
    """A solid model made of basic bodies."""
    parts, every, triangles = [], [], 0
    raw = shape.get("teile", [])[:MAX_MODEL_PARTS]
    try:
        overlay = Overlay(raw)
        raw = [overlay.finished(part) for part in raw]
    except SurfaceError as error:
        raise BoardError(f"modell: {error}") from None
    for part in raw:
        body_shape = body(part)
        parts.append(body_shape)
        kind, points, step = (
            body_shape["art"],
            [
                [*map(float, point), 0.0][:3]
                for point in part["punkte"][: 600 if "eben" in part else 60]
                if len(point) in (2, 3)
            ],
            body_shape.get("schritt", (0, 0, 0)),
        )
        # modell.js builds about this many triangles from it; with 40 parts times 24 the stage would
        # otherwise stand still for seconds
        triangles += body_shape.get("mal", 1) * {
            "kugel": 2600,
            "ring": 2560,
            "rohr": 384 * len(points),
            "feder": 400 * body_shape.get("anzahl", 0),
            "schaufeln": 44 * body_shape.get("anzahl", 0),
            "zahnrad": 56 * body_shape.get("anzahl", 0),
            "drehkoerper": 224 * len(body_shape.get("profil", ())),
            "flaeche": 4 * len(body_shape.get("hoehen", ())),
        }.get(kind, 450)
        if triangles > MAX_TRIANGLES:
            raise BoardError(
                "modell: zu fein, das Zeichnen dauerte zu lange. Weniger mal, anzahl oder punkte"
            )
        thickness = max(
            body_shape["r"],
            body_shape.get("r2", 0.0),
            *(radius for _, radius in body_shape.get("profil", [[0, 0]])),
        )
        for copy_number in range(body_shape.get("mal", 1) if kind != "flaeche" else 0):
            every += [
                [
                    value + corner[i] * thickness + copy_number * step[i]
                    for i, value in enumerate(point)
                ]
                for point in points
                for corner in (CORNERS if thickness else ((0, 0, 0),))
            ]
    if not parts:
        raise BoardError("modell braucht teile")
    if overlay.terrain:
        every += overlay.terrain.outline()
    every += [
        point
        for body_shape in parts
        if body_shape["art"] == "flaeche" and not overlay.terrain
        for point in body_shape["punkte"]
    ]
    from ..graphics import motion

    housing = motion.fit_together(parts)
    # this wide a housing has become
    every += [
        [value + corner[i] * radius for i, value in enumerate(point)]
        for body_shape in parts
        if body_shape["art"] == "drehkoerper" and housing
        for radius in [max(radius for _, radius in body_shape["profil"])]
        for point in body_shape["punkte"]
        for corner in CORNERS
    ]
    extent = (
        max(max(point[i] for point in every) - min(point[i] for point in every) for i in range(3))
        or 1.0
    )
    # lines, points and plates without a size: fitting the size of the whole
    for body_shape in parts:
        body_shape["r"] = (
            extent * (0.005 if "eben" in body_shape else 0.006)
            if body_shape["art"] in ("linie", "pfeil")
            else extent * 0.015
            if body_shape["art"] == "punkt"
            else body_shape["r"]
        )
        if body_shape["art"] == "platte":
            body_shape["dicke"] = max(body_shape.get("dicke", extent * 0.03), extent * 0.004)
    view = [float(value) for value in shape.get("blick", []) if abs(value) <= 360]
    view = view if len(view) == 2 else overlay.view() if overlay.terrain else [-32.0, 22.0]
    # otherwise what it is about would disappear inside
    section = (
        shape.get("schnitt")
        if shape.get("schnitt") in ("halb", "viertel")
        else "viertel"
        if (housing or any(part.get("umschliesst") and part.get("art") != "quader" for part in raw))
        and "schnitt" not in shape
        else ""
    )
    # number of a part, saved_models.py has resolved the name
    zoom = (
        shape["zoom"]
        if isinstance(shape.get("zoom"), int) and 0 < shape["zoom"] <= len(parts)
        else 0
    )
    # what can be seen up close together with it
    along = [
        number
        for number in shape.get("mit", ())
        if zoom and isinstance(number, int) and 0 < number <= len(parts)
    ]
    # The width of the image from the positions of the corners: so a long engine takes a wide board
    # and a tower a high one
    tilt = math.radians(view[1])
    # it still swings a little to and fro
    angles = [math.radians(view[0]) + corner for corner in (-0.3, 0, 0.3)]
    xs = [
        point[0] * math.cos(angle) + point[2] * math.sin(angle)
        for point in every
        for angle in angles
    ]
    ys = [
        point[0] * math.sin(tilt) * math.sin(angle)
        + point[1] * math.cos(tilt)
        - point[2] * math.sin(tilt) * math.cos(angle)
        for point in every
        for angle in angles
    ]
    width, height = max(max(xs) - min(xs), 1e-6), max(max(ys) - min(ys), 1e-6)
    if shape.get("zerlegt") is True:  # the parts lie side by side, often in two rows
        width, height = width * 1.5, height * 1.25
    scale, name_lengths = (
        min(24 / width, 17 / height),
        [len(body_shape["text"]) for body_shape in parts if body_shape["text"]],
    )
    axes = (
        [clean(shape.get(key, ""), 22) for key in ("x_name", "y_name")] if overlay.terrain else []
    )
    # On a surface the names are above their places, its own below, and nothing beside it
    # (modell.js)
    if overlay.terrain and len(name_lengths) < 10:
        column, sides, title_extra = (
            0.3,
            1,
            1.9
            + 1.3
            * any(body_shape["text"] for body_shape in parts if body_shape["art"] == "flaeche")
            + 1.5 * any(axes),
        )
    else:
        column, sides, title_extra = (
            min(max(name_lengths) * 0.5 + 1.6, 10) if name_lengths else 0.3,
            2 if len(name_lengths) > 2 else 1,
            0.0,
        )
    # Claude says how it moves: then it should also be seen
    order = motion.run_order(parts) if shape.get("laeuft", motion.is_wanted(parts)) else None
    return {
        "teile": parts,
        **({"hinweis": overlay.hints} if overlay.hints else {}),
        **({"lauf": order} if order else {}),
        **({"achsen": axes} if any(axes) else {}),
        "blick_frei": len(shape.get("blick", [])) != 2 and not overlay.terrain,
        "schnitt": section,
        "zoom": zoom,
        "mit": along,
        "zerlegt": shape.get("zerlegt") is True,
        "blick": [view[0], min(max(view[1], -89.0), 89.0)],
        "titel": title,
        "mass": (
            max(width * scale, 8.0) + sides * column,
            max(
                height * scale + title_extra,
                7.0,
                0.0 if title_extra else len(name_lengths) / sides * 1.45,
            )
            + title,
            23,
        ),
    }


def _figure(shape: dict) -> dict:
    """A figure from a paper (papers.Papers.board_shape gives the image for it).

    punkte: a place in it in percent, it gets a frame.
    """
    image = shape.get("bild")
    if not isinstance(image, dict):
        raise BoardError(
            "abbildung geht nur mit einem Paper: zuerst `papier`, dann in text, welche, etwa "
            '"Abbildung 3"'
        )
    ratio = max(image["b"], 1) / max(image["h"], 1)
    width = min(max(math.sqrt(330 * ratio), 12), 34)  # about the same area, whether high or wide
    ready = {
        "bild": image["daten"],
        "unter": clean(image["unter"], 60),
        "mass": (width, width / ratio + 1.7, 24),
    }
    corners = [point for point in shape.get("punkte", []) if len(point) == 2]
    if len(corners) >= 2:
        xs, ys = (
            sorted(min(max(point[0] / 100, 0.0), 1.0) for point in corners[:2]),
            sorted(min(max(point[1] / 100, 0.0), 1.0) for point in corners[:2]),
        )
        if xs[1] - xs[0] > 0.01 and ys[1] - ys[0] > 0.01:
            ready["stelle"] = [round(value, 4) for value in (xs[0], ys[0], xs[1], ys[1])]
    return ready


def _code(shape: dict) -> dict:
    """Code stays as it is, with its indentation, underscores and asterisks."""
    raw = str(shape.get("text", ""))[:1600].replace("\t", "    ").strip("\n")
    raw = re.sub(r"^\s*```\w*\n|\n?```\s*$", "", raw)
    lines = (
        textwrap.dedent(
            "\n".join(
                "".join(character for character in line if character.isprintable()).rstrip()
                for line in raw.split("\n")
            )
        )
        .strip("\n")
        .split("\n")
    )
    if not any(lines):
        raise BoardError("code braucht text mit Zeilenumbrüchen")
    if len(lines) > 16:
        lines = [*lines[:15], "…"]
    lines = [line if len(line) <= 60 else line[:59] + "…" for line in lines]
    ready = {
        "zeilen": lines,
        "mass": (max(map(len, lines)) * 0.56 + 3.2, len(lines) * 1.45 + 1.1, 20),
    }
    return ready | {
        "hervor": [
            mark
            for highlight in shape.get("hervor", [])
            if (mark := which_place({"form": "code", **ready}, highlight))
        ]
    }


# form -> (shape, its text, room for the heading) -> what the stage needs for it
_PREPARE: dict[str, Callable[[dict, str, float], dict]] = {
    "formel": lambda shape, text, title: _formula(shape),
    "kasten": lambda shape, text, title: _box(shape, text),
    "matrix": lambda shape, text, title: _matrix(shape, text),
    "matrixprodukt": lambda shape, text, title: _product(shape, text),
    "graph": lambda shape, text, title: _graph(shape),
    "tabelle": lambda shape, text, title: _table(shape, title),
    "liste": lambda shape, text, title: _list(shape, title),
    "balken": lambda shape, text, title: _bars(shape, title),
    "anteile": lambda shape, text, title: _bars(shape, title),
    "zeitstrahl": lambda shape, text, title: _timeline(shape, title),
    "netz": lambda shape, text, title: _net(shape, title),
    "feld": lambda shape, text, title: _cells(shape, title),
    "skizze": lambda shape, text, title: _sketch(shape, title),
    "modell": lambda shape, text, title: _model(shape, title),
    "abbildung": lambda shape, text, title: _figure(shape),
}


def _distance(one: Sequence[float], other: Sequence[float]) -> float:
    """The gap between two boxes; negative if they overlap."""
    return max(other[0] - one[2], one[0] - other[2], other[1] - one[3], one[1] - other[3])


def in_place_of(shape: dict, old: dict, others: list, limits: Sequence[float]) -> tuple | None:
    """The box for a shape that replaces one that is up: at the same place and written in the same
    size. If it needs more room, it grows to where there is nothing (others, within limits),
    otherwise it gets smaller. None: it could no longer be read there. Lists and tables grow
    downwards, the first lines stay where they are.
    """
    old_box = (
        min(old["x"], old["x2"]),
        min(old["y"], old["y2"]),
        max(old["x"], old["x2"]),
        max(old["y"], old["y2"]),
    )
    old_width, old_height, (natural_width, natural_height, wanted_size) = (
        old_box[2] - old_box[0],
        old_box[3] - old_box[1],
        shape["mass"],
    )
    font_size = (
        min(old_width / old["mass"][0], old_height / old["mass"][1])
        if "mass" in old
        else wanted_size
    )
    width, height, has_lines = (
        natural_width * font_size,
        natural_height * font_size,
        shape["form"] in ("liste", "tabelle", "code"),
    )
    area = _hull(limits, old_box)
    # this small it surely fits: into the old box
    fits = min(old_width / width, old_height / height, 1.0)
    for scale in [scale for scale in (1.0, 0.92, 0.85, 0.78, 0.7, 0.62) if scale > fits] + [fits]:
        for anchor_x, anchor_y in sorted(
            ((anchor_x, anchor_y) for anchor_x in (0, 0.5, 1) for anchor_y in (0, 0.5, 1)),
            key=lambda box: (
                abs(box[0] - (0 if has_lines else 0.5)) + abs(box[1] - (0 if has_lines else 0.5))
            ),
        ):
            x, y = (
                old_box[0] + anchor_x * (old_width - width * scale),
                old_box[1] + anchor_y * (old_height - height * scale),
            )
            x, y = (
                min(max(x, area[0]), max(area[2] - width * scale, area[0])),
                min(max(y, area[1]), max(area[3] - height * scale, area[1])),
            )
            box = (x, y, x + width * scale, y + height * scale)
            if (
                box[2] <= area[2] + 1
                and box[3] <= area[3] + 1
                and all(
                    _distance(box, other) >= min(_distance(old_box, other), 34) - 1
                    for other in others
                )
            ):
                return tuple(map(round, box)) if font_size * scale >= 0.36 * wanted_size else None
    return None


def _hull(one: Sequence[float], other: Sequence[float]) -> tuple:
    return (
        min(one[0], other[0]),
        min(one[1], other[1]),
        max(one[2], other[2]),
        max(one[3], other[3]),
    )


def words_on(shape: Any) -> list[str]:
    """Everything written on a shape: so Morph notices that a new sentence is about it."""
    if isinstance(shape, str):
        return [shape]
    if isinstance(shape, dict):
        return [
            word
            for key, value in shape.items()
            if key
            in (
                "text",
                "name",
                "zeilen",
                "eintraege",
                "zellen",
                "werte",
                "teile",
                "gruppe",
                "kaesten",
                "kurven",
                "marken",
                "zeiger",
                "x_name",
                "y_name",
            )
            for word in words_on(value)
        ]
    return (
        [word for value in shape for word in words_on(value)]
        if isinstance(shape, (list, tuple))
        else []
    )


def which_place(shape: dict, wanted: str) -> str:
    """The place Claude means: "z2" or by its name ("Netzentgelte") as it is on the board.

    When counting it is easily one line off (the header counts too), with the name never. Empty: it
    does not exist here.
    """
    wanted = str(wanted or "")
    if not wanted or has_place(shape, wanted):
        return wanted
    kind = shape["form"]
    names = {
        "netz": lambda: [(node["id"], joined_lines(node["zeilen"])) for node in shape["kaesten"]],
        "tabelle": lambda: [
            (f"z{i}", joined_lines(entry[0])) for i, entry in enumerate(shape["zeilen"], 1)
        ],
        "liste": lambda: [
            (f"z{i}", joined_lines(entry)) for i, entry in enumerate(shape["eintraege"], 1)
        ],
        "graph": lambda: [(f"m{i}", mark["text"]) for i, mark in enumerate(shape["marken"], 1)],
        "feld": lambda: [(f"z{i}", entry) for i, entry in enumerate(shape["zellen"], 1)],
        "code": lambda: [(f"z{i}", entry.strip()) for i, entry in enumerate(shape["zeilen"], 1)],
    }.get(
        kind, lambda: [(f"z{i}", row["name"]) for i, row in enumerate(shape.get("werte") or (), 1)]
    )()
    cells = (
        [
            (f"{i},{j}", joined_lines(entry))
            for i, line in enumerate(shape["zeilen"], 1)
            for j, entry in enumerate(line, 1)
            if j > 1
        ]
        if kind == "tabelle"
        else []
    )
    wanted = " ".join(wanted.lower().split())
    exact = next((place for place, name in names if name.lower() == wanted), "") or (
        matches[0]
        if len(matches := [place for place, name in cells if name.lower() == wanted]) == 1
        else ""
    )
    return exact or next(
        (
            place
            for place, name in names
            if len(wanted) > 2
            and (
                name.lower().startswith(wanted) or wanted.startswith(name.lower()) and len(name) > 2
            )
        ),
        "",
    )


def has_place(shape: dict, place: str) -> bool:
    """Does what is to be highlighted exist?

    z2 row or entry, s1 column, 2,1 cell, diag diagonal, otherwise the id of a node.
    """
    kind, place = shape["form"], str(place)
    if kind == "netz":
        return any(node["id"] == place for node in shape["kaesten"])
    if kind == "graph":  # m1: the first marke
        return bool(re.fullmatch(r"m\d", place)) and 1 <= int(place[1:]) <= len(shape["marken"])
    if kind == "modell":
        return (
            any(
                word.lower() == place.lower()
                for part in shape["teile"]
                for word in (part["text"], *part.get("gruppe", ()))
                if word
            )
            or bool(re.fullmatch(r"z\d{1,2}", place))
            and 1 <= int(place[1:]) <= len(shape["teile"])
        )
    if not re.fullmatch(r"z\d{1,2}|s\d{1,2}|\d{1,2},\d{1,2}|diag", place):
        return False
    field = {
        "matrix": "zeilen",
        "tabelle": "zeilen",
        "liste": "eintraege",
        "balken": "werte",
        "anteile": "werte",
        "zeitstrahl": "werte",
        "feld": "zellen",
        "code": "zeilen",
    }.get(kind)
    if field is None:
        return False
    count, column_count = (
        len(shape[field]),
        len(shape[field][0]) if kind in ("matrix", "tabelle") else 0,
    )
    if place == "diag":
        return bool(kind == "matrix")
    digits_in = [int(digits) for digits in re.findall(r"\d+", place)]
    limits = (
        (count, column_count) if "," in place else (count,) if place[0] == "z" else (column_count,)
    )
    return all(1 <= one <= limit for one, limit in zip(digits_in, limits, strict=False))
