"""What Morph is really doing at this moment, for the figure Aurora: it is reading the whole window
in front, or it is typing. Aurora then becomes the line of light over it or the text cursor
(web/aurora_arbeit.js).

So that Aurora is there when it begins, and not a second later, this reports as soon as it is
settled what Morph will do (soon): Claude names the tool before it writes its text, and for pointing
and dragging the spot is found before anything happens. If it then does not come to that, it says so
too, and Aurora leaves again.

Only what happens is reported, and how it ended: if the reading did not work, the line breaks off.
Only where it happens goes to the stage (real pixels), never a word of it. If Aurora is not chosen,
nothing at all happens here. And nothing of it holds up the task or raises: a thread of its own
looks where the text cursor is.
"""

from __future__ import annotations

import contextlib
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

BEAT_S = 0.07  # this often it looks where the text cursor is
# What comes next when Claude names a tool like this. Only with the first call of an answer the
# place is settled already: before the second one, the first one still happens
SOON = {"dokument": "liest", "type": "schreibt", "text_aendern": "schreibt"}
# afterwards it is somewhere on the screen again: for this long the way home is not worth it
STAYS_S = frozenset(
    {
        "zeige",
        "zeichne",
        "erklaere",
        "fuehre",
        "folge",
        "key",
        "scroll",
        "klick_element",
        "left_click",
        "right_click",
        "double_click",
        "triple_click",
        "left_click_drag",
        *SOON,
    }
)


class BusySign:
    def __init__(self, tools: Any) -> None:
        self.tools = tools  # toolbox.Toolbox
        self.is_on = lambda: False  # from the main program: is the figure Aurora?
        self._reading = False  # Morph is reading right now, and it can be seen
        # this many readings are inside one another: it is over with the outermost one
        self._nested = 0
        self._calls = 0  # calls in the answer that Claude is writing right now
        self._coming = ""  # this it has reported already, and it has not happened yet

    def _send(self, what: str, is_on: bool, **more: Any) -> None:
        self.tools.stage.send({"art": "taetig", "was": what, "an": is_on, **more})

    def counts(self) -> bool:
        try:
            return bool(self.is_on())
        except Exception:  # noqa: BLE001  only to look at
            return False

    # -- soon -------------------------------------------------------------------------------------
    def event(self, error: Any) -> None:
        """Every piece of the answer while Claude is writing it (subscription_brain.py,
        api_brain.py).

        Never holds anything up and never raises.
        """
        read_field = (
            (lambda x, count: x.get(count))
            if isinstance(error, dict)
            else (lambda x, count: getattr(x, count, None))
        )
        try:
            kind = read_field(error, "type")
            # the calls of the last answer are done, one way or the other
            if kind == "message_start":
                self._calls = 0
                self.not_after_all()
            elif (
                kind == "content_block_start"
                and (command := read_field(error, "content_block")) is not None
                and read_field(command, "type") == "tool_use"
            ):
                self._calls += 1
                name = str(read_field(command, "name") or "").rpartition("__")[2]
                if name not in STAYS_S or not self.counts():
                    return
                # what Morph has remembered, it perhaps does not read again
                if (
                    self._calls > 1
                    or name not in SOON
                    or name == "dokument"
                    and getattr(self.tools.document, "_read_text", None) is not None
                ):
                    self._send("gleich", True)
                else:
                    # where the text cursor is, Windows perhaps only says after a while
                    threading.Thread(
                        target=self._soon, args=(SOON[name],), daemon=True, name="taetig gleich"
                    ).start()
        except Exception as f:  # noqa: BLE001
            self._silently(f)

    def _soon(self, how: str) -> None:
        hands, number = self.tools.hands, self._calls
        try:
            if how == "liest":
                right = hands.working_window()
                where = {"feld": right[1:5]} if right else {}
            else:
                place = hands.text_cursor() if hasattr(hands, "text_cursor") else None
                where = (
                    {"ort": place}
                    if place
                    else {"feld": arguments}
                    if (arguments := getattr(hands, "writing_spot", lambda: None)())
                    else {}
                )
            if where and self._calls == number:
                self.soon(how, **where)
        except Exception as error:  # noqa: BLE001
            self._silently(error)

    def soon(self, how: str, **where: Any) -> None:
        """This is what Morph does next, and here: place (a point, or the text cursor) or box (a
        rectangle), in real pixels.
        """
        if self.counts():
            self._coming = how
            self._send(
                "gleich",
                True,
                wie=how,
                **{
                    key: [int(value) for value in cursor_place]
                    for key, cursor_place in where.items()
                },
            )

    def not_after_all(self) -> None:
        """It did not come to that."""
        if self._coming:
            self._coming = ""
            self._send("gleich", False)

    # -- reading ----------------------------------------------------------------------------------
    @contextmanager
    def reads(self) -> Iterator[Callable[[], None]]:
        """Inside it Morph reads the whole window in front.

        It can be seen from the first page() on. Whoever reads calls what is given back as soon as
        everything is there; if that does not come, it did not work.
        """
        worked = []
        self._nested += 1
        try:
            yield lambda: worked.append(True)
        finally:
            self._nested -= 1
            if not self._nested and self._reading:
                self._reading = False
                self._send("liest", False, gut=bool(worked))

    def page(self) -> None:
        """Now Morph is reading what is in the window: at the beginning, and again with every page
        while paging.
        """
        try:
            if (
                self._nested
                and self.counts()
                and (question := getattr(self.tools.hands, "working_window", None)) is not None
                and (right := question())
            ):
                self._reading, self._coming = True, ""
                self._send("liest", True, feld=[int(value) for value in right[1:5]])
        except Exception as error:  # noqa: BLE001
            self._silently(error)

    # -- typing -----------------------------------------------------------------------------------
    @contextmanager
    def writes(self) -> Iterator[None]:
        """As long as Morph types or pastes into the field in focus."""
        if not self.counts():
            yield
            return
        self._coming, end = "", threading.Event()
        thread = threading.Thread(
            target=self._follow, args=(end,), daemon=True, name="taetig schreibt"
        )
        thread.start()
        try:
            yield
        finally:
            end.set()  # nobody waits for the thread: it looks once more and then reports the end

    def _follow(self, end: threading.Event) -> None:
        hands, last, shown = self.tools.hands, None, False
        try:
            cursor, box = (
                getattr(hands, "text_cursor", lambda: None),
                getattr(hands, "writing_spot", None),
            )
            while True:
                done = end.is_set()  # before the look: after the last character it looks once more
                if (place := cursor()) is not None and place != last:
                    last, shown = place, True
                    self._send("schreibt", True, ort=[int(value) for value in place])
                # browsers and VS Code name no text cursor to Windows: then the field, asked once
                elif place is None and box is not None:
                    asked, box = box(), None
                    if asked:
                        shown = True
                        self._send("schreibt", True, feld=[int(value) for value in asked])
                if done:
                    break
                end.wait(BEAT_S)
        except Exception as error:  # noqa: BLE001
            self._silently(error)
        if shown:
            self._send("schreibt", False)

    # -- dragging ---------------------------------------------------------------------------------
    def carried(self) -> None:
        self._coming = ""

    def did_not_drag(self) -> None:
        """The dragging did not work (the user reached for the mouse): then Aurora carries nothing
        either.
        """
        self._coming = ""
        if self.counts():
            self._send("traegt", False)

    def _silently(self, error: Exception) -> None:
        with contextlib.suppress(Exception):
            self.tools.log.write("fehler", name="taetig", grund=repr(error)[:200])
