"""Er geht in der Bildschirmkante auf, schaut als Kuppe heraus, wenn die Maus dort steht, und lässt sich herausziehen (web/morph.js Versteck, buehne.js, bedienung.js). Die echte Seite in Chromium mit dem
flüssigen Körper und gestellter Uhr; der gezeichnete Tropfen steht in test_uebergaenge_seite.py. Braucht einen Browser, sonst überspringen sich die Tests."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_bedienung_seite import browser  # noqa: F401,E402
from test_uebergaenge_seite import HAENGT, B, Gestellt, H  # noqa: E402

M = "document.querySelector('dirigent-morph')"
# Wie viele Bildpunkte seine Leinwand gerade deckt, soweit sie auf dem Bildschirm liegt und zu sehen ist. Zuerst ein frisches Bild: Was eine WebGL-Leinwand zeigte, lässt sich danach nicht mehr lesen
DECKT = f"""(() => {{ const m = {M}, f = document.getElementById('figur'), c = m.canvas, g = m.gl; if (getComputedStyle(m).visibility !== 'visible' || +getComputedStyle(f).opacity === 0) return 0; m.draw(); const p = new Uint8Array(c.width * c.height * 4);
  g.readPixels(0, 0, c.width, c.height, g.RGBA, g.UNSIGNED_BYTE, p); const r = c.getBoundingClientRect(), z = r.width / c.width; let n = 0;
  for (let y = 0; y < c.height; y++) for (let x = 0; x < c.width; x++) if (p[(y * c.width + x) * 4 + 3] > 20) {{ const X = r.left + (x + .5) * z, Y = r.bottom - (y + .5) * z; if (X >= 0 && Y >= 0 && X < innerWidth && Y < innerHeight) n++; }} return n; }})()"""
MITTE = {"rechts": (B - 1, 350), "links": (0, 350), "oben": (550, 0), "unten": (550, H - 1)}  # der Punkt an der Kante, an dem er steckt
HINEIN = {"rechts": (-1, 0), "links": (1, 0), "oben": (0, 1), "unten": (0, -1)}


class Kuppe(Gestellt):
    def __init__(self, browser, monkeypatch, **mehr):
        super().__init__(browser, monkeypatch, **{"ohne_grafik": False} | mehr)

    def steckt(self): return self.js(f"{M}.companion.state")
    def rechnet(self): return self.js(f"!!{M}.frame")
    def covers(self): return self.js(DECKT)
    def weg(self, kante="rechts"): self.send(art="abseits", an=True, wie="weg", kanten=[kante])
    def platz(self): return [r for r in self.roh if r.startswith("PLATZ")]

    def versteckt(self, kante="rechts"):
        self.send(art="platz", wo=[{"links": .2, "rechts": .8}.get(kante, .5), .5])
        self.warte(1500)
        self.weg(kante)
        self.warte(1500)
        assert self.steckt() == "weg" and self.klasse("versteckt") and self.covers() == 0

    def packe(self, kante="rechts"):
        self.stell(*MITTE[kante])
        self.warte(700)
        assert self.steckt() == "weg" and self.covers() > 200
        self.stell(*MITTE[kante])  # der Fang rechnet mit der echten Uhr: Die Meldung ist eben erst gekommen
        assert self.druecke() and self.steckt() == "zug"

    def drag(self, kante, weit, schritte=20):
        (x, y), (dx, dy) = MITTE[kante], HINEIN[kante]
        for i in range(1, schritte + 1):
            self.stell(x + dx * weit * i / schritte, y + dy * weit * i / schritte)
            self.warte(33)


@pytest.fixture
def neu(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    alle = []

    def bau(**mehr):
        alle.append(s := Kuppe(browser, monkeypatch, **mehr))
        return s
    yield bau
    for s in alle:
        fehler = list(s.fehler)
        s.zu()
        assert not fehler


@pytest.fixture
def k(neu): return neu()


@pytest.mark.parametrize("zustand", ["idle", "listening", "thinking", "speaking", "confirm", "stopped", "error"])
def test_aus_jedem_zustand_bleibt_kein_rest_und_nichts_rechnet(k, zustand):
    k.send(art="modus", schwarm=3)  # auch die abgeschnürten Tropfen gehen mit
    k.zustand(zustand)
    k.send(art="pegel", wert=.7)
    k.warte(700)
    k.weg()
    k.warte(300)
    assert k.steckt() in ("flug", "hinein")
    k.warte(900)
    assert k.steckt() == "weg" and k.covers() == 0 and k.figure()[0] > B
    assert k.js(f"[{M}.target, {M}.state]") == ["idle", zustand]  # er ist ruhig hineingegangen, und was er eigentlich tut, ist nicht vergessen
    for _ in range(3):  # was derweil kommt, weckt ihn nicht
        k.send(art="aussehen", fable=True)
        k.send(art="persistent", an=True, text="Runde 2")
        k.warte(100)
        assert not k.rechnet() and k.covers() == 0


def test_gerufen_kommt_er_sofort_auch_mitten_im_verschwinden(k):
    k.send(art="platz", wo=[.8, .5])
    for wann in (60, 250, 420, 600, 760, 1500):
        k.zustand("idle")
        k.warte(1500)
        k.weg()
        k.warte(wann)
        k.send(art="abseits", an=False)
        k.zustand("listening")
        k.warte(260)
        assert k.js(f"{M}.target") == "listening" and k.covers() > 1500, wann  # nach einer Viertelsekunde ist er da und hört zu
        k.warte(1500)
        assert k.steckt() == "da" and k.js(f"{M}.edgeShape") is None and k.js("document.getElementById('figur').className") == "fluessig", wann


def test_jeder_neue_zustand_wartet_bis_er_frei_ist_und_geht_nicht_verloren(k):
    k.weg()
    k.warte(500)
    k.zustand("thinking")
    k.warte(300)
    assert k.js(f"{M}.target") == "idle"
    k.warte(1500)
    assert k.steckt() == "weg"  # denken darf er dort
    k.send(art="abseits", an=False)
    k.warte(100)
    assert k.js(f"{M}.target") == "idle"
    k.warte(150)
    assert k.js(f"{M}.target") == "thinking"


@pytest.mark.parametrize("kante", ["rechts", "links", "oben", "unten"])
def test_er_woelbt_sich_nur_dort_wo_er_steckt(k, kante):
    k.versteckt(kante)
    x, y = MITTE[kante]
    senkrecht = kante in ("links", "rechts")
    for quer in [*range(0, (H if senkrecht else B) - 1, 70)]:  # die ganze Kante entlang, überall eine Weile
        mitte = y if senkrecht else x
        if abs(quer - mitte) < 65:
            continue
        k.stell(*((x, quer) if senkrecht else (quer, y)))
        k.warte(200)
        assert k.covers() == 0 and k.knoepfe() == [] and not k.rechnet()
        k.click()
    assert not k.tat
    for quer in (mitte - 200, mitte - 40, mitte + 40, mitte + 200):  # schnell daran vorbei
        k.stell(*((x, quer) if senkrecht else (quer, y)))
        k.warte(40)
    k.warte(300)
    assert k.covers() == 0
    k.stell(x, y)
    k.warte(450)
    nah = k.covers()
    k.stell(*((x, y + 45) if senkrecht else (x + 45, y)))
    k.warte(400)
    assert 100 < k.covers() < nah  # je näher, desto weiter
    assert not k.rechnet()  # steht die Maus still, steht auch er
    k.stell(550, 350)
    k.warte(400)
    assert k.covers() == 0 and k.knoepfe() == [] and not k.rechnet() and k.steckt() == "weg"


def test_ein_rollbalken_am_rand_ist_nie_gesperrt(k):
    k.versteckt()
    y = MITTE["rechts"][1]
    for weit in (4, 8, 12, 16, 25):  # auf dem Balken, dort, wo er steckt, auch lange
        k.stell(B - 1 - weit, y)
        k.warte(1500)
        assert k.covers() == 0 and not k.druecke()
        k.lass()
    davor = k.durch
    k.stell(B - 1, y)  # ganz an den Rand geworfen und gleich gedrückt: Das gilt noch dem Balken
    k.warte(60)
    assert not k.druecke()
    k.lass()
    k.warte(700)
    assert k.durch == davor + 2 and k.covers() > 200
    l, o, r, u = k.kasten("#kuppe")
    assert r - l <= 24 and u - o <= 76 and k.knoepfe() == ["hervor"]
    for ort in ((B - 30, y), (B - 1, y + 45), (B - 1, y - 45)):  # neben der Kuppe gehört jeder Klick dem Fenster, auch solange sie zu sehen ist
        k.stell(*ort)
        k.warte(60)
        assert not k.druecke()
        k.lass()
    assert not k.tat and k.steckt() == "weg"


@pytest.mark.parametrize("kante, weit", [("rechts", 90), ("links", 90), ("oben", 72), ("unten", 72)])
def test_herausgezogen_haengt_er_an_der_maus_und_bleibt(k, kante, weit):
    k.versteckt(kante)
    k.packe(kante)
    k.drag(kante, weit - 14)
    k.warte(300)
    assert k.steckt() == "zug" and k.klasse("versteckt")
    k.drag(kante, weit + 90, 24)
    assert k.steckt() == "da" and not k.klasse("versteckt") and not k.klasse("kuppe")
    k.stell(500, 300)
    k.warte(700)
    assert k.figure() == pytest.approx((500, 300), abs=60)
    k.lass()
    k.warte(300)
    wo = k.figure()
    assert len(k.platz()) == 1 and not k.tat  # sein neuer Platz, und kein Klick
    k.stell(900, 680)
    k.zustand("idle")
    k.warte(6000)
    assert k.figure() == pytest.approx(wo, abs=2)


def test_zu_frueh_losgelassen_schnellt_er_zurueck(k):
    k.versteckt()
    k.packe()
    k.drag("rechts", 60, 10)
    k.warte(100)
    assert k.covers() > 2000
    k.drag("rechts", 20, 4)  # auch dort losgelassen, wo er ihn packte: Es war kein Klick
    k.lass()
    k.stell(600, 300)
    k.warte(500)
    assert k.steckt() == "weg" and k.covers() == 0 and not k.tat and not k.platz() and not k.rechnet()


def test_ein_klick_auf_die_kuppe_ruft_ihn(k):
    k.versteckt()
    k.packe()
    k.lass()
    assert k.tat == [{"was": "hervor"}]
    k.send(art="abseits", an=False)
    k.warte(100)
    assert k.steckt() == "heraus"
    k.warte(300)
    assert k.steckt() == "da" and k.covers() > 1500


def test_gerufen_waehrend_man_an_ihm_zieht(k):
    k.versteckt()
    k.packe()
    k.drag("rechts", 60, 10)
    k.send(art="abseits", an=False)
    k.zustand("listening")
    k.warte(300)
    assert k.steckt() == "da" and k.js(f"{M}.target") == "listening" and not k.klasse("versteckt")
    k.lass()
    k.warte(500)
    assert not k.js("!!document.querySelector('.unten[data-tue]')")


def test_karte_und_tafel_gehen_vor(k):
    k.weg()
    k.warte(450)
    k.karte()  # mitten im Verschwinden
    assert k.hat("#karte.da")
    k.warte(900)
    assert k.steckt() == "da" and k.js(f"{M}.target") == "confirm" and {"ja", "nein"} <= set(k.knoepfe()) and k.stoert() == []
    k.send(art="karte_weg")
    k.zustand("thinking")
    k.warte(2500)
    assert k.steckt() == "weg"
    k.send(art="zeichne", formen=[{"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 620, "y": 120, "x2": B, "y2": 620}, {"form": "kreis", "nr": "k1", "x": 700, "y": 240, "x2": 900, "y2": 380}], dauer_ms=60000, bleibt=True)
    k.warte(3000)
    k.stell(B - 1, 385)
    k.warte(900)
    assert k.hat(".brett:not(.weg)") and "hervor" not in k.knoepfe()  # sie liegt auf seiner Stelle


@pytest.mark.parametrize("ohne_grafik", [False, True])
def test_ohne_bewegungen_blendet_er_aus_und_ist_gleich_da(neu, ohne_grafik):
    k = neu(ruhig=True, ohne_grafik=ohne_grafik)
    x, y = k.figure()
    k.weg()
    k.warte(130)
    assert k.figure() == [x, y] and 0 < float(k.js("getComputedStyle(document.getElementById('figur')).opacity")) < 1
    k.warte(300)
    assert k.klasse("versteckt") and k.figure()[0] > B
    k.stell(B - 1, y)
    k.warte(500)
    assert k.klasse("kuppe") and k.knoepfe() == ["hervor"]
    k.send(art="abseits", an=False)
    k.warte(50)
    assert not k.klasse("versteckt") and not k.klasse("kuppe") and k.figure()[0] == pytest.approx(B - 112, abs=2)
    assert float(k.js("getComputedStyle(document.getElementById('figur')).opacity")) == 1


@pytest.mark.parametrize("gross", [.8, 1.5])
def test_in_jeder_groesse(neu, gross):
    k = neu()
    k.send(art="bedienung", figur=gross, schrift=1)
    k.versteckt()
    k.packe()
    k.drag("rechts", 90 * gross + 60, 24)
    k.stell(500, 300)
    k.warte(600)
    k.lass()
    k.warte(300)
    assert k.steckt() == "da" and k.figure()[0] < 620


def test_klein_an_der_tafel_geht_er_klein_hinein_und_kommt_wieder(k):
    k.send(art="unterricht", an=True)
    k.warte(700)
    assert k.klasse("klein")
    k.weg()
    k.warte(300)
    assert k.klasse("klein")
    k.warte(1200)
    assert k.steckt() == "weg" and not k.klasse("klein") and k.covers() == 0
    k.send(art="unterricht", an=False)
    k.send(art="abseits", an=False)
    k.zustand("idle")
    k.warte(5000)
    assert k.js(HAENGT) == []


def test_wechselt_die_buehne_mitten_darin_den_bildschirm_haengt_nichts(k):
    k.send(art="abseits", an=True, wie="weg", kanten={"0,0": ["rechts"], f"{B},0": ["links"]})
    k.warte(400)
    k.send(art="umzug", nr=1)
    k.warte(200)
    k.send(art="schirm", links=B, oben=0, breite=B, hoehe=H)
    k.warte(300)
    assert k.steckt() == "weg" and k.figure()[0] < 0 and k.covers() == 0  # dort steckt er an der Kante, die dort frei ist
    k.send(art="abseits", an=False)
    k.warte(100)
    k.send(art="umzug", nr=2)
    k.warte(50)
    k.send(art="schirm", links=0, oben=0, breite=B, hoehe=H)
    k.zustand("idle")
    k.warte(6000)
    assert k.steckt() == "da" and k.js(HAENGT) == []


def test_faellt_die_grafikkarte_aus_bleibt_er_auffindbar(k):
    k.versteckt()
    # "void": Playwright calls a function that an expression returns
    k.js("void (HTMLCanvasElement.prototype.getContext = (alt => function (art, ...a) { return art === 'webgl2' ? null : alt.call(this, art, ...a); })(HTMLCanvasElement.prototype.getContext))")  # und sie gibt so bald keine neue her (sonst: test_grafik_seite.py)
    k.js(f"{M}.dispatchEvent(new Event('weg'))")
    k.stell(B - 1, 350)
    k.warte(500)
    assert k.klasse("kuppe") and k.knoepfe() == ["hervor"]
    k.druecke()
    k.drag("rechts", 60)
    k.warte(300)
    k.lass()
    assert not k.klasse("versteckt") and len(k.platz()) == 1


def test_im_rand_guckt_er_kurz_hervor_und_schreibt(k):
    """Weggeschickt schreibt er, was er sonst gesagt hätte (going_away.Silence). Liegt die Maus darauf, bleibt es stehen."""
    k.weg()
    k.warte(1500)
    k.zustand("thinking")
    k.warte(800)
    assert k.steckt() == "weg"
    k.send(art="sage", text="Die Rechnung vom Oktober ist um 40 Franken höher als sonst.", lesen=True)
    k.zustand("idle")
    k.warte(700)
    assert k.steckt() == "da" and k.hat("#blase.da.lesen") and k.figure()[0] == pytest.approx(B - 112, abs=3)
    l, o, r, u = k.kasten("#blase")
    k.stell((l + r) / 2, (o + u) / 2)
    k.warte(15000)
    assert k.hat("#blase.da")
    k.stell(300, 650)
    k.warte(900)
    assert not k.hat("#blase.da")
    k.warte(2500)
    assert k.steckt() == "weg" and k.covers() == 0


# -- Verliehen: Ein Reflex läuft auf dem anderen Bildschirm, und die Bühne liegt so lange dort. Er steckt nicht in dessen Kante und kommt nicht mit (morph/desktop/screens.py, zeichen_bei) ------------------------------
def leihe(k, links=B):
    """Wie es das Hauptprogramm schickt: zuerst, dass er nicht mitkommt, dann der Umzug."""
    k.send(art="leihe", an=True)
    zieh_um(k, links)


def zieh_um(k, links):
    k.send(art="umzug", nr=1)
    k.warte(150)
    k.send(art="schirm", links=links, oben=0, breite=B, hoehe=H)


def zurueck(k):
    zieh_um(k, 0)
    k.send(art="leihe", an=False)


STEHT = {
    "in der Kante": lambda k: (k.send(art="platz", wo=[.8, .3]), k.warte(1500), k.send(art="abseits", an=True, wie="weg", kanten={"0,0": ["links"], f"{B},0": ["rechts"]})),
    "steht da": lambda k: (k.send(art="platz", wo=[.4, .6]), k.warte(100)),
    "klein": lambda k: k.send(art="abseits", an=True, wie="klein"),
}


@pytest.mark.parametrize("lage", STEHT)
def test_ist_die_buehne_nur_verliehen_bewegt_sich_dort_nichts_und_danach_ist_alles_wie_davor(k, lage):
    STEHT[lage](k)
    k.warte(2000)
    stand = lambda: (k.steckt(), k.figure(), k.js("document.getElementById('figur').className"), k.kasten("#kuppe") if lage == "in der Kante" else None)  # noqa: E731
    davor, gemalt = stand(), k.covers()
    k.zustand("thinking")
    leihe(k)
    for _ in range(12):
        k.warte(33)
        assert k.steckt() == "weg" and k.covers() == 0
    k.send(art="reflex", was="laeuft", titel="WebGrid", meidet=None, worte={}, spaet=9000)
    for x, y in [(x, y) for x in (0, B - 1) for y in range(40, H - 1, 60)]:  # alle Kanten entlang, auch dort, wo er auf seinem Bildschirm steckt
        k.stell(x, y)
        k.warte(170)
        assert k.covers() == 0 and k.knoepfe() == [] and not k.klasse("kuppe") and k.steckt() == "weg"
    k.send(art="reflex", was="weg")
    k.stell(550, 20)
    k.zustand("idle")
    zurueck(k)
    k.warte(17)  # im ersten Bild steht er da wie davor, ohne einen Weg
    assert k.steckt() == davor[0] and k.figure() == pytest.approx(davor[1], abs=1) and abs(k.covers() - gemalt) < 200
    k.warte(2500)
    assert stand()[0] == davor[0] and stand()[1] == pytest.approx(davor[1], abs=1) and stand()[2:] == davor[2:]
    if lage == "in der Kante":  # und an derselben Stelle wölbt er sich
        l, o, r, u = davor[3]
        k.stell(0, (o + u) / 2)
        k.warte(500)
        assert k.covers() > 200 and k.knoepfe() == ["hervor"]


def test_ruft_man_ihn_waehrend_die_buehne_verliehen_ist_blendet_er_nur_ein(k):
    k.send(art="abseits", an=True, wie="weg", kanten={"0,0": ["rechts"], f"{B},0": ["rechts"]})
    k.warte(1500)
    leihe(k)
    k.warte(500)
    k.zustand("listening")
    k.warte(33)
    assert k.steckt() == "da" and k.figure()[0] == pytest.approx(B - 112, abs=2)
    k.warte(400)
    assert k.covers() > 1500 and k.js(f"{M}.target") == "listening"
    k.zustand("thinking")
    wege = set()
    for _ in range(60):
        k.warte(33)
        wege.add(k.steckt())
    assert wege == {"da", "weg"} and k.covers() == 0  # und wieder aus, ohne in die Kante zu gehen
    k.send(art="abseits", an=False)  # "Komm her": gleich hier (screens.go)
    k.send(art="leihe", an=False)
    k.zustand("idle")
    k.warte(6000)
    assert k.steckt() == "da" and k.js(HAENGT) == []


def test_stern_und_striche_gehen_von_der_stelle_aus_an_der_er_steckt(k):
    """Auf seinem Bildschirm leuchtet es zuerst dort auf, auch wenn er danach woanders steckt als beim letzten Mal."""
    k.versteckt("links")
    wo = "(() => { const c = document.getElementById('rx-faden'), g = c.getContext('2d'), q = c.width / innerWidth, d = g.getImageData(0, 0, c.width, c.height).data; let n = 0, x = 0, y = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 60) { const p = (i - 3) / 4; n++; x += p % c.width / q; y += Math.floor(p / c.width) / q; } return n ? [x / n, y / n, n] : null; })()"
    k.send(art="reflex", was="laeuft", titel="WebGrid", meidet=[250, 150, 750, 550], worte={}, spaet=9000)
    k.warte(300)
    x, y, n = k.js(wo)
    assert n > 40 and x < 120 and y == pytest.approx(350, abs=70) and k.steckt() == "weg" and k.covers() == 0
    k.send(art="reflex", was="weg")
