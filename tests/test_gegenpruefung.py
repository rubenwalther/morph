"""Befunde aus der Gegenprüfung des zusammengeführten Standes: Mikrofon, Countdown, Chat-Karten, Schlüssel."""
import queue
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig, mikrofon, mund, ohr  # noqa: E402
from dirigent.freigabe import Freigabe  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.weiche import verstehe  # noqa: E402
from test_countdown import karte  # noqa: E402
from test_mikrofon import LAPTOP, RODE, blasen, d  # noqa: E402, F401
from test_weckwort_countdown import dirigent  # noqa: E402

LEISE, LAUT = np.full(480, 0.001, "float32"), np.full(480, 0.2, "float32")


class Ton:
    """sounddevice, soweit das Neueinlesen es braucht."""

    def __init__(self, scheitert=0): self.an, self.scheitert, self.gestoppt = True, scheitert, 0

    def _terminate(self):
        if not self.an:
            raise OSError("nicht offen")
        self.an = False

    def _initialize(self):
        if self.scheitert:
            self.scheitert -= 1
            raise OSError("Treiber baut um")
        self.an = True

    def stop(self): self.gestoppt += 1


def horcht(taste=lambda: False):
    """Ein echtes Ohr ohne PortAudio. hoere(Block, Anzahl) speist es wie der Ohr-Faden."""
    o = ohr.Ohr(object(), {**konfig.lies()["ohr"], "immer_zuhoeren": True}, taste)
    o._oeffne_strom = lambda: setattr(o, "letzter_block", time.monotonic())
    stand = [(0.004, [], 0.0, False, 0.0, False)]

    def hoere(block, mal):
        for _ in range(mal):
            o.letzter_block = time.monotonic()
            stand[0] = o._block(block, *stand[0])
    hoere(LEISE, 40)
    return o, hoere


# -- Mikrofon -----------------------------------------------------------------------------------------------------------------
def test_nach_einem_gescheiterten_anfang_geht_portaudio_wieder_auf(monkeypatch):
    monkeypatch.setitem(sys.modules, "sounddevice", t := Ton(scheitert=1))
    with pytest.raises(OSError):
        mikrofon.neu_einlesen()
    mikrofon.neu_einlesen()  # bis dahin scheiterte schon das Schliessen, für immer
    assert t.an


@pytest.mark.parametrize("name", ["Mikrofon (Realtek(R) Audio)", "Mikrofonarray (Intel® Smart Sou", RODE, LAPTOP, "Kopfhörer (WH-1000XM4)"])
def test_der_kurze_name_steht_wirklich_im_langen(name):
    assert ohr.kurzname(name).lower() in name.lower() and len(ohr.kurzname(name)) > 3  # sonst nahm er still das Standardmikrofon


def test_abgesteckt_mitten_im_wort_wechselt_er_trotzdem(d, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda s: pytest.fail("wartet auf einen Satz, der nie endet"))
    d.ohr.redet = d.ohr.taub = lambda: True
    d.welt.da[:], d.welt.standard = [RODE], RODE
    d._mikrofone_neu([RODE], [LAPTOP], RODE)
    assert d.ohr.jetzt == RODE


def test_ein_halber_satz_von_vorher_wird_kein_auftrag(monkeypatch):
    monkeypatch.setattr(ohr, "TAUB_S", 0.05)
    o, hoere = horcht()
    hoere(LAUT, 20)
    time.sleep(0.06)
    assert o.redet() and o.taub() and o.neu_starten() and not o.taub()
    hoere(LEISE, 40)
    assert o._erkennen.empty() and not o.redet()
    hoere(LAUT, 20)
    hoere(LEISE, 40)
    assert o._erkennen.qsize() == 1  # der nächste ganze Satz zählt wieder


def test_mit_gehaltener_taste_gilt_auch_der_rest_nicht_und_er_sagt_es():
    unten, gesagt = [True], []
    o, hoere = horcht(lambda: unten[0])
    o.unverstanden = lambda: gesagt.append(1)
    hoere(LAUT, 40)
    o.neu_starten()
    hoere(LAUT, 40)
    assert gesagt == []
    unten[0] = False
    hoere(LEISE, 40)
    assert o._erkennen.empty() and gesagt == [1]


def test_ganz_ohne_mikrofon_meldet_er_es_einmal(d, monkeypatch):
    versuche = []
    monkeypatch.setattr(time, "sleep", lambda s: None)
    d.welt.da.clear()
    d.ohr.neu_starten = lambda frisch=False: versuche.append(1)
    d._mikrofone_neu([], [LAPTOP], "")
    assert len(versuche) <= 3 and len(blasen(d)) == 1 and "Kein Mikrofon da" in blasen(d)[0]


def test_nach_einer_langen_antwort_wechselt_er_doch_noch(d, monkeypatch):
    t = [0.0]
    monkeypatch.setattr(time, "sleep", lambda s: (t.__setitem__(0, t[0] + s), setattr(d.ohr, "toent", t[0] < 90)))
    d.ohr.toent, d.welt.da[:], d.welt.standard = True, [RODE], RODE
    d._mikrofone_neu([RODE], [LAPTOP], RODE)
    assert d.ohr.jetzt == RODE


def test_im_countdown_liest_er_nichts_neu_ein_und_nach_einem_fehler_schon(monkeypatch):
    rufe = []
    monkeypatch.setattr(mikrofon, "neu_einlesen", lambda: rufe.append("neu"))
    o, _ = horcht()
    o.laeuft_ab = lambda: True
    assert o.neu_starten(True) is False and rufe == []
    o.laeuft_ab, auf = (lambda: False), o._oeffne_strom
    o._oeffne_strom = lambda: (_ for _ in ()).throw(OSError("weg"))
    assert o.neu_starten() is None and rufe == [] and o.geraet() == "?"
    o._oeffne_strom = auf
    assert o.neu_starten() and rufe == ["neu"]


def test_mikrofonbefehle_sagen_was_wirklich_ist(d):
    d._neues_mikro = RODE  # angesteckt und schon wieder weg
    assert "finde ich nicht" in d.mikrofon_befehl("neu") and d.k["ohr"]["mikrofon"] == ""
    d.welt.da.append(RODE)
    d.ohr.neu_starten = lambda frisch=False: None
    assert "nicht öffnen" in d.mikrofon_befehl("name", "rode") and d.k["ohr"]["mikrofon"] == "" and "RODE" not in d.datei.read_text(encoding="utf-8")
    d.ohr.geraet = lambda: "?"
    assert "ohne Mikrofon" in d.mikrofon_befehl("welches")


def test_von_zwei_gleichen_chips_nimmt_er_den_genannten(d):
    d.welt.da[:] = ["Stereomix (Realtek(R) Audio)", "Mikrofon (Realtek(R) Audio)", RODE]
    d.welt.standard = RODE
    assert "Mikrofon (Realtek" in d.mikrofon_befehl("name", "mikrofon realtek")


def test_ein_schlafendes_headset_meldet_er_nur_einmal(d, monkeypatch):
    uhr = [1000.0]
    d.ohr.letzter_block = 990.0
    d.ohr.neu_starten = lambda frisch=False: setattr(d.ohr, "letzter_block", uhr[0])  # geht auf und liefert doch nichts
    monkeypatch.setattr(threading, "Thread", lambda target, daemon: N(start=target))
    monkeypatch.setattr(time, "monotonic", lambda: uhr[0])
    for _ in range(150):
        uhr[0] += 2
        d._mikrofon_pruefen()
    assert len(d.mund.gesagt) == 1


@pytest.mark.parametrize("satz, art", [
    ("Schalte das Mikrofon bitte aus", "schlaf"), ("Schalt das Mikrofon jetzt aus", "schlaf"), ("Schalte mein Mikro in Teams stumm", "sofort"), ("Schalte das Mikrofon in Zoom aus", "frei"),
    ("Use the microphone to record my voice", "frei"), ("Benutze das Mikrofon für die Aufnahme in OBS", "frei"), ("Schalte das Mikrofon leiser", "frei"),
    ("Nimm das Mikrofon vom Headset", "mikrofon"), ("Nimm das Mikrofon Webcam bitte", "mikrofon")])
def test_nicht_jeder_satz_mit_mikrofon_wechselt_es(satz, art):
    assert verstehe(satz).art == art


def test_still_fasst_portaudio_nie_selbst_an(monkeypatch):
    """Nur der Faden, der spielt, hält die Wiedergabe an: Zwei Fäden am selben Strom rissen das Programm mit."""
    monkeypatch.setitem(sys.modules, "sounddevice", t := Ton())
    m = mund.Mund("", None, N(reicht=lambda n: False), an=False)
    m.still()
    m.toent.set()
    m.still()
    assert t.gestoppt == 0


# -- Countdown und Karten ------------------------------------------------------------------------------------------------------------
def zaehlt(d, **mehr):
    """Ein echter Countdown von einer Sekunde im eigenen Faden, am Dirigenten d."""
    aus = []
    d.freigabe = f = Freigabe(at.Buehne(), d.mund, d.freigabe_post, lambda: False, threading.Event(), 1, 1, Protokoll(None), countdown_s=1, **mehr)
    faden = threading.Thread(target=lambda: aus.append(f.countdown("Klick", "Mail", "x")))
    faden.start()
    time.sleep(0.2)
    return f, faden, aus


def test_eine_ansage_mitten_im_countdown_haelt_ihn_auf():
    d = dirigent()
    d.ohr.ins_wort = ()
    f, faden, aus = zaehlt(d)
    d.mund.spricht.set()
    time.sleep(1.2)
    assert aus == []  # bis dahin lief er ab, während niemand ein "Nein" hätte hören können
    d.mund.spricht.clear()
    faden.join(3)
    assert aus == [True]


@pytest.mark.parametrize("satz, ja", [("Nein", False), ("Warte", False), ("Zwei Helfer sind nicht fertig geworden, einer sucht noch weiter", True)])
def test_ein_nein_in_die_ansage_hinein_zaehlt(satz, ja):
    d = dirigent()
    d.ohr.ins_wort = ()
    f, faden, aus = zaehlt(d)
    d.mund.spricht.set()
    d.satz(satz, False, eigen=True, satzende=time.monotonic(), nr=7)
    d.mund.spricht.clear()
    faden.join(4)
    assert aus == [ja]


def test_ohne_mikrofon_laeuft_nichts_von_selbst_ab():
    f = Freigabe(b := at.Buehne(), at.Mund(), queue.Queue(), lambda: False, threading.Event(), 0.3, 1, Protokoll(None), countdown_s=1, taub=lambda: True)
    assert f.countdown("Klick", "Mail", "x") is False and f.gewartet and f.grund == "zeit" and b.post[-1] == {"art": "karte_weg"}


def test_escape_bricht_auch_die_bedenkzeit_ab():
    esc, q = [False], queue.Queue()
    f = Freigabe(at.Buehne(), at.Mund(), q, lambda: False, threading.Event(), 2, 1, Protokoll(None), esc=lambda: esc[0])
    threading.Timer(0.1, lambda: q.put(("abschicken", True, 0))).start()
    threading.Timer(0.5, lambda: esc.__setitem__(0, True)).start()
    assert f.frage("Klick", "Mail", "x") is False


def test_in_der_bedenkzeit_zaehlt_ein_nein_auch_im_nachhall_bei_hoer_immer_zu():
    d = dirigent(modus="immer")
    d.ohr.ins_wort = (7,)
    aus, d.freigabe = [], (f := Freigabe(at.Buehne(), d.mund, d.freigabe_post, lambda: False, threading.Event(), 2, 1, Protokoll(None)))
    faden = threading.Thread(target=lambda: aus.append(f.frage("Klick", "Mail", "x")))
    faden.start()
    time.sleep(0.1)
    d.satz("abschicken", True)
    time.sleep(0.2)
    assert f.zaehlt
    d.satz("Nein", False, eigen=True, nr=7)
    faden.join(4)
    assert aus == [False] and not f.zaehlt


def test_ein_abschicken_von_vorher_gilt_nicht_der_neuen_karte():
    """Auf einem langsamen Prozessor kommt der Satz zur alten Karte erst an, wenn schon die nächste dasteht."""
    for frueher, ja, begonnen in ((1.0, False, None), (0.0, True, None), (0.0, False, 1.0), (0.0, True, 0.0)):  # begonnen: Die Taste war schon gedrückt, als die Karte kam
        d = dirigent()
        aus, d.freigabe = [], (f := Freigabe(at.Buehne(), d.mund, d.freigabe_post, lambda: False, threading.Event(), 0.6, 0.2, Protokoll(None)))
        faden = threading.Thread(target=lambda: aus.append(f.frage("Löschen", "Explorer", "x")))
        faden.start()
        time.sleep(0.1)
        d.ohr.begonnen = {} if begonnen is None else {7: time.monotonic() - begonnen}
        d.satz("abschicken", True, satzende=time.monotonic() - frueher, nr=7)
        faden.join(4)
        assert aus == [ja]


def test_die_bedenkzeit_laesst_ein_ja_weiter_durch():
    assert karte([(0.1, "abschicken", True)], warten_s=2, bedenkzeit=True)[0] is True


# -- Chat, Schlüssel ------------------------------------------------------------------------------------------------------------------
def test_beim_vormachen_bekommt_kein_chat_eine_karte():
    from dirigent.bruecke import Abgelehnt
    d = dirigent()
    d.freigabe = N(offen=False, frage=lambda *a: pytest.fail("Karte mitten im Vormachen"))
    d.aufnahme = N(name="Rechnung")
    assert d.chat._karte("auftrag", "Claude", "Öffne den Editor") == "besetzt"
    with pytest.raises(Abgelehnt):  # und auch nicht, wenn er erst nach dem Ja damit begann: Morphs Klicks landeten im Ablauf
        d.chat._auftrag({"text": "Öffne den Editor"})
    assert d.arbeit is None


@pytest.mark.parametrize("wert", ["sk_" + "0a1b2c3d" * 6, "0a1b2c3d" * 4, "hf_AbCdEfGhIjKlMnOpQr", "sk-ant-api03-AbCd1234EfGh5678"])
def test_getippte_schluessel_kommen_nicht_ins_getane(wert):
    from test_kern import bau
    w = bau()
    w.runde([at.ruf("type", True, text=f"Schlüssel {wert}")])
    assert wert not in str(w.getan) and "(Schlüssel)" in str(w.getan)
