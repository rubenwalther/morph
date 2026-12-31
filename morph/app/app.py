"""Morph as a Windows app: a tray icon, a menu and a window (app_window.py) instead of PowerShell.

The app starts the actual program (`python -m morph start`) as a child process without a console
window, passes menu commands on as lines of text to its standard input (as if typed into the
console) and shows its output in the window under "Protokoll". The window is only loaded when it is
needed or when Morph is ready, so starting never waits for it. If it cannot be opened (Qt WebEngine
is missing or crashes), the menu offers everything necessary.

  uv run python -m morph.app                 start the app
  uv run python -m morph.app verknuepfung    create shortcuts on the desktop and in the start
  menu

Everything above the Qt part is plain logic and testable without Qt.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..common import configuration as config
from ..common import naming, settings_catalog
from ..common.texts import TEXTS, T, translate
from ..common.texts import set_language as set_language
from . import app_link, app_window
from .installation import EXIT_REASON, EXIT_SETUP

if TYPE_CHECKING:
    from collections.abc import Mapping

    from PySide6.QtGui import QAction, QIcon, QImage

CREATE_NO_WINDOW = 0x08000000
NAME = "Morph"
SURVIVED_MS = 8000  # once the window has been up this long, it is not taking the app down with it
SUCCESSOR = "nachfolger"  # how a new version starts its app next to the old one (switch_app)
# how long the new app may take to report; how long it then waits for the old one to close
SWITCH_S, CLOSING_S = 45.0, 15.0
# if the main program has not introduced itself this long after "Ready", it does not know the
# messages of the window
INTRODUCTION_MS = 4000
# former names of our shortcuts: new ones replace them instead of appearing next to them
FORMER_NAMES: tuple[str, ...] = ("Dirigent",)

# -- Menu commands: sentences understood as fixed commands, from the list of all settings ---------
SUBMENUS = settings_catalog.submenus()
MODELS, WAYS, ACCOUNTS, LISTENING, VIDEO, APPEARANCE, SCREENS, CARDS, NUMBER_WORDS, PERSISTENT = (
    entries for _, entries in SUBMENUS
)
EMERGENCY_STOP = "stopp"
# shuts down cleanly (Claude processes, helpers, stage) instead of being killed
QUIT = "Morph beenden"
SELF_TEST = "Prüf dich"  # the self-test (self_test.py)
EXIT_MORPH, EXIT_ALL = 10, 11  # as in core/exit_codes.py: "Morph beenden" and "Alles beenden"
EXIT_RESTART = 14  # "Starte dich neu"
# EXIT_SETUP (12, installation.py): the key or Claude Code is missing; the app shows a dialog
# instead of restarting

# -- State, derived from the output of the main program -------------------------------------------
STATE_COLORS = {
    "ruht": "#3FE3CC",
    "hoert": "#4DA3FF",
    "denkt": "#4DA3FF",
    "karte": "#FFB23F",
    "fehler": "#FF4B5C",
    "gestoppt": "#FF4B5C",
    "aus": "#6B7480",
}
# The console follows [ohr] sprache: lines and keywords are German or English (texts, "kon.")
ERROR_LINE = re.compile(
    r"Traceback|^\s*Fehler\b|^Fehler:|Error\b|Exception\b|^\s*!\s|^Einstellungen:|^Settings:|"
    r"nicht bestanden"
    r"|^Step \S+ failed",
    re.I,
)
READY = ("Bereit.", "Ready.")


def line_kind(line: str) -> str:
    """'fehler', 'hinweis' or 'normal': the colour in the log."""
    stripped = line.rstrip()
    if re.match(
        r"\s*\[(fehler|grenze|abgelehnt|gestoppt|error|limit|refused|stopped)\b", stripped
    ) or ERROR_LINE.search(stripped):
        return "fehler"
    if stripped.lstrip().startswith(("·", ">", "---", "(getippt)")):
        return "hinweis"
    return "normal"


def state_from_line(line: str) -> str | None:
    """The state that follows from a line of output, or None if it does not change anything."""
    stripped = line.strip()
    if stripped.startswith(READY):
        return "ruht"
    if stripped.startswith(">"):
        return "denkt"
    if match := re.match(r"\[(\w+)", stripped):
        return {
            "fertig": "ruht",
            "fest": "ruht",
            "gestoppt": "gestoppt",
            "done": "ruht",
            "command": "ruht",
            "stopped": "gestoppt",
        }.get(match[1], "fehler")
    # a card is open
    if stripped.startswith(("? Karte", "? Card")) or (
        "art=fragen" in stripped and "pfoertner" in stripped
    ):
        return "karte"
    if "freigabe_antwort" in stripped:
        return "denkt"
    if stripped.startswith(("Traceback", "Fehler:", "Error:")):
        return "fehler"
    return None


# -- Child process and commands -------------------------------------------------------------------
def ending_for(code: object) -> str | None:
    """Did Morph end on purpose?

    'dirigent' (the app stays), 'alles' (the app closes too), 'einrichten' (key or Claude Code
    missing), 'grund' (cannot run here: microphone blocked, administrator; no restart, the log says
    why), 'neu' ("Starte dich neu"), 'fassung' (fetch a new version first) or None (crash or
    anything else: restart as usual).
    """
    if not isinstance(code, int):
        return None
    return {
        EXIT_MORPH: "dirigent",
        EXIT_ALL: "alles",
        EXIT_SETUP: "einrichten",
        EXIT_REASON: "grund",
        EXIT_RESTART: "neu",
    }.get(code)


def next_step(code: object, was_requested: bool, restarts: int, setups: int = 0) -> str:
    """What the app does when the main program ends: 'app_zu' ("Alles beenden"), 'aus' (on purpose,
    no restart), 'einrichten' (code 12: show the dialog, never restart; after two dialogs without
    "Ready" only 'aus'), 'neustart' (crash, once by itself), 'fehler' (crash, already restarted
    once), 'neu' or 'fassung' (the user asked for it).
    """
    ending = ending_for(code)
    if ending in ("neu", "fassung") and not was_requested:
        return ending
    if ending == "alles":
        return "app_zu"
    if ending == "einrichten":
        return "einrichten" if setups < 2 else "aus"
    if was_requested or ending is not None:
        return "aus"
    return "neustart" if restarts < 1 else "fehler"


class DialogPrompts:
    """The questions of installation.run_setup as dialogs of the app (Qt).

    All Qt functions are passed in, so the flow can be tested without PySide6: choose(title,
    question, options) -> (text, ok), ask_secret(title, question) -> (text, ok) with hidden text,
    notify(title, text). Messages also go to the log and are collected into one notice at the end.
    """

    def __init__(
        self,
        choose: Callable[[str, str, list[str]], tuple[str, bool]],
        ask_secret: Callable[[str, str], tuple[str, bool]],
        notify: Callable[[str, str], object],
        log: Callable[[str], object] | None = None,
    ) -> None:
        self._choose, self._ask_secret, self._notify, self._log = (
            choose,
            ask_secret,
            notify,
            log or (lambda text: None),
        )
        self.messages: list[str] = []

    def say(self, text: str) -> None:
        self.messages.append(text)
        self._log(text)

    def choose(self, question: str, options: list[str]) -> str | None:
        heading = "\n".join([*self.messages, question]) if self.messages else question
        self.messages = []
        text, ok = self._choose(T("kon.ein.titel"), heading, list(options))
        if not ok or text not in options:
            return None
        return str(options.index(text) + 1)

    def ask_secret(self, question: str) -> str | None:
        # "That does not look like a key" right here, not only at the end
        heading = "\n\n".join([*self.messages, question])
        self.messages = []
        text, ok = self._ask_secret(T("kon.ein.titel"), heading)
        return text if ok else None

    def ask(self, text: str) -> str | None:  # not needed in the dialog
        return None

    def show_messages(self) -> None:
        """Shows the collected messages (instructions, confirmation) in one notice."""
        if self.messages:
            self._notify(T("kon.ein.titel"), "\n\n".join(self.messages))
            self.messages = []


def preselected_index(options: list[str]) -> int:
    """The preselected row: Claude Code if it is installed on this PC, otherwise the first."""
    return next(
        (index for index, option in enumerate(options) if option.endswith(T("kon.ein.2_da"))), 0
    )


def run_setup_dialog(
    prompts: DialogPrompts,
    values: dict,
    read: Callable[[str], str | None] | None = None,
    store: Callable[[str, str], object] | None = None,
    claude: Callable[[], Any] | None = None,
) -> str | None:
    """The dialog after code 12: the same choice as in the console (installation.run_setup).

    Returns the way the app starts Morph with now, or None (nothing set up: stay off).
    """
    from . import installation

    # None (opened from the menu, nothing missing): no reason given
    reason = installation.missing_setup(values, read or installation.read_key, claude)
    brain = values.get("gehirn")
    model = str((brain if isinstance(brain, dict) else {}).get("lokal_modell") or "qwen2.5vl:3b")
    way = installation.run_setup(
        prompts,
        reason,
        store=store or installation.store_key,
        claude=claude,
        model=model,
        name=installation.key_name(values),
    )
    prompts.show_messages()
    return way


def set_up_way(
    prompts: DialogPrompts,
    way: str,
    values: dict,
    save: Callable[..., object] | None = None,
    store: Callable[[str, str], object] | None = None,
    claude: Callable[[], Any] | None = None,
) -> bool:
    """A single way: the key, Claude Code or Ollama, with the same questions as at the first start.

    save: what to do with the way; by default it is written to the file.
    """
    from . import installation

    save = save or installation.save_way
    if way == "api":
        return installation.set_up_api(
            prompts, store or installation.store_key, save, installation.key_name(values)
        )
    if way == "abo":
        return installation.set_up_subscription(prompts, claude, save)
    return installation.set_up_local(
        prompts, save, str(_section(values, "gehirn").get("lokal_modell") or "")
    )


def child_command(debug: bool, python: str = sys.executable) -> list[str]:
    return [python, "-m", "morph", "start"] + (["--debug"] if debug else [])


def child_environment(base: dict | None = None) -> dict:
    """UTF-8 and unbuffered output, so that every line arrives at once and with umlauts."""
    env = dict(os.environ if base is None else base)
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"})
    return env


def popup_at_cursor(
    menu: Any, position: Any, bring_to_front: Callable[[int], object] | None = None
) -> None:
    """Opens the menu while no window of the app is in front.

    It first takes the foreground, as Qt does itself for the tray icon: Windows tells a menu in the
    background nothing about clicks next to it and does not send it Escape, so it would stay open.
    If Windows refuses, the menu opens anyway.
    """
    if bring_to_front is None and sys.platform == "win32":
        from ..desktop.windows import bring_to_front
    if bring_to_front is not None:
        with contextlib.suppress(OSError):
            bring_to_front(int(menu.winId()))
    menu.popup(position)


# What the app loads at the start and keeps. The sentences (texts.py) are left out on purpose: they
# change with every version, and only their wording would be outdated.
LOADED_FILES = (
    "app/app.py",
    "app/app_window.py",
    "app/window_colour.py",
    "app/app_link.py",
    "common/settings_catalog.py",
    "common/configuration.py",
    "common/naming.py",
    "app/installation.py",
)


def installed_version() -> str:
    """Tells whether the running app is still the one in the folder: a new version only restarts the
    main program, never the app itself. The page is included because it is read from disk on
    every load and would otherwise talk to an app that does not know it.
    """
    folder, digest = config.PACKAGE, hashlib.sha256()
    try:
        for file in [
            *(folder / name for name in LOADED_FILES),
            *sorted(path for path in (folder / "web" / "app").iterdir() if path.is_file()),
        ]:
            digest.update(file.read_bytes())
        return digest.hexdigest()[:16]
    except OSError:
        return ""


# -- A new version replaces the app as well -------------------------------------------------------
# After an update only the main program used to restart; the app had to be quit and reopened by
# hand. Now the new main program notices at the start that the app is outdated and starts the new
# one next to it. Only once that one has reported (by writing a note) does the main program remove
# the note and end with "Alles beenden", which every old app understands. When the old app is gone
# the new one takes over. If the new one does not come up, everything stays as it was. NEVER RUN ON
# WINDOWS YET.
def must_switch(environment: Mapping[str, str], version_here: str) -> bool:
    """Is the app in the tray one that does not belong to this folder?

    version_here: installed_version(). DIRIGENT_APP_FUER: already switched for exactly this version,
    so never again.
    """
    return (
        bool(version_here)
        and environment.get("DIRIGENT_APP_PID", "").isdigit()
        and version_here
        not in (environment.get("DIRIGENT_APP_FASSUNG"), environment.get("DIRIGENT_APP_FUER"))
    )


def _launch_app(command: list[str]) -> subprocess.Popen:
    """Detached: it outlives this program and the old app.

    If Windows does not allow that (OSError), it would close together with the old one, so rather
    not at all.
    """
    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("DIRIGENT_APP_")
    }
    return subprocess.Popen(
        command,
        cwd=str(config.ROOT),
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        # 0x01000000: CREATE_BREAKAWAY_FROM_JOB
        **(
            {"creationflags": CREATE_NO_WINDOW | 0x01000000}
            if sys.platform == "win32"
            else {"start_new_session": True}
        ),
    )


def switch_app(
    data_folder: Path,
    old_pid: str,
    version_here: str,
    launch: Callable[[list[str]], Any] = _launch_app,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], object] = time.sleep,
) -> bool:
    """Called by the main program before it loads anything.

    True: the new app is ready and only waits for the old one to close. False: it did not come up,
    carry on with the old one.
    """
    note, refusal = data_folder / f"app_neu_{os.getpid()}.txt", data_folder / "app_nein.txt"
    try:
        # it already failed for this version: do not wait again at every start
        if refusal.is_file() and refusal.read_text(encoding="utf-8") == version_here:
            return False
        note.unlink(missing_ok=True)
        successor = launch(
            [sys.executable, "-m", "morph.app", SUCCESSOR, str(note), old_pid, version_here]
        )
    except OSError:
        return False
    deadline = clock() + SWITCH_S
    while clock() < deadline and successor.poll() is None:
        try:
            note.unlink()
            return True
        except OSError:  # not there yet, or a virus scanner is reading it
            sleep(0.1)
    try:
        if successor.poll() is None:
            successor.kill()
            successor.wait(5)
        # only when it is certainly gone: to the new app, a removed note means "your turn"
        note.unlink(missing_ok=True)
        refusal.write_text(version_here, encoding="utf-8")
    except (OSError, subprocess.TimeoutExpired):
        pass
    return False


def successor_step(has_note: bool, is_old_alive: bool, waiting_s: float, note_gone_s: float) -> str:
    """What the new app should do now: "warte" (wait), "los" (go) or "geh" (leave, nobody called
    it). note_gone_s: how long the note has been gone.
    """
    if has_note:
        return "geh" if waiting_s > SWITCH_S + CLOSING_S else "warte"
    return "warte" if is_old_alive and note_gone_s < CLOSING_S else "los"


def is_running(pid: int) -> bool:
    if sys.platform == "win32":
        from ..desktop.windows import is_running

        return is_running(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        pass
    return True


def find_uv(name: str = "uv") -> str:
    """uv or uvw: from the PATH, otherwise the default location of the installer."""
    path = shutil.which(name)
    if path:
        return path
    return str(
        Path.home() / ".local" / "bin" / (name + (".exe" if sys.platform == "win32" else ""))
    )


def launcher() -> str:
    """What the shortcut starts: uvw (no console window); if it is missing (older uv, other
    installer), uv with a console window. Never a path that does not exist: that would be a dead
    shortcut.
    """
    for name in ("uvw", "uv"):
        path = find_uv(name)
        sibling = Path(shutil.which("uv") or "uv").with_name(Path(path).name)
        for candidate in (path, str(sibling)):
            if shutil.which(candidate) or Path(candidate).is_file():
                return candidate
    raise OSError("uv nicht gefunden (https://docs.astral.sh/uv/)")


def has_gpu_packages() -> bool:
    """Are the NVIDIA packages installed? Then uv sync has to keep them."""
    return importlib.util.find_spec("nvidia") is not None


def installed_extras() -> list[str]:
    """Which extras are installed? uv sync would remove them if they were not named."""
    extras = ["gpu"] if has_gpu_packages() else []
    with contextlib.suppress(ImportError, ValueError):
        if importlib.util.find_spec("google.genai") is not None:
            extras.append("gemini")
    return extras


def sync_command(uv: str, extras: Any) -> list[str]:
    return [uv, "sync"] + [part for extra in extras for part in ("--extra", extra)]


# -- Status in the menu, always read from einstellungen.toml: voice, Claude and menu write to it --
WAY_NAMES = {"api": "API", "abo": "Abo", "lokal": "lokal"}


def read_settings(root: Path | None = None) -> dict:
    """einstellungen.toml with the private additions, as the main program reads it at the start, but
    lenient: whatever is missing or broken stays empty, because the menu always has to open.
    """
    return config.read_leniently(root)


def _section(values: dict, name: str) -> dict:
    section = values.get(name)
    return section if isinstance(section, dict) else {}


def _model_name(model: object) -> str:
    """ "claude-opus-5-5" -> "opus55", "claude-haiku-5-5" -> "haiku"; anything unknown stays as it
    is.
    """
    lowered = str(model or "").lower()
    if opus := re.search(r"opus-5-([56])", lowered):
        return "opus5" + opus[1]
    return next(
        (name for name in (entry.split()[0].lower() for entry in MODELS) if name in lowered),
        lowered,
    )


def status_text(values: dict, is_running: bool) -> str:
    """The top line of the menu, for example "Läuft: Abo, Opus, privates Konto, hört auf Morph"."""
    brain, ear, stage = (
        _section(values, "gehirn"),
        _section(values, "ohr"),
        _section(values, "buehne"),
    )
    way = str(brain.get("weg") or "api")
    if way == "lokal":
        model = str(brain.get("lokal_modell") or "Ollama")
    else:
        model = {"opus55": "Opus 5.5", "opus56": "Opus 5.6"}.get(
            name := _model_name(brain.get("modell")), name.capitalize()
        ) or "?"
    account = str(brain.get("konto") or "privat")
    account = (
        "privates Konto"
        if account == "privat"
        else config.SECOND_ACCOUNT_NAME
        if account == config.SECOND_ACCOUNT
        else account
    )
    wake_word = naming.call_name(values)
    if ear.get("modus") == "immer":
        listening = "hört immer zu"
    elif ear.get("modus") == "frei":
        listening = "hört frei zu"
    elif ear.get("immer_zuhoeren") is False:
        listening = "nur mit Sprechtaste"
    else:
        listening = f"hört auf {wake_word}" if wake_word else "hört auf das Weckwort"
    screen = config.work_screen(values)
    where: list[str] = (
        []
        if screen == "maus"
        else [f"arbeitet auf Bildschirm {screen}"]
        if screen.isdigit()
        else [
            "arbeitet "
            + {"haupt": "auf dem Hauptbildschirm", "mitte": "in der Mitte"}.get(screen, screen)
        ]
    )
    parts = (
        [WAY_NAMES.get(way, way), model, account, listening]
        + (["Videomodus an"] if stage.get("videomodus") is True else [])
        + (["Persistent-Modus an"] if config.is_persistent(values) else [])
        + where
        + ([] if config.blocks_number_words(values) else ["Zahlwörter frei"])
    )
    return ("Läuft: " if is_running else "Aus, beim Start: ") + ", ".join(parts)


def checked_entries(values: dict) -> dict[str, str]:
    """Per submenu the entry that matches the current settings (check mark).

    The entries are parsed exactly like spoken sentences, so the check mark stays right even if the
    wording of an entry changes.
    """
    from ..language import understanding

    brain, ear, stage = (
        _section(values, "gehirn"),
        _section(values, "ohr"),
        _section(values, "buehne"),
    )
    current = {
        "modell": _model_name(brain.get("modell")),
        "weg": str(brain.get("weg") or "api"),
        "konto": str(brain.get("konto") or "privat"),
        "videomodus": "an" if stage.get("videomodus") is True else "aus",
        "aussehen": config.appearance(values),
        "persistent": "an" if config.is_persistent(values) else "aus",
        "karten": config.card_mode(values),
        "zahlwoerter": "an" if config.blocks_number_words(values) else "aus",
        "arbeitsschirm": config.work_screen(values),
    }
    checked: dict[str, str] = {}
    for title, commands in SUBMENUS:
        for text, sentence in commands.items():
            understood = understanding.understand(sentence, lambda name: False)
            if not understood.parts:
                continue
            if understood.kind == "ohr":
                matches = understood.parts[0] == (
                    ear.get("modus") if ear.get("modus") in ("immer", "frei") else "morph"
                )
            else:
                matches = current.get(understood.kind) == understood.parts[0]
            if matches:
                checked[title] = text
                break
    return checked


def localized_status(values: dict, is_running: bool) -> str:
    """status_text in the language of [ohr] sprache.

    The app is a process of its own and reads the language from einstellungen.toml whenever the menu
    opens; status_text itself stays German and is translated part by part (texts.translate).
    """
    text = status_text(values, is_running)
    if config.language(values) != "en":
        return text
    for prefix in ("Läuft: ", "Aus, beim Start: "):
        if text.startswith(prefix):
            parts = [translate(part, "en") for part in text[len(prefix) :].split(", ")]
            return translate(prefix, "en") + ", ".join(parts)
    return text


def menu_text(text: str, language: str) -> str:
    """A menu entry in the language of the app (written in German, English through texts.py)."""
    return translate(text, language) if language == "en" else text


def report_command(python: str = sys.executable, count: int = 3) -> list[str]:
    return [python, "-m", "morph", "bericht", str(count)]


# -- Shortcuts ------------------------------------------------------------------------------------
def shortcut_target(uvw: str, project: Path) -> tuple[str, str]:
    """(target, arguments) for the .lnk: uvw starts without a console window (see launcher)."""
    return uvw, f'run --project "{project}" python -m morph.app'


def ps_quote(value: str) -> str:
    r"""For PowerShell in single quotes: ' becomes ''.

    Typographic quotes also end a string there ("D:\\O\u2019Brien").
    """
    return "'" + re.sub("(['\u2018\u2019\u201a\u201b])", r"\1\1", str(value)) + "'"


def ps_create_shortcut(
    folder: str, target: str, arguments: str, working_folder: str, icon: str, name: str = NAME
) -> str:
    """PowerShell that creates a shortcut in a Windows folder (Desktop, Programs, Startup)."""
    if folder not in ("Desktop", "Programs", "Startup"):
        raise ValueError(folder)
    return (
        "$p = Join-Path ([Environment]::GetFolderPath("
        + ps_quote(folder)
        + ")) "
        + ps_quote(name + ".lnk")
        + "; "
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($p); "
        f"$s.TargetPath = {ps_quote(target)}; $s.Arguments = {ps_quote(arguments)}; "
        f"$s.WorkingDirectory = {ps_quote(working_folder)}; $s.IconLocation = "
        f"{ps_quote(icon + ',0')}; "
        f"$s.Description = {ps_quote('Morph: PC per Stimme')}; $s.Save(); "
        + (
            "if (Test-Path -LiteralPath $p) { " + ps_remove_former(folder) + "}; "
            if FORMER_NAMES
            else ""
        )
        + "Write-Output $p"
    )


def ps_former_shortcuts(folder: str) -> list[str]:
    """One condition per former name: is there a shortcut $a in this Windows folder that has the
    name and really starts this app?
    """
    return [
        "(($a = Join-Path ([Environment]::GetFolderPath("
        + ps_quote(folder)
        + ")) "
        + ps_quote(former + ".lnk")
        + ") -and (Test-Path -LiteralPath $a) -and "
        "((New-Object -ComObject WScript.Shell).CreateShortcut($a).Arguments -match "
        "'(dirigent|morph)\\.app'))"
        for former in FORMER_NAMES
    ]


def ps_remove_former(folder: str) -> str:
    return "".join(
        f"if ({condition}) {{ Remove-Item -LiteralPath $a; $alt = $true }}; "
        for condition in ps_former_shortcuts(folder)
    )


def ps_remove_shortcut(folder: str, name: str = NAME) -> str:
    """Removes only our own shortcut (Morph.lnk) from a Windows folder (Desktop, Programs,
    Startup).
    """
    if folder not in ("Desktop", "Programs", "Startup"):
        raise ValueError(folder)
    return (
        ps_remove_former(folder)
        + "$p = Join-Path ([Environment]::GetFolderPath("
        + ps_quote(folder)
        + ")) "
        + ps_quote(name + ".lnk")
        + "; "
        "if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p; Write-Output 'entfernt' } "
        + ("elseif ($alt) { Write-Output 'entfernt' } " if FORMER_NAMES else "")
        + "else { Write-Output 'war nicht da' }"
    )


def ps_disable_autostart(name: str = NAME) -> str:
    """Removes only our own shortcut from the startup folder."""
    return ps_remove_shortcut("Startup", name)


def ps_has_autostart(name: str = NAME) -> str:
    condition = (
        "Test-Path -LiteralPath (Join-Path ([Environment]::GetFolderPath('Startup')) "
        + ps_quote(name + ".lnk")
        + ")"
    )
    return (
        " -or ".join([f"({condition})", *ps_former_shortcuts("Startup")])
        if FORMER_NAMES
        else condition
    )


def powershell(script: str, timeout_s: int = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_s,
        creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
    )


# -- State of the app itself ----------------------------------------------------------------------
def read_app_state(file: Path) -> dict:
    try:
        state = json.loads(file.read_text(encoding="utf-8"))
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save_app_state(file: Path, **values: Any) -> None:
    """None removes the entry."""
    state = {
        name: value for name, value in (read_app_state(file) | values).items() if value is not None
    }
    temporary = file.with_suffix(".neu")
    temporary.write_text(json.dumps(state, indent=1), encoding="utf-8")
    temporary.replace(file)


# -- Qt from here on (only on Windows with PySide6) -----------------------------------------------
def draw_icon(size: int, color: str | None = None) -> QImage:
    """The Morph drop: graphite with a mint glow, a highlight at the top left, and a coloured dot
    for the state.
    """
    from PySide6.QtCore import QPointF, QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPen, QRadialGradient

    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    unit = size / 64.0  # drawn on 64 units
    drop = QPainterPath()
    drop.moveTo(32 * unit, 6 * unit)
    drop.cubicTo(44 * unit, 6 * unit, 57 * unit, 22 * unit, 57 * unit, 37 * unit)
    drop.cubicTo(57 * unit, 51 * unit, 46 * unit, 59 * unit, 32 * unit, 59 * unit)
    drop.cubicTo(18 * unit, 59 * unit, 7 * unit, 51 * unit, 7 * unit, 37 * unit)
    drop.cubicTo(7 * unit, 22 * unit, 20 * unit, 6 * unit, 32 * unit, 6 * unit)
    body = QRadialGradient(QPointF(24 * unit, 22 * unit), 40 * unit)
    body.setColorAt(0, QColor("#232A34"))
    body.setColorAt(1, QColor("#0D1015"))
    painter.fillPath(drop, QBrush(body))
    light = QRadialGradient(QPointF(32 * unit, 46 * unit), 18 * unit)  # the mint glow inside
    light.setColorAt(0, QColor(63, 227, 204, 230))
    light.setColorAt(0.55, QColor(63, 227, 204, 90))
    light.setColorAt(1, QColor(63, 227, 204, 0))
    painter.save()
    painter.setClipPath(drop)
    painter.fillRect(QRectF(0, 0, size, size), QBrush(light))
    painter.restore()
    # a thin rim, so that it stays visible on white
    painter.setPen(QPen(QColor(143, 216, 255, 150), max(1.0, 1.6 * unit)))
    painter.drawPath(drop)
    shine = QPainterPath()  # highlight at the top left
    shine.moveTo(17 * unit, 27 * unit)
    shine.cubicTo(19 * unit, 17 * unit, 26 * unit, 11 * unit, 33 * unit, 10 * unit)
    painter.setPen(
        QPen(
            QColor(255, 255, 255, 210),
            max(1.2, 2.4 * unit),
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
        )
    )
    painter.drawPath(shine)
    if color:
        radius = max(3.5, 9 * unit)
        center = QPointF(size - radius - max(0.5, unit), size - radius - max(0.5, unit))
        painter.setPen(QPen(QColor("#0D1015"), max(1.0, 1.8 * unit)))
        painter.setBrush(QColor(color))
        painter.drawEllipse(center, radius, radius)
    painter.end()
    return image


def app_icon(color: str | None = None) -> QIcon:
    from PySide6.QtGui import QIcon, QPixmap

    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 256):
        icon.addPixmap(QPixmap.fromImage(draw_icon(size, color)))
    return icon


def write_ico(target: Path) -> Path:
    """The icon as .ico in several sizes, for the shortcut."""
    from PIL import Image

    png = target.with_suffix(".png")
    draw_icon(256).save(str(png))
    Image.open(png).save(
        target,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return target


def create_shortcuts(autostart: bool = False) -> list[str]:
    """Desktop and start menu, on request also autostart. Returns the paths created."""
    from PySide6.QtGui import QGuiApplication

    QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    ico = write_ico(config.data_folder() / "dirigent.ico")
    target, arguments = shortcut_target(launcher(), config.ROOT)
    paths = []
    # if it already starts with Windows, only under its former name, move that along too
    if FORMER_NAMES and not autostart:
        autostart = (
            powershell(" -or ".join(ps_former_shortcuts("Startup"))).stdout.strip().lower()
            == "true"
        )
    for folder in ("Desktop", "Programs") + (("Startup",) if autostart else ()):
        result = powershell(
            ps_create_shortcut(folder, target, arguments, str(config.ROOT), str(ico))
        )
        if result.returncode != 0:
            raise OSError(f"Verknüpfung in {folder} scheiterte: {result.stderr.strip()[:300]}")
        paths.append(result.stdout.strip())
    return paths


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    settings = read_settings()
    # log and notifications of the app in the language of [ohr] sprache
    set_language(config.language(settings))
    naming.apply(settings)
    if argv[:1] == ["verknuepfung"]:
        for path in create_shortcuts("--autostart" in argv):
            print(T("kon.app.angelegt", pfad=path))
        print(T("kon.app.symbol"))
        return 0

    from PySide6.QtCore import QObject, Qt, QTimer, Signal
    from PySide6.QtGui import QAction, QCursor
    from PySide6.QtNetwork import QLocalServer, QLocalSocket
    from PySide6.QtWidgets import (
        QApplication,
        QInputDialog,
        QLineEdit,
        QMenu,
        QMessageBox,
        QSystemTrayIcon,
    )

    own_version = installed_version()  # now, because a new version may be in the folder later
    # switch_app()
    note, old_pid, switched_for = (
        (Path(argv[1]), int(argv[2]), argv[3])
        if argv[:1] == [SUCCESSOR] and len(argv) == 4 and argv[2].isdigit()
        else (None, 0, "")
    )
    # every message of the main program starts with this, so nothing Claude writes there can pass as
    # one (app_link.py)
    token = secrets.token_hex(8)
    # otherwise the window (Qt WebEngine) could not be opened later
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName(NAME)

    # Only one app at a time: a second one asks the first to show its window and ends
    probe = QLocalSocket()
    if note is None:  # the successor waits until the old one is gone
        probe.connectToServer("dirigent-app")
    if note is None and probe.waitForConnected(300):
        probe.write(b"zeigen")
        probe.waitForBytesWritten(300)
        return 0
    single_server = QLocalServer()

    def claim_single_instance() -> None:
        QLocalServer.removeServer("dirigent-app")
        single_server.listen("dirigent-app")

    if note is None:
        claim_single_instance()

    data_folder = config.data_folder()
    state_file = data_folder / "app.json"
    from ..overlay.stage import crash_trace

    if note is None:
        # since the window (Qt WebEngine) runs in here, it can take the app down with it
        crash_trace("absturz_app.txt")

    class Signals(QObject):
        line = Signal(str)
        exited = Signal(object)  # (process, code): only the end of the current process counts
        call = Signal(object)  # runs something in the Qt thread, called from background threads

    class TrayApp(QObject):
        def __init__(self) -> None:
            super().__init__()
            self.signals = Signals()
            self.signals.line.connect(self._on_line)
            self.signals.exited.connect(self._on_exit)
            self.signals.call.connect(lambda action: action())
            self.mediator = app_window.Mediator(
                self.send_message,
                self._here,
                read_settings,
                QTimer.singleShot,
                lambda: naming.call_name(read_settings()),
            )
            # app_window.build_window, on first use; False: it does not work here, the menu offers
            # everything necessary
            self.window: Any = None
            self._was_ready = False
            self._shown_identity: tuple | None = None
            # if this is still set at the start, the app died last time while the window was opening
            # (_build_window)
            self._window_crashed_app = bool(read_app_state(state_file).get("fenster_laedt"))
            # does the main program know the messages of the window? None: it has not introduced
            # itself yet (send_message)
            self._core_understands: bool | None = None
            self._waiting: list[str] = []
            self.child: Any = None  # subprocess.Popen, with stop_requested
            self.restarts = 0
            # dialogs after code 12 since the last "Ready": two at most, then stay off
            self.setups = 0
            self._announce_result = False
            self._is_setup_open = False
            self.last_error = ""
            self.debug = bool(read_app_state(state_file).get("debug"))
            self.tray = QSystemTrayIcon(app_icon(STATE_COLORS["aus"]))
            self.tray.setToolTip(self._name())
            self.tray.activated.connect(self._on_tray_click)
            self.tray.messageClicked.connect(
                lambda: (
                    popup_at_cursor(self.menu, QCursor.pos())
                    if self._only_on_request()
                    else self.open_window()
                )
            )
            self.menu: QMenu = self._build_menu()
            self.tray.setContextMenu(self.menu)
            self.tray.show()
            single_server.newConnection.connect(self._on_second_app)

        def _on_second_app(self) -> None:
            single_server.nextPendingConnection()
            self.open_window()

        def reload_state(self) -> None:
            """The old app is gone and has written down what it knew: only now is it right."""
            self._window_crashed_app = bool(read_app_state(state_file).get("fenster_laedt"))
            self._show_fallback_entries(self._window_crashed_app)

        # -- Menu ---------------------------------------------------------------------------------
        def _build_menu(self) -> QMenu:
            menu = QMenu()

            # (entry or submenu, German text): relabelled when the language changes
            self._labelled: list = []
            self._language = ""
            # what the window shows better: only in the menu when the window does not open
            self._fallback_entries: list = []

            def add_entry(
                parent: Any, text: str, on_click: Callable[[], object], is_fallback: bool = False
            ) -> QAction:
                action = QAction(text, parent)
                action.triggered.connect(lambda _=False: on_click())
                parent.addAction(action)
                self._labelled.append((action, text))
                if is_fallback:
                    self._fallback_entries.append(action)
                return action

            # not clickable; updated whenever the menu opens (_refresh_menu)
            self.status_action = QAction(T("kon.app.stand_lesen"), menu)
            self.status_action.setEnabled(False)
            menu.addAction(self.status_action)
            menu.addSeparator()
            self.open_actions = [
                add_entry(menu, "Fenster öffnen", self.open_window),
                add_entry(menu, "Einstellungen", lambda: self.open_window("einstellungen")),
            ]
            add_entry(menu, "Eintippen …", self.type_command, is_fallback=True)
            menu.addSeparator()
            self.start_action = add_entry(menu, "Starten", self.start_by_user)
            add_entry(menu, "Anhalten (Notstopp)", lambda: self.send_command(EMERGENCY_STOP))
            add_entry(menu, "Neu starten", self.restart)
            self.stop_action = add_entry(menu, "Ausschalten", self.stop)
            menu.addSeparator()
            add_entry(menu, "Protokoll zeigen", lambda: self.open_window("protokoll"))
            add_entry(menu, "Bericht (letzte 3 Aufträge)", self.show_report, is_fallback=True)
            add_entry(menu, "Prüf dich (rund eine Minute)", lambda: self.send_command(SELF_TEST))
            add_entry(
                menu,
                "Andere Stimmen anhören",
                lambda: self.send_command("Lass mich andere Stimmen hören"),
                is_fallback=True,
            )
            self.debug_action = add_entry(menu, "Debug-Modus", self.toggle_debug)
            self.debug_action.setCheckable(True)
            self.debug_action.setChecked(self.debug)
            menu.addSeparator()
            self.submenu_actions: dict[str, dict[str, QAction]] = {}
            for title, commands in SUBMENUS:
                submenu = menu.addMenu(title)
                self._fallback_entries.append(submenu.menuAction())
                self._labelled.append((submenu, title))
                self.submenu_actions[title] = {}
                for text, sentence in commands.items():
                    action = add_entry(submenu, text, partial(self.send_command, sentence))
                    # check mark on the active entry, set in _refresh_menu
                    action.setCheckable(True)
                    self.submenu_actions[title][text] = action
            menu.addSeparator()
            add_entry(menu, "Einrichten …", self.set_up)
            self.autostart_action = add_entry(
                menu,
                "Mit Windows starten",
                lambda: self.set_autostart(self.autostart_action.isChecked()),
                is_fallback=True,
            )
            self.autostart_action.setCheckable(True)
            menu.aboutToShow.connect(self._refresh_menu)
            menu.addSeparator()
            add_entry(menu, "Alles beenden", self.quit)
            self._show_fallback_entries(self._window_crashed_app)
            self._apply_language(config.language(read_settings()))
            return menu

        def _show_fallback_entries(self, is_on: bool) -> None:
            """The menu is short while the window shows the same things better.

            If the window does not open, everything is listed again.
            """
            for action in self._fallback_entries:
                action.setVisible(is_on)
            for action in self.open_actions:
                # if it took the app down last time, trying again is still allowed
                action.setVisible(not is_on or self._window_crashed_app)

        def _apply_language(self, language: str) -> None:
            """All entries in the language of [ohr] sprache."""
            if language == self._language:
                return
            self._language = language
            set_language(language)  # also for T() in the log and the dialogs
            for item, text in self._labelled:
                (item.setTitle if isinstance(item, QMenu) else item.setText)(
                    menu_text(text, language)
                )

        def _refresh_menu(self) -> None:
            is_running = self.child is not None and self.child.poll() is None
            self.start_action.setEnabled(not is_running)
            self.stop_action.setEnabled(is_running)
            # Status and check marks come fresh from einstellungen.toml, so they are right after
            # changes by voice or by Claude
            values = read_settings()
            naming.apply(values)  # a new name applies here too
            self._apply_language(config.language(values))
            self.status_action.setText(localized_status(values, is_running))
            checked = checked_entries(values)
            screens, where = (
                app_link.screens_here(),
                {
                    choice.name[0]: choice.value
                    for choice in settings_catalog.SETTINGS_BY_ID["augen.bildschirm"].choices
                },
            )
            for title, entries in self.submenu_actions.items():
                for text, action in entries.items():
                    action.setChecked(checked.get(title) == text)
                    if title == "Bildschirm":  # do not offer an upper screen where there is none
                        action.setVisible(
                            settings_catalog.is_screen_here(str(where[text]), screens)
                            or action.isChecked()
                        )

        def _on_settings_changed(self) -> None:
            """Applies a new name or language to the menu, title and notifications of the app."""
            current = tuple(
                self.mediator.values.get(setting_id)
                for setting_id in ("name", "sprache", "anrede", "buehne.schrift")
            )
            if current != self._shown_identity:
                self._shown_identity = current
                values = read_settings()
                naming.apply(values)
                self._apply_language(config.language(values))
                self.tray.setToolTip(self._name())
                if self.window:
                    self.window.setWindowTitle(self._title())
                    self.window.fit_to_page(self.mediator.page)  # the font size

        def _on_tray_click(self, reason: Any) -> None:
            if reason in (
                QSystemTrayIcon.ActivationReason.DoubleClick,
                QSystemTrayIcon.ActivationReason.Trigger,
            ):
                self.open_window()

        # -- The window ---------------------------------------------------------------------------
        def log(self, line: str, kind: str | None = None) -> None:
            """Adds a line to the log, which also grows while the window has never been open."""
            self.mediator.add_line(line, kind or line_kind(line))

        def _title(self) -> str:
            """The title with the log in it also tells a main program that was not started by this
            app what it is looking at, so that it blacks it out.
            """
            return T("kon.app.titel") if self.mediator.page == "protokoll" else self._name()

        def _build_window(self) -> bool:
            """Builds the window, still invisible. False: it does not work here."""
            if self.window is None:
                # if Qt WebEngine takes the app down now, this is still there at the next start
                self._save(fenster_laedt="laedt")
                QTimer.singleShot(SURVIVED_MS, self._on_window_survived)
                try:
                    self.window = app_window.build_window(
                        self.mediator,
                        self._title,
                        app_icon(),
                        self._on_page_failed,
                        lambda: self._remember_window(False),
                    )
                except Exception as error:  # Qt WebEngine is missing or does not start
                    self._on_page_failed(repr(error)[:160])
                else:
                    self._query_autostart()
            return bool(self.window)

        def _on_window_survived(self) -> None:
            """A while after building: if the page is running, the window may open by itself again
            at the next start.
            """
            if self.window and not self.mediator.is_ready:  # still loading
                QTimer.singleShot(SURVIVED_MS, self._on_window_survived)
            elif self.window:
                self._save(fenster_laedt=None)
                self._window_crashed_app = False
                self._show_fallback_entries(False)

        def _only_on_request(self) -> bool:
            """The window took the app down last time and has not been open since: only open it when
            the user does so.
            """
            return self._window_crashed_app and self.window is None

        def _on_page_failed(self, reason: str) -> None:
            # it did not open, but the app is alive
            self.window, self._window_crashed_app = False, False
            self._save(fenster_laedt=None)
            self._show_fallback_entries(True)
            self.log(T("kon.app.seite_fehlt", fehler=reason), "fehler")
            self.tray.showMessage(
                self._name(),
                T("kon.app.seite_fehlt_kurz"),
                QSystemTrayIcon.MessageIcon.Warning,
                8000,
            )
            self._query_autostart()

        def open_window(self, page: str = "", quietly: bool = False) -> None:
            """Shows the window, on this page or where it was.

            quietly: without taking the keyboard from the program in front. If it does not open, the
            replacement is shown.
            """
            needs_replacement = self._only_on_request() and (quietly or page == "protokoll")
            if page and self.window is None and not needs_replacement:
                # before loading, so that the page starts there and not on the start page
                self.mediator.show(page)
            if needs_replacement or not self._build_window():
                if page == "protokoll":
                    self._show_log_box()
                elif not quietly:
                    popup_at_cursor(self.menu, QCursor.pos())
                return
            if page and (page != self.mediator.page or not self.mediator.is_ready):
                self.mediator.show(page)
            self.window.present(quietly)
            if not quietly:
                self._remember_window(True)

        def _remember_window(self, is_open: bool) -> None:
            """If the user closes the window it stays closed at the next start; if they open it, it
            opens again.
            """
            if read_app_state(state_file).get("fenster", True) != is_open:
                self._save(fenster=is_open)

        def _save(self, **values: Any) -> None:
            with contextlib.suppress(OSError):
                save_app_state(state_file, **values)

        def _show_log_box(self) -> None:
            box = QMessageBox(
                QMessageBox.Icon.Information, T("kon.app.titel"), T("kon.app.protokoll_kurz")
            )
            box.setDetailedText(self.mediator.log_text(limit=400))
            box.exec()

        def _show_log_page(self) -> bool:
            """Shows the log because something is about to appear in it.

            False: without the window it would be a message box, and nothing would happen until it
            is dismissed.
            """
            if self._only_on_request() or not self._build_window():
                return False
            self.open_window("protokoll")
            return True

        def _here(self, what: str, message: dict) -> None:
            """What happened on the page and the app handles itself."""
            window = self.window
            if what == "seite":
                window.setWindowTitle(self._title())
                window.fit_to_page(message["seite"])
            elif what == "einschalten":
                self.start_by_user()
            elif what == "neustart":
                self.restart()
            elif what == "autostart":
                self.set_autostart(message["an"])
            elif what == "verbinden":
                # not from inside the message: a dialog would block the page
                QTimer.singleShot(0, lambda: self.connect_way(message["weg"]))
            elif what == "bericht":
                self.mediator.send_to_page("meldung", text=T("kon.app.bericht"))
                self.show_report()
            elif what == "protokoll_ordner":
                self._open_data_folder()
            elif what == "datei":
                self._open_settings_file()
            elif what == "kopieren":
                QApplication.clipboard().setText(self.mediator.log_text(message["nur"] == "fehler"))
                self.mediator.send_to_page("meldung", text=T("kon.app.kopiert"))
            elif what == "vorfuehrung":
                self._make_room(message)
            elif what in ("klein", "gross", "zu", "ziehen"):  # only with a title bar of our own
                {
                    "klein": window.showMinimized,
                    "gross": lambda: (
                        window.showNormal if window.isMaximized() else window.showMaximized
                    )(),
                    "zu": window.close,
                    "ziehen": lambda: window.windowHandle().startSystemMove(),
                }[what]()

        def _make_room(self, message: dict) -> None:
            """ "Preview" of an add-on: if the window is on the same screen it is minimized for that
            time and comes back by itself. If the user restores it earlier, that means "enough".
            NEVER RUN ON WINDOWS YET.
            """
            window, timer = self.window, getattr(self, "_room_timer", None)
            if message["id"]:
                if (
                    window
                    and window.isVisible()
                    and not window.isMinimized()
                    and (
                        message["schirm"] is None
                        or [window.screen().geometry().x(), window.screen().geometry().y()]
                        == message["schirm"]
                    )
                ):
                    window.showMinimized()
                    if timer is None:
                        timer = self._room_timer = QTimer(self)
                        timer.setInterval(300)
                        timer.timeout.connect(self._check_room)
                    timer.start()
                return
            if timer is not None and timer.isActive():
                timer.stop()
                if window and window.isMinimized():
                    window.present(quietly=True)

        def _check_room(self) -> None:
            window, id_ = self.window, self.mediator.running_addon
            if not window or not id_ or not window.isMinimized():
                self._room_timer.stop()
                if window and id_:
                    self.send_message(
                        "tu", {"was": "addon", "id": id_, "tat": "stopp", "regler": "", "wert": 0}
                    )

        def _open_data_folder(self) -> None:
            try:
                os.startfile(str(data_folder))  # noqa: S606, our own data folder
            except (AttributeError, OSError) as error:
                self.log(T("kon.fehler", fehler=error), "fehler")

        def _open_settings_file(self) -> None:
            """Opens the settings file that prevents the start or contains an invalid line.

            The page never says which one, and it always opens in the editor because Windows usually
            has no program for .toml.
            """
            if name := config.broken_file(include_wrong_lines=True):
                try:
                    subprocess.Popen(["notepad.exe", str(config.ROOT / name)])
                except OSError as error:
                    self.log(T("kon.fehler", fehler=error), "fehler")

        def _probe_window(self) -> None:
            """The self-test asks whether the window opens: load it, show it briefly if it is
            closed, and send one message there and back.
            """
            since, was_loaded = time.monotonic(), bool(self.window) and self.mediator.is_ready
            if self._only_on_request():  # otherwise the app could die in the middle of the test
                self.send_message(
                    "probe", {"ok": False, "ms": 0, "grund": T("kon.app.riss_mit_kurz")}
                )
                return
            self._build_window()

            def check() -> None:
                ms = round((time.monotonic() - since) * 1000)
                if self.mediator.is_ready:
                    was_closed = not self.window.isVisible()
                    if was_closed:
                        self.window.present()
                    # how long Windows takes to bring it to the front
                    QTimer.singleShot(600 if was_closed else 0, lambda: send_result(ms, was_closed))
                elif self.window is False:
                    last_error = next(
                        (
                            entry["text"]
                            for entry in reversed(self.mediator.lines)
                            if entry["klasse"] == "fehler"
                        ),
                        "-",
                    )
                    self.send_message("probe", {"ok": False, "ms": ms, "grund": last_error[:200]})
                elif ms < app_window.LOAD_TIMEOUT_S * 1000 + 2000:
                    self.window.wake()
                    QTimer.singleShot(100, check)

            def send_result(ms: int, was_closed: bool) -> None:
                if not (window := self.window):  # just crashed
                    self.send_message("probe", {"ok": False, "ms": ms, "grund": "-"})
                    return
                placement = {
                    "liegt": window.isMinimized() or window.isMaximized() or window.is_reachable(),
                    "vorn": not was_closed or window.isActiveWindow(),
                }
                if was_closed:
                    window.hide()
                    # only loaded for this check: free the memory again soon
                    window.idle_timer.start()
                window.page.runJavaScript(
                    "window.bereit === true",
                    0,
                    lambda ok: self.send_message(
                        "probe",
                        {
                            "ok": ok is True,
                            "ms": ms,
                            "schon_da": was_loaded,
                            "grund": "" if ok is True else "-",
                            **placement,
                        },
                    ),
                )

            check()

        # -- Child process ------------------------------------------------------------------------
        def start_by_user(self) -> None:
            """Menu "Start": resets the counters.

            Otherwise the app would stay stuck on the notice after two setup dialogs.
            """
            self.restarts = self.setups = 0
            self.start()

        def start(self) -> None:
            if self.child is not None and self.child.poll() is None:
                return
            command = child_command(self.debug)
            self.log(f"--- Start: {' '.join(command[1:])}", "hinweis")
            try:
                # Claude must never click in there
                environment = child_environment() | {
                    "DIRIGENT_APP_PID": str(os.getpid()),
                    "DIRIGENT_APP_FASSUNG": own_version,
                    "DIRIGENT_APP_FUER": switched_for,
                    app_link.TOKEN_VARIABLE: token,
                }
                self.child = subprocess.Popen(
                    command,
                    cwd=str(config.ROOT),
                    env=environment,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    bufsize=1,
                    creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                )
            except OSError as error:
                self._set_state("fehler")
                self.log(T("kon.app.start_fehler", fehler=error), "fehler")
                return
            self.child.stop_requested = False
            self._core_understands, self._waiting = None, []
            self._set_state("denkt")
            self.mediator.core_started()
            threading.Thread(target=self._read_output, args=(self.child,), daemon=True).start()

        def _read_output(self, child: Any) -> None:
            for line in child.stdout:
                self.signals.line.emit(line)
            self.signals.exited.emit((child, child.wait()))

        def _on_line(self, line: str) -> None:
            # for the window, not for the log
            if (message := app_link.parse_message(line, app_link.prefix_for(token))) is not None:
                kind, data = message
                # only sent by a version that also knows our messages
                if kind in ("lage", "einrichten", "probe") and self._core_understands is None:
                    self._core_understands, waiting, self._waiting = True, self._waiting, []
                    for pending in waiting:
                        self._write_message(pending)
                # "Show me your log", the button on the figure
                if kind in ("protokoll", "einstellungen"):
                    self.open_window(
                        self.mediator.first_start_page or kind if kind == "einstellungen" else kind
                    )
                elif kind == "probe":
                    self._probe_window()
                elif kind == "app":  # said instead of clicked in the menu
                    QTimer.singleShot(0, lambda: self._on_spoken_request(str(data.get("was"))))
                elif self.mediator.from_core(kind, data):  # the first start begins
                    self.open_window(self.mediator.first_start_page, quietly=True)
                elif kind in ("stand", "gesetzt"):
                    self._on_settings_changed()
                return
            self.log(line)
            if line_kind(line) == "fehler" and line.strip():
                self.last_error = line.strip()[:250]
            if (new_state := state_from_line(line)) is not None:
                self._set_state(new_state)
            if line.startswith(READY):
                self.restarts = 0
                self.setups = 0
                QTimer.singleShot(
                    INTRODUCTION_MS, lambda child=self.child: self._on_older_core(child)
                )
                # only now: earlier it would compete for the cores that load the speech recognition
                if not self._was_ready:
                    self._was_ready = True
                    if self._only_on_request():
                        self._query_autostart()  # the menu now also shows the check mark for it
                        # saying it once is enough
                        if read_app_state(state_file).get("fenster_laedt") == "laedt":
                            self._save(fenster_laedt="gesagt")
                            self.log(T("kon.app.riss_mit"), "fehler")
                            self.tray.showMessage(
                                self._name(),
                                T("kon.app.riss_mit"),
                                QSystemTrayIcon.MessageIcon.Warning,
                                12000,
                            )
                    elif self.window is None and read_app_state(state_file).get("fenster", True):
                        QTimer.singleShot(1500, self._open_if_never_built)

        def _open_if_never_built(self) -> None:
            if self.window is None:
                self.open_window(quietly=True)

        def send_message(self, kind: str, data: dict) -> bool:
            """Sends a message to the main program (app_link.py).

            False: it is not running or does not know them. Until it has introduced itself, messages
            wait here: an older version would take each of them for a sentence of the user and send
            it to Claude together with a screenshot.
            """
            if (
                self.child is None
                or self.child.poll() is not None
                or self._core_understands is False
            ):
                return False
            if self._core_understands is None:
                self._waiting.append(app_link.format_message(kind, data))
                return True
            return self._write_message(app_link.format_message(kind, data))

        def _on_older_core(self, child: Any) -> None:
            """It is ready but never introduced itself: the folder contains an older version again,
            and this app is the newer one.
            """
            if child is self.child and self._core_understands is None:
                self._core_understands, self._waiting = False, []
                self.mediator.core_stopped(T("kon.app.andere_fassung"), "fehler")
                self.log(T("kon.app.andere_fassung"), "fehler")
                self.tray.showMessage(
                    self._name(),
                    T("kon.app.andere_fassung"),
                    QSystemTrayIcon.MessageIcon.Warning,
                    12000,
                )

        def _write_message(self, line: str) -> bool:
            try:
                self.child.stdin.write(line + "\n")
                self.child.stdin.flush()
                return True
            except (OSError, ValueError) as error:  # ValueError: its input is already closed
                self.log(T("kon.app.senden_fehler", fehler=error), "fehler")
                return False

        def _on_exit(self, finished: tuple[Any, int]) -> None:
            child, code = finished
            ending = ending_for(code)
            step = next_step(
                code, getattr(child, "stop_requested", False), self.restarts, self.setups
            )
            suffix = (
                T("kon.app.auf_befehl")
                if ending in ("dirigent", "alles", "neu", "fassung")
                else T("kon.app.einrichtung")
                if ending == "einrichten"
                else T("kon.app.grund")
                if ending == "grund"
                else ""
            )
            self.log(
                T("kon.app.beendet", code=code) + suffix,
                "fehler" if step in ("neustart", "fehler") else "hinweis",
            )
            if child is not self.child:
                return  # an older process; the new one is already running
            self.child = None
            self.mediator.core_stopped(
                self.last_error.lstrip("! ")
                if ending == "grund" or step in ("fehler", "neustart")
                else "",
                file=config.broken_file() if ending == "grund" else "",
            )
            if step == "app_zu":  # "Alles beenden": the app closes too
                self.quit()
                return
            if step == "neu":
                self.restarts = 0
                self._set_state("denkt")
                QTimer.singleShot(500, self.start)
                return
            if step == "einrichten":  # key or Claude Code missing: ask, never simply restart
                self._set_state("aus")
                self.setups += 1
                QTimer.singleShot(0, self.set_up)
                return
            if step == "aus":  # never a restart as after a crash
                self._set_state("aus")
                if ending == "einrichten":
                    self.tray.showMessage(
                        self._name(),
                        T("kon.app.nicht_eingerichtet"),
                        QSystemTrayIcon.MessageIcon.Warning,
                        6000,
                    )
                if ending == "grund":
                    self.tray.showMessage(
                        self._name(),
                        self.last_error.lstrip("! "),
                        QSystemTrayIcon.MessageIcon.Warning,
                        12000,
                    )
                    self.open_window("start", quietly=True)  # the reason is shown there
                return
            self._set_state("fehler")
            self.tray.showMessage(
                T("app.abgestuerzt", getattr(self, "_language", None) or None),
                self.last_error or f"Code {code}",
                QSystemTrayIcon.MessageIcon.Critical,
                8000,
            )
            if step == "neustart":  # restart once by itself, then let the user decide
                self.restarts += 1
                QTimer.singleShot(2000, self.start)
            else:
                self.open_window("start", quietly=True)

        def set_up(self) -> None:
            """Which AI to use: the same choice as at the first start in the console, as a dialog
            (after code 12 and from the menu). Starts Morph afterwards only if something was set
            up.
            """
            if self._is_setup_open:
                return
            # it is running: show the first start again, in the window; there this choice is part of
            # the settings
            if self.child is not None and self.child.poll() is None:
                self.send_message("kennenlernen", {"tat": "neu"})
                self.open_window("einrichten")
                return
            self._is_setup_open = True
            try:
                way = run_setup_dialog(self._prompts(), read_settings())
            except Exception as error:  # the keyring or Qt: the app stays, the log says why
                self.log(T("kon.fehler", fehler=repr(error)[:200]), "fehler")
                way = None
            finally:
                self._is_setup_open = False
            if way:
                self.start()
            else:
                self.tray.showMessage(
                    self._name(),
                    T("kon.app.nicht_eingerichtet"),
                    QSystemTrayIcon.MessageIcon.Warning,
                    6000,
                )

        def _prompts(self) -> DialogPrompts:
            ueber = self.window or None  # the dialog lies in front of the window
            return DialogPrompts(
                lambda title, question, options: QInputDialog.getItem(
                    ueber, title, question, options, preselected_index(options), False
                ),
                lambda title, question: QInputDialog.getText(
                    ueber, title, question, QLineEdit.EchoMode.Password
                ),
                lambda title, text: QMessageBox.information(ueber, title, text),
                lambda text: self.log(text, "hinweis"),
            )

        def connect_way(self, way: str) -> None:
            """ "Set up" next to a way in the settings.

            A key is only ever entered in this dialog, never on the page.
            """
            if self._is_setup_open:
                return
            self._is_setup_open = True
            is_running = self.child is not None and self.child.poll() is None
            try:
                prompts = self._prompts()
                succeeded = set_up_way(
                    prompts,
                    way,
                    read_settings(),
                    save=(lambda chosen: None) if is_running else None,
                )
                prompts.show_messages()
            except Exception as error:
                self.log(T("kon.fehler", fehler=repr(error)[:200]), "fehler")
                succeeded = False
            finally:
                self._is_setup_open = False
            if succeeded and is_running:
                self.send_message("setze", {"id": "gehirn.weg", "wert": way})
                self.send_message("stand", {})
            elif succeeded:
                self.mediator.load_from_file()

        def _name(self) -> str:
            """Its name, for notifications and the taskbar."""
            return naming.own_name(read_settings()) or NAME

        def _set_state(self, new_state: str) -> None:
            self.tray.setIcon(app_icon(STATE_COLORS.get(new_state)))
            key = f"app.zustand.{new_state}"
            self.tray.setToolTip(
                T(key, getattr(self, "_language", None) or None) if key in TEXTS else self._name()
            )

        def send_command(self, line: str) -> None:
            if self.child is None or self.child.poll() is not None:
                self.tray.showMessage(
                    self._name(),
                    T("app.laeuft_nicht", getattr(self, "_language", None) or None),
                    QSystemTrayIcon.MessageIcon.Warning,
                    4000,
                )
                return
            try:
                self.child.stdin.write(line.strip() + "\n")
                self.child.stdin.flush()
                self.log(f"(getippt) {line.strip()}", "hinweis")
            except OSError as error:
                self.log(T("kon.app.senden_fehler", fehler=error), "fehler")

        def type_command(self) -> None:
            text, ok = QInputDialog.getText(
                None,
                self._name(),
                T("app.eintippen_frage", getattr(self, "_language", None) or None),
            )
            if ok and text.strip():
                self.send_command(text)

        def stop(self, wait: bool = True) -> None:
            if self.child is None:
                return
            child = self.child
            child.stop_requested = True
            # ask first, so that it closes Claude processes, helpers and the stage itself (terminate
            # cleans up nothing)
            try:
                child.stdin.write(QUIT + "\n")
                child.stdin.flush()
                child.wait(timeout=6 if wait else 0.5)
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
            if child.poll() is not None:
                return
            with contextlib.suppress(OSError):
                child.stdin.close()  # the stage ends by itself when its input closes
            child.terminate()
            if wait:
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    child.kill()

        def restart(self) -> None:
            self.stop()
            QTimer.singleShot(500, self.start)

        def toggle_debug(self) -> None:
            self.debug = self.debug_action.isChecked()
            save_app_state(state_file, debug=self.debug)
            if self.child is not None:
                self.restart()

        def _on_spoken_request(self, what: str) -> None:
            """The user said something that is in the menu or the window (no_modes.APP_REQUESTS).

            Even then a key is only typed into the dialog.
            """
            kind, _, value = what.partition(":")
            if kind == "fenster":
                self.open_window(value if value in app_window.PAGES else "")
            elif kind == "bericht":
                self.show_report()
            elif kind == "ordner":
                self._open_data_folder()
            elif kind == "kopieren":
                self._here("kopieren", {"nur": value})
            elif kind == "autostart":
                self._announce_result = True
                self.set_autostart(value == "an")
            elif kind == "verbinden":
                self.connect_way(value)
            elif kind == "debug" and self.debug != (value == "an"):
                self.debug_action.setChecked(value == "an")
                self.toggle_debug()

        # -- Side tasks in threads, output goes to the log ----------------------------------------
        def _run_in_background(
            self,
            commands: list[list[str]],
            then: Callable[[], object] | None = None,
            even_on_failure: bool = False,
            finished: Callable[[bool], object] = lambda ging: None,
        ) -> None:
            """then: if everything worked, or always with even_on_failure.

            finished(succeeded): in any case, before that.
            """

            def run_all() -> bool:
                for command in commands:
                    self.signals.line.emit(f"--- {' '.join([Path(command[0]).name, *command[1:]])}")
                    try:
                        result = subprocess.run(
                            command,
                            cwd=str(config.ROOT),
                            env=child_environment(),
                            stdin=subprocess.DEVNULL,
                            capture_output=True,
                            text=True,
                            encoding="utf-8",
                            errors="replace",
                            timeout=600,
                            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                        )
                    except (OSError, subprocess.TimeoutExpired) as error:
                        self.signals.line.emit(T("kon.fehler", fehler=error))
                        return False
                    for output_line in (result.stdout + result.stderr).splitlines():
                        self.signals.line.emit(output_line)
                    if result.returncode != 0:
                        self.signals.line.emit(T("kon.app.fehler_code", code=result.returncode))
                        return False
                return True

            def work() -> None:
                succeeded = run_all()
                # a QTimer from another thread would never fire
                self.signals.call.emit(lambda: finished(succeeded))
                if then and (succeeded or even_on_failure):
                    self.signals.call.emit(then)

            threading.Thread(target=work, daemon=True).start()

        def show_report(self) -> None:
            has_window = self._show_log_page()
            self._run_in_background(
                [report_command()], None if has_window else self._show_log_box, True
            )

        def _on_autostart_known(self, is_on: bool | None, line: str = "", reason: str = "") -> None:
            if line:
                self.log(line, "fehler" if reason else "hinweis")
            self.mediator.report_autostart(is_on, reason)
            # the user asked by voice, so they also hear whether it worked
            if line and self._announce_result:
                self._announce_result = False
                self.send_message(
                    "sag",
                    {
                        "satz": "eigene.autostart."
                        + ("nein" if is_on is None else "an" if is_on else "aus")
                    },
                )
            if is_on is not None or self.mediator.autostart is not None:
                self.autostart_action.setChecked(
                    bool(self.mediator.autostart if is_on is None else is_on)
                )

        def _query_autostart(self) -> None:
            """Does it start with Windows?

            PowerShell takes up to a second for this: in a thread of its own, and only when someone
            sees it.
            """

            def work() -> None:
                try:
                    is_on = powershell(ps_has_autostart(), 10).stdout.strip().lower() == "true"
                except (OSError, subprocess.SubprocessError):
                    return
                self.signals.call.emit(lambda: self._on_autostart_known(is_on))

            threading.Thread(target=work, daemon=True).start()

        def set_autostart(self, is_on: bool) -> None:
            """Start with Windows or not: a shortcut in the startup folder."""
            ico = None
            # then without an icon of our own
            with contextlib.suppress(OSError, ImportError):
                ico = write_ico(data_folder / "dirigent.ico") if is_on else None

            def work() -> None:
                try:
                    if is_on:
                        target, arguments = shortcut_target(launcher(), config.ROOT)
                        result = powershell(
                            ps_create_shortcut(
                                "Startup", target, arguments, str(config.ROOT), str(ico or target)
                            )
                        )
                    else:
                        result = powershell(ps_disable_autostart())
                    succeeded, line = (
                        result.returncode == 0,
                        f"Autostart: {(result.stdout or result.stderr).strip()}",
                    )
                except (OSError, subprocess.SubprocessError) as error:
                    succeeded, line = False, T("kon.app.autostart_fehler", fehler=error)
                self.signals.call.emit(
                    lambda: self._on_autostart_known(
                        is_on if succeeded else None,
                        line,
                        "" if succeeded else T("kon.app.nein.autostart"),
                    )
                )

            threading.Thread(target=work, daemon=True).start()

        def prepare_quit(self) -> None:
            """The app ends because the user wants it or because Windows shuts down.

            Qt closes every window then; that was not the user, so it opens again at the next start.
            """
            if self.window:
                self.window.is_quitting = True
                self._save(fenster_laedt=None)

        def quit(self) -> None:
            self.prepare_quit()
            if self.child is not None:
                self.stop()
            self.tray.hide()
            app.quit()

    tray_app = TrayApp()
    # when Windows shuts down, this comes before the windows close
    app.aboutToQuit.connect(tray_app.prepare_quit)
    if note is None:
        # the window opens as soon as Morph is ready (_on_line); until then the figure shows that it
        # is loading
        tray_app.start()
        return int(app.exec())

    since = time.monotonic()
    note_gone: list[float] = []

    def wait_for_turn() -> None:
        """The new app got this far, so it works.

        From here on it waits until the main program takes the note away and the old app is gone.
        """
        now = time.monotonic()
        if not (is_there := note.exists()) and not note_gone:
            note_gone.append(now)
        what = successor_step(
            is_there, is_running(old_pid), now - since, now - note_gone[0] if note_gone else 0.0
        )
        if what == "warte":
            QTimer.singleShot(100, wait_for_turn)
        elif what == "geh":
            note.unlink(missing_ok=True)
            tray_app.quit()
        else:
            claim_single_instance()
            crash_trace("absturz_app.txt")
            tray_app.reload_state()
            tray_app.start()

    try:
        note.with_suffix(".neu").write_text("da", encoding="utf-8")
        note.with_suffix(".neu").replace(note)
    except OSError:  # without a note nobody called it
        return 1
    QTimer.singleShot(100, wait_for_turn)
    return int(app.exec())


if __name__ == "__main__":
    sys.exit(main())
