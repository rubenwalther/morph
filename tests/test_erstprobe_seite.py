"""Die drei Schritte beim ersten Start, Kern (first_try.py) und Seite (web/app/erstprobe.js) zusammen, beide echt: Jeder Klick geht durch die Prüfung des Fensters (app_window.parse_message) und den Weg der Leitung.
Ohne Browser überspringen sich die Tests."""
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.app import app_window, first_try, app_link  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.app.app_feed import AppFeed  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from test_app_seiten import APP, browser, seite  # noqa: E402,F401
from test_erstprobe import MB, reden  # noqa: E402
from test_kennenlernen import los  # noqa: E402,F401

pytestmark = [pytest.mark.erstprobe, pytest.mark.kennenlernen]


class Fenster:
    def __init__(self, d, browser, breite=880, hoehe=580):  # noqa: F811
        self.d, self.hinein, self.raus, self.fehler, self.verworfen = d, [], [], [], []
        d._first_try.report = lambda bild: self.hinein.append({"art": "erstprobe", **(bild or {"schritt": ""})})
        d._for_app = AppFeed(d, lambda art, daten: self.hinein.append({"art": art, **daten}) if art == "pegel" else None)
        self.pg = pg = browser.new_page(viewport={"width": breite, "height": hoehe}, reduced_motion="reduce")
        pg.on("pageerror", lambda e: self.fehler.append(str(e)))
        pg.on("console", lambda m: self.raus.append(m.text) if m.text.startswith("APP:") else self.fehler.append(m.text) if m.type == "error" else None)
        pg.goto((APP / "app.html").as_uri() + "?sprache=" + texts.base_language())
        self.pump()

    def pump(self, s=0.2):
        for _ in range(12):
            self.d.first_try.tick()
            hinein, self.hinein = self.hinein, []
            for n in json.loads(json.dumps(hinein)):
                self.pg.evaluate("d=>nachricht(d)", n)
            self.pg.wait_for_timeout(30)
            raus, self.raus = self.raus, []
            for zeile in raus:
                n, verworfen = app_window.parse_message(zeile)
                self.verworfen += [verworfen] if verworfen else []
                if n == {"art": "bereit"}:
                    self.hinein += [{"art": "einstellungen", "ganz": True, "werte": {"sprache": texts.base_language(), "ohr.mikrofon": "", "tasten.sprechen": "rshift"}, "wahl": {"ohr.mikrofon": [{"wert": "Rode", "name": "Rode NT-USB"}]}}]
                    self.d.first_try._last = None
                elif n and n["art"] in ("tu", "schritt"):
                    self.d.for_app.take(n["art"], {k: w for k, w in n.items() if k != "art"})
            if not (raus or self.hinein):
                return self
        return self

    def click(self, q):
        self.pg.click(q)
        return self.pump()

    def title(self): return self.pg.inner_text("h1")
    def sieht(self, q): return self.pg.is_visible(q)


@pytest.fixture
def fenster(los, browser, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app_link, "is_app_connected", lambda: True)
    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path / "hub"))

    def mach(sprache="de", hoert=False, **kw):
        d = los(sprache, starten=False)
        d._first_try, d.figure.loading, d.ear.on_cpu = first_try.FirstTry(d, tmp_path / "erstprobe.json", uses_thread=False), not hoert, True
        d.first_try.start()
        return Fenster(d, browser, **kw)
    return mach


def test_vom_laden_bis_zum_schluss_nur_mit_der_maus(fenster, tmp_path):
    f = fenster()
    d, p = f.d, f.d.first_try
    p.loading_started("small", True)
    ordner = tmp_path / "hub" / "models--Systran--faster-whisper-small" / "blobs"
    ordner.mkdir(parents=True)
    with (ordner / "a.incomplete").open("wb") as datei:
        datei.truncate(243 * MB)
    f.pump()
    assert f.title() == "Gleich kann ich hören" and "243 von rund 486 MB" in f.pg.inner_text(".laden") and f.pg.evaluate("document.querySelector('.laden .balken i').style.width") == "50%"
    p.load_error = "netz"
    f.pump()
    assert "ging nicht" in f.pg.inner_text(".laden") and p._retry.clear() is None
    f.click(".laden .k")
    assert p._retry.is_set() and p.load_error == ""
    assert p.ready()
    f.pump()
    assert "Bewegt sich der Balken" in f.title() and d.for_app._sends_level and f.pg.locator("select option").count() == 2 and f.sieht("text=Überspringen")
    reden(d)
    f.pump()
    assert f.title() == "Ich höre Sie" and f.sieht("footer .k.voll")
    f.click("footer .k.voll")
    assert f.title() == "Halten Sie diese Taste und sagen Sie einen Satz" and f.sieht(".tastatur .hier") and not d.for_app._sends_level
    d.key[0] = True
    f.pump()
    assert f.title() == "Ich höre"
    d.key[0] = False
    d.take_sentence("Heute gehe ich noch spazieren", True, 6.2, sentence_end=__import__("time").monotonic() - 6.2, number=3)
    f.pump()
    assert f.pg.inner_text(".gehoert") == "«Heute gehe ich noch spazieren»" and "6,2 Sekunden" in f.pg.inner_text(".p-sprechen") and "148\u00a0MB" in f.pg.inner_text(".rat")
    assert not f.sieht("footer .k.voll")  # zuerst die Antwort, eine Sache nach der anderen
    f.click(".rat .k:not(.voll)")  # So lassen
    assert not f.sieht(".rat") and p.handles_slow_model()
    f.click("footer .k.voll")
    f.click(".p-stimme .k")
    d.warte(0)
    f.pg.wait_for_timeout(150)
    f.pump()
    assert f.title() == "Haben Sie mich gehört?" and len(d.voice.said) == 1
    f.click(".p-stimme .k.voll")
    assert f.title() == "Das klappt alles" and f.pg.locator(".p-fertig .kreis.an").count() == 3 and not d.introduction.is_running
    f.click(".p-fertig .wahl")
    assert d.introduction.step == "name" and f.pg.evaluate("document.documentElement.dataset.seite") == "start"  # von dort führt das Gespräch seine eigene Seite
    assert not f.fehler and not f.verworfen and not d.claude.auftraege


@pytest.mark.parametrize("breite, hoehe", [(400, 520), (880, 580)])
def test_alles_ist_zu_sehen_auch_im_kleinen_fenster_auf_englisch(fenster, breite, hoehe):
    f = fenster("en", hoert=True, breite=breite, hoehe=hoehe)
    p = f.d.first_try
    p.ready()
    for schritt in (*first_try.STEPS, first_try.DONE):
        p._go_to(schritt)
        f.pump()
        assert f.pg.evaluate("document.documentElement.scrollWidth<=innerWidth") and f.pg.inner_text("main").count("p.") == 0, schritt
        fuss = f.pg.locator("footer").bounding_box()
        assert fuss["y"] + fuss["height"] <= hoehe + 1, schritt
    f.click(".p-fertig .reihe:nth-child(2) .wort")
    assert p.step == "sprechen" and f.title() == "Hold this key and say a sentence"
    f.click(".dreier li:nth-child(3) button")  # jeder Schritt lässt sich jederzeit anklicken
    assert p.step == "stimme"
    f.click("footer .leise")  # Später: noch die letzte Seite, mit dem Satz über die Bilder
    assert p.step == "fertig"
    f.click("footer .k.voll")
    assert not p.is_running and f.pg.evaluate("document.documentElement.dataset.seite") == "start" and not f.fehler


def test_was_schiefgeht_oder_nicht_hierher_gehoert_steht_auf_der_seite(fenster, monkeypatch):
    f = fenster(hoert=True)
    d, p = f.d, f.d.first_try

    def kein_netz(*a, **kw): raise OSError("kein Netz")
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=kein_netz))
    p.ready()
    p._go_to("sprechen")
    d.take_sentence("Heute gehe ich noch spazieren", True, 6.2, sentence_end=time.monotonic() - 6.2, number=3)
    f.pump()
    f.click(".rat .k.voll")
    time.sleep(0.2)
    f.pump()
    assert "liess sich nicht laden" in f.pg.inner_text(".rat") and f.pg.inner_text(".rat .k.voll") == "Nochmals versuchen"  # vorher stand dieselbe Frage nochmals da, ohne ein Wort
    f.click(".rat .k:not(.voll)")
    p._go_to("stimme")
    d.take_sentence("Öffne Spotify", True, 1, sentence_end=time.monotonic() - 1, number=4)
    f.pump()
    assert f.pg.inner_text(".gehoert") == "«Öffne Spotify»" and "sobald Sie hier fertig sind" in f.pg.inner_text(".zeile") and not d.apps.auf
    p._go_to("sprechen")
    schluss = threading.Event()
    d.work = threading.Thread(target=schluss.wait, daemon=True)
    d.work.start()
    f.pump()
    assert f.title() == "Ich bin gerade an etwas dran" and "gilt dem" in f.pg.inner_text(".zeile")
    schluss.set()
    d.work.join(2)
    d.way = "abo"
    f.pump()
    f.pg.evaluate("nachricht({art:'einstellungen',werte:{'gehirn.vorausdenken':true}})")
    f.click("footer .leise")  # Später
    assert "Bilder Ihres Bildschirms an Anthropic" in f.pg.inner_text(".wohin") and f.pg.is_checked(".wohin input") and not p.owes_picture_note
    f.pg.click(".wohin label")
    f.pg.wait_for_timeout(100)
    assert any('"gehirn.vorausdenken"' in z and "false" in z for z in f.raus) and not f.fehler and not f.verworfen


def test_sperrt_windows_das_mikrofon_nennt_die_startseite_den_weg(browser):  # noqa: F811
    pg = seite(browser)
    pg.evaluate("nachricht({art:'lage',zustand:'ruht',mikrofon:'fehlt',gesperrt:true})")
    assert pg.inner_text("h1") == "Windows lässt mich nicht ans Mikrofon" and pg.is_visible(".pille input")
    pg.click("text=Einstellung öffnen")
    assert pg.raus[-1] == {"art": "tu", "was": "erstprobe", "tat": "einstellung", "wert": ""} and not pg.fehler


def test_die_startseite_nennt_die_falsche_zeile_und_die_einstellungen_haben_den_knopf(browser):  # noqa: F811
    pg = seite(browser)
    pg.evaluate("nachricht({art:'lage',zustand:'ruht',mikrofon:'name',hinweis:'einstellungen.toml, Zeile 31: Diese Zeile lässt sich nicht lesen. Bis das stimmt, gilt false.',datei:'einstellungen.toml'})")
    assert "Zeile 31" in pg.inner_text(".sagt") and pg.is_visible(".pille input")
    pg.click("text=einstellungen.toml öffnen")
    assert pg.raus[-1] == {"art": "tu", "was": "datei"}
    pg.evaluate("nachricht({art:'ansicht',seite:'einstellungen',rubrik:'zuhoeren'})")
    pg.click('button:has-text("Prüfen")')
    pg.wait_for_timeout(200)
    assert {"art": "tu", "was": "erstprobe", "tat": "neu", "wert": ""} in pg.raus and pg.evaluate("document.documentElement.dataset.seite") == "erstprobe" and not pg.fehler
