"""The program and its pages speak the same language.

Python sends messages to the stage (web/*.js) and to the window of the app (web/app/*.js), and both
answer. Neither side checks the names of the other: a message that only one side renamed would
simply be ignored. So every name is looked for on the other side here.
"""

import ast
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from page_source import WEB, flat, handler_at, members, scripts  # noqa: E402

PROGRAM = WEB.parent
TREES = {p.name: ast.parse(p.read_text(encoding="utf-8")) for p in sorted(PROGRAM.rglob("*.py"))}
STAGE, APP = scripts() | scripts("sammelkarte"), scripts("app")
# The program of the stage does this itself and does not hand it on to the page
NOT_FOR_THE_PAGE = {"zeigen"}
# These fields are put in where the kind of the message is not named
FILLED_IN_ELSEWHERE = {
    "bedienung": {"klein"},
    "foto": {"nrn", "kasten"},
    "zettel_wo": {"nr"},
    "einstellungen": {"extra", "gesperrt", "schirme"},
}


def _strings_of(tree: ast.AST) -> set[str]:
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }


def _fields_of(tree: ast.AST) -> set[str]:
    """Names that can become a field of a message: key of a dict, keyword, field of a class."""
    fields = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg:
            fields.add(node.arg)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            fields.add(node.target.id)
        elif isinstance(node, ast.Dict):
            fields |= {str(key.value) for key in node.keys if isinstance(key, ast.Constant)}
        elif isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
            fields.add(str(node.slice.value))
    return fields


STRINGS_BY_FILE = {file: _strings_of(tree) for file, tree in TREES.items()}
FIELDS_BY_FILE = {file: _fields_of(tree) for file, tree in TREES.items()}
STRINGS = set().union(*STRINGS_BY_FILE.values())


def _stage_handlers() -> dict[str, str]:
    """kind of message -> what the stage does with it. Some files add handlers of their own."""
    found = members(STAGE["buehne.js"], "const handlers = {")
    for code in STAGE.values():
        opening = "Object.assign(handlers, {"
        if opening in code:
            for name, source in members(code, opening).items():
                found[name] = found.get(name, "") + source
        # the second one: something of their own behind a handler that is there already
        for match in re.finditer(r"\bhandlers\.(\w+) = (?!=)|\bafter\('(\w+)', ", code):
            name = match[1] or match[2]
            found[name] = found.get(name, "") + handler_at(code, match.end())
    return found


STAGE_HANDLERS = _stage_handlers()
APP_HANDLERS = members(APP["app.js"], "const handlers = {")


def _sent_to_the_stage() -> set[str]:
    """The kinds in ``stage.send({"art": ...})`` and the like, where the kind is written out."""
    kinds = set()
    for tree in TREES.values():
        for call in ast.walk(tree):
            if not isinstance(call, ast.Call) or getattr(call.func, "attr", "") != "send":
                continue
            for value in (inner for argument in call.args for inner in ast.walk(argument)):
                if isinstance(value, ast.Dict):
                    kinds |= {
                        text.value
                        for key, text in zip(value.keys, value.values, strict=True)
                        if isinstance(key, ast.Constant)
                        and key.value == "art"
                        and isinstance(text, ast.Constant)
                    }
    return kinds


def _fields_read(handler: str) -> set[str]:
    return set(re.findall(r"\b(?:d|message)\.([A-Za-z_]\w*)", handler)) - {"length"}


def test_the_stage_knows_every_message_the_program_sends() -> None:
    sent = _sent_to_the_stage()
    assert len(sent) > 50  # otherwise this test no longer finds them
    assert sorted(sent - set(STAGE_HANDLERS) - NOT_FOR_THE_PAGE) == []


def test_the_stage_waits_for_no_message_that_nobody_sends() -> None:
    assert len(STAGE_HANDLERS) > 60
    assert sorted(set(STAGE_HANDLERS) - STRINGS) == []


def test_the_app_waits_for_no_message_that_nobody_sends() -> None:
    assert len(APP_HANDLERS) > 15
    assert sorted(set(APP_HANDLERS) - STRINGS) == []


@pytest.mark.parametrize("page", ["stage", "app"])
def test_every_field_a_page_reads_is_written_somewhere_in_the_program(page: str) -> None:
    handlers = STAGE_HANDLERS if page == "stage" else APP_HANDLERS
    unknown = {}
    for name, code in handlers.items():
        # only the files that name this message at all: otherwise every common word would do
        written = set().union(*(FIELDS_BY_FILE[f] for f, s in STRINGS_BY_FILE.items() if name in s))
        unknown[name] = sorted(_fields_read(code) - written - FILLED_IN_ELSEWHERE.get(name, set()))
    assert {name: fields for name, fields in unknown.items() if fields} == {}


def test_the_program_understands_every_answer_of_the_pages() -> None:
    """A page answers through its console, with a word in capitals and a colon in front."""
    pages = [*STAGE.values(), *APP.values(), (WEB / "addon.html").read_text(encoding="utf-8")]
    said = {word for code in pages for word in re.findall(r"console\.log\(\s*['`]([A-Z]+:)", code)}
    known = {text for text in STRINGS if re.fullmatch(r"[A-Z]{2,}:", text)}
    assert len(said) > 10
    assert sorted(said - known) == []
    assert sorted(word for word in known - said if word not in ("HTTP:", "HTTPS:")) == []


def test_the_program_knows_every_button_of_the_app() -> None:
    said = {
        name
        for code in APP.values()
        for name in re.findall(r"send\(\{ art: 'tu', was: '(\w+)'", flat(code))
    }
    assert len(said) > 15
    known = set().union(*(STRINGS_BY_FILE[f] for f in ("app.py", "app_window.py", "app_feed.py")))
    assert sorted(said - known) == []
