"""Swarm over the subscription: every helper is a `claude -p` process of its own with an MCP
endpoint of its own.

The endpoint (tool_service.ToolService with a list of its own) only listens on 127.0.0.1, demands a
random token of its own and rejects requests with an Origin. It only offers the browser tools of
this one helper; every call goes through the same methods as on the way over the API
(swarm.Helper._w_*), so through the gatekeeper, the approval with countdown and the emergency stop.
Claude Code runs without built-in tools (--tools ""), without other MCP servers
(--strict-mcp-config), only with the tools of this helper (--allowedTools), without an API key in
the environment (otherwise it would run over the API instead of the subscription) and with the
account from [gehirn] konto (CLAUDE_CONFIG_DIR for the second account), like subscription_brain.py.

The helpers think with [schwarm] modell (--model, default Haiku). With the subscription there is no
money budget: a helper works as long as it gets on (swarm.Progress). MAX_STEPS and MAX_TIME_S are
only the emergency brake. Splitting and summarising run over `claude -p` as well on this way
(without tools, answer as text or JSON), with the main model from [gehirn] modell. Every helper
needs a few seconds until Claude Code has started.
"""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..brain import subscription_brain
from ..brain.tool_service import ToolService
from ..tools.errors import Stopped, WrongInput

if TYPE_CHECKING:
    from .swarm import HelperResult

SERVER = "helfer"
# Why one ended without delivering by itself (swarm.limit_sentence tells the user)
LIMITS = {
    "runden": "Nach sehr vielen Schritten nicht fertig geworden.",
    "zeit": "In der vorgesehenen Zeit nicht fertig geworden.",
    "stelle": "Er kam nicht mehr weiter.",
    "still": "Claude Code antwortete nicht mehr.",
}
# emergency brake; what one needed according to the log was at most 23 steps and 102 s
MAX_STEPS, MAX_TIME_S = 150, 1800.0
SILENT_S = 240.0  # for this long not a word and not a step: the process hangs
# after the end it still has this long, or this many refused steps, to deliver
GRACE_S, AFTER_THE_END = 120.0, 3
CLI_EXTRA = """

Hier über Claude Code
- Ihre Werkzeuge heissen mcp__helfer__<name>: mcp__helfer__oeffne_url, mcp__helfer__lies_seite, mcp__helfer__klick, mcp__helfer__tippe, mcp__helfer__zurueck und mcp__helfer__fertig. Andere gibt es nicht.
- Beenden Sie Ihren Teilauftrag immer mit mcp__helfer__fertig und dem Ergebnis."""


def mcp_tools(helper_tools: list[dict]) -> list[dict]:
    """The browser tools of a helper in the MCP format (inputSchema instead of input_schema)."""
    return [
        {
            "name": tool["name"],
            "description": tool["description"],
            "inputSchema": tool["input_schema"],
        }
        for tool in helper_tools
    ]


def command_line(
    claude: list[str],
    model: str,
    system_file: Path,
    mcp_file: Path,
    names: list[str],
    effort: str | None,
) -> list[str]:
    """Call of Claude Code for a helper: no built-in tools, only its own."""
    allowed = ",".join(f"mcp__{SERVER}__{name}" for name in names)
    return [
        *claude,
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        "--no-session-persistence",
        "--mcp-config",
        str(mcp_file),
        "--strict-mcp-config",
        "--tools",
        "",
        "--allowedTools",
        allowed,
        "--permission-mode",
        "dontAsk",
        "--system-prompt-file",
        str(system_file),
        "--model",
        model,
        # "low" as well: without the option the helpers would think as long as Claude Code sets
        *(["--effort", effort] if effort in subscription_brain.EFFORT else []),
    ]


def _run_process(
    argv: list[str],
    input_text: str,
    cwd: Path,
    env: dict,
    stop: Any,
    time_limit: float,
    on_line: Callable[[str], object] | None = None,
    abort_reason: Callable[[], str] = lambda: "",
) -> tuple[str, str, str]:
    """Starts a process, writes the input, reads line by line.

    Emergency stop, time limit or `abort_reason()` end it including its children. Returns (whole
    output, error text, reason for the abort: '', 'gestoppt', 'zeit' or one of its own).
    """
    process: Any = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=0x08000000 if sys.platform == "win32" else 0,
    )
    errors: list[str] = []
    outcome = {"art": ""}
    start = time.monotonic()
    reader = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
    reader.start()

    def watch() -> None:
        while process.poll() is None:
            if stop.is_set():
                outcome["art"] = "gestoppt"
            elif time.monotonic() - start > time_limit:
                outcome["art"] = "zeit"
            elif own := abort_reason():
                outcome["art"] = own
            if outcome["art"]:
                subscription_brain.terminate(process)
                return
            time.sleep(0.05)

    threading.Thread(target=watch, daemon=True).start()
    output = []
    try:
        with contextlib.suppress(OSError):
            process.stdin.write(input_text)
            process.stdin.close()
        for line in process.stdout:
            output.append(line)
            if on_line:
                on_line(line)
        process.wait()
        reader.join(timeout=3)
    finally:
        subscription_brain.terminate(process)
    return "".join(output), " ".join(errors), outcome["art"]


def ask_cli(
    claude: list[str],
    model: str,
    system: str,
    text: str,
    folder: Path,
    account: str,
    stop: Any,
    time_limit: float = 120,
) -> str:
    """A simple call of Claude Code without tools (splitting, summarising).

    Returns the text of the answer; raises Stopped or OSError with a sentence.
    """
    folder.mkdir(parents=True, exist_ok=True)
    # as a file like subscription_brain.py: long arguments are delicate on Windows
    system_file = folder / f"frage-{os.getpid()}-{secrets.token_hex(4)}.txt"
    system_file.write_text(system, encoding="utf-8")
    argv = [
        *claude,
        "-p",
        "--output-format",
        "json",
        "--no-session-persistence",
        "--strict-mcp-config",
        "--tools",
        "",
        # splitting and summarising need no long thinking: otherwise it took 13 to 26 s
        "--permission-mode",
        "dontAsk",
        "--system-prompt-file",
        str(system_file),
        "--model",
        model,
        "--effort",
        "low",
    ]
    try:
        output, error_output, reason = _run_process(
            argv, text, folder, subscription_brain.environment(account), stop, time_limit
        )
    finally:
        system_file.unlink(missing_ok=True)
    if reason == "gestoppt":
        raise Stopped("Notstopp")
    if reason == "zeit":
        raise OSError(f"Claude Code antwortete nicht in {time_limit:.0f} Sekunden")
    for result in _results(output):
        if result.get("is_error") or result.get("subtype") != "success":
            raise OSError(
                f"Claude Code meldet: {str(result.get('result') or result.get('subtype'))[:160]}"
            )
        return str(result.get("result") or "")
    raise OSError(f"Claude Code brach ab: {error_output.strip()[-160:] or 'ohne Meldung'}")


def _results(output: str) -> list[dict]:
    """Entries of type result from the output of --output-format json: an object, a list or line by
    line (the exact form has only been seen with one version, so all three).
    """
    candidates: list = []
    try:
        whole = json.loads(output)
        candidates = whole if isinstance(whole, list) else [whole]
    except ValueError:
        for line in output.strip().splitlines():
            try:
                candidates.append(json.loads(line))
            except ValueError:
                continue
    return [
        entry
        for entry in reversed(candidates)
        if isinstance(entry, dict) and entry.get("type") == "result"
    ]


class CliHelper:
    """A helper with the subscription: own MCP endpoint, own claude -p process.

    `helper` is a swarm.Helper whose _w_ methods (with gatekeeper) carry out the calls; its own loop
    with the API does not run here.
    """

    def __init__(
        self,
        helper: Any,
        claude: list[str],
        model: str,
        folder: Path,
        account: str = "privat",
        effort: str | None = None,
        max_steps: int = MAX_STEPS,
        time_limit: float = MAX_TIME_S,
        silent_s: float = SILENT_S,
    ) -> None:
        self.helper, self.claude, self.model, self.account, self.effort = (
            helper,
            claude,
            model,
            account,
            effort,
        )
        self.data, self.max_steps, self.time_limit = Path(folder), max_steps, time_limit
        self.finished: str | None = None
        self.sources: list[str] = []
        self.missing, self.steps, self.silent_s = "", 0, silent_s
        # what sets the limit, as soon as it knows; may it only deliver now; how often it has tried
        # something else since
        self.warned, self.is_closing, self.refused_since = "", False, 0
        # when something last came from it; is a tool running right now (perhaps a card is up)?
        self.last_sign, self.is_working = time.monotonic(), False
        helper.max_rounds, helper.time_limit, helper.ends_when_stuck = (
            max_steps + 1,
            time_limit,
            True,
        )

    def _execute(self, name: str, arguments: dict) -> tuple[str, bool]:
        self.is_working = True
        try:
            return self._one_step(name, arguments)
        finally:
            self.last_sign, self.is_working = time.monotonic(), False

    def _one_step(self, name: str, arguments: dict) -> tuple[str, bool]:
        from .swarm import ONLY_FINISH, WARN_BEFORE, closing_note, delivered

        if name == "fertig":
            if not isinstance(arguments.get("ergebnis"), str):
                return "Feld 'ergebnis' (Text) fehlt.", True
            self.finished, self.sources, self.missing = delivered(arguments, self.helper.progress)
            return "OK. Damit ist Ihr Teilauftrag beendet.", False
        if self.is_closing:
            self.refused_since += 1
            return ONLY_FINISH, True
        text, error = self._do(name, arguments)
        self.steps += 1
        remaining, why = self.helper.remaining(self.steps)
        self.is_closing, self.warned = remaining <= 0, why if remaining <= WARN_BEFORE else ""
        return text + closing_note(remaining, why), error

    def _abort_reason(self) -> str:
        """Does the process have to go without having delivered? Never while a card is up."""
        if self.is_working:
            return ""
        # delivered: nobody reads what it says after that, and it cost a round every time
        if self.finished is not None:
            return "fertig" if time.monotonic() - self.last_sign > 0.3 else ""
        if self.refused_since >= AFTER_THE_END:
            return self.warned
        if time.monotonic() - self.last_sign > self.silent_s:
            return "still"
        return "zeit" if self.helper.used() > self.time_limit + GRACE_S else ""

    def _do(self, name: str, arguments: dict) -> tuple[str, bool]:
        try:
            return self.helper.run_tool(name, arguments), False
        except Stopped:
            raise
        except WrongInput as error:
            return str(error), True
        except Exception as error:  # errors of the browser: Claude should read again
            from .swarm import foreign

            return f"Browser: {foreign(error, 300)}. Mit lies_seite neu ansehen.", True

    def run(self) -> HelperResult:
        from .swarm import HELPER_SYSTEM, HELPER_TOOLS, HelperResult, shorten

        start = time.monotonic()
        helper = self.helper

        helper.start = self.last_sign = start

        def finish(
            kind: str,
            text: str,
            rounds: int = 0,
            reason: str = "",
            sources: list | tuple = (),
            missing: str = "",
        ) -> HelperResult:
            is_partial = False
            if kind in ("grenze", "fehler") or not text:
                text, is_partial = helper.with_notes(text or "Kein Ergebnis.")
            # with the subscription there is no money budget (budget 0)
            return HelperResult(
                helper.number,
                helper.part.title,
                kind,
                text,
                rounds,
                0.0,
                round(time.monotonic() - start, 2),
                reason,
                missing=missing,
                sources=list(sources),
                is_partial=is_partial,
            )

        try:
            first = f"Teilauftrag: {helper.part.task}"
            if helper.part.start_url:
                try:
                    first += "\n\nIch habe die Startseite schon geöffnet:\n" + helper._w_oeffne_url(
                        helper.part.start_url
                    )
                except Stopped:
                    raise
                except Exception as error:
                    first += f"\n\nDie Startadresse ging nicht: {shorten(error, 200)}"
        except Stopped:
            return finish("gestoppt", "Angehalten.")
        folder = self.data / "schwarm"
        folder.mkdir(parents=True, exist_ok=True)
        service = ToolService(
            None,
            helper.log,
            max_calls=self.max_steps * 2 + 20,
            own_tools=mcp_tools(HELPER_TOOLS),
            execute=self._execute,
            name=SERVER,
        ).start()
        # a file of its own for every helper: four run at the same time
        run_id = f"{os.getpid()}-{helper.number}-{secrets.token_hex(4)}"
        mcp_file, system_file = folder / f"mcp-{run_id}.json", folder / f"system-{run_id}.txt"
        try:
            mcp_file.write_text(json.dumps(service.client_config()), encoding="utf-8")
            with contextlib.suppress(OSError):
                os.chmod(mcp_file, 0o600)
            system_file.write_text(HELPER_SYSTEM + CLI_EXTRA, encoding="utf-8")

            def on_sentence(sentence: str) -> None:
                helper.last = sentence
                helper.report("arbeitet", shorten(sentence, 60))

            run = subscription_brain.Run(on_sentence)

            def on_line(line: str) -> None:
                self.last_sign = time.monotonic()
                run.on_line(line)

            helper.report("arbeitet", "startet Claude Code")
            argv = command_line(
                self.claude,
                self.model,
                system_file,
                mcp_file,
                [tool["name"] for tool in HELPER_TOOLS],
                self.effort,
            )
            try:
                _output, error_output, reason = _run_process(
                    argv,
                    first,
                    folder,
                    subscription_brain.environment(self.account),
                    helper.stop,
                    float("inf"),
                    on_line=on_line,
                    abort_reason=lambda: "gestoppt" if service.stopped else self._abort_reason(),
                )
            except OSError as error:
                return finish(
                    "fehler", f"Claude Code liess sich nicht starten ({type(error).__name__})."
                )
        finally:
            service.close()
            mcp_file.unlink(missing_ok=True)
            system_file.unlink(missing_ok=True)
        if helper.stop.is_set():
            return finish("gestoppt", "Angehalten.", run.calls)
        if self.finished is not None:
            return finish(
                "fertig",
                self.finished,
                run.calls,
                self.warned if self.missing else "",
                self.sources,
                self.missing,
            )
        if reason in LIMITS:
            return finish("grenze", LIMITS[reason], run.calls, reason)
        if service.stopped:
            return finish(
                "grenze",
                f"Angehalten: {service.stopped}.",
                run.calls,
                "aktionen" if "Schritte" in service.stopped else "",
            )
        outcome = run.result
        if outcome is None:
            if sentence := subscription_brain.error_reason(error_output, run.quota, run.error_kind)[
                1
            ]:
                return finish("fehler", sentence, run.calls)
            return finish(
                "fehler",
                f"Claude Code brach ab: {error_output.strip()[-160:] or 'ohne Meldung'}",
                run.calls,
            )
        if outcome.get("subtype") == "success" and not outcome.get("is_error"):
            return finish("fertig", str(outcome.get("result") or "").strip(), run.calls)
        text = str(outcome.get("result") or outcome.get("subtype") or "")
        if sentence := subscription_brain.error_reason(text, run.quota, run.error_kind)[1]:
            return finish("fehler", sentence, run.calls)
        return finish(
            "fehler", f"Claude Code meldet: {text[:160] or 'Fehler ohne Text'}", run.calls
        )
