"""Zeichnungen, die stehen bleiben: bleiben: true übersteht neue Aufträge bis "wisch weg"."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig, weiche  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import EIGENE_NAMEN, Werkzeuge  # noqa: E402

K = konfig.lies()
LISTE = [{"form": "text", "x": 100, "y": 100, "text": "Einkauf: Milch"}, {"form": "rahmen", "x": 90, "y": 90, "x2": 400, "y2": 300}]


def bau(**kw):
    w = Werkzeuge(at.Haende(), at.Augen(**kw), at.Buehne(), at.Mund(), at.Freigabe(), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def zeichne(w, **mehr):
    return w.runde([at.ruf("zeichne", formen=LISTE, **mehr)])[0]


def test_bleiben_heisst_einen_tag_und_markiert():
    w = bau()
    e = zeichne(w, bleiben=True)
    post = [p for p in w.buehne.post if p["art"] == "zeichne"][-1]
    assert not e.get("is_error") and "wisch weg" in e["content"]
    assert post["bleibt"] is True and post["dauer_ms"] == 86400 * 1000
    text = w.zeichnungen_text()
    assert "Einkauf: Milch" in text and "bleibt stehen bis 'wisch weg'" in text and "noch 24 h" in text


def test_dauer_hoechstens_ein_tag_und_mindestens_fuenf_sekunden():
    w = bau()
    zeichne(w, dauer_s=10 ** 6)
    assert w.buehne.post[-1]["dauer_ms"] == 86400 * 1000 and w.buehne.post[-1]["bleibt"] is False
    zeichne(w, dauer_s=1)
    assert w.buehne.post[-1]["dauer_ms"] == 5000


def test_neuer_auftrag_wischt_nur_fluechtige():
    w = bau()
    zeichne(w, bleiben=True)
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 50, "y2": 50, "text": "Hier"}])])
    w.wische_fluechtige()
    assert w.buehne.post[-1] == {"art": "wischen", "nur": "dirigent"}
    text = w.zeichnungen_text()
    assert "Einkauf: Milch" in text and "Hier" not in text


def test_vorher_wischen_laesst_die_liste_stehen():
    w = bau()
    zeichne(w, bleiben=True)
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 50, "y2": 50}], vorher_wischen=True)])
    assert "Einkauf: Milch" in w.zeichnungen_text()


def test_wisch_weg_nimmt_alles_und_er_vergisst_es():
    w = bau()
    zeichne(w, bleiben=True)
    w.wische_alles()
    assert w.buehne.post[-1] == {"art": "wischen"} and w.zeichnungen_text() == ""


def test_werkzeug_wische():
    w = bau()
    zeichne(w, bleiben=True)
    e = w.runde([at.ruf("wische")])[0]
    assert "bleiben" in e["content"] and "Einkauf" in w.zeichnungen_text() and w.buehne.post[-1]["nur"] == "dirigent"
    e = w.runde([at.ruf("wische", alles=True)])[0]
    assert not e.get("is_error") and w.zeichnungen_text() == "" and w.buehne.post[-1] == {"art": "wischen"}
    assert "wische" in EIGENE_NAMEN and "bleiben" in EIGENE_NAMEN["zeichne"]["properties"]


def test_viele_fluechtige_verdraengen_die_liste_nicht():
    w = bau()
    zeichne(w, bleiben=True)
    for i in range(20):
        w.runde([at.ruf("zeichne", formen=[{"form": "linie", "x": i, "y": 1, "x2": i + 5, "y2": 5}])])
    assert "Einkauf: Milch" in w.zeichnungen_text()


def test_nach_einem_tag_ist_auch_die_liste_weg():
    w = bau()
    zeichne(w, bleiben=True)
    w.zeichnungen = [(time.monotonic() - 86401, z[1], z[2]) for z in w.zeichnungen]
    assert w.zeichnungen_text() == ""


def test_anderer_bildschirm_wird_genannt():
    w = bau(schirme=((0, 0, 2560, 1440), (2560, 0, 1920, 1080)))
    zeichne(w, bleiben=True)
    w.neues_bild(1)
    assert "anderen Bildschirm" in w.zeichnungen_text()


def test_fester_befehl_wisch_weg_im_hauptprogramm():
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.werkzeuge = bau()
    d.buehne, d.figur = d.werkzeuge.buehne, type("Figur", (), {"pruefe": lambda self: None})()
    zeichne(d.werkzeuge, bleiben=True)
    assert d.fest(weiche.verstehe("Wisch weg", lambda n: False)) is True
    post = d.werkzeuge.buehne.post
    assert d.werkzeuge.zeichnungen == [] and post[-2] == {"art": "wischen"} and post[-1] == {"art": "sage", "text": "Weggewischt"}


def test_auftrag_wischt_ueber_die_werkzeuge():
    """Der Auftrag im Hauptprogramm nimmt nur die flüchtigen weg (früher: alles und die Liste vergessen)."""
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "self.werkzeuge.wische_fluechtige()" in quelle and "self.werkzeuge.zeichnungen = []" not in quelle
