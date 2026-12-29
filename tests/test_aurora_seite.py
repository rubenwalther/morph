"""Aurora auf der echten Seite in Chromium, mit gestellter Uhr (web/aurora.js, aurora_buehne.js): Sie wohnt über der Taskleiste, fliegt nur zum Zeigen, Klicken und Erklären los und kehrt heim, zeigt genau
auf die Stelle, geht im Vollbild und auf "Geh weg" in die Kante, und lässt sich ziehen. Gemessen wird, was gemalt ist. Braucht einen Browser, sonst überspringen sich die Tests."""
import json
import math
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.addon_host import addons  # noqa: E402
from morph.common import configuration  # noqa: E402
from test_addons_seite import UHR, Wirt, bis_zeit  # noqa: E402
from test_bedienung_seite import browser  # noqa: F401,E402
from test_kuppe_seite import DECKT, HINEIN, Kuppe  # noqa: E402
from test_uebergaenge_seite import B, H, KREUZ, LAGEN, zur_figur  # noqa: E402
import test_lernkarte_seite as lernkarte  # noqa: E402

A = "document.querySelector('dirigent-aurora')"
ZUSTAENDE = ["idle", "listening", "thinking", "speaking", "confirm", "stopped", "error"]
LEISTE = 48
# Welche Bildpunkte ihr Körper deckt, in Seitenpixeln: [links, oben, rechts, unten] und der, der der Stelle x, y am nächsten liegt. Ihr Schein aussen zählt nicht
GEMALT = f"""([x, y]) => {{ const m = {A}, c = m.canvas, g = m.gl; m.draw(); const p = new Uint8Array(c.width * c.height * 4); g.readPixels(0, 0, c.width, c.height, g.RGBA, g.UNSIGNED_BYTE, p); const r = c.getBoundingClientRect(), z = r.width / c.width; let k = [1e9, 1e9, -1e9, -1e9], nah = 1e9;
  for (let j = 0; j < c.height; j++) for (let i = 0; i < c.width; i++) if (p[(j * c.width + i) * 4 + 3] > 200) {{ const X = r.left + (i + .5) * z, Y = r.bottom - (j + .5) * z; k = [Math.min(k[0], X), Math.min(k[1], Y), Math.max(k[2], X), Math.max(k[3], Y)]; nah = Math.min(nah, Math.hypot(X - x, Y - y)); }} return [k, nah]; }}"""


class Aurora(Kuppe):
    def __init__(self, browser, monkeypatch, leiste=LEISTE, look="auto", bewegung="bogen", **mehr):
        super().__init__(browser, monkeypatch, **mehr)
        self.leiste, self.bottom = leiste, self.h - leiste
        self.film(False)
        self.send(art="skin", wer="aurora", bewegung=bewegung, look=look)
        self.warte(700)

    def film(self, an): self.send(art="leiste", links=0, oben=0, unten=round(self.bottom * self.dpr), voll=an)
    def steckt(self): return self.js(f"{A}.companion.state")
    def rechnet(self): return self.js(f"!!{A}.frame")
    def covers(self): return self.js(DECKT.replace("dirigent-morph", "dirigent-aurora"))
    def m(self, was): return self.js(f"{A}.{was}")
    def gemalt(self, x=0, y=0): return self.js(GEMALT, [x, y])
    def daheim(self, g=1.0): return [self.b / 2, self.bottom - 41.5 * 120 * g / 128]
    def ist_daheim(self, g=1.0): return self.figure() == pytest.approx(self.daheim(g), abs=1) and self.klasse("daheim") and not self.klasse("unterwegs")

    def fort(self, kanten=("links", "rechts")):
        self.send(art="abseits", an=True, wie="weg", kanten=list(kanten))

    def an_der_kante(self):
        l, o, r, u = self.kasten("#kuppe")
        return {"links": (0, (o + u) / 2), "rechts": (self.b - 1, (o + u) / 2), "oben": ((l + r) / 2, 0), "unten": ((l + r) / 2, self.h - 1)}[self.kante]


@pytest.fixture
def neu(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    alle = []

    def bau(**mehr):
        alle.append(s := Aurora(browser, monkeypatch, **mehr))
        return s
    yield bau
    for s in alle:
        fehler = list(s.fehler)
        s.zu()
        assert not fehler


@pytest.fixture
def a(neu): return neu()


# -- Umschalten ------------------------------------------------------------------------------------------------------------------------
def test_umschalten_geht_im_laufenden_betrieb_hin_und_zurueck(browser, monkeypatch, tmp_path):  # noqa: F811
    """Morph ist die Vorgabe. Was er gerade zeigt, zeigt auch sie, und danach wieder er: dieselbe Seite, kein Neustart."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    s = Kuppe(browser, monkeypatch)
    da = lambda: s.js("[...document.querySelectorAll('#figur > *')].map(e => e.localName).filter(n => n === 'dirigent-morph' || n === 'dirigent-aurora')")  # noqa: E731
    assert da() == ["dirigent-morph"]
    s.zustand("thinking")
    s.send(art="modus", schwarm=2)
    s.send(art="aussehen", fable=True, stufe=3)
    s.send(art="skin", wer="aurora")
    s.warte(900)
    assert da() == ["dirigent-aurora"] and s.js(f"[{A}.state, {A}.helperCount, {A}.tint, {A}.effort]") == ["thinking", 2, "gold", 3]
    assert s.figure()[0] == B / 2 and s.klasse("daheim")
    s.send(art="skin", wer="morph")
    s.zustand("idle")
    s.warte(5000)
    assert da() == ["dirigent-morph"] and s.js("document.querySelector('dirigent-morph').target") == "idle" and min(s.figure()[0], B - s.figure()[0]) == pytest.approx(112, abs=2) and not s.klasse("daheim") and not s.hat("#auroradaheim")
    s.send(art="skin", wer="aurora")  # nochmals: Es bleibt nichts Doppeltes liegen
    s.warte(900)
    assert da() == ["dirigent-aurora"] and s.js("document.querySelectorAll('#auroradaheim').length") == 1 and not s.fehler
    s.zu()


def test_hell_und_dunkel_die_farbe_und_die_bewegung(a):
    assert a.m("palette") == "aurora"  # dunkel, automatisch
    a.send(art="tafel", ton="hell")
    assert a.m("isDark") is False and a.m("palette") == "perle"
    a.send(art="tafel", ton="klassisch")  # nur die Tafel ist anders, alles sonst wie im Dunkeln
    assert a.m("palette") == "aurora"
    a.send(art="skin", wer="aurora", look="perle", bewegung="strom")
    assert a.m("palette") == "perle" and a.js("!!AURORA_MOVES.strom")
    a.send(art="skin", wer="aurora", look="auto", bewegung="bogen")
    a.send(art="tafel", ton="hell")
    assert a.m("palette") == "perle"


# -- Zu Hause --------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("leiste, dpr, g", [(48, 1, 1), (48, 1.5, 1.5), (0, 1, .8), (72, 1.25, 1.25)])
def test_sie_wohnt_unten_in_der_mitte_ueber_der_taskleiste(neu, leiste, dpr, g):
    a = neu(leiste=leiste, dpr=dpr)
    a.send(art="bedienung", figur=g, schrift=1)
    a.warte(1500)
    l, o, r, u = a.gemalt()[0]
    assert a.ist_daheim(g) and (l + r) / 2 == pytest.approx(B / 2, abs=1.5) and a.bottom - 14 * g < u < a.bottom - 6 * g and r - l == pytest.approx(57.2 * g, abs=3)
    assert not a.rechnet()  # in Ruhe rechnet nichts


def test_was_sie_macht_steht_ueber_ihr(a):
    a.zustand("thinking")
    a.send(art="stand", text="Sucht die Rechnung")
    a.send(art="persistent", an=True, text="Runde 2")
    a.warte(900)
    stand, anlauf, (_, oben, _, _) = a.kasten("#stand .da"), a.kasten("#anlauf"), a.gemalt()[0]
    assert anlauf[3] <= stand[1] + 1 and stand[3] < oben + 6 and stand[3] > oben - 24 and stand[3] < a.bottom
    a.zustand("speaking")
    a.send(art="sage", text="Ich habe sie gefunden.")
    a.warte(700)
    blase = a.kasten("#blase")
    assert blase[3] <= stand[1] and blase[0] < B / 2 < blase[2]  # der Satz steht darüber, nicht auf der Taskleiste


@pytest.mark.parametrize("zustand", ZUSTAENDE)
def test_zuhoeren_denken_reden_und_fragen_tut_sie_daheim(a, zustand):
    a.zustand(zustand)
    a.send(art="pegel", wert=.6)
    for _ in range(4):
        a.warte(1200)
        assert a.ist_daheim() and a.m("state") == zustand
    a.karte()
    a.warte(1500)
    l, o, r, u = a.kasten("#karte")
    assert a.ist_daheim() and u < a.daheim()[1] - 8 and o > 0 and a.stoert() == [] and a.gemalt()[0] == pytest.approx([l - 2, o - 2, r + 2, u + 2], abs=2.5)  # sie ist jetzt der Rand der Karte, und ihr Tropfen bleibt darunter liegen


def test_die_knoepfe_stehen_ueber_der_taskleiste(a):
    x, y = a.figure()
    a.stell(x + 14, a.bottom + 9)  # die Symbole von Windows liegen gleich unter ihr: Wer dorthin will, meint nicht sie
    a.warte(1500)
    assert not a.klasse("bedient") and a.knoepfe() in ([], ["figur"])
    a.stell(x - 90, y - 160)
    a.warte(100)
    a.stell(x, y)
    a.warte(900)
    assert a.klasse("bedient") and a.stoert() == []
    for was in ("einstellungen", "tippen", "mikro"):
        assert a.ort_von(was)[1] < a.bottom - 20


def unter_ihr(a): return [f.action["was"] for f in a.fang.areas if f.box[3] > (a.bottom + 1) * a.dpr]


@pytest.mark.parametrize("g, dpr", [(1, 1), (.8, 1), (1.25, 1.5), (1.5, 1)])
def test_kein_knopf_nimmt_der_taskleiste_einen_klick(neu, g, dpr):
    """Auch das Kreuz nicht, was sie auch gerade tut. Wer kurz auf ihr ruht und dann ein Symbol darunter anklickt, trifft das Symbol."""
    a = neu(dpr=dpr)
    a.send(art="bedienung", figur=g, schrift=1)
    lagen = {"ruht": lambda: None, "denkt": lambda: a.zustand("thinking"), "mit Schrift": lambda: (a.zustand("thinking"), a.send(art="stand", text="Sucht die Rechnung"), a.send(art="persistent", an=True, text="Runde 2")),
             "redet": lambda: (a.zustand("speaking"), a.send(art="sage", text="Ich habe die Rechnung gefunden.", haelt=True)), "Karte": lambda: a.karte()}
    for name, mach in lagen.items():
        mach()
        a.warte(1500)
        zur_figur(a)
        a.warte(400)
        k = a.js(KREUZ)
        assert k and k["drin"] and k["auf"] == [] and {"figur", "figur_weg"} <= set(a.knoepfe()) and unter_ihr(a) == [], (name, k)
        for i in range(-3, 4):  # überall unter ihr, gleich nachdem man auf ihr ruhte
            x, y = a.figure()
            a.stell(x, y)
            a.warte(300)
            a.stell(x + 30 * i, a.bottom + 5)
            a.warte(60)
            vor, nahm = a.durch, len(a.tat)
            a.click()
            assert (a.durch, len(a.tat)) == (vor + 2, nahm), (name, i)  # drücken und loslassen
        a.stell(200, 60)
        a.warte(900)


@pytest.mark.parametrize("g", [1, 1.5])
@pytest.mark.parametrize("text", ["Ich habe die Rechnung gefunden.", "Die Rechnung liegt im Ordner Belege, und die Mail an die Hausverwaltung ist als Entwurf gespeichert."])
def test_der_satz_macht_den_knoepfen_platz_und_kommt_danach_zurueck(neu, g, text):
    a = neu()
    a.send(art="bedienung", figur=g, schrift=1)
    a.zustand("speaking")
    a.send(art="sage", text=text, haelt=True)
    a.warte(1500)
    vorher = a.kasten("#blase")
    a.stell(*a.figure())
    a.warte(1200)
    assert a.klasse("bedient") and a.stoert() == [] and {"halt", "tippen", "mikro"} <= set(a.knoepfe())
    a.stell(200, 60)
    a.warte(1500)
    assert not a.klasse("bedient") and a.kasten("#blase") == pytest.approx(vorher, abs=1.5)


@pytest.mark.parametrize("b, h, g", [(1280, 720, 1), (1280, 720, 1.5), (1024, 640, 1), (1920, 1080, 1.5)])
def test_eine_lange_karte_liegt_nie_auf_ihr(neu, b, h, g):
    """Hat die Karte weder über noch neben ihr Platz, rückt sie der Taskleiste entlang zur Seite, und danach wieder zurück."""
    a = neu(breite=b, hoehe=h)
    a.send(art="bedienung", figur=g, schrift=1)
    a.warte(1200)
    a.karte(inhalt="Guten Tag\n\n" + "\n".join(f"Zeile {i}: Die Heizung im dritten Stock ist seit gestern kalt, und niemand meldet sich." for i in range(18)))
    a.warte(1800)
    x, y = a.figure()
    assert a.stoert() == [] and y == pytest.approx(a.daheim(g)[1], abs=1) and 40 * g < x < b - 40 * g
    a.stell(x, y)
    a.warte(900)
    assert a.stoert() == [] and a.js(KREUZ)["auf"] == [] and unter_ihr(a) == [] and a.figure() == [x, y]
    a.stell(200, 60)
    a.send(art="karte_weg")
    a.zustand("idle")
    a.warte(2500)
    assert a.ist_daheim(g) and a.js(HAENGT_NICHTS) == []


@pytest.mark.parametrize("wie", ["weg", "klein"])
@pytest.mark.parametrize("bleibt", [True, False])
def test_unter_der_maus_weggeschickt_und_wieder_geholt_ist_sie_daheim(a, wie, bleibt):
    """bleibt: Die Maus liegt noch dort, wenn sie zurückkommt, und fährt erst danach weg."""
    zur_figur(a)
    assert a.klasse("bedient")
    a.send(art="abseits", an=True, wie=wie, kanten=["links", "rechts"])
    a.warte(2500)
    if not bleibt:
        a.stell(500, 60)
        a.warte(900)
    a.send(art="abseits", an=False)
    a.zustand("idle")
    a.warte(2000)
    a.stell(500, 60)
    a.warte(4000)
    assert a.ist_daheim() and a.js(HAENGT_NICHTS) == [] and not a.rechnet()
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.warte(1200)
    assert a.figure() == pytest.approx([326, 230], abs=1)


# -- Zeigen und Klicken ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("g, dpr", [(1, 1), (.8, 1), (1.5, 1), (1, 1.5), (1.25, 1.25), (1, 2)])
def test_die_spitze_liegt_genau_auf_der_stelle(neu, g, dpr):
    """Bei jeder Grösse und Skalierung, auch in den Ecken und unten auf der Taskleiste. Ihr Körper liegt daneben, nie darauf."""
    a = neu(dpr=dpr)
    a.send(art="bedienung", figur=g, schrift=1)
    a.zustand("thinking")
    for x, y in ((640, 260), (4, 4), (B - 6, 8), (B - 5, H - 6), (30, H - 20), (550, H - 60)):
        a.send(art="flieg", x=round(x * dpr), y=round(y * dpr))
        a.warte(1300)
        k, nah = a.gemalt(round(x * dpr) / dpr, round(y * dpr) / dpr)
        fx, fy = a.figure()
        tip = a.js(f"(() => {{ const f = {A}.springs, u = {A}.size / 128; return [f.tipX.x * u, f.tipY.x * u]; }})()")
        assert [fx + tip[0], fy + tip[1]] == pytest.approx([x, y], abs=.75), (x, y)  # die Rechnung
        assert nah < 2.4 * max(g, 1), (x, y, nah)  # und das Bild: Der äusserste Punkt ist weich
        if not a.m("homeDrop"):  # so nah bei daheim malt sie den Tropfen, der dort liegt, gleich mit
            assert k[2] - k[0] < 46 * g and k[3] - k[1] < 46 * g  # ein kurzer Tropfen, kein langer Zeiger


def test_nach_dem_klick_fliegt_sie_heim_und_dazwischen_nicht(a):
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.send(art="tippe", x=300, y=200)  # geklickt ist oft schon, bevor sie da ist
    a.warte(700)
    assert a.figure() == pytest.approx([326, 230], abs=1) and a.js("!document.getElementById('figur').classList.contains('daheim')")
    assert a.js("(() => { const q = document.querySelector('#auroradaheim canvas'); return getComputedStyle(q).visibility; })()") == "visible"  # daheim liegt so lange ein Tropfen von ihr
    a.warte(200)
    a.send(art="flieg", x=520, y=260)  # der nächste Klick, bevor sie heimfliegt
    hoch = []
    for _ in range(20):
        a.warte(33)
        hoch.append(a.figure()[1])
    assert max(hoch) < 300 and a.figure() == pytest.approx([546, 290], abs=1)
    a.send(art="tippe", x=520, y=260)
    a.warte(2200)
    assert a.ist_daheim() and a.m("state") == "thinking"
    a.warte(600)
    assert a.js("getComputedStyle(document.querySelector('#auroradaheim canvas')).visibility") == "hidden"


def test_vor_dem_klick_wartet_sie_auf_ihn(a):
    """[hand] klickpause_s bis drei Sekunden: So lange zeigt sie auf die Stelle."""
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.warte(3600)
    assert a.figure() == pytest.approx([326, 230], abs=1)
    a.send(art="tippe", x=300, y=200)
    a.warte(2200)
    assert a.ist_daheim()


def test_solange_sie_zeigt_gehoert_die_stelle_dem_fenster_darunter(a):
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.warte(1000)
    a.stell(312, 212)
    a.warte(900)
    assert not a.klasse("bedient") and a.knoepfe() == [] and not a.druecke()
    a.lass()


@pytest.mark.parametrize("g, dpr, unterricht", [(1, 1, False), (.8, 1, False), (1.5, 1.25, False), (1, 1, True)])
def test_unterwegs_ist_sie_frei_und_stopp_und_kreuz_bleiben_an_ihrem_platz(neu, g, dpr, unterricht):
    """Um ihren Körper geht nichts auf, und jeder Klick dort gehört dem Fenster. Unten in der Mitte gehen Stopp, Tippen und Mikrofon auf wie immer, und sie fliegt derweil weiter."""
    a = neu(dpr=dpr)
    a.send(art="bedienung", figur=g, schrift=1)
    a.send(art="unterricht", an=unterricht)
    a.zustand("speaking")
    orte = ((300, 200), (B - 12, 14), (820, 150))
    for x, y in orte:
        a.send(art="flieg", x=round(x * dpr), y=round(y * dpr), text="Hier klicken Sie, dann öffnet sich die Rechnung.")
        a.warte(1500)
        fx, fy = a.figure()
        a.stell(fx + (120 if fx < B / 2 else -120), fy + 90)
        a.warte(100)
        a.geh(fx, fy, 6)
        a.warte(900)
        assert not a.klasse("bedient") and a.knoepfe() == [] and not a.hat("#kreuz.da"), (x, y, a.knoepfe())
        vor = a.durch
        a.click()
        assert a.durch == vor + 2, (x, y)  # drücken und loslassen
    hx, hy = a.daheim(g)
    a.stell(hx - 160, hy - 60)
    a.warte(100)
    a.geh(hx, hy, 8)
    a.warte(900)
    k = a.js(KREUZ)
    assert k and k["was"] == "figur_weg" and k["drin"] and k["auf"] == [] and {"halt", "figur_weg"} <= set(a.knoepfe()) and a.knopfplatz() == pytest.approx([hx, hy], abs=1)
    for x, y in orte[:2]:  # die Knöpfe sind offen, und sie fliegt trotzdem
        a.send(art="flieg", x=round(x * dpr), y=round(y * dpr), text="Und hier.")
        a.warte(1500)
        assert a.gemalt(x, y)[1] < 2.4 * max(g, 1) and a.klasse("bedient") and a.knopfplatz() == pytest.approx([hx, hy], abs=1), (x, y)
    a.geh(k["x"], k["y"], 20, 40)
    a.click()
    assert a.tat[-1] == {"was": "figur_weg"}
    a.send(art="unterricht", an=False)
    a.fort(["rechts"])
    a.warte(1700)
    assert a.steckt() == "weg" and a.covers() == 0
    a.send(art="abseits", an=False)
    a.zustand("idle")
    a.warte(5000)
    assert a.ist_daheim(g) and a.js(HAENGT_NICHTS) == []


def test_an_ihrem_platz_gepackt_kommt_sie_von_unterwegs_in_die_hand(a):
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.warte(1200)
    x, y = a.daheim()
    a.stell(x - 160, y - 60)
    a.warte(100)
    a.geh(x, y, 8)
    a.warte(900)
    assert a.druecke()
    a.geh(x + 200, y - 260, 10)
    a.warte(700)
    assert a.figure() == pytest.approx([x + 200, y - 260], abs=8)
    a.lass()
    a.stell(200, 60)
    a.warte(2500)
    assert a.ist_daheim()


def test_wird_sie_groesser_waehrend_sie_zeigt_bleibt_die_spitze_auf_der_stelle(a):
    a.zustand("speaking")
    a.send(art="flieg", x=300, y=200, text="Hier klicken Sie, dann öffnet sich die Rechnung.")
    a.warte(1400)
    for g in (1.5, .8, 1):
        a.send(art="bedienung", figur=g, schrift=1)
        a.warte(900)
        assert a.gemalt(300, 200)[1] < 2.4 * max(g, 1) and a.figure() == pytest.approx([300 + 26 * g, 200 + 30 * g], abs=1), g


@pytest.mark.parametrize("bewegung", ["bogen", "tropfen", "strom"])
def test_kein_flug_verlaesst_das_bild_und_jeder_kommt_an(neu, bewegung):
    a = neu(bewegung=bewegung)
    a.zustand("thinking")
    for x, y in ((60, 60), (B - 60, 90), (420, 330), (900, 560)):
        a.send(art="flieg", x=x, y=y)
        for _ in range(26):
            a.warte(33)
            fx, fy = a.figure()
            assert 0 < fx < B and 0 < fy < H
        assert math.hypot(a.figure()[0] - x, a.figure()[1] - y) == pytest.approx(math.hypot(26, 30), abs=1)
    a.send(art="tippe", x=900, y=560)
    a.warte(2600)
    assert a.ist_daheim() and a.m("scale") == 1


# -- Erklären --------------------------------------------------------------------------------------------------------------------------
TAFEL = [{"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 180, "y": 80, "x2": 640, "y2": 430}, {"form": "kreis", "nr": "k1", "x": 260, "y": 170, "x2": 400, "y2": 290}, {"form": "pfeil", "nr": "p1", "x": 440, "y": 200, "x2": 600, "y2": 340}]


@pytest.mark.parametrize("g", [.8, 1, 1.5])
def test_beim_zeichnen_sitzt_ihre_spitze_auf_der_tinte(neu, g):
    a = neu()
    a.send(art="bedienung", figur=g, schrift=1)
    a.zustand("thinking")
    a.send(art="zeichne", dauer_ms=20000, formen=[{"form": "pfeil", "nr": f"l{i}", "x": 200, "y": 160 + 90 * i, "x2": 900, "y2": 260 + 90 * i} for i in range(3)])
    da, abstand = 0, []
    for _ in range(90):
        a.warte(33)
        q = a.js(f"""(() => {{ const p = document.getElementById('spitze'); if (!p.classList.contains('an')) return null; const m = {A}, u = m.size / 128, t = p.style.transform.match(/-?[\\d.]+/g).map(Number), f = document.getElementById('figur').style.transform.match(/-?[\\d.]+/g).map(Number);
          return m.springs.tip.x > .97 ? [f[0] + m.springs.tipX.x * u * .62 - t[0], f[1] + m.springs.tipY.x * u * .62 - t[1]] : null; }})()""")
        if q:
            da += 1
            abstand.append(math.hypot(*q))
    assert da > 20 and sorted(abstand)[int(len(abstand) * .7)] < 1.5  # zwischen zwei Strichen ist sie unterwegs, auf dem Strich sitzt sie genau
    a.warte(2500)
    assert a.ist_daheim(g) and not a.klasse("klein")


def test_ist_die_tafel_fertig_wohnt_sie_wieder_unten_und_der_satz_steht_unter_der_tafel(a):
    a.zustand("speaking")
    a.send(art="zeichne", formen=TAFEL, dauer_ms=60000, bleibt=True)
    a.send(art="sage", text="Der Bremsweg wächst mit dem Quadrat der Geschwindigkeit.")
    a.warte(5000)
    assert a.ist_daheim() and a.stoert() == []
    l, o, r, u = a.kasten(".brett")
    assert a.kasten("#blase")[1] >= u


def test_im_unterricht_bleibt_sie_neben_der_tafel_solange_sie_erklaert(a):
    a.send(art="unterricht", an=True)
    assert not a.klasse("klein")  # daheim ist sie so gross wie sonst
    a.zustand("speaking")
    a.send(art="zeichne", formen=TAFEL, dauer_ms=60000, bleibt=True, lektion=True)
    a.warte(5000)
    x, y = a.figure()
    l, o, r, u = a.kasten(".brett")
    assert a.klasse("klein") and not (l < x < r and o < y < u) and y < u + 60 and not a.klasse("daheim")
    a.zustand("idle")
    a.warte(2600)
    assert a.ist_daheim() and not a.klasse("klein")


def test_auf_eine_marke_zeigt_sie_und_bleibt_solange_man_ihr_folgt(a):
    a.zustand("speaking")
    a.send(art="marken", setze=[{"form": "kreis", "id": "m1", "x": 300, "y": 200, "x2": 420, "y2": 250}], dauer_ms=60000)
    a.send(art="fuehrung", marke="m1")
    a.warte(6000)
    x, y = a.figure()
    f = a.js(f"(() => {{ const m = {A}, u = m.size / 128, s = document.getElementById('figur').classList.contains('klein') ? .62 : 1; return [m.springs.tip.x, m.springs.tipX.x * u * s, m.springs.tipY.x * u * s]; }})()")
    assert f[0] == pytest.approx(1, abs=.02) and 280 < x + f[1] < 440 and 180 < y + f[2] < 270 and not a.klasse("daheim")
    a.send(art="fuehrung", marke="")
    a.zustand("idle")
    a.warte(2600)
    assert a.ist_daheim()


# -- Vollbild --------------------------------------------------------------------------------------------------------------------------
def test_im_vollbild_geht_sie_in_die_kante_und_kommt_nur_gerufen(a):
    a.film(True)
    a.warte(1900)
    assert a.steckt() == "weg" and a.covers() == 0 and not a.rechnet()
    a.stell(B / 2, H - 1)
    a.warte(1500)
    assert a.covers() == 0 and a.knoepfe() == []  # sonst käme sie bei jeder Videoleiste
    a.zustand("thinking")
    a.warte(1500)
    assert a.covers() == 0  # denken darf sie dort
    a.zustand("speaking")
    a.send(art="sage", text="Es dauert noch zehn Minuten.")
    a.warte(2300)
    assert a.covers() > 300 and a.figure() == pytest.approx(a.daheim(), abs=1)
    a.send(art="sage", text="")
    a.zustand("idle")
    a.warte(2500)
    assert a.steckt() == "weg" and a.covers() == 0
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)  # sie zeigt auch im Film, und geht wieder
    a.warte(1900)
    assert a.figure() == pytest.approx([326, 230], abs=1)
    a.send(art="tippe", x=300, y=200)
    a.warte(4200)
    assert a.steckt() == "weg" and a.covers() == 0
    a.zustand("idle")
    a.film(False)
    a.warte(1800)
    assert a.ist_daheim() and a.steckt() == "da"


# -- Reflexe und Video --------------------------------------------------------------------------------------------------------------------
def test_die_lernkarte_neben_ihr_liegt_nicht_auf_der_taskleiste(neu):
    """Als zweite Bühne auf dem anderen Bildschirm, wo nur Karte und Figur stehen (test_lernkarte_seite.py)."""
    a = neu(breite=1920, hoehe=1080)
    a.zustand("acting")
    for n in range(1, 4):
        lernkarte.reflex(a, "uebt", titel="Agar", nr=n, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=None, worte=lernkarte.W, davor=[], ohneFlug=True)
        lernkarte.reflex(a, "stand", punkte=None, haende=9 * n, sekunden=3.0, griffe=[])
        a.warte(1200)
        karte, figur = lernkarte.sieh(a)["karte"], a.gemalt()[0]
        assert karte and karte[3] <= a.bottom and not lernkarte.trifft(karte, figur) and a.ist_daheim(), (karte, figur)


def test_spielt_ein_reflex_auf_ihrem_platz_ist_sie_so_lange_nicht_da(neu):
    a = neu(breite=1920, hoehe=1080)
    a.zustand("thinking")
    for feld, da in (([660, 300, 1260, 1030], False), ([0, 90, 800, 900], True)):
        lernkarte.reflex(a, "laeuft", titel="Agar", meidet=feld, worte=lernkarte.W, spaet=0)
        a.warte(1500)
        assert (a.covers() > 300) is da and lernkarte.sieh(a)["pille"], feld
        lernkarte.reflex(a, "weg")
        a.warte(2500)
        assert a.ist_daheim() and a.js(HAENGT_NICHTS) == []


@pytest.mark.parametrize("g, leiste", [(1, 48), (1.5, 48), (1, 72), (.8, 0)])
def test_der_untertitel_im_video_steht_ueber_ihr_und_springt_nicht(neu, g, leiste):
    a = neu(leiste=leiste)
    a.send(art="bedienung", figur=g, schrift=1)
    a.zustand("thinking")
    a.send(art="stand", text="Sucht die Rechnung")
    a.send(art="persistent", an=True, text="Runde 2")
    a.send(art="chat", an=True, text="Chat verbunden")
    a.warte(900)
    a.send(art="prompt", text="Such mir bitte die Rechnung vom Zahnarzt.")
    a.warte(900)
    l, o, r, u = a.kasten("#prompt")
    assert u <= min(a.kasten(q)[1] for q in ("#stand .da", "#anlauf", "#chatzeichen")) and u <= a.gemalt()[0][1]
    a.send(art="flieg", x=300, y=200)
    for _ in range(12):
        a.warte(66)
        assert a.kasten("#prompt")[1] == pytest.approx(o, abs=1)
    a.send(art="skin", wer="morph")
    a.warte(900)
    assert a.kasten("#prompt")[3] == pytest.approx(H - 48, abs=1)  # bei Morph dort, wo er immer stand


# -- Stille und Zuschauen ---------------------------------------------------------------------------------------------------------------
def test_klein_wenn_sie_nichts_tut_und_beim_fokus_bleibt_sie_daheim(a):
    """Morph geht dafür an den Rand. Sie wohnt schon dort, wo sie nicht stört, und macht sich nur klein."""
    for an, aus in ((dict(art="bedienung", figur=1, schrift=1, klein=True), dict(art="bedienung", figur=1, schrift=1)), (dict(art="wo", an=True, platz=False, klein=True), dict(art="wo", an=False, platz=False))):
        a.send(**an)
        a.zustand("idle")
        a.warte(9000)
        assert a.klasse("klein") and a.klasse("abseits") and a.figure() == pytest.approx(a.daheim(), abs=1) and not a.rechnet()
        a.zustand("listening")
        a.warte(900)
        assert not a.klasse("klein") and a.ist_daheim()
        a.send(**aus)
        a.zustand("idle")
        a.warte(4000)
        assert a.ist_daheim() and a.js(HAENGT_NICHTS) == []


def test_beim_zuschauen_bleibt_sie_daheim_und_das_licht_liegt_am_fenster(a):
    a.schaut()
    a.warte(400)
    assert a.ist_daheim() and a.hat("#schaurand.da")  # der Stern läuft um das Fenster
    a.warte(3000)
    assert a.ist_daheim() and a.js(HAENGT_NICHTS) == []
    a.send(art="zuschauen", an=False)
    a.zustand("idle")
    a.warte(4000)
    assert a.ist_daheim() and not a.hat("#schaurand.da")


def test_wo_malst_du_nennt_auch_den_tropfen_daheim(a):
    """Videomodus ohne Blinzeln (morph/desktop/underneath.py): Was hier fehlt, stünde auf Claudes Bild."""
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.warte(1300)
    a.send(art="decke", nr=7, ruhig=False)
    a.warte(100)
    orte = {n: k for n, *k in next(json.loads(t[8:]) for t in reversed(a.roh) if t.startswith("ANTWORT:") and '"decke"' in t)["decke"]}
    drin = lambda k, x, y, r: k[0] <= x - r and k[1] <= y - r and k[2] >= x + r and k[3] >= y + r  # noqa: E731
    assert any(n.startswith("auroradaheim") and drin(k, *a.daheim(), 8) for n, k in orte.items()) and any(n.startswith("figur") and drin(k, 326, 230, 30) for n, k in orte.items())
    assert not [k for k in orte.values() if (k[2] - k[0]) * (k[3] - k[1]) > .5 * B * H]


# -- "Geh weg", das Kreuz, hervorholen: wie bei Morph -----------------------------------------------------------------------------------
@pytest.mark.parametrize("zustand", ZUSTAENDE)
def test_aus_jedem_zustand_bleibt_kein_rest_und_nichts_rechnet(a, zustand):
    a.send(art="modus", schwarm=3)
    a.zustand(zustand)
    a.send(art="pegel", wert=.7)
    a.warte(700)
    a.fort()
    a.warte(250)
    assert a.steckt() in ("flug", "hinein")
    a.warte(950)
    assert a.steckt() == "weg" and a.covers() == 0 and a.js(f"[{A}.target, {A}.state]") == ["idle", zustand]
    for _ in range(3):
        a.send(art="aussehen", fable=True)
        a.send(art="persistent", an=True, text="Runde 2")
        a.warte(100)
        assert not a.rechnet() and a.covers() == 0


def test_gerufen_kommt_sie_sofort_auch_mitten_im_verschwinden(a):
    for wann in (60, 250, 420, 600, 760, 1500):
        a.zustand("idle")
        a.warte(1800)
        a.fort()
        a.warte(wann)
        a.send(art="abseits", an=False)
        a.zustand("listening")
        a.warte(300)
        assert a.m("target") == "listening" and a.covers() > 1500, wann
        a.warte(1900)
        assert a.steckt() == "da" and a.m("rim") is None and a.ist_daheim() and a.js("document.getElementById('figur').className.split(' ').sort().join(' ')") == "daheim fluessig", wann


def test_weggeschickt_sagt_sie_es_am_rand_und_geht_wieder(a):
    """Still wegbleiben: Denken holt sie nicht hervor, reden schon, und zwar dort, nicht an ihrem Stammplatz, von dem man sie fortschickte."""
    a.fort()
    a.warte(1500)
    a.zustand("thinking")
    a.warte(2000)
    assert a.steckt() == "weg"
    a.send(art="flieg", x=300, y=200)
    a.warte(900)
    assert a.covers() == 0
    a.zustand("speaking")
    a.warte(2200)
    assert a.covers() > 300 and min(a.figure()[0], B - a.figure()[0]) < 130 and not a.klasse("daheim")
    a.zustand("idle")
    a.warte(3000)
    assert a.steckt() == "weg" and a.covers() == 0


@pytest.mark.parametrize("kante", ["rechts", "links", "oben", "unten"])
def test_aus_der_kante_lockt_man_sie_und_zieht_sie_heraus(a, kante):
    a.fort([kante])
    a.warte(1600)
    a.kante = kante
    x, y = ort = a.an_der_kante()
    a.stell(550, 300)
    a.warte(200)
    assert a.covers() == 0 and a.knoepfe() == []
    a.stell(*ort)
    a.warte(800)
    assert a.covers() > 120 and a.knoepfe() == ["hervor"] and not a.rechnet()  # steht die Maus still, steht auch sie
    a.stell(*ort)
    assert a.druecke() and a.steckt() == "zug"
    dx, dy = HINEIN[kante]
    for i in range(1, 8):
        a.stell(x + dx * 7 * i, y + dy * 7 * i)
        a.warte(33)
    assert a.steckt() == "zug" and a.klasse("versteckt")
    for i in range(1, 16):
        a.stell(x + dx * (49 + 12 * i), y + dy * (49 + 12 * i))
        a.warte(33)
    assert a.steckt() == "da" and not a.klasse("versteckt") and not a.klasse("kuppe")
    a.stell(480, 300)
    a.warte(600)
    assert a.figure() == pytest.approx((480, 300), abs=70)
    a.lass()
    a.stell(900, 40)
    a.warte(2500)  # bis sie ruhig dasteht: Vom Rand bis nach Hause ist es weit
    wo = a.figure()
    assert len(a.platz()) == 1 and not a.tat
    a.zustand("idle")
    a.warte(4000)
    assert a.figure() == pytest.approx(wo, abs=2)  # dort wohnt sie jetzt


def test_zu_frueh_losgelassen_schnellt_sie_zurueck_und_ein_klick_ruft_sie(a):
    a.fort(["rechts"])
    a.warte(1600)
    a.kante = "rechts"
    x, y = a.an_der_kante()
    for weit in (42, 0):
        a.stell(x, y)
        a.warte(800)
        a.stell(x, y)
        assert a.druecke()
        for i in range(1, 7):
            a.stell(x - weit * i / 6, y)
            a.warte(33)
        a.lass()
        if weit:
            a.stell(600, 300)
            a.warte(700)
            assert a.steckt() == "weg" and a.covers() == 0 and not a.tat and not a.platz() and not a.rechnet()
    assert a.tat == [{"was": "hervor"}]
    a.send(art="abseits", an=False)
    a.warte(2400)
    assert a.ist_daheim()


@pytest.mark.parametrize("dpr", [1.0, 1.5])
def test_in_jeder_lage_schickt_das_kreuz_sie_weg(neu, dpr):
    """Dieselben Lagen wie bei Morph (test_uebergaenge_seite.py)."""
    a = neu(dpr=dpr)
    for name, mach in LAGEN.items():
        a.stell(200, 400)
        mach(a)
        a.warte(2600)
        assert not a.hat("#kreuz.da"), name
        zur_figur(a)
        k = a.js(KREUZ)
        assert k and k["was"] == "figur_weg" and k["zahl"] == 1 and k["breit"] >= 28 and k["drin"] and k["auf"] == [], (name, k)
        a.geh(k["x"], k["y"], 25, 40)
        neu_ = a.js(KREUZ)
        assert neu_ and [neu_["x"], neu_["y"]] == pytest.approx([k["x"], k["y"]], abs=1.5) and a.hat("#kreuz.drauf"), (name, k, neu_)
        a.click()
        assert a.tat[-1] == {"was": "figur_weg"}, name
        a.fort(["rechts"])
        a.warte(1700)
        assert a.klasse("versteckt") and a.covers() == 0 and not a.hat("#kreuz.da") and a.js("getComputedStyle(document.querySelector('#auroradaheim canvas')).visibility") == "hidden", name  # auch daheim bleibt kein Tropfen liegen
        for d in (dict(art="karte_weg"), dict(art="zuschauen", an=False), dict(art="unterricht", an=False), dict(art="wischen"), dict(art="sage", text=""), dict(art="abseits", an=False), dict(art="zustand", zustand="idle")):
            a.send(**d)
        a.warte(5000)
        assert a.ist_daheim() and a.js(HAENGT_NICHTS) == [], name


# -- Ziehen ----------------------------------------------------------------------------------------------------------------------------
def test_zieht_man_sie_weg_fliegt_sie_nach_unten_in_die_mitte_zurueck(a):
    for ort in ((860, 250), (60, 60), (B / 2 + 14, a.bottom - 60), (B - 40, a.bottom - 30)):
        a.zieh(*ort)
        a.warte(1800)
        assert a.ist_daheim(), ort
    assert a.platz() == ["PLATZ:[0.5,1]"] * 4  # das Hauptprogramm erfährt nur, auf welchem Bildschirm sie jetzt wohnt
    a.zustand("thinking")
    a.zieh(860, 250)
    a.warte(1800)
    assert a.ist_daheim()  # auch, während sie arbeitet
    a.send(art="platz", wo=[.1, .2])  # ein Platz, den Morph einmal hatte
    a.zustand("idle")
    a.warte(2500)
    assert a.ist_daheim()


def test_ihre_knoepfe_sind_aus_ihrem_stoff_und_die_von_morph_bleiben(a):
    """Tiefes Blau im Dunkeln, helle Perle im Hellen. Was etwas bedeutet, sieht man in jedem Stoff: Mikrofon aus, Stopp."""
    farbe = lambda q="": a.js("""q => { const e = document.createElement('button'); e.className = 'tropfen' + (q === 'halt' ? ' halt' : ''); if (q && q !== 'halt') e.dataset.wie = q; document.body.append(e);
        const s = getComputedStyle(e), w = [s.backgroundColor, s.color]; e.remove(); return w; }""", q)  # noqa: E731
    hell = lambda f: sum(map(float, re.findall(r"[\d.]+", f)[:3])) / 3  # noqa: E731
    seh = {}
    for stoff, tu in {"aurora": {"art": "tafel", "ton": "dunkel"}, "perle": {"art": "tafel", "ton": "hell"}, "": {"art": "skin", "wer": "morph"}}.items():
        a.send(**tu)
        a.warte(300)
        assert a.js("document.documentElement.dataset.stoff || ''") == stoff
        seh[stoff] = [farbe(q) for q in ("", "aus", "immer", "halt")]
        assert len({tuple(f) for f in seh[stoff]}) == 4 and all(abs(hell(g) - hell(v)) > 90 for g, v in seh[stoff]), seh[stoff]  # vier Bedeutungen, jede gut zu lesen
    assert hell(seh["perle"][0][0]) > 200 > 60 > hell(seh["aurora"][0][0]) and seh[""][0][0] == "rgb(14, 26, 28)"


def test_auf_einem_anderen_bildschirm_wohnt_sie_an_derselben_stelle(a):
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    a.warte(250)
    a.send(art="umzug", nr=1)
    a.send(art="schirm", links=B, oben=0, breite=B, hoehe=H)
    a.warte(400)
    assert a.figure() == pytest.approx([B / 2, H - 41.5 * 120 / 128], abs=1)  # dort ist noch keine Taskleiste gemeldet
    a.send(art="leiste", links=B, oben=0, unten=a.bottom, voll=False)
    a.warte(900)
    assert a.ist_daheim() and a.js(HAENGT_NICHTS) == []


HAENGT_NICHTS = """['klein', 'blass', 'zeigt', 'bedient', 'abseits', 'versteckt', 'kuppe', 'inkante', 'unterwegs'].filter(k => document.getElementById('figur').classList.contains(k)).concat(+getComputedStyle(document.body).opacity < .99 ? ['blass'] : [])"""


def test_ohne_bewegungen_blendet_sie_nur_ueber(neu):
    a = neu(ruhig=True)
    a.zustand("thinking")
    a.send(art="flieg", x=300, y=200)
    orte = set()
    for _ in range(30):
        a.warte(16)
        orte.add(tuple(round(v) for v in a.figure()))
    assert orte == {tuple(round(v) for v in a.daheim()), (326, 230)}  # hier aus, dort ein: nichts dazwischen
    a.send(art="tippe", x=300, y=200)
    a.warte(1600)
    assert a.ist_daheim() and a.js(f"getComputedStyle({A}).opacity") == "1"


def test_faellt_die_grafikkarte_aus_uebernimmt_der_gezeichnete_tropfen_bis_sie_wieder_zeichnet(a):
    # "void": Playwright calls a function that an expression returns
    a.js("void (window.ZU = true, HTMLCanvasElement.prototype.getContext = (alt => function (art, ...x) { return art === 'webgl2' && window.ZU ? null : alt.call(this, art, ...x); })(HTMLCanvasElement.prototype.getContext))")
    a.js(f"{A}.gl.getExtension('WEBGL_lose_context').loseContext()")
    a.warte(200)
    a.bis(f"!{A}")
    a.zustand("idle")
    a.warte(5000)
    assert not a.klasse("fluessig") and not a.klasse("daheim") and min(a.figure()[0], B - a.figure()[0]) == pytest.approx(112, abs=2)
    a.js("window.ZU = false")
    a.warte(12000)
    assert a.klasse("fluessig") and a.ist_daheim() and a.gemalt()[0][2] > 0


# -- Add-ons -----------------------------------------------------------------------------------------------------------------------------
FERN = """<!doctype html><script>addEventListener('message',e=>{const f=e.data&&e.data.fern;if(!f)return;e.stopImmediatePropagation();let weit=0,da=0;for(const c of document.querySelectorAll('canvas')){if(c.width<2)continue;const k=c.getBoundingClientRect(),z=k.width/c.width,d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
for(let i=3;i<d.length;i+=4)if(d[i]>128){const n=(i-3)/4;da++;weit=Math.max(weit,Math.hypot(k.left+(n%c.width+.5)*z-f[0],k.top+(Math.floor(n/c.width)+.5)*z-f[1]))}}console.log('FERN:'+JSON.stringify([da,weit]))},true)</script>"""


def test_die_goldnaht_endet_an_ihrem_rand(browser):  # noqa: F811
    """Der ganze Weg bis ins Add-on, durch den Wirt (web/addon.html): Mit ihrem Umriss bleibt der Riss auf ihr, ohne ihn stünde er dort, wo Morph wäre."""
    rand, html = {}, FERN + "".join(t.split(">", 1)[1] for t in (UHR, addons.page_of(str(addons.ROOT / "goldnaht" / "index.html"))))
    for wer in ("aurora", "morph"):
        w = Wirt(browser, html)
        w.bis(lambda: w.sagte("bereit"))
        d = SimpleNamespace(config=configuration.Config({"buehne": {"skin": wer}}), voice=None, user_is_talking=lambda: False)
        w.send(art="lage", **addons.Addons._situation(SimpleNamespace(morph=d, _figure=(500.0, 350.0, 60.0), _may_sound=lambda: False)))
        weit = 0.0
        w.send(art="los", daten={"was": "riss", "kennung": 7})
        for t in (.1, .5, .8, 1.1):
            bis_zeit(w, t)
            n = len(w.zeilen)
            w.pg.evaluate("frames[0].postMessage({ fern: [500, 350] }, '*')")
            da, q = json.loads(w.bis(lambda: next((z[5:] for z in w.zeilen[n:] if z.startswith("FERN:")), None)))
            weit = max(weit, q)
        rand[wer] = weit
        w.zu()
    r = 30.5 / 64 * 60  # ihr Halbmesser bei r 60
    assert r * .8 < rand["aurora"] < r + 2.5 and rand["morph"] > r + 4, rand
