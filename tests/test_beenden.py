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
from morph.app import app  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.brain import tool_service  # noqa: E402
from morph.desktop import uia  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.brain.api_brain import SYSTEM  # noqa: E402
from morph.safety.gatekeeper import FORBIDDEN, check  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402

K = configuration.read()


@pytest.mark.parametrize("satz,wie", [
    ("Dirigent beenden", "dirigent"), ("Dirigent, beenden.", "dirigent"), ("Beende dich", "dirigent"), ("Beende dich selbst!", "dirigent"),
    ("Morph, beende dich", "dirigent"), ("Morph, Dirigent beenden", "dirigent"), ("Beende den Dirigenten", "dirigent"),
    ("Schalte dich aus", "dirigent"), ("Hey Morph, beende dich.", "dirigent"),
    ("Alles beenden", "alles"), ("Morph, alles beenden!", "alles"), ("Beende alles", "alles"),
    ("Beende Paint", None), ("beenden", None), ("Beende die Präsentation", None), ("Alles klar", None),
    ("Dirigent, öffne Spotify", None), ("Kannst du dich beenden und dann Spotify öffnen", None), ("Alles beenden in Word", None)])
def test_weiche_beenden(satz, wie):
    assert understanding.quit_in(satz) == wie
    b = understanding.understand(satz, lambda n: n == "paint")
    assert (b.kind == "beenden") == (wie is not None) and (b.parts == (wie,) if wie else True)


def test_beende_paint_bleibt_schliessen():
    assert understanding.understand("Beende Paint", lambda n: n == "paint").kind == "schliessen"


class Mund:
    def __init__(self):
        self.said, self.speaking, self.sounding, self.still_gerufen = [], threading.Event(), threading.Event(), 0
    def say(self, t): self.said.append(t)
    def silence(self): self.still_gerufen += 1


class Buehne(at.Buehne):
    def __init__(self, haengt=False):
        super().__init__()
        self.zu, self.haengt = False, haengt
    def end(self):
        if self.haengt:
            time.sleep(60)
        self.zu = True


def dirigent(modus="morph"):
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.config = configuration.read()
    d.config["ohr"]["modus"] = modus
    d.log, d.way, d.stage, d.voice = EventLog(None), "abo", Buehne(), Mund()
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.work, d.stop = N(listening=threading.Event(), close=lambda: d.reihe.append("ohr")), None, threading.Event()
    d.apps, d.hands, d.circles = N(find=lambda n: None), N(find_window=lambda n: None), N(has_any=lambda: False)
    d.figure = Figure(d.stage.send, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open)
    d.reihe, d.codes = [], []
    d.ways = {"api": N(), "abo": N(close=lambda: d.reihe.append("claude"))}
    d._swarm_leader = N(close=lambda: d.reihe.append("helfer"))
    d._exit = d.codes.append
    d.auftraege = []
    d.run_task = lambda text, command=None, marking=None: d.auftraege.append(text)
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
    d._handle_sentence(satz, taste)
    if antwort:
        assert d.voice.said == ["Nur mich, oder alles?"] and not getattr(d, "_ended", False)
        d.everyday.voice_done()
        d._handle_sentence(antwort, taste)
    assert beendet(d) == [code]
    assert d.voice.said[-1] == "Ich beende mich." and len(d.voice.said) == (2 if antwort else 1) and time.monotonic() - t >= 1.0  # eine Sekunde Ansage
    assert d.stop.is_set() and d.reihe == ["helfer", "claude", "ohr"] and d.stage.zu and d.voice.still_gerufen
    assert d.auftraege == [] and any(z["ereignis"] == "beendet" for z in d.log.lines)


def test_beenden_auch_waehrend_auftrag_und_karte():
    d = dirigent()
    d.work = threading.Thread(target=lambda: d.stop.wait(5))
    d.work.start()
    d.approval_card = N(open=True)
    d._handle_sentence("Beende dich", True)
    assert d.stop.is_set() and d.codes == []  # woran er war, hält gleich an, und dann fragt er
    d.approval_card.open = False
    d._handle_sentence("Nur dich", True)
    assert beendet(d) == [10] and not d.work.is_alive()


def warte_auf_nichts(d, s=0.4):
    time.sleep(s)
    return d.codes == [] and not getattr(d, "_ended", False)


def test_keine_antwort_heisst_nichts_beenden(monkeypatch):
    from program_parts import replace_in_main
    replace_in_main(monkeypatch, "END_QUESTION_S", 0.3)
    d = dirigent()
    d._handle_sentence("Shut yourself down", True)
    assert warte_auf_nichts(d)
    for satz in ("Ja", "Nur dich"):  # jetzt gilt es etwas anderem
        d._handle_sentence(satz, True)
    assert warte_auf_nichts(d)
    d._handle_sentence("Beende dich", True)  # und er fragt wieder, statt es für die zweite Bitte zu halten
    assert d.voice.said[-1] == "Nur mich, oder alles?" and warte_auf_nichts(d)


@pytest.mark.parametrize("satz", ["Nein", "Doch nicht", "Nothing", "Never mind", "Bleib da", "Weder noch"])
def test_und_ein_nein_auch(satz):
    d = dirigent()
    d._handle_sentence("Shut yourself down", True)
    d._handle_sentence(satz, True)
    assert d.voice.said[-1] == "Gut, ich bleibe." and warte_auf_nichts(d)
    d._handle_sentence("Ja", True)
    assert warte_auf_nichts(d)


def test_ein_neuer_auftrag_ist_keine_antwort():
    d = dirigent()
    d.tools = N(_away=None, stop=d.stop, has_model=lambda *a: False, board_is_there=lambda: False, has_drawing=lambda n: False)
    d._handle_sentence("Beende dich", True)
    assert d.everyday.offer[1].on_answer(None, "Öffne alles in Word", True) is False and warte_auf_nichts(d)


@pytest.mark.parametrize("satz", ["Alles", "Morph, alles", "Everything", "Beides"])
def test_alles_beenden_braucht_weiter_die_taste(satz):
    """Die Antwort ohne Taste könnte aus einem Video kommen: Dann endet nichts, und mit der Taste gilt sie."""
    d = dirigent()
    d._handle_sentence("Morph, beende dich", False)
    d.everyday.voice_done()
    d._handle_sentence(satz, False)
    assert "Soll ich alles beenden" in d.voice.said[-1] and warte_auf_nichts(d)
    d._handle_sentence("Ja", True)
    assert beendet(d) == [11]


@pytest.mark.parametrize("satz, eigen", [("Nur mich, oder alles?", False), ("Nur mich, oder alles", True), ("Nur dich", True), ("Alles", True), ("You", False), ("Thank you", False), ("Alles klar", True)])
def test_seine_eigene_frage_ist_keine_antwort(satz, eigen):
    d = dirigent()
    d._handle_sentence("Morph, beende dich", False)
    d.everyday.voice_done()
    d._handle_sentence(satz, False, own=eigen)
    assert warte_auf_nichts(d)


def test_im_modus_immer_antwortet_nicht_das_zimmer(monkeypatch):
    import morph.tasks.everyday as am
    monkeypatch.setattr(am, "QUESTION_S", 0.05)
    d = dirigent("immer")
    d._handle_sentence("Morph, beende dich", False)
    d.everyday.voice_done()
    time.sleep(0.1)
    d.is_busy = lambda: True
    d._handle_sentence("Nur dich", False)
    assert warte_auf_nichts(d)


NUR = ["Nur dich", "Dich", "Just you", "Only you", "Just yourself", "Ja, nur dich", "Nicht alles, nur dich", "Not everything", "Just shut yourself down", "Das erste", "The first one", "Nur Morph", "Nur mich", "Only you, not the app", "Nein, nur dich", "Ja", "Yes", "Egal"]
ALLES = ["Alles", "Everything", "Ja, alles", "Both", "Beides", "All of it", "Die App auch", "The app too", "Mach alles aus", "Nein, alles", "Not just you, everything", "Nicht nur dich", "Das zweite", "Komplett", "The whole thing", "Shut everything down"]
NICHTS = ["Nein", "Nichts", "No", "Gar nichts", "Doch nicht", "Cancel", "Vergiss es", "Lass es", "Stay", "Neither", "Weder noch", "Keins von beiden", "Nein danke"]
KEINE = ["Nur mich, oder alles?", "Just me, or everything?", "Alles klar", "All right", "Alles gut", "Öffne alles in Word", "Schreib Lea, dass alles gut ist", "Was heisst das?", "Close everything in Chrome", "Thank you for watching", ""]


@pytest.mark.parametrize("satz, soll", [*((s, "dirigent") for s in NUR), *((s, "alles") for s in ALLES), *((s, "nichts") for s in NICHTS), *((s, "") for s in KEINE)])
def test_die_antwort_in_vielen_varianten(satz, soll):
    assert understanding.quit_answer(satz) == soll


@pytest.mark.parametrize("satz", ["Nur Sie", "Sie allein", "Nur Morph", "Just Morph", "Morph"])
def test_nur_sie_und_sein_name_meinen_nur_ihn(satz):
    """Er siezt und heisst Morph. "Nur Morph" ist sonst der feste Satz fürs Weckwort: Solange die Frage offen ist, gilt er ihr."""
    d = dirigent()
    d._handle_sentence("Shut yourself down", True)
    d._handle_sentence(satz, True)
    assert beendet(d) == [10] and d.auftraege == [] and d.config["ohr"]["modus"] != "immer"


@pytest.mark.parametrize("satz, soll", [("Nur Juno", "dirigent"), ("Beenden Sie alles", "alles"), ("Machen Sie alles aus", "alles"), ("Nur Paula", ""), ("Juno und die App", ""), ("Machen Sie Word auf", ""), ("Sie meinte das anders", "")])
def test_mit_eigenem_namen(satz, soll):
    assert understanding.quit_answer(satz, ("juno",)) == soll


def test_die_app_fragt_nicht_nach(monkeypatch):
    """Ein Klick auf "Beenden" im Menü der App sagt schon, was gemeint ist."""
    d = dirigent()
    monkeypatch.setattr(sys, "stdin", iter([app.QUIT + "\n"]))
    d.read_console()
    assert beendet(d) == [10]


def test_beenden_haengt_nie():
    from morph.core import shutdown
    d = dirigent()
    d.stage = Buehne(haengt=True)
    alt, shutdown.END_DEADLINE_S = shutdown.END_DEADLINE_S, 1.5
    try:
        d._handle_sentence("Dirigent beenden", True)
        d._handle_sentence("Nur dich", True)
        assert beendet(d, 4) == [10]
    finally:
        shutdown.END_DEADLINE_S = alt


@pytest.mark.parametrize("satz,taste,eigen,spricht,modus", [
    ("Beende dich", False, False, False, "morph"),          # ohne Taste und ohne Morph: nicht an ihn gerichtet
    ("Dirigent beenden", False, True, False, "morph"),      # seine eigene Stimme (Claude sagt den Befehl vor)
    ("Morph, beende dich", False, False, True, "morph"),   # während er spricht, ohne Taste
    ("Beende dich", False, False, False, "immer"),           # Modus immer ohne Morph: vielleicht ein Video
    ("Alles beenden", False, True, False, "immer")])
def test_beenden_nie_aus_eigener_stimme_oder_fremdem_ton(satz, taste, eigen, spricht, modus):
    d = dirigent(modus)
    if spricht:
        d.voice.speaking.set()
    d._handle_sentence(satz, taste, own=eigen)
    time.sleep(0.2)
    assert d.codes == [] and not d.stop.is_set() and not getattr(d, "_ended", False)
    assert d.auftraege == []  # und auch kein Auftrag an Claude


def test_mit_taste_gilt_es_auch_waehrend_er_spricht():
    d = dirigent()
    d.voice.speaking.set()
    d._handle_sentence("Dirigent beenden", True)
    d._handle_sentence("Nur dich", True)
    assert beendet(d) == [10]


def test_nach_weckwort_allein_gilt_der_naechste_satz():
    d = dirigent()
    d._handle_sentence("Morph", False)
    d._handle_sentence("Beende dich", False)
    d.everyday.voice_done()
    d._handle_sentence("Nur dich", False)
    assert beendet(d) == [10]


def test_claude_hat_kein_werkzeug_dafuer():
    namen = {w["name"] for w in tool_list.OWN_TOOLS} | {t["name"] for t in tool_service.tool_descriptions()}
    assert not any(w in n for n in namen for w in ("beend", "ausschalt", "exit", "quit", "stopp", "neustart"))
    einstellung = next(w for w in tool_list.OWN_TOOLS if w["name"] == "einstellung")
    assert set(einstellung["input_schema"]["properties"]["wert"]["enum"]) == {"opus", "sonnet", "haiku", "abo", "api", "lokal", "privat",
                                                                            configuration.SECOND_ACCOUNT, *tool_list.FIXED_SETTINGS, *tool_list.NAMING}
    assert not any(w in s.lower() for s in tool_list.FIXED_SETTINGS for w in ("beend", "stopp", "neustart"))
    assert "Sich selbst beenden Sie nie über Fenster oder Menüs" in SYSTEM and "Das Programm fragt ihn dann" in SYSTEM  # auslösen darf er die Frage (test_ohne_festen_satz.py), beenden nie


# -- App -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("code,wie", [(10, "dirigent"), (11, "alles"), (0, None), (1, None), (-15, None), (None, None)])
def test_app_kennt_gewolltes_ende(code, wie):
    assert app.ending_for(code) == wie


def test_app_codes_gleich_wie_im_dirigenten():
    from morph.core import exit_codes
    assert (app.EXIT_MORPH, app.EXIT_ALL) == (exit_codes.EXIT_MORPH, exit_codes.EXIT_ALL)
    assert understanding.quit_in(app.QUIT) == "dirigent"


def test_app_bittet_zuerst_und_startet_nicht_neu():
    quelle = inspect.getsource(app.main)
    aus = quelle[quelle.index("def stop("):quelle.index("def restart(")]
    assert aus.index("QUIT") < aus.index("child.terminate()")  # zuerst sauber bitten, dann erst abschiessen
    ende = quelle[quelle.index("def _on_exit"):quelle.index("def _set_state")]
    assert "ending_for(code)" in ende and "next_step(" in ende
    assert ende.index('if step == "app_zu"') < ende.index('if step == "einrichten"') < ende.index("QTimer.singleShot(2000, self.start)")
    einrichten = ende[ende.index('if step == "einrichten"'):ende.index('if step == "aus"')]
    assert "self.set_up" in einrichten and "self.start" not in einrichten  # Code 12: Dialog, nie ein Neustart
    assert '"DIRIGENT_APP_PID"' in quelle


# -- Pförtner: das Menü der App ist für Claude gesperrt --------------------------------------------------------------------
@pytest.fixture
def app_fenster(monkeypatch):
    monkeypatch.setattr(uia.w, "user32", N(WindowFromPoint=lambda p: 77, GetForegroundWindow=lambda: 77), raising=False)
    monkeypatch.setattr(uia.w, "root", lambda h: h)
    monkeypatch.setattr(uia, "pid_of", lambda h: 4242)
    monkeypatch.setattr(uia, "APP_PIDS", {4242})
    monkeypatch.setattr(uia, "OWN_HWNDS", set())
    monkeypatch.setattr(uia, "OWN_PIDS", set())
    # So sähe Windows das Menü der App ohne die Sperre: ein Menüeintrag "Beenden" von python.exe
    eintrag = N(ProcessId=4242, Name="Beenden", ControlTypeName="MenuItemControl", Element=N(CurrentIsPassword=False),
                GetParentControl=lambda: None)
    monkeypatch.setattr(uia, "_auto", lambda: N(ControlFromPoint=lambda x, y: eintrag, GetFocusedControl=lambda: eintrag))
    monkeypatch.setattr(uia.w, "process_of", lambda h: "python.exe")
    monkeypatch.setattr(uia.w, "process_of_pid", lambda pid: "python.exe")
    monkeypatch.setattr(uia.w, "title_of", lambda h: "")


def test_app_menue_gesperrt(app_fenster):
    for lage in (uia.target_at(10, 10), uia.target_in_focus(), uia.front_target()):
        assert lage == uia.APP
        assert check("left_click", {}, lage, K.rules).kind == FORBIDDEN
        assert check("type", {"text": "Dirigent beenden"}, lage, K.rules).kind == FORBIDDEN


def test_eigenes_weckwort_aus_den_einstellungen():
    """Kein festes Weckwort im Code: Mit weckwoerter = ["computer"] gelten "Computer, beende dich" und "Nur noch auf Computer",
    das Weckwort der Vorlage nicht."""
    d = dirigent()
    d.config["ohr"]["weckwoerter"] = ["computer"]
    d._handle_sentence("Morph, öffne Spotify", False)
    time.sleep(0.1)
    assert d.codes == [] and d.auftraege == []  # nicht an ihn gerichtet
    b = understanding.understand("Nur noch auf Computer", lambda n: False, ["computer"])
    assert b.kind == "ohr" and understanding.understand("Nur noch auf Deutsch", lambda n: False, ["computer"]).kind == "frei"
    d._handle_sentence("Computer, beende dich", False)
    d._handle_sentence("Computer, nur dich", False)
    assert beendet(d) == [10] and d.auftraege == []
