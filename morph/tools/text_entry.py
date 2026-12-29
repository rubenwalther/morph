"""Writing text into fields, by typing or through the clipboard."""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from ..content.pages import FieldTrace
from ..content.pages import elsewhere as other_page
from ..language.user_request import Piece
from ..safety import terminal_commands as terminal
from ..safety.approval_card import EDITORS
from ..safety.gatekeeper import (
    ALLOWED,
    ALT,
    ALWAYS_BLOCKED,
    ASK,
    BUTTON_ROLES,
    CHAT_APPS,
    CTRL,
    DOWN,
    ENTER,
    HARMLESS_KEYS,
    PASTE_KEYS,
    SHIFT,
    START_FIELD,
    SUPER,
    TAB,
    TAB_IN_TEXT,
    TERMINALS,
    UP,
    WRITING_APPS,
    Target,
    check,
    digits_typed,
    field_id,
    find_word,
    is_address_bar,
    is_file_name_field,
    key_steps,
    letters_typed,
    normalized,
    shift_enter_is_newline,
    why_blocked,
)
from .connections import PASTE_FROM
from .errors import WrongInput

if TYPE_CHECKING:
    from ..content.pages import PagePlace

# this many fields per program are remembered, after that only the pages they are on
TRACES_MAX = 30
# after Tab: wait at most this long until Windows reports the next field (browsers and busy windows
# are slow)
FOCUS_MAX_S = 1.0
# in text programs Tab is usually a character and the focus stays: only look briefly
FOCUS_TEXT_S = 0.15
# after Alt+Tab or Ctrl+Tab: wait at most this long for the other window before typing on
SWITCH_MAX_S = 0.6
SWITCH_REST_S = 0.1  # and then this long, because the switcher is in front for a moment
TEXT_PROGRAMS = EDITORS | WRITING_APPS


def paste_parts(
    text: str, from_length: int = PASTE_FROM, in_one_piece: bool = False
) -> list[tuple[str, str]]:
    """Split text into ("einfuegen", piece) and ("tippen", rest).

    Long pieces without line break and tab are pasted. Line break and tab stay typed keys (Enter,
    Tab), as in an editor. from_length <= 0: type everything. in_one_piece
    (gatekeeper.goes_in_one_piece): Enter could send here, so every line break comes through the
    clipboard, also in a short text. A tab before the first line break leads on to the next field,
    after it, it belongs to the text.
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if in_one_piece and TAB_IN_TEXT.search(text):
        return [("einfuegen", text)]
    if from_length <= 0 and not in_one_piece:
        return [("tippen", text)] if text else []
    parts: list[tuple[str, str]] = []
    for piece in re.split(r"(\t)" if in_one_piece else r"([\n\t])", text):
        if not piece:
            continue
        kind = (
            "einfuegen"
            if (in_one_piece and "\n" in piece)
            or (piece not in ("\n", "\t") and 0 < from_length <= len(piece))
            else "tippen"
        )
        if parts and kind == "tippen" and parts[-1][0] == "tippen":
            parts[-1] = ("tippen", parts[-1][1] + piece)
        else:
            parts.append((kind, piece))
    return parts


class TextEntry:
    """Writes text and keeps track of what stands in which field."""

    def _check_window_switch(self, steps: list) -> None:
        """Refuse Alt+Tab and the like while a blocked window is open.

        Alt+Tab, Alt+Esc and the task view (Win+Tab) do not say beforehand what comes to the front;
        the task view also shows small pictures of all windows. The tool `fenster` fetches one
        window on purpose.
        """
        if any(
            (ALT in step and (TAB in step or 27 in step)) or {SUPER, TAB} <= step for step in steps
        ) and any(
            not getattr(window, "minimized", False)
            and window.process.lower() not in ALWAYS_BLOCKED
            and why_blocked(window.process, window.title, self.rules)
            # TextInputHost is never in this list of Windows
            for window in self.hands.all_windows()
        ):
            raise WrongInput(
                "Es ist ein gesperrtes Fenster offen, das dabei nach vorn kommen könnte. Das "
                "gewünschte Fenster mit "
                "`fenster` (platz vorn) holen."
            )

    def _remember_text(self, target: Target, text: str, in_one_piece: bool = False) -> None:
        """Remember what is in the field altogether, as far as Morph typed it itself.

        This is for card numbers and addresses in pieces. in_one_piece: no line break was Enter, so
        all the lines are there.
        """
        field = field_id(target)
        old = self._typed_text[1] if self._typed_text and self._typed_text[0] == field else ""
        self._typed_text = (
            (field, (old + text)[-2000:])
            if in_one_piece or ("\n" not in text and "\r" not in text)
            else (field, re.split(r"[\r\n]", text)[-1])
        )
        self._last_field, self._arrow_field = (target if "\t" not in text else None), None
        if is_address_bar(target, self.rules) and (url := re.search(r"https?://\S+", text)):
            # the gatekeeper let it pass, or the user approved it: Enter does not ask again
            self._address_allowed = normalized(url[0])

    def _clipboard_for_card(self) -> str:
        """The text that Ctrl+V is about to paste into the terminal, for the card.

        "" for images and everything that looks like a key.
        """
        try:
            kind, content = self.hands.read_clipboard()
        except (OSError, AttributeError, TypeError, ValueError):
            return ""
        return (
            content[:2000]
            if kind == "text"
            and isinstance(content, str)
            and terminal.why_delicate(content) != "geheim"
            else ""
        )

    def _remember_written(self, target: Target, text: str, arrived: bool = True) -> None:
        """Remember for the card what was written into which field.

        Search fields and the address bar are nobody's business. arrived: did anything get there at
        all? A refused text still makes the page uncertain, but it is on no card.
        """
        if (
            not text.strip()
            or is_address_bar(target, self.rules)
            or find_word(target.element, self.rules.enter_harmlos)
        ):
            return
        process, field, place = (
            target.process.lower(),
            field_id(target),
            self.pages.place_of(target),
        )
        marked = next(
            (
                x
                for x in self._written
                if x.process == process
                and x.field == field
                and x.selected_all
                and not other_page(x.place, place)
            ),
            None,
        )
        if marked is not None and arrived:  # everything selected and overwritten
            self._written.remove(marked)
        last = self._written[-1] if self._written else None
        if (
            arrived
            and last is not None
            and last.arrived
            and last.process == process
            and last.field == field
            and not last.old
            and not last.foreign
            and not other_page(last.place, place)
        ):
            last.text += text
        else:
            self._written = [
                x
                for x in self._written
                if x.arrived
                or (x.process, x.field) != (process, field)
                or other_page(x.place, place)
            ]
            self._written.append(
                Piece(process, field, target.element, text, place=place, arrived=arrived)
            )

    def field_changed(self, target: Target, text: str, certain: bool) -> None:
        """The tool text_aendern replaced something in a chat, a mail or a page.

        This whole text is there now, and this is how the card shows it before sending. certain:
        Morph has read it again.
        """
        if (
            is_address_bar(target, self.rules)
            or self._is_chat_search_field(target)
            or find_word(target.element, self.rules.enter_harmlos)
        ):
            return
        process, field = target.process.lower(), field_id(target)
        place = self._remember_trace(target, text)
        self._written = [
            x
            for x in self._written
            if x.foreign or (x.process, x.field) != (process, field) or other_page(x.place, place)
        ]
        if text.strip():
            self._written.append(
                Piece(process, field, target.element, text, exact=certain, place=place)
            )
        self._typed_text, self._last_field, self._draft = (
            (field, text[-2000:]),
            target,
            (field, text) if certain else None,
        )
        self.typed_into.add(process)  # as after typing: a click into the unknown might send it

    def _remember_trace(self, target: Target, text: str, pasted: bool = False) -> PagePlace:
        """Remember how to tell later whether this field is empty (uia.drafts) or the page is
        another one (pages.py).

        If Windows does not say, it stays uncertain, but only for this page. pasted: an image is not
        in the text of the field, "empty" would mean nothing there.
        """
        try:
            trace = self.hands.field_trace(text) if hasattr(self.hands, "field_trace") else None
        except Exception:  # noqa: BLE001 - then it stays uncertain
            trace = None
        place = self.pages.remember(target, trace.page if trace is not None else ())
        trace = (
            FieldTrace((), place.page, target.title, (0, 0), False, place)
            if trace is None or pasted
            else replace(trace, place=place)
        )
        process = target.process.lower()
        traces = [
            x
            for x in self._traces.get(process, [])
            if x is None or not (x.field == trace.field and (trace.field or x.place is place))
        ] + [trace]
        # too many fields: of every page only remains that something might still be there
        if len(traces) > TRACES_MAX:
            traces = (
                [None]
                if None in traces
                else [
                    FieldTrace((), page.page, page.title, (0, 0), False, page)
                    for page in {x.place.page or id(x.place): x.place for x in traces}.values()
                ]
            )
        self._traces[process] = traces if len(traces) <= TRACES_MAX * 4 else [None]
        if not trace.readable and not pasted:
            self._check_draft_visible(target)
        return place

    def _check_draft_visible(self, target: Target) -> None:
        """See whether Windows shows the text in the window although it does not name the text field
        (WhatsApp).

        That is enough then. It runs alongside, so that nobody waits for it; if it is done too late,
        the card stays.
        """
        process, ask = target.process.lower(), getattr(self.hands, "has_draft", None)
        self._draft_visible_in.discard(process)
        if ask is None or process not in CHAT_APPS:
            return

        def read() -> None:
            try:
                if ask() is True and self.hands.front_target().process.lower() == process:
                    self._draft_visible_in.add(process)
            except Exception as error:  # noqa: BLE001 - it runs alongside, and then the card stays
                self.log.write("fehler", name="entwurf", grund=repr(error)[:200])

        self._draft_thread = threading.Thread(target=read, daemon=True, name="entwurf zu sehen")
        self._draft_thread.start()

    def _remember_keys(self, target: Target, text: str, data: dict) -> None:
        steps, times = key_steps(text) or [], int(min(max(data.get("repeat") or 1, 1), 50))
        # the cursor may be somewhere else afterwards; 27: Escape, 65: Ctrl+A
        if any(
            step & {ENTER, TAB, 27, ALT, SUPER} or CTRL in step and step != {CTRL, 65}
            for step in steps
        ):
            self._searching_in = ""
            self._maybe_searching = (
                target.process.lower() if any(CTRL in step for step in steps) else ""
            )
        field = field_id(target)
        place = self.pages.place_of(target)
        here = [
            x
            for x in self._written
            if x.process == target.process.lower()
            and x.field == field
            and not other_page(x.place, place)
        ]
        for step in steps:
            # everything selected and deleted
            if step in ({8}, {46}, {CTRL, 88}) and any(x.selected_all for x in here):
                self._written = [x for x in self._written if not any(x is y for y in here)]
            elif step == {8} and here:
                here[-1].text = here[-1].text[:-times]
            elif step == {SHIFT, ENTER} and here:
                here[-1].text += "\n" * times
            elif (
                len(step) == 1
                and (code := next(iter(step)))
                and (48 <= code <= 57 or 65 <= code <= 90 or code == 32)
                and here
            ):
                here[-1].text += chr(code).lower() * times
            elif not step <= {SHIFT, CTRL, ALT} and step not in (
                {CTRL, 65},
                {CTRL, 67},
                {TAB},
                {SHIFT, TAB},
                {27},
            ):
                for x in here:
                    # arrow key, undo ...: the next text may go into the middle of it
                    x.exact = False
            for x in here:
                x.selected_all = step == {CTRL, 65}
        for step in steps:
            if step in PASTE_KEYS and is_file_name_field(target):
                self._remember_text(target, self._to_paste() or "")
            # sent or everything selected (Ctrl+A, L, X): start anew
            elif (
                ENTER in step
                or (CTRL in step and step & {65, 76, 88})
                or 27 in step
                and self._typed_text
                and self._typed_text[0] == START_FIELD
            ):
                self._typed_text = None
            elif step == {8} and self._typed_text and self._typed_text[0] == field:  # backspace
                self._typed_text = (field, self._typed_text[1][:-times])
            elif is_file_name_field(target) and (code := letters_typed([step])):  # letter by letter
                self._remember_text(target, code * times)
            elif len(step) == 1 and (digit := digits_typed([step])):
                old = (
                    self._typed_text[1] if self._typed_text and self._typed_text[0] == field else ""
                )
                self._typed_text = (field, (old + digit * times)[-2000:])
        if any(step & {UP, DOWN} for step in steps) and target.role in ("edit", "combobox"):
            self._arrow_field = field
        # now it is another field's turn: look which one at once (menu item "Paste")
        if any(TAB in step or {ALT, 27} <= step for step in steps):
            self._arrow_field = None
            self._last_field = self._field_after_tab(target, wait=steps[-1] in HARMLESS_KEYS)
        # can move the focus (Ctrl+L, Enter): unknown
        elif any(step & {CTRL, ALT, SUPER, ENTER} for step in steps):
            self._last_field = None
        else:
            self._last_field = target

    def _field_after_tab(self, earlier: Target, wait: bool) -> Target | None:
        """Where the focus is after Tab, as soon as Windows reports the change.

        None if it stays unclear (slow, or both fields have the same name). wait: for Tab and
        Shift+Tab. Ctrl+Tab and Alt+Tab change the window: if the next text came before that, the
        gatekeeper would still check the old one.
        """
        now: Target | None = None

        def changed() -> bool:
            nonlocal now
            try:
                now = self.hands.target_in_focus()
            except Exception:  # noqa: BLE001 - then the change has not been seen yet
                now = None
            return (
                now is not None
                and now.readable
                and (*field_id(now), now.password) != (*field_id(earlier), earlier.password)
            )

        process = earlier.process.lower()
        in_text = process in TEXT_PROGRAMS or (
            earlier.role == "document" and process not in self.rules.browser
        )
        self.sleep(0.03)
        if not wait:
            if self._wait(
                lambda: (
                    changed() or (now is not None and now.readable and now.title != earlier.title)
                ),
                SWITCH_MAX_S,
                interval=0.03,
            ):
                self.sleep(SWITCH_REST_S)
                changed()  # the last look counts
                return now if now is not None and now.readable else None
            return None
        moved = self._wait(changed, FOCUS_TEXT_S if in_text else FOCUS_MAX_S, interval=0.03)
        return now if moved or in_text and now is not None and now.readable else None

    # -- writing text: type it or paste it through the clipboard ----------------------------------
    def _can_paste(self, target: Target, in_one_piece: bool = False) -> bool:
        """Is pasting possible here?

        Only into readable fields, never into terminals (there, pasting runs several lines) and
        never onto buttons. in_one_piece: typed, the text could send itself, so also with paste_from
        = 0 and in a field that Windows does not name (the card came before it there).
        """
        return (
            hasattr(self.hands, "read_clipboard")
            and (in_one_piece or (self.options.paste_from > 0 and target.readable))
            and target.process.lower() not in TERMINALS
            and target.role not in BUTTON_ROLES
        )

    def _write_text(
        self,
        text: str,
        target: Target,
        check_focus: Callable[[], Target],
        verdict: str = ALLOWED,
        in_one_piece: bool = False,
    ) -> None:
        """Write the text: long pieces through the clipboard, the rest typed.

        The gatekeeper has checked the whole text already as for typing (_gate with "type"); before
        every Ctrl+V it checks the field with the focus again. If an image or files are on the
        clipboard, or if it does not work, everything is typed: the user's content is never lost.
        in_one_piece: see gatekeeper.goes_in_one_piece.
        """
        try:
            with self.busy_sign.writes():
                self._write_parts(text, target, check_focus, verdict, in_one_piece)
        finally:
            # nothing pasted (typed, cancelled): the remembered original no longer counts
            with self._clipboard_lock:
                if not self._clipboard_pending:
                    self._clipboard_before = None

    def _without_clipboard(
        self, text: str, target: Target, check_focus: Callable[[], Target], why: str
    ) -> None:
        """Several lines where Enter could send and the clipboard does not work.

        Shift+Enter for every line break, but only where that surely makes just a new line.
        Otherwise rather type nothing at all than send the first line.
        """
        hands = self.hands
        if "\n" in text and ("\t" in text or not shift_enter_is_newline(target, self.rules)):
            raise WrongInput(
                f"{why} Getippt könnte ein Umbruch dieses Feld abschicken, darum steht der Text "
                f"nicht da. Ist es im Bild ein mehrzeiliges Textfeld, "
                "tippen Sie jede Zeile einzeln und dazwischen die Taste shift+Return, alles in "
                "einer Antwort."
            )
        self._wrote = True
        for i, line in enumerate(text.split("\n")):
            if i:
                now = check_focus()
                if now.process.lower() != target.process.lower() or not shift_enter_is_newline(
                    now, self.rules
                ):
                    raise WrongInput(
                        "Der Fokus ist mitten im Text in ein anderes Feld gesprungen, Tippen "
                        "abgebrochen. Neu ansehen."
                    )
                hands.key("shift+Return", 1)
            if line:
                hands.type_text(line, check_focus)

    def _write_parts(
        self,
        text: str,
        target: Target,
        check_focus: Callable[[], Target],
        verdict: str,
        in_one_piece: bool,
    ) -> None:
        hands, why = self.hands, "Die Zwischenablage gibt es hier nicht."
        works = self._can_paste(target, in_one_piece)
        parts = paste_parts(text, self.options.paste_from, in_one_piece) if works else []
        if any(kind == "einfuegen" for kind, _ in parts):
            try:
                works, why = (
                    self._remember_clipboard()[0] in ("text", "leer", "reich"),
                    "In der Zwischenablage liegt ein Bild, eine Datei oder Ähnliches vom Nutzer, "
                    "das bleibt dort.",
                )
            except OSError:
                works, why = False, "Die Zwischenablage ist gerade besetzt."
        if not works:
            if in_one_piece:
                return self._without_clipboard(text, target, check_focus, why)
            parts = [("tippen", text)]
        base, self.pieces = target, len(parts)
        for kind, piece in parts:
            if kind == "tippen":
                self._wrote = True
                hands.type_text(piece, check_focus)
                if "\t" in piece or "\n" in piece:
                    # Tab or Enter (checked by the gatekeeper) may lead to the next field: that is
                    # the base then
                    base = None
                continue
            now = check_focus()
            # once more, with the field that has the focus now
            again = check(
                "type",
                {"text": piece, "adresse_frei": self._address_allowed, "am_stueck": in_one_piece},
                now,
                self.rules,
            )
            if base is None and now.process.lower() == target.process.lower():
                base = now
            same = base is not None and (
                now.process.lower(),
                now.role,
                now.element,
                now.password,
            ) == (base.process.lower(), base.role, base.element, base.password)
            # ASK only if the user approved the whole thing already
            allowed = again.kind == ALLOWED or (again.kind == ASK and verdict == ASK)
            if (
                not same
                or not allowed
                or not self._can_paste(now, in_one_piece and now.readable == target.readable)
            ):
                raise WrongInput(
                    "Der Fokus ist vor dem Einfügen in ein anderes Feld oder Programm gewechselt, "
                    "abgebrochen. Neu ansehen."
                )
            try:
                # line breaks the way Windows writes them
                number = hands.set_clipboard(piece.replace("\n", "\r\n"))
            except OSError as error:
                self.log.write("fehler", name="zwischenablage", grund=str(error)[:200])
                if in_one_piece:
                    self._without_clipboard(
                        piece, now, check_focus, "Die Zwischenablage ist gerade besetzt."
                    )
                else:
                    self._wrote = True
                    hands.type_text(piece, check_focus)
                continue
            self._wrote = True
            hands.key("ctrl+v", 1)
            self.log.write("eingefuegt", laenge=len(piece))
            # the program reads the clipboard only after the key press
            time.sleep(self.paste_pause_s)
            self._restore_clipboard_later(number)

    def _remember_clipboard(self) -> tuple:
        """What the user has on the clipboard.

        If the last paste has not been put back yet, its original counts.
        """
        with self._clipboard_lock:
            if self._clipboard_before is None:
                self._clipboard_before = self.hands.read_clipboard()
            return self._clipboard_before

    def cancel_clipboard_restore(self) -> None:
        """What comes in next was not copied by the user: the pending restore waits for it."""
        with self._clipboard_lock:
            self._clipboard_number = None

    def _restore_clipboard_later(self, number: int | None, seconds: float | None = None) -> None:
        """Put the user's text back after a short while, in the background.

        (Pasting happens in the target program with a delay.) Not if something was pasted anew
        meanwhile (then its clock puts it back) or if the user copied something themselves.
        """
        with self._clipboard_lock:
            self._clipboard_number, self._clipboard_pending = number, True

        def restore() -> None:
            with self._clipboard_lock:
                if self._clipboard_number != number or self._clipboard_before is None:
                    return
                old, self._clipboard_before, self._clipboard_pending = (
                    self._clipboard_before,
                    None,
                    False,
                )
                try:
                    if number is not None and self.hands.clipboard_number() != number:
                        return  # the user has copied something themselves meanwhile: that stays
                    if old[0] == "text":
                        self.hands.set_clipboard(old[1])
                    elif old[0] == "reich":  # text with formatting (HTML, RTF): all of it back
                        self.hands.set_rich_clipboard(old[1])
                    else:
                        self.hands.clear_clipboard()
                except OSError as error:
                    self.log.write("fehler", name="zwischenablage_zurueck", grund=str(error)[:200])

        timer = threading.Timer(self.text_restore_s if seconds is None else seconds, restore)
        timer.daemon = True
        timer.start()
