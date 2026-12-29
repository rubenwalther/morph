"""Opening programs, windows and web pages, and waiting until they are there."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..common.configuration import OWN_PROGRAMS
from ..common.deeds import one_line
from ..safety.gatekeeper import ASK, Target, check, why_blocked
from .errors import CORRECTED, LookFirst, WrongInput
from .results import Answer, image_block

if TYPE_CHECKING:
    from ..desktop.windows import Window

# only a call that Claude had written already comes this quickly, never a new reply
RIGHT_AFTER_S = 1.0
# warte_bis, oeffne and webseite return as soon as it is ready, at the latest after this
WAIT_UNTIL_MAX_S = 8.0
INTERVAL_S = 0.1  # this often Morph looks whether window or page are there
# warte_bis fenster: if nothing happens to the windows for this long, it will probably not come; if
# another new one is in front meanwhile, less is enough
IN_VAIN_S, OTHER_WINDOW_S = 2.5, 1.2
# the title of the browser has to stay the same for this long, then the page counts as loaded
PAGE_STABLE_S = 0.3
# if nothing changes in front at all (the same page again), it counts as there after this
PAGE_NO_SIGN_S = 1.5


class WindowsAndPages:
    """Opens things and waits for them instead of sleeping blindly."""

    # -- own tools --------------------------------------------------------------------------------
    # -- waiting until something is ready, instead of blind seconds -------------------------------
    def _wait(
        self, condition: Callable[[], bool], max_s: float, interval: float = INTERVAL_S
    ) -> bool:
        """Ask for the condition every `interval` seconds, for at most `max_s`.

        A stop ends it at once; the mouse is not needed meanwhile. The time counts as warten_s (not
        as an action), so that the report shows how long Morph waited for windows and pages.
        """
        start = self.clock()
        end = start + max(float(max_s), 0.0)
        try:
            while True:
                self._raise_if_stopped()
                if condition():
                    return True
                if (
                    self._interjection_first
                    and self._running_tool in ("wait", "warte_bis")
                    and self.user.interjection_waits()
                ):
                    raise LookFirst(
                        "Nicht länger gewartet: Der Nutzer berichtigt Sie gerade, es steht unten.",
                        CORRECTED,
                    )
                if self.clock() >= end:
                    return False
                self.sleep(min(interval, max(end - self.clock(), 0.0)) or interval)
        finally:
            self.times["warten_s"] += max(self.clock() - start, 0.0)

    def _is_visible(self, window: Window) -> bool:
        return not getattr(window, "minimized", False) and not why_blocked(
            window.process, window.title, self.rules
        )

    @staticmethod
    def _window_id(window: Window) -> tuple:
        return (getattr(window, "hwnd", None), window.process.lower(), window.title)

    @staticmethod
    def _names_of(name: str) -> set[str]:
        """The name and its siblings in small letters ("Rechner" is also called "Calculator" on
        Windows).
        """
        from ..desktop.apps import GROUPS, normal_name

        key = normal_name(name)
        return {
            word
            for word in ({key} | next((group for group in GROUPS if key in group), set()))
            if len(word) >= 3
        }

    @staticmethod
    def _fits(window: Window, words: set[str]) -> bool:
        shown = f"{window.title} {window.process}".lower()
        return any(word in shown for word in words)

    def _w_oeffne(self, name: str, fertig: bool = False) -> Answer:
        result = self.open_program(name)
        # not just any window that came in front: exactly the wanted one
        front = self.hands.front_target()
        self.succeeded = (
            self._no_task_behind()
            and self._fits(front, self._names_of(name))
            and not why_blocked(front.process, front.title, self.rules)
        )
        return result

    def _no_task_behind(self) -> bool:
        """Is there no long task behind it? That one ends only through `stand`."""
        return not (self.features.long_task is not None and self.features.long_task.is_running)

    def open_program(self, name: str, asked_for: bool = False) -> Answer:
        """Open a program and return as soon as its window is there.

        asked_for: the user said exactly this (fixed command); then the gatekeeper does not ask,
        what is forbidden stays forbidden. A new window with a fitting name counts as well, even if
        Windows leaves it behind (Store apps): Morph then brings it to the front itself. The image
        afterwards comes as after every action.
        """
        page = self._page_to_open(name)
        data = {
            "name": name,
            **({"url": page} if page else {}),
            "ziel": self._program_to_open(name),
        }
        if not (asked_for and check("oeffne", data, Target(title=name), self.rules).kind == ASK):
            self._gate("oeffne", data, lambda: Target(title=name), "Öffnen", page or name)
        self.hands.wait_until_key_is_up()
        self.raise_if_interrupted()  # perhaps they held the key to say "Stop"
        before = self.hands.front_target()
        old_windows = {self._window_id(window) for window in self.hands.all_windows()}
        # work screen: the user's open windows stay, also a Discord that is only next to the clock
        old_handles = {getattr(window, "hwnd", None) for window in self.hands.all_windows()} | (
            self.hands.hidden_windows()
            if hasattr(self.hands, "hidden_windows") and len(self._all_screens()) > 1
            else set()
        )
        words = self._names_of(name)
        self._raise_if_stopped()  # the questions to Windows just now sometimes take a while
        ok, text = self.hands.launch(name)
        if not ok:
            raise WrongInput(text)
        found: dict = {}

        def is_there() -> bool:
            now = self.hands.front_target()
            if (
                now.process not in OWN_PROGRAMS
                and not why_blocked(now.process, now.title, self.rules)
                and (now != before or self._fits(now, words))
            ):
                # another window is in front, or the wanted one was there already
                found["vorn"] = now
                return True
            fresh = [
                window
                for window in self.hands.all_windows()
                if self._window_id(window) not in old_windows
                and self._is_visible(window)
                and self._fits(window, words)
            ]
            if fresh:
                found["neu"] = fresh[0]  # there, but not in front: Windows left it behind
                return True
            return False

        ready = self._wait(is_there, WAIT_UNTIL_MAX_S)
        self._work_target = "vorn"
        if "neu" in found:
            window = found["neu"]
            try:
                self.hands.place_window(window, "vorn")
            except OSError:
                return (
                    f"{text}; das Fenster '{window.title[:80]}' ist offen, kam aber nicht nach "
                    f"vorn. Mit `fenster` nach vorn holen.",
                    True,
                )
            moved = self._follow_front(old_windows=old_handles)
            return f"{text}; vorn ist jetzt: {window.title[:80]}{moved}", True
        if ready:
            moved = self._follow_front(old_windows=old_handles)
            return f"{text}; vorn ist jetzt: {found['vorn'].title[:80]}{moved}", True
        already_open = next(
            (
                window
                for window in self.hands.all_windows()
                if self._is_visible(window) and self._fits(window, words)
            ),
            None,
        )
        if already_open is not None:  # was open already, Windows only did not bring it to the front
            try:
                self.hands.place_window(already_open, "vorn")
                return (
                    f"{text}; war schon offen, vorn ist jetzt: "
                    f"{already_open.title[:80]}{self._follow_front(old_windows=old_handles)}",
                    True,
                )
            except OSError:
                pass
        return (
            f"{text}, aber nach {WAIT_UNTIL_MAX_S:g} s ist kein passendes Fenster zu sehen. Im "
            f"Bild nachsehen oder "
            "`fenster_liste`."
        ), True

    def _program_to_open(self, name: str) -> str:
        """Which program `name` would open (shortcut or AppID), for the gatekeeper; otherwise ""."""
        find = getattr(self.hands, "find_target", None)
        try:
            hit = find(name) if find is not None else None
        except Exception:  # noqa: BLE001 - then nothing is known about it
            hit = None
        return (
            re.split(r"[\\/]", str(hit[1]))[-1]
            if isinstance(hit, tuple) and len(hit) == 2 and hit[0] == "app"
            else ""
        )

    def _page_to_open(self, name: str) -> str:
        """If `name` is a saved page ([seiten]), its address; otherwise empty.

        The gatekeeper checks it like `webseite`.
        """
        find = getattr(self.hands, "find_target", None)
        try:
            hit = find(name) if find is not None else None
        except Exception:  # noqa: BLE001 - then nothing is known about it
            hit = None
        return hit[1] if isinstance(hit, tuple) and len(hit) == 2 and hit[0] == "seite" else ""

    def _w_webseite(self, url: str, fertig: bool = False) -> Answer:
        """Open a page and return as soon as it is loaded.

        That is: another window or another title in front, and then the title stays the same for a
        moment. The image afterwards comes as after every action.
        """
        from ..safety.gatekeeper import as_browser_reads

        url = as_browser_reads(url)  # the same address is checked, shown and opened
        self._gate(
            "webseite",
            {"url": url, "gesagt": " ".join(self.said)},
            lambda: Target(),
            "Seite öffnen",
            url,
        )
        remember = getattr(self.hands, "front_handle", None)
        before = (remember() if remember else None, self.hands.front_target().title)
        old_handles = {getattr(window, "hwnd", None) for window in self.hands.all_windows()}
        # work screen: a new browser window instead of the user's
        in_own_window = self._browser_on_work_screen(url)
        if not in_own_window:
            self._raise_if_stopped()
            self.hands.open_page(url)
        start = self.clock()
        state: dict = {"titel": None, "seit": start, "bewegt": False}

        def loaded() -> bool:
            now = self.clock()
            target = self.hands.front_target()
            id_now = (remember() if remember else None, target.title)
            if id_now != before:
                # the browser has come to the front or the tab has a new title
                state["bewegt"] = True
            if target.title != state["titel"]:
                state["titel"], state["seit"] = target.title, now
                return False
            if target.process in OWN_PROGRAMS or (
                self._title_loading(target.title) and now - start < WAIT_UNTIL_MAX_S / 2
            ):
                # still the placeholder "New tab" or the mere address: the page does not have its
                # title yet
                return False
            stable = now - state["seit"] >= PAGE_STABLE_S
            return stable and (state["bewegt"] or now - start >= PAGE_NO_SIGN_S)

        fertig = self._wait(loaded, WAIT_UNTIL_MAX_S)
        # the new browser window, even if Windows did not let it come to the front: to the front and
        # onto the work screen
        if in_own_window:
            fresh = [
                window
                for window in self.hands.all_windows()
                if getattr(window, "hwnd", None) not in old_handles
                and window.process.lower() in self.rules.browser
                and not getattr(window, "minimized", False)
            ]
            if fresh:
                with contextlib.suppress(OSError):
                    self.hands.place_window(fresh[0], "vorn")
                self._to_work_screen(fresh[0])
        self._work_target = "vorn"
        front = self.hands.front_target()
        if why_blocked(front.process, front.title, self.rules):
            how = "vorn ist ein gesperrtes Fenster"
        elif fertig:
            how = f"Seite geladen nach {self.clock() - start:.1f} s: {front.title[:80]}"
            self.succeeded = (
                self._no_task_behind()
                and front.process.lower() in self.rules.browser
                and not self._title_loading(front.title)
            )
        else:
            how = (
                f"nach {WAIT_UNTIL_MAX_S:g} s lädt die Seite noch oder der Browser kam nicht "
                f"nach vorn (vorn: {front.title[:60]})"
            )
        # the browser comes to the front, often on the other screen
        return f"OK, {how}" + self._follow_front(old_windows=old_handles), True

    @staticmethod
    def _title_loading(title: str) -> bool:
        """Placeholders that browsers show before the page has its title: empty, "New tab" or the
        mere address.
        """
        text = re.sub(
            r"\s+-\s+(google chrome|microsoft edge|brave|mozilla firefox|firefox|opera|vivaldi)$",
            "",
            title.strip().lower(),
        )
        if text in (
            "",
            "neuer tab",
            "new tab",
            "untitled",
            "unbenannt",
            "wird geladen",
            "laden ...",
            "loading",
            "about:blank",
        ):
            return True
        return " " not in text and (
            "/" in text or re.fullmatch(r"(www\.)?[\w-]+(\.[\w-]+)+", text) is not None
        )

    def _w_warte_bis(
        self,
        bedingung: str,
        titel: str | None = None,
        max_s: float | None = None,
        fertig: bool = False,
    ) -> Answer:
        """Wait until a window, the page or the screen is ready, at most 8 s, and give a new image
        right away.
        """
        # only makes sense when thinking ahead, and there the barrier answers (read_ahead.py)
        if bedingung == "satz":
            return "Der Nutzer hat schon ausgeredet, sein Auftrag steht in der Nachricht.", False
        limit = min(max(float(max_s) if max_s is not None else 5.0, 0.2), WAIT_UNTIL_MAX_S)
        start = self.clock()
        if bedingung == "fenster":
            if not (titel or "").strip():
                raise WrongInput(
                    "warte_bis fenster braucht `titel` (Teil von Titel oder Programmname)"
                )
            titel = titel or ""
            wanted = titel.strip().lower()
            found: dict = {}
            at_first = {getattr(window, "hwnd", None) for window in self.hands.all_windows()}
            # if Claude guesses the next title right afterwards, the silence from just now counts as
            # well
            state: dict = (
                self._last_wait
                if start - self._last_wait["bis"] < RIGHT_AFTER_S
                else {"wie": None, "seit": start}
            )

            # blocked windows never count, their title never gets into the answer
            def is_there() -> bool:
                all_windows = self.hands.all_windows()
                window = next(
                    (
                        window
                        for window in all_windows
                        if self._is_visible(window)
                        and wanted in f"{window.title} {window.process}".lower()
                    ),
                    None,
                )
                if window is not None:
                    found["f"] = window
                    return True
                # something opened, closed, came to the front or has another title
                if (how := [self._window_id(window) for window in all_windows]) != state["wie"]:
                    state["wie"], state["seit"] = how, self.clock()
                something_new = (
                    bool(all_windows)
                    and getattr(all_windows[0], "hwnd", None) not in at_first
                    and self._is_visible(all_windows[0])
                )
                found["umsonst"] = self.clock() - state["seit"] >= (
                    OTHER_WINDOW_S if something_new else IN_VAIN_S
                )
                return found["umsonst"]

            self._wait(is_there, limit)
            ok, self._last_wait = "f" in found, state | {"bis": self.clock()}
            text = (
                f"Fenster da nach {self.clock() - start:.1f} s: {found['f'].title[:80]}"
                if ok
                else self._instead_of_window(
                    titel, self.clock() - start, found.get("umsonst", False)
                )
            )
        elif bedingung == "seite":
            ok = self.page_is_loaded(limit)
            front = self.hands.front_target()
            front_title = (
                "gesperrt"
                if why_blocked(front.process, front.title, self.rules)
                else front.title[:80]
            )
            text = (
                f"Seite geladen nach {self.clock() - start:.1f} s: {front_title}"
                if ok
                else f"Nach {limit:g} s ändert sich der Titel noch (vorn: {front_title})."
            )
        else:
            # in pieces of 0.6 s at most: in between the emergency stop works
            def is_quiet() -> bool:
                return (
                    self.eyes.wait_until_still(min(0.6, max(limit - (self.clock() - start), 0.05)))
                    is not False
                )

            ok = self._wait(is_quiet, limit, interval=0.0)
            text = (
                f"Bildschirm ruhig nach {self.clock() - start:.1f} s."
                if ok
                else f"Nach {limit:g} s bewegt sich noch etwas (etwa ein Video)."
            )
        self.succeeded = (
            fertig
            and bool(ok)
            and bedingung in ("fenster", "seite")
            and self._no_task_behind()
            and self._new_since(bedingung, found["f"] if bedingung == "fenster" else None)
        )
        self.log.write(
            "warte_bis", bedingung=bedingung, ok=bool(ok), sekunden=round(self.clock() - start, 2)
        )
        return [{"type": "text", "text": text}, image_block(self.new_image())], False

    def _instead_of_window(self, title: str, seconds: float, in_vain: bool) -> str:
        """The expected window did not come: say what is there instead, so that Claude does not
        guess the same title again.
        """
        shown = [
            f"«{one_line(window.title, 60)}» ({window.process})"
            for window in self.hands.all_windows()
            if self._is_visible(window)
        ][:5]
        return (
            f"Nach {seconds:.1f} s ist kein Fenster mit '{one_line(title, 40)}' offen"
            + (", und es tut sich nichts mehr" if in_vain else "")
            + "."
            + (
                f" Vorn ist {shown[0]}"
                + (f", dahinter {', '.join(shown[1:])}" if shown[1:] else "")
                + "."
                if shown
                else ""
            )
            + " Arbeiten Sie mit dem weiter, was das Bild zeigt; nur wenn es sichtbar noch lädt, "
            "warten Sie nochmals."
        )

    def page_is_loaded(self, limit: float) -> bool:
        """Wait until the title of the front window stays the same: then the browser has finished
        loading.
        """
        start = self.clock()
        state: dict = {"titel": None, "seit": start}

        def loaded() -> bool:
            target = self.hands.front_target()
            if target.title != state["titel"]:
                state["titel"], state["seit"] = target.title, self.clock()
                return False
            if self._title_loading(target.title) and self.clock() - start < limit / 2:
                return False
            return self.clock() - state["seit"] >= PAGE_STABLE_S

        return self._wait(loaded, limit)

    def _w_fenster(self, titel: str, platz: str, fertig: bool = False) -> Answer:
        window = self.hands.find_window(titel)
        if window is None:
            raise WrongInput(
                f"Kein offenes Fenster passt zu '{titel}'. Offen: {self._window_text()}"
            )
        self._gate(
            "fenster", {"platz": platz}, lambda: Target(window.process, window.title), "Fenster"
        )
        self.hands.wait_until_key_is_up()
        self.raise_if_interrupted()
        if platz != "minimiert" and self._screen_is_chosen() and not self._stays_put(window):
            # a work screen is chosen: half or full screen there, not on the screen of the window
            self._to_work_screen(window)
        self._raise_if_stopped()
        self.hands.place_window(window, platz)
        if platz != "minimiert":
            self._work_target = "vorn"
        self.succeeded = self._no_task_behind()
        # protected ones stay where they are
        moved = self._follow_front(old_windows={getattr(window, "hwnd", None)})
        return f"OK: {window.title[:80]}{moved}", True
