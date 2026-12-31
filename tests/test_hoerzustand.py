"""Die Figur hört zu, sobald sein Name im laufenden Satz fiel, bis der Satz zu Ende ist (des Nutzers Fehler vom 23.12.: "Wenn man Morph sagt, kommt nicht der Hörzustand").
Ohr, Hauptprogramm und Figur sind echt. Nachgebaut sind Mikrofon, Uhr und Whisper: Es erkennt die Wörter, die bis dahin ganz gesagt sind, und braucht dafür 0.25 s
(am PC im Median 0.28 s für ganze Sätze, Protokoll vom 20. bis 22.12.)."""
import queue
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

from morph.audio import hearing
from morph.overlay.figure import Figure
from test_schnellstart import mini_dirigent

ERKENNT_S = 0.25


class Szene:
    """woerter: (von, bis, Wort) in Sekunden. Spielt Block für Block und merkt sich, was die Figur wann zeigt."""
    def __init__(self, monkeypatch, woerter, erkannt=None, mitschreiben=True, beschaeftigt=False, modus="morph"):
        self.t, self.woerter, self.erkannt = 1000.0, woerter, erkannt
        monkeypatch.setattr(time, "monotonic", lambda: self.t)
        d = self.d = mini_dirigent(modus)
        d.figure = Figure(d.stage.send, key=lambda: False, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open, preparing=lambda: d._sentence_is_coming(), clock=lambda: self.t)
        d.figure.is_meant = d.is_talking_to_it
        d.work = N(is_alive=lambda: True) if beschaeftigt else None
        d.run_task = lambda text, *a, **kw: (d.auftraege.append(text), setattr(d, "work", N(is_alive=lambda: True)))
        d.think_ahead, self.voraus = lambda number=None: self.voraus.append(self.t - 1000) or True, []
        self.pegel = []
        k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "weckwoerter": ["morph", "dirigent"]}
        d.config["ohr"].update(k)
        o = self.o = d.ear = hearing.Ear(None, k, lambda: False, on_level=self.pegel.append, speaking=d.voice.speaking, sounding=d.voice.sounding, on_part=d.partial_sentence, on_pause=d.pause_in_sentence, on_end=d.sentence_ended, on_nothing=d.no_sentence)
        o._clock, o.transcribes_along, o.worth_early = (lambda: self.t), mitschreiben, lambda: not d.is_busy()
        o.may_interrupt, o.on_name, o.is_meant = (lambda: d.voice.speaking.is_set() or d.is_busy()), d.called, d.is_talking_to_it
        o._transcribe = lambda ton, for_name=False: self.hoert(ton)
        self.stand, self.zeigt, self.jobs, self.dran = (0.004, [], 0.0, False, 0.0, False), [], [], None

    def hoert(self, ton):
        """Der Ton trägt seine eigene Zeit: jeder Block hat als zweites Sample, wann er war."""
        von, bis = float(ton[1]) * 1e4, float(ton[-479]) * 1e4
        worte = [w for a, b, w in self.woerter if a >= von - 0.05 and b - 0.06 <= bis]
        return self.erkannt(worte, bis) if self.erkannt else " ".join(worte)

    def spiele(self, bis_s):
        o, d = self.o, self.d
        while self.t < 1000 + bis_s:
            self.t += 0.03
            s = self.t - 1000
            block = np.full(480, 0.05 if any(a <= s < b for a, b, _ in self.woerter) else 0.0, np.float32)
            block[1] = s / 1e4  # leiser als jedes Rauschen
            o.last_block = self.t
            self.stand = o._take_block(block, *self.stand)
            if self.dran and self.t >= self.dran[0]:
                (_, art, job), self.dran = self.dran, None
                {"ende": o._recognise_end, "teil": o._recognise_part, "weck": o._recognise_name}[art](job)
                if art == "ende":
                    o._count(job, -1)
                self.jobs.append((round(s, 2), art))
            if self.dran is None and (o._name_job or o._part_job or not o._to_recognise.empty()):
                art, job = o._next_job()
                self.dran = (self.t + ERKENNT_S, art, job)
            try:
                text, mit, sek, eigen, ende, wie, nr = o.sentences.get_nowait()
                d.take_sentence(text, mit, sek, eigen, ende, wie, nr)
                o.sentences.task_done()
            except queue.Empty:
                pass
            z = d.figure.check()
            if not self.zeigt or self.zeigt[-1][1] != z:
                self.zeigt.append((round(s, 2), z))
        return self

    def folge(self): return [z for _, z in self.zeigt]
    def ab(self, zustand): return next((t for t, z in self.zeigt if z == zustand), None)


SATZ = [(0.0, 0.45, "Morph,"), (0.5, 0.9, "öffne"), (0.95, 1.1, "mir"), (1.1, 1.3, "den"), (1.35, 1.9, "Kalender"), (1.95, 2.2, "von"), (2.2, 2.7, "morgen")]


def test_mitten_im_satz_hoert_die_figur_zu_und_bleibt_es_bis_zum_schluss(monkeypatch):
    s = Szene(monkeypatch, SATZ).spiele(5)
    assert s.folge() == ["idle", "listening", "thinking"] and s.d.auftraege == ["öffne mir den Kalender von morgen"]
    assert s.ab("listening") - 0.45 <= 0.4  # so lange nach seinem Namen; bis 0.9.0 kam der Zustand gar nie
    assert s.ab("thinking") >= 2.7 and max(s.pegel) > 0.3  # sie bewegt sich mit der Stimme, wie mit der Sprechtaste
    assert s.voraus and s.voraus[0] < 1.0  # und Claude liest schon


def test_nur_der_name_zeigt_es_auch_sofort_und_nicht_erst_nach_der_stille(monkeypatch):
    s = Szene(monkeypatch, SATZ[:1]).spiele(11)
    assert s.folge() == ["idle", "listening", "idle"] and s.ab("listening") < 0.9 and 9 < s.zeigt[-1][0] < 10.5


@pytest.mark.parametrize("worte", ["und dann sagte er noch dass das Wetter morgen besser wird", "Mein Morph ist ein Programm auf dem PC", "Hallo zusammen und willkommen zu diesem Video", "Hey du komm mal her bitte"])
def test_fremder_ton_ohne_seinen_namen_vorn_laesst_sie_ruhig(monkeypatch, worte):
    w = [(i * 0.35, i * 0.35 + 0.3, wort) for i, wort in enumerate(worte.split())]
    s = Szene(monkeypatch, w).spiele(8)
    assert s.folge() == ["idle"] and s.d.auftraege == [] and s.voraus == []
    assert sum(art == "weck" for _, art in s.jobs) <= (3 if worte.startswith(("Hallo", "Hey")) else 2)  # die Grafikkarte hat kaum mehr zu tun


@pytest.mark.parametrize("vorlauf", [2, 3, 5])
def test_ein_nachgeplapperter_vorlauf_ist_nicht_sein_name(monkeypatch, vorlauf):
    """Bei Rauschen wiederholt Whisper seinen Vorlauf, und der beginnt mit "Morph"."""
    s = Szene(monkeypatch, [(0.0, 3.0, "x")], erkannt=lambda worte, bis: ", ".join(hearing.Ear.PROMPT.split(", ")[:vorlauf]))
    s.spiele(1.0)
    assert s.folge() == ["idle"]
    if vorlauf >= 3:
        s.spiele(6)
        assert s.folge() == ["idle"] and s.d.auftraege == []


def test_war_es_doch_nicht_sein_name_hoert_sie_gleich_wieder_auf(monkeypatch):
    s = Szene(monkeypatch, SATZ, erkannt=lambda worte, bis: "Morph" if bis < 1.0 else "Service öffnet den Kalender").spiele(5)
    assert s.folge() == ["idle", "listening", "idle"] and s.d.auftraege == [] and s.zeigt[-1][0] < 3.3


def test_war_der_name_verhoert_nennt_das_protokoll_genau_das(monkeypatch):
    """Dass er verhört war, merkt das Ohr schon, während der Satz noch läuft, also bevor er verteilt wird: Ein "ohne_zeichen" hiesse, Morph habe einen Satz an ihn verschluckt."""
    s = Szene(monkeypatch, SATZ, erkannt=lambda worte, bis: "Morph" if bis < 1.0 else "Service öffnet den Kalender").spiele(5)
    was = [z["ereignis"] for z in s.d.log.lines]
    assert was.index("verhoert_name") < was.index("satz") and [z["grund"] for z in s.d.log.lines if z["ereignis"] == "ruf_ohne_folge"] == ["verhoert"]


def test_wer_nach_dem_namen_lange_redet_wird_zu_ende_gehoert(monkeypatch):
    """"Morph", Pause, und dann ein langer Satz: Er begann im Hörfenster von acht Sekunden, war aber erst danach fertig. Bis 0.9.0 ging er still verloren."""
    lang = [(7.0 + i * 0.4, 7.35 + i * 0.4, f"wort{i}") for i in range(20)]
    s = Szene(monkeypatch, SATZ[:1] + lang).spiele(18)
    assert s.folge() == ["idle", "listening", "thinking"] and len(s.d.auftraege) == 1 and s.d.auftraege[0].endswith("wort19")


def test_das_mikrofon_faellt_mitten_im_satz_aus(monkeypatch):
    s = Szene(monkeypatch, SATZ).spiele(1.2)
    assert s.d.figure.check() == "listening"
    s.t += hearing.DEAF_S + 0.1  # kein Block mehr
    assert s.d.figure.check() == "idle"


def test_dauerton_haelt_sie_nie_laenger_als_eine_aufnahme(monkeypatch):
    s = Szene(monkeypatch, [(0.0, 0.45, "Morph,"), *((0.5 + i * 0.5, 0.95 + i * 0.5, "Musik") for i in range(100))]).spiele(40)
    s.d.work = None
    s.spiele(65)
    assert s.zeigt[-1][1] == "idle" and next(t for t, z in s.zeigt if z == "thinking") <= hearing.WITHOUT_KEY_MAX_S + 0.5


def test_auch_waehrend_er_arbeitet(monkeypatch):
    s = Szene(monkeypatch, SATZ, beschaeftigt=True)
    s.d.take_sentence = lambda *a, **kw: None
    s.spiele(5)
    assert s.folge() == ["thinking", "listening", "thinking"] and s.ab("listening") < 1.0


def test_auf_dem_prozessor_bleibt_es_beim_namen_allein(monkeypatch):
    """Dort dauert das Erkennen zu lange, um mitzuhören: Die Figur zeigt es wie bisher nach dem Satz."""
    assert Szene(monkeypatch, SATZ, mitschreiben=False).spiele(5).folge() == ["idle", "thinking"]


@pytest.mark.parametrize("text, noch", [("", True), ("Jar", True), ("Hey", True), ("Hey Jar", True), ("Und dann", False), ("Hey du da", False)])
def test_wann_noch_ein_name_kommen_kann(text, noch):
    assert hearing.name_could_still_come(text) is noch
