"""Spracherkennung auf dem Prozessor: am Laptop dauerte das grosse Modell 12 bis 20 s je Satz (21.12.)."""
import numpy as np
import pytest

from dirigent import ohr
from dirigent.ohr import RATE, Ohr, kleineres_modell


def mach_ohr(auf_cpu=True):
    o = Ohr(object(), {"immer_zuhoeren": True, "mikrofon": "", "weckwoerter": ["morph"]}, lambda: False)
    o.auf_cpu, o.rufe = auf_cpu, []
    o.zu_langsam = o.rufe.append
    return o


@pytest.mark.parametrize("modell,soll", [("large-v3-turbo", "small"), ("medium", "small"), ("small", "base"), ("base", None)])
def test_kleineres_modell(modell, soll):
    assert kleineres_modell(modell) == soll


def test_zwei_langsame_saetze_hintereinander():
    o = mach_ohr()
    o._tempo_pruefen(12.0, 3.0)
    assert o.rufe == []
    o._tempo_pruefen(1.0, 3.0)  # ein schneller dazwischen: von vorn
    o._tempo_pruefen(12.0, 3.0)
    assert o.rufe == []
    o._tempo_pruefen(14.0, 3.0)
    assert o.rufe == [14.0]


def test_grafikkarte_und_lange_diktate_zaehlen_nicht():
    o = mach_ohr(auf_cpu=False)
    for _ in range(3):
        o._tempo_pruefen(20.0, 3.0)
    assert o.rufe == []
    o = mach_ohr()
    for _ in range(3):
        o._tempo_pruefen(20.0, 25.0)
    assert o.rufe == []


def test_eigene_stimme_staut_auf_dem_prozessor_nicht():
    o = mach_ohr()
    lang, kurz = np.zeros(int(RATE * 8), np.float32), np.zeros(int(RATE * 1.0), np.float32)
    o._weiter(lang, False, eigen=True)
    assert o._erkennen.empty()
    o._weiter(kurz, False, eigen=True)  # kurz genug für "Stopp"
    assert o._erkennen.qsize() == 1
    o._weiter(lang, True, eigen=True)  # mit Sprechtaste immer
    assert o._erkennen.qsize() == 2
    g = mach_ohr(auf_cpu=False)
    g._weiter(lang, False, eigen=True)  # auf der Grafikkarte wie bisher
    assert g._erkennen.qsize() == 1


def test_hauptprogramm_schliesst_es_an():
    from dirigent import konfig
    q = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert 'self.ohr.auf_cpu = "Prozessor" in wie' in q and "self.ohr.zu_langsam = self._erkennung_zu_langsam" in q
    assert "gross_s > CPU_ZU_LANGSAM_S" in q and ohr.CPU_ZU_LANGSAM_S == 3.0
