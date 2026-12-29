"""3D-Modelle laufen: was der Nutzer sagt, was sich bewegt, und dass alles zusammenpasst. Dazu Umfärben auf Zuruf und dass die Tafel dabei stehen bleibt."""
import copy
import json
import math
import time

import pytest

from morph.graphics import motion
from morph.graphics.saved_models import SavedModels, means_board
from morph.overlay.board import prepare_shape, body
from morph.language.understanding import colour_command, norm, understand
from test_alltag import bau  # noqa: F401
from test_modell import JS, mit_node, rechne
from test_tafel_aendern import da, tafel
from test_tor import bau as tor
from test_zuruf import fertig

WELLE = {"art": "zylinder", "punkte": [[-42, 0, 0], [40, 0, 0]], "r": 2.5, "text": "Welle"}
FAN = {"art": "schaufeln", "punkte": [[-44, 0, 0], [-38, 0, 0]], "r": 5, "r2": 24, "anzahl": 18, "text": "Fan"}
KAMMER = {"art": "zylinder", "punkte": [[0, 0, 0], [16, 0, 0]], "r": 13, "innen": 6, "text": "Brennkammer"}
TURBINE = {"art": "schaufeln", "punkte": [[20, 0, 0], [23, 0, 0]], "r": 4, "r2": 13, "anzahl": 20, "text": "Turbine"}
TRIEBWERK = {"form": "modell", "name": "werk", "text": "Triebwerk", "teile": [WELLE, FAN, KAMMER, TURBINE]}


# -- Die Tafel bleibt stehen, wenn er von dem redet, was darauf ist -------------------------------------------------------------------------
@pytest.mark.parametrize(("satz", "steht"), [
    ("kannst Du sie bitte ausführen?", True), ("Lass es laufen", True), ("Kannst du das laufen lassen?", True), ("Zeig mir, wie es sich dreht", True), ("Kürzer bitte", True), ("Schalt es ein", True), ("Let it run", True),
    ("Show me how it moves", True), ("Lass die Turbine drehen", True), ("Bitte etwas einfacher", True), ("Shorter please", True), ("Es soll sich bewegen", True), ("Wie schnell dreht sich das?", True),
    ("Lass die Musik laufen", False), ("Schalt das Licht ein", False), ("Öffne Spotify", False), ("Starte Word", False), ("Dreh die Lautstärke auf", False), ("Wie wird das Wetter morgen?", False), ("Schreib Tim, dass ich später komme", False),
])
def test_wer_das_modell_laufen_lassen_will_behaelt_es(satz, steht):
    """Mit zeichne gebaut, wischte jeder neue Auftrag es weg, bevor Claude antwortete: Dann gab es nichts mehr, das laufen könnte (22.12., 19:49)."""
    w = tor()
    w._w_zeichne([TRIEBWERK])
    w.wipe_passing(satz)
    assert (bool(w.drawings) and not w._noted) is steht  # sonst ist es weg oder nur noch vorgemerkt (board_lifetime.py)


def test_ohne_modell_bleibt_deswegen_nichts_stehen():
    formen = [f for _, _, f in tafel().drawings]
    assert not means_board("Lass es laufen", formen) and means_board("Kürzer bitte", formen)


# -- Umfärben ohne Claude --------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("satz", "was", "farbe"), [
    ("mach den Ding rot, bitte. Den Hefe-Teil.", "hefe teil", "rot"), ("Die Hefe soll rot sein", "hefe", "rot"), ("Mach Hefe rot", "hefe", "rot"), ("Mach die Hefe lila", "hefe", "blau"), ("Mach es rot, die Hefe", "hefe", "rot"),
    ("Die Hefe bitte rot", "hefe", "rot"), ("Die Hefe in Rot, bitte", "hefe", "rot"), ("Ich will die Hefe blau haben", "hefe", "blau"), ("Kannst du die Hefe grün machen?", "hefe", "mint"), ("Färb die Hefe rot ein", "hefe", "rot"),
    ("The yeast should be red", "yeast", "red"), ("Make yeast purple", "yeast", "blau"), ("Mach die Hefe rot", "hefe", "rot"),
])
def test_eine_farbe_laesst_sich_verschieden_sagen(satz, was, farbe):
    assert colour_command(norm(satz)) == (was, {"red": "rot"}.get(farbe, farbe))


@pytest.mark.parametrize("satz", ["Mach das Licht aus", "Mach den Text fett", "Rot ist schön", "Mach es rot", "Welche Farbe hat die Hefe?", "Die Ampel war rot", "Schreib Anna, die Hefe soll rot sein", "Mach die Hefe schwarz", "Lies das rote Buch"])
def test_was_keine_farbe_verlangt_bleibt_ein_gewoehnlicher_auftrag(satz):
    assert colour_command(norm(satz)) is None


@pytest.mark.parametrize(("satz", "farbe", "sagt"), [("mach den Ding rot, bitte. Den Hefe-Teil.", "rot", False), ("Die Hefe soll rot sein", "rot", False), ("Mach die Hefe lila", "blau", True)])
def test_umfaerben_braucht_kein_claude(bau, satz, farbe, sagt):  # noqa: F811
    d = bau()
    d.tools.new_image()
    d.tools._w_zeichne([{"form": "tafel", "text": "Brot"}, {"form": "netz", "name": "ablauf", "text": "Ablauf", "knoten": [{"id": "a", "text": "Hefe"}, {"id": "b", "text": "Teig"}], "kanten": [{"von": "a", "nach": "b"}]}])
    blasen = []
    d.bubble = blasen.append
    d.take_sentence(satz, True)
    fertig(d)
    assert d.claude.auftraege == [] and da(d.tools)["ablauf"]["kaesten"][0]["farbe"] == farbe
    assert bool(blasen) is sagt  # diese Farbe hat die Tafel nicht: Er sagt, welche er nahm


# -- Was sich bewegt ------------------------------------------------------------------------------------------------------------------------
def modell(*teile, **mehr):
    """Geprüft und zusammengesetzt, wie es auf die Bühne kommt."""
    return prepare_shape(SavedModels().resolve({"form": "modell", "text": "Ding", "teile": copy.deepcopy(list(teile)), **mehr})[1])


def plan(*teile, **mehr):
    f = modell(*teile, **mehr)
    return {t["text"]: p for t, p in zip(f["teile"], motion.make_plan(f["teile"]))}


def rad(text, x, r, zaehne, y=0, **mehr):
    return {"art": "zahnrad", "punkte": [[x, y, -3], [x, y, 3]], "r": r, "anzahl": zaehne, "text": text, **mehr}


def rund(text, a, b, r, **mehr):
    return {"art": "zylinder", "punkte": [a, b], "r": r, "text": text, **mehr}


MOTOR = [rund("Kurbelwelle", [0, 0, -14], [0, 0, 14], 2.5), rund("Kurbelwange", [0, 0, -4], [0, 0, -2], 9), rund("Kurbelzapfen", [0, 6, -3], [0, 6, 3], 1.8), rund("Pleuel", [0, 6, 0], [0, 30, 0], 1.4),
         rund("Kolben", [0, 28, 0], [0, 36, 0], 8), rund("Zylinder", [0, 17, 0], [0, 46, 0], 10, innen=8.2, glas=True)]
PLANETEN = [rad("Sonnenrad", 0, 10, 18), rad("Planetenräder", 18, 8, 15, mal=3, um=[[0, 0, 0], [0, 0, 1]]), rad("Hohlrad", 0, 26, 48, r2=31)]


def test_die_welle_nimmt_ihre_schaufeln_mit_und_das_gehaeuse_steht():
    p = plan(WELLE, FAN, KAMMER, TURBINE, {**TURBINE, "text": "Leitschaufeln", "punkte": [[17, 0, 0], [19, 0, 0]]}, rund("Turbinengehäuse", [-46, 0, 0], [30, 0, 0], 26, innen=25),
             {"art": "drehkoerper", "punkte": [[-54, 0, 0], [-44, 0, 0]], "profil": [[0, 0.3], [1, 5]], "text": "Haube"})
    assert {n for n, q in p.items() if q} == {"Welle", "Fan", "Turbine", "Haube"}
    assert len({(q["w"], q["zug"]) for q in p.values() if q}) == 1  # was zusammengehört, bewegt sich zusammen, auch mit einer Lücke zwischen Welle und Schaufeln


def test_zahnraeder_laufen_gegenlaeufig_im_verhaeltnis_ihrer_zaehne():
    p = plan(rad("Ritzel", -20, 10, 12), rad("Grosses Rad", 10, 20, 24), rund("Zwischenwelle", [10, 0, -10], [10, 0, 16], 3), {**rad("Zwischenrad", 10, 8, 12), "punkte": [[10, 0, 5], [10, 0, 11]]}, {**rad("Abtriebsrad", 34, 16, 24), "punkte": [[34, 0, 5], [34, 0, 11]]})
    assert [p[n]["w"] for n in ("Ritzel", "Grosses Rad", "Zwischenwelle", "Zwischenrad", "Abtriebsrad")] == pytest.approx([1, -0.5, -0.5, -0.5, 0.25])
    assert len({q["zug"] for q in p.values()}) == 1


def test_andersherum_angegebene_achsen_aendern_nichts():
    a, b = rad("A", 0, 10, 20), rad("B", 30, 20, 40)
    assert plan(a, {**b, "punkte": b["punkte"][::-1]})["B"]["w"] == plan(a, b)["B"]["w"] == -0.5


def test_im_hohlrad_wandern_die_planeten_um_die_sonne():
    frei, fest = plan(*PLANETEN), plan(*PLANETEN[:2], {**PLANETEN[2], "lauf": "steht"})
    assert frei["Sonnenrad"]["w"] * frei["Planetenräder"]["w"] < 0 < frei["Planetenräder"]["w"] * frei["Hohlrad"]["w"]  # innen verzahnt: gleiche Richtung
    assert fest["Hohlrad"] is None and fest["Planetenräder"]["je"] and fest["Planetenräder"]["wb"] == pytest.approx(18 / 66, abs=1e-5)


@pytest.mark.parametrize(("teile", "laeuft"), [
    ([rund("Innenring", [0, 0, -4], [0, 0, 4], 10, innen=7), {"art": "kugel", "punkte": [[13, 0, 0]], "r": 3, "mal": 9, "um": [[0, 0, 0], [0, 0, 1]], "text": "Kugeln"}, rund("Aussenring", [0, 0, -4], [0, 0, 4], 19, innen=16)], {"Innenring": 1, "Kugeln": 0.4}),
    ([rund("Turm", [0, -60, 0], [0, 0, 0], 3), {"art": "kugel", "punkte": [[0, 0, 5]], "r": 3, "text": "Nabe"}, {"art": "platte", "punkte": [[-1.5, 2, 5], [1.5, 2, 5], [0, 32, 5]], "mal": 3, "um": [[0, 0, 0], [0, 0, 10]], "text": "Rotorblätter"}], {"Nabe": 1, "Rotorblätter": 1}),
    ([{"art": "kugel", "punkte": [[0, 0, 0]], "r": 8, "text": "C"}, {"art": "kugel", "punkte": [[13, 13, 13]], "r": 5, "text": "H"}, rund("Bindung", [0, 0, 0], [13, 13, 13], 1.4)], {}),
    ([{"art": "quader", "punkte": [[-50, -3, -28], [50, 0, 28]], "text": "Boden"}, rund("Rundkolben", [0, 0, 0], [0, 9, 0], 5), {"art": "rohr", "punkte": [[0, 9, 0], [3, 12, 0], [9, 12, 0]], "r": 1, "text": "Griff"}], {}),
    ([{"art": "kugel", "punkte": [[0, 0, 0]], "r": 9, "text": "Sonne"}, {"art": "kugel", "punkte": [[20, 0, 0]], "r": 2, "text": "Erde"}, {"art": "kugel", "punkte": [[24, 0, 0]], "r": 0.6, "text": "Mond"}, {"art": "kugel", "punkte": [[40, 0, 0]], "r": 5, "text": "Jupiter"}], {"Erde": 1, "Mond": 1, "Jupiter": 0.35355339}),
])
def test_ohne_angabe_weiss_das_programm_was_sich_dreht(teile, laeuft):
    assert {n: q["w"] for n, q in plan(*teile).items() if q} == pytest.approx(laeuft)


def test_was_claude_sagt_gilt():
    p = plan({**WELLE, "tempo": 2}, {**FAN, "lauf": "steht"}, {**TURBINE, "text": "Rad", "tempo": -3}, {"art": "kugel", "punkte": [[0, 40, 0]], "r": 3, "text": "Satellit", "lauf": "dreht", "um": [[0, 0, 0], [0, 0, 1]], "tempo": 0.5},
             {"art": "quader", "punkte": [[60, 0, 0], [70, 5, 5]], "text": "Schlitten", "lauf": "pendelt"}, rund("Fass", [80, 0, 0], [80, 20, 0], 4, lauf="fliesst", tempo=-1))
    assert p["Fan"] is None and [p[n]["w"] for n in ("Welle", "Rad", "Satellit")] == pytest.approx([2 / 3, -1, 0.5 / 3], abs=1e-5)  # ein Verhältnis: Das Schnellste braucht 6 Sekunden je Runde
    assert p["Satellit"]["folgt"] and p["Fass"]["fliesst"] == -1 and p["Schlitten"]["hin"]


def test_claudes_planeten_ziehen_ihre_gezeichnete_bahn_nicht_mit():
    """So schrieb es Haiku: Bahnen als Ringe, die Planeten mit lauf und um."""
    bahn, erde = {"art": "ring", "punkte": [[0, 0, 0], [0, 1, 0]], "r": 38, "text": "Bahn Erde"}, {"art": "kugel", "punkte": [[38, 0, 0]], "r": 3, "text": "Erde", "lauf": "dreht", "um": [[0, 0, 0], [0, 1, 0]], "tempo": 2}
    p = plan({"art": "kugel", "punkte": [[0, 0, 0]], "r": 10, "text": "Sonne"}, bahn, erde, {"art": "ring", "punkte": [[38, 0, 0], [38, 1, 0]], "r": 5, "text": "Ring darum"})
    assert p["Bahn Erde"] is None and p["Erde"]["w"] == 1 and p["Ring darum"]["mit"] == 2


def test_eine_umlaufbahn_ist_duenn_und_ihr_planet_kreist_darauf():
    f = modell({"art": "kugel", "punkte": [[0, 0, 0]], "r": 10, "text": "Kern"}, {"art": "ring", "punkte": [[0, 0, 0], [0, 1, 0]], "r": 30, "dicke": 0.2, "text": "Schale"}, {"art": "ring", "punkte": [[0, 0, 0], [0, 1, 0]], "r": 40, "text": "Bahn"}, {"art": "ring", "punkte": [[90, 0, 0]], "r": 9, "text": "Reif"},
               {"art": "kugel", "punkte": [[30, 0, 0]], "r": 2, "mal": 4, "um": [[0, 0, 0], [0, 1, 0]], "text": "Elektronen"})
    assert [t.get("r2") for t in f["teile"]] == [None, pytest.approx(0.12), pytest.approx(0.4), None, None] and [bool(p) for p in motion.make_plan(f["teile"])] == [False, False, False, False, True]


def test_im_rohr_wandert_es_und_in_beide_richtungen_nichts_festes():
    p = plan({"art": "quader", "punkte": [[-40, 0, 0], [-30, 9, 9]], "text": "Haus"}, {"art": "quader", "punkte": [[30, 0, 0], [40, 9, 9]], "text": "Pumpwerk"}, {"art": "rohr", "r": 1, "von": "Haus", "nach": "Pumpwerk"}, {"art": "rohr", "punkte": [[0, 20, 0], [9, 20, 0]], "r": 1, "text": "Haltegriff"})
    assert p[""] == {"fliesst": 1.0, "zug": 2} and p["Haltegriff"] is p["Haus"] is None


ZWEI = [rund("Kurbelwelle", [0, 0, -18], [0, 0, 18], 2.5), rund("Wange hinten", [0, 0, -5], [0, 0, -2], 9), rund("Wange vorne", [0, 0, 2], [0, 0, 5], 9), *MOTOR[2:]]
OHNE = [ZWEI[0], MOTOR[2], rund("Pleuel", [0, 6, 0], [0, 26, 0], 1.4), rund("Kolben", [0, 20, 0], [0, 30, 0], 8.3), rund("Zylinder", [0, 20, 0], [0, 34, 0], 10, innen=8.2, glas=True)]
SCHEIBE = [rund("Kurbelwelle", [-18, 0, 0], [18, 0, 0], 2), rund("Kurbelwange", [-1, 0, 0], [1, 0, 0], 10), rund("Kurbelzapfen", [-1, 7, 0], [1, 7, 0], 1.5), rund("Pleuel", [0, 7, 0], [0, 27, 0], 1.2), rund("Kolben", [0, 24, 0], [0, 32, 0], 7), rund("Zylinder", [0, 22, 0], [0, 40, 0], 9, innen=7.2)]


GLAS = rund("Zylinder", [0, 0, 0], [0, 45, 0], 14, innen=12, glas=True)
ECHT = {  # so schrieben es Opus und Sonnet am 23.12. auf "Zeig mir in 3D, wie ein Kolbenmotor aufgebaut ist, und lass ihn laufen": der Pleuel eine Linie, die Welle gerade
    "1": [GLAS, rund("Kolben", [0, 22, 0], [0, 32, 0], 11.5, lauf="pendelt"), {"art": "linie", "punkte": [[0, 26, 0], [6, -20, 0]], "dicke": 3, "text": "Pleuelstange"}, rund("Kurbelwelle", [0, -20, -12], [0, -20, 12], 10, lauf="dreht"),
          {"art": "kugel", "punkte": [[-4, 47, 0]], "r": 2, "text": "Einlassventil"}, rund("Zündkerze", [0, 45, 0], [0, 52, 0], 1.5)],
    "2": [{**GLAS, "r": 15}, rund("Kolben", [0, 16, 0], [0, 26, 0], 11.5, lauf="pendelt"), {"art": "linie", "punkte": [[0, 18, 0], [0, -20, 0]], "lauf": "pendelt", "text": "Pleuel"}, rund("Kurbelwelle", [-25, -25, 0], [25, -25, 0], 4, lauf="dreht"),
          {"art": "ring", "punkte": [[25, -25, 0], [40, -25, 0]], "r": 14, "r2": 3, "lauf": "dreht", "text": "Schwungrad"}, {"art": "quader", "punkte": [[-8, 45, -8], [8, 52, 8]], "text": "Zylinderkopf mit Ventilen"}],
    "3": [{**GLAS, "r": 12, "innen": 11}, rund("Kolben", [0, 15, 0], [0, 25, 0], 10.8, lauf="pendelt"), rund("Zylinderkopf", [0, 45, 0], [0, 48, 0], 13), {"art": "linie", "punkte": [[0, 18, 0], [0, -20, 0]], "dicke": 3, "lauf": "pendelt", "text": "Pleuel"},
          rund("Kurbelwelle", [0, -25, -12], [0, -25, 12], 3, lauf="dreht"), rund("Schwungrad", [0, -25, 10], [0, -25, 13], 12, lauf="dreht")],
    "4": [{"art": "zylinder", "punkte": [[0, 0, 0], [0, 45, 0]], "r": 16, "glas": True, "text": "Zylinder"}, rund("Kolben", [0, 18, 0], [0, 28, 0], 15, lauf="pendelt"), {"art": "linie", "punkte": [[0, 18, 0], [0, -20, 0]], "lauf": "pendelt", "text": "Pleuel"},
          rund("Kurbelwelle", [0, -30, -20], [0, -30, 20], 4, lauf="dreht"), rund("Schwungrad", [0, -30, -16], [0, -30, -12], 12, lauf="dreht")]}


def zusammenstoesse(f) -> set:
    """Eine ganze Runde lang: Womit steckt der Pleuel oder der Kolben irgendwo ineinander? Was sich um die Kurbelachse dreht, sieht für sie immer gleich aus."""
    teile = {t["text"]: t for t in f["teile"]}
    p = dict(zip(teile, motion.make_plan(f["teile"])))
    stuecke = {n: [t] for n, t in teile.items()}
    for n, t in teile.items():  # unterbrochen: nur, wo Stoff ist
        if t["art"] == "drehkoerper":
            ort = lambda s, t=t: [x + (y - x) * s for x, y in zip(*t["punkte"])]  # noqa: E731
            stuecke[n] = [body(rund("", ort(x), ort(y), r)) for (x, r), (y, q) in zip(t["profil"], t["profil"][1:]) if r > 0 and q > 0 and y > x]
    dinge = {n: [d for d in motion._Plan(l, {}).things.values()] for n, l in stuecke.items()}
    luft = lambda n, q: min(d.nearest(q)[0] for d in dinge[n])  # noqa: E731
    d, _, a, b = p["Kolben"]["schub"]
    pleuel = next(n for n, q in p.items() if q and "stab" in q)
    um, u = p["Kurbelwelle"]["um"]
    rho, k, aus = teile[pleuel]["r"], teile["Kolben"], set()
    fest = [n for n in teile if n not in (pleuel, "Kolben", "Kurbelzapfen")]
    for n in range(72):
        w = n * math.pi / 36
        q = [x - y for x, y in zip(a, um)]
        laengs = sum(x * y for x, y in zip(q, u))
        neben = [q[1] * u[2] - q[2] * u[1], q[2] * u[0] - q[0] * u[2], q[0] * u[1] - q[1] * u[0]]
        za = [um[i] + u[i] * laengs + (q[i] - u[i] * laengs) * math.cos(w) - neben[i] * math.sin(w) for i in range(3)]
        weg = [x - y for x, y in zip(b, za)]
        m = sum(x * y for x, y in zip(weg, d))
        s = math.sqrt(m * m - sum(x * x for x in weg) + math.dist(a, b) ** 2) - m if sum(x * y for x, y in zip([x - y for x, y in zip(b, a)], d)) > 0 else 0
        zb = [x + s * y for x, y in zip(b, d)]
        for name in fest:
            if min(luft(name, [x + (y - x) * i / 30 for x, y in zip(za, zb)]) for i in range(31)) < 0.98 * rho:
                aus.add(("Pleuel", name))
            if name != "Zylinder" and any(luft(name, [e[i] + s * d[i] + r * k["r"] * u[i] for i in range(3)]) < 0 for e in k["punkte"] for r in (-1, -0.5, 0, 0.5, 1)):
                aus.add(("Kolben", name))
    return aus


@pytest.mark.parametrize("teile", [MOTOR, ZWEI, OHNE, SCHEIBE], ids=["eine Wange", "zwei Wangen", "keine Wange", "Scheibe in der Mitte"])
def test_im_kurbeltrieb_faehrt_nichts_durcheinander_hindurch(teile):
    """Im Film vom 23.12. ging die Welle gerade durch: Der Pleuel fuhr unten mitten durch sie."""
    f = modell(*teile)
    assert zusammenstoesse(f) == set()
    roh = {"teile": [body(t) for t in teile]}
    assert ("Pleuel", "Kurbelwelle") in zusammenstoesse(roh)
    t = {x["text"]: x for x in f["teile"]}
    if teile is MOTOR:
        assert max(p[2] for p in t["Kurbelwelle"]["punkte"]) == pytest.approx(-3) and t["Kurbelwelle"]["art"] == "zylinder"  # sie endet in ihrer Wange
    else:
        assert t["Kurbelwelle"]["art"] == "drehkoerper" and [r for _, r in t["Kurbelwelle"]["profil"]].count(0.0) == 2  # in der Mitte unterbrochen


@pytest.mark.parametrize("nr", ECHT)
def test_eine_gerade_kurbelwelle_bekommt_ihre_kroepfung(nr):
    f = modell(*ECHT[nr])
    t, p = {x["text"]: x for x in f["teile"]}, {x["text"]: q for x, q in zip(f["teile"], motion.make_plan(f["teile"]))}
    pleuel = next(n for n in t if n.startswith("Pleuel"))
    assert len(f["teile"]) == len(ECHT[nr])  # die Nummern der Teile bleiben
    assert t[pleuel]["art"] == "zylinder" and "stab" in p[pleuel] and "schub" in p["Kolben"] and len(t["Kurbelwelle"]["zapfen"]) == 1 and zusammenstoesse(f) == set()
    achse, (d, _, a, b) = p["Kurbelwelle"]["um"], p["Kolben"]["schub"]
    arm = math.dist(a, [x if u else y for x, y, u in zip(a, achse[0], achse[1])])
    assert 0.6 * t["Kolben"]["r"] < arm < t["Kolben"]["r"] and math.dist(a, b) > 2.3 * arm  # ein Hub, wie ihn ein Motor hat
    hoch = lambda s: b[1] + s  # noqa: E731
    oben, unten = achse[0][1] + arm + math.dist(a, b), achse[0][1] - arm + math.dist(a, b)
    halb = abs(t["Kolben"]["punkte"][0][1] - t["Kolben"]["punkte"][1][1]) / 2
    assert oben + halb < 45 and unten + halb > 0 and unten - 1e-6 <= hoch(0) <= oben + 1e-6  # der Kolben bleibt im Zylinder
    assert [round(v, 1) for v in t["Kolben"]["punkte"][0]] == [round(v, 1) for v in ECHT[nr][1]["punkte"][0]]  # im ruhenden Bild steht er, wo Claude ihn hinstellte


def test_wo_schon_eine_kroepfung_ist_oder_keine_hingehoert_bleibt_es():
    assert all("zapfen" not in t for teile in (MOTOR, ZWEI, OHNE, SCHEIBE, [WELLE, FAN]) for t in modell(*teile)["teile"])
    daneben = modell(rund("Kolben", [0, 20, 0], [0, 30, 0], 8), rund("Pleuel", [0, 0, 0], [0, 20, 0], 1), rund("Welle", [40, -10, -9], [40, -10, 9], 2))["teile"]
    assert "zapfen" not in daneben[2] and daneben[0]["punkte"] == [[0, 20, 0], [0, 30, 0]]


@mit_node
def test_der_zapfen_gehoert_zur_welle_auf_der_buehne():
    f = modell(*ECHT["2"])
    ecken = auf_der_buehne(f, "Math.max(...o.allParts[3].mesh.points.map(p => Math.hypot(p[1] + 25, p[2])))")
    nur = [z for z in f["teile"][3]["zapfen"]][0]
    assert ecken == pytest.approx(max(r for _, r in f["teile"][3]["profil"]), rel=0.02) and math.dist(nur["punkte"][0], nur["punkte"][1]) > 4


def test_das_dritte_rad_im_kreis_klemmt_nicht():
    """So zeichnete Haiku drei Zahnräder: Jedes griff in jedes, das kann sich nicht drehen."""
    f = modell(rad("A", -20, 20, 20), rad("B", 20, 20, 20), rad("C", 0, 20, 20, y=34.6), rund("Welle C", [0, 34.6, -9], [0, 34.6, 9], 4))
    a, b, c, welle = f["teile"]
    assert math.dist(c["punkte"][0], a["punkte"][0]) == pytest.approx(c["r"] + a["r"], abs=0.01) and math.dist(c["punkte"][0], b["punkte"][0]) > c["r"] + b["r"] + 4 and welle["punkte"][0][:2] == c["punkte"][0][:2]
    assert [round(p["w"], 3) for p in motion.make_plan(f["teile"])] == [1, -1, -1, -1]


def test_was_nur_wenig_nicht_passt_wird_passend():
    a, b, fan, huelle = modell(rad("A", 0, 10, 20), rad("B", 28, 20, 40), {**FAN, "punkte": [[60, 90, 0], [66, 90, 0]], "r2": 25.5}, rund("Gehäuse", [55, 90, 0], [80, 90, 0], 27, innen=25))["teile"]
    assert a["r"] + b["r"] == pytest.approx(28) and 22 < fan["r2"] < 25 and huelle["innen"] == 25
    assert modell({**FAN, "r2": 40}, rund("Nabengehäuse", [-50, 0, 0], [0, 0, 0], 12, innen=11))["teile"][0]["r2"] == 40  # das ist Absicht


def test_die_welle_eines_rads_endet_vor_den_zaehnen_des_anderen():
    a, b, welle = modell(rad("A", 0, 20, 24), {**rad("B", 24, 16, 24), "punkte": [[24, 0, 5], [24, 0, 11]]}, rund("Abtriebswelle", [24, 0, -5], [24, 0, 26], 3))["teile"]
    assert [p[2] for p in welle["punkte"]] == [4, 26]


def test_ohne_pleuel_kostet_es_nichts():
    f = [body(t) for t in (WELLE, FAN, KAMMER, TURBINE) for _ in range(20)]
    beginn = time.process_time()
    for _ in range(50):
        motion.fit_together(f)
    assert (time.process_time() - beginn) / 50 < 0.02 and f == [body(t) for t in (WELLE, FAN, KAMMER, TURBINE) for _ in range(20)]


def test_der_plan_kostet_fast_nichts_und_scheitert_nie():
    viele = [{**rad(f"Rad {n}", 30 * (n % 10), 14, 28, y=30 * (n // 10))} for n in range(45)] + [rund(f"Welle {n}", [30 * (n % 10), 30 * (n // 10), -9], [30 * (n % 10), 30 * (n // 10), 9], 3) for n in range(45)]
    f = modell(*viele)
    beginn = time.process_time()
    p = motion.make_plan(f["teile"])
    assert time.process_time() - beginn < 1.0 and all(p) and len(p) == 90
    assert motion.make_plan([{"art": "zylinder"}, {}]) == [None, None]


# -- Dieselbe Rechnung auf der Bühne ----------------------------------------------------------------------------------------------------------
def auf_der_buehne(f, ausdruck):
    return rechne(f"(o => {{ o.setMotion({json.dumps(motion.make_plan(f['teile']))}); return {ausdruck}; }})(new Model({json.dumps(f)}))")


@mit_node
@pytest.mark.parametrize("teile", [[rad("A", 0, 10, 20), rad("B", 30, 20, 40)], [rad("A", 0, 10, 20, winkel=7), rad("B", 18, 8, 16, y=24)], PLANETEN, [*PLANETEN[:2], {**PLANETEN[2], "lauf": "steht"}]])
def test_zahn_trifft_immer_auf_luecke(teile):
    """Kein Zahn steckt je in einem anderen Rad: Gemessen wird, wie tief eine Spitze in den Umriss des anderen reicht."""
    f = modell(*teile)
    tief = auf_der_buehne(f, """(() => { const spitzen = (t, k) => { const n = t.motion.je ? t.motion.je.length : 1, m = t.mesh.points.length / n; return t.mesh.points.slice(k * m, (k + 1) * m).map(p => applyPose(o.poseOf(t, k), p)); };
      const radius = (t, k, q) => { const L = o.poseOf(t, k), [p, u] = t.motion ? t.motion.je ? t.motion.je[k] : t.motion.um : [t.spec.punkte[0], [0, 0, 1]], mitte = applyPose(L, p); return Math.hypot(q[0] - mitte[0], q[1] - mitte[1]); };
      let schlimm = 0; const im = (q, ecken) => { let drin = false; for (let i = 0, j = ecken.length - 1; i < ecken.length; j = i++) { const [a, b] = [ecken[i], ecken[j]]; if ((a[1] > q[1]) !== (b[1] > q[1]) && q[0] < (b[0] - a[0]) * (q[1] - a[1]) / (b[1] - a[1]) + a[0]) drin = !drin; } return drin; };
      for (let w = 0; w < 24; w++) { const ph = {}; for (const t of o.allParts) if (t.motion) ph[t.motion.zug] = w * .13; o.setPhase(ph);
        const zuege = o.allParts.filter(t => !(t.spec.r2 > t.spec.r)).flatMap(t => Array.from({ length: t.motion && t.motion.je ? t.motion.je.length : 1 }, (_, k) => { const s = spitzen(t, k), n = t.spec.anzahl, e = []; const [p] = t.motion.je ? t.motion.je[k] : t.motion.um, mitte = applyPose(o.poseOf(t, k), p);
          const aussen = s.filter(q => Math.abs(q[2] - s[0][2]) < 1e-6 && Math.hypot(q[0] - mitte[0], q[1] - mitte[1]) > t.spec.r * .7).map(q => [Math.atan2(q[1] - mitte[1], q[0] - mitte[0]), q]).sort((a, b) => a[0] - b[0]).map(x => x[1]); return { aussen, mitte, r: t.spec.r, n }; }));
        for (const a of zuege) for (const b of zuege) if (a !== b) for (const q of a.aussen) if (im(q, b.aussen)) schlimm = Math.max(schlimm, (b.r + 2 * b.r / b.n - Math.hypot(q[0] - b.mitte[0], q[1] - b.mitte[1])) / (2 * b.r / b.n)); }
      return schlimm; })()""")
    print(tief)
    assert tief < 0.75  # in Zahnhöhen (Modul); auf Zahn stünden sie rund zwei ineinander


@mit_node
def test_der_pleuel_bleibt_gleich_lang_und_an_beiden_enden_dran():
    f = modell(*MOTOR)
    werte = auf_der_buehne(f, """Array.from({ length: 24 }, (_, n) => { o.setPhase({ 0: n / 24 * Math.PI * 2 }); const [zapfen, pleuel, kolben] = [2, 3, 4].map(i => o.poseOf(o.allParts[i])), a = [0, 6, 0], b = [0, 30, 0];
      return [Vec.length(Vec.subtract(applyPose(pleuel, a), applyPose(zapfen, a))), Vec.length(Vec.subtract(applyPose(pleuel, b), applyPose(kolben, b))), applyPose(kolben, b)[1], applyPose(kolben, b)[0]]; })""")
    assert max(w[0] for w in werte) < 1e-6 and max(w[1] for w in werte) < 1e-6 and max(abs(w[3]) for w in werte) < 1e-9
    assert max(w[2] for w in werte) == pytest.approx(30) and min(w[2] for w in werte) == pytest.approx(18)  # so weit wie zweimal der Kurbelarm


@mit_node
def test_schilder_an_raedern_stehen_still_und_fahren_nur_mit_dem_kolben_mit():
    f = modell(*MOTOR, FAN)
    bewegt = auf_der_buehne(f, """o.allParts.map(t => { t.labelPoint = t.center; const orte = [0, .7, 1.9, 3].map(w => { o.setPhase({ 0: w, 6: w }); return o.pointedAt(t); }); return Math.max(...orte.map(p => Vec.length(Vec.subtract(p, orte[0])))); })""")
    assert dict(zip([t["text"] for t in f["teile"]], [b > 0.01 for b in bewegt])) == {"Kurbelwelle": False, "Kurbelwange": False, "Kurbelzapfen": True, "Pleuel": True, "Kolben": True, "Zylinder": False, "Fan": False}


@mit_node
def test_was_mehr_platz_braucht_wird_kleiner_und_der_rest_bleibt():
    welle = auf_der_buehne(modell(WELLE, FAN), "o.spaceWhileRunning()")
    planeten = auf_der_buehne(modell({"art": "kugel", "punkte": [[0, 0, 0]], "r": 9, "text": "Sonne"}, {"art": "kugel", "punkte": [[60, 0, 0]], "r": 3, "text": "Erde"}), "o.spaceWhileRunning()")
    assert welle == [1, [0, 0, 0]] and 0.3 < planeten[0] < 0.8


@mit_node
@pytest.mark.parametrize("mass", [200, 0.001])
def test_auch_riesige_und_winzige_modelle_laufen_um_ihre_achse(mass):
    gross = lambda t: {**t, "punkte": [[v * mass for v in p] for p in t["punkte"]], **{k: t[k] * mass for k in ("r", "innen") if k in t}}  # noqa: E731
    f = modell(*map(gross, MOTOR))
    weg, radius = auf_der_buehne(f, "[(o.setPhase({ 0: 2 }), Vec.length(Vec.subtract(applyPose(o.poseOf(o.allParts[4]), o.allParts[4].center), o.allParts[4].center))), o.radius]")
    normal, r0 = auf_der_buehne(modell(*MOTOR), "[(o.setPhase({ 0: 2 }), Vec.length(Vec.subtract(applyPose(o.poseOf(o.allParts[4]), o.allParts[4].center), o.allParts[4].center))), o.radius]")
    assert weg / radius == pytest.approx(normal / r0, rel=1e-3) and normal > 3


@mit_node
def test_es_laeuft_nie_scheinbar_rueckwaerts():
    """Ab einer halben Zahnteilung je Bild sähe es aus, als drehte sich das Rad zurück."""
    fein, grob = (auf_der_buehne(modell({**FAN, "anzahl": n}), "o.maxStep(0)") for n in (48, 4))
    assert fein * 48 / (2 * math.pi) < 0.5 and grob == 0.5


@mit_node
def test_ein_bild_mit_neunzig_teilen_rechnet_schnell():
    """Ohne Zeichnen: So viel Zeit nimmt die Bühne je Bild. Für 30 Bilder je Sekunde bleiben 33 ms."""
    teile = [rad(f"Rad {n}", 30 * (n % 10), 14, 28, y=30 * (n // 10)) for n in range(45)] + [rund(f"Welle {n}", [30 * (n % 10), 30 * (n // 10), -9], [30 * (n % 10), 30 * (n // 10), 9], 3) for n in range(45)]
    f = modell(*teile, schnitt="viertel")
    assert len(f["teile"]) == 90
    ms = auf_der_buehne(f, """(() => { globalThis.document = { documentElement: { dataset: {} } }; const nichts = () => 0, gl = new Proxy({}, { get: (_, k) => k === 'bufferData' ? nichts : typeof k === 'string' && k[0] === k[0].toUpperCase() ? 1 : nichts });
      const P = { program: 0, uniforms: new Proxy({}, { get: () => 1 }) }, M = { gl, body: P, caps: P, light: P, quad: 0, width: 9999, height: 9999, layers: [{}, {}], canvas: {} }; o.lineWidth = 1; o.markOpacity = 1;
      const bild = w => { o.setPhase(Object.fromEntries(o.allParts.map(t => [t.motion.zug, w]))); o.draw(M, 1600, 900, .3); for (const t of o.parts) { t.labelPoint ??= t.center; o.project(o.pointedAt(t), .3); } };
      for (let i = 0; i < 40; i++) bild(i * .01); const ab = process.cpuUsage(); for (let i = 0; i < 100; i++) bild(i * .02); const z = process.cpuUsage(ab); return (z.user + z.system) / 1000 / 100; })()""")
    print(f"{ms:.2f} ms je Bild")
    assert ms < 15


# -- Vom Satz bis zur Bühne -------------------------------------------------------------------------------------------------------------------
def an_der_tafel(bau, form=None):  # noqa: F811
    d = bau()
    d.tools.new_image()
    d.tools._w_zeichne([copy.deepcopy(form or TRIEBWERK)])
    d.tools.stage.post.clear()
    return d


def lauf(d):
    return [p["aendern"]["lauf"] for p in d.tools.stage.post if p["art"] == "raum" and "lauf" in p.get("aendern", {})]


@pytest.mark.parametrize("satz", ["Lass es laufen", "Schalt es ein", "Lass die Turbine drehen", "Let it run", "Turn it on", "Lass das Triebwerk laufen", "kannst Du sie bitte ausführen?", "Morph, lass es laufen", "Starte die Turbine", "Lass die Brennkammer drehen", "Zeig mir, wie es sich dreht",
                                  "Kannst du das laufen lassen?", "Lass es bitte mal laufen", "Setz es in Bewegung"])
def test_es_laeuft_sofort_und_ohne_claude(bau, satz):  # noqa: F811
    d = an_der_tafel(bau)
    d.take_sentence(satz, True)
    fertig(d)
    assert d.claude.auftraege == [] and len(lauf(d)) == 1 and lauf(d)[0]["an"] and len(lauf(d)[0]["plan"]) == 4
    assert bool(lauf(d)[0]["plan"][2]) is ("Brennkammer" in satz)  # von selbst dreht sie sich nicht, auf seinen Wunsch schon


@pytest.mark.parametrize("satz", ["Lass die Musik laufen", "Starte Spotify", "Mach das Licht an", "Schneller", "Halt es an"])
def test_anderes_meint_nicht_das_modell(bau, satz):  # noqa: F811
    d = an_der_tafel(bau)
    d.take_sentence(satz, True)
    fertig(d)
    assert lauf(d) == [] and d.claude.auftraege == ([satz] if satz not in ("Starte Spotify", "Schneller") else [])  # die zwei sind selbst feste Befehle


def test_ein_modell_ohne_bewegung_geht_an_claude(bau):  # noqa: F811
    d = an_der_tafel(bau, {"form": "modell", "text": "Haus", "teile": [{"art": "quader", "punkte": [[0, 0, 0], [9, 9, 9]], "text": "Wand"}, {"art": "quader", "punkte": [[0, 9, 0], [9, 12, 9]], "text": "Dach"}]})
    d.take_sentence("Lass es laufen", True)
    fertig(d)
    assert lauf(d) == [] and d.claude.auftraege == ["Lass es laufen"] and d.tools.has_model()


@pytest.mark.parametrize("satz", ["Lass das Wasser fliessen", "Let the water flow", "Lass den Kanal fliessen", "Lass es laufen"])
def test_im_abwassersystem_fliesst_es(bau, satz):  # noqa: F811
    haus, werk = ({"art": "quader", "punkte": [[x, 0, 0], [x + 10, 9, 9]], "text": n} for x, n in ((-40, "Haus"), (30, "Pumpwerk")))
    d = an_der_tafel(bau, {"form": "modell", "text": "Abwassersystem", "teile": [haus, werk, {"art": "rohr", "r": 1, "von": "Haus", "nach": "Pumpwerk", "text": "Hauskanal"}, {"art": "rohr", "punkte": [[40, 5, 5], [60, 5, 5]], "r": 1, "text": "Ablauf"}]})
    d.take_sentence(satz, True)
    fertig(d)
    assert d.claude.auftraege == [] and [bool(p) for p in lauf(d)[0]["plan"]] == [False, False, True, True] and lauf(d)[0].get("nur") == ({"Lass den Kanal fliessen": [2], "Lass es laufen": None}.get(satz, [2, 3]))


def test_schneller_langsamer_anhalten(bau):  # noqa: F811
    d = an_der_tafel(bau)
    for s in ("Lass es laufen", "Schneller", "Viel schneller", "Langsamer", "Lass es normal schnell laufen", "Halt es an"):
        d.take_sentence(s, True)
    assert [x.get("tempo") for x in lauf(d)] == [1.0, 1.6, 4.0, 2.5, 1.0, None] and lauf(d)[-1] == {"an": False} and d.claude.auftraege == []
    d.take_sentence("Halt es an", True)  # es steht schon
    fertig(d)
    assert d.claude.auftraege == ["Halt es an"]


@pytest.mark.parametrize("satz", ["Anhalten", "Stopp"])
def test_der_notstopp_haelt_auch_das_modell_an(bau, satz):  # noqa: F811
    d = an_der_tafel(bau)
    d.take_sentence("Lass es laufen", True)
    d.take_sentence(satz, True)
    assert d.stop.is_set() and lauf(d)[-1] == {"an": False} and not motion.is_running(da(d.tools)["werk"])
    vorher = len(lauf(d))
    d.emergency_stop()
    assert len(lauf(d)) == vorher


def test_schneller_gilt_claude_solange_er_arbeitet_und_das_modell_schon_lange_laeuft(bau):  # noqa: F811
    d = an_der_tafel(bau)
    d.take_sentence("Lass es laufen", True)
    for z in d.tools.drawings:
        z[2].get("lauf", {}).update(ab=time.monotonic() - 30)
    d.is_busy = lambda: True
    assert motion.command_for(d, understand("Schneller"), "Schneller").kind == "frei"
    d.is_busy = lambda: False
    assert motion.command_for(d, understand("Schneller"), "Schneller").kind == "raum"


def test_dreh_es_dreht_weiter_das_ganze(bau):  # noqa: F811
    d = an_der_tafel(bau)
    d.take_sentence("Dreh es", True)
    d.take_sentence("Langsamer", True)
    assert lauf(d) == [] and [p.get("tempo") for p in d.tools.stage.post if p.get("drehe")] == [None, 0.62]


def test_wird_es_beim_laufen_rot_oder_mehr_passt_der_plan(bau):  # noqa: F811
    d = an_der_tafel(bau)
    d.take_sentence("Lass es laufen", True)
    d.take_sentence("Mach den Fan rot", True)
    rot = d.tools.stage.post[-1]["aendern"]
    assert [t.get("farbe") for t in rot["teile"]] == [None, "rot", None, None] and rot["lauf"]["an"] is None and len(rot["lauf"]["plan"]) == 4  # None: Es läuft einfach weiter
    d.tools._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "teile": [{**TURBINE, "text": "Zweite Turbine", "punkte": [[28, 0, 0], [31, 0, 0]]}]}])
    mehr = d.tools.stage.post[-1]["aendern"]
    assert len(mehr["teile"]) == len(mehr["lauf"]["plan"]) == 5 and mehr["lauf"]["plan"][4]["w"] == 1


def test_sagt_claude_wie_es_sich_bewegt_laeuft_es_gleich():
    w = tor()
    w._w_zeichne([{**TRIEBWERK, "teile": [WELLE, {**KAMMER, "lauf": "dreht"}]}])
    form = next(p for p in w.stage.post if p["art"] == "zeichne")["formen"][-1]
    assert form["lauf"]["an"] and form["lauf"]["plan"][1]["w"] == 1
    w.stage.post.clear()
    w.wipe_everything()
    w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk"}])  # wieder geholt: Es steht, bis jemand etwas sagt
    assert "lauf" not in next(p for p in w.stage.post if p["art"] == "zeichne")["formen"][-1]
    w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "teile": [{"art": "zylinder", "text": "Brennkammer", "lauf": "pendelt"}]}])
    assert w.stage.post[-1]["aendern"]["lauf"]["an"] and w.stage.post[-1]["aendern"]["lauf"]["plan"][1]["hin"]


@pytest.mark.parametrize(("satz", "laeuft"), [("Zeig mir in 3D, wie ein Triebwerk aufgebaut ist.", False), ("Zeig mir den Blutkreislauf", False), ("Zeichne ein Triebwerk, das läuft", True), ("Wie funktioniert ein Triebwerk?", True), ("Draw an engine that is running", True)])
def test_es_laeuft_nur_von_selbst_wenn_er_das_wollte(satz, laeuft):
    """Haiku schrieb lauf auch, als nur nach dem Aufbau gefragt war."""
    w = tor()
    w.said.append(satz)
    w._w_zeichne([{**TRIEBWERK, "teile": [WELLE, {**FAN, "lauf": "dreht"}]}])
    assert ("lauf" in next(p for p in w.stage.post if p["art"] == "zeichne")["formen"][-1]) is laeuft is motion.is_running(da(w)["werk"])


def test_claude_kennt_lauf_und_der_prompt_bleibt_kurz():
    from morph.tools.tool_list import _SHAPE, BOARD_TEXT
    felder = _SHAPE["properties"]["teile"]["items"]["properties"]
    assert felder["lauf"]["enum"] == list(motion.KINDS) and "tempo" in felder and BOARD_TEXT.count("lauf bei Teilen") == 1


def test_die_buehne_ruht_wieder_und_springt_nicht():
    assert "const RUN_MS = 60000" in JS and motion.RUN_S == 60  # beide zählen gleich lang
    assert "document.body.classList.contains('foto')" in JS and "if (coarseness > 0.6) coarseness *= 0.75;" in JS and "else if (coarseness < 1) { coarseness = 1; isRestless = true; }" in JS
    assert "isUncut = part => part.isWhole || (!!part.motion && !!part.motion.fliesst)" in JS  # aufgeschnitten sieht man weiter, wie es fliesst
    assert "fwidth" in JS and "model.pointedAt(label.part)" in JS
    assert "trains.every(train => train.targetSpeed) ? trains[0]" in JS  # wächst ein laufendes Modell, läuft auch mit, was dazukommt


def test_ein_feld_zu_viel_an_einem_modellteil_kostet_keine_runde():
    """Haiku schrieb in 2 von 7 Aufrufen `symbol` in Modellteile."""
    from morph.tools.errors import WrongInput
    from morph.tools.tool_list import OWN_SCHEMAS
    from morph.tools.validation import check_schema
    body = {"art": "kugel", "punkte": [[0, 0, 0]], "r": 1, "symbol": "sonne"}
    daten = {"formen": [{"form": "modell", "text": "Sonne", "teile": [body]}]}
    check_schema(daten, OWN_SCHEMAS["zeichne"])
    assert "symbol" not in body and body["r"] == 1
    with pytest.raises(WrongInput):  # überall sonst gilt es weiter als Fehler
        check_schema({**daten, "quatsch": 1}, OWN_SCHEMAS["zeichne"])


def test_was_modelle_wirklich_schreiben_kostet_keine_runde():
    """Aus echten Aufrufen vom 23.12.: Opus nennt eine vorlage, die es nicht gibt, Haiku gibt einen titel und nennt die Teile name statt text."""
    from morph.tools.tool_list import OWN_SCHEMAS
    from morph.tools.validation import check_schema, title_as_shape
    teile = [{"art": "kugel", "punkte": [[k * 10, 0, 0]], "r": 2, "name": f"Teil {k}"} for k in range(3)]
    daten = {"titel": "Motor", "formen": [{"form": "modell", "vorlage": "kolbenmotor", "teile": teile}]}
    title_as_shape("zeichne", daten)
    check_schema(daten, OWN_SCHEMAS["zeichne"])
    assert daten["formen"][0] == {"form": "tafel", "text": "Motor"} and [t["text"] for t in teile] == ["Teil 0", "Teil 1", "Teil 2"]
    assert len(SavedModels().resolve(daten["formen"][1])[1]["teile"]) == 3
    from morph.overlay.board import BoardError
    with pytest.raises(BoardError):  # ohne ganzes Modell muss es die Vorlage geben
        SavedModels().resolve({"form": "modell", "text": "Motor", "vorlage": "kolbenmotor", "teile": teile[:1]})
