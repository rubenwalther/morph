"""Where Morph goes when it is sent away ("Geh weg", "Verpiss dich"), and what it remembers about
that.

It slips into an edge and is then completely gone: on the other screen if that one is free,
otherwise here. If the user says something else right afterwards ("nein, auf den anderen", "ganz
weg", "nicht so klein"), that counts at once and from then on always when the situation is the same:
with a video it is often something else than at work. "Vergiss das" sets it back. If it is sent away
twice while the user is watching, it goes there by itself in future (screens.BoardPlace.avoid_film).
Not at work: that is almost always, and then it would have disappeared completely.

Here is only what counts. What it looks like is in web/buehne.js ("Klein und unauffällig"), who
triggers it in screens.BoardPlace.go.
"""

from __future__ import annotations

import contextlib
import json
import re
import threading
import time
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any

SITUATIONS = ("video", "sonst")  # the user is watching a video, playing or presenting; or working
# completely away on the other screen, completely away here, small and pale at the edge, large as
# otherwise
WAYS = ("anderer", "hier", "klein", "normal")
# sent away this often in the same situation, it does not stand there any more from the start
OFTEN_FROM = 2
RIGHT_AFTER_S = 120.0  # this long after going away "nein, auf den anderen" means exactly that
# Only right afterwards, and only the whole sentence: otherwise "auf den anderen" means a window or
# the board
_IN_FRONT = (
    r"^(?:(?:nein|nee|ne|no|doch|lieber|ich\s+mein\w*|sondern|eher|bitte|please|und|"
    r"jetzt|"
    r"also|geh|go|dann|then|actually)\s+)*"
)
TO_OTHER = re.compile(
    _IN_FRONT
    + r"(?:(?:auf|on|to|onto)\s+)?(?:den|dem|the)\s+(?:anderen|andern|other)(?:\s+(?:bildschirm|"
    r"monitor|schirm|screen|one|display))?(?:\s+(?:bitte|please|gehen|rüber))?$"
)
FORGET = re.compile(
    r"^(?:(?:nein|ach|ok|okay|bitte|please|no|und|and)\s+)*(?:vergiss|forget)\s+(?:das|es|that|it|"
    r"this)(?:\s+(?:wieder|bitte|again|please))*$"
)


class GoingAway:
    """One per main program.

    path: where it is kept (only on this PC); None: only counts until the next start.
    """

    def __init__(
        self, path: Path | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.path, self.clock = path, clock
        # (situation, from which screen, when): the last time it went away
        self._just_went: tuple | None = None
        self._learned = -1e9
        try:
            morph = json.loads(path.read_text(encoding="utf-8")) if path is not None else {}
        except (OSError, ValueError):
            morph = {}
        self.remembered = (
            {key: value for key, value in morph.items() if key in SITUATIONS and value in WAYS}
            if isinstance(morph, dict)
            else {}
        )
        how_often = morph.get("oft") if isinstance(morph, dict) else None
        # how often it was sent away in this situation
        self.how_often: dict[str, int] = (
            {
                key: value
                for key, value in how_often.items()
                if key in SITUATIONS and type(value) is int and value > 0
            }
            if isinstance(how_often, dict)
            else {}
        )

    def how(self, situation: str) -> str:
        """What it has remembered for this situation; "" means: as always."""
        return str(self.remembered.get(situation, ""))

    def went(self, situation: str, from_screen: tuple) -> None:
        self._just_went = (situation, from_screen, self.clock())

    def count(self, situation: str) -> None:
        self.how_often = {
            **self.how_often,
            situation: min(self.how_often.get(situation, 0) + 1, OFTEN_FROM),
        }
        self._write()

    def avoids(self, situation: str) -> bool:
        return self.how_often.get(situation, 0) >= OFTEN_FROM

    def stays_after_all(self, situation: str) -> None:
        """It went by itself, and the user fetched it back: it is to stand there after all."""
        if self.how_often.pop(situation, None):
            self._write()

    def just_went(self) -> tuple | None:
        """(situation, screen), as long as one is still talking about the last time it went away."""
        return (
            self._just_went[:2]
            if self._just_went is not None and self.clock() - self._just_went[2] < RIGHT_AFTER_S
            else None
        )

    def correct(self, way: str) -> str:
        """The user wants it differently right afterwards.

        Gives the situation for which it counts from now on; "" means: that was no correction.
        """
        if (recent := self.just_went()) is None or way not in WAYS:
            return ""
        self.remembered, self._learned = {**self.remembered, recent[0]: way}, self.clock()
        if way == "normal":
            self.how_often.pop(recent[0], None)
        self._write()
        return str(recent[0])

    def forget(self) -> bool:
        """Everything as in the beginning again. False: nothing was remembered."""
        had_any, self.remembered, self.how_often, self._just_went = (
            bool(self.remembered or self.how_often),
            {},
            {},
            None,
        )
        if had_any:
            self._write()
        return had_any

    def _write(self) -> None:
        from ..common.configuration import write_atomically

        if self.path is not None:
            kept = {**self.remembered, **({"oft": self.how_often} if self.how_often else {})}
            with contextlib.suppress(OSError):  # then it counts until the next start
                write_atomically(self.path, json.dumps(kept))

    def sentence(self, said: str) -> str:
        """A short sentence that only means something right after going away: "anderen", "vergiss"
        or "". said: norm(text).
        """
        if self.just_went() is None:
            return ""
        if TO_OTHER.match(said):
            return "anderen"
        return (
            "vergiss" if FORGET.match(said) and self.clock() - self._learned < RIGHT_AFTER_S else ""
        )


class Silence:
    """Silent since the cross at it: whoever sends it away with the cross does not want to hear
    anything more from it, and it does not listen any more either, except to its name and the
    talk key. It may go on thinking and working in the edge; what it would have said otherwise,
    it writes down briefly. Once called, everything is as before. A spoken "Geh weg" lets it
    talk.

    This is the one switch. It is asked by the voice (voice.keeps_silent), the ear
    (Morph._is_not_for_it, hears_everything, _awake_until) and the stage (Morph.bubble,
    Figure.is_silent). It does not survive a new start.
    """

    # this many characters are read in passing; this long it still knows what it wrote
    HAUPTSACHE, FRISCH_S = 200, 1800.0

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock, self.is_on, self.since = clock, False, 0.0
        # clicks come from the thread of the controls, its name from the ear: one after the other,
        # otherwise the wrong thing would stand at the end (Morph.go)
        self._lock = threading.RLock()
        self.text, self._when = "", -1e9  # what it only wrote last, completely

    @contextlib.contextmanager
    def exclusive(self) -> Iterator[None]:
        """For going away or coming back, so that only one of the two happens at a time."""
        with self._lock:
            yield

    def begin(self) -> None:
        self.is_on, self.since = True, self.clock()

    def end(self) -> bool:
        """It was called. True: it was silent."""
        was_on, self.is_on = self.is_on, False
        return was_on

    def main_point(self, text: str) -> str:
        """What of it stands there now: the beginning in whole sentences, because the result is
        there. The rest it says when asked ("Was hast du gesagt?").
        """
        from ..audio.voice import split_sentences
        from ..common.texts import T

        self.text, self._when = " ".join(text.split()), self.clock()
        if len(self.text) <= self.HAUPTSACHE:
            return self.text
        parts = split_sentences(self.text)
        short = (
            parts[0]
            if len(parts[0]) <= self.HAUPTSACHE
            else parts[0][: self.HAUPTSACHE].rsplit(" ", 1)[0].rstrip(" ,;:") + " …"
        )
        for sentence in parts[1:]:
            if len(short) + 1 + len(sentence) > self.HAUPTSACHE or short.endswith("…"):
                break
            short += " " + sentence
        return f"{short} {T('still.rest')}"

    def stands_there(self, text: str) -> bool:
        """Did it just write that already?"""
        return self.clock() - self._when < 3.0 and " ".join(text.split()) in self.text

    def take(self) -> str:
        """Everything it wrote in the edge last; afterwards it has been said."""
        text, self.text = self.text if self.clock() - self._when < self.FRISCH_S else "", ""
        return text


WHAT_DID_YOU_SAY = re.compile(
    r"^(?:(?:und|also|ok|okay|ja|hey|sorry|and|so)\s+)*(?:was\s+(?:hast\s+du|"
    r"haben\s+sie)\s+(?:(?:da|eben|gerade|vorhin|vorher|jetzt|denn|mir|alles)\s+)*(?:gesagt|"
    r"geschrieben|gemeint|gedacht)|was\s+(?:war|wolltest\s+du|wollten\s+sie)(?:\s+(?:das|los|"
    r"sagen|eben|vorhin|mir))*|"
    r"(?:und\s+)?(?:der|den)\s+rest(?:\s+(?:bitte|auch|noch))?|sag(?:\s+(?:mir|mal|"
    r"bitte))*\s+(?:den\s+rest|alles)|what\s+did\s+you\s+(?:just\s+)?(?:say|write|mean|think)|"
    r"what\s+was\s+that|(?:tell\s+me\s+)?the\s+rest(?:\s+please)?)$"
)


def outer_edges(monitors: list[dict], number: int) -> list[str]:
    """On which sides of this screen no other one joins.

    Only there the mouse stops, and only there Morph is found again. Top and bottom only get their
    turn if there is one to the left and right: titles, tabs and the X of the windows are there.
    Where the taskbar is ("arbeit" is the area without it), only if nothing else is free.
    """
    left, top, right, bottom = monitors[number]["bereich"]
    other_left, other_top, other_right, other_bottom = monitors[number].get("arbeit") or (
        left,
        top,
        right,
        bottom,
    )
    others = [match["bereich"] for i, match in enumerate(monitors) if i != number]

    def vertical(command: Sequence[int]) -> bool:
        return min(bottom, command[3]) > max(top, command[1])

    def horizontal(command: Sequence[int]) -> bool:
        return min(right, command[2]) > max(left, command[0])

    beside = {
        "links": any(abs(command[2] - left) <= 2 and vertical(command) for command in others),
        "rechts": any(abs(command[0] - right) <= 2 and vertical(command) for command in others),
        "oben": any(abs(command[3] - top) <= 2 and horizontal(command) for command in others),
        "unten": any(abs(command[1] - bottom) <= 2 and horizontal(command) for command in others),
    }
    taskbar = {
        "links": other_left > left,
        "rechts": other_right < right,
        "oben": other_top > top,
        "unten": other_bottom < bottom,
    }
    for choice in (("links", "rechts"), ("oben", "unten")):
        if there_now := [
            sentence for sentence in choice if not beside[sentence] and not taskbar[sentence]
        ]:
            return there_now
    return [sentence for sentence in beside if not beside[sentence]]


def is_free(monitor: dict, mouse: tuple, front: tuple | None, windows: Any) -> bool:
    """Does it disturb nobody there?

    Not if the mouse is there, if somebody is working there, or if something fills the whole screen
    there (film, game, presentation). front: (left, top, right, bottom) of the window in front;
    windows: all of them, the one furthest in front first.
    """
    x0, y0, x1, y1 = monitor["bereich"]

    def inside(x: float, y: float) -> bool:
        return bool(x0 <= x < x1 and y0 <= y < y1)

    if (
        inside(*mouse)
        or front is not None
        and inside((front[0] + front[2]) / 2, (front[1] + front[3]) / 2)
    ):
        return False
    mouse_x, mouse_y = (x0 + x1) / 2, (y0 + y1) / 2
    top = next(
        (
            each
            for each in windows
            if not getattr(each, "minimized", False)
            and each.left <= mouse_x < each.right
            and each.top <= mouse_y < each.bottom
        ),
        None,
    )
    # without a taskbar a large window looks like a film: that alone does not keep it away
    if top is None or monitor.get("arbeit") and tuple(monitor["arbeit"]) == (x0, y0, x1, y1):
        return True
    return not (
        top.left <= x0 + 1 and top.top <= y0 + 1 and top.right >= x1 - 1 and top.bottom >= y1 - 1
    )
