"""Lange Aufträge erkennt er selbst (lang.py), sagt, wo er steht (gerade.py), fragt nebenbei und bleibt auf "Bleib dran" dran, ohne je mehr zu dürfen."""
import threading
import time

import pytest

import attrappen as at
from dirigent import dauer, texte
from dirigent.dauer import Dauerauftrag
from dirigent.gerade import Gerade
from dirigent.lang import klingt_lang
from dirigent.weiche import nur_mit_taste, verstehe
from test_alltag import bau, fertig, sagen  # noqa: F401


@pytest.fixture(autouse=True)
def ohne_warten(monkeypatch):
    monkeypatch.setattr(dauer, "WARTE_S", (0.0, 0.0, 0.0))
    monkeypatch.setattr(dauer, "SPUERBAR_S", 0.0)  # hier dauert jeder Auftrag mit Plan schon lange; die kurzen stehen ganz unten


@pytest.fixture
def d(bau, tmp_path):  # noqa: F811
    """Das Hauptprogramm wie in __init__ verdrahtet, mit nachgebautem Claude."""
    d = bau()
    w = d.werkzeuge
    d.dauer = w.dauer = Dauerauftrag(lambda t: d.hirn.auftrag(t), d.stopp, d.zettel, d.protokoll, tmp_path / "l.json")
    d.dauer.grenzenlos, d.dauer.frage_erlaubt = d._grenzenlos, lambda: False
    d.dauer.gerade, d.dauer.wird_lang, d.dauer.frage_nebenbei = w.gerade, d._wird_lang, d._frage_nebenbei
    w.hinweis, w.zurufe, w.zuruf_da, w.eilig = d.lang.erinnere, d.alltag.zurufe, d.alltag.zuruf_wartet, d.eilig
    w.beharrlich = lambda: d._grenzenlos() and d._auftrag_mit_taste is True
    w.gerade.sende, w.gerade.gruendlich = d.buehne.sende, d._denkt_gruendlich
    w.mit_taste, w.streng, w.fremde = (lambda: d._auftrag_mit_taste is True), d.streng, d.fremde
    d.dauer.angesetzt = lambda: w.angesetzt
    return d


def stand(offen=(), erledigt=(), **mehr): return at.ruf("stand", offen=list(offen), erledigt=list(erledigt), **mehr)


def antworten(d, *liste):
    d.claude.antworten = [at.antwort(*(x if isinstance(x, (list, tuple)) else [x])) if not hasattr(x, "content") and not isinstance(x, Exception) else x for x in liste]


def zeilen(d): return [p["text"] for p in d.buehne.post if p["art"] == "stand"]


SATZ = "Such die drei billigsten Flüge nach Seattle und schreib sie in eine Tabelle"
PLAN = ["Flüge suchen", "Preise vergleichen", "Tabelle schreiben"]


# -- erkennen ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, ja", [
    (SATZ, True), ("Sortier alle Dateien im Ordner Downloads", True), ("Benenn jede Datei nach dem Datum um", True), ("Geh die Mails nacheinander durch", True),
    ("Lies alle Rechnungen und trag die Beträge ein", True), ("Compare all the laptops and put them into a table", True),
    ("Mach alle Fenster zu", False), ("Ordne alle Fenster nebeneinander", False), ("Zeig mir alle Tabs", False), ("Öffne Spotify", False), ("Alles klar, danke dir", False), ("Lies mir alle neuen Nachrichten vor", False),
    ("Erklär mir, wie das alles funktioniert", False), ("Schreib Tom, dass alle kommen", False), ("Spiel alle Lieder von Queen", False), ("Such mir den Fehler in dieser Datei bitte", False),
    ("Wie prüfe ich, ob alle Dateien da sind?", False), ("Öffne Word und schreib Hallo, dann speicher es", False)])
def test_klingt_nach_mehreren_schritten(satz, ja):
    assert klingt_lang(satz) is ja


def test_kurzer_auftrag_kostet_nichts_dazu(d):
    sagen(d, "Wer hat das Penizillin entdeckt?")
    assert d.claude.auftraege == ["Wer hat das Penizillin entdeckt?"] and zeilen(d) == [] and d.dauer.stand.ziel == "" and not d.dauer.dran and d.mund.gesagt == ["Erledigt."]


def test_er_merkt_es_selbst_sagt_es_kurz_und_bleibt_dran(d):
    """Claude meldet den Plan in der ersten Antwort, hört nach dem ersten Schritt auf, und der Rest kommt trotzdem."""
    antworten(d, [stand(PLAN)], at.text("Flüge gefunden."), [stand(PLAN[1:], PLAN[:1])], [stand([], PLAN, fertig=True)], [stand([], PLAN, fertig=True)], at.text("Drei Flüge stehen in der Tabelle, der billigste kostet 540 Franken."))
    sagen(d, SATZ)
    assert d.claude.auftraege[0].startswith(SATZ) and "Hinweis des Programms" in d.claude.auftraege[0] and len(d.claude.auftraege) == 2
    assert d.mund.gesagt == ["Das dauert etwas, 3 Schritte. Zuerst: Flüge suchen.", "Drei Flüge stehen in der Tabelle, der billigste kostet 540 Franken."]
    assert zeilen(d) == ["1 von 3: Flüge suchen", "2 von 3: Preise vergleichen", ""] and not d.zettel.zettel  # der Merkzettel ist wieder weg
    assert "Durchgang 2" in d.claude.auftraege[1] and "Offen:\n- Flüge suchen" in d.claude.auftraege[1] and "PERSISTENT" not in d.claude.auftraege[1] and "LANGER" not in d.claude.auftraege[1]
    assert "Sehen Sie jetzt am Ergebnis selbst nach" in d.claude.zurueck or "Schliessen Sie mit einem Satz" in d.claude.zurueck
    assert [v[1] for v in d.hirn.verlauf] == [SATZ] and not d.dauer.dran and d.dauer.pausiert() is None


def test_am_schluss_sieht_er_einmal_selbst_nach(d):
    gesehen = []
    antworten(d, [stand(PLAN)], [stand([], PLAN, fertig=True)], [stand([], PLAN, fertig=True)], at.text("Alles da."))
    alt = d.claude.stream
    d.claude.stream = lambda messages, **kw: (gesehen.append(str(messages[-1]["content"])), alt(messages, **kw))[1]
    bilder = d.werkzeuge.augen.bilder
    sagen(d, SATZ)
    assert "selbst nach" in gesehen[2] and "image" in gesehen[2] and "Schliessen Sie mit einem Satz" in gesehen[3] and d.werkzeuge.augen.bilder == bilder + 2 and len(d.claude.auftraege) == 1


def test_nur_zwei_handgriffe_brauchen_kein_nachsehen():
    x = Dauerauftrag(None, threading.Event())
    x._spuerbar = True
    assert not x.soll_nachsehen([], ["a", "b"], []) and x.soll_nachsehen([], ["a", "b", "c"], []) and not x.soll_nachsehen([], ["a", "b", "c"], [])


def test_claudes_eigener_satz_geht_vor(d):
    from dirigent.satzstrom import Satzstrom
    d.strom = Satzstrom(lambda s: None)
    d.strom.beginne(True)
    d.strom.nachricht()
    d.strom.stueck("Ich vergleiche zuerst die Preise, das dauert ein paar Minuten.")
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    assert d.mund.gesagt == ["Ich vergleiche zuerst die Preise, das dauert ein paar Minuten."] and d.werkzeuge.gerade.angekuendigt
    assert d.strom.rest("Ich vergleiche zuerst die Preise, das dauert ein paar Minuten.") == ""  # und nie zweimal
    d.dauer.melde(PLAN[1:], PLAN[:1])
    assert len(d.mund.gesagt) == 1


def test_kuendigt_er_es_an_schweigt_der_hinweis_auf_die_wartezeit(d):
    d._dauert_gesagt = False
    d.dauert_es("Das dauert etwas.")
    assert d._dauert_gesagt is True


def test_unerwartet_lang_erinnert_das_programm_einmal(d, monkeypatch):
    d.dauer.beginne("Räum das auf")
    d.lang._erinnert, d.lang._seit = False, time.monotonic() - 50
    d.werkzeuge.getan = ["klick"] * 7
    text = lambda: str(d.werkzeuge.runde([at.ruf("wische")])[0]["content"])  # noqa: E731
    assert "Hinweis des Programms" not in text()
    d.werkzeuge.getan = ["klick"] * 8
    assert "`stand`" in text() and "Hinweis des Programms" not in text()


def test_die_zeitgrenze_ist_nicht_mehr_das_ende(d):
    from dirigent.hirn import Ergebnis
    folge = iter([Ergebnis("grenze", "Ich habe nach 5 Minuten aufgehört, weil ein Auftrag auf dem Abo nicht länger dauern darf.", 20, 0.0, 300.0), Ergebnis("fertig", "Fertig sortiert.", 9, 0.0, 90.0)])
    gesehen = []
    d.hirn.auftrag = lambda t, markierung=None: (gesehen.append(t), next(folge))[1]
    d.hirn.verlauf = []
    d._auftrag_mit_taste = True
    e = d._an_hirn("Räum meine Fotos auf")
    assert (e.art, e.text, e.runden, e.sekunden) == ("fertig", "Fertig sortiert.", 29, 390.0) and gesehen[0] == "Räum meine Fotos auf" and "aufgehört" in gesehen[1]
    assert d.mund.gesagt == ["Das dauert länger, ich bleibe dran."]


@pytest.mark.parametrize("taste", [True, False])
@pytest.mark.parametrize("art, text", [("grenze", "Ich habe nach 80 Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. Sagen Sie mir, wie es weitergehen soll."), ("fehler", "Das Abo-Kontingent ist gerade aufgebraucht.")])
def test_alles_getan_im_selben_durchgang_klingt_nie_nach_scheitern(d, taste, art, text):
    """Er meldete "fertig" und stiess gleich danach an eine Grenze: Dann ist nichts mehr zu tun, und eine Frage gibt es auch nicht."""
    from dirigent.hirn import Ergebnis

    def auftrag(t, markierung=None):
        d.dauer.melde(PLAN)
        d.dauer.melde([], PLAN, fertig=True)
        d.hirn.verlauf = [(time.monotonic(), t, f"(nicht fertig: {text})")]
        return Ergebnis(art, text, 81, 0.0, 85.0)
    d.hirn.auftrag = auftrag
    sagen(d, "Mal ein Haus" if taste else "Morph, mal ein Haus", taste=taste)
    assert d.mund.gesagt[-1] == "Es ist alles erledigt, 3 Schritte." and not any("dranbleiben" in s or "bleibe dran" in s or "aufgehört" in s or "aufgebraucht" in s for s in d.mund.gesagt)
    assert d.hirn.verlauf[-1][2] == "Es ist alles erledigt, 3 Schritte." and d.dauer.pausiert() is None


@pytest.mark.parametrize("taste, art, text", [(False, "grenze", "Ich habe nach 80 Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. Sagen Sie mir, wie es weitergehen soll."),
                                              (False, "fehler", "Claude Code brach ab, ohne fertig zu werden: ohne Meldung"), (True, "fehler", "Das Abo-Kontingent ist gerade aufgebraucht. Ab 18:00 Uhr geht es wieder.")])
def test_fehlte_nur_noch_das_nachsehen_sagt_er_genau_das(d, taste, art, text):
    """Alles getan und gemeldet, das Programm bat ihn noch nachzusehen, und dabei kam die Grenze: Auch das ist kein Scheitern und braucht keine Frage, ob er dranbleiben soll."""
    from dirigent.hirn import Ergebnis

    def auftrag(t, markierung=None):
        d.dauer.melde(PLAN)
        assert d.dauer.soll_nachsehen([], PLAN, [])
        d.dauer.melde([], PLAN)
        d.hirn.verlauf = [(time.monotonic(), t, f"(nicht fertig: {text})")]
        return Ergebnis(art, text, 81, 0.0, 85.0)
    d.hirn.auftrag = auftrag
    sagen(d, "Mal ein Haus" if taste else "Morph, mal ein Haus", taste=taste)
    satz = "Getan ist es, aber am Ergebnis nachgesehen habe ich nicht mehr."
    assert d.mund.gesagt[-1] == satz and not any("dranbleiben" in s or "aufgehört" in s for s in d.mund.gesagt) and d.hirn.verlauf[-1][2] == satz and d.dauer.pausiert() is None


AUFGEHOERT, LEER = "Ich habe nach 80 Aktionen aufgehört, weil ein Auftrag höchstens so viele haben darf. Sagen Sie mir, wie es weitergehen soll.", "Das Abo-Kontingent ist gerade aufgebraucht. Ab 18:00 Uhr geht es wieder."


def bricht_ab(d, art, text):
    """Der nachgebaute Claude tut alles, was er vorhat, und dann endet der Durchgang so."""
    from dataclasses import replace
    wirklich = d.hirn.auftrag
    d.hirn.auftrag = lambda t, markierung=None: replace(wirklich(t, markierung=markierung), art=art, text=text)


def taste(k): return at.ruf("key", text=k)


@pytest.mark.parametrize("art, text", [("grenze", AUFGEHOERT), ("fehler", LEER)])
@pytest.mark.parametrize("meldungen", [[stand(PLAN), stand([], PLAN, fertig=True)], [stand([], ["Flüge suchen"])], [stand([], ["Flüge suchen"], fertig=True)]], ids=["bessert_nach", "zwischenstand", "fertig"])
@pytest.mark.parametrize("danach", [[taste("ctrl+z"), taste("Down")], [at.ruf("klick_element", name="Gibt es nicht")]], ids=["zwei", "vergeblich"])
def test_arbeitete_er_nach_der_meldung_weiter_gilt_sie_nicht_mehr(d, art, text, meldungen, danach):
    """Beim Nachsehen fand er etwas, das noch nicht stimmte, und mitten im Nachbessern war Schluss: Dann ist es nicht erledigt, und es bleibt liegen, damit er dort weitermachen kann."""
    antworten(d, *meldungen, *danach, at.text("..."))
    bricht_ab(d, art, text)
    sagen(d, "Morph, " + SATZ, taste=False)
    satz = " ".join(d.mund.gesagt)
    assert text in satz and satz.endswith("Soll ich dranbleiben?") is (art == "grenze") and "erledigt" not in satz and "Getan ist es" not in satz
    assert d.dauer.pausiert().erledigt == list(d.dauer.stand.erledigt) != [] and d.lang.blieb_liegen()


def test_auch_nach_mehr_als_sechzig_handgriffen_merkt_er_dass_noch_etwas_folgte(d):
    """So viele Zeilen behält er davon (taten.ROH_MERKT), und an die Grenze stösst gerade, wer viel tut: Gezählt wird darum für sich."""
    antworten(d, [taste("Down")] * 65, stand([], ["Flüge suchen"], fertig=True), taste("ctrl+z"), at.text("..."))
    bricht_ab(d, "grenze", AUFGEHOERT)
    sagen(d, "Morph, " + SATZ, taste=False)
    assert len(d.werkzeuge.getan) == 60 and AUFGEHOERT in d.mund.gesagt and d.dauer.pausiert() is not None


def test_das_hauptprogramm_sagt_ihm_wie_viele_handgriffe_es_sind():
    import inspect

    from dirigent.__main__ import Dirigent
    assert "self.dauer.angesetzt = lambda: self.werkzeuge.angesetzt" in inspect.getsource(Dirigent.__init__)


@pytest.mark.parametrize("danach", [[], [at.ruf("screenshot")], [at.ruf("scroll", coordinate=[500, 400], scroll_direction="down", scroll_amount=3)]], ids=["nichts", "bild", "rollt"])
def test_sah_er_danach_nur_noch_hin_ist_es_getan(d, danach):
    antworten(d, stand([], ["Flüge suchen"], fertig=True), *danach, at.text("..."))
    bricht_ab(d, "grenze", AUFGEHOERT)
    sagen(d, "Morph, " + SATZ, taste=False)
    assert d.mund.gesagt[-1] == "Es ist alles erledigt, 1 Schritt." and d.dauer.pausiert() is None


def test_nach_dem_abbruch_beim_nachbessern_macht_er_mit_bleib_dran_dort_weiter(d):
    antworten(d, stand([], ["Flüge suchen"], fertig=True), taste("ctrl+z"), at.text("..."))
    wirklich = d.hirn.auftrag
    bricht_ab(d, "fehler", LEER)
    sagen(d, "Morph, " + SATZ, taste=False)
    gesehen = []
    d.hirn.auftrag = lambda t, markierung=None: (gesehen.append(t), wirklich(t, markierung=markierung))[1]
    antworten(d, stand([], ["Flüge suchen"], fertig=True), at.text("Jetzt stimmt die Tabelle."))
    sagen(d, "Bleib dran")
    assert "Offen gemeldet ist nichts mehr" in gesehen[0] and "- Flüge suchen" in gesehen[0] and d.mund.gesagt[-1] == "Jetzt stimmt die Tabelle." and d.dauer.pausiert() is None


@pytest.mark.parametrize("text, runden", [("Ich habe nach 9 Runden aufgehört, weil die Kostengrenze je Auftrag erreicht ist: 1.02 von 1.00 Dollar.", 9), ("Tagesgrenze", 0)])
def test_kostengrenzen_bleiben_grenzen(d, text, runden):
    from dirigent.hirn import Ergebnis
    d.hirn.auftrag = lambda t, markierung=None: Ergebnis("grenze", text, runden)
    d._auftrag_mit_taste = True
    assert d._an_hirn("Räum auf").text == text and d.dauer.ergebnisse == []


# -- ohne Sprechtaste ----------------------------------------------------------------------------------------------------------------
def test_ohne_taste_fragt_er_erst_am_ende_und_ja_genuegt(d):
    antworten(d, [stand(PLAN)], at.text("Die Flüge habe ich."), [stand([], PLAN, fertig=True)], [stand([], PLAN, fertig=True)], at.text("Alles in der Tabelle."))
    sagen(d, f"Morph, {SATZ}", taste=False)
    assert d.mund.gesagt[-1].startswith("Es ist noch nicht alles fertig") and len(d.claude.auftraege) == 1  # nie eine Frage davor
    d.alltag.stimme_fertig()
    sagen(d, "Ja, genau", taste=False)
    assert d.mund.gesagt[-1] == "Alles in der Tabelle." and len(d.claude.auftraege) == 2 and "Preise vergleichen" in d.claude.auftraege[1]


# -- ein Weg, wie auch immer man es sagt ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, ziel", [("Benenn die Fotos um und bleib dran", None), ("Such die Rechnung und zieh das durch", None), ("Räum den Ordner auf und mach das ganz fertig", None), ("Benenn die Fotos um, bleib dran", None),
                                        ("Such die Rechnung und hör nicht auf, bis du sie hast", None), ("Langer Auftrag: such die Rechnung", "such die Rechnung"), ("Bleib dran: such die Rechnung", "such die Rechnung")])
def test_alle_saetze_fuers_dranbleiben_wirken_gleich(d, satz, ziel):
    antworten(d, at.text("Das konnte ich nicht finden."), at.text("Gefunden."))
    sagen(d, satz)
    assert len(d.claude.auftraege) == 2 and d.claude.auftraege[0].startswith(ziel or satz) and "dass Sie dranbleiben" in d.claude.auftraege[0] and "anderen Weg" not in d.mund.gesagt[-1]
    assert d.mund.gesagt[-1] == "Gefunden." and not d.persistent() and not any("PERSISTENT" in a or "LANGER" in a for a in d.claude.auftraege) and [v[1] for v in d.hirn.verlauf] == [ziel or satz]


def test_dranbleiben_hat_grenzen_nur_der_persistent_modus_nicht(d):
    d.dauer.durchgaenge = 3
    antworten(d, *[x for n in range(9) for x in ([stand([f"s{n}", "b"])], at.text("Weiter."))])
    sagen(d, "Räum die Fotos auf und hör nicht auf, bis es fertig ist")
    assert len(d.claude.auftraege) == 3 and "Nach 3 Durchgängen ist Schluss" in d.mund.gesagt[-1] and "Soll ich weitermachen?" in d.mund.gesagt[-1] and d.alltag.angebot[1] == "Bleib dran"


def test_bleib_dran_im_selben_satz_gilt_auch_mit_dem_weckwort_aber_ohne_die_rechte_der_taste(d):
    """Das Ja des Nutzers vom 22.12. (Beispiel 13): Ohne Taste gilt es für den laufenden Auftrag. Ein langer Auftrag aus dem Nichts braucht sie weiter."""
    antworten(d, at.text("Das konnte ich nicht finden."), at.text("Gefunden."))
    sagen(d, "Morph, such die Rechnung und bleib dran", taste=False)
    assert len(d.claude.auftraege) == 2 and d._auftrag_mit_taste is False
    sagen(d, "such die Rechnung und bleib dran", taste=False)  # nicht an ihn gerichtet
    sagen(d, "Morph, langer Auftrag: lösch alles", taste=False)
    assert len(d.claude.auftraege) == 2 and "Soll ich das tun?" in d.mund.gesagt[-1]


def test_nach_einem_neustart_macht_langer_auftrag_weiter_dort_weiter(d, tmp_path):
    antworten(d, [stand(PLAN[1:], PLAN[:1])], *[at.text("Weiter.")] * 5)
    sagen(d, SATZ)
    assert "komme nicht weiter" in d.mund.gesagt[-1] and d.dauer.pausiert().offen == PLAN[1:]
    d.dauer.stand, d.hirn.verlauf = dauer.Stand(), []  # neu gestartet
    sagen(d, "Bleib dran")
    assert "Gerade läuft nichts" in d.mund.gesagt[-1]
    d.claude.auftraege.clear()
    antworten(d, [stand([], PLAN, fertig=True)], [stand([], PLAN, fertig=True)], at.text("Fertig."))
    sagen(d, "Langer Auftrag weiter")
    assert SATZ in d.claude.auftraege[0] and "Offen:\n- Preise vergleichen" in d.claude.auftraege[0] and d.mund.gesagt[-1] == "Fertig." and d.dauer.pausiert() is None and not (tmp_path / "l.json").exists()
    sagen(d, "Langer Auftrag weiter")
    assert "keinen angehaltenen" in d.mund.gesagt[-1]


def test_die_ganze_liste_auf_dem_merkzettel_erst_ab_drei_schritten(d):
    gesehen = []
    d.dauer.beginne("x")
    for offen in (["a", "b"], PLAN):
        d.dauer.melde(offen)
        gesehen.append([e["text"] for e in d.zettel.zettel.get(dauer.ZETTEL, {"eintraege": []})["eintraege"]])
    assert gesehen == [[], PLAN]


# -- "Bleib dran" ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Bleib dran", "Bleib dran, bis alles fertig ist", "Bleib dran bis es fertig ist", "Gib nicht auf", "Mach weiter, bis alles erledigt ist", "Bleib dran, bis du die Rechnung gefunden hast",
                                  "Lass nicht locker, bis du es hast", "Bleiben Sie dran", "Keep at it", "Keep going until it is done", "Don't give up"])
def test_bleib_dran_ist_kein_neuer_auftrag(satz):
    for s in (satz, f"Morph, {satz}"):
        b = verstehe(s, weckwoerter=["morph"])
        assert b.art == "bleib" and nur_mit_taste(b, True) == ""


@pytest.mark.parametrize("satz, art", [("Bleib dran: Sortier die Fotos", "dauer"), ("Bleib dran und sortier die Fotos", "dauer"), ("Langer Auftrag: räum auf", "dauer"), ("Mach weiter", "weiter"), ("keep going", "weiter"),
                                       ("Bleib dran ist ein guter Slogan", "frei"), ("Gib nicht auf, du schaffst das", "frei"), ("Persistent-Modus an", "persistent"), ("Hör auf", "stopp")])
def test_die_alten_saetze_gelten_weiter(satz, art):
    assert verstehe(satz).art == art


def test_bleib_dran_nach_dem_ende_macht_dort_weiter(d):
    antworten(d, at.text("Die Rechnung konnte ich nicht finden."), at.text("Gefunden, sie liegt im Ordner Steuern."))
    sagen(d, "Such die Rechnung von Digitec")
    sagen(d, "Morph, bleib dran, bis es fertig ist", taste=False)
    assert len(d.claude.auftraege) == 2 and d.claude.auftraege[1].startswith("Such die Rechnung von Digitec") and "Die Rechnung konnte ich nicht finden" in d.claude.auftraege[1] and "«" in d.claude.auftraege[1]
    assert d.mund.gesagt[-1] == "Gefunden, sie liegt im Ordner Steuern." and [v[1] for v in d.hirn.verlauf] == ["Such die Rechnung von Digitec"]
    assert d._auftrag_mit_taste is False  # und die Rechte sind die dieses Satzes


def test_bleib_dran_geht_auch_wenn_nur_ein_durchgang_erlaubt_ist(d):
    d.dauer.durchgaenge = 1
    antworten(d, at.text("Geht nicht."), at.text("Doch."))
    sagen(d, "Mach mir die Übersicht")
    sagen(d, "Bleib dran")
    assert d.mund.gesagt[-1] == "Doch."


def test_bleib_dran_waehrend_er_arbeitet_gilt_ohne_taste_und_gibt_keine_rechte(d):
    d.claude.warte = threading.Event()
    antworten(d, at.ruf("wische"), at.text("Das ging leider nicht, ich konnte nicht speichern."), at.text("Jetzt ist es gespeichert."))
    d.satz("Speicher das als PDF", True)
    d.satz("Morph, bleib dran, bis alles fertig ist", False)
    assert d.lang.bleibt and d._auftrag_mit_taste is True and not d.persistent() and not d.werkzeuge.beharrlich() and d.alltag.vorgemerkt == []
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 2 and d.mund.gesagt[-1] == "Jetzt ist es gespeichert." and d.buehne.post and any(p.get("text") == "Ich bleibe dran." for p in d.buehne.post)


def test_bleib_dran_erreicht_claude_als_zuruf(d):
    d.lang.bleib()
    d.alltag._bleib = True
    zuruf = d.alltag.zurufe()
    assert len(zuruf) == 1 and "dranbleiben" in zuruf[0] and "Mehr erlaubt ist deswegen nichts" in zuruf[0] and d.alltag.zurufe() == []


def test_im_zimmer_oder_im_fernsehen_gesagt_gilt_es_nicht(d):
    d.k["ohr"]["modus"] = "immer"
    antworten(d, at.text("Fertig."), at.text("Nochmals."))
    sagen(d, "Räum den Desktop auf")
    sagen(d, "Bleiben Sie dran", taste=False)
    assert len(d.claude.auftraege) == 1


def test_bleib_dran_ohne_etwas_davor(d):
    sagen(d, "Bleib dran")
    assert d.claude.auftraege == [] and "Gerade läuft nichts" in d.mund.gesagt[-1]
    sagen(d, "Bleib dran, bis du die Rechnung gefunden hast")  # das nennt ein Ziel: ein Auftrag wie jeder andere
    assert len(d.claude.auftraege) == 1 and "Rechnung" in d.claude.auftraege[0]


def test_ein_fehler_haelt_ihn_mit_bleib_dran_nicht_an(d):
    from dirigent.hirn import Ergebnis
    folge = iter([Ergebnis("fehler", "Claude ist gerade überlastet.", 2), Ergebnis("fehler", "Programmfehler: KeyError. Details im Protokoll.", 1), Ergebnis("fertig", "Geschafft.", 3)])
    gesehen = []

    def auftrag(t, markierung=None):
        gesehen.append(t)
        d.lang.bleib()
        return next(folge)
    d.hirn.auftrag, d._auftrag_mit_taste = auftrag, False
    assert d._an_hirn("Mach das").text == "Geschafft." and len(gesehen) == 3 and "einen anderen Weg" in gesehen[2]


def test_ohne_ausweg_hoert_er_auch_mit_bleib_dran_auf(d):
    from dirigent.hirn import Ergebnis
    n = []

    def auftrag(t, markierung=None):
        n.append(t)
        d.lang.bleib()
        return Ergebnis("fehler", "Claude Code ist nicht angemeldet.")
    d.hirn.auftrag = auftrag
    assert d._an_hirn("Mach das").art == "fehler" and len(n) == 1


def test_persistent_bleibt_bei_einem_programmfehler_nicht_stehen():
    from test_dauer import bau as dauer_bau, erg
    x = dauer_bau([(None, erg("fehler", "Programmfehler: KeyError.")), (None, erg(text="Fertig."))])
    x.grenzenlos = lambda: True
    assert x.lauf("x", modus=True) == ("fertig", "Fertig.") and "anderen Weg" in x.gesehen[1]
    x = dauer_bau([(None, erg("fehler", "Programmfehler: KeyError."))] * 9)
    x.grenzenlos = lambda: True
    assert x.lauf("x", modus=True)[0] == "fehler" and len(x.gesehen) == dauer.PROGRAMMFEHLER_MAX  # aber nicht ewig


def test_ein_zuruf_schaltet_den_persistenten_auftrag_nicht_aus(d):
    d.k.werte.setdefault("dauer", {})["immer"] = True
    d.claude.warte = threading.Event()
    antworten(d, [stand(["a", "b"])], at.text("Teil eins."), [stand([], ["a", "b"], fertig=True)], at.text("Alles."))
    d.satz("Mach a und b", True)
    d.satz("Morph, nimm auch den Ordner Rechnungen", False)
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 2 and d.mund.gesagt[-1] == "Alles." and d._auftrag_mit_taste is False and not d.werkzeuge.beharrlich()


def test_mach_weiter_nach_der_maus_nimmt_den_plan_wieder_auf(d):
    from dirigent.hirn import Ergebnis
    folge, gesehen = iter([Ergebnis("gestoppt", "Sie haben die Maus", 3), Ergebnis("fertig", "Fertig.", 2)]), []

    def auftrag(t, markierung=None):
        gesehen.append(t)
        if len(gesehen) == 1:
            d.dauer.melde(PLAN[1:], PLAN[:1])
        else:
            d.dauer.melde([], PLAN, fertig=True)
        e = next(folge)
        d.hirn.verlauf = [(time.monotonic(), t if len(gesehen) == 1 else "x", e.text)]
        return e
    d.hirn.auftrag = auftrag
    sagen(d, "Mach mir die Übersicht der Flüge")
    assert d.dauer.pausiert().offen == PLAN[1:] and len(gesehen) == 1
    sagen(d, "Mach weiter")
    assert len(gesehen) == 2 and gesehen[1].startswith("Mach mir die Übersicht der Flüge") and "Offen:\n- Preise vergleichen" in gesehen[1] and d.mund.gesagt[-1] == "Fertig." and d.dauer.pausiert() is None


def test_von_seiner_frage_hoert_man_nichts_zweimal(d):
    from dirigent.satzstrom import Satzstrom
    from dirigent.hirn import Ergebnis
    d.strom = Satzstrom(lambda s: d.mund.gesagt.append(s))
    text = "Die Flüge habe ich. Economy oder Business?"

    def auftrag(t, markierung=None):
        if d.dauer.ergebnisse:
            d.dauer.melde([], PLAN, fertig=True)
            return Ergebnis("fertig", "Fertig.", 1)
        d.strom.beginne(True)
        d.strom.nachricht()
        d.dauer.melde(PLAN[1:], PLAN[:1])
        d.strom.nachricht()
        d.strom.stueck(text)
        return Ergebnis("fertig", text, 1)
    d.hirn.auftrag, d.hirn.verlauf, d._auftrag_mit_taste = auftrag, [], True
    assert d._an_hirn("Mach mir die Übersicht").text == "Fertig."
    assert " ".join(d.mund.gesagt[1:]) == text


# -- "Was machst du gerade?" ----------------------------------------------------------------------------------------------------------
def test_was_machst_du_gerade_sofort_ohne_claude_und_ohne_zu_stoeren(d):
    d.claude.warte = threading.Event()
    d.satz("Such Flüge", True)
    d.satz("Was machst du gerade?", True)
    assert d.mund.gesagt[-1].startswith("Ich arbeite an «Such Flüge», seit")
    d.dauer.melde(PLAN[1:], PLAN[:1])
    d.mund.gesagt.clear()
    for satz in ("Was machst du gerade?", "Wie weit bist du?"):
        d.satz(satz, True)
        assert d.mund.gesagt[-1].startswith("Schritt 2 von 3: Preise vergleichen. Ich bin seit") and d.beschaeftigt() and not d.alltag.vorgemerkt
    d.satz("What are you working on?", True)
    assert d.mund.gesagt[-1].startswith("Step 2 of 3: Preise vergleichen.")
    d.dauer.melde([], PLAN, fertig=True)
    d.claude.warte.set()
    fertig(d)
    assert d.claude.auftraege == ["Such Flüge"]


def test_ein_gewoehnlicher_auftrag_zeigt_jeden_handgriff_und_nennt_den_letzten(d):
    d.claude.warte = threading.Event()
    d.satz("Such Flüge", True)
    d.werkzeuge.runde([at.ruf("webseite", url="https://www.swiss.com/buchen?name=geheim")])
    d.werkzeuge.runde([at.ruf("left_click", True, coordinate=[10, 10]), at.ruf("type", True, text="mein Geheimnis")])
    assert zeilen(d) == ["öffnet swiss.com", "klickt", "tippt"]  # nie die ganze Adresse, nie den Text
    d.satz("Was machst du gerade?", True)
    assert d.mund.gesagt[-1].startswith("Ich arbeite an «Such Flüge», seit") and d.mund.gesagt[-1].endswith("Zuletzt: in «Text» etwas eingetippt.") and "Geheimnis" not in d.mund.gesagt[-1]
    d.werkzeuge.taten = type("Taten", (), {"letzte": lambda s: "x", "beschreibe": lambda s, t: "Word nach links gelegt"})()  # taten.py (v9-ohnemodi) sagt es schöner
    d.satz("Was machst du gerade?", True)
    assert d.mund.gesagt[-1].endswith("Zuletzt: Word nach links gelegt.")
    d.claude.warte.set()
    fertig(d)
    assert zeilen(d)[-1] == ""


def test_denkt_er_gruendlicher_als_sonst_steht_es_unter_der_figur(d):
    sagen(d, "Überleg gut und sag mir, was heute wichtig ist")
    assert zeilen(d) == ["denkt gründlich nach", ""]
    d.buehne.post.clear()
    sagen(d, "Wer hat das Penizillin entdeckt?")
    assert zeilen(d) == []


def test_gerade_zaehlt_mit_dem_was_auf_den_nutzer_wartet():
    post = []
    g = Gerade(post.append)
    g.plan(["c", "d"], ["a"], ["b"])
    assert g.zeile() == "3 von 4: c" and post == [{"art": "stand", "text": "3 von 4: c"}]
    g.plan(["c", "d"], ["a"], ["b"])
    assert len(post) == 1  # nur Änderungen
    g.plan([], ["a", "c", "d"], ["b"])
    g.ende()
    assert [p["text"] for p in post] == ["3 von 4: c", ""] and g.satz() == ""
    g.plan(["nur das"])
    assert g.zeile() == "nur das"
    g.plan(["Die Rechnungen aus dem Ordner Steuern in die Tabelle übertragen", "b"])
    assert len(g.zeile()) <= 40 and g.zeile().endswith("…") and "Steuern" in g.satz()  # unter der Figur kurz, gesprochen ganz


# -- Fragen nebenbei --------------------------------------------------------------------------------------------------------------------
def test_eine_frage_haelt_die_arbeit_nicht_auf_und_die_antwort_braucht_kein_weckwort(d):
    d.dauer.beginne("x")
    d.arbeit = threading.Thread(target=(ende := threading.Event()).wait, args=(8,), daemon=True)
    d.arbeit.start()
    text = d.werkzeuge.runde([stand(PLAN, fragen=[{"frage": "Economy oder Business?", "vorauswahl": "Economy"}])])[0]["content"]
    assert "Warten Sie nicht" in text and d.mund.gesagt[-1] == "Eine Frage nebenbei: Economy oder Business? Ich nehme sonst: Economy."
    d.werkzeuge.runde([stand(PLAN, fragen=[{"frage": "Economy oder Business?", "vorauswahl": "Economy"}])])
    assert sum("Economy oder" in s for s in d.mund.gesagt) == 1  # dieselbe Frage nur einmal
    d.alltag.stimme_fertig()
    d._wach_bis = time.monotonic() + 5  # ohne Ohr setzt es hier niemand
    d.satz("Nein, lieber Business", False)
    assert not d.stopp.is_set() and d.beschaeftigt()  # eine Antwort, kein "halt an"
    e = d.werkzeuge.runde([at.ruf("wische")])[0]["content"]
    assert "lieber Business" in e and d.werkzeuge.zuruf_code in e and d.alltag.vorgemerkt == []
    ende.set()


def test_egal_auf_eine_frage_bricht_nichts_ab(d):
    d.dauer.beginne("x")
    d.arbeit = threading.Thread(target=(ende := threading.Event()).wait, args=(8,), daemon=True)
    d.arbeit.start()
    d._frage_nebenbei("Economy oder Business?", "Economy")
    d.alltag.stimme_fertig()
    d._wach_bis = time.monotonic() + 5
    d.satz("Egal", False)
    assert not d.stopp.is_set() and "Egal" in str(d.alltag.zurufe())
    d.satz("Vergiss es", True)  # danach heisst es wieder, was es immer heisst
    assert d.stopp.is_set()
    ende.set()


def test_hoert_claude_mit_einer_frage_auf_geht_der_rest_weiter(d):
    antworten(d, [stand(PLAN)], at.text("Economy oder Business?"), [stand([], PLAN, fertig=True)], [stand([], PLAN, fertig=True)], at.text("Fertig, in Economy."))
    sagen(d, SATZ)
    assert "Economy oder Business?" in d.mund.gesagt and d.mund.gesagt[-1] == "Fertig, in Economy." and "Ihre Frage hat der Nutzer gehört" in d.claude.auftraege[1]


# -- Rechte ------------------------------------------------------------------------------------------------------------------------------
def test_ein_langer_auftrag_aendert_keine_karte_solange_der_nutzer_da_ist(d):
    d._auftrag_mit_taste, d._zuletzt_da = True, time.monotonic()
    d.k["freigabe"]["countdown_nur_mit_taste"] = True
    davor = (d.nur_karte(), d.streng(), d.werkzeuge.beharrlich())
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    assert d.dauer.selbst and (d.nur_karte(), d.streng(), d.werkzeuge.beharrlich()) == davor == (False, False, False)
    d._zuletzt_da -= 200  # niemand mehr da: Dann wartet alles auf ihn
    assert d.nur_karte() and d.streng()


def test_ein_nein_gilt_fuer_den_ganzen_langen_auftrag(d):
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    d.dauer.nein("Klick", "chrome.exe")
    assert "schon nicht freigegeben" in d.dauer.schon_nein("Klick", "chrome.exe") and d.nur_karte()
    d.dauer.lass()
    assert d.dauer.schon_nein("Klick", "chrome.exe") == ""


def test_der_angehaltene_lange_auftrag_ueberlebt(d, tmp_path):
    d.dauer.stand = dauer.Stand(ziel="Räum die Downloads auf", offen=["b"], erledigt=["a"])
    d.dauer._gemeldet = True
    d.dauer._sichere()
    antworten(d, [stand(PLAN)], [stand([], PLAN, fertig=True)], [stand([], PLAN, fertig=True)], at.text("Fertig."))
    sagen(d, SATZ)
    assert d.dauer.pausiert().ziel == "Räum die Downloads auf" and "Räum die Downloads" in (tmp_path / "l.json").read_text(encoding="utf-8") and SATZ not in (tmp_path / "l.json").read_text(encoding="utf-8")


def test_stopp_beendet_auch_den_langen(d):
    d.claude.warte = threading.Event()
    antworten(d, [stand(PLAN)], at.text("Teil eins."), at.text("Teil zwei."))
    d.satz(SATZ, True)
    ende = time.monotonic() + 5
    while not d.claude.auftraege and time.monotonic() < ende:  # erst wenn er wirklich dran ist: Auf einem vollen Rechner kam der Stopp sonst davor
        time.sleep(0.005)
    d.satz("Stopp", True)
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 1 and not d.dauer.dran and d.werkzeuge.gerade.zeile() == ""


def test_lokal_ablauf_und_chat_bleiben_wie_sie_sind(d):
    d.weg = "lokal"
    sagen(d, SATZ)
    assert d.claude.auftraege == [SATZ] and not d.dauer.nimmt_stand
    d.weg = "api"
    d._ablauf_laeuft = True
    assert not d.lang._kann()


def test_was_auf_den_nutzer_wartet_steht_am_schluss_auf_dem_merkzettel(d):
    antworten(d, [stand(PLAN)], [stand([], PLAN[:1], wartet=["Mail an Tom", "Login bei Swiss"], fertig=True)], [stand([], PLAN[:1], wartet=["Mail an Tom", "Login bei Swiss"], fertig=True)], at.text("Zwei Dinge brauche ich von Ihnen."))
    sagen(d, SATZ)
    assert [e["text"] for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]] == ["Flüge suchen", "⏳ Mail an Tom", "⏳ Login bei Swiss"]


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_neue_saetze_nennen_keinen_modus(sprache):
    texte.setze(sprache)
    for schluessel in [k for k in texte.TEXTE if k.startswith(("lang.", "gerade."))] + ["hilfe.dauer", "blase.bleib"]:
        assert not any(w in texte.T(schluessel).lower() for w in ("modus", "mode", "persistent", "langer auftrag", "long task")), schluessel


# -- kurz bleibt kurz (24.12.: Für zwei, drei Klicks und beim Führen kamen Ansage, Merkzettel und Prüfrunde) -------------------------------
@pytest.fixture
def kurz(d, monkeypatch):
    monkeypatch.setattr(dauer, "SPUERBAR_S", 20.0)
    d.dauer.uhr = lambda: kurz_uhr[0]
    kurz_uhr[0] = 1000.0
    d.dauer.getan = lambda: len(d.werkzeuge.getan)
    d.zettel.anschliessen(d.buehne, d.werkzeuge, d.dauer)
    return d


kurz_uhr = [1000.0]


def test_ein_plan_fuer_drei_klicks_macht_keinen_umstand(kurz):
    """Claude meldet Schritte, tut sie und schliesst, ohne sie abzuhaken: ein Satz, ein Durchgang, kein Zettel, keine Frage."""
    d = kurz
    klick = lambda: at.ruf("left_click", True, coordinate=[10, 10])  # noqa: E731
    antworten(d, [stand(PLAN), klick()], [klick(), klick()], at.text("Die Tabelle steht."))
    sagen(d, "Mach das bitte")
    assert d.mund.gesagt == ["Die Tabelle steht."] and len(d.claude.auftraege) == 1 and not d.zettel.zettel and not d.lang.frage
    assert d.dauer.pausiert() is None and not d.dauer.dran and "1 von 3: Flüge suchen" in zeilen(d)  # unter der Figur steht es trotzdem


def test_auch_abgehakt_ohne_pruefrunde(kurz):
    d = kurz
    antworten(d, [stand(PLAN)], [stand([], PLAN, fertig=True)], at.text("Alles da."))
    sagen(d, "Mach das bitte")
    assert d.mund.gesagt == ["Alles da."] and len(d.claude.auftraege) == 1 and "selbst nach" not in d.claude.zurueck


def test_hoert_er_mittendrin_auf_geht_auch_ein_kurzer_weiter(kurz):
    d = kurz
    antworten(d, [stand(PLAN)], at.text("Flüge gefunden."), [stand([], PLAN, fertig=True)], at.text("Alles da."), at.text("Alles da."))
    sagen(d, "Mach das bitte")
    assert len(d.claude.auftraege) == 2


def test_die_ansage_kommt_wenn_es_wirklich_dauert_und_sagt_wie_weit_er_ist(kurz):
    d = kurz
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    d.dauer.takt()
    assert not d.mund.gesagt and not d.zettel.zettel
    d.dauer.melde(PLAN[1:], PLAN[:1])
    kurz_uhr[0] += 21
    d.dauer.takt()
    assert d.mund.gesagt == ["Das dauert noch etwas, 1 von 3 sind erledigt. Jetzt: Preise vergleichen."] and dauer.ZETTEL in d.zettel.zettel
    d.dauer.takt()
    assert len(d.mund.gesagt) == 1


def test_seine_eigene_zeit_zaehlt_nicht(kurz):
    d = kurz
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    d.dauer.fremdzeit = lambda: 60.0  # so lange stand eine Karte da
    kurz_uhr[0] += 70
    d.dauer.takt()
    assert not d.mund.gesagt


def test_claudes_satz_zum_plan_kommt_auch_spaeter_noch_und_nie_der_gedanke_von_jetzt(kurz):
    from dirigent.satzstrom import Satzstrom
    d = kurz
    s = d.strom = Satzstrom(lambda s: None)
    s.beginne(True)
    s.nachricht()
    s.stueck("Ich vergleiche zuerst die Preise.")
    s.aktion("stand")
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    s.nachricht()
    s.stueck("Das Fenster ging nicht auf, ich nehme die Taskleiste.")
    s.aktion("left_click")
    kurz_uhr[0] += 21
    d.dauer.takt()
    assert d.mund.gesagt == ["Ich vergleiche zuerst die Preise."] and s.rest("Ich vergleiche zuerst die Preise.") == ""


def test_schrieb_claude_zum_plan_nichts_sagt_er_nie_einen_gedanken_von_spaeter(kurz):
    from dirigent.satzstrom import Satzstrom
    d = kurz
    s = d.strom = Satzstrom(lambda s: None)
    s.beginne(True)
    s.nachricht()
    s.aktion("stand")
    d.dauer.beginne("x")
    d.dauer.melde(PLAN)
    s.nachricht()
    s.stueck("Das Fenster ging nicht auf, ich nehme die Taskleiste.")
    s.aktion("left_click")
    kurz_uhr[0] += 21
    d.dauer.takt()
    assert d.mund.gesagt == ["Das dauert etwas, 3 Schritte. Zuerst: Flüge suchen."]


def test_beim_fuehren_gibt_es_keinen_plan(kurz):
    d, w = kurz, kurz.werkzeuge
    d.dauer.beginne("Zeig mir, wie das geht")
    w.runde([stand(PLAN)])  # noch vor dem ersten Schritt
    assert d.dauer.selbst
    d.dauer.doch_kurz()  # `fuehre` ruft das
    w.fuehrung.nur_zeigen = True
    assert not d.dauer.selbst and zeilen(d)[-1] == "" and "fuehre" in str(w.runde([stand(PLAN)])[0]["content"]) and not d.dauer.selbst and zeilen(d)[-1] == ""
    kurz_uhr[0] += 300
    d.dauer.takt()
    assert not d.mund.gesagt and not d.zettel.zettel and d.dauer.nimmt_stand


def test_ein_kurzer_auftrag_raeumt_den_zettel_des_angehaltenen_nicht_weg(kurz):
    d = kurz
    d.dauer.beginne("Der lange")
    d.dauer.melde(PLAN)
    kurz_uhr[0] += 30
    d.dauer.takt()
    d.dauer.lass(False)
    d.zettel.beginne("Der kurze")
    d.dauer.beginne("Der kurze")
    d.werkzeuge.runde([stand(["a", "b", "c"])])
    assert [e["text"] for e in d.zettel.zettel[dauer.ZETTEL]["eintraege"]] == PLAN
    d.werkzeuge.getan = ["x"] * 3
    d.dauer.lass()
    assert d.dauer.pausiert().ziel == "Der lange" and dauer.ZETTEL in d.zettel.zettel


def test_der_merkzettel_heisst_wie_sein_satz_nicht_wie_die_anweisung(d):
    """24.12.: Nach dem Warten stand der interne Auftragstext als Titel da."""
    d.dauer.kurz = lambda: d._auftrag_kurz
    d.auftrag("Der Download ist fertig. Der ganze Auftrag war: «x». Machen Sie genau dort weiter.", kurz="Bau mir daraus eine Tabelle")
    fertig(d)
    d.dauer.beginne("Lange Anweisung des Programms")
    d.dauer.melde(PLAN)
    assert d.zettel.zettel[dauer.ZETTEL]["titel"] == "Bau mir daraus eine Tabelle"
