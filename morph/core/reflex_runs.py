"""Running, practising and showing reflexes (see reflexes.py)."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from ..common import configuration
from ..common.texts import T

if TYPE_CHECKING:
    from ..brain.api_brain import TaskResult
    from ..language.understanding import Command
    from ..reflex.reflex_card import ReflexCard


class ReflexRuns:
    """Starts a reflex without Claude and reports how it went."""

    # what Morph can do without thinking (reflexes.py); None as long as it is switched off
    reflexes = None

    @property
    def reflex_card(self) -> ReflexCard:
        """Where card and label of a reflex stand, so that they do not cover the game
        (reflex_card.py).
        """
        if vars(self).get("_reflex_card") is None:
            from ..reflex.reflex_card import ReflexCard

            self._reflex_card = ReflexCard(self)
        return self._reflex_card

    def show_reflex(self, command: dict) -> None:
        """Everything that can be seen of a reflex, on the screen on which it runs
        (reflex_signs.py).
        """
        from ..reflex.reflex_signs import ReflexSigns

        ReflexSigns(self).send(command)

    def set_up_reflexes(self) -> None:
        """Setting [versuche] reflexe on or off, at the start and after every change.

        Off means: nothing is loaded, no tool, not a word to Claude.
        """
        from ..tools import tool_list

        on, tools = configuration.reflexes_on(self.config), self.tools
        tool_list.switch_reflexes(on)
        if not on:
            self.reflexes = tools.features.reflexes = None
        elif self.reflexes is None:
            from ..desktop import uia
            from ..reflex.reflexes import Ground, Reflexes

            ground = Ground(self.windows, uia, self.hand, self.eyes, self.config.rules)
            self.reflexes = tools.features.reflexes = Reflexes(
                configuration.data_folder() / "reflexe.json",
                lambda: ground,
                self.show_reflex,
                self.log,
            )
            self.reflexes.star_allowed = lambda: (
                not getattr(getattr(self, "curtain", None), "is_on", False)
            )
            self.reflexes.on_change = lambda: self.for_app.send_reflexes()
            self.reflexes.say = self._reflex_says
            tools.task.may_use_reflexes = self.from_the_user
        # shares the tool `reflex` with the core, therefore before the new Claude Code
        self.set_up_everyday_reflexes()
        if getattr(self, "_for_app", None) is not None:
            self.for_app.send_reflexes()
        # the waiting Claude Code still knows the old instructions
        if (subscription := getattr(self, "ways", {}).get("abo")) is not None:
            subscription.write_instructions()
            subscription.discard()

    def _meant_reflex(self, command: Command, text: str) -> Command:
        """Does the user mean something Morph can do without thinking?

        Then it starts at once, without Claude. If in doubt no: Claude knows the list too.
        """
        reflexes = self.reflexes
        # with "always listen", the television says "Go on playing" as well
        if (
            reflexes is None
            or command.kind != "frei"
            or not reflexes.all_reflexes
            or self.is_busy()
            or self.chat.needs_cards()
            or self._sentence_overheard
            or self.always_listens()
            and not getattr(self, "_with_key_now", False)
        ):
            return command
        name = reflexes.meant(text, self.no_modes._front)
        return type(command)("reflex", text, (name,)) if name else command

    def _run_reflex(self, name: str, text: str) -> bool:
        """In the thread of the task.

        False: it could not even begin, then Claude takes over and knows why.
        """
        from ..reflex.reflexes import ReflexError
        from ..tools.errors import Stopped

        reflexes = self.reflexes
        if reflexes is None:
            return False
        try:
            self.tools._wait_for_mouse(look=False, patience=8.0)
        except Stopped:  # the user needs it themselves right now
            self.bubble(T("stopp.maus"))
            return True
        try:
            learned, run = reflexes.execute(name, self.stop.is_set)
        except ReflexError as error:
            reflexes.hint = (
                f"Den Reflex «{name}» meint er wohl, aber das Programm konnte ihn "
                f"nicht starten: {error}. Räumen Sie das weg, wenn es geht (etwa "
                f"mit `oeffne` oder `fenster`), und starten Sie ihn dann mit "
                f"`reflex`, tu laufen."
            )
            return False
        # it touched nothing, or nothing happened: Claude looks again
        if run.ending in ("verrutscht", "wirkungslos"):
            reflexes.hint = (
                f"Den Reflex «{learned['titel']}» hat das Programm eben gestartet, aber er hielt "
                f"gleich an: {run.text}. Sehen Sie im Bild nach, wo seine Felder jetzt liegen "
                f"({', '.join(field['name'] for field in learned['felder'])}) und ob etwas "
                "darüberliegt oder zuerst zu starten ist; dann `reflex`, tu laufen, mit felder an "
                "den neuen Orten."
            )
            return False
        # it asked whether to repair it; now it is Claude's turn, who knows what went wrong
        if self.everyday_reflexes is not None and self.everyday_reflexes.core_broke(
            learned, run, text
        ):
            return self.stop.is_set()
        sentence = reflexes.sentence(learned, run)
        if run.ending == "esc":
            self.stop_key("esc")
        elif run.ending == "maus":
            self.figure.stopped()
            self.bubble(T("stopp.maus"))
        elif run.ending != "stopp":
            if sentence:
                self.reply(sentence)
            else:
                self.stage.send({"art": "geschafft"})
        # so that "That was good, but faster" has something to refer to
        if getattr(self.brain, "history", None) is not None:
            self.brain.history = (
                self.brain.history
                + [
                    (
                        time.monotonic(),
                        text,
                        f"(Reflex '{learned['titel']}': {sentence or run.ending})",
                    )
                ]
            )[-3:]
        return True

    def set_up_everyday_reflexes(self) -> None:
        """Setting [versuche] reflexe for everyday reflexes, at the start and after every change,
        always after the core (reflexes.py).

        Off: nothing of it is loaded, no tool, not a word to Claude.
        """
        on = configuration.experiment_on(self.config, "reflexe")
        if on or self.everyday_reflexes is not None:
            from ..reflex import everyday_reflexes

            self.everyday_reflexes = everyday_reflexes.set_up(self, on, configuration.data_folder())

    def _everyday_reflex(self, text: str, is_theirs: bool) -> TaskResult | None:
        """If the user means something Morph can do in its sleep, it runs without Claude.

        None: it is Claude's turn.
        """
        if self.everyday_reflexes is None:
            return None
        if not is_theirs:
            self.everyday_reflexes.forget_sentence()
            return None
        try:
            return self.everyday_reflexes.play(text)
        except Exception as error:  # noqa: BLE001 - only speed: Claude can do it too
            self.log.write("fehler", name="reflex", grund=repr(error)[:200])
            return None

    def _reflexes_rest(self) -> None:
        """End practising: the best try stays as "still practising", and the card closes."""
        if self.reflexes is not None:
            self.reflexes.after_task()

    def _practise_on(self, result: TaskResult, text: str) -> TaskResult:
        """Go on practising if Claude stopped in the middle although the reflex can still get
        better.

        The measurement decides how long it practises. Every stop ends it as always.
        """
        reflexes = self.reflexes
        while (
            reflexes is not None
            and result.kind == "fertig"
            and not self.stop.is_set()
            and not self.chat.task_from_chat
            and not self.everyday.interjection_waits()
            and (next_task := reflexes.go_on())
        ):
            self.log.write(
                "reflex_uebt_weiter",
                **(
                    {
                        "versuche": len(reflexes.practising["versuche"]),
                        "ohne": reflexes.practising["ohne"],
                    }
                    if reflexes.practising is not None
                    else {"versuche": 0, "ohne": 0}
                ),
            )
            result = self.brain.run_task(next_task)
            # for later it says what the user wanted, not the nudge
            if len(history := getattr(self.brain, "history", None) or []) >= 1:
                self.brain.history = [*history[:-1], (history[-1][0], text, *history[-1][2:])]
        return result

    def _reflex_says(self, sentence: str) -> None:
        """In the middle of a task: that Morph is writing itself a reflex, what came out, what went
        wrong.

        To be heard and in the bubble, even if it says little otherwise: only so one knows what the
        mouse is doing.
        """
        with self.meant_as(self._purpose_of_task()):
            self.reply(sentence)
