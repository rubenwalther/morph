"""Spracherkennung auf dem Prozessor: am Laptop dauerte das grosse Modell 12 bis 20 s je Satz (21.12.)."""
import importlib.util
import sys
from types import SimpleNamespace as N

import numpy as np
import pytest

from morph.common import configuration
from morph.audio import hearing
from morph.audio.hearing import RATE, Ear, smaller_model
from program_parts import main_source  # noqa: E402


def mach_ohr(auf_cpu=True):
    o = Ear(object(), {"immer_zuhoeren": True, "mikrofon": "", "weckwoerter": ["morph"]}, lambda: False)
    o.on_cpu, o.rufe = auf_cpu, []
    o.on_too_slow = o.rufe.append
    return o


@pytest.mark.parametrize("modell,soll", [("large-v3-turbo", "small"), ("medium", "small"), ("small", "base"), ("base", None)])
def test_kleineres_modell(modell, soll):
    assert smaller_model(modell) == soll


def test_zwei_langsame_saetze_hintereinander():
    o = mach_ohr()
    o._check_speed(12.0, 3.0)
    assert o.rufe == []
    o._check_speed(1.0, 3.0)  # ein schneller dazwischen: von vorn
    o._check_speed(12.0, 3.0)
    assert o.rufe == []
    o._check_speed(14.0, 3.0)
    assert o.rufe == [14.0]


def test_grafikkarte_und_lange_diktate_zaehlen_nicht():
    o = mach_ohr(auf_cpu=False)
    for _ in range(3):
        o._check_speed(20.0, 3.0)
    assert o.rufe == []
    o = mach_ohr()
    for _ in range(3):
        o._check_speed(20.0, 25.0)
    assert o.rufe == []


def test_eigene_stimme_staut_auf_dem_prozessor_nicht():
    o = mach_ohr()
    lang, kurz = np.zeros(int(RATE * 8), np.float32), np.zeros(int(RATE * 1.0), np.float32)
    o._hand_over(lang, False, own=True)
    assert o._to_recognise.empty()
    o._hand_over(kurz, False, own=True)  # kurz genug für "Stopp"
    assert o._to_recognise.qsize() == 1
    o._hand_over(lang, True, own=True)  # mit Sprechtaste immer
    assert o._to_recognise.qsize() == 2
    g = mach_ohr(auf_cpu=False)
    g._hand_over(lang, False, own=True)  # auf der Grafikkarte wie bisher
    assert g._to_recognise.qsize() == 1


def test_hauptprogramm_schliesst_es_an():
    q = main_source()
    assert 'self.ear.on_cpu = "Prozessor" in how' in q and "self.ear.on_too_slow = self._recognition_too_slow" in q
    assert "large_s > CPU_TOO_SLOW_S" in q and hearing.CPU_TOO_SLOW_S == 3.0


def test_das_messgeraet_laedt_nichts_und_waehlt_das_beste_das_schnell_genug_ist(monkeypatch, tmp_path, capsys):
    """werkbank/ohr_messen.py auf einem PC mit zwei Sprachmodellen, beide nachgebaut: Das kleine braucht für den langen Satz zu lange."""
    datei = configuration.ROOT / "werkbank" / "ohr_messen.py"
    if not datei.is_file():
        pytest.skip("nur im eigenen Repo")
    spec = importlib.util.spec_from_file_location("ohr_messen", datei)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert m.wortfehler("Öffne den Rechner", "öffne den rechner.") == 0 and m.wortfehler("Öffne den Rechner", "Öffne Rechner bitte") == pytest.approx(2 / 3)
    uhr, geladen = [0.0], []

    class Modell:
        def __init__(self, name, **kw):
            assert kw["local_files_only"]  # nie herunterladen
            geladen.append(name)
            self.je_s = {"base": 0.1, "small": 0.5}[name]

        def transcribe(self, ton, **kw):
            uhr[0] += self.je_s * len(ton) / RATE
            return [N(text=" " + (m.SAETZE["de"][0] if len(ton) < 5 * RATE else m.SAETZE["de"][1]), no_speech_prob=0.0, temperature=0.0)], None

    def sprich(text, w, **kw):
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(22050)
        w.writeframes(np.full(22050 * (3 if len(text) < 60 else 8), 900, np.int16).tobytes())
    monkeypatch.setitem(sys.modules, "faster_whisper", N(WhisperModel=Modell))
    monkeypatch.setitem(sys.modules, "piper", N(PiperVoice=N(load=lambda p: N(synthesize_wav=sprich))))
    monkeypatch.setattr(m.time, "monotonic", lambda: uhr[0])
    monkeypatch.setattr(hearing, "model_is_here", lambda name: name != "large-v3-turbo")
    (tmp_path / "de_DE-x.onnx").write_bytes(b"")
    assert m.haupt(["--sprache", "de", "--stimme", str(tmp_path / "de_DE-x.onnx")]) == 0
    aus = capsys.readouterr().out
    assert geladen == ["base", "small"] and "| small | 1.5 s | 4.0 s | 0 % |" in aus and "nicht da: large-v3-turbo" in aus and "bleibt: base." in aus
    monkeypatch.setattr(hearing, "model_is_here", lambda name: False)
    assert m.haupt(["--sprache", "de", "--stimme", str(tmp_path / "de_DE-x.onnx")]) == 2 and "Es fehlt: jedes Sprachmodell" in capsys.readouterr().out
