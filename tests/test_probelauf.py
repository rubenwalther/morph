"""Probelauf am PC 21.12. 15:20: verhörte Befehle (Stoppuhr, Videomodus), ein stiller fester Befehl ("Chrome left, notepad
right."), Videomodus ohne Hinweis stumm, Claude bediente die Uhr-App, und fürs Video: auf einem gewählten
Bildschirm arbeiten (Hauptmonitor rechts, gearbeitet wird links)."""
import queue
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import subscription_brain, api_brain  # noqa: E402
from morph.app import app  # noqa: E402
from morph.desktop import eyes as augenmodul, window_layouts  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio import hearing  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

QUELLE = Path(__file__).resolve().parent.parent
WECK = ["morph", "dirigent"]


@pytest.fixture(autouse=True)
def deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


# -- 1. Stoppuhr und Videomodus mit Hörfehlern und Sprachmix --------------------------------------------------------------
@pytest.mark.parametrize("satz,art,wert", [
    ("Stoppuch an.", "stoppuhr", "an"), ("Stopp Buch aus.", "stoppuhr", "aus"), ("Stop Uhr an", "stoppuhr", "an"),
    ("Stoppur aus", "stoppuhr", "aus"), ("Stopwatch on", "stoppuhr", "an"), ("stop watch off", "stoppuhr", "aus"),
    ("Stoppuhr an", "stoppuhr", "an"), ("Stopwatch an", "stoppuhr", "an"), ("Stoppuhr off", "stoppuhr", "aus"),
    ("Video Modus on.", "videomodus", "an"), ("Videomodus an", "videomodus", "an"), ("video mode an", "videomodus", "an"),
    ("Video-Modus aus", "videomodus", "aus"), ("Videomode off", "videomodus", "aus"), ("Video mode on!", "videomodus", "an"),
    ("Morph, Stoppuch an.", "stoppuhr", "an"), ("Morph Stopp Buch aus", "stoppuhr", "aus"),
    ("Morph, Video Modus on!", "videomodus", "an"), ("Hey Morph, video mode off.", "videomodus", "aus"),
    ("Dirigent, Stopwatch on", "stoppuhr", "an")])
def test_verhoerte_befehle_sind_feste_befehle(satz, art, wert):
    b = understanding.understand(satz, lambda n: False, WECK)
    assert (b.kind, b.parts) == (art, (wert,)), satz


@pytest.mark.parametrize("satz", ["Video an", "Stopp aus", "Spotify an", "Mach das Video aus", "Stop the video",
                                  "Öffne die Stoppuhr-App und starte einen Timer", "Wie funktioniert die Stoppuhr an meinem Handy",
                                  "Stopp Buch kaufen"])
def test_gegenbeispiele_sind_keine_stoppuhr(satz):
    assert understanding.understand(satz, lambda n: False, WECK).kind not in ("stoppuhr", "videomodus"), satz


def test_stopp_bleibt_notstopp():
    assert understanding.understand("Stopp", lambda n: False, WECK).kind == "stopp"
    assert understanding.stop_at_start("Stopp") and understanding.stop_at_start("Stopp, das ist falsch")
    # "Stop the video" war vorher schon kein früher Stopp und bleibt so (geht als Satz an Claude)
    assert not understanding.stop_at_start("Stop the video") and understanding.understand("Stop the video", lambda n: False, WECK).kind == "frei"


@pytest.mark.parametrize("teil", ["Stopp Buch", "Stopp Buch aus", "Stoppuch", "Stoppuch an", "Stop watch", "Stop Uhr an",
                                  "Stopp, Buch aus", "Stopwatch off"])
def test_stoppuhr_im_mitgeschriebenen_ist_kein_notstopp(teil):
    assert understanding.stop_at_start("Stop, uh, warte")  # ein Zögern bleibt ein Notstopp
    """Während eines Auftrags hält das Mitgeschriebene bei "Stopp ..." sofort an; ein Stoppuhr-Befehl darf das nie."""
    assert not understanding.stop_at_start(teil), teil


# -- Hilfen: ein Dirigent mit Attrappen -------------------------------------------------------------------------------------
class Mund:
    def __init__(self):
        self.said, self.gezeigt, self.speaking, self.sounding, self.muted = [], [], threading.Event(), threading.Event(), False

    def say(self, t):  # wie morph.audio.voice.Voice: stumm zählt beim Einreihen
        (self.gezeigt if self.muted else self.said).append(t)

    def silence(self): self.speaking.clear()


def dirigent(tmp_path, monkeypatch):
    from morph.core.orchestrator import Morph
    tmp_path.mkdir(parents=True, exist_ok=True)
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((QUELLE / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    d = object.__new__(Morph)
    d.config = configuration.read(tmp_path)
    d.log, d.way, d.stage, d.voice = EventLog(None), "api", at.Buehne(), Mund()
    d.ways = {"api": N(client=None, history=[])}
    d.brain = d.ways["api"]
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.work, d.stop = N(listening=threading.Event()), None, threading.Event()
    d.hands = at.Haende()
    d.apps = N(find=lambda n: ("app", n), launch=lambda n: (True, f"{n} wird geöffnet"))
    d.circles = N(has_any=lambda: False)
    d.figure = Figure(d.stage.send, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open)
    d.tools = Toolbox(d.hands, at.Augen(), d.stage, d.voice, at.Freigabe(), d.config.rules, d.log, d.stop)
    d.hand, d._own_window_away, d.report_screen = d.hands, lambda: None, lambda: None
    d.talk_key = N(is_stuck=False, since=None)
    d.cost_book = N(task_total=0.12, today_total=lambda: 0.5)
    d.client, d._swarm_leader, d._stopwatch = object(), None, None
    d.curtain = N(switch=lambda is_on, **kw: True)
    d.windows = N(close_window=lambda h: None)
    return d


def fenster(hwnd, prozess, titel, l, o, r, u, klein=False):
    return N(hwnd=hwnd, process=prozess, title=titel, left=l, top=o, right=r, bottom=u, minimized=klein)


# Zwei Bildschirme: links der normale Monitor (nicht der Hauptmonitor), rechts der Ultrawide als Hauptmonitor (Ecke 0, 0)
ZWEI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (-1920, 180, 0, 1260), "arbeit": (-1920, 180, 0, 1212)}]
DREI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (3440, 0, 5360, 1080), "arbeit": (3440, 0, 5360, 1032)},
        {"bereich": (-1920, 180, 0, 1260), "arbeit": (-1920, 180, 0, 1212)}]


# -- 2. Kein fester Befehl endet still ------------------------------------------------------------------------------------
def test_chrome_left_notepad_right_sagt_etwas_und_legt_beide_auf_einen_bildschirm(tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.hands.open = [fenster(1, "chrome.exe", "Neuer Tab - Google Chrome", 100, 100, 900, 700),
                      fenster(2, "notepad.exe", "Unbenannt - Editor", -1800, 300, -900, 900)]
    d.hands.monitore_liste = ZWEI
    d.hands.mouse = (500, 500)
    b = understanding.understand("Chrome left, notepad right.", lambda n: n in ("chrome", "notepad"), WECK)
    assert (b.kind, b.parts) == ("anordnen", ("chrome", "notepad"))
    assert d.run_fixed(b) is True
    assert "[fest]" in capsys.readouterr().out and d.voice.said[-1] == "Chrome links, Notepad rechts."
    rechtecke = {t[1]: t[2] for t in d.hands.taten() if t[0] == "rechteck"}
    assert rechtecke["Neuer Tab - Google Chrome"][0] == 0 and rechtecke["Unbenannt - Editor"][0] == 1720  # beide auf dem Schirm der Maus


def test_anordnen_ohne_fenster_sagt_es_und_gibt_an_claude(tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.apps = N(find=lambda n: None, launch=lambda n: (False, ""))
    assert d.run_fixed(understanding.Command("anordnen", "x", ("chrome", "gibtsnicht"))) is False
    assert "[fest]" in capsys.readouterr().out and "Gibtsnicht" in d.voice.said[-1]


@pytest.mark.parametrize("satz", ["wisch weg", "schlaf", "weiter", "lies vor", "Was hat das gekostet", "Nimm Opus", "Stoppuhr an",
                                  "Videomodus an", "Videomodus aus", "Schliesse Notepad", "öffne Notepad", "Hör immer zu",
                                  "Arbeite auf dem linken Bildschirm", "Denk gründlich", "Schneller Modus an"])
def test_jeder_feste_befehl_zeigt_eine_zeile_fest(satz, tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.hands.open = [fenster(1, "notepad.exe", "Unbenannt - Editor", 100, 100, 900, 700)]
    b = understanding.understand(satz, lambda n: n == "notepad", WECK)
    assert b.kind not in ("frei", "leer"), satz
    d.run_fixed(b)
    assert "[fest]" in capsys.readouterr().out, satz


# -- 3. Videomodus: hörbar ein letztes Mal, dann stumm; beim Start ein Hinweis ---------------------------------------------
def test_videomodus_an_ist_noch_zu_hoeren_dann_stumm(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.run_fixed(understanding.understand("Video Modus on.", lambda n: False, WECK))
    assert d.voice.said and d.voice.said[-1].startswith("Aufnahmen wie OBS zeigen") and "stumm" in d.voice.said[-1]
    assert d.voice.muted is True
    d.run_fixed(understanding.understand("Stoppuhr an", lambda n: False, WECK))
    assert d.voice.gezeigt and d.voice.said[-1].startswith("Aufnahmen wie OBS zeigen")  # jetzt nur noch in der Sprechblase
    d.run_fixed(understanding.understand("Videomodus aus", lambda n: False, WECK))
    assert d.voice.muted is False and d.voice.said[-1] == "Gut, Aufnahmen zeigen die Figur nicht mehr."


def test_start_im_videomodus_sagt_warum_es_still_ist(tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.config.values["buehne"]["videomodus"], d.voice.muted = True, True
    d._video_hint()
    assert "Der Videomodus ist noch an: Ich bin stumm" in capsys.readouterr().out
    assert any(p.get("text", "").startswith("Der Videomodus ist noch an: Ich bin stumm") for p in d.stage.post)
    texts.set_language("en")
    d._video_hint()
    assert "Video mode is still on: I'm muted" in capsys.readouterr().out
    d.config.values["buehne"]["videomodus"] = False
    d._video_hint()
    assert capsys.readouterr().out == ""


def test_stoppuhr_wird_beim_sprachwechsel_neu_beschriftet(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.run_fixed(understanding.understand("Stoppuhr an", lambda n: False, WECK))
    d._stopwatch["liste"].append({"text": "öffne Rechner", "s": 1.25, "fertig": True})
    d._show_stopwatch("halt", wert=1.25)
    d.run_fixed(understanding.understand("Switch to English", lambda n: False, WECK))
    uhr = [p for p in d.stage.post if p.get("art") == "stoppuhr"][-1]
    assert uhr["titel"] == "End of sentence to first action" and uhr["median_text"] == "Median 1.25 s of 1 tasks"
    assert uhr["zustand"] == "halt" and uhr["wert"] == 1.25


# -- 4. Claude bedient für "Stoppuhr" nicht die Uhr-App ---------------------------------------------------------------------
def test_anweisung_nennt_die_festen_befehle():
    for system in (api_brain.SYSTEM, api_brain.system_prompt("en"), api_brain.SYSTEM + subscription_brain.SUBSCRIPTION_ADDITION):
        assert '"Stoppuhr an"' in system and '"Videomodus an"' in system and "stopwatch on" in system and "Uhr-App" in system


# -- Wortliste für die Erkennung je Sprache ---------------------------------------------------------------------------------
def test_hoerwoerter_je_sprache():
    o = object.__new__(hearing.Ear)
    o.settings = {"sprache": "en", "weckwoerter": WECK}
    en = o.prompt()
    for wort in ("Notepad", "Calculator", "Chrome", "Brave", "YouTube", "Wikipedia", "stopwatch", "video mode", "on", "off"):
        assert wort in en, wort
    o.settings["sprache"] = "de"
    de = o.prompt()
    for wort in ("Editor", "Rechner", "Paint", "Stoppuhr", "Videomodus", "an", "aus", "Morph"):
        assert wort in de, wort
    assert "Stoppuhr an" not in de and "stopwatch on" not in en  # keine ganzen Befehle (Whisper wiederholt den Vorlauf)
    assert len(de) < 400 and len(en) < 400
    o.settings["woerter"] = "Eigenes, Wort"
    assert o.prompt("en").endswith("Eigenes, Wort") and o.prompt("de").endswith("Eigenes, Wort")


# -- 5. Arbeitsbildschirm ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("monitore,wahl,soll", [
    (ZWEI, "links", 1), (ZWEI, "rechts", 0), (ZWEI, "haupt", 0), (ZWEI, "maus", None), (ZWEI, "1", 1), (ZWEI, "7", None),
    (DREI, "links", 2), (DREI, "rechts", 1), (DREI, "haupt", 0), (DREI, "2", 2), ([], "links", None)])
def test_arbeitsschirm_nach_lage(monitore, wahl, soll):
    assert window_layouts.work_screen(monitore, wahl) == soll


@pytest.mark.parametrize("wert,soll", [(None, "maus"), ("links", "links"), ("Rechts", "rechts"), ("haupt", "haupt"), (1, "1"),
                                       ("1", "1"), ("quatsch", "maus"), (True, "maus"), (-1, "maus")])
def test_konfig_arbeitsschirm(wert, soll):
    werte = {} if wert is None else {"augen": {"bildschirm": wert}}
    assert configuration.work_screen(werte) == soll


def test_hauptbildschirm_ist_der_mit_der_ecke_null():
    assert window_layouts.screen_by_word(ZWEI[::-1], "hauptbildschirm", (-500, 500)) == 1


@pytest.mark.parametrize("satz,wo", [
    ("Arbeite auf dem linken Bildschirm", "links"), ("Arbeite auf dem rechten Monitor", "rechts"),
    ("Arbeite auf dem Hauptbildschirm", "haupt"), ("Arbeite ab jetzt nur auf dem linken Bildschirm", "links"),
    ("Morph, arbeite auf dem linken Bildschirm.", "links"), ("Dirigent, work on the left screen", "links"),
    ("Bleib auf dem linken Bildschirm", "links"), ("Arbeite auf jedem Bildschirm", "maus"), ("Folge der Maus", "maus"),
    ("Work on the left screen", "links"), ("Work on the right monitor", "rechts"), ("Work on the main screen", "haupt"),
    ("Stay on the left display", "links"), ("Work on all screens", "maus"), ("Follow the mouse", "maus")])
def test_befehl_arbeitsschirm(satz, wo):
    b = understanding.understand(satz, lambda n: False, WECK)
    assert (b.kind, b.parts) == ("arbeitsschirm", (wo,)), satz


def test_befehl_arbeitsschirm_wird_gemerkt_und_die_buehne_wechselt(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    gemeldet = []
    d.report_screen = lambda: gemeldet.append(1)
    d.run_fixed(understanding.understand("Arbeite auf dem linken Bildschirm", lambda n: False, WECK))
    assert d.voice.said[-1] == "Ab jetzt arbeite ich auf dem linken Bildschirm." and gemeldet
    assert configuration.work_screen(configuration.read(tmp_path)) == "links"
    texts.set_language("en")
    d.run_fixed(understanding.understand("Follow the mouse", lambda n: False, WECK))
    assert d.voice.said[-1] == "From now on I work on the screen where the mouse is."
    assert configuration.work_screen(configuration.read(tmp_path)) == "maus"


class Mss:
    """mss mit Monitoren in der Reihenfolge von Windows (Hauptmonitor zuerst)."""
    def __init__(self, monitore):
        self.monitors = [{}] + [{"left": l, "top": o, "width": r - l, "height": u - o} for l, o, r, u in (m["bereich"] for m in monitore)]

    def mss(self): return self
    def __enter__(self): return self
    def __exit__(self, *a): return False


def augen(monitore, wahl, maus=(100, 100)):
    a = object.__new__(augenmodul.Eyes)
    a._mss, a.fetch_cursor, a.number, a.choice = Mss(monitore), lambda: maus, None, lambda: wahl
    return a


@pytest.mark.parametrize("monitore,wahl,maus,soll", [(ZWEI, "links", (100, 100), 1), (ZWEI, "maus", (100, 100), 0),
                                                    (ZWEI, "maus", (-100, 500), 1), (DREI, "links", (4000, 10), 2),
                                                    (DREI, "rechts", (-100, 500), 1), (DREI, "haupt", (-100, 500), 0)])
def test_augen_folgen_dem_arbeitsschirm(monitore, wahl, maus, soll):
    a = augen(monitore, wahl, maus)
    a.follow_pointer()
    assert a.number == soll and a.work_screen_number() == soll


def test_augen_nach_abstecken_kein_programmfehler():
    a = augen(ZWEI, "links")
    a.number = 5
    assert a.screen() == (0, 0, 3440, 1440)


class AugenFest(at.Augen):
    def __init__(self, bereich):
        super().__init__()
        self.bereich, self.number, self.gewechselt = bereich, 1, []
    def fixed_area(self): return self.bereich
    def switch_to(self, x, y):
        self.gewechselt.append((x, y))
        return True


class HaendeSchirm(at.Haende):
    monitore_liste = ZWEI

    def __init__(self):
        super().__init__()
        self.vorn_hwnd = None
    def front_handle(self): return self.vorn_hwnd
    def front_centre(self):
        f = next((f for f in self.open if getattr(f, "hwnd", None) == self.vorn_hwnd), None)
        return None if f is None else ((f.left + f.right) // 2, (f.top + f.bottom) // 2)
    def move_to_screen(self, f, arbeit): self.tat.append(("auf_schirm", f.title, tuple(arbeit)))
    def open_in_browser(self, f, url, neues_fenster):
        self.tat.append(("browser", f.process, url, neues_fenster))
        return True


def werkzeuge(haende, bereich=(-1920, 180, 1920, 1080)):
    w = Toolbox(haende, AugenFest(bereich), at.Buehne(), at.Mund(), at.Freigabe(), configuration.read().rules, EventLog(None),
                  threading.Event())
    zeit = [0.0]

    def uhr():  # jede Abfrage eine halbe Sekunde später: Warten endet sicher an seiner Grenze
        zeit[0] += 0.5
        return zeit[0]
    w.clock, w.sleep = uhr, (lambda s: None)
    return w


def test_webseite_oeffnet_neues_browserfenster_statt_nutzers_brave_zu_ziehen():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]  # des Nutzers Brave auf dem Hauptmonitor
    w = werkzeuge(h)
    assert w._browser_on_work_screen("https://de.wikipedia.org/") is True
    assert ("browser", "brave.exe", "https://de.wikipedia.org/", True) in h.taten()
    h.vorn_hwnd = 7  # kam doch das Fenster des Nutzers nach vorn: es bleibt, wo es ist
    assert w._front_to_work_screen(old_windows={7}) is False and not [t for t in h.taten() if t[0] == "auf_schirm"]
    h.open.append(fenster(8, "brave.exe", "Wikipedia - Brave", 0, 0, 1600, 1000))  # das neue Fenster kommt nach links
    h.vorn_hwnd = 8
    assert w._front_to_work_screen(old_windows={7}) is True
    assert ("auf_schirm", "Wikipedia - Brave", (-1920, 180, 0, 1212)) in h.taten()


def test_webseite_als_tab_wenn_der_browser_schon_auf_dem_arbeitsschirm_ist():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392),
               fenster(9, "brave.exe", "Neuer Tab - Brave", -1900, 200, -20, 1200)]
    w = werkzeuge(h)
    assert w._browser_on_work_screen("https://www.youtube.com/") is True
    assert ("platz", "Neuer Tab - Brave", "vorn") in h.taten()
    assert ("browser", "brave.exe", "https://www.youtube.com/", False) in h.taten()


def test_webseite_werkzeug_nimmt_den_weg_ueber_den_arbeitsschirm():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    w = werkzeuge(h)
    w._w_webseite("https://de.wikipedia.org/")
    assert ("browser", "brave.exe", "https://de.wikipedia.org/", True) in h.taten()
    assert not [t for t in h.taten() if t[0] == "webseite"]  # nicht über den Standardbrowser im Fenster des Nutzers


def test_ohne_arbeitsschirm_wie_bisher():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    w = werkzeuge(h, bereich=None)
    h.vorn_hwnd = 7
    assert w._browser_on_work_screen("https://x.ch/") is False and w._front_to_work_screen() is False
    assert w.work_screen_text() == "" and w.fixed_screen(ZWEI) is None


@pytest.mark.parametrize("prozess,titel,alt,geholt", [
    ("calculatorapp.exe", "Rechner", True, True), ("mspaint.exe", "Unbenannt - Paint", True, True),
    ("notepad.exe", "Unbenannt - Editor", True, True), ("notepad.exe", "*Einkauf.txt - Editor", True, False),
    ("notepad.exe", "Einkauf.txt - Editor", False, True), ("chrome.exe", "Mail - Google Chrome", True, False),
    ("chrome.exe", "Neuer Tab - Google Chrome", False, True)])
def test_welche_fenster_auf_den_arbeitsschirm_kommen(prozess, titel, alt, geholt):
    h = HaendeSchirm()
    h.open = [fenster(3, prozess, titel, 100, 100, 1100, 800)]
    h.vorn_hwnd = 3
    w = werkzeuge(h)
    assert w._front_to_work_screen(old_windows={3} if alt else set()) is geholt


def test_gesperrte_fenster_und_fenster_dort_bleiben():
    h = HaendeSchirm()
    h.open = [fenster(3, "chrome.exe", "PostFinance - Google Chrome", 100, 100, 1100, 800),
               fenster(4, "mspaint.exe", "Paint", -1500, 300, -200, 1000)]
    w = werkzeuge(h)
    assert w._to_work_screen(h.open[0]) is False and w._to_work_screen(h.open[1]) is False


def test_ordnen_und_hinweis_fuer_claude_nutzen_den_arbeitsschirm():
    h = HaendeSchirm()
    h.open = [fenster(1, "chrome.exe", "A - Google Chrome", 100, 100, 900, 700), fenster(2, "code.exe", "B - Code", 1000, 100, 1900, 700)]
    w = werkzeuge(h)
    w.arrange_windows(h.open, "nebeneinander", None, ZWEI)
    ziele = [t[2] for t in h.taten() if t[0] == "rechteck"]
    assert ziele and all(z[0] < 0 for z in ziele)  # auf dem linken Bildschirm, nicht auf dem des ersten Fensters
    assert "Arbeitsbildschirm" in w.work_screen_text() and "1920x1080" in w.work_screen_text()


def test_ziel_auf_schirm_bleibt_in_der_flaeche():
    assert window_layouts.target_on_screen((0, 0, 3440, 1392), (-1920, 180, 0, 1212)) == (-1920, 180, 1920, 1032)
    assert window_layouts.target_on_screen((100, 100, 900, 700), (-1920, 180, 0, 1212)) == (-1360, 396, 800, 600)


def test_menue_und_standzeile():
    assert understanding.understand(app.SCREENS["Linker Bildschirm"], lambda n: False).parts == ("links",)
    assert app.checked_entries({"augen": {"bildschirm": "links"}})["Bildschirm"] == "Linker Bildschirm"
    assert app.checked_entries({})["Bildschirm"] == "Wo die Maus ist"
    assert app.status_text({"augen": {"bildschirm": "links"}}, True).endswith("arbeitet links")
    assert app.localized_status({"augen": {"bildschirm": "links"}, "ohr": {"sprache": "en"}}, True).endswith("works on the left screen")
    for text in [*app.SCREENS, "Bildschirm"]:
        assert app.menu_text(text, "en") != text, text


def test_folge_vorn_holt_das_neue_fenster_und_bleibt_auf_dem_arbeitsschirm():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392), fenster(8, "mspaint.exe", "Unbenannt - Paint", 100, 100, 900, 700)]
    w = werkzeuge(h)
    h.vorn_hwnd = 8
    assert "Arbeitsbildschirm geholt" in w._follow_front(old_windows={7})
    assert ("auf_schirm", "Unbenannt - Paint", (-1920, 180, 0, 1212)) in h.taten() and w.eyes.gewechselt == [] and w.eyes.number == 1


def test_folge_vorn_wechselt_nie_zu_nutzers_browser():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    w = werkzeuge(h)
    h.vorn_hwnd = 7
    text = w._follow_front(old_windows={7})
    assert "anderen Bildschirm und bleibt dort" in text and w.eyes.gewechselt == [] and w.eyes.number == 1
    assert not [t for t in h.taten() if t[0] == "auf_schirm"]


def test_fenster_werkzeug_zieht_den_browser_nicht_her():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392), fenster(8, "mspaint.exe", "Unbenannt - Paint", 100, 100, 900, 700)]
    w = werkzeuge(h)
    h.vorn_hwnd = 7
    w._w_fenster("brave", "vorn")
    assert not [t for t in h.taten() if t[0] == "auf_schirm"]
    h.vorn_hwnd = 8
    w._w_fenster("paint", "links")
    assert ("auf_schirm", "Unbenannt - Paint", (-1920, 180, 0, 1212)) in h.taten()


def test_webseite_holt_das_neue_browserfenster_auch_wenn_es_hinten_bleibt():
    h = HaendeSchirm()
    h.open = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    h.vorn_hwnd = 7  # Windows liess das Fenster des Nutzers vorn

    def oeffnen(f, url, neues_fenster):
        h.tat.append(("browser", f.process, url, neues_fenster))
        h.open.append(fenster(8, "brave.exe", "Wikipedia - Brave", 0, 0, 1600, 1000))
        return True
    h.open_in_browser = oeffnen
    w = werkzeuge(h)
    text, _ = w._w_webseite("https://de.wikipedia.org/")
    assert ("platz", "Wikipedia - Brave", "vorn") in h.taten()
    assert ("auf_schirm", "Wikipedia - Brave", (-1920, 180, 0, 1212)) in h.taten()
    assert not [t for t in h.taten() if t[0] == "auf_schirm" and t[1] == "Gmail - Brave"] and w.eyes.gewechselt == []
