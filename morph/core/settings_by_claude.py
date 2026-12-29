"""What Claude may change about Morph, and what the user is asked about first."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from ..common import configuration, naming
from ..common.texts import T, current_language
from ..safety.card_exemptions import LIKE_KEY, OVERHEARD
from .console import say

if TYPE_CHECKING:
    from ..common.settings_catalog import Setting
    from ..language.understanding import Command

# which fixed sentences Claude triggers with `einstellung`, was = befehl: those that concern Morph
# itself and make no task for Claude out of it. A task would otherwise count as the user's own word,
# and what they "asked for themselves" goes out without a card. If one holds free text
# (CLAUDE_WITH_TEXT), every word of it has to come from the user's sentences, otherwise the program
# asks and shows all of it
CLAUDE_COMMANDS = frozenset(
    """
        abseits arbeitsschirm aussehen beenden chat denken dran eigene einrichtung groesse grund
        hier hilfe karten knapp kontingent konto kosten mikrofon modell name ohr persistent
        pruefdich schlaf schnell schwarm_modell schwarm_weg schwarm_zu speicher sprache stand still
        stimme stoppuhr tafel vergleich videomodus weg wischen zahlwoerter zeigdich zettel version
        """.split()
)
CLAUDE_WITH_TEXT = frozenset({"gewohnheit", "dauer", "bleib", "ablauf"})
FILLER_WORDS = frozenset(
    """
        du sie ich er es wir der die das den dem des ein eine einen einem einer und oder bis dass in
        im an am auf aus zu zum zur mit von vom für ist sind hast hat habe haben wird werden mir
        mich dir dich sich immer jetzt ab als so wie bitte the a an and or to of in on at for with
        it its is are you i me my your until till that this always from now please
        """.split()
)
NEGATED = re.compile(
    r"\b(?:nicht|nichts|nie|niemals|kein\w*|ohne|ausser|not|don\s?t|never|no|without|except)\b"
)
NOT_A_COMMAND = {
    "frei": "Diesen festen Satz gibt es nicht. In `anleitung` nachsehen. Ist es gar keiner, "
    "erledigen Sie es mit Ihren anderen Werkzeugen.",
    "leer": "In name fehlt der feste Satz.",
    "stopp": "Zum Anhalten hören Sie einfach auf und sagen den Schlusssatz.",
    "ordner": "Dafür gibt es `ordner` mit tu.",
    "unterlagen": "Dafür gibt es `ordner` mit tu und suche.",
    "warum": "Was der Nutzer an einer Karte oder ohne Karte erlaubt, sagt nur er selbst.",
}
FOR_GOOD = re.compile(
    r"\b(?:immer|ab\s+(?:jetzt|sofort|heute|nun)|von\s+(?:jetzt|nun)\s+an|zukünftig|künftig|"
    r"in\s+zukunft|dauerhaft|grundsätzlich|standard\w*|jedes\s+mal|always|from\s+now\s+on|"
    r"permanent\w*|by\s+default|every\s+time)\b",
    re.I,
)


def _other_ending(first: str, second: str) -> bool:
    """Are these the same German verb in another form ("leg" and "legen", "mach" and "macht")?"""
    shorter, longer = sorted((first, second), key=len)
    return (
        len(shorter) >= 3
        and longer.startswith(shorter)
        and longer[len(shorter) :] in ("e", "en", "n", "t", "st", "est")
    )


class SettingsByClaude:
    """Checks whether a change comes from the user's own words before applying it."""

    def claude_changes(self, what: str, value: Any) -> str:
        """For the tool `einstellung`: change something as with the fixed commands, and the user
        sees it.

        A change to the paid API is said aloud as well (in video mode only in the bubble), and again
        at the end of the task.
        """
        if (
            self.chat.task_from_chat
        ):  # whatever it is: the model, the account and the paid API as well
            return "Abgelehnt: Das stellt nur der Nutzer selbst um, nicht ein Chat."
        if what in ("satz", "befehl"):
            from ..language.understanding import understand

            command = understand(value, wake_words=self.config["ohr"]["weckwoerter"])
            if what == "befehl" and command.kind not in CLAUDE_COMMANDS | CLAUDE_WITH_TEXT:
                return "Nicht getan: " + NOT_A_COMMAND.get(
                    command.kind,
                    "Das ist ein Auftrag wie jeder andere. Erledigen Sie ihn gleich selbst, mit "
                    "Ihren anderen Werkzeugen.",
                )
            # "Watch: ..." from Claude's mouth, and that is still switched off
            if (experiment := self.not_yet_on.needed_by(command)) is not None:
                return self.not_yet_on.from_claude(
                    experiment.id, sentence=value, is_users_own=self._user_wants_that(command)
                )
            # holds at once, also for the rest of this task
            if command.kind == "videomodus" and self._may_at_once(
                level := self.everyday._ask_level(command)
            ):
                self.log.write(
                    "claude_umgestellt", was="satz", wert=value, stufe=level, weg=self.way
                )
                sentence = self.video_mode_now(command.parts[0] == "an")
                return (
                    sentence
                    if sentence == T("video.geht_nicht")
                    else f"Schon geschehen, der Nutzer liest gerade: «{sentence}» War das alles, "
                    f"antworten Sie nur mit OK."
                )
            if (
                command.kind == "arbeitsschirm"
                and command.parts[0] != "maus"
                and not self._for_good()
            ):
                return self.tools.only_now_on(command.parts[0])
            self._after_task = [*self._after_task, value]
            return (
                "Das Programm stellt es gleich nach diesem Auftrag um und sagt es dem Nutzer "
                "selbst. War das alles, antworten Sie nur mit OK, ohne Erklärung und ohne "
                "Frage."
            )
        if what == "einzeln":
            return self._single_setting(*value)
        before = self.way
        sentence = self.change_setting(what, value)
        say(T("claude.umgestellt", satz=sentence))
        if what == "weg" and self.way == "api" and before != "api":
            self._mention_api = True
            self.bubble(T("claude.api"))
            self.voice.say(T("claude.api"))
        else:
            self.bubble(T("claude.umgestellt", satz=sentence))
        self.log.write("claude_umgestellt", was=what, wert=value, weg=self.way)
        return sentence

    def _for_good(self) -> bool:
        """Does the user clearly want it for good?

        Once Claude made "Work on the main screen" for ever out of a single task, and from then on
        every window was fetched there. If the user only says yes, what Claude has just asked counts
        ("Should it always stay like that?").
        """
        sentences = list(self.tools.said)
        history = getattr(self.brain, "history", None)
        if sentences and history and self.everyday.answers_claude(sentences[-1]):
            sentences.append(str(history[-1][2]))
        return any(FOR_GOOD.search(sentence) for sentence in sentences)

    def _single_setting(self, setting: Setting, new_value: Any) -> str:
        """Change a setting from the window for which there is no sentence
        (settings_catalog.without_sentence).

        If it gives more rights or costs more, the program asks after the task first.
        """
        from ..common import settings_catalog
        from ..common.experiments import needs_real_key
        from ..language.no_modes import FollowUp

        if self.chat.task_from_chat:
            return "Abgelehnt: Das stellt nur der Nutzer selbst um, nicht ein Chat."
        # there is one after all: the same way, the same rules
        if sentence := next(
            (
                choice.sentence[0]
                for choice in setting.choices
                if choice.value == new_value and choice.sentence[0]
            ),
            "",
        ):
            return self.claude_changes("befehl", sentence)
        name, value = (
            setting.name[current_language() == "en"],
            settings_catalog.value_name(setting, new_value),
        )

        def change(with_key: bool | None = None) -> str:
            try:
                holds = settings_catalog.change(self, setting.id, new_value, anyway=True)
            except settings_catalog.InvalidValueError as error:
                return str(error)
            return T(f"einzeln.{holds}", name=name, wert=value)

        level = (
            "immer"
            if settings_catalog.would_allow_more(setting, new_value, self.config.values)
            else "einstellung"
            if configuration.settings_need_key(self.config)
            else ""
        )
        self.log.write(
            "claude_umgestellt", was="einzeln", wert=setting.id, stufe=level, weg=self.way
        )
        if self._may_at_once(level):
            sentence = change()
            self.bubble(sentence)
            return f"{sentence} War das alles, sagen Sie ihm das in einem kurzen Satz."
        self._after_task = [
            *self._after_task,
            FollowUp(
                f"{setting.id}={new_value}",
                lambda with_key: self.reply(change()),
                needs_real_key=setting.id == "ohr.frei_handeln"
                or needs_real_key(setting.id, new_value),
                question=T("einzeln.frage", name=name, wert=value),
            ),
        ]
        return (
            "Dafür braucht es noch sein Ja, das Programm fragt ihn gleich nach diesem Auftrag "
            "selbst. War das alles, antworten Sie nur mit OK, ohne Erklärung und ohne Frage."
        )

    _after_task: list = []

    def _may_at_once(self, level: str, command: Command = None) -> bool:
        """May Claude change that without asking back?

        What needs no key always, a setting only in a task that came with the key. Everything else
        (command) only if the user wants to be asked just for what matters and the task surely comes
        from them: then they have asked for it already, in whatever words. Never what needs the real
        key.
        """
        from ..language.understanding import only_real_key

        return (
            not level
            or bool(self._task_with_key)
            and (
                level == "einstellung"
                or command is not None
                and self._their_own_words()
                and not only_real_key(command)
            )
        )

    def _from_their_words(self, text: str, whole: bool = False) -> bool:
        """Does what Claude puts in here (a habit, a folder) come from the user's own sentences?

        Otherwise it may have been on a page, and the program asks first. For the name of a folder
        half is enough ("Numerik" for "Numerische Methoden"). whole: it becomes their word, so every
        word, even the shortest name, and no "not" more or less than theirs.
        """
        from ..content.documents import _words

        said = [plain for sentence in self.tools.said if (plain := " ".join(_words(sentence)))]
        their_words = {word for sentence in said for word in sentence.split()}
        words = [word for word in _words(text) if word not in FILLER_WORDS]
        found = sum(
            any(
                word == theirs
                or len(word) > 4
                and theirs[:5] == word[:5]
                or _other_ending(word, theirs)
                for theirs in their_words
            )
            for word in words
        )
        if whole:
            return (
                bool(words)
                and found == len(words)
                and bool(NEGATED.search(" ".join(_words(text))))
                is any(NEGATED.search(sentence) for sentence in said)
            )
        return bool(words) and 2 * found >= len(words)

    def _user_wants_that(self, command: Command) -> bool:
        """Did the user speak of this themselves? If not, the program always asks first.

        That holds for a name (it is the wake word afterwards or stands in every instruction to
        Claude), the setup (in it every sentence in the room counts for a while), what holds for
        ever or works alone for long, and Fable (twice as expensive). Persistent mode can be
        switched on with Morph's name, without the key, but only if they speak of it themselves.
        """
        if command.kind == "name" and command.parts[0] in ("dich", "mich"):
            return naming.named(command.parts[1], self.tools.said)
        if command.kind == "karten" and command.parts[0] == "wichtig":
            return any(
                re.search(
                    r"\bkarten?\b|\bcards?\b|\b(?:nach)?frag\w*|\bask\w*|\bbestätig\w*|"
                    r"\bconfirm\w*",
                    sentence,
                    re.I,
                )
                for sentence in self.tools.said
            )
        # holds for ever, or becomes a task with the user's rights
        if (
            command.kind in CLAUDE_WITH_TEXT
            and command.parts[:1]
            and command.parts[0] not in ("weg", "liste", "zurueck")
        ):
            free_text = " ".join(
                command.parts[1:] if command.kind in ("gewohnheit", "ablauf") else command.parts[:1]
            )
            return not free_text.strip() or self._from_their_words(free_text, whole=True)
        if command.kind == "modell" and command.parts[0] == "fable":  # twice as expensive
            return self._from_their_words("fable")
        # without a limit for time and cost per task. In their own words: "Keep at it, however long
        # it takes"
        if command.kind == "persistent" and command.parts[:1] == ("an",):
            from ..language.understanding import wants_to_keep_going

            return self._from_their_words("persistent") or any(
                wants_to_keep_going(sentence) for sentence in self.tools.said
            )
        return command.kind != "einrichtung" or any(
            naming.FROM_THE_START.search(sentence) for sentence in self.tools.said
        )

    def _change_after_task(self) -> None:
        """Change what Claude was asked to change (tool_list.FIXED_SETTINGS), after the task and by
        the program.

        If the task came with the key, it happens at once; otherwise, and always when it gives more
        rights, the program asks: a text on the screen could have made Claude do it.
        """
        from ..language.understanding import understand
        from ..tools.tool_list import FIXED_SETTINGS

        sentences, self._after_task = list(dict.fromkeys(self._after_task)), []
        to_ask = []
        for sentence in sentences:
            # a folder that they did not name themselves (folder_for_claude), or a setting
            # (self_adjusting.py): that holds at once if the task surely came from them
            if getattr(sentence, "action", None) is not None:
                if getattr(sentence, "level", None) is not None and self._may_at_once(
                    sentence.level
                ):
                    sentence.action(True)
                else:
                    to_ask.append(sentence)
                continue
            command = understand(sentence, wake_words=self.config["ohr"]["weckwoerter"])
            level = self.everyday._ask_level(command)
            self.log.write(
                "claude_umgestellt", was="satz", wert=sentence, stufe=level, weg=self.way
            )
            # "Stop asking" only comes from the user: if it was in a mail or on a page, it is not
            # even worth a question
            if command.kind == "karten" and not self._user_wants_that(command):
                continue
            if self._may_at_once(level, command) and self._user_wants_that(command):
                if sentence in FIXED_SETTINGS or command.kind == "name":
                    self.run_fixed(command)
                # every other fixed sentence goes its own way, as if they had said it with Morph's
                # name
                else:
                    self.everyday.note_for_later(
                        *(
                            (sentence, OVERHEARD)
                            if self._task_overheard
                            else (
                                f"{self.wake_name()}, {sentence}",
                                LIKE_KEY if self._task_with_key else False,
                            )
                        )
                    )
            else:
                to_ask.append(sentence)
        if to_ask and getattr(to_ask[0], "action", None) is not None:
            self.everyday._offer(
                to_ask[0], to_ask[0].question, level=getattr(to_ask[0], "ask_level", "immer")
            )
        elif to_ask:  # only one question at a time
            from ..common.settings_catalog import to_english

            sentence = to_english(to_ask[0]) if current_language() == "en" else to_ask[0]
            self.everyday._offer(
                sentence,
                self.everyday.question_for(
                    understand(sentence, wake_words=self.config["ohr"]["weckwoerter"]),
                    sentence,
                    400,
                ),
            )
