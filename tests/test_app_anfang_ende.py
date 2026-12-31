"""Die App ohne Browser, mit der Attrappe von Qt (qt_attrappe.py): wie sie zugeht, was nach einem Absturz am Fenster geschieht, was ohne Fenster noch geht, und dass ein Hauptprogramm,
das ihre Nachrichten nicht kennt, keine davon für einen Satz hält. Qt fehlt unter Linux: Wo es auf Qt oder Windows ankommt, tut die Attrappe, was deren Anleitung sagt."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qt_attrappe  # noqa: E402
from morph.app import app, app_link  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import configuration, naming, texts  # noqa: E402

BAUM = Path(__file__).resolve().parent.parent
# Ein Hauptprogramm, das bereit ist, alles aufschreibt, was es hört, und sich auf Bitte beendet. MELDET: Es kennt die Nachrichten des Fensters und meldet sich
KERN = """import sys, time
time.sleep({warte})
{meldet}
print('Bereit.', flush=True)
for z in sys.stdin:
    open({hoert!r}, 'a', encoding='utf-8').write(z)
    if z.strip() == 'Dirigent beenden': sys.exit(10)
    if z.strip() == 'stopp': sys.exit(11)  # spielt "Alles beenden"
"""
MELDET = "import os; ruf = '[app ' + os.environ['DIRIGENT_APP_LEITUNG'] + '] '\nprint(ruf + 'lage {\"zustand\":\"ruht\",\"mikrofon\":\"name\"}', flush=True)"


@pytest.fixture
def spiele(tmp_path, monkeypatch):
    """spiele(tut, meldet): app.main() von Anfang bis Ende. tut(s) spielt den Nutzer; s.w ist das Fenster (None: nie gebaut), s.steuert der Vermittler, s.gehoert() was das Hauptprogramm hörte."""
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((configuration.ROOT / n).read_text(encoding="utf-8"), encoding="utf-8")
    configuration.save_value(tmp_path / "einstellungen.toml", "ohr", "sprache", "de")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    monkeypatch.setattr(stage, "crash_trace", lambda name: None)
    monkeypatch.setattr(app, "app_icon", lambda farbe=None: None)
    monkeypatch.setattr(app, "powershell", lambda skript, zeitgrenze=30: N(stdout="True", stderr="", returncode=0))
    monkeypatch.setattr(app, "SURVIVED_MS", 100)
    monkeypatch.setattr(app, "INTRODUCTION_MS", 300)
    baue, hoert = app.app_window.build_window, tmp_path / "hoert.txt"

    def spiele(tut, meldet=MELDET, warte=0.0):
        texts.set_language("de")
        monkeypatch.setattr(app, "child_command", lambda debug: [sys.executable, "-c", KERN.format(meldet=meldet, warte=warte, hoert=str(hoert))])
        s = qt_attrappe.lade(monkeypatch, None)
        s.w = s.steuert = None
        s.gehoert = lambda: hoert.read_text(encoding="utf-8").splitlines() if hoert.exists() else []

        def mitbauen(vermittler, *a, **k):
            s.w = baue(vermittler, *a, **k)
            return s.w

        class Vermittler(app.app_window.Mediator):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                s.steuert = self
        with monkeypatch.context() as m:
            m.setattr(app.app_window, "build_window", mitbauen)
            m.setattr(app.app_window, "Mediator", Vermittler)

            def spiel(s):
                try:
                    tut(s)
                finally:
                    s.zu = False
                    s.tray.menue.click("Alles beenden")
            s.spiel = spiel
            try:
                assert app.main([]) == 0
            finally:
                naming.apply({})
        return s
    return spiele


@pytest.fixture
def merkt(tmp_path):
    """merkt(): was in app.json steht. merkt(fenster_laedt="laedt"): schreibt es."""
    datei = tmp_path / "Dirigent" / "app.json"

    def merkt(**werte):
        if werte:
            datei.parent.mkdir(exist_ok=True)
            datei.write_text(json.dumps(werte), encoding="utf-8")
        return json.loads(datei.read_text(encoding="utf-8")) if datei.exists() else {}
    return merkt


def bereit(s): return s.laufe(lambda: any(z["text"].startswith("Bereit") for z in s.steuert.lines), 10)


def geladen(s):
    """Die Seite ist da und meldet sich; was sie bekäme, steht in s.kam."""
    s.kam = []
    s.steuert.js = s.kam.append
    s.steuert.from_page('APP:{"art":"bereit"}')


# -- Wie sie zugeht ---------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wie", ["Beenden im Menü", "Alles beenden", "Windows fährt herunter"])
def test_beenden_heisst_nicht_dass_er_das_fenster_nicht_mehr_will(spiele, merkt, wie):
    """Qt schliesst beim Beenden zuerst jedes offene Fenster. Das galt als "geschlossen", und beim nächsten Start ging es nicht mehr von selbst auf. Lehnt das Fenster dabei ab,
    endet die App gar nicht, und ihr Symbol ist schon weg."""
    def tut(s):
        assert bereit(s)
        s.tray.activated.emit(3)
        assert s.w.isVisible()
        if wie == "Beenden im Menü":
            s.tray.menue.click("Alles beenden")
        elif wie == "Alles beenden":
            s.tray.menue.click("Anhalten (Notstopp)")
            s.laufe(lambda: s.zu, 10)
        else:
            s.app.windows_faehrt_herunter()
        assert s.zu and not s.w.isVisible()
    spiele(tut)
    assert merkt().get("fenster", True) is True


def test_wer_es_schliesst_sieht_es_nicht_von_selbst_wieder(spiele, merkt):
    def tut(s):
        s.tray.activated.emit(3)
        s.w.close()
        assert not s.w.isVisible() and not s.zu  # nur versteckt
    spiele(tut)
    assert merkt() == {"fenster": False}


# -- Das Fenster reisst die App mit ------------------------------------------------------------------------------------------------------------------------------
HART = """
import faulthandler, sys
from pathlib import Path
from types import SimpleNamespace as N
sys.path[:0] = [{tests!r}, {baum!r}]
import qt_attrappe
from morph.app import app; from morph.common import configuration
class M:
    setitem = staticmethod(lambda d, k, w: d.__setitem__(k, w))
configuration.ROOT = Path({ordner!r})
s = qt_attrappe.lade(M, None)
sys.modules["PySide6.QtWebEngineWidgets"].QWebEngineView.load = lambda self, url: faulthandler._sigsegv()
app.app_icon = lambda farbe=None: None
app.child_command = lambda debug: [sys.executable, "-c", {kern!r}]
app.powershell = lambda skript, zeitgrenze=30: N(stdout="False", stderr="", returncode=0)
da, zustand = [], app.state_from_line
app.state_from_line = lambda zeile: (da.append(1) if zeile.startswith("Bereit") else None, zustand(zeile))[1]
def spiel(s):
    s.laufe(lambda: da, 30)
    s.laufe(s=2.5)  # 1.5 s danach ginge es auf
s.spiel = spiel
app.main([])
print("LEBT", len(s.meldungen))
"""


def test_nimmt_das_fenster_die_app_mit_geht_es_beim_naechsten_start_nicht_von_selbst_auf(tmp_path, merkt):
    """Qt WebEngine läuft im Prozess der App. Reisst es ihn mit, ist alles weg, auch das Hauptprogramm, und jeder neue Start öffnete es 1.5 s nach "Bereit" wieder. Der Absturz ist gespielt."""
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((configuration.ROOT / n).read_text(encoding="utf-8"), encoding="utf-8")
    skript = HART.format(tests=str(BAUM / "tests"), baum=str(BAUM), ordner=str(tmp_path), kern=KERN.format(meldet=MELDET, warte=0, hoert=str(tmp_path / "hoert.txt")))

    def starte():
        r = subprocess.run([sys.executable, "-c", skript], capture_output=True, text=True, env={**os.environ, "DIRIGENT_DATEN": str(tmp_path)}, timeout=60)
        return r.returncode == 0, r.stdout.strip()
    assert starte() == (False, "") and merkt()["fenster_laedt"] == "laedt"
    spur = (tmp_path / "Dirigent" / "absturz_app.txt").read_text(encoding="utf-8")
    assert "most recent call first" in spur and "app_window.py" in spur  # wo es geschah
    assert starte() == (True, "LEBT 1")  # er sagt es
    assert starte() == (True, "LEBT 0")  # einmal genügt


def test_danach_geht_alles_ohne_fenster_und_ein_klick_versucht_es_nochmals(spiele, merkt):
    merkt(fenster_laedt="laedt")

    def ohne(s):
        assert bereit(s) and s.laufe(lambda: s.meldungen, 5)
        s.laufe(s=1.8)  # sonst ginge es jetzt auf
        assert s.w is None and len(s.meldungen) == 1 and "nicht mehr von selbst" in s.meldungen[0]
        da = s.tray.menue.visible()
        assert {"Modell", "Eintippen …", "Mit Windows starten", "Fenster öffnen"} <= set(da)
        assert s.laufe(lambda: next(a for a in s.tray.menue.eintraege if a.text == "Mit Windows starten").haken, 5)  # der Haken stimmt auch ohne Fenster
        s.tray.menue.click("Protokoll zeigen")
        assert s.w is None and "nicht mehr von selbst" in s.dialog["details"]
        s.tray.messageClicked.emit()  # wer die Meldung wegklickt, will nicht gleich den nächsten Absturz
        assert s.w is None and s.tray.menue.auf == 1
        s.tray.activated.emit(3)  # er will es selbst
        assert s.w.isVisible() and merkt()["fenster_laedt"] == "laedt"
        geladen(s)
        assert s.laufe(lambda: "fenster_laedt" not in merkt(), 5) and "Modell" not in s.tray.menue.visible()  # es lief eine Weile: alles wie immer
    spiele(ohne)
    assert "fenster_laedt" not in merkt()

    def wieder(s):
        assert s.laufe(lambda: s.w is not None and s.w.isVisible(), 10) and not s.meldungen
    spiele(wieder)


def test_auch_pruef_dich_und_der_erste_start_oeffnen_es_dann_nicht(spiele, merkt):
    merkt(fenster_laedt="gesagt")

    def tut(s):
        assert bereit(s) and s.laufe(lambda: any(z.startswith("[app] probe") for z in s.gehoert()), 5)
        s.laufe(s=0.3)
        assert s.w is None and s.meldungen == []
        assert next(app_link.parse_message(z) for z in s.gehoert() if z.startswith("[app] probe"))[1] == {"ok": False, "ms": 0, "grund": "beim letzten Mal ging die App dabei aus"}
    spiele(tut, MELDET + "\nprint(ruf + 'probe {}', flush=True)\nprint(ruf + 'einrichten {\"laeuft\":true,\"nachrichten\":[]}', flush=True)")


def test_wer_die_app_beendet_waehrend_es_laedt_ist_nicht_abgestuerzt(spiele, merkt, monkeypatch):
    monkeypatch.setattr(app, "SURVIVED_MS", 60_000)
    spiele(lambda s: (s.tray.activated.emit(3), s.tray.menue.click("Alles beenden")))
    assert "fenster_laedt" not in merkt()


# -- Ohne Fenster --------------------------------------------------------------------------------------------------------------------------------------------------
def ohne_qt(monkeypatch): monkeypatch.setitem(sys.modules, "PySide6.QtWebEngineCore", None)  # fehlt oder lädt nicht


def test_der_bericht_zeigt_ohne_fenster_was_herauskam(spiele, monkeypatch):
    """Der Kasten kam zuerst und zeigte das Protokoll von vorher; der Bericht dann nirgends."""
    monkeypatch.setattr(app, "report_command", lambda: [sys.executable, "-c", "print('Letzter Auftrag: 3 s')"])

    def tut(s):
        ohne_qt(monkeypatch)
        s.tray.activated.emit(3)
        s.tray.menue.click("Bericht (letzte 3 Aufträge)")
        assert "offen" not in s.dialog and s.laufe(lambda: "offen" in s.dialog, 10) and "Letzter Auftrag: 3 s" in s.dialog["details"]
    spiele(tut)


# -- Ein Hauptprogramm von früher --------------------------------------------------------------------------------------------------------------------------------------
def test_eine_fassung_von_frueher_bekommt_keine_nachricht_als_satz(spiele):
    """Zurück zur alten Fassung, und die neue App läuft noch: 0.9.0 kennt "[app] stand {}" nicht, hält es für getippt und schickt es samt Bildschirmfoto an Claude."""
    def tut(s):
        s.tray.activated.emit(3)
        geladen(s)
        assert bereit(s) and s.steuert.send_to_core("setze", {"id": "buehne.aussehen", "wert": "hell"})
        assert s.laufe(lambda: s.steuert.status["zustand"] == "fehler", 5) and "neu öffnen" in s.steuert.status["grund"] and any("passt nicht" in m for m in s.meldungen)
        assert s.steuert.send_to_core("stand", {}) is False
        s.tray.menue.click("Einstellungen")
        s.tray.menue.click("Neu starten")  # auch beim nächsten Mal
        assert s.laufe(lambda: s.steuert.status["zustand"] == "laedt", 5) and s.laufe(lambda: s.steuert.status["zustand"] == "fehler", 10)
    s = spiele(tut, meldet="")
    assert s.gehoert() and not [z for z in s.gehoert() if "[app]" in z]


def test_was_man_vor_seiner_ersten_nachricht_klickt_kommt_an(spiele):
    def tut(s):
        s.tray.activated.emit(3)
        geladen(s)
        assert s.steuert.send_to_core("setze", {"id": "buehne.aussehen", "wert": "hell"}) and s.gehoert() == []
        assert bereit(s) and s.laufe(lambda: len(s.gehoert()) >= 2, 5)
        s.laufe(s=0.5)
        assert [app_link.parse_message(z)[0] for z in s.gehoert()] == ["stand", "setze"] and s.steuert.status["zustand"] == "ruht" and not s.meldungen
    spiele(tut, warte=0.5)


# -- Wo es liegt ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_ein_klick_zeigt_es_auf_einem_bildschirm_den_es_noch_gibt(spiele):
    """Es stand links und war zu, dann wurde der Bildschirm abgesteckt. Ein verstecktes Fenster schiebt Windows dabei nicht (vermutet)."""
    def tut(s):
        s.schirme = [(0, 0, 1920, 1040), (-1920, 0, 1920, 1040), (1920, 0, 2560, 1400)]
        s.tray.activated.emit(3)
        s.w.move(-1500, 200)
        s.w.close()
        s.tray.activated.emit(3)
        assert (s.w.x(), s.w.y()) == (-1500, 200)  # der Bildschirm ist da: Es bleibt, wo es war
        s.w.close()
        del s.schirme[1]
        s.mouse = (2500, 300)
        s.tray.activated.emit(3)
        assert s.w.is_reachable() and s.w.x() >= 1920  # dort, wo er gerade ist
        s.w.move(1900, 100)  # halb hinüber ist kein Grund
        s.w.close()
        s.tray.activated.emit(3)
        assert (s.w.x(), s.w.y()) == (1900, 100)
    spiele(tut)


def test_war_es_gross_und_dann_klein_kommt_es_wieder_gross(spiele):
    """showNormal hebt beides auf, minimiert und maximiert. Der Knopf in der Taskleiste macht es richtig, das Symbol daneben machte es klein."""
    def tut(s):
        s.tray.activated.emit(3)
        s.w.setWindowState(2)
        s.w.showMinimized()
        s.tray.activated.emit(3)
        assert s.w.isMaximized() and not s.w.isMinimized() and s.w.isVisible()
    spiele(tut)
