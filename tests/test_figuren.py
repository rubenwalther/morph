"""Der flüssige Körper der Figur (web/morph.js, web/figuren.js): was das Hauptprogramm dafür meldet, und dass die Bühne dabei sparsam bleibt."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.core import task_run  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.brain.api_brain import TaskResult  # noqa: E402
from test_fuehrung import haupt as bau  # noqa: E402
from program_parts import as_python, main_code, main_source  # noqa: E402
from page_source import read_page  # noqa: E402

WEB = Path(stage.__file__).parent.parent / "web"
JS, MORPH, BLOB, STAGE = map(read_page, ("figuren.js", "morph.js", "morph-blob.js", "buehne.js"))
CSS = (WEB / "figuren.css").read_text(encoding="utf-8")


def figur():
    d, _ = bau()
    d.way = "api"
    d.config["gehirn"].update(modell="claude-sonnet-5-5", gruendlichkeit="low")
    d.figure.asleep = False
    d.stage.post.clear()
    return d


def aussehen(d):
    d._check_mode()
    d._check_mode()  # zweimal: gesendet wird nur eine Änderung
    post = [p for p in d.stage.post if p["art"] == "aussehen"]
    d.stage.post.clear()
    assert len(post) <= 1
    return (post[0]["fable"], post[0]["stufe"]) if post else None


def test_im_alltag_sendet_sie_nichts():
    assert aussehen(figur()) is None


@pytest.mark.parametrize("stufe, wabern", [("low", None), ("medium", (False, 1)), ("xhigh", (False, 3)), ("max", (False, 4)), ("quatsch", None)])
def test_je_gruendlicher_desto_staerker(stufe, wabern):
    d = figur()
    d.config["gehirn"]["gruendlichkeit"] = stufe
    assert aussehen(d) == wabern


def test_fable_leuchtet_golden_lokal_nie():
    d = figur()
    d.config["gehirn"]["modell"] = "claude-fable-5-2"
    assert aussehen(d) == (True, 0)
    d.way = "lokal"
    assert aussehen(d) == (False, 0)


def test_der_haken_kommt_nur_nach_einem_langen_auftrag_der_gelang():
    quelle = main_source()
    assert as_python('result.kind == "fertig" and (result.seconds >= CHECK_MARK_AFTER_S or is_only_ok(result.text)) and (self.tools.did_something or not result.rounds)') in main_code() and quelle.count('{"art": "geschafft"}') == 2  # der zweite: nach einem Reflex, zu dem er nichts sagt
    assert task_run.CHECK_MARK_AFTER_S >= 10 and "seconds" in TaskResult.__dataclass_fields__


def test_die_buehne_bringt_ihn_mit_und_laedt_nichts_nach():
    seite = stage.page()
    assert "/*FIGUREN" not in seite and "/*MORPH*/" not in seite and "/*AURORA" not in seite and "customElements.define('dirigent-morph'" in seite and "customElements.define('dirigent-aurora'" in seite and "#figur.fluessig" in seite
    assert seite.index("DirigentBlob.outlines") < seite.index("const OUTLINES =") < seite.index("figureBody = createFigure('morph')")  # er formt sich aus den bekannten Umrissen
    assert "http" not in JS + CSS + MORPH and "fetch(" not in MORPH and "eval(" not in MORPH


def test_der_fluessige_koerper_ersetzt_nur_den_tropfen_nicht_die_schilder():
    """Bis v7 verschwanden mit ihm auch die Runde im Persistent-Modus (#anlauf) und das Zeichen für einen verbundenen Chat. Auch der Punkt beim freien Reden (#merkt) bleibt."""
    regel = next(z for z in CSS.splitlines() if "display:none" in z)
    assert regel == "#figur.fluessig>:not(dirigent-morph,dirigent-aurora,#anlauf,#chatzeichen,#merkt){display:none!important}"
    html = (WEB / "buehne.html").read_text(encoding="utf-8")
    assert 'id="anlauf"' in html and 'id="chatzeichen"' in html and "#figur.fluessig>:is(#anlauf,#chatzeichen,#merkt){z-index:" in CSS


def test_schlafen_heisst_kein_stoppschild():
    d = figur()
    d.figure.asleep = True
    d._check_mode()
    assert d.stage.post[-1] == {"art": "aussehen", "fable": False, "stufe": 0, "schlaeft": True} and "!this.isAsleep" in MORPH


def test_er_bleibt_der_tropfen_mit_allem_was_man_kennt():
    zustaende = set(re.findall(r"'(\w+)'", re.search(r"const STATES = \[(.*?)\]", BLOB)[1]))
    hoehe = set(re.findall(r"(\w+):", re.search(r"const HEIGHT_OF = \{(.*?)\}", MORPH)[1]))
    licht = set(re.findall(r"(\w+): \[", re.search(r"const LIGHT_OF = \{(.*?)\}", MORPH)[1]))
    umriss = json.JSONDecoder().raw_decode(BLOB.split("const R2 = { 'shape': ")[1].replace("'", '"'))[0]
    assert zustaende == hoehe == licht and zustaende <= set(umriss)
    for name in ("QUESTION", "MOON"):  # dieselben Lichtzeichen, Punkt für Punkt
        assert re.search(rf"const {name} = '(.*?)'", BLOB)[1] in MORPH
    for teil in ("uRing", "uThread", "uStopSign", "uDone", "uFlash"):  # Ringe, Stimmwelle, Stoppschild, Aufleuchten, Fehlerblitz
        assert MORPH.count(teil) >= 3, teil


def test_jede_geste_hat_ihre_bahn_und_endet_von_selbst():
    bahnen = dict(re.findall(r"^  (\w+): \{(?:(?!^  \}).)*?\bseconds: ([\d.]+)", (WEB / "morph.js").read_text(encoding="utf-8"), re.M | re.S))
    benutzt = set(re.findall(r"figureBody\.gesture\('(\w+)'", JS)) | set(re.findall(r"gestureOnce\('\w+', !!message\.\w+, '(\w+)'", JS))
    assert benutzt and benutzt == set(bahnen) and all(float(s) <= 3 for s in bahnen.values())
    assert "if (this.gestureRun.time >= this.gestureRun.seconds) { this.gestureRun = null;" in MORPH and "URGENT.has(state) ? 3 : 1" in MORPH  # und macht Platz, wenn es eilt


def test_in_ruhe_rechnet_nichts():
    assert "setInterval" not in JS + MORPH and "if (!goesOn || document.hidden) return;" in MORPH
    assert "return this.isFlowing && !isCalm ? 'ruhig' : '';" in MORPH  # nur der Persistent-Modus zieht weiter Farbe, mit weniger Bildern
    assert "prefers-reduced-motion" in MORPH and "element.isCalm = reducedMotion" in JS and MORPH.count("if (this.isCalm) return;") >= 3


def test_ohne_grafikkarte_bleibt_der_gezeichnete_tropfen():
    """Wie er danach wiederkommt, steht in test_grafik_seite.py."""
    assert "webglcontextlost" in MORPH and re.search(r"addEventListener\('weg', .*?activeBody = blob", JS, re.S) and "let activeBody = blob" in STAGE


def test_beim_zeichnen_sitzt_die_spitze_auf_der_tinte():
    spitze, klein = re.search(r"TIP_OFFSET = \[(-?\d+), (-?\d+)\], .*?SMALL_SCALE = ([\d.]+)", STAGE).groups()[:2], float(re.search(r"SMALL_SCALE = ([\d.]+)", STAGE)[1])
    assert int(spitze[0]) < 0 < int(spitze[1]) and float(re.search(r"#figur\.klein :is\(dirigent-morph,dirigent-aurora\)\{scale:([\d.]+)\}", CSS)[1]) == klein
    assert "releasePen();" in read_page("tafel.js")  # wer nicht mehr zeichnet, zieht sie wieder ein


MARKEN = read_page("marken.js")


def test_nach_einer_geste_laeuft_nur_eine_schleife():
    """stoss() am Ende einer Geste ruft wach(): Stünde laeuft dabei auf 0, liefe danach eine Schleife mehr, nach jedem Purzelbaum nochmals."""
    bild = MORPH[MORPH.index("onFrame(now) {"):MORPH.index("step(dt) {")]
    assert bild.index("this.step(dt)") < bild.index("would start a second loop this.frame = 0;") and "this.frame = 0; if (!this.gl)" not in bild
    assert "this.halt(); this.wake();" in MORPH  # auch beim Wiedersehen des Fensters wird die alte Schleife erst beendet


def test_auch_ein_abgebrochener_strich_laesst_die_spitze_los():
    """Sonst klebt die Figur an der Stelle: Kommt marke_lage oder marken_weg, während er zeichnet, oder ein Haken ohne Marke."""
    von_hand = MARKEN[MARKEN.index("async function drawByHand"):MARKEN.index("function setMark")]
    assert von_hand.index("await drawStroke(") < von_hand.index("movePen();") < von_hand.index("if (isStale())")
    assert ".then(() => { movePen(); pointAtMark(); })" in MARKEN[MARKEN.index("function showCheck("):]


def test_die_spitze_wird_beim_zeichnen_nicht_gekuerzt():
    x, y = map(int, re.search(r"TIP_OFFSET = \[(-?\d+), (-?\d+)\]", STAGE).groups())
    assert (x * x + y * y) ** .5 <= int(re.search(r"Math\.min\(1, (\d+) / length\)", JS)[1])


def test_purzelbaum_nur_beim_ueberlegen():
    """Er schlug ihn auch, während er klickte, zeichnete oder zwischen zwei Sätzen Luft holte."""
    from morph.common.activity import Activity
    post = []
    g = Activity(post.append)
    denkt = lambda: [p["an"] for p in post if p["art"] == "denkt"]  # noqa: E731
    g.begin("Erklär mir ein Triebwerk")
    g.does("screenshot")
    g.does("zeichne")
    g.thinks()
    g.does("erklaere")
    g.finish()
    assert denkt() == [True, False, True, False]
    js = read_page("morph.js")
    assert js.count("this.spinOnce()") == 1 and "thinks && this.ponderingSince >= 0" in js
