"""What the process of an add-on learns about the PC: only the names on the list."""

import json
import re
import subprocess
import sys

import pytest
from test_addons import bis, halter  # noqa: F401

from morph.addon_host import addons
from morph.app.app_link import TOKEN_VARIABLE

UNKNOWN = {
    "ANTHROPIC_API_KEY": "a key",
    "GITHUB_TOKEN": "a token",
    TOKEN_VARIABLE: "the way into the main program",
    "DATABASE_URL": "a password that no pattern finds",
    "AWS_PROFILE": "an account",
    "DIRIGENT_DATEN": "where the user's data is",
    "USERNAME": "who is sitting here",
    "PYTHONSTARTUP": "a script that Python would run first",
    "QTWEBENGINE_DISABLE_SANDBOX": "1",
    "QTWEBENGINE_REMOTE_DEBUGGING": "a port into the page",
    "SOMETHING_NOBODY_KNOWS": "also stays here",
}


@pytest.fixture
def crowded(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in UNKNOWN.items():
        monkeypatch.setenv(name, value)


@pytest.mark.usefixtures("crowded")
def test_only_names_on_the_list_are_passed_on() -> None:
    passed_on = addons.child_environment()
    assert not UNKNOWN.keys() & passed_on.keys()
    assert {name.upper() for name in passed_on} <= addons.PASSED_ON
    assert "PATH" in {name.upper() for name in passed_on}


def test_a_name_counts_however_it_is_written(monkeypatch: pytest.MonkeyPatch) -> None:
    """Windows does not care: there the variable is called SystemRoot."""
    monkeypatch.setattr(addons.os, "environ", {"SystemRoot": "C:\\\\Windows", "Api_Key": "secret"})
    assert addons.child_environment() == {"SystemRoot": "C:\\\\Windows"}


def test_no_name_on_the_list_looks_like_a_secret() -> None:
    assert not [name for name in addons.PASSED_ON if re.search(r"KEY|TOKEN|SECRET|PASS", name)]


@pytest.mark.usefixtures("crowded")
def test_python_starts_with_it_and_sees_nothing_else() -> None:
    """A real process: on Windows Python does not even start if something it needs is missing."""
    script = "import json, os, ssl, tempfile; print(json.dumps(dict(os.environ)))"
    finished = subprocess.run(
        [sys.executable, "-c", script],
        env=addons.child_environment(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert finished.returncode == 0, finished.stderr
    assert not UNKNOWN.keys() & json.loads(finished.stdout).keys()


@pytest.mark.usefixtures("crowded")
def test_every_add_on_is_started_with_it(halter, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    seen: dict = {}

    def refuse(*args: object, **options: object) -> None:
        seen.update(options)
        raise OSError("not in this test")

    monkeypatch.setattr(addons.subprocess, "Popen", refuse)
    halter.a.start(halter.dazu("ruhe", art="funktion", anlass="auf Zuruf"))
    bis(lambda: seen)
    assert seen["env"] == addons.child_environment()
    bis(lambda: halter.takt() or not halter.a.runs)
