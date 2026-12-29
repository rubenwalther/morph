"""Kein Test: derselbe Kindprozess wie addons.main, aber mit einem echten Browser statt Qt (PySide6 fehlt unter Linux). Der Wirt, das Sieb und die Seite des Add-ons sind die echten. Für tests/test_addons_seite.py."""
import json
import os
import queue
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.addon_host import addons  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

print(json.dumps({"art": "pid", "pid": os.getpid()}), flush=True)
post: queue.Queue = queue.Queue()
threading.Thread(target=lambda: [post.put(z) for z in sys.stdin] + [post.put(None)], daemon=True).start()
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width": 1000, "height": 700})
    sieb = addons.Sieve()
    pg.on("console", lambda n: (d := sieb(n.text)) and print(json.dumps(d), flush=True))
    pg.set_content(addons.host_page())
    seite, ende = "", time.monotonic() + 60
    while time.monotonic() < ende:
        try:
            z = post.get_nowait()
        except queue.Empty:
            pg.wait_for_timeout(25)
            continue
        if z is None or (n := json.loads(z))["art"] == "halt":
            break
        if n["art"] == "start":
            seite = addons.page_of(n["html"])
        elif n["art"] == "schirme":
            pg.evaluate("n => window.vonMorph(n)", {"art": "schirm", "links": 0, "oben": 0})
            pg.evaluate("n => window.vonMorph(n)", {"art": "lade", "html": seite})
        else:
            pg.evaluate("n => window.vonMorph(n)", n)
    b.close()
