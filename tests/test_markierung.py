import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.overlay import stage, circled_area  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

SCHIRM = (0, 0, 3440, 1440)


def test_rechteck_mit_rand():
    kreis = [(1000, 500), (1100, 450), (1200, 500), (1100, 560), (1000, 500)]
    assert circled_area.rectangle([kreis], SCHIRM) == (988, 438, 1212, 572)


def test_rechteck_mehrere_striche_und_klemmen():
    links = (-1680, 0, 1680, 1050)  # Monitor links vom Hauptschirm
    s1, s2 = [(-1675, 3), (-1600, 40)], [(-10, 1045), (-5, 1049)]
    assert circled_area.rectangle([s1, s2], links) == (-1680, 0, -1, 1049)


def test_rechteck_mindestgroesse_und_leer():
    unterstrich = [(500, 700), (800, 701)]
    x0, y0, x1, y1 = circled_area.rectangle([unterstrich], SCHIRM)
    assert (x0, x1) == (488, 812) and y1 - y0 == circled_area.SMALLEST
    assert circled_area.rectangle([[(10, 10)]], SCHIRM) == (0, 0, 30, 30)
    assert circled_area.rectangle([], SCHIRM) is None and circled_area.rectangle([[]], SCHIRM) is None
    assert circled_area.rectangle([[(5000, 5000)]], SCHIRM) is None  # ganz ausserhalb des Monitors


def test_im_bild_rechnet_um():
    a = ScreenView.of(*SCHIRM)  # 3440x1440 wird kleiner
    b = circled_area.in_image((988, 438, 1212, 572), a)
    assert b[0] < 988 and b[2] < 1212 and all(0 <= v for v in b)
    assert abs(b[0] - round(988 * a.image_width / a.width)) <= 1
    rand = circled_area.in_image((0, 0, 3439, 1439), a)
    assert rand[2] == a.image_width - 1 and rand[3] == a.image_height - 1


def test_hinweis_und_frage():
    assert "x 10 bis 30 und y 20 bis 40" in circled_area.hint((10, 20, 30, 40), True)
    assert "zoom mit region [10, 20, 30, 40]" in circled_area.hint((10, 20, 30, 40), False)
    assert circled_area.question("  ") == "Was ist das?" and circled_area.question("Erklär das") == "Erklär das"


def test_zusatz_mit_ausschnitt():
    k = configuration.read()
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), k.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    text, jpeg = circled_area.addition(w, (100, 100, 400, 300))
    assert jpeg == b"\xff\xd8zoom" and "zweites Bild" in text
    w.eyes.cutout = lambda *a: (_ for _ in ()).throw(OSError("weg"))
    text, jpeg = circled_area.addition(w, (100, 100, 400, 300))
    assert jpeg is None and "zoom mit region" in text


def test_zusatz_text_fuer_abo_und_lokal():
    t = circled_area.addition_text((988, 438, 1212, 572), SCHIRM)
    assert "zoom mit region" in t


def test_sammler():
    uhr = [100.0]
    s = circled_area.Collector(clock=lambda: uhr[0])
    assert not s.has_any() and s.take() == []
    s.add([(1, 2), (3, 4)])
    uhr[0] += 5
    s.add([(5, 6)])
    assert s.has_any()
    assert s.take() == [[(1, 2), (3, 4)], [(5, 6)]] and not s.has_any()
    s.add([(1, 1)])
    uhr[0] += circled_area.KEEPS_S + 1
    assert not s.has_any() and s.take() == []
    s.add([(7, 7)])
    s.renew()
    assert s.take() == []


@pytest.mark.parametrize("zeile,soll", [
    ('{"art": "umkreis", "punkte": [[1, 2], [3.6, 4]]}', [(1, 2), (3, 4)]),
    ('{"art": "umkreis", "punkte": []}', None), ('{"art": "anderes", "punkte": [[1, 2]]}', None),
    ('{"art": "umkreis", "punkte": [[1, "x"]]}', None), ('{"art": "umkreis", "punkte": [[1, 2, 3]]}', None),
    ('{"art": "umkreis", "punkte": [[true, 2]]}', None), ('{"art": "umkreis", "punkte": [[1e9, 2]]}', None),
    ('{"art": "umkreis", "punkte": [[NaN, 2]]}', None), ("kaputt", None), ("[1, 2]", None), ("", None),
    (json.dumps({"art": "umkreis", "punkte": [[1, 1]] * (stage.MAX_POINTS + 1)}), None)])
def test_lies_umkreis_zeile(zeile, soll):
    assert stage.read_circled_line(zeile) == soll


def test_zu_schirm():
    assert stage.to_screen([[0, 0], [100, 40]], -1680, 0, 1.25) == [[-1680, 0], [-1555, 50]]
    assert stage.to_screen([[10, 10]], 0, 0, "kaputt") == [[10, 10]]
    assert stage.to_screen([[10, 10]], 0, 0, 0) == [[10, 10]]


def test_buehne_leser_gibt_striche_weiter():
    b = stage.Stage(is_on=False)
    b._closing = True  # hier ist nur die Ausgabe zu Ende
    gesehen, fehler = [], []
    b.on_circled = gesehen.append
    b.log = N(write=lambda *a, **k: fehler.append(k))
    b.process = N(stdout=io.StringIO('kaputt\n{"art": "umkreis", "punkte": [[5, 6]]}\n{"art": "maus"}\n'
                                     '{"art": "umkreis", "punkte": [[7, 8], [9, 10]]}\n'))
    b._read_lines(b.process)
    assert gesehen == [[(5, 6)], [(7, 8), (9, 10)]] and fehler == []
    def kaputt(p):
        raise RuntimeError("Rückruf kaputt")
    b.on_circled = kaputt
    b.process = N(stdout=io.StringIO('{"art": "umkreis", "punkte": [[1, 1]]}\n{"art": "umkreis", "punkte": [[2, 2]]}\n'))
    b._read_lines(b.process)
    assert len(fehler) == 2  # beide Zeilen versucht, Fehler gemeldet, Lesen lief weiter


def test_zusatz_text_mit_der_bildgroesse_der_fotos():
    """Abo und lokal: dieselben Bildkoordinaten wie im Foto mit bild_tokens 1600 (sonst 13 % daneben auf 3440 px)."""
    from morph.desktop.coordinates import ScreenView
    schirm = (0, 0, 3440, 1440)
    t = circled_area.addition_text((1720, 720, 1800, 800), schirm, 1600)
    a = ScreenView.of(*schirm, max_tokens=1600)
    x0, y0 = a.to_image(1720, 720)
    assert f"von x {x0} bis" in t and f"y {y0} bis" in t
    for name in ("subscription_brain.py", "local_brain.py"):
        quelle = (Path(__file__).resolve().parent.parent / "morph" / "brain" / name).read_text(encoding="utf-8")
        assert 'getattr(self.tools.eyes, "image_tokens", None)' in quelle
