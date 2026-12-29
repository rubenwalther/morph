"""The declarations for the type checker (core/shared.py) have to match the real program."""

import ast
import inspect
from pathlib import Path

from dirigent.core import shared
from dirigent.core.orchestrator import Dirigent


def _declared_methods() -> dict[str, list[str]]:
    tree = ast.parse(Path(shared.__file__).read_text(encoding="utf-8"))
    declared = next(node for node in ast.walk(tree) if isinstance(node, ast.ClassDef))
    methods = [node for node in declared.body if isinstance(node, ast.FunctionDef)]
    return {method.name: [arg.arg for arg in method.args.args] for method in methods}


def test_every_declared_method_exists_with_these_parameters():
    declared = _declared_methods()
    real = {}
    for name in declared:
        found = getattr(Dirigent, name)
        method = found.fget if isinstance(found, property) else found
        real[name] = list(inspect.signature(method).parameters)
    assert len(declared) > 10 and declared == real


def test_the_declarations_are_not_there_at_run_time():
    assert [name for name in vars(shared.Shared) if not name.startswith("__")] == []
