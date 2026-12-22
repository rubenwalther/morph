"""Tafel dorthin, wo der Nutzer sie will: "Tafel unten rechts", auch mitten in der Erklärung."""
import pytest

import attrappen as at
from dirigent.platz import KOPF, ORTE, RAND, UNTEN, gebiet, ordne, umzug
from dirigent.tafel import INHALT, bereite
from dirigent.weiche import nur_mit_taste, verstehe
from dirigent.werkzeuge import rahmen
from test_kern import bau

MATRIX = {"form": "matrix", "zeilen": [["1", "2"], ["3", "4"]], "text": "A ="}
LISTE = {"form": "liste", "eintraege": ["eins", "zwei", "drei"]}


@pytest.mark.parametrize("satz, teile", [
    ("Tafel unten rechts", ("ort", "unten rechts")), ("Pack die Tafel unten rechts hin", ("ort", "unten rechts")), ("Tafel rechts unten", ("ort", "unten rechts")),
    ("Setz die Tafel in die Ecke unten rechts", ("ort", "unten rechts")), ("Schieb die Tafel nach links", ("ort", "links")), ("Tafel in die Mitte", ("ort", "mitte")),
    ("Put the board at the bottom right", ("ort", "unten rechts")), ("Mach die Tafel kleiner", ("mal", 0.8)), ("Make the board bigger", ("mal", 1.25)),
    ("Tafel wo Platz ist", ("ort", ""))])
def test_befehl(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("tafel", teile) and nur_mit_taste(b) == ""


@pytest.mark.parametrize("satz", ["Schieb Chrome nach links", "Tafel unten rechts und erklär mir Matrizen", "Zeichnung von links nach rechts",
                                  "Zeichne eine Tafel mit links und rechts", "Tafel oben unten", "Tafel"])
def test_kein_befehl(satz):
    assert verstehe(satz).art != "tafel"


@pytest.mark.parametrize("wo", list(ORTE))
@pytest.mark.parametrize("breite, hoehe", [(1456, 819), (1280, 800), (1568, 656)])
def test_neue_tafel_steht_am_rand_der_ecke(wo, breite, hoehe):
    formen = ordne([{"form": "tafel", "text": "T"}, bereite(MATRIX), bereite(LISTE)], breite, hoehe, wo=wo)
    r, (a, c) = rahmen(formen), ORTE[wo]
    assert r[0] >= RAND - 1 and r[1] >= RAND - 1 and r[2] <= breite - RAND + 1 and r[3] <= hoehe - UNTEN + 1
    assert a == 0.5 or abs(r[0] - RAND if a == 0 else breite - RAND - r[2]) <= 2
    assert c == 0.5 or abs(r[1] - RAND if c == 0 else hoehe - UNTEN - r[3]) <= 2


def test_zweite_tafel_verdeckt_die_erste_nicht():
    erste = [dict(f, bleibt=True) for f in ordne([{"form": "tafel", "text": "T"}, bereite(MATRIX)], 1456, 819, wo="unten rechts")]
    zweite = ordne([{"form": "tafel", "text": "U"}, bereite(LISTE)], 1456, 819, erste, wo="unten rechts")
    a, b = rahmen(erste), rahmen(zweite)
    assert a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def test_was_auf_ein_fenster_zeigt_bleibt_dort():
    f = {"form": "kasten", "text": "Hier", "x": 100, "y": 100, "x2": 260, "y2": 150}
    r = rahmen(ordne([bereite(f)], 1456, 819, wo="unten rechts"))
    assert r[0] < 200 and r[1] < 200


def test_umziehen_nimmt_alles_mit_und_gilt_fuer_die_naechste():
    w = bau()
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, MATRIX], bleiben=True)])
    alt = {f["form"]: f for _, _, f in w.zeichnungen}
    w.buehne.post.clear()
    assert w.tafel_umziehen("unten rechts") is True
    neu = {f["form"]: f for _, _, f in w.zeichnungen}
    breite, hoehe = w.abbild.bild_breite, w.abbild.bild_hoehe
    assert abs(neu["tafel"]["x2"] - (breite - RAND)) <= 2 and neu["tafel"]["y2"] <= hoehe - UNTEN
    lage = lambda q: (q["matrix"]["x"] - q["tafel"]["x"]) / (q["tafel"]["x2"] - q["tafel"]["x"])  # noqa: E731
    assert abs(lage(alt) - lage(neu)) < 0.02  # die Matrix sitzt gleich auf der Tafel
    assert [p["art"] for p in w.buehne.post] == ["wischen", "zeichne"] and w.buehne.post[1]["sofort"] is True and w.buehne.post[1]["bleibt"] is True
    assert all(k not in f for f in w.buehne.post[1]["formen"] for k in ("mass", "bleibt", "schirm"))
    w.wische_alles()
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, LISTE])])
    assert abs(rahmen([z[2] for z in w.zeichnungen])[2] - (breite - RAND)) <= 2


def test_ohne_tafel_gilt_es_fuer_die_naechste():
    w = bau()
    assert w.tafel_umziehen("links") is False and w.buehne.post == [] or w.buehne.post[-1]["art"] != "zeichne"
    assert w.tafel_wo == "links"
    w.tafel_umziehen("")
    assert w.tafel_wo == "" and w.tafel_mal == 1.0


def test_kleiner_und_groesser_bleiben_lesbar_und_auf_dem_schirm():
    w = bau()
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, MATRIX, LISTE], bleiben=True)])
    for mal in [0.8] * 9 + [1.25] * 14:
        w.tafel_umziehen(mal=mal)
        r = rahmen([z[2] for z in w.zeichnungen])
        assert r[0] >= 0 and r[1] >= 0 and r[2] <= w.abbild.bild_breite and r[3] <= w.abbild.bild_hoehe
        assert all(f["y2"] - f["y"] > 20 for _, _, f in w.zeichnungen if f["form"] in INHALT)


def test_umziehen_mitten_in_der_erklaerung(monkeypatch):
    """Der Befehl kommt beim zweiten Satz: Die Tafel zieht um, alle weiteren Schritte landen auf ihr."""
    w, n = bau(), []

    def sprich(self, satz, mindestens):
        n.append(satz)
        if len(n) == 2:
            self.tafel_umziehen("unten links")
    monkeypatch.setattr(type(w), "_sprich_und_warte", sprich)
    schritte = [{"satz": f"Satz {i}.", "formen": [dict(MATRIX, name=f"M{i}", text=f"M{i} =")]} for i in range(4)]
    e = w.runde([at.ruf("erklaere", titel="T", schritte=schritte, frage="Klar?")])[0]
    assert "is_error" not in e
    lektion = [f for _, _, f in w.zeichnungen if f.get("lektion")]
    tafel = next(f for f in lektion if f["form"] == "tafel")
    assert abs(tafel["x"] - RAND) <= 2
    for f in lektion:
        assert tafel["x"] - 2 <= f["x"] and f["x2"] <= tafel["x2"] + 2 and tafel["y"] - 2 <= f["y"] and f["y2"] <= tafel["y2"] + 2, f
    assert sum(f["form"] == "matrix" for f in lektion) == 4


def test_wunsch_im_auftrag():
    w = bau()
    w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, MATRIX], wo="oben links")])
    r = rahmen([z[2] for z in w.zeichnungen])
    assert r[0] <= RAND + 2 and r[1] <= RAND + 2 and w.tafel_wo == ""  # gilt nur für diesen Auftrag


def test_umzug_rechnet_richtig():
    s, dx, dy = umzug([100, 100, 500, 400], "unten rechts", 1456, 819)
    assert s == 1.0 and round(500 + dx) == 1456 - RAND and round(400 + dy) == 819 - UNTEN
    s, dx, dy = umzug([0, 0, 1400, 700], "oben links", 1456, 819)
    g = gebiet("oben links", [RAND, RAND, 1456 - RAND, 819 - UNTEN])
    assert s < 1 and s * 1400 + dx <= g[2] + 1 and s * 700 + dy <= g[3] + 1 and KOPF
