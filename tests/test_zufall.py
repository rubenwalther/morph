"""Ein kurzer Lauf des Zufallstests (zufall.py) mit festem Startwert. Für die Suche: `python3 tests/zufall.py --start N --schritte 400`, mit vielen Startwerten."""
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize("start, weg", [(11, "abo"), (12, "api")])
def test_nichts_haengt_und_nach_stopp_geschieht_nichts_mehr(start, weg):
    """Ein eigener Prozess: Er stellt Uhr und Sperren um. Grosszügig mit der Zeit, denn die Suite läuft neben anderem; streng ist die Suche von Hand."""
    aus = subprocess.run([sys.executable, str(Path(__file__).with_name("zufall.py")), "--start", str(start), "--schritte", "40", "--weg", weg, "--faktor", "12", "--gnade", "0.5"],
                         capture_output=True, text=True, timeout=120)
    assert aus.returncode == 0, (aus.stdout + aus.stderr)[-6000:]
    assert "40 Schritte" in aus.stdout or "43 Schritte" in aus.stdout


def test_several_runs_take_one_start_value_after_the_other():
    done = subprocess.run([sys.executable, str(Path(__file__).with_name("zufall.py")), "--start", "11", "--runs", "2", "--steps", "3", "--faktor", "12", "--gnade", "0.5"],
                          capture_output=True, text=True, timeout=120)
    assert "Startwert 11:" in done.stdout and "Startwert 12:" in done.stdout and "2 runs, " in done.stdout, done.stdout[-2000:] + done.stderr[-2000:]
