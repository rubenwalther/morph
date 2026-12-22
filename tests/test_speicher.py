"""Speicher-Wächter: messen vor dem Starten, hergeben bei knapp, Helfer weg bei voll. Nichts davon darf etwas aufhalten."""
import json
import threading
import types

import pytest

import attrappen as at
from dirigent import speicher as sp
from dirigent import stresstest as st
from dirigent.protokoll import Protokoll
from dirigent.speicher import GUT, KNAPP, VOLL, Messung, Waechter, helfer_passen, modell_passt
from dirigent.weiche import verstehe

N = types.SimpleNamespace


@pytest.mark.parametrize("m, ram", [
    (Messung(), GUT), (Messung(8, 16, 12), GUT), (Messung(1.2, 16, 12), KNAPP), (Messung(0.5, 16, 12), VOLL), (Messung(2.0, 32, 20), KNAPP),
    (Messung(8, 16, 2.0), KNAPP), (Messung(8, 16, 1.0), VOLL)])  # RAM frei, aber Windows kann nichts mehr vergeben: genau dann stürzt etwas ab
def test_stufen(m, ram):
    assert m.ram == ram


def test_hier_wird_wirklich_gemessen():
    m = sp.messe()
    assert m.ram_ganz and 0 < m.ram_frei <= m.ram_ganz and sp.eigener_verbrauch() > 0.005


@pytest.mark.parametrize("frei, abo, soll", [(16, False, 4), (4.2, False, 3), (2.8, False, 1), (2.3, False, 1), (1.4, False, 0), (4.2, True, 2), (None, False, 4)])
def test_so_viele_helfer_haben_platz(frei, abo, soll):
    assert helfer_passen(Messung(frei, 16), 4, abo) == soll


def test_modell_passt_in_karte_und_ram_zusammen():
    assert modell_passt(Messung(10, 16, None, 7, 8), 6) and not modell_passt(Messung(2.5, 16, None, 1, 8), 6) and modell_passt(Messung(), 60)


def _waechter(messungen):
    rufe, gesagt, zeit = [], [], [0.0]
    folge = iter(messungen)
    w = Waechter(lambda s, m: rufe.append(s), lambda s, m: gesagt.append(s), Protokoll(None), messen=lambda: next(folge), uhr=lambda: zeit[0])
    return w, rufe, gesagt, zeit


def test_waechter_sagt_es_einmal_und_nicht_dauernd():
    w, rufe, gesagt, zeit = _waechter([Messung(8, 16)] + [Messung(1.0, 16)] * 3 + [Messung(0.4, 16)] * 2 + [Messung(1.0, 16)])
    for _ in range(6):
        w.schau()
        zeit[0] += 3
    assert rufe == [KNAPP] * 3 + [VOLL] * 2 and gesagt == [KNAPP, VOLL]
    zeit[0] += sp.NOCHMALS_SAGEN_S
    w.schau()
    assert gesagt == [KNAPP, VOLL, KNAPP]


def test_volle_karte_allein_beunruhigt_niemanden():
    w, rufe, gesagt, _ = _waechter([Messung(8, 16, None, 0.1, 8)])
    assert w.schau() == KNAPP and rufe == [KNAPP] and gesagt == []


def _dirigent(weg="abo", beschaeftigt=False):
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.rufe = []
    d.weg, d.beschaeftigt = weg, lambda: beschaeftigt
    d.wege = {"lokal": N(entlade=lambda: d.rufe.append("lokal")), "abo": N(verwerfen=lambda: d.rufe.append("abo"))}
    d._leiter = N(aufraeumen=lambda: False, weniger=lambda: d.rufe.append("helfer"))
    return d


def test_entlasten_nimmt_zuerst_was_niemand_braucht():
    d = _dirigent()
    d._entlaste(KNAPP, Messung(1.0, 16))
    assert d.rufe == ["lokal", "abo"]
    d._entlaste(VOLL, Messung(0.4, 16))
    assert d.rufe[2:] == ["lokal", "abo", "helfer"]
    d = _dirigent("lokal", beschaeftigt=True)  # das Modell rechnet gerade: nicht unter ihm wegziehen
    d._entlaste(KNAPP, Messung(8, 16, None, 0.1, 8))
    assert d.rufe == []


def test_helfer_einzeln_anhalten():
    from dirigent.schwarm import EigenerStopp, Leiter
    alle = threading.Event()
    lt = object.__new__(Leiter)
    lt.protokoll, lt._eigene = Protokoll(None), {1: EigenerStopp(alle), 2: EigenerStopp(alle)}
    assert lt.weniger() == 2 and lt._eigene[2].is_set() and not lt._eigene[1].is_set()
    assert lt.weniger() == 0  # der zweite räumt noch ab: erst sehen, ob das genügt
    del lt._eigene[2]
    assert lt.weniger() == 1 and not alle.is_set()
    s = EigenerStopp(alle)
    assert s.wait(0.05) is False
    alle.set()
    assert s.is_set() and s.wait(5) is True


def test_lokales_modell_wird_vorher_geprueft_und_nachher_entladen(monkeypatch):
    from dirigent.lokal import LokalHirn, OllamaFehler
    h = LokalHirn(N(halt=lambda: None), {"gehirn": {"lokal_modell": "gross:7b"}}, Protokoll(None))
    gerufen = []

    def hole(pfad, daten=None, frist=5):
        gerufen.append((pfad, daten))
        return {"/api/ps": {"models": []}, "/api/tags": {"models": [{"name": "gross:7b", "size": 9 * sp.GB}]}}.get(pfad, {})
    h._hole = hole
    monkeypatch.setattr(sp, "messe", lambda: Messung(3.0, 16, None, 1.0, 8))
    with pytest.raises(OllamaFehler, match="keinen Platz"):
        h._anfrage([])
    assert h.entlade() is False  # nie geladen: nichts zu tun, und nie laden, nur um zu entladen
    h._geladen = True
    assert h.entlade() is True and gerufen[-1] == ("/api/generate", {"model": "gross:7b", "keep_alive": 0})


def test_volle_karte_beim_start_heisst_prozessor(monkeypatch):
    assert sp.karte_frei_fuer_erkenner(Messung()) and not sp.karte_frei_fuer_erkenner(Messung(vram_frei=0.5)) and sp.karte_frei_fuer_erkenner(Messung(vram_frei=6))


def test_schwarm_startet_nicht_ohne_platz(monkeypatch):
    from dirigent import schwarm
    monkeypatch.setattr(schwarm, "messe", lambda: Messung(1.0, 16))
    lt = object.__new__(schwarm.Leiter)
    lt.k, lt.protokoll, lt._haus, lt._chips, lt._lauf, lt._zu, lt._eigene = N(werte={}), Protokoll(None), None, {}, 0, 0, {}
    lt._chip_sperre, lt.stopp, lt.buehne = threading.Lock(), threading.Event(), None
    lt._chips_weg = lambda lauf: None
    e = lt.los("vergleiche", 4)
    assert e.art == "fehler" and "kein Platz" in e.text


@pytest.mark.parametrize("satz", ["Wie viel Speicher ist frei?", "Wieviel Speicher hast du", "How much memory is free?", "Speicherstand"])
def test_frage_nach_dem_speicher(satz):
    assert verstehe(satz).art == "speicher"


# -- Stresstest --------------------------------------------------------------------------------------------------------------
def test_belastung_hoert_auf_bevor_es_knapp_wird():
    folge = iter([Messung(5, 16), Messung(4, 16), Messung(3, 16), Messung(1.0, 16), Messung(3, 16)])
    getan, weg = [], []
    e = st.belaste(st.Belastung("helfer", getan.append, 4, True, lambda: weg.append(1)), lambda: next(folge), lambda: 0.5)
    assert getan == [0, 1] and e.abbruch == "speicher" and weg == [1] and e.ram_frei == 1.0


def test_leck_faellt_auf_und_fehler_halten_nicht_auf(tmp_path):
    from dirigent import texte
    texte.setze("de")
    menge = iter([0.5, 0.6, 0.9])
    e = st.belaste(st.Belastung("buehne", lambda i: None, 10), lambda: Messung(8, 16), lambda: next(menge))
    assert e.waechst and "Leck" in st.zeile(e)
    zeilen = []
    kaputt = st.Belastung("hoeren", lambda i: 1 / 0, 3)
    assert st.lauf(None, None, zeilen.append, tmp_path, [kaputt]) == 0 and any("ZeroDivisionError" in z for z in zeilen)
    assert json.loads((tmp_path / "stresstest.json").read_text())[0]["name"] == "hoeren"


def test_beispieltafeln_kann_die_buehne_zeichnen():
    t = st.beispieltafeln()
    assert len(t) == 5 and all(f[0]["form"] == "tafel" and "kopf" in f[0] and all("m" in g for g in f[1:]) for f in t)


def test_werkzeuge_wachsen_nicht():
    """600 Tafeln, Umzüge und Merkzettel nacheinander: Danach liegt nichts mehr herum."""
    import gc
    import tracemalloc
    from dirigent.zettel import Merkzettel
    from test_kern import bau
    w = bau()
    w.zettel = Merkzettel(None)

    def runde(n):
        for i in range(n):
            w.runde([at.ruf("zeichne", formen=[{"form": "tafel", "text": "T"}, {"form": "matrix", "zeilen": [["1", str(i)]]}], vorher_wischen=True)])
            w.runde([at.ruf("merkzettel", name="a", eintraege=[str(i)])])
            w.tafel_umziehen("links" if i % 2 else "rechts")
            w.wische_alles()
            w.buehne.post.clear()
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
    d._entlaste(KNAPP, Messung(8, 16, None, 0.1, 8))
    assert d.rufe == []
    d._entlaste(VOLL, Messung(0.4, 16))
    assert "lokal" in d.rufe
