""""Markierung, mit welchem er gerade arbeitet, also hervorgehoben bei der App." Während eines Auftrags
zeigt die Bühne einen dünnen Rahmen um das Fenster der letzten Aktion, in echten Pixeln; nach dem Auftrag ist er weg."""
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.brain.api_brain import TaskResult  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

K = configuration.read()


class Haende(at.Haende):
    """Zwei Fenster: Chrome links (x < 1280), Editor rechts. Vorn ist der Editor."""
    def __init__(self):
        super().__init__()
        self.gefragt = []
        self.vorn_rahmen = (2, 1280, 0, 2560, 1392)
    def working_window(self, punkt=None):
        self.gefragt.append(punkt)
        if punkt is None:
            return self.vorn_rahmen
        return (1, 0, 0, 1280, 1392) if punkt[0] < 1280 else (2, 1280, 0, 2560, 1392)


def bau():
    w = Toolbox(Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def rahmen(w):
    return [p for p in w.stage.post if p.get("art") == "arbeit"]


def klick(w, x_schirm, y_schirm=500):
    bx, by = w.view.to_image(x_schirm, y_schirm)
    return w.run_round([at.ruf("left_click", True, coordinate=[bx, by])])


def test_rahmen_um_das_fenster_des_klicks_in_echten_pixeln():
    w = bau()
    klick(w, 300)
    assert rahmen(w) == [{"art": "arbeit", "an": True, "links": 0, "oben": 0, "rechts": 1280, "unten": 1392,
                          "schild": "Morph arbeitet hier"}]  # das Schild in der Sprache des Dirigenten (texts.py)
    x, y = w.hands.gefragt[-1]
    assert abs(x - 300) <= 2 and abs(y - 500) <= 2  # der echte Punkt des Klicks, nicht der im Bild


def test_gleiches_fenster_nichts_neues_anderes_fenster_wandert():
    w = bau()
    klick(w, 300)
    klick(w, 500)
    assert len(rahmen(w)) == 1
    klick(w, 2000)
    assert len(rahmen(w)) == 2 and rahmen(w)[-1]["links"] == 1280


def test_tastatur_meint_das_vordere_fenster():
    w = bau()
    w.run_round([at.ruf("type", True, text="Hallo")])
    assert w.hands.gefragt == [None] and rahmen(w)[-1]["links"] == 1280


def test_zeigen_zeichnen_warten_bewegen_den_rahmen_nicht():
    w = bau()
    w.run_round([at.ruf("zeige", x=10, y=10, text="Hier"), at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 9, "y2": 9}])])
    w.run_round([at.ruf("wait", True, duration=0), at.ruf("screenshot", True), at.ruf("cursor_position", True)])
    assert rahmen(w) == [] and w.hands.gefragt == []


def test_gesperrte_aktion_zeigt_keinen_rahmen():
    w = bau()
    w.hands.fokus = Target("chrome.exe", "Login", "Passwort", "edit", True)
    assert w.run_round([at.ruf("type", True, text="geheim")])[0]["is_error"]
    assert rahmen(w) == []


def test_kein_fenster_gefunden_rahmen_bleibt():
    w = bau()
    klick(w, 300)
    w.hands.working_window = lambda punkt=None: None  # eigenes oder gesperrtes Fenster, Desktop
    klick(w, 2000)
    assert len(rahmen(w)) == 1


def test_fehler_beim_fragen_bricht_nichts():
    w = bau()
    w.hands.working_window = lambda punkt=None: (_ for _ in ()).throw(OSError("Windows sagt nichts"))
    e = klick(w, 300)
    assert not e[0].get("is_error") and rahmen(w) == []


def test_nach_dem_auftrag_weg():
    from morph.core.orchestrator import Morph
    from morph.overlay.figure import Figure
    import queue
    d = object.__new__(Morph)
    d.config, d.log, d.way, d.ways, d.stage = configuration.read(), EventLog(None), "api", {}, at.Buehne()
    d.voice = N(said=[], say=lambda t: None, silence=lambda: None, speaking=threading.Event(), sounding=threading.Event())
    d.approval_card, d.card_mail, d.ear, d.work, d.stop = N(open=False), queue.Queue(), None, None, threading.Event()
    d.figure = Figure(d.stage.send, task=d.is_busy)
    d.tools = Toolbox(Haende(), at.Augen(), d.stage, d.voice, at.Freigabe(), d.config.rules, d.log, d.stop)
    d.hand, d._own_window_away, d.report_screen = at.Haende(), lambda: None, lambda: None

    def auftrag(text, marking=None):
        d.tools.new_image()
        bx, by = d.tools.view.to_image(300, 500)
        d.tools.run_round([at.ruf("left_click", True, coordinate=[bx, by])])
        return TaskResult("fertig", "Erledigt.")
    d.brain = N(run_task=auftrag)
    d.run_task("Klick")
    d.work.join(3)
    arten = [p for p in d.stage.post if p.get("art") == "arbeit"]
    assert arten[0]["an"] is True and arten[-1] == {"art": "arbeit", "an": False}


def test_buehne_kennt_den_befehl_und_faengt_keine_klicks():
    seite = stage.page()
    assert 'id="arbeit"' in seite and "Morph arbeitet hier" in seite and "arbeit: setWork" in seite
    css = (configuration.ROOT / "morph" / "web" / "buehne.css").read_text(encoding="utf-8")
    regel = css[css.index("#arbeit{"):css.index("}", css.index("#arbeit{"))]
    assert "pointer-events:none" in regel and "var(--mint" in regel and "animation" not in regel and "transition" not in regel
