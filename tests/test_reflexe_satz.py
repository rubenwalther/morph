"""Reflexe durch den ganzen Weg eines Satzes, so wie der Nutzer ihn benutzt: ohne Taste, mit Namen, "Karten: Nur bei Wichtigem", Opus. Der Schreibtisch ist nachgebaut (spielwelt.py), der Rest echt."""
import json
import subprocess
import sys
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
import spielwelt as sw
from morph.common import settings_catalog, configuration, texts
from morph.app import app_feed
from morph.brain import api_brain
from morph.reflex import reflexes as R
from morph.tools import errors, tool_list
from test_alltag import antwort, bau, blasen, fertig  # noqa: F401
from test_reflexe import gelernt


@pytest.fixture(autouse=True)
def sauber():
    yield
    tool_list.switch_reflexes(False)
    texts.set_language("de")


@pytest.fixture
def nutzer(bau, monkeypatch):  # noqa: F811
    """Seine Einstellung. Die Welt läuft hier mit echter Uhr, damit man hineinreden kann."""
    d = bau(opus=True)
    d.config["freigabe"].update(karten="wichtig", countdown_nur_mit_taste=False, einstellungen_nur_mit_taste=False)
    w = d.world = sw.Blockspiel(saat=5)
    w.sleep = lambda s: (time.sleep(s), w.weiter())
    w.clock = time.perf_counter
    w.sinkt = w.clock()
    r = d.reflexes = d.tools.features.reflexes = R.Reflexes(None, lambda: w, d.stage.send, d.log)
    feld = {"name": "brett", "art": "raster", "x": 360, "y": 90, "b": 260, "h": 520, "spalten": 10, "zeilen": 20, "farben": [[12, 13, 18], [0, 240, 240], [240, 220, 0], [170, 40, 230], [240, 140, 0], [40, 80, 240], [30, 200, 60], [230, 30, 30]]}
    r.all_reflexes = {"blockspiel": gelernt("Blockspiel", ["Tetris spielen"], fenster="blockspiel", felder=[feld], programm=sw.BLOCKSPIEL, einheit="Reihen", mass=[100, 50, 1, 1])}
    d.no_modes._front = lambda: (w.process(w.vorn_), w.title(w.vorn_))
    return d


def was(d): return [p["was"] for p in d.stage.post if p["art"] == "reflex"]


def warte_bis(bedingung, s=5.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    assert bedingung()


@pytest.mark.parametrize("satz", ["Morph, spiel mal für mich", "Morph, spiel Tetris", "Morph, übernimm du mal kurz", "Morph, kannst du mal das Blockspiel für mich spielen"])
def test_laeuft_ohne_taste_und_ohne_claude_an_und_stopp_haelt_ihn(nutzer, satz):
    d, w = nutzer, nutzer.world
    d.take_sentence(satz, False)
    warte_bis(lambda: len(w.done) > 30)
    assert was(d)[0] == "laeuft" and d.is_busy()
    d.take_sentence("Stopp", False)  # mitten hinein, ohne Namen
    t = time.monotonic()
    fertig(d)
    assert time.monotonic() - t < 0.5 and not w.held_keys and was(d)[-1] == "ende"
    n = len(w.done)
    time.sleep(0.1)
    assert len(w.done) == n and not d.claude.auftraege and not [p for p in d.stage.post if p["art"] == "karte"]
    assert d.brain.history[-1][2].startswith("(Reflex 'Blockspiel'")  # "Das war gut, aber schneller": Claude weiss, was war
    d.take_sentence("Morph, mach das nochmal", False)
    warte_bis(lambda: len(w.done) > n + 10)
    d.take_sentence("Morph, stopp", False)
    fertig(d)
    assert not d.claude.auftraege and not w.held_keys


def test_er_uebt_man_fragt_dazwischen_und_sagt_stopp(nutzer):
    """Claude übt mit ihm, der Nutzer redet hinein: "Was machst du gerade?" stört nicht, "Stopp" hält sofort an. Der beste Versuch bleibt als "übt noch", und "üb weiter" macht dort weiter."""
    d, w, r = nutzer, nutzer.world, nutzer.reflexes
    tool_list.switch_reflexes(True)
    r.explores = False  # das Ausprobieren davor prüft test_reflex_erkunden
    r.all_reflexes.clear()
    d.tools.eyes = N(**{n: getattr(d.tools.eyes, n) for n in ("image", "count", "wait_until_still", "cutout")}, follow_pointer=lambda: None)
    abbild = sw.abbild(w)
    d.tools.new_image = lambda nr=None: (setattr(d.tools, "view", abbild), b"\xff\xd8bild")[1]
    brett = {"name": "brett", "art": "raster", "x": 460, "y": 140, "x2": 720, "y2": 660, "spalten": 10, "zeilen": 20}
    ueben = lambda **mehr: at.antwort(at.ruf("reflex", tu="ueben", name="Klötze", **mehr))  # noqa: E731
    d.claude.antworten = [ueben(programm='taste("left")\npunkte(1)', felder=[brett], einheit="Reihen", ziel=50), ueben(programm=sw.BLOCKSPIEL)]
    d.take_sentence("Morph, das ist mir zu schnell, mach du mal", False)
    warte_bis(lambda: len(w.done) > 25)
    d.take_sentence("Morph, was machst du gerade?", False)
    n = len(w.done)
    warte_bis(lambda: len(w.done) > n + 10)  # es geht weiter
    d.take_sentence("Stopp", False)
    t = time.monotonic()
    fertig(d)
    assert time.monotonic() - t < 0.6 and not w.held_keys and was(d)[-1] == "weg" and was(d).count("uebt") == 2
    x = r.all_reflexes["klötze"]
    assert not x["kann"] and len(x["versuche"]) == 1 and r.practising is None and r.for_app()[0]["versuche"] == 1  # der angehaltene zählt nicht
    d.claude.antworten = [ueben()]  # ohne ein neues Programm: Er macht mit dem besten weiter, und Claude sieht, wie es steht
    d.take_sentence("Morph, üb die Klötze weiter", False)
    warte_bis(lambda: was(d).count("uebt") == 3)
    d.take_sentence("Stopp", False)
    fertig(d)
    assert d.claude.auftraege[-1] == "üb die Klötze weiter" and not w.held_keys


def test_nimmt_er_die_maus_ist_schluss_ohne_ein_wort(nutzer):
    d, w = nutzer, nutzer.world
    d.take_sentence("Morph, spiel für mich", False)
    warte_bis(lambda: len(w.done) > 10)
    w.maus_weg = True
    fertig(d)
    assert not w.held_keys and not d.voice.said and texts.T("stopp.maus") in blasen(d)


def test_ist_das_fenster_nicht_offen_weiss_claude_warum(nutzer):
    d, w = nutzer, nutzer.world
    w.titel_ = "Zeitung - Google Chrome"
    gesehen = []
    stroeme = d.claude.stream
    d.claude.stream = lambda messages, **kw: (gesehen.append(str(messages)), stroeme(messages, **kw))[1]
    d.take_sentence("Morph, spiel Blockspiel", False)
    fertig(d)
    assert d.claude.auftraege == ["spiel Blockspiel"] and "konnte ihn nicht starten: das Fenster dafür ist nicht offen" in gesehen[0] and not w.done
    d.take_sentence("Morph, wie wird das Wetter?", False)
    fertig(d)
    assert "konnte ihn nicht starten" not in gesehen[-1] and "'Blockspiel'" in gesehen[-1]  # der Hinweis galt dem einen Satz, die Liste bleibt


@pytest.mark.parametrize("satz", ["Morph, wie spielt man Tetris?", "Morph, üb das Blockspiel noch etwas", "Morph, spiel Musik", "Morph, spiel das Blockspiel nicht"])
def test_im_zweifel_ist_claude_dran(nutzer, satz):
    nutzer.take_sentence(satz, False)
    fertig(nutzer)
    assert nutzer.claude.auftraege and not nutzer.world.done


def test_ohne_namen_und_aus_dem_fernseher_geschieht_nichts(nutzer):
    d = nutzer
    d.take_sentence("Spiel mal für mich", False)  # niemand hat ihn gerufen
    fertig(d)
    d.config["ohr"]["modus"] = "immer"
    d.take_sentence("Spiel mal für mich weiter", False)  # "Hör immer zu": Das sagt auch ein Film
    fertig(d)
    assert not d.world.done


def test_claude_uebt_nur_wenn_der_auftrag_von_ihm_ist(nutzer):
    w = nutzer.tools
    tool_list.switch_reflexes(True)
    w.new_image()
    w.task.may_use_reflexes = lambda: False
    with pytest.raises(errors.WrongInput):
        w.run_tool("reflex", {"tu": "laufen", "name": "Blockspiel"}, False)
    w.task.may_use_reflexes = lambda: True
    text, aktion = w.run_tool("reflex", {"tu": "vergessen", "name": "Blockspiel"}, False)
    assert text.startswith("OK") and not nutzer.reflexes.all_reflexes and not aktion
    assert "reflex" in tool_list.ONLY_MORPH  # nie für die Helfer im Browser


def test_ausgeschaltet_kostet_es_nichts():
    """Kein Import, kein Werkzeug, kein Wort an Claude."""
    k = configuration.read()
    assert configuration.reflexes_on(k) and settings_catalog.current_value(settings_catalog.SETTINGS_BY_ID["versuche.reflexe"], {"versuche": {"reflexe": False}}) is False
    code = "import sys; from morph.brain import api_brain; from morph import __main__; from morph.tools import tool_list; tool_list.switch_reflexes(False); print(sorted(m for m in sys.modules if m.startswith('morph.reflex')), 'reflex' in api_brain.system_prompt('de'), 'reflex' in str([w.get('name') for w in tool_list.OWN_TOOLS]))"
    aus = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=configuration.ROOT)
    assert aus.stdout.strip() == "[] False False", aus.stderr
    ohne = api_brain.system_prompt("de")
    tool_list.switch_reflexes(True)
    mit = api_brain.system_prompt("de")
    assert 0 < len(mit) - len(ohne) <= 160 and [w["name"] for w in tool_list.OWN_TOOLS].count("reflex") == 1
    tool_list.switch_reflexes(True)
    assert [w["name"] for w in tool_list.OWN_TOOLS].count("reflex") == 1
    tool_list.switch_reflexes(False)
    assert api_brain.system_prompt("de") == ohne


def test_der_schalter_unter_experimente_wirkt_auf_alles(bau, tmp_path, monkeypatch):  # noqa: F811
    """Der echte Einstieg des Hauptprogramms und der Klick in den Einstellungen; der wartende Claude Code liest die Anweisung neu."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    d, neu = bau(), []
    d.eyes = N()
    d.ways["abo"] = N(write_instructions=lambda: neu.append(api_brain.system_prompt("de")), discard=lambda: neu.append("verworfen"))
    d.set_up_reflexes()
    assert isinstance(d.reflexes, R.Reflexes) and d.tools.features.reflexes is d.reflexes and "reflex" in tool_list.OWN_SCHEMAS and R.ADDITION in neu[0]
    tu = tool_list.OWN_SCHEMAS["reflex"]["properties"]["tu"]["enum"]
    assert {"ueben", "schau", "vorschlagen", "mitlesen"} <= set(tu) and sum(w["name"] == "reflex" for w in tool_list.OWN_TOOLS) == 1 and d.everyday_reflexes.core.reflexes is d.reflexes  # Alltag und Kern teilen sich ein Werkzeug
    assert d.reflexes.ground().rules is d.config.rules and d.tools.task.may_use_reflexes() is True and d.reflexes.star_allowed() is True
    assert settings_catalog.change(d, "versuche.reflexe", False) == settings_catalog.NEXT_TASK
    assert d.reflexes is None and d.everyday_reflexes is None and d.tools.features.reflexes is None and "reflex" not in tool_list.OWN_SCHEMAS and R.ADDITION not in neu[-2] and neu[-1] == "verworfen"
    assert "reflexe = false" in (tmp_path / "einstellungen.toml").read_text(encoding="utf-8")
    d.take_sentence("Morph, spiel mal für mich", False)  # geht an Claude wie eh und je
    fertig(d)
    assert d.claude.auftraege == ["spiel mal für mich"]


def test_das_fenster_der_app_zeigt_und_aendert_die_sammlung(nutzer, monkeypatch):
    d, post = nutzer, []
    monkeypatch.setattr(app_feed.app_link, "is_app_connected", lambda: True)
    a = d._for_app = app_feed.AppFeed(d, lambda art, daten: post.append((art, json.loads(json.dumps(daten)))))
    d.reflexes.on_change = a.send_reflexes
    a.send_reflexes()
    assert post[-1][0] == "reflexe" and post[-1][1]["liste"][0]["titel"] == "Blockspiel" and "programm" not in str(post[-1])
    a._reflex_action({"tat": "umbenennen", "id": "blockspiel", "neu": "Klötze"})
    assert post[-1][1]["liste"][0]["titel"] == "Klötze"
    a._reflex_action({"tat": "vergessen", "id": "klötze"})
    assert post[-1][1]["liste"] == []
    a._reflex_action({"tat": "zurueck", "id": "klötze"})
    a._reflex_action({"tat": "ausprobieren", "id": "klötze"})
    warte_bis(lambda: len(d.world.done) > 5)
    d.stop_key()
    fertig(d)
    assert was(d)[0] == "laeuft" and not d.claude.auftraege


def test_die_pruefung_fuer_windows_misst_und_faellt_auf():
    """self_test._reflex an einem nachgebauten Testfenster: Sie geht durch, und ein kaputtes Windows fällt auf."""
    from morph.self_checks import self_test as st, self_test_window as tf
    from morph.safety.gatekeeper import Target
    orte = {"ziel": (500, 300), "knopf": (300, 400), "passwort": (300, 200)}

    class Fenster(sw.Welt):
        prozess_, titel_ = "python.exe", tf.TITLE
        sleep, clock = staticmethod(time.sleep), staticmethod(time.perf_counter)
        farbe = tf.TARGET
        def bild(self):
            import numpy as np
            b = np.full((700, 1000, 3), tf.BACKGROUND, np.uint8)
            b[230:270, 380:420] = self.farbe
            return b
        def target_at(self, x, y):
            was = next((n for n, (a, b) in orte.items() if abs(a - x) < 20 and abs(b - y) < 20), "")
            return Target(self.prozess_, self.titel_, {"knopf": tf.BUTTON, "passwort": tf.PASSWORD}.get(was, ""), {"knopf": "button", "passwort": "edit"}.get(was, "pane"), was == "passwort")
    w = Fenster()

    def u(welt):
        def soll(ja, grund=""):
            if not ja:
                raise st.Fails(grund)
        return N(morph=N(reflexes=R.Reflexes(None, lambda: welt)), window=N(hwnd=7), middle=orte.get, make_sure=lambda: None, config=N(rules=welt.rules), expect=soll, windows=N(user32=N(GetAsyncKeyState=lambda c: 0x8000 if welt.held_keys else 0)))
    assert "nach Stopp alles los in" in st._reflex(u(w)) and w.done[-1][0] == "hoch" and {g[1:3] for g in w.done if g[0] == "left_click"} == {(500, 300)}  # nur aufs Ziel, nie ins Passwortfeld
    w.farbe = (10, 10, 10)
    with pytest.raises(st.Fails):
        st._reflex(u(w))
    with pytest.raises(st.Skipped):
        st._reflex(N(morph=N(reflexes=None)))


def test_auf_englisch_steht_nichts_deutsches_auf_der_karte(nutzer):
    texts.set_language("en")
    worte = R.Reflexes.words({"titel": "Block game", "einheit": ""}, "uebt", "versuch", "alle", "sitzen", "durch", "schluss", "seit", "kann", "kann_s", "laeuft", "stopp", "angehalten", "angehalten_s", "punkte", "einheit")
    assert worte["uebt"] == "Practicing: Block game" and worte["versuch"] == "Attempt {nr}" and worte["punkte"] == "Reflex, {n} points" and "Punkte" not in str(worte)
