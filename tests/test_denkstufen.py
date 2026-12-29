"""Denkstufen per Sprache, Merkzettel ohne Claude weglegen, volle Grafikkarte: ab v6."""
import types

import pytest
from api_errors import status_error

from morph.audio import hearing as ohrmodul
from morph.language.understanding import LEVELS, understand
from morph.overlay.sticky_notes import StickyNotes


@pytest.mark.parametrize("satz, stufe", [
    ("Denk mehr nach", "+1"), ("Denk noch mehr nach.", "+1"), ("Think more", "+1"), ("Mehr Effort", "+1"), ("Denk weniger nach", "-1"), ("Think less", "-1"),
    ("Denk mittel", "medium"), ("Effort medium", "medium"), ("Stell auf medium", "medium"), ("Effort high", "high"), ("Denk gründlich", "high"),
    ("Denk extra gründlich", "xhigh"), ("Denk auf extra high", "xhigh"), ("Stell den Effort auf Extra High", "xhigh"),
    ("Denk maximal", "max"), ("Effort auf max", "max"), ("Set effort to max", "max"), ("Denk schnell", "low"), ("Think faster", "low"),
    ("Denk wieder normal", "normal"), ("Denk wie sonst", "normal"), ("Think normally again", "normal"), ("Think harder from now on", "high")])
def test_denkstufe(satz, stufe):
    b = understand(satz)
    assert (b.kind, b.parts) == ("denken", (stufe,))


@pytest.mark.parametrize("satz", ["Denk nach", "Denk viel an sie", "Denk mehr nach und mal mir ein Haus", "Stell auf maximal laut",
                                  "Stell die Lautstärke auf max", "Extra high", "Was heisst Effort?"])
def test_keine_denkstufe(satz):
    assert understand(satz).kind != "denken"


@pytest.mark.parametrize("satz, teile", [
    ("Merkzettel löschen", ("weg", "")), ("Lösch den Merkzettel", ("weg", "")), ("Wisch den Merkzettel weg", ("weg", "")), ("Delete my notes", ("weg", "")),
    ("Lösch den Einkaufszettel", ("weg", "einkaufs")), ("Nimm den Uni-Zettel weg", ("weg", "uni")), ("Hol den Zettel zurück", ("zurueck", "")),
    ("Bring back my note", ("zurueck", "")), ("Merkzettel weg", ("aus",))])
def test_zettel_ohne_claude(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("zettel", teile)


@pytest.mark.parametrize("satz", ["Lösch die Datei Zettel.docx", "Schreib auf den Zettel Milch", "Nimm den Zettel und schreib Milch drauf"])
def test_kein_zettelbefehl(satz):
    assert understand(satz).kind == "frei"


def test_finde_nimmt_nur_eindeutige():
    z = StickyNotes(None)
    z.write("einkauf", eintraege=["Milch"])
    z.write("uni", titel="Uni diese Woche", eintraege=["Serie 12"])
    assert z.find("einkaufs") == "einkauf" and z.find("uni") == "uni" and z.find("ferien") is None and z.find("") is None
    z.put_away("einkauf")
    assert z.find("einkaufs") is None and z.find("einkaufs", put_away=True) == "einkauf"


class _Modell:
    def __init__(self, fehler=None):
        self.fehler, self.rufe = fehler, 0

    def transcribe(self, ton, **k):
        self.rufe += 1
        if self.fehler:
            raise self.fehler
        return [types.SimpleNamespace(text="Stopp", no_speech_prob=0.0, avg_logprob=0.0, compression_ratio=1.0)], None


def _ohr(modell, ersatz):
    o = object.__new__(ohrmodul.Ear)
    o.recogniser, o.on_cpu, o.settings, o.on_name = modell, False, {"ohr": {}, "stimme": {}, "dirigent": {}}, 0
    o.prompt = lambda sp=None: ""

    def voll():
        o.on_name += 1
        return ersatz
    o.on_full_card = voll
    return o


def test_volle_grafikkarte_macht_nicht_taub(monkeypatch):
    monkeypatch.setattr(ohrmodul, "recognition_language", lambda k: "de")
    gpu, cpu = _Modell(RuntimeError("CUDA failed with error out of memory")), _Modell()
    o = _ohr(gpu, cpu)
    assert "Stopp" in o._transcribe([0.0] * 16000)  # derselbe Satz, nicht erst der nächste
    assert o.recogniser is cpu and o.on_cpu and o.on_name == 1
    o._transcribe([0.0] * 16000)
    assert gpu.rufe == 1 and o.on_name == 1


def test_andere_fehler_wechseln_nicht(monkeypatch):
    monkeypatch.setattr(ohrmodul, "recognition_language", lambda k: "de")
    o = _ohr(_Modell(RuntimeError("kaputt")), _Modell())
    with pytest.raises(RuntimeError):
        o._transcribe([0.0])
    assert not o.on_cpu and o.on_name == 0
    o = _ohr(_Modell(RuntimeError("out of memory")), None)  # auch der Prozessor geht nicht: Fehler wie bisher
    with pytest.raises(RuntimeError):
        o._transcribe([0.0])


def test_stufen_wie_bei_claude():
    from morph.brain.subscription_brain import EFFORT
    assert LEVELS == EFFORT


def test_ohne_kontingent_weg_und_zurueck():
    """Kein Aufruf von Claude: d.brain fehlt hier ganz."""
    from test_weckwort_countdown import dirigent
    d = dirigent()
    d.notes = d.tools.features.notes = StickyNotes(None, d.stage.send)
    d.notes.write("einkauf", eintraege=["Milch"])
    d.notes.write("uni", eintraege=["Serie 12"])
    d._run_fixed(understand("Lösch den Einkaufszettel"))
    assert list(d.notes.by_name) == ["uni"]
    d._run_fixed(understand("Hol den Zettel zurück"))
    assert set(d.notes.by_name) == {"einkauf", "uni"} and d.notes.by_name["einkauf"]["eintraege"][0]["text"] == "Milch"
    d._run_fixed(understand("Merkzettel löschen"))
    assert not d.notes.by_name
    d._run_fixed(understand("Hol den Einkaufszettel zurück"))
    assert list(d.notes.by_name) == ["einkauf"]


def test_unbekannter_zettel_geht_an_claude():
    from test_weckwort_countdown import dirigent
    d = dirigent()
    d.notes = d.tools.features.notes = StickyNotes(None, d.stage.send)
    d.notes.write("uni", eintraege=["Serie 12"])
    assert d._note_without_claude("weg", "ferien") is False and d._note_without_claude("zurueck", "ferien") is False and list(d.notes.by_name) == ["uni"]


def test_mehr_geht_je_eine_stufe_weniger_zurueck_auf_sonst(tmp_path, monkeypatch):
    from morph.common import configuration
    from test_englisch import dirigent
    d = dirigent(tmp_path, monkeypatch)
    d.warm_up = lambda: None
    d.config["gehirn"]["gruendlichkeit"] = "low"
    gesehen = []
    for _ in range(5):
        satz = d.change_setting("gruendlichkeit", "+1")
        gesehen.append(d.thinking_depth.current())
    assert gesehen == ["medium", "high", "xhigh", "max", "max"] and "Mehr geht nicht" in satz
    assert configuration.read(tmp_path)["gehirn"]["gruendlichkeit"] == "low"  # nie gemerkt: Sonst dächte er bei allem so lange
    satz = d.change_setting("gruendlichkeit", "-1")  # "Effort auf Max", dann "Denk weniger!": wieder wie sonst, nie "gründlicher, Stufe 4"
    assert d.thinking_depth.current() is None and "wie sonst" in satz
    satz = d.change_setting("gruendlichkeit", "-1")
    assert d.thinking_depth.current() is None and d.config["gehirn"]["gruendlichkeit"] == "low" and "Weniger geht nicht" in satz


def test_modell_ohne_max_denkt_gruendlich_statt_gar_nicht(tmp_path):
    from morph.brain import api_brain as hirnmodul
    import attrappen as at
    from test_kern import bau, hirn
    k = at.Klient(status_error("BadRequestError", "output_config.effort: 'max' is not supported on this model"), at.antwort(at.text("Fertig.")))
    h = hirn(tmp_path, k, bau())
    h.config["gehirn"]["gruendlichkeit"] = "max"
    assert h.run_task("denk").kind == "fertig"
    assert k.anfragen[-1]["output_config"]["effort"] == "high" and k.anfragen[-1]["max_tokens"] == 32000
