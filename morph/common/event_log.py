"""The log as JSON lines.

Typed text and spoken words are only in it as a length, images never. The only exception: in debug
mode the card also logs what was heard (gehoert), so that hearing errors can be found.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import threading
from pathlib import Path
from typing import Any

# the repr goes on with the whole text it was about
_TEXT_IN_ERROR = re.compile(r"Unicode\w+Error\('[\w-]+', ")


def shorten(data: dict, debug: bool = False) -> dict:
    short: dict[str, Any] = {}
    for k, v in data.items():
        if (k in ("text", "inhalt", "antwort") or (k == "gehoert" and not debug)) and isinstance(
            v, str
        ):
            short[k + "_laenge"] = len(v)
        elif isinstance(v, str) and (match := _TEXT_IN_ERROR.search(v)):
            short[k] = f"{v[: match.start()]}{match[0]}...)"[:200]
        elif isinstance(v, str) and len(v) > 200:
            short[k] = v[:200] + "..."
        else:
            short[k] = v
    return short


def for_the_log(error: BaseException) -> str:
    """The reason for the log.

    If the message contains something the user said or that was on the screen, the error has a
    sentence of its own for the log (error.log).
    """
    return getattr(error, "log", "") or str(error)


def place_of(error: BaseException) -> str:
    """File and line where an error was raised: without them "list index out of range" says
    nothing.
    """
    traceback, place = error.__traceback__, ""
    while traceback is not None:
        place, traceback = (
            f"{Path(traceback.tb_frame.f_code.co_filename).name}:{traceback.tb_lineno} "
            f"{traceback.tb_frame.f_code.co_name}",
            traceback.tb_next,
        )
    return place


def kind_of(error: BaseException) -> str:
    """Which error it was, without its message: "OSError 5".

    The message may contain a title, a path or something somebody said.
    """
    return " ".join(
        str(x)
        for x in (
            type(error).__name__,
            getattr(error, "winerror", None) or getattr(error, "errno", None),
        )
        if type(x) in (str, int)
    )


class EventLog:
    def __init__(self, file: Path | None, echo: Any = None) -> None:
        self.file, self._lock, self.echo = file, threading.Lock(), echo
        self.lines: list[dict[str, Any]] = []

    def write(self, event: str, **data: Any) -> None:
        entry = {
            "zeit": dt.datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "ereignis": event,
            **shorten(data, self.echo is not None),
        }
        if self.echo:  # debug mode: every line in short in the window
            details = ", ".join(
                f"{k}={v}" for k, v in entry.items() if k not in ("zeit", "ereignis")
            )
            self.echo(f"  · {entry['zeit'][11:23]} {event}: {details}"[:300])
        with self._lock:
            self.lines = (self.lines + [entry])[-500:]
            if self.file:
                try:
                    with self.file.open("a", encoding="utf-8") as stream:
                        stream.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
                # the disk is full or the file is locked: Morph goes on without a log, and so does
                # the thread with the emergency stop
                except OSError:
                    pass
