"""Der Inhalt einer Tafel ordnet sich nach ihrem Platz (board_arrangement.py): schmal untereinander, breit nebeneinander, gross mit Einzelheiten."""
import itertools
import json
import random
import re
import subprocess
import time

import pytest

from morph.overlay import board_arrangement as e
from morph.common import configuration
from morph.overlay.board_placement import arranged
from morph.overlay.board import prepare_shape
from test_alltag import bau, fertig, karten  # noqa: F401
from test_karten_wichtig import wie_am_pc
from platform_support import needs_node  # noqa: E402

LISTE = {"form": "liste", "name": "L", "text": "Was sie braucht", "eintraege": ["Zucker als Nahrung für die Hefe", "Wärme zwischen 25 und 35 Grad, sonst schläft sie ein", "Wenig Sauerstoff"]}
NETZ = {"form": "netz", "name": "N", "knoten": [{"id": "z", "text": "Zucker"}, {"id": "h", "text": "Hefe"}, {"id": "a", "text": "Alkohol"}, {"id": "c", "text": "CO2"}], "kanten": [{"von": "z", "nach": "h", "text": "nährt"}, {"von": "h", "nach": "a"}, {"von": "h", "nach": "c"}]}
FORMEL = {"form": "formel", "name": "F", "text": "s = \\frac{v^2}{2a}"}
RECHNUNG = {"form": "formel", "name": "R", "text": "n! = n (n-1)! = n (n-1) (n-2)! = \\prod_{k=1}^{n} k"}
GRAPH = {"form": "graph", "name": "G", "kurven": [{"ausdruck": "x^2", "von": 0, "bis": 5}], "marken": [{"x": 2, "y": 4, "text": "4"}]}
TABELLE = {"form": "tabelle", "name": "T", "zeilen": [["Weg", "Dauer", "Preis im Monat"], ["Velo", "25 Minuten", "0 Franken"], ["Auto", "22 Minuten bei wenig Verkehr", "240 Franken mit Parkplatz"]]}
ZEIT = {"form": "zeitstrahl", "name": "Z", "text": "Raumfahrt", "werte": [{"name": str(j), "text": t} for j, t in ((1957, "Sputnik, der erste Satellit"), (1961, "Gagarin umrundet die Erde"), (1969, "Mondlandung"), (1998, "Raumstation"), (2021, "Webb startet"))]}
BALKEN = {"form": "balken", "name": "B", "einheit": "kWh", "werte": [{"name": "Kühlschrank", "wert": 180}, {"name": "Licht", "wert": 60}]}
ANTEILE = {"form": "anteile", "name": "A", "werte": [{"name": "Miete", "wert": 1200}, {"name": "Essen", "wert": 480}, {"name": "Rest", "wert": 320}]}
CODE = {"form": "code", "name": "C", "text": "def fakultaet(n):\n    if n <= 1:  # hier hört es auf, sonst liefe es ewig\n        return 1\n    return n * fakultaet(n - 1)"}
FELD = {"form": "feld", "name": "S", "zellen": list("abcdefgh"), "zeiger": [{"index": 5, "text": "hier"}]}
MERKE = {"form": "kasten", "name": "K", "text": "Ohne Sauerstoff wird aus Zucker Alkohol"}
MATRIX = {"form": "matrix", "name": "M", "text": "A =", "zeilen": [["1", "2"], ["3", "4"]]}
SKIZZE = {"form": "skizze", "name": "Q", "teile": [{"art": "kreis", "punkte": [[50, 50]], "r": 30, "text": "Erde"}, {"art": "pfeil", "punkte": [[0, 0], [30, 30]], "text": "Licht"}]}
MODELL = {"form": "modell", "name": "3D", "text": "Haus", "teile": [{"art": "quader", "text": "Haus", "punkte": [[-20, 0, -15], [20, 25, 15]]}, {"art": "zylinder", "text": "Turm", "punkte": [[25, 0, 0], [25, 40, 0]], "r": 5}]}
ALLE = [LISTE, NETZ, FORMEL, RECHNUNG, GRAPH, TABELLE, ZEIT, BALKEN, ANTEILE, CODE, FELD, MERKE, MATRIX, SKIZZE, MODELL]
SCHMAL, BREIT, GROSS = (336, 560), (760, 420), (1160, 700)


def lege(formen, w, h, titel="Titel", mehr=None):
    f = [prepare_shape(q) for q in formen]
    e.add_details(mehr, f)
    return arranged({"form": "tafel", "text": titel}, (0, 0, w, h), e.Arrangement(f, titel), 1.0)


def felder(formen): return [(f["x"], f["y"], f["x2"], f["y2"]) for f in formen]


def test_schmal_untereinander_breit_nebeneinander():
    (n, l), (n2, l2) = lege([NETZ, LISTE], *SCHMAL)[1], lege([NETZ, LISTE], *BREIT)[1]
    assert n["y2"] <= l["y"] or l["y2"] <= n["y"]
    assert l2["x2"] < n2["x"] and l2["links"]  # der Text links, das Bild rechts, auch wenn Claude das Bild zuerst nannte
    titel = lege([NETZ, LISTE], *BREIT)[0]
    assert titel["plan"][0] == 2 and n2["y"] < titel["titelfeld"][1] + titel["titelfeld"][3]  # der Titel steht über dem Text, und das Bild hat die ganze Höhe


@pytest.mark.parametrize("formen", [[f] for f in ALLE] + [[LISTE, GRAPH], [FORMEL, GRAPH, TABELLE], [MODELL, LISTE], [CODE, FELD, RECHNUNG], [ZEIT, ANTEILE], [MERKE, NETZ, LISTE, FORMEL]], ids=lambda f: "+".join(q["name"] for q in f))
def test_alles_bleibt_darauf_und_nichts_ueberdeckt_sich(formen):
    for (w, h), titel in itertools.product((SCHMAL, BREIT, GROSS, (420, 330), (1500, 850)), ("", "Ein Titel, der auch einmal etwas länger ist")):
        t, da = lege(formen, w, h, titel)
        kaesten = felder(da) + ([(*t["titelfeld"][:2], t["titelfeld"][0] + t["titelfeld"][2], t["titelfeld"][1] + t["titelfeld"][3])] if titel else [])
        for l, o, r, u in kaesten:
            assert l >= 27 and o >= 25 and r <= w - 26 and u <= h - 24, (w, h, t["plan"])
        for a, b in itertools.combinations(kaesten, 2):
            assert a[2] <= b[0] + 1 or b[2] <= a[0] + 1 or a[3] <= b[1] + 1 or b[3] <= a[1] + 1, (w, h, t["plan"])


@pytest.mark.parametrize("form", ALLE, ids=lambda f: f["name"])
def test_jede_fassung_sagt_dasselbe(form):
    """Kürzere Zeilen, ein anderer Aufbau, aber kein Wort fehlt."""
    from morph.overlay.board import words_on
    f = prepare_shape(form)
    alle = lambda g: sorted("".join(words_on({k: v for k, v in g.items() if k not in ("ur", "teile")})).replace(" ", ""))  # noqa: E731
    fassungen = e.versions_of(f)
    for n, neu in enumerate(fassungen):
        g = e.in_version(f, n, neu)
        assert alle(g) == alle(f), (n, neu)
        assert e.original_shape(g) == f and g["mass"][0] > 0 and g["mass"][1] > 0
    if form in (LISTE, NETZ, RECHNUNG, TABELLE, ZEIT, BALKEN, ANTEILE, CODE, FELD, MERKE):
        assert len(fassungen) > 1 and min(q["mass"][0] for q in fassungen) < 0.9 * f["mass"][0]  # es gibt eine für schmale Tafeln


def test_einzelheiten_nur_wenn_sie_gross_ist():
    mehr = [{"zu": "N", "an": "h", "text": "ein Pilz, der ohne Luft lebt"}, {"text": "Bier: 4 bis 8 Tage"}, {"zu": "gibtsnicht", "text": "zur letzten Form"}, {"text": " "}, {"an": "z2", "text": "über 40 Grad stirbt sie"}]
    for groesse, da_ in ((SCHMAL, False), (BREIT, False), (GROSS, True)):
        da = lege([NETZ, LISTE], *groesse, mehr=mehr)[1]
        assert any("notizen" in f for f in da) is da_, groesse
    netz, liste = lege([NETZ, LISTE], *GROSS, mehr=mehr)[1]
    assert [q["zeilen"][0] for q in netz["notizen"]["n"]] == ["Hefe"] and netz["notizen"]["n"][0]["kopf"] == 1  # wovon die Rede ist
    assert liste["notizen"]["wo"] == "neben" and [q["an"] for q in liste["notizen"]["n"]] == ["", "", "z2"]


def test_eine_stelle_nennt_claude_auch_beim_namen():
    """So schrieb es Opus wirklich (24.12.): an: "Netzentgelte" statt "z2"."""
    for form, an, soll in ((ANTEILE, "Essen", "z2"), (BALKEN, "kühlschrank", "z1"), (NETZ, "Hefe", "h"), (NETZ, "z", "z"), (TABELLE, "Auto", "z3"), (LISTE, "Wärme zwischen 25", "z2"), (ZEIT, "1969", "z3"), (GRAPH, "4", "m1"), (LISTE, "Mond", ""), (FORMEL, "v", "")):
        f = [prepare_shape(form)]
        e.add_details([{"zu": form["name"], "an": an, "text": "dazu"}], f)
        assert f[0]["mehr"] == [{"an": soll, "text": "dazu"}], (form["name"], an)


def test_ohne_einzelheiten_steht_alles_genau_gleich():
    """Sie sind nie nötig und machen nichts kleiner, solange sie nicht zu sehen sind."""
    for groesse in (SCHMAL, BREIT):
        assert felder(lege([NETZ, LISTE], *groesse)[1]) == felder(lege([NETZ, LISTE], *groesse, mehr=[{"text": "Bier"}])[1])


def test_an_der_grenze_springt_es_nicht_hin_und_her():
    t = e.Arrangement([prepare_shape(f) for f in (NETZ, LISTE)], "Gärung")
    wechsel, jetzt = 0, -1
    for i in range(400):
        w = 560 + (3 if i % 2 else -3)  # eine zittrige Hand
        nr, _ = t.best_plan(w, 430, jetzt, 300_000)
        wechsel, jetzt = wechsel + (nr != jetzt), nr
    assert wechsel <= 2


def test_es_dauert_nicht():
    """Der erste Strich wartet darauf."""
    formen = [prepare_shape(f) for f in (NETZ, LISTE, GRAPH, TABELLE, FORMEL, MERKE)]
    t0 = time.perf_counter()
    t = e.Arrangement(formen, "Titel")
    t.best_plan(1000, 600)
    assert time.perf_counter() - t0 < 0.25


@needs_node
def test_die_buehne_rechnet_genau_gleich():
    """Zieht er an der Ecke, rechnet web/tafel.js selbst. Rechnete sie anders, ruckte es beim Anfassen und beim Loslassen."""
    js = re.search(r"const LAYOUT = \(\(\) => \{.*?\n\}\)\(\);", (configuration.ROOT / "morph" / "web" / "tafel.js").read_text(encoding="utf-8"), re.S)[0]
    w, faelle = random.Random(5), []
    for _ in range(60):
        formen = [prepare_shape(f) for f in w.sample(ALLE, w.randint(1, 4))]
        e.add_details([{"text": "eine Einzelheit dazu"}] if w.random() < 0.5 else [], formen)
        t = e.Arrangement(formen, w.choice(["", "Ein Titel für diese Tafel"]))
        b, h, zuerst, jetzt = w.uniform(220, 1700), w.uniform(180, 900), w.uniform(1e5, 9e5), w.randrange(-1, len(t.plans))
        d = t.caps_for(b, h, zuerst)
        nr, p = t.best_plan(b, h, jetzt, zuerst)
        faelle.append(({"teile": t.parts, "plaene": t.plans, "w": b, "h": h, "gemischt": t.is_mixed, "zuerst": zuerst, "jetzt": jetzt}, [nr, p, t.readable(nr, p, b, h, zuerst), {str(k): list(v) for k, v in e.arrange(t.plans[nr], t.parts, b, h, p, d).items()}]))
    skript = js + "\nconst F = JSON.parse(require('fs').readFileSync(0, 'utf8')); console.log(JSON.stringify(F.map(f => { const E = LAYOUT, d = E.capsFor(f.w, f.h, f.gemischt, f.zuerst), [nr, p] = E.bestPlan(f.plaene, f.teile, f.w, f.h, d, f.jetzt); return [nr, p, E.legibility(f.plaene[nr], f.teile, p, d), E.arrange(f.plaene[nr], f.teile, f.w, f.h, p, d)]; })))"
    aus = json.loads(subprocess.run(["node", "-e", skript], input=json.dumps([f for f, _ in faelle]), capture_output=True, text=True, check=True).stdout)
    for (_, soll), ist in zip(faelle, aus):
        assert ist[0] == soll[0] and ist[1:3] == pytest.approx(soll[1:3], abs=1e-6) and set(ist[3]) == set(soll[3])
        assert all(ist[3][k][:5] == pytest.approx(v[:5], abs=0.01) and bool(ist[3][k][5]) == bool(v[5]) for k, v in soll[3].items())


# -- Die Tafel, die schon dasteht (board_changes.py) -----------------------------------------------------------------------------------------------------------
def da(w): return {f.get("name") or f["form"]: f for _, _, f in w.drawings if "marke" not in f}
def gesendet(w, art): return [p for p in w.stage.post if p["art"] == art]


def gezeichnet(*formen, **mehr):
    from test_kern import bau
    w = bau()
    text = w._w_zeichne([{"form": "tafel", "text": "Gärung"}, *formen], dauer_s=600, **mehr)[0]
    assert text.startswith("OK")
    return w


def nebeneinander(a, b): return a["x2"] <= b["x"] or b["x2"] <= a["x"]


def test_auf_zuruf_schmal_breit_und_zurueck():
    import attrappen as at
    w = gezeichnet(NETZ, LISTE)
    vorher = {n: dict(f) for n, f in da(w).items()}
    ruf = lambda **k: w.run_round([at.ruf("tafel", **k)])[0]  # noqa: E731  Claude, wenn er sagt: "Mach die mal schmal"
    assert "is_error" not in ruf(groesse="schmal")
    d = da(w)
    assert not nebeneinander(d["N"], d["L"]) and d["tafel"]["x2"] - d["tafel"]["x"] < d["tafel"]["y2"] - d["tafel"]["y"]
    p = gesendet(w, "verlege")[-1]
    assert set(p["je"]) | set(p["neu"]) >= {d["N"]["nr"], d["L"]["nr"]} and not set(p["je"]) & set(p["neu"])
    assert "schon so" in str(ruf(groesse="schmal")["content"])
    assert "is_error" not in ruf(groesse="breit", wo="oben")
    assert nebeneinander(da(w)["N"], da(w)["L"]) and da(w)["tafel"]["y"] < 60
    for _ in range(2):  # breit und nach oben war ein Wunsch, also auch einer zurück
        ruf(groesse="vorher")
    assert {n: (f["x"], f["y"], f["x2"], f["y2"], f.get("fassung")) for n, f in da(w).items()} == {n: (f["x"], f["y"], f["x2"], f["y2"], f.get("fassung")) for n, f in vorher.items()}
    assert len(gesendet(w, "zeichne")) == 1  # nichts wurde nochmals geschrieben
    w.wipe_everything()
    assert ruf(groesse="schmal")["is_error"]


def test_mit_der_maus_gezogen_wissen_es_beide_gleich():
    w = gezeichnet(NETZ, LISTE, GRAPH, mehr=[{"zu": "N", "an": "h", "text": "ein Pilz"}])
    t = da(w)["tafel"]
    w.send_arrangement(t["nr"])
    d = gesendet(w, "einteilung")[-1]
    assert [f.get("nr") for f in d["formen"]] == [None, *(da(w)[n]["nr"] for n in "NLG")] and len(d["teile"]) == 4 and d["jetzt"] >= 0
    assert len(json.dumps(d)) < 60_000
    assert all(f["f"][k]["form"] == f["form"] and "x" not in f["f"][k] for f in d["formen"][1:] for k in range(len(f["f"])))
    mass, w9, h9 = d["mass"], 1300, 820  # echte Pixel: So hat er sie gezogen, und danach hat die Seite geordnet
    nr, p = e.best_plan(d["plaene"], d["teile"], w9 / mass, h9 / mass, e.caps_for(w9 / mass, h9 / mass, d["gemischt"], d["zuerst"]), d["jetzt"])
    n = len(gesendet(w, "verlege"))
    assert w.board_was_dragged(t["nr"], [200, 100, 200 + w9, 100 + h9], [nr, p]) and len(gesendet(w, "verlege")) == n  # auf der Bühne steht sie schon so
    neu = da(w)
    ort = e.arrange(d["plaene"][nr], d["teile"], w9 / mass, h9 / mass, p, e.caps_for(w9 / mass, h9 / mass, d["gemischt"], d["zuerst"]))
    a = w.view
    for i, name in enumerate("NLG", 1):
        x, y = a.to_screen(neu[name]["x"], neu[name]["y"])
        assert (x, y) == pytest.approx((200 + ort[i][0] * mass, 100 + ort[i][1] * mass), abs=4), name
    assert neu["tafel"]["gestellt"] and "notizen" in neu["N"]
    w.send_arrangement(t["nr"])  # fasst er sie nochmals an, stimmt auch, in welcher Fassung jede Form jetzt dasteht
    assert [f["jetzt"] for f in gesendet(w, "einteilung")[-1]["formen"][1:]] == [neu[n].get("fassung", 0) for n in "NLG"] != [0, 0, 0]


def test_was_an_einer_stelle_haengt_ordnet_sich_nicht_um():
    """Ein Pfeil zwischen zwei Kästen zeigte sonst ins Leere. Und solange er noch erklärt, ist schon geplant, was dazukommt."""
    w = gezeichnet(NETZ, LISTE)
    n = da(w)["N"]
    w._w_zeichne([{"form": "pfeil", "x": n["x"] + 5, "y": n["y"] + 5, "x2": n["x"] + 60, "y2": n["y"] + 60, "name": "P"}])
    t = da(w)["tafel"]
    w.send_arrangement(t["nr"])
    assert "formen" not in gesendet(w, "einteilung")[-1]
    assert w.change_board("groesser") and not gesendet(w, "verlege")[-1].get("neu")  # als Ganzes grösser geht weiter
    import attrappen as at
    r = w.run_round([at.ruf("tafel", groesse="schmal")])[0]
    assert r["is_error"] and "zeigt" in str(r["content"])


def test_ausgeschaltet_ist_alles_wie_frueher(monkeypatch):
    from morph.tools import toolbox
    from morph.tools import tool_list
    from morph.tools.connections import ToolOptions
    tool_list.switch_details(False)
    try:
        assert all("mehr" not in tool_list.OWN_SCHEMAS[n]["properties"] for n in ("zeichne", "erklaere")) and "tafel" not in tool_list.OWN_SCHEMAS
        assert tool_list.BOARD_TOOL not in tool_list.OWN_TOOLS and tool_list.BOARD_TOOL not in tool_list.ALL_TOOLS
        assert not any(tool_list.MORE_TEXT in w["description"] for w in tool_list.OWN_TOOLS)
        monkeypatch.setattr(toolbox, "ToolOptions", lambda: ToolOptions(arranges_board=False))
        import sys
        monkeypatch.setitem(sys.modules, "morph.overlay.board_arrangement", None)  # wird gar nicht erst geladen: Ein Import schlüge fehl
        w = gezeichnet(NETZ, LISTE)
        w.send_arrangement(da(w)["tafel"]["nr"])
        assert w.change_board("groesser") and "gr" not in da(w)["N"] and gesendet(w, "einteilung") == [{"art": "einteilung", "nr": da(w)["tafel"]["nr"]}]
    finally:
        tool_list.switch_details(True)
    assert list(tool_list.OWN_SCHEMAS["zeichne"]["properties"])[-1] == list(tool_list.OWN_SCHEMAS["erklaere"]["properties"])[-1] == "mehr"  # Claude schreibt es zuletzt


def test_auf_dem_anderen_bildschirm_steht_auch_der_titel_richtig():
    from test_schirme import bau
    w = bau(((0, 0, 1920, 1080), (1920, 0, 3840, 2160)))
    w.new_image()
    w._w_zeichne([{"form": "tafel", "text": "Gärung"}, NETZ, LISTE], dauer_s=600)
    w.change_board("schmal")
    davor = gesendet(w, "verlege")[-1]["k"]
    assert w.board_to_screen("anderen") == "tafel.umgezogen"
    f = next(g for g in gesendet(w, "zeichne")[-1]["formen"] if g["form"] == "tafel")
    mal = (f["x2"] - f["x"]) / (davor[2] - davor[0])
    assert mal > 1.7 and f["x"] >= 1920 and f["titel"]["gr"] > 40 and f["titel"]["x"] == pytest.approx(28 * mal, rel=0.15)  # doppelt so viele Pixel: Auch der Titel ist doppelt so gross


def test_kommt_beim_ziehen_etwas_dazu_sagt_er_der_buehne_wie_es_steht():
    w = gezeichnet(NETZ, LISTE)
    t = da(w)["tafel"]
    w.send_arrangement(t["nr"])
    w._w_zeichne([{**FORMEL, "text": "a"}], dauer_s=600)
    w.stage.post.clear()
    assert w.board_was_dragged(t["nr"], [100, 60, 1700, 1100], [0, 1.0])  # nach einem Plan, der die Formel nicht kennt
    p, = gesendet(w, "verlege")
    assert set(p["je"]) | set(p["neu"]) >= {f["nr"] for f in da(w).values() if f["form"] != "tafel"}
    n = da(w)["N"]
    w._w_zeichne([{"form": "pfeil", "x": n["x"] + 5, "y": n["y"] + 5, "x2": n["x"] + 60, "y2": n["y"] + 60, "name": "P"}])
    w.stage.post.clear()
    assert w.board_was_dragged(t["nr"], [100, 60, 900, 1100]) and gesendet(w, "verlege")  # die Seite hatte keinen Plan mehr
    b = da(w)["tafel"]
    assert all(b["x"] <= f["x"] and f["x2"] <= b["x2"] and b["y"] <= f["y"] and f["y2"] <= b["y2"] for f in da(w).values() if f["form"] not in ("tafel", "pfeil"))


def test_mitten_in_der_erklaerung_gezogen_kommt_auch_das_naechste_an_seinen_neuen_platz(monkeypatch):
    """Er zieht an der Ecke, während Morph beim ersten Schritt spricht: Alles ordnet sich, und was noch kommt, hat darauf schon seinen Platz."""
    import attrappen as at
    from morph.tools.toolbox import Toolbox
    from test_kern import bau
    felder, w = [], bau()

    def sprich(self, satz, mindestens):
        felder.append({n: (f["x"], f["y"], f["x2"], f["y2"]) for n, f in da(self).items()})
        if satz == "Eins.":
            t = da(self)["tafel"]
            self.send_arrangement(t["nr"])
            d = gesendet(self, "einteilung")[-1]
            assert [f.get("nr", "")[:1] for f in d["formen"][1:]] == ["f", "+", "+"]  # auch was noch kommt, braucht Platz
            nr, p = e.best_plan(d["plaene"], d["teile"], 620 / d["mass"], 1200 / d["mass"], e.caps_for(620 / d["mass"], 1200 / d["mass"], d["gemischt"], d["zuerst"]), d["jetzt"])
            assert self.board_was_dragged(t["nr"], [900, 60, 1520, 1260], [nr, p])
    monkeypatch.setattr(Toolbox, "_speak_and_wait", sprich)
    r = w.run_round([at.ruf("erklaere", titel="Gärung", frage="Klar?", schritte=[{"satz": "Eins.", "formen": [NETZ]}, {"satz": "Zwei.", "formen": [LISTE]}, {"satz": "Drei.", "formen": [FORMEL], "hebe": [{"name": "N"}]}])])[0]
    assert "is_error" not in r
    n = da(w)
    b = n["tafel"]
    assert b["x2"] - b["x"] < b["y2"] - b["y"] and felder[1]["tafel"] != felder[0]["tafel"]
    for k, f in felder[-1].items():
        assert b["x"] <= f[0] and f[2] <= b["x2"] and b["y"] <= f[1] and f[3] <= b["y2"], k
    for x, y in itertools.combinations([felder[-1][k] for k in "NLF"], 2):
        assert x[2] <= y[0] + 1 or y[2] <= x[0] + 1 or x[3] <= y[1] + 1 or y[3] <= x[1] + 1
    assert w.change_board("vorher") and da(w)["tafel"]["x2"] - da(w)["tafel"]["x"] == felder[0]["tafel"][2] - felder[0]["tafel"][0]


# -- So, wie er es benutzt: ohne Taste, mit Namen, umgangssprachlich, "Karten: Nur bei Wichtigem", Opus --------------------------------------------------------
@pytest.mark.parametrize("satz, ruf", [("Morph, mach die mal so schmal und schieb sie rüber", {"groesse": "schmal", "wo": "rechts", "fertig": True}), ("Morph, ich will das jetzt richtig gross sehen mit allem", {"groesse": "ganz", "fertig": True})])
def test_wie_er_es_sagt_ohne_taste_und_ohne_karte(bau, satz, ruf):  # noqa: F811
    import attrappen as at
    d = wie_am_pc(bau(opus=True))
    w = d.tools
    w.new_image()
    w._w_zeichne([{"form": "tafel", "text": "Gärung"}, NETZ, LISTE], dauer_s=600, mehr=[{"zu": "N", "an": "Hefe", "text": "ein Pilz"}])
    vorher = dict(da(w)["tafel"])
    d.claude.antworten = [at.antwort(at.text("So."), at.ruf("tafel", **ruf))]
    d.take_sentence(satz, False)
    fertig(d)
    t = da(w)["tafel"]
    assert d.claude.auftraege and not karten(d) and not d.claude.antworten  # Claude hat es verstanden, nichts fragte zurück, und eine Runde genügte
    assert (t["x"], t["x2"], t["y"], t["y2"]) != (vorher["x"], vorher["x2"], vorher["y"], vorher["y2"]) and len(gesendet(w, "zeichne")) == 1
    assert ("notizen" in da(w)["N"]) is (ruf["groesse"] == "ganz")


# -- So sieht eine Tafel aus: ein Gedanke, ruhig gesetzt --------------------------------------------------------------------------------------------------
BREMSWEG = [{"form": "graph", "name": "G", "x_name": "km/h", "kurven": [{"ausdruck": "(x/3.6)^2/14", "von": 0, "bis": 120}], "marken": [{"x": 30, "y": 5, "text": "5 m"}, {"x": 60, "y": 19.8, "text": "20 m"}, {"x": 120, "y": 79.4, "text": "79 m"}]},
            FORMEL, {"form": "kasten", "name": "K", "text": "Das Tempo zählt im Quadrat"}]


@pytest.mark.parametrize("groesse", [(700, 392), (750, 518), (1064, 588), (1063, 795)])
def test_titel_satz_merkstueck_links_und_das_bild_hat_rechts_die_ganze_hoehe(groesse):
    """Der Entwurf vom 24.12.: in welcher Reihenfolge Claude es auch schrieb."""
    w, h = groesse
    t, (graph, formel, satz) = lege(BREMSWEG, w, h, "Doppeltes Tempo, vierfacher Bremsweg")
    x, y, b, hoch = t["titelfeld"]
    assert len(t["titelzeilen"]) == 2 and (x, y) == (e.MARGIN_X, e.MARGIN_TOP)
    assert satz["schlicht"] == "satz" and satz["x"] == x and y + hoch < satz["y"] < y + hoch + 20 and satz["gr"] < t["gr"]  # gleich darunter, als gewöhnlicher Text
    assert formel["x"] == x and formel["y2"] == pytest.approx(h - e.MARGIN_BOTTOM, abs=1) and formel["gr"] > 1.6 * satz["gr"]  # ganz unten, gross
    assert graph["x"] > max(x + b, satz["x2"], formel["x2"]) and graph["x2"] == pytest.approx(w - e.MARGIN_X, abs=1)
    assert graph["y"] == e.MARGIN_TOP and graph["y2"] - graph["y"] > 0.8 * (h - 52)


@pytest.mark.parametrize("text, zahl", [("0.04 Fehler, zu Beginn 1.81", "0.04"), ("9 statt 14", "9"), ("79 m", "79 m"), ("120 km/h", "120 km/h"), ("40 Grad: darüber stirbt die Hefe", "40"), ("CHF 84.35 im Monat", "CHF 84.35"), ("1'200 Franken kostet die Miete", "1'200"),
                                        ("Das Tempo zählt im Quadrat", ""), ("2 H2O → 2 H2 + O2", ""), ("5 = 2 + 3", ""), ("3D-Druck baut Schicht um Schicht", ""), ("Um 7 geht es los", "")])
def test_eine_merkzahl_steht_gross_da_alles_andere_ist_ein_satz(text, zahl):
    f = e.calm(prepare_shape({"form": "kasten", "text": text}))
    assert f["schlicht"] == ("zahl" if zahl else "satz") and (not zahl or f["zeilen"][0] == zahl) and " ".join(f["zeilen"]).replace(": ", " ").split() == text.replace(": ", " ").split()
    assert e.calm(f) is f and "schlicht" not in prepare_shape({"form": "kasten", "text": text})  # erst auf der Tafel; ein Kasten mit Koordinaten, an dem ein Pfeil hängt, bleibt einer


def test_wo_etwas_schmal_ist_bricht_kein_wort_und_ein_bindestrich_bleibt_ganz():
    f = prepare_shape({"form": "tabelle", "zeilen": [["Teil", "Wofür", "Wie viel"], ["Konzessionsabgabe", "Geld an die Gemeinde, in der man wohnt", "rund 2 Cent"]]})
    for g in e.versions_of(f):
        worte = [w for z in g.get("zeilen", [[g["block"]["werte"][0][0]]] if "block" in g else []) for c in z for q in c for w in q.split()]
        assert not worte or "Konzessionsabgabe" in worte
    z = prepare_shape({"form": "zeitstrahl", "werte": [{"name": "1981", "text": "Erster Space-Shuttle-Flug"}, {"name": "2021", "text": "Vor- und Nachteile"}]})
    assert z["werte"][0]["zeilen"] != ["Erster Space-Shuttle-Flug"]
    hoch = next(g for g in e.versions_of(z) if g.get("hoch"))
    assert [q["zeilen"] for q in hoch["werte"]] == [["Erster Space-Shuttle-Flug"], ["Vor- und Nachteile"]]


def test_ohne_titel_steht_genau_eine_ueberschrift_gross_da():
    formen = [prepare_shape(f) for f in ({**NETZ, "text": "Gärung"}, {**ANTEILE, "text": "Wohin das Geld geht"})]
    t = e.Arrangement(formen)
    assert [bool(f.get("haupt")) for f in t.shapes] == [True, False] and [f["text"] for f in e.Arrangement(t.shapes).shapes] == ["Gärung", "Wohin das Geld geht"]
    assert not any(f.get("haupt") for f in e.Arrangement(formen, "Titel").shapes)
    lang = e.Arrangement([prepare_shape({**ANTEILE, "text": "Woher die Heizwärme kommt (ungefähr)"})])
    assert all("…" not in " ".join(q.get("titelzeilen", [])) for q in lang.changes[1])  # ganz, nicht gekürzt


def test_mehr_platz_dehnt_die_zeichnung_nicht_ihre_schrift():
    schmal, breit = (lege([NETZ, LISTE], w, h)[1][0] for w, h in ((700, 420), (1063, 795)))
    flaeche = lambda f: (f["x2"] - f["x"]) * (f["y2"] - f["y"])  # noqa: E731
    assert breit["gr"] < 1.2 * schmal["gr"] and flaeche(breit) > 2 * flaeche(schmal)
    b, h, gr = breit["mass"]
    assert (breit["x2"] - breit["x"], breit["y2"] - breit["y"]) == pytest.approx((b * breit["gr"], h * breit["gr"]), rel=0.02) and e.original_shape(breit)["mass"][:2] < (b, h)


def test_auch_lange_texte_stehen_in_jeder_fassung_ganz_da():
    lang = "Woher die Heizwärme an einem kalten Tag im Januar kommt"
    for f in ({"form": "kasten", "text": "40 Grad hält die Hefe höchstens aus, darüber stirbt sie nach Minuten ab"}, {"form": "kasten", "text": lang}, {**ANTEILE, "text": lang}, {**BALKEN, "text": lang}, {**NETZ, "text": lang}, {**ZEIT, "text": lang}):
        for titel in ("", "Titel"):
            for g in e.Arrangement([prepare_shape(f)], titel).changes[1]:
                assert "…" not in str(g.get("zeilen", "")) + str(g.get("titelzeilen", "")), (f["form"], titel)
