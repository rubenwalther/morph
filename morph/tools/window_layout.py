"""Which window lies where: arranging them, and the screen chosen for the work."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..common.configuration import OWN_PROGRAMS
from ..common.deeds import one_line
from ..safety.gatekeeper import Target, why_blocked
from .errors import WrongInput
from .results import Answer, image_block

if TYPE_CHECKING:
    from ..desktop.windows import Window


class WindowLayout:
    """Arranges windows and keeps them on the user's working screen."""

    def _w_ordne(self, titel: list, anordnung: str, bildschirm: int | None = None) -> Answer:
        from ..desktop import window_layouts

        monitors = self.hands.monitors()
        if bildschirm is not None and not 0 <= bildschirm < len(monitors):
            raise WrongInput(f"Es gibt {len(monitors)} Bildschirm(e), Nummern ab 0")
        all_windows = [
            window
            for window in self.hands.all_windows()
            if not why_blocked(window.process, window.title, self.rules)
        ]
        if (
            bildschirm is None
            and (not titel or [title.strip().lower() for title in titel] in (["alle"], ["*"]))
            and self.view is not None
        ):
            bildschirm = window_layouts.screen_of(
                monitors,
                self.view.left + self.view.width / 2,
                self.view.top + self.view.height / 2,
            )
        chosen = window_layouts.choose(all_windows, titel, monitors, bildschirm)
        if not chosen:
            raise WrongInput(
                f"Kein offenes Fenster passt zu {titel or 'alle'}. Offen: {self._window_text()}"
            )
        return self.arrange_windows(chosen, anordnung, bildschirm, monitors), True

    def arrange_windows(
        self, windows: list, layout: str, screen: int | None, monitors: list[dict]
    ) -> str:
        """Put the windows on the work area of a screen, in real pixels.

        For the tool `ordne` and the fixed command. Without a screen: the one on which the first
        window lies. The first window is on top afterwards.
        """
        from ..desktop import window_layouts

        if not monitors:
            raise WrongInput("Windows nennt keine Bildschirme")
        if screen is None:
            screen = self.fixed_screen(monitors)  # a work screen is chosen: there
        if screen is None:
            # for Windows, minimised windows lie far out to the left (-32000)
            first = next(
                (window for window in windows if not getattr(window, "minimized", False)), None
            )
            screen = (
                window_layouts.screen_of(monitors, *window_layouts.middle_of(first))
                if first is not None
                else window_layouts.main_screen(monitors)
            )
        # before the first step: a blocked window stops everything, nothing is left half arranged
        for window in windows:
            self._gate(
                "ordne",
                {"anordnung": layout},
                lambda window=window: Target(window.process, window.title),
                "Anordnen",
            )
        self.hands.wait_until_key_is_up()
        aims = window_layouts.places(len(windows), monitors[screen]["arbeit"], layout)
        names = []
        # the first one last: then it is on top
        for window, aim in reversed(list(zip(windows, aims, strict=False))):
            self.raise_if_interrupted()
            actual = self.hands.set_rect(window, aim)
            self.log.write(
                "ordne",
                prozess=window.process,
                soll=list(aim),
                ist=list(actual) if actual else None,
            )
            names.append(window.title[:50] or window.process)
        which = (str(screen), window_layouts.screen_names(monitors)[screen])
        text = (
            f"OK: {len(windows)} Fenster {layout} auf Bildschirm {' '.join(filter(None, which))}: "
            + "; ".join(reversed(names))
        )
        left, top, right, bottom = monitors[screen]["arbeit"]
        if hasattr(self.eyes, "switch_to") and self.eyes.switch_to(
            (left + right) // 2, (top + bottom) // 2
        ):
            self.new_image()  # image and stage go where the windows are now
            self.works_on(self.view, moved=True)
            text += " (ich sehe jetzt diesen Bildschirm)"
        return text

    # -- work screen, [augen] bildschirm ----------------------------------------------------------
    # Morph moves a window at most once. If the window then goes somewhere else by itself, Morph
    # goes along (go_along); otherwise figure and window would chase each other. And if the user
    # names a screen in a task, that one counts for the task, not the one from the settings.
    def _fixed_area(self) -> tuple[int, int, int, int] | None:
        return None if self._screen_was_named else getattr(self.eyes, "fixed_area", lambda: None)()

    def go_along(self) -> bool:
        """Follow the window that was fetched in this task, if it has moved to another screen
        meanwhile.

        Some programs go to their remembered place by themselves after the start. Then image and
        figure go there before Morph works on or speaks.
        """
        from ..desktop import window_layouts

        hwnd, remember = self._fetched, getattr(self.hands, "front_handle", None)
        if (
            hwnd is None
            or remember is None
            or remember() != hwnd
            or not hasattr(self.eyes, "switch_to")
        ):
            return False
        window = next(
            (
                window
                for window in self.hands.all_windows()
                if getattr(window, "hwnd", None) == hwnd
            ),
            None,
        )
        if (
            window is None
            or getattr(window, "minimized", False)
            or not self.eyes.switch_to(*window_layouts.middle_of(window))
        ):
            return False
        self._fetched = None
        self.log.write("fenster_sprang", prozess=window.process)
        self.new_image()
        if self._has_been is not None and self.view is not None:
            # without a word: Morph is about to speak anyway
            self._has_been |= {(self.view.left, self.view.top)}
        self.works_on(self.view, moved=True)
        return True

    def fixed_screen(self, monitors: list[dict]) -> int | None:
        """The chosen work screen as an index into `monitors` (windows.monitors); None with "maus".

        By its position (the middle of the screen of the eyes), not by its number: eyes (mss) and
        windows (Windows) count separately.
        """
        from ..desktop import window_layouts

        area = self._fixed_area()
        if area is None or not monitors:
            return None
        left, top, width, height = area
        return window_layouts.screen_of(monitors, left + width / 2, top + height / 2)

    def _screen_is_chosen(self) -> bool:
        """Has the user chosen a work screen? Otherwise what they have open stays where it is."""
        return self._fixed_area() is not None

    def _aim_screen(self, monitors: list[dict]) -> int | None:
        """Where new windows go: an index into `monitors`, None if Windows decides.

        To the chosen work screen, otherwise to the one on which this task began.
        """
        from ..desktop import window_layouts

        if (number := self.fixed_screen(monitors)) is not None:
            return number
        view = (
            self._mapping_of(self._works_on)
            if self._has_been is not None and len(monitors) > 1
            else None
        )
        return (
            window_layouts.screen_of(
                monitors, view.left + view.width / 2, view.top + view.height / 2
            )
            if view is not None
            else None
        )

    def work_screen_text(self) -> str:
        """For Claude in the task: how the screens stand, and whether one is chosen for the work.

        Empty with only one.
        """
        return "\n".join(x for x in (self.screens_text(), self._fixed_text()) if x)

    def _fixed_text(self) -> str:
        if (area := self._fixed_area()) is None:
            return ""
        number = getattr(self.eyes, "number", 0) or 0
        return (
            f"Arbeitsbildschirm: Sie arbeiten nur auf Bildschirm {number} ({area[2]}x{area[3]}). "
            f"Neue Programme und Seiten "
            "legt das Programm dorthin; Seiten immer mit `webseite`, sie kommen in ein eigenes "
            "Browserfenster hier. Browserfenster "
            "und Dokumente auf anderen Bildschirmen holen Sie nicht her, andere Fenster nur, wenn "
            "der Auftrag sie braucht."
        )

    def _to_work_screen(self, window: Window) -> bool:
        """Put a window on the screen Morph works on (_aim_screen) if it is somewhere else. True if
        it was moved.

        Never blocked, minimised or Morph's own windows, and each one at most once.
        """
        from ..desktop import window_layouts

        put = getattr(self.hands, "move_to_screen", None)
        hwnd = getattr(window, "hwnd", None)
        if (
            window is None
            or put is None
            or hwnd in self._already_moved
            or getattr(window, "minimized", False)
            or why_blocked(window.process, window.title, self.rules)
            or window.process.lower() in OWN_PROGRAMS
            or "morph läuft" in window.title.lower()
        ):
            return False
        monitors = self.hands.monitors()
        number = self._aim_screen(monitors)
        if (
            number is None
            or window_layouts.screen_of(monitors, *window_layouts.middle_of(window)) == number
        ):
            return False
        try:
            put(window, monitors[number]["arbeit"])
        except OSError:
            return False
        if hwnd is not None:
            self._already_moved.add(hwnd)
            self._fetched = hwnd
        self.log.write("arbeitsschirm", prozess=window.process, schirm=number)
        return True

    def _stays_put(self, window: Window) -> bool:
        """Does an open window stay where it is because the user is working in it?

        Browsers (all tabs would come along; the tool webseite opens a new window for that) and an
        editor with text (title not "Unbenannt" or "Untitled").
        """
        process, title = window.process.lower(), window.title.strip().lower()
        if process in self.rules.browser:
            return True
        return process == "notepad.exe" and not title.startswith(("unbenannt", "untitled"))

    def _front_to_work_screen(self, old_windows: set | None = None) -> bool:
        """Fetch the front window (after oeffne, webseite, fenster) to the work screen instead of
        following it.

        old_windows: the windows from before the action. Of those, browsers and editors with text
        stay where they are (_stays_put), and if no work screen is chosen, all of them.
        """
        remember = getattr(self.hands, "front_handle", None)
        chosen = self._screen_is_chosen()
        if remember is None or not chosen and old_windows is None:
            return False
        hwnd = remember()
        window = next(
            (
                window
                for window in self.hands.all_windows()
                if getattr(window, "hwnd", None) == hwnd
            ),
            None,
        )
        if window is None or (
            old_windows is not None
            and hwnd in old_windows
            and (not chosen or self._stays_put(window))
        ):
            return False
        return self._to_work_screen(window)

    def _browser_on_work_screen(self, url: str) -> bool:
        """Open a page on the work screen if a browser is open. True if it was opened this way.

        This matters with several screens or a chosen work screen. If a window of the browser is on
        the work screen, the page opens there as a new tab; otherwise in a NEW browser window
        (--new-window), which _follow_front then puts there. The browser on the other screen stays
        where it is with its tabs.
        """
        from ..desktop import window_layouts

        open_page = getattr(self.hands, "open_in_browser", None)
        if open_page is None:
            return False
        monitors = self.hands.monitors()
        number = self._aim_screen(monitors)
        browsers = [
            window
            for window in self.hands.all_windows()
            if window.process.lower() in self.rules.browser
            and not getattr(window, "minimized", False)
            and not why_blocked(window.process, window.title, self.rules)
        ]
        if number is None or not browsers:
            # no browser open: Windows opens a new window, and _follow_front puts it on the work
            # screen
            return False
        here = [
            window
            for window in browsers
            if window_layouts.screen_of(monitors, *window_layouts.middle_of(window)) == number
        ]
        try:
            if here:
                # used last: the new tab goes into this window
                self.hands.place_window(here[0], "vorn")
            self._raise_if_stopped()
            ok = open_page((here or browsers)[0], url, not here)
        except OSError:
            return False
        if ok:
            self.log.write("arbeitsschirm_browser", prozess=browsers[0].process, tab=bool(here))
        return bool(ok)

    def _window_text(self) -> str:
        open_windows = [
            window
            for window in self.hands.all_windows()
            if not why_blocked(window.process, window.title, self.rules)
        ]
        return (
            "; ".join(
                f"{window.process}: {one_line(window.title, 70, quotes=False)}"
                for window in open_windows[:30]
            )
            or "keine"
        )

    def _w_fenster_liste(self) -> Answer:
        return self._window_text(), False

    def _w_bildschirm(self, nummer: int) -> Answer:
        if not 0 <= nummer < self.eyes.count():
            raise WrongInput(f"Es gibt {self.eyes.count()} Bildschirm(e), Nummern ab 0")
        # only looking: the stage stays where it is until something is done there (screens.py)
        return [image_block(self.new_image(nummer))], False
