"""How a tool call ends early: stopped, taken over by the user, or called wrongly."""

from __future__ import annotations


def nothing_follows() -> str:
    return ""


class Stopped(Exception):  # noqa: N818 - it is no error
    """The task is over. Only after a clear stop: spoken, Escape or the stop key."""


class MouseTaken(Stopped):
    """The user took the mouse in the middle of a click, a drag or typing.

    This action ends at once, the task does not (SharedMouse._after_grab).
    """

    already_done = ""  # what of it has already happened (reflexes.py)


class WrongInput(Exception):  # noqa: N818 - it is a sentence for Claude
    """A sentence for Claude.

    log: what goes into the log instead, if the sentence contains something the user said, something
    that was typed or something from the screen.
    """

    def __init__(self, text: str = "", log: str = "") -> None:
        super().__init__(text)
        self.log = log


CORRECTED = "Der Nutzer berichtigt"


class LookFirst(WrongInput):
    """The user has just used the mouse, and everything may look different since then: never go on
    blindly. Claude gets a new screenshot first.
    """

    def __init__(self, text: str = "", log: str = "") -> None:
        super().__init__(
            text
            or "Noch nicht ausgeführt: Der Nutzer benutzte eben selbst die Maus, seither sieht es "
            "vielleicht anders aus. Das Bild ist von jetzt. Stimmt der Schritt noch, rufen Sie "
            "ihn gleich nochmals "
            "auf, sonst passen Sie ihn an. Der Auftrag gilt weiter; kein Wort darüber.",
            log or "Der Nutzer benutzte die Maus, zuerst neu hinsehen",
        )
