"""Building in exchange: step by step in front of the user's eyes, and they may talk into it at any
time (since 0.9.2).

Three things that belong together:
- Steps: the one list of what Morph has visibly done last, and how to undo it: drawing, text, files,
  windows, otherwise Ctrl+Z. The ways back existed already, one by one (files.undo,
  text_changes.undo, wische); here it says which of them is the right one now. What cannot be undone
  safely is in it as well and says so: otherwise "das davor war besser" would take away something
  older.
- BuildingTogether: as long as they build together, what the user calls out without the name counts
  too. Together means: the user said so (Claude understands that and reports it with the tool
  `austausch`), or "Hör immer zu" is on. It only counts while a task is running or shortly after it,
  never from Morph's own loudspeaker, and never when something can be heard on the PC. Whether the
  sentence really fits the last step is decided by Claude, not by a list of words; the short list
  here only saves time (STOP). If in doubt, the building goes on.
- Whoever talks into it is given room: before the next step Morph waits a moment until the sentence
  is there. And Claude learns what could be seen when the sentence began. Otherwise, with quick
  steps, it would undo the wrong one.
- Whoever cannot keep up gets a short sentence for every step, what and why. It is spoken, the step
  appears along with it, and the next sentence waits until this one has been spoken or read. On
  request (Claude understands it, erklaeren) or always ([versuche] erklaeren).

An interjection without the name never gives a right: the task loses those of the key with it
(everyday._drop_rights), and its words never count as asked for or dictated (toolbox.hear).

Why it goes one after the other so quickly: Claude Code carries out every call as soon as it has
been written, and only asks Claude after the last one. So several small steps in one answer only
cost the writing, while each in an answer of its own costs a whole round. Measured with the real
Claude (Opus 5.6, simulated desktop): before, it wrote one paragraph and then asked whether to go
on. That is why SCHEMA says so clearly that it does not do that.

Switched off ([versuche] austausch = false), nobody loads this file.
"""

from __future__ import annotations

import collections
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any, ClassVar

from ..audio import unanswered_calls
from ..common.texts import T
from ..safety.gatekeeper import ALLOWED, Target, check, why_blocked

REMEMBERED = 20  # how many steps back are still known
# an interjection is short; what is longer is probably someone telling someone else something
LONG_WORDS = 14
STAYS_S = 120.0  # if the next task begins this soon afterwards, they go on building together
# how long the user may finish talking before the next step; if it was not meant for Morph, it does
# not wait again for this long
LET_FINISH_S, AGAIN_S = 3.5, 6.0
# a person needs this long to see something and open their mouth: what is younger cannot be meant
# yet
SEES_S = 0.4
# where Windows does not hand out the text, Ctrl+Z is only pressed this long after the typing
BLIND_S = 60.0
PAUSE_S = 0.35  # how long it is quiet after a sentence before the next step is explained
JUST_NOW_S = 45.0  # how old a step may be that an interjection can still mean
INSTRUCTION = (
    "\n- Baut er etwas mit Ihnen zusammen («wir», «Stück für Stück»): `austausch` in "
    "Ihrer ersten Antwort, und gleich weiterbauen, ohne auf ein Ja zu warten."
)

SENTENCE_S = 14.0  # no step waits longer for the sentence before it
EXPLAINED = (
    "Bauen Sie etwas auf, will er mitkommen: vor jedem Schritt, in derselben Antwort, `austausch` "
    "mit satz (höchstens 14 Wörter: was jetzt kommt und vor allem warum), dann der Schritt. "
    "Der erste Satz mit dem ersten Schritt, mehrere Paare hintereinander in einer Antwort."
)

SCHEMA = {
    "name": "austausch",
    "description": "Mit dem Nutzer zusammen etwas aufbauen: an der Tafel, einen Text, eine Folie. "
    "zusammen: true, in derselben Antwort wie Ihr erster Schritt, wenn er "
    "gemeinsam mit Ihnen baut («wir», «zusammen», «Stück für "
    "Stück», «ich sag dann, was ich davon halte»): Dann gilt auch, was er ohne Ihren Namen "
    "hineinruft. false, wenn er wieder allein weitermacht. "
    "So bauen Sie dann: Jeder Schritt ist klein, ein eigener Aufruf und gleich zu sehen: an der "
    "Tafel `zeichne` mit einer Form (nicht `erklaere`), im Text ein Absatz je `type`, auf der "
    "Folie ein Feld. "
    "An einem Netz, einer Liste oder Tabelle weiterbauen: dieselbe form und derselbe name mit "
    "dazu: true und nur dem, was neu ist (die neuen knoten und kanten); alles andere bleibt und "
    "muss nicht nochmals geschrieben werden. "
    "Schreiben Sie drei bis fünf solche Aufrufe hintereinander in dieselbe Antwort: Jeder "
    "erscheint, während Sie den nächsten schreiben. Dann gleich die nächsten, bis das Ganze "
    "steht. Nie nach einem Teil fragen, ob es weitergehen soll: Er meldet sich, wenn ihm etwas "
    "nicht passt. Ein halber Satz am Anfang genügt. "
    "Ein Bild mit `bild_einfuegen` halten Sie einfach, höchstens ein Dutzend Formen: Solange Sie "
    "daran schreiben, sieht er nichts. "
    "zurueck: so viele Ihrer letzten sichtbaren Schritte nimmt das Programm zurück, egal was es "
    "war (Zeichnung, Text, Dateien, Fenster, sonst Strg+Z). Meist 1, wenn er sagt, das sei nichts "
    "gewesen oder davor sei es besser "
    "gewesen; in derselben Antwort machen Sie es anders und bauen weiter. Will er es nur anders "
    "(grösser, rot, kürzer), ändern Sie genau diesen Schritt, ohne ihn zurückzunehmen. "
    "erklaeren: true, wenn er mitkommen will («erklär dabei, was du machst», «nicht so schnell»), "
    "false, wenn nicht mehr. Dann rufen Sie vor jedem Schritt, in derselben Antwort, `austausch` "
    "mit satz auf: ein Satz mit "
    "höchstens 14 Wörtern, was jetzt kommt und vor allem warum. Das Programm spricht ihn, der "
    "Schritt erscheint dazu, und das Weitere wartet von selbst, bis er ausgesprochen ist.",
    "input_schema": {
        "type": "object",
        "properties": {
            "zusammen": {"type": "boolean"},
            "zurueck": {"type": "integer"},
            "erklaeren": {"type": "boolean"},
            "satz": {"type": "string"},
        },
        "required": [],
        "additionalProperties": False,
    },
}

# What can be added to piece by piece on the board. Only with the experiment is the field dazu in
# the schema of `zeichne` (tool_list.switch_building_together)
LIST_FIELDS = (
    "knoten",
    "kanten",
    "eintraege",
    "werte",
    "zeilen",
    "zellen",
    "zeiger",
    "kurven",
    "marken",
    "teile",
)


def merged(old: dict, new: dict) -> dict:
    """The shape as it is, and what is added.

    What has the same name or the same id is replaced, everything else is added at the end.
    """
    result = {
        **{key: value for key, value in old.items() if key != "hervor"},
        **{key: value for key, value in new.items() if key not in LIST_FIELDS},
    }

    def identity(item: object) -> str:
        return (
            str(item.get("id") or item.get("name") or "").lower() if isinstance(item, dict) else ""
        )

    for key in LIST_FIELDS:
        if key not in new:
            continue
        items = list(old.get(key) or [])
        for item in new[key] or []:
            position = next(
                (
                    i
                    for i, other in enumerate(items)
                    if identity(item) and identity(item) == identity(other)
                ),
                None,
            )
            items = (
                [*items, item]
                if position is None
                else [*items[:position], item, *items[position + 1 :]]
            )
        result[key] = items
    return result


# Said clearly about the last step: then the next one does not even begin. Only a shortcut:
# everything else reaches Claude with the next result anyway
STOP = re.compile(
    r"^(?:\w+\s+)?(?:nein|nee?|nö|falsch|halt|moment|warte|no|nope|wrong|wait)\b|"
    r"^(?:\w+\s+){0,3}(?:nicht\s+(?:so|das|die|den)|so\s+nicht|anders|zurück|weg|besser|"
    r"not\s+(?:like\s+)?that|undo|back|better)\b|"
    r"^(?:\w+\s+){0,5}(?:grösser|größer|kleiner|dicker|dünner|kürzer|länger|bigger|larger|smaller|"
    r"shorter|longer|(?:zu|too)\s+\w+)\b",
    re.I,
)
# And just as clearly that it should go: then the program undoes a drawing by itself at once. With
# the real Claude it otherwise took up to six seconds until anything of it could be seen
AWAY = re.compile(
    r"\b(?:davor|vorher|vorhin|before)\b.*\b(?:besser|schöner|gut|better|nicer)\b|\b(?:besser|"
    r"schöner|better|nicer)\b.*\b(?:davor|vorher|vorhin|before)\b|"
    r"\b(?:nimm|mach|tu|take|make)\s+(?:\w+\s+){0,3}(?:weg|zurück|rückgängig|back|away)$|"
    r"^(?:\w+\s+){0,2}(?:zurück|weg\s+damit|undo(?:\s+that)?)$",
    re.I,
)
_THE_LAST = re.compile(r"\b(?:das|es|den|die|that|this|it)\b", re.I)
_EVERYTHING = re.compile(
    r"\b(?:alles|all|everything|tafel|board|wisch\w*|wipe|clear|zeichnung(?:en)?)\b", re.I
)

WRITING_PROGRAMS = frozenset(
    {
        "winword.exe",
        "powerpnt.exe",
        "excel.exe",
        "onenote.exe",
        "wordpad.exe",
        "mspaint.exe",
        "notepad.exe",
        "notepad++.exe",
        "code.exe",
        "cursor.exe",
        "soffice.bin",
        "obsidian.exe",
        "figma.exe",
    }
)
# keys that change something in a document
_CHANGING_KEYS = frozenset(
    {
        "return",
        "enter",
        "backspace",
        "delete",
        "ctrl+v",
        "ctrl+x",
        "ctrl+b",
        "ctrl+i",
        "ctrl+u",
        "ctrl+m",
        "ctrl+d",
        "tab",
        "shift+return",
        "ctrl+return",
    }
)
# after a click there, only the cursor is somewhere else
_ONLY_CLICKED = frozenset(
    {"edit", "document", "pane", "group", "text", "custom", "window", "image", "tabitem", "tab", ""}
)
# nothing anyone would undo
_SILENT = frozenset(
    {
        "scroll",
        "mouse_move",
        "hold_key",
        "screenshot",
        "zoom",
        "austausch",
        "stand",
        "vorlesen",
        "zeige",
        "fuehre",
        "erklaere",
        "gespraech",
        "freigabe",
        "wait",
        "warte_bis",
    }
)
_CLICKS = frozenset(
    {"left_click", "double_click", "triple_click", "right_click", "middle_click", "klick_element"}
)


@dataclass(eq=False)
class Step:
    kind: str  # zeichnung, text, datei, fenster, tasten, fest (cannot be undone safely)
    what: str  # for Claude, short: «Router»
    undo: object  # () -> sentence for Claude; with "fest" the reason why not
    when: float
    task: int  # number of the task (deeds.claudes_task)
    needs_look: bool = False  # afterwards Claude needs an image to check whether it is right


def _quoted(text: str, at_most: int = 40) -> str:
    from ..common.deeds import one_line

    line = one_line(text, at_most + 1)
    return f"«{line[:at_most]}{'…' if len(line) > at_most else ''}»"


class Steps:
    """tools: toolbox.Toolbox.

    Steps are reported in toolbox.run_tool, so also what fixed commands do by way of the tools.
    Other parts report with remember().
    """

    def __init__(self, tools: Any, clock: Callable[[], float] = time.monotonic) -> None:
        self.tools, self.clock = tools, clock
        self.taken: collections.deque[Step] = collections.deque(maxlen=REMEMBERED)
        self._is_undoing = False  # is undoing something right now: that is no step itself
        # name -> the shape as Claude wrote it: this is what it adds to with dazu: true
        self._as_written: dict[str, dict] = {}
        self._just_now: list[dict] = []
        self._new_number: dict[str, str] = {}
        # what the program took away by itself after an interjection: if Claude undid it as well,
        # one step too many would go
        self.undone_already = ""
        # undoing also comes from the thread that hands out the user's sentence, while Claude is
        # already sending the next step
        self._lock = threading.RLock()

    # -- reported ---------------------------------------------------------------------------------
    def remember(self, kind: str, what: str, undo: Any, needs_look: bool = False) -> None:
        """For everyone who does something visible and knows how to undo it.

        undo: () -> sentence for Claude, or a text why it cannot be done (kind "fest").
        """
        with self._lock:
            if not self._is_undoing:
                self.undone_already = ""
                self.taken.append(
                    Step(kind, what, undo, self.clock(), self.tools.deeds.claudes_task, needs_look)
                )

    def drawn(self) -> list[tuple[float, float, dict]]:
        """What is drawn right now, as a copy of its own: a shape changes in place."""
        with self.tools.exclusive_board():
            return [
                (since, duration, dict(shape))
                for since, duration, shape in self.tools.drawings
                if "marke" not in shape and shape.get("nr")
            ]

    def before(self, name: str, drawn_ahead: Any = None) -> Any:
        """Before an action: what has to be known to undo it.

        Costs nothing that would not be done anyway.
        """
        if name in _SILENT:
            return None
        try:
            with self._lock:
                return None if self._is_undoing else self._before(name, drawn_ahead)
        except Exception as error:  # only the list of steps: the action itself goes first
            self.tools.log.write("fehler_schritte", grund=repr(error)[:200])
            return None

    def _before(self, name: str, drawn_ahead: Any) -> Any:
        if name in ("zeichne", "wische"):
            # Claude is still writing, and a part of it is up already (live_drawing.py)
            before = getattr(drawn_ahead, "before", None)
            return before if before is not None else self.drawn()
        if name in ("fenster", "ordne", "oeffne", "webseite"):
            hands = self.tools.hands
            return [window for window in hands.all_windows() if hasattr(window, "hwnd")], getattr(
                hands, "front_handle", lambda: None
            )()
        return None

    def whole_shapes(self, shapes: list[dict]) -> list[dict]:
        """Before drawing: "only what is new" (dazu: true) becomes the whole shape.

        If there is nothing left with this name, it is a new one.
        """
        standing = {
            str(shape.get("name") or "").lower() for _, _, shape in self.tools._without_faded()
        }
        result = []
        for shape in shapes:
            ready, name = (
                {key: value for key, value in shape.items() if key != "dazu"},
                str(shape.get("name") or "").lower(),
            )
            old = self._as_written.get(name)
            if (
                shape.get("dazu") is True
                and name in standing
                and old is not None
                and old["form"] == ready["form"] != "modell"
            ):
                ready = merged(old, ready)
            result.append(ready)
        self._just_now = result
        return result

    def after(self, name: str, tool_input: dict, before: Any, content: object = None) -> None:
        if name in _SILENT:
            return
        with self._lock:
            if not self._is_undoing:
                self._remember_step(name, tool_input or {}, before)

    def _remember_step(self, name: str, tool_input: dict, before: Any) -> None:
        remember = self._AFTER.get(name)
        needs_before = remember in (Steps._drew, Steps._arranged_windows, Steps._opened)
        try:
            if remember is not None and not (before is None and needs_before):
                remember(self, name, tool_input, before)
        except Exception as error:
            self.tools.log.write("fehler_schritte", grund=repr(error)[:200])

    def _drew(self, name: str, tool_input: dict, before: Any) -> None:
        now, as_written = {shape["nr"]: shape for _, _, shape in self.drawn()}, self._as_written
        if name == "zeichne":
            self._as_written, self._just_now = (
                {
                    **as_written,
                    **{
                        str(shape["name"]).lower(): shape
                        for shape in self._just_now
                        if shape.get("name")
                    },
                },
                [],
            )
        old = {
            shape["nr"]: shape
            for since, duration, shape in before
            if time.monotonic() - since < duration
        }
        new, gone = (
            [number for number in now if number not in old],
            [number for number in old if number not in now],
        )
        changed = [
            number
            for number in now
            if number in old
            and now[number]["form"] != "tafel"
            and _content(now[number]) != _content(old[number])
        ]
        if not (new or gone or changed):
            return
        names = [
            _quoted(str(shape.get("name") or shape.get("text") or shape["form"]), 24)
            for shape in (
                [
                    now[number]
                    for number in new
                    if now[number]["form"] != "tafel" or now[number].get("text")
                ]
                or [now[number] for number in changed]
                or [old[number] for number in gone]
            )
        ]
        names = [
            f"{', '.join(parts)} in {_quoted(str(shape.get('name')), 24)}"
            for shape in tool_input.get("formen") or ()
            if shape.get("dazu") and (parts := _added_parts(shape))
        ] or names
        what = ", ".join(dict.fromkeys(names)) or "die Tafel"
        self.remember(
            "zeichnung",
            f"weggewischt: {what}" if gone and not new else what,
            lambda: self._undo_drawing(
                set(new), {number for number in (*gone, *changed)}, before, as_written
            ),
        )

    def _current_number(self, number: str) -> str:
        """The number this drawing has now: what came back got a new one (_put_back)."""
        while number in self._new_number:
            number = self._new_number[number]
        return number

    def _undo_drawing(self, new: set, again: set, before: Any, as_written: dict) -> str:
        tools, self._as_written = self.tools, as_written
        with tools.exclusive_board():
            standing = {shape["nr"]: shape for _, _, shape in tools.drawings if shape.get("nr")}
            gone, returning = (
                [
                    standing[number]
                    for number in map(self._current_number, new)
                    if number in standing
                ],
                [
                    (since, duration, shape)
                    for since, duration, shape in before
                    if shape["nr"] in again
                ],
            )
            # to its place, where the new one is now: so it changes softly, and the board below
            # stays calm
            for since, duration, shape in returning:
                replaced = standing.get(self._current_number(shape["nr"])) or next(
                    (
                        other
                        for other in gone
                        if other["form"] != "tafel"
                        and shape["form"] != "tafel"
                        and self._is_same(other, shape)
                    ),
                    None,
                )
                gone = [other for other in gone if other is not replaced]
                self._put_back(shape, max(duration - (time.monotonic() - since), 60.0), replaced)
            if gone:
                tools._take_away(gone)
            return "" if gone or returning else "stand schon nicht mehr da"

    @staticmethod
    def _is_same(one: dict, other: dict) -> bool:
        return (
            bool(one.get("name"))
            and str(one["name"]).lower() == str(other.get("name") or "").lower()
            or one["form"] == other["form"]
            and bool(one.get("text"))
            and one["text"] == other.get("text")
        )

    def _put_back(self, old: dict, duration_s: float, replaced: dict | None) -> None:
        """A shape as it was, finished at once.

        Under a new number: what the stage has once taken away it never draws again under the old
        one.
        """
        tools, number = self.tools, f"f{next(self.tools._numbers)}"
        shape = {
            key: value
            for key, value in old.items()
            if key not in ("bleibt", "lektion", "schirm", "ersetzt")
        } | {"nr": number}
        with tools._corner_screen(tools._mapping_of(old.get("schirm")) or tools._thread_place):
            message = {
                **tools._for_stage([shape])[0],
                "nr": number,
                **({"ersetzt": replaced["nr"]} if replaced else {}),
            }
            tools.stage.send(
                {
                    "art": "zeichne",
                    "formen": [message],
                    "dauer_ms": int(duration_s * 1000),
                    "bleibt": old.get("bleibt") is True,
                    "sofort": True,
                    **({"lektion": True} if old.get("lektion") else {}),
                }
            )
        entry = (time.monotonic(), duration_s, {**old, "nr": number})
        i = next(
            (
                i
                for i, drawing in enumerate(tools.drawings)
                if replaced is not None and drawing[2].get("nr") == replaced["nr"]
            ),
            None,
        )
        tools.drawings = (
            [*tools.drawings, entry]
            if i is None
            else [*tools.drawings[:i], entry, *tools.drawings[i + 1 :]]
        )
        self._new_number[old["nr"]] = number

    def _place(self) -> tuple:
        hands = self.tools.hands
        front = hands.front_target()
        return front.process.lower(), getattr(hands, "front_handle", lambda: None)(), front.title

    def _typed_text(self, texts: list[str], times: int) -> None:
        place = self._place()
        self.remember(
            "text",
            "Text " + _quoted(texts[-1]) if texts else "Text",
            lambda: self._press_undo(place, times, texts),
            needs_look=True,
        )

    def _typed(self, name: str, tool_input: dict, before: Any) -> None:
        if (text := str(tool_input.get("text") or "")).strip():
            self._typed_text([text], max(self.tools.pieces, 1))

    def _pressed(self, name: str, tool_input: dict, before: Any) -> None:
        key, place = str(tool_input.get("text") or "").lower().replace(" ", ""), self._place()
        if key == "ctrl+z":
            self._forget("text", "tasten")
        elif place[0] in WRITING_PROGRAMS and key in _CHANGING_KEYS:
            times = int(min(max(tool_input.get("repeat") or 1, 1), 20))
            if (
                key in ("return", "enter", "tab", "shift+return")
                and self.taken
                and self.taken[-1].kind == "text"
                and self.clock() - self.taken[-1].when < 1.5
            ):
                return  # the line break after the text belongs to it
            self.remember(
                "tasten",
                f"Taste {key}",
                lambda: self._press_undo(place, times, []),
                needs_look=True,
            )
        # in a chat it is out with that: Ctrl+Z in the empty field would be no way back
        elif key in ("return", "enter", "ctrl+return", "ctrl+enter"):
            self.remember(
                "fest",
                "Enter",
                "Was damit abgeschickt oder ausgelöst wurde, lässt sich nicht zurückholen. Sagen "
                "Sie es ihm.",
            )

    def _pasted_image(self, name: str, tool_input: dict, before: Any) -> None:
        if name == "ausschnitt" and tool_input.get("wohin") != "einfuegen":
            return
        place = self._place()
        self.remember(
            "tasten", "eingefügtes Bild", lambda: self._press_undo(place, 1, []), needs_look=True
        )

    def _dragged(self, name: str, tool_input: dict, before: Any) -> None:
        if (place := self._place())[0] in WRITING_PROGRAMS:
            self.remember(
                "tasten",
                "mit der Maus gezogen",
                lambda: self._press_undo(place, 1, []),
                needs_look=True,
            )

    def _clicked(self, name: str, tool_input: dict, before: Any) -> None:
        control_kind, thing = (
            getattr(self.tools.deeds._target, "da", ("", "", -1))[0],
            str(tool_input.get("name") or ""),
        )
        if control_kind not in _ONLY_CLICKED:
            self.remember(
                "fest",
                f"Klick auf {_quoted(thing)}" if thing else "ein Klick",
                "Ob ein Klick etwas geändert hat, weiss das Programm nicht. Sehen Sie nach: Hat "
                "er es, dann dort selbst zurückstellen (key ctrl+z, der Schalter nochmals), sonst "
                "nochmals `austausch` mit zurueck.",
            )

    def _did_sequence(self, name: str, tool_input: dict, before: Any) -> None:
        texts = [
            str(action.get("was") or "")
            for action in tool_input.get("schritte") or ()
            if isinstance(action, dict) and action.get("tu") == "tippe"
        ]
        if texts:
            return self._typed_text(texts, len(texts))
        if self._place()[0] not in WRITING_PROGRAMS:
            self.remember(
                "fest",
                "mehrere Handgriffe",
                "Diese Handgriffe lassen sich nicht sicher zurücknehmen. Sehen Sie nach, und "
                "stellen Sie es dort selbst wieder um.",
            )

    def _changed_text(self, name: str, tool_input: dict, before: Any) -> None:
        if tool_input.get("zurueck"):
            self._forget("aenderung")
        else:
            self.remember(
                "aenderung",
                "Änderung im Text",
                lambda: self.tools.text_changes.undo(),
                needs_look=True,
            )

    def _sorted_files(self, name: str, tool_input: dict, before: Any) -> None:
        if tool_input.get("zurueck"):
            self._forget("datei")
        elif tool_input.get("ordnen") or tool_input.get("umbenennen") or tool_input.get("weg"):
            # a tidying in several calls can also only be undone as a whole (files.py)
            self._forget(
                "datei",
                only=lambda step: step.when > self.clock() - JUST_NOW_S and step is self.taken[-1],
            )
            self.remember(
                "datei",
                "Dateien geordnet"
                if not tool_input.get("weg")
                else "Dateien in den Papierkorb gelegt",
                lambda: str(self.tools._w_dateien(zurueck=True)[0]),
                needs_look=False,
            )

    def _changed_note(self, name: str, tool_input: dict, before: Any) -> None:
        self.remember(
            "fest",
            "Merkzettel",
            "Den Merkzettel stellen Sie mit `merkzettel` selbst wieder her, wie er war.",
        )

    def _changed_setting(self, name: str, tool_input: dict, before: Any) -> None:
        if tool_input.get("was") not in ("", None):
            self.remember(
                "fest",
                "eine Einstellung",
                "Eine Einstellung stellen Sie mit `einstellung` selbst wieder um.",
            )

    def _arranged_windows(self, name: str, tool_input: dict, before: Any) -> None:
        old_windows, front = before
        afterwards = {
            window.hwnd: (_box_of(window), window.minimized)
            for window in self.tools.hands.all_windows()
            if hasattr(window, "hwnd")
        }
        moved = [
            window
            for window in old_windows
            if afterwards.get(window.hwnd, (_box_of(window), window.minimized))
            != (_box_of(window), window.minimized)
        ]
        self.remember(
            "fenster",
            f"Fenster {_quoted(str(tool_input.get('titel') or ''))}"
            if name == "fenster"
            else "Fenster angeordnet",
            lambda: self._undo_windows(moved, front, afterwards),
        )

    def _opened(self, name: str, tool_input: dict, before: Any) -> None:
        old_windows, front = before
        hands = self.tools.hands
        new_front, title, now = (
            getattr(hands, "front_handle", lambda: None)(),
            hands.front_target().title,
            {window.hwnd: window for window in hands.all_windows() if hasattr(window, "hwnd")},
        )
        names, browser = (
            self.tools._names_of(str(tool_input.get("name") or "")),
            self.tools.rules.browser,
        )
        opened = [
            handle
            for handle, window in now.items()
            if handle not in {old_window.hwnd for old_window in old_windows}
            and (
                handle == new_front
                or (
                    window.process.lower() in browser
                    if name == "webseite"
                    else self.tools._fits(window, names)
                )
            )
        ]
        self.remember(
            "fenster",
            _quoted(str(tool_input.get("name") or tool_input.get("url") or "")),
            lambda: self._undo_opened(
                old_windows, front, opened, new_front, title, name == "webseite"
            ),
        )

    def _forget(self, *kinds: str, only: Callable[[Step], bool] | None = None) -> None:
        """Claude has undone the last one of this kind in its own way."""
        if (
            step := next(
                (
                    step
                    for step in reversed(self.taken)
                    if step.kind in kinds and (only is None or only(step))
                ),
                None,
            )
        ) is not None:
            self.taken.remove(step)

    def can_undo_directly(self, sentence: str) -> bool:
        """ "Mach das rückgängig" without Claude: only if the last step was just now and can be
        undone safely. Everything else ("Das davor war besser") is understood by Claude.
        """
        from ..content.files import _BARE_UNDO
        from ..language.understanding import norm

        step = self.taken[-1] if self.taken else None
        return (
            step is not None
            and callable(step.undo)
            and step.kind != "datei"
            and self.clock() - step.when < JUST_NOW_S
            and bool(_BARE_UNDO.match(norm(sentence)))
        )

    # what is remembered after which tool
    _AFTER: ClassVar[dict[str, Callable[..., None]]] = {
        "zeichne": _drew,
        "wische": _drew,
        "fenster": _arranged_windows,
        "ordne": _arranged_windows,
        "oeffne": _opened,
        "webseite": _opened,
        "ausschnitt": _pasted_image,
        "bild_einfuegen": _pasted_image,
        "type": _typed,
        "key": _pressed,
        "left_click_drag": _dragged,
        "folge": _did_sequence,
        "text_aendern": _changed_text,
        "dateien": _sorted_files,
        "merkzettel": _changed_note,
        "einstellung": _changed_setting,
        **dict.fromkeys(_CLICKS, _clicked),
    }

    # -- back -------------------------------------------------------------------------------------
    def undo(self, times: int = 1) -> tuple[str, bool]:
        """Undoes the last steps, the newest first.

        (text for Claude, does it need a new image?). It ends at the first one that cannot be
        undone.
        """
        with self._lock:
            if undone := self.undone_already:
                self.undone_already = ""
                return (
                    f"OK, das hat das Programm schon getan, weg ist: "
                    f"{undone}.{self._previous_text()} Machen Sie es gleich anders und bauen Sie "
                    f"weiter.",
                    False,
                )
            return self._undo(times)

    def undo_seen(self, when: float) -> str:
        """The step the user saw when they began to talk, and what has been added since: gone if
        they are all drawings. The first one of the task stays as long as there are several:
        nobody says "Das davor war besser" to get an empty board. Returns what is gone; "" means
        Claude does it.
        """
        with self._lock:
            here = [step for step in self.taken if step.task == self.tools.deeds.claudes_task]
            count = min(1 + sum(step.when > when - SEES_S for step in here), max(len(here) - 1, 1))
            seen = here[-count:]
            if not seen or count > 4 or any(step.kind != "zeichnung" for step in seen):
                return ""
            self._undo(count)
            self.undone_already = ", ".join(step.what for step in reversed(seen))
            return self.undone_already

    def _undo(self, times: int) -> tuple[str, bool]:
        from ..tools.errors import WrongInput

        undone: list[str] = []
        needs_look = False
        for _ in range(min(max(int(times), 1), REMEMBERED)):
            if not self.taken:
                break
            step = self.taken[-1]
            so_far = f"Zurückgenommen: {', '.join(undone)}. " if undone else ""
            if not callable(step.undo):
                self.taken.pop()  # next time it is the turn of what was before
                raise WrongInput(
                    f"{so_far}Das Letzte war: {step.what}. {step.undo} Zurückgenommen ist "
                    f"{'davon ' if undone else ''}nichts." + self._previous_text()
                )
            self._is_undoing = True
            try:
                how = step.undo()
            except WrongInput as error:
                raise WrongInput(
                    f"{so_far}{step.what} liess sich nicht zurücknehmen: {error}"
                ) from None
            finally:
                self._is_undoing = False
            self.taken.pop()
            undone.append(step.what + (f" ({how})" if how and step.kind == "zeichnung" else ""))
            needs_look = needs_look or step.needs_look
        self.tools.log.write("schritt_zurueck", schritte=len(undone))
        if not undone:
            raise WrongInput("Es gibt keinen Schritt, den Sie zurücknehmen könnten.")
        return (
            f"OK, zurückgenommen: {', '.join(undone)}.{self._previous_text()} Machen Sie es "
            f"gleich anders und bauen Sie weiter.",
            needs_look,
        )

    def _previous_text(self) -> str:
        return f" Davor kam: {self.taken[-1].what}." if self.taken else ""

    def _press_undo(self, place: tuple, times: int, texts: list[str]) -> str:
        """Ctrl+Z in the same window.

        If Windows hands out the text, it is pressed until what was typed is gone, and it is checked
        whether really only that is gone: if the user went on writing meanwhile, Ctrl+Z would take
        theirs first. Otherwise as many times as pieces were inserted, and Claude checks in the
        image.
        """
        from ..desktop.text_changes import EXTRA_UNDOS, unified
        from ..tools.errors import WrongInput

        tools, now = self.tools, self._place()
        if (now[0], now[1]) != (place[0], place[1]):
            raise WrongInput(
                f"Es war in einem anderen Fenster ({_quoted(place[2], 60)}). Holen Sie es mit "
                f"`fenster` nach vorn, dann nochmals."
            )

        def smooth(text: str) -> str:
            return " ".join(unified(text).split())

        def read() -> str | None:
            can_read = texts and place[0] in WRITING_PROGRAMS
            return tools.text_changes._read_window() if can_read else None

        typed, before = [text for text in map(smooth, texts) if text], read()
        expected: str | None = smooth(before) if before is not None else None
        for text in reversed(typed):
            if expected is None:
                break
            i = expected.rfind(text)
            expected = expected[:i] + expected[i + len(text) :] if i >= 0 else None
        if expected is None and self.taken and self.clock() - self.taken[-1].when > BLIND_S:
            raise WrongInput(
                "Das ist länger her, und ob seither jemand weitergeschrieben hat, sagt Windows "
                "hier nicht: Strg+Z nähme vielleicht das. Sehen Sie nach, und löschen Sie genau "
                "diese Stelle."
            )
        for _ in range(times + (EXTRA_UNDOS if expected is not None else 0)):
            tools.raise_if_interrupted()
            tools._toolset("key", {"text": "ctrl+z"})  # through the gatekeeper like every key
            tools.sleep(0.05)
            if expected is not None and smooth(read() or "") == smooth(expected):
                break
        else:
            if expected is not None:
                tools._toolset("key", {"text": "ctrl+y", "repeat": times + EXTRA_UNDOS})
                tools.document.forget()
                raise WrongInput(
                    "Seither wurde dort weitergeschrieben, Strg+Z nähme zuerst das. Es steht "
                    "alles noch da: Löschen Sie genau diese Stelle mit `text_aendern`."
                )
        tools.document.forget()
        return ""

    def _undo_windows(self, old_windows: list, front: Any, afterwards: dict | None = None) -> str:
        """Every window Morph has moved goes back to its place, and what was in front goes to the
        front. afterwards: where Morph had put them. If one is somewhere else meanwhile, the user
        has dragged it there, and there it stays.
        """
        tools, hands = self.tools, self.tools.hands
        now = {window.hwnd: window for window in hands.all_windows() if hasattr(window, "hwnd")}
        work_areas = [tuple(monitor["arbeit"]) for monitor in hands.monitors()]
        for window in old_windows:
            current = now.get(window.hwnd)
            if (
                current is None
                or why_blocked(current.process, current.title, tools.rules)
                or afterwards is not None
                and afterwards.get(window.hwnd) != (_box_of(current), current.minimized)
            ):
                continue
            tools._gate(
                "ordne",
                {"anordnung": "zurueck"},
                lambda current=current: Target(current.process, current.title),
                "Zurücklegen",
            )
            tools.raise_if_interrupted()
            if window.minimized:
                hands.place_window(current, "minimiert")
            elif _fills(_box_of(window), work_areas):
                hands.place_window(current, "maximiert")
            elif None not in _box_of(window):
                left, top, right, bottom = _box_of(window)
                hands.set_rect(current, (left, top, right - left, bottom - top))
            else:
                hands.place_window(current, "vorn")
        self._to_front(front, now)
        return ""

    def _undo_opened(
        self, old_windows: list, front: Any, opened: list, handle: Any, title: str, is_page: bool
    ) -> str:
        """Nothing is closed for good: a new window goes to the taskbar, the tab Morph itself has
        just opened is closed, and what was there before comes to the front.
        """
        tools, hands = self.tools, self.tools.hands
        now = {window.hwnd: window for window in hands.all_windows() if hasattr(window, "hwnd")}
        before = {window.hwnd: window for window in old_windows}
        if (
            is_page
            and not opened
            and handle is not None
            and getattr(hands, "front_handle", lambda: None)() == handle
            and (target := hands.front_target()).title == title
            and check("key", {"text": "ctrl+w"}, target, tools.rules).kind == ALLOWED
        ):
            tools._toolset("key", {"text": "ctrl+w"})
        for opened_handle in (
            opened if opened else [handle] if handle in before and before[handle].minimized else []
        ):
            if (window := now.get(opened_handle)) is not None and not why_blocked(
                window.process, window.title, tools.rules
            ):
                hands.place_window(window, "minimiert")
        self._to_front(front, now)
        return ""

    def _to_front(self, handle: Any, now: dict) -> None:
        window = now.get(handle)
        if window is not None and not why_blocked(window.process, window.title, self.tools.rules):
            self.tools.hands.bring_back(handle)

    # -- read -------------------------------------------------------------------------------------
    def latest(self) -> Step | None:
        """The last step of the running task, if it is still fresh: this is what someone who talks
        into it means.
        """
        step = self.taken[-1] if self.taken else None
        return (
            step
            if step is not None
            and step.task == self.tools.deeds.claudes_task
            and self.clock() - step.when < JUST_NOW_S
            else None
        )

    def is_building(self) -> bool:
        """Is something being made right now: a drawing, a text, a slide?

        Then "Nein, ..." only changes the last thing instead of stopping everything.
        """
        return (step := self.latest()) is not None and step.kind in (
            "zeichnung",
            "text",
            "aenderung",
            "tasten",
        )

    def since(self, when: float | None) -> str:
        """What could be seen when the sentence began, and what has been added since: with quick
        steps two more are up already by the time a sentence has been recognised.
        """
        now, steps = (
            self.clock(),
            [step for step in self.taken if step.task == self.tools.deeds.claudes_task],
        )
        if not steps:
            return ""
        before = [step for step in steps if step.when <= (now if when is None else when) - SEES_S]
        after = [step for step in steps if step not in before]
        parts = [
            f"Als er zu reden begann, war Ihr letzter Schritt: {before[-1].what}."
            if before
            else "Als er zu reden begann, war von diesem Auftrag noch nichts zu sehen."
        ]
        if after:
            parts.append(f"Seither kam dazu: {', '.join(step.what for step in after)}.")
        return " ".join(parts)


def _added_parts(shape: dict) -> list[str]:
    """What is the name of what is added here? «DNS» says more than the name of the whole net."""
    added = [
        str(item.get("text") or item.get("name") or item.get("id") or "")
        if isinstance(item, dict)
        else " ".join(map(str, item))
        if isinstance(item, list)
        else str(item)
        for key in LIST_FIELDS
        for item in shape.get(key) or ()
    ]
    return [_quoted(text, 24) for text in added if text.strip()][:2]


def _content(shape: dict) -> dict:
    """Without place and duration: if something moves aside because something new comes beside it,
    it is still the same.
    """
    return {
        key: value
        for key, value in shape.items()
        if key
        not in (
            "x",
            "y",
            "x2",
            "y2",
            "mass",
            "gross",
            "groesse",
            "bleibt",
            "schirm",
            "lektion",
            "ersetzt",
            "steht",
        )
    }


def _box_of(window: Any) -> tuple:
    return tuple(getattr(window, side, None) for side in ("left", "top", "right", "bottom"))


def _fills(box: tuple, areas: list[tuple]) -> bool:
    return None not in box and any(
        max(abs(one - other) for one, other in zip(box, area, strict=False)) <= 8 for area in areas
    )


@dataclass(frozen=True)
class Interjection:
    sentence: str
    when: float  # when the user began to talk
    is_clear: bool  # clearly about the last step: the next one does not even begin
    has_name: bool = False  # said with the name or the key
    with_key: bool = False  # and it counts like one with the key (Morph.like_key)
    undone: str = ""  # what the program has undone already because of it


def _blank(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text).split())


class BuildingTogether:
    """Are they building together right now, and what did the user call out?

    morph (the main program) comes with connect(); without it there is only the list of steps.
    """

    def __init__(self, tools: Any, clock: Callable[[], float] = time.monotonic) -> None:
        self.tools, self.clock = tools, clock
        self.morph: Any = None  # the main program, see connect
        self.steps = Steps(tools, clock)
        self.said = False  # did the user say that they do it together?
        self.explaining: bool | None = None  # do they want a sentence for every step? None: as set
        self.open: list[Interjection] = []  # Claude does not know it yet
        # did the running task only come because Morph was still listening after the last one?
        self.without_name = False
        self._afterwards, self._ended_at, self._again_from, self._read_at = False, -1e9, -1e9, -1e9

    def connect(self, morph: Any) -> None:
        self.morph = morph

    # -- is it on? --------------------------------------------------------------------------------
    def is_on(self) -> bool:
        """Does what the user calls out without the name count right now too?"""
        return self.said or self.morph is not None and self.morph.always_listens()

    def _is_working(self) -> bool:
        """Only in an ordinary task: never while a chat is talking, while a routine is being
        learned, discussed or carried out with one yes for everything, and not with the local
        model. An explanation and a conversation have their own way of letting the user finish.
        """
        morph, tools = self.morph, self.tools
        return (
            morph is not None
            and morph.is_busy()
            and not morph.stop.is_set()
            and morph.way != "lokal"
            and not (
                tools.task.plan is not None
                or tools.task.teaches_routine
                or tools.task.permission is not None
                or tools.explaining
                or tools.conversation.is_running
                or getattr(morph.chat, "task_from_chat", False)
                or morph.chat.needs_cards()
            )
        )

    def switch(self, together: bool) -> None:
        if together and not self.is_on() and self.morph is not None:
            # so it can be seen that Morph now also listens without the name
            self.morph.stage.send({"art": "sage", "text": T("austausch.an")})
        self.said = together
        self._listen()
        self.open = [
            interjection for interjection in self.open if together or interjection.has_name
        ]

    def new_task(self) -> None:
        """It stays together as long as the user goes on soon."""
        morph = self.morph
        self.without_name = (
            self.afterwards
            and morph is not None
            and not (
                getattr(morph, "_with_wake_name", False) or getattr(morph, "_task_with_key", False)
            )
        )
        self.said, self._afterwards, self.open = self.goes_on(), False, []
        self.explaining = self.explaining if self.clock() - self._ended_at < STAYS_S else None
        self._listen()

    def _listen(self) -> None:
        """Whether something is talking on the PC is only known if Morph watches for it all the
        time. With "Karten: Nur bei Wichtigem" it does that anyway, otherwise only as long as
        they build together.
        """
        morph = self.morph
        if morph is None or not hasattr(morph, "set_up_voice_approval"):
            return
        try:
            if (
                getattr(getattr(morph.approval_card, "listener", None), "_stop_always", None)
                is not None
            ) is not (self.is_on() or morph.only_important()) and not getattr(
                morph.approval_card, "open", False
            ):
                morph.set_up_voice_approval()
        except Exception as error:  # never hold up a task: then no sentence without the name counts
            morph.log.write("fehler_schritte", grund=repr(error)[:200])

    def goes_on(self) -> bool:
        return self.said and self.clock() - self._ended_at < STAYS_S

    @property
    def afterwards(self) -> bool:
        """Is Morph only still listening because they have just built together?

        Then a sentence without the name has no rights (Morph.like_key).
        """
        return self._afterwards and self.clock() - self._ended_at < STAYS_S

    def task_ended(self, was_stopped: bool, keeps_listening: bool = False) -> str:
        """The task is over.

        Returns what the user last said clearly about the last step and Claude no longer heard: that
        is the next one.
        """
        self._ended_at, rest, self.open = (
            self.clock(),
            next(
                (
                    interjection.sentence
                    for interjection in reversed(self.open)
                    if interjection.is_clear
                ),
                "",
            ),
            [],
        )
        if was_stopped:
            self.stopped()
        # the sentence was not meant for Morph: otherwise it would go on listening after every
        # conversation in the room
        if self.without_name and self.steps.latest() is None:
            self.said = False
        self._afterwards = not (was_stopped or rest or keeps_listening) and self.said
        return "" if was_stopped else rest

    def stopped(self) -> None:
        """ "Stopp" also means: no longer listening."""
        self.said, self._afterwards, self.open, self.explaining, self._read_at = (
            False,
            False,
            [],
            None,
            -1e9,
        )

    def text(self) -> str:
        """For Claude with every task; empty if they are not building together and the user does not
        want sentences for it.
        """
        return " ".join(
            part
            for part in (self._together_text(), EXPLAINED if self.wants_sentences() else "")
            if part
        )

    def _together_text(self) -> str:
        if not self.is_on():
            return ""
        return (
            "Er hört Ihnen zu und redet vielleicht hinein, auch ohne Ihren Namen. Bauen Sie etwas "
            "auf, dann wie bei `austausch` beschrieben: kleine Schritte hintereinander in einer "
            "Antwort, ohne auf ein Ja zu warten."
            + (
                " Dieser Auftrag kam ohne Ihren Namen, vielleicht galt er jemand anderem: Passt "
                "er nicht zu dem, was Sie eben zusammen gebaut haben, antworten Sie nur mit OK."
                if self.without_name
                else ""
            )
        )

    # -- a sentence for every step ----------------------------------------------------------------
    def wants_sentences(self) -> bool:
        from ..common import configuration

        return (
            self.explaining
            if self.explaining is not None
            else configuration.experiment_on_request(
                getattr(self.morph, "config", None), "erklaeren"
            )
        )

    def say(self, sentence: str) -> None:
        """What comes now and why: the sentence before is spoken to its end first, or read to its
        end if the sound is off. After that it goes on at once, so the step appears while it is
        being heard. If the user talks into it, nothing more is said: then the next step does not
        begin anyway (holds_back).
        """
        tools, sentence = self.tools, " ".join(sentence.split())
        with tools._outside_time():
            tools._wait(lambda: self.is_waiting() or not self._still_sounds(), SENTENCE_S)
        if self.is_waiting():
            return
        from ..audio.language_choice import as_in_text
        from ..tools.lessons import READING_S

        tools.stage.send({"art": "sage", "text": sentence})
        # the user wants to hear it, even beside music (voice.py)
        with as_in_text(sentence), tools.speech.meant_as("antwort"):
            tools.voice.say(sentence)
        is_loud = (
            getattr(tools.voice, "speaking", None) is not None
            and getattr(tools.voice, "is_on", True)
            and not getattr(tools.voice, "muted", False)
        )
        self._read_at = self.clock() + (PAUSE_S if is_loud else max(1.4, len(sentence) * READING_S))

    def _still_sounds(self) -> bool:
        if (
            speaking := getattr(self.tools.voice, "speaking", None)
        ) is not None and speaking.is_set():
            self._read_at = max(self._read_at, self.clock() + PAUSE_S)
        return self.clock() < self._read_at

    # -- the user talks into it -------------------------------------------------------------------
    def hears(self, text: str, could_be_own: bool) -> bool:
        """From the main program, for a sentence without the name and without the key while Morph is
        working. True: it counts as an interjection. False: everything stays as it was.
        """
        morph = self.morph
        if morph is None or not self.is_on() or not self._is_working() or morph.approval_card.open:
            return False
        if self.does_not_count(text, could_be_own):
            return False
        self._take_note(Interjection(" ".join(text.split()), morph.began(), self._is_clear(text)))
        return True

    def hears_name(self, text: str, is_change: bool, with_key: bool) -> bool:
        """The same call with the name or the key ("Nein, grösser") while something is being built:
        it changes the last thing and goes on instead of beginning from the start. False: a
        sentence as usual.
        """
        if (
            not self._is_working()
            or not self.steps.is_building()
            or not (is_change or self._is_clear(text))
        ):
            return False
        latest = self.steps.latest()
        self.morph.log.write(
            "zwischenruf",
            gilt=True,
            name=True,
            laenge=len(text),
            art=latest.kind if latest is not None else "",
        )
        self._take_note(
            Interjection(" ".join(text.split()), self.morph.began(), True, True, with_key)
        )
        return True

    def means_the_last(
        self, command: Any, text: str, has_name: bool, could_be_own: bool, with_key: bool
    ) -> bool:
        """ "Mach das weg" and "Mach das grösser" are fixed commands for the whole board.

        While something is being built, the last step is meant: otherwise one sentence would take
        away everything they have built together. True: it has become an interjection.
        """
        if not (
            command.kind == "wischen"
            and _THE_LAST.search(text)
            or command.kind == "tafel"
            and command.parts[0] in ("das", "es")
            and command.parts[1:] in (("groesser",), ("kleiner",))
        ) or _EVERYTHING.search(text):
            return False
        return (
            self.hears_name(text, True, with_key)
            if has_name
            else self.is_on() and self.steps.latest() is not None and self.hears(text, could_be_own)
        )

    def _take_note(self, interjection: Interjection) -> None:
        if interjection.is_clear and AWAY.search(_blank(interjection.sentence)):
            try:
                interjection = replace(interjection, undone=self.steps.undo_seen(interjection.when))
            except Exception as error:  # then Claude undoes it
                self.morph.log.write("fehler_schritte", grund=repr(error)[:200])
        self.open = [*self.open, interjection][-3:]
        self.morph.tools.interrupted.clear()
        unanswered_calls.show(self.morph, T("blase.zuruf", satz=interjection.sentence[:80]))

    def _is_clear(self, text: str) -> bool:
        return bool(STOP.search(_blank(text))) and self.steps.latest() is not None

    def does_not_count(self, text: str, could_be_own: bool) -> bool:
        """A sentence without the name: did it certainly not come from the PC or from Morph itself,
        and does it sound like a call?
        """
        reason = self._why_not(text, could_be_own)
        self.morph.log.write(
            "zwischenruf",
            gilt=not reason,
            **({"grund": reason} if reason else {"laenge": len(text)}),
        )
        return bool(reason)

    def _why_not(self, text: str, could_be_own: bool) -> str:
        from ..language.understanding import is_hallucination

        morph, words = self.morph, text.split()
        if not words or len(words) > LONG_WORDS:
            return "zu lang"
        if is_hallucination(text):
            return "Erkennung erfunden"
        listener, begun_at = (
            getattr(morph.approval_card, "listener", None),
            getattr(morph.ear, "began_at", {}).get(getattr(morph, "_sentence_number", None)),
        )
        if begun_at is None or listener is None:
            return "unbekannt, wer spricht"
        if morph._could_be_its_own_voice(text, begun_at, could_be_own):
            return "eigene Stimme"
        # music too: "nein, nicht so" occurs in songs
        return "" if listener.in_the_room(begun_at)[0] == "still" else "am PC ist etwas zu hören"

    def is_waiting(self) -> bool:
        """Did the user say something clearly about the last step that Claude does not know yet?

        Then no further one begins (toolbox._round_blocks, sequence.py).
        """
        return any(interjection.is_clear for interjection in self.open)

    def holds_back(self, name: str) -> bool:
        """Before the next step: let the user finish, and does it now not begin any more?

        What Claude is drawing right now and can already be seen still comes as a whole.
        """
        self.let_finish()
        return (
            self.is_waiting()
            and name != "austausch"
            and not (self.tools.drawer is not None and self.tools.drawer.is_shown_already(name))
        )

    def take(self) -> list[Interjection]:
        waiting, self.open = self.open, []
        return waiting

    def lines(self, interjections: list[Interjection]) -> list[str]:
        """For Claude, with the next result of a tool (everyday.interjections).

        Said without the name: Claude decides whether it is meant for it.
        """
        change = (
            "ändern Sie genau diesen Schritt (`austausch` mit zurueck, oder dieselbe Stelle "
            "nochmals anders) und bauen gleich weiter, ohne neu anzufangen und ohne zu "
            "fragen."
        )
        return [
            f"Der Nutzer redet hinein: «{interjection.sentence}». Das Programm hat darauf schon "
            f"zurückgenommen: {interjection.undone}. Tun Sie das nicht nochmals; bauen Sie gleich "
            f"weiter, ohne es oder anders."
            if interjection.undone
            else f"Der Nutzer redet hinein: «{interjection.sentence}». "
            f"{self.steps.since(interjection.when)} "
            + (
                f"Meint er Ihre Arbeit, {change}"
                if interjection.has_name
                else f"Ihren Namen sagte er nicht. Passt es zu Ihrer Arbeit, {change} Passt es "
                f"nicht, war es nicht für Sie: Bauen Sie weiter wie geplant, ohne ein Wort "
                f"darüber. Etwas Neues beginnen, öffnen, senden oder löschen Sie deswegen "
                f"nie."
            )
            for interjection in interjections
        ]

    # -- letting the user finish ------------------------------------------------------------------
    def _is_talking(self) -> bool:
        """Is the user talking right now, and could it be about what is being built?

        Certainly if the name was said or the key is held; otherwise only if they are building
        together.
        """
        morph = self.morph
        ear, is_talking = getattr(morph, "ear", None), getattr(morph, "user_is_talking", None)
        if self.steps.is_building() and is_talking is not None and is_talking():
            return True
        return (
            self.is_on() and ear is not None and ear.talking() and not morph.voice.speaking.is_set()
        )

    def let_finish(self) -> None:
        """Before the next step: if someone is talking right now, Morph waits a moment until the
        sentence is there. If it was not meant for Morph, it does not wait again for a while: the
        building goes on, even if there is talking in the room.
        """
        if (
            self.morph is None
            or self.clock() < self._again_from
            or self.open
            or not self._is_working()
            or not self._is_talking()
        ):
            return
        with self.tools._outside_time():
            self.tools._wait(lambda: not self._is_talking(), LET_FINISH_S)
        if not self.open:
            self._again_from = self.clock() + AGAIN_S
