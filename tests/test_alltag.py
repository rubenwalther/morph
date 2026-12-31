"""Alltagsszenen eines Studenten durch den ganzen Weg: vom Satz (_satz) bis zur Antwort, mit Attrappen nur für Windows und den Claude-Dienst.
Jede Szene hält fest, was ein vernünftiger Mensch erwartet: keine unnötige Karte, kein stilles Nichts, kein Satz, den man wiederholen muss."""
import queue
import re
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from api_errors import connection_error, status_error  # noqa: E402
from morph.graphics import motion  # noqa: E402
from morph.language import help_topics, understanding  # noqa: E402
from morph.brain import api_brain  # noqa: E402
from morph.common import configuration, costs, texts  # noqa: E402
from morph.core.orchestrator import Morph  # noqa: E402
from morph.desktop.apps import AppDirectory  # noqa: E402
from morph.tasks.long_task import LongTask  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, check  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from morph.overlay.sticky_notes import StickyNotes  # noqa: E402

QUELLE, R = configuration.ROOT, configuration.read().rules
KENNT = {"spotify", "word", "chrome", "vs code", "excel", "editor"}.__contains__
SENDEN = Target("chrome.exe", "Gmail", "Senden", "button")


class Mund:
    def __init__(self): self.said, self.speaking, self.sounding, self.muted, self.is_on = [], threading.Event(), threading.Event(), False, True
    def say(self, t): self.said.append(t)
    def silence(self): self.speaking.clear()
    def words_since(self, when): return [str(s[1]) if isinstance(s, tuple) else str(s) for s in self.said]
    def quiet_since(self): return None if self.speaking.is_set() else time.monotonic()  # only just


class Claude:
    """Spielt Antworten ab, sonst "Erledigt.", und merkt sich, welche Aufträge ankamen und was er zuletzt zurückbekam."""
    def __init__(self): self.antworten, self.auftraege, self.zurueck, self.warte, self.beta = [], [], "", None, N(messages=self)

    def stream(self, messages, **kw):
        if len(messages) == 1:
            self.auftraege.append(messages[0]["content"][-1]["text"].split("Auftrag: ")[-1])
        else:
            self.zurueck = str(messages[-1]["content"])
        if self.warte is not None:
            self.warte.wait(5)
        a = self.antworten.pop(0) if self.antworten else at.antwort(at.text("Erledigt."))
        if isinstance(a, Exception):
            raise a
        return Strom(a)


class Strom:
    def __init__(self, a): self.a = a
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __iter__(self): return iter([1])
    def get_final_message(self): return self.a


class Apps(AppDirectory):
    def launch(self, name):
        self.auf.append(name)
        return True, texts.T("apps.oeffnet", name=name)


@pytest.fixture
def bau(tmp_path, monkeypatch):
    for n in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / n).write_text((QUELLE / n).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)

    def neu(modus="morph", opus=False):
        d = object.__new__(Morph)
        k = d.config = configuration.read()
        k["ohr"]["modus"], k["ohr"]["sprache"] = modus, "de"
        k["gehirn"]["modell"] = "claude-opus-5-5" if opus else "claude-sonnet-5-5"
        d.log, d.way, d.stage, d.voice, d.debug = EventLog(None), "api", at.Buehne(), Mund(), False
        d.stop, d.work, d.ear, d.card_mail = threading.Event(), None, N(listening=threading.Event(), recognising_key=threading.Event(), talking=lambda: False, is_recording=lambda nr: False), queue.Queue()
        d.ear.listening.set()
        d.talk_key = type("Taste", (), {"is_stuck": False, "since": None, "__call__": lambda s: False})()
        d.approval_card = ApprovalCard(d.stage, d.voice, d.card_mail, d.talk_key, d.stop, 1.0, 0.1, d.log, key_name=lambda: "die rechte Umschalttaste")
        d.apps = Apps({}, {n: n for n in ("spotify", "word", "excel", "visual studio code", "google chrome")})
        d.apps.auf, d.zu = [], []
        d.hands = d.hand = at.Haende()
        d.hands.open = [N(process="notepad.exe", title="Unbenannt - Editor", hwnd=3, minimized=False)]
        d.windows, d.circles = N(close_window=d.zu.append, keep_awake=lambda an: True), N(has_any=lambda: False)
        d.figure = Figure(d.stage.send, task=d.is_busy, card=lambda: d.approval_card.open)
        d.tools = Toolbox(d.hands, at.Augen(), d.stage, d.voice, d.approval_card, k.rules, d.log, d.stop)
        d.tools.card_policy.from_chat = lambda: d.chat.task_from_chat  # as the main program connects it
        d._own_window_away = d.report_screen = lambda: None
        d.claude = Claude()
        d.brain = api_brain.ApiBrain(d.claude, d.tools, k, costs.CostBook(tmp_path / "k.json", 1.0, 5.0, 40.0), d.log)
        d.cost_book, d.ways = d.brain.cost_book, {"api": d.brain}
        d.tools.card_policy.model_and_way, d.tools.card_policy.always_wait = lambda: (k["gehirn"]["modell"], d.way), d.only_card
        d.notes = d.tools.features.notes = StickyNotes(None, d.stage.send)
        d.long_task = d.tools.features.long_task = LongTask(d.brain.run_task, d.stop, d.notes, d.log, tmp_path / "d.json")
        d.long_task.without_limits = d.tools.brain.is_persistent = d._without_limits
        d.folder, d._swarm_leader, d.recording, d._sentence_lock = N(is_open=False, name="", hint="", was_looked_up=False, close=lambda: None, stop_reading=lambda: None), None, None, threading.Lock()
        d.curtain, d.memory_sentence = N(switch=lambda an, **kw: True), lambda: "8 GB frei."
        return d
    return neu


def fertig(d, s=6):
    """Bis nichts mehr läuft, auch nichts Vorgemerktes."""
    ende, ruhig = time.monotonic() + s, 0
    while time.monotonic() < ende and ruhig < 4:
        ruhig = 0 if d.is_busy() or d.everyday.noted or d.everyday._thread is not None else ruhig + 1  # der Faden holt es noch heraus: sonst rot, sobald der Rechner viel zu tun hat
        time.sleep(0.01)
    assert not d.is_busy()


def sagen(d, *saetze, taste=True):
    for s in saetze:
        d.take_sentence(s, taste)
        fertig(d)
    return d


def blasen(d): return " | ".join(p["text"] for p in d.stage.post if p["art"] == "sage")
def karten(d): return [p for p in d.stage.post if p["art"] == "karte"]
def antwort(t): return at.antwort(at.text(t))


# -- 1. Ein Satz, ohne Claude, sofort -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, geoeffnet", [("Öffne Spotify", "spotify"), ("Kannst du bitte mal Word öffnen?", "word"), ("Könntest du mir Excel aufmachen", "excel"),
                                             ("Spotify starten bitte", "spotify"), ("Can you open Word please?", "word")])
def test_programm_oeffnen(bau, satz, geoeffnet):
    d = sagen(bau(), satz)
    assert d.apps.auf == [geoeffnet] and not d.claude.auftraege
    assert not d.voice.said and any(p.get("text") for p in d.stage.post if p["art"] == "sage")  # er sieht es ja: nur die Blase


@pytest.mark.parametrize("satz", ["Öffne Word, nein, Excel", "Öffne Word und schreib einen Brief", "Such im Browser nach Rekursion", "Schreib eine Mail an Tim", "Kannst du mir helfen?",
                                  "Zeig mir meine Notizen", "Was steht morgen im Kalender?", "Rechne 12 mal 13", "Wie schalte ich das Mikrofon aus?", "Öffne Spottifei"])
def test_geht_im_wortlaut_an_claude(bau, satz):
    d = sagen(bau(), satz)
    assert d.claude.auftraege == [satz] and d.apps.auf == [] and d.voice.said == ["Erledigt."]


@pytest.mark.parametrize("satz", ["Schliess den Tab", "Close the tab", "Die Datei schliessen", "Datei öffnen"])
def test_ein_tab_ist_kein_programmname(bau, satz):
    """War ein Fehler: "Tab" steckt in "Tabelle1 - Excel", also schloss er Excel."""
    d = bau()
    d.hands.open.append(N(process="excel.exe", title="Tabelle1 Datei - Excel", hwnd=7, minimized=False))
    assert sagen(d, satz).zu == [] and d.claude.auftraege == [satz]


@pytest.mark.parametrize("satz, blase", [("Danke", "Gern."), ("Perfekt, danke dir", "Gern."), ("Sei still", "Bin still."), ("Vergiss es", "Okay."), ("Abbrechen", "Okay.")])
def test_kurze_worte_fragen_nie_claude(bau, satz, blase):
    d = sagen(bau(), satz)
    assert blase in blasen(d) and not d.claude.auftraege and not d.voice.said


def test_danke_aus_einem_video_ist_kein_auftrag(bau):
    d = sagen(bau("immer"), "Danke dir", "Vielen Dank.", "Vergiss es", taste=False)
    assert not d.claude.auftraege and not d.voice.said and not blasen(d)


# -- 2. Fragen nach ihm selbst --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, sagt", [
    ("Was kannst du alles?", "Programme öffnen"), ("What can you do?", "open programs"), ("Kannst du auch zuhören, ohne dass ich die Taste halte?", "«Hör immer zu»"),
    ("Kannst du immer zuhören?", "«Hör immer zu»"), ("Muss ich immer die Taste halten?", "«Hör immer zu»"), ("Wie stelle ich den Videomodus ein?", "«Videomodus an»"),
    ("Was macht der Ordner-Modus?", "«Was steht in meinen Unterlagen zu Eigenwerten»"), ("Wie schalte ich deine Stimme aus?", "«Stimme aus»"), ("Wie wechsle ich die Sprechtaste?", "uv run morph taste"),
    ("Warum fragst du immer?", "zeige ich es zuerst"), ("Hör auf zu fragen", "nur noch bei Wichtigem zeigen"), ("Welches Modell nutzt du gerade?", "Sonnet über die API"),
    ("Hörst du immer zu?", "Ich höre auf Morph"), ("Bist du noch da?", "ich bin da")])
def test_fragen_nach_ihm_selbst(bau, satz, sagt):
    d = sagen(bau(), satz)
    assert sagt in d.voice.said[0] and not d.claude.auftraege and len(d.voice.said) == 1


def test_was_kannst_du_zeigt_die_saetze_auf_der_tafel(bau):
    d = sagen(bau(), "Hilfe")
    gezeigt = next(p for p in d.stage.post if p["art"] == "zeichne")
    assert "Hör immer zu" in str(gezeigt) and not d.claude.auftraege


def test_gefragt_angeboten_und_mit_ja_erledigt(bau):
    d = sagen(bau(), "Kannst du immer zuhören?", "Ja")
    assert d.always_listens() and not d.claude.auftraege
    sagen(d, "Wie schalte ich den Persistent-Modus ein?", "Ja, mach")
    assert configuration.is_persistent(d.config)
    sagen(d, "Wie schalte ich den Persistent-Modus wieder aus?", "Ja bitte")
    assert not configuration.is_persistent(d.config)


def test_hoeflich_gebeten_ist_gebeten(bau):
    assert configuration.is_persistent(sagen(bau(), "Kannst du den Persistent-Modus anmachen?").config)


def test_stimme_aus_und_wieder_an(bau):
    d = sagen(bau(), "Stimme aus")
    assert d.voice.is_on is False and configuration.read(configuration.ROOT)["mund"]["an"] is False
    assert sagen(d, "Stimme an").voice.is_on is True


# -- 3. Ohne Taste: einmal "ja" statt alles nochmals ----------------------------------------------------------------------------
@pytest.mark.parametrize("satz, geschehen", [
    ("Morph, hör immer zu", lambda d: d.always_listens()), ("Morph, Persistent-Modus an", lambda d: configuration.is_persistent(d.config)), ("Morph, langer Auftrag: sortier die Downloads", lambda d: d.claude.auftraege)])
def test_nur_mit_taste_dann_genuegt_ja(bau, satz, geschehen):
    d = sagen(bau(), satz, taste=False)
    assert not geschehen(d) and "Soll ich" in d.voice.said[0] and "Sprechtaste" not in d.voice.said[0] and karten(d)  # eine Frage, dazu Ja und Nein zum Anklicken
    sagen(d, "Morph, ja", taste=False)  # ohne Taste gilt es nie, das könnte ein Video sein
    assert not geschehen(d) and "auf «Ja» klicken" in d.voice.said[-1]
    assert geschehen(sagen(d, "Ja"))


@pytest.mark.parametrize("satz, geschehen", [
    ("Morph, nimm Opus", lambda d: "opus" in d.config["gehirn"]["modell"]), ("Morph, schliess den Editor", lambda d: d.zu == [3]), ("Morph, Stimme aus", lambda d: d.voice.is_on is False)])
def test_nur_umstellen_da_genuegt_ein_gesprochenes_ja(bau, satz, geschehen):
    d = sagen(bau(), satz, taste=False)
    assert not geschehen(d) and "Soll ich das tun?" in d.voice.said[0]
    d.everyday.voice_done()
    sagen(d, "Hast du das Brot gekauft?", "Und die Milch", taste=False)  # Gespräch im Zimmer: weder Ja noch Nein, er wartet weiter
    assert not geschehen(d) and not d.claude.auftraege
    assert geschehen(sagen(d, "Ja genau, das meinte ich", taste=False)) and not d.claude.auftraege


def test_ein_nein_auf_seine_frage(bau):
    d = sagen(bau(), "Morph, nimm Opus", taste=False)
    d.everyday.voice_done()
    vorher = d.config["gehirn"]["modell"]
    sagen(d, "Nein", taste=False)
    assert d.voice.said[-1] == "Gut." and d.config["gehirn"]["modell"] == vorher and not d.claude.auftraege
    sagen(d, "Morph, nimm Opus", taste=False)
    d.everyday.voice_done()
    assert "sonnet" in sagen(d, "Nein, ich meinte nimm Sonnet", "Ja", taste=False).config["gehirn"]["modell"] or "sonnet" in d.config["gehirn"]["modell"]


def test_nach_zwoelf_sekunden_braucht_das_ja_wieder_seinen_namen(bau):
    d = sagen(bau(), "Morph, nimm Opus", taste=False)
    d.everyday.voice_done()
    d.everyday.question_until = d._awake_until = time.monotonic() - 1
    vorher = d.config["gehirn"]["modell"]
    assert sagen(d, "Ja", taste=False).config["gehirn"]["modell"] == vorher
    assert "opus" in sagen(d, "Morph, ja", taste=False).config["gehirn"]["modell"]


def test_ein_angebot_gilt_nur_fuer_den_naechsten_satz(bau):
    d = sagen(bau(), "Morph, hör immer zu", taste=False)
    sagen(d, "Wie spät ist es?", "Ja")
    assert not d.always_listens() and d.claude.auftraege == ["Wie spät ist es?", "Ja"]


# -- 4. Weiterreden, während er arbeitet ----------------------------------------------------------------------------------------
def waehrend(d, *saetze, taste=True, erster="Fass die Vorlesung zusammen"):
    d.claude.warte = threading.Event()
    d.take_sentence(erster, True)
    ende = time.monotonic() + 3
    while not d.claude.auftraege and time.monotonic() < ende:  # erst, wenn er wirklich daran arbeitet
        time.sleep(0.005)
    for s in saetze:
        d.take_sentence(s, taste)
    mitten = list(d.voice.said)
    d.claude.warte.set()
    fertig(d)
    return mitten


def test_saetze_waehrend_der_arbeit_gehen_nicht_verloren(bau):
    d = bau()
    mitten = waehrend(d, "Öffne danach Spotify", "Und such das Skript von Analysis")
    assert mitten == [] and "Verstanden: Öffne danach Spotify" in blasen(d)  # zeigen, nicht ansagen
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen", "Öffne danach Spotify", "Und such das Skript von Analysis"]


def test_waehrenddessen_mit_weckwort(bau):
    d = bau()
    waehrend(d, "Morph, öffne Spotify", taste=False)
    assert d.apps.auf == ["spotify"] and d._task_with_key is False  # dieselben Rechte wie sofort gesagt


def test_waehrenddessen_im_modus_immer_ohne_weckwort(bau):
    """Vielleicht ein Video: nicht ausführen, aber zeigen, wie es ginge."""
    d = bau("immer")
    assert waehrend(d, "Und dann das Wetter für morgen", taste=False) == [] and "Mit «Morph» davor" in blasen(d) and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz", ["Stopp, nimm die andere Vorlesung", "Nein, ich meinte die andere Vorlesung"])
def test_mitten_drin_korrigiert(bau, satz):
    d = bau()
    waehrend(d, satz)
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen", satz] and d.voice.said == ["Erledigt."]  # kein "Angehalten" dazwischen


def test_berichtigt_er_ihn_beim_schlusssatz_ist_der_falsche_nicht_mehr_zu_hoeren(bau):
    """Er hatte schon etwas getan, also beginnt er nicht von vorn; aber was er jetzt noch sagen wollte, gilt nicht mehr."""
    d = bau()
    d.claude.antworten = [at.antwort(at.ruf("fenster_liste")), at.antwort(at.text("Die Physikvorlesung handelt von Wellen."))]
    echt = d.claude.stream

    def stream(messages, **kw):
        if len(messages) == 3:
            d.take_sentence("Nein, ich meinte die andere Vorlesung", True)
        return echt(messages, **kw)
    d.claude.stream = stream
    sagen(d, "Fass die Vorlesung zusammen")
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen", "Nein, ich meinte die andere Vorlesung"] and d.voice.said == ["Erledigt."]


@pytest.mark.parametrize("satz", ["Stopp", "Abbrechen", "Vergiss es"])
def test_abbrechen_loescht_auch_vorgemerktes(bau, satz):
    d = bau()
    waehrend(d, "Öffne danach Spotify", satz)
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen"] and d.apps.auf == []


@pytest.mark.parametrize("satz, pruefen", [
    ("Persistent-Modus aus", lambda d: not configuration.is_persistent(d.config)), ("Nur noch auf Morph", lambda d: not d.always_listens()), ("Wie viel Speicher ist frei?", lambda d: "8 GB frei." in d.voice.said),
    ("Wisch weg", lambda d: "Weggewischt" in blasen(d)), ("Bist du noch dran?", lambda d: "Ich arbeite an «" in d.voice.said[0])])
def test_harmloses_geht_auch_mitten_in_der_arbeit(bau, satz, pruefen):
    d = bau("immer")
    d.config.values.setdefault("dauer", {})["immer"] = False
    assert waehrend(d, satz) != ["Ich arbeite noch am letzten Auftrag, das mache ich gleich danach."] and pruefen(d) and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz, taste", [("Mach das Mikrofon aus", True), ("Hör nicht mehr zu", True), ("Morph, Mikrofon aus", False)])
def test_das_mikrofon_geht_auch_mitten_in_der_arbeit_sofort_aus(bau, satz, taste):
    """Wie ein Klick darauf: Er hörte sonst weiter mit, bis der Auftrag fertig ist."""
    d = bau()
    d.ear.listening.set()
    d.claude.warte = threading.Event()
    d.take_sentence("Fass die Vorlesung zusammen", True)
    ende = time.monotonic() + 3
    while not d.claude.auftraege and time.monotonic() < ende:
        time.sleep(0.005)
    d.take_sentence(satz, taste)
    assert not d.ear.listening.is_set() and not d.everyday.noted and d.is_busy() and "Ich höre nicht mehr mit" in blasen(d)
    d.claude.warte.set()
    fertig(d)
    assert not d.ear.listening.is_set() and d.claude.auftraege == ["Fass die Vorlesung zusammen"]


def test_in_einer_besprechung_ist_es_auch_mittendrin_deren_mikrofon(bau):
    d = bau()
    d.ear.listening.set()
    d.hands.find_window = lambda n: n == "zoom" or None
    waehrend(d, "Mach das Mikrofon aus")
    assert d.ear.listening.is_set() and d.claude.auftraege[-1] == "Mach das Mikrofon aus"


def test_nahm_er_die_maus_ist_nichts_beendet_und_das_vorgemerkte_kommt_dran(bau):
    """Bis zum 24.12.2026 hörte er dann ganz auf."""
    d = bau()
    d.claude.antworten = [at.antwort(at.ruf("type", True, text="Hallo")), at.antwort(at.ruf("type", True, text="Welt"))]
    d.hands.remember_mouse = lambda: setattr(d.hands, "weg", True)
    waehrend(d, "Öffne danach Spotify")
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen", "Öffne danach Spotify"] and "Nicht mehr gemacht" not in blasen(d) and d.everyday.last_outcome == "fertig"


def test_ein_fehler_nach_einem_gestoppten_auftrag_verwirft_nicht_was_er_sagte(bau):
    """Der eine gestoppt, der nächste umkreist (d.run_task, ohne den Weg über everyday.takes) und an einem Fehler zu Ende: Er galt noch als gestoppt, und der Satz mittendrin fiel weg."""
    d = bau()
    waehrend(d, "Stopp")
    assert d.everyday.last_outcome == "gestoppt"
    d.claude.antworten, d.claude.warte = [RuntimeError("Verbindung weg")], threading.Event()
    d.run_task("Was ist das hier?")
    d.take_sentence("Such danach das Skript", True)
    d.claude.warte.set()
    fertig(d)
    assert d.claude.auftraege[-1] == "Such danach das Skript" and "Nicht mehr gemacht" not in str(blasen(d))


def test_vorgemerktes_sendet_nie_mit_countdown(bau, monkeypatch):
    monkeypatch.setattr("morph.tasks.everyday.JUST_SAID_S", -1.0)  # als hätte der Nutzer lange gewartet
    d = bau(opus=True)
    d.hands.target_at = lambda x, y: SENDEN
    d.claude.antworten = [antwort("Fertig."), at.antwort(at.ruf("left_click", True, coordinate=[50, 50])), antwort("Der Entwurf ist noch da.")]
    waehrend(d, "Schick danach die Mail an Tim")
    assert not d.hands.taten() and all("sekunden" not in k for k in karten(d)) and karten(d)


def test_nach_langer_zeit_fragt_er_zuerst(bau, monkeypatch):
    monkeypatch.setattr("morph.tasks.everyday.STALE_S", -1.0)
    d = bau()
    waehrend(d, "Such das Skript")
    assert len(d.claude.auftraege) == 1 and "Soll ich das jetzt machen?" in d.voice.said[-1]
    assert sagen(d, "Ja").claude.auftraege[-1] == "Such das Skript"


@pytest.mark.parametrize("redet", [True, False])
def test_die_karte_zu_einer_frage_sagt_ob_er_sie_gleich_noch_spricht(bau, redet):
    """Die Bühne erfährt sonst erst später, dass er redet: Bis dahin hätte sich Aurora schon zur Karte geöffnet und müsste gleich wieder zurück."""
    d = bau()
    if redet:
        d.voice.speaking.set()
    d.everyday._show_buttons("Mach das Mikrofon aus", "Soll ich das Mikrofon ausschalten?")
    assert karten(d)[-1].get("spricht", False) is redet


# -- 5. Rückfragen und Weitermachen ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("modus, taste, wort", [("morph", True, "Analysis"), ("morph", False, "Die von Analysis"), ("immer", False, "Ja"), ("immer", False, "Egal")])
def test_auf_eine_rueckfrage_genuegt_die_antwort(bau, modus, taste, wort):
    d = bau(modus)
    d.claude.antworten = [antwort("Welche, Analysis oder Physik?")]
    d.claude.warte = threading.Event()
    d.take_sentence("Morph, öffne die Übung", False)
    d.voice.speaking.set()  # er spricht die Frage noch
    d.claude.warte.set()
    fertig(d)
    d.voice.speaking.clear()
    d._speaking_changed(False)
    d.take_sentence("Analysis oder Physik?", False, own=True)  # der Nachhall seiner eigenen Stimme ist keine Antwort
    fertig(d)
    sagen(d, wort, taste=taste)
    assert d.claude.auftraege == ["öffne die Übung", wort]


def test_ohne_rueckfrage_bleibt_das_weckwort_noetig(bau):
    d = sagen(bau(), "Morph, öffne die Übung", "Und dann war ich in der Migros", taste=False)
    assert d.claude.auftraege == ["öffne die Übung"]


def test_mach_weiter_macht_weiter(bau):
    d = bau()
    d.claude.antworten = [connection_error("weg")]
    sagen(d, "Such die Folien von gestern", "Mach weiter")
    assert "Internet" in d.voice.said[0] and d.claude.auftraege == ["Such die Folien von gestern", "Mach weiter"]


def test_weiter_weckt_wenn_er_schlaeft(bau):
    d = sagen(bau(), "Such die Folien von gestern", "Schlaf")
    d.figure.sleep(True)
    d.take_sentence("Morph, weiter", False)
    assert not d.figure.asleep and len(d.claude.auftraege) == 1


def test_angehaltener_langer_auftrag_geht_mit_weiter_weiter(bau):
    d = bau()
    d.long_task.progress.goal, d.long_task.progress.open = "Sortier die Downloads", ["Bilder"]
    d.brain.history = [(time.monotonic(), "Sortier die Downloads", "Angehalten")]
    d.take_sentence("Mach weiter", False)  # nicht an ihn gerichtet
    assert not d.claude.auftraege
    d.take_sentence("Morph, mach weiter", False)  # wie "Bleib dran": auch ohne Taste, dann aber ohne deren Rechte
    fertig(d)
    assert d.claude.auftraege[0].startswith("Sortier die Downloads") and "Offen:\n- Bilder" in d.claude.auftraege[0] and d._task_with_key is False


# -- 6. Karten in eigenen Worten ------------------------------------------------------------------------------------------------
def karte(d, *saetze, taste=True, lage=SENDEN):
    """Claude klickt auf "Senden"; der Nutzer antwortet auf die Karte."""
    d.hands.target_at = lambda x, y: lage
    d.tools.new_image()
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[50, 50])), antwort("Gut.")]
    d.take_sentence("Schick die Mail ab", True)
    ende = time.monotonic() + 3
    while not d.approval_card.open and time.monotonic() < ende:
        time.sleep(0.005)
    for s in saetze:
        d.take_sentence(s, taste)
        time.sleep(0.05)
    fertig(d)
    return any(t[0] == "left_click" for t in d.hands.taten())


@pytest.mark.parametrize("satz", ["Ja, mach.", "Ja mach das", "Passt", "Ok go", "Schick ab", "Ja, sieht gut aus, schick ab", "Los geht's", "Do it", "Send it"])
def test_ja_in_eigenen_worten_nur_mit_taste(bau, satz):
    d = bau()
    assert karte(d, satz)
    d2 = bau()
    assert not karte(d2, satz, taste=False) and any("ein Klick auf der Karte" in s for s in d2.voice.said)


@pytest.mark.parametrize("satz", ["Ja", "Okay", "Sieht gut aus", "Ja, bitte"])
def test_nur_ja_schickt_nicht_ab_sagt_aber_was_fehlt(bau, satz):
    d = bau()
    assert not karte(d, satz) and any("auf der Karte klicken" in s for s in d.voice.said) and "nicht geantwortet" in d.claude.zurueck


@pytest.mark.parametrize("satz", ["Nee", "Nee, anders", "Lass es", "Lieber nicht", "Vergiss es", "Ich will das doch nicht senden", "No"])
def test_nein_in_eigenen_worten(bau, satz):
    d = bau()
    assert not karte(d, satz) and "das nicht freigegeben" in d.claude.zurueck and "Entwurf verfallen." not in d.voice.said


@pytest.mark.parametrize("satz", ["Nein, schreib Dienstag statt Montag", "Schreib noch Grüsse drunter", "Ja, aber an Tom", "Ja, lösch das", "Was steht da drin?"])
def test_aenderungswunsch_kommt_bei_claude_an(bau, satz):
    d = bau()
    assert not karte(d, satz) and f"«{satz}»" in d.claude.zurueck and not d.long_task.progress.refused


def test_warte_kurz_haelt_die_karte_offen(bau):
    d = bau()
    assert karte(d, "Warte kurz", "Ja, mach") and "Ich warte." in d.voice.said


def test_gerede_im_zimmer_ist_keine_antwort_auf_die_karte(bau):
    d = bau()
    karte(d, "Und dann war ich gestern in der Migros", "Das glaube ich eigentlich nicht, das war doch letzte Woche", taste=False)
    assert not any("verstanden" in s for s in d.voice.said) and "nicht geantwortet" in d.claude.zurueck


def test_loesch_es_ist_nur_beim_loeschen_ein_ja():
    assert understanding.approval_word("Ja, lösch es", "Klick Knopf 'Löschen' (löschen)") == "ja" and understanding.approval_word("Ja, lösch es", "Klick Knopf 'Senden' (senden)") == ""


@pytest.mark.parametrize("satz", ["Nee", "Nein, schreib Dienstag statt Montag", "Warte kurz", "Moment mal", "Lass das", "Ich will das doch noch nicht senden", "Wait, not yet"])
def test_countdown_haelt_bei_jedem_wort_das_bremst(bau, satz):
    """War ein Fehler: Nur ein kurzes "Nein" hielt an, nach "Nein, schreib Dienstag" ging die Mail trotzdem weg."""
    d = bau(opus=True)
    assert not karte(d, satz, taste=False) and karten(d)[0].get("sekunden")


def test_nach_warte_braucht_der_countdown_ein_ja(bau):
    d = bau(opus=True)
    assert karte(d, "Warte kurz", "Ja, mach")
    assert "sekunden" not in karten(d)[1]


def test_nein_in_der_bedenkzeit():
    q, stopp, m = queue.Queue(), threading.Event(), at.Mund()
    f = ApprovalCard(at.Buehne(), m, q, lambda: False, stopp, 1, 1.0, EventLog(None))
    threading.Timer(0.1, lambda: q.put(("abschicken", True, 0))).start()
    threading.Timer(0.3, lambda: q.put(("Nein, doch nicht, da fehlt noch etwas", False, 0))).start()
    assert f.ask("Mail", "x", "y") is False and "Abgebrochen." in m.said


# -- 7. Karten, die es nicht braucht ----------------------------------------------------------------------------------------------
MAIL = "Hallo Tim\n\nkommst du morgen?\n\nGruss"


@pytest.mark.parametrize("text, lage, soll", [
    (MAIL, Target("chrome.exe", "Gmail", "Nachrichtentext", "edit"), ALLOWED), (MAIL, Target("msedge.exe", "Mail - Outlook", "Message body, press Alt+F10 to exit", "document"), ALLOWED),
    ("Hallo @Tim\n", Target("chrome.exe", "Gmail", "Nachrichtentext", "edit"), ASK), (MAIL, Target("chrome.exe", "Gmail", "Nachricht an Tim", "edit"), ASK),
    (MAIL, Target("chrome.exe", "WhatsApp", "Nachrichtentext", "edit"), ASK), (MAIL, Target("olk.exe", "Mail", "Nachrichtentext", "edit"), ASK),
    (MAIL, Target("chrome.exe", "Gmail", "Senden", "button"), ASK), (MAIL + "\t\n", Target("chrome.exe", "Gmail", "Nachrichtentext", "edit"), ASK),
    ("4242 4242 4242 4242\n", Target("chrome.exe", "Gmail", "Nachrichtentext", "edit"), FORBIDDEN)])
def test_absaetze_im_mailentwurf_brauchen_keine_karte(text, lage, soll):
    """Vorher zwei Karten je Mail: eine fürs Schreiben, eine fürs Senden. Senden fragt weiter, auch mit Strg+Enter."""
    assert check("type", {"text": text}, lage, R).kind == soll
    assert check("key", {"text": "ctrl+Return"}, Target("chrome.exe", "Gmail", "Nachrichtentext", "edit"), R).kind == ASK


@pytest.mark.parametrize("gesagt, url, soll", [
    ("Such auf Digitec nach einem Monitor mit 27 Zoll", "https://www.digitec.ch/de/search?q=monitor+27+zoll", ALLOWED), ("Such nach Monitoren auf Digitec", "https://www.digitec.ch/de/search?q=monitor", ALLOWED),
    ("Such auf Brack nach einem Monitor", "https://www.brack.ch/search?q=monitor+passwort+hund", ASK), ("Bestätige id 5", "https://a.example/?id=5", ASK),
    ("Schreib Tim Hallo", "https://wa.me/41790000000?text=hallo", ASK), ("Such nach 27", "https://a.example/s?q=2716", ASK), ("Such nach Monitor", "https://a.example/s?q=monitor#geheim", ASK), ("", "https://a.example/s?q=monitor", ASK),
    ("Such nach Monitor", "https://www.paypal.com/s?q=monitor", FORBIDDEN), ("Such nach a", "http://192.168.1.1/s?q=a", FORBIDDEN)])
def test_suche_mit_seinen_eigenen_worten_braucht_keine_karte(gesagt, url, soll):
    assert check("webseite", {"url": url, "gesagt": gesagt}, Target(), R).kind == soll


def test_suche_auf_einer_seite_ganz(bau):
    d = bau()
    d.claude.antworten = [at.antwort(at.ruf("webseite", url="https://www.digitec.ch/de/search?q=monitor"))]
    sagen(d, "Such auf Digitec nach einem Monitor")
    assert not karten(d) and ("webseite", "https://www.digitec.ch/de/search?q=monitor") in d.hands.taten()


def test_enter_im_suchfeld():
    assert check("key", {"text": "Return"}, Target("chrome.exe", "Digitec", "Suchbegriff eingeben", "edit"), R).kind == ALLOWED
    assert check("key", {"text": "Return"}, Target("chrome.exe", "Forum", "Kommentar eingeben", "edit"), R).kind == ASK


# -- 8. Störungen: gesagt, warum, und was jetzt geht --------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "fehler, sagt",
    [
        (connection_error("x"), "Internet"),
        (status_error("RateLimitError", "x"), "gleich nochmals"),
        (status_error("APIStatusError", "overloaded_error"), "überlastet"),
        (status_error("BadRequestError", "Your credit balance is too low"), "kein Guthaben"),
    ],
)
def test_stoerungen_sagen_was_jetzt_geht(bau, fehler, sagt):
    d = bau()
    d.claude.antworten = [fehler]
    sagen(d, "Such die Folien", "Nochmal")
    assert sagt in d.voice.said[0] and d.claude.auftraege == ["Such die Folien", "Nochmal"]


@pytest.mark.parametrize("sekunden, taste, meldet", [(1.5, True, 1), (0.5, True, 0), (1.5, False, 0)])
def test_gesprochen_aber_nichts_erkannt_ist_nie_still(sekunden, taste, meldet):
    from morph.audio import hearing
    o, gemeldet = hearing.Ear(None, {"immer_zuhoeren": True, "mikrofon": "", "sprache": "de"}, lambda: False), []
    o._transcribe, o.on_not_understood = lambda ton: "", lambda: gemeldet.append(1)
    o._recognise_end({"ton": [0.0] * int(sekunden * hearing.RATE), "mit_taste": taste, "eigen": False, "satzende": 0.0, "nr": 1, "uebernehmen_n": None})
    assert len(gemeldet) == meldet and o.sentences.empty()


# -- 9. Er kennt sich selbst: Anweisung an Claude, Hilfe und feste Befehle passen zusammen --------------------------------------------
def saetze_in(text): return re.findall(r"«([^»]+)»", text)


def arten_von(saetze): return {understanding.understand(s, KENNT, ["morph", "dirigent"]).kind for s in saetze}


@pytest.mark.parametrize("satz, teile", [("Was macht der Persistent-Modus?", ("bleibe ich an jedem Auftrag dran, bis er fertig ist", "frage ich dabei genauso wie sonst")),
                                         ("What does persistent mode do?", ("keep at every task until it's done", "I ask you just like I always do")), ("What's persistent mode?", ("keep at every task",)),
                                         ("Erklär mir den Persistent-Modus", ("genauso wie sonst",)), ("Persistent mode, what is that?", ("just like I always do",))])
def test_was_macht_der_persistent_modus_in_zwei_einfachen_saetzen(bau, satz, teile):
    """Der Kollege fragte es am 23.12.2026: was er tut, und dass er dabei genauso fragt. Kein Befehl zum Auswendiglernen, und einschalten will er ihn damit noch nicht."""
    texts.set_language("en" if "mode" in satz else "de")
    d = sagen(bau(), satz)
    gesagt = d.voice.said[0]
    assert all(t in gesagt for t in teile) and len(re.findall(r"[.!?](?:\s|$)", gesagt)) == 2 and len(d.voice.said) == 1 and d.everyday.offer is None and not d.claude.auftraege
    texts.set_language("de")
    assert "Soll ich das gleich tun?" in sagen(bau(), "Wie schalte ich den Persistent-Modus ein?").voice.said[0]


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_jeder_genannte_satz_geht_wirklich(sprache):
    texts.set_language(sprache)
    for name, (arten, *_) in help_topics.TOPICS.items():
        satz = texts.T(f"hilfe.{name}")
        assert satz != f"hilfe.{name}" and (not arten or set(arten) & arten_von(saetze_in(satz))), name
        fremd = {s for s in saetze_in(satz) if arten and understanding.understand(s, KENNT, ["morph"]).kind not in arten and not (name == "raum" and motion.sentence_about(s))}  # "Lass es laufen" gilt erst, wenn ein Modell dasteht (test_laufen.py)
        assert not fremd, (name, fremd)
    assert "frei" not in arten_von(texts.T("hilfe.liste").split("|"))


def test_kein_fester_befehl_ist_ihm_unbekannt():
    """Kommt ein fester Befehl dazu, muss ihn die Hilfe (help_topics.TOPICS) oder die Anweisung an Claude (api_brain.SYSTEM) kennen: Sonst sagt er wieder "Dafür
    gibt es keine Einstellung", obwohl es sie gibt. Erklärt sich ein Befehl selbst, gehört er nach help_topics.WITHOUT_TOPIC."""
    quelle = Path(understanding.__file__).read_text(encoding="utf-8")
    arten = set(re.findall(r'Befehl\("(\w+)"', quelle)) | set(re.findall(r'\([A-Z_]+, "([a-z_]+)"\)', quelle))
    arten = (arten | {z.split("\t")[1] for z in (Path(__file__).parent / "saetze.tsv").read_text(encoding="utf-8").splitlines() if z and not z.startswith("#")}) - {"dranbleiben", "fuehrwort", "merken", "zurueck"}  # keine Befehle, sondern Teile davon
    zeile = next(z for z in api_brain.SYSTEM.splitlines() if z.startswith("- Ebenso alles Übrige"))
    bekannt = {a for eintrag in help_topics.TOPICS.values() for a in eintrag[0]} | arten_von(re.findall(r'"([^"]+)"', zeile)) | help_topics.WITHOUT_TOPIC
    assert len(arten) > 30 and not arten - bekannt


def test_die_anweisung_nennt_nur_saetze_die_gehen():
    zeile = next(z for z in api_brain.SYSTEM.splitlines() if z.startswith("- Ebenso alles Übrige"))
    for satz in re.findall(r'"([^"]+)"', zeile):
        assert understanding.understand(satz, KENNT, ["morph"]).kind != "frei", satz
    assert len(zeile) < 1700  # sie geht mit jedem Auftrag mit


def test_von_oben_meint_nur_dann_das_modell_wenn_eines_steht(bau):
    d = bau()
    sagen(d, "Von oben")
    assert d.claude.auftraege == ["Von oben"]
    d.tools._w_zeichne([{"form": "modell", "text": "Kugel", "teile": [{"art": "kugel", "punkte": [[0, 0, 0]], "r": 5}]}], dauer_s=300)
    sagen(d, "Von oben", "Dreh es")
    assert d.claude.auftraege == ["Von oben"] and [{k: v for k, v in p.items() if k != "dauer_ms"} for p in d.stage.post if p["art"] == "raum"] == [{"art": "raum", "aendern": {"blick": [0.0, 80.0], "blick_frei": False}}, {"art": "raum", "drehe": True}]


def test_wieder_zu_meint_ein_ganzes_modell_nicht(bau):
    d = bau()
    sagen(d, "Hallo")  # danach steht das Bild, auf dem gezeichnet wird
    d.tools._w_zeichne([{"form": "modell", "text": "Kugel", "teile": [{"art": "kugel", "punkte": [[0, 0, 0]], "r": 5}]}], dauer_s=300, bleiben=True)
    sagen(d, "Mach es wieder zu")
    assert d.claude.auftraege == ["Hallo", "Mach es wieder zu"]
    sagen(d, "Schneid es auf", "Mach es wieder zu")
    assert [p["aendern"]["schnitt"] for p in d.stage.post if p["art"] == "raum"] == ["viertel", ""] and len(d.claude.auftraege) == 2


def test_ein_gesprochenes_ja_gibt_einem_auftrag_nie_die_rechte_der_taste(bau):
    d, rechte = bau(opus=True), []
    auftrag = d.brain.run_task
    d.brain.run_task = lambda t, **k: (rechte.append((d._task_with_key, d.only_card(), d._is_present())), auftrag(t, **k))[1]
    sagen(d, "Morph, schliess Word", taste=False)  # Word ist nicht offen: Der Satz geht nach dem Ja an Claude
    d.everyday.voice_done()
    sagen(d, "Ja genau, das meinte ich", taste=False)
    assert d.claude.auftraege == ["schliess Word"] and rechte == [(False, True, False)]  # jede Karte wartet, keine zählt herunter


def test_im_modus_immer_gilt_ein_ja_ohne_taste_auch_nur_zwoelf_sekunden(bau):
    d = sagen(bau(modus="immer"), "Nimm Opus", taste=False)
    d.everyday.voice_done()
    d.everyday.question_until = d._awake_until = time.monotonic() - 1
    vorher = d.config["gehirn"]["modell"]
    assert sagen(d, "Ja", taste=False).config["gehirn"]["modell"] == vorher and "auf «Ja» klicken" in d.voice.said[-1]
    assert "opus" in sagen(d, "Ja").config["gehirn"]["modell"]


def test_ein_ja_waehrend_der_arbeit_gilt_ohne_zweite_frage(bau):
    d = bau()
    d.claude.warte = threading.Event()
    d.take_sentence("Such die Folien", True)
    d.take_sentence("Wie stelle ich den Videomodus ein?", True)
    d.everyday.voice_done()
    d.take_sentence("Ja", False)
    assert not d.everyday.noted and d.config.values["buehne"]["videomodus"] is True and d.is_busy()  # der Videomodus gilt sofort, nicht erst nach dem Auftrag
    d.claude.warte.set()
    fertig(d)
    assert (d.config.values.get("buehne") or {}).get("videomodus") is True and not any("Soll ich das tun?" in s for s in d.voice.said)


@pytest.mark.parametrize("satz", ["Wie viel Kontingent habe ich noch?", "How much quota is left?"])
def test_kontingent_ohne_claude_auch_waehrend_er_arbeitet(bau, satz):
    en = satz.startswith("How")  # ein ganzer englischer Satz bekommt eine englische Antwort
    d = sagen(bau(), satz)
    assert ("over the API cost" if en else "über die API kostete") in d.voice.said[-1]
    d.way = "abo"
    assert ("after the next task" if en else "nach dem nächsten Auftrag") in sagen(d, satz).voice.said[-1]
    d._remember_quota({"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": 0.25}}})
    assert ("25 percent" if en else "25 Prozent") in sagen(d, satz).voice.said[-1] and not d.claude.auftraege
    d.claude.warte = threading.Event()
    d.run_task("Lies die Seite")
    n = len(d.voice.said)
    d.take_sentence(satz, True)
    assert len(d.voice.said) > n and not d.everyday.noted
    d.claude.warte.set()
    fertig(d)


def test_der_haken_kommt_nur_wenn_wirklich_etwas_geschah(bau):
    """24.12.: Auch auf einen Satz, der jemand anderem galt, folgte nach dem blossen OK ein Haken."""
    haken = lambda d: sum(p["art"] == "geschafft" for p in d.stage.post)  # noqa: E731
    d = bau()
    d.claude.antworten = [at.antwort(at.text("OK"))]
    assert haken(sagen(d, "Ich geh dann mal kurz raus")) == 0
    d.claude.antworten = [at.antwort(at.ruf("fenster_liste")), at.antwort(at.text("OK"))]
    assert haken(sagen(d, "Mach das bitte noch schnell für mich")) == 0
    d.claude.antworten = [at.antwort(at.ruf("wische")), at.antwort(at.text("OK"))]
    assert haken(sagen(d, "Mach das bitte noch schnell für mich")) == 1
    d.claude.antworten = [at.antwort(at.text("OK"))]
    assert haken(sagen(d, "Ich geh dann mal kurz raus")) == 1  # was davor geschah, zählt nicht
