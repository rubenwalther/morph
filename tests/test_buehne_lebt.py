"""Die Bühne stirbt oder hängt (unter Windows geschehen am 23.12., nach einem 3D-Modell): Sie startet neu, sieht aus wie vorher, und warum, steht im Protokoll."""
import json
import subprocess
import sys
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.overlay import stage
from morph.common import configuration, texts
from morph.overlay.stage import Stage, is_model, illness

ECHT = subprocess.Popen
MODELL = {"art": "zeichne", "formen": [{"form": "modell", "text": "Triebwerk"}], "dauer_ms": 1000}
# Eine Bühne ohne Fenster: schreibt mit, was sie bekommt, und stirbt oder schweigt auf Befehl
PROZESS = """
import json, os, sys, time
aus = open(sys.argv[1], 'a', encoding='utf-8'); wie = sys.argv[2]; start = time.monotonic()
aus.write(json.dumps({'art': 'START', 'dreid': os.environ.get('DIRIGENT_3D')}) + '\\n'); aus.flush()
print(json.dumps({'art': 'antwort', 'nr': 0, 'pid': os.getpid()}), flush=True)
for z in sys.stdin:
    b = json.loads(z); aus.write(z); aus.flush()
    if b['art'] == 'stirb': os._exit(b.get('code', 5))
    if b['art'] == 'zeichne' and wie == '3d' and os.environ.get('DIRIGENT_3D') in b.get('bei', ['']): os._exit(5)
    if b['art'] == 'seite_weg':
        print(json.dumps({'art': 'antwort', 'nr': -1, 'grund': 'Seite abgestürzt: CrashedTerminationStatus, Code 5'}), flush=True); os._exit(0)
    if b['art'] == 'geladen': print(json.dumps({'art': 'antwort', 'nr': 0, 'geladen': True, 'qt': '6.11.0', 'chromium': '140.0'}), flush=True)
    if b['art'] == 'warnung': print(json.dumps({'art': 'antwort', 'nr': -2, 'meldung': 'Uncaught TypeError: x (Zeile 3)'}), flush=True)
    if b['art'] == 'schlafe': time.sleep(60)
    if b['art'] == 'puls' and wie != 'stumm':
        print(json.dumps({'art': 'antwort', 'nr': b['nr'], 'ok': True, 'geladen': True, 'leer_s': 99 if wie == 'leer' and os.environ.get('NR') == '1' else 0}), flush=True)
"""


class Protokoll:
    def __init__(self): self.lines = []
    def write(self, art, **k): self.lines.append((art, k))


@pytest.fixture
def bau(tmp_path, monkeypatch):
    gebaut, laeufe = [], []

    def neu(wie="", **mehr):
        def popen(befehl, env=None, **kw):
            laeufe.append(1)
            return ECHT([sys.executable, "-c", PROZESS, str(tmp_path / "post.jsonl"), wie], env={**env, "NR": str(len(laeufe))}, **kw)
        monkeypatch.setattr(stage.subprocess, "Popen", popen)
        b = Stage(True, Protokoll(), memory_file=tmp_path / "3d.json", **mehr)
        b.neu_da = []
        b.on_restart = b.neu_da.append
        b.post = lambda: [json.loads(z) for z in (tmp_path / "post.jsonl").read_text(encoding="utf-8").splitlines()] if (tmp_path / "post.jsonl").exists() else []
        gebaut.append(b)
        return b
    yield neu
    for b in gebaut:
        b.end()


def warte(was, s=8.0):
    ende = time.monotonic() + s
    while time.monotonic() < ende:
        if w := was():
            return w
        time.sleep(0.02)
    return was()


def test_stirbt_sie_startet_sie_neu_und_sieht_aus_wie_vorher(bau):
    b = bau()
    schirm = {"art": "schirm", "links": -1680, "oben": 0, "breite": 1680, "hoehe": 1050}
    for x in ({"art": "tafel", "ton": "dunkel"}, {"art": "zeiger", "an": True}, {"art": "schirm", "links": 0, "oben": 0, "breite": 9, "hoehe": 9}, schirm, {"art": "zeichne", "formen": [{"form": "tafel"}]},
              {"art": "karte", "aktion": "Senden"}, {"art": "karte_weg"}, {"art": "zustand", "zustand": "thinking"}, {"art": "stirb"}):
        b.send(x)
    assert warte(lambda: b.neu_da) == ["Prozess beendet, Code 5"] and b.is_alive()
    b.send({"art": "sage", "text": "da"})
    p = warte(lambda: (p := b.post()) and p[-1].get("text") == "da" and p)
    neu = p[[i for i, x in enumerate(p) if x["art"] == "START"][1]:]
    assert neu[1:] == [schirm, {"art": "tafel", "ton": "dunkel"}, {"art": "zeiger", "an": True}, {"art": "zustand", "zustand": "thinking"}, {"art": "sage", "text": "da"}]  # keine Zeichnung, keine Karte, die schon weg war
    (art, k), = b.log.lines
    assert art == "buehne_weg" and k["grund"] == "Prozess beendet, Code 5" and k["zuletzt"] == "stirb" and k["nach_3d_s"] is None and b.model_mode == ""


def test_eine_offene_karte_steht_danach_wieder_da(bau):
    b = bau()
    b.send({"art": "karte", "aktion": "Mail senden"})
    b.send({"art": "stirb"})
    assert warte(lambda: b.neu_da)
    assert warte(lambda: [x["art"] for x in b.post()].count("karte") == 2)


def test_nach_einem_3d_modell_zeichnet_sie_einfacher_und_merkt_es_sich(bau, tmp_path):
    b = bau("3d")
    b.send(MODELL | {"bei": [""]})
    assert warte(lambda: b.neu_da) and b.model_mode == "schlicht" and warte(lambda: b.post()[-1].get("dreid") == "schlicht")
    assert b.log.lines[0][1]["dreid"] == "voll" and b.log.lines[0][1]["nach_3d_s"] == 0
    b.send(MODELL | {"bei": ["schlicht"]})
    assert warte(lambda: len(b.neu_da) == 2) and b.model_mode == "aus"
    b.send(MODELL | {"bei": ["aus"]})
    assert warte(lambda: len(b.neu_da) == 3) and b.model_mode == "aus"
    assert Stage(False, None, memory_file=tmp_path / "3d.json").model_mode == "aus"  # auch nach dem nächsten Start
    (tmp_path / "3d.json").write_text(json.dumps({"dreid": "aus", "modell": "frueher"}), encoding="utf-8")
    assert Stage(False, None, memory_file=tmp_path / "3d.json").model_mode == ""  # eine neue Fassung des 3D-Teils versucht es wieder ganz
    (tmp_path / "3d.json").write_text("kaputt", encoding="utf-8")
    assert Stage(False, None, memory_file=tmp_path / "3d.json").model_mode == ""


def test_stuerzt_nur_die_seite_ab_steht_das_im_protokoll(bau):
    b = bau()
    b.send({"art": "seite_weg"})
    assert warte(lambda: b.neu_da) == ["Seite abgestürzt: CrashedTerminationStatus, Code 5"]


@pytest.mark.parametrize("wie, grund", [("stumm", "Prozess antwortet nicht"), ("leer", "bleibt leer seit 99 s")])
def test_haengt_sie_oder_bleibt_sie_leer_startet_sie_neu(bau, monkeypatch, wie, grund):
    monkeypatch.setattr(Stage, "PULSE_S", 0.1)
    monkeypatch.setattr(Stage, "HANGS_S", 0.5)
    b = bau(wie)
    erster = b.process
    assert warte(lambda: b.neu_da)[0] == grund and erster.wait(3) is not None and b.process is not erster


def test_ist_sie_gesund_bleibt_sie(bau, monkeypatch):
    monkeypatch.setattr(Stage, "PULSE_S", 0.05)
    b = bau()
    time.sleep(1.2)
    assert not b.neu_da and [x["art"] for x in b.post()].count("puls") > 5 and not b.log.lines


def test_nach_vielen_abstuerzen_bleibt_sie_aus_und_kommt_auf_wunsch_wieder(bau):
    b, aus = bau(), []
    b.on_off = aus.append
    for n in range(b.RESTARTS + 1):
        b.send({"art": "stirb", "code": n + 1})
        assert warte(lambda: len(b.neu_da) + len(aus) == n + 1)
    assert aus == [f"Prozess beendet, Code {b.RESTARTS + 1}"] and not b.is_alive() and b.ask({"art": "messen"}, 5.0) is None
    assert b.start_again("Nutzer sieht sie nicht") and b.is_alive()


def test_wer_auf_die_alte_wartet_wartet_nicht_bis_zum_schluss(bau):
    b, t = bau(), time.monotonic()
    threading.Timer(0.3, lambda: b.send({"art": "stirb"})).start()
    assert b.ask({"art": "fertig"}, 20.0) is None and time.monotonic() - t < 6


def test_nimmt_sie_nichts_mehr_an_haengt_das_hauptprogramm_nicht_mit(bau, monkeypatch):
    """Die Leitung ist voll, der Schreiber wartet: Neu starten lässt sie sich trotzdem, die Karte steht wieder da, und die alten Zeichnungen kommen nicht nochmals."""
    monkeypatch.setattr(Stage, "PULSE_S", 0.2)
    monkeypatch.setattr(Stage, "HANGS_S", 1.0)
    b = bau()
    b.send({"art": "karte", "aktion": "Mail senden"})
    b.send({"art": "schlafe"})
    for n in range(40):
        b.send({"art": "zeichne", "formen": [{"form": "text", "text": "x" * 20_000, "nr": n}]})
    b.send({"art": "zettel", "zettel": ["y" * 100_000]})  # mehr, als in die Leitung geht
    assert warte(lambda: b.neu_da, 6) == ["Prozess antwortet nicht"]
    b.send({"art": "sage", "text": "da"})

    def received():
        """Without the heartbeats, which queue up while the new process starts."""
        return [message for message in b.post() if message["art"] != "puls"]

    assert warte(lambda: (messages := received()) and messages[-1].get("text") == "da")
    kinds = [message["art"] for message in received()]
    second_start = kinds.index("START", kinds.index("START") + 1)
    assert kinds[second_start:] == ["START", "zettel", "karte", "sage"]


def test_der_grund_bleibt_auch_wenn_der_leser_ihr_ende_zuerst_merkt(bau, monkeypatch):
    b = bau()
    echt = b._died
    monkeypatch.setattr(b, "_died", lambda prozess, grund: echt(prozess, grund) if "beendet" in grund else None)  # nur der Leser meldet sich
    b.restart("bleibt leer seit 21 s")
    assert warte(lambda: b.neu_da) == ["bleibt leer seit 21 s"]


def test_was_die_seite_meldet_und_welches_qt_es_ist_steht_im_protokoll(bau):
    b = bau()
    assert b.is_missing()  # sie lädt noch: Eine Karte sähe niemand
    b.send({"art": "geladen"})
    b.send({"art": "warnung"})
    assert warte(lambda: len(b.log.lines) == 2) and not b.is_missing()
    (da, k), (meldung, m) = b.log.lines
    assert (da, k["qt"], k["chromium"], k["dreid"]) == ("buehne_da", "6.11.0", "140.0", "voll") and (meldung, m["meldung"]) == ("buehne_meldung", "Uncaught TypeError: x (Zeile 3)")
    assert not Stage(False, None).is_missing()  # ausgeschaltet fehlt sie nicht


@pytest.mark.parametrize("code, steht", [(5, "Prozess beendet, Code 5"), (3221225477, "Code 3221225477 (0xC0000005, Zugriff auf fremden Speicher)"), (-1073741819, "(0xC0000005, "), (0xC0000142, "(0xC0000142)")])
def test_der_code_von_windows_steht_in_worten_da(code, steht):
    assert steht in stage.how_it_ended(code)


def test_gewollt_einfacher_gilt_nicht_als_absturz_nach_3d(bau):
    b = bau()
    b.send(MODELL)
    b.simpler("schlicht")
    assert warte(lambda: b.neu_da) == ["3D ab jetzt schlicht, laut Selbsttest"] and b.model_mode == "schlicht"
    b.send(MODELL)
    b.simpler("")
    assert warte(lambda: len(b.neu_da) == 2) and b.model_mode == ""


def test_solange_die_anzeige_fehlt_laeuft_kein_countdown_ab():
    """Sonst geschähe etwas, das niemand kommen sah: Dann braucht es sein Ja."""
    import queue
    from morph.safety.approval_card import ApprovalCard
    b, fehlt = at.Buehne(), [False]
    b.is_missing = lambda: fehlt[0]
    f = ApprovalCard(b, at.Mund(), queue.Queue(), lambda: False, threading.Event(), 0.3, 1, Protokoll())
    assert f.countdown("Senden", "Mail", "Hallo", seconds=1) and not f.had_to_wait
    fehlt[0] = True
    assert not f.countdown("Senden", "Mail", "Hallo", seconds=1) and f.had_to_wait and f.reason == "zeit"


def test_beim_beenden_startet_nichts_neu(bau):
    b = bau()
    b.end()
    time.sleep(0.3)
    assert not b.neu_da and not b.log.lines and not b.is_alive()


def test_ohne_hueten_stirbt_sie_einfach(bau):  # die zweite Bühne von "Prüf dich"
    b = bau(watch=False)
    b.send({"art": "stirb"})
    assert warte(lambda: b.reason) == "Prozess beendet, Code 5" and not b.is_alive() and not b.neu_da


@pytest.mark.parametrize("stand, laedt, grund", [
    (None, 1, "Prozess antwortet nicht"), ({"geladen": False}, 10, ""), ({"geladen": False}, 130, "Seite lädt nicht"), ({"geladen": True, "seite_s": 4}, 9, ""),
    ({"geladen": True, "seite_s": 21}, 9, "Seite antwortet nicht seit 21 s"),
    ({"geladen": True, "zieht_s": 25}, 9, "Umzug hängt seit 25 s"), ({"geladen": True, "leer_s": 40}, 9, "bleibt leer seit 40 s")])
def test_woran_man_es_sieht(stand, laedt, grund):
    assert illness(stand, laedt) == grund


def test_was_3d_ist():
    assert is_model(MODELL) and is_model({"art": "raum", "drehe": True}) and not is_model({"art": "zeichne", "formen": [{"form": "tafel"}]}) and not is_model({"art": "sage"})


def test_die_seite_kennt_die_stufe():
    assert "const GPU_MODE = ''" in stage.page() and "const GPU_MODE = 'schlicht'" in stage.page("schlicht") and "const GPU_MODE = ''" in stage.page("'; boese()")


# -- "Ich sehe dich nicht mehr" ------------------------------------------------------------------------------------------------------------------
def dirigent(gesund=True):
    from morph.core.orchestrator import Morph
    texts.set_language("de")
    d = object.__new__(Morph)
    d.config, d.said = configuration.read(), []
    d.reply = d.said.append
    b = d.stage = at.Buehne()
    b.wieder_, b.is_alive = [], lambda: True
    b.start_again = lambda reason: b.wieder_.append(reason) or True
    b.ask = lambda command, time_limit: {"ok": True, "geladen": True} if gesund else None
    d.eyes = N(pointer_screen=lambda: 1, screen=lambda nr: (-1680, 0, 1680, 1050))
    d.tools = N(_as_mapping=lambda s: s, stage_on=lambda a: b.post.append(("auf", a)), stays_away_no_longer=lambda: b.post.append(("nicht mehr weg",)))
    return d


def test_er_kommt_dorthin_wo_die_maus_ist_und_beim_zweiten_mal_startet_die_anzeige_neu():
    d = dirigent()
    assert d.show_yourself() and ("auf", (-1680, 0, 1680, 1050)) in d.stage.post and {"art": "flieg", "x": -840, "y": 525} in d.stage.post
    assert "Hier bin ich" in d.said[-1] and not d.stage.wieder_
    assert d.show_yourself() and d.stage.wieder_ == ["Nutzer sieht sie nicht"] and "neu" in d.said[-1]


def test_ruehrt_sie_sich_nicht_startet_sie_gleich_neu():
    d = dirigent(gesund=False)
    assert d.show_yourself() and d.stage.wieder_ and not [p for p in d.stage.post if isinstance(p, dict) and p["art"] == "flieg"]


def test_nach_dem_neustart_holt_das_hauptprogramm_nach_was_fehlt(capsys):
    d, weg, video = dirigent(), [], []
    d.stage.pid, d.stage.model_mode = {4711}, "schlicht"
    d.tools.wipe_everything, d.curtain, d.bubble = lambda: weg.append(1), N(is_on=True, switch=video.append), d.said.append
    d._stage_restarted("Prozess beendet, Code 5")
    from morph.desktop import uia
    assert weg == [1] and video == [True] and 4711 in uia.OWN_PIDS and "wieder da" in d.said[-1]
    aus = capsys.readouterr().out
    assert "Code 5" in aus and "einfacher" in aus
    uia.OWN_PIDS.discard(4711)
