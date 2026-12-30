"""Free main memory is one number, what Windows can still promise another. Morph's own use is what
the Task Manager shows, without the programs it has opened for the user."""

import pytest

from morph.common import texts
from morph.core.memory_messages import MemoryMessages
from morph.self_checks import memory_watch
from morph.self_checks.memory_watch import FULL, GB, LOW, Measured

ONLY_PROMISES = Measured(ram_free=9.5, ram_total=32, commit_free=1.1)


@pytest.fixture(autouse=True)
def german():
    texts.set_language("de")
    yield
    texts.set_language("de")


def test_plenty_of_free_memory_is_never_called_full():
    """Until 0.9.2 it said "fast voll, noch 1.1 GB frei" here, with 9.5 GB free."""
    assert ONLY_PROMISES.ram == FULL and ONLY_PROMISES.only_promises
    sentence = MemoryMessages._what_is_short("voll", ONLY_PROMISES)
    assert "9.5 GB Arbeitsspeicher frei" in sentence and "nur noch 1.1 GB" in sentence
    assert "voll" not in sentence


@pytest.mark.parametrize(
    ("measured", "level", "words"),
    [
        (Measured(0.6, 16, 12), "voll", "fast voll, noch 0.6 GB frei"),
        (Measured(1.3, 16, 12), "knapp", "wird knapp, noch 1.3 GB frei"),
        # both are short: the number of the main memory is the one the Task Manager shows
        (Measured(0.6, 16, 0.3), "voll", "fast voll, noch 0.6 GB frei"),
        (Measured(0.6, 16, None), "voll", "fast voll, noch 0.6 GB frei"),
    ],
)
def test_main_memory_that_is_really_short_is_called_so(measured, level, words):
    assert not measured.only_promises and words in MemoryMessages._what_is_short(level, measured)


def test_enough_of_both_is_no_case_for_a_message():
    assert not Measured(9.5, 32, 20).only_promises and Measured(9.5, 32, 2.0).ram == LOW


RUNNING = [
    (1, 0, "explorer.exe"),
    (10, 1, "python.exe"),  # Morph
    (11, 10, "python.exe"),  # its stage
    (12, 11, "QtWebEngineProcess.exe"),  # the page of the stage
    (13, 10, "claude.exe"),
    (20, 10, "Spotify.exe"),  # opened for the user
    (21, 20, "Spotify.exe"),
    (30, 1, "python.exe"),  # a program of somebody else
]


def test_what_it_has_opened_for_the_user_is_not_its_own():
    own = memory_watch.own_processes(RUNNING, 10, lambda pid: "")
    assert own == {10, 11, 12, 13}


def test_its_own_use_is_what_really_is_in_main_memory(monkeypatch):
    in_memory, promised = {10: 1, 11: 0.2, 12: 5, 13: 0.1}, {10: 6, 11: 0.3, 12: 6, 13: 0.2}
    monkeypatch.setattr(memory_watch, "_process_list", lambda: RUNNING)
    monkeypatch.setattr(memory_watch.os, "getpid", lambda: 10)
    monkeypatch.setattr(memory_watch, "_path_of", lambda pid: "")

    def measured(pid, in_ram=False):
        return int((in_memory if in_ram else promised).get(pid, 100) * GB)

    monkeypatch.setattr(memory_watch, "_private_bytes", measured)
    assert memory_watch.own_use() == pytest.approx(6.3, abs=0.01)
    assert memory_watch.own_use(in_ram=False) == pytest.approx(12.5, abs=0.01)


def test_the_log_has_both_numbers(monkeypatch):
    lines = []
    monkeypatch.setattr(memory_watch, "own_use", lambda in_ram=True: 6.3 if in_ram else 12.5)
    watch = memory_watch.MemoryWatch(
        lambda level, measured: None,
        lambda level, measured: True,
        type("Log", (), {"write": staticmethod(lambda event, **data: lines.append(data))}),
        measure=lambda: Measured(9.5, 32, 20),
    )
    watch.look()
    assert (lines[0]["morph"], lines[0]["morph_zugesagt"]) == (6.3, 12.5)


def test_the_log_shows_when_the_stage_grows(monkeypatch):
    """Its web page went from 0.1 to 5.5 GB, and only the sum of all ten minutes was in the log."""
    page_gb, lines, now = [0.2], [], [0.0]
    monkeypatch.setattr(memory_watch, "_process_list", lambda: RUNNING)
    monkeypatch.setattr(memory_watch, "_path_of", lambda pid: "")
    monkeypatch.setattr(
        memory_watch,
        "_private_bytes",
        lambda pid, in_ram=False: int({11: 0.1, 12: page_gb[0]}.get(pid, 1) * GB),
    )
    watch = memory_watch.MemoryWatch(
        lambda level, measured: None,
        lambda level, measured: True,
        type("Log", (), {"write": staticmethod(lambda event, **data: lines.append(data))}),
        measure=lambda: Measured(9.5, 32, 20),
        clock=lambda: now[0],
        stage=lambda: {11},
    )
    for grown in (0.2, 0.25, 0.3, 0.9, 0.95):
        page_gb[0] = grown
        watch.look()
        now[0] += 15
    assert [line["buehne"] for line in lines] == [0.3, 1.0]


def test_without_a_stage_nothing_is_said_about_it(monkeypatch):
    monkeypatch.setattr(memory_watch, "_process_list", lambda: RUNNING)
    assert memory_watch.stage_use(set) is None

    def gone():
        raise AttributeError("no stage yet")

    assert memory_watch.stage_use(gone) is None
