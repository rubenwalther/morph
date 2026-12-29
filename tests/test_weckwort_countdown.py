"""[freigabe] countdown_nur_mit_taste: Den Countdown (Opus, Helfer des Schwarms) gibt es nur für Aufträge mit gehaltener
Sprechtaste oder getippt. Über das Weckwort gilt die wartende Karte: Das Weckwort kann auch ein Video sagen ("..., lösch die
Datei"), und nach 3 s ohne Abbruch wäre es sonst ausgeführt. Vorgabe an; nur ein ausdrückliches false schaltet es ab."""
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
from morph.common import configuration  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.brain.api_brain import TaskResult  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

OPUS = "claude-opus-5-5"


class Mund:
    def __init__(self):
        self.said, self.speaking, self.sounding = [], threading.Event(), threading.Event()
    def say(self, t): self.said.append(t)
    def silence(self): self.speaking.clear()


def dirigent(einstellung="fehlt", modus=None):
    """Ein Dirigent ohne Windows; der Auftrag klickt mit Opus auf "Senden" (der Pförtner fragt dort)."""
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.config = configuration.read()
    d.config.values["freigabe"] = {k: v for k, v in d.config["freigabe"].items() if k != "countdown_nur_mit_taste"}
    if einstellung != "fehlt":
        d.config["freigabe"]["countdown_nur_mit_taste"] = einstellung
    d.config["ohr"]["modus"] = modus or d.config["ohr"].get("modus", "")
    d.config["ohr"]["weckwoerter"] = ["dirigent"]
    d.log, d.way, d.ways, d.stage, d.voice = EventLog(None), "api", {}, at.Buehne(), Mund()
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.work, d.stop = N(listening=threading.Event()), None, threading.Event()
    d.apps, d.hands, d.circles = N(find=lambda n: None), N(find_window=lambda n: None), N(has_any=lambda: False)
    d.figure = Figure(d.stage.send, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open)
    d.karten = at.Freigabe(True)
    d.tools = Toolbox(at.Haende(), at.Augen(), d.stage, d.voice, d.karten, d.config.rules, d.log, d.stop)
    d.tools.card_policy.from_chat = lambda: d.chat.task_from_chat  # as the main program connects it
    d.tools.new_image()
    d.tools.card_policy.model_and_way = lambda: (OPUS, "api")
    d.tools.card_policy.always_wait = d.only_card  # wie im Hauptprogramm
    d.hand, d._own_window_away, d.report_screen = at.Haende(), lambda: None, lambda: None
    d.talk_key = N(is_stuck=False, since=None)
    d._sentence_lock = threading.Lock()

    def auftrag(text, marking=None):
        w = d.tools
        w.new_task()
        p = w.view.to_screen(100, 100)
        w.hands.unter[p] = Target("chrome.exe", "Gmail", "Senden", "button")
        w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
        return TaskResult("fertig", "Erledigt.")
    d.brain = N(run_task=auftrag)
    return d


def sage(d, text, mit_taste):
    d.take_sentence(text, mit_taste)
    assert d.work is not None
    d.work.join(5)
    assert not d.work.is_alive()
    return len(d.karten.fragen), len(d.karten.countdowns)


@pytest.mark.parametrize("einstellung", ["fehlt", True, "false", "nein", 0, None])
def test_weckwort_heisst_karte_ausser_ausdruecklich_false(einstellung):
    """Ein Video sagt "Dirigent, lösch ...": wartende Karte statt 3 s Countdown. Jeder Wert ausser false lässt es an."""
    d = dirigent(einstellung)
    assert sage(d, "Dirigent, schick die Mail", False) == (1, 0)


def test_mit_taste_oder_getippt_bleibt_der_countdown():
    d = dirigent()
    assert sage(d, "Schick die Mail", True) == (0, 1)  # Sprechtaste gehalten, auch: im Fenster getippt (konsole)


def test_ausdruecklich_false_wie_bisher():
    d = dirigent(False)
    assert sage(d, "Dirigent, schick die Mail", False) == (0, 1)


def test_nach_dem_weckwort_allein_gilt_der_naechste_satz_als_weckwort():
    """ "Dirigent" allein, dann innert 8 s der Auftrag: kam ohne Taste, also Karte."""
    d = dirigent()
    d.take_sentence("Dirigent", False)
    assert sage(d, "Schick die Mail", False) == (1, 0)


def test_ein_satz_waehrend_des_auftrags_aendert_nichts():
    """Gemerkt wird beim Start des Auftrags, nicht beim letzten Satz: Ein Satz mit Taste, während der Auftrag läuft,
    schaltet für den laufenden Auftrag den Countdown nicht frei."""
    d = dirigent()
    gestartet, weiter = threading.Event(), threading.Event()
    alt = d.brain.run_task

    def langsam(text, marking=None):
        gestartet.set()
        weiter.wait(5)
        return alt(text, marking)
    d.brain = N(run_task=langsam)
    d.take_sentence("Dirigent, schick die Mail", False)
    assert gestartet.wait(5)
    d.take_sentence("Und noch etwas", True)  # vorgemerkt; hier zählt nur der laufende Auftrag
    d.everyday.stopped()
    weiter.set()
    d.work.join(5)
    assert (len(d.karten.fragen), len(d.karten.countdowns)) == (1, 0)


def test_hoer_immer_zu_bleibt_karte_auch_mit_false():
    d = dirigent(False, modus="immer")
    assert sage(d, "Schick die Mail bitte", False) == (1, 0)


@pytest.mark.parametrize("einstellung,mit_taste,soll", [("fehlt", False, "karte"), ("fehlt", True, "countdown"),
                                                        (False, False, "countdown"), (True, False, "karte")])
def test_schwarm_helfer_ebenso(einstellung, mit_taste, soll):
    d = dirigent(einstellung)
    d.approval_card, d.hand = at.Freigabe(True), at.Haende()
    d._task_with_key, d._last_seen = mit_taste, time.monotonic()  # der Nutzer ist da (sonst wartet die Karte immer: tests/test_befunde_ac.py)
    assert d._ask_for_helper("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt") is True
    assert (len(d.approval_card.fragen), len(d.approval_card.countdowns)) == ((1, 0) if soll == "karte" else (0, 1))


def test_konfig_nur_false_schaltet_ab():
    f = configuration.countdown_needs_key
    assert f({}) is True and f({"freigabe": {}}) is True and f({"freigabe": {"countdown_nur_mit_taste": True}}) is True
    assert f({"freigabe": {"countdown_nur_mit_taste": "false"}}) is True and f({"freigabe": "kaputt"}) is True
    assert f({"freigabe": {"countdown_nur_mit_taste": False}}) is False
