"""Räumliche Modelle und Beschriftung: was board.py prüft und ergänzt, und dass Bühne und Prüfung dieselben Körper kennen."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from morph.overlay import board
from morph.language import understanding
from morph.overlay.board import BODIES, BoardError, prepare_shape, has_place
from morph.tools.board_shapes import in_short, drawing_time
from morph.tools.tool_list import OWN_TOOLS
from page_source import read_page

WEB = Path(board.__file__).parent.parent / "web"
JS = read_page("modell.js")
WELLE = {"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 3, "text": "Welle", "ganz": True}
RAD = {"art": "schaufeln", "punkte": [[0, 0, 0], [6, 0, 0]], "r": 30, "r2": 5, "anzahl": 400, "mal": 3, "schritt": [8, 0, 0], "text": "Rad"}


def modell(*teile, **mehr):
    return prepare_shape({"form": "modell", "text": "Turbine", "teile": list(teile), **mehr})


def test_jeder_koerper_wird_auch_gezeichnet():
    gezeichnet = set(re.findall(r"^  (\w+)\(mesh, spec\)", (WEB / "modell.js").read_text(encoding="utf-8"), re.M))
    assert gezeichnet == set(BODIES)


def test_ein_modell_kommt_ganz_auf_die_tafel():
    g = modell(WELLE, RAD, schnitt="viertel")
    welle, rad = g["teile"]
    assert g["schnitt"] == "viertel" and welle["ganz"] and "ganz" not in rad
    assert (rad["r"], rad["r2"], rad["anzahl"], rad["mal"]) == (5, 30, 48, 3)  # vertauschte Radien und zu viele Schaufeln werden gerichtet
    assert g["blick"] == [-32.0, 22.0] and 8 < g["mass"][0] < 60 and 7 < g["mass"][1] < 40
    assert drawing_time(g) > 2 and in_short(g) == "Welle; Rad"


def test_was_flach_heisst_wird_im_raum_zum_passenden_koerper():
    g = modell({"art": "kreis", "punkte": [[0, 0]], "r": 4}, {"art": "rechteck", "punkte": [[0, 0, 0], [1, 1, 1]]}, {"art": "vieleck", "punkte": [[0, 0], [4, 0], [2, 3]]})
    assert [t["art"] for t in g["teile"]] == ["kugel", "quader", "platte"]
    assert g["teile"][0]["punkte"] == [[0.0, 0.0, 0.0]] and g["teile"][2]["dicke"] > 0


@pytest.mark.parametrize(("teil", "grund"), [
    ({"art": "kugel", "punkte": [[0, 0, 0]]}, "kugel braucht r"),
    ({"art": "zylinder", "punkte": [[0, 0, 0]], "r": 2}, "2 punkte"),
    ({"art": "zylinder", "punkte": [[1, 1, 1], [1, 1, 1]], "r": 2}, "aufeinander"),
    ({"art": "quader", "punkte": [[0, 0], [4, 4]]}, "Ecken"),
    ({"art": "drehkoerper", "punkte": [[0, 0, 0], [1, 0, 0]]}, "profil"),
    ({"art": "text", "punkte": [[0, 0, 0]], "text": "a"}, "gibt es nicht"),
    ({"art": "kugel", "punkte": [[1e9, 0, 0]], "r": 1}, "Koordinaten"),
    ({"art": "kugel", "punkte": [[float("nan"), 0, 0]], "r": 1}, "Koordinaten"),
])
def test_was_sich_nicht_bauen_laesst_wird_erklaert(teil, grund):
    with pytest.raises(BoardError, match=grund):
        modell(teil)
    with pytest.raises(BoardError, match="braucht teile"):
        modell()


def test_ein_teil_laesst_sich_beim_erklaeren_hervorheben():
    g = modell(WELLE, RAD)
    assert has_place(g, "welle") and has_place(g, "z2") and not has_place(g, "z3") and not has_place(g, "Gondel")


def test_claude_kennt_die_koerper():
    zeichne = next(w for w in OWN_TOOLS if w["name"] == "zeichne")
    formen = zeichne["input_schema"]["properties"]["formen"]["items"]["properties"]
    assert set(BODIES) <= set(formen["teile"]["items"]["properties"]["art"]["enum"]) and "modell" in formen["form"]["enum"]
    assert all(k in str(OWN_TOOLS) for k in BODIES)


def test_nur_eine_grafikflaeche_und_in_ruhe_kein_bild():
    # Zu viele Grafikflächen, und der Browser gibt die der Figur auf; nach dem Schwingen rechnet nichts mehr
    assert JS.count("getContext('webgl2'") == 1 and "if (!group.isConnected) { model.dispose(); return; }" in JS and "if (isReplaced) return;" in JS
    assert "if (!isBuilt || progressOfTurn < 1 || (rest > 0 && !reducedMotion && !isStill) || isRestless) frame = requestAnimationFrame(step);" in JS


@pytest.mark.parametrize("punkte", [[[0, 0, 0], [1, 1, 1], [2, 2, 2]], [[1, 1, 1]] * 3, [[0, 0], [4, 4], [4, 0], [0, 4]]])
def test_eine_platte_ohne_flaeche_wird_erklaert(punkte):
    with pytest.raises(BoardError, match="Fläche"):  # sonst stünde eine leere Tafel da
        modell({"art": "platte", "punkte": punkte})
    assert modell({"art": "platte", "punkte": [[90000, 0, 0], [90004, 0, 0], [90004, 4, 0]]})


def test_zu_feine_modelle_halten_die_buehne_nicht_an():
    viele = {"art": "kugel", "punkte": [[0, 0, 0]], "r": 5, "mal": 24, "schritt": [1, 0, 0]}
    assert modell(*[viele] * 10)
    with pytest.raises(BoardError, match="zu fein"):  # 2,5 Millionen Dreiecke
        modell(*[viele] * 40)


def test_speicher_und_verlorene_grafikflaeche():
    # Gewischt heisst freigegeben, auch wenn das Modell schon stillsteht; nach einem verlorenen Kontext zeichnet das nächste Bild auf einer neuen Fläche
    assert "node.model.dispose()" in JS and "boardObserver.observe(drawings, { childList: true })" in JS and "renderer.width = renderer.height = 0; growSurface(renderer, 1, 1)" in JS
    assert "const drawer = isStill ? null : getRenderer();" in JS and "if (target.width >= width && target.height >= height) return;" in JS


def test_die_suche_nach_platz_hat_eine_grenze():
    tafel_js = read_page("tafel.js")
    assert "const deadline = performance.now() + 500;" in tafel_js and "if (performance.now() < deadline) word.spot = findSpot(" in tafel_js


def test_zahnrad_linse_und_viele_wiederholungen():
    g = modell({"art": "zahnrad", "punkte": [[0, 0, 0], [0, 0, 5]], "r": 20, "r2": 25, "anzahl": 200}, {"art": "kugel", "punkte": [[0, 0, 0], [1, 0, 0]], "r": 9, "r2": 3},
               {"art": "quader", "punkte": [[0, 0, 0], [1, 1, 1]], "mal": 500, "um": [[0, 0, 0], [0, 0, 1]]})
    rad, linse, zaehne = g["teile"]
    assert rad["anzahl"] == 80 and rad["r2"] == 25 and linse["r2"] == 3 and len(linse["punkte"]) == 2 and zaehne["mal"] == 60


def test_zerlegt_bekommt_mehr_tafel_und_zwei_reihen():
    ganz, offen = modell(WELLE, RAD), modell(WELLE, RAD, zerlegt=True)
    assert offen["zerlegt"] and offen["mass"][0] * offen["mass"][1] != ganz["mass"][0] * ganz["mass"][1]
    assert "rows = [this.parts.filter(isHull), this.parts.filter(part => !isHull(part))]" in JS  # Hüllen über dem, was in ihnen steckt


def test_ohne_blick_sucht_die_buehne_den_besten():
    assert modell(WELLE)["blick_frei"] is True and modell(WELLE, blick=[10, 5])["blick_frei"] is False and "form.blick_frei" in JS


def test_viele_woerter_bekommen_mehr_tafel():
    def skizze(n):
        return prepare_shape({"form": "skizze", "teile": [{"art": "kreis", "punkte": [[10 * i, 0]], "r": 4, "text": f"Teil {i}"} for i in range(12)][:n] + [{"art": "linie", "punkte": [[0, 0], [120, 60]]}]})
    assert skizze(12)["mass"][0] > skizze(4)["mass"][0] * 1.3


def test_das_stehende_modell_folgt_auf_zuruf():
    from test_tor import bau
    w = bau()
    letzte = lambda: {k: v for k, v in w.stage.post[-1].items() if k != "dauer_ms"}  # noqa: E731
    assert not w.has_model() and not w.change_model("drehe")
    w._w_zeichne([{"form": "modell", "text": "Turbine", "teile": [WELLE, RAD]}], dauer_s=300)
    assert w.has_model()
    for was, wert, soll in (("schneide", "", {"schnitt": "viertel", "zerlegt": False}), ("zerlege", "", {"schnitt": "", "zerlegt": True}), ("von", "oben", {"blick": [0.0, 80.0], "blick_frei": False}), ("ganz", "", {"schnitt": "viertel", "zerlegt": False})):
        assert w.change_model(was, wert) and letzte() == {"art": "raum", "aendern": soll} and w.stage.post[-1]["dauer_ms"] >= 60000
    assert w.drawings[-1][2]["blick"] == [0.0, 80.0] and w.drawings[-1][2]["zerlegt"] is False  # zieht die Tafel um, bleibt es so
    assert w.change_model("drehe") and letzte() == {"art": "raum", "drehe": True}
    for was, schnitt in (("schneide", "viertel"), ("zerlege", ""), ("zerlege", ""), ("ganz", "viertel"), ("ganz", "")):  # erst zurück zum Schnitt, dann ganz zu
        assert w.change_model(was) and w.stage.post[-1]["aendern"]["schnitt"] == schnitt
    w.wipe_everything()
    assert not w.has_model()


@pytest.mark.parametrize(("satz", "was"), [("Dreh es", "drehe"), ("Rotate it", "drehe"), ("Schneid das Modell auf", "schneide"), ("Cut it open", "schneide"), ("Zieh es auseinander", "zerlege"), ("Take it apart", "zerlege"),
                                           ("Setz es wieder zusammen", "ganz"), ("Zeig es von oben", "von"), ("From behind", "von"),
                                           ("Kannst du das Modell drehen", "drehe"), ("Can you rotate it", "drehe"), ("Dreh es einmal herum", "drehe"), ("Zeig den Querschnitt", "schneide"), ("Explosionsansicht", "zerlege"), ("Zieh die Teile auseinander", "zerlege"),
                                           ("Zusammensetzen", "ganz"), ("View from above", "von"), ("Draufsicht", "von")])
def test_saetze_zum_modell(satz, was):
    b = understanding.understand(satz)
    assert (b.kind, b.parts[0]) == ("raum", was)


@pytest.mark.parametrize("satz", ["Mach es zu", "Mach das auf", "Close it", "Turn it off", "Turn it up", "Dreh das Bild", "Dreh die Lautstärke auf", "Von oben nach unten lesen", "Schneid das Video", "Zeig mir das", "From the top", "From the top again", "Zeig mir das nochmal von vorne", "Im Schnitt"])
def test_gewoehnliche_saetze_meinen_nicht_das_modell(satz):
    assert understanding.understand(satz).kind != "raum"


def test_zuruf_bewegt_sich_auch_nach_stopp_und_umzug_und_das_hohlrad_hat_einen_rand():
    # still() der alten Zeichnung gilt nach Stopp oder Umzug für immer, der Umbau spränge
    assert "isInstant = () => startChapter !== chapter || wipesBefore !== wipeCount || lessonWipesBefore !== lessonWipeCount;" in JS and "turn: model.currentTurn ?? model.turn" in JS
    assert "rim = Math.max(spec.r2, spec.r + 1.2 * module)" in JS  # sonst durchstiessen die Zähne den Aussenrand


def rechne(ausdruck, web=WEB):
    """Der Teil von modell.js, der nur rechnet, in node: dieselben Netze wie auf der Bühne, ohne Grafikkarte."""
    js = (web / "modell.js").read_text(encoding="utf-8")
    teil = js[js.index("const Vec = {"):js.index("let lastSnapshot")]
    js = "const clamp = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b)); class MutationObserver { constructor() {} }\n" + teil + f"\nconsole.log(JSON.stringify({ausdruck}));"
    lauf = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stderr[-600:]
    return json.loads(lauf.stdout)


mit_node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


@mit_node
def test_eine_leitung_bleibt_ueberall_gleich_dick():
    """Bog der Weg genau in die Richtung des Querschnitts hinein, blieb vom Rohr ab dort nur ein Punkt: Der Rest der Linie war unsichtbar."""
    wege = [[[0, 0, 0], [10, 0, 0], [0, 0, 10]], [[0, 0, 0], [0, 10, 0], [0, 0, 10]], [[0, 0, 0], [10, 0, 0], [10, 0, 10], [0, 0, 10]], [[0, 0, 0], [10, 0, 0], [0, 0, 0], [5, 5, 0]], [[0, 0, 0], [0, 0, 0], [4, 1, 0]]]
    flaechen = rechne(f"""{json.dumps(wege)}.map(weg => {{ const m = buildMesh({{ art: 'linie', punkte: weg, r: 1 }}); return weg.map((p, i) => {{
        const q = m.points.slice(i * 9, i * 9 + 8).map(e => Vec.subtract(e, p)); return Vec.length(q.reduce((s, a, j) => Vec.add(s, Vec.cross(a, q[(j + 1) % 8])), [0, 0, 0])) / 2; }}); }})""")
    assert all(abs(f - 2 ** 1.5) < 0.01 for weg in flaechen for f in weg)


@mit_node
@pytest.mark.parametrize("mass", [9000, 1, 0.00005])
def test_sehr_grosse_und_sehr_kleine_modelle_rechnet_die_grafikkarte_richtig(mass):
    """Tiefe und Richtung liegen in halber Genauigkeit (bis 65504): Darüber zeigten die Namen ins Leere."""
    g = modell({"art": "quader", "punkte": [[-50 * mass, -20 * mass, -20 * mass], [50 * mass, 20 * mass, 20 * mass]], "text": "Kasten"}, {"art": "kugel", "punkte": [[0, 30 * mass, 0]], "r": 15 * mass, "mal": 2, "schritt": [9 * mass, 0, 0], "text": "Ball"}, blick=[0, 0])
    radius, halb, dreiecke = rechne(f"(m => [m.radius, m.halfSize, m.parts.map(t => t.mesh.indices.length)])(new Model({json.dumps(g)}))")
    assert 1 < radius < 2000 and abs(halb[0] / halb[1] - rechne(f"(m => m.halfSize[0] / m.halfSize[1])(new Model({json.dumps(modell(*[{**t, 'punkte': [[v / mass for v in p] for p in t['punkte']], 'r': t['r'] / mass, **({'schritt': [9, 0, 0]} if 'schritt' in t else {})} for t in g['teile']], blick=[0, 0]))}))")) < 0.01
    assert dreiecke[0] == 36 and dreiecke[1] > 1000


@mit_node
def test_aufgeschnitten_liegt_das_innere_vorn_egal_in_welcher_reihenfolge():
    kugeln = [{"art": "kugel", "punkte": [[0, 0, 0]], "r": r, "text": n} for r, n in ((10, "Kern"), (24, "Kruste"), (20, "Mantel"))]
    for folge in (kugeln, kugeln[::-1]):
        rang = rechne(f"Object.fromEntries(new Model({json.dumps(modell(*folge, schnitt='viertel'))}).parts.map(t => [t.spec.text, t.rank]))")
        assert rang["Kruste"] < rang["Mantel"] < rang["Kern"]
    assert "- uRang * 2e-6" in JS and "gl.uniform1f(program.uniforms.uRang, part.rank)" in JS


@mit_node
@pytest.mark.parametrize("zahl", [1, 2, 3, 20])
def test_ein_winziger_strich_hat_eine_stelle_fuer_seine_bezugslinie(zahl):
    tafel_js = read_page("tafel.js")
    zeile = re.search(r"const middlePart = .*?\};", tafel_js)[0]
    lauf = subprocess.run(["node", "-e", f"{zeile} console.log(middlePart(Array.from({{ length: {zahl} }}, (_, i) => [i, 0]), [7, 7]).length)"], capture_output=True, text=True, timeout=60)
    assert int(lauf.stdout) >= 1 and "middlePart(ink.slice(inkFrom), center)" in tafel_js


def test_ein_modell_das_schon_weg_ist_legt_nichts_mehr_auf_die_grafikkarte():
    assert "if (!group.isConnected) return; // removed singly or faded in the meantime" in JS and "const show = turn => { // gone from the board: put nothing more onto the graphics card, otherwise it would stay there if (!group.isConnected) return;" in JS
    assert JS.index("isReplaced = true; cancelAnimationFrame(frame)") < JS.index("if (form.zerlegt && message.zerlegt === false && !isStill && !reducedMotion)")  # sonst bewegten zwei zugleich dasselbe Modell, und es zitterte


def test_verliert_die_grafikkarte_ihre_flaeche_zeigt_das_standbild_wieder_das_ganze():
    assert "isStill = true; leaveZoom();" in JS and "model.lookAt = model.center; model.zoom = model.distanceScale = 1;" in JS
    assert "if (renderer && renderer.canvas === canvas) onRendererLost();" in JS  # der Verlust einer alten Fläche nimmt nicht die neue mit


def test_auseinander_nehmen_geht_erst_zurueck_zum_ganzen():
    from test_tor import bau
    w = bau()
    w._w_zeichne([{"form": "modell", "text": "Turbine", "teile": [WELLE, RAD]}])
    w.change_model("zoom", "welle")
    assert w.change_model("zerlege") and w.stage.post[-1]["aendern"]["zoom"] == 0 and not w.has_model("zoom")
    assert "message.zerlegt && closeness" in JS and "this.solidParts = included;" in JS


@mit_node
def test_beim_zusammensetzen_bleibt_das_modell_in_der_mitte_der_tafel():
    """Zerlegt liegt die Hülle in einer eigenen Reihe: Setzte es sich zusammen, rutschte es unten aus der Tafel und sprang danach zurück."""
    teile = [WELLE, {"art": "zylinder", "punkte": [[-30, 0, 0], [38, 0, 0]], "r": 20, "innen": 18, "text": "Hülle"}, {"art": "zylinder", "punkte": [[0, 0, 0], [14, 0, 0]], "r": 14, "innen": 8, "text": "Kammer"}]
    zu, offen, ganz = rechne(f"(z => [z.assembledCenter, z.center, new Model({json.dumps(modell(*teile))}).center])(new Model({json.dumps(modell(*teile, zerlegt=True))}))")
    assert zu == pytest.approx(ganz) and abs(offen[1] - ganz[1]) > 10
    assert "goal = closeness ? from : model.assembledCenter" in JS and "center: model.lookAt, isOriginalScale" in JS
