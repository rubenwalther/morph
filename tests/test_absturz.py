"""absturz.txt: 411 KB, 31 mal "Windows fatal exception", und kein einziger Absturz. Gefangene Ausnahmen von COM stören nicht mehr, ein echter Absturz steht weiter da."""
import re
import subprocess
import sys
from pathlib import Path

import pytest

from morph.common import crash_log

FADEN = "".join(f'  File "C:\\\\python\\\\Lib\\\\threading.py", line {n} in lauf\n' for n in range(8))
WARTEND = "".join(f"Thread 0x{n:08x} (most recent call first):\n{FADEN}\n" for n in range(40))
HIER = 'Current thread 0x000073dc (most recent call first):\n  File "C:\\\\dirigent\\\\stage.py", line 878 in haupt\n'


def com(code="0x80010108", hier=""): return f"Windows fatal exception: code {code}\n\n{WARTEND}{hier}"
def echt(was="access violation"): return f"Windows fatal exception: {was}\n\n{WARTEND}{HIER}"
def start(tag): return f"--- Start {tag:02}.12.2026 09:55:00\n"


def test_seine_datei_schrumpft_beim_naechsten_start_auf_das_wesentliche():
    seine = start(20) + start(21) + "".join(com() for _ in range(15)) + start(22) + com("0x8001010d", HIER) + start(23) + start(23)
    assert len(seine) > 300_000
    neu = crash_log.clean(seine)
    assert len(neu) < 500 and neu.count("ohne Abschied") == 2 and "most recent call first" not in neu
    assert crash_log.clean(crash_log.clean(neu)) == neu  # the remark stands there once, not once more with every start


@pytest.mark.parametrize("was", ["access violation", "stack overflow", "int divide by zero", "code 0xc0000409", "code 0x80000003", "code 0xe0000008", "code 0xc0000374"])
def test_ein_echter_absturz_bleibt_ganz_und_beginnt_mit_dem_faden_in_dem_es_geschah(was):
    neu = crash_log.clean(start(22) + com() + echt(was) + start(23))
    assert neu.startswith(start(22) + f"Windows fatal exception: {was}\n\nCurrent thread 0x000073dc") and neu.count("Thread 0x") == 40 and "0x80010108" not in neu
    assert crash_log.clean(neu) == neu  # und so bleibt es bei jedem weiteren Start


def test_solange_er_lebt_war_es_keiner():
    assert crash_log.clean(start(23) + com() + com("0x8001010D"), is_running=True) == start(23)
    assert "access violation" in crash_log.clean(start(23) + echt() + com(), is_running=True)


def test_nach_einem_abschied_bleibt_auch_vom_letzten_nichts():
    assert crash_log.clean(start(22) + com() + "--- Ende\n" + start(23) + "--- Ende\n") == ""


def test_auch_viele_echte_werden_nicht_unbegrenzt_mehr_und_die_neusten_bleiben():
    neu = crash_log.clean("".join(start(n) + echt() for n in range(1, 32)))
    assert len(neu) <= crash_log.MAX_CHARS and start(31) in neu and start(1) not in neu
    assert 0 < len(crash_log.clean(start(1) + echt() * 50)) <= crash_log.MAX_CHARS


def test_waehrend_er_laeuft_verschwindet_es_und_danach_wird_weiter_geschrieben(tmp_path, monkeypatch):
    pfad = tmp_path / "absturz.txt"
    with open(pfad, "a", encoding="utf-8") as datei:
        datei.write(start(23) + com())
        datei.flush()
        monkeypatch.setattr(crash_log.time, "sleep", lambda s: (datei.write("x"), datei.flush()))  # faulthandler schreibt gerade
        assert not crash_log.clean_file(datei) and "0x80010108" in pfad.read_text(encoding="utf-8")
        monkeypatch.setattr(crash_log.time, "sleep", lambda s: None)
        assert crash_log.clean_file(datei) and pfad.read_text(encoding="utf-8") == start(23)
        assert not crash_log.clean_file(datei)
        datei.write(echt())  # wie faulthandler: in dieselbe offene Datei
        datei.flush()
    assert pfad.read_text(encoding="utf-8") == start(23) + echt()


SKRIPT = """
import faulthandler, pathlib, sys
from morph.__main__ import trace_crashes
trace_crashes(pathlib.Path(sys.argv[1]))
if sys.argv[2] == "reisst": faulthandler._sigsegv()
"""


def test_im_echten_prozess_steht_der_absturz_da_und_ein_gewoehnliches_ende_hinterlaesst_nichts(tmp_path):
    pfad = tmp_path / "absturz.txt"
    pfad.write_text(start(1) + com() * 30, encoding="utf-8")
    laufe = lambda wie: subprocess.run([sys.executable, "-c", SKRIPT, str(tmp_path), wie], cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=60).returncode  # noqa: E731
    assert laufe("reisst") != 0
    text = pfad.read_text(encoding="utf-8")
    assert "Segmentation fault" in text and re.search(r"\nStack .*\n(?:  .*\n)*?  File \"<string>\", line 5", text) and len(text) < 5000
    for _ in range(3):
        assert laufe("gut") == 0
    text = pfad.read_text(encoding="utf-8")
    assert text.count("Segmentation fault") == 1 and text.count("--- Start") == 3 and text.endswith("--- Ende\n")  # der erste, der Absturz und dieser


def test_kann_er_nicht_schreiben_laeuft_er_trotzdem(tmp_path):
    vorher = crash_log._file
    crash_log.enable(tmp_path / "gibt" / "es nicht" / "absturz.txt")
    assert crash_log._file is vorher
