"""Die App von vorn bis hinten: app.haupt() mit einer Attrappe von Qt (qt_attrappe.py), der echten Seite in einem echten Browser und einem Hauptprogramm als Kindprozess (app_kind.py).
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
from dirigent import app, buehne, konfig, namen, texte  # noqa: E402
from test_app_seiten import browser  # noqa: E402,F401

HIER = Path(__file__).resolve().parent
BILDER = os.environ.get("BELEGE")  # ein Ordner: Dann legt der Test dort Bilder ab


@pytest.fixture
def strecke(tmp_path, monkeypatch):
    """spiele(browser, tut): startet die App, tut(z) spielt den Nutzer, danach geht alles zu."""
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((konfig.WURZEL / n).read_text(encoding="utf-8"), encoding="utf-8")
    konfig.merke(tmp_path / "einstellungen.toml", "ohr", "sprache", "de")  # öffentlich beginnt er auf Englisch
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    monkeypatch.setenv("STRECKE", str(tmp_path))
    monkeypatch.setattr(app, "symbol", lambda farbe=None: None)
    monkeypatch.setattr(app, "ico_schreiben", lambda ziel: ziel)
    monkeypatch.setattr(buehne, "absturzspur", lambda name: None)
    monkeypatch.setattr(app, "kind_befehl", lambda debug: [sys.executable, "-m", "pytest", "-q", "-s", "-p", "no:cacheprovider", str(HIER / "app_kind.py")])
    skripte = []
    monkeypatch.setattr(app, "powershell", lambda skript, zeitgrenze=30: skripte.append(skript) or N(stdout="False", stderr="", returncode=1 if "verboten" in str(strecke_.get("autostart")) else 0))
    monkeypatch.setattr(app, "starter", lambda: "uvw")
    strecke_ = {}
    baue = app.appfenster.baue

    def spiele(browser_, tut, sprache="de"):
        texte.setze(sprache)
        s = qt_attrappe.lade(monkeypatch, browser_)
        s.skripte, s.dazu, s.ordner = skripte, strecke_, tmp_path

        def mitbauen(vermittler, *a, **k):
            s.steuert = vermittler
            return baue(vermittler, *a, **k)
        monkeypatch.setattr(app.appfenster, "baue", mitbauen)

        def spiel(s):
            try:
                tut(s)
            finally:
                s.zu = False
                s.tray.menue.klick("Beenden" if "Beenden" in s.tray.menue.sichtbar() else "Quit")
        s.spiel = spiel
        assert app.haupt([]) == 0
        namen.anwenden({})
        return s
    return spiele


def seite(s):
    return s.fenster.pg if s.fenster is not None else None


def datei(s): return tomllib.loads((s.ordner / "einstellungen.toml").read_text(encoding="utf-8"))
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
        assert steht(s, "document.querySelector('h1').textContent==='Angehalten'") and steht(s, "APP.S.zuletzt[0]?.wie==='angehalten'")
        pg.fill(".pille input", "Mach das kaputt")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.S.zuletzt[0]?.wie==='fehler'"), print(pg.evaluate("JSON.stringify([APP.S.zuletzt[0],APP.S.lage,APP.S.protokoll.slice(-6).map(z=>z.text)])"))
        assert steht(s, "document.querySelector('h1').textContent==='Das ging nicht'")
        bild(s, "3_fehler")
        pg.click(".letztes")
        s.laufe(s=0.3)
        assert pg.evaluate("[...document.querySelectorAll('.liste li b')].map(e=>e.textContent)") == ["Mach das kaputt", "Suche lange nach Flügen", "Vergleiche die Preise"]
        bild(s, "4_zuletzt")
        pg.click(".liste li:nth-child(3) .rund")  # nochmals
        assert steht(s, "APP.S.zuletzt.length===4&&APP.S.zuletzt[0].text==='Vergleiche die Preise'") and pg.fehler == []
        protokoll = "".join(p.read_text(encoding="utf-8") for p in s.ordner.rglob("protokoll-*.jsonl"))
        assert "Vergleiche" not in protokoll and "Flügen" not in protokoll  # der Text steht nur im Speicher
        assert "Vergleiche" not in "".join(p.read_text(encoding="utf-8", errors="replace") for p in s.ordner.rglob("*.json"))
    strecke(browser, tut)


def test_einstellungen_gelten_und_stehen_in_der_datei(browser, strecke):  # noqa: F811
    def tut(s):
        auf(s)
        pg = seite(s)
        pg.click("#kopf .rund")
        assert steht(s, "APP.S.werte['mund.stimme']&&APP.S.wahl['mund.stimme']?.length")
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
        assert steht(s, "!APP.S.offen['buehne.aussehen']&&document.documentElement.dataset.tafel==='hell'") and datei(s)["buehne"]["aussehen"] == "hell"
        pg.check("input[value='1.3']")
        assert steht(s, "!APP.S.offen['buehne.schrift']") and datei(s)["buehne"]["schrift"] == 1.3
        pg.check("input[value='1.5']")
        assert steht(s, "!APP.S.offen['buehne.figur']") and datei(s)["buehne"]["figur"] == 1.5
        s.laufe(s=0.3)
        bild(s, "6_hell_und_gross")
        pg.check(".segment >> nth=0 >> input[value='1']")
        pg.click("[data-r=zuhoeren]")
        pg.click("text=Nur auf die Taste")
        assert steht(s, "!APP.S.offen['ohr.hoert']&&APP.S.lage.mikrofon==='taste'") and datei(s)["ohr"]["immer_zuhoeren"] is False
        pg.click("[data-r=denken]")
        pg.click("input[value='claude-opus-5-6']")
        assert steht(s, "!APP.S.offen['gehirn.modell']") and datei(s)["gehirn"]["modell"] == "claude-opus-5-6"
        pg.click("[data-r=name]")
        pg.fill(".reihe input >> nth=0", "Max")
        pg.keyboard.press("Enter")
        assert steht(s, "document.querySelector('#meldung').textContent.includes('Nochmals eingeben')") and pg.input_value(".reihe input >> nth=0") != "Max"
        bild(s, "7_name_abgelehnt")
        pg.fill(".reihe input >> nth=0", "Max")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.S.fest.name==='Max'") and datei(s)["ohr"]["name"] == "Max"
        pg.check("input[value='en']")
        assert steht(s, "document.querySelector('.inhalt h1')?.textContent==='Names and form of address'&&!APP.S.offen.sprache") and datei(s)["ohr"]["sprache"] == "en"
        assert s.laufe(lambda: "Settings" in s.tray.menue.sichtbar(), 5), s.tray.menue.sichtbar()  # auch das Menü spricht jetzt Englisch
        assert pg.evaluate("Object.values(APP.S.offen).every(n=>n===0)") and len(gesetzt()) == 9 and pg.fehler == []  # jede bekam genau eine Antwort
    strecke(browser, tut)


def test_mit_der_stimme_umgestellt_steht_es_auch_auf_der_seite(browser, strecke):  # noqa: F811
    def tut(s):
        auf(s)
        pg = seite(s)
        pg.evaluate("APP.zeige('protokoll')")
        s.laufe(s=0.3)
        pg.fill(".voll .pille input", "Mach die Tafel hell")
        pg.keyboard.press("Enter")
        assert steht(s, "document.documentElement.dataset.tafel==='hell'") and s.laufe(lambda: "(getippt)" in pg.inner_text(".zeilen") or "Jetzt hell" in pg.inner_text(".zeilen"), 5)
        pg.fill(".voll .pille input", "Grössere Schrift")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.S.werte['buehne.schrift']===1.15")
        pg.click("text=Kopieren")
        s.laufe(s=0.3)
        assert "Jetzt hell." in s.app.ablage[0] and "Kopiert" in pg.inner_text("#meldung")
        bild(s, "8_protokoll")
        pg.fill(".suche input", "bereit")
        s.laufe(s=0.2)
        assert pg.locator(".zeilen li").count() == 1
        assert pg.evaluate("APP.S.protokoll[0].text").startswith("--- Start")  # die Zeilen von vor dem Fenster sind auch da
    strecke(browser, tut)


def test_ausschalten_einschalten_und_ohne_ihn_umstellen(browser, strecke):  # noqa: F811
    def tut(s):
        auf(s)
        pg = seite(s)
        pg.fill(".pille input", "Vergleiche die Preise")
        pg.keyboard.press("Enter")
        assert steht(s, "APP.S.zuletzt.length===1")
        s.tray.menue.klick("Ausschalten")
        assert steht(s, "document.querySelector('h1').textContent==='Ich bin aus'") and pg.evaluate("APP.S.zuletzt.length") == 0
        bild(s, "9_aus")
        pg.evaluate("APP.zeige('einstellungen','aussehen')")
        pg.click(".bild.klassisch")
        assert steht(s, "!APP.S.offen['buehne.aussehen']") and datei(s)["buehne"]["aussehen"] == "klassisch"
        pg.evaluate("APP.zeige('einstellungen','schirme')")
        pg.click(".schalter")
        assert s.laufe(lambda: any("Startup" in x and "CreateShortcut" in x for x in s.skripte) and pg.evaluate("!APP.S.offen['app.autostart']"), 5) and pg.evaluate("APP.S.werte['app.autostart']") is True
        s.dazu["autostart"] = "verboten"
        pg.click(".schalter")
        assert steht(s, "document.querySelector('#meldung').textContent.includes('Windows liess das nicht zu')") and pg.evaluate("APP.S.werte['app.autostart']") is True
        pg.evaluate("APP.zeige('start')")
        pg.click(".tat .k")
        assert steht(s, "['Ich höre zu','Ich bin bereit'].includes(document.querySelector('h1').textContent)", 60) and pg.fehler == []
    strecke(browser, tut)


def test_wer_es_schloss_sieht_es_nicht_von_selbst_wieder_und_pruef_dich_laedt_es_verborgen(browser, strecke, monkeypatch, tmp_path):  # noqa: F811
    (tmp_path / "Dirigent").mkdir()
    (tmp_path / "Dirigent" / "app.json").write_text('{"fenster": false}', encoding="utf-8")
    monkeypatch.setenv("PROBE", "1")

    def tut(s):
        assert s.laufe(lambda: s.fenster is not None and s.fenster.pg is not None, 60)  # geladen, weil "Prüf dich" fragt
        assert steht(s, "APP.S.protokoll.some(z=>z.text.startsWith('PROBE')&&z.text.includes(\"'ok': True\"))"), seite(s).evaluate("APP.S.protokoll.map(z=>z.text)")
        s.laufe(s=2.0)
        w = s.fenster.eltern
        assert "'liegt': True, 'vorn': True" in next(z["text"] for z in s.steuert.zeilen if z["text"].startswith("PROBE"))  # einen Augenblick stand es da
        assert not w.offen and w.ruhe.isActive()  # und ist wieder zu, und bald gibt die Seite ihren Speicher frei
        s.tray.activated.emit(3)
        assert w.offen and not w.ruhe.isActive()
        w.close()
        assert not w.offen and json.loads((tmp_path / "Dirigent" / "app.json").read_text(encoding="utf-8"))["fenster"] is False
        w._schlafe()
        assert w.blatt.stand == 2 and not s.steuert.bereit
        s.tray.activated.emit(3)
        assert w.offen and s.laufe(lambda: s.steuert.bereit, 20) and w.blatt.stand == 0 and steht(s, "document.querySelector('h1').textContent==='Ich höre zu'")
    strecke(browser, tut)


def test_ohne_qt_webengine_bleibt_das_ganze_menue(strecke, monkeypatch):
    def tut(s):
        monkeypatch.setitem(sys.modules, "PySide6.QtWebEngineCore", None)  # fehlt: ImportError
        menue = s.tray.menue
        assert "Modell" not in menue.sichtbar() and "Fenster öffnen" in menue.sichtbar() and len(menue.sichtbar()) <= 13
        s.tray.activated.emit(3)
        assert s.fenster is None and any("Mein Fenster geht nicht auf" in m for m in s.meldungen) and menue.auf == 1
        assert {"Modell", "Weg", "Eintippen …", "Mit Windows starten", "Protokoll zeigen"} <= set(menue.sichtbar()) and "Fenster öffnen" not in menue.sichtbar()
        menue.klick("Protokoll zeigen")
        assert s.dialog["offen"] == texte.T("kon.app.titel") and "geht nicht auf" in s.dialog["details"]
    strecke(None, tut)


def test_eine_seite_die_nicht_antwortet_oder_abstuerzt_wird_aufgegeben(strecke, monkeypatch):
    from dirigent import appfenster
    monkeypatch.setattr(appfenster, "LADEN_S", 0.3)

    def tut(s):
        s.tray.activated.emit(3)
        assert s.fenster.geladen == 1 and s.laufe(lambda: "Modell" in s.tray.menue.sichtbar(), 5) and any("geht nicht auf" in m for m in s.meldungen)
    strecke(None, tut)

    def stuerzt(s):
        s.tray.activated.emit(3)
        s.fenster.blatt.renderProcessTerminated.emit(1, -9)
        assert s.laufe(lambda: s.fenster.geladen == 2, 5) and not {"Modell", "Model"} & set(s.tray.menue.sichtbar())
        s.fenster.blatt.renderProcessTerminated.emit(1, -9)
        assert {"Modell", "Model"} & set(s.tray.menue.sichtbar())  # öffentlich spricht er ab Werk englisch
    monkeypatch.setattr(appfenster, "LADEN_S", 30)
    strecke(None, stuerzt)
