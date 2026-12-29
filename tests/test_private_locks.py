"""A lock stays private in its class: other classes call a method of the owner instead."""

import ast
from collections.abc import Iterator
from pathlib import Path

PROGRAM = Path(__file__).resolve().parent.parent / "dirigent"
KINDS = {"Lock", "RLock", "Condition", "Semaphore", "BoundedSemaphore"}
TREES = {
    path.relative_to(PROGRAM).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
    for path in PROGRAM.rglob("*.py")
}


def _is_lock(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and getattr(value.func, "attr", "") in KINDS


def _assignments(tree: ast.Module) -> Iterator[tuple[ast.expr, ast.expr]]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Tuple) and isinstance(node.value, ast.Tuple):
                    yield from zip(target.elts, node.value.elts, strict=False)
                else:
                    yield target, node.value


def _names() -> dict[str, set[str]]:
    """Lock -> the modules in which one of this name is made."""
    out: dict[str, set[str]] = {}
    for module, tree in TREES.items():
        for target, value in _assignments(tree):
            if _is_lock(value) and isinstance(target, (ast.Attribute, ast.Name)):
                name = target.attr if isinstance(target, ast.Attribute) else target.id
                out.setdefault(name, set()).add(module)
    return out


def _held_in(tree: ast.Module) -> Iterator[ast.expr]:
    for node in ast.walk(tree):
        if isinstance(node, ast.With):
            yield from (item.context_expr for item in node.items)


def test_nobody_holds_the_lock_of_another_class() -> None:
    owners = _names()
    assert "_board_lock" in owners and "_PORTAUDIO_LOCK" in owners
    foreign = []
    for module, tree in TREES.items():
        for held in _held_in(tree):
            name = held.attr if isinstance(held, ast.Attribute) else getattr(held, "id", "")
            if name not in owners:
                continue
            # the parts of Toolbox and Dirigent lie in several files, but they are one object
            is_own = isinstance(held, ast.Attribute) and ast.unparse(held.value) == "self"
            if not is_own and module not in owners[name]:
                foreign.append(f"{module}:{held.lineno} {ast.unparse(held)}")
    assert foreign == []
