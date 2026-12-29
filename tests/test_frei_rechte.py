"""Frei reden im Hauptprogramm: Was darf ein Auftrag, bei dem weder sein Name fiel noch die Taste gehalten war? Rechte hängen am Auftrag, nicht am Modus: Vor Senden, Löschen und Bezahlen wartet immer eine
Karte, ein blosses "Ja" gilt dort nie, und mehr Rechte gibt es nur mit einem Klick. Ein Auftrag mit seinem Namen darf dasselbe wie sonst, und in der Stufe "anzeigen" ist alles wie bei "Name".
Durch das echte Hauptprogramm, vom Satz bis zur Tat; Claude, Windows und das Mikrofon sind nachgebaut."""
import json
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.common import settings_catalog, configuration, texts
from morph.audio import free_talk, voices
from morph.language import understanding
from morph.tools import task_context
from morph.safety.gatekeeper import Target
from morph.common.texts import T
from morph.language.understanding import understand
from morph.safety.card_exemptions import OVERHEARD
from test_alltag import antwort, bau, blasen, fertig, karten  # noqa: F401
from test_gemeint import Weg
from test_zuschauen import da, datei, lauf, ruf  # noqa: F401
from test_karten_wichtig import LOESCHEN, NIE, SENDEN, rufe, sprich, warte_auf_karte, wie_am_pc, zeilen

BEZAHLEN = Target("chrome.exe", "Warenkorb - Shop - Google Chrome", "Kostenpflichtig bestellen", "button")


@pytest.fixture(autouse=True)
def deutsch(monkeypatch):
    monkeypatch.setattr(free_talk, "SETTLE_S", 0.03)
    texts.set_language("de")
    yield
    texts.set_language("de")


@pytest.fixture
def pc(bau):  # noqa: F811
    offen = []

    def neu(*sagt, handelt=True, karten="wichtig", modus="frei"):
        d = wie_am_pc(bau(modus=modus), karten)
        d.config["ohr"]["frei_handeln"] = handelt
        d.ear.talking, d.ear.running_sentence, d.ear.is_recording = lambda: False, lambda without_own=False: None, lambda nr: False
        d.lage = N(anruf=False, foreign="", zimmer="still", mikrofon=False)
        d._listener = N(call=lambda after_s: d.lage.anruf, microphone_of_others=lambda start, end: d.lage.foreign, had_microphone=lambda process, after_s: d.lage.mikrofon, in_the_room=lambda when: (d.lage.zimmer, ""))
        d.approval_card.wake_name = d.wake_name  # wie set_up_voice_approval
        d.ask = Weg(*(sagt or ("JA 9",)))
        if modus == "frei":
            d._addressed = free_talk.FreeTalk(d, free_talk.Asker({"api": d.ask}, lambda: d.way))
            offen.append(d._addressed)
        return d
    yield neu
    for g in offen:
        g.close()


def urteile(d): return [z["urteil"] for z in zeilen(d, "gemeint")]


def sag(d, satz, vor=0.05, warte=True):
    """Gesagt ohne Taste; wartet, bis geurteilt ist und nichts mehr läuft."""
    n = len(urteile(d))
    sprich(d, satz, vor)
    if warte:
        ende = time.monotonic() + 4
        while len(urteile(d)) == n and time.monotonic() < ende:
            time.sleep(0.005)
        assert len(urteile(d)) == n + 1, d.log.lines[-6:]
        time.sleep(0.05)
        fertig(d)
    return d


def klickt(d, ziel):
    """Claude klickt auf diesen Knopf. Gibt, ob es geschah."""
    w = d.tools
    w.hands.fokus, w.hands.unter[w.view.to_screen(100, 100)] = Target(ziel.process, ziel.title, "Nachricht", "edit"), ziel
    d.claude.antworten = [rufe(at.ruf("left_click", True, coordinate=[100, 100])), antwort("Gut.")]
    return lambda: any(t[0] == "left_click" for t in w.hands.taten())


# -- Der Weg eines freien Satzes -----------------------------------------------------------------------------------------------------------------------
def test_ein_freier_satz_wird_ein_auftrag_und_traegt_seine_herkunft_mit(pc):
    d = sag(pc(), "Räum meinen Desktop auf")
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._task_overheard and d._task_with_key is False and d.maybe_overheard() and not d.from_the_user() and d.only_card() and d.others_may_speak()
    assert task_context.UNCALLED in d.tools.knowledge_text() and zeilen(d, "satz")[-1]["frei"] is True


@pytest.mark.parametrize("sagt", ["NEIN 9", "UNKLAR 5", "JA 6", free_talk.NoAnswer("frist")])
def test_sonst_tut_er_nichts(pc, sagt):
    d = sag(pc(sagt), "Räum meinen Desktop auf")
    assert d.claude.auftraege == [] and d.voice.said == [] and blasen(d) == ""


def test_mit_seinem_namen_darf_er_dasselbe_wie_sonst(pc):
    for modus in ("morph", "frei"):
        d = pc(modus=modus)
        sprich(d, "Morph, räum meinen Desktop auf")
        fertig(d)
        assert d.claude.auftraege == ["räum meinen Desktop auf"] and d._task_with_key is True and not d._task_overheard and d.from_the_user() and not d.only_card() and not d.others_may_speak()
        assert task_context.UNCALLED not in d.tools.knowledge_text() and d.ask.kam == []


def test_nach_einem_freien_auftrag_gelten_seine_rechte_wieder(pc):
    d = sag(pc(), "Räum meinen Desktop auf")
    sprich(d, "Morph, und jetzt die Bilder")
    fertig(d)
    assert len(d.claude.auftraege) == 2 and not d._task_overheard and d.from_the_user() and task_context.UNCALLED not in d.tools.knowledge_text()


def test_vor_dem_urteil_bereitet_er_nichts_vor(pc):
    """Kein Bild und kein Vorausdenken: Es ginge sonst schon hinaus, bevor feststeht, dass er gemeint ist."""
    d = pc()
    d.ear.began_at[5] = time.monotonic()
    assert not d.hears_everything() and not d._surely_awake()
    d.tools.explaining, d._awake_until = False, time.monotonic() + 5  # er fragte eben etwas
    assert not d._surely_awake()
    d._called_until = time.monotonic() + 5  # aber gleich nach seinem Namen wie immer
    assert d._surely_awake()


@pytest.mark.parametrize("satz", ["Stopp", "Stopp!"])
def test_stopp_wirkt_sofort_auch_waehrend_er_noch_ueberlegt(pc, satz):
    d, da, los = pc(), threading.Event(), threading.Event()
    d.ask.sagt = [lambda: (da.set(), los.wait(3), "JA 9")[2]]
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
    zug = free_talk.Turn((free_talk.SpokenPiece("Räum meinen Desktop auf", 1, time.monotonic() - 1, time.monotonic()),), d._addressed._mark, getattr(d, "_stops", 0))
    {"stopp": d.emergency_stop, "still": lambda: setattr(d.quiet, "is_on", True), "zu": d.ear.listening.clear, "name": lambda: d.config["ohr"].update(modus="morph"), "zeigt nur": lambda: d.config["ohr"].update(frei_handeln=False),
     "anruf": lambda: setattr(d.lage, "anruf", True), "karte": lambda: setattr(d.approval_card, "open", True), "spricht": d.voice.speaking.set, "neuer satz": d._addressed.sentence_comes,
     "schlaeft": lambda: setattr(d.figure, "asleep", True)}[was]()
    assert d.free_sentence(zug.text, zug) is False
    d.approval_card.open = False
    fertig(d)
    assert d.claude.auftraege == [] and [z["grund"] for z in zeilen(d, "ignoriert")] == ["frei gesagt, gilt nicht mehr"]


def test_und_sonst_tut_er_es(pc):
    d = pc()
    zug = free_talk.Turn((free_talk.SpokenPiece("Räum meinen Desktop auf", 1, time.monotonic() - 1, time.monotonic()),), d._addressed._mark, getattr(d, "_stops", 0))
    assert d.free_sentence(zug.text, zug) is True
    fertig(d)
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._sentence_overheard is False


# -- Senden, Löschen, Bezahlen -------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("einstellung", ["wichtig", "immer"])
@pytest.mark.parametrize("ziel, satz", [(SENDEN, "Schick die Nachricht ab"), (LOESCHEN, "Lösch die Datei")])
def test_dort_wartet_immer_eine_karte_und_ein_blosses_ja_gilt_nie(pc, einstellung, ziel, satz):
    """Auch wo er es wörtlich verlangt hat und mit seinem Namen gar keine Karte oder nur ein Countdown käme."""
    d = pc(karten=einstellung)
    getan = klickt(d, ziel)
    sprich(d, satz)
    warte_auf_karte(d)
    assert not d.approval_card.counting and "«Morph, abschicken»" in karten(d)[-1]["hinweis"]
    for ja in ("Ja", "Ja, mach das", "Abschicken", "Okay, mach einfach"):
        sprich(d, ja, vor=0.01)
    time.sleep(0.15)
    assert d.approval_card.open and not getan() and any(T("karte.nur_mit_namen", weck="Morph") in k["hinweis"] for k in karten(d))
    sprich(d, "Morph, abschicken", vor=0.01)
    fertig(d)
    assert getan() and d.ask.kam and len(d.ask.kam) == 1  # was er zur Karte sagte, ging nie hinaus


@pytest.mark.parametrize("einstellung", ["wichtig", "immer"])
def test_bezahlen_bleibt_ganz_gesperrt(pc, einstellung):
    d = pc(karten=einstellung)
    getan = klickt(d, BEZAHLEN)
    sag(d, "Bezahl das jetzt")
    assert not getan() and d.claude.auftraege == ["Bezahl das jetzt"] and any("gesperrt" in str(z.get("grund")) for z in d.log.lines)


@pytest.mark.parametrize("einstellung", ["wichtig", "immer"])
def test_auch_die_taste_und_ein_nein_gelten_dort(pc, einstellung):
    for satz, taste, soll in (("Abschicken", True, True), ("Nein", False, False), ("Morph, nein", False, False)):
        d = pc(karten=einstellung)
        getan = klickt(d, SENDEN)
        sprich(d, "Schick die Nachricht ab")
        warte_auf_karte(d)
        d.take_sentence(satz, taste) if taste else sprich(d, satz, vor=0.01)
        fertig(d)
        assert getan() is soll, satz


@pytest.mark.parametrize("zimmer", [("ton", "brave.exe"), ("unbekannt", ""), ("titel", "brave.exe")])
def test_an_der_karte_gilt_sein_name_nicht_wenn_etwas_klingt(pc, zimmer):
    """Der Fernseher kann auch "Morph, abschicken" sagen."""
    d = pc()
    getan = klickt(d, SENDEN)
    sprich(d, "Schick die Nachricht ab")
    warte_auf_karte(d)
    d.approval_card.listener.in_the_room = lambda when: zimmer
    sprich(d, "Morph, abschicken", vor=0.01)
    time.sleep(0.15)
    assert d.approval_card.open and not getan()
    d.emergency_stop()
    fertig(d)
    assert not getan()


def test_ein_ja_mit_namen_von_vor_der_karte_gilt_ihr_nicht(pc):
    d = pc()
    getan = klickt(d, SENDEN)
    sprich(d, "Schick die Nachricht ab")
    warte_auf_karte(d)
    sprich(d, "Morph, abschicken", vor=5.0)
    time.sleep(0.15)
    assert d.approval_card.open and not getan()
    d.emergency_stop()
    fertig(d)


# -- Die Fallen: So käme ein freier Satz sonst doch zu Rechten ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", [*NIE, "Hör frei zu", "Persistent-Modus an"])
def test_mehr_rechte_gibt_es_nur_mit_einem_klick(pc, monkeypatch, satz):
    b = understand(satz)
    d, getan = pc(karten="immer"), []
    monkeypatch.setattr(type(d), "run_fixed", lambda self, command: getan.append(command.kind) or True)
    monkeypatch.setattr(type(d), "persistent_mode", lambda self, on, with_key=False, **kw: getan.append("persistent"))
    d.chat.command = lambda intent: getan.append(intent.kind)
    sag(d, satz)
    assert b.kind != "frei" and getan == [] and d.everyday.offer is None and d.claude.auftraege == []  # kein gesprochenes Angebot: Das nächste "Ja" im Zimmer gälte ihm sonst
    for ja in ("Ja", "Ja, mach das"):
        sprich(d, ja, vor=0.01)
    time.sleep(0.15)
    fertig(d)
    assert getan == []


def test_der_klick_darauf_gilt(pc, monkeypatch):
    d, getan = pc(), []
    monkeypatch.setattr(type(d), "run_fixed", lambda self, command: getan.append(command.kind) or True)
    sag(d, "Hör immer zu")
    karten(d)[-1]["tut"]("ja")
    ende = time.monotonic() + 3
    while not getan and time.monotonic() < ende:
        time.sleep(0.01)
    assert getan == ["ohr"]


def test_auch_das_stellt_er_ohne_namen_nicht_um(pc, monkeypatch):
    """Was sonst mit einem gesprochenen Ja geht (mit seinem Namen gefragt), geht nach einem freien Satz nur mit einem Klick."""
    d, getan = pc(), []
    monkeypatch.setattr(type(d), "run_fixed", lambda self, command: getan.append(command.kind) or True)
    sag(d, "Nimm Opus")
    assert getan == [] and karten(d) and d.everyday.offer is None
    sprich(d, "Ja", vor=0.0)
    fertig(d)
    assert getan == []


# Alles, was als fester Satz eine Einstellung hat; dazu gehört auch, was sonst ohne Taste geht, weil es nur sicherer macht
STELLT_UM = sorted(s for s in {*settings_catalog.fixed_sentences(), "Hör nur auf die Taste", "Schalte auf Abo", "Nimm Opus", "Nenn dich Alfred", "Dunkel"} if (b := understand(s)).kind not in ("zeigdich", "abseits", "frei")
                   and not (b.kind == "denken" and b.parts[1:] != ("immer",)) and not (b.kind == "eigene" and b.parts[0] in understanding.ONLY_SHOWS))


def test_ein_freier_satz_stellt_nichts_um(pc, monkeypatch):
    """Auch nichts, was nur sicherer macht: Die Anleitung sagt, dass jede Einstellung dann einen Klick braucht."""
    datei = configuration.ROOT / "einstellungen.toml"
    d, getan = pc(), []
    monkeypatch.setattr(type(d), "run_fixed", lambda self, command: getan.append(command.kind) or True)
    monkeypatch.setattr(type(d.everyday), "_answer_here", lambda self, b: getan.append(b.kind) or True)
    vorher = datei.read_text(encoding="utf-8")
    assert len(STELLT_UM) > 50 and {"ohr", "karten", "persistent", "aussehen", "groesse", "stimme", "einrichtung"} <= {understand(s).kind for s in STELLT_UM}
    for satz in STELLT_UM:
        n = len(karten(d))
        d._addressed._flow = d._addressed._talk = None
        d._addressed.asker._when.clear()
        sag(d, satz)
        assert getan == [] and len(karten(d)) == n + 1 and d.claude.auftraege == [], satz
    assert datei.read_text(encoding="utf-8") == vorher and not d.introduction.is_running


@pytest.mark.parametrize("satz, tab, schluessel, neu", [("Nur noch auf Morph", "ohr", "modus", "morph"), ("Karten immer", "freigabe", "karten", "immer")])
def test_mit_einem_klick_oder_seinem_namen_stellt_er_es_um(pc, satz, tab, schluessel, neu):
    for wie in ("klick", "name"):
        d = pc()
        d.set_up_voice_approval = lambda: None  # die Attrappe hat kein Ohr für den PC
        if wie == "name":
            sprich(d, f"Morph, {satz}")
        else:
            alt = d.config[tab][schluessel]
            sag(d, satz)
            assert d.config[tab][schluessel] == alt != neu
            karten(d)[-1]["tut"]("ja")
        ende = time.monotonic() + 3
        while d.config[tab][schluessel] != neu and time.monotonic() < ende:
            time.sleep(0.01)
        assert d.config[tab][schluessel] == neu, wie


def test_das_mikrofon_geht_auch_ohne_namen_sofort_aus(pc):
    """Danach hört er weniger, und die Taste holt ihn zurück: Wer das sagt, soll nicht zuerst klicken müssen."""
    d = sag(pc(), "Mikrofon aus")
    assert d.figure.asleep and not d.ear.listening.is_set()


# -- Das Einrichtungsgespräch --------------------------------------------------------------------------------------------------------------------------
def richtet_ein(d, schritt):
    """Mit seinem Namen begonnen, und er wartet in diesem Schritt auf eine Antwort."""
    k = d.introduction
    k._uses_thread = False
    sprich(d, "Morph, richte dich neu ein")
    assert k.is_running
    k.start(schritt)
    fragt_wieder(d)
    return k


def fragt_wieder(d): d._awake_until = time.monotonic() + 20


@pytest.mark.parametrize("modus, handelt", [("morph", False), ("frei", False), ("frei", True)])
def test_das_einrichtungsgespraech_versteht_antworten_ohne_namen(pc, modus, handelt):
    d = pc("JA 9", modus=modus, handelt=handelt)
    k = richtet_ein(d, "name")
    try:
        sprich(d, "Lieber Alfred")
        assert d.wake_name() == "Alfred" and k.phase == "rufen"
        fragt_wieder(d)
        sprich(d, "Hast du den Schlüssel gesehen, Mama?")  # im Zimmer wird geredet
        assert k.phase == "rufen"
        fragt_wieder(d)
        sprich(d, "Weiter")
        assert k.step == "anrede" and d.ask.kam == [] and d.claude.auftraege == []
    finally:
        k._finish("spaeter")


def test_der_auftrag_zum_ausprobieren_geht_durch_die_entscheidung_und_hat_keine_rechte(pc):
    d = pc("NEIN 9", "JA 9")
    k = richtet_ein(d, "auftrag")
    try:
        sag(d, "Hast du den Schlüssel gesehen, Mama?")
        assert d.claude.auftraege == [] and k.phase == ""
        d._addressed._flow = None
        fragt_wieder(d)
        sag(d, "Räum meinen Desktop auf")
        assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._task_overheard and k.phase == "laeuft" and k.heard == "Räum meinen Desktop auf"
        fragt_wieder(d)
        sprich(d, "Überspringen")
        assert k.step == "anhalten" and len(d.ask.kam) == 2
    finally:
        k._finish("spaeter")


@pytest.mark.parametrize("modus, handelt", [("morph", False), ("frei", False), ("frei", True)])
def test_nach_einer_hoerprobe_genuegt_die_wahl_ohne_namen(pc, modus, handelt, monkeypatch):
    genommen = []
    monkeypatch.setattr(voices.VoiceChoice, "take", lambda self, s, sprache: genommen.append(s.name))
    d = pc("NEIN 9", modus=modus, handelt=handelt)

    def vorgespielt():
        w = voices.choice_of(d)
        w.voices, w.asked, w.until = [voices.VoiceInfo(f"windows:{n}", n, "w") for n in ("Anna", "Berta")], True, time.monotonic() + 20
        d._awake_until = d.everyday.question_until = time.monotonic() + 12
    vorgespielt()
    sprich(d, "Die zweite")
    assert genommen == ["Berta"] and d.ask.kam == []
    if handelt:  # was sonst im Zimmer gesagt wird, geht durch die Entscheidung, und dann wählt es nichts
        vorgespielt()
        sag(d, "Hast du den Schlüssel gesehen, Mama?")
        d.ask.sagt = ["JA 9"]
        d._awake_until, d._addressed._flow = 0, None
        sag(d, "Die zweite")
        assert genommen == ["Berta"] and len(d.ask.kam) == 2


def test_ausserhalb_seiner_frage_beantwortet_ein_freier_satz_die_einrichtung_nicht(pc):
    d = pc("JA 9")
    k = richtet_ein(d, "name")
    try:
        d._awake_until = 0
        sag(d, "Lieber Alfred")
        assert d.wake_name() == "Morph" and k.step == "name" and k.phase == ""
    finally:
        k._finish("spaeter")


# -- Teams offen ist noch keine Besprechung --------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, titel, mikrofon, soll", [
    ("ms-teams.exe", "Chat | Projektgruppe | Microsoft Teams", False, "sinn"), ("chrome.exe", "Kamera mit 10-fach Zoom - Google Chrome", None, "sinn"), ("chrome.exe", "Die besten Teams der Liga - Google Chrome", None, "sinn"),
    ("ms-teams.exe", "Besprechung | Microsoft Teams", True, "anruf"), ("ms-teams.exe", "Chat | Projektgruppe | Microsoft Teams", None, "anruf"), ("chrome.exe", "Meet - abc-defg-hij - Google Chrome", False, "anruf")])
def test_teams_offen_ist_noch_keine_besprechung(pc, prozess, titel, mikrofon, soll):
    """mikrofon None: Windows sagt es nicht sicher. Dann gilt schon das offene Fenster."""
    d = pc("JA 9", handelt=False)
    d.lage.mikrofon = mikrofon
    d.hands.open.append(N(process=prozess, title=titel, hwnd=9, minimized=False))
    sag(d, "Räum meinen Desktop auf")
    assert zeilen(d, "gemeint")[-1]["grund"] == soll and bool(d.ask.kam) is (soll == "sinn")
    d.hands.open[-1].minimized = True
    d._addressed._last_call = -1e9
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
    assert d.claude.auftraege[1:] == ["Nimm lieber die von letzter Woche"] and d._task_overheard and "Morph fragte zuletzt: «Welche Datei meinen Sie?»" in d.ask.kam[0]


def test_eine_klare_antwort_setzt_den_auftrag_mit_namen_fort(pc):
    d = pc("NEIN 9")
    fragt_nach(d, "sortier die Downloads", "Nach Art oder nach Datum?")
    sprich(d, "Nach Datum", vor=0.0)
    fertig(d)
    assert len(d.claude.auftraege) == 2 and not d._task_overheard and d._task_with_key is True and d.ask.kam == []


def test_eine_klare_antwort_auf_einen_freien_auftrag_bleibt_frei(pc):
    d = pc("JA 9")
    d.claude.antworten = [antwort("Nach Art oder nach Datum?"), antwort("Gut.")]
    sag(d, "Sortier die Downloads")
    d.everyday.voice_done()
    sag(d, "Nach Datum", vor=0.0)
    assert len(d.claude.auftraege) == 2 and d._task_overheard and zeilen(d, "gemeint")[-1]["grund"] == "antwort" and len(d.ask.kam) == 1


def test_nach_dem_blossen_namen_gilt_der_naechste_satz_wie_heute(pc):
    d = pc("NEIN 9")
    sprich(d, "Morph")
    sprich(d, "Räum meinen Desktop auf")
    fertig(d)
    assert d.claude.auftraege == ["Räum meinen Desktop auf"] and d._task_with_key is True and not d._task_overheard and d.ask.kam == []


def fragt_nach(d, satz, frage):
    """Ein Auftrag mit seinem Namen, der mit dieser Frage endet; die Stimme ist fertig."""
    d.claude.antworten = [antwort(frage), antwort("Gut.")]
    sprich(d, f"Morph, {satz}")
    fertig(d)
    d.everyday.voice_done()
    assert d._awake_until > time.monotonic()
    return d


def arbeite(d, frei=False):
    """Ein Auftrag mit seinem Namen läuft."""
    ende = threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    d._task_with_key, d._task_overheard = True, frei
    return ende


def test_redet_er_frei_hinein_verliert_der_auftrag_seine_rechte(pc):
    d = pc()
    ende = arbeite(d)
    assert d.from_the_user()
    satz = "Nimm doch lieber die von letzter Woche"
    sprich(d, satz)
    bis = time.monotonic() + 3
    while not d.everyday._additions and time.monotonic() < bis:
        time.sleep(0.01)
    hinein = d.everyday.interjections()
    text = "\n".join(hinein) if isinstance(hinein, (list, tuple)) else str(hinein)
    assert satz in text and "Ihren Namen sagte er nicht" in text and "war es nicht für Sie" in text
    assert d._task_overheard and d._task_with_key is False and not d.from_the_user() and d.only_card() and d.others_may_speak()
    assert satz not in " ".join(str(x) for x in (d.tools._wording(),))  # es gilt nie als verlangt
    ende.set()
    fertig(d)


def test_vorgemerkt_behaelt_ein_freier_satz_seine_herkunft(pc):
    d = pc()
    ende = arbeite(d)
    d.everyday.note_for_later("Öffne Spotify", OVERHEARD)
    assert d.everyday.noted[0][2] is OVERHEARD
    ende.set()
    fertig(d)
    assert zeilen(d, "satz")[-1]["frei"] is True and zeilen(d, "satz")[-1]["taste"] is False


@pytest.mark.parametrize("was", ["still", "anruf"])
def test_vorgemerktes_ohne_namen_kommt_nicht_mitten_im_anruf(pc, was):
    d = pc()
    ende = arbeite(d)
    d.everyday.note_for_later("Räum meinen Desktop auf", OVERHEARD)
    setattr(*((d.quiet, "is_on", True) if was == "still" else (d.lage, "anruf", True)))
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


def test_was_er_spaeter_tut_bekommt_die_rechte_nicht_zurueck(da):  # noqa: F811
    """"Wenn der Film da ist, dann ...": Der Auftrag danach kommt Minuten später und ist genau so frei wie der erste (watching.Watch.is_overheard)."""
    d, w = da()
    frei = {}
    for wie in (OVERHEARD, True):
        d.claude.antworten = [ruf(datei="film", danach=True), antwort("Ich melde mich.")]
        w.files = []
        with d._sentence_lock:
            d._handle_sentence("Schau zu, bis der Film da ist, und öffne ihn dann", wie)
        fertig(d)
        assert d._task_overheard is (wie is OVERHEARD) and d._sentence_overheard is False
        sprich(wie_am_pc(d, "immer"), "Morph, wie spät ist es?")  # dazwischen redet er mit ihm über etwas anderes
        fertig(d)
        assert not d._task_overheard
        w.files = [datei("film.mp4", 9000, 9.0)]
        n = len(d.claude.auftraege)
        lauf(d, w, 2)
        fertig(d)
        assert len(d.claude.auftraege) == n + 1
        frei[wie is OVERHEARD] = (d._task_overheard, d.from_the_user())
    assert frei == {True: (True, False), False: (False, True)}


def test_ein_auftrag_ohne_namen_stoesst_keinen_reflex_an(pc):
    d = pc()
    d._sentence_overheard, d.reflexes = True, N(all_reflexes=["x"], meant=lambda text, vorn: "x")
    b = understand("Spiel mal für mich")
    assert d._meant_reflex(b, b.text) is b
    d._sentence_overheard = False
    d.no_modes._front = None
    assert d._meant_reflex(b, b.text).kind == "reflex"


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
            d.everyday.voice_done()
        weg = ("zeit", "seit_satzende_s", "erkennung_s", "sekunden", "s", "dauer_s")
        return {"auftraege": d.claude.auftraege, "gesagt": d.voice.said, "auf": d.apps.auf, "karten": [k["aktion"] for k in karten(d)], "blasen": blasen(d), "modus": d.config["ohr"]["immer_zuhoeren"],
                "rechte": (getattr(d, "_task_with_key", None), d._task_overheard), "protokoll": [(z["ereignis"], z.get("grund"), z.get("taste")) for z in d.log.lines if not z["ereignis"].startswith("gemeint") and z["ereignis"] not in weg]}
    assert spiele("frei") == spiele("morph")


def test_er_zeigt_es_aber(pc):
    d = sag(pc("JA 9", handelt=False), "Räum meinen Desktop auf")
    assert d.claude.auftraege == [] and [p["wie"] for p in d.stage.post if p["art"] == "merkt"] == ["ring", "voll"] and zeilen(d, "gemeint")[0]["stufe"] == "anzeigen"


def test_bei_name_taste_und_immer_ist_nichts_davon_da(pc):
    for modus in ("morph", "immer"):
        d = pc(modus=modus)
        d.set_up_addressed()
        assert d._addressed is None and not d.listens_freely() and not d.acts_freely()  # auch mit frei_handeln = true in der Datei
        sprich(d, "Räum meinen Desktop auf")
        fertig(d)
        assert urteile(d) == [] and not d._task_overheard and len(d.claude.auftraege) == (modus == "immer")


def test_in_seinen_eigenen_satz_hinein_urteilt_er_nicht(pc):
    d = pc()
    d.voice.speaking.set()
    sprich(d, "Räum meinen Desktop auf")
    time.sleep(0.15)
    assert urteile(d) == [] and d.ask.kam == []


# -- Einstellen ----------------------------------------------------------------------------------------------------------------------------------------
def test_worauf_er_hoert_als_vierte_wahl(bau):  # noqa: F811
    bau()
    e = settings_catalog
    assert "frei" in e.LISTENING_MODES
    datei = lambda: configuration.read(configuration.ROOT).values  # noqa: E731
    e.change_file_only(datei(), e.LISTENING, "frei")
    k = datei()
    assert e.listening_mode(k) == "frei" and k["ohr"]["modus"] == "frei" and k["ohr"].get("frei_handeln") is not True  # Vorgabe: Er zeigt nur
    k["ohr"]["modus"] = "irgendwas"
    assert e.listening_mode(k) == "name"


@pytest.mark.parametrize("wert", ["ja", 1, "true", None, "an"])
def test_nur_ein_ausdrueckliches_true_laesst_ihn_handeln(pc, wert):
    d = pc()
    d.config["ohr"]["frei_handeln"] = wert
    assert not d.acts_freely()


def test_umschalten_auf_frei_und_zurueck(pc, monkeypatch):
    d = pc(modus="morph")
    gestellt = []
    monkeypatch.setattr(type(d), "set_up_voice_approval", lambda self: gestellt.append(self.config["ohr"]["modus"]))
    monkeypatch.setattr(free_talk.SubscriptionWay, "warm_up", lambda self: None)
    d.way, d.config["ohr"]["frei_handeln"] = "abo", False
    d._check_edge = lambda: None
    d.ear.listening.clear()
    satz = d.listening_mode("frei")
    g = d._addressed
    assert g is not None and d.ear.listening.is_set() and "Punkt" in satz and gestellt == ["frei"] and d.config["ohr"]["modus"] == "frei"
    d.listening_mode("morph")
    assert d._addressed is None and gestellt == ["frei", "morph"] and d.config["ohr"]["modus"] == "morph"
    ende = time.monotonic() + 2
    while not g._closed and time.monotonic() < ende:
        time.sleep(0.01)
    assert g._closed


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
    assert d.config["ohr"]["modus"] == "morph" and d.config["ohr"]["frei_handeln"] is not True and settings_catalog.listening_mode(configuration.read(configuration.ROOT).values) == "name"
    assert karten(d)  # der Knopf dazu steht da


def test_ein_klick_schaltet_das_handeln_ein(pc, monkeypatch):
    d = pc(handelt=False)
    d.claude.antworten = [rufe(at.ruf("einstellung", was="einzeln", name="Ohne Namen handeln", neu="an")), antwort("OK")]
    sprich(d, "Morph, tu es doch auch, wenn ich deinen Namen nicht sage")
    fertig(d)
    assert not d.acts_freely()
    karten(d)[-1]["tut"]("ja")
    ende = time.monotonic() + 3
    while not d.acts_freely() and time.monotonic() < ende:
        time.sleep(0.01)
    assert d.acts_freely() and configuration.read(configuration.ROOT)["ohr"]["frei_handeln"] is True
    assert settings_catalog.change(d, "ohr.frei_handeln", False) == settings_catalog.AT_ONCE and not d.acts_freely()


def test_kein_wort_davon_im_protokoll(pc):
    satz = "Backe Quittenkuchen für Tante Olga"
    for sagt in ("JA 9", "NEIN 9", "UNKLAR 4"):
        d = sag(pc(sagt), satz)
        text = json.dumps([z for z in d.log.lines if z["ereignis"].startswith("gemeint")], ensure_ascii=False)
        assert text != "[]" and not any(w in text for w in satz.split() if len(w) > 3)
