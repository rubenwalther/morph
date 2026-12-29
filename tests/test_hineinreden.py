"""Wie viel er redet, und dass er in kein Video hineinredet: Was zählt als Video (other_sounds.py), was sagt er dann noch, und steht der Rest
lange genug da? Windows und die Stimme sind gespielt, die Uhr des Horchers ist gestellt."""
import json
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import settings_catalog, configuration, texts  # noqa: E402
from morph.audio import other_sounds  # noqa: E402
from morph.tasks.habits import Habits  # noqa: E402
from morph.audio.voice import Voice, ends_in_question, wants_to_hear  # noqa: E402
from morph.brain.sentence_stream import SentenceStream  # noqa: E402
from morph.language.understanding import understand  # noqa: E402
from test_alltag import antwort, bau, fertig, karten  # noqa: E402,F401

ICH, BROWSER, DISCORD, MISCHPULT, SPOTIFY = 1, 8, 9, 12, 13
NAMEN = {ICH: "python.exe", BROWSER: "brave.exe", DISCORD: "Discord.exe", MISCHPULT: "voicemeeter.exe", SPOTIFY: "Spotify.exe"}


# -- Was zählt als Video? -----------------------------------------------------------------------------------------------------------------------
def hoert(*verlauf):
    """verlauf: (Sekunden, wer dabei zu hören ist), hintereinander. Gibt, was er danach meint, geschaut alle Viertelsekunden wie im Betrieb."""
    uhr = [100.0]
    h = other_sounds.SoundWatch(None, lambda pid: NAMEN.get(pid, ""), lambda: [], lambda: {ICH}, (), lambda: uhr[0])
    for sekunden, wer in verlauf:
        for _ in range(round(sekunden / h.ALWAYS_EVERY_S)):
            davor, uhr[0] = uhr[0], uhr[0] + h.ALWAYS_EVERY_S
            h._heard.count(set(wer), {ICH}, uhr[0], davor)
    return h.running()


@pytest.mark.parametrize("verlauf, soll", [
    ([(3, [BROWSER])], ("laeuft", "brave.exe")),
    ([(3, [BROWSER]), (4, [])], ("laeuft", "brave.exe")), ([(3, [BROWSER]), (6, [])], ("", "")),  # eine Pause im Film; angehalten
    ([(3, [DISCORD]), (25, [])], ("laeuft", "discord.exe")),  # im Anruf überlegt jemand
    ([(1.2, [DISCORD]), (1, [])], ("", "")), ([(1.2, [DISCORD]), (5, []), (1.2, [DISCORD])], ("vielleicht", "discord.exe")),  # "Ping", und später noch einer
    ([(9, [0])], ("", "")), ([(9, [ICH])], ("", "")),  # ein Klang von Windows, seine eigene Stimme
    ([(9, [ICH, MISCHPULT]), (0.25, [MISCHPULT]), (1, [])], ("", "")),  # auch über ein Mischpult, das sie wiedergibt
    ([(9, [SPOTIFY])], ("", "")), ([(9, [SPOTIFY, BROWSER])], ("laeuft", "brave.exe")),  # in ein Lied darf er reden, in ein Video daneben nicht
    ([(3, [BROWSER]), (9, [ICH, BROWSER])], ("laeuft", "brave.exe")),  # redet er selbst, läuft das Video trotzdem
], ids=str)
def test_ein_video_ist_kein_klang(verlauf, soll):
    assert hoert(*verlauf) == soll


def test_weiss_er_es_nicht_redet_er_wie_immer():
    @contextmanager
    def kaputt():
        raise OSError("kein Ton")
        yield
    h = other_sounds.SoundWatch(kaputt, NAMEN.get, lambda: [], lambda: {ICH})
    h._run(threading.Event(), h._heard)
    assert h.running() == ("", "") and "kein Ton" in h.error


# -- Die anderen leiser, und wieder genau so laut -----------------------------------------------------------------------------------------------
class Mischer:
    """Die Lautstärke je Audiositzung, wie Windows sie führt."""
    def __init__(self, **wer): self.wer, self.verlauf = {f"{k}|1%b{pid}": [pid, w, True] for k, (pid, w) in wer.items()}, []

    @contextmanager
    def __call__(self):
        def setze(werte):
            for k, w in werte.items():
                self.wer[k][1] = w
            self.verlauf.append({k: round(v[1], 3) for k, v in self.wer.items()})
        yield lambda: {k: tuple(v) for k, v in self.wer.items()}, setze

    def laut(self): return [round(v[1], 3) for v in self.wer.values()]


def leiser(m, tmp_path):
    uhr = [0.0]
    x = other_sounds.OthersQuieter(m, lambda pid: NAMEN.get(pid, ""), lambda: {ICH}, tmp_path / "leiser.json", sleep=lambda s: (uhr.__setitem__(0, uhr[0] + s), time.sleep(0.001)), clock=lambda: uhr[0])
    x.report = lambda f: pytest.fail(f)
    return x


def bis(bedingung, s=3.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.002)
    assert bedingung()


def test_das_video_wird_leiser_und_wieder_laut_ein_anruf_nie(tmp_path):
    m = Mischer(video=(BROWSER, 0.8), anruf=(DISCORD, 1.0), ich=(ICH, 1.0))
    x = leiser(m, tmp_path)
    x(True)
    bis(lambda: m.laut() == [0.24, 1.0, 1.0])
    assert json.loads((tmp_path / "leiser.json").read_text())  # stürzte er jetzt ab, wüsste er es beim nächsten Start
    x(False)
    bis(lambda: x._thread is None)
    assert m.laut() == [0.8, 1.0, 1.0] and not (tmp_path / "leiser.json").exists()


def test_stellt_der_nutzer_selbst_leiser_bleibt_es_dabei(tmp_path):
    m = Mischer(video=(BROWSER, 0.8))
    x = leiser(m, tmp_path)
    x(True)
    bis(lambda: m.laut() == [0.24])
    m.wer["video|1%b8"][1] = 0.1
    x(False)
    bis(lambda: x._thread is None)
    assert m.laut() == [0.1]


def test_nach_einem_absturz_bleibt_kein_video_leise(tmp_path):
    (tmp_path / "leiser.json").write_text(json.dumps({"video|1%b77": [0.8, 0.24], "weg|1%b5": [1.0, 0.3]}), encoding="utf-8")
    m = Mischer(video=(BROWSER, 0.24))  # der Browser wurde inzwischen auch neu gestartet
    leiser(m, tmp_path)._heal()
    assert m.laut() == [0.8] and list(json.loads((tmp_path / "leiser.json").read_text())) == ["weg|1%b5"]  # was gerade nicht läuft, holt er später nach


# -- Fragt er etwas? ------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, will", [
    ("Was läuft da gerade?", True), ("wie spät ist es", True), ("Kannst du mir das erklären?", True), ("Und in Zürich?", True), ("Öffne die Mail und sag mir, wer das ist", True), ("Lies mir das vor", True), ("What time is it", True),
    ("Kannst du Spotify öffnen?", False), ("Mach das Licht aus, okay?", False), ("Schreib Tim: Kommst du morgen?", False), ("Leg die Fenster nebeneinander", False), ("Räum den Desktop auf", False), ("Can you open Chrome?", False)])
def test_will_er_die_antwort_hoeren(satz, will):
    assert wants_to_hear(satz) is will


def test_rueckfrage_oder_vorschlag():
    assert ends_in_question("Welchen Ordner meinen Sie?") and ends_in_question("Ich sehe zwei Lukas. Welchen meinen Sie?") and ends_in_question("Soll ich die alte Datei überschreiben?")
    assert not ends_in_question("Erledigt. Soll ich auch noch die Downloads aufräumen?") and not ends_in_question("Die Dateien sind sortiert.")


# -- Im Hauptprogramm, mit des Nutzers Einstellung: ohne Taste mit Namen, Karten nur bei Wichtigem, Opus ------------------------------------------------
@pytest.fixture
def programm(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr("morph.audio.voice.SHOWN_S", 0.01)

    def neu(klingt="", **mund):
        d = bau(opus=True)
        d.config["freigabe"].update(karten="wichtig", countdown_nur_mit_taste=False, einstellungen_nur_mit_taste=False)
        d.config["mund"].update(mund)
        m = d.voice = d.tools.voice = d.approval_card.voice = Voice("", None, None, on=configuration.talkativeness(d.config) != "nichts")
        d.klingt, d.laut, d.leiser = [klingt], [], []
        m._make_sound = lambda sentence: ("ton", 1)
        m._play = lambda ton_, rate, round_number, on_start=lambda: None: (d.laut.append(m._sounded[-1][1]), on_start())
        d.stage.is_alive, d.stage.is_missing = lambda: True, lambda: False
        d.tools.speech.meant_as, d.habits, d.ear = d.meant_as, Habits(None), N(listening=threading.Event(), began_at={}, spoken_over=(), echoes=lambda: False, talking=lambda: False, deaf=lambda: False)
        d.approval_card.listener = N(in_the_room=lambda when: ("still", ""), since=lambda when: ("still", ""), only_in_headset=lambda when: True)
        d.connect_voice()
        if configuration.stays_out_of_videos(d.config):
            m.listener, m.others_quieter = N(running=lambda: (d.klingt[0], "brave.exe")), d.leiser.append
        d.stream = d.brain.stream = SentenceStream(d._claude_says)
        d.stream.prepare_audio = d._prepare_voice
        d.set_up_voice_approval = lambda: None  # hier gibt es kein Windows

        def ruf(satz, *antworten):
            d.laut.clear(), d.leiser.clear(), d.stage.post.clear()
            d.claude.antworten = [at.antwort(at.text(a)) if isinstance(a, str) else a for a in antworten]
            d._sentence_number = (getattr(d, "_sentence_number", None) or 0) + 1
            d.ear.began_at[d._sentence_number] = time.monotonic()
            d.take_sentence(f"Morph, {satz}", False)
            fertig(d)
            bis(lambda: not m.speaking.is_set())
            return d.laut, [p["text"] for p in d.stage.post if p["art"] == "sage" and p.get("lesen")]
        d.ruf = ruf
        return d
    return neu


def test_laeuft_ein_video_steht_das_ergebnis_nur_da(programm):
    d = programm("laeuft")
    assert d.ruf("sortier die Fotos nach Jahr", "Die Fotos liegen jetzt in vier Ordnern. Soll ich die Downloads auch noch machen?") == ([], ["Die Fotos liegen jetzt in vier Ordnern. Soll ich die Downloads auch noch machen?"])
    assert d.ruf("öffne Spotify")[0] == [] and d.leiser == []
    d.klingt[0] = ""  # das Video ist zu Ende
    assert d.ruf("sortier die Fotos nach Jahr", "Die Fotos liegen jetzt in vier Ordnern.") == (["Die Fotos liegen jetzt in vier Ordnern."], [])


def test_was_er_fragt_hoert_er_auch_neben_dem_video(programm):
    d = programm("laeuft")
    assert d.ruf("wer spricht da eigentlich?", "Das ist Donald Knuth.") == (["Das ist Donald Knuth."], []) and d.leiser == [True, False]
    assert d.ruf("schick das an Lukas", "Ich sehe zwei Lukas. Welchen meinen Sie?")[0]  # ohne seine Antwort geht es nicht weiter
    d._task_asked_at = time.monotonic() - 600  # er fragte vor zehn Minuten und schaut längst etwas anderes
    assert d._purpose_of_task("Das ist Donald Knuth.") == "ergebnis"


def test_eine_karte_hoert_er_ihr_nein_nicht(programm):
    d = programm("laeuft")
    threading.Timer(0.2, lambda: d.card_mail.put(("nein", True, 0))).start()
    assert d.approval_card.ask("Abschicken", "An: Tim", "Bis morgen", easy=True) is False
    bis(lambda: not d.voice.speaking.is_set())
    assert len(d.laut) == 1 and karten(d)
    d.approval_card.open = True
    assert d._purpose_of(texts.T("karte.verworfen")) == "nebenbei" and d._purpose_of(texts.T("karte.halten", taste="x")) == "karte"


def test_ein_ping_haelt_ihn_kurz_auf_ein_beginnendes_video_ganz(programm):
    d = programm("vielleicht")
    threading.Timer(0.15, lambda: d.klingt.__setitem__(0, "")).start()
    assert d.ruf("leg die Fenster ordentlich hin", "Sie liegen nebeneinander.") == (["Sie liegen nebeneinander."], [])
    d.klingt[0] = "vielleicht"
    threading.Timer(0.15, lambda: d.klingt.__setitem__(0, "laeuft")).start()
    assert d.ruf("spiel das nächste Video ab", "Es läuft, Teil zwei.") == ([], ["Es läuft, Teil zwei."])


def test_wenig_reden_sagt_ergebnisse_und_schreibt_den_rest(programm):
    d = programm(redet="wenig")
    assert d.ruf("sortier die Fotos", "Vier Ordner, nach Jahr.")[0] == ["Vier Ordner, nach Jahr."]
    assert "Wenig reden" in d.no_modes.text()  # das erfährt Claude, und nur dann
    assert d.ruf("sprich langsamer") == ([], [texts.T("stimme.langsamer")])
    assert d.ruf("welches Modell nutzt du?")[0]
    d.ruf("red wieder normal")
    assert configuration.talkativeness(d.config) == configuration.talkativeness(configuration.read(configuration.ROOT)) == "normal" and "Wenig reden" not in d.no_modes.text()


def test_im_fokus_redet_er_von_selbst_wenig_und_was_er_versprach_hoert_man(programm):
    from morph.tasks.watching import Watcher
    d = programm()
    an = [True]
    d.addons = N(is_focused=lambda: an[0], task_ended=lambda *a: None, now_running=lambda: [])
    d.user_is_talking = lambda: False
    assert d.ruf("sprich langsamer") == ([], [texts.T("stimme.langsamer")]) and d.ruf("welches Modell nutzt du?")[0]
    z = Watcher(d)
    z._say("Der Download ist fertig.", "de")
    z._talk()
    bis(lambda: "Der Download ist fertig." in d.laut)
    an[0] = False
    assert d.ruf("sprich schneller")[0]


def test_gar_nicht_heisst_nur_lesen_und_danach_wieder_wie_vorher(programm):
    d = programm(redet="wenig")
    configuration.save_value(configuration.ROOT / "einstellungen.toml", "mund", "redet", "wenig")
    d.ruf("Stimme aus")
    assert configuration.talkativeness(configuration.read(configuration.ROOT)) == "nichts" and d.ruf("wer spricht da?", "Das ist Donald Knuth.") == ([], ["Das ist Donald Knuth."])
    d.ruf("Stimme an")
    assert configuration.talkativeness(configuration.read(configuration.ROOT)) == "wenig"


def test_ausgeschaltet_redet_er_hinein_wie_frueher(programm):
    d = programm("laeuft", nicht_hineinreden=False)
    assert d.ruf("sortier die Fotos", "Vier Ordner.") == (["Vier Ordner."], [])


def test_saetze_einer_antwort_stehen_zusammen_ein_neuer_auftrag_beginnt_neu(programm):
    d = programm("laeuft")
    d._task_since = 5.0
    for satz in ("Der erste Ordner ist fertig.", "Der zweite auch."):
        d._show_to_read(satz, "ergebnis")
    d._task_since = 9.0
    d._show_to_read("Chrome ist offen.", "ergebnis")
    assert [p["text"] for p in d.stage.post if p.get("lesen")] == ["Der erste Ordner ist fertig.", "Der erste Ordner ist fertig. Der zweite auch.", "Chrome ist offen."]


def test_ein_fehler_bleibt_rot(programm):
    d = programm("laeuft")
    d._show_end("fehler", "Das Fenster ist weg.")
    bis(lambda: not d.voice.speaking.is_set())
    assert d.laut == [] and [p for p in d.stage.post if p.get("lesen")] == [{"art": "sage", "text": "Das Fenster ist weg.", "rot": True, "lesen": True}]


# -- Einstellen ---------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, teile", [
    ("Red nicht so viel", ("an",)), ("Red wieder normal", ("aus",)), ("Red nicht rein, wenn ein Video läuft", ("nicht_hinein",)), ("Laber nicht in meine Videos rein", ("nicht_hinein",)), ("Wenn ich Musik höre, sei still", ("nicht_hinein",)),
    ("Don't talk over my videos", ("nicht_hinein",)), ("Du kannst ruhig wieder in Videos reinreden", ("hinein",)), ("Talk over videos too", ("hinein",))])
def test_in_eigenen_worten(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("knapp", teile)


def test_eine_einstellung_mit_drei_werten_auch_wenn_er_nicht_laeuft(bau):  # noqa: F811
    for wert in ("wenig", "nichts", "normal"):
        settings_catalog.change_file_only({}, "mund.redet", wert)
        assert settings_catalog.current_values(configuration.read(configuration.ROOT).values)["mund.redet"] == wert
    assert configuration.stays_out_of_videos({}) and configuration.talkativeness({}) == "normal"  # eine ältere Datei ohne diese Zeilen


def test_mitgehoert_wird_nur_wenn_es_jemand_braucht(bau, monkeypatch):  # noqa: F811
    """Ausgeschaltet kostet es nichts: kein Faden, kein Horcher. Und am Ja ohne Taste ändert die neue Einstellung nichts."""
    from morph.desktop import uia
    monkeypatch.setattr(configuration, "data_folder", lambda: configuration.ROOT)
    d = bau()
    for (still, karten_, mit_namen), (hinein, ja) in {(False, "immer", False): (False, False), (True, "immer", False): (True, False), (True, "wichtig", False): (True, True), (False, "wichtig", False): (False, True)}.items():
        d.config["mund"]["nicht_hineinreden"], d.config["freigabe"]["karten"], d.config["freigabe"]["ja_ohne_taste"] = still, karten_, mit_namen
        d.set_up_voice_approval()
        assert (getattr(d.voice, "listener", None) is not None, d.approval_card.listener is not None) == (hinein, ja)
        assert d._listener is None or d._listener._stop_always is not None and d._listener.own_pids() == uia.OWN_PIDS | uia.APP_PIDS
        assert d._listener is not None or not hinein and not ja
    d.config["mund"]["nicht_hineinreden"], d.config["freigabe"]["karten"] = False, "immer"
    d.set_up_voice_approval()
    assert d._listener is None and d.voice.others_quieter is None


def test_im_vollbild_steht_eine_kurze_antwort_nur_da(programm):
    """24.12.: Mitten im Film gefragt, redete er hinein. Eine kurze Angabe liest man schneller, eine lange Erklärung will man hören."""
    d = programm("laeuft")
    d.windows.full_screen = lambda: True
    assert d.ruf("wer spricht da eigentlich?", "Das ist Donald Knuth.") == ([], ["Das ist Donald Knuth."])
    lang = "Das ist Donald Knuth, er erklärt gerade, warum man Algorithmen am besten zuerst in Worten aufschreibt, bevor man sie programmiert."
    assert " ".join(d.ruf("wer spricht da eigentlich?", lang)[0]) == lang
    assert d.ruf("schick das an Lukas", "Welchen Lukas meinen Sie?")[0]  # ohne seine Antwort geht es nicht weiter
    d.klingt[0] = ""  # angehalten: Dann redet er wie immer
    assert d.ruf("wer spricht da eigentlich?", "Das ist Donald Knuth.")[0]
