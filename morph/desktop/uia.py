"""Reads through Windows UI Automation what is under the pointer, in focus or in the window."""

from __future__ import annotations

import contextlib
import functools
import re
import threading
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, replace
from types import SimpleNamespace
from typing import Any

from ..content.pages import FieldTrace
from ..safety.gatekeeper import (
    ADDRESS_FIELD,
    EDIT_ROLES,
    START_SEARCH,
    Target,
    find_word,
    is_file_name_field,
    is_protected,
    normalized,
    only_searches,
    title_core,
)
from . import windows as w
from .buttons import has_word, toggle_of, words_of_id

_thread = threading.local()
OWN_PIDS: set[int] = set()  # Morph and the stage; the main program sets them at the start
OWN_HWNDS: set[int] = set()  # the window in which Morph runs: Claude must never go there
CONSOLE = Target("dirigent.exe", "Morph-Konsole")  # dirigent.exe is in gesperrte_prozesse
# the app in the taskbar that started Morph (environment DIRIGENT_APP_PID)
APP_PIDS: set[int] = set()
# blocked like the console: Claude can never switch Morph off through its menu
APP = Target("dirigent.exe", "Morph-App")
INTERESTING = {
    "ButtonControl",
    "EditControl",
    "HyperlinkControl",
    "MenuItemControl",
    "TabItemControl",
    "CheckBoxControl",
    "ComboBoxControl",
    "ListItemControl",
    "RadioButtonControl",
    "SplitButtonControl",
    "TreeItemControl",
    "SliderControl",
    "DocumentControl",
}


@dataclass(frozen=True)
class Element:
    role: str
    name: str
    x: int
    y: int
    rect: tuple = ()  # left, top, right, bottom
    enabled: bool = True  # not greyed out
    visible: bool = True  # not scrolled away
    # What Windows knows besides (survey); buttons.py makes a button out of it that can be called by
    # its name
    # help text, description or tooltip; for a button without a name also what is written on it
    help_text: str = ""
    # AutomationId: in Windows programs the name in the source code ("MuteButton"), on web pages the
    # attribute id
    automation_id: str = ""
    class_name: str = ""
    shortcut: str = ""
    # a toggle: pressed or not; None means it is none, or Windows does not say
    toggle: bool | None = None
    selected: bool = False
    group: str = ""  # name of the smallest named area around it ("Benutzerbereich")


def _auto() -> Any:
    import uiautomation as auto

    if not getattr(_thread, "bereit", None):
        # COM has to be initialised in every thread
        _thread.bereit = auto.UIAutomationInitializerInThread()
        auto.SetGlobalSearchTimeout(0.5)
    return auto


def type_of(control: Any) -> str:
    return (control.ControlTypeName or "").removesuffix("Control").lower()


def is_password(control: Any) -> bool:
    return bool(control.Element.CurrentIsPassword)


# wrappers: the real program is behind them
FRAMES = {"applicationframehost.exe", "msedgewebview2.exe", ""}


# Only real buttons: in a group or list there would otherwise be the text of half the page, and a
# click beside it would be blocked
BUTTON_LIKE = {"button", "splitbutton", "menuitem", "hyperlink", "tabitem", "image"}


def _visible_text(control: Any, at_most: int = 24, seconds: float = 0.12) -> str:
    """The text that can really be seen in a button (names of its children).

    A web page can give a button another name with aria-label ("Next" on "Buy now"); Chrome names
    the children all the same. Short and with a time limit.
    """
    parts, end, to_visit, count = [], time.monotonic() + seconds, [(control, 0)], 0
    while to_visit and count < at_most and time.monotonic() < end:
        parent, depth = to_visit.pop(0)
        # one by one instead of GetChildren: that would first read all of them, even a thousand
        child = parent.GetFirstChildControl()
        while child is not None and count < at_most and time.monotonic() < end:
            count += 1
            if child.Name:
                parts.append(child.Name)
            if depth < 3:
                to_visit.append((child, depth + 1))
            child = child.GetNextSiblingControl()
    return " ".join(" ".join(parts).split())[:400]


# not "post" or "remove": all sorts of things are called that on web pages
DELICATE_IDS = ("send", "senden", "submit", "publish", "delete", "löschen", "trash", "uninstall")


def _without_name(control: Any, name: str) -> tuple[str, str]:
    """(name, visible) for a button that is only a symbol: the program itself gives the help text,
    like a name.

    Its internal id only counts if it sounds like sending or deleting: it makes the gatekeeper
    stricter, never looser, because on a web page there is often something random.
    """
    try:
        help_text = _help_text(control.Element.GetCurrentPropertyValue)
        ids = words_of_id(control.AutomationId or "")
        return (help_text or name), find_word(ids, DELICATE_IDS)
    except Exception:
        return name, ""


def value_of(control: Any) -> str:
    """What Windows names as the value of this field (ValuePattern), otherwise ''.

    Reads whatever it is given: the caller has to rule out password and payment card fields first.
    """
    try:
        return str(control.GetValuePattern().Value or "")[:4000]
    except Exception:
        return ""


# does it expand something (0 closed, 1 open, 2 half, 3 there is nothing to expand); is the cursor
# in it?
EXPANDABLE, EXPAND_STATE, HAS_FOCUS = 30028, 30070, 30008


def _only_shows(control: Any, role: str) -> bool:
    """Does this belong to the frame of the program, and does a click only show something else?

    That is a menu item that opens a menu ("Run" in the menu bar), and a tab that is in no page: the
    browser's own is called like the page in it, one inside a page could do anything. That a web
    page can have menus too, the gatekeeper knows. If in doubt False, then the name counts.
    """
    try:
        if role == "menuitem":
            return bool(
                control.Element.GetCurrentPropertyValue(EXPANDABLE)
            ) and control.Element.GetCurrentPropertyValue(EXPAND_STATE) in (0, 1, 2)
        if role == "tabitem":
            for _ in range(20):
                if (control := control.GetParentControl()) is None or type_of(control) == "window":
                    return True
                if type_of(control) == "document":
                    return False
    except Exception:
        pass
    return False


def _target(control: Any, hwnd: int) -> Target:
    process, title = w.process_of(hwnd), w.title_of(hwnd)
    if control is None:
        return Target(process, title, readable=False)
    try:
        # store apps like WhatsApp run in the frame of ApplicationFrameHost
        if process.lower() in FRAMES:
            inner = w.process_of_pid(control.ProcessId)
            process = inner or process
        name, role, password = control.Name or "", type_of(control), is_password(control)
        visible_text = value = ""
        if role in BUTTON_LIKE:
            try:
                visible_text = _visible_text(control)
            except Exception:  # children not readable: the name alone counts as before
                visible_text = ""
            if not has_word(name) and not has_word(visible_text):
                name, visible_text = _without_name(control, name)
        elif (
            role in ("edit", "combobox")
            and not password
            and (
                ADDRESS_FIELD.search(normalized(name))
                or is_file_name_field(Target(process, title, name, role))
            )
        ):
            value = value_of(control)
        try:
            runtime_id = _runtime_id(control)
        # then it is only unknown after a card whether it is still the same element
        except Exception:
            runtime_id = ()
        return Target(
            process,
            title,
            name,
            role,
            password,
            visible=visible_text,
            value=value,
            nr=runtime_id,
            view_only=_only_shows(control, role),
        )
    # COM error: the program does not answer. Then it counts as not readable, and the gatekeeper
    # asks
    except Exception:
        return Target(process, title, readable=False)


def _front() -> int:
    """The front window.

    At a change (a dialog closes) Windows names none at all for a moment; that is no other program,
    so look again right away.
    """
    end = time.perf_counter() + 0.3
    while not (hwnd := w.user32.GetForegroundWindow()) and time.perf_counter() < end:
        time.sleep(0.01)
    return hwnd


def pid_of(hwnd: int) -> int:
    pid = w.DWORD(0)
    w.user32.GetWindowThreadProcessId(hwnd, w.ctypes.byref(pid))
    return pid.value


# -- what is at this spot? ------------------------------------------------------------------------
USABLE = BUTTON_LIKE - {"image"} | {
    "edit",
    "combobox",
    "checkbox",
    "radiobutton",
    "listitem",
    "treeitem",
}
SEARCH_S = 0.4  # this long it searches at most from the window


def _is_desktop(control: Any) -> bool:
    return (
        (getattr(control, "ClassName", "") or "") == "#32769"
        or type_of(control) == "pane"
        and re.fullmatch(r"desktop \d+", (control.Name or "").strip().lower()) is not None
    )


def _innermost(control: Any, x: int, y: int, end: float, depth: int = 0) -> list:
    """The innermost elements below this one at the spot; several if things lie on top of each other
    there.
    """
    out, child = [], control.GetFirstChildControl()
    while child is not None:
        if time.perf_counter() > end or depth > 60:
            raise TimeoutError
        rect = child.BoundingRectangle
        if rect.left <= x < rect.right and rect.top <= y < rect.bottom and not child.IsOffscreen:
            out += _innermost(child, x, y, end, depth + 1)
        child = child.GetNextSiblingControl()
    return out or [control]


def _usable(control: Any) -> Any:
    """The button or field this one belongs to, otherwise None."""
    for _ in range(6):
        if control is None or type_of(control) in ("window", "document"):
            return None
        if type_of(control) in USABLE:
            return control
        control = control.GetParentControl()
    return None


def _at(x: int, y: int, hwnd: int) -> Any:
    """The element at this spot.

    Above some programs (WhatsApp) Windows only names the whole desktop: then search from the
    window. If two things lie on top of each other there, or if it takes too long, the window itself
    comes back, because guessing might mean the wrong button.
    """
    control = _auto().ControlFromPoint(x, y)
    if control is None or not _is_desktop(control):
        return control
    window = _auto().ControlFromHandle(hwnd)
    if window is None:
        return control
    try:
        end = time.perf_counter() + SEARCH_S
        everything = _innermost(window, x, y, end)
        # the wrapper names nothing here: look in the window inside it that holds the web page
        for handle in _web_windows(hwnd) if all(map(_is_hollow, everything)) else ():
            if (inner := _auto().ControlFromHandle(handle)) is not None and not all(
                map(_is_hollow, there := _innermost(inner, x, y, end))
            ):
                everything = there
                break
        buttons = {
            _runtime_id(button): button for button in map(_usable, everything) if button is not None
        }
    except Exception:
        return window
    return (
        next(iter(buttons.values()))
        if len(buttons) == 1
        else everything[-1]
        if not buttons
        else window
    )


def _around(control: Any) -> Any:
    """For an image or text inside a button take the button around it, otherwise "Send" would only
    be called "symbol".
    """
    for _ in range(6):
        if control is None or type_of(control) in (
            "button",
            "splitbutton",
            "menuitem",
            "hyperlink",
            "edit",
            "checkbox",
            "listitem",
            "tabitem",
            "window",
            "document",
        ):
            break
        parent = control.GetParentControl()
        if parent is None or type_of(parent) not in (
            "button",
            "splitbutton",
            "menuitem",
            "hyperlink",
            "listitem",
            "text",
            "group",
            "image",
            "custom",
            "pane",
            "edit",
        ):
            break
        # also up to the text field: a paragraph in it is otherwise only called "group", and a click
        # back into one's own text would look like one on an unknown button
        control = parent
    return control


def _is_vague(control: Any) -> bool:
    """Is this an area instead of a button, in a program made of web parts?

    At every new spot Chromium first asks the page in the background and until then answers only
    roughly. In Discord a countdown ran for a button without a name because of that, and afterwards
    it was "another target".
    """
    try:
        return (_is_hollow(control) or type_of(control) in ("list", "tree", "toolbar")) and (
            control.FrameworkId or ""
        ) == "Chrome"
    except Exception:
        return False


def _look_closer(x: int, y: int, hwnd: int) -> Any:
    """Ask at the same spot until there is a button or field; None if it stays an area."""
    end = time.perf_counter() + ASK_AGAIN_S
    while time.perf_counter() < end:
        time.sleep(0.02)
        try:
            if (control := _around(_at(x, y, hwnd))) is not None and not _is_vague(control):
                return control
        except Exception:  # just rebuilt
            continue
    return None


def target_at(x: int, y: int) -> Target:
    hwnd = w.root(w.user32.WindowFromPoint(w.POINT(x, y)))
    if hwnd in OWN_HWNDS:
        return CONSOLE
    if pid_of(hwnd) in APP_PIDS:
        return APP
    if pid_of(hwnd) in OWN_PIDS:
        # the figure covers the target: if in doubt, ask
        return Target("dirigent", "eigenes Fenster", readable=False)
    try:
        control, exact = _at(x, y, hwnd), False
        if control is not None and type_of(control) in ("document", "pane"):
            # web views only build their tree for Windows when asked for the first time
            time.sleep(0.15)
            control, exact = _at(x, y, hwnd) or control, True
        # at the first question Discord named a "group" without a name, three seconds later the text
        # field was there
        elif control is not None and _was_asleep(control, hwnd):
            end, exact = time.perf_counter() + WAKE_UP_S, True
            while time.perf_counter() < end:
                time.sleep(0.05)
                if (control := _at(x, y, hwnd) or control) is not None and not _is_hollow(control):
                    break
        if control is not None and control.ProcessId in APP_PIDS:
            return APP
        if control is not None and control.ProcessId in OWN_PIDS:
            return Target("dirigent", "eigenes Fenster", readable=False)
        control = _around(control)
        if (
            control is not None
            and _is_vague(control)
            and not (
                _empty_here
                and _empty_here[0] == (hwnd, x, y)
                and time.perf_counter() - _empty_here[1] < EMPTY_S
            )
        ):
            control = (None if exact else _look_closer(x, y, hwnd)) or control
            _empty_here[:] = [(hwnd, x, y), time.perf_counter()]
    except Exception:
        control = None
    return _target(control, hwnd)


def quick_target_at(x: int, y: int) -> Target:
    """Like target_at, for reflexes: nobody waits 0.15 s for a web view there.

    If Windows first names only an area, ask again briefly (at a new spot Chromium first answers
    roughly); if it stays like that, it is probably a drawing area.
    """
    hwnd = w.root(w.user32.WindowFromPoint(w.POINT(x, y)))
    if hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return target_at(x, y)
    control = None
    for pause in (0.0, 0.015, 0.02, 0.03):
        time.sleep(pause)
        try:
            control = _around(_at(x, y, hwnd))
        except Exception:  # just rebuilt
            continue
        if control is not None and not _is_vague(control):
            break
    try:
        if control is not None and control.ProcessId in APP_PIDS | OWN_PIDS:
            return target_at(x, y)
    except Exception:
        control = None
    return _target(control, hwnd)


def _focus(hwnd: int) -> tuple[Target, Any]:
    if hwnd in OWN_HWNDS:
        return CONSOLE, None
    # by the process number: Morph's own window belongs to python.exe
    if pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return APP, None
    try:
        control = _auto().GetFocusedControl()
    except Exception:
        control = None
    return _target(control, hwnd), control


def target_in_focus() -> Target:
    return _focus(_front())[0]


def writing_spot() -> tuple[int, int, int, int] | None:
    """Where the user is writing right now, in real pixels: the text cursor, otherwise the input
    field they are in.

    None: they are in none, or it is as large as the document, then nobody knows where in it. May
    block, therefore never call it from the key loop.
    """
    hwnd = _front()
    if hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return None
    if (rect := w.text_cursor()) is not None:
        return rect

    def read() -> Any:
        control = _auto().GetFocusedControl()
        box = (
            control.BoundingRectangle
            if control is not None and type_of(control) in EDIT_ROLES
            else None
        )
        return (
            (box.left, box.top, box.right, box.bottom)
            if box is not None and 0 < box.bottom - box.top <= 260 and box.right > box.left
            else None
        )

    return with_deadline("schreibstelle", read, 0.5)


def field_in_focus() -> tuple[Target, str] | None:
    """The input field in use right now and what is in it.

    Only while the user is showing a routine (learned_routines.Recording). Password and payment card
    fields come back without content: the recording then discards what it remembered from the same
    field while it was still open.
    """
    hwnd = w.user32.GetForegroundWindow()
    # ask only once: target and value have to be from the same element
    target, control = _focus(hwnd)
    if control is None or target.role not in ("edit", "combobox") or not target.readable:
        return None
    if is_protected(target):
        return target, ""
    try:
        value = value_of(control)[:400]
        if is_password(control):  # masked while reading (the eye symbol)
            return replace(target, password=True), ""
        # another window has come to the front meanwhile or the field has been masked: then the
        # title no longer fits
        return (target, value) if w.user32.GetForegroundWindow() == hwnd else None
    except Exception:
        return None


# -- is what was typed still there? ---------------------------------------------------------------
def _runtime_id(control: Any) -> tuple:
    return tuple(control.Element.GetRuntimeId())


def _page(control: Any, seconds: float = 0.04) -> tuple:
    """Id of the outermost web page around this element (an input field can be in a frame inside
    it); () means not known for sure.
    """
    # time.monotonic jumps by 15.6 ms on Windows: too coarse for such short deadlines
    outer, end = (), time.perf_counter() + seconds
    while control is not None:
        if time.perf_counter() > end:
            return ()
        if type_of(control) == "document":
            outer = _runtime_id(control)
        control = control.GetParentControl()
    return outer


def page_at(x: int, y: int) -> tuple:
    """Which web page is there (pages.py)?

    Only asked if a card would come otherwise: therefore it may take a while.
    """
    return _page(_at(x, y, w.root(w.user32.WindowFromPoint(w.POINT(x, y)))), 0.25)


def front_page(deadline_s: float = 0.6) -> tuple:
    """The same where the cursor is."""
    try:
        return (
            with_deadline(
                "seite", lambda: _page(_auto().GetFocusedControl(), deadline_s), deadline_s
            )
            or ()
        )
    except Exception:
        return ()


def field_trace(text: str) -> FieldTrace | None:
    """Right after typing: in which field it is. None if Windows does not say."""
    try:
        control = _auto().GetFocusedControl()
        if control is None or is_password(control):
            return None
        rect = control.BoundingRectangle
        tail = "".join(normalized(text).split())[-20:]
        return FieldTrace(
            _runtime_id(control),
            _page(control),
            w.title_of(w.user32.GetForegroundWindow()),
            ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2),
            bool(tail) and tail in "".join(normalized(value_of(control)).split()),
        )
    except Exception:
        return None


def drafts(traces: list[FieldTrace], x: int, y: int) -> tuple[list[FieldTrace], list[FieldTrace]]:
    """For a click at x, y: which of these fields could still hold text there, and which are surely
    empty.

    "On another page" only counts if the id of the page and its title are both different: some pages
    put the draft back into the field after reloading.
    """
    hwnd = w.root(w.user32.WindowFromPoint(w.POINT(x, y)))
    # more time for the click than for typing: otherwise it costs a card
    page, title = _page(_at(x, y, hwnd), 0.12), title_core(w.title_of(hwnd))
    still_there, empty = [], []
    for trace in traces:
        if trace.readable and _is_empty(trace):
            empty.append(trace)
        elif not (page and trace.page and page != trace.page and title != title_core(trace.title)):
            still_there.append(trace)
    return still_there, empty


def terminal() -> tuple[tuple, str] | None:
    """The terminal in focus: its id (every tab has its own) and what can be seen in it.

    None if Windows does not say.
    """
    try:
        control = _auto().GetFocusedControl()
        # 10014: TextPattern
        return _runtime_id(control), "\n".join(
            text_range.GetText(-1) for text_range in control.GetPattern(10014).GetVisibleRanges()
        )[-20000:]
    except Exception:
        return None


HAS_VALUE, SECRET = 30043, 30019  # does Windows say what is in the field? Is it a password field?
# These show that something is attached already, even if there is no text
ATTACHED = re.compile(
    r"\b(?:anhang|anlage|datei|bild|attachment|file|image|upload)\w* (?:entfernen|bearbeiten|"
    r"remove)\b|\bremove (?:attachment|file|image|upload)|\bmodify attachment|"
    r"\d+\s(?:\w+ )?(?:elemente?|dateien|datei|items?|files?|fotos?|photos?)\b.*\b(?:senden|"
    r"send)\b|\b(?:sprachnachricht|voice message) (?:senden|löschen)\b|\b(?:send|"
    r"delete) voice message\b"
)


def has_draft(deadline_s: float = 0.6) -> bool | None:
    """Is there anything in a text field in front that a click could send, or is something attached?

    False: every field is empty. Search fields do not count. None: that cannot be seen for sure,
    then the card stays, also where Windows names no field at all: then the text may be in an area
    that Windows just does not call a field.
    """
    hwnd = _front()
    if hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return None

    def read() -> bool | None:
        auto = _auto()
        service, (everything, where) = _service(), _inner_inventory(hwnd)
        root = auto.ControlFromHandle(where)
        # only a program that tells Windows nothing shows this little
        if root is None or len(everything) < FEW:
            return None
        if any(
            element.visible and ATTACHED.search(normalized(element.name)) for element in everything
        ):
            return True
        is_text = service.CreatePropertyCondition(30003, 50020)
        fields = root.Element.FindAll(
            DESCENDANTS,
            service.CreateOrCondition(
                service.CreatePropertyCondition(30003, 50004),
                service.CreatePropertyCondition(30003, 50003),
            ),
        )
        process, title, unclear, seen = w.process_of(hwnd), w.title_of(hwnd), False, False
        for i in range(fields.Length if fields else 0):
            edit = fields.GetElement(i)
            field = Target(
                process,
                title,
                edit.CurrentName or "",
                CONTROL_TYPES.get(edit.CurrentControlType, ""),
            )
            if (
                edit.CurrentIsOffscreen
                or only_searches(field)
                or edit.GetCurrentPropertyValue(SECRET)
            ):
                continue
            seen = True
            if normalized(str(edit.GetCurrentPropertyValue(VALUE) or "")):
                return True
            # if the program does not name the content as a value, it may be in it as text; the
            # placeholder is called like the field
            inner = edit.FindAll(DESCENDANTS, is_text)
            if any(
                (text_there := normalized(inner.GetElement(k).CurrentName or ""))
                and text_there not in normalized(field.element)
                for k in range(min(inner.Length if inner else 0, 20))
            ):
                return True
            unclear = unclear or not edit.GetCurrentPropertyValue(HAS_VALUE)
        return False if seen and not unclear else None

    try:
        return with_deadline("entwurf", read, deadline_s)
    except Exception:
        return None


def near_field(x: int, y: int, deadline_s: float = 0.3) -> bool | None:
    """Is this spot near a text field, where the button for sending is (right of it or below)?

    Search fields do not count. None: Windows names no field here. Only asked if a card would come
    otherwise.
    """
    hwnd = _front()

    def read() -> bool | None:
        everything, _ = _inner_inventory(hwnd)
        process, title = w.process_of(hwnd), w.title_of(hwnd)
        fields = [
            element.rect
            for element in everything
            if element.role in ("edit", "combobox")
            and element.visible
            and not only_searches(Target(process, title, element.name, element.role))
        ]
        return (
            any(
                left - 60 <= x <= right + 300 and top - 120 <= y <= bottom + 160
                for left, top, right, bottom in fields
            )
            if fields
            else None
        )

    try:
        return with_deadline("feld_nah", read, deadline_s)
    except Exception:
        return None


def front_address(deadline_s: float = 0.6) -> str:
    """The host in the address bar of the browser in front ("claude.ai", see user_request.ai_host),
    "": Windows does not say it.
    """
    from ..audio.other_sounds import windows_page
    from ..language.user_request import ai_host

    hwnd = _front()
    try:
        page = with_deadline(
            "adresse", lambda: windows_page(SimpleNamespace(hwnd=hwnd)), deadline_s
        )
        return ai_host(page.address, getattr(page, "path", "")) if page else ""
    except Exception:
        return ""


def inner_focus(deadline_s: float = 0.25) -> Target | None:
    """If Windows names only an area as the focus (WhatsApp), the field is in the window inside it:
    which one is it?

    None: Windows does not say it.
    """
    hwnd = _front()

    def read() -> Target | None:
        auto = _auto()
        is_focused = _service().CreatePropertyCondition(HAS_FOCUS, True)
        for handle in _web_windows(hwnd):
            root = auto.ControlFromHandle(handle)
            element = root.Element.FindFirst(DESCENDANTS, is_focused) if root is not None else None
            if (
                element
                and (role := CONTROL_TYPES.get(element.CurrentControlType, "")) in EDIT_ROLES
            ):
                return Target(
                    w.process_of(hwnd),
                    w.title_of(hwnd),
                    element.CurrentName or "",
                    role,
                    bool(element.CurrentIsPassword),
                )
        return None

    try:
        return with_deadline("fokus_drin", read, deadline_s)
    except Exception:
        return None


BEST_MATCH = re.compile(r"(?:höchste|beste) übereinstimmung|best match")


def read_start_menu(deadline_s: float = 0.4) -> tuple[str | None, str | None] | None:
    """What is in the search of Windows, and what Enter starts there ("Discord, App"), each None if
    Windows does not say it.

    None: the search is not in front. The topmost hit is the selected one, otherwise the one below
    "Best match". This is how Microsoft describes the search for screen readers.
    """
    hwnd = _front()
    if w.process_of(hwnd).lower() not in START_SEARCH:
        return None

    def read() -> tuple[str | None, str | None]:
        control = _auto().GetFocusedControl()
        text = (
            str(control.GetValuePattern().Value or "")
            if control is not None and type_of(control) in EDIT_ROLES and not is_password(control)
            else None
        )
        everything = [
            element
            for element in _inner_inventory(hwnd)[0]
            if element.visible
            and element.role in ("listitem", "dataitem", "treeitem", "button")
            and has_word(element.name)
        ]
        selected = [element for element in everything if element.selected]
        top = [element for element in everything if BEST_MATCH.search(normalized(element.group))]
        hits = (
            selected[0]
            if len(selected) == 1
            else min(top, key=lambda element: element.y)
            if top and not selected
            else None
        )
        return text, " ".join(hits.name.split())[:200] if hits is not None else None

    try:
        return with_deadline("startsuche", read, deadline_s) or (None, None)
    except Exception:
        return None, None


def _is_empty(trace: FieldTrace) -> bool:
    try:
        control = _at(*trace.middle, w.root(w.user32.WindowFromPoint(w.POINT(*trace.middle))))
        for _ in range(8):
            if control is None:
                return False
            if _runtime_id(control) == trace.field:
                # Discord leaves an invisible character in the empty field
                return not normalized(str(control.GetValuePattern().Value or "")).strip()
            control = control.GetParentControl()
    except Exception:
        pass
    return False


def front_target() -> Target:
    hwnd = _front()
    if hwnd in OWN_HWNDS:
        return CONSOLE
    return (
        APP if pid_of(hwnd) in APP_PIDS | OWN_PIDS else Target(w.process_of(hwnd), w.title_of(hwnd))
    )


def elements(at_most: int = 400, seconds: float = 1.2) -> list[Element]:
    """Buttons, fields, links and entries of the front window.

    Windows gives them in one call (survey); only if that does not work are they fetched one by one:
    that ends after `seconds`, after 150 of them and at depth 25, which is why half was missing in
    Discord or WhatsApp.
    """
    if everything := survey(seconds):
        return [
            element
            for element in everything
            if element.enabled and element.visible and element.role in CLICKABLE_ROLES | PERHAPS
        ][:at_most]
    auto, end = _auto(), time.monotonic() + seconds
    out: list[Element] = []
    root = auto.ControlFromHandle(w.user32.GetForegroundWindow())
    if root is None:
        return out
    for control, _depth in auto.WalkControl(root, includeTop=False, maxDepth=25):
        if time.monotonic() > end or len(out) >= min(at_most, 150):
            break
        try:
            if (
                control.ControlTypeName in INTERESTING
                and not control.IsOffscreen
                and control.IsEnabled
            ):
                rect = control.BoundingRectangle
                if rect.right > rect.left and rect.bottom > rect.top:
                    out.append(
                        Element(
                            type_of(control),
                            control.Name or "",
                            (rect.left + rect.right) // 2,
                            (rect.top + rect.bottom) // 2,
                            (rect.left, rect.top, rect.right, rect.bottom),
                        )
                    )
        except Exception:
            continue  # the element is gone meanwhile
    return out


def selected_text() -> str:
    """Selected text from the element in focus or one of its parents."""
    try:
        control = _auto().GetFocusedControl()
        for _ in range(6):
            if control is None:
                return ""
            pattern = control.GetPattern(10014)  # TextPattern
            if pattern:
                text = "\n".join(text_range.GetText(-1) for text_range in pattern.GetSelection())
                if text.strip():
                    return text
            control = control.GetParentControl()
    except Exception:
        return ""
    return ""


# -- searching for a name (sequence.py); if any of it does not work, None comes, and the caller
# searches with `elements`
CONTROL_TYPES = {
    50000: "button",
    50002: "checkbox",
    50003: "combobox",
    50004: "edit",
    50005: "hyperlink",
    50006: "image",
    50007: "listitem",
    50011: "menuitem",
    50013: "radiobutton",
    50015: "slider",
    50019: "tabitem",
    50020: "text",
    50024: "treeitem",
    50025: "custom",
    50026: "group",
    50029: "dataitem",
    50030: "document",
    50031: "splitbutton",
    50033: "pane",
    50035: "headeritem",
    50008: "list",
    50009: "menu",
    50010: "menubar",
    50018: "tab",
    50021: "toolbar",
    50023: "tree",
    50032: "window",
    50037: "titlebar",
}
# UIA_NamePropertyId, TreeScope_Descendants, PropertyConditionFlags IgnoreCase and MatchSubstring
NAME, DESCENDANTS, IGNORE_CASE, SUBSTRING = 30005, 4, 1, 2


def _menus(hwnd: int) -> list:
    """Open menus and lists are windows of their own without a title for Windows, of the same
    program.
    """
    pid = pid_of(hwnd)
    return [
        window.hwnd
        for window in w.all_windows(untitled=True)
        if window.hwnd != hwnd
        and not window.title
        and not window.minimized
        and pid_of(window.hwnd) == pid
    ]


def search(name: str, at_most: int = 60, only_in: Sequence[int] = ()) -> list[Element] | None:
    """What has or contains this name in the front window and its open menus.

    Windows searches itself (FindAll), which is much faster than fetching every element one by one.
    beside: in these windows instead. None: it did not work.
    """
    hwnd = w.user32.GetForegroundWindow()
    if not name or hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return []
    try:
        auto, service, toggles = _auto(), _service(), bool(toggle_of(name))
        out: list[Element] = []
        condition = service.CreatePropertyConditionEx(NAME, name, IGNORE_CASE | SUBSTRING)
        # Claude writes "Schliessen", Windows "Schließen"
        for other_spelling in {name.replace("ss", "ß"), name.replace("ß", "ss")} - {name}:
            condition = service.CreateOrCondition(
                condition,
                service.CreatePropertyConditionEx(NAME, other_spelling, IGNORE_CASE | SUBSTRING),
            )
        for handle in only_in or [*_menus(hwnd), hwnd]:
            root = auto.ControlFromHandle(handle)
            if root is None or not (found := root.Element.FindAll(DESCENDANTS, condition)):
                continue
            for i in range(min(found.Length, at_most)):
                try:
                    element = found.GetElement(i)
                    rect = element.CurrentBoundingRectangle
                    out.append(
                        Element(
                            CONTROL_TYPES.get(element.CurrentControlType, ""),
                            element.CurrentName or "",
                            (rect.left + rect.right) // 2,
                            (rect.top + rect.bottom) // 2,
                            (rect.left, rect.top, rect.right, rect.bottom),
                            bool(element.CurrentIsEnabled),
                            not element.CurrentIsOffscreen
                            and rect.right > rect.left
                            and rect.bottom > rect.top,
                            # is it muted already? Only for "Mute" and the like,
                            # otherwise it would cost every click time
                            toggle=_toggle(element.GetCurrentPropertyValue)
                            if toggles and len(out) < 8
                            else None,
                        )
                    )
                except Exception:
                    continue  # gone meanwhile
        return out
    except Exception:
        return None


# -- everything at once, with what Windows knows besides the name (buttons.py); if it does not
# work, None
CLICKABLE = (
    50000,
    50002,
    50003,
    50004,
    50005,
    50007,
    50011,
    50013,
    50015,
    50019,
    50024,
    50030,
    50031,
)
CLICKABLE_ROLES = frozenset(CONTROL_TYPES[type_id] for type_id in CLICKABLE)
# only if a click triggers something there; without a name only up to SMALL pixels of area,
# otherwise it is half the page
PERHAPS = frozenset({"image", "custom", "group"})
SMALL = 40_000
AREAS = (50008, 50009, 50018, 50021, 50023, 50026, 50033)
NAMED_AREAS = frozenset(CONTROL_TYPES[type_id] for type_id in AREAS)
(
    RECT,
    ENABLED,
    OFF_SCREEN,
    AUTOMATION_ID,
    CLASS_NAME,
    HELP_TEXT,
    ACCELERATOR,
    ACCESS_KEY,
    FRAMEWORK,
    INVOKABLE,
) = 30001, 30010, 30022, 30011, 30012, 30013, 30006, 30007, 30024, 30031
TOGGLEABLE, TOGGLE_STATE, SELECTABLE, IS_SELECTED, DESCRIPTION, OLD_DESCRIPTION = (
    30041,
    30086,
    30036,
    30079,
    30159,
    30094,
)
VALUE = 30045  # what is in a field
MAX_ENTRIES = 60  # so many conversations of the list are compared with what is at the top
SURVEY_S, MAX_SURVEY = 1.5, 1500  # this long it waits for it at most; so many elements are read
ASK_AGAIN_S = 0.12  # this long it asks again at a spot where Chromium first only names an area
# and if it stays like that, for this long not again: one action looks there several times
EMPTY_S = 0.8
_empty_here: list = []  # [(window, x, y), when]
# this long a program made of web parts builds at most at the spot under the mouse, only at the
# first click into a window
WAKE_UP_S = 0.35
FEW, GROW_S = 6, 1.0  # if such a program names fewer than this, its tree is not there yet
_awake: dict[int, float] = {}  # windows that have been asked once already, and since when
# hardly anything came here even after waiting (Spotify only names its window): do not wait a second
# time
_thin: set[int] = set()
_running: dict[str, threading.Thread] = {}


def _service() -> Any:
    from uiautomation.uiautomation import _AutomationClient

    return _AutomationClient.instance().IUIAutomation


def _help_text(read: Callable[[int], Any]) -> str:
    """Help text, otherwise description.

    read: reads a property by its number; what this Windows does not know is simply missing.
    """
    for number in (HELP_TEXT, DESCRIPTION, OLD_DESCRIPTION):
        try:
            text = " ".join(str(read(number) or "").split())
        except Exception:
            continue
        if has_word(text):
            return text[:200]
    return ""


def _toggle(read: Callable[[int], Any]) -> bool | None:
    """First ask whether it is a toggle at all: otherwise Windows reports a value all the same."""
    try:
        return {0: False, 1: True}.get(read(TOGGLE_STATE)) if read(TOGGLEABLE) else None
    except Exception:
        return None


def _is_hollow(control: Any) -> bool:
    """A wrapper without a name: at the first question a program made of web parts often names no
    more than that.
    """
    return type_of(control) in ("group", "custom", "document", "pane", "") and not has_word(
        control.Name
    )


def _was_asleep(control: Any, hwnd: int) -> bool:
    """Was this window just asked for the first time, and does it only name a wrapper because of
    that?

    Only once per window: afterwards a wrapper means that there is really nothing there, and every
    click would hang otherwise.
    """
    if hwnd in _awake and time.perf_counter() - _awake[hwnd] > WAKE_UP_S:
        return False
    _remember_awake(hwnd)
    try:
        return _is_hollow(control) and (control.FrameworkId or "") == "Chrome"
    except Exception:  # only for the second look: the first one counts all the same
        return False


def _remember_awake(hwnd: int) -> None:
    if len(_awake) > 300:
        _awake.clear()
    _awake.setdefault(hwnd, time.perf_counter())


def _class_of(hwnd: int) -> str:
    buffer = w.ctypes.create_unicode_buffer(128)
    w.user32.GetClassNameW(w.ctypes.c_void_p(hwnd), buffer, 128)
    return buffer.value


def _web_windows(hwnd: int) -> list:
    """The windows inside the window that hold a Chromium (WhatsApp, new Teams).

    From outside Windows sometimes only names the wrapper there.
    """
    out = []

    def one_window(handle: int, _: int) -> Any:
        if _class_of(handle).startswith(("Chrome_WidgetWin", "Chrome_RenderWidget")):
            out.append(handle)
        return 1

    try:
        w.user32.EnumChildWindows(w.ctypes.c_void_p(hwnd), w.ENUM(one_window), 0)
    except Exception:
        return []
    return out[:4]


def _is_web_based(hwnd: int) -> bool:
    try:
        return _class_of(hwnd).startswith("Chrome_WidgetWin") or bool(_web_windows(hwnd))
    except Exception:
        return False


def wake() -> None:
    """Ask programs made of web parts early for their buttons, in a thread of its own.

    Discord, WhatsApp, Slack and every browser only name them after somebody has asked. So this
    happens while the user is still speaking, and right after Morph has brought a window to the
    front. Once per window; returns at once and never raises.
    """
    try:
        hwnd = w.user32.GetForegroundWindow()
        if (
            not hwnd
            or hwnd in _awake
            or hwnd in OWN_HWNDS
            or pid_of(hwnd) in APP_PIDS | OWN_PIDS
            or not _is_web_based(hwnd)
        ):
            return
        _remember_awake(hwnd)

        def question() -> Any:
            try:
                # this name does not exist: it goes through everything once and brings nothing along
                condition = _service_in_thread().CreatePropertyCondition(NAME, "\ue000")
                for handle in (hwnd, *_web_windows(hwnd)):
                    if (control := _auto().ControlFromHandle(handle)) is not None:
                        control.Element.FindFirst(DESCENDANTS, condition)
            except Exception:
                pass

        threading.Thread(target=question, daemon=True, name="wecken").start()
    except Exception:
        pass


def _service_in_thread() -> Any:
    _auto()  # COM has to be initialised in every thread
    return _service()


def with_deadline(what: str, action: Callable[[], Any], deadline_s: float) -> Any:
    """Run this in a thread of its own: a call into somebody else's program cannot be cancelled.

    None if it did not work or takes too long; if one is still hanging, no second one is added.
    """
    if (old := _running.get(what)) is not None and old.is_alive():
        return None
    box: list = []

    def run() -> Any:
        with contextlib.suppress(Exception):
            box.append(action())

    thread = _running[what] = threading.Thread(target=run, daemon=True, name=what)
    thread.start()
    thread.join(deadline_s)
    return box[0] if box else None


def typed_file_name(deadline_s: float = 0.5) -> str:
    """What is written under "File name" in the front window before a click on "Save"; "": Windows
    does not say it.
    """

    def read() -> str:
        auto, service = _auto(), _service()
        condition = service.CreateOrCondition(
            *(
                service.CreatePropertyConditionEx(NAME, label, IGNORE_CASE | SUBSTRING)
                for label in ("Dateiname", "File name")
            )
        )
        found = auto.ControlFromHandle(_front()).Element.FindAll(DESCENDANTS, condition)
        return next(
            (
                str(value)
                for i in range(found.Length)
                if CONTROL_TYPES.get((element := found.GetElement(i)).CurrentControlType, "")
                in ("edit", "combobox")
                and (value := element.GetCurrentPropertyValue(VALUE))
            ),
            "",
        )

    return with_deadline("dateiname", read, deadline_s) or ""


def _condition(service: Any) -> Any:
    """Everything that can be used, and named areas: the group comes from them."""

    def of_type(control_type: int) -> Any:
        return service.CreatePropertyCondition(30003, control_type)

    def any_of(conditions: Iterable[Any]) -> Any:
        return functools.reduce(service.CreateOrCondition, conditions)

    areas = service.CreateAndCondition(
        any_of([of_type(control_type) for control_type in AREAS]),
        service.CreateNotCondition(service.CreatePropertyCondition(NAME, "")),
    )
    return service.CreateOrCondition(
        any_of(
            [of_type(control_type) for control_type in CLICKABLE]
            + [service.CreatePropertyCondition(INVOKABLE, True)]
        ),
        areas,
    )


def _cache_request(service: Any) -> Any:
    request = service.CreateCacheRequest()
    for number in (
        30003,
        NAME,
        RECT,
        ENABLED,
        OFF_SCREEN,
        AUTOMATION_ID,
        CLASS_NAME,
        HELP_TEXT,
        ACCELERATOR,
        ACCESS_KEY,
        FRAMEWORK,
        INVOKABLE,
        TOGGLEABLE,
        TOGGLE_STATE,
        SELECTABLE,
        IS_SELECTED,
        DESCRIPTION,
        OLD_DESCRIPTION,
    ):
        with contextlib.suppress(Exception):  # an older Windows does not know all of them
            request.AddProperty(number)
    return request


def _element(element: Any, read: Callable[[int], Any]) -> tuple[Element, bool, bool]:
    """(element, made of web parts, does a click trigger something).

    read: reads a property, from the cache or fresh.
    """

    def text(number: int) -> str:
        try:
            return str(read(number) or "")
        except Exception:
            return ""

    rect = element.CachedBoundingRectangle
    role, name = CONTROL_TYPES.get(element.CachedControlType, ""), element.CachedName or ""
    help_text = _help_text(read)
    return (
        Element(
            role,
            name,
            (rect.left + rect.right) // 2,
            (rect.top + rect.bottom) // 2,
            (rect.left, rect.top, rect.right, rect.bottom),
            bool(element.CachedIsEnabled),
            not element.CachedIsOffscreen and rect.right > rect.left and rect.bottom > rect.top,
            help_text if help_text != " ".join(name.split()) else "",
            text(AUTOMATION_ID)[:80],
            text(CLASS_NAME)[:120],
            (text(ACCELERATOR) or text(ACCESS_KEY))[:40],
            _toggle(read),
            bool(text(SELECTABLE) == "True" and text(IS_SELECTED) == "True"),
        ),
        text(FRAMEWORK) == "Chrome",
        text(INVOKABLE) == "True",
    )


def _inventory(hwnd: int) -> tuple[list[Element], bool]:
    """(all elements of this window, is it made of web parts?) in a single call, together with their
    properties.

    Fetched one by one, each would be a trip into the other program.
    """
    auto = _auto()
    service, root = _service(), auto.ControlFromHandle(hwnd)
    if root is None:
        return [], False
    found = root.Element.FindAllBuildCache(
        DESCENDANTS, _condition(service), _cache_request(service)
    )
    out, areas, web, nameless = [], [], False, 0
    for i in range(min(found.Length if found else 0, MAX_SURVEY)):
        try:
            raw = found.GetElement(i)
            element, chrome, invokable = _element(raw, raw.GetCachedPropertyValue)
        except Exception:
            continue  # gone meanwhile
        web = web or chrome
        if element.role not in CLICKABLE_ROLES:
            if has_word(element.name) and element.role in NAMED_AREAS:
                areas.append(element)
            size = (element.rect[2] - element.rect[0]) * (element.rect[3] - element.rect[1])
            if (
                element.role not in PERHAPS
                or not invokable
                or not has_word(element.name)
                and size > SMALL
            ):
                continue
        # Chromium puts the name together from the children itself, others do not
        if (
            element.visible
            and not chrome
            and element.role in ("button", "splitbutton")
            and not has_word(element.name)
            and not element.help_text
            and nameless < 10
        ):
            nameless += 1
            with contextlib.suppress(Exception):
                element = replace(
                    element,
                    help_text=_visible_text(auto.Control.CreateControlFromElement(raw), 12, 0.03)[
                        :80
                    ],
                )
        out.append(element)
    title = normalized(w.title_of(hwnd))
    return [replace(element, group=_group(element, areas, title)) for element in out], web


def _group(element: Element, areas: list[Element], title: str) -> str:
    """The smallest named area that holds this element.

    If it is called like the window, it says nothing.
    """
    left, top, right, bottom = element.rect
    around = [
        area
        for area in areas
        if area.rect[0] <= left
        and area.rect[1] <= top
        and area.rect[2] >= right
        and area.rect[3] >= bottom
        and area.name != element.name
        and normalized(area.name) not in title
    ]
    return (
        min(
            around, key=lambda area: (area.rect[2] - area.rect[0]) * (area.rect[3] - area.rect[1])
        ).name[:80]
        if around
        else ""
    )


def _inner_inventory(hwnd: int) -> tuple[list[Element], int]:
    """(everything usable, in which window it is): for WhatsApp and the like the window inside, if
    the outer one names nothing.
    """
    here, where = _inventory(hwnd)[0], hwnd
    for handle in _web_windows(hwnd) if len(here) < FEW else ():
        try:
            if len(inner := _inventory(handle)[0]) > len(here):
                here, where = inner, handle
        except Exception:
            continue
    return here, where


def _named_exactly(service: Any, names: Iterable[str]) -> Any:
    return functools.reduce(
        service.CreateOrCondition,
        [service.CreatePropertyConditionEx(NAME, name, IGNORE_CASE) for name in names],
    )


def _column(entries: list[Element]) -> list[Element]:
    """The list on the left: the entries that start at the same left edge, one below the other, the
    longest such column.

    The name of the open conversation at the top of the window is beside it and does not belong to
    it.
    """
    columns: dict[int, list[Element]] = {}
    for element in entries:
        columns.setdefault(
            next((x for x in columns if abs(x - element.rect[0]) <= 6), element.rect[0]), []
        ).append(element)
    if not columns or len(column := max(columns.values(), key=len)) < 2:
        return []
    left, right = (
        min(element.rect[0] for element in column),
        max(element.rect[2] for element in column),
    )
    return [
        element
        for element in entries
        if min(element.rect[2], right) - max(element.rect[0], left)
        > (element.rect[2] - element.rect[0]) // 2
    ]


def open_chat(deadline_s: float = SURVEY_S) -> dict | None:
    """With whom is a chat open here right now (recipient.py)?

    {"liste": [(name, selected?)] left of the text field, "oben": which of these names are at the
    top of the window once more, "an": what is in the field "To" of a mail}. None: it did not work.
    """
    from ..language.recipient import ENTRY_ROLES, TO_FIELD, short_name

    hwnd = _front()
    if hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return None

    def read() -> dict:
        auto = _auto()
        service, (everything, where) = _service(), _inner_inventory(hwnd)
        root = auto.ControlFromHandle(where)
        out: dict[str, list] = {"liste": [], "oben": [], "an": []}
        if root is None:
            return out
        found = root.Element.FindAll(DESCENDANTS, _named_exactly(service, TO_FIELD))
        for i in range(min(found.Length if found else 0, 8)):
            if value := " ".join(
                str(found.GetElement(i).GetCurrentPropertyValue(VALUE) or "").split()
            ):
                out["an"].append(value[:200])
        window_rect = root.BoundingRectangle
        fields = [
            element
            for element in everything
            if element.role == "edit"
            and element.visible
            and element.y > (window_rect.top + window_rect.bottom) // 2
        ]
        if not fields:
            return out
        field = max(fields, key=lambda element: element.y)
        entries = _column(
            [
                element
                for element in everything
                if element.visible
                and element.role in ENTRY_ROLES
                and has_word(element.name)
                and element.rect[2] <= field.rect[0] + 8
            ]
        )[:MAX_ENTRIES]
        if not entries:
            return out
        out["liste"] = [
            (" ".join(element.name.split())[:200], element.selected) for element in entries
        ]
        list_right, top_limit = (
            max(element.rect[2] for element in entries),
            window_rect.top + (window_rect.bottom - window_rect.top) // 4,
        )
        names = list(
            dict.fromkeys(
                name
                for element in entries
                for name in (" ".join(element.name.split()), short_name(element.name))
                if name
            )
        )
        found = root.Element.FindAll(DESCENDANTS, _named_exactly(service, names))
        for i in range(min(found.Length if found else 0, 200)):
            try:
                element = found.GetElement(i)
                rect = element.CurrentBoundingRectangle
                if (
                    not element.CurrentIsOffscreen
                    and rect.right > rect.left
                    and rect.left >= list_right - 8
                    and (rect.top + rect.bottom) // 2 < top_limit
                ):
                    out["oben"].append(" ".join((element.CurrentName or "").split()))
            except Exception:
                continue  # gone meanwhile
        return out

    return with_deadline("unterhaltung", read, deadline_s)


def survey(deadline_s: float = SURVEY_S) -> list[Element] | None:
    """Everything usable in the front window and its open menus (those first), also what is greyed
    out or scrolled away.

    None: it did not work or took too long.
    """
    hwnd = _front()
    if hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return []

    def everything() -> list[Element]:
        deadline = time.perf_counter() + GROW_S
        menus = [element for handle in _menus(hwnd) for element in _inventory(handle)[0]]
        while True:
            here, web = _inventory(hwnd)
            _remember_awake(hwnd)
            if len(here) >= FEW or not (web or _is_web_based(hwnd)):
                return menus + here
            for handle in _web_windows(hwnd):  # the wrapper names nothing: ask its inside itself
                try:
                    if len(inner := _inventory(handle)[0]) > len(here):
                        here = inner
                except Exception:
                    continue
            if len(here) >= FEW or hwnd in _thin or time.perf_counter() > deadline:
                if len(here) < FEW:
                    _thin.add(hwnd)
                return menus + here
            time.sleep(0.2)

    return with_deadline("umschau", everything, max(deadline_s, 0.1))


def texts(beside: Sequence[int] = (), deadline_s: float = 0.8) -> list[str] | None:
    """What can be read right now in the front window and in those beside it, each label once.

    sequence.py uses it to see whether the same thing is there in other words, or whether nothing
    more comes. None: it did not work.
    """
    hwnd = _front()
    if hwnd in OWN_HWNDS or pid_of(hwnd) in APP_PIDS | OWN_PIDS:
        return None

    def read() -> list[str]:
        auto = _auto()
        service = _service()
        out: dict[str, None] = {}  # in order, each one once
        request = service.CreateCacheRequest()
        for number in (NAME, OFF_SCREEN):
            request.AddProperty(number)
        condition = service.CreateNotCondition(service.CreatePropertyCondition(NAME, ""))
        for handle in [*_menus(hwnd), hwnd, *beside]:
            root = auto.ControlFromHandle(handle)
            if root is None or not (
                found := root.Element.FindAllBuildCache(DESCENDANTS, condition, request)
            ):
                continue
            for i in range(min(found.Length, MAX_SURVEY)):
                try:
                    element = found.GetElement(i)
                    if not element.CachedIsOffscreen and (
                        name := " ".join((element.CachedName or "").split())
                    ):
                        out.setdefault(name[:300])
                except Exception:
                    continue
        return list(out)

    return with_deadline("texte", read, deadline_s)


def button_at(x: int, y: int) -> Element | None:
    """The button at this spot, freshly read: has it been toggled after the click?

    Costs only a few calls.
    """
    try:
        control = _usable(_at(x, y, w.root(w.user32.WindowFromPoint(w.POINT(x, y)))))
        if control is None:
            return None
        rect, read = control.BoundingRectangle, control.Element.GetCurrentPropertyValue
        return Element(
            type_of(control),
            control.Name or "",
            (rect.left + rect.right) // 2,
            (rect.top + rect.bottom) // 2,
            (rect.left, rect.top, rect.right, rect.bottom),
            help_text=_help_text(read),
            toggle=_toggle(read),
        )
    except Exception:
        return None


def field_text() -> str | None:
    """What is in the field with the cursor; None if Windows does not say.

    Password and payment card fields are never read.
    """
    target, control = _focus(w.user32.GetForegroundWindow())
    if (
        control is None
        or not target.readable
        or target.role not in ("edit", "combobox", "document")
        or is_protected(target)
    ):
        return None
    try:
        return str(control.GetValuePattern().Value or "")[:20000]
    except Exception:
        return None
