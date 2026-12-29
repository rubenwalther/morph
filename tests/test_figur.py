"""Zustand der Figur. Eine Regel in morph/overlay/figure.py, Uhr ersetzt."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.brain.api_brain import TaskResult  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import main_class_sources  # noqa: E402


class Uhr:
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def weiter(self, s): self.t += s


class Lage:
    """Was gerade wirklich ist; jede Quelle ein Schalter."""
    def __init__(self): self.key = self.auftrag = self.toent = self.karte = self.preparing = False


def bau():
    b, u, lage = at.Buehne(), Uhr(), Lage()
    f = Figure(b.send, key=lambda: lage.key, task=lambda: lage.auftrag, sounding=lambda: lage.toent,
              card=lambda: lage.karte, preparing=lambda: lage.preparing, clock=u)
    return f, b, u, lage


def gesendet(b):
    return [p["zustand"] for p in b.post if p["art"] == "zustand"]


def test_weckwort_allein_hoert_acht_sekunden_dann_ruht():
    f, b, u, _ = bau()
    f.check()
    f.awake()
    assert f.check() == "listening"
    u.weiter(7.9)
    assert f.check() == "listening"
    u.weiter(0.2)
    assert f.check() == "idle" and gesendet(b) == ["idle", "listening", "idle"]


def test_sprechtaste_nur_solange_gehalten():
    f, b, u, lage = bau()
    lage.key = True
    assert f.check() == "listening"
    lage.key = False
    assert f.check() == "idle"


def test_ganzer_auftrag_mit_karte_und_stimme():
    f, b, u, lage = bau()
    f.check()
    lage.auftrag = True
    assert f.check() == "thinking"
    lage.karte = True
    assert f.check() == "confirm"
    lage.karte = False
    assert f.check() == "thinking"  # nach der Karte wieder "denkt", solange der Auftrag läuft
    lage.auftrag, lage.preparing = False, True  # Auftrag fertig, die Stimme wird vorbereitet (Chirp übers Netz)
    assert f.check() == "thinking"
    lage.toent = True
    assert f.check() == "speaking"
    lage.toent = lage.preparing = False
    assert f.check() == "idle"
    assert gesendet(b) == ["idle", "thinking", "confirm", "thinking", "speaking", "idle"]


def test_nie_spricht_ohne_ton():
    f, b, u, lage = bau()
    lage.preparing = True  # Stimme aus oder Text leer: es kommt nie Ton
    assert f.check() == "thinking"
    lage.preparing = False
    assert f.check() == "idle" and "speaking" not in gesendet(b)


def test_fehler_kurz_rot_dann_wieder_der_wirkliche_zustand():
    f, b, u, lage = bau()
    lage.auftrag = True
    f.error()
    assert f.check() == "error"
    u.weiter(0.81)
    assert f.check() == "thinking"  # früher: nach 0.8 s "ruht", obwohl er noch arbeitete


def test_notstopp_kurz_grau_dann_ruht():
    f, b, u, lage = bau()
    f.awake()
    f.stopped()
    assert f.check() == "stopped"
    u.weiter(1.6)
    assert f.check() == "idle"  # auch das "Morph"-Fenster ist zu


def test_schlaf_bleibt_grau_bis_geweckt():
    f, b, u, lage = bau()
    f.sleep(True)
    u.weiter(60)
    assert f.check() == "stopped"
    lage.key = True
    assert f.check() == "listening"
    lage.key = False
    f.sleep(False)
    assert f.check() == "idle"


def test_vorrang_karte_vor_taste_vor_stimme():
    f, b, u, lage = bau()
    lage.toent = lage.key = lage.karte = True
    assert f.check() == "confirm"
    lage.karte = False
    assert f.check() == "listening"
    lage.key = False
    assert f.check() == "speaking"


def test_sendet_nur_aenderungen_und_ueberlebt_kaputte_quelle():
    b = at.Buehne()
    f = Figure(b.send, key=lambda: 1 / 0)
    for _ in range(5):
        f.check()
    assert gesendet(b) == ["idle"]


# -- im Hauptprogramm ----------------------------------------------------------------------------------------------------
class Mund:
    def __init__(self):
        self.said, self.speaking, self.sounding = [], threading.Event(), threading.Event()
    def say(self, t): self.said.append(t)
    def silence(self): pass


def dirigent(uhr=None):
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.config, d.log, d.way, d.stage, d.voice = configuration.read(), EventLog(None), "api", at.Buehne(), Mund()
    d.approval_card, d.ear, d.work, d.stop = N(open=False), None, None, threading.Event()
    d.apps, d.hands = N(find=lambda n: None), N(find_window=lambda n: None)
    d.circles = N(has_any=lambda: False)
    d.figure = Figure(d.stage.send, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open,
                    preparing=d.voice.speaking.is_set, clock=uhr or time.monotonic)
    return d


def test_hauptprogramm_weckwort_allein_und_zurueck():
    u = Uhr()
    d = dirigent(u)
    d._handle_sentence("Morph", False)
    assert d.figure.check() == "listening"
    u.weiter(8.1)
    assert d.figure.check() == "idle"


def test_hauptprogramm_weckwort_dann_satz_schliesst_das_hoerfenster():
    u = Uhr()
    d = dirigent(u)
    auftraege = []
    d.run_task = lambda text, command=None, marking=None: auftraege.append(text)
    d._handle_sentence("Morph", False)
    d._handle_sentence("Wie spät ist es", False)
    assert auftraege == ["Wie spät ist es"] and d.figure.awake_until == 0 and d.figure.check() == "idle"


def test_hauptprogramm_auftrag_denkt_und_spricht_nie_ohne_ton():
    d = dirigent()
    d.tools = Toolbox(at.Haende(), at.Augen(), d.stage, d.voice, at.Freigabe(), d.config.rules, d.log, d.stop)
    d.hand, d._own_window_away, d.report_screen = at.Haende(), lambda: None, lambda: None
    los = threading.Event()
    d.brain = N(run_task=lambda text, marking=None: (los.wait(2), TaskResult("fertig", "Erledigt."))[1])
    d.run_task("Mach etwas")
    assert d.figure.check() == "thinking"
    los.set()
    d.work.join(2)
    assert d.voice.said == ["Erledigt."] and d.figure.check() == "idle"  # die Attrappe tönt nie
    assert "speaking" not in gesendet(d.stage)
    assert {"art": "sage", "text": "Erledigt."} in d.stage.post


def test_hauptprogramm_fehler_und_notstopp():
    u = Uhr()
    d = dirigent(u)
    d._show_error("Gesperrt")
    assert d.figure.check() == "error" and {"art": "sage", "text": "Gesperrt", "rot": True} in d.stage.post
    u.weiter(1)
    assert d.figure.check() == "idle"
    d.emergency_stop()
    assert d.figure.check() == "stopped" and d.stop.is_set()
    u.weiter(2)
    assert d.figure.check() == "idle"


def test_pfoertner_sperre_geht_ueber_die_figur():
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), configuration.read().rules, EventLog(None), at.stoppknopf())
    w.new_image()
    gezeigt = []
    w.speech.show_error = gezeigt.append
    w.hands.fokus = w.hands.fokus.__class__("chrome.exe", "Login", "Passwort", "edit", True)
    assert w.run_round([at.ruf("type", True, text="geheim")])[0]["is_error"] and gezeigt == ["Gesperrt"]
    assert not any(p.get("art") == "zustand" for p in w.stage.post)  # die Werkzeuge setzen keinen Zustand mehr selbst


def test_niemand_setzt_den_zustand_von_hand():
    quelle = "\n".join(main_class_sources().values())  # die Prüfleiter (Stufe buehne) darf Zustände direkt zeigen
    assert '"art": "zustand"' not in quelle and "self.zustand(" not in quelle
    js = (configuration.ROOT / "morph" / "web" / "buehne.js").read_text(encoding="utf-8")
    assert "function setState(" in js and "setState('thinking')" not in js and "setState('idle'), 800" not in js
