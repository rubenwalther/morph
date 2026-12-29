"""Was Morph wirklich gerade tut, damit Aurora es zeigen kann (busy_sign.py): lesen, tippen, ziehen. Nur, was geschieht, nie ein Wort vom Inhalt, und nichts davon hält den Auftrag auf."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.desktop.uia_text import WindowText  # noqa: E402
from test_dokument import bau  # noqa: E402
from program_parts import main_source  # noqa: E402

FELD = Target("notepad.exe", "Unbenannt - Editor", "Text-Editor", "edit")


def post(w, was=None): return [p for p in w.stage.post if p["art"] == "taetig" and was in (None, p["was"])]


def fertig(w):
    ende = time.monotonic() + 5
    while any(t.name == "taetig schreibt" for t in threading.enumerate()) and time.monotonic() < ende:
        time.sleep(0.01)
    return post(w)


@pytest.fixture
def w():
    x = bau(text="Lieber Kunde, die Prämie bleibt gleich.\n" * 40)
    x.busy_sign.is_on = lambda: True
    x.hands.working_window = lambda punkt=None: (7, 100, 80, 900, 700)
    return x


# -- Lesen -----------------------------------------------------------------------------------------------------------------------------
def test_er_liest_und_die_buehne_erfaehrt_wo_und_dass_es_ging(w):
    w.run_round([at.ruf("dokument")])
    assert post(w) == [{"art": "taetig", "was": "liest", "an": True, "feld": [100, 80, 900, 700]}, {"art": "taetig", "was": "liest", "an": False, "gut": True}]
    assert "Prämie" not in json.dumps(w.stage.post, ensure_ascii=False)


def test_was_er_sich_gemerkt_hat_liest_er_nicht_nochmals(w):
    w.run_round([at.ruf("dokument")])
    n = len(post(w))
    w.run_round([at.ruf("dokument", suche="Prämie")])
    assert w.hands.gelesen == 1 and len(post(w)) == n


def test_ging_es_nicht_steht_es_auch_so_da(w):
    w.hands.window_text = lambda: (setattr(w.hands, "vorn", Target("chrome.exe", "Etwas anderes")), WindowText("x" * 500, "muster"))[1]
    e = w.run_round([at.ruf("dokument")])[0]
    assert e.get("is_error") and [p["an"] for p in post(w)] == [True, False] and post(w)[-1]["gut"] is False


def test_beim_blaettern_beginnt_jede_seite_neu(w):
    w.hands.window_text = lambda: WindowText("", "")  # Windows nennt keinen Text: Dann fotografiert er Seite für Seite
    w.run_round([at.ruf("dokument")])
    an = [p for p in post(w) if p["an"]]
    assert len(an) >= 2 and post(w)[-1] == {"art": "taetig", "was": "liest", "an": False, "gut": True} and len([p for p in post(w) if not p["an"]]) == 1


# -- Tippen ----------------------------------------------------------------------------------------------------------------------------
def tippe(w, text="Guten Tag, gerne."):
    w.hands.fokus = w.hands.vorn = FELD
    return w.run_round([at.ruf("type", True, text=text)])[0]


def test_beim_tippen_geht_sie_mit_dem_textcursor_mit(w):
    orte = iter([(300, 400, 301, 418), (360, 400, 361, 418)])
    letzter = [None]
    w.hands.text_cursor = lambda: letzter.__setitem__(0, next(orte, letzter[0])) or letzter[0]
    alt = w.hands.type_text
    w.hands.type_text = lambda text, halt: (time.sleep(0.2), alt(text, halt))[1]
    assert not tippe(w).get("is_error")
    p = fertig(w)
    assert [x.get("ort") for x in p] == [[300, 400, 301, 418], [360, 400, 361, 418], None] and p[-1]["an"] is False
    assert "gerne" not in json.dumps(w.stage.post, ensure_ascii=False)


def test_nennt_windows_keinen_textcursor_ist_es_das_feld_einmal(w):
    w.hands.text_cursor = lambda: None
    w.hands.writing_spot = lambda: (200, 300, 800, 340)
    tippe(w)
    assert fertig(w) == [{"art": "taetig", "was": "schreibt", "an": True, "feld": [200, 300, 800, 340]}, {"art": "taetig", "was": "schreibt", "an": False}]


def test_weiss_windows_nichts_sagt_er_auch_nichts(w):
    w.hands.text_cursor = w.hands.writing_spot = lambda: None
    tippe(w)
    assert fertig(w) == []


def test_der_auftrag_wartet_nie_darauf_und_ein_fehler_haelt_ihn_nicht_an(w):
    w.hands.text_cursor = lambda: time.sleep(1.5) or (1, 1, 2, 20)
    t = time.monotonic()
    assert not tippe(w).get("is_error") and time.monotonic() - t < 1.2

    def kaputt(): raise OSError("weg")
    w.hands.text_cursor = kaputt
    assert not tippe(w).get("is_error") and ("tippe" in str(w.hands.tat))


# -- Ziehen ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, typ, traegt", [("mail.exe", "listitem", True), ("mail.exe", "document", False), ("paint.exe", "custom", False)])
def test_nur_ein_ding_nimmt_die_maus_mit(w, prozess, typ, traegt):
    w.approval_card.antwort = True
    w.hands.target_at = lambda x, y: Target(prozess, "Fenster", "Rechnung" if typ == "listitem" else "", typ)
    w.run_round([at.ruf("left_click_drag", True, start_coordinate=[100, 100], coordinate=[300, 300])])
    [z] = [p for p in w.stage.post if p["art"] == "zug"]
    assert (z.get("traegt") is True) is traegt and any(t[0] == "ziehe" for t in w.hands.tat)


def test_greift_der_nutzer_zu_traegt_sie_nichts(w):
    w.approval_card.antwort = True
    w.hands.target_at = lambda x, y: Target("mail.exe", "Fenster", "Rechnung", "listitem")

    def ziehe(*a): raise OSError("Beim Ziehen bewegte der Nutzer die Maus, abgebrochen")
    w.hands.drag = ziehe
    w.run_round([at.ruf("left_click_drag", True, start_coordinate=[100, 100], coordinate=[300, 300])])
    assert post(w)[-1] == {"art": "taetig", "was": "traegt", "an": False}


# -- Gleich ------------------------------------------------------------------------------------------------------------------------------
def ruf(name): return {"type": "content_block_start", "content_block": {"type": "tool_use", "name": "mcp__dirigent__" + name}}
def gleich(w, n=1):
    ende = time.monotonic() + 3
    while len(post(w, "gleich")) < n and time.monotonic() < ende:
        time.sleep(0.01)
    return post(w, "gleich")


@pytest.mark.parametrize("name,soll", [("dokument", {"wie": "liest", "feld": [100, 80, 900, 700]}), ("type", {"wie": "schreibt", "ort": [300, 200, 301, 218]})])
def test_sobald_claude_das_werkzeug_nennt_ist_sie_unterwegs(w, name, soll):
    w.hands.text_cursor = lambda: (300, 200, 301, 218)
    w.busy_sign.event({"type": "message_start"})
    w.busy_sign.event(ruf(name))
    assert gleich(w) == [{"art": "taetig", "was": "gleich", "an": True, **soll}]
    w.busy_sign.event({"type": "message_start"})  # Claude schreibt schon die nächste Antwort, und es kam nicht dazu
    assert gleich(w, 2)[1:] == [{"art": "taetig", "was": "gleich", "an": False}]


def test_vor_dem_zweiten_aufruf_steht_der_ort_noch_nicht_fest(w):
    w.hands.text_cursor = lambda: (300, 200, 301, 218)
    w.busy_sign.event({"type": "message_start"})
    w.busy_sign.event(ruf("left_click"))
    w.busy_sign.event(ruf("type"))
    w.busy_sign.event(ruf("schwarm"))
    time.sleep(0.1)
    assert gleich(w, 2) == [{"art": "taetig", "was": "gleich", "an": True}] * 2  # nur: Bleib, es kommt noch etwas


def test_liest_er_dann_wirklich_nimmt_er_nichts_zurueck(w):
    w.busy_sign.event({"type": "message_start"})
    w.busy_sign.event(ruf("dokument"))
    gleich(w)
    w._w_dokument()
    w.busy_sign.event({"type": "message_start"})
    assert [p["was"] for p in post(w)] == ["gleich", "liest", "liest"]
    w.busy_sign.event(ruf("dokument"))  # jetzt hat er es sich gemerkt und liest vielleicht gar nicht mehr
    time.sleep(0.1)
    assert gleich(w, 2)[-1] == {"art": "taetig", "was": "gleich", "an": True}


def test_beim_ziehen_ist_sie_schon_an_der_stelle_und_fliegt_nicht_erst_ans_ziel(w):
    w.approval_card.antwort = True
    w.hands.target_at = lambda x, y: Target("mail.exe", "Fenster", "Rechnung", "listitem")
    w.run_round([at.ruf("left_click_drag", True, start_coordinate=[100, 100], coordinate=[400, 300])])
    alles = [p for p in w.stage.post if p["art"] in ("taetig", "flieg", "zug")]
    assert [p["art"] for p in alles][:2] == ["taetig", "zug"] and alles[0]["wie"] == "traegt" and alles[0]["ort"] == [alles[1]["x"], alles[1]["y"]] and alles[1]["traegt"]


# -- Bei Morph bleibt alles, wie es war --------------------------------------------------------------------------------------------------
def test_ist_die_figur_morph_geschieht_hier_nichts(w):
    w.busy_sign.is_on = lambda: False
    w.hands.text_cursor = lambda: (1, 1, 2, 20)
    w.busy_sign.event({"type": "message_start"})
    w.busy_sign.event(ruf("type"))
    w.run_round([at.ruf("dokument")])
    tippe(w)
    assert fertig(w) == []


def test_wer_die_figur_ist_sagt_die_einstellung():
    haupt = main_source()
    assert 'self.tools.busy_sign.is_on = lambda: configuration.skin(self.config)["wer"] == "aurora"' in haupt and "self.text_cursor = uia.writing_spot, windows.text_cursor" in haupt
