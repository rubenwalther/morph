"""Starting while the user is still talking: "Öffne Spotify und dann ..." starts after the first
finished part, not only after the whole sentence (experiment, [versuche] frueh).

read_ahead.py explains why half a sentence is no use otherwise: it is hardly earlier than the whole
one and often a different one. This is about something else: the first part of a longer sentence
that is complete by itself. It takes seconds until the sentence is over, and another two to four
until Claude does the first thing. By then the program is already open.

So that nothing wrong ever happens:
- Only what understanding.understand knows as a whole fixed command counts, and of that only what
  can be undone without harm: open a program or a saved page, bring up a window, scroll. Never text,
  clicks, closing, deleting. The gatekeeper has to allow it without asking, so a terminal never
  starts from here.
- Two partial transcripts of different length must give the same first part, and in the second one
  the sentence must go on behind it ("und", "dann", a comma). "Öffne Spotify, wenn ..." does not
  start.
- Only with Morph's name (also if it was called alone before) or the key, never from its own voice,
  never while it is working, asking or listening because of "Hör immer zu".
- If the finished sentence is different, or the user says "nein" or "doch nicht" behind it, Morph
  undoes it: the window goes to the taskbar, and what was in front is in front again. Nothing is
  closed. Claude learns what is done already, so that it does not do it again.

At first it never opened anything on a real PC, and the log did not say why. If the name came early
(Ear._recognise_name) there was no partial transcript until the first pause, and people who speak
fluently make none. And after every "Stopp" it stayed off until the next task, because d.stop stays
set for that long. So the chain now begins with the name itself, a stop only counts if it falls into
this sentence, and every sentence where it would have been worth it but nothing happened is in the
log with a reason ("frueh_nicht").
"""

from __future__ import annotations

import re
import threading
import time
from typing import Any

from ..common.texts import T, program_name
from ..safety.gatekeeper import ALLOWED, Target, check, why_blocked

# it transcribes again at most this many times: every piece costs the graphics card about a quarter
# of a second
MAX_REPEATS = 6
# if the first part is still running when the sentence is there, the task waits at most this long
# for it
TASK_WAITS_S = 1.0
# after "doch nicht" it watches this long for the window that is only just opening
WINDOW_COMES_S = 6.0
# How a sentence begins for which a second partial transcript is worth it. understanding.understand
# decides
_MAYBE = re.compile(
    r"^(?:kannst|könntest|can|could)\b|^(?:(?:bitte|du|mal|mir|please|jetzt|also)\s+)*(?:öffne?|"
    r"starte?|mach\w*|geh\w*|hole?|bring\w*|wechs\w*|spring|scroll\w*|blätter\w*|roll\w*|open|"
    r"launch|go|switch|get|show)\b",
    re.I,
)
# "Morph, okay, öffne ..."
_FILLER = re.compile(
    r"^\W*(?:(?:ja|jo|okay|ok|gut|so|alles\s+klar|super|yes|yeah|alright)\b\W*)+(?=\w)", re.I
)
# "die Spotify App" is Spotify
_APP = re.compile(r"\b(?:das\s+Programm|die\s+App|the\s+app)\s+(?=\S)|(?<=\w)[\s-]App\b", re.I)
_CONTINUES = re.compile(
    r"\s*[,;.]?\s+(?:und|dann|danach|anschliessend|and|then)\b\s*(?:(?:dann|danach|then)\b)?|"
    r"[,;.]\s+",
    re.I,
)
_CONDITION = re.compile(
    r"^\W*(?:wenn|falls|sobald|sofern|bevor|nachdem|erst|aber|oder|nicht|später|morgen|um|in|if|"
    r"when|once|unless|before|after|but|or|not|later|tomorrow|at)\b",
    re.I,
)
_NO = re.compile(
    r"^(?:\W|\b(?:und|dann|also|ach|äh|ähm|oh|and|then|well)\b)*(?:nein|nee?|nö|doch\s+nicht|"
    r"lieber\s+nicht|stopp?|halt|vergiss|quatsch|abbrechen|egal|no|nope|never\s+mind|cancel|"
    r"forget|wait)\b|"
    r"\b(?:nein|doch\s+nicht|lieber\s+nicht|vergiss\s+(?:es|das)|stopp?|abbrechen|never\s+mind|"
    r"forget\s+it|cancel)\W*$",
    re.I,
)


def first_part(text: str) -> tuple[str, str] | None:
    """("Öffne Spotify", "dann such mir Jazz"): the first part and what follows.

    None: the sentence does not go on (yet), or the part depends on a condition.
    """
    match = _CONTINUES.search(text)
    if (
        match is None
        or not text[: match.start()].strip()
        or _CONDITION.match(rest := text[match.end() :])
        or _NO.search(rest)
    ):
        return None
    return text[: match.start()].strip(), rest


class HeadStart:
    """d: the main program. partial() comes from the recognition thread and returns at once."""

    def __init__(self, morph: Any) -> None:
        self.d = morph
        self._number: Any = None  # the recording
        self._last: tuple | None = None  # its first part in the last transcript: (kind, parts)
        self._repeats = 0
        self._lock = threading.Lock()
        self.done: tuple | None = None  # (recording, (kind, parts), name, undo)
        self._thread: threading.Thread | None = None
        self._why = ""  # why it has not started anything in this recording (yet)
        self._stops = 0  # how often it had been stopped before
        self._text = ""
        # what of it applies to the sentence that is being carried out right now
        self._done_already = None

    # -- while the user is talking ----------------------------------------------------------------
    def partial(self, rest: str | None, with_key: bool, own: bool, number: Any) -> bool:
        """rest: what was heard so far without the name ("": only the name); None: Morph was not
        addressed. True: transcribe again at once, something is still missing.
        """
        if rest is None or own:
            return False
        if number != self._number:
            self._number, self._last, self._repeats, self._why, self._stops = (
                number,
                None,
                0,
                "",
                getattr(self.d, "_stops", 0),
            )
        if self.done is not None and self.done[0] == number:
            return False
        rest = _FILLER.sub("", rest).strip()
        # the first word may have been cut off in the middle
        if len(rest.split()) > 1 and not _MAYBE.match(rest):
            return False
        if why_not := self._why_not_now(number):
            self._why = why_not
            return False
        self._repeats += 1
        parts = first_part(rest)
        # still without "und": heard once, nothing more
        command = (
            self._harmless(parts[0] if parts else rest)
            if parts or _CONTINUES.search(rest) is None
            else None
        )
        is_same, self._last = (
            parts is not None and command is not None and command == self._last,
            command,
        )
        if not is_same or command is None:
            self._why = (
                "der Anfang ist nichts Harmloses"
                if parts and command is None
                else "erst einmal gehört"
            )
            return self._repeats <= MAX_REPEATS
        self._why = ""
        self._begin(command, number)
        return False

    def _was_stopped(self, number: Any) -> bool:
        """Was there a stop since this sentence began?

        An earlier one only stops what was running then (d.stop stays set until the next task).
        """
        morph = self.d
        return (
            number == self._number
            and getattr(morph, "_stops", 0) != self._stops
            or getattr(morph, "_stopped_at", -1e9) > morph.began(number)
        )

    def _why_not_now(self, number: Any) -> str:
        """Why Morph must not start anything by itself right now; "": it may."""
        morph = self.d
        for reason, applies in (
            ("er arbeitet gerade", morph.is_busy),
            ("angehalten", lambda: self._was_stopped(number)),
            ("Hör immer zu ist an", morph.always_listens),
            ("er schläft", lambda: morph.figure.asleep),
            (
                "eine Karte wartet",
                lambda: getattr(morph.approval_card, "open", False) or morph.chat.needs_cards(),
            ),
            ("ein Plan wartet", lambda: morph.plan is not None),
            ("er nimmt einen Ablauf auf", lambda: getattr(morph, "recording", None) is not None),
            ("etwas ist umkreist", morph.circles.has_any),
            ("er wartet auf eine Antwort", morph.everyday.expects_answer),
            ("beendet", lambda: getattr(morph, "_ended", False)),
        ):
            if applies():
                return reason
        return ""

    def _harmless(self, part: str) -> tuple | None:
        """(kind, parts) if this part alone is a fixed command that can be undone."""
        from ..language.understanding import understand

        morph = self.d
        part = _APP.sub("", _FILLER.sub("", part)).strip(" .!,…")
        command = understand(
            part,
            lambda name: (
                morph.apps.find(name) is not None or morph.hands.find_window(name) is not None
            ),
            morph.config["ohr"]["weckwoerter"],
        )
        return (
            (command.kind, command.parts)
            if command.kind == "oeffnen"
            or command.kind == "sofort"
            and command.parts[0] in ("zu", "rollen")
            else None
        )

    def _begin(self, command: tuple, number: Any) -> None:
        with self._lock:
            if self.done is not None and self.done[0] == number:
                return
            self.done = (number, command, "", None)
            self._thread = threading.Thread(target=self._run, args=(command, number), daemon=True)
            self._thread.start()

    def _run(self, command: tuple, number: Any) -> None:
        morph, (kind, arguments) = self.d, command
        start = time.monotonic()
        try:
            if self._was_stopped(number):
                name, undo, self._why = "", None, "angehalten"
            elif kind == "sofort" and arguments[0] == "rollen":
                name, undo = "", self._scroll(arguments)
            else:
                name = program_name(arguments[-1])
                undo = self._open(arguments[-1])
        except Exception as error:  # only a head start: the whole sentence is about to come
            morph.log.write("fehler_frueh", grund=repr(error)[:200])
            undo, self._why = None, "Fehler"
        with self._lock:
            if self.done is not None and self.done[0] == number:
                self.done = (number, command, name, undo) if undo is not None else None
        if undo is not None:
            morph.log.write(
                "frueh",
                art=kind,
                nach_s=round(start - getattr(morph.ear, "began_at", {}).get(number, start), 2),
                stuecke=self._repeats,
                dauer_s=round(time.monotonic() - start, 2),
            )

    def _open(self, name: str) -> Any:
        """Starts the program or brings up its window without waiting for it.

        Returns how to undo it; None: nothing done.
        """
        morph, tools, hands = self.d, self.d.tools, self.d.hands
        # new windows belong on the chosen screen: only the usual way can do that
        if tools.fixed_screen(hands.monitors()) is not None:
            self._why = "fester Arbeitsbildschirm"
            return None
        page, old_windows, front, names = (
            tools._page_to_open(name),
            hands.all_windows(),
            getattr(hands, "front_handle", lambda: None)(),
            tools._names_of(name),
        )
        open_window = (
            next(
                (
                    window
                    for window in old_windows
                    if tools._fits(window, names) and window.title.strip()
                ),
                None,
            )
            if not page
            else None
        )
        if open_window is not None and why_blocked(
            open_window.process, open_window.title, morph.config.rules
        ):
            self._why = "gesperrt"
            return None
        if (
            check(
                "oeffne",
                {
                    "name": name,
                    **({"url": page} if page else {}),
                    "ziel": tools._program_to_open(name),
                },
                Target(title=name),
                morph.config.rules,
            ).kind
            != ALLOWED
        ):
            self._why = "braucht eine Karte"
            return None
        if open_window is not None:
            if getattr(open_window, "hwnd", None) == front:
                self._why = "ist schon vorn"
                return None
            hands.place_window(open_window, "vorn")
        elif morph.apps.find(name) is None or not morph.apps.launch(name)[0]:
            self._why = "liess sich nicht öffnen"
            return None
        morph._only_show(
            T(
                "frueh.fenster" if open_window is not None else "frueh.oeffne",
                name=program_name(name),
            )
        )
        was_minimized, old_handles = (
            open_window is not None and getattr(open_window, "minimized", False),
            {getattr(window, "hwnd", None) for window in old_windows},
        )

        def undo() -> None:
            end = time.monotonic() + (WINDOW_COMES_S if open_window is None and not page else 0.0)
            while True:
                shown = (
                    [
                        window
                        for window in hands.all_windows()
                        if tools._fits(window, names)
                        and (getattr(window, "hwnd", None) not in old_handles or was_minimized)
                        and not getattr(window, "minimized", False)
                    ]
                    if not page
                    else []
                )
                for window in shown:
                    hands.place_window(window, "minimiert")
                if shown or time.monotonic() >= end or morph.is_busy():
                    break
                time.sleep(0.2)
            window = next(
                (
                    window
                    for window in hands.all_windows()
                    if getattr(window, "hwnd", None) == front
                ),
                None,
            )
            if window is not None and not morph.is_busy():
                hands.bring_back(front)

        return undo

    def _scroll(self, arguments: tuple) -> Any:
        from ..language import quick_actions
        from ..language.understanding import Command

        # from before: quick_actions.do does not touch anything as long as it is set
        if self.d.stop.is_set():
            self._why = "angehalten"
            return None
        if not quick_actions.do(self.d, Command("sofort", "", arguments)):
            return None
        opposite = ("rollen", "rauf" if arguments[1] == "runter" else "runter", *arguments[2:])
        return lambda: quick_actions.do(self.d, Command("sofort", "", opposite))

    # -- the sentence is there --------------------------------------------------------------------
    def sentence_done(self, text: str, number: Any) -> None:
        """From the main program, before everything else: does what it has started still hold?

        text: the whole sentence without the name; "" means there was none.
        """
        self._text, self._done_already = "", None
        if number is None:
            return
        if self.done is None or self.done[0] != number:
            self._log_why_not(text, number)
            return
        if self._thread is not None:
            self._thread.join(TASK_WAITS_S)
        with self._lock:
            done, self.done = self.done, None
        if done is None or done[3] is None:
            self._log_why_not(text, number)
            return
        text = _FILLER.sub("", text)
        match = _CONTINUES.search(text)
        still_holds = (
            bool(text)
            and self._harmless(text[: match.start()] if match else text) == done[1]
            and not (match and _NO.search(text[match.end() :]))
        )
        self.d.log.write("frueh_gilt", gilt=still_holds)
        if still_holds:
            self._done_already = done[1]
            is_scroll = done[1][1][0] == "rollen"
            what = "geblättert" if is_scroll else f"{done[2]} geöffnet oder nach vorn geholt"
            self._text = (
                f"Schon getan, noch während er sprach: {what}. Tun Sie das nicht nochmals, "
                "machen Sie mit dem Rest weiter."
            )
            return
        if done[2]:
            self.d._only_show(T("frueh.zurueck", name=done[2]))
        threading.Thread(target=self._undo, args=(done[3],), daemon=True).start()

    def _log_why_not(self, text: str, number: Any) -> None:
        """A line for the log if it would have been worth it for this sentence.

        Without a word of it.
        """
        parts = first_part(_FILLER.sub("", text)) if text else None
        if parts is None or not _MAYBE.match(parts[0]) or self._harmless(parts[0]) is None:
            return
        is_this_one = number == self._number
        reason = (
            self._why
            if is_this_one and self._why
            else self._why_not_now(number)
            or (
                "schreibt nicht mit"
                if getattr(self.d.ear, "transcribes_along", None) is False
                else "während er sprach kam kein Stück davon"
            )
        )
        self.d.log.write("frueh_nicht", grund=reason, stuecke=self._repeats if is_this_one else 0)

    def _undo(self, undo: Any) -> None:
        try:
            undo()
        except Exception as error:
            self.d.log.write("fehler_frueh", grund=repr(error)[:200])

    def already_did(self, name: str) -> bool:
        """Is this fixed command ("Öffne YouTube und Stimme aus") done already?

        Otherwise a page would open twice.
        """
        return (
            self._done_already is not None
            and self._done_already[0] == "oeffnen"
            and self._done_already[1] == (name,)
        )

    def text(self) -> str:
        """For Claude, with exactly this task (toolbox.knowledge_text)."""
        return self._text
