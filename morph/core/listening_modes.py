"""When Morph listens: only to its name, always, or freely (see free_talk.py)."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from ..audio import voices
from ..common import configuration, naming
from ..common.texts import T
from ..safety.card_exemptions import OVERHEARD

if TYPE_CHECKING:
    from ..audio.free_talk import Turn


class ListeningModes:
    """Changes the listening mode and knows what each one allows."""

    def _ear_should_listen(self) -> bool:
        """Should the ear listen without the key?

        For Morph (immer_zuhoeren) or in mode "always", unless it sleeps ("sleep") or a full-screen
        game is running.
        """
        # also while it is quiet: it should hear its name
        return bool(
            self.listens_along()
            and not self.figure.asleep
            and not getattr(self, "_in_a_game", False)
        )

    def _ear_back_on(self) -> None:
        if self.ear is not None and self._ear_should_listen() and not self.ear.listening.is_set():
            self.ear.listening.set()
            self.log.write("ohr_zurueck", grund="war nach dem Auftrag aus")

    # -- listening: only for "Morph" or always ---------------------------------------------------
    def always_listens(self) -> bool:
        """Mode "always": every spoken sentence is a task, without "Morph"."""
        return self.config["ohr"].get("modus", "morph") == "immer"

    # -- talking freely (free_talk.py): Morph understands from the situation whether it is meant ---
    _addressed = None  # free_talk.FreeTalk while mode "free" is on
    # does the sentence that is being handed on come from free talk (card_exemptions.OVERHEARD)?
    _sentence_overheard = False
    _task_overheard = False  # and the running task, or did somebody talk into it like that?
    _was_called = False  # was only its name said right before this sentence?

    def listens_freely(self) -> bool:
        """Mode "free": Morph listens along and understands from the context whether it is meant."""
        return self.config["ohr"].get("modus", "morph") == "frei"

    def acts_freely(self) -> bool:
        """Does it also act, or only show when it feels addressed?

        Showing is the default; only an explicit true in [ohr] frei_handeln changes it.
        """
        return self.listens_freely() and self.config["ohr"].get("frei_handeln") is True

    def listens_along(self) -> bool:
        """Is the microphone open without the key as well?"""
        return bool(
            self.config["ohr"]["immer_zuhoeren"] or self.always_listens() or self.listens_freely()
        )

    def maybe_overheard(self) -> bool:
        """May the running task not have come from the user at all: in mode "always", or without
        Morph's name and without the key?

        Then cards wait, and there are no rights.
        """
        return self.always_listens() or self._task_overheard

    def set_up_addressed(self) -> None:
        """At the start and after every change.

        In the other modes nothing of it is loaded, and no sentence goes out.
        """
        on = self.listens_freely() and self.ear is not None
        if on is (self._addressed is not None):
            return
        if not on:
            old, self._addressed = self._addressed, None
            threading.Thread(target=old.close, daemon=True).start()
            return
        from ..audio.free_talk import ApiWay, Asker, FreeTalk, SubscriptionWay

        ways = {
            "abo": SubscriptionWay(
                configuration.data_folder(),
                self.wake_name,
                lambda: self.config["gehirn"].get("konto", "privat"),
                on_limits=self._remember_quota,
            ),
            "api": ApiWay(lambda: self.client, lambda: self.cost_book, self.wake_name),
        }
        asker = Asker(
            ways,
            lambda: self.way,
            lambda: getattr(self, "subscription_state", None),
            lambda kind: self.log.write("gemeint_fehler", art=kind),
        )
        self._addressed = FreeTalk(self, asker)
        threading.Thread(target=asker.warm_up, daemon=True).start()

    def _maybe_addressed(self, text: str, own: bool) -> None:
        """A sentence without name and key that nobody else took: in mode "free" Morph considers on
        the side whether it is meant.
        """
        if self._addressed is None or getattr(self, "_sentence_number", None) is None:
            return
        until = getattr(self, "_sentence_end_now", None) or time.monotonic()
        since = getattr(self.ear, "began_at", {}).get(self._sentence_number, until)
        self._addressed.hears(
            text,
            self._sentence_number,
            since,
            until,
            own or self._could_be_its_own_voice(text, since, own),
        )

    def _counts_without_name(self, text: str) -> bool:
        """Does this sentence without the name count because Morph has just asked or was called?

        If it listens freely and also acts, only this counts there: what comes right after its name,
        what the introduction has just asked, the choice after a voice sample, and a clear answer to
        the question of a task that was surely the user's. Everything else has to go through the
        same decision as usual (free_talk.py), and a yes to more rights is never given this way.
        """
        if not self._still_awake():
            return False
        if (
            not self.acts_freely()
            or self._was_called
            or (introduction := getattr(self, "_introduction", None)) is not None
            and introduction.is_waiting_for(text)
            or voices.choice_of(self).is_choice(text)
        ):
            return True
        offer = self.everyday.offer
        return (
            not self._task_overheard
            and not (offer is not None and offer[3] == "immer")
            and self.everyday.is_clear_answer(text, self.began())
        )

    def _surely_awake(self) -> bool:
        """Is it worth taking an image and thinking along for this sentence already?

        If Morph listens freely and also acts, only after its name: before the verdict it prepares
        nothing.
        """
        return time.monotonic() < (
            self._called_until if self.acts_freely() else getattr(self, "_awake_until", 0)
        )

    def means_board(self, text: str) -> bool:
        """For free_talk.py: is this a fixed sentence about what is on the board right now?"""
        from ..audio.free_talk import board_sentence

        if (meant := board_sentence(text, self.config["ohr"]["weckwoerter"])) is None:
            return False
        tools = self.tools
        return (
            tools.board_is_there()
            if meant[0] == "tafel"
            else tools.has_model(*meant[1:])
            if meant[0] == "raum"
            else tools.can_colour(meant[1])
        )

    def free_still_counts(self) -> bool:
        """May Morph still do something now because of a free sentence?

        Everything may have changed since the verdict.
        """
        addressed = self._addressed
        return (
            addressed is not None
            and self.acts_freely()
            and addressed.may_judge()
            and not addressed.in_a_call()
        )

    def free_sentence(self, text: str, turn: Turn) -> bool:
        """From free_talk.py, in its thread: this sentence probably counts for Morph, also without
        its name.

        It goes the same way as every other one and carries its origin along (OVERHEARD).
        """
        with self._sentence_lock:
            self._sentence_from = turn.end
            addressed = self._addressed
            try:
                if (
                    self.taken_back()
                    or not self.free_still_counts()
                    or addressed is None
                    or addressed.is_outdated(turn)
                    or self.voice.speaking.is_set()
                ):
                    self.log.write("ignoriert", grund="frei gesagt, gilt nicht mehr")
                    return False
                addressed.done()
                self._sentence_end_now, self._sentence_how, self._sentence_number = (
                    turn.end,
                    "frei",
                    turn.number,
                )
                self._handle_sentence(text, OVERHEARD)
                return True
            finally:
                self._sentence_from, self._sentence_overheard = float("inf"), False

    def listening_mode(self, mode: str) -> str:
        """Fixed command "Always listen" / "Only for Morph" / "Only the key".

        Returns the sentence for the user.
        """
        from ..common import settings_catalog

        if mode == "taste":
            settings_catalog.change(self, settings_catalog.LISTENING, "taste")
            return T("ohr.taste", taste=self.approval_card.key_name)
        # only the key so far: otherwise Morph would not listen to its name afterwards either
        if mode == "morph" and not self.config["ohr"]["immer_zuhoeren"]:
            settings_catalog.change(self, "ohr.immer_zuhoeren", True)
        self.config["ohr"]["modus"] = mode
        configuration.save_value(configuration.ROOT / "einstellungen.toml", "ohr", "modus", mode)
        self.log.write("einstellung", art="ohr", wert=mode)
        if mode in ("immer", "frei") and self.ear is not None:
            self.ear.listening.set()
            self.figure.sleep(False)
        self._check_edge()
        # there it has to know what sounds on the PC; afterwards again only if something else needs
        # it
        if mode == "frei" or self._addressed is not None:
            self.set_up_voice_approval()
        self.set_up_addressed()
        if mode == "frei":
            return T("ohr.frei" if self.acts_freely() else "ohr.frei_zeigt", weck=self.wake_name())
        return T("ohr.immer" if mode == "immer" else "ohr.weckwort", weck=self.wake_name())

    def wake_name(self) -> str:
        """The first wake word as it is spoken ("Morph"), for sentences."""
        return naming.call_name(self.config.values) or "Morph"

    def _check_edge(self) -> None:
        """A magenta edge on the stage while it really listens in mode "always"; fainter while Morph
        itself speaks.
        """
        on = bool(
            self.hears_everything()
            and self.ear is not None
            and self.ear.listening.is_set()
            and not self.figure.asleep
        )
        now = (on, on and self.voice.sounding.is_set())
        if now != getattr(self, "_edge", None):
            self._edge = now
            self.stage.send({"art": "rand", "an": now[0], "leise": now[1]})
