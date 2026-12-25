"""Der flüssige Körper der Figur (web/morph.js, web/figuren.js): was das Hauptprogramm dafür meldet, und dass die Bühne dabei sparsam bleibt."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import __main__ as haupt  # noqa: E402
from dirigent import buehne  # noqa: E402
from dirigent.hirn import Ergebnis  # noqa: E402
from test_fuehrung import haupt as bau  # noqa: E402

WEB = Path(buehne.__file__).parent / "web"
JS, CSS, MORPH, BLOB, STAGE = ((WEB / n).read_text(encoding="utf-8") for n in ("figuren.js", "figuren.css", "morph.js", "dirigent-blob.js", "buehne.js"))


def figur():
    d, _ = bau()
    d.weg = "api"
    d.k["gehirn"].update(modell="claude-sonnet-5-5", gruendlichkeit="low")
    d.figur.schlaeft = False
    d.buehne.post.clear()
    return d


def aussehen(d):
    d._modus_pruefen()
    d._modus_pruefen()  # zweimal: gesendet wird nur eine Änderung
    post = [p for p in d.buehne.post if p["art"] == "aussehen"]
    d.buehne.post.clear()
    assert len(post) <= 1
    return (post[0]["fable"], post[0]["stufe"]) if post else None


def test_im_alltag_sendet_sie_nichts():
    assert aussehen(figur()) is None


@pytest.mark.parametrize("stufe, wabern", [("low", None), ("medium", (False, 1)), ("xhigh", (False, 3)), ("max", (False, 4)), ("quatsch", None)])
def test_je_gruendlicher_desto_staerker(stufe, wabern):
    d = figur()
    d.k["gehirn"]["gruendlichkeit"] = stufe
    assert aussehen(d) == wabern


def test_fable_leuchtet_golden_lokal_nie():
    d = figur()
    d.k["gehirn"]["modell"] = "claude-fable-5-2"
    assert aussehen(d) == (True, 0)
    d.weg = "lokal"
    assert aussehen(d) == (False, 0)


def test_der_haken_kommt_nur_nach_einem_langen_auftrag_der_gelang():
    quelle = Path(haupt.__file__).read_text(encoding="utf-8")
    assert 'if e.art == "fertig" and (e.sekunden >= GESCHAFFT_AB_S or nur_ok(e.text)) and (self.werkzeuge.etwas_getan or not e.runden):' in quelle and quelle.count('{"art": "geschafft"}') == 2  # der zweite: nach einem Reflex, zu dem er nichts sagt
    assert haupt.GESCHAFFT_AB_S >= 10 and "sekunden" in Ergebnis.__dataclass_fields__


def test_die_buehne_bringt_ihn_mit_und_laedt_nichts_nach():
    seite = buehne.seite()
    assert "/*FIGUREN" not in seite and "/*MORPH*/" not in seite and "/*AURORA" not in seite and "customElements.define('dirigent-morph'" in seite and "customElements.define('dirigent-aurora'" in seite and "#figur.fluessig" in seite
    assert seite.index("DirigentBlob.umriss") < seite.index("const UMRISS =") < seite.index("morph = baue('morph')")  # er formt sich aus den bekannten Umrissen
    assert "http" not in JS + CSS + MORPH and "fetch(" not in MORPH and "eval(" not in MORPH


def test_der_fluessige_koerper_ersetzt_nur_den_tropfen_nicht_die_schilder():
    """Bis v7 verschwanden mit ihm auch die Runde im Persistent-Modus (#anlauf) und das Zeichen für einen verbundenen Chat. Auch der Punkt beim freien Reden (#merkt) bleibt."""
    regel = next(z for z in CSS.splitlines() if "display:none" in z)
    assert regel == "#figur.fluessig>:not(dirigent-morph,dirigent-aurora,#anlauf,#chatzeichen,#merkt){display:none!important}"
    html = (WEB / "buehne.html").read_text(encoding="utf-8")
    assert 'id="anlauf"' in html and 'id="chatzeichen"' in html and "#figur.fluessig>:is(#anlauf,#chatzeichen,#merkt){z-index:" in CSS


def test_schlafen_heisst_kein_stoppschild():
    d = figur()
    d.figur.schlaeft = True
    d._modus_pruefen()
    assert d.buehne.post[-1] == {"art": "aussehen", "fable": False, "stufe": 0, "schlaeft": True} and "!this.schlaeft" in MORPH


def test_er_bleibt_der_tropfen_mit_allem_was_man_kennt():
    zustaende = set(re.findall(r"'(\w+)'", re.search(r"const STATES = \[(.*?)\]", BLOB)[1]))
    hoehe = set(re.findall(r"(\w+):", re.search(r"const HOEHE = \{(.*?)\}", MORPH)[1]))
    licht = set(re.findall(r"(\w+): \[", re.search(r"const LICHT = \{(.*?)\}", MORPH)[1]))
    umriss = json.JSONDecoder().raw_decode(BLOB[BLOB.index("const R2 = ") + len("const R2 = "):])[0]["shape"]
    assert zustaende == hoehe == licht and zustaende <= set(umriss)
    for name in ("FRAGE", "MOND"):  # dieselben Lichtzeichen, Punkt für Punkt
        assert re.search(rf"const {name} = '(.*?)'", BLOB)[1] in MORPH
    for teil in ("uRing", "uFaden", "uSchild", "uFertig", "uBlitz"):  # Ringe, Stimmwelle, Stoppschild, Aufleuchten, Fehlerblitz
        assert MORPH.count(teil) >= 3, teil


def test_jede_geste_hat_ihre_bahn_und_endet_von_selbst():
    bahnen = dict(re.findall(r"^  (\w+): \{.*?\bs: ([\d.]+)", MORPH, re.M))
    benutzt = set(re.findall(r"morph\.geste\('(\w+)'", JS)) | set(re.findall(r"einmal\('\w+', !!d\.\w+, '(\w+)'", JS))
    assert benutzt and benutzt == set(bahnen) and all(float(s) <= 3 for s in bahnen.values())
    assert "if (this.g.t >= this.g.s) { this.g = null;" in MORPH and "EIL.has(da) ? 3 : 1" in MORPH  # und macht Platz, wenn es eilt


def test_in_ruhe_rechnet_nichts():
    assert "setInterval" not in JS + MORPH and "if (!weiter || document.hidden) return;" in MORPH
    assert "return this.fliesst && !r ? 'ruhig' : '';" in MORPH  # nur der Persistent-Modus zieht weiter Farbe, mit weniger Bildern
    assert "prefers-reduced-motion" in MORPH and "e.ruhig = ruhig" in JS and MORPH.count("if (this.ruhig) return;") >= 3


def test_ohne_grafikkarte_bleibt_der_gezeichnete_tropfen():
    """Wie er danach wiederkommt, steht in test_grafik_seite.py."""
    assert "webglcontextlost" in MORPH and re.search(r"addEventListener\('weg', .*?leib = blob", JS, re.S) and "let leib = blob" in STAGE


def test_beim_zeichnen_sitzt_die_spitze_auf_der_tinte():
    spitze, klein = re.search(r"SPITZE = \[(-?\d+), (-?\d+)\], KLEIN = ([\d.]+)", STAGE).groups()[:2], float(re.search(r"KLEIN = ([\d.]+)", STAGE)[1])
    assert int(spitze[0]) < 0 < int(spitze[1]) and float(re.search(r"#figur\.klein :is\(dirigent-morph,dirigent-aurora\)\{scale:([\d.]+)\}", CSS)[1]) == klein
    assert "loslassen();" in (WEB / "tafel.js").read_text(encoding="utf-8")  # wer nicht mehr zeichnet, zieht sie wieder ein


MARKEN = (WEB / "marken.js").read_text(encoding="utf-8")


def test_nach_einer_geste_laeuft_nur_eine_schleife():
    """stoss() am Ende einer Geste ruft wach(): Stünde laeuft dabei auf 0, liefe danach eine Schleife mehr, nach jedem Purzelbaum nochmals."""
    bild = MORPH[MORPH.index("\n  bild(t) {"):MORPH.index("\n  rechne(dt) {")]
    assert bild.index("this.rechne(dt)") < bild.index("this.laeuft = 0;  //") and "this.laeuft = 0; if (!this.gl)" not in bild
    assert "this.halt(); this.wach();" in MORPH  # auch beim Wiedersehen des Fensters wird die alte Schleife erst beendet


def test_auch_ein_abgebrochener_strich_laesst_die_spitze_los():
    """Sonst klebt die Figur an der Stelle: Kommt marke_lage oder marken_weg, während er zeichnet, oder ein Haken ohne Marke."""
    von_hand = MARKEN[MARKEN.index("async function vonHand"):MARKEN.index("function setze1")]
    assert von_hand.index("await ziehe(") < von_hand.index("stift();") < von_hand.index("if (still())")
    assert ".then(() => { stift(); zeigeHin(); })" in MARKEN[MARKEN.index("function haken("):]


def test_die_spitze_wird_beim_zeichnen_nicht_gekuerzt():
    x, y = map(int, re.search(r"SPITZE = \[(-?\d+), (-?\d+)\]", STAGE).groups())
    assert (x * x + y * y) ** .5 <= int(re.search(r"Math\.min\(1, (\d+) / l\)", JS)[1])


def test_purzelbaum_nur_beim_ueberlegen():
    """Er schlug ihn auch, während er klickte, zeichnete oder zwischen zwei Sätzen Luft holte."""
    from dirigent.gerade import Gerade
    post = []
    g = Gerade(post.append)
    denkt = lambda: [p["an"] for p in post if p["art"] == "denkt"]  # noqa: E731
    g.beginne("Erklär mir ein Triebwerk")
    g.tut("screenshot")
    g.tut("zeichne")
    g.denkt()
    g.tut("erklaere")
    g.ende()
    assert denkt() == [True, False, True, False]
    js = (WEB / "morph.js").read_text(encoding="utf-8")
    assert js.count("this.dreheDich()") == 1 and "denkt && this.ueberlegt >= 0" in js
