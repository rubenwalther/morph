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
from dirigent import abo, app, augen as augenmodul, hirn, konfig, ohr, ordnen, texte, weiche  # noqa: E402
from dirigent.figur import Figur  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

QUELLE = Path(__file__).resolve().parent.parent
WECK = ["morph", "dirigent"]


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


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
    b = weiche.verstehe(satz, lambda n: False, WECK)
    assert (b.art, b.teile) == (art, (wert,)), satz


@pytest.mark.parametrize("satz", ["Video an", "Stopp aus", "Spotify an", "Mach das Video aus", "Stop the video",
                                  "Öffne die Stoppuhr-App und starte einen Timer", "Wie funktioniert die Stoppuhr an meinem Handy",
                                  "Stopp Buch kaufen"])
def test_gegenbeispiele_sind_keine_stoppuhr(satz):
    assert weiche.verstehe(satz, lambda n: False, WECK).art not in ("stoppuhr", "videomodus"), satz


def test_stopp_bleibt_notstopp():
    assert weiche.verstehe("Stopp", lambda n: False, WECK).art == "stopp"
    assert weiche.stopp_am_anfang("Stopp") and weiche.stopp_am_anfang("Stopp, das ist falsch")
    # "Stop the video" war vorher schon kein früher Stopp und bleibt so (geht als Satz an Claude)
    assert not weiche.stopp_am_anfang("Stop the video") and weiche.verstehe("Stop the video", lambda n: False, WECK).art == "frei"


@pytest.mark.parametrize("teil", ["Stopp Buch", "Stopp Buch aus", "Stoppuch", "Stoppuch an", "Stop watch", "Stop Uhr an",
                                  "Stopp, Buch aus", "Stopwatch off"])
def test_stoppuhr_im_mitgeschriebenen_ist_kein_notstopp(teil):
    assert weiche.stopp_am_anfang("Stop, uh, warte")  # ein Zögern bleibt ein Notstopp
    """Während eines Auftrags hält das Mitgeschriebene bei "Stopp ..." sofort an; ein Stoppuhr-Befehl darf das nie."""
    assert not weiche.stopp_am_anfang(teil), teil


# -- Hilfen: ein Dirigent mit Attrappen -------------------------------------------------------------------------------------
class Mund:
    def __init__(self):
        self.gesagt, self.gezeigt, self.spricht, self.toent, self.stumm = [], [], threading.Event(), threading.Event(), False

    def sage(self, t):  # wie dirigent.mund.Mund: stumm zählt beim Einreihen
        (self.gezeigt if self.stumm else self.gesagt).append(t)

    def still(self): self.spricht.clear()


def dirigent(tmp_path, monkeypatch):
    from dirigent.__main__ import Dirigent
    tmp_path.mkdir(parents=True, exist_ok=True)
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((QUELLE / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = object.__new__(Dirigent)
    d.k = konfig.lies(tmp_path)
    d.protokoll, d.weg, d.buehne, d.mund = Protokoll(None), "api", at.Buehne(), Mund()
    d.wege = {"api": N(klient=None, verlauf=[])}
    d.hirn = d.wege["api"]
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.arbeit, d.stopp = N(zuhoeren=threading.Event()), None, threading.Event()
    d.haende = at.Haende()
    d.apps = N(finde=lambda n: ("app", n), oeffne=lambda n: (True, f"{n} wird geöffnet"))
    d.umkreise = N(hat=lambda: False)
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt, toent=d.mund.toent.is_set, karte=lambda: d.freigabe.offen)
    d.werkzeuge = Werkzeuge(d.haende, at.Augen(), d.buehne, d.mund, at.Freigabe(), d.k.regeln, d.protokoll, d.stopp)
    d.hand, d._eigenes_fenster_weg, d.schirm_melden = d.haende, lambda: None, lambda: None
    d.sprechtaste = N(klemmt=False, seit=None)
    d.kostenbuch = N(auftrag=0.12, tag=lambda: 0.5)
    d.klient, d._leiter, d._stoppuhr = object(), None, None
    d.vorhang = N(schalten=lambda an, **kw: True)
    d.w = N(schliesse=lambda h: None)
    return d


def fenster(hwnd, prozess, titel, l, o, r, u, klein=False):
    return N(hwnd=hwnd, prozess=prozess, titel=titel, links=l, oben=o, rechts=r, unten=u, klein=klein)


# Zwei Bildschirme: links der normale Monitor (nicht der Hauptmonitor), rechts der Ultrawide als Hauptmonitor (Ecke 0, 0)
ZWEI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (-1920, 180, 0, 1260), "arbeit": (-1920, 180, 0, 1212)}]
DREI = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)},
        {"bereich": (3440, 0, 5360, 1080), "arbeit": (3440, 0, 5360, 1032)},
        {"bereich": (-1920, 180, 0, 1260), "arbeit": (-1920, 180, 0, 1212)}]


# -- 2. Kein fester Befehl endet still ------------------------------------------------------------------------------------
def test_chrome_left_notepad_right_sagt_etwas_und_legt_beide_auf_einen_bildschirm(tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.haende.offen = [fenster(1, "chrome.exe", "Neuer Tab - Google Chrome", 100, 100, 900, 700),
                      fenster(2, "notepad.exe", "Unbenannt - Editor", -1800, 300, -900, 900)]
    d.haende.monitore_liste = ZWEI
    d.haende.maus = (500, 500)
    b = weiche.verstehe("Chrome left, notepad right.", lambda n: n in ("chrome", "notepad"), WECK)
    assert (b.art, b.teile) == ("anordnen", ("chrome", "notepad"))
    assert d.fest(b) is True
    assert "[fest]" in capsys.readouterr().out and d.mund.gesagt[-1] == "Chrome links, Notepad rechts."
    rechtecke = {t[1]: t[2] for t in d.haende.taten() if t[0] == "rechteck"}
    assert rechtecke["Neuer Tab - Google Chrome"][0] == 0 and rechtecke["Unbenannt - Editor"][0] == 1720  # beide auf dem Schirm der Maus


def test_anordnen_ohne_fenster_sagt_es_und_gibt_an_claude(tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.apps = N(finde=lambda n: None, oeffne=lambda n: (False, ""))
    assert d.fest(weiche.Befehl("anordnen", "x", ("chrome", "gibtsnicht"))) is False
    assert "[fest]" in capsys.readouterr().out and "Gibtsnicht" in d.mund.gesagt[-1]


@pytest.mark.parametrize("satz", ["wisch weg", "schlaf", "weiter", "lies vor", "Was hat das gekostet", "Nimm Opus", "Stoppuhr an",
                                  "Videomodus an", "Videomodus aus", "Schliesse Notepad", "öffne Notepad", "Hör immer zu",
                                  "Arbeite auf dem linken Bildschirm", "Denk gründlich", "Schneller Modus an"])
def test_jeder_feste_befehl_zeigt_eine_zeile_fest(satz, tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.haende.offen = [fenster(1, "notepad.exe", "Unbenannt - Editor", 100, 100, 900, 700)]
    b = weiche.verstehe(satz, lambda n: n == "notepad", WECK)
    assert b.art not in ("frei", "leer"), satz
    d.fest(b)
    assert "[fest]" in capsys.readouterr().out, satz


# -- 3. Videomodus: hörbar ein letztes Mal, dann stumm; beim Start ein Hinweis ---------------------------------------------
def test_videomodus_an_ist_noch_zu_hoeren_dann_stumm(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.fest(weiche.verstehe("Video Modus on.", lambda n: False, WECK))
    assert d.mund.gesagt and d.mund.gesagt[-1].startswith("Aufnahmen wie OBS zeigen") and "stumm" in d.mund.gesagt[-1]
    assert d.mund.stumm is True
    d.fest(weiche.verstehe("Stoppuhr an", lambda n: False, WECK))
    assert d.mund.gezeigt and d.mund.gesagt[-1].startswith("Aufnahmen wie OBS zeigen")  # jetzt nur noch in der Sprechblase
    d.fest(weiche.verstehe("Videomodus aus", lambda n: False, WECK))
    assert d.mund.stumm is False and d.mund.gesagt[-1] == "Gut, Aufnahmen zeigen die Figur nicht mehr."


def test_start_im_videomodus_sagt_warum_es_still_ist(tmp_path, monkeypatch, capsys):
    d = dirigent(tmp_path, monkeypatch)
    d.k.werte["buehne"]["videomodus"], d.mund.stumm = True, True
    d._video_hinweis()
    assert "Der Videomodus ist noch an: Ich bin stumm" in capsys.readouterr().out
    assert any(p.get("text", "").startswith("Der Videomodus ist noch an: Ich bin stumm") for p in d.buehne.post)
    texte.setze("en")
    d._video_hinweis()
    assert "Video mode is still on: I'm muted" in capsys.readouterr().out
    d.k.werte["buehne"]["videomodus"] = False
    d._video_hinweis()
    assert capsys.readouterr().out == ""


def test_stoppuhr_wird_beim_sprachwechsel_neu_beschriftet(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.fest(weiche.verstehe("Stoppuhr an", lambda n: False, WECK))
    d._stoppuhr["liste"].append({"text": "öffne Rechner", "s": 1.25, "fertig": True})
    d._stoppuhr_zeigen("halt", wert=1.25)
    d.fest(weiche.verstehe("Switch to English", lambda n: False, WECK))
    uhr = [p for p in d.buehne.post if p.get("art") == "stoppuhr"][-1]
    assert uhr["titel"] == "End of sentence to first action" and uhr["median_text"] == "Median 1.25 s of 1 tasks"
    assert uhr["zustand"] == "halt" and uhr["wert"] == 1.25


# -- 4. Claude bedient für "Stoppuhr" nicht die Uhr-App ---------------------------------------------------------------------
def test_anweisung_nennt_die_festen_befehle():
    for system in (hirn.SYSTEM, hirn.system_fuer("en"), hirn.SYSTEM + abo.ABO_ZUSATZ):
        assert '"Stoppuhr an"' in system and '"Videomodus an"' in system and "stopwatch on" in system and "Uhr-App" in system


# -- Wortliste für die Erkennung je Sprache ---------------------------------------------------------------------------------
def test_hoerwoerter_je_sprache():
    o = object.__new__(ohr.Ohr)
    o.k = {"sprache": "en", "weckwoerter": WECK}
    en = o.woerter()
    for wort in ("Notepad", "Calculator", "Chrome", "Brave", "YouTube", "Wikipedia", "stopwatch", "video mode", "on", "off"):
        assert wort in en, wort
    o.k["sprache"] = "de"
    de = o.woerter()
    for wort in ("Editor", "Rechner", "Paint", "Stoppuhr", "Videomodus", "an", "aus", "Morph"):
        assert wort in de, wort
    assert "Stoppuhr an" not in de and "stopwatch on" not in en  # keine ganzen Befehle (Whisper wiederholt den Vorlauf)
    assert len(de) < 400 and len(en) < 400
    o.k["woerter"] = "Eigenes, Wort"
    assert o.woerter("en").endswith("Eigenes, Wort") and o.woerter("de").endswith("Eigenes, Wort")


# -- 5. Arbeitsbildschirm ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("monitore,wahl,soll", [
    (ZWEI, "links", 1), (ZWEI, "rechts", 0), (ZWEI, "haupt", 0), (ZWEI, "maus", None), (ZWEI, "1", 1), (ZWEI, "7", None),
    (DREI, "links", 2), (DREI, "rechts", 1), (DREI, "haupt", 0), (DREI, "2", 2), ([], "links", None)])
def test_arbeitsschirm_nach_lage(monitore, wahl, soll):
    assert ordnen.arbeitsschirm(monitore, wahl) == soll


@pytest.mark.parametrize("wert,soll", [(None, "maus"), ("links", "links"), ("Rechts", "rechts"), ("haupt", "haupt"), (1, "1"),
                                       ("1", "1"), ("quatsch", "maus"), (True, "maus"), (-1, "maus")])
def test_konfig_arbeitsschirm(wert, soll):
    werte = {} if wert is None else {"augen": {"bildschirm": wert}}
    assert konfig.arbeitsschirm(werte) == soll


def test_hauptbildschirm_ist_der_mit_der_ecke_null():
    assert ordnen.schirm_wort(ZWEI[::-1], "hauptbildschirm", (-500, 500)) == 1


@pytest.mark.parametrize("satz,wo", [
    ("Arbeite auf dem linken Bildschirm", "links"), ("Arbeite auf dem rechten Monitor", "rechts"),
    ("Arbeite auf dem Hauptbildschirm", "haupt"), ("Arbeite ab jetzt nur auf dem linken Bildschirm", "links"),
    ("Morph, arbeite auf dem linken Bildschirm.", "links"), ("Dirigent, work on the left screen", "links"),
    ("Bleib auf dem linken Bildschirm", "links"), ("Arbeite auf jedem Bildschirm", "maus"), ("Folge der Maus", "maus"),
    ("Work on the left screen", "links"), ("Work on the right monitor", "rechts"), ("Work on the main screen", "haupt"),
    ("Stay on the left display", "links"), ("Work on all screens", "maus"), ("Follow the mouse", "maus")])
def test_befehl_arbeitsschirm(satz, wo):
    b = weiche.verstehe(satz, lambda n: False, WECK)
    assert (b.art, b.teile) == ("arbeitsschirm", (wo,)), satz


def test_befehl_arbeitsschirm_wird_gemerkt_und_die_buehne_wechselt(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    gemeldet = []
    d.schirm_melden = lambda: gemeldet.append(1)
    d.fest(weiche.verstehe("Arbeite auf dem linken Bildschirm", lambda n: False, WECK))
    assert d.mund.gesagt[-1] == "Ab jetzt arbeite ich auf dem linken Bildschirm." and gemeldet
    assert konfig.arbeitsschirm(konfig.lies(tmp_path)) == "links"
    texte.setze("en")
    d.fest(weiche.verstehe("Follow the mouse", lambda n: False, WECK))
    assert d.mund.gesagt[-1] == "From now on I work on the screen where the mouse is."
    assert konfig.arbeitsschirm(konfig.lies(tmp_path)) == "maus"


class Mss:
    """mss mit Monitoren in der Reihenfolge von Windows (Hauptmonitor zuerst)."""
    def __init__(self, monitore):
        self.monitors = [{}] + [{"left": l, "top": o, "width": r - l, "height": u - o} for l, o, r, u in (m["bereich"] for m in monitore)]

    def mss(self): return self
    def __enter__(self): return self
    def __exit__(self, *a): return False


def augen(monitore, wahl, maus=(100, 100)):
    a = object.__new__(augenmodul.Augen)
    a._mss, a.hole_cursor, a.nummer, a.wahl = Mss(monitore), lambda: maus, None, lambda: wahl
    return a


@pytest.mark.parametrize("monitore,wahl,maus,soll", [(ZWEI, "links", (100, 100), 1), (ZWEI, "maus", (100, 100), 0),
                                                    (ZWEI, "maus", (-100, 500), 1), (DREI, "links", (4000, 10), 2),
                                                    (DREI, "rechts", (-100, 500), 1), (DREI, "haupt", (-100, 500), 0)])
def test_augen_folgen_dem_arbeitsschirm(monitore, wahl, maus, soll):
    a = augen(monitore, wahl, maus)
    a.folge_dem_zeiger()
    assert a.nummer == soll and a.arbeits_schirm() == soll


def test_augen_nach_abstecken_kein_programmfehler():
    a = augen(ZWEI, "links")
    a.nummer = 5
    assert a.schirm() == (0, 0, 3440, 1440)


class AugenFest(at.Augen):
    def __init__(self, bereich):
        super().__init__()
        self.bereich, self.nummer, self.gewechselt = bereich, 1, []
    def fester_bereich(self): return self.bereich
    def wechsel_zu(self, x, y):
        self.gewechselt.append((x, y))
        return True


class HaendeSchirm(at.Haende):
    monitore_liste = ZWEI

    def __init__(self):
        super().__init__()
        self.vorn_hwnd = None
    def vorn_merken(self): return self.vorn_hwnd
    def vorn_mitte(self):
        f = next((f for f in self.offen if getattr(f, "hwnd", None) == self.vorn_hwnd), None)
        return None if f is None else ((f.links + f.rechts) // 2, (f.oben + f.unten) // 2)
    def auf_schirm(self, f, arbeit): self.tat.append(("auf_schirm", f.titel, tuple(arbeit)))
    def browser_oeffnen(self, f, url, neues_fenster):
        self.tat.append(("browser", f.prozess, url, neues_fenster))
        return True


def werkzeuge(haende, bereich=(-1920, 180, 1920, 1080)):
    w = Werkzeuge(haende, AugenFest(bereich), at.Buehne(), at.Mund(), at.Freigabe(), konfig.lies().regeln, Protokoll(None),
                  threading.Event())
    zeit = [0.0]

    def uhr():  # jede Abfrage eine halbe Sekunde später: Warten endet sicher an seiner Grenze
        zeit[0] += 0.5
        return zeit[0]
    w.uhr, w.schlafe = uhr, (lambda s: None)
    return w


def test_webseite_oeffnet_neues_browserfenster_statt_nutzers_brave_zu_ziehen():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]  # des Nutzers Brave auf dem Hauptmonitor
    w = werkzeuge(h)
    assert w._browser_auf_arbeitsschirm("https://de.wikipedia.org/") is True
    assert ("browser", "brave.exe", "https://de.wikipedia.org/", True) in h.taten()
    h.vorn_hwnd = 7  # kam doch das Fenster des Nutzers nach vorn: es bleibt, wo es ist
    assert w._vorn_auf_arbeitsschirm(alte={7}) is False and not [t for t in h.taten() if t[0] == "auf_schirm"]
    h.offen.append(fenster(8, "brave.exe", "Wikipedia - Brave", 0, 0, 1600, 1000))  # das neue Fenster kommt nach links
    h.vorn_hwnd = 8
    assert w._vorn_auf_arbeitsschirm(alte={7}) is True
    assert ("auf_schirm", "Wikipedia - Brave", (-1920, 180, 0, 1212)) in h.taten()


def test_webseite_als_tab_wenn_der_browser_schon_auf_dem_arbeitsschirm_ist():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392),
               fenster(9, "brave.exe", "Neuer Tab - Brave", -1900, 200, -20, 1200)]
    w = werkzeuge(h)
    assert w._browser_auf_arbeitsschirm("https://www.youtube.com/") is True
    assert ("platz", "Neuer Tab - Brave", "vorn") in h.taten()
    assert ("browser", "brave.exe", "https://www.youtube.com/", False) in h.taten()


def test_webseite_werkzeug_nimmt_den_weg_ueber_den_arbeitsschirm():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    w = werkzeuge(h)
    w._w_webseite("https://de.wikipedia.org/")
    assert ("browser", "brave.exe", "https://de.wikipedia.org/", True) in h.taten()
    assert not [t for t in h.taten() if t[0] == "webseite"]  # nicht über den Standardbrowser im Fenster des Nutzers


def test_ohne_arbeitsschirm_wie_bisher():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    w = werkzeuge(h, bereich=None)
    h.vorn_hwnd = 7
    assert w._browser_auf_arbeitsschirm("https://x.ch/") is False and w._vorn_auf_arbeitsschirm() is False
    assert w.arbeitsschirm_text() == "" and w.fester_schirm(ZWEI) is None


@pytest.mark.parametrize("prozess,titel,alt,geholt", [
    ("calculatorapp.exe", "Rechner", True, True), ("mspaint.exe", "Unbenannt - Paint", True, True),
    ("notepad.exe", "Unbenannt - Editor", True, True), ("notepad.exe", "*Einkauf.txt - Editor", True, False),
    ("notepad.exe", "Einkauf.txt - Editor", False, True), ("chrome.exe", "Mail - Google Chrome", True, False),
    ("chrome.exe", "Neuer Tab - Google Chrome", False, True)])
def test_welche_fenster_auf_den_arbeitsschirm_kommen(prozess, titel, alt, geholt):
    h = HaendeSchirm()
    h.offen = [fenster(3, prozess, titel, 100, 100, 1100, 800)]
    h.vorn_hwnd = 3
    w = werkzeuge(h)
    assert w._vorn_auf_arbeitsschirm(alte={3} if alt else set()) is geholt


def test_gesperrte_fenster_und_fenster_dort_bleiben():
    h = HaendeSchirm()
    h.offen = [fenster(3, "chrome.exe", "PostFinance - Google Chrome", 100, 100, 1100, 800),
               fenster(4, "mspaint.exe", "Paint", -1500, 300, -200, 1000)]
    w = werkzeuge(h)
    assert w._auf_arbeitsschirm(h.offen[0]) is False and w._auf_arbeitsschirm(h.offen[1]) is False


def test_ordnen_und_hinweis_fuer_claude_nutzen_den_arbeitsschirm():
    h = HaendeSchirm()
    h.offen = [fenster(1, "chrome.exe", "A - Google Chrome", 100, 100, 900, 700), fenster(2, "code.exe", "B - Code", 1000, 100, 1900, 700)]
    w = werkzeuge(h)
    w.ordne_fenster(h.offen, "nebeneinander", None, ZWEI)
    ziele = [t[2] for t in h.taten() if t[0] == "rechteck"]
    assert ziele and all(z[0] < 0 for z in ziele)  # auf dem linken Bildschirm, nicht auf dem des ersten Fensters
    assert "Arbeitsbildschirm" in w.arbeitsschirm_text() and "1920x1080" in w.arbeitsschirm_text()


def test_ziel_auf_schirm_bleibt_in_der_flaeche():
    assert ordnen.ziel_auf_schirm((0, 0, 3440, 1392), (-1920, 180, 0, 1212)) == (-1920, 180, 1920, 1032)
    assert ordnen.ziel_auf_schirm((100, 100, 900, 700), (-1920, 180, 0, 1212)) == (-1360, 396, 800, 600)


def test_menue_und_standzeile():
    assert weiche.verstehe(app.SCHIRME["Linker Bildschirm"], lambda n: False).teile == ("links",)
    assert app.aktive_eintraege({"augen": {"bildschirm": "links"}})["Bildschirm"] == "Linker Bildschirm"
    assert app.aktive_eintraege({})["Bildschirm"] == "Wo die Maus ist"
    assert app.stand_text({"augen": {"bildschirm": "links"}}, True).endswith("arbeitet links")
    assert app.stand_anzeige({"augen": {"bildschirm": "links"}, "ohr": {"sprache": "en"}}, True).endswith("works on the left screen")
    for text in [*app.SCHIRME, "Bildschirm"]:
        assert app.menue_text(text, "en") != text, text


def test_folge_vorn_holt_das_neue_fenster_und_bleibt_auf_dem_arbeitsschirm():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392), fenster(8, "mspaint.exe", "Unbenannt - Paint", 100, 100, 900, 700)]
    w = werkzeuge(h)
    h.vorn_hwnd = 8
    assert "Arbeitsbildschirm geholt" in w._folge_vorn(alte={7})
    assert ("auf_schirm", "Unbenannt - Paint", (-1920, 180, 0, 1212)) in h.taten() and w.augen.gewechselt == [] and w.augen.nummer == 1


def test_folge_vorn_wechselt_nie_zu_nutzers_browser():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    w = werkzeuge(h)
    h.vorn_hwnd = 7
    text = w._folge_vorn(alte={7})
    assert "anderen Bildschirm und bleibt dort" in text and w.augen.gewechselt == [] and w.augen.nummer == 1
    assert not [t for t in h.taten() if t[0] == "auf_schirm"]


def test_fenster_werkzeug_zieht_den_browser_nicht_her():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392), fenster(8, "mspaint.exe", "Unbenannt - Paint", 100, 100, 900, 700)]
    w = werkzeuge(h)
    h.vorn_hwnd = 7
    w._w_fenster("brave", "vorn")
    assert not [t for t in h.taten() if t[0] == "auf_schirm"]
    h.vorn_hwnd = 8
    w._w_fenster("paint", "links")
    assert ("auf_schirm", "Unbenannt - Paint", (-1920, 180, 0, 1212)) in h.taten()


def test_webseite_holt_das_neue_browserfenster_auch_wenn_es_hinten_bleibt():
    h = HaendeSchirm()
    h.offen = [fenster(7, "brave.exe", "Gmail - Brave", 0, 0, 3440, 1392)]
    h.vorn_hwnd = 7  # Windows liess das Fenster des Nutzers vorn

    def oeffnen(f, url, neues_fenster):
        h.tat.append(("browser", f.prozess, url, neues_fenster))
        h.offen.append(fenster(8, "brave.exe", "Wikipedia - Brave", 0, 0, 1600, 1000))
        return True
    h.browser_oeffnen = oeffnen
    w = werkzeuge(h)
    text, _ = w._w_webseite("https://de.wikipedia.org/")
    assert ("platz", "Wikipedia - Brave", "vorn") in h.taten()
    assert ("auf_schirm", "Wikipedia - Brave", (-1920, 180, 0, 1212)) in h.taten()
    assert not [t for t in h.taten() if t[0] == "auf_schirm" and t[1] == "Gmail - Brave"] and w.augen.gewechselt == []
