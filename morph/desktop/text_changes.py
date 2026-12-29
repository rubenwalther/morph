"""Change an open text in exactly the right places (tool `text_aendern`): delete lines, replace
pieces, and the rest stays character for character as it was.

Before, Claude only had mouse and keyboard for that. A few lines it clicked one by one, for many it
selected everything and typed the whole file again (tried on 23.12.2026 with 112 lines). That takes
long, and one typing error is enough. Now it only names what has to go or read differently. The rest
is worked out here.

Three ways:
- "klein", for up to three places: Windows selects exactly this piece in the field with the cursor,
  and only that is replaced. Before each replacement it must be right what is selected and what
  stands in front of it. If not, nothing has happened, and the way with the whole text counts. This
  also works in text fields of chats, mail and browser; nothing is ever sent there, and the card
  before sending shows the changed text afterwards. NEVER RUN ON WINDOWS YET.
- "ganz", for plain text (Editor, Notepad++, VS Code): the text comes through the clipboard as it
  really is in the program, is changed here and put back in one piece. A single Ctrl+Z takes
  everything back. What the user had in the clipboard is put back afterwards.
- "einzeln", for texts with formatting (Word, WordPad): Windows selects each piece
  (uia_text.select_text), from back to front. It is only deleted if exactly what has to go is
  selected. NEVER RUN ON WINDOWS YET.

If a piece is not found or found several times, nothing at all is changed. Afterwards it reads again
whether really only that is different. It never saves by itself.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any

from ..content.open_document import _UNSAVED, CODE_EDITORS
from ..safety.gatekeeper import (
    BUTTON_ROLES,
    CHAT_APPS,
    HOST_APPS,
    MAIL_APPS,
    goes_in_one_piece,
    is_protected,
    normalized,
    title_core,
)
from .uia_text import VISIBLE_END

PLAIN_TEXT = CODE_EDITORS | {
    "notepad.exe",
    "notepad++.exe",
    "obsidian.exe",
    "sublime_text.exe",
    "pycharm64.exe",
    "idea64.exe",
    "webstorm64.exe",
    "zed.exe",
}
FORMATTED = frozenset({"winword.exe", "wordpad.exe", "soffice.bin", "onenote.exe"})
# here Windows always names the whole text. VS Code often names only the visible lines, a second
# place would go unnoticed there
EXACT = frozenset({"notepad.exe"})
FEW = 3  # up to this many places one by one; above that a single paste is calmer
FIELD_S = 2.0  # Windows may take this long for an answer
COPIED_S = 1.5  # it waits this long for the program after Ctrl+C
# it presses Ctrl+Z at most this much more often than it took steps: some programs count selecting
# and pasting separately
EXTRA_UNDOS = 3
HIDDEN = re.compile(r"\[(?:Nummer|Schlüssel) verdeckt\]|\[verdecktes Feld\]")


class NoChangeError(ValueError):
    """A sentence for Claude why nothing was changed."""


@dataclass(frozen=True)
class Change:
    begin: int
    end: int
    new: str
    is_line: bool = False  # a whole line that has to go


# -- working it out -------------------------------------------------------------------------------
def unified(text: str) -> str:
    r"""Line ends as \\n, without the mark for the end of what is visible.

    Nothing else: afterwards the rest must be exactly there again.
    """
    return text.replace("\r\n", "\n").replace("\r", "\n").replace(VISIBLE_END, "")


def _as_shown(text: str) -> str:
    """As `dokument` shows a line: there Claude sees neither spaces at the end nor protected and
    invisible characters.
    """
    return re.sub(r"[\u200b-\u200f\u2060\ufeff\u00ad]", "", text.replace("\u00a0", " ")).rstrip()


def _line_spans(text: str) -> list[tuple[int, int]]:
    """Beginning and end of every line, without its line end."""
    found, begin = [], 0
    for line in text.split("\n"):
        found.append((begin, begin + len(line)))
        begin += len(line) + 1
    return found


def _short(text: str) -> str:
    flat = " ".join(text.split())
    return f"«{flat[:60]}{'…' if len(flat) > 60 else ''}»"


def _deleted_lines(text: str, lines_text: str) -> list[Change]:
    """Every place with this line (or these lines one after the other)."""
    lines, wanted = _line_spans(text), [_as_shown(line) for line in unified(lines_text).split("\n")]
    # "asdf\n" means the line, not also the empty one after it
    if len(wanted) > 1 and not wanted[-1]:
        wanted.pop()
    shown = [_as_shown(text[start:stop]) for start, stop in lines]
    squeezed = lambda rows: [" ".join(line.split()) for line in rows]  # noqa: E731
    # first exactly, then without regard to indentation and spacing
    for present, expected in ((shown, wanted), (squeezed(shown), squeezed(wanted))):
        found, i = [], 0
        while i <= len(present) - len(expected):
            if present[i : i + len(expected)] != expected:
                i += 1
                continue
            begin, end = lines[i][0], lines[i + len(expected) - 1][1]
            if end < len(text):
                end += 1  # with its line end
            elif begin:
                # the last line: the line end in front of it, otherwise an empty one would stay
                begin -= 1
            found.append(Change(begin, end, "", True))
            i += len(expected)
        if found:
            return found
    return []


def _replacements(text: str, old: str, new: str, every: bool) -> list[Change]:
    old, new = unified(old), unified(new)
    if not old.strip():
        raise NoChangeError("alt ist leer. Nennen Sie das Stück Text, das dort steht.")
    found = [(match.start(), match.end()) for match in re.finditer(re.escape(old), text)]
    # `dokument` does not show spaces at the end of a line and several empty lines: the spacing may
    # be different, the words may not
    if not found:
        parts = [
            r"\s*\n\s*" if "\n" in piece else r"[^\S\n]+" if piece.isspace() else re.escape(piece)
            for piece in re.split(r"(\s+)", old.strip())
            if piece
        ]
        found = [(match.start(), match.end()) for match in re.finditer("".join(parts), text)]
        new = new.strip("\n") if old != old.strip() else new
    if not found:
        raise NoChangeError(f"{_short(old)} steht so nicht im Text.")
    if len(found) > 1 and not every:
        raise NoChangeError(
            f"{_short(old)} kommt {len(found)}-mal vor. Nehmen Sie etwas Text davor oder danach "
            f"dazu, oder alle: true."
        )
    return [Change(begin, end, new) for begin, end in found]


def plan_changes(text: str, deleted: list[str], replacements: list[dict]) -> list[Change]:
    r"""All places in their order.

    text: with \\n. Raises NoChangeError if even one is not sure: then nothing at all is changed.
    """
    if HIDDEN.search("\n".join([*deleted, *(replacement["alt"] for replacement in replacements)])):
        raise NoChangeError(
            "Darin steht etwas, das das Programm vor Ihnen verdeckt (eine Nummer oder ein "
            "Schlüssel). Nehmen Sie nur den Text daneben."
        )
    missing, changes = [], []
    for line in dict.fromkeys(deleted):
        found = _deleted_lines(text, line)
        changes += found
        missing += [] if found else [line]
    if missing:
        raise NoChangeError(
            "Diese Zeilen stehen so nicht im Text: "
            + ", ".join(_short(line) for line in missing[:8])
            + ". Lesen Sie ihn mit `dokument` nochmals und schreiben Sie sie genau ab, jede ganz."
        )
    for replacement in replacements:
        changes += _replacements(
            text, replacement["alt"], replacement["neu"], replacement.get("alle") is True
        )
    changes = sorted(set(changes), key=lambda change: (change.begin, change.end))
    for first, second in zip(changes, changes[1:], strict=False):
        if second.begin < first.end:
            raise NoChangeError(
                f"Zwei der Änderungen überschneiden sich bei "
                f"{_short(text[second.begin : second.end])}. Fassen Sie sie zu einer zusammen."
            )
    if not changes:
        raise NoChangeError("Es fehlt, was sich ändern soll: zeilen_weg oder ersetzen.")
    return changes


def apply_changes(text: str, changes: list[Change]) -> str:
    for change in reversed(changes):
        text = text[: change.begin] + change.new + text[change.end :]
    return text


def narrowed(text: str, change: Change) -> Change:
    """Only the words that are really different: Claude likes to copy half the sentence ("ich steh
    am" to "ich steh hier am"), only "am" has to become "hier am".
    """
    old, new = text[change.begin : change.end], change.new
    if change.is_line or not new.strip():
        return change
    limit = min(len(old), len(new))
    prefix = next((i for i in range(limit) if old[i] != new[i]), limit)
    while prefix and not old[prefix - 1].isspace():  # never in the middle of a word
        prefix -= 1
    suffix = next((i for i in range(limit - prefix) if old[-1 - i] != new[-1 - i]), limit - prefix)
    while suffix and not old[-suffix].isspace():
        suffix -= 1
    # something is only added: take the word in front along, otherwise there would be nothing to
    # select
    if not old[prefix : len(old) - suffix].strip():
        word_before = re.search(r"\S+\s*$", old[:prefix])
        if word_before is None:
            return change
        prefix = word_before.start()
    return Change(change.begin + prefix, change.end - suffix, new[prefix : len(new) - suffix])


def _summary(changes: list[Change]) -> str:
    deleted, replaced = (
        sum(change.is_line for change in changes),
        sum(not change.is_line for change in changes),
    )
    return " und ".join(
        part
        for part in (
            f"{deleted} {'Zeile' if deleted == 1 else 'Zeilen'} gelöscht" if deleted else "",
            f"{replaced} {'Stelle' if replaced == 1 else 'Stellen'} ersetzt" if replaced else "",
        )
        if part
    )


# -- doing it -------------------------------------------------------------------------------------
@dataclass(frozen=True)
class LastChange:
    where: tuple
    earlier: str
    later: str
    how: str
    steps: int
    changes: tuple


class TextChanges:
    """tools: toolbox.Toolbox."""

    def __init__(self, tools: Any) -> None:
        self.tools = tools
        self._last: LastChange | None = None
        # a text field in a chat, a mail or a page, not a program for writing
        self._is_field = False

    @property
    def _deselect_key(self) -> str:
        """What makes sure that nothing stays selected: in the editor back to the beginning, in a
        field to the end, where the user goes on writing.
        """
        return "ctrl+End" if self._is_field else "ctrl+Home"

    def change(self, deleted: list[str], replacements: list[dict]) -> str:
        target, where = self._target()
        new_text = "\n".join(replacement["neu"] for replacement in replacements)
        self._begin(new_text, new_text or "\n".join(deleted))
        if (finished := self._change_few(target, where, deleted, replacements)) is not None:
            return finished
        text = (
            self._copied(target) if self._is_field or target.process.lower() in PLAIN_TEXT else None
        )
        if text is not None:
            return self._change_whole(target, where, text, deleted, replacements)
        if self._is_field:
            from ..tools.errors import WrongInput

            raise WrongInput(
                (self._why_not or "Windows gibt den Text dieses Felds nicht genau genug her.")
                + " Geändert ist nichts. Sonst doppelklicken Sie das Wort, prüfen im Bild, dass "
                "genau es markiert ist, und tippen das neue; nie alles neu."
            )
        return self._change_one_by_one(target, where, deleted, replacements)

    def _begin(self, new_text: str, card: str) -> None:
        """As before every typing: the gatekeeper, and from now on a move of the user's mouse stops
        it.
        """
        tools, hands = self.tools, self.tools.hands
        hands.wait_until_key_is_up()
        tools._take_mouse(
            tools._gate(
                "type",
                {"text": new_text, "getippt_in": (), "am_stueck": True},
                hands.target_in_focus,
                "Tippen",
                card,
            ),
            hands.target_in_focus,
            typing=True,
        )
        tools.document.forget()

    def _target(self) -> tuple:
        from ..tools.errors import WrongInput

        hands = self.tools.hands
        front, target = hands.front_target(), hands.target_in_focus()
        program = front.process.lower()
        self._is_field = program in CHAT_APPS | MAIL_APPS | HOST_APPS | set(
            self.tools.rules.browser
        )
        # there "document" is often the mail being read: Delete would delete it
        if self._is_field and (
            target.role != "edit" or not target.readable or is_protected(target)
        ):
            raise WrongInput(
                "Der Cursor steht in keinem Textfeld. Klicken Sie zuerst hinein, dann nochmals."
            )
        if not self._is_field and program not in PLAIN_TEXT | FORMATTED:
            raise WrongInput(
                "`text_aendern` geht im Editor, in Word, in Programmen für Code und in "
                "Textfeldern von Chats, Mail und Browser, und nur im vorderen Fenster. Hier "
                "ändern Sie den Text mit Maus und Tasten, Stelle für Stelle."
            )
        # in the terminal of VS Code Ctrl+C would mean cancel
        if (
            target.process.lower() != program
            or target.password
            or target.role in BUTTON_ROLES
            or "terminal" in normalized(target.element)
        ):
            raise WrongInput(
                "Der Cursor steht nicht im Text. Klicken Sie zuerst hinein, dann nochmals."
            )
        title = title_core(_UNSAVED.sub("", front.title))
        window = getattr(hands, "front_handle", lambda: None)()
        # in chats the title counts messages; Word adds "Wird gespeichert" to it now and then
        return target, (
            program,
            ""
            if self._is_field
            else re.split(r" [-\u2013] ", title)[0]
            if program in FORMATTED
            else title,
            window,
        )

    @staticmethod
    def _was_renamed(where: tuple, before: tuple) -> bool:
        """The same window that has a different name now: in the editor a note that was never saved
        is named after its first line, and that may just have been changed. Or another tab in it.
        """
        return (
            bool(where[2])
            and (where[0], where[2]) == (before[0], before[2])
            and where[1] != before[1]
        )

    def _still_there(self, where: tuple, renamed_too: bool = False) -> None:
        from ..tools.errors import WrongInput

        self.tools.raise_if_interrupted()
        now = self._target()[1]
        if now != where and not (renamed_too and self._was_renamed(now, where)):
            raise WrongInput("Inzwischen liegt ein anderes Fenster vorn, abgebrochen. Neu ansehen.")

    # -- a few places: only these -----------------------------------------------------------------
    _why_not = ""  # why it did not work in the field, for Claude

    def _in_field(self) -> tuple[str, bool] | None:
        read_field = getattr(self.tools.hands, "whole_field", None)
        field = (
            self.tools.document.run_beside("feld", read_field, FIELD_S)
            if read_field is not None
            else None
        )
        return None if field is None else (unified(field[0]), field[1])

    def _change_few(
        self, target: Any, where: tuple, deleted: list[str], replacements: list[dict]
    ) -> str | None:
        """None: it does not work like this here, and nothing is changed."""
        from ..tools.errors import WrongInput

        tools, hands, self._why_not = self.tools, self.tools.hands, ""
        select = getattr(hands, "select_in_field", None)
        if (
            select is None
            or not (self._is_field or target.process.lower() in EXACT)
            or (field := self._in_field()) is None
        ):
            return None
        text, is_at_end = field
        try:
            changes = plan_changes(text, deleted, replacements)
        except NoChangeError as error:
            # Windows names what is in the field: selecting everything only to read the same again
            # would be visible
            if self._is_field and text.strip():
                raise WrongInput(f"{error} Geändert ist nichts.") from None
            # in the editor Windows perhaps does not name everything: the whole text decides that
            self._why_not = str(error)
            return None
        if len(changes) > FEW and not self._is_field:
            return None
        changes = [narrowed(text, change) for change in changes]

        def is_selected(change: Change) -> bool:
            """Is exactly this piece selected now, and does exactly what should be in front stand in
            front of it?
            """
            self._still_there(where)
            marked = tools.document.run_beside(
                "markieren",
                lambda: select(text[: change.begin], text[change.begin : change.end]),
                FIELD_S,
            )
            return marked is not None and (unified(marked[0]), unified(marked[1])) == (
                text[: change.begin],
                text[change.begin : change.end],
            )

        def in_between() -> Any:
            tools.raise_if_interrupted()
            now = hands.target_in_focus()
            if now.password or now.process.lower() != target.process.lower():
                raise WrongInput(
                    "Mitten im Ersetzen ist ein anderes Feld oder Programm nach vorn gekommen, "
                    "abgebrochen. Neu ansehen."
                )
            return now

        # first look at all of them: after the first change there would be no way back to the other
        # way
        if len(changes) > 1 and not all(is_selected(change) for change in changes):
            hands.key("Left", 1)
            return None
        # from the back: so what stands in front is still right for the next one
        for done, change in enumerate(reversed(changes)):
            if not is_selected(change):
                hands.key("Left", 1)  # nothing stays selected
                if not done:
                    return None
                self._last = LastChange(where, text, "", "klein", done, tuple(changes[-done:]))
                raise WrongInput(
                    f"{_short(text[change.begin : change.end])} liess sich nicht sicher "
                    f"markieren. Geändert ist nur, was dahinter steht: "
                    f"{_summary(changes[-done:])}. Neu ansehen."
                )
            if change.new:
                tools._write_text(
                    change.new,
                    target,
                    in_between,
                    in_one_piece=goes_in_one_piece(change.new, target, tools.rules),
                )
            else:
                hands.key("Delete", 1)
        if is_at_end:  # there the user goes on writing
            hands.key("ctrl+End", 1)
        wanted, afterwards = apply_changes(text, changes), None
        for _ in range(8):  # some programs name the new text only a moment later
            afterwards = self._in_field()
            if afterwards is not None and afterwards[0].rstrip() == wanted.rstrip():
                break
            tools.sleep(0.08)
        is_right = None if afterwards is None else afterwards[0].rstrip() == wanted.rstrip()
        self._last = LastChange(where, text, wanted, "klein", len(changes), tuple(changes))
        self._tell_field(target, wanted, is_right is True)
        tools.log.write(
            "text_geaendert",
            wie="klein",
            stellen=len(changes),
            stimmt=is_right is True,
            prozess=target.process,
        )
        return self._answer(changes, is_right)

    def _tell_field(self, target: Any, text: str, is_sure: bool) -> None:
        if self._is_field:
            self.tools.field_changed(target, text, is_sure)

    # -- plain text: everything at once -----------------------------------------------------------
    def _copied(self, target: Any) -> str | None:
        """The whole text as it is in the program, with its own line ends; afterwards it is
        selected. None: this way does not work here (an image in the clipboard that would be
        lost, or an editor that is showing formatting).
        """
        tools, hands = self.tools, self.tools.hands
        if not (hasattr(hands, "read_clipboard") and hasattr(hands, "clipboard_number")):
            return None
        try:
            if tools._remember_clipboard()[0] not in ("text", "leer", "reich"):
                return None
            number_before = hands.clipboard_number()
        except OSError:
            return None
        # what comes in now was not copied by the user: putting back from last time waits for the
        # new one
        tools.cancel_clipboard_restore()
        hands.key("ctrl+a", 1)
        hands.key("ctrl+c", 1)
        box: list = []

        def has_arrived() -> bool:
            try:
                if hands.clipboard_number() == number_before:
                    return False
                box.append(hands.read_clipboard())
                return True
            except OSError:  # the program is still writing
                return False

        try:
            was_read = tools._wait(has_arrived, COPIED_S, interval=0.03)
        except BaseException:  # "Stopp" or the mouse: even then everything must not stay selected
            hands.key(self._deselect_key, 1)
            # the text may only now get into the clipboard; if it came after that was noted, it
            # would count as copied by the user
            for _ in range(10):
                if hands.clipboard_number() != number_before:
                    break
                time.sleep(0.03)
            raise
        finally:
            tools._restore_clipboard_later(hands.clipboard_number())
        content: Any = None
        kind, content = box[0] if was_read else ("", None)
        if kind == "text":
            return str(content)
        # in a chat mentions and formatting would be lost. VS Code puts its colours next to it as
        # HTML, it is plain text all the same. The Editor of Windows only does that when it shows
        # formatting
        if kind == "reich" and not self._is_field and target.process.lower() != "notepad.exe":
            return str(content["text"])
        # never leave everything selected: the next letter would replace the whole file
        hands.key(self._deselect_key, 1)
        return None

    def _change_whole(
        self, target: Any, where: tuple, raw: str, deleted: list[str], replacements: list[dict]
    ) -> str:
        from ..tools.errors import WrongInput

        tools, hands = self.tools, self.tools.hands
        try:
            text = unified(raw)
            changes = plan_changes(text, deleted, replacements)
            wanted = apply_changes(text, changes)
            self._still_there(where)
            number = (
                hands.set_clipboard(
                    wanted.replace("\n", "\r\n") if "\r\n" in raw or "\n" not in raw else wanted
                )
                if wanted
                else None
            )
        except NoChangeError as error:
            hands.key(self._deselect_key, 1)
            raise WrongInput(f"{error} Geändert ist nichts.") from None
        except OSError:
            hands.key(self._deselect_key, 1)
            raise WrongInput(
                "Die Zwischenablage ist gerade besetzt, geändert ist nichts. Gleich nochmals."
            ) from None
        except BaseException:
            hands.key(self._deselect_key, 1)
            raise
        hands.key("ctrl+v" if wanted else "Delete", 1)
        tools.sleep(tools.paste_pause_s)
        if number is not None:
            tools._restore_clipboard_later(number)
        afterwards = self._copied(target)
        hands.key(self._deselect_key, 1)
        self._last = LastChange(where, text, wanted, "ganz", 1, tuple(changes))
        self._tell_field(target, wanted, afterwards is not None and unified(afterwards) == wanted)
        tools.log.write(
            "text_geaendert",
            wie="ganz",
            stellen=len(changes),
            stimmt=afterwards is not None and unified(afterwards) == wanted,
            prozess=target.process,
        )
        return self._answer(changes, None if afterwards is None else unified(afterwards) == wanted)

    # -- with formatting: one place after the other -----------------------------------------------
    def _read_window(self) -> str | None:
        read_window = getattr(self.tools.hands, "window_text", None)
        raw = (
            self.tools.document.run_beside("fenster", read_window, 8.0)
            if read_window is not None
            else None
        )
        return (
            unified(raw.text)
            if raw is not None and raw.how == "muster" and raw.text.strip()
            else None
        )

    def _change_one_by_one(
        self, target: Any, where: tuple, deleted: list[str], replacements: list[dict]
    ) -> str:
        from ..tools.errors import WrongInput

        tools, hands = self.tools, self.tools.hands
        select, text = getattr(hands, "select_text", None), self._read_window()
        if select is None or text is None:
            raise WrongInput(
                "Hier gibt Windows den Text nicht genau genug her, geändert ist nichts. Markieren "
                "Sie jede Stelle selbst (dreimal klicken für einen Absatz) und löschen Sie sie, "
                "nie alles neu tippen."
            )
        try:
            changes = plan_changes(text, deleted, replacements)
        except NoChangeError as error:
            raise WrongInput(f"{error} Geändert ist nichts.") from None
        done: list[Change] = []
        steps = 0
        # from the back: so the numbers of the places in front stay right
        for change in reversed(changes):
            self._still_there(where)
            old = text[change.begin : change.end]
            first_line = next((line for line in old.split("\n") if line.strip()), "")
            begin = change.begin + old.find(first_line)
            marked = (
                tools.document.run_beside(
                    "markieren",
                    lambda: select(old, first_line, text.count(first_line, 0, begin)),
                    4.0,
                )
                if first_line
                else None
            )
            # Windows names something else: touch nothing
            if marked is None or unified(marked) != old:
                hands.key("Left", 1)
                self._last = (
                    LastChange(where, text, "", "einzeln", steps, tuple(done))
                    if done
                    else self._last
                )
                raise WrongInput(
                    f"{_short(old)} liess sich nicht sicher markieren. "
                    + (
                        f"Geändert ist nur, was dahinter steht: {_summary(done)}. Neu ansehen."
                        if done
                        else "Geändert ist nichts."
                    )
                    + " Diese Stelle mit Maus und Tasten ändern, nie alles neu tippen."
                )
            if change.new:
                tools._write_text(
                    change.new,
                    target,
                    lambda: (tools.raise_if_interrupted(), hands.target_in_focus())[1],
                )
            else:
                hands.key("Delete", 1)
            done.append(change)
            steps += 1
        wanted, afterwards = apply_changes(text, changes), self._read_window()
        self._last = LastChange(where, text, wanted, "einzeln", steps, tuple(changes))
        tools.log.write(
            "text_geaendert",
            wie="einzeln",
            stellen=len(changes),
            stimmt=afterwards is not None and afterwards.rstrip() == wanted.rstrip(),
            prozess=target.process,
        )
        return self._answer(
            changes, None if afterwards is None else afterwards.rstrip() == wanted.rstrip()
        )

    @staticmethod
    def _answer(changes: list[Change], is_right: bool | None) -> str:
        rest = {
            True: "Nachgelesen: Der Rest ist Zeichen für Zeichen, wie er war.",
            False: "Nachgelesen: Der Text ist nicht genau so, wie er sein sollte. Mit `dokument` "
            "ansehen, was anders ist.",
            None: "Nachlesen ging nicht, bitte im Bild prüfen.",
        }[is_right]
        return (
            f"OK: {_summary(changes)}. {rest} Nicht gespeichert. Zurück geht es mit "
            f"`text_aendern` und zurueck: true."
        )

    # -- back -------------------------------------------------------------------------------------
    def undo(self) -> str:
        """Takes the last change back: Ctrl+Z until exactly the old text is there again."""
        from ..tools.errors import WrongInput

        tools, hands, last = self.tools, self.tools.hands, self._last
        if last is None:
            raise WrongInput(
                "Es gibt keine Änderung mit `text_aendern`, die sich zurücknehmen liesse. Sonst: "
                "key ctrl+z."
            )
        target, where = self._target()
        was_renamed = self._was_renamed(where, last.where)
        if where != last.where and not was_renamed:
            raise WrongInput(
                f"Die Änderung war in einem anderen Fenster («{last.where[1][:60]}»). Holen Sie "
                f"es zuerst mit `fenster` nach vorn."
            )
        self._begin("", "")

        def read_now() -> str | None:
            if last.how == "einzeln":
                return self._read_window()
            if last.how == "klein" and (field := self._in_field()) is not None:
                return field[0]
            raw = self._copied(target)
            hands.key(self._deselect_key, 1)
            return None if raw is None else unified(raw)

        def same(text: str | None, wanted: str) -> bool:
            return text is not None and (
                text == wanted or last.how != "ganz" and text.rstrip() == wanted.rstrip()
            )

        now = read_now()
        if (
            was_renamed
            and (last.later or now)
            and not same(now, last.later)
            and not same(now, last.earlier)
        ):
            raise WrongInput(
                f"Hier steht ein anderer Text als nach der Änderung in «{last.where[1][:60]}»: Es "
                f"ist ein anderer Reiter, oder es wurde weitergeschrieben. Zurückgenommen ist "
                f"nichts. Neu ansehen."
            )
        if last.later and now is not None and not same(now, last.later):
            if same(now, last.earlier):
                return "Der Text ist schon wieder, wie er war."
            deleted = "; ".join(
                _short(last.earlier[change.begin : change.end]) for change in last.changes[:12]
            )
            raise WrongInput(
                f"Seither wurde im Text weitergeschrieben, Strg+Z nähme zuerst das zurück. "
                f"Gelöscht oder ersetzt hatte ich: {deleted}. Mit ersetzen lässt es sich wieder "
                f"einfügen."
            )
        for number in range(last.steps + EXTRA_UNDOS):
            # when the first line comes back, it has its old name again
            self._still_there(where, renamed_too=True)
            hands.key("ctrl+z", 1)
            tools.sleep(0.05)
            if number + 1 >= last.steps and same(read_now(), last.earlier):
                self._last = None
                self._tell_field(target, last.earlier, True)
                tools.log.write("text_zurueck", wie=last.how, schritte=number + 1)
                return "OK: zurückgenommen, der Text ist wieder genau, wie er war."
        raise WrongInput(
            "Strg+Z hat den alten Text nicht ganz zurückgebracht. Sehen Sie nach, und sagen Sie "
            "dem Nutzer, was fehlt."
        )
