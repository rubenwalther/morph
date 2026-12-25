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
from dirigent import einstellungen, fuerapp, hirn, konfig, reflexe as R, texte
from dirigent import werkzeuge as wz
from test_alltag import antwort, bau, blasen, fertig  # noqa: F401
from test_reflexe import gelernt


@pytest.fixture(autouse=True)
def sauber():
    yield
    wz.reflex_schalten(False)
    texte.setze("de")


@pytest.fixture
def nutzer(bau, monkeypatch):  # noqa: F811
    """Seine Einstellung. Die Welt läuft hier mit echter Uhr, damit man hineinreden kann."""
    d = bau(opus=True)
    d.k["freigabe"].update(karten="wichtig", countdown_nur_mit_taste=False, einstellungen_nur_mit_taste=False)
    w = d.welt = sw.Blockspiel(saat=5)
    w.schlafe = lambda s: (time.sleep(s), w.weiter())
    w.uhr = time.perf_counter
    w.sinkt = w.uhr()
    r = d.reflexe = d.werkzeuge.reflexe = R.Reflexe(None, lambda: w, d.buehne.sende, d.protokoll)
    feld = {"name": "brett", "art": "raster", "x": 360, "y": 90, "b": 260, "h": 520, "spalten": 10, "zeilen": 20, "farben": [[12, 13, 18], [0, 240, 240], [240, 220, 0], [170, 40, 230], [240, 140, 0], [40, 80, 240], [30, 200, 60], [230, 30, 30]]}
    r.alle = {"blockspiel": gelernt("Blockspiel", ["Tetris spielen"], fenster="blockspiel", felder=[feld], programm=sw.BLOCKSPIEL, einheit="Reihen", mass=[100, 50, 1, 1])}
    d.ohnemodi._vorn = lambda: (w.prozess(w.vorn_), w.titel(w.vorn_))
    return d


def was(d): return [p["was"] for p in d.buehne.post if p["art"] == "reflex"]


def warte_bis(bedingung, s=5.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    assert bedingung()


@pytest.mark.parametrize("satz", ["Morph, spiel mal für mich", "Morph, spiel Tetris", "Morph, übernimm du mal kurz", "Morph, kannst du mal das Blockspiel für mich spielen"])
def test_laeuft_ohne_taste_und_ohne_claude_an_und_stopp_haelt_ihn(nutzer, satz):
    d, w = nutzer, nutzer.welt
    d.satz(satz, False)
    warte_bis(lambda: len(w.getan) > 30)
    assert was(d)[0] == "laeuft" and d.beschaeftigt()
    d.satz("Stopp", False)  # mitten hinein, ohne Namen
    t = time.monotonic()
    fertig(d)
    assert time.monotonic() - t < 0.5 and not w.unten and was(d)[-1] == "ende"
    n = len(w.getan)
    time.sleep(0.1)
    assert len(w.getan) == n and not d.claude.auftraege and not [p for p in d.buehne.post if p["art"] == "karte"]
    assert d.hirn.verlauf[-1][2].startswith("(Reflex 'Blockspiel'")  # "Das war gut, aber schneller": Claude weiss, was war
    d.satz("Morph, mach das nochmal", False)
    warte_bis(lambda: len(w.getan) > n + 10)
    d.satz("Morph, stopp", False)
    fertig(d)
    assert not d.claude.auftraege and not w.unten


def test_er_uebt_man_fragt_dazwischen_und_sagt_stopp(nutzer):
    """Claude übt mit ihm, der Nutzer redet hinein: "Was machst du gerade?" stört nicht, "Stopp" hält sofort an. Der beste Versuch bleibt als "übt noch", und "üb weiter" macht dort weiter."""
    d, w, r = nutzer, nutzer.welt, nutzer.reflexe
    wz.reflex_schalten(True)
    r.erkundet = False  # das Ausprobieren davor prüft test_reflex_erkunden
    r.alle.clear()
    d.werkzeuge.augen = N(**{n: getattr(d.werkzeuge.augen, n) for n in ("bild", "anzahl", "ruhe", "ausschnitt")}, folge_dem_zeiger=lambda: None)
    abbild = sw.abbild(w)
    d.werkzeuge.neues_bild = lambda nr=None: (setattr(d.werkzeuge, "abbild", abbild), b"\xff\xd8bild")[1]
    brett = {"name": "brett", "art": "raster", "x": 460, "y": 140, "x2": 720, "y2": 660, "spalten": 10, "zeilen": 20}
    ueben = lambda **mehr: at.antwort(at.ruf("reflex", tu="ueben", name="Klötze", **mehr))  # noqa: E731
    d.claude.antworten = [ueben(programm='taste("left")\npunkte(1)', felder=[brett], einheit="Reihen", ziel=50), ueben(programm=sw.BLOCKSPIEL)]
    d.satz("Morph, das ist mir zu schnell, mach du mal", False)
    warte_bis(lambda: len(w.getan) > 25)
    d.satz("Morph, was machst du gerade?", False)
    n = len(w.getan)
    warte_bis(lambda: len(w.getan) > n + 10)  # es geht weiter
    d.satz("Stopp", False)
    t = time.monotonic()
    fertig(d)
    assert time.monotonic() - t < 0.6 and not w.unten and was(d)[-1] == "weg" and was(d).count("uebt") == 2
    x = r.alle["klötze"]
    assert not x["kann"] and len(x["versuche"]) == 1 and r.uebt is None and r.fuer_app()[0]["versuche"] == 1  # der angehaltene zählt nicht
    d.claude.antworten = [ueben()]  # ohne ein neues Programm: Er macht mit dem besten weiter, und Claude sieht, wie es steht
    d.satz("Morph, üb die Klötze weiter", False)
    warte_bis(lambda: was(d).count("uebt") == 3)
    d.satz("Stopp", False)
    fertig(d)
    assert d.claude.auftraege[-1] == "üb die Klötze weiter" and not w.unten


def test_nimmt_er_die_maus_ist_schluss_ohne_ein_wort(nutzer):
    d, w = nutzer, nutzer.welt
    d.satz("Morph, spiel für mich", False)
    warte_bis(lambda: len(w.getan) > 10)
    w.maus_weg = True
    fertig(d)
    assert not w.unten and not d.mund.gesagt and texte.T("stopp.maus") in blasen(d)


def test_ist_das_fenster_nicht_offen_weiss_claude_warum(nutzer):
    d, w = nutzer, nutzer.welt
    w.titel_ = "Zeitung - Google Chrome"
    gesehen = []
    stroeme = d.claude.stream
    d.claude.stream = lambda messages, **kw: (gesehen.append(str(messages)), stroeme(messages, **kw))[1]
    d.satz("Morph, spiel Blockspiel", False)
    fertig(d)
    assert d.claude.auftraege == ["spiel Blockspiel"] and "konnte ihn nicht starten: das Fenster dafür ist nicht offen" in gesehen[0] and not w.getan
    d.satz("Morph, wie wird das Wetter?", False)
    fertig(d)
    assert "konnte ihn nicht starten" not in gesehen[-1] and "'Blockspiel'" in gesehen[-1]  # der Hinweis galt dem einen Satz, die Liste bleibt


@pytest.mark.parametrize("satz", ["Morph, wie spielt man Tetris?", "Morph, üb das Blockspiel noch etwas", "Morph, spiel Musik", "Morph, spiel das Blockspiel nicht"])
def test_im_zweifel_ist_claude_dran(nutzer, satz):
    nutzer.satz(satz, False)
    fertig(nutzer)
    assert nutzer.claude.auftraege and not nutzer.welt.getan


def test_ohne_namen_und_aus_dem_fernseher_geschieht_nichts(nutzer):
    d = nutzer
    d.satz("Spiel mal für mich", False)  # niemand hat ihn gerufen
    fertig(d)
    d.k["ohr"]["modus"] = "immer"
    d.satz("Spiel mal für mich weiter", False)  # "Hör immer zu": Das sagt auch ein Film
    fertig(d)
    assert not d.welt.getan


def test_claude_uebt_nur_wenn_der_auftrag_von_ihm_ist(nutzer):
    w = nutzer.werkzeuge
    wz.reflex_schalten(True)
    w.neues_bild()
    w.reflex_erlaubt = lambda: False
    with pytest.raises(wz.FalscheEingabe):
        w.fuehre_aus("reflex", {"tu": "laufen", "name": "Blockspiel"}, False)
    w.reflex_erlaubt = lambda: True
    text, aktion = w.fuehre_aus("reflex", {"tu": "vergessen", "name": "Blockspiel"}, False)
    assert text.startswith("OK") and not nutzer.reflexe.alle and not aktion
    assert "reflex" in wz.NUR_DIRIGENT  # nie für die Helfer im Browser


def test_ausgeschaltet_kostet_es_nichts():
    """Kein Import, kein Werkzeug, kein Wort an Claude."""
    k = konfig.lies()
    assert konfig.reflexe_an(k) and einstellungen.gilt_jetzt(einstellungen.NACH_ID["versuche.reflexe"], {"versuche": {"reflexe": False}}) is False
    code = "import sys; from dirigent import werkzeuge, hirn, __main__; werkzeuge.reflex_schalten(False); print(sorted(m for m in sys.modules if 'reflex' in m), 'reflex' in hirn.system_fuer('de'), 'reflex' in str([w.get('name') for w in werkzeuge.EIGENE]))"
    aus = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=konfig.WURZEL)
    assert aus.stdout.strip() == "[] False False", aus.stderr
    ohne = hirn.system_fuer("de")
    wz.reflex_schalten(True)
    mit = hirn.system_fuer("de")
    assert 0 < len(mit) - len(ohne) <= 160 and [w["name"] for w in wz.EIGENE].count("reflex") == 1
    wz.reflex_schalten(True)
    assert [w["name"] for w in wz.EIGENE].count("reflex") == 1
    wz.reflex_schalten(False)
    assert hirn.system_fuer("de") == ohne


def test_der_schalter_unter_experimente_wirkt_auf_alles(bau, tmp_path, monkeypatch):  # noqa: F811
    """Der echte Einstieg des Hauptprogramms und der Klick in den Einstellungen; der wartende Claude Code liest die Anweisung neu."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    d, neu = bau(), []
    d.augen = N()
    d.wege["abo"] = N(anweisung_schreiben=lambda: neu.append(hirn.system_fuer("de")), verwerfen=lambda: neu.append("verworfen"))
    d.reflexe_stellen()
    assert isinstance(d.reflexe, R.Reflexe) and d.werkzeuge.reflexe is d.reflexe and "reflex" in wz.EIGENE_NAMEN and R.ZUSATZ in neu[0]
    tu = wz.EIGENE_NAMEN["reflex"]["properties"]["tu"]["enum"]
    assert {"ueben", "schau", "vorschlagen", "mitlesen"} <= set(tu) and sum(w["name"] == "reflex" for w in wz.EIGENE) == 1 and d.reflexalltag.kern.r is d.reflexe  # Alltag und Kern teilen sich ein Werkzeug
    assert d.reflexe.boden().regeln is d.k.regeln and d.werkzeuge.reflex_erlaubt() is True and d.reflexe.stern() is True
    assert einstellungen.setze(d, "versuche.reflexe", False) == einstellungen.AUFTRAG
    assert d.reflexe is None and d.reflexalltag is None and d.werkzeuge.reflexe is None and "reflex" not in wz.EIGENE_NAMEN and R.ZUSATZ not in neu[-2] and neu[-1] == "verworfen"
    assert "reflexe = false" in (tmp_path / "einstellungen.toml").read_text(encoding="utf-8")
    d.satz("Morph, spiel mal für mich", False)  # geht an Claude wie eh und je
    fertig(d)
    assert d.claude.auftraege == ["spiel mal für mich"]


def test_das_fenster_der_app_zeigt_und_aendert_die_sammlung(nutzer, monkeypatch):
    d, post = nutzer, []
    monkeypatch.setattr(fuerapp.leitung, "app_da", lambda: True)
    a = d._fuer_app = fuerapp.FuerApp(d, lambda art, daten: post.append((art, json.loads(json.dumps(daten)))))
    d.reflexe.geaendert = a.reflexe
    a.reflexe()
    assert post[-1][0] == "reflexe" and post[-1][1]["liste"][0]["titel"] == "Blockspiel" and "programm" not in str(post[-1])
    a._tu_reflex({"tat": "umbenennen", "id": "blockspiel", "neu": "Klötze"})
    assert post[-1][1]["liste"][0]["titel"] == "Klötze"
    a._tu_reflex({"tat": "vergessen", "id": "klötze"})
    assert post[-1][1]["liste"] == []
    a._tu_reflex({"tat": "zurueck", "id": "klötze"})
    a._tu_reflex({"tat": "ausprobieren", "id": "klötze"})
    warte_bis(lambda: len(d.welt.getan) > 5)
    d.stopptaste()
    fertig(d)
    assert was(d)[0] == "laeuft" and not d.claude.auftraege


def test_die_pruefung_fuer_windows_misst_und_faellt_auf():
    """selbsttest._reflex an einem nachgebauten Testfenster: Sie geht durch, und ein kaputtes Windows fällt auf."""
    from dirigent import selbsttest as st, testfenster as tf
    from dirigent.pfoertner import Lage
    orte = {"ziel": (500, 300), "knopf": (300, 400), "passwort": (300, 200)}

    class Fenster(sw.Welt):
        prozess_, titel_ = "python.exe", tf.TITEL
        schlafe, uhr = staticmethod(time.sleep), staticmethod(time.perf_counter)
        farbe = tf.ZIEL
        def bild(self):
            import numpy as np
            b = np.full((700, 1000, 3), tf.GRUND, np.uint8)
            b[230:270, 380:420] = self.farbe
            return b
        def lage_bei(self, x, y):
            was = next((n for n, (a, b) in orte.items() if abs(a - x) < 20 and abs(b - y) < 20), "")
            return Lage(self.prozess_, self.titel_, {"knopf": tf.KNOPF, "passwort": tf.PASSWORT}.get(was, ""), {"knopf": "button", "passwort": "edit"}.get(was, "pane"), was == "passwort")
    w = Fenster()

    def u(welt):
        def soll(ja, grund=""):
            if not ja:
                raise st.GehtNicht(grund)
        return N(d=N(reflexe=R.Reflexe(None, lambda: welt)), fenster=N(hwnd=7), mitte=orte.get, sicher=lambda: None, k=N(regeln=welt.regeln), soll=soll, w=N(user32=N(GetAsyncKeyState=lambda c: 0x8000 if welt.unten else 0)))
    assert "nach Stopp alles los in" in st._reflex(u(w)) and w.getan[-1][0] == "hoch" and {g[1:3] for g in w.getan if g[0] == "left_click"} == {(500, 300)}  # nur aufs Ziel, nie ins Passwortfeld
    w.farbe = (10, 10, 10)
    with pytest.raises(st.GehtNicht):
        st._reflex(u(w))
    with pytest.raises(st.Ausgelassen):
        st._reflex(N(d=N(reflexe=None)))


def test_auf_englisch_steht_nichts_deutsches_auf_der_karte(nutzer):
    texte.setze("en")
    worte = R.Reflexe.worte({"titel": "Block game", "einheit": ""}, "uebt", "versuch", "alle", "sitzen", "durch", "schluss", "seit", "kann", "kann_s", "laeuft", "stopp", "angehalten", "angehalten_s", "punkte", "einheit")
    assert worte["uebt"] == "Practicing: Block game" and worte["versuch"] == "Attempt {nr}" and worte["punkte"] == "Reflex, {n} points" and "Punkte" not in str(worte)
