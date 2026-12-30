"""Schon beim Reden, die ganze Kette (24.12.: "Öffne Spotify und dann ..." öffnete beim Nutzer nichts): echtes Ohr, echtes Hauptprogramm, mit seinen Einstellungen (ohne Taste, mit Namen, Karten nur
bei Wichtigem). Nachgebaut sind nur Mikrofon, Uhr und Whisper: Es braucht für jedes Stück so lange wie seine Grafikkarte und versteht, was bis dahin gesagt war."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.audio import hearing  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from test_austausch import hoert_mit  # noqa: E402

GPU_S = 0.25  # ein kurzes Stück auf seiner Karte (Protokoll 24.12.: erkennung_s 0.22 bis 0.34)
JE_S = 14  # so viele Zeichen spricht er in der Sekunde


class Mikrofon:
    """verlauf: Text mit | für eine Atempause von 0.25 s, dann wird weitergesprochen."""
    def __init__(self, d, satz, taste=False, gpu_s=GPU_S):
        self.d, self.t, self.gpu_s, self.key, self.an = d, 100.0, gpu_s, taste, False
        self.zeichen, self.laut = [], []  # je Block: was bis dahin gesagt ist, und wie laut
        n = 0
        for i, teil in enumerate(satz.split("|")):
            for _ in range(8 if i else 0):
                self.zeichen.append(n), self.laut.append(0.0)
            for k in range(round(len(teil) / JE_S / 0.03)):
                n += JE_S * 0.03
                self.zeichen.append(n), self.laut.append(0.05 if k % 10 else 0.0)  # zwischen den Silben ist es kurz leise, sonst hielte das Ohr es für ein Rauschen
        self.satz, self.i, self.laeuft = satz.replace("|", ""), 0, None
        self.gesprochen_s = len(self.zeichen) * 0.03
        k = d.config["ohr"]
        o = self.o = hearing.Ear(N(), k, lambda: self.an, speaking=d.voice.speaking, sounding=d.voice.sounding, on_part=d.partial_sentence, on_pause=lambda *a: None, on_nothing=lambda nr: None)
        o._clock, o.transcribes_along, o.on_name = (lambda: self.t), True, d.called
        o.may_interrupt = lambda: d.voice.speaking.is_set() or d.is_busy()
        o._transcribe = lambda ton, for_name=False: self.bis(len(ton))
        o.listening.set()
        d.ear, self.stand, self.auf = o, (0.004, [], 0.0, False, 0.0, False), None

    def bis(self, n):
        """Was Whisper aus so viel Ton macht: ganze Wörter, und am Schluss ein Punkt, wie immer."""
        if round(n / 480) >= len(self.zeichen):
            return self.satz
        text = self.satz[:round(self.zeichen[round(n / 480) - 1])].rsplit(" ", 1)[0]
        return text + ("" if not text or text[-1] in ".!?" else "...")

    def hear(self, nachher_s=1.2):
        """Bis nach dem Satz. Gibt, wann (Sekunden ab dem ersten Ton) das Programm aufging; None: gar nicht."""
        d, o = self.d, self.o
        for i in range(len(self.laut) + round(nachher_s / 0.03)):
            self.t += 0.03
            self.an = self.key and i < len(self.laut) + 5
            self.stand = o._take_block(np.full(480, self.laut[i] if i < len(self.laut) else 0.0, np.float32), *self.stand)
            if self.laeuft is not None and self.t >= self.laeuft[0]:
                _, art, job = self.laeuft
                self.laeuft = None
                {"ende": o._recognise_end, "teil": o._recognise_part, "weck": o._recognise_name}[art](job)
                if art == "ende":
                    o._count(job, -1)
            if self.laeuft is None and (o._name_job or o._part_job or not o._to_recognise.empty()):
                a = o._recording
                if o._to_recognise.empty() and (a is None or a["nr"] != (o._name_job or o._part_job)["nr"]):
                    o._name_job = o._part_job = None
                else:
                    art, job = o._next_job()
                    self.laeuft = (self.t + self.gpu_s, art, job)
            f = getattr(d, "_early_start", None)
            if f is not None and f._thread is not None:
                f._thread.join(3)
            if self.auf is None and d.apps.auf:
                self.auf = round((i + 1) * 0.03, 2)
        return self.auf


SATZ = "Morph, öffne Spotify und dann such mir etwas Ruhiges zum Lernen"


def zeilen(d, was): return [z for z in d.log.lines if z["ereignis"] == was]


@pytest.mark.parametrize("satz", [SATZ, "Morph, öffne Spotify| und dann such mir etwas Ruhiges zum Lernen", "Morph,| öffne Spotify und dann| such mir etwas Ruhiges zum Lernen",
                                  "Morph, kannst du mir mal Spotify öffnen und dann etwas Ruhiges zum Lernen suchen", "Morph, okay, mach die Spotify App auf und spiel mir etwas Ruhiges zum Lernen"])
@pytest.mark.parametrize("taste", [False, True], ids=["name", "taste"])
def test_es_geht_auf_waehrend_er_noch_redet(bau, satz, taste):  # noqa: F811
    """Vorher: Wer flüssig redet und mit dem Namen beginnt, wurde bis zur ersten Pause nicht nochmals gehört, und es ging nie etwas auf."""
    d = hoert_mit(bau)
    m = Mikrofon(d, satz, taste)
    auf = m.hear()
    assert d.apps.auf == ["spotify"] and auf < m.gesprochen_s - 1.0 and zeilen(d, "frueh")[0]["stuecke"] >= 2


def test_ein_stopp_von_vorher_haelt_es_nicht_auf_einer_mittendrin_schon(bau):  # noqa: F811
    """Um 16:10:31 hielt er etwas an, um 16:12:27 kam sein Satz mit Spotify, dazwischen kein Auftrag: Der alte Stopp galt noch."""
    d = hoert_mit(bau)
    d.emergency_stop()
    d.began = lambda number=None: float("inf")  # die Uhr des Ohrs ist hier eine andere
    assert d.stop.is_set() and Mikrofon(d, SATZ).hear() is not None and d.apps.auf == ["spotify"]
    d = hoert_mit(bau)
    m = Mikrofon(d, SATZ)
    echt = d.partial_sentence
    m.o.on_part = lambda *a: (d.emergency_stop(), echt(*a))
    assert m.hear() is None


def test_erst_sein_name_dann_der_satz(bau):  # noqa: F811
    d = hoert_mit(bau)
    import time
    d._called_until = time.monotonic() + 8
    m = Mikrofon(d, SATZ.removeprefix("Morph, ").replace("öffne", "Öffne"))
    d.began = lambda number=None: time.monotonic()  # die Uhr des Ohrs ist hier eine andere
    assert m.hear() < m.gesprochen_s - 1.0
    d = hoert_mit(bau)  # ohne ihn davor: nichts
    assert Mikrofon(d, SATZ.removeprefix("Morph, ")).hear() is None


@pytest.mark.parametrize("satz", ["Morph, was steht heute im Kalender und was muss ich noch machen", "Morph, schreib Lea hallo und dann schick es ab"])
def test_andere_saetze_kosten_hoechstens_zwei_stuecke(bau, satz):  # noqa: F811
    d = hoert_mit(bau)
    m = Mikrofon(d, satz)
    teile, echt = [], m.o._recognise_part
    m.o._recognise_part = lambda job: (teile.append(job["pause"]), echt(job))
    m.hear()
    d._early_done(satz, False, m.o._number)
    assert len(teile) <= 3 and teile.count(True) == 1 and teile[-1] and d.apps.auf == [] and not zeilen(d, "frueh_nicht")  # höchstens zwei, bis klar ist, wie er beginnt, und die Pause am Schluss
    fertig = m.o.sentences.get_nowait()
    assert (fertig[0], fertig[5]) == (satz, "mitschrift")  # das Endergebnis ist weiter das Mitgeschriebene: Es kommt gleich schnell


@pytest.mark.parametrize("fall, grund", [("schon vorn", "ist schon vorn"), ("arbeitsbildschirm", "fester Arbeitsbildschirm"), ("immer", "Hör immer zu ist an"), ("aufnahme", "er nimmt einen Ablauf auf"),
                                         ("karte", "braucht eine Karte"), ("prozessor", "schreibt nicht mit")])
def test_geschieht_nichts_steht_im_protokoll_warum(bau, fall, grund):  # noqa: F811
    d, satz = hoert_mit(bau, modus="immer" if fall == "immer" else "morph"), SATZ
    if fall == "schon vorn":
        d.hands.open.append(N(hwnd=2, process="Spotify.exe", title="Spotify", left=0, top=0, right=9, bottom=9, minimized=False))
        d.hands.front_handle = lambda: 2
    elif fall == "arbeitsbildschirm":
        d.tools.fixed_screen = lambda monitore: 0
    elif fall == "aufnahme":
        d.recording = N()
    elif fall == "karte":
        d.apps.entries["powershell"] = "powershell.exe"
        satz = satz.replace("Spotify", "PowerShell")
    m = Mikrofon(d, satz)
    m.o.transcribes_along = fall != "prozessor"
    m.hear()
    d._early_done(m.satz, False, m.o._number)
    z = zeilen(d, "frueh_nicht")
    assert d.apps.auf == [] and [x["grund"] for x in z] == [grund] and "potify" not in str(z)
