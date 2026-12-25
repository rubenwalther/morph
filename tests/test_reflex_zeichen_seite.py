"""Stern, Striche, Schild und Lernkarte auf der echten Seite in Chromium, mit gestellter Uhr: in jeder Lage, in der die Figur stehen kann, auch wenn sie weg ist. Auf welchem
Bildschirm die Bühne dabei liegt, prüft test_reflex_zeichen.py. Braucht einen Browser, sonst überspringen sich die Tests."""
import json

import pytest

from dirigent import reflexzeichen
from dirigent.reflexe import Reflexe
from dirigent.texte import T
from test_bedienung_seite import browser  # noqa: F401
from test_uebergaenge_seite import B, DRUNTER, Gestellt, tafel_steht  # noqa: F401

FELD = [250, 150, 750, 550]
WORTE = Reflexe.worte({"einheit": "", "titel": "WebGrid"}, "laeuft", "stopp", "punkte", "zaehlt", "angehalten", "angehalten_s", "kann", "kann_s", "uebt", "versuch", "einheit", "alle", "sitzen", "durch", "schluss", "seit")
UEBEN = WORTE | {"je_sekunde": T("reflex.je_sekunde"), "haende": T("reflex.haende_in"), "treffer": T("reflex.treffer_in")}  # legt reflexzeichen.py dazu
SIEHT = """p => { const c = document.getElementById('rx-faden'), g = c.getContext('2d'), q = c.width / innerWidth, zahl = (l, o, r, u) => { const b = Math.round((r - l) * q), h = Math.round((u - o) * q), d = g.getImageData(Math.round(l * q), Math.round(o * q), b, h).data; let n = 0; for (let i = 3; i < d.length; i += 4) if (d[i] > 60) n++; return n; };
  const da = s => { const e = document.querySelector(s), r = e.getBoundingClientRect(), st = getComputedStyle(e); return st.visibility === 'visible' && +st.opacity > .5 && r.left >= 0 && r.top >= 0 && r.right <= innerWidth && r.bottom <= innerHeight ? [r.left, r.top, r.right, r.bottom] : null; };
  return { stern: zahl(p[0] - 26, p[1] - 26, p[0] + 26, p[1] + 26), alles: zahl(0, 0, innerWidth, innerHeight), pille: da('#rx-pille'), karte: da('#rx-uebt'), zahl: document.getElementById('rx-mass').textContent, satz: document.querySelector('#rx-uebt p').textContent,
    zahlen: [...document.querySelectorAll('#rx-zeiten span')].map(e => e.lastChild.textContent.trim()).filter(Boolean), balken: [...document.querySelectorAll('#rx-zeiten span')].map(e => +e.firstChild.style.getPropertyValue('--h')).filter(Boolean), linie: [...document.querySelectorAll('#rx-bahnen .v')].map(e => e.getTotalLength()), figur: getComputedStyle(document.getElementById('figur')).visibility === 'visible' }; }"""


@pytest.fixture
def s(browser, monkeypatch, tmp_path, request):  # noqa: F811
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    s = Gestellt(browser, monkeypatch, ruhig=getattr(request, "param", False))
    yield s
    fehler = s.fehler
    s.zu()
    assert not fehler


def reflex(s, was, **mehr): s.sende(art="reflex", was=was, **mehr)
def laeuft(s, spaet=0): reflex(s, "laeuft", titel="WebGrid", meidet=FELD, worte=WORTE, spaet=spaet)
def ende(s, wie="zeit"): reflex(s, "ende", wie=wie, gut=True, worte=WORTE)
def gemeldet(s): return [reflexzeichen.lies(z[len("ZEICHEN:"):]) for z in s.roh if z.startswith("ZEICHEN:")]


def greife(s, n=10, weg=0):
    for i in range(n):
        x, y = 300 + 30 * i + weg, 200 + 20 * (i % 5)
        reflex(s, "hand", x=x, y=y)
        reflex(s, "stand", punkte=None, klicks=i + 1, haende=i + 1, sekunden=round(.1 * (i + 1), 1), griffe=[])
        s.warte(66)
    return x, y


def frei(a, b, um=1): return not a or not b or a[2] <= b[0] + um or b[2] <= a[0] + um or a[3] <= b[1] + um or b[3] <= a[1] + um


LAGEN = {
    "steht da": lambda s: None,
    "in der Kante": lambda s: s.sende(art="abseits", an=True, wie="weg", kanten=["rechts"]),
    "in der linken Kante": lambda s: s.sende(art="abseits", an=True, wie="weg", kanten=["links"]),
    "auf dem andern Bildschirm": lambda s: s.sende(art="leihe", an=True),
    "klein": lambda s: s.sende(art="abseits", an=True, wie="klein"),
    "von selbst klein": lambda s: (s.sende(art="bedienung", figur=1, schrift=1, klein=True), s.warte(6000)),
    "Fokus": lambda s: (s.sende(art="wo", an=True, platz=False, klein=True), s.warte(9000)),
    "an der Tafel": lambda s: (s.sende(art="unterricht", an=True), tafel_steht(s)),
    "schaut zu": lambda s: s.schaut(),
    "Karte offen": lambda s: s.karte(),
}
WEG = ("in der Kante", "in der linken Kante", "auf dem andern Bildschirm")


@pytest.mark.parametrize("lage", LAGEN)
def test_in_jeder_lage_sieht_man_wo_er_hingreift_und_was_er_lernt(s, lage):
    LAGEN[lage](s)
    if lage != "Karte offen":
        s.zustand("thinking")
    s.warte(1500)
    karte = lambda: s.kasten("#karte") if lage == "Karte offen" else None  # noqa: E731
    laeuft(s)
    x, y = greife(s)
    m = s.js(SIEHT, [x, y])
    assert m["stern"] > 150 and m["alles"] > m["stern"] + 150 and m["pille"] and frei(m["pille"], karte()) and frei(m["pille"], FELD if lage != "an der Tafel" else None), (lage, m)
    assert m["figur"] == (lage not in WEG)  # wer weg ist, bleibt weg
    ende(s)
    s.warte(3000)
    assert s.js(SIEHT, [x, y])["alles"] == 0 and not s.js(SIEHT, [x, y])["pille"]
    laeuft(s, 1200)  # ein kurzer: Das Schild kommt erst später, Stern und Striche gleich
    x, y = greife(s, 4)
    m = s.js(SIEHT, [x, y])
    assert m["stern"] > 150 and not m["pille"], (lage, m)
    ende(s)
    s.warte(1500)
    reflex(s, "uebt", titel="WebGrid", nr=1, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=FELD, worte=UEBEN, davor=[])
    x, y = greife(s)
    m = s.js(SIEHT, [x, y])
    assert m["stern"] > 150 and (frei(m["karte"], karte()) if m["karte"] else lage == "Karte offen"), (lage, m)  # mit Karte, Feld und Figur ist auf 1100 mal 700 nicht für alles Platz: Dann fehlt die Übungskarte (test_karte_zuoberst.py)
    reflex(s, "weg")
    s.warte(300)
    assert s.js(SIEHT, [x, y])["alles"] == 0
    reflex(s, "kann", titel="WebGrid", worte=WORTE)
    s.warte(450)
    m = s.js(SIEHT, [x, y])
    assert m["pille"] and m["alles"] > 150 and frei(m["pille"], karte()), (lage, m)
    s.warte(4500)
    assert not s.js(SIEHT, [x, y])["pille"] and m["figur"] == (lage not in WEG) and gemeldet(s) == []


def test_zaehlt_er_keine_punkte_zeigt_die_karte_was_er_wirklich_tat(s):
    def runde(nr, haende, treffer, davor):
        reflex(s, "uebt", titel="WebGrid", nr=nr, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=FELD, worte=UEBEN, davor=davor)
        for i in range(1, 6):
            reflex(s, "stand", punkte=None, haende=haende * i // 5, sekunden=float(i), griffe=[])
            s.warte(100)
        m = s.js(SIEHT, [500, 300])
        reflex(s, "versuch", nr=nr, sekunden=5.0, punkte=None, griffe=[], kurve=[], haende=haende, treffer=treffer, schluss="zeit")
        s.warte(200)
        return m, s.js(SIEHT, [500, 300])
    m, n = runde(1, 20, 10, [])
    assert (m["zahl"], m["satz"]) == ("4 je Sekunde", "20 Handgriffe in 5 s") and (n["zahl"], n["satz"]) == ("2 je Sekunde", "10 Treffer in 5 s") and n["balken"] == [1] and n["linie"][0] > 60
    m, n = runde(2, 50, 40, [{"sekunden": 5.0, "punkte": None, "griffe": [], "kurve": [], "haende": 20, "treffer": 10}])
    assert n["zahl"] == "8 je Sekunde" and n["balken"] == [.25, 1] and n["zahlen"] == ["2", "8"] and len(n["linie"]) == 2  # man sieht, wie er besser wird
    reflex(s, "uebt", titel="Klicks", nr=1, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=FELD, worte=UEBEN, davor=[])  # rechnete das Üben die Zahl selbst aus, gilt sie
    reflex(s, "stand", punkte=None, haende=50, sekunden=5.0, griffe=[])
    reflex(s, "versuch", nr=1, sekunden=5.0, punkte=None, griffe=[], kurve=[], haende=50, treffer=40, je_s=7.5, schluss="zeit")
    s.warte(200)
    assert s.js(SIEHT, [500, 300])["zahl"] == "7.5 je Sekunde"
    reflex(s, "uebt", titel="Tetris", nr=1, form="punkte", griffe=[], ziel=20, hoechstens=20, meidet=FELD, worte=UEBEN, davor=[])  # zählt sein Programm selbst, gilt das
    reflex(s, "stand", punkte=7, haende=90, sekunden=3.0, griffe=[])
    s.warte(200)
    assert s.js(SIEHT, [500, 300])["zahl"] == "7 Punkte"


def test_zwei_kurz_nacheinander_und_ein_funkeln_dazwischen(s):
    """Früher beendete jedes neue Bild das laufende: Funkelte er unterwegs, war der Stern für den Rest des Laufs weg."""
    laeuft(s)
    greife(s, 4)
    ende(s)
    s.warte(100)
    laeuft(s)
    greife(s, 3)
    s.sende(art="sternchen")
    x, y = greife(s, 6)
    m = s.js(SIEHT, [x, y])
    assert m["stern"] > 150 and m["pille"]
    s.warte(2000)  # die Uhr des ersten räumt das Schild des zweiten nicht weg
    assert s.js(SIEHT, [x, y])["pille"]


@pytest.mark.parametrize("s", [True], indirect=True)
def test_ohne_bewegung_in_windows_steht_der_stern_still_dort(s):
    s.zustand("thinking")
    laeuft(s)
    x, y = greife(s)
    assert s.js(SIEHT, [x, y])["stern"] > 150
    ende(s)
    s.warte(3000)
    assert s.js(SIEHT, [x, y])["alles"] == 0


def test_ist_etwas_nicht_zu_sehen_sagt_die_seite_was_und_warum(s):
    laeuft(s)
    greife(s, 4, weg=5000)  # er greift auf dem andern Bildschirm hin
    ende(s)
    s.warte(3000)
    assert gemeldet(s) == [{"was": "laeuft", "fehlt": ["Stern", "Striche"], "grund": "anderer Bildschirm"}]
    s.sende(art="schlaf", an=True)
    laeuft(s)
    greife(s, 2)
    ende(s)
    s.sende(art="schlaf", an=False)
    s.warte(2500)
    assert gemeldet(s)[1] == {"was": "laeuft", "fehlt": ["Pille", "Stern", "Striche"], "grund": "Bühne ausgeblendet"}
    laeuft(s)  # im Videomodus kommt keine Hand: Das steht schon im Protokoll (reflexzeichen.py)
    s.warte(500)
    ende(s)
    assert len(gemeldet(s)) == 2 and json.dumps(gemeldet(s))


@pytest.mark.parametrize("wer", ["morph", "aurora"])
def test_steht_die_figur_drueben_kommt_sie_hier_nicht_hervor(s, wer):
    """Beim Nutzer gab es zwei Auroras: Die eine stand bei der Übungskarte, die andere kam, sobald man mit ihr sprach."""
    da = "getComputedStyle(document.getElementById('figur')).visibility === 'visible' && !document.getElementById('figur').classList.contains('versteckt')"
    s.sende(art="skin", wer=wer)
    s.warte(1500)
    s.sende(art="zustand", zustand="acting")
    reflex(s, "uebt", titel="WebGrid", nr=1, form="punkte", griffe=[], ziel=None, hoechstens=20, meidet=FELD, worte=UEBEN, davor=[])
    s.warte(300)
    reflex(s, "drueben", an=True)
    s.warte(1200)
    for z in ("listening", "thinking", "speaking", "acting", "idle"):
        s.sende(art="zustand", zustand=z)
        s.sende(art="sage", text="Ich schaue.")
        s.warte(1200)
        assert not s.js(da) and not s.js("document.getElementById('blase').classList.contains('da')"), z
    reflex(s, "drueben", an=False)
    reflex(s, "weg")
    s.warte(1500)
    assert s.js(da)
