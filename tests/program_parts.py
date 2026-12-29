"""For tests that look at, or replace something in, all the files a big class is made of."""

import ast
import importlib
import inspect
import pkgutil
from pathlib import Path
from types import ModuleType

from dirigent import __main__, core, toolbox, tools
from dirigent.core.orchestrator import Dirigent
from dirigent.core.shared import Shared
from dirigent.tools import connections


def tool_groups() -> dict[str, object]:
    """The groups of tools/connections.py for a stand-in of the tools object, nothing connected."""
    return {
        "user": connections.UserActivity(),
        "speech": connections.Speech(),
        "brain": connections.BrainLink(),
        "task": connections.RunningTask(),
        "features": connections.Features(),
        "figure": connections.FigurePlace(),
        "options": connections.ToolOptions(),
    }


def _modules_in(package: ModuleType) -> list[ModuleType]:
    names = sorted(info.name for info in pkgutil.iter_modules(package.__path__))
    return [importlib.import_module(f"{package.__name__}.{name}") for name in names]


def _replace(monkeypatch, modules: list[ModuleType], name: str, value: object) -> None:
    users = [module for module in modules if hasattr(module, name)]
    assert users, f"no file uses {name}"
    for module in users:
        monkeypatch.setattr(module, name, value)


def replace_in_tools(monkeypatch, name: str, value: object) -> None:
    """Replaces a name in toolbox.py and in each file of the folder tools that uses it."""
    _replace(monkeypatch, [toolbox, *_modules_in(tools)], name, value)


def replace_in_main(monkeypatch, name: str, value: object) -> None:
    """Replaces a name in __main__.py and in each file of the folder core that uses it."""
    _replace(monkeypatch, [__main__, *_modules_in(core)], name, value)


def main_source() -> str:
    """The text of __main__.py and of the folder core."""
    paths = [Path(module.__file__) for module in (__main__, *_modules_in(core))]
    return "\n".join(path.read_text(encoding="utf-8") for path in paths)


def as_python(code: str) -> str:
    """Code the way Python itself writes it: no comments, no line breaks inside a statement."""
    return ast.unparse(ast.parse(code))


def main_code() -> str:
    """main_source() in that form, to look for a statement or an expression in it."""
    paths = [Path(module.__file__) for module in (__main__, *_modules_in(core))]
    return "\n".join(as_python(path.read_text(encoding="utf-8")) for path in paths)


def main_class_sources() -> dict[str, str]:
    """The text of each class the main program inherits from, and of the class itself.

    Without Shared, which only holds declarations for the type checker.
    """
    parts = [part for part in Dirigent.__mro__[:-1] if part is not Shared]
    return {part.__name__: inspect.getsource(part) for part in parts}
