"""Add-ons: extras for Morph, each one a folder in morph/addons/ (contract and list of occasions:
morph/addons/LIESMICH.md).

- read, read_all: a folder as an Addon. What does not follow the contract does not appear and does
  not disturb.
- State: what the user has switched on and off and set, and when something was last seen
  (addons.json in the data folder). The app reads and writes it too.
- Run: a running add-on, a process of its own with a web view of its own (main), without network,
  clicks go through it. It knows nothing of Morph, only the messages of the contract. After an error
  or 4 seconds of silence exactly this process ends; the stage and everything else notice nothing of
  it.
- Addons: the side in the main program. start (on request), occasion (a moment, when it fits right
  now), halt ("Stopp"), check (from the key loop).

If it is off ([addons] an = false), this file is not even loaded, and Claude learns nothing of it.
Text from an add-on or from the screen is never a task: an add-on can only say that it is ready,
alive, done or has an error.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..common.configuration import PACKAGE
from ..common.texts import T, current_language

if TYPE_CHECKING:
    from .workspace import Workspace

ROOT = PACKAGE / "addons"
HOST_PAGE = PACKAGE / "web" / "addon.html"
REPORTS = "ADDON:"  # the console line of the host (web/addon.html) begins with this
ID = re.compile(r"[a-z0-9][a-z0-9-]{0,39}")
# called "reflex" since 0.9.2. Getting a new version deletes nothing: the old folder stays on the
# PC, and the app would list one that can never come
REPLACED = frozenset({"reflex-gelernt"})
MAX_JSON, MAX_PAGE, MAX_SLIDERS = 64_000, 8_000_000, 3
# for this long it may be silent, may need until "bereit", and for this long Windows may need until
# the process is there at all
SILENT_S, READY_S, LOADING_S = 4.0, 8.0, 40.0
# 200 ms after "halt" nothing can be seen any more (main); if the process is still alive this much
# later, it is terminated
GONE_S = 0.6
MAX_MOMENT_S = 20.0  # no moment stays longer, whatever its addon.json says
# "Das kann ich jetzt" may be late but must not be missed: for this long it waits for a good moment,
# and for this long after a "Stopp" none is good
LEARNED_WAITS_S, AFTER_STOP_S = 900.0, 4.0
WAITS_S = 25.0  # for this long a moment waits until it fits; then it is dropped without counting
# for this long after the last key the user is still typing; for this long it first watches whether
# anyone is typing; for this long after the last sound a video is still running
TYPING_S, WATCHES_S, SOUND_S = 2.5, 1.0, 4.0
# how often it looks where the front window is; and how often while it is being dragged, otherwise
# the light would lag behind in jumps
WINDOW_S, WINDOW_DRAGGED_S = 0.15, 0.03
MINUTES, MAX_MINUTES, FADE_OUT_S = 30, 240, 3.0
# these become the figure for a while: the stage lets it step back or rest quietly below, otherwise
# it would show behind them (web/figuren.js, deckt)
COVERS = {"fokus": "unten", "schwarzes-loch": "oben"}
# how much room it needs beside the figure (width, height)
BESIDE = {"reflex": [350, 190], "dateien": [310, 220]}
WARM_S = 150.0  # for this long a moment stands ready at most without anything happening (warm_up)
# how many names the folder view gets; how long it stays at most, even if things are still being
# sorted
VIEW_NAMES, MAX_VIEW_S = 60, 120.0

# The occasions Morph knows: what they are called in addon.json, and what the app calls them. A new
# folder with one of them runs without a line of code
OCCASIONS = {
    "auf Zuruf": ("zuruf", ("Auf Ihren Zuruf", "When you ask for it")),
    "Ordner gelesen": ("ordner", ("Wenn er einen Ordner liest", "When it reads a folder")),
    "Auftrag gescheitert, später geschafft": (
        "naht",
        (
            "Wenn er an etwas Grossem scheitert, und wenn es später klappt",
            "When it fails at something big, and when it works out later",
        ),
    ),
    "Lösung gefunden": (
        "loesung",
        ("Wenn erst der dritte Weg zum Ziel führt", "When only the third way works"),
    ),
    "Reflex": (
        "reflex",
        (
            "Wenn ein Reflex sitzt, läuft, nicht mehr klappt oder repariert ist",
            "When a reflex is learned, runs, no longer works or is repaired",
        ),
    ),
    "Dateien ohne Fenster": (
        "dateien",
        (
            "Wenn er im Hintergrund Dateien ansieht oder ordnet",
            "When it looks at or sorts files in the background",
        ),
    ),
    "langer Auftrag fertig": (
        "lang",
        (
            "Wenn er lange allein gearbeitet hat und fertig ist",
            "When it has finished a long task on its own",
        ),
    ),
    "neue Fassung": (
        "fassung",
        (
            "Wenn er zum ersten Mal in einer neuen Fassung startet",
            "When it starts in a new version for the first time",
        ),
    ),
}
# The same occasions in other words that are used in addon.json files
ALIASES = {
    "beim ersten Lesen eines Ordners": "Ordner gelesen",
    "ein langer Auftrag scheitert wirklich, oder derselbe gelingt später ganz": (
        "Auftrag gescheitert, später geschafft"
    ),
    "mehrere Wege scheitern, und einer führt doch zum Ziel": "Lösung gefunden",
    "ein Reflex sitzt, läuft, klappt nicht mehr oder ist repariert": "Reflex",
    "ein Reflex wächst, sitzt, läuft, klappt nicht mehr oder ist repariert": "Reflex",
    "wenn er im Hintergrund Dateien sucht, ordnet oder verschiebt": "Dateien ohne Fenster",
}
# only while it is happening: afterwards it would make no sense any more. All others wait until
# Morph rests
AT_ONCE = frozenset({"ordner", "reflex"})
# belongs to what Morph has just done: the sound of the song the reflex has just started does not
# hold it up. Full screen and a game do
IN_THE_MIDDLE = frozenset({"reflex"})
# gets names of files or folders: what it says on an error does not go into the log
CONFIDENTIAL = frozenset({"dateien", "ordner"})
# Aurora is round and smaller than Morph (web/aurora.js, outline): four curves around the middle of
# its box, 128 units are one side
_R, _K = 30.5, 30.5 * 0.5523
# the golden seam and the lines of the others follow this (lage.figur.umriss)
AURORA_OUTLINE = [
    *(0, -_R),  # the start, then the four curves
    *(_K, -_R, _R, -_K, _R, 0),
    *(_R, _K, _K, _R, 0, _R),
    *(-_K, _R, -_R, _K, -_R, 0),
    *(-_R, -_K, -_K, -_R, 0, -_R),
]
# what an add-on may ask for under "braucht"; from here on fields from the data of the contract
KNOWN_NEEDS = frozenset(
    {
        "fenster",
        "ende",
        "figur",
        "schirme",
        "arbeitsplatz",
        "was",
        "kennung",
        "wege",
        "fortschritt",
        "name",
        "vorher_s",
        "nachher_s",
        "versuche",
        "naht",
        "ordner",
        "eintraege",
        "gesamt",
        "punkt",
        "stand",
        "von",
        "warum",
        "warte_s",
    }
)
_DAY = 86400.0
HOW_OFTEN = {
    "jedes mal": 0.0,
    "einmal am tag": _DAY,
    "einmal in der woche": 7 * _DAY,
    "einmal im monat": 30 * _DAY,
    "einmal im jahr": 365 * _DAY,
}
PER_THING = re.compile(r"einmal (?:je|pro) |nur beim ersten mal|einmal ausser")
# a slider with this id sets how often it comes at most; its values are named as above
OFTEN_SLIDERS = ("wie-oft", "oft")

# What the process of an add-on gets of the environment: what Windows, Python and Qt need to start.
# Whatever is not in this list stays with the main program. A list of names that are not allowed
# would only know the secrets that somebody has thought of
PASSED_ON = frozenset(
    """
    SYSTEMROOT SYSTEMDRIVE WINDIR COMSPEC OS PATH PATHEXT TEMP TMP TMPDIR SESSIONNAME
    USERPROFILE HOMEDRIVE HOMEPATH HOME APPDATA LOCALAPPDATA PROGRAMDATA
    PROGRAMFILES PROGRAMFILES(X86) PROGRAMW6432
    COMMONPROGRAMFILES COMMONPROGRAMFILES(X86) COMMONPROGRAMW6432
    NUMBER_OF_PROCESSORS PROCESSOR_ARCHITECTURE PROCESSOR_ARCHITEW6432 PROCESSOR_IDENTIFIER
    PROCESSOR_LEVEL PROCESSOR_REVISION
    LANG LANGUAGE LC_ALL LC_CTYPE DISPLAY WAYLAND_DISPLAY XAUTHORITY XDG_RUNTIME_DIR
    XDG_SESSION_TYPE LD_LIBRARY_PATH
    VIRTUAL_ENV PYTHONHOME PYTHONPATH PYTHONUTF8 PYTHONIOENCODING PYTHONDONTWRITEBYTECODE
    QT_QPA_PLATFORM QT_SCALE_FACTOR QT_SCREEN_SCALE_FACTORS QT_SCALE_FACTOR_ROUNDING_POLICY
    QT_AUTO_SCREEN_SCALE_FACTOR QT_ENABLE_HIGHDPI_SCALING QT_OPENGL QT_ANGLE_PLATFORM
    QSG_RHI_BACKEND
    """.split()
)


def child_environment() -> dict[str, str]:
    """The environment for the process of an add-on (PASSED_ON)."""
    return {name: value for name, value in os.environ.items() if name.upper() in PASSED_ON}


class AddonError(ValueError):
    """Why a folder is no add-on, for the log."""


@dataclass(frozen=True)
class Slider:
    id: str
    name: dict
    values: tuple[dict, ...]
    default: int


@dataclass(frozen=True)
class Addon:
    id: str
    folder: Path
    name: dict
    sentence: dict
    kind: str  # funktion or moment
    occasion: str
    at_most: str
    duration_s: float
    needs: frozenset = frozenset()
    sliders: tuple[Slider, ...] = ()
    purpose: str = ""  # for Claude: when the user means it; without it the sentence counts
    # anlass and hoechstens in German and English if they are given like that
    words: dict = field(default_factory=dict)
    for_figure: str = ""  # made for this figure only (configuration.SKINS); "": for every one
    instead_of: str = ""  # then this other one steps back

    @property
    def reason(self) -> str:
        """What it waits for, as a short word ("zuruf", "ordner" ...); "" means: this occasion does
        not exist (yet).
        """
        wanted = _normalized(self.occasion)
        wanted = next(
            (_normalized(short) for long, short in ALIASES.items() if _normalized(long) == wanted),
            wanted,
        )
        return (
            next(
                (short for text, (short, _) in OCCASIONS.items() if _normalized(text) == wanted), ""
            )
            if self.needs <= KNOWN_NEEDS
            else ""
        )

    def step_of(self, slider: str, values: dict) -> int | None:
        """Where this slider stands. None: it does not have this one."""
        return values.get(slider) if any(one.id == slider for one in self.sliders) else None

    def title(self, language: str | None = None) -> str:
        wanted = language or current_language()
        return str(self.name[wanted if wanted in self.name else "de"])


def _normalized(text: str) -> str:
    return " ".join(str(text).lower().replace("ß", "ss").split()).strip(" .")


def _both_languages(raw: dict, field: str, at_most: int) -> dict:
    """A text in German and English; without English the German one counts."""
    texts = raw.get(field)
    texts = {"de": texts} if isinstance(texts, str) else texts
    if (
        not isinstance(texts, dict)
        or not isinstance(texts.get("de"), str)
        or not texts["de"].strip()
    ):
        raise AddonError(f"{field} fehlt")
    found = {
        "de": texts["de"],
        "en": texts["en"]
        if isinstance(texts.get("en"), str) and texts["en"].strip()
        else texts["de"],
    }
    if any(
        len(text) > at_most or not all(character.isprintable() for character in text)
        for text in found.values()
    ):
        raise AddonError(f"{field} ist zu lang oder enthält Steuerzeichen")
    return found


def read(folder: Path) -> Addon:
    """A folder according to the contract. AddonError if something is wrong."""
    file = folder / "addon.json"
    try:
        if file.stat().st_size > MAX_JSON:
            raise AddonError("addon.json ist zu gross")
        raw = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError) as error:
        raise (
            error
            if isinstance(error, AddonError)
            else AddonError(f"addon.json: {type(error).__name__}")
        ) from error
    if not isinstance(raw, dict) or raw.get("vertrag") != 1:
        raise AddonError("nicht nach Vertrag 1")
    if (
        not isinstance(identifier := raw.get("id"), str)
        or not ID.fullmatch(identifier)
        or identifier != folder.name
    ):
        raise AddonError("id passt nicht zum Ordner")
    if raw.get("art") not in ("funktion", "moment"):
        raise AddonError("art ist weder funktion noch moment")
    duration = raw.get("dauer_s", 0)
    if (
        not isinstance(duration, (int, float))
        or isinstance(duration, bool)
        or not 0 <= duration <= 3600
    ):
        raise AddonError("dauer_s")
    needs = raw.get("braucht", [])
    if not isinstance(needs, list) or not all(isinstance(need, str) for need in needs):
        raise AddonError("braucht")
    raw_sliders = raw.get("regler", [])
    if not isinstance(raw_sliders, list) or len(raw_sliders) > MAX_SLIDERS:
        raise AddonError(f"mehr als {MAX_SLIDERS} Regler")
    sliders: list[Slider] = []
    for slider_raw in raw_sliders:
        if (
            not isinstance(slider_raw, dict)
            or not isinstance(slider_raw.get("id"), str)
            or not ID.fullmatch(slider_raw["id"])
            or slider_raw["id"] in [known.id for known in sliders]
        ):
            raise AddonError("Regler ohne eigene id")
        values = slider_raw.get("werte")
        if not isinstance(values, list) or not 2 <= len(values) <= 6:
            raise AddonError(f"Regler {slider_raw['id']}: werte")
        default = slider_raw.get("standard", 0)
        if (
            not isinstance(default, int)
            or isinstance(default, bool)
            or not 0 <= default < len(values)
        ):
            raise AddonError(f"Regler {slider_raw['id']}: standard")
        sliders.append(
            Slider(
                slider_raw["id"],
                _both_languages(slider_raw, "name", 40),
                tuple(_both_languages({"w": texts}, "w", 40) for texts in values),
                default,
            )
        )
    page_file = folder / "index.html"
    try:
        if (
            page_file.is_symlink()
            or not page_file.is_file()
            or not 0 < page_file.stat().st_size <= MAX_PAGE
        ):
            raise AddonError("index.html fehlt oder ist zu gross")
    except OSError as error:
        raise AddonError("index.html") from error
    from ..common.configuration import SKINS

    for_figure, instead_of = raw.get("fuer", ""), raw.get("statt", "")
    if (
        for_figure not in ("", *SKINS)
        or not isinstance(instead_of, str)
        or instead_of
        and not (for_figure and ID.fullmatch(instead_of))
    ):
        raise AddonError("fuer oder statt")
    translated = {
        field: _both_languages(raw, field, 120)
        for field in ("anlass", "hoechstens")
        if isinstance(raw.get(field), dict)
    }
    raw |= {field: texts["de"] for field, texts in translated.items()}

    def text_of(field: str, at_most: int) -> str:
        return raw[field][:at_most] if isinstance(raw.get(field), str) else ""

    return Addon(
        identifier,
        folder,
        _both_languages(raw, "name", 40),
        _both_languages(raw, "satz", 200),
        raw["art"],
        text_of("anlass", 120),
        text_of("hoechstens", 120) or "jedes Mal",
        float(duration),
        frozenset(needs),
        tuple(sliders),
        " ".join(text_of("wofuer", 400).split()),
        translated,
        for_figure,
        instead_of,
    )


def bring_own_along(former: Path, root: Path, data_folder: Path) -> list[str]:
    """Add-ons the user put into the folder the program had until 0.9.2 come along, once.

    What Morph brings itself is in the new folder already. Copied, not moved: the old folder stays
    as it is.
    """
    marker = data_folder / "addons_umzug.json"
    if marker.exists() or not former.is_dir():
        return []
    own = [
        folder.name
        for folder in sorted(former.iterdir())
        if (folder / "addon.json").is_file()
        and ID.fullmatch(folder.name)
        and folder.name not in REPLACED
        and not (root / folder.name).exists()
    ]
    for name in own:
        shutil.copytree(former / name, root / name)
    marker.write_text(json.dumps(own), encoding="utf-8")
    return own


def read_all(root: Path = ROOT) -> tuple[list[Addon], dict[str, str]]:
    """(the add-ons, the other folders with the reason). Functions first, by name among
    themselves.
    """
    good, bad = [], {}
    try:
        folders = sorted(
            folder
            for folder in root.iterdir()
            if folder.is_dir()
            and not folder.name.startswith((".", "_"))
            and folder.name not in REPLACED
        )
    except OSError:
        return [], {}
    for folder in folders:
        try:
            good.append(read(folder))
        except AddonError as error:
            bad[folder.name] = str(error)
        except Exception as error:  # noqa: BLE001  a broken folder never disturbs the others
            bad[folder.name] = type(error).__name__
    return sorted(good, key=lambda addon: (addon.kind != "funktion", addon.name["de"].lower())), bad


def suitable(addons: list[Addon], figure: str) -> list[Addon]:
    """Which ones there are with this figure: not what is made for another one, and not what steps
    back for it.
    """
    stepped_back = {
        addon.instead_of for addon in addons if addon.for_figure == figure and addon.instead_of
    }
    return [
        addon
        for addon in addons
        if addon.for_figure in ("", figure) and addon.id not in stepped_back
    ]


def number_in(text: str) -> float | None:
    """ "30 min" is 30."""
    return (
        float(match[0].replace(",", "."))
        if (match := re.search(r"\d+(?:[.,]\d+)?", str(text)))
        else None
    )


# -- what the user has set ------------------------------------------------------------------------
class State:
    """addons.json: {"addons": {id: {"an", "werte", "kaputt", "zuletzt", "gesehen"}}, "risse":
    [...], "fassung": "0.9.2"}. No contents are kept there: what a moment was about only as a
    fingerprint.
    """

    MAX_SEEN = 400

    def __init__(self, path: Path) -> None:
        self.path, self._lock = path, threading.RLock()

    def _raw(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return raw if isinstance(raw, dict) else {}

    def entry(self, identifier: str) -> dict:
        addons = self._raw().get("addons")
        entry = addons.get(identifier) if isinstance(addons, dict) else None
        return entry if isinstance(entry, dict) else {}

    def change(self, identifier: str = "", **new: Any) -> bool:
        """empty identifier: something that belongs to no add-on"""
        with self._lock:
            raw = self._raw()
            if identifier:
                raw["addons"] = raw["addons"] if isinstance(raw.get("addons"), dict) else {}
                target = raw["addons"][identifier] = (
                    raw["addons"][identifier]
                    if isinstance(raw["addons"].get(identifier), dict)
                    else {}
                )
            else:
                target = raw
            target.update(new)
            temporary = self.path.with_name(self.path.name + ".neu")
            try:
                temporary.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
                os.replace(temporary, self.path)
            except OSError:
                return False
            return True

    def is_on(self, addon: Addon) -> bool:
        """Without a choice every one is on: off, but never seen by anyone, is as good as not there.

        If it takes the place of another one, what the user wanted there counts as long as there is
        no choice of its own.
        """
        choice, before = (
            self.entry(addon.id).get("an"),
            self.entry(addon.instead_of) if addon.instead_of else {},
        )
        return (
            before.get("an") if choice is None and not before.get("kaputt") else choice
        ) is not False

    def broken(self, addon: Addon) -> str:
        return str(self.entry(addon.id).get("kaputt") or "")

    def values(self, addon: Addon) -> dict[str, int]:
        saved = self.entry(addon.id).get("werte")
        saved = saved if isinstance(saved, dict) else {}
        return {
            slider.id: saved[slider.id]
            if isinstance(saved.get(slider.id), int)
            and not isinstance(saved.get(slider.id), bool)
            and 0 <= saved[slider.id] < len(slider.values)
            else slider.default
            for slider in addon.sliders
        }

    def set_step(self, addon: Addon, slider: str, value: int) -> None:
        self.change(addon.id, werte={**self.values(addon), slider: value})

    def switch(self, addon: Addon, is_on: bool) -> None:
        self.change(addon.id, an=is_on, kaputt="")

    def how_often(self, addon: Addon) -> str:
        slider = next((slider for slider in addon.sliders if slider.id in OFTEN_SLIDERS), None)
        return _normalized(
            slider.values[self.values(addon)[slider.id]]["de"]
            if slider is not None
            else addon.at_most
        )

    def often_enough(self, addon: Addon, thing: str, now: float) -> bool:
        """Has it been seen as often as it may come at most?

        thing: what it is about (the folder, the reflex).
        """
        often, entry = self.how_often(addon), self.entry(addon.id)
        if PER_THING.search(often):
            return _fingerprint(thing) in (entry.get("gesehen") or [])
        last_time = entry.get("zuletzt")
        # what is not understood rather comes less often
        distance = 0.0 if often.startswith("jedes mal") else HOW_OFTEN.get(often, _DAY)
        return isinstance(last_time, (int, float)) and 0 <= now - last_time < distance

    def shown(self, addon: Addon, thing: str, now: float) -> None:
        seen = [
            fingerprint
            for fingerprint in self.entry(addon.id).get("gesehen") or []
            if isinstance(fingerprint, str) and fingerprint != _fingerprint(thing)
        ]
        self.change(addon.id, zuletzt=now, gesehen=[*seen, _fingerprint(thing)][-self.MAX_SEEN :])


def practised(data: dict) -> bool:
    """Is there at least one attempt behind this reflex that counted something?

    Whoever only reads along has practised nothing.
    """
    return any(
        isinstance(attempt, (int, float)) and not isinstance(attempt, bool) and attempt > 0
        for attempt in data.get("versuche") or ()
    )


def measured(data: dict) -> bool:
    """Did all its actions run as well?

    If practising stops at one that needs a yes every time, the reflex can be used, but what comes
    after it never ran. Without stand and von the reflexes count for themselves.
    """
    done, total = data.get("stand"), data.get("von")
    return practised(data) and (done is None or total is None or done >= total)


def _fingerprint(thing: str) -> str:
    return hashlib.sha256(str(thing).lower().encode("utf-8", "replace")).hexdigest()[:12]


def for_page(state: State, root: Path = ROOT, figure: str = "morph") -> list[dict]:
    """The section in the settings (web/app/addons.js, connected in addons_an.js).

    Both languages go along, the page chooses. figure: which figure Morph is.
    """
    found = []
    for addon in suitable(read_all(root)[0], figure):
        values, reason = state.values(addon), addon.reason
        found.append(
            {
                "id": addon.id,
                "name": addon.name,
                "satz": addon.sentence,
                "art": addon.kind,
                "an": bool(reason) and state.is_on(addon),
                "kaputt": bool(state.broken(addon)),
                "geht": bool(reason),
                "anlass": addon.words.get("anlass")
                or dict(
                    zip(
                        ("de", "en"),
                        next((text for key, text in OCCASIONS.values() if key == reason), ("", "")),
                        strict=False,
                    )
                ),
                # if it is there as a slider, this would only contradict it
                "hoechstens": ""
                if any(slider.id in OFTEN_SLIDERS for slider in addon.sliders)
                else addon.words.get("hoechstens") or addon.at_most,
                "bild": f"../../addons/{addon.id}/vorschau.png"
                if (addon.folder / "vorschau.png").is_file()
                else "",
                "regler": [
                    {
                        "id": slider.id,
                        "name": slider.name,
                        "werte": list(slider.values),
                        "wert": values[slider.id],
                        "standard": slider.default,
                    }
                    for slider in addon.sliders
                ],
            }
        )
    return found


# -- a running add-on -----------------------------------------------------------------------------
class Run:
    """A process with exactly one add-on.

    Everything that could wait (starting, writing, ending) happens in threads of its own: check
    comes from the loop with the emergency stop. state: startet, laeuft, fertig, kaputt, zu.
    """

    def __init__(
        self,
        addon: Addon,
        first: list[dict],
        command: list[str] | None = None,
        is_demo: bool = False,
        clock: Callable[[], float] = time.monotonic,
        on_pid: Callable[[int], object] = lambda pid: None,
    ) -> None:
        self.addon, self.is_demo, self.clock, self.on_pid = addon, is_demo, clock, on_pid
        self.state, self.reason = "startet", ""
        self.pids: set[int] = set()
        self.process: subprocess.Popen | None = None
        self.since, self.minutes = clock(), 0.0
        self.ready_at: float | None = None
        self.ends_at: float | None = None  # then the time is up (focus: thirty minutes)
        self.gone_by: float | None = None  # the time is up, by then it is gone at the latest
        self.screens: list[list[int]] = []  # left, top, width, height (Addons._build)
        # only stands ready and shows nothing yet (Addons.warm_up)
        self.warm_until: float | None = None
        # the app knows that it can be seen; it has been asked to come to an end; it stands in the
        # place of the figure
        self.is_reported = self.is_fading = self.covers = False
        # a moment that lies below the stage now after all: there is a card up
        self.underneath = False
        # what happens instead if it breaks before anyone has seen it
        self.fallback: Callable[[], object] | None = None
        # what it was made from: if something interrupts it right at the beginning, it comes once
        # more afterwards
        self.came_from: _Waiting | None = None
        self._command = command or [sys.executable, "-m", "morph.addon_host.addons"]
        self._post: queue.Queue = queue.Queue(maxsize=400)
        self._early: list[dict] = []  # what came before it was ready
        # for this long it has been silent; _has_host: the host is there, only the add-on is still
        # missing
        self._silent, self._last_check, self._has_host = 0.0, clock(), False
        self._halted_at: float | None = None
        self._lock = threading.Lock()
        self._post.put_nowait(
            {
                "art": "start",
                "html": str(addon.folder / "index.html"),
                "ueber": addon.kind == "moment",
                "probe": is_demo,
            }
        )
        for message in first:
            self._post.put_nowait(message)
        threading.Thread(target=self._start, daemon=True, name=f"addon-{addon.id}").start()

    @property
    def is_running(self) -> bool:
        return self.state in ("startet", "laeuft")

    def _start(self) -> None:
        try:
            with self._lock:
                if not self.is_running:  # "Stopp" before it even started
                    return
                process: Any = subprocess.Popen(
                    self._command,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=child_environment(),
                    creationflags=0x08000000 if sys.platform == "win32" else 0,
                )
                self.process = process
        except OSError as error:
            self._break(f"startet nicht: {error}", "zu")
            return
        self.pids.add(process.pid)
        self.on_pid(process.pid)
        threading.Thread(target=self._write, args=(process,), daemon=True).start()
        for line in process.stdout:
            # a broken line does not stop the reading
            with contextlib.suppress(Exception):
                self._take(line)
        if self.is_running:
            self._break(f"Prozess endete, Code {process.poll()}")
        for pipe in (process.stdin, process.stdout):
            with contextlib.suppress(OSError, ValueError):
                pipe.close()

    def _write(self, process: Any) -> None:
        while (message := self._post.get()) is not None:
            try:
                process.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
                process.stdin.flush()
            except (OSError, ValueError):
                return

    def send(self, kind: str, **fields: Any) -> None:
        message = {"art": kind, **fields}
        with self._lock:
            # otherwise "los" would come before it is listening
            if self.ready_at is None and kind != "halt":
                self._early = [
                    early for early in self._early if early["art"] != kind or kind == "neu"
                ] + [message]
                return
        # if it no longer reads, that will show as silence right away
        with contextlib.suppress(queue.Full):
            self._post.put_nowait(message)

    def _take(self, line: str) -> None:
        """A line from the process.

        An add-on cannot say more than these words, and only "fehler" brings a text along: for the
        log, shortened.
        """
        try:
            raw = json.loads(line)
        except ValueError:
            return
        kind = raw.get("art") if isinstance(raw, dict) else None
        # on Windows process.pid is only a launcher (Stage.pid). Only as the very first: after that
        # the add-on is talking
        if (
            kind == "pid"
            and isinstance(raw.get("pid"), int)
            and not self._has_host
            and len(self.pids) < 2
        ):
            self.pids.add(raw["pid"])
            self.on_pid(raw["pid"])
            return
        if kind not in ("wirt", "bereit", "lebt", "fertig", "fehler"):
            return
        self._silent, self._has_host = 0.0, True
        if kind == "bereit" and self.ready_at is None:
            with self._lock:
                self.ready_at, early, self._early = self.clock(), self._early, []
            if self.state == "startet":
                self.state = "laeuft"
            for message in sorted(
                early,
                key=lambda message: (
                    ("lage", "regler", "los", "probe", "neu").index(message["art"])
                    if message["art"] in ("lage", "regler", "los", "probe", "neu")
                    else 9
                ),
            ):
                self.send(message.pop("art"), **message)
        elif kind == "fertig" and self.is_running:
            self.state = "fertig"
        elif kind == "fehler" and self.is_running:
            self._break(
                "Fehler, der Text könnte Dateinamen enthalten"
                if self.addon.reason in CONFIDENTIAL
                else "Fehler: "
                + "".join(
                    character for character in str(raw.get("text") or "") if character.isprintable()
                )[:160]
            )

    def _break(self, reason: str, state: str = "kaputt") -> None:
        if self.is_running:
            self.state, self.reason = state, reason

    def check(self) -> None:
        """Is it still alive?

        Only what this loop itself lives through is counted: if the PC slept, the add-on was not
        silent.
        """
        now = self.clock()
        self._silent, self._last_check = (
            self._silent + min(max(now - self._last_check, 0.0), 0.5),
            now,
        )
        if not self.is_running:
            return
        if self.ready_at is None and not self._has_host:
            if self._silent > LOADING_S:
                # an overloaded PC, not the add-on: it stays switched on
                self._break("Der Prozess steht nicht", "zu")
        elif self._silent > (SILENT_S if self.ready_at is not None else READY_S):
            self._break("keine Antwort")

    def halt(self) -> None:
        """ "Stopp": within 200 ms nothing can be seen any more, right afterwards the process is
        gone, even if it no longer answers. Never waits.
        """
        with self._lock:
            if self._halted_at is not None:
                return
            self._halted_at = self.clock()
            if self.is_running:
                self.state = "zu"
        self.send("halt")
        threading.Thread(target=self._wait_gone, daemon=True).start()

    def _wait_gone(self) -> None:
        process = self.process
        if process is None:
            return
        try:
            process.wait(GONE_S)
        except subprocess.TimeoutExpired:
            terminate(process, self.pids)
        finally:
            self._post.put(None)


def terminate(process: Any, pids: Iterable[int] = ()) -> None:
    """Hard, for a process that no longer listens.

    First the real one, as long as its launcher is still waiting and the number certainly belongs to
    it (like Stage.renew).
    """
    for pid in pids:
        if pid != process.pid and process.poll() is None:
            with contextlib.suppress(OSError):
                os.kill(pid, 9 if sys.platform != "win32" else 15)
    with contextlib.suppress(OSError):
        process.kill()


# -- in the main program --------------------------------------------------------------------------
@dataclass
class _Waiting:
    addon: Addon
    data: dict
    thing: str
    until: float
    news: dict = field(default_factory=dict)
    # happens instead if it does not come to it
    fallback: Callable[[], object] | None = (
        None  # () -> None: happens instead if it does not come to it
    )
    is_reported: bool = False  # why it is waiting is in the log already

    @property
    def stays(self) -> bool:
        """This moment belongs to the user: it comes as soon as it fits."""
        return self.addon.reason == "reflex" and self.data.get("was") in ("gelernt", "repariert")


class Addons:
    """One for each main program.

    morph: Dirigent. It is called from several threads, kept in order by a lock; what takes long
    never happens inside it.
    """

    def __init__(
        self,
        morph: Any,
        path: Path,
        root: Path = ROOT,
        command: list[str] | None = None,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ) -> None:
        self.morph, self.root, self.clock, self.wall_clock, self._command = (
            morph,
            root,
            clock,
            wall_clock,
            command,
        )
        self.state = State(path)
        self.runs: dict[str, Run] = {}
        self._waiting: list[_Waiting] = []
        self._lock = threading.RLock()
        self._list: list[Addon] = []
        self._listed_at = -1e9
        # middle and radius in real pixels, as long as something is running (stage "wo")
        self._figure: tuple[float, float, float] | None = None
        self._keys, self._typed_at, self._window_at = None, -1e9, -1e9
        self._window: dict | None = None
        self._looked_at = -1e9  # when it last checked whether it fits for a waiting moment
        # since when it has been listening whether something sounds on the PC
        self._listening_since: float | None = None
        # what "Stopp" ended last, how many minutes were left, when: so that "mach weiter" works
        self.halted = ("", 0.0, -1e9)
        self.attempts: list[tuple[str, bool]] = []  # the ways of this task (note_way)
        self.warm: Run | None = None  # stands ready and shows nothing yet (warm_up)
        # how often it has been previewed: the reflexes show the next of their four moments every
        # time
        self._demos: dict[str, int] = {}
        self.view = FolderView(self)  # for files.py
        for name, reason in read_all(root)[1].items():
            morph.log.write("addon_ordner", ordner=name[:40], grund=reason)

    # -- which ones there are ---------------------------------------------------------------------
    def available(self) -> list[Addon]:
        """Fresh from the disk, at most every two seconds: a new folder is there right away.

        Only what fits the figure.
        """
        from ..common.configuration import skin

        if self.clock() - self._listed_at > 2.0:
            self._list, self._listed_at = read_all(self.root)[0], self.clock()
        return suitable(self._list, skin(self.morph.config)["wer"])

    def find(self, name: str) -> Addon | None:
        wanted = _normalized(name)
        return next(
            (
                addon
                for addon in self.available()
                if wanted
                in (addon.id, _normalized(addon.name["de"]), _normalized(addon.name["en"]))
            ),
            None,
        )

    def is_on(self, addon: Addon) -> bool:
        return bool(addon.reason) and self.state.is_on(addon)

    # -- showing ----------------------------------------------------------------------------------
    def _show(
        self,
        addon: Addon,
        data: dict,
        is_demo: bool = False,
        minutes: float = 0.0,
        only_screen: list | None = None,
    ) -> Run:
        """only_screen: exactly this screen (left, top, width, height), otherwise the one with the
        figure.
        """
        with self._lock:
            old = self.runs.get(addon.id)
            if (
                minutes
                and not is_demo
                and old is not None
                and old.is_running
                and not old.is_demo
                and old.gone_by is None
                and old.screens == self._screens_for(addon, is_demo, data)
            ):
                # "Mach noch eine halbe Stunde": the same darkness, a new clock. Otherwise it would
                # get bright for a second in between
                old.minutes, old.ends_at = minutes, self.clock() + minutes * 60
                old.send("neu", daten=data)
                self.morph.log.write("addon", id=addon.id, probe=False, weiter=True)
                return old
            if (old := self.runs.pop(addon.id, None)) is not None:
                old.halt()
            screens, warm, self.warm = (
                [list(only_screen)] if only_screen else self._screens_for(addon, is_demo, data),
                self.warm,
                None,
            )
            if (
                warm is not None
                and not is_demo
                and warm.addon == addon
                and warm.is_running
                and warm.screens == screens
            ):
                run, warm.warm_until = warm, None
                if run.ready_at is not None:  # it counts from when it can be seen
                    run.ready_at = self.clock()
            else:
                if warm is not None:
                    warm.halt()
                run = self._build(addon, screens, is_demo)
            run.minutes = minutes
            if minutes:
                run.ends_at = self.clock() + minutes * 60
            self.runs[addon.id] = run
        # From now on the stage says where the figure is. With a moment its sentence moves away from
        # it a little, and if there is a card beside it, it goes to the other side. If a clock is
        # running, the figure makes itself small after a few seconds; whatever takes its place
        # anyway (COVERS) does not need that
        self.morph.stage.send(
            {
                "art": "wo",
                "an": True,
                "platz": addon.kind == "moment",
                **(
                    {"neben": BESIDE[addon.reason]}
                    if addon.reason in BESIDE and not addon.for_figure
                    else {}
                ),
                **({"klein": True} if minutes and addon.id not in COVERS else {}),
            }
        )
        run.send("lage", **self._situation())
        run.send("regler", werte=self.state.values(addon))
        run.send("probe") if is_demo else run.send("los", daten=data)
        self.morph.log.write("addon", id=addon.id, probe=is_demo)
        return run

    def _build(self, addon: Addon, screens: list, is_demo: bool = False) -> Run:
        run = Run(
            addon,
            [
                {
                    "art": "schirme",
                    "liste": screens,
                    "buehne": sorted(getattr(self.morph.stage, "pid", ())),
                }
            ],
            self._command,
            is_demo,
            self.clock,
            self._own,
        )
        run.screens = screens
        return run

    def warm_up(self, reason: str) -> None:
        """A moment will probably come soon (a reflex is being practised): then the process is there
        already, otherwise it would come a second or two late. Nothing can be seen. If none
        comes, it goes away by itself after WARM_S. Never waits and never raises.
        """
        try:
            with self._lock:
                if (
                    (warm := self.warm) is not None
                    and warm.is_running
                    and warm.addon.reason == reason
                ):
                    warm.warm_until = self.clock() + WARM_S
                elif (
                    warm is None
                    and (addon := self._for_occasion(reason)) is not None
                    and addon.id not in self.runs
                ):
                    self.warm = self._build(addon, self._screens_for(addon, False, {}))
                    self.warm.warm_until = self.clock() + WARM_S
                    if not self.runs:  # so that it knows where the figure is with its first image
                        self.morph.stage.send({"art": "wo", "an": True, "platz": False})
        except Exception as error:  # noqa: BLE001
            self.morph.log.write("fehler_addon", wo="waerme", grund=repr(error)[:200])

    def cool_down(self) -> None:
        """Nothing after all: away with it."""
        with self._lock:
            if (warm := self.warm) is not None:
                self.warm = None
                warm.halt()
                if not self.runs:
                    self.morph.stage.send({"art": "wo", "an": False, "platz": False})

    def _for_occasion(self, reason: str) -> Addon | None:
        """One that is switched on for this occasion."""
        return next(
            (addon for addon in self.available() if addon.reason == reason and self.is_on(addon)),
            None,
        )

    @staticmethod
    def _own(pid: int) -> None:
        """Its window is none that Claude sees or arranges."""
        from ..desktop import uia

        uia.OWN_PIDS.add(pid)

    @property
    def pids(self) -> set[int]:
        return {
            pid
            for run in (*self.runs.values(), self.warm)
            if run is not None
            for pid in tuple(run.pids)
        }

    def _screens_for(self, addon: Addon, is_demo: bool, data: dict) -> list[list[int]]:
        """On which screens it lies, in real pixels (left, top, width, height): where the figure is.

        With "schirme" under "braucht" on all of them, the one with the window first.
        """
        here = getattr(self.morph.stage, "screen", None) or {}
        here = (
            [int(here[key]) for key in ("links", "oben", "breite", "hoehe")]
            if all(
                isinstance(here.get(key), (int, float))
                for key in ("links", "oben", "breite", "hoehe")
            )
            else None
        )
        if "schirme" not in addon.needs or is_demo:
            return [here or self._all_screens()[0]]
        screens, window = self._all_screens(), data.get("fenster")
        middle = (
            (window["x"] + window["w"] / 2, window["y"] + window["h"] / 2)
            if window
            else (here[0] + 1, here[1] + 1)
            if here
            else None
        )
        return sorted(
            screens,
            key=lambda screen: (
                not (
                    middle
                    and screen[0] <= middle[0] < screen[0] + screen[2]
                    and screen[1] <= middle[1] < screen[1] + screen[3]
                )
            ),
        )

    def _all_screens(self) -> list[list[int]]:
        try:
            return [
                [left, top, right - left, bottom - top]
                for left, top, right, bottom in (
                    monitor["bereich"] for monitor in self.morph.hands.monitors()
                )
            ] or [[0, 0, 1920, 1080]]
        except Exception:  # noqa: BLE001
            return [[0, 0, 1920, 1080]]

    def _situation(self) -> dict:
        from ..common.configuration import appearance, skin

        (x, y, r), skin_now = self._figure or (0.0, 0.0, 0.0), skin(self.morph.config)
        return {
            "figur": {
                "x": x,
                "y": y,
                "r": r,
                **(
                    {
                        "umriss": AURORA_OUTLINE,
                        **({"look": skin_now["look"]} if skin_now["look"] != "auto" else {}),
                    }
                    if skin_now["wer"] == "aurora"
                    else {}
                ),
            },
            "sprache": current_language(),
            "hell": appearance(self.morph.config) == "hell",
            "ton": self._may_sound(),
        }

    def _may_sound(self) -> bool:
        """May it make a sound?

        Not if the voice is off, not in video mode without sound, and not while the user is talking.
        """
        voice = getattr(self.morph, "voice", None)
        return bool(getattr(voice, "shows_along", False)) and not self.morph.user_is_talking()

    def figure_at(self, x: float, y: float, r: float) -> None:
        """From the stage, as long as something is running: this is the middle of the figure, in
        real pixels, and r is half a side of its box (VERTRAG_Addons.md).
        """
        if self._figure != (x, y, r):
            self._figure = (x, y, r)
            for run in list(self.runs.values()):
                run.send("lage", **self._situation())

    # -- on request -------------------------------------------------------------------------------
    def start(self, addon: Addon, minutes: float | None = None, data: dict | None = None) -> str:
        """One sentence for Claude: what is running now."""
        data, wanted_minutes = dict(data or {}), 0.0
        if "fenster" in addon.needs:
            data["fenster"] = self._front_window()
            self._window, self._window_at = data["fenster"], self.clock()
        if "ende" in addon.needs:
            slider = next((one for one in addon.sliders if one.id == "dauer"), None)
            default = (
                number_in(slider.values[self.state.values(addon)["dauer"]]["de"])
                if slider is not None
                else None
            )
            wanted_minutes = min(
                max(float(minutes if minutes else default or MINUTES), 0.5), MAX_MINUTES
            )
            data |= {"ende_s": round(wanted_minutes * 60), "ganz_s": round(wanted_minutes * 60)}
        self._show(addon, data, minutes=wanted_minutes)
        return f"OK, {addon.name['de']} läuft" + (
            f" {wanted_minutes:g} Minuten lang; das Programm sagt selbst, wenn es um ist."
            if wanted_minutes
            else "."
        )

    def preview(self, addon: Addon, only_screen: list | None = None) -> str:
        """ "Ansehen": once, with its own made-up data. "" or why not right now."""
        if getattr(self.morph.approval_card, "open", False):
            return T("addon.gerade_nicht")
        run, times = (
            self._show(addon, {}, is_demo=True, only_screen=only_screen),
            self._demos.get(addon.id, 0),
        )
        self._demos[addon.id] = times + 1
        if addon.reason == "reflex" and not addon.for_figure and times % 4:
            run.send("probe", mal=times % 4)
        return ""

    def _front_window(self) -> dict | None:
        """The frame of the front window, no more than that.

        None on the desktop and in the start menu.
        """
        try:
            frame = (
                getattr(self.morph.hands, "foremost", None) or self.morph.hands.working_window
            )()
        except Exception:  # noqa: BLE001
            return None
        return (
            {"x": frame[1], "y": frame[2], "w": frame[3] - frame[1], "h": frame[4] - frame[2]}
            if frame
            else None
        )

    # -- moments ----------------------------------------------------------------------------------
    def occasion(
        self,
        reason: str,
        data: dict | None = None,
        thing: str = "",
        waits_s: float = WAITS_S,
        fallback: Callable[[], object] | None = None,
    ) -> bool:
        """Something has happened.

        If there is an add-on for it that is switched on and has not been there too often yet, it
        comes as soon as it fits (check), otherwise not at all. thing: what it is about, for "einmal
        je ...". fallback: happens instead if it never fits by then or breaks. Can be called from
        anywhere, never waits and never raises: an occasion must never disturb what it depends on.
        """
        try:
            with self._lock:
                candidates = [
                    addon
                    for addon in self.available()
                    if addon.reason == reason
                    and self.is_on(addon)
                    and not self.state.often_enough(addon, thing, self.wall_clock())
                ]
                if not candidates:
                    return False
                # several for the same occasion take turns
                addon = min(
                    candidates, key=lambda addon: self.state.entry(addon.id).get("zuletzt") or 0
                )
                if not self.runs and not self._waiting:  # until now nobody was watching the keys
                    self._disturbs()
                    self._typed_at = (
                        self.clock() - TYPING_S + (0.0 if reason in AT_ONCE else WATCHES_S)
                    )
                waiting = [
                    one
                    for one in self._waiting
                    if one.addon.reason != reason or reason in IN_THE_MIDDLE and one.thing != thing
                ]
                self._waiting = [
                    one for i, one in enumerate(waiting) if one.stays or i >= len(waiting) - 3
                ] + [
                    _Waiting(
                        addon, dict(data or {}), thing, self.clock() + waits_s, fallback=fallback
                    )
                ]
                if reason not in IN_THE_MIDDLE:
                    self._listen()
            return True
        except Exception as error:  # noqa: BLE001
            self.morph.log.write("fehler_addon", wo="anlass", grund=repr(error)[:200])
            return False

    def reflex(
        self, data: dict, thing: str = "", fallback: Callable[[], object] | None = None
    ) -> bool:
        """One of the moments of a reflex: lernt (only with Aurora), gelernt, angewendet, gebrochen,
        repariert (VERTRAG_Addons.md). True: the add-on shows it, and nobody else shows the same.
        When it is used it is a little star, with Aurora an arc of light around it, for less than
        a second. By the time a process was there, the reflex would be over: that is why the
        stage draws it, exactly as the add-on would (web/reflexe.js).
        """
        if (addon := self._for_occasion("reflex")) is None:
            return False
        what, values = data.get("was"), self.state.values(addon)
        if what == "lernt":  # only Aurora's ring grows along, and only briefly
            return bool(addon.for_figure) and (
                addon.step_of("lernt", values) == 0
                or self.occasion("reflex", data, thing, waits_s=3.0)
            )
        # a closed ring means: it can do all of it. If only a part has been measured, it grows up to
        # there
        if addon.for_figure and what in ("gelernt", "repariert") and not measured(data):
            return practised(data) and self.reflex({**data, "was": "lernt"}, thing)
        if what == "angewendet":
            how = addon.step_of("angewendet", values)
            if how == 0:
                self.morph.stage.send({"art": "sternchen"})
            if how in (0, 2):
                return True
            return self.occasion("reflex", data, thing, waits_s=3.0)
        return self.occasion(
            "reflex",
            data,
            thing,
            fallback=fallback,
            **({"waits_s": LEARNED_WAITS_S} if data.get("was") in ("gelernt", "repariert") else {}),
        )

    @staticmethod
    def _fall_back(fallback: Callable[[], object] | None) -> None:
        with contextlib.suppress(Exception):
            if fallback is not None:
                fallback()

    def update(self, reason: str, **data: Any) -> None:
        """Something has changed on the way (pages that have been read): to the one that is running
        or still waiting.
        """
        for run in list(self.runs.values()):
            if run.addon.reason == reason and not run.is_demo:
                run.send("neu", daten=data)
        for waiting in list(self._waiting):
            if waiting.addon.reason == reason:
                waiting.news.update(data)

    # -- does it fit right now? -------------------------------------------------------------------
    def _disturbs(self, has_asked: bool = False) -> str:
        """What ends a moment at once: a card is waiting, the user is talking, the user is typing.

        has_asked: they have just asked something themselves and are listening to the answer, that
        alone does not disturb.
        """
        morph = self.morph
        if getattr(morph.approval_card, "open", False):
            return "karte"
        if morph.figure.last == "listening" and not has_asked or morph.user_is_talking():
            return "redet"
        try:
            keys = morph.hands.world.inputs().keys
        except Exception:  # noqa: BLE001
            keys = None
        if keys is not None and self._keys is not None and keys != self._keys:
            self._typed_at = self.clock()
        self._keys = keys
        return "tippt" if self.clock() - self._typed_at < TYPING_S else ""

    def _listen(self) -> None:
        """Is a video or a call sounding on the PC right now?

        If nothing is listening all the time anyway (other_sounds.SoundWatch), listen briefly now:
        until it fits, a moment passes anyway.
        """
        if (
            self._permanent_listener() is not None
            or self._listening_since is not None
            and self.clock() - self._listening_since < WAITS_S
        ):
            return
        self._listening_since = self.clock()

        def listen() -> None:
            try:
                if (listener := self.morph.build_listener()) is None:
                    return
                self._ear = listener
                with listener.meanwhile():
                    while self._waiting:
                        time.sleep(0.3)
            except Exception as error:  # noqa: BLE001
                self.morph.log.write("fehler_addon", wo="ton", grund=repr(error)[:200])
            finally:
                self._ear = self._listening_since = None

        threading.Thread(target=listen, daemon=True, name="addon-ton").start()

    _ear = None
    _quiet_until = 0.0  # there has just been a "Stopp": for this long there is no "gelernt" either

    def _permanent_listener(self) -> Any:
        """The listener that runs all the time.

        None: there is none, or the microphone is off, then it does not listen either.
        """
        listener, ear = (
            getattr(self.morph.approval_card, "listener", None),
            getattr(self.morph, "ear", None),
        )
        return (
            listener
            if listener is not None
            and getattr(listener, "_stop_always", None) is not None
            and ear is not None
            and ear.listening.is_set()
            else None
        )

    def _is_watching(self, with_sound: bool = True) -> str:
        """Is the user watching a video, playing or in a call?

        If it cannot be told, the answer is yes: a dropped moment does no harm, one in the middle of
        a film does.
        """
        morph = self.morph
        if getattr(morph, "_in_a_game", False):
            return "spiel"
        front = self._front_window()
        if front and any(
            front["x"] <= left + 1
            and front["y"] <= top + 1
            and front["x"] + front["w"] >= left + width - 1
            and front["y"] + front["h"] >= top + height - 1
            for left, top, width, height in self._all_screens()
        ):
            return "vollbild"
        if not with_sound:
            return ""
        height = self._permanent_listener() or self._ear
        heard = height.since(height.clock() - SOUND_S)[0] if height is not None else "unbekannt"
        return "" if heard in ("still", "musik", "titel") else heard

    def _why_not_now(self, waiting: _Waiting) -> str:
        """Empty means: now."""
        if waiting.stays and self.clock() < self._quiet_until:
            return "gestoppt"
        if self.runs and not (
            waiting.addon.reason in IN_THE_MIDDLE
            and set(self.runs) == {waiting.addon.id}
            and waiting.data.get("was") == "gebrochen"
        ):
            return "anderes"
        if disturbs := self._disturbs(waiting.addon.reason in IN_THE_MIDDLE):
            return disturbs
        morph = self.morph
        if (
            waiting.addon.reason == "ordner"
            and (self._folder.found if self._folder is not None else waiting.news.get("dateien", 0))
            < FOLDER_FROM
        ):
            return "klein"
        if waiting.addon.reason not in AT_ONCE and (
            morph.is_busy() or morph.figure.state() != "idle"
        ):
            return "arbeitet"
        return self._is_watching(waiting.addon.reason not in IN_THE_MIDDLE)

    # -- the loop ---------------------------------------------------------------------------------
    def check(self) -> None:
        """From the key loop, fifty times a second.

        If nothing is running and nothing is waiting, these are two looks into memory.
        """
        if not self.runs and not self._waiting and self.warm is None:
            return
        try:
            self._check()
        except Exception as error:  # noqa: BLE001  the emergency stop depends on the same loop
            self._waiting = []
            self.morph.log.write("fehler_addon", wo="pruefe", grund=repr(error)[:200])

    def _check(self) -> None:
        now = self.clock()
        if (warm := self.warm) is not None:
            warm.check()
            if not warm.is_running or warm.warm_until is not None and now > warm.warm_until:
                self.cool_down()
        self.view.check()
        if self._folder is not None and now - self._folder_at > 0.2:
            self._folder_at = now
            self.update("ordner", **self._counts(self._folder))
        for identifier, run in list(self.runs.items()):
            run.check()
            if (
                not run.covers
                and run.is_running
                and run.ready_at is not None
                and run.addon.id in COVERS
            ):
                run.covers = True
                self._cover(COVERS[run.addon.id])
            if (
                run.addon.kind == "moment"
                and not run.underneath
                and run.is_running
                and getattr(self.morph.stage, "card_is_open", False)
            ):
                run.underneath = True
                run.send("unter")
            if run.state == "kaputt":
                self._remove(identifier)
                self._has_broken(run)
            elif not run.is_running:
                if run.reason:
                    self.morph.log.write("addon_aus", id=identifier, grund=run.reason)
                self._remove(identifier)
            elif run.ends_at is not None and now >= run.ends_at:
                run.ends_at, run.gone_by = None, now + FADE_OUT_S
                # the light comes back calmly, then it reports "fertig"
                run.send("neu", daten={"ende_s": 0})
                if run.covers:  # and the figure comes out in it again
                    self._cover("", 0.4, 0.2)
                self._time_is_up(run)
            elif (run.gone_by is not None and now >= run.gone_by) or (
                run.ready_at is not None
                and (limit := self._hard_limit(run))
                and now - run.ready_at > limit
            ):
                self._remove(identifier)
            elif (
                run.addon.reason == "ordner"
                and not run.is_demo
                and not run.is_fading
                and run.ready_at is not None
                and now - run.ready_at > MAX_MOMENT_S - 4
            ):
                # a large folder: it comes to its end calmly and says how far it has got, instead of
                # vanishing in the middle
                run.is_fading, self._folder = True, None
                run.send("neu", daten={"fertig": True})
            elif run.is_demo and not run.is_reported and run.ready_at is not None:
                run.is_reported = True
                self._tell_app()
            elif (
                run.addon.kind == "moment"
                and not run.is_demo
                and (reason := self._disturbs(run.addon.reason in IN_THE_MIDDLE))
            ):
                self.morph.log.write("addon_aus", id=identifier, grund=reason)
                self._remove(identifier)
                # it had only just appeared: nobody has seen that
                if (
                    (waiting := run.came_from) is not None
                    and waiting.stays
                    and (run.ready_at is None or now - run.ready_at < 1.5)
                ):
                    run.came_from = None
                    self._waiting.insert(0, waiting)
            elif run.is_demo and getattr(self.morph.approval_card, "open", False):
                self._remove(identifier)
            elif (
                "fenster" in run.addon.needs
                and run.addon.kind == "funktion"
                and not run.is_demo
                and now - self._window_at
                > (WINDOW_DRAGGED_S if now - self._moved_at < 0.6 else WINDOW_S)
            ):
                self._window_at = now
                # a click on the desktop or the start menu makes nothing dark
                if (front := self._front_window()) is not None and front != self._window:
                    self._window, self._moved_at = front, now
                    run.send("neu", daten={"fenster": front})
        if self._waiting and now - self._looked_at < 0.1:
            return
        self._looked_at = now
        # the first one that fits now: what is still waiting does not hold up the others
        for waiting in list(self._waiting):
            if not (why := self._why_not_now(waiting)):
                self._waiting.remove(waiting)
                self.state.shown(waiting.addon, waiting.thing, self.wall_clock())
                run = self._show(waiting.addon, waiting.data)
                run.fallback, run.came_from = waiting.fallback, waiting
                if waiting.news:
                    run.send("neu", daten=waiting.news)
                break
            if now > waiting.until:
                self._waiting.remove(waiting)
                self.morph.log.write("addon_ausgefallen", id=waiting.addon.id, grund=why)
                self._fall_back(waiting.fallback)
                break
            if waiting.stays and not waiting.is_reported:
                waiting.is_reported = True
                self.morph.log.write(
                    "reflex_zeichen",
                    was=waiting.data["was"],
                    fehlt=["gelernt"],
                    grund=f"kommt später: {why}",
                )

    def _hard_limit(self, run: Run) -> float:
        """After this many seconds it is over in any case; 0: it stays until someone ends it."""
        if run.is_demo:
            return 30.0
        if run.addon.kind == "moment":  # dauer_s is only a guide, it says itself when it is done
            return MAX_MOMENT_S
        return (
            MAX_VIEW_S
            if run.addon.reason == "dateien"
            else run.addon.duration_s and run.addon.duration_s + 5.0
        )

    def _cover(self, how: str, seconds: float = 0.3, delay: float = 0.0) -> None:
        self.morph.stage.send({"art": "deckt", "wie": how, "s": seconds, "ab": delay})

    def _remove(self, identifier: str) -> None:
        with self._lock:
            if (run := self.runs.pop(identifier, None)) is not None:
                run.halt()
                if run.covers and not any(other.covers for other in self.runs.values()):
                    self._cover("", 0.15)
            if not self.runs:
                self.morph.stage.send({"art": "wo", "an": False, "platz": False})
        if run is not None and run.is_demo:
            self._tell_app()

    def _has_broken(self, run: Run) -> None:
        """It is switched off, and the app says so.

        It is only said aloud if the user has just asked for it: a moment that is dropped is not
        worth a sentence.
        """
        self.state.change(run.addon.id, an=False, kaputt=run.reason[:200] or "Fehler")
        self.morph.log.write("addon_kaputt", id=run.addon.id, grund=run.reason)
        self._tell_app()
        self._fall_back(run.fallback)
        if run.addon.kind == "funktion" or run.is_demo:
            self.morph.bubble(T("addon.kaputt", name=run.addon.title()))

    def _time_is_up(self, run: Run) -> None:
        count = max(1, round(run.minutes))
        self.morph.log.write("addon_um", id=run.addon.id, minuten=count)
        sentence = T("addon.zeit_um_eine") if count == 1 else T("addon.zeit_um", n=count)
        self.morph.bubble(sentence)
        if not self.morph.is_busy() and not getattr(self.morph.approval_card, "open", False):
            self.morph.voice.say(sentence)

    def halt(self, reason: str = "stopp") -> bool:
        """ "Stopp", Escape, the stop key, or the user does not want it any more: everything gone at
        once, also what was still waiting. True: something was running. Only that a reflex has
        been learned is still told after a "Stopp", a moment later.
        """
        still_waiting = (
            [
                waiting
                for waiting in [
                    *(
                        run.came_from
                        for run in self.runs.values()
                        if run.came_from is not None
                        and (run.ready_at is None or self.clock() - run.ready_at < 1.5)
                    ),
                    *self._waiting,
                ]
                if waiting.stays
            ]
            if reason == "stopp"
            else []
        )
        if reason == "stopp":
            self._quiet_until = self.clock() + AFTER_STOP_S
        self._waiting, self._folder = still_waiting, None
        self.cool_down()
        with self._lock:
            runs = list(self.runs.values())
            for run in runs:
                if run.ends_at is not None:
                    self.halted = (
                        run.addon.id,
                        max(0.0, (run.ends_at - self.clock()) / 60),
                        self.clock(),
                    )
                self._remove(run.addon.id)
        if runs:
            self.morph.log.write("addon_halt", grund=reason, ids=[run.addon.id for run in runs])
        return bool(runs)

    @property
    def is_visible(self) -> bool:
        """Is something running that can be stopped? Then pressing Escape twice is enough."""
        return any(run.is_running for run in list(self.runs.values()))

    def close(self) -> None:
        self.halt("ende")

    # -- switching on, setting --------------------------------------------------------------------
    def _tell_app(self) -> None:
        if (app := getattr(self.morph, "_for_app", None)) is not None:
            app.send("addons", self.for_app())  # the page reads the rest from the disk

    def for_app(self) -> dict:
        """Which one is being previewed right now and on which screen: there the app window makes
        room meanwhile.
        """
        run = next(
            (one for one in list(self.runs.values()) if one.is_demo and one.is_reported), None
        )
        return (
            {"laeuft": run.addon.id, "schirm": run.screens[0][:2]}
            if run is not None
            else {"laeuft": ""}
        )

    def switch(self, addon: Addon, is_on: bool) -> None:
        self.state.switch(addon, is_on)
        if not is_on and addon.id in self.runs:
            self._remove(addon.id)
        self.morph.log.write("addon_schalter", id=addon.id, an=is_on)
        self._tell_app()
        switch_tool(self)

    def set_step(self, addon: Addon, slider: str, value: int) -> None:
        self.state.set_step(addon, slider, value)
        self.morph.log.write("addon_regler", id=addon.id, regler=slider, wert=value)
        if (run := self.runs.get(addon.id)) is not None:
            run.send("regler", werte=self.state.values(addon))
        self._tell_app()

    def from_app(self, message: dict) -> None:
        """A click in the settings (app_window.ACTIONS "addon")."""
        addon, action = self.find(str(message.get("id"))), message.get("tat")
        if addon is None:
            return
        if action in ("an", "aus"):
            self.switch(addon, action == "an")
        elif action == "stopp":
            self._remove(addon.id)
        elif action == "ansehen":
            if reason := self.preview(addon):
                self.morph.for_app.send("meldung", {"text": reason, "rot": True})
        elif (
            action == "regler"
            and (
                one := next((one for one in addon.sliders if one.id == message.get("regler")), None)
            )
            is not None
            and 0 <= int(message.get("wert") or 0) < len(one.values)
        ):
            self.set_step(addon, one.id, int(message.get("wert") or 0))

    # -- for Claude -------------------------------------------------------------------------------
    def do(
        self,
        tu: str,
        id: str = "",
        minuten: float | None = None,
        was: str = "",
        name: str = "",
        regler: str = "",
        wert: str = "",
    ) -> str:
        """The tool `addon`. ValueError with a sentence for Claude if something is wrong."""
        if tu == "liste":
            return self._overview()
        addon = self.find(id)
        if tu == "halt" and (addon is None or addon.id not in self.runs):
            return "OK, es ist aus." if self.halt("nutzer") else "Es lief gerade keines."
        if addon is None:
            raise ValueError(
                f"So eines gibt es nicht: '{id[:40]}'. Es gibt: "
                + ", ".join(other.id for other in self.available())
            )
        if tu == "halt":
            self._remove(addon.id)
            return f"OK, {addon.name['de']} ist aus."
        if tu in ("an", "aus"):
            self.switch(addon, tu == "an")
            now = "eingeschaltet" if tu == "an" else "ausgeschaltet, auch für später"
            return f"OK, {addon.name['de']} ist {now}."
        if tu == "stellen":
            return self._set_for_claude(addon, regler, wert)
        if tu == "ansehen":
            return (
                self.preview(addon)
                or f"OK, {addon.name['de']} ist jetzt zu sehen, mit erfundenen Daten."
            )
        if not addon.reason:
            raise ValueError(
                f"{addon.name['de']} hat hier noch keinen Anlass. Vorführen geht mit ansehen."
            )
        if addon.reason != "zuruf":
            when = next(text[0] for key, text in OCCASIONS.values() if key == addon.reason)
            raise ValueError(f"{addon.name['de']} kommt von selbst: {when}. Zum Vorführen ansehen.")
        if not self.is_on(addon):  # the user wants it now: then it is on again as well
            self.switch(addon, True)
        if "arbeitsplatz" in addon.needs:
            return self.workspace.do(addon, was, name)
        return self.start(addon, minuten)

    @property
    def workspace(self) -> Workspace:
        if (workspace := getattr(self, "_workspace", None)) is None:
            from .workspace import Workspace

            workspace = self._workspace = Workspace(
                self, self.state.path.with_name("arbeitsplatz.json")
            )
        return workspace

    def _set_for_claude(self, addon: Addon, slider: str, value: str) -> str:
        wanted = _normalized(slider)
        one = next(
            (
                one
                for one in addon.sliders
                if wanted in (one.id, _normalized(one.name["de"]), _normalized(one.name["en"]))
            ),
            addon.sliders[0] if len(addon.sliders) == 1 and not wanted else None,
        )
        all_sliders = (
            "; ".join(
                f"{one.id} ({one.name['de']}): {', '.join(step['de'] for step in one.values)}"
                for one in addon.sliders
            )
            or "keine"
        )
        if one is None:
            raise ValueError(
                f"So einen Regler hat {addon.name['de']} nicht. Es gibt: {all_sliders}"
            )
        now, wanted_value = self.state.values(addon)[one.id], _normalized(value)
        step = {"mehr": min(now + 1, len(one.values) - 1), "weniger": max(now - 1, 0)}.get(
            wanted_value,
            next(
                (
                    i
                    for i, option in enumerate(one.values)
                    if wanted_value in (_normalized(option["de"]), _normalized(option["en"]))
                ),
                None,
            ),
        )
        # "25 Minuten": the nearest step
        if step is None and (number := number_in(value)) is not None:
            numbers = [
                (abs(there - number), i)
                for i, option in enumerate(one.values)
                if (there := number_in(option["de"])) is not None
            ]
            step = min(numbers)[1] if numbers else None
        if step is None:
            raise ValueError(
                f"Diesen Wert gibt es nicht. Es gibt: {all_sliders}, dazu mehr und weniger."
            )
        self.set_step(addon, one.id, step)
        return (
            f"OK, {addon.name['de']}: {one.name['de']} ist jetzt «{one.values[step]['de']}» "
            f"(vorher «{one.values[now]['de']}»)."
        )

    def _remaining(self, run: Run) -> str:
        return (
            f"läuft noch {max(1, round((run.ends_at - self.clock()) / 60))} Minuten"
            if run.ends_at
            else "läuft"
        )

    def is_focused(self) -> bool:
        """Does the user want to concentrate right now?

        Then Morph talks little by itself (voice.talks_little). When the time is up, it says so
        aloud again.
        """
        run = self.runs.get("fokus")
        return run is not None and run.is_running and not run.is_demo and run.gone_by is None

    def now_running(self) -> list[str]:
        """For Claude, with every task: what the user has switched on and is still running.

        No add-on can be seen on Claude's images.
        """
        return [
            f"{run.addon.name['de']} {self._remaining(run)} "
            f"({run.addon.sentence['de'].rstrip('.')}; in Ihrem Bild sehen Sie das nie)"
            for run in list(self.runs.values())
            if run.is_running and run.addon.kind == "funktion" and not run.is_demo
        ]

    def _overview(self) -> str:
        lines = []
        for addon in self.available():
            values, run = self.state.values(addon), self.runs.get(addon.id)
            how = (
                "kaputt, darum aus"
                if self.state.broken(addon)
                else "an"
                if self.is_on(addon)
                else "aus"
                if addon.reason
                else "noch ohne Anlass"
            )
            remaining = f", {self._remaining(run)}" if run is not None else ""
            sliders = []
            for one in addon.sliders:
                steps = [
                    ("*" if i == values[one.id] else "") + step["de"]
                    for i, step in enumerate(one.values)
                ]
                sliders.append(f"{one.id}: {'/'.join(steps)}.")
            lines.append(
                f"- {addon.id} («{addon.name['de']}», {how}{remaining}): {addon.sentence['de']} "
                + " ".join(sliders)
            )
        identifier, left, when = self.halted
        if identifier and left > 0.5 and self.clock() - when < 1800:
            lines.append(f"Zuletzt angehalten: {identifier}, es blieben {round(left)} Minuten.")
        return "\n".join(lines) or "Es gibt keine."

    # -- how occasions are recognised -------------------------------------------------------------
    def folder(self, folder: Any) -> None:
        """Morph is reading a folder (documents.DocumentFolder), or has just finished with it.

        How far it has got is checked by check, as long as someone shows it.
        """
        self._folder = None if folder.is_finished else folder
        if folder.is_finished:
            self.update("ordner", **self._counts(folder), fertig=True)
        elif folder.is_open:
            self.occasion(
                "ordner",
                {
                    "name": folder.name,
                    "fenster": self._its_window(folder.name),
                    **self._counts(folder),
                },
                str(folder.path),
            )

    def _its_window(self, name: str) -> dict | None:
        """Is this folder open in Explorer right now? Only then do the lines come out of a
        window.
        """
        try:
            window = next(
                (
                    window
                    for window in self.morph.hands.all_windows()
                    if window.process.lower() == "explorer.exe"
                    and not window.minimized
                    and name
                    and name.lower() in window.title.lower()
                ),
                None,
            )
            return (
                {
                    "x": window.left,
                    "y": window.top,
                    "w": window.right - window.left,
                    "h": window.bottom - window.top,
                }
                if window is not None
                else None
            )
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _counts(folder: Any) -> dict:
        return {
            "dateien": max(folder.found, len(folder.files)),
            "gelesen": len(folder.files) + len(folder.unreadable),
            "seiten": len(folder.pages),
        }

    _folder, _folder_at, _moved_at = None, 0.0, -1e9

    def after_start(self) -> None:
        """Is this the first start in a new version?"""
        from .. import __version__

        before = self.state._raw().get("fassung")
        if before != __version__:
            self.state.change(fassung=__version__)
            if isinstance(before, str):
                self.occasion("fassung", {"von": before, "nach": __version__}, __version__)

    def new_task(self) -> None:
        self.attempts = []

    def note_way(self, tool_name: str, data: Any, worked: bool) -> None:
        """An action of Claude's that failed or worked (toolbox._note_way).

        It is named after what the thing is called on the screen; typed text never becomes a name.
        """
        from ..common.deeds import one_line

        call = data if isinstance(data, dict) else {}
        if tool_name == "folge" and isinstance(call.get("schritte"), list):
            call = next(
                (
                    step
                    for step in call["schritte"]
                    if isinstance(step, dict)
                    and isinstance(step.get("was"), str)
                    and step.get("tu") not in ("tippe", "taste", "befehl")
                ),
                {},
            )
        name = str(
            call.get(
                {
                    "oeffne": "name",
                    "webseite": "url",
                    "fenster": "titel",
                    "klick_element": "name",
                    "klick": "was",
                    "folge": "was",
                    "key": "text",
                }.get(tool_name, ""),
                "",
            )
            or ""
        )
        name = one_line(re.sub(r"^https?://(?:www\.)?([^/]+).*$", r"\1", name), 40, quotes=False)
        if (
            name
            and len(self.attempts) < 200
            and (not self.attempts or self.attempts[-1] != (name, worked))
        ):
            self.attempts.append((name, worked))

    def task_ended(self, result: Any, meant: str) -> None:
        """After every task: was it one of these rare ones?

        result: api_brain.TaskResult. meant: what it was about, also with "nochmal".
        """
        from ..tasks.long_task import gives_up

        self.view.task_over()
        was_long, succeeded = (
            result.seconds >= LONG_S or result.rounds >= LONG_ROUNDS,
            result.kind == "fertig" and not gives_up(result.text),
        )
        if result.kind == "gestoppt":
            return
        core = _core_words(meant)
        if succeeded and (crack := self._crack(core)) is not None:
            self.state.change(
                risse=[other for other in self._cracks() if other["nr"] != crack["nr"]]
            )
            self.occasion("naht", {"was": "heilt", "kennung": crack["nr"]}, str(crack["nr"]))
            return
        if (
            was_long
            and len(core) >= 2
            and (
                result.kind == "grenze"
                or result.kind == "fertig"
                and gives_up(result.text)
                and not result.text.rstrip(' "»”)').endswith("?")
            )
        ):
            number = int(hashlib.sha256(" ".join(sorted(core)).encode()).hexdigest()[:6], 16)
            self.state.change(
                risse=[
                    *(other for other in self._cracks() if other["nr"] != number),
                    {"nr": number, "worte": sorted(core)[:40], "wann": round(self.wall_clock())},
                ][-20:]
            )
            self.occasion("naht", {"was": "riss", "kennung": number}, str(number))
            return
        ways = self._ways()
        if succeeded and len(ways) >= 3:
            self.occasion("loesung", {"wege": ways, "fenster": self._front_window()}, meant)
        elif succeeded and result.seconds >= VERY_LONG_S:
            self.occasion("lang", {"minuten": round(result.seconds / 60)}, meant)

    def _ways(self) -> list[dict]:
        """The different ways that failed, and the one that worked in the end.

        Empty unless at least two failed and something succeeded afterwards.
        """
        last_failure = max(
            (i for i, (_, worked) in enumerate(self.attempts) if not worked), default=-1
        )
        afterwards = [name for name, worked in self.attempts[last_failure + 1 :] if worked]
        failed = list(
            dict.fromkeys(
                name for name, worked in self.attempts if not worked and name not in afterwards
            )
        )
        return (
            [
                *({"name": name, "ging": False} for name in failed[-5:]),
                {"name": afterwards[0], "ging": True},
            ]
            if len(failed) >= 2 and afterwards
            else []
        )

    def _cracks(self) -> list[dict]:
        raw = self.state._raw().get("risse")
        return (
            [
                crack
                for crack in raw
                if isinstance(crack, dict)
                and isinstance(crack.get("nr"), int)
                and isinstance(crack.get("worte"), list)
            ]
            if isinstance(raw, list)
            else []
        )

    def _crack(self, core: set[str]) -> dict | None:
        """What failed once before and is now the same thing: two thirds of the words are the
        same.
        """

        def similarity(crack: dict) -> float:
            old = set(map(str, crack["worte"]))
            return len(core & old) / max(1, len(core | old))

        closest = max(self._cracks(), key=similarity, default=None)
        return closest if closest is not None and similarity(closest) >= 0.6 else None


class FolderView:
    """The folder view, for files.py: Morph is looking at files or sorting them for the user, and
    the folder does not open in Explorer (full screen, video). Then it briefly shows what it has
    in front of it, what it means and where things go. The names only go to this one sealed-off
    page, never into the log. Every call returns at once; what comes in quick succession goes out
    in bundles (check).
    """

    def __init__(self, addons: Addons) -> None:
        self.addons, self._lock = addons, threading.Lock()
        self.run: Run | None = None
        self.numbers: dict[str, int] = {}
        self.where, self._sent_at = "", -1e9
        self._new: dict[str, Any] = {}
        self._hit = False

    def fits(self, where: str) -> bool:
        return (
            self.run is not None
            and self.run.is_running
            and self.run is self.addons.runs.get(self.run.addon.id)
            and self.where == where
        )

    def show(
        self, where: str, folder: str, names: list[tuple[str, str]], first: Iterable[str] = ()
    ) -> bool:
        """names: (name, "ordner" or "datei"), in the order in which they are there.

        first: as many of these as possible should be among the sixty whose names go along.
        """
        addons = self.addons
        if (
            (addon := addons._for_occasion("dateien")) is None
            or not names
            or any(running != addon.id for running in addons.runs)
            or not addons.morph.may_show_file_names()
        ):
            return False
        from_step = addon.step_of("ab", addons.state.values(addon))
        if from_step and len(names) < (
            number_in(next(one for one in addon.sliders if one.id == "ab").values[from_step]["de"])
            or 0
        ):
            return False
        numbers, first = {name: i for i, (name, _) in enumerate(names)}, set(first)
        included = sorted(
            sorted(range(len(names)), key=lambda i: names[i][0] not in first)[:VIEW_NAMES]
        )
        data = {
            "ordner": folder[:80],
            "eintraege": [
                {"nr": i, "name": names[i][0][:120], "art": names[i][1]} for i in included
            ],
            "gesamt": len(names),
            "punkt": None,
        }
        run = addons._show(addon, data)
        with self._lock:
            self.run, self.where, self.numbers, self._new, self._hit = (
                run,
                where,
                numbers,
                {},
                False,
            )
        return True

    def means(self, names: Iterable[str]) -> None:
        with self._lock:
            if numbers := [self.numbers[name] for name in names if name in self.numbers]:
                self._new.setdefault("markiert", []).extend(numbers)
                self._hit = True

    def moved(self, name: str, target: str) -> None:
        """Only once it really is there: exactly that is what it says then."""
        with self._lock:
            if name in self.numbers:
                self._new.setdefault("bewegt", []).append(
                    {"nr": self.numbers[name], "ziel": target[:80]}
                )
                self._hit = True

    def done(self) -> None:
        with self._lock:
            self._new["fertig"] = True

    def task_over(self) -> None:
        """The task is over.

        If Morph only looked inside, the view goes away again quietly, because "nichts Passendes"
        would not be true.
        """
        if self.run is None:
            return
        if self._hit:
            self.done()
        elif self.run is self.addons.runs.get(self.run.addon.id):
            self.addons._remove(self.run.addon.id)
        self._send()
        self.run = None

    def check(self) -> None:
        if self._new and self.addons.clock() - self._sent_at > 0.15:
            self._send()

    def _send(self) -> None:
        with self._lock:
            news, self._new, self._sent_at = self._new, {}, self.addons.clock()
        if news and self.run is not None:
            self.run.send("neu", daten=news)


FOLDER_FROM = 12  # fewer files are nothing big
# from here on a failure is more than a short mistake; from here on Morph has been at it alone for a
# long time
LONG_S, LONG_ROUNDS, VERY_LONG_S = 60.0, 10, 600.0
_FILLER = frozenset(
    """
        bitte einmal nochmal nochmals jetzt dann aber oder auch noch einen einer eine eines dieser
        diese dieses mein meine meinen dein deine kannst könntest sollst wieder etwas dass wenn ganz
        mach mache machen please again could would this that with from your make
        """.split()
)


def _core_words(text: str) -> set[str]:
    """The words by which the same task is recognised, only as fingerprints: what the user said is
    not kept anywhere.
    """
    return {
        _fingerprint(word)[:8]
        for word in re.findall(r"[^\W\d_]{4,}|\d+", str(text).lower())
        if word not in _FILLER
    }


# -- the tool for Claude --------------------------------------------------------------------------
def tool(addons: Addons | None = None) -> dict:
    """With the add-ons it can start on request right now: if it says what they are for, Claude
    finds them without a fixed sentence.
    """
    available = addons.available() if addons is not None else read_all()[0]
    on_request = [addon for addon in available if addon.reason == "zuruf"]

    def sliders_of(addon: Addon) -> str:
        """So that Claude does not have to look it up first."""
        listed = "; ".join(
            f"{slider.id}: {', '.join(step['de'] for step in slider.values)}"
            for slider in addon.sliders
        )
        return f". Regler: {listed}" if listed else ""

    text = "; ".join(
        f"{addon.id} ({addon.purpose or addon.sentence['de']}{sliders_of(addon)})"
        for addon in on_request
    )
    string = {"type": "string"}
    return {
        "name": "addon",
        "description": "Zusätze des Programms, die der Nutzer in seinen Worten verlangt, nie mit "
        "einem festen Satz. los startet: "
        + text
        + ". halt beendet, was läuft (ohne id alles). an und aus "
        f"schalten eines dauerhaft, auch die, die von selbst kommen "
        f"({', '.join(addon.id for addon in available if addon.reason not in ('zuruf', ''))}). "
        f"stellen ändert einen Regler, sofort und auch für später (regler, wert: "
        "wie dort oder in liste, oder mehr und weniger). ansehen führt eines vor. liste nennt "
        "alle mit Reglern und was gerade läuft. fertig: true, wenn der Auftrag damit erledigt ist.",
        "input_schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["tu"],
            "properties": {
                "tu": {
                    "type": "string",
                    "enum": ["los", "halt", "an", "aus", "stellen", "ansehen", "liste"],
                },
                "id": string,
                "minuten": {"type": "number"},
                "was": {"type": "string", "enum": ["merken", "zurueck", "vergessen"]},
                "name": string,
                "regler": string,
                "wert": string,
                "fertig": {"type": "boolean"},
            },
        },
    }


def switch_tool(addons: Addons | None) -> None:
    """The tool `addon` only exists with [addons] an = true.

    Changes the lists in place, so that the brain, the service for the subscription and the preview
    all see the same.
    """
    from ..tools import tool_list

    for tools in (tool_list.OWN_TOOLS, tool_list.ALL_TOOLS):
        tools[:] = [one for one in tools if one.get("name") != "addon"]
    tool_list.OWN_SCHEMAS.pop("addon", None)
    if addons is not None:
        new_tool = tool(addons)
        tool_list.OWN_TOOLS.append(new_tool)
        tool_list.ALL_TOOLS.append(new_tool)
        tool_list.OWN_SCHEMAS["addon"] = new_tool["input_schema"]


# -- the process of its own -----------------------------------------------------------------------
def host_page() -> str:
    return HOST_PAGE.read_text(encoding="utf-8")


def for_host(message: dict) -> str:
    """A message to the host, as JavaScript."""
    return f"window.vonMorph({json.dumps(message)})"


class Sieve:
    """What gets out of a page.

    The add-on itself can write to the console as well, past its host: even then no more than these
    five words gets through, each one once, and "lebt" at most five times a second.
    """

    WORDS = ("wirt", "bereit", "lebt", "fertig", "fehler")

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock, self._alive_at = clock, -1e9
        self._passed: set[str] = set()

    def __call__(self, text: object) -> dict | None:
        if not isinstance(text, str) or not text.startswith(REPORTS) or len(text) > 2000:
            return None
        try:
            raw = json.loads(text[len(REPORTS) :])
        except (ValueError, RecursionError):
            return None
        kind = raw.get("art") if isinstance(raw, dict) else None
        if (
            not isinstance(kind, str)
            or kind not in self.WORDS
            or kind in self._passed
            or kind == "lebt"
            and self.clock() - self._alive_at < 0.2
        ):
            return None
        if kind == "lebt":
            self._alive_at = self.clock()
        else:
            self._passed.add(kind)
        return {"art": kind, **({"text": str(raw.get("text"))[:200]} if kind == "fehler" else {})}


def page_of(path: str) -> str:
    """index.html of an add-on. Only from a folder with an addon.json, never just any file."""
    page = Path(path).resolve()
    if page.name != "index.html" or not (page.parent / "addon.json").is_file():
        raise ValueError("keine Seite eines Add-ons")
    return page.read_text(encoding="utf-8")


# Everything would go to an address where nobody answers: the third barrier after the rules of the
# host and NoNetwork. And it goes on painting even if another window lies in front of it
NETWORK_OFF = (
    "--proxy-server=http://127.0.0.1:9 --proxy-bypass-list=<-loopback> "
    "--disable-background-networking --disable-backgrounding-occluded-windows "
    "--disable-renderer-backgrounding --disable-background-timer-throttling"
)


def below_the_stage(state: dict, place: Callable[..., object]) -> None:
    """There is a card on the stage now, and nothing lies above it: a moment goes below it too, like
    everything else, and stays there to the end.
    """
    state["start"]["ueber"] = False
    for view, area, stage in state["liegt"]:
        place(view, area, stage)


def main() -> int:
    """The process of its own: a transparent window for each screen that clicks go through, in it
    the host (web/addon.html), in that the add-on, sealed off. Here things are only passed on.
    Built like the stage (stage.main).
    """
    import signal

    signal.signal(signal.SIGINT, signal.SIG_IGN)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = NETWORK_OFF
    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QColor
    from PySide6.QtWebEngineCore import (
        QWebEnginePage,
        QWebEngineProfile,
        QWebEngineSettings,
        QWebEngineUrlRequestInterceptor,
    )
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    class Messages(QObject):
        arrived = Signal(str)
        ended = Signal()

    class NoNetwork(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info: Any) -> None:  # noqa: N802
            if info.requestUrl().scheme() not in ("data", "blob", "about"):
                info.block(True)

    def report(message: dict) -> None:
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    class Page(QWebEnginePage):
        sieve: Sieve | None = None

        def javaScriptConsoleMessage(  # noqa: N802 (Qt name)
            self, level: Any, text: object, line: Any, source: Any
        ) -> None:
            self.sieve = self.sieve or Sieve()
            if (message := self.sieve(text)) is not None:
                # the first screen counts; the others get the same
                if message["art"] == "bereit" and self is not pages[0]:
                    return
                if message["art"] == "lebt":  # if one of several hangs, that counts for all
                    alive_at[self] = time.monotonic()
                    if min(alive_at.values()) < time.monotonic() - 2.0:
                        return
                report(message)

        def acceptNavigationRequest(self, target: Any, kind: Any, is_main_frame: Any) -> bool:  # noqa: N802
            return target.scheme() in ("data", "about")

        def createWindow(self, kind: Any) -> None:  # noqa: N802
            return None

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    streams: Any = (sys.stdout, sys.stdin)
    for stream in streams:
        stream.reconfigure(encoding="utf-8")
    profile, guard = QWebEngineProfile(app), NoNetwork(app)
    profile.setUrlRequestInterceptor(guard)
    views: list = []
    pages: list = []
    alive_at: dict[Any, float] = {}
    state: dict[str, Any] = {"start": {}, "liegt": []}
    on_windows = sys.platform == "win32"
    if on_windows:
        from ..desktop import windows as win
        from ..overlay import controls
        from ..overlay.stage import set_firmly

    def place(view: Any, area: list[int], stage: set[int]) -> None:
        left, top, width, height = area
        if not on_windows:
            view.setGeometry(left, top, width, height - 1)
            return
        hwnd = int(view.winId())
        # A moment lies above the figure as long as there is no card, everything else below it:
        # card, sentence and figure stay bright
        below = (
            None
            if state["start"].get("ueber")
            else next(
                (
                    window.hwnd
                    for window in win.all_windows()
                    if window.title == "Morph Bühne" and _pid_of(win, window.hwnd) in stage
                ),
                None,
            )
        )

        def current() -> tuple | None:
            rect = win.RECT()
            return (
                (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
                if win.user32.GetWindowRect(hwnd, win.ctypes.byref(rect))
                else None
            )

        # on no image for Claude and in no recording
        win.user32.SetWindowDisplayAffinity(hwnd, 0x11)
        set_firmly(
            lambda: win.user32.SetWindowPos(
                hwnd, win.H(below or -1), left, top, width, height - 1, 0x0050
            ),
            current,
            (left, top, width, height - 1),
        )

    def build(message: dict) -> None:
        stage = {int(pid) for pid in message.get("buehne") or []}
        try:
            html = page_of(str(state["start"].get("html")))
        except (OSError, ValueError) as error:
            report({"art": "fehler", "text": f"Seite: {type(error).__name__}"})
            return
        for area in (message.get("liste") or [])[:6]:
            view = QWebEngineView()
            view.setWindowTitle("Dirigent Add-on")
            view.setWindowFlags(
                Qt.FramelessWindowHint
                | Qt.WindowStaysOnTopHint
                | Qt.Tool
                | Qt.WindowTransparentForInput
                | Qt.WindowDoesNotAcceptFocus
                | Qt.NoDropShadowWindowHint
            )
            for attribute in (
                Qt.WA_TranslucentBackground,
                Qt.WA_ShowWithoutActivating,
                Qt.WA_TransparentForMouseEvents,
            ):
                view.setAttribute(attribute)
            page = Page(profile, view)
            page.setBackgroundColor(QColor(0, 0, 0, 0))
            view.setPage(page)
            # nobody can click here, and "Reflex gelernt" makes a sound. Only counts for this view
            page.settings().setAttribute(
                QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False
            )
            views.append(view)
            pages.append(page)
            page.renderProcessTerminated.connect(
                lambda *args: report({"art": "fehler", "text": "Seite abgestürzt"})
            )

            def loaded(ok: bool, page: Any = page, area: list[int] = area) -> None:
                if ok:
                    page.runJavaScript(
                        for_host({"art": "schirm", "links": area[0], "oben": area[1]})
                    )
                    page.runJavaScript(for_host({"art": "lade", "html": html}))

            view.loadFinished.connect(loaded)
            view.setHtml(host_page())
            view.show()
            place(view, area, stage)
            state["liegt"].append((view, area, stage))

    def close() -> None:
        for view in views:
            view.hide()
        app.quit()

    def take(line: str) -> None:
        try:
            message = json.loads(line)
        except ValueError:
            return
        if message.get("art") == "start":
            state["start"] = message
        elif message.get("art") == "schirme":
            build(message)
        elif message.get("art") == "unter":
            below_the_stage(state, place)
        elif message.get("art") == "halt":
            for page in pages:
                page.runJavaScript(for_host(message))
            # whatever the add-on does: after that nothing can be seen any more
            QTimer.singleShot(190, close)
        else:
            for page in pages:
                page.runJavaScript(for_host(message))

    def keep_click_through() -> None:
        """If one of these windows took the mouse, no click would work on the PC any more.

        If it cannot be put right, the process ends.
        """
        for view in views:
            if controls.keep_click_through(win.user32, int(view.winId())) not in ("", "wieder"):
                report({"art": "fehler", "text": "nicht durchklickbar"})
                view.hide()
                os._exit(4)

    if on_windows:
        timer = QTimer()
        timer.timeout.connect(keep_click_through)
        timer.start(120)

    messages = Messages()
    messages.arrived.connect(take)
    messages.ended.connect(close)

    def read_input() -> None:
        for line in sys.stdin:
            messages.arrived.emit(line)
        messages.ended.emit()
        time.sleep(1.5)
        os._exit(0)  # Qt can hang while clearing up

    threading.Thread(target=read_input, daemon=True).start()
    code = app.exec()
    sys.stdout.flush()
    os._exit(code)


def _pid_of(win: Any, hwnd: int) -> int:
    pid = win.DWORD(0)
    win.user32.GetWindowThreadProcessId(hwnd, win.ctypes.byref(pid))
    return int(pid.value)


if __name__ == "__main__":
    print(json.dumps({"art": "pid", "pid": os.getpid()}), flush=True)
    sys.exit(main())
