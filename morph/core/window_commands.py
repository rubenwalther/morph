"""Fixed commands that arrange windows or choose the screen to work on."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from ..common import configuration
from ..common.texts import TEXTS, T, translate
from ..desktop import screens
from .console import say, shown_name

if TYPE_CHECKING:
    from ..language.understanding import Command


class WindowCommands:
    """Arranges windows without Claude."""

    def _arrange_two(self, command: Command) -> bool:
        """Fixed command "Chrome left and Notepad right": both on ONE screen, half each.

        On the work screen, otherwise on the one under the mouse. If a window is missing, Morph
        opens the program and waits at most 6 s; if it does not find it then, Claude takes over.
        Always says what happened.
        """
        from ..desktop import window_layouts as arranging

        windows = []
        for name in command.parts:
            window = self.hands.find_window(name)
            if window is None and self.apps.find(name):
                self.apps.launch(name)
                for _ in range(30):  # until the window is there, at most 6 seconds
                    if self.stop.is_set():
                        self.reply(T("angehalten"))
                        return True
                    time.sleep(0.2)
                    if window := self.hands.find_window(name):
                        break
            if window is None:
                self.reply(T("anordnen.weg", name=shown_name(name)))
                return False
            windows.append(window)
        self.hand.release()
        monitors = self.hands.monitors()
        screen = self.tools.fixed_screen(monitors)
        if screen is None:
            screen = arranging.screen_of(monitors, *self.hand.cursor())
        self.tools.arrange_windows(windows, "nebeneinander", screen, monitors)
        self.reply(
            T(
                "anordnen.fertig",
                links=shown_name(command.parts[0]),
                rechts=shown_name(command.parts[1]),
            )
        )
        return True

    def work_screen(self, choice: str) -> str:
        """Fixed command "Work on the left screen" (also in the menu of the app), remembered in
        [augen] bildschirm.

        Images, stage, new windows and arranging then happen on this screen; "maus" as before. The
        stage changes at once. What is remembered and said is its real name: if "the right one" is
        above the other, it is the upper one.
        """
        from ..desktop import window_layouts as arranging

        monitors = (
            getattr(self.hands, "monitors", lambda: [])()
            if choice not in ("maus", "haupt") and not choice.isdigit()
            else []
        )
        if len(monitors) > 1:
            if (number := arranging.by_name(monitors, choice, self.hand.cursor())) is None:
                return self.tools.no_such_screen()
            choice = (
                name
                if (name := arranging.screen_names(monitors)[number])
                in configuration.SCREEN_CHOICES
                else str(number)
            )
        self.tools.home = None
        self.tools.stays_away_no_longer()
        self.tools._last_place = None
        section = self.config.values.get("augen")
        if not isinstance(section, dict):
            section = self.config.values["augen"] = {}
        section["bildschirm"] = choice
        configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "augen", "bildschirm", choice
        )
        self.log.write("einstellung", art="arbeitsschirm", wert=choice)
        if not self.is_busy():
            try:
                self.report_screen()
            # otherwise the stage comes with the next task
            except Exception as error:  # noqa: BLE001
                self.log.write("fehler", name="arbeitsschirm", grund=repr(error)[:200])
        if f"schirm.{choice}" in TEXTS:
            return T(f"schirm.{choice}")
        return (
            T(
                "schirm.jetzt",
                wo=screens.on_screen(
                    arranging.screen_names(monitors)[int(choice)]
                    if choice.isdigit() and monitors
                    else choice
                ),
            )
            if monitors
            else T("schirm.maus")
        )

    def _arrange(self, command: Command) -> bool:
        """Fixed command "Arrange the Chrome windows side by side", "Tile all windows on the left
        screen", "Arrange the helpers".

        If nothing fitting is found, Claude tries.
        """
        from ..desktop import window_layouts as arranging
        from ..safety.gatekeeper import why_blocked

        layout, screen_word, *names = command.parts
        self.hand.release()
        monitors = self.hands.monitors()
        mouse = self.hand.cursor()
        screen = arranging.screen_by_word(monitors, screen_word, mouse) if screen_word else None
        if screen is None and arranging.position_words(screen_word):  # none stands here like that
            self.reply(self.tools.no_such_screen())
            return True
        all_windows = [
            window
            for window in self.hands.all_windows()
            if not why_blocked(window.process, window.title, self.config.rules)
        ]
        if names == ["helfer"]:
            hwnds = (
                set(getattr(self._swarm_leader, "window_handles", lambda: [])())
                if self._swarm_leader
                else set()
            )
            windows = [window for window in all_windows if window.hwnd in hwnds]
            if not windows:
                self.reply(T("schwarm.keine_fenster"))
                return True
            if screen is None:
                # a work screen is chosen: there, as when the helpers start
                screen = self.tools.fixed_screen(monitors)
            screen = arranging.other_screen(monitors, *mouse) if screen is None else screen
        else:
            if screen is None and not names:
                screen = self.tools.fixed_screen(monitors)  # a work screen is chosen: there
            if screen is None and not names:
                # "all windows": those on the screen the user is on right now
                screen = arranging.screen_of(monitors, *mouse)
            windows = arranging.choose(all_windows, names, monitors, screen)
        if not windows:
            return False
        self._fixed_line = True
        say(
            T(
                "kon.fest",
                satz=translate(self.tools.arrange_windows(windows, layout, screen, monitors)),
            )
        )
        self.bubble(
            T(
                "blase.angeordnet",
                n=len(windows),
                art=T(f"ordnen.{layout}") if f"ordnen.{layout}" in TEXTS else layout,
            )
        )
        return True
