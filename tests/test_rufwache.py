"""Fiel sein Name, und nichts folgte (unanswered_calls.py): Dann steht im Protokoll, weshalb, in einem Kennwort. Durch das echte Hauptprogramm; nachgebaut sind Windows, Claude und das Ohr."""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.audio import unanswered_calls  # noqa: E402
from test_alltag import bau, blasen, fertig, sagen  # noqa: F401,E402


@pytest.fixture
def uhr(monkeypatch):
    t = [100.0]
    monkeypatch.setattr(unanswered_calls, "clock", lambda: t[0])
    return t


def ohne_folge(d): return [z["grund"] for z in d.log.lines if z["ereignis"] == "ruf_ohne_folge"]


@pytest.fixture
def d(bau, uhr):  # noqa: F811
    d = bau()
    d.log.lines = []
    d._coming_number = d._name_first_number = d._name_only_number = d._speaking_number = None
    d.think_ahead = d.early_image = lambda *a: None
    d.ear.began_at = {}
    return d


@pytest.mark.parametrize("satz", ["Morph, wer hat das Penizillin entdeckt?", "Morph, öffne Spotify", "Morph, danke", "Morph, stopp", "Morph, wie spät ist es?"])
def test_folgt_etwas_steht_nichts_da(d, uhr, satz):
    sagen(d, satz, taste=False)
    uhr[0] += 60
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == []


@pytest.mark.parametrize("satz", ["bleib dran", "mach du das", "stay on it", "mach weiter", "weiter", "beeil dich", "ja zu allem", "nimm die andere Datei", "wie spät ist es?", "danke"])
def test_antwortet_er_waehrend_er_arbeitet_nur_mit_der_blase_ist_das_eine_folge(d, uhr, satz):
    from morph.brain.api_brain import TaskResult
    los = threading.Event()
    d.brain.run_task = lambda t, marking=None: (los.wait(5), TaskResult("fertig", "Erledigt.", 1, 0.0, 1.0))[1]
    d.take_sentence("Morph, such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle", False)
    d.stage.post.clear()
    d.take_sentence(f"Morph, {satz}", False)
    da = blasen(d) or d.voice.said
    los.set()
    fertig(d)
    assert da and ohne_folge(d) == []


def test_eine_unterbrochene_erklaerung_geht_weiter_und_das_ist_eine_folge(d, uhr, monkeypatch):
    from morph.brain.api_brain import TaskResult
    los = threading.Event()
    d.brain.run_task = lambda t, marking=None: (los.wait(5), TaskResult("fertig", "Erledigt.", 1, 0.0, 1.0))[1]
    d.take_sentence("Morph, such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle", False)
    monkeypatch.setattr(d.tools, "go_on", lambda: True)
    d.take_sentence("Morph, weiter", False)
    los.set()
    fertig(d)
    assert ohne_folge(d) == []


@pytest.mark.parametrize("datei", ["everyday.py", "building_together.py"])
def test_jede_blase_auf_seinen_satz_geht_durch_die_rufwache(datei):
    """Sonst behauptete das Protokoll beim nächsten neuen Befehl wieder eine Lücke, die es nicht gibt. Ausgenommen: der Hinweis beim Einschalten (davor steht ein fester Befehl) und was er beim Bauen sagt."""
    quelle = (Path(unanswered_calls.__file__).parent.parent / "tasks" / datei).read_text(encoding="utf-8")
    direkt = [z.strip() for z in quelle.splitlines() if 'stage.send({"art": "sage"' in z]
    assert len(direkt) == {"everyday.py": 0, "building_together.py": 2}[datei], direkt


def test_nur_der_name_und_danach_nichts(d, uhr):
    sagen(d, "Morph", taste=False)
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == []  # noch hört er zu
    uhr[0] += 20
    d.ear.talking = lambda: True
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == []  # da spricht gerade jemand
    d.ear.talking = lambda: False
    unanswered_calls.watch_of(d).tick()
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == ["nur_der_name"]


def test_ohne_mikrofon_stolpert_die_tastenschleife_nie_darueber(d, uhr):
    """Getippt, und das Ohr gibt es nicht: Ein Fehler hier hielte die Stopptaste auf."""
    sagen(d, "Morph", taste=False)
    assert d.called("Morph, was", 9, False)
    uhr[0] += 60
    d.ear = None
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == ["nur_der_name", "kein_satz"]


def test_kommt_nach_dem_namen_der_satz_ist_alles_gut(d, uhr):
    sagen(d, "Morph", taste=False)
    uhr[0] += 3
    sagen(d, "Wer hat das Penizillin entdeckt?", taste=False)
    uhr[0] += 60
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == [] and len(d.claude.auftraege) == 1


def test_mitten_im_satz_gehoert_und_dann_kein_wort(d, uhr):
    """So geschah es am 24.12.: Der Name stand im Protokoll, und danach kam nichts mehr."""
    assert d.called("Morph, was", 8, False)
    d.no_sentence(8)
    d.no_sentence(8)
    assert ohne_folge(d) == ["kein_satz"]
    assert d.called("Morph, was", 9, False)
    uhr[0] += 60
    d.ear.is_recording = lambda nr: True
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == ["kein_satz"]  # er redet noch
    d.ear.is_recording = lambda nr: False
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == ["kein_satz"] * 2


def test_verhoert(d, uhr):
    assert d.called("Morph, was", 7, False)
    d.bubble = lambda *a, **kw: None  # sonst sagt die Blase "Nicht verstanden", und das ist eine Antwort
    d.take_sentence("Der Service ist gut", False, number=7)
    fertig(d)
    assert ohne_folge(d) == ["verhoert"]


def test_wo_er_den_grund_schon_nennt_gilt_der(d, uhr):
    d._stopped_at = time.monotonic() + 5
    d.take_sentence("Morph, wer hat das Penizillin entdeckt?", False, sentence_end=time.monotonic())
    assert ohne_folge(d) == ["vor dem Stopp gesagt"] and "Penizillin" not in str(d.log.lines)


def test_ein_frueher_stopp_ist_eine_folge(d, uhr):
    d.work = threading.Thread(target=lambda: time.sleep(0.3), daemon=True)
    d.work.start()
    assert d.called("Morph, stopp", 7, False)
    d._early_stop = (7, time.monotonic())
    d.log.write("notstopp_frueh")
    d.take_sentence("Morph, stopp", False, number=7)
    assert ohne_folge(d) == []


def test_ohne_seinen_namen_ist_nie_die_rede_davon(d, uhr):
    sagen(d, "Dieser Satz galt jemand anderem", taste=False)
    d.no_sentence(4)
    uhr[0] += 60
    unanswered_calls.watch_of(d).tick()
    assert ohne_folge(d) == []


def test_ein_klares_ja_zu_einer_karte_ist_eine_folge(d, uhr):
    d.approval_card.open = True
    d.take_sentence("Morph, ja", False)
    assert ohne_folge(d) == []


def test_die_tastenschleife_sieht_nach(d):
    """Sonst stünde "nur der Name" erst beim nächsten Satz da."""
    import inspect

    from morph.core.orchestrator import Morph
    assert "unanswered_calls.watch_of(self).tick()" in inspect.getsource(Morph._watch_keys)
