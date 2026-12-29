"""Drawing while Claude is still writing (only with Claude Code, subscription_brain.py).

A call of `zeichne` or `erklaere` often takes ten seconds and more to write, and the board used to
stay empty for that long. Now the LiveDrawer reads the input along, piece by piece
(input_json_delta), and shows what is finished in it:
  zeichne    the first shape as soon as the next one has begun, and then one after the other; a 3D
  model grows part by part
  erklaere   the first step with its sentence as soon as it is complete. While Morph speaks, Claude
  writes the next ones

What happens here is only done earlier. When the actual call arrives (which is only when everything
is written), it takes over what is there already: the whole input is checked as always, and nothing
is drawn or said twice. If something does not fit together, what was drawn ahead goes away, and
everything runs as before. If the call never arrives (the stream breaks off, or Claude Code cannot
read the input), no half drawing stays. Marks on the screen (circle, arrow with coordinates) always
wait for the call, and only the call goes on drawing on a board that is up already: there Claude
usually changes something, and that is known only at the end.

The stream only ever leads to drawings on Morph's own stage, never to an action on the PC, not even
the beginning of a sequence: that always waits for the whole, checked call. That is why there is no
list here that could be extended, but a reader of its own for each of the two tools, and neither of
them calls a tool. For the call `reflex` it only says that Claude is writing one (ReflexPreview).
"""

from __future__ import annotations

import copy
import json
import re
import threading
import time
from collections.abc import Callable, Iterable
from typing import Any

from ..common import texts
from ..overlay.board import BOARD_FORMS

# what the next piece is -> the method of the tools object that draws it
DRAW_AHEAD = {
    "beginn": "begin_ahead",
    "dazu": "add_ahead",
    "modell": "model_ahead",
    "modell_fertig": "finish_model_ahead",
}
MODEL_FROM = 2  # with this many parts the model is shown for the first time
# new ones come this often: each time the stage lets it glide softly into its new size (about 1 s)
MODEL_INTERVAL_S = 1.6
MAX_LENGTH, MAX_DEPTH = 200_000, 30


class JsonStream:
    """Reads JSON while it is being written.

    `root` grows with it; what is still open is in `_stack`. A value is only there when it is
    complete: there are no half strings or numbers. Broken JSON means ValueError, and nothing more
    after that.
    """

    def __init__(self) -> None:
        self.root: Any = None
        self._stack: list = []  # open objects and lists
        # for each of them the name whose value comes now; None: a name comes
        self._names: list = []
        self._text: list[str] | None = None  # inside a string
        self._word = ""  # number, true, false, null
        self._escaped = self.broken = False
        self.length = 0

    def feed(self, piece: str) -> None:
        if self.broken:
            return
        try:
            self.length += len(piece)
            if self.length > MAX_LENGTH:
                raise ValueError("zu lang")
            for character in piece:
                self._character(character)
        except (ValueError, IndexError, TypeError, RecursionError):
            self.broken = True
            raise ValueError("kein gültiges JSON") from None

    def _character(self, character: str) -> None:
        if self._text is not None:
            if self._escaped:
                self._escaped = False
            elif character == "\\":
                self._escaped = True
            elif character == '"':
                text, self._text = json.loads('"' + "".join(self._text) + '"', strict=False), None
                if (
                    isinstance(self._stack[-1] if self._stack else None, dict)
                    and self._names[-1] is None
                ):
                    self._names[-1] = text
                else:
                    self._value(text)
                return
            self._text.append(character)
            return
        if self._word and character not in ",]} \t\r\n":
            self._word += character
            return
        if self._word:
            word, self._word = self._word, ""
            self._value(json.loads(word))
        if character == '"':
            self._text = []
        elif character in "{[":
            new: dict | list = {} if character == "{" else []
            self._value(new, is_open=True)
            self._stack.append(new)
            self._names.append(None)
            if len(self._stack) > MAX_DEPTH:
                raise ValueError("zu tief")
        elif character in "}]":
            if not isinstance(self._stack.pop(), dict if character == "}" else list):
                raise ValueError("falsche Klammer")
            self._names.pop()
        elif character not in ",: \t\r\n":
            self._word = character

    def _value(self, value: Any, is_open: bool = False) -> None:
        if not self._stack:
            if self.root is not None:
                raise ValueError("zwei Werte")
            self.root = value
        elif isinstance(self._stack[-1], list):
            self._stack[-1].append(value)
        else:
            if self._names[-1] is None:
                raise ValueError("Wert ohne Namen")
            self._stack[-1][self._names[-1]] = value
            self._names[-1] = None

    def open(self, value: object) -> bool:
        return any(container is value for container in self._stack)

    def finished_count(self, items: Any) -> int:
        """How many entries of the list are complete."""
        return (
            len(items) - (1 if items and self.open(items[-1]) else 0)
            if isinstance(items, list)
            else 0
        )


class PartialInput:
    """A call that Claude is writing right now, and what of it can be seen already."""

    def __init__(self, name: str, call_id: str, clock: Callable[[], float]) -> None:
        self.name, self.call_id, self.clock = name, call_id, clock
        self.stream = JsonStream()
        # did the input really come in pieces? (log "eingabe")
        self.pieces, self.last_t = 0, 0.0
        self.first_t: float | None = None
        self.shown_t: float | None = None
        # what was there before it showed anything: so it can be taken back (building_together.py)
        self.before: list | None = None
        # "uebergabe": the actual call is here; "abbruch": it does not come any more
        self.ended = ""
        self.raw: list = []  # the shapes or steps that are up already, as Claude wrote them
        self.placed: list[dict] = []  # the shapes drawn for them, with their number
        self.drawn: list[dict] = []  # the same, as the stage got them
        # the growing 3D model: index in the shapes, parts shown, since when
        self.model: dict | None = None
        # what was known about the whole drawing at the beginning (dauer_s, bleiben, wo ...)
        self.details: dict = {}
        self.thread: threading.Thread | None = None

    def field(self, name: str) -> Any:
        root = self.stream.root
        return root.get(name) if isinstance(root, dict) else None


class ReflexPreview:
    """Notices already at the beginning of the call `reflex` that Claude is writing a program: it
    takes some seconds until all of it is there, and for that long the user would not know what
    is going on. Gets every event of the stream, from Claude Code (subscription_brain.py) and
    from the API (api_brain.py). It only says so; nothing is ever run from it.
    """

    ACTION = re.compile(r'"tu"\s*:\s*"(\w+)"')

    def __init__(
        self, collection: Callable[[], Any] = lambda: None, may: Callable[[], bool] = lambda: True
    ) -> None:
        # reflexes.Reflexes or None; the same limits as for the call itself
        self.collection, self.may = collection, may
        # which block of the reply it is; None: none, or decided already
        self._index: Any = None
        self._text = ""

    def event(self, event: Any) -> None:
        get = (
            (lambda item, name: item.get(name))
            if isinstance(event, dict)
            else (lambda item, name: getattr(item, name, None))
        )
        try:
            kind = get(event, "type")
            if (
                kind == "content_block_start"
                and (block := get(event, "content_block")) is not None
                and get(block, "type") == "tool_use"
            ):
                self._index, self._text = (
                    get(event, "index")
                    if str(get(block, "name") or "").rpartition("__")[2] == "reflex"
                    else None,
                    "",
                )
            elif (
                kind == "content_block_delta"
                and self._index is not None
                and get(event, "index") == self._index
                and (delta := get(event, "delta")) is not None
                and get(delta, "type") == "input_json_delta"
            ):
                self._text += str(get(delta, "partial_json") or "")
                if (
                    (action := self.ACTION.search(self._text)) is None
                    and '"programm"' not in self._text
                    and len(self._text) < 20_000
                ):
                    return
                self._index = None
                # if it is practising already, the card is up
                if (
                    (action is None or action[1] in ("sofort", "ueben", "mitlesen"))
                    and (reflexes := self.collection()) is not None
                    and reflexes.practising is None
                    and self.may()
                ):
                    reflexes.is_writing()
        except Exception:  # only a sentence: the call itself goes its way
            self._index = None


class LiveDrawer:
    """Between the reader of Claude Code (on_event, on_results, cancel) and the tool service
    (take_over). It draws and speaks in a thread of its own: the reader never waits, and the
    actual call only until a sentence that has begun is finished.
    """

    def __init__(
        self,
        tools: Any,
        log: Any,
        is_enabled: Callable[[], bool] = lambda: True,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.tools, self.log, self.is_enabled, self.clock = tools, log, is_enabled, clock
        self._new = threading.Condition()
        self._current: PartialInput | None = None
        self._index: Any = None  # which block of the reply it is
        # calls in this reply: only the first one may be drawn ahead, otherwise the drawing would
        # come before the click
        self._calls = 0
        self.has_spoken = False  # could a step already be heard ahead in this task?

    # -- from the reader --------------------------------------------------------------------------
    def start_task(self) -> None:
        """A new task."""
        self.has_spoken = False
        self._calls = 0

    def on_event(self, event: dict) -> None:
        """One event of the stream. An error here only means that nothing is drawn ahead."""
        try:
            kind = event.get("type")
            if kind == "message_start":
                self._calls = 0
                # the last call never arrived, and Claude is writing on
                self.cancel("nicht aufgerufen")
            elif (
                kind == "content_block_start"
                and (block := event.get("content_block") or {}).get("type") == "tool_use"
            ):
                self._calls += 1
                self._begins(
                    event.get("index"),
                    str(block.get("name") or "").rsplit("__", 1)[-1],
                    str(block.get("id") or ""),
                )
            elif (
                kind == "content_block_delta"
                and (delta := event.get("delta") or {}).get("type") == "input_json_delta"
                and event.get("index") == self._index
            ):
                self._piece(str(delta.get("partial_json") or ""))
        except Exception as error:
            self.log.write("fehler_mitzeichnen", grund=repr(error)[:200])
            self.cancel("Fehler")

    def _begins(self, index: Any, name: str, call_id: str) -> None:
        with self._new:
            self._index = None
            if name not in self._readers() or self._current is not None or self._calls > 1:
                return
            self._index, self._current = index, PartialInput(name, call_id, self.clock)

    def _piece(self, text: str) -> None:
        with self._new:
            current = self._current
            if current is None or current.ended or not text:
                return
            current.pieces, current.last_t = current.pieces + 1, self.clock()
            current.first_t = current.first_t if current.first_t is not None else current.last_t
            if current.stream.broken:
                return
            try:
                current.stream.feed(text)
            # Claude Code notices it too and drops the call; until then nothing more is added
            except ValueError:
                return
            if (
                current.thread is None
                and isinstance(
                    items := current.field("formen" if current.name == "zeichne" else "schritte"),
                    list,
                )
                and items
                and self.is_enabled()
                and self.tools.may_draw_ahead()
            ):
                # the thread speaks in the language of this sentence
                keep_language = getattr(texts, "keeping_language", lambda function: function)
                current.thread = threading.Thread(
                    target=keep_language(self._run), args=(current,), daemon=True
                )
                current.thread.start()
            self._new.notify_all()

    def on_results(self, call_ids: Iterable[object]) -> None:
        """Claude got a result for these calls.

        If ours is among them without having arrived here, Claude Code refused it.
        """
        if (current := self._current) is not None and current.call_id in call_ids:
            self.cancel("abgelehnt")

    def cancel(self, reason: str) -> None:
        """The call does not come any more."""
        with self._new:
            current, self._current, self._index = self._current, None, None
            if current is None:
                return
            current.ended = "abbruch"
            self._new.notify_all()
        self._wait_for(current)
        self._write_log(current, reason)
        self._discard(current)

    # -- from the tool service --------------------------------------------------------------------
    def take_over(self, name: str) -> PartialInput | None:
        """The actual call is here: what of it is up already.

        Waits until a step that has begun is spoken to its end. None: nothing.
        """
        with self._new:
            current, self._current, self._index = self._current, None, None
            if current is None:
                return None
            current.ended = "uebergabe" if current.name == name else "abbruch"
            self._new.notify_all()
        self._wait_for(current)
        self._write_log(current, "" if current.name == name else "anderer Aufruf")
        if current.name != name:
            self._discard(current)
            return None
        return current if current.raw or current.model else None

    def is_shown_already(self, name: str) -> bool:
        """Can anything of the call that comes now be seen already?"""
        current = self._current
        return current is not None and current.name == name and bool(current.raw or current.model)

    @staticmethod
    def _wait_for(current: PartialInput) -> None:
        if current.thread is not None and current.thread is not threading.current_thread():
            # ends after the running step, and at once on a stop (_speak_once in tools/lessons.py)
            current.thread.join()

    def _discard(self, current: PartialInput) -> None:
        """Nothing half stays.

        What has been said in an explanation stays on the board as after every interruption.
        """
        if current.name == "erklaere":
            self.tools.end_lesson()
        elif current.placed:
            self.tools.take_ahead(current)

    def _write_log(self, current: PartialInput, reason: str) -> None:
        """To be seen on the PC: did the input come in pieces (stuecke, dauer_s), and how much
        earlier was the first thing up (vor_s)?
        """
        if current.first_t is None:
            return
        entry = {
            "name": current.name,
            "stuecke": current.pieces,
            "zeichen": current.stream.length,
            "dauer_s": round(current.last_t - current.first_t, 2),
            "gezeigt": len(current.raw) + bool(current.model),
        }
        if current.shown_t is not None:
            entry |= {
                "erstes_nach_s": round(current.shown_t - current.first_t, 2),
                "vor_s": round(
                    max(self.clock() - current.shown_t, 0.0)
                    if reason
                    else max(current.last_t - current.shown_t, 0.0),
                    2,
                ),
            }
        self.log.write("eingabe", **entry, **({"grund": reason} if reason else {}))

    # -- the thread that draws and speaks ---------------------------------------------------------
    def _readers(self) -> dict:
        return {"zeichne": self._draw, "erklaere": self._explain}

    def _wait(self, current: PartialInput, look: Callable[[], tuple[Any, float | None]]) -> Any:
        """Until `look` gives something (never None) or it is over.

        look: () -> (result or None, look again in this many seconds at the latest).
        """
        with self._new:
            while True:
                if current.ended or self.tools.stop.is_set():
                    return None
                found, in_s = look()
                if found is not None:
                    return copy.deepcopy(found)  # Claude goes on writing it
                self._new.wait(0.2 if in_s is None else min(max(in_s, 0.01), 0.2))

    def _run(self, current: PartialInput) -> None:
        from ..tools.errors import Stopped, WrongInput

        try:
            self._readers()[current.name](current)
        except (WrongInput, Stopped):  # the actual call says it; on a stop the task ends anyway
            pass
        except Exception as error:
            self.log.write("fehler_mitzeichnen", grund=repr(error)[:200])

    def _mark_shown(self, current: PartialInput) -> None:
        current.shown_t = current.shown_t if current.shown_t is not None else self.clock()
        self.tools.drew_ahead(current.name)

    def _explain(self, current: PartialInput) -> None:
        while True:
            count = len(current.raw)
            steps = self._wait(
                current,
                lambda: (
                    current.field("schritte")[: count + 1]
                    if current.stream.finished_count(current.field("schritte")) > count
                    else None,
                    None,
                ),
            )
            if steps is None:
                return
            if (
                "titel" not in current.stream.root
                and not current.raw
                and any(shape.get("form") in BOARD_FORMS for shape in steps[0].get("formen") or ())
            ):
                return  # the title of the board would come only afterwards
            current.details = current.details or {
                name: copy.deepcopy(current.stream.root.get(name))
                for name in ("titel", "wo", "spur")
            }
            # after an error Claude sends everything again: not a second time what the user has
            # heard already
            if not self.tools.already_explained(steps):
                self._mark_shown(current)
                self.has_spoken = True
                self.tools.remember_purpose(current.stream.root)
                self.tools.explain_further(
                    steps,
                    str(current.details["titel"] or ""),
                    str(current.details["wo"] or ""),
                    current.details["spur"] is True,
                    count,
                )
            current.raw = steps

    def _draw(self, current: PartialInput) -> None:
        while (following := self._wait(current, lambda: self._next(current))) is not None:
            kind, *arguments = following
            if not current.details:
                current.details = {
                    name: copy.deepcopy(current.stream.root.get(name))
                    for name in ("dauer_s", "bleiben", "wo", "vorher_wischen", "spur")
                }
            with self.tools.exclusive_board():
                if current.before is None and self.tools.features.building_together is not None:
                    current.before = self.tools.features.building_together.steps.drawn()
                if (
                    current.ended
                    or self.tools.stop.is_set()
                    or not getattr(self.tools, DRAW_AHEAD[kind])(current, *arguments)
                ):
                    return
            self._mark_shown(current)

    def _next(self, current: PartialInput) -> tuple:
        """What is to be drawn now. Called with the lock held."""
        shapes = current.field("formen") or []
        # only what is new for something that is up already: only the call makes the whole of it
        # (building_together.py)
        if any(isinstance(one, dict) and one.get("dazu") for one in shapes):
            return None, None
        finished, model = current.stream.finished_count(shapes), current.model
        if model is not None and len(current.raw) == model["stelle"]:  # it is still growing
            shape = shapes[model["stelle"]]
            if finished > model["stelle"]:
                return ("modell_fertig", shape), None
            parts, wait_s = (
                current.stream.finished_count(shape.get("teile")),
                model["ab"] + MODEL_INTERVAL_S - self.clock(),
            )
            return (
                (
                    (
                        "modell",
                        shapes[: model["stelle"]],
                        {**shape, "teile": shape["teile"][:parts]},
                    ),
                    None,
                )
                if parts > model["teile"] and wait_s <= 0
                else (None, wait_s if parts > model["teile"] else None)
            )
        if current.raw and finished > len(current.raw):
            return ("dazu", shapes[len(current.raw) : finished]), None
        before = len(current.raw) or (1 if finished and shapes[0].get("form") == "tafel" else 0)
        # a second model comes as a whole
        if len(shapes) <= before or current.raw and model is not None:
            return None, None
        first = shapes[before]
        # the next character shows whether anything follows; if it is the only one, the call comes
        # at once anyway
        if finished > before:
            return (
                (("beginn", shapes[: before + 1]), None)
                if len(shapes) > before + 1
                else (None, None)
            )
        # a surface says something on its own
        if (
            isinstance(first, dict)
            and first.get("form") == "modell"
            and first.get("text")
            and not {"vorlage", "ohne", "zoom", "x"} & set(first)
            and (present := current.stream.finished_count(first.get("teile")))
            and (present >= MODEL_FROM or first["teile"][0].get("art") == "flaeche")
        ):
            return (
                "modell",
                shapes[:before],
                {**first, "teile": first["teile"][: current.stream.finished_count(first["teile"])]},
            ), None
        return None, None
