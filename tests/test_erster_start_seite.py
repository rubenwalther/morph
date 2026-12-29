"""Das Gespräch (introduction.py) und die Seite (web/app/einrichten.js) zusammen, beide echt: Jeder Klick im Browser geht durch aus_app(), jede Änderung kommt mit fuer_app() zurück.
Dazwischen steht nur, was in der App die Leitung tut. Ohne Browser überspringen sich die Tests."""
import json
import os
import re
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.app import introduction  # noqa: E402
from morph.common import configuration, naming, texts  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_app_seiten import APP, DATEI, browser, node  # noqa: E402,F401
from test_app_seiten import bis as warte_auf  # noqa: E402
from test_kennenlernen import los, schritt, warte_bis  # noqa: E402,F401
from program_parts import replace_in_main  # noqa: E402

pytestmark = pytest.mark.kennenlernen


BILDER = os.environ.get("BELEGE")  # ein Ordner: Dann legt der Test dort Bilder ab


class Paar:
    """Ein Hauptprogramm und ein App-Fenster. Was die Seite meldet, kommt hier an, wie es sonst über die Leitung käme."""

    def __init__(self, d, browser, breite=880, hoehe=560, frage=""):
        self.d, self.k, self.raus, self.foreign, self.fehler, self.open = d, d.introduction, [], [], [], True
        self.k.report = lambda b: self.schicke()
        self.pg = browser.new_page(viewport={"width": breite, "height": hoehe}, reduced_motion="reduce")  # die Figur steht still: Sie zu zeichnen kostet hier das meiste
        self.pg.on("pageerror", lambda e: self.fehler.append(str(e)))
        self.pg.on("console", lambda m: self.raus.append(json.loads(m.text[4:])) if m.text.startswith("APP:") else self.fehler.append(m.text) if m.type == "error" else None)
        self.hinein = []
        self.pg.goto((APP / "app.html").as_uri() + frage)
        self.pump()

    def schicke(self):
        self.hinein += json.loads(json.dumps(self.k.page_messages()))

    def pump(self, runden=8):
        """Hin und her, bis beide schweigen."""
        for _ in range(runden):
            hinein, self.hinein = self.hinein, []
            for n in hinein:
                self.pg.evaluate("d=>nachricht(d)", n)
            self.pg.wait_for_timeout(30)
            raus, self.raus = self.raus, []
            for n in raus:
                if not self.k.from_app(n):
                    self.foreign.append(n)
                if n == {"art": "bereit"}:  # die App schickt dann alles, was sie weiss, und zuletzt den Schritt (app_window.py)
                    self.hinein += [{"art": "fenster", "leiste": "eigen"}, {"art": "einstellungen", "werte": {"buehne.schrift": 1, "mund.redet": "normal", "ohr.mikrofon": ""}, "wahl": {"ohr.mikrofon": [{"wert": "Rode", "name": "Rode NT-USB"}]}}]
                    self.schicke()
            if not (raus or self.hinein):
                return self
        raise AssertionError(f"sie kommen nicht zur Ruhe: {raus} {self.hinein}")

    def warte(self, s=2.0):
        self.d.warte(s)
        return self.pump()

    def click(self, q):
        self.pg.click(q)
        return self.pump()

    def weiter(self): return self.click("footer .k.voll")
    def sagt(self, satz, taste=True):
        self.d.take_sentence(satz, taste)
        fertig(self.d)
        return self.pump()

    def title(self): return self.pg.inner_text("h1")
    def zeile(self): return self.pg.inner_text(".zeile") if self.pg.is_visible(".zeile") else ""
    def zeigt(self): return self.pg.evaluate("APP.state.setup.schritt")


@pytest.fixture
def paar(los, browser):  # noqa: F811
    offen = []

    def neu(sprache="de", vorher=None, starten=True, **kw):
        d = los(sprache, starten=False)
        if vorher:
            vorher(d)
        if starten:
            d.introduction.start()
        p = Paar(d, browser, **kw)
        offen.append(p)
        return p
    yield neu
    for p in offen:
        assert not p.fehler, p.fehler
        p.d.stop.set()
        p.pg.close()


def test_mit_der_maus_von_vorn_bis_hinten(paar):
    """Alles in der Seite geklickt, und nach jedem Klick stehen Stimme und Seite beim selben Schritt."""
    p = paar()
    d = p.d
    assert p.title() == "Hallo. Halten Sie diese Taste und sagen Sie etwas." and p.zeigt() == schritt(d) == "hallo" and not p.pg.is_visible("footer .k.voll")
    d.key[0] = True
    p.warte(0.5)
    assert p.title() == "Ich höre" and p.pg.evaluate("!!document.querySelector('.tastatur.gedrueckt')")
    d.key[0] = False
    p.warte(0.5)
    p.sagt("Hallo, hören Sie mich?")
    assert p.title() == "Klar und deutlich" and "Hallo, hören Sie mich?" in p.pg.inner_text(".gehoert")
    p.warte()
    assert p.title() == "Wie soll ich heissen?" and p.zeigt() == schritt(d) == "name" and p.pg.input_value("input.gross") == "Morph"
    p.pg.fill("input.gross", "Max")
    p.weiter()
    assert schritt(d) == "name" and "kurz" in p.zeile() and p.zeile() == d.voice.said[-1] and "Trotzdem Max" in p.pg.inner_text(".vorschlaege")
    p.click(".vorschlaege button:first-child")
    neu = d.wake_name()
    assert neu != "Morph" and p.title() == "Rufen Sie mich einmal, ohne Taste" and f"{neu}, hörst du mich?" in p.pg.inner_text(".gehoert")
    p.sagt(f"{neu}, hörst du mich?", False)
    assert p.title() == f"{neu}, das bin ich"
    p.warte()
    assert p.title() == "Sagen wir du oder Sie?" and p.zeigt() == schritt(d) == "anrede"
    p.pg.fill("input.feld", "Alex")
    p.click("input[value=du]")
    assert naming.says_du(d.config.values) and naming.user_name(d.config.values) == "Alex" and p.title() == "Freut mich, Alex"
    p.warte()
    assert p.title() == "So klinge ich. Oder lieber anders?" and p.pg.locator(".s-stimme .reihe").count() == 2
    p.click(".s-stimme .reihe:nth-child(2) button")
    assert d.voice.womit[-1] == "windows:Katja" and p.pg.inner_text(".s-stimme .reihe:nth-child(2) button") == "Genug"
    p.warte(1)
    p.click(".s-stimme .reihe:nth-child(2) input")
    assert d.config["mund"]["stimme_de"] == "windows:Katja" and p.title() == "So klinge ich jetzt" and schritt(d) == "stimme"
    p.weiter()
    assert p.title() == "Was ist angenehmer für deine Augen?"
    p.click("input[value=hell]")
    assert configuration.appearance(d.config) == "hell" and p.pg.evaluate("document.documentElement.dataset.tafel") == "hell"
    p.weiter()
    d.apps.find = lambda n: ("app", n) if n == "rechner" else None
    p.click(".wahl:nth-child(2)")
    warte_bis(lambda: d.apps.auf == ["rechner"])
    fertig(d)
    p.warte(2)
    assert schritt(d) == "auftrag" and "wofür ich denken muss" in p.zeile()  # Programme öffnet er ohne Claude
    p.click(".wahl:first-child")
    warte_bis(lambda: d.claude.auftraege == ["Zeichne mir das Sonnensystem"])
    fertig(d)
    p.warte(2)
    assert p.title() == "So einfach ist das"
    p.warte(3)
    assert p.title() == "Ich zähle, und du hältst mich an" and p.zeigt() == schritt(d) == "anhalten"
    p.warte(2)
    d.stop_key("esc")
    p.pump()
    assert p.title() == "Ich stehe still" and p.pg.inner_text(".haken .an") == "Zweimal Esc drücken"
    p.warte(3)
    assert p.title() == "Das tue ich nie"
    p.warte(1)
    warte_bis(lambda: d.approval_card.open)
    p.pump()
    assert "Sag Nein" in p.pg.inner_text(".nachsatz")
    d.card_mail.put(("nein", True, 0.0))  # der Knopf auf der Karte
    warte_bis(lambda: not d.approval_card.open)
    time.sleep(0.05)
    p.pump()
    assert "Nichts ging hinaus" in p.pg.inner_text(".nachsatz")
    p.weiter()
    assert schritt(d) == "" and p.pg.evaluate("document.documentElement.dataset.seite") == "start" and "Ruf" in d.voice.said[-1]


@pytest.mark.parametrize("sprache, du", [("de", False), ("de", True), ("en", False)])
def test_stimme_und_seite_stellen_dieselbe_frage(paar, monkeypatch, sprache, du):
    """Was die Seite gross zeigt, sagt er auch. Verglichen werden die Wörter mit Gewicht, nicht der Wortlaut."""
    leer = set("ich sie du mich dich mir dir und oder das die der eine einen etwas nie so zu ein i you me the a an and or this it is to at once my your what for with hallo hello guten tag".split())
    gleich = {"diese": "taste", "zähle": "zähle", "things": "never", "key": "key"}

    def vorher(d):
        d.missing_connection = "api"
        if du:
            naming._remember(d, "nutzer", "anrede", "du")
            naming._put_in_force(d)
    p = paar(sprache, vorher)
    for s in introduction.STEPS:
        while schritt(p.d) != s:
            p.k.click({"tat": "weiter"})
            p.pump()
        titel, gesagt = p.title().lower(), p.k.text.lower()
        worte = [gleich.get(w, w) for w in re.findall(r"\w{3,}", titel) if w not in leer]
        fehlt = [w for w in worte if w[:5] not in gesagt]
        assert p.zeigt() == s and worte and len(fehlt) * 2 <= len(worte), (s, titel, gesagt, fehlt)
        if du:
            assert not re.search(r"\b(Sie|Ihnen|Ihr|Ihre)\b", p.pg.inner_text("main").replace("Sagen wir du oder Sie?", "").replace("«Soll ich Ihnen den Kalender öffnen?»", "")), s
        if sprache == "en":
            assert not re.search(r"\b(?:ich|Taste|Weiter|Überspringen|Später|Stimme|nie)\b", p.pg.inner_text("main")), s
    p.d.missing_connection = None


def test_schnell_geklickt_und_gesprochen_zugleich(paar):
    """Klicks, die schon unterwegs sind, wenn die Stimme weitergeht, und zwei auf einmal."""
    p = paar()
    p.k.click({"tat": "weiter"})
    p.pump()
    p.pg.evaluate("for(let i=0;i<5;i++)document.querySelector('footer .k.voll').click()")  # fünfmal, bevor die Antwort da ist
    p.pump()
    assert p.zeigt() == schritt(p.d) == "anrede"
    p.pg.evaluate("document.querySelector('footer .k.voll').click()")
    p.d.take_sentence("Weiter", True)  # im selben Augenblick
    p.pump()
    assert p.zeigt() == schritt(p.d) == "stimme"
    p.click("#kopf button")
    p.pg.evaluate("document.querySelector('#kopf button').click();document.querySelector('footer .k.voll').click()")  # zurück und gleich weiter
    p.pump()
    assert p.zeigt() == schritt(p.d) == "name" and p.k.text == p.d.voice.said[-1]
    p.pg.dblclick("footer .k.voll")
    p.pump()
    assert p.zeigt() == schritt(p.d) == "anrede"


def test_was_man_tippt_gehoert_einem_auch_wenn_er_dazwischenredet(paar):
    p = paar()
    p.k.click({"tat": "weiter"})
    p.pump()
    p.pg.fill("input.gross", "")
    p.pg.keyboard.type("Kepl")
    p.warte(2)
    p.k._say("Etwas dazwischen", show_on_page=True)
    p.pump()
    p.pg.keyboard.type("er")
    assert p.pg.input_value("input.gross") == "Kepler" and p.d.wake_name() == "Morph"  # ein halber Name gilt nie
    p.pg.keyboard.press("Enter")
    p.pump()
    assert p.d.wake_name() == "Kepler" and "Kepler, hörst du mich?" in p.pg.inner_text(".gehoert")


def test_die_sprache_und_das_du_wechseln_mittendrin(paar):
    p = paar()
    p.click("button:has-text('English')")
    assert p.title() == "Hello. Hold this key and say something." and "Hello, I'm" in p.d.voice.said[-1]
    p.click("button:has-text('Deutsch')")
    p.k.click({"tat": "weiter"})
    p.pump().weiter()
    p.pg.fill("input.feld", "Ale")
    p.d.take_sentence("Du", True)  # gesagt, während er tippt
    p.pump()
    assert p.pg.input_value("input.feld") == "Ale" and p.pg.inner_text("#en") == "Und wie nenne ich dich?" and p.d.voice.said[-1].endswith("Und wie nenne ich dich?")


def test_waehrend_er_laedt_und_wenn_es_klemmt(paar):
    ohr = []
    p = paar(vorher=lambda d: (ohr.append(d.ear), setattr(d, "ear", None)))
    assert p.title() == "Hallo. Ich höre noch nichts." and "ein paar Minuten" in p.zeile() and p.pg.is_visible("footer .k.voll")
    p.d.ear = ohr[0]
    p.k.ready()
    p.pump()
    assert p.title().startswith("Hallo. Halten Sie diese Taste") and not p.pg.is_visible("footer .k.voll")
    p.k.key_was_silent()
    p.pump()
    assert "kommt nur Stille" in p.zeile() and p.pg.is_visible("select") and {"art": "tu", "was": "pegel", "an": True} in p.foreign  # das Mikrofon lässt sich gleich hier wählen
    p.sagt("Hallo")
    p.warte()
    assert p.zeigt() == "name" and {"art": "tu", "was": "pegel", "an": False} in p.foreign
    p.click("#kopf button") if p.pg.is_visible("#kopf button[aria-label=Zurück]") else None
    p.click("button:has-text('Es tut sich nichts')")
    assert "noch nicht gesehen" in p.zeile()
    p.click("button:has-text('Lieber eine andere Taste')")
    assert p.title().startswith("Halten Sie zwei Sekunden")
    p.d.gehalten = "f8"
    p.warte(3)
    assert p.pg.inner_text(".tastatur") == "F8" and p.d.talk_key.name == "f8"


def test_womit_soll_ich_denken(paar, monkeypatch):
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: None)

    def vorher(d):
        d.missing_connection, d.client = "api", None
        replace_in_main(monkeypatch, "read_key", lambda name: None)
        monkeypatch.setattr(d, "switch_way", lambda target: setattr(d, "way", target), raising=False)
        monkeypatch.setattr(d, "api_is_ready", lambda: False, raising=False)
    p = paar(vorher=vorher)
    while schritt(p.d) != "denken":
        p.k.click({"tat": "weiter"})
    p.pump()
    assert p.title() == "Womit soll ich denken?" and p.pg.locator(".wahl").count() == 3 and p.pg.locator("main input").count() == 0  # hier wird nichts eingegeben
    assert "Ihre Sätze als Text und Bilder Ihres Bildschirms an Anthropic, nie der Ton" in p.zeile() and "bezahltes" in p.pg.inner_text(".wahl:nth-child(1)")  # vor der Wahl, auch wenn man sie bei der Installation übersprang
    if BILDER:
        p.pg.screenshot(path=f"{BILDER}/v92i-haerten_2_wohin_vor_der_wahl.png")
    p.click(".wahl:nth-child(1)")
    assert "Claude Code" in p.zeile() and "claude.ai/install" in p.pg.inner_text(".mehr") and "/exit" in p.pg.inner_text(".mehr") and "Windows-Taste, powershell tippen, Enter" in p.pg.inner_text(".mehr")  # wer nie ein Terminal sah, fände es nicht, oder bliebe darin
    if BILDER:
        p.pg.screenshot(path=f"{BILDER}/v92i-haerten_1_claude_code_fehlt.png")
    unten, fuss = p.pg.evaluate("[document.querySelector('.wahl:nth-child(3)').getBoundingClientRect().bottom,document.querySelector('footer').getBoundingClientRect().top]")
    assert unten <= fuss + 1
    p.click(".wahl:nth-child(2)")
    verbinden = {"art": "tu", "was": "verbinden", "weg": "api"}
    assert "Schlüssel" in p.zeile() and p.pg.locator("main input").count() == 0 and p.foreign.count(verbinden) == 1  # den Dialog öffnet die App
    p.warte(1).click(".wahl:nth-child(2)")
    assert p.foreign.count(verbinden) == 2
    monkeypatch.setattr(p.d, "api_is_ready", lambda: True)
    p.warte(1)
    assert p.title() in ("Gefunden", "Jetzt ein erster Auftrag")  # "Verbunden" steht nirgends, bevor Claude geantwortet hat
    p.warte(2)
    assert p.zeigt() == schritt(p.d) == "auftrag"


@pytest.mark.parametrize("sprache, du, schrift, breite", [("de", False, 1, 880), ("de", True, 1.3, 460), ("en", False, 1, 880)])
def test_wohin_die_bilder_gehen_steht_da_und_hat_einen_schalter(paar, sprache, du, schrift, breite):
    """Wer nur die Installationszeile kopiert, erfuhr nirgends, dass Bilder seines Bildschirms an Anthropic gehen, mit Claude Code schon beim Sprechen."""
    def vorher(d):
        d.way = "abo"
        if du:
            naming._remember(d, "nutzer", "anrede", "du")
            naming._put_in_force(d)
    p = paar(sprache, vorher, breite=breite)
    p.pg.evaluate("s=>nachricht({art:'einstellungen',werte:{'buehne.schrift':s}})", schrift)
    while schritt(p.d) != "auftrag":
        assert not p.pg.locator("text=Anthropic").count()
        p.k.click({"tat": "weiter"})
        p.pump()
    satz = p.pg.locator(".probe .nachsatz")
    assert satz.is_visible() and {"de": "Bilder deines Bildschirms" if du else "Bilder Ihres Bildschirms", "en": "pictures of your screen"}[sprache] in satz.inner_text() and "Anthropic" in satz.inner_text()
    schalter = p.pg.locator(".leiser input")
    if BILDER:
        p.pg.screenshot(path=f"{BILDER}/v92g-oeffentlich_1_bilder_an_anthropic_{sprache}_{breite}.png")
    ort = "['.probe .leiser','footer'].map(q=>document.querySelector(q).getBoundingClientRect()).map(r=>[r.top,r.bottom])"
    if breite < 800:  # schmal und mit der grössten Schrift muss man auch zu den Beispielen rollen; gesagt hat er es schon
        p.pg.evaluate("document.querySelector('.probe .leiser').scrollIntoView({block:'end'})")
    (oben, unten), (fuss, _) = p.pg.evaluate(ort)
    assert schalter.is_checked() and 0 < oben < unten <= fuss + 1  # ganz zu sehen, über der Fusszeile
    p.click(".leiser")
    assert p.foreign[-1] == {"art": "setze", "id": "gehirn.vorausdenken", "wert": False} and not schalter.is_checked()
    p.d.config["gehirn"]["vorausdenken"] = False  # was die App damit tut
    p.pump()
    assert not schalter.is_checked()
    p.d.way = "api"
    p.warte(1)
    assert satz.is_visible() and not schalter.is_visible()  # mit Guthaben geht keines voraus
    p.d.way = "lokal"
    p.warte(1)
    assert not satz.is_visible()


@pytest.mark.parametrize("sprache, bittet, offen", [("de", "wofür ich denken muss", "Ob ich auch denken kann"), ("en", "Now something that does", "Whether I can think as well")], ids=["de", "en"])
def test_die_seite_verspricht_nicht_mehr_als_er(paar, sprache, bittet, offen):
    """Vorher stand nach "Öffne den Rechner" auch auf der Seite "So geht es mit allem", obwohl Claude noch nie geantwortet hatte."""
    p = paar(sprache, lambda d: setattr(d, "way", "abo"))
    while schritt(p.d) != "auftrag":
        p.k.click({"tat": "weiter"})
    p.pump().sagt("Öffne Spotify" if sprache == "de" else "Open Spotify")
    p.warte(3)
    assert p.zeigt() == schritt(p.d) == "auftrag" and bittet in p.zeile() and p.pg.locator(".wahl:not([disabled])").count() == 3
    assert p.pg.evaluate("document.querySelector('.probe .leiser').getBoundingClientRect().bottom <= document.querySelector('footer').getBoundingClientRect().top + 1")  # gleich geht das erste Bild hinaus: Wohin, steht noch ganz da
    if BILDER:
        p.pg.wait_for_timeout(600)
        p.pg.screenshot(path=f"{BILDER}/v92g-oeffentlich_3_ohne_claude_beweist_nichts_{sprache}.png")
    p.sagt("Wie viel Uhr ist es?" if sprache == "de" else "What time is it?")
    p.warte(1.5)
    assert p.k.state == "gut" and offen in p.zeile() and not p.pg.locator("text=/mit allem|with everything/").count()


def test_die_seite_laedt_neu_und_ist_wieder_beim_schritt(paar):
    p = paar()
    p.k.click({"tat": "weiter"})
    p.k.click({"tat": "weiter"})
    p.pump()
    n = len(p.d.voice.said)
    p.pg.reload()
    p.pump().warte(3)
    assert p.zeigt() == schritt(p.d) == "anrede" and p.title() == "Sagen wir du oder Sie?" and len(p.d.voice.said) == n


def test_wer_im_fenster_anderswo_ist_wird_nicht_zurueckgeholt(paar):
    p = paar()
    p.k.click({"tat": "weiter"})
    p.pump()
    p.pg.evaluate("nachricht({art:'ansicht',seite:'einstellungen',rubrik:'stimme'})")  # der Tropfen an der Figur
    p.pump().warte(3)
    assert p.d.voice.said[-1].startswith("Dann reden wir einfach so weiter. Wie soll ich heissen?")
    p.sagt("Bleib so", False)
    p.warte()
    assert schritt(p.d) == "anrede" and p.pg.evaluate("document.documentElement.dataset.seite") == "einstellungen"
    p.k.click({"tat": "neu"})  # "Einrichten" im Menü
    p.pump()
    assert p.title() == "Sagen wir du oder Sie?"


def test_laeuft_kein_gespraech_bleibt_die_seite_nicht_leer_stehen(paar):
    p = paar(starten=False, frage="#einrichten")
    assert p.title() == "Einen Moment"
    warte_auf(p.pg, "document.documentElement.dataset.seite==='start'", 20000)


@pytest.mark.parametrize("sprache, du, schrift", [("de", False, 1), ("de", True, 1.3), ("en", False, 1.15)])
@pytest.mark.parametrize("breite", [880, 460])
def test_nichts_ist_abgeschnitten_und_weiter_steht_immer_da(paar, sprache, du, schrift, breite):
    zu_breit = "[...document.querySelectorAll('main *,header *')].filter(e=>e.clientWidth&&e.scrollWidth>e.clientWidth+1&&!e.closest('.figur')&&!e.matches('.gespraech,.nurohr')&&getComputedStyle(e).display!=='inline'&&getComputedStyle(e).overflowX==='visible').map(e=>e.className+':'+e.textContent.slice(0,40))"

    def vorher(d):
        d.missing_connection = "api"
        if du:
            naming._remember(d, "nutzer", "anrede", "du")
            naming._put_in_force(d)
    p = paar(sprache, vorher, breite=breite)
    p.pg.evaluate("s=>nachricht({art:'einstellungen',werte:{'buehne.schrift':s}})", schrift)
    for s in introduction.STEPS:
        while schritt(p.d) != s:
            p.k.click({"tat": "weiter"})
            p.pump()
        assert p.pg.evaluate(zu_breit) == [], (s, breite)
        unten = p.pg.evaluate("Math.max(...[...document.querySelectorAll('footer button')].filter(b=>b.offsetWidth).map(b=>b.getBoundingClientRect().bottom))")
        assert 0 < unten <= 560 and p.pg.evaluate("[...document.querySelectorAll('footer button')].filter(b=>b.offsetWidth).length") >= 1, s
    p.d.missing_connection = None


def test_die_app_laesst_jeden_klick_dieser_seite_durch():
    """Die Naht zu app_window.py: Es prüft jede Nachricht der Seite gegen eine Liste. Fehlt dort "einrichten", täte im ersten Start kein Klick etwas."""
    fenster = pytest.importorskip("morph.app.app_window")
    for tat, wert, feld in (("weiter", "", "Kiwi"), ("wahl", "du", "Alex"), ("fort", "", ""), ("probe", "2", "")):
        n = {"art": "tu", "was": "einrichten", "tat": tat, "wert": wert, "feld": feld, "gang": 7}
        assert fenster.parse_message("APP:" + json.dumps(n)) == (n, "")


@node
def test_die_seite_kennt_genau_die_schritte_des_gespraechs():
    js = DATEI["einrichten.js"]
    assert tuple(re.findall(r"^    (\w+): \{$", js[js.index("const STEPS"):js.index("const singleClick")], re.M)) == introduction.STEPS


class PaarMitApp(Paar):
    """Dasselbe, aber dazwischen steht, was in der App wirklich dazwischensteht: app_window.Mediator prüft und übersetzt, app_feed.AppFeed nimmt es im Hauptprogramm entgegen."""

    def __init__(self, d, browser, appfenster, **kw):
        self.v = appfenster.Mediator(lambda art, daten: (d.for_app.take(art, json.loads(json.dumps(daten))), True)[1], lambda was, n: self.foreign.append(n), lambda: d.config.values, lambda ms, tut: tut(), lambda: d.wake_name())
        self.v.js, self.auf = lambda n: self.hinein.append(json.loads(json.dumps(n, default=str))), 0
        d.for_app.send = self.vom_kern
        super().__init__(d, browser, **kw)

    def vom_kern(self, art, daten=None):
        self.auf += bool(self.v.from_core(art, json.loads(json.dumps(daten or {}, default=str))))

    def schicke(self): self.d.for_app.send_introduction(self.k.page_state())

    def pump(self, runden=12):
        for _ in range(runden):
            hinein, self.hinein = self.hinein, []
            for n in hinein:
                self.pg.evaluate("d=>nachricht(d)", n)
            self.pg.wait_for_timeout(60)
            raus, self.raus = self.raus, []
            for n in raus:
                self.v.from_page("APP:" + json.dumps(n))
            if not (raus or self.hinein):
                return self
        raise AssertionError(f"sie kommen nicht zur Ruhe: {raus} {self.hinein}")


def test_mit_dem_wirklichen_fenster_dazwischen(los, browser):  # noqa: F811
    """Die ganze Kette: Seite, Fenster der App, Leitung, Gespräch und zurück."""
    appfenster = pytest.importorskip("morph.app.app_window")
    pytest.importorskip("morph.app.app_feed")
    d = los(starten=False)
    d.introduction.start()
    p = PaarMitApp(d, browser, appfenster)
    try:
        p.schicke()
        p.pump()
        assert p.auf == 1 and p.title().startswith("Hallo. Halten Sie diese Taste") and p.zeigt() == schritt(d) == "hallo"  # das Fenster geht genau einmal auf
        p.sagt("Hallo")
        p.warte()
        p.pg.fill("input.gross", "Kiwi")
        p.weiter()
        assert d.wake_name() == "Kiwi" and p.title() == "Rufen Sie mich einmal, ohne Taste"
        p.weiter()
        p.click("input[value=du]")
        assert naming.says_du(d.config.values) and p.pg.inner_text("#en") == "Und wie nenne ich dich?"
        p.pg.fill("input.feld", "Alex")
        p.weiter().warte()
        assert p.zeigt() == schritt(d) == "stimme" and naming.user_name(d.config.values) == "Alex"
        p.click("#kopf button")
        assert p.zeigt() == schritt(d) == "anrede"
        p.pg.evaluate("APP.show('einstellungen')")  # er sieht sich anderswo um: Es holt ihn nicht zurück, und die Stimme macht weiter
        p.pump().warte(2)
        assert "Dann reden wir einfach so weiter" in d.voice.said[-1] and p.pg.evaluate("document.documentElement.dataset.seite") == "einstellungen"
        d.introduction.click({"tat": "neu"})
        p.pump()
        assert p.zeigt() == schritt(d) == "anrede"
        p.click("footer .leise >> text=Später")
        assert schritt(d) == "" and p.pg.evaluate("document.documentElement.dataset.seite") == "start" and not p.fehler, p.fehler
    finally:
        d.stop.set()
        p.pg.close()
