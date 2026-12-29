"""Small helpers so that a test means the same on Linux and on Windows."""

import os
import shutil
import sys
import time
from pathlib import Path

import pytest

ON_WINDOWS = sys.platform == "win32"

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def skip_without_linux_shell() -> None:
    if ON_WINDOWS:
        pytest.skip("bash on Windows is a separate Linux system, outside the test fence")


def next_clock_step() -> None:
    """Waits until time.monotonic() advances: at once on Linux, up to 16 ms on Windows.

    Use it between two events that a person would never cause in the same instant.
    """
    start = time.monotonic()
    while time.monotonic() == start:
        time.sleep(0.001)


def set_home(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    """Moves the home folder; Windows reads another variable than Linux."""
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))


def link_folder(target: Path | str, link: Path | str) -> None:
    """Makes ``link`` lead to the folder ``target``.

    Windows allows symbolic links only with a special right, but anyone may create a junction.
    That is also the kind of redirection that is really found on a Windows PC.
    """
    if ON_WINDOWS:
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        os.symlink(target, link)


def is_folder_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def try_link_file(target: Path | str, link: Path | str) -> bool:
    """Links a file where that is allowed. Windows has no substitute for this."""
    try:
        os.symlink(target, link)
    except OSError:
        if not ON_WINDOWS:
            raise
        return False
    return True
