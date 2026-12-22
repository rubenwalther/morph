"""Sich selbst beenden. "Dirigent beenden" / "Beende dich" beendet den Dirigenten, die App bleibt;
"Alles beenden" schliesst auch die App. Feste Befehle ohne Modell; Claude kann sich nie selbst ausschalten."""
import inspect
import queue
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import app, konfig, mcp_dienst, uia, weiche, werkzeuge  # noqa: E402
from dirigent.figur import Figur  # noqa: E402
from dirigent.hirn import SYSTEM  # noqa: E402
from dirigent.pfoertner import VERBOTEN, pruefe  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

K = konfig.lies()


@pytest.mark.parametrize("satz,wie", [
    ("Dirigent beenden", "dirigent"), ("Dirigent, beenden.", "dirigent"), ("Beende dich", "dirigent"), ("Beende dich selbst!", "dirigent"),
    ("Morph, beende dich", "dirigent"), ("Morph, Dirigent beenden", "dirigent"), ("Beende den Dirigenten", "dirigent"),
    ("Schalte dich aus", "dirigent"), ("Hey Morph, beende dich.", "dirigent"),
    ("Alles beenden", "alles"), ("Morph, alles beenden!", "alles"), ("Beende alles", "alles"),
    ("Beende Paint", None), ("beenden", None), ("Beende die Präsentation", None), ("Alles klar", None),
    ("Dirigent, öffne Spotify", None), ("Kannst du dich beenden und dann Spotify öffnen", None), ("Alles beenden in Word", None)])
def test_weiche_beenden(satz, wie):
    assert weiche.beenden(satz) == wie
    b = weiche.verstehe(satz, lambda n: n == "paint")
    assert (b.art == "beenden") == (wie is not None) and (b.teile == (wie,) if wie else True)


def test_beende_paint_bleibt_schliessen():
    assert weiche.verstehe("Beende Paint", lambda n: n == "paint").art == "schliessen"


class Mund:
    def __init__(self):
        self.gesagt, self.spricht, self.toent, self.still_gerufen = [], threading.Event(), threading.Event(), 0
    def sage(self, t): self.gesagt.append(t)
    def still(self): self.still_gerufen += 1


class Buehne(at.Buehne):
    def __init__(self, haengt=False):
        super().__init__()
        self.zu, self.haengt = False, haengt
    def ende(self):
        if self.haengt:
            time.sleep(60)
        self.zu = True


def dirigent(modus="morph"):
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.k = konfig.lies()
    d.k["ohr"]["modus"] = modus
    d.protokoll, d.weg, d.buehne, d.mund = Protokoll(None), "abo", Buehne(), Mund()
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.arbeit, d.stopp = N(zuhoeren=threading.Event(), ende=lambda: d.reihe.append("ohr")), None, threading.Event()
    d.apps, d.haende, d.umkreise = N(finde=lambda n: None), N(finde_fenster=lambda n: None), N(hat=lambda: False)
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt, toent=d.mund.toent.is_set, karte=lambda: d.freigabe.offen)
    d.reihe, d.codes = [], []
    d.wege = {"api": N(), "abo": N(ende=lambda: d.reihe.append("claude"))}
    d._leiter = N(schliessen=lambda: d.reihe.append("helfer"))
    d._exit = d.codes.append
    d.auftraege = []
    d.auftrag = lambda text, befehl=None, markierung=None: d.auftraege.append(text)
    return d


def beendet(d, s=4.0):
    ende = time.monotonic() + s
    while not d.codes and time.monotonic() < ende:
        time.sleep(0.02)
    return d.codes


@pytest.mark.parametrize("satz,taste,code", [("Dirigent beenden", True, 10), ("Morph, beende dich", False, 10),
                                             ("Dirigent, beenden", False, 10), ("Alles beenden", True, 11)])
def test_beenden_raeumt_auf_und_endet(satz, taste, code):
    d = dirigent()
    t = time.monotonic()
    d._satz(satz, taste)
    assert beendet(d) == [code]
    assert d.mund.gesagt[0] == "Ich beende mich." and time.monotonic() - t >= 1.0  # eine Sekunde Ansage
    assert d.stopp.is_set() and d.reihe == ["helfer", "claude", "ohr"] and d.buehne.zu and d.mund.still_gerufen
    assert d.auftraege == [] and any(z["ereignis"] == "beendet" for z in d.protokoll.zeilen)


def test_beenden_auch_waehrend_auftrag_und_karte():
    d = dirigent()
    d.arbeit = threading.Thread(target=lambda: d.stopp.wait(5))
    d.arbeit.start()
    d.freigabe = N(offen=True)
    d._satz("Beende dich", True)
    assert beendet(d) == [10] and not d.arbeit.is_alive()


def test_beenden_haengt_nie():
    import dirigent.__main__ as hm
    d = dirigent()
    d.buehne = Buehne(haengt=True)
    alt, hm.BEENDEN_FRIST_S = hm.BEENDEN_FRIST_S, 1.5
    try:
        d._satz("Dirigent beenden", True)
        assert beendet(d, 4) == [10]
    finally:
        hm.BEENDEN_FRIST_S = alt


@pytest.mark.parametrize("satz,taste,eigen,spricht,modus", [
    ("Beende dich", False, False, False, "morph"),          # ohne Taste und ohne Morph: nicht an ihn gerichtet
    ("Dirigent beenden", False, True, False, "morph"),      # seine eigene Stimme (Claude sagt den Befehl vor)
    ("Morph, beende dich", False, False, True, "morph"),   # während er spricht, ohne Taste
    ("Beende dich", False, False, False, "immer"),           # Modus immer ohne Morph: vielleicht ein Video
    ("Alles beenden", False, True, False, "immer")])
def test_beenden_nie_aus_eigener_stimme_oder_fremdem_ton(satz, taste, eigen, spricht, modus):
    d = dirigent(modus)
    if spricht:
        d.mund.spricht.set()
    d._satz(satz, taste, eigen=eigen)
    time.sleep(0.2)
    assert d.codes == [] and not d.stopp.is_set() and not getattr(d, "_beendet", False)
    assert d.auftraege == []  # und auch kein Auftrag an Claude


def test_mit_taste_gilt_es_auch_waehrend_er_spricht():
    d = dirigent()
    d.mund.spricht.set()
    d._satz("Dirigent beenden", True)
    assert beendet(d) == [10]


def test_nach_weckwort_allein_gilt_der_naechste_satz():
    d = dirigent()
    d._satz("Morph", False)
    d._satz("Beende dich", False)
    assert beendet(d) == [10]


def test_claude_hat_kein_werkzeug_dafuer():
    namen = {w["name"] for w in werkzeuge.EIGENE} | {t["name"] for t in mcp_dienst.werkzeugliste()}
    assert not any(w in n for n in namen for w in ("beend", "ausschalt", "exit", "quit", "stopp", "neustart"))
    einstellung = next(w for w in werkzeuge.EIGENE if w["name"] == "einstellung")
    assert set(einstellung["input_schema"]["properties"]["wert"]["enum"]) == {"opus", "sonnet", "haiku", "abo", "api", "lokal", "privat",
                                                                            werkzeuge.ZWEITKONTO, *werkzeuge.UMSTELLEN}
    assert not any(w in s.lower() for s in werkzeuge.UMSTELLEN for w in ("beend", "stopp", "neustart"))
    assert "Sich selbst beenden oder ausschalten können Sie nicht" in SYSTEM


# -- App -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("code,wie", [(10, "dirigent"), (11, "alles"), (0, None), (1, None), (-15, None), (None, None)])
def test_app_kennt_gewolltes_ende(code, wie):
    assert app.beendet_wie(code) == wie


def test_app_codes_gleich_wie_im_dirigenten():
    from dirigent import __main__ as hm
    assert (app.EXIT_SELBST, app.EXIT_ALLES) == (hm.EXIT_SELBST, hm.EXIT_ALLES)
    assert weiche.beenden(app.BEENDEN) == "dirigent"


def test_app_bittet_zuerst_und_startet_nicht_neu():
    quelle = inspect.getsource(app.haupt)
    aus = quelle[quelle.index("def ausschalten"):quelle.index("def neu_starten")]
    assert aus.index("BEENDEN") < aus.index("kind.terminate()")  # zuerst sauber bitten, dann erst abschiessen
    ende = quelle[quelle.index("def _ende"):quelle.index("def _zustand")]
    assert "beendet_wie(code)" in ende and "nach_ende(code" in ende
    assert ende.index('if folge == "app_zu"') < ende.index('if folge == "einrichten"') < ende.index("QTimer.singleShot(2000, self.starten)")
    einrichten = ende[ende.index('if folge == "einrichten"'):ende.index('if folge == "aus"')]
    assert "self.starten" not in einrichten.replace("self.einrichten", "")  # Code 12: Dialog, nie ein Neustart
    assert '"DIRIGENT_APP_PID"' in quelle


# -- Pförtner: das Menü der App ist für Claude gesperrt --------------------------------------------------------------------
@pytest.fixture
def app_fenster(monkeypatch):
    monkeypatch.setattr(uia.w, "user32", N(WindowFromPoint=lambda p: 77, GetForegroundWindow=lambda: 77), raising=False)
    monkeypatch.setattr(uia.w, "wurzel", lambda h: h)
    monkeypatch.setattr(uia, "_pid", lambda h: 4242)
    monkeypatch.setattr(uia, "APP_PIDS", {4242})
    monkeypatch.setattr(uia, "EIGENE_HWNDS", set())
    monkeypatch.setattr(uia, "EIGENE_PIDS", set())
    # So sähe Windows das Menü der App ohne die Sperre: ein Menüeintrag "Beenden" von python.exe
    eintrag = N(ProcessId=4242, Name="Beenden", ControlTypeName="MenuItemControl", Element=N(CurrentIsPassword=False),
                GetParentControl=lambda: None)
    monkeypatch.setattr(uia, "_auto", lambda: N(ControlFromPoint=lambda x, y: eintrag, GetFocusedControl=lambda: eintrag))
    monkeypatch.setattr(uia.w, "prozess_von", lambda h: "python.exe")
    monkeypatch.setattr(uia.w, "prozess_von_pid", lambda pid: "python.exe")
    monkeypatch.setattr(uia.w, "titel_von", lambda h: "")


def test_app_menue_gesperrt(app_fenster):
    for lage in (uia.lage_bei(10, 10), uia.lage_fokus(), uia.lage_vorn()):
        assert lage == uia.APP
        assert pruefe("left_click", {}, lage, K.regeln).art == VERBOTEN
        assert pruefe("type", {"text": "Dirigent beenden"}, lage, K.regeln).art == VERBOTEN


def test_eigenes_weckwort_aus_den_einstellungen():
    """Kein festes Weckwort im Code: Mit weckwoerter = ["computer"] gelten "Computer, beende dich" und "Nur noch auf Computer",
    das Weckwort der Vorlage nicht."""
    d = dirigent()
    d.k["ohr"]["weckwoerter"] = ["computer"]
    d._satz("Morph, öffne Spotify", False)
    time.sleep(0.1)
    assert d.codes == [] and d.auftraege == []  # nicht an ihn gerichtet
    b = weiche.verstehe("Nur noch auf Computer", lambda n: False, ["computer"])
    assert b.art == "ohr" and weiche.verstehe("Nur noch auf Deutsch", lambda n: False, ["computer"]).art == "frei"
    d._satz("Computer, beende dich", False)
    assert beendet(d) == [10] and d.auftraege == []
