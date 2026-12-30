"""Noise must not keep the recognition busy.

For half a second of noise Whisper wrote up to 400 invented tokens, up to six times over. Everything
else waited for it 2 to 9 seconds, also a "Stopp".
"""

from types import SimpleNamespace

import numpy as np
import pytest

from morph.audio import hearing
from morph.audio.spoken_language import SpokenLanguage

RATE = hearing.RATE
LONGEST_PROMPT, ROOM = 227, 448  # tokens, in faster-whisper


class Whisper:
    """Remembers how it was asked."""

    model = None  # without it nobody asks for the language

    def __init__(self):
        self.asked = []

    def transcribe(self, sound, **options):
        self.asked.append(options)
        return [SimpleNamespace(text=" Morph.", no_speech_prob=0.1, temperature=0.0)], None


def ear(whisper):
    settings = {
        "immer_zuhoeren": True,
        "mikrofon": "",
        "sprache": "de",
        "weckwoerter": ["morph"],
    }
    result = hearing.Ear(whisper, settings, key_pressed=lambda: False)
    result.spoken_language = SpokenLanguage()
    result._recording = {"nr": 1, "gerufen": False, "frueh": False}
    return result


def job(seconds, **more):
    sound = np.zeros(int(seconds * RATE), np.float32)
    return {
        "ton": sound,
        "nr": 1,
        "n": 1,
        "hall": False,
        "mit_taste": False,
        "eigen": False,
        "satzende": 0.0,
        "uebernehmen_n": None,
        **more,
    }


@pytest.mark.parametrize("seconds, spoken", [(0.5, 5), (1.0, 9), (3.0, 25), (8.0, 60)])
def test_there_is_room_for_fast_speech_but_not_for_a_novel(seconds, spoken):
    limit = hearing.most_tokens(np.zeros(int(seconds * RATE)))
    assert 2 * spoken <= limit <= 24 + 16 * seconds


def test_every_way_of_listening_is_limited():
    whisper = Whisper()
    one = ear(whisper)
    one._recognise_name(job(0.5))
    one._recognise_part(job(0.8))
    one._recognise_end(job(1.0))
    hearing.only_stop(whisper, np.zeros(RATE), "de", "")
    assert len(whisper.asked) == 4
    assert all(options["max_new_tokens"] <= 31 for options in whisper.asked)


def test_a_long_sound_has_no_limit_and_a_limit_always_fits_beside_the_prompt():
    limits = [hearing.most_tokens(np.zeros(int(s * RATE))) for s in np.arange(0.1, 60, 0.1)]
    assert limits[-1] is None and limits[250] is None
    assert max(limit for limit in limits if limit) + LONGEST_PROMPT <= ROOM


def test_a_look_for_the_name_is_a_single_try_the_sentence_itself_is_heard_properly():
    whisper = Whisper()
    one = ear(whisper)
    one._recognise_name(job(0.5))
    one._recognise_part(job(0.8))
    one._recognise_end(job(1.0))
    look, part, end = whisper.asked
    assert look["temperature"] == 0.0
    assert "temperature" not in part and "temperature" not in end
