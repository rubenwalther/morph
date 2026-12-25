"""Fiel sein Name, und nichts folgte (rufwache.py): Dann steht im Protokoll, weshalb, in einem Kennwort. Durch das echte Hauptprogramm; nachgebaut sind Windows, Claude und das Ohr."""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import rufwache  # noqa: E402
from test_alltag import bau, blasen, fertig, sagen  # noqa: F401,E402


@pytest.fixture
def uhr(monkeypatch):
    t = [100.0]
    monkeypatch.setattr(rufwache, "uhr", lambda: t[0])
    return t


def ohne_folge(d): return [z["grund"] for z in d.protokoll.zeilen if z["ereignis"] == "ruf_ohne_folge"]


@pytest.fixture
def d(bau, uhr):  # noqa: F811
    d = bau()
    d.protokoll.zeilen = []
    d._kommt_nr = d._vorn_nr = d._bloss_nr = d._spricht_nr = None
    d.voraus = d.vorab_bild = lambda *a: None
    d.ohr.begonnen = {}
    return d


@pytest.mark.parametrize("satz", ["Morph, wer hat das Penizillin entdeckt?", "Morph, öffne Spotify", "Morph, danke", "Morph, stopp", "Morph, wie spät ist es?"])
def test_folgt_etwas_steht_nichts_da(d, uhr, satz):
    sagen(d, satz, taste=False)
    uhr[0] += 60
    rufwache.von(d).takt()
    assert ohne_folge(d) == []


@pytest.mark.parametrize("satz", ["bleib dran", "mach du das", "stay on it", "mach weiter", "weiter", "beeil dich", "ja zu allem", "nimm die andere Datei", "wie spät ist es?", "danke"])
def test_antwortet_er_waehrend_er_arbeitet_nur_mit_der_blase_ist_das_eine_folge(d, uhr, satz):
    from dirigent.hirn import Ergebnis
    los = threading.Event()
    d.hirn.auftrag = lambda t, markierung=None: (los.wait(5), Ergebnis("fertig", "Erledigt.", 1, 0.0, 1.0))[1]
    d.satz("Morph, such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle", False)
    d.buehne.post.clear()
    d.satz(f"Morph, {satz}", False)
    da = blasen(d) or d.mund.gesagt
    los.set()
    fertig(d)
    assert da and ohne_folge(d) == []


def test_eine_unterbrochene_erklaerung_geht_weiter_und_das_ist_eine_folge(d, uhr, monkeypatch):
    from dirigent.hirn import Ergebnis
    los = threading.Event()
    d.hirn.auftrag = lambda t, markierung=None: (los.wait(5), Ergebnis("fertig", "Erledigt.", 1, 0.0, 1.0))[1]
    d.satz("Morph, such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle", False)
    monkeypatch.setattr(d.werkzeuge, "geh_weiter", lambda: True)
    d.satz("Morph, weiter", False)
    los.set()
    fertig(d)
    assert ohne_folge(d) == []


@pytest.mark.parametrize("datei", ["alltag.py", "austausch.py"])
def test_jede_blase_auf_seinen_satz_geht_durch_die_rufwache(datei):
    """Sonst behauptete das Protokoll beim nächsten neuen Befehl wieder eine Lücke, die es nicht gibt. Ausgenommen: der Hinweis beim Einschalten (davor steht ein fester Befehl) und was er beim Bauen sagt."""
    quelle = (Path(rufwache.__file__).parent / datei).read_text(encoding="utf-8")
    direkt = [z.strip() for z in quelle.splitlines() if 'buehne.sende({"art": "sage"' in z]
    assert len(direkt) == {"alltag.py": 0, "austausch.py": 2}[datei], direkt


def test_nur_der_name_und_danach_nichts(d, uhr):
    sagen(d, "Morph", taste=False)
    rufwache.von(d).takt()
    assert ohne_folge(d) == []  # noch hört er zu
    uhr[0] += 20
    d.ohr.redet = lambda: True
    rufwache.von(d).takt()
    assert ohne_folge(d) == []  # da spricht gerade jemand
    d.ohr.redet = lambda: False
    rufwache.von(d).takt()
    rufwache.von(d).takt()
    assert ohne_folge(d) == ["nur_der_name"]


def test_ohne_mikrofon_stolpert_die_tastenschleife_nie_darueber(d, uhr):
    """Getippt, und das Ohr gibt es nicht: Ein Fehler hier hielte die Stopptaste auf."""
    sagen(d, "Morph", taste=False)
    assert d.gerufen("Morph, was", 9, False)
    uhr[0] += 60
    d.ohr = None
    rufwache.von(d).takt()
    assert ohne_folge(d) == ["nur_der_name", "kein_satz"]


def test_kommt_nach_dem_namen_der_satz_ist_alles_gut(d, uhr):
    sagen(d, "Morph", taste=False)
    uhr[0] += 3
    sagen(d, "Wer hat das Penizillin entdeckt?", taste=False)
    uhr[0] += 60
    rufwache.von(d).takt()
    assert ohne_folge(d) == [] and len(d.claude.auftraege) == 1


def test_mitten_im_satz_gehoert_und_dann_kein_wort(d, uhr):
    """So geschah es am 24.12.: Der Name stand im Protokoll, und danach kam nichts mehr."""
    assert d.gerufen("Morph, was", 8, False)
    d.kein_satz(8)
    d.kein_satz(8)
    assert ohne_folge(d) == ["kein_satz"]
    assert d.gerufen("Morph, was", 9, False)
    uhr[0] += 60
    d.ohr.nimmt_auf = lambda nr: True
    rufwache.von(d).takt()
    assert ohne_folge(d) == ["kein_satz"]  # er redet noch
    d.ohr.nimmt_auf = lambda nr: False
    rufwache.von(d).takt()
    assert ohne_folge(d) == ["kein_satz"] * 2


def test_verhoert(d, uhr):
    assert d.gerufen("Morph, was", 7, False)
    d.blase = lambda *a, **kw: None  # sonst sagt die Blase "Nicht verstanden", und das ist eine Antwort
    d.satz("Der Service ist gut", False, nr=7)
    fertig(d)
    assert ohne_folge(d) == ["verhoert"]


def test_wo_er_den_grund_schon_nennt_gilt_der(d, uhr):
    d._stopp_um = time.monotonic() + 5
    d.satz("Morph, wer hat das Penizillin entdeckt?", False, satzende=time.monotonic())
    assert ohne_folge(d) == ["vor dem Stopp gesagt"] and "Penizillin" not in str(d.protokoll.zeilen)


def test_ein_frueher_stopp_ist_eine_folge(d, uhr):
    d.arbeit = threading.Thread(target=lambda: time.sleep(0.3), daemon=True)
    d.arbeit.start()
    assert d.gerufen("Morph, stopp", 7, False)
    d._frueh_stopp = (7, time.monotonic())
    d.protokoll.schreibe("notstopp_frueh")
    d.satz("Morph, stopp", False, nr=7)
    assert ohne_folge(d) == []


def test_ohne_seinen_namen_ist_nie_die_rede_davon(d, uhr):
    sagen(d, "Dieser Satz galt jemand anderem", taste=False)
    d.kein_satz(4)
    uhr[0] += 60
    rufwache.von(d).takt()
    assert ohne_folge(d) == []


def test_ein_klares_ja_zu_einer_karte_ist_eine_folge(d, uhr):
    d.freigabe.offen = True
    d.satz("Morph, ja", False)
    assert ohne_folge(d) == []


def test_die_tastenschleife_sieht_nach(d):
    """Sonst stünde "nur der Name" erst beim nächsten Satz da."""
    import inspect

    from dirigent.__main__ import Dirigent
    assert "rufwache.von(self).takt()" in inspect.getsource(Dirigent._tasten)
