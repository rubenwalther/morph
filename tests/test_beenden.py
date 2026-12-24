"""Sich selbst beenden. "Dirigent beenden" / "Beende dich" beendet den Dirigenten, die App bleibt;
"Alles beenden" schliesst auch die App. Feste Befehle ohne Modell; Claude kann sich nie selbst ausschalten.
Seit dem Test mit einem Kollegen (23.12.2026) fragt er bei "Shut yourself down" kurz "Nur mich, oder alles?", und ohne Antwort endet nichts."""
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


@pytest.mark.parametrize("satz,taste,antwort,code", [("Dirigent beenden", True, "Nur dich", 10), ("Morph, beende dich", False, "Nur dich", 10), ("Shut yourself down", True, "Just you", 10), ("Shut yourself down", True, "Everything", 11),
                                                     ("Mach dich aus", True, "Alles bitte", 11), ("Beende dich", True, "Ja", 10), ("Beende dich", True, "Beende dich", 10), ("Beende dich", True, "Alles beenden", 11),
                                                     ("Dirigent, beenden", False, "Morph, nur dich", 10), ("Alles beenden", True, "", 11)])
def test_beenden_raeumt_auf_und_endet(satz, taste, antwort, code):
    d = dirigent()
    t = time.monotonic()
    d._satz(satz, taste)
    if antwort:
        assert d.mund.gesagt == ["Nur mich, oder alles?"] and not getattr(d, "_beendet", False)
        d.alltag.stimme_fertig()
        d._satz(antwort, taste)
    assert beendet(d) == [code]
    assert d.mund.gesagt[-1] == "Ich beende mich." and len(d.mund.gesagt) == (2 if antwort else 1) and time.monotonic() - t >= 1.0  # eine Sekunde Ansage
    assert d.stopp.is_set() and d.reihe == ["helfer", "claude", "ohr"] and d.buehne.zu and d.mund.still_gerufen
    assert d.auftraege == [] and any(z["ereignis"] == "beendet" for z in d.protokoll.zeilen)


def test_beenden_auch_waehrend_auftrag_und_karte():
    d = dirigent()
    d.arbeit = threading.Thread(target=lambda: d.stopp.wait(5))
    d.arbeit.start()
    d.freigabe = N(offen=True)
    d._satz("Beende dich", True)
    assert d.stopp.is_set() and d.codes == []  # woran er war, hält gleich an, und dann fragt er
    d.freigabe.offen = False
    d._satz("Nur dich", True)
    assert beendet(d) == [10] and not d.arbeit.is_alive()


def warte_auf_nichts(d, s=0.4):
    time.sleep(s)
    return d.codes == [] and not getattr(d, "_beendet", False)


def test_keine_antwort_heisst_nichts_beenden(monkeypatch):
    import dirigent.__main__ as hm
    monkeypatch.setattr(hm, "BEENDEN_FRAGE_S", 0.3)
    d = dirigent()
    d._satz("Shut yourself down", True)
    assert warte_auf_nichts(d)
    for satz in ("Ja", "Nur dich"):  # jetzt gilt es etwas anderem
        d._satz(satz, True)
    assert warte_auf_nichts(d)
    d._satz("Beende dich", True)  # und er fragt wieder, statt es für die zweite Bitte zu halten
    assert d.mund.gesagt[-1] == "Nur mich, oder alles?" and warte_auf_nichts(d)


@pytest.mark.parametrize("satz", ["Nein", "Doch nicht", "Nothing", "Never mind", "Bleib da", "Weder noch"])
def test_und_ein_nein_auch(satz):
    d = dirigent()
    d._satz("Shut yourself down", True)
    d._satz(satz, True)
    assert d.mund.gesagt[-1] == "Gut, ich bleibe." and warte_auf_nichts(d)
    d._satz("Ja", True)
    assert warte_auf_nichts(d)


def test_ein_neuer_auftrag_ist_keine_antwort():
    d = dirigent()
    d.werkzeuge = N(_fort=None, stopp=d.stopp, modell_da=lambda *a: False, tafel_steht=lambda: False, zeichnung_da=lambda n: False)
    d._satz("Beende dich", True)
    assert d.alltag.angebot[1].hoert(None, "Öffne alles in Word", True) is False and warte_auf_nichts(d)


@pytest.mark.parametrize("satz", ["Alles", "Morph, alles", "Everything", "Beides"])
def test_alles_beenden_braucht_weiter_die_taste(satz):
    """Die Antwort ohne Taste könnte aus einem Video kommen: Dann endet nichts, und mit der Taste gilt sie."""
    d = dirigent()
    d._satz("Morph, beende dich", False)
    d.alltag.stimme_fertig()
    d._satz(satz, False)
    assert "Soll ich alles beenden" in d.mund.gesagt[-1] and warte_auf_nichts(d)
    d._satz("Ja", True)
    assert beendet(d) == [11]


@pytest.mark.parametrize("satz, eigen", [("Nur mich, oder alles?", False), ("Nur mich, oder alles", True), ("Nur dich", True), ("Alles", True), ("You", False), ("Thank you", False), ("Alles klar", True)])
def test_seine_eigene_frage_ist_keine_antwort(satz, eigen):
    d = dirigent()
    d._satz("Morph, beende dich", False)
    d.alltag.stimme_fertig()
    d._satz(satz, False, eigen=eigen)
    assert warte_auf_nichts(d)


def test_im_modus_immer_antwortet_nicht_das_zimmer(monkeypatch):
    import dirigent.alltag as am
    monkeypatch.setattr(am, "FRAGE_S", 0.05)
    d = dirigent("immer")
    d._satz("Morph, beende dich", False)
    d.alltag.stimme_fertig()
    time.sleep(0.1)
    d.beschaeftigt = lambda: True
    d._satz("Nur dich", False)
    assert warte_auf_nichts(d)


NUR = ["Nur dich", "Dich", "Just you", "Only you", "Just yourself", "Ja, nur dich", "Nicht alles, nur dich", "Not everything", "Just shut yourself down", "Das erste", "The first one", "Nur Morph", "Nur mich", "Only you, not the app", "Nein, nur dich", "Ja", "Yes", "Egal"]
ALLES = ["Alles", "Everything", "Ja, alles", "Both", "Beides", "All of it", "Die App auch", "The app too", "Mach alles aus", "Nein, alles", "Not just you, everything", "Nicht nur dich", "Das zweite", "Komplett", "The whole thing", "Shut everything down"]
NICHTS = ["Nein", "Nichts", "No", "Gar nichts", "Doch nicht", "Cancel", "Vergiss es", "Lass es", "Stay", "Neither", "Weder noch", "Keins von beiden", "Nein danke"]
KEINE = ["Nur mich, oder alles?", "Just me, or everything?", "Alles klar", "All right", "Alles gut", "Öffne alles in Word", "Schreib Lea, dass alles gut ist", "Was heisst das?", "Close everything in Chrome", "Thank you for watching", ""]


@pytest.mark.parametrize("satz, soll", [*((s, "dirigent") for s in NUR), *((s, "alles") for s in ALLES), *((s, "nichts") for s in NICHTS), *((s, "") for s in KEINE)])
def test_die_antwort_in_vielen_varianten(satz, soll):
    assert weiche.beenden_antwort(satz) == soll


@pytest.mark.parametrize("satz", ["Nur Sie", "Sie allein", "Nur Morph", "Just Morph", "Morph"])
def test_nur_sie_und_sein_name_meinen_nur_ihn(satz):
    """Er siezt und heisst Morph. "Nur Morph" ist sonst der feste Satz fürs Weckwort: Solange die Frage offen ist, gilt er ihr."""
    d = dirigent()
    d._satz("Shut yourself down", True)
    d._satz(satz, True)
    assert beendet(d) == [10] and d.auftraege == [] and d.k["ohr"]["modus"] != "immer"


@pytest.mark.parametrize("satz, soll", [("Nur Juno", "dirigent"), ("Beenden Sie alles", "alles"), ("Machen Sie alles aus", "alles"), ("Nur Paula", ""), ("Juno und die App", ""), ("Machen Sie Word auf", ""), ("Sie meinte das anders", "")])
def test_mit_eigenem_namen(satz, soll):
    assert weiche.beenden_antwort(satz, ("juno",)) == soll


def test_die_app_fragt_nicht_nach(monkeypatch):
    """Ein Klick auf "Beenden" im Menü der App sagt schon, was gemeint ist."""
    d = dirigent()
    monkeypatch.setattr(sys, "stdin", iter([app.BEENDEN + "\n"]))
    d.konsole()
    assert beendet(d) == [10]


def test_beenden_haengt_nie():
    import dirigent.__main__ as hm
    d = dirigent()
    d.buehne = Buehne(haengt=True)
    alt, hm.BEENDEN_FRIST_S = hm.BEENDEN_FRIST_S, 1.5
    try:
        d._satz("Dirigent beenden", True)
        d._satz("Nur dich", True)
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
    d._satz("Nur dich", True)
    assert beendet(d) == [10]


def test_nach_weckwort_allein_gilt_der_naechste_satz():
    d = dirigent()
    d._satz("Morph", False)
    d._satz("Beende dich", False)
    d.alltag.stimme_fertig()
    d._satz("Nur dich", False)
    assert beendet(d) == [10]


def test_claude_hat_kein_werkzeug_dafuer():
    namen = {w["name"] for w in werkzeuge.EIGENE} | {t["name"] for t in mcp_dienst.werkzeugliste()}
    assert not any(w in n for n in namen for w in ("beend", "ausschalt", "exit", "quit", "stopp", "neustart"))
    einstellung = next(w for w in werkzeuge.EIGENE if w["name"] == "einstellung")
    assert set(einstellung["input_schema"]["properties"]["wert"]["enum"]) == {"opus", "sonnet", "haiku", "abo", "api", "lokal", "privat",
                                                                            werkzeuge.ZWEITKONTO, *werkzeuge.UMSTELLEN, *werkzeuge.NENNEN}
    assert not any(w in s.lower() for s in werkzeuge.UMSTELLEN for w in ("beend", "stopp", "neustart"))
    assert "Sich selbst beenden Sie nie über Fenster oder Menüs" in SYSTEM and "Das Programm fragt ihn dann" in SYSTEM  # auslösen darf er die Frage (test_ohne_festen_satz.py), beenden nie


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
    d._satz("Computer, nur dich", False)
    assert beendet(d) == [10] and d.auftraege == []
