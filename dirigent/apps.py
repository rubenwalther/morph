"""Verzeichnis der Programme aus dem Startmenü und der gespeicherten Seiten, für "öffne ..." ohne Klicks."""
from __future__ import annotations

import difflib
import json
import os
import re
import subprocess
from pathlib import Path

WEG = re.compile(r"\b(deinstallieren|uninstall|hilfe|help|readme|lizenz|license|website|dokumentation|documentation|release notes)\b", re.I)
# Gleiche Programme mit deutschem und englischem Namen; gesucht wird zuerst genau, dann in der ganzen Gruppe.
GRUPPEN = [{"rechner", "taschenrechner", "calculator"}, {"editor", "texteditor", "notepad", "notizblock"},
           {"einstellungen", "settings"}, {"explorer", "datei explorer", "file explorer"},
           {"vs code", "vscode", "code", "visual studio code"}, {"chrome", "google chrome"}, {"edge", "microsoft edge"},
           {"terminal", "windows terminal"}, {"word", "microsoft word"}, {"excel", "microsoft excel"}, {"paint", "microsoft paint"},
           {"aufgabenplanung", "task scheduler"}, {"task manager", "taskmanager", "task-manager"}, {"kamera", "camera"},
           {"uhr", "clock", "alarm clock", "wecker"}, {"fotos", "photos"}, {"snipping tool", "snippingtool", "ausschneiden"}]
# Wenn das Startmenü sie nicht nennt: Windows-Programme, die immer da sind.
SYSTEM = {"calculator": "calc.exe", "notepad": "notepad.exe", "paint": "mspaint.exe", "settings": "ms-settings:",
          "file explorer": "explorer.exe", "windows terminal": "wt.exe", "snipping tool": "snippingtool.exe"}


def schluessel(name: str) -> str:
    name = re.sub(r"[^\w ]+", " ", name.lower()).strip()
    return re.sub(r"\s+", " ", name)


class Verzeichnis:
    def __init__(self, seiten: dict[str, str], eintraege: dict[str, str] | None = None):
        self.seiten = {schluessel(k): v for k, v in seiten.items()}
        self.eintraege = eintraege if eintraege is not None else _startmenue()

    def finde(self, name: str) -> tuple[str, str] | None:
        """('app', Ziel) oder ('seite', URL) oder None. Nur eindeutige Treffer, sonst entscheidet Claude."""
        k = schluessel(name)
        namen = [k] + sorted(next((g for g in GRUPPEN if k in g), set()) - {k})
        for n in namen:
            if n in self.seiten:
                return "seite", self.seiten[n]
            if n in self.eintraege:
                return "app", self.eintraege[n]
        for n in namen:
            if n in SYSTEM:
                return "app", SYSTEM[n]
        anfang = [n for n in self.eintraege if n.startswith(k + " ") or n.endswith(" " + k)]
        if len(anfang) == 1:
            return "app", self.eintraege[anfang[0]]
        nah = difflib.get_close_matches(k, list(self.eintraege) + list(self.seiten), n=2, cutoff=0.88)
        if len(nah) == 1:
            return ("seite", self.seiten[nah[0]]) if nah[0] in self.seiten else ("app", self.eintraege[nah[0]])
        return None

    def installiert(self, name: str) -> str:
        """Das Ziel des Programms, das genau so heisst (auch in der anderen Sprache), sonst "". Anders als `finde` rät es nie: Danach richtet sich der Pförtner."""
        k = schluessel(name)
        namen = [k] + sorted(next((g for g in GRUPPEN if k in g), set()) - {k})
        return next((self.eintraege[n] for n in namen if n in self.eintraege), "") or next((SYSTEM[n] for n in namen if n in SYSTEM), "")

    def aehnlich(self, name: str) -> list[str]:
        return difflib.get_close_matches(schluessel(name), list(self.eintraege) + list(self.seiten), n=5, cutoff=0.5)

    def oeffne(self, name: str) -> tuple[bool, str]:
        treffer = self.finde(name)
        if treffer is None:
            from .texte import T
            return False, T("apps.nicht_gefunden", name=name, aehnlich=", ".join(self.aehnlich(name)) or T("apps.nichts"))
        art, ziel = treffer
        if art == "seite":
            import webbrowser
            webbrowser.open(ziel)
        elif ziel.startswith("shell:"):
            subprocess.Popen(["explorer.exe", ziel])
        else:
            os.startfile(ziel)  # noqa: S606, nur Ziele aus dem eigenen Startmenü
        from .texte import T, programmname
        return True, T("apps.oeffnet", name=programmname(name))


def _startmenue() -> dict[str, str]:
    aus: dict[str, str] = {}
    for basis in (os.environ.get("PROGRAMDATA", ""), os.environ.get("APPDATA", "")):
        ordner = Path(basis) / "Microsoft/Windows/Start Menu/Programs"
        if basis and ordner.is_dir():
            for lnk in ordner.rglob("*.lnk"):
                if not WEG.search(lnk.stem):
                    aus.setdefault(schluessel(lnk.stem), str(lnk))
    try:  # Apps aus dem Store (Rechner, Einstellungen, Terminal ...)
        befehl = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"
        roh = subprocess.run(["powershell", "-NoProfile", "-Command", befehl], capture_output=True, timeout=15,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.decode("utf-8", "replace")
        for a in json.loads(roh.strip().lstrip("\ufeff") or "[]"):
            if a.get("Name") and a.get("AppID") and not WEG.search(a["Name"]):
                aus.setdefault(schluessel(a["Name"]), "shell:AppsFolder\\" + a["AppID"])
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return aus
