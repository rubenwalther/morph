"""Zeichnungen, die stehen bleiben: bleiben: true übersteht neue Aufträge bis "wisch weg"."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.tool_list import OWN_SCHEMAS  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import main_source  # noqa: E402

K = configuration.read()
LISTE = [{"form": "text", "x": 100, "y": 100, "text": "Einkauf: Milch"}, {"form": "rahmen", "x": 90, "y": 90, "x2": 400, "y2": 300}]


def bau(**kw):
    w = Toolbox(at.Haende(), at.Augen(**kw), at.Buehne(), at.Mund(), at.Freigabe(), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def zeichne(w, **mehr):
    return w.run_round([at.ruf("zeichne", formen=LISTE, **mehr)])[0]


def test_bleiben_heisst_einen_tag_und_markiert():
    w = bau()
    e = zeichne(w, bleiben=True)
    post = [p for p in w.stage.post if p["art"] == "zeichne"][-1]
    assert not e.get("is_error") and "wisch weg" in e["content"]
    assert post["bleibt"] is True and post["dauer_ms"] == 86400 * 1000
    text = w.drawings_text()
    assert "Einkauf: Milch" in text and "bleibt stehen bis 'wisch weg'" in text and "noch 24 h" in text


def test_dauer_hoechstens_ein_tag_und_mindestens_fuenf_sekunden():
    w = bau()
    zeichne(w, dauer_s=10 ** 6)
    assert w.stage.post[-1]["dauer_ms"] == 86400 * 1000 and w.stage.post[-1]["bleibt"] is False
    zeichne(w, dauer_s=1)
    assert w.stage.post[-1]["dauer_ms"] == 5000


def test_neuer_auftrag_wischt_nur_fluechtige():
    w = bau()
    zeichne(w, bleiben=True)
    w.run_round([at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 50, "y2": 50, "text": "Hier"}])])
    w.wipe_passing()
    assert w.stage.post[-1] == {"art": "wischen", "nur": "dirigent"}
    text = w.drawings_text()
    assert "Einkauf: Milch" in text and "Hier" not in text


def test_vorher_wischen_laesst_die_liste_stehen():
    w = bau()
    zeichne(w, bleiben=True)
    w.run_round([at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 50, "y2": 50}], vorher_wischen=True)])
    assert "Einkauf: Milch" in w.drawings_text()


def test_wisch_weg_nimmt_alles_und_er_vergisst_es():
    w = bau()
    zeichne(w, bleiben=True)
    w.wipe_everything()
    assert w.stage.post[-1] == {"art": "wischen"} and w.drawings_text() == ""


def test_werkzeug_wische():
    w = bau()
    zeichne(w, bleiben=True)
    e = w.run_round([at.ruf("wische")])[0]
    assert "bleiben" in e["content"] and "Einkauf" in w.drawings_text() and w.stage.post[-1]["nur"] == "dirigent"
    e = w.run_round([at.ruf("wische", alles=True)])[0]
    assert not e.get("is_error") and w.drawings_text() == "" and w.stage.post[-1] == {"art": "wischen"}
    assert "wische" in OWN_SCHEMAS and "bleiben" in OWN_SCHEMAS["zeichne"]["properties"]


def test_viele_fluechtige_verdraengen_die_liste_nicht():
    w = bau()
    zeichne(w, bleiben=True)
    for i in range(20):
        w.run_round([at.ruf("zeichne", formen=[{"form": "linie", "x": i, "y": 1, "x2": i + 5, "y2": 5}])])
    assert "Einkauf: Milch" in w.drawings_text()


def test_nach_einem_tag_ist_auch_die_liste_weg():
    w = bau()
    zeichne(w, bleiben=True)
    w.drawings = [(time.monotonic() - 86401, z[1], z[2]) for z in w.drawings]
    assert w.drawings_text() == ""


def test_anderer_bildschirm_wird_genannt():
    w = bau(schirme=((0, 0, 2560, 1440), (2560, 0, 1920, 1080)))
    zeichne(w, bleiben=True)
    w.new_image(1)
    assert "anderen Bildschirm" in w.drawings_text()


def test_fester_befehl_wisch_weg_im_hauptprogramm():
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.tools = bau()
    d.stage, d.figure = d.tools.stage, type("Figur", (), {"check": lambda self: None})()
    zeichne(d.tools, bleiben=True)
    assert d.run_fixed(understanding.understand("Wisch weg", lambda n: False)) is True
    post = d.tools.stage.post
    assert d.tools.drawings == [] and post[-2] == {"art": "wischen"} and post[-1] == {"art": "sage", "text": "Weggewischt"}


def test_auftrag_wischt_ueber_die_werkzeuge():
    """Der Auftrag im Hauptprogramm nimmt nur die flüchtigen weg (früher: alles und die Liste vergessen)."""
    quelle = main_source()
    assert "self.tools.wipe_passing()" in quelle and "self.tools.drawings = []" not in quelle
