"""Opens the overlay on a real Windows, asks its page for an answer and closes it again.

For .github/workflows/windows.yml; needs no microphone, no GPU and no Claude.
"""

import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.common.event_log import EventLog  # noqa: E402
from morph.overlay.stage import Stage  # noqa: E402

log = Path(tempfile.gettempdir()) / "overlay.jsonl"
overlay = Stage(True, EventLog(log))
until = time.monotonic() + 90
while time.monotonic() < until and not (
    log.exists() and '"buehne_da"' in log.read_text(encoding="utf-8")
):
    time.sleep(1)
overlay.send({"art": "sage", "text": "Hello", "lesen": True})
time.sleep(5)
alive = overlay.is_alive()
overlay.end()
print(log.read_text(encoding="utf-8") if log.exists() else "nothing in the log")
sys.exit(0 if alive else "the overlay did not stay open")
