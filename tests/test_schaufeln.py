"""Schaufeln und was um sie herum steht: Nichts, was sich dreht, steckt in etwas, das steht. Gemessen an den Netzen, die auch die Bühne zeichnet (modell.js in node), nicht an den Angaben."""
import copy
import json
import math
import random

import pytest

from morph.graphics import motion
from morph.overlay.board import prepare_shape
from test_modell import mit_node, rechne


def rund(text, a, b, r, **k): return {"art": "zylinder", "punkte": [[a, 0, 0], [b, 0, 0]], "r": r, "text": text, **k}
def kranz(text, a, b, r, r2, n=16, **k): return {"art": "schaufeln", "punkte": [[a, 0, 0], [b, 0, 0]], "r": r, "r2": r2, "anzahl": n, "text": text, **k}


WELLE = rund("Welle", -34, 38, 2.2, ganz=True)
WERK = [rund("Gehäuse", -30, 12, 14), rund("Kerngehäuse", -12, 30, 8), WELLE, kranz("Fan", -26, -20, 3, 28), kranz("Kompressor", -10, -6, 2.6, 14, 18, mal=3, schritt=[5, 0, 0]), kranz("Turbine", 22, 26, 2.6, 16, 20, mal=2, schritt=[6, 0, 0]),
        {"art": "pfeil", "punkte": [[-50, 0, 0], [-38, 0, 0]], "text": "Luft"}]


def modell(*teile, **mehr): return prepare_shape({"form": "modell", "text": "Maschine", "teile": copy.deepcopy(list(teile)), **mehr})
def nach_name(g): return {t["text"]: t for t in g["teile"]}


def steckt(g) -> list:
    """Welche Schaufel in welchem festen Körper steckt, an den gezeichneten Ecken und auf den Strecken dazwischen."""
    fest = [t for t in g["teile"] if t["art"] in ("zylinder", "drehkoerper") and "Welle" not in t["text"] and "Nabe" not in t["text"]]
    blatt = [t for t in g["teile"] if t["art"] == "schaufeln"]
    netze = rechne(f"{json.dumps(blatt)}.map(t => {{ const m = new Mesh(); SOLIDS.schaufeln(m, t); return m.points; }})")
    aus = []
    for t, p in zip(blatt, netze):
        punkte = [[a + (b - a) * f for a, b in zip(q, r)] for i in range(0, len(p) - 3, 4) for q, r in ((p[i], p[i + 1]), (p[i + 1], p[i + 2])) for f in (0, 0.5, 1)]
        for h in fest:
            (x0, y0, _), (x1, _, _) = h["punkte"]
            lang = x1 - x0
            for k in range(t.get("mal", 1)):
                for x, y, z in punkte:
                    s, weit = (x + k * t.get("schritt", [0])[0] - x0) / lang, math.hypot(y - y0, z)
                    if not 0.001 < s < 0.999:
                        continue
                    aussen = motion._width_at(h, s)
                    innen = max(aussen - h["dicke"], 0) if h.get("dicke") else h.get("innen", 0)
                    if innen + 1e-3 < weit < aussen - 1e-3:
                        aus.append((t["text"], h["text"]))
                        break
    return sorted(set(aus))


@mit_node
@pytest.mark.parametrize("mehr", [{"schnitt": "viertel"}, {}])
def test_im_triebwerk_steckt_keine_schaufel_mehr_in_einem_gehaeuse(mehr, monkeypatch):
    g = modell(*WERK, **mehr)
    t = nach_name(g)
    assert steckt(g) == [] and g["schnitt"] == "viertel"  # ohne Schnitt sähe man nur noch ein Gehäuse
    assert t["Fan"]["r2"] == 28 and t["Kompressor"]["r2"] == 14 and t["Turbine"]["r2"] == 16  # die Hüllen richten sich nach ihnen, nicht umgekehrt
    vorn, hinten = (motion._width_at(t["Gehäuse"], s) for s in (0.1, 0.95))
    assert vorn > 28 > hinten > motion._width_at(t["Kerngehäuse"], 0.4) > 14  # um den Fan weit, dahinter schlank, und das Kerngehäuse liegt darin
    monkeypatch.setattr(motion, "_room_for_blades", lambda teile: False)
    assert len(steckt(modell(*WERK, **mehr))) >= 4  # so war es


def test_wer_es_ganz_sehen_will_sieht_es_ganz():
    assert modell(*WERK, schnitt="")["schnitt"] == "" and modell(*WERK, schnitt="halb")["schnitt"] == "halb"
    assert modell(rund("Gehäuse", -30, 12, 30, innen=28.5), kranz("Fan", -26, -20, 3, 27))["schnitt"] == ""  # hier passte schon alles


@mit_node
def test_steht_ein_grosser_kranz_vor_der_einzigen_huelle_faengt_sie_dahinter_an():
    g = modell(rund("Gehäuse", -22, 30, 12), WELLE, kranz("Fan", -24, -18, 3, 28), kranz("Kompressor", -10, -6, 2.6, 10, mal=3, schritt=[6, 0, 0]), kranz("Turbine", 20, 24, 2.6, 11), schnitt="viertel")
    h = nach_name(g)["Gehäuse"]
    assert steckt(g) == [] and h["r"] == 12 and h["punkte"][0][0] > -18 and h["punkte"][1][0] == 30 and h["innen"] > 10  # und für die übrigen ist sie hohl
    windrad = [{"art": "zylinder", "punkte": [[0, 2, -8], [0, 2, 5]], "r": 3.4, "text": "Gondelgehäuse"}, {"art": "schaufeln", "punkte": [[0, 2, 4], [0, 2, 7]], "r": 1.5, "r2": 30, "anzahl": 3, "text": "Rotor"}]
    gondel = nach_name(modell(*windrad))["Gondelgehäuse"]
    assert gondel["r"] == 3.4 and gondel["punkte"][1][2] < 4 and not gondel.get("innen")


@mit_node
def test_ein_flaches_gehaeuse_bleibt_vorn_und_hinten_zu_und_was_aussen_sitzt_rueckt_mit():
    stutzen, saug = {"art": "rohr", "punkte": [[0, 13, 0], [0, 34, 0]], "r": 3, "text": "Druckstutzen"}, {"art": "rohr", "punkte": [[-24, 0, 0], [-8, 0, 0]], "r": 4, "text": "Saugrohr"}
    fuss, motor = {"art": "quader", "punkte": [[-6, -17, -5], [6, -13, 5]], "text": "Fuss"}, rund("Motor", 14, 32, 9)
    for r in (13, 20):
        g = modell(rund("Pumpengehäuse", -8, 8, r), kranz("Laufrad", -4, 4, 3, 18 if r == 13 else 16, 8), rund("Welle", -10, 34, 2), motor, stutzen, saug, fuss, schnitt="viertel")
        t = nach_name(g)
        h = t["Pumpengehäuse"]
        assert steckt(g) == [] and max(h["profil"][0][1], h["profil"][-1][1]) < 0.5 * motion._width_at(h, 0.5)
        assert t["Saugrohr"]["punkte"] == saug["punkte"] and t["Motor"]["punkte"] == motor["punkte"]
        if r == 13:
            neu = motion._width_at(h, 0.5)
            assert neu > 18 and t["Druckstutzen"]["punkte"] == [[0, pytest.approx(neu), 0], [0, 34, 0]] and t["Fuss"]["punkte"][1][1] == pytest.approx(-neu, abs=0.1)


def test_ein_behaelter_wird_fuer_seinen_ruehrer_nie_gekuerzt():
    topf = {"art": "zylinder", "punkte": [[0, 0, 0], [0, 40, 0]], "r": 12, "text": "Behälter"}
    for r2 in (9, 20):
        t = nach_name(modell(topf, {"art": "schaufeln", "punkte": [[0, 4, 0], [0, 7, 0]], "r": 1, "r2": r2, "anzahl": 4, "text": "Rührer"}))["Behälter"]
        assert t["punkte"] == topf["punkte"] and motion._width_at(t, 0.1) > r2


@mit_node
def test_mit_zufaelligen_massen_steckt_auch_nichts():
    w, schief = random.Random(5), []
    for _ in range(90):
        teile, x = [WELLE], -30.0
        for n in range(w.randint(1, 4)):
            tief = w.uniform(2, 7)
            teile.append(kranz(f"Stufe {n}", x, x + tief, 2.6, w.uniform(7, 28), w.randint(3, 24), winkel=w.uniform(10, 45)))
            x += tief + w.uniform(3, 9)
        for name in ("Gehäuse", "Kerngehäuse")[:w.randint(1, 2)]:
            a = w.uniform(-34, -20)
            teile.append(rund(name, a, max(x, a + 8) + w.uniform(-6, 6), w.uniform(6, 30), **({"innen": 5.0} if w.random() < 0.3 else {})))
        if steckt(g := modell(*teile)):
            schief.append((steckt(g), teile))
    assert not schief, (len(schief), schief[0])


def test_was_schon_passt_bleibt_genau_so():
    for teile in ([rund("Gehäuse", -30, 12, 20, innen=18), kranz("Fan", -26, -20, 3, 16)], [kranz("Propeller", -4, 0, 2, 20), rund("Nabe", -5, 2, 3)], [rund("Kugel", 30, 40, 5), kranz("Fan", -26, -20, 3, 16)]):
        vorher = [dict(t) for t in teile]
        for t, v in zip(modell(*teile)["teile"], vorher):
            assert {k: t[k] for k in v if k in t} == v


# -- Claude nennt nur, was darin ist ---------------------------------------------------------------------------------------------------------------
@mit_node
def test_ein_gehaeuse_das_nur_nennt_was_darin_ist_umschliesst_es():
    from morph.graphics.saved_models import SavedModels
    from morph.overlay.board import BoardError
    kern, aussen, pylon = {"art": "zylinder", "text": "Kerngehäuse", "umschliesst": ["Kompressor", "Turbine"]}, {"art": "zylinder", "text": "Gehäuse", "umschliesst": ["Fan", "Kerngehäuse"]}, {"art": "quader", "punkte": [[-4, 30, -3], [8, 40, 3]], "text": "Pylon", "an": "Gehäuse", "seite": "oben"}
    m = SavedModels()
    f = {"form": "modell", "text": "Triebwerk", "teile": [WELLE, *WERK[3:6], aussen, kern, pylon]}
    voll, gezeigt = m.resolve(f)
    m.remember(voll)
    g = prepare_shape(gezeigt)
    t = nach_name(g)
    assert steckt(g) == [] and g["schnitt"] == "viertel"
    (a, *_), (b, *_) = t["Gehäuse"]["punkte"]
    assert a < -26 and b > t["Kerngehäuse"]["punkte"][1][0] > 32 and t["Pylon"]["punkte"][0][1] > 18  # er sitzt dort, wo das Gehäuse hinter dem Fan schon schlanker ist
    groesser = m.resolve({"form": "modell", "text": "Triebwerk", "vorlage": "Triebwerk", "teile": [{"art": "schaufeln", "text": "Fan", "r2": 40}]})[1]
    assert steckt(prepare_shape(groesser)) == [] and motion._width_at(nach_name(prepare_shape(groesser))["Gehäuse"], 0.1) > 40  # wächst der Fan, wächst das Gehäuse mit
    with pytest.raises(BoardError, match="umschliesst"):
        m.resolve({"form": "modell", "text": "Anderes", "teile": [WELLE, {"art": "zylinder", "text": "Gehäuse", "umschliesst": ["Gibt es nicht"]}]})
    kasten = nach_name(prepare_shape(m.resolve({"form": "modell", "text": "Rechner", "teile": [{"art": "quader", "punkte": [[0, 0, 0], [20, 4, 30]], "text": "Platine"}, {"art": "quader", "text": "Gehäuse", "umschliesst": ["Platine"]}]})[1]))["Gehäuse"]
    assert kasten["glas"] and all(l < 0 < 4 < h for l, h in [(kasten["punkte"][0][1], kasten["punkte"][1][1])])


# -- Wie Claude es wirklich schreibt (gemessen mit Opus 5.6, Denkstufe low) --------------------------------------------------------------------------
@mit_node
def test_r_ist_aussen_und_innen_ist_innen_bei_jedem_runden_koerper():
    """Er schrieb "Fan: r 27, innen 5" und "Gehäuse: rohr, r 30, innen 28". Gelesen wurde das als Nabe 27 mit dreimal so langen Blättern und als voller Stab: Alles steckte ineinander."""
    roh = [{"art": "rohr", "text": "Gehäuse", "punkte": [[0, 0, 0], [62, 0, 0]], "r": 30, "innen": 28}, {"art": "rohr", "text": "Kerngehäuse", "punkte": [[16, 0, 0], [86, 0, 0]], "r": 17, "innen": 16},
           {"art": "schaufeln", "text": "Fan", "punkte": [[6, 0, 0], [10, 0, 0]], "r": 27, "innen": 5, "anzahl": 18}, {"art": "schaufeln", "text": "Kompressor", "punkte": [[20, 0, 0], [23, 0, 0]], "r": 15, "innen": 6, "anzahl": 20, "mal": 5, "schritt": [5, 0, 0]},
           {"art": "ring", "text": "Brennkammer", "punkte": [[47, 0, 0], [62, 0, 0]], "r": 14, "innen": 7}]
    g = modell(*roh)
    t = nach_name(g)
    assert (t["Fan"]["r"], t["Fan"]["r2"]) == (5, 27) and (t["Kompressor"]["r"], t["Kompressor"]["r2"]) == (6, 15) and g["schnitt"] == ""
    assert all(t[n]["art"] == "zylinder" and (t[n]["r"], t[n]["innen"]) == w for n, w in {"Gehäuse": (30, 28), "Kerngehäuse": (17, 16), "Brennkammer": (14, 7)}.items()) and steckt(g) == []
    allein = nach_name(modell({"art": "schaufeln", "text": "Rad", "punkte": [[0, 0, 0], [4, 0, 0]], "r": 20}))["Rad"]
    assert allein["r2"] == 20 and allein["r"] == 5  # auch ohne innen ist r aussen
    alt = nach_name(modell(kranz("Rad", 0, 4, 5, 24)))["Rad"]
    assert (alt["r"], alt["r2"]) == (5, 24) and nach_name(modell({"art": "ring", "text": "Reif", "punkte": [[0, 0, 0]], "r": 15, "innen": 9}))["Reif"]["r2"] == 3
