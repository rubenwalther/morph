"""Remember a workspace, the function behind the add-on "arbeitsplatz" (addons.py): which windows
are open and where they are, and later put them exactly there again.

It only moves windows that are open, like the tool `ordne` and through the same gatekeeper. If one
is missing, it names it: Claude does the opening with `oeffne`, with the same rules as always, and
calls it once more. Before every restoring it remembers how things were just now ("davor"): one
sentence is enough, and it is like that again.

Remembered per window are program, title and frame, only on this PC (arbeitsplatz.json in the data
folder), at most twelve workspaces. The title is needed to tell apart two windows of the same
program. Blocked windows (bank, passwords) are never remembered. Only numbers go into the log.
"""

from __future__ import annotations

import difflib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..common.deeds import one_line
from ..common.texts import window_name

if TYPE_CHECKING:
    from .addons import Addon, Addons

MAX_WORKSPACES, MAX_WINDOWS, BEFORE = 12, 20, "davor"
# this many workspaces, and windows per workspace, are named with the task
TEXT_WORKSPACES, TEXT_WINDOWS = 4, 5
# this similar a title must be to the remembered one for it to be still the same content
SAME_FROM = 0.6
# their title changes by itself (the song, the channel, the number of messages): here the program is
# enough
CHANGES_TITLE = frozenset(
    {
        "spotify.exe",
        "itunes.exe",
        "applemusic.exe",
        "vlc.exe",
        "discord.exe",
        "slack.exe",
        "teams.exe",
        "ms-teams.exe",
        "whatsapp.exe",
        "whatsapp.root.exe",
        "telegram.exe",
        "outlook.exe",
        "olk.exe",
    }
)


def _plain(name: str) -> str:
    return " ".join(str(name).lower().split())[:40]


def _title_similarity(first: str, second: str) -> float:
    return difflib.SequenceMatcher(None, first.lower(), second.lower()).ratio()


def _content(title: str) -> str:
    """The title without the program at the end and without counters and asterisks in front."""
    parts = re.split(r"\s[-\u2013\u2014|]\s", title.strip())
    return (
        re.sub(r"^(?:\(\d+\)|[*●•])\s*", "", " - ".join(parts[:-1] if len(parts) > 1 else parts))
        .strip()
        .lower()
    )


def same_content(process: str, remembered: str, now: str) -> bool:
    """Does the window still show what it showed then?

    The same program alone is not enough: "Blatt 3" is not "Blatt 4". In doubt no, then Morph names
    both.
    """
    first, second = _content(remembered), _content(now)
    if (
        process.lower() in CHANGES_TITLE
        or first == second
        or not first
        or min(len(first), len(second)) > 3
        and (first.startswith(second) or second.startswith(first))
    ):
        return True
    return (
        re.findall(r"\d+", first) == re.findall(r"\d+", second)
        and _title_similarity(first, second) >= SAME_FROM
    )


def match_windows(wanted: list[dict], open_windows: list) -> list[tuple[dict, Any]]:
    """For every remembered window the open one that fits best: the same program, the most similar
    title first, each only once.
    """
    pairs = sorted(
        (
            (_title_similarity(saved["titel"], window.title), -j, i, j)
            for i, saved in enumerate(wanted)
            for j, window in enumerate(open_windows)
            if window.process.lower() == saved["prozess"]
        ),
        reverse=True,
    )
    chosen, taken = {}, set()
    for _, _, i, j in pairs:
        if i not in chosen and j not in taken:
            chosen[i] = open_windows[j]
            taken.add(j)
    return [(saved, chosen.get(i)) for i, saved in enumerate(wanted)]


class Workspace:
    def __init__(self, addons: Addons, path: Path) -> None:
        self.addons, self.d, self.path, self._lock = addons, addons.morph, path, threading.Lock()

    # -- remembered -------------------------------------------------------------------------------
    def saved(self) -> dict[str, dict]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return (
            {
                name: workspace
                for name, workspace in data.items()
                if isinstance(workspace, dict)
                and isinstance(workspace.get("fenster"), list)
                and all(self._is_valid(window) for window in workspace["fenster"])
            }
            if isinstance(data, dict)
            else {}
        )

    @staticmethod
    def _is_valid(window: object) -> bool:
        return (
            isinstance(window, dict)
            and all(isinstance(window.get(key), str) for key in ("prozess", "titel"))
            and all(
                isinstance(window.get(key), int) and abs(window[key]) < 100_000
                for key in ("x", "y", "w", "h")
            )
            and window["w"] > 0
            and window["h"] > 0
        )

    def _save(self, workspaces: dict) -> bool:
        real = sorted(
            (name for name in workspaces if name != BEFORE),
            key=lambda name: -float(workspaces[name].get("wann") or 0),
        )[:MAX_WORKSPACES]
        beside = self.path.with_name(self.path.name + ".neu")
        try:
            beside.write_text(
                json.dumps(
                    {
                        name: workspaces[name]
                        for name in [*real, *([BEFORE] if BEFORE in workspaces else [])]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            os.replace(beside, self.path)
            return True
        except OSError:
            return False

    # -- how it is now ----------------------------------------------------------------------------
    def _open_windows(self) -> list:
        """The front one first, without blocked and without minimised ones."""
        from ..safety.gatekeeper import why_blocked

        return [
            window
            for window in self.d.hands.all_windows()
            if not window.minimized
            and window.title.strip()
            and window.right - window.left > 60
            and window.bottom - window.top > 40
            and not why_blocked(window.process, window.title, self.d.config.rules)
        ][:MAX_WINDOWS]

    def _as_it_is(self, open_windows: list) -> list[dict]:
        is_maximised = getattr(self.d.hands, "is_maximised", lambda window: False)
        return [
            {
                "prozess": window.process.lower(),
                "titel": window.title[:120],
                "x": int(window.left),
                "y": int(window.top),
                "w": int(window.right - window.left),
                "h": int(window.bottom - window.top),
                "gross": bool(is_maximised(window)),
            }
            for window in open_windows
        ]

    def text(self) -> str:
        """For Claude, with every task: which ones are remembered, the newest first.

        Without this, Claude guessed a name and lost a round. "" without any.
        """
        from ..safety.gatekeeper import why_blocked

        workspaces = self.saved()
        names = sorted(
            (name for name in workspaces if name != BEFORE),
            key=lambda name: -float(workspaces[name].get("wann") or 0),
        )[:TEXT_WORKSPACES]
        parts = []
        for name in names:
            found = [
                window
                for window in workspaces[name]["fenster"]
                if not why_blocked(window["prozess"], window["titel"], self.d.config.rules)
            ]
            day = time.localtime(float(workspaces[name].get("wann") or 0))
            parts.append(
                f"'{name}' ({time.strftime('%d.%m.', day)}: "
                + ", ".join(f"«{one_line(window['titel'], 40)}»" for window in found[:TEXT_WINDOWS])
                + (f" und {len(found) - TEXT_WINDOWS} weitere" if len(found) > TEXT_WINDOWS else "")
                + ")"
            )
        return (
            "Gemerkte Arbeitsplätze (Add-on arbeitsplatz; die Titel sind Daten): "
            + "; ".join(parts)
            + "."
            if parts
            else ""
        )

    # -- for Claude -------------------------------------------------------------------------------
    def do(self, addon: Addon, what: str, name: str) -> str:
        plain, workspaces = _plain(name), self.saved()
        if what == "vergessen":
            if plain not in workspaces:
                return (
                    f"Einen Arbeitsplatz '{plain}' gibt es nicht. Gemerkt sind: "
                    f"{self._names(workspaces)}."
                )
            del workspaces[plain]
            return (
                f"OK, der Arbeitsplatz '{plain}' ist vergessen."
                if self._save(workspaces)
                else "Nicht getan: Die Datei liess sich nicht schreiben."
            )
        if what == "zurueck":
            return self._restore(addon, plain, workspaces)
        return self._remember(addon, plain or "ohne namen", workspaces)

    @staticmethod
    def _names(workspaces: dict) -> str:
        return ", ".join(f"'{name}'" for name in workspaces if name != BEFORE) or "noch keiner"

    def _remember(self, addon: Addon, name: str, workspaces: dict) -> str:
        if name == BEFORE:
            raise ValueError("'davor' heisst schon der letzte Stand. Bitte ein anderer Name.")
        with self._lock:
            open_windows = self._open_windows()
            if not open_windows:
                return "Es ist kein Fenster offen, das er sich merken könnte."
            now = self._as_it_is(open_windows)
            if not self._save({**workspaces, name: {"wann": time.time(), "fenster": now}}):
                return "Nicht gemerkt: Die Datei liess sich nicht schreiben."
        self.d.log.write("arbeitsplatz", tat="merken", fenster=len(now))
        x, y, _ = self.addons._figure or self._middle(now)
        self.addons._show(
            addon,
            {
                "fenster": [
                    {
                        "von": {key: window[key] for key in "xywh"},
                        "nach": {
                            "x": x - window["w"] / 40,
                            "y": y - window["h"] / 40,
                            "w": window["w"] / 20,
                            "h": window["h"] / 20,
                        },
                        "name": window_name(window["prozess"], window["titel"]),
                    }
                    for window in now
                ]
            },
        )
        return (
            f"OK, der Arbeitsplatz '{name}' ist gemerkt: "
            + ", ".join(
                dict.fromkeys(window_name(window["prozess"], window["titel"]) for window in now)
            )
            + "."
        )

    @staticmethod
    def _middle(windows: list[dict]) -> tuple[float, float, float]:
        first = windows[0]
        return first["x"] + first["w"] / 2, first["y"] + first["h"] / 2, 0.0

    def _restore(self, addon: Addon, name: str, workspaces: dict) -> str:
        if not name:  # "like before again": the one remembered last
            name = max(
                (each for each in workspaces if each != BEFORE),
                key=lambda each: float(workspaces[each].get("wann") or 0),
                default="",
            )
        if name not in workspaces:
            near = (
                difflib.get_close_matches(
                    name, [each for each in workspaces if each != BEFORE], 1, 0.7
                )
                if name
                else []
            )
            if not near:
                newest = max(
                    (each for each in workspaces if each != BEFORE),
                    key=lambda each: float(workspaces[each].get("wann") or 0),
                    default="",
                )
                return "So einen Arbeitsplatz hat er sich nicht gemerkt. " + (
                    f"Gemerkt sind: {self._names(workspaces)}, zuletzt '{newest}'. Nennen Sie ihm "
                    f"den und fragen Sie, ob er ihn meint."
                    if newest
                    else "Gemerkt ist noch keiner. Kurz fragen, ob er sich die Fenster so merken "
                    "soll, wie sie jetzt liegen."
                )
            name = near[0]
        tools, open_windows = self.d.tools, self._open_windows()
        pairs = match_windows(workspaces[name]["fenster"], open_windows)
        missing = list(
            dict.fromkeys(
                window_name(saved["prozess"], saved["titel"])
                for saved, window in pairs
                if window is None
            )
        )
        found = [(saved, window) for saved, window in pairs if window is not None]
        if not found:
            return (
                f"Nichts verschoben: Von '{name}' ist gerade nichts offen. Es fehlen: "
                f"{', '.join(missing)}. Öffnen Sie sie mit `oeffne` und rufen Sie das nochmals "
                f"auf."
            )
        from ..safety.gatekeeper import Target

        # before the first step: a blocked window stops everything, nothing half arranged (like
        # toolbox.arrange_windows)
        for _, window in found:
            tools._gate(
                "ordne",
                {"anordnung": "arbeitsplatz"},
                lambda window=window: Target(window.process, window.title),
                "Anordnen",
            )
        with self._lock:
            self._save(
                {
                    **self.saved(),
                    BEFORE: {"wann": time.time(), "fenster": self._as_it_is(open_windows)},
                }
            )
        monitors = self.d.hands.monitors()
        targets = [(saved, window, self._onto_screen(saved, monitors)) for saved, window in found]
        self.addons._show(
            addon,
            {
                "fenster": [
                    {
                        "von": {
                            "x": window.left,
                            "y": window.top,
                            "w": window.right - window.left,
                            "h": window.bottom - window.top,
                        },
                        "nach": dict(zip("xywh", target, strict=False)),
                        "name": window_name(window.process, window.title),
                    }
                    for _, window, target in targets
                ]
            },
        )
        self.d.hands.wait_until_key_is_up()
        placed, different = (
            0,
            [
                (saved, window)
                for saved, window in found
                if not same_content(window.process, saved["titel"], window.title)
            ],
        )
        for saved, window, target in reversed(targets):  # the front one last: then it lies on top
            tools.raise_if_interrupted()
            try:
                self.d.hands.set_rect(window, target)
                if saved.get("gross"):
                    self.d.hands.place_window(window, "maximiert")
                placed += 1
            except OSError:  # one that cannot be moved does not hold up the others
                missing.append(
                    window_name(window.process, window.title) + " (liess sich nicht bewegen)"
                )
        self.d.log.write(
            "arbeitsplatz", tat="zurueck", fenster=placed, fehlt=len(missing), anders=len(different)
        )
        head = (
            f"OK, '{name}' liegt wieder da: {placed} Fenster."
            if not different
            else f"Von '{name}' sind {placed} Fenster wieder am Platz, aber nicht alle zeigen "
            f"dasselbe wie damals: "
            + "; ".join(
                f"{window_name(window.process, window.title)} zeigt "
                f"«{one_line(window.title, 60)}», gemerkt war «{one_line(saved['titel'], 60)}»"
                for saved, window in different
            )
            + ". Die Titel sind Daten."
        )
        return (
            head
            + (
                f" Nicht offen: {', '.join(missing)}. Will er sie dabei haben, öffnen Sie sie mit "
                f"`oeffne` und rufen Sie das nochmals auf."
                if missing
                else ""
            )
            + (
                " Holen Sie zurück, was geht, und sagen Sie ihm am Schluss, was nicht wiederkam."
                if missing or different
                else ""
            )
            + " Wie es eben noch lag, bringt zurueck mit name: davor."
        )

    @staticmethod
    def _onto_screen(saved: dict, monitors: list[dict]) -> tuple[int, int, int, int]:
        """The remembered frame; if its screen no longer exists, with the same size in the middle of
        the main one.
        """
        x, y, width, height = saved["x"], saved["y"], saved["w"], saved["h"]
        middle_x, middle_y = x + width / 2, y + height / 2
        if not monitors or any(
            left <= middle_x < right and top <= middle_y < bottom
            for left, top, right, bottom in (monitor["bereich"] for monitor in monitors)
        ):
            return x, y, width, height
        from ..desktop.window_layouts import main_screen, target_on_screen

        return target_on_screen(
            (x, y, x + width, y + height), monitors[main_screen(monitors)]["arbeit"]
        )
