"""Englisch: [ohr] sprache als Schalter, feste Befehle in beiden
Sprachen, Texttabelle vollständig, Erkennung aus dem Schalter, Sprachregel in den Anweisungen, Videomodus stumm, und dass auf
Englisch nichts Deutsches zu hören oder zu sehen ist."""
import ast
import queue
import re
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.app import app  # noqa: E402
from morph.safety import approval_card  # noqa: E402
from morph.brain import api_brain, local_brain  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio import voice, hearing  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.overlay.figure import Figure  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402
from program_parts import as_python, main_code, replace_in_main, tool_groups  # noqa: E402

WECK = ["morph", "dirigent"]
QUELLE = configuration.ROOT  # das Repo; die Tests mit einstellungen.toml arbeiten auf einer Kopie
ZIELE = {"chrome", "spotify", "paint", "vs code", "youtube", "notepad", "rechner"}
# Woran man einen deutschen Satz erkennt (ein Wort reicht); "Dirigent" ist ein Name und zählt nicht
DEUTSCH = re.compile(r"[äöüÄÖÜß]|\b(?:ich|Sie|Ihr|Ihre|der|die|das|und|nicht|ist|mit|für|auf|jetzt|wird|Fenster|Auftrag|Helfer|"
                     r"Schlüssel|Stimme|Sprechtaste|bricht|Entwurf|Abo|Guthaben|denke|höre|Bereit)\b")


@pytest.fixture(autouse=True)
def zurueck_auf_deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


def kennt(n):
    return n in ZIELE


# -- Schalter ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("vorgabe", ["de", "en"])  # privat Deutsch, öffentlich Englisch
@pytest.mark.parametrize("wert,erwartet", [("de", "de"), ("Deutsch", "de"), ("German", "de"), ("en", "en"), ("en-US", "en"), ("English", "en"), ("", None), (None, None), ("fr", None), (3, None)])
def test_sprache_aus_ohr_sprache(monkeypatch, wert, erwartet, vorgabe):
    monkeypatch.setattr(configuration, "DEFAULT_LANGUAGE", vorgabe)
    assert configuration.language({"ohr": {"sprache": wert}}) == (erwartet or vorgabe) and configuration.language({}) == configuration.language({"ohr": 3}) == vorgabe


def test_privat_deutsch_oeffentlich_englisch():
    import tomllib
    pfad = configuration.ROOT / "werkbank" / "oeffentlich" / "einstellungen.toml"
    if pfad.exists():  # im eigenen Repo: die eigenen Einstellungen bleiben deutsch, die öffentliche Vorlage ist englisch
        assert configuration.language(configuration.read()) == "de" == configuration.DEFAULT_LANGUAGE
        vorlage = pfad.read_text(encoding="utf-8").replace("{{WECKWORT}}", "morph").replace("{{PRODUKT}}", "Morph")
    else:  # in der öffentlichen Fassung ist einstellungen.toml die Vorlage
        vorlage = (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8")
        assert configuration.DEFAULT_LANGUAGE == "en"
    werte = tomllib.loads(vorlage)
    assert configuration.language(werte) == "en" and werte["buehne"]["video_stumm"] is True
    assert pfad.exists() or 'sprache = "de"' in (configuration.ROOT / "docs" / "voices-and-languages.md").read_text(encoding="utf-8")


# -- Texttabelle -----------------------------------------------------------------------------------------------------------
def test_jeder_schluessel_hat_deutsch_und_englisch_mit_denselben_platzhaltern():
    assert len(texts.TEXTS) > 150
    for schluessel, paar in texts.TEXTS.items():
        assert isinstance(paar, tuple) and len(paar) == 2, schluessel
        de, en = paar
        assert de.strip() and en.strip(), schluessel
        assert texts.placeholders(de) == texts.placeholders(en), schluessel


def test_englisch_ist_englisch():
    """Kein englischer Text der Tabelle klingt deutsch (Ausnahmen: Befehle und Namen in Anführungszeichen)."""
    for schluessel, (de, en) in texts.TEXTS.items():
        ohne = re.sub(r"«[^»]*»|'[^']*'|\{\w+\}|einstellungen\.toml|lokal_modell|uv run morph \w+ \w+|Dirigent", "", en)
        assert not DEUTSCH.search(ohne), (schluessel, en)


def test_deutsche_texte_eindeutig_fuer_uebersetze():
    """uebersetze findet zu jedem deutschen Text genau einen englischen (die Tasten laufen nur über T)."""
    gesehen = {}
    for schluessel, (de, _) in texts.TEXTS.items():
        if schluessel.startswith(texts.ONLY_T):
            continue
        assert de not in gesehen, (schluessel, gesehen.get(de))
        gesehen[de] = schluessel


def test_t_wirft_nie_und_folgt_dem_schalter():
    assert texts.T("gibt.es.nicht") == "gibt.es.nicht"
    assert texts.T("modell") == "Ab jetzt denke ich mit {name}."  # fehlender Platzhalter: die Vorlage
    assert texts.T("modell", name="Opus") == "Ab jetzt denke ich mit Opus."
    texts.set_language("en")
    assert texts.T("modell", name="Opus") == "From now on I think with Opus." and texts.current_language() == "en"
    assert texts.T("modell", "de", name="Opus") == "Ab jetzt denke ich mit Opus."
    texts.set_language("irgendwas")
    assert texts.current_language() == "de"


def test_uebersetze_deutsche_saetze_aus_anderen_modulen():
    assert texts.translate("Klick") == "Klick"  # auf Deutsch nichts
    texts.set_language("en")
    assert texts.translate("Klick") == "Click"
    assert texts.translate("Tastenkürzel ctrl+w im Terminal") == "Shortcut ctrl+w in the terminal"
    assert texts.translate("Ich habe nach 3 Runden aufgehört, weil die Kostengrenze je Tag erreicht ist: 5.10 von 5.00 Dollar.") == \
        "I stopped after 3 rounds, because the cost limit per day is reached: 5.10 of 5.00 dollars."
    assert texts.translate("Claude Code brach ab, ohne fertig zu werden: ohne Meldung") == \
        "Claude Code stopped without finishing: no message"
    assert texts.translate("Etwas, das Claude gesagt hat.") == "Etwas, das Claude gesagt hat."  # unbekannt: unverändert
    assert texts.key_name("rshift") == "the right Shift key" and texts.key_name("rshift", "de") == "die rechte Umschalttaste"


def test_fehlersaetze_von_hirn_abo_lokal_haben_englisch():
    """Die Sätze, mit denen ein Auftrag endet, stehen deutsch im Quelltext; jeder muss eine Vorlage in texts.py haben."""
    quellen = "".join((configuration.PACKAGE / "brain" / f).read_text(encoding="utf-8") for f in ("api_brain.py", "subscription_brain.py", "local_brain.py"))
    saetze = [n.args[1].value for n in ast.walk(ast.parse(quellen)) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "finish"
              and n.args[0].value in ("fehler", "grenze", "abgelehnt") and isinstance(n.args[1], ast.Constant)]
    assert len(saetze) >= 10
    texts.set_language("en")
    for satz in saetze:
        assert texts.translate(satz) != satz, satz


# -- Feste Befehle in beiden Sprachen ----------------------------------------------------------------------------------------
ENGLISCH = [
    ("Stop", "stopp", ()), ("stop it", "stopp", ()), ("Cancel", "stopp", ()), ("Continue", "weiter", ()), ("Wake up", "weiter", ()),
    ("Go to sleep", "schlaf", ()), ("Wipe that away", "wischen", ()), ("Clear the drawings", "wischen", ()),
    ("Read this aloud", "vorlesen", ()), ("Can you read that out loud?", "vorlesen", ()), ("What did that cost?", "kosten", ()),
    ("How much did I spend today?", "kosten", ()),
    ("Use Opus", "modell", ("opus",)), ("Switch to Sonnet", "modell", ("sonnet",)), ("Use Haiku please", "modell", ("haiku",)),
    ("Switch to the API", "weg", ("api",)), ("Use my subscription", "weg", ("abo",)), ("Go local", "weg", ("lokal",)),
    ("Switch to the local model", "weg", ("lokal",)),
    ("Use the second account", "konto", (configuration.SECOND_ACCOUNT,)), ("Switch to my private account", "konto", ("privat",)),
    ("Think harder", "denken", ("high",)), ("Think faster", "denken", ("low",)),
    ("Fast mode on", "schnell", ("an",)), ("Turn off fast mode", "schnell", ("aus",)),
    ("Open Chrome", "oeffnen", ("chrome",)), ("Close Paint", "schliessen", ("paint",)),
    ("Chrome left and Spotify right", "anordnen", ("chrome", "spotify")),
    ("Put Chrome on the left and Spotify on the right", "anordnen", ("chrome", "spotify")),
    ("Arrange the windows", "ordnen", ("raster", "")), ("Arrange Chrome side by side", "ordnen", ("nebeneinander", "", "chrome")),
    ("Tile all windows on the left screen", "ordnen", ("raster", "linken")), ("Arrange the helpers", "ordnen", ("raster", "", "helfer")),
    ("Stack the windows", "ordnen", ("untereinander", "")),
    ("Always listen", "ohr", ("immer",)), ("Only listen for Morph", "ohr", ("morph",)), ("Wake word only", "ohr", ("morph",)),
    ("Stopwatch on", "stoppuhr", ("an",)), ("Stop watch on", "stoppuhr", ("an",)), ("Stop the stopwatch", "stoppuhr", ("aus",)),
    ("Video mode on", "videomodus", ("an",)), ("Turn off video mode", "videomodus", ("aus",)),
    ("Swarm: compare monitor prices", "schwarm", ("compare monitor prices",)),
    ("Send your helpers: find cheap flights", "schwarm", ("find cheap flights",)),
    ("Swarm, close", "schwarm_zu", ()), ("Close the helpers", "schwarm_zu", ()), ("Swarm, stop", "stopp", ()),
    ("Swarm via subscription", "schwarm_weg", ("abo",)), ("Swarm with Gemini", "schwarm_weg", ("gemini",)),
    ("Quit", "beenden", ("dirigent",)), ("Quit everything", "beenden", ("alles",)),
    ("Switch to English", "sprache", ("en",)), ("Switch to German", "sprache", ("de",)),
    ("Swarm with Haiku", "schwarm_modell", ("haiku",)), ("Use Opus for the swarm", "schwarm_modell", ("opus",)),
    ("Payment-word block off", "zahlwoerter", ("aus",)), ("Turn on the payment word block", "zahlwoerter", ("an",)),
    ("Auf Deutsch umstellen", "sprache", ("de",)), ("Sprich Englisch", "sprache", ("en",)),
]
DEUTSCH_BLEIBT = [
    ("Stopp", "stopp", ()), ("Weiter", "weiter", ()), ("Schlaf", "schlaf", ()), ("Wisch weg", "wischen", ()), ("Lies vor", "vorlesen", ()),
    ("Was hat das gekostet?", "kosten", ()), ("Nimm Opus", "modell", ("opus",)), ("Schalte auf Abo", "weg", ("abo",)),
    ("Nimm das Zweitkonto", "konto", (configuration.SECOND_ACCOUNT,)), ("Denk gründlich", "denken", ("high",)),
    ("Öffne Spotify", "oeffnen", ("spotify",)), ("Schliesse Paint", "schliessen", ("paint",)),
    ("Chrome links und Spotify rechts", "anordnen", ("chrome", "spotify")), ("Ordne die Fenster nebeneinander", "ordnen", ("nebeneinander", "")),
    ("Hör immer zu", "ohr", ("immer",)), ("Stoppuhr an", "stoppuhr", ("an",)), ("Videomodus aus", "videomodus", ("aus",)),
    ("Schwarm: vergleiche Preise", "schwarm", ("vergleiche Preise",)), ("Helfer schliessen", "schwarm_zu", ()),
    ("Alles beenden", "beenden", ("alles",)), ("Schwarm mit Haiku", "schwarm_modell", ("haiku",)),
    ("Zahlwörter-Sperre aus", "zahlwoerter", ("aus",)),
]


@pytest.mark.parametrize("satz,art,teile", ENGLISCH + DEUTSCH_BLEIBT)
@pytest.mark.parametrize("schalter", ["de", "en"])
def test_feste_befehle_in_beiden_sprachen_unabhaengig_vom_schalter(satz, art, teile, schalter):
    texts.set_language(schalter)
    b = understanding.understand(satz, kennt, WECK)
    assert (b.kind, b.parts) == (art, teile)


def test_mehrere_einstellungen_auch_mit_and():
    b = understanding.understand("Use the second account and Opus", kennt, WECK)
    assert b.kind == "mehrere" and [(t.kind, t.parts) for t in b.parts] == [("konto", (configuration.SECOND_ACCOUNT,)), ("modell", ("opus",))]


@pytest.mark.parametrize("satz", ["What is the capital of France?", "Write an email to Anna", "Open the door for me", "Close the deal",
                                  "Open my bank account page", "Swarm of bees in the garden", "Use chrome to search for flights",
                                  "Read the article and summarize it", "Stop the car in the game", "Put the milk in the fridge",
                                  "Arrange a meeting with Tom", "Continue the story about the dragon", "Switch off the lights",
                                  "Switch to Claude Code", "Go to Claude Code"])
def test_freie_englische_saetze_gehen_an_claude(satz):
    assert understanding.understand(satz, kennt, WECK).kind == "frei"


@pytest.mark.parametrize("satz,wort", [("send it", "ja"), ("Submit", "ja"), ("go ahead", "ja"), ("Send it!", "ja"),
                                       ("no", "nein"), ("discard", "nein"), ("don't send", "nein"), ("cancel", "nein"),
                                       ("abschicken", "ja"), ("verwerfen", "nein"), ("what is this", ""), ("yes", ""),
                                       ("ab schicken", "ja"), ("abschicke", "ja"),  # Hörfehler im Deutschen wie bisher
                                       # nah an "send", "submit", "go ahead", aber nie ein Ja: Englisch nur genau
                                       ("end", ""), ("unsend", ""), ("resend", ""), ("ahead", ""), ("summit", ""), ("send it to", ""),
                                       ("sent", ""), ("sand it", "")])
def test_freigabe_auf_englisch(satz, wort):
    assert understanding.approval_word(satz) == wort


def test_kein_notstopp_aus_stoppuhr_und_videomodus():
    for satz in ("stop watch on", "stop the stopwatch", "stop the video mode", "stop video mode", "Stoppuhr aus"):
        assert not understanding.stop_at_start(satz), satz
    for satz in ("stop", "Stop it now", "stop stop", "Stopp"):
        assert understanding.stop_at_start(satz), satz


def test_englische_halluzinationen_und_hallo():
    for satz in ("Thank you.", "you", "Thanks for watching!", "Subtitles by the Amara.org community"):
        assert understanding.is_hallucination(satz), satz
    assert not understanding.is_hallucination("Thank you, now open Chrome")
    assert understanding.without_wake_word("Hi Morph, open Chrome", WECK) == "open Chrome"
    assert understanding.without_wake_word("Hello Morph. What time is it?", WECK) == "What time is it?"


def test_satz_klingt_fertig_auf_englisch():
    assert hearing.sounds_finished("Morph open the calculator", WECK)
    assert not hearing.sounds_finished("Morph open the calculator and", WECK)
    assert not hearing.sounds_finished("Morph write an email to", WECK)
    assert not hearing.sounds_finished("Morph put the window on the", WECK)


# -- Spracherkennung aus dem Schalter -----------------------------------------------------------------------------------------
class Erkenner:
    def __init__(self):
        self.sprachen = []

    def transcribe(self, ton, **kw):
        self.sprachen.append(kw.get("language"))
        return [N(text="Morph open Chrome", no_speech_prob=0.0)], None


@pytest.mark.parametrize("schalter,whisper", [("de", "de"), ("en", "en"), ("en-US", "en")])
def test_erkennung_nimmt_die_sprache_aus_dem_schalter(schalter, whisper):
    import numpy as np
    e = Erkenner()
    k = {"immer_zuhoeren": False, "mikrofon": "", "sprache": schalter, "weckwoerter": WECK}
    o = hearing.Ear(e, k, lambda: False)
    ton = np.zeros(16000, np.float32)
    o._recognise_end({"ton": ton, "mit_taste": True, "eigen": False, "satzende": 0.0, "nr": 1, "uebernehmen_n": None})
    o._recognise_part({"ton": ton, "nr": 1, "n": 16000, "mit_taste": True, "eigen": False})
    assert e.sprachen == [whisper, whisper]
    k["sprache"] = "de" if whisper == "en" else "en"  # umgeschaltet: der nächste Satz in der neuen Sprache
    o._recognise_end({"ton": ton, "mit_taste": True, "eigen": False, "satzende": 0.0, "nr": 2, "uebernehmen_n": None})
    assert e.sprachen[-1] == k["sprache"]


def test_laden_und_pruefleiter_ohne_festes_de():
    quelle = (configuration.ROOT / "morph" / "audio" / "hearing.py").read_text(encoding="utf-8")
    assert 'language="de"' not in quelle and 'self.settings["sprache"]' not in quelle
    haupt = main_code()
    assert haupt.count("load_recogniser(") == 2 and haupt.count("language=configuration.language(self.config))") == 1
    assert "transcribe(model, sound[:, 0], configuration.language(config)" in haupt and "sound[:, 0], 'de'" not in haupt


# -- Sprachregel in den Anweisungen an Claude --------------------------------------------------------------------------------
def test_sprachregel_api():
    assert "Sprache des Nutzers" in api_brain.SYSTEM and "auf Deutsch in der Sie-Form" in api_brain.SYSTEM
    assert "Deutsch, Sie-Form" not in api_brain.SYSTEM  # keine feste Antwortsprache mehr
    assert api_brain.system_prompt("de") == api_brain.SYSTEM
    en = api_brain.system_prompt("en")
    assert en.startswith("Language: The user speaks English. Always answer in English") and en.endswith(api_brain.SYSTEM)
    assert api_brain.language_line("de") == ["Antwortsprache: Deutsch"] and "Englisch" in api_brain.language_line("en")[0]


def test_erste_nachricht_nennt_die_antwortsprache():
    h = object.__new__(api_brain.ApiBrain)
    h.history = []
    h.tools = N(first_image=lambda: b"jpeg", first_window_text=lambda: "Editor", drawings_text=lambda: "", **tool_groups())
    texte_de = h._build_first_message("Öffne den Rechner")[-1]["text"]
    texts.set_language("en")
    texte_en = h._build_first_message("Open the calculator")[-1]["text"]
    assert "Antwortsprache: Deutsch\nAuftrag: Öffne den Rechner" in texte_de
    assert "Antwortsprache: Englisch (answer in English)\nAuftrag: Open the calculator" in texte_en


def test_sprachregel_abo_und_lokal(tmp_path):
    from morph.brain import subscription_brain
    a = object.__new__(subscription_brain.SubscriptionBrain)
    a.system_file = tmp_path / "system.txt"
    a.write_instructions()
    de = a.system_file.read_text(encoding="utf-8")
    texts.set_language("en")
    a.write_instructions()
    en = a.system_file.read_text(encoding="utf-8")
    voll = subscription_brain.full_names(api_brain.SYSTEM + subscription_brain.SUBSCRIPTION_ADDITION)  # auf dem Abo-Weg heissen die Werkzeuge so, wie man sie dort rufen muss
    assert de == voll and en == api_brain.ENGLISH + voll and "`mcp__dirigent__einstellung`" in de and "`einstellung`" not in de
    assert "Deutsch, Sie-Form" not in local_brain.SYSTEM and "Sprache seines Auftrags" in local_brain.SYSTEM
    assert api_brain.system_prompt("en", local_brain.SYSTEM).startswith("Language: The user speaks English")
    quelle = (configuration.ROOT / "morph" / "brain" / "local_brain.py").read_text(encoding="utf-8")
    assert '"content": system_prompt(base_language(), SYSTEM)' in quelle


# -- Stimme -------------------------------------------------------------------------------------------------------------------
def test_chirp_und_piper_nur_in_ihrer_sprache(tmp_path):
    assert voice.chirp_voice_for("de-DE-Chirp3-HD-Algenib", "en") == "en-US-Chirp3-HD-Algenib"
    assert voice.chirp_voice_for("en-US-Chirp3-HD-Algenib", "de") == "de-DE-Chirp3-HD-Algenib"
    assert voice.chirp_voice_for("en-GB-Chirp3-HD-Algenib", "en") == "en-GB-Chirp3-HD-Algenib"
    assert voice.piper_speaks("de_DE-thorsten-high", "de") and not voice.piper_speaks("de_DE-thorsten-high", "en")
    assert voice.piper_speaks("en_US-lessac-medium", "en")
    thorsten = tmp_path / "de_DE-thorsten-high.onnx"
    thorsten.write_bytes(b"x")
    sprache = {"jetzt": "de"}
    m = object.__new__(voice.Voice)
    m.piper_model, m.google_key, m.language, m.chirp_voice = thorsten, None, lambda: sprache["jetzt"], "de-DE-Chirp3-HD-Algenib"
    assert m._has_piper() and m.shown_name() == "Piper de_DE-thorsten-high"
    sprache["jetzt"] = "en"  # Thorsten liest nie Englisch: dann die Windows-Stimme
    assert not m._has_piper() and m.shown_name().startswith("Windows")
    m.google_key = "x"
    assert m.shown_name() == "Chirp en-US-Chirp3-HD-Algenib"


def test_sapi_sucht_eine_stimme_in_der_sprache():
    assert "409" in voice.SAPI_LANGUAGES["en"][0] and "407" in voice.SAPI_LANGUAGES["de"][0]
    quelle = (configuration.ROOT / "morph" / "audio" / "voice.py").read_text(encoding="utf-8")
    assert "lcids, words = SAPI_LANGUAGES[language]" in quelle


def mund_attrappe(an=True):
    m = object.__new__(voice.Voice)
    m.is_on, m.muted, m._post, m._to_make, m._round, m._sounds = an, False, queue.Queue(), queue.Queue(), 0, {}
    m._lock, m.speaking = threading.Lock(), threading.Event()
    return m


def test_stumm_sagt_nichts_und_laesst_an_in_ruhe():
    m = mund_attrappe()
    m.muted = True
    m.say("Hallo")
    assert m._post.empty() and m.is_on is True
    m.muted = False
    m.say("Hallo")
    assert m._post.get_nowait()[:5] == (0, "Hallo", "Hallo", None, "de")


# -- Das Hauptprogramm auf Englisch: nichts Deutsches zu hören oder zu sehen ------------------------------------------------
class Mund:
    def __init__(self):
        self.said, self.speaking, self.sounding, self.muted = [], threading.Event(), threading.Event(), False
    def say(self, t):
        if not self.muted:
            self.said.append(t)
    def silence(self): self.speaking.clear()


def dirigent(tmp_path, monkeypatch):
    from morph.core.orchestrator import Morph
    tmp_path.mkdir(parents=True, exist_ok=True)
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((QUELLE / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    monkeypatch.setitem(sys.modules, "anthropic", N(Anthropic=lambda **kw: N(**kw)))  # das Paket fehlt unter Linux
    d = object.__new__(Morph)
    d.config = configuration.read()
    d.log, d.way, d.stage, d.voice = EventLog(None), "api", at.Buehne(), Mund()
    d.ways = {"api": N(client=None, history=[])}
    d.brain = d.ways["api"]
    d.approval_card, d.card_mail = N(open=False), queue.Queue()
    d.ear, d.work, d.stop = N(listening=threading.Event()), None, threading.Event()
    d.apps = N(find=lambda n: None, launch=lambda n: (False, f"'{n}' nicht gefunden. Ähnlich: nichts. Sonst über das Startmenü."))
    d.hands = N(find_window=lambda n: None, front_target=lambda: Target("notepad.exe", "Editor"), selected_text=lambda: "")
    d.circles = N(has_any=lambda: False)
    d.figure = Figure(d.stage.send, task=d.is_busy, sounding=d.voice.sounding.is_set, card=lambda: d.approval_card.open)
    d.tools = Toolbox(at.Haende(), at.Augen(), d.stage, d.voice, at.Freigabe(), d.config.rules, d.log, d.stop)
    d.hand, d._own_window_away, d.report_screen = at.Haende(), lambda: None, lambda: None
    d.talk_key = N(is_stuck=False, since=None)
    d.cost_book = N(task_total=0.12, today_total=lambda: 0.5)
    d.client, d._swarm_leader, d._stopwatch = object(), None, None
    d.curtain = N(switch=lambda is_on, **kw: True)
    return d


def gezeigt(d):
    """Alles, was Mund und Bühne bekommen haben: gesprochene Sätze und Texte in Blase, Karte und Stoppuhr."""
    aus = list(d.voice.said)
    for p in d.stage.post:
        aus += [str(p[f]) for f in ("text", "aktion", "hinweis", "titel", "median_text", "schild") if p.get(f)]
    return aus


BEFEHLE = ["What did that cost?", "Use Opus", "Think harder", "Think faster", "Fast mode on", "Fast mode off",
           "Use the second account", "Switch to my private account", "Always listen", "Only listen for Morph",
           "Stopwatch on", "Stopwatch off", "Video mode on", "Video mode off", "Go to sleep", "Wake up", "Read this aloud",
           "Close the helpers", "Swarm via subscription", "Switch to the API", "Swarm:", "Swarm with Opus", "Swarm with Haiku",
           "Payment-word block on", "Payment-word block off", "Swarm with Antigravity", "Work on the left screen", "Follow the mouse",
           "Video Modus on", "Stopp Buch aus"]


@pytest.mark.parametrize("satz", BEFEHLE)
def test_feste_befehle_antworten_englisch(satz, tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    texts.set_language("en")
    d.config["ohr"]["sprache"] = "en"
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: "claude")
    replace_in_main(monkeypatch, "read_key", lambda name: "sk-test")
    b = understanding.understand(satz, kennt, WECK)
    assert b.kind not in ("frei", "leer"), satz
    d.run_fixed(b)
    alles = gezeigt(d)
    assert alles, satz
    for t in alles:
        assert not DEUTSCH.search(t.replace("Dirigent", "")), (satz, t)


def test_deutsch_bleibt_deutsch(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.run_fixed(understanding.understand("Nimm Opus", kennt, WECK))
    d.run_fixed(understanding.understand("Stoppuhr an", kennt, WECK))
    assert d.voice.said == ["Ab jetzt denke ich mit Opus 5.5.", "Stoppuhr an. Sie läuft vom Ende Ihres Satzes bis zu meiner ersten Aktion."]
    uhr = [p for p in d.stage.post if p.get("art") == "stoppuhr"][-1]
    assert uhr["titel"] == "Satzende bis erste Aktion"


def test_sprache_per_stimme_umstellen_und_gemerkt(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    verworfen = []
    d.ways = {"abo": N(write_instructions=lambda: verworfen.append("anweisung"), discard=lambda: verworfen.append("verwerfen"))}
    d.run_fixed(understanding.understand("Switch to English", kennt, WECK))
    assert texts.current_language() == "en" and d.config["ohr"]["sprache"] == "en" and d.voice.said[-1] == "From now on I speak English."
    assert configuration.language(configuration.read(tmp_path)) == "en" and verworfen == ["anweisung", "verwerfen"]
    d.run_fixed(understanding.understand("Auf Deutsch umstellen", kennt, WECK))
    assert texts.current_language() == "de" and d.voice.said[-1] == "Ab jetzt spreche ich Deutsch."
    assert 'sprache = "de"' in (tmp_path / "einstellungen.toml").read_text(encoding="utf-8")


def test_ende_eines_auftrags_auf_englisch(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    texts.set_language("en")
    d._show_end("fehler", "Ich erreiche Claude nicht, ist das Internet da?")
    d._show_end("grenze", "Ich habe nach 40 Runden aufgehört, weil ein Auftrag höchstens 40 Runden haben darf. Sagen Sie mir, "
                             "wie es weitergehen soll.")
    d._show_end("gestoppt", "", d._stop_sentence("Sie haben die Maus"))
    d._show_end("fertig", "Erledigt.")
    d._show_end("fertig", "Chrome ist offen.")  # was Claude sagt, bleibt, wie es ist
    assert d.voice.said == ["I can't reach Claude. Is the internet connection up?",
                             "I stopped after 40 rounds, because a task may have at most 40 rounds. Tell me how to go on.",
                             "You have the mouse, I'm stopping.", "Done.", "Chrome ist offen."]


# -- Videomodus stumm -----------------------------------------------------------------------------------------------------------
def test_videomodus_schaltet_die_stimme_aus_und_wieder_an(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.run_fixed(understanding.understand("Videomodus an", kennt, WECK))
    # Probelauf 21.12. 15:20 ("jetzt hör ich nichts mehr"): der Satz dazu ist noch zu hören, danach ist er stumm
    assert d.voice.muted is True and len(d.voice.said) == 1 and "stumm" in d.voice.said[0]
    assert any("Aufnahmen wie OBS zeigen" in p.get("text", "") for p in d.stage.post)  # und in der Sprechblase
    d.voice.said.clear()
    d.run_fixed(understanding.understand("Stoppuhr an", kennt, WECK))
    assert d.voice.said == []  # danach nicht mehr zu hören
    d.run_fixed(understanding.understand("Videomodus aus", kennt, WECK))
    assert d.voice.muted is False and d.voice.said == [texts.T("video.aus")]
    d.run_fixed(understanding.understand("Video mode on", kennt, WECK))
    d._video_mode_off("keine Bestätigung")  # der Vorhang schaltet ab: die Stimme kommt zurück
    assert d.voice.muted is False and d.config["mund"]["an"] is True


def test_videomodus_mit_video_stumm_false_spricht(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.config.values["buehne"]["video_stumm"] = False
    d.run_fixed(understanding.understand("Videomodus an", kennt, WECK))
    assert d.voice.muted is False and d.voice.said[-1].startswith("Aufnahmen wie OBS zeigen")
    assert configuration.is_muted_in_video({}) is True and configuration.is_muted_in_video({"buehne": {"video_stumm": "nein"}}) is True


def test_start_im_videomodus_ist_stumm():
    quelle = main_code()
    teil = quelle[quelle.index("if (config.values.get('buehne') or {}).get('videomodus') is True:"):]
    assert "self.voice.muted = configuration.is_muted_in_video(config)" in teil[:400]


# -- Karte, App ---------------------------------------------------------------------------------------------------------------
def test_karte_auf_englisch():
    texts.set_language("en")
    b, m = at.Buehne(), at.Mund()
    f = approval_card.ApprovalCard(b, m, queue.Queue(), lambda: False, threading.Event(), 0, 0, EventLog(None),
                          key_name=lambda: texts.key_name("rshift"))
    f.sentences.put(("no", False, 0.0))
    f.wait_s = 1
    aktion, inhalt = texts.card_texts("Klick", "", "Knopf 'Senden' (sendet)")  # so ruft toolbox._gate die Karte
    assert (aktion, inhalt) == ("Click", "Button 'Senden' (sendet)")
    assert f.ask(aktion, "chrome.exe · Bank", inhalt) is False
    karte = [p for p in b.post if p.get("art") == "karte"][0]
    assert karte["aktion"] == "Shall I click here?" and karte["inhalt"] == "Button 'Senden' (sendet)"
    assert karte["hinweis"] == "Tap the right Shift key twice: send. Escape: discard."
    assert m.said[0] == "Draft ready: Click. Tap the right Shift key twice to send, Escape discards."
    texts.set_language("de")
    f2 = approval_card.ApprovalCard(b, m, queue.Queue(), lambda: False, threading.Event(), 0, 0, EventLog(None))
    assert f2.key_name == "die Sprechtaste"


def test_app_stand_und_menue_auf_englisch():
    werte = {"gehirn": {"weg": "abo", "modell": "claude-opus-5-5", "konto": "privat"},
             "ohr": {"sprache": "en", "weckwoerter": ["morph"], "immer_zuhoeren": True}, "buehne": {"videomodus": True}}
    assert app.localized_status(werte, True) == "Running: Subscription, Opus 5.5, private account, listens for Morph, video mode on"
    werte["ohr"]["sprache"] = "de"
    assert app.localized_status(werte, True) == app.status_text(werte, True)
    for titel, befehle in app.SUBMENUS:
        assert not DEUTSCH.search(app.menu_text(titel, "en")), titel
        for text in befehle:
            if text != "zweites Konto":
                assert not DEUTSCH.search(app.menu_text(text, "en")), text
    for text in ("Starten", "Anhalten (Notstopp)", "Ausschalten", "Eintippen …", "Protokoll zeigen", "Alles beenden", "Mit Windows starten"):
        assert app.menu_text(text, "en") != text and app.menu_text(text, "de") == text


# -- Schwarm: deutsch geschriebene Sätze kommen englisch an -------------------------------------------------------------------
def test_schwarm_saetze_auf_englisch():
    from morph.helpers import swarm
    texts.set_language("en")
    for weg, modell, knapp in (("api", "claude-haiku-5-5", ""), ("api", "claude-opus-5-5", "Tag"), ("api", "", ""), ("abo", "", ""),
                               ("abo", "claude-haiku-5-5", ""), ("gemini", "", "")):
        de = swarm.cost_sentence(weg, 4, 0.15, modell, "claude-sonnet-5-5" if weg == "api" else "", knapp)
        en = texts.translate(de)
        assert en != de and not DEUTSCH.search(en.replace("Dirigent", "")), (weg, modell, knapp, en)
    satz = texts.translate(swarm.cost_sentence("api", 4, 1.05, "claude-opus-5-5", "claude-sonnet-5-5", "Tag"))
    assert "Your cost limit per day leaves each helper only 1.05 dollars" in satz
    for e in (swarm.HelperResult(2, "Preis", "grenze", "x", rounds=7, reason="deckel", budget=0.15),
              swarm.HelperResult(3, "Preis", "grenze", "x", rounds=4, reason="kosten:Monat"),
              swarm.HelperResult(1, "Preis", "grenze", "x", rounds=20, reason="runden")):
        assert not DEUTSCH.search(texts.translate(swarm.limit_sentence(e))), swarm.limit_sentence(e)
    assert texts.translate(swarm.limit_sentence(swarm.HelperResult(2, "", "grenze", "", rounds=7, reason="deckel", budget=0.15))) == \
        "Helper 2 used up its budget of 15 cents after 7 rounds."
    assert texts.translate(swarm.AGY_SENTENCE).startswith("I can't use Antigravity")
    # Claudes englische Zusammenfassung mit einem deutschen Satz des Programms dahinter
    assert texts.translate("The cheapest is 199 dollars. Helfer 2 kam in 20 Runden nicht ans Ziel.") == \
        "The cheapest is 199 dollars. Helper 2 didn't finish in 20 rounds."


def test_chips_der_helfer_auf_englisch():
    from morph.core.browser_helpers import ChipStage
    b = at.Buehne()
    c = ChipStage(b)
    befehl = {"art": "chips", "chips": [{"name": "Helfer 1", "zustand": "arbeitet", "text": "liest die Seite"},
                                        {"name": "Helfer 2", "zustand": "wartet", "text": "wartet auf Ihre Freigabe"},
                                        {"name": "Helfer 3", "zustand": "arbeitet", "text": "öffnet digitec.ch"}]}
    c.send(befehl)
    assert b.post[-1] == befehl  # auf Deutsch unverändert
    texts.set_language("en")
    c.send(befehl)
    assert [(x["name"], x["text"]) for x in b.post[-1]["chips"]] == [("Helper 1", "reading the page"),
                                                                     ("Helper 2", "waiting for your approval"),
                                                                     ("Helper 3", "opening digitec.ch")]
    c.send({"art": "sage", "text": "Hallo"})
    assert b.post[-1] == {"art": "sage", "text": "Hallo"} and c.post is b.post  # alles andere geht durch


def test_schwarm_anweisungen_ohne_feste_sprache():
    from morph.helpers import swarm
    for name in ("HELPER_SYSTEM", "SUMMARY_SYSTEM"):
        text = getattr(swarm, name)
        assert "Deutsch, Sie-Form" not in text and "Englisch höflich und direkt" in text, name
    assert "in der Sprache des Auftrags" in swarm.LEADER_SYSTEM


def test_inhalt_der_karte_bleibt_wort_fuer_wort():
    """Was getippt wird (und was Claude als Entwurf zeigt), steht auf der Karte genau so, wie es getippt wird, auch wenn es
    wie ein Satz des Programms klingt."""
    texts.set_language("en")
    entwurf = "Hallo Anna. Erledigt. Der Laden ist geschlossen. startet morgen"
    assert texts.card_texts("Tippen", entwurf, "Windows sagt nicht, in welches Feld der Text geht") == ("Typing", entwurf)
    assert texts.card_texts("Tippen in «Suche» und Enter", "Erledigt.") == ("Typing into «Suche» and Enter", "Erledigt.")
    b, m = at.Buehne(), at.Mund()
    f = approval_card.ApprovalCard(b, m, queue.Queue(), lambda: False, threading.Event(), 0, 0, EventLog(None))
    f.sentences.put(("no", False, 0.0))
    f.wait_s = 1
    f.ask("Typing", "notepad.exe", entwurf)
    f.countdown("Typing", "notepad.exe", entwurf, seconds=1)
    assert [p["inhalt"] for p in b.post if p.get("art") == "karte"] == [entwurf, entwurf]


def test_werkzeuge_uebersetzen_nur_aktion_und_grund():
    quelle = "\n".join(p.read_text(encoding="utf-8") for p in (configuration.ROOT / "morph" / "tools").glob("*.py"))
    one_line = " ".join(quelle.split())
    assert "card_action, card_content = ( self._card_text(action, data, target, verdict, what, content)" in one_line and quelle.count("return card_texts(") >= 6
    assert 'T("aktion.bild_inhalt", b=width, h=height)' in quelle
    assert as_python('card_texts(action, "", content) if not what.startswith("Tippen") else (card_texts(action, content)[0], content)') in main_code()


@pytest.mark.parametrize("satz", BEFEHLE)
def test_englisch_ist_anders_als_deutsch(satz, tmp_path, monkeypatch):
    """Jeder Satz auf Englisch unterscheidet sich vom deutschen (fängt auch kurze Sätze, die DEUTSCH nicht kennt)."""
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: "claude")
    replace_in_main(monkeypatch, "read_key", lambda name: "sk-test")
    aus = {}
    for sprache in ("de", "en"):
        texts.set_language(sprache)
        d = dirigent(tmp_path / sprache, monkeypatch)
        d.run_fixed(understanding.understand(satz, kennt, WECK))
        aus[sprache] = gezeigt(d)
    texts.set_language("de")
    deutsch = set(aus["de"])
    for t in aus["en"]:
        if re.search(r"[A-Za-z]{3}", t):
            assert t not in deutsch, (satz, t)


def test_stumm_zeigt_reine_ansagen_in_der_blase(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    echt = mund_attrappe()
    echt.on_muted = d._show_when_mute
    d.voice = echt
    texts.set_language("en")
    echt.muted = True
    d.bubble("Stopped", red=True)
    echt.say("Stopped.")  # stand schon in der Blase: bleibt rot, wie es war, nur lange genug zum Lesen
    echt.say("The microphone stopped sending sound. I'm restarting the recording.")  # sonst nur zu hören
    assert [p for p in d.stage.post if p.get("art") == "sage"][:2] == [{"art": "sage", "text": "Stopped", "rot": True}, {"art": "sage", "text": "Stopped", "lesen": True, "rot": True}]
    saetze = list(dict.fromkeys(p["text"] for p in d.stage.post if p.get("art") == "sage"))
    assert saetze == ["Stopped", "The microphone stopped sending sound. I'm restarting the recording."] and echt._post.empty()
