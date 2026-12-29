"""What Morph already does while the user is still speaking."""

from __future__ import annotations

import re
import time
from typing import TYPE_CHECKING

from ..common import configuration
from ..desktop import phone_calls

if TYPE_CHECKING:
    from ..brain.head_start import HeadStart


class EarlyStart:
    """Prepares a picture, stops early and starts what is surely wanted."""

    # -- quick start: what the ear knows already while the user speaks ----------------------------
    def partial_sentence(self, text: str, with_key: bool, own: bool, number: int | None) -> None:
        """What was heard so far, from the ear (thread of the recogniser), while the user is still
        speaking.

        From it come the emergency stop, preparing the first image and, with [versuche] frueh,
        opening a program that stands at the beginning of a longer sentence (head_start.py: only
        harmless things that it puts away again). Never tasks, never other fixed commands, never the
        card ("send it"): those only come from the final result (_handle_sentence).
        """
        from ..language.understanding import means_stop, without_uhm, without_wake_word

        try:
            text = without_uhm(text)
            rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
            if means_stop(said := rest if rest is not None else text):
                if not self._maybe_only_the_beginning(said):
                    self._stop_early(with_key, own, number)
                return
            if rest is not None and not with_key and not own:
                self.called(text, number, False, prepare=False)
            elif rest is None and not with_key:
                self._not_called_after_all(number)
                if self.quiet.is_on:  # prepare nothing for a sentence that is none of its business
                    return
            if self._task_is_likely(text, rest, with_key, own):
                self._likely_number = number
                self.early_image()
                # without key and wake word only as an answer to its question; never in mode
                # "always": that can be the television
                if with_key or rest is not None or not self.always_listens():
                    self.think_ahead(number)
            self._early_part(
                text if rest is None and (with_key or self._just_called(number)) else rest,
                with_key,
                own,
                number,
            )
        except Exception as error:  # noqa: BLE001 - never hold up the recogniser
            self.log.write("fehler_teilstueck", grund=repr(error)[:200])

    @property
    def early_start(self) -> HeadStart | None:
        """Harmless things already while the user speaks (head_start.py, experiment); None if it is
        off: then the file is never loaded.
        """
        if not configuration.experiment_on(self.config, "frueh"):
            return None
        if getattr(self, "_early_start", None) is None:
            from ..brain.head_start import HeadStart

            self._early_start = self.tools.features.early_start = HeadStart(self)
        return self._early_start

    def _early_part(self, rest: str | None, with_key: bool, own: bool, number: int | None) -> None:
        """Let the ear write along once more right away ("Open Spotify and ...") if it is worth it.

        That is for commands at the beginning of a longer sentence.
        """
        try:
            if (
                not self.first_try.is_trying
                and (early := self.early_start) is not None
                and early.partial(rest, with_key, own, number)
            ):
                self.ear.once_more(number)
        except Exception as error:  # noqa: BLE001 - only a head start
            self.log.write("fehler_frueh", grund=repr(error)[:200])

    def _just_called(self, number: int | None) -> bool:
        """Was "Morph." alone said right before this sentence?

        Then it counts for Morph without the name.
        """
        return self.began(number) < getattr(self, "_called_until", 0.0)

    def _early_done(self, text: str, with_key: bool, number: int | None) -> None:
        """The sentence is there (empty: it became none): does what was begun during speaking still
        hold?
        """
        # also if the user is just switching it off
        if (
            number is None
            or (early := self.early_start or getattr(self, "_early_start", None)) is None
        ):
            return
        from ..language.understanding import without_wake_word

        try:
            rest = without_wake_word(text, self.config["ohr"]["weckwoerter"]) if text else ""
            early.sentence_done(
                text if rest is None and (with_key or self._just_called(number)) else rest or "",
                number,
            )
        except Exception as error:  # noqa: BLE001 - the sentence itself goes first
            self.log.write("fehler_frueh", grund=repr(error)[:200])

    def said_stop_itself(self) -> bool:
        """Was there a "Stop" in what Morph itself said aloud in the last seconds ("«Stop»
        cancels")?

        Only then can a "Stop" that was heard be its own voice. It used to take everything shortly
        after its voice as its own, and "Stop, wrong session" was lost.
        """
        from ..language.understanding import norm

        spoken = getattr(self.voice, "spoken", None)
        if spoken is None:  # unknown: as careful as before
            return True
        now = time.monotonic()
        return any(
            re.search(
                r"\b(?:stop\w*|halt|anhalt\w*|aufhör\w*|hör|cancel\w*|abort)\b", norm(sentence)
            )
            for moment, sentence in spoken
            if now - moment < 20
        )

    def _not_called_after_all(self, number: int | None) -> bool:
        """With more sound, its name is no longer at the beginning of the sentence: it was misheard,
        so the figure stops listening.
        """
        if number is None or number != self._name_first_number or number != self._speaking_number:
            return False
        self._speaking_number = self._name_first_number = None
        self.log.write("verhoert_name")
        return False

    def _maybe_only_the_beginning(self, text: str) -> bool:
        """Is "Stop ..." at a waiting card only the beginning? With "... asking me" it means the
        opposite.

        While the card waits, Morph does nothing that would have to be halted; a few tenths of a
        second later the whole sentence says what is meant. A plain "Stopp", Escape and the stop key
        always halt at once, and while Morph is working so do "Hör auf" and "Stop".
        """
        from ..language.understanding import norm

        card, leader = self.approval_card, getattr(self, "_swarm_leader", None)
        return (
            bool(getattr(card, "open", False))
            and getattr(card, "counting", False) is not True
            and not (leader is not None and leader.is_running)
            and re.search(
                r"\bhör\w*\s+(?:\w+\s+){0,2}auf(?:\s+(?:damit|mit|zu)\b.*)?$|\bstop$", norm(text)
            )
            is not None
        )

    def _stop_early(self, with_key: bool, own: bool, number: int | None) -> None:
        """Emergency stop already before the end of the sentence.

        Never from its own voice: not if the recording was made during or shortly after its voice,
        and without the key not while it speaks. Once per recording, and only if something is
        running that can be halted (task, helpers, card); otherwise the final result deals with it
        as before.
        """
        voice = self.voice
        speaking = any(
            getattr(voice, name, None) is not None and getattr(voice, name).is_set()
            for name in ("speaking", "sounding")
        )
        if (own or speaking and not with_key) and self.said_stop_itself():
            self.log.write(
                "ignoriert", grund="Stopp im Mitgeschriebenen, vielleicht die eigene Stimme"
            )
            return
        if getattr(self, "_early_stop", (None, 0.0))[0] == number:
            return
        if not (
            self.is_busy()
            or getattr(self.approval_card, "open", False)
            or phone_calls.just_called(getattr(self, "tools", None))
        ):
            return
        self._early_stop = (number, time.monotonic())
        self._stopped_at = getattr(self.ear, "began_at", {}).get(number, self._stopped_at)
        self.log.write("notstopp_frueh", taste=with_key)
        self.emergency_stop()

    def _task_is_likely(self, text: str, rest: str | None, with_key: bool, own: bool) -> bool:
        """Will this sentence probably become a task?

        Talk key, "Morph" in front, shortly after "Morph" alone, or in mode "always" two words
        that do not look made up. Never from its own voice, never while a task is running or a card
        is open.
        """
        from ..language.understanding import is_hallucination

        if self.is_busy() or getattr(self.approval_card, "open", False):
            return False
        if with_key:
            return True
        if own:
            return False
        if rest is not None or self._surely_awake():
            return True
        return self.always_listens() and len(text.split()) >= 2 and not is_hallucination(text)

    def pause_in_sentence(self, with_key: bool, own: bool, number: int | None) -> None:
        """From the thread of the ear: the user pauses (perhaps the sentence is over) or lets go of
        the talk key. Returns at once.

        If a task is likely, take the first image now, while the recogniser is working.
        """
        if self.is_busy() or getattr(self.approval_card, "open", False):
            return
        if with_key or (
            not own
            and (
                getattr(self, "_likely_number", None) == number
                or self.hears_everything()
                or self._surely_awake()
            )
        ):
            self.early_image()

    def early_image(self) -> None:
        """Prepare the first image and the windows in the background (toolbox.prepare).

        The next task takes it if it is fresh and nothing has changed. Off with [gehirn] vorab_bild
        = false.
        """
        if not self.config["gehirn"].get("vorab_bild", True) or self.is_busy():
            return
        self.tools.prepare_in_background()
