"""Schneller Start: Messgrösse vom Satzende bis zur ersten Aktion,
Mitschreiben beim Sprechen, Satzende klüger, erstes Bild schon beim Sprechen, Stopp vor dem Satzende. Mit Attrappen und fester
Uhr; kein Mikrofon, keine Grafikkarte, kein Bildschirm."""
import base64
import hashlib
import io
import json
import queue
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.tasks import report  # noqa: E402
from morph.common import configuration, costs  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.brain import api_brain as hirnmodul  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.screen_images import EARLY_MAX_S  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import main_code, tool_groups  # noqa: E402

K = configuration.read()
BLOCK_S = 480 / hearing.RATE  # 0.03 s


class Uhr:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


# -- 1. Messgrösse ------------------------------------------------------------------------------------------------------
def werkzeuge(augen=None, uhr=None):
    w = Toolbox(at.Haende(), augen or at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(True), K.rules, EventLog(None),
                  at.stoppknopf())
    if uhr is not None:
        w.clock = uhr
    return w


def test_erste_aktion_ist_das_erste_sichtbare_werkzeug():
    uhr = Uhr(100.0)
    w = werkzeuge(uhr=uhr)
    w.new_image()
    w.task.sentence_ended_at = 99.0
    w.new_task()
    uhr.t = 100.4
    w.run_round([at.ruf("screenshot", True)])  # ein Bild ist keine Aktion
    uhr.t = 101.2
    w.run_round([at.ruf("left_click", True, coordinate=[5, 5])])
    uhr.t = 103.0
    w.run_round([at.ruf("type", True, text="hallo")])
    z = w.sentence_times(100.9, 104.0)
    assert z == {"erstes_werkzeug": "screenshot", "bis_aktion_s": 2.2, "bis_antwort_s": 1.9}
    w.new_task()  # der Abo-Weg ruft das beim kalten Wiederholen nochmals: das Satzende bleibt
    assert w.task.sentence_ended_at == 99.0 and w.first_action_at is None and w.first_tool == ""


def test_reine_antwort_zaehlt_bis_der_satz_fertig_ist():
    w = werkzeuge(uhr=Uhr(50.0))
    w.task.sentence_ended_at = 48.0
    w.new_task()
    assert w.sentence_times(49.0, 51.5)["bis_aktion_s"] == 3.5


def test_getippt_hat_kein_satzende():
    w = werkzeuge()
    assert w.sentence_times(1.0, 2.0) == {"erstes_werkzeug": ""}


def test_api_weg_schreibt_bis_aktion_und_bis_antwort(tmp_path):
    w = werkzeuge()
    p = EventLog(tmp_path / "p.jsonl")
    w.log = p
    w.task.sentence_ended_at = w.clock() - 1.0
    k = at.Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.text("Fertig.")))
    e = hirnmodul.ApiBrain(k, w, K, costs.CostBook(tmp_path / "k.json", 1, 5, 40), p).run_task("Klick")
    tempo = next(z for z in p.lines if z["ereignis"] == "tempo")
    assert 1.0 <= tempo["bis_antwort_s"] <= tempo["bis_aktion_s"] < 3 and tempo["erstes_werkzeug"] == "left_click"
    assert e.times["bis_aktion_s"] == tempo["bis_aktion_s"]
    zeile = report.timing_text(report.last_tasks(report.read_entries(tmp_path / "p.jsonl")))
    assert zeile.startswith(f"Vom Satzende bis zur ersten Aktion {tempo['bis_aktion_s']:.1f} s (bis zur ersten Antwort von Claude")


def test_bericht_nennt_die_messgroesse_zuerst():
    z = {"gesamt_s": 9.0, "modell_s": 6.0, "erstes_s": 2.0, "bis_aktion_s": 2.34, "bis_antwort_s": 1.61, "erstes_werkzeug": "oeffne"}
    s = report.timing_sentence(z)
    assert s.startswith("Vom Satzende bis zur ersten Aktion 2.3 s (bis zur ersten Antwort von Claude 1.6 s). Zeit 9.0 s:")
    assert "Erstes Werkzeug: oeffne." in s
    assert report.timing_sentence({"gesamt_s": 9.0}).startswith("Zeit 9.0 s")  # getippt: wie bisher


def mini_dirigent(modus="morph", beschaeftigt=False):
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.config = configuration.read()
    d.config["ohr"]["modus"] = modus
    d.log, d.way, d.stage, d._sentence_lock = EventLog(None), "api", at.Buehne(), threading.Lock()
    d.voice = N(said=[], speaking=threading.Event(), sounding=threading.Event(), say=lambda t: None, silence=lambda: None)
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.stop = N(listening=threading.Event()), threading.Event()
    d.work = N(is_alive=lambda: True) if beschaeftigt else None
    d.apps, d.hands, d.circles = N(find=lambda n: None), N(find_window=lambda n: None), N(has_any=lambda: False)
    d.figure = at.figur(d.stage)
    d.ahead = []
    d.tools = N(prepare_in_background=lambda: d.ahead.append(1), **tool_groups())
    d.auftraege, d.feste, d.saetze_direkt = [], [], []
    d.run_task = lambda text, command=None, marking=None: d.auftraege.append((text, getattr(d, "_sentence_end_now", None)))
    d.run_fixed = lambda command: d.feste.append(command) or True
    d.end = lambda how="dirigent": d.feste.append(("beenden", how))
    d.change_setting = lambda what, value: d.feste.append(("einstellen", what, value)) or ""
    d.listening_mode = lambda m: d.feste.append(("ohr", m)) or ""
    return d


def test_satzende_geht_an_den_auftrag():
    d = mini_dirigent()
    d.take_sentence("Morph, öffne den Rechner und rechne", False, 0.4, False, sentence_end=123.5, how="mitschrift", number=4)
    assert d.auftraege == [("öffne den Rechner und rechne", 123.5)]
    d.take_sentence("Öffne den Kalender bitte", True)  # getippt oder ohne Angabe: kein Satzende
    assert d.auftraege[-1][1] is None


def test_hauptprogramm_reicht_satzende_durch():
    quelle = main_code()
    assert "sentence_end=rest[1] if len(rest) > 1 else None" in quelle and "number=rest[3] if len(rest) > 3 else None" in quelle
    assert "self.tools.task.sentence_ended_at = sentence_end" in quelle
    assert "on_part=self.partial_sentence, on_pause=self.pause_in_sentence" in quelle
    assert "'Grafikkarte' in how" in quelle  # Mitschreiben nur auf der Grafikkarte


# -- 2./3. Ohr: Mitschreiben und Satzende ---------------------------------------------------------------------------------
class Erkenner:
    """Wie faster-whisper: transcribe gibt (Segmente, Info). text(n) bestimmt den Text aus der Länge des Tons."""
    def __init__(self, text=lambda n: "Morph öffne den Rechner"):
        self.text, self.aufrufe = text, []

    def transcribe(self, ton, **kw):
        self.aufrufe.append(len(ton))
        return [N(text=self.text(len(ton)), no_speech_prob=0.0)], None


def ohr_mit(bloecke, text=lambda n: "Morph öffne den Rechner", mitschreiben=True, sofort=True):
    """bloecke: Liste (Lautstärke, Taste). Jeder Block ist 30 ms auf einer festen Uhr. sofort: ein bestelltes Teilstück ist
    sofort erkannt (wie eine schnelle Grafikkarte)."""
    zustand, uhr = {"an": False}, Uhr(500.0)
    o = hearing.Ear(Erkenner(text), {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "weckwoerter": ["morph", "dirigent"]},
                lambda: zustand["an"])
    o.listening.set()
    o._clock = uhr
    o.transcribes_along = mitschreiben
    o.bestellt, o.pausen, o.teile, o.enden = [], [], [], []
    o.on_pause = lambda mit, eigen, nr: o.pausen.append((mit, eigen, nr, uhr.t))
    o.on_part = lambda text, mit, eigen, nr: o.teile.append((text, mit, eigen, nr))
    echt = o._order_part

    def bestellen(stueck, pause, eigen):
        echt(stueck, pause, eigen)
        with o._lock:
            job, o._part_job = o._part_job, None
        o.bestellt.append(job)
        if sofort:
            o._recognise_part(job)
    o._order_part = bestellen
    weiter = o._hand_over

    def weiter_mit_zeit(ton, mit, eigen=False):
        o.enden.append({"t": uhr.t, "n": len(ton), "mit": mit, **(o._end_info or {})})
        weiter(ton, mit, eigen)
    o._hand_over = weiter_mit_zeit

    def naechster():
        if not bloecke:
            raise SystemExit
        wert, an = bloecke.pop(0)
        zustand["an"] = an
        uhr.t += BLOCK_S
        return np.full(480, wert, np.float32)
    o._sound = N(get=naechster)
    with pytest.raises(SystemExit):
        o._loop()
    return o


SPRECHEN = [(0.05, False)] * 40  # 1.2 s
STILL = [(0.0, False)] * 40


@pytest.mark.parametrize("text,fertig", [
    ("Morph, öffne den Rechner.", True), ("Öffne den Rechner und rechne 27 mal 14", True), ("Öffne den Rechner und", False),
    ("Öffne den Rechner und.", False), ("Rechne 27 mal", False), ("Schreib eine Mail an", False), ("Öffne Spotify", False),
    ("Morph", False), ("Morph, öffne", False), ("Öffne den Rechner,", False), ("Öffne den Rechner ...", False),
    ("Zeig mir das Wetter für morgen", True), ("Mach das Fenster mit dem", False), ("Spiel Musik von Queen bitte", True)])
def test_klingt_fertig(text, fertig):
    assert hearing.sounds_finished(text, ("morph",)) is fertig


def test_satzende_kurz_wenn_es_fertig_klingt():
    o = ohr_mit(SPRECHEN + STILL)
    assert len(o.enden) == 1 and len(o.bestellt) == 1 and o.bestellt[0]["pause"]
    e = o.enden[0]
    assert hearing.END_SHORT_S - 1e-6 < e["t"] - e["satzende"] < hearing.END_SHORT_S + 2 * BLOCK_S  # 0.45 statt 0.8 s
    assert e["uebernehmen_n"] == o.bestellt[0]["n"]


@pytest.mark.parametrize("text", ["Morph öffne den Rechner und", "Morph", "Öffne Spotify"])
def test_satzende_wie_bisher_wenn_er_wohl_weiterspricht(text):
    o = ohr_mit(SPRECHEN + STILL, text=lambda n: text)
    e = o.enden[0]
    assert hearing.END_S < e["t"] - e["satzende"] < hearing.END_S + 2 * BLOCK_S


def test_satzende_wie_bisher_wenn_das_teilstueck_noch_nicht_erkannt_ist():
    o = ohr_mit(SPRECHEN + STILL, sofort=False)
    e = o.enden[0]
    assert hearing.END_S < e["t"] - e["satzende"] < hearing.END_S + 2 * BLOCK_S


def test_auf_dem_prozessor_kein_mitschreiben():
    o = ohr_mit(SPRECHEN + STILL, mitschreiben=False)
    e = o.enden[0]
    assert o.bestellt == [] and o.pausen == [] and e["uebernehmen_n"] is None
    assert hearing.END_S < e["t"] - e["satzende"] < hearing.END_S + 2 * BLOCK_S
    assert abs(e["satzende"] - (500.0 + 40 * BLOCK_S)) < 1e-6  # Satzende ist der letzte Sprachblock, nicht das Schneiden


def test_fruehes_teilstueck_und_pausen():
    """Ein frühes Teilstück nach 1.5 s (für "Stopp" und "Morph" am Anfang), dann eines je Pause nach neuer Sprache.
    Jedes Teilstück ist die ganze Aufnahme bis dahin, nie ein Stück davon."""
    lang = [(0.05, False)] * 60 + [(0.0, False)] * 8 + [(0.05, False)] * 20 + STILL
    o = ohr_mit(lang, text=lambda n: "Öffne den Rechner und")
    arten = [(j["pause"], j["n"]) for j in o.bestellt]
    assert [a for a, _ in arten] == [False, True, True]
    assert arten[0][1] == 50 * 480 and arten[1][1] == 67 * 480 and arten[2][1] == 95 * 480
    assert all(len(j["ton"]) == j["n"] for j in o.bestellt)
    assert len(o.pausen) == 2 and len(o.teile) == 3 and o.enden[0]["n"] == (60 + 8 + 20 + 27) * 480


def test_endergebnis_ist_das_teilstueck_wenn_danach_nichts_mehr_kam():
    o = ohr_mit(SPRECHEN + STILL)
    job = o._to_recognise.get_nowait()
    vorher = len(o.recogniser.aufrufe)
    o._recognise_end(job)
    text, mit, sek, eigen, satzende, wie, nr = o.sentences.get_nowait()
    assert (text, wie) == ("Morph öffne den Rechner", "mitschrift") and len(o.recogniser.aufrufe) == vorher  # nicht nochmals
    assert satzende == o.enden[0]["satzende"] and nr == job["nr"]


def test_leises_nach_dem_teilstueck_heisst_ganz_neu_erkennen():
    """Gleich gut wie bisher: Ist nach dem Teilstück auch nur Leises zu hören (unter der Sprachschwelle, ein leises Wort am
    Schluss), wird die ganze Aufnahme wie früher einmal erkannt."""
    leise = [(0.0, False)] * 8 + [(0.014, False)] * 5  # über dem Grundrauschen, unter der Sprachschwelle
    o = ohr_mit(SPRECHEN + leise + STILL)
    e = o.enden[0]
    assert e["uebernehmen_n"] is None and hearing.END_S < e["t"] - e["satzende"]
    job = o._to_recognise.get_nowait()
    o._recognise_end(job)
    assert o.sentences.get_nowait()[5] == "ganz" and o.recogniser.aufrufe[-1] == len(job["ton"])


def test_neue_sprache_nach_dem_teilstueck_heisst_ganz_neu_erkennen():
    o = ohr_mit(SPRECHEN + [(0.0, False)] * 8 + [(0.05, False)] * 3 + STILL, sofort=False)
    job = o._to_recognise.get_nowait()
    o._part_done = {"nr": job["nr"], "n": o.bestellt[0]["n"], "text": "Morph öffne den Rechner"}  # das alte Teilstück
    o._recognise_end(job)
    assert o.sentences.get_nowait()[5] == "ganz"


def test_mit_taste_loslassen_ist_das_satzende_und_meldet_die_pause():
    bloecke = [(0.05, True)] * 40 + [(0.0, True)] * 10 + [(0.0, False)]
    o = ohr_mit(bloecke)
    e = o.enden[0]
    assert e["mit"] is True and abs(e["satzende"] - (500.0 + 51 * BLOCK_S)) < 1e-6  # das Loslassen
    assert [p[0] for p in o.pausen] == [True, True]  # Pause beim Sprechen und das Loslassen: Bild vorbereiten
    assert e["uebernehmen_n"] == o.bestellt[-1]["n"]


def test_mit_taste_ohne_pause_ganz_erkennen():
    o = ohr_mit([(0.05, True)] * 40 + [(0.0, False)])
    assert o.enden[0]["uebernehmen_n"] is None


def test_erkenner_nimmt_endergebnisse_zuerst_und_verwirft_alte_teilstuecke():
    o = hearing.Ear(Erkenner(), {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: False)
    o._recording = {"nr": 5}
    o._part_job = {"nr": 5, "x": 1}
    o._to_recognise.put({"nr": 4})
    assert o._next_job() == ("ende", {"nr": 4})
    assert o._next_job() == ("teil", {"nr": 5, "x": 1})
    o._part_job = {"nr": 4}  # die Aufnahme 4 ist längst zu Ende
    threading.Timer(0.2, lambda: (o._to_recognise.put({"nr": 6}), o._wake_up.set())).start()
    assert o._next_job() == ("ende", {"nr": 6}) and o._part_job is None


def test_bestellen_wartet_nie():
    """Das Ohr bestellt nur (ein Platz, das Neueste gewinnt); erkannt wird im eigenen Faden."""
    o = hearing.Ear(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: False)
    o._new(False)
    for n in range(3):
        o._recording["n"] = (n + 1) * 480
        o._order_part([np.zeros((n + 1) * 480, np.float32)], True, False)
    assert o._part_job["n"] == 3 * 480 and o._wake_up.is_set()


# -- 5./6. Hauptprogramm: Teilstücke geben nur Notstopp und Bild ------------------------------------------------------------
def test_stopp_im_mitgeschriebenen_haelt_sofort_an_und_nur_einmal():
    d = mini_dirigent(beschaeftigt=True)
    d.partial_sentence("Stopp, mach das", False, False, 7)
    assert d.stop.is_set() and any(z["ereignis"] == "notstopp_frueh" for z in d.log.lines)
    d.stop.clear()
    d.partial_sentence("Stopp, mach das anders", False, False, 7)  # dieselbe Aufnahme: nicht nochmals
    assert not d.stop.is_set()
    d._sentence_number = 7
    d._handle_sentence("Stopp", False)  # Endergebnis derselben Aufnahme
    assert not d.stop.is_set()
    d._sentence_number = 8
    d._handle_sentence("Stopp", False)  # eine neue Aufnahme
    assert d.stop.is_set()


@pytest.mark.parametrize("text,taste,eigen,spricht,soll", [
    ("Stopp", False, True, False, False),  # eigene Stimme (Nachhall)
    ("Stopp", False, False, True, False),  # er spricht gerade, ohne Taste: vielleicht er selbst
    ("Stopp", True, False, True, True),  # mit Taste immer der Nutzer
    ("Stopp", False, False, False, True),
    ("Morph, stopp", False, False, False, True),
    ("Halt das Fenster fest", False, False, False, False),
    ("Hör auf Morph zu hören", False, False, False, False),
    ("Bitte nicht stoppen", False, False, False, False),
    ("Öffne den Rechner", True, False, False, False)])
def test_frueher_stopp_nie_aus_der_eigenen_stimme(text, taste, eigen, spricht, soll):
    d = mini_dirigent(beschaeftigt=True)
    if spricht:
        d.voice.speaking.set()
        d.voice.sounding.set()
    d.partial_sentence(text, taste, eigen, 1)
    assert d.stop.is_set() is soll


def test_frueher_stopp_nur_wenn_etwas_laeuft():
    d = mini_dirigent(beschaeftigt=False)
    d.partial_sentence("Stopp die Musik", False, False, 1)
    assert not d.stop.is_set()
    d.approval_card.open = True  # eine Karte wartet: Stopp schliesst sie
    d.partial_sentence("Stopp", False, False, 2)
    assert d.stop.is_set()


FESTE = ["Schlaf", "Dirigent beenden", "Alles beenden", "Wisch weg", "Hör immer zu", "Nur noch auf Morph", "Nimm Opus",
         "Schalte auf das Abo", "Abschicken", "Verwerfen", "Schwarm zu", "Was hat das gekostet",
         "Öffne den Rechner", "Morph, schlaf", "Morph, abschicken"]


@pytest.mark.parametrize("modus", ["morph", "immer"])
@pytest.mark.parametrize("offen", [False, True])
@pytest.mark.parametrize("taste", [False, True])
def test_feste_befehle_nie_aus_teilstuecken(modus, offen, taste):
    """Feste Befehle, Aufträge und die Karte ("abschicken") gibt es nur aus dem Endergebnis, nie aus dem Mitgeschriebenen."""
    d = mini_dirigent(modus)
    d.approval_card.open = offen
    d._handle_sentence = lambda *a, **kw: d.saetze_direkt.append(a)
    d.take_sentence = lambda *a, **kw: d.saetze_direkt.append(a)
    for nr, text in enumerate(FESTE):
        d.partial_sentence(text, taste, False, nr)
    assert d.auftraege == [] and d.feste == [] and d.saetze_direkt == [] and d.card_mail.empty()
    assert not d.figure.asleep and d.config["ohr"]["modus"] == modus and not d.stop.is_set()


@pytest.mark.parametrize("text,taste,modus,eigen,soll", [
    ("Morph, öffne den", False, "morph", False, True), ("Öffne den Rechner", False, "morph", False, False),
    ("Öffne den Rechner", True, "morph", False, True), ("Öffne den Rechner", False, "immer", False, True),
    ("Öffne den Rechner", False, "immer", True, False), ("Vielen Dank.", False, "immer", False, False)])
def test_erstes_bild_wenn_ein_auftrag_wahrscheinlich_ist(text, taste, modus, eigen, soll):
    d = mini_dirigent(modus)
    d.partial_sentence(text, taste, eigen, 3)
    assert bool(d.ahead) is soll


def test_erstes_bild_nie_waehrend_eines_auftrags():
    d = mini_dirigent(beschaeftigt=True)
    d.partial_sentence("Morph, öffne den Rechner", True, False, 1)
    d.pause_in_sentence(True, False, 1)
    assert d.ahead == []


def test_pause_bereitet_das_bild_vor():
    d = mini_dirigent("morph")
    d.pause_in_sentence(False, False, 4)  # niemand hat "Morph" gesagt
    assert d.ahead == []
    d.partial_sentence("Morph öffne den", False, False, 4)
    d.pause_in_sentence(False, False, 4)
    d.pause_in_sentence(True, False, 9)  # Sprechtaste losgelassen
    assert len(d.ahead) == 3
    d.config["gehirn"]["vorab_bild"] = False
    d.pause_in_sentence(True, False, 10)
    assert len(d.ahead) == 3


# -- 4. Erstes Bild schon beim Sprechen ------------------------------------------------------------------------------------
class Augen(at.Augen):
    """Augen mit vorab, zeiger_schirm und unveraendert."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.zeiger, self.gleich, self.vorab_bilder, self.number = 0, True, 0, 0

    def pointer_screen(self): return self.zeiger
    def follow_pointer(self): self.number = self.zeiger
    def image(self, nr=None):
        self.number = self.number if nr is None else nr
        self.bilder += 1
        return b"\xff\xd8neu", ScreenView.of(*self.schirme[self.number])
    def ahead(self, nr):
        self.vorab_bilder += 1
        return b"\xff\xd8vorab", ScreenView.of(*self.schirme[nr]), ("merkmal", nr)
    def is_unchanged(self, nr, abbild, merkmal): return self.gleich and merkmal == ("merkmal", nr)


def test_vorab_bild_wird_genommen_wenn_frisch_und_gleich():
    uhr = Uhr()
    w = werkzeuge(Augen(), uhr)
    w.hands.open = [N(process="calc.exe", title="Rechner")]
    w.prepare()
    w.hands.open = [N(process="notepad.exe", title="Editor")]  # danach: zählt nicht, die Lage gehört zum Bild
    uhr.t += EARLY_MAX_S - 0.1
    assert w.first_image() == b"\xff\xd8vorab" and w.eyes.bilder == 0
    assert w.view == ScreenView.of(0, 0, 2560, 1440) and w.first_window_text() == "calc.exe: Rechner"
    assert w.first_window_text() == "notepad.exe: Editor"  # nur einmal
    assert w.first_image() == b"\xff\xd8neu"  # ein vorab gemachtes Bild gilt nur einmal


@pytest.mark.parametrize("was,grund", [("alt", "zu alt"), ("schirm", "anderer Bildschirm"), ("geaendert", "Bildschirm geändert")])
def test_vorab_bild_wird_neu_gemacht(was, grund):
    uhr = Uhr()
    augen = Augen(schirme=((0, 0, 2560, 1440), (2560, 0, 1920, 1080)))
    w = werkzeuge(augen, uhr)
    p = w.log
    w.prepare()
    if was == "alt":
        uhr.t += EARLY_MAX_S + 0.1
    elif was == "schirm":
        augen.number = 1  # die Maus ist inzwischen auf dem anderen Bildschirm (schirm_melden)
    else:
        augen.gleich = False
    assert w.first_image() == b"\xff\xd8neu" and augen.bilder == 1
    assert any(z["ereignis"] == "vorab_bild" and z.get("grund") == grund for z in p.lines)


def test_vorbereiten_im_hintergrund_wartet_nie_und_der_auftrag_wartet_kurz():
    augen = Augen()
    w = werkzeuge(augen)
    los = threading.Event()
    echt = augen.ahead
    augen.ahead = lambda nr: (los.wait(2), echt(nr))[1]
    t = time.monotonic()
    w.prepare_in_background()
    w.prepare_in_background()  # läuft schon: kein zweiter Faden
    assert time.monotonic() - t < 0.1
    threading.Timer(0.1, los.set).start()
    assert w.first_image() == b"\xff\xd8vorab" and augen.vorab_bilder == 1


def test_api_weg_schickt_das_vorab_bild_als_erstes(tmp_path):
    augen = Augen()
    w = werkzeuge(augen)
    w.prepare()
    k = at.Klient(at.antwort(at.text("Erledigt.")))
    hirnmodul.ApiBrain(k, w, K, costs.CostBook(tmp_path / "k.json", 1, 5, 40), w.log).run_task("Was siehst du?")
    erste = k.anfragen[0]["messages"][0]["content"]
    assert erste[0]["type"] == "image" and base64.b64decode(erste[0]["source"]["data"]) == b"\xff\xd8vorab"
    assert augen.bilder == 0
    assert "kein `screenshot`" in hirnmodul.SYSTEM


# -- Schwärzung im vorab gemachten Bild (echte Augen mit nachgebautem mss und PIL) ----------------------------------------
class Schirm:
    """Ein nachgebauter Bildschirm 800x600: Pixel als Bytes, dazu die Fensterliste."""
    def __init__(self):
        self.pixel = bytearray(800 * 600 * 4)
        self.fenster = [N(hwnd=2, process="notepad.exe", title="Editor", left=0, top=0, right=500, bottom=400, minimized=False)]
        self.waehrend = None  # wird während des Fotos aufgerufen (ein Fenster geht auf)


def falsche_module(schirm: Schirm):
    class Roh:
        def __init__(self, b, h):
            self.size, self.bgra = (b, h), bytes(schirm.pixel)

    class Mss:
        monitors = [{"left": 0, "top": 0, "width": 1600, "height": 600}, {"left": 0, "top": 0, "width": 800, "height": 600},
                    {"left": 800, "top": 0, "width": 800, "height": 600}]
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def grab(self, r):
            if schirm.waehrend:
                schirm.waehrend()
            return Roh(r["width"], r["height"])

    class Bild:
        def __init__(self, size, ops):
            self.size, self.ops = size, ops
            self.width, self.height = size
        def resize(self, size, *a, **kw): return Bild(size, self.ops + [["verkleinert", list(size)]])
        def save(self, puffer, art, quality=None): puffer.write(json.dumps({"size": self.size, "ops": self.ops}).encode())

    class Stift:
        def __init__(self, bild): self.bild = bild
        def rectangle(self, r, fill=None): self.bild.ops.append(["schwarz", list(r), fill])

    mss = types.ModuleType("mss")
    mss.mss = Mss
    image = types.ModuleType("PIL.Image")
    image.LANCZOS = 1
    image.frombytes = lambda mode, size, daten, *a: Bild(size, [["roh", hashlib.md5(daten).hexdigest()]])
    draw = types.ModuleType("PIL.ImageDraw")
    draw.Draw = Stift
    pil = types.ModuleType("PIL")
    pil.Image, pil.ImageDraw = image, draw
    return {"mss": mss, "PIL": pil, "PIL.Image": image, "PIL.ImageDraw": draw}


@pytest.fixture
def echte_augen(monkeypatch):
    schirm = Schirm()
    for name, modul in falsche_module(schirm).items():
        monkeypatch.setitem(sys.modules, name, modul)
    from morph.desktop.eyes import Eyes as EchteAugen
    augen = EchteAugen(lambda: list(schirm.fenster), K.rules, lambda: (10, 10))
    return augen, schirm


KEEPASS = N(hwnd=9, process="keepass.exe", title="Datenbank - KeePass", left=100, top=100, right=400, bottom=300, minimized=False)


def schwarz(jpeg: bytes) -> list:
    return [op[1] for op in json.loads(jpeg)["ops"] if op[0] == "schwarz"]


def test_vorab_bild_hat_dieselbe_schwaerzung(echte_augen):
    augen, schirm = echte_augen
    schirm.fenster.insert(0, KEEPASS)
    jpeg, a = augen.image(0)
    vorab, a2, merkmal = augen.ahead(0)
    assert vorab == jpeg and a2 == a and schwarz(vorab) == [[98, 98, 402, 302]] * 2
    w = werkzeuge(augen)
    w.prepare()
    augen.follow_pointer()
    erst = w.first_image()
    assert erst == jpeg and schwarz(erst) == [[98, 98, 402, 302]] * 2
    assert any(z["ereignis"] == "vorab_bild" and z.get("genutzt") for z in w.log.lines)


def test_gesperrtes_fenster_nach_dem_vorab_bild_heisst_neues_bild(echte_augen):
    """Geht nach dem vorab gemachten Bild ein gesperrtes Fenster auf (die Pixel bleiben hier gleich, um die Fensterprüfung
    allein zu prüfen), nimmt der Auftrag ein neues Bild, und darin ist das Fenster schwarz."""
    augen, schirm = echte_augen
    w = werkzeuge(augen)
    w.prepare()
    assert schwarz(w._early["jpeg"]) == []
    schirm.fenster.insert(0, KEEPASS)
    augen.follow_pointer()
    jpeg = w.first_image()
    assert schwarz(jpeg) == [[98, 98, 402, 302]] * 2
    assert any(z["ereignis"] == "vorab_bild" and z.get("grund") == "Bildschirm geändert" for z in w.log.lines)


def test_geaenderte_pixel_heissen_neues_bild(echte_augen):
    augen, schirm = echte_augen
    vorab, a, merkmal = augen.ahead(0)
    assert augen.is_unchanged(0, a, merkmal)
    schirm.pixel[: len(schirm.pixel) // 2] = b"\x80" * (len(schirm.pixel) // 2)  # ein neues Fenster, ein Video
    assert not augen.is_unchanged(0, a, merkmal)


def test_fenster_aendern_sich_waehrend_des_fotos(echte_augen):
    augen, schirm = echte_augen
    schirm.waehrend = lambda: schirm.fenster.insert(0, KEEPASS)
    jpeg, a, merkmal = augen.ahead(0)
    schirm.waehrend = None
    assert merkmal is None and not augen.is_unchanged(0, a, merkmal)
    assert schwarz(jpeg) == [[98, 98, 402, 302]]  # das Fenster aus der Liste danach ist trotzdem schwarz


def test_vorab_stellt_den_bildschirm_des_dirigenten_nicht_um(echte_augen):
    augen, _ = echte_augen
    augen.number = 0
    augen.ahead(1)
    assert augen.number == 0 and augen.screen(1) == (800, 0, 800, 600) and augen.screen() == (0, 0, 800, 600)


# -- Stoppuhr für ein Video ---------------------------------------------------------------------
@pytest.mark.parametrize("satz,an", [("Stoppuhr an", "an"), ("Stoppuhr aus", "aus"), ("Stopuhr an.", "an"), ("Starte die Stoppuhr", "an"),
                                      ("Zeig die Stoppuhr", "an"), ("Stoppuhr weg", "aus"), ("Versteck die Stoppuhr", "aus"),
                                      ("Schalte die Stoppuhr aus", "aus"), ("Stop-Uhr ein", "an")])
def test_stoppuhr_befehl(satz, an):
    b = understanding.understand(satz)
    assert (b.kind, b.parts) == ("stoppuhr", (an,)) and not understanding.stop_at_start(satz)  # nie ein Notstopp


@pytest.mark.parametrize("satz", ["Stell eine Stoppuhr auf fünf Minuten", "Stoppuhr", "Öffne die Stoppuhr-App"])
def test_stoppuhr_nur_ganze_saetze(satz):
    assert understanding.understand(satz).kind != "stoppuhr"


def uhr_post(d):
    return [x for x in d.stage.post if x.get("art") == "stoppuhr"]


def test_stoppuhr_zeigt_dieselbe_zahl_wie_das_protokoll(tmp_path):
    """Eine Quelle: Die Zahl, bei der die Stoppuhr anhält, ist bis_aktion_s im Eintrag tempo und in der Liste."""
    uhr = Uhr(200.0)
    w = werkzeuge(uhr=uhr)
    p = EventLog(tmp_path / "p.jsonl")
    w.log = p
    d = mini_dirigent()
    d.tools, d.log = w, p
    w.brain.on_first_action = d._halt_stopwatch
    assert "Stoppuhr an" in d.stopwatch(True)
    d._sentence_number = 3
    w.task.sentence_ended_at = 198.766  # Der Nutzer hörte vor 1.234 s auf zu sprechen

    class Klient(at.Klient):
        def stream(self, **kw):
            uhr.t += 0.9  # Claude denkt
            return super().stream(**kw)
    k = Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.text("Fertig.")))
    d._start_stopwatch(w.task.sentence_ended_at)
    assert uhr_post(d)[-1]["zustand"] == "laeuft" and abs(uhr_post(d)[-1]["seit_ms"]) >= 0
    e = hirnmodul.ApiBrain(k, w, K, costs.CostBook(tmp_path / "k.json", 1, 5, 40), p).run_task("Rechne 27 mal 14")
    halt = [x for x in uhr_post(d) if x["zustand"] == "halt"]
    tempo = next(z for z in p.lines if z["ereignis"] == "tempo")
    assert halt[0]["wert"] == tempo["bis_aktion_s"] == 2.13  # 200.9 - 198.766, beim Beginn des Klicks
    d._stopwatch_result("Rechne 27 mal 14", e)
    letzte = uhr_post(d)[-1]
    assert letzte["zustand"] == "halt" and letzte["wert"] == 2.13 and letzte["liste"] == [{"text": "Rechne 27 mal 14", "s": 2.13, "fertig": True}]
    assert letzte["median"] == 2.13 and letzte["anzahl"] == 1
    zeilen = report.read_entries(tmp_path / "p.jsonl")
    assert "Median 2.13 s" in report.measurement_text(zeilen)


def test_stoppuhr_laeuft_ab_dem_satzende_und_bricht_ab_ohne_auftrag():
    d = mini_dirigent("morph")
    d.stopwatch(True)
    d.sentence_ended(False, False, 4, time.monotonic())  # ohne "Morph": vielleicht nicht an ihn gerichtet
    assert uhr_post(d)[-1]["zustand"] == "bereit"
    d.sentence_ended(True, False, 5, time.monotonic() - 0.3)  # Sprechtaste losgelassen vor 0.3 s
    assert uhr_post(d)[-1]["zustand"] == "laeuft" and uhr_post(d)[-1]["seit_ms"] >= 300
    d.take_sentence("Wisch weg", True, 0.2, False, sentence_end=time.monotonic() - 0.5, number=5)  # fester Befehl: kein bis_aktion_s
    assert uhr_post(d)[-1]["zustand"] == "bereit" and d.auftraege == []
    d.sentence_ended(False, True, 6, time.monotonic())  # eigene Stimme
    assert uhr_post(d)[-1]["zustand"] == "bereit"


def test_stoppuhr_aus_und_ohne_stoppuhr_nichts():
    d = mini_dirigent()
    d.sentence_ended(True, False, 1, time.monotonic())
    d._halt_stopwatch(1.0)
    assert uhr_post(d) == []
    d.stopwatch(True)
    assert d.stopwatch(False) == "Stoppuhr aus." and uhr_post(d)[-1] == {"art": "stoppuhr", "an": False}
    assert [z["an"] for z in d.log.lines if z["ereignis"] == "stoppuhr"] == [True, False]


def zeile(ereignis, **daten):
    return {"zeit": "2026-12-21T19:02:00.000+01:00", "ereignis": ereignis, **daten}


def test_bericht_messung():
    alle = [zeile("tempo", bis_aktion_s=9.0), zeile("ende", art="fertig", usd=0.5),  # vor "Stoppuhr an": zählt nicht
            zeile("stoppuhr", an=True),
            zeile("tempo", bis_aktion_s=2.1), zeile("ende", art="fertig", usd=0.03, sekunden=8.0),
            zeile("tempo", weg="abo", bis_aktion_s=1.5), zeile("ende", art="fertig", usd=0.0, weg="abo", abo_kosten_usd=0.06, sekunden=6.0),
            zeile("tempo", bis_aktion_s=3.3), zeile("ende", art="fehler", usd=0.01, sekunden=4.0),
            zeile("tempo"), zeile("ende", art="fertig", usd=0.02, sekunden=3.0),  # getippt: ohne Satzende
            zeile("stoppuhr", an=False),
            zeile("tempo", bis_aktion_s=0.1), zeile("ende", art="fertig", usd=0.9)]  # nach "Stoppuhr aus": zählt nicht
    m = report.measurement_text(alle)
    assert m.startswith("Messung seit Stoppuhr an (21.12. 19:02): 4 Aufträge, 3 fertig.")
    assert "Median 2.10 s (3 Werte, kürzester 1.50 s, längster 3.30 s)" in m
    assert "über die API (gebucht): im Schnitt 0.020 USD" in m and "Gegenwert laut Claude Code" in m and "0.060 USD" in m
    assert "  2. fertig, bis zur ersten Aktion 1.50 s, gesamt 6.0 s, abo, Gegenwert 0.060 USD" in m
    assert "ohne Satzende" in m
    assert "fehlt \"Stoppuhr an\"" in report.measurement_text([zeile("ende", art="fertig")])


def test_bericht_messung_auf_der_kommandozeile(tmp_path, monkeypatch, capsys):
    from morph import __main__ as haupt
    (tmp_path / "protokoll-2026-12.jsonl").write_text("\n".join(json.dumps(z) for z in [
        zeile("stoppuhr", an=True), zeile("tempo", bis_aktion_s=2.0), zeile("ende", art="fertig", usd=0.04)]), encoding="utf-8")
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    monkeypatch.setattr(configuration, "read_leniently", lambda wurzel=None: {"ohr": {"sprache": "de"}})  # haupt() liest sonst einstellungen.toml
    assert haupt.main(["bericht", "messung"]) == 0
    assert "1 Aufträge, 1 fertig" in capsys.readouterr().out
    assert haupt.main(["bericht", "2"]) == 0 and haupt.main(["bericht", "quatsch"]) == 2


def test_buehne_kennt_die_stoppuhr():
    web = configuration.ROOT / "morph" / "web"
    js, css, html = ((web / n).read_text(encoding="utf-8") for n in ("buehne.js", "buehne.css", "buehne.html"))
    assert "stoppuhr: setStopwatch" in js and 'id="stoppuhr"' in html and "textContent" in js
    assert "#stoppuhr{" in css and "pointer-events:none" in css.split("#stoppuhr{")[1].split("}")[0]


def test_ohr_meldet_aufnahmen_ohne_satz():
    """Die Stoppuhr startet beim Satzende, bevor feststeht, ob ein Satz herauskommt: Das Ohr meldet, wenn keiner kommt."""
    o = ohr_mit(SPRECHEN + STILL, text=lambda n: "", mitschreiben=False)
    leer = []
    o.on_nothing = leer.append
    o._recognise_end(o._to_recognise.get_nowait())  # die Erkennung liefert nichts
    assert o.sentences.empty() and leer == [o.enden[0]["nr"]]
    o._end_info = {"nr": 9}
    o._hand_over(np.zeros(1000, np.float32), True)  # Taste nur angetippt: unter 0.3 s
    assert leer[-1] == 9


def test_stoppuhr_hoert_auf_wenn_kein_satz_kommt():
    d = mini_dirigent("immer")
    d.stopwatch(True)
    d.sentence_ended(False, False, 3, time.monotonic())
    assert uhr_post(d)[-1]["zustand"] == "laeuft"
    d.no_sentence(2)  # eine andere Aufnahme
    assert uhr_post(d)[-1]["zustand"] == "laeuft"
    d.no_sentence(3)
    assert uhr_post(d)[-1]["zustand"] == "bereit"
    quelle = main_code()
    assert "on_end=self.sentence_ended, on_nothing=self.no_sentence" in quelle
