"""Reisst eine Bibliothek das ganze Programm mit (Code 3221225477), steht in absturz.txt, absturz_buehne.txt oder absturz_app.txt, wo jeder Faden gerade war. Nur Dateinamen und Zeilen,
keine Texte.

Geschrieben wird das von faulthandler, und unter Windows meldet es jede Ausnahme, die eine Bibliothek wirft, auch die, die COM gleich selbst wieder fängt: 0x80010108 (die Gegenseite ist weg),
0x8001010d (gerade nicht möglich). Auf dem PC des Nutzers standen am 23.12.2026 31 solche als "Windows fatal exception" da, 411 KB, und kein einziger Absturz. Abstellen lässt sich das dort nicht, und
mitten im Absturz lässt sich nichts mehr aussortieren. Darum räumt das Programm die Datei auf, solange es lebt, denn dann war es keiner: beim Start, was vorher war, und danach jede Minute.
"""
from __future__ import annotations

import atexit
import os
import re
import sys
import threading
import time
from pathlib import Path

HOECHSTENS = 120_000  # Zeichen; die neusten Abstürze bleiben, rund acht
RUHT_S = 2.0  # so lange darf nichts dazukommen, bevor er sie anfasst: Vielleicht schreibt faulthandler gerade
TAKT_S = 60.0
_TEIL = re.compile(r"(?m)^(?=--- |Windows fatal exception|Fatal Python error)")
_CODE = re.compile(r"Windows fatal exception: code 0x([0-9a-f]{8})", re.I)
_datei = None


def _harmlos(block: str) -> bool:
    """Trägt sie eine Nummer von COM und seinen Verwandten (0x8001.... bis 0x80FF....)? Echte Abstürze haben andere: access violation, 0xc0000409, 0x80000003."""
    m = _CODE.match(block)
    return m is not None and 0x8001 <= int(m[1], 16) >> 16 <= 0x80FF


def _lesbar(block: str) -> str:
    """Der Faden, in dem es geschah, zuerst: Sonst steht er irgendwo zwischen dreissig wartenden."""
    kopf, *faeden = block.rstrip("\n").split("\n\n")
    return "\n\n".join([kopf, *sorted(faeden, key=lambda f: not f.startswith("Current thread"))]) + "\n"


def bereinige(text: str, laeuft: bool = False) -> str:
    """Nur, was ein Absturz war oder gewesen sein kann, das Älteste zuoberst. laeuft: Der letzte Abschnitt ist der des Programms, das noch lebt."""
    laeufe: list[list[str]] = []  # je Start: seine Zeile, dann was danach kam
    for t in filter(None, _TEIL.split(text)):
        if t.startswith("--- Start") or not laeufe:
            laeufe.append([])
        laeufe[-1].append(t)
    aus: list[str] = []
    for nr, lauf in enumerate(laeufe, 1):
        jetzt = laeuft and nr == len(laeufe)
        bleibt = [_lesbar(b) for b in lauf if not b.startswith("--- ") and not _harmlos(b)]
        if not jetzt and _harmlos(lauf[-1]):  # das Letzte, was dieses Programm von sich gab, ohne sich zu verabschieden: Fing es doch niemand, stünde es sonst nirgends
            bleibt.append(f"{lauf[-1].splitlines()[0]} (von COM, wohl abgefangen; das Programm endete danach ohne Abschied)\n")
        if bleibt or jetzt:
            aus.append("".join([b for b in lauf[:1] if b.startswith("--- ")] + bleibt))
    da, voll = [], 0
    for t in reversed(aus):
        if da and voll + len(t) > HOECHSTENS:
            break
        da.append(t[:HOECHSTENS])
        voll += len(da[-1])
    return "".join(reversed(da))


def raeume(datei, laeuft: bool = True) -> bool:
    """Die offene Datei neu schreiben, wenn es etwas wegzuräumen gibt. faulthandler schreibt danach in dieselbe weiter."""
    gross = os.fstat(datei.fileno()).st_size
    text = Path(datei.name).read_text(encoding="utf-8", errors="replace")
    if (neu := bereinige(text, laeuft)) == text:
        return False
    if laeuft:
        time.sleep(RUHT_S)
        if os.fstat(datei.fileno()).st_size != gross:
            return False
    datei.seek(0)
    datei.truncate()
    datei.write(neu)
    datei.flush()
    return True


def _waechter(datei) -> None:
    while True:
        time.sleep(TAKT_S)
        try:
            raeume(datei)
        except (OSError, ValueError):  # gerade von einem anderen Programm gelesen, oder er beendet sich
            pass


def spur(pfad: Path) -> None:
    """Ab jetzt hinterlässt ein Absturz hier seine Spur. Ohne sie läuft das Programm genauso."""
    global _datei
    import faulthandler
    try:
        datei = open(pfad, "a", encoding="utf-8")  # noqa: SIM115  bleibt offen, solange er läuft
        try:
            raeume(datei, laeuft=False)
        except (OSError, ValueError):
            pass
        datei.write(f"--- Start {time.strftime('%d.%m.%Y %H:%M:%S')}\n")
        datei.flush()
        faulthandler.enable(datei, all_threads=True)
        _datei = datei
    except (OSError, ValueError, RuntimeError):
        return
    atexit.register(ende)
    if sys.platform == "win32":  # nur dort meldet faulthandler auch, was gefangen wird
        threading.Thread(target=_waechter, args=(datei,), daemon=True, name="absturz").start()


def ende() -> None:
    """Das Programm hört von selbst auf: Was eben noch dastand, war kein Absturz."""
    global _datei
    datei, _datei = _datei, None
    if datei is not None:
        try:
            datei.write("--- Ende\n")
            datei.flush()
        except (OSError, ValueError):
            pass
