"""A broken or old einstellungen.toml does not stop Morph: whatever can be read counts. For every
other line the default from settings_catalog.py applies, and Morph says which line it is.

This never makes anything less strict. What allows Morph more or costs more is marked in
settings_catalog.py (raises, allows_more):
- Such a value never counts from an unreadable line, even if it seems clear what was meant. Of a
  number the stricter one counts, the one in the line or the default.
- If something is there twice, the stricter one counts.
- If the file cannot be read as a whole, the private addition (configuration.PRIVATE_FILE) does not
  fill in anything less strict either: the broken line may have been the stricter one.
- A misspelled name (kartn = "immer") counts as the line that was meant.
- A misspelled or lost header ([koste], or je_tag suddenly under [gehirn]): what is below it counts
  for the section that was meant. TOML itself sees no error there, and the user's limits would
  silently fall back to the default.
- If a required section is missing altogether, nobody knows what was in it: the strictest value
  applies everywhere, and Morph says so. Everything else is understood as in the app: "hell" without
  quotation marks becomes hell.

regeln.toml does not belong here. It contains the user's own blocks: if one cannot be read, nobody
knows what it blocked, and Morph does not start, as before.
"""

from __future__ import annotations

import copy
import difflib
import re
import tomllib
from collections.abc import Iterable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .settings_catalog import Setting

HEADER = re.compile(r"\s*\[*\s*[\"']?([A-Za-z_][\w-]*)")
# what a header looks like, even with a bracket missing at the front or back
HEADER_LINE = re.compile(r"\s*(?:\[|[\w-]+\s*\])")
NAME_LINE = re.compile(r"\s*[\"']?([\w-]+)[\"']?\s*=(.*)", re.S)
UNKNOWN = "?"  # prefix of the name of a section whose header cannot be read; followed by its line
NUMBER = re.compile(r"-?\d+(?:[.,]\d+)?")
# Here the default is already the more permissive value: whoever changed the line wanted Morph to
# hear or show less
STRICTER = {"ohr.immer_zuhoeren": False, "gehirn.vorausdenken": False, "gehirn.vorab_bild": False}


@dataclass(frozen=True)
class Finding:
    """A place where something else applies than what is written.

    line 0: it is missing. is_loud: Morph tells the user, otherwise it is only in the log.
    """

    line: int
    sentence: str
    is_loud: bool = True


def _all_settings() -> dict:
    from .settings_catalog import SETTINGS_BY_ID

    return SETTINGS_BY_ID


def _as_toml(value: Any) -> str:
    """The value as it would be written in the file."""
    return (
        ("true" if value else "false")
        if isinstance(value, bool)
        else f'"{value}"'
        if isinstance(value, str)
        else str(value).replace("'", '"')
    )


def default_for(setting: Setting) -> Any:
    """What applies if nothing usable is there."""
    from .configuration import DEFAULT_LANGUAGE

    return (
        DEFAULT_LANGUAGE
        if setting.id == "ohr.sprache"
        else STRICTER[setting.id]
        if setting.id in STRICTER
        else copy.copy(setting.default)
    )


def stricter(setting: Setting, first: Any, second: Any) -> Any:
    """The one of the two values that allows less."""
    if setting.raises:
        try:
            return (min if setting.raises == "hoch" else max)(first, second, key=float)
        except (TypeError, ValueError):  # "auto"
            return copy.copy(setting.default)
    loose = [choice.value for choice in setting.choices if choice.allows_more]
    return second if first in loose or setting.id in STRICTER and second is False else first


def replacement(setting: Setting, written: str) -> Any:
    """What applies instead of a line that cannot be read or has the wrong value.

    written: what is behind the equals sign.
    """
    from .settings_catalog import InvalidValueError, parse_value

    written = written.strip()
    word = (
        match[1] if (match := re.match(r"[\"']([^\"'#]*)", written)) else written.partition("#")[0]
    ).strip()
    if setting.kind == "zahl" and setting.raises:
        if (found := NUMBER.search(word)) is None:
            return setting.default
        low, high = setting.limits
        number = min(max(float(found[0].replace(",", ".")), low), high)
        kind: Any = type(setting.default)
        return kind(stricter(setting, number, setting.default))
    try:
        meant = parse_value(setting, word) if word else None
    except (InvalidValueError, ValueError):
        meant = None
    return (
        default_for(setting)
        if meant is None
        or setting.raises
        or any(choice.allows_more and choice.value == meant for choice in setting.choices)
        else meant
    )


def fits(setting: Setting, value: Any, whole_only: bool = False) -> bool:
    """Does the value have the type that belongs there?

    whole_only: only whole numbers. Unknown names (a newer model) are not an error: whoever reads
    them deals with that.
    """
    is_number = (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value == value
        and abs(value) != float("inf")
    )
    if setting.kind == "schalter":
        return isinstance(value, bool)
    if setting.kind == "zahl":
        if isinstance(setting.default, str):
            return is_number or isinstance(value, str) and bool(NUMBER.fullmatch(value.strip()))
        return (
            is_number
            and (value > 0 or setting.table != "kosten")
            and (not whole_only or value == int(value))
        )
    if setting.kind == "taste":
        from ..desktop.windows import POLL_CODES
        from .settings_catalog import KEYS

        return isinstance(value, str) and (value in KEYS or value in POLL_CODES)
    if setting.kind == "liste":
        return isinstance(value, list)
    return (
        isinstance(value, str)
        or is_number
        and (
            setting.id in ("schwarm.je_helfer", "augen.bildschirm")
            or not isinstance(setting.default, str)
        )
    )


def _finding(
    what: str, line: int = 0, is_loud: bool = True, takes_effect: tuple = (), **details: Any
) -> Finding:
    from .texts import T

    sentence = T(f"kon.konfig.{what}", **details) + (
        " " + T("kon.konfig.gilt", wert=_as_toml(takes_effect[0])) if takes_effect else ""
    )
    return Finding(
        line,
        (
            T("kon.konfig.zeile", datei="einstellungen.toml", zeile=line)
            if line
            else "einstellungen.toml"
        )
        + ": "
        + sentence,
        is_loud,
    )


def _reason(error: Exception) -> str:
    return re.sub(r"\s*\(at [^)]*\)$", "", str(error))


def _is_open(written: str) -> bool:
    """Does the value go beyond the end of the line (a list, a long text)?"""
    written = written.lstrip()
    return written.startswith(("[", "{", '"""', "'''"))


def read_piecewise(text: str, is_unclear: bool = False) -> tuple[dict, list[Finding]]:
    """Reads statement by statement instead of all at once: (what applies, the findings).

    Lines below a header nobody can read only count if it is clear where they belong
    (_repair_sections). is_unclear: something is missing even without a finding, and nobody knows
    what it was.
    """
    raw: dict[str, Any] = {}
    findings: list[Finding] = []
    seen_at: dict[Any, int] = {}
    lines = text.split("\n")
    sections = _sections()
    section, header_line, is_valid, index = f"{UNKNOWN}0", 0, True, 0

    def put(name: str, value: Any) -> None:
        content, setting = raw.setdefault(section, {}), _all_settings().get(f"{section}.{name}")
        # the header is only a guess
        if not is_valid and setting is not None and setting.grants_rights:
            value = stricter(setting, value, default_for(setting))
        if name not in content:
            content[name] = value
        elif setting is not None and (setting.grants_rights or setting.id in STRICTER):
            content[name] = stricter(setting, content[name], value)

    def parse(start: int, end: int) -> dict | None:
        try:
            return tomllib.loads("\n".join(lines[start:end]))
        except tomllib.TOMLDecodeError:
            return None

    while index < len(lines):
        line, number, start = lines[index], index + 1, index
        index += 1
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = NAME_LINE.match(line)
        if match is None and (
            HEADER_LINE.match(line) or line.partition("#")[0].strip() in sections
        ):
            name, is_valid = (
                header_match[1] if (header_match := HEADER.match(line)) else "",
                parse(start, index) is not None,
            )
            if not is_valid:
                findings.append(_finding("unlesbar", number, grund=_line_error(line)))
            section, header_line = (
                name
                if is_valid or name in sections
                else _similar_section(name, sections) or f"{UNKNOWN}{number}",
                number,
            )
            if is_valid and section in seen_at:
                findings.append(_finding("doppelt", number, teil=section, oben=seen_at[section]))
            seen_at.setdefault(section, number)
            raw.setdefault(section, {})
            continue
        parsed = parse(start, index)
        if parsed is None and match is not None and _is_open(match[2]):
            end = index
            while (
                parsed is None
                and end < len(lines)
                and not NAME_LINE.match(lines[end])
                and not _is_valid_header(lines[end])
            ):
                end += 1
                parsed = parse(start, end)
            # including the rest of a list that never closes: it is not an error of its own
            index = end
        if parsed is not None:
            for name, value in parsed.items():
                is_duplicate, seen_at[(section, name)] = (
                    seen_at.get((section, name), 0) > header_line,
                    number,
                )
                put(name, value)
                if is_duplicate:
                    findings.append(_finding("zweimal", number, takes_effect=(raw[section][name],)))
            continue
        word = (
            match[1]
            if match
            else word_match[1]
            if (word_match := re.match(r"\s*([\w-]+)", line))
            else ""
        )
        if (setting := _all_settings().get(f"{section}.{word}")) is None:
            findings.append(_finding("unlesbar", number, grund=_line_error(line)))
        else:
            seen_at[(section, word)] = number
            put(word, replacement(setting, match[2] if match else line.strip()[len(word) :]))
            findings.append(
                _finding(
                    "unlesbar", number, takes_effect=(raw[section][word],), grund=_line_error(line)
                )
            )
    # above the first header, as in a valid file
    for name, value in raw.pop(f"{UNKNOWN}0", {}).items():
        raw.setdefault(name, value)
    findings += _repair_sections(raw, text) + _repair_typos(raw, text)
    if is_unclear or findings:
        _fill_strictly(raw)
    if not raw.get("ohr", {}).get("sprache") and (
        match := re.search(r"""(?m)^[ \t]*sprache[ \t]*=[ \t]*["']?[ \t]*([A-Za-z-]+)""", text)
    ):
        # even without a header above it: otherwise it would speak the wrong language just when it
        # has something to report
        raw.setdefault("ohr", {})["sprache"] = match[1]
    return raw, findings


def _sections() -> set[str]:
    from .settings_catalog import NOT_SETTINGS

    return {setting.table for setting in _all_settings().values()} | {
        name for name in NOT_SETTINGS if "." not in name
    }


def _knows(section: str, name: str) -> bool:
    from .settings_catalog import NOT_SETTINGS

    return f"{section}.{name}" in _all_settings() or f"{section}.{name}" in NOT_SETTINGS


def _similar_section(name: str, sections: set[str]) -> str:
    """The section a header means, judging by its name: [Kosten], [koste]. Empty: none."""
    lowered = name.strip().lower()
    return (
        lowered
        if lowered in sections
        else next(iter(difflib.get_close_matches(lowered, sections, 1, 0.75)), "")
    )


def _home_of(names: Iterable[str]) -> str:
    """The section these names belong to: the one that knows most of them.

    Empty: none, or it is ambiguous (modell exists in three).
    """
    scores = sorted(
        ((sum(_knows(section, name) for name in names), section) for section in _sections()),
        reverse=True,
    )
    return scores[0][1] if scores[0][0] and scores[0][0] > scores[1][0] else ""


def _fill_strictly(raw: dict) -> None:
    """Something was lost and nobody knows what it was: whatever is missing gets the value that
    allows least. That way the private addition does not fill in anything less strict either.
    """
    for setting in _all_settings().values():
        if setting.grants_rights or setting.id in STRICTER:
            raw.setdefault(setting.table, {}).setdefault(setting.key, default_for(setting))


def _line_of(text: str, section: str, name: str) -> int:
    """The line of this value, even if the header above it is wrong; otherwise 0."""
    from .configuration import line_of

    return (
        line_of(text, section, name)
        if line_of(text, section)
        else next(
            (
                number
                for number, line in enumerate(text.split("\n"), 1)
                if (match := NAME_LINE.match(line)) and match[1] == name
            ),
            0,
        )
    )


def _repair_sections(raw: dict, text: str) -> list[Finding]:
    """A misspelled or lost header.

    What is below it moves to the section that was meant, but never anything that would allow more
    than the default: the header is only a guess.
    """
    from .configuration import line_of

    findings, sections = [], _sections()

    def move_to(names: dict, target: str) -> None:
        content = raw.setdefault(target, {})
        for name, value in names.items():
            setting = _all_settings().get(f"{target}.{name}")
            if setting is not None and setting.grants_rights:
                content[name] = stricter(
                    setting,
                    value
                    if fits(setting, value)
                    else replacement(setting, value if isinstance(value, str) else _as_toml(value)),
                    content.get(name, default_for(setting)),
                )
            elif setting is not None and setting.id in STRICTER and value is False:
                content[name] = False
            else:
                content.setdefault(name, value)

    # [[kosten]]: a list of sections for TOML
    for section in [
        section_name
        for section_name, table_content in raw.items()
        if isinstance(table_content, list)
        and table_content
        and all(isinstance(part, dict) for part in table_content)
    ]:
        parts = raw.pop(section)
        raw[f"[{section}]"] = {
            key: table_content for part in parts for key, table_content in part.items()
        }
    # a header that does not exist
    for section in [
        section_name
        for section_name, table_content in raw.items()
        if isinstance(table_content, dict) and section_name not in sections
    ]:
        names, is_guessed = raw.pop(section), section.startswith(UNKNOWN)
        if target := "" if is_guessed else _similar_section(section.strip("[]"), sections):
            sounds_like_it = len(names) > 1 and not any(_knows(target, key) for key in names)
            if sounds_like_it and _home_of(names):
                target = ""
        if target := target or _home_of(names):
            move_to(names, target)
        if not is_guessed:  # otherwise the line has already been reported
            number = _header_line(text, section)
            findings.append(
                _finding("abschnitt", number, gemeint=target)
                if target
                else _finding("abschnitt_fremd", number, is_loud=False, teil=section)
            )
    foreign = {
        "": {
            key: table_content
            for key, table_content in raw.items()
            if not isinstance(table_content, dict)
        }
    } | {
        section_name: {
            key: table_content
            for key, table_content in raw[section_name].items()
            if not _knows(section_name, key)
        }
        for section_name in raw
        if section_name in sections
        and section_name != "seiten"
        and isinstance(raw[section_name], dict)
    }
    # lines that belong to another section: the header above them was lost
    for section, names in foreign.items():
        while names and (target := _home_of(names)):
            moved = {key: names.pop(key) for key in list(names) if _knows(target, key)}
            new = {
                key: table_content
                for key, table_content in moved.items()
                if key not in raw.get(target, {})
                or (setting := _all_settings().get(f"{target}.{key}")) is not None
                and (setting.grants_rights or setting.id in STRICTER)
            }
            if new:
                move_to(new, target)
                findings.append(
                    _finding(
                        "abschnitt_fehlt",
                        min(_line_of(text, section, key) for key in new),
                        name=next(iter(new)),
                        gemeint=target,
                    )
                )
            for key in moved:
                (raw if not section else raw[section]).pop(key, None)
    from .configuration import REQUIRED

    # the stricter value may have been right there
    if text.strip() and (
        lost := [
            section_name
            for section_name in REQUIRED
            if not isinstance(raw.get(section_name), dict)
            or not raw[section_name]
            and not line_of(text, section_name)
        ]
    ):
        _fill_strictly(raw)
        findings.append(
            _finding(
                "abschnitt_weg", 0, teile=", ".join(f"[{section_name}]" for section_name in lost)
            )
        )
    return findings


def actual_header(text: str, section: str) -> str:
    """What the header of this section really looks like in the file, even if misspelled.

    That way the app changes the line that is there instead of adding a second one below.
    """
    from .configuration import line_of

    names = (
        []
        if line_of(text, section)
        else [
            match[1].strip()
            for match in re.finditer(r"(?m)^[ \t]*\[([^\[\]\n]+)\][ \t]*(?:#.*)?$", text)
        ]
    )
    return next(
        (
            header
            for header in names
            if header not in _sections() and _similar_section(header, _sections()) == section
        ),
        section,
    )


def _header_line(text: str, section: str) -> int:
    """Where this non-existent header is."""
    from .configuration import line_of

    return line_of(text, section) or next(
        (
            number
            for number, line in enumerate(text.split("\n"), 1)
            if HEADER_LINE.match(line)
            and (match := HEADER.match(line))
            and match[1] == section.strip("[]")
        ),
        0,
    )


def _repair_typos(raw: dict, text: str) -> list[Finding]:
    """A name that does not exist in this section but is very similar to one that is missing: then
    the line counts for that one.
    """
    from .settings_catalog import undocumented

    findings = []
    for id_ in undocumented(raw):
        section, _, name = id_.partition(".")
        free = [
            setting.key
            for setting in _all_settings().values()
            if setting.table == section and setting.key not in raw[section]
        ]
        if matches := difflib.get_close_matches(
            name.lower(), free, 1, 0.8 if len(name) > 3 else 0.66
        ):
            setting = _all_settings()[f"{section}.{matches[0]}"]
            value = raw[section][name]
            raw[section][matches[0]] = effective = replacement(
                setting, value if isinstance(value, str) else _as_toml(value)
            )
            findings.append(
                _finding(
                    "vertippt",
                    _line_of(text, section, name),
                    takes_effect=(effective,),
                    teil=section,
                    name=name,
                    gemeint=matches[0],
                )
            )
    return findings


def _is_valid_header(line: str) -> bool:
    try:
        return line.lstrip().startswith("[") and bool(tomllib.loads(line))
    except tomllib.TOMLDecodeError:
        return False


def _line_error(line: str) -> str:
    try:
        tomllib.loads(line)
    except tomllib.TOMLDecodeError as error:
        return _reason(error)
    return "?"


def decode(content: bytes) -> tuple[str, int]:
    """(text, the first line that is not UTF-8, otherwise 0).

    Some editors write "Unicode" or the old Windows encoding: both can be read.
    """
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return content.decode("utf-16", errors="replace").replace("\r\n", "\n"), 1
    try:
        return content.decode("utf-8-sig").replace("\r\n", "\n"), 0
    except UnicodeDecodeError as error:
        return content.decode("cp1252", errors="replace").replace("\r\n", "\n"), content[
            : error.start
        ].count(b"\n") + 1


def read(content: bytes) -> tuple[dict, list[Finding], str]:
    """einstellungen.toml as (what applies, findings, text). A valid file takes the short way."""
    text, bad_line = decode(content)
    findings = [_finding("kodierung", bad_line, is_loud=False)] if bad_line else []
    if not text.strip():
        return read_piecewise("", is_unclear=True)[0], [_finding("leer", 1)], text
    try:
        raw = tomllib.loads(text)
        return raw, findings + _repair_sections(raw, text) + _repair_typos(raw, text), text
    except tomllib.TOMLDecodeError:
        raw, more = read_piecewise(text)
        return raw, findings + more, text


def check(raw: dict, text: str, required: dict) -> list[Finding]:
    """Afterwards, with the private addition: does every value have the right type, and is
    everything there that has to be (required: {section: {name: type}})? Changes raw in place.
    """
    from .configuration import line_of
    from .texts import T

    kind_name = lambda entry: T(f"kon.konfig.art.{type(entry).__name__}")  # noqa: E731
    findings = []
    # a value above the first header
    for section in [
        section_name for section_name, entry in raw.items() if not isinstance(entry, dict)
    ]:
        raw[section] = {}
    for setting in _all_settings().values():
        content = raw.get(setting.table, {})
        if setting.key in content:
            value = content[setting.key]
            wanted_type = required.get(setting.table, {}).get(setting.key)
            if fits(setting, value, wanted_type is int):
                if wanted_type in (int, float):
                    content[setting.key] = wanted_type(value)
                continue
            content[setting.key] = new = replacement(
                setting, value if isinstance(value, str) else _as_toml(value)
            )
            number = _line_of(text, setting.table, setting.key) or line_of(text, setting.table)
            is_cost = (
                setting.table == "kosten"
                and isinstance(value, (int, float))
                and not isinstance(value, bool)
            )
            findings.append(
                _finding(
                    "kosten" if is_cost else "wert_falsch",
                    number,
                    takes_effect=(new,),
                    teil=setting.table,
                    name=setting.key,
                    art=kind_name(setting.default),
                )
            )
        elif setting.key in required.get(setting.table, ()):
            raw.setdefault(setting.table, {})[setting.key] = new = default_for(setting)
            # 0: the header is wrong or missing, and that has already been reported
            number = line_of(text, setting.table)
            findings.append(
                _finding(
                    "wert_fehlt",
                    number,
                    is_loud=bool(number),
                    takes_effect=(new,),
                    teil=setting.table,
                    name=setting.key,
                    art=kind_name(setting.default),
                )
            )
    for name in [
        key
        for key, entry in raw["kosten"].items()
        if not isinstance(entry, (int, float)) or isinstance(entry, bool)
    ]:
        del raw["kosten"][name]
    raw["seiten"] = {
        key: entry for key, entry in raw.get("seiten", {}).items() if isinstance(entry, str)
    }
    return findings


def still_takes_effect(before: str, after: str, table: str, key: str, value: str) -> bool:
    """The file was already broken before this change: may the new text be written anyway?

    Yes, if the value really applies afterwards and no error is added. Often it is exactly the line
    that was wrong.
    """
    try:
        tomllib.loads(before)
        return False
    except tomllib.TOMLDecodeError:
        pass
    raw, findings = read_piecewise(after)
    return raw.get(table, {}).get(key) == tomllib.loads(f"x = {value}")["x"] and len(
        findings
    ) <= len(read_piecewise(before)[1])
