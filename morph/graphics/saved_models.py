"""3D models that were built are kept: Claude gets them back by their title, changes single parts or
shows one of them up close instead of building everything again. They are saved on the PC
(modelle.json in the data folder), exactly as Claude gave them.

Logic only. board.py checks them, the stage draws them.
"""

from __future__ import annotations

import contextlib
import copy
import difflib
import json
import math
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..overlay.board import (
    ALIASES,
    COLOURS,
    MAX_MODEL_PARTS,
    BoardError,
    clean,
    prepare_shape,
    words_on,
)
from . import motion, related_words
from .assembly import POSITION_FIELDS, assemble, built_elsewhere, replace_parts

MAX_MODELS = 60
# what belongs to the model; name, zoom and taking apart only count for the one image
KEPT = ("form", "text", "teile", "schnitt", "blick", "farbe")
_ARTICLES = re.compile(
    r"\b(?:der|die|das|den|dem|des|ein|eine|einen|einer|vom|von|the|a|an|of|modell|model|3d|in)\b"
)


def core_of(text: str) -> str:
    return re.sub(
        r"\s+", " ", _ARTICLES.sub(" ", re.sub(r"[^\w\s]", " ", str(text).lower()))
    ).strip()


def find_name(word: str, names: list[str]) -> str | None:
    """The name that is meant: the same, contained or misheard ("Brennkamer")."""
    # also "A" and "Modell", of which core_of() leaves nothing
    if (
        same := next((name for name in names if name.lower() == str(word).strip().lower()), None)
    ) is not None:
        return same
    wanted = core_of(word)
    if not wanted:
        return None
    cores = {name: core_of(name) for name in names if core_of(name)}
    for fits in (
        lambda core: core == wanted,
        lambda core: wanted in core.split() or core in wanted.split(),
        lambda core: len(wanted) > 3 and wanted in core or len(core) > 3 and core in wanted,
    ):
        if matches := [name for name, core in cores.items() if fits(core)]:
            return min(matches, key=len)
    close = difflib.get_close_matches(wanted, list(cores.values()), 1, 0.78)
    return next((name for name, core in cores.items() if close and core == close[0]), None)


def find_title(word: str, titles: list[str]) -> str | None:
    """Like find_name, for the names of saved models: also through related words ("Triebwerk" is the
    «Turbofan»), and stricter where one word is only part of the other: "Auto" is not the
    «Automat», a rocket engine not the turbofan called «Triebwerk». titles: the one used last
    comes first.
    """
    core, cores = core_of(word), {title: core_of(title) for title in titles}
    name = find_name(word, titles)
    if (
        name is None
        or name.lower() == str(word).strip().lower()
        or core == cores[name]
        or core in cores[name].split()
        or cores[name] in core.split()
    ):
        return name or related_words.find(core, cores)
    if other := related_words.find(core, cores):
        return other
    found_core, here, there = (
        cores[name],
        related_words.things_in(core),
        related_words.things_in(cores[name], True),
    )
    short, long = sorted((core, found_core), key=len)
    is_only_inside = short in long and not re.search(rf"{re.escape(short)}\w{{0,2}}\b", long)
    return (
        None
        if is_only_inside or here and there and not related_words.fits(here[0], there[0])
        else name
    )


def part_index(name: str, parts: list) -> int | None:
    """The index of a part: its text or z7 (the seventh).

    If a gear itself is called Z1, that one is meant.
    """
    name = clean(name, 32)
    if (
        same := next(
            (
                i
                for i, part in enumerate(parts)
                if name and str(part.get("text", "")).lower() == name.lower()
            ),
            None,
        )
    ) is not None:
        return same
    if (match := re.fullmatch(r"z(\d{1,2})", str(name).strip().lower())) and 1 <= int(
        match[1]
    ) <= len(parts):
        return int(match[1]) - 1
    meant = find_name(name, part_names(parts))
    return next(
        (
            i
            for i, part in enumerate(parts)
            if meant and (part.get("text") == meant or meant in part.get("gruppe", ()))
        ),
        None,
    )


def part_names(parts: list) -> list[str]:
    """Everything on a model that has a name, also what is built in more detail and consists of
    finer parts.
    """
    return list(
        dict.fromkeys(
            name for part in parts for name in (*part.get("gruppe", ()), part.get("text")) if name
        )
    )


def part_indexes(name: str, parts: list) -> list[int]:
    """Like part_index, but all parts of something that is built in more detail: "Faulturm" is then
    its container, its stirrer and its pump.
    """
    names = [group_name for part in parts for group_name in part.get("gruppe", ())]
    whole = next(
        (group_name for group_name in names if group_name.lower() == clean(name).lower()), None
    )
    if whole is None and (i := part_index(name, parts)) is not None:
        if find_name(
            name, [own_name for own_name in (parts[i].get("text"),) if own_name]
        ) or re.fullmatch(r"z\d{1,2}", str(name).strip().lower()):
            return [i]
        whole = find_name(name, parts[i].get("gruppe", ()))
    return [i for i, part in enumerate(parts) if whole and whole in part.get("gruppe", ())]


_FOLLOW_UP = re.compile(
    r"\b(?:erklär\w*|genauer|näher|versteh\w*|verstanden|(?:dies\w*|das|den|welche\w*) teil\w*|"
    r"\w*zoome\w*|zoom (?:\w+ )?(?:auf|in|an|zu[mr]?|rein|ran|raus|näher|on|into|out)|innen|"
    r"detail\w*|wie (?:geht|funktioniert) (?:das|es|er|sie)|"
    r"explain\w*|closer|(?:this|that|which) part|understand|understood|get it|inside|"
    r"how does (?:it|this|that))\b"
)


def is_about(sentence: str, title: str, names: list[str]) -> bool:
    """Is the new task probably still about the model that is up?

    Then it stays until Claude is ready.
    """
    core = core_of(sentence)
    # "Turbinen" means the Turbine, "Radio" not the Rad
    if any(
        len(name) > 2 and re.search(rf"\b{re.escape(name)}(?:e|en|er|es|ern|n|s)?\b", core)
        for name in map(core_of, [title, *names])
    ):
        return True
    # "Dreh das Triebwerk", and the Turbofan is up
    if (here := related_words.things_in(core_of(title), True)) and any(
        related_words.fits(here[0], thing) for thing in related_words.things_in(core)
    ):
        return True
    return bool(_FOLLOW_UP.search(sentence.lower())) and len(sentence.split()) <= 40


_ABOUT_BOARD = re.compile(  # words for the board itself and questions about what was just explained
    r"\b(?:tafel|zeichn\w*|skizz\w*|diagramm\w*|schaubild|kästchen|kasten|pfeile?|kreis\w*|"
    r"zeilen?|spalten?|überschrift|warum|wieso|weshalb|beispiel\w*|stimmt das|noch ?mals?|"
    r"detail\w*|genauer|ausführlicher|schöner|nicer|prettier|(?:ergänz|erweiter|beschrift|"
    r"radier)\w*|"
    r"was (?:heisst|heißt|bedeutet|meinst)|was ist (?:das|dies\w*|hier)|und (?:was|wie|wo|wer|"
    r"wenn|dann|jetzt|hier)|"
    r"board|draw\w*|sketch\w*|diagram\w*|box(?:es)?|arrows?|circles?|rows?|columns?|why|example|"
    r"again|what does|what is (?:that|this|it)|and (?:what|how|where|who|if|then|now))\b",
    re.I,
)
_CHANGES = re.compile(
    r"\b(?:änder|veränder|korrigier|ersetz|färb|füg|streich|entfern|lösch|wisch|nimm|mach|change|"
    r"add|remove|erase|delete|replace|correct|edit|make|take)\w*\b",
    re.I,
)
# "Lösch das", not "Lösch die Mail"
_ABOUT_IT = re.compile(
    r"\b(?:dazu|davon|daran|darauf|hinzu|dort|it|this|that|these|here)\b|\b(?:[Dd]as|[Ee]s|[Dd]en|"
    r"[Dd]ie|[Dd]ies\w*)\b(?!\s+(?:[a-zäöü]+\s+)?[A-ZÄÖÜ])"
)
_SOMETHING_ELSE = re.compile(
    r"^(?:bitte |jetzt |kannst du |please |can you )*(?:öffne|starte|spiel|schliess|schließ|klick|"
    r"such|google|schick|send|open|start|play|close|click|search)\w*\b",
    re.I,
)


# "Öffne Word und füg das Modell ein", "Schneid es aus und lad es hoch": what the user wants to take
# along must not be wiped away first
_COPIES = re.compile(
    r"\b(?:kopier\w*|(?:ein|hinzu)?füge?n?|(?:aus)?schneide?n?|(?:hoch)?lade?n?|"
    r"(?:ab)?speicher\w*|druck\w*|copy|paste|insert|upload|attach|cut|save|print)\b",
    re.I,
)
_SENDS = re.compile(r"\b(?:schick|send|leg|pack|häng|put|bild|foto|screenshot|picture)\w*\b", re.I)
_ON_BOARD = re.compile(
    r"\b(?:tafel|zeichnung|skizze|(?:3\W?d\W?)?mod(?:ell|el)|diagramm?|schaubild|board|drawing|"
    r"sketch)\b",
    re.I,
)


def means_board(sentence: str, shapes: list[dict]) -> bool:
    """Is the new task about what is on the board ("Und warum?", "Mach das rot", "Was ist mit der
    Hefe?")? Then it stays, and Claude adds to it. Rather leave it up once too long than wipe
    away what the user is talking about.
    """
    sentence = sentence.strip()
    if len(sentence.split()) <= 40 and (
        _COPIES.search(sentence)
        and (_ON_BOARD.search(sentence) or _ABOUT_IT.search(sentence))
        or _SENDS.search(sentence)
        and _ON_BOARD.search(sentence)
    ):
        return True
    if (
        motion.is_about(sentence, shapes)
        or _DIFFERENTLY.match(short := re.sub(r"[^\w\s]", "", sentence).lower().strip())
        or _WHERE_TO.match(short)
    ):
        return True
    if (
        len(sentence.split()) <= 40
        and not _SOMETHING_ELSE.search(sentence)
        and (
            _ABOUT_BOARD.search(sentence)
            or _CHANGES.search(sentence)
            and _ABOUT_IT.search(sentence)
        )
    ):
        return True
    return any(
        is_about(
            sentence,
            shape.get("text", ""),
            [word for word in words_on(shape) if len(core_of(word)) > 3 and len(word.split()) < 5],
        )
        for shape in shapes
    )


# "Kürzer bitte", "Einfacher": people only talk like that about what is there right now
_DIFFERENTLY = re.compile(
    r"^(?:(?:bitte|und|etwas|viel|noch|ein|bisschen|a|bit|much|das|es|it|geht|jetzt|now|please|"
    r"mal|erklär|mach|sag|say|make|explain)\s+)*(?:kürzer|länger|einfacher|knapper|leichter|"
    r"langsamer|verständlicher|deutlicher|ausführlicher|grösser|größer|kleiner|"
    r"shorter|longer|simpler|easier|slower|clearer|bigger|smaller|briefly)(?:\s+(?:bitte|please|"
    r"erklären|machen))*$"
)


# "Ganz nach unten", "Weiter nach links": if a board is up, it is probably meant
# (quick_actions.applies therefore hands the sentence to Claude)
_WHERE_TO = re.compile(
    r"^(?:(?:und|jetzt|mach|schieb|es|sie|noch|bitte|ein|bisschen|etwas|weiter|ganz|mehr|a|bit|"
    r"further|all|the|way|to)\s+)*(?:nach\s+(?:unten|oben|links|rechts)|(?:down|up|left|"
    r"right))(?:\s+(?:bitte|please))?$"
)

_EXPLAIN = re.compile(
    r"\b(?:erklär\w*|explain\w*)\b(?:\s+(?:mir|uns|bitte|mal|doch|me|us|to me|please))*", re.I
)


def asks_on(sentence: str, shapes: list[dict]) -> bool:
    """Stricter than means_board: does a new explanation go on with the same board?

    "Erklär mir das genauer" yes, "Erklär mir die Mitose" only if it is on it.
    """
    rest = _EXPLAIN.sub("", sentence).strip()
    return (
        means_board(rest, shapes)
        or rest != sentence.strip()
        and len(rest.split()) < 5
        and bool(_ABOUT_IT.search(rest))
    )


class SavedModels:
    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time) -> None:
        self.path, self.clock = path, clock
        self.entries: dict[str, dict] = {}  # title -> {"form": ..., "wann": ...}
        self._lock = threading.RLock()
        self._load()

    def titles(self) -> list[str]:
        """The ones used last come first."""
        with self._lock:
            return sorted(self.entries, key=lambda title: -self.entries[title]["wann"])

    def template(self, shape: dict) -> str | None:
        with self._lock:
            return find_title(clean(shape.get("vorlage", "")), self.titles())

    def resolve(self, shape: dict) -> tuple[dict, dict]:
        """(as it is saved, as it is shown).

        With vorlage: the saved model; a part with the same text changes the old one (what is not
        named stays), new ones are added, ohne only hides parts. With statt the teile, built on
        their own, stand in the place of the old ones. What something is attached to (an, von, nach)
        is worked out by assembly.py before it is saved.
        """
        full, name, near = copy.deepcopy(shape), None, []
        # as on the board: so it finds titles and parts again as it reads them there
        full |= {"text": clean(full["text"])} if full.get("text") else {}
        for part in full.get("teile", []):
            part |= {"text": clean(part["text"], 32)} if part.get("text") else {}
        instead = (
            [wanted_name for wanted_name in full.pop("statt", []) if wanted_name.strip()]
            if full.get("teile")
            else []
        )
        added = set(range(len(full.get("teile", []))))
        template = full.pop("vorlage", "").strip() or (
            self._with_part(instead[0]) if instead else ""
        )
        if instead and not template:
            raise BoardError(
                "modell: statt ersetzt ein Teil eines gemerkten Modells, und keines hat so ein "
                "Teil. vorlage nennen"
            )
        if (
            template
            and not instead
            and len(full.get("teile", [])) > 2
            and not full.get("ohne")
            and find_name(clean(template), self.titles()) is None
        ):
            # a whole new model, and as vorlage a name that does not exist: everything is there all
            # the same
            template = ""
        if template:
            with self._lock:
                name = find_title(clean(template), self.titles())
                if name is None:
                    raise BoardError(
                        f"modell: Kein Modell «{template[:40]}» gemerkt. "
                        + (
                            f"Es gibt: {', '.join(self.titles()[:20])}"
                            if self.entries
                            else "Bitte ganz angeben."
                        )
                    )
                old = copy.deepcopy(self.entries[name]["form"])
            parts, added = old["teile"], set()
            if (
                not instead
                and len(full.get("teile", [])) > 2
                and full.get("ohne")
                and not any(part_indexes(part.get("text", ""), parts) for part in full["teile"])
            ):
                removed = [
                    i for wanted_name in full["ohne"] for i in part_indexes(wanted_name, parts)
                ]
                # "ohne Kläranlage", and for it its tanks around 0: this is how Haiku means it when
                # something is to become more detailed
                if removed and built_elsewhere(parts, removed, full["teile"], part_indexes):
                    instead = full.pop("ohne")
            if instead:
                replaced = [part_indexes(wanted_name, parts) for wanted_name in instead]
                if not all(replaced):
                    raise BoardError(
                        "modell: statt nennt einen text, den kein Teil hat. " + _part_list(parts)
                    )
                own_names = [
                    parts[where[0]].get("text") or wanted_name
                    for wanted_name, where in zip(instead, replaced, strict=False)
                ]
                names = [
                    next(
                        (
                            group_name
                            for group_name in parts[where[0]].get("gruppe", ())
                            if core_of(wanted_name) != core_of(own_name)
                            and part_indexes(group_name, parts) == where
                        ),
                        own_name,
                    )
                    for wanted_name, where, own_name in zip(
                        instead, replaced, own_names, strict=False
                    )
                ]
                group, each = ", ".join(dict.fromkeys(names))[:60], None
                # three hands replaced by three nicer ones: each keeps its own name instead of all
                # three sharing one label
                if len(set(names)) > 1 and set(
                    meant := [find_name(part.get("text", ""), names) for part in full["teile"]]
                ) >= set(names):
                    each = (
                        {
                            wanted_name: where
                            for wanted_name, where in zip(names, replaced, strict=False)
                        },
                        meant,
                    )
                parts, added = replace_parts(
                    parts,
                    sorted({i for where in replaced for i in where}),
                    full["teile"],
                    group,
                    part_indexes,
                    each,
                )
                if not full.get("zerlegt"):  # taken apart they no longer lie together
                    if each is None:
                        full["zoom"] = full.get("zoom") or group
                    elif not full.get("zoom"):
                        near = [parts[i] for i in sorted(added)]
            for part in full.get("teile", []) if not instead else ():
                same = [
                    i
                    for i, existing in enumerate(parts)
                    if part.get("text")
                    and str(existing.get("text", "")).lower() == str(part["text"]).lower()
                ]
                if same:
                    old_part = dict(parts[same[0]])
                    # copied from the list Claude got
                    if not part.get("punkte") or _same_points(
                        part["punkte"], old_part.get("punkte", [])
                    ):
                        part.pop("punkte", None)
                    # it is meant to go there, unless Claude says again what it is attached to
                    else:
                        old_part = {
                            key: value
                            for key, value in old_part.items()
                            if key not in ("an", "seite", "von", "nach", "enden")
                        }
                    # what the user wants in another colour is recoloured: then it is really red
                    if part.get("farbe") and part["farbe"] != old_part.get("farbe"):
                        part["gewollt"] = True
                    old_kind = ALIASES.get(old_part["art"], old_part["art"])
                    new_kind = part.get("art", old_part["art"])
                    parts[same[0]] = (
                        {**old_part, **part}
                        # "kasten" and "quader" are the same: what is not named stays
                        if ALIASES.get(new_kind, new_kind) == old_kind
                        else {
                            **({"farbe": old_part["farbe"]} if "farbe" in old_part else {}),
                            **part,
                        }
                    )
                    added |= (
                        {same[0]}
                        if any(
                            old_part.get(key) != parts[same[0]].get(key) for key in POSITION_FIELDS
                        )
                        else set()
                    )
                # "Mach den Faulturm rot" if it consists of finer parts
                elif (
                    not part.get("punkte")
                    and not part.get("von")
                    and not part.get("nach")
                    and (all_of_it := part_indexes(part.get("text", ""), parts))
                ):
                    for i in all_of_it:
                        parts[i] |= {
                            key: part[key] for key in ("farbe", "glas", "ganz") if key in part
                        } | (
                            {"gewollt": True}
                            if part.get("farbe") and part["farbe"] != parts[i].get("farbe")
                            else {}
                        )
                elif part not in parts:  # the same call again after something else in it was wrong
                    added.add(len(parts))
                    parts.append(part)
            full = {
                **old,
                **{
                    key: value
                    for key, value in full.items()
                    if key != "teile" and value not in ("", None)
                },
                "teile": parts,
            }
        if len(full.get("teile", [])) > MAX_MODEL_PARTS:  # only the first ones would be drawn
            raise BoardError(
                f"modell: höchstens {MAX_MODEL_PARTS} teile, das wären {len(full['teile'])}. Als "
                f"eigenes Modell mit neuem text und ohne, oder nur den Ausschnitt genauer bauen"
            )
        assemble(full.get("teile", []), added, part_indexes, not instead)
        if name is not None and (
            doubled := [
                i
                for i in added
                if not full["teile"][i].get("text")
                and any(
                    full["teile"][i] == part
                    for j, part in enumerate(full["teile"])
                    if j not in added
                )
            ]
        ):
            full["teile"] = [part for i, part in enumerate(full["teile"]) if i not in doubled]
        # the same part again under another name: "Stunden" and "Stundenzeiger"
        if full.get("teile"):
            full["teile"], is_called = motion.without_duplicates(full["teile"])

            def current_name(given: object) -> object:
                return is_called.get(str(given).strip().lower(), given)

            full |= {
                key: [current_name(wanted_name) for wanted_name in full[key]]
                if isinstance(full[key], list)
                else current_name(full[key])
                for key in ("zoom", "ohne", "hervor")
                if full.get(key)
            }
        if full.get("schnitt") == "keiner":
            full["schnitt"] = ""
        if any(
            part.get("umschliesst") and not part.get("punkte") for part in full.get("teile", ())
        ):
            raise BoardError(
                "modell: umschliesst nennt einen text, den kein Teil hat. "
                + _part_list(full["teile"])
            )
        # only if Claude says so in this call, not every time the model comes back
        shown = {**full, "laeuft": motion.is_wanted(shape.get("teile", []))}
        if full.get("ohne"):
            hidden = [
                part_indexes(wanted_name, full.get("teile", [])) for wanted_name in full["ohne"]
            ]
            if not all(hidden):
                raise BoardError(
                    "modell: ohne nennt einen text, den kein Teil hat. "
                    + _part_list(full.get("teile", []))
                )
            shown["teile"] = [
                part
                for i, part in enumerate(full["teile"])
                if not any(i in where for where in hidden)
            ]
            # "Elektromotor ohne Gehäuse" is a model of its own and has none
            if name is not None and full.get("text", name).lower() != name.lower():
                full["teile"] = copy.deepcopy(shown["teile"])
        if full.get("zoom"):
            indexes = part_indexes(full["zoom"], shown.get("teile", []))
            if not indexes:
                raise BoardError(
                    "modell: zoom nennt einen text, den kein Teil hat. "
                    + _part_list(shown.get("teile", []))
                )
            shown |= {
                "zoom": indexes[0] + 1,
                "mit": [wanted_name + 1 for wanted_name in indexes[1:]],
            }
        # towards all that are new
        elif indexes := [
            i
            for i, part in enumerate(shown.get("teile", []), 1)
            if any(part is newcomer for newcomer in near)
        ]:
            shown |= {"zoom": indexes[0], "mit": indexes[1:]}
        return full, shown

    def _with_part(self, wanted_name: str) -> str:
        """The model used last that has such a part: in case Claude forgot to name the vorlage."""
        with self._lock:
            return next(
                (
                    title
                    for title in self.titles()
                    if part_indexes(wanted_name, self.entries[title]["form"]["teile"])
                ),
                "",
            )

    def remember(self, full: dict) -> str:
        """Under its title, a later version replaces the earlier one.

        "" without a title or for a single body.
        """
        title = re.sub(r"\s+", " ", str(full.get("text", ""))).strip()[:60]
        if not title or len(full.get("teile", [])) < 2:
            return ""
        with self._lock:
            for saved_title in [
                saved_title for saved_title in self.entries if saved_title.lower() == title.lower()
            ]:
                del self.entries[saved_title]
            self.entries[title] = {
                "form": {key: copy.deepcopy(full[key]) for key in KEPT if key in full},
                "wann": self.clock(),
            }
            for saved_title in self.titles()[MAX_MODELS:]:
                del self.entries[saved_title]
            self._save()
        return title

    def text(self) -> str:
        """For Claude, with every task."""
        with self._lock:
            if not self.entries:
                return ""
            lines = [
                title
                + (
                    f" ({', '.join(part_names(self.entries[title]['form']['teile']))[:160]})"
                    if n < 4
                    else ""
                )
                for n, title in enumerate(self.titles()[:12])
            ]
        return "Gemerkte 3D-Modelle (modell mit vorlage): " + "; ".join(lines)

    # -- file -------------------------------------------------------------------------------------
    def _load(self) -> None:
        if self.path is None or not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.entries = {
                str(title)[:60]: usable
                for title, entry in raw.items()
                if (usable := _usable(entry))
            }
            self.entries = {title: self.entries[title] for title in self.titles()[:MAX_MODELS]}
        # damaged: begin afresh, the old file stays next to it
        except (OSError, ValueError, AttributeError, RecursionError):
            self.entries = {}
            with contextlib.suppress(OSError):
                os.replace(self.path, self.path.with_suffix(".defekt.json"))

    def _save(self) -> None:
        if self.path is None:
            return
        # disk full or blocked: the model is on the board all the same
        with contextlib.suppress(OSError):
            new = self.path.with_suffix(".neu")
            new.write_text(json.dumps(self.entries, ensure_ascii=False), encoding="utf-8")
            os.replace(new, self.path)


def _usable(entry: Any) -> dict | None:
    """An entry from the file, reduced to what belongs to the model; None if it cannot be drawn.

    Otherwise every later task would fail because of a spoilt one, or it would take the others down
    with it.
    """
    try:
        shape, used_at = (
            {key: entry["form"][key] for key in KEPT if key in entry["form"]},
            float(entry["wann"]),
        )
        if (
            shape["form"] != "modell"
            or not 2 <= len(shape["teile"]) <= MAX_MODEL_PARTS
            or not all(
                isinstance(name, str)
                for part in shape["teile"]
                for name in (part.get("text", ""), *part.get("gruppe", ()))
            )
            or not isinstance(shape.get("text", ""), str)
        ):
            return None
        for item in (shape, *shape["teile"]):
            if "farbe" in item and item["farbe"] not in COLOURS:
                del item["farbe"]
        prepare_shape(shape)
        # what was saved twice in the past
        shape["teile"] = motion.without_duplicates(shape["teile"])[0]
        return {"form": shape, "wann": used_at if math.isfinite(used_at) else 0.0}
    except (BoardError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return None


def _same_points(these: list, those: list) -> bool:
    return len(these) == len(those) and all(
        abs(x - y) <= 0.051
        for one, other in zip(these, those, strict=False)
        for x, y in zip([*one, 0][:3], [*other, 0][:3], strict=False)
    )


def _part_list(parts: list) -> str:
    return "Teile: " + (", ".join(part_names(parts)) or "keines beschriftet")


def describe_parts(parts: list, at_most: int = 100_000) -> str:
    """The parts with their measures, short: so Claude can go on building a model that is no longer
    in the conversation. If it gets longer than at_most characters, only the names of the rest
    are left.
    """

    def as_number(value: float) -> str:
        return f"{round(float(value), 1):g}"

    found: list[str] = []
    for i, part in enumerate(parts, 1):
        # beside a surface in Claude's numbers, not in those of the image
        part = {**part, **part.get("selbst", {})}
        measures = [
            f"{key} {as_number(part[key])}"
            for key in ("r", "r2", "innen", "dicke", "mal", "anzahl", "winkel")
            if part.get(key)
        ]
        if part.get("schritt"):
            measures.append("schritt " + " ".join(map(as_number, part["schritt"])))
        if part.get("um"):
            measures.append(
                "um "
                + " ".join("[" + " ".join(map(as_number, point)) + "]" for point in part["um"])
            )
        measures += [f"lauf {part['lauf']}"] if part.get("lauf") else []
        measures += [f"tempo {as_number(part['tempo'])}"] if part.get("tempo") else []
        measures += ([part["farbe"]] if "farbe" in part else []) + [
            key for key in ("glas", "ganz") if part.get(key)
        ]
        if part.get("profil"):
            measures.append(
                "profil "
                + " ".join(
                    f"{as_number(point[0] * 100)}%:{as_number(point[1])}"
                    for point in part["profil"][:6]
                )
            )
        if part.get("ausdruck"):
            measures.insert(0, f"ausdruck {part['ausdruck']}")
        points = (
            [
                " ".join(f"{float(value):.4g}" for value in point)
                for point in part.get("eben") or part["punkte"]
            ]
            if part.get("eben") or part.get("selbst")
            else [" ".join(map(as_number, point)) for point in part.get("punkte", [])]
        )
        measures += (
            [
                " ".join(
                    f"{key} {part[key]}" for key in ("an", "seite", "von", "nach") if part.get(key)
                )
            ]
            if any(part.get(key) for key in ("an", "von", "nach"))
            else []
        )
        measures = (
            [f"umschliesst {', '.join(map(str, part['umschliesst']))}"]
            if part.get("umschliesst")
            else measures
        )
        measures += [f"Teil von {part['gruppe'][-1]}"] if part.get("gruppe") else []
        line = (
            f"z{i} {part.get('text') or '(ohne Namen)'}: {part['art']} "
            f"[{'] ['.join(points[:4])}{' ...' if len(points) > 4 else ''}]"
            + (", " + ", ".join(measures) if measures else "")
        )
        if sum(len(earlier_line) + 2 for earlier_line in found) + len(line) > at_most:
            return (
                "; ".join(found)
                + "; ausserdem "
                + ", ".join(
                    f"z{number} {other['text']}"
                    for number, other in enumerate(parts[i - 1 :], i)
                    if other.get("text")
                )
            )
        found.append(line)
    return "; ".join(found)
