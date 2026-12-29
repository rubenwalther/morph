"""The thin frame around the window Morph works in."""

from __future__ import annotations

from typing import Any


class WindowMarks:
    """Shows and removes the frame around the working window."""

    def works_here(self) -> None:
        """After an action: show the frame around its window and clear away what covers it."""
        if self._work_target is not None and not self._is_over():
            self._show_frame(self._work_target)
            self.has_worked()
            self.remove_old_marks()

    # -- frame around the working window ----------------------------------------------------------
    def _show_frame(self, aim: Any) -> None:
        """Let the stage draw a thin frame around the window of the last action, in real pixels.

        It is only sent when the window or its position changed. If Windows finds no suitable window
        (Morph's own, a blocked one, the desktop), the frame stays where it is. Never a reason for
        an error in the task.
        """
        find = getattr(self.hands, "working_window", None)
        if find is None or not self.options.shows_frame:
            return
        try:
            rectangle = find(None if aim == "vorn" else tuple(aim))
        except Exception as error:  # noqa: BLE001 - a frame must never disturb a task
            self.log.write("fehler", name="arbeitsrahmen", grund=repr(error)[:200])
            return
        if not rectangle:
            return
        ids, left, top, right, bottom = rectangle
        old = self._work_frame
        if (
            old is not None
            and old[0] == ids
            and max(abs(a - b) for a, b in zip(old[1:], (left, top, right, bottom), strict=False))
            <= 2
        ):
            return
        self._work_frame = (ids, left, top, right, bottom)
        from ..common.texts import T

        self.stage.send(
            {
                "art": "arbeit",
                "an": True,
                "links": int(left),
                "oben": int(top),
                "rechts": int(right),
                "unten": int(bottom),
                "schild": T("buehne.arbeitet_hier"),
            }
        )

    def set_frame(self, shown: bool) -> None:
        """Setting [buehne] rahmen, valid at once: a frame that is shown right now goes away."""
        self.options.shows_frame = shown
        if not shown:
            self._work_frame = None
            self.stage.send({"art": "arbeit", "an": False})

    def hide_work(self) -> None:
        """After the task: remove the frame and end an open guided tour."""
        self.features.known_buttons.finish()
        self.guide.finish()
        if self.features.notes is not None:
            self.features.notes.task_is_over()
        self.activity.finish()
        self._work_frame = None
        self.stage.send({"art": "arbeit", "an": False})

    def _fly_figure(self, x: int, y: int, **more: object) -> None:
        left, top, width, height = self._lies_at or (x, y, 1, 1)
        # sent away, or Morph is pointing somewhere else: there it would only run along the edge
        if left <= x < left + width and top <= y < top + height:
            self.stage.send({"art": "flieg", "x": x, "y": y, **more})
