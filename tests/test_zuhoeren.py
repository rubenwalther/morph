"""Modus "immer zuhören": jeder Satz ist ein Auftrag, ohne "Morph"; Magenta-Rand; eigene Stimme zählt
nur als "Stopp"; Sätze unter zwei Wörtern und Whisper-Erfindungen zählen nicht; "abschicken" braucht weiter die Sprechtaste."""
import queue
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from program_parts import main_source  # noqa: E402

KENNT = lambda n: False  # noqa: E731


@pytest.mark.parametrize("satz,teile", [
    ("Hör immer zu", ("immer",)), ("Hör ab jetzt immer zu!", ("immer",)), ("Immer zuhören", ("immer",)),
    ("Hör ohne Morph zu", ("immer",)), ("Dauerzuhören an", ("immer",)), ("Hör bitte die ganze Zeit zu", ("immer",)),
    ("Nur noch auf Morph", ("morph",)), ("Hör nur noch auf Morph.", ("morph",)), ("Nur auf Morph hören", ("morph",)),
    ("Hör nicht mehr immer zu", ("morph",)), ("Dauerzuhören aus", ("morph",))])
def test_feste_befehle(satz, teile):
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == ("ohr", teile)


@pytest.mark.parametrize("satz,art", [("Hör nicht mehr zu", "schlaf"), ("Hör mal zu, was ich sage", "frei"),
                                      ("Hör immer zu und mach Musik an", "frei"), ("Schwarm: hör immer zu", "schwarm")])
def test_nur_ganze_saetze(satz, art):
    assert understanding.understand(satz, KENNT).kind == art


@pytest.mark.parametrize("satz,soll", [("Untertitel der Amara.org-Community", True), ("Untertitel im Auftrag des ZDF", True),
                                       ("Vielen Dank.", True), ("Danke fürs Zuschauen!", True),
                                       ("Öffne die ARD Mediathek", False), ("Mach die Standard-Einstellungen auf", False),
                                       ("Mach die Untertitel an", False), ("Zeig mir das Copyright der Seite", False),
                                       ("Abonniere den Newsletter von Digitec", False)])
def test_halluzinationen(satz, soll):
    assert understanding.is_hallucination(satz) is soll


# -- im Hauptprogramm --------------------------------------------------------------------------------------------------
class Mund:
    def __init__(self):
        self.said, self.speaking, self.sounding = [], threading.Event(), threading.Event()
    def say(self, t): self.said.append(t)
    def silence(self): self.speaking.clear()


def dirigent(tmp_path, modus="immer", monkeypatch=None):
    from morph.core.orchestrator import Morph
    if monkeypatch is not None:
        for name in ("einstellungen.toml", "regeln.toml"):
            (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
        monkeypatch.setattr(configuration, "ROOT", tmp_path)
    d = object.__new__(Morph)
    d.config = configuration.read(tmp_path if monkeypatch is not None else configuration.ROOT)
    d.config["ohr"]["modus"] = modus
    d.log, d.way, d.stage, d.voice = EventLog(None), "api", at.Buehne(), Mund()
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.work, d.stop = N(listening=threading.Event()), None, threading.Event()
    d.apps, d.hands, d.circles = N(find=lambda n: None), N(find_window=lambda n: None), N(has_any=lambda: False)
    d.figure = at.figur(d.stage)
    d.auftraege = []
    d.run_task = lambda text, command=None, marking=None: d.auftraege.append(text)
    return d


def test_immer_jeder_satz_ist_ein_auftrag(tmp_path):
    d = dirigent(tmp_path)
    d._handle_sentence("Öffne mir die Wettervorhersage", False)
    assert d.auftraege == ["Öffne mir die Wettervorhersage"]


def test_weckwort_modus_bleibt_wie_er_war(tmp_path):
    d = dirigent(tmp_path, "morph")
    d._handle_sentence("Öffne mir die Wettervorhersage", False)
    d._handle_sentence("Morph, öffne den Kalender", False)
    assert d.auftraege == ["öffne den Kalender"]


@pytest.mark.parametrize("satz", ["Ja", "ähm", "Untertitel im Auftrag des ZDF", "Vielen Dank."])
def test_immer_ignoriert_einzelwoerter_und_erfundenes(tmp_path, satz):
    d = dirigent(tmp_path)
    d._handle_sentence(satz, False)
    assert d.auftraege == [] and not d.stop.is_set()


def test_immer_feste_befehle_auch_mit_einem_wort(tmp_path):
    d = dirigent(tmp_path)
    d._handle_sentence("Stopp", False)
    assert d.stop.is_set()
    d._handle_sentence("Schlaf", False)
    assert d.figure.asleep


def test_immer_eigene_stimme_nur_stopp(tmp_path):
    d = dirigent(tmp_path)
    d._handle_sentence("Das Wetter morgen ist sonnig", False, own=True)  # seine eigene Stimme aus dem Lautsprecher
    d.voice.speaking.set()
    d._handle_sentence("Öffne bitte den Kalender", False)  # während er spricht
    assert d.auftraege == [] and not d.stop.is_set()
    d._handle_sentence("Stopp", False, own=True)
    assert d.stop.is_set()


def test_immer_mit_taste_geht_auch_waehrend_er_spricht(tmp_path):
    d = dirigent(tmp_path)
    d.voice.speaking.set()
    d._handle_sentence("Öffne den Kalender", True, own=True)
    assert d.auftraege == ["Öffne den Kalender"]


def test_immer_abschicken_braucht_weiter_die_taste(tmp_path):
    """Gegenprobe-Kern: Im Modus immer geht ein Satz an die offene Karte mit mit_taste=False. Ein "abschicken" ohne Taste gibt
    nie frei, auch nicht im Modus immer."""
    d = dirigent(tmp_path)
    d.approval_card.open = True
    d._handle_sentence("Abschicken", False)
    assert d.card_mail.get_nowait()[:2] == ("Abschicken", False)
    q, stopp, b, m = queue.Queue(), threading.Event(), at.Buehne(), at.Mund()
    f = ApprovalCard(b, m, q, lambda: False, stopp, 1, 1, EventLog(None))
    threading.Timer(0.1, lambda: q.put(("abschicken", False, 0))).start()
    assert f.ask("Mail senden", "Gmail", "Hallo") is False


def test_umschalten_merkt_und_zeigt_rand(tmp_path, monkeypatch):
    d = dirigent(tmp_path, "morph", monkeypatch)
    assert d.run_fixed(understanding.understand("Hör immer zu", KENNT)) is True
    assert configuration.read(tmp_path)["ohr"]["modus"] == "immer" and d.ear.listening.is_set()
    assert {"art": "rand", "an": True, "leise": False} in d.stage.post and "immer zu" in d.voice.said[-1]
    d.voice.sounding.set()
    d._check_edge()
    assert d.stage.post[-1] == {"art": "rand", "an": True, "leise": True}
    d.run_fixed(understanding.understand("Nur noch auf Morph", KENNT))
    raender = [x for x in d.stage.post if x["art"] == "rand"]
    assert configuration.read(tmp_path)["ohr"]["modus"] == "morph" and raender[-1]["an"] is False


def test_schlaf_nimmt_den_rand_weg(tmp_path, monkeypatch):
    d = dirigent(tmp_path, "immer", monkeypatch)
    d.ear.listening.set()
    d._check_edge()
    assert d.stage.post[-1]["an"] is True
    d._handle_sentence("Schlaf", False)
    d._check_edge()
    assert [x for x in d.stage.post if x["art"] == "rand"][-1]["an"] is False


def test_vorgabe_ist_weckwort(tmp_path):
    d = dirigent(tmp_path, "morph")
    del d.config["ohr"]["modus"]  # ältere einstellungen.toml ohne die Zeile
    assert d.always_listens() is False


# -- Ohr: was während der eigenen Stimme aufgenommen wurde, ist markiert -------------------------------------------------
def test_ohr_markiert_eigene_stimme_mit_nachhall():
    import numpy as np
    k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "modus": "immer"}
    toent = threading.Event()
    o = hearing.Ear(None, k, lambda: False, sounding=toent)
    o.listening.set()
    uhr = {"t": 100.0}
    o._clock = lambda: uhr["t"]
    gesehen = []
    o._hand_over = lambda ton, mit, eigen=False: gesehen.append(eigen)
    laut, leise = np.full(480, 0.05, np.float32), np.zeros(480, np.float32)
    # 1. Satz: seine Stimme selbst (Ton an). 2. Satz: beginnt 0.3 s nach seiner Stimme, die das Mikrofon nicht hörte (Nachhall).
    # 3. Satz: lange danach, das ist der Nutzer.
    ablauf = ([(laut, True)] * 40 + [(leise, False)] * 30
              + [(leise, True)] * 20 + [(leise, False)] * 10 + [(laut, False)] * 40 + [(leise, False)] * 30
              + [(leise, False)] * 60 + [(laut, False)] * 40 + [(leise, False)] * 30)

    def naechster():
        if not ablauf:
            raise SystemExit
        b, an = ablauf.pop(0)
        (toent.set if an else toent.clear)()
        uhr["t"] += 0.03
        return b
    o._sound = type("Q", (), {"get": staticmethod(naechster)})()
    with pytest.raises(SystemExit):
        o._loop()
    assert gesehen == [True, True, False]


def test_hauptschleife_reicht_eigen_weiter():
    quelle = main_source()
    assert "text, with_key, recognition_s, *rest = ear.sentences.get(" in quelle and "own=bool(rest and rest[0])" in quelle
    assert "sounding=self.voice.sounding," in quelle


@pytest.mark.parametrize("satz", ["Freihandmodus an", "Hör ohne Taste zu", "Hands-free mode on", "Ich will die Sprechtaste nicht mehr halten"])
def test_auch_die_neuen_saetze_brauchen_einmal_die_taste(satz):
    """Sonst könnte ein Video das Weckwort sagen und danach alles sagen."""
    assert understanding.only_with_key(understanding.understand(satz, KENNT), False) == "immer"
    assert not understanding.only_with_key(understanding.understand("Freihandmodus aus", KENNT))


def test_claude_stellt_um_was_er_frueher_nur_aufzaehlen_konnte():
    """"Dafür gibt es keine Einstellung" war falsch. Statt einer langen Liste von Sätzen in der Anweisung stellt Claude es selbst um (Werkzeug einstellung), und jeder Satz dort geht."""
    from morph.brain import api_brain
    from morph.tools import tool_list
    for satz, art in [("Hör immer zu", "ohr"), ("Nur noch auf das Weckwort", "ohr"), ("Persistent-Modus an", "persistent"), ("Effort auf max", "denken"), ("Videomodus an", "videomodus"), ("Red nicht so viel", "knapp"),
                      ("Red wieder normal", "knapp"), ("Auf Englisch umstellen", "sprache"), ("Arbeite auf dem linken Bildschirm", "arbeitsschirm"), ("Folge der Maus", "arbeitsschirm")]:
        assert understanding.understand(satz, KENNT).kind == art and understanding.understand(tool_list.FIXED_SETTINGS[satz], KENNT, ["morph"]).kind == art, satz
    assert "`einstellung` mit was = satz" in api_brain.SYSTEM and "Sagen Sie nie, das könnten Sie nicht" in api_brain.SYSTEM and "`anleitung`" in api_brain.SYSTEM