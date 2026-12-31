"""Every sentence the user says or types, and where it goes."""

from __future__ import annotations

import functools
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

from ..app import app_link
from ..audio import unanswered_calls
from ..audio.voice import ANSWER, wants_to_hear
from ..common import naming
from ..common import texts as textmodul
from ..common.texts import T
from ..desktop import screens
from ..graphics import motion
from ..language import quick_actions
from ..overlay import sticky_notes as zettelmodul
from ..overlay.going_away import WHAT_DID_YOU_SAY
from ..safety.card_exemptions import LIKE_KEY, OVERHEARD
from .console import say
from .speaking import _SPEECH

if TYPE_CHECKING:
    from ..language.understanding import Command

# if "Stop" came from the partial text already, the same recording does not trigger it again in the
# final result
EARLY_STOP_COUNTS_S = 5.0


def in_its_language(handle: Callable[..., None]) -> Callable[..., None]:
    """One sentence, one language: what follows from it at once (bubble, answer, offer, task) comes
    in the language that counts for it.
    """

    @functools.wraps(handle)
    def handled(self: Sentences, text: str, *args: Any, **kw: Any) -> None:
        with textmodul.in_language(self.sentence_language(text)):
            return handle(self, text, *args, **kw)

    return handled


class Sentences:
    """Hands a sentence to the part it is meant for."""

    def take_sentence(
        self,
        text: str,
        with_key: bool,
        recognition_s: float = 0.0,
        own: bool = False,
        sentence_end: float | None = None,
        how: str = "",
        number: int | None = None,
    ) -> None:
        """Take a sentence from the ear or the keyboard.

        sentence_end: when the user stopped speaking (time.monotonic, from the ear); None if typed.
        how: how the ear got the final result (mitschrift: recognised already while speaking, ganz:
        recognised as a whole after the end of the sentence).
        """
        from ..language.understanding import without_uhm

        text = without_uhm(text)
        if self._addressed is not None:
            self._addressed.sentence_comes()
        # ear and keyboard call from two threads
        with self._sentence_lock, unanswered_calls.watch_of(self).sentence(text, number):
            self._sentence_from = time.monotonic() if sentence_end is None else sentence_end
            try:
                if self.taken_back():  # recognised only now
                    self.no_sentence(number)
                    return
                # at the first start: Morph only shows what it understood
                if (trial := getattr(self, "_first_try", None)) is not None and trial.takes(
                    text,
                    with_key,
                    None if sentence_end is None else time.monotonic() - sentence_end,
                ):
                    self.no_sentence(number)
                    return
                # the measure bis_aktion_s; number: the recording
                self._sentence_end_now, self._sentence_how, self._sentence_number = (
                    sentence_end,
                    how,
                    number,
                )
                self._early_done(text, with_key, number)
                self._handle_sentence(text, with_key, recognition_s, own)
                self._not_a_stop_after_all(text, with_key, number)
            finally:
                self._sentence_from, self._coming_number = float("inf"), None
            watch = getattr(self, "_stopwatch", None)
            if (
                watch is not None
                and watch.get("laeuft")
                and watch.get("nr") == number
                and not watch.get("auftrag")
            ):
                # the sentence became no task (a fixed command, not meant for Morph)
                self._show_stopwatch("bereit")

    def _not_a_stop_after_all(self, text: str, with_key: bool, number: int | None) -> None:
        """Go on if Morph halted at half a sentence ("Stop ...") and the whole one means something
        else ("Stopwatch on").

        It still halts at once; here it goes on by itself where it was.
        """
        from ..language.understanding import STOP, do_not_send, means_stop, norm, without_wake_word

        early, moment = getattr(self, "_early_stop", (None, -1e9))
        sentence = without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text
        if (
            number is None
            or early != number
            or time.monotonic() - moment > EARLY_STOP_COUNTS_S
            or norm(sentence) in STOP
            or means_stop(sentence)
            or do_not_send(sentence)
        ):
            return
        self._early_stop = (None, -1e9)
        self.log.write("notstopp_irrtum", laenge=len(text))
        if (work := getattr(self, "work", None)) is not None and self.stop.is_set():
            work.join(2.0)  # it is just ending: only then is it certain what stays of it
        if self.tools.resume.stopped_by_mistake():
            # after what they really said. If Claude finished it meanwhile, it is dropped
            # (everyday._next)
            self.everyday.note_for_later(T("fort.weiter"), with_key)

    @contextmanager
    def exclusive_sentence(self) -> Iterator[None]:
        """For what must not run beside a sentence, such as a card or a task from a chat."""
        with self._sentence_lock:
            yield

    # when they last pressed the stop key or began to say a "Stop" that was recognised early
    _stopped_at = -1e9
    # when they finished the sentence that is being handed on right now
    _sentence_from = float("inf")

    def taken_back(self) -> bool:
        """Did the stop key come after the sentence that is being handed on right now?

        About a second passes until it is recognised and understood. Nothing is running then that
        could halt, and exactly this sentence is meant.
        """
        if self._stopped_at <= self._sentence_from:
            return False
        self.log.write("ignoriert", grund="vor dem Stopp gesagt")
        return True

    def read_console(self) -> None:
        """Lines typed in Morph's window count like something spoken with the key: tasks and "send
        it".
        """
        # this is how the app asks for it when one clicks "Switch off" or "End" there: it is clear
        # then what is meant
        from ..app.app import QUIT

        for line in sys.stdin:
            if line.strip():
                try:
                    if line.strip() == QUIT:
                        self.end()
                    elif not app_link.take(self, line.strip()):  # a click in a window of the app
                        self.take_sentence(line.strip(), True)
                except Exception as error:  # noqa: BLE001
                    self.log.write("fehler_satz", grund=repr(error)[:300])
                    say(T("kon.fehler", fehler=repr(error)))
        # the app is gone (crashed, killed): without it Morph would go on listening invisibly,
        # beside the next one
        if __import__("os").environ.get("DIRIGENT_APP_PID", "").isdigit():
            self.end()

    @in_its_language
    def _handle_sentence(
        self, text: str, with_key: bool, recognition_s: float = 0.0, own: bool = False
    ) -> None:
        from ..language.no_modes import FollowUp
        from ..language.understanding import (
            WINDOW_PARTS,
            Command,
            from_wake_word,
            is_hallucination,
            is_long_task,
            listens_again,
            understand,
            without_wake_word,
        )

        end = getattr(self, "_sentence_end_now", None)
        self._sentence_overheard = free = with_key is OVERHEARD
        if self._is_not_for_it(text, with_key is True):
            return
        # what Morph itself answers to it right away, they then want to hear
        _SPEECH.gefragt = wants_to_hear(
            without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text
        )
        if (
            without_wake_word(text, self.config["ohr"]["weckwoerter"]) is None
            and self._not_called_after_all(getattr(self, "_sentence_number", None))
            and not (self.always_listens() or own or self._still_awake())
        ):
            self.bubble(T("blase.nichts_verstanden"))  # the figure was listening: never silent
        # its name was said already in the middle of the sentence
        called = (
            not with_key
            and self._speaking_number is not None
            and self._speaking_number == getattr(self, "_sentence_number", None)
        )
        waiting = getattr(self.voice, "is_waiting", False)
        self._was_called = self.listens_freely() and self._just_called(
            getattr(self, "_sentence_number", None)
        )
        self._speaking_number, self._called_until = None, 0.0
        # before it, Morph itself could still be heard
        if called and without_wake_word(text, self.config["ohr"]["weckwoerter"]) is None:
            text = from_wake_word(text, self.config["ohr"]["weckwoerter"]) or text
        # does it count like one with the key? with_key stays what it really was; played later
        # (noted), it is LIKE_KEY already
        counts_as = with_key or (
            OVERHEARD if free else LIKE_KEY if self.like_key(text, own) else False
        )
        # for run_task(): a countdown only with the key (countdown_nur_mit_taste)
        self._with_key_now = bool(counts_as)
        self.log.write(
            "satz",
            taste=with_key is True,
            erkennung_s=recognition_s,
            laenge=len(text),
            eigen=own,
            **({"frei": True} if free else {}),
            **(
                {
                    "seit_satzende_s": round(time.monotonic() - end, 2),
                    "wie": getattr(self, "_sentence_how", ""),
                }
                if end is not None
                else {}
            ),
        )
        if not with_key and not own and self.for_app.is_test_call(text):
            return
        from ..language.understanding import STOP, norm

        if norm(without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text) in STOP:
            number, moment = getattr(self, "_early_stop", (None, -1e9))
            if (
                number is not None
                and number == getattr(self, "_sentence_number", None)
                and time.monotonic() - moment < EARLY_STOP_COUNTS_S
            ):
                # not "Stopped" twice
                self.log.write("ignoriert", grund="Stopp schon aus dem Mitgeschriebenen")
                return
            self.emergency_stop()  # also while a card is open
            return
        if self.everyday.stop_and(text, counts_as, own):  # "Stop, take the other lecture"
            return
        # "Done" and "Discard" only with the key or the wake word: a video says that too
        if getattr(self, "recording", None) is not None and not own:
            from ..language.understanding import RECORDING_DISCARD
            from ..tasks.learned_routines import says_done

            rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
            if says_done(norm(rest or text)) or norm(rest or text) in RECORDING_DISCARD:
                if with_key or rest or time.monotonic() < getattr(self, "_awake_until", 0):
                    self._recording_sentence(rest or text)
                else:
                    self.everyday._show_buttons(
                        FollowUp("", lambda with_key: self._recording_sentence(rest or text)),
                        T(
                            "soll.verwerfen"
                            if norm(rest or text) in RECORDING_DISCARD
                            else "soll.fertig"
                        ),
                        alone=True,
                    )
                return
            if understand(text, wake_words=self.config["ohr"]["weckwoerter"]).kind == "stopp":
                self.emergency_stop()
                return
        # before card and running task: it also works if Morph hangs
        if self._ending_sentence(text, with_key is True, own):
            return
        if self._guide_hears(text, counts_as, own):
            return
        if self._conversation_hears(text, with_key, own):
            return
        if self._card_in_the_way(text, with_key, own, recognition_s):
            return
        if (
            self.approval_card.open
            and not with_key
            and (sentence := self._answer_without_key(text, own)) is not None
        ):
            if sentence:
                self.card_mail.put((sentence, True, recognition_s))
            return
        if self._countdown_hears(text, with_key, own, recognition_s):
            return
        # before everything that only asks whether Morph itself was speaking meanwhile
        if (
            self.approval_card.open
            and not with_key
            and (yes := self._yes_with_name(text, own)) is not False
        ):
            if yes:
                self.card_mail.put(("abschicken", True, recognition_s))
            return
        if self._plan_hears(text, with_key is True, own):
            return
        # from here on this is no echo and needs no name: the rights were decided before
        answers = not with_key and self._answers_at_once(text)
        own = own and not answers
        always = (self.always_listens() or free) and not with_key
        # its sentence is still waiting until the user has finished: then it is surely not its own
        # voice
        sounding = self.voice.speaking.is_set() and not waiting
        # noted, and now it is its turn: that Morph is still talking says nothing about the sentence
        # any more
        played_later = self.everyday.is_replaying
        if always and (own or sounding) and not (called or played_later or answers):
            # Mode "always": what Morph hears while it is speaking itself (or shortly after) is
            # probably its own voice. Then only "Stop" (above) counts, otherwise it would give
            # itself tasks. The talk key interrupts as always.
            if not self._interjection(text, own):
                self.log.write("ignoriert", grund="eigene Stimme")
            return
        if self.voice.speaking.is_set():
            if (
                not (with_key or played_later or answers)
                and without_wake_word(text, self.config["ohr"]["weckwoerter"]) is None
                and (sounding or not always and time.monotonic() > getattr(self, "_awake_until", 0))
            ):
                self._interjection(text, own)
                # while Morph is speaking, only what begins with "Morph" counts: otherwise it hears
                # itself
                return
            self.fall_silent()  # interrupting: "Morph, ..." or the talk key
        # only that shows for sure that the user is there; a sentence without the key can come from
        # the television
        if counts_as:
            self._last_seen = time.monotonic()
        if self.approval_card.open:
            from ..language.understanding import approval_word, brakes

            if (
                not (with_key or brakes(text) or approval_word(text))
                and without_wake_word(text, self.config["ohr"]["weckwoerter"]) is None
            ):
                # otherwise Morph would say "Not understood" to every sentence in the room
                self.log.write("ignoriert", grund="Gespräch während einer Karte")
                return
            self.card_mail.put(
                (
                    without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text,
                    with_key and not self._before_the_card(),
                    recognition_s,
                )
            )
            return
        # surely meant for Morph
        direct = not free and (with_key or answers or self._counts_without_name(text))
        self._with_wake_name = False
        # if its new name was said for the first time, the old one no longer works
        naming.name_heard(self, text)
        if not with_key:
            rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
            self._with_wake_name = rest is not None and not free
            direct = direct or rest is not None and not free
            if rest is None:
                if not always and (own or not direct):
                    if not self._interjection(text, own):
                        self._maybe_addressed(text, own)
                    return  # not meant for Morph, or the echo of its own question back
                # it only still listens because they have just built together
                if (
                    not always
                    and (building := self.building_together()) is not None
                    and building.afterwards
                    and building.does_not_count(text, own)
                ):
                    return
                rest = text
            elif not rest:
                # only "Morph": the next sentence counts, the figure listens for 8 s
                self._awake_until = self._called_until = time.monotonic() + 8
                self.figure.awake(8)
                if self._addressed is not None:
                    self._addressed.in_contact("", True)
                # and now it is called
                tools: Any = getattr(self, "tools", None)
                if getattr(tools, "_away", None) is not None and tools.was_sent_away():
                    self.go("her")
                return
            text = rest
        if self._addressed is not None:
            self._addressed.in_contact(text, with_key is True or self._with_wake_name)
        if getattr(self, "_awake_until", 0):
            self._awake_until = 0
            self.figure.no_longer_awake()
        slept = self.figure.asleep
        if with_key is True and not self.controls.is_muted():  # the key wakes it from sleep as well
            if self.ear and self.listens_along():
                self.ear.listening.set()
            self.figure.sleep(False)
        # explanations only with the key: otherwise a video could talk into the routine
        if getattr(self, "recording", None) is not None:
            if counts_as:
                self._recording_sentence(text)
            return
        # otherwise it would run as an ordinary task
        if with_key is True and self.circles.has_any() and is_long_task(text):
            self.circles.take()
        if with_key is True and self.circles.has_any():
            from ..overlay import circled_area

            if (area := self.take_circled_area()) is not None:
                text = circled_area.question(text)
                say(T("kon.markierung", text=text))
                if self.is_busy():
                    self._still_busy()
                else:
                    self.run_task(text, None, area)
                return
        # while Morph is working, "Once more" means the running task: that becomes clear when it is
        # its turn. "Run it again" in front of a model that is there: it should run
        if (
            direct
            and not self.is_busy()
            and motion.command_for(self, Command("frei", text), text).kind == "frei"
        ):
            text = self.once_more.hear(text, self.config["ohr"]["weckwoerter"])
        # what it only wrote in the edge, and of that perhaps only the beginning
        if (
            direct
            and self.quiet.text
            and WHAT_DID_YOU_SAY.match(norm(text))
            and (said := self.quiet.take())
        ):
            with self.meant_as(ANSWER):
                self.reply(said)
            return
        command = understand(
            text,
            lambda name: (
                self.apps.find(name) is not None
                or (name not in WINDOW_PARTS and self.hands.find_window(name) is not None)
            ),
            self.config["ohr"]["weckwoerter"],
        )
        # "Let it run", and something on the board can run
        command = motion.command_for(self, command, text)
        # no model on the board: "From above" or "Turn it" means something else
        if command.kind == "raum" and not self.tools.has_model(*command.parts):
            command = type(command)("frei", text)
        # "Show it on the left", and no board is there
        if command.kind == "tafel" and command.parts[0] == "es" and not self.tools.board_is_there():
            command = type(command)("frei", text)
        command = self._board_meant(command, text)
        # they are building: not the whole board
        if (
            command.kind in ("wischen", "tafel")
            and self.is_busy()
            and (building := self.tools.features.building_together) is not None
            and building.means_the_last(
                command,
                without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text,
                bool(with_key) or self._with_wake_name,
                own,
                bool(counts_as),
            )
        ):
            return
        # "Make an image of it", and nothing is there
        if command.kind == "kopie" and not self.tools.has_drawing(command.parts[0]):
            command = type(command)("frei", text)
        command = self._wipe_or_look(command, text)
        # "Switch the microphone on again": Morph knows which one
        if (
            slept
            and direct
            and command.kind in ("frei", "weiter")
            and listens_again(without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text)
        ):
            self.run_fixed(Command("weiter", text))
            return
        if command.kind == "frei":
            from ..language.understanding import colour_command, turn_speed
            from ..overlay.board import wanted_colour

            # "Turn it", and then only "Slower"
            if (
                (speed := turn_speed(norm(text), only=True))
                and time.monotonic() - self.tools.turned_at < 20
                and self.tools.has_model("drehe")
            ):
                command = type(command)("raum", text, ("drehe", speed))
            # "Make the yeast red", and there is exactly one on the board
            if (colour := colour_command(norm(text))) and self.tools.can_colour(colour[0]):
                command = type(command)("farbe", text, colour)
                wish = wanted_colour(norm(text))
                if wish and (substitute := wish[2]):  # the board does not have "purple"
                    self.bubble(T("farbe.statt", wort=substitute, farbe=T(f"farbe.{colour[1]}")))
        # "Tick the milk", "Cross out the second", "Show me your steps"
        command = zettelmodul.as_note_command(self, command, text, bool(counts_as))
        # "Scroll down", "Go to Chrome": without Claude if nothing else can be meant right now
        command = quick_actions.applies(self, command, text, direct)
        # "File the lecture as always": a learned routine without calling it that
        command = self.no_modes.interpret(command, text)
        # "Play for me": what it can do without thinking
        command = self._meant_reflex(command, text)
        # "Yes" is enough for a question back
        if (
            always
            and command.kind in ("frei", "leer", "dank")
            and (
                len(text.split()) < 2
                and not self.everyday.expects_answer()
                or is_hallucination(text)
            )
        ):
            # Mode "always": a single word is mostly no task (a cough, "um", "yes"), and Whisper
            # makes up sentences out of noise, like "Untertitel im Auftrag des ZDF". Fixed commands
            # ("Stop", "sleep") count all the same.
            self.log.write(
                "ignoriert",
                grund="zu kurz" if len(text.split()) < 2 else "Erkennung erfunden",
                laenge=len(text),
            )
            return
        say(f"> {text}")
        if self._plan_answer(command, text, with_key is True, bool(counts_as) or free, end):
            return
        if (
            command.kind not in ("stopp", "tafel", "raum", "farbe", "kopie")
            and not self.everyday.is_for_offer(text)
            and self.chat.takes(command, text, with_key is True)
        ):
            # an answer to "Which chat?" or a sentence for the chat that is listening right now
            return
        # noted, offered or answered at once
        if self.everyday.takes(command, text, counts_as, direct):
            return
        self.once_more.fixed(command, text)
        if command.kind == "stopp":
            self.emergency_stop()
        # also in the middle of the explanation: it stays at this step until they say "Go on"
        elif command.kind in ("tafel", "raum", "farbe"):
            self.tools.linger()
            self.run_fixed(command)
            self.tools.interrupted.clear()
        # in a thread of its own: a screenshot may have to wait, and "Stop" should be heard
        # meanwhile
        elif self.copies_on_the_side(command):
            threading.Thread(
                target=textmodul.keeping_language(self.run_fixed), args=(command,), daemon=True
            ).start()
            self.tools.interrupted.clear()
        elif self.is_busy():
            self._still_busy(direct)
        # not_yet_on: "Call Alex", and that is still switched off
        elif command.kind == "leer" or self.not_yet_on.offer_for(command, text, counts_as):
            pass
        elif self.everyday.is_closed(command, counts_as):
            self.everyday._without_key(command, text, not free)
        elif command.kind == "chat":
            self.chat.command(command)
        elif command.kind in ("ordner", "ablauf", "gewohnheit"):
            self._knowledge_command(command, text)
        elif command.kind == "zettel" and command.parts[0] in ("weg", "zurueck"):
            # if there is no such note, perhaps something else is meant: then Claude
            self.run_task(text, command)
        elif command.kind in (
            "wischen",
            "zettel",
            "schlaf",
            "weiter",
            "kosten",
            "kontingent",
            "speicher",
            "persistent",
            "weg",
            "modell",
            "schnell",
            "konto",
            "denken",
            "schwarm_zu",
            "ohr",
            "stoppuhr",
            "schwarm_weg",
            "schwarm_modell",
            "videomodus",
            "zahlwoerter",
            "karten",
            "arbeitsschirm",
            "mikrofon",
            "aussehen",
            "groesse",
            "name",
            "einrichtung",
        ):
            self.run_fixed(command)
        else:
            from ..tasks.habits import is_correction, log_correction

            history = getattr(getattr(self, "brain", None), "history", None)
            if (
                counts_as
                and command.kind == "frei"
                and history
                and is_correction(text)
                and getattr(self, "_corrections", None) is not None
            ):
                log_correction(
                    self._corrections,
                    str(history[-1][1]),
                    str(history[-1][2]),
                    self.tools.done,
                    text,
                )
                self.log.write("korrektur")
            self.run_task(text, command if command.kind != "frei" else None)

    def _board_meant(self, command: Command, text: str) -> Command:
        """Does "Make it bigger" or "Into the middle" mean the board? If one is there, yes,
        otherwise what it always meant.

        "As before again" means it if they have just changed it.
        """
        from ..language.understanding import THIS_BEFORE, norm, without_wake_word

        if command.kind not in ("aussehen", "tafel"):
            return command
        tools, rest = self.tools, without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text
        # "Board as before again" means otherwise: the old look
        if (
            command.kind == "aussehen"
            and THIS_BEFORE.match(norm(rest))
            and tools.board_was_changed()
        ):
            return type(command)("tafel", text, ("das", "vorher"))
        if command.kind != "tafel" or command.parts[0] != "das":
            return command
        if command.parts[1] == "vorher":
            holds = tools.board_was_changed() and "nochmal" not in norm(rest)
        else:
            # "Bigger or smaller?" asked Claude
            holds = tools.means_board_now() and not self.everyday.answers_claude(rest)
        return command if holds else type(command)("frei", text)

    def _wipe_or_look(self, command: Command, text: str) -> Command:
        """Does "Take that away" mean a drawing or the look? Without a drawing it means something in
        the window, so Claude.

        With one it means wiping, also "Can you take that away?".

        "Dark" is for the board if one is there or has just been talked about.
        """
        from ..language.understanding import (
            THIS_AWAY,
            WIPE_WORD,
            mere_look,
            norm,
            without_wake_word,
        )

        if command.kind not in ("frei", "wischen"):
            return command
        tools, rest = (
            getattr(self, "tools", None),
            without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text,
        )
        text_norm = norm(rest)
        if tools is None:
            return command
        if command.kind == "wischen":
            notes = getattr(self, "notes", None)
            nothing_there = (
                time.monotonic() - self._wiped_at > 20
                and not getattr(tools, "drawings", ())
                and not (notes is not None and notes.by_name and notes.visible)
                and not WIPE_WORD.search(text_norm)
            )
            return type(command)("frei", text) if nothing_there else command
        if getattr(tools, "drawings", ()) and THIS_AWAY.match(text_norm):
            return type(command)("wischen", text)
        # "Which colour, light or dark?" asked Claude
        if (look := mere_look(rest)) and (
            time.monotonic() - self._look_since < 120
            or tools.board_is_there()
            and not self.everyday.answers_claude(rest)
        ):
            return type(command)("aussehen", text, (look,))
        return command

    def called_by_name(self, text: str) -> bool:
        """From alltag: only "Morph", with the key or typed, and Morph has not asked anything.

        That calls it as without the key (_handle_sentence) and is no task; only "Hello Morph"
        still gets a greeting.
        """
        from ..language.understanding import norm

        if self.tools.was_sent_away():
            self.go("her")
        if norm(text).split()[0] in ("hallo", "hello", "hi"):
            return False
        if self.ear is not None and self.ear.listening.is_set():
            self._awake_until = self._called_until = time.monotonic() + 8
            self.figure.awake(8)
        # without the key it hears nothing right now: then it does not show that it is listening
        # either
        else:
            self.bubble(T("blase.bereit"))
        return True

    def _before_the_card(self) -> bool:
        """Was it recognised slowly, or was the key already down when this card came?

        Then the "send it" was not for the card.
        """
        von = getattr(self.ear, "began_at", {}).get(
            getattr(self, "_sentence_number", None), getattr(self, "_sentence_end_now", None)
        )
        return von is not None and von < getattr(self.approval_card, "since", -1e9)

    def _card_in_the_way(self, text: str, with_key: bool, own: bool, recognition_s: float) -> bool:
        """Take "Go away" while a card is there: that means no, and then Morph goes.

        As a wish for the draft it would reach Claude otherwise. If they said it before the card was
        there, it stays. "Come here" says nothing to it: it comes along and waits there.
        """
        from ..language.understanding import norm, without_wake_word

        rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
        where_to = (
            ""
            if own or not self.approval_card.open or not (with_key or rest)
            else screens.go_command(norm(rest or text))
        )
        if where_to not in ("weg", "hier"):
            return False
        before = self._before_the_card()
        if before or where_to == "hier":
            self.go(where_to)
            if where_to == "weg":
                self.tools.to_the_card(True)
            # never run out while they are saying something: it waits for them now
            if self.approval_card.counting:
                self.card_mail.put((rest or text, False, recognition_s))
        else:
            self.card_mail.put(("nein", with_key, recognition_s))
            self.go("weg")
        self.log.write("karte_im_weg", davor=before)
        return True

    def _countdown_hears(self, text: str, with_key: bool, own: bool, recognition_s: float) -> bool:
        """Stop a countdown: every sentence that can be understood counts for that.

        Also without key and wake word, and also into its own voice (Ear.spoken_over): halting only
        makes it safer. What is only its own voice does not count, except a short "No" or "Wait"
        since it has been counting: with a headset only the user sounds like that, speaking into an
        announcement.
        """
        from ..language.understanding import approval_word, brakes, is_unclear, without_wake_word

        if with_key or getattr(self.approval_card, "counting", False) is not True:
            return False
        sentence = without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text
        if (
            own
            and getattr(self, "_sentence_number", None) not in getattr(self.ear, "spoken_over", ())
            and not (
                approval_word(sentence) in ("nein", "warte")
                and (getattr(self, "_sentence_end_now", None) or -1e9)
                >= getattr(self.approval_card, "since", 1e9)
            )
        ):
            return False
        if not (brakes(sentence) or is_unclear(sentence)):
            return False
        self.card_mail.put((sentence, False, recognition_s))
        return True

    def take_circled_area(self) -> tuple[int, int, int, int] | None:
        """What the user has circled, in real pixels; used up with this.

        On the screen where the last stroke ended: the eyes may be on another one, they belong to
        the task that is running or ran last.
        """
        from ..overlay import circled_area

        strokes = self.circles.take()
        end = next((stroke[-1] for stroke in reversed(strokes) if stroke), None)
        screen = self.tools.screen_at(*end) if end is not None else None
        return circled_area.rectangle(strokes, screen or self.eyes.screen())

    _circle_timer = None

    def _ask_soon(self, seconds: float = 2.5) -> None:
        """Only circled and said nothing: then "What is that?" counts soon.

        Only one clock ever runs, otherwise Morph would ask twice.
        """
        if self._circle_timer is not None:
            self._circle_timer.cancel()
        self._circle_timer = timer = threading.Timer(seconds, self._only_circled)
        timer.daemon = True
        timer.start()

    def _only_circled(self) -> None:
        from ..overlay.circled_area import STANDARD_QUESTION

        if not self.circles.has_any() or self.is_busy():
            return
        ear = self.ear
        # they are saying something to it after all, it is only not recognised yet
        if (
            self.talk_key()
            or ear is not None
            and (ear.recognising_key.is_set() or ear.sentences.unfinished_tasks)
        ):
            self._ask_soon(0.5)
            return
        self.take_sentence(T("markierung.frage") or STANDARD_QUESTION, True)
