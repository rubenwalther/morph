"""Sentences during a guided tour or while practising a conversation."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..tasks.practice_talk import PracticeTalk


class GuidedTalk:
    """Passes them on to the running task instead of starting a new one."""

    # -- practising a conversation (practice_talk.py)
    # -------------------------------------------------
    def _conversation(self) -> PracticeTalk | None:
        """The conversation that is running right now, otherwise None."""
        conversation = getattr(getattr(self, "tools", None), "conversation", None)
        return (
            conversation
            if conversation is not None
            and conversation.is_running
            and not self.stop.is_set()
            and not self.quiet.is_on
            else None
        )

    def _still_answering(self) -> bool:
        ear = self.ear
        return (
            bool(self.talk_key() and not getattr(self.talk_key, "is_stuck", False))
            or ear is not None
            and (ear.recognising_key.is_set() or ear.talking())
        )

    def _conversation_hears(self, text: str, with_key: bool, own: bool) -> bool:
        """Pass on what the user says during a practice conversation.

        All of it goes to Claude as a whole, also without Morph's name: the answer, or a request in
        between. Only what the program does at once and without Claude goes its own way. Morph's own
        voice never counts. A sentence without the key takes that key's rights away from the task:
        afterwards every card waits for the user.
        """
        conversation = self._conversation()
        if conversation is None or getattr(self.approval_card, "open", False):
            return False
        from ..language.understanding import is_hallucination, understand, without_wake_word
        from ..tasks.everyday import ANSWERED_HERE, AT_ONCE

        rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
        direct = with_key or bool(rest)
        if (
            rest == ""
            or not direct
            and (
                own
                and getattr(self, "_sentence_number", None) not in self.ear.spoken_over
                or self.voice.speaking.is_set()
                and not getattr(self.voice, "is_waiting", False)
                or is_hallucination(text)
            )
        ):
            return True
        if direct and understand(
            rest or text, wake_words=self.config["ohr"]["weckwoerter"]
        ).kind in (AT_ONCE - ANSWERED_HERE) | {"stimme", "abseits"}:
            return False
        if not with_key:
            self.everyday._drop_rights()
        conversation.hear(
            rest or text, with_key, direct, getattr(self, "_sentence_end_now", None), is_close=own
        )
        return True

    def _conversation_ends(self) -> None:
        """After the task: what the user still said to Morph and nobody heard any more is the next
        one.
        """
        if (conversation := getattr(self.tools, "conversation", None)) is None or not (
            conversation.is_running or conversation.turns
        ):
            return
        conversation.finish()
        for text, key in conversation.unheard() if not self.stop.is_set() else ():
            self.everyday.note_for_later(text, key)

    def _guide_hears(self, text: str, with_key: bool, own: bool) -> bool:
        """Pass on what the user says in guided mode. False: the sentence goes its usual way.

        "Go on", "back", "again" and questions belong to the running step instead of causing "I'm
        still busy". Morph's own voice never counts; without key and wake word only the short, clear
        words do. What always works ("Disconnect from the chat") works here too. A sentence without
        the key takes the key's rights away from the task: if it means "You do it", there are only
        waiting cards afterwards.
        """
        guide = getattr(getattr(self, "tools", None), "guide", None)
        # after "Stop" it is still tidying up: then the sentence is noted for later
        if (
            guide is None
            or not guide.is_on
            or self.stop.is_set()
            or getattr(self.approval_card, "open", False)
        ):
            return False
        from ..language.understanding import understand, without_wake_word
        from ..overlay.guide import guide_word
        from ..safety.free_hand import means_it
        from ..tasks.everyday import ALSO_AT_ONCE, AT_ONCE

        rest = without_wake_word(text, self.config["ohr"]["weckwoerter"])
        direct = with_key or bool(rest)
        if not direct and (own or self.voice.speaking.is_set()):
            return False
        if self.always_listens() and not direct and len(text.split()) > 2:
            from ..language.understanding import is_hallucination

            direct = not is_hallucination(text)
        if direct and not guide_word(rest or text):
            command = understand(rest or text, wake_words=self.config["ohr"]["weckwoerter"])
            if command.kind in AT_ONCE or (command.kind, *command.parts[:1]) in ALSO_AT_ONCE:
                return False
            if not with_key:
                self._task_with_key = False  # before hoert: after that Claude may act at once
            if (
                with_key
                and means_it(rest or text)
                or not with_key
                and getattr(self.tools, "has_free_hand", False)
            ):
                self.tools.set_free_hand(bool(with_key))
        if not guide.hear(rest or text, direct):
            return False
        self.log.write("fuehrung_gehoert", laenge=len(text))
        return True
