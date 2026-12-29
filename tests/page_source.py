"""Reads the JavaScript of the pages without running it: what an object literal has as names."""

import re
from pathlib import Path

WEB = Path(__file__).resolve().parent.parent / "dirigent" / "web"
# After one of these a slash begins a pattern, otherwise it divides
BEFORE_PATTERN = "(,=:[!&|?{};+\n"


def _end_of_text(code: str, start: int) -> int:
    """Behind a string, a template or a pattern that begins at start."""
    mark, i, in_class = code[start], start + 1, False
    while i < len(code):
        if code[i] == "\\":
            i += 1
        elif mark == "`" and code.startswith("${", i):
            i = _end_of_block(code, i + 1) - 1
        elif mark == "/" and code[i] in "[]":
            in_class = code[i] == "["
        elif code[i] == mark and not in_class:
            return i + 1
        i += 1
    raise ValueError(f"no end for {code[start : start + 40]!r}")


def _next(code: str, i: int) -> int:
    """The place after what begins at i: a comment, a text, a pattern or one character."""
    if code.startswith("//", i):
        return code.index("\n", i)
    if code.startswith("/*", i):
        return code.index("*/", i) + 2
    if code[i] in "'\"`":
        return _end_of_text(code, i)
    if code[i] == "/" and (code[:i].rstrip(" ")[-1:] or "\n") in BEFORE_PATTERN:
        return _end_of_text(code, i)
    return i + 1


def _end_of_block(code: str, start: int) -> int:
    """Behind the bracket that closes the one at start."""
    depth, i = 0, start
    while i < len(code):
        depth += (code[i] in "{([") - (code[i] in "})]")
        if depth == 0:
            return i + 1
        i = _next(code, i)
    raise ValueError(f"no end for {code[start : start + 40]!r}")


def _with_function(code: str, member: str) -> str:
    """The source of a member; if it only hands on to a function of the same file, that one too."""
    named = re.search(r"(\w+)(?:\(d\))?\s*$", member)
    function = named and re.search(rf"\bfunction {named[1]}\([^)]*\) (?={{)", code)
    if not function:
        return member
    return member + code[function.start() : _end_of_block(code, function.end())]


def members(code: str, opening: str) -> dict[str, str]:
    """name -> its source, for every name directly in the object that begins with opening.

    Both ways to write a member count: ``name: what`` and only ``name``.
    """
    start = code.index(opening) + len(opening) - 1
    end, found, i, name, begin = _end_of_block(code, start) - 1, {}, start + 1, "", 0
    while i < end:
        at_name = re.compile(r"\s*(?:async )?([A-Za-z_]\w*)\s*(?=[:(,}])").match(code, i)
        if not name and at_name:
            name, begin, i = at_name[1], i, at_name.end()
        elif code[i] in "{([":
            i = _end_of_block(code, i)
        elif code[i] == ",":
            found[name], name, i = _with_function(code, code[begin:i]), "", i + 1
        else:
            i = _next(code, i)
    if name:
        found[name] = _with_function(code, code[begin:end])
    return found


def handler_at(code: str, start: int) -> str:
    """The source of the arrow function that begins at start: its block, otherwise up to the end of
    the statement.
    """
    arrow = re.compile(r"\s*\(?[^()=\n]*\)? => (?={)").match(code, start)
    if arrow:
        return code[start : _end_of_block(code, arrow.end())]
    i = start
    while code[i] not in ";\n)":
        i = _end_of_block(code, i) if code[i] in "{([" else _next(code, i)
    return _with_function(code, code[start:i])


def scripts(folder: str = "") -> dict[str, str]:
    return {p.name: p.read_text(encoding="utf-8") for p in sorted((WEB / folder).glob("*.js"))}


def flat(code: str) -> str:
    """Page code on one line, so that a quote is found wherever the formatter breaks lines."""
    code = " ".join(code.split())
    code = re.sub(r",(?= [)\]}])", "", code)
    code = re.sub(r"(?<=[(\[]) | (?=[)\]])", "", code)
    return re.sub(r" (?=\??\.[A-Za-z_])", "", code)


def read_page(name: str) -> str:
    return flat((WEB / name).read_text(encoding="utf-8"))
