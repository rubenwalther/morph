"""The programs from the start menu and the saved pages, for "open ..." without clicks."""

from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
from pathlib import Path

SKIP = re.compile(
    r"\b(deinstallieren|uninstall|hilfe|help|readme|lizenz|license|website|dokumentation|"
    r"documentation|release notes)\b",
    re.I,
)
# The same programs with a German and an English name; first searched exactly, then in the whole
# group.
GROUPS = [
    {"rechner", "taschenrechner", "calculator"},
    {"editor", "texteditor", "notepad", "notizblock"},
    {"einstellungen", "settings"},
    {"explorer", "datei explorer", "file explorer"},
    {"vs code", "vscode", "code", "visual studio code"},
    {"chrome", "google chrome"},
    {"edge", "microsoft edge"},
    {"terminal", "windows terminal"},
    {"word", "microsoft word"},
    {"excel", "microsoft excel"},
    {"paint", "microsoft paint"},
    {"aufgabenplanung", "task scheduler"},
    {"task manager", "taskmanager", "task-manager"},
    {"kamera", "camera"},
    {"uhr", "clock", "alarm clock", "wecker"},
    {"fotos", "photos"},
    {"snipping tool", "snippingtool", "ausschneiden"},
]
# Windows programs that are always there, in case the start menu does not name them.
SYSTEM = {
    "calculator": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "settings": "ms-settings:",
    "file explorer": "explorer.exe",
    "windows terminal": "wt.exe",
    "snipping tool": "snippingtool.exe",
}


def normal_name(name: str) -> str:
    name = re.sub(r"[^\w ]+", " ", name.lower()).strip()
    return re.sub(r"\s+", " ", name)


class AppDirectory:
    def __init__(self, pages: dict[str, str], entries: dict[str, str] | None = None) -> None:
        self.pages = {normal_name(key): value for key, value in pages.items()}
        self.entries = entries if entries is not None else _start_menu()

    def find(self, name: str) -> tuple[str, str] | None:
        """('app', target) or ('seite', URL) or None. Only clear hits, otherwise Claude decides."""
        key = normal_name(name)
        candidates = [key] + sorted(
            next((group for group in GROUPS if key in group), set()) - {key}
        )
        for candidate in candidates:
            if candidate in self.pages:
                return "seite", self.pages[candidate]
            if candidate in self.entries:
                return "app", self.entries[candidate]
        for candidate in candidates:
            if candidate in SYSTEM:
                return "app", SYSTEM[candidate]
        matches = [
            candidate
            for candidate in self.entries
            if candidate.startswith(key + " ") or candidate.endswith(" " + key)
        ]
        if len(matches) == 1:
            return "app", self.entries[matches[0]]
        close = difflib.get_close_matches(
            key, list(self.entries) + list(self.pages), n=2, cutoff=0.88
        )
        if len(close) == 1:
            return (
                ("seite", self.pages[close[0]])
                if close[0] in self.pages
                else ("app", self.entries[close[0]])
            )
        return None

    def installed_target(self, name: str) -> str:
        """The target of the program with exactly this name (also in the other language), otherwise
        "".

        Unlike `find` it never guesses: the gatekeeper goes by it.
        """
        key = normal_name(name)
        candidates = [key] + sorted(
            next((group for group in GROUPS if key in group), set()) - {key}
        )
        return next(
            (self.entries[candidate] for candidate in candidates if candidate in self.entries), ""
        ) or next((SYSTEM[candidate] for candidate in candidates if candidate in SYSTEM), "")

    def similar(self, name: str) -> list[str]:
        return difflib.get_close_matches(
            normal_name(name), list(self.entries) + list(self.pages), n=5, cutoff=0.5
        )

    def launch(self, name: str) -> tuple[bool, str]:
        hit = self.find(name)
        if hit is None:
            from ..common.texts import T

            return False, T(
                "apps.nicht_gefunden",
                name=name,
                aehnlich=", ".join(self.similar(name)) or T("apps.nichts"),
            )
        kind, target = hit
        if kind == "seite":
            import webbrowser

            webbrowser.open(target)
        elif target.startswith("shell:"):
            subprocess.Popen(["explorer.exe", target])
        else:
            os.startfile(target)  # noqa: S606, only targets from the user's own start menu
        from ..common.texts import T, program_name

        return True, T("apps.oeffnet", name=program_name(name))


def _start_menu() -> dict[str, str]:
    out: dict[str, str] = {}
    for base in (os.environ.get("PROGRAMDATA", ""), os.environ.get("APPDATA", "")):
        folder = Path(base) / "Microsoft/Windows/Start Menu/Programs"
        if base and folder.is_dir():
            for lnk in folder.rglob("*.lnk"):
                if not SKIP.search(lnk.stem):
                    out.setdefault(normal_name(lnk.stem), str(lnk))
    try:  # apps from the store (calculator, settings, terminal ...)
        command = (
            "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-StartApps |"
            " ConvertTo-Json -Compress"
        )
        raw = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            timeout=15,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        ).stdout.decode("utf-8", "replace")
        for app in json.loads(raw.strip().lstrip("\ufeff") or "[]"):
            if app.get("Name") and app.get("AppID") and not SKIP.search(app["Name"]):
                out.setdefault(normal_name(app["Name"]), "shell:AppsFolder\\" + app["AppID"])
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return out
