"""What Claude should know about a task: the user's words, notes, folders and timing."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

# For Claude, in every task that came without its name and without the key (free_talk.py): the
# second net in case the decision before was wrong
UNCALLED = (
    "Dieser Auftrag kam ohne Ihren Namen und ohne Taste; vielleicht galt er jemand "
    "anderem. Passt er nicht hierher oder klingt er wie an jemand anderen, tun Sie nichts "
    "und antworten nur mit OK."
)


class TaskContext:
    """Keeps what the user said and measures how long the task takes."""

    def knowledge_text(self) -> str:
        """Collect what Claude has to know before every task.

        Habits, documents, learned routines, what there is to know about Morph itself, and whether
        to show or to do it.
        """
        return "\n".join(
            x
            for x in (
                *(
                    source.text()
                    for source in (
                        self.features.habits,
                        self.features.folder,
                        self.features.routines,
                        self.features.reflexes,
                        self.features.no_modes,
                        self.guide,
                        self.once_more,
                        self.files,
                        self.features.watcher,
                        self.features.building_together,
                        self.features.early_start,
                        self.features.papers,
                        self.features.one_step_further,
                        self.features.suggestions,
                        self.resume,
                    )
                    if source is not None
                ),
                self._do_it_yourself_text(),
                UNCALLED if self.card_policy.without_name() else "",
            )
            if x
        )

    def folder_up_front(self, **options: Any) -> str:
        """The whole folder, if this task is about it and it fits in
        (documents.DocumentFolder.in_front).
        """
        # they ask about the paper that has just been explained to them
        if self.features.papers is not None and (text := self.features.papers.in_front(**options)):
            if self.features.folder is not None:
                self.features.folder.without()
            return text
        return self.features.folder.in_front(**options) if self.features.folder is not None else ""

    def without_folder(self) -> None:
        if self.features.papers is not None:
            self.features.papers.folder.without()
        if self.features.folder is not None:
            self.features.folder.without()

    def sentence_times(self, answer_at: float | None, done_at: float) -> dict:
        """For the log entry "tempo": how long the user waited, measured from the end of the
        sentence.

        bis_aktion_s goes to the beginning of the first action (without one, until the answer is
        complete, without the start of the voice), bis_antwort_s to Claude's first answer. If the
        task was typed, both are missing. All times are from the same clock as self.clock.
        """
        entry: dict = {"erstes_werkzeug": self.first_tool}
        if self.task.sentence_ended_at is None:
            return entry
        entry["bis_aktion_s"] = self.since_sentence_end(
            self.first_action_at if self.first_action_at is not None else done_at
        )
        if answer_at is not None:
            entry["bis_antwort_s"] = self.since_sentence_end(answer_at)
        return entry

    def since_sentence_end(self, moment: float) -> float | None:
        """Seconds since the end of the sentence, two decimals: the one calculation for bis_aktion_s
        and the stopwatch.
        """
        return (
            None
            if self.task.sentence_ended_at is None
            else round(max(moment - self.task.sentence_ended_at, 0.0), 2)
        )

    def _first_action(self, moment: float) -> None:
        """The first action of this task begins, even if it fails afterwards: note it and stop the
        stopwatch.
        """
        self.first_action_at = moment
        report = self.brain.on_first_action
        if report is not None and self.task.sentence_ended_at is not None:
            try:
                report(self.since_sentence_end(moment))
            except Exception as error:  # noqa: BLE001 - the stopwatch must never hold up an action
                self.log.write("fehler_stoppuhr", grund=repr(error)[:200])

    def outside_time(self) -> float:
        """How long this task has waited for the user's card or for the browser helpers so far.

        Including what is running right now. It does not count towards the time limit of the
        subscription way: a long task should not end because the user was thinking.
        """
        since = self._outside_since
        return self._outside_s + (self.clock() - since if since is not None else 0.0)

    @contextmanager
    def _outside_time(self) -> Iterator[None]:
        self._outside_since = self.clock()
        try:
            yield
        finally:
            since, self._outside_since = self._outside_since, None
            if since is not None:
                self._outside_s += max(self.clock() - since, 0.0)

    def hear(self, *sentences: str, belongs: bool = False) -> None:
        """Take the user's words for the running task.

        belongs: they still belong to the sentence before, because they only answer Claude's
        question ("Which Alex?") or add something midway.
        """
        self.said.extend(sentences)
        self._sentences_belonging = len(sentences) + (self._sentences_belonging if belongs else 0)

    def their_sentences(self) -> list[str]:
        """What the user said about this task themselves.

        What they said earlier about another one does not count here: a call is asked for now.
        """
        return (
            list(self.said)[-self._sentences_belonging :]
            if not (
                self.features.long_task is not None
                and self.features.long_task.is_running
                and not self.features.long_task.is_persistent
            )
            else [self._wording()]
        )

    def _wording(self) -> str:
        """What the user said themselves: the running task, or the goal of a long one."""
        if (
            self.features.long_task is not None
            and self.features.long_task.is_running
            and not self.features.long_task.is_persistent
        ):
            return self.features.long_task.progress.goal
        return self.said[-1] if self.said else ""
