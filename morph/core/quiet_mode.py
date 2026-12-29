"""Being quiet after the user closed the figure, until its name is called."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from ..common import configuration
from ..desktop import screens
from ..overlay.going_away import Silence
from .speaking import _QUIETLY


class QuietMode:
    """Remembers whether Morph is quiet and what still reaches it."""

    # -- states -----------------------------------------------------------------------------------
    @contextmanager
    def quietly(self) -> Iterator[list[str]]:
        """Whatever this thread would say meanwhile is only in the log. Yields the list of those
        sentences.

        Whoever clicks in the app sees it there and needs no sentence for it.
        """
        before, _QUIETLY.sentences = getattr(_QUIETLY, "sentences", None), []
        try:
            yield _QUIETLY.sentences
        finally:
            _QUIETLY.sentences = before

    # -- aloud, or only to read? (voice.py) --------------------------------------------------------
    def connect_voice(self) -> None:
        # video mode: what would be said is in the speech bubble
        self.voice.on_muted = self._show_when_mute
        self.voice.what_for, self.voice.to_read, self.voice.visible = (
            self._purpose_of,
            self._show_to_read,
            self._bubble_is_visible,
        )
        self.voice.talks_little = lambda: (
            configuration.talkativeness(self.config) == "wenig"
            or self.addons is not None
            and self.addons.is_focused()
        )
        self.voice.keeps_silent = self.figure.is_silent = lambda: self.quiet.is_on

    # -- quiet since the figure was closed with its cross (going_away.Silence) ---------------------
    _quiet = None

    @property
    def quiet(self) -> Silence:
        if self._quiet is None:
            self._quiet = Silence()
        return self._quiet

    _awake_time = 0.0

    @property
    def _awake_until(self) -> float:
        """Until then a sentence counts without Morph's name as well.

        While it is quiet, no such ear opens, whoever wants to open it.
        """
        return 0.0 if self.quiet.is_on else self._awake_time

    @_awake_until.setter
    def _awake_until(self, until: float) -> None:
        if not self.quiet.is_on:
            self._awake_time = until

    def hears_everything(self) -> bool:
        """Does every sentence in the room count for Morph right now?

        What "always listen" means otherwise (stricter cards) is in always_listens(): that does not
        change here.
        """
        return self.always_listens() and not self.quiet.is_on

    def _go_quiet(self) -> None:
        """The cross: quiet at once, without a word, and no "yes" from the room counts any more.

        What Morph is doing, it goes on doing.
        """
        self._awake_until = self._called_until = 0.0
        self.quiet.begin()
        if getattr(self, "stream", None) is not None:
            self.stream.show_only()
        self.voice.silence()
        self.everyday.nothing_open()
        self.figure.no_longer_awake()
        self.log.write("still", an=True)

    def _speak_again(self) -> None:
        if self.quiet.end():
            self.figure.no_longer_awake()  # what wanted to open an ear meanwhile does not count
            self.log.write("still", an=False)

    def _is_not_for_it(self, text: str, with_key: bool) -> bool:
        """Morph is quiet, and this sentence does not call it.

        Its name, the talk key and whatever is typed call it: afterwards everything is as before. At
        a card, what always counts there counts, and "Stop" also halts it at the edge while it
        works. What it was told before the click it still does, but quietly.
        """
        from ..language.understanding import STOP, means_stop, norm, without_wake_word

        if not self.quiet.is_on or self.everyday.is_replaying:
            return False
        rest, number = (
            without_wake_word(text, self.config["ohr"]["weckwoerter"]),
            getattr(self, "_sentence_number", None),
        )
        if with_key or rest is not None or number is not None and number == self._speaking_number:
            if self.began() < self.quiet.since:
                return rest == ""
            # if the user clicks on the cross at the same moment, the figure first goes away
            # completely and then comes: otherwise it would stay away although it was called
            with self.quiet.exclusive():
                self._speak_again()
                if self.tools.was_sent_away() and not screens.go_command(norm(rest or text)):
                    self.go("her")
            return False
        if self.approval_card.open or self.is_busy() and (norm(text) in STOP or means_stop(text)):
            return False
        self.log.write("ignoriert", grund="still seit dem Kreuz", laenge=len(text))
        return True
