"""Tafel dorthin, wo der Nutzer sie will: "Tafel unten rechts", auch mitten in der Erklärung."""
import pytest

import attrappen as at
from morph.overlay.board_placement import BOARD_PLACES, MARGIN, TASKBAR, place_shapes
from morph.overlay.board import BOARD_FORMS, prepare_shape
from morph.language.understanding import only_with_key, understand
from morph.overlay.board_changes import frame_of
from test_kern import bau

MATRIX = {"form": "matrix", "zeilen": [["1", "2"], ["3", "4"]], "text": "A ="}
LISTE = {"form": "liste", "eintraege": ["eins", "zwei", "drei"]}


@pytest.mark.parametrize("satz, teile", [
    ("Tafel unten rechts", ("ort", "unten rechts")), ("Pack die Tafel unten rechts hin", ("ort", "unten rechts")), ("Tafel rechts unten", ("ort", "unten rechts")),
    ("Setz die Tafel in die Ecke unten rechts", ("ort", "unten rechts")), ("Schieb die Tafel nach links", ("ort", "links")), ("Tafel in die Mitte", ("ort", "mitte")),
    ("Put the board at the bottom right", ("ort", "unten rechts")), ("Mach die Tafel kleiner", ("um", -1)), ("Make the board bigger", ("um", 1)),
    ("Tafel wo Platz ist", ("ort", ""))])
def test_befehl(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("tafel", teile) and only_with_key(b) == ""


@pytest.mark.parametrize("satz", ["Schieb Chrome nach links", "Tafel unten rechts und erklär mir Matrizen", "Zeichnung von links nach rechts",
                                  "Zeichne eine Tafel mit links und rechts", "Tafel oben unten", "Tafel"])
def test_kein_befehl(satz):
    assert understand(satz).kind != "tafel"


@pytest.mark.parametrize("wo", list(BOARD_PLACES))
@pytest.mark.parametrize("breite, hoehe", [(1456, 819), (1280, 800), (1568, 656)])
def test_neue_tafel_steht_am_rand_der_ecke(wo, breite, hoehe):
    formen = place_shapes([{"form": "tafel", "text": "T"}, prepare_shape(MATRIX), prepare_shape(LISTE)], breite, hoehe, place=wo)
    r, (a, c) = frame_of(formen), BOARD_PLACES[wo]
    assert r[0] >= MARGIN - 1 and r[1] >= MARGIN - 1 and r[2] <= breite - MARGIN + 1 and r[3] <= hoehe - TASKBAR + 1
    assert a == 0.5 or abs(r[0] - MARGIN if a == 0 else breite - MARGIN - r[2]) <= 2
    assert c == 0.5 or abs(r[1] - MARGIN if c == 0 else hoehe - TASKBAR - r[3]) <= 2


def test_zweite_tafel_verdeckt_die_erste_nicht():
    erste = [dict(f, bleibt=True) for f in place_shapes([{"form": "tafel", "text": "T"}, prepare_shape(MATRIX)], 1456, 819, place="unten rechts")]
    zweite = place_shapes([{"form": "tafel", "text": "U"}, prepare_shape(LISTE)], 1456, 819, erste, place="unten rechts")
    a, b = frame_of(erste), frame_of(zweite)
    assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_was_auf_ein_fenster_zeigt_bleibt_dort():
    f = {"form": "kasten", "text": "Hier", "x": 100, "y": 100, "x2": 260, "y2": 150}
    r = frame_of(place_shapes([prepare_shape(f)], 1456, 819, place="unten rechts"))
    assert r[0] < 200 and r[1] < 200


def test_umziehen_nimmt_alles_mit_und_gilt_fuer_die_naechste():
    w = bau()
    w.run_round([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, MATRIX], bleiben=True)])
    alt = {f["form"]: f for _, _, f in w.drawings}
    w.stage.post.clear()
    assert w.move_board("unten rechts") is True
    neu = {f["form"]: f for _, _, f in w.drawings}
    breite, hoehe = w.view.image_width, w.view.image_height
    assert abs(neu["tafel"]["x2"] - (breite - MARGIN)) <= 2 and neu["tafel"]["y2"] <= hoehe - TASKBAR
    lage = lambda q: (q["matrix"]["x"] - q["tafel"]["x"]) / (q["tafel"]["x2"] - q["tafel"]["x"])  # noqa: E731
    assert abs(lage(alt) - lage(neu)) < 0.02  # die Matrix sitzt gleich auf der Tafel
    assert [p["art"] for p in w.stage.post] == ["verlege"] and w.stage.post[0]["eile"] is True  # nichts wird neu gezeichnet: Sie gleitet hin
    p = w.stage.post[0]
    assert p["nr"] == neu["tafel"]["nr"] and set(p["je"]) == {neu["matrix"]["nr"]} and p["k"][2:] == list(w.view.to_screen(neu["tafel"]["x2"], neu["tafel"]["y2"]))
    w.wipe_everything()
    w.run_round([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, LISTE])])
    assert abs(frame_of([z[2] for z in w.drawings])[2] - (breite - MARGIN)) <= 2


def test_ohne_tafel_gilt_es_fuer_die_naechste():
    w = bau()
    assert w.move_board("links") is False and w.stage.post == [] or w.stage.post[-1]["art"] != "zeichne"
    assert w.board_place == "links"
    w.move_board("")
    assert w.board_place == "" and w.board_step == 0


def test_kleiner_und_groesser_bleiben_lesbar_und_auf_dem_schirm():
    w = bau()
    w.run_round([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, MATRIX, LISTE], bleiben=True)])
    for um in [-1] * 6 + [1] * 8:
        w.move_board(by=um)
        r = frame_of([z[2] for z in w.drawings])
        assert r[0] >= 0 and r[1] >= 0 and r[2] <= w.view.image_width and r[3] <= w.view.image_height
        assert all(f["y2"] - f["y"] > 20 for _, _, f in w.drawings if f["form"] in BOARD_FORMS)


def test_umziehen_mitten_in_der_erklaerung(monkeypatch):
    """Der Befehl kommt beim zweiten Satz: Die Tafel zieht um, alle weiteren Schritte landen auf ihr."""
    w, n = bau(), []

    def sprich(self, satz, mindestens):
        n.append(satz)
        if len(n) == 2:
            self.move_board("unten links")
    monkeypatch.setattr(type(w), "_speak_and_wait", sprich)
    schritte = [{"satz": f"Satz {i}.", "formen": [dict(MATRIX, name=f"M{i}", text=f"M{i} =")]} for i in range(4)]
    e = w.run_round([at.ruf("erklaere", titel="T", schritte=schritte, frage="Klar?")])[0]
    assert "is_error" not in e
    lektion = [f for _, _, f in w.drawings if f.get("lektion")]
    tafel = next(f for f in lektion if f["form"] == "tafel")
    assert abs(tafel["x"] - MARGIN) <= 2
    for f in lektion:
        assert tafel["x"] - 2 <= f["x"] and f["x2"] <= tafel["x2"] + 2 and tafel["y"] - 2 <= f["y"] and f["y2"] <= tafel["y2"] + 2, f
    assert sum(f["form"] == "matrix" for f in lektion) == 4


def test_wunsch_im_auftrag():
    w = bau()
    w.run_round([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, MATRIX], wo="oben links")])
    r = frame_of([z[2] for z in w.drawings])
    assert r[0] <= MARGIN + 2 and r[1] <= MARGIN + 2 and w.board_place == ""  # gilt nur für diesen Auftrag
