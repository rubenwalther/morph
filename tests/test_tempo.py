"""Tempo: Zeiten je Runde, Text einfügen statt tippen, kürzeres Warten auf Ruhe,
kleinere Bilder."""
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.tasks import report  # noqa: E402
from morph.common import configuration, costs  # noqa: E402
from morph.brain import api_brain as hirnmodul  # noqa: E402
from morph.desktop.coordinates import ScreenView, image_tokens, resized_size  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.text_entry import paste_parts  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import main_source  # noqa: E402

K = configuration.read()
LANG = "Sehr geehrte Damen und Herren, ich komme morgen um zehn Uhr vorbei."


class Haende(at.Haende):
    """Hände mit Zwischenablage: ablage ist (Art, Inhalt), nummer zählt jede Änderung wie GetClipboardSequenceNumber."""
    def __init__(self, ablage=("text", "alter Text"), setzen_geht=True):
        super().__init__()
        self.ablage, self.nummer, self.setzen_geht, self.beim_einfuegen = ablage, 7, setzen_geht, None
    def read_clipboard(self):
        self.tat.append(("ablage_lesen",))
        return self.ablage
    def set_clipboard(self, text):
        if not self.setzen_geht:
            raise OSError("Die Zwischenablage ist gerade besetzt.")
        self.ablage, self.nummer = ("text", text), self.nummer + 1
        self.tat.append(("ablage", text))
        return self.nummer
    def clear_clipboard(self):
        self.ablage, self.nummer = ("leer", None), self.nummer + 1
        self.tat.append(("ablage_leer",))
        return self.nummer
    def clipboard_number(self): return self.nummer
    def key(self, kombi, mal):
        super().key(kombi, mal)
        if kombi == "ctrl+v" and self.beim_einfuegen:
            self.beim_einfuegen()


def bau(haende=None, ja=False, fokus=None):
    w = Toolbox(haende or Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.rules, EventLog(None), at.stoppknopf())
    w.new_image()
    w.paste_pause_s, w.text_restore_s = 0.0, 0.05
    if fokus is not None:
        w.hands.fokus = fokus
    return w


def tippe(w, text):
    return w.run_round([at.ruf("type", True, text=text)])[0]


def warte_zurueck(w):
    time.sleep(w.text_restore_s + 0.15)


# -- Zerlegen ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("kurz", [("tippen", "kurz")]),
    (LANG, [("einfuegen", LANG)]),
    (LANG + "\n", [("einfuegen", LANG), ("tippen", "\n")]),
    ("Hallo\n" + LANG + "\r\nGruss", [("tippen", "Hallo\n"), ("einfuegen", LANG), ("tippen", "\nGruss")]),
    ("Name\t" + LANG, [("tippen", "Name\t"), ("einfuegen", LANG)]),
    ("", [])])
def test_einfuege_teile(text, soll):
    assert paste_parts(text) == soll
    assert "".join(t for _, t in paste_parts(text)) == text.replace("\r\n", "\n")


def test_einfuege_teile_aus():
    assert paste_parts(LANG, 0) == [("tippen", LANG)]


# -- Einfügen im Werkzeug type -------------------------------------------------------------------------------------------
def test_langer_text_wird_eingefuegt_und_ablage_kommt_zurueck():
    w = bau()
    e = tippe(w, LANG)
    assert not e.get("is_error")
    assert w.hands.taten() == [("ablage_lesen",), ("ablage", LANG), ("taste", "ctrl+v", 1)]
    warte_zurueck(w)
    assert w.hands.ablage == ("text", "alter Text")


def test_kurzer_text_wird_getippt():
    w = bau()
    tippe(w, "Jazz")
    assert w.hands.taten() == [("tippe", "Jazz")]


def test_leere_ablage_wird_wieder_leer():
    w = bau(Haende(ablage=("leer", None)))
    tippe(w, LANG)
    warte_zurueck(w)
    assert w.hands.ablage == ("leer", None)


def test_bild_in_der_ablage_bleibt_dann_wird_getippt():
    w = bau(Haende(ablage=("anderes", None)))
    tippe(w, LANG)
    assert [t for t in w.hands.taten() if t[0] != "ablage_lesen"] == [("tippe", LANG)]
    warte_zurueck(w)
    assert w.hands.ablage == ("anderes", None)


def test_ablage_kaputt_dann_getippt():
    w = bau(Haende(setzen_geht=False))
    e = tippe(w, LANG)
    assert not e.get("is_error") and w.hands.taten()[-1] == ("tippe", LANG)


def test_terminal_tippt_weiter():
    w = bau(fokus=Target("WindowsTerminal.exe", "PowerShell", "Terminal", "edit"))
    tippe(w, "Get-ChildItem -Recurse -Filter *.txt")
    assert [t[0] for t in w.hands.taten()] == ["tippe"]


@pytest.mark.parametrize("fokus,text", [(Target("chrome.exe", "Login", "Passwort", "edit", True), LANG),
                                        (Target("chrome.exe", "Shop", "Kartennummer", "edit"), "Meine Karte ist 4111 1111 1111 1111 danke")])
def test_passwort_und_kartendaten_bleiben_verboten(fokus, text):
    w = bau(ja=True, fokus=fokus)
    e = tippe(w, text)
    assert e["is_error"] and "gesperrt" in e["content"] and w.hands.taten() == []
    assert w.hands.ablage == ("text", "alter Text")


def test_zeilenumbruch_im_chat_ist_kein_enter():
    """Mehr dazu in test_umbruch.py: Abgeschickt wird nur mit Return als eigener Taste, und die fragt."""
    w = bau(ja=False, fokus=Target("slack.exe", "Slack", "Nachricht an Tom", "edit"))
    assert not tippe(w, LANG + "\n").get("is_error") and w.approval_card.fragen == []
    assert w.hands.taten() == [("ablage_lesen",), ("ablage", LANG), ("taste", "ctrl+v", 1)]
    assert w.run_round([at.ruf("key", True, text="Return")])[0]["is_error"] and len(w.approval_card.fragen) == 1 and len(w.hands.taten()) == 3


def test_fokus_springt_vor_dem_einfuegen_ins_passwortfeld():
    w = bau()
    gewechselt = Target("chrome.exe", "Login", "Passwort", "edit", True)
    w.hands.fokus = Target("notepad.exe", "Editor", "Text", "edit")
    ablauf = [Target("notepad.exe", "Editor", "Text", "edit"), gewechselt]  # _tor sieht noch den Editor, vor Strg+V das Passwortfeld
    w.hands.target_in_focus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, LANG)
    assert e["is_error"] and not any(t[0] in ("ablage", "taste") for t in w.hands.taten())


def test_fokus_springt_vor_dem_einfuegen_in_ein_anderes_feld():
    w = bau()
    ablauf = [Target("notepad.exe", "Editor", "Text", "edit"), Target("chrome.exe", "Suche", "Adressleiste", "edit")]
    w.hands.target_in_focus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, LANG)
    assert e["is_error"] and "Fokus" in e["content"] and not any(t[0] in ("ablage", "taste") for t in w.hands.taten())


def test_nutzer_kopiert_waehrenddessen_dann_bleibt_seins():
    w = bau()
    tippe(w, LANG)
    w.hands.ablage, w.hands.nummer = ("text", "gerade kopiert"), w.hands.nummer + 1
    warte_zurueck(w)
    assert w.hands.ablage == ("text", "gerade kopiert")


def test_zweimal_kurz_hintereinander_kommt_das_original_zurueck():
    w = bau()
    w.text_restore_s = 0.3
    tippe(w, LANG)
    tippe(w, LANG + " Nochmals.")
    assert [t for t in w.hands.taten() if t[0] == "ablage_lesen"] == [("ablage_lesen",)]  # nicht den eigenen Text als Original
    time.sleep(0.5)
    assert w.hands.ablage == ("text", "alter Text")


def test_notstopp_vor_dem_einfuegen():
    w = bau()
    w.hands.target_in_focus = lambda: (w.stop.set(), Target("notepad.exe", "Editor", "Text", "edit"))[1]
    with pytest.raises(Exception):
        tippe(w, LANG)
    assert not any(t[0] == "taste" for t in w.hands.taten())


# -- Warten auf Ruhe ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("rufe,ruhe,bild", [
    ([at.ruf("left_click", True, coordinate=[10, 10])], 1, True),
    ([at.ruf("zeige", x=10, y=10, text="Hier")], 0, False),
    ([at.ruf("zeichne", formen=[{"form": "kreis", "x": 1, "y": 1, "x2": 9, "y2": 9}])], 0, False),
    ([at.ruf("vorlesen", text="Hallo")], 0, False),
    ([at.ruf("cursor_position", True)], 0, False),
    ([at.ruf("wait", True, duration=0)], 0, True),
    ([at.ruf("left_click", True, coordinate=[10, 10]), at.ruf("zeige", x=10, y=10, text="Hier")], 1, True),
    ([at.ruf("left_click", True, coordinate=[10, 10]), at.ruf("screenshot", True)], 0, False)])
def test_ruhe_nur_nach_sichtbarer_wirkung(rufe, ruhe, bild):
    w = bau()
    e = w.run_round(rufe)
    assert w.eyes.ruhen == ruhe
    assert isinstance(e[-1]["content"], list) and e[-1]["content"][-1].get("type") == "image" if bild else True


# -- Zeiten ------------------------------------------------------------------------------------------------------------
class LangsameFreigabe(at.Freigabe):
    def ask(self, *a):
        time.sleep(0.2)
        return super().ask(*a)


def test_zeiten_je_runde_und_karte_getrennt():
    w = bau()
    w.approval_card = LangsameFreigabe(True)
    w.hands.unter[w.view.to_screen(20, 20)] = Target("chrome.exe", "Gmail", "Senden", "button")
    w.run_round([at.ruf("left_click", True, coordinate=[20, 20]), at.ruf("type", True, text="Hallo")])
    z = w.times
    assert z["karte_s"] >= 0.2 and z["aktionen_s"] < 0.2 and set(z) >= {"tippen_s", "fokus_s", "bild_s", "ruhe_s"}
    assert w.task_times["karte_s"] >= 0.2


def test_hirn_schreibt_takt_und_tempo(tmp_path):
    w = bau()
    p = EventLog(tmp_path / "p.jsonl")
    w.log = p
    k = at.Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("type", True, text=LANG)), at.antwort(at.text("Fertig.")))
    h = hirnmodul.ApiBrain(k, w, K, costs.CostBook(tmp_path / "k.json", 1, 5, 40), p)
    e = h.run_task("Schreib das")
    arten = [z["ereignis"] for z in p.lines]
    assert "takt" in arten and arten.index("tempo") < arten.index("ende")
    runde = next(z for z in p.lines if z["ereignis"] == "runde")
    assert "modell_s" in runde and "erstes_s" in runde
    assert e.times and set(e.times) >= {"gesamt_s", "modell_s", "erstes_s", "aktionen_s", "tippen_s", "bild_s", "ruhe_s", "rest_s"}
    teil = report.last_tasks(report.read_entries(tmp_path / "p.jsonl"))
    assert "Zeit " in report.timing_text(teil) and "Am meisten" in report.timing_text(teil)
    assert any(z["ereignis"] == "takt" for z in teil)


def test_tempo_satz():
    z = {"gesamt_s": 12.0, "modell_s": 8.0, "erstes_s": 3.0, "aktionen_s": 1.5, "tippen_s": 1.0, "fokus_s": 0.6, "bild_s": 0.8,
         "ruhe_s": 0.9, "karte_s": 0.0, "rest_s": 0.8}
    s = report.timing_sentence(z)
    assert s.startswith("Zeit 12.0 s: Warten auf Claude 8.0 s (bis zur ersten Antwort 3.0 s)") and "Am meisten: Warten auf Claude." in s
    assert "davon Tippen 1.0 s, Feld prüfen 0.6 s" in s and "Ihre Karte" not in s
    assert "2.0 s Start von Claude Code" in report.timing_sentence({**z, "weg": "abo", "start_s": 2.0})


def test_webseite_wartet_nicht_mehr_fest_eine_sekunde():
    w = bau()
    w.eyes.switch_to = lambda x, y: False
    w.hands.front_centre = lambda: (100, 100)
    zaehler = iter(range(100))
    w.hands.front_handle = lambda: next(zaehler)  # nach dem Öffnen ist sofort ein anderes Fenster vorn
    t = time.monotonic()
    w.run_round([at.ruf("webseite", url="https://www.youtube.com/")])
    assert time.monotonic() - t < 0.5


# -- Bildgrösse ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("b,h", [(3440, 1440), (1920, 1080), (2560, 1440), (1080, 1920)])
def test_bild_tokens_1600(b, h):
    import math
    w, hh = resized_size(b, h, max_tokens=1600)
    assert math.ceil(w / 28) * math.ceil(hh / 28) <= 1600 < 2800 * 0.6
    a = ScreenView.of(0, 0, b, h, max_tokens=1600)
    for x, y in [(0, 0), (b // 2, h // 3), (b - 1, h - 1)]:
        bx, by = a.to_image(x, y)
        sx, sy = a.to_screen(bx, by)
        assert abs(sx - x) <= b / w + 1 and abs(sy - y) <= h / hh + 1  # Klicks landen weiter auf dem richtigen Pixel


def test_ultrabreit_deutlich_kleiner():
    assert resized_size(3440, 1440, max_tokens=1600) == (1708, 715)
    assert resized_size(3440, 1440) == (1932, 809)  # die alte Grenze bleibt die Vorgabe der Funktion


@pytest.mark.parametrize("roh,soll", [(1600, 1600), (100, 400), (99999, 4784), ("viel", 1600), (True, 1600), (2000.5, 2000)])
def test_bild_tokens_einstellung(roh, soll):
    assert image_tokens(roh) == soll


def test_einstellungen_haben_vorgaben():
    assert K["gehirn"].get("bild_tokens") == 1600 and K["gehirn"].get("einfuegen_ab") == 20
    quelle = main_source()
    assert 'config["gehirn"].get("bild_tokens", 1600)' in quelle and 'config["gehirn"].get("einfuegen_ab", 20)' in quelle


def test_system_buendelt_und_spart_bilder():
    assert "in EINER Antwort" in hirnmodul.SYSTEM and "`screenshot` nur" in hirnmodul.SYSTEM


def test_figur_zeit_threading_unberuehrt():
    """Das Zurücklegen läuft im Hintergrund und hält das Programm nie fest (daemon)."""
    w = bau()
    w.text_restore_s = 5
    tippe(w, LANG)
    faeden = [f for f in threading.enumerate() if isinstance(f, threading.Timer)]
    assert faeden and all(f.daemon for f in faeden)


def test_ohne_einfuegen_gilt_das_gemerkte_original_nicht_weiter():
    """Bild in der Zwischenablage (getippt) oder Ablage kaputt: Beim nächsten Einfügen liest er des Nutzers Inhalt neu."""
    w = bau(Haende(ablage=("anderes", None)))
    tippe(w, LANG)
    w.hands.ablage = ("text", "danach kopierter Text")
    tippe(w, LANG)
    warte_zurueck(w)
    assert [t for t in w.hands.taten() if t[0] == "ablage_lesen"] == [("ablage_lesen",), ("ablage_lesen",)]
    assert w.hands.ablage == ("text", "danach kopierter Text")


def test_tab_freigegeben_dann_naechstes_feld_einfuegen():
    """Der Nutzer gab "Tab wechselt das Feld" frei: Das nächste Feld im selben Programm ist dann die Grundlage, nicht abbrechen."""
    w = bau(ja=True, fokus=Target("chrome.exe", "Kontakt", "Name", "edit"))
    ablauf = [Target("chrome.exe", "Kontakt", "Name", "edit")] * 2 + [Target("chrome.exe", "Kontakt", "Nachricht an uns", "edit")]
    w.hands.target_in_focus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, "Max\t" + LANG)
    assert not e.get("is_error") and len(w.approval_card.fragen) == 1
    assert [t for t in w.hands.taten() if t[0] != "ablage_lesen"] == [("tippe", "Max\t"), ("ablage", LANG), ("taste", "ctrl+v", 1)]


def test_tab_freigegeben_aber_anderes_programm_bricht_ab():
    w = bau(ja=True, fokus=Target("chrome.exe", "Kontakt", "Name", "edit"))
    ablauf = [Target("chrome.exe", "Kontakt", "Name", "edit")] * 2 + [Target("slack.exe", "Slack", "Nachricht", "edit")]
    w.hands.target_in_focus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, "Max\t" + LANG)
    assert e["is_error"] and not any(t[0] == "taste" for t in w.hands.taten())


def test_zuruecklegen_wartet_zwei_sekunden():
    w = Toolbox(Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), K.rules, EventLog(None), at.stoppknopf())
    assert w.text_restore_s >= 2.0  # ein träges Programm soll nie den alten Text des Nutzers einfügen


# -- Warten bis bereit statt blinder Sekunden (Messung 21.12. am PC), mit fester Uhr --------------------------------------
class Uhr:
    """Feste Uhr: Zeit vergeht nur, wenn jemand schläft (oder die Attrappe es sagt)."""
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def sleep(self, s): self.t += max(s, 0.0)


def mit_uhr(w):
    u = Uhr()
    w.clock, w.sleep = u, u.sleep
    return u


class Fenster:
    def __init__(self, prozess, titel, hwnd, klein=False): self.process, self.title, self.hwnd, self.minimized = prozess, titel, hwnd, klein


class RechnerHaende(Haende):
    """Wie am 21.12. am PC: Windows öffnet den Rechner, lässt ihn aber hinten. Vorn bleibt das alte Fenster."""
    def __init__(self, erscheint_nach=3, neues=None):
        super().__init__()
        self.open = [Fenster("chrome.exe", "Lofi - YouTube - Google Chrome", 1)]
        self.vorn = Target("chrome.exe", "Lofi - YouTube - Google Chrome")
        self.erscheint_nach, self.neues, self.blicke = erscheint_nach, neues or Fenster("ApplicationFrameHost.exe", "Rechner", 7), 0
    def launch(self, name):
        self.tat.append(("oeffne", name))
        return True, f"{name} wird geöffnet"
    def all_windows(self):
        self.blicke += 1
        if self.blicke > self.erscheint_nach and self.neues not in self.open:
            self.open = [self.neues] + self.open
        return self.open
    def place_window(self, f, platz):
        self.tat.append(("platz", f.title, platz))
        if platz == "vorn":
            self.vorn = Target(f.process, f.title)


def test_oeffne_findet_das_neue_fenster_und_holt_es_nach_vorn():
    w = bau(RechnerHaende())
    u = mit_uhr(w)
    start = u.t
    e = w.run_round([at.ruf("oeffne", name="Rechner")])[0]
    assert not e.get("is_error") and "vorn ist jetzt: Rechner" in e["content"][0]["text"]
    assert ("platz", "Rechner", "vorn") in w.hands.taten()
    assert u.t - start < 1.0  # früher bis an die Grenze von 6 s, danach noch eine Runde für `fenster`
    assert w.times["warten_s"] > 0 and isinstance(e["content"], list) and e["content"][-1]["type"] == "image"


def test_oeffne_gesperrtes_neues_fenster_zaehlt_nie():
    """Gegenprobe-Kern: Geht beim Öffnen ein gesperrtes Fenster auf, das zum Namen passt, holt er es nie nach vorn."""
    h = RechnerHaende(erscheint_nach=0, neues=Fenster("chrome.exe", "Rechner - PostFinance E-Finance", 9))
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    e = w.run_round([at.ruf("oeffne", name="Rechner")])[0]
    assert not any(t[0] == "platz" for t in h.taten()) and "PostFinance" not in str(e["content"])
    assert u.t - start >= 8.0  # bis zur Grenze gewartet, nichts gefunden


def test_oeffne_war_schon_vorn_kommt_sofort():
    h = RechnerHaende(erscheint_nach=99)
    h.vorn = Target("ApplicationFrameHost.exe", "Rechner")
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    e = w.run_round([at.ruf("oeffne", name="Rechner")])[0]
    assert "vorn ist jetzt: Rechner" in e["content"][0]["text"] and u.t - start < 0.2


def test_oeffne_notstopp_waehrend_des_wartens():
    h = RechnerHaende(erscheint_nach=50)
    w = bau(h)
    mit_uhr(w)
    original = h.all_windows
    h.all_windows = lambda: (w.stop.set() if h.blicke > 3 else None, original())[1]
    with pytest.raises(Exception):
        w.run_round([at.ruf("oeffne", name="Rechner")])


class BrowserHaende(Haende):
    """Chrome ist schon vorn. Nach webseite zeigt der Tab erst die Adresse, dann den Titel der Seite."""
    def __init__(self, uhr, laden_s=0.6, titel="lofi hip hop - YouTube - Google Chrome"):
        super().__init__()
        self.clock, self.laden_s, self.title, self.ab = uhr, laden_s, titel, None
        self.vorn = Target("chrome.exe", "Neuer Tab - Google Chrome")
    def front_handle(self): return 42  # dasselbe Fenster: nur der Tab wechselt
    def open_page(self, url):
        self.tat.append(("webseite", url))
        self.ab = self.clock()
    def front_target(self):
        if self.ab is None:
            return self.vorn
        dt = self.clock() - self.ab
        return Target("chrome.exe", "www.youtube.com/results?search_query=lofi - Google Chrome" if dt < self.laden_s else self.title)


def test_webseite_kommt_zurueck_sobald_geladen():
    u = Uhr()
    w = bau(BrowserHaende(u))
    w.clock, w.sleep = u, u.sleep
    start = u.t
    e = w.run_round([at.ruf("webseite", url="https://www.youtube.com/results?search_query=lofi")])[0]
    text = e["content"][0]["text"]
    assert "Seite geladen" in text and "lofi hip hop - YouTube" in text
    assert 0.6 + 0.3 <= u.t - start < 1.3  # nicht die blinden 3 s des Modells, nicht ein halb geladenes Bild
    assert e["content"][-1]["type"] == "image"


def test_webseite_haengt_nie_laenger_als_die_grenze():
    u = Uhr()
    h = BrowserHaende(u)
    h.front_target = lambda: Target("chrome.exe", f"({int(u.t * 5) % 9}) Neue Nachrichten - Google Chrome")  # Titel ändert sich dauernd
    w = bau(h)
    w.clock, w.sleep = u, u.sleep
    start = u.t
    e = w.run_round([at.ruf("webseite", url="https://www.youtube.com/")])[0]
    assert "lädt die Seite noch" in e["content"][0]["text"] and 8.0 <= u.t - start < 8.5


def test_webseite_ohne_eigenen_titel_gilt_nach_der_haelfte():
    """Eine Seite, deren Titel die Adresse bleibt, gilt nach 4 s als geladen (nicht erst nach 8 s)."""
    u = Uhr()
    w = bau(BrowserHaende(u, laden_s=999))
    w.clock, w.sleep = u, u.sleep
    start = u.t
    e = w.run_round([at.ruf("webseite", url="https://www.youtube.com/")])[0]
    assert "Seite geladen" in e["content"][0]["text"] and 4.0 <= u.t - start < 4.5


def test_wait_hoechstens_anderthalb_sekunden():
    w = bau()
    u = mit_uhr(w)
    start = u.t
    e = w.run_round([at.ruf("wait", True, duration=3)])[0]
    assert 1.5 <= u.t - start < 1.6 and "warte_bis" in e["content"][0]["text"]
    assert w.times["warten_s"] >= 1.5 and w.times["aktionen_s"] < 0.5


def test_warte_bis_fenster():
    h = RechnerHaende(erscheint_nach=4)
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    bilder = w.eyes.bilder
    e = w.run_round([at.ruf("warte_bis", bedingung="fenster", titel="rechner")])[0]
    assert "Fenster da" in e["content"][0]["text"] and e["content"][-1]["type"] == "image"
    assert w.eyes.bilder == bilder + 1  # genau ein Bild, kein zweites hinterher
    assert u.t - start < 1.0


def test_warte_bis_gesperrtes_fenster_nie():
    """Gegenprobe-Kern: Ein gesperrtes Fenster erfüllt die Bedingung nie, und sein Titel kommt nicht in die Antwort."""
    h = RechnerHaende(erscheint_nach=0, neues=Fenster("chrome.exe", "PostFinance E-Finance - Google Chrome", 9))
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    e = w.run_round([at.ruf("warte_bis", bedingung="fenster", titel="E-Finance", max_s=3)])[0]
    assert "kein Fenster" in e["content"][0]["text"] and "PostFinance" not in e["content"][0]["text"]
    assert 2.4 <= u.t - start < 3.3  # tut sich so lange nichts mehr, wartet er nicht bis zur Grenze (UMSONST_S)


def test_warte_bis_ruhig():
    w = bau()
    u = mit_uhr(w)
    antworten = [False, False, True]

    def ruhe(hoechstens=0.6):
        u.t += hoechstens if not antworten[0] else 0.1
        return antworten.pop(0)
    w.eyes.wait_until_still = ruhe
    e = w.run_round([at.ruf("warte_bis", bedingung="ruhig", max_s=8)])[0]
    assert "ruhig" in e["content"][0]["text"] and not antworten


def test_warte_bis_max_hoechstens_acht():
    w = bau()
    u = mit_uhr(w)
    w.eyes.wait_until_still = lambda hoechstens=0.6: (setattr(u, "t", u.t + hoechstens), False)[1]
    start = u.t
    e = w.run_round([at.ruf("warte_bis", bedingung="ruhig", max_s=60)])[0]
    assert 8.0 <= u.t - start < 8.7 and "bewegt sich noch" in e["content"][0]["text"]


def test_warte_bis_fenster_braucht_titel():
    w = bau()
    mit_uhr(w)
    e = w.run_round([at.ruf("warte_bis", bedingung="fenster")])[0]
    assert e["is_error"] and "titel" in e["content"]


def test_anweisungen_nennen_warte_bis():
    from morph.brain import subscription_brain, tool_service
    assert "warte_bis" in hirnmodul.SYSTEM and "nie blind mit `wait`" in hirnmodul.SYSTEM
    assert "warte_bis" not in subscription_brain.SUBSCRIPTION_ADDITION and "1.5" in tool_service.DESCRIPTIONS["wait"]
    assert "warte_bis" in {t["name"] for t in tool_service.tool_descriptions()}


def test_tempo_zaehlt_warten_extra():
    z = hirnmodul.time_report(10.0, {"modell_s": 5.0}, {"aktionen_s": 1.0, "warten_s": 3.0})
    assert z["warten_s"] == 3.0 and z["rest_s"] == 1.0
    assert "Warten auf Fenster und Seiten 3.0 s" in report.timing_sentence(z)


@pytest.mark.parametrize("uhr, text", [((21, 19), "21:19, bis 22:00 noch 41 Minuten"), ((23, 48), "23:48, bis 00:00 noch 12 Minuten"), ((22, 0), "22:00")])
def test_der_schritt_zur_vollen_stunde_steht_schon_da(uhr, text):
    import datetime as dt
    from morph.brain import api_brain as h
    zeile = h.time_line(dt.datetime(2026, 12, 24, *uhr))
    assert text in zeile and zeile.startswith("Zeit: ") and ("Minuten" in zeile) == (uhr[1] > 0)
