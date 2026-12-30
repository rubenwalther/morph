"""The crash log must never be what brings Morph down.

On 2026-12-30 it did, on Windows. COM reported an exception that was caught, as it often does, and
faulthandler wrote down where every thread was, while those threads went on running. In the middle
of a line about one of them it read memory that was gone by then: "access violation", and Morph had
ended. The thread in which something happens stands still; only that one may be looked at.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
import faulthandler, pathlib, sys, threading
from morph.common import crash_log

def busy_beside_it():
    ready.set()
    threading.Event().wait()

ready = threading.Event()
crash_log.enable(pathlib.Path(sys.argv[1]))
threading.Thread(target=busy_beside_it, daemon=True).start()
ready.wait()
faulthandler._sigsegv()
"""


def test_only_the_thread_in_which_it_happened_is_written_down(tmp_path):
    file = tmp_path / "absturz.txt"
    ended = subprocess.run(
        [sys.executable, "-c", SCRIPT, str(file)], cwd=ROOT, capture_output=True, timeout=60
    )
    text = file.read_text(encoding="utf-8")
    assert ended.returncode != 0
    assert "Segmentation fault" in text and 'File "<string>", line 13 in <module>' in text
    assert "busy_beside_it" not in text and "Thread 0x" not in text
