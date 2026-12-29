"""Was Claude über Reflexe erfährt, muss auch ankommen: nicht abgeschnitten, unter dem richtigen Namen, und mit einem fertigen Muster je Aufgabe."""
import json
import re

import pytest

from morph.brain import subscription_brain, api_brain
from morph.brain import tool_service as md
from morph.reflex import everyday_reflexes as ra
from morph.reflex import reflexes as R
from morph.reflex import reflex_patterns as M
from morph.reflex.reflex_language import METHOD_NAMES, Program
from test_reflex_ueben import Punkte, baue


@pytest.fixture
def liste():
    ra.switch(True, R.TOOL)
    try:
        yield {w["name"]: w for w in md.tool_descriptions()}
    finally:
        ra.switch(False)


def test_die_ganze_beschreibung_kommt_bei_claude_code_an(liste):
    """Claude Code schneidet sie nach 4096 Zeichen ab, ohne es zu sagen. Was im Schema steht, kommt ganz an."""
    w = liste["reflex"]
    assert len(w["description"]) <= M.MAX_DESCRIPTION - 200 and "Feld programm" in w["description"]
    muster = w["inputSchema"]["properties"]["programm"]["description"]
    for m in (M.STEER, M.HIT, M.TYPE, M.TYPE_LIST, M.REMEMBER, M.DECIDE):
        assert m in muster
    assert set(re.findall(r"\b([a-z_]+)\(", muster)) - {"range"} <= set(R.ABILITIES) | METHOD_NAMES, "ein Befehl, den es nicht gibt"
    assert {k for k in R.ABILITIES if k not in ("druecke", "unten", "los", "zeige")} <= set(re.findall(r"\b[a-z_]+\b", muster))  # und keiner, den es gibt, fehlt
    assert "zug(von, nach)" in w["inputSchema"]["properties"]["selbst"]["description"]


@pytest.mark.parametrize("name", ["STEER", "HIT", "TYPE", "TYPE_LIST", "REMEMBER", "DECIDE"])
def test_jedes_muster_ist_ein_programm_das_man_so_uebernehmen_kann(name):
    assert Program(getattr(M, name), R.ABILITIES, ["feld", "wort", "karten"]).uses


def test_fehlt_das_programm_zeigt_die_absage_wie_es_geht():
    r, wz, _ = baue(Punkte())
    with pytest.raises(R.ReflexError) as e:
        wz.do("sofort", "Wörter")
    assert all(m in str(e.value) for m in (M.STEER, M.HIT, M.TYPE, M.REMEMBER))
    aufsatz = "Spiel das Fenster vorn. Vor jedem Zug den Bildschirm lesen und dann das nächste Wort tippen."  # so kam es von Claude, solange die Muster nie bei ihm ankamen
    assert M.TYPE in wz.do("sofort", "Wörter", programm=aufsatz) and M.TYPE in wz.do("ueben", "Wörter", programm=aufsatz)


def test_auf_dem_abo_weg_heissen_die_werkzeuge_wie_man_sie_dort_ruft(liste):
    """Rief Claude `reflex`, kam "No such tool available" zurück: Der Name im Text war nicht der, unter dem es ihn dort gibt."""
    assert md.full_names("Nehmen Sie `reflex`, dann `folge`, nie `gibtsnicht` oder `tu`.") == "Nehmen Sie `mcp__dirigent__reflex`, dann `mcp__dirigent__folge`, nie `gibtsnicht` oder `tu`."
    text = md.full_names(api_brain.system_prompt("de", api_brain.SYSTEM + subscription_brain.SUBSCRIPTION_ADDITION))
    assert "`mcp__dirigent__reflex`, tu: sofort" in text and not [n for n in re.findall(r"`([a-z_]+)`", text) if n in liste]
    for w in liste.values():
        assert not [n for n in re.findall(r"`([a-z_]+)`", w["description"] + json.dumps(w["inputSchema"], ensure_ascii=False)) if n in liste], w["name"]
    assert len(R.ADDITION) <= 160 and "`reflex`" in R.ADDITION  # auf dem API-Weg heisst es weiter so
