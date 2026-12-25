"""Jeder Zustand der Figur ist von jedem anderen aus sauber erreichbar. Die echte Seite in Chromium, mit gestellter Uhr
(gestellte_uhr.js): Er sitzt beim Zuschauen auf der Fensterkante und redet, zeichnet, fragt mit einer Karte; das Fenster wandert; man zieht ihn weg; er schlüpft in die Kante und kommt wieder hervor.
Braucht einen Browser, sonst überspringen sich die Tests."""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import buehne_im_browser as bb  # noqa: E402
from test_bedienung_seite import browser  # noqa: F401,E402

FENSTER, GROSS, B, H = [180, 190, 980, 640], [0, 0, 1100, 652], 1100, 700
UHR = Path(__file__).with_name("gestellte_uhr.js").read_text(encoding="utf-8")
# Was nicht so ist, wie es sein soll, wenn er nichts mehr zu tun hat. Leer: Er steht zu Hause, gross, ganz, und nichts hängt mehr an ihm
HAENGT = """(() => { const q = s => document.querySelector(s), f = q('#figur'), r = q('#bedienung').getBoundingClientRect(), aus = [];
  for (const k of ['klein', 'blass', 'zeigt', 'bedient', 'abseits', 'versteckt', 'kuppe', 'inkante']) if (f.classList.contains(k)) aus.push(k);
  for (const s of ['#spitze.an', '#blase.da', '#karte.da', '#schau .pille.da', '#schau .kante.da', '#schaurand.da', '#kuppe.da']) if (q(s)) aus.push(s);
  if (+getComputedStyle(f).opacity < .99 || getComputedStyle(f).visibility !== 'visible' || +getComputedStyle(document.body).opacity < .99) aus.push('blass oder unsichtbar');
  if (Math.min(Math.abs(r.left - 112), Math.abs(r.left - innerWidth + 112)) > 2 || r.top < 60 || r.top > innerHeight - 60) aus.push(`steht bei ${Math.round(r.left)}, ${Math.round(r.top)}`); return aus; })()"""
# Was sich nie überdecken darf, auch nicht einen Augenblick: die Pille des Zuschauens auf Satz oder Karte
DRUNTER = """(() => { const p = document.querySelector('#schau .pille.da')?.getBoundingClientRect(), aus = []; if (p) for (const s of ['#blase.da', '#karte.da']) { const r = document.querySelector(s)?.getBoundingClientRect();
  if (r && Math.min(p.right, r.right) - Math.max(p.left, r.left) > 8 && Math.min(p.bottom, r.bottom) - Math.max(p.top, r.top) > 8) aus.push(s); } return aus; })()"""


class Gestellt(bb.ImBrowser):
    """Wie ImBrowser, nur vergeht die Zeit nicht von selbst."""

    def __init__(self, browser, monkeypatch, **mehr):
        echt, self.je = bb.buehne.seite, 33
        monkeypatch.setattr(bb.buehne, "seite", lambda *a: echt(*a).replace('<script type="module">', f'<script>{UHR}</script><script type="module">', 1))
        super().__init__(browser, **{"breite": B, "hoehe": H, "ohne_grafik": True} | mehr)
        monkeypatch.setattr(bb.buehne, "seite", echt)
        self.warte(4000)

    def warte(self, ms): self.pg.evaluate(f"window.weiter ? weiter({ms}, {self.je}) : 0")
    def zustand(self, z): self.sende(art="zustand", zustand=z)
    def hat(self, wahl): return self.js("q => !!document.querySelector(q)", wahl)
    def klasse(self, k): return self.hat(f"#figur.{k}")

    def schaut(self, kasten=FENSTER, **mehr):
        self.sende(**{"art": "zuschauen", "an": True, "neu": True, "satz": "Schaut zu", "was": "bis der Download fertig ist", "knopf": "Beenden", "kasten": kasten, **mehr})

    def zieh(self, x, y):
        fx, fy = self.figur()
        for ort in ((fx - 150, fy + 90), (fx, fy + 6)):
            self.stell(*ort)
            self.warte(200)
        self.warte(500)
        assert self.druecke()
        for i in range(1, 9):
            self.stell(fx + (x - fx) * i / 8, fy + (y - fy) * i / 8)
            self.warte(33)
        self.lass()
        self.stell(550, 20)
        self.warte(900)


@pytest.fixture
def s(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    s = Gestellt(browser, monkeypatch)
    yield s
    fehler = [f for f in s.fehler if "Zeichnung" not in f]
    s.zu()
    assert not fehler


def kreis(nr="f1", x=300, y=300, x2=520, y2=420): return {"form": "kreis", "nr": nr, "x": x, "y": y, "x2": x2, "y2": y2}


def test_vom_fenster_aus_redet_zeichnet_und_fragt_er_wie_sonst(s):
    """Vorher flog die Pille mit und lag auf Satz und Zeichnung, und an einem grossen Fenster blieb er klein, auch vor der Karte."""
    s.schaut(GROSS)
    s.sende(art="sage", text="Ich sage Bescheid, sobald er fertig ist.")
    for _ in range(6):
        s.warte(200)
        assert s.js(DRUNTER) == []
    assert s.klasse("klein") and s.hat("#schau .pille.da")  # am oberen Rand ist kaum Platz
    s.zustand("thinking")
    s.sende(art="zeichne", formen=[kreis()], dauer_ms=60000)
    s.warte(250)
    assert not s.hat("#schau .pille.da")
    s.warte(1500)
    assert not s.klasse("klein")
    s.karte()
    s.warte(700)
    assert not s.klasse("klein") and s.js(DRUNTER) == []
    s.sende(art="karte_weg")
    s.zustand("idle")
    s.warte(2500)
    assert s.figur() == pytest.approx([B - 196, 25], abs=2) and s.klasse("klein")  # und danach sitzt er wieder dort


def test_steht_eine_tafel_auf_seinem_platz_bleibt_er_daneben(s):
    s.schaut()
    s.warte(1500)
    s.zustand("thinking")
    s.sende(art="zeichne", formen=[{"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 500, "y": 120, "x2": 960, "y2": 460}, kreis("k1", 560, 220, 700, 320)], dauer_ms=60000, bleibt=True)
    s.warte(3000)
    s.zustand("idle")
    s.warte(6000)
    x, y = s.figur()
    l, o, r, u = s.kasten(".brett")
    assert not (l < x < r and o < y < u)
    s.sende(art="wischen")
    s.zustand("idle")
    s.warte(3000)
    assert s.figur() == pytest.approx([980 - 104, 190 - 27], abs=2)


def test_weggezogen_bleibt_er_wo_man_ihn_hinstellt(s):
    """Vorher sprang er bei jeder Bewegung des Fensters und nach jedem Satz zurück auf dessen Kante (16:04:33 auf dem PC des Nutzers)."""
    s.schaut()
    s.warte(1500)
    s.zieh(300, 560)
    wo = s.figur()
    assert abs(wo[0] - 300) < 8
    s.sende(art="zuschauen", an=True, kasten=[220, 230, 1020, 680])
    s.warte(1500)
    s.zustand("thinking")
    s.warte(500)
    s.zustand("idle")
    s.warte(5000)
    assert s.figur() == pytest.approx(wo, abs=3)
    s.schaut()  # etwas Neues anzuschauen: Dann setzt er sich wieder hin
    s.warte(1500)
    assert s.figur() == pytest.approx([980 - 104, 190 - 27], abs=2)


def test_bricht_das_zeichnen_ab_haengt_er_nicht_an_der_stelle(s):
    s.zustand("thinking")
    s.sende(art="zeichne", formen=[{"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 250, "y": 120, "x2": 850, "y2": 520}, {"form": "liste", "eintraege": ["ohne Masse"], "nr": "t2", "x": 290, "y": 210, "x2": 750, "y2": 460}], dauer_ms=60000)
    s.warte(3000)
    assert not s.hat("#spitze.an")
    s.zustand("idle")
    s.warte(6000)
    assert s.js(HAENGT) == []


def test_er_verschwindet_in_der_kante_und_schaut_nur_mit_der_maus_heraus(s):
    """Der gezeichnete Tropfen (hier ohne Grafikkarte) blendet schlicht aus und ein. Der flüssige: test_kuppe_seite.py."""
    s.sende(art="platz", wo=[.8, .5])
    s.warte(1500)
    s.zustand("listening")  # er hört den Satz noch, mit dem man ihn wegschickt
    s.sende(art="abseits", an=True, wie="weg", kanten=["rechts"])
    s.zustand("idle")
    s.warte(1200)
    y = s.figur()[1]
    assert s.klasse("versteckt") and s.figur()[0] > B and not s.hat("#kuppe.da") and s.knoepfe() == []  # nichts mehr zu sehen und nichts, was einen Klick finge
    s.stell(B - 1, y + 20)
    s.warte(300)
    assert s.hat("#kuppe.da") and s.klasse("kuppe") and s.figur()[0] > B
    s.warte(3000)
    assert s.klasse("versteckt")  # er bleibt dort, bis man ihn ruft, anklickt oder herauszieht
    s.stell(700, y + 60)
    s.warte(300)
    assert not s.hat("#kuppe.da") and not s.klasse("kuppe") and s.klasse("versteckt")
    s.stell(B - 12, y)  # eine Bildlaufleiste liegt weiter innen: Dort geschieht nichts
    s.warte(2000)
    assert not s.hat("#kuppe.da") and s.knoepfe() == []
    s.stell(B - 1, y)  # ein Klick auf die Kuppe ruft ihn
    s.warte(450)
    s.klick()
    assert s.tat[-1] == {"was": "hervor"}
    s.sende(art="abseits", an=False)
    s.warte(900)
    assert not s.klasse("versteckt") and not s.klasse("kuppe") and s.figur()[0] < B - 100


def test_hat_er_etwas_zu_sagen_kommt_er_hervor_und_geht_wieder(s):
    s.sende(art="abseits", an=True, wie="weg", kanten=["links"])
    s.warte(1500)
    assert s.klasse("versteckt") and s.figur()[0] < 0  # dort hält die Maus an, auch wenn die andere Kante näher war
    s.sende(art="sage", text="Der Download ist fertig.")
    s.warte(800)
    assert not s.klasse("klein") and s.figur()[0] == pytest.approx(112, abs=2) and s.hat("#blase.da")
    s.warte(6000)
    assert s.klasse("versteckt")
    s.karte()
    s.warte(800)
    assert s.figur()[0] == pytest.approx(112, abs=2) and s.stoert() == []
    s.sende(art="karte_weg")
    s.zustand("thinking")  # er arbeitet weiter, aber dort, wo man ihn nicht sieht
    s.warte(2500)
    assert s.klasse("versteckt")
    s.zustand("listening")  # sein Name: gleich ganz heraus
    s.warte(100)
    assert not s.klasse("versteckt") and not s.hat("#kuppe.da")
    s.warte(700)
    assert s.figur()[0] == pytest.approx(112, abs=2)
    s.sende(art="abseits", an=False)
    s.zustand("idle")
    s.warte(5000)
    assert s.js(HAENGT) == []


def test_von_selbst_klein_wenn_er_nichts_tut_und_beim_fokus(s):
    s.sende(art="bedienung", figur=1, schrift=1, klein=True)
    s.zustand("idle")
    s.warte(5000)
    assert s.klasse("klein") and s.klasse("abseits") and s.figur()[0] == pytest.approx(B - 34, abs=2)
    s.zustand("thinking")
    s.warte(800)
    assert not s.klasse("klein")
    s.schaut()
    s.zustand("idle")
    s.warte(6000)
    assert not s.klasse("klein") and s.figur() == pytest.approx([980 - 104, 190 - 27], abs=2)  # beim Zuschauen sitzt er auf dem Fenster
    s.sende(art="zuschauen", an=False)
    s.sende(art="bedienung", figur=1, schrift=1)
    s.warte(6000)
    assert s.js(HAENGT) == []
    s.sende(art="wo", an=True, platz=False, klein=True)  # Fokus: Zuerst liest man, wie lange es geht
    s.warte(5000)
    assert not s.klasse("klein")
    s.warte(4000)
    assert s.klasse("klein")
    s.sende(art="wo", an=False, platz=False)
    s.warte(5000)
    assert s.js(HAENGT) == []


# -- Das Kreuz an ihm ("Man muss auch drücken können, dass er weggeht", 24.12.2026) ------------------------------------------------------------
KREUZ = """(() => { const k = [...document.querySelectorAll('.kreuz.da')], r = k[0]?.getBoundingClientRect(); if (!r) return null; const x = (r.left + r.right) / 2, y = (r.top + r.bottom) / 2, R = r.width / 2, aus = [];
  const da = e => { const s = getComputedStyle(e); return s.visibility === 'visible' && +s.opacity > .3; };
  for (const e of document.querySelectorAll('#karte.da, #blase.da, #platte.da, #schau .pille.da')) { const q = e.getBoundingClientRect(); if (da(e) && Math.hypot(Math.max(q.left - x, 0, x - q.right), Math.max(q.top - y, 0, y - q.bottom)) < R - 1) aus.push(e.id || e.className); }
  if (document.querySelector('#figur.bedient')) for (const e of document.querySelectorAll('.tropfen')) { const q = e.getBoundingClientRect(); if (da(e) && Math.hypot((q.left + q.right) / 2 - x, (q.top + q.bottom) / 2 - y) < R + q.width / 2 - 1) aus.push('Tropfen'); }
  return { was: JSON.parse(k[0].dataset.tue).was, x, y, breit: r.width, zahl: k.length, auf: aus, drin: r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight }; })()"""


def zur_figur(s, schritte=8):  # dorthin, wo seine Knöpfe aufgehen
    x, y = s.knopfplatz()
    s.stell(x - 160 if x > 300 else x + 160, y + 60)
    s.warte(100)
    s.geh(x, y + 5, schritte)
    s.warte(900)
    return x, y


def tafel_steht(s):
    s.sende(art="zeichne", formen=[{"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 250, "y": 120, "x2": 850, "y2": 520}, kreis("k1", 330, 240, 560, 380)], dauer_ms=60000, bleibt=True, lektion=True)
    s.warte(3000)


LAGEN = {
    "ruht": lambda s: None,
    "klein": lambda s: s.sende(art="abseits", an=True, wie="klein"),
    "schaut zu": lambda s: s.schaut(),
    "schaut am grossen Fenster zu": lambda s: s.schaut(GROSS),
    "redet": lambda s: (s.sende(art="sage", text="Das war eben die neue Spalte mit den Preisen, und darunter steht jetzt die Summe.", haelt=True), s.zustand("speaking")),
    "arbeitet": lambda s: s.zustand("thinking"),
    "an der Tafel": lambda s: (s.sende(art="unterricht", an=True), tafel_steht(s)),
    "Karte": lambda s: s.karte(),
}


@pytest.mark.parametrize("dpr", [1.0, 1.25, 1.5])
def test_in_jeder_lage_laesst_er_sich_mit_dem_kreuz_wegschicken(browser, monkeypatch, tmp_path, dpr):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    s = Gestellt(browser, monkeypatch, dpr=dpr)
    for name, mach in LAGEN.items():
        s.stell(550, 690)
        mach(s)
        s.warte(1500)
        assert not s.hat("#kreuz.da"), name  # ohne Maus ist es nie da
        x, y = zur_figur(s)
        k = s.js(KREUZ)
        assert k and k["was"] == "figur_weg" and k["zahl"] == 1 and k["breit"] >= 28 and k["drin"] and k["auf"] == [], (name, k)
        karte = s.kasten("#karte") if name == "Karte" else None
        s.geh(k["x"], k["y"], 25, 40)  # langsam hinüber: Es bleibt, und zwar dort, wo es ist
        neu = s.js(KREUZ)
        assert neu and [neu["x"], neu["y"]] == pytest.approx([k["x"], k["y"]], abs=1.5) and s.hat("#kreuz.drauf"), (name, k, neu)
        assert s.js("[...document.querySelectorAll('.wort.da:not(.satz)')].map(e => e.textContent)") == ["Geh weg"]
        s.klick()
        assert s.tat[-1] == {"was": "figur_weg"}, name
        s.sende(art="abseits", an=True, wie="weg", kanten=["rechts"])  # schickt das Hauptprogramm darauf (schirme.geh)
        s.warte(1500)
        assert s.klasse("versteckt") and not s.hat("#kreuz.da") and not s.klasse("bedient"), name
        if karte:
            assert s.hat("#karte.da") and s.kasten("#karte") == pytest.approx(karte, abs=1.5) and {"ja", "nein"} <= set(s.knoepfe())  # sie wartet weiter auf ihn, an derselben Stelle
        if name == "an der Tafel":
            assert s.hat(".brett:not(.weg)")
            s.zustand("thinking")
            s.sende(art="sage", text="Der Bremsweg wächst mit dem Quadrat.")
            s.zustand("speaking")
            s.warte(1500)
            assert s.klasse("versteckt") and s.hat("#blase.da.unterschrift")  # er erklärt weiter, und sein Satz steht unter der Tafel
        for d in (dict(art="karte_weg"), dict(art="zuschauen", an=False), dict(art="unterricht", an=False), dict(art="wischen"), dict(art="sage", text=""), dict(art="abseits", an=False), dict(art="zustand", zustand="idle")):
            s.sende(**d)
        s.warte(5000)
        assert s.js(HAENGT) == [], name
    assert not s.fehler
    s.zu()


def test_vorbeigefahren_kommt_kein_kreuz_und_es_geht_mit_der_maus(s):
    x, y = s.figur()
    s.stell(x - 200, y)
    for dx in (-90, -30, 30, 90):  # schnell über ihn hinweg
        s.stell(x + dx, y)
        s.warte(30)
    s.stell(x - 300, y - 200)
    s.warte(1000)
    assert not s.hat("#kreuz.da")
    s.stell(x - 100, y - 90)  # knapp daneben
    s.geh(x + 80, y - 90, 20, 40)
    s.warte(500)
    assert not s.hat("#kreuz.da") and "figur_weg" not in s.knoepfe()
    davor = s.durch
    s.klick()  # dort, wo gleich keines ist, gehört jeder Klick dem Fenster darunter
    assert s.durch > davor and not s.tat
    zur_figur(s)
    assert s.hat("#kreuz.da")
    s.stell(x - 400, y - 200)
    s.warte(900)
    assert not s.hat("#kreuz.da") and "figur_weg" not in s.knoepfe()


def test_es_gibt_immer_nur_ein_kreuz_und_jedes_schliesst_nur_das_seine(s):
    s.sende(art="unterricht", an=True)
    tafel_steht(s)
    s.zustand("idle")
    s.stell(400, 480)
    s.warte(600)
    assert s.js(KREUZ)["was"] == "tafel"
    zur_figur(s)
    assert s.js(KREUZ)["was"] == "figur_weg" and s.js(KREUZ)["zahl"] == 1
    s.sende(art="wischen")
    s.sende(art="unterricht", an=False)
    s.stell(550, 690)
    s.schaut()
    s.warte(1500)
    l, o, r, u = s.kasten("#schau .pille")
    s.geh(l + 60, (o + u) / 2, 4)
    s.warte(500)
    k = s.js(KREUZ)
    assert k["was"] == "pille" and s.stoert() == []
    s.geh(k["x"], k["y"], 4)
    s.warte(300)
    s.klick()
    s.warte(400)
    assert not s.hat("#schau .pille.da") and s.hat("#schau .kante.da")  # nur sie ist weg, er schaut weiter zu
    s.sende(art="zuschauen", an=False)
    s.warte(3000)


@pytest.mark.parametrize("saat", range(4))
def test_von_ueberall_findet_er_nach_hause(s, saat):
    """Beliebige Befehle durcheinander und mitten hinein. Danach ist alles vorbei, und es hängt nichts."""
    z = random.Random(saat)
    an = lambda art, **m: lambda: s.sende(art=art, **m)  # noqa: E731
    tat = [lambda: s.schaut(), lambda: s.schaut(GROSS), lambda: s.schaut([0, 0, B, H], voll=True), lambda: s.sende(art="zuschauen", an=True, kasten=[z.randint(0, 300), z.randint(0, 300), 900, 680]), an("zuschauen", an=True), an("zuschauen", an=False, satz="Schaut nicht mehr zu"),
           an("entdeckt", satz="Der Download ist fertig", kasten=[400, 300, 600, 340]), *(lambda x=x: s.zustand(x) for x in ("listening", "thinking", "speaking", "error", "stopped", "idle")), an("sage", text="Das war eben die neue Spalte mit den Preisen."),
           lambda: s.sende(art="zeichne", formen=[kreis(f"f{z.randint(1, 999)}", z.randint(50, 400), z.randint(50, 300))], dauer_ms=60000), an("unterricht", an=True), an("unterricht", an=False), an("wischen"), an("anhalten"), lambda: s.karte(), an("karte_weg"),
           an("wo", an=True, platz=False, klein=True), an("wo", an=False, platz=False), lambda: (s.sende(art="umzug", nr=1), s.warte(200), s.sende(art="schirm", links=z.choice((0, B)), oben=0, breite=B, hoehe=H)), an("abseits", an=True, wie="weg", kanten=["links"]),
           an("abseits", an=True, wie="klein"), an("abseits", an=False), lambda: s.sende(art="bedienung", figur=1, schrift=1, klein=z.random() < .5), lambda: s.stell(*s.figur()), lambda: (s.stell(*s.figur()), s.warte(500), s.klick()), lambda: s.stell(z.choice((0, 550, B - 1)), z.randint(0, H)), an("flieg", x=500, y=300)]
    spur = []
    for _ in range(16):
        spur.append(i := z.randrange(len(tat)))
        tat[i]()
        s.gemeldet = []
        s.warte(z.choice((30, 150, 400, 900, 2000)))
        assert s.js(DRUNTER) == [], spur
    s.stell(550, 20)
    for d in (dict(art="karte_weg"), dict(art="zuschauen", an=False), dict(art="unterricht", an=False), dict(art="wo", an=False, platz=False), dict(art="abseits", an=False), dict(art="bedienung", figur=1, schrift=1), dict(art="sage", text=""),
              dict(art="schirm", links=0, oben=0, breite=B, hoehe=H), dict(art="zustand", zustand="idle")):
        s.sende(**d)
    s.warte(9000)
    assert s.js(HAENGT) == [], spur
