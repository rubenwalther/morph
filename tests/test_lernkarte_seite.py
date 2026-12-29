"""Lernkarte, Schild und Figur stehen nie über dem Feld, in dem ein Reflex spielt, solange es anderswo Platz gibt. Auf der echten Seite in
Chromium, mit gestellter Uhr. Welcher Bildschirm und welche Ecke: test_lernkarte.py. Braucht einen Browser, sonst überspringen sich die Tests."""
import json

import pytest

from test_bedienung_seite import browser  # noqa: F401
from test_reflex_zeichen_seite import UEBEN, WORTE
from test_uebergaenge_seite import Gestellt

W = UEBEN | {"bisher": "bisher {wert}", "stopp": "Stopp"}
B, H = 1920, 1080
FELDER = {"volles Fenster": [0, 0, 1920, 1040], "unter der Adresszeile": [0, 90, 1920, 1040], "halbes Fenster": [0, 90, 960, 1040], "kleines Feld": [660, 300, 1260, 780]}
SIEHT = """() => { const da = s => { const e = document.querySelector(s), r = e.getBoundingClientRect(), st = getComputedStyle(e); return st.visibility === 'visible' && +st.opacity > .5 ? [r.left, r.top, r.right, r.bottom] : null; }, f = document.getElementById('figur'), q = f.getBoundingClientRect(), v = f.classList.contains('klein') ? .62 : 1, x = q.left + q.width / 2, y = q.top + q.height / 2;
  return { karte: da('#rx-uebt'), pille: da('#rx-pille'), schmal: document.getElementById('rx-pille').classList.contains('schmal'), text: document.querySelector('#rx-pille>span').textContent, unter: [...document.querySelectorAll('#rx-uebt small')].map(e => e.textContent).filter(Boolean).join(' '), stopp: !!da('#rx-pille .stopp'),
    figur: getComputedStyle(f).visibility === 'visible' && +getComputedStyle(f).opacity > .3 ? [x - 44 * v, y - 38 * v, x + 44 * v, y + 38 * v] : null, balken: [...document.querySelectorAll('#rx-zeiten span')].map(e => [+e.firstChild.style.getPropertyValue('--h'), e.lastChild.textContent.trim()]) }; }"""


def trifft(a, b): return a is not None and b is not None and min(a[2], b[2]) - max(a[0], b[0]) > 1 and min(a[3], b[3]) - max(a[1], b[1]) > 1
def flaeche(a): return (a[2] - a[0]) * (a[3] - a[1]) if a else 0


@pytest.fixture
def auf(browser, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    da = []

    def bau(**mehr):
        s = Gestellt(browser, monkeypatch, **{"breite": B, "hoehe": H, **mehr})
        s.zustand("acting")
        s.warte(800)
        da.append(s)
        return s
    yield bau
    for s in da:
        fehler = s.fehler
        s.zu()
        assert not fehler


def reflex(s, was, **mehr): s.send(art="reflex", was=was, **mehr)
def sieh(s): return s.js(SIEHT)
def gemeldet(s): return [json.loads(z[len("REFLEX:"):]) for z in s.roh if z.startswith("REFLEX:")]


def runde(s, feld, nr=1, davor=(), punkte=None, **mehr):
    reflex(s, "uebt", titel="Agar", nr=nr, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=feld, worte=W, davor=list(davor), **mehr)
    for i in range(1, 5):
        reflex(s, "hand", x=(feld[0] + feld[2]) // 2 + 30 * i, y=(feld[1] + feld[3]) // 2)
        reflex(s, "stand", punkte=None, haende=nr * 5 * i, sekunden=float(i), griffe=[])
        s.warte(100)


def fertig(s, nr=1, n=20): reflex(s, "versuch", nr=nr, sekunden=5.0, punkte=None, griffe=[], kurve=[], haende=n, treffer=n, schluss="zeit")


@pytest.mark.parametrize("name", ["halbes Fenster", "kleines Feld"])
def test_ist_daneben_platz_steht_alles_daneben(auf, name):
    s, feld = auf(), FELDER[name]
    runde(s, feld)
    s.warte(1200)
    m = sieh(s)
    assert m["karte"] and not m["pille"] and not trifft(m["karte"], feld) and m["figur"] and not trifft(m["figur"], feld), m
    assert not trifft(m["karte"], m["figur"]) and m["karte"][3] <= H - 40 and gemeldet(s) == []
    fertig(s)
    reflex(s, "weg")
    s.warte(300)
    reflex(s, "laeuft", titel="Agar", meidet=feld, worte=WORTE, spaet=0)
    s.warte(1000)
    m = sieh(s)
    assert m["pille"] and not m["schmal"] and not trifft(m["pille"], feld) and not trifft(m["figur"], feld)


@pytest.mark.parametrize("ohne_grafik", [True, False])
@pytest.mark.parametrize("feld, wo", [([1000, 90, 1920, 1040], None), (FELDER["kleines Feld"], [.5, .5])])
def test_spielt_es_auf_seinem_platz_geht_er_daneben_und_ist_die_ganze_zeit_da(auf, feld, wo, ohne_grafik):
    """Der gezeichnete und der flüssige Körper. Ganz weg ist er nur, wenn nirgends Platz ist."""
    s = auf(ohne_grafik=ohne_grafik)
    if wo:
        s.zustand("idle")
        s.send(art="platz", wo=wo)
        s.warte(1500)
        s.zustand("acting")
    vorher = s.figure()
    assert trifft(sieh(s)["figur"], feld)
    reflex(s, "laeuft", titel="Agar", meidet=feld, worte=W, spaet=0)
    for _ in range(3):
        s.warte(700)
        m = sieh(s)
        assert m["figur"] and not s.klasse("versteckt")
    assert not trifft(m["figur"], feld) and not trifft(m["pille"], feld) and not trifft(m["pille"], m["figur"]), m
    reflex(s, "weg")
    s.zustand("idle")
    s.warte(5000)
    assert sieh(s)["figur"] and (not wo or s.figure() == pytest.approx(vorher, abs=2))


def test_fuellt_das_spiel_alles_bleibt_eine_schmale_zeile_und_die_karte_kommt_zwischen_den_runden(auf):
    s, feld = auf(), FELDER["volles Fenster"]
    runde(s, feld, darauf="", ziel_zeile="Ziel: grösser werden")
    assert gemeldet(s) == [{"eng": True}]
    m = sieh(s)
    assert not m["karte"] and not m["pille"] and not m["figur"]  # die Ecke steht noch nicht fest
    reflex(s, "ecke", ecke="ro")
    s.warte(400)
    m = sieh(s)
    assert m["schmal"] and m["pille"][0] > B / 2 and m["pille"][1] < 160 and m["pille"][3] - m["pille"][1] <= 38 and m["stopp"], m
    assert flaeche(m["pille"]) < 0.012 * flaeche(feld) and m["text"].startswith("Versuch 1: 5") and "Ziel: grösser werden" in m["text"]
    fertig(s)
    s.warte(300)
    assert not sieh(s)["karte"]  # vielleicht geht es gleich weiter
    s.warte(900)
    m = sieh(s)
    assert m["karte"] and m["pille"] and not trifft(m["karte"], m["pille"]) and m["karte"][0] > B / 2 and "Ziel: grösser werden" in m["unter"]
    s.warte(6500)
    assert not sieh(s)["karte"] and sieh(s)["pille"]
    runde(s, feld, 2, [{"sekunden": 5.0, "punkte": None, "griffe": [], "kurve": [], "haende": 20, "treffer": 20}])
    m = sieh(s)
    assert m["pille"] and not m["karte"] and "bisher 4" in m["text"] and m["text"].startswith("Versuch 2: 10") and "Ziel" not in m["text"]
    fertig(s, 2, 40)
    s.warte(1200)
    assert sieh(s)["karte"]
    runde(s, feld, 3)  # beginnt die nächste, ist sie sofort weg
    s.warte(300)
    assert not sieh(s)["karte"]
    reflex(s, "weg")
    s.warte(1500)
    m = sieh(s)
    assert not m["pille"] and not m["karte"] and m["figur"]  # und er ist wieder da
    assert gemeldet(s) == [{"eng": True}] and not [z for z in s.roh if z.startswith("ZEICHEN:")]


def test_ist_ueber_dem_spiel_noch_ein_streifen_frei_steht_die_zeile_dort(auf):
    s, feld = auf(), FELDER["unter der Adresszeile"]
    runde(s, feld)
    s.warte(300)
    m = sieh(s)
    assert m["schmal"] and m["pille"][3] <= 90 and not m["karte"] and gemeldet(s) == [{"eng": True}]


def test_auch_das_schild_eines_laufs_ist_dann_nur_eine_zeile_mit_stopp(auf):
    s, feld = auf(), FELDER["volles Fenster"]
    reflex(s, "ecke", ecke="ru")
    reflex(s, "laeuft", titel="Agar", meidet=feld, worte=WORTE, spaet=0)
    s.warte(500)
    m = sieh(s)
    assert m["schmal"] and m["stopp"] and m["pille"][3] - m["pille"][1] <= 38 and m["pille"][2] > B - 40 and m["pille"][3] > 950 and not m["figur"]
    reflex(s, "ende", wie="stopp", gut=False, worte=WORTE)
    s.warte(300)
    assert sieh(s)["pille"][0] > B / 2 and WORTE["angehalten"] in sieh(s)["text"]
    s.warte(3500)
    assert not sieh(s)["pille"] and sieh(s)["figur"]


def test_steht_die_karte_drueben_ist_hier_nur_stern_und_strich(auf):
    s, feld = auf(), FELDER["volles Fenster"]
    runde(s, feld)
    reflex(s, "ecke", ecke="lu")
    s.warte(300)
    reflex(s, "weg")
    s.warte(1200)
    runde(s, FELDER["unter der Adresszeile"])
    reflex(s, "drueben", an=True)  # mitten im Flug nach oben
    assert not s.js("() => document.querySelector('#spur path').getAttribute('d')")  # auch sein Schweif ist weg
    runde(s, feld, 2)
    s.warte(300)
    m = sieh(s)
    assert not m["karte"] and not m["pille"] and not m["figur"]
    assert s.js("() => { const c = document.getElementById('rx-faden'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 60) n++; return n; }") > 150
    fertig(s, 2)
    s.warte(1500)
    assert not sieh(s)["karte"]
    reflex(s, "drueben", an=False)
    reflex(s, "weg")
    s.warte(1500)
    assert sieh(s)["figur"]


def test_dieselbe_seite_als_zweite_buehne_zeigt_nur_karte_und_figur(auf):
    s = auf()
    runde(s, [0, 0, 1, 1])
    reflex(s, "weg")
    reflex(s, "uebt", titel="Agar", nr=1, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=None, worte=W, davor=[], ohneFlug=True)
    reflex(s, "stand", punkte=None, haende=9, sekunden=3.0, griffe=[])
    s.warte(800)
    m = sieh(s)
    assert m["karte"] and m["figur"] and not trifft(m["karte"], m["figur"])
    assert s.js("() => { const c = document.getElementById('rx-faden'), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 60) n++; return n; }") == 0


def maus(s, x, y, ms=60):
    s.send(art="maus", x=x, y=y)
    s.warte(ms)


def test_auf_der_zeile_klappt_die_karte_auf_aber_nicht_unter_der_hand_des_reflexes(auf):
    s, feld = auf(), FELDER["volles Fenster"]
    reflex(s, "ecke", ecke="lu")
    runde(s, feld)
    s.warte(300)
    p = sieh(s)["pille"]
    x, y = (p[0] + 40, (p[1] + p[3]) / 2)
    reflex(s, "hand", x=x, y=y)  # er führt die Maus selbst dorthin
    maus(s, x, y, 600)
    assert not sieh(s)["karte"]
    maus(s, 900, 400, 1300)
    maus(s, x, y, 500)
    m = sieh(s)
    assert m["karte"] and m["pille"] and not trifft(m["karte"], m["pille"])
    maus(s, m["karte"][0] + 60, m["karte"][1] + 60, 900)  # auf der Karte bleibt sie offen
    assert sieh(s)["karte"]
    maus(s, 1500, 200, 900)
    assert not sieh(s)["karte"]


@pytest.mark.parametrize("was", ["karte", "zeile"])
def test_zieht_er_sie_weg_bleibt_sie_dort_auch_beim_naechsten_mal(auf, was):
    s, feld = auf(), FELDER["volles Fenster" if was == "zeile" else "halbes Fenster"]
    reflex(s, "ecke", ecke="lu")
    runde(s, feld)
    s.warte(900)
    m = sieh(s)
    k = m["pille"] if was == "zeile" else m["karte"]
    x, y = k[0] + 30, k[1] + 14
    maus(s, x, y, 250)
    griff = [json.loads(z[len("FLAECHEN:"):]) for z in s.roh if z.startswith("FLAECHEN:")][-1]["f"]
    assert [f for f in griff if f["tue"]["was"] == "reflexzug" and f["k"][0] <= x <= f["k"][2] and f["k"][2] - f["k"][0] <= 220]
    s.send(art="finger", wie="unten", tue={"was": "reflexzug"})
    for i in range(1, 9):
        maus(s, x + 40 * i if was == "zeile" else x - 40 * i, y - 30 * i if was == "zeile" else y - 6 * i, 20)
    s.send(art="finger", wie="klick", tue={"was": "reflexzug"})
    s.warte(200)
    n = sieh(s)["pille" if was == "zeile" else "karte"]
    assert abs(n[0] - k[0] - (320 if was == "zeile" else -320)) < 6 and abs(n[1] - k[1] + (240 if was == "zeile" else 48)) < 6, (k, n)
    [platz] = [g for g in gemeldet(s) if "wo" in g]
    assert platz["schmal"] == (was == "zeile")
    reflex(s, "weg")
    s.warte(300)
    s.send(art="reflexplatz", **platz)  # so kommt es auch nach einem Neustart
    runde(s, feld)
    s.warte(300)
    q = sieh(s)["pille" if was == "zeile" else "karte"]
    assert abs((q[0] + q[2]) / 2 - (n[0] + n[2]) / 2) < 30 and abs((q[1] + q[3]) / 2 - (n[1] + n[3]) / 2) < 6
    assert len([g for g in gemeldet(s) if g.get("eng")]) == (was == "zeile")  # danach fragt niemand mehr nach Platz


def test_viele_abschnitte_bleiben_ruhig_und_lesbar(auf):
    s, feld = auf(), FELDER["halbes Fenster"]
    runde(s, feld)
    for nr in range(1, 61):  # er dreht an einem Wert: jeder Abschnitt ein Versuch, ohne neues "uebt"
        reflex(s, "stand", punkte=None, haende=nr, sekunden=2.0, griffe=[])
        fertig(s, nr, 10 + nr % 17 + (30 if nr == 31 else 0))
        s.warte(40)
    m = sieh(s)
    zahlen = [z for _, z in m["balken"] if z]
    assert len(m["balken"]) <= 24 and m["unter"] == "Versuch 60" and len(zahlen) == 2, m  # nur der beste und der jetzige sind beschriftet
    assert max(h for h, _ in m["balken"]) == 1 and m["karte"][2] - m["karte"][0] < 340
    s.warte(300)
    reflex(s, "hand", x=300, y=300)  # und danach geht es weiter
    s.warte(100)
    assert sieh(s)["unter"] == "Versuch 61"
