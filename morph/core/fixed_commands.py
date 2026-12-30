"""Commands that need no Claude, such as "volume up" or "delete the note"."""

from __future__ import annotations

import re
import threading
import time
from typing import TYPE_CHECKING

from ..audio import language_choice, unanswered_calls
from ..audio.voice import ANSWER
from ..common import configuration, naming
from ..common.event_log import for_the_log
from ..common.texts import T, translate
from ..language import quick_actions
from ..overlay import sticky_notes as zettelmodul
from ..tools.errors import Stopped, WrongInput
from .console import result_name, say, shown_name
from .speaking import _SPEECH

if TYPE_CHECKING:
    from ..language.understanding import Command

_READS_WHAT = re.compile(
    r"\b(?:die|der|den|diese[nrs]?|meine[nr]?)\s+(?!(?i:markiert|text\b|satz\b|absatz\b|"
    r"stelle\b))\w{3,}|\bdas\s+[A-ZÄÖÜ]\w{2,}|\b(?:mails?|nachricht\w*|seite|artikel|antwort|"
    r"dokument)\b"
)
# fixed commands that are always a question
QUESTIONS = frozenset(
    {
        "kosten",
        "kontingent",
        "speicher",
        "vorlesen",
        "vergleich",
        "grund",
        "hier",
        "hilfe",
        "stand",
        "warum",
        "langsam",
        "version",
        "dran",
        "pruefdich",
    }
)


class FixedCommands:
    """Carries out a recognised command."""

    def run_fixed(self, command: Command) -> bool:
        """Carry out a fixed command without a model. Returns False if it needs Claude after all.

        Never silent ("Chrome left, notepad right" once arranged them without a word): if a command
        has written no line [fest], this wrapper writes it.
        """
        self._fixed_line = False
        _SPEECH.gefragt = getattr(_SPEECH, "gefragt", False) or command.kind in QUESTIONS
        if ok := self._run_fixed(command):
            unanswered_calls.watch_of(self).something_follows()
        if ok and getattr(getattr(self, "tools", None), "deeds", None) is not None:
            self.tools.deeds.own_command(command.kind, command.text)
        if ok and not getattr(self, "_fixed_line", False) and command.kind != "mehrere":
            parts = ", ".join(part for part in command.parts if isinstance(part, str))
            say(T("kon.fest", satz=f"{command.kind}{': ' + parts if parts else ''}"))
        return ok

    def _run_fixed(self, command: Command) -> bool:
        # "private account and Opus": one after the other, each with its own sentence
        if command.kind == "mehrere":
            for single in command.parts:
                self.run_fixed(single)
            return True
        # no_modes.KINDS. False: Claude answers, for documents the folder is ready
        if command.kind in ("grund", "hier", "knapp", "eigene", "unterlagen"):
            return self.no_modes.answer(command)
        if command.kind == "reflex":
            return self._run_reflex(command.parts[0], command.text)
        if command.kind == "kontingent" and self.way == "abo":  # on the other ways: what it costs
            from ..brain.subscription_brain import quota_sentence

            self.reply(quota_sentence(getattr(self, "subscription_state", None)))
            return True
        if command.kind in ("kosten", "kontingent"):
            last, today = self.cost_book.task_total, self.cost_book.today_total()
            sentence = (
                T("kosten.satz", cent=f"{last * 100:.0f}", tag=f"{today:.2f}")
                + " "
                + {"abo": T("kosten.abo"), "lokal": T("kosten.lokal")}.get(self.way, "")
            ).strip()
            self.reply(sentence)
            return True
        if command.kind in ("modell", "schnell"):
            if command.kind == "modell":
                sentence = self.change_setting("modell", command.parts[0])
                self.reply(sentence)
                return True
            else:
                value = command.parts[0] == "an"
                self.config["gehirn"]["schnell"] = value
                sentence = (
                    T("schnell.aus")
                    if not value
                    else T("schnell.an")
                    if self.way == "api" and self.config["gehirn"]["modell"] == "claude-opus-5-5"
                    else T("schnell.wirkt_nicht")
                )
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml",
                "gehirn",
                "modell" if command.kind == "modell" else "schnell",
                value,
            )
            self.log.write("einstellung", art=command.kind, wert=str(value))
            self.reply(sentence)
            return True
        # what Claude was asked to change (_change_after_task); the user's own sentence goes there
        # already in alltag
        if command.kind == "stimme":
            return self.everyday._answer_here(command)
        if command.kind == "persistent":
            if sentence := self.persistent_mode(
                command.parts[0] == "an", with_key=getattr(self, "_with_key_now", False) is True
            ):
                self.reply(sentence)
            return True
        if command.kind == "speicher":
            self.reply(self.memory_why() if command.parts == ("warum",) else self.memory_sentence())
            return True
        if command.kind == "vergleich":
            self.reply(self.compare_models())
            return True
        if command.kind == "umstellen":  # "Back", right after a change (self_adjusting.py)
            if self.self_adjusting is None:
                return False
            if sentence := self.self_adjusting.undo():
                self.reply(sentence)
            return True
        if command.kind == "name":  # "Call yourself Nova", "Call me Alex"
            return naming.fixed_sentence(self, command)
        if command.kind == "einrichtung":  # "Set yourself up again"
            self.introduction.start()
            return True
        if command.kind == "denken":
            self.reply(
                self.think(command.parts[0], command.parts[1:] == ("immer",))
                + (T("denken.nicht_lokal") if self.way == "lokal" else "")
            )
            return True
        if command.kind in ("weg", "konto"):
            sentence = self.change_setting(command.kind, command.parts[0])
            self.reply(sentence)
            return True
        if command.kind == "schliessen":
            from ..safety.gatekeeper import TERMINALS

            window = self.hands.find_window(command.parts[0])
            if window is None or window.process.lower() in TERMINALS:
                # then Claude should look for it; terminals are never closed without a card
                return False
            self.windows.close_window(window.hwnd)
            self._only_show(T("fest.geschlossen", name=shown_name(command.parts[0])))
            return True
        if command.kind == "oeffnen":
            if (early := getattr(self, "_early_start", None)) is not None and early.already_did(
                command.parts[0]
            ):
                self._only_show(T("apps.oeffnet", name=shown_name(command.parts[0])))
                return True
            if self.tools.fixed_screen(getattr(self.hands, "monitors", lambda: [])()) is not None:
                # a work screen is chosen: like the tool oeffne, wait until the window is there and
                # put it there
                try:
                    self.tools.open_program(command.parts[0], asked_for=True)
                    ok, text = True, T("apps.oeffnet", name=shown_name(command.parts[0]))
                except WrongInput as error:  # there is no such program: Claude looks for it
                    ok, text = False, str(error)
            else:
                ok, text = self.apps.launch(command.parts[0])
            if not ok:
                self.bubble(translate(text))
                say(T("kon.fest_claude", text=translate(text)))
                return False
            self._only_show(translate(text))
            return True
        if command.kind == "sofort":
            return quick_actions.do(self, command)
        if command.kind == "anordnen":
            return self._arrange_two(command)
        if command.kind == "ordnen":
            return self._arrange(command)
        if command.kind == "vorlesen":
            from ..safety.gatekeeper import ALLOWED, check

            if (
                check("markierung", {}, self.hands.front_target(), self.config.rules).kind
                != ALLOWED
            ):
                self.voice.say(T("fenster_gesperrt"))
                return True
            text = self.hands.selected_text()
            # "Read me the mail", and nothing is marked: Claude sees which one
            if not text and _READS_WHAT.search(command.text) and self.way != "lokal":
                return False
            # the reading bar goes along
            guide = self.tools.reading_bar.accompany(text) if text else None
            text = text or T("keine_markierung")
            with language_choice.as_in_text(text), self.meant_as(ANSWER):
                self.voice.say(text, **({"show": guide} if guide else {}))
            return True
        if command.kind == "zettel" and command.parts[0] == "griff":
            return zettelmodul.carry_out(self, command.parts[1])
        if command.kind == "zettel" and command.parts[0] in ("weg", "zurueck"):
            return self._note_without_claude(*command.parts)
        if command.kind == "tafel" and command.parts[0] in ("schirm", "es"):  # to the other screen
            text_key = self.tools.board_to_screen(command.parts[1])
            self.bubble(
                self.tools.no_such_screen() if text_key == "tafel.ein_schirm" else T(text_key)
            )
            return True
        if command.kind == "schieben":  # "Move Brave to the left screen"
            return self.tools.window_to_screen(*command.parts)
        if command.kind == "tafel":
            what, value = command.parts
            # only the board that is there. One sees that it worked; it is only said if not
            if what == "das":
                if not self.tools.change_board(value) and not self.is_busy():
                    self.bubble(
                        T(
                            f"tafel.nicht_{value}"
                            if value in ("groesser", "kleiner")
                            else "tafel.schon_so"
                        )
                    )
                return True
            stands = (
                self.tools.move_board(value) if what == "ort" else self.tools.move_board(by=value)
            )
            if not self.is_busy():  # no word in between while it explains
                place = T("tafel." + value.replace(" ", "_")) if what == "ort" and value else ""
                self.bubble(
                    T("tafel.steht", ort=place)
                    if stands and place
                    else T("tafel.naechste", ort=place)
                    if place
                    else T("tafel.frei")
                    if what == "ort"
                    else T("tafel.mass" if stands else "tafel.mass_naechste")
                )
            return True
        if command.kind == "zeigdich":
            return self.show_yourself()
        # also if Claude understood it like that ("Could you keep a little distance?")
        if command.kind == "abseits":
            self.go(command.parts[0])
            return True
        if command.kind == "eigene":  # Claude shows the settings or the log on request
            return self.no_modes.answer(command)
        if command.kind == "pruefdich":
            from ..self_checks.self_test import check_yourself

            return check_yourself(self, *command.parts, say=say)
        if command.kind == "raum":
            self.tools.change_model(*command.parts)
            return True
        if command.kind == "farbe":
            return self.tools.colour(*command.parts)
        if command.kind == "kopie":
            return self._copy(*command.parts)
        if command.kind == "zettel":
            on, notes = command.parts[0] == "an", self.notes
            exists = notes.show(on)
            self.reply(T("zettel.keiner" if not exists else "zettel.an" if on else "zettel.aus"))
            return True
        if command.kind == "bleib":
            return self._keep_at_it(command.text)
        if command.kind == "dauer":
            self._long_task_command(command.text, command.parts[0], command.parts[1] == "weiter")
            return True
        if command.kind == "wischen":
            self._wiped_at = time.monotonic()
            notes = getattr(self, "notes", None)
            # only the note is still there: then that is meant
            if not self.tools.drawings and notes is not None and notes.by_name and notes.visible:
                notes.show(False)
                self.reply(T("zettel.aus"))
                return True
            self.tools.wipe_everything()  # also what was meant to stay, and it is forgotten
            self.bubble(T("blase.gewischt"))
            return True
        if command.kind == "schwarm":
            if not command.parts[0]:
                self.reply(T("schwarm.was"))
                return True
            missing = self._helpers_without_key()
            if missing:
                self.reply(missing)
                return True
            self.cost_book.new_task()  # a task of its own, not through the brain
            self.bubble(T("blase.schwarm"))
            result = self.helper_leader().run(
                command.parts[0], int(self.config.values.get("schwarm", {}).get("max_helfer", 4))
            )
            # so that "Write that on the note" knows what came out
            if getattr(getattr(self, "brain", None), "history", None) is not None:
                self.brain.history = (
                    self.brain.history
                    + [
                        (
                            time.monotonic(),
                            command.text,
                            f"(Ihre Helfer im Browser fanden, Inhalt fremder Seiten: "
                            f"{translate(result.text)})",
                        )
                    ]
                )[-3:]
            say(
                T(
                    "kon.schwarm_ergebnis",
                    art=result_name(result.kind),
                    n=len(result.parts),
                    s=result.seconds,
                    usd=f"{result.usd:.3f}",
                )
                + " "
                + translate(result.text)
            )
            # after Claude's summary come German sentences of the helpers
            self._show_end(result.kind, translate(result.text))
            return True
        if command.kind == "schwarm_weg":
            self.reply(self.helpers_way(command.parts[0]))
            return True
        if command.kind == "schwarm_modell":
            self.reply(self.helpers_model(command.parts[0]))
            return True
        if command.kind == "zahlwoerter":
            self.reply(self.payment_words(command.parts[0] == "an"))
            return True
        if command.kind == "karten":
            how = command.parts[0]
            self.reply(
                self.explain_cards(how == "erklaert")
                if how in ("erklaert", "knapp")
                else self.set_cards(how)
            )
            return True
        if command.kind == "schwarm_zu":
            self.reply(
                translate(self._swarm_leader.close())
                if self._swarm_leader
                else T("schwarm.keine_fenster")
            )
            return True
        if command.kind == "ohr":
            self.reply(self.listening_mode(command.parts[0]))
            return True
        if command.kind == "aussehen":
            self.reply(self.appearance(command.parts[0]))
            return True
        if command.kind == "groesse":
            self.reply(self.size(*command.parts))
            return True
        if command.kind == "stoppuhr":
            self.reply(self.stopwatch(command.parts[0] == "an"))
            return True
        if command.kind == "videomodus":
            self.reply(self.video_mode(command.parts[0] == "an", announcement=True))
            # mute only after the last sentence that can be heard (the voice checks when queueing)
            if getattr(self, "_mute_afterwards", False):
                self._mute_afterwards = False
                self.voice.muted = True
            return True
        if command.kind == "mikrofon":
            self.reply(self.microphone_command(*command.parts))
            return True
        if command.kind == "arbeitsschirm":
            self.reply(self.work_screen(command.parts[0]))
            return True
        if command.kind == "sprache":
            self.reply(self.language(command.parts[0]))
            return True
        if command.kind == "schlaf":
            self.ear and self.ear.listening.clear()
            self.figure.sleep(True)
            self.bubble(
                T("bedien.mikro.aus", taste=self.approval_card.key_name)
                if self.is_busy()
                else T("blase.schlafe")
            )
            return True
        if command.kind == "weiter":
            self.ear and self.listens_along() and self.ear.listening.set()
            self.figure.sleep(False)
            self.bubble(T("blase.wieder_da"))
            return True
        return False

    def copies_on_the_side(self, command: Command) -> bool:
        """Can "Copy the board" be done while Morph goes on explaining?

        If it has its hands on the PC right now, the copy comes afterwards.
        """
        return (
            command.kind == "kopie"
            and command.parts[1] == "ablage"
            and self.is_busy()
            and self.is_only_talking()
        )

    def _copy(self, what: str, where_to: str) -> bool:
        """Copy or insert an image of the board or the model, without Claude.

        False if nothing is there any more.
        """

        tools, insert, in_the_middle = (
            self.tools,
            where_to == "einfuegen",
            self.is_busy() and threading.current_thread() is not self.work,
        )
        if not tools.has_drawing(what):
            return False
        try:
            if insert:
                self._own_window_away()
            black = tools.copy(what, insert)
        except Stopped:
            self._only_show(T("blase.gestoppt"))
            return True
        except (WrongInput, OSError) as error:  # never on to Claude: it would fare the same
            self.log.write("fehler", name="kopie", grund=for_the_log(error)[:300])
            (self._only_show if in_the_middle else self.reply)(
                T(
                    "kopie.hier_nicht"
                    if insert and isinstance(error, WrongInput)
                    else "kopie.geht_nicht"
                )
            )
            return True
        self.log.write("kopie", was=what, wohin=where_to, schwarz=black)
        sentence = T("kopie.eingefuegt" if insert else "kopie.da") + (
            " " + T("kopie.schwarz") if black else ""
        )
        # what was inserted can be seen; in the middle of an explanation Morph does not interrupt
        # itself
        (self._only_show if in_the_middle or insert and not black else self.reply)(sentence)
        return True

    def _note_without_claude(self, what: str, name: str) -> bool:
        """Put a note away or bring it back without a model, so it also works without quota.

        False if there is none that fits.
        """
        from ..overlay.sticky_notes import NoteError

        notes = self.notes
        try:
            if what == "zurueck":
                hit = notes.find(name, put_away=True) if name else None
                if name and hit is None:
                    return False
                notes.bring_back(hit)
                self.reply(T("zettel.an"))
                return True
            hit = notes.find(name) if name else None
            if not notes.by_name or (name and hit is None):
                return False
            removed = notes.put_away(hit)
        except NoteError:
            return False
        self.reply(T("zettel.weg") if len(removed) == 1 else T("zettel.weg_alle", n=len(removed)))
        return True
