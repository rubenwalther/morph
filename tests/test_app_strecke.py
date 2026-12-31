"""Die App von vorn bis hinten: app.main() mit einer Attrappe von Qt (qt_attrappe.py), der echten Seite in einem echten Browser und einem Hauptprogramm als Kindprozess (app_kind.py).
Geprüft wird die Naht: Was man anklickt, kommt an, steht in der Datei und als eine Antwort auf der Seite; was er tut, steht auf der Startseite. Ohne Browser übersprungen."""
import json
import os
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qt_attrappe  # noqa: E402
from morph.app import app  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import configuration, naming, texts  # noqa: E402
from test_app_seiten import browser  # noqa: E402,F401

HIER = Path(__file__).resolve().parent
BILDER = os.environ.get("BELEGE")  # ein Ordner: Dann legt der Test dort Bilder ab


@pytest.fixture
def strecke(tmp_path, monkeypatch):
    """spiele(browser, tut): startet die App, tut(z) spielt den Nutzer, danach geht alles zu."""
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((configuration.ROOT / n).read_text(encoding="utf-8"), encoding="utf-8")
    configuration.save_value(tmp_path / "einstellungen.toml", "ohr", "sprache", "de")  # öffentlich beginnt er auf Englisch
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    monkeypatch.setenv("STRECKE", str(tmp_path))
    monkeypatch.setattr(app, "app_icon", lambda farbe=None: None)
    monkeypatch.setattr(app, "write_ico", lambda ziel: ziel)
    monkeypatch.setattr(stage, "crash_trace", lambda name: None)
    monkeypatch.setattr(app, "child_command", lambda debug: [sys.executable, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", str(HIER / "app_kind.py")])
    skripte = []
    monkeypatch.setattr(app, "powershell", lambda skript, zeitgrenze=30: skripte.append(skript) or N(stdout="False", stderr="", returncode=1 if "verboten" in str(strecke_.get("autostart")) else 0))
    monkeypatch.setattr(app, "launcher", lambda: "uvw")
    strecke_ = {}
    baue = app.app_window.build_window

    def spiele(browser_, tut, sprache="de"):
        texts.set_language(sprache)
        s = qt_attrappe.lade(monkeypatch, browser_)
        s.skripte, s.dazu, s.folder = skripte, strecke_, tmp_path

        def mitbauen(vermittler, *a, **k):
            s.steuert = vermittler
            return baue(vermittler, *a, **k)
        monkeypatch.setattr(app.app_window, "build_window", mitbauen)

        def spiel(s):
            try:
                tut(s)
            finally:
                s.zu = False
                s.tray.menue.click("Alles beenden" if "Alles beenden" in s.tray.menue.visible() else "Quit everything")
        s.spiel = spiel
        assert app.main([]) == 0
        naming.apply({})
        return s
    return spiele


def seite(s):
    return s.fenster.pg if s.fenster is not None else None


def datei(s): return tomllib.loads((s.folder / "einstellungen.toml").read_text(encoding="utf-8"))
def steht(s, js, sek=20.0): return s.laufe(lambda: bool(seite(s).evaluate(js)), sek)
def titel(s): return seite(s).inner_text("h1")


def bild(s, name):
    if BILDER:
        seite(s).wait_for_timeout(400)
        seite(s).screenshot(path=str(Path(BILDER) / f"v91c-app_{name}.png"))


def auf(s):
    """Er ist bereit, und das Fenster ging von selbst auf."""
    assert s.laufe(lambda: s.fenster is not None and s.fenster.pg is not None, 60), s.meldungen
    assert steht(s, "document.querySelector('h1')?.textContent==='Ich höre zu'"), titel(s)


def test_startseite_auftrag_anhalten_nochmals(browser, strecke):  # noqa: F811
    def tut(s):
        assert s.fenster is None  # beim Start lädt nichts, was den Start bremst
        auf(s)
        pg = seite(s)
        bild(s, "1_start")
        pg.fill(".pille input", "Vergleiche die Preise")
        pg.keyboard.press("Enter")
        assert steht(s, "document.querySelector('.tat .k')?.textContent==='Anhalten'") and titel(s) == "Vergleiche die Preise"
        assert steht(s, "document.querySelector('.satz p').textContent==='Ich vergleiche die Preise'")
        bild(s, "2_arbeitet")
        assert steht(s, "document.querySelector('.letztes .text')?.textContent==='Vergleiche die Preise'") and steht(s, "document.querySelector('h1').textContent==='Ich höre zu'")
        pg.fill(".pille input", "Suche lange nach Flügen")
        pg.keyboard.press("Enter")
        assert steht(s, "document.querySelector('.tat .k')?.textContent==='Anhalten'")
        pg.click(".tat .k")
        assert steht(s, "document.querySelector('h1').textContent==='Angehalten'") and steht(s, "APP.state.recent[0]?.wie==='angehalten'")
        pg.fill(".pille input", "Mach das kaputt")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.state.recent[0]?.wie==='fehler'"), print(pg.evaluate("JSON.stringify([APP.state.recent[0],APP.state.status,APP.state.log.slice(-6).map(z=>z.text)])"))
        assert steht(s, "document.querySelector('h1').textContent==='Das ging nicht'")
        bild(s, "3_fehler")
        pg.click(".letztes")
        s.laufe(s=0.3)
        assert pg.evaluate("[...document.querySelectorAll('.liste li b')].map(e=>e.textContent)") == ["Mach das kaputt", "Suche lange nach Flügen", "Vergleiche die Preise"]
        bild(s, "4_zuletzt")
        pg.click(".liste li:nth-child(3) .rund")  # nochmals
        assert steht(s, "APP.state.recent.length===4&&APP.state.recent[0].text==='Vergleiche die Preise'") and pg.fehler == []
        protokoll = "".join(p.read_text(encoding="utf-8") for p in s.folder.rglob("protokoll-*.jsonl"))
        assert "Vergleiche" not in protokoll and "Flügen" not in protokoll  # der Text steht nur im Speicher
        assert "Vergleiche" not in "".join(p.read_text(encoding="utf-8", errors="replace") for p in s.folder.rglob("*.json"))
    strecke(browser, tut)


def test_einstellungen_gelten_und_stehen_in_der_datei(browser, strecke):  # noqa: F811
    def tut(s):
        auf(s)
        pg = seite(s)
        pg.click("#kopf .rund")
        assert steht(s, "APP.state.values['mund.stimme']&&APP.state.choices['mund.stimme']?.length")
        s.laufe(s=0.5)
        assert s.fenster.pg.evaluate("innerWidth") == 940  # breit genug für zwei Spalten
        gesetzt = lambda: [json.loads(z[4:]) for z in pg.zeilen if z.startswith('APP:{"art":"setze"')]  # noqa: E731
        for rubrik in ("name", "stimme", "zuhoeren", "aussehen", "darf", "denken", "schirme", "versuche"):
            pg.click(f"[data-r={rubrik}]")
            s.laufe(s=0.2)
            assert pg.evaluate("[...document.querySelectorAll('.unbekannt')].filter(e=>e.offsetParent).length") == 0, rubrik  # der Kern kennt alles, was die Seite zeigt
            bild(s, f"5_{rubrik}")
        pg.click("[data-r=aussehen]")
        pg.click(".bild.hell")
        assert steht(s, "!APP.state.pending['buehne.aussehen']&&document.documentElement.dataset.tafel==='hell'") and datei(s)["buehne"]["aussehen"] == "hell"
        pg.check("input[value='1.3']")
        assert steht(s, "!APP.state.pending['buehne.schrift']") and datei(s)["buehne"]["schrift"] == 1.3
        pg.check("input[value='1.5']")
        assert steht(s, "!APP.state.pending['buehne.figur']") and datei(s)["buehne"]["figur"] == 1.5
        s.laufe(s=0.3)
        bild(s, "6_hell_und_gross")
        pg.check(".segment >> nth=0 >> input[value='1']")
        pg.click("[data-r=zuhoeren]")
        pg.click("text=Nur auf die Taste")
        assert steht(s, "!APP.state.pending['ohr.hoert']&&APP.state.status.mikrofon==='taste'") and datei(s)["ohr"]["immer_zuhoeren"] is False
        pg.click("[data-r=denken]")
        pg.click("input[value='claude-opus-5-6']")
        assert steht(s, "!APP.state.pending['gehirn.modell']") and datei(s)["gehirn"]["modell"] == "claude-opus-5-6"
        pg.click("[data-r=name]")
        pg.fill(".reihe input >> nth=0", "Max")
        pg.keyboard.press("Enter")
        assert steht(s, "document.querySelector('#meldung').textContent.includes('Nochmals eingeben')") and pg.input_value(".reihe input >> nth=0") != "Max"
        bild(s, "7_name_abgelehnt")
        pg.fill(".reihe input >> nth=0", "Max")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.state.confirmed.name==='Max'") and datei(s)["ohr"]["name"] == "Max"
        pg.check("input[value='en']")
        assert steht(s, "document.querySelector('.inhalt h1')?.textContent==='Names and form of address'&&!APP.state.pending.sprache") and datei(s)["ohr"]["sprache"] == "en"
        assert s.laufe(lambda: "Settings" in s.tray.menue.visible(), 5), s.tray.menue.visible()  # auch das Menü spricht jetzt Englisch
        assert pg.evaluate("Object.values(APP.state.pending).every(n=>n===0)") and len(gesetzt()) == 9 and pg.fehler == []  # jede bekam genau eine Antwort
    strecke(browser, tut)


def test_mit_der_stimme_umgestellt_steht_es_auch_auf_der_seite(browser, strecke):  # noqa: F811
    def tut(s):
        auf(s)
        pg = seite(s)
        pg.evaluate("APP.show('protokoll')")
        s.laufe(s=0.3)
        pg.fill(".voll .pille input", "Mach die Tafel hell")
        pg.keyboard.press("Enter")
        assert steht(s, "document.documentElement.dataset.tafel==='hell'") and s.laufe(lambda: "(getippt)" in pg.inner_text(".zeilen") or "Jetzt hell" in pg.inner_text(".zeilen"), 5)
        pg.fill(".voll .pille input", "Grössere Schrift")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.state.values['buehne.schrift']===1.15")
        pg.click("text=Kopieren")
        s.laufe(s=0.3)
        assert "Jetzt hell." in s.app.ablage[0] and "Kopiert" in pg.inner_text("#meldung")
        bild(s, "8_protokoll")
        pg.fill(".suche input", "bereit")
        s.laufe(s=0.2)
        assert pg.locator(".zeilen li").count() == 1
        assert pg.evaluate("APP.state.log[0].text").startswith("--- Start")  # die Zeilen von vor dem Fenster sind auch da
    strecke(browser, tut)


def test_ausschalten_einschalten_und_ohne_ihn_umstellen(browser, strecke):  # noqa: F811
    def tut(s):
        auf(s)
        pg = seite(s)
        pg.fill(".pille input", "Vergleiche die Preise")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.state.recent.length===1")
        s.tray.menue.click("Ausschalten")
        assert steht(s, "document.querySelector('h1').textContent==='Ich bin aus'") and pg.evaluate("APP.state.recent.length") == 0
        bild(s, "9_aus")
        pg.evaluate("APP.show('einstellungen','aussehen')")
        pg.click(".bild.klassisch")
        assert steht(s, "!APP.state.pending['buehne.aussehen']") and datei(s)["buehne"]["aussehen"] == "klassisch"
        pg.evaluate("APP.show('einstellungen','schirme')")
        pg.click(".schalter")
        assert s.laufe(lambda: any("Startup" in x and "CreateShortcut" in x for x in s.skripte) and pg.evaluate("!APP.state.pending['app.autostart']"), 5) and pg.evaluate("APP.state.values['app.autostart']") is True
        s.dazu["autostart"] = "verboten"
        pg.click(".schalter")
        assert steht(s, "document.querySelector('#meldung').textContent.includes('Windows liess das nicht zu')") and pg.evaluate("APP.state.values['app.autostart']") is True
        pg.evaluate("APP.show('start')")
        pg.click(".tat .k")
        assert steht(s, "['Ich höre zu','Ich bin bereit'].includes(document.querySelector('h1').textContent)", 60) and pg.fehler == []
    strecke(browser, tut)


def test_wer_es_schloss_sieht_es_nicht_von_selbst_wieder_und_pruef_dich_laedt_es_verborgen(browser, strecke, monkeypatch, tmp_path):  # noqa: F811
    (tmp_path / "Dirigent").mkdir()
    (tmp_path / "Dirigent" / "app.json").write_text('{"fenster": false}', encoding="utf-8")
    monkeypatch.setenv("PROBE", "1")

    def tut(s):
        assert s.laufe(lambda: s.fenster is not None and s.fenster.pg is not None, 60)  # geladen, weil "Prüf dich" fragt
        assert steht(s, "APP.state.log.some(z=>z.text.startsWith('PROBE')&&z.text.includes(\"'ok': True\"))"), seite(s).evaluate("APP.state.log.map(z=>z.text)")
        s.laufe(s=2.0)
        w = s.fenster.eltern
        assert "'liegt': True, 'vorn': True" in next(z["text"] for z in s.steuert.lines if z["text"].startswith("PROBE"))  # einen Augenblick stand es da
        assert not w.open and w.idle_timer.isActive()  # und ist wieder zu, und bald gibt die Seite ihren Speicher frei
        s.tray.activated.emit(3)
        assert w.open and not w.idle_timer.isActive()
        w.close()
        assert not w.open and json.loads((tmp_path / "Dirigent" / "app.json").read_text(encoding="utf-8"))["fenster"] is False
        w._unload()
        assert w.page.stand == 2 and not s.steuert.is_ready
        s.tray.activated.emit(3)
        assert w.open and s.laufe(lambda: s.steuert.is_ready, 20) and w.page.stand == 0 and steht(s, "document.querySelector('h1').textContent==='Ich höre zu'")
    strecke(browser, tut)


def test_ohne_qt_webengine_bleibt_das_ganze_menue(strecke, monkeypatch):
    def tut(s):
        monkeypatch.setitem(sys.modules, "PySide6.QtWebEngineCore", None)  # fehlt: ImportError
        menue = s.tray.menue
        assert "Modell" not in menue.visible() and "Fenster öffnen" in menue.visible() and len(menue.visible()) <= 13
        s.tray.activated.emit(3)
        assert s.fenster is None and any("Mein Fenster geht nicht auf" in m for m in s.meldungen) and menue.auf == 1
        assert {"Modell", "Weg", "Eintippen …", "Mit Windows starten", "Protokoll zeigen"} <= set(menue.visible()) and "Fenster öffnen" not in menue.visible()
        menue.click("Protokoll zeigen")
        assert s.dialog["offen"] == texts.T("kon.app.titel") and "geht nicht auf" in s.dialog["details"]
    strecke(None, tut)


def test_eine_seite_die_nicht_antwortet_oder_abstuerzt_wird_aufgegeben(strecke, monkeypatch):
    from morph.app import app_window
    monkeypatch.setattr(app_window, "LOAD_TIMEOUT_S", 0.3)

    def tut(s):
        s.tray.activated.emit(3)
        assert s.fenster.geladen == 1 and s.laufe(lambda: "Modell" in s.tray.menue.visible(), 5) and any("geht nicht auf" in m for m in s.meldungen)
    strecke(None, tut)

    def stuerzt(s):
        s.tray.activated.emit(3)
        s.fenster.blatt.renderProcessTerminated.emit(1, -9)
        assert s.laufe(lambda: s.fenster.geladen == 2, 5) and not {"Modell", "Model"} & set(s.tray.menue.visible())
        s.fenster.blatt.renderProcessTerminated.emit(1, -9)
        assert {"Modell", "Model"} & set(s.tray.menue.visible())  # öffentlich spricht er ab Werk englisch
    monkeypatch.setattr(app_window, "LOAD_TIMEOUT_S", 30)
    strecke(None, stuerzt)
