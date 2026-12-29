"""The whole text of the front window, also what is scrolled away, for the tool `dokument`
(open_document.py).

Windows gives it through the text pattern (TextPattern, like uia.terminal). To be expected:
- Word, Notepad, Outlook (classic): everything, at once. Terminals: everything that can be scrolled
  up to.
- Chrome, Edge, Brave, Firefox and programs made of web parts (new Outlook, Slack): the whole page.
  They only build their tree when somebody asks, for a PDF in the browser even page by page:
  therefore it asks until nothing more is added. What a page only loads while scrolling is missing.
- VS Code: often only the visible lines. Google Docs and games: nothing, the text is painted there.

If there is no text pattern, the names of the single text items are put together ("baum").

What is in password and payment card fields is cut out. If that does not work for sure, there is no
text at all.

Runs only in a thread of its own (open_document.run_beside): a call into somebody else's program
cannot be cancelled.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from ..safety.gatekeeper import ADDRESS_FIELD, Target, is_protected, normalized
from . import uia
from . import windows as w

TEXT_PATTERN = 10014
EDIT, COMBO, TEXT_ITEM, DOCUMENT = 50004, 50003, 50020, 50030  # UIA_..ControlTypeId
# UIA_ControlTypePropertyId, UIA_NamePropertyId, TreeScope_Descendants
TYPE, NAME, DESCENDANTS = 30003, 30005, 4
START, END = 0, 1  # TextPatternRangeEndpoint
CHARACTER = 0  # TextUnit_Character
MAX = 3_000_000  # characters
SELECT_S = 0.6  # this long it may take until Windows names the new selection
# this long a web page grows at most; so often it looks again; this long it waits if nothing at all
# has come yet
PATIENCE_S, LOOK_AGAIN_S, EMPTY_S = 5.0, 0.25, 1.2
VISIBLE_END = "\ue000"  # stands in the text where the visible part ends
HIDDEN_FIELD = "[verdecktes Feld]"


class UnsureError(Exception):
    """A password or payment card field whose content cannot be cut out for sure."""


class TooSlowError(UnsureError):
    """The time was not enough to check all fields. Nothing is known about a password field."""


@dataclass(frozen=True)
class WindowText:
    text: str = ""
    how: str = ""  # "muster" or "baum"
    address: str = ""  # what is in the address bar of the browser
    # a web page or a program made of one: if very little comes, the rest is probably missing
    web: bool = False
    # "geschuetzt": no text because of a password or payment card field; "zeit": not checked to the
    # end; "eigen": Morph's own window
    reason: str = ""


def _service() -> Any:
    from uiautomation.uiautomation import _AutomationClient

    return _AutomationClient.instance().IUIAutomation


def all_of_type(element: Any, control_type: int, at_most: int = 2000) -> list:
    """All descendants of this kind.

    Windows searches itself (FindAll), which is much faster than fetching every element one by one.
    """
    found = element.FindAll(DESCENDANTS, _service().CreatePropertyCondition(TYPE, control_type))
    if found and found.Length > at_most:
        raise UnsureError("zu viele")
    return [found.GetElement(i) for i in range(found.Length)] if found else []


def _secret_fields(element: Any, deadline: float) -> list:
    """The password and payment card fields in it."""
    out = []
    for edit in all_of_type(element, EDIT) + all_of_type(element, COMBO):
        if time.monotonic() > deadline:
            raise TooSlowError("dauert zu lange")
        if is_protected(
            Target(
                element=edit.CurrentName or "", role="edit", password=bool(edit.CurrentIsPassword)
            )
        ):
            out.append(edit)
    return out


def characters_before(whole: Any, piece: Any, which_end: int) -> int:
    """So many characters are before the start or the end of this piece."""
    before = whole.Clone()
    before.MoveEndpointByRange(END, piece, which_end)
    return len(before.GetText(MAX))


def _text_of(control: Any, deadline: float) -> str:
    """The whole text of an element, without anything secret, with VISIBLE_END at the end of the
    visible part.
    """
    pattern = control.GetPattern(TEXT_PATTERN)
    if not pattern:
        return ""
    # the interface of Windows itself: RangeFromChild did not always work in the wrapper
    pattern = getattr(pattern, "pattern", pattern)
    whole = pattern.DocumentRange
    text = whole.GetText(MAX) or ""
    if not text.strip():
        return ""
    cut = []
    for field in _secret_fields(control.Element, deadline):
        try:
            piece = pattern.RangeFromChild(field)
            content = piece.GetText(MAX) or ""
            start = characters_before(whole, piece, START) if content.strip() else 0
        except Exception:
            raise UnsureError("Windows sagt nicht, wo das Feld steht") from None
        if content.strip():
            if text[start : start + len(content)] != content:
                raise UnsureError("das Feld steht nicht, wo Windows sagt")
            cut.append((start, start + len(content)))
    try:
        visible = pattern.GetVisibleRanges()
        end_of_visible = (
            characters_before(whole, visible.GetElement(visible.Length - 1), END)
            if visible and visible.Length
            else 0
        )
    except Exception:  # only a hint
        end_of_visible = 0
    text = text.replace(VISIBLE_END, " ")
    if 0 < end_of_visible < len(text.rstrip()):
        text = text[:end_of_visible] + VISIBLE_END + text[end_of_visible:]
        cut = [
            (cut_start + (cut_start >= end_of_visible), cut_end + (cut_end > end_of_visible))
            for cut_start, cut_end in cut
        ]
    for cut_start, cut_end in sorted(cut, reverse=True):
        text = (
            text[:cut_start]
            + HIDDEN_FIELD
            + (VISIBLE_END if VISIBLE_END in text[cut_start:cut_end] else "")
            + text[cut_end:]
        )
    return text


def _area(control: Any) -> int:
    try:
        rect = control.BoundingRectangle
        return max(rect.right - rect.left, 0) * max(rect.bottom - rect.top, 0)
    except Exception:
        return 0


def candidates(auto: Any, root: Any) -> list:
    """Where the text can be: the documents in the window, the largest first; without any, the field
    with the cursor (also a terminal).
    """
    out = []
    for document in all_of_type(root.Element, DOCUMENT):
        if not document.CurrentIsOffscreen:  # tabs in the background
            out.append(auto.Control.CreateControlFromElement(document))
    if out:
        return sorted(out, key=_area, reverse=True)[:12]
    control = auto.GetFocusedControl()
    for i in range(8):
        if control is None:
            break
        if (
            (i == 0 or uia.type_of(control) in ("document", "edit"))
            and not is_protected(
                Target(element=control.Name or "", role="edit", password=uia.is_password(control))
            )
            and control.GetPattern(TEXT_PATTERN)
        ):
            return [control]
        control = control.GetParentControl()
    return []


def squeezed(text: str) -> str:
    return "".join(text.split())


def _text_tree(element: Any, deadline: float) -> str:
    """Without a text pattern: the names of all text items, fetched in a single call."""
    if _secret_fields(element, deadline):  # whether the field is empty cannot be said for sure here
        raise UnsureError("Passwort- oder Kartenfeld")
    service = _service()
    request = service.CreateCacheRequest()
    request.AddProperty(NAME)
    found = element.FindAllBuildCache(
        DESCENDANTS, service.CreatePropertyCondition(TYPE, TEXT_ITEM), request
    )
    out: list[str] = []
    for i in range(min(found.Length if found else 0, 20000)):
        name = (found.GetElement(i).CachedName or "").strip()
        if name and (not out or out[-1] != name):
            out.append(name)
    return "\n".join(out)


def address_bar(auto: Any, root: Any, deadline: float) -> str:
    """The address bar of the browser.

    Never a field in the page: a page could otherwise say itself which file is open.
    """
    for edit in all_of_type(root.Element, EDIT)[:60]:
        if time.monotonic() > deadline:
            return ""
        if not ADDRESS_FIELD.search(normalized(edit.CurrentName or "")):
            continue
        control = field = auto.Control.CreateControlFromElement(edit)
        while (
            control is not None
            and uia.type_of(control) != "document"
            and time.monotonic() < deadline
        ):
            control = control.GetParentControl()
        if control is None:
            return uia.value_of(field)
    return ""


def _once(hwnd: int, deadline: float) -> WindowText:
    auto = uia._auto()
    root = auto.ControlFromHandle(hwnd)
    if root is None:
        return WindowText()
    texts: list[str] = []
    web = False
    try:
        for control in candidates(auto, root):
            try:
                web = web or (control.FrameworkId or "") in ("Chrome", "Gecko")
                text = _text_of(control, deadline)
            except UnsureError:
                raise
            except Exception:  # COM: this element does not answer
                continue
            # a frame whose text is in the outer one already
            if text.strip() and not any(
                squeezed(text.replace(VISIBLE_END, ""))[:400]
                in squeezed(earlier.replace(VISIBLE_END, ""))
                for earlier in texts
            ):
                texts.append(
                    text if VISIBLE_END not in "".join(texts) else text.replace(VISIBLE_END, "")
                )
        text, how = "\n\n".join(texts), "muster"
        if not text.strip():
            text, how = _text_tree(root.Element, deadline), "baum"
    except TooSlowError:
        return WindowText(reason="zeit", web=web)
    except UnsureError:
        return WindowText(reason="geschuetzt")
    try:
        address = address_bar(auto, root, deadline)
    except Exception:
        address = ""
    return WindowText(text, how if text.strip() else "", address, web)


def read_window(patience_s: float = PATIENCE_S) -> WindowText:
    """The text of the front window. Never raises; if it did not work, it is empty."""
    hwnd = w.user32.GetForegroundWindow()
    if hwnd in uia.OWN_HWNDS or uia.pid_of(hwnd) in uia.APP_PIDS | uia.OWN_PIDS:
        return WindowText(reason="eigen")
    started, so_far = time.monotonic(), WindowText()
    while True:
        try:
            new = _once(hwnd, started + patience_s)
        except Exception:
            new = WindowText()
        if new.reason:  # if only the time ran out, what had been checked completely before counts
            return so_far if new.reason == "zeit" and so_far.text.strip() else new
        grown, empty = (
            len(new.text) > len(so_far.text),
            not (new.text.strip() or so_far.text.strip()),
        )
        so_far = new if grown or empty else so_far
        if (
            time.monotonic() - started > (EMPTY_S if empty else patience_s)
            or not empty
            and not (new.web and grown)
        ):
            return so_far
        time.sleep(LOOK_AGAIN_S)


def _field_pattern() -> Any:
    """The text pattern of the field with the cursor. None: it is no ordinary text field, or Windows
    does not name its text.

    Never the document around it: in a chat that would be the whole history.
    """
    auto, hwnd = uia._auto(), w.user32.GetForegroundWindow()
    if (
        hwnd in uia.OWN_HWNDS
        or uia.pid_of(hwnd) in uia.APP_PIDS | uia.OWN_PIDS
        or (control := auto.GetFocusedControl()) is None
        or uia.type_of(control) not in ("edit", "document")
        or is_protected(
            Target(element=control.Name or "", role="edit", password=uia.is_password(control))
        )
    ):
        return None
    pattern = control.GetPattern(TEXT_PATTERN)
    return getattr(pattern, "pattern", pattern) if pattern else None


def read_field() -> tuple[str, bool] | None:
    """(everything in the field with the cursor; is the cursor at the end?), for text_changes.py.

    None: Windows does not say it here.
    """
    if (pattern := _field_pattern()) is None:
        return None
    whole = pattern.DocumentRange
    text = whole.GetText(MAX) or ""
    try:
        selection = pattern.GetSelection()
        at_end = bool(selection and selection.Length) and characters_before(
            whole, selection.GetElement(selection.Length - 1), END
        ) >= len(text.rstrip())
    except Exception:  # only where the cursor should go afterwards
        at_end = False
    return text, at_end


def select_in_field(before: str, old: str) -> tuple[str, str] | None:
    r"""Select the spot `old` in this field that has `before` in front of it.

    Returns what is really before it and selected afterwards according to Windows. None: it does not
    exist. Whether both are right, the caller checks before replacing anything. Both with \n as the
    break; Windows often names it differently, therefore search the first line with text and count
    from there.

    The text cannot be searched everywhere: in a Qt test field it did not work, in Notepad it did.
    If the spot is not right afterwards, it is counted from the start.
    """
    if (pattern := _field_pattern()) is None or not old.strip():
        return None
    whole, so_far = pattern.DocumentRange, None
    for find in (find_by_search, find_by_counting):
        try:
            found = find(whole, before, old)
        except Exception:  # this program cannot do it: the other way
            found = None
        if found is None:
            continue
        so_far = _select(pattern, whole, found) or so_far
        if so_far is not None and (plain_breaks(so_far[0]), plain_breaks(so_far[1])) == (
            before,
            old,
        ):
            return so_far
    return so_far


def plain_breaks(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\u2029", "\n")


def find_by_search(whole: Any, before: str, old: str) -> Any:
    """Windows searches the first line with text."""
    first_line = next(line for line in old.split("\n") if line.strip())
    position = old.index(first_line)
    if (
        found := nth_match(
            whole, first_line, (before + old).count(first_line, 0, len(before) + position)
        )
    ) is not None:
        _widen(found, position, len(old) - position - len(first_line))
    return found


def find_by_counting(whole: Any, before: str, old: str) -> Any:
    """Character by character from the start of the field.

    Not every program agrees on what a character is (breaks, emojis): read again and adjust.
    """
    if before + old not in plain_breaks(whole.GetText(MAX) or ""):
        return None
    start = whole.Clone()
    start.MoveEndpointByRange(END, whole, START)
    _stretch(start, len(before))
    found = start.Clone()
    found.MoveEndpointByRange(START, start, END)
    _stretch(found, len(old))
    return found


def _stretch(piece: Any, count: int) -> None:
    for _ in range(4):
        if not (missing := count - len(plain_breaks(piece.GetText(MAX) or ""))):
            return
        piece.MoveEndpointByUnit(END, CHARACTER, missing)


def _select(pattern: Any, whole: Any, found: Any) -> tuple[str, str] | None:
    """Select it and read again: what is before it and what is selected according to Windows."""
    wanted = found.GetText(MAX)
    found.Select()
    deadline = time.monotonic() + SELECT_S
    while True:  # browsers and programs made of web parts only select a moment later
        selection = pattern.GetSelection()
        actual = selection.GetElement(0) if selection and selection.Length == 1 else None
        if actual is not None and actual.GetText(MAX) == wanted or time.monotonic() > deadline:
            break
        time.sleep(0.03)
    if actual is None:
        return None
    head = whole.Clone()
    head.MoveEndpointByRange(END, actual, START)
    return head.GetText(MAX) or "", actual.GetText(MAX) or ""


def nth_match(whole: Any, first_line: str, number: int) -> Any:
    """The spot number `number` (from 0) at which this stands, or None."""
    rest, found = whole.Clone(), None
    for i in range(number + 1):
        found = rest.FindText(first_line, False, False)
        if not found:
            return None
        if i < number:
            rest.MoveEndpointByRange(START, found, END)
    return found


def _widen(found: Any, before: int, after: int) -> None:
    """Windows counts breaks before and after as one character each."""
    if before:
        found.MoveEndpointByUnit(START, CHARACTER, -before)
    if after:
        found.MoveEndpointByUnit(END, CHARACTER, after)


def address(seconds: float = 1.5) -> str:
    """Only the address bar of the browser in front, whole ("arxiv.org/pdf/1706.03762"), without
    waiting for the text (papers.py).

    "" if Windows does not name it.
    """
    auto, hwnd = uia._auto(), w.user32.GetForegroundWindow()
    if hwnd in uia.OWN_HWNDS or (root := auto.ControlFromHandle(hwnd)) is None:
        return ""
    return address_bar(auto, root, time.monotonic() + seconds)


def select_text(old: str, first_line: str, number: int) -> str | None:
    """Select exactly this spot in the front text and return what is selected afterwards according
    to Windows; None if it is not there.

    first_line: its first line with text, number: which one of them it is, from 0. Whether it is the
    right one, the caller compares (text_changes.py) before deleting anything.
    """
    auto, hwnd = uia._auto(), w.user32.GetForegroundWindow()
    if (
        hwnd in uia.OWN_HWNDS
        or uia.pid_of(hwnd) in uia.APP_PIDS | uia.OWN_PIDS
        or (root := auto.ControlFromHandle(hwnd)) is None
    ):
        return None
    for control in candidates(auto, root)[:3]:
        pattern = control.GetPattern(TEXT_PATTERN)
        if not pattern:
            continue
        pattern = getattr(pattern, "pattern", pattern)
        if (found := nth_match(pattern.DocumentRange, first_line, number)) is None:
            continue
        before = old.index(first_line)
        _widen(found, before, len(old) - before - len(first_line))
        found.Select()
        selection = pattern.GetSelection()
        return selection.GetElement(0).GetText(MAX) if selection and selection.Length else None
    return None
