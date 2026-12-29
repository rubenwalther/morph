"""Gebaute 3D-Modelle wiederverwenden: merken, ändern, von nahem zeigen, statt neu zu bauen."""
import json
import re
from pathlib import Path

import pytest

import attrappen as at
from morph.overlay import board
from morph.language import understanding
from morph.graphics.saved_models import MAX_MODELS, SavedModels, describe_parts, find_name, is_about, part_index
from morph.overlay.board import MAX_MODEL_PARTS, BoardError
from morph.tools.errors import WrongInput
from test_tor import bau
from page_source import read_page

WELLE = {"art": "zylinder", "punkte": [[-40, 0, 0], [40, 0, 0]], "r": 3, "text": "Welle"}
KAMMER = {"art": "zylinder", "punkte": [[0, 0, 0], [14, 0, 0]], "r": 14, "innen": 8, "text": "Brennkammer"}
RAD = {"art": "schaufeln", "punkte": [[20, 0, 0], [24, 0, 0]], "r": 4, "r2": 14, "text": "Turbine"}
DUESE = {"art": "zylinder", "punkte": [[-1, 11, 0], [3, 11, 0]], "r": 1, "mal": 8, "um": [[0, 0, 0], [1, 0, 0]], "text": "Düsen"}
TRIEBWERK = {"form": "modell", "text": "Triebwerk", "schnitt": "viertel", "teile": [WELLE, KAMMER, RAD]}
JS = read_page("modell.js")


def gesendet(w, art):
    return [p for p in w.stage.post if p["art"] == art]


@pytest.mark.parametrize(("wort", "soll"), [("die Brennkammer", "Brennkammer"), ("Brennkamer", "Brennkammer"), ("the turbine", "Turbine"), ("Turbinen", "Turbine"), ("Gehäuse", None), ("die", None), ("", None)])
def test_ein_teil_wird_beim_namen_gefunden(wort, soll):
    assert find_name(wort, ["Welle", "Brennkammer", "Turbine"]) == soll


@pytest.mark.parametrize(("satz", "soll"), [("Was macht die Brennkammer genau?", True), ("Ich habe diesen Teil nicht ganz verstanden", True), ("Erklär mir das nochmals", True), ("I don't understand this part", True),
                                            ("Kannst du reinzoomen?", True), ("Öffne Zoom", False), ("Starte das Zoom Meeting von der Uni", False), ("Öffne Spotify", False), ("Wie wird das Wetter morgen?", False), ("Schreib dem Team, dass ich später komme", False)])
def test_ob_der_neue_auftrag_noch_dem_modell_gilt(satz, soll):
    assert is_about(satz, "Triebwerk", ["Welle", "Brennkammer"]) is soll


def test_vorlage_ersetzt_ergaenzt_und_blendet_aus():
    m = SavedModels()
    assert m.remember(TRIEBWERK) == "Triebwerk"
    voll, gezeigt = m.resolve({"form": "modell", "vorlage": "Das Triebwerk", "teile": [{**WELLE, "r": 5}, DUESE], "ohne": ["Turbine"], "zoom": "Brennkammer"})
    assert [(t["text"], t["r"]) for t in voll["teile"]] == [("Welle", 5), ("Brennkammer", 14), ("Turbine", 4), ("Düsen", 1)]
    assert [t["text"] for t in gezeigt["teile"]] == ["Welle", "Brennkammer", "Düsen"] and gezeigt["zoom"] == 2 and gezeigt["schnitt"] == "viertel"
    m.remember(voll)
    assert "zoom" not in m.entries["Triebwerk"]["form"] and "ohne" not in m.entries["Triebwerk"]["form"] and len(m.entries["Triebwerk"]["form"]["teile"]) == 4  # Ausgeblendetes kommt wieder
    assert m.resolve({"form": "modell", "vorlage": "triebwerk", "schnitt": "keiner"})[1]["schnitt"] == ""
    assert WELLE["r"] == 3 and TRIEBWERK["teile"][0]["r"] == 3  # das Gespräch mit Claude bleibt, wie es war


def test_ein_teil_aendern_behaelt_was_nicht_genannt_ist():
    m = SavedModels()
    m.remember({**TRIEBWERK, "teile": [WELLE, KAMMER, {**RAD, "mal": 4, "schritt": [5, 0, 0], "farbe": "gelb"}]})
    rad = m.resolve({"form": "modell", "vorlage": "Triebwerk", "teile": [{"art": "schaufeln", "text": "Turbine", "r2": 20}]})[1]["teile"][2]
    assert (rad["r"], rad["r2"], rad["mal"], rad["farbe"], rad["punkte"]) == (4, 20, 4, "gelb", RAD["punkte"])
    anders = m.resolve({"form": "modell", "vorlage": "Triebwerk", "teile": [{"art": "kugel", "text": "Turbine", "punkte": [[22, 0, 0]], "r": 9}]})[1]["teile"][2]
    assert anders == {"farbe": "gelb", "art": "kugel", "text": "Turbine", "punkte": [[22, 0, 0]], "r": 9}


def test_ohne_mit_neuem_titel_ist_ein_eigenes_modell():
    m = SavedModels()
    m.remember(TRIEBWERK)
    m.remember(m.resolve({"form": "modell", "vorlage": "Triebwerk", "text": "Triebwerk ohne Welle", "ohne": ["Welle"]})[0])
    assert [t["text"] for t in m.entries["Triebwerk ohne Welle"]["form"]["teile"]] == ["Brennkammer", "Turbine"] and len(m.entries["Triebwerk"]["form"]["teile"]) == 3


def test_ein_anderer_titel_laesst_das_alte_stehen():
    m = SavedModels()
    m.remember(TRIEBWERK)
    m.remember(m.resolve({"form": "modell", "vorlage": "Triebwerk", "text": "Triebwerk mit Düsen", "teile": [DUESE]})[0])
    assert {t: len(d["form"]["teile"]) for t, d in m.entries.items()} == {"Triebwerk": 3, "Triebwerk mit Düsen": 4}


@pytest.mark.parametrize("f", [{"vorlage": "Uhrwerk"}, {"vorlage": "Triebwerk", "zoom": "Kolben"}, {"vorlage": "Triebwerk", "ohne": ["Kolben"]}])
def test_was_es_nicht_gibt_sagt_er_und_was_es_gibt(f):
    m = SavedModels()
    m.remember(TRIEBWERK)
    with pytest.raises(BoardError, match="Triebwerk|Brennkammer"):
        m.resolve({"form": "modell", **f})


def test_ueber_den_neustart_begrenzt_und_eine_kaputte_datei_stoert_nicht(tmp_path):
    pfad, zeit = tmp_path / "modelle.json", iter(range(1000))
    m = SavedModels(pfad, lambda: next(zeit))
    for n in range(MAX_MODELS + 5):
        m.remember({**TRIEBWERK, "text": f"Modell {n}"})
    neu = SavedModels(pfad)
    assert len(neu.entries) == MAX_MODELS and neu.titles()[0] == f"Modell {MAX_MODELS + 4}" and "Modell 0" not in neu.entries
    assert neu.text().count(";") == 11 and neu.text().count("Brennkammer") == 4  # Claude bekommt nur die letzten, die Teile nur von vieren
    pfad.write_text('{"A": {"form": 3', encoding="utf-8")
    assert SavedModels(pfad).entries == {} and (tmp_path / "modelle.defekt.json").exists()
    pfad.write_text(json.dumps({"A": 7}), encoding="utf-8")
    assert SavedModels(pfad).entries == {}


def test_beschreibung_reicht_zum_weiterbauen():
    text = describe_parts(board.prepare_shape(TRIEBWERK)["teile"])
    assert "z2 Brennkammer: zylinder [0 0 0] [14 0 0], r 14, innen 8" in text
    assert "mal 2, schritt 5 0 0, rot, glas" in describe_parts(board.prepare_shape({"form": "modell", "teile": [{**WELLE, "mal": 2, "schritt": [5, 0, 0], "farbe": "rot", "glas": True}]})["teile"])


def test_rueckfrage_aendert_das_stehende_modell_statt_neu_zu_bauen():
    w = bau()
    assert "gemerkt" in w._w_zeichne([TRIEBWERK])[0]
    w.wipe_passing("Das mit der Brennkammer habe ich nicht verstanden")
    assert w.has_model() and not gesendet(w, "wischen")  # es bleibt stehen, bis Claude so weit ist
    text = w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "zoom": "Brennkammer", "teile": [DUESE]}])[0]
    assert "am stehenden Modell" in text and "Düsen" in text and len(gesendet(w, "zeichne")) == 1 and not gesendet(w, "wischen")
    neu = gesendet(w, "raum")[-1]["aendern"]
    assert neu["zoom"] == 2 and [t["text"] for t in neu["teile"]] == ["Welle", "Brennkammer", "Turbine", "Düsen"]
    assert "schnitt" not in neu and "blick" not in neu  # was der Nutzer inzwischen gedreht oder aufgeschnitten hat, bleibt
    assert "von nahem Brennkammer" in w.drawings_text() and "z4 Düsen: zylinder [-1 11 0] [3 11 0]" in w.drawings_text() and "Gemerkte 3D-Modelle (modell mit vorlage): Triebwerk" in w.drawings_text()


def test_anderer_auftrag_raeumt_es_weg_und_spaeter_kommt_es_ohne_aufbau_wieder():
    w = bau()
    w._w_zeichne([TRIEBWERK])
    w.wipe_passing("Öffne Spotify")
    assert not w.has_model() and gesendet(w, "wischen")
    w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk"}])
    f = next(f for f in gesendet(w, "zeichne")[-1]["formen"] if f["form"] == "modell")
    assert len(f["teile"]) == 3 and "steht" not in f
    w._w_zeichne([{"form": "modell", "name": "T", "vorlage": "Triebwerk"}, {"form": "kasten", "text": "Schub"}], vorher_wischen=True)
    assert next(f for f in gesendet(w, "zeichne")[-1]["formen"] if f["form"] == "modell")["steht"] == "Triebwerk"
    w._w_zeichne([{"form": "modell", "text": "Blick in die Brennkammer", "vorlage": "Triebwerk", "zoom": "Brennkammer"}, {"form": "kasten", "text": "Schub"}], vorher_wischen=True)
    f = next(f for f in gesendet(w, "zeichne")[-1]["formen"] if f["form"] == "modell")
    assert f["steht"] == "Triebwerk" and f["zoom"] == 2 and set(w.features.models.entries) == {"Triebwerk", "Blick in die Brennkammer"}  # anderer Titel, dasselbe Modell: kein neuer Aufbau


def test_nach_der_rueckfrage_bleibt_das_modell_und_neues_kommt_daneben():
    w = bau()
    w._w_zeichne([TRIEBWERK])
    w.wipe_passing("Erklär mir das genauer")
    w._w_zeichne([{"form": "kasten", "text": "Schub"}])
    modell, kasten = (next(z[2] for z in w.drawings if z[2]["form"] == form) for form in ("modell", "kasten"))
    assert w.has_model() and not gesendet(w, "wischen") and (kasten["x"] >= modell["x2"] or kasten["x2"] <= modell["x"] or kasten["y"] >= modell["y2"] or kasten["y2"] <= modell["y"])


def test_zwei_modelle_liegen_nie_uebereinander():
    w = bau()
    w._w_zeichne([TRIEBWERK])
    w._w_zeichne([{**TRIEBWERK, "text": "Noch eines"}])
    da = [z[2] for z in w.drawings if z[2]["form"] == "modell"]
    assert len(da) == 1 or min(da[0]["x2"], da[1]["x2"]) <= max(da[0]["x"], da[1]["x"]) or min(da[0]["y2"], da[1]["y2"]) <= max(da[0]["y"], da[1]["y"])
    assert da[-1]["text"] == "Noch eines"


def test_namenlose_teile_kommen_nicht_doppelt():
    w = bau()
    w._w_zeichne([TRIEBWERK])
    w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "teile": [{k: v for k, v in DUESE.items() if k != "text"}]}, {"form": "kasten", "text": "Schub"}], vorher_wischen=True)
    assert len(w.features.models.entries["Triebwerk"]["form"]["teile"]) == 4


def test_unbekannte_vorlage_ist_eine_falsche_eingabe():
    with pytest.raises(WrongInput, match="Uhrwerk"):
        bau()._w_zeichne([{"form": "modell", "vorlage": "Uhrwerk"}])


def test_lektion_fliegt_hin_und_am_schluss_wieder_zurueck():
    w = bau()
    schritte = [{"satz": "Hier entsteht heisses Gas.", "formen": [{**TRIEBWERK, "name": "T"}], "hebe": [{"name": "T", "hervor": ["Brennkammer"], "zoom": True}]},
                {"satz": "Es treibt die Turbine.", "formen": [{"form": "kasten", "text": "Schub"}]}]
    e = w.run_round([at.ruf("erklaere", schritte=schritte, frage="Klar?")])[0]
    assert not e.get("is_error"), e
    assert gesendet(w, "hebe")[0]["ziele"] == [{"name": "T", "hervor": ["Brennkammer"], "zoom": True}]
    assert gesendet(w, "raum")[-1] == {"art": "raum", "zoom": []} and not w.has_model("zoom")
    assert "Triebwerk" in w.features.models.entries


def test_lektion_nimmt_ein_modell_aus_einem_frueheren_schritt():
    w = bau()
    schritte = [{"satz": "Das Triebwerk.", "formen": [TRIEBWERK]}, {"satz": "Nur die Welle.", "formen": [{"form": "modell", "vorlage": "Triebwerk", "text": "Welle allein", "ohne": ["Turbine", "Brennkammer"]}]}]
    e = w.run_round([at.ruf("erklaere", schritte=schritte, frage="Klar?")])[0]
    assert not e.get("is_error"), e
    assert [t["text"] for p in gesendet(w, "zeichne") for f in p["formen"] if f["form"] == "modell" for t in f["teile"]] == ["Welle", "Brennkammer", "Turbine", "Welle"]


@pytest.mark.parametrize(("satz", "wert"), [("Zoom auf die Brennkammer", "die brennkammer"), ("Zoom bitte in die Kammer rein", "die kammer"), ("Geh näher an die Turbine ran", "die turbine"), ("Zeig mir die Turbine von nahem", "die turbine"),
                                            ("Kannst du auf die Turbine zoomen", "die turbine"), ("Zoom in on the turbine", "the turbine"), ("Can you zoom in on the turbine", "the turbine"), ("Show me the turbine up close", "the turbine"),
                                            ("Zoom raus", ""), ("Zoom wieder raus", ""), ("Zoom out", ""), ("Zeig wieder alles", ""), ("Show me the whole thing again", "")])
def test_saetze_zum_vergroessern(satz, wert):
    b = understanding.understand(satz)
    assert (b.kind, b.parts) == ("raum", ("zoom", wert))


@pytest.mark.parametrize(("satz", "art"), [("Öffne Zoom", "oeffnen"), ("Zoom öffnen", "oeffnen"), ("Zoom in", "frei"), ("Zoom rein", "frei"), ("Zeig mir das grösser", "tafel"), ("Go to YouTube", "frei")])
def test_das_programm_zoom_bleibt_ein_programm(satz, art):
    assert understanding.understand(satz, lambda n: n.lower() == "zoom").kind == art


def test_zuruf_gilt_nur_fuer_ein_teil_das_es_gibt():
    w = bau()
    assert not w.has_model("zoom", "die brennkammer")
    w._w_zeichne([TRIEBWERK])
    assert w.has_model("zoom", "die brennkammer") and not w.has_model("zoom", "diese seite") and not w.has_model("zoom")  # "Zoom raus" meint sonst den Browser
    assert w.change_model("zoom", "die brennkammer") and gesendet(w, "raum")[-1]["zoom"] == [2] and w.has_model("zoom")
    assert w.change_model("schneide") and w.has_model("zoom")  # aufschneiden geht auch von nahem
    assert w.change_model("zoom", "") and gesendet(w, "raum")[-1]["zoom"] == [] and not w.has_model("zoom")


def test_die_buehne_fliegt_hin_und_macht_verdeckendes_durchsichtig():
    assert re.search(r"zoom: numbers => \{ form\.zoom = numbers\[0\] \|\| 0; form\.mit = numbers\.slice\(1\); zoomTo\(numbers\); \}", JS) and "closeUp(target, numbers, turn = this.turn)" in JS
    assert "if (isStill) return" in JS and "const drawer = !isStill && getRenderer()" in JS  # ohne Grafikkarte kein Flug


def test_nur_ganze_namen_lassen_das_modell_stehen():
    assert is_about("Dreh die Räder, nein, das Rad", "Fahrrad", ["Rad"]) and is_about("Wie viele Turbinen sind das", "Triebwerk", ["Turbine"])
    assert not is_about("Mach das Radio lauter", "Fahrrad", ["Rad", "Kette"]) and not is_about("Such ein Rezept für eine Torte", "Haus", ["Tor"])


def test_teile_die_a_oder_z1_heissen():
    teile = [{"text": "Z2"}, {"text": "A"}, {"text": "Z1"}]
    assert [part_index(n, teile) for n in ("a", "Z1", "z2", "z3", "B")] == [1, 2, 0, 2, None] and find_name("Modell", ["Modell"]) == "Modell"


def test_titel_und_teile_heissen_wie_auf_der_tafel():
    w, lang = bau(), "Kompressor mit zwölf Stufen und Leitschaufeln"
    w._w_zeichne([{**TRIEBWERK, "text": "Molekül **H_2^2**", "teile": [WELLE, {**KAMMER, "text": lang}]}])
    f = w.drawings[-1][2]
    assert "am stehenden Modell" in w._w_zeichne([{"form": "modell", "vorlage": f["text"], "teile": [{"art": "zylinder", "text": f["teile"][1]["text"], "r": 20}]}])[0]
    assert [t["r"] for t in w.drawings[-1][2]["teile"]] == [3, 20]


def test_zu_viele_teile_sagt_er_statt_sie_wegzulassen():
    w, teile = bau(), [{**WELLE, "text": f"Rohr {n}"} for n in range(MAX_MODEL_PARTS - 2)]
    w._w_zeichne([{**TRIEBWERK, "teile": teile}])
    with pytest.raises(WrongInput, match=f"höchstens {MAX_MODEL_PARTS}"):
        w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "teile": [KAMMER, RAD, DUESE]}])
    assert len(w.features.models.entries["Triebwerk"]["form"]["teile"]) == MAX_MODEL_PARTS - 2


def test_ein_verdorbener_eintrag_stoert_die_anderen_nicht(tmp_path):
    pfad = tmp_path / "modelle.json"
    gut, wann = {k: TRIEBWERK[k] for k in ("form", "text", "teile")}, 1.0
    schlecht = {"Zahlen": [1, 2], "Text": [{**WELLE, "text": 5}, KAMMER], "Punkte": [{**WELLE, "punkte": 3}, KAMMER], "Viele": [WELLE] * 200, "Art": [{"text": "x"}, KAMMER]}
    pfad.write_text(json.dumps({"Triebwerk": {"form": gut, "wann": wann}} | {t: {"form": {"form": "modell", "teile": teile}, "wann": wann} for t, teile in schlecht.items()}), encoding="utf-8")
    m = SavedModels(pfad)
    assert list(m.entries) == ["Triebwerk"] and "Brennkammer" in m.text()
    pfad.write_text(json.dumps({f"M{n}": {"form": gut, "wann": n} for n in range(500)}), encoding="utf-8")
    assert len(SavedModels(pfad).entries) == MAX_MODELS
    pfad.write_text("[" * 200000, encoding="utf-8")
    assert SavedModels(pfad).entries == {}


@pytest.mark.parametrize("eintrag", [
    {"wann": 1}, {"form": TRIEBWERK}, 7, None, {"form": TRIEBWERK, "wann": None}, {"form": TRIEBWERK, "wann": 10 ** 400}, {"form": {**TRIEBWERK, "text": 5}, "wann": 1},
    {"form": {**TRIEBWERK, "teile": [WELLE, {"art": "feder", "punkte": [[0, 0, 0], [9, 0, 0]], "r": 3, "anzahl": float("nan")}]}, "wann": 1}])
def test_ein_kaputter_eintrag_reisst_die_anderen_nicht_mit(tmp_path, eintrag):
    pfad = tmp_path / "modelle.json"
    pfad.write_text(json.dumps({"Schlecht": eintrag, "Triebwerk": {"form": TRIEBWERK, "wann": 1}}), encoding="utf-8")
    assert list(SavedModels(pfad).entries) == ["Triebwerk"] and pfad.exists()


def test_ein_halb_verdorbener_eintrag_wird_gezeichnet_ohne_das_verdorbene(tmp_path):
    pfad = tmp_path / "modelle.json"
    form = {**TRIEBWERK, "farbe": None, "ohne": 123, "zoom": 4, "teile": [{**WELLE, "farbe": "lila"}, KAMMER]}
    pfad.write_text(json.dumps({"A": {"form": form, "wann": float("nan")}, "B": {"form": TRIEBWERK, "wann": 1}}), encoding="utf-8")
    m = SavedModels(pfad)
    assert m.titles() == ["B", "A"]  # ohne brauchbare Zeit gilt es als das älteste
    gezeigt = m.resolve({"form": "modell", "vorlage": "A"})[1]
    assert "farbe" not in board.prepare_shape(gezeigt) and len(gezeigt["teile"]) == 2 and "farbe" not in gezeigt["teile"][0]


@pytest.mark.parametrize("titel", ["triebwerk", "TRIEBWERK"])
def test_derselbe_titel_anders_geschrieben_bleibt_dasselbe_modell(titel):
    m = SavedModels()
    m.remember(TRIEBWERK)
    m.remember(m.resolve({"form": "modell", "vorlage": "Triebwerk", "text": titel, "ohne": ["Welle"]})[0])
    assert [len(d["form"]["teile"]) for d in m.entries.values()] == [3]  # ohne blendet nur aus, sonst wäre die Welle für immer weg


@pytest.mark.parametrize(("alt", "neu"), [("quader", "kasten"), ("kasten", "quader"), ("rechteck", "kasten")])
def test_ein_koerper_mit_zweitem_namen_behaelt_was_nicht_genannt_ist(alt, neu):
    m = SavedModels()
    m.remember({**TRIEBWERK, "teile": [WELLE, {"art": alt, "text": "Sockel", "punkte": [[0, 0, 0], [9, 9, 9]], "glas": True}]})
    teil = m.resolve({"form": "modell", "vorlage": "Triebwerk", "teile": [{"art": neu, "text": "Sockel", "farbe": "rot"}]})[1]["teile"][1]
    assert teil["punkte"] == [[0, 0, 0], [9, 9, 9]] and teil["glas"] and teil["farbe"] == "rot"


def test_ein_profil_von_hinten_ist_derselbe_koerper():
    teil = lambda profil: board.prepare_shape({"form": "modell", "teile": [{"art": "drehkoerper", "punkte": [[0, 0, 0], [9, 0, 0]], "profil": profil}]})["teile"][0]["profil"]  # noqa: E731
    assert teil([[1, 2], [0.5, 4], [0, 1]]) == teil([[0, 1], [0.5, 4], [1, 2]]) == [[0, 1], [0.5, 4], [1, 2]]


def test_nach_einem_fehler_kommt_ein_namenloses_teil_nicht_doppelt():
    w, ohne_namen = bau(), {k: v for k, v in DUESE.items() if k != "text"}
    w._w_zeichne([TRIEBWERK])
    with pytest.raises(WrongInput):
        w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "teile": [ohne_namen]}, {"form": "kasten"}])
    w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "teile": [ohne_namen]}, {"form": "kasten", "text": "Schub"}])
    assert len(w.features.models.entries["Triebwerk"]["form"]["teile"]) == 4


def test_farbe_und_hervor_gelten_auch_am_stehenden_modell():
    w = bau()
    w._w_zeichne([TRIEBWERK])
    w._w_zeichne([{"form": "modell", "vorlage": "Triebwerk", "farbe": "rot", "hervor": ["Turbine"]}])
    assert gesendet(w, "raum")[-1]["aendern"]["farbe"] == "rot" and gesendet(w, "raum")[-1]["hervor"] == ["Turbine"]


def test_wisch_weg_waehrend_eine_lektion_geplant_wird():
    w = bau()
    w._w_zeichne([TRIEBWERK])
    merke = w.features.models.remember
    w.features.models.remember = lambda full: (w.wipe_everything(), merke(full))[1]  # aus dem Faden des Ohrs, genau dazwischen
    assert "steht" not in w._prepare_shape({"form": "modell", "vorlage": "Triebwerk"})


def test_der_naechste_schritt_ohne_zoom_zeigt_wieder_das_ganze():
    w = bau()
    schritte = [{"satz": "Hier entsteht heisses Gas.", "formen": [{**TRIEBWERK, "name": "T"}], "hebe": [{"name": "T", "hervor": ["Brennkammer"], "zoom": True}]},
                {"satz": "Es treibt die Turbine."}, {"satz": "Und die Welle."}]
    w.run_round([at.ruf("erklaere", schritte=schritte, frage="Klar?")])
    arten = [(p["art"], p.get("n")) for p in w.stage.post if p["art"] in ("schritt", "raum")]
    assert arten == [("schritt", 1), ("schritt", 2), ("raum", None), ("schritt", 3), ("schritt", 4)]


def test_die_buehne_verlaengert_nur_was_mit_dem_modell_gezeichnet_wurde():
    buehne = read_page("buehne.js")
    assert "element.siblings = created;" in buehne and "document.querySelectorAll('.lektion') : group.siblings) if (fadeTimers.has(element))" in buehne  # sonst verlor eine Notiz, die 24 h steht, nach 60 s ihre Tafel
    assert "form.hervor.length && !form.zoom) await highlight" in read_page("tafel.js")  # hervor flöge sonst gleich wieder weg vom Teil
    assert "[part.labelPoint, part.isHidden] = labelsBefore[i]" in JS  # das Nachsehen ändert nichts am Bild: Die Namen sprängen beim Abflug


# -- Verwandte Wörter (related_words.py) -----------------------------------------------------------------------------------------------------------
TURBOFANS = ["Turbofan, ganz", "Turbofan, zerlegt", "Turbofan in Betrieb", "Turbofan mit zwei Wellen"]


@pytest.mark.parametrize("wort, titel, soll", [
    ("triebwerk", [*TURBOFANS, "Turbofan"], "Turbofan"), ("Triebwerk", TURBOFANS, "Turbofan, ganz"),  # 23.12., 11:32: Claude musste nochmals ran
    ("das zerlegte Triebwerk", TURBOFANS, "Turbofan, zerlegt"), ("Triebwerk in Betrieb", TURBOFANS, "Turbofan in Betrieb"), ("Mantelstromtriebwerk", TURBOFANS, "Turbofan, ganz"), ("jet engine", TURBOFANS, "Turbofan, ganz"),
    ("Turbofan", ["Strahltriebwerk"], "Strahltriebwerk"), ("Velo", ["Fahrrad"], "Fahrrad"), ("Hirn", ["Das Gehirn", "Herz"], "Das Gehirn"), ("Akku", ["Lithium-Ionen-Batterie"], "Lithium-Ionen-Batterie"), ("heart", ["Herz"], "Herz"),
    ("Kläranlage", ["ARA Werdhölzli"], "ARA Werdhölzli"), ("Dieselmotor", ["Verbrennungsmotor"], "Verbrennungsmotor"),
    ("Triebwrk", ["Triebwerk"], "Triebwerk"), ("Triebwerk", ["Turbofan", "Triebwerk"], "Triebwerk"), ("Motorblock", ["V8-Motorblock"], "V8-Motorblock"),
    # Nichts Falsches: eine andere Art, zweierlei zur Wahl, ein Wort, das nirgends steht, oder es handelt nur davon
    ("Raketentriebwerk", TURBOFANS, None), ("Turbojet", TURBOFANS, None), ("Triebwerk einer Rakete", TURBOFANS, None), ("Triebwerk", ["Turbofan", "Turbojet"], None), ("Triebwerk", ["Halterung für den Turbofan"], None),
    ("Triebwerk mit Nachbrenner", TURBOFANS, None), ("Dieselmotor", ["Ottomotor"], None), ("Auto", ["Automat"], None), ("Raketentriebwerk", ["Triebwerk"], None), ("Uhrwerk", ["Turbofan"], None), ("Wärmepumpe", ["Kreiselpumpe"], None), ("", TURBOFANS, None)])
def test_verwandte_woerter_finden_das_gemerkte_modell(wort, titel, soll):
    from morph.graphics.saved_models import find_title
    assert find_title(wort, titel) == soll


def test_verwandt_im_ganzen_aufruf():
    """Zeigen geht ohne Umweg über Claude. Ein ganzes neues Modell, das nur verwandt heisst, wird dagegen nie in das alte eingebaut."""
    m = SavedModels()
    m.remember({**TRIEBWERK, "text": "Turbofan, ganz"})
    assert m.resolve({"form": "modell", "vorlage": "triebwerk"})[1]["text"] == "Turbofan, ganz" and m.template({"vorlage": "Düsentriebwerk"}) == "Turbofan, ganz"
    neu = [{**t, "text": f"Teil {i}"} for i, t in enumerate(TRIEBWERK["teile"])]
    assert len(neu) > 2 and len(m.resolve({"form": "modell", "text": "Triebwerk", "vorlage": "triebwerk", "teile": neu})[0]["teile"]) == len(neu)


def test_dreh_das_triebwerk_meint_den_turbofan_an_der_tafel():
    assert is_about("Dreh das Triebwerk ein wenig", "Turbofan, ganz", []) and not is_about("Zeig mir das Herz", "Turbofan, ganz", []) and not is_about("Wie geht ein Turbojet?", "Turbofan, ganz", [])
