"""Die Tafel verschwindet nicht mehr, bloss weil er etwas dazu sagt: Ein Satz merkt nur vor, gewischt wird erst, wenn Claude etwas anderes zeichnet
oder in einem Fenster arbeitet, das sie verdeckt. Alles durch Dirigent.satz."""
import json
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent.mitzeichnen import Mitzeichner
from test_alltag import antwort, bau, sagen  # noqa: F401

WINDRAD = {"form": "modell", "text": "Windrad", "teile": [{"art": "zylinder", "punkte": [[0, -30, 0], [0, 10, 0]], "r": 2, "text": "Turm"}, {"art": "schaufeln", "punkte": [[0, 10, 3], [0, 10, 5]], "r": 1, "r2": 14, "anzahl": 3, "text": "Rotor"}]}
KREISLAUF = [{"form": "tafel", "text": "Gärung"}, {"form": "netz", "name": "ablauf", "text": "Ablauf", "knoten": [{"id": "a", "text": "Hefe"}, {"id": "b", "text": "Alkohol"}], "kanten": [{"von": "a", "nach": "b"}]}]


def da(d): return [f for _, _, f in d.werkzeuge.zeichnungen if "marke" not in f and (f["form"] != "tafel" or f["text"])]  # ohne den Grund, wenn er keinen Titel hat
def steht(d): return [f.get("text") or f["form"] for f in da(d)]
def gewischt(d): return [p for p in d.buehne.post if p["art"] == "wischen" and p.get("nur") != "nutzer"]


def mit(d, *formen):
    """Claude hat eben gezeichnet, und es steht noch eine Minute."""
    d.werkzeuge.neues_bild()
    d.werkzeuge._w_zeichne([dict(f) for f in formen])
    d.buehne.post.clear()
    return d


def zeichnet(*formen, **mehr): return [at.antwort(at.ruf("zeichne", formen=list(formen), **mehr)), antwort("Bitte sehr.")]


SAETZE = ["kannst du bitte das komplett ausführen, weisst du, wie es sich bewegen würde im Wind?", "Das stimmt nicht", "Das ist falsch", "Nein, nicht so", "Das hängt nicht zusammen", "Mach da noch einen Generator dran",
          "Verbinde die Teile", "Der Flügel fehlt", "Sehr schön", "Trunelach.", "That looks wrong, the blades are not connected. Please fix it", "Hä?"]


@pytest.mark.parametrize("satz", SAETZE)
def test_redet_er_darueber_bleibt_sie_und_claude_weiss_was_dasteht(bau, satz):  # noqa: F811
    d = mit(bau(), WINDRAD)
    sagen(d, satz)
    assert steht(d) == ["Windrad"] and not gewischt(d)
    assert d.claude.auftraege == [satz]


def test_ohne_claude_zu_fragen_ist_nichts_anders(bau):  # noqa: F811
    """Wo der Satz sicher ist, bleibt es wie bisher."""
    d = mit(bau(), WINDRAD)
    d.claude.antworten = [antwort("Er treibt den Generator an.")]
    sagen(d, "Und was macht der Rotor genau?")
    assert steht(d) == ["Windrad"] and not gewischt(d) and not d.werkzeuge._vorgemerkt
    sagen(d, "Wie wird das Wetter?", "Und was macht der Rotor genau?")  # erst vorgemerkt, dann doch gemeint
    assert steht(d) == ["Windrad"] and not d.werkzeuge._vorgemerkt
    sagen(d, "Such im Browser nach Rekursion")
    assert steht(d) == [] and gewischt(d) == [{"art": "wischen", "nur": "dirigent"}]


def liste(d): return str(d.claude.anfang)


@pytest.fixture
def hoert(monkeypatch):
    """Was Claude mit dem Auftrag zu lesen bekommt."""
    from test_alltag import Claude
    echt = Claude.stream

    def stream(self, messages, **kw):
        if len(messages) == 1:
            self.anfang = messages[0]["content"][-1]["text"]
        return echt(self, messages, **kw)
    monkeypatch.setattr(Claude, "stream", stream)


def test_claude_weiss_was_dasteht_und_wie_es_weitergeht(bau, hoert):  # noqa: F811
    d = mit(bau(), WINDRAD)
    sagen(d, "Das hängt nicht zusammen")
    assert "«f2» modell" in liste(d) and "Rotor" in liste(d) and "gleicher name, bei modell vorlage" in liste(d)
    sagen(d, "Und was macht der Rotor genau?")
    assert "«f2» modell" in liste(d) and "gleicher name, bei modell vorlage" not in liste(d)  # da steht es ohnehin fest
    sagen(d, "Such im Browser nach Rekursion")
    assert "modell bei" not in liste(d) and "gleicher name" not in liste(d)


def test_geht_es_wohl_um_etwas_anderes_bleibt_die_liste_kurz(bau, hoert):  # noqa: F811
    viele = {**WINDRAD, "teile": [*WINDRAD["teile"], *({"art": "kugel", "punkte": [[i, 0, 0]], "r": 1, "text": f"Schraube Nummer {i}"} for i in range(40))]}
    d = mit(bau(), viele)
    sagen(d, "Wie wird das Wetter?")
    kurz = len(liste(d))
    sagen(d, "Das stimmt nicht")
    assert steht(d) == ["Windrad"] and kurz + 400 < len(liste(d))


# -- Er zeichnet daran weiter: Alles bleibt ----------------------------------------------------------------------------------------------------
def test_mach_da_noch_einen_generator_dran(bau):  # noqa: F811
    d = mit(bau(), WINDRAD)
    d.claude.antworten = zeichnet({"form": "modell", "text": "Windrad", "vorlage": "Windrad", "teile": [{"art": "quader", "punkte": [[-3, 8, -8], [3, 13, 0]], "text": "Generator"}]})
    sagen(d, "Mach da noch einen Generator dran")
    modell, = da(d)
    assert [t.get("text") for t in modell["teile"]] == ["Turm", "Rotor", "Generator"] and not gewischt(d)
    assert any(p["art"] == "raum" and "aendern" in p for p in d.buehne.post)  # an Ort und Stelle, nicht neu


@pytest.mark.parametrize("neu", [{"form": "kasten", "text": "Die Hefe stirbt bei 45 Grad"}, {"form": "formel", "text": "C_6H_{12}O_6"}, {"form": "liste", "text": "Was die Hefe braucht", "eintraege": ["Zucker", "Wärme"]},
                                 {"form": "netz", "name": "ablauf", "text": "Ablauf", "knoten": [{"id": "a", "text": "Hefe"}, {"id": "b", "text": "Kohlendioxid"}], "kanten": [{"von": "a", "nach": "b"}]}])
def test_was_dazugehoert_kommt_dazu(bau, neu):  # noqa: F811
    d = mit(bau(), *KREISLAUF)
    d.claude.antworten = zeichnet(neu)
    sagen(d, "Das ist falsch")
    assert not [p for p in gewischt(d) if p.get("nur")] and {"Gärung", "Ablauf"} <= set(steht(d)) and sum(f["form"] == neu["form"] for _, _, f in d.werkzeuge.zeichnungen) == 1


def test_eine_erklaerung_die_auf_vorhandenes_zeigt_geht_dort_weiter(bau):  # noqa: F811
    d = mit(bau(), *KREISLAUF)
    d.werkzeuge._sprich_und_warte = lambda satz, mindestens: None
    d.claude.antworten = [at.antwort(at.ruf("erklaere", titel="Gärung", frage="Klar?", schritte=[{"satz": "Stimmt, hier fehlt etwas.", "hebe": [{"name": "ablauf", "hervor": ["a"]}]},
                                                                                              {"satz": "Es entsteht auch Gas.", "formen": [{"form": "kasten", "text": "CO2"}]}])), antwort("Klar?")]
    sagen(d, "Das stimmt nicht")
    assert {"Gärung", "Ablauf", "CO2"} <= set(steht(d)) and not [p for p in gewischt(d) if p.get("nur")]


NETZ = {"form": "netz", "text": "Netz", "name": "n", "knoten": [{"id": "x", "text": "X"}, {"id": "y", "text": "Y"}], "kanten": [{"von": "x", "nach": "y"}]}
WERK = {"form": "modell", "text": "Triebwerk", "teile": [{"art": "zylinder", "punkte": [[-42, 0, 0], [40, 0, 0]], "r": 2.5, "text": "Welle"}, {"art": "schaufeln", "punkte": [[20, 0, 0], [26, 0, 0]], "r": 30, "r2": 5, "anzahl": 20, "text": "Turbine"}]}
WETTER = {"form": "tabelle", "text": "Wetter", "name": "t", "zeilen": [["Tag", "Grad"], ["Mo", "3"], ["Di", "5"]]}


def test_geaendertes_und_neues_liegen_nie_uebereinander(bau):  # noqa: F811
    """Das Geänderte blieb an seiner Stelle, auch wenn daneben kein Platz mehr war: Das neue Modell lag dann darauf."""
    from dirigent.werkzeuge import Werkzeuge
    d, neu = mit(bau(), NETZ, WETTER), [WERK, {"form": "kasten", "text": "Regen", "name": "b"}, NETZ]
    d.claude.antworten = zeichnet(*neu)
    sagen(d, "Das stimmt nicht")
    alle = da(d)
    assert {f["text"] for f in neu} <= set(steht(d)) and not [(a["text"], b["text"]) for i, a in enumerate(alle) for b in alle[i + 1:] if Werkzeuge._uebereinander(a, b)]


# -- Er zeichnet etwas anderes: Das Alte geht, kurz davor ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("neu", [[{"form": "tafel", "text": "Kolbenmotor"}, {"form": "liste", "eintraege": ["Ansaugen", "Verdichten"]}], [{"form": "modell", "text": "Kolbenmotor", "teile": WINDRAD["teile"]}],
                                 [{"form": "tabelle", "text": "Wetter", "zeilen": [["Tag", "Grad"], ["Mo", "3"]]}], [{"form": "formel", "text": "2x"}]])
def test_neues_raeumt_das_alte_erst_dann_weg(bau, neu):  # noqa: F811
    d = mit(bau(), WINDRAD)
    d.claude.antworten = zeichnet(*neu)
    sagen(d, "Wie funktioniert eigentlich ein Kolbenmotor?")
    arten = [p["art"] for p in d.buehne.post if p["art"] in ("wischen", "zeichne") and p.get("nur") != "nutzer"]
    assert "Windrad" not in steht(d) and len(steht(d)) == len(neu) and arten == ["wischen", "zeichne"]


def test_eine_neue_erklaerung_raeumt_auch(bau):  # noqa: F811
    d = mit(bau(), WINDRAD)
    d.werkzeuge._sprich_und_warte = lambda satz, mindestens: None
    d.claude.antworten = [at.antwort(at.ruf("erklaere", titel="Kolbenmotor", frage="Klar?", schritte=[{"satz": "Vier Takte.", "formen": [{"form": "liste", "eintraege": ["Ansaugen", "Verdichten"]}]}])), antwort("Klar?")]
    sagen(d, "Wie funktioniert eigentlich ein Kolbenmotor?")
    assert "Windrad" not in steht(d) and "Kolbenmotor" in steht(d)


# -- Er handelt am PC ---------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("rahmen, bleibt", [((3, 0, 0, 2560, 1392), False), ((3, 0, 0, 300, 200), True), (None, False)])
def test_handelt_er_in_einem_fenster_darunter_geht_sie(bau, rahmen, bleibt):  # noqa: F811
    d = mit(bau(), WINDRAD)
    if rahmen:
        d.haende.arbeitsfenster = lambda punkt=None: rahmen
    d.claude.antworten = [at.antwort(at.ruf("screenshot", True)), at.antwort(at.ruf("left_click", True, coordinate=[60, 60])), antwort("Ist notiert.")]
    x = []
    echt = d.werkzeuge.runde
    d.werkzeuge.runde = lambda b: (e := echt(b), x.append(steht(d)))[0]
    sagen(d, "Trag mir das Treffen am Freitag ein")
    assert x[0] == ["Windrad"]  # nur hinsehen räumt nichts weg
    assert steht(d) == (["Windrad"] if bleibt else []) and bool(gewischt(d)) is not bleibt


@pytest.mark.parametrize("rahmen, bleibt", [((3, 0, 0, 2560, 1392), False), ((3, 0, 0, 40, 30), True)])
def test_auch_die_tafel_einer_erklaerung_geht_wenn_er_darunter_arbeitet(bau, rahmen, bleibt):  # noqa: F811
    """Nach einer Erklärung stand sie noch fünf Minuten da, auch über der Mail, die er als Nächstes schrieb."""
    d = bau()
    d.werkzeuge._sprich_und_warte = lambda satz, mindestens: None
    d.claude.antworten = [at.antwort(at.ruf("erklaere", titel="Kolbenmotor", frage="Klar?", schritte=[{"satz": "Vier Takte.", "formen": [{"form": "liste", "eintraege": ["Ansaugen", "Verdichten"]}]}])), antwort("Klar?")]
    sagen(d, "Erklär mir den Kolbenmotor")
    assert "Kolbenmotor" in steht(d)
    d.haende.arbeitsfenster = lambda punkt=None: rahmen
    d.claude.antworten = [at.antwort(at.ruf("screenshot", True)), at.antwort(at.ruf("left_click", True, coordinate=[20, 20])), antwort("Ist geschrieben.")]
    sagen(d, "Schreib Dana, dass Donnerstag passt")
    assert ("Kolbenmotor" in steht(d)) is bleibt


def test_ein_kreis_auf_ein_fenster_laesst_sie_stehen_ausser_er_laege_darauf(bau):  # noqa: F811
    d = mit(bau(), WINDRAD)
    f = d.werkzeuge.zeichnungen[0][2]
    d.claude.antworten = zeichnet({"form": "kreis", "x": 5, "y": 5, "x2": 40, "y2": 30})
    sagen(d, "Wo speichere ich?")
    assert steht(d) == ["Windrad"]
    d.claude.antworten = zeichnet({"form": "kreis", "x": f["x"] + 90, "y": f["y"] + 90, "x2": f["x"] + 140, "y2": f["y"] + 130})
    sagen(d, "Wo speichere ich?")
    assert steht(d) == [] and any(p["art"] == "marken" for p in d.buehne.post)


def test_fuehrt_er_ihn_durch_ein_fenster_liegt_sie_nicht_darueber(bau):  # noqa: F811
    """Er soll dort selbst klicken: Unter der Tafel sähe er die Stelle nicht."""
    d = mit(bau(), WINDRAD)
    x, dabei = d.werkzeuge.zeichnungen[0][2]["x"] + 60, []
    d.werkzeuge.fuehrung.schritt = lambda *a, **kw: (dabei.append(steht(d)), "Der Nutzer hat auf die markierte Stelle geklickt.")[1]
    d.claude.antworten = [at.antwort(at.ruf("fuehre", satz="Klicken Sie hier.", x=x, y=400, x2=x + 40, y2=430)), antwort("Geschafft.")]
    sagen(d, "Zeig mir noch, wie ich das Dokument speichere")
    assert dabei == [[]] and gewischt(d)


def test_die_figur_zeigt_auf_nichts_das_unter_der_tafel_liegt(bau):  # noqa: F811
    d = mit(bau(), WINDRAD)
    f = d.werkzeuge.zeichnungen[0][2]
    for x, bleibt in ((5, True), (f["x"] + 90, False)):
        d.claude.antworten = [at.antwort(at.ruf("zeige", x=x, y=f["y"] + 90, text="Hier.")), antwort("Dort oben.")]
        sagen(d, "Wo speichere ich?")
        assert (steht(d) == ["Windrad"]) is bleibt


def test_bei_mehreren_handgriffen_geht_sie_nach_dem_ersten(bau):  # noqa: F811
    """Eine Folge läuft bis zu 90 Sekunden, mit Befehlen im Terminal vier Minuten: So lange arbeitete er unsichtbar unter ihr."""
    from test_folge import Welt, k
    d = mit(bau(), WINDRAD)
    welt = Welt(("button", "Weiter"), ("button", "Fertig"))
    welt.uhr, dabei = d.werkzeuge.uhr, []
    welt.bei["Weiter"] = welt.bei["Fertig"] = lambda: dabei.append(steht(d))
    welt.arbeitsfenster = lambda punkt=None: (3, 0, 0, 2560, 1392)
    d.haende = d.hand = d.werkzeuge.haende = welt
    d.claude.antworten = [at.antwort(at.ruf("folge", schritte=[k("Weiter"), k("Fertig")])), antwort("OK")]
    sagen(d, "Geh die Einrichtung durch")
    assert dabei == [["Windrad"], []]


@pytest.mark.parametrize("satz, titel, neue_tafel", [("Wie hängen Strom und Spannung zusammen?", "Strom und Spannung", True), ("Erklär mir an der Tafel, wie ein Kolbenmotor funktioniert", "Kolbenmotor", True),
                                                      ("Das stimmt nicht", "Richtigstellung", False), ("Erklär mir an der Tafel, was der Rotor macht", "Rotor", False)])
def test_eine_erklaerung_zu_etwas_anderem_kommt_nicht_auf_die_alte_tafel(bau, satz, titel, neue_tafel):  # noqa: F811
    """Sie stand ohne ihren Titel neben dem Windrad, bloss weil im Satz «zusammen» oder «Tafel» vorkam."""
    d = mit(bau(), WINDRAD)
    d.werkzeuge._sprich_und_warte = lambda satz, mindestens: None
    d.claude.antworten = [at.antwort(at.ruf("erklaere", titel=titel, frage="Klar?", schritte=[{"satz": "So ist es.", "formen": [{"form": "kasten", "text": "Merke"}]}])), antwort("Klar?")]
    sagen(d, satz)
    assert steht(d) == ([titel, "Merke"] if neue_tafel else ["Windrad", "Merke"])


# -- Ihre Zeit ----------------------------------------------------------------------------------------------------------------------------------
def test_wer_ueber_anderes_redet_verlaengert_sie_nicht(bau):  # noqa: F811
    d = mit(bau(), WINDRAD)
    s, _, f = d.werkzeuge.zeichnungen[0]
    d.werkzeuge.zeichnungen = [(time.monotonic() - 50, 60, f)]
    sagen(d, "Wie wird das Wetter?")
    assert d.werkzeuge.zeichnungen[0][1] == 60
    sagen(d, "Das stimmt nicht")
    assert d.werkzeuge.zeichnungen[0][1] - (time.monotonic() - d.werkzeuge.zeichnungen[0][0]) > 50 and any(p["art"] == "halte" for p in d.buehne.post)


def test_was_bleiben_soll_und_der_zettel_sind_davon_nicht_beruehrt(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.neues_bild()
    d.werkzeuge._w_zeichne([{"form": "liste", "text": "Einkauf", "eintraege": ["Brot"]}], bleiben=True)
    d.claude.antworten = zeichnet({"form": "tafel", "text": "Kolbenmotor"}, {"form": "liste", "eintraege": ["Ansaugen"]})
    sagen(d, "Wie funktioniert eigentlich ein Kolbenmotor?")
    assert "Einkauf" in steht(d) and not d.werkzeuge._vorgemerkt
    d = mit(bau(), *KREISLAUF)
    d.claude.antworten = [at.antwort(at.ruf("merkzettel", name="lernen", titel="Lernen", eintraege=["Hefe"])), antwort("Steht darauf.")]
    sagen(d, "Schreib das auf den Zettel")
    assert "Ablauf" in steht(d) and not gewischt(d)


# -- Im Strom: Das Neue erscheint so früh wie bisher ----------------------------------------------------------------------------------------------
def strom(satz, eingabe, *vorher):
    from test_mitzeichnen import Schreiber

    def davor(w):
        w._w_zeichne([dict(f) for f in vorher])
        w.wische_fluechtige(satz)
        assert steht(N(werkzeuge=w))
    return Schreiber(eingabe, vorher=davor)


BRENNSTOFF = {"formen": [{"form": "tafel", "text": "Brennstoffzelle"}, {"form": "liste", "eintraege": ["Anode", "Kathode"]}, {"form": "kasten", "text": "Wasser"}]}


def test_etwas_anderes_wird_gezeichnet_waehrend_claude_noch_schreibt():
    from test_mitzeichnen import bis
    s = strom("Wie geht eine Brennstoffzelle?", BRENNSTOFF, WINDRAD)
    s.schreibt('"kasten"')
    bis(lambda: s.steht() == ["tafel", "liste"])
    assert steht(N(werkzeuge=s.w)) == ["Brennstoffzelle", "liste"]
    s.schreibt()
    assert "is_error" not in s.ruft() and len(steht(N(werkzeuge=s.w))) == 3


def test_baut_er_das_modell_ganz_neu_waechst_es_gleich():
    from test_mitzeichnen import TEILE, bis
    s = strom("Das stimmt nicht", {"formen": [{"form": "modell", "text": "Windrad", "teile": TEILE}]}, WINDRAD)
    s.schreibt('"Teil 3"')
    bis(lambda: "modell" in s.steht())
    assert steht(N(werkzeuge=s.w)).count("Windrad") == 1
    s.schreibt()
    assert "is_error" not in s.ruft() and steht(N(werkzeuge=s.w)).count("Windrad") == 1


def test_was_dazugehoert_wartet_wie_bisher_auf_den_ganzen_aufruf():
    s = strom("Das stimmt nicht", {"formen": [{"form": "liste", "text": "Was die Hefe braucht", "eintraege": ["Zucker"]}, {"form": "kasten", "text": "Wärme"}]}, *KREISLAUF)
    s.schreibt()
    assert "is_error" not in s.ruft() and {"Gärung", "Ablauf", "Wärme"} <= set(steht(N(werkzeuge=s.w))) and not [p for p in s.w.buehne.post if p["art"] == "wischen"]


def test_beim_vorausdenken_kommt_die_liste_erst_mit_dem_satz(bau):  # noqa: F811
    from dirigent.abo import AboHirn
    d = mit(bau(), WINDRAD)
    a = object.__new__(AboHirn)
    a.werkzeuge, a.verlauf, a.sitzung, a.k = d.werkzeuge, [], None, d.k
    davor = a._teile(None, davor={"fenster": "", "nummer": 0})
    assert "Windrad" not in " ".join(davor)
    d.werkzeuge.wische_fluechtige("Das stimmt nicht")
    danach = [t for t in a._teile("Das stimmt nicht") if t not in davor]
    assert any("Windrad" in t and "gleicher name" in t for t in danach)


# -- Zwei Bildschirme ---------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, bleibt", [("Das stimmt nicht", True), ("Mach da noch einen Generator dran", True), ("Hä?", True), ("Wie wird das Wetter?", False), ("Wie funktioniert eigentlich ein Kolbenmotor?", False)])
def test_auf_dem_anderen_bildschirm(satz, bleibt):
    import test_schirme as z
    w = z.bau()
    z.auftrag(w, "Zeichne mir ein Windrad", z.MAUS_LINKS)
    z.zeichne(w, WINDRAD)
    z.auftrag(w, satz, z.MAUS_HAUPT)
    assert (z.liegt(w) == -1680) is bleibt and z.orte(w) == {(-1680, 0)} and w.abbild.links == 0
    z.zeichne(w, {"form": "tafel", "text": "Kolbenmotor"}, {"form": "liste", "eintraege": ["Ansaugen"]})
    assert z.orte(w) == {(0, 0)} and "Windrad" not in steht(N(werkzeuge=w))  # Neues kommt dorthin, wo er arbeitet, und das Alte ist weg


@pytest.mark.parametrize("da", [True, False])
def test_leg_es_auf_den_linken_bildschirm(bau, da):  # noqa: F811
    d = bau()
    if da:
        mit(d, WINDRAD)
    wohin, d.werkzeuge.tafel_auf_schirm = [], lambda w: wohin.append(w) or "tafel.umgezogen"
    sagen(d, "Leg es auf den linken Bildschirm")
    assert (wohin, len(d.claude.auftraege)) == ((["linken"], 0) if da else ([], 1))  # ohne Tafel meint es etwas anderes
