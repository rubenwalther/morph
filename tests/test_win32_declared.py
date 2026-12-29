"""Every function of Windows that Morph calls says what goes in and what comes out.

Without `argtypes` ctypes takes every number for 32 bits, and without `restype` it cuts off a handle
or an address on a PC with 64 bits: that works for years and then crashes somewhere else.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

DIRIGENT = Path(__file__).resolve().parent.parent / "dirigent"
# how the libraries are called in the program
LIBRARIES = {
    "user32",
    "gdi32",
    "gdi",
    "kernel32",
    "kernel",
    "dwmapi",
    "dwm",
    "shell32",
    "shell",
    "ole32",
    "ole",
    "winmm",
    "shcore",
}


def _called(tree: ast.AST) -> set[str]:
    """Functions called right at a library: user32.IsWindow(...),
    ctypes.windll.ole32.CoInitialize(...).
    """
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            library = node.func.value
            name = library.id if isinstance(library, ast.Name) else getattr(library, "attr", "")
            if name in LIBRARIES and node.func.attr[:1].isupper():
                found.add(node.func.attr)
    return found


def test_every_windows_function_is_declared():
    called: dict[str, set[str]] = {}
    declared: dict[str, set[str]] = {"argtypes": set(), "restype": set()}
    for path in sorted(DIRIGENT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for name in _called(ast.parse(text)):
            called.setdefault(name, set()).add(path.name)
        for kind, names in declared.items():
            names |= {match[1] for match in re.finditer(rf"\.([A-Z]\w+)\.{kind}\b", text)}
        # tables: (user32, "IsWindow", result, [arguments])
        table = {match[1] for match in re.finditer(r'\(\s*[\w.]+,\s*"([A-Z]\w+)",', text)}
        declared["argtypes"] |= table
        declared["restype"] |= table
    assert len(called) > 60, "the search finds nothing any more"
    missing = {
        name: sorted(where)
        for name, where in sorted(called.items())
        if name not in declared["argtypes"] or name not in declared["restype"]
    }
    assert not missing
