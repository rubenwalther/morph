"""Denkstufen per Sprache, Merkzettel ohne Claude weglegen, volle Grafikkarte: ab v6."""
import types

import pytest

from dirigent import ohr as ohrmodul
from dirigent.weiche import STUFEN, verstehe
from dirigent.zettel import Merkzettel


@pytest.mark.parametrize("satz, stufe", [
    ("Denk mehr nach", "+1"), ("Denk noch mehr nach.", "+1"), ("Think more", "+1"), ("Mehr Effort", "+1"), ("Denk weniger nach", "-1"), ("Think less", "-1"),
    ("Denk mittel", "medium"), ("Effort medium", "medium"), ("Stell auf medium", "medium"), ("Effort high", "high"), ("Denk gründlich", "high"),
    ("Denk extra gründlich", "xhigh"), ("Denk auf extra high", "xhigh"), ("Stell den Effort auf Extra High", "xhigh"),
    ("Denk maximal", "max"), ("Effort auf max", "max"), ("Set effort to max", "max"), ("Denk schnell", "low"), ("Think faster", "low"),
    ("Denk wieder normal", "normal"), ("Denk wie sonst", "normal"), ("Think normally again", "normal"), ("Think harder from now on", "high")])
def test_denkstufe(satz, stufe):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("denken", (stufe,))


@pytest.mark.parametrize("satz", ["Denk nach", "Denk viel an sie", "Denk mehr nach und mal mir ein Haus", "Stell auf maximal laut",
                                  "Stell die Lautstärke auf max", "Extra high", "Was heisst Effort?"])
def test_keine_denkstufe(satz):
    assert verstehe(satz).art != "denken"


@pytest.mark.parametrize("satz, teile", [
    ("Merkzettel löschen", ("weg", "")), ("Lösch den Merkzettel", ("weg", "")), ("Wisch den Merkzettel weg", ("weg", "")), ("Delete my notes", ("weg", "")),
    ("Lösch den Einkaufszettel", ("weg", "einkaufs")), ("Nimm den Uni-Zettel weg", ("weg", "uni")), ("Hol den Zettel zurück", ("zurueck", "")),
    ("Bring back my note", ("zurueck", "")), ("Merkzettel weg", ("aus",))])
def test_zettel_ohne_claude(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("zettel", teile)


@pytest.mark.parametrize("satz", ["Lösch die Datei Zettel.docx", "Schreib auf den Zettel Milch", "Nimm den Zettel und schreib Milch drauf"])
def test_kein_zettelbefehl(satz):
    assert verstehe(satz).art == "frei"


def test_finde_nimmt_nur_eindeutige():
    z = Merkzettel(None)
    z.setze("einkauf", eintraege=["Milch"])
    z.setze("uni", titel="Uni diese Woche", eintraege=["Serie 12"])
    assert z.finde("einkaufs") == "einkauf" and z.finde("uni") == "uni" and z.finde("ferien") is None and z.finde("") is None
    z.weg("einkauf")
    assert z.finde("einkaufs") is None and z.finde("einkaufs", weggelegt=True) == "einkauf"


class _Modell:
    def __init__(self, fehler=None):
        self.fehler, self.rufe = fehler, 0

    def transcribe(self, ton, **k):
        self.rufe += 1
        if self.fehler:
            raise self.fehler
        return [types.SimpleNamespace(text="Stopp", no_speech_prob=0.0, avg_logprob=0.0, compression_ratio=1.0)], None


def _ohr(modell, ersatz):
    o = object.__new__(ohrmodul.Ohr)
    o.erkenner, o.auf_cpu, o.k, o.gerufen = modell, False, {"ohr": {}, "stimme": {}, "dirigent": {}}, 0
    o.woerter = lambda sp=None: ""

    def voll():
        o.gerufen += 1
        return ersatz
    o.karte_voll = voll
    return o


def test_volle_grafikkarte_macht_nicht_taub(monkeypatch):
    monkeypatch.setattr(ohrmodul, "erkennungssprache", lambda k: "de")
    gpu, cpu = _Modell(RuntimeError("CUDA failed with error out of memory")), _Modell()
    o = _ohr(gpu, cpu)
    assert "Stopp" in o._verschriftlichen([0.0] * 16000)  # derselbe Satz, nicht erst der nächste
    assert o.erkenner is cpu and o.auf_cpu and o.gerufen == 1
    o._verschriftlichen([0.0] * 16000)
    assert gpu.rufe == 1 and o.gerufen == 1


def test_andere_fehler_wechseln_nicht(monkeypatch):
    monkeypatch.setattr(ohrmodul, "erkennungssprache", lambda k: "de")
    o = _ohr(_Modell(RuntimeError("kaputt")), _Modell())
    with pytest.raises(RuntimeError):
        o._verschriftlichen([0.0])
    assert not o.auf_cpu and o.gerufen == 0
    o = _ohr(_Modell(RuntimeError("out of memory")), None)  # auch der Prozessor geht nicht: Fehler wie bisher
    with pytest.raises(RuntimeError):
        o._verschriftlichen([0.0])


def test_stufen_wie_bei_claude():
    from dirigent.abo import EFFORT
    assert STUFEN == EFFORT


def test_ohne_kontingent_weg_und_zurueck():
    """Kein Aufruf von Claude: d.hirn fehlt hier ganz."""
    from test_weckwort_countdown import dirigent
    d = dirigent()
    d.zettel = d.werkzeuge.zettel = Merkzettel(None, d.buehne.sende)
    d.zettel.setze("einkauf", eintraege=["Milch"])
    d.zettel.setze("uni", eintraege=["Serie 12"])
    d._fest(verstehe("Lösch den Einkaufszettel"))
    assert list(d.zettel.zettel) == ["uni"]
    d._fest(verstehe("Hol den Zettel zurück"))
    assert set(d.zettel.zettel) == {"einkauf", "uni"} and d.zettel.zettel["einkauf"]["eintraege"][0]["text"] == "Milch"
    d._fest(verstehe("Merkzettel löschen"))
    assert not d.zettel.zettel
    d._fest(verstehe("Hol den Einkaufszettel zurück"))
    assert list(d.zettel.zettel) == ["einkauf"]


def test_unbekannter_zettel_geht_an_claude():
    from test_weckwort_countdown import dirigent
    d = dirigent()
    d.zettel = d.werkzeuge.zettel = Merkzettel(None, d.buehne.sende)
    d.zettel.setze("uni", eintraege=["Serie 12"])
    assert d._zettel_ohne_claude("weg", "ferien") is False and d._zettel_ohne_claude("zurueck", "ferien") is False and list(d.zettel.zettel) == ["uni"]


def test_mehr_geht_je_eine_stufe_weniger_zurueck_auf_sonst(tmp_path, monkeypatch):
    from dirigent import konfig
    from test_englisch import dirigent
    d = dirigent(tmp_path, monkeypatch)
    d.vorwaermen = lambda: None
    d.k["gehirn"]["gruendlichkeit"] = "low"
    gesehen = []
    for _ in range(5):
        satz = d.einstellen("gruendlichkeit", "+1")
        gesehen.append(d.denktiefe.gilt())
    assert gesehen == ["medium", "high", "xhigh", "max", "max"] and "Mehr geht nicht" in satz
    assert konfig.lies(tmp_path)["gehirn"]["gruendlichkeit"] == "low"  # nie gemerkt: Sonst dächte er bei allem so lange
    satz = d.einstellen("gruendlichkeit", "-1")  # "Effort auf Max", dann "Denk weniger!": wieder wie sonst, nie "gründlicher, Stufe 4"
    assert d.denktiefe.gilt() is None and "wie sonst" in satz
    satz = d.einstellen("gruendlichkeit", "-1")
    assert d.denktiefe.gilt() is None and d.k["gehirn"]["gruendlichkeit"] == "low" and "Weniger geht nicht" in satz


def test_modell_ohne_max_denkt_gruendlich_statt_gar_nicht(tmp_path):
    from dirigent import hirn as hirnmodul
    import attrappen as at
    from test_kern import bau, hirn
    k = at.Klient(hirnmodul.anthropic.BadRequestError("output_config.effort: 'max' is not supported on this model"), at.antwort(at.text("Fertig.")))
    h = hirn(tmp_path, k, bau())
    h.k["gehirn"]["gruendlichkeit"] = "max"
    assert h.auftrag("denk").art == "fertig"
    assert k.anfragen[-1]["output_config"]["effort"] == "high" and k.anfragen[-1]["max_tokens"] == 32000
