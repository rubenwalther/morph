"""The real hands: everything the tools may do on this PC, gathered in one object.

The tools only know this object, never Windows itself. In the tests, a stand-in with the same names
takes its place.
"""

from __future__ import annotations

import subprocess
import webbrowser
from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING

from ..desktop import clipboard, images, uia, uia_scroll, uia_text, windows
from ..overlay import sticky_marks
from ..safety.gatekeeper import why_blocked

if TYPE_CHECKING:
    from ..common.configuration import Config
    from ..desktop.apps import AppDirectory
    from ..desktop.windows import Hand, Window

    Box = tuple[int, int, int, int]

# a window smaller than this is a popup or a leftover, not something one works in
MIN_WIDTH, MIN_HEIGHT = 40, 30


class RealHands:
    """Mouse and keyboard (windows.Hand) plus what Windows says about elements, text and programs.

    own_pids: the processes of Morph itself, asked fresh every time. Their windows are never listed.
    """

    def __init__(
        self, hand: Hand, apps: AppDirectory, config: Config, own_pids: Callable[[], set[int]]
    ) -> None:
        self._rules, self._own_pids = config.rules, own_pids
        self._connect_input(hand)
        self._connect_reading()
        self._connect_clipboard()
        # what marks stick to and what the guided mode sees
        self.world = sticky_marks.WindowWorld(
            windows, uia, windows.POLL_CODES.get(config["tasten"]["stopp"], 19)
        )
        self.launch = apps.launch
        # for the gatekeeper: does this name belong to exactly one program on this PC, and if it is
        # a saved page, which address?
        self.installed_target, self.find_target = apps.installed_target, apps.find

    def _connect_input(self, hand: Hand) -> None:
        """Mouse and keyboard."""
        self.cursor, self.release = hand.cursor, hand.release
        self.wait_until_key_is_up = hand.wait_until_key_is_up
        # countdown and every action: a movement of the mouse from now on means "the user has it"
        self.taken_over, self.remember_mouse = hand.taken_over, hand.remember_mouse
        # before every action: if the user is working with mouse or keyboard right now, Morph waits
        self.moved_ago, self.used_ago, self.acted_ago = (
            hand.moved_ago,
            hand.used_ago,
            hand.acted_ago,
        )
        self.move, self.click, self.drag, self.scroll = (
            hand.move,
            hand.click,
            hand.drag,
            hand.scroll,
        )
        self.type_text, self.key, self.hold = hand.type_text, hand.press, hand.hold

    def _connect_reading(self) -> None:
        """What Windows says about elements, text, pages and windows."""
        self.target_at, self.target_in_focus, self.front_target = (
            uia.target_at,
            uia.target_in_focus,
            uia.front_target,
        )
        self.elements, self.selected_text = uia.elements, uia.selected_text
        # sequence.py: targets by their name, and is it right afterwards?
        self.search, self.field_text = uia.search, uia.field_text
        # buttons that have another name or none at all (buttons.py)
        self.survey, self.button_at, self.wake = uia.survey, uia.button_at, uia.wake
        # is what was typed still there where Morph wants to click?
        self.field_trace, self.drafts = uia.field_trace, uia.drafts
        # and is it the same page at all (pages.py)?
        self.page_at, self.front_page = uia.page_at, uia.front_page
        # is there anything in the chat that a click could send?
        self.has_draft = uia.has_draft
        # is the click near the text field; where is the cursor if Windows only names an area?
        self.near_field, self.inner_focus = uia.near_field, uia.inner_focus
        # which page is it really that calls itself "Claude" in its title?
        self.front_address = uia.front_address
        # what is in the search of Windows and what Enter starts there
        self.read_start_menu = uia.read_start_menu
        # the whole text of the front window (tool dokument)
        self.window_text, self.front_scale = uia_text.read_window, windows.front_scale
        # find a place in it, scroll there and back afterwards (pointing.py)
        self.scroll_view = uia_scroll.ScrollView
        # which PDF is open in the browser (papers.py)
        self.full_address = uia_text.address
        # mark a place in it to change exactly that (text_changes.py), or only in the field with the
        # cursor: a word in the editor, in a chat, in a mail
        self.select_text = uia_text.select_text
        self.whole_field, self.select_in_field = uia_text.read_field, uia_text.select_in_field
        # with whom the chat is open (recipient.py); what can be read right now (sequence.py)
        self.open_chat, self.texts = uia.open_chat, uia.texts
        # what is in the front terminal: is it waiting for a command?
        self.terminal = uia.terminal
        # if the front window is in a menu, no letter arrives there
        self.close_menu = windows.close_menu
        # what "Save" calls the file
        self.typed_file_name = uia.typed_file_name
        # where the user is typing: no board goes there. The second one is so fast that Aurora can
        # go along while typing (busy_sign.py)
        self.writing_spot, self.text_cursor = uia.writing_spot, windows.text_cursor
        # tool ordne and fixed command "Arrange the windows ...": real pixels
        self.monitors = windows.monitors
        # what is running already and shows no window right now
        self.hidden_windows = windows.hidden_windows

    def _connect_clipboard(self) -> None:
        # bild_einfuegen
        self.render_image, self.put_image_on_clipboard = images.render, images.put_on_clipboard
        # insert text through the clipboard instead of typing it (tool type, from [gehirn]
        # einfuegen_ab characters on)
        self.read_clipboard, self.set_clipboard = clipboard.read, clipboard.set_text
        self.clear_clipboard, self.clipboard_number = clipboard.clear, clipboard.sequence_number
        # put text with HTML or RTF back
        self.set_rich_clipboard = clipboard.set_rich_text

    # -- folders and files in the Explorer --------------------------------------------------------
    @staticmethod
    def folder_at(x: int, y: int) -> str:
        return windows.explorer_path(
            windows.root(windows.user32.WindowFromPoint(windows.POINT(x, y)))
        )

    @staticmethod
    def front_folder() -> str:
        """Where Ctrl+V puts something."""
        return windows.explorer_path(windows.user32.GetForegroundWindow())

    @staticmethod
    def selection() -> tuple[str, ...]:
        """What Delete would hit in the Explorer."""
        return windows.explorer_selection(windows.user32.GetForegroundWindow())

    # -- windows ----------------------------------------------------------------------------------
    def all_windows(self) -> list[Window]:
        """Every window with a title except those of Morph and its app."""
        return [
            window
            for window in windows.all_windows(self._own_pids() | uia.APP_PIDS)
            if window.hwnd not in uia.OWN_HWNDS
        ]

    def find_window(self, part: str) -> Window | None:
        """The first window whose title or program contains this; never a blocked one."""
        text_low = part.lower()
        for window in self.all_windows():
            if text_low not in window.title.lower() and text_low not in window.process.lower():
                continue
            if not why_blocked(window.process, window.title, self._rules):
                return window
        return None

    @staticmethod
    def place_window(window: Window, place: str) -> None:
        if not windows.place_window(window.hwnd, place):
            raise OSError("Windows hat das Fenster nicht bewegt")

    @staticmethod
    def is_maximised(window: Window) -> bool:
        """For workspace.py: what was maximised is maximised again."""
        return bool(windows.user32.IsZoomed(window.hwnd))

    @staticmethod
    def set_rect(window: Window, target: Box) -> Box:
        return windows.set_rect(window.hwnd, *target)

    @staticmethod
    def move_to_screen(window: Window, area: Box) -> None:
        """Put it on the work screen: new and fetched windows go there."""
        if not windows.move_to_monitor(window.hwnd, area):
            raise OSError("Windows hat das Fenster nicht bewegt")

    @staticmethod
    def front_centre() -> tuple[int, int] | None:
        frame = windows.visible_frame(windows.user32.GetForegroundWindow())
        if frame.right <= frame.left:
            return None
        return (frame.left + frame.right) // 2, (frame.top + frame.bottom) // 2

    @staticmethod
    def front_handle() -> int:
        return int(windows.user32.GetForegroundWindow())

    def working_window(
        self, point: Sequence[int] | None = None
    ) -> tuple[int, int, int, int, int] | None:
        """The window under the point of the last action, or the front one: (hwnd, left, top, right,
        bottom).

        The visible frame in real pixels. None for its own windows, the app, blocked and minimised
        ones, the desktop and popups without a title.
        """
        hwnd = (
            windows.root(windows.user32.WindowFromPoint(windows.POINT(*point)))
            if point
            else windows.user32.GetForegroundWindow()
        )
        if hwnd in uia.OWN_HWNDS or uia.pid_of(hwnd) in (uia.OWN_PIDS | uia.APP_PIDS):
            return None
        title = self._shown_title(hwnd)
        if not title or why_blocked(windows.process_of(hwnd), title, self._rules):
            return None
        return self._frame(hwnd)

    def foremost(self) -> tuple[int, int, int, int, int] | None:
        """(hwnd, left, top, right, bottom) of the front window, also of a blocked one and of the
        app.

        For the focus only its place matters. None on the desktop, in the start menu and for menus
        without a title.
        """
        hwnd = windows.user32.GetForegroundWindow()
        if uia.pid_of(hwnd) in uia.OWN_PIDS or not self._shown_title(hwnd):
            return None
        return self._frame(hwnd)

    @staticmethod
    def _shown_title(hwnd: int) -> str:
        """The title of a window one can work in; empty for the desktop and minimised ones."""
        if not hwnd:
            return ""
        title = windows.title_of(hwnd)
        return "" if title == "Program Manager" or windows.user32.IsIconic(hwnd) else title

    @staticmethod
    def _frame(hwnd: int) -> tuple[int, int, int, int, int] | None:
        frame = windows.visible_frame(hwnd)
        if frame.right - frame.left <= MIN_WIDTH or frame.bottom - frame.top <= MIN_HEIGHT:
            return None
        return int(hwnd), frame.left, frame.top, frame.right, frame.bottom

    @staticmethod
    def bring_back(hwnd: int | None) -> None:
        if hwnd and windows.user32.GetForegroundWindow() != hwnd:
            windows.bring_to_front(hwnd)

    # -- pages ------------------------------------------------------------------------------------
    @staticmethod
    def open_page(url: str) -> None:
        webbrowser.open(url)

    @staticmethod
    def open_in_browser(window: Window, url: str, new_window: bool) -> bool:
        """Open the page in the browser of this window.

        As a new window (--new-window, Chrome, Edge, Brave, Firefox) or as a tab in the window of
        this browser that was used last. False if the path of the browser is missing.
        """
        exe = windows.program_path(window.hwnd)
        if not exe.lower().endswith(".exe"):
            return False
        subprocess.Popen([exe, *(["--new-window"] if new_window else []), url], close_fds=True)
        return True
