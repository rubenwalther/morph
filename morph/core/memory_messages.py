"""What Morph says and does when the memory of the PC runs low (see memory_watch.py)."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING

from ..common import texts as textmodul
from ..common.texts import T
from ..self_checks import memory_watch
from .console import say

if TYPE_CHECKING:
    from ..self_checks.memory_watch import Consumer, Measured

# after "Shall I close Teams?" wait this long until the window is closed; if the program asks about
# saving, Morph says so
CLOSING_S = 5.0


class MemoryMessages:
    """Frees memory, explains who needs it and closes programs after a yes."""

    def _free_memory(self, level: str, measured: Measured) -> None:
        """From the memory guard, in its thread: give back what nobody needs right now; when it gets
        full, also the last helper.
        """
        local, subscription = self.ways.get("lokal"), self.ways.get("abo")
        # the chosen model fills the card itself
        if local is not None and (
            self.way != "lokal" or (measured.ram == "voll" and not self.is_busy())
        ):
            local.unload()
        if measured.ram == "gut":  # only the graphics card is full
            return
        if subscription is not None:
            subscription.discard()
        if self._swarm_leader is not None and not self._swarm_leader.tidy_up() and level == "voll":
            self._swarm_leader.one_less()

    _memory_shown = ("", -1e9, "")  # (level, when, the sentence): the last message about the memory
    _memory_candidate = None  # the program it offered to close

    def _say_memory(self, level: str, measured: Measured) -> bool:
        """From the memory guard: say that the memory of the PC is low, who needs most, and offer to
        close one.

        Silently, only in the bubble. If Morph is working or speaking, the offer only comes
        afterwards (False): otherwise a "yes" might be meant for something else.
        """
        from ..language.no_modes import FollowUp
        from ..safety.gatekeeper import TERMINALS, why_blocked

        everyday, now = self.everyday, time.monotonic()
        calm = not (
            self.is_busy()
            or self.approval_card.open
            or everyday.is_users_turn()
            or everyday.noted
            or everyday._claude_asked()
            or self.voice.speaking.is_set()
            or self._sentence_is_coming()
        )
        before, moment, _ = self._memory_shown
        if not calm and before == level and now - moment < 900:
            return False
        programs = self._memory_list(measured.only_promises)
        try:
            program = (
                memory_watch.to_close(
                    programs,
                    self.hands.all_windows(),
                    self.hands.front_target().process,
                    TERMINALS,
                    lambda window: bool(
                        why_blocked(window.process, window.title, self.config.rules)
                    ),
                )
                if calm
                else None
            )
        # Windows does not name the windows right now: then it only says what is
        # wrong
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler", name="zum_schliessen", grund=repr(error)[:200])
            program = None
        sentence = " ".join(
            x
            for x in (
                self._what_is_short(level, measured),
                self._memory_programs(programs),
                T("speicher.soll", name=program.name) if program is not None else "",
            )
            if x
        )
        self._memory_shown, self._memory_candidate = (level, now, sentence), program
        self.log.write(
            "speicher_gesagt",
            stufe=level,
            wer=[
                (x.kind if x.kind != memory_watch.PROGRAM else x.exe, round(x.gb, 1))
                for x in memory_watch.the_largest(programs)
            ],
            bietet=program.exe if program is not None else "",
        )
        if program is not None:
            # no open ear: the question is only written there, and a "yes" from the room does not
            # count for it
            everyday.offer, self._last_language = (
                (now, FollowUp("", lambda with_key: self._close_for_memory(program)), "", ""),
                textmodul.current_language(),
            )
        self.bubble(sentence)
        say(sentence)
        return calm

    @staticmethod
    def _what_is_short(level: str, measured: Measured) -> str:
        """Free main memory is one thing, what Windows can still promise another. Until 0.9.2 the
        smaller of the two numbers was called free main memory.
        """
        ram, promises = measured.ram_free, measured.commit_free
        if measured.only_promises and ram is not None and promises is not None:
            return T("speicher.zusage", frei=f"{promises:.1f}", ram=f"{ram:.1f}")
        free = f"{ram if ram is not None else promises or 0:.1f}"
        return T("speicher.voll" if level == "voll" else "speicher.knapp", frei=free)

    def _memory_list(self, promised: bool = False) -> list:
        """Who needs most; promised: counted by what Windows has promised them."""
        try:
            if promised:
                return memory_watch.consumers(private_bytes=memory_watch.promised_bytes)
            return memory_watch.consumers()
        # the message comes all the same, only without the names
        except Exception as error:  # noqa: BLE001
            self.log.write("fehler", name="verbraucher", grund=repr(error)[:200])
            return []

    @staticmethod
    def _memory_programs(programs: list[Consumer]) -> str:
        if not (largest := memory_watch.the_largest(programs)):
            return ""
        names = {
            memory_watch.ITSELF: T("speicher.selbst"),
            memory_watch.MODEL: T("speicher.modell"),
        }
        parts = [
            T("speicher.posten", name=names.get(program.kind, program.name), gb=f"{program.gb:.1f}")
            for program in largest
        ]
        return T(
            "speicher.wer_einer" if len(parts) == 1 else "speicher.wer",
            liste=parts[0]
            if len(parts) == 1
            else f"{', '.join(parts[:-1])} {T('schirm.und')} {parts[-1]}",
        )

    def memory_why(self) -> str:
        """Answer "Why?" after the message or "What needs so much memory?" with the numbers of right
        now, without Claude.
        """
        measured = memory_watch.measure()
        programs = self._memory_list(measured.only_promises)
        if measured.ram_free is None:
            return T("speicher.unbekannt")
        itself = any(
            program.kind == memory_watch.ITSELF for program in memory_watch.the_largest(programs)
        )
        return " ".join(
            x
            for x in (
                T(
                    "speicher.warum",
                    ganz=f"{measured.ram_total:.0f}",
                    frei=f"{measured.ram_free:.1f}",
                ),
                T("speicher.warum_zusage", frei=f"{measured.commit_free or 0:.1f}")
                if measured.only_promises
                else "",
                self._memory_programs(programs) or T("speicher.warum_nichts"),
                T("speicher.warum_ich") if itself else "",
            )
            if x
        )

    def _just_shown(self) -> str:
        """The message about memory while it is the last thing in the bubble.

        It was silent, so Claude never saw it: the task that comes now may mean it.
        """
        (question, since), self._open_question = self._open_question, ("", -1e9)
        return question if question and time.monotonic() - since <= 90 else self._memory_message()

    def _memory_message(self) -> str:
        _, moment, sentence = self._memory_shown
        return (
            sentence
            if sentence
            and time.monotonic() - moment <= 180
            and getattr(self, "_bubble_text", "") == sentence
            else ""
        )

    def _asked_about_memory(self, text: str) -> bool:
        """Do "Why?" or "What does that mean?" ask about the message, because it is the last thing
        shown? The offer stays.
        """
        from ..language.understanding import norm, without_wake_word

        text_norm = norm(without_wake_word(text, self.config["ohr"]["weckwoerter"]) or text)
        if not self._memory_message() or not (
            memory_watch.WHY.match(text_norm) or memory_watch.WHAT_DOES_IT_MEAN.match(text_norm)
        ):
            return False
        candidate = self._memory_candidate if self.everyday.offer is not None else None
        answer = (
            (T("speicher.heisst") + " " if memory_watch.WHAT_DOES_IT_MEAN.match(text_norm) else "")
            + self.memory_why()
            + (f" {T('speicher.soll', name=candidate.name)}" if candidate is not None else "")
        )
        if candidate is not None:
            self.everyday.offer = (time.monotonic(), *self.everyday.offer[1:])
        self.reply(answer)
        self._memory_shown = (self._memory_shown[0], time.monotonic(), answer)
        return True

    def _close_for_memory(self, program: Consumer) -> None:
        """The user said yes: close every window of this program as with the X at the top right.

        The program may still ask about saving. Looking after it happens on the side, then Morph
        says how it went.
        """
        from ..safety.gatekeeper import why_blocked

        def open_windows() -> list:
            return [
                window
                for window in self.hands.all_windows()
                if window.process.lower().removesuffix(".exe") == program.exe
                and not why_blocked(window.process, window.title, self.config.rules)
            ]

        present = open_windows()
        self.log.write("speicher_schliesst", prozess=program.exe, fenster=len(present))
        for window in present:
            self.windows.close_window(window.hwnd)

        def look_after() -> None:
            end = time.monotonic() + CLOSING_S
            while present and open_windows() and time.monotonic() < end:
                time.sleep(0.2)
            still_there = bool(present and open_windows())
            if present and not still_there:
                time.sleep(min(1.0, CLOSING_S))  # until Windows really has the room back
            measured, rest = (
                memory_watch.measure(),
                next((x.gb for x in self._memory_list() if x.exe == program.exe), 0.0),
            )
            sentence = (
                "speicher.schon_zu"
                if not present
                else "speicher.fragt"
                if still_there
                else "speicher.hinten"
                if rest > program.gb * 0.5
                else "speicher.zu"
            )
            self.reply(T(sentence, name=program.name, frei=f"{measured.ram_free or 0:.1f}"))

        threading.Thread(target=textmodul.keeping_language(look_after), daemon=True).start()

    def memory_sentence(self) -> str:
        """Fixed command "How much memory is free?"."""
        from ..self_checks.memory_watch import measure, own_use

        measured, own_gb = measure(), own_use()
        if measured.ram_free is None:
            return T("speicher.unbekannt")
        sentence = T(
            "speicher.ram", frei=f"{measured.ram_free:.1f}", ganz=f"{measured.ram_total:.0f}"
        )
        if measured.vram_free is not None:
            sentence += " " + T(
                "speicher.vram", frei=f"{measured.vram_free:.1f}", ganz=f"{measured.vram_total:.0f}"
            )
        return sentence + (" " + T("speicher.ich", gb=f"{own_gb:.1f}") if own_gb else "")
