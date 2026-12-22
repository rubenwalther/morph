"""Räumliche Modelle und Beschriftung: was tafel.py prüft und ergänzt, und dass Bühne und Prüfung dieselben Körper kennen."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from dirigent import tafel, weiche
from dirigent.tafel import KOERPER, TafelFehler, bereite, gibt_stelle
from dirigent.werkzeuge import EIGENE, kurzfassung, zeichenzeit

WEB = Path(tafel.__file__).parent / "web"
JS = (WEB / "modell.js").read_text(encoding="utf-8")
WELLE = {"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 3, "text": "Welle", "ganz": True}
RAD = {"art": "schaufeln", "punkte": [[0, 0, 0], [6, 0, 0]], "r": 30, "r2": 5, "anzahl": 400, "mal": 3, "schritt": [8, 0, 0], "text": "Rad"}


def modell(*teile, **mehr):
    return bereite({"form": "modell", "text": "Turbine", "teile": list(teile), **mehr})


def test_jeder_koerper_wird_auch_gezeichnet():
    gezeichnet = set(re.findall(r"^  (\w+)\(m, t\)", JS, re.M))
    assert gezeichnet == set(KOERPER)


def test_ein_modell_kommt_ganz_auf_die_tafel():
    g = modell(WELLE, RAD, schnitt="viertel")
    welle, rad = g["teile"]
    assert g["schnitt"] == "viertel" and welle["ganz"] and "ganz" not in rad
    assert (rad["r"], rad["r2"], rad["anzahl"], rad["mal"]) == (5, 30, 48, 3)  # vertauschte Radien und zu viele Schaufeln werden gerichtet
    assert g["blick"] == [-32.0, 22.0] and 8 < g["mass"][0] < 60 and 7 < g["mass"][1] < 40
    assert zeichenzeit(g) > 2 and kurzfassung(g) == "Welle; Rad"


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
    with pytest.raises(TafelFehler, match=grund):
        modell(teil)
    with pytest.raises(TafelFehler, match="braucht teile"):
        modell()


def test_ein_teil_laesst_sich_beim_erklaeren_hervorheben():
    g = modell(WELLE, RAD)
    assert gibt_stelle(g, "welle") and gibt_stelle(g, "z2") and not gibt_stelle(g, "z3") and not gibt_stelle(g, "Gondel")


def test_claude_kennt_die_koerper():
    zeichne = next(w for w in EIGENE if w["name"] == "zeichne")
    formen = zeichne["input_schema"]["properties"]["formen"]["items"]["properties"]
    assert set(KOERPER) <= set(formen["teile"]["items"]["properties"]["art"]["enum"]) and "modell" in formen["form"]["enum"]
    assert all(k in str(EIGENE) for k in KOERPER)


def test_nur_eine_grafikflaeche_und_in_ruhe_kein_bild():
    # Zu viele Grafikflächen, und der Browser gibt die der Figur auf; nach dem Schwingen rechnet nichts mehr
    assert JS.count("getContext('webgl2'") == 1 and "if (!g.isConnected) { o.frei(); return; }" in JS and "if (tot) return;" in JS
    assert "if (!gebaut || r < 1 || rest > 0 && !ruhig && !starr || unruhig) laeuft = requestAnimationFrame(takt);" in JS


@pytest.mark.parametrize("punkte", [[[0, 0, 0], [1, 1, 1], [2, 2, 2]], [[1, 1, 1]] * 3, [[0, 0], [4, 4], [4, 0], [0, 4]]])
def test_eine_platte_ohne_flaeche_wird_erklaert(punkte):
    with pytest.raises(TafelFehler, match="Fläche"):  # sonst stünde eine leere Tafel da
        modell({"art": "platte", "punkte": punkte})
    assert modell({"art": "platte", "punkte": [[90000, 0, 0], [90004, 0, 0], [90004, 4, 0]]})


def test_zu_feine_modelle_halten_die_buehne_nicht_an():
    viele = {"art": "kugel", "punkte": [[0, 0, 0]], "r": 5, "mal": 24, "schritt": [1, 0, 0]}
    assert modell(*[viele] * 10)
    with pytest.raises(TafelFehler, match="zu fein"):  # 2,5 Millionen Dreiecke
        modell(*[viele] * 40)


def test_speicher_und_verlorene_grafikflaeche():
    # Gewischt heisst freigegeben, auch wenn das Modell schon stillsteht; nach einem verlorenen Kontext zeichnet das nächste Bild auf einer neuen Fläche
    assert "e.modell.frei()" in JS and "wache3.observe(tafel, { childList: true })" in JS and "maler3.b = maler3.h = 0; flaeche3(maler3, 1, 1)" in JS
    assert "const A = starr ? null : maler();" in JS and "if (M.b >= b && M.h >= h) return;" in JS


def test_die_suche_nach_platz_hat_eine_grenze():
    tafel_js = (WEB / "tafel.js").read_text(encoding="utf-8")
    assert "const bis = performance.now() + 500;" in tafel_js and "if (performance.now() < bis) w.ort = suche(" in tafel_js


def test_zahnrad_linse_und_viele_wiederholungen():
    g = modell({"art": "zahnrad", "punkte": [[0, 0, 0], [0, 0, 5]], "r": 20, "r2": 25, "anzahl": 200}, {"art": "kugel", "punkte": [[0, 0, 0], [1, 0, 0]], "r": 9, "r2": 3},
               {"art": "quader", "punkte": [[0, 0, 0], [1, 1, 1]], "mal": 500, "um": [[0, 0, 0], [0, 0, 1]]})
    rad, linse, zaehne = g["teile"]
    assert rad["anzahl"] == 80 and rad["r2"] == 25 and linse["r2"] == 3 and len(linse["punkte"]) == 2 and zaehne["mal"] == 60


def test_zerlegt_bekommt_mehr_tafel_und_zwei_reihen():
    ganz, offen = modell(WELLE, RAD), modell(WELLE, RAD, zerlegt=True)
    assert offen["zerlegt"] and offen["mass"][0] * offen["mass"][1] != ganz["mass"][0] * ganz["mass"][1]
    assert "reihen = [this.teile.filter(huelle), this.teile.filter(t => !huelle(t))]" in JS  # Hüllen über dem, was in ihnen steckt


def test_ohne_blick_sucht_die_buehne_den_besten():
    assert modell(WELLE)["blick_frei"] is True and modell(WELLE, blick=[10, 5])["blick_frei"] is False and "f.blick_frei" in JS


def test_viele_woerter_bekommen_mehr_tafel():
    def skizze(n):
        return bereite({"form": "skizze", "teile": [{"art": "kreis", "punkte": [[10 * i, 0]], "r": 4, "text": f"Teil {i}"} for i in range(12)][:n] + [{"art": "linie", "punkte": [[0, 0], [120, 60]]}]})
    assert skizze(12)["mass"][0] > skizze(4)["mass"][0] * 1.3


def test_das_stehende_modell_folgt_auf_zuruf():
    from test_tor import bau
    w = bau()
    letzte = lambda: {k: v for k, v in w.buehne.post[-1].items() if k != "dauer_ms"}  # noqa: E731
    assert not w.modell_da() and not w.modell_aendern("drehe")
    w._w_zeichne([{"form": "modell", "text": "Turbine", "teile": [WELLE, RAD]}], dauer_s=300)
    assert w.modell_da()
    for was, wert, soll in (("schneide", "", {"schnitt": "viertel", "zerlegt": False}), ("zerlege", "", {"schnitt": "", "zerlegt": True}), ("von", "oben", {"blick": [0.0, 80.0], "blick_frei": False}), ("ganz", "", {"schnitt": "viertel", "zerlegt": False})):
        assert w.modell_aendern(was, wert) and letzte() == {"art": "raum", "aendern": soll} and w.buehne.post[-1]["dauer_ms"] >= 60000
    assert w.zeichnungen[-1][2]["blick"] == [0.0, 80.0] and w.zeichnungen[-1][2]["zerlegt"] is False  # zieht die Tafel um, bleibt es so
    assert w.modell_aendern("drehe") and letzte() == {"art": "raum", "drehe": True}
    for was, schnitt in (("schneide", "viertel"), ("zerlege", ""), ("zerlege", ""), ("ganz", "viertel"), ("ganz", "")):  # erst zurück zum Schnitt, dann ganz zu
        assert w.modell_aendern(was) and w.buehne.post[-1]["aendern"]["schnitt"] == schnitt
    w.wische_alles()
    assert not w.modell_da()


@pytest.mark.parametrize(("satz", "was"), [("Dreh es", "drehe"), ("Rotate it", "drehe"), ("Schneid das Modell auf", "schneide"), ("Cut it open", "schneide"), ("Zieh es auseinander", "zerlege"), ("Take it apart", "zerlege"),
                                           ("Setz es wieder zusammen", "ganz"), ("Zeig es von oben", "von"), ("From behind", "von"),
                                           ("Kannst du das Modell drehen", "drehe"), ("Can you rotate it", "drehe"), ("Dreh es einmal herum", "drehe"), ("Zeig den Querschnitt", "schneide"), ("Explosionsansicht", "zerlege"), ("Zieh die Teile auseinander", "zerlege"),
                                           ("Zusammensetzen", "ganz"), ("View from above", "von"), ("Draufsicht", "von")])
def test_saetze_zum_modell(satz, was):
    b = weiche.verstehe(satz)
    assert (b.art, b.teile[0]) == ("raum", was)


@pytest.mark.parametrize("satz", ["Mach es zu", "Mach das auf", "Close it", "Turn it off", "Turn it up", "Dreh das Bild", "Dreh die Lautstärke auf", "Von oben nach unten lesen", "Schneid das Video", "Zeig mir das", "From the top", "From the top again", "Zeig mir das nochmal von vorne", "Im Schnitt"])
def test_gewoehnliche_saetze_meinen_nicht_das_modell(satz):
    assert weiche.verstehe(satz).art != "raum"


def test_zuruf_bewegt_sich_auch_nach_stopp_und_umzug_und_das_hohlrad_hat_einen_rand():
    # still() der alten Zeichnung gilt nach Stopp oder Umzug für immer, der Umbau spränge
    assert "still = () => k0 !== kapitel || l0 !== geleert || u0 !== lektionGeleert;" in JS and "dreh: o.jetzt ?? o.dreh" in JS
    assert "rand = Math.max(t.r2, t.r + 1.2 * modul)" in JS  # sonst durchstiessen die Zähne den Aussenrand


def rechne(ausdruck, web=WEB):
    """Der Teil von modell.js, der nur rechnet, in node: dieselben Netze wie auf der Bühne, ohne Grafikkarte."""
    js = (web / "modell.js").read_text(encoding="utf-8")
    teil = js[js.index("const V = {"):js.index("let zuletzt3")]
    js = "const klemme = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b)); class MutationObserver { constructor() {} }\n" + teil + f"\nconsole.log(JSON.stringify({ausdruck}));"
    lauf = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert lauf.returncode == 0, lauf.stderr[-600:]
    return json.loads(lauf.stdout)


mit_node = pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")


@mit_node
def test_eine_leitung_bleibt_ueberall_gleich_dick():
    """Bog der Weg genau in die Richtung des Querschnitts hinein, blieb vom Rohr ab dort nur ein Punkt: Der Rest der Linie war unsichtbar."""
    wege = [[[0, 0, 0], [10, 0, 0], [0, 0, 10]], [[0, 0, 0], [0, 10, 0], [0, 0, 10]], [[0, 0, 0], [10, 0, 0], [10, 0, 10], [0, 0, 10]], [[0, 0, 0], [10, 0, 0], [0, 0, 0], [5, 5, 0]], [[0, 0, 0], [0, 0, 0], [4, 1, 0]]]
    flaechen = rechne(f"""{json.dumps(wege)}.map(weg => {{ const m = koerper({{ art: 'linie', punkte: weg, r: 1 }}); return weg.map((p, i) => {{
        const q = m.p.slice(i * 9, i * 9 + 8).map(e => V.weg(e, p)); return V.lang(q.reduce((s, a, j) => V.dazu(s, V.kreuz(a, q[(j + 1) % 8])), [0, 0, 0])) / 2; }}); }})""")
    assert all(abs(f - 2 ** 1.5) < 0.01 for weg in flaechen for f in weg)


@mit_node
@pytest.mark.parametrize("mass", [9000, 1, 0.00005])
def test_sehr_grosse_und_sehr_kleine_modelle_rechnet_die_grafikkarte_richtig(mass):
    """Tiefe und Richtung liegen in halber Genauigkeit (bis 65504): Darüber zeigten die Namen ins Leere."""
    g = modell({"art": "quader", "punkte": [[-50 * mass, -20 * mass, -20 * mass], [50 * mass, 20 * mass, 20 * mass]], "text": "Kasten"}, {"art": "kugel", "punkte": [[0, 30 * mass, 0]], "r": 15 * mass, "mal": 2, "schritt": [9 * mass, 0, 0], "text": "Ball"}, blick=[0, 0])
    radius, halb, dreiecke = rechne(f"(m => [m.radius, m.halb, m.teile.map(t => t.m.i.length)])(new Modell({json.dumps(g)}))")
    assert 1 < radius < 2000 and abs(halb[0] / halb[1] - rechne(f"(m => m.halb[0] / m.halb[1])(new Modell({json.dumps(modell(*[{**t, 'punkte': [[v / mass for v in p] for p in t['punkte']], 'r': t['r'] / mass, **({'schritt': [9, 0, 0]} if 'schritt' in t else {})} for t in g['teile']], blick=[0, 0]))}))")) < 0.01
    assert dreiecke[0] == 36 and dreiecke[1] > 1000


@mit_node
def test_aufgeschnitten_liegt_das_innere_vorn_egal_in_welcher_reihenfolge():
    kugeln = [{"art": "kugel", "punkte": [[0, 0, 0]], "r": r, "text": n} for r, n in ((10, "Kern"), (24, "Kruste"), (20, "Mantel"))]
    for folge in (kugeln, kugeln[::-1]):
        rang = rechne(f"Object.fromEntries(new Modell({json.dumps(modell(*folge, schnitt='viertel'))}).teile.map(t => [t.t.text, t.rang]))")
        assert rang["Kruste"] < rang["Mantel"] < rang["Kern"]
    assert "- uRang * 2e-6" in JS and "gl.uniform1f(P.u.uRang, t.rang)" in JS


@mit_node
@pytest.mark.parametrize("zahl", [1, 2, 3, 20])
def test_ein_winziger_strich_hat_eine_stelle_fuer_seine_bezugslinie(zahl):
    tafel_js = (WEB / "tafel.js").read_text(encoding="utf-8")
    zeile = next(z for z in tafel_js.split("\n") if z.startswith("const mittleres = "))
    lauf = subprocess.run(["node", "-e", f"{zeile} console.log(mittleres(Array.from({{ length: {zahl} }}, (_, i) => [i, 0]), [7, 7]).length)"], capture_output=True, text=True, timeout=60)
    assert int(lauf.stdout) >= 1 and "mittleres(hin.slice(von), mitte)" in tafel_js


def test_ein_modell_das_schon_weg_ist_legt_nichts_mehr_auf_die_grafikkarte():
    assert "if (!g.isConnected) return;  // inzwischen einzeln weggenommen oder verblasst" in JS and "const zeig = dreh => {\n    if (!g.isConnected) return;" in JS
    assert JS.index("tot = true; cancelAnimationFrame(laeuft)") < JS.index("if (f.zerlegt && d.zerlegt === false && !starr && !ruhig)")  # sonst bewegten zwei zugleich dasselbe Modell, und es zitterte


def test_verliert_die_grafikkarte_ihre_flaeche_zeigt_das_standbild_wieder_das_ganze():
    assert "starr = true; ohneLupe();" in JS and "o.wo = o.mitte; o.lupe = o.nah = 1;" in JS
    assert "verluste3.length > 2 ? null : undefined" in JS and "maler3.c === c" in JS  # der Verlust einer alten Fläche nimmt nicht die neue mit


def test_auseinander_nehmen_geht_erst_zurueck_zum_ganzen():
    from test_tor import bau
    w = bau()
    w._w_zeichne([{"form": "modell", "text": "Turbine", "teile": [WELLE, RAD]}])
    w.modell_aendern("zoom", "welle")
    assert w.modell_aendern("zerlege") and w.buehne.post[-1]["aendern"]["zoom"] == 0 and not w.modell_da("zoom")
    assert "d.zerlegt && tiefe" in JS and "this.fest = dabei;" in JS


@mit_node
def test_beim_zusammensetzen_bleibt_das_modell_in_der_mitte_der_tafel():
    """Zerlegt liegt die Hülle in einer eigenen Reihe: Setzte es sich zusammen, rutschte es unten aus der Tafel und sprang danach zurück."""
    teile = [WELLE, {"art": "zylinder", "punkte": [[-30, 0, 0], [38, 0, 0]], "r": 20, "innen": 18, "text": "Hülle"}, {"art": "zylinder", "punkte": [[0, 0, 0], [14, 0, 0]], "r": 14, "innen": 8, "text": "Kammer"}]
    zu, offen, ganz = rechne(f"(z => [z.zu, z.mitte, new Modell({json.dumps(modell(*teile))}).mitte])(new Modell({json.dumps(modell(*teile, zerlegt=True))}))")
    assert zu == pytest.approx(ganz) and abs(offen[1] - ganz[1]) > 10
    assert "zu = tiefe ? von : o.zu" in JS and "wo: o.wo, echt" in JS
