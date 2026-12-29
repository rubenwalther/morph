"""The runner for the whole suite (run_all.py): what counts as red, and what only as shaky."""

from pathlib import Path

import pytest
import run_all

GREEN = "def test_one():\n    pass\n"
RED = "def test_one():\n    assert 1 == 2, 'really wrong'\n"
# red the first time, green the second: it leaves a note beside itself
SHAKY = """from pathlib import Path
NOTE = Path(__file__).with_suffix(".seen")

def test_one():
    seen = NOTE.exists()
    NOTE.write_text("x")
    assert seen
"""


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    tests = tmp_path / "tests"
    tests.mkdir()
    monkeypatch.setattr(run_all, "HERE", tests)
    return tests


def test_green_and_shaky_files_leave_the_run_green(folder, capsys):
    (folder / "test_green.py").write_text(GREEN)
    (folder / "test_shaky.py").write_text(SHAKY)
    (folder / "test_left_out.py").write_text(
        "import pytest\n\npytest.skip('not here', allow_module_level=True)\n"
    )
    assert run_all.main(["--at-once", "2"]) == 0
    said = capsys.readouterr().out
    assert "3 files" in said and "2 passed" in said and "failed" not in said
    assert "red beside others, green alone: test_shaky" in said


def test_a_file_that_is_red_alone_too_makes_the_run_red_and_shows_why(folder, capsys):
    (folder / "test_green.py").write_text(GREEN)
    (folder / "test_red.py").write_text(RED)
    assert run_all.main([]) == 1
    said = capsys.readouterr().out
    assert "RED: test_red" in said and "really wrong" in said and "1 passed, 1 failed" in said


# red until it has run this many times
LATE = """from pathlib import Path
import pytest
NOTE = Path(__file__).with_suffix(".seen")

def test_fine():
    pass

@pytest.mark.parametrize("speed", [0.1, 0.2])
def test_game(speed):
    if speed == 0.1:
        return
    runs = int(NOTE.read_text()) if NOTE.exists() else 0
    NOTE.write_text(str(runs + 1))
    assert runs >= %d, "lost - as before"
"""


def test_a_lost_game_gets_two_more_tries_and_is_named(folder, capsys):
    (folder / "test_reflex_game.py").write_text(LATE % 3)
    assert run_all.main([]) == 0
    said = capsys.readouterr().out
    assert "3 passed" in said and "failed" not in said and "RED:" not in said
    assert "third try alone: tests/test_reflex_game.py::test_game[0.2]" in said


def test_a_game_that_is_lost_every_time_is_red(folder, capsys):
    (folder / "test_reflex_game.py").write_text(LATE % 4)
    assert run_all.main([]) == 1
    said = capsys.readouterr().out
    assert "RED: test_reflex_game" in said and "lost - as before" in said


def test_nothing_else_gets_more_tries_than_before(folder, capsys):
    (folder / "test_card.py").write_text(LATE % 2)
    assert run_all.main([]) == 1
    assert "RED: test_card" in capsys.readouterr().out


def test_a_file_without_a_single_test_is_red(folder, capsys):
    (folder / "test_empty.py").write_text("")
    assert run_all.main([]) == 1
    assert "RED: test_empty" in capsys.readouterr().out


def test_a_file_that_never_ends_is_red(folder, monkeypatch, capsys):
    (folder / "test_endless.py").write_text("import time\n\ndef test_one():\n    time.sleep(60)\n")
    monkeypatch.setattr(run_all, "LIMIT_S", 3)
    assert run_all.main([]) == 1
    assert "stopped after 3 s" in capsys.readouterr().out


def test_only_the_files_with_one_of_the_words(folder):
    for name in ("test_card.py", "test_reflex_card.py", "test_voice.py", "helper.py"):
        (folder / name).write_text(GREEN)
    assert {file.stem for file in run_all.chosen_files(["card"])} == {
        "test_card",
        "test_reflex_card",
    }
    assert len(run_all.chosen_files([])) == 3
    assert run_all.main(["nothing"]) == 2
