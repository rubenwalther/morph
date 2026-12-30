"""Hearing: hold the talk key or say "Morph, ...". The recognition runs on the PC, nothing goes
into the network for it.

With "Hör frei zu" ([ohr] modus = "frei"), recognised sentences without Morph's name, where it is
open whether they are meant for Morph, then go to Claude as a short question (free_talk.py).
"""

from __future__ import annotations

import collections
import os
import queue
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import audio_inputs

if TYPE_CHECKING:
    from .spoken_language import SpokenLanguage

RATE = 16000
# this long after Morph's own voice, what is heard still counts as Morph's own (loudspeaker, echo of
# the room)
ECHO_S = 0.6
# longer with the key could also be a stuck key: still counts as a task, but without the rights of
# the key (never "abschicken", never a countdown)
KEY_RIGHTS_S = 19.0
KEY_MAX_S = 45.0  # even longer it is stuck for sure: dropped (and said)
# without the key a sentence is cut here at the latest (Whisper reads 30 s in one go)
WITHOUT_KEY_MAX_S = 30.0
# Transcribing along: while the user speaks, the recognising thread already recognises what was
# heard so far, only on the graphics card. Never pieced together: every part is the whole recording
# up to then, with the same settings as the final result. The final result is the last part only if
# it was made in a pause and nothing was heard afterwards; otherwise the recording is recognised
# once as a whole.
#
# this long silent after speech: recognise what was heard so far (perhaps the sentence is finished)
PAUSE_S = 0.2
# in addition one early part per recording, as soon as there is this much sound ("Stopp", "Morph"
# at the start)
EARLY_S = 1.5
# Thinking ahead (read_ahead.py): Claude is to read already while the user speaks. With the key the
# user's voice is enough for that, without the key the wake word must be recognised: for that the
# one early part comes a bit earlier (only if nothing is running right now), not an additional one.
# So the graphics card has the same amount to do, and "Stopp" during the work comes as fast as
# before.
AHEAD_S = 1.0
# held for so long, and so many loud blocks in it: is somebody really speaking, or only typing a
# capital letter?
AHEAD_WITH_KEY_S = 0.6
AHEAD_LOUD_BLOCKS = 10
# this long no block of sound (otherwise every 30 ms): the microphone hears nothing right now, not
# even a "Nein"
DEAF_S = 1.5
# while Morph is working or speaking: this often it already listens in the middle of a sentence
# whether its name was said
NAME_LOOK_EVERY_S = 0.6
NAME_WINDOW_S = 3.0  # ... and for that in so much of the last sound
# If Morph is only listening, the figure shows that Morph is meant as soon as its name was said, not
# only after the sentence. For that it listens at the start of every recording until it is clear
# whether it begins with its name. With sound that is not meant for Morph that is mostly clear after
# one time ("Und dann"), and if the name was said, the early part is not needed any more: so the
# graphics card has hardly more to do, and Claude starts reading a bit earlier.
#
# at most this often (about as long as the graphics card needs for a short piece), the first time
# after PART_FROM_S
OPENING_LOOK_EVERY_S = 0.25
OPENING_UNTIL_S = 1.5  # if a sentence begins with the name, it is there by then
# the name has at least this many loud blocks (0.18 s), a click or a cough hardly
OPENING_LOUD_BLOCKS = 6
# after that never in a gap: if it becomes the end of the sentence, that would otherwise have to
# wait for it
OPENING_NOT_IN_GAP_S = 0.9
ONCE_MORE_S = 0.3  # this long after a part comes the next one if the main program needs it
PART_FROM_S = 0.5  # shorter recordings (cough, click) are not transcribed along
SPEAKING_BLOCKS = 3  # so many loud blocks (30 ms each) are a word and no mouse click
# What sounded like speech and yet becomes no sentence is in the log with a reason ("ueberhoert"),
# never with content
#
# so many loud blocks, at most so many quiet ones in between (the "pp" in "Stopp"): sounds like a
# word. A click has one or two
WORD_BLOCKS, WORD_GAP_BLOCKS = 4, 2
# so many lines per reason and time, the rest is only counted: a loud room would fill the log
# otherwise
MISSED_LINES, MISSED_WINDOW_S = 3, 600.0
# this long (0.3 s) clearly above the background noise but below the threshold: perhaps somebody
# spoke too quietly
TOO_QUIET_BLOCKS = 10
STOP_AT_MOST_S = 2.5  # a called "Stopp" with the silence after it is never longer
# Whisper writes at most this many tokens for a sound: people say about seven in a second, and a few
# more are the time stamps. Without a limit it invents up to 400 for a cough, and does so up to six
# times, warmer each time, because none of it convinces it. That took 2 to 9 s for half a second of
# noise, and a "Stopp" had to wait behind it (log of 2026-12-28)
TOKENS_PER_S, TOKENS_EXTRA = 15, 16
# more than that needs no limit; together with the longest prompt (227) it fits into Whisper's 448
TOKENS_LIMITED_TO = 200
# if a recognition takes longer, the log says which one and why; from this much sound on it is
# because of the length
SLOW_S, LONG_SOUND_S = 1.0, 20.0
# this long a finished recording lay there before the recognising thread took it: that is in the log
# too
LATE_S = 1.5
END_S = 0.8  # without the key: this long silent, then the sentence is over
# ... after only so much if what was transcribed along covers everything and sounds like a finished
# sentence
END_SHORT_S = 0.45
# If a sentence ends in one of these words (or in a comma, dash, ellipsis), it probably goes on:
# then 0.8 s.
GOES_ON_AFTER = frozenset(
    """
        und oder dann mit zu zum zur der die das den dem des ein eine einen einem einer eines auf in
        im ins an am von vom für fuer bei beim nach aus über ueber unter vor hinter neben zwischen
        durch gegen ohne um bis aber weil dass wenn ob sondern denn also sowie als wie so mal plus
        minus geteilt mein meine meinen meinem meiner dein deine deinen ihr ihre ihren sein seine
        dieser diese dieses diesen diesem welche welcher welches noch auch und/oder ähm äh öhm hm
        the a an and or to of with for in on at from by into onto about my your his her their our
        its this that these those but so then than because if when while which who what um uh
        """.split()
)  # the last lines: English ([ohr] sprache = "en")


# handles of os.add_dll_directory: without a reference Python would remove the path again
_DLL_HANDLES: list = []


def add_cuda_paths() -> None:
    """faster-whisper needs cuBLAS and cuDNN; after uv sync they are in site-packages/nvidia/*/bin.

    Must run before the first import of faster_whisper.
    """
    for entry in sys.path:
        nvidia = Path(entry) / "nvidia"
        if nvidia.is_dir():
            for folder in nvidia.glob("*/bin"):
                _DLL_HANDLES.append(os.add_dll_directory(str(folder)))
                os.environ["PATH"] = str(folder) + os.pathsep + os.environ.get("PATH", "")


NO_CARD = "keine CUDA-Grafikkarte gefunden"


def gpu_problem() -> str:
    """Empty if the graphics card seems usable, otherwise the reason.

    Saves downloading the large model for nothing.
    """
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() < 1:
            return NO_CARD
    except Exception as error:
        return f"ctranslate2: {error}"
    if sys.platform == "win32":
        import ctypes

        for dll in ("cublas64_12.dll", "cudnn64_9.dll"):
            try:
                ctypes.WinDLL(dll)
            except OSError:
                return f"{dll} fehlt (uv sync --extra gpu)"
    return ""


# Size of the download the first time in GB and the repository at Hugging Face (in case
# faster-whisper renames its table)
MODEL_GB = {"large-v3-turbo": "1.6", "small": "0.5", "base": "0.15"}
MODEL_REPO = {
    "large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo",
    "small": "Systran/faster-whisper-small",
    "base": "Systran/faster-whisper-base",
}
# the same more exactly, for the bar in the app (first_try.py)
MODEL_MB = {"large-v3-turbo": 1620, "small": 486, "base": 148}
# On the processor: if recognising a short sentence takes longer, Morph changes to the next smaller
# model by itself. On a laptop large-v3-turbo needed 12 to 20 s per sentence, the tasks piled up to
# 50 s.
CPU_TOO_SLOW_S = 3.0
# its own voice Morph only recognises in short pieces on the processor: only "Stopp" is needed
CPU_OWN_MAX_S = 2.0


def smaller_model(model: str) -> str | None:
    """The next smaller model for the processor; None if there is no smaller one."""
    if model in ("base", "tiny", "base.en", "tiny.en"):
        return None
    return "base" if model in ("small", "small.en") else "small"


def model_is_here(model: str) -> bool:
    """Is the speech model already on the PC (cache of Hugging Face or a folder of its own)?

    In doubt yes: then only a hint is missing.
    """
    if os.path.isdir(model):
        return True
    folder = _model_folder(model)
    return folder is None or any(folder.glob("snapshots/*/model.bin"))


def _model_folder(model: str) -> Path | None:
    """Where Hugging Face puts this speech model; None: unknown."""
    try:
        from faster_whisper.utils import _MODELS

        table = _MODELS
    except Exception:
        table = MODEL_REPO
    repo = table.get(model) or MODEL_REPO.get(model) or (model if "/" in model else None)
    base = os.environ.get("HF_HUB_CACHE") or os.path.join(
        os.environ.get("HF_HOME") or str(Path.home() / ".cache" / "huggingface"), "hub"
    )
    return None if repo is None else Path(base) / ("models--" + repo.replace("/", "--"))


def downloaded_bytes(model: str) -> int:
    """So many bytes of it are already on the PC.

    What has been started counts too, of several the largest: after an abort an old piece sometimes
    stays there.
    """
    done = half = 0
    for path in folder.rglob("*") if (folder := _model_folder(model)) is not None else ():
        try:
            if path.is_symlink() or not path.is_file():
                continue
            if path.name.endswith(".incomplete"):
                half = max(half, path.stat().st_size)
            else:
                done += path.stat().st_size
        except OSError:  # just finished and renamed
            pass
    return done + half


def why_not_loading(error: BaseException) -> str:
    """Why the speech recognition fails already when loading: "paket" (it is missing), "laufzeit"
    (it is there, but Windows cannot load a file in it or behind it) or "" (something else, for
    example the download).

    ctranslate2 loads its files itself: then it is no ImportError but an error of Windows with the
    number 126, 127 or 1114.
    """
    if isinstance(error, ModuleNotFoundError):
        return "paket"
    return (
        "laufzeit"
        if isinstance(error, ImportError)
        or isinstance(error, OSError)
        and (
            getattr(error, "winerror", None) in (126, 127, 1114)
            or "or one of its dependencies" in str(error)
        )
        else ""
    )


def _before_download(
    model: str,
    report: Callable[[str], object],
    on_state: Callable[[str, bool], object] | None = None,
) -> None:
    """The first download is silent (faster-whisper shows no bar): without this line it seems
    frozen.

    on_state(model, is_new): the same for the app, which then measures itself (downloaded_bytes).
    """
    is_new = not model_is_here(model)
    if on_state is not None:
        on_state(model, is_new)
    if is_new:
        report(
            f"Lade das Sprachmodell herunter (etwa {MODEL_GB.get(model, '1 bis 3')} GB, nur beim "
            f"ersten Mal, das kann einige Minuten dauern) ..."
        )


def load_recogniser(
    model: str,
    report: Callable[[str], object] = print,
    cpu_model: str = "small",
    language: str = "de",
    on_state: Callable[[str, bool], object] | None = None,
    on_without_card: Callable[[str], object] = lambda reason: None,
) -> tuple[Any, str]:
    """The graphics card first, otherwise the processor with a smaller model. Returns (model,
    description).

    language: the same as later when recognising (recognition_language), so that the trial goes the
    same way. on_without_card: there is a graphics card, but it cannot be used, and why.
    """
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")  # harmless on Windows, only noisy
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    # otherwise a warning "unauthenticated requests"
    os.environ.setdefault("HF_HUB_VERBOSITY", "error")
    # the ordinary way writes one after the other: only then does the size of the file say how far
    # it is
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    if sys.platform == "win32":
        add_cuda_paths()
    import warnings

    warnings.filterwarnings("ignore", message=".*unauthenticated requests.*")
    import numpy as np
    from faster_whisper import WhisperModel

    trial = np.zeros(RATE, np.float32)
    from ..self_checks.memory_watch import card_has_room_for_recogniser, measure

    reason = gpu_problem()
    if not reason and not card_has_room_for_recogniser(memory := measure()):
        # a game or a local model occupies it: rather slower than making everything stutter
        reason = f"nur {memory.vram_free:.1f} GB frei"
    if reason:
        report(f"Grafikkarte nicht bereit ({reason}), nehme den Prozessor")
        if reason != NO_CARD:
            on_without_card(reason)
        _before_download(cpu_model, report, on_state)
        loaded = WhisperModel(cpu_model, device="cpu", compute_type="int8")
        list(loaded.transcribe(trial, language=language, vad_filter=True)[0])
        return loaded, f"{cpu_model} auf dem Prozessor"
    try:
        _before_download(model, report, on_state)
        loaded = WhisperModel(model, device="cuda", compute_type="int8_float16")
        # if a DLL is missing, it only blows up here
        list(loaded.transcribe(trial, language=language, vad_filter=True)[0])
        list(loaded.transcribe(trial, language=language)[0])
        return loaded, f"{model} auf der Grafikkarte"
    except Exception as error:
        report(
            f"Grafikkarte geht nicht ({type(error).__name__}: {str(error)[:120]}), nehme den "
            f"Prozessor"
        )
        on_without_card(type(error).__name__)
        _before_download(cpu_model, report, on_state)
        loaded = WhisperModel(cpu_model, device="cpu", compute_type="int8")
        list(loaded.transcribe(trial, language=language, vad_filter=True)[0])
        return loaded, f"{cpu_model} auf dem Prozessor"


def memory_is_full(error: Exception) -> bool:
    """Is the memory of the graphics card full (for example because a game or a local model is
    running)? ctranslate2 then raises RuntimeError "CUDA failed with error out of memory" or
    "CUBLAS_STATUS_ALLOC_FAILED".
    """
    message = str(error).lower()
    return (
        isinstance(error, MemoryError)
        or "out of memory" in message
        or "alloc_failed" in message
        or "failed to allocate" in message
    )


NOT_UNDERSTOOD_FROM_S = 1.0  # held for less, the right Shift key is mostly there for typing


def sounds_finished(text: str, wake_words: Sequence[str] = ("morph",)) -> bool:
    """Does what was transcribed along look like a finished sentence? A full stop at the end does
    not count (Whisper also puts it at sentences that were cut off).

    Not finished: it ends in a conjunction, an article, a preposition, a comma, a dash or an
    ellipsis, has fewer than three words or is only the wake word.
    """
    from ..language.understanding import norm, without_wake_word

    raw = text.strip()
    if not raw or raw.endswith((",", "-", "–", "…", "...", ":", ";")):
        return False
    rest = without_wake_word(raw, wake_words)
    words = norm(rest if rest is not None else raw).split()
    return len(words) >= 3 and words[-1] not in GOES_ON_AFTER


def name_could_still_come(text: str) -> bool:
    """What was heard so far stops in the middle of a word ("Jar", "Hey"): could the sentence still
    begin with Morph's name?
    """
    from ..language.understanding import GREETING, norm

    words = norm(text).split()
    return len(words) < 2 or len(words) < 3 and words[0] in GREETING


def is_prompt_echo(text: str, prompt: str, at_least: int = 3) -> bool:
    """With noise Whisper sometimes repeats its prompt, and that begins with Morph's name ("Morph,
    Dirigent, Claude"): nobody said that.
    """
    from ..language.understanding import norm

    said, expected = norm(text).split(), norm(prompt).split()
    return (
        at_least <= len(said) <= len(expected)
        and said[:-1] == expected[: len(said) - 1]
        and expected[len(said) - 1].startswith(said[-1])
    )


def recognition_language(settings: dict) -> str:
    """The language for Whisper from [ohr] sprache, through configuration.language: "de" or "en".

    Is read anew for every sentence, so switching over counts at once.
    """
    from ..common.configuration import language

    return language({"ohr": settings})


# what the recognition in this thread needed last: runs, seconds, warm, loading (Ear._handle)
_RUN = threading.local()


def most_tokens(sound: Any) -> int | None:
    """How much can have been said in this sound? None: as much as Whisper likes to write."""
    tokens = TOKENS_EXTRA + round(TOKENS_PER_S * len(sound) / RATE)
    return tokens if tokens <= TOKENS_LIMITED_TO else None


def _run_whisper(model: Any, sound: Any, **more: Any) -> list:
    """One run of Whisper, to the last part, and what it cost."""
    _RUN.runs, clock = getattr(_RUN, "runs", 0) + 1, getattr(_RUN, "clock", time.monotonic)
    start = clock()
    try:
        # only here is it computed
        parts = list(
            model.transcribe(
                sound,
                beam_size=1,
                condition_on_previous_text=False,
                max_new_tokens=most_tokens(sound),
                **more,
            )[0]
        )
        _RUN.warm = max(
            getattr(_RUN, "warm", 0.0),
            *(getattr(part, "temperature", None) or 0.0 for part in parts),
            0.0,
        )
        return parts
    finally:
        _RUN.seconds = getattr(_RUN, "seconds", 0.0) + clock() - start


def transcribe(model: Any, sound: Any, language: str, prompt: str, **more: Any) -> str:
    parts = _run_whisper(
        model,
        sound,
        language=language,
        vad_filter=True,
        initial_prompt=prompt,
        no_speech_threshold=0.5,
        **more,
    )
    return " ".join(part.text.strip() for part in parts if part.no_speech_prob < 0.7).strip()


def only_stop(
    model: Any, sound: Any, language: str, prompt: str, wake_words: Sequence[str] = ("morph",)
) -> str:
    """Once more without the speech filter, which can take a single short word for noise.

    But out of noise this way easily comes an invented sentence: that is why only what stops Morph
    counts here.
    """
    from ..language.understanding import means_stop, without_wake_word

    parts = _run_whisper(
        model,
        sound,
        language=language,
        vad_filter=False,
        initial_prompt=prompt,
        no_speech_threshold=None,
        temperature=0.0,
    )
    text = " ".join(part.text.strip() for part in parts).strip()
    rest = without_wake_word(text, wake_words)
    return text if len(text.split()) <= 5 and means_stop(text if rest is None else rest) else ""


def short_name(device: str) -> str:
    """'Mikrofon (2- Webcam-HD-20X1 Audi' becomes 'Webcam-HD-20X1'.

    Without the number that Windows changes when it is plugged in elsewhere.
    """
    import re

    bracket = re.search(r"\(([^)]*)", device)
    inside = re.sub(r"^\d+-\s*", "", (bracket[1] if bracket else device)).strip()
    # only up to the first special character: what is not in the name in one piece ("RealtekR")
    # would never be found again
    words = next((part for part in re.split(r"[^\w .\-]", inside) if part.strip()), "?").split()
    return words[0] if len(words[0]) >= 6 else " ".join(words[:2])


def remember_microphone(file: Path, name: str) -> bool:
    """Write the microphone into einstellungen.toml, the comment stays."""
    from ..common.configuration import save_value

    return save_value(file, "ohr", "mikrofon", name)


def to_16k(block: Any, rate: int) -> Any:
    import numpy as np

    if rate == RATE:
        return block
    length = max(int(round(len(block) * RATE / rate)), 1)
    return np.interp(np.linspace(0, len(block) - 1, length), np.arange(len(block)), block).astype(
        np.float32
    )


def prompt_words(settings: dict, default: str) -> str:
    """Words that the recognition should know: [ohr] woerter (otherwise the default), before it
    every wake word that is missing there.
    """
    set_words = settings.get("woerter")
    own_words = set_words if isinstance(set_words, str) and set_words.strip() else default
    wake = [
        str(word).capitalize()
        for word in settings.get("weckwoerter", [])
        if str(word).lower() not in own_words.lower()
    ]
    return ", ".join(wake + [own_words]) if wake else own_words


class Ear:
    """Delivers spoken sentences as (text, with key, seconds, own, end of sentence, how, number) in
    `sentences`.

    own: the sentence was recorded completely or partly while Morph itself was speaking (or shortly
    afterwards). In the mode "immer" only "Stopp" counts of that. end of sentence: the last block of
    speech or letting go of the key (clock like _clock). how: "mitschrift" (recognised already while
    speaking) or "ganz". number: number of the recording.
    """

    # Prompt for Whisper per language (initial_prompt): names and words from the tasks, so that
    # "Notepad" does not become "no pet". Short and only single words, no whole commands: with noise
    # Whisper sometimes repeats the prompt. [ohr] woerter replaces the default in both languages.
    PROMPT_PER_LANGUAGE = {
        "de": "Morph, Dirigent, Claude, Claude Code, VS Code, Spotify, Chrome, Brave, Edge, "
        "YouTube, Wikipedia, Editor, Rechner, "
        "Paint, Word, Excel, Explorer, Stoppuhr, Videomodus, Merkzettel, Tafel, Ordner-Modus, "
        "Persistent-Modus, Ablauf, Effort, an, aus.",
        "en": "Morph, Claude, Claude Code, VS Code, Spotify, Chrome, Brave, Edge, YouTube, "
        "Wikipedia, Notepad, Calculator, Paint, "
        "Word, Excel, File Explorer, stopwatch, video mode, notes, board, folder mode, persistent "
        "mode, workflow, effort, on, off.",
    }
    PROMPT = PROMPT_PER_LANGUAGE["de"]
    # from the main program, as long as the app shows the bar beside the microphone: gets every
    # volume, even if Morph is not listening right now
    on_volume: Callable[[float], object] | None = None
    # from the main program, only on the graphics card: recognises whole sentences in the other
    # language (spoken_language.SpokenLanguage)
    spoken_language: SpokenLanguage | None = None
    # from the main program: is a countdown running right now? Then every "Nein" must be heard
    countdown_runs = staticmethod(lambda: False)
    # at the start: there is no microphone ("kein_mikrofon"), or Windows blocks it ("gesperrt"), and
    # Morph waits for it (core/microphones.py)
    missing = ""
    # microphone closed right now; it did not open the last time; the recording that was begun does
    # not count any more
    _closed = _failed = _discard = False
    _stream: Any = None  # of sounddevice, None before the start

    def __init__(
        self,
        recogniser: Any,
        settings: dict,
        key_pressed: Callable[[], bool],
        on_level: Callable[[float], object] = lambda w: None,
        speaking: threading.Event | None = None,
        awake: threading.Event | None = None,
        on_hint: Callable[[str], object] = print,
        sounding: threading.Event | None = None,
        too_long: Callable[[float], object] = lambda seconds: None,
        on_error: Callable[[Exception], object] = print,
        on_part: Callable[[str, bool, bool, int], object] | None = None,
        on_pause: Callable[[bool, bool, int], object] | None = None,
        on_end: Callable[[bool, bool, int, float], object] | None = None,
        on_nothing: Callable[[int | None], object] | None = None,
    ) -> None:
        self.recogniser, self.settings, self.key, self.on_level, self.on_hint = (
            recogniser,
            settings,
            key_pressed,
            on_level,
            on_hint,
        )
        # wake words from the settings, in addition [ohr] woerter (old, for tests)
        self.PROMPT = prompt_words(settings, self.PROMPT)
        # too_long(seconds): recording with the key too long; on_error(error): in the loop
        self.too_long, self.on_error = too_long, on_error
        # when the microphone last delivered something (if it stays silent, the main program
        # notices)
        self.last_block: float | None = None
        # volume of the last second without the key
        self._recent_volumes: collections.deque = collections.deque(maxlen=33)
        self.speaking, self.awake = speaking or threading.Event(), awake or threading.Event()
        self.sounding = sounding or self.speaking  # when sound really comes out of the loudspeaker
        self._last_sounding = -1e9
        self._clock = time.monotonic
        self.sentences: queue.Queue = queue.Queue()
        self._sound: queue.Queue = queue.Queue(maxsize=400)
        self._to_recognise: queue.Queue = queue.Queue(maxsize=8)
        self.listening = threading.Event()
        # is transcribing a sentence with the talk key right now: the figure is thinking
        self.recognising_key = threading.Event()
        self.rate = RATE
        if settings["immer_zuhoeren"]:
            self.listening.set()
        # Transcribing along: off until the main program knows that the recognition runs on the
        # graphics card (too slow on the processor). on_part(text, with_key, own, number) comes from
        # the recognising thread, on_pause(with_key, own, number) from the thread of the ear (in a
        # pause and when letting go of the key; must return at once). Both only for the emergency
        # stop and the first image, never for tasks or fixed commands: those exist only from the
        # final result in `sentences`.
        self.transcribes_along = False
        self.on_part = on_part or (lambda text, with_key, own, number: None)
        self.on_pause = on_pause or (lambda with_key, own, number: None)
        # on_end(with_key, own, number, moment): from the thread of the ear, as soon as a recording
        # is over, before the recognition (stopwatch)
        self.on_end = on_end or (lambda with_key, own, number, t: None)
        # on_nothing(number): this recording becomes no sentence (too short, recognition empty,
        # recognition overloaded); the stopwatch stops
        self.on_nothing = on_nothing or (lambda number: None)
        # recordings in which somebody spoke but that are not yet in `sentences` as a sentence
        self._on_the_way = 0
        self._number = 0  # number of the running recording
        # state of the running recording (only the thread of the ear writes)
        self._recording: Any = None
        # one slot: the newest part that is still to be recognised
        self._part_job: dict | None = None
        # the part recognised last (nr, n, text); replaced by the recognising thread
        self._part_done: dict | None = None
        # for _hand_over: end of sentence, number, part to take over
        self._end_info: dict | None = None
        # one slot: the last bit of a running recording in which the name was perhaps said
        self._name_job: dict | None = None
        # from the main program: could Morph interrupt the user now?
        self.may_interrupt = lambda: False
        # from the main program, called from the recognising thread: True if the user addresses
        # Morph in it
        self.on_name = lambda text, number, echo: False
        # from the main program: is what is being said without the key right now meant for Morph?
        # Then the figure moves with the voice
        self.is_meant = lambda: False
        # from the main program: could Claude start reading now already?
        self.worth_early = lambda: False
        # from the main program, called from the thread of the ear: with the key somebody is
        # speaking. True: arrived, do not report again
        self.on_speaking = lambda number: False
        self._lock = threading.Lock()
        self._wake_up = threading.Event()  # wakes the recognising thread
        self.on_cpu = False  # set by the main program; then CPU_TOO_SLOW_S and CPU_OWN_MAX_S count
        # from the main program: returns a model for the processor, None: there is none
        self.on_full_card = lambda: None
        # after two slow sentences in a row, called from the recognising thread
        self.on_too_slow = lambda seconds: None
        self._slow_ones = 0
        # numbers of the recordings with the key that only have the rights of the wake word: held
        # longer than KEY_RIGHTS_S, or only Morph's own voice in them
        self.without_key_rights: collections.deque = collections.deque(maxlen=8)
        # number of the recording -> when it began, for the last few: an "abschicken" counts only
        # for the card that was already there then
        self.began_at: dict[int, float] = {}
        # numbers of the recordings in which somebody spoke while Morph's own voice was neither
        # sounding nor echoing
        self.spoken_over: collections.deque = collections.deque(maxlen=8)
        # from the main program: spoken with the key, but no word recognised
        self.on_not_understood = lambda: None
        self.report = lambda event, **fields: None  # from the main program: a line for the log
        self._losses: dict[tuple, list] = {}  # (reason, busy) -> [since when, lines, only counted]
        # (number, length) of the recording in which a "Stopp" was already looked for
        self._listened_again: tuple[int, int] | None = None
        self._dropped_blocks = 0  # blocks for which there was no room any more
        # something below the threshold that can be heard right now
        self._quiet_sound: dict | None = None
        # since when Morph's own voice has been heard without a pause
        self._sounding_since: float | None = None

    def start(self) -> None:
        self._open_stream()
        threading.Thread(target=self._loop, daemon=True).start()
        threading.Thread(target=self._recognise_loop, daemon=True).start()

    def restart(self, fresh: bool = False) -> bool | None:
        """The microphone delivered nothing any more, or there is another one: close the input
        stream and open it anew (the threads go on).

        fresh: read the devices anew before. Only if nothing sounds right now and no countdown runs,
        otherwise False. None: it did not work.
        """
        with audio_inputs.exclusive_portaudio():
            disturbs = self.sounding.is_set() or self.countdown_runs()
            if fresh and disturbs:
                return False
            self._closed = True
            try:
                return self._restart(fresh or (self._failed and not disturbs))
            finally:
                self._closed = False

    def _restart(self, fresh: bool) -> bool | None:
        old, self._stream = getattr(self, "_stream", None), None
        try:
            if old is not None:
                old.stop()
                old.close()
        except Exception:
            pass
        try:
            if fresh:
                audio_inputs.read_anew()
            self.rate = RATE
            self._open_stream()
            self._failed, self._discard = False, True
            return True
        except Exception as error:
            self._failed = True
            self.on_error(error)
            return None

    def device_name(self) -> str:
        """The name of the microphone through which Morph is hearing right now."""
        try:
            import sounddevice as sd

            with audio_inputs.exclusive_portaudio():
                return str(sd.query_devices(self._stream.device, "input")["name"])
        except Exception:
            return "?"

    def close(self) -> None:
        """Close the ear (ending Morph): do not listen any more, close the input stream."""
        self.listening.clear()
        with audio_inputs.exclusive_portaudio():  # the watch may be restarting it
            try:
                if getattr(self, "_stream", None) is not None:
                    self._stream.stop()
                    self._stream.close()
            except Exception:
                pass

    def _open_stream(self) -> None:
        import sounddevice as sd

        device = None
        if self.settings["mikrofon"]:
            device = next(
                (
                    i
                    for i, device_info in enumerate(sd.query_devices())
                    if device_info["max_input_channels"] > 0
                    and self.settings["mikrofon"].lower() in device_info["name"].lower()
                ),
                None,
            )

        def take_in(samples: Any, *_: object) -> None:
            if not self._sound.full():
                self._sound.put_nowait(samples[:, 0].copy())
            else:
                self._dropped_blocks += 1

        try:
            self._stream = sd.InputStream(
                samplerate=RATE,
                channels=1,
                dtype="float32",
                blocksize=480,
                device=device,
                callback=take_in,
            )
        # some drivers cannot do 16 kHz: then record in their own rate and convert
        except Exception:
            self.rate = int(sd.query_devices(device, "input")["default_samplerate"])
            self._stream = sd.InputStream(
                samplerate=self.rate,
                channels=1,
                dtype="float32",
                blocksize=self.rate // 33,
                device=device,
                callback=take_in,
            )
        self._stream.start()
        self.last_block = time.monotonic()

    def _loop(self) -> None:
        """Only collect and cut sound, never recognise here: so the talk key is never missed."""
        floor, silent, key_before, peak, own = 0.004, 0.0, False, 0.0, False
        blocks: list = []
        while True:
            raw = self._sound.get()
            self.last_block = time.monotonic()
            if self._dropped_blocks and self._sound.qsize() < 200:
                dropped, self._dropped_blocks = self._dropped_blocks, 0
                self._missed("der PC kam nicht nach", {"dauer_s": round(dropped * 0.03, 2)})
            try:
                floor, blocks, silent, key_before, peak, own = self._take_block(
                    raw, floor, blocks, silent, key_before, peak, own
                )
            # an error in one block must never silence the ear (the thread would die without a word)
            except Exception as error:
                self.on_error(error)
                blocks, silent, key_before, peak, own, self._recording = (
                    [],
                    0.0,
                    False,
                    0.0,
                    False,
                    None,
                )

    def _take_block(
        self,
        raw: Any,
        floor: float,
        blocks: list,
        silent: float,
        key_before: bool,
        peak: float,
        own: bool,
    ) -> tuple[float, list, float, bool, float, bool]:
        """One block of sound: returns the new state (floor, blocks, silent, key_before, peak, own).

        The state for transcribing along is in self._recording (only this thread writes it).
        """
        import numpy as np

        # opened anew: half a sentence from before is no task, and what follows while the key is
        # still held is none either
        if self._discard:
            self._missed("Mikrofon neu geöffnet", self._trace())
            blocks, silent, peak, own, self._recording = [], 0.0, 0.0, False, None
            if self.key():
                return floor, blocks, silent, True, peak, own
            self._discard = False
            if key_before:  # spoken with the key and nothing arrived: never silent
                self.on_not_understood()
            key_before = False
        block = to_16k(raw, self.rate)
        if self.sounding.is_set():
            self._last_sounding = self._clock()
            self._sounding_since = (
                self._last_sounding if self._sounding_since is None else self._sounding_since
            )
        else:
            self._sounding_since = None
        echoing = self.echoes()
        volume = float(np.sqrt((block**2).mean()))
        if self.on_volume is not None:
            self.on_volume(volume)
        key_down = self.key()
        if key_down and not key_before:
            self._missed("Sprechtaste gedrückt", self._trace())
            # what ran without the key (a video for example) never belongs in a recording with the
            # key
            blocks, silent, peak = [], 0.0, 0.0
            self._new(True)
        if key_down:
            self.on_level(min(volume * 12, 1.0))
            peak = max(peak, volume)
        if key_down or key_before:  # talk key: record everything until it is let go
            if key_down:
                blocks.append(block)
                if len(blocks) > KEY_MAX_S * RATE // max(len(block), 1):
                    blocks.pop(0)  # more than that is dropped anyway
                    if self._recording is not None:
                        self._recording["ganz"] = False  # parts no longer fit the recording
                self._along(blocks, block, volume, floor, False)
            elif blocks:
                duration = sum(map(len, blocks)) / RATE
                # a short tap (interrupting the voice) is no error
                if duration >= 1.5 and peak < 0.002:
                    self.on_hint(
                        f"Taste {duration:.1f} s gehalten, aber das Mikrofon lieferte nur Stille "
                        f"(Spitze {peak:.4f}). "
                        "Ist das Headset an, und dürfen Desktop-Apps ans Mikrofon "
                        "(Windows-Einstellungen, Datenschutz "
                        "und Sicherheit, Mikrofon)? Prüfen: uv run morph pruefen mikrofon"
                    )
                elif duration < KEY_MAX_S:  # held longer means: the key is stuck, no task
                    if self._recording is not None and (
                        duration >= KEY_RIGHTS_S
                        or self._recording["hall_n"]
                        and self._recording["laut_n"] < SPEAKING_BLOCKS
                    ):
                        # it was only loud while Morph itself was speaking or echoing: an
                        # "abschicken" in it is no yes
                        self.without_key_rights.append(self._recording["nr"])
                    # end of the sentence with the key: letting go
                    self._finish(self._clock(), False)
                    self._hand_over(np.concatenate(blocks), True)
                else:
                    self.too_long(duration)  # never silent: Morph says why nothing happens
                blocks = []
                self._recording = None
            key_before = key_down
            return floor, blocks, silent, key_before, peak, own
        if not self.listening.is_set() or (
            (self.sounding.is_set() or echoing) and not self.settings.get("waehrend_sprechen", True)
        ):
            self._missed("hört nicht mehr zu", self._trace())
            # with loudspeakers instead of a headset: do not listen to itself
            blocks, silent, own = [], 0.0, False
            self._recording = None
            return floor, blocks, silent, key_before, peak, own
        # Listening all the time: a simple volume threshold above the background noise. The
        # background noise rises at most to the quietest block of the last second, by at most 1 %
        # per block: when speaking there are always quiet spots between the words, so it does not
        # rise with it (otherwise speech counted as silence after about 10 s, a long task was cut in
        # the middle of the sentence and the rest without "Morph" was lost). Steady noise (music,
        # fan) raises it within a few seconds. It may always sink.
        self._recent_volumes.append(volume)
        quietest = min(self._recent_volumes)
        if quietest > floor:
            floor = min(floor * 1.01, quietest)
        elif volume < floor:
            floor = floor * 0.995 + volume * 0.005
        speech = volume > max(floor * 3.2, 0.006)
        self._watch_quiet_sound(volume, floor, speech or bool(blocks))
        if speech or blocks:
            if not blocks:
                self._new(False)
            blocks.append(block)
            own = own or echoing
            silent = 0.0 if speech else silent + len(block) / RATE
            duration = sum(map(len, blocks)) / RATE
            self._along(blocks, block, volume, floor, own)
            if self.is_meant():
                self.on_level(min(volume * 12, 1.0))
            # end of the sentence more cleverly: shorter if the sentence sounds finished
            limit = END_SHORT_S if self._may_end_early() else END_S
            if (silent > limit and duration > 0.6) or duration > WITHOUT_KEY_MAX_S:
                # end of the sentence without the key: the last block of speech
                self._finish((self._recording or {}).get("sprache_t") or self._clock(), own)
                self._hand_over(np.concatenate(blocks), False, own)
                blocks, silent, own = [], 0.0, False
                self._recording = None
        return floor, blocks, silent, key_before, peak, own

    # -- transcribing along (only on the graphics card) -------------------------------------------
    def _new(self, with_key: bool) -> None:
        """A new recording begins."""
        self._number += 1
        # new instead of changed: the main program reads it at the same time
        self.began_at = {
            **{
                number: moment
                for number, moment in self.began_at.items()
                if number > self._number - 16
            },
            self._number: self._clock(),
        }
        self._recording = {
            "nr": self._number,
            "taste": with_key,
            "n": 0,
            "sprache_n": 0,
            "sprache_t": None,
            "still": 0.0,
            "job_n": -1,
            "job_pause": False,
            "ruhig": True,
            "frueh": False,
            "ganz": True,
            "laut_n": 0,
            "hall_n": 0,
            "weck_n": 0,
            "gerufen": False,
            "kopf": not with_key,
            "kopf_laeuft": False,
            "voraus_n": AHEAD_WITH_KEY_S * RATE,
            "spitze": 0.0,
            "schwelle": 0.0,
            "lauf": 0,
            "luecke": 0,
            "wort": 0,
            # Morph was speaking already, and the microphone did not hear it (headset): this
            # is the user
            "mitten": self._sounding_since is not None
            and self._clock() - self._sounding_since > 0.5,
        }

    def _along(self, blocks: list, block: Any, volume: float, floor: float, own: bool) -> None:
        """After every block of a recording: keep the state and, if it is time, order a part.

        Only one slot, the newest wins; never wait. In a pause the main program is told (prepare the
        first image).
        """
        recording = self._recording
        if recording is None:
            return
        recording["n"] += len(block)
        threshold = max(floor * 3.2, 0.006)  # the same as for the end of the sentence
        if volume > recording["spitze"]:
            recording["spitze"], recording["schwelle"] = volume, threshold
        if volume > threshold:
            # laut_n: only what is surely not Morph's own voice
            recording["hall_n" if self.echoes() else "laut_n"] += 1
            recording["sprache_n"], recording["sprache_t"], recording["still"] = (
                recording["n"],
                self._clock(),
                0.0,
            )
            recording["lauf"], recording["luecke"] = (
                recording["lauf"] + 1 if recording["luecke"] <= WORD_GAP_BLOCKS else 1,
                0,
            )
            recording["wort"] = max(recording["wort"], recording["lauf"])
        else:
            recording["still"] += len(block) / RATE
            recording["luecke"] += 1
        # stricter: something quiet after the part also forbids taking it over
        if volume > max(floor * 1.6, 0.003):
            recording["ruhig"] = False
        if (
            recording["taste"]
            and recording["voraus_n"] is not None
            and recording["n"] >= recording["voraus_n"]
            and recording["laut_n"] >= AHEAD_LOUD_BLOCKS
        ):
            try:
                # something is still running: ask again in a moment
                recording["voraus_n"] = (
                    None if self.on_speaking(recording["nr"]) else recording["n"] + 0.3 * RATE
                )
            except Exception as error:  # never hold up the ear
                recording["voraus_n"] = None
                self.on_error(error)
        if (
            not self.transcribes_along
            or not recording["ganz"]
            or recording["n"] < PART_FROM_S * RATE
        ):
            return
        if (
            not recording["taste"]
            and not recording["gerufen"]
            and recording["n"] - recording["weck_n"] >= NAME_LOOK_EVERY_S * RATE
            and recording["sprache_n"] > recording["weck_n"]
            and (recording["hall_n"] or recording["n"] < NAME_WINDOW_S * RATE)
            and self.may_interrupt()
        ):
            self._order_name_look(
                blocks[-max(int(NAME_WINDOW_S * RATE / max(len(block), 1)), 1) :],
                bool(recording["hall_n"]),
            )
        elif (
            recording["kopf"]
            and not (recording["kopf_laeuft"] or own)
            and recording["laut_n"] >= OPENING_LOUD_BLOCKS
            and recording["n"] - recording["weck_n"] >= OPENING_LOOK_EVERY_S * RATE
            and (recording["still"] == 0.0 or recording["n"] < OPENING_NOT_IN_GAP_S * RATE)
            and not self.may_interrupt()
        ):
            recording["kopf"] = recording["kopf_laeuft"] = recording["n"] <= OPENING_UNTIL_S * RATE
            if recording["kopf"]:
                self._order_name_look(blocks, False, at_start=True)
        # pause after new speech: perhaps the sentence is finished
        if recording["still"] >= PAUSE_S and (
            recording["sprache_n"] > recording["job_n"]
            or recording["sprache_n"] == recording["job_n"]
            and not recording["job_pause"]
        ):
            self._order_part(blocks, True, own)
            try:
                self.on_pause(recording["taste"], own, recording["nr"])
            except Exception as error:  # never hold up the ear
                self.on_error(error)
        # "Öffne Spotify und ...": the main program wants to hear it a second time (head_start.py).
        # Never in a gap, as above
        elif (
            recording.get("mehr_n") is not None
            and recording["n"] >= recording["mehr_n"]
            and recording["still"] == 0.0
        ):
            recording["mehr_n"] = None
            self._order_part(blocks, False, own)
        elif (
            not recording["frueh"]
            and recording["job_n"] < 0
            and (
                recording["n"] >= EARLY_S * RATE
                or recording["n"] >= AHEAD_S * RATE
                and self._is_worth_early(recording, own)
            )
        ):
            self._order_part(blocks, False, own)

    def once_more(self, number: int | None) -> None:
        """From the main program, called from the recognising thread: soon one more part of this
        recording, without waiting for a pause.
        """
        recording = self._recording
        if recording is not None and recording["nr"] == number:
            recording["mehr_n"] = recording["n"] + ONCE_MORE_S * RATE

    def _order_name_look(self, blocks: list, echo: bool, at_start: bool = False) -> None:
        import numpy as np

        recording = self._recording
        recording["weck_n"] = recording["n"]
        with self._lock:
            self._name_job = {
                "nr": recording["nr"],
                "ton": np.concatenate(blocks),
                "hall": echo,
                "kopf": at_start,
            }
        self._wake_up.set()

    def _is_worth_early(self, recording: dict, own: bool) -> bool:
        """Never in a gap: if it becomes a pause, its part (and with it the end of the sentence)
        would otherwise have to wait for this one.
        """
        try:
            return (
                not recording["taste"]
                and not own
                and recording["still"] == 0.0
                and bool(self.worth_early())
            )
        except Exception as error:
            self.on_error(error)
            return False

    def _order_part(self, blocks: list, in_pause: bool, own: bool) -> None:
        import numpy as np

        recording = self._recording
        job = {
            "nr": recording["nr"],
            "n": recording["n"],
            "ton": np.concatenate(blocks),
            "mit_taste": recording["taste"],
            "eigen": own,
            "pause": in_pause,
            "stopp": in_pause and self._could_be_stop(self._trace()),
        }
        recording["job_n"], recording["job_pause"], recording["ruhig"] = (
            recording["n"],
            in_pause,
            True,
        )
        recording["frueh"] = True
        with self._lock:
            self._part_job = job
        self._wake_up.set()

    def _reusable_length(self) -> int | None:
        """May the final result be the last part?

        Only if it was made in a pause and nothing was heard afterwards (nothing quiet either).
        Returns its length in samples, otherwise None.
        """
        recording = self._recording
        if (
            recording is None
            or not recording["ganz"]
            or not recording["job_pause"]
            or not recording["ruhig"]
            or recording["sprache_n"] > recording["job_n"]
            or recording["job_n"] < 0
        ):
            return None
        return recording["job_n"]

    def _may_end_early(self) -> bool:
        """End of the sentence without the key already after END_SHORT_S: the last part is
        recognised completely, covers everything said and sounds like a finished sentence.
        """
        length, part = self._reusable_length(), self._part_done
        return (
            length is not None
            and part is not None
            and part["nr"] == self._recording["nr"]
            and part["n"] == length
            and sounds_finished(part["text"], self.settings.get("weckwoerter", ("morph",)))
        )

    def _finish(self, sentence_end: float, own: bool) -> None:
        """The recording is about to go to the recognition: what _hand_over needs to know.

        The main program is told (stopwatch; with the key also: prepare the first image while it is
        being recognised).
        """
        recording = self._recording or {}
        self._end_info = {
            "satzende": sentence_end,
            "nr": recording.get("nr"),
            "uebernehmen_n": self._reusable_length(),
            "redet": recording.get("laut_n", 0) >= SPEAKING_BLOCKS,
            "spur": self._trace(),
            "mitten": recording.get("mitten", False),
        }
        calls: list[tuple[Callable, tuple]] = [
            (self.on_end, (bool(recording.get("taste")), own, recording.get("nr"), sentence_end))
        ]
        if recording.get("taste") and self.transcribes_along:
            calls.append((self.on_pause, (True, False, recording.get("nr"))))
        for call, arguments in calls:
            try:
                call(*arguments)
            except Exception as error:  # never hold up the ear
                self.on_error(error)

    def _hand_over(self, sound: Any, with_key: bool, own: bool = False) -> None:
        info, self._end_info = self._end_info or {}, None
        trace, short = info.get("spur"), len(sound) < RATE * 0.3
        maybe_stop = self._could_be_stop(trace)
        only_own = (
            self.on_cpu
            and own
            and not (with_key or info.get("redet") or info.get("mitten"))
            and len(sound) > RATE * CPU_OWN_MAX_S
        )
        if only_own or short and not maybe_stop:
            self._missed("eigene Stimme" if only_own else "zu kurz", trace, with_key, own)
            # on the processor Morph's own voice would otherwise make the user's sentences pile up
            self._became_nothing(info.get("nr"))
            return
        job = {
            "ton": sound,
            "mit_taste": with_key,
            "eigen": own,
            "satzende": info.get("satzende", self._clock()),
            "um": self._clock(),
            "spur": trace,
            "stopp": maybe_stop,
            "kurz": short,
            "nr": info.get("nr"),
            "uebernehmen_n": info.get("uebernehmen_n"),
            "zaehlt": not own or info.get("redet", False),
        }
        if own and job["zaehlt"]:
            self.spoken_over.append(job["nr"])
        # before handing it over: the recognition is sometimes finished sooner than this line
        self._count(job, 1)
        try:
            self._to_recognise.put_nowait(job)
        except queue.Full:
            self._count(job, -1)
            self._missed("die Erkennung kam nicht nach", trace, with_key, own)
            # the recognition does not keep up: rather lose one sentence than delay everything
            self._became_nothing(job["nr"])
        self._wake_up.set()

    def _count(self, job: dict, by: int) -> None:
        if job["zaehlt"]:
            with self._lock:
                self._on_the_way += by

    def _became_nothing(self, number: int | None) -> None:
        try:
            self.on_nothing(number)
        except Exception as error:
            self.on_error(error)

    # -- what gets lost leaves a trace ------------------------------------------------------------
    def _trace(self) -> dict | None:
        """How the running recording sounded, without a word of it."""
        recording = self._recording
        return (
            None
            if recording is None
            else {
                "dauer_s": round(recording["n"] / RATE, 2),
                "laut": round(recording["spitze"], 4),
                "schwelle": round(recording["schwelle"], 4),
                "wort": recording["wort"],
            }
        )

    def _is_urgent(self) -> bool:
        """Is Morph working or speaking right now? Then it could be a "Stopp"."""
        try:
            return bool(self.may_interrupt())
        except Exception as error:  # never hold up the ear
            self.on_error(error)
            return False

    def _could_be_stop(self, trace: dict | None) -> bool:
        return (
            trace is not None
            and trace["wort"] >= WORD_BLOCKS
            and trace["dauer_s"] <= STOP_AT_MOST_S
            and self._is_urgent()
        )

    def _missed(
        self, reason: str, trace: dict | None, with_key: bool = False, own: bool = False
    ) -> None:
        """This piece becomes no sentence.

        If it sounded like speech, it is in the log. While Morph is working or speaking, it is
        counted separately: earlier noise in the room never uses up the lines for a missed "Stopp".
        """
        if trace is None or trace.get("wort", WORD_BLOCKS) < WORD_BLOCKS:
            return
        busy, now = self._is_urgent(), self._clock()
        with self._lock:
            losses = self._losses.setdefault((reason, busy), [now, 0, 0])
            if now - losses[0] >= MISSED_WINDOW_S:
                losses[0], losses[1] = now, 0
            if losses[1] >= MISSED_LINES:
                losses[2] += 1
                return
            losses[1], further, losses[2] = losses[1] + 1, losses[2], 0
        self._write_log(
            "ueberhoert",
            grund=reason,
            **{key: value for key, value in trace.items() if key != "wort"},
            taste=with_key,
            eigen=own,
            arbeitet=busy,
            **({"weitere": further} if further else {}),
        )

    def _write_log(self, event: str, **fields: Any) -> None:
        try:
            self.report(event, **fields)
        except Exception as error:  # never hold up the ear
            self.on_error(error)

    def _watch_quiet_sound(self, volume: float, floor: float, is_recording: bool) -> None:
        """Something longer clearly above the background noise that never reached the threshold:
        perhaps somebody spoke too quietly, or the microphone is set too low.
        """
        quiet = self._quiet_sound
        if is_recording:
            self._quiet_sound = None
        elif volume > max(floor * 1.6, 0.003):
            quiet = self._quiet_sound = quiet or {
                "n": 0,
                "still": 0,
                "bloecke": 0,
                "laut": 0.0,
                "schwelle": 0.0,
            }
            quiet["n"], quiet["still"], quiet["bloecke"] = quiet["n"] + 1, 0, quiet["bloecke"] + 1
            if volume > quiet["laut"]:
                quiet["laut"], quiet["schwelle"] = volume, max(floor * 3.2, 0.006)
        elif quiet is not None:
            quiet["still"], quiet["bloecke"] = quiet["still"] + 1, quiet["bloecke"] + 1
            if quiet["still"] >= TOO_QUIET_BLOCKS:
                self._quiet_sound = None
                if quiet["n"] >= TOO_QUIET_BLOCKS:
                    self._missed(
                        "unter der Schwelle",
                        {
                            "dauer_s": round((quiet["bloecke"] - quiet["still"]) * 0.03, 2),
                            "laut": round(quiet["laut"], 4),
                            "schwelle": round(quiet["schwelle"], 4),
                        },
                        own=self.echoes(),
                    )

    def _next_job(self) -> tuple[str, dict]:
        """One thread for the graphics card: final results first, then the newest part of a
        recording that is still running.
        """
        while True:
            try:
                return "ende", self._to_recognise.get_nowait()
            except queue.Empty:
                pass
            recording = self._recording
            with self._lock:
                name_job, self._name_job = self._name_job, None
            if name_job is not None and recording is not None and recording["nr"] == name_job["nr"]:
                return "weck", name_job
            with self._lock:
                job, self._part_job = self._part_job, None
            if job is not None and recording is not None and recording["nr"] == job["nr"]:
                return "teil", job
            if job is None:
                self._wake_up.wait(0.5)
                self._wake_up.clear()

    def _recognise_loop(self) -> None:
        while True:
            kind, job = self._next_job()
            try:
                self._handle(kind, job)
            except Exception as error:  # the thread must never die
                from ..common.texts import T

                print(T("kon.erkennung_fehler", fehler=error))
            finally:
                if kind == "ende":  # only now: the sentence is already in `sentences`
                    self._count(job, -1)

    _job_before = ("", 0.0, 0.0)  # what the thread recognised last: (kind, from, to)
    _recognised_before = False

    def _handle(self, kind: str, job: dict) -> None:
        """Recognise one job.

        If it takes more than a second, the log says what it was and why, as far as that can be
        measured: everything else waits that long, also a "Stopp".
        """
        _RUN.runs, _RUN.seconds, _RUN.warm, _RUN.loading, _RUN.clock = (
            0,
            0.0,
            0.0,
            None,
            self._clock,
        )
        start, cpu, was_cpu = self._clock(), time.thread_time(), self.on_cpu
        try:
            {
                "ende": self._recognise_end,
                "teil": self._recognise_part,
                "weck": self._recognise_name,
            }[kind](job)
        finally:
            end, name, idle = (
                self._clock(),
                {"ende": "Ende", "teil": "Teil", "weck": "Name"}[kind],
                start - self._job_before[2],
            )
            duration, cpu, first = (
                end - start,
                time.thread_time() - cpu,
                not self._recognised_before,
            )
            self._job_before, self._recognised_before = (
                (name, start, end),
                self._recognised_before or _RUN.runs > 0,
            )
            if duration > SLOW_S:
                sound_s = len(job["ton"]) / RATE
                # wartet: the thread itself hardly computed, the time went to the graphics card or
                # to others
                why = (
                    "hauptprogramm"
                    if _RUN.seconds + (_RUN.loading or 0.0) < duration / 2
                    else "karte_voll"
                    if _RUN.loading is not None
                    else "erste"
                    if first
                    else "prozessor"
                    if was_cpu
                    else "wiederholt"
                    if _RUN.runs > 1 or _RUN.warm > 0
                    else "langer_ton"
                    if sound_s >= LONG_SOUND_S
                    else "rechnet"
                    if cpu > duration / 2
                    else "wartet"
                )
                self._write_log(
                    "erkennung_langsam",
                    art=name,
                    warum=why,
                    dauer_s=round(duration, 2),
                    davon_hoeren_s=round(_RUN.seconds, 2),
                    ton_s=round(sound_s, 2),
                    laeufe=_RUN.runs,
                    cpu_s=round(cpu, 2),
                    **({} if first else {"pause_s": round(idle, 1)}),
                    # laden: the card was full, and the model for the processor had to be
                    # fetched first
                    **({} if _RUN.loading is None else {"davon_laden_s": round(_RUN.loading, 2)}),
                )

    def echoes(self) -> bool:
        """Is Morph's own voice sounding right now, or still echoing?"""
        return self._clock() - self._last_sounding < ECHO_S

    def deaf(self) -> bool:
        """Does the microphone deliver nothing right now (unplugged, fallen asleep, being opened
        anew)? Then Morph does not hear a "Nein" either.
        """
        return (
            self._closed
            or bool(self.missing)
            or (self.last_block is not None and time.monotonic() - self.last_block > DEAF_S)
        )

    def talking(self) -> bool:
        """Is somebody speaking right now, is it still being recognised, or has the main program not
        given out the sentence yet (it reports that with sentences.task_done)?

        A "Warte" is a sentence only about a second after the word: no countdown may run out
        meanwhile. Morph's own voice does not count, a single crack does not either.
        """
        recording = self._recording
        return (
            self._on_the_way > 0
            or self.sentences.unfinished_tasks > 0
            or (recording is not None and recording["laut_n"] >= SPEAKING_BLOCKS)
        )

    def running_sentence(self, without_own: bool = False) -> int | None:
        """Number of the recording without the key in which somebody is speaking right now.

        None: none, or the microphone delivers nothing any more. without_own: without Morph's own
        voice.
        """
        recording = self._recording
        return (
            recording["nr"]
            if recording is not None
            and not recording["taste"]
            and recording["laut_n"] + (0 if without_own else recording["hall_n"]) >= SPEAKING_BLOCKS
            and not self.deaf()
            else None
        )

    def prompt(self, language: str | None = None) -> str:
        """The prompt for the recognition in the language that applies right now ([ohr] sprache,
        fresh every time); [ohr] woerter replaces the default in both languages, wake words are
        always added.
        """
        language = language or recognition_language(self.settings)
        return prompt_words(
            self.settings, self.PROMPT_PER_LANGUAGE.get(language, self.PROMPT_PER_LANGUAGE["de"])
        )

    def _transcribe(self, sound: Any, for_name: bool = False) -> str:
        """for_name: just a look for the name, surely in the set language (Morph's own voice is
        still mixed in) and in a single try: the next look or the end of the sentence listens
        properly. If the graphics card is full, Morph would be deaf otherwise, also for "Stopp":
        then on the processor from now on, the same sentence once more.
        """
        language = recognition_language(self.settings)
        tries = {"temperature": 0.0} if for_name else {}
        transcribe_now = (
            transcribe
            if for_name or self.on_cpu or self.spoken_language is None
            else self.spoken_language.transcribe
        )
        try:
            return transcribe_now(self.recogniser, sound, language, self.prompt(language), **tries)
        except Exception as error:
            if self.on_cpu or not memory_is_full(error):
                raise
            start = (clock := getattr(_RUN, "clock", time.monotonic))()
            cpu_model = self.on_full_card()
            # also if in vain: both come from the full card and not from the main program
            _RUN.loading = clock() - start
            if cpu_model is None:
                raise
            # transcribing along is too slow on the processor
            self.recogniser, self.on_cpu, self.transcribes_along = cpu_model, True, False
        return transcribe(self.recogniser, sound, language, self.prompt(language), **tries)

    def _recognise_part(self, job: dict) -> None:
        text = self._really_said(self._transcribe(job["ton"]))
        if not text and job.get("stopp"):
            text = self._listen_again(job, job["n"])
        self._part_done = {"nr": job["nr"], "n": job["n"], "text": text}
        if text:
            self.on_part(text, job["mit_taste"], job["eigen"], job["nr"])

    def _listen_again(self, job: dict, length: int) -> str:
        """Short and loud while Morph is working or speaking, and the recognition found no word in
        it: was it a "Stopp"? Once per piece, and never if something is already waiting on the
        processor.
        """
        if (
            self._listened_again == (job["nr"], length)
            or self.on_cpu
            and not self._to_recognise.empty()
        ):
            return ""
        self._listened_again = (job["nr"], length)
        language = recognition_language(self.settings)
        return self._really_said(
            only_stop(
                self.recogniser,
                job["ton"],
                language,
                self.prompt(language),
                self.settings.get("weckwoerter", ("morph",)),
            )
        )

    def _really_said(self, text: str) -> str:
        return "" if is_prompt_echo(text, self.prompt()) else text

    def _recognise_name(self, job: dict) -> None:
        recording, text = self._recording, self._transcribe(job["ton"], for_name=True)
        text = "" if is_prompt_echo(text, self.prompt(), 2) else text
        called = bool(text) and self.on_name(text, job["nr"], job["hall"])
        if recording is None or recording["nr"] != job["nr"]:
            return
        recording["gerufen"] = recording["gerufen"] or called
        # does the sentence begin with the name? Otherwise again at once, as long as it could still
        # come
        if job.get("kopf"):
            recording["frueh"], recording["kopf"], recording["kopf_laeuft"] = (
                recording["frueh"] or called,
                not called and name_could_still_come(text),
                False,
            )

    def is_recording(self, number: int | None) -> bool:
        """Is this recording still running, or is it not given out as a sentence yet?"""
        recording = self._recording
        return (
            recording is not None
            and recording["nr"] == number
            or self._on_the_way > 0
            or self.sentences.unfinished_tasks > 0
        )

    def _check_speed(self, seconds: float, sound_s: float) -> None:
        """Only on the processor: two slow sentences in a row mean the model is too large for this
        PC.
        """
        if not self.on_cpu:
            return
        self._slow_ones = self._slow_ones + 1 if seconds > CPU_TOO_SLOW_S and sound_s <= 15 else 0
        if self._slow_ones >= 2:
            self._slow_ones = 0
            self.on_too_slow(seconds)

    def _recognise_end(self, job: dict) -> None:
        self.awake.set()
        if job["mit_taste"]:
            self.recognising_key.set()
        start, how, reason = time.monotonic(), "ganz", "kein Wort erkannt"
        # without this line nobody would know why a yes arrives seconds too late
        if (queued_at := job.get("um")) is not None and (
            self._clock() - queued_at > LATE_S or queued_at - job["satzende"] > END_S + LATE_S
        ):
            self._write_log(
                "erkennung_spaet",
                wartete_s=round(self._clock() - queued_at, 2),
                aufnahme_s=round(queued_at - job["satzende"], 2),
                stau_s=round(self._sound.qsize() * 0.03, 2),
                # what the thread was still busy with
                **(
                    {
                        "davor": self._job_before[0],
                        "davor_s": round(self._job_before[2] - self._job_before[1], 2),
                    }
                    if self._job_before[0] and self._job_before[2] > queued_at
                    else {}
                ),
            )
        try:
            part = self._part_done
            if (
                job["uebernehmen_n"] is not None
                and part is not None
                and part["nr"] == job["nr"]
                and part["n"] == job["uebernehmen_n"]
                and part["text"]
            ):
                # recognised already while speaking, nothing was heard afterwards
                text, how = part["text"], "mitschrift"
            else:
                # under 0.3 s only a "Stopp" counts
                raw = "" if job.get("kurz") else self._transcribe(job["ton"])
                text = self._really_said(raw)
                if not text:
                    reason = "nur sein Vorlauf erkannt" if raw else reason
                    text = self._listen_again(job, job["uebernehmen_n"]) if job.get("stopp") else ""
        except Exception as error:
            text, reason = "", f"Fehler: {type(error).__name__}"
            from ..common.texts import T

            print(T("kon.erkennung_fehler", fehler=error))
        finally:
            self.awake.clear()
        self._check_speed(time.monotonic() - start, len(job["ton"]) / RATE)
        if text:
            self.sentences.put(
                (
                    text,
                    job["mit_taste"],
                    round(time.monotonic() - start, 2),
                    job["eigen"],
                    job["satzende"],
                    how,
                    job["nr"],
                )
            )
        else:
            self._missed(reason, job.get("spur"), job["mit_taste"], job["eigen"])
            self._became_nothing(job["nr"])
            # never silent if somebody really spoke
            if job["mit_taste"] and len(job["ton"]) >= NOT_UNDERSTOOD_FROM_S * RATE:
                self.on_not_understood()
        # only after handing it over: otherwise the figure would briefly be at "ruht"
        self.recognising_key.clear()
