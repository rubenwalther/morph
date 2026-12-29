"""Speicher-Wächter: messen vor dem Starten, hergeben bei knapp, Helfer weg bei voll. Nichts davon darf etwas aufhalten."""
import json
import threading
import types

import pytest

import attrappen as at
from morph.self_checks import memory_watch as sp
from morph.self_checks import stress_test as st
from morph.common.event_log import EventLog
from morph.self_checks.memory_watch import GOOD, LOW, FULL, Measured, MemoryWatch, helpers_that_fit, model_fits
from morph.language.understanding import understand

N = types.SimpleNamespace


@pytest.mark.parametrize("m, ram", [
    (Measured(), GOOD), (Measured(8, 16, 12), GOOD), (Measured(1.2, 16, 12), LOW), (Measured(0.5, 16, 12), FULL), (Measured(2.0, 32, 20), LOW),
    (Measured(8, 16, 2.0), LOW), (Measured(8, 16, 1.0), FULL)])  # RAM frei, aber Windows kann nichts mehr vergeben: genau dann stürzt etwas ab
def test_stufen(m, ram):
    assert m.ram == ram


def test_hier_wird_wirklich_gemessen():
    m = sp.measure()
    assert m.ram_total and 0 < m.ram_free <= m.ram_total and sp.own_use() > 0.005


@pytest.mark.parametrize("frei, abo, soll", [(16, False, 4), (4.2, False, 3), (2.8, False, 1), (2.3, False, 1), (1.4, False, 0), (4.2, True, 2), (None, False, 4)])
def test_so_viele_helfer_haben_platz(frei, abo, soll):
    assert helpers_that_fit(Measured(frei, 16), 4, abo) == soll


def test_modell_passt_in_karte_und_ram_zusammen():
    assert model_fits(Measured(10, 16, None, 7, 8), 6) and not model_fits(Measured(2.5, 16, None, 1, 8), 6) and model_fits(Measured(), 60)


def _waechter(messungen):
    rufe, gesagt, zeit = [], [], [0.0]
    folge = iter(messungen)
    w = MemoryWatch(lambda s, m: rufe.append(s), lambda s, m: gesagt.append(s), EventLog(None), measure=lambda: next(folge), clock=lambda: zeit[0])
    return w, rufe, gesagt, zeit


def test_waechter_sagt_es_einmal_und_nicht_dauernd():
    w, rufe, gesagt, zeit = _waechter([Measured(8, 16)] + [Measured(1.0, 16)] * 3 + [Measured(0.4, 16)] * 2 + [Measured(1.0, 16)])
    for _ in range(6):
        w.look()
        zeit[0] += 3
    assert rufe == [LOW] * 3 + [FULL] * 2 and gesagt == [LOW, FULL]
    zeit[0] += sp.SAY_AGAIN_S
    w.look()
    assert gesagt == [LOW, FULL, LOW]


def test_volle_karte_allein_beunruhigt_niemanden():
    w, rufe, gesagt, _ = _waechter([Measured(8, 16, None, 0.1, 8)])
    assert w.look() == LOW and rufe == [LOW] and gesagt == []


def _dirigent(weg="abo", beschaeftigt=False):
    from morph.core.orchestrator import Morph
    d = object.__new__(Morph)
    d.rufe = []
    d.way, d.is_busy = weg, lambda: beschaeftigt
    d.ways = {"lokal": N(unload=lambda: d.rufe.append("lokal")), "abo": N(discard=lambda: d.rufe.append("abo"))}
    d._swarm_leader = N(tidy_up=lambda: False, one_less=lambda: d.rufe.append("helfer"))
    return d


def test_entlasten_nimmt_zuerst_was_niemand_braucht():
    d = _dirigent()
    d._free_memory(LOW, Measured(1.0, 16))
    assert d.rufe == ["lokal", "abo"]
    d._free_memory(FULL, Measured(0.4, 16))
    assert d.rufe[2:] == ["lokal", "abo", "helfer"]
    d = _dirigent("lokal", beschaeftigt=True)  # das Modell rechnet gerade: nicht unter ihm wegziehen
    d._free_memory(LOW, Measured(8, 16, None, 0.1, 8))
    assert d.rufe == []


def test_helfer_einzeln_anhalten():
    from morph.helpers.swarm import OwnStop, Leader
    alle = threading.Event()
    lt = object.__new__(Leader)
    lt.log, lt._own_stops = EventLog(None), {1: OwnStop(alle), 2: OwnStop(alle)}
    assert lt.one_less() == 2 and lt._own_stops[2].is_set() and not lt._own_stops[1].is_set()
    assert lt.one_less() == 0  # der zweite räumt noch ab: erst sehen, ob das genügt
    del lt._own_stops[2]
    assert lt.one_less() == 1 and not alle.is_set()
    s = OwnStop(alle)
    assert s.wait(0.05) is False
    alle.set()
    assert s.is_set() and s.wait(5) is True


def test_lokales_modell_wird_vorher_geprueft_und_nachher_entladen(monkeypatch):
    from morph.brain.local_brain import LocalBrain, OllamaError
    h = LocalBrain(N(halt=lambda: None), {"gehirn": {"lokal_modell": "gross:7b"}}, EventLog(None))
    gerufen = []

    def hole(path, body=None, timeout_s=5):
        gerufen.append((path, body))
        return {"/api/ps": {"models": []}, "/api/tags": {"models": [{"name": "gross:7b", "size": 9 * sp.GB}]}}.get(path, {})
    h._fetch = hole
    monkeypatch.setattr(sp, "measure", lambda: Measured(3.0, 16, None, 1.0, 8))
    with pytest.raises(OllamaError, match="keinen Platz"):
        h._request([])
    assert h.unload() is False  # nie geladen: nichts zu tun, und nie laden, nur um zu entladen
    h._loaded = True
    assert h.unload() is True and gerufen[-1] == ("/api/generate", {"model": "gross:7b", "keep_alive": 0})


def test_volle_karte_beim_start_heisst_prozessor(monkeypatch):
    assert sp.card_has_room_for_recogniser(Measured()) and not sp.card_has_room_for_recogniser(Measured(vram_free=0.5)) and sp.card_has_room_for_recogniser(Measured(vram_free=6))


def test_schwarm_startet_nicht_ohne_platz(monkeypatch):
    from morph.helpers import swarm
    monkeypatch.setattr(swarm, "measure", lambda: Measured(1.0, 16))
    lt = object.__new__(swarm.Leader)
    lt.config, lt.log, lt._house, lt._chips, lt._run, lt._cleared, lt._own_stops = N(values={}), EventLog(None), None, {}, 0, 0, {}
    lt._chip_lock, lt.stop, lt.stage = threading.Lock(), threading.Event(), None
    lt._clear_chips = lambda run: None
    e = lt.run("vergleiche", 4)
    assert e.kind == "fehler" and "kein Platz" in e.text


@pytest.mark.parametrize("satz", ["Wie viel Speicher ist frei?", "Wieviel Speicher hast du", "How much memory is free?", "Speicherstand"])
def test_frage_nach_dem_speicher(satz):
    assert understand(satz).kind == "speicher"


# -- Stresstest --------------------------------------------------------------------------------------------------------------
def test_belastung_hoert_auf_bevor_es_knapp_wird():
    folge = iter([Measured(5, 16), Measured(4, 16), Measured(3, 16), Measured(1.0, 16), Measured(3, 16)])
    getan, weg = [], []
    e = st.put_under_load(st.Load("helfer", getan.append, 4, True, lambda: weg.append(1)), lambda: next(folge), lambda: 0.5)
    assert getan == [0, 1] and e.stopped_by == "speicher" and weg == [1] and e.ram_free == 1.0


def test_leck_faellt_auf_und_fehler_halten_nicht_auf(tmp_path):
    from morph.common import texts
    texts.set_language("de")
    menge = iter([0.5, 0.6, 0.9])
    e = st.put_under_load(st.Load("buehne", lambda i: None, 10), lambda: Measured(8, 16), lambda: next(menge))
    assert e.is_growing and "Leck" in st.line(e)
    zeilen = []
    kaputt = st.Load("hoeren", lambda i: 1 / 0, 3)
    assert st.run(None, None, zeilen.append, tmp_path, [kaputt]) == 0 and any("ZeroDivisionError" in z for z in zeilen)
    assert json.loads((tmp_path / "stresstest.json").read_text())[0]["name"] == "hoeren"


def test_beispieltafeln_kann_die_buehne_zeichnen():
    t = st.sample_boards()
    assert len(t) == 5 and all(f[0]["form"] == "tafel" and "kopf" in f[0] and all("m" in g for g in f[1:]) for f in t)


def test_werkzeuge_wachsen_nicht():
    """600 Tafeln, Umzüge und Merkzettel nacheinander: Danach liegt nichts mehr herum."""
    import gc
    import tracemalloc
    from morph.overlay.sticky_notes import StickyNotes
    from test_kern import bau
    w = bau()
    w.features.notes = StickyNotes(None)

    def runde(n):
        for i in range(n):
            w.run_round([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, {"form": "matrix", "zeilen": [["1", str(i)]]}], vorher_wischen=True)])
            w.run_round([at.ruf("merkzettel", name="a", eintraege=[str(i)])])
            w.move_board("links" if i % 2 else "rechts")
            w.wipe_everything()
            w.stage.post.clear()
        gc.collect()
    runde(60)
    tracemalloc.start()
    runde(20)
    mitte = tracemalloc.get_traced_memory()[0]
    runde(200)
    ende = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    assert ende - mitte < 400_000, f"{(ende - mitte) / 1000:.0f} KB in 200 Runden"


def test_das_gewaehlte_lokale_modell_bleibt_geladen_wenn_nur_die_karte_voll_ist():
    d = _dirigent("lokal")
    d._free_memory(LOW, Measured(8, 16, None, 0.1, 8))
    assert d.rufe == []
    d._free_memory(FULL, Measured(0.4, 16))
    assert "lokal" in d.rufe
