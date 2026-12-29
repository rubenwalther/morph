"""des Nutzers Uhr vom 23.12.2026 (22:55, Bild uhr_doppelte_zeiger.png): Neben «Stundenzeiger», «Minutenzeiger», «Sekundenzeiger» standen «Stunden», «Minuten», «Sekunden». Der Aufruf an dem Abend war
161 Zeichen lang, er holte also nur die gemerkte Uhr: Doppelt waren die Zeiger schon im Gemerkten. Claude hatte sie an einem anderen Tag unter einem anderen Namen nochmals geschickt, und das
Programm hängte sie an, weil es nur gleiche Namen als dasselbe Teil nahm."""
import copy
import json
import math

import pytest

from morph.graphics import motion
from morph.graphics.saved_models import SavedModels
from test_laufen import MOTOR, PLANETEN, rad, rund
from test_tor import bau
from test_uhrwerk import KASTEN, NAMEN, UHR, UM, zeiger

LANG, WINKEL = (20, 31, 36), (-50, -105, 192)


def drei(namen, hoch=9, um=UM, **mehr):
    """Dieselben drei Zeiger nochmals, wie Claude sie schickt, wenn sie laufen oder schöner werden sollen."""
    return [zeiger(n, l * 1.05, 1.4, hoch + 2 * i, w, **({"lauf": "dreht", "um": um, "tempo": v} if um else {}), **mehr) for i, (n, l, w, v) in enumerate(zip(namen, LANG, WINKEL, (0.0014, 0.0167, 1)))]


def uhr(namen=NAMEN):
    return [*copy.deepcopy(UHR[:-3]), *[{**copy.deepcopy(t), "text": n} for t, n in zip(UHR[-3:], namen)]]


def zeigt(teile):
    """Was an der Uhr ein Zeiger ist, nach Namen."""
    return [t["text"] for t in teile if t["art"] == "platte" and t.get("text")]


KURZ, HOURS, HANDS = ("Stunden", "Minuten", "Sekunden"), ("Hours", "Minutes", "Seconds"), ("Hour hand", "Minute hand", "Second hand")


@pytest.mark.parametrize("erst, dann, heissen", [
    (NAMEN, KURZ, NAMEN), (KURZ, NAMEN, NAMEN), (HANDS, HOURS, HANDS), (HOURS, HANDS, HANDS), (KURZ, HANDS, HANDS), (NAMEN, ("Stunden-Zeiger", "Minuten-Zeiger", "Sekunden-Zeiger"), ("Stunden-Zeiger", "Minuten-Zeiger", "Sekunden-Zeiger")),
    (NAMEN, ("Kleiner Zeiger", "Grosser Zeiger", "Sekunden"), ("Kleiner Zeiger", "Grosser Zeiger", "Sekundenzeiger")), (("Stunde", "Minute", "Sekunde"), HOURS, HOURS), (NAMEN, NAMEN, NAMEN)])
@pytest.mark.parametrize("statt", [False, True])
def test_wie_am_23_12_erst_die_uhr_dann_die_zeiger_nochmals_und_am_abend_nur_noch_geholt(erst, dann, heissen, statt):
    w = bau()
    w._w_zeichne([{"form": "modell", "text": "Analoge Uhr im Lauf", "teile": uhr(erst)}])
    if statt:  # einmal schöner gemacht, wie auf seinem ersten Bild: Dann gehören sie zu einer Gruppe
        w._w_zeichne([{"form": "modell", "vorlage": "Analoge Uhr im Lauf", "statt": list(erst), "teile": drei(erst, 0, None)}])
    w._w_zeichne([{"form": "modell", "vorlage": "Analoge Uhr im Lauf", "teile": drei(dann)}])
    gemerkt = w.features.models.entries["Analoge Uhr im Lauf"]["form"]["teile"]
    assert sorted(zeigt(gemerkt)) == sorted(heissen)
    neu = [t for t in gemerkt if t.get("text") in heissen]
    assert all(max(p[2] for p in t["punkte"]) > 8 for t in neu)  # die neuen gelten
    w.wipe_everything()
    w._w_zeichne([{"form": "modell", "vorlage": "Analoge Uhr im Lauf"}])
    f = next(f for _, _, f in w.drawings if f["form"] == "modell")
    assert sorted(zeigt(f["teile"])) == sorted(heissen)
    p = [q for q, t in zip(motion.make_plan(f["teile"]), f["teile"]) if t["art"] == "platte" and t["text"]]
    assert sorted(abs(q["w"]) for q in p) == pytest.approx([1 / 720, 1 / 60, 1])


@pytest.mark.parametrize("a, b", [(NAMEN, KURZ), (HANDS, HOURS), (NAMEN, HANDS)])
def test_auch_wenn_claude_beide_in_einem_aufruf_schickt(a, b):
    m = SavedModels()
    voll, gezeigt = m.resolve({"form": "modell", "text": "Uhr", "teile": [*uhr(a), *drei(b)]})
    assert len(zeigt(voll["teile"])) == len(zeigt(gezeigt["teile"])) == 3


def test_seine_gemerkte_uhr_ist_nach_dem_naechsten_start_heil(tmp_path):
    """Auf seinem PC liegt sie schon doppelt in modelle.json."""
    datei = tmp_path / "modelle.json"
    datei.write_text(json.dumps({"Analoge Uhr im Lauf": {"form": {"form": "modell", "text": "Analoge Uhr im Lauf", "teile": [*uhr(KURZ), *drei(NAMEN)]}, "wann": 5}, "Motor": {"form": {"form": "modell", "text": "Motor", "teile": copy.deepcopy(MOTOR)}, "wann": 4}}), encoding="utf-8")
    m = SavedModels(datei)
    assert sorted(zeigt(m.entries["Analoge Uhr im Lauf"]["form"]["teile"])) == sorted(NAMEN)
    assert "Stundenzeiger" in m.text() and "Stunden," not in m.text() and len(m.entries["Motor"]["form"]["teile"]) == len(MOTOR)


def test_was_der_neue_nicht_sagt_bleibt_vom_alten():
    teile, namen = motion.without_duplicates([*uhr(), {"art": "kugel", "punkte": [[0, 40, 6]], "r": 1, "an": "Sekundenzeiger"}, *[{k: v for k, v in t.items() if k not in ("lauf", "um", "tempo")} | {"farbe": "rot"} for t in drei(KURZ)]])
    z = next(t for t in teile if t.get("text") == "Sekundenzeiger")
    assert (z["farbe"], z["lauf"], z["um"], z["tempo"]) == ("rot", "dreht", UM, 1) and [t["an"] for t in teile if t["art"] == "kugel"] == ["Sekundenzeiger"] and namen["sekunden"] == "Sekundenzeiger"


# -- Was kein doppelter Zeiger ist -----------------------------------------------------------------------------------------------------------
def test_eine_kleine_sekunde_ein_zweiter_stundenzeiger_und_die_striche_bleiben():
    klein = [[0, -22, 5], [0, -22, 6]]
    dazu = [{"art": "platte", "punkte": [[-0.5, -22, 6], [0.5, -22, 6], [0, -12, 6]], "dicke": 0.5, "text": "Kleine Sekunde", "um": klein, "lauf": "dreht"}, zeiger("Stundenzeiger 2", 18, 1, 14, 70, um=UM, lauf="dreht"),
            {"art": "quader", "punkte": [[-0.4, 38, 2], [0.4, 41, 4]], "mal": 60, "um": UM, "text": "Minuten"}, {"art": "ring", "punkte": UM, "r": 43, "r2": 0.5, "text": "Sekunden"}, rund("Sekundenzeiger-Welle", [0, 0, -4], [0, 0, 15], 0.6)]
    assert len(motion.without_duplicates([*uhr(), *dazu])[0]) == len(UHR) + len(dazu)


def test_zwei_uhren_nebeneinander_behalten_ihre_zeiger():
    daneben = [{**t, "punkte": [[p[0] + 120, *p[1:]] for p in t["punkte"]], **({"um": [[120, 0, 0], [120, 0, 1]]} if "um" in t else {})} for t in uhr()]
    assert len(motion.without_duplicates([*uhr(), *daneben])[0]) == 2 * len(UHR)


def test_stunden_und_minuten_in_einem_balkendiagramm_sind_keine_zeiger():
    balken = [{"art": "quader", "punkte": [[x, 0, 0], [x + 5, h, 5]], "text": n} for x, h, n in ((0, 20, "Stunden"), (10, 35, "Minuten"), (20, 9, "Stunden"))]
    assert len(motion.without_duplicates(balken)[0]) == 3 and not any(motion.make_plan([{**b, "r": 0.0} for b in balken]))


# -- Andere Modelle ------------------------------------------------------------------------------------------------------------------------------
def test_gleiche_teile_am_gleichen_platz_stehen_nur_einmal_da():
    motor = [rund("Gehäuse", [-20, 0, 0], [20, 0, 0], 15, innen=13), rund("Welle", [-30, 0, 0], [30, 0, 0], 2), {"art": "quader", "punkte": [[-8, -20, -5], [8, -15, 5]], "text": "Sockel"}]
    nochmals = [rund("Motorgehäuse", [-20.5, 0, 0], [20, 0, 0], 15.3, innen=13.4, farbe="blau"), {"art": "quader", "punkte": [[8, -15, 5], [-8, -20.1, -5]], "text": "Sockel"}]
    teile, _ = motion.without_duplicates([*motor, *nochmals])
    assert [t["text"] for t in teile] == ["Welle", "Motorgehäuse", "Sockel"]


@pytest.mark.parametrize("teile", [
    [rund("Rad", [x, 5, z], [x, 5, z + 2], 5) for x in (-20, 20) for z in (-9, 7)],  # vier Räder
    [{"art": "quader", "punkte": [[x, 0, z], [x + 2, 20, z + 2]], "text": "Bein"} for x in (0, 30) for z in (0, 30)],  # vier Beine
    [rund("Strebe", [-10, -10, 0], [10, 10, 0], 1), rund("Strebe", [-10, 10, 0], [10, -10, 0], 1)],  # gekreuzt: derselbe Kasten, und doch zwei
    [rund("Scheibe", [0, y, 0], [0, y + 1, 0], 20) for y in (0, 1.4, 2.8)],  # ein Stapel
    [rund("Welle", [0, 0, 0], [40, 0, 0], 2), rund("Hohlwelle", [0, 0, 0], [40, 0, 0], 4, innen=3), rund("Aussenwelle", [0, 0, 0], [40, 0, 0], 4, innen=2.1)],  # ineinander
    [rund("Zylinder", [0, 0, 0], [0, 30, 0], 10, glas=True), rund("Zylinder", [0, 0, 0], [0, 30, 0], 10, innen=8)],  # voll und hohl
    KASTEN, PLANETEN, MOTOR, UHR])
def test_echte_paare_und_was_ineinander_steckt_bleiben(teile):
    aus, namen = motion.without_duplicates(copy.deepcopy(teile))
    assert aus == teile and namen == {}


def test_kaputtes_bleibt_wie_es_ist():
    for teile in ([{"art": "platte", "text": "Stunden"}, {"art": "platte", "text": "Stundenzeiger", "punkte": [[0, 0, math.inf]]}], [{"art": "gibtsnicht", "text": "A", "punkte": []}] * 2, []):
        assert motion.without_duplicates(copy.deepcopy(teile))[0] == teile
