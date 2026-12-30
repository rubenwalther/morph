"""Speaking: Google Chirp (Algenib) if there is a key, otherwise Piper or the voice of Windows.

Language: every voice speaks only its own language. Which one counts, texts.current_language()
says at the moment a sentence comes in (say); it stays like that, even if the task is over before
the sentence can be heard. Chirp takes the same voice in this language (de-DE-...-Algenib becomes
en-US-...-Algenib), Piper only a model with a fitting language in its name (de_DE-thorsten-high only
in German; if an en_... model lies beside it, that one speaks English), Windows a voice in this
language. If the user has chosen one (voices.py), it comes first; if it fails, the order above
counts. In video mode with [buehne] video_stumm (default) Morph does not speak at all, the speech
bubble goes on showing the text.

Sentence by sentence: while the first one can be heard, the second one is already being made. The
text of a sentence appears when it can be heard, not before (show). One thread makes the sound, a
second one plays it, and only this second one touches the playback: in earlier versions, whoever
interrupted stopped it too, and two threads closed the same stream (probably the crash with code
3221225477).

Not everything Morph has to say must be heard. What a sentence is for, the main program says
(what_for), and whether it can then be heard is decided only when it would be its turn (_only_show):
until then the video may have started. Otherwise it stands beside the figure to be read (to_read).
- ANSWER, always aloud: the user asked something and wants to hear it
- CARD, always aloud: it does not go on without the user, or something happens by itself in a
  moment; whoever watches a video does not look at the figure, and the task would stand still or run
  out
- URGENT, always aloud: something is broken, and the user would not notice otherwise
- RESULT, never into a video: the last sentence of a task that was no question
- ASIDE, never into a video, and never if Morph is to talk little: confirmation, progress,
  suggestion, everything else

If the voice is switched off completely, everything is only shown.
"""

from __future__ import annotations

import base64
import collections
import contextlib
import itertools
import json
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from concurrent.futures import CancelledError, Future
from concurrent.futures import TimeoutError as NotYet
from pathlib import Path
from typing import Any

from . import voices
from .audio_inputs import exclusive_portaudio

NOT_SPOKEN = re.compile(r"https?://\S+|\[\d+\]|[*_#`>|]")


# No end of a sentence although there is a full stop: "z.B.", "Dr.", "am 22. Dezember"
ABBREVIATION = re.compile(
    r"(?:^|[\s(.])(?:\w|\d+|ca|bzw|usw|vgl|inkl|evtl|Nr|Dr|Prof|St|Mr|Mrs|Ms|vs|etc)\.$", re.I
)
SENTENCE_END = re.compile(r"[.!?…]+[\"»“”')\]]*\s+")
SHORT = 18  # characters: "Ja." or "Gut." is spoken together with the next sentence
# if the voice needs longer (first sentence after the start), the text appears before it
BUBBLE_AT_LATEST_S = 1.2
KEEP_SOUND_S = 60.0  # this long a finished sound is kept when the store is full
# Morph waits no longer for Google: then Piper or Windows speaks, and no new sentence gets stuck
# behind it
CHIRP_S = 6.0
# at most this many sentences are made in advance; what is beyond that is made when it is its turn
STORE_MAX = 40
ANSWER, CARD, URGENT, RESULT, ASIDE = "antwort", "karte", "dringend", "ergebnis", "nebenbei"
# if something has been sounding only for a moment, a sentence that is not urgent waits at most this
# long: then it is a video or over already
MAYBE_SOUND_S = 2.2
# whoever talks into a sentence after this much of it has understood what it was about
HEARD_S = 1.2
# this long a sentence that was only shown counts as just said: whoever wants to listen for the
# answer afterwards has set that up by then
SHOWN_S = 0.3


def to_be_heard(text: str) -> str:
    return re.sub(r"\s+", " ", NOT_SPOKEN.sub(" ", text)).strip()


def spoken_pieces(text: str) -> list[tuple[str, str]]:
    """Sentence by sentence (what is said, what is shown with it).

    A link is not read out, but it is in the speech bubble all the same.
    """
    found, pending = [], ""
    for sentence in split_sentences(re.sub(r"\s+", " ", voices.with_full_stops(text))):
        shown, heard = f"{pending} {sentence}".strip(), to_be_heard(sentence)
        pending = "" if re.search(r"\w", heard) else shown
        if not pending:
            found.append((heard, shown))
    if pending:
        found = (
            [*found[:-1], (found[-1][0], f"{found[-1][1]} {pending}")] if found else [("", pending)]
        )
    return found


def piece_ends(text: str) -> list[int]:
    """Where in the text a piece ends that sounds good spoken on its own (the end of the text itself
    is not in it).
    """
    found, from_here = [], 0
    for match in SENTENCE_END.finditer(text):
        piece = text[from_here : match.end()].strip()
        if (
            len(piece) >= SHORT
            and not ABBREVIATION.search(piece)
            and not text[match.end() : match.end() + 1].islower()
        ):
            found.append(match.end())
            from_here = match.end()
    return found


def split_sentences(text: str) -> list[str]:
    borders = [0, *piece_ends(text)]
    found = [text[start:end].strip() for start, end in itertools.pairwise(borders)]
    if rest := text[borders[-1] :].strip():
        if found and len(rest) < SHORT:
            found[-1] += " " + rest
        else:
            found.append(rest)
    return found


PIPER_BASE = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0"
# only for voices that did not exist yet in v1.0.0
PIPER_NEWER = "https://huggingface.co/rhasspy/piper-voices/resolve/main"


CHIRP_COUNTRIES = {"de": "de-DE", "en": "en-US"}
# Windows voices by language: LCIDs in hex, as Windows names them in "Language", and words from the
# description
SAPI_LANGUAGES = {
    "de": ({"407", "807", "c07"}, ("german", "deutsch")),
    "en": ({"409", "809", "c09", "1009", "1409", "4009"}, ("english", "englisch")),
}


def chirp_voice_for(voice: str, language: str) -> str:
    """The Chirp voice in this language: "de-DE-Chirp3-HD-Algenib" becomes "en-US-Chirp3-HD-Algenib"
    in English.

    If the language fits already ("en-GB-..." too), it stays.
    """
    if (
        not voice
        or voice[:2].lower() == language
        or language not in CHIRP_COUNTRIES
        or len(voice) < 6
        or voice[5] != "-"
    ):
        return voice
    return CHIRP_COUNTRIES[language] + voice[5:]


def piper_speaks(name: str, language: str) -> bool:
    """Does this Piper model speak the language? By its name: "de_DE-thorsten-high" is German."""
    return str(name).lower().startswith(language + "_")


def piper_address(name: str) -> str:
    """'de_DE-thorsten-high' becomes 'de/de_DE/thorsten/high/de_DE-thorsten-high' (where the Piper
    voices are kept).
    """
    language, speaker, quality = name.split("-")
    return f"{language.split('_')[0]}/{language}/{speaker}/{quality}/{name}"


def download_piper(name: str, folder: Path, report: Callable[[str], object] = print) -> Path:
    """Downloads the voice once (about 60 to 110 MB). Returns the path to the .onnx file."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.onnx"
    for ending in (".onnx.json", ".onnx"):
        file = folder / f"{name}{ending}"
        if file.exists() and file.stat().st_size > 0:
            continue
        report(f"Lade {file.name} ...")
        part = file.with_suffix(file.suffix + ".teil")
        try:
            reply = urllib.request.urlopen(
                f"{PIPER_BASE}/{piper_address(name)}{ending}", timeout=60
            )
        except urllib.error.HTTPError as error:
            if error.code != 404:
                raise
            reply = urllib.request.urlopen(
                f"{PIPER_NEWER}/{piper_address(name)}{ending}", timeout=60
            )
        with reply, part.open("wb") as out:
            expected = reply.headers.get("Content-Length")
            while block := reply.read(1 << 20):
                out.write(block)
        # the connection broke off: Piper would never load half a file
        if expected and part.stat().st_size != int(expected):
            raise OSError(f"{file.name}: {part.stat().st_size} von {expected} Bytes")
        part.replace(file)
    return target


# With this the user wants to learn something, also without a question mark: the answer is to be
# heard
_QUESTION_WORD = (
    r"(?:was|wer|wen|wem|wessen|wie|wo|woher|wohin|wann|warum|wieso|weshalb|wozu|"
    r"wofür|womit|worum|welche[rsnm]?|wieviele?|what|who|whose|how|where|when|why|"
    r"which)"
)
_TELL_ME = (
    r"(?:erklär\w*|erzähl\w*|beschreib\w*|definier\w*|fass\w*\b.*\bzusammen|zusammenfass\w*|"
    r"sag\w*\s+(?:mir|mal|uns)|nenn\w*\s+(?:mir|uns)|les\w*\b.*\bvor|lies\b.*\bvor|lies\s+mir|"
    r"vorles\w*|vorzulesen|frag\w*\s+mich|hilf\s+mir\b.*\bversteh\w*|"
    r"übersetz\w*\s+(?:mir|uns)|(?:be)?rechne\w*|zeig\w*\s+(?:mir|uns)\s+wie|"
    r"finde?\s+(?:mal\s+)?heraus|(?:schau|schaue|sieh|guck|gucke|check|prüf|prüfe|look|"
    r"see)\b.*\b(?:ob|wann|wie|was|wo|wer|if|whether|when|what|how)\b|find\s+out|calculate|"
    r"explain|describe|tell\s+(?:me|us)|summari[sz]e|read\b.*\b(?:aloud|out|to\s+me)|quiz\s+me|"
    r"help\s+me\s+understand)"
)
_SHORT_QUESTION = (
    r"(?:hilfe|help|stand|status|version|kosten|kontingent|uhrzeit|wetter|"
    r"prüf\s+dich|check\s+yourself|(?:lass\s+mich\b.*|let\s+me\b.*|"
    r"spiel\w*\b.*)\b(?:stimmen?\s+hören|hear\b.*\bvoices?|stimmen?\s+vor))"
)
_REQUEST = re.compile(
    r"^(?:(?:und|aber|also|ja|nein|bitte|mal|hey|and|but|so|please|ok|okay)\s+)*(?:(?:kannst|"
    r"könntest|würdest|willst|magst)\s+du|(?:können|könnten|würden)\s+sie|(?:can|could|would|"
    r"will)\s+you)\s+(?:(?:mir|mich|bitte|mal|kurz|schnell|noch|auch|me|please)\s+)*"
)
_ASKS = re.compile(
    rf"^(?:(?:und|aber|also|ja|nein|ok|okay|sag\s+mal|weisst\s+du|du\s+weisst|ich\s+(?:will|"
    rf"möchte|würde\s+gern\w*)\s+wissen|and|but|so|do\s+you\s+know|i\s+want\s+to\s+know|in|auf|an|"
    rf"mit|für|von|über|um|seit|bis|zu)\s+)*{_QUESTION_WORD}\b|\b{_TELL_ME}\b|^{_SHORT_QUESTION}$"
)
# "Schreib Tim: Kommst du morgen?" is no question to Morph
_DICTATION = re.compile(
    r"^(?:schreib\w*|schick\w*|send\w*|antwort\w*|tipp\w*|such\w*|googl\w*|frag\w*(?!\s+mich)|"
    r"write|text|reply|ask|type|search)\b"
)
_OFFER = re.compile(
    r"^(?:soll(?:te)?\s+ich|möchten\s+sie|möchtest\s+du|wollen\s+sie|willst\s+du|darf\s+ich|"
    r"kann\s+ich\s+(?:sonst|noch)|brauch\w*\s+(?:sie|du)|sonst\s+noch|noch\s+etwas|shall\s+i|"
    r"should\s+i|do\s+you\s+want|would\s+you\s+like|want\s+me|anything\s+else|can\s+i\s+(?:do|"
    r"help))\b",
    re.I,
)


def wants_to_hear(sentence: str) -> bool:
    """Does the user ask something or want something explained, or is something only to happen?
    "Kannst du Spotify öffnen?" is a task in spite of the question mark, "Kannst du mir das
    erklären?" is not.

    Decides only whether the answer can also be heard into a video; if it is wrong, the answer
    stands there to be read.
    """
    from ..language.understanding import norm

    for part in re.findall(r"[^.!?]+[.!?]*", sentence):
        said = norm(part)
        rest = _REQUEST.sub("", said)
        if (
            _ASKS.search(rest)
            or rest == said
            and not _DICTATION.match(said)
            and part.rstrip().endswith("?")
            and not re.search(
                r"(?:,|\s)\s*(?:ok(?:ay)?|ja|gell|oder|bitte|right|please)\s*\?$",
                part.strip(),
                re.I,
            )
        ):
            return True
    return False


def ends_in_question(text: str) -> bool:
    """Does this last sentence end with a question without whose answer it does not go on ("Welcher
    Ordner?")? An offer after the work is done ("Erledigt. Soll ich noch ...?") is none.
    """
    sentences = [each.strip() for each in re.split(r"(?<=[.!?…])\s+", text.strip()) if each.strip()]
    return (
        bool(sentences)
        and sentences[-1].rstrip(" \"'»“”)").endswith("?")
        and (len(sentences) == 1 or not _OFFER.match(sentences[-1]))
    )


# this long at most Morph lets the user finish speaking before it says something
LET_FINISH_S = 45.0
_FILLERS = frozenset(
    "es das sie ihn ab s bitte jetzt mal ja jo doch ok okay yes please now it that".split()
)


def _related(first: str, second: str) -> bool:
    """The same word, also inflected or compounded ("mach", "mache"; "schick", "abschicken")."""
    if first == second:
        return True
    shorter, longer = sorted((first, second), key=len)
    return (
        len(longer) - len(shorter) <= 2
        and longer.startswith(shorter)
        or len(shorter) >= 4
        and (shorter in longer or longer.startswith(shorter[:4]))
    )


def could_be_own_voice(heard: str, said: list[str], wake_words: Sequence[str]) -> bool:
    """Could this yes (without the name in front; empty: only the name) be Morph's own voice?

    said: what Morph itself said aloud meanwhile (Voice.words_since). Only what Morph said comes out
    of the loudspeaker: then its name or every word of the yes would be in it ("Ich mache es
    trotzdem"). One of these is enough for it not to count.
    """
    from ..language.understanding import from_wake_word, norm

    if any(from_wake_word(sentence, wake_words) is not None for sentence in said):
        return True
    own, said_words = (
        norm(" ".join(said)).split(),
        [word for word in norm(heard).split() if word not in _FILLERS],
    )
    # only "Ja" or "Okay": it is Morph's voice if Morph itself has just said one of these words
    if heard.strip() and not said_words:
        return bool(set(norm(heard).split()) & set(own))
    # "do it anyway": "anyway" is enough
    return bool(heard) and all(
        any(_related(word, own_word) for own_word in own)
        for word in [word for word in said_words if len(word) > 2] or said_words
    )


class _Sound(Future):
    """The sound of one sentence, being made or finished, and since when it has been there."""

    def __init__(self) -> None:
        super().__init__()
        self.since = time.monotonic()


class Voice:
    """Order: what the user has chosen, otherwise Chirp (with a Google key, within the free limit),
    otherwise Piper (local, free), otherwise the voice of Windows.
    """

    # the chosen voice per language, "": the usual order (voices.connect)
    chosen = staticmethod(lambda language: "")
    speed = staticmethod(lambda: 1.0)
    # [mund] lautstaerke: "Red leiser" means Morph, not the volume of Windows
    volume = staticmethod(lambda: 1.0)

    def __init__(
        self,
        voice: str,
        google_key: str | None,
        counter: Any,
        on_level: Callable[[float], object] = lambda word: None,
        on: bool = True,
        piper_model: Path | None = None,
        language: Callable[[], str] = lambda: "de",
    ) -> None:
        self.chirp_voice, self.google_key, self.counter, self.on_level, self.is_on = (
            voice,
            google_key,
            counter,
            on_level,
            on,
        )
        self.piper_model = piper_model
        self._piper_models: dict[str, Any] = {}  # loaded models by path
        self.language = language  # "de" or "en", fresh every time (texts.current_language)
        # in the two threads of the voice: the language of the sentence whose turn it is, and its
        # voice when trying voices
        self._per_thread = threading.local()
        # video mode with [buehne] video_stumm: say nothing, [mund] an stays as it is. Together with
        # keeps_silent() (muted, below)
        self.muted = False
        # muted: the main program shows the text in the speech bubble
        self.on_muted = lambda text: None
        # from the main program: is the user talking to Morph right now? Then no sentence starts
        self.must_wait = lambda: False
        self.is_waiting = False  # a sentence is ready, but the user is still talking
        # from the main program: what this sentence is for (see above)
        self.what_for = lambda text: ANSWER
        self.talks_little = lambda: False  # and: is Morph to talk little ([mund] redet)?
        # and: (text, purpose) shows a text to be read. Without it: always with the voice
        self.to_read: Callable[[str, str], object] | None = None
        # and: can the speech bubble be seen at all? Otherwise what is not said would be lost
        self.visible = lambda: True
        # SoundWatch (other_sounds.py), as long as Morph is not to talk into a video ([mund]
        # nicht_hineinreden)
        self.listener = None
        # OthersQuieter (other_sounds.py): on while Morph speaks in spite of a video
        self.others_quieter = None
        # (when, sentence): what could be heard last
        self.said: collections.deque = collections.deque(maxlen=4)
        self._sounded = collections.deque(maxlen=60)
        self.on_speaking = lambda on: None  # the main program sets the state of the figure here
        # (round, sentence, what is shown with it, show, language, voice, purpose, which one, all
        # together), None: only wake up
        self._post: queue.Queue = queue.Queue()
        # how often it was silenced: whoever announced something can tell whether it was heard to
        # its end
        self.cuts = 0
        # every interruption starts a new one: what belongs to an old one can never be heard any
        # more
        self._round = 0
        self._lock = threading.Lock()
        # (language, sentence[, voice]): what is being made already or is finished
        self._sounds: dict[tuple[str, ...], _Sound] = {}
        self._to_make: queue.Queue = queue.Queue()
        # from the order to speak until the end: then Morph hears itself
        self.speaking = threading.Event()
        # only as long as sound really comes: then the figure shows "spricht"
        self.sounding = threading.Event()
        threading.Thread(target=self._make_loop, daemon=True).start()
        threading.Thread(target=self._play_loop, daemon=True).start()

    # this long the sentence takes that can be heard right now; 0: this voice does not tell
    # (reading_bar.py)
    takes_s = 0.0
    # from the main program: is Morph silent until it is called (going_away.Silence)?
    keeps_silent = staticmethod(lambda: False)
    _muted = False

    @property
    def muted(self) -> bool:
        """Say nothing, only show.

        All who set their pace by it (the explanation on the board then waits until it has been
        read) ask here.
        """
        return self._muted or self.keeps_silent()

    @muted.setter
    def muted(self, on: bool) -> None:
        self._muted = on

    @property
    def shows_along(self) -> bool:
        """Can Morph be heard?

        Then the text appears sentence by sentence with the voice (say(text, show)).
        """
        return self.is_on and not self.muted

    def _language(self) -> str:
        """In the threads of the voice the language of the sentence whose turn it is, otherwise the
        one that counts right now.
        """
        try:
            return getattr(getattr(self, "_per_thread", None), "language", None) or (
                "en" if self.language() == "en" else "de"
            )
        except Exception:
            return "de"

    def _wanted(self) -> str:
        """The voice this sentence is to have ("piper:de_DE-kerstin-low"): the one being tried,
        otherwise the chosen one of this language, otherwise "".
        """
        return getattr(getattr(self, "_per_thread", None), "voice", None) or self.chosen(
            self._language()
        )

    @staticmethod
    def piper_is_complete(path: Path) -> bool:
        """Are both files there? Without the description beside it the voice could not be loaded."""
        beside = path.with_name(path.name + ".json")
        return (
            path.exists()
            and beside.exists()
            and path.stat().st_size > 0
            and beside.stat().st_size > 0
        )

    def _piper_path(self) -> Path | None:
        """The Piper model for the language that counts: the chosen one, the one in the settings,
        otherwise one that lies beside it. None: none (otherwise Thorsten would read English
        aloud).
        """
        model_path, language = self.piper_model, self._language()
        if not model_path:
            return None
        kind, _, name = self._wanted().partition(":")
        if (
            kind == "piper"
            and piper_speaks(name, language)
            and self.piper_is_complete(path := model_path.with_name(name + ".onnx"))
        ):
            return path
        if piper_speaks(model_path.stem, language) and model_path.exists():
            return model_path
        return next(
            (
                path
                for path in sorted(model_path.parent.glob(f"{language}_*.onnx"))
                if self.piper_is_complete(path)
            ),
            None,
        )

    def _has_piper(self) -> bool:
        return self._piper_path() is not None

    def _ways(self) -> list[str]:
        """With what Morph can speak this language, the chosen one first.

        Windows is always the last way out.
        """
        wanted = self._wanted().partition(":")[0]
        there = [
            each
            for each, works in (
                ("google", bool(self.google_key)),
                ("piper", self._has_piper()),
                ("windows", True),
            )
            if works
        ]
        return sorted(there, key=lambda each: each != wanted)

    def _chirp_name(self) -> str:
        """[mund] stimme in this language, or the chosen one ("google:Kore")."""
        kind, _, name = self._wanted().partition(":")
        return chirp_voice_for(
            f"{self.chirp_voice.rpartition('-')[0] or 'de-DE-Chirp3-HD'}-{name}"
            if kind == "google"
            else self.chirp_voice,
            self._language(),
        )

    def identifier(self) -> str:
        """Who speaks this language now, as voices.py calls it; "windows:" without a name: the one
        Windows takes right now.
        """
        way, piper = self._ways()[0], self._piper_path()
        return (
            f"google:{self._chirp_name().rpartition('-')[2]}"
            if way == "google"
            else f"piper:{piper.stem}"
            if way == "piper" and piper is not None
            else chosen
            if (chosen := self._wanted()).startswith("windows:")
            else "windows:"
        )

    def shown_name(self) -> str:
        kind, _, name = self.identifier().partition(":")
        if kind == "windows":
            from ..common.texts import T

            return f"Windows {name}" if name else T("mund.windows_stimme")
        return "Chirp " + self._chirp_name() if kind == "google" else "Piper " + name

    def voice_changed(self) -> None:
        """Voice or speed has changed: what was already made with the old one is made anew when it
        is its turn. Models that nobody needs any more go.
        """
        from ..common.texts import in_language

        with self._lock:
            self._sounds.clear()
        staying = set()
        for language in ("de", "en"):
            with in_language(language):
                staying.add(str(self._piper_path()))
        self._piper_models = {
            path: loaded for path, loaded in self._piper_models.items() if path in staying
        }

    def preload_piper(self) -> None:
        self._load_piper()

    spoken: list | None = None  # (when, sentence): what Morph last said aloud
    _sounded: Any = ()  # [until when (None: can still be heard), sentence]

    def words_since(self, when: float) -> list[str]:
        """What could be heard from Morph since `when`, also what was sounding already then.

        Only that can be its own voice in a recording from then on.
        """
        return [
            sentence for until, sentence in tuple(self._sounded) if until is None or until >= when
        ]

    def quiet_since(self) -> float | None:
        """When its last sentence was over; None while something of it can still be heard."""
        until = [end for end, _ in tuple(self._sounded)]
        return None if None in until else max(until, default=float("-inf"))

    def say(
        self,
        text: str,
        show: Callable[[str], object] | None = None,
        voice: str = "",
        on_arrived: Callable[[], object] | None = None,
    ) -> None:
        """show(sentence): called as soon as this sentence can be heard.

        voice: only for trying voices, otherwise the chosen one. on_arrived(): called when its first
        sentence really arrived, to be heard or to be read. If it never comes before Morph is silent
        again, somebody interrupted it (watching.py).
        """
        parts = spoken_pieces(text)
        if not parts:
            return
        # also with [mund] an = false: what Morph would say, the speech bubble shows
        if self.muted or not self.is_on:
            with contextlib.suppress(Exception):
                (show or self.on_muted)(text.strip())
            if on_arrived is not None:
                on_arrived()
            return
        purpose = ANSWER if voice else self._purpose(text)
        if not self.stays_silent(purpose):
            # first: otherwise the thread that plays already reaches for the sentence, and it would
            # be made twice
            self.prepare(text, voice)
        language = self._language()  # now, not only when speaking: until then the task may be over
        with self._lock:
            self.speaking.set()
            all_shown = [shown for _, shown in parts]
            for i, (heard, shown) in enumerate(parts):
                self._post.put(
                    (
                        self._round,
                        heard,
                        shown,
                        show,
                        language,
                        voice,
                        purpose,
                        i,
                        all_shown,
                        on_arrived if i == 0 else None,
                    )
                )

    def _purpose(self, text: str) -> str:
        try:
            return self.what_for(text)
        except Exception:  # in doubt Morph can be heard, as always
            return ANSWER

    # -- aloud or only to be read? ----------------------------------------------------------------
    def _others_sounding(self) -> str:
        """ "laeuft", "vielleicht" or "" (other_sounds.SoundWatch.running)."""
        try:
            return self.listener.running()[0] if self.listener is not None else ""
        except Exception:
            return ""

    def stays_silent(self, purpose: str, others: str | None = None) -> bool:
        """Would a sentence with this purpose stay silent now and only be shown?"""
        if purpose not in (RESULT, ASIDE) or self.to_read is None or not self.visible():
            return False
        return (
            purpose == ASIDE
            and self.talks_little()
            or (self._others_sounding() if others is None else others) == "laeuft"
        )

    def _only_show(self, purpose: str, round_number: int) -> bool:
        """Now it would be its turn.

        If something has been sounding only for a moment, it waits briefly until it is clear whether
        that was a "ping" or a video is starting.
        """
        start = time.monotonic()
        while (
            (others := self._others_sounding()) == "vielleicht"
            and purpose in (RESULT, ASIDE)
            and self._round == round_number
            and time.monotonic() - start < MAYBE_SOUND_S
        ):
            self.is_waiting = True
            time.sleep(0.05)
        self.is_waiting = False
        return self.stays_silent(purpose, others)

    def _lower_others(self, on: bool) -> None:
        if self.others_quieter is not None and (on or self._lowered):
            self._lowered = on
            try:
                self.others_quieter(on)
            except Exception as error:
                self._way_failed(self._lower_others, error)

    _lowered = False

    def take_prepared(self, text: str) -> _Sound | None:
        """The sound that prepare() began for this sentence; it belongs to the caller now."""
        with self._lock:
            return self._sounds.pop((self._language(), text), None)

    def prepare(self, text: str, voice: str = "") -> None:
        """Make the sound already before it is its turn: then it starts without a pause."""
        if self.muted or not self.is_on:
            return
        language = self._language()
        for sentence, _ in spoken_pieces(text):
            key = (language, sentence, voice) if voice else (language, sentence)
            with self._lock:
                # what nobody wanted to hear for a long time (an explanation that did not come after
                # all) makes room
                if len(self._sounds) >= STORE_MAX:
                    self._sounds = {
                        other_key: future
                        for other_key, future in self._sounds.items()
                        if not future.done() or time.monotonic() - future.since < KEEP_SOUND_S
                    }
                if not sentence or key in self._sounds or len(self._sounds) >= STORE_MAX:
                    continue
                self._sounds[key] = future = _Sound()
            self._to_make.put((sentence, future, language, voice))

    def silence(self) -> None:
        """Nothing more of it at once, not the rest either.

        The playback is stopped by the thread it belongs to (at most 50 ms later).
        """
        with self._lock:
            self._round += 1
            self.cuts += 1
            while True:
                try:
                    self._post.get_nowait()
                except queue.Empty:
                    break
            for future in self._sounds.values():
                future.cancel()
            self._sounds.clear()
            self._post.put(None)

    def _make_loop(self) -> None:
        """Makes sound from sentences, one after the other."""
        while True:
            sentence, future, self._per_thread.language, self._per_thread.voice = (
                self._to_make.get()
            )
            try:
                if future.set_running_or_notify_cancel():
                    future.set_result(self._make_sound(sentence))
            except Exception as error:  # never let the thread die
                if not future.done():
                    future.set_exception(error)

    def _make_sound(self, sentence: str) -> tuple[Any, int] | None:
        """(sound, rate), or None: then the voice of Windows speaks.

        If one way fails, the next one is taken.
        """
        # when trying voices never another one under this name
        for kind in self._ways()[: 1 if getattr(self._per_thread, "voice", None) else None]:
            if kind == "windows":
                return None
            if kind == "google" and not self.counter.has_room_for(len(sentence)):
                continue
            way = self._chirp if kind == "google" else self._piper
            try:
                return way(sentence)
            except Exception as error:
                self._way_failed(way, error)
        return None

    @staticmethod
    def _way_failed(way: Callable, error: Exception) -> None:
        from ..common.texts import T

        print(T("kon.stimme_fehler", weg=way.__name__, fehler=error))

    def _play_loop(self) -> None:
        try:
            import comtypes

            comtypes.CoInitialize()  # the voice of Windows is COM and needs that in this thread
        except ImportError:
            pass
        while True:
            job = self._post.get()
            try:
                if job is not None and job[0] == self._round:
                    self._report(True)
                    self._one(*job)
            except Exception as error:
                self._way_failed(self._one, error)
            with self._lock:
                done = self._post.empty()
                if done:
                    self.speaking.clear()
            if done:
                self._lower_others(False)
                self.on_level(0)
                self._report(False)

    def _one(
        self,
        round_number: int,
        sentence: str,
        shown: str,
        show: Callable[[str], object] | None,
        language: str = "de",
        voice: str = "",
        purpose: str = ANSWER,
        number: int = 0,
        all_shown: list | None = None,
        on_arrived: Callable[[], object] | None = None,
    ) -> None:
        """all_shown: what else belongs to this text.

        If the sentence is only shown to be read, then at once with everything that would come after
        it.
        """
        if all_shown is not None and number >= len(all_shown):
            return
        has_shown: list[bool] = []
        self._per_thread.language, self._per_thread.voice = language, voice
        if self._only_show(purpose, round_number):
            with self._lock:
                if (future := self._sounds.pop((language, sentence), None)) is not None:
                    future.cancel()
            if self._round == round_number and self.to_read is not None:
                self.to_read(" ".join(all_shown[number:]) if all_shown else shown, purpose)
                del (all_shown or [])[number:]
                # since when it has been there (everyday._asked_since). Not the words: nothing could
                # be heard
                self.said.append((time.monotonic(), "?" if sentence.rstrip().endswith("?") else ""))
                if on_arrived is not None:
                    on_arrived()
                time.sleep(SHOWN_S)
            return
        self.takes_s = 0.0
        # so that a "Stopp" of the user can be told from Morph's own words
        self.spoken = [*(self.spoken or [])[-7:], (time.monotonic(), sentence)]

        def on_start() -> None:
            if show is not None and not has_shown and self._round == round_number:
                has_shown.append(True)
                with contextlib.suppress(Exception):
                    show(shown)

        # only a link: to be seen as soon as it is its turn, otherwise the sentence before would
        # stand there again at once
        if not sentence:
            on_start()
            if on_arrived is not None:
                on_arrived()
            return
        with self._lock:
            future = self._sounds.pop(
                (language, sentence, voice) if voice else (language, sentence), None
            )
        # the same sentence twice, or the store was full
        if future is None and self._round == round_number:
            future = _Sound()
            self._to_make.put((sentence, future, language, voice))
        sound, start = None, time.monotonic()
        while future is not None:
            if self._round != round_number:
                return
            try:
                sound = future.result(timeout=0.03)
                break
            except (NotYet, TimeoutError):
                if time.monotonic() - start > BUBBLE_AT_LATEST_S:
                    on_start()
            except (CancelledError, Exception):
                break
        since = time.monotonic()
        while (
            self._round == round_number
            and self.must_wait()
            and time.monotonic() - since < LET_FINISH_S
        ):
            self.is_waiting = True
            if time.monotonic() - since > 0.3:
                on_start()  # it can be read already
            time.sleep(0.03)
        self.is_waiting = False
        if self._round != round_number:
            return
        self.said.append((time.monotonic(), sentence))
        self._lower_others(self._others_sounding() == "laeuft")
        sounded: list = [None, sentence]
        self._sounded.append(sounded)
        sounding_since: list[float] = []

        def can_be_heard() -> None:
            sounding_since.append(time.monotonic())
            on_start()

        try:
            if sound is not None:
                try:
                    samples, rate = sound
                    self._play(samples, rate, round_number, can_be_heard)
                    return
                except Exception as error:
                    self._way_failed(self._play, error)
            if not voice or voice.startswith("windows:"):
                self._windows(sentence, round_number, can_be_heard)
        except Exception as error:
            self._way_failed(self._windows, error)
        finally:
            sounded[0] = time.monotonic()
            on_start()  # no voice works: the text comes all the same
            if on_arrived is not None and (
                self._round == round_number
                or sounding_since
                and time.monotonic() - sounding_since[0] >= HEARD_S
            ):
                on_arrived()

    def _report(self, on: bool) -> None:
        with contextlib.suppress(Exception):
            self.on_speaking(on)

    def _play(
        self,
        sound: Any,
        rate: int,
        round_number: int,
        on_start: Callable[[], object] = lambda: None,
    ) -> None:
        import numpy as np
        import sounddevice as sd

        volume, self.takes_s = self.volume(), len(sound) / rate
        with exclusive_portaudio():  # never while PortAudio reads the microphones anew
            if self._round != round_number:
                return
            sd.play(
                sound if volume >= 1 else (sound.astype(np.float32) * volume).astype(sound.dtype),
                rate,
            )
            self._set_sounding(True)
        try:
            on_start()
            step = rate // 20
            for i in range(0, len(sound), step):  # level for the figure, 20 times per second
                if self._round != round_number:
                    break
                piece = sound[i : i + step].astype(np.float32) / 32768
                self.on_level(min(float(np.sqrt((piece**2).mean())) * 4, 1.0))
                sd.sleep(50)
            end = time.monotonic() + 1.0
            # the last bit is still on its way to the loudspeaker
            while self._round == round_number and time.monotonic() < end:
                with exclusive_portaudio():
                    if not sd.get_stream().active:
                        break
                sd.sleep(20)
            # only here: two threads that close the same stream tear the program down with them
            with exclusive_portaudio():
                sd.stop()
        finally:
            self._set_sounding(False)

    def _set_sounding(self, on: bool) -> None:
        (self.sounding.set if on else self.sounding.clear)()
        self._report(on)

    @staticmethod
    def _wav(raw: bytes) -> tuple[Any, int]:
        import io
        import wave

        import numpy as np

        with wave.open(io.BytesIO(raw)) as wave_file:
            return np.frombuffer(
                wave_file.readframes(wave_file.getnframes()), dtype="<i2"
            ), wave_file.getframerate()

    # does Google take this voice with speakingRate? If it says no once, the voice speaks at its own
    # speed
    _chirp_takes_speed = True

    def _chirp(self, text: str) -> tuple[Any, int]:
        voice, speed = self._chirp_name(), self.speed()
        audio_config = {"audioEncoding": "LINEAR16", "sampleRateHertz": 24000} | (
            {"speakingRate": speed} if speed != 1.0 and self._chirp_takes_speed else {}
        )
        request = urllib.request.Request(
            "https://texttospeech.googleapis.com/v1/text:synthesize",
            data=json.dumps(
                {
                    "input": {
                        "text": voices.with_sharp_s(text) if voice.startswith("de") else text
                    },
                    "voice": {"languageCode": voice[:5], "name": voice},
                    "audioConfig": audio_config,
                }
            ).encode(),
            headers={"Content-Type": "application/json", "X-goog-api-key": self.google_key or ""},
        )
        try:
            with urllib.request.urlopen(request, timeout=CHIRP_S) as reply:
                raw = base64.b64decode(json.load(reply)["audioContent"])
        except urllib.error.HTTPError as error:
            if error.code != 400 or "speakingRate" not in audio_config:
                raise
            self._chirp_takes_speed = False
            return self._chirp(text)
        self.counter.book(len(text))
        return self._wav(raw)

    def _load_piper(self) -> Any:
        path = str(self._piper_path())
        if (model := self._piper_models.get(path)) is None:
            from piper import PiperVoice

            model = self._piper_models[path] = PiperVoice.load(path)
        return model

    def _piper(self, text: str) -> tuple[Any, int]:
        path = self._piper_path()
        if path is None:
            raise FileNotFoundError("no Piper voice for this language")
        return voices.piper_sound(
            self._load_piper(),
            voices.for_the_ear(text, self._language()),
            self.speed(),
            voices.speaker_number(path, f"piper:{path.stem}"),
        )

    def _windows(
        self, text: str, round_number: int, on_start: Callable[[], object] = lambda: None
    ) -> None:
        import math

        language, wanted = self._language(), self._wanted()
        text, key = (
            voices.for_the_ear(text, language),
            (language, wanted if wanted.startswith("windows:") else ""),
        )
        known = self._sapi = getattr(self, "_sapi", None) or {}
        try:
            voice = known.get(key) or known.setdefault(key, self._load_sapi(True))
            voice.Rate, voice.Volume = voices.windows_rate(self.speed()), round(100 * self.volume())
            voice.Speak(text, 1)  # without blocking
        # one of the newer voices that only Windows itself may use: then the old one
        except Exception as error:
            self._way_failed(self._windows, error)
            voice = known[key] = self._load_sapi()
            voice.Rate, voice.Volume = voices.windows_rate(self.speed()), round(100 * self.volume())
            voice.Speak(text, 1)
        self._set_sounding(True)
        try:
            on_start()
            seconds = 0.0
            while not voice.WaitUntilDone(50):
                if self._round != round_number:
                    voice.Speak("", 3)  # stop without waiting
                    break
                seconds += 0.05
                # the voice of Windows delivers no level
                self.on_level(0.35 + 0.3 * abs(math.sin(seconds * 9)))
        finally:
            self._set_sounding(False)

    def _load_sapi(self, newer_too: bool = False) -> Any:
        """A Windows voice in the language of this sentence, with newer_too the chosen one or the
        best one (voices.py).

        If there is none, the default voice of Windows speaks; that is written once in the console
        (English: Settings, Time & language, Language, add English with speech output).
        """
        import comtypes.client

        language = self._language()
        lcids, words = SAPI_LANGUAGES[language]
        voice = comtypes.client.CreateObject("SAPI.SpVoice")
        wanted = self._wanted() if newer_too else ""
        token = voices.windows_token(
            voice,
            lcids,
            words,
            newer_too,
            wanted.partition(":")[2] if wanted.startswith("windows:") else "",
            # like its others: Thorsten and Algenib are men
            voices.gender_of(self.chosen("de") or self.chosen("en")) or "m" if newer_too else "",
        )
        if token is not None:
            voice.Voice = token
        else:
            from ..common.texts import T

            print(T("kon.keine_windows_stimme", sprache=language))
        return voice


class CharacterCounter:
    """Chirp is free up to 1 million characters a month; other programs may need some too.

    Above the limit Windows speaks.
    """

    def __init__(self, file: Path, limit: int) -> None:
        import datetime as dt

        self.file, self.limit, self.month = file, limit, dt.date.today().isoformat()[:7]
        try:
            self.used = json.loads(file.read_text()).get(self.month, 0)
        except (OSError, ValueError, AttributeError):
            self.used = 0

    def has_room_for(self, length: int) -> bool:
        return self.used + length <= self.limit

    def book(self, length: int) -> None:
        self.used += length
        self.file.write_text(json.dumps({self.month: self.used}))
