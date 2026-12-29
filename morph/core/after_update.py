"""What is checked or said once after an update."""

from __future__ import annotations

import json
from collections.abc import Iterable
from contextlib import suppress
from typing import TYPE_CHECKING

from ..brain import effort
from ..common import configuration
from ..common.texts import T

if TYPE_CHECKING:
    from pathlib import Path


def set_by_claude(logs: Iterable[Path], choice: str) -> bool:
    """Did the fixed work screen `choice` come from Claude?

    The last setting in the log counts; if the user only clicked on another one briefly in the app
    and on this one again right away, that does not count.
    """
    import datetime as dt

    changes: list[tuple] = []  # (when, value, from Claude?)
    claude = None
    for path in logs:
        with open(path, encoding="utf-8", errors="replace") as file:
            for line in file:
                if '"arbeitsschirm"' not in line and '"claude_umgestellt"' not in line:
                    continue
                try:
                    entry = json.loads(line)
                    moment = dt.datetime.fromisoformat(entry["zeit"])
                except (ValueError, KeyError, TypeError):
                    continue
                if entry.get("ereignis") == "claude_umgestellt":
                    claude = moment
                elif entry.get("ereignis") == "einstellung" and entry.get("art") == "arbeitsschirm":
                    changes.append(
                        (
                            moment,
                            entry.get("wert"),
                            claude is not None and (moment - claude).total_seconds() < 3,
                        )
                    )
                    if (
                        len(changes) > 2
                        and changes[-3][1] == changes[-1][1]
                        and (changes[-1][0] - changes[-2][0]).total_seconds() < 10
                    ):
                        del changes[-2:]  # tried out and put back at once
    return bool(changes) and changes[-1][1] == choice and changes[-1][2]


class AfterUpdate:
    """Corrects settings of older versions and tells the user about it."""

    def check_base_level(self, marker: Path) -> int:
        """Once after the update to 0.9.0: reset an old level of thinking. Returns its number,
        otherwise 0.

        Up to v8 Morph remembered every "Think harder" for good, and nobody saw it. If such a level
        is still there, it is reset and mentioned after the start.
        """
        if marker.exists():
            return 0
        level = self.config["gehirn"].get("gruendlichkeit")
        try:
            marker.write_text('{"geprueft": true}', encoding="utf-8")
        # without the marker it would ask at every start again: then rather touch nothing
        except OSError:
            return 0
        if effort.rank(level) == 0:
            return 0
        # if the file could not be changed, it holds all the same until the next start
        with suppress(OSError):
            self._set_base_level("low")
        self.log.write("einstellung", art="gruendlichkeit", wert="low", dauer="immer", vorher=level)
        return effort.rank(level) + 1

    def _say_old_level(self) -> None:
        if level := getattr(self, "_old_level", 0):
            self._old_level = 0
            self.reply(T("denken.zurueck", stufe=level))
        if getattr(self, "_new_opus", False):
            self._new_opus = False
            self.reply(T("modell.neues_opus", davor=getattr(self, "_model_before", "Opus 5.5")))
        if getattr(self, "_old_screen", ""):
            self._old_screen = ""
            self.reply(T("schirm.zurueck"))

    def check_screen(self, marker: Path) -> str:
        """Once after the update to 9.2: undo a fixed work screen that Claude had set by itself.
        Returns the screen, otherwise "".

        Then the one with the mouse counts again, and Morph says so after the start. Who it was is
        in the log; if it is not there, everything stays as it is.
        """
        if marker.exists():
            return ""
        marker.write_text('{"geprueft": true}', encoding="utf-8")
        choice = configuration.work_screen(self.config)
        if choice == "maus" or not set_by_claude(
            sorted(marker.parent.glob("protokoll-*.jsonl")), choice
        ):
            return ""
        self.config.values["augen"]["bildschirm"] = "maus"
        configuration.save_value(
            configuration.ROOT / "einstellungen.toml", "augen", "bildschirm", "maus"
        )
        self.log.write("einstellung", art="arbeitsschirm", wert="maus", vorher=choice)
        return choice

    def check_opus(self, marker: Path) -> bool:
        """Once after the update to 0.9.0: whoever said "Take Opus" and uses the subscription gets
        the newest. True: switched, which is said after the start.
        """
        if marker.exists():
            return False
        try:
            marker.write_text('{"geprueft": true}', encoding="utf-8")
            before = self.config["gehirn"].get("modell")
            old_models = ("claude-opus-5-5",)
            if self.config["gehirn"].get("weg") != "abo" or before not in old_models:
                return False
            self._model_before = {"claude-haiku-5-5": "Haiku", "claude-sonnet-5-5": "Sonnet"}.get(
                before, "Opus 5.5"
            )
            self.config["gehirn"]["modell"] = "claude-opus-5-6"
            configuration.save_value(
                configuration.ROOT / "einstellungen.toml", "gehirn", "modell", "claude-opus-5-6"
            )
        except OSError:  # as above: rather touch nothing than ask at every start
            return self.config["gehirn"]["modell"] == "claude-opus-5-6"
        self.log.write(
            "einstellung", art="modell", wert="opus56", vorher=getattr(self, "_model_before", "")
        )
        return True

    def _say_old_app(self) -> None:
        """After a new version the app in the taskbar still runs with the old one.

        It lacks menu items, and it takes "Restart yourself" for a crash.
        """
        environment = __import__("os").environ
        if environment.get("DIRIGENT_APP_PID", "").isdigit():
            from ..app.app import installed_version

            if (version_here := installed_version()) and environment.get(
                "DIRIGENT_APP_FASSUNG"
            ) != version_here:
                self.reply(T("app.alt"))
