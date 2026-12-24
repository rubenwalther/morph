"""Wettläufe zwischen den Fäden: die kleinsten Abläufe zu dem, was der Zufallstest (zufall.py) fand (Nacht vom 23.12.). Jeder war vor der Korrektur rot."""
import json
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at  # noqa: F401
from test_alltag import bau, blasen, fertig, sagen, waehrend  # noqa: F401
from test_ein_weg import Regie, bau_alltag, bis, ereignisse, k, text_von, weg, zu_ende  # noqa: F401
from test_folge import Welt


# -- Ein Aufruf des alten Auftrags, der den Stopp verpasst ----------------------------------------------------------------------------------------
def haengt(welt, name):
    """Windows antwortet bei der Suche nach diesem Knopf erst, wenn der Test es sagt."""
    da, los, echt = threading.Event(), threading.Event(), welt.suche

    def suche(was):
        if was == name:
            da.set()
            los.wait(10)
        return echt(was)
    welt.suche = suche
    return da, los


def test_ein_alter_aufruf_klickt_nicht_in_den_naechsten_auftrag_hinein(weg):  # noqa: F811
    """Windows hing gerade bei der Suche, als er "Stopp, nimm die andere" sagte. Der neue Auftrag löscht den Stopp, und die alte Folge klickte weiter."""
    welt = Welt(("button", "Weiter"), ("button", "Löschen"), ("button", "Rot"))
    d = weg(welt)
    r = Regie(d)
    d.satz("Klick dich durch", True, nr=1)
    r.nimmt()
    da, los = haengt(welt, "Löschen")
    alt, aus = r.c, []
    f = threading.Thread(target=lambda: aus.append(alt.ruft("folge", schritte=[k("Weiter"), k("Löschen")])), daemon=True)
    f.start()
    assert da.wait(5)
    d.satz("Stopp, nimm die andere Vorlesung", True)
    r.naechster()  # der neue Auftrag läuft
    assert not d.stopp.is_set()
    los.set()
    f.join(10)
    assert "Angehalten" in text_von(aus[0]) and welt.geklickt() == ["Weiter"]
    r.schliesst("OK")
    zu_ende(d)


def test_der_naechste_auftrag_wartet_bis_der_alte_aufruf_den_stopp_gesehen_hat(weg):  # noqa: F811
    """Alle Schleifen fragen den Stopp nur alle paar Hundertstel ab. Begann der neue Auftrag dazwischen, war er schon wieder gelöscht, und die alte Führung wartete weiter auf den
    Klick: Bis zu vier Minuten lang verschluckte sie jeden Satz, und Claude durfte nichts anfassen."""
    d = weg(Welt(("button", "Weiter")))
    w = d.werkzeuge
    r = Regie(d)
    d.satz("Zeig mir, wie das geht", True, nr=1)
    r.nimmt()
    w.neues_bild()
    f = threading.Thread(target=lambda: r.c.ruft("fuehre", satz="Hier.", x=10, y=10, x2=50, y2=50), daemon=True)
    alt = r.c
    schlafe = w.fuehrung.schlafe
    w.fuehrung.schlafe = lambda s: schlafe(0.25)  # der PC hat viel zu tun: Er fragt seltener
    f.start()
    bis(lambda: w.fuehrung.wartet)
    d.satz("Stopp, nimm die andere Vorlesung", True)
    r.naechster()
    assert alt is not r.c and not w.fuehrung.an
    f.join(5)
    assert not f.is_alive()
    r.schliesst("OK")
    zu_ende(d)


# -- Ein Satz, der erst nach dem Stopp erkannt ist ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Lösch alle Mails", "Öffne Spotify"])
def test_was_er_vor_der_stopptaste_sagte_beginnt_danach_nicht_mehr(bau, satz):  # noqa: F811
    """Er sagt etwas, merkt, dass es falsch war, und drückt Pause, während die Erkennung noch rechnet: Da lief noch nichts, und eine Sekunde später begann der Auftrag."""
    d = bau()
    gesagt = time.monotonic()
    time.sleep(0.01)
    d.stopptaste()
    d.satz(satz, True, satzende=gesagt, nr=1)
    fertig(d)
    assert d.claude.auftraege == [] and d.apps.auf == []
    d.satz(satz, True, satzende=time.monotonic(), nr=2)  # der nächste gilt wieder
    fertig(d)
    assert d.claude.auftraege or d.apps.auf


def test_ein_frueh_erkanntes_stopp_gilt_auch_dem_satz_davor(bau):  # noqa: F811
    """Zwei Sätze kurz nacheinander: "Lösch alle Mails", "Stopp". Das Mitgeschriebene hielt schon an, bevor der erste Satz verteilt war."""
    d = bau()
    d.claude.warte = threading.Event()
    d.satz("Fass das zusammen", True)
    bis(lambda: d.claude.auftraege)
    davor = time.monotonic()
    time.sleep(0.01)
    d.ohr.begonnen = {2: time.monotonic()}
    d.teilstueck("Stopp", True, False, 2)
    d.claude.warte.set()
    d.satz("Lösch alle Mails", True, satzende=davor, nr=1)
    d.satz("Stopp, nimm die andere Vorlesung", True, satzende=time.monotonic(), nr=2)
    fertig(d)
    assert d.claude.auftraege == ["Fass das zusammen", "Stopp, nimm die andere Vorlesung"]


# -- Eine Erklärung, die schon beim Schreiben begann ---------------------------------------------------------------------------------------------------
def schreibt(p, name, eingabe, bis_zeichen):
    """Claude schreibt an einem Aufruf, der Rest folgt mit dem Rückgabewert."""
    roh = json.dumps(eingabe, ensure_ascii=False)
    p.teil(type="message_start")
    p.teil(type="content_block_start", index=0, content_block={"type": "tool_use", "id": "e1", "name": f"mcp__dirigent__{name}", "input": {}})
    p.teil(type="content_block_delta", index=0, delta={"type": "input_json_delta", "partial_json": roh[:bis_zeichen]})
    return lambda: p.teil(type="content_block_delta", index=0, delta={"type": "input_json_delta", "partial_json": roh[bis_zeichen:]})


def test_nach_einer_unterbrochenen_erklaerung_gilt_er_nicht_ewig_als_erklaerend(weg):  # noqa: F811
    """Der erste Schritt ist schon zu hören, während Claude noch schreibt. Er drückt die Taste, der Aufruf kommt an, er sagt "Stopp": Danach hielt Morph sich für mitten in einer
    Erklärung, und jeder Satz dazu brach den laufenden Auftrag ab, statt ihn zu ergänzen."""
    d = weg()
    w = d.werkzeuge
    w.redet_hinein, w.hoert_zu = d.unterbrach, lambda: True
    r = Regie(d)
    d.satz("Erklär mir ein Triebwerk", True, nr=1)
    c = r.nimmt()
    schritte = [{"satz": "Eins ist ein ziemlich langer Satz, den er nicht zu Ende sagt."}, {"satz": "Zwei."}]
    eingabe = {"titel": "Triebwerk", "schritte": schritte, "frage": "Klar?"}
    rest = schreibt(c.p, "erklaere", eingabe, json.dumps(eingabe, ensure_ascii=False).index("Zwei") + 2)
    bis(lambda: w.erklaert)
    d.verstummen()
    rest()
    f = threading.Thread(target=lambda: c.h.dienst.rufe("erklaere", eingabe, c.p.kennung, "e1"), daemon=True)
    f.start()
    time.sleep(0.2)
    d.satz("Stopp", True)
    f.join(10)
    zu_ende(d)
    assert not w.erklaert and not w.dazwischen.is_set() and not d.redet_nur()


# -- Was an der Figur stehen bleibt -------------------------------------------------------------------------------------------------------------------------
def test_das_schild_mit_dem_anlauf_geht_nach_dem_auftrag_weg(weg):  # noqa: F811
    """Persistent-Modus an, ein Auftrag über das Weckwort, und er bleibt auf Wunsch dran: "Anlauf 2" stand danach weiter an der Figur, bis zum nächsten Auftrag."""
    d = weg()
    d.k.werte.setdefault("dauer", {})["immer"] = True
    d.dauer.zeige_durchgang = lambda nr, usd: d.dauer.modus and d._persistent_zeigen(nr, usd)  # wie in Dirigent.__init__
    r = Regie(d, beim_sprechen=False)
    d.satz("Morph, sortier die Downloads", False, nr=1)
    r.nimmt()
    d.satz("Morph, bleib dran", False)
    r.tut("stand", offen=["Sortieren", "Nachsehen"], erledigt=[])
    r.schliesst("Der Anfang ist gemacht.")
    r.naechster()
    assert [p["text"] for p in d.buehne.post if p["art"] == "persistent"][-1]
    r.tut("stand", offen=[], erledigt=["Sortieren", "Nachsehen"], fertig=True)
    r.schliesst("Alles sortiert.")
    zu_ende(d)
    assert [p for p in d.buehne.post if p["art"] == "persistent"][-1] == {"art": "persistent", "an": True, "text": ""}


# -- Solange er die Taste hält, wartet jede Handlung; danach muss sie nachsehen, was er sagte ----------------------------------------------------------------
@pytest.mark.parametrize("name, eingabe", [("oeffne", {"name": "Word"}), ("fenster", {"titel": "Editor", "platz": "vorn"})])
def test_stopp_waehrend_er_die_taste_haelt_oeffnet_nichts_mehr(weg, name, eingabe):  # noqa: F811
    """Er hält die Taste und sagt "Stopp". Das Programm wartete, bis sie los ist, und öffnete dann trotzdem."""
    d = weg()
    r = Regie(d)
    d.satz("Mach das Programm auf", True, nr=1)
    r.nimmt()
    d.haende.bereit = lambda: d.satz("Stopp", True)  # Hand.bereit kehrt zurück, sobald die Taste los ist: Da stand der Stopp schon
    assert "Angehalten" in r.tut(name, **eingabe)
    zu_ende(d)
    assert [t for t in d.haende.taten() if t[0] in ("oeffne", "platz")] == []


# -- Stopp in genau dem Augenblick, in dem ein Satz verteilt wird ----------------------------------------------------------------------------------------------
def stopp_mitten_im_satz(d, wie=lambda d: d.stopptaste()):
    """Während die Weiche den nächsten Satz noch versteht (einige Hundertstel), drückt er die Stopptaste."""
    echt, einmal = d.alltag.nimmt, [True]

    def nimmt(*a):
        if einmal.pop() if einmal else False:
            wie(d)
        return echt(*a)
    d.alltag.nimmt = nimmt


@pytest.mark.parametrize("satz", ["Lösch alle Mails", "Öffne Spotify"])
def test_die_stopptaste_gilt_auch_dem_satz_der_gerade_anlaeuft(bau, satz):  # noqa: F811
    """auftrag() löscht den Stopp des letzten Auftrags, und damit auch einen, der eben erst kam."""
    d = bau()
    stopp_mitten_im_satz(d)
    d.satz(satz, True, satzende=time.monotonic(), nr=1)
    fertig(d)
    assert d.claude.auftraege == [] and d.apps.auf == []
    d.satz(satz, True)
    fertig(d)
    assert d.claude.auftraege or d.apps.auf


def test_die_stopptaste_gilt_auch_dem_satz_der_gerade_vorgemerkt_wird(bau):  # noqa: F811
    """Er arbeitet, der nächste Satz wird eben vorgemerkt, und er drückt Stopp: Der Satz kam gleich nach dem Löschen in die Liste und begann danach von selbst."""
    d = bau()
    d.claude.warte = threading.Event()
    d.satz("Fass das zusammen", True)
    bis(lambda: d.claude.auftraege)
    stopp_mitten_im_satz(d)
    d.satz("Und lösch danach alle Mails", True, satzende=time.monotonic(), nr=2)
    d.claude.warte.set()
    fertig(d)
    assert d.claude.auftraege == ["Fass das zusammen"] and d.alltag.vorgemerkt == []
    sagen(d, "Fass das nochmals zusammen")
    assert len(d.claude.auftraege) == 2


# -- Einstellung und Wirklichkeit -----------------------------------------------------------------------------------------------------------------------------------
def test_nimm_opus_nach_dem_umschalten_kennt_den_neuen_weg(bau):  # noqa: F811
    """"Schalte auf Abo" änderte den Weg und die Datei, aber nicht die Einstellung im Speicher: "Nimm Opus" nahm danach übers Abo 5.5 statt 5.6, und auf der API 5.6, dessen Preis das
    Kostenbuch nicht kennt."""
    d = bau()
    d.wege["abo"] = N(verlauf=[], verwerfen=lambda: None, vorwaermen=lambda **kw: True, voraus_weg=lambda grund: None)
    d.umschalten("abo")
    d.einstellen("modell", "opus")
    assert d.k["gehirn"]["modell"] == "claude-opus-5-6" and d.k["gehirn"]["weg"] == "abo"
    d.umschalten("api")
    d.einstellen("modell", "opus")
    assert d.k["gehirn"]["modell"] == "claude-opus-5-5"


# -- Ein Chat gibt einen Auftrag ----------------------------------------------------------------------------------------------------------------------------------------
def test_was_nach_dem_auftrag_eines_chats_drankommt_sind_wieder_seine_worte(bau, monkeypatch):  # noqa: F811
    """Der Auftrag des Chats ist zu Ende, ein vorgemerkter Satz beginnt sofort. Bis der Faden des Chats dazu kam, das zu merken, galt auch dieser Satz als Wort des Chats: ohne seine
    Freigaben, und im Verlauf stand er als fremd."""
    d = bau()
    gesehen, warten, auftrag, echt = [], threading.Event(), d.auftrag, threading.Thread.join
    d.auftrag = lambda *a, **kw: (gesehen.append(d.chat.vom_chat), auftrag(*a, **kw))[1]
    d.claude.warte = threading.Event()
    f = threading.Thread(target=lambda: d.chat._auftrag({"text": "Öffne den Bericht"}), daemon=True)

    def join(faden, timeout=None):
        echt(faden, timeout)
        if threading.current_thread() is f:  # der Faden des Chats kommt erst später wieder dran
            warten.wait(3)
    monkeypatch.setattr(threading.Thread, "join", join)
    f.start()
    bis(lambda: d.claude.auftraege)
    d.satz("Fass das zusammen", True)
    d.claude.warte.set()
    bis(lambda: len(gesehen) == 2)
    warten.set()
    fertig(d)
    assert gesehen == [True, False] and "Fass das zusammen" in d.werkzeuge.gesagt


def test_der_auftrag_eines_chats_wartet_auf_die_karte_eines_anderen(bau):  # noqa: F811
    """Zwei Chats: Die Karte des zweiten steht noch, der Auftrag des ersten begann trotzdem, und an seinem Ende schloss er diese Karte als Nein."""
    from dirigent.bruecke import Abgelehnt
    d = bau()
    d.freigabe.offen = True
    with pytest.raises(Abgelehnt):
        d.chat._auftrag({"text": "Öffne den Bericht"})
    assert d.claude.auftraege == [] and not d.stopp.is_set() and not d.chat.vom_chat


# -- Beenden -------------------------------------------------------------------------------------------------------------------------------------------------------------------
def test_nach_beenden_beginnt_nichts_mehr(bau):  # noqa: F811
    """Eine bis drei Sekunden sagt er noch, dass er geht. Ein Satz in dieser Zeit begann einen Auftrag, der mitten im Klicken abriss."""
    d = bau()
    d._exit = lambda code: None
    d.buehne.ende = lambda: None
    d.satz("Dirigent beenden", True)
    d.satz("Nur dich", True)
    d.satz("Öffne Spotify", True)
    d.satz("Lösch alle Mails", True)
    fertig(d)
    assert d.apps.auf == [] and d.claude.auftraege == []


# -- Die Karte ------------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wie", ["frage", "countdown"])
def test_nach_stopp_erscheint_keine_karte_mehr(bau, wie):  # noqa: F811
    """Windows nannte den Knopf erst nach dem Stopp: Die Karte blitzte auf, und er fragte laut "Soll ich auf Löschen klicken?"."""
    d = bau()
    d.stopp.set()
    assert getattr(d.freigabe, wie)("Klick auf «Löschen»", "winword.exe", "", leicht=True) is False
    assert [p for p in d.buehne.post if p["art"] == "karte"] == [] and d.mund.gesagt == [] and d.freigabe.grund == "stopp" and not d.freigabe.offen


def test_ein_aufruf_der_lange_hing_laesst_nichts_an_der_figur_stehen(weg, monkeypatch):  # noqa: F811
    """Windows antwortet erst, wenn der Auftrag längst zu Ende ist (er wartet höchstens zwei Sekunden darauf): Der Aufruf meldete dann noch "Claude überlegt" und den Rahmen um
    das Fenster, und beides blieb bis zum nächsten Auftrag stehen."""
    welt = Welt(("button", "Weiter"), ("button", "Löschen"))
    d = weg(welt, gruendlichkeit="high")
    monkeypatch.setattr(d.abo, "_nachlauf", lambda grund: d.abo.dienst.abbrechen(grund))  # ohne die zwei Sekunden
    welt.arbeitsfenster = lambda punkt=None: (7, 0, 0, 500, 400)
    d.werkzeuge.gerade.gruendlich = lambda: True
    r = Regie(d)
    d.satz("Überleg gut und klick dich durch", True, nr=1)
    r.nimmt()
    da, los = haengt(welt, "Löschen")
    f = threading.Thread(target=lambda: r.c.ruft("folge", schritte=[k("Weiter"), k("Löschen")]), daemon=True)
    f.start()
    assert da.wait(5)
    d.satz("Stopp", True)
    zu_ende(d)
    los.set()
    f.join(10)
    steht = {p["art"]: p for p in d.buehne.post}
    assert steht["denkt"]["an"] is False and steht["stand"]["text"] == "" and steht["arbeit"]["an"] is False and welt.geklickt() == ["Weiter"]


def test_der_notstopp_wartet_nicht_auf_den_start_des_naechsten_claude_code(weg):  # noqa: F811
    """Solange Windows ein neues Claude Code startet, ist die Sperre dafür besetzt. Der Notstopp wartete dort, und bis dahin blieb das Vorgemerkte stehen und die Figur unverändert."""
    d = weg()
    d.alltag.vorgemerkt = [(time.monotonic(), "Lösch alle Mails", True, False, False)]
    d.abo._warm_sperre.acquire()
    try:
        f = threading.Thread(target=d.notstopp, daemon=True)
        f.start()
        bis(lambda: d.alltag.vorgemerkt == [] and "Gestoppt" in blasen(d), 1.0)
    finally:
        d.abo._warm_sperre.release()
    f.join(5)
    assert not f.is_alive() and d.abo._voraus is None


# -- Stopp in genau dem Augenblick, in dem die Antwort kommt ------------------------------------------------------------------------------------------------------------------
def test_nach_stopp_liest_er_auch_eine_eben_gekommene_antwort_nicht_vor(weg):  # noqa: F811
    d = weg()
    r = Regie(d)
    d.satz("Fass das zusammen", True, nr=1)
    p, dabei = r.nimmt().p, threading.Event()
    echt = p.zeilen.get

    def get(*a, **kw):  # das Ergebnis ist schon gelesen, da kommt der Stopp
        dabei.set()
        zeile = echt(*a, **kw)
        if zeile[1] and '"result"' in zeile[1]:
            d.notstopp()
        return zeile
    p.zeilen.get = get
    assert dabei.wait(5)  # vorher wartet er noch im alten get, und der Stopp käme nie
    r.schliesst("Es geht um Eigenwerte und darum, wann eine Matrix diagonalisierbar ist.")
    zu_ende(d)
    assert d.mund.gesagt == [] and blasen(d).endswith("Gestoppt") and d.alltag.letzte_art == "gestoppt"


def test_nach_stopp_kommt_keine_fehlermeldung_mehr(bau):  # noqa: F811
    """Beim Anhalten bricht oft gerade etwas ab: Der Grund dafür interessiert ihn nicht, er wollte Ruhe."""
    d = bau()
    d.claude.warte, d.claude.antworten = threading.Event(), [RuntimeError("Verbindung weg")]
    d.satz("Fass das zusammen", True)
    bis(lambda: d.claude.auftraege)
    d.satz("Stopp", True)
    d.claude.warte.set()
    fertig(d)
    assert d.mund.gesagt == [] and "Programmfehler" not in blasen(d)
    d.claude.antworten = [RuntimeError("Verbindung weg")]
    assert any("Programmfehler" in s for s in sagen(d, "Fass das zusammen").mund.gesagt)  # sonst sagt er es wie immer


# -- Aufträge, die nicht aus einem Satz kommen ----------------------------------------------------------------------------------------------------------------------------------
def test_stopp_vergisst_auch_was_er_eben_umkreist_hat(bau):  # noqa: F811
    """Er umkreist etwas, lässt die Taste los und drückt Stopp: Zweieinhalb Sekunden nach dem Umkreisen begann trotzdem "Was ist das?"."""
    from dirigent.markierung import Sammler
    d = bau()
    d.umkreise = Sammler()
    d.augen = N(schirm=lambda: (0, 0, 2560, 1440))
    d.umkreise.dazu([(100, 100), (300, 100), (300, 300), (100, 300)])
    d.stopptaste()
    d._nur_umkreist()  # die Uhr aus der Tastenschleife
    fertig(d)
    assert d.claude.auftraege == []


def test_eine_zu_lange_aufnahme_beginnt_keinen_zweiten_auftrag_neben_dem_laufenden(bau):  # noqa: F811
    """Beim Vormachen ist die Zeit um. Während Windows noch die letzten Handgriffe nennt, sagt er etwas: Dann liefen zwei Aufträge zugleich, und nur einer war noch zu stoppen."""
    d = bau()
    wertet_aus, weiter = threading.Event(), threading.Event()
    d.aufnahme = N(name="Rechnung", laeuft=True, zu_lang=True, ende=lambda verwerfen=False: (wertet_aus.set(), weiter.wait(5), ["Klick auf Ablegen"])[2])
    d.claude.warte = threading.Event()
    d._aufnahme_zeigen(3)
    assert wertet_aus.wait(5)
    f = threading.Thread(target=d.satz, args=("Fass das zusammen", True), daemon=True)
    f.start()
    time.sleep(0.2)
    weiter.set()
    bis(lambda: d.claude.auftraege)
    f.join(5)
    time.sleep(0.2)
    assert len(d.claude.auftraege) == 1  # der zweite wartet
    d.claude.warte.set()
    fertig(d)
    assert len(d.claude.auftraege) == 2


def test_was_ist_das_wartet_bis_sein_satz_erkannt_ist(bau):  # noqa: F811
    """Er umkreist etwas und sagt dazu "Mach das rot". Auf dem Prozessor dauert das Erkennen oft länger als zweieinhalb Sekunden: Da hatte Morph schon "Was ist das?" gefragt."""
    from dirigent.markierung import Sammler
    d = bau()
    d.umkreise, d.augen = Sammler(), N(schirm=lambda: (0, 0, 2560, 1440))
    d.umkreise.dazu([(100, 100), (300, 100), (300, 300), (100, 300)])
    d.ohr.erkennt_taste, d.ohr.saetze = threading.Event(), N(unfinished_tasks=0)
    d.ohr.erkennt_taste.set()
    d._nur_umkreist()
    assert d.claude.auftraege == [] and d.umkreise.hat()
    d.ohr.erkennt_taste.clear()
    d.sprechtaste = lambda: True  # und solange er die Taste wieder hält, umkreist er vielleicht noch mehr
    d._nur_umkreist()
    assert d.claude.auftraege == []
    d.sprechtaste = lambda: False
    bis(lambda: d.claude.auftraege, 3)  # nichts gesagt: Dann fragt er
    fertig(d)
    assert len(d.claude.auftraege) == 1


# -- Die Bühne zieht um ---------------------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("start", range(20))
def test_beim_umzug_der_buehne_bleibt_nie_etwas_liegen(start):
    """Umzüge, Zeichnungen, Antworten der Seite und Fristen in zufälliger Folge, und manchmal wirft ein Befehl: Danach stand die Schlange für immer still, und bis zum Neustart war von
    der Figur und den Zeichnungen nichts mehr zu sehen."""
    import random

    from dirigent.buehne import Umzug
    r, uhren, gezeigt, liegt, gefragt = random.Random(start), [], [], [None], []

    def lege(b):
        if r.random() < 0.1:
            raise OSError("Windows will gerade nicht")
        liegt[0] = b["links"]

    def ans_bild(b):
        if b.get("nr"):
            gefragt.append(b["nr"])
        gezeigt.append(b)
        if r.random() < 0.05:
            raise RuntimeError("die Seite ist weg")
    u = Umzug(lege, lambda b: r.random() < 0.8, ans_bild, lambda s, tue: uhren.append(tue))
    verlangt, zuletzt = 0, None

    def still(tue):  # wie Qt: Ein Fehler in einem Aufruf steht auf der Konsole, und es geht weiter
        try:
            tue()
        except Exception:
            pass
    for i in range(200):
        was = r.random()
        if was < 0.2:
            zuletzt = {"art": "schirm", "links": r.choice((0, 2560)), "oben": 0, "breite": 2560, "hoehe": 1440}
            still(lambda b=zuletzt: u.schirm(b))
        elif was < 0.6:
            verlangt += 1
            still(lambda i=i: u.dann(lambda: ans_bild({"art": "zeichne", "i": i})))
        elif was < 0.8 and gefragt:
            still(lambda: u.antwort(r.choice(gefragt[-3:])))
        elif uhren:
            still(uhren.pop(0))
    for _ in range(400):
        if uhren:
            still(uhren.pop(0))
    assert not u.zieht and not u._schlange and u.hier[0] == zuletzt["links"]
    nummern = [b["i"] for b in gezeigt if b["art"] == "zeichne"]
    assert len(nummern) == verlangt and nummern == sorted(nummern)  # alles kam, in der Reihenfolge


def test_ein_aufruf_der_lange_hing_zeigt_im_naechsten_auftrag_keine_karte(weg, monkeypatch):  # noqa: F811
    """Wie oben, nur hing Windows am Knopf "Senden": Mitten im neuen Auftrag fragte er dann "Soll ich auf Senden klicken?", und gemeint war der alte."""
    from test_ein_weg import MAIL
    welt = Welt(("button", "Weiter"), ("button", "Senden"), vorn=MAIL)
    d = weg(welt, ja=True)
    monkeypatch.setattr(d.abo, "_nachlauf", lambda grund: d.abo.dienst.abbrechen(grund))
    r = Regie(d)
    d.satz("Klick dich durch", True, nr=1)
    r.nimmt()
    da, los, echt = threading.Event(), threading.Event(), welt.lage_bei

    def lage_bei(x, y):
        l = echt(x, y)
        if l.element == "Senden" and not los.is_set():
            da.set()
            los.wait(10)
        return l
    welt.lage_bei = lage_bei
    alt = r.c
    f = threading.Thread(target=lambda: alt.ruft("folge", schritte=[k("Weiter"), k("Senden")]), daemon=True)
    f.start()
    assert da.wait(5)
    d.satz("Stopp, nimm die andere Vorlesung", True)
    r.naechster()
    los.set()
    f.join(10)
    assert d.freigabe.fragen == [] and d.freigabe.countdowns == [] and welt.geklickt() == ["Weiter"]
    r.schliesst("OK")
    zu_ende(d)


def test_nach_stopp_gilt_auch_ein_plan_nicht_mehr_der_gerade_beginnt(bau):  # noqa: F811
    """Er will einen Ablauf besprechen und drückt in genau dem Augenblick Stopp: Der Plan blieb offen, und sein nächster Auftrag galt als Frage dazu."""
    from dirigent.erlaubnis import Plan
    d = bau()
    plan = Plan({"name": "x", "titel": "X", "wofuer": "", "schritte": ["Absenden"], "angaben": []}, "")
    d.auftrag("Besprich den Ablauf", kurz="Leg die Vorlesung ab", plan=plan)
    bis(lambda: d.claude.auftraege)
    fertig(d)
    d.claude.auftraege.clear()
    echt = d._stoppuhr_los
    d._stoppuhr_los = lambda *a: (d.notstopp(), echt(*a))[1]  # mitten im Beginnen, vor dem Löschen des alten Stopps
    d.alltag.vormerken("Leg die Vorlesung ab", True)
    d._satz = lambda text, *a, **kw: d.auftrag("Besprich den Ablauf", kurz=text, plan=plan)
    d.plan = None
    fertig(d)
    del d._satz
    d._stoppuhr_los = echt
    assert d.claude.auftraege == [] and d.plan is None


@pytest.mark.parametrize("name, eingabe, frage", [("oeffne", {"name": "Word"}, "fenster"), ("webseite", {"url": "https://example.org/"}, "lage_vorn")])
def test_stopp_waehrend_windows_noch_antwortet_oeffnet_nichts_mehr(weg, name, eingabe, frage):  # noqa: F811
    """Zwischen dem Pförtner und dem Öffnen fragt er Windows nach den Fenstern. Dauerte das, öffnete er danach auch nach "Stopp" noch."""
    d = weg()
    r = Regie(d)
    d.satz("Mach die Seite auf", True, nr=1)
    r.nimmt()
    echt = getattr(d.haende, frage)

    def antwortet():
        if threading.current_thread() is threading.main_thread() and not d.stopp.is_set():  # aus dem Werkzeug, nicht aus der Vorbereitung des Auftrags
            d.stopptaste()
        return echt()
    setattr(d.haende, frage, antwortet)
    assert "Angehalten" in r.tut(name, **eingabe)
    zu_ende(d)
    assert [t for t in d.haende.taten() if t[0] in ("oeffne", "webseite")] == []


# -- Ein Zuruf mit dem letzten Ergebnis -----------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ruf", [("zeichne", {"formen": [{"form": "kasten", "text": "Regen"}], "fertig": True}), ("merkzettel", {"name": "einkauf", "dazu": ["Brot"], "fertig": True})])
def test_was_er_dazu_sagt_geht_auch_beim_letzten_handgriff_nicht_verloren(bau, ruf):  # noqa: F811
    """API-Weg: Während Claude noch an der Zeichnung schreibt, die den Auftrag abschliesst, ruft er etwas dazu. Es ging mit dem Ergebnis des letzten Werkzeugs mit, und das bekam Claude nie
    zu sehen, weil der Auftrag dort endet."""
    d = bau()
    d.werkzeuge.zurufe, d.werkzeuge.zuruf_da = d.alltag.zurufe, d.alltag.zuruf_wartet
    d.claude.antworten = [at.antwort(at.text("So sieht es aus."), at.ruf(ruf[0], **ruf[1])), at.antwort(at.text("Erledigt, mit Haken."))]
    waehrend(d, "Und setz oben noch den Haken")
    assert "Und setz oben noch den Haken" in d.claude.zurueck or "Und setz oben noch den Haken" in d.claude.auftraege


def test_nach_stopp_bietet_er_auch_nichts_mehr_an(bau, monkeypatch):  # noqa: F811
    """Der Stopp kam, als ein vorgemerkter Satz eben drankam. Ein Auftrag begann nicht mehr, aber er fragte noch, ob er den Persistent-Modus einschalten soll."""
    d = bau()
    echt = d.alltag.gesperrt
    monkeypatch.setattr(d.alltag, "gesperrt", lambda b: (d.notstopp(), echt(b))[1])
    d.alltag.vormerken("Persistent-Modus an", False)
    bis(lambda: d.alltag._faden is None and not d.alltag.vorgemerkt)
    assert [z["grund"] for z in ereignisse(d.protokoll, "ignoriert")] == ["persistent ohne Taste"]
    assert d.alltag.angebot is None and not d.alltag.erwartet_antwort() and not d.alltag._frage_kommt


def test_stopp_waehrend_er_die_tafel_plant_zeichnet_nichts_mehr(weg, monkeypatch):  # noqa: F811
    """Das Planen einer Erklärung dauert einen Moment. Kam der Stopp genau dann, wischte er noch die alte Tafel weg und begann die neue."""
    d = weg()
    w = d.werkzeuge
    w.neues_bild()
    w._w_zeichne([{"form": "kasten", "text": "Von vorhin"}])
    echt = w._seiten
    monkeypatch.setattr(w, "_seiten", lambda *a, **kw: (seiten := echt(*a, **kw), d.notstopp())[0])
    r = Regie(d)
    d.satz("Erklär mir ein Triebwerk", True, nr=1)
    c = r.nimmt()
    d.buehne.post.clear()
    c.h.dienst.rufe("erklaere", {"titel": "Triebwerk", "schritte": [{"satz": "Eins.", "formen": [{"form": "kasten", "text": "Neu"}]}], "frage": "Klar?"}, c.p.kennung, "e1")
    zu_ende(d)
    assert [f["text"] for _, _, f in w.zeichnungen if f["form"] != "tafel"] == ["Von vorhin"] and d.mund.gesagt == []
    assert not [p for p in d.buehne.post if p["art"] in ("zeichne", "schritt") or p["art"] == "wischen" and p.get("nur") != "nutzer"]


def test_was_vorgemerkt_ist_beginnt_nicht_waehrend_der_notstopp_noch_aufraeumt(bau, monkeypatch):  # noqa: F811
    """«Nein, die andere» hielt an und war vorgemerkt, gleich darauf kam die Stopptaste. Der alte Auftrag endete, bevor der Notstopp bei der Liste war: Der vorgemerkte begann,
    löschte den Stopp und lief weiter."""
    d = bau()
    d.claude.warte = threading.Event()
    d.satz("Fass die Vorlesung zusammen", True)
    bis(lambda: d.claude.auftraege)
    d.satz("Nein, die andere Vorlesung", True)
    assert d.alltag.vorgemerkt
    monkeypatch.setattr(d.chat, "stopp", lambda: (d.claude.warte.set(), time.sleep(0.4)))  # so lange braucht der Notstopp hier
    d.stopptaste()
    fertig(d)
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen"] and d.stopp.is_set()
