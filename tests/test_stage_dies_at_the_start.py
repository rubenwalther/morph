"""The stage goes away while Morph is still being built: until then nobody could say it."""

import pytest
from program_parts import main_source
from test_alltag import bau  # noqa: F401

from morph.common.texts import T
from morph.overlay.stage import Stage


@pytest.fixture
def built(bau):  # noqa: F811
    """A Morph that is just finished; its stage tells how it has fared since the start."""
    morph = bau()
    morph.stage.reason, morph.stage.stays_away = "", False
    return morph


def test_a_stage_that_stays_away_is_announced_as_soon_as_there_is_a_voice(built):
    built.stage.reason, built.stage.stays_away = "Prozess beendet, Code 1", True
    built._listen_to_stage()
    assert built.voice.said == [T("buehne.aus")]


def test_a_stage_that_is_back_again_learns_what_it_cannot_know(built):
    restarted = []
    built._stage_restarted = restarted.append
    built.stage.reason = "Prozess beendet, Code 1"
    built._listen_to_stage()
    assert restarted == ["Prozess beendet, Code 1"] and built.voice.said == []


def test_if_all_went_well_nothing_is_said_and_later_it_is(built):
    built._listen_to_stage()
    assert built.voice.said == []
    built.stage.on_off("Prozess beendet, Code 1")
    assert built.voice.said == [T("buehne.aus")]


def test_the_main_program_listens_once_everything_is_built():
    source = main_source()
    assert source.index("self._build_figure(config)") < source.index("self._listen_to_stage()")
    assert "self.stage.on_off" not in source  # not earlier, while there is no voice yet


def test_the_real_stage_says_whether_it_stays_away():
    stage = Stage(False)
    assert stage.stays_away is False
    stage._lost = True
    assert stage.stays_away is True
