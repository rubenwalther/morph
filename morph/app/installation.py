"""Setup: which AI Morph uses, at the first start and with `morph einrichten` (English `setup`);
also `morph deinstallieren` (English `uninstall`).

- Console (interactive): a short choice [1] API key, [2] Claude Code, [3] local through Ollama, [q]
  quit.
- Without a console (the app starts Morph with a pipe): one line and the return value EXIT_SETUP
  (12). The app knows this code, does not restart but shows the same choice as a small dialog
  (app.py).

Credentials of Claude Code are never read or checked, only whether the program `claude` exists
(subscription_brain.find_claude). The logic is testable without Windows, Qt and keyring: input,
keyring and program lookup are passed in as functions.
"""

from __future__ import annotations

import getpass
import json
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ..common import configuration as config
from ..common.texts import T

EXIT_SETUP = 12  # returned when nothing is set up: the app asks instead of restarting
# Morph cannot run here (microphone blocked, started as administrator): not a crash, the reason is
# printed
EXIT_REASON = 13
# einrichten api|claude-code|local; the German values work too
WAYS = {"api": "api", "claude-code": "abo", "abo": "abo", "local": "lokal", "lokal": "lokal"}
CHOICES = {"1": "api", "2": "abo", "3": "lokal"}
KEYRING_SERVICE = "dirigent"  # service name in the Windows keyring


# -- Keyring and settings -------------------------------------------------------------------------
def read_key(name: str) -> str | None:
    import keyring

    password: str | None = keyring.get_password(KEYRING_SERVICE, name)
    return password


def store_key(name: str, value: str) -> None:
    import keyring

    keyring.set_password(KEYRING_SERVICE, name, value)


def delete_key(name: str) -> bool:
    """True if there was an entry and it is gone now; False if there was none (or the keyring cannot
    be read).
    """
    import keyring

    try:
        keyring.delete_password(KEYRING_SERVICE, name)
        return True
    except Exception:  # keyring.errors.PasswordDeleteError: no entry
        return False


def save_way(way: str, root: Path | None = None) -> None:
    """Writes [gehirn] weg to einstellungen.toml (comments are kept).

    Raises OSError if that fails: then nothing is set up, and nobody should claim it is.
    """
    if not config.save_value((root or config.ROOT) / "einstellungen.toml", "gehirn", "weg", way):
        raise OSError("einstellungen.toml liess sich nicht ändern")


def is_interactive() -> bool:
    """Can questions be asked here?

    Only in a real console; not from the app (pipe) or a script without input.
    """
    try:
        return bool(sys.stdin) and sys.stdin.isatty()
    except (AttributeError, ValueError, OSError):
        return False


def normalize_key(value: str | None) -> str | None:
    """The key without surrounding whitespace, or None if it does not look like a key (shorter than
    20 characters, containing whitespace, or pasted twice, which is easy to miss because it is
    hidden). The same rule for `schluessel`, the first start and the dialog of the app.
    """
    value = (value or "").strip()
    return (
        value
        if len(value) >= 20
        and not any(char.isspace() for char in value)
        and value.count("sk-ant-") <= 1
        else None
    )


# -- Does it really answer? -----------------------------------------------------------------------
def check_key(value: str) -> str:
    """Tries the new key once by listing the models, which costs nothing.

    "" (valid), "falsch" (rejected by Anthropic) or "ungeprueft" (no internet or similar: it is
    stored anyway).
    """
    try:
        import anthropic

        anthropic.Anthropic(api_key=value, max_retries=0, timeout=10).models.list(limit=1)
        return ""
    except Exception as error:  # never the text of the error: it could contain the key
        return "falsch" if type(error).__name__ == "AuthenticationError" else "ungeprueft"


def claude_starts(command: list[str]) -> bool:
    """Does the program claude start? Only "claude --version": no credentials, no request."""
    try:
        result = subprocess.run(
            [*command, "--version"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            creationflags=0x08000000 if sys.platform == "win32" else 0,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def is_signed_out(values: Any, sentence: str) -> bool:
    """Did a task fail because Claude Code is not signed in?

    sentence: what it ended with (subscription_brain.py, German). This is the only way to find out:
    Morph never reads credentials, and "claude --version" also works when signed out. The second
    account does not count: signing in on the terminal would apply to the first.
    """
    return (
        sentence.startswith("Claude Code ist ")
        and "nicht angemeldet" in sentence
        and _brain_settings(values).get("konto", "privat") != config.SECOND_ACCOUNT
    )


def ollama_status(model: str, url: str = "http://127.0.0.1:11434") -> str:
    """ "" (Ollama is running and has the model), "modell" (running, the model is missing) or "aus"
    (no answer). Only on this PC.
    """
    import urllib.request

    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{url}/api/tags", timeout=3) as response:
            names = [
                str(entry.get("name") or "") for entry in json.load(response).get("models") or []
            ]
    except Exception:
        return "aus"
    return (
        ""
        if any(name == model or name.removesuffix(":latest") == model for name in names)
        else "modell"
    )


def _brain_settings(values: Any) -> dict:
    raw = values.values if isinstance(values, config.Config) else (values or {})
    brain = raw.get("gehirn")
    return brain if isinstance(brain, dict) else {}


def key_name(values: Any) -> str:
    """The name under which the key of the selected account is stored in the keyring."""
    return (
        f"anthropic_{config.SECOND_ACCOUNT}"
        if _brain_settings(values).get("konto", "privat") == config.SECOND_ACCOUNT
        else "anthropic"
    )


def has_key(values: Any, read: Callable[[str], str | None] = read_key) -> bool:
    """Is the key of the selected account in the keyring?

    As in core/api_keys.py: if the key of the second account is missing, the private one does not
    count, otherwise it would silently be billed.
    """
    try:
        return bool(read(key_name(values)))
    except Exception:  # keyring cannot be read: same as no key
        return False


def _find_claude() -> list[str] | None:
    from ..brain.subscription_brain import find_claude

    return find_claude()


def missing_setup(
    values: Any,
    read: Callable[[str], str | None] = read_key,
    claude: Callable[[], Any] | None = None,
) -> str | None:
    """What is missing for the start: "api" ([gehirn] weg "api" without a key), "zweit" (the same
    for the second account), "abo" (weg "abo", the program claude cannot be found) or None
    (nothing; weg "lokal" never blocks the start).
    """
    way = _brain_settings(values).get("weg", "api")
    if way == "lokal":
        return None
    if way == "abo":
        return None if (claude or _find_claude)() else "abo"
    return None if has_key(values, read) else "api" if key_name(values) == "anthropic" else "zweit"


def reason_text(reason: str) -> str:
    """The sentence for `missing_setup` in the current language."""
    from ..common.texts import current_language

    return T(
        f"kon.ein.grund_{reason}",
        name=config.second_account_name(current_language()),
        zweit=f"anthropic_{config.SECOND_ACCOUNT}",
    )


# -- Questions: console or dialog of the app ------------------------------------------------------
class ConsolePrompts:
    """Questions in the console. read_input/ask_secret/print_line can be replaced in tests."""

    def __init__(
        self,
        read_input: Callable[[str], str] = input,
        ask_secret: Callable[[str], str] = getpass.getpass,
        print_line: Callable[[str], object] = print,
    ) -> None:
        self._input, self._ask_secret, self._print = read_input, ask_secret, print_line

    def say(self, text: str) -> None:
        self._print(text)

    def ask(self, text: str) -> str | None:
        try:
            return self._input(text)
        except (EOFError, KeyboardInterrupt):
            return None

    def choose(self, question: str, options: list[str]) -> str | None:
        """'1', '2', '3' or None (q, end of input, Ctrl+C, five invalid answers)."""
        self.say(question)
        for option in [*options, T("kon.ein.q")]:
            self.say("  " + option)
        for _ in range(5):
            choice = self.ask(T("kon.ein.eingabe"))
            if choice is None:
                return None
            choice = choice.strip().lower()
            if choice in CHOICES:
                return choice
            if choice in ("q", "quit", "exit", "beenden", "ende"):
                return None
            self.say(T("kon.ein.nochmals"))
        return None

    def ask_secret(self, text: str) -> str | None:
        try:
            return self._ask_secret(text)
        except (EOFError, KeyboardInterrupt):
            return None


# -- The three ways -------------------------------------------------------------------------------
def set_up_api(
    ui: Any,
    store: Callable[[str, str], object] = store_key,
    save: Callable[..., object] = save_way,
    name: str = "anthropic",
    first_key: str | None = None,
) -> bool:
    """Asks for the key without echo (up to three times), tries it, stores it in the keyring and
    sets weg = "api". If Anthropic rejects it, nothing is stored and the question is repeated.
    The key never appears in a message, not even in an error message (only the name of the
    error). name: anthropic_<value> for the second account; first_key: already entered.
    """
    value, status = None, ""
    for _ in range(3):
        entered, first_key = (
            (first_key, None)
            if first_key
            else (ui.ask_secret(T("kon.schluessel_eingeben", name=name)), None)
        )
        if entered is None or not entered.strip():
            return False
        value = normalize_key(entered)
        if not value:
            ui.say(T("kon.kein_schluessel_form"))
            continue
        status = check_key(value)
        if status != "falsch":
            break
        value = None
        ui.say(T("kon.ein.schluessel_falsch"))
    if not value:
        return False
    try:
        store(name, value)
    except Exception as error:
        ui.say(T("kon.ein.tresor_fehler", fehler=type(error).__name__))
        return False
    save("api")
    ui.say(
        T("kon.ein.api_fertig", name=name)
        + (T("kon.ein.api_ungeprueft") if status == "ungeprueft" else "")
    )
    return True


def set_up_subscription(
    ui: Any, claude: Callable[[], Any] | None = None, save: Callable[..., object] = save_way
) -> bool:
    """Only checks whether the program claude exists and starts; otherwise shows instructions and
    changes nothing (it would count as set up for good). If so: weg = "abo". Credentials of
    Claude Code are never read; only the first task shows whether it is signed in.
    """
    found = (claude or _find_claude)()
    if not found:
        ui.say(T("kon.ein.claude_fehlt"))
        return False
    if not claude_starts(found):
        ui.say(T("kon.ein.claude_stumm"))
        return False
    save("abo")
    ui.say(T("kon.ein.abo_fertig"))
    return True


def set_up_local(
    ui: Any, save: Callable[..., object] = save_way, model: str = "qwen2.5vl:3b"
) -> bool:
    """Only switches when Ollama answers and has the model; otherwise shows instructions and changes
    nothing.
    """
    model = model or "qwen2.5vl:3b"
    if state := ollama_status(model):
        ui.say(T(f"kon.ein.ollama_{state}", modell=model))
        return False
    save("lokal")
    ui.say(T("kon.ein.lokal_fertig", modell=model))
    return True


def run_setup(
    ui: Any,
    reason: str | None,
    store: Callable[[str, str], object] = store_key,
    claude: Callable[[], Any] | None = None,
    save: Callable[..., object] = save_way,
    model: str = "qwen2.5vl:3b",
    name: str = "anthropic",
) -> str | None:
    """The choice at the first start, the same in the console and in the dialog of the app.

    If a choice does not work (Claude Code missing, Ollama not answering, wrong key), the reason is
    shown and the question is repeated. Returns the way to continue with ("api", "abo", "lokal") or
    None: nothing set up, do not start.
    """
    if reason in ("api", "abo", "zweit"):
        ui.say(reason_text(reason))
    find = claude or _find_claude
    for _ in range(5):
        choice = ui.choose(
            f"{T('kon.ein.frage')}\n{T('kon.ein.bilder')}",
            [
                T("kon.ein.1"),
                T("kon.ein.2") + (T("kon.ein.2_da") if find() else ""),
                T("kon.ein.3"),
            ],
        )
        way = CHOICES.get(choice or "")
        if way is None:
            break
        if (
            set_up_api(ui, store, save, name)
            if way == "api"
            else set_up_subscription(ui, claude, save)
            if way == "abo"
            else set_up_local(ui, save, model)
        ):
            return way
    ui.say(T("kon.ein.abgebrochen"))
    return None


def setup_command(
    name: str,
    ui: Any,
    values: Any,
    may_ask: bool,
    read: Callable[[str], str | None] = read_key,
    store: Callable[[str, str], object] = store_key,
    claude: Callable[[], Any] | None = None,
    save: Callable[..., object] = save_way,
) -> int:
    """`morph einrichten api|claude-code|local` (English `setup`), also called by install.ps1.

    0: set up, 1: not.
    """
    way = WAYS.get(name)
    model = str(_brain_settings(values).get("lokal_modell") or "qwen2.5vl:3b")
    if way == "api":
        stored_name = key_name(values)
        if has_key(values, read):
            if may_ask:  # a wrong or old key can be replaced here
                if check_key(read(stored_name) or "") == "falsch":
                    ui.say(T("kon.ein.schluessel_falsch"))
                    return 0 if set_up_api(ui, store, save, stored_name) else 1
                new_key = ui.ask_secret(T("kon.ein.api_neu", name=stored_name))
                if new_key and new_key.strip():
                    return 0 if set_up_api(ui, store, save, stored_name, first_key=new_key) else 1
            save("api")
            ui.say(T("kon.ein.api_da"))
            return 0
        if not may_ask:
            ui.say(T("kon.ein.api_ohne_konsole"))
            return 1
        return 0 if set_up_api(ui, store, save, stored_name) else 1
    if way == "abo":
        return 0 if set_up_subscription(ui, claude, save) else 1
    if way == "lokal":
        return 0 if set_up_local(ui, save, model) else 1
    return 2


# -- Uninstall ------------------------------------------------------------------------------------
# as in app.create_shortcuts and "Mit Windows starten"
SHORTCUT_FOLDERS = ("Desktop", "Programs", "Startup")


def uninstall(
    ui: Any,
    is_confirmed: bool,
    may_ask: bool,
    names: Iterable[str],
    delete: Callable[[str], bool] = delete_key,
    remove_shortcut: Callable[[str], bool] | None = None,
    data_folder: Path | None = None,
    folder: Path | None = None,
) -> int:
    """Removes shortcuts, keys in the keyring and the data folder after a confirmation (or with
    --ja). The running process cannot delete the program folder: the command for that is shown at
    the end. The data folder is only removed if it is called "Dirigent" (configuration.data_folder),
    never anything else. remove_shortcut: (Windows folder) -> True (removed), False (there was
    none); None: no shortcuts (not Windows).
    """
    from .app import ps_quote

    data_folder = data_folder or config.data_folder()
    folder = folder or config.ROOT
    names = list(names)
    ui.say(T("kon.u.plan", namen=", ".join(names), daten=data_folder, ordner=folder))
    ui.say(T("kon.u.app_zu"))
    if not is_confirmed:
        answer = ui.ask(T("kon.u.frage")) if may_ask else None
        if (answer or "").strip().lower() not in ("j", "ja", "y", "yes"):
            ui.say(T("kon.u.nichts"))
            return 1
    code = 0
    if remove_shortcut is not None:
        for location in SHORTCUT_FOLDERS:
            try:
                outcome = (
                    T("kon.u.entfernt") if remove_shortcut(location) else T("kon.u.war_nicht_da")
                )
            except Exception as error:
                outcome, code = f"{type(error).__name__}: {str(error)[:120]}", 1
            ui.say(T("kon.u.verknuepfung", ordner=location, ergebnis=outcome))
    deleted = [name for name in names if delete(name)]
    ui.say(
        T("kon.u.schluessel", namen=", ".join(deleted)) if deleted else T("kon.u.keine_schluessel")
    )
    if data_folder.name == "Dirigent" and data_folder.is_dir() and not data_folder.is_symlink():
        errors = []
        # whatever is open (the app is running) stays
        shutil.rmtree(
            data_folder, onexc=lambda function, path, error: errors.append(type(error).__name__)
        )
        if errors or data_folder.exists():
            ui.say(
                T(
                    "kon.u.daten_fehler",
                    fehler=", ".join(sorted(set(errors)))[:120] or "?",
                    pfad=data_folder,
                )
            )
            code = 1
        else:
            ui.say(T("kon.u.daten", pfad=data_folder))
    ui.say(T("kon.u.zum_schluss"))
    ui.say(f"  cd $HOME; Remove-Item -LiteralPath {ps_quote(str(folder))} -Recurse -Force")
    ui.say(T("kon.u.geteilt"))
    ui.say('  Remove-Item -Recurse -Force "$env:LOCALAPPDATA\\ms-playwright"')
    ui.say('  Remove-Item -Recurse -Force "$HOME\\.cache\\huggingface"')
    return code
