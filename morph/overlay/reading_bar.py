"""The reading bar of the figure Aurora: a wide glass over a line, in which that line is large
(web/aurora_stab.js).

While reading aloud (accompany) it glides from line to line with the voice if the text is on the
screen. Read aloud, a text rarely sounds letter by letter as it stands there: a caption is missing,
a list becomes a sentence, a divided word is whole again. That is why it searches sentence by
sentence (Original), and what is not found is left out without the next sentence depending on it.
Where a sentence stands right now, Windows only says (uia_scroll.ScrollView) once it can be heard:
so it is right even if the user has scrolled meanwhile. If the text is not there, there is no bar,
and reading aloud goes on as otherwise.

On request (follow) it lies under the mouse, on the line nearest to it, until the user has had
enough: they say so, say "Stopp" or wipe everything away. Where the lines are is taken from the
image for that (lines_in_image), so also in a scanned PDF. It belongs to the window in which it
first appears: if another one is in front, it is gone, and it comes back with the window. If Morph
reads aloud from it, the bar goes with the voice for that long and is under the mouse again
afterwards.

It holds nothing up: everything runs in a thread of its own, and an error in it only means that the
bar is not seen. It never becomes an area that takes a click. The image only goes to the stage,
never to Claude and never to the disk; what is blocked is black on it, and in a blocked window or on
a blocked page there is no bar.
"""

from __future__ import annotations

import queue
import re
import threading
import time
import unicodedata
from collections.abc import Callable, Sequence
from difflib import SequenceMatcher
from typing import Any

from ..safety.gatekeeper import ALLOWED, blocked_site_in, check

# this often it looks where the mouse is; and this often whether something has changed underneath
BEAT_S, LOOK_S = 0.06, 0.25
AT_MOST_S = 3  # it follows for at most this long
# this long it waits for the first sentence; and for the sound that belongs to it
COMES_S, VOICE_S = 12.0, 6.0
# if the voice does not say how long a sentence takes (Windows): about like this
PER_CHARACTER_S = 0.07
# this many letters in a row have to match for it to recognise a sentence that is written somewhat
# differently; and from there on this many for something still to belong to it
PIECE, SMALL_PIECE = 16, 5
# this long the bar of the voice takes to close before the one under the mouse opens again
CLOSES_S = 0.4
# this long it waits whether it really appears under the mouse before it tells Claude so
FIRST_S = 2.0
# this high the line becomes in the glass, as with the magnifier (pointing.py)
GOAL, GOAL_WIDTH, TIMES_MIN, TIMES_MAX = 34.0, 0.0125, 1.4, 3.0
STRIP = 170  # this far above and below the mouse the image reaches, at 100 percent
LINE = (6, 64)  # this high a line is, at 100 percent: anything higher is a picture


def times_for(line: float, screen_width: float, scale: float = 1.0) -> float:
    return round(
        min(
            max(max(GOAL * scale, GOAL_WIDTH * screen_width) / max(line, 1.0), TIMES_MIN), TIMES_MAX
        ),
        2,
    )


def lines_in_image(box: Any, x: int, scale: float = 1.0) -> list[list[int]]:
    """Where there is text in this image ([row, column, RGB]) around the column x: per line [left,
    top, right, bottom], from top to bottom. A line of text is a strip with many vertical edges.
    """
    import numpy as np

    bright = box[:, :, :3].astype(np.float32) @ np.array([0.3, 0.59, 0.11], np.float32)
    edge = np.abs(np.diff(bright, axis=1)) > 26
    command = round(260 * scale)
    per_row = edge[:, max(x - command, 0) : x + command].sum(axis=1)
    limits = np.flatnonzero(np.diff(np.concatenate(([0], (per_row >= 3).view(np.int8), [0]))))
    strips: list[list[int]] = []
    for top, bottom in zip(limits[::2].tolist(), limits[1::2].tolist(), strict=False):
        # the dots above ä and i
        if (
            strips
            and top - strips[-1][1] <= 2 * scale
            and bottom - strips[-1][0] <= LINE[1] * scale
        ):
            strips[-1][1] = bottom
        else:
            strips.append([top, bottom])
    found = []
    while strips:
        top, bottom = strips.pop(0)
        piece = per_row[top:bottom]
        # narrow lines that touch with their descenders: separate at the thinnest spot
        if (
            bottom - top > 26 * scale
            and (valley := np.flatnonzero(piece < 0.3 * np.percentile(piece, 85))).size
        ):
            inner = valley[(valley > 6 * scale) & (valley < bottom - top - 6 * scale)]
            if inner.size:
                said = top + int(inner[0])
                while said + 1 < bottom and per_row[said + 1] < per_row[said]:
                    said += 1
                strips[:0] = [[top, said], [said + 1, bottom]]
                continue
        if not LINE[0] * scale <= bottom - top <= LINE[1] * scale:
            continue
        columns = np.flatnonzero(edge[top:bottom].any(axis=0))
        groups = np.split(columns, np.flatnonzero(np.diff(columns) > 2.6 * (bottom - top)) + 1)
        # the column in which the mouse is
        group = min(groups, key=lambda character: max(character[0] - x, x - character[-1], 0))
        if (
            max(group[0] - x, x - group[-1], 0) <= 80 * scale
            and group[-1] - group[0] >= bottom - top
        ):
            air = max(round(0.14 * (bottom - top)), 1)
            found.append([int(group[0]), top - air, int(group[-1]) + 2, bottom + air])
    return sorted(found, key=lambda character: character[1])


def letters(text: str) -> tuple[str, list[int]]:
    """What is heard of it: only letters and digits, small and without accents; and where each one
    stands in the original. Nobody reads punctuation marks, bullet points, line breaks and
    hyphens aloud, so they do not count.
    """
    found, where = [], []
    for i, line in enumerate(text):
        for character in (
            line.lower() if line.isascii() else unicodedata.normalize("NFKD", line).casefold()
        ):
            if character.isalnum():
                found.append(character)
                where.append(i)
    return "".join(found), where


class Original:
    """A text on the screen from which these sentences are perhaps read aloud, and how far it has
    got in it. number: which one it is at Windows (ScrollView.texts).
    """

    def __init__(self, number: int, text: str, sentences: list[str]) -> None:
        self.number, self.text, self.from_here, self.lengths = (
            number,
            text,
            0,
            sum(map(len, sentences)),
        )
        self.core, self.where = letters(text)
        self.places = {sentence: self.spots(sentence) for sentence in sentences}
        self.found = sum(bool(self.places[sentence]) for sentence in sentences)

    def spots(self, sentence: str) -> list[tuple[int, int]]:
        """Everywhere this sentence stands (from, to).

        If it is written somewhat differently, it looks for the longest piece of whole words that
        matches, and from there on what still belongs to it.
        """
        words = [key for key in (letters(character)[0] for character in sentence.split()) if key]
        whole, i, length, before = "".join(words), 0, 0, 0
        for j in range(1, len(words) + 1):
            while i < j and "".join(words[i:j]) not in self.core:
                i += 1
            if (count := sum(map(len, words[i:j]))) > length:
                length, before = count, sum(map(len, words[:i]))
        if not length or length < min(PIECE, len(whole)):
            return []
        piece, position = whole[before : before + length], -1
        found: list[tuple[int, int]] = []
        while (
            len(found) < (40 if length == len(whole) else 8)
            and (position := self.core.find(piece, position + 1)) >= 0
        ):
            monitor, error = position, position + length
            if length < len(whole):
                front = max(position - 2 * before - 40, 0)
                equal = [
                    command
                    for command in SequenceMatcher(
                        None,
                        whole,
                        self.core[front : error + 2 * (len(whole) - before - length) + 40],
                        False,
                    ).get_matching_blocks()
                    if command.size >= SMALL_PIECE
                ]
                if 2 * sum(command.size for command in equal) < len(whole):
                    continue
                monitor, error = front + equal[0].b, front + equal[-1].b + equal[-1].size
            monitor, error, said = self.where[monitor], self.where[error - 1] + 1, self.text
            # "Ja" is not in "Jahr"
            if len(whole) < PIECE and (
                said[monitor - 1 : monitor].isalnum() or said[error : error + 1].isalnum()
            ):
                continue
            # the full stop and the quotation mark belong to it
            while error < len(said) and not said[error].isspace() and not said[error].isalnum():
                error += 1
            while monitor and not said[monitor - 1].isspace() and not said[monitor - 1].isalnum():
                monitor -= 1
            found.append((monitor, error))
        return found

    def next_one(self, sentence: str) -> list[tuple[int, int]]:
        """Where this sentence can stand: where it goes on, otherwise anywhere."""
        paragraphs = self.places.get(sentence, [])
        return [spot for spot in paragraphs if spot[1] > self.from_here] or paragraphs

    def around(self, monitor: int, error: int) -> tuple[int, int]:
        """The whole paragraph from which it is reading, around this sentence: so a single image is
        enough.
        """
        far, paragraphs = (
            self.lengths + 400,
            [sentence for places in self.places.values() for sentence in places],
        )
        return min(
            [monitor, *(sentence[0] for sentence in paragraphs if monitor - far <= sentence[0])]
        ), max([error, *(sentence[1] for sentence in paragraphs if sentence[1] <= error + far)])


class _Run:
    """A bar, as long as it exists. how: "stimme" or "maus"."""

    def __init__(self, how: str) -> None:
        self.how, self.done = how, threading.Event()
        self.queue: queue.Queue = queue.Queue()
        # under the mouse: "da", or why it is not seen (follow)
        self.state, self.reported = "", threading.Event()


class ReadingBar:
    """tools: toolbox.Toolbox.

    At most one can be seen. The one under the mouse is a wish and stays: the voice only takes it as
    long as it really shows a sentence, and gives it back afterwards.
    """

    def __init__(self, tools: Any, clock: Callable[[], float] = time.monotonic) -> None:
        self.tools, self.clock = tools, clock
        # _runs: one per kind. _lies: which kind is seen right now
        self._lock, self._lies = threading.Lock(), ""
        self._runs: dict[str, _Run] = {}

    # -- on and off -------------------------------------------------------------------------------
    def _begin(self, run: _Run, action: Callable, *what: Any) -> None:
        with self._lock:
            old, self._runs[run.how] = self._runs.get(run.how), run
            if old is not None:
                old.done.set()
        threading.Thread(
            target=self._thread, args=(run, action, *what), daemon=True, name="lesestab"
        ).start()

    def _take_away(self, how: str) -> None:
        """Only with the lock."""
        if self._lies == how:
            self._lies = ""
            self.tools.stage.send({"art": "stab", "an": False})

    def _thread(self, run: _Run, action: Callable, *what: Any) -> None:
        try:
            action(run, *what)
        except Exception as error:  # noqa: BLE001  only to look at
            self.tools.log.write("fehler", name="lesestab", grund=repr(error)[:200])
        with self._lock:
            if self._runs.get(run.how) is run:
                del self._runs[run.how]
                self._take_away(run.how)
        run.done.set()
        run.reported.set()

    @property
    def is_following(self) -> bool:
        run = self._runs.get("maus")
        return run is not None and not run.done.is_set()

    def end(self, *kinds: str) -> bool:
        """Enough of it. True: there was one."""
        there_was = False
        with self._lock:
            for how in kinds or ("stimme", "maus"):
                if (run := self._runs.pop(how, None)) is not None:
                    run.done.set()
                    there_was = True
                self._take_away(how)
        return there_was

    def _send(self, run: _Run, **more: Any) -> bool:
        with self._lock:  # after the end nothing comes any more, and the voice goes first
            if (
                self._runs.get(run.how) is not run
                or run.done.is_set()
                or run.how == "maus"
                and self._lies == "stimme"
            ):
                return False
            self._lies = run.how
            self.tools.stage.send({"art": "stab", "an": True, "wie": run.how, **more})
            return True

    def _may(self) -> bool:
        tools = self.tools
        return check("markierung", {}, tools.hands.front_target(), tools.rules).kind == ALLOWED

    def _screen_width(self) -> int:
        return getattr(self.tools.view, "width", 0) or 1920

    # -- with the voice ---------------------------------------------------------------------------
    def accompany(self, text: str) -> Callable | None:
        """What Voice.say gets as show, or None: then it does not work here, and reading aloud goes
        on as otherwise.
        """
        tools = self.tools
        try:
            if (
                not tools.busy_sign.counts()
                or not getattr(tools.voice, "shows_along", False)
                or getattr(tools.hands, "scroll_view", None) is None
                or not text.strip()
            ):
                return None
        except Exception:  # noqa: BLE001
            return None
        run = _Run("stimme")
        self._begin(run, self._read_along, text)
        return lambda sentence: run.queue.put((sentence, self.clock()))

    def _read_along(self, run: _Run, text: str) -> None:
        from ..audio.voice import spoken_pieces

        tools, hands = self.tools, self.tools.hands
        if not self._may():
            return
        front, view = hands.front_handle(), hands.scroll_view()
        if hands.front_target().process.lower() in tools.rules.browser and blocked_site_in(
            re.sub(r"^\w+://", "", view.address() or "").split("/")[0], tools.rules
        ):
            return
        sentences = [shown for _, shown in spoken_pieces(text)]
        texts = view.texts()
        paragraphs = sorted(
            (Original(number, said, sentences) for number, said in enumerate(texts)),
            key=lambda original: -original.found,
        )
        # otherwise something else stands there that only sounds the same in one sentence (a
        # greeting)
        originals = [original for original in paragraphs if 2 * original.found >= len(sentences)]
        tools.log.write(
            "lesestab",
            wie="stimme",
            saetze=len(sentences),
            gefunden=paragraphs[0].found if paragraphs else 0,
            **(
                {}
                if originals
                else {
                    "grund": "nicht im Text"
                    if any(said.strip() for said in texts)
                    else "Windows nennt keinen Text"
                }
            ),
        )
        if not originals:
            return
        still, lies, since, until = len(sentences), None, self.clock(), None
        while not run.done.is_set():
            try:
                sentence, when = run.queue.get(timeout=0.08)
            except queue.Empty:
                # another window; no sentence came; everything has been said, or somebody
                # interrupted it
                if (
                    hands.front_handle() != front
                    or self.clock() > (since + COMES_S if until is None else until)
                    or until is not None
                    and not tools.voice.speaking.is_set()
                ):
                    return
                continue
            came = self.clock()
            # the text may be there already before the sound comes
            while (
                not tools.voice.sounding.is_set()
                and self.clock() - came < VOICE_S
                and not run.done.wait(0.02)
            ):
                when = self.clock()
            duration = tools.voice.takes_s or PER_CHARACTER_S * len(sentence)
            still, until = still - 1, when + duration + (0.4 if still <= 1 else COMES_S)
            if hands.front_handle() != front:
                continue
            for original in originals:
                if (spots := original.next_one(sentence)) and (
                    found := view.visible_part(
                        original.number, *(place := view.nearest(original.number, spots))
                    )
                ) is not None:
                    break
            else:  # this sentence cannot be seen right now
                continue
            original.from_here = place[1]
            if original is not originals[0]:
                originals, lies = (
                    [
                        original,
                        *(character for character in originals if character is not original),
                    ],
                    None,
                )
            new = {}
            # for the first time, or the page stands differently now
            if lies is None or not all(
                any(
                    abs(line[1] - character[1]) <= 3
                    and line[0] >= character[0] - 4
                    and line[2] <= character[2] + 4
                    for character in lies
                )
                for line in found.lines
            ):
                whole = view.visible_part(original.number, *original.around(*place)) or found
                lies = whole.lines + found.lines
                new = self._image(whole, lies)
            self._send(
                run,
                **new,
                satz=[list(line) for line in found.lines],
                dauer=round(duration, 2),
                schon=round(self.clock() - when, 2),
            )

    def _image(self, found: Any, lines: Any) -> dict:
        tools, line = self.tools, max(found.line_height, 6.0)
        left, top, right, bottom = (
            min(character[0] for character in lines),
            min(character[1] for character in lines),
            max(character[2] for character in lines),
            max(character[3] for character in lines),
        )
        start = [
            round(max(left - 3 * line, found.view[0])),
            round(max(top - 3 * line, found.view[1])),
            round(min(right + 3 * line, found.view[2])),
            round(min(bottom + 3 * line, found.view[3])),
        ]
        return {
            "bild": tools.eyes.as_url(tools.eyes.watch(start)),
            "von": start,
            "zeilen": [list(character) for character in found.lines],
            "mal": times_for(line, self._screen_width(), found.scale),
        }

    # -- under the mouse --------------------------------------------------------------------------
    def follow(self) -> str:
        """For Claude: what counts now."""
        from ..tools.errors import WrongInput

        tools = self.tools
        if not tools.busy_sign.counts():
            raise WrongInput(
                "Den Lesestab gibt es nur mit der Figur Aurora. Sagen Sie ihm das und bieten Sie "
                "an, sie einzuschalten"
            )
        if not hasattr(tools.hands, "front_handle") or not hasattr(tools.eyes, "watch"):
            raise WrongInput("Das geht hier nicht")
        if not self._may():
            raise WrongInput("Dieses Fenster ist gesperrt, darin gibt es keinen Lesestab")
        self.end("stimme")  # the user wants it themselves now
        run = _Run("maus")
        self._begin(run, self._follow)
        run.reported.wait(FIRST_S)  # what it tells Claude it has seen and does not only intend
        tools.log.write("lesestab", wie="maus", stand=run.state)
        if run.state not in ("da", "fenster", "maus"):
            self.end("maus")
            raise WrongInput(
                "Der Lesestab erscheint gerade nicht"
                + (": Vom Bildschirm geht kein Bild" if run.state == "blind" else "")
                + ". Sagen Sie ihm das"
            )
        stays = "bis der Nutzer genug hat (lesestab: false, oder er sagt Stopp)."
        if run.state == "da":
            return f"OK, er liegt jetzt unter der Maus, in diesem Fenster, {stays}"
        reason, when = (
            (
                "Vorn liegt gerade nichts, worin er lesen könnte (Ihr eigenes Fenster oder der "
                "Desktop)",
                "ein anderes Fenster vorn ist, und bleibt in diesem",
            )
            if run.state == "fenster"
            else ("Die Maus ist gerade nicht im Fenster vorn", "sie darin ist")
        )
        return (
            f"OK, bereit, aber noch nicht zu sehen: {reason}. Er kommt unter die Maus, sobald "
            f"{when}, {stays} Sagen Sie ihm das."
        )

    def _follow(self, run: _Run) -> None:
        import numpy as np

        tools, hands = self.tools, self.tools.hands
        # in front: its window. It is the first one in which it appears: if the user typed the wish
        # to Morph, that one's window is in front first
        front, end, free = None, self.clock() + AT_MOST_S * 3600, 0.0
        strip: Any = None
        box: Any = None
        last: list | None = None
        look, away, blind = -1e9, 0, 0
        while not run.done.wait(BEAT_S) and self.clock() < end and tools.busy_sign.counts():
            # the voice took it: afterwards it comes with a fresh image
            if strip is not None and self._lies != "maus":
                strip, free = None, self.clock() + CLOSES_S
            if self._lies == "stimme" or self.clock() < free:
                continue
            wanted, right = None, getattr(hands, "working_window", lambda: None)()
            here, state = hands.front_handle(), "fenster"
            if right and front in (None, here):
                if front is None:
                    self._scale = getattr(hands, "front_scale", lambda: 1.0)()
                wanted, state = self._strip(right, *hands.cursor()), "maus"
            # another window, or the mouse is not in it: away with it until it is back. Not the
            # first time, when dragging quickly the mouse is sometimes beside it for a moment
            if wanted is None:
                away += 1
                if away == 3:
                    run.state = state
                    run.reported.set()
                    if strip is not None:
                        strip = None
                        with self._lock:
                            self._take_away("maus")
                continue
            away, margin = 0, STRIP * self._scale / 2
            x, y = hands.cursor()
            far = (
                strip is None
                or strip[0] != wanted[0]
                or strip[2] != wanted[2]
                or not (y >= strip[1] + margin or strip[1] == wanted[1])
                or not (y < strip[3] - margin or strip[3] == wanted[3])
            )
            if not far and self.clock() - look < LOOK_S:
                continue
            look = self.clock()
            try:
                if not self._may():
                    return
                new = tools.eyes.watch(wanted if far else strip)
            except OSError:  # not right now: the next time
                blind += 1
                if blind == 5 and not run.state:  # from the start, in video mode for example
                    run.state = "blind"
                    run.reported.set()
                continue
            changed = far or not np.array_equal(new, box)
            strip, box = wanted if far else strip, new
            lines = [
                [left + strip[0], top + strip[1], right + strip[0], bottom + strip[1]]
                for left, top, right, bottom in lines_in_image(box, x - strip[0], self._scale)
            ]
            if not changed and lines == last:
                continue
            last, heights = lines, sorted(row[3] - row[1] for row in lines)
            # without the air around it (lines_in_image)
            line = heights[len(heights) // 2] / 1.28 if heights else 18 * self._scale
            if self._send(
                run,
                zeilen=lines,
                mal=times_for(line, self._screen_width(), self._scale),
                **({"bild": tools.eyes.as_url(box), "von": list(strip)} if changed else {}),
            ):
                front, run.state = here, "da"
                run.reported.set()

    _scale = 1.0

    def _strip(self, right: Sequence[int], x: int, y: int) -> list[int] | None:
        """The strip around the mouse, in this window (Hands.work_window)."""
        if not (right[1] <= x < right[3] and right[2] <= y < right[4]):
            return None
        height = round(STRIP * self._scale)
        return [
            int(right[1]),
            max(int(y) - height, int(right[2])),
            int(right[3]),
            min(int(y) + height, int(right[4])),
        ]
