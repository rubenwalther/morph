"""Ein Satz, eine Sprache, eine Stimme (22.12.): was gilt, wenn der Nutzer mitten im Deutschen einen englischen Satz sagt, und dass danach Prompt, Blase,
Karte, Rückfrage und Stimme dieselbe Sprache haben. Dazu die Erkennung mit einem nachgebauten faster-whisper."""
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
from morph.audio import voice, hearing, language_choice  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from test_alltag import antwort, bau, blasen, fertig, karten  # noqa: E402,F401
from test_stimme import stimme, warte  # noqa: E402


# -- Welche Sprache hat ein Satz? ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Open the settings and turn on Bluetooth", "Can you explain how a jet engine works?", "What can you do?", "Write an email to Sarah that I will be late",
                                  "Tell me what the word Rechnung means in this document", "Please commit the changes and push them", "Find the folder Übungen and open it", "What is this?"])
def test_ein_ganzer_englischer_satz_ist_englisch(satz):
    assert language_choice.clear_language(satz) == "en"


@pytest.mark.parametrize("satz", [
    "Mach einen Commit mit der Message update the readme", "Kannst du den Pull Request im GitHub Workspace öffnen und mergen", "Öffne Claude Code im neuen Tab und push den Commit",
    "Schreib in den Chat: please review the code and merge it when you are done", "Schreib «please review the code and merge it» in den Chat", "Spiel How I Met Your Mother",
    "Such auf YouTube nach The Office best moments of season one", "Klick auf Commit changes", "Was heisst the quick brown fox jumps over the lazy dog?"])
def test_ein_deutscher_satz_mit_englischen_woertern_bleibt_deutsch(satz):
    assert language_choice.for_sentence(satz, "de") == "de"


@pytest.mark.parametrize("satz", ["Write a message: ich komme später, kannst du schon anfangen", "Search for Der Untergang and play it", "What does the word Rechnung mean?", "Click on Speichern unter"])
def test_ein_englischer_satz_mit_deutschen_woertern_bleibt_englisch(satz):
    assert language_choice.for_sentence(satz, "en") == "en"


@pytest.mark.parametrize("satz", ["Okay", "Stopp", "Stop", "Open Spotify", "Commit changes", "Ja", "Yes, please", "Video mode on", "Go to sleep", "Open a new tab", "Show my notes", "Nimm Opus", "Weiter",
                                  "Commit and push", "Pull Request", "", "42 plus 7"])
@pytest.mark.parametrize("bisher", ["de", "en"])
def test_kurzes_wechselt_nie(satz, bisher):
    assert language_choice.for_sentence(satz, bisher) == bisher


def test_kein_satz_des_programms_wird_verwechselt():
    """Über 500 Satzpaare, die es ohnehin gibt: Keiner darf für die andere Sprache gelten, und die langen erkennt er meistens."""
    lang = erkannt = 0
    for schluessel, (de, en) in texts.TEXTS.items():
        assert language_choice.clear_language(de) != "en", (schluessel, de)
        assert language_choice.clear_language(en) != "de", (schluessel, en)
        if len(de.split()) >= 8 and not schluessel.startswith("kon."):
            lang, erkannt = lang + 1, erkannt + (language_choice.clear_language(de) == "de") + (language_choice.clear_language(en) == "en")
    assert lang > 150 and erkannt > 1.5 * lang


@pytest.mark.parametrize("satz, sprache", [
    ("Antworte auf Englisch", "en"), ("Was ist eine Ableitung? Antworte bitte auf Englisch.", "en"), ("Erklär mir die Photosynthese auf Englisch", "en"), ("Fass mir die Mail auf Englisch zusammen", "en"),
    ("Sag mir auf Englisch, was hier steht", "en"), ("Explain this in German", "de"), ("Tell me in German what it says", "de"),
    # Das ist ein Text für jemand anderen oder eine Frage zum Wort: Geredet wird weiter wie bisher
    ("Schreib die Mail auf Englisch", None), ("Schreib Sarah auf Englisch, dass ich später komme", None), ("Antworte ihr auf Englisch", None), ("Antworte auf die Mail auf Englisch", None),
    ("Sag ihr auf Englisch, dass ich krank bin", None), ("Übersetze das auf Englisch", None), ("Wie sagt man Rechnung auf Englisch?", None), ("Write the email in German", None),
    ("Reply to her in German", None), ("Stell das Handy auf Englisch", None), ("Such das Buch auf Englisch", None), ("Sag dem Chat, er soll auf Englisch antworten", None)])
def test_sprich_und_schreib_sind_zweierlei(satz, sprache):
    assert language_choice.wanted(satz) == sprache


# -- Was gerade gilt ---------------------------------------------------------------------------------------------------------------------
def test_satz_vor_auftrag_vor_einstellung():
    assert texts.current_language() == texts.base_language() == "de" and texts.chosen_language() is None
    texts.for_task("en")
    assert texts.current_language() == "en" and texts.base_language() == "de" and texts.T("erledigt") == "Done."
    gehoert = []
    with texts.in_language("de"):
        threading.Thread(target=lambda: gehoert.append(texts.current_language())).start()
        faden = threading.Thread(target=texts.keeping_language(lambda: gehoert.append(texts.T("erledigt"))))
        faden.start()
        faden.join()
        assert texts.T("erledigt") == "Erledigt." and texts.T("kon.bereit_tippen").startswith("Bereit")
    assert sorted(gehoert) == ["Erledigt.", "en"]  # ein fremder Faden merkt nichts davon, ein mitgenommener schon
    texts.for_task(None)
    assert texts.current_language() == "de"
    texts.task_goes_on_in("en")
    assert texts.current_language() == "de"  # es läuft keiner


def test_die_konsole_bleibt_bei_der_einstellung():
    with texts.in_language("en"):
        assert texts.T("kon.beendet") == "Beendet." and texts.T("erledigt") == "Done."


# -- Durch den ganzen Weg: vom Satz bis zur Antwort ----------------------------------------------------------------------------------------
class Mund:
    """Merkt sich zu jedem Satz die Sprache, in der er gesprochen würde."""
    is_on, muted = True, False
    def __init__(self): self.said, self.speaking, self.sounding = [], threading.Event(), threading.Event()
    def say(self, text, show=None): self.said.append((text, texts.current_language()))
    def silence(self): self.speaking.clear()


def mit_mund(bau, sprache="de"):  # noqa: F811
    d = bau()
    texts.set_language(sprache)
    d.config["ohr"]["sprache"] = sprache
    d.voice = d.tools.voice = d.approval_card.voice = Mund()
    d.tools.speech.claude_speaks = d.claude_speaks
    d.prompts, echt = [], d.claude.stream

    def stream(messages, system="", **kw):
        if len(messages) == 1:
            d.prompts.append((system[0]["text"][:9], messages[0]["content"][-1]["text"]))
        return echt(messages, **kw)
    d.claude.stream = stream
    return d


def test_ein_englischer_satz_wird_ganz_englisch_und_danach_gilt_wieder_deutsch(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("The file is in your downloads folder."), antwort("Die Datei liegt im Ordner Downloads.")]
    d.take_sentence("Where is the file that I downloaded this morning?", True)
    fertig(d)
    assert "Antwortsprache: Englisch" in d.prompts[0][1] and d.prompts[0][0] != "Language:"  # die Anweisung bleibt: Sonst wäre der Zwischenspeicher weg
    assert d.voice.said == [("The file is in your downloads folder.", "en")] and texts.current_language() == "de"
    d.take_sentence("Wo liegt die Datei, die ich gestern geladen habe?", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[1][1] and d.voice.said[-1] == ("Die Datei liegt im Ordner Downloads.", "de")


def test_deutsch_mit_fachwoertern_bleibt_deutsch(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("Der Commit ist gepusht, der Tab bleibt offen.")]
    d.take_sentence("Mach bitte einen Commit und push ihn dann auf GitHub", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[0][1] and [s for _, s in d.voice.said] == ["de"]


def test_ein_deutscher_satz_bei_englischer_einstellung(bau):  # noqa: F811
    d = mit_mund(bau, "en")
    d.claude.antworten = [antwort("Das Fenster ist jetzt auf dem linken Bildschirm.")]
    d.take_sentence("Kannst du das Fenster bitte auf den linken Bildschirm schieben, wo die Mail ist?", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[0][1] and d.prompts[0][0] == "Language:" and d.voice.said[-1][1] == "de" and texts.current_language() == "en"


def test_die_karte_ist_in_der_sprache_des_auftrags(bau):  # noqa: F811
    d = mit_mund(bau)
    d.hands.lage_bei_ = Target("chrome.exe", "Gmail", "Senden", "button")
    d.hands.target_at = lambda x, y: d.hands.lage_bei_
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[10, 10])), antwort("I did not send it.")]
    d.take_sentence("Please send the email that is open to my professor", True)
    assert warte(lambda: karten(d)), blasen(d)
    karte = karten(d)[0]
    d.card_mail.put(("no", True, 0.1))
    fertig(d)
    assert "Senden" in str(karte) and "Tap" in karte["hinweis"] and "tippen" not in karte["hinweis"]  # der Knopf heisst, wie er heisst
    assert {s for _, s in d.voice.said} == {"en"}, d.voice.said


def test_kurze_antwort_auf_seine_frage_bleibt_in_der_sprache(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("There are two files with that name. Which one do you want?"), antwort("OK, that one is open now."), antwort("Erledigt.")]
    d.take_sentence("Can you open the file with the notes from the last lecture?", True)
    fertig(d)
    assert d.everyday.expects_answer() or d.everyday._question_coming
    d.everyday.voice_done()
    d.take_sentence("The second", True)
    fertig(d)
    assert "Antwortsprache: Englisch" in d.prompts[1][1] and d.voice.said[-1][1] == "en"
    d.everyday.question_until = 0.0  # die Frage ist vorbei: Kurzes gilt wieder in der Einstellung
    d.take_sentence("Dark mode", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[2][1]


def test_feste_befehle_antworten_in_der_sprache_der_frage(bau):  # noqa: F811
    d = mit_mund(bau)
    d.take_sentence("What can you do for me?", True)
    fertig(d)
    assert d.voice.said[-1] == (texts.TEXTS["hilfe.alles"][1], "en")
    d.take_sentence("Was kannst du alles?", True)
    assert d.voice.said[-1] == (texts.TEXTS["hilfe.alles"][0], "de")
    d.take_sentence("Fast mode on", True)  # kurz: die Einstellung
    assert d.voice.said[-1][1] == "de"


def test_ausdruecklich_verlangt_geht_vor(bau):  # noqa: F811
    d = mit_mund(bau)
    d.take_sentence("Erklär mir auf Englisch, was eine Ableitung ist", True)
    fertig(d)
    d.take_sentence("Schreib Tim eine Mail auf Englisch, dass ich später komme", True)
    fertig(d)
    assert "Antwortsprache: Englisch" in d.prompts[0][1] and "Antwortsprache: Deutsch" in d.prompts[1][1]


def test_antwortet_claude_doch_englisch_liest_es_die_englische_stimme(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("The meeting has been moved to Thursday, and you can still join it online.")]
    d.take_sentence("Übersetz mir den Absatz, den ich markiert habe", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[0][1] and d.voice.said[-1][1] == "en" and texts.current_language() == "de"


def test_eine_antwort_wechselt_die_stimme_nicht_mittendrin(bau):  # noqa: F811
    d = mit_mund(bau)
    texts.for_task("de")
    for satz in ("Auf Englisch schreiben Sie das so.", "Could you please send me the file before the end of the week?", "Das klingt höflich und nicht zu steif."):
        d._claude_says(satz)
    assert [s for _, s in d.voice.said] == ["de", "de", "de"]


def test_waehrend_eines_auftrags_wechselt_ein_anderer_satz_nichts(bau):  # noqa: F811
    d = mit_mund(bau)
    ende = threading.Event()
    d.claude.warte = ende
    d.take_sentence("Where is the file that I downloaded this morning?", True)
    assert warte(lambda: d.prompts)
    d.take_sentence("Danach sollst du bitte noch das Fenster mit der Mail schliessen", True)
    assert texts.current_language() == "en"
    ende.set()
    fertig(d)
    assert ["Englisch" in p for _, p in d.prompts][:2] == [True, False]


def test_auf_englisch_umstellen_stellt_weiter_um(bau):  # noqa: F811
    d = mit_mund(bau)
    d.take_sentence("Auf Englisch umstellen", True)
    fertig(d)
    assert texts.base_language() == "en" and d.voice.said[-1] == ("From now on I speak English.", "en")


def test_markiertes_liest_die_stimme_seiner_sprache(bau):  # noqa: F811
    d = mit_mund(bau)
    text = "The function returns the first element of the list. If the list is empty, it returns nothing."
    d.hands.selected_text, d.hands.front_target = lambda: text, lambda: Target("notepad.exe", "Unbenannt - Editor")
    d.take_sentence("Lies vor", True)
    fertig(d)
    assert d.voice.said[-1] == (text, "en")


# -- Die Stimme ------------------------------------------------------------------------------------------------------------------------------
def test_ein_satz_behaelt_seine_stimme_auch_wenn_der_auftrag_vorbei_ist(monkeypatch):
    m, _ = stimme(monkeypatch, dauert_s=0.1)
    m.language, stimmen = texts.current_language, []
    ton = m._make_sound
    m._make_sound = lambda sentence: (stimmen.append((sentence, m._language())), ton(sentence))[1]
    texts.for_task("en")
    m.say("The first sentence is here. And this is the second one.")
    texts.for_task(None)  # der Auftrag endet, bevor der erste Satz zu hören ist
    m.say("Das hier ist wieder ein deutscher Satz.")
    assert warte(lambda: not m.speaking.is_set())
    assert [s for _, s in stimmen] == ["en", "en", "de"]


def test_derselbe_satz_in_zwei_sprachen_sind_zwei_toene(monkeypatch):
    m, _ = stimme(monkeypatch)
    m.language = texts.current_language
    for sp in ("de", "en"):
        with texts.in_language(sp):
            m.prepare("Commit changes")
    assert warte(lambda: len(m.gemacht) == 2)


def test_liegt_ein_englisches_piper_modell_daneben_spricht_es_englisch(tmp_path):
    m = object.__new__(voice.Voice)
    m.google_key, m.chirp_voice, m.piper_model, m.language = None, "", tmp_path / "de_DE-thorsten-high.onnx", texts.current_language
    m.piper_model.write_bytes(b"x")
    with texts.in_language("en"):
        assert not m._has_piper() and m.shown_name() == texts.T("mund.windows_stimme")
        (tmp_path / "en_US-lessac-medium.onnx").write_bytes(b"x")
        assert not m._has_piper()  # ohne die Beschreibung daneben liesse es sich nicht laden
        (tmp_path / "en_US-lessac-medium.onnx.json").write_text("{}")
        assert m.shown_name() == "Piper en_US-lessac-medium"
    assert m.shown_name() == "Piper de_DE-thorsten-high"


def test_fachwoerter_nur_fuer_das_ohr_umgeschrieben():
    satz = "Der Commit auf GitHub ist im neuen Tab, Claude Code und Word sind offen, das word in tab.py auf github.com bleibt."
    assert language_choice.as_spoken(satz, "en") == satz
    gehoert = language_choice.as_spoken(satz, "de")
    assert "Kommitt" in gehoert and "Gitthab" in gehoert and "Klohd Kohd" in gehoert and "Wörd sind" in gehoert
    assert "das word in tab.py auf github.com bleibt" in gehoert  # ein gewöhnliches Wort, eine Datei, eine Adresse
    assert voice.spoken_pieces(satz)[0][0] == satz  # was gemerkt und gezeigt wird, steht richtig da


def test_piper_bekommt_die_umschrift_die_blase_nicht(monkeypatch):
    m, _ = stimme(monkeypatch)
    del m._make_sound
    gelesen, gezeigt = [], []
    m._piper_path, m._way_failed = lambda: Path("de_DE-x.onnx"), lambda way, e: None
    m._piper_models = {"de_DE-x.onnx": N(synthesize_wav=lambda text, w: (gelesen.append(text), w.setnchannels(1), w.setsampwidth(2), w.setframerate(1000), w.writeframes(b"\0\0" * 50)))}
    m.say("Der Commit ist auf GitHub.", show=gezeigt.append)
    assert warte(lambda: gezeigt) and gelesen == ["Der Kommitt ist auf Gitthab."] and gezeigt == ["Der Commit ist auf GitHub."]


# -- Die Erkennung, mit einem faster-whisper 1.2.1 zum Nachbauen ---------------------------------------------------------------------------------
class Kern:
    """ctranslate2.models.Whisper: kodieren ist teuer, die Sprache an der Kodierung ablesen billig."""
    is_multilingual = True
    def __init__(self, **wie): self.how, self.kodiert, self.gefragt = wie, 0, 0
    def encode(self, ton): self.kodiert += 1; return "kodiert"
    def detect_language(self, kodiert):
        assert kodiert == "kodiert"
        self.gefragt += 1
        return [sorted(((f"<|{sp}|>", p) for sp, p in self.how.items()), key=lambda x: -x[1])]


class Whisper:
    SAETZE = {"de": "Wo ist die Datei, die ich heute geladen habe?", "en": "Where is the file that I downloaded today?", "nl": "Waar is het bestand?"}

    def __init__(self, **wie): self.model, self.rufe = Kern(**wie), []

    def transcribe(self, ton, language=None, multilingual=False, **kw):
        self.rufe.append((language, multilingual))

        def teile():  # ein Generator wie im Original: gerechnet wird erst beim Lesen
            kodiert, sprache = self.model.encode(ton), language
            if multilingual:
                sprache = self.model.detect_language(kodiert)[0][0][0][2:-2]
            yield N(text=self.SAETZE[sprache], no_speech_prob=0.0)
        return teile(), None


def hoeren(w, sekunden=3.0, sprache="de", hoersprache=True, **mehr):
    np = pytest.importorskip("numpy")
    from morph.audio.spoken_language import SpokenLanguage
    o = hearing.Ear(w, {"immer_zuhoeren": False, "mikrofon": "", "sprache": sprache, "weckwoerter": ["morph"]}, lambda: False)
    o.zeilen = []
    if hoersprache:
        o.spoken_language = SpokenLanguage(lambda art, **werte: o.zeilen.append((art, werte)), **mehr)
    return o, np.zeros(int(sekunden * hearing.RATE), np.float32)


def test_ein_englischer_satz_steht_englisch_da_und_wird_nur_einmal_kodiert():
    o, ton = hoeren(w := Whisper(en=0.97, de=0.01))
    kern = w.model
    assert o._transcribe(ton) == Whisper.SAETZE["en"]
    assert kern.kodiert == 1 == kern.gefragt and w.model is kern  # danach ist das Modell wieder, wie es war
    o._recognise_part({"ton": ton, "nr": 1, "n": len(ton), "mit_taste": True, "eigen": False})  # auch das Mitgeschriebene
    assert o._part_done["text"] == Whisper.SAETZE["en"]


@pytest.mark.parametrize("wie", [dict(de=0.98, en=0.01), dict(nl=0.6, de=0.3, en=0.05), dict(en=0.6, de=0.35), dict(en=0.8, de=0.05), dict(da=0.9, de=0.02), {}])
def test_akzent_und_fachwoerter_bleiben_deutsch(wie):
    o, ton = hoeren(Whisper(**wie))
    assert o._transcribe(ton) == Whisper.SAETZE["de"]


def test_kurzes_die_eigene_stimme_und_der_prozessor_fragen_nicht():
    o, ton = hoeren(w := Whisper(en=0.97, de=0.01), sekunden=1.5)
    assert o._transcribe(ton) == Whisper.SAETZE["de"]
    o, ton = hoeren(w := Whisper(en=0.97, de=0.01))
    assert o._transcribe(ton, only_one=True) == Whisper.SAETZE["de"]
    o.on_cpu = True
    assert o._transcribe(ton) == Whisper.SAETZE["de"] and w.model.gefragt == 0 and {m for _, m in w.rufe} == {False}


def test_eine_andere_fassung_von_faster_whisper_laeuft_wie_vorher():
    class Alt(Whisper):
        def transcribe(self, ton, language=None, **kw):
            if "multilingual" in kw:
                raise TypeError("unexpected keyword argument 'multilingual'")
            return super().transcribe(ton, language, **kw)
    o, ton = hoeren(w := Alt(en=0.97, de=0.01))
    assert o._transcribe(ton) == Whisper.SAETZE["de"] == o._transcribe(ton)
    assert not o.spoken_language.is_on and [a for a, _ in o.zeilen] == ["hoersprache_aus"] and len(w.rufe) == 2


def test_kostet_die_frage_zu_viel_schaltet_sie_sich_ab():
    zeit = iter(i * 0.2 for i in range(100))
    o, ton = hoeren(w := Whisper(de=0.98, en=0.01), clock=lambda: next(zeit))
    for _ in range(5):
        o._transcribe(ton)
    assert not o.spoken_language.is_on and w.model.gefragt == 3


def test_volle_grafikkarte_geht_weiter_an_das_ohr():
    class Voll(Whisper):
        def transcribe(self, *a, **kw):
            raise RuntimeError("CUDA failed with error out of memory")
    o, ton = hoeren(Voll())
    o.on_full_card = lambda: Whisper(en=0.97)
    assert o._transcribe(ton) == Whisper.SAETZE["de"] and o.on_cpu and o.spoken_language.is_on


def test_ohne_die_frage_bleibt_alles_wie_es_war():
    o, ton = hoeren(w := Whisper(en=0.97), hoersprache=False)
    assert o._transcribe(ton) == Whisper.SAETZE["de"] and w.rufe == [("de", False)]


def test_zwei_faeden_zugleich_lassen_das_modell_wie_es_war():
    """Mit dem Tausch im Modell selbst blieb bei zwei Fäden die Hülle des einen für immer drin (Befund des Windows-Prüfers)."""
    w = Whisper(en=0.97)
    echt, drin, weiter = w.model, threading.Event(), threading.Event()
    transcribe = w.transcribe

    def langsam(*a, **k):
        if not drin.is_set():
            drin.set()
            weiter.wait(5)
        return transcribe(*a, **k)
    type(w).transcribe, davor = lambda s, *a, **k: langsam(*a, **k), type(w).transcribe
    try:
        o, ton = hoeren(w)
        f = threading.Thread(target=o._transcribe, args=(ton,), daemon=True)
        f.start()
        assert drin.wait(5) and w.model is echt  # während er rechnet, ist es für alle anderen das unveränderte Modell
        o._transcribe(ton)
        weiter.set()
        f.join(5)
        assert w.model is echt
    finally:
        type(w).transcribe = davor
