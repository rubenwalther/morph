"""Lines for the console, and names the way the user reads them."""

from __future__ import annotations

from contextlib import suppress

from ..app import app_link
from ..common import texts as textmodul
from ..common.texts import TEXTS, T


def say(text: str) -> None:
    # nobody is reading along any more (the app is gone): ending has to work all the same
    with suppress(OSError, ValueError):
        app_link.write_line(text)


def shown_name(name: str) -> str:
    """The name of a program for sentences: "notepad" -> "Notepad"."""
    return textmodul.program_name(name)


def result_name(kind: str) -> str:
    """The word for a result ("fertig", "fehler" ...) on the console; the app reads both languages
    (app.state_from_line).
    """
    return T(f"kon.art.{kind}") if f"kon.art.{kind}" in TEXTS else kind


def key_label(key: str) -> str:
    """The name of a key without an article, in the language that is set ("rechte Umschalttaste" /
    "right Shift key").
    """
    from ..desktop import windows as w

    return T(f"taste.{key}") if f"taste.{key}" in TEXTS else w.KEY_NAMES.get(key, str(key).upper())
