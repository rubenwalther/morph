"""[freigabe] countdown_nur_mit_taste: Den Countdown (Opus, Helfer des Schwarms) gibt es nur für Aufträge mit gehaltener
Sprechtaste oder getippt. Über das Weckwort gilt die wartende Karte: Das Weckwort kann auch ein Video sagen ("..., lösch die
Datei"), und nach 3 s ohne Abbruch wäre es sonst ausgeführt. Vorgabe an; nur ein ausdrückliches false schaltet es ab."""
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
from dirigent import konfig  # noqa: E402
from dirigent.figur import Figur  # noqa: E402
from dirigent.hirn import Ergebnis  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

OPUS = "claude-opus-5-5"


class Mund:
    def __init__(self):
        self.gesagt, self.spricht, self.toent = [], threading.Event(), threading.Event()
    def sage(self, t): self.gesagt.append(t)
    def still(self): self.spricht.clear()


def dirigent(einstellung="fehlt", modus=None):
    """Ein Dirigent ohne Windows; der Auftrag klickt mit Opus auf "Senden" (der Pförtner fragt dort)."""
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.k = konfig.lies()
    d.k.werte["freigabe"] = {k: v for k, v in d.k["freigabe"].items() if k != "countdown_nur_mit_taste"}
    if einstellung != "fehlt":
        d.k["freigabe"]["countdown_nur_mit_taste"] = einstellung
    d.k["ohr"]["modus"] = modus or d.k["ohr"].get("modus", "")
    d.k["ohr"]["weckwoerter"] = ["dirigent"]
    d.protokoll, d.weg, d.wege, d.buehne, d.mund = Protokoll(None), "api", {}, at.Buehne(), Mund()
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.arbeit, d.stopp = N(zuhoeren=threading.Event()), None, threading.Event()
    d.apps, d.haende, d.umkreise = N(finde=lambda n: None), N(finde_fenster=lambda n: None), N(hat=lambda: False)
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt, toent=d.mund.toent.is_set, karte=lambda: d.freigabe.offen)
    d.karten = at.Freigabe(True)
    d.werkzeuge = Werkzeuge(at.Haende(), at.Augen(), d.buehne, d.mund, d.karten, d.k.regeln, d.protokoll, d.stopp)
    d.werkzeuge.neues_bild()
    d.werkzeuge.gehirn = lambda: (OPUS, "api")
    d.werkzeuge.nur_karte = d.nur_karte  # wie im Hauptprogramm
    d.hand, d._eigenes_fenster_weg, d.schirm_melden = at.Haende(), lambda: None, lambda: None
    d.sprechtaste = N(klemmt=False, seit=None)
    d._satz_sperre = threading.Lock()

    def auftrag(text, markierung=None):
        w = d.werkzeuge
        w.neuer_auftrag()
        p = w.abbild.zum_schirm(100, 100)
        w.haende.unter[p] = Lage("chrome.exe", "Gmail", "Senden", "button")
        w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
        return Ergebnis("fertig", "Erledigt.")
    d.hirn = N(auftrag=auftrag)
    return d


def sage(d, text, mit_taste):
    d.satz(text, mit_taste)
    assert d.arbeit is not None
    d.arbeit.join(5)
    assert not d.arbeit.is_alive()
    return len(d.karten.fragen), len(d.karten.countdowns)


@pytest.mark.parametrize("einstellung", ["fehlt", True, "false", "nein", 0, None])
def test_weckwort_heisst_karte_ausser_ausdruecklich_false(einstellung):
    """Ein Video sagt "Dirigent, lösch ...": wartende Karte statt 3 s Countdown. Jeder Wert ausser false lässt es an."""
    d = dirigent(einstellung)
    assert sage(d, "Dirigent, schick die Mail", False) == (1, 0)


def test_mit_taste_oder_getippt_bleibt_der_countdown():
    d = dirigent()
    assert sage(d, "Schick die Mail", True) == (0, 1)  # Sprechtaste gehalten, auch: im Fenster getippt (konsole)


def test_ausdruecklich_false_wie_bisher():
    d = dirigent(False)
    assert sage(d, "Dirigent, schick die Mail", False) == (0, 1)


def test_nach_dem_weckwort_allein_gilt_der_naechste_satz_als_weckwort():
    """ "Dirigent" allein, dann innert 8 s der Auftrag: kam ohne Taste, also Karte."""
    d = dirigent()
    d.satz("Dirigent", False)
    assert sage(d, "Schick die Mail", False) == (1, 0)


def test_ein_satz_waehrend_des_auftrags_aendert_nichts():
    """Gemerkt wird beim Start des Auftrags, nicht beim letzten Satz: Ein Satz mit Taste, während der Auftrag läuft,
    schaltet für den laufenden Auftrag den Countdown nicht frei."""
    d = dirigent()
    gestartet, weiter = threading.Event(), threading.Event()
    alt = d.hirn.auftrag

    def langsam(text, markierung=None):
        gestartet.set()
        weiter.wait(5)
        return alt(text, markierung)
    d.hirn = N(auftrag=langsam)
    d.satz("Dirigent, schick die Mail", False)
    assert gestartet.wait(5)
    d.satz("Und noch etwas", True)  # vorgemerkt; hier zählt nur der laufende Auftrag
    d.alltag.gestoppt()
    weiter.set()
    d.arbeit.join(5)
    assert (len(d.karten.fragen), len(d.karten.countdowns)) == (1, 0)


def test_hoer_immer_zu_bleibt_karte_auch_mit_false():
    d = dirigent(False, modus="immer")
    assert sage(d, "Schick die Mail bitte", False) == (1, 0)


@pytest.mark.parametrize("einstellung,mit_taste,soll", [("fehlt", False, "karte"), ("fehlt", True, "countdown"),
                                                        (False, False, "countdown"), (True, False, "karte")])
def test_schwarm_helfer_ebenso(einstellung, mit_taste, soll):
    d = dirigent(einstellung)
    d.freigabe, d.hand = at.Freigabe(True), at.Haende()
    d._auftrag_mit_taste, d._zuletzt_da = mit_taste, time.monotonic()  # der Nutzer ist da (sonst wartet die Karte immer: tests/test_befunde_ac.py)
    assert d._schwarm_frage("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt") is True
    assert (len(d.freigabe.fragen), len(d.freigabe.countdowns)) == ((1, 0) if soll == "karte" else (0, 1))


def test_konfig_nur_false_schaltet_ab():
    f = konfig.countdown_nur_mit_taste
    assert f({}) is True and f({"freigabe": {}}) is True and f({"freigabe": {"countdown_nur_mit_taste": True}}) is True
    assert f({"freigabe": {"countdown_nur_mit_taste": "false"}}) is True and f({"freigabe": "kaputt"}) is True
    assert f({"freigabe": {"countdown_nur_mit_taste": False}}) is False
