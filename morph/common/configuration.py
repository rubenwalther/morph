"""Reads einstellungen.toml and regeln.toml.

A wrong line in einstellungen.toml does not stop Morph (config_repair.py); if the file is missing or
regeln.toml is wrong, it does not start.
"""

from __future__ import annotations

import contextlib
import os
import re
import threading
import tomllib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

# the folder of the program, with the pages (web/) and the add-ons; ROOT is the one around it, with
# the settings
PACKAGE = Path(__file__).resolve().parent.parent
ROOT = PACKAGE.parent
# The second account ([gehirn] konto): value in einstellungen.toml, key "anthropic_<value>" in the
# keyring, a folder of its own for Claude Code "~/.claude-<value>". SECOND_ACCOUNT_NAME appears in
# sentences ("mit dem Zweitkonto", "Für das Zweitkonto ...").
SECOND_ACCOUNT, SECOND_ACCOUNT_NAME = "second", "Zweitkonto"
# the same name in English sentences ([ohr] sprache = "en")
SECOND_ACCOUNT_NAME_EN = "second account"
REQUIRED = {
    "gehirn": {
        "modell": str,
        "gruendlichkeit": str,
        "schnell": bool,
        "bild_nach_aktion": bool,
        "max_runden": int,
    },
    "kosten": {"je_auftrag": float, "je_tag": float, "je_monat": float},
    "tasten": {"sprechen": str, "stopp": str},
    "ohr": {
        "immer_zuhoeren": bool,
        "weckwoerter": list,
        "modell": str,
        "sprache": str,
        "mikrofon": str,
    },
    "mund": {"an": bool, "stimme": str, "zeichen_je_monat": int},
    "freigabe": {"warten_s": int, "bedenkzeit_s": int},
}
RULE_LISTS = (
    "gesperrte_prozesse",
    "gesperrte_titel",
    "zahlwoerter",
    "gesperrte_seiten",
    "nie_druecken",
    "nie_druecken_teile",
    "erst_fragen",
    "enter_sendet",
    "browser",
    "enter_harmlos",
    "freie_seiten",
    "nachrichtenfelder",
)
# these lists allow something: only what is in regeln.toml counts here
ALLOWING_LISTS = ("enter_harmlos", "freie_seiten", "stumme_programme")
# these block or ask: what is shipped always applies (minimum_rules)
MINIMUM_LISTS = tuple(name for name in RULE_LISTS if name not in ALLOWING_LISTS)


class ConfigError(Exception):
    """Names file and line in the user's language: the sentence is shown like this in the console
    and in the app. file: which one it is, for the button that opens it.
    """

    file: Path | None = None


def _error(file: Path, what: str, line: int = 0, **details: Any) -> ConfigError:
    from .texts import T

    error = ConfigError(
        f"{T('kon.konfig.zeile', datei=file.name, zeile=line) if line else file.name}: "
        f"{T(f'kon.konfig.{what}', **details)}"
    )
    error.file = file
    return error


def line_of(text: str, section: str, name: str = "") -> int:
    """The line of the section, or of this value inside it; 0 if it does not exist."""
    is_here = False
    for number, line in enumerate(text.splitlines(), 1):
        if header := re.match(r"\s*\[([^\[\]]+)\]\s*(?:#.*)?$", line):
            is_here = header[1].strip() == section
            if is_here and not name:
                return number
        elif is_here and name and re.match(rf"\s*{re.escape(name)}\s*=", line):
            return number
    return 0


def read_toml(path: Path) -> dict:
    """Reads a settings file.

    Broken: ConfigError with file and line. The message of tomllib alone names no file and is only
    in English.
    """
    try:
        raw = path.read_bytes()
    except FileNotFoundError as error:
        raise _error(path, "fehlt") from error
    try:
        text = raw.decode("utf-8-sig")  # some editors write a byte order mark
    except UnicodeDecodeError as error:
        raise _error(path, "kodierung", raw[: error.start].count(b"\n") + 1) from error
    try:
        return tomllib.loads(text)
    except tomllib.TOMLDecodeError as error:
        reason = str(error)
        # otherwise "(at end of document)"
        line = (
            int(match[1])
            if (match := re.search(r"\(at line (\d+)", reason))
            else text.rstrip().count("\n") + 1
        )
        if duplicate := re.match(r"Cannot declare \((.+?),?\) twice", reason):
            section = ".".join(re.findall(r"'([^']*)'", duplicate[1]))
            raise _error(
                path, "doppelt", line, teil=section, oben=line_of(text, section)
            ) from error
        raise _error(
            path,
            "zweimal" if reason.startswith("Cannot overwrite a value") else "unlesbar",
            line,
            grund=re.sub(r"\s*\(at [^)]*\)$", "", reason),
        ) from error


@dataclass
class Switches:
    """What can be switched in the rules at runtime.

    One object for everyone who holds the same rules (gatekeeper, eyes, tools, helpers), so
    switching applies everywhere at once.
    """

    # block windows with general payment words in the title; on by default (safe)
    number_words: bool = True


@dataclass(frozen=True)
class Rules:
    gesperrte_prozesse: tuple[str, ...] = ()
    # always blocked: banks, payment services, password managers, keys
    gesperrte_titel: tuple[str, ...] = ()
    # general payment words (payment, checkout ...): blocked while switches.number_words is on
    zahlwoerter: tuple[str, ...] = ()
    gesperrte_seiten: tuple[str, ...] = ()
    nie_druecken: tuple[str, ...] = ()
    nie_druecken_teile: tuple[str, ...] = ()
    erst_fragen: tuple[str, ...] = ()
    enter_sendet: tuple[str, ...] = ()
    browser: tuple[str, ...] = ()
    enter_harmlos: tuple[str, ...] = ()
    freie_seiten: tuple[str, ...] = ()
    nachrichtenfelder: tuple[str, ...] = ()
    # do not tell Windows about their buttons, and a wrong click does no harm there; may be missing
    stumme_programme: tuple[str, ...] = ()
    switches: Switches = field(default_factory=Switches, compare=False)


@dataclass
class Config:
    values: dict = field(default_factory=dict)
    rules: Rules = field(default_factory=Rules)
    # config_repair.Finding: where something else applies than what einstellungen.toml says
    findings: list = field(default_factory=list)
    # what is missing for thinking (__main__.setup_before_start)
    missing_connection: str | None = None

    def __getitem__(self, section: str) -> dict:
        content: dict = self.values[section]
        return content


# Morph's own windows (console, log): always blocked, even with an older regeln.toml, which an
# update never replaces
OWN_TITLES = ("morph läuft", "morph: protokoll", "morph: log")
# and its own programs; "dirigent.exe" is also what uia.py calls its own windows
OWN_PROGRAMS = ("dirigent.exe", "morph.exe")


@lru_cache(maxsize=1)
def minimum_rules() -> dict[str, tuple[str, ...]]:
    """The shipped block lists, the minimum.

    regeln.toml belongs to the user and is never replaced by an update: if the lists were only in
    there, everything added since would be missing for good. Generated from regeln.toml by
    werkbank/handbuch.py. If the file is missing the program does not start: rather not at all than
    without blocks.
    """
    path = PACKAGE / "mindestregeln.toml"
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
        return {
            list_name: tuple(str(item).lower() for item in raw[list_name])
            for list_name in MINIMUM_LISTS
        }
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError, KeyError, TypeError) as error:
        raise _error(path, "beschaedigt", grund=type(error).__name__) from error


def read_rules(path: Path) -> Rules:
    """regeln.toml plus everything that is shipped: nothing of that can be removed, only added
    to."""
    raw = read_toml(path)
    missing = [
        list_name
        for list_name in RULE_LISTS
        if not isinstance(raw.get(list_name), list) or not raw[list_name]
    ]
    if missing:  # an empty block list is never intended
        raise _error(path, "listen", namen=", ".join(missing))
    raw["gesperrte_titel"] += [title for title in OWN_TITLES if title not in raw["gesperrte_titel"]]
    silent, minimum = raw.get("stumme_programme"), minimum_rules()
    lists: dict[str, Any] = {
        list_name: tuple(
            dict.fromkeys(
                (*(str(item).lower() for item in raw[list_name]), *minimum.get(list_name, ()))
            )
        )
        for list_name in RULE_LISTS
    }
    return Rules(
        **lists,
        stumme_programme=tuple(str(item).lower() for item in silent)
        if isinstance(silent, list)
        else (),
    )


# What is off at first for new users, explained in docs/configuration.md and experiments.py:
# experiments and what has hardly or never run on Windows. Only applies together with `schlank =
# true` under [versuche], which is in every newly shipped einstellungen.toml. An older file (0.9.x)
# does not have the line, and an update never replaces it: there everything that was on stays on.
OFF_AT_FIRST = frozenset(
    {
        "versuche.reflexe",
        "versuche.frueh",
        "versuche.vorschlagen",
        "versuche.austausch",
        "versuche.anrufe",
        "versuche.ablaeufe",
        "versuche.gespraech",
        "versuche.chat",
        "lernen.nachlesen",
        "lernen.papier",
        "buehne.tafel_ordnet",
        "addons.an",
        "schwarm.an",
    }
)


def starts_lean(config: Any) -> bool:
    """[versuche] schlank: did the user start with a version in which experiments are off at first?

    Only an explicit true.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("versuche")
    return isinstance(section, dict) and section.get("schlank") is True


def is_switched_on(config: Any, id_: str) -> bool:
    """A switch that may be missing ("versuche.reflexe").

    If it is there it counts, and only an explicit false means off; if it is missing it is on,
    unless it belongs to what is off at first.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    table, _, name = id_.partition(".")
    section = values.get(table)
    value = section.get(name) if isinstance(section, dict) else None
    return (
        value is not False
        if value is not None
        else not (id_ in OFF_AT_FIRST and starts_lean(values))
    )


def reflexes_on(values: Any) -> bool:
    """[versuche] reflexe."""
    return is_switched_on(values, "versuche.reflexe")


# under ROOT; a private addition, never in git (.gitignore)
PRIVATE_FILE = Path("morph") / "einstellungen.privat.toml"


def fill_in(raw: dict, private: dict) -> dict:
    """Fills in raw (einstellungen.toml) from private, only what is missing, per table and key: what
    is in einstellungen.toml always wins, even a whole table with fewer keys. Changes raw in
    place and returns it.
    """
    for section, values in private.items():
        if section not in raw:
            raw[section] = dict(values) if isinstance(values, dict) else values
        elif isinstance(raw[section], dict) and isinstance(values, dict):
            for name, value in values.items():
                raw[section].setdefault(name, value)
    return raw


def read_private(root: Path = ROOT) -> dict:
    """morph/einstellungen.privat.toml: a private addition that does not override
    einstellungen.toml but only fills it in. Missing: {}. Broken: ConfigError.
    """
    path = root / PRIVATE_FILE
    if not path.is_file():
        return {}
    try:
        return read_toml(path)
    except OSError as error:
        raise _error(path, "beschaedigt", grund=type(error).__name__) from error


def read_leniently(root: Path | None = None) -> dict:
    """einstellungen.toml with the private addition as raw values, unchecked; whatever is missing or
    broken stays empty, the rest counts. For the language before every command (also --help) and
    for the menu of the app, which have to work even with broken settings.
    """
    from .config_repair import read as lenient

    root_folder = root or ROOT
    try:
        raw = lenient((root_folder / "einstellungen.toml").read_bytes())[0]
    except OSError:
        raw = {}
    with contextlib.suppress(ConfigError):
        fill_in(raw, read_private(root_folder))
    return raw


def read(root: Path = ROOT) -> Config:
    from . import config_repair, naming

    file = root / "einstellungen.toml"
    try:
        raw, findings, text = config_repair.read(file.read_bytes())
    except FileNotFoundError as error:
        raise _error(file, "fehlt") from error
    fill_in(raw, read_private(root))
    findings += config_repair.check(raw, text, REQUIRED)
    raw["ohr"]["weckwoerter"] = naming.wake_words(raw)  # its own name comes first; a list as before
    return Config(
        raw,
        read_rules(root / "regeln.toml"),
        sorted(findings, key=lambda finding: (not finding.is_loud, finding.line)),
    )


def broken_file(root: Path | None = None, include_wrong_lines: bool = False) -> str:
    """The name of the file that keeps Morph from starting; "" if everything can be read.

    For the button in the app that opens exactly this file. include_wrong_lines: or the file in
    which a line is wrong.
    """
    try:
        if any(finding.is_loud for finding in read(root or ROOT).findings) and include_wrong_lines:
            return "einstellungen.toml"
    except ConfigError as error:
        return (
            error.file.name
            if error.file is not None and error.file.name in ("einstellungen.toml", "regeln.toml")
            else ""
        )
    except (OSError, ValueError):
        pass
    return ""


# reading, changing and writing belong together: settings are changed from several threads
_SAVE_LOCK = threading.Lock()
# also when written differently by hand: tempo = 1.2, modell='...'
_OLD_VALUE = r"""(?:"[^"\n]*"|'[^'\n]*'|[^\s"'#\[{][^\s#]*)"""


def save_value(file: Path, table: str, key: str, value: object) -> bool:
    """Changes a value (text, number, on or off) in a table of einstellungen.toml; comments are
    kept. If the line or the whole table is missing (an older file, which an update never
    replaces) it is created. False: the file could not be read afterwards, or another program is
    locking it. Then it stays as it was, and the change itself is completed instead of stopping
    halfway.
    """
    raw = (
        ("true" if value else "false")
        if isinstance(value, bool)
        else repr(value)
        if isinstance(value, (int, float))
        else '"' + re.sub(r'["\\\n]', "", str(value)) + '"'
    )
    try:
        return _save_value(file, table, key, raw)
    except PermissionError:
        from .texts import T

        print(T("kon.gesperrt", datei=file.name), flush=True)
        return False


def _save_value(file: Path, table: str, key: str, raw: str) -> bool:
    with _SAVE_LOCK:
        from . import config_repair

        content = config_repair.decode(file.read_bytes())[0]
        # also with a comment behind it ("[schwarm]   # ...")
        header = re.search(
            rf"(?m)^[ \t]*\[[ \t]*{re.escape(config_repair.actual_header(content, table))}[ "
            rf"\t]*\][ \t]*(?:#.*)?$",
            content,
        )
        if not header:
            changed = content.rstrip("\n") + f"\n\n[{table}]\n{key} = {raw}\n"
        else:
            # indented only with a name: otherwise it is part of a list
            next_header = re.search(r"(?m)^(?:\[|[ \t]+\[[ \t]*[A-Za-z_])", content[header.end() :])
            section_end = header.end() + (
                next_header.start() if next_header else len(content) - header.end()
            )
            section_text, count = re.subn(
                rf"(?m)^[ \t]*{re.escape(key)}[ \t]*=[ \t]*{_OLD_VALUE}",
                f"{key} = {raw}",
                content[header.end() : section_end],
                count=1,
            )
            # commented out (experiments in the template): exactly this line becomes the valid one,
            # including its explanation
            if not count:
                section_text, count = re.subn(
                    rf"(?m)^[ \t]*#[ \t]*{re.escape(key)}[ \t]*=[ \t]*{_OLD_VALUE}",
                    f"{key} = {raw}",
                    content[header.end() : section_end],
                    count=1,
                )
            # line missing (older einstellungen.toml): create it right below the table
            if not count:
                section_text = f"\n{key} = {raw}" + content[header.end() : section_end]
            changed = content[: header.end()] + section_text + content[section_end:]
        try:
            tomllib.loads(changed)
        except tomllib.TOMLDecodeError:
            if header:  # if it was exactly this line, all of it goes, up to its explanation
                cleaned = re.sub(
                    rf"(?m)^{re.escape(key)} = {re.escape(raw)}(?=\S| +[^\s#])[^#\n]*",
                    lambda _: f"{key} = {raw}  ",
                    section_text,
                    count=1,
                )
                changed = content[: header.end()] + cleaned + content[section_end:]
            if not config_repair.still_takes_effect(content, changed, table, key, raw):
                return False
        write_atomically(file, changed)
    return True


def write_atomically(file: Path, text: str) -> None:
    """Writes a temporary file first, then swaps: if the disk is full or it crashes in between, the
    old file stays intact; otherwise Morph would never start again.
    """
    temporary = file.with_name(file.name + ".neu")
    try:
        temporary.write_text(text, encoding="utf-8")
    except OSError:
        temporary.unlink(missing_ok=True)
        raise
    try:
        os.replace(temporary, file)
    # Windows: another program has it open right now. Writing usually works anyway
    except PermissionError:
        try:
            file.write_text(text, encoding="utf-8")
        except PermissionError:
            temporary.unlink(missing_ok=True)
            raise
        temporary.unlink(missing_ok=True)


# German and English, both complete: recognition, announcements, stage, menu, instructions for
# Claude
LANGUAGES = ("de", "en")


# if einstellungen.toml is missing or names no supported language; the same as in the shipped file
DEFAULT_LANGUAGE = "en"


def language(config: Any) -> str:
    """[ohr] sprache as the language of Morph: "de" or "en".

    The same line tells the speech recognition what to expect. Anything starting with "en" ("en",
    "en-US", "english") is English, "de", "deutsch" and "german" are German; everything else, also a
    missing value, means DEFAULT_LANGUAGE.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    ear = values.get("ohr")
    value = str((ear if isinstance(ear, dict) else {}).get("sprache") or "").strip().lower()
    return (
        "en"
        if value.startswith("en")
        else "de"
        if value.startswith(("de", "german"))
        else DEFAULT_LANGUAGE
    )


def second_account_name(language_code: str = "de") -> str:
    """The name of the second account in sentences, per language."""
    return SECOND_ACCOUNT_NAME_EN if language_code == "en" else SECOND_ACCOUNT_NAME


def is_muted_in_video(config: Any) -> bool:
    """[buehne] video_stumm: in video mode Morph does not speak, the speech bubble shows the text,
    because the voice should not be heard in the video. Default true; only an explicit false lets
    it speak.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("buehne")
    return not (isinstance(section, dict) and section.get("video_stumm") is False)


def shows_subtitles(config: Any) -> bool:
    """[buehne] video_untertitel: in video mode the stage shows at the bottom what the user said
    (many people watch videos without sound). Default true; only an explicit false turns it off.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("buehne")
    return (
        isinstance(section, dict)
        and section.get("videomodus") is True
        and section.get("video_untertitel") is not False
    )


def talkativeness(config: Any) -> str:
    """How much it talks: "normal", "wenig" ([mund] redet) or "nichts" ([mund] an = false:
    everything is only shown next to the figure). With "wenig" Claude keeps it short, and
    confirmations, progress and suggestions are only shown (voice.py).
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("mund")
    section = section if isinstance(section, dict) else {}
    return (
        "nichts"
        if section.get("an") is False
        else "wenig"
        if str(section.get("redet") or "").strip().lower() == "wenig"
        else "normal"
    )


def talkativeness_lines(mode: str) -> dict:
    """The same as lines under [mund].

    With "nichts" redet stays as it is: after "Stimme an" it talks as much as before.
    """
    return {"an": False} if mode == "nichts" else {"an": True, "redet": mode}


def stays_out_of_videos(config: Any) -> bool:
    """[mund] nicht_hineinreden: while a video, a call or a game is running, confirmations and
    suggestions are only shown next to the figure (voice.py, other_sounds.SoundWatch.running).
    Default true; only an explicit false turns it off.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("mund")
    return not (isinstance(section, dict) and section.get("nicht_hineinreden") is False)


APPEARANCES = ("dunkel", "hell", "klassisch")


def appearance(config: Any) -> str:
    """[buehne] aussehen: "dunkel" (default), "hell" or "klassisch" (the board with handwriting as
    up to v8). Anything unknown counts as "dunkel".
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("buehne")
    value = str(section.get("aussehen") or "").strip().lower() if isinstance(section, dict) else ""
    return value if value in APPEARANCES else "dunkel"


SKINS, MOVEMENTS, LOOKS = (
    ("morph", "aurora"),
    ("bogen", "tropfen", "strom"),
    ("auto", "perle", "aurora"),
)


def skin(config: Any) -> dict[str, str]:
    """[buehne] skin and [aurora] bewegung, look: which figure it is, how Aurora flies and which
    colour she has ("auto": depends on light and dark). Anything unknown counts as the default,
    which is the first one.
    """
    values = config.values if isinstance(config, Config) else (config or {})

    def choose(table: str, name: str, allowed: tuple[str, ...]) -> str:
        section = values.get(table)
        value = str(section.get(name) or "").strip().lower() if isinstance(section, dict) else ""
        return value if value in allowed else allowed[0]

    return {
        "wer": choose("buehne", "skin", SKINS),
        "bewegung": choose("aurora", "bewegung", MOVEMENTS),
        "look": choose("aurora", "look", LOOKS),
    }


def plays_plop(config: Any) -> bool:
    """[aurora] plopp: a very quiet sound when she comes home from a flight.

    Default true, and only for her.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("aurora")
    return skin(config)["wer"] == "aurora" and not (
        isinstance(section, dict) and section.get("plopp") is False
    )


# small, normal, large, huge; normal, large, very large
FIGURE_SIZES, FONT_SIZES = (0.8, 1.0, 1.25, 1.5), (1.0, 1.15, 1.3)


def size_of(config: Any, what: str) -> float:
    """[buehne] figur and schrift: the size of the figure and of the text, 1.0 is normal.

    Values in between count as the nearest step, unknown ones as normal.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("buehne")
    steps, value = (
        {"figur": FIGURE_SIZES, "schrift": FONT_SIZES}[what],
        section.get(what) if isinstance(section, dict) else None,
    )
    try:
        number = float(str(value).replace(",", ".")) if not isinstance(value, bool) else 1.0
    except ValueError:
        return 1.0
    return min(steps, key=lambda step: abs(step - number)) if number == number else 1.0


SCREEN_CHOICES = (
    "maus",
    "haupt",
    "links",
    "rechts",
    "oben",
    "unten",
    "mitte",
    "links oben",
    "rechts oben",
    "links unten",
    "rechts unten",
)


def work_screen(config: Any) -> str:
    """[augen] bildschirm: the screen it works on (pictures, stage, new windows, arranging).

    "maus" (default: the screen under the mouse), "haupt", "links", "rechts", "oben", "unten" or a
    number (order of Windows, from 0; as number or text, save_value writes "1"). Anything unknown
    counts as "maus". Their names follow from their position (window_layouts.screen_names).
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("augen")
    value = section.get("bildschirm") if isinstance(section, dict) else None
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value) if value >= 0 else "maus"
    value = str(value or "").strip().lower()
    return value if value in SCREEN_CHOICES or value.isdigit() else "maus"


def countdown_needs_key(config: Any) -> bool:
    """[freigabe] countdown_nur_mit_taste: the countdown (Opus, helpers) only exists for tasks with
    the key held or typed; with the wake word the waiting card is used, because a video could say
    the wake word too. Default true; only an explicit false turns it off, any other value (also a
    typo) leaves it on.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("freigabe")
    return not (isinstance(section, dict) and section.get("countdown_nur_mit_taste") is False)


def settings_need_key(config: Any) -> bool:
    """[freigabe] einstellungen_nur_mit_taste: commands that change a setting (model, way, account,
    video mode, payment words off, language, screen ...) or close windows only work with the key
    held, typed or from the menu of the app, never with the wake word: a video could say that
    too. Default true; only an explicit false turns it off. "Hör immer zu", switching to the API
    and "Alles beenden" always need the key, even with false (understanding.only_with_key).
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("freigabe")
    return not (isinstance(section, dict) and section.get("einstellungen_nur_mit_taste") is False)


def yes_without_key(config: Any) -> bool:
    """[freigabe] ja_ohne_taste: "Morph, mach es trotzdem" also approves a waiting card without the
    key, as long as nothing on the PC is running that could talk (other_sounds.py). Never for
    deleting, terminals, installing and starting programs, never for cards of chats, helpers and
    queued tasks. Only an explicit true: someone in the room could say it too.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("freigabe")
    return isinstance(section, dict) and section.get("ja_ohne_taste") is True


def explains_cards(config: Any) -> bool:
    """[freigabe] erklaeren: a card says in plain words what will happen (commands_in_words.py).

    Default true. Only an explicit false turns it off; the card is then as short as it can be.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("freigabe")
    return not (isinstance(section, dict) and section.get("erklaeren") is False)


def card_mode(config: Any) -> str:
    """[freigabe] karten: "immer" (default) or "wichtig".

    With "wichtig" anything that can be undone and concerns nobody else runs without a card
    (card_exemptions.py), as long as the task certainly comes from the user. Only the exact word
    turns it on, any other value (also a typo) means "immer".
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("freigabe")
    return (
        "wichtig"
        if isinstance(section, dict)
        and str(section.get("karten") or "").strip().lower() == "wichtig"
        else "immer"
    )


def is_persistent(config: Any) -> bool:
    """[dauer] immer: persistent mode.

    Every task runs until it is done, without a limit per task. Only an explicit true.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("dauer")
    return isinstance(section, dict) and section.get("immer") is True


def experiment_on(config: Any, name: str) -> bool:
    """[versuche] <name>: an experiment with a switch of its own (is_switched_on)."""
    return is_switched_on(config, f"versuche.{name}")


def experiment_on_request(config: Any, name: str) -> bool:
    """[versuche] von_selbst, erklaeren: experiments that are only on with an explicit true."""
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("versuche")
    return isinstance(section, dict) and section.get(name) is True


def learning_on(config: Any, what: str) -> bool:
    """[lernen] nachlesen, papier, umstellen (is_switched_on).

    While off they are not loaded, and Claude only knows that they exist (experiments.py).
    """
    return is_switched_on(config, f"lernen.{what}")


def volume(config: Any) -> float:
    """[mund] lautstaerke in percent, as a factor. Unreadable means full volume, never silent."""
    values = config.values if isinstance(config, Config) else (config or {})
    value = (
        (values.get("mund") or {}).get("lautstaerke")
        if isinstance(values.get("mund"), dict)
        else 100
    )
    return (
        min(max(float(value), 10.0), 100.0) / 100
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else 1.0
    )


def click_pause(config: Any) -> float:
    """[hand] klickpause_s: how long the figure points at a spot before Morph clicks there.

    Unreadable means at once.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    value = (
        (values.get("hand") or {}).get("klickpause_s")
        if isinstance(values.get("hand"), dict)
        else 0
    )
    return (
        min(max(float(value), 0.0), 3.0)
        if isinstance(value, (int, float)) and not isinstance(value, bool)
        else 0.0
    )


def connection_on(config: Any) -> bool:
    """[verbinden] an: Claude chats on this PC may reach Morph through the bridge (chat_bridge.py).

    Only an explicit true: otherwise nothing listens.
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("verbinden")
    return isinstance(section, dict) and section.get("an") is True


def addons_on(config: Any) -> bool:
    """[addons] an: extras from morph/addons/ (addons.py). Off: none of them is loaded."""
    return is_switched_on(config, "addons.an")


def blocks_number_words(config: Any) -> bool:
    """[pfoertner] zahlwoerter: block windows with general payment words in the title (payment,
    checkout, bezahlen ...). Default true; only an explicit false turns it off, any other value
    (also a typo) leaves it on. Banks, payment services, password, card and account fields always
    stay blocked (regeln.toml, gatekeeper.py).
    """
    values = config.values if isinstance(config, Config) else (config or {})
    section = values.get("pfoertner")
    return not (isinstance(section, dict) and section.get("zahlwoerter") is False)


def data_folder() -> Path:
    """Log and cost records; never in the program folder."""
    base = (
        os.environ.get("DIRIGENT_DATEN")
        or os.environ.get("LOCALAPPDATA")
        or str(Path.home() / ".local/share")
    )
    path = Path(base) / "Dirigent"
    path.mkdir(parents=True, exist_ok=True)
    return path
