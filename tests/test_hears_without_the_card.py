"""If the speech recognition has to do without the graphics card, Morph says so.

On 2026-12-29 it ran from a folder without the packages for the card. It silently took the small
model on the processor, that was too slow, so it took an even smaller one, and all the user noticed
was that it understood them badly. The even smaller one was also remembered for good.
"""

import sys
import threading
from types import SimpleNamespace

import pytest

from morph.audio import hearing
from morph.common import configuration
from morph.common.texts import T
from morph.core.orchestrator import Morph
from morph.self_checks import memory_watch


@pytest.fixture
def load(monkeypatch):
    """Load the recognition on a PC with this problem; returns (description, reasons heard)."""

    class WhisperModel:
        broken_on_card = False

        def __init__(self, name, device, compute_type):
            if device == "cuda" and WhisperModel.broken_on_card:
                raise RuntimeError("cublas64_12.dll is not found")

        def transcribe(self, sound, **options):
            return [], None

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=WhisperModel))
    monkeypatch.setattr(hearing, "_before_download", lambda *a: None)

    def run(problem="", free_gb=6.0, breaks=False):
        WhisperModel.broken_on_card = breaks
        monkeypatch.setattr(hearing, "gpu_problem", lambda: problem)
        measured = memory_watch.Measured(vram_free=free_gb)
        monkeypatch.setattr(memory_watch, "measure", lambda: measured)
        reasons = []
        _, how = hearing.load_recogniser(
            "large-v3-turbo", lambda sentence: None, on_without_card=reasons.append
        )
        return how, reasons

    return run


def test_with_the_card_there_is_nothing_to_say(load):
    assert load() == ("large-v3-turbo auf der Grafikkarte", [])


def test_a_pc_without_such_a_card_is_nothing_special(load):
    assert load(problem=hearing.NO_CARD) == ("small auf dem Prozessor", [])


@pytest.mark.parametrize(
    "why, reason",
    [
        ({"problem": "cublas64_12.dll fehlt (uv sync --extra gpu)"}, "cublas64_12.dll fehlt"),
        ({"free_gb": 0.4}, "nur 0.4 GB frei"),
        ({"breaks": True}, "RuntimeError"),
    ],
)
def test_a_card_that_cannot_be_used_is_reported_with_the_reason(load, why, reason):
    how, reasons = load(**why)
    assert how == "small auf dem Prozessor"
    assert len(reasons) == 1 and reasons[0].startswith(reason)


@pytest.mark.parametrize("is_missing", [True, False])
def test_the_user_hears_it_once_it_is_ready(is_missing):
    shown, said, logged = [], [], []
    morph = SimpleNamespace(
        config={"tasten": {"sprechen": "rshift"}, "ohr": {}},
        log=SimpleNamespace(write=lambda event, **fields: logged.append((event, fields))),
        voice=SimpleNamespace(say=said.append, shown_name=lambda: "Piper"),
        figure=SimpleNamespace(loading=True),
        first_try=SimpleNamespace(is_running=False),
        introduction=SimpleNamespace(is_running=False),
        bubble=lambda text, **how: shown.append(text),
        is_without_card=False,
        is_persistent=lambda: False,
        _how_it_listens=lambda: "",
        _try_step=lambda name, step, *otherwise: "",
        _after_ready=lambda: None,
    )
    if is_missing:
        Morph._hears_without_card(morph, "cublas64_12.dll fehlt")
    ear = SimpleNamespace(device_name=lambda: "Headset", transcribes_along=False)
    Morph._say_ready(morph, ear, "small auf dem Prozessor")
    expected = T("ohr.ohne_karte") if is_missing else T("bereit")
    assert said == [expected]
    assert (shown == [expected]) is is_missing
    assert (("ohr_ohne_karte", {"grund": "cublas64_12.dll fehlt"}) in logged) is is_missing


@pytest.fixture
def listening(monkeypatch):
    """Morph listens on the processor with "small". saved: what goes into einstellungen.toml."""
    model = SimpleNamespace(WhisperModel=lambda name, **options: name)
    monkeypatch.setitem(sys.modules, "faster_whisper", model)
    saved, said = [], []
    monkeypatch.setattr(configuration, "save_value", lambda file, *entry: saved.append(entry))
    morph = object.__new__(Morph)
    morph.config = {"ohr": {"modell_cpu": "small"}}
    morph.ear = SimpleNamespace(recogniser="small")
    morph.log = SimpleNamespace(write=lambda event, **fields: None)
    morph.voice = SimpleNamespace(say=said.append)
    morph.bubble = lambda text, **how: said.append(text)
    morph.saved, morph.said = saved, said
    return morph


def make_smaller(morph):
    done = threading.Event()
    morph.smaller_speech_model(9.0, then=lambda ok: done.set())
    assert done.wait(5) and morph.ear.recogniser == "base"


def test_a_pc_without_a_card_remembers_the_smaller_model(listening):
    make_smaller(listening)
    assert listening.saved == [("ohr", "modell_cpu", "base")]


def test_if_the_card_is_only_missing_this_time_the_next_start_is_as_before(listening):
    listening._hears_without_card("cublas64_12.dll fehlt")
    make_smaller(listening)
    assert listening.saved == []


def test_a_full_card_is_said_and_makes_nothing_smaller_for_good(listening):
    assert listening._graphics_card_full() == "small"
    assert listening.said == [T("ohr.karte_voll")] * 2  # in the bubble and aloud
    make_smaller(listening)
    assert listening.saved == []
