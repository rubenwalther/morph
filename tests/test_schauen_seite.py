"""Zuschauen und "Wo malt die Bühne?" auf der echten Seite in Chromium: Er sitzt auf der Kante, "Beenden" ist ein Klick, und die Antwort "decke" nennt jeden Pixel, den die Seite malt. Fehlte dort einer,
sähe Claude im Videomodus seine eigene Zeichnung als Inhalt (darunter.py). Braucht einen Browser, sonst überspringen sich die Tests."""
import base64
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from buehne_im_browser import ImBrowser  # noqa: E402
from dirigent import darunter  # noqa: E402
from test_bedienung_seite import auf, browser  # noqa: F401,E402

FENSTER = [180, 190, 980, 640]
FREI = """async a => { const i = new Image(); i.src = 'data:image/png;base64,' + a.png; await i.decode(); const c = document.createElement('canvas'); c.width = i.width; c.height = i.height;
  const g = c.getContext('2d', { willReadFrequently: true }); g.drawImage(i, 0, 0); const d = g.getImageData(0, 0, c.width, c.height).data, m = new Uint8Array(c.width * c.height);
  for (const [l, o, r, u] of a.decke) for (let y = Math.max(o - a.um, 0); y < Math.min(u + a.um, c.height); y++) m.fill(1, y * c.width + Math.max(l - a.um, 0), y * c.width + Math.min(r + a.um, c.width));
  let gemalt = 0, frei = 0; for (let q = 0; q < m.length; q++) if (d[q * 4 + 3] > 2) { gemalt++; frei += !m[q]; } return JSON.stringify([gemalt, frei]); }"""


def schaut(s, kasten=FENSTER, **mehr):
    s.sende(**{"art": "zuschauen", "an": True, "neu": True, "satz": "Schaut zu", "was": "bis der Download fertig ist", "knopf": "Beenden", **({"kasten": kasten} if kasten else {}), **mehr})
    return s.steht()


def sitzt(s, x, y):
    """Bis er dort angekommen ist; auf einem beschäftigten Rechner dauert der Flug länger."""
    s.bis(f"(() => {{ const r = document.getElementById('bedienung').getBoundingClientRect(); return Math.hypot(r.left - {x}, r.top - {y}) < 1; }})()", 15000)


def test_er_sitzt_auf_der_kante_und_ein_klick_beendet_es(auf):  # noqa: F811
    s, beendet = auf(), []
    s.js("(() => { const alt = window.setTimeout; window.setTimeout = (f, ms, ...a) => alt(f, ms === 7000 ? 60000 : ms, ...a); })()")  # die Pille geht nach sieben Sekunden von selbst: Auf einem beschäftigten Rechner wäre sie schon weg
    s.d.zuschauer = type("Z", (), {"ende": lambda self, wie: beendet.append(wie)})()
    schaut(s)
    sitzt(s, x := 980 - 104, 190 - 27)
    s.steht()
    assert s.js("document.querySelector('#schau .kante').classList.contains('da')")
    l, o, r, u = s.kasten("#schau .knopf")
    assert u <= 190 and r < x - 40  # über dem Fenster, neben ihm
    s.geh((l + r) / 2, (o + u) / 2)
    s.bis("document.querySelector('#schau .knopf').classList.contains('drauf')")
    s.warte(350)  # erst wenn ein Knopf einen Moment steht, gilt ein Klick ihm und nicht dem Fenster darunter
    s.klick()
    assert s.tat[-1] == {"was": "schau_zu"}
    s.bedienung._schau_zu(s.tat[-1])
    assert beendet == ["klick"]
    s.sende(art="zuschauen", an=False)
    s.bis("document.getElementById('bedienung').getBoundingClientRect().left > 1000", 15000)
    assert not s.js("document.querySelector('#schau .kante').classList.contains('da')")  # wieder zu Hause


def test_nach_beenden_steht_an_der_pille_lange_genug_worauf_er_wartete(auf):  # noqa: F811
    s = auf()
    schaut(s)
    sitzt(s, 980 - 104, 190 - 27)
    s.js("window.weg = 0; (() => { const alt = window.setTimeout; window.setTimeout = (f, ms, ...a) => alt(f, ms === 5000 ? (window.weg = 60000) : ms, ...a); })()")
    s.sende(art="zuschauen", an=False, satz="Schaut nicht mehr zu", was="wartete darauf, dass die Antwort da ist")
    s.warte(300)
    assert s.js("window.weg") == 60000 and s.js("document.querySelector('#schau .pille').classList.contains('da')") and s.js("document.querySelector('#schau .pille small').textContent") == "wartete darauf, dass die Antwort da ist"
    assert s.js("document.querySelector('#schau .knopf').hidden") and not s.js("document.querySelector('#schau .kante').classList.contains('da')")


def test_wo_kein_platz_ist_haengt_er_klein_am_rand_und_ohne_fenster_leuchtet_es_unter_ihm(auf):  # noqa: F811
    s = auf()
    schaut(s, [0, 0, 1280, 712])
    sitzt(s, 1280 - 196, 25)  # links von den Knöpfen des Fensters
    assert s.js("document.getElementById('figur').classList.contains('klein')")
    s.sende(art="zuschauen", an=True)  # ein anderes Fenster liegt darüber
    s.bis("document.getElementById('bedienung').getBoundingClientRect().top > 100", 15000)
    x, y = s.steht()
    l, o, r, _ = s.kasten("#schau .kante")
    assert not s.js("document.getElementById('figur').classList.contains('klein')") and y > 100 and l < x < r and 20 < o - y < 40
    x, y = s.hin()
    assert s.js("JSON.parse(document.querySelector('.tropfen').dataset.tue).was") == "halt" and s.js("getComputedStyle(document.querySelector('#schau .pille')).visibility") == "hidden"


@pytest.mark.parametrize("dpr", [1.0, 1.5])
def test_die_antwort_auf_wo_malst_du_nennt_jeden_gemalten_pixel(auf, browser, dpr):  # noqa: F811
    """Alles, was die Seite kann, nacheinander und aufeinander. Was hier fehlt, stünde im Videomodus auf Claudes Bild."""
    s, z = auf(dpr=dpr), browser.new_page(viewport={"width": 200, "height": 200})

    def pruefe(was, ruhig=False):
        s.sende(art="decke", nr=5, ruhig=ruhig)
        s.warte(140)
        s.js("document.body.style.background = 'transparent'")
        bild = Path(s.ablage) / "a.png"
        s.pg.screenshot(path=str(bild), omitBackground=True)
        s.sende(art="decke", nr=6)
        s.warte(40)
        antworten = [json.loads(t[8:]) for t in s.roh if t.startswith("ANTWORT:") and '"decke"' in t][-2:]
        gemalt, frei = json.loads(z.evaluate(FREI, {"png": base64.b64encode(bild.read_bytes()).decode(), "decke": [list(k) for k in darunter.verbinde(*(a["decke"] for a in antworten))], "um": darunter.RAND}))
        assert gemalt > 500 and frei == 0 and all(a["ok"] for a in antworten), (was, gemalt, frei)
        gross = [k for a in antworten for k in a["decke"] if (k[3] - k[1]) * (k[4] - k[2]) > .5 * s.b * s.h * dpr * dpr]
        assert not gross, (was, gross)  # sonst würde das ganze Bild ersetzt, ringsum bliebe nichts zum Prüfen, und er blinzelte (24.12.2026: die leere Fläche der Reflexe)
    s.ablage = __import__("os").environ["DIRIGENT_DATEN"]
    q = lambda *k: [round(v * dpr) for v in k]  # noqa: E731
    pruefe("in Ruhe")
    s.sende(art="reflex", was="kann", titel="Suchen", worte={"kann": "Reflex gelernt", "kann_s": "geht jetzt von selbst"})  # sein Stern geht auf eben dieser Fläche auf
    s.warte(200)
    pruefe("Reflex gelernt")
    s.sende(art="reflex", was="weg")
    s.sende(art="zuschauen", an=True, neu=True, satz="Schaut zu", was="bis es fertig ist", knopf="Beenden", kasten=q(*FENSTER))
    s.warte(300)
    pruefe("das Sternchen läuft")
    s.warte(1300)
    s.sende(art="entdeckt", kasten=q(230, 520, 560, 590), satz="Der Download ist fertig")
    s.warte(300)
    pruefe("entdeckt")
    s.sende(art="arbeit", an=True, schild="Morph arbeitet hier", **dict(zip(("links", "oben", "rechts", "unten"), q(200, 100, 900, 600))))
    s.sende(art="rand", an=True)
    formen = [{"form": "kreis", "nr": "f1", **dict(zip(("x", "y", "x2", "y2"), q(300, 300, 520, 420)))}, {"form": "pfeil", "text": "Hier", "nr": "f2", **dict(zip(("x", "y", "x2", "y2"), q(700, 200, 820, 320)))}]
    s.sende(art="zeichne", formen=formen, dauer_ms=60000, sofort=True)
    s.warte(700)
    pruefe("Rahmen, Rand, Kreis und Pfeil")
    s.sende(art="zeichne", formen=[{"form": "tafel", "text": "Selbsttest", "nr": "t1", **dict(zip(("x", "y", "x2", "y2"), q(200, 80, 800, 520)))},
                                   {"form": "liste", "art": "punkte", "eintraege": ["Eins", "Zwei"], "nr": "t2", **dict(zip(("x", "y", "x2", "y2"), q(240, 170, 700, 420)))}], dauer_ms=60000, sofort=True)
    s.warte(900)
    pruefe("Tafel")
    s.karte()
    s.warte(500)
    pruefe("Karte")
    s.sende(art="karte_weg")
    s.sende(art="persistent", an=True, text="Anlauf 2")
    s.sende(art="stand", text="öffnet Spotify")
    s.sende(art="zettel", an=True, zettel=[{"name": "a", "titel": "Einkauf", "art": "haken", "eintraege": [{"text": "Milch", "ok": True}, {"text": "Brot"}]}])
    s.sende(art="chips", chips=[{"name": "Helfer 1", "text": "liest", "zustand": "arbeitet"}])
    s.sende(art="prompt", text="Was ist das?")
    s.sende(art="stoppuhr", an=True, zustand="bereit")
    s.sende(art="sage", text="Ein Satz in der Blase, etwas länger, damit sie zwei Zeilen hat.")
    s.warte(700)
    pruefe("Zettel, Helfer, Untertitel, Uhr, Blase")
    s.sende(art="umkreisen", an=True)  # die Sprechtaste ist unten: Eine fast unsichtbare Fläche liegt über allem
    s.sende(art="decke", nr=9)
    s.warte(100)
    ganz = next(json.loads(t[8:]) for t in reversed(s.roh) if t.startswith("ANTWORT:") and '"decke"' in t)["decke"]
    assert not [k for k in ganz if k[3] - k[1] > 1200 * dpr and k[4] - k[2] > 700 * dpr]  # sonst würde alles ersetzt, und ringsum bliebe nichts, woran sich etwas prüfen lässt
    s.sende(art="umkreisen", an=False)
    s.sende(art="flieg", **dict(zip(("x", "y"), q(100, 600))))
    s.warte(60)
    pruefe("mitten im Flug", ruhig=True)
    z.close()
