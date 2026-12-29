"""The loop that watches the talk key, the stop key and Escape."""

from __future__ import annotations

import time

from ..audio import unanswered_calls
from ..audio.voice import URGENT
from ..common.texts import T


class KeyLoop:
    """Reacts to keys, whatever else is going on."""

    # -- loops ------------------------------------------------------------------------------------
    def watch_keys(self) -> None:
        """Watch the keys for ever: an error must never switch off the emergency stop."""
        while True:
            try:
                self._watch_keys()
            except Exception as error:  # noqa: BLE001
                self.log.write("fehler_tasten", grund=repr(error)[:300])
                time.sleep(0.2)

    def _watch_keys(self) -> None:
        """Stop key, Escape twice, the talk key interrupts the voice, full-screen games."""
        esc_last, esc_before, stop_before, game, next_look, talk_key_before = (
            0.0,
            False,
            False,
            False,
            0.0,
            False,
        )
        # also if the key is up again between two looks
        was_pressed = getattr(self.windows, "was_pressed", self.windows.is_pressed)
        # what was pressed before the start does not count
        was_pressed(self.config["tasten"]["stopp"])
        while True:
            time.sleep(0.02)
            stop = was_pressed(self.config["tasten"]["stopp"])
            esc = self.windows.is_pressed("esc")
            if stop and not stop_before:
                self.stop_key("pause")
            if esc and not esc_before:
                if time.monotonic() - esc_last < 0.6 and (
                    self.is_busy()
                    or self.voice.speaking.is_set()
                    or self.ear is not None
                    and self.ear.recognising_key.is_set()
                    or self._is_practising_to_stop()
                    or self.watcher is not None
                    and self.watcher.is_on
                    or self.addons is not None
                    and self.addons.is_visible
                    or self.plan is not None
                    and self.plan.starting is not None
                ):
                    self.stop_key("esc")
                esc_last = time.monotonic()
            stop_before, esc_before = stop, esc
            # is the user moving the mouse? Then the next action waits (SharedMouse._wait_for_mouse)
            self.hand.look()
            talk_key = self.talk_key()
            if self.talk_key.is_stuck and not getattr(self, "_said_key_stuck", False):
                self._said_key_stuck = True
                self.log.write("ignoriert", grund="Sprechtaste klemmt")
                with self.meant_as(URGENT):
                    self.voice.say(T("taste.klemmt", weck=self.wake_name()))
            elif not self.talk_key.is_stuck:
                self._said_key_stuck = False
            self._check_key_held_long(talk_key)
            # the figure shows what is really the case right now (key, task, voice, card)
            self.figure.check()
            self._check_edge()
            self.controls.check()
            self.for_app.check()
            self._check_mode()
            self.no_modes.tidy_up()
            self.everyday.check_buttons()
            unanswered_calls.watch_of(self).tick()
            self.tools.away_again()
            self.tools.board_in_the_way()
            self.reflex_card.check()
            self.tools.marks_after_answer()
            self.tools.avoid_film()
            self.tools.free_figure()
            if (
                getattr(getattr(self, "curtain", None), "is_on", False)
                and not self.approval_card.open
                and not self.is_busy()
                and not (self.watcher is not None and self.watcher.is_on)
            ):
                self.tools.while_sharing()
            self.check_duration()
            if self.addons is not None:
                self.addons.check()
            if talk_key != talk_key_before and not self.is_busy() and not self.approval_card.open:
                # circling: as long as the key is held, the left mouse button belongs to Morph
                if talk_key:
                    self.circles.renew()
                    self.mouse_path.switch_on()
                    self.stage.send({"art": "umkreisen", "an": True})
                elif self.circles.has_any():
                    self._ask_soon()
            if not talk_key and talk_key_before:
                self.mouse_path.switch_off()
                # always, so that the mode never gets stuck
                self.stage.send({"art": "umkreisen", "an": False})
            for finished in self.mouse_path.take_finished():
                self.circles.add([list(point) for point in finished])
                self.tools.circled_at(*finished[-1], done=True)
                self.stage.send({"art": "nutzer_strich", "punkte": finished[-600:], "fertig": True})
            if self.mouse_path.pressed and time.monotonic() - getattr(self, "_line_time", 0) > 0.05:
                self._line_time = time.monotonic()
                self.tools.circled_at(*(self.mouse_path.stroke() or [(None, None)])[-1])
                self.stage.send(
                    {
                        "art": "nutzer_strich",
                        "punkte": self.mouse_path.stroke()[-600:],
                        "fertig": False,
                    }
                )
            if talk_key and not talk_key_before:
                # what was last time no longer counts; it does if they are only starting again
                if not self.interrupts():
                    self._interrupted_task = None
            elif self._interrupted_task is not None:
                self.interrupts()  # remembers how long they have been talking already
            # what is still to come waits by itself (voice.must_wait)
            if talk_key and (
                self.voice.sounding.is_set()
                or not talk_key_before
                and (self.voice.speaking.is_set() or getattr(self.tools, "explaining", False))
            ):
                self.fall_silent()
            talk_key_before = talk_key
            if time.monotonic() > next_look:
                next_look = time.monotonic() + 2
                self.chat.show()  # if the chat no longer listens, its sign goes away as well
                self._check_microphone()
                now = self.windows.full_screen_game()
                if now != game:
                    game = self._in_a_game = now
                    self.stage.send({"art": "schlaf", "an": game})
                    if not game and self._for_later:
                        afterwards, self._for_later = self._for_later, ""
                        self.bubble(afterwards, readable=True)
                    if self.ear:
                        # if the user had switched the microphone off, it stays off
                        (
                            self.ear.listening.clear()
                            if game
                            else self._ear_should_listen() and self.ear.listening.set()
                        )

    def _check_key_held_long(self, talk_key: bool) -> None:
        """If the user has held the talk key for 40 seconds, the bubble says that nothing is
        accepted after 45 seconds.
        """
        since = getattr(self.talk_key, "since", None)
        if not talk_key or since is None:
            self._warned_about_key = False
            return
        if time.monotonic() - since > 40 and not getattr(self, "_warned_about_key", False):
            self._warned_about_key = True
            self.stage.send({"art": "sage", "text": T("taste.noch_vier")})
