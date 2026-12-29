"""The link between the app (window, menu) and the main program. Two processes, one line per
message: "[app] <kind> <JSON>", and towards the app with a token: "[app 3f...] <kind> <JSON>".

To the app, through standard output (sent by app_feed.py, read in app.py and app_window.py):
- protokoll, einstellungen (without JSON): open the window there. app {was}: the user said something
  they would otherwise click in the menu (no_modes.APP_REQUESTS).
- lage {zustand, mikrofon, arbeitet, tut, schritt, grund, hinweis, datei}, zuletzt {eintraege},
  kosten {heute, monat}: the current state, after every change.
- stand {werte, wahl, schirme, gesperrt, neustart}: the settings with the ids of
  settings_catalog.py, always only what is new.
- gesetzt {id, gilt, wert} or {id, fehler, nochmals}: exactly one answer to every setze. fehler is a
  sentence to show. nochmals: the same value with "trotzdem": true is accepted.
- pegel, taste, gerufen, stimme_spielt, meldung: as the page receives them (web/app/app.js).
- reflexe {an, liste}: what it can do without thinking (reflexes.Reflexes.for_app).
- einrichten {laeuft, nachrichten}: the first start. nachrichten are ready for the page
  (introduction.page_messages).
- erstprobe: the three steps of the first start, always the whole state
  (first_try.FirstTry.page_state); empty schritt: they are over.
- addons {laeuft, schirm}: something about the add-ons has changed; the window reads them from disk
  again. laeuft: being previewed right now, schirm: on the screen with this corner.
- probe: does the window open (self-test)? From the window, through standard input:
- stand: send everything. setze {id, wert, trotzdem}: change a setting.
- tu {was, ...}, schritt {von, nach}: what happened on the page, checked by
  app_window.parse_message.
- umschlag {was, numbers}: what happened to the window while it was dragged
  (window_colour.DragChanges). Logged as "app_fenster".
- kennenlernen {"tat": "neu"}: the menu entry "Einrichten". probe {ok, ms, grund}: the answer. sag
  {satz}: what became of app {was}.

Whatever comes from the window comes from the user only: Claude must never click there
(uia.APP_PIDS), and nobody speaks a square bracket. In the other direction the same output also
contains what Claude writes, which may repeat an e-mail or a web page. Hence the token: the app
makes one up at every start, and only lines beginning with it are messages. A kind the other end
does not know is skipped: after "Neue Fassung holen" the old app is still running in the tray. It
does not know the token either ("1").
"""

from __future__ import annotations

import collections
import contextlib
import json
import os
import sys
import threading
from collections.abc import Callable
from io import TextIOWrapper
from typing import Any, cast

PREFIX = "[app] "
# only the latest one counts: an older one still waiting is dropped
LATEST_ONLY = frozenset({"lage", "pegel", "zuletzt", "kosten", "wuensche", "reflexe", "erstprobe"})
MAX_QUEUE = 1000  # maximum number of waiting messages


# set by the app when it starts the main program: its token, or "1" from an old app
TOKEN_VARIABLE = "DIRIGENT_APP_LEITUNG"
# the token once it has been removed from the environment (write_whole_lines)
_remembered_token = ""


def _token() -> str:
    return os.environ.get(TOKEN_VARIABLE) or _remembered_token


def prefix_for(token: str | None = None) -> str:
    """The beginning of a message to the app.

    token: its token; by default the one this main program was started with.
    """
    token = _token() if token is None else token
    return PREFIX if token in ("", "1") else f"[app {token}] "


def is_app_connected() -> bool:
    """Is there an app at the other end that knows these messages?

    In a console they would look like gibberish, and likewise in an app that is still the old one
    after an update: then everything is done by voice.
    """
    return bool(_token())


def write_whole_lines() -> None:
    """Writes every print in one piece, text and line ending.

    The app starts Morph unbuffered (PYTHONUNBUFFERED), so Python writes the two separately; if
    another thread gets in between, two lines end up in one, the app does not understand the message
    and its window is stuck on the old step. Also takes the token of the app out of the environment:
    child processes inherit it, and Claude could read it in a terminal.
    """
    global _remembered_token
    _remembered_token = os.environ.pop(TOKEN_VARIABLE, "")
    # no output (pythonw) or a fake one
    with contextlib.suppress(AttributeError, ValueError):
        cast(TextIOWrapper, sys.stdout).reconfigure(line_buffering=True, write_through=False)


def format_message(kind: str, data: object = None, prefix: str = PREFIX) -> str:
    return (
        prefix
        + kind
        + (
            ""
            if data is None
            else " " + json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)
        )
    )


def parse_message(text: str, prefix: str = PREFIX) -> tuple[str, dict] | None:
    """(kind, data) from a line; None: it is not a message.

    prefix: how it has to begin, in the app prefix_for(its token).
    """
    if not text.startswith(prefix):
        return None
    kind, _, rest = text[len(prefix) :].strip().partition(" ")
    try:
        data = json.loads(rest) if rest.strip() else {}
    except ValueError:
        return None
    return (kind, data) if isinstance(data, dict) else None


_write_lock = threading.Lock()
_queue: collections.deque = collections.deque(maxlen=MAX_QUEUE)
_changed = threading.Condition()
_thread, _is_writing = None, False


def write_line(text: str) -> None:
    """Writes a line and its ending in one piece: from about 8 KB on, print would write them
    separately and another thread could get in between.
    """
    if sys.stdout is not None:  # pythonw
        with _write_lock:
            sys.stdout.write(f"{text}\n")
            sys.stdout.flush()


def send(kind: str, data: object = None) -> None:
    """Never blocks.

    On Windows the pipe holds only about 4 KB: if the app is not reading (Windows freezes it for a
    crash report), whoever reports something would be stuck, and that includes the loop with the
    emergency stop. So a thread of its own does the writing.
    """
    global _thread
    if not is_app_connected():
        return
    text = format_message(kind, data, prefix_for())
    with _changed:
        if kind in LATEST_ONLY:
            for waiting in [entry for entry in _queue if entry[0] == kind]:
                _queue.remove(waiting)
        _queue.append((kind, text))
        if _thread is None:
            _thread = threading.Thread(target=_writer, daemon=True, name="leitung")
            _thread.start()
        _changed.notify_all()


def _writer() -> None:
    global _is_writing
    while True:
        with _changed:
            _is_writing = False
            _changed.notify_all()
            while not _queue:
                _changed.wait()
            _is_writing, (_, text) = True, _queue.popleft()
        # nobody is reading any more (the app is gone)
        with contextlib.suppress(OSError, ValueError):
            write_line(text)


def flush(timeout_s: float = 5.0) -> bool:
    """Waits until every message has been written. For the tests."""
    with _changed:
        return _changed.wait_for(lambda: not _queue and not _is_writing, timeout_s)


def _monitors() -> list[dict]:
    from ..desktop import windows

    return windows.monitors()


def screens_here(monitors: Callable[[], list[dict]] = _monitors) -> list[str] | None:
    """How the screens of this PC are arranged ("links", "oben"), for the choice in settings and
    menu. None: Windows does not say.
    """
    from ..desktop.window_layouts import screen_names

    try:
        return screen_names(monitors()) or None
    except Exception:
        return None


def take(morph: Any, text: str) -> bool:
    """Handles a line from standard input.

    True: it was a message of the app, not a sentence of the user.
    """
    if (message := parse_message(text)) is None:
        return False
    kind, data = message
    if kind == "kennenlernen":
        morph.introduction.click(data)
    else:
        morph.for_app.take(kind, data)
    return True
