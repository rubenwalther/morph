"""In Python 3.12 ctypes keeps every pair of a structure and its pointer type for ever. A structure
that a function defines anew on every call and points to therefore leaks a few kilobytes each time;
the memory watch would have lost up to 60 MB an hour that way."""

import ast
from pathlib import Path

import pytest

import morph
from morph.self_checks import memory_watch

MODULES = sorted(Path(morph.__file__).parent.rglob("*.py"))


def _is_cached(function):
    names = {
        getattr(decorator, "attr", getattr(decorator, "id", ""))
        for decorator in function.decorator_list
    }
    return bool(names & {"cache", "lru_cache"})


def defined_on_every_call(source):
    """Names of structures that a function defines itself and passes to POINTER."""
    found = []
    for function in ast.walk(ast.parse(source)):
        if not isinstance(function, ast.FunctionDef) or _is_cached(function):
            continue
        inside = list(ast.walk(function))
        structures = {
            node.name
            for node in inside
            if isinstance(node, ast.ClassDef)
            and any("Structure" in ast.unparse(base) for base in node.bases)
        }
        found += [
            node.args[0].id
            for node in inside
            if isinstance(node, ast.Call)
            and ast.unparse(node.func).endswith("POINTER")
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id in structures
        ]
    return found


def test_the_check_finds_such_a_structure():
    source = """
def ask():
    class Counters(C.Structure):
        pass
    kernel32.Ask.argtypes = [C.POINTER(Counters)]
"""
    assert defined_on_every_call(source) == ["Counters"]
    assert defined_on_every_call(source.replace("def ask", "@functools.cache\ndef ask")) == []


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_no_structure_is_defined_on_every_call(path):
    assert defined_on_every_call(path.read_text(encoding="utf-8")) == []


def test_the_fields_of_windows_have_the_right_size():
    """64 bits: PROCESSENTRY32W has 568 bytes, PROCESS_MEMORY_COUNTERS_EX2 has 96."""
    import ctypes

    assert ctypes.sizeof(memory_watch._ProcessCounters) == 96
    assert memory_watch._ProcessCounters.PrivateWorkingSetSize.offset == 80
    entry = memory_watch._ProcessEntry
    assert (entry.th32ProcessID.offset, entry.th32ParentProcessID.offset) == (8, 32)
