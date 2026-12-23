import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import buehne, konfig, markierung  # noqa: E402
from dirigent.koordinaten import Abbild  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

SCHIRM = (0, 0, 3440, 1440)


def test_rechteck_mit_rand():
    kreis = [(1000, 500), (1100, 450), (1200, 500), (1100, 560), (1000, 500)]
    assert markierung.rechteck([kreis], SCHIRM) == (988, 438, 1212, 572)


def test_rechteck_mehrere_striche_und_klemmen():
    links = (-1680, 0, 1680, 1050)  # Monitor links vom Hauptschirm
    s1, s2 = [(-1675, 3), (-1600, 40)], [(-10, 1045), (-5, 1049)]
    assert markierung.rechteck([s1, s2], links) == (-1680, 0, -1, 1049)


def test_rechteck_mindestgroesse_und_leer():
    unterstrich = [(500, 700), (800, 701)]
    x0, y0, x1, y1 = markierung.rechteck([unterstrich], SCHIRM)
    assert (x0, x1) == (488, 812) and y1 - y0 == markierung.MINDEST
    assert markierung.rechteck([[(10, 10)]], SCHIRM) == (0, 0, 30, 30)
    assert markierung.rechteck([], SCHIRM) is None and markierung.rechteck([[]], SCHIRM) is None
    assert markierung.rechteck([[(5000, 5000)]], SCHIRM) is None  # ganz ausserhalb des Monitors


def test_im_bild_rechnet_um():
    a = Abbild.von(*SCHIRM)  # 3440x1440 wird kleiner
    b = markierung.im_bild((988, 438, 1212, 572), a)
    assert b[0] < 988 and b[2] < 1212 and all(0 <= v for v in b)
    assert abs(b[0] - round(988 * a.bild_breite / a.breite)) <= 1
    rand = markierung.im_bild((0, 0, 3439, 1439), a)
    assert rand[2] == a.bild_breite - 1 and rand[3] == a.bild_hoehe - 1


def test_hinweis_und_frage():
    assert "x 10 bis 30 und y 20 bis 40" in markierung.hinweis((10, 20, 30, 40), True)
    assert "zoom mit region [10, 20, 30, 40]" in markierung.hinweis((10, 20, 30, 40), False)
    assert markierung.frage("  ") == "Was ist das?" and markierung.frage("Erklär das") == "Erklär das"


def test_zusatz_mit_ausschnitt():
    k = konfig.lies()
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), k.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    text, jpeg = markierung.zusatz(w, (100, 100, 400, 300))
    assert jpeg == b"\xff\xd8zoom" and "zweites Bild" in text
    w.augen.ausschnitt = lambda *a: (_ for _ in ()).throw(OSError("weg"))
    text, jpeg = markierung.zusatz(w, (100, 100, 400, 300))
    assert jpeg is None and "zoom mit region" in text


def test_zusatz_text_fuer_abo_und_lokal():
    t = markierung.zusatz_text((988, 438, 1212, 572), SCHIRM)
    assert "zoom mit region" in t


def test_sammler():
    uhr = [100.0]
    s = markierung.Sammler(uhr=lambda: uhr[0])
    assert not s.hat() and s.nimm() == []
    s.dazu([(1, 2), (3, 4)])
    uhr[0] += 5
    s.dazu([(5, 6)])
    assert s.hat()
    assert s.nimm() == [[(1, 2), (3, 4)], [(5, 6)]] and not s.hat()
    s.dazu([(1, 1)])
    uhr[0] += markierung.HALTBAR_S + 1
    assert not s.hat() and s.nimm() == []
    s.dazu([(7, 7)])
    s.neu()
    assert s.nimm() == []


@pytest.mark.parametrize("zeile,soll", [
    ('{"art": "umkreis", "punkte": [[1, 2], [3.6, 4]]}', [(1, 2), (3, 4)]),
    ('{"art": "umkreis", "punkte": []}', None), ('{"art": "anderes", "punkte": [[1, 2]]}', None),
    ('{"art": "umkreis", "punkte": [[1, "x"]]}', None), ('{"art": "umkreis", "punkte": [[1, 2, 3]]}', None),
    ('{"art": "umkreis", "punkte": [[true, 2]]}', None), ('{"art": "umkreis", "punkte": [[1e9, 2]]}', None),
    ('{"art": "umkreis", "punkte": [[NaN, 2]]}', None), ("kaputt", None), ("[1, 2]", None), ("", None),
    (json.dumps({"art": "umkreis", "punkte": [[1, 1]] * (buehne.MAX_PUNKTE + 1)}), None)])
def test_lies_umkreis_zeile(zeile, soll):
    assert buehne.lies_umkreis_zeile(zeile) == soll


def test_zu_schirm():
    assert buehne.zu_schirm([[0, 0], [100, 40]], -1680, 0, 1.25) == [[-1680, 0], [-1555, 50]]
    assert buehne.zu_schirm([[10, 10]], 0, 0, "kaputt") == [[10, 10]]
    assert buehne.zu_schirm([[10, 10]], 0, 0, 0) == [[10, 10]]


def test_buehne_leser_gibt_striche_weiter():
    b = buehne.Buehne(an=False)
    b._schluss = True  # hier ist nur die Ausgabe zu Ende
    gesehen, fehler = [], []
    b.bei_umkreis = gesehen.append
    b.protokoll = N(schreibe=lambda *a, **k: fehler.append(k))
    b.prozess = N(stdout=io.StringIO('kaputt\n{"art": "umkreis", "punkte": [[5, 6]]}\n{"art": "maus"}\n'
                                     '{"art": "umkreis", "punkte": [[7, 8], [9, 10]]}\n'))
    b._leser(b.prozess)
    assert gesehen == [[(5, 6)], [(7, 8), (9, 10)]] and fehler == []
    def kaputt(p):
        raise RuntimeError("Rückruf kaputt")
    b.bei_umkreis = kaputt
    b.prozess = N(stdout=io.StringIO('{"art": "umkreis", "punkte": [[1, 1]]}\n{"art": "umkreis", "punkte": [[2, 2]]}\n'))
    b._leser(b.prozess)
    assert len(fehler) == 2  # beide Zeilen versucht, Fehler gemeldet, Lesen lief weiter


def test_zusatz_text_mit_der_bildgroesse_der_fotos():
    """Abo und lokal: dieselben Bildkoordinaten wie im Foto mit bild_tokens 1600 (sonst 13 % daneben auf 3440 px)."""
    from dirigent.koordinaten import Abbild
    schirm = (0, 0, 3440, 1440)
    t = markierung.zusatz_text((1720, 720, 1800, 800), schirm, 1600)
    a = Abbild.von(*schirm, max_tokens=1600)
    x0, y0 = a.zum_bild(1720, 720)
    assert f"von x {x0} bis" in t and f"y {y0} bis" in t
    for name in ("abo.py", "lokal.py"):
        quelle = (Path(__file__).resolve().parent.parent / "dirigent" / name).read_text(encoding="utf-8")
        assert 'getattr(self.werkzeuge.augen, "bild_tokens", None)' in quelle
