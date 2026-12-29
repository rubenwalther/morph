"""Decides which of Claude's sentences are spoken aloud.

Only what is meant for the user is spoken: the answer, a question, the sentence that goes with a
drawing or an explanation, and in long tasks what Morph is about to do or how far it has got. What
Claude writes for itself between two actions ("The window did not open. I will try the taskbar.")
stays silent. At most it appears in the line below the figure.

What a text is becomes clear only from what follows it: a tool that acts, or nothing more. Waiting
for that costs little time, because Claude Code delivers the text of a reply almost at once and
the audio is prepared in the meantime. Only a long text from a Claude that has not acted yet is
surely an explanation. Then Morph starts speaking while Claude is still writing.

The closing sentence of a task goes through ``remaining()``, so that a sentence that was spoken
already is not said again. If in doubt whether it is the same one, it is spoken.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import NamedTuple

from ..audio.voice import piece_ends as find_sentence_ends
from ..audio.voice import split_sentences as split_sentences

# Agreed with Claude in the system prompt and the tool list, so these words stay as they are.
TOOLS_WITH_SPOKEN_TEXT = frozenset({"zeichne", "zeige", "erklaere", "fuehre", "gespraech"})
PROGRESS_TOOL = "stand"
NOTHING_TO_SAY = frozenset({"ok", "okay"})

SILENCE_BEFORE_PROGRESS_S = 30.0  # an estimate, like the limits of _LongText

# Sometimes the model writes its thinking as text: "<thinking_mode> ... </thinking_mode>".
_TAG_NAME = r"(?:antml:)?(?:thinking|reflection|scratchpad)\w*"
_THINKING_BLOCK = re.compile(rf"<({_TAG_NAME})\b[^>]*>.*?</\1\s*>\s*", re.DOTALL | re.IGNORECASE)
_SINGLE_TAG = re.compile(rf"</?{_TAG_NAME}\b[^>]*>\s*", re.IGNORECASE)
_UNFINISHED_BLOCK = re.compile(
    rf"<(?:{_TAG_NAME}\b.*|/?[a-z:_]{{0,24}})$", re.DOTALL | re.IGNORECASE
)

# What may differ between two sentences that say the same. A question mark is not among it. When
# Claude repeats its result, it likes to join the sentences with an "and".
_OPENING_MARKS = "\"'“„«(["
_CLOSING_MARKS = ".,;:!…\"'”“»)]"
_WORDS_WITHOUT_MEANING = frozenset({"und", "and"})


class _LongText(NamedTuple):
    """From here on a text counts as an explanation; either of the two is enough."""

    sentences: int
    characters: int


_LONG_AT_FIRST = _LongText(sentences=3, characters=200)
_LONG_AFTER_ACTING = _LongText(sentences=5, characters=400)


def strip_thinking(text: str) -> str:
    """Removes the model's thinking, which is never spoken or shown."""
    return _SINGLE_TAG.sub("", _THINKING_BLOCK.sub("", text)).strip()


def says_the_same(first: str, second: str) -> bool:
    """Whether two sentences differ only in punctuation, capitals or an added "and".

    Every other word can turn the meaning around: a "never", a name, "rose" instead of "fell".
    There is no complete list of such words, so any other difference makes a new sentence. The
    worst that can happen is that the user hears something twice, instead of missing it.
    """
    first_words = _words_with_meaning(first)
    return bool(first_words) and first_words == _words_with_meaning(second)


def _words_with_meaning(sentence: str) -> list[str]:
    words = [
        word.lstrip(_OPENING_MARKS).rstrip(_CLOSING_MARKS) for word in sentence.casefold().split()
    ]
    return [word for word in words if word and word not in _WORDS_WITHOUT_MEANING]


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


def _ignore_text(_text: str) -> None:
    """Default for the callbacks that the main program sets."""


def _do_nothing() -> None:
    """Default for a voice that needs no stopping."""


def _never() -> bool:
    return False


@dataclass
class _Reply:
    """What is known about the reply that Claude is writing right now."""

    raw_text: str = ""
    spoken_text: str = ""
    # Both are positions in clean_text(): the index of the first character after that part.
    spoken_end_index: int = 0
    prepared_end_index: int = 0
    has_tool_call: bool = False
    is_for_user: bool = False

    def clean_text(self) -> str:
        """The text without thinking, also while a thinking block is still being written."""
        text = _THINKING_BLOCK.sub("", self.raw_text)
        text = _UNFINISHED_BLOCK.sub("", text)
        return _SINGLE_TAG.sub("", text)


@dataclass(frozen=True)
class _Plan:
    """What Claude wrote before its first progress report: what it is about to do."""

    reply_number: int
    text: str


class SentenceStream:
    """Receives Claude's text while it is written and speaks what is meant for the user.

    Text and tool calls arrive on one thread, the user's interruptions on others. Every method
    that changes something takes the lock. The callbacks run while it is held, on purpose: once
    ``interrupt()`` has returned, no sentence can follow. They may read from this object but not
    change it.
    """

    def __init__(
        self, say: Callable[[str], None], clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._say = say
        self._clock = clock
        self._lock = threading.Lock()

        # Set by the main program.
        self.prepare_audio: Callable[[str], None] = _ignore_text
        self.show_thought: Callable[[str], None] = _ignore_text
        self.is_user_talking: Callable[[], bool] = _never

        # Read by the main program, changed only here.
        self.enabled = False
        self.silenced = False
        self.reply_number = 0
        self.answer_expected = False

        self._reply = _Reply()
        self._spoken_earlier: list[str] = []  # in earlier replies of this task
        self._last_spoken_at = 0.0
        self._has_acted = False
        self._plan: _Plan | None = None
        self._enabled_before_answer: bool | None = None

    # -- What the main program asks ---------------------------------------------------------

    @property
    def is_only_talking(self) -> bool:
        """Part of this reply was spoken, and no tool call has followed yet."""
        reply = self._reply
        return self.enabled and bool(reply.spoken_text) and not reply.has_tool_call

    @property
    def has_spoken_in_task(self) -> bool:
        return bool(self._reply.spoken_text or self._spoken_earlier)

    def text_so_far(self) -> str:
        """The current reply up to now, spoken or not. Does not wait for the lock."""
        return self._reply.clean_text()

    # -- What happens to the task -----------------------------------------------------------

    def start_task(self, enabled: bool = True) -> None:
        """Begins a new task. Not enabled: speak only at the end, as in long tasks."""
        with self._lock:
            self.enabled = enabled
            self.silenced = False
            self.answer_expected = False
            self._reply = _Reply()
            self._spoken_earlier = []
            self._last_spoken_at = self._clock()
            self._has_acted = False
            self._plan = None
            self._enabled_before_answer = None

    def expect_answer(self) -> None:
        """The user asked something in the middle of the task.

        Claude is about to read it, so its next reply is the answer and is spoken at once.
        """
        with self._lock:
            self.answer_expected = True

    def interrupt(self, stop_voice: Callable[[], None] = _do_nothing) -> None:
        """The user talks or presses stop: say nothing more of this reply.

        ``stop_voice`` is called at once. If another thread is handing over a sentence at this
        moment, it is called again afterwards, so that this sentence is not heard either.
        """
        self.silenced = True
        is_handing_over = not self._lock.acquire(blocking=False)
        if is_handing_over:
            stop_voice()
            self._lock.acquire()
        self.silenced = True  # start_reply() may have taken it back in the meantime
        self._lock.release()
        stop_voice()

    def show_only(self) -> None:
        """Goes silent in the middle of a task.

        What was spoken up to now may have been cut off, so the end shows the whole answer.
        """
        with self._lock:
            self.enabled = False
            self.answer_expected = False
            self._enabled_before_answer = None
            self._spoken_earlier = []
            self._reply = _Reply()

    def mark_as_spoken(self, sentence: str) -> None:
        """A tool has said this sentence itself, so the closing sentence leaves it out."""
        with self._lock:
            self._remember_as_spoken(sentence)

    # -- What Claude writes -----------------------------------------------------------------

    def start_reply(self) -> None:
        """Claude begins a new reply, the first one or the next one after an action."""
        with self._lock:
            self.reply_number += 1
            if self._reply.spoken_text:
                self._spoken_earlier.append(self._reply.spoken_text)
            self._reply = _Reply()

            if self._enabled_before_answer is not None:
                self.enabled = self._enabled_before_answer
                self._enabled_before_answer = None
            if self.answer_expected:
                self.answer_expected = False
                self._enabled_before_answer = self.enabled
                self.enabled = True
                self._reply.is_for_user = True

            # The user talked into it, but the task went on: the result should be heard again.
            self.silenced = self.silenced and self.is_user_talking()

    def add_text(self, text: str) -> None:
        """Claude has written a little more. Speaks what is complete and surely for the user."""
        with self._lock:
            if not self.enabled or self.silenced or not text:
                return
            reply = self._reply
            reply.raw_text += text
            if reply.has_tool_call and not reply.is_for_user:
                return

            clean_text = reply.clean_text()
            end_indices = self._find_completed_end_indices(clean_text)
            if not end_indices:
                return
            if self._is_explanation(end_indices):
                reply.is_for_user = True
            if reply.is_for_user:
                self._speak_sentences(clean_text, end_indices)
            else:
                self._prepare_sentences(clean_text, end_indices)

    def on_tool_call(self, name: str = "") -> None:
        """A tool follows in this reply.

        The first one decides whether the text before it was meant for the user.
        """
        with self._lock:
            reply = self._reply
            is_first_call = not reply.has_tool_call
            reply.has_tool_call = True
            belongs_to_text = name in TOOLS_WITH_SPOKEN_TEXT
            if not belongs_to_text:
                self._has_acted = True
            elif is_first_call:  # also for text that follows the call in the same reply
                reply.is_for_user = True

            text = reply.clean_text().strip()
            is_first_plan = name == PROGRESS_TOOL and self._plan is None
            if is_first_plan:
                # Spoken only if the task really takes long, see take_announcement().
                self._plan = _Plan(self.reply_number, text if is_first_call else "")
            if not is_first_call or not text:
                return
            if reply.is_for_user or self._is_overdue_progress(name):
                self._speak_everything()
                if is_first_plan and reply.spoken_text:
                    self._plan = _Plan(self.reply_number, "")  # nothing left to announce
            elif not is_first_plan:
                self.show_thought(text)

    def finish_reply(self) -> None:
        """Claude has completed this reply.

        Without a tool call it is the closing sentence, which goes through remaining().
        """
        with self._lock:
            if self._reply.has_tool_call and self._reply.is_for_user:
                self._speak_everything()

    # -- What is said at the end or in between ----------------------------------------------

    def take_announcement(self) -> str:
        """What Claude is about to do, if nobody has heard it yet. Counts as spoken from now on."""
        with self._lock:
            if not self.enabled or self.silenced:
                return ""
            if self._plan is not None and self._plan.reply_number != self.reply_number:
                # A later reply is being written by now, and its text is only for Claude itself.
                announcement = self._plan.text
                self._plan = _Plan(self.reply_number, "")
                if announcement:
                    self._remember_as_spoken(announcement)
                return announcement

            reply = self._reply
            clean_text = reply.clean_text()
            announcement = clean_text[reply.spoken_end_index :].strip()
            reply.spoken_end_index = len(clean_text)
            reply.spoken_text = clean_text
            if announcement:
                self._last_spoken_at = self._clock()
            return announcement

    def remaining(self, closing_text: str) -> str:
        """What is left to say of the closing sentence.

        Empty if all of it was spoken already, or if the user interrupted it. If nothing of it
        had been spoken, the user interrupted something else.
        """
        with self._lock:
            if self.silenced and self._reply.spoken_text:
                return ""
            closing_text = _collapse_whitespace(closing_text)
            for spoken in (self._reply.spoken_text, *reversed(self._spoken_earlier)):
                if says_the_same(spoken, closing_text):
                    return ""
                beginning = _collapse_whitespace(spoken) + " "  # never cuts a word in two
                if spoken and closing_text.startswith(beginning):
                    closing_text = closing_text[len(beginning) :]
                    break
            if not self._spoken_earlier:
                return closing_text
            new_sentences = [
                self._without_repetition(sentence) for sentence in split_sentences(closing_text)
            ]
            return " ".join(sentence for sentence in new_sentences if sentence)

    # -- Inside; the lock is already held ---------------------------------------------------

    # "End indices" are the positions in the clean text right after each sentence, ascending.

    def _find_completed_end_indices(self, clean_text: str) -> list[int]:
        """Only of sentences that are already followed by the next one."""
        end_indices = self._find_unspoken_end_indices(clean_text)
        return [index for index in end_indices if clean_text[index:].strip()]

    def _find_unspoken_end_indices(self, clean_text: str) -> list[int]:
        first_index = self._reply.spoken_end_index
        return [first_index + offset for offset in find_sentence_ends(clean_text[first_index:])]

    def _is_explanation(self, end_indices: list[int]) -> bool:
        limit = _LONG_AFTER_ACTING if self._has_acted else _LONG_AT_FIRST
        return len(end_indices) >= limit.sentences or end_indices[-1] >= limit.characters

    def _is_overdue_progress(self, tool_name: str) -> bool:
        """A progress report after a long silence is spoken."""
        if tool_name != PROGRESS_TOOL or not self._spoken_earlier:
            return False
        return self._clock() - self._last_spoken_at > SILENCE_BEFORE_PROGRESS_S

    def _prepare_sentences(self, clean_text: str, end_indices: list[int]) -> None:
        """Has the audio made for sentences that may be spoken soon, each of them once."""
        reply = self._reply
        start_index = reply.spoken_end_index
        for end_index in end_indices:
            if end_index > reply.prepared_end_index:
                self.prepare_audio(clean_text[start_index:end_index].strip())
                reply.prepared_end_index = end_index
            start_index = end_index

    def _speak_everything(self) -> None:
        """Speaks all of this reply that is there and was not spoken yet."""
        if not self.enabled or self.silenced:
            return
        self._reply.is_for_user = True
        clean_text = self._reply.clean_text()
        end_indices = self._find_unspoken_end_indices(clean_text)
        if clean_text[self._reply.spoken_end_index :].strip():
            end_indices.append(len(clean_text))  # the last sentence, finished or not
        self._speak_sentences(clean_text, end_indices)

    def _speak_sentences(self, clean_text: str, end_indices: list[int]) -> None:
        reply = self._reply
        for end_index in end_indices:
            if self.silenced:
                break
            sentence = clean_text[reply.spoken_end_index : end_index].strip()
            reply.spoken_end_index = end_index
            if sentence.rstrip(_CLOSING_MARKS).casefold() in NOTHING_TO_SAY:
                continue
            sentence = self._without_repetition(sentence)
            if sentence:
                self._say(sentence)
                self._last_spoken_at = self._clock()
        reply.spoken_text = clean_text[: reply.spoken_end_index]

    def _without_repetition(self, sentence: str) -> str:
        """Leaves out what an earlier reply of this task has said already.

        After a last check Claude likes to repeat its result.
        """
        earlier = [part for text in self._spoken_earlier for part in split_sentences(text)]
        parts = sentence.split("; ")
        new_parts = [part for part in parts if not any(says_the_same(old, part) for old in earlier)]
        if len(new_parts) == len(parts):
            return sentence
        shortened = "; ".join(new_parts)
        return shortened[:1].upper() + shortened[1:]

    def _remember_as_spoken(self, text: str) -> None:
        self._spoken_earlier.append(text)
        self._last_spoken_at = self._clock()
