"""Was Claude über Reflexe erfährt, muss auch ankommen: nicht abgeschnitten, unter dem richtigen Namen, und mit einem fertigen Muster je Aufgabe."""
import json
import re

import pytest

from dirigent import abo, hirn
from dirigent import mcp_dienst as md
from dirigent import reflexalltag as ra
from dirigent import reflexe as R
from dirigent import reflexmuster as M
from dirigent.reflexsprache import METHODEN_NAMEN, Programm
from test_reflex_ueben import Punkte, baue


@pytest.fixture
def liste():
    ra.schalte(True, R.WERKZEUG)
    try:
        yield {w["name"]: w for w in md.werkzeugliste()}
    finally:
        ra.schalte(False)


def test_die_ganze_beschreibung_kommt_bei_claude_code_an(liste):
    """Claude Code schneidet sie nach 4096 Zeichen ab, ohne es zu sagen. Was im Schema steht, kommt ganz an."""
    w = liste["reflex"]
    assert len(w["description"]) <= M.BESCHREIBUNG_MAX - 200 and "Feld programm" in w["description"]
    muster = w["inputSchema"]["properties"]["programm"]["description"]
    for m in (M.STEUERN, M.TREFFEN, M.TIPPEN, M.TIPPEN_LISTE, M.MERKEN, M.LENKEN):
        assert m in muster
    assert set(re.findall(r"\b([a-z_]+)\(", muster)) - {"range"} <= set(R.KANN) | METHODEN_NAMEN, "ein Befehl, den es nicht gibt"
    assert {k for k in R.KANN if k not in ("druecke", "unten", "los", "zeige")} <= set(re.findall(r"\b[a-z_]+\b", muster))  # und keiner, den es gibt, fehlt
    assert "zug(von, nach)" in w["inputSchema"]["properties"]["selbst"]["description"]


@pytest.mark.parametrize("name", ["STEUERN", "TREFFEN", "TIPPEN", "TIPPEN_LISTE", "MERKEN", "LENKEN"])
def test_jedes_muster_ist_ein_programm_das_man_so_uebernehmen_kann(name):
    assert Programm(getattr(M, name), R.KANN, ["feld", "wort", "karten"]).benutzt


def test_fehlt_das_programm_zeigt_die_absage_wie_es_geht():
    r, wz, _ = baue(Punkte())
    with pytest.raises(R.ReflexFehler) as e:
        wz.tue("sofort", "Wörter")
    assert all(m in str(e.value) for m in (M.STEUERN, M.TREFFEN, M.TIPPEN, M.MERKEN))
    aufsatz = "Spiel das Fenster vorn. Vor jedem Zug den Bildschirm lesen und dann das nächste Wort tippen."  # so kam es von Claude, solange die Muster nie bei ihm ankamen
    assert M.TIPPEN in wz.tue("sofort", "Wörter", programm=aufsatz) and M.TIPPEN in wz.tue("ueben", "Wörter", programm=aufsatz)


def test_auf_dem_abo_weg_heissen_die_werkzeuge_wie_man_sie_dort_ruft(liste):
    """Rief Claude `reflex`, kam "No such tool available" zurück: Der Name im Text war nicht der, unter dem es ihn dort gibt."""
    assert md.volle_namen("Nehmen Sie `reflex`, dann `folge`, nie `gibtsnicht` oder `tu`.") == "Nehmen Sie `mcp__dirigent__reflex`, dann `mcp__dirigent__folge`, nie `gibtsnicht` oder `tu`."
    text = md.volle_namen(hirn.system_fuer("de", hirn.SYSTEM + abo.ABO_ZUSATZ))
    assert "`mcp__dirigent__reflex`, tu: sofort" in text and not [n for n in re.findall(r"`([a-z_]+)`", text) if n in liste]
    for w in liste.values():
        assert not [n for n in re.findall(r"`([a-z_]+)`", w["description"] + json.dumps(w["inputSchema"], ensure_ascii=False)) if n in liste], w["name"]
    assert len(R.ZUSATZ) <= 160 and "`reflex`" in R.ZUSATZ  # auf dem API-Weg heisst es weiter so
