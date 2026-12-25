""""Die Figur springt nach links, dann kommt das Fenster mit, dann ist das Fenster aber wieder auf dem anderen Bildschirm, und die Figur spricht." Am 23.12. um 12:08:57 machte Claude aus
einem einzelnen Auftrag einen festen Arbeitsbildschirm, und seither holte er jedes Fenster dorthin. Jetzt gilt ein Bildschirm nur für den Auftrag, ein Fenster bewegt er höchstens einmal, und legt es sich
danach selbst woanders hin, geht er mit."""
import json

import pytest

import attrappen as at
from dirigent import __main__ as haupt, konfig
from test_alltag import bau  # noqa: F401
from test_bildschirme import OBEN, UNTEN, beginne, fenster, zwei  # noqa: F401
from test_ohne_festen_satz import deutsch, pc, ruft  # noqa: F401
from test_ohnemodi import morph, uni  # noqa: F401
from test_schirme import liegt


def geholt(w): return [t[1] for t in w.haende.taten() if t[0] == "auf_schirm"]
def fest(w, wo): w.augen.fester_bereich = lambda: wo


# -- 1. Nur dieser Auftrag ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, immer", [("mach das mal auf dem Hauptbildschirm", False), ("geh damit auf den linken rüber und öffne Spotify", False), ("bleib ab jetzt immer auf dem Hauptbildschirm", True), ("always work on the main one", True)])
def test_fest_wird_er_nur_wenn_er_es_klar_fuer_immer_will(pc, monkeypatch, satz, immer):  # noqa: F811
    d, jetzt = pc(), []
    d.werkzeuge.nur_jetzt_auf = lambda wahl: jetzt.append(wahl) or "Gilt für diesen Auftrag"
    ruft(d, satz, at.ruf("einstellung", was="satz", wert="Arbeite auf dem Hauptbildschirm"))
    assert (konfig.arbeitsschirm(d.k) == "haupt") is immer and jetzt == ([] if immer else ["haupt"])
    assert (konfig.arbeitsschirm(konfig.lies(konfig.WURZEL)) == "haupt") is immer


def test_sagt_er_ja_auf_soll_das_immer_so_bleiben_gilt_es(pc):  # noqa: F811
    d = pc()
    ruft(d, "mach das mal auf dem Hauptbildschirm", sagt="Gemacht. Soll das immer so bleiben?")
    ruft(d, "ja gern", at.ruf("einstellung", was="satz", wert="Arbeite auf dem Hauptbildschirm"))
    assert konfig.arbeitsschirm(d.k) == "haupt"


def test_der_bildschirm_gilt_fuer_den_auftrag_auch_gegen_den_festen(zwei):  # noqa: F811
    fest(zwei, OBEN)
    beginne(zwei, "mach das mal unten")
    zwei.augen.nummer = 1
    assert "Gilt für diesen Auftrag" in zwei.nur_jetzt_auf("unten") and zwei.abbild.oben == 0
    zwei.haende.neu["spotify"] = fenster("spotify", OBEN, 7)
    zwei.runde([at.ruf("oeffne", name="spotify")])
    assert ("auf_schirm", "Spotify", (0, 0)) in zwei.haende.taten() and zwei.mund.gesagt == []
    beginne(zwei, "Öffne den Editor")
    assert zwei._fester_bereich() == OBEN  # danach wieder wie vorher
    assert "gibt es hier nicht" in zwei.nur_jetzt_auf("mitte")


# -- 2. Höchstens einmal, dann geht er mit -------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wo", [None, UNTEN])
def test_springt_das_fenster_zurueck_geht_er_mit_statt_nochmals_zu_ziehen(zwei, wo):  # noqa: F811
    """Mit und ohne festen Bildschirm."""
    if wo:
        fest(zwei, wo)
    f = zwei.haende.neu["discord"] = fenster("discord", OBEN, 7)
    beginne(zwei)
    zwei.runde([at.ruf("oeffne", name="discord")])
    assert geholt(zwei) == ["Discord"] and liegt(zwei) == 0
    f.links, f.oben, f.rechts, f.unten = OBEN[0] + 100, OBEN[1] + 100, OBEN[0] + 900, OBEN[1] + 700  # es geht an seinen gemerkten Platz
    e = zwei.runde([at.ruf("key", True, text="Down")])[0]
    assert geholt(zwei) == ["Discord"] and liegt(zwei) == OBEN[0] and zwei.abbild.oben == OBEN[1] and "Es bleibt dort" in str(e["content"])
    zwei.runde([at.ruf("fenster", titel="discord", platz="vorn")])
    assert geholt(zwei) == ["Discord"] and liegt(zwei) == OBEN[0] and zwei.mund.gesagt == []


def test_vor_dem_schlusssatz_steht_die_figur_wo_das_fenster_liegt(zwei):  # noqa: F811
    f = zwei.haende.neu["discord"] = fenster("discord", OBEN, 7)
    beginne(zwei)
    zwei.runde([at.ruf("oeffne", name="discord")])
    f.oben, f.unten, f.links, f.rechts = OBEN[1] + 100, OBEN[1] + 700, OBEN[0] + 100, OBEN[0] + 900
    zwei.haende.offen.append(fenster("editor", UNTEN, 8))
    zwei.haende.vorn_h = 8
    assert zwei.geh_mit() is False  # inzwischen ist etwas anderes vorn
    zwei.haende.vorn_h = 7
    assert zwei.geh_mit() is True and liegt(zwei) == OBEN[0] and zwei.geh_mit() is False


def test_das_hauptprogramm_geht_mit_bevor_es_redet(pc):  # noqa: F811
    d, reihe = pc(), []
    d.werkzeuge.geh_mit = lambda: reihe.append("mit")
    sage = d.mund.sage
    d.mund.sage = lambda satz, *a, **kw: (reihe.append("redet"), sage(satz, *a, **kw))[1]
    ruft(d, "öffne Discord", sagt="Discord ist offen, drei neue Nachrichten.")
    assert reihe[:2] == ["mit", "redet"]


# -- 3. Ohne festen Bildschirm bleibt, was offen ist ----------------------------------------------------------------------------------------------------------
def test_was_nur_neben_der_uhr_steckt_war_schon_offen(zwei):  # noqa: F811
    zwei.haende.neu["discord"] = fenster("discord", OBEN, 7)
    zwei.haende.verborgene = lambda: {7}
    beginne(zwei)
    zwei.runde([at.ruf("oeffne", name="discord")])
    assert geholt(zwei) == [] and liegt(zwei) == OBEN[0]  # er geht hin


# -- Einmal nach dem Update ------------------------------------------------------------------------------------------------------------------------------------
def zeile(zeit, ereignis, **daten): return json.dumps({"zeit": f"2026-12-23T{zeit}+01:00", "ereignis": ereignis, **daten})


CLAUDE = [zeile("12:08:57.263", "claude_umgestellt", was="satz", wert="Arbeite auf dem Hauptbildschirm"), zeile("12:08:57.286", "einstellung", art="arbeitsschirm", wert="haupt")]
PROBIERT = [zeile("22:48:55.319", "einstellung", art="arbeitsschirm", wert="links"), zeile("22:48:56.143", "einstellung", art="arbeitsschirm", wert="haupt")]  # so stand es wirklich in seinem Protokoll


@pytest.mark.parametrize("zeilen, zurueck", [(CLAUDE, True), (CLAUDE + PROBIERT, True), ([zeile("12:00:00.000", "einstellung", art="arbeitsschirm", wert="haupt")], False), ([], False), (["kaputt{", *CLAUDE], True),
                                             (CLAUDE + [zeile("22:00:00.000", "einstellung", art="arbeitsschirm", wert="links"), zeile("22:30:00.000", "einstellung", art="arbeitsschirm", wert="haupt")], False)])
def test_einen_festen_bildschirm_von_claude_stellt_er_einmal_zurueck(pc, tmp_path, zeilen, zurueck):  # noqa: F811
    d, ordner = pc(), tmp_path / "daten"
    ordner.mkdir()
    (ordner / "protokoll-2026-12.jsonl").write_text("\n".join(zeilen), encoding="utf-8")
    d.k.werte.setdefault("augen", {})["bildschirm"] = "haupt"
    konfig.merke(konfig.WURZEL / "einstellungen.toml", "augen", "bildschirm", "haupt")
    d._alter_schirm = d.schirm_pruefen(ordner / "schirm.json")
    d._alte_stufe_sagen()
    assert konfig.arbeitsschirm(d.k) == konfig.arbeitsschirm(konfig.lies(konfig.WURZEL)) == ("maus" if zurueck else "haupt")
    assert ([s for s in d.mund.gesagt if "wo die Maus ist" in s] != []) is zurueck
    d.k.werte["augen"]["bildschirm"] = "haupt"  # stellt er es danach selbst so ein, bleibt es
    assert d.schirm_pruefen(ordner / "schirm.json") == "" and haupt.konfigmodul.arbeitsschirm(d.k) == "haupt"
