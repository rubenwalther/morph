"""What is going on around Morph: a meeting, a film, other sounds."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..common import configuration
from ..overlay.board_spot import is_video
from ..tools.card_policy import never

if TYPE_CHECKING:
    from ..audio.other_sounds import SoundWatch


class Surroundings:
    """Finds out whether speaking would disturb and who makes the sound."""

    def meeting_is_open(self) -> bool:
        from ..tasks.everyday import MEETINGS

        return any(
            name in f"{window.title} {window.process}".lower()
            for window in self.hands.all_windows()
            if not window.minimized
            for name in MEETINGS
        )

    def in_a_meeting(self, after_s: float = 0.0) -> bool:
        """Is the user in a meeting right now, or were they in the last `after_s` seconds (for
        free_talk.py)?

        Only having Teams or Zoom open is no meeting yet: then it counts whether this program had
        the microphone. If Windows does not know that for sure, the open window is enough.
        """
        from ..audio.other_sounds import meeting

        listener = self._listener
        return any(
            where == "raum"
            or listener is None
            or listener.had_microphone(window.process, after_s) is not False
            for window in self.hands.all_windows()
            if not window.minimized and (where := meeting(window.process, window.title))
        )

    def in_a_film(self) -> bool:
        """Is something running in full screen in front, and can it be heard?"""
        listener = getattr(self.voice, "listener", None)
        try:
            return (
                listener is not None
                and listener.running()[0] == "laeuft"
                and bool(self.windows.full_screen())
            )
        # if it cannot be found out, Morph speaks as usual
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler", name="im_film", grund=repr(error)[:200])
            return False

    def user_is_watching(self) -> bool:
        """Full screen, or a video that can be heard is playing in front.

        If nothing can be heard at all, none is playing.
        """
        if self.windows.full_screen():
            return True
        return is_video(self.hands.front_target()) and self._video_sounds()

    def _video_sounds(self) -> bool:
        """Can something be heard right now that may be a video? If unknown, yes."""
        listener = getattr(self.approval_card, "listener", None)
        return listener is None or listener.since(listener.clock() - 1.5)[0] not in (
            "still",
            "musik",
        )

    def build_listener(self) -> SoundWatch:
        """A listener (other_sounds.py) for once: does a video sound on the PC right now?"""
        from ..audio.other_sounds import SoundWatch, windows_page, windows_sessions
        from ..desktop import uia

        listener = SoundWatch(
            lambda: windows_sessions(self._microphone_name),
            lambda pid: self.windows.process_of_pid(pid),
            lambda: self.hands.all_windows(),
            lambda: uia.OWN_PIDS | uia.APP_PIDS,
            self.config.rules.browser,
        )
        listener.page_of = windows_page
        return listener

    def set_up_voice_approval(self) -> None:
        """Find out who makes a sound on the PC, at the start and after every change of settings.

        For [freigabe] ja_ohne_taste ("Morph, do it anyway") it listens along while a card is open,
        for "Cards: only for what matters" all the time, because there it has to know for every task
        with its name whether a video may have said it. And so that Morph does not talk into a video
        ([mund] nicht_hineinreden), also with the microphone switched off; that changes nothing
        about the yes.
        """
        important, with_name, no_interrupting = (
            self.only_important(),
            configuration.yes_without_key(self.config),
            configuration.stays_out_of_videos(self.config),
        )
        # then a sentence without the name counts as well, but never one from the PC
        # (building_together.py)
        together = (
            building := self.tools.features.building_together
        ) is not None and building.is_on()
        if (old := self._listener) is not None:
            old.keep_listening(False)
        self.tools.card_policy.named_yes_counts = self.may_go_without_key if with_name else never
        self._listener = self.approval_card.listener = self.voice.listener = (
            self.voice.others_quieter
        ) = None
        # there it has to know for every sentence what sounded on the PC and who had the microphone
        # (free_talk.py)
        freely = self.listens_freely()
        if not (important or with_name or no_interrupting or together or freely):
            return
        from ..audio.other_sounds import OthersQuieter, windows_volumes

        self._listener = listener = self.build_listener()
        if freely and listener is not None:
            listener.book = self._microphone_book
            # only set up anew: whoever is dictating meanwhile still counts
            if old is not None and getattr(old, "book", None) is not None:
                listener.always_open = old.always_open
            else:
                listener.remember_microphone()
        self.approval_card.wake_name = self.wake_name
        # freely: at the card for a task without Morph's name, its name with a clear word counts
        # (_answer_without_key)
        if important or with_name or together or freely:
            self.approval_card.listener = listener
        if no_interrupting:
            self.voice.listener = listener
            self.voice.others_quieter = OthersQuieter(
                windows_volumes,
                listener.name_of,
                listener.own_pids,
                configuration.data_folder() / "leiser.json",
                lambda failure: self.log.write("leiser", fehler=failure),
            )
            self.voice.others_quieter.heal()
        listener.keep_listening(
            important or no_interrupting or together or freely,
            lambda: (
                no_interrupting
                and self.voice.is_on
                or self.ear is not None
                and self.ear.listening.is_set()
            ),
        )

    _listener = None

    @staticmethod
    def _microphone_book() -> list:
        """Which programs had the microphone open when; Morph itself is marked."""
        from ..audio.other_sounds import windows_microphone_book

        return windows_microphone_book((sys.executable, getattr(sys, "_base_executable", "")))
