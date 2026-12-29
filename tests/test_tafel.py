"""Tafel: Matrizen, Formeln, Kästen und Graphen auf der Bühne."""
import time

import pytest

import attrappen as at
from morph.common import configuration
from morph.common.event_log import EventLog
from morph.overlay.board import BOARD_FORMS, prepare_shape, has_place, box_lines, clean, number_texts
from morph.overlay.board import COLOURS
from morph.tools.tool_list import SHAPES
from morph.tools.toolbox import Toolbox
from page_source import read_page

FELD = {"x": 10, "y": 10, "x2": 400, "y2": 200}


def male(*formen):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), configuration.read().rules, EventLog(None), at.stoppknopf())
    w.new_image()
    return w, w.run_round([at.ruf("zeichne", formen=list(formen))])[0]


def test_matrix_kommt_mit_allem_auf_die_buehne():
    w, e = male({"form": "matrix", **FELD, "text": "A =", "zeilen": [["1", " 2 "], ["3", "4"]], "hervor": ["z2", "s1", "1,2", "diag"], "trennung": 1})
    f = w.stage.post[-1]["formen"][0]
    assert "is_error" not in e and f["zeilen"] == [["1", "2"], ["3", "4"]] and f["hervor"] == ["z2", "s1", "1,2", "diag"] and f["trennung"] == 1
    assert "Inhalt 1  2 ; 3 4" in w.drawings_text() or "Inhalt 1 2; 3 4" in w.drawings_text()


@pytest.mark.parametrize("fehler", [
    {"form": "matrix", **FELD}, {"form": "matrix", **FELD, "zeilen": []}, {"form": "matrix", **FELD, "zeilen": [["1", "2"], ["3"]]},
    {"form": "matrix", **FELD, "zeilen": [["1"] * 13]}, {"form": "formel", **FELD}, {"form": "kasten", **FELD, "text": " "},
    {"form": "graph", **FELD}, {"form": "graph", **FELD, "kurven": [{"punkte": [[1, 2]]}]}, {"form": "graph", **FELD, "kurven": [{"punkte": [[1, 2], [3]]}]},
    {"form": "formel", **FELD, "x": 1e12, "text": "x"},
    {"form": "graph", **FELD, "kurven": [{"punkte": [[0, 1], [1, 1e300]]}]}, {"form": "matrixprodukt", "a": [[1e200]], "b": [[1e200]]},
    {"form": "formel", **FELD, "text": "x", "farbe": "magenta"}])
def test_falsche_angaben_werden_erklaert_statt_gezeichnet(fehler):
    w, e = male(fehler)
    assert e["is_error"] and not any(p["art"] == "zeichne" for p in w.stage.post)


def test_produkt_rechnet_selbst_und_sagt_das_ergebnis():
    w, e = male({"form": "matrixprodukt", **FELD, "a": [[1, 2], [3, 4], [0.1, 0.2]], "b": [[5, 6], [7, 8]]})
    assert w.stage.post[-1]["formen"][0]["c"] == [[19, 22], [43, 50], [1.9, 2.2]]  # ohne Rundungsreste wie 1.9000000000000001
    assert "Ergebnis des Produkts: 19 22; 43 50; 1.9 2.2." in e["content"]


@pytest.mark.parametrize("a,b", [([[1, 2]], [[1, 2]]), ([], [[1]]), ([[1, 2], [3]], [[1], [2]]), ([[1] * 5], [[1]] * 5), ([[]], [[1]])])
def test_unmoegliche_produkte(a, b):
    w, e = male({"form": "matrixprodukt", **FELD, "a": a, "b": b})
    assert e["is_error"]


def test_graph_formel_und_alte_formen_zusammen():
    w, e = male({"form": "tafel", **FELD, "text": "Newton"}, {"form": "graph", **FELD, "kurven": [{"punkte": [[0, -2], [2, 2]], "text": "f"}], "marken": [{"x": 2, "y": 2}]},
                {"form": "formel", **FELD, "text": "x_1 = x_0 - 0.5", "farbe": "gelb"}, {"form": "pfeil", **FELD})
    formen = w.stage.post[-1]["formen"]
    assert "is_error" not in e and [f["form"] for f in formen] == ["tafel", "graph", "formel", "pfeil"]
    assert formen[1]["kurven"][0]["stuecke"] == [[[0, -2], [2, 2]]] and formen[1]["marken"][0]["text"] == "" and formen[2]["farbe"] == "gelb"


@pytest.mark.parametrize("formen", [
    [{"form": "tafel", "x": 10, "y": 10, "x2": 10, "y2": 100}], [{"form": "pfeil", "x": 5}, {"form": "formel", "text": "a", **FELD}],
    [{"form": "formel", "text": "^{" * 20000}], [{"form": "tafel", **FELD}, {"form": "tafel", "x": -9e6, "y": -9e6, "x2": 9e6, "y2": 9e6}],
    [{"form": "formel", "text": "x", "x": 9e6, "y": 10, "x2": 0.5, "y2": 0}], [{"form": "text", "text": "a", "x": 5}]])
def test_seltsame_eingaben_werfen_das_programm_nie_um(formen):
    """Funde der Gegenprüfung vom 21.12.: Entweder gibt es eine Erklärung oder eine Zeichnung, die auf dem Bildschirm liegt."""
    t = time.monotonic()
    w, e = male(*formen)
    assert time.monotonic() - t < 1
    if "is_error" not in e:
        for f in (f for f in w.stage.post[-1]["formen"] if "x2" in f):
            assert 0 <= f["x"] < f["x2"] <= 2560 and 0 <= f["y"] < f["y2"] <= 1440


def test_lieber_eine_absage_als_unlesbar_klein():
    gross = {"form": "matrix", "zeilen": [["123456789"] * 12] * 12}
    w, e = male(*[gross] * 6)
    assert e["is_error"] and "zu viel auf einmal" in e["content"]


def test_die_eingabe_von_claude_bleibt_unveraendert():
    eingabe = {"form": "matrixprodukt", "a": [[1]], "b": [[2]], "text": "  Produkt  "}
    male(eingabe)
    assert eingabe == {"form": "matrixprodukt", "a": [[1]], "b": [[2]], "text": "  Produkt  "}


def test_wisch_weg_gilt_auch_fuer_das_was_noch_entsteht():
    js = read_page("buehne.js")
    assert "if (!only || only === 'alle') wipeCount++" in js and "if (isOver()) return;" in js and "wipes = wipeCount, lessonWipes = lessonWipeCount; enqueue(" in js  # Stand beim Auftrag, nicht erst, wenn die Reihe daran ist and ".catch(e => console.warn('Zeichnung', e))" in js


def test_buehne_kennt_jede_form_und_farbe():
    web = configuration.ROOT / "morph" / "web"
    js, js2, css = ((web / n).read_text(encoding="utf-8") for n in ("tafel.js", "buehne.js", "buehne.css"))
    assert all(f"async {f}(group, form, isInstant" in js + (web / "modell.js").read_text(encoding="utf-8") for f in ("tafel", *BOARD_FORMS)) and {*SHAPES, "abbildung"} > set(BOARD_FORMS)  # abbildung nur mit einem Paper (papers.py)
    assert all(f"#tafel .f-{f} " in css for f in COLOURS) and "innerHTML" not in js + js2


# -- die weiteren Formen: Tabellen, Netze, Balken, Skizzen ... (board.py) ---------------------------------------------------
NETZ = {"form": "netz", "knoten": [{"id": k, "text": k} for k in "abcd"]}


def test_ein_kreislauf_wird_ein_kreis_und_eine_kette_eine_reihe():
    kreis = prepare_shape({**NETZ, "kanten": [{"von": a, "nach": b} for a, b in ("ab", "bc", "cd", "da")]})
    kette = prepare_shape({**NETZ, "kanten": [{"von": a, "nach": b} for a, b in ("ab", "bc", "cd")]})
    mitte = lambda k: (k["l"] + k["b"] / 2, k["o"] + k["h"] / 2)  # noqa: E731
    x, y = zip(*map(mitte, kreis["kaesten"]))
    assert y[0] < y[1] < y[2] and x[3] < x[0] < x[1]  # oben anfangen, im Uhrzeigersinn
    x, y = zip(*map(mitte, kette["kaesten"]))
    assert list(x) == sorted(x) and max(y) - min(y) < 0.1


def test_worte_am_pfeil_haben_platz_zwischen_den_kaesten():
    g = prepare_shape({"form": "netz", "knoten": [{"id": "a"}, {"id": "b"}], "kanten": [{"von": "a", "nach": "b", "text": "ein ziemlich langes Wort"}]})
    a, b, w = *g["kaesten"], g["wege"][0]
    assert a["l"] + a["b"] <= w["tx"] - w["tb"] / 2 and w["tx"] + w["tb"] / 2 <= b["l"]


def test_drei_nachrichten_zwischen_zweien_sind_ein_gespraech():
    g = prepare_shape({"form": "netz", "knoten": [{"id": "c", "text": "Client"}, {"id": "s", "text": "Server"}],
                 "kanten": [{"von": "c", "nach": "s", "text": "SYN"}, {"von": "s", "nach": "c", "text": "SYN-ACK"}, {"von": "c", "nach": "s", "text": "ACK"}]})
    hoehen = [w["a"][1] for w in g["wege"]]
    assert len(g["faeden"]) == 2 and hoehen == sorted(hoehen) and g["wege"][1]["a"][0] > g["wege"][1]["b"][0]


def test_doppelte_pfeile_werden_einer_mit_beiden_worten():
    g = prepare_shape({**NETZ, "kanten": [{"von": "a", "nach": "b", "text": "wählt"}, {"von": "a", "nach": "b", "text": "kontrolliert"}, {"von": "b", "nach": "c"}]})
    assert [w["text"] for w in g["wege"]] == ["wählt, kontrolliert", ""]


def test_unverbundene_und_auf_sich_zeigende_knoten():
    g = prepare_shape({**NETZ, "kanten": [{"von": "a", "nach": "a"}, {"von": "b", "nach": "c"}, {"von": "b", "nach": "d"}]})
    assert len(g["kaesten"]) == 4 and len(g["wege"]) == 2


@pytest.mark.parametrize("falsch,grund", [
    ({"form": "tabelle", "zeilen": [["nur Kopf"]]}, "Kopfzeile"), ({"form": "tabelle", "zeilen": [["a"] * 9] * 2}, "höchstens"), ({"form": "liste", "eintraege": [" "]}, "eintraege"),
    ({"form": "balken", "werte": [{"name": "a"}]}, "wert als Zahl"), ({"form": "anteile", "werte": [{"name": "a", "wert": -1}]}, "positive"),
    ({"form": "netz", "knoten": [{"id": "a"}], "kanten": [{"von": "a", "nach": "x"}]}, "unbekanntem Knoten 'x'"), ({"form": "feld"}, "zellen"), ({"form": "skizze"}, "teile"),
    ({"form": "skizze", "teile": [{"art": "kreis", "punkte": [[1, 1]]}]}, "braucht r"), ({"form": "skizze", "teile": [{"art": "linie", "punkte": [[1, 1]]}]}, "2 punkte"), ({"form": "code", "text": " "}, "code braucht"),
    ({"form": "anteile", "werte": [{"name": str(n), "wert": 1} for n in range(9)]}, "höchstens 8")])
def test_jede_absage_sagt_was_fehlt(falsch, grund):
    w, e = male(falsch)
    assert e["is_error"] and grund in e["content"]


def test_nichts_wird_still_weggelassen():
    assert len(prepare_shape({"form": "balken", "werte": [{"name": str(n), "wert": n} for n in range(12)]})["werte"]) == 12
    assert len(prepare_shape({"form": "liste", "eintraege": [str(n) for n in range(12)]})["eintraege"]) == 12
    assert prepare_shape({"form": "code", "text": "\n".join(f"zeile{n}" for n in range(30))})["zeilen"][-1] == "…"


def test_code_bleibt_wie_er_ist():
    g = prepare_shape({"form": "code", "text": "```c\nint f(int n_1) {\n\treturn *p & n_1^2;  // __x__\n}\n```", "hervor": ["z2", "z7"]})
    assert g["zeilen"] == ["int f(int n_1) {", "    return *p & n_1^2;  // __x__", "}"] and g["hervor"] == ["z2"]


@pytest.mark.parametrize("roh,soll", [
    ("int *p = &x;", "int *p = &x;"), ("max_runden", "max_runden"), ("**fett** und `code`", "fett und code"), ("$x^2$ -> \\alpha", "x² → α"), ("n!=6", "n! = 6"), ("x!=0", "x≠0"),
    ("a==b", "a==b"), ("5$ bis 10$", "5$ bis 10$"), ("x^{2n+1}", "x²ⁿ⁺¹"), ("👨\u200d👩\u200d👧", "👨\u200d👩\u200d👧"), ("<b>x</b>", "<b>x</b>"), ("a\x00b", "ab")])
def test_kurze_texte(roh, soll):
    assert clean(roh) == soll


def test_merksaetze_sind_lieber_breit_als_hoch():
    assert box_lines("Ziel der SNB: Inflation unter 2 %, aber über 0") == ["Ziel der SNB: Inflation", "unter 2 %, aber über 0"]
    assert box_lines("int x = 42; int *p = &x;") == ["int x = 42;", "int *p = &x;"]


def test_zahlen_an_balken():
    assert number_texts([4, 4.88], "CHF") == [(2, "4.00 CHF"), (2, "4.88 CHF")]
    assert number_texts([61, 0.5, 12000], "%") == [(0, "61%"), (1, "0.5%"), (0, "12’000%")]


def test_messwerte_werden_nicht_zur_kurve_erfunden():
    g = prepare_shape({"form": "graph", "kurven": [{"punkte": [[1, 1], [2, 2], [3, 2]]}, {"ausdruck": "x/2", "von": 0, "bis": 4}]})
    assert [(k["punkte"], k["linie"]) for k in g["kurven"]] == [(True, False), (False, True)]
    assert prepare_shape({"form": "graph", "kurven": [{"punkte": [[1, 1], [2, 2]]}]})["kurven"][0]["linie"] is True


def test_ellipse_passt_gedreht_ins_feld():
    g = prepare_shape({"form": "skizze", "teile": [{"art": "kreis", "punkte": [[50, 50]], "r": 30, "r2": 10, "winkel": 90}]})
    assert [round(v, 6) for v in g["box"]] == [40, 20, 20, 60]


@pytest.mark.parametrize("form,ja,nein", [
    ({"form": "tabelle", "zeilen": [["a", "b"], ["c", "d"]]}, ["z1", "s2", "2,1"], ["z3", "s3", "diag"]), ({**NETZ, "kanten": []}, ["a"], ["z1", "e"]),
    ({"form": "liste", "eintraege": ["a", "b"]}, ["z2"], ["z3", "s1"]), ({"form": "formel", "text": "x"}, [], ["z1"])])
def test_was_sich_hervorheben_laesst(form, ja, nein):
    g = prepare_shape(form)
    assert all(has_place(g, h) for h in ja) and not any(has_place(g, h) for h in [*nein, "z" + "9" * 5000, "<b>"])


def test_die_buehne_bringt_ihre_schrift_mit():
    from morph.overlay.stage import page
    s = page()
    assert s.count("data:font/woff2;base64,") == 2 and "{{HAND" not in s and "font-src data:" in s and "/*TAFEL*/" not in s and "https://fonts" not in s
    assert (configuration.ROOT / "morph" / "web" / "PatrickHand-OFL.txt").read_text(encoding="utf-8").count("SIL Open Font License")


TABELLE = {"form": "tabelle", "zeilen": [["Posten", "Januar"], ["Miete", "900"], ["Strom", "84"], ["Essen", "84"]]}


@pytest.mark.parametrize("form, genannt, stelle", [
    (TABELLE, ["Strom"], ["z3"]), (TABELLE, ["900"], ["2,2"]), (TABELLE, ["Januar"], ["1,2"]), (TABELLE, ["84"], []), (TABELLE, ["z2", "Wasser"], ["z2"]), ({"form": "liste", "eintraege": ["Teig ruhen lassen", "Backen"]}, ["Teig ruhen"], ["z1"]),
    ({"form": "balken", "werte": [{"name": "Wohnen", "wert": 3}, {"name": "Essen", "wert": 2}]}, ["Essen"], ["z2"]), ({"form": "code", "text": "a = 1\nif a:\n    b = 2"}, ["b = 2"], ["z3"]), ({**NETZ, "kanten": []}, ["<b>"], [])])
def test_eine_zeile_beim_text_genannt_trifft_immer_die_richtige(form, genannt, stelle):
    """24.12.: Die Kopfzeile zählte nicht mit, und die Hervorhebung lag eine Zeile daneben."""
    assert prepare_shape({**form, "hervor": genannt})["hervor"] == stelle


@pytest.mark.parametrize("wort", "Pro-gram-mier-schnitt-stel-le Netz-werk-be-schrei-bung Berg-stei-ger-schnur Kraft-fahr-zeug-haft-pflicht-ver-si-che-rung Zim-mer-pflan-zen-pfle-ge Ge-schwin-dig-keits-be-gren-zung "
                         "Ei-gen-schwin-gun-gen Bild-un-ter-schrif-ten Ent-wick-ler-werk-zeug Ver-wen-dungs-zweck Kon-fi-gu-ra-ti-ons-da-tei-en Grup-pen-nach-rich-ten Ab-was-ser-sys-tem Win-ter-rei-fen-wech-sel".split())
def test_getrennt_wird_nur_zwischen_silben(wort):
    """Vorher stand "Programmiersch-" über "nittstelle" und "haftp-" über "flicht": Von mehreren Mitlauten galt jeder zweite als Anfang einer Silbe."""
    from morph.overlay.board import _hyphen_position
    ganz, silben = wort.replace("-", ""), [len(wort[:i].replace("-", "")) for i, z in enumerate(wort) if z == "-"]
    for breite in range(9, len(ganz)):
        assert _hyphen_position(ganz, breite) in silben, (breite, ganz[:_hyphen_position(ganz, breite)])


def test_ein_langes_wort_wird_getrennt_statt_zerschnitten():
    """Vorher stand "Zertifizierungsst" über "elle", ohne Strich."""
    from morph.overlay.board import HYPHEN, wrap, joined_lines
    assert wrap("Zertifizierungsstelle", 17, 3) == ["Zertifizierungs" + HYPHEN, "stelle"]
    for wort, breite in (("Krankenversicherungsgesetz", 15), ("Unterhaltungselektronik", 14), ("Aufmerksamkeitsdefizitstörung", 12), ("Internationalization", 12)):
        z = wrap(wort, breite, 6)
        assert all(len(q) <= breite for q in z) and all(q.endswith(HYPHEN) and len(q) > 3 for q in z[:-1]) and joined_lines(z) == wort, z
    assert HYPHEN not in "".join(wrap("https://www.example.com/pfad/zu/etwas/langem", 15, 6))  # der Strich gehörte sonst zur Adresse
    g = prepare_shape({"form": "netz", "knoten": [{"id": "z", "text": "Zertifizierungsstelle"}, {"id": "b", "text": "Browser"}], "kanten": [{"von": "b", "nach": "z"}]})
    assert g["kaesten"][0]["zeilen"] == ["Zertifizierungsstelle"]  # hat es auf der Tafel Platz, bleibt es ganz
