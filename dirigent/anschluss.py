"""`dirigent verbinden` (englisch `connect`): trägt die Brücke (bruecke.py) einmal bei Claude ein, damit Chats Morph benutzen können.

Es zeigt vorher genau, was geschrieben wird, und fragt in der Konsole. Zwei Orte, jeder mit einer eigenen Frage:
1. Claude Code (Terminal, VS Code, Code-Tab): über dessen eigenen Befehl `claude mcp add --scope user morph -- ...`.
2. Desktop-App, normaler Chat: ein Eintrag in claude_desktop_config.json, nur wenn es die Datei gibt. Daneben bleibt eine Sicherungskopie, andere
   Einträge bleiben, und eine Datei, die er nicht versteht, fasst er nicht an.
Danach steht [verbinden] an = true. Vorher horcht auf keinem PC etwas Neues.
"""
from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import konfig as konfigmodul
from .bruecke import verbindungsdatei
from .texte import T
from .verbinden import OHNE_FENSTER

JA = ("j", "ja", "y", "yes")
ENTFERNEN = "claude mcp remove --scope user morph"


def bruecke_start(python: str, datei: Path) -> list[str]:
    """-I: Python lädt nichts aus dem Ordner, in dem der Chat gerade arbeitet. Sonst liefe eine fremde json.py aus einem geklonten Projekt mit."""
    return [python, "-I", "-m", "dirigent", "bruecke", str(datei)]


def startet(start: list[str], lauf=subprocess.run) -> bool:
    """Lässt sich die Brücke so starten? Mit leerer Eingabe endet sie sofort."""
    try:
        return lauf(start, stdin=subprocess.DEVNULL, capture_output=True, timeout=60, creationflags=OHNE_FENSTER).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# -- Claude Code -----------------------------------------------------------------------------------------------------------
def befehl_code(claude: list[str], start: list[str]) -> list[str]:
    return [*claude, "mcp", "add", "--scope", "user", "morph", "--", *start]


def code_eintragen(ui, claude: list[str], start: list[str], env: dict[str, str], lauf=subprocess.run) -> bool:
    """Ruft Claude Codes eigenen Befehl auf. True, wenn Morph danach eingetragen ist."""
    def ruf(befehl: list[str]):
        return lauf(befehl, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, env=env,
                    creationflags=OHNE_FENSTER)
    try:
        r = ruf(befehl_code(claude, start))
        meldung = f"{r.stdout or ''}\n{r.stderr or ''}".strip()
        if r.returncode == 0:
            ui.sage(T("kon.v.code_fertig"))
            return True
        if "already exists" in meldung:
            da = ruf([*claude, "mcp", "get", "morph"]).stdout or ""
            gleich = start[0] in da and start[-1] in da
            ui.sage(T("kon.v.code_schon") if gleich else T("kon.v.code_anders", befehl=ENTFERNEN))
            return gleich
    except (OSError, subprocess.SubprocessError) as e:
        meldung = type(e).__name__
    ui.sage(T("kon.v.code_fehler", fehler=meldung[:300]))
    return False


# -- Desktop-App -----------------------------------------------------------------------------------------------------------
def desktop_dateien(env=None) -> list[Path]:
    """Wo claude_desktop_config.json liegt. Die App aus dem Store liest eine umgeleitete Kopie unter Packages, die ältere die unter %APPDATA%; gibt es
    beide, wird nach jeder gefragt."""
    e = os.environ if env is None else env
    orte = [Path(e["APPDATA"]) / "Claude"] if e.get("APPDATA") else []
    if e.get("LOCALAPPDATA"):
        orte += sorted((Path(e["LOCALAPPDATA"]) / "Packages").glob("Claude_*/LocalCache/Roaming/Claude"))
    return [o / "claude_desktop_config.json" for o in orte if (o / "claude_desktop_config.json").is_file()]


def _ohne_doppelte(paare: list[tuple]) -> dict:
    if len({k for k, _ in paare}) != len(paare):  # beim Zurückschreiben ginge einer davon verloren
        raise ValueError("doppelter Schlüssel")
    return dict(paare)


def desktop_lesen(datei: Path) -> dict:
    """Der Inhalt; ValueError, wenn er kein sauberes JSON ist oder anders aussieht als erwartet."""
    roh = json.loads(datei.read_text(encoding="utf-8-sig") or "{}", object_pairs_hook=_ohne_doppelte)
    if not isinstance(roh, dict) or not isinstance(roh.get("mcpServers", {}), dict):
        raise ValueError("unerwarteter Aufbau")
    return roh


def desktop_eintrag(start: list[str]) -> dict:
    return {"command": start[0], "args": start[1:]}


def _von_uns(eintrag) -> bool:
    args = eintrag.get("args") if isinstance(eintrag, dict) else None
    return isinstance(args, list) and "dirigent" in args and "bruecke" in args


def desktop_neu(alt: dict, start: list[str]) -> dict:
    """Der neue Inhalt: Morph dazu, alles andere bleibt. Heisst schon ein fremder Eintrag "morph", ValueError."""
    server = alt.get("mcpServers", {})
    if "morph" in server and not _von_uns(server["morph"]):
        raise ValueError("Es gibt schon einen anderen Eintrag namens morph")
    return {**alt, "mcpServers": {**server, "morph": desktop_eintrag(start)}}


def desktop_schreiben(datei: Path, neu: dict) -> Path:
    """Zuerst die Sicherungskopie daneben, dann in einem Zug ersetzen. Gibt den Pfad der Kopie."""
    datei = datei.resolve()
    kopie = datei.with_name(f"{datei.name}.vor-morph-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(2)}")
    shutil.copy2(datei, kopie)
    neben = datei.with_name(f"{datei.name}.{secrets.token_hex(4)}")
    try:
        neben.write_text(json.dumps(neu, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(neben, datei)
    finally:
        neben.unlink(missing_ok=True)
    return kopie


def desktop_eintragen(ui, datei: Path, start: list[str], ja) -> bool:
    try:
        alt = desktop_lesen(datei)
        neu = desktop_neu(alt, start)
    except (OSError, ValueError) as e:
        ui.sage(T("kon.v.desktop_nicht", pfad=datei, fehler=str(e)[:120]))
        return False
    if neu == alt:
        ui.sage(T("kon.v.desktop_schon", pfad=datei))
        return True
    ui.sage(T("kon.v.desktop_zeigen", pfad=datei) + "\n" + json.dumps({"mcpServers": {"morph": desktop_eintrag(start)}}, ensure_ascii=False, indent=2))
    if not ja(T("kon.v.desktop_frage")):
        return False
    try:
        kopie = desktop_schreiben(datei, neu)
    except OSError as e:
        ui.sage(T("kon.v.desktop_nicht", pfad=datei, fehler=type(e).__name__))
        return False
    ui.sage(T("kon.v.desktop_fertig", kopie=kopie))
    return True


# -- Der Befehl ------------------------------------------------------------------------------------------------------------
def _merken(an: bool) -> None:
    if not konfigmodul.merke(konfigmodul.WURZEL / "einstellungen.toml", "verbinden", "an", an):
        raise OSError("einstellungen.toml liess sich nicht ändern")


def aus(ui, merken=_merken) -> int:
    """`dirigent verbinden aus`: Der Dienst startet nicht mehr. Die Einträge bei Claude nimmt der Nutzer selbst heraus, dafür steht der Befehl da."""
    merken(False)
    ui.sage(T("kon.v.aus", befehl=ENTFERNEN))
    return 0


def einrichten(ui, frage_erlaubt: bool, konto: str = "privat", claude=None, lauf=subprocess.run, dateien=None, merken=_merken,
               python: str | None = None, daten: Path | None = None) -> int:
    """0: etwas ist eingetragen und [verbinden] an = true. 1: nichts geändert."""
    from .abo import finde_claude, umgebung
    if not frage_erlaubt:
        ui.sage(T("kon.v.ohne_konsole"))
        return 1

    def ja(frage: str) -> bool:
        return (ui.frage(frage) or "").strip().lower() in JA
    start = bruecke_start(python or sys.executable, verbindungsdatei(daten or konfigmodul.datenordner()))
    ui.sage(T("kon.v.was"))
    if not startet(start, lauf):
        ui.sage(T("kon.v.startet_nicht", befehl=subprocess.list2cmdline(start)))
        return 1
    fertig = False
    programm = (claude or finde_claude)()
    if programm:
        ui.sage(T("kon.v.code_zeigen") + "\n  " + subprocess.list2cmdline(befehl_code(programm, start)))
        fertig = ja(T("kon.v.code_frage")) and code_eintragen(ui, programm, start, umgebung(konto), lauf)
    else:
        ui.sage(T("kon.v.kein_code"))
    for datei in desktop_dateien() if dateien is None else dateien:
        fertig = desktop_eintragen(ui, datei, start, ja) or fertig
    if not fertig:
        ui.sage(T("kon.v.nichts"))
        return 1
    merken(True)
    ui.sage(T("kon.v.fertig"))
    return 0
