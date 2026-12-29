"""How thoroughly Claude thinks (see effort.py), also "hurry up"."""

from __future__ import annotations

import threading
import time

from ..brain import effort
from ..common import configuration
from ..common.texts import T

HURRY_S = 300  # after "Faster!": this long it thinks less


class ThinkingDepth:
    """Decides on the depth of thinking for each task."""

    # -- how thoroughly Morph thinks (effort.py) ---------------------------------------------------
    _depth: effort.ThinkingDepth | None = None
    _choice: effort.EffortChoice | None = None  # what holds for the running task

    @property
    def thinking_depth(self) -> effort.ThinkingDepth:
        if self._depth is None:
            self._depth = effort.ThinkingDepth(lambda: self.config["gehirn"].get("gruendlichkeit"))
        return self._depth

    def _thinking_for(self, text: str) -> effort.EffortChoice:
        from ..graphics.saved_models import means_board

        drawings = [drawing[2] for drawing in getattr(getattr(self, "tools", None), "drawings", ())]
        return self.thinking_depth.choose(
            text, is_on_board=bool(drawings) and means_board(text, drawings)
        )

    def thinking(self) -> effort.EffortChoice:
        """The one place that says which level of thinking holds; all others ask here
        (effort.choice_for).

        Afresh every time: "Faster!" also holds in the middle of a task, and if a persistent task
        does not get on, it thinks more (_think_harder). Before the sentence: what holds without
        one.
        """
        base = self.config["gehirn"].get("gruendlichkeit")
        choice = self._choice or self.thinking_depth.without_sentence()
        if self.in_a_hurry():
            return effort.EffortChoice("low", "eilig", choice.kind)
        if getattr(self, "_level_before", None):
            return effort.EffortChoice(
                effort.higher(base, choice.level), "kommt nicht voran", choice.kind
            )
        return choice

    def think(self, value: str, always: bool = False) -> str:
        """Change the level of thinking. Returns the sentence for the user.

        "Think harder" holds for what Morph is working on and falls back by itself.

        Only "from now on always" raises the base level; lowering holds for good at once, because
        that never slows anything down. value: a level, "+1", "-1" or "normal".
        """
        from ..language.understanding import LEVELS

        base, asked_for = self.config["gehirn"].get("gruendlichkeit"), self.thinking_depth.current()
        if value == "normal":
            sentence = T("denken.normal")
            # for the user, normal means: as in the beginning
            if asked_for is None and effort.rank(base) > 0:
                self._set_base_level("low")
            self.thinking_depth.reset()
            self.log.write(
                "einstellung",
                art="gruendlichkeit",
                wert=self.config["gehirn"].get("gruendlichkeit"),
                dauer="normal",
            )
            return sentence
        # after "Effort to max", less means: as usual again, not level 4
        if value == "-1" and asked_for is not None and effort.rank(asked_for) > effort.rank(base):
            return self.think("normal")
        if value in ("+1", "-1"):  # "Think harder": one level
            level = effort.rank(asked_for or base) + int(value)
            if not 0 <= level < len(LEVELS):
                return T("denken.oben" if level > 0 else "denken.unten")
            value = LEVELS[level]
        if effort.rank(value) > 0:
            self._hurry_until = -1e9  # a "Faster!" from before no longer holds
        if not always and effort.rank(value) > effort.rank(base):
            self.thinking_depth.set_level(value)
            self.log.write("einstellung", art="gruendlichkeit", wert=value, dauer="jetzt")
            return T("denken.jetzt", stufe=effort.rank(value) + 1)
        self.thinking_depth.reset()
        self._set_base_level(value)
        self.log.write("einstellung", art="gruendlichkeit", wert=value, dauer="immer")
        return T(
            {
                "low": "denken.schnell",
                "medium": "denken.mittel",
                "high": "denken.gruendlich",
                "xhigh": "denken.extra",
                "max": "denken.max",
            }[value]
        )

    def _set_base_level(self, level: str) -> None:
        self.config["gehirn"]["gruendlichkeit"] = level
        configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "gehirn", "gruendlichkeit", level
        )
        self.warm_up()

    def _thinking_over(self) -> None:
        self.thinking_depth.task_done()
        self._choice, self._said_it_takes = None, True

    _hurry_until = -1e9

    def in_a_hurry(self) -> bool:
        return time.monotonic() < self._hurry_until

    def hurry_up(self) -> None:
        """Think as little as possible for a while, for "Faster!".

        The running task learns it with the next result (everyday.interjections).
        """
        self._hurry_until = time.monotonic() + HURRY_S
        self.thinking_depth.reset()  # "Think harder" from before no longer holds
        self.log.write("eilig")
        if not self.is_busy():
            self.warm_up()  # the waiting Claude Code would still think for long

        def over() -> None:
            if not self.in_a_hurry() and not self.is_busy():
                self.warm_up()

        timer = threading.Timer(HURRY_S + 1, over)
        timer.daemon = True
        timer.start()
