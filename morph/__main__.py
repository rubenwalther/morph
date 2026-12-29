"""Starts Morph and carries out the commands of the console.

Each command has a German and an English name.

  uv run morph start                  start normally
  uv run morph start --tippen         without a microphone: type the tasks into the window
  uv run morph schluessel anthropic   store an API key in the Windows vault (also: google);
                                         English: key
  uv run morph pruefen [step]         the checks, see README; English: check
  uv run morph einrichten <way>       what Morph thinks with: api, claude-code or local;
                                         English: setup
  uv run morph bericht [n|messung]    English: report [n|measure]
  uv run morph taste                  choose the talk key; English: hotkey
  uv run morph verbinden [aus]        let Claude chats use Morph (asks first);
                                         English: connect
  uv run morph deinstallieren         remove shortcuts, keys and the data folder;
                                         English: uninstall

The console speaks the language in [ohr] sprache (texts.T, keys "kon."); the log file stays German.
The running program itself is in the folder core.

From top to bottom: the command line (parser), one function per command, and main, which picks one.
"""

from __future__ import annotations

import argparse
import errno
import os
import sys
import time
from collections.abc import Callable
from typing import TYPE_CHECKING

from .app import app_link, installation
from .common import configuration
from .common.texts import T, current_language, set_language
from .core.api_keys import KEYS, read_key, store_key
from .core.checks import STEPS, check, step_id, step_name
from .core.console import key_label, say
from .core.exit_codes import EXIT_ALL, EXIT_REASON, EXIT_SETUP
from .core.orchestrator import Morph

if TYPE_CHECKING:
    from pathlib import Path

    from .app.installation import ConsolePrompts
    from .common.configuration import Config

# so many wrong lines of an einstellungen.toml are shown on the console (config_repair.py)
MAX_FINDINGS = 6
# subcommands: (German, English); in the help the name in the language that is set comes first, the
# other one in brackets
COMMANDS = {
    "start": ("start", "start"),
    "pruefen": ("pruefen", "check"),
    "schluessel": ("schluessel", "key"),
    "einrichten": ("einrichten", "setup"),
    "bericht": ("bericht", "report"),
    "taste": ("taste", "hotkey"),
    "verbinden": ("verbinden", "connect"),
    "bruecke": ("bruecke", "bridge"),
    "deinstallieren": ("deinstallieren", "uninstall"),
    "app": ("app", "app"),
}


def choose_key(config: Config) -> int:
    """Choose the talk key: hold the one that is wanted for two seconds; it is entered in
    einstellungen.toml.
    """
    from .desktop import windows

    if sys.platform != "win32":
        say(T("kon.t.nur_windows"))
        return 2
    allowed = [name for name in windows.TALK_KEYS if name != config["tasten"]["stopp"]]
    say(T("kon.t.halten"))
    say(T("kon.t.moeglich", namen=", ".join(key_label(name) for name in allowed)))
    # what is pressed already is stuck and does not count
    stuck = {name for name in allowed if windows.is_pressed(name)}
    if stuck:
        say(T("kon.t.klemmt", namen=", ".join(key_label(name) for name in stuck)))
    held: dict[str, int] = {}
    end = time.monotonic() + 20
    while time.monotonic() < end:
        for name in allowed:
            if name not in stuck and windows.is_pressed(name):
                held[name] = held.get(name, 0) + 1
                if held[name] >= 60:  # about two seconds
                    if not configuration.save_value(
                        configuration.ROOT / "einstellungen.toml", "tasten", "sprechen", name
                    ):
                        return 1
                    say(T("kon.t.ist_jetzt", name=key_label(name)))
                    return 0
            else:
                held.pop(name, None)
        time.sleep(0.03)
    say(T("kon.t.keine"))
    return 1


def set_language_early() -> str:
    """Set the language from einstellungen.toml for texts.T before the command runs, and return it.

    Also for --help, bericht and schluessel, which do not read the settings otherwise. Lenient: if
    it cannot be read, configuration.DEFAULT_LANGUAGE holds.
    """
    language = configuration.language(configuration.read_leniently())
    set_language(language)
    return language


def parser() -> argparse.ArgumentParser:
    """The command line in the language that is set: its name first, the other one in brackets
    (argparse aliases).

    Each subcommand remembers its German name in `befehl`.
    """
    english = current_language() == "en"
    arguments = argparse.ArgumentParser(prog="morph", description=T("kon.h.beschreibung"))
    commands = arguments.add_subparsers(dest="was", required=True, metavar=T("kon.h.befehl"))

    def command(name: str, help_text: str) -> argparse.ArgumentParser:
        german, english_name = COMMANDS[name]
        first, also = (english_name, german) if english else (german, english_name)
        sub = commands.add_parser(
            first, aliases=[also] if also != first else [], help=help_text, description=help_text
        )
        sub.set_defaults(befehl=name)
        return sub

    sub = command("start", T("kon.h.start"))
    sub.add_argument(
        "--tippen", "--type", dest="tippen", action="store_true", help=T("kon.h.tippen")
    )
    sub.add_argument("--debug", action="store_true", help=T("kon.h.debug"))
    steps = ", ".join(step_name(current) for current in STEPS)
    command("pruefen", T("kon.h.pruefen")).add_argument(
        "stufe",
        nargs="?",
        default="alle",
        metavar=T("kon.h.m_stufe"),
        help=T("kon.h.stufe", stufen=steps),
    )
    command("schluessel", T("kon.h.schluessel")).add_argument("name", choices=KEYS)
    command("einrichten", T("kon.h.einrichten")).add_argument(
        "name", choices=tuple(installation.WAYS)
    )
    command("bericht", T("kon.h.bericht")).add_argument(
        "anzahl", nargs="?", default="1", metavar=T("kon.h.m_anzahl"), help=T("kon.h.anzahl")
    )
    command("taste", T("kon.h.taste"))
    command("verbinden", T("kon.h.verbinden")).add_argument(
        "aus", nargs="?", choices=("aus", "off"), help=T("kon.h.verbinden_aus")
    )
    command("bruecke", T("kon.h.bruecke")).add_argument(
        "datei", nargs="?", help=T("kon.h.bruecke_datei")
    )
    command("deinstallieren", T("kon.h.deinstallieren")).add_argument(
        "--ja", "--yes", dest="ja", action="store_true", help=T("kon.h.ja")
    )
    command("app", T("kon.h.app"))
    return arguments


def trace_crashes(folder: Path) -> None:
    """If a library tears down the whole program, absturz.txt says where each thread was
    (crash_log.py). The restart by the app stays as it is.
    """
    from .common import crash_log

    crash_log.enable(folder / "absturz.txt")


def runs_as_admin() -> bool:
    """Does this window run as administrator?

    Then Claude could also control windows with administrator rights: never.
    """
    if sys.platform != "win32":
        return False
    from .desktop import windows

    return windows.is_admin()


def setup_before_start(
    config: Config,
    may_ask: bool | None = None,
    ui: ConsolePrompts | None = None,
    key_reader: Callable[[str], str | None] | None = None,
    claude: Callable[[], str | None] | None = None,
) -> int:
    """Ask before the start what Morph should think with if the key (weg "api") or Claude Code (weg
    "abo") is missing.

    The console asks briefly instead of ending with an error. Without a console (from the app) it is
    one line and EXIT_SETUP: the app then does the asking and does not restart in a loop. If it
    knows the conversation, Morph starts without a connection (config.missing_connection). 0: go on
    starting (config is adapted then).
    """
    reason = installation.missing_setup(config.values, key_reader or read_key, claude)
    if reason is None:
        model = str(config["gehirn"].get("lokal_modell") or "qwen2.5vl:3b")
        if config["gehirn"].get("weg") == "lokal" and (state := installation.ollama_status(model)):
            # only a hint: perhaps Ollama is just starting
            say("  ! " + T(f"kon.ein.ollama_{state}", modell=model))
        return 0
    if may_ask is None:
        may_ask = installation.is_interactive()
    # from the app: Morph starts all the same and asks in the conversation what it should think with
    # (introduction.py)
    if not may_ask and app_link.is_app_connected():
        config.missing_connection = reason
        return 0
    if not may_ask:
        say(T("kon.ein.ohne_konsole", grund=installation.reason_text(reason)))
        return EXIT_SETUP
    way = installation.run_setup(
        ui or installation.ConsolePrompts(print_line=say),
        reason,
        claude=claude,
        model=str(config["gehirn"].get("lokal_modell") or "qwen2.5vl:3b"),
        name=installation.key_name(config),
    )
    if way is None:
        return EXIT_SETUP
    config.values["gehirn"]["weg"] = way
    return 0


# -- the commands ----------------------------------------------------------------------------------
def run_bridge(arguments: argparse.Namespace) -> int:
    """Started by Claude: there is only MCP on the standard output."""
    from .chats import chat_bridge

    return chat_bridge.run_bridge(arguments.datei)


def print_report(arguments: argparse.Namespace) -> int:
    """What the last tasks did, how long they took and what they cost, from the log."""
    import datetime as dt

    from .tasks import report

    data = configuration.data_folder()
    logs = sorted(data.glob("protokoll-*.jsonl"))
    if arguments.anzahl in ("messung", "measure"):  # for a post: since "Stopwatch on"
        entries = report.read_entries(logs[-1]) if logs else None
        say(T("kon.b.kein_protokoll") if entries is None else report.measurement_text(entries))
        return 0
    if not arguments.anzahl.isdigit():
        say(T("kon.b.gebrauch"))
        return 2
    if logs:
        tasks = report.last_tasks(report.read_entries(logs[-1]), int(arguments.anzahl))
        say(report.format_entries(tasks))
        if timing := report.timing_text(tasks):
            say(timing)
    else:
        say(T("kon.b.kein_protokoll"))
    say(report.cost_text(data / "kosten.json", dt.date.today().isoformat()))
    return 0


def set_up(arguments: argparse.Namespace) -> int:
    return installation.setup_command(
        arguments.name,
        installation.ConsolePrompts(print_line=say),
        configuration.read_leniently(),
        installation.is_interactive(),
        read=read_key,
    )


def connect_chats(arguments: argparse.Namespace) -> int:
    from .chats import bridge_registration

    prompts = installation.ConsolePrompts(print_line=say)
    if arguments.aus:
        return bridge_registration.disconnect(prompts)
    account = (configuration.read_leniently().get("gehirn") or {}).get("konto", "privat")
    return bridge_registration.connect(prompts, installation.is_interactive(), account)


def uninstall(arguments: argparse.Namespace) -> int:
    from .app.app import powershell, ps_remove_shortcut

    if configuration.connection_on(configuration.read_leniently()):
        say(T("kon.v.entfernen"))

    def remove_shortcut(folder: str) -> bool:
        return bool(powershell(ps_remove_shortcut(folder)).stdout.strip() == "entfernt")

    return installation.uninstall(
        installation.ConsolePrompts(print_line=say),
        arguments.ja,
        installation.is_interactive(),
        KEYS,
        remove_shortcut=remove_shortcut if sys.platform == "win32" else None,
    )


def start_app(arguments: argparse.Namespace) -> int:
    from .app.app import main as app_main

    return app_main([])


def run_checks(config: Config, arguments: argparse.Namespace) -> int:
    """One step, or all that cost nothing, up to the first that fails."""
    step = step_id(arguments.stufe)
    if step is None:
        say(T("kon.p.unbekannt", stufen=", ".join(step_name(every) for every in STEPS)))
        return 2
    if step in ("rechner", "selbst"):
        _leave_at_once(check(config, step))
    if step != "alle":
        return check(config, step)
    for current in STEPS[: STEPS.index("schluessel") + 1]:
        say(f"\n=== {step_name(current)} ===")
        if check(config, current) != 0:
            say(T("kon.p.nicht_bestanden", stufe=step_name(current)))
            return 1
    further = T("kon.p.weiter")
    say(T("kon.p.durch", weiter=further))
    return 0


def start(config: Config, arguments: argparse.Namespace) -> int:
    """Everything that has to be right before Morph itself starts, and then Morph."""
    # before every question: Morph does not run as administrator, and that should not only show
    # after the setup
    if runs_as_admin():
        say("  ! " + T("kon.admin"))
        return EXIT_REASON
    if _hands_over_to_new_version():
        # the old app closes with it too, and the new one starts Morph again at once
        return EXIT_ALL
    # the first start without a key or without Claude Code: ask instead of giving up
    if code := setup_before_start(config):
        return code
    from .desktop import windows

    # started in PowerShell, say, and the app is running too: both would listen and click
    if windows.already_running():
        say("  ! " + T("kon.laeuft_schon"))
        return EXIT_REASON
    windows.use_real_pixels()
    trace_crashes(configuration.data_folder())
    try:
        Morph(config, arguments.tippen, arguments.debug).run()
    except KeyboardInterrupt:
        say(T("kon.beendet"))
    except OSError as error:
        if error.errno != errno.ENOSPC:
            raise
        say("  ! " + T("kon.platte_voll"))
        _leave_at_once(EXIT_REASON)
    except SystemExit as error:
        if error.code != EXIT_REASON:
            raise
        _leave_at_once(EXIT_REASON)
    sys.stdout.flush()
    from .common import crash_log

    crash_log.finish()
    _leave_at_once(0)
    return 0


def _hands_over_to_new_version() -> bool:
    """After a new version, before this one loads anything: does the new app take over?"""
    from .app import app

    here = app.installed_version()
    if not app.must_switch(os.environ, here):
        return False
    say(T("kon.app.wechselt"))
    return app.switch_app(configuration.data_folder(), os.environ["DIRIGENT_APP_PID"], here)


def _leave_at_once(code: int) -> None:
    """End without waiting for threads that still hang on the keyboard or the sound."""
    sys.stdout.flush()
    os._exit(code)


# they work without the settings, or read them leniently: also with a broken einstellungen.toml
WITHOUT_SETTINGS: dict[str, Callable[[argparse.Namespace], int]] = {
    "bruecke": run_bridge,
    "bericht": print_report,
    "schluessel": lambda arguments: store_key(arguments.name),
    "einrichten": set_up,
    "verbinden": connect_chats,
    "deinstallieren": uninstall,
    "app": start_app,
}


def bring_addons_along() -> None:
    from .addon_host import addons

    former = configuration.ROOT / "dirigent" / "addons"
    try:
        addons.bring_own_along(former, addons.ROOT, configuration.data_folder())
    except OSError as error:  # then they are missing in the list, but Morph starts
        say(f"  ! Add-ons: {error}")


def main(argv: list[str] | None = None) -> int:
    app_link.write_whole_lines()
    set_language_early()
    arguments = parser().parse_args(argv)
    what = arguments.befehl
    if command := WITHOUT_SETTINGS.get(what):
        return command(arguments)
    if what == "start":  # before reading: whoever updated with git keeps what was on for them
        from .common.experiments import keep_what_was_on

        keep_what_was_on(configuration.ROOT, configuration.data_folder())
        bring_addons_along()
    try:
        config = configuration.read()
    except (configuration.ConfigError, OSError, ValueError) as error:
        say(T("kon.einstellungen", fehler=error))
        # no crash for the app: a restart would change nothing, and the button that opens the file
        # is there
        return EXIT_REASON if what == "start" else 2
    for finding in config.findings[:MAX_FINDINGS]:
        say("  ! " + finding.sentence)
    if len(config.findings) > MAX_FINDINGS:
        say("  ! " + T("kon.konfig.und_mehr", n=len(config.findings) - MAX_FINDINGS))
    if what == "taste":
        return choose_key(config)
    return run_checks(config, arguments) if what == "pruefen" else start(config, arguments)


if __name__ == "__main__":
    sys.exit(main())
