"""des Nutzers Liste aus dem Test mit einem Kollegen (23.12.2026), der Teil mit den Bildschirmen: Sie heissen, wie sie wirklich stehen ("der rechte" stand oben), "Get off my monitor" gilt, bis
man ihn ruft, und ein Auftrag bleibt auf dem Bildschirm, auf dem er begann."""
import re
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.common import settings_catalog, configuration, texts
from morph.app import app_link
from morph.desktop import screens
from morph.desktop.window_layouts import neighbour, screen_names, screen_by_word
from morph.safety.gatekeeper import Target
from morph.tools.errors import Stopped
from morph.language.understanding import understand
from test_alltag import bau as buero  # noqa: F401
from test_alltag import blasen, fertig, sagen
from test_schirme import HAUPT, LINKS, MAUS_HAUPT, MAUS_LINKS, TABELLE, Augen, auftrag, bau, liegt, orte, zeichne

B, H = 1920, 1080


def stehen(*ecken, gross=(B, H)):
    return [{"bereich": (l, o, l + (r[0] if r else gross[0]), o + (r[1] if r else gross[1]))} for l, o, *r in ecken]


@pytest.fixture(autouse=True)
def deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


# -- Wie sie heissen ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("monitore, namen", [
    (stehen((0, 0)), [""]),
    (stehen((0, 0, 3440, 1440), (-1680, 0, 1680, 1050)), ["rechts", "links"]),  # Der Nutzer
    (stehen((0, 0), (960, -1080)), ["unten", "oben"]),  # der Kollege: oben, etwas nach rechts versetzt. Früher hiess er "rechts"
    (stehen((0, 0), (0, -1080)), ["unten", "oben"]),
    (stehen((0, 0, 3440, 1440), (760, 1440, 1920, 1200)), ["oben", "unten"]),  # Laptop unter dem Breitbild
    (stehen((0, 0, 2560, 1440), (2560, 700, 1920, 1200)), ["links", "rechts"]),  # Laptop daneben, aber tiefer
    (stehen((0, 0, 2560, 1440), (2560, -400, 1440, 2560)), ["links", "rechts"]),  # daneben einer hochkant
    (stehen((0, 0), (1920, 0), (-1920, 0)), ["mitte", "rechts", "links"]),
    (stehen((0, 0), (1920, 0), (960, -1080)), ["links", "rechts", "oben"]),
    (stehen((0, 0), (0, 1080), (0, -1080)), ["mitte", "unten", "oben"]),
    (stehen((0, 0), (1920, 0), (0, -1080), (1920, -1080)), ["links unten", "rechts unten", "links oben", "rechts oben"]),
    (stehen((0, 0), (1920, 0), (-1920, 0), (0, -1080)), ["mitte", "rechts", "links", "oben"])])
def test_sie_heissen_wie_sie_stehen(monitore, namen):
    assert screen_names(monitore) == namen and len(set(namen)) == len(namen)
    for sprache in ("de", "en"):
        texts.set_language(sprache)
        assert all(screens.on_screen(n) for n in namen if n)  # und jeder lässt sich aussprechen
    if len(monitore) > 1:
        assert all(screen_by_word(monitore, n, (0, 0)) == i for i, n in enumerate(namen))


@pytest.mark.parametrize("ecken, wort, soll", [([(i * B, 0) for i in range(4)], "links", 0), ([(i * B, 0) for i in range(4)], "rechts", 3), ([(0, i * H) for i in range(4)], "oben", 0)])
def test_bei_vieren_in_einer_reihe_ist_der_linke_der_linke(ecken, wort, soll):
    """Die mittleren heissen "2. von links" und "3. von links". Stand die Maus auf einem davon, galt er als der linke."""
    for l, o in ecken:
        assert screen_by_word(stehen(*ecken), wort, (l + 900, o + 500)) == soll


def test_jeder_name_ist_eindeutig_egal_wie_sie_stehen():
    import random
    zufall = random.Random(7)
    for _ in range(400):
        spalten, zeilen = zufall.randint(1, 4), zufall.randint(1, 3)
        plaetze = zufall.sample([(s, z) for s in range(spalten) for z in range(zeilen)], k=zufall.randint(1, spalten * zeilen))
        m = stehen(*[(s * B + zufall.randint(-150, 150), z * H + zufall.randint(-90, 90)) for s, z in plaetze])
        namen = screen_names(m)
        assert len(set(namen)) == len(m), (plaetze, namen)
        assert all(screens.on_screen(n) for n in namen if n)


UEBEREINANDER = stehen((0, 0), (960, -1080))


@pytest.mark.parametrize("wort, soll", [("oberen", 1), ("top", 1), ("unteren", 0), ("bottom", 0), ("rechten", 1), ("left", 0), ("mittleren", None), ("linken oberen", None)])
def test_wer_ihn_anders_nennt_wird_verstanden_wenn_es_klar_ist(wort, soll):
    """Der obere ragt deutlich nach rechts: Dann meint "der rechte" ihn."""
    assert screen_by_word(UEBEREINANDER, wort, (0, 0)) == soll


def test_stehen_sie_genau_uebereinander_gibt_es_keinen_rechten():
    genau = stehen((0, 0), (0, -1080))
    assert screen_by_word(genau, "rechten", (0, 0)) is None and screen_by_word(genau, "oberen", (0, 0)) == 1
    assert screen_by_word(stehen((0, 0, 3440, 1440), (-1680, 0, 1680, 1050)), "oberen", (0, 0)) is None  # gleich hoch am oberen Rand: Keiner ist der obere


def test_nachbarn():
    viereck = stehen((0, 0), (1920, 0), (0, -1080), (1920, -1080))
    assert [neighbour(viereck, 0, s) for s in ("links", "rechts", "oben", "unten")] == [None, 1, 2, None]


@pytest.mark.parametrize("satz, art, teile", [
    ("Arbeite auf dem oberen Bildschirm", "arbeitsschirm", ("oben",)), ("Work on the top screen", "arbeitsschirm", ("oben",)), ("Work on the bottom left monitor", "arbeitsschirm", ("links unten",)),
    ("Arbeite auf dem Bildschirm rechts oben", "arbeitsschirm", ("rechts oben",)), ("Tafel auf den oberen Bildschirm", "tafel", ("schirm", "oberen")), ("Move the board to the lower screen", "tafel", ("schirm", "unteren")),
    ("Schieb Brave auf den oberen Bildschirm", "schieben", ("brave", "oberen")), ("Zeig es oben", "tafel", ("es", "oben")), ("Kachle alle Fenster auf dem unteren Bildschirm", "ordnen", ("raster", "unteren")),
    ("Tile all windows on the top screen", "ordnen", ("raster", "top"))])
def test_man_kann_sie_so_nennen(satz, art, teile):
    b = understand(satz, lambda n: n == "brave")
    assert (b.kind, b.parts) == (art, teile)


def test_auch_beim_zeichnen():
    assert screens.screen_wish("Zeichne mir ein Triebwerk auf dem oberen Bildschirm") == "oberen" and screens.screen_wish("Draw me a cell on the top screen") == "oberen"


OBEN = (960, -1080, B, H)
UNTEN = (0, 0, B, H)


def test_claude_erfaehrt_wie_sie_stehen():
    w = bau((UNTEN, OBEN))
    auftrag(w, "Öffne Paint", (500, 500))
    text = w.work_screen_text()
    assert "0 unten (Hauptbildschirm), 1 oben" in text and "Sie arbeiten auf 0 unten" in text and "rechts" not in text
    assert bau((UNTEN,)).work_screen_text() == ""  # bei nur einem kein Wort davon


def test_arbeite_auf_dem_rechten_nennt_ihn_beim_richtigen_namen(buero):  # noqa: F811
    d = buero()
    d.hands.monitore_liste = [m | {"arbeit": m["bereich"]} for m in UEBEREINANDER]
    d.eyes = d.tools.eyes
    sagen(d, "Arbeite auf dem rechten Bildschirm")
    assert d.voice.said[-1] == "Ab jetzt arbeite ich auf dem oberen Bildschirm." and configuration.work_screen(d.config) == "oben"
    d.hands.monitore_liste = [m | {"arbeit": m["bereich"]} for m in stehen((0, 0), (0, -1080))]
    d.tools.eyes.all_screens = lambda: [(0, 0, B, H), (0, -1080, B, H)]
    sagen(d, "Arbeite auf dem linken Bildschirm")
    assert d.voice.said[-1] == "So einen gibt es hier nicht. Ihre Bildschirme stehen oben und unten." and configuration.work_screen(d.config) == "oben"
    texts.set_language("en")
    sagen(d, "Work on the left screen")
    assert d.voice.said[-1] == "There is no such screen here. Yours are top and bottom."


def test_die_einstellungen_bieten_nur_an_was_da_steht():
    def wahl(namen):
        return [w.name[1] for w in settings_catalog.SETTINGS_BY_ID["augen.bildschirm"].choices if settings_catalog.is_screen_here(w.value, namen)]
    assert wahl(["unten", "oben"]) == ["Where the mouse is", "Top screen", "Bottom screen", "Main screen"]
    assert wahl(["rechts", "links"]) == ["Where the mouse is", "Left screen", "Right screen", "Main screen"] and len(wahl(None)) == 7
    assert app_link.screens_here(lambda: UEBEREINANDER) == ["unten", "oben"] and app_link.screens_here(lambda: 1 / 0) is None


# -- Er bleibt, wo er begann -------------------------------------------------------------------------------------------------------------------
class Zwei(Augen):
    """Wie eyes.Eyes: Vor jedem Auftrag fragt er, ob er noch bleibt."""
    stays_on = staticmethod(lambda: None)

    def pointer_screen(self): return self.bei(*self.mouse)

    def follow_pointer(self):
        ecke = self.stays_on()
        self.number = next((i for i, s in enumerate(self.schirme) if tuple(s[:2]) == ecke), None) if ecke is not None else self.pointer_screen()


class Hand(at.Haende):
    """Fenster haben einen Platz, und Morph bewegt die Maus wirklich."""
    def __init__(self, augen, monitore):
        super().__init__()
        self.eyes, self.monitore_liste, self.open, self.vorn_h, self.neu = augen, [m | {"arbeit": m["bereich"]} for m in monitore], [], None, {}

    def all_windows(self): return self.open
    def front_handle(self): return self.vorn_h
    def front_centre(self): return next(((f.left + f.right) / 2, (f.top + f.bottom) / 2) for f in self.open if f.hwnd == self.vorn_h)
    def front_target(self): return next((Target(f.process, f.title) for f in self.open if f.hwnd == self.vorn_h), Target("explorer.exe", "Desktop"))
    def find_window(self, t): return next((f for f in self.open if t.lower() in (f.title + f.process).lower()), None)

    def place_window(self, f, platz):
        self.vorn_h = f.hwnd
        super().place_window(f, platz)

    def launch(self, name):
        if name in self.neu:  # Windows öffnet es, wo es zuletzt war
            self.open.insert(0, self.neu.pop(name))
        self.vorn_h = self.find_window(name).hwnd
        return True, f"{name} offen"

    def move_to_screen(self, f, arbeit):
        f.left, f.top, f.right, f.bottom = arbeit[0] + 10, arbeit[1] + 10, arbeit[0] + 800, arbeit[1] + 600
        self.tat.append(("auf_schirm", f.title, arbeit[:2]))
        return True

    def click(self, x, y, art, tasten):
        self.mouse = (x, y)
        super().click(x, y, art, tasten)


def fenster(name, ecke, hwnd):
    return N(process=f"{name}.exe", title=name.capitalize(), hwnd=hwnd, minimized=False, left=ecke[0] + 100, top=ecke[1] + 100, right=ecke[0] + 900, bottom=ecke[1] + 700)


@pytest.fixture
def zwei():
    from morph.common.event_log import EventLog
    from morph.tools.toolbox import Toolbox
    a = Zwei((UNTEN, OBEN))
    w = Toolbox(Hand(a, UEBEREINANDER), a, at.Buehne(), at.Mund(), at.Freigabe(True), configuration.read().rules, EventLog(None), at.stoppknopf())
    a.stays_on = w.stays_on
    return w


def beginne(w, satz="Öffne Spotify", maus=(500, 500)):
    auftrag(w, satz, maus)


def test_ein_neues_programm_kommt_zu_ihm_statt_er_zu_ihm(zwei):
    """Vorher nahm er mitten im Auftrag den Bildschirm, auf dem Windows das Fenster zufällig öffnete: Der Nutzer sah nicht mehr, was geschah."""
    zwei.hands.neu["spotify"] = fenster("spotify", OBEN, 7)
    beginne(zwei)
    e = zwei.run_round([at.ruf("oeffne", name="spotify")])[0]
    assert ("auf_schirm", "Spotify", (0, 0)) in zwei.hands.taten() and liegt(zwei) == 0 and zwei.view.top == 0
    assert "auf diesen Bildschirm geholt" in str(e["content"]) and zwei.voice.said == []


def test_was_dort_schon_offen_ist_holt_ihn_dorthin_und_er_sagt_es_einmal(zwei):
    zwei.hands.open = [fenster("spotify", OBEN, 7), fenster("editor", OBEN, 8)]
    beginne(zwei)
    zwei.run_round([at.ruf("fenster", titel="spotify", platz="vorn")])
    zwei.run_round([at.ruf("fenster", titel="editor", platz="vorn")])
    zwei.run_round([at.ruf("left_click", True, coordinate=[50, 50])])
    assert zwei.voice.said == ["Das ist auf dem oberen Bildschirm offen, ich mache dort weiter."] and liegt(zwei) == 960
    assert not any(t[0] == "auf_schirm" for t in zwei.hands.taten())  # das Fenster des Nutzers bleibt, wo es ist


def test_after_a_stop_it_neither_moves_there_nor_says_so(zwei, monkeypatch):
    """The stop came while it waited for the mouse before a click on the other screen; the sentence was still said (random run, start 3)."""
    beginne(zwei)
    zwei.run_round([at.ruf("bildschirm", nummer=1)])
    zwei.stage.post.clear()
    monkeypatch.setattr(zwei, "_wait_for_mouse", lambda *a, **kw: zwei.stop.set())
    with pytest.raises(Stopped):
        zwei.run_round([at.ruf("left_click", True, coordinate=[50, 50])])
    assert zwei.voice.said == [] and not [p for p in zwei.stage.post if p["art"] == "schirm"]


def test_auf_englisch_heisst_er_top(zwei):
    texts.set_language("en")
    zwei.hands.open = [fenster("spotify", OBEN, 7)]
    beginne(zwei)
    zwei.run_round([at.ruf("fenster", titel="spotify", platz="vorn")])
    assert zwei.voice.said == ["That's open on the top screen, so I'll continue there."]


def test_sieht_claude_sich_den_anderen_nur_an_bleibt_die_figur(zwei):
    beginne(zwei)
    zwei.stage.post.clear()
    zwei.run_round([at.ruf("bildschirm", nummer=1)])
    assert not [p for p in zwei.stage.post if p["art"] == "schirm"] and zwei.voice.said == []
    zeichne(zwei, {"form": "tafel", "text": "Teile"}, TABELLE)  # und eine neue Tafel steht, wo er arbeitet
    assert orte(zwei) == {(0, 0)}


def test_eine_seite_oeffnet_er_hier_auch_wenn_der_browser_dort_ist(zwei):
    h = zwei.hands
    h.open = [fenster("chrome", OBEN, 7)]
    h.vorn_h, auf = 7, []

    def oeffnen(f, url, neu):
        auf.append(neu)
        h.open.insert(0, fenster("chrome", OBEN, 9))
        h.vorn_h = 9
        return True
    h.open_in_browser = oeffnen
    beginne(zwei, "Öffne Wikipedia")
    zwei.clock = iter([i / 4 for i in range(400)]).__next__
    zwei.sleep = lambda s: None
    zwei.run_round([at.ruf("webseite", url="https://www.wikipedia.org/")])
    assert auf == [True] and ("auf_schirm", "Chrome", (0, 0)) in h.taten() and liegt(zwei) == 0


def test_gleich_danach_bleibt_er_dort(zwei):
    """Morphs eigener Klick oder ein Blick des Nutzers auf den anderen Bildschirm nimmt ihn nicht mit."""
    beginne(zwei)
    zwei.run_round([at.ruf("left_click", True, coordinate=[50, 50])])
    zwei.task_over()
    beginne(zwei, "Und jetzt auf Speichern", maus=(1500, -500))
    assert zwei.view.top == 0 and liegt(zwei) == 0


def test_steht_die_maus_noch_wo_er_sie_liess_sagt_sie_nichts(zwei):
    zwei.hands.open = [fenster("spotify", OBEN, 7)]
    beginne(zwei)
    zwei.run_round([at.ruf("left_click", True, coordinate=[50, 50])])
    zwei.task_over()
    zwei._last_place = (zwei._last_place[0], time.monotonic() - 900, (50, 50))  # eine Viertelstunde später
    zwei.hands.mouse = (51, 49)
    assert zwei.stays_on() == (0, 0)
    zwei.hands.mouse = (1500, -500)  # der Nutzer hat sie bewegt
    assert zwei.stays_on() is None


@pytest.mark.parametrize("satz, oben", [("Was ist das hier?", -1080), ("What is this?", -1080), ("Mach das nochmals grösser", 0)])
def test_zeigt_er_gleich_danach_auf_etwas_gilt_doch_die_maus(zwei, satz, oben):
    beginne(zwei)
    zwei.task_over()
    beginne(zwei, satz, maus=(1500, -500))
    assert zwei.view.top == oben


def test_nennt_er_selbst_einen_gilt_der(zwei):
    beginne(zwei)
    zwei.task_over()
    beginne(zwei, "Zeichne mir eine Zelle auf dem oberen Bildschirm")
    assert zwei.view.top == -1080


# -- "Geh weg" ---------------------------------------------------------------------------------------------------------------------------------
WEG = ["Geh weg", "Geh mal weg da", "Geh mir aus dem Weg", "Verpiss dich", "Verpiss dich vom Monitor", "Hau ab", "Zisch ab", "Verschwinde von meinem Bildschirm", "Runter von meinem Monitor", "Du bist im Weg", "Mach Platz",
       "Ey, verpiss dich endlich, du Idiot", "Kannst du bitte aus dem Weg gehen?", "Morph, geh weg", "Go away", "Get off my monitor", "Get off my fucking screen", "Get the hell out of my way", "Get lost", "Piss off", "Fuck off my monitor",
       "You're in the way", "You're blocking my view", "Can you go away?", "Leave my screen", "Move out of the way"]
AUF = [("Go to the other screen", "anderen"), ("Geh auf den anderen Bildschirm", "anderen"), ("Get off my monitor and go to the other one", "anderen"), ("Verpiss dich auf den anderen Monitor", "anderen"), ("Move to the left monitor", "linken"),
       ("Geh auf den oberen Bildschirm", "oberen"), ("Can you go to the top screen?", "oberen"), ("Kannst du auf den linken Bildschirm gehen", "linken")]
HER = ["Komm zurück", "Come back", "You can come back now", "Du kannst wieder kommen"]  # "Komm her" und "Come here": test_hierher.py
ANDERES = ["Geh weg von dieser Seite", "Geh zu Chrome", "Mach das weg", "Move the window away", "Go to the settings", "Komm zum Punkt", "Go back", "Geh zurück", "Geh auf den anderen Tab", "Put Chrome on the other screen", "Schieb Chrome auf den anderen Bildschirm",
           "Get off the phone", "Get the other screen ready for my talk", "Arbeite auf dem linken Bildschirm", "Räum meinen Bildschirm auf", "Geh auf die Webseite von Digitec"]


@pytest.mark.parametrize("satz, soll", [*((s, "weg") for s in WEG), *AUF, *((s, "her") for s in HER), *((s, "") for s in ANDERES)])
def test_auch_grob_gesagt(satz, soll):
    b = understand(satz, lambda n: n == "chrome", ("morph",))
    assert (b.parts[0] if b.kind == "abseits" else "") == soll


@pytest.fixture
def d(buero, zwei):  # noqa: F811
    d = buero()
    d.eyes, d.hands, d.hand, d.tools.hands, d.tools.eyes = zwei.eyes, zwei.hands, zwei.hands, zwei.hands, zwei.eyes
    d.tools.figure.in_a_task, d.tools.speech.announce_screen, d.eyes.stays_on = d.is_busy, d._speak, d.tools.stays_on
    d.report_screen = lambda: type(d).report_screen(d)
    d.report_screen()
    return d


def maus(d, x, y):
    d.hands.mouse = d.eyes.mouse = (x, y)


def test_weg_heisst_weg_und_die_maus_holt_ihn_nicht_zurueck(d):
    assert liegt(d) == 0
    sagen(d, "Get off my monitor")
    assert liegt(d) == 960 and d.voice.said == [] and d.claude.auftraege == []  # wortlos, sofort, ohne Claude
    for satz in ("Öffne den Bericht", "Schreib das fertig"):
        sagen(d, satz)
        assert liegt(d) == 960 and d.tools.view.top == 0  # gearbeitet wird, wo die Maus ist
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Klick da drauf")
    assert ("left_click", 50, 50, "") in d.hands.taten() and liegt(d) == 960


def test_bis_man_ihn_ruft(d):
    for ruf, taste in (("Komm zurück", True), ("Morph", False), ("Morph", True), ("Hey Morph", True)):  # mit ausgeschaltetem Mikrofon ist die Taste der einzige Weg
        sagen(d, "Geh weg")
        assert liegt(d) == 960
        sagen(d, ruf, taste=taste)
        assert liegt(d) == 0 and d.tools._away is None and d.claude.auftraege == []


def test_nach_dem_naechsten_satz_hoert_er_nicht_mehr_nach(d):
    """Gerufen hört er acht Sekunden ohne Namen zu, aber nur auf einen Satz, auch wenn der mit der Taste kommt."""
    for taste in (False, True):
        sagen(d, "Morph", taste=False)
        assert d._awake_until > time.monotonic()
        sagen(d, "Öffne den Bericht", taste=taste)
        assert d._awake_until == 0


def test_nur_sein_name_ist_kein_auftrag_ausser_er_fragte_danach(d):
    d.ear.listening.set()
    sagen(d, "Morph")
    assert d.claude.auftraege == [] and d._awake_until > time.monotonic() and d.figure.awake_until > d.figure.clock()
    d.config["ohr"]["immer_zuhoeren"], d._awake_until = False, 0
    d.ear.listening.clear()
    sagen(d, "Morph")
    assert d.claude.auftraege == [] and d._awake_until == 0 and blasen(d).endswith("Bereit")  # ohne Taste hört er gerade nichts: Das behauptet er auch nicht
    sagen(d, "Geh weg", "Hallo Morph")
    assert d.claude.auftraege == ["Hallo Morph"] and d.tools._away is None
    d.claude.antworten = [at.antwort(at.text("Wie heisst der Butler von Tony Stark?"))]
    sagen(d, "Stell mir eine Quizfrage", "Morph")
    assert d.claude.auftraege[-1] == "Morph"


def test_oder_anderswohin_schickt(d):
    sagen(d, "Go to the top screen")
    maus(d, 1500, -500)
    sagen(d, "Öffne den Bericht")
    assert liegt(d) == 960
    sagen(d, "Geh auf den unteren Bildschirm", "Öffne den Bericht")
    assert liegt(d) == 0 and d.tools.view.top == -1080
    sagen(d, "Folge der Maus")
    assert liegt(d) == 960 and d.tools._away is None
    sagen(d, "Geh auf den linken Bildschirm")
    assert liegt(d) == 0  # der untere ragt nach links: Es ist klar, welcher gemeint ist


def test_muss_er_etwas_zeigen_kommt_er_kurz_und_geht_wieder(d):
    sagen(d, "Geh weg")
    d.claude.antworten = [at.antwort(at.ruf("zeige", x=40, y=40, text="Hier"))]
    sagen(d, "Wo ist der Knopf zum Speichern")
    assert liegt(d) == 0 and d.tools._away == (960, -1080)
    d.tools._has_been = None
    d.tools.away_again()
    assert liegt(d) == 960


def test_eine_karte_kommt_dorthin_wo_er_arbeitet_und_dann_geht_er_wieder(d):
    """Auf dem anderen Bildschirm sähe der Nutzer sie vielleicht nicht, und ein Countdown liefe unbemerkt ab."""
    sagen(d, "Geh weg")
    wo, frage = [], d.approval_card.ask
    d.approval_card.ask = lambda *a, **kw: (wo.append(liegt(d)), True)[1]
    d.hands.target_at = lambda x, y: Target("chrome.exe", "Gmail", "Senden", "button")
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Mach das fertig")
    assert wo == [0] and liegt(d) == 960 and frage is not None


def test_eine_tafel_steht_dann_dort_wo_er_ist(d):
    sagen(d, "Geh weg")
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "tafel", "text": "Teile"}, TABELLE]))]
    sagen(d, "Zeichne mir die Teile auf")
    assert orte(d.tools) == {(960, -1080)} and liegt(d) == 960


def test_steht_eine_tafel_da_nimmt_er_sie_mit(d):
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "tafel", "text": "Teile"}, TABELLE]))]
    sagen(d, "Zeichne mir die Teile auf")
    assert orte(d.tools) == {(0, 0)}
    sagen(d, "Geh auf den anderen Bildschirm")
    assert orte(d.tools) == {(960, -1080)} and liegt(d) == 960


def test_von_beiden_verjagt_geht_er_klein_an_den_rand(d):
    sagen(d, "Geh weg", "Geh weg")
    assert liegt(d) == 960 and d.stage.post[-1] != {} and [p for p in d.stage.post if p["art"] == "abseits"][-1]["wie"] == "weg" and d.tools._is_small
    sagen(d, "Komm her")
    assert {"art": "abseits", "an": False} in d.stage.post and liegt(d) == 0


def test_mit_nur_einem_bildschirm_macht_er_sich_klein_und_still(d):
    d.eyes.schirme = [UNTEN]
    d.hands.monitore_liste = d.hands.monitore_liste[:1]
    d.voice.speaking.set()
    sagen(d, "Verpiss dich vom Monitor")
    assert [p for p in d.stage.post if p["art"] == "abseits"] == [{"art": "abseits", "an": True, "wie": "weg", "kanten": {"0,0": ["links", "rechts"]}}] and not d.voice.speaking.is_set() and d.voice.said == []
    sagen(d, "Öffne den Bericht")
    assert d.tools._is_small  # bleibt klein, auch beim Arbeiten
    d.stage.post.clear()
    sagen(d, "Geh auf den anderen Bildschirm")
    assert "Sie haben nur diesen einen Bildschirm." in blasen(d) and {"art": "abseits", "an": True, "wie": "klein"} in d.stage.post


def test_mitten_in_der_arbeit_geht_er_weg_und_arbeitet_weiter(d):
    import threading
    d.claude.warte = threading.Event()
    d.take_sentence("Räum meine Mails auf", True)
    ende = time.monotonic() + 3
    while not d.claude.auftraege and time.monotonic() < ende:
        time.sleep(.01)
    d.take_sentence("Get off my monitor", True)
    assert liegt(d) == 960 and not d.stop.is_set() and d.is_busy() and not d.everyday.noted
    d.claude.warte.set()


def test_ein_video_schickt_ihn_nicht_weg(d):
    d.config["ohr"]["modus"] = "immer"
    d.take_sentence("Go away", False)
    assert liegt(d) == 0 and d.tools._away is None


def an_der_karte(d, wie="wartet"):
    """Ein Auftrag, der abschicken will, und die Karte dazu steht da. wie "zaehlt": Sie läuft von selbst ab."""
    d.hands.target_at = lambda x, y: Target("chrome.exe", "Gmail", "Senden", "button")
    d.approval_card.wait_s = d.approval_card.countdown_s = 3.0
    if wie == "zaehlt":
        d.tools._how_to_ask = lambda *a, **kw: ("countdown", 3.0)
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50])), at.antwort(at.text("Gut."))]
    d.take_sentence("Mach das fertig", True)
    ende = time.monotonic() + 3
    while not (d.approval_card.open and d.approval_card.counting is (wie == "zaehlt")) and time.monotonic() < ende:
        time.sleep(.01)
    assert d.approval_card.open and d.approval_card.counting is (wie == "zaehlt") and liegt(d) == 0


@pytest.mark.parametrize("satz, taste, wie", [("Geh weg", True, "wartet"), ("Morph, geh weg", False, "wartet"), ("Get off my monitor", True, "wartet"), ("Morph, geh weg", False, "zaehlt")])
def test_steht_eine_karte_im_weg_heisst_geh_weg_nein_und_dann_geht_er(d, satz, taste, wie):
    """Der Satz käme sonst als Änderungswunsch zum Entwurf bei Claude an, und die Figur bliebe."""
    an_der_karte(d, wie)
    d.take_sentence(satz, taste)
    fertig(d)
    assert not d.approval_card.open and not [t for t in d.hands.taten() if t[0] == "left_click"] and liegt(d) == 960
    assert "Nicht nochmals versuchen" in d.claude.zurueck and not re.search("geh weg|get off", d.claude.zurueck, re.I)


def test_das_zimmer_verwirft_keine_karte(d):
    an_der_karte(d)
    d.take_sentence("Geh weg", False)
    time.sleep(.1)
    assert d.approval_card.open and d.tools._away is None
    d.stop.set()
    fertig(d)


@pytest.mark.parametrize("wie", ["wartet", "zaehlt"])
def test_vor_der_karte_gesagt_gilt_es_nicht_ihr(d, wie):
    """Langsam erkannt: Er wollte ihn weghaben und wusste von keiner Karte. Sie bleibt, wo er arbeitet, läuft aber nicht von selbst ab, und er geht danach."""
    an_der_karte(d, wie)
    d._sentence_end_now = d.approval_card.since - 1
    d._handle_sentence("Morph, geh weg", wie == "wartet")
    time.sleep(.15)
    assert d.approval_card.open and not d.approval_card.counting and d.tools._away == (960, -1080) and liegt(d) == 0
    d.stop.set()
    fertig(d)
    assert liegt(d) == 960


def test_mitten_im_interview_geht_er_weg_und_fragt_weiter(d, monkeypatch):
    """Es ist keine Antwort an den Interviewer."""
    import threading

    from morph.tasks import practice_talk as iv
    monkeypatch.setattr(iv, "QUIET_S", {"gespraech": 0.15, "abfragen": 0.1})
    monkeypatch.setattr(iv, "QUIET_KEY_S", 0.05)
    d.ear.spoken_over, d.ear.recognising_key, d.ear.talking, d.ear.running_sentence, d.ear.began_at = [], threading.Event(), lambda: False, lambda without_own=False: None, {}
    g = d.tools.conversation
    g.talking = d._still_answering
    d.claude.antworten = [at.antwort(at.ruf("gespraech", satz="Warum möchten Sie bei uns arbeiten?")), at.antwort(at.ruf("gespraech", satz="Und warum?"))]
    d.take_sentence("Spiel den Interviewer für mein Gespräch bei der Bank", True)
    ende = time.monotonic() + 5
    while not g.is_waiting and time.monotonic() < ende:
        time.sleep(.01)
    d.take_sentence("Geh weg", True)
    time.sleep(.4)
    assert g.is_waiting and d.tools._away is not None and "Geh weg" not in d.claude.zurueck
    d.stop.set()
    fertig(d)


def test_wird_sein_bildschirm_abgesteckt_kommt_er_zurueck(d):
    sagen(d, "Geh weg")
    d.eyes.schirme = [UNTEN]
    d.hands.monitore_liste = d.hands.monitore_liste[:1]
    sagen(d, "Öffne den Bericht")
    assert liegt(d) == 0 and d.tools._away is None


def test_aus_der_ecke_gezogen_ist_er_zurueck(d, monkeypatch, tmp_path):
    """Mit der Maus geholt wie gerufen. Auf einen anderen Bildschirm geschickt, bleibt er dort, auch wenn man ihn dort verschiebt."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    sagen(d, "Geh auf den anderen Bildschirm")
    d.controls._placed({"wo": [.3, .4]})
    assert d.tools._away is not None and liegt(d) == 960
    sagen(d, "Mach dich klein")
    assert d.tools._is_small
    d.controls._placed({"wo": [.5, .5]})
    assert d.tools._away is None and not d.tools._is_small and {"art": "abseits", "an": False} in d.stage.post


def test_die_seite_kennt_den_platz_am_rand():
    """Auch eine neu gestartete Bühne weiss, dass er weggeschickt ist."""
    from morph.overlay import stage
    seite = (configuration.ROOT / "morph" / "web" / "buehne.js").read_text(encoding="utf-8")
    assert stage.REMEMBERED["abseits"] == "an" and re.search(r"^  abseits: message => ", seite, re.M)
