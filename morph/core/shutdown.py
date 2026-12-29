"""Ending Morph, alone or together with the app, and starting it again."""

from __future__ import annotations

import sys
import threading
import time
from contextlib import suppress
from typing import TYPE_CHECKING

from ..common import naming
from ..common.texts import T
from .console import say
from .exit_codes import EXIT_ALL, EXIT_MORPH, EXIT_RESTART

# isort: split

if TYPE_CHECKING:
    from ..language.understanding import Command

# an answer to "Only me, or everything?" counts for this long; none means: end nothing
END_QUESTION_S = 25.0
END_DEADLINE_S = 8.0  # then at the latest Morph is gone, even if a step hangs


class Shutdown:
    """Asks what is meant and ends everything cleanly."""

    _ended = False  # is Morph already on its way out?

    def _ending_sentence(self, text: str, with_key: bool, own: bool) -> bool:
        """Fixed command "Shut yourself down" (then Morph asks whether only itself or everything)
        and "End everything".

        Counts only with the talk key (also typed) or with "Morph" before it (or shortly after
        "Morph" alone; "End everything" only with the key), and never while Morph itself is
        speaking or it may be its own voice: if Claude reads the command out to the user, Morph must
        not switch itself off with it.
        """
        from ..language.no_modes import FollowUp
        from ..language.understanding import quit_in, without_wake_word

        # also with a wake word the user has set before it
        how = quit_in(text) or quit_in(
            without_wake_word(text, self.config["ohr"]["weckwoerter"]) or ""
        )
        how = how or ("dirigent" if naming.quits(text, self.config["ohr"]["weckwoerter"]) else None)
        if how is None:
            return False
        if own or (self.voice.speaking.is_set() and not with_key):
            self.log.write("ignoriert", grund="beenden aus der eigenen Stimme")
            return True
        addressed = without_wake_word(
            text, self.config["ohr"]["weckwoerter"]
        ) is not None or time.monotonic() < getattr(self, "_awake_until", 0)
        if not (with_key or addressed):
            # in mode "always" without "Morph": perhaps a video; never end, but say how it works
            if self.always_listens():
                self.log.write("ignoriert", grund="beenden ohne Taste und Weckwort")
                self.everyday._show_buttons(
                    FollowUp(
                        "", lambda with_key: self.end("alles" if how == "alles" else "dirigent")
                    ),
                    T("soll.beenden.alles" if how == "alles" else "soll.ich_beenden"),
                    alone=True,
                )
            return True
        # the app too: never by the wake word (a video could say it)
        if how == "alles" and not with_key:
            self.log.write("ignoriert", grund="alles beenden ohne Taste")
            self._ask_to_end_all()
            return True
        # if they say it again instead of answering, they mean only Morph
        if how == "alles" or self._ending_is_open():
            self.end(how)
        else:
            self._ask_what_to_end()
        return True

    _ending_question = None  # the offer for it, while Morph is waiting for the answer

    def _ending_is_open(self) -> bool:
        offer = self.everyday.offer
        return (
            offer is not None
            and offer[1] is self._ending_question
            and time.monotonic() < self._ending_until
        )

    def _ask_what_to_end(self) -> None:
        """Ask "Only me, or everything?". What Morph is working on halts.

        Without an answer nothing ends, and everything only with the key: a video could say that
        too.
        """
        from ..language.no_modes import FollowUp
        from ..language.understanding import quit_answer, without_wake_word
        from ..tasks.everyday import OFFER_S

        if self.is_busy() or getattr(self.approval_card, "open", False):
            self.emergency_stop()

        def answer(command: Command, text: str, with_key: bool) -> bool:
            how = (
                quit_answer(
                    without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text,
                    self.config["ohr"]["weckwoerter"],
                )
                if self._ending_counts(text, with_key)
                else ""
            )
            if how == "alles" and with_key is not True:
                self.log.write("ignoriert", grund="alles beenden ohne Taste")
                self._ask_to_end_all()
            elif how == "nichts":
                self.reply(T("beenden.nichts"))
            elif how:
                self.end(how)
            return bool(how)

        self._ending_question = FollowUp("", lambda with_key: self.end(), answer)
        self._ending_until = time.monotonic() + END_QUESTION_S
        self.log.write("beenden_frage")
        self.everyday._offer(self._ending_question, T("beenden.frage"), level="")
        self.everyday.offer = (
            time.monotonic() - OFFER_S + END_QUESTION_S,
            *self.everyday.offer[1:],
        )

    def _ask_to_end_all(self) -> None:
        """The app as well: Morph's name is not enough for that (a video could say it), but a click
        is.
        """
        from ..language.no_modes import FollowUp

        self.everyday._offer(
            FollowUp("", lambda with_key: self.end("alles"), needs_real_key=True),
            T("soll.beenden.alles"),
            level="immer",
        )

    def _ending_counts(self, text: str, with_key: bool) -> bool:
        """Does this answer count?

        Without the key only what comes right after the question or with Morph's name; in mode
        "always" it would otherwise listen to the room for long. Never what the recognition makes
        out of silence ("You").
        """
        from ..language.understanding import is_hallucination

        return with_key or self.everyday.direct and not is_hallucination(text)

    def end(self, how: str = "dirigent") -> None:
        """End Morph cleanly: a short announcement, then task and card halt, helpers, Claude
        processes, ear and stage close.

        The app stays in the taskbar and can start it again (exit code 10); with "alles" it closes
        too (11). No restart as after a crash, because the app knows the exit code. A thread of its
        own with a hard deadline: it also works if a task hangs.
        """
        if getattr(self, "_ended", False):
            return
        self._ended = True
        code = {"alles": EXIT_ALL, "neustart": EXIT_RESTART}.get(how, EXIT_MORPH)
        self.log.write("beenden", wie=how)
        say(T("kon.beende_alles" if how == "alles" else "kon.beende"))
        deadline = threading.Timer(END_DEADLINE_S, lambda: self._end_now(code, "Frist"))
        deadline.daemon = True
        deadline.start()
        threading.Thread(target=self._end, args=(code,), daemon=True).start()

    def _end(self, code: int) -> None:
        sentence = T(
            "beenden"
            if code in (EXIT_MORPH, EXIT_ALL)
            else "eigene.neustart"
            if code == EXIT_RESTART
            else "eigene.holen"
        )
        self.bubble(sentence)
        self.voice.say(sentence)
        self.stop.set()  # a running task, a card and the helpers halt; Claude Code is ended with it
        start = time.monotonic()
        time.sleep(1.0)  # one second of announcement
        while self.voice.speaking.is_set() and time.monotonic() - start < 3.0:
            time.sleep(0.05)
        work = getattr(self, "work", None)
        if work is not None and work.is_alive():
            work.join(2.0)
        steps = [
            ("gemeint", lambda: self._addressed and self._addressed.close()),
            ("helfer", lambda: self._swarm_leader and self._swarm_leader.close()),
            ("chat", self.chat.close),
            ("addons", lambda: self.addons and self.addons.close()),
            *[
                (f"weg_{way_name}", getattr(brain, "close", None))
                for way_name, brain in getattr(self, "ways", {}).items()
                if hasattr(brain, "close")
            ],
            ("ohr", lambda: self.ear and self.ear.close()),
            ("mund", self.voice.silence),
            ("buehne", self.stage.end),
        ]
        for name, step in steps:
            try:
                step()
            except Exception as error:  # noqa: BLE001
                self.log.write("fehler_beenden", schritt=name, grund=repr(error)[:200])
        self._end_now(code, "sauber")

    def _end_now(self, code: int, how: str) -> None:
        self.log.write("beendet", code=code, wie=how)
        if how == "sauber":
            from ..common import crash_log

            crash_log.finish()
        with suppress(Exception):
            sys.stdout.flush()
        getattr(self, "_exit", __import__("os")._exit)(code)

    def _own_window_away(self) -> None:
        """If Morph's window or the app is in front (the user typed there), bring the window behind
        it to the front.

        What is meant is the program they were in before.
        """
        from ..desktop import uia
        from ..safety.gatekeeper import why_blocked

        front = self.windows.user32.GetForegroundWindow()
        if (
            front not in uia.OWN_HWNDS
            and uia.pid_of(front) not in uia.APP_PIDS
            and "morph läuft" not in self.windows.title_of(front).lower()
        ):
            return
        for window in self.hands.all_windows():  # the front one first
            if (
                window.hwnd != front
                and not window.minimized
                and "morph läuft" not in window.title.lower()
                and not why_blocked(window.process, window.title, self.config.rules)
            ):
                self.windows.bring_to_front(window.hwnd)
                return
