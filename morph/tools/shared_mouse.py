"""Sharing mouse and keyboard with the user, who may take them back at any time."""

from __future__ import annotations

from collections.abc import Callable, Sequence

from ..safety.gatekeeper import Target, field_id, same_target
from .errors import CORRECTED, LookFirst, MouseTaken
from .results import Answer

MOUSE_REST_S = 1.0  # the mouse has to rest this long before Morph takes it
# this long Morph waits without a word, then it says once per task that it needs the mouse
MOUSE_WAIT_S = 4.0
# if the user has really used it: after resting this long, Morph goes on by itself
MOUSE_PAUSE_S = 2.5
# this long at a stretch, then Claude learns that it takes longer. The task never ends because of
# that, and Morph never takes the mouse out of their hand
MOUSE_PATIENCE_S = 180.0
MOUSE_REPLY_S = 1.5  # time for a "wait" after "I need the mouse for a moment"
MOUSE_JUST_S = 0.3  # if it still moved so shortly before the click, their hand is on it
# Windows may take this long to name the target again; otherwise Claude looks again
MOUSE_LOOK_S = 1.0


class SharedMouse:
    """Waits for the user's hand to rest and lets go as soon as it moves."""

    # -- mouse and keyboard for two ---------------------------------------------------------------
    # The rule: Morph takes the mouse by itself, without asking. A task ends only with a clear stop:
    # spoken, Escape, the stop key or the button at the figure. Where Morph does not need the mouse,
    # the user may move it as they like. If they reach for it in the middle of a click, a drag or
    # typing, Morph lets go at once, waits until their hand rests and then looks again. If they are
    # clearly working with it, Morph first does what works without it and then says so.
    # "I need it for another five minutes"; "Wait": then everything else waits too, until they say
    # something
    _theirs_until, _waits_entirely = 0.0, False
    _mouse_said = -1e9  # when Morph last said that it needs the mouse
    # Claude already knows that it should first do what works without the mouse
    _without_first = False

    def _their_time(self) -> float:
        return max(self._theirs_until - self.clock(), 0.0)

    def mouse_is_theirs(self, seconds: float, entirely: bool = False) -> None:
        """The user needs mouse and keyboard for that long.

        entirely: they only said "Wait"; then nothing else happens on the PC either until they
        speak.
        """
        self._theirs_until, self._waits_entirely, self._without_first, self._mouse_said = (
            self.clock() + seconds,
            entirely,
            entirely,
            -1e9,
        )
        self.log.write("maus_frist", sekunden=None if entirely else round(seconds), ganz=entirely)

    def mouse_is_free(self) -> bool:
        """The user says "you may now" or "go on". True if Morph was waiting for that."""
        waited, self._theirs_until, self._waits_entirely = (
            self._their_time() > 0 or self._held_up,
            0.0,
            False,
        )
        return waited

    _image_at = 0.0  # when Claude last got an image
    # is Morph clicking or typing right now; does it know where the mouse was?
    _acting = _remembered = False
    _held_up = False  # is an action waiting for their hand right now?

    def mouse_is_the_topic(self) -> bool:
        """Is it about who has the mouse right now?

        Then a mere "in a moment" or "now" means something.
        """
        return self._held_up or self._their_time() > 0 or self.clock() - self._mouse_said < 20

    def _used_ago(self) -> float:
        ask = getattr(self.hands, "used_ago", None) or getattr(self.hands, "moved_ago", None)
        return ask() if ask is not None else 1e9

    def _wait_for_mouse(
        self, point: Sequence[int] | None = None, look: bool = True, patience: float | None = None
    ) -> None:
        """Wait before an action with mouse or keyboard until the user has let go of them.

        If afterwards the target (point, otherwise the field with the cursor) is not surely the
        same, nothing happens and Claude gets a new image first (LookFirst). patience: whoever
        cannot wait longer gets MouseTaken after that.
        """
        hands = self.hands
        hands.wait_until_key_is_up()
        hands.release()
        changed = look and self._look_again
        if self._their_time() or self._used_ago() < MOUSE_REST_S:
            before = self._look(point) if look and not changed else (None, None)
            # the user clicked, scrolled or typed since Claude last looked
            used = (
                self._wait_for_hand(MOUSE_REST_S, patience)
                or getattr(hands, "acted_ago", lambda: 1e9)() < self.clock() - self._image_at
            )
            changed = look and (changed or used or not self._same_look(before, self._look(point)))
        if changed:
            raise LookFirst()
        self._without_first = False
        self._remember_mouse()

    def _take_mouse(
        self, target: Target, fetch: Callable[[], Target], typing: bool = False
    ) -> None:
        """Take the mouse right before the click or the first character.

        Since this step began, Morph asked Windows what is there, and that sometimes takes very long
        (once 65 seconds for one key). So where the mouse was before says nothing. If the user has
        used it since, Morph waits until it rests and goes on only if Windows still names exactly
        the same there. typing: this is about typing.
        """
        self._raise_if_stopped()
        hands = self.hands
        grabbed = hands.taken_over()
        hands.release()
        if grabbed or self._their_time() or self._used_ago() < MOUSE_JUST_S:
            if (self._their_time() or self._used_ago() < MOUSE_REST_S) and self._wait_for_hand(
                MOUSE_REST_S
            ):
                raise LookFirst()
            again = self.document.run_beside("ziel", fetch, MOUSE_LOOK_S)
            if (
                again is None
                or not again.readable
                or not (again.role if typing else again.element.strip())
                or not same_target(target, again)
            ):
                raise LookFirst()
        self._remember_mouse()
        self._acting = True

    def _let_go(self) -> None:
        """From here on the mouse belongs to the user again.

        While Morph only thinks, reads or waits, moving it disturbs nothing.
        """
        self._acting = self._remembered = False
        self.hands.release()

    def _where_to(self, data: dict | None) -> tuple | None:
        try:
            return self._point((data or {})["coordinate"])
        except Exception:  # no image or wrong input: the tool itself reports that in a moment  # noqa: BLE001
            return None

    def _look(self, point: Sequence[int] | None) -> tuple:
        """How to tell after waiting that nothing has changed.

        The front window and the spot to go to, or the field with the cursor. Only called if the
        mouse has just moved.
        """
        front = self.hands.front_handle()
        if point is not None:
            return front, (self.eyes.spot(*point) if hasattr(self.eyes, "spot") else True)
        focus = self.document.run_beside("ziel", self.hands.target_in_focus, MOUSE_LOOK_S)
        return front, None if focus is None else field_id(focus)

    def _same_look(self, before: tuple, after: tuple) -> bool:
        (front, spot), (front_after, spot_after) = before, after
        return (
            front == front_after
            and spot is not None
            and spot_after is not None
            and (
                spot == spot_after
                if isinstance(spot, (bool, str, tuple))
                else self.eyes.same_spot(spot, spot_after)
            )
        )

    def _wait_for_hand(self, rest: float, patience: float | None = None) -> bool:
        """The user is using mouse or keyboard: wait for them. False if it was only a moment.

        If they are working with them, Claude learns it the first time and does what works without
        them (LookFirst). The next time Morph says once that it needs them and goes on by itself as
        soon as they rest: True. If the user says something meanwhile, Claude learns it at once.
        """
        start, self._held_up = self.clock(), True

        def is_resting(seconds: float) -> bool:
            return not self._their_time() and self._used_ago() >= seconds

        try:
            with self._outside_time():  # the user's time, not that of the task
                if not self._their_time() and self._wait(
                    lambda: is_resting(rest), MOUSE_WAIT_S, interval=0.05
                ):
                    return False
                if patience is None and not self._without_first:
                    self._without_first = True
                    raise LookFirst(
                        self._user_is_working()
                        + "Tun Sie jetzt zuerst alles, was ohne Maus und Tastatur geht (lesen, "
                        "nachschlagen, Helfer, Dateien, denken). Bleibt nur noch das hier, "
                        "rufen Sie es nochmals "
                        "auf: Dann meldet sich das Programm bei ihm und wartet. Der Auftrag gilt "
                        "weiter; kein Wort darüber.",
                        "Der Nutzer arbeitet selbst mit der Maus",
                    )
                end = self.clock() + (MOUSE_PATIENCE_S if patience is None else patience)
                if self._their_time():
                    self._wait(
                        lambda: not self._their_time() or self.user.interjection_waits(),
                        max(end - self.clock(), 0.0),
                        interval=0.05,
                    )
                if not self._their_time() and not self.user.interjection_waits():
                    self._say_mouse_needed()
                    self._wait(
                        lambda: (
                            self.user.interjection_waits()
                            or is_resting(max(rest, MOUSE_PAUSE_S))
                            and not self.user.is_talking()
                            and self.clock() - self._mouse_said >= MOUSE_REPLY_S
                        ),
                        max(end - self.clock(), 0.0),
                        interval=0.05,
                    )
                if self.user.interjection_waits():
                    raise LookFirst(
                        "Noch nicht ausgeführt: Der Nutzer sagt gerade etwas dazu, es steht unten.",
                        "Zuruf, während er auf die Maus wartete",
                    )
                if is_resting(rest):
                    return True
                if patience is not None:
                    raise MouseTaken("Der Nutzer arbeitet mit der Maus")
                raise LookFirst(
                    self._user_is_working()
                    + "Rufen Sie diesen Schritt nochmals auf, dann wartet das Programm weiter auf "
                    "ihn. Der Auftrag gilt weiter: nicht aufgeben, nicht nachfragen.",
                    "Der Nutzer arbeitet selbst mit der Maus",
                )
        finally:
            self._held_up = False
            self.log.write("maus_gewartet", sekunden=round(self.clock() - start, 2))

    def _user_is_working(self) -> str:
        if self._waits_entirely:
            return "Noch nicht ausgeführt: Der Nutzer sagte, Sie sollen warten. "
        if left := self._their_time():
            return (
                f"Noch nicht ausgeführt: Der Nutzer braucht Maus und Tastatur selbst noch "
                f"rund "
                f"{max(round(left / 60), 1)} Minuten. "
            )
        return "Noch nicht ausgeführt: Der Nutzer arbeitet gerade selbst mit Maus oder Tastatur. "

    def _say_mouse_needed(self) -> None:
        if self.clock() - self._mouse_said < 60:
            return
        from ..common.texts import T

        self._mouse_said = self.clock()
        self.speech.announce_mouse(T("maus.brauche"))

    def _wait_out_pause(self) -> None:
        """After "Wait", nothing happens on the PC until the user says something. The task stays."""
        with self._outside_time():
            self._wait(
                lambda: not self._waits_entirely or self.user.interjection_waits(),
                MOUSE_PATIENCE_S,
                interval=0.05,
            )
        raise LookFirst(
            "Noch nicht ausgeführt: Der Nutzer sagt gerade etwas dazu, es steht unten."
            if self.user.interjection_waits()
            else "Der Nutzer liess Sie kurz warten, jetzt geht es weiter. Das Bild ist von jetzt: "
            "Stimmt der Schritt noch, "
            "rufen Sie ihn nochmals auf."
            if not self._waits_entirely
            else self._user_is_working()
            + "Rufen Sie diesen Schritt nochmals auf, dann wartet das Programm weiter auf ihn.",
            "Der Nutzer sagte: warte",
        )

    def _after_grab(self, name: str, error: Exception) -> str:
        """An action ended or did not begin because the user needs mouse or keyboard.

        If they reached in midway, Morph waits here until their hand rests; then Claude gets the new
        image and the same task goes on. Returns the sentence for Claude.
        """
        before = isinstance(error, LookFirst)
        self.log.write(
            "maus_halt",
            name=name,
            wie="davor" if before else "mittendrin",
            **({"grund": error.log} if before else {}),
        )
        self._let_go()
        if before:
            return str(error)
        extra = error.already_done if isinstance(error, MouseTaken) else ""
        if str(error) == CORRECTED:
            return (
                f"`{name}` mittendrin angehalten: Der Nutzer berichtigt Sie gerade, es steht "
                f"unten. Das Bild zeigt, was davon schon geschehen ist; was falsch ist, nehmen "
                f"Sie zurück."
            )
        sentence = (
            f"Mitten in `{name}` griff der Nutzer selbst zu, darum hat das Programm sofort "
            f"losgelassen. Das Bild ist von jetzt. Sehen Sie nach, was davon schon geschehen ist "
            f"(vielleicht steht ein Teil des Texts da), "
            "und machen Sie genau dort weiter, nichts doppelt. Der Auftrag gilt weiter; kein Wort "
            "darüber." + extra
        )
        try:
            if self._their_time() or self._used_ago() < MOUSE_PAUSE_S:
                self._wait_for_hand(MOUSE_PAUSE_S)
        except LookFirst as busy:
            return f"{sentence} {str(busy).removeprefix('Noch nicht ausgeführt: ')}"
        return sentence

    def _remember_mouse(self) -> None:
        remember, self._remembered = getattr(self.hands, "remember_mouse", None), True
        if remember is not None:
            remember()

    def _w_maus(self, seine: bool, minuten: float = 2) -> Answer:
        if not seine:
            self.mouse_is_free()
            return "OK, Sie dürfen sie wieder benutzen.", False
        self.mouse_is_theirs(min(max(float(minuten), 0.2), 120.0) * 60)
        return (
            "OK. Tun Sie jetzt, was ohne Maus und Tastatur geht. Bleibt nur noch, was sie "
            "braucht, rufen Sie es einfach auf: Das Programm wartet und meldet sich dann bei ihm.",
            False,
        )
