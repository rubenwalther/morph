"""Platzsuche für Zeichnungen: lesbar, nichts übereinander, nie über den Rand, und ohne Angabe dort, wo es ruhig ist."""
import io
import itertools
import random

import pytest

from morph.overlay.board_arrangement import calm
from morph.overlay.board_placement import BOARD_FORMS, MARGIN, TASKBAR, place_shapes, label_box, wanted_size
from morph.overlay.board import prepare_shape

B, H = 1708, 715
M = {"form": "matrix", "zeilen": [["1", "2"], ["3", "4"]]}
P = {"form": "matrixprodukt", "a": [[1, 2], [3, 4]], "b": [[5, 6], [7, 8]], "c": [[19, 22], [43, 50]]}
K = {"form": "kasten", "text": "Pförtner prüft"}
G = {"form": "graph", "kurven": [{"punkte": [[0, 0], [1, 1]]}]}
F = {"form": "formel", "text": "="}


def feld(f):
    return f["x"], f["y"], f["x2"], f["y2"]


def trifft(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def pruefe(formen, b=B, h=H):
    felder = [feld(f) for f in formen if f["form"] in BOARD_FORMS]
    for r in felder:
        assert 0 <= r[0] < r[2] <= b and 0 <= r[1] < r[3] <= h - 40, r
    for a, c in itertools.combinations(felder, 2):
        assert not trifft(a, c), (a, c)


def test_ohne_feld_nebeneinander_und_lesbar():
    e = place_shapes([M, F, M, F, M], B, H)
    pruefe(e)
    mitten = [((f["y"] + f["y2"]) // 2, (f["x"] + f["x2"]) // 2) for f in e]
    assert all(b[0] > a[0] + 20 or b[1] > a[1] for a, b in zip(mitten, mitten[1:]))  # der Reihe nach: rechts daneben oder darunter
    assert e[0]["y2"] - e[0]["y"] >= wanted_size(calm(prepare_shape(M)))[1] * 0.95


def test_zu_klein_und_uebereinander_wird_zurechtgerueckt():
    e = place_shapes([{**M, "x": 100, "y": 100, "x2": 110, "y2": 105}, {**M, "x": 105, "y": 100, "x2": 130, "y2": 110}, {**K, "x": 100, "y": 90, "x2": 120, "y2": 100}], B, H)
    pruefe(e)
    assert all(f["y2"] - f["y"] >= wanted_size(f)[1] * 0.55 for f in e)


def test_ein_gutes_feld_bleibt_wo_es_ist():
    f = {**M, "x": 600, "y": 200, "x2": 800, "y2": 320}
    assert feld(place_shapes([f], B, H)[0]) == (600, 200, 800, 320)


@pytest.mark.parametrize("x,y", [(-300, -200), (1700, 700), (1650, 10), (5, 690)])
def test_nie_ueber_den_rand_und_nicht_unter_die_taskleiste(x, y):
    f = place_shapes([{**G, "x": x, "y": y, "x2": x + 480, "y2": y + 330}], B, H)[0]
    pruefe([f])
    assert f["x"] >= MARGIN and f["y2"] <= H - TASKBAR


def test_zu_gross_wird_als_ganzes_kleiner():
    e = place_shapes([{**G, "x": 0, "y": 0, "x2": 1500, "y2": 900}, {**G, "x": 1520, "y": 0, "x2": 3000, "y2": 900}], B, H)
    pruefe(e)


def test_neue_notizen_weichen_den_alten_aus():
    alle = []
    for f in (P, G, M, K, M, K):
        alle += place_shapes([f], B, H, alle)
    pruefe(alle)


@pytest.mark.skip(reason="ordne() no longer takes a picture; decide when the tests are consolidated")
def test_sucht_die_ruhige_stelle_im_bild():
    Image = pytest.importorskip("PIL.Image")  # ohne Pillow (etwa CI nur mit pytest und numpy) übersprungen
    zufall, bild = random.Random(1), Image.new("L", (B, H), 240)
    for x in range(B // 2, B, 4):  # rechts steht viel, links ist es leer
        for y in range(0, H, 4):
            bild.paste(zufall.randrange(256), (x, y, x + 3, y + 3))
    puffer = io.BytesIO()
    bild.save(puffer, "JPEG")
    assert place_shapes([P], B, H)[0]["x"] > B / 3  # ohne Bild: rechts der Mitte
    assert place_shapes([P], B, H, (), puffer.getvalue())[0]["x2"] <= B / 2 + 24
    assert place_shapes([P], B, H, (), b"kein Bild") == place_shapes([P], B, H)


def test_tafel_umfasst_alles_und_wird_weitergeschrieben():
    e = place_shapes([{"form": "tafel", "text": "Gauss"}, M, F, M], B, H)
    pruefe(e)
    t = feld(e[0])
    assert all(t[0] < f["x"] and t[1] + 40 < f["y"] and f["x2"] < t[2] and f["y2"] < t[3] for f in e[1:])
    gross = {"form": "tafel", "x": 700, "y": 30, "x2": 1600, "y2": 640, "text": "Tafel"}
    erste = place_shapes([gross, M], B, H)
    zweite = place_shapes([M], B, H, erste)  # steht eine Tafel, geht es darauf weiter
    r, t = feld(zweite[0]), feld(erste[0])
    assert t[0] < r[0] and t[1] < r[1] and r[2] < t[2] and r[3] < t[3]
    pruefe([erste[1], zweite[0]])


def test_pfeile_bleiben_an_ihren_kaesten():
    e = place_shapes([{**K, "x": -200, "y": 100, "x2": -40, "y2": 170}, {"form": "pfeil", "x": -35, "y": 135, "x2": 55, "y2": 135}, {**K, "x": 60, "y": 100, "x2": 220, "y2": 170}], B, H)
    a, p, b = e
    assert a["x"] >= 0 and p["x"] == a["x2"] + 5 and p["x2"] == b["x"] - 5 and a["y"] < p["y"] < a["y2"]


def test_schilder_stapeln_sich_nicht():
    e = place_shapes([{"form": "text", "x": 1690, "y": 100, "text": "Einkauf: Milch"}, {"form": "text", "x": 1690, "y": 104, "text": "Einkauf: Brot"}], B, H)
    a, b = map(label_box, e)
    assert not trifft(a, b) and a[2] <= B and b[2] <= B


def test_zeigende_formen_ruehrt_er_nicht_an():
    f = [{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 50, "text": "Hier"}, {"form": "pfeil", "x": 1, "y": 1, "x2": 9, "y2": 9}]
    assert place_shapes(f, B, H, place_shapes([P], B, H)) == f


def test_zufaellige_wuensche_ergeben_immer_ein_sauberes_bild():
    zufall = random.Random(7)
    for _ in range(300):
        formen = []
        for f in zufall.choices([M, P, K, F, G], k=zufall.randint(1, 4)):
            x, y = zufall.randint(-200, B + 100), zufall.randint(-200, H + 100)
            formen.append(dict(f) if zufall.random() < 0.3 else {**f, "x": x, "y": y, "x2": x + zufall.randint(-50, 700), "y2": y + zufall.randint(-20, 500)})
        for r in map(feld, place_shapes(formen, B, H)):
            assert 0 <= r[0] < r[2] <= B and 0 <= r[1] < r[3] <= H - 40
