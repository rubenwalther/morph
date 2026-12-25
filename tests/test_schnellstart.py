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
from dirigent import bericht, konfig, kosten, ohr, weiche  # noqa: E402
from dirigent import hirn as hirnmodul  # noqa: E402
from dirigent.koordinaten import Abbild  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import VORAB_MAX_S, Werkzeuge  # noqa: E402

K = konfig.lies()
BLOCK_S = 480 / ohr.RATE  # 0.03 s


class Uhr:
    def __init__(self, t=1000.0):
        self.t = t

    def __call__(self):
        return self.t


# -- 1. Messgrösse ------------------------------------------------------------------------------------------------------
def werkzeuge(augen=None, uhr=None):
    w = Werkzeuge(at.Haende(), augen or at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(True), K.regeln, Protokoll(None),
                  at.stoppknopf())
    if uhr is not None:
        w.uhr = uhr
    return w


def test_erste_aktion_ist_das_erste_sichtbare_werkzeug():
    uhr = Uhr(100.0)
    w = werkzeuge(uhr=uhr)
    w.neues_bild()
    w.satzende = 99.0
    w.neuer_auftrag()
    uhr.t = 100.4
    w.runde([at.ruf("screenshot", True)])  # ein Bild ist keine Aktion
    uhr.t = 101.2
    w.runde([at.ruf("left_click", True, coordinate=[5, 5])])
    uhr.t = 103.0
    w.runde([at.ruf("type", True, text="hallo")])
    z = w.satz_zeiten(100.9, 104.0)
    assert z == {"erstes_werkzeug": "screenshot", "bis_aktion_s": 2.2, "bis_antwort_s": 1.9}
    w.neuer_auftrag()  # der Abo-Weg ruft das beim kalten Wiederholen nochmals: das Satzende bleibt
    assert w.satzende == 99.0 and w.erste_aktion_t is None and w.erstes_werkzeug == ""


def test_reine_antwort_zaehlt_bis_der_satz_fertig_ist():
    w = werkzeuge(uhr=Uhr(50.0))
    w.satzende = 48.0
    w.neuer_auftrag()
    assert w.satz_zeiten(49.0, 51.5)["bis_aktion_s"] == 3.5


def test_getippt_hat_kein_satzende():
    w = werkzeuge()
    assert w.satz_zeiten(1.0, 2.0) == {"erstes_werkzeug": ""}


def test_api_weg_schreibt_bis_aktion_und_bis_antwort(tmp_path):
    w = werkzeuge()
    p = Protokoll(tmp_path / "p.jsonl")
    w.protokoll = p
    w.satzende = w.uhr() - 1.0
    k = at.Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.text("Fertig.")))
    e = hirnmodul.Hirn(k, w, K, kosten.Kostenbuch(tmp_path / "k.json", 1, 5, 40), p).auftrag("Klick")
    tempo = next(z for z in p.zeilen if z["ereignis"] == "tempo")
    assert 1.0 <= tempo["bis_antwort_s"] <= tempo["bis_aktion_s"] < 3 and tempo["erstes_werkzeug"] == "left_click"
    assert e.zeiten["bis_aktion_s"] == tempo["bis_aktion_s"]
    zeile = bericht.tempo(bericht.letzter_auftrag(bericht.zeilen(tmp_path / "p.jsonl")))
    assert zeile.startswith(f"Vom Satzende bis zur ersten Aktion {tempo['bis_aktion_s']:.1f} s (bis zur ersten Antwort von Claude")


def test_bericht_nennt_die_messgroesse_zuerst():
    z = {"gesamt_s": 9.0, "modell_s": 6.0, "erstes_s": 2.0, "bis_aktion_s": 2.34, "bis_antwort_s": 1.61, "erstes_werkzeug": "oeffne"}
    s = bericht.tempo_satz(z)
    assert s.startswith("Vom Satzende bis zur ersten Aktion 2.3 s (bis zur ersten Antwort von Claude 1.6 s). Zeit 9.0 s:")
    assert "Erstes Werkzeug: oeffne." in s
    assert bericht.tempo_satz({"gesamt_s": 9.0}).startswith("Zeit 9.0 s")  # getippt: wie bisher


def mini_dirigent(modus="morph", beschaeftigt=False):
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.k = konfig.lies()
    d.k["ohr"]["modus"] = modus
    d.protokoll, d.weg, d.buehne, d._satz_sperre = Protokoll(None), "api", at.Buehne(), threading.Lock()
    d.mund = N(gesagt=[], spricht=threading.Event(), toent=threading.Event(), sage=lambda t: None, still=lambda: None)
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.stopp = N(zuhoeren=threading.Event()), threading.Event()
    d.arbeit = N(is_alive=lambda: True) if beschaeftigt else None
    d.apps, d.haende, d.umkreise = N(finde=lambda n: None), N(finde_fenster=lambda n: None), N(hat=lambda: False)
    d.figur = at.figur(d.buehne)
    d.vorab = []
    d.werkzeuge = N(vorbereiten_im_hintergrund=lambda: d.vorab.append(1))
    d.auftraege, d.feste, d.saetze_direkt = [], [], []
    d.auftrag = lambda text, befehl=None, markierung=None: d.auftraege.append((text, getattr(d, "_satzende_jetzt", None)))
    d.fest = lambda b: d.feste.append(b) or True
    d.beenden = lambda wie="dirigent": d.feste.append(("beenden", wie))
    d.einstellen = lambda was, wert: d.feste.append(("einstellen", was, wert)) or ""
    d.zuhoermodus = lambda m: d.feste.append(("ohr", m)) or ""
    return d


def test_satzende_geht_an_den_auftrag():
    d = mini_dirigent()
    d.satz("Morph, öffne den Rechner und rechne", False, 0.4, False, satzende=123.5, wie="mitschrift", nr=4)
    assert d.auftraege == [("öffne den Rechner und rechne", 123.5)]
    d.satz("Öffne den Kalender bitte", True)  # getippt oder ohne Angabe: kein Satzende
    assert d.auftraege[-1][1] is None


def test_hauptprogramm_reicht_satzende_durch():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "satzende=rest[1] if len(rest) > 1 else None" in quelle and "nr=rest[3] if len(rest) > 3 else None" in quelle
    assert "self.werkzeuge.satzende = satzende" in quelle
    assert "teilstueck=self.teilstueck, pause=self.pause_im_satz" in quelle
    assert '"Grafikkarte" in wie' in quelle  # Mitschreiben nur auf der Grafikkarte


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
    o = ohr.Ohr(Erkenner(text), {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de", "weckwoerter": ["morph", "dirigent"]},
                lambda: zustand["an"])
    o.zuhoeren.set()
    o._uhr = uhr
    o.mitschreiben = mitschreiben
    o.bestellt, o.pausen, o.teile, o.enden = [], [], [], []
    o.pause = lambda mit, eigen, nr: o.pausen.append((mit, eigen, nr, uhr.t))
    o.teilstueck = lambda text, mit, eigen, nr: o.teile.append((text, mit, eigen, nr))
    echt = o._teil_bestellen

    def bestellen(stueck, pause, eigen):
        echt(stueck, pause, eigen)
        with o._sperre:
            job, o._teil_job = o._teil_job, None
        o.bestellt.append(job)
        if sofort:
            o._teil_erkennen(job)
    o._teil_bestellen = bestellen
    weiter = o._weiter

    def weiter_mit_zeit(ton, mit, eigen=False):
        o.enden.append({"t": uhr.t, "n": len(ton), "mit": mit, **(o._ende_info or {})})
        weiter(ton, mit, eigen)
    o._weiter = weiter_mit_zeit

    def naechster():
        if not bloecke:
            raise SystemExit
        wert, an = bloecke.pop(0)
        zustand["an"] = an
        uhr.t += BLOCK_S
        return np.full(480, wert, np.float32)
    o._ton = N(get=naechster)
    with pytest.raises(SystemExit):
        o._schleife()
    return o


SPRECHEN = [(0.05, False)] * 40  # 1.2 s
STILL = [(0.0, False)] * 40


@pytest.mark.parametrize("text,fertig", [
    ("Morph, öffne den Rechner.", True), ("Öffne den Rechner und rechne 27 mal 14", True), ("Öffne den Rechner und", False),
    ("Öffne den Rechner und.", False), ("Rechne 27 mal", False), ("Schreib eine Mail an", False), ("Öffne Spotify", False),
    ("Morph", False), ("Morph, öffne", False), ("Öffne den Rechner,", False), ("Öffne den Rechner ...", False),
    ("Zeig mir das Wetter für morgen", True), ("Mach das Fenster mit dem", False), ("Spiel Musik von Queen bitte", True)])
def test_klingt_fertig(text, fertig):
    assert ohr.klingt_fertig(text, ("morph",)) is fertig


def test_satzende_kurz_wenn_es_fertig_klingt():
    o = ohr_mit(SPRECHEN + STILL)
    assert len(o.enden) == 1 and len(o.bestellt) == 1 and o.bestellt[0]["pause"]
    e = o.enden[0]
    assert ohr.ENDE_KURZ_S - 1e-6 < e["t"] - e["satzende"] < ohr.ENDE_KURZ_S + 2 * BLOCK_S  # 0.45 statt 0.8 s
    assert e["uebernehmen_n"] == o.bestellt[0]["n"]


@pytest.mark.parametrize("text", ["Morph öffne den Rechner und", "Morph", "Öffne Spotify"])
def test_satzende_wie_bisher_wenn_er_wohl_weiterspricht(text):
    o = ohr_mit(SPRECHEN + STILL, text=lambda n: text)
    e = o.enden[0]
    assert ohr.ENDE_S < e["t"] - e["satzende"] < ohr.ENDE_S + 2 * BLOCK_S


def test_satzende_wie_bisher_wenn_das_teilstueck_noch_nicht_erkannt_ist():
    o = ohr_mit(SPRECHEN + STILL, sofort=False)
    e = o.enden[0]
    assert ohr.ENDE_S < e["t"] - e["satzende"] < ohr.ENDE_S + 2 * BLOCK_S


def test_auf_dem_prozessor_kein_mitschreiben():
    o = ohr_mit(SPRECHEN + STILL, mitschreiben=False)
    e = o.enden[0]
    assert o.bestellt == [] and o.pausen == [] and e["uebernehmen_n"] is None
    assert ohr.ENDE_S < e["t"] - e["satzende"] < ohr.ENDE_S + 2 * BLOCK_S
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
    job = o._erkennen.get_nowait()
    vorher = len(o.erkenner.aufrufe)
    o._ende_erkennen(job)
    text, mit, sek, eigen, satzende, wie, nr = o.saetze.get_nowait()
    assert (text, wie) == ("Morph öffne den Rechner", "mitschrift") and len(o.erkenner.aufrufe) == vorher  # nicht nochmals
    assert satzende == o.enden[0]["satzende"] and nr == job["nr"]


def test_leises_nach_dem_teilstueck_heisst_ganz_neu_erkennen():
    """Gleich gut wie bisher: Ist nach dem Teilstück auch nur Leises zu hören (unter der Sprachschwelle, ein leises Wort am
    Schluss), wird die ganze Aufnahme wie früher einmal erkannt."""
    leise = [(0.0, False)] * 8 + [(0.014, False)] * 5  # über dem Grundrauschen, unter der Sprachschwelle
    o = ohr_mit(SPRECHEN + leise + STILL)
    e = o.enden[0]
    assert e["uebernehmen_n"] is None and ohr.ENDE_S < e["t"] - e["satzende"]
    job = o._erkennen.get_nowait()
    o._ende_erkennen(job)
    assert o.saetze.get_nowait()[5] == "ganz" and o.erkenner.aufrufe[-1] == len(job["ton"])


def test_neue_sprache_nach_dem_teilstueck_heisst_ganz_neu_erkennen():
    o = ohr_mit(SPRECHEN + [(0.0, False)] * 8 + [(0.05, False)] * 3 + STILL, sofort=False)
    job = o._erkennen.get_nowait()
    o._teil_fertig = {"nr": job["nr"], "n": o.bestellt[0]["n"], "text": "Morph öffne den Rechner"}  # das alte Teilstück
    o._ende_erkennen(job)
    assert o.saetze.get_nowait()[5] == "ganz"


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
    o = ohr.Ohr(Erkenner(), {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: False)
    o._a = {"nr": 5}
    o._teil_job = {"nr": 5, "x": 1}
    o._erkennen.put({"nr": 4})
    assert o._naechster() == ("ende", {"nr": 4})
    assert o._naechster() == ("teil", {"nr": 5, "x": 1})
    o._teil_job = {"nr": 4}  # die Aufnahme 4 ist längst zu Ende
    threading.Timer(0.2, lambda: (o._erkennen.put({"nr": 6}), o._wecker.set())).start()
    assert o._naechster() == ("ende", {"nr": 6}) and o._teil_job is None


def test_bestellen_wartet_nie():
    """Das Ohr bestellt nur (ein Platz, das Neueste gewinnt); erkannt wird im eigenen Faden."""
    o = ohr.Ohr(None, {"immer_zuhoeren": False, "mikrofon": "", "sprache": "de"}, lambda: False)
    o._neu(False)
    for n in range(3):
        o._a["n"] = (n + 1) * 480
        o._teil_bestellen([np.zeros((n + 1) * 480, np.float32)], True, False)
    assert o._teil_job["n"] == 3 * 480 and o._wecker.is_set()


# -- 5./6. Hauptprogramm: Teilstücke geben nur Notstopp und Bild ------------------------------------------------------------
def test_stopp_im_mitgeschriebenen_haelt_sofort_an_und_nur_einmal():
    d = mini_dirigent(beschaeftigt=True)
    d.teilstueck("Stopp, mach das", False, False, 7)
    assert d.stopp.is_set() and any(z["ereignis"] == "notstopp_frueh" for z in d.protokoll.zeilen)
    d.stopp.clear()
    d.teilstueck("Stopp, mach das anders", False, False, 7)  # dieselbe Aufnahme: nicht nochmals
    assert not d.stopp.is_set()
    d._satz_nr = 7
    d._satz("Stopp", False)  # Endergebnis derselben Aufnahme
    assert not d.stopp.is_set()
    d._satz_nr = 8
    d._satz("Stopp", False)  # eine neue Aufnahme
    assert d.stopp.is_set()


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
        d.mund.spricht.set()
        d.mund.toent.set()
    d.teilstueck(text, taste, eigen, 1)
    assert d.stopp.is_set() is soll


def test_frueher_stopp_nur_wenn_etwas_laeuft():
    d = mini_dirigent(beschaeftigt=False)
    d.teilstueck("Stopp die Musik", False, False, 1)
    assert not d.stopp.is_set()
    d.freigabe.offen = True  # eine Karte wartet: Stopp schliesst sie
    d.teilstueck("Stopp", False, False, 2)
    assert d.stopp.is_set()


FESTE = ["Schlaf", "Dirigent beenden", "Alles beenden", "Wisch weg", "Hör immer zu", "Nur noch auf Morph", "Nimm Opus",
         "Schalte auf das Abo", "Abschicken", "Verwerfen", "Schwarm zu", "Was hat das gekostet",
         "Öffne den Rechner", "Morph, schlaf", "Morph, abschicken"]


@pytest.mark.parametrize("modus", ["morph", "immer"])
@pytest.mark.parametrize("offen", [False, True])
@pytest.mark.parametrize("taste", [False, True])
def test_feste_befehle_nie_aus_teilstuecken(modus, offen, taste):
    """Feste Befehle, Aufträge und die Karte ("abschicken") gibt es nur aus dem Endergebnis, nie aus dem Mitgeschriebenen."""
    d = mini_dirigent(modus)
    d.freigabe.offen = offen
    d._satz = lambda *a, **kw: d.saetze_direkt.append(a)
    d.satz = lambda *a, **kw: d.saetze_direkt.append(a)
    for nr, text in enumerate(FESTE):
        d.teilstueck(text, taste, False, nr)
    assert d.auftraege == [] and d.feste == [] and d.saetze_direkt == [] and d.freigabe_post.empty()
    assert not d.figur.schlaeft and d.k["ohr"]["modus"] == modus and not d.stopp.is_set()


@pytest.mark.parametrize("text,taste,modus,eigen,soll", [
    ("Morph, öffne den", False, "morph", False, True), ("Öffne den Rechner", False, "morph", False, False),
    ("Öffne den Rechner", True, "morph", False, True), ("Öffne den Rechner", False, "immer", False, True),
    ("Öffne den Rechner", False, "immer", True, False), ("Vielen Dank.", False, "immer", False, False)])
def test_erstes_bild_wenn_ein_auftrag_wahrscheinlich_ist(text, taste, modus, eigen, soll):
    d = mini_dirigent(modus)
    d.teilstueck(text, taste, eigen, 3)
    assert bool(d.vorab) is soll


def test_erstes_bild_nie_waehrend_eines_auftrags():
    d = mini_dirigent(beschaeftigt=True)
    d.teilstueck("Morph, öffne den Rechner", True, False, 1)
    d.pause_im_satz(True, False, 1)
    assert d.vorab == []


def test_pause_bereitet_das_bild_vor():
    d = mini_dirigent("morph")
    d.pause_im_satz(False, False, 4)  # niemand hat "Morph" gesagt
    assert d.vorab == []
    d.teilstueck("Morph öffne den", False, False, 4)
    d.pause_im_satz(False, False, 4)
    d.pause_im_satz(True, False, 9)  # Sprechtaste losgelassen
    assert len(d.vorab) == 3
    d.k["gehirn"]["vorab_bild"] = False
    d.pause_im_satz(True, False, 10)
    assert len(d.vorab) == 3


# -- 4. Erstes Bild schon beim Sprechen ------------------------------------------------------------------------------------
class Augen(at.Augen):
    """Augen mit vorab, zeiger_schirm und unveraendert."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.zeiger, self.gleich, self.vorab_bilder, self.nummer = 0, True, 0, 0

    def zeiger_schirm(self): return self.zeiger
    def folge_dem_zeiger(self): self.nummer = self.zeiger
    def bild(self, nr=None):
        self.nummer = self.nummer if nr is None else nr
        self.bilder += 1
        return b"\xff\xd8neu", Abbild.von(*self.schirme[self.nummer])
    def vorab(self, nr):
        self.vorab_bilder += 1
        return b"\xff\xd8vorab", Abbild.von(*self.schirme[nr]), ("merkmal", nr)
    def unveraendert(self, nr, abbild, merkmal): return self.gleich and merkmal == ("merkmal", nr)


def test_vorab_bild_wird_genommen_wenn_frisch_und_gleich():
    uhr = Uhr()
    w = werkzeuge(Augen(), uhr)
    w.haende.offen = [N(prozess="calc.exe", titel="Rechner")]
    w.vorbereiten()
    w.haende.offen = [N(prozess="notepad.exe", titel="Editor")]  # danach: zählt nicht, die Lage gehört zum Bild
    uhr.t += VORAB_MAX_S - 0.1
    assert w.erstes_bild() == b"\xff\xd8vorab" and w.augen.bilder == 0
    assert w.abbild == Abbild.von(0, 0, 2560, 1440) and w.fenster_text_erst() == "calc.exe: Rechner"
    assert w.fenster_text_erst() == "notepad.exe: Editor"  # nur einmal
    assert w.erstes_bild() == b"\xff\xd8neu"  # ein vorab gemachtes Bild gilt nur einmal


@pytest.mark.parametrize("was,grund", [("alt", "zu alt"), ("schirm", "anderer Bildschirm"), ("geaendert", "Bildschirm geändert")])
def test_vorab_bild_wird_neu_gemacht(was, grund):
    uhr = Uhr()
    augen = Augen(schirme=((0, 0, 2560, 1440), (2560, 0, 1920, 1080)))
    w = werkzeuge(augen, uhr)
    p = w.protokoll
    w.vorbereiten()
    if was == "alt":
        uhr.t += VORAB_MAX_S + 0.1
    elif was == "schirm":
        augen.nummer = 1  # die Maus ist inzwischen auf dem anderen Bildschirm (schirm_melden)
    else:
        augen.gleich = False
    assert w.erstes_bild() == b"\xff\xd8neu" and augen.bilder == 1
    assert any(z["ereignis"] == "vorab_bild" and z.get("grund") == grund for z in p.zeilen)


def test_vorbereiten_im_hintergrund_wartet_nie_und_der_auftrag_wartet_kurz():
    augen = Augen()
    w = werkzeuge(augen)
    los = threading.Event()
    echt = augen.vorab
    augen.vorab = lambda nr: (los.wait(2), echt(nr))[1]
    t = time.monotonic()
    w.vorbereiten_im_hintergrund()
    w.vorbereiten_im_hintergrund()  # läuft schon: kein zweiter Faden
    assert time.monotonic() - t < 0.1
    threading.Timer(0.1, los.set).start()
    assert w.erstes_bild() == b"\xff\xd8vorab" and augen.vorab_bilder == 1


def test_api_weg_schickt_das_vorab_bild_als_erstes(tmp_path):
    augen = Augen()
    w = werkzeuge(augen)
    w.vorbereiten()
    k = at.Klient(at.antwort(at.text("Erledigt.")))
    hirnmodul.Hirn(k, w, K, kosten.Kostenbuch(tmp_path / "k.json", 1, 5, 40), w.protokoll).auftrag("Was siehst du?")
    erste = k.anfragen[0]["messages"][0]["content"]
    assert erste[0]["type"] == "image" and base64.b64decode(erste[0]["source"]["data"]) == b"\xff\xd8vorab"
    assert augen.bilder == 0
    assert "kein `screenshot`" in hirnmodul.SYSTEM


# -- Schwärzung im vorab gemachten Bild (echte Augen mit nachgebautem mss und PIL) ----------------------------------------
class Schirm:
    """Ein nachgebauter Bildschirm 800x600: Pixel als Bytes, dazu die Fensterliste."""
    def __init__(self):
        self.pixel = bytearray(800 * 600 * 4)
        self.fenster = [N(hwnd=2, prozess="notepad.exe", titel="Editor", links=0, oben=0, rechts=500, unten=400, klein=False)]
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
    from dirigent.augen import Augen as EchteAugen
    augen = EchteAugen(lambda: list(schirm.fenster), K.regeln, lambda: (10, 10))
    return augen, schirm


KEEPASS = N(hwnd=9, prozess="keepass.exe", titel="Datenbank - KeePass", links=100, oben=100, rechts=400, unten=300, klein=False)


def schwarz(jpeg: bytes) -> list:
    return [op[1] for op in json.loads(jpeg)["ops"] if op[0] == "schwarz"]


def test_vorab_bild_hat_dieselbe_schwaerzung(echte_augen):
    augen, schirm = echte_augen
    schirm.fenster.insert(0, KEEPASS)
    jpeg, a = augen.bild(0)
    vorab, a2, merkmal = augen.vorab(0)
    assert vorab == jpeg and a2 == a and schwarz(vorab) == [[98, 98, 402, 302]] * 2
    w = werkzeuge(augen)
    w.vorbereiten()
    augen.folge_dem_zeiger()
    erst = w.erstes_bild()
    assert erst == jpeg and schwarz(erst) == [[98, 98, 402, 302]] * 2
    assert any(z["ereignis"] == "vorab_bild" and z.get("genutzt") for z in w.protokoll.zeilen)


def test_gesperrtes_fenster_nach_dem_vorab_bild_heisst_neues_bild(echte_augen):
    """Geht nach dem vorab gemachten Bild ein gesperrtes Fenster auf (die Pixel bleiben hier gleich, um die Fensterprüfung
    allein zu prüfen), nimmt der Auftrag ein neues Bild, und darin ist das Fenster schwarz."""
    augen, schirm = echte_augen
    w = werkzeuge(augen)
    w.vorbereiten()
    assert schwarz(w._vorab["jpeg"]) == []
    schirm.fenster.insert(0, KEEPASS)
    augen.folge_dem_zeiger()
    jpeg = w.erstes_bild()
    assert schwarz(jpeg) == [[98, 98, 402, 302]] * 2
    assert any(z["ereignis"] == "vorab_bild" and z.get("grund") == "Bildschirm geändert" for z in w.protokoll.zeilen)


def test_geaenderte_pixel_heissen_neues_bild(echte_augen):
    augen, schirm = echte_augen
    vorab, a, merkmal = augen.vorab(0)
    assert augen.unveraendert(0, a, merkmal)
    schirm.pixel[: len(schirm.pixel) // 2] = b"\x80" * (len(schirm.pixel) // 2)  # ein neues Fenster, ein Video
    assert not augen.unveraendert(0, a, merkmal)


def test_fenster_aendern_sich_waehrend_des_fotos(echte_augen):
    augen, schirm = echte_augen
    schirm.waehrend = lambda: schirm.fenster.insert(0, KEEPASS)
    jpeg, a, merkmal = augen.vorab(0)
    schirm.waehrend = None
    assert merkmal is None and not augen.unveraendert(0, a, merkmal)
    assert schwarz(jpeg) == [[98, 98, 402, 302]]  # das Fenster aus der Liste danach ist trotzdem schwarz


def test_vorab_stellt_den_bildschirm_des_dirigenten_nicht_um(echte_augen):
    augen, _ = echte_augen
    augen.nummer = 0
    augen.vorab(1)
    assert augen.nummer == 0 and augen.schirm(1) == (800, 0, 800, 600) and augen.schirm() == (0, 0, 800, 600)


# -- Stoppuhr für ein Video ---------------------------------------------------------------------
@pytest.mark.parametrize("satz,an", [("Stoppuhr an", "an"), ("Stoppuhr aus", "aus"), ("Stopuhr an.", "an"), ("Starte die Stoppuhr", "an"),
                                      ("Zeig die Stoppuhr", "an"), ("Stoppuhr weg", "aus"), ("Versteck die Stoppuhr", "aus"),
                                      ("Schalte die Stoppuhr aus", "aus"), ("Stop-Uhr ein", "an")])
def test_stoppuhr_befehl(satz, an):
    b = weiche.verstehe(satz)
    assert (b.art, b.teile) == ("stoppuhr", (an,)) and not weiche.stopp_am_anfang(satz)  # nie ein Notstopp


@pytest.mark.parametrize("satz", ["Stell eine Stoppuhr auf fünf Minuten", "Stoppuhr", "Öffne die Stoppuhr-App"])
def test_stoppuhr_nur_ganze_saetze(satz):
    assert weiche.verstehe(satz).art != "stoppuhr"


def uhr_post(d):
    return [x for x in d.buehne.post if x.get("art") == "stoppuhr"]


def test_stoppuhr_zeigt_dieselbe_zahl_wie_das_protokoll(tmp_path):
    """Eine Quelle: Die Zahl, bei der die Stoppuhr anhält, ist bis_aktion_s im Eintrag tempo und in der Liste."""
    uhr = Uhr(200.0)
    w = werkzeuge(uhr=uhr)
    p = Protokoll(tmp_path / "p.jsonl")
    w.protokoll = p
    d = mini_dirigent()
    d.werkzeuge, d.protokoll = w, p
    w.bei_erster_aktion = d._stoppuhr_halt
    assert "Stoppuhr an" in d.stoppuhr(True)
    d._satz_nr = 3
    w.satzende = 198.766  # Der Nutzer hörte vor 1.234 s auf zu sprechen

    class Klient(at.Klient):
        def stream(self, **kw):
            uhr.t += 0.9  # Claude denkt
            return super().stream(**kw)
    k = Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5])), at.antwort(at.text("Fertig.")))
    d._stoppuhr_los(w.satzende)
    assert uhr_post(d)[-1]["zustand"] == "laeuft" and abs(uhr_post(d)[-1]["seit_ms"]) >= 0
    e = hirnmodul.Hirn(k, w, K, kosten.Kostenbuch(tmp_path / "k.json", 1, 5, 40), p).auftrag("Rechne 27 mal 14")
    halt = [x for x in uhr_post(d) if x["zustand"] == "halt"]
    tempo = next(z for z in p.zeilen if z["ereignis"] == "tempo")
    assert halt[0]["wert"] == tempo["bis_aktion_s"] == 2.13  # 200.9 - 198.766, beim Beginn des Klicks
    d._stoppuhr_ergebnis("Rechne 27 mal 14", e)
    letzte = uhr_post(d)[-1]
    assert letzte["zustand"] == "halt" and letzte["wert"] == 2.13 and letzte["liste"] == [{"text": "Rechne 27 mal 14", "s": 2.13, "fertig": True}]
    assert letzte["median"] == 2.13 and letzte["anzahl"] == 1
    zeilen = bericht.zeilen(tmp_path / "p.jsonl")
    assert "Median 2.13 s" in bericht.messung(zeilen)


def test_stoppuhr_laeuft_ab_dem_satzende_und_bricht_ab_ohne_auftrag():
    d = mini_dirigent("morph")
    d.stoppuhr(True)
    d.satz_zu_ende(False, False, 4, time.monotonic())  # ohne "Morph": vielleicht nicht an ihn gerichtet
    assert uhr_post(d)[-1]["zustand"] == "bereit"
    d.satz_zu_ende(True, False, 5, time.monotonic() - 0.3)  # Sprechtaste losgelassen vor 0.3 s
    assert uhr_post(d)[-1]["zustand"] == "laeuft" and uhr_post(d)[-1]["seit_ms"] >= 300
    d.satz("Wisch weg", True, 0.2, False, satzende=time.monotonic() - 0.5, nr=5)  # fester Befehl: kein bis_aktion_s
    assert uhr_post(d)[-1]["zustand"] == "bereit" and d.auftraege == []
    d.satz_zu_ende(False, True, 6, time.monotonic())  # eigene Stimme
    assert uhr_post(d)[-1]["zustand"] == "bereit"


def test_stoppuhr_aus_und_ohne_stoppuhr_nichts():
    d = mini_dirigent()
    d.satz_zu_ende(True, False, 1, time.monotonic())
    d._stoppuhr_halt(1.0)
    assert uhr_post(d) == []
    d.stoppuhr(True)
    assert d.stoppuhr(False) == "Stoppuhr aus." and uhr_post(d)[-1] == {"art": "stoppuhr", "an": False}
    assert [z["an"] for z in d.protokoll.zeilen if z["ereignis"] == "stoppuhr"] == [True, False]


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
    m = bericht.messung(alle)
    assert m.startswith("Messung seit Stoppuhr an (21.12. 19:02): 4 Aufträge, 3 fertig.")
    assert "Median 2.10 s (3 Werte, kürzester 1.50 s, längster 3.30 s)" in m
    assert "über die API (gebucht): im Schnitt 0.020 USD" in m and "Gegenwert laut Claude Code" in m and "0.060 USD" in m
    assert "  2. fertig, bis zur ersten Aktion 1.50 s, gesamt 6.0 s, abo, Gegenwert 0.060 USD" in m
    assert "ohne Satzende" in m
    assert "fehlt \"Stoppuhr an\"" in bericht.messung([zeile("ende", art="fertig")])


def test_bericht_messung_auf_der_kommandozeile(tmp_path, monkeypatch, capsys):
    from dirigent import __main__ as haupt
    (tmp_path / "protokoll-2026-12.jsonl").write_text("\n".join(json.dumps(z) for z in [
        zeile("stoppuhr", an=True), zeile("tempo", bis_aktion_s=2.0), zeile("ende", art="fertig", usd=0.04)]), encoding="utf-8")
    monkeypatch.setattr(konfig, "datenordner", lambda: tmp_path)
    monkeypatch.setattr(konfig, "lies_nachsichtig", lambda wurzel=None: {"ohr": {"sprache": "de"}})  # haupt() liest sonst einstellungen.toml
    assert haupt.haupt(["bericht", "messung"]) == 0
    assert "1 Aufträge, 1 fertig" in capsys.readouterr().out
    assert haupt.haupt(["bericht", "2"]) == 0 and haupt.haupt(["bericht", "quatsch"]) == 2


def test_buehne_kennt_die_stoppuhr():
    web = konfig.WURZEL / "dirigent" / "web"
    js, css, html = ((web / n).read_text(encoding="utf-8") for n in ("buehne.js", "buehne.css", "buehne.html"))
    assert "stoppuhr: stoppuhr" in js and 'id="stoppuhr"' in html and "textContent" in js
    assert "#stoppuhr{" in css and "pointer-events:none" in css.split("#stoppuhr{")[1].split("}")[0]


def test_ohr_meldet_aufnahmen_ohne_satz():
    """Die Stoppuhr startet beim Satzende, bevor feststeht, ob ein Satz herauskommt: Das Ohr meldet, wenn keiner kommt."""
    o = ohr_mit(SPRECHEN + STILL, text=lambda n: "", mitschreiben=False)
    leer = []
    o.leer = leer.append
    o._ende_erkennen(o._erkennen.get_nowait())  # die Erkennung liefert nichts
    assert o.saetze.empty() and leer == [o.enden[0]["nr"]]
    o._ende_info = {"nr": 9}
    o._weiter(np.zeros(1000, np.float32), True)  # Taste nur angetippt: unter 0.3 s
    assert leer[-1] == 9


def test_stoppuhr_hoert_auf_wenn_kein_satz_kommt():
    d = mini_dirigent("immer")
    d.stoppuhr(True)
    d.satz_zu_ende(False, False, 3, time.monotonic())
    assert uhr_post(d)[-1]["zustand"] == "laeuft"
    d.kein_satz(2)  # eine andere Aufnahme
    assert uhr_post(d)[-1]["zustand"] == "laeuft"
    d.kein_satz(3)
    assert uhr_post(d)[-1]["zustand"] == "bereit"
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "satzende=self.satz_zu_ende, leer=self.kein_satz" in quelle
