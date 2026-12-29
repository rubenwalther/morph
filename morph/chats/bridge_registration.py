"""`morph verbinden` (English `connect`): registers the bridge (chat_bridge.py) with Claude once,
so that chats can use Morph.

It shows exactly what will be written and asks in the console first. Two places, each with a
question of its own:
1. Claude Code (terminal, VS Code, Code tab): through its own command `claude mcp add --scope user
   morph -- ...`.
2. Desktop app, normal chat: an entry in claude_desktop_config.json, only if that file exists. A
   backup is kept next to it, other entries stay, and a file it does not understand is left alone.
   Afterwards [verbinden] an = true. Before that nothing new listens on any PC.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..common import configuration as config
from ..common.texts import T
from .chat_bridge import connection_file
from .claude_sessions import NO_WINDOW

if TYPE_CHECKING:
    from collections.abc import Mapping

YES = ("j", "ja", "y", "yes")
REMOVE_COMMAND = "claude mcp remove --scope user morph"


def bridge_command(python: str, connection_file: Path) -> list[str]:
    """-I: Python loads nothing from the folder the chat is working in.

    Otherwise a foreign json.py from a cloned project would be loaded too.
    """
    return [python, "-I", "-m", "morph", "bruecke", str(connection_file)]


def can_start(start: list[str], run_command: Callable[..., Any] = subprocess.run) -> bool:
    """Can the bridge be started like this? With empty input it ends at once."""
    try:
        return bool(
            run_command(
                start,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
                creationflags=NO_WINDOW,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


# -- Claude Code ----------------------------------------------------------------------------------
def claude_code_command(claude: list[str], start: list[str]) -> list[str]:
    return [*claude, "mcp", "add", "--scope", "user", "morph", "--", *start]


def register_claude_code(
    ui: Any,
    claude: list[str],
    start: list[str],
    env: dict[str, str],
    run_command: Callable[..., Any] = subprocess.run,
) -> bool:
    """Runs Claude Code's own command. True if Morph is registered afterwards."""

    def run(command: list[str]) -> Any:
        return run_command(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            env=env,
            creationflags=NO_WINDOW,
        )

    try:
        result = run(claude_code_command(claude, start))
        message = f"{result.stdout or ''}\n{result.stderr or ''}".strip()
        if result.returncode == 0:
            ui.say(T("kon.v.code_fertig"))
            return True
        if "already exists" in message:
            registered = run([*claude, "mcp", "get", "morph"]).stdout or ""
            is_same = start[0] in registered and start[-1] in registered
            ui.say(
                T("kon.v.code_schon") if is_same else T("kon.v.code_anders", befehl=REMOVE_COMMAND)
            )
            return is_same
    except (OSError, subprocess.SubprocessError) as error:
        message = type(error).__name__
    ui.say(T("kon.v.code_fehler", fehler=message[:300]))
    return False


# -- Desktop app ----------------------------------------------------------------------------------
def desktop_configs(env: Mapping[str, str] | None = None) -> list[Path]:
    """Where claude_desktop_config.json is.

    The app from the store reads a redirected copy under Packages, the older one the file under
    %APPDATA%; if both exist, the user is asked about each.
    """
    environment = os.environ if env is None else env
    folders = [Path(environment["APPDATA"]) / "Claude"] if environment.get("APPDATA") else []
    if environment.get("LOCALAPPDATA"):
        folders += sorted(
            (Path(environment["LOCALAPPDATA"]) / "Packages").glob(
                "Claude_*/LocalCache/Roaming/Claude"
            )
        )
    return [
        folder / "claude_desktop_config.json"
        for folder in folders
        if (folder / "claude_desktop_config.json").is_file()
    ]


def _reject_duplicates(pairs: list[tuple]) -> dict:
    if len({key for key, _ in pairs}) != len(pairs):  # one of them would be lost when writing back
        raise ValueError("doppelter Schlüssel")
    return dict(pairs)


def read_desktop_config(file: Path) -> dict:
    """The contents; ValueError if it is not clean JSON or looks different than expected."""
    raw = json.loads(
        file.read_text(encoding="utf-8-sig") or "{}", object_pairs_hook=_reject_duplicates
    )
    if not isinstance(raw, dict) or not isinstance(raw.get("mcpServers", {}), dict):
        raise ValueError("unerwarteter Aufbau")
    return raw


def desktop_entry(start: list[str]) -> dict:
    return {"command": start[0], "args": start[1:]}


def _is_ours(entry: object) -> bool:
    args = entry.get("args") if isinstance(entry, dict) else None
    return isinstance(args, list) and "bruecke" in args and ("morph" in args or "dirigent" in args)


def with_morph(old: dict, start: list[str]) -> dict:
    """The new contents: Morph added, everything else kept.

    ValueError if there is already a foreign entry called "morph".
    """
    server = old.get("mcpServers", {})
    if "morph" in server and not _is_ours(server["morph"]):
        raise ValueError("Es gibt schon einen anderen Eintrag namens morph")
    return {**old, "mcpServers": {**server, "morph": desktop_entry(start)}}


def write_desktop_config(file: Path, content: dict) -> Path:
    """First the backup next to it, then replaces the file in one go.

    Returns the path of the backup.
    """
    file = file.resolve()
    backup = file.with_name(
        f"{file.name}.vor-morph-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}"
    )
    shutil.copy2(file, backup)
    temporary = file.with_name(f"{file.name}.{secrets.token_hex(4)}")
    try:
        temporary.write_text(
            json.dumps(content, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        os.replace(temporary, file)
    finally:
        temporary.unlink(missing_ok=True)
    return backup


def register_desktop(ui: Any, file: Path, start: list[str], confirm: Callable[[str], bool]) -> bool:
    try:
        old = read_desktop_config(file)
        new = with_morph(old, start)
    except (OSError, ValueError) as error:
        ui.say(T("kon.v.desktop_nicht", pfad=file, fehler=str(error)[:120]))
        return False
    if new == old:
        ui.say(T("kon.v.desktop_schon", pfad=file))
        return True
    ui.say(
        T("kon.v.desktop_zeigen", pfad=file)
        + "\n"
        + json.dumps({"mcpServers": {"morph": desktop_entry(start)}}, ensure_ascii=False, indent=2)
    )
    if not confirm(T("kon.v.desktop_frage")):
        return False
    try:
        backup = write_desktop_config(file, new)
    except OSError as error:
        ui.say(T("kon.v.desktop_nicht", pfad=file, fehler=type(error).__name__))
        return False
    ui.say(T("kon.v.desktop_fertig", kopie=backup))
    return True


# -- The command ----------------------------------------------------------------------------------
def _save_enabled(is_on: bool) -> None:
    if not config.save_value(config.ROOT / "einstellungen.toml", "verbinden", "an", is_on):
        raise OSError("einstellungen.toml liess sich nicht ändern")


def disconnect(ui: Any, save: Callable[..., object] = _save_enabled) -> int:
    """`morph verbinden aus`: the service no longer starts.

    The user removes the entries from Claude; the command for that is shown.
    """
    save(False)
    ui.say(T("kon.v.aus", befehl=REMOVE_COMMAND))
    return 0


def connect(
    ui: Any,
    may_ask: bool,
    account: str = "privat",
    claude: Callable[[], Any] | None = None,
    run_command: Callable[..., Any] = subprocess.run,
    configs: list[Path] | None = None,
    save: Callable[..., object] = _save_enabled,
    python: str | None = None,
    data_folder: Path | None = None,
) -> int:
    """0: something is registered and [verbinden] an = true. 1: nothing changed."""
    from ..brain.subscription_brain import environment, find_claude

    if not may_ask:
        ui.say(T("kon.v.ohne_konsole"))
        return 1

    def confirm(question: str) -> bool:
        return (ui.ask(question) or "").strip().lower() in YES

    start = bridge_command(
        python or sys.executable, connection_file(data_folder or config.data_folder())
    )
    ui.say(T("kon.v.was"))
    if not can_start(start, run_command):
        ui.say(T("kon.v.startet_nicht", befehl=subprocess.list2cmdline(start)))
        return 1
    is_registered = False
    program = (claude or find_claude)()
    if program:
        ui.say(
            T("kon.v.code_zeigen")
            + "\n  "
            + subprocess.list2cmdline(claude_code_command(program, start))
        )
        is_registered = confirm(T("kon.v.code_frage")) and register_claude_code(
            ui, program, start, environment(account), run_command
        )
    else:
        ui.say(T("kon.v.kein_code"))
    for file in desktop_configs() if configs is None else configs:
        is_registered = register_desktop(ui, file, start, confirm) or is_registered
    if not is_registered:
        ui.say(T("kon.v.nichts"))
        return 1
    save(True)
    ui.say(T("kon.v.fertig"))
    return 0
