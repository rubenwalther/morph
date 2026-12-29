"""Kein verlorenes Wort: Was nach Sprache klang und doch kein Satz wird, steht mit Dauer, Lautstärke, Schwelle und Grund im Protokoll, nie mit Inhalt. Und ein kurzes, lautes "Stopp"
bleibt an keinem Filter hängen, während er arbeitet oder spricht. Das Ohr ist echt, Uhr, Mikrofon und Whisper sind nachgebaut. Der Sprachfilter (vad_filter) ist hier so streng, wie
er höchstens sein dürfte: Was kürzer als 0.6 s ist, wirft er weg."""
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.audio import hearing  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_wettlauf import bis  # noqa: E402
from program_parts import main_source  # noqa: E402

STOPP = [(0.09, 0.05), (0.06, 0.0), (0.09, 0.05)]  # "St-o", die Lücke vor dem "pp", der Rest: keiner der beiden Teile wäre allein ein Wort
STILL = [(1.2, 0.0)]


class Whisper:
    """worte: was wirklich gesagt wurde. Mit Sprachfilter kommt es nur ab `ab_s` lauter Sprache an."""
    def __init__(self, worte="Stopp.", ab_s=0.6):
        self.words, self.ab_s, self.aufrufe = worte, ab_s, []

    def transcribe(self, ton, vad_filter=True, **kw):
        self.aufrufe.append(vad_filter)
        if isinstance(self.words, Exception):
            raise self.words
        laut = (np.abs(ton) > 0.02).sum() / hearing.RATE
        return ([] if vad_filter and laut < self.ab_s else [N(text=self.words, no_speech_prob=0.1)]), None


class Zimmer:
    """Spielt Ton ins Ohr, Block für Block, und erkennt sofort."""
    def __init__(self, whisper=None, arbeitet=False, auf_cpu=False, mitschreiben=True):
        self.t, self.key, self.arbeitet, self.zeilen, self.gerufen = 100.0, False, arbeitet, [], []
        self.whisper = whisper or Whisper()
        k = {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "weckwoerter": ["morph"]}
        self.spricht = threading.Event()
        o = self.o = hearing.Ear(self.whisper, k, lambda: self.key, sounding=self.spricht, speaking=self.spricht, on_part=lambda text, mit, eigen, nr: self.gerufen.append((round(self.t - 100, 2), text)))
        o._clock, o.transcribes_along, o.on_cpu = (lambda: self.t), mitschreiben and not auf_cpu, auf_cpu
        o.may_interrupt, o.report = (lambda: self.arbeitet or self.spricht.is_set()), lambda ereignis, **w: self.zeilen.append({"ereignis": ereignis, **w})
        self.stand = (0.004, [], 0.0, False, 0.0, False)

    def block(self, wert):
        self.t += 0.03
        self.stand = self.o._take_block(np.full(480, wert, np.float32), *self.stand)
        while self.o._name_job or self.o._part_job or not self.o._to_recognise.empty():
            a = self.o._recording  # wie _naechster, aber ohne zu warten
            if self.o._to_recognise.empty() and (a is None or a["nr"] != (self.o._name_job or self.o._part_job)["nr"]):
                self.o._name_job = self.o._part_job = None
                break
            art, job = self.o._next_job()
            try:
                {"ende": self.o._recognise_end, "teil": self.o._recognise_part, "weck": lambda j: None}[art](job)
            except OSError:  # wie _erkenner: Der Faden stirbt nie
                pass
            if art == "ende":
                self.o._count(job, -1)

    def spiele(self, *stuecke):
        for dauer, wert in stuecke:
            for _ in range(round(dauer / 0.03)):
                self.block(wert)
        return self

    def sentences(self): return [self.o.sentences.get_nowait()[0] for _ in range(self.o.sentences.qsize())]
    def gruende(self): return [z["grund"] for z in self.zeilen if z["ereignis"] == "ueberhoert"]


# -- "Stopp" ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("dabei", ["arbeitet", "spricht"])
@pytest.mark.parametrize("auf_cpu", [False, True], ids=["grafikkarte", "prozessor"])
def test_ein_kurzes_stopp_kommt_auch_am_sprachfilter_vorbei(dabei, auf_cpu):
    z = Zimmer(arbeitet=dabei == "arbeitet", auf_cpu=auf_cpu)
    if dabei == "spricht":
        z.spricht.set()
    z.spiele((0.9, 0.0), *STOPP, *STILL)
    assert z.sentences() == ["Stopp."] and z.gruende() == []
    if not auf_cpu:  # schon in der Pause nach dem Wort, nicht erst nach dem Satzende
        assert z.gerufen and z.gerufen[0][0] < 0.9 + 0.3 + 0.35 and z.gerufen[0][1] == "Stopp."
    assert z.whisper.aufrufe.count(False) == 1  # ein zweiter Blick, nicht mehr


@pytest.mark.parametrize("laenge", [0.12, 0.18, 0.24, 0.36, 0.48, 0.6, 0.9])
@pytest.mark.parametrize("laut", [0.02, 0.05, 0.2])
def test_wie_kurz_es_auch_ist(laenge, laut):
    z = Zimmer(arbeitet=True).spiele((0.9, 0.0), (laenge, laut), *STILL)
    assert z.sentences() == ["Stopp."]


def test_mit_kurz_gedrueckter_taste():
    z = Zimmer(arbeitet=True).spiele((0.9, 0.0))
    z.key = True
    z.spiele((0.24, 0.05))
    z.key = False
    z.spiele((0.3, 0.0))
    assert z.sentences() == ["Stopp."]


@pytest.mark.parametrize("satz", ["Stopp.", "Nein, stopp!", "Morph, stopp.", "Halt."])
def test_im_hauptprogramm_haelt_es_ihn_an(bau, satz):  # noqa: F811
    d = bau()
    d.voice.spoken = []
    d.claude.warte, d.claude.antworten = threading.Event(), [at.antwort(at.text("fertig"))]
    d.take_sentence("Schick das in die Sitzung von vorhin", True)
    bis(lambda: d.claude.auftraege)
    z = Zimmer(Whisper(satz))
    z.o.may_interrupt, z.o.on_part = d.is_busy, d.partial_sentence
    z.spiele((0.9, 0.0), *STOPP, (0.3, 0.0))
    assert d.stop.is_set()  # 0.3 s nach dem Wort
    d.claude.warte.set()
    fertig(d)


@pytest.mark.parametrize("erfunden", ["Vielen Dank.", "Untertitel im Auftrag des ZDF", "Ja.", "Morph, mach es trotzdem.", "Stoppuhr an.", "Und dann stopp ich das Ganze einfach wieder so.", ""])
def test_aus_laerm_wird_beim_zweiten_blick_nie_etwas_anderes(erfunden):
    z = Zimmer(Whisper(erfunden), arbeitet=True).spiele((0.9, 0.0), *STOPP, *STILL)
    assert z.sentences() == [] and z.gerufen == [] and z.gruende() == ["kein Wort erkannt"]
    assert z.whisper.aufrufe.count(False) == 1  # in der Pause schon gesucht: am Satzende nicht nochmals


def test_ruht_er_kostet_laerm_keinen_zweiten_blick():
    z = Zimmer().spiele((0.9, 0.0), *STOPP, *STILL)
    assert False not in z.whisper.aufrufe and z.sentences() == [] and z.gruende() == ["kein Wort erkannt"]


def test_tippen_und_klicken_sind_keine_sprache():
    z = Zimmer(arbeitet=True)
    for _ in range(40):
        z.spiele((0.06, 0.1), (0.24, 0.0))
    z.spiele(*STILL)
    assert z.zeilen == [] and False not in z.whisper.aufrufe


# -- Jeder Weg hinterlässt eine Spur ------------------------------------------------------------------------------------------------------------
def nie_ein_wort(zeile):
    erlaubt = {"ereignis", "grund", "dauer_s", "laut", "schwelle", "taste", "eigen", "arbeitet", "weitere"}
    return set(zeile) <= erlaubt and all(isinstance(w, (int, float, bool)) for k, w in zeile.items() if k not in ("ereignis", "grund"))


def taste_kurz(z):
    z.key = True
    z.spiele((0.24, 0.05))
    z.key = False
    z.spiele((0.1, 0.0))


def taste_dazwischen(z):
    z.spiele((0.4, 0.05))
    z.key = True
    z.spiele((0.1, 0.0))


def neues_mikrofon(z):
    z.spiele((0.4, 0.05))
    z.o._discard = True
    z.spiele((0.1, 0.0))


def aus(z):
    z.spiele((0.4, 0.05))
    z.o.listening.clear()
    z.spiele((0.1, 0.0))


def staut_sich(z):
    for _ in range(8):
        z.o._to_recognise.put_nowait({})
    z.o._end_info = {"nr": 3, "spur": {"dauer_s": 1.2, "laut": 0.05, "schwelle": 0.012, "wort": 9}}
    z.o._hand_over(np.zeros(16000, np.float32), False)


def nur_er_selbst(z):
    z.o.on_cpu, z.o.transcribes_along = True, False
    z.spricht.set()
    z.spiele((3.0, 0.05), (1.0, 0.0))


@pytest.mark.parametrize("weg, grund, worte", [
    (taste_kurz, "zu kurz", "x"), (taste_dazwischen, "Sprechtaste gedrückt", "x"), (neues_mikrofon, "Mikrofon neu geöffnet", "x"), (aus, "hört nicht mehr zu", "x"),
    (staut_sich, "die Erkennung kam nicht nach", "x"), (nur_er_selbst, "eigene Stimme", "x"),
    (lambda z: z.spiele((0.7, 0.05), *STILL), "Fehler: OSError", OSError("geheim")), (lambda z: z.spiele((0.7, 0.05), *STILL), "nur sein Vorlauf erkannt", "Morph, der Nutzer, Morph"),
    (lambda z: z.spiele((0.7, 0.05), *STILL), "kein Wort erkannt", ""), (lambda z: z.spiele((0.6, 0.008), *STILL), "unter der Schwelle", "x")])
def test_jeder_weg_auf_dem_etwas_verschwindet_steht_im_protokoll(weg, grund, worte):
    z = Zimmer(Whisper(worte)).spiele((0.9, 0.0))
    if grund == "nur sein Vorlauf erkannt":
        z.whisper.words = ", ".join(z.o.prompt().split(", ")[:3])  # Rauschen: Whisper sagt nach, was es als Vorlauf bekam
    weg(z)
    zeilen = [x for x in z.zeilen if x["ereignis"] == "ueberhoert"]
    assert [x["grund"] for x in zeilen] == [grund] and z.o.sentences.empty()
    assert nie_ein_wort(zeilen[0]) and zeilen[0]["dauer_s"] > 0.1 and zeilen[0]["laut"] > 0 and zeilen[0]["schwelle"] > 0


def test_kam_der_pc_nicht_nach_steht_auch_das_da(monkeypatch):
    rufe = {}
    strom = N(start=lambda: None)
    monkeypatch.setitem(sys.modules, "sounddevice", N(InputStream=lambda **k: rufe.update(k) or strom, query_devices=lambda *a: []))
    z = Zimmer()
    z.o._open_stream()
    for _ in range(420):
        rufe["callback"](np.zeros((480, 1), np.float32))
    assert z.o._dropped_blocks == 20
    n = iter(range(300))
    monkeypatch.setattr(z.o, "_take_block", lambda roh, *stand: next(n, None) is None and sys.exit() or stand)
    with pytest.raises(SystemExit):
        z.o._loop()
    assert z.zeilen == [{"ereignis": "ueberhoert", "grund": "der PC kam nicht nach", "dauer_s": 0.6, "taste": False, "eigen": False, "arbeitet": False}]


@pytest.mark.parametrize("bloecke", [1, 2, 5, 19])
def test_kein_stueck_ist_zu_kurz_fuer_den_erkenner(bloecke):
    """Der Verdacht vom 23.12.: Stücke bis 0.6 s fielen still weg. Das ging nie, denn die Stille danach zählt mit; jedes landet beim Erkenner."""
    z = Zimmer(mitschreiben=False)
    z.spiele((0.9, 0.0), (bloecke * 0.03, 0.05), *STILL)
    assert len(z.whisper.aufrufe) == 1


# -- Sparsam ----------------------------------------------------------------------------------------------------------------------------------
def test_ein_lautes_zimmer_fuellt_das_protokoll_nicht():
    z = Zimmer(Whisper("")).spiele((0.9, 0.0))
    for _ in range(1500):  # knapp eine Stunde lang alle 2.4 s ein Rumpeln
        z.spiele((0.9, 0.05), (1.5, 0.0))
    assert 15 <= len(z.zeilen) <= 21 and all(map(nie_ein_wort, z.zeilen))
    gezaehlt = len(z.zeilen) + sum(x.get("weitere", 0) for x in z.zeilen)
    assert gezaehlt + z.o._losses[("kein Wort erkannt", False)][2] == 1500  # keines geht verloren, es wird nur gezählt
    vorher = len(z.zeilen)
    z.arbeitet = True  # gleich danach arbeitet er: Dafür ist immer noch Platz
    z.spiele((0.9, 0.05), (1.5, 0.0))
    assert len(z.zeilen) == vorher + 1 and z.zeilen[-1]["arbeitet"]


def test_grundrauschen_und_musik_sind_kein_leises_reden():
    r = np.random.default_rng(1)
    z = Zimmer(Whisper(""))
    for wert in np.concatenate([np.full(300, 0.002), 0.004 + 0.001 * r.random(2000), np.full(100, 0.0)]):
        z.block(float(wert))
    assert z.gruende().count("unter der Schwelle") <= 1  # höchstens der Augenblick, in dem die Musik beginnt


# -- Auf dem Prozessor ---------------------------------------------------------------------------------------------------------------------------
def test_mit_headset_geht_auf_dem_prozessor_kein_langer_satz_unter_waehrend_er_spricht():
    """Dort fiel jede längere Aufnahme in seine Stimme hinein still weg, damit er sich nicht selbst abschreibt. Hörte das Mikrofon ihn aber schon eine halbe Sekunde lang nicht, ist es der Nutzer."""
    z = Zimmer(Whisper("Stopp, das ist die falsche Sitzung."), auf_cpu=True)
    z.spricht.set()
    z.spiele((1.2, 0.0), (2.4, 0.05), (1.0, 0.0))
    assert z.sentences() == ["Stopp, das ist die falsche Sitzung."]


# -- Spät statt verloren ------------------------------------------------------------------------------------------------------------------------
def test_kommt_ein_satz_spaet_an_steht_da_wo_die_zeit_blieb():
    """Um 12:04:45 kam ein Ja 3.8 s nach dem letzten Wort an statt nach einer. Woran es lag, stand nirgends."""
    z = Zimmer(Whisper("Morph, mach es trotzdem.", 0.0))
    job = {"ton": np.zeros(16000, np.float32), "mit_taste": False, "eigen": False, "satzende": z.t - 3.4, "um": z.t - 2.6, "nr": 1, "uebernehmen_n": None}
    z.o._recognise_end(job)
    assert z.zeilen == [{"ereignis": "erkennung_spaet", "wartete_s": 2.6, "aufnahme_s": 0.8, "stau_s": 0.0}]
    z.zeilen.clear()
    z.o._recognise_end({**job, "satzende": z.t - 0.8, "um": z.t})
    assert z.zeilen == []


def test_ein_fehler_beim_schreiben_legt_das_ohr_nicht_still():
    z = Zimmer(Whisper(""))
    fehler = []
    z.o.on_error, z.o.report = fehler.append, lambda *a, **k: 1 / 0
    z.spiele((0.9, 0.0), (0.7, 0.05), *STILL)
    assert fehler and z.o.sentences.empty()


def test_das_hauptprogramm_schreibt_es_ins_protokoll():
    assert "self._graphics_card_full, self.log.write" in main_source()


class Traege(Whisper):
    """Braucht je Lauf so viele Sekunden auf der gestellten Uhr. warm: mit welcher Temperatur der letzte Versuch gelang."""
    def __init__(self, s, worte="Geheimes Wort.", warm=0.0):
        super().__init__(worte, 0.0)
        self.s, self.warm = s, warm

    def transcribe(self, ton, **kw):
        self.zimmer.t += self.s
        teile, info = super().transcribe(ton, **kw)
        return [N(text=t.text, no_speech_prob=0.1, temperature=self.warm) for t in teile], info


def traege(s, **kw):
    w = Traege(s, **{k: v for k, v in kw.items() if k in ("worte", "warm")})
    z = w.zimmer = Zimmer(w, auf_cpu=kw.get("auf_cpu", False))
    z.o._recording = {"nr": 1, "gerufen": False, "frueh": False}
    z.o._recognised_before = True  # die allererste ist ein eigener Fall
    return z


def auftrag(z, **mehr): return {"ton": np.zeros(32000, np.float32), "mit_taste": False, "eigen": False, "satzende": z.t - 0.8, "um": z.t, "nr": 1, "n": 1, "uebernehmen_n": None, "hall": False} | mehr


@pytest.mark.parametrize("art, heisst", [("ende", "Ende"), ("teil", "Teil"), ("weck", "Name")])
def test_dauert_eine_erkennung_ueber_eine_sekunde_steht_da_welche_und_warum(art, heisst):
    """Am 24.12. dauerten einzelne 3 bis 5 s statt 0.2 s, und niemand wusste, welche und warum."""
    z = traege(3.2)
    z.o._handle(art, auftrag(z))
    e, = [e for e in z.zeilen if e["ereignis"] == "erkennung_langsam"]
    assert (e["art"], e["dauer_s"], e["ton_s"], e["laeufe"], e["warum"]) == (heisst, 3.2, 2.0, 1, "wartet") and "Geheim" not in str(e)
    z = traege(0.9)
    z.o._handle(art, auftrag(z))
    assert z.zeilen == []


@pytest.mark.parametrize("warum, bau, job", [
    ("erste", {}, {}), ("wiederholt", {"warm": 0.4}, {}), ("prozessor", {"auf_cpu": True}, {}), ("langer_ton", {}, {"ton": np.zeros(25 * 16000, np.float32)}), ("wiederholt", {"worte": ""}, {"stopp": True})])
def test_was_sich_ueber_den_grund_sagen_laesst(monkeypatch, warum, bau, job):
    z = traege(1.4, **bau)
    z.o._recognised_before = warum != "erste"
    z.o._handle("ende", auftrag(z, **job))
    e, = [e for e in z.zeilen if e["ereignis"] == "erkennung_langsam"]
    assert e["warum"] == warum and e["laeufe"] == (2 if "stopp" in job else 1)


@pytest.mark.parametrize("laden, gelingt", [(0.0, True), (2.0, True), (4.0, True), (4.0, False)])
def test_ist_die_karte_voll_zaehlt_auch_das_laden_des_ersatzes_dazu(laden, gelingt):
    """Im echten Weg wird dort immer ein Modell geladen (__main__._karte_voll), und das dauert länger als das Hören selbst: Trotzdem hielt nicht das Hauptprogramm auf."""
    z = traege(0.3)
    z.whisper.words, ersatz = RuntimeError("CUDA out of memory"), Traege(1.5)
    ersatz.zimmer = z

    def voll():
        z.t += laden
        return ersatz if gelingt else None
    z.o.on_full_card = voll
    z.o._handle("ende", auftrag(z))
    e, = [e for e in z.zeilen if e["ereignis"] == "erkennung_langsam"]
    assert (e["warum"], e["davon_laden_s"]) == ("karte_voll", laden)


def test_nach_dem_laden_kann_es_trotzdem_das_hauptprogramm_sein():
    z = traege(0.2)
    z.whisper.words, ersatz = RuntimeError("CUDA out of memory"), Traege(0.2)
    ersatz.zimmer, z.o.on_full_card = z, lambda: setattr(z, "t", z.t + 0.5) or ersatz
    z.o.on_part = lambda *a: setattr(z, "t", z.t + 9.0)
    z.o._handle("teil", auftrag(z))
    e, = [e for e in z.zeilen if e["ereignis"] == "erkennung_langsam"]
    assert (e["warum"], e["davon_laden_s"]) == ("hauptprogramm", 0.5)


def test_ist_die_karte_voll_oder_haelt_das_hauptprogramm_den_faden_auf_steht_das_da():
    z = traege(1.4)
    z.whisper.words, z.o.on_full_card = RuntimeError("CUDA out of memory"), lambda: z.ersatz
    z.ersatz = Traege(1.4)
    z.ersatz.zimmer = z
    z.o._handle("ende", auftrag(z))
    assert [e["warum"] for e in z.zeilen if e["ereignis"] == "erkennung_langsam"] == ["karte_voll"]
    z = traege(0.2)
    z.o.on_part = lambda *a: setattr(z, "t", z.t + 4.0)
    z.o._handle("teil", auftrag(z))
    e, = z.zeilen
    assert (e["warum"], e["dauer_s"], e["davon_hoeren_s"]) == ("hauptprogramm", 4.2, 0.2)


def test_kam_ein_satz_spaet_an_steht_dabei_womit_der_faden_beschaeftigt_war():
    z = traege(3.0)
    satz = auftrag(z)
    z.o._handle("teil", auftrag(z))  # läuft schon, als der Satz zu Ende ist
    z.o._handle("ende", satz)
    e, = [e for e in z.zeilen if e["ereignis"] == "erkennung_spaet"]
    assert (e["wartete_s"], e["davor"], e["davor_s"]) == (3.0, "Teil", 3.0)
