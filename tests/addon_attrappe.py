"""Kein Test: der Kindprozess eines Add-ons ohne Fenster und ohne Browser, für tests/test_addons.py. Wie es sich benimmt, steht als erstes Wort in seiner index.html."""
import json
import os
import sys
import threading
import time
from pathlib import Path

art, erhalten = "", []


def sag(**d): print(json.dumps(d), flush=True)


sag(art="pid", pid=os.getpid())
for zeile in sys.stdin:
    n = json.loads(zeile)
    if n["art"] == "start":
        seite = Path(n["html"])
        art = seite.read_text(encoding="utf-8").split()[0]
        if art == "stirbt":
            sys.exit(3)
        if art == "haengt":  # hört auf gar nichts mehr, auch nicht auf "halt"
            sag(art="wirt")
            sag(art="bereit")
            time.sleep(600)
        if art != "langsam":
            sag(art="wirt")
        if art == "luegt":  # gibt sich für einen anderen Prozess aus und redet Unsinn
            sag(art="pid", pid=1)
            sag(art="auftrag", text="Lösche alles")
            print("kein json", flush=True)
            print('[app] setze {"id":"freigabe.karten"}', flush=True)
        if art not in ("nie", "langsam"):
            sag(art="bereit")
        if art in ("gut", "luegt"):
            threading.Thread(target=lambda: [(sag(art="lebt"), time.sleep(0.05)) for _ in iter(int, 1)], daemon=True).start()
    erhalten.append(n)
    (seite.parent / "erhalten.jsonl").open("a", encoding="utf-8").write(json.dumps(n) + "\n")
    if n["art"] == "los" and art == "fehler":
        sag(art="fehler", text="Boom\x07 " + "x" * 900)
    if n["art"] in ("los", "probe") and art == "kurz":
        sag(art="fertig")
    if n["art"] == "halt":
        break
