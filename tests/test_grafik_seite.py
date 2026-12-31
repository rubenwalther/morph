"""Verliert die Grafikkarte ihre Flächen (Treiber neu gestartet, PC aufgewacht), kommt alles von selbst wieder: Figur, Modell, Lupe, auch die Figur in der App. Und abgelegte Figuren geben ihre Fläche zurück. An der
echten Seite in Chromium unter Linux: Der Verlust ist echt (WEBGL_lose_context), der Treiber von Windows ist es nicht."""
import json
import os
from pathlib import Path

import pytest

import buehne_im_browser as bb
from morph.overlay import stage
from test_bedienung_seite import browser  # noqa: F401

# GL: jede Fläche, die je verlangt wurde. ZU: Die Karte gibt gerade keine her. VOR: So viel geht die Uhr der Seite vor, dann dauert ein langer Ausfall im Test nicht lange
MITSCHRIFT = """<script>window.GL = []; window.VOR = 0; performance.now = (alt => () => alt.call(performance) + VOR)(performance.now); window.requestAnimationFrame = (alt => f => alt(t => f(t + VOR)))(requestAnimationFrame); window.ZU = %s; HTMLCanvasElement.prototype.getContext = (alt => function (art, ...a) {
  if (art !== 'webgl2') return alt.call(this, art, ...a); if (window.ZU) return null; const g = alt.call(this, art, ...a); if (g && !GL.includes(g)) GL.push(g); return g; })(HTMLCanvasElement.prototype.getContext);</script>"""
LEBT = "GL.filter(g => !g.isContextLost()).length"
VERLUST = "(() => { for (const g of GL) if (!g.isContextLost()) g.getExtension('WEBGL_lose_context').loseContext(); })()"
GEMALT = """(() => { const m = document.querySelector('dirigent-morph, dirigent-aurora'); if (!m || !m.gl) return 0; m.draw(); const g = m.gl, c = m.canvas, p = new Uint8Array(c.width * c.height * 4); g.readPixels(0, 0, c.width, c.height, g.RGBA, g.UNSIGNED_BYTE, p);
  let n = 0; for (let i = 3; i < p.length; i += 4) n += p[i] > 200; return n; })()"""


@pytest.fixture
def neu(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    echt, alle = stage.page, []

    def bau(zu=False, **mehr):
        monkeypatch.setattr(bb.stage, "page", lambda *a: echt(*a).replace('<script type="module">', MITSCHRIFT % json.dumps(zu) + '<script type="module">', 1))
        alle.append(s := bb.ImBrowser(browser, 1100, 700, **mehr))
        s.warte(600)
        return s
    yield bau
    for s in alle:
        fehler = list(s.fehler)
        s.zu()
        assert not fehler


def grafik(s): return [json.loads(z[len(stage.GRAPHICS):]) for z in s.roh if z.startswith(stage.GRAPHICS)]
def da(s, wer): return s.bis(f"!!document.querySelector('{wer}')?.works", 5000) or True


@pytest.mark.parametrize("wer", ["morph", "aurora"])
def test_nach_einem_neustart_des_treibers_steht_die_figur_wieder_da_mit_allem_was_sie_zeigt(neu, wer):
    s = neu()
    if wer == "aurora":
        s.send(art="leiste", links=0, oben=0, unten=652, voll=False)
        s.send(art="skin", wer="aurora", bewegung="strom", look="aurora")
        s.warte(900)
    e = f"document.querySelector('dirigent-{wer}')"
    s.send(art="modus", schwarm=2)
    vorher = s.figure()
    belegt = os.environ.get("BELEGE")
    if belegt:
        s.bild(Path(belegt) / f"v92i-grafik_{wer}_1_vorher.png")
    s.js(VERLUST)
    s.warte(60)
    assert not s.js(f"!!{e}") and s.js(GEMALT) == 0  # derweil der gezeichnete Tropfen, und er bleibt, wo sie war
    assert s.figure() == pytest.approx(vorher, abs=3)
    if belegt:
        s.bild(Path(belegt) / f"v92i-grafik_{wer}_2_verloren.png")
    s.send(art="zustand", zustand="listening")  # was unterdessen kommt, geht nicht verloren
    da(s, f"dirigent-{wer}")
    s.warte(1200)
    assert s.js(GEMALT) > 1500 and s.js(f"[{e}.state, {e}.helperCount ?? {e}._helperCount]") == ["listening", 2] and s.js(LEBT) == 1
    if wer == "aurora":
        assert s.js(f"{e}.look") == "aurora" and s.figure() == pytest.approx(vorher, abs=3)
    if belegt:
        s.bild(Path(belegt) / f"v92i-grafik_{wer}_3_wieder_da.png")
    zeilen = grafik(s)
    assert [z["was"] for z in zeilen] == ["grafikkarte", "kontext_weg", "kontext_da"] and zeilen[1] == {"was": "kontext_weg", "flaeche": "figur", "lebend": 0} and zeilen[2]["lebend"] == 1 and zeilen[0]["karte"]
    assert json.loads(s.js(stage.PULSE))["ausfall"]["weg"] == 1


def test_gibt_die_karte_lange_nichts_her_versucht_sie_es_weiter(neu):
    """Auch, wenn sie schon beim Laden nichts hergab: Eine Bühne, die mitten im Neustart des Treibers aufgeht, bliebe sonst flach."""
    s = neu(zu=True)
    s.send(art="skin", wer="aurora")
    s.send(art="zustand", zustand="thinking")
    s.warte(1500)
    assert not s.js("!!document.querySelector('dirigent-morph, dirigent-aurora')") and s.js("GL.length") == 0
    s.js("window.ZU = false")
    da(s, "dirigent-aurora")
    s.warte(300)
    assert s.js("document.querySelector('dirigent-aurora').state") == "thinking" and s.js(GEMALT) > 300 and s.js(LEBT) == 1


def test_nimmt_sie_die_flaeche_immer_wieder_weg_wird_es_kein_flackern(neu):
    s = neu()
    s.js("""(() => { window.MAL = 0; new MutationObserver(l => { for (const m of l) for (const e of m.addedNodes) if (e.works) { MAL++; setTimeout(() => e.gl && e.gl.getExtension('WEBGL_lose_context').loseContext(), 20); } }).observe(document.getElementById('figur'), { childList: true }); })()""")
    s.js(VERLUST)
    s.warte(5000)
    assert 3 <= s.js("MAL") <= 5


def test_abgelegte_figuren_geben_ihre_flaeche_gleich_zurueck(neu):
    s = neu()
    for n in range(6):
        s.send(art="skin", wer="morph" if n % 2 else "aurora")
        s.warte(150)
        assert s.js(LEBT) == 1
    assert s.js("GL.length") == 7 and [z["was"] for z in grafik(s)] == ["grafikkarte"]  # gewollt: Das ist kein Verlust
    assert json.loads(s.js(stage.PULSE))["ausfall"]["weg"] == 0


VOLL = "(() => { const c = document.querySelector('#tafel foreignObject canvas'), p = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < p.length; i += 4) n += p[i] > 100; return n; })()"
STAND = "[...document.querySelectorAll('#tafel > *')].findLast(g => g.model).model.snapshot()"


def zeichne(s, nr="m1", sofort=True, **mehr):
    from morph.graphics import motion
    from morph.overlay.board import prepare_shape
    m = prepare_shape({"form": "modell", "text": "Welle", "teile": [{"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 14, "text": "Welle", "farbe": "gelb", **mehr}]})
    if mehr:
        m["lauf"] = motion.run_order(m["teile"]) | {"an": True}
    m |= {"nr": nr, "x": 90, "y": 130, "x2": 670, "y2": 490, "m": [round(v, 3) for v in m.pop("mass")[:2]]}
    s.send(art="zeichne", formen=[{"form": "tafel", "nr": "t" + nr, "text": "Seite", "x": 60, "y": 60, "x2": 700, "y2": 520}, m], dauer_ms=600000, bleibt=True, sofort=sofort)
    s.warte(1500)


def dreht_weich(s):
    """Ein Standbild springt um genau ein Viertel, ein Modell dreht sich."""
    von = s.js(STAND + ".turn")
    s.send(art="raum", drehe=True)
    s.bis(f"Math.abs({STAND}.turn - {von}) > .05")
    return abs(s.js(STAND + ".turn") - von) < 1.5


@pytest.mark.parametrize("lange", [False, True], ids=["gleich", "erst_nach_einer_weile"])
def test_ein_ruhendes_modell_zeichnet_sich_nach_dem_verlust_neu(neu, lange):
    s = neu()
    zeichne(s)
    vorher = s.js(VOLL)
    assert vorher > 1000 and s.js(LEBT) == 2
    s.js("(() => { const c = document.querySelector('#tafel foreignObject canvas'); c.getContext('2d').clearRect(0, 0, c.width, c.height); })()")  # auch das Bild auf der Tafel liegt auf der Grafikkarte und ist dann leer
    s.js(f"window.ZU = {json.dumps(lange)}")
    s.js(VERLUST)
    if lange:
        s.warte(1200)
        assert s.js(VOLL) == 0
        s.js("window.ZU = false")
    s.bis("GL.filter(g => !g.isContextLost()).length === 2")
    s.warte(900)
    assert s.js(VOLL) == pytest.approx(vorher, rel=.05) and sorted(z.get("flaeche", "") for z in grafik(s) if z["was"] == "kontext_da") == ["figur", "modell"]


def test_dauert_der_ausfall_lange_steht_ein_standbild_da_und_danach_wieder_das_modell(neu):
    s = neu()
    zeichne(s)
    vorher = s.js(VOLL)
    assert dreht_weich(s)
    s.js("(() => { const c = document.querySelector('#tafel foreignObject canvas'); c.getContext('2d').clearRect(0, 0, c.width, c.height); window.ZU = true; })()")
    s.js(VERLUST)
    s.bis(VOLL + " > 1000", 5000)  # die Tafel bleibt nicht leer
    if os.environ.get("BELEGE"):
        s.warte(1500)
        s.bild(Path(os.environ["BELEGE"]) / "v92i-grafik_modell_im_langen_ausfall.png")
    s.js("window.VOR += 90000")
    s.warte(700)
    s.js("window.ZU = false")
    s.bis(LEBT + " === 2", 8000)
    s.warte(400)
    assert dreht_weich(s) and s.js(VOLL) == pytest.approx(vorher, rel=.25)
    if os.environ.get("BELEGE"):
        s.bild(Path(os.environ["BELEGE"]) / "v92i-grafik_modell_nach_langem_ausfall.png")
    # Each of the two asks the card by its own clock, so either may be back first
    assert sorted(z["flaeche"] for z in grafik(s) if z["was"] == "kontext_da") == ["figur", "modell"]


@pytest.mark.parametrize("sofort", [True, False], ids=["steht_gleich", "baut_sich_auf"])
def test_ein_modell_aus_dem_ausfall_wird_danach_lebendig_und_tut_was_man_wollte(neu, sofort):
    """Es war das erste überhaupt: Dass die Karte nur gerade nichts hergibt, sieht man ihm nicht an."""
    s = neu()
    s.js("window.ZU = true")
    s.js(VERLUST)
    s.warte(200)
    zeichne(s, sofort=sofort, lauf="dreht")
    s.warte(300)
    assert s.js(LEBT) == 0 and s.js(VOLL) > 1000  # derweil das Standbild
    s.js("window.ZU = false")
    s.bis(LEBT + " === 2", 8000)
    s.bis(f"Object.values({STAND}.run.trains).some(z => z.speed > .2)", 6000)  # es sollte laufen, also läuft es
    assert dreht_weich(s)
    s.send(art="wischen")
    s.warte(600)
    zeichne(s, "m2")
    assert dreht_weich(s) and s.js(LEBT) == 2


def test_ein_standbild_malt_sich_neu_wenn_auch_seine_eigene_flaeche_weg_war(neu):
    """Stirbt der Prozess der Grafikkarte, verliert auch das gewöhnliche Bild auf der Tafel seinen Inhalt; rund eine halbe Sekunde danach sagt der Browser Bescheid (nachgemessen, hier nachgestellt)."""
    s = neu(zu=True)
    zeichne(s)
    s.bis(VOLL + " > 1000")
    s.js("(() => { const c = document.querySelector('#tafel foreignObject canvas'); c.getContext('2d').clearRect(0, 0, c.width, c.height); c.dispatchEvent(new Event('contextrestored')); })()")
    s.bis(VOLL + " > 1000", 4000)


def test_verliert_es_seine_flaeche_mitten_im_uebersetzen_der_shader_kommt_es_trotzdem_wieder(neu):
    """Das sieht aus wie eine Karte, die diese Shader nicht kann."""
    s = neu()
    s.js("""(() => { window.MITTEN = true; const p = WebGL2RenderingContext.prototype; p.linkProgram = (alt => function (q) { if (MITTEN) { MITTEN = false; this.getExtension('WEBGL_lose_context').loseContext(); } return alt.call(this, q); })(p.linkProgram); })()""")
    zeichne(s)
    s.bis("!MITTEN && " + LEBT + " === 2")
    assert dreht_weich(s)


def test_nimmt_sie_nur_dem_modell_die_flaeche_immer_wieder_weg_wartet_es_lange_und_kommt_doch_wieder(neu):
    """Vielleicht ist das Modell selbst schuld: Dann startete der Treiber mit jedem Versuch neu, und der ganze Bildschirm stünde."""
    s = neu()
    s.js("setInterval(() => { if (!window.GENUG) for (const g of GL.slice(1)) if (!g.isContextLost()) g.getExtension('WEBGL_lose_context').loseContext(); }, 30)")
    zeichne(s)
    s.bis("GL.length === 4 && " + VOLL + " > 1000")
    s.js("window.GENUG = true")
    s.js("document.querySelector('dirigent-morph').gl.getExtension('WEBGL_lose_context').loseContext()")
    s.bis(LEBT + " === 1")
    s.warte(2500)
    assert s.js("GL.length") == 5 and s.js(LEBT) == 1 and s.js(VOLL) > 1000  # die Figur ist wieder da, das Modell steht als Standbild
    s.js("window.VOR += 120000")
    s.send(art="wischen")
    s.warte(600)
    zeichne(s, "m2")
    assert dreht_weich(s) and s.js(LEBT) == 2


@pytest.mark.parametrize("nur_sie", [True, False], ids=["nur_die_lupe", "alles"])
def test_auch_das_glas_der_lupe_kommt_wieder(neu, nur_sie):
    from test_aurora_arbeit_seite import marke
    s = neu()
    s.send(art="skin", wer="aurora")
    s.warte(900)
    s.send(art="marken", setze=[marke()], weg=[], leise=[], dauer_ms=60000)
    s.bis("!!document.querySelector('.lupe.glas canvas')")
    s.warte(3200)  # zuerst läuft noch das Licht über die Stelle
    mitte = "(() => { const c = document.querySelector('.lupe.glas canvas'); return c ? [...c.getContext('2d').getImageData(c.width >> 1, c.height >> 1, 1, 1).data] : null; })()"
    vorher = s.js(mitte)
    assert vorher[3] == 255 and s.js(LEBT) == 2
    s.js("(() => { const c = document.querySelector('.lupe.glas canvas'); c.getContext('2d').clearRect(0, 0, c.width, c.height); })()")
    s.js("GL.at(-1).getExtension('WEBGL_lose_context').loseContext()" if nur_sie else VERLUST)
    s.warte(1500)
    assert s.js(mitte) == pytest.approx(vorher, abs=2) and s.js(LEBT) == 2
    assert {z["flaeche"] for z in grafik(s) if z["was"] == "kontext_da"} == ({"lupe"} if nur_sie else {"figur", "lupe"})
    s.send(art="skin", wer="morph")
    s.warte(300)
    assert s.js(LEBT) == 1  # die Lupe von Morph braucht keine


def test_auch_die_figur_in_der_app_kommt_wieder(browser):  # noqa: F811
    from test_app_seiten import APP
    pg = browser.new_page(viewport={"width": 900, "height": 640})
    try:
        pg.goto(f"{(APP / 'app.html').as_uri()}#beispiel/start")
        pg.wait_for_timeout(900)
        assert pg.evaluate("!!document.querySelector('dirigent-morph')?.works")
        pg.evaluate("document.querySelector('dirigent-morph').gl.getExtension('WEBGL_lose_context').loseContext()")
        pg.wait_for_timeout(60)
        assert pg.evaluate("!document.querySelector('dirigent-morph') && !!document.querySelector('.figur svg')")
        pg.wait_for_timeout(1000)
        assert pg.evaluate("document.querySelectorAll('.figur > *').length === 1 && !!document.querySelector('.figur > dirigent-morph')?.works && document.querySelector('dirigent-morph').frame > 0")
    finally:
        pg.close()
