"""Kurven aus einem Ausdruck: rechnet richtig und lässt nichts durch, was kein Rechnen ist. Dazu: eine Zeichnung mit fertig spart eine Runde."""
import math

import pytest

import attrappen as at
from morph.graphics.curves import ExpressionError, curve, visible_range
from morph.overlay.board import prepare_shape
from test_kern import bau, hirn


@pytest.mark.parametrize("text,x,soll", [
    ("x^2 - 2", 3, 7), ("2x + 1", 3, 7), ("3sin(x)", 3, 3 * math.sin(3)), ("2(x+1)", 3, 8), ("-x²", 3, -9), ("(x+1)(x-1)", 3, 8), ("exp(-x^2)", 3, math.exp(-9)),
    ("e^x", 3, math.exp(3)), ("ln(x)", 3, math.log(3)), ("pi*x", 3, 3 * math.pi), ("1/(1+exp(-x))", 3, 1 / (1 + math.exp(-3))), ("x(x-1)", 3, 6), ("1e-3*x", 3, 0.003), ("2.5e2x", 3, 750), ("2e", 3, 2 * math.e)])
def test_rechnet_richtig(text, x, soll):
    assert curve(text, x, x + 1e-6, 2)[0][0][1] == pytest.approx(soll, abs=1e-5)


@pytest.mark.parametrize("text", ["", "__import__('os')", "x.real", "[x]", "lambda: 1", "x if x else 1", "open('a')", "y", "x and 1", "'a'", "exp(x, 2)", "x" * 81,
                                  "x;1", "True", "f(x)", "sqrt(-1-x^2)", "10^20", "10^16+x", "(" * 60 + "x"])
def test_alles_andere_ist_ein_fehler(text):
    with pytest.raises(ExpressionError):
        curve(text, -5, 5)


def test_riesige_potenzen_und_pole_halten_nichts_auf():
    with pytest.raises(ExpressionError):
        curve("9^9^9^9", -1, 1)


def test_an_polen_beginnt_ein_neues_stueck():
    links, rechts = curve("1/x", -5, 5)  # nie eine Linie durch den Pol
    assert all(x < 0 and y < 0 for x, y in links) and all(x > 0 and y > 0 for x, y in rechts) and max(y for _, y in rechts) < 10
    assert len(curve("tan(x)", -5, 5)) >= 3 and len(curve("sqrt(x)", -5, 5)) == 1 and curve("sqrt(x)", -5, 5)[0][0] == [0, 0]


@pytest.mark.parametrize("text,pole", [("tan(x)", (-1.5 * math.pi, -math.pi / 2, math.pi / 2, 1.5 * math.pi)), ("1/sin(x)", (-math.pi, 0, math.pi)), ("1/cos(x)", (-math.pi / 2, math.pi / 2)), ("1/(x-2)^2", (2,)), ("log(abs(x-1))", (1,))])
def test_ein_pol_trennt_wo_auch_immer_die_punkte_liegen(text, pole):
    """Über eine ganze Periode lag ein Punkt zufällig sehr nah am Pol: Er galt als Spitze, der Graph ging bis 1255, und die Kurve war ein flacher Strich. Neben einer höheren Kurve verband eine Linie die Äste."""
    for von, bis in ((0, 6.28), (0, 6.283185), (-3.14, 3.14), (-6.28, 6.28), (-5, 5), (0, 3)):
        innen, eigen = [p for p in pole if von < p < bis], visible_range(text, von, bis)
        assert max(map(abs, eigen)) < 100, (von, bis, eigen)
        for feld in (None, (-25, 25), (-100, 100)):
            stuecke = curve(text, von, bis, field=feld)
            assert not [p for p in innen for s in stuecke if s[0][0] < p - 1e-5 and s[-1][0] > p + 1e-5], (von, bis, feld)
            if feld and "log" not in text:  # jeder Ast geht bis an den Rand, statt mittendrin zu enden
                rand = [min(eigen[0], feld[0]), max(eigen[1], feld[1])]
                assert all(min(abs(y - r) for s in stuecke for x, y in s if abs(x - p) < 0.3 for r in rand) < 1e-5 for p in innen), (von, bis, feld)


def test_was_oben_hinausgeht_endet_dort_statt_flach_weiterzulaufen():
    (e,) = curve("exp(4x)", -5, 5)
    assert e[-1][1] > e[-2][1] > e[-3][1] and e[-1][0] < 5


def test_eine_kurve_die_endet_ist_ganz_da():
    """Vorher fehlte einer steilen Kurve der Anfang: Neben zwei anderen, die bei 100 beginnen, fing sie bei 55 an, und einer schmalen Spitze fehlte die Spitze."""
    assert curve("100*exp(-x/2)", 0, 30)[0][0] == [0, 100] and len(curve("1000*exp(-20*(x-3)^2)", 0, 10)) == 1
    g = prepare_shape({"form": "graph", "kurven": [{"ausdruck": "100*exp(-x/12)", "von": 0, "bis": 30}, {"ausdruck": "100*exp(-2x)", "von": 0, "bis": 30}]})
    assert [k["stuecke"][0][0] for k in g["kurven"]] == [[0, 100], [0, 100]]


def test_gerade_und_konstante():
    assert len(curve("3", -5, 5)) == 1 and len(curve("2x", -5, 5)[0]) == 81


def test_falsche_grenzen():
    for von, bis in ((1, 1), (2, 1), (float("nan"), 1), (0, float("inf"))):
        with pytest.raises(ExpressionError):
            curve("x", von, bis)


FORMEN = [{"form": "graph", "kurven": [{"ausdruck": "x^2 - 2", "von": -1, "bis": 3}]}]


def test_satz_und_zeichnung_in_einer_runde(tmp_path):
    w, gemeldet = bau(), []
    h = hirn(tmp_path, at.Klient(at.antwort(at.text("So sieht die Parabel aus."), at.ruf("zeichne", formen=FORMEN, fertig=True))), w)
    h.report = gemeldet.append
    e = h.run_task("zeichne x quadrat minus 2")
    assert (e.kind, e.text, e.rounds) == ("fertig", "So sieht die Parabel aus.", 1) and gemeldet == []  # der Schlusssatz kommt genau einmal
    f = next(f for f in w.stage.post[-1]["formen"] if f["form"] == "graph")  # davor liegt ihr Grund
    assert len(f["kurven"][0]["stuecke"][0]) == 81 and f["kurven"][0]["stuecke"][0][0] == [-1, -1]


@pytest.mark.parametrize("aufrufe", [
    [at.ruf("zeichne", formen=FORMEN)],  # ohne fertig
    [at.ruf("zeichne", formen=[{"form": "graph"}], fertig=True)],  # Fehler: Claude muss es nochmals versuchen
    [at.ruf("zeichne", formen=FORMEN, fertig=True), at.ruf("oeffne", name="Spotify")]])  # danach will er prüfen, ob es offen ist
def test_sonst_geht_es_normal_weiter(tmp_path, aufrufe):
    h = hirn(tmp_path, at.Klient(at.antwort(at.text("Moment."), *aufrufe), at.antwort(at.text("Fertig."))), bau())
    e = h.run_task("zeichne")
    assert (e.text, e.rounds) == ("Fertig.", 2)
