"""An der Tafel wird geändert und ergänzt wie bei einem Lehrer: Einzelnes geht oder ändert sich an seiner Stelle, der Rest bleibt stehen."""
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

import attrappen as at
from morph.overlay import board as tafel_modul
from morph.graphics.saved_models import means_board
from morph.overlay.board import in_place_of
from morph.tools.errors import WrongInput
from morph.tools.tool_list import OWN_TOOLS
from morph.tools.toolbox import Toolbox
from test_tor import bau
from page_source import read_page

NETZ = {"form": "netz", "name": "ablauf", "text": "Gärung", "knoten": [{"id": "a", "text": "Hefe"}, {"id": "b", "text": "Zucker"}], "kanten": [{"von": "a", "nach": "b"}]}
MERKE = {"form": "kasten", "name": "merke", "text": "Hefe braucht Wärme"}
LISTE = {"form": "liste", "name": "zutaten", "text": "Zutaten", "eintraege": ["Mehl", "Wasser"]}
A = {"form": "matrix", "text": "A =", "zeilen": [["1", "2"], ["3", "4"]]}


def gesendet(w, art):
    return [p for p in w.stage.post if p["art"] == art]


def da(w):
    return {f.get("name") or f["form"]: f for _, _, f in w.drawings}


def feld(f):
    return f["x"], f["y"], f["x2"], f["y2"]


def ueberdeckt(a, b):
    return min(a["x2"], b["x2"]) > max(a["x"], b["x"]) and min(a["y2"], b["y2"]) > max(a["y"], b["y"])


def tafel():
    w = bau()
    w._w_zeichne([{"form": "tafel", "text": "Brot"}, NETZ, MERKE, LISTE])
    w.stage.post.clear()
    return w


@pytest.mark.parametrize("neu", [{**MERKE, "text": "Hefe mag 30 Grad"}, {**LISTE, "eintraege": ["Mehl", "Wasser", "Salz", "Hefe"]}, {**NETZ, "form": "tabelle", "zeilen": [["a", "b"], ["c", "d"]]}])
def test_gleicher_name_aendert_genau_diese_form_an_ihrer_stelle(neu):
    w = tafel()
    vorher = da(w)
    antwort = w._w_zeichne([neu])[0]
    nachher, name = da(w), neu["name"]
    assert len(w.drawings) == 4 and neu["name"] in antwort and not gesendet(w, "wischen")
    assert all(feld(nachher[n]) == feld(f) for n, f in vorher.items() if n not in (name, "tafel")) and feld(nachher["tafel"])[:2] == feld(vorher["tafel"])[:2]
    alt, jetzt = vorher[name], nachher[name]
    assert ueberdeckt(alt, jetzt) and not any(ueberdeckt(jetzt, f) for n, f in nachher.items() if n not in (name, "tafel"))
    assert jetzt["x"] >= nachher["tafel"]["x"] and jetzt["y2"] <= nachher["tafel"]["y2"] and jetzt["x2"] <= nachher["tafel"]["x2"]  # braucht sie mehr Platz, wächst die Tafel mit
    assert [f["ersetzt"] for f in gesendet(w, "zeichne")[-1]["formen"]] == [alt["nr"]] and jetzt["nr"] != alt["nr"]


def test_eine_laengere_liste_waechst_nach_unten_und_die_alten_zeilen_bleiben_liegen():
    alt = {"form": "liste", "x": 100, "y": 100, "x2": 300, "y2": 200, "mass": (10, 5, 20)}
    assert in_place_of({"form": "liste", "mass": (10, 7, 20)}, alt, [], (0, 0, 1000, 1000)) == (100, 100, 300, 240)
    eng = in_place_of({"form": "liste", "mass": (10, 7, 20)}, alt, [(90, 210, 400, 300)], (0, 95, 1000, 1000))  # darunter steht schon etwas
    assert eng[3] <= 201 and eng[3] - eng[1] < 140
    assert in_place_of({"form": "liste", "mass": (10, 40, 20)}, alt, [], (90, 90, 310, 210)) is None  # unlesbar klein: anderswohin


def test_ein_kreis_wird_ohne_koordinaten_rot():
    w = tafel()
    f = da(w)["zutaten"]
    w._w_zeichne([{"form": "kreis", "name": "K", "x": f["x"] + 5, "y": f["y"] + 5, "x2": f["x"] + 60, "y2": f["y"] + 30}])
    vorher = feld(da(w)["K"])
    w._w_zeichne([{"form": "kreis", "name": "K", "farbe": "rot"}])
    assert feld(da(w)["K"]) == vorher and da(w)["K"]["farbe"] == "rot" and len(w.drawings) == 5


@pytest.mark.parametrize("nochmals", [{"form": "tafel", "text": "Brot"}, {k: v for k, v in LISTE.items() if k != "name"}, {**{k: v for k, v in LISTE.items() if k != "name"}, "eintraege": ["Mehl"]}, {k: v for k, v in MERKE.items() if k != "name"}])
def test_nochmals_dasselbe_steht_nicht_doppelt_da(nochmals):
    w = tafel()
    w._w_zeichne([nochmals])
    assert sorted(f["form"] for _, _, f in w.drawings) == ["kasten", "liste", "netz", "tafel"]


def test_zwei_verschiedene_matrizen_mit_gleicher_ueberschrift_bleiben_zwei():
    w = bau()
    w._w_zeichne([A])
    w._w_zeichne([{**A, "zeilen": [["1", "2"], ["0", "-2"]]}])
    zwei = [z[2] for z in w.drawings if z[2]["form"] == "matrix"]
    assert len(zwei) == 2 and not ueberdeckt(*zwei) and len(w.drawings) == 3  # auf derselben Tafel, sie ist dafür gewachsen


@pytest.mark.parametrize(("namen", "weg"), [(["merke"], {"merke"}), (["«ZUTATEN»", "ablauf"], {"zutaten", "ablauf"}), (["Gärung"], {"ablauf"}), (["Hefe braucht Wärme"], {"merke"}), (["kasten"], {"merke"})])
def test_wische_nimmt_nur_die_genannten(namen, weg):
    w = tafel()
    nrn = sorted(f["nr"] for n, f in da(w).items() if n in weg)
    antwort = w.run_round([at.ruf("wische", namen=namen)])[0]
    assert not antwort.get("is_error") and set(da(w)) == {"tafel", "ablauf", "merke", "zutaten"} - weg
    assert gesendet(w, "wischen") == [{"art": "wischen", "nrn": nrn}] and "bleibt stehen" in antwort["content"]


def test_wische_nennt_was_es_gibt_und_laesst_sonst_alles_stehen():
    w = tafel()
    with pytest.raises(WrongInput, match="Uhrwerk.*zutaten"):
        w._w_wische(namen=["Uhrwerk"])
    assert "Nicht gefunden: Uhrwerk" in w._w_wische(alles=True, namen=["Uhrwerk", "merke"])[0] and len(w.drawings) == 3


def test_mit_dem_letzten_inhalt_geht_auch_die_leere_tafel():
    w = tafel()
    w._w_wische(namen=["ablauf", "merke", "zutaten"])
    assert w.drawings == []


def test_solange_noch_ein_wort_darauf_steht_bleibt_die_tafel():
    w = tafel()
    f = da(w)["tafel"]
    w._w_zeichne([{"form": "text", "name": "wort", "x": f["x"] + 40, "y": f["y2"] - 30, "text": "Fertig"}])
    w._w_wische(namen=["ablauf", "merke", "zutaten"])
    assert sorted(da(w)) == ["tafel", "wort"]
    w._w_wische(namen=["wort"])
    assert w.drawings == []


def test_auch_ohne_namen_und_bei_marken_laesst_sich_einzelnes_wegnehmen():
    w = bau()
    w._w_zeichne([A])
    w._w_zeichne([{"form": "kreis", "x": 10, "y": 900, "x2": 90, "y2": 950}])
    namen = [z.split("«")[1].split("»")[0] for z in w.drawings_text().split("\n") if z.startswith("- ")]
    assert len(namen) == 2
    w._w_wische(namen=namen[1:])
    assert gesendet(w, "marken_weg") and [z[2]["form"] for z in w.drawings] == ["tafel", "matrix"]
    w._w_zeichne([{**A, "name": namen[0], "text": "B ="}])
    assert [z[2]["text"] for z in w.drawings] == ["", "B ="]


@pytest.mark.parametrize(("satz", "steht"), [("Und warum ist das so?", True), ("Mach das bitte rot", True), ("Nimm den Zucker weg", True), ("Ergänze noch Salz", True), ("Was macht die Hefe genau?", True), ("Remove that", True), ("And what does this mean?", True),
                                             ("Öffne Spotify", False), ("Wie wird das Wetter morgen?", False), ("Lösch die Mail von gestern", False), ("Mach die Musik aus", False), ("Such ein Beispiel im Internet", False), ("Delete the mail", False)])
def test_wer_von_der_tafel_redet_behaelt_sie(satz, steht):
    w = tafel()
    assert means_board(satz, [f for _, _, f in w.drawings]) is steht
    w.wipe_passing(satz)
    if w._noted:  # nicht sicher: Sie bleibt, bis Claude wirklich etwas anderes tut (board_lifetime.py)
        assert not steht and len(w.drawings) == 4 and not gesendet(w, "wischen")
        w._w_zeichne([{"form": "tafel", "text": "Ganz etwas anderes"}, {"form": "kasten", "text": "Neu"}])
        assert len(w.drawings) == 2
    else:
        assert len(w.drawings) == (4 if steht else 0) and bool(gesendet(w, "wischen")) is not steht


def test_wird_an_der_tafel_gearbeitet_verblasst_sie_als_ganzes():
    w = tafel()
    w.drawings = [(z[0] - 50, z[1], z[2]) for z in w.drawings]  # noch 10 s
    w._w_zeichne([{**MERKE, "text": "Neu"}, {"form": "kasten", "text": "Dazu"}], dauer_s=120)
    jetzt = time.monotonic()
    assert len(w.drawings) == 5 and all(z[1] - (jetzt - z[0]) > 100 for z in w.drawings)
    assert set(gesendet(w, "halte")[0]["zeiten"].values()) == {120000}


def test_was_auf_einer_bleibenden_tafel_dazukommt_bleibt_auch():
    w = bau()
    w._w_zeichne([{"form": "tafel", "text": "Woche", "x": 100, "y": 100, "x2": 1200, "y2": 700}, {**LISTE, "text": "Montag"}], bleiben=True)
    w._w_zeichne([{"form": "liste", "text": "Dienstag", "eintraege": ["Sport"]}])
    w._w_zeichne([{**LISTE, "text": "Montag", "eintraege": ["Einkauf"]}])
    w.wipe_passing()
    assert sorted(f["text"] for _, _, f in w.drawings) == ["Dienstag", "Montag", "Woche"] and all(z[1] > 80000 for z in w.drawings)


def test_ist_kein_platz_mehr_geht_nur_was_im_weg_liegt():
    w = bau()
    gross, antworten = {"form": "tabelle", "zeilen": [["Kopf"] * 5] * 9}, []
    for n in range(12):  # fünf auf der grossen Tafel, dann daneben, dann geht die älteste
        antworten.append(w._w_zeichne([{**gross, "name": f"T{n}"}])[0])
        formen = [z[2] for z in w.drawings if z[2]["form"] != "tafel"]
        assert da(w)[f"T{n}"] and not any(ueberdeckt(a, b) for i, a in enumerate(formen) for b in formen[i + 1:])
    assert sum("kein Platz mehr" in a for a in antworten) == 1 and not any(p.get("nur") for p in gesendet(w, "wischen"))


def test_ein_neues_thema_wischt_auch_die_letzte_erklaerung(monkeypatch):
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    w = bau()
    w.run_round([at.ruf("erklaere", schritte=[{"satz": "Das ist der Teig.", "formen": [LISTE]}], frage="Klar?")])
    w._w_zeichne([{**LISTE, "eintraege": ["Mehl", "Wasser", "Salz"]}])
    assert len(w.drawings) == 2 and da(w)["zutaten"]["lektion"] and gesendet(w, "zeichne")[-1]["lektion"]  # geändert gehört es noch zur Erklärung
    w._w_zeichne([A], vorher_wischen=True)
    assert [z[2]["form"] for z in w.drawings] == ["tafel", "matrix"]


def test_die_letzte_erklaerung_nimmt_einem_neuen_thema_keinen_platz_und_geht_auch_beim_wischen(monkeypatch):
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    frei, w = bau(), bau()
    frei._w_zeichne([A])
    for wie in ("zeichne", "wische"):
        w.run_round([at.ruf("erklaere", schritte=[{"satz": "Das ist der Teig.", "formen": [LISTE, NETZ]}], frage="Klar?")])
        assert any(z[2].get("lektion") for z in w.drawings)
        if wie == "wische":
            w._w_wische()
            assert not any(z[2].get("lektion") for z in w.drawings)
        w._w_zeichne([A], vorher_wischen=wie == "zeichne")
        assert [feld(z[2]) for z in w.drawings] == [feld(z[2]) for z in frei.drawings]


def test_ein_kreis_ohne_tafel_bleibt_wenn_der_nutzer_von_ihm_redet():
    w = bau()
    w._w_zeichne([{"form": "kreis", "name": "K", "x": 10, "y": 900, "x2": 90, "y2": 950}])
    w.wipe_passing("Mach den Kreis rot")
    assert [z[2]["form"] for z in w.drawings] == ["kreis"]
    w.wipe_passing("Öffne Spotify")
    assert not w.drawings


def test_die_tafel_geht_samt_dem_was_darauf_steht():
    w = tafel()
    w._w_wische(namen=["Brot"])
    assert w.drawings == []


def test_in_der_erklaerung_aendert_ein_spaeterer_schritt_dieselbe_form(monkeypatch):
    monkeypatch.setattr(Toolbox, "_speak_and_wait", lambda self, satz, m: None)
    w = bau()
    schritte = [{"satz": "Zuerst Mehl.", "formen": [LISTE]}, {"satz": "Daneben ein Satz.", "formen": [MERKE]}, {"satz": "Dann Salz.", "formen": [{**LISTE, "eintraege": ["Mehl", "Wasser", "Salz"]}]}]
    assert not w.run_round([at.ruf("erklaere", schritte=schritte, frage="Klar?")])[0].get("is_error")
    erste, _, dritte = [next(f for f in p["formen"] if f["form"] != "tafel") for p in gesendet(w, "zeichne")]
    assert dritte["ersetzt"] == erste["nr"] and feld(dritte) == feld(erste) and sorted(da(w)) == ["merke", "tafel", "zutaten"]


def test_wisch_weg_waehrend_eine_erklaerung_geplant_wird_kommt_nicht_zurueck(monkeypatch):
    w = tafel()
    def seiten(*a):
        w.wipe_everything()  # aus dem Faden des Ohrs
        raise WrongInput("zu viel")
    monkeypatch.setattr(w, "_pages", seiten)
    with pytest.raises(WrongInput):
        w._w_erklaere([{"satz": "a", "formen": [LISTE]}], "Klar?")
    assert w.drawings == []


def test_der_notstopp_wartet_nicht_auf_eine_tafel_die_gerade_geplant_wird():
    w, frei, fertig = bau(), threading.Event(), threading.Event()
    def plant():
        with w._board_lock:
            fertig.set()
            frei.wait(5)
    faden = threading.Thread(target=plant, daemon=True)
    faden.start()
    fertig.wait(5)
    start = time.monotonic()
    w.clear_pointers()
    assert time.monotonic() - start < 1 and gesendet(w, "marken_weg")
    frei.set()
    faden.join(5)


def test_die_werkzeuge_sagen_dass_aendern_der_normalfall_ist():
    text = {w["name"]: w["description"] for w in OWN_TOOLS}
    assert "Normalfall" in text["zeichne"] and "namen" in text["wische"] and "neuen Thema" in text["zeichne"]


# -- Die Bühne: dieselben Funktionen in node, mit einer Tafel aus Attrappen ------------------------------------------------------------------
WEB = Path(tafel_modul.__file__).parent.parent / "web"
BUEHNE = (WEB / "buehne.js").read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("node") is None, reason="node fehlt")
def test_die_buehne_nimmt_nur_die_genannten_und_leere_bretter():
    teil = BUEHNE[BUEHNE.index("const FADE_MS"):BUEHNE.index("function obstacles")] + BUEHNE[BUEHNE.index("const removedNumbers"):BUEHNE.index("function boardUnder")]
    js = """
    const e = (nr, brett) => { const k = new Set(); return { nr, board: brett, dataset: { nr }, classList: { add: c => k.add(c), remove: c => k.delete(c), contains: c => k.has(c) }, remove() {} }; };
    const b1 = e(), b2 = e(), alle = [e('f1', b1), e('f2', b1), e('f3', b2)], schild = e('f3'), drawings = { children: alle }, document = { querySelectorAll: () => [schild] };
    """ + teil + """
    const weg = () => [...alle, schild, b1, b2].map(x => +x.classList.contains('weg')).join('');
    for (const x of [...alle, schild, b1, b2]) fadeLater(x, 60000);
    const aus = []; keepVisible(alle[0], 90000); keepVisible(alle[1], 10); aus.push([alle[0], alle[1], b1, b2].map(x => Math.round((x.visibleUntil - performance.now()) / 1000)).join());
    removeByNumber(['f1']); aus.push(weg()); removeByNumber(['f3', 'f9']); aus.push(weg()); aus.push([...removedNumbers].join());
    for (const u of fadeTimers.values()) clearTimeout(u); console.log(JSON.stringify(aus));"""
    lauf = subprocess.run(["node", "-e", js], capture_output=True, text=True, timeout=60, encoding="utf-8")
    assert json.loads(lauf.stdout or "0") == ["90,60,90,60", "100000", "101101", "f1,f3,f9"], lauf.stderr[-500:]


def test_was_ersetzt_wird_steht_nie_doppelt_und_nie_auf_einem_zweiten_brett():
    page = read_page("buehne.js")
    assert "forms.filter(form => form.form !== 'tafel' || !predecessors.has(form))" in BUEHNE and "await growBoard(onBoard.board, formBox(form), isInstant)" in BUEHNE
    assert "if (isSwap) { removeElements(old);" in page and "if (old.length && !isSwap) removeElements(old);" in page  # weich an derselben Stelle, oder erst weg und dann neu
    assert BUEHNE.count("if (removedNumbers.has(form.nr)) continue;") == 2  # weggenommen, bevor es gezeichnet war: Es kommt nicht nach
    assert "Array.isArray(message.nrn) ? removeByNumber(message.nrn) : wipe(message && message.nur)" in page and "removeByNumber(numbers) { for" in page and "kapitel++" not in page[BUEHNE.index("function removeByNumber("):BUEHNE.index("function removeEmptyBoards")]  # was daneben gerade entsteht, wird in Ruhe fertig


def test_namen_am_modell_kommen_beim_umbau_weich_zurueck():
    js = read_page("modell.js")
    assert "for (const label of labels) if (!kept.has(label)) label.opacity = clamp(at * 3 - 2, 0, 1);" in js and "fadeLabels(progress, 1); show(turnNow);" in js  # sie waren eine Sekunde weg und sprangen dann zurück


def test_ein_umgebautes_modell_gleitet_in_seine_neue_groesse():
    js = read_page("modell.js")
    assert "model.zoom = fromZoom ** (1 - share); model.lookAt = Vec.add(model.center, backShift, 1 - share);" in js and "model.openness = model.zoom = 1; model.lookAt = model.center;" in js  # zerlegt braucht es mehr Platz: Es sprang hinein
