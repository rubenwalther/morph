"""3D-Modelle sauber und ruhig (Version 0.9.1): des Nutzers analoge Uhr vom 23.12. und andere Räderwerke. Räder greifen ineinander statt durcheinander, Zeiger haben das
richtige Verhältnis, jedes Teil hat sein eigenes Schild, und von Bild zu Bild springt nichts."""
import copy
import json
import math
import random
import re
import shutil
import subprocess
import time

import pytest

from morph.graphics import motion
from morph.graphics.saved_models import SavedModels
from morph.overlay.board import body
from test_laufen import MOTOR, PLANETEN, auf_der_buehne, modell, plan, rad, rund
from test_modell import JS, WEB, mit_node
from test_tor import bau

UM = [[0, 0, 0], [0, 0, 1]]


def zeiger(text, laenge, breit, z, winkel, **mehr):
    c, s = math.cos(math.radians(winkel)), math.sin(math.radians(winkel))
    ort = lambda x, y: [round(x * c - y * s, 2), round(x * s + y * c, 2), z]  # noqa: E731
    return {"art": "platte", "punkte": [ort(-breit, -breit * 3), ort(breit, -breit * 3), ort(breit, laenge * 0.9), ort(0, laenge), ort(-breit, laenge * 0.9)], "dicke": 1, "text": text, **mehr}


def flach(t, von, bis):  # ein Rad in seiner Ebene
    return {**t, "punkte": [[*t["punkte"][0][:2], von], [*t["punkte"][1][:2], bis]]}


# So sah sie auf seinem Bildschirm aus: Das Federhaus steckt im Gehäusering, die Räder liegen ineinander, das blaue Ritzel sitzt schief auf seinem Rad
UHR = [{"art": "ring", "punkte": UM, "r": 46, "r2": 3.5, "text": "Gehäuse"}, {"art": "quader", "punkte": [[-1, 36, 2], [1, 41, 5]], "mal": 12, "um": UM},
       flach(rad("Federhaus", -27, 18, 50, y=9, innen=3), -3, 1), flach(rad("Minutenrad", -4, 13.5, 40), -2, 1), flach(rad("Kleinbodenrad", 10, 10, 32, y=13), -3, 0), flach(rad("", 12, 6, 18, y=10), 0, 3), flach(rad("Sekundenrad", 7, 7, 24, y=-8), -3, 0),
       {"art": "ring", "punkte": [[-15, -25, 0], [-15, -25, 1]], "r": 10, "r2": 1.2, "text": "Unruh", "lauf": "pendelt"}, {"art": "quader", "punkte": [[-24.5, -25.8, -0.5], [-5.5, -24.2, 0.5]], "an": "Unruh"}, rund("", [0, 0, -4], [0, 0, 9], 1.2),
       zeiger("Stundenzeiger", 20, 2, 5, -50, lauf="dreht", um=UM, tempo=0.1), zeiger("Minutenzeiger", 31, 1.6, 5.5, -105, lauf="dreht", um=UM, tempo=0.3), zeiger("Sekundenzeiger", 36, 0.7, 6, 192, lauf="dreht", um=UM, tempo=1)]
KASTEN = [rund("Gehäuse", [0, 0, -14], [0, 0, 14], 44, innen=41, glas=True), rad("Antriebsrad", -22, 10, 16), rad("Zwischenrad", 4, 18, 30), rad("Abtriebsrad", 28, 12, 20, y=6), rund("Abtriebswelle", [28, 6, -10], [28, 6, 20], 3)]


def werke(f):
    return motion._trains(motion._Plan(f["teile"], {}))


def nach_namen(f):
    return {t["text"]: t for t in f["teile"]}


def weit(a, b):
    return math.dist(a["punkte"][0][:2], b["punkte"][0][:2])


# -- Räder greifen ineinander ---------------------------------------------------------------------------------------------------------------
def test_die_raeder_seiner_uhr_greifen_ineinander_und_nichts_steckt_im_gehaeuse():
    roh = {"teile": [body(t) for t in UHR]}
    assert len([q for w in werke(roh) for q in w.collides()]) >= 4 and "Federhaus und Gehäuse" in motion.collisions(roh["teile"])  # so war es
    f = modell(*UHR)
    t = nach_namen(f)
    assert [q for w in werke(f) for q in w.collides()] == [] and motion.collisions(f["teile"]) == ""
    for a, b in (("Federhaus", "Minutenrad"), ("Minutenrad", "Kleinbodenrad"), ("Minutenrad", "Sekundenrad")):
        assert weit(t[a], t[b]) == pytest.approx(t[a]["r"] + t[b]["r"], rel=0.002)  # Teilkreis an Teilkreis
    assert math.hypot(*t["Federhaus"]["punkte"][0][:2]) + t["Federhaus"]["r"] * (1 + 2.2 / t["Federhaus"]["anzahl"]) < 42.5  # innerer Rand des Rings
    assert t["Minutenrad"]["punkte"][0][:2] == [0, 0] and t[""]["art"] == "zylinder" and f["teile"][5]["punkte"][0][:2] == pytest.approx(t["Kleinbodenrad"]["punkte"][0][:2])  # auf der Achse der Zeiger, und das Ritzel mitten auf seinem Rad
    assert t["Gehäuse"]["r"] == 46 and f["teile"][1]["punkte"] == [[-1, 36, 2], [1, 41, 5]] and t["Unruh"]["punkte"][0] == [-15, -25, 0]  # was stimmte, bleibt


def test_die_wellen_gehen_mit_ihren_raedern_mit():
    f = modell(*KASTEN)
    t = nach_namen(f)
    assert "Zwischenrad und Abtriebsrad" in motion.collisions([body(x) for x in KASTEN]) and motion.collisions(f["teile"]) == ""
    assert t["Abtriebswelle"]["punkte"][0][:2] == pytest.approx(t["Abtriebsrad"]["punkte"][0][:2]) and t["Abtriebsrad"]["punkte"][0][:2] != [28, 6]


def test_was_stimmt_bleibt_wo_es_ist():
    gut = [rad("A", 0, 10, 20), rad("B", 30, 20, 40), flach(rad("C", 30, 8, 16), 5, 9), flach(rad("D", 54, 16, 32), 5, 9), rund("Gehäuse", [20, 0, -9], [20, 0, 12], 60, innen=57)]
    for a, b in zip(modell(*gut)["teile"], gut):
        assert a["punkte"] == b["punkte"] and a["r"] == pytest.approx(b["r"])
    planeten = modell(*PLANETEN)["teile"]
    assert [p["punkte"] for p in planeten] == [p["punkte"] for p in PLANETEN]


def test_ein_gehaeuse_um_die_raeder_ist_keine_welle():
    """Opus zeichnete das Gehäuse als hohlen Zylinder um dieselbe Achse: Es endete danach mitten in der Uhr, weil es wie eine Welle vor den Zähnen aufhörte."""
    wand = modell(rad("Mitte", 0, 14, 60), flach(rad("Hemmungsrad", 18, 8, 15), -15, -12), rund("Gehäuse", [0, 0, -18], [0, 0, 13], 49, innen=46))["teile"][2]
    assert wand["punkte"] == [[0, 0, -18], [0, 0, 13]]


def test_grobe_zaehne_in_feinen_bekommen_dieselbe_teilung():
    a, b = modell(rad("Ritzel", 0, 10, 10), rad("Rad", 30, 20, 60))["teile"]
    assert a["anzahl"] / a["r"] == pytest.approx(b["anzahl"] / b["r"], rel=0.03)
    assert modell(rad("Ritzel", 0, 10, 10), rad("Rad mit 60 Zähnen", 30, 20, 60))["teile"][1]["anzahl"] == 60  # das steht so angeschrieben


def test_was_es_nicht_loesen_kann_erfaehrt_claude_kurz(monkeypatch):
    monkeypatch.setattr(motion._Train, "solve", lambda self, s: None)
    w = bau()
    text = w._w_zeichne([{"form": "modell", "text": "Uhr", "teile": copy.deepcopy(UHR)}])[0]
    assert "stecken noch ineinander" in text and "Federhaus und Gehäuse" in text and len(motion.collisions([body(t) for t in UHR])) < 260
    monkeypatch.undo()
    assert "ineinander" not in bau()._w_zeichne([{"form": "modell", "text": "Uhr", "teile": copy.deepcopy(UHR)}])[0]


def test_hundert_ungenaue_modelle_gehen_auf_und_schnell():
    wuerfel, vorher, nachher = random.Random(5), 0, 0
    for k in range(100):
        teile = [body(t) for t in copy.deepcopy((UHR, KASTEN)[k % 2])]
        s = wuerfel.choice((0.02, 0.08, 0.2))
        for t in teile:
            if t["art"] == "zahnrad":
                weg = [wuerfel.gauss(0, s * t["r"]) for _ in range(2)]
                t["punkte"], t["r"] = [[p[0] + weg[0], p[1] + weg[1], p[2]] for p in t["punkte"]], t["r"] * wuerfel.uniform(1 - s, 1 + s)
        vorher += sum(len(w.collides()) for w in werke({"teile": teile}))
        motion.fit_together(teile)
        nachher += sum(len(w.collides()) for w in werke({"teile": teile}))
        assert all(math.isfinite(v) for t in teile for p in t["punkte"] for v in p)
    assert vorher > 150 and nachher <= 3


def test_ein_haufen_raeder_haelt_die_tafel_nicht_auf():
    haufen = [body(rad(f"R{n}", 7 * (n % 8), 9, 20, y=6 * (n // 8))) for n in range(60)] + [body(rund("Gehäuse", [0, 0, -9], [0, 0, 9], 40, innen=38))]
    beginn = time.process_time()
    motion.fit_together(haufen)
    assert time.process_time() - beginn < 3 and len(motion.collisions(haufen)) < 260


# -- Zeiger, Unruh, Richtung ----------------------------------------------------------------------------------------------------------------------
def test_die_zeiger_gehen_im_richtigen_verhaeltnis_und_im_uhrzeigersinn():
    p = plan(*UHR)
    assert p["Sekundenzeiger"]["w"] == -1 and p["Minutenzeiger"]["w"] == pytest.approx(-1 / 60) and p["Stundenzeiger"]["w"] == pytest.approx(-1 / 720)  # von vorn gesehen dreht sich plus gegen den Uhrzeigersinn
    assert len({json.dumps(p[n]["um"]) for n in p if n.endswith("zeiger")}) == 1 and all(p[n]["folgt"] for n in p if n.endswith("zeiger"))
    assert len({q["zug"] for q in p.values() if q}) == 1  # die Uhr läuft als Ganzes


@pytest.mark.parametrize("wie", ["ohne alles", "um andersherum", "Quader", "ohne Namen"])
def test_zeiger_erkennt_das_programm_wie_auch_immer_claude_sie_schreibt(wie):
    drei = [zeiger(n, l, 1, z, w) for n, l, z, w in (("Stundenzeiger", 20, 3, 40), ("Minutenzeiger", 30, 5, 90), ("Sekundenzeiger", 34, 7, 200))]
    if wie == "um andersherum":  # so schrieb es Opus, und die Uhr lief rückwärts
        drei = [{**t, "lauf": "dreht", "um": UM[::-1], "tempo": v} for t, v in zip(drei, (0.0014, 0.0167, 1))]
    if wie == "Quader":  # ein Quader mit um stand still, während alles andere lief
        drei = [{"art": "quader", "punkte": [[-1, -4, z], [1, l, z + 1]], "text": n, "lauf": "dreht", "um": UM} for n, l, z in (("Stundenzeiger", 20, 3), ("Minutenzeiger", 30, 5), ("Sekundenzeiger", 34, 7))]
    if wie == "ohne Namen":
        drei = [{**{k: v for k, v in t.items() if k != "text"}, "lauf": "dreht", "um": UM, "tempo": v} for t, v in zip(drei, (0.0014, 0.0167, 1))]
    f = modell(rund("Zifferblatt", [0, 0, -1], [0, 0, 1], 40), *drei)
    p = motion.make_plan(f["teile"])
    assert [q["w"] for q in p[1:]] == pytest.approx([-1 / 720, -1 / 60, -1]) and p[0] is None
    assert all(math.hypot(*q["um"][0][:2]) < 0.5 for q in p[1:])


def test_zeiger_fahren_weder_durcheinander_noch_durch_die_striche():
    f = modell(*UHR)
    t = nach_namen(f)
    hoch = [(t[n]["punkte"][0][2] - t[n]["dicke"] / 2, t[n]["punkte"][0][2] + t[n]["dicke"] / 2) for n in ("Stundenzeiger", "Minutenzeiger", "Sekundenzeiger")]
    assert hoch[0][1] < hoch[1][0] and hoch[1][1] < hoch[2][0] and max(p[2] for p in f["teile"][9]["punkte"]) >= hoch[2][1]  # die Achse reicht bis zum obersten
    striche = modell(*UHR[:2], zeiger("Minutenzeiger", 39, 1, 3, 30), zeiger("Stundenzeiger", 20, 1, 3, 90))["teile"]
    assert striche[2]["punkte"][0][2] - 0.5 > 5 and striche[3]["punkte"][0][2] == pytest.approx(3)  # nur der lange kommt an sie heran


def test_benachbarte_raeder_laufen_immer_gegeneinander_was_claude_auch_sagt():
    p = plan(rad("A", 0, 10, 20, tempo=1), rad("B", 30, 20, 40, tempo=0.5), rad("C", 60, 10, 20, tempo=1))
    assert [p[n]["w"] for n in "ABC"] == [1, -0.5, 1]


def test_raeder_auf_derselben_welle_drehen_sich_gleich_auch_wenn_sie_sich_nicht_beruehren():
    hinten = [flach(t, 10, 16) for t in (rad("C", 30, 8, 16), rad("D", 54, 16, 32))]
    p = plan(rad("A", 0, 10, 20), rad("B", 30, 20, 40), *hinten, rund("", [30, 0, -4], [30, 0, 18], 2))
    assert [p[n]["w"] for n in "ABCD"] == [1, -0.5, -0.5, 0.25]
    p = plan(rad("A", 0, 10, 20, tempo=1), rad("B", 30, 20, 40, tempo=0.5), *[{**t, "tempo": v} for t, v in zip(hinten, (0.5, 0.25))])
    assert [p[n]["w"] for n in "ABCD"] == [1, -0.5, -0.5, 0.25]


def test_die_unruh_schwingt_mit_ihrem_steg():
    p = motion.make_plan(modell(*UHR)["teile"])
    ring, steg = p[7], p[8]
    assert ring["um"][0][:2] == [-15, -25] and 1 < ring["schwingt"] < 3 and "hin" not in ring  # vorher fuhr sie längs ihrer Achse hin und her
    assert (steg["schwingt"], steg["w"], steg["um"]) == (ring["schwingt"], ring["w"], ring["um"])
    p = plan({"art": "ring", "punkte": [[0, 0, 0], [0, 0, 1]], "r": 9, "text": "Unruh", "lauf": "pendelt"}, rund("Zapfen", [0, 0, -4], [0, 0, 4], 1, lauf="pendelt"))  # so schrieb es Opus: Die Welle fuhr vor und zurück
    assert p["Zapfen"]["schwingt"] == p["Unruh"]["schwingt"]


def test_ein_pendel_schwingt_um_sein_oberes_ende_und_ein_kolben_gleitet_weiter():
    p = plan(rund("Pendelstange", [0, 40, 0], [0, 5, 0], 0.6), rund("Pendelscheibe", [0, 3, -1], [0, 3, 1], 4), {"art": "quader", "punkte": [[-20, 40, -5], [20, 44, 5]], "text": "Halterung"})
    assert p["Pendelstange"]["um"][0][1] == 40 and p["Pendelstange"]["schwingt"] == p["Pendelscheibe"]["schwingt"] < 0.6 and p["Halterung"] is None
    assert "schub" in plan(*MOTOR)["Kolben"] and plan(rund("Schieber", [0, 0, 0], [0, 9, 0], 2, lauf="pendelt", um=[[0, 0, 0], [0, 9, 0]]))["Schieber"]["hin"]
    assert plan(rund("Anker", [-20, 0, 0], [20, 0, 0], 8))["Anker"]["w"] == 1  # der Anker eines Elektromotors dreht sich


# -- Jedem Teil sein Schild --------------------------------------------------------------------------------------------------------------------------
NAMEN = ("Stundenzeiger", "Minutenzeiger", "Sekundenzeiger")


def test_neue_zeiger_behalten_je_ihren_eigenen_namen():
    """Auf seinem Bild teilten sich drei Zeiger ein kleines Schild, dessen Linie nur auf einen zeigte."""
    m = SavedModels()
    m.remember(m.resolve({"form": "modell", "text": "Uhr", "teile": copy.deepcopy(UHR)})[0])
    neu = [zeiger(n, l, 1, z, 0) for n, l, z in zip(NAMEN, (18, 28, 34), (3, 5, 7))] + [rund("", [0, 0, 2], [0, 0, 9], 1)]
    voll, gezeigt = m.resolve({"form": "modell", "vorlage": "Uhr", "statt": list(NAMEN), "teile": neu})
    gruppen = {t["text"]: t["gruppe"] for t in voll["teile"] if t.get("gruppe") and t.get("text")}
    assert gruppen == {n: [n] for n in NAMEN} and len(next(t for t in voll["teile"] if t.get("gruppe") and not t.get("text"))["gruppe"]) == 1
    assert [gezeigt["teile"][n - 1].get("text") for n in (gezeigt["zoom"], *gezeigt["mit"])] == [*NAMEN, ""]  # und er fliegt weiter zu allen hin
    assert "const groupName = part =>" in JS and "name.includes(', ')" in JS  # auch eine Uhr, die schon so gemerkt ist, zeigt drei Schilder


@mit_node
def test_ein_schild_bleibt_auf_seinem_teil_auch_wenn_es_sich_dreht():
    f = modell(rund("Turm", [0, -50, 0], [0, 0, 0], 3), {"art": "platte", "punkte": [[-2, 3, 5], [2, 3, 5], [0, 32, 5]], "mal": 3, "um": [[0, 0, 0], [0, 0, 1]], "text": "Rotorblätter"}, {"art": "kugel", "punkte": [[0, 0, 5], [0, 0, 6]], "r": 4, "text": "Nabe"},
               zeiger("Minutenzeiger", 30, 1, 60, 0, lauf="dreht", um=[[0, 0, 60], [0, 0, 61]]))
    weg = auf_der_buehne(f, """o.allParts.map(t => { t.labelPoint = t.spec.mal ? [0, 20, 5] : [...t.center.slice(0, 1), t.center[1] + 9, t.center[2]]; const p = t.motion; if (!p) return 0; o.setPhase({ [p.zug]: 1.1 }); const q = o.pointedAt(t), a = -p.w * 1.1, z = [q[0] * Math.cos(a) - q[1] * Math.sin(a), q[0] * Math.sin(a) + q[1] * Math.cos(a), q[2]]; return Vec.length(Vec.subtract(z, t.labelPoint)); })""")
    assert weg[1] < 1e-6 and weg[3] < 1e-6 and weg[2] > 1  # zurückgedreht liegt der Punkt auf dem Flügel und dem Zeiger genau dort, wo er war; an der runden Nabe steht er still


# -- Von Bild zu Bild --------------------------------------------------------------------------------------------------------------------------------
@mit_node
def test_kein_zahn_steckt_je_in_einem_anderen_rad():
    tief = auf_der_buehne(modell(*UHR), """(() => { const zahn = o.allParts.filter(t => t.spec.art === 'zahnrad'), hoch = t => t.spec.punkte.map(p => p[2]).sort((a, b) => a - b);
      const umriss = t => { const L = o.poseOf(t), c = t.spec.punkte[0], w = t.mesh.points.filter(p => Math.abs(p[2] - c[2]) < 1e-6 && Math.hypot(p[0] - c[0], p[1] - c[1]) > .7 * t.spec.r).map(p => applyPose(L, p)); return { t, c, w: w.sort((a, b) => Math.atan2(a[1] - c[1], a[0] - c[0]) - Math.atan2(b[1] - c[1], b[0] - c[0])) }; };
      const im = (q, e) => { let d = false; for (let i = 0, j = e.length - 1; i < e.length; j = i++) if ((e[i][1] > q[1]) !== (e[j][1] > q[1]) && q[0] < (e[j][0] - e[i][0]) * (q[1] - e[i][1]) / (e[j][1] - e[i][1]) + e[i][0]) d = !d; return d; };
      let n = 0, nah = 0; for (let k = 0; k < 24; k++) { const ph = {}; for (const t of o.allParts) if (t.motion) ph[t.motion.zug] = k * .173 + k * k * .31; o.setPhase(ph); const l = zahn.map(umriss);
        for (const a of l) for (const b of l) if (a !== b && Math.hypot(a.c[0] - b.c[0], a.c[1] - b.c[1]) > .1 && Math.min(hoch(a.t)[1], hoch(b.t)[1]) - Math.max(hoch(a.t)[0], hoch(b.t)[0]) > .01) { nah++; n += a.w.filter(q => im(q, b.w)).length; } }
      return [n, nah]; })()""")
    assert tief[0] == 0 and tief[1] > 200


BILDER = r"""
const BOARD_FORMS = {}, reducedMotion = false, screenScale = () => 1, clamp = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b)); class MutationObserver { observe() {} } let movingFrom = false, chapter = 0, wipeCount = 0, lessonWipeCount = 0;
let zeit = 1000, zitter = 0, wuerfel = 7, wartet = []; Object.defineProperty(performance, 'now', { value: () => zeit + zitter }); const devicePixelRatio = 1, requestAnimationFrame = f => wartet.push(f), cancelAnimationFrame = () => {}, textWidth = e => (e.text || '').length * .5, console3 = console;
const ding = (art = '') => ({ art, style: {}, kinder: [], attr: {}, isConnected: true, setAttribute(k, v) { this.attr[k] = v; }, append(...k) { this.kinder.push(...k); }, prepend(k) { this.kinder.unshift(k); }, replaceChildren() { this.kinder = []; }, addEventListener() {}, getContext: () => new Proxy({}, { get: () => () => {}, set: () => true }), classList: { contains: () => false } });
const document = { createElement: ding, documentElement: { dataset: {} }, body: { classList: { contains: () => false } }, timeline: { get currentTime() { return zeit; } } }, drawings = { children: [] };
const addSvg = (art, attr, zu) => { const e = ding(art); Object.assign(e.attr, attr); zu && zu.append(e); return e; }, addText = (g, text) => { const e = addSvg('text', {}, g); e.text = text; return e; }, positionText = () => {}, fitForm = () => ({ x: 0, y: 0, width: 1000, height: 700, em: 23 }), drawHeading = async () => 40, writeText = async () => {}, writingTime = () => 1, leadPen = () => {};
"""


def film(anfang, zurufe, hz=144, zittern=3.0, sekunden=12.0):
    """Die echte Bühne (tafel.js, modell.js) Bild für Bild, ohne Grafikkarte: je Bild (Zeit, Blickwinkel, Winkel und Ort jedes Teils, Schilder). zurufe: [(Sekunde, js mit g)]."""
    tafel_js = (WEB / "tafel.js").read_text(encoding="utf-8")
    ablauf = tafel_js[tafel_js.index("async function runProgress("):]
    ablauf = ablauf[:ablauf.index("\n}\n") + 3]
    js = (WEB / "modell.js").read_text(encoding="utf-8")
    assert "group.model = {\n" in js and "async modell(group, form, isInstant, previous) {" in js and "  return renderer;\n}\nfunction growSurface" in js
    js = js.replace("  group.model = {\n", "  group.model = { model, labels,\n").replace("async modell(group, form, isInstant, previous) {", "async modell(group, form, isInstant, previous) { globalThis.stand0 = previous;")
    # ohne Grafikkarte stünde alles still: Eine Attrappe nimmt jeden Befehl an, und wohin die Namen zeigen, ist die Mitte des Teils
    js += "\ngetRenderer = () => ({ gl: { isContextLost: () => false }, canvas: {}, width: 1, height: 1 }); Model.prototype.draw = function (M, b, h) { this.pixelsPerUnit ??= 1; }; Model.prototype.findLabelPoints = function () { for (const t of this.parts) { t.labelPoint = Vec.add(t.center, t.offset); t.isHidden = false; } }; Model.prototype.findBestTurn = function (M) { this.findLabelPoints(M); };"
    js = js.replace("function getRenderer() {", "var getRenderer = function () {", 1).replace("  return renderer;\n}\nfunction growSurface", "  return renderer;\n};\nfunction growSurface", 1)
    code = BILDER + ablauf + js + """
    (async () => { const g = ding('g'); drawings.children.push(g); const zurufe = [%s], reihe = []; let los = false;
      BOARD_FORMS.modell(g, %s, () => false).then(() => { los = true; });
      for (let i = 0, ab = null; i < 60000; i++) { zeit += 1000 / %s; wuerfel = wuerfel * 16807 %% 2147483647; zitter = wuerfel / 2147483647 * %s; const jetzt = wartet; wartet = []; for (const f of jetzt) f(zeit); await new Promise(setImmediate);
        if (!los) continue; ab ??= zeit; const s = (zeit - ab) / 1000; if (s > %s) break; while (zurufe.length && zurufe[0][0] <= s) zurufe.shift()[1](g);
        const m = g.model, o = m.model; reihe.push({ s, blick: (o.currentTurn ?? o.turn), nah: o.distanceScale ?? 1, teile: Object.fromEntries(o.parts.map((t, n) => { const L = o.poseOf(t), p = Vec.add(t.center, [3, 4, 0]); return [t.spec.text || n, Vec.add(L ? applyPose(L, p) : p, o.offsetOf ? o.offsetOf(t) : t.offset)]; })), namen: Object.fromEntries(m.labels.map(n => [n.text, [n.x, n.y, +n.element.style.opacity || 0]])) }); }
      process.stdout.write(JSON.stringify(reihe), () => process.exit(0)); })().catch(e => { console.error(e); process.exit(1); });""" % (",".join(f"[{s}, g => {{ {was} }}]" for s, was in zurufe), json.dumps(anfang), hz, zittern, sekunden)
    lauf = subprocess.run(["node", "-"], input=code, capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stderr[-1500:]
    return json.loads(lauf.stdout)


def spruenge(reihe, wert, mindestens):
    """Wo sich etwas in einem Bild viel weiter bewegt als in den Bildern davor und danach."""
    aus, v = [], [wert(a, b) for a, b in zip(reihe, reihe[1:])]
    for i in range(3, len(v) - 3):
        if v[i] > mindestens and v[i] > 2.2 * max(v[i - 3:i] + v[i + 1:i + 4]):
            aus.append((round(reihe[i + 1]["s"], 2), round(v[i], 3)))
    return aus


def laufend(f):
    f["lauf"] = motion.run_order(f["teile"])
    return f


braucht_node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


@braucht_node
@pytest.mark.parametrize("hz", [60, 144])
def test_es_laeuft_gleichmaessig_auch_wenn_das_programm_einmal_spaeter_dazukommt(hz):
    """Gemessen am 23.12. bei 144 Hz: Von Bild zu Bild schwankte das Tempo um 17 Prozent, weil jedes Bild auf die Uhr sah, statt auf seine eigene Zeit."""
    reihe = [b for b in film(laufend(modell(*UHR)), [], hz) if b["s"] > 4]
    w = [math.dist(a["teile"]["Sekundenzeiger"], b["teile"]["Sekundenzeiger"]) for a, b in zip(reihe, reihe[1:])]
    assert min(w) > 0 and max(abs(b / a - 1) for a, b in zip(w, w[1:])) < 0.01


@braucht_node
def test_anlaufen_anhalten_schneller_und_zweimal_drehen_springt_nicht():
    f = laufend(modell(*UHR))
    f["lauf"]["an"] = False
    reihe = film(f, [(1, "g.model.run({ an: true, tempo: 1 });"), (3, "g.model.run({ an: true, weiter: true, tempo: 4 });"), (5, "g.model.turnAround();"), (7, "g.model.turnAround();"), (8, "g.model.turnAround(1.6);"), (9, "g.model.run({ an: false });"), (13, "g.model.highlight(['Unruh'], false);")], sekunden=16)
    gedreht = lambda a, b: abs((b["blick"] - a["blick"] + math.pi) % (2 * math.pi) - math.pi)  # noqa: E731  ganze Runden sieht man nicht
    assert spruenge(reihe, gedreht, 0.004) == []  # "Dreh es" zum zweiten Mal sprang um eine halbe Runde zurück
    for n in ("Sekundenzeiger", "Federhaus", "Unruh"):
        assert spruenge(reihe, lambda a, b, n=n: math.dist(a["teile"][n], b["teile"][n]), 0.05) == [], n
    assert spruenge(reihe, lambda a, b: abs(b["nah"] - a["nah"]), 0.004) == []
    steht = [r["blick"] for r in reihe if 9.7 < r["s"] < 12.9]
    assert max(steht) - min(steht) < 0.002  # "Halt es an" hält auch die Runde an: Sie läuft in einer halben Sekunde aus
    reihe = film(f, [(1, "g.model.turnAround();"), (3, "g.model.turnAround();")], sekunden=16)
    assert spruenge(reihe, gedreht, 0.004) == [] and abs(reihe[-1]["blick"] - reihe[0]["blick"]) < 0.35  # zwei ganze Runden, und es steht wieder wie vorher


@braucht_node
def test_waehrend_claude_weiterzeichnet_ruckt_nichts():
    """Jedes neue Teil baut das Modell um: Danach sprang es um bis zu 40 Pixel, die Räder standen plötzlich anders, und alle Namen verschwanden kurz."""
    stufen = [laufend({**modell(*UHR[:n]), "titel": 0}) for n in (9, 11, 13)]
    rufe = [(s, f"g.model.change({json.dumps({'teile': f['teile'], 'lauf': {**f['lauf'], 'an': None}})});") for s, f in zip((3, 5), stufen[1:])]
    reihe = film(stufen[0], rufe, 60, sekunden=9)
    assert len(reihe[-1]["teile"]) == 13
    assert spruenge(reihe, lambda a, b: abs(b["blick"] - a["blick"]), 0.004) == []
    for n in ("Federhaus", "Minutenrad", "Unruh", "Gehäuse"):
        assert spruenge(reihe, lambda a, b, n=n: math.dist(a["teile"][n], b["teile"][n]), 0.15) == [], n
        assert min(b["namen"][n][2] for b in reihe if b["s"] > 2.5) > 0.6, n  # wer schon da ist, behält seinen Namen
        assert max(math.dist(a["namen"][n][:2], b["namen"][n][:2]) for a, b in zip(reihe, reihe[1:])) < 12, n


def test_je_bild_dieselbe_zeit_und_keine_netze_doppelt():
    assert re.search(r"const frameTime = .{,90}document\.timeline", JS) and "performance.now()" not in JS[JS.index("Object.assign(BOARD_FORMS, { async modell("):]
    assert "const mesh = meshFor(specs[i])" in JS and "now = await new Promise(requestAnimationFrame)" in (WEB / "tafel.js").read_text(encoding="utf-8")
