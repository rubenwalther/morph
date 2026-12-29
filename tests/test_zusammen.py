"""3D-Modelle, deren Teile zusammenhängen: ansetzen, verbinden, fast Richtiges heranrücken, ein Teil genauer ausbauen."""
import copy
import json
import math
import random
import time

import pytest

from morph.graphics.saved_models import SavedModels, describe_parts, part_indexes
from morph.overlay.board import BODIES, MAX_MODEL_PARTS, BoardError, prepare_shape, has_place
from morph.tools.errors import WrongInput
from morph.tools.tool_list import OWN_SCHEMAS
from morph.tools.validation import check_schema
from morph.graphics.assembly import _Build, _gap, assemble
from test_modell import JS, mit_node, rechne
from test_tor import bau

BODEN = {"art": "quader", "punkte": [[-50, -3, -28], [50, 0, 28]], "text": "Boden"}
HAUS = {"art": "quader", "punkte": [[-44, 0, -10], [-30, 11, 4]], "text": "Haus"}
DACH = {"art": "platte", "punkte": [[-30, 14, -12], [-14, 14, -12], [-22, 22, -12]], "dicke": 14, "text": "Dach"}
PUMPE = {"art": "quader", "punkte": [[-13, 0, 4], [-5, 7, 12]], "text": "Pumpwerk"}
TURM = {"art": "zylinder", "punkte": [[22, 0, -18], [22, 14, -18]], "r": 5, "text": "Faulturm"}
KANAL = {"art": "rohr", "r": 1, "von": "Haus", "nach": "Pumpwerk", "text": "Kanal"}


def gebaut(*teile, **mehr):
    """Die Teile, wie sie gezeichnet werden, nach ihrem Namen."""
    f = SavedModels().resolve({"form": "modell", "text": "Ding", "teile": copy.deepcopy(list(teile)), **mehr})[1]
    return {t["text"] or f"z{n}": t for n, t in enumerate(prepare_shape(f)["teile"], 1)}


def luecke(teile: dict, a: str, b: str) -> float:
    """Gemessen am Ganzen, in Prozent; 0: Sie berühren sich."""
    liste = list(teile.values())
    m = _Build(liste, part_indexes)
    return _gap(*(m.things[list(teile).index(n)] for n in (a, b)))[0] / m.extent * 100


def kasten(t: dict) -> list:
    return _Build([t], part_indexes).things[0].box


def mitte(t: dict) -> list:
    return [(a + b) / 2 for a, b in zip(*kasten(t))]


# -- Ansetzen --
@pytest.mark.parametrize("folge", [(BODEN, HAUS, DACH), (DACH, HAUS, BODEN)])
def test_das_dach_sitzt_auf_dem_haus(folge):
    woran = {"Haus": {"an": "Boden", "seite": "oben"}, "Dach": {"an": "Haus", "seite": "oben"}}
    t = gebaut(*[{**x, **woran.get(x["text"], {})} for x in folge])
    assert kasten(t["Dach"])[0][1] == pytest.approx(11) and mitte(t["Dach"])[0] == pytest.approx(-37) and mitte(t["Dach"])[2] == pytest.approx(-3)
    assert t["Haus"]["punkte"] == HAUS["punkte"]  # es stand schon richtig: Kleines auf Grossem bleibt, wo Claude es hinstellte


@pytest.mark.parametrize(("seite", "achse", "ort"), [("rechts", 0, 10), ("links", 0, -10), ("oben", 1, 10), ("unten", 1, -10), ("vorne", 2, 10), ("hinten", 2, -10)])
def test_jede_seite_ist_buendig(seite, achse, ort):
    t = gebaut({"art": "quader", "punkte": [[-10, -10, -10], [10, 10, 10]], "text": "Block"}, {"art": "kugel", "punkte": [[70, 60, 50]], "r": 4, "text": "Ball", "an": "Block", "seite": seite})
    soll = [0, 0, 0]
    soll[achse] = ort + math.copysign(4, ort)
    assert t["Ball"]["punkte"][0] == pytest.approx(soll, abs=0.02)


def test_an_einer_schraege_und_ohne_seite_beruehrt_es_auch():
    kegel = {"art": "zylinder", "punkte": [[0, 0, 0], [0, 30, 0]], "r": 15, "r2": 0, "text": "Kegel"}
    t = gebaut(kegel, {"art": "kugel", "punkte": [[40, 15, 0]], "r": 3, "text": "Ball", "an": "Kegel", "seite": "rechts"}, {"art": "kugel", "punkte": [[-40, 10, 9]], "r": 3, "text": "Zweiter", "an": "Kegel"})
    assert luecke(t, "Kegel", "Ball") < 0.1 and luecke(t, "Kegel", "Zweiter") < 0.1 and t["Ball"]["punkte"][0][0] < 14


def test_ein_ring_um_die_welle_bleibt_um_die_welle():
    ring = {"art": "zylinder", "punkte": [[-2, 0, 0], [2, 0, 0]], "r": 10, "innen": 7, "text": "Lager", "an": "Welle"}
    assert gebaut({"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 3, "text": "Welle"}, ring)["Lager"]["punkte"] == ring["punkte"]


def test_was_am_haus_haengt_geht_mit():
    fenster = {"art": "quader", "punkte": [[12, 4, 7], [16, 8, 7.5]], "text": "Fenster"}
    t = gebaut(BODEN, {**HAUS, "punkte": [[7, 9, -7], [21, 20, 7]], "an": "Boden", "seite": "oben"}, {**fenster, "punkte": [[12, 13, 7], [16, 17, 7.5]]})
    assert kasten(t["Haus"])[0][1] == pytest.approx(0) and kasten(t["Fenster"])[0][1] == pytest.approx(4)


def test_ohne_seite_gehoert_das_dach_trotzdem_obendrauf_und_innen_ist_innen():
    t = gebaut(BODEN, HAUS, {**DACH, "an": "Haus"}, {"art": "kugel", "punkte": [[60, 5, 0]], "r": 2, "text": "Lampe", "an": "Haus", "seite": "innen"})
    assert mitte(t["Dach"])[0] == pytest.approx(-37) and kasten(t["Dach"])[0][1] == pytest.approx(11) and t["Lampe"]["punkte"][0][0] == pytest.approx(-37)


# -- Verbinden --
def test_ein_rohr_reicht_von_teil_zu_teil():
    t = gebaut(BODEN, HAUS, PUMPE, KANAL)
    anfang, ende = t["Kanal"]["punkte"]
    assert luecke(t, "Kanal", "Haus") == luecke(t, "Kanal", "Pumpwerk") == 0
    assert -32 < anfang[0] < -30 and -13 < ende[0] < -11 and anfang[1] == pytest.approx(ende[1])  # an der Haut, nicht durch das ganze Haus, und waagrecht


def test_umwege_bleiben_und_eine_bindung_zielt_auf_die_mitte():
    t = gebaut(BODEN, HAUS, PUMPE, {**KANAL, "punkte": [[-37, -9, -3], [-9, -9, 8]]})
    assert t["Kanal"]["punkte"][1:3] == [[-37, -9, -3], [-9, -9, 8]] and t["Kanal"]["punkte"][0][0] == pytest.approx(-37) and luecke(t, "Kanal", "Haus") == 0
    o, h = {"art": "kugel", "punkte": [[0, 0, 0]], "r": 8, "text": "O"}, {"art": "kugel", "punkte": [[15, 12, 0]], "r": 5, "text": "H"}
    a, b = gebaut(o, h, {"art": "zylinder", "r": 1.5, "von": "O", "nach": "H", "text": "Bindung"})["Bindung"]["punkte"]
    assert 6 < math.hypot(*a) < 8 and a[0] / a[1] == pytest.approx(15 / 12, abs=0.01) and 3 < math.dist(b, [15, 12, 0]) < 5


def test_ein_pfeil_endet_mit_der_spitze_an_der_haut():
    t = gebaut(HAUS, PUMPE, {"art": "pfeil", "von": "Haus", "nach": "Pumpwerk", "text": "Weg"})
    assert t["Weg"]["punkte"][1][0] == pytest.approx(-13, abs=0.05)


def test_unbekannte_namen_halten_nichts_auf():
    """Jede Absage kostet eine Runde: Dann bleibt das Teil, wo es ist. Nur ein Rohr ganz ohne Weg geht nicht."""
    assert gebaut(HAUS, {**DACH, "an": "Zwinger", "seite": "oben"})["Dach"]["punkte"] == DACH["punkte"]
    assert gebaut({**HAUS, "an": "Dach", "seite": "unten"}, {**DACH, "an": "Haus", "seite": "oben"})
    with pytest.raises(BoardError, match="rohr braucht 2 punkte"):
        gebaut(HAUS, {**KANAL, "nach": "Zwinger"})


# -- Ohne Angaben --
WOLKE, SONNE = {"art": "quader", "punkte": [[-5, 30, 0], [12, 34, 8]], "text": "Wolke"}, {"art": "kugel", "punkte": [[40, 30, -10]], "r": 4, "text": "Sonne"}
FREI = {
    "Planeten": [{"art": "kugel", "punkte": [[x, 0, 0]], "r": r, "text": n} for x, r, n in ((-40, 10, "Sonne"), (-28.5, 1.4, "Merkur"), (-25, 2, "Venus"), (-20, 2.5, "Erde"), (-16.8, 0.6, "Mond"))],
    "Atome": [{"art": "kugel", "punkte": [p], "r": 5, "text": n} for p, n in (([0, 0, 0], "C"), ([11, 0, 0], "H1"), ([0, 11, 0], "H2"))] + [{"art": "zylinder", "punkte": [[5.5, 0, 0], [5.8, 0, 0]], "r": 0.5}],
    "Triebwerk": [{"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 3, "text": "Welle"}, {"art": "schaufeln", "punkte": [[-44, 0, 0], [-41, 0, 0]], "r": 4, "r2": 20, "text": "Fan"},
                  {"art": "zylinder", "punkte": [[-10, 0, 0], [8, 0, 0]], "r": 14, "innen": 8, "text": "Kammer"}, {"art": "zylinder", "punkte": [[-38, 0, 0], [30, 0, 0]], "r": 18, "innen": 16, "text": "Gehäuse"},
                  {"art": "rohr", "punkte": [[-10, 15, 0], [-20, 15.2, 0]], "r": 0.5, "text": "Leitung"}],
    "Synapse": [{"art": "drehkoerper", "punkte": [[0, 6, 0], [0, 30, 0]], "profil": [[0, 20], [0.4, 16], [1, 3]], "text": "Endknopf"}, {"art": "quader", "punkte": [[-30, 0, -20], [30, 4, 20]], "text": "Membran"}],
    "Schichten": [{"art": "quader", "punkte": [[-30, 4 * n, -20], [30, 4 * n + 2, 20]], "text": f"Schicht {n}"} for n in range(5)],
    "Szene": [BODEN, HAUS, WOLKE, SONNE, {"art": "quader", "punkte": [[-50, -3, 30], [50, -1, 38]], "text": "Fluss"}, {"art": "kugel", "punkte": [[-9, 9, 8]], "r": 1, "text": "Blase"}, {**PUMPE, "glas": True, "punkte": [[-13, 2, 4], [-5, 7, 12]]},
              {"art": "pfeil", "punkte": [[10, 2, 0], [20, 2, 0]], "text": "Richtung"}],
}


@pytest.mark.parametrize("was", FREI)
def test_was_mit_absicht_schwebt_bleibt_schweben(was):
    """Gleich wie vorher: Kein Punkt darf sich bewegen, sonst verschöbe das Programm Planeten, Atome, Wolken oder den Fluss am Rand."""
    teile = [{"text": "", **t} for t in copy.deepcopy(FREI[was])]
    vorher = json.dumps(prepare_shape({"form": "modell", "teile": teile})["teile"])
    assemble(teile, set(range(len(teile))), part_indexes)
    assert json.dumps(prepare_shape({"form": "modell", "teile": teile})["teile"]) == vorher


SCHLAMPIG = [BODEN, HAUS, DACH, {"art": "rohr", "punkte": [[-27, 2, 0], [-22, 1.5, 6], [-17, 1.5, 8]], "r": 1, "text": "Kanal"}, {**PUMPE, "punkte": [[-13, 1.5, 4], [-5, 8, 12]]},
             {"art": "rohr", "punkte": [[-2, 5, 8], [2, 6, 4], [6, 6, 2]], "r": 0.8, "text": "Druckleitung"}, {"art": "zylinder", "punkte": [[9, 2, 0], [9, 7, 0]], "r": 1.2, "text": "Rechen"},
             {"art": "quader", "punkte": [[17, 1, -2], [23, 4, 4]], "text": "Vorklärung"}, {"art": "zylinder", "punkte": [[24, 2, 1], [26, 2, 1]], "r": 0.6, "text": "Zulauf"}, {"art": "quader", "punkte": [[28, 1, -3], [35, 5, 4]], "text": "Belebung"}]


def test_fast_richtiges_rueckt_heran():
    """So lag es im ersten Versuch (22.12.): das Dach neben dem Haus, alles knapp über dem Boden, die Leitungen knapp vor ihren Teilen zu Ende."""
    t = gebaut(*SCHLAMPIG)
    assert kasten(t["Dach"])[0][1] == pytest.approx(11) and mitte(t["Dach"])[0] == pytest.approx(-37)
    for a, b in (("Pumpwerk", "Boden"), ("Rechen", "Boden"), ("Vorklärung", "Boden"), ("Belebung", "Boden"), ("Kanal", "Haus"), ("Kanal", "Pumpwerk"), ("Druckleitung", "Pumpwerk"), ("Druckleitung", "Rechen"), ("Zulauf", "Vorklärung"), ("Zulauf", "Belebung")):
        assert luecke(t, a, b) <= 0.31, (a, b)


def test_ein_kurzes_rohr_reicht_nach_beiden_seiten_hinaus():
    """Zwischen zwei Becken, gleich weit weg von beiden: Kein Ende darf durch das Rohr zurück zum falschen Becken."""
    links, rechts = ({"art": "zylinder", "punkte": [[x, 0, 0], [x, 6, 0]], "r": 5, "text": n} for x, n in ((-8, "Links"), (8, "Rechts")))
    a, b = gebaut(BODEN, links, rechts, {"art": "rohr", "punkte": [[-0.5, 3, 0.4], [0.5, 3, 0]], "r": 0.5, "text": "Steg"})["Steg"]["punkte"]
    assert a[0] < -2.9 and b[0] > 2.9


def test_das_rechnen_merkt_man_nicht():
    viele = SCHLAMPIG + [{**KANAL, "text": f"Rohr {n}"} for n in range(12)] + [{"art": "schaufeln", "punkte": [[0, 5 + n, -20], [0, 6 + n, -20]], "r": 1, "r2": 6, "anzahl": 40, "mal": 20, "schritt": [1, 0, 0], "text": f"Rad {n}", "an": "Boden"} for n in range(18)]
    beginn = time.process_time()
    gebaut(*viele)
    assert time.process_time() - beginn < 1.0  # gemessen rund ein Zehntel; der Rechner der Tests ist manchmal beschäftigt


@pytest.mark.parametrize("keim", range(4))
def test_auch_unsinn_haelt_nichts_an(keim):
    """Kreise von Teilen, die aneinander sitzen, Namen, die es nicht gibt, zwei statt drei Zahlen: Es wird gezeichnet oder sauber abgelehnt, und
    nochmals gerechnet bleibt alles, wo es ist."""
    z = random.Random(keim)
    ort = lambda: [round(z.uniform(-50, 50), 1) for _ in range(z.choice([3, 3, 3, 2]))]  # noqa: E731
    for _ in range(40):
        teile, n = [copy.deepcopy(BODEN)] * z.randint(0, 1), z.randint(2, 9)
        for i in range(n):
            t = {"art": z.choice([*BODIES, "kegel", "bogen"]), "text": f"T{i}", "r": z.uniform(1, 9), "punkte": [ort() for _ in range(z.randint(1, 4))], "profil": [[0, 4], [1, 9]]}
            t |= {k: z.choice([f"T{z.randrange(n)}", f"z{z.randint(1, n)}", "Quatsch"]) for k in ("an", "von", "nach") if z.random() < 0.4}
            t |= {"seite": z.choice(["oben", "links", "vorne", "innen"])} if z.random() < 0.5 else {}
            teile.append(t | ({"mal": 5, "um": [ort(), ort()]} if z.random() < 0.2 else {}))
        m = SavedModels()
        try:
            voll, gezeigt = m.resolve({"form": "modell", "text": "M", "teile": teile})
            json.dumps(prepare_shape(gezeigt), allow_nan=False)
        except BoardError:
            continue
        m.remember(voll)
        assert m.resolve({"form": "modell", "vorlage": "M", "teile": [{"art": voll["teile"][-1]["art"], "text": voll["teile"][-1]["text"], "farbe": "rot"}]})[0]["teile"][:-1] == voll["teile"][:-1]


# -- Gemerkte Modelle --
def merk(*teile):
    m = SavedModels()
    m.remember(m.resolve({"form": "modell", "text": "Anlage", "teile": copy.deepcopy(list(teile))})[0])
    return m


def test_was_daran_sitzt_folgt_und_der_rest_bleibt_genau_gleich():
    m = merk(BODEN, HAUS, {**DACH, "an": "Haus", "seite": "oben"}, PUMPE, KANAL, TURM)
    vorher = copy.deepcopy(m.entries["Anlage"]["form"]["teile"])
    neu = m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [{"art": "quader", "text": "Haus", "punkte": [[-44, 0, -10], [-30, 18, 4]]}]})[1]["teile"]
    assert kasten(neu[2])[0][1] == pytest.approx(18) and neu[0] == vorher[0] and neu[3] == vorher[3] and neu[5] == vorher[5]
    assert m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [{"art": "quader", "text": "Haus", "farbe": "rot"}]})[1]["teile"][2:] == vorher[2:]  # sonst wüchse auf der Tafel alles nochmals
    genannt = m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [{"art": "platte", "text": "Dach", "farbe": "rot", "punkte": [[round(v, 1) for v in p] for p in vorher[2]["punkte"]]}]})[1]["teile"][2]
    assert genannt == {**vorher[2], "farbe": "rot", "gewollt": True}  # abgeschrieben, nicht verschoben, und so rot, wie es verlangt ist
    weg = m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [{"art": "platte", "text": "Dach", "punkte": [[0, 30, 20], [16, 30, 20], [8, 38, 20]]}]})[1]["teile"][2]
    assert weg["punkte"][0] == [0, 30, 20] and "an" not in weg  # hier will er es ausdrücklich anderswo


def test_alte_modelle_kommen_wie_sie_waren():
    """Vor dieser Fassung gemerkt, ungenau gesetzt: Kommt etwas dazu, rückt nur das Neue."""
    m = SavedModels()
    m.remember({"form": "modell", "text": "Anlage", "teile": copy.deepcopy(SCHLAMPIG)})
    teile = m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [{**TURM, "punkte": [[22, 2, -18], [22, 14, -18]]}]})[1]["teile"]
    assert teile[:-1] == SCHLAMPIG and teile[-1]["punkte"][0][1] == pytest.approx(0)


def test_dasselbe_nochmals_kommt_nicht_doppelt():
    ohne_namen = {k: v for k, v in KANAL.items() if k != "text"}
    m = merk(BODEN, HAUS, PUMPE, ohne_namen)
    assert len(m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [copy.deepcopy(ohne_namen)]})[0]["teile"]) == 4


# -- Ein Teil genauer --
FEIN = [{"art": "zylinder", "punkte": [[0, -40, 0], [0, 40, 0]], "r": 30, "glas": True, "text": "Behälter"}, {"art": "zylinder", "punkte": [[0, 60, 0], [0, 70, 0]], "r": 6, "text": "Motor", "an": "Behälter", "seite": "oben"},
        {"art": "schaufeln", "punkte": [[0, -30, 0], [0, -22, 0]], "r": 1, "r2": 20, "anzahl": 4, "text": "Rührer"}, {"art": "zylinder", "r": 1.5, "von": "Motor", "nach": "Rührer", "text": "Rührwelle"}]
GASLEITUNG = {"art": "rohr", "r": 0.6, "von": "Faulturm", "nach": "Pumpwerk", "text": "Gasleitung"}


def genauer(m, **mehr):
    return m.resolve({"form": "modell", "vorlage": "Anlage", "statt": ["Faulturm"], "teile": copy.deepcopy(FEIN), **mehr})


def test_ein_teil_wird_durch_feinere_ersetzt_und_der_rest_bleibt():
    m = merk(BODEN, HAUS, TURM, PUMPE, GASLEITUNG, {"art": "rohr", "punkte": [[17, 3, -18], [0, 3, -18]], "r": 0.6, "text": "Zulauf"})
    voll, gezeigt = genauer(m)
    namen = [t["text"] for t in gezeigt["teile"]]
    assert namen == ["Boden", "Haus", "Behälter", "Motor", "Rührer", "Rührwelle", "Pumpwerk", "Gasleitung", "Zulauf"] and (gezeigt["zoom"], gezeigt["mit"]) == (3, [4, 5, 6])
    t = {x["text"]: x for x in prepare_shape(gezeigt)["teile"]}
    l, h = kasten(t["Behälter"])
    assert l[1] == pytest.approx(0, abs=0.05) and h[1] <= 14.1 and 17 <= l[0] and h[0] <= 27 and l[0] + h[0] == pytest.approx(44, abs=0.1)  # an seinem Platz, auf dem Boden
    assert luecke(t, "Motor", "Behälter") < 0.2 and luecke(t, "Rührwelle", "Rührer") < 0.2 and luecke(t, "Gasleitung", "Behälter") == 0 and luecke(t, "Zulauf", "Behälter") < 0.31
    assert t["Haus"]["punkte"] == HAUS["punkte"] and t["Behälter"]["glas"] is True
    m.remember(voll)
    wieder = m.resolve({"form": "modell", "vorlage": "Anlage", "zoom": "Faulturm"})[1]
    assert [x["text"] for x in wieder["teile"]] == namen and wieder["zoom"] == 3 and "zoom" not in m.entries["Anlage"]["form"]


def test_eine_reihe_becken_darf_laenger_sein_als_das_alte_und_steht_auf_seiner_hoehe():
    """Ohne Bodenplatte: Haus und Pumpwerk stehen gleich hoch, also steht auch das Neue dort. In ein einziges rundes Becken gezwängt wären drei winzig."""
    werk = {"art": "zylinder", "punkte": [[60, 0, 0], [60, 15, 0]], "r": 12, "text": "Kläranlage"}
    reihe = [{"art": "zylinder", "punkte": [[x, -5, 0], [x, 5, 0]], "r": 9, "text": f"Becken {n}"} for n, x in enumerate((-24, 0, 24))]
    t = merk(HAUS, PUMPE, werk).resolve({"form": "modell", "vorlage": "Anlage", "statt": ["Kläranlage"], "teile": reihe})[1]["teile"]
    assert [kasten(x)[0][1] for x in t[2:]] == pytest.approx([0, 0, 0], abs=0.02) and mitte(t[3])[0] == pytest.approx(60, abs=0.02)
    assert kasten(t[4])[1][0] - kasten(t[2])[0][0] == pytest.approx(24 * 2, abs=0.1)
    eng = merk(HAUS, PUMPE, werk, {**TURM, "punkte": [[79, 0, 0], [79, 14, 0]]}).resolve({"form": "modell", "vorlage": "Anlage", "statt": ["Kläranlage"], "teile": reihe})[1]["teile"]
    assert kasten(eng[4])[1][0] <= 74.05 and kasten(eng[2])[0][0] == pytest.approx(72 - 48, abs=0.1)  # rechts steht schon etwas: Sie reichen nach links hinaus


def test_das_ganze_laesst_sich_weiter_beim_namen_nennen():
    m = merk(BODEN, HAUS, TURM, PUMPE)
    m.remember(genauer(m)[0])
    rot = m.resolve({"form": "modell", "vorlage": "Anlage", "teile": [{"art": "zylinder", "text": "Faulturm", "farbe": "rot"}]})[1]["teile"]
    assert [t.get("farbe") for t in rot] == [None, None, "rot", "rot", "rot", "rot", None]
    assert len(m.resolve({"form": "modell", "vorlage": "Anlage", "ohne": ["Faulturm"]})[1]["teile"]) == 3
    tiefer = m.resolve({"form": "modell", "vorlage": "Anlage", "statt": ["Rührer"], "teile": [{"art": "kugel", "punkte": [[0, 0, 0]], "r": 5, "text": "Nabe"}, {"art": "quader", "punkte": [[5, -1, -1], [30, 1, 1]], "mal": 4, "um": [[0, 0, 0], [0, 1, 0]], "text": "Blatt"}]})[0]
    assert [part_indexes(n, tiefer["teile"]) for n in ("Faulturm", "Rührer", "Nabe")] == [[2, 3, 4, 5, 6], [4, 5], [4]]
    nochmals = m.resolve({"form": "modell", "statt": ["Faulturm"], "teile": copy.deepcopy(FEIN[:2])})[1]  # die vorlage vergessen: das letzte Modell mit so einem Teil
    assert [t["text"] for t in nochmals["teile"]] == ["Boden", "Haus", "Behälter", "Motor", "Pumpwerk"]
    with pytest.raises(BoardError, match="Faulturm"):
        m.resolve({"form": "modell", "vorlage": "Anlage", "statt": ["Kühlturm"], "teile": FEIN})


def test_haiku_sagt_ohne_und_meint_statt():
    """So kam es wirklich (22.12.): ohne: ["Faulturm"] und dafür seine Teile um 0 herum. Sie lagen dann lose in der Mitte, und im nächsten Bild stand der alte wieder da."""
    m = merk(BODEN, HAUS, TURM, PUMPE)
    voll = m.resolve({"form": "modell", "vorlage": "Anlage", "ohne": ["Faulturm"], "teile": copy.deepcopy(FEIN)})[0]
    assert [t["text"] for t in voll["teile"]] == ["Boden", "Haus", "Behälter", "Motor", "Rührer", "Rührwelle", "Pumpwerk"] and mitte(voll["teile"][2])[0] == pytest.approx(22, abs=0.1)
    am_ort = [{**HAUS, "text": f"Stein {n}", "punkte": [[17 + 3 * n, 0, -20], [19 + 3 * n, 4, -16]]} for n in range(3)]  # schon dort gebaut, wo der Turm steht: nur ausblenden, wie bisher
    voll, gezeigt = m.resolve({"form": "modell", "vorlage": "Anlage", "ohne": ["Faulturm"], "teile": copy.deepcopy(am_ort)})
    assert len(voll["teile"]) == 7 and [t["text"] for t in gezeigt["teile"]] == ["Boden", "Haus", "Pumpwerk", "Stein 0", "Stein 1", "Stein 2"]


def test_mehrere_teile_zusammen_genauer():
    m = merk(BODEN, HAUS, PUMPE, {**PUMPE, "punkte": [[0, 0, 4], [8, 7, 12]], "text": "Nachklärung"}, {**PUMPE, "punkte": [[14, 0, 4], [22, 7, 12]], "text": "Belebung"}, {"art": "pfeil", "von": "z3", "nach": "Belebung"})
    assert m.entries["Anlage"]["form"]["teile"][5]["von"] == "Pumpwerk"  # die Nummern verschieben sich, die Namen nicht
    voll, gezeigt = m.resolve({"form": "modell", "vorlage": "Anlage", "statt": ["Nachklärung", "Pumpwerk", "Belebung"], "teile": copy.deepcopy(FEIN)})
    teile = voll["teile"]
    assert [t.get("text", "") for t in teile] == ["Boden", "Haus", "Behälter", "Motor", "Rührer", "Rührwelle", ""] and teile[2]["gruppe"] == ["Nachklärung, Pumpwerk, Belebung"]
    assert part_indexes("Belebung", teile) == part_indexes("Nachklärung, Pumpwerk, Belebung", teile) == [2, 3, 4, 5] and gezeigt["mit"] == [4, 5, 6]
    with pytest.raises(BoardError, match="gemerkten Modells"):
        SavedModels().resolve({"form": "modell", "statt": ["Faulturm"], "teile": FEIN})


def test_mehr_als_vierzig_teile_und_claude_sieht_alle_namen():
    viele = [{**HAUS, "text": f"Haus {n}"} for n in range(38)]
    m = merk(BODEN, TURM, *viele)
    m.remember(genauer(m)[0])
    teile = prepare_shape(m.resolve({"form": "modell", "vorlage": "Anlage"})[1])["teile"]
    assert len(teile) == 43 and "z43 Haus 37" in (kurz := describe_parts(teile, 1800)) and len(kurz) < 2600 and "Teil von Faulturm" in kurz
    assert SavedModels and has_place({"form": "modell", "teile": teile}, "faulturm") and MAX_MODEL_PARTS < 100  # z99 ist die letzte Nummer, die er nennen kann


def test_am_stehenden_modell_fliegt_er_zu_allen_feineren_teilen():
    w = bau()
    w._w_zeichne([{"form": "modell", "text": "Anlage", "teile": copy.deepcopy([BODEN, HAUS, TURM, PUMPE, GASLEITUNG])}])
    aufruf = {"formen": [{"form": "modell", "vorlage": "Anlage", "statt": ["Faulturm"], "teile": FEIN}]}
    check_schema(aufruf, OWN_SCHEMAS["zeichne"])
    assert "am stehenden Modell geändert" in w._w_zeichne(copy.deepcopy(aufruf["formen"]))[0]
    neu = [p for p in w.stage.post if p["art"] == "raum"][-1]["aendern"]
    assert (neu["zoom"], neu["mit"]) == (3, [4, 5, 6]) and not [p for p in w.stage.post if p["art"] == "wischen"]
    assert w.has_model("zoom", "den faulturm") and w.change_model("zoom", "den faulturm") and w.stage.post[-1]["zoom"] == [3, 4, 5, 6]
    assert w.colour("den faulturm", "rot") and [t.get("farbe") for t in w.drawings[-1][2]["teile"]] == [None, None, *["rot"] * 4, None, None] and w.features.models.entries["Anlage"]["form"]["teile"][3]["farbe"] == "rot"
    w.wipe_passing("Und was macht der Faulturm?")
    assert w.has_model() and "Teil von Faulturm" in w.drawings_text()
    assert w.change_model("zoom", "motor") and w.stage.post[-1]["zoom"] == [4] and w.change_model("zoom") and w.stage.post[-1]["zoom"] == [] and not w.has_model("zoom")
    with pytest.raises(WrongInput, match="Behälter"):
        w._w_zeichne([{"form": "modell", "vorlage": "Anlage", "statt": ["Kühlturm"], "teile": FEIN}])


def test_genauer_am_zerlegten_modell_setzt_es_zuerst_zusammen():
    w = bau()
    w._w_zeichne([{"form": "modell", "text": "Anlage", "teile": copy.deepcopy([BODEN, HAUS, TURM, PUMPE])}])
    w.change_model("zerlege")
    w._w_zeichne([{"form": "modell", "vorlage": "Anlage", "statt": ["Faulturm"], "teile": copy.deepcopy(FEIN)}])
    assert w.stage.post[-1]["aendern"]["zerlegt"] is False and w.stage.post[-1]["aendern"]["zoom"] == 3
    assert "zoom" not in genauer(merk(BODEN, HAUS, TURM), zerlegt=True)[1]


def test_ohne_punkte_ist_ein_rohr_eine_gueltige_eingabe():
    check_schema({"formen": [{"form": "modell", "text": "Anlage", "teile": [HAUS, {**DACH, "an": "Haus", "seite": "oben"}, PUMPE, KANAL]}]}, OWN_SCHEMAS["zeichne"])


def test_verdorbene_gruppe_reisst_nichts_mit(tmp_path):
    pfad = tmp_path / "modelle.json"
    pfad.write_text(json.dumps({"A": {"form": {"form": "modell", "text": "A", "teile": [{**HAUS, "gruppe": 7}, TURM]}, "wann": 1}, "B": {"form": {"form": "modell", "text": "B", "teile": [HAUS, TURM]}, "wann": 1}}), encoding="utf-8")
    assert list(SavedModels(pfad).entries) == ["B"]


def test_von_weitem_ein_name_von_nahem_alle():
    assert "onlyAt: groupName(part) && !form.zerlegt ? 'nah' : ''" in JS and "(label.onlyAt === 'nah' ? closeness : label.onlyAt ? 1 - closeness : 1)" in JS and "label.onlyAt !== 'fern'" in JS


@mit_node
def test_die_buehne_baut_jedes_zusammengesetzte_teil():
    m = merk(BODEN, HAUS, TURM, PUMPE, GASLEITUNG)
    g = prepare_shape(genauer(m)[1])
    masse = rechne(f"new Model({json.dumps(g)}).parts.map(t => [t.low, t.high])")
    for t, (l, h) in zip(g["teile"], masse):  # Python misst dieselben Körper wie die Bühne
        a, b = kasten(t)
        if t["art"] != "schaufeln":  # deren Blätter stehen schräg
            assert a == pytest.approx(l, abs=0.15 + t["r"] * (t["art"] == "rohr")) and b == pytest.approx(h, abs=0.15 + t["r"] * (t["art"] == "rohr")), t["text"]
