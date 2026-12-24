"""Kurven aus einem Ausdruck: rechnet richtig und lässt nichts durch, was kein Rechnen ist. Dazu: eine Zeichnung mit fertig spart eine Runde."""
import math

import pytest

import attrappen as at
from dirigent.rechnen import AusdruckFehler, kurve
from test_kern import bau, hirn


@pytest.mark.parametrize("text,x,soll", [
    ("x^2 - 2", 3, 7), ("2x + 1", 3, 7), ("3sin(x)", 3, 3 * math.sin(3)), ("2(x+1)", 3, 8), ("-x²", 3, -9), ("(x+1)(x-1)", 3, 8), ("exp(-x^2)", 3, math.exp(-9)),
    ("e^x", 3, math.exp(3)), ("ln(x)", 3, math.log(3)), ("pi*x", 3, 3 * math.pi), ("1/(1+exp(-x))", 3, 1 / (1 + math.exp(-3))), ("x(x-1)", 3, 6), ("1e-3*x", 3, 0.003), ("2.5e2x", 3, 750), ("2e", 3, 2 * math.e)])
def test_rechnet_richtig(text, x, soll):
    assert kurve(text, x, x + 1e-6, 2)[0][0][1] == pytest.approx(soll, abs=1e-5)


@pytest.mark.parametrize("text", ["", "__import__('os')", "x.real", "[x]", "lambda: 1", "x if x else 1", "open('a')", "y", "x and 1", "'a'", "exp(x, 2)", "x" * 81,
                                  "x;1", "True", "f(x)", "sqrt(-1-x^2)", "10^20", "10^16+x", "(" * 60 + "x"])
def test_alles_andere_ist_ein_fehler(text):
    with pytest.raises(AusdruckFehler):
        kurve(text, -5, 5)


def test_riesige_potenzen_und_pole_halten_nichts_auf():
    with pytest.raises(AusdruckFehler):
        kurve("9^9^9^9", -1, 1)


def test_an_polen_beginnt_ein_neues_stueck():
    links, rechts = kurve("1/x", -5, 5)  # nie eine Linie durch den Pol
    assert all(x < 0 and y < 0 for x, y in links) and all(x > 0 and y > 0 for x, y in rechts) and max(y for _, y in rechts) < 10
    assert len(kurve("tan(x)", -5, 5)) >= 3 and len(kurve("sqrt(x)", -5, 5)) == 1 and kurve("sqrt(x)", -5, 5)[0][0] == [0, 0]


def test_was_oben_hinausgeht_endet_dort_statt_flach_weiterzulaufen():
    (e,) = kurve("exp(x)", -5, 10)
    assert e[-1][1] > e[-2][1] > e[-3][1] and e[-1][0] < 10


def test_gerade_und_konstante():
    assert len(kurve("3", -5, 5)) == 1 and len(kurve("2x", -5, 5)[0]) == 81


def test_falsche_grenzen():
    for von, bis in ((1, 1), (2, 1), (float("nan"), 1), (0, float("inf"))):
        with pytest.raises(AusdruckFehler):
            kurve("x", von, bis)


FORMEN = [{"form": "graph", "kurven": [{"ausdruck": "x^2 - 2", "von": -1, "bis": 3}]}]


def test_satz_und_zeichnung_in_einer_runde(tmp_path):
    w, gemeldet = bau(), []
    h = hirn(tmp_path, at.Klient(at.antwort(at.text("So sieht die Parabel aus."), at.ruf("zeichne", formen=FORMEN, fertig=True))), w)
    h.melde = gemeldet.append
    e = h.auftrag("zeichne x quadrat minus 2")
    assert (e.art, e.text, e.runden) == ("fertig", "So sieht die Parabel aus.", 1) and gemeldet == []  # der Schlusssatz kommt genau einmal
    f = next(f for f in w.buehne.post[-1]["formen"] if f["form"] == "graph")  # davor liegt ihr Grund
    assert len(f["kurven"][0]["stuecke"][0]) == 81 and f["kurven"][0]["stuecke"][0][0] == [-1, -1]


@pytest.mark.parametrize("aufrufe", [
    [at.ruf("zeichne", formen=FORMEN)],  # ohne fertig
    [at.ruf("zeichne", formen=[{"form": "graph"}], fertig=True)],  # Fehler: Claude muss es nochmals versuchen
    [at.ruf("zeichne", formen=FORMEN, fertig=True), at.ruf("oeffne", name="Spotify")]])  # danach will er prüfen, ob es offen ist
def test_sonst_geht_es_normal_weiter(tmp_path, aufrufe):
    h = hirn(tmp_path, at.Klient(at.antwort(at.text("Moment."), *aufrufe), at.antwort(at.text("Fertig."))), bau())
    e = h.auftrag("zeichne")
    assert (e.text, e.runden) == ("Fertig.", 2)
