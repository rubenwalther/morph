"""Which voice Morph has, how it sounds, and how the user changes it with a few words.

"Lass mich andere Stimmen hören" plays two to four voices with the same sentence, numbered, with
their names in the speech bubble. Afterwards "die zweite", "nimm Katja" or "bleib bei deiner" is
enough. "Nimm eine Frauenstimme", "Sprich langsamer" and "Welche Stimme hast du?" always work. The
choice counts per language and is in [mund] stimme_de, stimme_en and tempo. If a voice is missing on
the PC, Morph says what it would download and how large it is, and downloads only after a yes.

In the program a voice is called "google:Algenib", "piper:de_DE-thorsten-high" or "windows:Katja".
Voices are looked for only when the user asks for them: the ordinary sentence reads two values from
the settings and waits for nothing.

Also in here: what every local voice reads out better (for_the_ear). The texts are in Swiss
spelling, and a German voice reads "gross" or "Strasse" with a short vowel; "z.B." it hears as two
ends of a sentence, a dash not at all.
"""

from __future__ import annotations

import importlib.util
import io
import json
import math
import re
import threading
import time
import wave
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..common import configuration, texts
from ..common.texts import T
from .language_choice import as_spoken

if TYPE_CHECKING:
    from ..language.understanding import Command

# this long "die zweite" counts after the question; without the key and the wake word only as long
# as Morph is listening (everyday.QUESTION_S)
CHOICE_S = 60.0
AT_MOST = 4  # so many are played
STEP, SLOWEST, FASTEST = 1.15, 0.65, 1.6
# between two sentences in one piece ("Ja. Das mache ich."): otherwise Piper joins them without a
# breath
PAUSE_S = 0.14


@dataclass(frozen=True)
class VoiceInfo:
    identifier: str
    name: str
    gender: str = ""  # "m", "w" or unknown
    mb: int = 0  # size of the download, rounded
    name_en: str = ""
    speaker: str = ""  # models with several speakers or moods: which one

    @property
    def kind(self) -> str:
        return self.identifier.partition(":")[0]

    @property
    def short_id(self) -> str:
        return self.identifier.partition(":")[2]

    def label(self) -> str:
        return self.name_en if self.name_en and texts.current_language() == "en" else self.name


# What Morph suggests for downloading: only Piper voices whose recordings are free (CC0, public
# domain, CC BY-SA). The licence of each voice is in its MODEL_CARD (noted here without the network,
# the sizes too: only what it says there is valid). Other Piper voices work too if the two files lie
# in the folder "piper"; they are not suggested (lessac, ryan, pavoque: not free)
CATALOGUE = {
    "de": (
        # CC0
        VoiceInfo("piper:de_DE-thorsten-high", "Thorsten", "m", 114),
        # CC0; 16 kHz, sounds a bit duller
        VoiceInfo("piper:de_DE-kerstin-low", "Kerstin", "w", 63),
        # CC0
        VoiceInfo(
            "piper:de_DE-thorsten_emotional-medium",
            "Thorsten munter",
            "m",
            77,
            "Thorsten cheerful",
            "amused",
        ),
    ),
    "en": (
        # CC BY-SA 4.0
        VoiceInfo("piper:en_GB-northern_english_male-medium", "Brite", "m", 63, "Brit"),
        # public domain
        VoiceInfo("piper:en_US-ljspeech-high", "Linda", "w", 114),
    ),
}
_KNOWN = {info.identifier: info for group in CATALOGUE.values() for info in group}
_GENDER = {
    **dict.fromkeys(
        """
            hedda katja zira hazel susan jenny aria kerstin ramona eva_k amy lessac alba cori
            jenny_dioco kristin kathleen ljspeech hfc_female kore
            """.split(),
        "w",
    ),
    **dict.fromkeys(
        """
            stefan karsten conrad david mark george guy ryan thorsten thorsten_emotional karlsson
            pavoque alan joe john norman bryce danny hfc_male northern_english_male algenib
            """.split(),
        "m",
    ),
}


def info_of(identifier: str) -> VoiceInfo:
    """The voice for an identifier, also for a file that the user put there."""
    if identifier in _KNOWN:
        return _KNOWN[identifier]
    if identifier == "windows:":  # the default voice of Windows, perhaps in another language
        return VoiceInfo(identifier, "Windows")
    kind, _, short_id = identifier.partition(":")
    core = (
        short_id.split("-")[1]
        if kind == "piper" and short_id.count("-") >= 2
        else short_id.split(" ")[0]
    )
    name = core.replace("_", " ").title()
    return VoiceInfo(
        identifier,
        f"{name} ({'Google' if kind == 'google' else 'Windows'})" if kind != "piper" else name,
        _GENDER.get(core.lower(), ""),
    )


def speaker_number(path: Path, identifier: str) -> int | None:
    """Which speaker in a model with several; None: it has only one, or it does not matter."""
    if not (speaker := info_of(identifier).speaker):
        return None
    try:
        return int(
            json.loads(path.with_name(path.name + ".json").read_text(encoding="utf-8"))[
                "speaker_id_map"
            ][speaker]
        )
    except (OSError, ValueError, KeyError, TypeError):
        return None


# -- what a voice gets ----------------------------------------------------------------------------
# Swiss spelling for the ear: only where a long vowel stands before "ss". After au, ei, eu and ie
# both sound the same, "Masse" and "Busse" really exist
_LONG_VOWEL = re.compile(
    r"(?:(?<=gro)|(?<=grö)|(?<=gru)|(?<=grü)|(?<=sü)|(?<=blo)|(?<=blö)|(?<=sto)|(?<=stö)|(?<=spa)|"
    r"(?<=gemä)|(?<=gefä)|(?<=\bausma)|(?<=\bverga)|(?<=\bbesa))ss|(?<=stra)ss(?=e|b)|"
    r"(?<=strä)ss(?=chen)|"
    r"(?<=fu)ss(?!el)|(?<=fü)ss(?=e|ig|chen)|(?<=spä)ss(?=e|chen)|(?<=mä)ss(?=ig)|"
    r"(?<=\bma)ss(?=\b|es\b|nahm|stab|stäb|geb|geschneider|halten)|(?:(?<=\bsa)|(?<=\ba))ss(?=\b|"
    r"en\b)",
    re.I,
)
_SHORT_FORMS = {
    "de": (
        ("z. ?B", "zum Beispiel"),
        ("d. ?h", "das heisst"),
        ("u. ?a", "unter anderem"),
        ("bzw", "beziehungsweise"),
        ("ca", "circa"),
        ("evtl", "eventuell"),
        ("inkl", "inklusive"),
        ("vgl", "vergleiche"),
        ("Nr", "Nummer"),
        ("St", "Sankt"),
        ("Dr", "Doktor"),
        ("Prof", "Professor"),
        ("usw", "und so weiter"),
    ),
    "en": (
        ("e. ?g", "for example"),
        ("i. ?e", "that is"),
        ("approx", "approximately"),
        ("vs", "versus"),
        ("Mr", "Mister"),
        ("Mrs", "Missis"),
        ("Dr", "Doctor"),
    ),
}
_SHORT_FORM_PATTERNS = {
    language: [
        (
            re.compile(
                rf"(?<![\w.]){short.replace('.', '[.]')}\.(?=\s+(\S)|$|[,;)])",
                0 if short[0].isupper() else re.I,
            ),
            long_form,
        )
        for short, long_form in group
    ]
    for language, group in _SHORT_FORMS.items()
}
_DECIMAL = re.compile(r"(?<![\d.,\w])(\d+)\.(\d{1,2}|\d{4,}|(?<=\b0\.)\d{3})(?![\d.\w]|\s*Uhr\b)")
# "am 22.12", "Kapitel 3.2", "Python 3.12": no decimal number
_NO_DECIMAL_AFTER = re.compile(
    r"(?:\b(?:am|vom|bis|zum|ab|den|Version|Fassung|Kapitel|Abschnitt|Aufgabe|Übung|Satz|"
    r"Definition|Lemma|Teil|Nummer|Abbildung|Figur|Tabelle|Python|Windows))\s+$",
    re.I,
)
BETWEEN_SENTENCES = re.compile(r"(?<=[.!?…])(?<!\d\.)(?<!\b\w\.)\s+(?=[\"«„“(]?[A-ZÄÖÜ0-9])")


def _written_out(long_form: str) -> Callable[[re.Match[str]], str]:
    """ "usw." at the end of the sentence: the full stop stays, otherwise there is no pause."""
    return lambda match: (
        long_form
        + (
            "."
            if long_form.endswith("weiter")
            and (match.end() == len(match.string) or (match[1] or "").isupper())
            else ""
        )
    )


def for_the_ear(text: str, language: str) -> str:
    """The sentence as Piper and Windows get it. Bubble, board and log keep the right one."""
    german = language != "en"
    text = re.sub(r"(?<=\d)['’](?=\d{3}\b)", "", re.sub(r"^\s*[-*•]\s+", "", text))  # 1'000
    text = re.sub(r"(?<=\d)\s?–\s?(?=\d)", " bis " if german else " to ", text)
    text = re.sub(r"\s+[–—-]\s+(?!\d)|\s*[–—]\s*|\s*(?:→|=>|->)\s*", ", ", text)
    text = re.sub(
        r"\s*\(([^()]{3,})\)(?=\s*([.!?,;:]|$)?)",
        lambda match: f", {match[1]}" + ("," if match[2] is None else ""),
        text,
    )
    for pattern, long_form in _SHORT_FORM_PATTERNS["de" if german else "en"]:
        text = pattern.sub(_written_out(long_form), text)
    if german:
        text = _DECIMAL.sub(
            lambda match: (
                match[0]
                if _NO_DECIMAL_AFTER.search(match.string[: match.start()])
                else f"{match[1]},{match[2]}"
            ),
            text,
        )
        text = with_sharp_s(text)
    text = re.sub(r"[«»„“”]", "", re.sub(r"\s+&\s+", " und " if german else " and ", text))
    text = re.sub(r"([:;!?])\s*,", r"\1", re.sub(r"(?:,\s*)+,", ",", text))
    return as_spoken(re.sub(r"\s+([,.;:!?])(?=\s|$)", r"\1", text).lstrip(", "), language)


def with_sharp_s(text: str) -> str:
    """ "Grosse Strasse" with a sharp S: then a German voice speaks the vowel before it long."""
    return _LONG_VOWEL.sub(lambda match: "ß" if match[0] == "ss" else match[0], text)


def with_full_stops(text: str) -> str:
    """A heading or an item of a list without a punctuation mark is a sentence too: otherwise
    everything is read in one breath. A line break in the middle of a sentence (PDF) stays one.
    """
    return (
        re.sub(r"(?<=[^\s.!?…:;,])[ \t]*\n(?=\s*\n|\s*(?:[-*•]|\d{1,2}[.)])\s)", ".\n", text)
        if "\n" in text
        else text
    )


def _wav(raw: bytes) -> tuple[Any, int]:
    import numpy as np

    with wave.open(io.BytesIO(raw)) as wave_file:
        return np.frombuffer(
            wave_file.readframes(wave_file.getnframes()), dtype="<i2"
        ), wave_file.getframerate()


def piper_sound(
    voice: Any, text: str, speed: float = 1.0, speaker: int | None = None
) -> tuple[Any, int]:
    """(sound, rate). Sentence by sentence like Piper itself, but with a short pause in between."""
    import numpy as np

    is_new, options = hasattr(voice, "synthesize_wav"), {}
    if speed != 1.0:
        options["length_scale"] = round(
            (getattr(getattr(voice, "config", None), "length_scale", None) or 1.0) / speed, 3
        )
    if speaker is not None:
        options["speaker_id"] = speaker
    if is_new and options:  # piper-tts from 1.3 on
        try:
            from piper import SynthesisConfig

            options = {"syn_config": SynthesisConfig(**options)}
        # a version that calls it something else: rather at the usual speed than with the voice of
        # Windows
        except (ImportError, TypeError) as error:
            print(T("kon.stimme_fehler", weg="Piper", fehler=error), flush=True)
            options = {}
    sounds: list = []
    rate = 22050
    for part in BETWEEN_SENTENCES.split(text):
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wave_file:
            (voice.synthesize_wav if is_new else voice.synthesize)(part, wave_file, **options)
        sound, rate = _wav(buffer.getvalue())
        sounds += [np.zeros(int(rate * PAUSE_S), np.int16), sound] if sounds else [sound]
    return (np.concatenate(sounds) if len(sounds) > 1 else sounds[0]), rate


# -- the voices of Windows ------------------------------------------------------------------------
# Every program knows the old ones ("Hedda Desktop"), the newer ones ("Katja", "Stefan") are in a
# second place. Windows does not give the natural voices of the Narrator of Windows 11 to other
# programs; if there is one all the same ("Natural"), it comes first
NEWER = r"HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices"


def _newer() -> Any:
    import comtypes.client

    place = comtypes.client.CreateObject("SAPI.SpObjectTokenCategory")
    place.SetId(NEWER, False)
    return place.EnumerateTokens()


def windows_tokens(
    sapi: Any,
    lcids: Iterable[str],
    words: Iterable[str],
    newer_too: bool = True,
    preferred: str = "",
) -> list[tuple[VoiceInfo, object]]:
    """The Windows voices of a language, the best first: natural ones, then the old ones (safe),
    then the newer ones; within that, first those with the preferred gender.
    """
    found: list[tuple] = []
    for old_ones, source in ((True, sapi.GetVoices), (False, _newer))[: 2 if newer_too else 1]:
        try:
            tokens = list(source())
        except Exception:
            if old_ones:
                raise
            continue
        for token in tokens:
            description = str(token.GetDescription() or "")
            # Windows gives LCIDs in hex: 407, 807, c07
            languages = str(token.GetAttribute("Language") or "").lower().split(";")
            if not (
                any(x.strip() in lcids for x in languages)
                or any(word in description.lower() for word in words)
            ):
                continue
            name = re.sub(r"^Microsoft\s+", "", description.split(" - ")[0]).strip() or description
            try:
                gender = {"male": "m", "female": "w"}.get(
                    str(token.GetAttribute("Gender") or "").lower(), ""
                )
            except Exception:
                gender = _GENDER.get(name.split(" ")[0].lower(), "")
            found.append(
                (
                    (
                        not re.search(r"natural", description, re.I),
                        not old_ones,
                        bool(preferred) and gender != preferred,
                        len(found),
                    ),
                    VoiceInfo(f"windows:{name}", f"{name.split(' ')[0]} (Windows)", gender),
                    token,
                )
            )
    return [(info, token) for _, info, token in sorted(found, key=lambda x: x[0])]


def windows_token(
    sapi: Any,
    lcids: Iterable[str],
    words: Iterable[str],
    newer_too: bool = False,
    name: str = "",
    preferred: str = "",
) -> Any:
    """The token for SpVoice.Voice, None: no voice in this language."""
    all_of_them = windows_tokens(sapi, lcids, words, newer_too, preferred)
    return next(
        (token for info, token in all_of_them if name and info.short_id == name),
        all_of_them[0][1] if all_of_them else None,
    )


def windows_voices(language: str) -> list[VoiceInfo]:
    """For trying voices, in a thread of its own: COM requires it, and if Windows hangs, nobody
    waits long here.
    """
    from .voice import SAPI_LANGUAGES

    found: list[VoiceInfo] = []

    def search() -> None:
        try:
            import comtypes
            import comtypes.client

            comtypes.CoInitialize()
            seen: set[str] = set()
            for info, _ in windows_tokens(
                comtypes.client.CreateObject("SAPI.SpVoice"), *SAPI_LANGUAGES[language]
            ):
                if info.name not in seen:  # "David Desktop" and "David" are the same
                    seen.add(info.name)
                    found.append(info)
        except Exception:  # no Windows, or the speech output is missing
            pass

    thread = threading.Thread(target=search, daemon=True)
    thread.start()
    thread.join(4)
    return list(found)


def windows_rate(speed: float) -> int:
    """SAPI counts from -10 (a third) to 10 (three times as fast)."""
    return max(-10, min(10, round(10 * math.log(speed) / math.log(3))))


# -- settings -------------------------------------------------------------------------------------
def speed_from(value: object) -> float:
    try:
        return min(max(float(str(value).replace(",", ".")), SLOWEST), FASTEST)
    except ValueError:
        return 1.0


def connect(voice: Any, settings: Any) -> None:
    """The voice asks here with every sentence what is chosen: one line in the settings, no
    searching.
    """
    voice.chosen = lambda language: str(settings["mund"].get(f"stimme_{language}") or "")
    voice.speed = lambda: speed_from(settings["mund"].get("tempo") or 1)
    voice.volume = lambda: configuration.volume(settings)


def gender_of(identifier: str) -> str:
    return info_of(identifier).gender if identifier else ""


def after_start(morph: Any, wait_s: float = 15.0) -> None:
    """Log which voices Morph speaks with, and load the voice of the other language already when it
    is quiet: otherwise the first English sentence waits a second.
    """
    other = "de" if texts.base_language() == "en" else "en"

    def run() -> None:
        try:
            voices = {}
            for language in ("de", "en"):
                with texts.in_language(language):
                    voices[language] = morph.voice.shown_name()
            morph.log.write("stimme", **voices, tempo=morph.voice.speed())
            time.sleep(wait_s)
            from ..self_checks.memory_watch import GOOD, measure

            with texts.in_language(other):
                if (
                    morph.voice.is_on
                    and measure().ram == GOOD
                    and morph.voice.identifier().startswith("piper:")
                ):
                    morph.voice.preload_piper()
        except Exception as error:  # only a head start
            morph.log.write("fehler_stimme", grund=repr(error)[:200])

    threading.Thread(target=run, daemon=True).start()


# -- what the user says about it ------------------------------------------------------------------
# What Claude may change itself on request if the user puts it in other words
# (tool_list.FIXED_SETTINGS)
SENTENCES = {
    "Lass mich andere Stimmen hören": "Let me hear other voices",
    "Nimm eine Frauenstimme": "Use a female voice",
    "Nimm eine Männerstimme": "Use a male voice",
    "Sprich langsamer": "Speak slower",
    "Sprich schneller": "Speak faster",
    "Sprich in normalem Tempo": "Speak at normal speed",
}
_VOICE = re.compile(r"(?:stimmen?|voices?)$")
_OTHER = re.compile(
    r"(?:ander|verschieden|weiter|neu|besser|schöner|natürlicher)(?:e|en|er|es)|(?:an)?other|"
    r"different|new|better|nicer"
)
_YOUR = re.compile(r"deine[rn]?|your|du|you")
_WOMAN = re.compile(
    r"\b(?:frauen\s?stimmen?|weibliche[nr]?\s+stimmen?|stimme\s+(?:einer|von\s+einer)\s+frau|"
    r"(?:female|women|woman|woman\s?s)\s+voices?)\b"
)
_MAN = re.compile(
    r"\b(?:männer\s?stimmen?|männliche[nr]?\s+stimmen?|stimme\s+(?:eines|von\s+einem)\s+mann(?:es|"
    r"s)?|(?:male|men|man|man\s?s)\s+voices?)\b"
)
_LIKE_WHOM = re.compile(
    r"^(?:sprich|rede|klinge?|speak|talk|sound)\s+(?:wie|als|like|as)\s+(?:(?:eine?|"
    r"a)\s+)?(?:(?P<w>frau|woman)|(?P<m>mann|man))$"
)
_LANGUAGE = {
    **dict.fromkeys("englische englischen englischer english".split(), "en"),
    **dict.fromkeys("deutsche deutschen deutscher german".split(), "de"),
}
_HEAR = frozenset("hören anhören vorspielen spiel spiele hear listen play".split())
_CHANGE = frozenset(
    """
        ändern ändere änder wechseln wechsle wechsel umstellen auswählen aussuchen tauschen tausche
        change switch choose pick select
        """.split()
)
# Only words like these may stand beside it; if one is left over ("im Video", "aufnehmen", "zum
# Klimawandel"), a task is meant
_ALLOWED = (
    _HEAR
    | _CHANGE
    | frozenset(
        """
            lass lasse mich uns mir ich du dir deine deiner deinen die der das eine einer einen ein
            paar zeig zeige gib nimm nehme benutz benutze verwende nutze nehmen benutzen probier
            probiere teste sprich rede sprechen reden mit von hast hättest gibt es bei kennst welche
            welchen was für will möchte hätte brauche vor an aus um haben wählen kannst könntest
            kann könnte man wie auch noch eigentlich denn gern wieder alle ab let me i you your a an
            the some all with use take try give show do does have has are there which what can could
            would like want to need speak talk sound using out over how any
            """.split()
    )
)
_WHICH = re.compile(
    r"^(?:(?:welche|was\s+für\s+eine)\s+(?:deutsche\s+|englische\s+)?stimme\s+(?:hast|benutzt|"
    r"nutzt|nimmst|verwendest)\s+du(?:\s+(?:da|gerade|eigentlich|denn))*|"
    r"mit\s+welcher\s+stimme\s+(?:sprichst|redest)\s+du(?:\s+(?:gerade|eigentlich))*|"
    r"(?:which|what)\s+voice\s+(?:are\s+you\s+using|do\s+you\s+(?:use|"
    r"have))(?:\s+(?:right\s+)?now)?)$"
)
_WHICH_SPEED = (
    r"(?P<{0}>langsamer|langsam|gemächlicher|schneller|schnell|zügiger|slower|"
    r"more\s+slowly|slowly|faster|quicker|more\s+quickly|"
    r"(?:wieder\s+)?normal\s+schnell|in\s+normalem\s+tempo|"
    r"(?:at\s+)?(?:a\s+)?normal\s+(?:speed|pace))"
)
_A_BIT = (
    r"(?:(?:etwas|ein\s+(?:bisschen|wenig)|bisschen|noch|ab|immer|wieder|(?P<{0}>viel|"
    r"deutlich|much|a\s+lot)|a\s+bit|a\s+little|even)\s+)*"
)
_SPEAK = r"(?:sprich|sprech|spreche|sprechen(?:\s+sie)?|rede?|reden|lies|speak|talk|read)"
_SPEED = tuple(
    re.compile(match)
    for match in (
        rf"^{_SPEAK}\s+{_A_BIT.format('v')}{_WHICH_SPEED.format('t')}(?:\s+(?:vor|mit\s+mir|"
        rf"to\s+me|again))?$",
        rf"^(?:(?:kannst|könntest)\s+du|can\s+you|could\s+you)\s+(?:(?:speak|talk|"
        rf"read)\s+)?{_A_BIT.format('v')}{_WHICH_SPEED.format('t')}(?:\s+(?:sprechen|reden|"
        rf"vorlesen))?$",
        rf"^{_A_BIT.format('v')}{_WHICH_SPEED.format('t')}\s+(?:sprechen|reden|vorlesen)$",
    )
)
_TOO = re.compile(
    r"^(?:du\s+(?:sprichst|redest)\s+(?:(?P<v>viel)\s+|mir\s+|etwas\s+|"
    r"ein\s+bisschen\s+)*zu\s+(?P<a>schnell|langsam)|(?:sprich|rede?|redest|sprechen|"
    r"reden)\s+(?:doch\s+)?nicht\s+so\s+(?P<b>schnell|langsam)|nicht\s+so\s+(?P<c>schnell|"
    r"langsam)\s+(?:sprechen|reden)|"
    r"you(?:\s+a|\s?)re\s+(?:talking|speaking)\s+(?:(?P<w>way|much)\s+|"
    r"a\s+bit\s+)?too\s+(?P<d>fast|slow|quickly|slowly)|(?:don\s?t|do\s+not)\s+(?:talk|"
    r"speak)\s+so\s+(?P<e>fast|slow|quickly|slowly))$"
)
_TAKE = re.compile(
    r"^(?:(?:nimm|benutze?|verwende|nutze?|use|take)\s+(?:wieder\s+|again\s+)?(?:(?:die|"
    r"the)\s+)?(?:stimme|voice)\s+(?:von\s+|of\s+)?(?P<a>[^\W\d_]{3,20}(?:\s+(?:munter|"
    r"cheerful))?)|(?:nimm|benutze?|use)\s+(?P<b>[^\W\d_]{3,20}(?:\s+(?:munter|"
    r"cheerful))?)\s+(?:als|as\s+(?:the|your))\s*(?:stimme|voice)|"
    r"(?:sprich|rede|speak)\s+(?:wieder\s+)?(?:mit\s+der\s+stimme\s+von|wie|"
    r"with\s+the\s+voice\s+of)\s+(?P<c>thorsten(?:\s+munter)?|kerstin|linda|katja|stefan|hedda|"
    r"zira|david|mark))$"
)
_OLD_ONE = re.compile(
    r"^(?:(?:nimm|benutze?|use|go\s+back\s+to|back\s+to|"
    r"zurück\s+zu)\s+)(?:wieder\s+)?(?:deine[r]?|die|der|your|the)\s+(?:alte[n]?|normale[n]?|"
    r"übliche[n]?|vorherige[n]?|old|normal|usual|previous)\s+(?:stimme|voice)(?:\s+(?:wieder|"
    r"again))?$"
)
_NO_NAME = frozenset(
    """
        auf ab weg an aus raus heraus runter herunter leiser lauter wieder und oder lied video chor
        file off out up down from louder quieter for eines einer memo memos recorder mail chat input
        control assistant typing note message search
        """.split()
)
_DOWNLOAD = re.compile(
    r"^(?:lade?|hol|hole|download|load|get)\s+(?:mir\s+)?(?:die\s+|the\s+)?(?:stimmen?|"
    r"voices?)\s+(?P<n>.+?)(?P<nimm>\s+(?:und|and)\s+(?:nimm|use)\s+(?:sie|ihn|"
    r"it))?(?:\s+(?:herunter|runter))?$"
)
OPPOSITE = {"schnell": "langsamer", "fast": "langsamer", "quickly": "langsamer"}


def _from_catalogue(names: str) -> list[VoiceInfo]:
    """ "Kerstin und Thorsten munter": the voices for the names; empty as soon as one is no name."""
    found = []
    for name in re.split(r"\s+(?:und|and)\s+", names.strip()):
        hit = next(
            (info for info in _KNOWN.values() if name in (info.name.lower(), info.name_en.lower())),
            None,
        )
        if hit is None:
            return []
        found.append(hit)
    return found


def _how_fast(said: str) -> str:
    if match := next((match for pattern in _SPEED if (match := pattern.match(said))), None):
        word = match["t"]
        return (
            "normal"
            if "normal" in word
            else ("viel " if match["v"] else "")
            + (
                "langsamer"
                if word.startswith(("langsam", "gemächlich", "slow", "more slowly"))
                else "schneller"
            )
        )
    if match := _TOO.match(said):
        return ("viel " if match["v"] or match["w"] else "") + OPPOSITE.get(
            next(match[group] for group in "abcde" if match[group]), "schneller"
        )
    return ""


def understood(said: str) -> tuple[str, ...] | None:
    """What a whole sentence wants about Morph's voice; None: nothing, then it goes on as before.

    said: norm(text) without filler words. ("tempo", how), ("hoeren", language or ""), ("frau" |
    "mann", language or ""), ("nimm", name), ("lade", identifiers, "nimm" or ""), ("welche",).
    """
    words = said.split()
    if not 2 <= len(words) <= 12:
        return None
    if how := _how_fast(said):  # "Schneller!" alone still means the task
        return "tempo", how
    if _WHICH.match(said):
        return ("welche",)
    if match := _LIKE_WHOM.match(said):
        return ("frau" if match["w"] else "mann"), ""
    if _OLD_ONE.match(said):
        return "nimm", ""
    if (match := _TAKE.match(said)) and not _NO_NAME & set(
        (name := next(group for group in match.groups() if group)).split()
    ):
        return "nimm", name
    if (match := _DOWNLOAD.match(said)) and (group := _from_catalogue(match["n"])):
        return "lade", ",".join(info.identifier for info in group), "nimm" if match["nimm"] else ""
    if words[0] in ("es", "there"):  # "Es gibt andere Stimmen": a remark
        return None
    # otherwise the one Morph is speaking right now (VoiceChoice._which_language)
    language = next((_LANGUAGE[word] for word in words if word in _LANGUAGE), "")
    for who, pattern in (("frau", _WOMAN), ("mann", _MAN)):
        if (match := pattern.search(said)) and all(
            word in _ALLOWED or word in _LANGUAGE or _OTHER.fullmatch(word)
            for word in (said[: match.start()] + said[match.end() :]).split()
        ):
            return ("hoeren", language) if _HEAR & set(words) else (who, language)
    rest = [word for word in words if not _VOICE.match(word)]
    if len(rest) != len(words) - 1 or not all(
        word in _ALLOWED or word in _LANGUAGE or _OTHER.fullmatch(word) for word in rest
    ):
        return None
    other, your, change = (
        any(_OTHER.fullmatch(word) for word in rest),
        any(_YOUR.fullmatch(word) for word in rest),
        bool(_CHANGE & set(rest)),
    )
    hear, several = bool(_HEAR & set(rest)), bool({"stimmen", "voices"} & set(words))
    meant = (
        other
        or your
        and (change or hear or several)
        or len(rest) <= 2
        and (change or hear and several)
        or len(rest) > 1
        and any(word in _LANGUAGE for word in rest)
        or several
        and words[0] in ("welche", "which", "what")
        and {"gibt", "are"} & set(rest)
    )
    return ("hoeren", language) if meant else None


def works_without_key(parts: tuple) -> bool:
    """Hearing, speaking slower and another voice of this PC: harmless and quickly undone.

    Downloading and muting need more.
    """
    return bool(parts) and parts[0] in ("hoeren", "tempo", "welche", "nimm", "frau", "mann")


# -- hearing and choosing -------------------------------------------------------------------------
_NUMBER = {
    **dict.fromkeys("erste eins 1 first".split(), 1),
    **dict.fromkeys("zweite zwei zwo 2 second two".split(), 2),
    **dict.fromkeys("dritte drei 3 third three".split(), 3),
    **dict.fromkeys("vierte vier 4 fourth four".split(), 4),
    **dict.fromkeys("letzte last".split(), -1),
}
_CHOICE_ALLOWED = frozenset(
    """
        nimm ich nehme will möchte hätte gern gerne die den das der stimme nummer ja jo ok okay gut
        dann also lieber doch bitte mal gefällt mir am besten besser ist klingt finde bleib bei ab
        jetzt als deine use take i ll d want like the voice number one please is sounds best better
        nice yes yeah let s go with would prefer
        """.split()
)
_AGAIN = frozenset("nochmal nochmals wiederhole wiederhol again repeat replay".split())
_THIS_ONE = re.compile(
    r"^(?:(?:ja|nimm|genau|yes|use|take|i\s+like)\s+)*(?:die|diese|die\s+da|diese\s+da|this|that|"
    r"this\s+one|that\s+one)(?:\s+(?:stimme|hier|nehme\s+ich|will\s+ich|gefällt\s+mir|"
    r"ist\s+(?:gut|super|perfekt)|passt|bitte|please|voice|is\s+(?:good|great|perfect)))*$"
)
_STAY = re.compile(
    r"^(?:(?:nein|ne|no|ach|nee)\s+)*(?:bleib(?:e)?\s+(?:lieber\s+|doch\s+|"
    r"bitte\s+)*(?:bei\s+(?:deiner|der|dieser)(?:\s+(?:alten|jetzigen|bisherigen))?(?:\s+stimme)?|"
    r"so|wie\s+du\s+bist)|behalte?\s+(?:deine|die\s+(?:alte|jetzige))(?:\s+stimme)?|"
    r"keine(?:\s+(?:davon|von\s+(?:denen|beiden)))?|lass\s+(?:es|mal|sie)(?:\s+so)?|"
    r"(?:deine|die\s+(?:alte|jetzige))(?:\s+(?:stimme|ist\s+(?:besser|am\s+besten)))*|(?:keep|"
    r"stay\s+with|stick\s+with)\s+(?:yours|your\s+(?:old\s+|current\s+)?(?:voice|one)|"
    r"the\s+(?:old|current)\s+one|it)|none(?:\s+of\s+(?:them|those))?|nein(?:\s+danke)?|"
    r"no(?:\s+(?:thanks|thank\s+you))?|vergiss\s+es|egal|danke|never\s?mind|thanks)$"
)
_DOWNLOAD_THEM = re.compile(
    r"^(?:ja\s+|yes\s+|ok\s+|okay\s+)*(?:bitte\s+|please\s+)?(?:lade?|hol|hole|download|load|"
    r"get)\s+(?:sie|die|beide|alle|es|ihn|it|them|both|die\s+anderen?|"
    r"the\s+others?)(?:\s+(?:beide|alle|bitte|mal|dazu|herunter|runter|please))*$"
)


def choice_in(
    said: str, voices: list[VoiceInfo], downloadable: list[VoiceInfo], playing: bool
) -> tuple | None:
    """What a sentence after the voices were played means: ("nr", i), ("diese",), ("bleib",),
    ("nochmals", i or 0), ("laden", [voices]), ("ja",), None: something else. said: norm(text).
    """
    # yes, but which one?
    if said in ("ja", "ok", "okay", "gut", "ja gerne", "ja bitte", "yes", "yes please"):
        return ("ja",)
    if _DOWNLOAD_THEM.match(said):
        return ("laden", downloadable) if downloadable else None
    if (match := re.match(r"^(?:ja\s+)?(?:lade?|hol|download|get)\s+(.+)$", said)) and (
        group := [info for info in _from_catalogue(match[1]) if info in downloadable]
    ):
        return "laden", group
    if _STAY.match(said):
        return ("bleib",)
    if _THIS_ONE.match(said):  # after the playing "die" does not say any more which one: ask again
        return ("diese",) if playing else ("ja",)
    # "Die zweite klingt besser als die erste"
    words = [
        re.sub(r"^(erst|zweit|dritt|viert|letzt)e[nrs]?$", r"\1e", word)
        for word in re.split(r"\s+(?:als|than)\s+", said)[0].split()
    ]
    if not 1 <= len(words) <= 9:
        return None
    again, words = (
        bool(_AGAIN & set(words)) or words[-2:] == ["once", "more"],
        [
            word
            for word in words
            if word not in _AGAIN and word not in ("once", "more", "spiel", "spiele", "vor", "play")
        ],
    )
    numbers = [word for word in words if word in _NUMBER] or [
        word for word in words if word == "one" and len(words) <= 3
    ]
    if len(numbers) == 1 and all(word in _CHOICE_ALLOWED or word in _NUMBER for word in words):
        number = _NUMBER.get(numbers[0], 1)
        return ("nochmals" if again else "nr"), len(voices) if number < 0 else number
    if again and all(
        word in _CHOICE_ALLOWED or word in ("sie", "alle", "beide", "them", "all", "it")
        for word in words
    ):
        return "nochmals", 0
    rest = " ".join(words)
    for i, info in sorted(enumerate(voices, 1), key=lambda x: -len(x[1].name)):
        for label in {
            re.sub(r"\s*\(.*", "", written).lower()
            for written in (info.name, info.name_en)
            if written
        }:
            if re.search(rf"\b{re.escape(label)}\b", rest) and all(
                word in _CHOICE_ALLOWED
                for word in re.sub(rf"\b{re.escape(label)}\b", " ", rest).split()
            ):
                return "nr", i
    gender_of_word = {
        word: "w" for word in ("frau", "frauenstimme", "weibliche", "woman", "female", "lady")
    } | {word: "m" for word in ("mann", "männerstimme", "männliche", "man", "male")}
    if (
        (genders_said := [word for word in words if word in gender_of_word])
        and len(genders_said) == 1
        and all(word in _CHOICE_ALLOWED or word in gender_of_word for word in words)
    ):
        return (
            ("nr", next(iter(numbers_there), 0))
            if (
                numbers_there := [
                    i
                    for i, info in enumerate(voices, 1)
                    if info.gender == gender_of_word[genders_said[0]]
                ]
            )
            and len(numbers_there) == 1
            else None
        )
    return None


def has_piper() -> bool:
    return importlib.util.find_spec("piper") is not None


def available(voice: Any, language: str) -> list[VoiceInfo]:
    """What works on this PC in this language, the present one first."""
    with texts.in_language(language):
        now, all_of_them = voice.identifier(), []
        if voice.google_key:
            all_of_them += [
                f"google:{voice.chirp_voice.rpartition('-')[2] or 'Algenib'}",
                "google:Kore",
            ]
        folder = getattr(voice.piper_model, "parent", None)
        if folder is not None and has_piper():
            all_of_them += [
                f"piper:{path.stem}"
                for path in sorted(
                    folder.glob(f"{language}_*.onnx"),
                    key=lambda path: (f"piper:{path.stem}" not in _KNOWN, path.stem),
                )
                if voice.piper_is_complete(path)
            ]
    windows = windows_voices(language)
    if now == "windows:" and windows:
        now = windows[0].identifier
    known = {info.identifier: info for info in windows}
    return [
        known.get(identifier) or info_of(identifier)
        for identifier in dict.fromkeys([now, *all_of_them, *known])
    ]


def to_play(there: list[VoiceInfo]) -> list[VoiceInfo]:
    """At most four, the present one first.

    The ordinary Windows voices all sound similarly like a computer: only if a woman or a man would
    be missing otherwise.
    """
    plain = [
        info
        for info in there[1:]
        if info.kind == "windows" and "natural" not in info.short_id.lower()
    ]
    chosen = [info for info in there if info not in plain]
    for gender in "wm":
        if not any(info.gender == gender for info in chosen) and (
            extra := next((info for info in plain if info.gender == gender), None)
        ):
            chosen = [*chosen[: AT_MOST - 1], extra]
    return chosen[:AT_MOST] if len(chosen) > 1 else [*chosen, *plain][:2]


def downloadable(language: str, there: list[VoiceInfo]) -> list[VoiceInfo]:
    here = {info.identifier for info in there}
    return [info for info in CATALOGUE[language] if info.identifier not in here][:2]


def choice_of(morph: Any) -> VoiceChoice:
    """One per main program, built at the first use."""
    if getattr(morph, "_voice_choice", None) is None:
        morph._voice_choice = VoiceChoice(morph)
    return morph._voice_choice


class VoiceChoice:
    def __init__(self, morph: Any) -> None:
        self.morph = morph
        self.voices: list[VoiceInfo] = []  # what was just played; empty: there is nothing to choose
        self.downloadable: list[VoiceInfo] = []
        self.language, self.current, self.asked, self.until, self._stops = "de", 0, False, 0.0, 0
        self._google_mentioned = self._downloading = False

    # -- one sentence -----------------------------------------------------------------------------
    def is_choice(self, text: str) -> bool:
        """For "Hör frei zu" (Morph._counts_without_name): is Morph waiting for the choice after
        playing voices, and is this sentence clearly one? Only reads. Playing voices can start
        only with Morph's name, the key or a click.
        """
        from ..language.understanding import norm, without_wake_word

        return (
            bool(self.voices)
            and time.monotonic() <= self.until
            and choice_in(
                norm(without_wake_word(text, self.morph.config["ohr"]["weckwoerter"]) or text),
                self.voices,
                self.downloadable,
                not self.asked,
            )
            is not None
        )

    def takes(self, text: str, with_key: bool) -> bool:
        """Called by everyday.py before everything else: "Die zweite" after the voices were played.

        Every other sentence to Morph ends the choice and goes its usual way.
        """
        if not self.voices:
            return False
        morph = self.morph
        if time.monotonic() > self.until or getattr(morph, "_stops", 0) != self._stops:
            self._close()
            return False
        from ..language.understanding import norm, without_wake_word

        choice = choice_in(
            norm(without_wake_word(text, morph.config["ohr"]["weckwoerter"]) or text),
            self.voices,
            self.downloadable,
            not self.asked,
        )
        if choice is None:
            if with_key or getattr(morph, "_with_wake_name", False):
                self._close()
            return False
        (
            morph.everyday._question_coming,
            morph.everyday._only_yes,
            morph.everyday.offer,
            morph.everyday.question_until,
            morph._awake_until,
        ) = False, False, None, 0.0, 0
        # the first one is the one it already has
        if choice[0] == "bleib" or choice[0] == "nr" and choice[1] == 1:
            with texts.in_language(self.language):
                morph.reply(T("stimme.bleibt"))
            self._close()
        elif choice[0] == "laden":
            group = choice[1]
            self._close()
            self.download(group)
        elif choice[0] == "ja":
            self._ask(short=True)
        elif choice[0] == "nochmals":
            self._play(
                [choice[1]]
                if 1 <= choice[1] <= len(self.voices)
                else range(1, len(self.voices) + 1),
                again=True,
            )
        elif choice[0] == "nr" and not 1 <= choice[1] <= len(self.voices):
            self._ask(T("stimme.nur_so_viele", n=len(self.voices)))
        else:
            self.take(
                self.voices[(self.current or 1) - 1 if choice[0] == "diese" else choice[1] - 1],
                self.language,
            )
        return True

    @staticmethod
    def _which_language(named: str, text: str) -> str:
        """ "Let me hear other voices" means the English ones, even if Morph speaks German."""
        return named or (
            "en"
            if re.search(r"\bvoices?\b|\b(?:speak|talk|sound)\b", text, re.I)
            else texts.current_language()
        )

    def command(self, command: Command) -> bool:
        """A fixed sentence about Morph's voice (weiche: kind "stimme", except "an" and "aus")."""
        morph, (what, *rest) = self.morph, command.parts
        # first finish working or explaining, then play
        if morph.is_busy() and what not in ("tempo", "welche"):
            from ..safety.card_exemptions import LIKE_KEY, OVERHEARD

            morph.everyday.note_for_later(
                command.text,
                OVERHEARD
                if getattr(morph, "_sentence_overheard", False)
                else LIKE_KEY
                if getattr(morph, "_with_key_now", False) is True
                else False,
                confirmed=morph.everyday.approved,
            )
            morph.bubble(T("blase.vorgemerkt", satz=command.text[:80]))
            return True
        if what == "tempo":
            self.set_speed(rest[0])
        elif what == "welche":
            morph.reply(
                T(
                    "stimme.welche_jetzt",
                    name=available(morph.voice, texts.current_language())[0].label(),
                )
            )
        elif what == "hoeren":
            self.play_voices(self._which_language(rest[0], command.text))
        elif what in ("frau", "mann"):
            self.take_gender(
                "w" if what == "frau" else "m", self._which_language(rest[0], command.text)
            )
        elif what == "nimm":
            self.take_by_name(rest[0])
        elif what == "lade":
            self.download([_KNOWN[identifier] for identifier in rest[0].split(",")], bool(rest[1]))
        return True

    # -- what they do -----------------------------------------------------------------------------
    def _remember(self, name: str, value: str) -> None:
        self.morph.config["mund"][name] = value
        configuration.save_value(configuration.ROOT / "einstellungen.toml", "mund", name, value)
        self.morph.log.write("einstellung", art=name, wert=value)
        self.morph.voice.voice_changed()

    def set_speed(self, how: str) -> None:
        morph, now = self.morph, self.morph.voice.speed()
        step = STEP ** (2 if how.startswith("viel") else 1)
        new = (
            1.0
            if how == "normal"
            else speed_from(round(now / step if how.endswith("langsamer") else now * step, 2))
        )
        sentence = T(
            "stimme.grenze"
            if new == now and how != "normal"
            else f"stimme.{how.removeprefix('viel ')}"
        )
        if new != now:
            self._remember("tempo", str(new))
        # in the middle of the explanation it can be heard with the next sentence
        (morph._only_show if morph.is_busy() else morph.reply)(sentence)

    def take(self, info: VoiceInfo, language: str, say_it: bool = True) -> None:
        self._close()
        self._remember(f"stimme_{language}", info.identifier)
        if say_it:
            with texts.in_language(language):  # with the new voice, so in its language
                self.morph.reply(T("stimme.genommen"))

    def take_by_name(self, name: str) -> None:
        morph = self.morph
        if not name:
            self._close()
            self._remember(f"stimme_{texts.current_language()}", "")
            morph.reply(T("stimme.genommen"))
            return
        for language in sorted(
            ("de", "en"), key=lambda language: language != texts.current_language()
        ):
            for info in available(morph.voice, language):
                if name in {
                    re.sub(r"\s*\(.*", "", label).lower()
                    for label in (info.name, info.name_en)
                    if label
                }:
                    self.take(info, language)
                    return
        if group := _from_catalogue(name):
            self._offer_download(group, take_it=True)
        else:
            morph.reply(T("stimme.unbekannt", name=name.title()))

    def take_gender(self, gender: str, language: str) -> None:
        """ "Nimm eine Frauenstimme": the best one there is.

        If it is only one of Windows, Morph also offers one that sounds more natural.
        """
        morph, there = self.morph, available(self.morph.voice, language)
        if there and there[0].gender == gender and there[0].kind != "windows":
            morph.reply(T("stimme.schon"))
            return
        best = next(
            (
                info
                for info in sorted(
                    there, key=lambda info: ("google", "piper", "windows").index(info.kind)
                )
                if info.gender == gender
            ),
            None,
        )
        more = (
            [info for info in downloadable(language, there) if info.gender == gender]
            if has_piper()
            and (best is None or best.kind == "windows" and "natural" not in best.short_id.lower())
            else []
        )
        if best is not None:
            self.take(best, language, say_it=not more)
        if more:
            self._offer_download(
                more[:1], take_it=True, before=T("stimme.genommen") if best is not None else ""
            )
        elif best is None:
            morph.reply(T("stimme.keine_andere" if has_piper() else "stimme.piper_fehlt"))

    def play_voices(self, language: str) -> None:
        """Plays what is there and asks which one it is to be."""
        morph, voice = self.morph, self.morph.voice
        if voice.muted or not voice.is_on:
            morph.everyday._offer("Stimme an", T("stimme.gerade_aus"))
            return
        if not voice.google_key:  # entered only just now: counts without a restart
            try:
                from ..app.installation import read_key

                voice.google_key = read_key("google")
            except Exception:
                pass
        there = available(voice, language)
        self.voices, self.downloadable = (
            to_play(there),
            downloadable(language, there) if has_piper() else [],
        )
        self.language, self._stops = language, getattr(morph, "_stops", 0)
        if len(self.voices) < 2:
            group, self.voices = self.downloadable, []
            if group:
                self._offer_download(group, before=T("stimme.nur_eine"))
            else:
                morph.reply(T("stimme.keine_andere" if has_piper() else "stimme.piper_fehlt"))
            return
        morph.log.write("stimmen", sprache=language, da=[info.identifier for info in self.voices])
        self._play(range(1, len(self.voices) + 1))

    def _play(self, numbers: Iterable[int], again: bool = False) -> None:
        morph, self.asked, self.until = self.morph, False, time.monotonic() + 180
        morph._fixed_line = True
        for i in numbers:
            info = self.voices[i - 1]
            line = T("stimme.blase", i=i, n=len(self.voices), name=self._label(i))
            sentence = T(
                "stimme.probe",
                self.language,
                nr=T("stimme.zahlen", self.language).split("|")[i - 1],
            )
            print(T("kon.fest", satz=line), flush=True)

            def show(_: str, i: int = i, line: str = line) -> None:
                self.current = i
                morph.bubble(line)

            with texts.in_language(self.language):
                morph.voice.say(sentence, show=show, voice=info.identifier)
        self._ask(short=again)

    def _label(self, i: int) -> str:
        return (
            T("stimme.jetzige", name=self.voices[i - 1].label())
            if i == 1
            else self.voices[i - 1].label()
        )

    def _ask(self, before: str = "", short: bool = False) -> None:
        """What else there would be, and at the end the question: then Morph listens.

        Every sentence has its own line in the bubble.
        """
        morph = self.morph
        lines, short = [], short or bool(before)
        if not morph.voice.google_key and not self._google_mentioned and not short:
            lines.append((T("stimme.google"), T("stimme.google_wie")))
            self._google_mentioned = True
        if self.downloadable and not short:
            sentence = T(
                "stimme.auch",
                namen=self._labels(self.downloadable),
                mb=sum(info.mb for info in self.downloadable),
            )
            lines.append((sentence, sentence))
        shown_list = ", ".join(f"{i} {self._label(i)}" for i in range(1, len(self.voices) + 1))
        lines.append((f"{before} {T('stimme.frage')}".strip(), T("stimme.liste", liste=shown_list)))
        self.until = time.monotonic() + 180
        for sentence, line in lines:
            print(T("kon.fest", satz=line), flush=True)

            def show(_: str, line: str = line) -> None:
                morph.bubble(line)
                if line == lines[-1][1]:
                    self.asked, self.until = True, time.monotonic() + CHOICE_S

            morph.voice.say(sentence, show=show)
        morph._last_language = texts.current_language()
        everyday = morph.everyday
        # _nur_ja: what else is talked in the room is no task
        everyday.offer, everyday._question_coming, everyday._only_yes, everyday._is_noisy = (
            None,
            True,
            True,
            False,
        )

        def close_when_over() -> None:
            if time.monotonic() > self.until:
                self._close()

        timer = threading.Timer(180 + CHOICE_S, close_when_over)
        timer.daemon = True
        timer.start()

    def _close(self) -> None:
        if self.voices:
            self.voices, self.downloadable, self.current = [], [], 0
            self.morph.voice.voice_changed()  # what was loaded only for trying frees the memory

    # -- downloading ------------------------------------------------------------------------------
    @staticmethod
    def _labels(group: list[VoiceInfo]) -> str:
        return T("stimme.und").join(
            f"{info.label()}{T('stimme.' + info.gender) if info.gender else ''}" for info in group
        )

    def _offer_download(
        self, group: list[VoiceInfo], take_it: bool = False, before: str = ""
    ) -> None:
        if not has_piper():
            self.morph.reply(T("stimme.piper_fehlt"))
            return
        sentence = T(
            "stimme.lade_satz", namen=T("stimme.und").join(info.label() for info in group)
        ) + (T("stimme.nimm_satz") if take_it else "")
        size = sum(info.mb for info in group)
        question = T("stimme.lade_frage", namen=self._labels(group), mb=size)
        self.morph.everyday._offer(sentence, f"{before} {question}".strip())

    def download(self, group: list[VoiceInfo], take_it: bool = False) -> None:
        morph = self.morph
        if self._downloading or not has_piper():
            morph.reply(T("stimme.laedt_schon" if self._downloading else "stimme.piper_fehlt"))
            return
        self._downloading = True
        morph.reply(
            T(
                "stimme.laedt",
                namen=T("stimme.und").join(info.label() for info in group),
                mb=sum(info.mb for info in group),
            )
        )
        threading.Thread(
            target=texts.keeping_language(self._download), args=(group, take_it), daemon=True
        ).start()

    def _download(self, group: list[VoiceInfo], take_it: bool) -> None:
        morph = self.morph
        from . import voice

        try:
            for info in group:
                voice.download_piper(
                    info.short_id,
                    morph.voice.piper_model.parent,
                    lambda line: print(texts.translate(line), flush=True),
                )
        except Exception as error:
            morph.log.write("fehler_stimme", grund=repr(error)[:200])
            reason = (
                "fehlt"
                if getattr(error, "code", None) == 404
                else "platz"
                if getattr(error, "errno", None) == 28
                else "netz"
            )
            (morph._only_show if morph.is_busy() else morph.reply)(
                T("stimme.lade_fehler", grund=T(f"stimme.grund.{reason}"))
            )
            return
        finally:
            self._downloading = False
        morph.log.write("stimme_geladen", namen=[info.short_id for info in group])
        # the usual way: if Morph is working right now, it comes afterwards
        english = group[0].short_id.startswith("en_")
        sentence = (
            f"{'Use the voice' if english else 'Nimm die Stimme'} "
            f"{(group[0].name_en or group[0].name) if english else group[0].name}"
            if take_it
            else f"Lass mich {'englische' if english else 'deutsche'} Stimmen hören"
        )
        morph.everyday.note_for_later(sentence, False)
