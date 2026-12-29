"""Flächen über einer Ebene (terrain.py): Aus einem Ausdruck oder ein paar Stützpunkten wird ein Netz, und was darauf liegt, nennt nur [x, y]."""
import json
import math
import re
import shutil
import time

import numpy as np
import pytest

import attrappen as at
from morph.overlay import board
from morph.tools import tool_list, validation
from morph.overlay.board_arrangement import Arrangement
from morph.graphics.terrain import RINGS, STEPS, SECTORS, Overlay, height_in_mesh
from morph.graphics.saved_models import SavedModels, describe_parts
from morph.graphics.curves import ExpressionError, height_over_plane
from morph.overlay.board import BoardError, prepare_shape
from test_mitzeichnen import MODEL_INTERVAL_S, Schreiber, bis, da, gesendet, text, tor
from test_modell import JS, rechne

mit_node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
MULDE = {"art": "flaeche", "ausdruck": "x^2 + y^2", "punkte": [[-2, -2], [2, 2]], "text": "Mulde"}
# Ein Hügel im Weg, dahinter das tiefste Tal: Der Weg läuft durch eine lange, flache Rinne darum herum
RINNE = {"art": "flaeche", "ausdruck": "0.22x^2 + 0.22y^2 + 1.3exp(-2.2(x^2 + (y - 0.3)^2)) - 1.5exp(-1.6((x - 1.4)^2 + (y + 0.9)^2))", "punkte": [[-2.4, -2.2], [2.4, 2.2]]}
BERG = {"art": "flaeche", "punkte": [[0, 0, 900], [2, 0, 1000], [4, 0, 1200], [0, 3, 1100], [2, 2, 1900], [4, 3, 1500], [3, 4, 2400], [5, 5, 1700], [0, 5, 1200]], "text": "Gelände"}


def modell(*teile, **mehr):
    return prepare_shape({"form": "modell", "text": "Modell", "teile": [dict(t) for t in teile], **mehr})


def punkt(x, y, name="Stelle", **mehr): return {"art": "punkt", "punkte": [[x, y]], "text": name, **mehr}
def weg(*p, **mehr): return {"art": "linie", "punkte": [list(q) for q in p], **mehr}


# -- 1. Der Ausdruck -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ausdruck, x, y, soll", [("x^2 - y^2", 3, 2, 5), ("2xy", 3, 2, 12), ("sin(r)/r", 0, 0, 1), ("x(100 - x)", 10, 7, 900), ("3", 1, 1, 3), ("x² + 2z", 1, 4, 9), ("exp(-(x^2+y^2))", 0, 0, 1), ("-1/r", 3, 4, -0.2)])
def test_die_hoehe_ueber_einer_stelle(ausdruck, x, y, soll):
    assert float(height_over_plane(ausdruck)(x, y)) == pytest.approx(soll, abs=1e-6)


@pytest.mark.parametrize("ausdruck", ["", "x + ", "__import__('os')", "x.real", "f(x)", "a + b", "x if y else 1", "[x][0]", "sin(x, y)", "x" * 401])
def test_alles_andere_ist_ein_fehler(ausdruck):
    with pytest.raises(ExpressionError):
        height_over_plane(ausdruck)


def test_viele_stellen_auf_einmal_und_wo_es_keinen_wert_gibt():
    h = height_over_plane("sqrt(x)")(np.array([-1.0, 4.0]), np.array([0.0, 0.0]))
    assert np.isnan(h[0]) and h[1] == 2
    assert np.abs(height_over_plane("9^9^x")(np.linspace(0, 99, 9), np.zeros(9))).max() <= 1e9  # läuft über, statt den Rechner zu beschäftigen


# -- 2. Das Netz ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("t", [MULDE, RINNE, BERG, {**MULDE, "ausdruck": "-1/r"}, {**MULDE, "ausdruck": "3"}, {**MULDE, "ausdruck": "sqrt(1.5 - x)"}, {**MULDE, "ausdruck": "1000000x*y"}, {**MULDE, "punkte": [[0, 0], [1e-5, 3e-5]]}, {"art": "flaeche", "ausdruck": "x*y"}])
def test_jede_flaeche_wird_ein_netz_in_einem_kasten(t):
    g = modell(t)
    f = g["teile"][0]
    (x0, y0, z0), (x1, y1, z1) = f["punkte"]
    assert len(f["hoehen"]) == 1 + RINGS * SECTORS and all(-1 <= h <= 10_000 for h in f["hoehen"]) and all(isinstance(h, int) for h in f["hoehen"])
    assert x1 > x0 and z1 > z0 and y1 >= y0 and f["dicke"] > 0 and all(math.isfinite(v) for p in f["punkte"] for v in p)
    assert json.loads(json.dumps(g)) and len(json.dumps(f)) < 25_000


def test_was_in_seinem_mass_passt_bleibt_wie_es_ist_und_was_flach_waere_bekommt_ein_auf_und_ab():
    kugel = modell({**MULDE, "ausdruck": "x^2/4 + y^2/4"})["teile"][0]["punkte"]
    assert [kugel[0][0], kugel[1][0]] == [-2, 2] and kugel[1][1] - kugel[0][1] == pytest.approx(1, abs=0.02)
    for ausdruck, ecken in (("x*(100-x)*0.4 + 30y - 0.6y^2", [[0, 0], [100, 50]]), ("0.001x", [[0, 0], [10, 10]]), ("sin(9x) + sin(9y)", [[-5, -5], [5, 5]])):
        (x0, y0, z0), (x1, y1, z1) = modell({**MULDE, "ausdruck": ausdruck, "punkte": ecken})["teile"][0]["punkte"]
        assert 0.03 < (y1 - y0) / max(x1 - x0, z1 - z0) < 0.65, ausdruck


def test_ein_stachel_ins_unendliche_drueckt_den_rest_nicht_flach():
    f = modell({**MULDE, "ausdruck": "-1/r"})["teile"][0]
    h = np.array(f["hoehen"][1:]).reshape(RINGS, SECTORS)
    assert h[-1].mean() - h[RINGS // 6].mean() > 1200  # nach aussen steigt sie noch sichtbar


@pytest.mark.parametrize("t, grund", [({"art": "flaeche"}, "ausdruck in x und y"), ({"art": "flaeche", "punkte": [[0, 0, 1], [1, 1, 2]]}, "ausdruck in x und y"), ({**MULDE, "ausdruck": "x + q"}, "nur x, y"), ({**MULDE, "ausdruck": "sqrt(-1 - r)"}, "kaum einen Wert")])
def test_was_keine_flaeche_wird_wird_erklaert(t, grund):
    with pytest.raises(BoardError, match=re.escape(grund)):
        modell(t)


def test_stuetzpunkte_die_flaeche_geht_durch_sie_hindurch():
    land = Overlay([BERG]).terrain
    assert land.height(0, [q[:2] for q in BERG["punkte"]]) == pytest.approx([q[2] for q in BERG["punkte"]], abs=1)


# -- 3. Was darauf liegt -------------------------------------------------------------------------------------------------------------
def liegt_auf(g, p) -> float:
    """Wie weit p über der Fläche ist, gemessen an ihrer Breite."""
    f = next(t for t in g["teile"] if t["art"] == "flaeche")
    return (p[1] - height_in_mesh(f, p[0], p[2])) / (f["punkte"][1][0] - f["punkte"][0][0])


@pytest.mark.parametrize("grund", [MULDE, RINNE, {**MULDE, "ausdruck": "50000x + 9y^2"}])
def test_punkte_und_wege_liegen_auf_der_flaeche(grund):
    g = modell(grund, punkt(1, 0.5), weg([-1, -1], [0, 1], [1, 1]), weg([1.2, 1.2]), {"art": "kugel", "punkte": [[0.5, -1]], "r": 0.2, "text": "Kugel"})
    _, p, w, ab, kugel = g["teile"]
    assert abs(liegt_auf(g, p["punkte"][0])) < 0.01
    assert max(abs(liegt_auf(g, q)) for t in (w, ab) for q in t["punkte"]) < 0.02
    assert len(w["punkte"]) == 17  # geschwungen, zwischen zwei Punkten je acht Stücke
    assert kugel["punkte"][0][1] - kugel["r"] == pytest.approx(p["punkte"][0][1] - p["punkte"][0][1] + kugel["punkte"][0][1] - kugel["r"])
    assert abs(liegt_auf(g, [kugel["punkte"][0][0], kugel["punkte"][0][1] - kugel["r"], kugel["punkte"][0][2]])) < 0.01  # sie liegt darauf und steckt nicht darin


def test_neben_dem_ausschnitt_rueckt_es_an_den_rand():
    g = modell(MULDE, punkt(90, 0))
    assert abs(liegt_auf(g, g["teile"][1]["punkte"][0])) < 0.01


def test_nennt_claude_die_hoehe_gleich_mit_liegt_es_auch_dort():
    mit, ohne = (modell(MULDE, punkt(*p), {"art": "linie", "punkte": w})["teile"][1:] for p, w in (((1, 0.5), [[1, 1], [0, 0.5]]), ((1, 0.5), [[1, 1, 2.0], [0, 0.5, 0.25]])))
    assert mit[1]["punkte"] == ohne[1]["punkte"]
    g = modell(MULDE, {"art": "pfeil", "punkte": [[0, 3, 0], [0, 1, 0]], "text": "Druck"})  # im Raum, von oben herab
    (x, oben, z), (_, spitze, _), (_, tief, _), (_, hoch, _) = *g["teile"][1]["punkte"], *g["teile"][0]["punkte"]
    assert (x, z) == (0, 0) and [(h - tief) / (hoch - tief) for h in (oben, spitze)] == pytest.approx([3 / 4, 1 / 4], abs=0.02)  # so hoch, wie seine Zahlen es an der Fläche sagen


def test_mit_an_sagt_es_auf_welcher_von_zwei_flaechen():
    oben = {**MULDE, "ausdruck": "x^2 + y^2 + 3", "text": "Decke"}
    unten, auf = (modell(MULDE, oben, punkt(0, 0, an=an))["teile"][2]["punkte"][0][1] for an in ("Mulde", "decke"))
    assert auf > unten


def test_ein_ding_mit_eigenen_koordinaten_steht_auf_der_flaeche():
    m = SavedModels()
    f, _ = m.resolve({"form": "modell", "text": "Haus am Hang", "teile": [{**MULDE, "ausdruck": "x/3"}, {"art": "quader", "punkte": [[0.5, 5, -0.2], [0.9, 5.4, 0.2]], "text": "Haus", "an": "Mulde"}]})
    g = prepare_shape(f)
    (x0, y0, z0), (x1, y1, z1) = g["teile"][1]["punkte"]
    assert y1 - y0 == pytest.approx(0.4) and -0.1 < liegt_auf(g, [(x0 + x1) / 2, y0, 0]) < 0.01


HUEGEL = {"art": "flaeche", "ausdruck": "10exp(-((x-50)^2+(y-50)^2)/800)", "punkte": [[0, 0], [100, 100]], "text": "Hügel"}  # von sich aus flach: Er wird gestreckt
def kiste(x, y, s=5.0, name="Haus", tief=0.0, vz=1, **mehr): return {"art": "quader", "punkte": [[x - s, tief, vz * (y - s)], [x + s, tief + s, vz * (y + s)]], "text": name, **mehr}
def gebaut(*teile): return prepare_shape(SavedModels().resolve({"form": "modell", "text": "Modell", "teile": [dict(t) for t in teile]})[1])
def kasten(t): return [[f(p[k] for p in t["punkte"]) for k in range(3)] for f in (min, max)]


@pytest.mark.parametrize("grund, x, y, s", [(HUEGEL, 25, 25, 5), ({**HUEGEL, "ausdruck": "0.05x + 2sin(y/15)"}, 67, 27, 7), ({**HUEGEL, "ausdruck": "0.4x"}, 30, 70, 6), ({**MULDE, "ausdruck": "x^2 + y^2"}, 0.5, -0.4, 0.3), ({**MULDE, "ausdruck": "3sin(3x) + 2cos(3y)"}, -1, 1, 0.2),
                                             ({**HUEGEL, "punkte": [[0, 0], [100, 400]], "ausdruck": "0.02y"}, 50, 100, 8), ({**HUEGEL, "punkte": [[4000, 0], [4100, 100]]}, 4030, 60, 5)])
@pytest.mark.parametrize("tief", [0.0, 40.0])
def test_ein_haus_steht_dort_wo_seine_zahlen_es_sagen_und_behaelt_seine_form(grund, x, y, s, tief):
    """Auch wo die Fläche in einen anderen Massstab kommt: neben der Stelle mit denselben Zahlen, auf dem Boden, und nicht als Turm."""
    g = gebaut(grund, kiste(x, y, s, tief=tief * s / 5, an=grund["text"]), punkt(x, y))
    (x0, y0, z0), (x1, y1, z1) = kasten(g["teile"][1])
    ort, breit = g["teile"][2]["punkte"][0], g["teile"][0]["punkte"][1][0] - g["teile"][0]["punkte"][0][0]
    assert math.hypot((x0 + x1) / 2 - ort[0], (z0 + z1) / 2 - ort[2]) < 1e-3 * breit
    boden = [height_in_mesh(g["teile"][0], a, b) for a in (x0, x1) for b in (z0, z1)]
    assert -0.03 * breit < y0 - min(boden) < 0.01 * breit and (y1 - y0) / (x1 - x0) == pytest.approx(0.5, abs=0.01)


@pytest.mark.parametrize("vz", [1, -1])
def test_auch_wer_die_tiefe_zum_betrachter_zaehlt_setzt_nichts_daneben(vz):
    a, b = (kasten(gebaut(HUEGEL, kiste(25, 70, vz=v, an="Hügel"))["teile"][1]) for v in (1, vz))
    assert sum(abs(p - q) for u, v in zip(a, b) for p, q in zip(u, v)) < 0.01


def test_dach_tuer_und_ballon_behalten_am_hang_ihre_lage_zum_haus():
    teile = [kiste(70, 40, an="Hügel"), {"art": "drehkoerper", "punkte": [[70, 5, 40], [70, 9, 40]], "profil": [[0, 6], [1, 0]], "text": "Dach", "an": "Haus", "seite": "oben"}, kiste(70, 45.5, 0.5, "Tür"), {"art": "kugel", "punkte": [[70, 40, 40]], "r": 2, "text": "Ballon"}, {"art": "rohr", "von": "Haus", "nach": "Ballon", "r": 0.2, "text": "Seil"}]
    m = SavedModels()
    voll, zeigt = m.resolve({"form": "modell", "text": "Hof", "teile": [HUEGEL, *teile]})
    m.remember(voll)
    hof, spaeter = prepare_shape(zeigt), prepare_shape(m.resolve({"form": "modell", "vorlage": "Hof", "teile": [punkt(50, 50, "Gipfel")]})[1])
    for g in (hof, spaeter):
        haus, dach, tuer, ballon, seil = g["teile"][1:6]
        (_, unten, _), (_, oben, _) = kasten(haus)
        assert dach["punkte"][0][1] == pytest.approx(oben, abs=0.02) and dach["punkte"][1][1] - oben == pytest.approx(4, abs=0.02) and kasten(tuer)[0][1] == pytest.approx(unten, abs=0.02)
        assert math.dist(seil["punkte"][-1], ballon["punkte"][0]) < 2.5 and min(abs(seil["punkte"][0][1] - oben), abs(seil["punkte"][0][1] - unten)) < 5
    assert kasten(spaeter["teile"][1]) == kasten(hof["teile"][1])


def test_der_spiegel_eines_sees_liegt_dort_wo_das_ufer_so_hoch_ist():
    """Auch wo das Gelände gestreckt wird und daneben ein Haus steht, das seine Form behält."""
    tal = {**HUEGEL, "ausdruck": "0.004(x-50)^2 + 0.002(y-50)^2", "text": "Tal"}
    see = {"art": "platte", "punkte": [[25, 2.5, 20], [75, 2.5, 20], [75, 2.5, 80], [25, 2.5, 80]], "dicke": 0.2, "text": "See"}
    for wasser in (see, {"art": "quader", "punkte": [[25, 0, 20], [75, 2.5, 80]], "text": "See"}):
        flaeche, haus, see3, ufer = gebaut(tal, kiste(88, 50, an="Tal"), wasser, punkt(75, 50))["teile"]  # 0.004 * 25^2 = 2.5
        assert flaeche["punkte"][1][1] - flaeche["punkte"][0][1] > 15 and max(p[1] for p in see3["punkte"]) == pytest.approx(ufer["punkte"][0][1], abs=0.05)
        assert (kasten(haus)[1][1] - kasten(haus)[0][1]) / (kasten(haus)[1][0] - kasten(haus)[0][0]) == pytest.approx(0.5, abs=0.01)


def test_eine_reihe_am_hang_steht_ueberall_auf_dem_boden():
    hang, masten = gebaut({**HUEGEL, "ausdruck": "0.08x"}, {"art": "zylinder", "punkte": [[20, 0, 50], [20, 12, 50]], "r": 0.8, "mal": 3, "schritt": [25, 2, 0], "text": "Masten", "an": "Hügel"})["teile"]
    unten = [[v + k * s for v, s in zip(masten["punkte"][0], masten["schritt"])] for k in range(3)]
    assert hang["punkte"][1][1] - hang["punkte"][0][1] > 15 and max(abs(p[1] - height_in_mesh(hang, p[0], p[2])) for p in unten) < 1
    assert masten["punkte"][1][1] - masten["punkte"][0][1] == pytest.approx(12, abs=0.01)


def test_zaehlt_die_hoehe_in_anderen_einheiten_gilt_fuer_alles_dieselbe_streckung():
    """Ein Berg in Metern über einer Karte in Kilometern: Ein Baum von 300 m ist ein Fünftel so hoch wie die 1500 m des Bergs, und das Bild bleibt das des Bergs."""
    g = gebaut({**BERG, "text": "Berg"}, {"art": "zylinder", "punkte": [[1, 1000, 1], [1, 1300, 1]], "r": 0.2, "r2": 0, "text": "Baum", "an": "Berg"}, punkt(1, 1), {"art": "linie", "punkte": [[0, 2400, 0], [4, 2700, 4]], "text": "Flug"})
    berg, baum, ort, flug = g["teile"]
    hub = berg["punkte"][1][1] - berg["punkte"][0][1]
    assert baum["punkte"][1][1] - baum["punkte"][0][1] == pytest.approx(300 / 1500 * hub, rel=0.2) and math.dist(baum["punkte"][0][::2], ort["punkte"][0][::2]) < 0.1 and baum["r"] == pytest.approx(0.2 / 5.6 * 100, rel=0.2)
    assert berg["punkte"][1][1] - 0.05 * hub < flug["punkte"][0][1] < berg["punkte"][1][1] + 0.05 * hub < flug["punkte"][1][1]  # beginnt auf der Höhe des Gipfels
    flach = gebaut({**MULDE, "ausdruck": "-0.1exp(-(x^2+y^2))"}, {"art": "pfeil", "punkte": [[0, 1, 0], [0, 0, 0]], "text": "Druck"})["teile"]
    breit = flach[0]["punkte"][1][0] - flach[0]["punkte"][0][0]
    assert 0.5 * breit < flach[1]["punkte"][0][1] - flach[1]["punkte"][1][1] < breit  # wo eine flache Delle gestreckt wird, wird der Pfeil darüber kein Turm


def test_was_am_hang_steht_laesst_sich_genauer_bauen_und_claude_liest_seine_eigenen_zahlen():
    m = SavedModels()
    voll, zeigt = m.resolve({"form": "modell", "text": "Hof", "teile": [HUEGEL, kiste(25, 25, an="Hügel"), punkt(50, 50, "Gipfel")]})
    m.remember(voll)
    haus = prepare_shape(zeigt)["teile"][1]
    satz = re.search(r"Haus: quader \[(.*?)\] \[(.*?)\]", describe_parts([haus]))
    assert [float(v) for v in satz[1].split()][::2] == [20, 20] and [float(v) for v in satz[2].split()][::2] == [30, 30]
    neu = [{"art": "quader", "punkte": [[-5, 0, -5], [5, 4, 5]], "text": "Wand"}, {"art": "quader", "punkte": [[-5, 4, -5], [5, 5, 5]], "text": "Dach", "an": "Wand", "seite": "oben"}]
    wand, dach = prepare_shape(m.resolve({"form": "modell", "vorlage": "Hof", "statt": ["Haus"], "teile": neu})[1])["teile"][1:3]
    assert [sum(v) / 2 for v in zip(*kasten(wand))][::2] == pytest.approx([sum(v) / 2 for v in zip(*kasten(haus))][::2], abs=0.1)
    assert kasten(wand)[0][1] == pytest.approx(kasten(haus)[0][1], abs=0.1) and kasten(dach)[0][1] == pytest.approx(kasten(wand)[1][1], abs=0.02)
    assert "[x, Höhe, y] in denselben Zahlen" in tool_list.BOARD_TEXT


# -- 4. Bergab -----------------------------------------------------------------------------------------------------------------------
def schritte(t, x, y):
    return Overlay([t, weg([x, y])]).terrain.downhill(0, [x, y])


@pytest.mark.parametrize("t, start, tal", [(MULDE, (1.5, -1.2), (0, 0)), (RINNE, (-1.7, 1.3), (1.32, -0.86)), ({**MULDE, "ausdruck": "x^4 - x^2 + y^2"}, (0, 1), None), ({**MULDE, "ausdruck": "(1 - x)^2 + 3(y - x^2)^2", "punkte": [[-2, -1], [2, 3]]}, (-1.2, 1), (1, 1))])
def test_von_einer_stelle_laeuft_es_von_selbst_ins_tal(t, start, tal):
    """Auch durch eine lange, flache Rinne hindurch, und unterwegs nie hinauf."""
    s, f = schritte(t, *start), height_over_plane(t["ausdruck"])
    h = [float(f(*p)) for p in s]
    assert 5 <= len(s) <= STEPS and all(b < a + 1e-9 for a, b in zip(h, h[1:]))
    netz = np.linspace(-2.2, 3, 60)
    assert h[-1] - (float(f(*tal)) if tal else -0.25) < 0.004 * np.ptp(f(*np.meshgrid(netz, netz)))  # unten, soweit man es sieht
    je = [math.dist(a, b) for a, b in zip(s, s[1:])]
    # Rounding decides how the last steps fall: tiny changes of the start give 1.34 to 2.04 here.
    assert min(je) > 0.06 * 2 and max(je) > 1.25 * min(je)  # wo es flach wird, sind die Schritte kürzer, aber nie so kurz, dass man statt Punkten einen Balken sähe


def test_ueber_den_rand_hinaus_endet_es_dort():
    s = schritte({**MULDE, "ausdruck": "x"}, 1.5, 0)
    assert -2 <= s[-1][0] < -1.8


@pytest.mark.parametrize("ausdruck, start, halb", [("-exp(-3(x^2+y^2))", (1.5, 1), 2), ("-exp(-4(x^2+y^2))", (1.2, 1.2), 2), ("-exp(-r^2/2)", (4, 3), 5), ("-50exp(-r^2/200)", (40, 30), 50)])
def test_auch_vom_flachen_rand_eines_topfs_laeuft_es_hinein(ausdruck, start, halb):
    s = schritte({**MULDE, "ausdruck": ausdruck, "punkte": [[-halb, -halb], [halb, halb]]}, *start)
    assert 5 <= len(s) <= STEPS and s[0] == pytest.approx(list(start)) and math.hypot(*s[-1]) < 0.03 * halb


@pytest.mark.parametrize("grund, start", [(MULDE, (0, 0)), ({**MULDE, "ausdruck": "3"}, (1, 1))])
def test_einen_weg_den_es_nicht_gibt_meldet_er_und_alles_andere_steht_da(grund, start):
    t = tor()
    t.features.models = SavedModels()
    e = t.run_round([at.ruf("zeichne", formen=[{"form": "tafel", "text": "Unten bleibt sie liegen"}, {"form": "modell", "text": "Kugel", "teile": [grund, weg(start, text="Lauf"), punkt(1, 1, "Rand")]}])])[0]
    assert not e.get("is_error") and "nirgends hinunter" in text(e) and "«Lauf»" in text(e)
    flaeche, statt, rand = next(f for f in da(t).values() if f["form"] == "modell")["teile"]
    assert (flaeche["art"], statt["art"], statt["text"], rand["text"]) == ("flaeche", "punkt", "", "Rand")  # an seiner Stelle steht nur ein Punkt: Die Nummern der Teile bleiben


def test_gibt_es_den_weg_nicht_verschwindet_beim_mitzeichnen_nichts():
    formen = [LERNEN[0], {"form": "modell", "text": "Kugel", "teile": [MULDE, weg([0, 0]), punkt(1, 1, "Rand")]}]
    s = Schreiber({"formen": formen, "dauer_s": 300, "fertig": True})
    s.schreibt("\"Mulde\"}")
    bis(lambda: "modell" in s.steht())
    e = s.schreibt().ruft()
    assert not e.get("is_error") and "nirgends hinunter" in text(e) and s.steht() == ["tafel", "modell"] and not gesendet(s.w, "wischen")


# -- 5. Von wo man schaut -------------------------------------------------------------------------------------------------------------
def zu_sehen(g, p) -> bool:
    d, n, f = *(math.radians(v) for v in g["blick"]), g["teile"][0]
    hin, breit = (-math.cos(n) * math.sin(d), math.sin(n), math.cos(n) * math.cos(d)), f["punkte"][1][0] - f["punkte"][0][0]
    strahl = [[p[k] + (0.02 * (k == 1) + 0.02 * i * hin[k]) * breit for k in range(3)] for i in range(1, 60)]
    return all((h := height_in_mesh(f, q[0], q[2])) is None or h < q[1] for q in strahl)


@pytest.mark.parametrize("ausdruck", ["3exp(-20(y + 0.5)^2)", "3exp(-20(x - 0.3)^2)", "r^2 - 3exp(-6((x - 1)^2 + y^2))", "-1/sqrt(0.2 + r^2)"])
def test_kein_berg_verdeckt_worum_es_geht(ausdruck):
    for ort in ((0, -1.2), (0, 1.0), (1.0, 0), (-1.2, 0.3)):
        g = modell({**MULDE, "ausdruck": ausdruck}, punkt(*ort))
        assert zu_sehen(g, g["teile"][1]["punkte"][0]), (ort, g["blick"])
    assert modell(MULDE, punkt(0, 1), blick=[10, 20])["blick"] == [10, 20]  # nennt Claude einen Blick, gilt der


@pytest.mark.parametrize("ab", [True, False])
def test_ein_weg_laeuft_von_links_nach_rechts_und_bergab_nach_unten(ab):
    g = modell({**MULDE, "ausdruck": "x/4"}, weg(*([1.5, 0], [-1.5, 0])[::1 if ab else -1]))
    d, n, (a, *_, b) = *(math.radians(v) for v in g["blick"]), g["teile"][1]["punkte"]
    x, y = (lambda p: p[0] * math.cos(d) + p[2] * math.sin(d)), (lambda p: p[0] * math.sin(n) * math.sin(d) + p[1] * math.cos(n) - p[2] * math.sin(n) * math.cos(d))
    assert x(b) > x(a) and (y(a) > y(b)) is ab


def test_das_rechnen_merkt_man_nicht():
    form = {"form": "modell", "text": "M", "teile": [RINNE, weg([-1.7, 1.3]), punkt(-1.7, 1.3), punkt(1.3, -0.85)]}
    prepare_shape(form)
    ab = time.perf_counter()
    for _ in range(5):
        prepare_shape(form)
    assert (time.perf_counter() - ab) / 5 < 0.1  # Mitzeichnen, Tafel und die gemerkten Modelle fragen nacheinander: Gerechnet ist es schon


# -- 6. Auf der Tafel ----------------------------------------------------------------------------------------------------------------
def test_claude_erfaehrt_was_da_ist_so_wie_er_es_schrieb():
    t = describe_parts(modell(MULDE, punkt(1, 0.5, "Ziel"))["teile"])
    assert "flaeche [-2 -2] [2 2], ausdruck x^2 + y^2" in t and "Ziel: punkt [1 0.5]" in t


def test_nochmals_mit_einem_punkt_mehr_bleibt_die_flaeche():
    m = SavedModels()
    m.remember({"form": "modell", "text": "Tal", "teile": [MULDE, punkt(1, 1, "Start")]})
    f, _ = m.resolve({"form": "modell", "vorlage": "Tal", "teile": [punkt(-1, 0.5, "Ziel")]})
    g = prepare_shape(f)
    assert [t["text"] for t in g["teile"]] == ["Mulde", "Start", "Ziel"] and abs(liegt_auf(g, g["teile"][2]["punkte"][0])) < 0.01


def test_ist_das_modell_das_einzige_bild_steht_nur_der_titel_der_tafel_da():
    g, satz, netz = modell(MULDE, punkt(1, 1)), prepare_shape({"form": "kasten", "text": "Unten bleibt sie liegen"}), prepare_shape({"form": "netz", "knoten": [{"id": k, "text": k} for k in "abcd"], "kanten": [{"von": "a", "nach": "b"}, {"von": "c", "nach": "d"}]})
    allein, frei, zwei = (Arrangement([*f], t) for f, t in (((satz, g), "Die Kugel rollt ins Tal"), ((satz, g), ""), ((satz, g, netz), "Zwei Bilder")))
    m = [next(f for f in e.shapes if f["form"] == "modell") for e in (allein, frei, zwei)]
    assert [bool(f["titel"]) for f in m] == [False, True, True] and m[0]["mass"][1] < m[2]["mass"][1] and m[0]["text"] == "Modell"
    wieder = Arrangement([satz, m[0], netz], "Zwei Bilder").shapes[1]  # kommt ein zweites Bild dazu, steht der Name wieder da
    assert (wieder["titel"], wieder["mass"]) == (m[2]["titel"], pytest.approx(m[2]["mass"]))


def test_neben_dem_satz_auch_auf_einer_kleinen_tafel():
    """So breit und hoch wie im Entwurf: links Titel, Satz und Zahl, rechts das Bild, und jede Schrift gross genug."""
    e = Arrangement([prepare_shape({"form": "kasten", "text": s}) for s in ("Jeder Punkt ist ein Versuch. Es spürt nur, wie steil es ist", "0.04 Fehler, zu Beginn 1.81")] + [modell(RINNE, weg([-1.7, 1.3]), punkt(-1.7, 1.3, "Start"), punkt(1.3, -0.85, "Tal"))], "Lernen heisst bergab gehen")
    nr, p = e.best_plan(560, 314)
    assert e.readable(nr, p, 560, 314) >= 1 and e.plans[nr][1] is True
    _, (satz, zahl, bild) = e.lay_out(560, 314, nr, p)
    assert max(satz["x2"], zahl["x2"]) < bild["x"] and bild["x2"] - bild["x"] > 0.42 * 560 and bild["y2"] - bild["y"] > 0.7 * 314


def test_die_achsen_sagen_was_sie_bedeuten():
    assert modell(MULDE, x_name="Preis", y_name="Werbung")["achsen"] == ["Preis", "Werbung"] and "achsen" not in modell(MULDE)


# -- 7. Claude nennt es in wenigen Worten, und es ist früh da ----------------------------------------------------------------------------
LERNEN = [{"form": "tafel", "text": "Lernen heisst bergab gehen"}, {"form": "kasten", "text": "Jeder Punkt ist ein Versuch"},
          {"form": "modell", "text": "Fehlerfläche", "x_name": "Gewicht 1", "teile": [RINNE, weg([-1.7, 1.3]), punkt(-1.7, 1.3, "Start"), punkt(1.3, -0.85, "Tal")]}]


def test_der_aufruf_ist_kurz_und_claude_weiss_davon():
    assert len(json.dumps(LERNEN, ensure_ascii=False)) < 800  # Linie um Linie waren es 5857 Zeichen
    zeichne = next(w for w in tool_list.OWN_TOOLS if w["name"] == "zeichne")
    teile = zeichne["input_schema"]["properties"]["formen"]["items"]["properties"]["teile"]["items"]["properties"]
    assert "flaeche" in teile["art"]["enum"] and "ausdruck" in teile and "flaeche: ausdruck in x und y" in tool_list.BOARD_TEXT
    validation.check_schema(LERNEN[2], tool_list._SHAPE, "formen")


def test_die_flaeche_steht_da_bevor_claude_fertig_ist_und_der_satz_schon_davor():
    s = Schreiber({"formen": LERNEN, "dauer_s": 300, "fertig": True})
    s.schreibt("Versuch\"}, {")
    bis(lambda: s.steht() == ["tafel", "kasten"])
    s.schreibt("[2.4, 2.2]]}")
    bis(lambda: s.steht() == ["tafel", "kasten", "modell"])
    zuerst = s.formen()[2]
    assert [t["art"] for t in zuerst["teile"]] == ["flaeche"] and zuerst["achsen"] == ["Gewicht 1", ""] and zuerst["titel"] == 0
    s.clock.t += MODEL_INTERVAL_S
    s.schreibt("\"Start\"}")
    bis(lambda: gesendet(s.w, "raum"))
    e = s.schreibt().ruft()
    assert not e.get("is_error") and s.steht() == ["tafel", "kasten", "modell"]  # nichts doppelt
    letztes, allein = gesendet(s.w, "raum")[-1]["aendern"], tor()
    allein.w = allein
    allein.run_round([at.ruf("zeichne", formen=LERNEN)])
    soll = next(f for f in da(allein).values() if f["form"] == "modell")
    assert letztes["teile"] == soll["teile"] and letztes["blick"] == soll["blick"] and "Fehlerfläche" in text(e)


def test_auch_ein_modell_aus_koerpern_waechst_unter_dem_satz():
    koerper = [{"art": "kugel", "punkte": [[k * 10, 0, 0]], "r": 4, "text": f"K{k}"} for k in range(6)]
    s = Schreiber({"formen": [*LERNEN[:2], {"form": "modell", "text": "Reihe", "teile": koerper}, {"form": "kasten", "text": "Und noch einer"}]})
    s.schreibt("\"K1\"}")
    bis(lambda: s.steht() == ["tafel", "kasten", "modell"])
    assert len(s.formen()[2]["teile"]) == 2
    e = s.schreibt().ruft()
    assert not e.get("is_error") and s.steht() == ["tafel", "kasten", "modell", "kasten"]
    assert len(next(f for f in da(s.w).values() if f["form"] == "modell")["teile"]) == 6


# -- 8. Auf der Bühne -------------------------------------------------------------------------------------------------------------------
@mit_node
def test_die_buehne_baut_dieselbe_flaeche_und_sie_ist_ringsum_zu():
    g = modell(RINNE, punkt(1.3, -0.85), weg([-1.7, 1.3]))
    stelle = g["teile"][1]["punkte"][0]
    tiefste, offen, gebaut, spur = rechne(f"""(o => {{ const f = o.parts[0], m = f.mesh, zahl = new Map(), an = (a, b) => {{ const k = [a, b].map(i => m.points[i].map(v => v.toFixed(5)).join()).sort().join('/'); zahl.set(k, (zahl.get(k) || 0) + 1); }};
        for (let i = 0; i < m.indices.length; i += 3) {{ an(m.indices[i], m.indices[i + 1]); an(m.indices[i + 1], m.indices[i + 2]); an(m.indices[i + 2], m.indices[i]); }}
        const nah = m.points.filter(p => Math.hypot(p[0] - {stelle[0]}, p[2] - {stelle[2]}) < .12).map(p => p[1]);
        return [Math.max(...nah), [...zahl.values()].filter(n => n % 2).length, m.points.every(p => p.every(Number.isFinite)) && m.normals.every(n => Math.abs(Vec.length(n) - 1) < 1e-6), o.parts[2].isTrail]; }})(new Model({json.dumps(g)}))""")
    assert tiefste == pytest.approx(stelle[1], abs=0.06) and offen == 0 and gebaut and spur is True


@mit_node
@pytest.mark.parametrize("dreid", ["", "schlicht"])
def test_jede_fassung_der_grafik_bekommt_was_sie_verlangt(dreid):
    """Auch die einfache, mit der die Bühne nach einem Absturz weiterzeichnet."""
    from test_modell_grafik import lauf
    g = modell(RINNE, weg([-1.7, 1.3]), punkt(1.3, -0.85), {"art": "pfeil", "punkte": [[0, 0], [1, 1]]})
    aus = lauf({**g, "lauf": None}, dreid)
    assert aus["fehler"] == [] and aus["rufe"].count("drawElements") >= 4


@mit_node
def test_ein_loch_hat_einen_rand_und_kein_dreieck_fuehrt_hinein():
    g = modell({**MULDE, "ausdruck": "sqrt(r - 1)"})
    assert -1 in g["teile"][0]["hoehen"]
    innen = rechne(f"Math.min(...new Model({json.dumps(g)}).parts[0].mesh.points.map(p => Math.hypot(p[0], p[2])))")
    assert innen > 0.9


@mit_node
def test_ein_modell_ist_grau_und_eine_farbe_sagt_worum_es_geht():
    k = lambda n, **m: {"art": "kugel", "punkte": [[n * 9, 0, 0]], "r": 4, "text": f"K{n}", **m}  # noqa: E731
    grau, gelb, blau = rechne(f"new Model({json.dumps(modell(k(0), k(1, farbe='gelb'), k(2, farbe='blau')))}).parts.map(t => t.color)")
    saettigung = lambda c: max(c) - min(c)  # noqa: E731
    assert saettigung(grau) < 0.05 < saettigung(blau) < saettigung(gelb)  # was sonst noch gefärbt ist, trägt seine Farbe nur als Ton
    assert "documentElement.dataset.tafel === 'klassisch'" in JS


@mit_node
def test_verlangt_der_nutzer_eine_farbe_bekommt_er_sie_ganz():
    """"Mach die Wand rot", und das Dach ist schon gelb: Rot ist dann rot und nicht rötlich grau, gleich ob der feste Befehl es tut oder Claude."""
    t = tor()
    t.features.models = SavedModels()
    haus = {"form": "modell", "text": "Haus", "teile": [{"art": "quader", "punkte": [[-30, 0, -20], [30, 28, 20]], "text": "Wand"}, {"art": "quader", "punkte": [[-34, 28, -22], [34, 40, 22]], "text": "Dach", "farbe": "gelb"}, {"art": "kugel", "punkte": [[60, 10, 0]], "r": 10, "text": "Busch", "farbe": "blau"}]}
    assert not t.run_round([at.ruf("zeichne", formen=[haus])])[0].get("is_error")
    farben = lambda teile: rechne(f"(() => {{ const f = {json.dumps({'teile': teile})}; return [...f.teile.map(t => partColor(t, f)), PART_COLORS.rot, PART_COLORS.blau]; }})()")  # noqa: E731
    steht = lambda: next(f for f in da(t).values() if f["form"] == "modell")["teile"]  # noqa: E731
    assert t.colour("Wand", "rot")
    wand, _, busch, rot, blau = farben(steht())
    assert wand == rot and busch != blau  # was Claude von sich aus dazu färbte, bleibt ein Ton
    m = SavedModels()
    m.remember(haus)
    voll, zeigt = m.resolve({"form": "modell", "vorlage": "Haus", "teile": [{"text": "Wand", "farbe": "rot"}]})
    m.remember(voll)
    for f in (zeigt, m.resolve({"form": "modell", "vorlage": "Haus"})[1]):
        assert farben(prepare_shape(f)["teile"])[0] == rot
    assert farben([{**w, "farbe": "rot"} if w["text"] == "Wand" else w for w in prepare_shape(haus)["teile"]])[0] != rot


STANDBILD = """(() => { const document = { createElement: () => ({ getContext: () => ({ putImageData(b) { globalThis.fertig = b; } }) }), documentElement: { dataset: { tafel: %s } } }; globalThis.document = document;
  const o = new Model(%s); o.findLabelPoints(null); o.centerVertically(); o.lineWidth = 1; o.stillWidth = 420; const k = { createImageData: (b, h) => ({ width: b, height: h, data: new Uint8ClampedArray(b * h * 4) }), clearRect() {}, drawImage() { globalThis.gelegt = (globalThis.gelegt || 0) + 1; } }; %s })()"""


@mit_node
def test_auf_einem_beleuchteten_hang_sieht_man_die_hoehenlinien():
    """Hell und dunkel, und die Grafikkarte rechnet mit derselben Formel."""
    g = modell({**HUEGEL, "ausdruck": "0.4x"}, punkt(20, 80, "Quelle"))
    for ton in ("dunkel", "hell"):
        grau = sorted(rechne(STANDBILD % (json.dumps(ton), json.dumps(g), "runToEnd(o.renderStill(k, 420, 300)); const b = globalThis.fertig, z = []; for (let y = Math.round(b.height * .4); y < b.height * .6; y++) for (let x = Math.round(b.width * .4); x < b.width * .6; x++) z.push(b.data[(y * b.width + x) * 4]); return z;")))
        mitte, linie = grau[len(grau) // 2], grau[int(len(grau) * (0.985 if ton == "dunkel" else 0.015))]
        assert abs(linie - mitte) >= 18, (ton, mitte, linie)
    assert "max(c * .74 + .03, innen + .22)" in JS and "Math.max(channel * 0.74 + 0.03, value + 0.22)" in JS


@mit_node
def test_ohne_grafikkarte_haelt_das_rechnen_den_faden_nie_lange_auf():
    """Das Bild entsteht in kleinen Stücken, zuerst grob: Dazwischen kommt alles andere auf der Bühne an die Reihe."""
    g = modell(RINNE, weg([-1.7, 1.3]), punkt(1.3, -0.85), {"art": "zylinder", "punkte": [[0, 3, 0], [0, 6, 0]], "r": 0.5, "text": "Turm"})
    stuecke, gelegt = rechne(STANDBILD % ('"dunkel"', json.dumps(g), "const l = [], s = o.renderStill(k, 420, 300); for (;;) { const t = performance.now(), r = s.next(); l.push(performance.now() - t); if (r.done) break; } return [l, globalThis.gelegt];"))
    assert gelegt == 2 and len(stuecke) > 100 and sorted(stuecke)[int(len(stuecke) * 0.98)] < 0.05 * sum(stuecke)
    assert "setTimeout(next, 0)" in JS and not re.search(r"runToEnd\((?:\w+)\.(?:renderStill|render)\(", JS)  # am Stück rechnet er nur die kleinen Bilder, an denen er die Namen ausrichtet


def test_in_ruhe_rechnet_nichts():
    """Die Fähnchen gleiten nur, solange sich etwas dreht: Sie halten die Uhr nicht am Laufen."""
    assert "areFlagsMoving" in JS and "requestAnimationFrame(placeFlags" not in JS
    assert board.BODIES["flaeche"] == 2
