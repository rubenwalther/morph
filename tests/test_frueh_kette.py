"""Schon beim Reden, die ganze Kette (24.12.: "Öffne Spotify und dann ..." öffnete beim Nutzer nichts): echtes Ohr, echtes Hauptprogramm, mit seinen Einstellungen (ohne Taste, mit Namen, Karten nur
bei Wichtigem). Nachgebaut sind nur Mikrofon, Uhr und Whisper: Es braucht für jedes Stück so lange wie seine Grafikkarte und versteht, was bis dahin gesagt war."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import ohr  # noqa: E402
from test_alltag import bau  # noqa: E402,F401
from test_austausch import hoert_mit  # noqa: E402

GPU_S = 0.25  # ein kurzes Stück auf seiner Karte (Protokoll 24.12.: erkennung_s 0.22 bis 0.34)
JE_S = 14  # so viele Zeichen spricht er in der Sekunde


class Mikrofon:
    """verlauf: Text mit | für eine Atempause von 0.25 s, dann wird weitergesprochen."""
    def __init__(self, d, satz, taste=False, gpu_s=GPU_S):
        self.d, self.t, self.gpu_s, self.taste, self.an = d, 100.0, gpu_s, taste, False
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
        k = d.k["ohr"]
        o = self.o = ohr.Ohr(N(), k, lambda: self.an, spricht=d.mund.spricht, toent=d.mund.toent, teilstueck=d.teilstueck, pause=lambda *a: None, leer=lambda nr: None)
        o._uhr, o.mitschreiben, o.gerufen = (lambda: self.t), True, d.gerufen
        o.horcht = lambda: d.mund.spricht.is_set() or d.beschaeftigt()
        o._verschriftlichen = lambda ton, nur_eine=False: self.bis(len(ton))
        o.zuhoeren.set()
        d.ohr, self.stand, self.auf = o, (0.004, [], 0.0, False, 0.0, False), None

    def bis(self, n):
        """Was Whisper aus so viel Ton macht: ganze Wörter, und am Schluss ein Punkt, wie immer."""
        if round(n / 480) >= len(self.zeichen):
            return self.satz
        text = self.satz[:round(self.zeichen[round(n / 480) - 1])].rsplit(" ", 1)[0]
        return text + ("" if not text or text[-1] in ".!?" else "...")

    def hoere(self, nachher_s=1.2):
        """Bis nach dem Satz. Gibt, wann (Sekunden ab dem ersten Ton) das Programm aufging; None: gar nicht."""
        d, o = self.d, self.o
        for i in range(len(self.laut) + round(nachher_s / 0.03)):
            self.t += 0.03
            self.an = self.taste and i < len(self.laut) + 5
            self.stand = o._block(np.full(480, self.laut[i] if i < len(self.laut) else 0.0, np.float32), *self.stand)
            if self.laeuft is not None and self.t >= self.laeuft[0]:
                _, art, job = self.laeuft
                self.laeuft = None
                {"ende": o._ende_erkennen, "teil": o._teil_erkennen, "weck": o._weck_erkennen}[art](job)
                if art == "ende":
                    o._zaehle(job, -1)
            if self.laeuft is None and (o._weck_job or o._teil_job or not o._erkennen.empty()):
                a = o._a
                if o._erkennen.empty() and (a is None or a["nr"] != (o._weck_job or o._teil_job)["nr"]):
                    o._weck_job = o._teil_job = None
                else:
                    art, job = o._naechster()
                    self.laeuft = (self.t + self.gpu_s, art, job)
            f = getattr(d, "_frueh", None)
            if f is not None and f._faden is not None:
                f._faden.join(3)
            if self.auf is None and d.apps.auf:
                self.auf = round((i + 1) * 0.03, 2)
        return self.auf


SATZ = "Morph, öffne Spotify und dann such mir etwas Ruhiges zum Lernen"


def zeilen(d, was): return [z for z in d.protokoll.zeilen if z["ereignis"] == was]


@pytest.mark.parametrize("satz", [SATZ, "Morph, öffne Spotify| und dann such mir etwas Ruhiges zum Lernen", "Morph,| öffne Spotify und dann| such mir etwas Ruhiges zum Lernen",
                                  "Morph, kannst du mir mal Spotify öffnen und dann etwas Ruhiges zum Lernen suchen", "Morph, okay, mach die Spotify App auf und spiel mir etwas Ruhiges zum Lernen"])
@pytest.mark.parametrize("taste", [False, True], ids=["name", "taste"])
def test_es_geht_auf_waehrend_er_noch_redet(bau, satz, taste):  # noqa: F811
    """Vorher: Wer flüssig redet und mit dem Namen beginnt, wurde bis zur ersten Pause nicht nochmals gehört, und es ging nie etwas auf."""
    d = hoert_mit(bau)
    m = Mikrofon(d, satz, taste)
    auf = m.hoere()
    assert d.apps.auf == ["spotify"] and auf < m.gesprochen_s - 1.0 and zeilen(d, "frueh")[0]["stuecke"] >= 2


def test_ein_stopp_von_vorher_haelt_es_nicht_auf_einer_mittendrin_schon(bau):  # noqa: F811
    """Um 16:10:31 hielt er etwas an, um 16:12:27 kam sein Satz mit Spotify, dazwischen kein Auftrag: Der alte Stopp galt noch."""
    d = hoert_mit(bau)
    d.notstopp()
    d.begann = lambda nr=None: float("inf")  # die Uhr des Ohrs ist hier eine andere
    assert d.stopp.is_set() and Mikrofon(d, SATZ).hoere() is not None and d.apps.auf == ["spotify"]
    d = hoert_mit(bau)
    m = Mikrofon(d, SATZ)
    echt = d.teilstueck
    m.o.teilstueck = lambda *a: (d.notstopp(), echt(*a))
    assert m.hoere() is None


def test_erst_sein_name_dann_der_satz(bau):  # noqa: F811
    d = hoert_mit(bau)
    import time
    d._gerufen_bis = time.monotonic() + 8
    m = Mikrofon(d, SATZ.removeprefix("Morph, ").replace("öffne", "Öffne"))
    d.begann = lambda nr=None: time.monotonic()  # die Uhr des Ohrs ist hier eine andere
    assert m.hoere() < m.gesprochen_s - 1.0
    d = hoert_mit(bau)  # ohne ihn davor: nichts
    assert Mikrofon(d, SATZ.removeprefix("Morph, ")).hoere() is None


@pytest.mark.parametrize("satz", ["Morph, was steht heute im Kalender und was muss ich noch machen", "Morph, schreib Lea hallo und dann schick es ab"])
def test_andere_saetze_kosten_hoechstens_zwei_stuecke(bau, satz):  # noqa: F811
    d = hoert_mit(bau)
    m = Mikrofon(d, satz)
    teile, echt = [], m.o._teil_erkennen
    m.o._teil_erkennen = lambda job: (teile.append(job["pause"]), echt(job))
    m.hoere()
    d._frueh_fertig(satz, False, m.o._nr)
    assert len(teile) <= 3 and teile.count(True) == 1 and teile[-1] and d.apps.auf == [] and not zeilen(d, "frueh_nicht")  # höchstens zwei, bis klar ist, wie er beginnt, und die Pause am Schluss
    fertig = m.o.saetze.get_nowait()
    assert (fertig[0], fertig[5]) == (satz, "mitschrift")  # das Endergebnis ist weiter das Mitgeschriebene: Es kommt gleich schnell


@pytest.mark.parametrize("fall, grund", [("schon vorn", "ist schon vorn"), ("arbeitsbildschirm", "fester Arbeitsbildschirm"), ("immer", "Hör immer zu ist an"), ("aufnahme", "er nimmt einen Ablauf auf"),
                                         ("karte", "braucht eine Karte"), ("prozessor", "schreibt nicht mit")])
def test_geschieht_nichts_steht_im_protokoll_warum(bau, fall, grund):  # noqa: F811
    d, satz = hoert_mit(bau, modus="immer" if fall == "immer" else "morph"), SATZ
    if fall == "schon vorn":
        d.haende.offen.append(N(hwnd=2, prozess="Spotify.exe", titel="Spotify", links=0, oben=0, rechts=9, unten=9, klein=False))
        d.haende.vorn_merken = lambda: 2
    elif fall == "arbeitsbildschirm":
        d.werkzeuge.fester_schirm = lambda monitore: 0
    elif fall == "aufnahme":
        d.aufnahme = N()
    elif fall == "karte":
        d.apps.eintraege["powershell"] = "powershell.exe"
        satz = satz.replace("Spotify", "PowerShell")
    m = Mikrofon(d, satz)
    m.o.mitschreiben = fall != "prozessor"
    m.hoere()
    d._frueh_fertig(m.satz, False, m.o._nr)
    z = zeilen(d, "frueh_nicht")
    assert d.apps.auf == [] and [x["grund"] for x in z] == [grund] and "potify" not in str(z)
