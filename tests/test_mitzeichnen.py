"""Zeichnen, während Claude noch schreibt (morph/brain/live_drawing.py). Der Strom ist nachgebaut, so wie ihn Claude Code 2.1.353 weiterreicht
(input_json_delta). Der Test schreibt ihn Stück für Stück und wartet dazwischen auf das, was erscheinen soll, nie auf die Uhr."""
import copy
import json
import random
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.tools import toolbox  # noqa: E402
from morph.tools import errors, tool_list  # noqa: E402
from morph.brain.live_drawing import MODEL_INTERVAL_S, JsonStream, LiveDrawer  # noqa: E402
from morph.graphics.saved_models import SavedModels  # noqa: E402
from morph.overlay.board_placement import Flow, inner_area  # noqa: E402
from morph.overlay.board import BOARD_FORMS, prepare_shape  # noqa: E402
from test_tafel_aendern import LISTE, MERKE, NETZ, da, feld, gesendet  # noqa: E402
from test_tor import bau as tor  # noqa: E402
from test_voraus import KLICK, Claude, auftrag, ereignisse, fertig, gib  # noqa: E402
from test_voraus import bau as bau_abo  # noqa: E402,F401

TAFEL = {"form": "tafel", "text": "Gärung"}
TEILE = [{"art": "zylinder", "punkte": [[i * 6, 0, 0], [i * 6 + 5, 0, 0]], "r": 3 + i % 3, "text": f"Teil {i}"} for i in range(8)]
MODELL = {"form": "modell", "name": "werk", "text": "Triebwerk", "schnitt": "viertel", "teile": TEILE}
SCHRITTE = [{"satz": "Hefe frisst Zucker.", "formen": [NETZ]}, {"satz": "Sie braucht Wärme.", "formen": [MERKE], "hebe": [{"name": "ablauf", "hervor": ["a"]}]},
            {"satz": "Und das kommt hinein.", "formen": [LISTE]}, {"satz": "Darum geht der Teig auf.", "formen": [], "hebe": [{"name": "merke"}]}]
LEKTION = {"titel": "Gärung", "frage": "Was braucht Hefe?", "schritte": SCHRITTE}


def bis(bedingung, s=10.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.003)
    assert bedingung()


class Uhr:
    def __init__(self): self.t = 100.0
    def __call__(self): return self.t


class Redner:
    """Spricht, bis der Test sagt, dass der Satz zu Ende ist (oder gleich, mit schnell)."""
    is_on, muted, shows_along = True, False, True

    def __init__(self, schnell):
        self.said, self.speaking, self.schnell, self.weiter = [], threading.Event(), schnell, threading.Semaphore(0)

    def say(self, satz, show=None): self.said.append(satz)
    def silence(self): pass
    def prepare(self, satz): pass


class Schreiber:
    """Claude, der einen Aufruf schreibt."""
    def __init__(self, eingabe, name="zeichne", schnell=True, an=True, vorher=None, monkeypatch=None):
        self.w, self.eingabe, self.name = tor(), eingabe, name
        self.w.features.models = SavedModels()
        self.w.voice = Redner(schnell)
        self.clock = Uhr()
        if vorher:
            vorher(self.w)
        self.w.stage.post.clear()
        self.m = self.w.drawer = LiveDrawer(self.w, self.w.log, is_enabled=lambda: an, clock=self.clock)
        self.w.new_task()
        self.m.start_task()

        def sprich(satz, mindestens):
            self.w.voice.said.append(satz)
            self.w.stage.send({"art": "sage", "text": satz})
            while not schnell and not self.w.voice.weiter.acquire(timeout=0.005):
                if self.w.stop.is_set():
                    raise errors.Stopped("Notstopp")
                if self.w.interrupted.is_set():
                    return False
            return True
        self.w._speak_once = sprich
        self.roh, self.ab = json.dumps(eingabe, ensure_ascii=False), 0
        self.m.on_event({"type": "message_start"})
        self.beginnt()

    def beginnt(self, stelle=0, kennung="t1"):
        self.m.on_event({"type": "content_block_start", "index": stelle, "content_block": {"type": "tool_use", "id": kennung, "name": "mcp__dirigent__" + self.name, "input": {}}})

    def schreibt(self, bis_nach=None, stueck=7, mal=1):
        """Weiter bis hinter das mal-te Vorkommen von `bis_nach` (None: bis zum Schluss)."""
        ende = len(self.roh)
        if bis_nach is not None:
            ende = self.ab
            for _ in range(mal):
                ende = self.roh.index(bis_nach, ende) + len(bis_nach)
        while self.ab < ende:
            neu = min(self.ab + stueck, ende)
            self.m.on_event({"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": self.roh[self.ab:neu]}})
            self.ab = neu
        return self

    def ruft(self, eingabe=None, name=None):
        return self.w.run_round([at.ruf(name or self.name, **(eingabe or self.eingabe))])[0]

    def formen(self): return [f for p in gesendet(self.w, "zeichne") for f in p["formen"]]
    def steht(self): return [f["form"] for f in self.formen()]


def text(e): return e["content"] if isinstance(e["content"], str) else " ".join(b.get("text", "") for b in e["content"])


# -- 1. JSON, während es entsteht ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wert", [{"formen": [TAFEL, NETZ, MODELL], "dauer_s": 300, "fertig": True}, LEKTION, {"a": 'Zitat "innen" \\ und \n Zeile \u00e4 🍬', "b": [-1.5e3, 0, None, False, [], {}]}])
def test_jeder_anfang_ergibt_nur_ganze_werte(wert):
    for ascii in (True, False):
        roh = json.dumps(wert, ensure_ascii=ascii)
        for stueck in (1, 3, 17, 1000):
            s = JsonStream()
            for i in range(0, len(roh), stueck):
                s.feed(roh[i:i + stueck])
                teil_von(s.root, wert)
            assert s.root == wert and not s._stack


def teil_von(teil, ganz):
    """Alles, was schon da ist, steht genau so im Ganzen."""
    if isinstance(teil, dict):
        for k, v in teil.items():
            teil_von(v, ganz[k])
    elif isinstance(teil, list):
        for a, b in zip(teil, ganz):
            teil_von(a, b)
        assert len(teil) <= len(ganz)
    elif teil is not None:
        assert teil == ganz


def test_was_noch_offen_ist_zaehlt_nicht():
    s = JsonStream()
    s.feed('{"formen": [{"form": "netz", "x": 12')
    assert s.root == {"formen": [{"form": "netz"}]} and s.finished_count(s.root["formen"]) == 0  # 12 könnte noch 120 werden
    s.feed('0}')
    assert s.root["formen"] == [{"form": "netz", "x": 120}] and s.finished_count(s.root["formen"]) == 1
    s.feed(', {"form": "ta')
    assert s.finished_count(s.root["formen"]) == 1 and s.root["formen"][1] == {}


@pytest.mark.parametrize("roh", ['{"a": [1}', '}', '{"a": nul}', '{"a": 1} {', '[' * 60, '{1: 2}', '"' + "x" * 200_001, '{"a": "\\u12"}', '{"a": 1,, "b"'])
def test_kaputtes_json_ist_ein_fehler_und_danach_kommt_nichts_mehr(roh):
    s = JsonStream()
    try:
        s.feed(roh)
    except ValueError:
        assert s.broken
        vorher = copy.deepcopy(s.root)
        s.feed(']}')
        assert s.root == vorher


def test_beliebiger_unsinn_wirft_nie_etwas_anderes():
    zufall = random.Random(4)
    for _ in range(3000):
        s = JsonStream()
        try:
            for _ in range(6):
                s.feed("".join(zufall.choice('{}[]",:\\0e-.tn ax') for _ in range(5)))
        except ValueError:
            pass


# -- 2. zeichne: eine Form nach der anderen --------------------------------------------------------------------------------------
def test_die_erste_form_steht_da_waehrend_claude_noch_schreibt():
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE, MERKE], "dauer_s": 300, "fertig": True})
    s.schreibt('"kanten": [{"von": "a", "nach": "b"}]}')
    assert s.formen() == []  # ob es die einzige ist, zeigt erst das Nächste
    s.schreibt(', {')
    bis(lambda: s.steht() == ["tafel", "netz"])
    s.schreibt('"Wasser"]}')
    bis(lambda: s.steht() == ["tafel", "netz", "liste"])
    vorher = {n: feld(f) for n, f in da(s.w).items()}
    s.schreibt()
    e = s.ruft()
    assert s.steht() == ["tafel", "netz", "liste", "kasten"] and not e.get("is_error")  # nichts doppelt
    nachher = {n: feld(f) for n, f in da(s.w).items()}
    assert nachher["tafel"] == vorher["tafel"] and len(gesendet(s.w, "zeichne")) == 3  # die Tafel stand von Anfang an fest, und nichts wurde neu gezeichnet
    p = gesendet(s.w, "verlege")[-1]
    for n in ("ablauf", "zutaten"):  # erst wenn alles dasteht, gleitet jedes an seinen Platz; was dabei in seinem Feld weiter wird (das Netz), setzt die Seite neu
        (l, o, r, u), (l2, o2, r2, u2), nr = vorher[n], nachher[n], da(s.w)[n]["nr"]
        assert (nr in p["je"]) != (nr in p["neu"])
        if nr in p["je"]:
            assert abs((r2 - l2) / (r - l) - p["je"][nr][0]) < 0.02 and abs((u2 - o2) / (u - o) - p["je"][nr][0]) < 0.02
    t, netz, liste, satz = (nachher[n] for n in ("tafel", "ablauf", "zutaten", "merke"))
    assert satz[3] <= liste[1] and satz[0] == liste[0] and max(satz[2], liste[2]) < netz[0]  # links der Satz und was dazugehört, rechts das Bild
    assert abs(netz[1] + netz[3] - t[1] - t[3]) < 0.04 * (t[3] - t[1])
    assert text(e).startswith("OK Platz: netz «ablauf»") and "kasten «merke»" in text(e)
    assert all(z[1] >= 299 for z in s.w.drawings) and gesendet(s.w, "wischen") == []


def test_ohne_tafel_bekommt_es_einen_gemeinsamen_grund():
    s = Schreiber({"formen": [NETZ, LISTE]})
    s.schreibt(', {"form": "liste"')
    bis(lambda: s.steht() == ["tafel", "netz"])
    e = s.schreibt().ruft()
    assert s.steht() == ["tafel", "netz", "liste"] and "tafel" not in text(e)


def test_eine_einzige_form_wartet_auf_den_aufruf():
    s = Schreiber({"formen": [TAFEL, NETZ], "fertig": True}).schreibt()
    assert s.formen() == []
    s.ruft()
    assert s.steht() == ["tafel", "netz"]


def test_die_tafel_steht_frueh_fest_und_waechst_nur_gleitend():
    """Während Claude schreibt, steht sie still. Reicht der Platz nicht, gleitet sie auf die nächste feste Grösse, immer um die Mitte, und trägt am Schluss alles."""
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE, MERKE, {**LISTE, "name": "l2", "text": "Mehr"}, {**NETZ, "name": "n2", "text": "Nochmals"}, {**LISTE, "name": "l3", "text": "Und mehr", "eintraege": ["Ein Eintrag, der mehrere Zeilen braucht, weil er so viel zu sagen hat"] * 7}]})
    s.schreibt(', {"form": "liste"')
    bis(lambda: len(s.formen()) == 2)
    zuerst = da(s.w)["tafel"]
    s.schreibt().ruft()
    t = da(s.w)["tafel"]
    assert (zuerst["groesse"], t["groesse"]) == ("mittel", "gross")
    for q in (zuerst, t):
        assert abs((q["x"] + q["x2"]) / 2 - s.w.view.image_width / 2) <= 1
    felder = [tuple(p["k"]) for p in gesendet(s.w, "verlege")]
    assert felder and len(set(felder)) == 1 and felder[0][2:] == s.w.view.to_screen(t["x2"], t["y2"]) and not any(p.get("eile") for p in gesendet(s.w, "verlege"))
    for n, f in da(s.w).items():
        if n != "tafel":
            assert t["x"] < f["x"] and t["y"] < f["y"] and f["x2"] < t["x2"] and f["y2"] < t["y2"]


@pytest.mark.parametrize("formen", [[{"form": "kreis", "x": 10, "y": 10, "x2": 90, "y2": 60}, {"form": "text", "x": 5, "y": 5, "text": "da"}, NETZ],
                                    [{**NETZ, "x": 100, "y": 100, "x2": 400, "y2": 300}, LISTE], [{**MODELL, "vorlage": "Alt"}, LISTE]])
def test_marken_koordinaten_und_vorlagen_warten_immer(formen):
    s = Schreiber({"formen": formen}).schreibt()
    s.m.cancel("Test")
    assert s.formen() == [] and s.w.drawings == []


def test_an_einer_stehenden_tafel_zeichnet_erst_der_aufruf_weiter():
    s = Schreiber({"formen": [LISTE, MERKE]}, vorher=lambda w: w.run_round([at.ruf("zeichne", formen=[TAFEL, NETZ])]))
    s.schreibt()
    faden = s.m._current.thread
    faden.join(5)
    assert s.formen() == []
    s.ruft()
    assert s.steht() == ["liste", "kasten"]


def test_neues_thema_wischt_zuerst():
    s = Schreiber({"vorher_wischen": True, "formen": [TAFEL, LISTE, MERKE]}, vorher=lambda w: w.run_round([at.ruf("zeichne", formen=[{**TAFEL, "text": "Alt"}, NETZ])]))
    s.schreibt(', {"form": "kasten"')
    bis(lambda: s.steht() == ["tafel", "liste"])
    assert set(da(s.w)) == {"tafel", "zutaten"}
    s.schreibt().ruft()
    assert set(da(s.w)) == {"tafel", "zutaten", "merke"} and s.steht() == ["tafel", "liste", "kasten"]


def test_kommt_das_wischen_erst_am_schluss_bleibt_nur_das_neue():
    s = Schreiber({"formen": [TAFEL, LISTE, MERKE], "vorher_wischen": True}, vorher=lambda w: w._w_zeichne([{"form": "text", "x": 5, "y": 5, "text": "alt"}]))
    s.schreibt(', {"form": "kasten"')
    bis(lambda: len(s.formen()) == 2)
    s.schreibt().ruft()
    assert set(da(s.w)) == {"tafel", "zutaten", "merke"} and s.steht() == ["tafel", "liste", "kasten"]


@pytest.mark.parametrize("eingabe", [{"formen": [TAFEL, LISTE, MERKE], "wo": "unten links"}, {"formen": [TAFEL, LISTE, MERKE], "bleiben": True}])
def test_was_erst_am_schluss_steht_gilt_trotzdem(eingabe):
    """Ort und "bleiben" nennt Claude meist zuerst. Tut er es nicht, ordnet der Aufruf neu, und am Schluss steht alles genau einmal da."""
    s = Schreiber(eingabe)
    s.schreibt(', {"form": "kasten"')
    bis(lambda: len(s.formen()) == 2)
    e = s.schreibt().ruft()
    assert not e.get("is_error") and sorted(f["form"] for f in da(s.w).values()) == ["kasten", "liste", "tafel"] and len(s.w.drawings) == 3
    if "wo" in eingabe:
        assert feld(da(s.w)["zutaten"])[0] < s.w.view.image_width * 0.4
    else:
        assert all(f["bleibt"] for f in da(s.w).values())


def test_bleiben_zuerst_genannt_bleibt_von_anfang_an():
    s = Schreiber({"bleiben": True, "formen": [TAFEL, LISTE, MERKE]})
    s.schreibt(', {"form": "kasten"')
    bis(lambda: len(s.formen()) == 2)
    s.schreibt().ruft()
    assert all(p["bleibt"] for p in gesendet(s.w, "zeichne")) and len(s.formen()) == 3


@pytest.mark.parametrize("gesehen", [1, 2])
def test_kein_platz_mehr_dann_ordnet_der_aufruf_alles_wie_sonst(gesehen):
    viele = [{**LISTE, "name": f"l{i}", "text": f"Liste {i}", "eintraege": [f"Eintrag Nummer {j} mit Text" for j in range(8)]} for i in range(9)]
    s, allein = Schreiber({"formen": [TAFEL, *viele]}), tor()
    s.schreibt(', {"form": "liste"', mal=gesehen + 1)
    bis(lambda: len(s.formen()) == gesehen + 1)
    e = s.schreibt().ruft()
    allein.run_round([at.ruf("zeichne", formen=[TAFEL, *viele])])
    assert not e.get("is_error") and {n: feld(f) for n, f in da(s.w).items()} == {n: feld(f) for n, f in da(allein).items()}


# -- 3. Fehler, Abbruch, Stopp: nichts Halbes ------------------------------------------------------------------------------------
FALSCH = {"form": "matrix", "text": "A =", "zeilen": []}


def test_eine_falsche_form_laesst_nichts_stehen_und_sagt_dasselbe_wie_sonst():
    eingabe = {"formen": [TAFEL, NETZ, FALSCH]}
    s = Schreiber(eingabe)
    s.schreibt(', {"form": "matrix"')
    bis(lambda: len(s.formen()) == 2)
    e, soll = s.schreibt().ruft(), tor().run_round([at.ruf("zeichne", **eingabe)])[0]
    assert e["is_error"] and text(e) == text(soll) and s.w.drawings == []
    assert len(gesendet(s.w, "wischen")[-1]["nrn"]) == 2
    richtig = {"formen": [TAFEL, NETZ, MERKE]}  # Claude schickt es nochmals
    assert not s.ruft(richtig).get("is_error") and sorted(da(s.w)) == ["ablauf", "merke", "tafel"]


def test_schema_falsch_laesst_auch_nichts_stehen():
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE], "gibtsnicht": 1})
    s.schreibt(', {"form": "liste"')
    bis(lambda: len(s.formen()) == 2)
    assert s.schreibt().ruft()["is_error"] and s.w.drawings == []


@pytest.mark.parametrize("wie", ["strom_endet", "claude_schreibt_weiter", "abgelehnt", "kaputt"])
def test_der_aufruf_kommt_nie(wie):
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE, MERKE]})
    s.schreibt(', {"form": "liste"')
    bis(lambda: len(s.formen()) == 2)
    if wie == "strom_endet":
        s.m.cancel("Ende")
    elif wie == "claude_schreibt_weiter":
        s.m.on_event({"type": "message_start"})
    elif wie == "abgelehnt":  # Claude Code konnte die Eingabe nicht lesen und sagt es Claude selbst
        s.m.on_results(["anderer"])
        assert s.w.drawings
        s.m.on_results(["t1"])
    else:
        s.roh = s.roh[:s.ab] + "]]]" + s.roh[s.ab:]
        s.schreibt()
        assert s.m._current.stream.broken and len(s.formen()) == 2
        s.m.on_results(["t1"])
    assert s.w.drawings == [] and s.m._current is None
    z = ereignisse(s.w.log, "eingabe")
    assert len(z) == 1 and z[0]["grund"]


def test_stopp_mitten_im_zeichnen():
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE, MERKE]})
    s.schreibt(', {"form": "liste"')
    bis(lambda: len(s.formen()) == 2)
    s.w.stop.set()
    s.schreibt()
    with pytest.raises(errors.Stopped):
        s.ruft()
    s.m.cancel("gestoppt")
    assert len(s.formen()) == 2 and s.w.drawings == []


def test_wisch_weg_waehrend_er_schreibt():
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE, MERKE]})
    s.schreibt(', {"form": "liste"')
    bis(lambda: len(s.formen()) == 2)
    s.w.wipe_everything()
    e = s.schreibt().ruft()
    assert not e.get("is_error") and sorted(da(s.w)) == ["ablauf", "merke", "tafel", "zutaten"]  # wie früher: Der Auftrag zeichnet danach


def test_die_tafel_zieht_dazwischen_um():
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE]})
    s.schreibt(', {"form": "liste"')
    bis(lambda: len(s.formen()) == 2)
    assert s.w.move_board("unten links")
    e = s.schreibt().ruft()
    assert not e.get("is_error") and sorted(da(s.w)) == ["ablauf", "tafel", "zutaten"] and len(s.w.drawings) == 3


def test_nach_einem_klick_in_derselben_antwort_wird_nichts_vorgezogen():
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE]})
    s.m.cancel("neu")
    s.m.on_event({"type": "message_start"})
    s.m.on_event({"type": "content_block_start", "index": 0, "content_block": {"type": "tool_use", "id": "a", "name": "mcp__dirigent__left_click"}})
    s.beginnt(1, "b")
    assert s.m._current is None  # sonst käme die Zeichnung vor dem Klick


@pytest.mark.parametrize("sperre", ["aus", "lernt", "plant", "stopp", "redet"])
def test_dieselben_schranken_wie_beim_aufruf(sperre):
    s = Schreiber({"formen": [TAFEL, NETZ, LISTE]}, an=sperre != "aus")
    if sperre == "lernt":
        s.w.task.teaches_routine = "x"
    elif sperre == "plant":
        s.w.task.plan = object()
    elif sperre == "stopp":
        s.w.stop.set()
    elif sperre == "redet":
        s.w.user.talks_over = lambda: True
    s.schreibt()
    assert s.m._current.thread is None and s.formen() == []


# -- 4. Ein 3D-Modell wächst ---------------------------------------------------------------------------------------------------------
def test_das_modell_waechst_teil_um_teil_im_selben_feld():
    s = Schreiber({"formen": [MODELL], "dauer_s": 300, "fertig": True})
    s.schreibt('"Teil 0"}')
    assert s.formen() == []
    s.schreibt('"Teil 1"}')
    bis(lambda: s.steht() == ["tafel", "modell"])
    f = s.formen()[1]
    assert len(f["teile"]) == 2 and f["schnitt"] == "viertel" and s.w.features.models.entries == {}  # gemerkt wird es erst, wenn es ganz ist
    s.schreibt('"Teil 4"}')
    s.clock.t += MODEL_INTERVAL_S
    bis(lambda: len(gesendet(s.w, "raum")) == 1)
    s.schreibt()
    e = s.ruft()
    raum = gesendet(s.w, "raum")
    assert [len(r["aendern"]["teile"]) for r in raum] == [5, 8] and s.steht() == ["tafel", "modell"]
    assert raum[0]["aendern"]["teile"][:2] == f["teile"]  # was stand, blieb genau gleich
    m, t = da(s.w)["werk"], da(s.w)["tafel"]
    assert len(m["teile"]) == 8 and t["groesse"] == "gross" and all(p["k"] == [*s.w.view.to_screen(t["x"], t["y"]), *s.w.view.to_screen(t["x2"], t["y2"])] for p in gesendet(s.w, "verlege"))  # nur das Modell gleitet am Schluss in die Mitte
    assert abs((m["x"] + m["x2"]) - (t["x"] + t["x2"])) <= 2 and m["x2"] - m["x"] >= s.w.view.to_image(f["x2"], 0)[0] - s.w.view.to_image(f["x"], 0)[0] - 2
    assert "Modell «Triebwerk» gemerkt" in text(e) and len(s.w.features.models.entries["Triebwerk"]["form"]["teile"]) == 8
    allein = tor()
    allein.run_round([at.ruf("zeichne", formen=[MODELL])])
    ist, soll = m, da(allein)["werk"]
    assert {k: ist[k] for k in ("text", "teile", "schnitt", "zerlegt", "blick", "zoom")} == {k: soll[k] for k in ("text", "teile", "schnitt", "zerlegt", "blick", "zoom")}


def test_nicht_oefter_als_die_buehne_gleiten_kann():
    s = Schreiber({"formen": [MODELL]})
    s.schreibt('"Teil 1"}')
    bis(lambda: len(s.formen()) == 2)
    s.schreibt('"Teil 6"}', stueck=1)
    assert gesendet(s.w, "raum") == []


def test_nach_dem_modell_kommt_noch_etwas_dazu():
    s = Schreiber({"formen": [TAFEL, MODELL, MERKE]})
    s.schreibt('"Teil 1"}')
    bis(lambda: s.steht() == ["tafel", "modell"])
    s.schreibt().ruft()
    assert s.steht() == ["tafel", "modell", "kasten"] and len(da(s.w)["werk"]["teile"]) == 8


def test_ein_falsches_teil_laesst_kein_halbes_modell_stehen():
    schlecht = {**MODELL, "teile": [*TEILE[:4], {"art": "kugel", "punkte": [[0, 0, 0]], "text": "ohne r"}]}
    s = Schreiber({"formen": [schlecht]})
    s.schreibt('"Teil 1"}')
    bis(lambda: len(s.formen()) == 2)
    e = s.schreibt().ruft()
    assert e["is_error"] and "braucht r" in text(e) and s.w.drawings == [] and s.w.features.models.entries == {}


def test_ein_altes_gemerktes_modell_geht_bei_einem_abbruch_nicht_verloren():
    s = Schreiber({"formen": [MODELL]})
    s.w.features.models.remember({**MODELL, "teile": TEILE[:3]})
    s.schreibt('"Teil 5"}')
    bis(lambda: len(s.formen()) == 2)
    s.m.cancel("Ende")
    assert len(s.w.features.models.entries["Triebwerk"]["form"]["teile"]) == 3 and s.w.drawings == []


def test_haelt_sich_claude_nicht_an_die_reihenfolge_gilt_am_schluss_trotzdem_alles():
    """schnitt nach den Teilen: Es steht erst ungeschnitten da und wird am Schluss aufgeschnitten."""
    s = Schreiber({"formen": [{"form": "modell", "text": "Triebwerk", "teile": TEILE, "schnitt": "halb", "hervor": ["Teil 2"]}]})
    s.schreibt('"Teil 1"}')
    bis(lambda: len(s.formen()) == 2)
    assert s.formen()[1]["schnitt"] == ""
    s.schreibt().ruft()
    letztes = gesendet(s.w, "raum")[-1]
    assert letztes["aendern"]["schnitt"] == "halb" and letztes["hervor"] == ["Teil 2"]


# -- 5. erklaere: der erste Schritt, während Claude den zweiten schreibt ---------------------------------------------------------
def test_der_erste_satz_ist_zu_hoeren_waehrend_claude_noch_schreibt():
    s = Schreiber(LEKTION, "erklaere", schnell=False)
    s.schreibt('"kanten": [{"von": "a", "nach": "b"}]}]')
    assert s.w.voice.said == []
    s.schreibt("}")
    bis(lambda: s.w.voice.said == ["Hefe frisst Zucker."])
    assert s.steht() == ["tafel", "netz"] and s.w.explaining and s.w.first_action_at is not None and s.w.first_tool == "erklaere"
    s.schreibt()
    aus = []
    f = threading.Thread(target=lambda: aus.append(s.ruft()), daemon=True)
    f.start()
    for n in range(1, 5):  # jeder Satz zu Ende, dann der nächste
        bis(lambda: len(s.w.voice.said) == n)
        s.w.voice.weiter.release()
    f.join(10)
    assert s.w.voice.said == [x["satz"] for x in SCHRITTE] and s.steht() == ["tafel", "netz", "kasten", "liste"]
    assert "in 4 Schritten erklärt" in text(aus[0]) and "Was braucht Hefe?" in text(aus[0]) and not s.w.explaining
    assert [(p["n"], p["von"]) for p in gesendet(s.w, "schritt")][-1] == (5, 4) and [p["n"] for p in gesendet(s.w, "schritt")] == [1, 2, 3, 4, 5]
    assert [z["name"] for p in gesendet(s.w, "hebe") for z in p["ziele"]] == ["ablauf", "merke"]
    assert len(gesendet(s.w, "unterricht")) == 1


@pytest.mark.parametrize("bis_schritt", [1, 2, 3, 4])
def test_egal_wie_weit_er_schon_ist_jeder_schritt_kommt_genau_einmal(bis_schritt):
    s = Schreiber(LEKTION, "erklaere")
    marken = ['"nach": "b"}]}]}', '"hervor": ["a"]}]}', '"Wasser"]}]}', '"name": "merke"}]}']
    for n in range(bis_schritt):
        s.schreibt(marken[n])
        bis(lambda: len(s.w.voice.said) == n + 1)
    e = s.schreibt().ruft()
    assert s.w.voice.said == [x["satz"] for x in SCHRITTE] and s.steht() == ["tafel", "netz", "kasten", "liste"] and "in 4 Schritten" in text(e)
    felder = [feld(f) for f in da(s.w).values() if f["form"] != "tafel"]
    assert all(not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]) for i, a in enumerate(felder) for b in felder[i + 1:])


def test_derselbe_name_aendert_sich_an_seiner_stelle():
    schritte = [{"satz": "Zuerst so.", "formen": [NETZ]}, {"satz": "Dann so.", "formen": [{**NETZ, "knoten": [{"id": "a", "text": "Hefe", "farbe": "rot"}, {"id": "b", "text": "Zucker"}]}]}]
    s = Schreiber({"titel": "x", "frage": "Klar?", "schritte": schritte}, "erklaere")
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    s.schreibt().ruft()
    alt, neu = [f for f in s.formen() if f["form"] == "netz"]
    assert neu["ersetzt"] == alt["nr"] and abs(neu["x"] - alt["x"]) < 3 and abs(neu["y"] - alt["y"]) < 3 and len([f for f in da(s.w).values() if f["form"] == "netz"]) == 1


def test_volle_tafel_dann_die_naechste():
    gross = lambda i: {**LISTE, "name": f"l{i}", "text": f"Liste {i}", "eintraege": [f"Eintrag Nummer {j} mit etwas Text" for j in range(11)]}  # noqa: E731
    schritte = [{"satz": f"Satz {i} dazu.", "formen": [gross(i)]} for i in range(6)]
    s = Schreiber({"titel": "Viel", "frage": "Klar?", "schritte": schritte}, "erklaere")
    s.schreibt('Text"]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    e = s.schreibt().ruft()
    assert not e.get("is_error") and s.w.voice.said == [x["satz"] for x in schritte]
    assert s.steht().count("tafel") >= 2 and s.steht().count("liste") >= 6
    tafel = feld([f for f in da(s.w).values() if f["form"] == "tafel"][0])
    assert all(tafel[0] < f["x"] and f["x2"] < tafel[2] and f["y2"] < tafel[3] for f in da(s.w).values() if f["form"] == "liste")


def test_ein_fehler_in_einem_spaeteren_schritt_dann_wird_schon_gehoertes_uebersprungen():
    schlecht = {**LEKTION, "schritte": [*SCHRITTE[:2], {"satz": "Falsch.", "formen": [FALSCH]}]}
    s = Schreiber(schlecht, "erklaere")
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    e = s.schreibt().ruft()
    n = len(s.w.voice.said)  # der zweite kam vielleicht noch dazu
    assert e["is_error"] and f"Die ersten {n} Schritte hat der Nutzer schon gehört" in text(e) and not s.w.explaining
    # Claude schickt es richtig nochmals, wieder als Strom
    s.eingabe, s.roh, s.ab = LEKTION, json.dumps(LEKTION, ensure_ascii=False), 0
    s.m.on_event({"type": "message_start"})
    s.beginnt(kennung="t2")
    e = s.schreibt().ruft()
    assert not e.get("is_error") and s.w.voice.said == [x["satz"] for x in SCHRITTE]


def test_die_naechste_tafel_nimmt_mit_was_noch_gezeigt_wird():
    """Schritt 1 stand schon da, als der Aufruf kam. Zeigt ein späterer Schritt auf einer neuen Tafel wieder darauf, steht es auch dort."""
    gross = lambda i: {**LISTE, "name": f"l{i}", "text": f"Liste {i}", "eintraege": [f"Eintrag Nummer {j} mit etwas Text" for j in range(11)]}  # noqa: E731
    schritte = [{"satz": "Das Netz.", "formen": [NETZ]}, *({"satz": f"Satz {i} dazu.", "formen": [gross(i)]} for i in range(4)), {"satz": "Und nochmals das Netz.", "hebe": [{"name": "ablauf"}]}]
    s = Schreiber({"titel": "Viel", "frage": "Klar?", "schritte": schritte}, "erklaere")
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    assert not s.schreibt().ruft().get("is_error")
    assert "ablauf" in da(s.w) and s.steht().count("tafel") >= 2 and s.steht().count("netz") == 2
    assert gesendet(s.w, "hebe")[-1]["ziele"][0]["name"] == "ablauf"


def test_ein_anderer_fehler_danach_redet_nicht_von_der_erklaerung():
    s = Schreiber({**LEKTION, "schritte": [SCHRITTE[0], {"satz": "Falsch.", "formen": [FALSCH]}]}, "erklaere")
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    assert "schon gehört" in text(s.schreibt().ruft())
    e = s.w.run_round([at.ruf("wische", namen=["gibtsnicht"])])[0]
    assert e["is_error"] and "schon gehört" not in text(e)


def test_aus_dem_strom_laeuft_nie_eine_folge(monkeypatch):
    """Auch nicht, wenn sie wie eine Erklärung `schritte` hat, und auch nicht, wenn jemand den Leser dafür einträgt: Er kann nur zeichnen."""
    folge = {"titel": "x", "schritte": [{"satz": "Klick.", "werkzeug": "left_click", "coordinate": [10, 10]}, {"satz": "Enter.", "werkzeug": "key", "text": "Return"}]}
    s = Schreiber(folge, "folge").schreibt()
    assert s.m._current is None and s.w.hands.taten() == []
    monkeypatch.setattr(LiveDrawer, "_readers", lambda m: {"folge": m._explain, "left_click": m._draw})
    s = Schreiber(folge, "folge").schreibt()
    s.m._current.thread.join(5)
    s.m.cancel("Ende")
    assert s.w.hands.taten() == [] and s.w.voice.said == [] and s.formen() == [] and not ereignisse(s.w.log, "aufruf")


def test_der_faden_spricht_in_der_sprache_des_satzes(monkeypatch):
    from morph.common import texts
    gerufen = []
    monkeypatch.setattr(texts, "keeping_language", lambda ruf: gerufen.append(ruf) or ruf, raising=False)
    s = Schreiber(LEKTION, "erklaere").schreibt()
    s.ruft()
    assert len(gerufen) == 1


def test_bricht_der_strom_ab_endet_die_erklaerung_nach_dem_satz():
    s = Schreiber(LEKTION, "erklaere", schnell=False)
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    threading.Timer(0.05, s.w.voice.weiter.release).start()
    s.m.cancel("Ende")
    assert not s.w.explaining and s.m.has_spoken and len(s.w.voice.said) == 1


def test_stopp_mitten_im_vorgezogenen_satz():
    s = Schreiber(LEKTION, "erklaere", schnell=False)
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    s.w.stop.set()
    s.schreibt()
    with pytest.raises(errors.Stopped):  # der Aufruf kommt noch an: Er endet sofort und sagt nichts mehr
        s.ruft()
    s.m.cancel("gestoppt")  # wie am Ende jedes Auftrags
    assert len(s.w.voice.said) == 1 and not s.w.explaining


def test_hineinreden_und_weiter_im_vorgezogenen_schritt():
    s = Schreiber(LEKTION, "erklaere", schnell=False)
    s.schreibt('"nach": "b"}]}]}')
    bis(lambda: len(s.w.voice.said) == 1)
    wartet, echt = threading.Event(), s.w._wait_for_sentence
    s.w._wait_for_sentence = lambda: (wartet.set(), echt())
    s.w.interrupted.set()  # Sprechtaste
    assert wartet.wait(5)
    s.w.go_on()
    bis(lambda: len(s.w.voice.said) == 2)  # derselbe Satz nochmals von vorn
    assert s.w.voice.said == ["Hefe frisst Zucker."] * 2
    s.w.stop.set()
    s.m.cancel("Test")


def test_kommt_der_titel_erst_am_schluss_wartet_die_erklaerung():
    s = Schreiber({"schritte": SCHRITTE, "frage": "Klar?", "titel": "Gärung"}, "erklaere")
    s.schreibt('"satz": "Sie')
    s.m._current.thread.join(5)
    assert not s.m._current.thread.is_alive() and s.w.voice.said == []
    s.schreibt().ruft()
    assert s.w.voice.said == [x["satz"] for x in SCHRITTE] and s.formen()[0]["text"] == "Gärung"


# -- 6. Platz auf der wachsenden Tafel ------------------------------------------------------------------------------------------------
def test_fluss_nichts_ueberdeckt_sich_und_nichts_ragt_hinaus():
    zufall, formen = random.Random(7), [prepare_shape(f) for f in (NETZ, LISTE, MERKE, {"form": "formel", "text": "a^2 + b^2 = c^2"}, MODELL)]
    for _ in range(300):
        b, h = zufall.randint(500, 1400), zufall.randint(300, 780)
        tafel = {"form": "tafel", "text": zufall.choice(["", "Titel"]), "x": 40, "y": 30, "x2": 40 + b, "y2": 30 + h, "kopf": zufall.choice([50, 72])}
        (l, o, r_, u), fluss, gelegt = inner_area(tafel), Flow(tafel, zufall.choice([0.7, 1.0, 1.2])), []
        for _ in range(8):
            vorher = (fluss.x, fluss.y, fluss.row_height)
            neu = fluss.lay_out([zufall.choice(formen)])
            if neu is None:
                assert (fluss.x, fluss.y, fluss.row_height) == vorher
                continue
            r = feld(neu[0])
            assert all(not (r[0] < q[2] and q[0] < r[2] and r[1] < q[3] and q[1] < r[3]) for q in gelegt)
            assert l - 1 <= r[0] and o - 1 <= r[1] and r[2] <= r_ + 2 and r[3] <= u + 2
            gelegt.append(r)


def test_was_das_ganze_betrifft_steht_im_schema_vor_den_teilen():
    """Claude schreibt die Felder meist in dieser Reihenfolge."""
    z, e, f = tool_list.OWN_SCHEMAS["zeichne"], tool_list.OWN_SCHEMAS["erklaere"], tool_list._SHAPE
    for schema, davor, danach in ((z, ("wo", "vorher_wischen", "bleiben", "dauer_s"), "formen"), (e, ("titel", "frage", "wo", "spur"), "schritte"), (f, ("form", "text", "schnitt", "zerlegt", "blick", "vorlage"), "teile")):
        reihe = list(schema["properties"])
        assert all(reihe.index(n) < reihe.index(danach) for n in davor)


# -- 7. Durch Claude Code: der ganze Weg ------------------------------------------------------------------------------------------------
def schreibt_aufruf(c, name, eingabe, bis_dahin=None, ganz=True):
    """Claude Code reicht den Aufruf in Stücken weiter."""
    c.nr += 1
    b, roh = {"type": "tool_use", "id": f"{c.p.run_id}-{c.nr}", "name": f"mcp__dirigent__{name}", "input": {}}, json.dumps(eingabe, ensure_ascii=False)
    c.p.teil(type="message_start")
    c.p.teil(type="content_block_start", index=0, content_block=b)
    for i in range(0, len(roh), 9):
        c.p.teil(type="content_block_delta", index=0, delta={"type": "input_json_delta", "partial_json": roh[i:i + 9]})
        if bis_dahin and roh.find(bis_dahin) >= 0 and i >= roh.find(bis_dahin) + len(bis_dahin):
            return
    if ganz:
        c.p.teil(type="content_block_stop", index=0)
        c.p.zeile(type="assistant", message={"content": [{**b, "input": eingabe}]})
        c.p.teil(type="message_stop")


def erster(h):
    bis(lambda: any(q.geschickt.is_set() for q in h.prozesse))
    return Claude(h, next(q for q in h.prozesse if q.geschickt.is_set()))


def test_ueber_claude_code_steht_es_vor_dem_aufruf_und_zaehlt_als_erste_handlung(bau_abo):
    h, w, p = bau_abo()
    w.task.sentence_ended_at = w.clock()
    f, aus = auftrag(h, "Zeichne die Gärung")
    c, eingabe = erster(h), {"formen": [TAFEL, NETZ, LISTE, MERKE], "dauer_s": 300, "fertig": True}
    schreibt_aufruf(c, "zeichne", eingabe)
    bis(lambda: len(gesendet(w, "zeichne")) >= 1)
    erste = w.first_action_at
    assert erste is not None and not ereignisse(p, "aufruf")
    c.ruft("zeichne", **eingabe)
    c.fertig()
    assert fertig(f, aus).kind == "fertig" and [x["form"] for q in gesendet(w, "zeichne") for x in q["formen"]] == ["tafel", "netz", "liste", "kasten"]
    assert w.first_action_at == erste
    z = ereignisse(p, "eingabe")[0]
    assert z["name"] == "zeichne" and z["stuecke"] > 20 and z["zeichen"] == len(json.dumps(eingabe, ensure_ascii=False)) and {"dauer_s", "erstes_nach_s", "vor_s"} <= set(z) and "grund" not in z


def test_stirbt_claude_code_beim_erklaeren_beginnt_nichts_von_vorn(bau_abo, monkeypatch):
    h, w, p = bau_abo()
    gesagt = []
    monkeypatch.setattr(w, "_speak_once", lambda satz, m: gesagt.append(satz) or True)
    f, aus = auftrag(h, "Erklär mir Hefe")
    c = erster(h)
    schreibt_aufruf(c, "erklaere", LEKTION, bis_dahin='"nach": "b"}]}]}')
    bis(lambda: gesagt == ["Hefe frisst Zucker."])
    c.p.end()
    assert fertig(f, aus).kind == "fehler" and gesagt == ["Hefe frisst Zucker."] and sum(q.geschickt.is_set() for q in h.prozesse) == 1


def test_stirbt_er_beim_zeichnen_ist_die_tafel_wieder_leer(bau_abo):
    h, w, p = bau_abo()
    f, aus = auftrag(h, "Zeichne")
    c = erster(h)
    schreibt_aufruf(c, "zeichne", {"formen": [TAFEL, NETZ, LISTE]}, bis_dahin=', {"form": "liste"')
    bis(lambda: gesendet(w, "zeichne"))
    c.p.zeile(type="assistant", message={"content": [{"type": "text", "text": "Hm."}]})
    c.p.end()
    assert fertig(f, aus).kind == "fehler" and w.drawings == []


def test_vor_dem_fertigen_satz_wird_nichts_gezeichnet(bau_abo):
    """Beim Vorausdenken schreibt Claude schon, bevor der Nutzer ausgeredet hat: Das sieht der Mitzeichner nie."""
    h, w, p = bau_abo()
    h.think_ahead()
    c = Claude(h, h.prozesse[0])
    schreibt_aufruf(c, "zeichne", {"formen": [TAFEL, NETZ, LISTE]})
    c.thread = threading.Thread(target=c.ruft, args=("zeichne",), kwargs={"formen": [TAFEL, NETZ, LISTE]}, daemon=True)
    c.thread.start()
    assert h.voraus_an_der_schranke.wait(5) and w.stage.post == []
    gib(h, "Klick", KLICK)  # er hätte nur warten sollen: Der Auftrag geht an den zweiten
    assert w.drawings == [] and gesendet(w, "zeichne") == [] and [t[0] for t in w.hands.taten()] == ["left_click"]


def test_claude_code_soll_eingaben_laufend_schicken(monkeypatch):
    assert subscription_brain.environment()["CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING"] == "1"
    monkeypatch.setenv("CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING", "0")  # von Hand ausgeschaltet gilt
    assert subscription_brain.environment()["CLAUDE_CODE_ENABLE_FINE_GRAINED_TOOL_STREAMING"] == "0"


def test_schalter_in_den_einstellungen(bau_abo):
    h, _, _ = bau_abo(mitzeichnen=False)
    assert h.drawer.is_enabled() is False and bau_abo()[0].drawer.is_enabled() is True and configuration.read()["gehirn"]["mitzeichnen"] is True


def test_die_buehne_laesst_die_tafel_mitwachsen():
    js = (Path(toolbox.__file__).parent.parent / "web" / "buehne.js").read_text(encoding="utf-8")
    assert "verlege: message => {" in js and "glideBoard( board," in " ".join(js.split())
    assert BOARD_FORMS  # die Formen, die auf ihr stehen dürfen
