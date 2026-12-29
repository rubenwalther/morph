""""Wenn man langen Auftrag gibt, hört er irgendwann nicht mehr zu und macht nichts mehr." Jeder Weg, auf
dem ein Auftrag still endet oder hängt, muss gesagt und ins Protokoll geschrieben werden, und das Ohr hört danach wieder zu."""
import json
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
from morph.brain import subscription_brain, api_brain as hirnmodul  # noqa: E402
from morph.common import configuration, costs  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.brain.api_brain import TaskResult  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

K = configuration.read()


class Mund:
    def __init__(self):
        self.said, self.speaking, self.sounding = [], threading.Event(), threading.Event()
    def say(self, t): self.said.append(t)
    def silence(self): self.speaking.clear()


def dirigent(tmp_path=None):
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.config = configuration.read()
    d.log, d.way, d.ways, d.stage, d.voice = EventLog(None), "api", {}, at.Buehne(), Mund()
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.work, d.stop = N(listening=threading.Event()), None, threading.Event()
    d.apps, d.hands, d.circles = N(find=lambda n: None), N(find_window=lambda n: None), N(has_any=lambda: False)
    d.figure = Figure(d.stage.send, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open)
    d.tools = Toolbox(at.Haende(), at.Augen(), d.stage, d.voice, at.Freigabe(), d.config.rules, d.log, d.stop)
    d.hand, d._own_window_away, d.report_screen = at.Haende(), lambda: None, lambda: None
    d.talk_key = N(is_stuck=False, since=None)
    return d


def ereignisse(d, name):
    return [z for z in d.log.lines if z["ereignis"] == name]


def lauf(d, ergebnis_oder_fehler, text="Mach etwas"):
    def auftrag(text, marking=None):
        if isinstance(ergebnis_oder_fehler, Exception):
            raise ergebnis_oder_fehler
        return ergebnis_oder_fehler(d) if callable(ergebnis_oder_fehler) else ergebnis_oder_fehler
    d.brain = N(run_task=auftrag)
    d.run_task(text)
    d.work.join(5)
    assert not d.work.is_alive()


# -- Hauptprogramm ---------------------------------------------------------------------------------------------------------
def test_programmfehler_im_auftrag_wird_gesagt_und_das_ohr_hoert_wieder():
    d = dirigent()
    d.ear.listening.set()
    lauf(d, KeyError("kaputt"))
    assert d.voice.said and "Programmfehler" in d.voice.said[-1] and "höre wieder zu" in d.voice.said[-1]
    assert ereignisse(d, "programmfehler") and ereignisse(d, "auftrag")[-1]["art"] == "fehler"
    assert d.ear.listening.is_set() and d.figure.check() in ("error", "idle")


def test_fehler_schon_vor_dem_hirn_wird_gesagt():
    d = dirigent()
    d.report_screen = lambda: (_ for _ in ()).throw(OSError("Bildschirm weg"))
    lauf(d, TaskResult("fertig", "nie erreicht"))
    assert "Programmfehler" in d.voice.said[-1] and not d.is_busy()


def test_ohr_kommt_nach_dem_auftrag_zurueck():
    """Wird das Ohr während eines Auftrags aus (etwa weil ein Vollbild kurz als Spiel galt), hört es danach wieder zu."""
    d = dirigent()
    d.ear.listening.set()
    lauf(d, lambda d: (d.ear.listening.clear(), TaskResult("fertig", "Erledigt."))[1])
    assert d.ear.listening.is_set() and ereignisse(d, "ohr_zurueck")


@pytest.mark.parametrize("wie", ["schlaf", "spiel", "aus"])
def test_ohr_bleibt_aus_wenn_es_aus_sein_soll(wie):
    d = dirigent()
    if wie == "schlaf":
        d.figure.sleep(True)
    elif wie == "spiel":
        d._in_a_game = True
    else:
        d.config["ohr"]["immer_zuhoeren"], d.config["ohr"]["modus"] = False, "morph"
    lauf(d, TaskResult("fertig", "Erledigt."))
    assert not d.ear.listening.is_set()


@pytest.mark.parametrize("grund,satz", [("Notstopp", "Angehalten."), ("Sie haben die Maus", "Sie haben die Maus, ich halte an."),
                                        ("mehr als 80 Aktionen in einem Auftrag", "Ich habe angehalten: mehr als 80 Aktionen in einem Auftrag.")])
def test_stopp_sagt_den_wirklichen_grund(grund, satz):
    d = dirigent()
    lauf(d, TaskResult("gestoppt", grund))
    assert d.voice.said[-1:] == ([] if grund == "Notstopp" else [satz])  # Stopp sagte er selbst: still
    assert ereignisse(d, "auftrag")[-1]["grund"] == satz


@pytest.mark.parametrize("art", ["grenze", "fehler", "abgelehnt"])
def test_jeder_ausgang_wird_gesagt_und_protokolliert(art):
    d = dirigent()
    lauf(d, TaskResult(art, "Ich habe nach 40 Runden aufgehört, weil ..."))
    assert d.voice.said[-1].startswith("Ich habe nach 40 Runden")
    assert ereignisse(d, "auftrag")[-1]["grund"].startswith("Ich habe nach 40 Runden")


def test_karte_nach_dem_auftrag_geht_zu():
    d = dirigent()
    d.approval_card = N(open=True)
    lauf(d, TaskResult("grenze", "Zeit um."))
    assert d.stop.is_set() and ereignisse(d, "karte_nach_auftrag")


def test_was_waehrend_eines_auftrags_kommt_zeigt_die_blase_ohne_ansage():
    d = dirigent()
    los = threading.Event()
    d.brain = N(run_task=lambda text, marking=None: (los.wait(3), TaskResult("fertig", "Erledigt."))[1])
    d.run_task("Schreib einen langen Text")
    d._handle_sentence("Öffne auch noch Spotify", True)
    d._handle_sentence("Und dann den Kalender", True)
    assert d.voice.said == []
    assert len(ereignisse(d, "vorgemerkt")) == 2  # und beide kommen danach dran (test_alltag.py)
    assert sum(1 for p in d.stage.post if p.get("text", "").startswith("Verstanden: ")) == 2
    los.set()
    d.work.join(3)


def test_im_modus_immer_ohne_weckwort_nur_die_blase():
    """Im Modus immer kann ein Satz während eines Auftrags auch aus einem Video kommen: dann nur Blase und Protokoll."""
    d = dirigent()
    d.config["ohr"]["modus"] = "immer"
    los = threading.Event()
    d.brain = N(run_task=lambda text, marking=None: (los.wait(3), TaskResult("fertig", "Erledigt."))[1])
    d.run_task("Schreib einen langen Text")
    d._handle_sentence("Und dann das Wetter für morgen", False)
    assert d.voice.said == [] and ereignisse(d, "ignoriert") and not ereignisse(d, "vorgemerkt")
    d._handle_sentence("Morph, öffne noch Spotify", False)
    assert ereignisse(d, "vorgemerkt")
    los.set()
    d.work.join(3)


def test_weg_wechsel_verwirft_den_vorgewaermten(tmp_path, monkeypatch):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    d = dirigent()
    gerufen = []
    abo_hirn = N(history=[], discard=lambda: gerufen.append("verwerfen"), warm_up=lambda: gerufen.append("vorwaermen"))
    d.ways, d.way, d.brain = {"api": N(history=[]), "abo": abo_hirn}, "abo", abo_hirn
    d.switch_way("api")
    assert gerufen == ["verwerfen"] and d.way == "api"
    d.switch_way("abo")
    time.sleep(0.2)
    assert gerufen == ["verwerfen", "vorwaermen"]


def test_zu_lange_taste_wird_gesagt():
    d = dirigent()
    d._too_long(21.0)
    assert "45 Sekunden" in d.voice.said[-1] and ereignisse(d, "ignoriert")[-1]["grund"] == "Sprechtaste zu lange gehalten"
    d.voice.said.clear()
    d.talk_key.is_stuck = True  # dann sagt es die Tastenschleife (klemmende Taste), nicht zweimal
    d._too_long(20.1)
    assert d.voice.said == []


def test_taste_40_sekunden_warnt_in_der_blase():
    d = dirigent()
    d.talk_key.since = time.monotonic() - 41
    d._check_key_held_long(True)
    d._check_key_held_long(True)
    assert sum(1 for p in d.stage.post if "Noch 5 Sekunden" in p.get("text", "")) == 1


def test_stilles_mikrofon_wird_gesagt_und_neu_gestartet():
    d = dirigent()
    neu = []
    d.ear = N(listening=threading.Event(), last_block=time.monotonic() - 6, restart=lambda: neu.append(1))
    d._check_microphone()
    d._check_microphone()  # höchstens einmal je Minute
    time.sleep(0.1)
    assert neu == [1] and "Mikrofon" in d.voice.said[-1] and len(d.voice.said) == 1 and ereignisse(d, "mikrofon_still")
    d._microphone_tried_at = 0  # eine Minute später, immer noch still: neu versuchen, aber nicht nochmals sagen
    d._check_microphone()
    time.sleep(0.1)
    assert neu == [1, 1] and len(d.voice.said) == 1


def test_hauptprogramm_quelle_hat_finally():
    """Gegenprobe-Kern: los() hat ein finally mit _tidy_up."""
    import inspect
    from morph.core.orchestrator import Morph
    quelle = inspect.getsource(Morph.run_task)
    assert "finally:" in quelle and "self._tidy_up()" in quelle


# -- Ohr ----------------------------------------------------------------------------------------------------------------
def ohr_mit(bloecke, taste=None, **kw):
    import numpy as np
    zustand = {"an": False}
    o = hearing.Ear(None, {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de"}, taste or (lambda: zustand["an"]), **kw)
    gesehen = []
    o._hand_over = lambda ton, mit, *eigen: gesehen.append((round(len(ton) / hearing.RATE, 1), mit))

    def naechster():
        if not bloecke:
            raise SystemExit
        wert, an = bloecke.pop(0)
        zustand["an"] = an
        if isinstance(wert, Exception):
            raise wert
        return np.full(480, wert, np.float32)
    o._sound = N(get=naechster)
    return o, gesehen


def test_ohr_zu_lange_taste_ist_nie_still():
    verworfen = []
    o, gesehen = ohr_mit([(0.05, True)] * (46 * 16000 // 480) + [(0.05, False)] * 2, too_long=verworfen.append)
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen == [] and len(verworfen) == 1 and verworfen[0] >= 44


def test_ohr_ueberlebt_einen_fehler_im_block():
    import numpy as np
    fehler = []
    o, gesehen = ohr_mit([(0.05, True)] * 50 + [(0.05, False)] * 2, on_error=fehler.append)
    zaehler = {"n": 0}
    echt = hearing.to_16k

    def wackelig(block, rate):
        zaehler["n"] += 1
        if zaehler["n"] == 3:
            raise ValueError("Treiber liefert Müll")
        return echt(block, rate)
    o.rate = hearing.RATE
    import morph.audio.hearing as om
    alt, om.to_16k = om.to_16k, wackelig
    try:
        with pytest.raises(SystemExit):
            o._loop()
    finally:
        om.to_16k = alt
    assert len(fehler) == 1 and gesehen and gesehen[0][1] is True  # er hört danach weiter


def test_ohr_freies_sprechen_bis_30_sekunden():
    """Ein langer Satz ohne Taste bleibt ein Satz. Früher stieg das Grundrauschen beim Sprechen mit, nach 10.7 s galt dieser Satz
    als Stille und wurde geschnitten (spätestens nach 15 s); der Rest ohne "Morph" ging verloren."""
    sprechen = ([(0.05, False)] * 13 + [(0.001, False)] * 9) * 36  # 0.4 s Wort, 0.3 s Pause, rund 24 s
    o, gesehen = ohr_mit(sprechen + [(0.0, False)] * 40)
    o.listening.set()
    with pytest.raises(SystemExit):
        o._loop()
    assert len(gesehen) == 1 and gesehen[0][0] >= 23.5


def test_ohr_gleichmaessiger_laerm_macht_keine_endlosen_saetze():
    """Gegenprobe zur Rauschschwelle: Musik oder ein Lüfter hebt sie wie früher in wenigen Sekunden; danach ist Sprache
    darüber ein eigener Satz. (Stiege sie nur zwischen Sätzen, gäbe Lärm endlose Sätze von 30 s, und "Morph" ginge unter.)"""
    laerm = [(0.03, False)] * (40 * 16000 // 480)
    sprechen = ([(0.15, False)] * 13 + [(0.03, False)] * 9) * 10
    o, gesehen = ohr_mit(laerm + sprechen + [(0.0, False)] * 60)
    o.listening.set()
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen and all(d <= 10 for d, _ in gesehen)
    assert gesehen[-1][0] >= 6  # die Sprache nach dem Lärm ist ein eigener Satz


def test_ohr_meldet_den_letzten_block():
    o, _ = ohr_mit([(0.05, False)] * 3)
    with pytest.raises(SystemExit):
        o._loop()
    assert o.last_block is not None and time.monotonic() - o.last_block < 1


# -- API-Weg ------------------------------------------------------------------------------------------------------------
def bau_werkzeuge(freigabe=None):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), freigabe or at.Freigabe(), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def test_api_max_runden_sagt_warum(tmp_path):
    k = configuration.Config({**K.values, "gehirn": {**K["gehirn"], "max_runden": 2}}, K.rules)
    w = bau_werkzeuge()
    p = EventLog(tmp_path / "p.jsonl")
    kl = at.Klient(*[at.antwort(at.ruf("cursor_position", True)) for _ in range(3)])
    h = hirnmodul.ApiBrain(kl, w, k, costs.CostBook(tmp_path / "k.json", 1, 5, 40), p)
    e = h.run_task("Mach lange")
    assert e.kind == "grenze" and e.text.startswith("Ich habe nach 2 Runden aufgehört, weil ein Auftrag höchstens 2 Runden")
    assert next(z for z in p.lines if z["ereignis"] == "ende")["grund"] == e.text


def test_api_kostengrenze_sagt_warum(tmp_path):
    w = bau_werkzeuge()
    kl = at.Klient(*[at.antwort(at.ruf("cursor_position", True)) for _ in range(5)])
    h = hirnmodul.ApiBrain(kl, w, K, costs.CostBook(tmp_path / "k.json", 0.01, 5, 40), EventLog(None))
    e = h.run_task("Mach lange")
    assert e.kind == "grenze" and e.text.startswith("Ich habe nach 1 Runden aufgehört, weil die Kostengrenze je Auftrag erreicht ist")
    assert "Dollar" in e.text


def test_grenz_satz_ohne_runde():
    assert hirnmodul.limit_sentence(costs.LimitReached("Kostengrenze je Tag erreicht (5.01 von 5.00 USD)"), 0) == \
        "Ich habe gar nicht erst angefangen, weil die Kostengrenze je Tag erreicht ist: 5.01 von 5.00 Dollar."


# -- Abo-Weg (nachgebauter Claude Code wie in test_vorwaermen.py) ----------------------------------------------------------
from test_vorwaermen import ERSATZ  # noqa: E402

LANGSAM = r'''
import json, os, sys, time, urllib.request
args = sys.argv[1:]
modus = open(sys.argv[0] + ".modus").read()
mcp = json.load(open(args[args.index("--mcp-config") + 1]))["mcpServers"]["dirigent"]
def tool(name, **a):
    r = urllib.request.Request(mcp["url"], data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": name, "arguments": a}}).encode(), headers={**mcp["headers"], "Content-Type": "application/json"}, method="POST")
    return json.load(urllib.request.urlopen(r, timeout=60))["result"]
sys.stdin.read()
print(json.dumps({"type": "system", "subtype": "init"}), flush=True)
print(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "mcp__dirigent__left_click"}]}}), flush=True)
if modus == "tot_waehrend_karte":
    import threading
    threading.Thread(target=lambda: tool("left_click", coordinate=[10, 10]), daemon=True).start()
    time.sleep(0.6)
    sys.exit(2)
if modus == "trödelt":
    time.sleep(3)
else:
    tool("left_click", coordinate=[10, 10])
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "result": "Fertig."}), flush=True)
'''


class LangsameFreigabe(at.Freigabe):
    """Eine Karte, die der Nutzer bedenkt; sie hört wie die echte auf den Stopp."""
    def __init__(self, antwort, dauer, stopp=None):
        super().__init__(antwort)
        self.dauer, self.stop, self.open = dauer, stopp, False
    def ask(self, *a):
        self.open = True
        try:
            ende = time.monotonic() + self.dauer
            while time.monotonic() < ende:
                if self.stop is not None and self.stop.is_set():
                    return False
                time.sleep(0.03)
            return super().ask(*a)
        finally:
            self.open = False


@pytest.fixture
def abo_ersatz(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    gebaut = []

    def bau(skript_text, modus="ok", k=K, werkzeuge=None):
        skript = tmp_path / "claude_ersatz.py"
        skript.write_text(skript_text)
        (tmp_path / "claude_ersatz.py.modus").write_text(modus)
        w = werkzeuge or bau_werkzeuge()
        p = EventLog(tmp_path / "p.jsonl")
        h = subscription_brain.SubscriptionBrain(w, k, p, tmp_path, claude=[sys.executable, str(skript)])
        gebaut.append(h)
        return h, w, p
    yield bau
    for h in gebaut:
        h.close()


def test_abo_zu_viele_aktionen_ist_grenze_mit_grund(abo_ersatz):
    k = configuration.Config({**K.values, "gehirn": {**K["gehirn"], "max_runden": 2}}, K.rules)  # Dienst: höchstens 4 Aktionen
    h, w, p = abo_ersatz(ERSATZ, "viele8", k=k)
    e = h.run_task("viel")
    assert e.kind == "grenze" and e.text.startswith("Ich habe nach 4 Aktionen aufgehört") and "Maus" not in e.text
    assert next(z for z in p.lines if z["ereignis"] == "ende")["grund"] == e.text


def test_abo_karte_zaehlt_nicht_zur_zeitgrenze(abo_ersatz, monkeypatch):
    monkeypatch.setattr(subscription_brain, "TIMEOUT_S", 1)
    w = bau_werkzeuge(LangsameFreigabe(True, 1.6))
    w.hands.unter[w.view.to_screen(10, 10)] = Target("chrome.exe", "Gmail", "Senden", "button")
    h, _, _ = abo_ersatz(LANGSAM, "ok", werkzeuge=w)
    e = h.run_task("schick")
    assert e.kind == "fertig" and w.outside_time() >= 1.5


def test_abo_zeitgrenze_wird_gesagt(abo_ersatz, monkeypatch):
    monkeypatch.setattr(subscription_brain, "TIMEOUT_S", 1)
    h, _, p = abo_ersatz(LANGSAM, "trödelt")
    e = h.run_task("x")
    assert e.kind == "grenze" and e.text.startswith("Ich habe nach 1 Sekunden aufgehört, weil ein Auftrag auf dem Abo")


def test_abo_stirbt_waehrend_der_karte_dann_geht_die_karte_zu(abo_ersatz):
    w = bau_werkzeuge()
    w.approval_card = LangsameFreigabe(True, 20, stopp=w.stop)
    w.hands.unter[w.view.to_screen(10, 10)] = Target("chrome.exe", "Gmail", "Senden", "button")
    h, _, p = abo_ersatz(LANGSAM, "tot_waehrend_karte", werkzeuge=w)
    t = time.monotonic()
    e = h.run_task("schick")
    assert e.kind == "fehler" and time.monotonic() - t < 8
    assert w.stop.is_set() and not w.approval_card.open and h.service.active == 0  # keine Karte hängt nach
    assert any(z["ereignis"] == "abo_nachlauf" for z in p.lines)
    assert w.hands.taten() == []  # die Karte gab nie frei


def test_abo_haengender_dienst_wird_ersetzt(abo_ersatz, monkeypatch):
    monkeypatch.setattr(subscription_brain, "SERVICE_WAIT_S", 0.3)
    h, _, p = abo_ersatz(ERSATZ, "ok")
    alt = h.service
    alt._lock.acquire()  # ein Aufruf des letzten Auftrags hängt noch
    try:
        e = h.run_task("klick")
    finally:
        alt._lock.release()
    assert e.kind == "fertig" and h.service is not alt and any(z["ereignis"] == "dienst_neu" for z in p.lines)


def test_abo_programmfehler_wird_gesagt(abo_ersatz):
    h, w, p = abo_ersatz(ERSATZ, "ok")
    w._window_text = lambda: (_ for _ in ()).throw(RuntimeError("kaputt"))
    e = h.run_task("x")
    assert e.kind == "fehler" and "Programmfehler" in e.text and any(z["ereignis"] == "programmfehler" for z in p.lines)


def test_dienst_neuer_auftrag_wartet_nie_ewig():
    from morph.brain.tool_service import ToolService
    d = ToolService(bau_werkzeuge(), EventLog(None))
    d._lock.acquire()
    t = time.monotonic()
    assert d.new_task(wait_s=0.2) is False and time.monotonic() - t < 1
    d._lock.release()
    assert d.new_task(wait_s=0.2) is True


@pytest.mark.parametrize("sekunden, lang", [(10, False), (18, False), (25, True), (44, True)])
def test_lange_diktieren_geht_aber_ohne_die_rechte_der_taste(sekunden, lang):
    o, gesehen = ohr_mit([(0.05, True)] * (sekunden * 16000 // 480) + [(0.05, False)] * 2)
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen == [(pytest.approx(sekunden, abs=0.2), True)] and bool(o.without_key_rights) is lang


def test_ein_langer_satz_kann_nie_eine_karte_freigeben():
    import inspect
    from morph.core.orchestrator import Morph
    assert "in ear.without_key_rights" in inspect.getsource(Morph._take_next)
    d = dirigent()
    d.approval_card, gelegt = N(open=True), []
    d.card_mail = N(put=gelegt.append)
    d._handle_sentence("Morph, abschicken", False)  # so kommt er aus los()
    assert gelegt and gelegt[0][1] is False
