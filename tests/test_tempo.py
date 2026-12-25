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
from dirigent import bericht, konfig, kosten  # noqa: E402
from dirigent import hirn as hirnmodul  # noqa: E402
from dirigent.koordinaten import Abbild, bild_tokens, resized_size  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge, einfuege_teile  # noqa: E402

K = konfig.lies()
LANG = "Sehr geehrte Damen und Herren, ich komme morgen um zehn Uhr vorbei."


class Haende(at.Haende):
    """Hände mit Zwischenablage: ablage ist (Art, Inhalt), nummer zählt jede Änderung wie GetClipboardSequenceNumber."""
    def __init__(self, ablage=("text", "alter Text"), setzen_geht=True):
        super().__init__()
        self.ablage, self.nummer, self.setzen_geht, self.beim_einfuegen = ablage, 7, setzen_geht, None
    def ablage_lesen(self):
        self.tat.append(("ablage_lesen",))
        return self.ablage
    def ablage_setzen(self, text):
        if not self.setzen_geht:
            raise OSError("Die Zwischenablage ist gerade besetzt.")
        self.ablage, self.nummer = ("text", text), self.nummer + 1
        self.tat.append(("ablage", text))
        return self.nummer
    def ablage_leeren(self):
        self.ablage, self.nummer = ("leer", None), self.nummer + 1
        self.tat.append(("ablage_leer",))
        return self.nummer
    def ablage_nummer(self): return self.nummer
    def taste(self, kombi, mal):
        super().taste(kombi, mal)
        if kombi == "ctrl+v" and self.beim_einfuegen:
            self.beim_einfuegen()


def bau(haende=None, ja=False, fokus=None):
    w = Werkzeuge(haende or Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), K.regeln, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    w.einfuegen_pause_s, w.ablage_zurueck_s = 0.0, 0.05
    if fokus is not None:
        w.haende.fokus = fokus
    return w


def tippe(w, text):
    return w.runde([at.ruf("type", True, text=text)])[0]


def warte_zurueck(w):
    time.sleep(w.ablage_zurueck_s + 0.15)


# -- Zerlegen ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,soll", [
    ("kurz", [("tippen", "kurz")]),
    (LANG, [("einfuegen", LANG)]),
    (LANG + "\n", [("einfuegen", LANG), ("tippen", "\n")]),
    ("Hallo\n" + LANG + "\r\nGruss", [("tippen", "Hallo\n"), ("einfuegen", LANG), ("tippen", "\nGruss")]),
    ("Name\t" + LANG, [("tippen", "Name\t"), ("einfuegen", LANG)]),
    ("", [])])
def test_einfuege_teile(text, soll):
    assert einfuege_teile(text) == soll
    assert "".join(t for _, t in einfuege_teile(text)) == text.replace("\r\n", "\n")


def test_einfuege_teile_aus():
    assert einfuege_teile(LANG, 0) == [("tippen", LANG)]


# -- Einfügen im Werkzeug type -------------------------------------------------------------------------------------------
def test_langer_text_wird_eingefuegt_und_ablage_kommt_zurueck():
    w = bau()
    e = tippe(w, LANG)
    assert not e.get("is_error")
    assert w.haende.taten() == [("ablage_lesen",), ("ablage", LANG), ("taste", "ctrl+v", 1)]
    warte_zurueck(w)
    assert w.haende.ablage == ("text", "alter Text")


def test_kurzer_text_wird_getippt():
    w = bau()
    tippe(w, "Jazz")
    assert w.haende.taten() == [("tippe", "Jazz")]


def test_leere_ablage_wird_wieder_leer():
    w = bau(Haende(ablage=("leer", None)))
    tippe(w, LANG)
    warte_zurueck(w)
    assert w.haende.ablage == ("leer", None)


def test_bild_in_der_ablage_bleibt_dann_wird_getippt():
    w = bau(Haende(ablage=("anderes", None)))
    tippe(w, LANG)
    assert [t for t in w.haende.taten() if t[0] != "ablage_lesen"] == [("tippe", LANG)]
    warte_zurueck(w)
    assert w.haende.ablage == ("anderes", None)


def test_ablage_kaputt_dann_getippt():
    w = bau(Haende(setzen_geht=False))
    e = tippe(w, LANG)
    assert not e.get("is_error") and w.haende.taten()[-1] == ("tippe", LANG)


def test_terminal_tippt_weiter():
    w = bau(fokus=Lage("WindowsTerminal.exe", "PowerShell", "Terminal", "edit"))
    tippe(w, "Get-ChildItem -Recurse -Filter *.txt")
    assert [t[0] for t in w.haende.taten()] == ["tippe"]


@pytest.mark.parametrize("fokus,text", [(Lage("chrome.exe", "Login", "Passwort", "edit", True), LANG),
                                        (Lage("chrome.exe", "Shop", "Kartennummer", "edit"), "Meine Karte ist 4111 1111 1111 1111 danke")])
def test_passwort_und_kartendaten_bleiben_verboten(fokus, text):
    w = bau(ja=True, fokus=fokus)
    e = tippe(w, text)
    assert e["is_error"] and "gesperrt" in e["content"] and w.haende.taten() == []
    assert w.haende.ablage == ("text", "alter Text")


def test_zeilenumbruch_im_chat_ist_kein_enter():
    """Mehr dazu in test_umbruch.py: Abgeschickt wird nur mit Return als eigener Taste, und die fragt."""
    w = bau(ja=False, fokus=Lage("slack.exe", "Slack", "Nachricht an Tom", "edit"))
    assert not tippe(w, LANG + "\n").get("is_error") and w.freigabe.fragen == []
    assert w.haende.taten() == [("ablage_lesen",), ("ablage", LANG), ("taste", "ctrl+v", 1)]
    assert w.runde([at.ruf("key", True, text="Return")])[0]["is_error"] and len(w.freigabe.fragen) == 1 and len(w.haende.taten()) == 3


def test_fokus_springt_vor_dem_einfuegen_ins_passwortfeld():
    w = bau()
    gewechselt = Lage("chrome.exe", "Login", "Passwort", "edit", True)
    w.haende.fokus = Lage("notepad.exe", "Editor", "Text", "edit")
    ablauf = [Lage("notepad.exe", "Editor", "Text", "edit"), gewechselt]  # _tor sieht noch den Editor, vor Strg+V das Passwortfeld
    w.haende.lage_fokus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, LANG)
    assert e["is_error"] and not any(t[0] in ("ablage", "taste") for t in w.haende.taten())


def test_fokus_springt_vor_dem_einfuegen_in_ein_anderes_feld():
    w = bau()
    ablauf = [Lage("notepad.exe", "Editor", "Text", "edit"), Lage("chrome.exe", "Suche", "Adressleiste", "edit")]
    w.haende.lage_fokus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, LANG)
    assert e["is_error"] and "Fokus" in e["content"] and not any(t[0] in ("ablage", "taste") for t in w.haende.taten())


def test_nutzer_kopiert_waehrenddessen_dann_bleibt_seins():
    w = bau()
    tippe(w, LANG)
    w.haende.ablage, w.haende.nummer = ("text", "gerade kopiert"), w.haende.nummer + 1
    warte_zurueck(w)
    assert w.haende.ablage == ("text", "gerade kopiert")


def test_zweimal_kurz_hintereinander_kommt_das_original_zurueck():
    w = bau()
    w.ablage_zurueck_s = 0.3
    tippe(w, LANG)
    tippe(w, LANG + " Nochmals.")
    assert [t for t in w.haende.taten() if t[0] == "ablage_lesen"] == [("ablage_lesen",)]  # nicht den eigenen Text als Original
    time.sleep(0.5)
    assert w.haende.ablage == ("text", "alter Text")


def test_notstopp_vor_dem_einfuegen():
    w = bau()
    w.haende.lage_fokus = lambda: (w.stopp.set(), Lage("notepad.exe", "Editor", "Text", "edit"))[1]
    with pytest.raises(Exception):
        tippe(w, LANG)
    assert not any(t[0] == "taste" for t in w.haende.taten())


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
    e = w.runde(rufe)
    assert w.augen.ruhen == ruhe
    assert isinstance(e[-1]["content"], list) and e[-1]["content"][-1].get("type") == "image" if bild else True


# -- Zeiten ------------------------------------------------------------------------------------------------------------
class LangsameFreigabe(at.Freigabe):
    def frage(self, *a):
        time.sleep(0.2)
        return super().frage(*a)


def test_zeiten_je_runde_und_karte_getrennt():
    w = bau()
    w.freigabe = LangsameFreigabe(True)
    w.haende.unter[w.abbild.zum_schirm(20, 20)] = Lage("chrome.exe", "Gmail", "Senden", "button")
    w.runde([at.ruf("left_click", True, coordinate=[20, 20]), at.ruf("type", True, text="Hallo")])
    z = w.zeiten
    assert z["karte_s"] >= 0.2 and z["aktionen_s"] < 0.2 and set(z) >= {"tippen_s", "fokus_s", "bild_s", "ruhe_s"}
    assert w.zeiten_auftrag["karte_s"] >= 0.2


def test_hirn_schreibt_takt_und_tempo(tmp_path):
    w = bau()
    p = Protokoll(tmp_path / "p.jsonl")
    w.protokoll = p
    k = at.Klient(at.antwort(at.ruf("left_click", True, coordinate=[5, 5]), at.ruf("type", True, text=LANG)), at.antwort(at.text("Fertig.")))
    h = hirnmodul.Hirn(k, w, K, kosten.Kostenbuch(tmp_path / "k.json", 1, 5, 40), p)
    e = h.auftrag("Schreib das")
    arten = [z["ereignis"] for z in p.zeilen]
    assert "takt" in arten and arten.index("tempo") < arten.index("ende")
    runde = next(z for z in p.zeilen if z["ereignis"] == "runde")
    assert "modell_s" in runde and "erstes_s" in runde
    assert e.zeiten and set(e.zeiten) >= {"gesamt_s", "modell_s", "erstes_s", "aktionen_s", "tippen_s", "bild_s", "ruhe_s", "rest_s"}
    teil = bericht.letzter_auftrag(bericht.zeilen(tmp_path / "p.jsonl"))
    assert "Zeit " in bericht.tempo(teil) and "Am meisten" in bericht.tempo(teil)
    assert any(z["ereignis"] == "takt" for z in teil)


def test_tempo_satz():
    z = {"gesamt_s": 12.0, "modell_s": 8.0, "erstes_s": 3.0, "aktionen_s": 1.5, "tippen_s": 1.0, "fokus_s": 0.6, "bild_s": 0.8,
         "ruhe_s": 0.9, "karte_s": 0.0, "rest_s": 0.8}
    s = bericht.tempo_satz(z)
    assert s.startswith("Zeit 12.0 s: Warten auf Claude 8.0 s (bis zur ersten Antwort 3.0 s)") and "Am meisten: Warten auf Claude." in s
    assert "davon Tippen 1.0 s, Feld prüfen 0.6 s" in s and "Ihre Karte" not in s
    assert "2.0 s Start von Claude Code" in bericht.tempo_satz({**z, "weg": "abo", "start_s": 2.0})


def test_webseite_wartet_nicht_mehr_fest_eine_sekunde():
    w = bau()
    w.augen.wechsel_zu = lambda x, y: False
    w.haende.vorn_mitte = lambda: (100, 100)
    zaehler = iter(range(100))
    w.haende.vorn_merken = lambda: next(zaehler)  # nach dem Öffnen ist sofort ein anderes Fenster vorn
    t = time.monotonic()
    w.runde([at.ruf("webseite", url="https://www.youtube.com/")])
    assert time.monotonic() - t < 0.5


# -- Bildgrösse ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("b,h", [(3440, 1440), (1920, 1080), (2560, 1440), (1080, 1920)])
def test_bild_tokens_1600(b, h):
    import math
    w, hh = resized_size(b, h, max_tokens=1600)
    assert math.ceil(w / 28) * math.ceil(hh / 28) <= 1600 < 2800 * 0.6
    a = Abbild.von(0, 0, b, h, max_tokens=1600)
    for x, y in [(0, 0), (b // 2, h // 3), (b - 1, h - 1)]:
        bx, by = a.zum_bild(x, y)
        sx, sy = a.zum_schirm(bx, by)
        assert abs(sx - x) <= b / w + 1 and abs(sy - y) <= h / hh + 1  # Klicks landen weiter auf dem richtigen Pixel


def test_ultrabreit_deutlich_kleiner():
    assert resized_size(3440, 1440, max_tokens=1600) == (1708, 715)
    assert resized_size(3440, 1440) == (1932, 809)  # die alte Grenze bleibt die Vorgabe der Funktion


@pytest.mark.parametrize("roh,soll", [(1600, 1600), (100, 400), (99999, 4784), ("viel", 1600), (True, 1600), (2000.5, 2000)])
def test_bild_tokens_einstellung(roh, soll):
    assert bild_tokens(roh) == soll


def test_einstellungen_haben_vorgaben():
    assert K["gehirn"].get("bild_tokens") == 1600 and K["gehirn"].get("einfuegen_ab") == 20
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert 'k["gehirn"].get("bild_tokens", 1600)' in quelle and 'k["gehirn"].get("einfuegen_ab", 20)' in quelle


def test_system_buendelt_und_spart_bilder():
    assert "in EINER Antwort" in hirnmodul.SYSTEM and "`screenshot` nur" in hirnmodul.SYSTEM


def test_figur_zeit_threading_unberuehrt():
    """Das Zurücklegen läuft im Hintergrund und hält das Programm nie fest (daemon)."""
    w = bau()
    w.ablage_zurueck_s = 5
    tippe(w, LANG)
    faeden = [f for f in threading.enumerate() if isinstance(f, threading.Timer)]
    assert faeden and all(f.daemon for f in faeden)


def test_ohne_einfuegen_gilt_das_gemerkte_original_nicht_weiter():
    """Bild in der Zwischenablage (getippt) oder Ablage kaputt: Beim nächsten Einfügen liest er des Nutzers Inhalt neu."""
    w = bau(Haende(ablage=("anderes", None)))
    tippe(w, LANG)
    w.haende.ablage = ("text", "danach kopierter Text")
    tippe(w, LANG)
    warte_zurueck(w)
    assert [t for t in w.haende.taten() if t[0] == "ablage_lesen"] == [("ablage_lesen",), ("ablage_lesen",)]
    assert w.haende.ablage == ("text", "danach kopierter Text")


def test_tab_freigegeben_dann_naechstes_feld_einfuegen():
    """Der Nutzer gab "Tab wechselt das Feld" frei: Das nächste Feld im selben Programm ist dann die Grundlage, nicht abbrechen."""
    w = bau(ja=True, fokus=Lage("chrome.exe", "Kontakt", "Name", "edit"))
    ablauf = [Lage("chrome.exe", "Kontakt", "Name", "edit")] * 2 + [Lage("chrome.exe", "Kontakt", "Nachricht an uns", "edit")]
    w.haende.lage_fokus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, "Max\t" + LANG)
    assert not e.get("is_error") and len(w.freigabe.fragen) == 1
    assert [t for t in w.haende.taten() if t[0] != "ablage_lesen"] == [("tippe", "Max\t"), ("ablage", LANG), ("taste", "ctrl+v", 1)]


def test_tab_freigegeben_aber_anderes_programm_bricht_ab():
    w = bau(ja=True, fokus=Lage("chrome.exe", "Kontakt", "Name", "edit"))
    ablauf = [Lage("chrome.exe", "Kontakt", "Name", "edit")] * 2 + [Lage("slack.exe", "Slack", "Nachricht", "edit")]
    w.haende.lage_fokus = lambda: ablauf.pop(0) if len(ablauf) > 1 else ablauf[0]
    e = tippe(w, "Max\t" + LANG)
    assert e["is_error"] and not any(t[0] == "taste" for t in w.haende.taten())


def test_zuruecklegen_wartet_zwei_sekunden():
    w = Werkzeuge(Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), K.regeln, Protokoll(None), at.stoppknopf())
    assert w.ablage_zurueck_s >= 2.0  # ein träges Programm soll nie den alten Text des Nutzers einfügen


# -- Warten bis bereit statt blinder Sekunden (Messung 21.12. am PC), mit fester Uhr --------------------------------------
class Uhr:
    """Feste Uhr: Zeit vergeht nur, wenn jemand schläft (oder die Attrappe es sagt)."""
    def __init__(self): self.t = 1000.0
    def __call__(self): return self.t
    def schlafe(self, s): self.t += max(s, 0.0)


def mit_uhr(w):
    u = Uhr()
    w.uhr, w.schlafe = u, u.schlafe
    return u


class Fenster:
    def __init__(self, prozess, titel, hwnd, klein=False): self.prozess, self.titel, self.hwnd, self.klein = prozess, titel, hwnd, klein


class RechnerHaende(Haende):
    """Wie am 21.12. am PC: Windows öffnet den Rechner, lässt ihn aber hinten. Vorn bleibt das alte Fenster."""
    def __init__(self, erscheint_nach=3, neues=None):
        super().__init__()
        self.offen = [Fenster("chrome.exe", "Lofi - YouTube - Google Chrome", 1)]
        self.vorn = Lage("chrome.exe", "Lofi - YouTube - Google Chrome")
        self.erscheint_nach, self.neues, self.blicke = erscheint_nach, neues or Fenster("ApplicationFrameHost.exe", "Rechner", 7), 0
    def oeffne(self, name):
        self.tat.append(("oeffne", name))
        return True, f"{name} wird geöffnet"
    def fenster(self):
        self.blicke += 1
        if self.blicke > self.erscheint_nach and self.neues not in self.offen:
            self.offen = [self.neues] + self.offen
        return self.offen
    def platziere(self, f, platz):
        self.tat.append(("platz", f.titel, platz))
        if platz == "vorn":
            self.vorn = Lage(f.prozess, f.titel)


def test_oeffne_findet_das_neue_fenster_und_holt_es_nach_vorn():
    w = bau(RechnerHaende())
    u = mit_uhr(w)
    start = u.t
    e = w.runde([at.ruf("oeffne", name="Rechner")])[0]
    assert not e.get("is_error") and "vorn ist jetzt: Rechner" in e["content"][0]["text"]
    assert ("platz", "Rechner", "vorn") in w.haende.taten()
    assert u.t - start < 1.0  # früher bis an die Grenze von 6 s, danach noch eine Runde für `fenster`
    assert w.zeiten["warten_s"] > 0 and isinstance(e["content"], list) and e["content"][-1]["type"] == "image"


def test_oeffne_gesperrtes_neues_fenster_zaehlt_nie():
    """Gegenprobe-Kern: Geht beim Öffnen ein gesperrtes Fenster auf, das zum Namen passt, holt er es nie nach vorn."""
    h = RechnerHaende(erscheint_nach=0, neues=Fenster("chrome.exe", "Rechner - PostFinance E-Finance", 9))
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    e = w.runde([at.ruf("oeffne", name="Rechner")])[0]
    assert not any(t[0] == "platz" for t in h.taten()) and "PostFinance" not in str(e["content"])
    assert u.t - start >= 8.0  # bis zur Grenze gewartet, nichts gefunden


def test_oeffne_war_schon_vorn_kommt_sofort():
    h = RechnerHaende(erscheint_nach=99)
    h.vorn = Lage("ApplicationFrameHost.exe", "Rechner")
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    e = w.runde([at.ruf("oeffne", name="Rechner")])[0]
    assert "vorn ist jetzt: Rechner" in e["content"][0]["text"] and u.t - start < 0.2


def test_oeffne_notstopp_waehrend_des_wartens():
    h = RechnerHaende(erscheint_nach=50)
    w = bau(h)
    mit_uhr(w)
    original = h.fenster
    h.fenster = lambda: (w.stopp.set() if h.blicke > 3 else None, original())[1]
    with pytest.raises(Exception):
        w.runde([at.ruf("oeffne", name="Rechner")])


class BrowserHaende(Haende):
    """Chrome ist schon vorn. Nach webseite zeigt der Tab erst die Adresse, dann den Titel der Seite."""
    def __init__(self, uhr, laden_s=0.6, titel="lofi hip hop - YouTube - Google Chrome"):
        super().__init__()
        self.uhr, self.laden_s, self.titel, self.ab = uhr, laden_s, titel, None
        self.vorn = Lage("chrome.exe", "Neuer Tab - Google Chrome")
    def vorn_merken(self): return 42  # dasselbe Fenster: nur der Tab wechselt
    def webseite(self, url):
        self.tat.append(("webseite", url))
        self.ab = self.uhr()
    def lage_vorn(self):
        if self.ab is None:
            return self.vorn
        dt = self.uhr() - self.ab
        return Lage("chrome.exe", "www.youtube.com/results?search_query=lofi - Google Chrome" if dt < self.laden_s else self.titel)


def test_webseite_kommt_zurueck_sobald_geladen():
    u = Uhr()
    w = bau(BrowserHaende(u))
    w.uhr, w.schlafe = u, u.schlafe
    start = u.t
    e = w.runde([at.ruf("webseite", url="https://www.youtube.com/results?search_query=lofi")])[0]
    text = e["content"][0]["text"]
    assert "Seite geladen" in text and "lofi hip hop - YouTube" in text
    assert 0.6 + 0.3 <= u.t - start < 1.3  # nicht die blinden 3 s des Modells, nicht ein halb geladenes Bild
    assert e["content"][-1]["type"] == "image"


def test_webseite_haengt_nie_laenger_als_die_grenze():
    u = Uhr()
    h = BrowserHaende(u)
    h.lage_vorn = lambda: Lage("chrome.exe", f"({int(u.t * 5) % 9}) Neue Nachrichten - Google Chrome")  # Titel ändert sich dauernd
    w = bau(h)
    w.uhr, w.schlafe = u, u.schlafe
    start = u.t
    e = w.runde([at.ruf("webseite", url="https://www.youtube.com/")])[0]
    assert "lädt die Seite noch" in e["content"][0]["text"] and 8.0 <= u.t - start < 8.5


def test_webseite_ohne_eigenen_titel_gilt_nach_der_haelfte():
    """Eine Seite, deren Titel die Adresse bleibt, gilt nach 4 s als geladen (nicht erst nach 8 s)."""
    u = Uhr()
    w = bau(BrowserHaende(u, laden_s=999))
    w.uhr, w.schlafe = u, u.schlafe
    start = u.t
    e = w.runde([at.ruf("webseite", url="https://www.youtube.com/")])[0]
    assert "Seite geladen" in e["content"][0]["text"] and 4.0 <= u.t - start < 4.5


def test_wait_hoechstens_anderthalb_sekunden():
    w = bau()
    u = mit_uhr(w)
    start = u.t
    e = w.runde([at.ruf("wait", True, duration=3)])[0]
    assert 1.5 <= u.t - start < 1.6 and "warte_bis" in e["content"][0]["text"]
    assert w.zeiten["warten_s"] >= 1.5 and w.zeiten["aktionen_s"] < 0.5


def test_warte_bis_fenster():
    h = RechnerHaende(erscheint_nach=4)
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    bilder = w.augen.bilder
    e = w.runde([at.ruf("warte_bis", bedingung="fenster", titel="rechner")])[0]
    assert "Fenster da" in e["content"][0]["text"] and e["content"][-1]["type"] == "image"
    assert w.augen.bilder == bilder + 1  # genau ein Bild, kein zweites hinterher
    assert u.t - start < 1.0


def test_warte_bis_gesperrtes_fenster_nie():
    """Gegenprobe-Kern: Ein gesperrtes Fenster erfüllt die Bedingung nie, und sein Titel kommt nicht in die Antwort."""
    h = RechnerHaende(erscheint_nach=0, neues=Fenster("chrome.exe", "PostFinance E-Finance - Google Chrome", 9))
    w = bau(h)
    u = mit_uhr(w)
    start = u.t
    e = w.runde([at.ruf("warte_bis", bedingung="fenster", titel="E-Finance", max_s=3)])[0]
    assert "kein Fenster" in e["content"][0]["text"] and "PostFinance" not in e["content"][0]["text"]
    assert 2.4 <= u.t - start < 3.3  # tut sich so lange nichts mehr, wartet er nicht bis zur Grenze (UMSONST_S)


def test_warte_bis_ruhig():
    w = bau()
    u = mit_uhr(w)
    antworten = [False, False, True]

    def ruhe(hoechstens=0.6):
        u.t += hoechstens if not antworten[0] else 0.1
        return antworten.pop(0)
    w.augen.ruhe = ruhe
    e = w.runde([at.ruf("warte_bis", bedingung="ruhig", max_s=8)])[0]
    assert "ruhig" in e["content"][0]["text"] and not antworten


def test_warte_bis_max_hoechstens_acht():
    w = bau()
    u = mit_uhr(w)
    w.augen.ruhe = lambda hoechstens=0.6: (setattr(u, "t", u.t + hoechstens), False)[1]
    start = u.t
    e = w.runde([at.ruf("warte_bis", bedingung="ruhig", max_s=60)])[0]
    assert 8.0 <= u.t - start < 8.7 and "bewegt sich noch" in e["content"][0]["text"]


def test_warte_bis_fenster_braucht_titel():
    w = bau()
    mit_uhr(w)
    e = w.runde([at.ruf("warte_bis", bedingung="fenster")])[0]
    assert e["is_error"] and "titel" in e["content"]


def test_anweisungen_nennen_warte_bis():
    from dirigent import abo, mcp_dienst
    assert "warte_bis" in hirnmodul.SYSTEM and "nie blind mit `wait`" in hirnmodul.SYSTEM
    assert "warte_bis" not in abo.ABO_ZUSATZ and "1.5" in mcp_dienst.BESCHREIBUNG["wait"]
    assert "warte_bis" in {t["name"] for t in mcp_dienst.werkzeugliste()}


def test_tempo_zaehlt_warten_extra():
    z = hirnmodul.tempo(10.0, {"modell_s": 5.0}, {"aktionen_s": 1.0, "warten_s": 3.0})
    assert z["warten_s"] == 3.0 and z["rest_s"] == 1.0
    assert "Warten auf Fenster und Seiten 3.0 s" in bericht.tempo_satz(z)


@pytest.mark.parametrize("uhr, text", [((21, 19), "21:19, bis 22:00 noch 41 Minuten"), ((23, 48), "23:48, bis 00:00 noch 12 Minuten"), ((22, 0), "22:00")])
def test_der_schritt_zur_vollen_stunde_steht_schon_da(uhr, text):
    import datetime as dt
    from dirigent import hirn as h
    zeile = h.zeitzeile(dt.datetime(2026, 12, 24, *uhr))
    assert text in zeile and zeile.startswith("Zeit: ") and ("Minuten" in zeile) == (uhr[1] > 0)
