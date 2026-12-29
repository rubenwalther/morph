"""Speech and speech bubble: what is said aloud, what is only shown, and in which language."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from ..audio import language_choice, unanswered_calls
from ..audio.voice import ANSWER, ASIDE, CARD, RESULT, ends_in_question
from ..common import texts as textmodul
from ..common.texts import T, translate
from .console import say

# characters: an answer as short as this is only shown in full screen with sound, instead of talking
# into it
SHORT_ANSWER = 90

# per thread: what happens here was clicked in the app (Morph.quietly)
_QUIETLY = threading.local()
# per thread: what purpose has what is being said right now (wozu), and did the user want to know
# something with their sentence (gefragt)?
_SPEECH = threading.local()
ASKED_S = 120.0  # this long they want to hear the answer to their question, also beside a video


class Speaking:
    """Says or shows a sentence in the way that fits the moment."""

    @contextmanager
    def meant_as(self, purpose: str) -> Iterator[None]:
        """What purpose has what this thread says now (voice.ANSWER, CARD ...)?

        What is none of these is said as an ASIDE.
        """
        before, _SPEECH.wozu = getattr(_SPEECH, "wozu", ""), purpose
        try:
            yield
        finally:
            _SPEECH.wozu = before

    def _was_asked(self) -> bool:
        """Did the user want to know something with the sentence this is about?

        In a task that does not count for ever: after two minutes they may long be watching a video
        and would rather read the answer.
        """
        if threading.current_thread() is getattr(self, "work", None):
            return time.monotonic() - self._task_asked_at < ASKED_S
        return getattr(_SPEECH, "gefragt", False)

    def _purpose_of(self, text: str) -> str:
        """From the voice, in the thread of whoever speaks.

        At a card, and where Morph goes through something with the user (explanation, guiding,
        conversation, first start), it can always be heard.
        """
        tools = self.tools
        if self.approval_card.open:
            return (
                ASIDE
                if text in (T("karte.verworfen"), T("karte.abgebrochen"), T("karte.verfallen"))
                else CARD
            )
        if (
            tools.explaining
            or tools.guide.is_on
            or tools.conversation.is_running
            or (introduction := getattr(self, "_introduction", None)) is not None
            and introduction.is_running
            or (first_try := getattr(self, "_first_try", None)) is not None
            and first_try.is_playing
        ):
            return ANSWER
        return getattr(_SPEECH, "wozu", "") or ASIDE

    def _bubble_is_visible(self) -> bool:
        """Can the speech bubble be seen?

        Not in a full-screen game, but Morph does not want to talk into that either: what it had to
        say is there as soon as the game is closed.
        """
        return self.stage.is_alive() and not self.stage.is_missing()

    _shown_to_read = ("", None)  # what was last there only to read, and to which task it belongs
    _for_later = ""  # what it had to say in a full-screen game

    def _show_to_read(self, sentence: str, purpose: str = "") -> None:
        """Instead of the voice: large enough and long enough to notice and read it beside a video
        (buehne.js, lies).

        The sentences of an answer come one after the other and stand there together.
        """
        before, task = self._shown_to_read
        shown, own_task = (
            getattr(self, "_bubble_text", "").strip(),
            self._task_since if purpose == RESULT else None,
        )
        joins = bool(before) and shown == before and own_task is not None and own_task == task
        text = f"{before} {sentence}" if joins else sentence.strip()
        red = shown == text and self._bubble_style[0]
        self._shown_to_read = (text, own_task)
        if getattr(self, "_in_a_game", False):
            self._for_later = text
        self.bubble(text, red=red, readable=True)

    def reply(self, sentence: str) -> None:
        """Answer of a fixed command: bubble, voice and window.

        The figure only shows "speaking" when there is sound.
        """
        self._fixed_line = True
        unanswered_calls.watch_of(self).something_follows()
        # sentences from modules without a language (helpers) into English; what T has translated
        # already stays
        sentence = translate(sentence)
        say(T("kon.fest", satz=sentence))
        if (sentences := getattr(_QUIETLY, "sentences", None)) is not None:
            sentences.append(sentence)
            return
        in_task = threading.current_thread() is getattr(self, "work", None)
        # "Shall I change that?" right after the user's sentence: without their answer nothing
        # happens
        asks = ends_in_question(sentence) if in_task else sentence.rstrip().endswith("?")
        with self.meant_as(
            getattr(_SPEECH, "wozu", "")
            or (ANSWER if self._was_asked() else CARD if asks else ASIDE)
        ):
            self._speak(sentence)

    _open_question = ("", -1e9)

    def ask_user(self, question: str) -> None:
        """Ask something that the user answers in their own words ("Which folder?").

        Their next sentence goes to Claude, which also gets the question (tools.task.just_shown): so
        there is no sentence they would have to repeat word for word.
        """
        self._open_question = (question, time.monotonic())
        with self.meant_as(CARD):
            self.reply(question)
        self.no_modes._listen_on()

    def _only_show(self, sentence: str) -> None:
        """Like reply, without the voice: for what can be seen at once anyway (a program opens or
        closes).
        """
        self._fixed_line = True
        say(T("kon.fest", satz=sentence))
        self.bubble(sentence)

    def _speak(
        self,
        text: str,
        there: Callable[[], object] | None = None,
        begins: Callable[[], object] | None = None,
    ) -> None:
        """Voice and bubble together: each sentence appears when it can be heard, not before.

        there(): called when it can be heard (on_arrived). begins(): called as soon as it is
        its turn and it is shown.
        """
        if getattr(self.voice, "shows_along", False):

            def show(sentence: str) -> None:
                begins()
                self.bubble(sentence)

            self.voice.say(
                text,
                show=self.bubble if begins is None else show,
                **({"on_arrived": there} if there is not None else {}),
            )
        else:
            self.bubble(text, readable=getattr(self.voice, "shows_along", None) is False)
            self.voice.say(text)
            if there is not None:
                # mute, and in a full-screen game the bubble cannot be seen: it is there as soon as
                # the game is closed
                if getattr(self, "_in_a_game", False):
                    self._for_later = text
                there()

    _bubble_style = (False, False)  # (red, only to read): how what was last in the bubble is shown

    def bubble(self, text: str, red: bool = False, readable: bool = False) -> None:
        """Text in the speech bubble.

        Nobody sets the state of the figure by hand: it follows from self.figure (figure.py).
        readable: it is only shown and cannot be heard.
        """
        # it is tucked into the edge: it only comes out with what it would have said otherwise, and
        # with errors
        if text and self.quiet.is_on and not (readable or red):
            return
        self._bubble_text, self._bubble_style = text or "", (red, readable)
        if text and self.quiet.is_on:
            text, readable = self.quiet.main_point(text), True
        if text:
            unanswered_calls.watch_of(self).something_follows()
            self.stage.send(
                {"art": "sage", "text": text}
                | ({"rot": True} if red else {})
                | ({"lesen": True} if readable else {})
            )
        self.figure.check()

    def _show_when_mute(self, text: str) -> None:
        """From the voice in video mode (mute): the bubble shows what it would say.

        Also sentences that can otherwise only be heard ("The talk key is stuck", the card). If the
        same sentence (or its beginning) was in the bubble already, it stays as it is, only long
        enough to read.
        """
        if self.quiet.is_on:  # a card stands for itself, it is only not read out
            return (
                None
                if self.approval_card.open or self.quiet.stands_there(text)
                else self.bubble(text, readable=True)
            )
        last_text, (red, readable) = (
            getattr(self, "_bubble_text", "").strip().rstrip("."),
            self._bubble_style,
        )
        shown = bool(last_text) and text.strip().startswith(last_text)
        if not (shown and readable):
            self.stage.send(
                {"art": "sage", "text": self._bubble_text if shown else text, "lesen": True}
                | ({"rot": True} if shown and red else {})
            )

    def _show_error(self, word: str) -> None:
        """For the tools: the gatekeeper has blocked.

        Red for 0.8 s, afterwards the real state again.
        """
        self.figure.error()
        self.bubble(word, red=True)

    # -- one sentence, one language (language_choice.py) -------------------------------------------
    # that of the last task or offer: it also holds for a short "yes" to it
    _last_language: str | None = None
    # a clear sentence by Claude has shown in which language it answers this time
    _answer_language_known = False

    def sentence_language(self, text: str) -> str:
        """In which language does this sentence count?

        Something short ("Okay", "The second one") stays with the one that is being spoken: in the
        running task and as an answer to Morph's question; otherwise the setting.
        """
        # a sentence within a sentence (everyday._replay)
        if (here := textmodul.sentence_language()) is not None:
            return here
        so_far = textmodul.base_language()
        if self.is_busy():
            so_far = textmodul.current_language()
        elif self._last_language and self.everyday.expects_answer():
            so_far = self._last_language
        return language_choice.for_sentence(text, so_far)

    def claude_speaks(self, sentence: str) -> None:
        """This sentence by Claude will be heard in a moment.

        If it answers in the other language after all (it was asked to translate something), its
        first clear sentence decides, once per task: otherwise the German voice would read English
        aloud, or it would change in the middle of the answer.
        """
        if (
            self._answer_language_known
            or (language := language_choice.clear_language(sentence)) is None
        ):
            return
        self._answer_language_known = True
        if language != textmodul.current_language():
            self.log.write("antwortsprache", soll=textmodul.current_language(), ist=language)
            textmodul.task_goes_on_in(language)

    # what the user really said, if the running task holds instructions of the program
    _task_in_short = ""
    # when the running task began, if the user wanted to know something (voice.wants_to_hear)
    _task_asked_at = -1e9

    def _purpose_of_task(self, text: str = "") -> str:
        """What Claude says to the user. text: the whole final sentence.

        A short answer into a film is only shown: the user is looking there anyway, and nobody
        misses a sentence.
        """
        if (
            0 < len(text) <= SHORT_ANSWER
            and time.monotonic() - self._task_asked_at < ASKED_S
            and not ends_in_question(text)
            and self.in_a_film()
        ):
            return RESULT
        return (
            ANSWER
            if time.monotonic() - self._task_asked_at < ASKED_S
            else CARD
            if ends_in_question(text)
            else RESULT
        )

    def _claude_says(self, sentence: str) -> None:
        self.claude_speaks(sentence)
        with self.meant_as(self._purpose_of_task()):
            self.voice.say(sentence, show=self.bubble)

    def _prepare_voice(self, sentence: str) -> None:
        """Perhaps this can be heard in a moment, perhaps it is only a thought: so it does not
        decide yet in which language Morph answers.
        """
        if (stays_quiet := getattr(self.voice, "stays_silent", None)) is not None and stays_quiet(
            self._purpose_of_task()
        ):
            return
        if language_choice.clear_language(sentence) in (None, textmodul.current_language()):
            self.voice.prepare(sentence)

    def _say_afterwards(self, sentence: str) -> None:
        """A sentence of the program after Claude's final answer, which stays in the bubble."""
        say(T("kon.fest", satz=sentence))
        if getattr(self.voice, "shows_along", False):
            self.voice.say(sentence, show=self.bubble)
        else:
            self.bubble(
                f"{getattr(self, '_bubble_text', '')} {sentence}".strip(),
                readable=getattr(self.voice, "shows_along", None) is False,
            )
            self.voice.say(sentence)

    def _hint(self, text: str) -> None:
        if self.circles.has_any():
            return  # whoever only circles does not have to say anything
        say(f"  ! {translate(text)}")  # the hints of the ear are written in German
        # while getting to know the user, Morph says what the reason is
        if (introduction := getattr(self, "_introduction", None)) is not None:
            introduction.key_was_silent()
        if (first_try := getattr(self, "_first_try", None)) is not None:
            first_try.key_was_silent()
        self.stage.send({"art": "sage", "text": T("blase.mikrofon_still")})

    def _speaking_changed(self, speaking: bool) -> None:
        """The voice begins or ends: update the figure at once (otherwise at the next look of the
        key loop).
        """
        if not speaking:
            self.everyday.voice_done()
            self._plan_announced()
        self.figure.check()
