"""«Es sieht aus, als würden dunkle Quadrate es auffressen, eine Millisekunde». Beim Umblättern verblasste die alte Tafel, darunter schien das Fenster durch, und
gleichzeitig wuchs die neue als dunkles Rechteck aus der Figur darüber. Gemessen an der echten Seite, Bild für Bild. Ohne Browser überspringen sich diese Teile.
Der Film (film_bilder.mjs) prüft dasselbe an den fertigen Bildern: Er sucht Rechtecke, die kurz anders aussehen als davor und danach. Er braucht node, ffmpeg und PLAYWRIGHT_NODE
(eine package.json, neben der playwright liegt)."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from buehne_im_browser import ImBrowser
from morph.overlay import stage
from test_bedienung_seite import browser  # noqa: F401

HIER = Path(__file__).parent
SEITE = [60, 60, 700, 520]
DECKT = """(() => {  // je Bild: Wie viel von der Fläche der alten Tafel ist gerade ganz gedeckt (0 bis 1), und wo liegen Tafeln
  const [l, o, r, u] = %s, log = window.LOG = [], t0 = performance.now();
  const bild = () => {
    const da = [...document.querySelectorAll('.brett')].map(k => ({ q: k.getBoundingClientRect(), a: +getComputedStyle(k).opacity })); let gut = 0, n = 0;
    for (let x = l + 25; x < r - 20; x += 20) for (let y = o + 25; y < u - 20; y += 20) { n++; gut += da.some(({ q, a }) => a > .97 && q.left <= x && x <= q.right && q.top <= y && y <= q.bottom); }
    log.push([Math.round(performance.now() - t0), gut / n]); if (performance.now() - t0 < 900) requestAnimationFrame(bild);
  }; requestAnimationFrame(bild); })()"""


def tafel(nr, feld=SEITE, titel="Seite"):
    x, y, x2, y2 = feld
    return [{"form": "tafel", "nr": f"t{nr}", "text": titel, "x": x, "y": y, "x2": x2, "y2": y2}]


@pytest.fixture
def seite(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    s = ImBrowser(browser, 1000, 700)
    s.send(art="unterricht", an=True)
    yield s
    assert not s.fehler
    s.pg.close()


def blaettere(s, neu, ziel=SEITE):
    s.send(art="zeichne", formen=tafel(1), dauer_ms=60000, bleibt=True, lektion=True, sofort=True)
    s.warte(400)
    s.js(DECKT % json.dumps(ziel))
    s.send(art="wischen", nur="lektion")
    s.send(art="zeichne", formen=neu, dauer_ms=60000, bleibt=True, lektion=True)
    s.warte(1100)
    return s.js("window.LOG")


def test_beim_umblaettern_bleibt_die_tafel_stehen_und_kein_rechteck_waechst_darueber(seite):
    log = blaettere(seite, tafel(2, titel="Zweite"))
    assert len(log) > 5 and min(w for _, w in log) == 1.0, [x for x in log if x[1] < 1][:12]
    assert seite.js("[...document.querySelectorAll('.brett')].length") == 1  # die alte ist weg, nicht darunter versteckt


def test_eine_andere_groesse_gleitet_von_der_alten_aus(seite):
    kern = [160, 130, 560, 420]  # gehört zu beiden
    log = blaettere(seite, tafel(2, [130, 100, 900, 640]), kern)
    assert min(w for _, w in log) == 1.0, [x for x in log if x[1] < 1][:12]
    q = seite.js("(() => { const q = document.querySelector('.brett').getBoundingClientRect(); return [q.left, q.top, q.right, q.bottom]; })()")
    assert np.allclose(q, [130, 100, 900, 640], atol=1.5)


def test_eine_neue_tafel_anderswo_waechst_weiter_aus_der_figur(seite):
    seite.js("window.VON = []; new MutationObserver(l => { for (const m of l) for (const e of m.addedNodes) if (e.classList?.contains('brett')) VON.push(parseFloat(e.style.width)); }).observe(document.body, { childList: true })")
    seite.send(art="zeichne", formen=tafel(1), dauer_ms=60000, bleibt=True)
    seite.warte(900)
    assert seite.js("VON[0]") < 200


# -- Der Film: fertige Bilder statt Lagen ------------------------------------------------------------------------------------------------
K = 8


def rechtecke(mittel, wie_lang=6, stark=9.0, mindestens=40):
    """Stellen, die davor und danach gleich aussehen und dazwischen höchstens wie_lang Bilder lang anders: (Bild, wie viele, links, oben, rechts, unten in Pixeln)."""
    aus = []
    for lang in range(1, wie_lang + 1):
        for i in range(1, len(mittel) - lang):
            vor, nach = mittel[i - 1], mittel[i + lang]
            weg = np.abs(vor - nach) < 3
            for j in range(i, i + lang):
                weg &= np.abs(mittel[j] - vor) > stark
            if weg.sum() >= mindestens:
                y, x = np.argwhere(weg).T
                aus.append((i, lang, int(x.min()) * K, int(y.min()) * K, int(x.max() + 1) * K, int(y.max() + 1) * K))
    return aus


def test_die_suche_findet_eine_fehlende_kachel_und_sonst_nichts():
    f = np.full((12, 40, 60), 120.0)
    assert rechtecke(f) == []
    f[6:, :20] = 30  # etwas kommt dazu und bleibt: kein Fehler
    assert rechtecke(f) == []
    f[4:6, 24:36, 10:30] = 31
    assert (4, 2, 80, 192, 240, 288) in rechtecke(f)


def film(tmp_path, speicher_mb=0):
    paket = os.environ.get("PLAYWRIGHT_NODE")
    if not paket or not shutil.which("node") or not shutil.which("ffmpeg"):
        pytest.skip("Film braucht node, ffmpeg und PLAYWRIGHT_NODE")
    from morph.graphics import motion
    from morph.overlay.board import prepare_shape
    m = prepare_shape({"form": "modell", "text": "Motor", "teile": [{"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 3, "text": "Welle", "lauf": "dreht"}, {"art": "zylinder", "punkte": [[-10, 0, 0], [10, 0, 0]], "r": 18, "text": "Trommel", "farbe": "rot"}]})
    m |= {"nr": "m1", "x": 90, "y": 130, "x2": 670, "y2": 490, "m": [round(v, 3) for v in m.pop("mass")[:2]], "lauf": motion.run_order(m["teile"])}
    lektion = {"art": "zeichne", "dauer_ms": 600000, "bleibt": True, "lektion": True}
    buch = {"html": stage.page(), "breite": 1000, "hoehe": 700, "vorher": [{"art": "schirm", "links": 0, "oben": 0, "breite": 1000, "hoehe": 700}, {"art": "unterricht", "an": True}, {**lektion, "sofort": True, "formen": [*tafel(1), m]}],
            "ablauf": [[[{"art": "raum", "drehe": True}], 20], [[{"art": "wischen", "nur": "lektion"}, {**lektion, "formen": tafel(2, titel="Zweite")}], 45]]}
    (tmp_path / "buch.json").write_text(json.dumps(buch), encoding="utf-8")
    e = subprocess.run(["node", str(HIER / "film_bilder.mjs"), str(tmp_path / "buch.json"), str(tmp_path), paket, *([f"--force-gpu-mem-available-mb={speicher_mb}"] if speicher_mb else [])], capture_output=True, text=True, timeout=240)
    assert e.returncode == 0, e.stderr[-900:]
    roh = subprocess.run(["ffmpeg", "-v", "error", "-i", str(tmp_path / "%05d.png"), "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=True).stdout
    b, h = 1000 // K, 700 // K
    return np.frombuffer(roh, np.uint8).reshape(-1, 700, 1000)[:, :h * K, :b * K].reshape(-1, h, K, b, K).mean((2, 4), dtype=np.float32)


@pytest.mark.parametrize("speicher_mb", [0, 8])
def test_im_film_faellt_auf_der_tafel_kein_rechteck_aus(tmp_path, speicher_mb):
    """8 MB für die Kacheln: Auf 1000x700 ist das eng, eine ganze Fläche braucht 2.8."""
    f = film(tmp_path, speicher_mb)
    assert len(f) == 65 and abs(f[0] - f[-1]).max() > 20  # es geschieht wirklich etwas
    innen = f[:, SEITE[1] // K + 3:SEITE[3] // K - 3, SEITE[0] // K + 3:SEITE[2] // K - 3]
    assert innen[:, :4].max() < 235 and rechtecke(innen) == []
    assert innen.mean((1, 2)).max() < 70, innen.mean((1, 2)).round().tolist()  # die Tafel bleibt dunkel: Nie scheint das helle Fenster darunter durch


# -- Die Spur fürs nächste Mal ---------------------------------------------------------------------------------------------------------------
def huetet(monkeypatch, frei=0.3):
    from morph.self_checks import memory_watch
    zeilen, gemessen = [], []
    monkeypatch.setattr(memory_watch, "measure", lambda: gemessen.append(1) or memory_watch.Measured(vram_free=frei, vram_total=8.0))
    b = stage.Stage(False, type("P", (), {"write": lambda s, art, **k: zeilen.append((art, k))})())
    return b, zeilen, gemessen


def test_was_ausfaellt_steht_einmal_je_minute_im_protokoll_samt_speicher_der_grafikkarte(monkeypatch):
    b, zeilen, gemessen = huetet(monkeypatch)
    for a in (None, {}, {"ausfall": None}, {"ausfall": {"bilder": "x"}}, {"ausfall": {"bilder": 0, "ms": 0, "weg": 0}}):
        b._dropped_out(a)
    assert not zeilen and not gemessen  # läuft alles, wird auch nicht gemessen
    b._dropped_out({"ausfall": {"bilder": 2, "ms": 180, "weg": 0}})
    assert zeilen == [("buehne_bild", {"ausgefallen": 2, "laengstes_ms": 180, "grafik_weg": 0, "zuletzt": "", "vram_frei": 0.3, "vram": "knapp"})]
    b._dropped_out({"ausfall": {"bilder": 3, "ms": 400, "weg": 0}})
    b._dropped_out({"ausfall": {"bilder": 1, "ms": 120, "weg": 0}})
    assert len(zeilen) == 1
    b._dropped_out({"ausfall": {"bilder": 0, "ms": 0, "weg": 1}})  # eine verlorene Fläche sofort, mit allem, was sich sammelte
    assert zeilen[1][1]["ausgefallen"] == 4 and zeilen[1][1]["laengstes_ms"] == 400 and zeilen[1][1]["grafik_weg"] == 1


def test_die_seite_merkt_ein_haengendes_bild_und_eine_verlorene_flaeche_und_meldet_beides_genau_einmal(seite):
    seite.send(art="zeichne", formen=tafel(1), dauer_ms=60000, bleibt=True, sofort=True)
    seite.warte(500)
    json.loads(seite.js(stage.PULSE))
    seite.js("requestAnimationFrame(() => { const t = performance.now(); while (performance.now() - t < 250); document.body.style.outline = '0' })")
    seite.warte(500)
    a = json.loads(seite.js(stage.PULSE))["ausfall"]
    assert a["bilder"] >= 1 and a["ms"] >= 240 and a["weg"] == 0
    seite.js("document.querySelector('dirigent-morph')?.gl.getExtension('WEBGL_lose_context').loseContext()")
    seite.warte(300)
    assert json.loads(seite.js(stage.PULSE))["ausfall"]["weg"] == 1
    assert json.loads(seite.js(stage.PULSE))["ausfall"]["weg"] == 0
