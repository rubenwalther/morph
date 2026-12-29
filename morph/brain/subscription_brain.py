"""The brain on the subscription: Claude Code (claude -p) thinks, and its tools come from this
process through the MCP service.

The same interface as api_brain.ApiBrain: run_task(text) returns a result, `history` and `report` as
there. The costs do not go into the cost book, they count towards the quota of the subscription;
what Claude Code states as costs is only in the log. It has run on a real Windows PC (measured on
21.12.); the tests here use stand-ins for claude -p (tests/test_abo.py).

Warming up (Claude Code takes 1.8 to 2.1 s to start, measured on the PC): `warm_up()` starts the
next Claude Code while nothing is going on, with the same options and `--input-format stream-json`.
It waits for its first message on stdin; the task then goes in as one JSON line, and stdin is closed
("Closing the stream tells the CLI to finish the current turn and exit", text in Claude Code
2.1.353). Never two tasks in the same process. If the warm one no longer fits (model, account,
service) or has died, the task runs as before: Claude Code is started only now and gets the task as
text.

Thinking ahead (read_ahead.py): with a second warm Claude Code in reserve, the first one gets its
message while the user is still speaking, and waits at a gate in the tool service for the finished
sentence.

Checked on 22.12. with the real Claude Code 2.1.353 against a fake API on 127.0.0.1 (no account): a
warm one sends the API no request before its message, it accepts the JSON line with the image, and a
call may wait at the gate for 60 s.

Level of thinking per task: it needs no new process. A line control_request goes in before the
message (level_line), and Claude Code 2.1.353 changes over in about 20 ms. Checked against a fake
API: output_config.effort of the request was the new level afterwards, "max" as well. In the middle
of a task the same line has no effect, there the old level held to the end.
"""

from __future__ import annotations

import base64
import contextlib
import datetime as dt
import json
import math
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ..common.costs import price
from ..common.event_log import place_of
from ..common.texts import T, base_language
from ..overlay.pointing import spoken_sentences
from ..tools.tool_kinds import SELF_CHECKED, closes_safely
from ..tools.tool_list import LIST_VERSION
from . import read_ahead
from .api_brain import (
    SYSTEM,
    TaskResult,
    language_line,
    reply_language,
    system_prompt,
    time_line,
    time_report,
)
from .effort import care_for, choice_for, rank
from .live_drawing import LiveDrawer
from .sentence_stream import strip_thinking
from .tool_service import TOOL_TIMEOUT_MS, ToolService, do_nothing, full_names

# twice as long for thorough thinking; waiting for the user's card and for the helpers does not
# count
TIMEOUT_S = 300
TIMEOUT_FACTOR = {"high": 2, "xhigh": 3, "max": 4}
# A warm Claude Code may stay completely silent for this long after the message, then the task runs
# cold. In 378 tasks on the PC the first line came after 0.4 s at most (2.2 s if it was only just
# starting)
ACKNOWLEDGED_WITHIN_S = 5.0
# if it did not accept the first image, it goes without one for this long; the second time four
# times as long
IMAGE_OFF_S = 600.0
# if it gave a sign after the message (init), it is working on it and only Anthropic is slow: do not
# throw it away and begin again
STARTED_WITHIN_S = 20.0
# before that, init of old versions can come from the start itself and proves nothing
SETTLED_S = 3.0
# the task waits at most this long for an image that is just being taken for thinking ahead
IMAGE_WAIT_S = 0.5
# if it is older, Claude gets a new one with the sentence: a single typed line is not noticed when
# comparing
IMAGE_HOLDS_S = 10.0
# if the tool service still hangs on the last task for this long, there is a new one
SERVICE_WAIT_S = 3.0
# claude --help (Claude Code 2.1.353): "--effort <level>  Effort level for the current session (low,
# medium, high, xhigh, max)". It is the same as output_config.effort on the API way.
EFFORT = ("low", "medium", "high", "xhigh", "max")
# claude --help: "--input-format <format>  Input format (only works with --print): "text" (default),
# or "stream-json" (realtime streaming input)" and "--replay-user-messages  Re-emit user messages
# from stdin back on stdout for acknowledgment (only works with --input-format=stream-json and
# --output-format=stream-json)". The acknowledgment shows that it has the message.
STREAM_OPTIONS = ("--input-format", "stream-json", "--replay-user-messages")
# "--include-partial-messages  Include partial message chunks as they arrive": so it speaks the
# first sentence while Claude is still writing (sentence_stream.py). Their form, seen with Claude
# Code: {"type": "stream_event", "event": {"type": "content_block_delta", ...}}
PARTIAL_OPTION = "--include-partial-messages"
NOT_PASSED_ON = (
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "CLAUDE_CODE_OAUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
)
SUBSCRIPTION_ADDITION = """

Hier auf dem Abo-Weg
- Ihre Werkzeuge heissen mcp__dirigent__<name>, etwa mcp__dirigent__screenshot, mcp__dirigent__left_click, mcp__dirigent__oeffne. Andere gibt es nicht.
- Sehen Sie in Ihrer Nachricht kein Bild, machen Sie zuerst eines mit mcp__dirigent__screenshot, ausser der Auftrag braucht keinen Bildschirm."""  # noqa: E501


def command_line(
    claude: list[str],
    model: str,
    system_file: Path,
    config_file: Path,
    level: str | None = None,
    takes_stream: bool = False,
    with_partial: bool = False,
) -> list[str]:
    """level from [gehirn] goes along as --effort; anything unknown leaves the option out (then the
    default of Claude Code holds). takes_stream: for the warm process, which gets its task as a
    JSON line on stdin (otherwise all the same).
    """
    return [
        *claude,
        "-p",
        "--output-format",
        "stream-json",
        "--verbose",
        "--no-session-persistence",
        "--mcp-config",
        str(config_file),
        "--strict-mcp-config",
        "--tools",
        "",
        "--allowedTools",
        "mcp__dirigent__*",
        "--permission-mode",
        "dontAsk",
        "--system-prompt-file",
        str(system_file),
        "--model",
        model,
        *(["--effort", level] if level in EFFORT else []),
        *(STREAM_OPTIONS if takes_stream else ()),
        *((PARTIAL_OPTION,) if with_partial else ()),
    ]


def message_line(
    text: str, image: bytes | None = None, folder_text: str = "", ttl: str = "1h"
) -> str:
    """The task for a warm Claude Code: exactly one JSON line with a line end ("exactly one
    StdinMessage per line", Claude Code 2.1.353). If its form is not accepted, there is no
    acknowledgment, and the task runs cold as before.

    image: the first screenshot as JPEG, in front of the text, as an image block of the Anthropic
    Messages API. If it is not accepted, it goes without an image from then on (without_image).

    folder_text: the whole folder (documents.py), even before the image and with its own mark for
    the cache: everything up to there is the same with the next question and need not be read again.
    Checked with Claude Code 2.1.353 against a fake API: it passes the mark on unchanged and sets
    three itself (four are allowed), and on the subscription its own last one hour. That is why ttl
    is "1h": the API refuses a shorter one in front of a longer one. If it goes wrong, see
    SubscriptionBrain._folder_refused.
    """
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    if image:
        content.insert(
            0,
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": "image/jpeg",
                    "data": base64.b64encode(image).decode(),
                },
            },
        )
    if folder_text:
        content.insert(
            0,
            {
                "type": "text",
                "text": folder_text,
                "cache_control": {"type": "ephemeral", **({"ttl": ttl} if ttl != "5m" else {})},
            },
        )
    return (
        json.dumps(
            {"type": "user", "message": {"role": "user", "content": content}}, ensure_ascii=False
        )
        + "\n"
    )


def level_line(level: str) -> str:
    """Changes the level of a waiting Claude Code: one line in front of the message
    (control_request, apply_flag_settings).
    """
    return (
        json.dumps(
            {
                "type": "control_request",
                "request_id": f"stufe-{secrets.token_hex(3)}",
                "request": {"subtype": "apply_flag_settings", "settings": {"effortLevel": level}},
            }
        )
        + "\n"
    )


def switch_level(process: ClaudeProcess, level: str | None) -> str:
    """What has to go in front of the message so that this process works on this level; "" if it is
    on it already. Afterwards it counts as set.
    """
    if level not in EFFORT or level == getattr(process, "level", level):
        return ""
    process.level = level
    return level_line(level)


def has_started(raw: str) -> bool:
    """The line init. Since 2.1.353 it only comes after the message."""
    return '"init"' in raw and '"system"' in raw


def is_acknowledged(raw: str) -> bool:
    """Does this line show that Claude Code has the message?

    Either the message sent back (--replay-user-messages) or anything that only comes afterwards.
    The line init alone does not: it can come while nothing is going on.
    """
    try:
        event = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(event, dict):
        return False
    return event.get("type") in ("user", "assistant", "result", "stream_event") or (
        event.get("type") == "system" and event.get("subtype") != "init"
    )


def effort_unknown(error: str) -> bool:
    """Older versions of Claude Code do not know --effort and end with 'unknown option'."""
    lowered = error.lower()
    return "effort" in lowered and any(
        word in lowered for word in ("unknown option", "unknown argument", "unrecognized")
    )


def partial_unknown(error: str) -> bool:
    lowered = error.lower()
    return PARTIAL_OPTION.lstrip("-") in lowered and any(
        word in lowered for word in ("unknown option", "unknown argument", "unrecognized")
    )


def switching_unknown(error: str) -> bool:
    return any(
        word in error.lower()
        for word in ("control_request", "control request", "apply_flag_settings")
    )


def stream_unknown(error: str) -> bool:
    """Does this version of Claude Code not know how to be warmed up (input as stream-json,
    acknowledgment)?
    """
    lowered = error.lower()
    return any(
        word in lowered for word in ("input-format", "replay-user-messages", "stream-json")
    ) and any(
        word in lowered
        for word in ("unknown option", "unknown argument", "unrecognized", "invalid", "only works")
    )


def environment(account: str = "privat") -> dict[str, str]:
    """Without API keys in the environment, otherwise Claude Code would use the API instead of the
    subscription. The second account (configuration.SECOND_ACCOUNT) has a configuration folder
    and a sign-in of its own (~/.claude-<value>).
    """
    from ..common.configuration import SECOND_ACCOUNT

    env = {
        name: value
        for name, value in os.environ.items()
        if name not in NOT_PASSED_ON and name != "CLAUDE_CONFIG_DIR"
    }
    # Tool inputs as they are written instead of in one go at the end (live_drawing.py). Checked
    # with Claude Code 2.1.353 against a fake API: it sets eager_input_streaming on every tool and
    # passes the pieces on at once. Anthropic then no longer checks the JSON; Claude Code itself
    # drops broken input (no call arrives), and the tools check everything else anyway.
    env.setdefault("CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING", "1")
    env["MCP_TOOL_TIMEOUT"] = str(TOOL_TIMEOUT_MS)
    if account == SECOND_ACCOUNT:
        env["CLAUDE_CONFIG_DIR"] = str(Path.home() / f".claude-{SECOND_ACCOUNT}")
    return env


def find_claude() -> list[str] | None:
    path = shutil.which("claude")
    if path is None and sys.platform == "win32":  # the usual place of the installer
        candidate = Path.home() / ".local" / "bin" / "claude.exe"
        path = str(candidate) if candidate.exists() else None
    return [path] if path else None


def terminate(proc: subprocess.Popen) -> None:
    """End Claude Code and its child processes. Never wait without a time limit."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        with contextlib.suppress(OSError, subprocess.TimeoutExpired):
            subprocess.run(
                ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                capture_output=True,
                creationflags=0x08000000,
                timeout=10,
            )
    else:
        proc.terminate()
    try:
        proc.wait(timeout=3)
    except subprocess.TimeoutExpired:
        proc.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=3)


def _dismiss(process: ClaudeProcess) -> None:
    """It has answered.

    The result does not wait until Windows has ended it and its children (taskkill); only the key to
    the service goes away at once.
    """
    _remove_file(getattr(process, "config_file", None))
    _end_in_background(process)


def _remove_file(file: Path | None) -> None:
    """If Claude Code or a virus scanner still holds it open, it stays: the key in it only counts as
    long as this service runs.
    """
    with contextlib.suppress(OSError):
        if file is not None:
            file.unlink(missing_ok=True)


def _end_in_background(process: ClaudeProcess) -> threading.Thread:
    thread = threading.Thread(target=process.end, daemon=True)
    thread.start()
    return thread


class ClaudeProcess:
    """A running Claude Code.

    Two readers fetch stdout (each line with its time into a queue) and stderr even while nothing is
    going on: no pipe fills up, and the task can read with a time limit instead of hanging on a
    line.
    """

    def __init__(
        self,
        proc: subprocess.Popen,
        config_file: Path | None,
        key: tuple,
        takes_stream: bool,
        clock: Callable[[], float] = time.monotonic,
        level: str | None = None,
        run_id: str = "",
    ) -> None:
        self.proc, self.config_file, self.key, self.takes_stream, self.clock, self.level = (
            proc,
            config_file,
            key,
            takes_stream,
            clock,
            level,
        )
        self.run_id = run_id  # by this the tool service recognises its calls
        self.since = clock()
        self.lines: queue.Queue = queue.Queue()
        self.errors: list[str] = []
        self._error_thread = threading.Thread(target=self._read_errors, daemon=True)
        self._error_thread.start()
        threading.Thread(target=self._read_output, daemon=True).start()

    def _read_output(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            for line in self.proc.stdout or ():
                self.lines.put((self.clock(), line))
        self.lines.put((self.clock(), None))  # end of the output

    def _read_errors(self) -> None:
        with contextlib.suppress(OSError, ValueError):
            for line in self.proc.stderr or ():
                self.errors.append(line)
                if len(self.errors) > 400:
                    del self.errors[:200]

    def error_text(self, wait_s: float = 0.0) -> str:
        if wait_s:
            # otherwise the error message is sometimes still missing when it is looked at
            self._error_thread.join(timeout=wait_s)
        return "".join(self.errors)[-600:]

    def is_alive(self) -> bool:
        return self.proc.poll() is None

    def send(self, tool_input: str) -> bool:
        """The task goes in and stdin is closed.

        A warm Claude Code then finishes its one round and ends.
        """
        if (stdin := self.proc.stdin) is None:
            return False
        try:
            stdin.write(tool_input)
            stdin.flush()
            stdin.close()
            return True
        except (OSError, ValueError):
            return False

    def end(self) -> None:
        try:
            terminate(self.proc)
        finally:
            _remove_file(self.config_file)


# -- "Wie viel Kontingent habe ich noch?" ---------------------------------------------------------
# their names in Claude Code; the second one is a guess
WINDOWS = {"five_hour": ("five_hour", "5h"), "seven_day": ("seven_day", "7d", "weekly")}


def _number(value: object) -> float | None:
    return (
        float(value)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
        else None
    )


def _timestamp(value: object) -> float | None:
    """Unix time in seconds or milliseconds."""
    seconds = _number(value)
    return (
        None if seconds is None or seconds <= 0 else seconds / 1000 if seconds > 1e11 else seconds
    )


def _when(value: object, now: float, days: int = 30, language: str | None = None) -> str:
    """ "18:30 Uhr" in local time, with the day of the week from half a day on; "" without a usable
    value or if it is more than this many days ahead.
    """
    seconds = _timestamp(value)
    if seconds is None or not now < seconds < now + days * 86400:
        return ""
    local = dt.datetime.fromtimestamp(seconds)
    return (
        T("kontingent.uhr", language, uhr=f"{local:%H:%M}")
        if seconds - now < 43200
        else T(
            "kontingent.tag",
            language,
            tag=T("kontingent.tage", language).split("|")[local.weekday()],
            uhr=f"{local:%H:%M}",
        )
    )


def _renewed_at(value: object, now: float) -> str:
    """ " (neu ab 18:30 Uhr)"; "" without a usable value."""
    return T("kontingent.neu", wann=when) if (when := _when(value, now)) else ""


def quota_sentence(quota: Any, now: float | None = None) -> str:
    """One sentence from the last rate_limit_event.

    The fields belong to Claude Code and may be missing or look different: then it says less, never
    anything wrong.
    """
    now = time.time() if now is None else now
    if not isinstance(quota, dict) or not quota:
        return T("kontingent.unbekannt")
    until, parts = _timestamp(quota.get("resetsAt")), []
    is_used_up = quota.get("status") == "rejected"
    if is_used_up and (until is None or until > now):
        return T("kontingent.leer", neu=_renewed_at(until, now))
    every = quota.get("unifiedWindows")
    if not isinstance(every, dict):  # only the window that counts right now
        every = {str(quota.get("rateLimitType")): quota}
    for name, names in WINDOWS.items():
        window: dict = next(
            (every[known_name] for known_name in names if isinstance(every.get(known_name), dict)),
            {},
        )
        until, share = _timestamp(window.get("resetsAt")), _number(window.get("utilization"))
        if until is not None and until <= now:
            parts.append(T(f"kontingent.{name}.erneuert"))
        elif share is not None and share >= 0:
            percent = share if share > 2 else share * 100  # Claude Code reports 0.01 for 1 percent
            parts.append(
                T(
                    f"kontingent.{name}",
                    n=max(round(percent), 1) if percent else 0,
                    neu=_renewed_at(until, now),
                )
            )
    return (
        T("kontingent.satz", teile=", ".join(parts))
        if parts
        else T(
            "kontingent.ohne_zahl"
            if str(quota.get("status")).startswith("allowed")
            else "kontingent.unbekannt"
        )
    )


# -- why a task failed ----------------------------------------------------------------------------
# Claude Code says it in an English sentence, and names a kind in the state of the subscription
# (rate_limit_event) and in its reply (error). The sentence alone is misleading: "temporarily
# limiting requests (not your usage limit)" is a short slowdown and not a used-up quota. The
# patterns are meant for the sentences of the program (read in Claude Code 2.1.357 and in the log),
# never for those of the user. First comes what means the subscription or the slowdown: there too a
# request exceeds something ("request would exceed"), only not the length
_REASONS = (
    ("drossel", r"not your usage limit"),
    (
        "kontingent",
        r"\b(?:hit|reached|exceeded) your\b(?:(?!\brate\b|\bper\b).){0,40}\blimit|\b(?:usage|"
        r"session|weekly|monthly|hour) limit (?:reached|hit)|\bout of (?:\w+ )?usage"
        r"|(?<!\brate[ -])\blimit reached\W+resets\b|\bexceeds? your\b.{0,40}\bbudget",
    ),
    ("drossel", r"temporarily limiting|too many requests|\brate.?limit|\b429\b"),
    (
        "zu_lang",
        r"\b(?:prompt|input|context|request|conversation)\b.{0,40}\b(?:too (?:long|large)|"
        r"exceeds?\b)|\bcontext (?:limit|window)|too many total text bytes",
    ),
    ("antwort_zu_lang", r"output token"),
    ("guthaben", r"credit balance"),
    (
        "abgemeldet",
        r"not logged in|not signed in|/login\b|\blog in\b|\bapi key\b|authenticat|\boauth\b|"
        r"error:? 401\b",
    ),
    ("ueberlastet", r"overloaded|high load|\b529\b"),
)
# the same words for a single model ("Fable limit reached"). Without the kind it says too little:
# "Subagent nesting limit reached"
_USED_UP = re.compile(r"(?<!\brate[ -])\blimit (?:reached|hit)\b", re.I)
_KINDS = {
    "authentication_failed": "abgemeldet",
    "billing_error": "guthaben",
    "max_output_tokens": "antwort_zu_lang",
    "overloaded": "ueberlastet",
}
_SENTENCES = {
    "kontingent": "abo.kontingent",
    "drossel": "hirn.bremst",
    "ueberlastet": "hirn.ueberlastet",
    "zu_lang": "abo.zu_lang",
    "antwort_zu_lang": "hirn.zu_lang",
    "guthaben": "hirn.kein_guthaben",
    "abgemeldet": "abo.abgemeldet",
}
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_RESETS = re.compile(
    r"\bresets?\b(?: at)?\s+(?:([a-z]{3})[a-z]*\.? (\d{1,2})(?:,|"
    r" at)*\s+)?(\d{1,2})(?::(\d\d))?\s*([ap]m)?\b",
    re.I,
)
# if the sentence names a time that has only just passed, it does not mean tomorrow
JUST_PASSED_S = 600.0


def _from_message(message: str, now: float) -> float | None:
    """ "resets 6pm (Europe/Zurich)", "resets Dec 27, 9am": when, in local time, because Claude Code
    runs on the same PC. None if there is nothing usable.
    """
    if (match := _RESETS.search(message)) is None:
        return None
    month, day, hour, minute, half = (
        match[1],
        match[2],
        int(match[3]),
        int(match[4] or 0),
        (match[5] or "").lower(),
    )
    if half and not 1 <= hour <= 12 or not half and match[4] is None:
        return None
    local = dt.datetime.fromtimestamp(now)
    try:
        at = local.replace(
            hour=hour % 12 + 12 * (half == "pm") if half else hour,
            minute=minute,
            second=0,
            microsecond=0,
        )
        if month:
            at = at.replace(day=1, month=_MONTHS.index(month.lower()) + 1).replace(day=int(day))
            at = at.replace(year=at.year + (at < local - dt.timedelta(days=180)))
        elif (local - at).total_seconds() > JUST_PASSED_S:
            at += dt.timedelta(days=1)
    except ValueError:
        return None
    return at.timestamp()


def error_reason(
    message: str, quota: Any = None, kind: str = "", now: float | None = None
) -> tuple[str, str]:
    """(keyword for the log, sentence for the user).

    quota: what Claude Code reported about the subscription in this run; kind: "error" of its reply.
    "unbekannt" has no sentence: then what Claude Code itself wrote counts. German like all
    sentences about the end of a task, texts.translate turns them into English.
    """
    now = time.time() if now is None else now
    # refused means that the quota is gone, unless it goes on with extra credit
    is_used_up = (
        isinstance(quota, dict)
        and quota.get("status") == "rejected"
        and not quota.get("isUsingOverage")
    )
    word = next(
        (candidate for candidate, pattern in _REASONS if re.search(pattern, message, re.I)), ""
    )
    # the kind knows better than the sentence: refused because it was too much. If the sentence says
    # when it goes on, it is the quota
    if kind == "rate_limit" and word not in ("kontingent", "drossel"):
        word = (
            "kontingent"
            if _USED_UP.search(message) or _from_message(message, now) is not None
            else "drossel"
        )
    word = word or ("kontingent" if is_used_up else _KINDS.get(kind, "unbekannt"))
    if is_used_up and word == "drossel":
        word = "kontingent"
    if word == "unbekannt":
        return word, ""
    sentence = T(_SENTENCES[word], "de")
    if word == "kontingent":
        from_when = _timestamp(quota.get("resetsAt")) if is_used_up else _from_message(message, now)
        from_when = _from_message(message, now) if from_when is None else from_when
        # never a minute too early, and "Donnerstag" only means the next one
        if when := _when(
            from_when if from_when is None else math.ceil(min(from_when, 1e11) / 60) * 60,
            now,
            days=6,
            language="de",
        ):
            sentence = f"{sentence} {T('abo.wieder_ab', 'de', wann=when)}"
    return word, sentence


# a reply may end with these if it also says something and has fertig: true (as in
# ApiBrain.run_task)
CLOSING = ("zeichne", "zeige", "merkzettel", "tafel")
# the stream may be behind the call it announces by this much (it is read in another thread)
KNOWN_WITHIN_S = 0.3
# a call that could be the last one waits at most this long for Claude to finish writing the reply
CLOSING_WAIT_S = 1.0


class Reply:
    """The reply that Claude is writing right now.

    Claude Code runs every call as soon as it is written, one after the other, and sends Claude the
    results only when all of them are there (checked with Claude Code 2.1.353). From the stream
    Morph knows in advance what is still to come. Read in the thread of the task, asked from the
    tool service.
    """

    def __init__(self) -> None:
        self._new = threading.Condition()
        self.number, self.text = 0, ""
        self.calls: list[tuple[str, str]] = []  # (id, name) in their order
        self.is_complete = False  # nothing more comes
        self._reply_of: dict[str, int] = {}  # id -> which reply it was in
        # id -> (name, input, succeeded), in the whole task
        self.done: dict[str, tuple[str, dict, bool]] = {}
        # over all replies
        self.usage = dict.fromkeys(
            (
                "input_tokens",
                "cache_read_input_tokens",
                "cache_creation_input_tokens",
                "output_tokens",
            ),
            0,
        )
        self._this_reply: dict = {}

    def on_event(self, event: dict) -> None:
        kind = event.get("type")
        with self._new:
            if kind == "message_start":
                self.number, self.calls, self.text, self.is_complete, self._this_reply = (
                    self.number + 1,
                    [],
                    "",
                    False,
                    {},
                )
                self._count((event.get("message") or {}).get("usage"))
            elif kind == "content_block_start" and isinstance(
                block := event.get("content_block"), dict
            ):
                if block.get("type") == "tool_use":
                    self.calls.append(
                        (str(block.get("id")), str(block.get("name") or "").rpartition("__")[2])
                    )
                    self._reply_of[str(block.get("id"))] = self.number
                elif block.get("type") == "text" and self.text:
                    self.text += " "
            elif (
                kind == "content_block_delta"
                and (delta := event.get("delta") or {}).get("type") == "text_delta"
            ):
                self.text += str(delta.get("text") or "")
            elif kind == "message_delta":
                self._count(event.get("usage"))
            elif kind == "message_stop":
                self.is_complete = True
            self._new.notify_all()

    def _count(self, usage: Any) -> None:
        for name in self.usage if isinstance(usage, dict) else ():
            # message_delta gives the total of the whole reply, not the increase
            if isinstance(usage.get(name), int):
                self.usage[name] += usage[name] - self._this_reply.get(name, 0)
                self._this_reply[name] = usage[name]

    def following(self, call_id: str) -> str:
        """Which call comes after this one in the same reply; "" if Claude has not begun one yet.

        Only asks, never waits.
        """
        with self._new:
            i = next((i for i, (known, _) in enumerate(self.calls) if known == call_id), None)
            return self.calls[i + 1][1] if i is not None and i + 1 < len(self.calls) else ""

    def reply_of(self, call_id: str | None) -> int | None:
        """Which reply this call is in, counted from 1; None: unknown."""
        if call_id is None:
            return None
        with self._new:
            if call_id in self._reply_of or self._knows(call_id):
                return self._reply_of.get(call_id)
            return None

    def _knows(self, call_id: str | None) -> bool:
        """Is this call in the running reply? Called with the lock held."""
        return call_id is not None and self._new.wait_for(
            lambda: any(known == call_id for known, _ in self.calls), KNOWN_WITHIN_S
        )

    def closing_sentence(
        self,
        call_id: str | None,
        name: str,
        tool_input: dict,
        succeeded: bool,
        from_program: str = "",
    ) -> str | None:
        """A call has run. The closing sentence if everything is done and said with it, otherwise
        None. The same rule as on the API way.

        from_program: with this sentence the program itself says what happened (tool dateien), or OK
        if it looked and it worked (SELF_CHECKED).
        """
        with self._new:
            if call_id is None:
                return None
            # the program looked for itself whether it worked
            succeeded = succeeded and (
                name not in SELF_CHECKED
                or name == "warte_bis"
                and tool_input.get("fertig") is not True
                or bool(from_program)
            )
            self.done[call_id] = (name, tool_input, succeeded)
            if not succeeded or not (
                name in ("erklaere", "vorschlag")
                or name in (*CLOSING, *SELF_CHECKED, "fuehre", "dateien")
                and any(given.get("fertig") is True for _, given, _ in self.done.values())
            ):
                return None
            if not self._knows(call_id) or not self._new.wait_for(
                lambda: self.is_complete or self.calls[-1:] != [(call_id, name)], CLOSING_WAIT_S
            ):
                return None
            if self.calls[-1:] != [(call_id, name)] or any(
                known not in self.done for known, _ in self.calls
            ):
                return None
            every, sentence = (
                [self.done[known] for known, _ in self.calls],
                strip_thinking(self.text),
            )
        if not all(worked for _, _, worked in every):
            return None
        # it never costs another round: what would hold without it, holds
        if not (every := [done for done in every if done[0] != "vorschlag"]):
            return sentence or None
        if len(every) == 1 and name == "erklaere":
            # the teacher closes with the question
            return str(tool_input.get("frage") or "").strip() or None
        if len(every) == 1 and name == "fuehre":
            return str(tool_input.get("satz") or "").strip() or sentence or None
        if len(every) == 1 and name == "zeige" and (spoken := spoken_sentences(tool_input)):
            # the program has spoken it already, at each place
            return " ".join(filter(None, (sentence, spoken)))
        if name == "dateien":
            return (
                from_program or None
                if tool_input.get("fertig") is True
                and all(other == "dateien" for other, _, _ in every)
                else None
            )
        if name in SELF_CHECKED:
            return (
                (sentence or from_program)
                if tool_input.get("fertig") is True
                and closes_safely([other for other, _, _ in every])
                else None
            )
        finished = [given.get("fertig") for _, given, _ in every]
        return (
            sentence
            if sentence
            and all(other in (*CLOSING, "austausch") for other, _, _ in every)
            and True in finished
            and False not in finished
            else None
        )


class Run:
    """Evaluates the stream-json lines of one run."""

    def __init__(
        self,
        report: Callable[[str], object],
        on_thinking: Callable[[str], object] | None = None,
        start: float | None = None,
        server: str = "dirigent",
        stream: Any = None,
        on_quota: Callable[[Any], object] | None = None,
        drawer: Any = None,
    ) -> None:
        self.drawer = drawer  # live_drawing.LiveDrawer: draws while Claude is still writing
        self.report, self.on_thinking = report, on_thinking
        self.result: dict | None = None  # the line with the result
        self.calls = 0
        self.texts: list[str] = []
        self.start = time.monotonic() if start is None else start
        self.start_s: float | None = None
        self.first_s: float | None = None
        self.server, self.service_failed = server, False
        # sentence_stream.SentenceStream; on_quota gets what Claude Code reports about the quota of
        # the subscription
        self.stream, self.on_quota = stream, on_quota
        # calls from before the sentence (read_ahead.py): they are not part of the task
        self.before: set[str] = set()
        self.reply = Reply()
        # what it is doing right now, for the bubble: denkt, schreibt:<tool>, spricht, ueberlast
        self.phase = ""
        # how often Anthropic refused; this version does not change the level
        self.overloads, self.level_refused = 0, False
        # what this run reported about the subscription, and the kind of error at the last reply:
        # both for error_reason
        self.quota: Any = None
        self.error_kind = ""

    def on_line(self, raw: str, at: float | None = None) -> None:
        """at: when the line came. What came before the task (warm) counts as 0 seconds."""
        try:
            event = json.loads(raw)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        since = round(max((time.monotonic() if at is None else at) - self.start, 0.0), 2)
        if self.start_s is None and event.get("type") == "system":
            self.start_s = since
        if event.get("type") == "system" and event.get("subtype") == "init":
            # if Claude Code does not reach the tool service, it would have no tools
            for server in event.get("mcp_servers") or []:
                if (
                    isinstance(server, dict)
                    and server.get("name") == self.server
                    and server.get("status") == "failed"
                ):
                    self.service_failed = True
        if event.get("type") == "stream_event":
            self._on_event(event.get("event"))
            return
        if event.get("type") == "system" and event.get("subtype") == "api_retry":
            self.overloads, self.phase = self.overloads + 1, "ueberlast"
        if (
            event.get("type") == "control_response"
            and (event.get("response") or {}).get("subtype") == "error"
        ):
            self.level_refused = True
        if event.get("type") == "rate_limit_event":
            self.quota = event.get("rate_limit_info")
            if self.on_quota:
                self.on_quota(self.quota)
        if event.get("type") == "user" and self.drawer is not None:
            self.drawer.on_results(
                [
                    block.get("tool_use_id")
                    for block in (event.get("message") or {}).get("content") or []
                    if isinstance(block, dict) and block.get("type") == "tool_result"
                ]
            )
        content = (
            (event.get("message") or {}).get("content") or []
            if event.get("type") == "assistant"
            else []
        )
        if self.before and any(
            isinstance(block, dict) and block.get("id") in self.before for block in content
        ):
            return
        if self.first_s is None and event.get("type") == "assistant":
            self.first_s = since
        if event.get("type") == "assistant":
            self.error_kind = str(event.get("error") or "")
            texts = [
                block.get("text", "").strip()
                for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            ]
            calls = [
                block
                for block in content
                if isinstance(block, dict) and block.get("type") == "tool_use"
            ]
            if self.on_thinking:
                for block in content:
                    if (
                        isinstance(block, dict)
                        and block.get("type") == "thinking"
                        and block.get("thinking")
                    ):
                        self.on_thinking(block["thinking"])
            self.calls += len(calls)
            sentence = strip_thinking(" ".join(text for text in texts if text))
            if sentence:
                self.texts.append(sentence)
                # otherwise the stream decides what of it is meant for the user (sentence_stream.py)
                if calls and not (self.stream is not None and self.stream.enabled):
                    self.report(sentence)
        elif event.get("type") == "result":
            self.result = event

    def _on_event(self, event: Any) -> None:
        """A piece of the reply while it is being written.

        Skip what is unknown: the whole text comes afterwards anyway.
        """
        if not isinstance(event, dict):
            return
        self.reply.on_event(event)
        if self.drawer is not None:
            self.drawer.on_event(event)
            self.drawer.tools.reflex_preview.event(event)
            self.drawer.tools.busy_sign.event(event)
        if event.get("type") == "content_block_start" and isinstance(
            block := event.get("content_block"), dict
        ):
            self.phase = {
                "thinking": "denkt",
                "tool_use": "schreibt:" + str(block.get("name") or "").rpartition("__")[2],
            }.get(str(block.get("type")), "spricht")
        elif event.get("type") == "message_start":
            self.phase = ""
        if self.stream is None:
            return
        if event.get("type") == "message_start":
            self.stream.start_reply()
        elif (
            event.get("type") == "content_block_start"
            and (event.get("content_block") or {}).get("type") == "tool_use"
        ):
            self.stream.on_tool_call(
                str(event["content_block"].get("name") or "").rpartition("__")[2]
            )
        elif event.get("type") == "message_stop":
            self.stream.finish_reply()
        elif event.get("type") == "content_block_start":
            self.stream.add_text(" ")  # two text blocks are two sentences
        elif (
            event.get("type") == "content_block_delta"
            and (event.get("delta") or {}).get("type") == "text_delta"
        ):
            self.stream.add_text(str(event["delta"].get("text") or ""))


class _TryAgainError(Exception):
    """The attempt has done nothing and may be repeated: without --effort, cold instead of warm, or
    on the fastest level ("Schneller!").
    """

    def __init__(self, how: str) -> None:
        super().__init__(how)
        self.how = how


class SubscriptionBrain:
    def __init__(
        self,
        tools: Any,
        config: Any,
        log: Any,
        data: Path,
        report: Callable[[str], object] = lambda text: None,
        claude: list[str] | None = None,
        service: ToolService | None = None,
    ) -> None:
        self.tools, self.config, self.log, self.report = tools, config, log, report
        self.data = Path(data).resolve() / "abo"
        # an empty working folder: Claude Code reads no CLAUDE.md there
        self.data.mkdir(parents=True, exist_ok=True)
        self.claude = claude
        self.service = (
            service or ToolService(tools, log, max_calls=2 * config["gehirn"]["max_runden"]).start()
        )
        self.history: list[tuple[float, str, str]] = []
        # sentence_stream.SentenceStream: speaks while Claude is still writing
        self.stream: Any = None
        # gets the state of the subscription after every task
        self.on_quota: Callable[[Any], object] | None = None
        # debugging: gets the summary of Claude's thinking
        self.on_thinking: Callable[[str], object] | None = None
        # set if this version of Claude Code does not know --include-partial-messages
        self.without_partial = False
        self.without_effort = False  # set if this version of Claude Code does not know --effort
        # set if the level of a waiting Claude Code cannot be changed: then each level needs a new
        # one
        self.cannot_switch_level = False
        self._current_run: Run | None = None
        self._silent_count = 0  # so often in a row the warm one stayed silent
        # set if warming up does not work with this version: then as before
        self.cannot_warm_up = False
        self._image_off_until, self._image_off_count = float("-inf"), 0  # see without_image
        self.drawer = tools.drawer = LiveDrawer(
            tools, log, is_enabled=lambda: config["gehirn"].get("mitzeichnen", True) is not False
        )
        # connected with a Claude chat (claude_sessions.Session): every task branches off it afresh
        self.session: Any = None
        self.clock = time.monotonic
        # Claude Code did not reach the service: a new one before the next task
        self._renew_service = False
        self._warm: ClaudeProcess | None = None
        # the second one: only with it does Claude begin while the user is still speaking
        # (read_ahead.py)
        self._reserve: ClaudeProcess | None = None
        self._attempt: read_ahead.Attempt | None = None
        self._process_lock = threading.Lock()  # for all three
        # never two shots at once: if the sentence comes while the image for thinking ahead is being
        # taken, the task takes that one
        self._image_lock = threading.Lock()
        # how long the whole folder stays in the cache (message_line); "": this version does not
        # take it like that, then Claude searches in it
        self._folder_ttl = "1h"
        self._closed = False  # ended: start nothing any more
        self.system_file = self.data / "system.txt"
        self.write_instructions()

    def write_instructions(self) -> None:
        """The instructions for Claude Code (--system-prompt-file) in the language that is set;
        written again after a change of language (a warm Claude Code has read the old ones and is
        thrown away).
        """
        self.system_file.write_text(
            full_names(system_prompt(base_language(), SYSTEM + SUBSCRIPTION_ADDITION)),
            encoding="utf-8",
        )

    def _prompt(self, text: str, marking: Any = None, view: Any = None) -> str:
        """view: the first image comes with the message (only if warm); then the text gives its
        size.
        """
        return "\n".join([*self._parts(text, marking, view), f"Auftrag: {text}"])

    def _parts(
        self, text: str | None, marking: Any = None, view: Any = None, ahead: dict | None = None
    ) -> list[str]:
        """Everything except the task.

        text None: the user is still speaking, and `ahead` is the image for it
        (Toolbox.early_image). What is known only with the sentence is then missing and comes with
        it: the language of the reply, and the drawings, because what was up only briefly goes away
        with the task.
        """
        windows, number = (
            (self.tools.first_window_text(), getattr(self.tools.eyes, "number", 0) or 0)
            if ahead is None
            else (ahead["fenster"], ahead["nummer"])
        )
        parts = [time_line(), f"Offene Fenster: {windows}"]
        if view is not None:
            parts.append(
                f"Bild: Das Bild in dieser Nachricht ist der aktuelle Bildschirm {number}, "
                f"{view.image_width}x"
                f"{view.image_height} Pixel. Koordinaten beziehen sich darauf. Zu Beginn kein "
                f"screenshot."
            )
        recent = [(asked, said) for at, asked, said in self.history if time.monotonic() - at < 600]
        if recent:
            parts.append(
                "Vorher:\n"
                + "\n".join(f"- Nutzer: {asked}\n  Sie: {said}" for asked, said in recent)
            )
        if text is not None and (drawings := self.tools.drawings_text()):
            parts.append(drawings)
        if knowledge := getattr(self.tools, "knowledge_text", lambda: "")():
            parts.append(knowledge)
        if interjection := getattr(self.tools, "interjection_text", lambda: "")():
            parts.append(interjection)
        if work_screen := getattr(self.tools, "work_screen_text", lambda: "")():
            parts.append(work_screen)
        if marking:
            from ..overlay.circled_area import addition_text

            parts.append(
                addition_text(
                    marking,
                    self.tools.eyes.screen(),
                    getattr(self.tools.eyes, "image_tokens", None),
                )
            )
        if text is not None:
            parts += language_line(reply_language(text))
        if self.session is not None:
            from ..chats.claude_sessions import session_hint

            parts.append(session_hint(self.session))
        if text is not None and (care := care_for(self.tools)):
            parts.append(care)
        return parts

    # -- the whole folder in front of the message (documents.py) ----------------------------------
    def _up_front(self, ahead: bool = False) -> str:
        """Only for a warm one: the other gets its task as plain text, where there would be no
        cache.
        """
        if (
            not self._folder_ttl
            or self.session is not None
            or (fetch := getattr(self.tools, "folder_up_front", None)) is None
        ):
            self._without_folder()
            return ""
        folder_text: str = fetch(ahead=ahead)
        return folder_text

    def _without_folder(self) -> None:
        getattr(self.tools, "without_folder", lambda: None)()

    def _folder_refused(self, reason: str) -> bool:
        """Did the API refuse the message because of the folder?

        At first it is the duration (outside the subscription five minutes hold), after that it just
        does not work.
        """
        is_about_cache = re.search(r"cache_control|\bttl\b", reason, re.I)
        if not self._folder_ttl or not (
            is_about_cache
            or re.search(r"prompt is too long|too[ _]large|exceeds the maximum", reason, re.I)
        ):
            return False
        self._folder_ttl = "5m" if self._folder_ttl == "1h" and is_about_cache else ""
        self.log.write("zusatz_weg", name="ordner", grund=reason[:200])
        return True

    def connect(self, session: Any) -> None:
        """From now on answer with the history of this chat; None: without it again."""
        self.session = session
        self.discard()  # the warm one does not know it (or still knows it)

    # -- processes: warm or cold ------------------------------------------------------------------
    def _level(self) -> str | None:
        return None if self.without_effort else choice_for(self.tools, self.config).level

    @property
    def phase(self) -> str:
        """What Claude is doing in the running task (Run.phase)."""
        run = self._current_run
        return "" if run is None else run.phase or ("startet" if run.start_s is None else "")

    def _key(self, claude: list[str], level: str | None) -> tuple:
        """What a warm process has to have in common with the task.

        If one of these changes, it is thrown away. The level is only part of it if it cannot be
        changed.
        """
        known_level = level if level in EFFORT else None
        return (
            tuple(claude),
            self.config["gehirn"]["modell"],
            self.config["gehirn"].get("konto", "privat"),
            known_level if self.cannot_switch_level else known_level is not None,
            self.without_partial,
            self.service.url,
            self.service.token,
            getattr(self.session, "id", None),
            LIST_VERSION[0],
        )

    def _start(self, claude: list[str], level: str | None, takes_stream: bool) -> ClaudeProcess:
        # one for each process: the warm one lives longer
        config_file = self.data / f"mcp-{os.getpid()}-{secrets.token_hex(4)}.json"
        run_id = secrets.token_hex(8)
        config_file.write_text(json.dumps(self.service.client_config(run_id)), encoding="utf-8")
        with contextlib.suppress(OSError):
            os.chmod(config_file, 0o600)
        try:
            call = command_line(
                claude,
                self.config["gehirn"]["modell"],
                self.system_file,
                config_file,
                level,
                takes_stream,
                not self.without_partial and self.stream is not None,
            )
            if self.session is not None:
                from ..chats.claude_sessions import branch_command

                call = branch_command(call, self.session)
            proc = subprocess.Popen(
                call,
                cwd=self.data,
                env=environment(self.config["gehirn"].get("konto", "privat")),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                creationflags=0x08000000 if sys.platform == "win32" else 0,
            )
        except (OSError, ValueError):
            _remove_file(config_file)
            raise
        return ClaudeProcess(
            proc,
            config_file,
            self._key(claude, level),
            takes_stream,
            self.clock,
            level if level in EFFORT else None,
            run_id,
        )

    def warm_up(self, reserve: bool = False) -> bool:
        """Starts the next Claude Code now (after the program has started and after every task).

        It loads and then waits for its message. Returns True if one is ready. Off with [gehirn]
        vorwaermen = false. reserve: also the second one, for thinking ahead.
        """
        if self.cannot_warm_up or not self.config["gehirn"].get("vorwaermen", True):
            return False
        # it would read the history now, and the latest from the chat would be missing
        if self.session is not None:
            return False
        claude = self.claude or find_claude()
        if not claude or not self.service.is_alive():
            return False
        level = self._level()
        outdated: list[ClaudeProcess] = []
        if (attempt := self._attempt) is not None and attempt.process.key != self._key(
            claude, attempt.step
        ):
            self.drop_attempt("veraltet", attempt)
        try:
            with self._process_lock:
                if self._closed:
                    return False
                key = self._key(claude, level)
                for slot in ("_warm", "_reserve"):  # what no longer fits or has died
                    if (process := getattr(self, slot)) is not None and not (
                        process.is_alive() and process.key == key
                    ):
                        setattr(self, slot, None)
                        outdated.append(process)
                if self._warm is None:
                    self._warm, self._reserve = self._reserve, None
                # never more than two, even if one of them is reading already
                slot = (
                    "_warm"
                    if self._warm is None
                    else "_reserve"
                    if reserve and self._reserve is None and self._attempt is None
                    else ""
                )
                if not slot:
                    return True
                try:
                    setattr(self, slot, self._start(claude, level, takes_stream=True))
                except OSError as error:
                    self.log.write(
                        "vorwaermen_fehler", grund=f"{type(error).__name__}: {error}"[:200]
                    )
                    return False
        finally:
            for process in outdated:
                process.end()
        self.log.write(
            "vorgewaermt",
            modell=self.config["gehirn"]["modell"],
            konto=self.config["gehirn"].get("konto", "privat"),
            **({"reserve": True} if slot == "_reserve" else {}),
        )
        return True

    def discard(self) -> None:
        """End everything that is warm (change of the way, end of Morph), also an attempt that is
        still waiting for its sentence.
        """
        attempt = self.drop_attempt("verworfen")
        with self._process_lock:
            outdated, self._warm, self._reserve = (
                [process for process in (self._warm, self._reserve) if process is not None],
                None,
                None,
            )
        # side by side: on Windows each of them takes a while to end
        for thread in [*([attempt] if attempt else []), *map(_end_in_background, outdated)]:
            thread.join()
        if outdated:
            self.log.write("vorwaermen_weg", grund="verworfen")

    @property
    def is_warm(self) -> bool:
        warm = self._warm
        return warm is not None and warm.is_alive()

    def close(self) -> None:
        """End everything of this way: the warm Claude Code and the tool service."""
        self._closed = True
        self.discard()
        self.service.close()

    @property
    def without_image(self) -> bool:
        """Does Claude Code refuse the first image in the message at the moment?

        Warming up goes on. Only for a while: if it once died for another reason, every task until
        the next start would otherwise lose the first image and thinking ahead. If this version
        really cannot do it, it is tried less and less often.
        """
        return self.clock() < self._image_off_until

    @without_image.setter
    def without_image(self, off: bool) -> None:
        self._image_off_count = self._image_off_count + 1 if off else 0
        self._image_off_until = (
            self.clock() + min(IMAGE_OFF_S * 4 ** (self._image_off_count - 1), 86400)
            if off
            else float("-inf")
        )

    # -- thinking ahead (read_ahead.py): Claude reads while the user is still speaking ------------
    def loading_left_s(self) -> float:
        """How long the warm Claude Code still takes to load."""
        warm = self._warm
        return 0.0 if warm is None else read_ahead.READY_S - (self.clock() - warm.since)

    def can_think_ahead(self) -> bool:
        """Could Claude begin right now?

        Only if a loaded one is left for the ordinary way: then an attempt that is thrown away costs
        no time. Asked by the ear as long as somebody speaks: only calculates, never waits.
        """
        warm, reserve, now = self._warm, self._reserve, self.clock()
        return (
            self._attempt is None
            and warm is not None
            and reserve is not None
            and now - warm.since >= read_ahead.READY_S
            and now - reserve.since >= read_ahead.READY_S
            and self.stream is not None
            and not (self.without_partial or self.without_image)
            and bool(self.config["gehirn"].get("vorab_bild", True))
        )

    def think_ahead(self) -> bool:
        """Give the warm Claude Code everything except the task.

        In a thread of its own; an error here only throws the attempt away.
        """
        claude = self.claude or find_claude()
        with self._process_lock:
            if not claude or not self.can_think_ahead():
                return False
            level = self._level()  # the one that holds without knowing the sentence
            key = self._key(claude, level)
            warm, reserve = self._warm, self._reserve
            if (
                warm is None
                or reserve is None
                or any(
                    not (process.is_alive() and process.key == key) for process in (warm, reserve)
                )
            ):
                return False
            attempt = self._attempt = read_ahead.Attempt(warm, self.service, self.clock, level)
            self._warm, self._reserve = reserve, None
            # before the message: there is no moment in which it could act
            attempt.service.gates[attempt.process.run_id] = attempt.gate
        try:
            with self._image_lock:
                # the sentence was faster
                attempt.image = self.tools.early_image() if self._attempt is attempt else None
            if attempt.image is None:
                raise OSError("kein Bild")
            # if the last question was about the folder, Claude reads it while the user is still
            # speaking
            attempt.folder_text = self._up_front(ahead=True)
            attempt.parts = self._parts(None, view=attempt.image["abbild"], ahead=attempt.image)
            request = read_ahead.REQUEST.format(code=getattr(self.tools, "interjection_code", ""))
            if not attempt.process.send(
                switch_level(attempt.process, attempt.step)
                + message_line(
                    "\n".join([*attempt.parts, request]),
                    attempt.image["jpeg"],
                    attempt.folder_text,
                    self._folder_ttl,
                )
            ):
                raise OSError("Claude Code nimmt nichts an")
            attempt.sent_at = self.clock()
        except Exception as error:
            self.drop_attempt(f"{type(error).__name__}: {error}"[:120], attempt)
            return False
        timer = threading.Timer(read_ahead.EXPIRES_S, self._expire, (attempt,))
        timer.daemon = True
        timer.start()
        return True

    def _expire(self, attempt: read_ahead.Attempt) -> None:
        if self.drop_attempt("kein Auftrag", attempt) is not None:
            self.warm_up(reserve=True)

    def _level_suffices(self, attempt: read_ahead.Attempt, level: str | None) -> bool:
        """The one place where the sentence decides about the level: Claude read on the level that
        held without it. If the sentence asks for more ("Überleg gut"), the task begins again on
        the right one. Less is no reason: one that has read everything already is faster all the
        same.
        """
        return rank(attempt.step) >= rank(level)

    def drop_attempt(
        self, reason: str, only: read_ahead.Attempt | None = None
    ) -> threading.Thread | None:
        """Quietly throw the attempt away: stop, expiry, change of model or language, end.

        only: only if it is still this one. Does not wait; the thread ends when Claude Code is gone.
        """
        with self._process_lock:
            if self._attempt is None or only is not None and self._attempt is not only:
                return None
            attempt, self._attempt = self._attempt, None
        return self._discard_attempt(attempt, reason)

    def _discard_attempt(self, attempt: read_ahead.Attempt, reason: str) -> threading.Thread:
        # first of all: its call behind the gate would otherwise get into the next task
        attempt.gate.open(read_ahead.STOPPED)
        attempt.service.gates.pop(attempt.process.run_id, None)
        self.log.write("voraus", ergebnis="verworfen", grund=reason, **attempt.times(self.clock()))
        return _end_in_background(attempt.process)

    def _take_attempt(
        self, claude: list[str], level: str | None, marking: Any = None, folder_text: str = ""
    ) -> read_ahead.Attempt | None:
        """The sentence is there: the attempt if it waits at the gate and still fits, otherwise None
        (then it runs as without it).
        """
        with self._process_lock:
            attempt, self._attempt = self._attempt, None
        if attempt is None:
            return None
        long_task = self.tools.features.long_task
        reason = (
            "Markierung"
            if marking is not None
            else "langer Auftrag"
            if long_task is not None and long_task.is_running
            else "veraltet"
            if attempt.process.key != self._key(claude, attempt.step)
            else "andere Denkstufe"
            if not self._level_suffices(attempt, level)
            else "kaum begonnen"
            if attempt.sent_at is None
            # another task never gets to see the user's documents
            else "der Ordner fehlt"
            if folder_text and attempt.folder_text != folder_text
            else "der Ordner gehört nicht dazu"
            if attempt.folder_text and not folder_text
            else ""
        )
        wait_s = 0.0
        while not reason:
            attempt.read(wait_s)
            if self.tools.stop.is_set():
                reason = "gestoppt"
            elif attempt.gate.wrong_call:
                reason = f"anderer Aufruf: {attempt.gate.wrong_call}"
            elif attempt.step_refused:
                self.cannot_switch_level, reason = True, "Denkstufe nicht umgestellt"
            elif attempt.is_dead or not attempt.process.is_alive():
                reason = "nicht gewartet"
            elif len(attempt.calls) > 1:
                reason = "mehr als ein Aufruf"
            elif attempt.is_waiting():
                return attempt
            # Claude is not writing yet: from the beginning it is just as fast or faster
            elif attempt.began_at is None:
                reason = "kaum begonnen"
            # it needs less for the one call: it is thinking or talking
            elif self.clock() - attempt.began_at > read_ahead.PATIENCE_S:
                reason = "zu langsam"
            wait_s = 0.02
        self._discard_attempt(attempt, reason)
        return None

    def _hand_over_sentence(self, attempt: read_ahead.Attempt, text: str, run: Run) -> bool:
        """The gate opens: Claude gets the finished sentence and what has changed since its message.

        False: it was closed already.
        """
        now, tools, new = self.clock(), self.tools, None
        try:
            image_holds = now - attempt.since <= IMAGE_HOLDS_S and tools.early_image_holds(
                attempt.image
            )
            new = None if image_holds else self._first_image()
            parts = [
                part
                for part in self._parts(text, view=tools.view if image_holds else None)
                if part not in attempt.parts
            ]
        # the ordinary way reports what is wrong; here nothing may be left hanging
        except Exception:
            self._discard_attempt(attempt, "Fehler")
            raise
        if not image_holds:
            parts.append(
                "Bild: Der Bildschirm sieht inzwischen anders aus. "
                + (
                    "Zuerst mcp__dirigent__screenshot."
                    if new is None
                    else f"Es gilt das neue Bild hier, Bildschirm "
                    f"{getattr(tools.eyes, 'number', 0) or 0}, "
                    f"{tools.view.image_width}x{tools.view.image_height} Pixel."
                )
            )
        # Its sign last: what follows are the user's words, and the window titles in the parts
        # before it can be written by any web page
        content = [
            {
                "type": "text",
                "text": "\n".join(
                    [
                        *parts,
                        f"[Zuruf {getattr(tools, 'interjection_code', '')}] Der Nutzer hat "
                        f"ausgeredet.",
                        f"Auftrag: {text}",
                    ]
                ),
            }
        ]
        if new is not None:
            content.append(
                {"type": "image", "data": base64.b64encode(new).decode(), "mimeType": "image/jpeg"}
            )
        run.before, run.start_s = attempt.calls, 0.0  # it has been running for long
        attempt.service.gates.pop(attempt.process.run_id, None)
        # from now on it counts like any other, with gatekeeper, card and emergency stop
        self.service.run_id = attempt.process.run_id
        if not attempt.gate.open({"content": content, "isError": False}):
            self.service.run_id = ""  # at once: until it has ended, it could still act otherwise
            self._discard_attempt(attempt, "zu spät")
            return False
        self.log.write(
            "voraus", ergebnis="genutzt", neues_bild=not image_holds, **attempt.times(now)
        )
        # the next sentence should find two again
        threading.Thread(target=self._refill, daemon=True).start()
        return True

    def _refill(self) -> None:
        try:
            self.warm_up(reserve=True)
        except Exception as error:  # only speed: must never hold anything up
            self.log.write("vorwaermen_fehler", grund=repr(error)[:200])

    def _take_warm(self, key: tuple) -> ClaudeProcess | None:
        with self._process_lock:
            warm, self._warm, self._reserve = self._warm, self._reserve, None
        if warm is None:
            return None
        if warm.is_alive() and warm.key == key:
            return warm
        is_dead = not warm.is_alive()
        error = warm.error_text(1.0) if is_dead else ""
        warm.end()
        if is_dead and partial_unknown(error):
            self.without_partial = True
        elif is_dead and stream_unknown(error):
            self.cannot_warm_up = True  # this version cannot do it: from now on as before
        self.log.write(
            "vorwaermen_weg", grund="beendet" if is_dead else "veraltet", fehler=error[-200:]
        )
        return self._take_warm(key)  # the reserve, if there is one

    def _ready_service(self) -> None:
        """The tool service has to be running and must no longer hang on a call of the last task (a
        card after the timeout, for example). Otherwise there is a new one, with a new port and a
        new token.
        """
        if (
            not self._renew_service
            and self.service.is_alive()
            and self.service.new_task(wait_s=SERVICE_WAIT_S)
        ):
            return
        old = self.service
        self.log.write(
            "dienst_neu",
            grund="nicht erreicht"
            if self._renew_service
            else "tot"
            if not old.is_alive()
            else "haengt am letzten Auftrag",
        )
        self._renew_service = False
        self.service = ToolService(self.tools, self.log, max_calls=old.max_calls).start()
        self.discard()  # the warm one only knows the old service
        threading.Thread(target=old.close, daemon=True).start()

    def _stop_leftovers(self, reason: str) -> None:
        """If a task ends in the middle of a tool (timeout, error): what is still running in the
        service, an open card for example, stops at once and blocks nothing any more. The stop
        holds until the next task.
        """
        self.service.cancel(reason)
        if not self.service.active:
            return
        # after an emergency stop it is set already: the next task clears it, so every call must
        # have seen it before
        self.tools.stop.set()
        until = self.clock() + 2.0
        while self.service.active and self.clock() < until:
            time.sleep(0.05)
        self.log.write("abo_nachlauf", grund=reason, noch_aktiv=self.service.active)

    # -- one task ---------------------------------------------------------------------------------
    def run_task(self, text: str, marking: Any = None) -> TaskResult:
        start = self.clock()
        cold = False
        while True:
            try:
                return self._try(text, marking, start, cold)
            except _TryAgainError as again:
                cold = cold or again.how == "kalt"

    def _try(self, text: str, marking: Any, start: float, cold: bool) -> TaskResult:
        # what the user says stays word for word
        if text.startswith("(Vom Programm, nicht vom Nutzer:)"):
            text = full_names(text)
        self.tools.new_task()
        level, choice = self._level(), choice_for(self.tools, self.config)
        timeout_s = TIMEOUT_S * TIMEOUT_FACTOR.get(level or "", 1)
        run = Run(
            self.report,
            self.on_thinking,
            start=start,
            server=self.service.name,
            stream=self.stream,
            on_quota=self.on_quota,
            drawer=self.drawer,
        )
        self._current_run = run
        self.drawer.start_task()
        info = {
            "vorgewaermt": False,
            "bereit_s": 0.0,
            "modell": self.config["gehirn"]["modell"],
            "stufe": level,
            "stufe_grund": choice.reason,
            "art": choice.kind,
        }

        def finish(kind: str, sentence: str) -> TaskResult:
            cost = (run.result or {}).get("total_cost_usd")
            usage: dict = (run.result or {}).get("usage") or {}
            tokens_in = sum(
                int(usage.get(field) or 0)
                for field in (
                    "input_tokens",
                    "cache_read_input_tokens",
                    "cache_creation_input_tokens",
                )
            )
            outcome = TaskResult(
                kind,
                sentence,
                run.calls,
                0.0,
                round(self.clock() - start, 2),
                tokens_in,
                int(usage.get("output_tokens") or 0),
                float(cost) if isinstance(cost, (int, float)) else None,
            )
            # On the subscription the time of the model is not measured directly: everything except
            # the tools (including the start of Claude Code)
            tool_times = self.tools.task_times
            elsewhere = sum(
                tool_times.get(name, 0.0)
                for name in ("aktionen_s", "bild_s", "ruhe_s", "karte_s", "warten_s")
            )
            outcome.times = time_report(
                outcome.seconds,
                {"modell_s": max(outcome.seconds - elsewhere, 0.0), "erstes_s": run.first_s or 0.0},
                tool_times,
            )
            outcome.times["start_s"] = run.start_s or 0.0
            outcome.times.update(
                self.tools.sentence_times(
                    start + run.first_s if run.first_s is not None else None, self.clock()
                )
            )
            info["runden"], info["aus_tokens"] = outcome.rounds, outcome.tokens_out
            # how often it asked Claude, and what of it came from the cache: that shows whether
            # bundling and history cost anything
            if run.reply.number:
                info["anfragen"], info["aus_speicher"], info["neu_gelesen"] = (
                    run.reply.number,
                    run.reply.usage["cache_read_input_tokens"],
                    run.reply.usage["input_tokens"]
                    + run.reply.usage["cache_creation_input_tokens"],
                )
            if (run.result or {}).get("eigenes_ende"):
                # without the round in which Claude would only have said the same again
                info["eigenes_ende"] = True
            # shows whether it was thinking or writing
            if (
                thinking_tokens := (usage.get("output_tokens_details") or {}).get("thinking_tokens")
            ) is not None:
                info["denk_tokens"] = thinking_tokens
            if run.overloads:
                info["ueberlast"] = run.overloads
            self.log.write("tempo", weg="abo", **outcome.times, **info)
            self.log.write(
                "ende",
                art=kind,
                runden=outcome.rounds,
                usd=0.0,
                sekunden=outcome.seconds,
                weg="abo",
                abo_kosten_usd=cost,
                **({"grund": sentence} if kind != "fertig" else {}),
            )
            note = sentence if kind == "fertig" else f"(nicht fertig: {sentence})"
            self.history = (self.history + [(time.monotonic(), text, note)])[-3:]
            self._current_run = None
            return outcome

        try:
            return self._run(text, marking, start, cold, level, timeout_s, run, info, finish)
        except _TryAgainError:
            raise
        except Exception as error:  # never end in silence: every outcome is said
            self.log.write(
                "programmfehler", grund=repr(error)[:300], wo="abo", stelle=place_of(error)
            )
            self._stop_leftovers("Programmfehler")
            return finish(
                "fehler",
                f"Auf dem Abo-Weg ist ein Programmfehler passiert ({type(error).__name__}), ich "
                f"habe angehalten. "
                "Details im Protokoll.",
            )

    def _run(
        self,
        text: str,
        marking: Any,
        start: float,
        cold: bool,
        level: str | None,
        timeout_s: float,
        run: Run,
        info: dict[str, Any],
        finish: Callable[[str, str], TaskResult],
    ) -> TaskResult:
        claude = self.claude or find_claude()
        if not claude:
            return finish("fehler", "Claude Code ist auf diesem PC nicht installiert.")
        self._ready_service()
        key = self._key(claude, level)
        folder_text = "" if cold else self._up_front()
        attempt = None if cold else self._take_attempt(claude, level, marking, folder_text)
        if attempt is not None and not self._hand_over_sentence(attempt, text, run):
            attempt = None
        warm = None if cold or attempt is not None else self._take_warm(key)
        process: ClaudeProcess
        image, switched = None, ""
        # Claude has read everything except the sentence, and now it has that too
        if attempt is not None:
            process = attempt.process
            info |= {
                "vorgewaermt": True,
                "bereit_s": round(attempt.since - process.since, 1),
                "mit_bild": True,
                "voraus": True,
                "stufe": attempt.step,
            }
            # it thinks as thoroughly as it began
            image, tool_input, timeout_s = (
                (attempt.image or {}).get("jpeg"),
                None,
                max(timeout_s, TIMEOUT_S * TIMEOUT_FACTOR.get(attempt.step or "", 1)),
            )
        elif warm is not None:
            process = warm
            info["vorgewaermt"], info["bereit_s"] = True, round(start - process.since, 1)
            if not self.without_image and self.config["gehirn"].get("vorab_bild", True):
                # saves the first round, in which Claude would otherwise call screenshot
                image = self._first_image()
            info["mit_bild"] = image is not None
            tool_input = message_line(
                self._prompt(text, marking, self.tools.view if image else None),
                image,
                folder_text,
                self._folder_ttl,
            )
            level_before, switched = getattr(process, "level", None), switch_level(process, level)
            tool_input = switched + tool_input
        else:
            try:
                process = self._start(claude, level, takes_stream=False)
            except OSError as failure:
                return finish(
                    "fehler", f"Claude Code liess sich nicht starten ({type(failure).__name__})."
                )
            self._without_folder()
            folder_text = ""
            tool_input = self._prompt(text, marking)
        # If there was one in reserve, the next one loads while this one works: then a sentence
        # right afterwards finds two again (every fifth one in the log came less than 10 s after the
        # last task, and loading both one after the other takes about 5 s on the PC)
        afterwards = (
            self._refill
            if attempt is None and info["vorgewaermt"] and self._warm is not None
            else None
        )
        reason = self._read(process, tool_input, run, start, timeout_s, afterwards)
        self.drawer.cancel(reason or "Ende")  # a call that is not here now does not come any more
        succeeded = (
            run.result is not None
            and run.result.get("subtype") == "success"
            and not run.result.get("is_error")
        )
        error = "" if succeeded else process.error_text(3.0 if run.result is None else 0.2)
        # otherwise the user would hear it twice
        nothing_done = (
            run.result is None
            and run.calls == 0
            and run.first_s is None
            and not (run.stream is not None and run.stream.has_spoken_in_task)
            and not self.drawer.has_spoken
        )

        # "Schneller!" while it was still thinking hard: again on the fastest level, that is done
        # sooner
        if reason == "eilig":
            self.log.write("abgekuerzt", stufe=level, sekunden=round(self.clock() - start, 1))
            raise _TryAgainError("eilig")
        is_dead = nothing_done and reason == ""
        # this version cannot do it: from now on each level has its own process
        if switched and (
            run.level_refused
            or is_dead
            and (switching_unknown(error) or image is None and not partial_unknown(error))
        ):
            self.cannot_switch_level = True
            self.log.write("zusatz_weg", name="stufe", grund=error[-200:])
            if nothing_done:
                raise _TryAgainError("kalt")
            info["stufe"] = level_before
        if nothing_done and not self.without_partial and partial_unknown(error):
            # an older version: then it speaks only at the end, as before
            self.without_partial = True
            self.log.write("zusatz_weg", name="teile", grund=error[-200:])
            raise _TryAgainError("kalt")
        # it died or froze with the sentence in its hands: from the beginning, with the other warm
        # one
        if attempt is not None and nothing_done and reason in ("", "stumm"):
            self.log.write(
                "voraus", ergebnis="verworfen", grund=reason or "beendet", fehler=error[-200:]
            )
            raise _TryAgainError("ohne Versuch")
        if process.takes_stream and nothing_done and reason in ("", "stumm"):
            # The warm Claude Code did not take the message: once cold, as before. Never after a
            # tool. If there was an image, it is the first suspect: from now on without one, warming
            # up goes on. Being silent once means nothing yet: on 22.12. a single dropout cost every
            # task its first image until the next start.
            self._silent_count += reason == "stumm"
            if reason == "stumm" and self._silent_count < 2:
                pass
            elif image is not None:
                self.without_image = True
                self.log.write(
                    "vorab_bild_aus", grund=reason or "ohne Ergebnis", fehler=error[-200:]
                )
            elif reason == "stumm" or stream_unknown(error):
                self.cannot_warm_up = True
            self.log.write(
                "vorwaermen_kalt",
                grund=reason or "ohne Ergebnis",
                fehler=error[-200:],
                begonnen=run.start_s is not None,
            )
            raise _TryAgainError("kalt")
        if process.takes_stream and not nothing_done:
            self._silent_count = 0
            if succeeded and image is not None:
                self.without_image = False  # it takes it: a crash from before no longer counts
        if reason == "gestoppt":
            if self.service.limit_reached:
                return finish(
                    "grenze",
                    f"Ich habe nach {self.service.max_calls} Aktionen aufgehört, weil ein Auftrag "
                    f"höchstens so "
                    "viele haben darf. Sagen Sie mir, wie es weitergehen soll.",
                )
            self._stop_leftovers("Notstopp")
            return finish("gestoppt", self.service.stopped or "Notstopp")
        if reason == "zeit":
            self._stop_leftovers("Zeitgrenze")
            duration = (
                f"{timeout_s // 60} Minuten" if timeout_s >= 120 else f"{timeout_s:g} Sekunden"
            )
            return finish(
                "grenze",
                f"Ich habe nach {duration} aufgehört, weil ein Auftrag auf dem Abo nicht länger "
                f"dauern darf. "
                "Ihre Bedenkzeit bei Karten zählt nicht mit.",
            )
        if reason == "mcp":
            self._renew_service = True
            self.log.write("abo_fehler", grund="Werkzeug-Dienst nicht erreicht")
            self.service.cancel("Werkzeug-Dienst nicht erreicht")
            return finish(
                "fehler",
                "Claude Code hat meine Werkzeuge nicht erreicht, darum habe ich nichts getan. "
                "Bitte den "
                "Auftrag nochmals geben.",
            )
        result = run.result
        if folder_text:
            usage: dict = (result or {}).get("usage") or {}
            info["ordner_zeichen"], info["cache_lesen"], info["cache_schreiben"] = (
                len(folder_text),
                usage.get("cache_read_input_tokens"),
                usage.get("cache_creation_input_tokens"),
            )
            if (
                run.calls == 0
                and result is not None
                and (result.get("is_error") or result.get("subtype") != "success")
                and self._folder_refused(
                    str(result.get("result") or "") + str(result.get("errors") or "")
                )
            ):
                raise _TryAgainError("ohne Ordner")
        if (
            result is not None
            and image is not None
            and run.calls == 0
            and (result.get("is_error") or result.get("subtype") != "success")
            and "image" in str(result.get("result") or "").lower()
        ):
            # Claude Code or the API refuses the image: from now on without, this time once more
            # cold
            self.without_image = True
            self.log.write("vorab_bild_aus", grund=str(result.get("result") or "")[:200])
            raise _TryAgainError("kalt")
        if result is None:
            if level in EFFORT and run.calls == 0 and effort_unknown(error):
                # once more without --effort; the level then has no effect on the subscription way
                self.without_effort = True
                self.log.write("zusatz_weg", name="effort", grund=error[-200:])
                self.discard()  # the warm one would have --effort
                raise _TryAgainError("ohne_effort")
            self._stop_leftovers("ohne Ergebnis")
            word, known_sentence = error_reason(error, run.quota, run.error_kind)
            self.log.write("abo_fehler", rc=process.proc.returncode, grund=error, art=word)
            if self.session is not None and (sentence := self._branch_error(error)):
                return finish("fehler", sentence)
            if known_sentence:
                return finish("fehler", self._with_account(word, known_sentence))
            return finish(
                "fehler",
                f"Claude Code brach ab, ohne fertig zu werden: "
                f"{error.strip()[-160:] or 'ohne Meldung'}",
            )
        if result.get("subtype") == "success" and not result.get("is_error"):
            return finish(
                "fertig",
                strip_thinking(result.get("result") or "")
                or (run.texts[-1] if run.texts else "")
                or "Erledigt.",
            )
        errors = result.get("errors")
        message = str(result.get("result") or "") or " ".join(
            str(one) for one in (errors if isinstance(errors, list) else ())
        )
        word, known_sentence = error_reason(message, run.quota, run.error_kind)
        self.log.write(
            "abo_fehler",
            rc=process.proc.returncode,
            grund=str(result.get("subtype")) + " " + str(result.get("result") or "")[:300],
            art=word,
        )
        if self.session is not None and (
            sentence := self._branch_error(
                str(result.get("result") or "") + str(result.get("errors") or "") + error
            )
        ):
            return finish("fehler", sentence)
        if "max_turns" in str(result.get("subtype")):
            return finish(
                "grenze", "Ich habe aufgehört, weil Claude Code zu viele Schritte gebraucht hat."
            )
        if known_sentence:
            return finish("fehler", self._with_account(word, known_sentence))
        reason = (message or str(result.get("subtype") or "")).strip()
        return finish("fehler", f"Claude Code meldet: {reason[:160] or 'Fehler ohne Text'}")

    def _with_account(self, word: str, sentence: str) -> str:
        """With the second account it says which one is signed out: /login in the terminal would be
        for the first one.
        """
        from ..common.configuration import SECOND_ACCOUNT, SECOND_ACCOUNT_NAME

        return (
            f"Claude Code ist mit dem {SECOND_ACCOUNT_NAME} nicht angemeldet."
            if word == "abgemeldet" and self.config["gehirn"].get("konto") == SECOND_ACCOUNT
            else sentence
        )

    @staticmethod
    def _branch_error(message: str) -> str:
        from ..chats.claude_sessions import branch_error as branch_error

        return branch_error(message)

    def _first_image(self) -> bytes | None:
        """The first image for the message (taken before or now); its time counts as screenshots.

        Sets Toolbox.view, so that clicks on this image are right. None if it does not work (then
        Claude gets it with screenshot).
        """
        tools = self.tools
        tools.times = dict.fromkeys(tools.times, 0.0)
        is_free = self._image_lock.acquire(timeout=IMAGE_WAIT_S)
        try:
            image: bytes = tools.first_image()
            return image
        except Exception as error:
            self.log.write("fehler_vorab_bild", grund=repr(error)[:200])
            return None
        finally:
            if is_free:
                self._image_lock.release()
            for name, value in tools.times.items():
                tools.task_times[name] = round(tools.task_times.get(name, 0.0) + value, 3)

    def _maybe_finish(
        self,
        process: ClaudeProcess,
        run: Run,
        call_id: str | None,
        name: str,
        tool_input: dict,
        result: dict,
    ) -> None:
        """From the tool service, after every call and before Claude Code gets its result.

        If everything is said and drawn, the task ends here: otherwise Claude Code would ask Claude
        again only to hear the same (a median of 2.2 s per drawing on the PC), and the sentence
        would stay silent for that long.
        """
        sentence = run.reply.closing_sentence(
            call_id,
            name,
            tool_input,
            not result["isError"],
            self.tools.files.closing if name == "dateien" else "OK" if self.tools.succeeded else "",
        )
        # what the user called in, Claude still has to read
        has_interjection = any(
            f"[Zuruf {self.tools.interjection_code}]" in str(block.get("text"))
            for block in result["content"]
        )
        if sentence is None or has_interjection or self.tools.stop.is_set():
            return
        usage = run.reply.usage
        process.lines.put(
            (
                self.clock(),
                json.dumps(
                    {
                        "type": "result",
                        "subtype": "success",
                        "result": sentence,
                        "usage": usage,
                        "eigenes_ende": True,
                        "total_cost_usd": price(
                            self.config["gehirn"]["modell"], SimpleNamespace(**usage)
                        ),
                    }
                ),
            )
        )
        until = self.clock() + 3.0
        # it no longer gets its answer: it would send it to Claude at once
        while process.is_alive() and self.clock() < until:
            time.sleep(0.01)

    def _read(
        self,
        process: ClaudeProcess,
        tool_input: str | None,
        run: Run,
        start: float,
        timeout_s: float,
        afterwards: Callable[[], None] | None = None,
    ) -> str:
        """Puts the task in and reads until the result is there (not until the end of the output: a
        Claude Code that does not end afterwards holds nothing up). Returns '' or the reason for
        the end: gestoppt, zeit, stumm, eilig, mcp.

        tool_input None: it has the task already (_hand_over_sentence). afterwards: runs alongside
        as soon as the message is out.
        """
        try:
            sent_at = self.clock()
            self.service.done, self.service.current_reply = (
                lambda *args: self._maybe_finish(process, run, *args),
                run.reply,
            )
            if tool_input is not None:
                self.service.run_id = process.run_id
                process.send(tool_input)
            if afterwards is not None:  # only now that Claude alone has something to do
                threading.Thread(target=afterwards, daemon=True).start()
            # the user's cards and the helpers do not count towards the timeout
            outside_before = self.tools.outside_time()
            # the acknowledgment: the message (or its result at the gate) came back, or it is
            # working on it already; is_there: it has only given a sign (init)
            is_heard = is_there = False
            is_settled = sent_at - process.since > SETTLED_S
            # what it really thinks with
            in_a_hurry, thinks_long = (
                self.tools.user.wants_it_fast,
                (getattr(process, "level", None) or self._level()) in EFFORT[1:],
            )
            while True:
                if self.tools.stop.is_set() or self.service.stopped:
                    return "gestoppt"
                if self.clock() - start - (self.tools.outside_time() - outside_before) > timeout_s:
                    return "zeit"
                if (
                    process.takes_stream
                    and not is_heard
                    and self.clock() - sent_at
                    > (STARTED_WITHIN_S if is_there else ACKNOWLEDGED_WITHIN_S)
                ):
                    return "stumm"
                if (
                    thinks_long
                    and not run.calls
                    and run.first_s is None
                    and in_a_hurry()
                    and not (run.stream is not None and run.stream.has_spoken_in_task)
                ):
                    return "eilig"
                try:
                    at, line = process.lines.get(timeout=0.1)
                except queue.Empty:
                    continue
                if line is None:
                    return ""
                is_heard, is_there = (
                    is_heard or ((at >= sent_at or tool_input is None) and is_acknowledged(line)),
                    is_there or (is_settled and at >= sent_at and has_started(line)),
                )
                run.on_line(line, at)
                if run.service_failed:
                    return "mcp"
                if run.result is not None:
                    return ""
        finally:
            # from here on nothing it still sends has any effect
            self.service.run_id, self.service.done, self.service.current_reply = (
                "",
                do_nothing,
                None,
            )
            if run.result is not None:
                _dismiss(process)
            else:
                process.end()
