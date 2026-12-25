"""des Nutzers Liste aus dem Test mit einem Kollegen (23.12.2026), der Teil mit den Bildschirmen: Sie heissen, wie sie wirklich stehen ("der rechte" stand oben), "Get off my monitor" gilt, bis
man ihn ruft, und ein Auftrag bleibt auf dem Bildschirm, auf dem er begann."""
import re
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import einstellungen, konfig, leitung, schirme, texte
from dirigent.ordnen import nachbar, schirm_namen, schirm_wort
from dirigent.pfoertner import Lage
from dirigent.weiche import verstehe
from test_alltag import bau as buero  # noqa: F401
from test_alltag import blasen, fertig, sagen
from test_schirme import HAUPT, LINKS, MAUS_HAUPT, MAUS_LINKS, TABELLE, Augen, auftrag, bau, liegt, orte, zeichne

B, H = 1920, 1080


def stehen(*ecken, gross=(B, H)):
    return [{"bereich": (l, o, l + (r[0] if r else gross[0]), o + (r[1] if r else gross[1]))} for l, o, *r in ecken]


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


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
    assert schirm_namen(monitore) == namen and len(set(namen)) == len(namen)
    for sprache in ("de", "en"):
        texte.setze(sprache)
        assert all(schirme.auf(n) for n in namen if n)  # und jeder lässt sich aussprechen
    if len(monitore) > 1:
        assert all(schirm_wort(monitore, n, (0, 0)) == i for i, n in enumerate(namen))


@pytest.mark.parametrize("ecken, wort, soll", [([(i * B, 0) for i in range(4)], "links", 0), ([(i * B, 0) for i in range(4)], "rechts", 3), ([(0, i * H) for i in range(4)], "oben", 0)])
def test_bei_vieren_in_einer_reihe_ist_der_linke_der_linke(ecken, wort, soll):
    """Die mittleren heissen "2. von links" und "3. von links". Stand die Maus auf einem davon, galt er als der linke."""
    for l, o in ecken:
        assert schirm_wort(stehen(*ecken), wort, (l + 900, o + 500)) == soll


def test_jeder_name_ist_eindeutig_egal_wie_sie_stehen():
    import random
    zufall = random.Random(7)
    for _ in range(400):
        spalten, zeilen = zufall.randint(1, 4), zufall.randint(1, 3)
        plaetze = zufall.sample([(s, z) for s in range(spalten) for z in range(zeilen)], k=zufall.randint(1, spalten * zeilen))
        m = stehen(*[(s * B + zufall.randint(-150, 150), z * H + zufall.randint(-90, 90)) for s, z in plaetze])
        namen = schirm_namen(m)
        assert len(set(namen)) == len(m), (plaetze, namen)
        assert all(schirme.auf(n) for n in namen if n)


UEBEREINANDER = stehen((0, 0), (960, -1080))


@pytest.mark.parametrize("wort, soll", [("oberen", 1), ("top", 1), ("unteren", 0), ("bottom", 0), ("rechten", 1), ("left", 0), ("mittleren", None), ("linken oberen", None)])
def test_wer_ihn_anders_nennt_wird_verstanden_wenn_es_klar_ist(wort, soll):
    """Der obere ragt deutlich nach rechts: Dann meint "der rechte" ihn."""
    assert schirm_wort(UEBEREINANDER, wort, (0, 0)) == soll


def test_stehen_sie_genau_uebereinander_gibt_es_keinen_rechten():
    genau = stehen((0, 0), (0, -1080))
    assert schirm_wort(genau, "rechten", (0, 0)) is None and schirm_wort(genau, "oberen", (0, 0)) == 1
    assert schirm_wort(stehen((0, 0, 3440, 1440), (-1680, 0, 1680, 1050)), "oberen", (0, 0)) is None  # gleich hoch am oberen Rand: Keiner ist der obere


def test_nachbarn():
    viereck = stehen((0, 0), (1920, 0), (0, -1080), (1920, -1080))
    assert [nachbar(viereck, 0, s) for s in ("links", "rechts", "oben", "unten")] == [None, 1, 2, None]


@pytest.mark.parametrize("satz, art, teile", [
    ("Arbeite auf dem oberen Bildschirm", "arbeitsschirm", ("oben",)), ("Work on the top screen", "arbeitsschirm", ("oben",)), ("Work on the bottom left monitor", "arbeitsschirm", ("links unten",)),
    ("Arbeite auf dem Bildschirm rechts oben", "arbeitsschirm", ("rechts oben",)), ("Tafel auf den oberen Bildschirm", "tafel", ("schirm", "oberen")), ("Move the board to the lower screen", "tafel", ("schirm", "unteren")),
    ("Schieb Brave auf den oberen Bildschirm", "schieben", ("brave", "oberen")), ("Zeig es oben", "tafel", ("es", "oben")), ("Kachle alle Fenster auf dem unteren Bildschirm", "ordnen", ("raster", "unteren")),
    ("Tile all windows on the top screen", "ordnen", ("raster", "top"))])
def test_man_kann_sie_so_nennen(satz, art, teile):
    b = verstehe(satz, lambda n: n == "brave")
    assert (b.art, b.teile) == (art, teile)


def test_auch_beim_zeichnen():
    assert schirme.schirm_wunsch("Zeichne mir ein Triebwerk auf dem oberen Bildschirm") == "oberen" and schirme.schirm_wunsch("Draw me a cell on the top screen") == "oberen"


OBEN = (960, -1080, B, H)
UNTEN = (0, 0, B, H)


def test_claude_erfaehrt_wie_sie_stehen():
    w = bau((UNTEN, OBEN))
    auftrag(w, "Öffne Paint", (500, 500))
    text = w.arbeitsschirm_text()
    assert "0 unten (Hauptbildschirm), 1 oben" in text and "Sie arbeiten auf 0 unten" in text and "rechts" not in text
    assert bau((UNTEN,)).arbeitsschirm_text() == ""  # bei nur einem kein Wort davon


def test_arbeite_auf_dem_rechten_nennt_ihn_beim_richtigen_namen(buero):  # noqa: F811
    d = buero()
    d.haende.monitore_liste = [m | {"arbeit": m["bereich"]} for m in UEBEREINANDER]
    d.augen = d.werkzeuge.augen
    sagen(d, "Arbeite auf dem rechten Bildschirm")
    assert d.mund.gesagt[-1] == "Ab jetzt arbeite ich auf dem oberen Bildschirm." and konfig.arbeitsschirm(d.k) == "oben"
    d.haende.monitore_liste = [m | {"arbeit": m["bereich"]} for m in stehen((0, 0), (0, -1080))]
    d.werkzeuge.augen.alle = lambda: [(0, 0, B, H), (0, -1080, B, H)]
    sagen(d, "Arbeite auf dem linken Bildschirm")
    assert d.mund.gesagt[-1] == "So einen gibt es hier nicht. Ihre Bildschirme stehen oben und unten." and konfig.arbeitsschirm(d.k) == "oben"
    texte.setze("en")
    sagen(d, "Work on the left screen")
    assert d.mund.gesagt[-1] == "There is no such screen here. Yours are top and bottom."


def test_die_einstellungen_bieten_nur_an_was_da_steht():
    def wahl(namen):
        return [w.name[1] for w in einstellungen.NACH_ID["augen.bildschirm"].werte if einstellungen.hier_wahr(w.wert, namen)]
    assert wahl(["unten", "oben"]) == ["Where the mouse is", "Top screen", "Bottom screen", "Main screen"]
    assert wahl(["rechts", "links"]) == ["Where the mouse is", "Left screen", "Right screen", "Main screen"] and len(wahl(None)) == 7
    assert leitung.schirme_hier(lambda: UEBEREINANDER) == ["unten", "oben"] and leitung.schirme_hier(lambda: 1 / 0) is None


# -- Er bleibt, wo er begann -------------------------------------------------------------------------------------------------------------------
class Zwei(Augen):
    """Wie augen.Augen: Vor jedem Auftrag fragt er, ob er noch bleibt."""
    bleibt = staticmethod(lambda: None)

    def zeiger_schirm(self): return self.bei(*self.maus)

    def folge_dem_zeiger(self):
        ecke = self.bleibt()
        self.nummer = next((i for i, s in enumerate(self.schirme) if tuple(s[:2]) == ecke), None) if ecke is not None else self.zeiger_schirm()


class Hand(at.Haende):
    """Fenster haben einen Platz, und Morph bewegt die Maus wirklich."""
    def __init__(self, augen, monitore):
        super().__init__()
        self.augen, self.monitore_liste, self.offen, self.vorn_h, self.neu = augen, [m | {"arbeit": m["bereich"]} for m in monitore], [], None, {}

    def fenster(self): return self.offen
    def vorn_merken(self): return self.vorn_h
    def vorn_mitte(self): return next(((f.links + f.rechts) / 2, (f.oben + f.unten) / 2) for f in self.offen if f.hwnd == self.vorn_h)
    def lage_vorn(self): return next((Lage(f.prozess, f.titel) for f in self.offen if f.hwnd == self.vorn_h), Lage("explorer.exe", "Desktop"))
    def finde_fenster(self, t): return next((f for f in self.offen if t.lower() in (f.titel + f.prozess).lower()), None)

    def platziere(self, f, platz):
        self.vorn_h = f.hwnd
        super().platziere(f, platz)

    def oeffne(self, name):
        if name in self.neu:  # Windows öffnet es, wo es zuletzt war
            self.offen.insert(0, self.neu.pop(name))
        self.vorn_h = self.finde_fenster(name).hwnd
        return True, f"{name} offen"

    def auf_schirm(self, f, arbeit):
        f.links, f.oben, f.rechts, f.unten = arbeit[0] + 10, arbeit[1] + 10, arbeit[0] + 800, arbeit[1] + 600
        self.tat.append(("auf_schirm", f.titel, arbeit[:2]))
        return True

    def klick(self, x, y, art, tasten):
        self.maus = (x, y)
        super().klick(x, y, art, tasten)


def fenster(name, ecke, hwnd):
    return N(prozess=f"{name}.exe", titel=name.capitalize(), hwnd=hwnd, klein=False, links=ecke[0] + 100, oben=ecke[1] + 100, rechts=ecke[0] + 900, unten=ecke[1] + 700)


@pytest.fixture
def zwei():
    from dirigent.protokoll import Protokoll
    from dirigent.werkzeuge import Werkzeuge
    a = Zwei((UNTEN, OBEN))
    w = Werkzeuge(Hand(a, UEBEREINANDER), a, at.Buehne(), at.Mund(), at.Freigabe(True), konfig.lies().regeln, Protokoll(None), at.stoppknopf())
    a.bleibt = w.bleibt_auf
    return w


def beginne(w, satz="Öffne Spotify", maus=(500, 500)):
    auftrag(w, satz, maus)


def test_ein_neues_programm_kommt_zu_ihm_statt_er_zu_ihm(zwei):
    """Vorher nahm er mitten im Auftrag den Bildschirm, auf dem Windows das Fenster zufällig öffnete: Der Nutzer sah nicht mehr, was geschah."""
    zwei.haende.neu["spotify"] = fenster("spotify", OBEN, 7)
    beginne(zwei)
    e = zwei.runde([at.ruf("oeffne", name="spotify")])[0]
    assert ("auf_schirm", "Spotify", (0, 0)) in zwei.haende.taten() and liegt(zwei) == 0 and zwei.abbild.oben == 0
    assert "auf diesen Bildschirm geholt" in str(e["content"]) and zwei.mund.gesagt == []


def test_was_dort_schon_offen_ist_holt_ihn_dorthin_und_er_sagt_es_einmal(zwei):
    zwei.haende.offen = [fenster("spotify", OBEN, 7), fenster("editor", OBEN, 8)]
    beginne(zwei)
    zwei.runde([at.ruf("fenster", titel="spotify", platz="vorn")])
    zwei.runde([at.ruf("fenster", titel="editor", platz="vorn")])
    zwei.runde([at.ruf("left_click", True, coordinate=[50, 50])])
    assert zwei.mund.gesagt == ["Das ist auf dem oberen Bildschirm offen, ich mache dort weiter."] and liegt(zwei) == 960
    assert not any(t[0] == "auf_schirm" for t in zwei.haende.taten())  # das Fenster des Nutzers bleibt, wo es ist


def test_auf_englisch_heisst_er_top(zwei):
    texte.setze("en")
    zwei.haende.offen = [fenster("spotify", OBEN, 7)]
    beginne(zwei)
    zwei.runde([at.ruf("fenster", titel="spotify", platz="vorn")])
    assert zwei.mund.gesagt == ["That's open on the top screen, so I'll continue there."]


def test_sieht_claude_sich_den_anderen_nur_an_bleibt_die_figur(zwei):
    beginne(zwei)
    zwei.buehne.post.clear()
    zwei.runde([at.ruf("bildschirm", nummer=1)])
    assert not [p for p in zwei.buehne.post if p["art"] == "schirm"] and zwei.mund.gesagt == []
    zeichne(zwei, {"form": "tafel", "text": "Teile"}, TABELLE)  # und eine neue Tafel steht, wo er arbeitet
    assert orte(zwei) == {(0, 0)}


def test_eine_seite_oeffnet_er_hier_auch_wenn_der_browser_dort_ist(zwei):
    h = zwei.haende
    h.offen = [fenster("chrome", OBEN, 7)]
    h.vorn_h, auf = 7, []

    def oeffnen(f, url, neu):
        auf.append(neu)
        h.offen.insert(0, fenster("chrome", OBEN, 9))
        h.vorn_h = 9
        return True
    h.browser_oeffnen = oeffnen
    beginne(zwei, "Öffne Wikipedia")
    zwei.uhr = iter([i / 4 for i in range(400)]).__next__
    zwei.schlafe = lambda s: None
    zwei.runde([at.ruf("webseite", url="https://www.wikipedia.org/")])
    assert auf == [True] and ("auf_schirm", "Chrome", (0, 0)) in h.taten() and liegt(zwei) == 0


def test_gleich_danach_bleibt_er_dort(zwei):
    """Morphs eigener Klick oder ein Blick des Nutzers auf den anderen Bildschirm nimmt ihn nicht mit."""
    beginne(zwei)
    zwei.runde([at.ruf("left_click", True, coordinate=[50, 50])])
    zwei.auftrag_zu_ende()
    beginne(zwei, "Und jetzt auf Speichern", maus=(1500, -500))
    assert zwei.abbild.oben == 0 and liegt(zwei) == 0


def test_steht_die_maus_noch_wo_er_sie_liess_sagt_sie_nichts(zwei):
    zwei.haende.offen = [fenster("spotify", OBEN, 7)]
    beginne(zwei)
    zwei.runde([at.ruf("left_click", True, coordinate=[50, 50])])
    zwei.auftrag_zu_ende()
    zwei._letzter_ort = (zwei._letzter_ort[0], time.monotonic() - 900, (50, 50))  # eine Viertelstunde später
    zwei.haende.maus = (51, 49)
    assert zwei.bleibt_auf() == (0, 0)
    zwei.haende.maus = (1500, -500)  # der Nutzer hat sie bewegt
    assert zwei.bleibt_auf() is None


@pytest.mark.parametrize("satz, oben", [("Was ist das hier?", -1080), ("What is this?", -1080), ("Mach das nochmals grösser", 0)])
def test_zeigt_er_gleich_danach_auf_etwas_gilt_doch_die_maus(zwei, satz, oben):
    beginne(zwei)
    zwei.auftrag_zu_ende()
    beginne(zwei, satz, maus=(1500, -500))
    assert zwei.abbild.oben == oben


def test_nennt_er_selbst_einen_gilt_der(zwei):
    beginne(zwei)
    zwei.auftrag_zu_ende()
    beginne(zwei, "Zeichne mir eine Zelle auf dem oberen Bildschirm")
    assert zwei.abbild.oben == -1080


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
    b = verstehe(satz, lambda n: n == "chrome", ("morph",))
    assert (b.teile[0] if b.art == "abseits" else "") == soll


@pytest.fixture
def d(buero, zwei):  # noqa: F811
    d = buero()
    d.augen, d.haende, d.hand, d.werkzeuge.haende, d.werkzeuge.augen = zwei.augen, zwei.haende, zwei.haende, zwei.haende, zwei.augen
    d.werkzeuge.im_auftrag, d.werkzeuge.sag_schirm, d.augen.bleibt = d.beschaeftigt, d._sprich, d.werkzeuge.bleibt_auf
    d.schirm_melden = lambda: type(d).schirm_melden(d)
    d.schirm_melden()
    return d


def maus(d, x, y):
    d.haende.maus = d.augen.maus = (x, y)


def test_weg_heisst_weg_und_die_maus_holt_ihn_nicht_zurueck(d):
    assert liegt(d) == 0
    sagen(d, "Get off my monitor")
    assert liegt(d) == 960 and d.mund.gesagt == [] and d.claude.auftraege == []  # wortlos, sofort, ohne Claude
    for satz in ("Öffne den Bericht", "Schreib das fertig"):
        sagen(d, satz)
        assert liegt(d) == 960 and d.werkzeuge.abbild.oben == 0  # gearbeitet wird, wo die Maus ist
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Klick da drauf")
    assert ("left_click", 50, 50, "") in d.haende.taten() and liegt(d) == 960


def test_bis_man_ihn_ruft(d):
    for ruf, taste in (("Komm zurück", True), ("Morph", False), ("Morph", True), ("Hey Morph", True)):  # mit ausgeschaltetem Mikrofon ist die Taste der einzige Weg
        sagen(d, "Geh weg")
        assert liegt(d) == 960
        sagen(d, ruf, taste=taste)
        assert liegt(d) == 0 and d.werkzeuge._fort is None and d.claude.auftraege == []


def test_nach_dem_naechsten_satz_hoert_er_nicht_mehr_nach(d):
    """Gerufen hört er acht Sekunden ohne Namen zu, aber nur auf einen Satz, auch wenn der mit der Taste kommt."""
    for taste in (False, True):
        sagen(d, "Morph", taste=False)
        assert d._wach_bis > time.monotonic()
        sagen(d, "Öffne den Bericht", taste=taste)
        assert d._wach_bis == 0


def test_nur_sein_name_ist_kein_auftrag_ausser_er_fragte_danach(d):
    d.ohr.zuhoeren.set()
    sagen(d, "Morph")
    assert d.claude.auftraege == [] and d._wach_bis > time.monotonic() and d.figur.wach_bis > d.figur.uhr()
    d.k["ohr"]["immer_zuhoeren"], d._wach_bis = False, 0
    d.ohr.zuhoeren.clear()
    sagen(d, "Morph")
    assert d.claude.auftraege == [] and d._wach_bis == 0 and blasen(d).endswith("Bereit")  # ohne Taste hört er gerade nichts: Das behauptet er auch nicht
    sagen(d, "Geh weg", "Hallo Morph")
    assert d.claude.auftraege == ["Hallo Morph"] and d.werkzeuge._fort is None
    d.claude.antworten = [at.antwort(at.text("Wie heisst der Butler von Tony Stark?"))]
    sagen(d, "Stell mir eine Quizfrage", "Morph")
    assert d.claude.auftraege[-1] == "Morph"


def test_oder_anderswohin_schickt(d):
    sagen(d, "Go to the top screen")
    maus(d, 1500, -500)
    sagen(d, "Öffne den Bericht")
    assert liegt(d) == 960
    sagen(d, "Geh auf den unteren Bildschirm", "Öffne den Bericht")
    assert liegt(d) == 0 and d.werkzeuge.abbild.oben == -1080
    sagen(d, "Folge der Maus")
    assert liegt(d) == 960 and d.werkzeuge._fort is None
    sagen(d, "Geh auf den linken Bildschirm")
    assert liegt(d) == 0  # der untere ragt nach links: Es ist klar, welcher gemeint ist


def test_muss_er_etwas_zeigen_kommt_er_kurz_und_geht_wieder(d):
    sagen(d, "Geh weg")
    d.claude.antworten = [at.antwort(at.ruf("zeige", x=40, y=40, text="Hier"))]
    sagen(d, "Wo ist der Knopf zum Speichern")
    assert liegt(d) == 0 and d.werkzeuge._fort == (960, -1080)
    d.werkzeuge._war = None
    d.werkzeuge.wieder_weg()
    assert liegt(d) == 960


def test_eine_karte_kommt_dorthin_wo_er_arbeitet_und_dann_geht_er_wieder(d):
    """Auf dem anderen Bildschirm sähe der Nutzer sie vielleicht nicht, und ein Countdown liefe unbemerkt ab."""
    sagen(d, "Geh weg")
    wo, frage = [], d.freigabe.frage
    d.freigabe.frage = lambda *a, **kw: (wo.append(liegt(d)), True)[1]
    d.haende.lage_bei = lambda x, y: Lage("chrome.exe", "Gmail", "Senden", "button")
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50]))]
    sagen(d, "Mach das fertig")
    assert wo == [0] and liegt(d) == 960 and frage is not None


def test_eine_tafel_steht_dann_dort_wo_er_ist(d):
    sagen(d, "Geh weg")
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "tafel", "text": "Teile"}, TABELLE]))]
    sagen(d, "Zeichne mir die Teile auf")
    assert orte(d.werkzeuge) == {(960, -1080)} and liegt(d) == 960


def test_steht_eine_tafel_da_nimmt_er_sie_mit(d):
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "tafel", "text": "Teile"}, TABELLE]))]
    sagen(d, "Zeichne mir die Teile auf")
    assert orte(d.werkzeuge) == {(0, 0)}
    sagen(d, "Geh auf den anderen Bildschirm")
    assert orte(d.werkzeuge) == {(960, -1080)} and liegt(d) == 960


def test_von_beiden_verjagt_geht_er_klein_an_den_rand(d):
    sagen(d, "Geh weg", "Geh weg")
    assert liegt(d) == 960 and d.buehne.post[-1] != {} and [p for p in d.buehne.post if p["art"] == "abseits"][-1]["wie"] == "weg" and d.werkzeuge._klein
    sagen(d, "Komm her")
    assert {"art": "abseits", "an": False} in d.buehne.post and liegt(d) == 0


def test_mit_nur_einem_bildschirm_macht_er_sich_klein_und_still(d):
    d.augen.schirme = [UNTEN]
    d.haende.monitore_liste = d.haende.monitore_liste[:1]
    d.mund.spricht.set()
    sagen(d, "Verpiss dich vom Monitor")
    assert [p for p in d.buehne.post if p["art"] == "abseits"] == [{"art": "abseits", "an": True, "wie": "weg", "kanten": {"0,0": ["links", "rechts"]}}] and not d.mund.spricht.is_set() and d.mund.gesagt == []
    sagen(d, "Öffne den Bericht")
    assert d.werkzeuge._klein  # bleibt klein, auch beim Arbeiten
    d.buehne.post.clear()
    sagen(d, "Geh auf den anderen Bildschirm")
    assert "Sie haben nur diesen einen Bildschirm." in blasen(d) and {"art": "abseits", "an": True, "wie": "klein"} in d.buehne.post


def test_mitten_in_der_arbeit_geht_er_weg_und_arbeitet_weiter(d):
    import threading
    d.claude.warte = threading.Event()
    d.satz("Räum meine Mails auf", True)
    ende = time.monotonic() + 3
    while not d.claude.auftraege and time.monotonic() < ende:
        time.sleep(.01)
    d.satz("Get off my monitor", True)
    assert liegt(d) == 960 and not d.stopp.is_set() and d.beschaeftigt() and not d.alltag.vorgemerkt
    d.claude.warte.set()


def test_ein_video_schickt_ihn_nicht_weg(d):
    d.k["ohr"]["modus"] = "immer"
    d.satz("Go away", False)
    assert liegt(d) == 0 and d.werkzeuge._fort is None


def an_der_karte(d, wie="wartet"):
    """Ein Auftrag, der abschicken will, und die Karte dazu steht da. wie "zaehlt": Sie läuft von selbst ab."""
    d.haende.lage_bei = lambda x, y: Lage("chrome.exe", "Gmail", "Senden", "button")
    d.freigabe.warten_s = d.freigabe.countdown_s = 3.0
    if wie == "zaehlt":
        d.werkzeuge._wie_fragen = lambda *a, **kw: ("countdown", 3.0)
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50])), at.antwort(at.text("Gut."))]
    d.satz("Mach das fertig", True)
    ende = time.monotonic() + 3
    while not (d.freigabe.offen and d.freigabe.zaehlt is (wie == "zaehlt")) and time.monotonic() < ende:
        time.sleep(.01)
    assert d.freigabe.offen and d.freigabe.zaehlt is (wie == "zaehlt") and liegt(d) == 0


@pytest.mark.parametrize("satz, taste, wie", [("Geh weg", True, "wartet"), ("Morph, geh weg", False, "wartet"), ("Get off my monitor", True, "wartet"), ("Morph, geh weg", False, "zaehlt")])
def test_steht_eine_karte_im_weg_heisst_geh_weg_nein_und_dann_geht_er(d, satz, taste, wie):
    """Der Satz käme sonst als Änderungswunsch zum Entwurf bei Claude an, und die Figur bliebe."""
    an_der_karte(d, wie)
    d.satz(satz, taste)
    fertig(d)
    assert not d.freigabe.offen and not [t for t in d.haende.taten() if t[0] == "left_click"] and liegt(d) == 960
    assert "Nicht nochmals versuchen" in d.claude.zurueck and not re.search("geh weg|get off", d.claude.zurueck, re.I)


def test_das_zimmer_verwirft_keine_karte(d):
    an_der_karte(d)
    d.satz("Geh weg", False)
    time.sleep(.1)
    assert d.freigabe.offen and d.werkzeuge._fort is None
    d.stopp.set()
    fertig(d)


@pytest.mark.parametrize("wie", ["wartet", "zaehlt"])
def test_vor_der_karte_gesagt_gilt_es_nicht_ihr(d, wie):
    """Langsam erkannt: Er wollte ihn weghaben und wusste von keiner Karte. Sie bleibt, wo er arbeitet, läuft aber nicht von selbst ab, und er geht danach."""
    an_der_karte(d, wie)
    d._satzende_jetzt = d.freigabe.seit - 1
    d._satz("Morph, geh weg", wie == "wartet")
    time.sleep(.15)
    assert d.freigabe.offen and not d.freigabe.zaehlt and d.werkzeuge._fort == (960, -1080) and liegt(d) == 0
    d.stopp.set()
    fertig(d)
    assert liegt(d) == 960


def test_mitten_im_interview_geht_er_weg_und_fragt_weiter(d, monkeypatch):
    """Es ist keine Antwort an den Interviewer."""
    import threading

    from dirigent import interview as iv
    monkeypatch.setattr(iv, "RUHE", {"gespraech": 0.15, "abfragen": 0.1})
    monkeypatch.setattr(iv, "RUHE_TASTE_S", 0.05)
    d.ohr.ins_wort, d.ohr.erkennt_taste, d.ohr.redet, d.ohr.satz_laeuft, d.ohr.begonnen = [], threading.Event(), lambda: False, lambda fremd=False: None, {}
    g = d.werkzeuge.gespraech
    g.redet = d._antwortet_noch
    d.claude.antworten = [at.antwort(at.ruf("gespraech", satz="Warum möchten Sie bei uns arbeiten?")), at.antwort(at.ruf("gespraech", satz="Und warum?"))]
    d.satz("Spiel den Interviewer für mein Gespräch bei der Bank", True)
    ende = time.monotonic() + 5
    while not g.wartet and time.monotonic() < ende:
        time.sleep(.01)
    d.satz("Geh weg", True)
    time.sleep(.4)
    assert g.wartet and d.werkzeuge._fort is not None and "Geh weg" not in d.claude.zurueck
    d.stopp.set()
    fertig(d)


def test_wird_sein_bildschirm_abgesteckt_kommt_er_zurueck(d):
    sagen(d, "Geh weg")
    d.augen.schirme = [UNTEN]
    d.haende.monitore_liste = d.haende.monitore_liste[:1]
    sagen(d, "Öffne den Bericht")
    assert liegt(d) == 0 and d.werkzeuge._fort is None


def test_aus_der_ecke_gezogen_ist_er_zurueck(d, monkeypatch, tmp_path):
    """Mit der Maus geholt wie gerufen. Auf einen anderen Bildschirm geschickt, bleibt er dort, auch wenn man ihn dort verschiebt."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    sagen(d, "Geh auf den anderen Bildschirm")
    d.bedienung._platz({"wo": [.3, .4]})
    assert d.werkzeuge._fort is not None and liegt(d) == 960
    sagen(d, "Mach dich klein")
    assert d.werkzeuge._klein
    d.bedienung._platz({"wo": [.5, .5]})
    assert d.werkzeuge._fort is None and not d.werkzeuge._klein and {"art": "abseits", "an": False} in d.buehne.post


def test_die_seite_kennt_den_platz_am_rand():
    """Auch eine neu gestartete Bühne weiss, dass er weggeschickt ist."""
    from dirigent import buehne
    seite = (konfig.WURZEL / "dirigent" / "web" / "buehne.js").read_text(encoding="utf-8")
    assert buehne.MERKT["abseits"] == "an" and re.search(r"^  abseits: d => ", seite, re.M)
