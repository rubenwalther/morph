"""Wie gross er und seine Schrift sind ([buehne] figur, schrift): mit der Stimme, mit einem Klick und durch Claude."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.common import settings_catalog as e, configuration  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.language.understanding import understand  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401


@pytest.mark.parametrize("satz, teile", [
    ("Mach dich grösser", ("figur", "groesser")), ("Mach dich bitte etwas kleiner", ("figur", "kleiner")), ("Mach dich riesig", ("figur", "1.5")), ("Mach dich wieder normal gross", ("figur", "1.0")),
    ("Kannst du dich etwas größer machen?", ("figur", "groesser")), ("Du bist mir zu klein", ("figur", "groesser")), ("Du bist zu gross", ("figur", "kleiner")), ("Mach deine Figur klein", ("figur", "0.8")),
    ("Make yourself bigger", ("figur", "groesser")), ("Make yourself a bit smaller", ("figur", "kleiner")), ("You're too small", ("figur", "groesser")), ("Make yourself huge", ("figur", "1.5")),
    ("Grössere Schrift", ("schrift", "groesser")), ("Kleinere Schrift bitte", ("schrift", "kleiner")), ("Sehr grosse Schrift", ("schrift", "1.3")), ("Normale Schrift", ("schrift", "1.0")), ("Mach deine Schrift grösser", ("schrift", "groesser")),
    ("Bigger text", ("schrift", "groesser")), ("Larger font please", ("schrift", "groesser")), ("Smaller text", ("schrift", "kleiner")), ("Make your text bigger", ("schrift", "groesser")), ("Large text", ("schrift", "1.15"))])
def test_so_sagt_man_es(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("groesse", teile)


@pytest.mark.parametrize("satz", ["Mach die Schrift grösser", "Make the text bigger", "Mach das Bild grösser", "Mach das grösser", "Mach dich an die Arbeit", "Das Fenster ist zu klein", "Du bist zu laut", "Schreib in grosser Schrift Hallo", "Mach dich hell"])
def test_was_auch_etwas_anderes_heissen_kann_ist_kein_befehl(satz):
    assert understand(satz).kind != "groesse"


def test_eine_stufe_nach_der_anderen_und_am_ende_ist_schluss(bau):  # noqa: F811
    d = bau()
    for soll in (1.25, 1.5, 1.5):
        sagen(d, "Mach dich grösser")
        assert configuration.size_of(d.config, "figur") == soll == configuration.size_of(configuration.read(configuration.ROOT), "figur")
    assert "Weiter geht es nicht" in d.voice.said[-1]
    assert [p["figur"] for p in d.stage.post if p.get("art") == "bedienung"] == [1.25, 1.5]
    sagen(d, "Bigger text")
    assert [p["schrift"] for p in d.stage.post if p.get("art") == "bedienung"][-1] == 1.15
    assert configuration.size_of(configuration.read(configuration.ROOT), "schrift") == 1.15


def test_ein_klick_sagt_nichts(bau):  # noqa: F811
    d = bau()
    e.change(d, "buehne.schrift", 1.3)
    e.change(d, "buehne.aussehen", "hell")
    assert d.voice.said == [] and {"art": "bedienung", "figur": 1.0, "schrift": 1.3} in d.stage.post
    assert e.current_values(d.config.values)["buehne.schrift"] == 1.3 and not [p for p in d.stage.post if p.get("art") == "sage"]


@pytest.mark.parametrize("wert, gilt", [(1.1, 1.0), ("1,25", 1.25), (9, 1.5), ("riesig", 1.0), (True, 1.0), (None, 1.0), (float("nan"), 1.0)])
def test_was_von_hand_dasteht_wird_eine_stufe(wert, gilt):
    assert configuration.size_of({"buehne": {"figur": wert}}, "figur") == gilt


def test_claude_kann_es():
    assert {"Mach dich grösser", "Mach dich kleiner", "Grössere Schrift", "Kleinere Schrift"} <= set(tool_list.FIXED_SETTINGS)
