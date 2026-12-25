"""Zwei Bildschirme: Eine Tafel steht auf genau einem, eine Rückfrage bleibt an ihr, und zieht die Bühne um, ist am alten Ort nichts mehr."""
import json
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import buehne, haften, konfig, schirme, texte
from dirigent.koordinaten import Abbild
from dirigent.pfoertner import Lage
from dirigent.protokoll import Protokoll
from dirigent.weiche import nur_mit_taste, verstehe
from dirigent.werkzeuge import Werkzeuge, rahmen
from test_ausschnitt import BEREIT, SCHIRM_DA, buehnenfenster

HAUPT, LINKS = (0, 0, 3440, 1440), (-1680, 0, 1680, 1050)  # wie beim Nutzer
MAUS_HAUPT, MAUS_LINKS = (500, 500), (-900, 500)
TABELLE = {"form": "tabelle", "text": "Teile", "name": "teile", "zeilen": [["Teil", "Aufgabe"], ["Turbine", "treibt an"], ["Kompressor", "verdichtet"]]}
MODELL = {"form": "modell", "text": "Triebwerk", "teile": [{"art": "zylinder", "punkte": [[-3, 0, 0], [3, 0, 0]], "r": 1.6, "text": "Gehäuse"}, {"art": "kugel", "punkte": [[2, 0, 0]], "r": 0.8, "text": "Kern"}]}
R = konfig.lies().regeln


class Augen(at.Augen):
    """Wie augen.Augen: Die Bildschirme haben eine Lage, und die Maus steht auf einem davon."""
    maus = MAUS_HAUPT

    def __init__(self, orte=(HAUPT, LINKS)):
        super().__init__(orte)
        self.nummer, self.mit = 0, []

    def alle(self): return list(self.schirme)
    def bei(self, x, y): return next(i for i, (l, o, b, h) in enumerate(self.schirme) if l <= x < l + b and o <= y < o + h)
    def folge_dem_zeiger(self): self.nummer = self.bei(*self.maus)
    def schirm(self, nr=None): return self.schirme[self.nummer if nr is None else nr]

    def bild(self, nr=None):
        self.nummer = self.nummer if nr is None else nr
        self.bilder += 1
        return b"\xff\xd8bild", Abbild.von(*self.schirme[self.nummer])

    def wechsel_zu(self, x, y):
        alt, self.nummer = self.nummer, self.bei(x, y)
        return alt != self.nummer

    def mit_buehne(self, a, nrn=None, bereich=None, ansehen=False):
        self.mit.append((a.links, nrn))
        return b"FOTO", (640, 400), False


class Buehne(at.Buehne):
    def lebt(self): return True
    def frage(self, b, frist): self.post.append(b); return {"ok": True}


def bau(orte=(HAUPT, LINKS)):
    return Werkzeuge(at.Haende(), Augen(orte), Buehne(), at.Mund(), at.Freigabe(True), R, Protokoll(None), at.stoppknopf())


def auftrag(w, satz, maus):
    """Der Anfang jedes Auftrags, wie Dirigent.auftrag."""
    from dirigent.__main__ import Dirigent
    d = object.__new__(Dirigent)
    d.werkzeuge, d.augen, d.buehne = w, w.augen, w.buehne
    w.augen.maus = w.haende.maus = maus
    w.wische_fluechtige(satz)
    d.schirm_melden()
    w.neues_bild()


def zeichne(w, *formen, **mehr):
    e = w.runde([at.ruf("zeichne", formen=list(formen), **mehr)])[0]
    assert "is_error" not in e, e
    return e["content"] if isinstance(e["content"], str) else e["content"][0]["text"]


def orte(w): return {f["schirm"] for _, _, f in w.zeichnungen}
def liegt(w): return [p["links"] for p in w.buehne.post if p["art"] == "schirm"][-1]
def formen(w): return [f for p in w.buehne.post if p["art"] == "zeichne" for f in p["formen"]]


@pytest.fixture
def w():
    """Links steht eine Tafel, und die Maus ist inzwischen auf dem Hauptbildschirm."""
    w = bau()
    auftrag(w, "Zeichne mir ein Triebwerk", MAUS_LINKS)
    zeichne(w, {"form": "tafel", "text": "Triebwerk"}, TABELLE)
    assert orte(w) == {(-1680, 0)} and liegt(w) == -1680
    w.buehne.post.clear()
    return w


# -- Punkt 4: Tafel auf dem falschen Bildschirm ----------------------------------------------------------------------------------------------
def test_eine_rueckfrage_bleibt_an_der_tafel_auch_wenn_die_maus_woanders_ist(w):
    auftrag(w, "Und was macht die Turbine genau?", MAUS_HAUPT)
    assert liegt(w) == -1680 and w.abbild.links == 0  # die Bühne bleibt, und Claude sieht den Bildschirm, auf dem er arbeitet
    assert "auf dem anderen Bildschirm" in w.zeichnungen_text()
    e = w.runde([at.ruf("erklaere", titel="Triebwerk", frage="Klar?", schritte=[{"satz": "Sie treibt den Kompressor an.", "hebe": [{"name": "teile", "hervor": ["z2"]}]},
                                                                                {"satz": "So rechnet man.", "formen": [{"form": "formel", "text": "P = M"}]}])])[0]
    assert "is_error" not in e
    assert orte(w) == {(-1680, 0)} and {p["art"] for p in w.buehne.post if p["art"] == "wischen"} == set() and liegt(w) == -1680
    formel = next(f for f in formen(w) if f["form"] == "formel")
    assert -1680 <= formel["x"] < formel["x2"] <= 0 and sum(f["form"] == "tabelle" for _, _, f in w.zeichnungen) == 1


@pytest.mark.parametrize("satz, bleibt", [
    ("Und warum?", True), ("Mach den Kasten rot", True), ("Erklär das genauer", True), ("Wie dreht sich die Turbine, wenn ich mit meinem Fenster hier Gas gebe?", True), ("Kopier mir die Tafel", True), ("Zeichne dazu noch einen Pfeil", True), ("Erklär das nochmals einfacher", True), ("Zeichne noch ein Beispiel", True),
    ("Zeichne mir ein Modell vom Auge", False), ("Erklär mir die Mitose", False), ("Skizzier mir ein Diagramm zur Gärung", False),
    ("Warum ist mein Code hier falsch?", False), ("Was ist das hier?", False), ("Und was heisst diese Meldung in dem Fenster da vorne eigentlich?", False), ("Öffne Spotify", False), ("Zeichne mir eine Mitose", False)])
def test_wovon_redet_er(w, satz, bleibt):
    auftrag(w, satz, MAUS_HAUPT)
    assert (liegt(w) == -1680) is bleibt and w.abbild.links == 0
    zeichne(w, {"form": "liste", "eintraege": ["eins", "zwei"]})
    assert orte(w) == ({(-1680, 0)} if bleibt else {(0, 0)})  # in jedem Fall nur auf einem


def test_neues_kommt_dorthin_wo_er_arbeitet_und_das_alte_ist_weg(w):
    w.zeichnungen = [(s, d, {**f, "bleibt": True, "lektion": True}) for s, d, f in w.zeichnungen]  # eine Erklärung bleibt fünf Minuten stehen
    auftrag(w, "Zeichne mir eine Mitose", MAUS_HAUPT)
    zeichne(w, {"form": "tafel", "text": "Mitose"}, {"form": "liste", "eintraege": ["Prophase"]})
    assert orte(w) == {(0, 0)}
    assert {n for p in w.buehne.post if p["art"] == "wischen" for n in p.get("nrn", ())} == {"f1", "f2"}


def test_was_er_stehen_lassen_wollte_bleibt_wo_es_ist():
    w = bau()
    auftrag(w, "Zeichne", MAUS_LINKS)
    zeichne(w, {"form": "tafel", "text": "Einkauf"}, {"form": "liste", "eintraege": ["Brot"]}, bleiben=True)
    auftrag(w, "Zeichne mir eine Mitose", MAUS_HAUPT)
    zeichne(w, {"form": "tafel", "text": "Mitose"}, {"form": "liste", "eintraege": ["Prophase"]})
    assert orte(w) == {(-1680, 0), (0, 0)}


@pytest.mark.parametrize("satz, links", [("Zeichne mir eine Mitose auf dem linken Bildschirm", True), ("Erklär mir die Mitose auf dem anderen Bildschirm.", True), ("Kannst du mir auf dem linken Monitor eine Mitose zeichnen?", True),
                                         ("Explain mitosis on the left screen", True), ("Zeichne mir eine Mitose auf dem Main-Bildschirm", False), ("Zeig mir, was auf dem linken Bildschirm offen ist", False)])
def test_nennt_er_den_bildschirm_gilt_der_ohne_eine_runde_mehr(satz, links):
    w = bau()
    auftrag(w, satz, MAUS_HAUPT)
    assert liegt(w) == w.abbild.links == (-1680 if links else 0)
    assert ("Kein `bildschirm`" in w.zeichnungen_text()) is ("Zeig mir, was" not in satz)
    zeichne(w, {"form": "liste", "eintraege": ["Prophase"]})
    assert orte(w) == {(w.abbild.links, 0)}


# -- Punkt 5: dasselbe Modell auf beiden --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Und was ist im Triebwerk innen?", "Show me the engine cut open please, I want to see what is inside of it"])
def test_dasselbe_modell_steht_nie_auf_beiden(satz):
    w = bau()
    auftrag(w, "Zeichne mir ein Triebwerk", MAUS_LINKS)
    zeichne(w, MODELL)
    auftrag(w, satz, MAUS_HAUPT)
    text = zeichne(w, {"form": "modell", "text": "Triebwerk", "vorlage": "Triebwerk", "schnitt": "halb"})
    assert sum(f["form"] == "modell" for _, _, f in w.zeichnungen) == 1 and orte(w) == {(-1680, 0)}
    assert "am stehenden Modell geändert" in text and liegt(w) == -1680 and w.buehne.post[-1]["art"] != "zeichne"


def test_holt_er_es_her_ist_es_am_alten_ort_weg():
    w = bau()
    auftrag(w, "Zeichne mir ein Triebwerk", MAUS_LINKS)
    zeichne(w, MODELL, bleiben=True)
    auftrag(w, "Zeig mir das Triebwerk auf dem rechten Bildschirm", MAUS_LINKS)
    zeichne(w, {"form": "modell", "text": "Triebwerk", "vorlage": "Triebwerk"}, bleiben=True)
    assert orte(w) == {(0, 0)} and {"art": "wischen", "nrn": ["f1", "f2"]} in w.buehne.post


def test_unterbrochene_erklaerung_laesst_auch_nichts_doppelt_zurueck(w, monkeypatch):
    from dirigent.werkzeuge import Gestoppt
    w.zeichnungen = [(s, d, {**f, "bleibt": True, "lektion": True}) for s, d, f in w.zeichnungen]
    auftrag(w, "Erklär mir die Mitose", MAUS_HAUPT)

    def sprich(self, satz, mindestens): raise Gestoppt("Unterbrochen")
    monkeypatch.setattr(Werkzeuge, "_sprich_und_warte", sprich)
    with pytest.raises(Gestoppt):
        w.runde([at.ruf("erklaere", titel="Mitose", frage="Klar?", schritte=[{"satz": "Zuerst.", "formen": [{"form": "liste", "eintraege": ["Prophase"]}]}])])
    assert orte(w) == {(0, 0)}


# -- "Tafel auf den anderen Bildschirm" -----------------------------------------------------------------------------------------------------------
KENNT = lambda n: n in ("brave", "discord")  # noqa: E731


@pytest.mark.parametrize("satz, art, teile", [
    ("Tafel auf den anderen Bildschirm", "tafel", ("schirm", "anderen")), ("Schieb die Tafel auf den linken Bildschirm", "tafel", ("schirm", "linken")), ("Tafel auf den Hauptbildschirm", "tafel", ("schirm", "haupt")),
    ("Tafel auf den Main-Bildschirm.", "tafel", ("schirm", "haupt")), ("Tafel hierher", "tafel", ("schirm", "hier")), ("Kannst du das Modell auf den rechten Monitor schieben?", "tafel", ("schirm", "rechten")),
    ("Move the board to the other screen", "tafel", ("schirm", "anderen")), ("Zeig es links", "tafel", ("es", "links")), ("Zeig es bitte auf dem anderen Bildschirm", "tafel", ("es", "anderen")), ("Show it on the right", "tafel", ("es", "rechts")),
    ("Schieb Brave auf den linken Bildschirm", "schieben", ("brave", "linken")), ("Kannst du Discord auf den Main-Bildschirm schieben?", "schieben", ("discord", "haupt")), ("Move Brave to the left screen", "schieben", ("brave", "linken")),
    ("Schieb das Fenster auf den anderen Bildschirm", "schieben", ("fenster", "anderen")),
    ("Arbeite auf dem Main-Bildschirm", "arbeitsschirm", ("haupt",)), ("Arbeite auf dem Mainbildschirm", "arbeitsschirm", ("haupt",)), ("Arbeite auf dem mein Bildschirm", "arbeitsschirm", ("haupt",)),
    # bleibt, wie es war
    ("Schieb die Tafel nach links", "tafel", ("ort", "links")), ("Tafel unten rechts", "tafel", ("ort", "unten rechts")), ("Arbeite auf dem linken Bildschirm", "arbeitsschirm", ("links",)), ("Zeig es von links", "raum", ("von", "links")),
    ("Schieb es auf den linken Bildschirm", "tafel", ("es", "linken")), ("Leg es auf den Main-Bildschirm", "tafel", ("es", "haupt")), ("Schieb die Datei auf den linken Bildschirm", "frei", ()), ("Zeig mir das hier", "frei", ()), ("Pack Brave und Discord auf den linken Bildschirm", "frei", ()),
    ("Zeichne mir auf dem linken Bildschirm eine Tafel", "frei", ())])
def test_feste_saetze(satz, art, teile):
    b = verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile) and (art in ("arbeitsschirm",) or nur_mit_taste(b) == "")


def test_tafel_zieht_auf_den_anderen_bildschirm_und_zurueck(w):
    auftrag(w, "Und warum?", MAUS_LINKS)
    w.buehne.post.clear()
    vorher = {f["form"]: f for _, _, f in w.zeichnungen}
    assert w.tafel_auf_schirm("anderen") == "tafel.umgezogen"
    assert orte(w) == {(0, 0)} and [p["art"] for p in w.buehne.post] == ["schirm", "wischen", "zeichne"] and w.buehne.post[2]["sofort"] is True
    neu, a = {f["form"]: f for _, _, f in w.zeichnungen}, Abbild.von(*HAUPT)
    assert all(0 <= f["x"] < f["x2"] <= 3440 and 0 <= f["y"] < f["y2"] <= 1440 for f in formen(w))
    hoch = lambda f, schirm: (f["y2"] - f["y"]) / Abbild.von(*schirm).bild_hoehe  # noqa: E731
    assert hoch(neu["tabelle"], HAUPT) >= 0.8 * hoch(vorher["tabelle"], LINKS)  # im Verhältnis so gross geschrieben wie vorher
    assert abs((neu["tafel"]["x"] + neu["tafel"]["x2"]) / 2 - w._als_abbild(HAUPT).bild_breite / 2) <= 1  # und auch dort in der Mitte
    r = rahmen(list(neu.values()))
    assert r[2] <= a.bild_breite and r[3] <= a.bild_hoehe
    assert w.abbild.links == -1680  # Claude sieht und klickt weiter dort, wo er war
    zeichne(w, {"form": "liste", "eintraege": ["Brennkammer"]})
    assert orte(w) == {(0, 0)}  # und was in diesem Auftrag dazukommt, steht bei der Tafel
    assert w.tafel_auf_schirm("anderen") == "tafel.umgezogen" and orte(w) == {(-1680, 0)}


def test_links_heisst_der_bildschirm_links_und_sonst_der_rand(w):
    assert w.tafel_auf_schirm("rechts") == "tafel.umgezogen" and orte(w) == {(0, 0)}
    assert w.tafel_auf_schirm("links") == "tafel.umgezogen" and orte(w) == {(-1680, 0)}
    w.tafel_auf_schirm("links")  # weiter links gibt es keinen
    assert orte(w) == {(-1680, 0)} and rahmen([f for _, _, f in w.zeichnungen])[0] < 20
    assert w.tafel_auf_schirm("linken") == "tafel.schon_dort"
    w.haende.maus = MAUS_HAUPT
    assert w.tafel_auf_schirm("hier") == "tafel.umgezogen" and orte(w) == {(0, 0)}
    w.wische_alles()
    assert w.tafel_auf_schirm("anderen") == "tafel.keine" and not w.tafel_steht()


def test_ein_einziger_bildschirm():
    w = bau((HAUPT,))
    auftrag(w, "Zeichne", MAUS_HAUPT)
    zeichne(w, TABELLE)
    assert w.tafel_auf_schirm("anderen") == "tafel.ein_schirm" and orte(w) == {(0, 0)}
    assert all(k in texte.TEXTE for k in ("tafel.umgezogen", "tafel.schon_dort", "tafel.keine", "tafel.ein_schirm"))


def test_mitten_in_der_erklaerung(monkeypatch):
    """Beim zweiten Satz soll sie auf den anderen: Alles zieht um, und die Schritte danach landen dort auf ihr."""
    w, n = bau(), []
    auftrag(w, "Erklär mir Listen", MAUS_LINKS)

    def sprich(self, satz, mindestens):
        n.append(satz)
        if len(n) == 2:
            faden = threading.Thread(target=self.tafel_auf_schirm, args=("anderen",))  # der Zuruf kommt aus einem anderen Faden
            faden.start()
            faden.join(5)
    monkeypatch.setattr(Werkzeuge, "_sprich_und_warte", sprich)
    e = w.runde([at.ruf("erklaere", titel="T", frage="Klar?", schritte=[{"satz": f"Satz {i}.", "formen": [{"form": "liste", "name": f"l{i}", "eintraege": [f"Punkt {i}", "und"]}]} for i in range(4)])])[0]
    assert "is_error" not in e and orte(w) == {(0, 0)}
    tafel = next(f for _, _, f in w.zeichnungen if f["form"] == "tafel")
    listen = [f for _, _, f in w.zeichnungen if f["form"] == "liste"]
    assert len(listen) == 4 and all(tafel["x"] - 2 <= f["x"] and f["x2"] <= tafel["x2"] + 2 and tafel["y"] - 2 <= f["y"] and f["y2"] <= tafel["y2"] + 2 for f in listen)


def test_ein_klick_rechnet_immer_mit_dem_bild_das_claude_sah(w):
    """Während an der Tafel auf dem anderen Bildschirm gezeichnet wird, darf kein Faden dessen Koordinaten für einen Klick nehmen."""
    auftrag(w, "Und warum?", MAUS_HAUPT)
    orte_, weiter = [], threading.Event()
    with w._auf(schirme.TAFEL):
        assert w.abbild.links == -1680
        faden = threading.Thread(target=lambda: (orte_.append(w._punkt((10, 10))), weiter.set()))
        faden.start()
        faden.join(5)
    assert weiter.is_set() and orte_[0][0] >= 0 and w.abbild.links == 0


# -- Marken, Karte und Figur: dort, wo er handelt ---------------------------------------------------------------------------------------------
def test_zeigt_oder_klickt_er_auf_ein_fenster_kommt_die_buehne_dorthin(w):
    auftrag(w, "Und was macht die Turbine genau?", MAUS_HAUPT)
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 100, "y": 100, "x2": 200, "y2": 160}])])
    marke = next(p for p in w.buehne.post if p["art"] == "marken")["setze"][0]
    assert liegt(w) == 0 and marke["x"] >= 0
    zeichne(w, {"form": "liste", "eintraege": ["dazu"]})
    assert liegt(w) == -1680  # und zurück zur Tafel
    w.haende.unter = {}
    w.runde([at.ruf("left_click", True, coordinate=[300, 300])])
    assert liegt(w) == 0 and w.haende.taten()[-1][1] >= 0


def test_nur_hinsehen_nimmt_die_tafel_nicht_weg(w):
    auftrag(w, "Und was macht die Turbine genau?", MAUS_HAUPT)
    w.buehne.post.clear()
    w.runde([at.ruf("bildschirm", nummer=0)])
    assert not [p for p in w.buehne.post if p["art"] == "schirm"]


def test_kreis_auf_einem_fenster_ist_kein_kreis_auf_der_tafel_nebenan(w):
    """Dieselben Bildpixel, aber die Tafel steht auf dem anderen Bildschirm."""
    t = next(f for _, _, f in w.zeichnungen if f["form"] == "tafel")
    auftrag(w, "Zeig mir den Knopf im Fenster hier", MAUS_HAUPT)
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": t["x"] + 20, "y": t["y"] + 20, "x2": t["x"] + 90, "y2": t["y"] + 60}])])
    assert [p["art"] for p in w.buehne.post if p["art"] in ("marken", "zeichne")] == ["marken"]


class Welt:
    """Ein Fenster, das man verschieben kann."""
    def __init__(self): self.rahmen = (100, 100, 900, 700)
    def fenster_bei(self, x, y): return 7
    def stand(self, h): return haften.Stand(self.rahmen, "Editor")
    def eingaben(self): return haften.Zaehler()
    def vorn(self): return 7
    def element_bei(self, h, f): return None


@pytest.mark.parametrize("tafel", [False, True])
def test_marke_bleibt_beim_fenster_auch_auf_dem_anderen_bildschirm(tafel):
    w = bau()
    auftrag(w, "Zeig mir den Knopf", MAUS_HAUPT)
    if tafel:
        zeichne(w, TABELLE)
    w.marken.welt = Welt()
    w.runde([at.ruf("zeichne", formen=[{"form": "kreis", "x": 100, "y": 100, "x2": 160, "y2": 140}])])
    w.marken.welt.rahmen = (-1500, 100, -700, 700)
    w.marken.blick()
    lage = next(p for p in w.buehne.post if p["art"] == "marke_lage")
    assert lage["x"] < 0 and liegt(w) == (0 if tafel else -1680)  # steht dort eine Tafel, nimmt ihm die Marke sie nicht weg


def test_umkreisen_gilt_auf_dem_bildschirm_auf_dem_er_umkreist(w):
    """Vorher: Der letzte Auftrag war links, er umkreist etwas auf dem Hauptbildschirm, und der Kreis ging still verloren."""
    from dirigent import markierung
    strich = [(800, 300), (1200, 300), (1200, 600), (800, 600)]
    auftrag(w, "Und warum?", MAUS_LINKS)
    assert markierung.rechteck([strich], w.augen.schirm()) is None
    w.umkreist_bei(*strich[0])
    assert liegt(w) == 0
    w.umkreist_bei(*strich[-1], fertig=True)
    assert markierung.rechteck([strich], w.augen.schirm()) == (788, 288, 1212, 612)
    n = len(w.buehne.post)
    w.umkreist_bei(900, 400)
    w.umkreist_bei(None, None)
    assert len(w.buehne.post) == n


# -- Feste Befehle und Kopieren ----------------------------------------------------------------------------------------------------------------
def test_modell_drehen_und_faerben_auf_dem_anderen_bildschirm():
    w = bau()
    auftrag(w, "Zeichne mir ein Triebwerk", MAUS_LINKS)
    zeichne(w, MODELL, bleiben=True)
    auftrag(w, "Öffne Spotify", MAUS_HAUPT)
    assert liegt(w) == 0 and w.modell_aendern("drehe") and liegt(w) == -1680  # er sieht, was sich dreht
    auftrag(w, "Öffne Spotify", MAUS_HAUPT)
    assert w.faerbbar("Kern") and liegt(w) == 0  # nur gefragt
    assert w.faerbe("Kern", "rot") and liegt(w) == -1680 and w.abbild.links == 0


@pytest.mark.parametrize("wie", ["fest", "claude"])
def test_kopieren_nimmt_die_tafel_wo_sie_steht(w, wie):
    w.haende.fokus = Lage("winword.exe", "Bericht - Word", "Seite 1", "document")
    w.haende.bild_ablegen = lambda dib: 5
    auftrag(w, "Schreib in Word einen Satz", MAUS_HAUPT)
    w.zeichnungen = [(time.monotonic(), 60, {**f, "nr": f"f{i}", "schirm": (-1680, 0)}) for i, f in enumerate([{"form": "liste", "x": 10, "y": 10, "x2": 200, "y2": 90, "eintraege": ["a"], "text": ""}])]
    w.buehne.post.clear()
    if wie == "fest":
        assert w.zeichnung_da("tafel") and w.kopiere("tafel", False) is False
    else:
        e = w.runde([at.ruf("ausschnitt", was="tafel", wohin="ablage")])[0]
        assert "is_error" not in e, e
    assert w.augen.mit == [(-1680, ["f0"])]  # Lage und Schwärzung vom richtigen Bildschirm
    arten = [p["art"] for p in w.buehne.post]
    assert arten.index("schirm") < arten.index("fertig") and liegt(w) == -1680  # zuerst kommt die Bühne dorthin, dann das Foto


def test_foto_vom_bildschirm_im_bild_samt_zeichnungen(w):
    auftrag(w, "Und was macht die Turbine genau?", MAUS_HAUPT)
    w.runde([at.ruf("ausschnitt", was="bildschirm", wohin="ansehen")])
    assert w.augen.mit == [(0, None)] and liegt(w) == 0


# -- "Schieb Brave auf den linken Bildschirm" ---------------------------------------------------------------------------------------------------
class Haende(at.Haende):
    monitore_liste = [{"bereich": (0, 0, 3440, 1440), "arbeit": (0, 0, 3440, 1392)}, {"bereich": (-1680, 0, 0, 1050), "arbeit": (-1680, 0, 0, 1002)}]

    def __init__(self):
        super().__init__()
        self.offen = [N(prozess="brave.exe", titel="Heise - Brave", hwnd=3, links=100, oben=100, rechts=900, unten=700), N(prozess="chrome.exe", titel="PostFinance - Google Chrome", hwnd=4, links=0, oben=0, rechts=800, unten=600)]

    def vorn_merken(self): return 3
    def auf_schirm(self, f, arbeit): self.tat.append(("auf_schirm", f.titel, arbeit))


def test_fenster_auf_den_anderen_bildschirm():
    w = Werkzeuge(Haende(), Augen(), Buehne(), at.Mund(), at.Freigabe(True), R, Protokoll(None), at.stoppknopf())
    assert w.fenster_auf_schirm("brave", "linken") and w.haende.taten() == [("platz", "Heise - Brave", "vorn"), ("auf_schirm", "Heise - Brave", (-1680, 0, 0, 1002))]
    w.haende.tat.clear()
    assert w.fenster_auf_schirm("fenster", "anderen") and w.haende.taten()[-1] == ("auf_schirm", "Heise - Brave", (-1680, 0, 0, 1002))
    w.haende.tat.clear()
    assert w.fenster_auf_schirm("brave", "haupt") and w.haende.taten() == [("platz", "Heise - Brave", "vorn")]  # dort liegt es schon
    w.haende.tat.clear()
    assert not w.fenster_auf_schirm("postfinance", "linken") and not w.fenster_auf_schirm("discord", "linken") and not w.haende.taten()  # gesperrt; nicht offen: Das macht Claude

    def nein(f, arbeit): raise OSError("Windows hat das Fenster nicht bewegt")
    w.haende.auf_schirm = nein
    assert w.fenster_auf_schirm("brave", "linken") is False


def test_ein_minimiertes_fenster_liegt_nicht_links():
    """Windows legt Minimiertes nach (-32000, -32000). Für ihn war das der linke Bildschirm: "Schieb Brave nach links" tat nichts, und "Leg Word und Excel nebeneinander" kam links."""
    from dirigent import ordnen
    h = Haende()
    klein = N(prozess="brave.exe", titel="Heise - Brave", hwnd=3, links=-32000, oben=-32000, rechts=-31840, unten=-31972, klein=True)
    offen = N(prozess="brave.exe", titel="Heise - Brave", hwnd=3, links=100, oben=100, rechts=900, unten=700, klein=False)
    h.offen = [klein]
    platziere = h.platziere
    h.platziere = lambda f, platz: (platziere(f, platz), h.offen.__setitem__(0, offen))
    w = Werkzeuge(h, Augen(), Buehne(), at.Mund(), at.Freigabe(True), R, Protokoll(None), at.stoppknopf())
    assert w.fenster_auf_schirm("brave", "linken") and h.taten()[-1] == ("auf_schirm", "Heise - Brave", (-1680, 0, 0, 1002))
    h.offen, h.tat = [klein], []
    assert w.fenster_auf_schirm("brave", "anderen") and h.taten()[-1] == ("auf_schirm", "Heise - Brave", (-1680, 0, 0, 1002))  # vom Hauptbildschirm aus ist der andere links
    ziele = []
    h.setze_rechteck = lambda f, ziel: ziele.append(ziel) or tuple(ziel)
    w.ordne_fenster([klein, offen], "nebeneinander", None, h.monitore())
    w.ordne_fenster([klein], "nebeneinander", None, h.monitore())
    assert all(z[0] >= 0 for z in ziele) and ordnen.hauptschirm(h.monitore()) == 0


# -- Die Bühne zieht um: buehne.Umzug und das echte Fenster mit nachgebautem Qt ----------------------------------------------------------------
class Umzug:
    """buehne.Umzug mit einer Seite, die antwortet, wenn man es sagt."""
    def __init__(self, liegt=lambda: True):
        self.ablauf, self.uhren = [], []
        self.u = buehne.Umzug(lambda b: self.ablauf.append(f"fenster {b['links']}"), lambda b: liegt(), self.seite, lambda s, tue: self.uhren.append(tue))

    def seite(self, b): self.ablauf.append(b["art"] + (f" {b['links']}" if b["art"] == "schirm" else "")); self.letzte = b
    def antworte(self): self.u.antwort(self.letzte["nr"])
    def schirm(self, l): self.u.schirm({"art": "schirm", "links": l, "oben": 0, "breite": 1000, "hoehe": 800})
    def zeichne(self, n): self.u.dann(lambda: self.ablauf.append(f"zeichne {n}"))


def test_erst_leer_dann_das_fenster_dann_der_rest_der_reihe_nach():
    u = Umzug()
    u.schirm(0)
    assert u.ablauf == ["fenster 0", "schirm 0"]  # beim Start ist nichts zu sehen
    u.zeichne(1)
    u.ablauf.clear()
    u.schirm(-1000)
    u.zeichne(2)
    assert u.ablauf == ["umzug"] and u.u.zieht
    u.antworte()
    assert u.ablauf == ["umzug", "fenster -1000", "passt"] and u.letzte["breite"] == 1000
    u.schirm(0)  # noch während des Umzugs geht es wieder zurück
    u.zeichne(3)
    u.antworte()
    assert u.ablauf[3:] == ["schirm -1000", "zeichne 2", "umzug"]
    u.antworte()
    u.antworte()
    assert u.ablauf[6:] == ["fenster 0", "passt", "schirm 0", "zeichne 3"] and not u.u.zieht


def test_bleibt_sie_wo_sie_ist_geschieht_nichts_als_nach_oben_holen():
    u = Umzug()
    u.schirm(0)
    u.ablauf.clear()
    u.schirm(0)
    assert u.ablauf == ["fenster 0", "schirm 0"] and not u.uhren


def test_eine_stumme_seite_haelt_nichts_auf():
    u = Umzug()
    u.schirm(0)
    u.schirm(-1000)
    u.zeichne(1)
    u.uhren.pop(0)()
    u.antworte()  # die Antwort auf "passt" kommt, danach auch noch ihre Uhr
    fertig = list(u.ablauf)
    u.uhren.pop(0)()
    assert fertig[-2:] == ["schirm -1000", "zeichne 1"] and u.ablauf == fertig


def test_verstellt_windows_das_fenster_wird_es_nochmals_gelegt_aber_nicht_ewig():
    u = Umzug(liegt=lambda: False)
    u.schirm(0)
    u.schirm(-1000)
    for _ in range(4):
        u.antworte() if u.u.zieht else None
    assert u.ablauf.count("fenster -1000") == buehne.Umzug.VERSUCHE and u.ablauf[-1] == "schirm -1000"


def test_andere_skalierung_die_groesse_stimmt_am_schluss():
    """Von 100 auf 125 Prozent schlägt Windows die Grösse mal 1.25 vor, und Qt nimmt sie: 1920 breit würde 2400, 480 Pixel davon auf dem anderen Bildschirm."""
    soll, ist, dpi = (-1920, -200, 1920, 1079), [0, 0, 3440, 1439], [1.0]

    def setze():
        neu = 1.25 if soll[0] < 0 else 1.0
        ist[:] = [*soll[:2], round(soll[2] * neu / dpi[0]), round(soll[3] * neu / dpi[0])]
        dpi[0] = neu
    assert buehne.setze_fest(setze, lambda: tuple(ist), soll) and tuple(ist) == soll
    assert not buehne.setze_fest(lambda: None, lambda: (0, 0, 1, 1), soll) and buehne.setze_fest(lambda: None, lambda: None, soll)


def test_das_echte_fenster_bewegt_sich_erst_wenn_die_seite_leer_ist(monkeypatch):
    def seite(b): return "ANTWORT:" + json.dumps({"art": b["art"], "nr": b["nr"], "ok": True}) if b["art"] in ("umzug", "passt") else BEREIT(b)
    a = buehnenfenster(monkeypatch, [SCHIRM_DA, {**SCHIRM_DA, "links": 0}, {"art": "zeichne", "formen": []}, {"art": "foto", "an": True, "nr": 5}], seite)
    assert a.index("bild") == 3  # und zwar erst, wenn Windows das Leere auch zeigt
    a.pop(3)
    fenster = [i for i, x in enumerate(a) if x == ("affinität", 0x11)]  # jedes Legen nimmt die Bühne auch wieder von Aufnahmen aus
    namen = [x[1] if x[0] == "seite" else x[0] for x in a]
    assert namen[:7] == ["affinität", "schirm", "umzug", "affinität", "passt", "schirm", "zeichne"] and fenster[:2] == [0, 3]
    assert namen.index("foto") == 7  # ein Foto MIT Bühne wartet auch, bis sie dort ist


def test_ein_foto_waehrend_des_umzugs_wartet_und_das_ausblenden_nie(monkeypatch):
    a = buehnenfenster(monkeypatch, [SCHIRM_DA, {**SCHIRM_DA, "links": 0}, {"art": "foto", "an": True, "nr": 5}, {"art": "verbergen", "nr": 6}], BEREIT)  # die Seite antwortet nicht
    assert ("seite", "foto", True) not in a and [x[1]["nr"] for x in a if x[0] == "antwort"] == [6]


def test_seite_kennt_den_umzug():
    js, marken, tafel = ((buehne.WEB / n).read_text(encoding="utf-8") for n in ("buehne.js", "marken.js", "tafel.js"))
    assert "umzug: ziehUm, passt: meldePassend" in js and "if (!zieht) tu.schirm(schirm)" in js  # eine neue Grösse mitten im Umzug zeigt noch nichts
    assert "|| zieht ||" in js and "!zieht" in tafel  # was gerade entsteht, wird sofort fertig, statt dass der Rest verloren geht
    assert "classList.toggle('fremd', woanders(m))" in marken  # auch das Schild einer Marke
    assert "schirm = d; nurHier(); angekommen();" in js  # erst wissen, was hierher gehört, dann den Platz für den Satz suchen


# -- Die Linie um ein Foto der Tafel, wenn Windows die Farben verschiebt (augen.grund_da) -----------------------------------------------------
PROFILE = {"echt": lambda f: f, "satter": lambda f: (max(f[0] - 63, 0), min(f[1] + 8, 255), min(f[2] + 15, 255)), "hdr": lambda f: tuple(round(((v / 255) ** 0.72 * 0.82 + 0.16) * 255) for v in f),
           "dunkler": lambda f: tuple(round((v / 255) ** 1.35 * 0.8 * 255) for v in f)}


def foto(profil, grund, darunter, gemalt=True, b=120, h=90):
    """Ein Foto der Tafel: 3 Pixel Linie, die äusserste nur halb deckend, darin der Grund. Nicht gemalt: nur der Bildschirm darunter."""
    from dirigent.augen import FOTO_LINIE
    aus = bytearray()
    for y in range(h):
        for x in range(b):
            tief = min(x, y, b - 1 - x, h - 1 - y)
            f = darunter if not gemalt else tuple((v + d) // 2 for v, d in zip(FOTO_LINIE, darunter)) if tief == 0 else FOTO_LINIE if tief < 3 else grund
            r, g, bl = PROFILE[profil](f)
            aus += bytes((bl, g, r, 0))
    return bytes(aus), b, h, 5


@pytest.mark.parametrize("grund", [(20, 20, 20), (255, 255, 255), (29, 30, 34)], ids=["dunkel", "hell", "klassisch"])
@pytest.mark.parametrize("profil", PROFILE)
def test_linie_ums_foto_auch_mit_farbprofil_oder_hdr(profil, grund):
    from dirigent.augen import grund_da
    for darunter in ((200, 212, 224), (0, 128, 128), (63, 227, 204)):  # grau, türkis und genau die Farbe der Linie
        assert grund_da(*foto(profil, grund, darunter)) and not grund_da(*foto(profil, grund, darunter, gemalt=False))


def test_ein_fremder_rahmen_ist_keine_linie():
    from dirigent.augen import grund_da
    bild, b, h, rand = foto("echt", (20, 20, 20), (0, 0, 0))
    rot, halb = bytearray(bild), bytearray(bild)
    for i in range(0, len(rot), 4):
        rot[i], rot[i + 2] = rot[i + 2], rot[i]  # Rot und Blau vertauscht
    halb[: b * 4 * 40] = bytes(b * 4 * 40)  # der Grund ist erst zur Hälfte gemalt
    assert grund_da(bild, b, h, rand) and not grund_da(bytes(rot), b, h, rand) and not grund_da(bytes(halb), b, h, rand)


def test_die_antwort_auf_seine_frage_bleibt_bei_der_tafel_auch_wenn_die_maus_woanders_ist(w):
    """War ein Fehler: Auf "Soll ich mehr zeigen?" wischte "Ja" die Tafel weg, und die nächste entstand dort, wo die Maus lag."""
    davor = orte(w)
    w.augen.maus = w.haende.maus = MAUS_HAUPT
    w.wische_fluechtige("Ja", antwort=True)
    w.augen.folge_dem_zeiger()
    w.buehne_zum_auftrag()
    assert orte(w) == davor and w._zur_tafel
    zeichne(w, {"form": "liste", "eintraege": ["Brennkammer"]})
    assert orte(w) == davor


# -- Beim Teilen (Videomodus) ----------------------------------------------------------------------------------------------------------------------
def test_beim_teilen_kommt_er_dorthin_wo_der_nutzer_ist_oder_bleibt_auf_dem_genannten(monkeypatch):
    uhr = [100.0]
    monkeypatch.setattr(schirme.time, "monotonic", lambda: uhr[0])
    w = bau()
    w.buehne_auf(w._als_abbild(HAUPT))
    w.im_auftrag = lambda: False

    def eine_weile(maus, s=3.0):
        w.haende.maus = maus
        for _ in range(round(s / 0.02)):
            uhr[0] += 0.02
            w.beim_teilen()
        return liegt(w)
    assert eine_weile(MAUS_HAUPT) == 0 and eine_weile(MAUS_LINKS, 1.0) == 0  # nur ein kurzer Ausflug der Maus
    assert eine_weile(MAUS_HAUPT) == 0 and eine_weile(MAUS_LINKS) == -1680 and eine_weile(MAUS_HAUPT) == 0
    w.haende.maus = MAUS_HAUPT
    w.geh("hier")
    assert eine_weile(MAUS_LINKS) == 0  # "Bleib hier"
    w.haende.maus = MAUS_HAUPT
    w.geh("her")
    w.augen.fester_schirm = lambda: 0  # "Arbeite rechts"
    assert eine_weile(MAUS_LINKS) == 0
    del w.augen.fester_schirm
    w._letzter_ort = ((0, 0), -1e9, MAUS_LINKS)  # dort liess Morph die Maus nach seinem letzten Auftrag
    assert eine_weile(MAUS_LINKS) == 0
    w._letzter_ort = None
    zeichne(w, TABELLE) if w.abbild else (w.neues_bild(), zeichne(w, TABELLE))
    assert eine_weile(MAUS_LINKS) == 0 and orte(w) == {(0, 0)}  # eine Tafel nimmt er niemandem weg
