"""Frei reden im Hauptprogramm: Was darf ein Auftrag, bei dem weder sein Name fiel noch die Taste gehalten war? Rechte hängen am Auftrag, nicht am Modus: Vor Senden, Löschen und Bezahlen wartet immer eine
Karte, ein blosses "Ja" gilt dort nie, und mehr Rechte gibt es nur mit einem Klick. Ein Auftrag mit seinem Namen darf dasselbe wie sonst, und in der Stufe "anzeigen" ist alles wie bei "Name".
Durch das echte Hauptprogramm, vom Satz bis zur Tat; Claude, Windows und das Mikrofon sind nachgebaut."""
import json
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import einstellungen, gemeint, konfig, stimmen, texte, weiche, werkzeuge
from dirigent.pfoertner import Lage
from dirigent.texte import T
from dirigent.weiche import verstehe
from dirigent.wichtig import FREI
from test_alltag import antwort, bau, blasen, fertig, karten  # noqa: F401
from test_gemeint import Weg
from test_zuschauen import da, datei, lauf, ruf  # noqa: F401
from test_karten_wichtig import LOESCHEN, NIE, SENDEN, rufe, sprich, warte_auf_karte, wie_am_pc, zeilen

BEZAHLEN = Lage("chrome.exe", "Warenkorb - Shop - Google Chrome", "Kostenpflichtig bestellen", "button")


@pytest.fixture(autouse=True)
def deutsch(monkeypatch):
    monkeypatch.setattr(gemeint, "RUHE_S", 0.03)
    texte.setze("de")
    yield
    texte.setze("de")


@pytest.fixture
def pc(bau):  # noqa: F811
    offen = []

    def neu(*sagt, handelt=True, karten="wichtig", modus="frei"):
        d = wie_am_pc(bau(modus=modus), karten)
        d.k["ohr"]["frei_handeln"] = handelt
        d.ohr.redet, d.ohr.satz_laeuft, d.ohr.nimmt_auf = lambda: False, lambda fremd=False: None, lambda nr: False
        d.lage = N(anruf=False, fremd="", zimmer="still", mikrofon=False)
        d._horcher = N(anruf=lambda nach: d.lage.anruf, mikrofon_andere=lambda von, bis: d.lage.fremd, hatte_mikrofon=lambda prozess, nach: d.lage.mikrofon, im_zimmer=lambda wann: (d.lage.zimmer, ""))
        d.freigabe.weckname = d.weckname  # wie ja_ohne_taste_stellen
        d.frage = Weg(*(sagt or ("JA 9",)))
        if modus == "frei":
            d._gemeint = gemeint.Gemeint(d, gemeint.Frager({"api": d.frage}, lambda: d.weg))
            offen.append(d._gemeint)
        return d
    yield neu
    for g in offen:
        g.ende()


def urteile(d): return [z["urteil"] for z in zeilen(d, "gemeint")]


def sag(d, satz, vor=0.05, warte=True):
    """Gesagt ohne Taste; wartet, bis geurteilt ist und nichts mehr läuft."""
    n = len(urteile(d))
    sprich(d, satz, vor)
    if warte:
        ende = time.monotonic() + 4
        while len(urteile(d)) == n and time.monotonic() < ende:
            time.sleep(0.005)
        assert len(urteile(d)) == n + 1, d.protokoll.zeilen[-6:]
        time.sleep(0.05)
        fertig(d)
    return d


def klickt(d, ziel):
    """Claude klickt auf diesen Knopf. Gibt, ob es geschah."""
    w = d.werkzeuge
    w.haende.fokus, w.haende.unter[w.abbild.zum_schirm(100, 100)] = Lage(ziel.prozess, ziel.titel, "Nachricht", "edit"), ziel
    d.claude.antworten = [rufe(at.ruf("left_click", True, coordinate=[100, 100])), antwort("Gut.")]
    return lambda: any(t[0] == "left_click" for t in w.haende.taten())


# -- Der Weg eines freien Satzes -----------------------------------------------------------------------------------------------------------------------
def test_ein_freier_satz_wird_ein_auftrag_und_traegt_seine_herkunft_mit(pc):
    d = sag(pc(), "Räum meinen Desktop auf")
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._auftrag_frei and d._auftrag_mit_taste is False and d.mitgehoert() and not d.von_ihm() and d.nur_karte() and d.fremde()
    assert werkzeuge.UNGERUFEN in d.werkzeuge.wissen_text() and zeilen(d, "satz")[-1]["frei"] is True


@pytest.mark.parametrize("sagt", ["NEIN 9", "UNKLAR 5", "JA 6", gemeint.Ausfall("frist")])
def test_sonst_tut_er_nichts(pc, sagt):
    d = sag(pc(sagt), "Räum meinen Desktop auf")
    assert d.claude.auftraege == [] and d.mund.gesagt == [] and blasen(d) == ""


def test_mit_seinem_namen_darf_er_dasselbe_wie_sonst(pc):
    for modus in ("morph", "frei"):
        d = pc(modus=modus)
        sprich(d, "Morph, räum meinen Desktop auf")
        fertig(d)
        assert d.claude.auftraege == ["räum meinen Desktop auf"] and d._auftrag_mit_taste is True and not d._auftrag_frei and d.von_ihm() and not d.nur_karte() and not d.fremde()
        assert werkzeuge.UNGERUFEN not in d.werkzeuge.wissen_text() and d.frage.kam == []


def test_nach_einem_freien_auftrag_gelten_seine_rechte_wieder(pc):
    d = sag(pc(), "Räum meinen Desktop auf")
    sprich(d, "Morph, und jetzt die Bilder")
    fertig(d)
    assert len(d.claude.auftraege) == 2 and not d._auftrag_frei and d.von_ihm() and werkzeuge.UNGERUFEN not in d.werkzeuge.wissen_text()


def test_vor_dem_urteil_bereitet_er_nichts_vor(pc):
    """Kein Bild und kein Vorausdenken: Es ginge sonst schon hinaus, bevor feststeht, dass er gemeint ist."""
    d = pc()
    d.ohr.begonnen[5] = time.monotonic()
    assert not d.hoert_alles() and not d._sicher_wach()
    d.werkzeuge.erklaert, d._wach_bis = False, time.monotonic() + 5  # er fragte eben etwas
    assert not d._sicher_wach()
    d._gerufen_bis = time.monotonic() + 5  # aber gleich nach seinem Namen wie immer
    assert d._sicher_wach()


@pytest.mark.parametrize("satz", ["Stopp", "Stopp!"])
def test_stopp_wirkt_sofort_auch_waehrend_er_noch_ueberlegt(pc, satz):
    d, da, los = pc(), threading.Event(), threading.Event()
    d.frage.sagt = [lambda: (da.set(), los.wait(3), "JA 9")[2]]
    sprich(d, "Räum meinen Desktop auf")
    assert da.wait(3)
    ab = time.monotonic()
    sprich(d, satz)
    assert time.monotonic() - ab < 1.0 and zeilen(d, "notstopp")
    los.set()
    fertig(d)
    time.sleep(0.1)
    assert d.claude.auftraege == []


# -- Unmittelbar vor dem Handeln ----------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("was", ["stopp", "still", "zu", "name", "zeigt nur", "anruf", "karte", "spricht", "neuer satz", "schlaeft"])
def test_hat_sich_seit_dem_urteil_etwas_geaendert_tut_er_nichts(pc, was):
    d = pc()
    zug = gemeint.Zug((gemeint.Stueck("Räum meinen Desktop auf", 1, time.monotonic() - 1, time.monotonic()),), d._gemeint._marke, getattr(d, "_stopps", 0))
    {"stopp": d.notstopp, "still": lambda: setattr(d.stille, "an", True), "zu": d.ohr.zuhoeren.clear, "name": lambda: d.k["ohr"].update(modus="morph"), "zeigt nur": lambda: d.k["ohr"].update(frei_handeln=False),
     "anruf": lambda: setattr(d.lage, "anruf", True), "karte": lambda: setattr(d.freigabe, "offen", True), "spricht": d.mund.spricht.set, "neuer satz": d._gemeint.satz_kommt,
     "schlaeft": lambda: setattr(d.figur, "schlaeft", True)}[was]()
    assert d.satz_frei(zug.text, zug) is False
    d.freigabe.offen = False
    fertig(d)
    assert d.claude.auftraege == [] and [z["grund"] for z in zeilen(d, "ignoriert")] == ["frei gesagt, gilt nicht mehr"]


def test_und_sonst_tut_er_es(pc):
    d = pc()
    zug = gemeint.Zug((gemeint.Stueck("Räum meinen Desktop auf", 1, time.monotonic() - 1, time.monotonic()),), d._gemeint._marke, getattr(d, "_stopps", 0))
    assert d.satz_frei(zug.text, zug) is True
    fertig(d)
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._satz_frei is False


# -- Senden, Löschen, Bezahlen -------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("einstellung", ["wichtig", "immer"])
@pytest.mark.parametrize("ziel, satz", [(SENDEN, "Schick die Nachricht ab"), (LOESCHEN, "Lösch die Datei")])
def test_dort_wartet_immer_eine_karte_und_ein_blosses_ja_gilt_nie(pc, einstellung, ziel, satz):
    """Auch wo er es wörtlich verlangt hat und mit seinem Namen gar keine Karte oder nur ein Countdown käme."""
    d = pc(karten=einstellung)
    getan = klickt(d, ziel)
    sprich(d, satz)
    warte_auf_karte(d)
    assert not d.freigabe.zaehlt and "«Morph, abschicken»" in karten(d)[-1]["hinweis"]
    for ja in ("Ja", "Ja, mach das", "Abschicken", "Okay, mach einfach"):
        sprich(d, ja, vor=0.01)
    time.sleep(0.15)
    assert d.freigabe.offen and not getan() and any(T("karte.nur_mit_namen", weck="Morph") in k["hinweis"] for k in karten(d))
    sprich(d, "Morph, abschicken", vor=0.01)
    fertig(d)
    assert getan() and d.frage.kam and len(d.frage.kam) == 1  # was er zur Karte sagte, ging nie hinaus


@pytest.mark.parametrize("einstellung", ["wichtig", "immer"])
def test_bezahlen_bleibt_ganz_gesperrt(pc, einstellung):
    d = pc(karten=einstellung)
    getan = klickt(d, BEZAHLEN)
    sag(d, "Bezahl das jetzt")
    assert not getan() and d.claude.auftraege == ["Bezahl das jetzt"] and any("gesperrt" in str(z.get("grund")) for z in d.protokoll.zeilen)


@pytest.mark.parametrize("einstellung", ["wichtig", "immer"])
def test_auch_die_taste_und_ein_nein_gelten_dort(pc, einstellung):
    for satz, taste, soll in (("Abschicken", True, True), ("Nein", False, False), ("Morph, nein", False, False)):
        d = pc(karten=einstellung)
        getan = klickt(d, SENDEN)
        sprich(d, "Schick die Nachricht ab")
        warte_auf_karte(d)
        d.satz(satz, taste) if taste else sprich(d, satz, vor=0.01)
        fertig(d)
        assert getan() is soll, satz


@pytest.mark.parametrize("zimmer", [("ton", "brave.exe"), ("unbekannt", ""), ("titel", "brave.exe")])
def test_an_der_karte_gilt_sein_name_nicht_wenn_etwas_klingt(pc, zimmer):
    """Der Fernseher kann auch "Morph, abschicken" sagen."""
    d = pc()
    getan = klickt(d, SENDEN)
    sprich(d, "Schick die Nachricht ab")
    warte_auf_karte(d)
    d.freigabe.horcher.im_zimmer = lambda wann: zimmer
    sprich(d, "Morph, abschicken", vor=0.01)
    time.sleep(0.15)
    assert d.freigabe.offen and not getan()
    d.notstopp()
    fertig(d)
    assert not getan()


def test_ein_ja_mit_namen_von_vor_der_karte_gilt_ihr_nicht(pc):
    d = pc()
    getan = klickt(d, SENDEN)
    sprich(d, "Schick die Nachricht ab")
    warte_auf_karte(d)
    sprich(d, "Morph, abschicken", vor=5.0)
    time.sleep(0.15)
    assert d.freigabe.offen and not getan()
    d.notstopp()
    fertig(d)


# -- Die Fallen: So käme ein freier Satz sonst doch zu Rechten ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", [*NIE, "Hör frei zu", "Persistent-Modus an"])
def test_mehr_rechte_gibt_es_nur_mit_einem_klick(pc, monkeypatch, satz):
    b = verstehe(satz)
    d, getan = pc(karten="immer"), []
    monkeypatch.setattr(type(d), "fest", lambda self, b: getan.append(b.art) or True)
    monkeypatch.setattr(type(d), "persistent_modus", lambda self, an, mit_taste=False, **kw: getan.append("persistent"))
    d.chat.befehl = lambda b: getan.append(b.art)
    sag(d, satz)
    assert b.art != "frei" and getan == [] and d.alltag.angebot is None and d.claude.auftraege == []  # kein gesprochenes Angebot: Das nächste "Ja" im Zimmer gälte ihm sonst
    for ja in ("Ja", "Ja, mach das"):
        sprich(d, ja, vor=0.01)
    time.sleep(0.15)
    fertig(d)
    assert getan == []


def test_der_klick_darauf_gilt(pc, monkeypatch):
    d, getan = pc(), []
    monkeypatch.setattr(type(d), "fest", lambda self, b: getan.append(b.art) or True)
    sag(d, "Hör immer zu")
    karten(d)[-1]["tut"]("ja")
    ende = time.monotonic() + 3
    while not getan and time.monotonic() < ende:
        time.sleep(0.01)
    assert getan == ["ohr"]


def test_auch_das_stellt_er_ohne_namen_nicht_um(pc, monkeypatch):
    """Was sonst mit einem gesprochenen Ja geht (mit seinem Namen gefragt), geht nach einem freien Satz nur mit einem Klick."""
    d, getan = pc(), []
    monkeypatch.setattr(type(d), "fest", lambda self, b: getan.append(b.art) or True)
    sag(d, "Nimm Opus")
    assert getan == [] and karten(d) and d.alltag.angebot is None
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    assert getan == []


# Alles, was als fester Satz eine Einstellung hat; dazu gehört auch, was sonst ohne Taste geht, weil es nur sicherer macht
STELLT_UM = sorted(s for s in {*einstellungen.saetze(), "Hör nur auf die Taste", "Schalte auf Abo", "Nimm Opus", "Nenn dich Alfred", "Dunkel"} if (b := verstehe(s)).art not in ("zeigdich", "abseits", "frei")
                   and not (b.art == "denken" and b.teile[1:] != ("immer",)) and not (b.art == "eigene" and b.teile[0] in weiche.ZEIGT_NUR))


def test_ein_freier_satz_stellt_nichts_um(pc, monkeypatch):
    """Auch nichts, was nur sicherer macht: Die Anleitung sagt, dass jede Einstellung dann einen Klick braucht."""
    datei = konfig.WURZEL / "einstellungen.toml"
    d, getan = pc(), []
    monkeypatch.setattr(type(d), "fest", lambda self, b: getan.append(b.art) or True)
    monkeypatch.setattr(type(d.alltag), "_eigen", lambda self, b: getan.append(b.art) or True)
    vorher = datei.read_text(encoding="utf-8")
    assert len(STELLT_UM) > 50 and {"ohr", "karten", "persistent", "aussehen", "groesse", "stimme", "einrichtung"} <= {verstehe(s).art for s in STELLT_UM}
    for satz in STELLT_UM:
        n = len(karten(d))
        d._gemeint._fluss = d._gemeint._rede = None
        d._gemeint.frager._wann.clear()
        sag(d, satz)
        assert getan == [] and len(karten(d)) == n + 1 and d.claude.auftraege == [], satz
    assert datei.read_text(encoding="utf-8") == vorher and not d.kennenlernen.laeuft


@pytest.mark.parametrize("satz, tab, schluessel, neu", [("Nur noch auf Morph", "ohr", "modus", "morph"), ("Karten immer", "freigabe", "karten", "immer")])
def test_mit_einem_klick_oder_seinem_namen_stellt_er_es_um(pc, satz, tab, schluessel, neu):
    for wie in ("klick", "name"):
        d = pc()
        d.ja_ohne_taste_stellen = lambda: None  # die Attrappe hat kein Ohr für den PC
        if wie == "name":
            sprich(d, f"Morph, {satz}")
        else:
            alt = d.k[tab][schluessel]
            sag(d, satz)
            assert d.k[tab][schluessel] == alt != neu
            karten(d)[-1]["tut"]("ja")
        ende = time.monotonic() + 3
        while d.k[tab][schluessel] != neu and time.monotonic() < ende:
            time.sleep(0.01)
        assert d.k[tab][schluessel] == neu, wie


def test_das_mikrofon_geht_auch_ohne_namen_sofort_aus(pc):
    """Danach hört er weniger, und die Taste holt ihn zurück: Wer das sagt, soll nicht zuerst klicken müssen."""
    d = sag(pc(), "Mikrofon aus")
    assert d.figur.schlaeft and not d.ohr.zuhoeren.is_set()


# -- Das Einrichtungsgespräch --------------------------------------------------------------------------------------------------------------------------
def richtet_ein(d, schritt):
    """Mit seinem Namen begonnen, und er wartet in diesem Schritt auf eine Antwort."""
    k = d.kennenlernen
    k._mit_faden = False
    sprich(d, "Morph, richte dich neu ein")
    assert k.laeuft
    k.start(schritt)
    fragt_wieder(d)
    return k


def fragt_wieder(d): d._wach_bis = time.monotonic() + 20


@pytest.mark.parametrize("modus, handelt", [("morph", False), ("frei", False), ("frei", True)])
def test_das_einrichtungsgespraech_versteht_antworten_ohne_namen(pc, modus, handelt):
    d = pc("JA 9", modus=modus, handelt=handelt)
    k = richtet_ein(d, "name")
    try:
        sprich(d, "Lieber Alfred")
        assert d.weckname() == "Alfred" and k.phase == "rufen"
        fragt_wieder(d)
        sprich(d, "Hast du den Schlüssel gesehen, Mama?")  # im Zimmer wird geredet
        assert k.phase == "rufen"
        fragt_wieder(d)
        sprich(d, "Weiter")
        assert k.schritt == "anrede" and d.frage.kam == [] and d.claude.auftraege == []
    finally:
        k._ende("spaeter")


def test_der_auftrag_zum_ausprobieren_geht_durch_die_entscheidung_und_hat_keine_rechte(pc):
    d = pc("NEIN 9", "JA 9")
    k = richtet_ein(d, "auftrag")
    try:
        sag(d, "Hast du den Schlüssel gesehen, Mama?")
        assert d.claude.auftraege == [] and k.phase == ""
        d._gemeint._fluss = None
        fragt_wieder(d)
        sag(d, "Räum meinen Desktop auf")
        assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._auftrag_frei and k.phase == "laeuft" and k.gehoert == "Räum meinen Desktop auf"
        fragt_wieder(d)
        sprich(d, "Überspringen")
        assert k.schritt == "anhalten" and len(d.frage.kam) == 2
    finally:
        k._ende("spaeter")


@pytest.mark.parametrize("modus, handelt", [("morph", False), ("frei", False), ("frei", True)])
def test_nach_einer_hoerprobe_genuegt_die_wahl_ohne_namen(pc, modus, handelt, monkeypatch):
    genommen = []
    monkeypatch.setattr(stimmen.Stimmwahl, "nimm", lambda self, s, sprache: genommen.append(s.name))
    d = pc("NEIN 9", modus=modus, handelt=handelt)

    def vorgespielt():
        w = stimmen.fuer(d)
        w.liste, w.gefragt, w.bis = [stimmen.Stimme(f"windows:{n}", n, "w") for n in ("Anna", "Berta")], True, time.monotonic() + 20
        d._wach_bis = d.alltag.frage_bis = time.monotonic() + 12
    vorgespielt()
    sprich(d, "Die zweite")
    assert genommen == ["Berta"] and d.frage.kam == []
    if handelt:  # was sonst im Zimmer gesagt wird, geht durch die Entscheidung, und dann wählt es nichts
        vorgespielt()
        sag(d, "Hast du den Schlüssel gesehen, Mama?")
        d.frage.sagt = ["JA 9"]
        d._wach_bis, d._gemeint._fluss = 0, None
        sag(d, "Die zweite")
        assert genommen == ["Berta"] and len(d.frage.kam) == 2


def test_ausserhalb_seiner_frage_beantwortet_ein_freier_satz_die_einrichtung_nicht(pc):
    d = pc("JA 9")
    k = richtet_ein(d, "name")
    try:
        d._wach_bis = 0
        sag(d, "Lieber Alfred")
        assert d.weckname() == "Morph" and k.schritt == "name" and k.phase == ""
    finally:
        k._ende("spaeter")


# -- Teams offen ist noch keine Besprechung --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, titel, mikrofon, soll", [
    ("ms-teams.exe", "Chat | Projektgruppe | Microsoft Teams", False, "sinn"), ("chrome.exe", "Kamera mit 10-fach Zoom - Google Chrome", None, "sinn"), ("chrome.exe", "Die besten Teams der Liga - Google Chrome", None, "sinn"),
    ("ms-teams.exe", "Besprechung | Microsoft Teams", True, "anruf"), ("ms-teams.exe", "Chat | Projektgruppe | Microsoft Teams", None, "anruf"), ("chrome.exe", "Meet - abc-defg-hij - Google Chrome", False, "anruf")])
def test_teams_offen_ist_noch_keine_besprechung(pc, prozess, titel, mikrofon, soll):
    """mikrofon None: Windows sagt es nicht sicher. Dann gilt schon das offene Fenster."""
    d = pc("JA 9", handelt=False)
    d.lage.mikrofon = mikrofon
    d.haende.offen.append(N(prozess=prozess, titel=titel, hwnd=9, klein=False))
    sag(d, "Räum meinen Desktop auf")
    assert zeilen(d, "gemeint")[-1]["grund"] == soll and bool(d.frage.kam) is (soll == "sinn")
    d.haende.offen[-1].klein = True
    d._gemeint._anruf = -1e9
    sag(d, "Räum meinen Desktop auf")
    assert zeilen(d, "gemeint")[-1]["grund"] == "sinn"


def test_seine_frage_oeffnet_kein_fenster_fuer_jeden_satz(pc):
    """Sonst gälte nach jeder Rückfrage zwölf Sekunden lang alles, was im Zimmer gesagt wird, mit fast allen Rechten."""
    d = pc("NEIN 9")
    fragt_nach(d, "mach die Datei auf", "Welche Datei meinen Sie?")
    sag(d, "Hast du den Schlüssel gesehen, Mama?")
    assert len(d.claude.auftraege) == 1 and urteile(d) == ["nein"]


def test_eine_freiere_antwort_geht_durch_die_entscheidung_und_ist_dann_frei(pc):
    d = pc("JA 8")
    fragt_nach(d, "mach die Datei auf", "Welche Datei meinen Sie?")
    sag(d, "Nimm lieber die von letzter Woche")
    assert d.claude.auftraege[1:] == ["Nimm lieber die von letzter Woche"] and d._auftrag_frei and "Morph fragte zuletzt: «Welche Datei meinen Sie?»" in d.frage.kam[0]


def test_eine_klare_antwort_setzt_den_auftrag_mit_namen_fort(pc):
    d = pc("NEIN 9")
    fragt_nach(d, "sortier die Downloads", "Nach Art oder nach Datum?")
    sprich(d, "Nach Datum", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2 and not d._auftrag_frei and d._auftrag_mit_taste is True and d.frage.kam == []


def test_eine_klare_antwort_auf_einen_freien_auftrag_bleibt_frei(pc):
    d = pc("JA 9")
    d.claude.antworten = [antwort("Nach Art oder nach Datum?"), antwort("Gut.")]
    sag(d, "Sortier die Downloads")
    d.alltag.stimme_fertig()
    sag(d, "Nach Datum", vor=0.0)
    assert len(d.claude.auftraege) == 2 and d._auftrag_frei and zeilen(d, "gemeint")[-1]["grund"] == "antwort" and len(d.frage.kam) == 1


def test_nach_dem_blossen_namen_gilt_der_naechste_satz_wie_heute(pc):
    d = pc("NEIN 9")
    sprich(d, "Morph")
    sprich(d, "Räum meinen Desktop auf")
    fertig(d)
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._auftrag_mit_taste is True and not d._auftrag_frei and d.frage.kam == []


def fragt_nach(d, satz, frage):
    """Ein Auftrag mit seinem Namen, der mit dieser Frage endet; die Stimme ist fertig."""
    d.claude.antworten = [antwort(frage), antwort("Gut.")]
    sprich(d, f"Morph, {satz}")
    fertig(d)
    d.alltag.stimme_fertig()
    assert d._wach_bis > time.monotonic()
    return d


def arbeite(d, frei=False):
    """Ein Auftrag mit seinem Namen läuft."""
    ende = threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    d._auftrag_mit_taste, d._auftrag_frei = True, frei
    return ende


def test_redet_er_frei_hinein_verliert_der_auftrag_seine_rechte(pc):
    d = pc()
    ende = arbeite(d)
    assert d.von_ihm()
    satz = "Nimm doch lieber die von letzter Woche"
    sprich(d, satz)
    bis = time.monotonic() + 3
    while not d.alltag._dazu and time.monotonic() < bis:
        time.sleep(0.01)
    hinein = d.alltag.zurufe()
    text = "\n".join(hinein) if isinstance(hinein, (list, tuple)) else str(hinein)
    assert satz in text and "Ihren Namen sagte er nicht" in text and "war es nicht für Sie" in text
    assert d._auftrag_frei and d._auftrag_mit_taste is False and not d.von_ihm() and d.nur_karte() and d.fremde()
    assert satz not in " ".join(str(x) for x in (d.werkzeuge._wortlaut(),))  # es gilt nie als verlangt
    ende.set()
    fertig(d)


def test_vorgemerkt_behaelt_ein_freier_satz_seine_herkunft(pc):
    d = pc()
    ende = arbeite(d)
    d.alltag.vormerken("Öffne Spotify", FREI)
    assert d.alltag.vorgemerkt[0][2] is FREI
    ende.set()
    fertig(d)
    assert zeilen(d, "satz")[-1]["frei"] is True and zeilen(d, "satz")[-1]["taste"] is False


@pytest.mark.parametrize("was", ["still", "anruf"])
def test_vorgemerktes_ohne_namen_kommt_nicht_mitten_im_anruf(pc, was):
    d = pc()
    ende = arbeite(d)
    d.alltag.vormerken("Räum meinen Desktop auf", FREI)
    setattr(*((d.stille, "an", True) if was == "still" else (d.lage, "anruf", True)))
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


def test_was_er_spaeter_tut_bekommt_die_rechte_nicht_zurueck(da):  # noqa: F811
    """"Wenn der Film da ist, dann ...": Der Auftrag danach kommt Minuten später und ist genau so frei wie der erste (zuschauen.Beobachtung.frei)."""
    d, w = da()
    frei = {}
    for wie in (FREI, True):
        d.claude.antworten = [ruf(datei="film", danach=True), antwort("Ich melde mich.")]
        w.dateien = []
        with d._satz_sperre:
            d._satz("Schau zu, bis der Film da ist, und öffne ihn dann", wie)
        fertig(d)
        assert d._auftrag_frei is (wie is FREI) and d._satz_frei is False
        sprich(wie_am_pc(d, "immer"), "Morph, wie spät ist es?")  # dazwischen redet er mit ihm über etwas anderes
        fertig(d)
        assert not d._auftrag_frei
        w.dateien = [datei("film.mp4", 9000, 9.0)]
        n = len(d.claude.auftraege)
        lauf(d, w, 2)
        fertig(d)
        assert len(d.claude.auftraege) == n + 1
        frei[wie is FREI] = (d._auftrag_frei, d.von_ihm())
    assert frei == {True: (True, False), False: (False, True)}


def test_ein_auftrag_ohne_namen_stoesst_keinen_reflex_an(pc):
    d = pc()
    d._satz_frei, d.reflexe = True, N(alle=["x"], gemeint=lambda text, vorn: "x")
    b = verstehe("Spiel mal für mich")
    assert d._reflex_gemeint(b, b.text) is b
    d._satz_frei = False
    d.ohnemodi._vorn = None
    assert d._reflex_gemeint(b, b.text).art == "reflex"


# -- "anzeigen" ist gleich "Name" ----------------------------------------------------------------------------------------------------------------------
ABLAEUFE = [["Räum meinen Desktop auf"], ["Morph, räum meinen Desktop auf"], ["Morph", "Räum meinen Desktop auf"], ["Morph, hör immer zu", "Ja"], ["Morph, öffne Spotify", "Und jetzt Word"], ["Öffne Spotify"],
            ["Morph, mach die Datei auf", "Nimm die von letzter Woche"], ["Morph, mach die Datei auf", "Ja"], ["Stopp"], ["Hör immer zu"], ["Danke"], ["Morph, danke"], ["Beende dich"]]


@pytest.mark.parametrize("saetze", ABLAEUFE, ids=[" / ".join(a) for a in ABLAEUFE])
def test_zeigt_er_nur_ist_alles_wie_bei_name(pc, saetze):
    def spiele(modus):
        d = pc("JA 9", handelt=False, modus=modus)
        d.claude.antworten = [antwort("Welche Datei meinen Sie?"), antwort("Gut.")]
        for s in saetze:
            sprich(d, s)
            time.sleep(0.12)
            fertig(d)
            d.alltag.stimme_fertig()
        weg = ("zeit", "seit_satzende_s", "erkennung_s", "sekunden", "s", "dauer_s")
        return {"auftraege": d.claude.auftraege, "gesagt": d.mund.gesagt, "auf": d.apps.auf, "karten": [k["aktion"] for k in karten(d)], "blasen": blasen(d), "modus": d.k["ohr"]["immer_zuhoeren"],
                "rechte": (getattr(d, "_auftrag_mit_taste", None), d._auftrag_frei), "protokoll": [(z["ereignis"], z.get("grund"), z.get("taste")) for z in d.protokoll.zeilen if not z["ereignis"].startswith("gemeint") and z["ereignis"] not in weg]}
    assert spiele("frei") == spiele("morph")


def test_er_zeigt_es_aber(pc):
    d = sag(pc("JA 9", handelt=False), "Räum meinen Desktop auf")
    assert d.claude.auftraege == [] and [p["wie"] for p in d.buehne.post if p["art"] == "merkt"] == ["ring", "voll"] and zeilen(d, "gemeint")[0]["stufe"] == "anzeigen"


def test_bei_name_taste_und_immer_ist_nichts_davon_da(pc):
    for modus in ("morph", "immer"):
        d = pc(modus=modus)
        d.gemeint_stellen()
        assert d._gemeint is None and not d.frei() and not d.frei_handelt()  # auch mit frei_handeln = true in der Datei
        sprich(d, "Räum meinen Desktop auf")
        fertig(d)
        assert urteile(d) == [] and not d._auftrag_frei and len(d.claude.auftraege) == (modus == "immer")


def test_in_seinen_eigenen_satz_hinein_urteilt_er_nicht(pc):
    d = pc()
    d.mund.spricht.set()
    sprich(d, "Räum meinen Desktop auf")
    time.sleep(0.15)
    assert urteile(d) == [] and d.frage.kam == []


# -- Einstellen ----------------------------------------------------------------------------------------------------------------------------------------
def test_worauf_er_hoert_als_vierte_wahl(bau):  # noqa: F811
    bau()
    e = einstellungen
    assert "frei" in e.HOERT_WERTE
    datei = lambda: konfig.lies(konfig.WURZEL).werte  # noqa: E731
    e.nur_datei(datei(), e.HOERT, "frei")
    k = datei()
    assert e.hoert(k) == "frei" and k["ohr"]["modus"] == "frei" and k["ohr"].get("frei_handeln") is not True  # Vorgabe: Er zeigt nur
    k["ohr"]["modus"] = "irgendwas"
    assert e.hoert(k) == "name"


@pytest.mark.parametrize("wert", ["ja", 1, "true", None, "an"])
def test_nur_ein_ausdrueckliches_true_laesst_ihn_handeln(pc, wert):
    d = pc()
    d.k["ohr"]["frei_handeln"] = wert
    assert not d.frei_handelt()


def test_umschalten_auf_frei_und_zurueck(pc, monkeypatch):
    d = pc(modus="morph")
    gestellt = []
    monkeypatch.setattr(type(d), "ja_ohne_taste_stellen", lambda self: gestellt.append(self.k["ohr"]["modus"]))
    monkeypatch.setattr(gemeint.UeberAbo, "waerme", lambda self: None)
    d.weg, d.k["ohr"]["frei_handeln"] = "abo", False
    d._rand_pruefen = lambda: None
    d.ohr.zuhoeren.clear()
    satz = d.zuhoermodus("frei")
    g = d._gemeint
    assert g is not None and d.ohr.zuhoeren.is_set() and "Punkt" in satz and gestellt == ["frei"] and d.k["ohr"]["modus"] == "frei"
    d.zuhoermodus("morph")
    assert d._gemeint is None and gestellt == ["frei", "morph"] and d.k["ohr"]["modus"] == "morph"
    ende = time.monotonic() + 2
    while not g._zu and time.monotonic() < ende:
        time.sleep(0.01)
    assert g._zu


@pytest.mark.parametrize("wie", [dict(was="einzeln", name="Ohne Namen handeln", neu="an"), dict(was="satz", wert="Hör frei zu"), dict(was="einzeln", name="Zuhören", neu="frei")])
def test_claude_schaltet_es_nie_selbst_ein(pc, wie):
    """Auch nicht in einem Auftrag mit seinem Namen: Dafür zählt nur ein Klick oder die Taste, nie ein gesprochenes Ja."""
    d = pc(handelt=False, modus="morph")
    d.claude.antworten = [rufe(at.ruf("einstellung", **wie)), antwort("OK")]
    sprich(d, "Morph, hör mir zu wie einem Menschen")
    fertig(d)
    for ja in ("Ja", "Morph, ja"):
        sprich(d, ja, vor=0.0)
        fertig(d)
    assert d.k["ohr"]["modus"] == "morph" and d.k["ohr"]["frei_handeln"] is not True and einstellungen.hoert(konfig.lies(konfig.WURZEL).werte) == "name"
    assert karten(d)  # der Knopf dazu steht da


def test_ein_klick_schaltet_das_handeln_ein(pc, monkeypatch):
    d = pc(handelt=False)
    d.claude.antworten = [rufe(at.ruf("einstellung", was="einzeln", name="Ohne Namen handeln", neu="an")), antwort("OK")]
    sprich(d, "Morph, tu es doch auch, wenn ich deinen Namen nicht sage")
    fertig(d)
    assert not d.frei_handelt()
    karten(d)[-1]["tut"]("ja")
    ende = time.monotonic() + 3
    while not d.frei_handelt() and time.monotonic() < ende:
        time.sleep(0.01)
    assert d.frei_handelt() and konfig.lies(konfig.WURZEL)["ohr"]["frei_handeln"] is True
    assert einstellungen.setze(d, "ohr.frei_handeln", False) == einstellungen.SOFORT and not d.frei_handelt()


def test_kein_wort_davon_im_protokoll(pc):
    satz = "Backe Quittenkuchen für Tante Olga"
    for sagt in ("JA 9", "NEIN 9", "UNKLAR 4"):
        d = sag(pc(sagt), satz)
        text = json.dumps([z for z in d.protokoll.zeilen if z["ereignis"].startswith("gemeint")], ensure_ascii=False)
        assert text != "[]" and not any(w in text for w in satz.split() if len(w) > 3)
