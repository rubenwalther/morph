"""Ein "Stopp" geht nie unter. Am 23.12. schickte er in die falsche Sitzung, und "er hat so irgendwie lange halt nicht reagiert": Nur ein blankes "Stopp" hielt ihn an, "Nein, stopp"
nicht, und kurz nach seiner eigenen Stimme nicht einmal "Stopp, falsche Sitzung"."""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.audio import voice  # noqa: E402
from morph.language.understanding import means_stop, only_wants_to_stop  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_wettlauf import bis  # noqa: E402

STOPPS = ["Stopp", "Stopp!", "Stoppt.", "Halt", "Nein, stopp", "Nein, nein, stopp!", "Oh nein, stopp", "Ey stopp", "Warte mal, stopp", "Stopp, falsche Sitzung", "Okay stopp, das ist der falsche Chat",
          "Halt, falscher Chat", "Halt, nicht dort", "Scheisse, stopp", "Morph, stopp, falsche Sitzung", "Nein, Morph, stopp", "Wait, stop", "No, stop", "Stop, wrong chat", "Nein, hör auf",
          "Digga stopp", "Alter, stopp", "Bruder stopp", "Bro stop", "Dude stop", "Junge stopp", "Mann, stopp", "Boah stopp", "Whoa stop", "Oh Gott stopp", "Einfach stopp", "Morph, Digga stopp",
          "Hör jetzt sofort auf", "Hör auf damit", "Hör auf zu klicken", "Morph, hör auf zu tippen", "Hör auf mit dem Scheiss"]
KEINE = ["Halt das Fenster fest", "Stoppuhr an", "Stopp Buch aus", "Nein, das passt so", "Warte kurz", "Nicht aufhören", "Bitte nicht stoppen", "Don't stop", "Such den Stopp-Knopf", "Wann hält der Bus?", "Ja, mach weiter", "Stop watch on",
         "Hör auf Lea", "Hör auf mich", "Hör dir das auf dem Handy an", "Hör auf zu fragen", "Hör auf damit, mich zu fragen", "Hör auf zu reden", "Hör auf zu", "Hör auf mit dem", "Alter, halt die Tür auf", "Mann, das ist gut"]


@pytest.mark.parametrize("satz", STOPPS)
def test_so_ruft_man_wenn_etwas_schieflaeuft(satz):
    from morph.language.understanding import without_wake_word
    assert means_stop(without_wake_word(satz, ["morph"]) or satz)


@pytest.mark.parametrize("satz", KEINE)
def test_das_ist_kein_stopp(satz):
    assert not means_stop(satz)


def arbeitet(bau, gesprochen):  # noqa: F811
    d = bau()
    d.voice.spoken = gesprochen
    d.claude.warte, d.claude.antworten = threading.Event(), [at.antwort(at.text("fertig"))]
    d.take_sentence("Schick das in die Sitzung von vorhin", True)
    bis(lambda: d.claude.auftraege)
    return d


@pytest.mark.parametrize("eigen", [False, True], ids=["ruhig", "kurz_nach_seiner_stimme"])
@pytest.mark.parametrize("satz", STOPPS)
def test_mitten_in_der_arbeit_haelt_ihn_jedes_davon_an(bau, satz, eigen):  # noqa: F811
    d = arbeitet(bau, [(time.monotonic(), "Ich schicke es in die Sitzung mit dem README.")])
    d.take_sentence(satz, False, own=eigen)
    assert d.stop.is_set()
    d.claude.warte.set()
    fertig(d)


@pytest.mark.parametrize("satz", ["Nicht abschicken", "Morph, nicht abschicken!", "Don't send it", "Schick das noch nicht ab"])
def test_nicht_abschicken_haelt_ihn_mitten_in_der_arbeit_an(bau, satz):  # noqa: F811
    """Als Zuruf kam es bei Claude erst nach dem Handgriff an, der gerade lief."""
    d = arbeitet(bau, [])
    d.take_sentence(satz, False)
    assert d.stop.is_set() and not d.everyday.noted
    d.claude.warte.set()
    fertig(d)


def test_hoer_auf_zu_klicken_ist_danach_kein_neuer_auftrag(bau):  # noqa: F811
    d = arbeitet(bau, [])
    d.take_sentence("Morph, hör auf zu klicken", False)
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 1 and only_wants_to_stop("Hör auf mit dem Scheiss, bitte") and not only_wants_to_stop("Hör auf zu klicken und öffne Paint")


def test_schon_mitten_im_satz_auch_waehrend_er_redet(bau):  # noqa: F811
    d = arbeitet(bau, [(time.monotonic(), "Ich schicke es in die Sitzung mit dem README.")])
    d.voice.speaking.set()
    d.partial_sentence("Nein, stopp", False, True, 7)
    assert d.stop.is_set()
    d.claude.warte.set()
    fertig(d)


def test_seine_eigenen_worte_halten_ihn_nicht_an(bau):  # noqa: F811
    d = arbeitet(bau, [(time.monotonic(), "Ich bin noch dran. Stopp bricht ab.")])
    d.voice.speaking.set()
    d.partial_sentence("Stopp bricht", False, True, 7)
    d.take_sentence("Stopp bricht ab", False, own=True)
    assert not d.stop.is_set()
    d.voice.spoken = [(time.monotonic() - 30, "Stopp bricht ab.")]  # lange her
    d.take_sentence("Stopp, falsche Sitzung", False, own=True)
    assert d.stop.is_set()
    d.claude.warte.set()
    fertig(d)


def test_redet_er_nur_wird_er_auch_mit_nein_stopp_still(bau):  # noqa: F811
    d = bau()
    d.voice.spoken = [(time.monotonic(), "Und jetzt erzähle ich Ihnen noch etwas.")]
    d.voice.speaking.set()
    d.take_sentence("Nein, stopp", False, own=True)
    assert d.stop.is_set() or not d.voice.speaking.is_set()


def test_der_mund_merkt_sich_was_er_sagte():
    m = object.__new__(voice.Voice)
    assert m.spoken is None
    m._per_thread, m._round = threading.local(), 0
    for n in range(10):
        m._one(0, "", "", None)
    try:
        m._one(0, "Guten Tag.", "Guten Tag.", None)
    except AttributeError:
        pass  # weiter braucht dieser Test nichts
    assert m.spoken[-1][1] == "Guten Tag." and len(m.spoken) <= 8
