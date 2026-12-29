"""Tafeln in wenigen festen Grössen, an einem ruhigen Ort (board_placement.py), und was der Nutzer danach mit ihnen tut (board_changes.py). Befund vom 23.12.: Jede neue Tafel stand 16 % rechts der Mitte, und jede war
anders gross, von 3 bis 53 % des Bildschirms."""
import itertools
import json
import time

import pytest

import attrappen as at
from morph.overlay import board_changes, board_placement
from morph.overlay.board_placement import SIZES, MARGIN, TASKBAR, inner_area, place_shapes
from morph.self_checks.self_test import MODEL
from morph.overlay.board import BOARD_FORMS, prepare_shape
from morph.language.understanding import understand
from morph.tools.toolbox import Toolbox
from test_alltag import antwort, bau, sagen  # noqa: F401
from test_kern import bau as tor

SCHIRME = [(1920, 1080), (1366, 768), (1708, 715), (1568, 980)]
LISTE = {"form": "liste", "name": "L", "eintraege": ["Milch holen", "Mail an Anna", "Sport um 18 Uhr"]}
LANG = {"form": "liste", "eintraege": ["Milch", "Brot vom Bäcker", "Tomaten", "Käse", "Eier", "Pasta", "Olivenöl", "Kaffee"]}
MERKE = {"form": "kasten", "name": "K", "text": "Passwort bis Freitag ändern"}
FORMEL = {"form": "formel", "text": "x_{n+1} = x_n - \\frac{f(x_n)}{f'(x_n)}"}
TABELLE = {"form": "tabelle", "name": "T", "text": "Verkehr", "zeilen": [["Weg", "Zeit", "Preis"], ["Velo", "25 Min", "0"], ["Zug", "18 Min", "4.40"], ["Auto", "22 Min", "9"]]}
NETZ = {"form": "netz", "name": "N", "knoten": [{"id": "a", "text": "Meer"}, {"id": "b", "text": "Wolken"}, {"id": "c", "text": "Regen"}], "kanten": [{"von": "a", "nach": "b"}, {"von": "b", "nach": "c"}, {"von": "c", "nach": "a"}]}
GRAPH = {"form": "graph", "kurven": [{"ausdruck": "x^2-2", "von": -1, "bis": 3}]}
ALLE = {"streifen": [MERKE, FORMEL], "notiz": [LISTE], "spalte": [LANG], "mittel": [TABELLE, NETZ, GRAPH], "gross": [MODEL]}


def feld(f): return f["x"], f["y"], f["x2"], f["y2"]
def trifft(a, b): return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
def lege(*formen, schirm=(1920, 1080), titel="", **kw): return place_shapes([{"form": "tafel", "text": titel}, *(prepare_shape(f) for f in formen)], *schirm, foot=max(86, round(0.16 * schirm[1]) - 60), **kw)
def da(w): return {f.get("name") or f["form"]: f for _, _, f in w.drawings if "marke" not in f}
def gesendet(w, art): return [p for p in w.stage.post if p["art"] == art]


# -- Wie gross, und wo ----------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("schirm", SCHIRME)
def test_dieselbe_art_tafel_kommt_gleich_gross_an_denselben_ort(schirm):
    b, h = schirm
    felder = {}
    for groesse, formen in ALLE.items():
        for f, titel in itertools.product(formen, ("", "Titel")):
            t, i = lege(f, schirm=schirm, titel=titel)
            if groesse == t["groesse"]:  # mit einer Titelzeile braucht ein Merksatz die nächste Grösse
                felder.setdefault(groesse, set()).add(feld(t))
            q = inner_area(t)
            assert q[0] - 2 <= i["x"] and q[1] - 2 <= i["y"] and i["x2"] <= q[2] + 2 and i["y2"] <= q[3] + 2  # der Inhalt hat darin Platz
            assert t["x"] >= MARGIN and t["y"] >= MARGIN and t["x2"] <= b - MARGIN and t["y2"] <= h - TASKBAR
    assert set(felder) == set(ALLE) and all(len(v) == 1 for v in felder.values())
    for groesse, ((l, o, r, u),) in felder.items():
        assert abs((o + u) / 2 - (h - TASKBAR) / 2) <= 0.03 * h, groesse
        if groesse in board_placement.AT_THE_EDGE:
            assert r == b - MARGIN
        else:
            assert abs((l + r) / 2 - b / 2) <= 1
    if b / h > 1.7:  # auf dem Breitbild stehen eine Notiz und eine Erklärung nebeneinander, ohne dass eine ausweicht
        assert next(iter(felder["gross"]))[2] < next(iter(felder["notiz"]))[0]


def test_auf_jedem_bildschirm_dieselbe_wahl_und_dasselbe_verhaeltnis():
    for f in (MERKE, LISTE, LANG, TABELLE, NETZ, MODEL):
        tafeln = [(lege(f, schirm=s, titel="T")[0], s) for s in SCHIRME]
        assert len({t["groesse"] for t, _ in tafeln}) == 1
        assert len({round((t["x2"] - t["x"]) / (t["y2"] - t["y"]), 1) for t, _ in tafeln}) == 1


def test_eine_erklaerung_ist_immer_gross_auch_wenn_sie_kurz_beginnt(monkeypatch):
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    felder = set()
    for formen in ([MERKE], [FORMEL, GRAPH], [TABELLE, LISTE, MERKE]):
        w = tor()
        assert "is_error" not in w.run_round([at.ruf("erklaere", titel="T", frage="Klar?", schritte=[{"satz": f"Satz {i}.", "formen": [f]} for i, f in enumerate(formen)])])[0]
        felder.add(feld(da(w)["tafel"]))
    assert len(felder) == 1


# -- Worauf er zeigt, bleibt frei -------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("schirm", SCHIRME)
@pytest.mark.parametrize("wo", [(0.45, 0.44, 0.57, 0.51), (0.1, 0.1, 0.2, 0.15), (0.8, 0.45, 0.95, 0.5), (0.3, 0.8, 0.4, 0.84), (0.62, 0.3, 0.7, 0.36)])
@pytest.mark.parametrize("form", ["kreis", "rahmen", "pfeil"])
def test_die_tafel_verdeckt_nie_worauf_sie_zeigt(schirm, wo, form):
    """Vorher lag der Kreis um den Knopf mitten auf der Liste, und der Knopf darunter war nicht zu sehen."""
    zeiger = {"form": form, **{k: round(v * g) for k, v, g in zip(("x", "y", "x2", "y2"), wo, (*schirm, *schirm))}}
    for formen in ([LISTE], [LISTE, NETZ], [MODEL]):
        t, *inhalt, z = lege(*formen, zeiger, schirm=schirm)
        spitze = (z["x2"] - 60, z["y2"] - 30, z["x2"] + 60, z["y2"] + 30)
        assert not trifft(feld(t), spitze if form == "pfeil" else feld(z)) and feld(z) == feld(zeiger), (t["groesse"], feld(t))
        assert all(f["y2"] - f["y"] > 0 and trifft(feld(t), feld(f)) for f in inhalt)


def test_zeigt_ein_spaeterer_schritt_unter_die_tafel_geht_sie_zur_seite(monkeypatch):
    """Im Strom kennt er am Anfang nur den ersten Schritt."""
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    w = tor()
    w.new_task()
    b, h = w.view.image_width, w.view.image_height
    schritte = [{"satz": "So hängt es zusammen.", "formen": [NETZ]}, {"satz": "Und hier stellen Sie es um.", "formen": [{"form": "kreis", "x": b // 2 - 50, "y": h // 2, "x2": b // 2 + 50, "y2": h // 2 + 30}]}]
    w.explain_further(schritte[:1], "T", "", False, 0)
    mitte = feld(da(w)["tafel"])
    assert trifft(mitte, feld(schritte[1]["formen"][0]))
    w.explain_further(schritte, "T", "", False, 1)
    neu = da(w)
    assert not trifft(feld(neu["tafel"]), feld(schritte[1]["formen"][0])) and trifft(feld(neu["tafel"]), feld(neu["N"]))
    assert [f["form"] for p in gesendet(w, "marken") for f in p["setze"]] == ["kreis"]  # ein Kreis am Programm, nicht auf der Tafel
    reihe = [p["art"] for p in w.stage.post]
    assert reihe.index("verlege") < reihe.index("marken")


def test_kreist_er_etwas_im_programm_ein_geht_eine_stehende_tafel_zur_seite():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, TABELLE])
    t = da(w)["tafel"]
    daneben = {"form": "kreis", "x": t["x2"] - 140, "y": t["y"] + 26, "x2": t["x2"] - 70, "y2": t["y"] + 51}  # rechts vom Titel, wo auf ihr nichts steht: Er meint, was darunter liegt
    w._w_zeichne([daneben])
    assert not trifft(feld(da(w)["tafel"]), feld(daneben)) and gesendet(w, "marken")
    x = da(w)["T"]
    w.stage.post.clear()
    w._w_zeichne([{"form": "kreis", "x": x["x"] + 20, "y": x["y"] + 30, "x2": x["x"] + 90, "y2": x["y"] + 60}])  # auf der Tabelle selbst: Den meint er auch
    assert not gesendet(w, "marken") and not gesendet(w, "verlege") and gesendet(w, "zeichne")


def test_auch_das_vergroesserte_bild_neben_der_stelle_bekommt_platz():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, TABELLE])
    t, a = da(w)["tafel"], w.view
    stelle = {"form": "unterstrich", "x": 20, "y": 40, "x2": 160, "y2": 40}
    bild = [t["x"] - 60, t["y"] + 40, t["x"] + 80, t["y"] + 140]  # nur das Bild daneben läge auf ihr, nicht die Stelle
    assert not trifft(feld(t), [20, 10, 160, 70]) and trifft(feld(t), bild)
    ort = [*a.to_screen(*bild[:2]), *a.to_screen(*bild[2:])]
    w._set_marks([stelle], [{**stelle, "lupe": {"bild": "", "ort": ort}}], 60.0, False)
    assert not trifft(feld(da(w)["tafel"]), bild) and not trifft(feld(da(w)["tafel"]), [20, 10, 160, 70])


# -- Auf Zuruf ------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, was", [
    ("Mach das grösser", "groesser"), ("Mach das bitte ein bisschen grösser", "groesser"), ("Kannst du das grösser machen?", "groesser"), ("Grösser", "groesser"), ("Noch grösser", "groesser"), ("Das ist zu klein", "groesser"),
    ("Ich kann das kaum lesen, mach das grösser", "groesser"), ("Mach das Modell grösser", "groesser"), ("Vergrösser das bitte", "groesser"), ("Kannst du die Zeichnung etwas verkleinern", "kleiner"), ("Enlarge it", "groesser"), ("Kleiner", "kleiner"), ("Mach es wieder kleiner", "kleiner"), ("Nutz den ganzen Bildschirm", "ganz"),
    ("Kannst du den ganzen Bildschirm nutzen", "ganz"), ("Mach das Vollbild", "ganz"), ("Zentrier die Tafel", "mitte"), ("Schieb das in die Mitte", "mitte"), ("In die Mitte", "mitte"), ("Schieb es nach unten links", "unten links"),
    ("Wieder wie vorher", "vorher"), ("Mach es wieder so wie es vorher war", "vorher"),
    ("Make it bigger", "groesser"), ("Can you make that a bit bigger", "groesser"), ("That's too small", "groesser"), ("Smaller", "kleiner"), ("Use the whole screen", "ganz"), ("Make it full screen", "ganz"), ("Center the board", "mitte"),
    ("Move it to the middle", "mitte"), ("Move that to the right", "rechts"), ("Back to how it was", "vorher"), ("Put it back the way it was", "vorher")])
def test_die_saetze_die_man_wirklich_sagt(satz, was):
    b = understand(satz)
    assert (b.kind, b.parts) == ("tafel", ("das", was))


@pytest.mark.parametrize("satz", ["Mach die Schrift grösser", "Mach das Fenster grösser", "Schieb Chrome in die Mitte", "Nutz den ganzen Bildschirm für Chrome", "Mach das grösser und fett", "Mach das Bild grösser", "Vollbild",
                                  "Mach das Vollbild aus", "Wie vorhin", "Mach es nochmal wie vorhin", "Mach wie vorher weiter", "Schieb das Fenster nach links", "Mach den Text grösser", "Make the font bigger", "Zoom in", "Vergrösser den Text", "Vergrösser das Bild im Dokument"])
def test_was_etwas_anderes_meint_bleibt_wie_es_war(satz):
    assert understand(satz).kind != "tafel"


def test_ohne_tafel_heisst_der_satz_was_er_immer_hiess(bau):  # noqa: F811
    d = bau()
    for satz in ("Mach das grösser", "In die Mitte", "Kleiner", "Wieder wie vorher", "Nutz den ganzen Bildschirm"):
        d.claude.antworten, vorher = [antwort("Erledigt.")], len(d.claude.auftraege)
        sagen(d, satz)
        assert d.claude.auftraege[vorher:] == [satz]


def test_mit_tafel_geht_es_sofort_und_ohne_claude(bau):  # noqa: F811
    d = bau()
    w = d.tools
    w.new_image()
    w._w_zeichne([{"form": "tafel", "text": "T"}, LISTE], dauer_s=300)
    zuerst, breite = feld(da(w)["tafel"]), []
    for satz in ("Mach das grösser", "Noch grösser", "Nutz den ganzen Bildschirm"):
        sagen(d, satz)
        t = da(w)["tafel"]
        breite.append(t["x2"] - t["x"])
    assert breite == sorted(set(breite)) and breite[0] > zuerst[2] - zuerst[0] and d.claude.auftraege == []
    sagen(d, *["Wieder wie vorher"] * 3)
    assert all(abs(a - b) <= 2 for a, b in zip(feld(da(w)["tafel"]), zuerst)) and d.claude.auftraege == []
    d.claude.antworten = [antwort("Erledigt.")]
    sagen(d, "Wieder wie vorher")  # nichts mehr zurückzunehmen: Dann meint er etwas anderes
    assert d.claude.auftraege == ["Wieder wie vorher"]


def test_eine_notiz_von_gestern_ist_mit_mach_das_groesser_nicht_gemeint():
    w = tor()
    w._w_zeichne([MERKE], bleiben=True)
    assert w.means_board_now()
    w.drawings = [(z[0] - 4000, z[1], z[2]) for z in w.drawings]
    assert not w.means_board_now()
    t = da(w)["tafel"]
    w.hands.cursor = lambda: w.view.to_screen(t["x"] + 5, t["y"] + 5)  # die Maus liegt darauf
    assert w.means_board_now()


def test_zeigte_er_seither_auf_eine_stelle_meint_mach_das_groesser_die():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, LISTE], dauer_s=300)
    assert w.means_board_now()
    w.remember_shown("Der Preis beträgt 48 Franken", "Es kostet 48 Franken.")
    assert not w.means_board_now()  # Claude ist dran und zeigt dieselbe Stelle mit gross: true
    assert w.change_board("groesser") and w.means_board_now()  # danach ging es wieder um die Tafel


@pytest.mark.parametrize("formen", [[LISTE], [{"form": "tafel", "text": "T"}, TABELLE], [NETZ, LISTE], [MODEL]])
def test_groesser_heisst_dass_auch_der_inhalt_waechst(formen):
    w = tor()
    w._w_zeichne(formen, dauer_s=300)
    hoch = lambda: [f["gr"] for f in da(w).values() if f["form"] in BOARD_FORMS]  # noqa: E731  so gross ist geschrieben
    stufen = [hoch()]
    while w.change_board("groesser"):
        stufen.append(hoch())
        t, inhalt = da(w)["tafel"], [f for f in da(w).values() if f["form"] in BOARD_FORMS]
        assert feld(t)[0] >= MARGIN and feld(t)[2] <= w.view.image_width - MARGIN and all(t["x"] < f["x"] and t["y"] < f["y"] and f["x2"] < t["x2"] and f["y2"] < t["y2"] for f in inhalt)
        assert not any(trifft(feld(a), feld(b)) for a, b in itertools.combinations(inhalt, 2))
    assert len(stufen) >= 2 and all(b > 0.93 * a for vor, nach in zip(stufen, stufen[1:]) for a, b in zip(vor, nach))  # neben einem Bild wächst der Text nur wenig
    assert all(max(b / a for a, b in zip(vor, nach)) > 1.1 for vor, nach in zip(stufen, stufen[1:]))
    for _ in stufen[1:]:
        assert w.change_board("kleiner")
    assert not gesendet(w, "zeichne")[1:]  # nichts wurde neu gezeichnet


def test_groesser_mitten_in_der_erklaerung_gilt_auch_fuer_das_was_noch_kommt(monkeypatch):
    w, n = tor(), []

    def sprich(self, satz, mindestens):
        n.append(satz)
        if len(n) == 2:
            assert self.change_board("ganz")
    monkeypatch.setattr(Toolbox, "_speak_and_wait", sprich)
    schritte = [{"satz": f"Satz {i}.", "formen": [{**f, "name": f"F{i}"}]} for i, f in enumerate([FORMEL, TABELLE, LISTE, MERKE, NETZ, GRAPH, LISTE])]  # zwei Seiten
    assert "is_error" not in w.run_round([at.ruf("erklaere", titel="T", frage="Klar?", schritte=schritte)])[0]
    tafeln = [f for p in gesendet(w, "zeichne") for f in p["formen"] if f["form"] == "tafel"]
    ganz = [*w.view.to_screen(MARGIN, MARGIN), *w.view.to_screen(w.view.image_width - MARGIN, w.view.image_height - TASKBAR)]
    assert len(tafeln) == 2 and all(abs(a - b) <= 3 for a, b in zip(feld(tafeln[1]), ganz))  # die nächste Seite steht genauso da
    t, inhalt = da(w)["tafel"], [f for f in da(w).values() if f["form"] in BOARD_FORMS]
    assert inhalt and all(t["x"] < f["x"] and t["y"] < f["y"] and f["x2"] < t["x2"] and f["y2"] < t["y2"] for f in inhalt) and not any(trifft(feld(a), feld(b)) for a, b in itertools.combinations(inhalt, 2))


# -- Mit der Maus -------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_mit_der_maus_gelegt_weiss_es_das_hauptprogramm_und_zeichnet_dort_weiter():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, NETZ], dauer_s=300)
    t, n = da(w)["tafel"], da(w)["N"]
    w.stage.post.clear()
    k = [*w.view.to_screen(t["x"] - 100, t["y"] + 20), *w.view.to_screen(t["x"] - 100 + 1.2 * (t["x2"] - t["x"]), t["y"] + 20 + 1.2 * (t["y2"] - t["y"]))]
    assert w.board_was_dragged(t["nr"], k) and not gesendet(w, "verlege")  # auf der Bühne steht sie schon so
    t2, n2 = da(w)["tafel"], da(w)["N"]
    assert abs(t2["x"] - t["x"] + 100) <= 1 and abs((n2["x2"] - n2["x"]) / (n["x2"] - n["x"]) - 1.2) < 0.01
    assert abs((n2["x"] - t2["x"]) - 1.2 * (n["x"] - t["x"])) <= 2
    assert w.board_was_changed() and w.change_board("vorher") and all(abs(a - b) <= 2 for a, b in zip(feld(da(w)["tafel"]), feld(t)))
    assert not w.board_was_dragged("f99", k)


def test_eine_selbst_gestellte_tafel_waechst_nicht_von_selbst():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, NETZ], dauer_s=300)
    w.change_board("kleiner")
    vorher = feld(da(w)["tafel"])
    w._w_zeichne([TABELLE])
    assert feld(next(f for _, _, f in w.drawings if f["form"] == "tafel" and f["text"] == "T")) == vorher


# -- Was sonst noch gelten muss ----------------------------------------------------------------------------------------------------------------------------------------------
def test_notiz_und_erklaerung_stehen_nebeneinander(monkeypatch):
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    w = tor()
    w._w_zeichne([MERKE], bleiben=True)
    w.run_round([at.ruf("erklaere", titel="T", frage="Klar?", schritte=[{"satz": "Eins.", "formen": [NETZ]}])])
    notiz, gross = [f for _, _, f in w.drawings if f["form"] == "tafel"]
    assert not trifft(feld(notiz), feld(gross)) and gross["groesse"] == "gross"


def test_verlege_nennt_jeder_zeichnung_ihren_weg_in_echten_pixeln():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, LISTE, MERKE], dauer_s=300)
    vorher = {f["nr"]: [*w.view.to_screen(f["x"], f["y"]), *w.view.to_screen(f["x2"], f["y2"])] for f in da(w).values()}
    w.change_board("groesser")
    p = gesendet(w, "verlege")[-1]
    json.dumps(p)
    for f in da(w).values():
        if f["form"] == "tafel":
            assert p["nr"] == f["nr"] and p["k"] == [*w.view.to_screen(f["x"], f["y"]), *w.view.to_screen(f["x2"], f["y2"])]
            continue
        s, dx, dy = p["je"][f["nr"]]
        a = vorher[f["nr"]]
        assert [round(s * a[0] + dx), round(s * a[1] + dy)] == pytest.approx(w.view.to_screen(f["x"], f["y"]), abs=3) and round(s * a[2] + dx) == pytest.approx(w.view.to_screen(f["x2"], 0)[0], abs=3)


def test_zurueck_ist_wirklich_zurueck():
    for u in ((1.5, -20.0, 7.0), (0.4, 300.0, -80.0)):
        assert board_changes.one_after_another(board_changes.inverse(u), u) == pytest.approx((1.0, 0.0, 0.0))
    assert set(board_placement.LADDER) | {"spalte"} == set(SIZES)


def test_eine_veraenderte_tafel_bleibt_noch_eine_weile():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, LISTE])
    w.drawings = [(z[0] - 55, z[1], z[2]) for z in w.drawings]
    w.change_board("groesser")
    assert all(z[1] - (time.monotonic() - z[0]) > 55 for z in w.drawings) and gesendet(w, "halte")


def test_eine_notiz_die_bleiben_soll_ist_fuer_sich():
    """Zwei Notizen sind zwei Notizen, und was danach gezeichnet wird, kommt nicht auf den Einkaufszettel."""
    w = tor()
    w._w_zeichne([MERKE], bleiben=True)
    w._w_zeichne([{**MERKE, "name": "K2", "text": "Velo flicken"}], bleiben=True)
    a, b = [f for _, _, f in w.drawings if f["form"] == "tafel"]
    assert a["groesse"] == b["groesse"] == "streifen" and not trifft(feld(a), feld(b)) and a["x"] == b["x"]  # untereinander am Rand
    w._w_zeichne([NETZ])
    assert [f["groesse"] for _, _, f in w.drawings if f["form"] == "tafel"] == ["streifen", "streifen", "mittel"] and not gesendet(w, "verlege")


def test_was_auf_eine_kleine_tafel_dazukommt_laesst_sie_stufe_um_stufe_wachsen():
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "T"}, LISTE])
    groessen = [da(w)["tafel"]["groesse"]]
    for i, f in enumerate([FORMEL, NETZ, TABELLE]):
        w._w_zeichne([{**f, "name": f"D{i}"}])
        groessen.append(da(w)["tafel"]["groesse"])
        t, inhalt = da(w)["tafel"], [q for q in da(w).values() if q["form"] in BOARD_FORMS]
        assert len(inhalt) == i + 2 and all(t["x"] < q["x"] and t["y"] < q["y"] and q["x2"] < t["x2"] and q["y2"] < t["y2"] for q in inhalt) and not any(trifft(feld(p), feld(q)) for p, q in itertools.combinations(inhalt, 2))
    assert groessen[0] == "notiz" and groessen[1] in ("notiz", "mittel") and groessen[2] == "mittel" and groessen[-1] in ("mittel", "gross")  # sie wächst erst, wenn auch zusammengerückt kein Platz mehr ist


def test_die_naechste_seite_steht_auch_im_strom_so_da_wie_er_sie_gestellt_hat(monkeypatch):
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    w = tor()
    w.new_task()
    schritte = [{"satz": f"Satz {i}.", "formen": [{**f, "name": f"F{i}"}]} for i, f in enumerate([GRAPH, NETZ, TABELLE, LANG, GRAPH, NETZ, TABELLE])]
    felder = []
    for i in range(len(schritte)):
        w.explain_further(schritte[:i + 1], "T", "", False, i)
        if i == 0:
            assert w.change_board("ganz")
            ganz = feld(da(w)["tafel"])
        felder.append((da(w)["tafel"]["nr"], feld(da(w)["tafel"])))
        t = da(w)["tafel"]
        assert all(t["x"] < q["x"] and t["y"] < q["y"] and q["x2"] < t["x2"] and q["y2"] < t["y2"] for q in da(w).values() if q["form"] in BOARD_FORMS)
    assert len({nr for nr, _ in felder}) >= 2 and {f for _, f in felder} == {ganz}
