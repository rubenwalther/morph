"""Das Gespräch (kennenlernen.py) und die Seite (web/app/einrichten.js) zusammen, beide echt: Jeder Klick im Browser geht durch aus_app(), jede Änderung kommt mit fuer_app() zurück.
Dazwischen steht nur, was in der App die Leitung tut. Ohne Browser überspringen sich die Tests."""
import json
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import kennenlernen, konfig, namen, texte  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_app_seiten import APP, DATEI, browser, node  # noqa: E402,F401
from test_app_seiten import bis as warte_auf  # noqa: E402
from test_kennenlernen import los, schritt, warte_bis  # noqa: E402,F401

pytestmark = pytest.mark.kennenlernen


class Paar:
    """Ein Hauptprogramm und ein App-Fenster. Was die Seite meldet, kommt hier an, wie es sonst über die Leitung käme."""

    def __init__(self, d, browser, breite=880, hoehe=560, frage=""):
        self.d, self.k, self.raus, self.fremd, self.fehler, self.offen = d, d.kennenlernen, [], [], [], True
        self.k.melde = lambda b: self.schicke()
        self.pg = browser.new_page(viewport={"width": breite, "height": hoehe}, reduced_motion="reduce")  # die Figur steht still: Sie zu zeichnen kostet hier das meiste
        self.pg.on("pageerror", lambda e: self.fehler.append(str(e)))
        self.pg.on("console", lambda m: self.raus.append(json.loads(m.text[4:])) if m.text.startswith("APP:") else self.fehler.append(m.text) if m.type == "error" else None)
        self.hinein = []
        self.pg.goto((APP / "app.html").as_uri() + frage)
        self.pump()

    def schicke(self):
        self.hinein += json.loads(json.dumps(self.k.fuer_app()))

    def pump(self, runden=8):
        """Hin und her, bis beide schweigen."""
        for _ in range(runden):
            hinein, self.hinein = self.hinein, []
            for n in hinein:
                self.pg.evaluate("d=>nachricht(d)", n)
            self.pg.wait_for_timeout(30)
            raus, self.raus = self.raus, []
            for n in raus:
                if not self.k.aus_app(n):
                    self.fremd.append(n)
                if n == {"art": "bereit"}:  # die App schickt dann alles, was sie weiss, und zuletzt den Schritt (appfenster.py)
                    self.hinein += [{"art": "fenster", "leiste": "eigen"}, {"art": "einstellungen", "werte": {"buehne.schrift": 1, "mund.an": True, "ohr.mikrofon": ""}, "wahl": {"ohr.mikrofon": [{"wert": "Rode", "name": "Rode NT-USB"}]}}]
                    self.schicke()
            if not (raus or self.hinein):
                return self
        raise AssertionError(f"sie kommen nicht zur Ruhe: {raus} {self.hinein}")

    def warte(self, s=2.0):
        self.d.warte(s)
        return self.pump()

    def klick(self, q):
        self.pg.click(q)
        return self.pump()

    def weiter(self): return self.klick("footer .k.voll")
    def sagt(self, satz, taste=True):
        self.d.satz(satz, taste)
        fertig(self.d)
        return self.pump()

    def titel(self): return self.pg.inner_text("h1")
    def zeile(self): return self.pg.inner_text(".zeile") if self.pg.is_visible(".zeile") else ""
    def zeigt(self): return self.pg.evaluate("APP.S.einrichten.schritt")


@pytest.fixture
def paar(los, browser):  # noqa: F811
    offen = []

    def neu(sprache="de", vorher=None, starten=True, **kw):
        d = los(sprache, starten=False)
        if vorher:
            vorher(d)
        if starten:
            d.kennenlernen.start()
        p = Paar(d, browser, **kw)
        offen.append(p)
        return p
    yield neu
    for p in offen:
        assert not p.fehler, p.fehler
        p.d.stopp.set()
        p.pg.close()


def test_mit_der_maus_von_vorn_bis_hinten(paar):
    """Alles in der Seite geklickt, und nach jedem Klick stehen Stimme und Seite beim selben Schritt."""
    p = paar()
    d = p.d
    assert p.titel() == "Hallo. Halten Sie diese Taste und sagen Sie etwas." and p.zeigt() == schritt(d) == "hallo" and not p.pg.is_visible("footer .k.voll")
    d.taste[0] = True
    p.warte(0.5)
    assert p.titel() == "Ich höre" and p.pg.evaluate("!!document.querySelector('.tastatur.gedrueckt')")
    d.taste[0] = False
    p.warte(0.5)
    p.sagt("Hallo, hören Sie mich?")
    assert p.titel() == "Klar und deutlich" and "Hallo, hören Sie mich?" in p.pg.inner_text(".gehoert")
    p.warte()
    assert p.titel() == "Wie soll ich heissen?" and p.zeigt() == schritt(d) == "name" and p.pg.input_value("input.gross") == "Morph"
    p.pg.fill("input.gross", "Max")
    p.weiter()
    assert schritt(d) == "name" and "kurz" in p.zeile() and p.zeile() == d.mund.gesagt[-1] and "Trotzdem Max" in p.pg.inner_text(".vorschlaege")
    p.klick(".vorschlaege button:first-child")
    neu = d.weckname()
    assert neu != "Morph" and p.titel() == "Rufen Sie mich einmal, ohne Taste" and f"{neu}, hörst du mich?" in p.pg.inner_text(".gehoert")
    p.sagt(f"{neu}, hörst du mich?", False)
    assert p.titel() == f"{neu}, das bin ich"
    p.warte()
    assert p.titel() == "Sagen wir du oder Sie?" and p.zeigt() == schritt(d) == "anrede"
    p.pg.fill("input.feld", "Alex")
    p.klick("input[value=du]")
    assert namen.duzt(d.k.werte) and namen.nutzer(d.k.werte) == "Alex" and p.titel() == "Freut mich, Alex"
    p.warte()
    assert p.titel() == "So klinge ich. Oder lieber anders?" and p.pg.locator(".s-stimme .reihe").count() == 2
    p.klick(".s-stimme .reihe:nth-child(2) button")
    assert d.mund.womit[-1] == "windows:Katja" and p.pg.inner_text(".s-stimme .reihe:nth-child(2) button") == "Genug"
    p.warte(1)
    p.klick(".s-stimme .reihe:nth-child(2) input")
    assert d.k["mund"]["stimme_de"] == "windows:Katja" and p.titel() == "So klinge ich jetzt" and schritt(d) == "stimme"
    p.weiter()
    assert p.titel() == "Was ist angenehmer für deine Augen?"
    p.klick("input[value=hell]")
    assert konfig.aussehen(d.k) == "hell" and p.pg.evaluate("document.documentElement.dataset.tafel") == "hell"
    p.weiter()
    d.apps.finde = lambda n: ("app", n) if n == "rechner" else None
    p.klick(".wahl:first-child")
    warte_bis(lambda: d.apps.auf == ["rechner"])
    fertig(d)
    p.warte(2)
    assert p.titel() == "So einfach ist das"
    p.warte(3)
    assert p.titel() == "Ich zähle, und du hältst mich an" and p.zeigt() == schritt(d) == "anhalten"
    p.warte(2)
    d.stopptaste("esc")
    p.pump()
    assert p.titel() == "Ich stehe still" and p.pg.inner_text(".haken .an") == "Zweimal Esc drücken"
    p.warte(3)
    assert p.titel() == "Das tue ich nie"
    p.warte(1)
    warte_bis(lambda: d.freigabe.offen)
    p.pump()
    assert "Sag Nein" in p.pg.inner_text(".nachsatz")
    d.freigabe_post.put(("nein", True, 0.0))  # der Knopf auf der Karte
    warte_bis(lambda: not d.freigabe.offen)
    time.sleep(0.05)
    p.pump()
    assert "Nichts ging hinaus" in p.pg.inner_text(".nachsatz")
    p.weiter()
    assert schritt(d) == "" and p.pg.evaluate("document.documentElement.dataset.seite") == "start" and "Ruf" in d.mund.gesagt[-1]


@pytest.mark.parametrize("sprache, du", [("de", False), ("de", True), ("en", False)])
def test_stimme_und_seite_stellen_dieselbe_frage(paar, monkeypatch, sprache, du):
    """Was die Seite gross zeigt, sagt er auch. Verglichen werden die Wörter mit Gewicht, nicht der Wortlaut."""
    leer = set("ich sie du mich dich mir dir und oder das die der eine einen etwas nie so zu ein i you me the a an and or this it is to at once my your what for with hallo hello guten tag".split())
    gleich = {"diese": "taste", "zähle": "zähle", "things": "never", "key": "key"}

    def vorher(d):
        d.ohne_weg = "api"
        if du:
            namen._merke(d, "nutzer", "anrede", "du")
            namen._gilt(d)
    p = paar(sprache, vorher)
    for s in kennenlernen.SCHRITTE:
        while schritt(p.d) != s:
            p.k.klick({"tat": "weiter"})
            p.pump()
        titel, gesagt = p.titel().lower(), p.k.text.lower()
        worte = [gleich.get(w, w) for w in re.findall(r"\w{3,}", titel) if w not in leer]
        fehlt = [w for w in worte if w[:5] not in gesagt]
        assert p.zeigt() == s and worte and len(fehlt) * 2 <= len(worte), (s, titel, gesagt, fehlt)
        if du:
            assert not re.search(r"\b(Sie|Ihnen|Ihr|Ihre)\b", p.pg.inner_text("main").replace("Sagen wir du oder Sie?", "").replace("«Soll ich Ihnen den Kalender öffnen?»", "")), s
        if sprache == "en":
            assert not re.search(r"\b(?:ich|Taste|Weiter|Überspringen|Später|Stimme|nie)\b", p.pg.inner_text("main")), s
    p.d.ohne_weg = None


def test_schnell_geklickt_und_gesprochen_zugleich(paar):
    """Klicks, die schon unterwegs sind, wenn die Stimme weitergeht, und zwei auf einmal."""
    p = paar()
    p.k.klick({"tat": "weiter"})
    p.pump()
    p.pg.evaluate("for(let i=0;i<5;i++)document.querySelector('footer .k.voll').click()")  # fünfmal, bevor die Antwort da ist
    p.pump()
    assert p.zeigt() == schritt(p.d) == "anrede"
    p.pg.evaluate("document.querySelector('footer .k.voll').click()")
    p.d.satz("Weiter", True)  # im selben Augenblick
    p.pump()
    assert p.zeigt() == schritt(p.d) == "stimme"
    p.klick("#kopf button")
    p.pg.evaluate("document.querySelector('#kopf button').click();document.querySelector('footer .k.voll').click()")  # zurück und gleich weiter
    p.pump()
    assert p.zeigt() == schritt(p.d) == "name" and p.k.text == p.d.mund.gesagt[-1]
    p.pg.dblclick("footer .k.voll")
    p.pump()
    assert p.zeigt() == schritt(p.d) == "anrede"


def test_was_man_tippt_gehoert_einem_auch_wenn_er_dazwischenredet(paar):
    p = paar()
    p.k.klick({"tat": "weiter"})
    p.pump()
    p.pg.fill("input.gross", "")
    p.pg.keyboard.type("Kepl")
    p.warte(2)
    p.k._sag("Etwas dazwischen", zeig=True)
    p.pump()
    p.pg.keyboard.type("er")
    assert p.pg.input_value("input.gross") == "Kepler" and p.d.weckname() == "Morph"  # ein halber Name gilt nie
    p.pg.keyboard.press("Enter")
    p.pump()
    assert p.d.weckname() == "Kepler" and "Kepler, hörst du mich?" in p.pg.inner_text(".gehoert")


def test_die_sprache_und_das_du_wechseln_mittendrin(paar):
    p = paar()
    p.klick("button:has-text('English')")
    assert p.titel() == "Hello. Hold this key and say something." and "Hello, I'm" in p.d.mund.gesagt[-1]
    p.klick("button:has-text('Deutsch')")
    p.k.klick({"tat": "weiter"})
    p.pump().weiter()
    p.pg.fill("input.feld", "Ale")
    p.d.satz("Du", True)  # gesagt, während er tippt
    p.pump()
    assert p.pg.input_value("input.feld") == "Ale" and p.pg.inner_text("#en") == "Und wie nenne ich dich?" and p.d.mund.gesagt[-1].endswith("Und wie nenne ich dich?")


def test_waehrend_er_laedt_und_wenn_es_klemmt(paar):
    ohr = []
    p = paar(vorher=lambda d: (ohr.append(d.ohr), setattr(d, "ohr", None)))
    assert p.titel() == "Hallo. Ich höre noch nichts." and "ein paar Minuten" in p.zeile() and p.pg.is_visible("footer .k.voll")
    p.d.ohr = ohr[0]
    p.k.bereit()
    p.pump()
    assert p.titel().startswith("Hallo. Halten Sie diese Taste") and not p.pg.is_visible("footer .k.voll")
    p.k.still()
    p.pump()
    assert "kommt nur Stille" in p.zeile() and p.pg.is_visible("select") and {"art": "tu", "was": "pegel", "an": True} in p.fremd  # das Mikrofon lässt sich gleich hier wählen
    p.sagt("Hallo")
    p.warte()
    assert p.zeigt() == "name" and {"art": "tu", "was": "pegel", "an": False} in p.fremd
    p.klick("#kopf button") if p.pg.is_visible("#kopf button[aria-label=Zurück]") else None
    p.klick("button:has-text('Es tut sich nichts')")
    assert "noch nicht gesehen" in p.zeile()
    p.klick("button:has-text('Lieber eine andere Taste')")
    assert p.titel().startswith("Halten Sie zwei Sekunden")
    p.d.gehalten = "f8"
    p.warte(3)
    assert p.pg.inner_text(".tastatur") == "F8" and p.d.sprechtaste.name == "f8"


def test_womit_soll_ich_denken(paar, monkeypatch):
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: None)

    def vorher(d):
        d.ohne_weg, d.klient = "api", None
        monkeypatch.setattr("dirigent.__main__.schluessel_holen", lambda name: None)
        monkeypatch.setattr(d, "umschalten", lambda ziel: setattr(d, "weg", ziel), raising=False)
        monkeypatch.setattr(d, "api_bereit", lambda: False, raising=False)
    p = paar(vorher=vorher)
    while schritt(p.d) != "denken":
        p.k.klick({"tat": "weiter"})
    p.pump()
    assert p.titel() == "Womit soll ich denken?" and p.pg.locator(".wahl").count() == 3 and p.pg.locator("main input").count() == 0  # hier wird nichts eingegeben
    p.klick(".wahl:nth-child(1)")
    assert "Claude Code" in p.zeile() and "claude.ai/install" in p.pg.inner_text(".mehr")
    p.klick(".wahl:nth-child(2)")
    verbinden = {"art": "tu", "was": "verbinden", "weg": "api"}
    assert "Schlüssel" in p.zeile() and p.pg.locator("main input").count() == 0 and p.fremd.count(verbinden) == 1  # den Dialog öffnet die App
    p.warte(1).klick(".wahl:nth-child(2)")
    assert p.fremd.count(verbinden) == 2
    monkeypatch.setattr(p.d, "api_bereit", lambda: True)
    p.warte(1)
    assert p.titel() in ("Verbunden", "Jetzt ein erster Auftrag")
    p.warte(2)
    assert p.zeigt() == schritt(p.d) == "auftrag"


def test_die_seite_laedt_neu_und_ist_wieder_beim_schritt(paar):
    p = paar()
    p.k.klick({"tat": "weiter"})
    p.k.klick({"tat": "weiter"})
    p.pump()
    n = len(p.d.mund.gesagt)
    p.pg.reload()
    p.pump().warte(3)
    assert p.zeigt() == schritt(p.d) == "anrede" and p.titel() == "Sagen wir du oder Sie?" and len(p.d.mund.gesagt) == n


def test_wer_im_fenster_anderswo_ist_wird_nicht_zurueckgeholt(paar):
    p = paar()
    p.k.klick({"tat": "weiter"})
    p.pump()
    p.pg.evaluate("nachricht({art:'ansicht',seite:'einstellungen',rubrik:'stimme'})")  # der Tropfen an der Figur
    p.pump().warte(3)
    assert p.d.mund.gesagt[-1].startswith("Dann reden wir einfach so weiter. Wie soll ich heissen?")
    p.sagt("Bleib so", False)
    p.warte()
    assert schritt(p.d) == "anrede" and p.pg.evaluate("document.documentElement.dataset.seite") == "einstellungen"
    p.k.klick({"tat": "neu"})  # "Einrichten" im Menü
    p.pump()
    assert p.titel() == "Sagen wir du oder Sie?"


def test_laeuft_kein_gespraech_bleibt_die_seite_nicht_leer_stehen(paar):
    p = paar(starten=False, frage="#einrichten")
    assert p.titel() == "Einen Moment"
    warte_auf(p.pg, "document.documentElement.dataset.seite==='start'", 20000)


@pytest.mark.parametrize("sprache, du, schrift", [("de", False, 1), ("de", True, 1.3), ("en", False, 1.15)])
@pytest.mark.parametrize("breite", [880, 460])
def test_nichts_ist_abgeschnitten_und_weiter_steht_immer_da(paar, sprache, du, schrift, breite):
    zu_breit = "[...document.querySelectorAll('main *,header *')].filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1&&!e.closest('.figur')&&!e.matches('.gespraech,.nurohr')&&getComputedStyle(e).display!=='inline'&&getComputedStyle(e).overflowX==='visible').map(e=>e.className+':'+e.textContent.slice(0,40))"

    def vorher(d):
        d.ohne_weg = "api"
        if du:
            namen._merke(d, "nutzer", "anrede", "du")
            namen._gilt(d)
    p = paar(sprache, vorher, breite=breite)
    p.pg.evaluate("s=>nachricht({art:'einstellungen',werte:{'buehne.schrift':s}})", schrift)
    for s in kennenlernen.SCHRITTE:
        while schritt(p.d) != s:
            p.k.klick({"tat": "weiter"})
            p.pump()
        assert p.pg.evaluate(zu_breit) == [], (s, breite)
        unten = p.pg.evaluate("Math.max(...[...document.querySelectorAll('footer button')].filter(b=>b.offsetWidth).map(b=>b.getBoundingClientRect().bottom))")
        assert 0 < unten <= 560 and p.pg.evaluate("[...document.querySelectorAll('footer button')].filter(b=>b.offsetWidth).length") >= 1, s
    p.d.ohne_weg = None


def test_die_app_laesst_jeden_klick_dieser_seite_durch():
    """Die Naht zu appfenster.py: Es prüft jede Nachricht der Seite gegen eine Liste. Fehlt dort "einrichten", täte im ersten Start kein Klick etwas."""
    fenster = pytest.importorskip("dirigent.appfenster")
    for tat, wert, feld in (("weiter", "", "Kiwi"), ("wahl", "du", "Alex"), ("fort", "", ""), ("probe", "2", "")):
        n = {"art": "tu", "was": "einrichten", "tat": tat, "wert": wert, "feld": feld, "gang": 7}
        assert fenster.lies("APP:" + json.dumps(n)) == (n, "")


@node
def test_die_seite_kennt_genau_die_schritte_des_gespraechs():
    js = DATEI["einrichten.js"]
    assert tuple(re.findall(r"^  (\w+): \{$", js[js.index("const SCHRITTE"):js.index("const einmal")], re.M)) == kennenlernen.SCHRITTE


class PaarMitApp(Paar):
    """Dasselbe, aber dazwischen steht, was in der App wirklich dazwischensteht: appfenster.Vermittler prüft und übersetzt, fuerapp.FuerApp nimmt es im Hauptprogramm entgegen."""

    def __init__(self, d, browser, appfenster, **kw):
        self.v = appfenster.Vermittler(lambda art, daten: (d.fuer_app.nimm(art, json.loads(json.dumps(daten))), True)[1], lambda was, n: self.fremd.append(n), lambda: d.k.werte, lambda ms, tut: tut(), lambda: d.weckname())
        self.v.js, self.auf = lambda n: self.hinein.append(json.loads(json.dumps(n, default=str))), 0
        d.fuer_app.sende = self.vom_kern
        super().__init__(d, browser, **kw)

    def vom_kern(self, art, daten=None):
        self.auf += bool(self.v.vom_kern(art, json.loads(json.dumps(daten or {}, default=str))))

    def schicke(self): self.d.fuer_app.einrichten(self.k.bild())

    def pump(self, runden=12):
        for _ in range(runden):
            hinein, self.hinein = self.hinein, []
            for n in hinein:
                self.pg.evaluate("d=>nachricht(d)", n)
            self.pg.wait_for_timeout(60)
            raus, self.raus = self.raus, []
            for n in raus:
                self.v.von_seite("APP:" + json.dumps(n))
            if not (raus or self.hinein):
                return self
        raise AssertionError(f"sie kommen nicht zur Ruhe: {raus} {self.hinein}")


def test_mit_dem_wirklichen_fenster_dazwischen(los, browser):  # noqa: F811
    """Die ganze Kette: Seite, Fenster der App, Leitung, Gespräch und zurück."""
    appfenster = pytest.importorskip("dirigent.appfenster")
    pytest.importorskip("dirigent.fuerapp")
    d = los(starten=False)
    d.kennenlernen.start()
    p = PaarMitApp(d, browser, appfenster)
    try:
        p.schicke()
        p.pump()
        assert p.auf == 1 and p.titel().startswith("Hallo. Halten Sie diese Taste") and p.zeigt() == schritt(d) == "hallo"  # das Fenster geht genau einmal auf
        p.sagt("Hallo")
        p.warte()
        p.pg.fill("input.gross", "Kiwi")
        p.weiter()
        assert d.weckname() == "Kiwi" and p.titel() == "Rufen Sie mich einmal, ohne Taste"
        p.weiter()
        p.klick("input[value=du]")
        assert namen.duzt(d.k.werte) and p.pg.inner_text("#en") == "Und wie nenne ich dich?"
        p.pg.fill("input.feld", "Alex")
        p.weiter().warte()
        assert p.zeigt() == schritt(d) == "stimme" and namen.nutzer(d.k.werte) == "Alex"
        p.klick("#kopf button")
        assert p.zeigt() == schritt(d) == "anrede"
        p.pg.evaluate("APP.zeige('einstellungen')")  # er sieht sich anderswo um: Es holt ihn nicht zurück, und die Stimme macht weiter
        p.pump().warte(2)
        assert "Dann reden wir einfach so weiter" in d.mund.gesagt[-1] and p.pg.evaluate("document.documentElement.dataset.seite") == "einstellungen"
        d.kennenlernen.klick({"tat": "neu"})
        p.pump()
        assert p.zeigt() == schritt(d) == "anrede"
        p.klick("footer .leise >> text=Später")
        assert schritt(d) == "" and p.pg.evaluate("document.documentElement.dataset.seite") == "start" and not p.fehler, p.fehler
    finally:
        d.stopp.set()
        p.pg.close()
