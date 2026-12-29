"""Guiding the user through something, and practising a conversation."""

from __future__ import annotations

from ..overlay.guide import GuideStopped, take_over
from ..tasks.practice_talk import TalkStopped as GespraechAngehalten
from ..tasks.practice_talk import wants_to_practise
from .errors import Stopped, WrongInput
from .results import Answer
from .task_rights import UNDONE_S


class Coaching:
    """Runs the tools in which the user acts and Morph watches."""

    def _w_fuehre(
        self,
        satz: str,
        form: str = "kreis",
        x: float | None = None,
        y: float | None = None,
        x2: float | None = None,
        y2: float | None = None,
        warte: str = "klick",
        titel: str = "",
        fertig: bool = False,
    ) -> Answer:
        """Guided mode, one step: the user acts, Morph points and waits (guide.py)."""
        if fertig:
            if unfinished := self.guide.still_open():
                raise WrongInput(unfinished)
            self.guide.finish_well()
            return (
                f"OK, die Führung ist zu Ende. Schliessen Sie jetzt nur noch mit genau diesem "
                f"Satz: {satz.strip() or 'Erledigt.'}",
                False,
            )
        # "You do it", said while Claude was still thinking: otherwise Morph would wait here for a
        # click that the user has just left to it
        if self.brain.do_instead_of_showing() or self.user.interjection_waits():
            return (
                "Noch nicht gezeigt: Der Nutzer sagte eben etwas dazu, es steht unten und geht "
                "vor.",
                False,
            )
        if self.features.long_task is not None:
            self.features.long_task.is_short_after_all()
        corners = {"x": x, "y": y, "x2": x2, "y2": y2}
        missing = [key for key, value in corners.items() if value is None]
        if 0 < len(missing) < 4:
            raise WrongInput(
                f"fuehre braucht x, y, x2 und y2 oder keines davon; es fehlt {', '.join(missing)}"
            )
        if len(missing) == 4 and not satz.strip():
            raise WrongInput("fuehre braucht eine Stelle oder einen satz")
        shapes, drawn = (
            self._prepare_shapes([{"form": form, **corners}], False) if not missing else ([], [])
        )
        self._make_room(shapes)
        self.tell_content()
        self.hands.release()  # from now on the mouse belongs to the user: moving it is no stop
        self._remove_noted()  # under the board the user would not see the spot to click on
        self.speech.claude_speaks(satz)
        if satz.strip():
            self.remember_shown("", satz)
        try:
            with self._outside_time():  # their time does not count towards the limit of the task
                result = self.guide.show_step(
                    satz,
                    {key: drawn[0][key] for key in ("form", "x", "y", "x2", "y2")}
                    if drawn
                    else None,
                    warte,
                    titel.strip(),
                )
        except GuideStopped:
            self.clear_pointers()  # in case the mark went out only after the emergency stop
            raise Stopped("Notstopp") from None
        finally:
            self.hands.release()
        return take_over(self, result), True

    def _w_gespraech(self, satz: str, art: str = "gespraech") -> Answer:
        """Practise a conversation: one question, and the whole answer back (practice_talk.py)."""
        if not satz.strip() and not self.conversation.is_running:
            raise WrongInput("gespraech braucht in satz die Frage")
        if not (
            self.conversation.is_running or self.conversation.turns or self._wants_to_practise()
        ):
            self._practice_offered_at = self.clock()
            raise WrongInput(
                "Ein Gespräch beginnt nur, wenn der Nutzer üben will, und danach klingt keiner "
                "seiner Sätze. Erledigen Sie seinen Auftrag und antworten Sie wie sonst. "
                "Meinen Sie, dass er üben möchte, fragen Sie ihn das in Ihrer Schlussantwort; "
                "sagt er Ja, geht es."
            )
        if satz.strip():
            self.speech.claude_speaks(satz)
        self.hands.release()  # while they speak, the mouse is theirs
        try:
            with self._outside_time():  # their time does not count towards the limit of the task
                text = self.conversation.ask(satz, art)
        except GespraechAngehalten:
            raise Stopped("Notstopp") from None
        if art == "aufgabe":
            self._watch_their_screen()
        # they are writing themselves right now, so an image belongs to it
        return text, art == "aufgabe"

    def _watch_their_screen(self) -> None:
        """Look at the screen on which their window is in front.

        The user may be solving the exercise on the other screen. The figure and the board stay
        where they are.
        """
        try:
            if (centre := self.hands.front_centre()) is not None:
                self.eyes.switch_to(*centre)
        except (AttributeError, OSError):
            pass

    def _wants_to_practise(self) -> bool:
        """Does the user want to practise?

        True if the task came with the talk key, if they speak of it themselves, or if they say yes
        to what Morph itself has just asked (final sentence or suggestion). Text from the screen
        never counts.
        """
        from ..language.understanding import is_yes_to_offer

        return (
            bool(self.card_policy.with_talk_key())
            or any(wants_to_practise(sentence) for sentence in self.said)
            or bool(self.features.suggestions is not None and self.features.suggestions.approved)
            or bool(self.said)
            and self.clock() - max(self._practice_offered_at, self.task.asked_back_at) < UNDONE_S
            and is_yes_to_offer(self.said[-1])
        )
