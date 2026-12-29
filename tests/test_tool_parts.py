"""The parts of the tools object fit together.

Toolbox is one class in many files, and mypy cannot check what one part uses of another. So this
is checked here: everything a part reads from itself is made somewhere in the class, and methods
that are only named in a string exist.
"""

import ast
import inspect
import textwrap
from pathlib import Path

import pytest

from morph.brain import live_drawing
from morph.core.orchestrator import Morph
from morph.desktop import screens
from morph.overlay import board_lifetime
from morph.tools import tool_list
from morph.tools.toolbox import Toolbox

# they compare the name of the method that is about to draw
COMPARING = (
    screens.on_the_board,
    screens.BoardPlace._choose_place,
    screens.BoardPlace._place_for,
    board_lifetime.BoardLifetime.judge_board,
)
PARTS = [part for part in Toolbox.__mro__ if part is not object]


def _class_source(part: type) -> ast.ClassDef:
    tree = ast.parse(Path(inspect.getfile(part)).read_text(encoding="utf-8"))
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == part.__name__)


def _on_self(part: type, wanted: type) -> set[str]:
    """Names this part reads from self (ast.Load) or gives itself (ast.Store)."""
    return {
        node.attr
        for node in ast.walk(_class_source(part))
        if isinstance(node, ast.Attribute)
        and isinstance(node.ctx, wanted)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    }


MADE = {name for name in dir(Toolbox)} | {
    name for part in PARTS for name in _on_self(part, ast.Store)
}


@pytest.mark.parametrize("part", PARTS, ids=lambda part: part.__name__)
def test_what_a_part_uses_is_made_somewhere_in_the_class(part: type) -> None:
    assert sorted(_on_self(part, ast.Load) - MADE) == []


def test_every_tool_claude_can_call_has_its_method() -> None:
    missing = [name for name in tool_list.OWN_SCHEMAS if not hasattr(Toolbox, f"_w_{name}")]
    assert missing == []


def test_methods_named_in_a_string_exist() -> None:
    ahead = set(live_drawing.DRAW_AHEAD.values())
    assert ahead == set(board_lifetime.DRAW_AHEAD)
    assert [name for name in ahead if not callable(getattr(Toolbox, name, None))] == []
    compared = {
        value.value
        for function in COMPARING
        for node in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(function))))
        if isinstance(node, ast.Compare) and ast.unparse(node.left) in ("name", "tut.__name__")
        for value in ast.walk(node)
        if isinstance(value, ast.Constant) and isinstance(value.value, str)
    }
    assert len(compared) >= 5
    assert sorted(name for name in compared if not hasattr(Toolbox, name)) == []


def _files_of(folder: str) -> list[ast.Module]:
    root = Path(inspect.getfile(Toolbox)).parent.parent
    return [ast.parse(path.read_text(encoding="utf-8")) for path in (root / folder).glob("*.py")]


def _group_and_field(node: ast.AST) -> tuple[str, str] | None:
    """("brain", "run_helpers"), whatever stands before it (``self``, ``self.tools``)."""
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Attribute):
        return node.value.attr, node.attr
    return None


def _connected_methods() -> dict[tuple[str, str], str]:
    """What the main program puts into the groups of tools/connections.py: field -> its method."""
    connected = {}
    for tree in _files_of("core"):
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                pairs = [(target, node.value)]
                if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                    pairs = list(zip(target.elts, node.value.elts, strict=True))
                for place, value in pairs:
                    field = _group_and_field(place)
                    if (
                        field
                        and isinstance(value, ast.Attribute)
                        and isinstance(value.value, ast.Name)
                        and hasattr(Morph, value.attr)
                    ):
                        connected[field] = value.attr
    return connected


def _calls_of_connections() -> list[tuple[tuple[str, str], ast.Call]]:
    return [
        (field, node)
        for tree in _files_of("tools")
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and (field := _group_and_field(node.func))
    ]


def test_the_tools_call_the_main_program_the_way_its_methods_want_it() -> None:
    """The tools only know a Callable, so nothing else notices a renamed parameter."""
    connected, checked, wrong = _connected_methods(), 0, []
    for field, call in _calls_of_connections():
        has_star = any(isinstance(value, ast.Starred) for value in call.args)
        if field not in connected or has_star or any(key.arg is None for key in call.keywords):
            continue
        checked += 1
        method = inspect.signature(getattr(Morph, connected[field]))
        try:
            method.bind(None, *call.args, **{str(key.arg): None for key in call.keywords})
        except TypeError as error:
            wrong.append(f"{'.'.join(field)} -> {connected[field]}: {error}")
    assert wrong == []
    assert checked >= 10  # otherwise this test no longer finds what it is to compare
