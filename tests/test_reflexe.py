"""Reflexe an einem nachgebauten Blockspiel und einer nachgebauten Klickfolge (spielwelt.py): Er liest die Pixel wirklich, rechnet wirklich und trifft wirklich. Und er tut nichts, was der Pförtner nicht ohne Frage erlaubt."""
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import numpy as np
import pytest

import spielwelt as sw
from morph.reflex import reflexes as R
from morph.safety.gatekeeper import Target
from morph.common.event_log import EventLog
from morph.tools.errors import Stopped

BRETT = [{"name": "brett", "art": "raster", "x": 460, "y": 140, "x2": 720, "y2": 660, "spalten": 10, "zeilen": 20}]
KNOEPFE = [{"name": n.lower(), "art": "stelle", "x": 100 + l, "y": 50 + o, "x2": 100 + l + b, "y2": 50 + o + h} for n, l, o, b, h in sw.Klickfolge.KNOEPFE]
FOLGE = """
taste("Escape")
warte(0.05)
klick("datei")
sitzt("Datei", warte_bis("exportieren", 1))
klick("exportieren")
sitzt("Exportieren", warte_bis("pdf", 1))
klick("pdf")
sitzt("PDF", warte_bis("querformat", 1))
klick("querformat")
sitzt("Querformat", warte_bis("fertigstellen", 1))
klick("fertigstellen")
"""


def baue(welt, tmp_path=None):
    gesendet, protokoll = [], EventLog(tmp_path / "p.jsonl" if tmp_path else None)
    r = R.Reflexes(tmp_path / "reflexe.json" if tmp_path else None, lambda: welt, gesendet.append, protokoll)
    r.explores = False  # das Ausprobieren davor prüft test_reflex_erkunden
    return r, R.ReflexTool(sw.werkzeuge(welt), r), gesendet


def ueb(wz, programm, felder=None, **mehr):
    return wz.do("ueben", mehr.pop("name", "Blockspiel"), felder=felder if felder is not None else BRETT, programm=programm, **mehr)


# -- Er kann es wirklich -------------------------------------------------------------------------------------------------------------------------
def test_spielt_das_blockspiel_lernt_es_und_kann_es_danach_ohne_claude(tmp_path):
    w = sw.Blockspiel(saat=2)
    r, wz, gesendet = baue(w, tmp_path)
    gelernt = []
    r.on_learned = lambda x, versuche, sonst: gelernt.append((x["titel"], versuche))
    erstes = ueb(wz, 'taste("r")\nfor i in range(6):\n    taste("space")\n    warte(0.1)\npunkte(0)', einheit="Reihen", ziel=10, rufe=["Spiel für mich"], hoechstens_s=40)
    assert "Versuch 1:" in erstes and "Raster brett jetzt (10 Spalten, 20 Zeilen" in erstes and not r.all_reflexes
    for _ in range(4):  # wie viel er in der Zeit rechnet, hängt vom Rechner ab: Eine Partie kann auch früh zu Ende sein
        if "Er kann es" in (text := ueb(wz, sw.BLOCKSPIEL, hoechstens_s=40)):
            break
    assert "Er kann es" in text and w.reihen >= 10 and "Reihen, bisher am besten" in text
    x = r.all_reflexes["blockspiel"]
    assert x["kann"] and x["zuerst"] == 0 and x["jetzt"] >= 10 and x["einheit"] == "Reihen"  # einheit und ziel gelten weiter, auch wenn Claude sie nicht wiederholt
    assert gelernt[0][0] == "Blockspiel" and gelernt[0][1][0] == 0.0 and gelernt[0][1][-1] == 1.0
    was = [g["was"] for g in gesendet if g["art"] == "reflex"]
    assert was[0] == "uebt" and was[-1] == "kann" and was.count("uebt") == was.count("versuch") >= 2 and "stand" in was
    # neu gestartet, das Fenster anderswo und nicht vorn: Er holt es und spielt, bis die Partie aus ist oder ihn jemand anhält
    r2, _, gesendet = baue(w, tmp_path)
    w.f, w.vorn_, start = [250, 120, 1000, 700], 8, w.clock()
    gelernt, v = r2.execute(r2.meant("Spiel mal Blockspiel für mich"), lambda: w.clock() - start > 25)
    assert w.vorn_ == 7 and v.ending in ("stopp", "fertig") and v.points >= 5 and not w.held_keys
    assert v.longest_ms < 400  # für einen Stein jede Lage: hier im Mittel um 10, auch auf einem ausgelasteten Rechner


def test_klickfolge_wird_so_schnell_wie_das_programm_antwortet(tmp_path):
    w = sw.Klickfolge()
    r, wz, _ = baue(w, tmp_path)
    blind = FOLGE.replace('warte_bis("exportieren", 1)', "True").replace('warte_bis("pdf", 1)', "True")
    text = ueb(wz, blind, KNOEPFE, name="Tabelle als PDF sichern")
    assert "wurde" not in text and "Handgriffen sitzen" in text and "Daneben" in text and w.schritt < 5  # zu früh geklickt: Er traf nichts, und das misst er selbst
    text = ueb(wz, FOLGE, [], name="Tabelle als PDF sichern")
    assert "Er kann es" in text and w.schritt == 5
    x = r.all_reflexes["tabelle als pdf sichern"]
    assert len(x["linie"]) == 5 and x["versuche"][0]["griffe"] != x["versuche"][1]["griffe"] == [0, 0, 0, 0]
    w.zurueck()
    _, v = r.execute("tabelle als pdf sichern")
    assert v.ending == "fertig" and w.schritt == 5 and v.seconds < 1.6  # der Verzug allein macht 1.1 s


def test_im_spiel_zaehlt_das_ziel_auch_wenn_ein_handgriff_daneben_ging():
    """So schrieb es das echte Opus 5.6 beim ersten Mal: punkte() und dazu sitzt() für Drehen und Schieben. Am Ziel ist der Versuch zu Ende, die Karte zeigt die Kurve."""
    w = sw.Blockspiel()
    r, wz, gesendet = baue(w)
    text = ueb(wz, 'for i in range(99):\n    sitzt("Drehen", i % 2 == 0)\n    punkte(i)\n    warte(0.05)', einheit="Reihen", ziel=21)
    assert "Er kann es" in text and "21 Reihen" in text and gesendet[0]["form"] == "punkte" and r.all_reflexes["blockspiel"]["jetzt"] == 21


def test_ist_die_partie_aus_drueckt_er_nicht_weiter_ins_leere():
    """Das echte Sonnet 5.5 spielte nach dem Ende noch zweieinhalb Minuten weiter, und der Nutzer hätte zugesehen."""
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    text = ueb(wz, 'while True:\n    x = raster("brett")\n    druecke("space")\n    warte(0.1)\n    punkte(3)', einheit="Reihen", ziel=99)
    assert "Die letzten Handgriffe änderten nichts mehr" in text and w.aus and float(text.split(" nach ")[1].split(" s")[0]) < 12
    text = ueb(wz, 'while True:\n    x = raster("brett")\n    warte(0.1)')  # die Partie ist noch aus, und er wartet auf einen Stein: So verlor das echte Sonnet zwei Versuche
    assert "Neu starten gehört an den Anfang" in text and "zählt nicht als Versuch" in text and float(text.split(" nach ")[1].split(" s")[0]) < 11
    w.neu()  # wartet er nur auf etwas, ohne zu drücken, ist das kein Ende
    assert "bis die Zeit um war" in ueb(wz, 'taste("r")\nwhile True:\n    x = raster("brett")\n    warte(0.1)', hoechstens_s=15)
    assert r.practising["daneben"] == 2 and not r.practising["versuche"][1:]


def test_er_uebt_so_lange_es_besser_wird_und_hoert_nach_vieren_ohne_fortschritt_ehrlich_auf():
    w = sw.Klickfolge()
    r, wz, gesendet = baue(w)
    for i in range(14):  # jedes Mal etwas weniger daneben: weit über acht Versuche hinaus
        text = ueb(wz, "\n".join(f'sitzt("g{j}", {j <= i})' for j in range(20)), KNOEPFE, name="x")
        assert f"Versuch {i + 1}: " in text and "Üben Sie jetzt gleich weiter" in text
    for i in range(4):
        text = ueb(wz, 'sitzt("g0", False)', KNOEPFE, name="x")
        assert ("4 Runden hintereinander brachten nichts mehr" in text and "keine Obergrenze" in text) == (i == 3) and ("Wechseln Sie den Ansatz" in text) == (i in (1, 2))
        assert i == 3 or "zurückgenommen. Bauen Sie auf dem besten auf" in text and "g13" in text  # mit dem besten Programm, nicht mit dem letzten
    assert sum(v == 0 for v in r.all_reflexes["x"]["versuche"][13]["griffe"]) == 14 and "j" not in r.all_reflexes["x"]["programm"].replace("False", "")
    with pytest.raises(R.ReflexError):  # im selben Auftrag nicht nochmals von vorn
        ueb(wz, 'sitzt("a", False)', KNOEPFE, name="x")
    assert r.practising is None and not r.all_reflexes["x"]["kann"] and gesendet[-1]["was"] == "weg"
    # ein Programm, das gar nicht zu lesen ist, zählt nicht als Versuch, geht aber auch nicht endlos
    for _ in range(R.MAX_FALSE_STARTS):
        assert "zählt nicht als Versuch" in ueb(wz, "import os", KNOEPFE, name="y")
    with pytest.raises(R.ReflexError):
        ueb(wz, "import os", KNOEPFE, name="y")


# -- Er hält an --------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("was", ["stopp", "esc", "maus", "fenster", "zeit"])
def test_haelt_innerhalb_eines_bildes_an_und_laesst_los(was):
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    seit = []

    def beim(jetzt):
        if jetzt - w.start > 1.0 and not seit:
            seit.append(jetzt)
            {"stopp": wz.tools.stop.set, "esc": lambda: setattr(w, "esc_", True), "maus": lambda: setattr(w, "maus_weg", True), "fenster": lambda: setattr(w, "vorn_", 8), "zeit": lambda: None}[was]()
    w.start, w.beim = w.clock(), beim
    programm = 'unten("left")\nwhile True:\n    unten("down")\n    warte(0.05)\n    x = raster("brett")'
    if was in ("stopp", "esc", "maus"):
        with pytest.raises(Stopped):
            ueb(wz, programm)
    else:
        text = ueb(wz, programm, hoechstens_s=2)
        assert ("Ein anderes Fenster" in text) == (was == "fenster")
    assert not w.held_keys  # nichts bleibt gedrückt
    hoch = [t for art, _, t in (g for g in w.done if len(g) == 3) if art == "hoch"][-1]
    assert was == "zeit" or hoch - seit[0] < 0.03


def test_haelt_auch_mitten_im_rechnen_an_ohne_je_zu_warten():
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    threading.Timer(0.15, wz.tools.stop.set).start()
    t = time.perf_counter()
    with pytest.raises(Stopped):
        ueb(wz, 'unten("left")\ni = 0\nwhile True:\n    i = (i + 1) % 7')
    assert time.perf_counter() - t < 0.6 and not w.held_keys


def test_mit_faeden_laesst_die_wache_los_auch_wenn_windows_haengt():
    """Fragt er Windows gerade, wo der Cursor steht, und Windows antwortet nicht, lässt trotzdem jemand die Taste los."""
    w = sw.Blockspiel()
    w.threads, w.start = True, time.perf_counter()
    w.sleep = time.sleep
    w.clock = time.perf_counter
    r, wz, _ = baue(w)
    oben = []
    alt = w.release
    w.release = lambda k: (oben.append(time.perf_counter()), alt(k))

    def haengt(x, y):
        wz.tools.stop.set()
        time.sleep(0.5)
        return Target(w.prozess_, w.titel_, "", "document")
    w.target_at = haengt
    t = time.perf_counter()
    with pytest.raises(Stopped):
        ueb(wz, 'unten("left")\nklick("brett", 1, 1)')
    assert oben and oben[0] - t < 0.3 and not [g for g in w.done if g[0] == "left_click"]


# -- Die Sperre ----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess,titel", [("slack.exe", "Lea (DM) - Arbeit - Slack"), ("discord.exe", "#allgemein - Discord"), ("chrome.exe", "WhatsApp - Google Chrome"), ("chrome.exe", "Claude - Google Chrome"), ("outlook.exe", "Posteingang - Outlook"),
                                           ("chrome.exe", "Posteingang (3) - Lea - Gmail - Google Chrome"), ("windowsterminal.exe", "PowerShell"), ("chrome.exe", "Checkout - Laden - Google Chrome"), ("chrome.exe", "PostFinance - Google Chrome"),
                                           ("1password.exe", "1Password"), ("chrome.exe", "Instagram - Google Chrome"), ("searchhost.exe", "Suche"), ("applicationframehost.exe", "WhatsApp")])
def test_in_diesen_fenstern_beginnt_er_gar_nicht(prozess, titel):
    w = sw.Blockspiel()
    w.prozess_, w.titel_ = prozess, titel
    r, wz, _ = baue(w)
    with pytest.raises(R.ReflexError):
        ueb(wz, 'taste("space")')
    assert not w.done


@pytest.mark.parametrize("lage,programm", [
    (Target("chrome.exe", "Seite - Google Chrome", "Jetzt kaufen", "button"), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Weiter", "button", visible="Zahlungspflichtig bestellen"), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Senden", "button"), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Konto löschen", "button"), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Passwort", "edit", password=True), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Kartennummer", "edit"), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Installieren", "button"), 'doppelklick("feld")'),
    (Target("windowsterminal.exe", "PowerShell", "", "pane"), 'klick("feld")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Passwort", "edit", password=True), 'taste("a")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Kommentar schreiben", "edit"), 'taste("eingabe")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Vorname", "edit"), 'taste("eingabe")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Adress- und Suchleiste", "edit"), 'taste("eingabe")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Senden", "button"), 'taste("leer")'),
    (Target("chrome.exe", "Seite - Google Chrome", "Senden", "button"), 'taste("Return")'),
    (Target("explorer.exe", "Downloads", "Rechnung.pdf", "listitem"), 'taste("Delete")'),
    (Target("whatsapp.exe", "WhatsApp", "", "edit"), 'taste("a")'),
])
def test_was_der_pfoertner_nicht_ohne_frage_erlaubt_tut_kein_reflex(lage, programm):
    w = sw.Blockspiel()
    w.target_at, w.fokus_ = (lambda x, y: lage), lage
    r, wz, _ = baue(w)
    text = ueb(wz, programm, [{"name": "feld", "art": "stelle", "x": 500, "y": 300}])
    assert "Das tut kein Reflex" in text or "Hier läuft kein Reflex" in text, text
    assert not w.done and not r.all_reflexes


def test_die_seite_wechselt_unter_ihm_zur_kasse():
    """Beim Start war es ein Spiel, mitten darin liegt eine Bezahlseite vorn: kein Klick und keine Taste mehr."""
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    w.start = w.clock()
    w.beim = lambda jetzt: jetzt - w.start > 0.5 and setattr(w, "titel_", "Kasse - Laden - Google Chrome")
    text = ueb(wz, 'while True:\n    taste("left")\n    warte(0.05)')
    assert "Hier läuft kein Reflex" in text
    assert all(t - w.start < 0.62 for _, _, t in w.done)


@pytest.mark.parametrize("taste", ["super", "alt+F4", "alt+Tab", "ctrl+w", "ctrl+t", "ctrl+2", "ctrl+Tab", "super+r", "a b", "gibtsnicht", "ctrl+Return", "ctrl+alt+Delete", ""])
def test_diese_tasten_verlassen_das_fenster_und_gehen_nie(taste):
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    text = ueb(wz, f'taste("{taste}")')
    assert "Zeile 1" in text and not w.done


def test_auch_taste_fuer_taste_keine_kartennummer():
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    text = ueb(wz, 'for z in "4111111111111111":\n    taste(z)')
    assert "Kartennummer" in text.replace("Karten- oder Konto", "Karten") and len([g for g in w.done if g[0] == "runter"]) == 15
    assert "Kartennummer" not in ueb(wz, 'for z in "31415926535897932384":\n    taste(z)\n    taste("left")')  # Ziffern in einem Spiel


def test_nur_in_seinem_fenster_und_nur_wo_es_wirklich_liegt():
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    assert "ausserhalb des Fensters" in ueb(wz, "klick(5, 5)")
    w.window_at = lambda x, y: 8  # etwas anderes liegt darüber
    assert "ein anderes Fenster" in ueb(wz, 'klick("brett", 2, 2)')
    assert not w.done
    with pytest.raises(R.ReflexError):  # ein Feld, das über das Fenster hinausragt
        ueb(wz, "warte()", [{"name": "x", "art": "stelle", "x": 5, "y": 5, "x2": 90, "y2": 90}], name="anderer")


def test_gesperrtes_ist_schwarz_bevor_er_es_liest():
    w = sw.Blockspiel()
    w.schwarz = [(0, 0, 3000, 400)]
    r, wz, _ = baue(w)
    text = ueb(wz, 'notiz(farbe(500, 200))\nnotiz(farbe(500, 640))')
    assert "(0, 0, 0)" in text and "(12, 13, 18)" in text
    assert "0 #0c0d12, 1 #000000" in text or "0 #000000" in text  # auch, was Claude danach vom Brett bekommt
    with pytest.raises(R.ReflexError):
        ueb(wz, 'finde("b")', [{"name": "b", "art": "bild", "x": 500, "y": 200, "x2": 530, "y2": 230}], name="b")


def test_das_fenster_wird_wieder_so_gross_wie_beim_ueben_und_bleibt_am_bildschirm():
    getan = []
    lage = {7: (1500, 700, 2300, 1200)}  # links, oben, rechts, unten: halb draussen
    w = N(monitors=lambda: [{"arbeit": (0, 0, 1920, 1040)}, {"arbeit": (1920, 0, 3840, 1080)}], visible_frame=lambda h: N(**dict(zip(("left", "top", "right", "bottom"), lage[h]))), title_of=lambda h: "Spiel", process_of=lambda h: "spiel.exe",
          set_rect=lambda h, x, y, b, u: getan.append((x, y, b, u)), place_window=lambda h, platz: getan.append(platz))
    b = R.Ground(w, None, None, None, sw.REGELN)
    b.place_window(b.window(7), 1000, 700)
    b.place_window(b.window(7), 1920, 1040)
    assert getan == [(920, 340, 1000, 700), "maximiert"]


def test_waehrend_er_die_sprechtaste_haelt_drueckt_er_nichts():
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    w.start, w.talking = w.clock(), True
    w.beim = lambda jetzt: jetzt - w.start > 0.8 and setattr(w, "talking", False)
    ueb(wz, 'taste("left")')
    assert w.done[0][2] - w.start >= 0.8


# -- Hinsehen -------------------------------------------------------------------------------------------------------------------------------------------
def test_raster_nummern_bleiben_und_fremdes_faellt_auf():
    f = R.Field("b", "raster", 10, 10, 40, 40, 4, 4)
    bild = np.zeros((60, 60, 3), np.uint8)
    bild[10:20, 10:20], bild[20:30, 20:30] = (200, 0, 0), (0, 0, 200)
    nummern, _ = R.as_numbers(R.grid_colours(bild, f, 0, 0), f.colours)
    assert nummern == [[1, 0, 0, 0], [0, 2, 0, 0], [0, 0, 0, 0], [0, 0, 0, 0]]
    bild[10:20, 10:20] = 0
    assert R.as_numbers(R.grid_colours(bild, f, 0, 0), f.colours)[0][1][1] == 2  # dieselbe Farbe, dieselbe Nummer
    w = sw.Blockspiel()
    r, wz, _ = baue(w)
    assert "nichts gemessen" in ueb(wz, 'x = raster("brett")\ntaste("left")') and not r.all_reflexes
    ueb(wz, 'x = raster("brett")\ntaste("left")\nsitzt("links", raster("brett") != x)')
    assert r.all_reflexes["blockspiel"]["kann"]
    w.bild = lambda: np.full((700, 1000, 3), 250, np.uint8)
    assert r.execute("blockspiel")[1].ending == "verrutscht"  # nicht mehr dasselbe Bild: Er spielt nicht blind weiter


def test_findet_ein_bild_wieder_auch_wenn_es_wandert():
    rausch = np.random.default_rng(4).integers(60, 90, (500, 800, 3)).astype(np.uint8)
    muster = np.random.default_rng(5).integers(0, 255, (24, 30, 3)).astype(np.uint8)
    rausch[310:334, 622:652] = np.clip(muster.astype(int) + 6, 0, 255)
    t = time.perf_counter()
    assert R.find_image(rausch, muster) == (622, 310)
    assert time.perf_counter() - t < 0.5
    rausch[310:334, 622:652] = 70
    assert R.find_image(rausch, muster) is None
    assert (R.unpack(R.pack(muster)) == muster).all()


# -- Die Sammlung und was er sagt ---------------------------------------------------------------------------------------------------------------------------
def gelernt(name, rufe=(), prozess="chrome.exe", fenster="Blockspiel", **mehr):
    return {"name": R.identifier(name), "titel": name, "wofuer": "", "rufe": list(rufe), "prozess": prozess, "fenster": fenster, "groesse": [1000, 700], "mass": [0.0, 0.0, 1.0, 1.0], "felder": [], "programm": "warte()", "einheit": "", "ziel": None,
            "kann": True, "versuche": [], "linie": [], "gelaufen": 0, "zuerst": 4.0, "jetzt": 1.0, "zeit": 1.0} | mehr


def test_welcher_satz_welchen_reflex_meint():
    r = R.Reflexes()
    r.all_reflexes = {x["name"]: x for x in (gelernt("Blockspiel", ["Tetris spielen"]), gelernt("Tabelle als PDF sichern", prozess="tabellen.exe", fenster="Umsatz"), gelernt("Schlange", kann=False))}
    vorn = lambda: ("chrome.exe", "Blockspiel - Google Chrome")  # noqa: E731
    for satz in ("Blockspiel", "Spiel Blockspiel", "Spiel mal das Blockspiel für mich", "Kannst du mal Tetris spielen", "Spiel Tetris", "Mach das Blockspiel wie immer", "Spiel für mich", "Übernimm du mal", "Mach du weiter", "Play it for me"):
        assert r.meant(satz, vorn) == "blockspiel", satz
    assert r.meant("Sichere die Tabelle als PDF") == r.meant("Tabelle als PDF sichern bitte") == "tabelle als pdf sichern"
    for satz in ("Üb das Blockspiel noch", "Wie funktioniert das Blockspiel?", "Spiel das Blockspiel schneller", "Vergiss das Blockspiel", "Spiel nicht Blockspiel", "Spiel Musik", "Spiel das neue Album von Lea", "Mach das Fenster zu", "Öffne Blockspiel im Browser und lies die Regeln vor", "Schlange",
                 "Schick Lea das Blockspiel", "Was ist Tetris?"):
        assert r.meant(satz, vorn) == "", satz
    assert r.meant("Spiel für mich", lambda: ("chrome.exe", "Zeitung - Google Chrome")) == ""  # hier kann er nichts


def test_sammlung_umbenennen_vergessen_zurueck_und_kaputte_datei(tmp_path):
    r = R.Reflexes(tmp_path / "reflexe.json")
    r.all_reflexes = {"blockspiel": gelernt("Blockspiel")}
    r.rename("blockspiel", "Klötze")
    assert r.meant("Blockspiel") == r.meant("Klötze") == "klötze"  # der alte Name geht weiter
    assert r.forget("klötze") and not r.all_reflexes and R.Reflexes(tmp_path / "reflexe.json").bring_back("klötze")["titel"] == "Klötze"
    assert "programm" not in json.dumps(r.for_app())
    (tmp_path / "reflexe.json").write_text('{"reflexe": [{"name": "x"}, 5, null], "alt": 3}', encoding="utf-8")
    assert not R.Reflexes(tmp_path / "reflexe.json").all_reflexes
    (tmp_path / "reflexe.json").write_text("{kaputt", encoding="utf-8")
    assert not R.Reflexes(tmp_path / "reflexe.json").all_reflexes and (tmp_path / "reflexe.kaputt").exists()


def test_ins_protokoll_kommen_nur_zahlen(tmp_path):
    w = sw.Klickfolge()
    r, wz, _ = baue(w, tmp_path)
    ueb(wz, FOLGE, KNOEPFE, name="Geheimer Bericht", wofuer="für Lea")
    text = (tmp_path / "p.jsonl").read_text(encoding="utf-8")
    assert "reflex_uebt" in text and not any(x in text for x in ("Geheim", "Lea", "Umsatz", "PDF", "klick("))


def test_ein_geaendertes_programm_auf_der_platte_bricht_auch_nicht_aus(tmp_path):
    """Schreibt jemand in reflexe.json hinein, gelten dieselben Grenzen: Es wird nie mit Python ausgeführt."""
    w = sw.Blockspiel()
    r, _, _ = baue(w, tmp_path)
    r.all_reflexes = {"x": gelernt("X", programm="__import__('os').system('echo ja')")}
    with pytest.raises(R.ReflexError):
        r.execute("x")
    assert not w.done


# -- Ein gelernter Reflex geht nie verloren (24.12.2026) -----------------------------------------------------------------------------------------------------
ALTE = Path(__file__).parent / "reflexe_alt"


@pytest.mark.parametrize("datei", ["f85313d.json", "81ce681.json"])
def test_reflexe_aus_aelteren_fassungen_bleiben_und_laufen(datei, tmp_path):
    """Mit dem Code dieser Stände geschrieben. Was er nicht lesen kann, bleibt unverändert in der Datei, und vor dem ersten Schreiben liegt eine Kopie daneben."""
    import test_webgrid as tw
    roh = json.loads((ALTE / datei).read_text(encoding="utf-8"))
    fremd = {"name": "aus der Zukunft", "felder": "ganz anders"}
    pfad = tmp_path / "reflexe.json"
    pfad.write_text(json.dumps(roh | {"reflexe": [*roh["reflexe"], fremd]}), encoding="utf-8")
    w = tw.Gitter()
    r = R.Reflexes(pfad, lambda: w)
    assert set(r.all_reflexes) == {"webgrid", "tabelle als pdf sichern", "blockspiel"} and all(x["kann"] for x in r.all_reflexes.values()) and "'Webgrid'" in r.text()
    _, v = r.execute("webgrid", at_most_s=3)
    assert v.ending == "zeit" and w.richtig > 20 and w.falsch == 0
    neu = json.loads(pfad.read_text(encoding="utf-8"))
    assert neu["unverstanden"] == [fremd] and len(neu["reflexe"]) == 3 and json.loads((tmp_path / "reflexe.vorher.json").read_text(encoding="utf-8"))["reflexe"][-1] == fremd
    assert set(R.Reflexes(pfad, lambda: w).all_reflexes) == set(r.all_reflexes)


def test_neue_woerter_der_sprache_machen_alte_programme_nicht_unbrauchbar():
    from morph.reflex.reflex_language import COMMANDS, Program
    for wort in sorted({*R.ABILITIES, *COMMANDS, "print", "sleep"}):
        aus = []
        Program(f"def {wort}(a):\n    return a + 1\nnotiz_({wort}(2))", {**R.ABILITIES, "notiz_": ("wert",)}).execute({"notiz_": aus.append})
        Program(f"{wort} = 4\nnotiz_({wort})", {**R.ABILITIES, "notiz_": ("wert",)}).execute({"notiz_": aus.append})
        assert aus == [3, 4], wort


def test_welcher_gilt_entscheiden_der_nutzer_das_spiel_und_die_fehlgriffe_nie_das_tempo():
    """24.12.2026: Der blinde Reflex war dreimal so schnell und verdrängte den guten, und auf "mach wieder den Reflex" lief wieder der blinde."""
    w = sw.Blockspiel(saat=2)
    r, wz, _ = baue(w)
    gefeiert = []
    r.on_learned = lambda x, versuche, sonst: bool(gefeiert.append(x["programm"])) or True
    blind = 'while True:\n    taste("left")\n    taste("up")\n    warte(0.01)'
    text = wz.do("sofort", "Blockspiel", programm=blind, hoechstens_s=6)
    assert not gefeiert and "sieht nicht hin" in text and not r.all_reflexes
    blind = 'while True:\n    taste("left")\n    taste("up")\n    warte_neu("brett", 0.01)'  # er sieht hin und richtet sich nicht danach
    w.neu()
    assert "nicht gemessen" in wz.do("sofort", "Blockspiel", felder=BRETT, programm=blind, hoechstens_s=6) and not gefeiert
    w.neu()
    text = wz.do("sofort", "Blockspiel", felder=BRETT, programm=sw.BLOCKSPIEL, hoechstens_s=6)  # nach der Kritik: langsamer und viel besser
    assert r.all_reflexes["blockspiel"]["programm"] == sw.BLOCKSPIEL.strip("\n") and "ist nicht als der, der gilt" not in text
    r.after_task()
    assert "Gemerkt" in wz.do("ergebnis", "Blockspiel", urteil="gut")
    wz.do("sofort", "Blockspiel", felder=BRETT, programm=blind, hoechstens_s=3)
    r.after_task()
    assert r.all_reflexes["blockspiel"]["programm"] == sw.BLOCKSPIEL.strip("\n")  # und wieder "mach den Reflex": der gute
    text = wz.do("sofort", "Blockspiel", felder=BRETT, programm=blind, hoechstens_s=3)
    assert "Gemerkt ist er nicht als der, der gilt: den bisherigen fand der Nutzer gut" in text and "Das kann er" not in text
    r.all_reflexes["blockspiel"]["urteil"] = ""
    r._last_ran["blockspiel"] = r.all_reflexes["blockspiel"]["programm"]
    assert "früheres Programm" not in wz.do("ergebnis", "Blockspiel", urteil="gut") and "gut" in r.text()


def test_wer_oefter_danebengreift_verdraengt_den_sauberen_nicht():
    import test_webgrid as tw
    import webgrid as wg
    w = tw.Gitter()
    r, wz, _ = baue(w)
    wz.do("sofort", "Raster", felder=tw.FELD, programm=wg.PROGRAMM, hoechstens_s=3)
    w.sleep(1)
    schlampig = 'while True:\n    f = flecken("feld", (31, 111, 255))\n    if f:\n        klick(f[0])\n        klick(230, 580)\n    warte_bis("feld", 0.05)'
    text = wz.do("sofort", "Raster", felder=tw.FELD, programm=schlampig, hoechstens_s=3)
    assert r.all_reflexes["raster"]["programm"] == wg.PROGRAMM.strip("\n") and "Das kann er ab jetzt" not in text
    assert "Nichts gemerkt, die Angabe fehlt" in wz.do("ergebnis", "Raster")


def test_ist_das_fenster_anders_gross_sagt_er_dass_es_ihn_noch_gibt_und_mit_neuen_orten_laeuft_er(tmp_path):
    import test_webgrid as tw
    pfad = tmp_path / "reflexe.json"
    pfad.write_text((ALTE / "f85313d.json").read_text(encoding="utf-8"), encoding="utf-8")
    w = tw.Gitter()
    w.f = [100, 50, 900, 650]
    w.place_window = lambda window, width, height: w.window(window.hwnd)  # es lässt sich nicht verstellen
    r = R.Reflexes(pfad, lambda: w)
    wz = R.ReflexTool(sw.werkzeuge(w), r)
    with pytest.raises(R.ReflexError, match="Den Reflex gibt es weiterhin"):
        wz.do("laufen", "webgrid")
    felder = [{**tw.FELD[0], "name": r.all_reflexes["webgrid"]["felder"][0]["name"]}]
    wz.do("laufen", "webgrid", felder=felder, hoechstens_s=3)
    assert w.richtig > 20 and w.falsch == 0 and r.all_reflexes["webgrid"]["groesse"] == [900, 650]
