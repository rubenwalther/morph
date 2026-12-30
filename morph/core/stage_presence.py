"""The figure on the screen: where it is, how it looks, and bringing it back."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from ..brain import effort
from ..common.texts import T
from .console import say

if TYPE_CHECKING:
    from ..desktop.coordinates import ScreenView


class StagePresence:
    """Moves the figure and tells the stage what Morph is doing."""

    def _brightness(self, view: ScreenView, values: list[int]) -> None:
        """After every screenshot: how bright it is where, only numbers.

        Only from the screen the stage is on right now.
        """
        shown_on = getattr(getattr(self, "tools", None), "_lies_at", None)
        if shown_on is None or tuple(shown_on[:2]) == (view.left, view.top):
            self.stage.send({"art": "helligkeit", "breite": 16, "hoehe": 9, "werte": values})

    def report_screen(self, circled: tuple[int, int, int, int] | None = None) -> None:
        """A task begins: which screen is it about?

        circled: the area the user has just circled, in real pixels. Then it is about that screen,
        whatever is set as the work screen: Claude gets the picture of it, and the area lies in it.
        """
        if circled is None:
            self.eyes.follow_pointer()
        else:
            self.eyes.switch_to(*circled[:2])
        # there, or it stays with the board the user is talking about (screens.py)
        self.tools.stage_for_task(is_circled=circled is not None)

    # -- the display crashes or cannot be seen (stage.Stage) ------------------------------------
    _looked_for_at = -1e9  # when the user last did not see it

    def _listen_to_stage(self) -> None:
        """Only once everything is built: what follows speaks and shows something. If the stage has
        already gone away by then, this catches up on it.
        """
        stage = self.stage
        stage.on_restart, stage.on_off = self._stage_restarted, self._stage_off
        if stage.reason:
            (self._stage_off if stage.stays_away else self._stage_restarted)(stage.reason)

    def _stage_restarted(self, reason: str) -> None:
        """The stage is running again.

        What it cannot know comes from here; not the drawings: it may have died of one.
        """
        from ..desktop import uia

        uia.OWN_PIDS |= self.stage.pid
        self.controls.stage_restarted()
        simpler = getattr(self.stage, "model_mode", "")
        say(
            "  "
            + T("buehne.kon", grund=reason)
            + (" " + T(f"buehne.dreid.{simpler}") if simpler else "")
        )
        if (tools := getattr(self, "tools", None)) is not None:
            tools.wipe_everything()
        if (curtain := getattr(self, "curtain", None)) is not None and curtain.is_on:
            curtain.switch(True)
        if self.watcher is not None:
            self.watcher.show_again()  # the new one does not know either where it sits
        self.bubble(T("buehne.wieder_da"))

    def _stage_off(self, reason: str) -> None:
        say("  " + T("buehne.kon", grund=reason) + " " + T("buehne.aus"))
        self.voice.say(T("buehne.aus"))

    def show_yourself(self) -> bool:
        """Come to the middle of the screen with the mouse, for "I can't see you any more".

        If the stage does not react, or if the user says it again right away, it starts anew.
        """
        from ..overlay.stage import illness

        stage, now = self.stage, time.monotonic()
        again, self._looked_for_at = now - self._looked_for_at < 90, now
        alive = stage.is_alive() and not illness(stage.ask({"art": "puls"}, 3.0), 0.0)
        if again or not alive:
            self.reply(
                T(
                    "zeigdich.neu"
                    if stage.start_again("Nutzer sieht sie nicht")
                    else "zeigdich.geht_nicht"
                )
            )
            return True
        eyes = self.eyes
        self.tools.home = None  # even if it lived over there: from now on it goes along again
        self.tools.stays_away_no_longer()
        left, top, width, height = eyes.screen(eyes.pointer_screen())
        self.tools.stage_on(self.tools._as_mapping((left, top, width, height)))
        stage.send({"art": "schlaf", "an": False})
        stage.send({"art": "flieg", "x": left + width // 2, "y": top + height // 2})
        self.reply(T("zeigdich.hier"))
        return True

    def go(self, where_to: str, click: bool = False) -> None:
        """Go away, to another screen, back or here (screens.go), at once and without a word.

        What Morph is working on goes on; only talking stops. click: the cross at the figure. Then
        really only the figure goes: what it has drawn has a cross of its own. And from now on it is
        quiet until it is called (going_away.Silence).
        """
        with self.quiet.exclusive():
            if click:
                self._go_quiet()
            elif where_to in ("her", "hier"):
                self._speak_again()
            self._go(where_to, click)

    def _go(self, where_to: str, click: bool) -> None:
        tools = self.tools
        # "Not so small", and it stands there as always: it should simply be bigger
        if where_to == "gross" and not tools._is_small:
            return self.reply(self.size("figur", "groesser"))
        if where_to == "vergiss":
            tools.figure.going_away.forget()
            self.log.write("abseits_gemerkt", wie="vergessen")
            return self.bubble(T("weg.vergessen"))
        if where_to in ("weg", "ganz"):
            self.voice.silence()
        self._fixed_line = True
        sentence = tools.go(where_to, click)
        # it gets out of the way here: what it has drawn is in the way as well
        if tools._is_small and tools.stayed and not click and not self.is_busy():
            tools.wipe_passing()
        say(T("kon.fest", satz=sentence or f"abseits: {where_to}"))
        if sentence:
            self.bubble(sentence)

    def _is_resting(self) -> bool:
        """The quota is empty: until the next task that succeeds, or until Morph goes over the API
        or local.
        """
        return bool(getattr(self, "_quota_empty", False)) and getattr(self, "way", "") == "abo"

    def _check_mode(self) -> None:
        """What the figure carries with it: a folder in folder mode, small drops per helper, a moon
        when the quota is empty.

        Taken from what is really the case, like the state; only a change is sent.
        """
        helpers = getattr(getattr(self, "_swarm_leader", None), "_own_stops", None) or ()
        now = {
            "ordner": bool(getattr(getattr(self, "folder", None), "is_open", False)),
            "schwarm": len(helpers),
            "ruht": self._is_resting(),
        }
        if now != getattr(self, "_mode", {"ordner": False, "schwarm": 0, "ruht": False}):
            self._mode = now
            self.stage.send({"art": "modus", **now})
        look = self._current_look()
        if look != getattr(self, "_look", {"fable": False, "stufe": 0, "schlaeft": False}):
            self._look = look
            self.stage.send({"art": "aussehen", **look})

    def _current_look(self) -> dict:
        """How the figure looks as long as nothing else holds (web/figuren.js).

        Golden light with the most expensive model, how strongly it wobbles while thinking (0 to 4,
        the deeper it thinks; there are no levels locally), and whether it sleeps (then no stop
        sign).
        """
        brain_settings, local = self.config["gehirn"], getattr(self, "way", "") == "lokal"
        return {
            "fable": not local and "fable" in str(brain_settings.get("modell", "")),
            "schlaeft": bool(self.figure.asleep),
            "stufe": 0 if local else effort.rank(self.thinking().level),
        }
