"""Commands in a terminal: which run without a card, and how to ask about the others."""

from __future__ import annotations

import ntpath
import re
from typing import Any

from ..safety import commands_in_words
from ..safety import terminal_commands as terminal
from ..safety.free_hand import FreeHand, hits_place
from ..safety.gatekeeper import ENTER, TERMINALS, Target, key_steps
from .approval import ASKED_FOR_TIMES
from .errors import WrongInput

# wait at most this long until a command that was just typed is completely in the terminal;
# otherwise there would be a card because of it
DRAFT_S = 1.5
# wait this long until a command that was just started is done; quiet for this long, then what is
# there counts
TERMINAL_WAIT_S, TERMINAL_QUIET_S = 5.0, 0.6


def _listed(assessed: list[terminal.Assessment]) -> str:
    if len(assessed) == 1:
        return assessed[0].command
    return "\n".join(f"{i}. {x.command}" for i, x in enumerate(assessed, 1))


class TerminalApproval:
    """Finds out which commands an action would start and how to ask about them."""

    # -- commands in the terminal (terminal_commands.py decides, they are run elsewhere) ----------
    def assess_commands(self, commands: list[str]) -> list[terminal.Assessment]:
        """Judge each command for the front terminal. Shows nothing and allows nothing.

        Does it run without a card ("liest"), briefly visible ("genannt"), or does it need a yes
        ("neu", "heikel")?
        """
        target, shown = self.hands.target_in_focus(), self._terminal_now()
        return terminal.assess(
            commands,
            self._wording(),
            terminal.prompt_in(shown[1]) if shown else None,
            target.title,
            shown is not None and shown[0] in self._redefined,
            shown is not None and shown[0] in self._foreign_folder,
        )

    def approve_commands(self, commands: list[str]) -> list[terminal.Assessment]:
        """Before a sequence in the front terminal: check all commands together and show one card at
        most.

        After that exactly these commands run, in this order and in this terminal, without another
        card from _gate (typed with a line break, or typed and Return). If another one comes in
        between, _gate asks about it anew; the rest still holds. Without a yes: WrongInput with the
        sentence for Claude. It holds until the next task. If the task did not come with the key,
        the card always comes, even if everything only reads.
        """
        commands = [command.strip() for command in commands]
        if (
            not commands
            or len(commands) > terminal.COMMANDS_MAX
            or not all(terminal.is_complete(command) for command in commands)
            or sum(map(len, commands)) > terminal.TOTAL_MAX
        ):
            raise WrongInput(
                f"1 bis {terminal.COMMANDS_MAX} Befehle, jeder ganz und in einer Zeile, höchstens "
                f"{terminal.LENGTH_MAX} Zeichen und alle zusammen {terminal.TOTAL_MAX}: Die Karte "
                f"muss alle zeigen können."
            )
        if self.hands.target_in_focus().process.lower() not in TERMINALS:
            raise WrongInput(
                "Vorn ist kein Terminal. Zuerst das Terminal mit `fenster` (platz vorn) nach vorn "
                "holen."
            )
        self._wait_for_terminal("befehle", {})
        assessed = self.assess_commands(commands)
        self._gate(
            "befehle",
            {"befehle": commands},
            self.hands.target_in_focus,
            "Befehle",
            "\n".join(commands),
        )
        return assessed

    def _command_excluded(self, x: terminal.Assessment, free_hand: FreeHand) -> bool:
        if "terminal" in free_hand.except_for:
            return True
        if x.tidies is not None:
            return bool(x.tidies.kinds & free_hand.except_for) or hits_place(
                free_hand, x.tidies.paths, x.tidies.is_many
            )
        return (
            x.reason == "loescht"
            and "loeschen" in free_hand.except_for
            or bool({"push", "hinaus"} & {x.reason})
            and "senden" in free_hand.except_for
        )

    def _terminal_is_easy(self) -> bool:
        try:
            return (
                not self.card_policy.others_may_speak()
                and bool(self.card_policy.with_talk_key())
                and not self.switched_model
                and self.task.permission is None
            )
        except Exception:  # noqa: BLE001 - whatever failed, the strict answer holds
            return False

    def _terminal_now(self) -> tuple[tuple, str] | None:
        read = getattr(self.hands, "terminal", None)
        try:
            return read() if read is not None else None
        except Exception:  # noqa: BLE001 - then Windows does not read the terminal
            return None

    def _wait_for_terminal(self, action: str, data: dict) -> None:
        """If a command was just started in this terminal, wait until there is an empty prompt
        again.

        Otherwise Morph would type into the running program, and a card would come instead of the
        named command. If it takes longer, Claude is told. If the program itself asks for something,
        or if nothing has moved since that hint, it goes on as before.
        """
        if action not in ("befehle", "type") and not (
            action == "key"
            and any(ENTER in step for step in key_steps(data.get("text") or "") or [])
        ):
            return  # Ctrl+C always works
        if (shown := self._terminal_now()) is None or shown[0] not in self._started:
            return
        (tab, text), (before, since) = shown, self._started[shown[0]]
        quiet_since = self.clock()

        def done() -> bool:
            nonlocal text, quiet_since
            if (new := self._terminal_now()) is None or new[0] != tab:  # another tab
                return True
            if new[1] != text:
                text, quiet_since = new[1], self.clock()
            quiet = self.clock() - max(quiet_since, since) >= TERMINAL_QUIET_S
            if terminal.prompt_in(text) is not None:
                # if exactly the same is still there as before the command, the terminal may just
                # not have shown it yet
                return text != before or quiet
            return quiet and terminal.waits_for_input(text)

        if self._wait(done, TERMINAL_WAIT_S, interval=0.05):
            if terminal.prompt_in(text) is not None:
                self._started.pop(tab, None)
            return
        call = (tab, text, action, data.get("text"))
        # a program with a screen of its own (vim, a menu): Claude knows by now that there is no
        # prompt and wants to all the same
        if self._still_running == call:
            self._in_program.add(tab)
            self._started.pop(tab, None)
            return
        self._still_running = call
        self.log.write("terminal_laeuft_noch")
        raise WrongInput(
            "Im Terminal läuft noch der vorige Befehl, darum ist nichts getippt. Mit `warte_bis` "
            "oder `wait` warten und neu ansehen, bis wieder eine leere Eingabezeile dasteht. "
            "Endet er nie "
            "(ein Server), einen neuen Tab öffnen oder ihn mit ctrl+c beenden. Wartet dort ein "
            "Programm auf Eingaben, denselben Aufruf nochmals machen."
        )

    def _remember_started(self, name: str, text: str, target: Target) -> None:
        """Before typing: does this start a command in the terminal?

        Then the next input there waits until it is done.
        """
        if (
            target.process.lower() in TERMINALS
            and (
                name == "type"
                and re.search(r"[\r\n]", text)
                or name == "key"
                and any(ENTER in step for step in key_steps(text) or [])
            )
            and (shown := self._terminal_now()) is not None
        ):
            if terminal.prompt_in(shown[1]) is not None:
                self._in_program.discard(shown[0])
            if shown[0] not in self._in_program:
                self._started[shown[0]] = (shown[1], self.clock())

    def _runs_at_once(
        self, action: str, data: dict
    ) -> tuple[tuple, terminal.Prompt | None, list[str]] | None:
        """Which commands does this action run in the terminal at once?

        Returns (tab, empty prompt before it, commands). None: not known for sure, then the card
        comes as always. Every line is a command of its own.
        """
        self._unclear = "Windows liest das Terminal nicht"
        if (shown := self._terminal_now()) is None:
            return None
        tab, text = shown
        if action == "befehle":
            return tab, terminal.prompt_in(text), list(data["befehle"])
        draft: Any = data.get("entwurf")
        typed_at = (
            self._empty_prompt[1]
            if self._empty_prompt is not None and self._empty_prompt[0] == tab and draft
            else None
        )
        # The terminal shows what was typed only bit by bit, one that was just opened only after a
        # second
        if typed_at is not None:

            def is_there() -> bool:
                nonlocal text
                text = new[1] if (new := self._terminal_now()) is not None and new[0] == tab else ""
                return terminal.is_typed(text, typed_at, draft[1])

            self._wait(is_there, DRAFT_S, interval=0.03)
        before = (
            draft[1] if typed_at is not None and terminal.is_typed(text, typed_at, draft[1]) else ""
        )
        prompt = typed_at if before else terminal.prompt_in(text)
        if typed_at is not None and not before:
            # an empty prompt would not mean here that nothing stands before it
            self._unclear = "das eben Getippte ist nicht zu sehen"
            return None
        if action == "type":
            lines = re.split(r"\r\n|\r|\n", before + data.get("text", ""))[:-1]
        elif (
            action == "key"
            and key_steps(data.get("text") or "") == [frozenset({ENTER})]
            and (data.get("repeat") or 1) == 1
            and before
        ):
            lines = [before]
        else:
            self._unclear = "kein Befehl aus diesem Auftrag in der Zeile"
            return None
        lines = [line.strip() for line in lines if line.strip()]
        self._unclear = "keine leere Eingabezeile" if prompt is None else "kein ganzer Befehl"
        return (
            (tab, prompt, lines)
            if prompt is not None
            and lines
            and all(terminal.is_complete(line, prompt.shell) for line in lines)
            else None
        )

    def _how_to_run(
        self, action: str, data: dict, target: Target
    ) -> tuple[str, list[terminal.Assessment], tuple, list[str]] | None:
        """How the commands of this action may run.

        Returns ("frei", "selbst" or "frage", the commands, what _runs_at_once saw, what may still
        run after it without a new card). None: the ordinary card counts here.
        """
        if target.process.lower() not in TERMINALS or action not in ("befehle", "type", "key"):
            return None
        self._unclear = "Auftrag ohne Taste"
        easy, free_hand = self._terminal_is_easy(), self._valid_free_hand()
        is_theirs = easy or free_hand is not None
        if (
            not (is_theirs or action == "befehle" or self._approved_next[1])
            or (seen := self._runs_at_once(action, data)) is None
        ):
            self.log.write("befehle_unklar", grund=self._unclear)
            return None
        tab, prompt, commands = seen
        # what the user can surely undo: without a card, otherwise visible for a second
        at_once = "frei" if self._is_theirs() else "selbst"
        rest = list(self._approved_next[1]) if self._approved_next[0] == tab else []
        how, assessed = (
            "frei",
            terminal.assess(
                commands,
                self._wording(),
                prompt,
                target.title,
                tab in self._redefined,
                tab in self._foreign_folder,
                self._disk(),
            ),
        )
        for x in assessed:
            if rest and rest[0] == x.command:
                rest.pop(0)
            elif (
                not is_theirs or free_hand is not None and self._command_excluded(x, free_hand)
            ):  # without the key, only the user's yes at the card allows anything
                how = "frage"
            # "Yes to everything": it only tidies, and nothing is overwritten by it
            elif (
                free_hand is not None and x.tidies is not None and free_hand.covers(x.tidies.kinds)
            ):
                how = at_once if how == "frei" else how
            elif (
                x.kind == "genannt"
                and easy
                and prompt is not None
                and self._self_count.get(x.command, 0) < ASKED_FOR_TIMES
            ):
                how = "selbst" if how == "frei" else how
            elif x.kind != "liest":
                how = "frage"
        return how, assessed, seen, list(commands) if action == "befehle" else rest

    def _commands_approved(
        self, assessed: list[terminal.Assessment], tab: tuple, rest: list[str]
    ) -> None:
        self._approved_next = (tab, rest)
        for x in assessed:
            if x.kind == "genannt":
                self._self_count[x.command] = self._self_count.get(x.command, 0) + 1
            self._created |= (
                {ntpath.normcase(path) for path in x.tidies.created}
                if x.tidies is not None
                else set()
            )
            if terminal.redefines(x.command):
                self._redefined.add(tab)
            if (foreign := terminal.leaves_folder(x.command, self._wording())) is not None:
                (self._foreign_folder.add if foreign else self._foreign_folder.discard)(tab)

    def _command_card(
        self, assessed: list[terminal.Assessment], tab: tuple, prompt: terminal.Prompt | None
    ) -> tuple[str, str]:
        """On top what the commands do, then what is delicate about it, then all the commands."""
        from ..common.texts import T, card_texts

        reasons = [
            T(f"befehl.{reason}")
            if reason != "push"
            else terminal.what_leaves(
                next(x.folder for x in assessed if x.reason == "push"),
                T,
                any("git commit" in x.command for x in assessed),
            )
            for reason in dict.fromkeys(x.reason for x in assessed if x.reason)
        ]
        shell = prompt.shell if prompt is not None else ""
        if not self.card_policy.explains():
            in_words = []
        elif self._names_still_mean_the_same(assessed, tab):
            in_words = [commands_in_words.series_in_words([x.command for x in assessed], shell, T)]
        else:
            in_words = [T("wort.unklar")]
        return card_texts(
            "Im Terminal ausführen", "\n\n".join([*in_words, *reasons, _listed(assessed)])
        )

    @staticmethod
    def _length_in_words(assessed: list[terminal.Assessment], content: str) -> int:
        """How many characters of the card stand before the commands."""
        return len(content) - len(_listed(assessed))

    def _command_question(
        self, assessed: list[terminal.Assessment], tab: tuple, prompt: terminal.Prompt | None
    ) -> str:
        """The question that is said aloud for it. "": the usual one."""
        from ..common.texts import T

        if not self.card_policy.explains() or not self._names_still_mean_the_same(assessed, tab):
            return ""
        decisive = next((i for i, x in enumerate(assessed) if x.reason), 0)
        shell = prompt.shell if prompt is not None else ""
        return commands_in_words.question_aloud([x.command for x in assessed], decisive, shell, T)

    def _names_still_mean_the_same(self, assessed: list[terminal.Assessment], tab: tuple) -> bool:
        """After "Set-Alias git ..." nobody knows any more what "git pull" does."""
        return tab not in self._redefined and not any(
            terminal.redefines(x.command) for x in assessed
        )
