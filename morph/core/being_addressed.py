"""Is the user talking to Morph right now? Then it falls silent and listens."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

from ..audio import unanswered_calls
from ..audio.voice import URGENT, could_be_own_voice
from ..common.texts import T
from .console import say

if TYPE_CHECKING:
    from ..tasks.building_together import BuildingTogether

# if the user began the sentence while Morph was listening without its name, they may finish it: a
# whole recording (hearing.WITHOUT_KEY_MAX_S) and recognising it
FINISH_S = 32.0
# after letting go of the key: this long it still counts as in the middle of interrupting
INTERRUPT_S = 1.0


class BeingAddressed:
    """Notices the user's voice and stops talking over it."""

    def _interjection(self, text: str, own: bool) -> bool:
        """A sentence without Morph's name while it is working: does it count because they are
        building together right now?
        """
        building = self.building_together()
        return building is not None and building.hears(text, own)

    def building_together(self) -> BuildingTogether | None:
        """Building together step by step (building_together.py), if that is switched on."""
        tools = getattr(self, "tools", None)
        return None if tools is None else tools.features.building_together

    def _still_busy(self, direct: bool = True) -> None:
        """The user speaks while a task is running: never discard that silently.

        Said aloud only if the sentence surely was for Morph (key or "Morph"; in mode "always" it
        may be a video), at most every 15 s and without the word stop (otherwise it would hear
        itself); otherwise only the bubble.
        """
        self.log.write("ignoriert", grund="Auftrag läuft noch")
        unanswered_calls.show(self, T("blase.noch_dran"))
        if direct and time.monotonic() - getattr(self, "_said_busy_at", -1e9) > 15:
            self._said_busy_at = time.monotonic()
            self.voice.say(T("noch_dran"))

    def _too_long(self, seconds: float) -> None:
        """From the ear: a recording with the talk key was too long (45 s or more) and does not
        count.

        That is said instead of silently doing nothing. If the key is stuck (46 s), the key loop
        says it.
        """
        self.log.write(
            "ignoriert", grund="Sprechtaste zu lange gehalten", sekunden=round(seconds, 1)
        )
        if getattr(self.talk_key, "is_stuck", False):
            return
        sentence = T("taste.zu_lang")
        say(f"  ! {sentence}")  # already in the language that is set
        self.bubble(T("blase.zu_lang"), red=True)
        # they have just talked for 45 seconds, and nothing of it arrived
        with self.meant_as(URGENT):
            self.voice.say(sentence)

    def fall_silent(self) -> None:
        """The user interrupts (talk key or wake word): silent at once, and nothing more of this
        answer.

        An explanation halts and waits for their sentence (Lessons._wait_for_sentence).
        """
        if not self.interrupts():
            self._interrupted_task, self._interrupted_last = (
                self.work if self.is_only_talking() else None,
                time.monotonic(),
            )
        if getattr(self, "stream", None) is not None and self.is_busy():
            self.stream.interrupt(self.voice.silence)
        else:
            self.voice.silence()
        if getattr(getattr(self, "tools", None), "explaining", False):
            self.tools.interrupted.set()

    _speaking_number, _called_until = None, 0.0
    # the recording that began with its name; the one in which only the name was said so far; the
    # one that is being recognised right now and was for Morph
    _name_first_number = _name_only_number = _coming_number = None

    def is_talking_to_it(self) -> bool:
        """Is the user talking to Morph without the key right now?

        Then the figure listens as with the talk key: as soon as its name was said in the running
        sentence, and after "Morph" alone or its own question for as long as the answer lasts.
        Other sound without its name never counts, and with the recording it is over.
        """
        ear = self.ear
        # it is waiting for the answer, also across pauses for thought
        if (
            (conversation := self._conversation()) is not None
            and conversation.is_waiting
            and ear is not None
            and not self.voice.speaking.is_set()
        ):
            return self._ear_should_listen()
        # only "Morph": in a moment it listens on anyway
        if self._coming_number is not None and self._coming_number == self._name_only_number:
            return ear.is_recording(self._coming_number)
        number = ear.running_sentence() if hasattr(ear, "running_sentence") else None
        return number is not None and (
            number == self._speaking_number
            or ear.running_sentence(without_own=True) is not None
            and self._still_awake(number)
        )

    def _sentence_is_coming(self) -> bool:
        """A sentence for Morph is over but not recognised and handed on yet: the figure thinks
        instead of resting briefly.
        """
        return self._coming_number is not None and self.ear.is_recording(self._coming_number)

    def _still_awake(self, number: int | None = None) -> bool:
        """Does a sentence without the name count right now ("Morph" alone before it, or the answer
        to Morph's question)?

        What matters is when it began, not when it ended: a long answer was silently lost otherwise.
        And never one that began before Morph even asked: that was said to somebody else, only the
        recognition took long. number: the recording, otherwise that of the sentence that is being
        handed on.
        """
        since = getattr(self.ear, "began_at", {}).get(
            getattr(self, "_sentence_number", None) if number is None else number
        )
        return self.began(number) < getattr(self, "_awake_until", 0) and (
            since is None or since >= getattr(self, "_awake_from", 0)
        )

    def _answers_at_once(self, text: str) -> bool:
        """Is this the answer to the question Morph is asking right now or has just asked, although
        its own voice is on the recording as well?

        People answer over the last word. Its echo only ever consists of its own words, and it ends
        with its voice. With Morph's name in front the sentence counts anyway.
        """
        from ..language.understanding import without_wake_word
        from ..tasks.everyday import ECHO_S, LEAD_IN_S

        wake_words = self.config["ohr"]["weckwoerter"]
        began = getattr(self.ear, "began_at", {}).get(getattr(self, "_sentence_number", None))
        if (
            began is None
            or (asked := self.everyday.asked_at()) is None
            or began < asked - LEAD_IN_S
            or self.acts_freely()
            or without_wake_word(text, wake_words) is not None
        ):
            return False
        end, quiet = getattr(self, "_sentence_end_now", None), self.voice.quiet_since()
        if end is not None and quiet is not None and end - quiet > ECHO_S:
            return True
        return not could_be_own_voice(text, self.voice.words_since(began), wake_words)

    def began(self, number: int | None = None) -> float:
        """When the sentence that is being handed on (or the recording) began; now if it is typed or
        that would be too long ago.
        """
        now = time.monotonic()
        since = getattr(self.ear, "began_at", {}).get(
            getattr(self, "_sentence_number", None) if number is None else number, now
        )
        return since if now - since < FINISH_S else now

    def user_is_talking(self) -> bool:
        """Is the user talking to Morph right now? Then it does not interrupt them; what it does
        goes on.

        With the key, after the wake word (also recognised in the middle of the sentence), after
        "Morph" alone and when answering a question.
        """
        ear, now = self.ear, time.monotonic()
        if ear is None or getattr(self.talk_key, "is_stuck", False):
            return False
        if self.talk_key() or ear.recognising_key.is_set() or now < self._called_until:
            return True
        if (number := self._speaking_number) is not None:
            if ear.is_recording(number):
                return True
            self._speaking_number = None
        # in mode "always" it can also be the television: only briefly
        awake = (
            now < getattr(self, "_awake_until", 0)
            or self._conversation() is not None
            or self.hears_everything()
            and now - ear.began_at.get(ear._number, -1e9) < 6
        )
        return bool(awake and ear.talking())

    def called(self, text: str, number: int | None, echo: bool, prepare: bool = True) -> bool:
        """From the ear (thread of the recogniser), in the middle of the sentence: was Morph's name
        said?

        Then it is silent at once, not only when the sentence is over. echo: it could be heard
        itself meanwhile; then the name also counts further back, unless it has just said it itself.
        prepare: begin with image and thinking ahead at once if nothing is running.
        """
        from ..language.understanding import from_wake_word, without_wake_word

        wake_words = self.config["ohr"]["weckwoerter"]
        if (from_wake_word if echo else without_wake_word)(text, wake_words) is None:
            return False
        if echo and any(
            time.monotonic() - moment < 12 and from_wake_word(sentence, wake_words) is not None
            for moment, sentence in tuple(getattr(self.voice, "said", ()))
        ):
            return False
        # only the whole sentence decides what counts for a card
        if getattr(self.approval_card, "open", False):
            return False
        if not echo:
            self._name_first_number, self._name_only_number = (
                number,
                number if without_wake_word(text, wake_words) == "" else None,
            )
        if self._speaking_number != number:
            self._speaking_number = number
            self.figure.check()
            # how quickly it can be seen: seconds since the first sound of the sentence
            if not echo:
                unanswered_calls.watch_of(self).name_heard(number)
                self.log.write(
                    "name_gehoert",
                    nach_s=round(
                        time.monotonic()
                        - getattr(self.ear, "began_at", {}).get(number, time.monotonic()),
                        2,
                    ),
                )
            if prepare and not echo and not self.is_busy():
                self._likely_number = number
                self.early_image()
                self.think_ahead(number)
                # otherwise there would be no partial sentence until the first pause, and whoever
                # speaks fluently makes none
                self._early_part(without_wake_word(text, wake_words), False, False, number)
            if self.voice.speaking.is_set() or getattr(self.tools, "explaining", False):
                self.log.write("hingehoert", hall=echo)
                self.fall_silent()
        return True

    _interrupted_task, _interrupted_last = None, 0.0

    def interrupts(self) -> bool:
        """Is the user interrupting right now, and was this task only talking?

        Until their sentence is recognised, seconds pass; for that long Claude begins nothing.
        """
        if (
            self._interrupted_task is None
            or self._interrupted_task is not self.work
            or not self.is_busy()
        ):
            return False
        if self.tools.user.is_talking():
            self._interrupted_last = time.monotonic()
        return time.monotonic() - self._interrupted_last < INTERRUPT_S

    def stop_quietly(self) -> None:
        """What Morph is explaining ends without "Stopped" and without wiping the board.

        It is the new sentence's turn.
        """
        self._ends_quietly = True
        self.stop.set()
        if getattr(self, "stream", None) is not None:
            self.stream.interrupt(self.voice.silence)
        else:
            self.voice.silence()
        self.log.write("unterbrochen", erklaerung=bool(getattr(self.tools, "explaining", False)))
