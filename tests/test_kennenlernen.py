"""Der erste Start als Gespräch (introduction.py): mit der Stimme und mit der Maus, auf Deutsch und Englisch, auch ohne Mikrofon. Der ganze Weg eines Satzes
(_satz) mit Attrappen nur für Windows; die Zeit stellt der Test."""
import json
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
from morph.app import introduction, app_link  # noqa: E402
from morph.common import configuration, naming, texts  # noqa: E402
from morph.audio import voices  # noqa: E402
from morph.brain import api_brain as hirnmodul  # noqa: E402
from morph.audio import hearing as ohrmodul  # noqa: E402
from test_alltag import bau, blasen, fertig  # noqa: E402,F401

import morph.__main__ as haupt  # noqa: E402
from morph.audio import audio_inputs  # noqa: E402
from program_parts import replace_in_main  # noqa: E402

pytestmark = pytest.mark.kennenlernen
STIMMEN = [voices.VoiceInfo("piper:de_DE-thorsten-high", "Thorsten", "m"), voices.VoiceInfo("windows:Katja", "Katja (Windows)", "w")]


class Mund:
    """Schweigt sofort wieder. Merkt sich, was er sagte und mit welcher Stimme."""
    def __init__(self): self.said, self.womit, self.selected, self.speaking, self.sounding, self.muted, self.is_on, self.google_key = [], [], "piper:de_DE-thorsten-high", threading.Event(), threading.Event(), False, True, None
    def identifier(self): return self.selected
    def say(self, t, show=None, voice=""):
        self.said.append(t)
        self.womit.append(voice or self.selected)
        if show:
            show(t)
    def silence(self): self.speaking.clear()
    def voice_changed(self): pass


@pytest.fixture
def los(bau, tmp_path, monkeypatch):  # noqa: F811
    """Ein Hauptprogramm mit laufendem Kennenlernen. d.wait(s): so viele Sekunden vergehen."""
    monkeypatch.setattr(voices, "available", lambda mund, sp: list(STIMMEN))
    monkeypatch.setattr(voices, "has_piper", lambda: False)

    def neu(sprache="de", starten=True, daten=None):
        d = bau()
        d.config["ohr"]["sprache"] = sprache
        texts.set_language(sprache)
        d.voice, d.bilder, versatz = Mund(), [], [0.0]
        d.approval_card.voice = d.voice
        d.ear = N(listening=threading.Event(), recognising_key=threading.Event(), began_at={}, device_name=lambda: "Headset", talking=lambda: False, echoes=lambda: False)
        d.ear.listening.set()
        d.typed_only, d._in_a_game, d.key = False, False, [False]
        d.talk_key = type("Taste", (), {"is_stuck": False, "since": None, "name": "rshift", "__call__": lambda s: d.key[0]})()
        d.warm_up, d.windows.is_pressed = lambda: None, lambda n: n == getattr(d, "gehalten", "")
        d.voice.voice_changed = lambda: setattr(d.voice, "selected", d.config["mund"].get(f"stimme_{texts.base_language()}") or d.voice.selected)
        k = d._introduction = introduction.Introduction(d, daten or tmp_path / "kennenlernen.json", d.bilder.append, lambda: time.monotonic() + versatz[0], uses_thread=False)

        def warte(s=2.0, schritt=0.5):
            for _ in range(round(s / schritt)):
                versatz[0] += schritt
                k.tick()
        d.warte = warte
        if starten:
            k.start()
        return d
    return neu


def schritt(d): return d.introduction.step
def lies(): return configuration.read(configuration.ROOT)  # die Kopie dieses Tests
def datei(d): return lies().values
def bild(d): return d.introduction.page_state()
def wahl(d): return [w["id"] for w in bild(d)["wahl"]]


def klick(d, tat, wert="", gang=None, feld=None):
    """Ein Klick in der Seite (einrichten.js klick), mit der Nummer des Stands, den sie gerade zeigt."""
    k = d.introduction
    assert k.from_app({"art": "tu", "was": "einrichten", "tat": tat, "wert": wert, "feld": k.page_state().get("wert", "") if feld is None else feld, "gang": k.revision if gang is None else gang}) is True


def bis(d, ziel):
    """Mit "Überspringen" bis zu diesem Schritt."""
    for _ in range(12):
        if schritt(d) == ziel:
            return d
        klick(d, "weiter")
    raise AssertionError(ziel)


# -- Der ganze Weg ---------------------------------------------------------------------------------------------------------------------------------------
def test_das_ganze_gespraech_mit_der_stimme(los):
    d = los()
    assert schritt(d) == "hallo" and "ich bin Morph. Halten Sie die rechte Umschalttaste" in d.voice.said[-1]
    d.take_sentence("Hallo, hörst du mich?", True)
    d.warte()
    assert schritt(d) == "name"
    d.take_sentence("Nova", True)
    assert d.wake_name() == "Nova" and "Nova, hörst du mich" in d.voice.said[-1] and datei(d)["ohr"]["name"] == "Nova"
    d.take_sentence("Morph, hallo", False)  # der alte geht noch
    assert schritt(d) == "name" and d.config["ohr"]["weckwoerter"].is_new
    d.take_sentence("Nova, hörst du mich?", False)
    d.warte()
    assert schritt(d) == "anrede" and list(d.config["ohr"]["weckwoerter"]) == ["nova"] and datei(d)["ohr"]["name_vorher"] == ""
    d.take_sentence("Ich bin Alex, und du", True)
    d.warte()
    assert datei(d)["nutzer"] == {"name": "Alex", "anrede": "du"} and schritt(d) == "stimme" and "per Du" in " ".join(d.voice.said)
    d.take_sentence("Anders bitte", True)
    assert d.voice.womit[-3:-1] == [s.identifier for s in STIMMEN] and "Welche Stimme" in d.voice.said[-1]
    d.take_sentence("Die zweite", True)
    assert datei(d)["mund"]["stimme_de"] == "windows:Katja" and d.voice.womit[-1] == "windows:Katja" and schritt(d) == "stimme"  # in der neuen Stimme: "Passt das?"
    d.take_sentence("Ja", True)
    assert schritt(d) == "aussehen" and "deine Augen" in d.voice.said[-1]  # ab jetzt per Du
    d.take_sentence("Hell bitte", True)
    assert datei(d)["buehne"]["aussehen"] == "hell" and schritt(d) == "aussehen" and [w["id"] for w in bild(d)["wahl"] if w["gewaehlt"]] == ["hell"]
    d.take_sentence("Weiter", True)
    assert schritt(d) == "auftrag" and "Halte die rechte" in d.voice.said[-1]
    d.take_sentence("Öffne Spotify", True)
    fertig(d)
    d.warte(4)
    assert d.apps.auf == ["spotify"] and schritt(d) == "auftrag" and "wofür ich denken muss" in d.voice.said[-1]  # das ging ohne Claude und beweist nichts
    d.take_sentence("Weiter", True)
    assert schritt(d) == "anhalten"
    d.warte(3)
    assert "Eins, zwei, drei, vier." in d.voice.said
    d.take_sentence("Stopp", False)
    assert bild(d)["wie"] == "sag" and bild(d)["haltung"] == "gestoppt"
    d.warte(3)
    assert schritt(d) == "nie" and any("Genau so" in t for t in d.voice.said)
    warte_bis(lambda: d.approval_card.open)
    d.take_sentence("Nein", False)
    warte_bis(lambda: not d.approval_card.open)
    warte_bis(lambda: any("Nichts ging hinaus" in t for t in d.voice.said))
    d.warte(2)
    assert "Ruf Nova, oder halte die rechte Umschalttaste" in d.voice.said[-1]
    assert schritt(d) == "" and d.bilder[-1] == {} and "fertig" in json.loads(d.introduction.file.read_text())
    assert not d.claude.auftraege  # kein einziger Aufruf
    assert not [z for z in d.log.lines if z["ereignis"].startswith("fehler")]
    gezeichnet = [p for p in d.stage.post if p["art"] not in ("sage", "zustand", "karte", "karte_weg", "tafel", "modus", "aussehen")]
    assert gezeichnet and not d.tools.drawings  # ohne Fenster stand ein Beispiel da, und es ist wieder weg
    assert "Nova" not in json.dumps(d.log.lines) and "Alex" not in json.dumps(d.log.lines)  # Namen stehen nie im Protokoll


def warte_bis(was, s=5):
    ende = time.monotonic() + s
    while not was():
        assert time.monotonic() < ende
        time.sleep(0.01)


def test_das_ganze_gespraech_nur_mit_der_maus(los):
    d = los()
    klick(d, "weiter")
    klick(d, "wahl", "Nova")
    assert d.wake_name() == "Nova" and schritt(d) == "name" and bild(d)["phase"] == "rufen"
    klick(d, "weiter")
    klick(d, "wahl", "du", feld="alex")
    assert naming.user_name(d.config.values) == "Alex" and naming.says_du(d.config.values)
    d.warte()
    assert schritt(d) == "stimme" and [(w["name"], w["gewaehlt"], w["art"]) for w in bild(d)["wahl"]] == [("Thorsten", True, "piper"), ("Katja (Windows)", False, "windows")]
    klick(d, "probe", "2")
    assert d.voice.womit[-1] == "windows:Katja" and d.config["mund"].get("stimme_de") != "windows:Katja" and "Welche" not in d.voice.said[-1]
    klick(d, "wahl", "2")
    assert d.config["mund"]["stimme_de"] == "windows:Katja" and schritt(d) == "stimme"
    klick(d, "wahl", "1")  # und wieder zurück
    assert d.config["mund"]["stimme_de"] == STIMMEN[0].identifier
    klick(d, "weiter")
    klick(d, "wahl", "klassisch")
    assert configuration.appearance(d.config) == "klassisch"
    klick(d, "weiter")
    assert not d.tools.drawings  # im Fenster sieht er alle drei nebeneinander: keine Tafel dazu
    d.apps.find = lambda n: ("app", n) if n == "rechner" else None
    klick(d, "wahl", "2")
    warte_bis(lambda: d.apps.auf == ["rechner"])
    fertig(d)
    d.warte(4)
    assert schritt(d) == "auftrag" and "wofür ich denken muss" in bild(d)["satz"] and bild(d)["stand"] == "wartet" and len(wahl(d)) == 3
    klick(d, "weiter")
    assert schritt(d) == "anhalten"
    d.warte(2)
    klick(d, "anhalten")
    assert bild(d)["wie"] == "knopf"
    d.warte(3)
    warte_bis(lambda: d.approval_card.open)
    klick(d, "nein")
    warte_bis(lambda: any("Nichts ging hinaus" in t for t in d.voice.said))
    klick(d, "weiter")
    assert schritt(d) == "" and "Das war alles" in d.voice.said[-1]


def test_auf_englisch(los):
    d = los("en")
    assert "Hello, I'm" in d.voice.said[-1] and bild(d)["werte"]["sprache"] == "en"
    d.take_sentence("Hello there", True)
    d.warte()
    d.take_sentence("How about Kepler", True)
    assert d.wake_name() == "Kepler" and "Kepler, can you hear me" in d.voice.said[-1]
    d.take_sentence("Kepler", False)  # nur der Name: Das kommt nie als Satz an, zählt aber
    d.warte()
    assert schritt(d) == "anrede" and wahl(d) == []  # kein du oder Sie
    d.take_sentence("I'm Alex", True)
    d.warte()
    assert schritt(d) == "stimme" and "Nice to meet you, Alex." in d.voice.said
    deutsch = re.compile(r"[äöüß]|\b(?:ich|Sie|und|nicht|Stimme|Tafel)\b")
    assert not [t for t in d.voice.said if deutsch.search(t)]


def test_die_sprache_wechselt_am_anfang(los):
    d = los()
    klick(d, "sprache")
    assert "Hello, I'm" in d.voice.said[-1] and datei(d)["ohr"]["sprache"] == "en" and schritt(d) == "hallo"
    klick(d, "sprache")
    d.take_sentence("Sorry, can we do this in English please?", True)
    assert datei(d)["ohr"]["sprache"] == "en" and "Loud and clear" in d.voice.said[-1]


# -- Zurück, auslassen, aufhören, wiederholen -------------------------------------------------------------------------------------------------------------
def test_zurueck_ueberspringen_nochmals_und_spaeter(los):
    d = los()
    d.take_sentence("Hallo", True)
    d.warte()
    d.take_sentence("Überspringen", True)
    assert schritt(d) == "anrede"
    d.take_sentence("Zurück", True)
    assert schritt(d) == "name"
    n = len(d.voice.said)
    d.take_sentence("Wie bitte?", True)
    assert d.voice.said[n:] == [d.voice.said[n - 1]]
    d.take_sentence("Später", True)
    assert schritt(d) == "" and "ein andermal" in d.voice.said[-1] and "«" not in d.voice.said[-1] and d.bilder[-1] == {}  # kein Satz zum Auswendiglernen
    d.introduction.offer_when_ready()  # beim nächsten Start: kein Wort mehr davon
    assert not d.introduction.at_startup() and schritt(d) == "" and d.everyday.offer is None
    d.take_sentence("Machen wir jetzt das Kennenlernen", True)
    assert schritt(d) == "hallo"
    d.take_sentence("Später", True)
    d.take_sentence("Richte dich neu ein", True)
    assert schritt(d) == "hallo"


def test_wer_mittendrin_ausschaltet_macht_dort_weiter(los, tmp_path):
    d = bis(los(), "aussehen")
    neu = los(starten=False)
    assert neu.introduction.at_startup() and schritt(neu) == "aussehen" and schritt(d) == "aussehen"
    for alt, jetzt in (("halt", "anhalten"), ("grenzen", "nie"), ("sprechen", "hallo"), ("denken", "auftrag"), ("gibtsnicht", "hallo")):  # so hiess es, bevor die Seite dazukam
        (tmp_path / "kennenlernen.json").write_text(json.dumps({"bis": alt}))
        neu = los(starten=False)
        assert neu.introduction.at_startup() and schritt(neu) == jetzt


def test_etwas_anderes_geht_vor_und_danach_fragt_er_weiter(los):
    d = bis(los(), "name")
    d.take_sentence("Öffne Word", True)
    fertig(d)
    assert d.apps.auf == ["word"] and schritt(d) == "name"
    n = len(d.voice.said)
    d.warte(3)
    assert "Wie soll ich heissen" in d.voice.said[-1] and len(d.voice.said) == n + 1


def test_gespraech_im_zimmer_wird_kein_auftrag(los):
    d = bis(los(), "name")
    d.warte(1)
    d.take_sentence("Hast du gestern noch das Spiel gesehen, das war ja wirklich unglaublich", False)
    assert schritt(d) == "name" and d.wake_name() == "Morph" and not d.claude.auftraege and not d.is_busy()


def test_stopp_macht_ihn_still_und_das_fenster_bleibt(los):
    d = bis(los(), "stimme")
    d.take_sentence("Stopp", True)
    d.warte(5)
    assert schritt(d) == "stimme" and d.bilder[-1]["schritt"] == "stimme"


# -- Sein Name ---------------------------------------------------------------------------------------------------------------------------------------------
def test_ein_schlechter_name_bekommt_einen_besseren_vorschlag(los):
    d = bis(los(), "name")
    d.take_sentence("Max", True)
    assert d.wake_name() == "Morph" and "kurz" in d.voice.said[-1] and "Maxwell" in d.voice.said[-1] and "Trotzdem Max?" in d.voice.said[-1]
    assert [w["name"] for w in d.bilder[-1]["wahl"]][-1] == "Trotzdem Max" and d.bilder[-1]["stand"] == "problem" and d.bilder[-1]["satz"] == d.voice.said[-1]
    d.take_sentence("Ja", True)
    assert d.wake_name() == "Max"
    d = bis(los(), "name")
    d.take_sentence("Stefan und Computer", True)
    assert schritt(d) == "name"
    klick(d, "weiter", feld="Mach")
    assert d.wake_name() == "Morph" and "geht nicht" in d.voice.said[-1] and not any(w["id"].startswith("!") for w in d.bilder[-1]["wahl"])


def test_er_lernt_wie_die_erkennung_seinen_namen_schreibt(los):
    d = bis(los(), "name")
    klick(d, "weiter", feld="Kepler")
    d.warte(1)
    d.take_sentence("Hebler, hörst du mich?", False)
    d.warte()
    assert schritt(d) == "anrede" and "«Hebler»" in " ".join(d.voice.said) and datei(d)["ohr"]["name_klingt"] == "hebler"
    assert lies()["ohr"]["weckwoerter"].variants == {"hebler"} and "«Hebler»" in " ".join(d.voice.said)
    d.take_sentence("Hebler, zurück", False)  # und beim nächsten Ruf ist er sicher: Der alte geht nicht mehr
    assert schritt(d) == "name" and not lies()["ohr"]["weckwoerter"].is_new
    from morph.language.understanding import without_wake_word
    assert without_wake_word("Hebler, öffne Word", lies()["ohr"]["weckwoerter"]) == "öffne Word"


def test_bleibt_der_alte_name_geht_es_weiter(los):
    d = bis(los(), "name")
    d.take_sentence("Bleib bei Morph", True)
    d.warte()
    assert schritt(d) == "anrede" and datei(d)["ohr"]["name"] == ""


def test_ohne_ruf_geht_es_trotzdem_weiter(los):
    d = bis(los(), "name")
    klick(d, "wahl", "Atlas")
    d.warte(25)
    assert "Auf Morph höre ich auch noch" in d.voice.said[-1] and schritt(d) == "name"
    klick(d, "weiter")
    assert schritt(d) == "anrede" and list(d.config["ohr"]["weckwoerter"]) == ["atlas", "morph", "dirigent"]


@pytest.mark.parametrize("satz, soll", [
    ("Tobias", ("Tobias", "")), ("Ich heisse Anna Maria.", ("Anna Maria", "")), ("Alex, und du", ("Alex", "du")), ("Alex, per du", ("Alex", "du")), ("Du", ("", "du")), ("Sag du zu mir", ("", "du")), ("Lieber Sie", ("", "sie")),
    ("Ich bin die Lea und du kannst mich duzen", ("Lea", "du")), ("My name is Sam", ("Sam", "")), ("I'm Will", ("Will", "")), ("Such mir einen Flug nach Oslo", ("", "")), ("Nenn dich Nova", ("", "")), ("Frau Meier, Sie bitte", ("Frau Meier", "sie"))])
def test_anrede_verstehen(satz, soll):
    assert introduction.parse_address(satz) == soll


# -- Ohne Mikrofon, ohne Ton, ohne Geduld --------------------------------------------------------------------------------------------------------------------
def test_die_taste_kommt_nie(los):
    d = bis(los(), "hallo")
    d.warte(25)
    assert "noch nicht gesehen" in d.voice.said[-1] and d.bilder[-1]["stand"] == "problem"
    n = len(d.voice.said)
    d.warte(60)
    assert len(d.voice.said) == n  # einmal genügt


def test_nur_stille_vom_mikrofon(los):
    d = bis(los(), "hallo")
    d.key[0] = True
    d.warte(1)
    assert d.bilder[-1]["stand"] == "hoert"
    d.key[0] = False
    d._hint("Taste 2.0 s gehalten, aber das Mikrofon lieferte nur Stille (Spitze 0.0001). ...")
    assert "vom Mikrofon «Headset» kommt nur Stille" in d.voice.said[-1]
    d.take_sentence("Hallo Morph", True)  # und dann doch
    d.warte()
    assert schritt(d) == "name"


def test_ton_aber_keine_worte(los):
    d = bis(los(), "hallo")
    d.key[0] = True
    d.warte(1)
    d.key[0] = False
    d.warte(8)
    assert "aber keine Worte" in d.voice.said[-1] and d.introduction.key_was_unclear() is True


def test_ohne_taste_gehoert_zaehlt_erst_beim_zweiten_mal(los):
    d = bis(los(), "hallo")
    d.take_sentence("Morph, hallo", False)
    assert schritt(d) == "hallo" and "noch einmal die rechte Umschalttaste" in d.voice.said[-1]
    d.take_sentence("Hast du das Spiel gestern gesehen", False)  # im Zimmer wird geredet: Das ist keine Taste
    d.warte()
    assert schritt(d) == "hallo"
    d.take_sentence("Hallo Morph", True)
    d.warte()
    assert schritt(d) == "name"


def test_eine_andere_taste(los):
    d = bis(los(), "hallo")
    klick(d, "taste")
    d.gehalten = "f8"
    d.warte(3)
    assert d.talk_key.name == "f8" and datei(d)["tasten"]["sprechen"] == "f8" and "F8" in d.voice.said[-1]
    d.gehalten = "f9"  # klemmt schon, bevor er sucht
    klick(d, "taste")
    d.warte(4)
    assert d.talk_key.name == "f8"
    d.gehalten = ""
    klick(d, "taste")
    d.gehalten = "pause"  # die gehört dem Stopp
    d.warte(20)
    assert d.talk_key.name == "f8" and "wie bisher: die F8-Taste" in d.voice.said[-1]


@pytest.mark.parametrize("grund, wort", [("kein_mikrofon", "kein Mikrofon"), ("gesperrt", "Windows lässt mich nicht ans Mikrofon")])
def test_ohne_mikrofon_sagt_er_woran_es_liegt_und_es_geht_mit_der_maus(los, grund, wort):
    d = los()
    assert d.introduction.no_microphone(grund)
    assert wort in d.voice.said[-1] and d.bilder[-1]["stand"] == "problem" and d.bilder[-1]["grund"] == grund and d.bilder[-1]["hoert"] is False
    klick(d, "weiter")
    assert "Klicken Sie einen Namen an" in d.voice.said[-1]  # sagen könnte er ihn nicht
    klick(d, "wahl", "Nova")  # rufen geht nicht: gleich weiter
    d.warte()
    assert schritt(d) == "anrede" and d.wake_name() == "Nova"
    d.introduction.ready()  # eben angesteckt
    klick(d, "weiter")
    assert schritt(d) == "hallo" and d.voice.said[-1].startswith("Jetzt kann ich hören. Halten Sie")


def test_waehrend_die_erkennung_laedt_kommt_die_taste_spaeter(los):
    d = los(starten=False)
    ohr, d.ear = d.ear, None
    d.introduction.start()
    assert "ich bin Morph. Hören kann ich in ein paar Minuten" in d.voice.said[-1]
    d.warte(60)
    assert schritt(d) == "hallo" and len(d.voice.said) == 1  # er wartet, bis jemand klickt
    d.key[0] = True
    d.warte(0.5)
    assert d.bilder[-1]["taste"] and d.bilder[-1]["stand"] == "wartet"  # die Taste in der Seite leuchtet schon
    d.key[0] = False
    klick(d, "weiter")
    d.ear = ohr
    d.introduction.ready()
    klick(d, "weiter")
    assert schritt(d) == "hallo" and bild(d)["rest"] == 5 and bild(d)["wieder"]  # jetzt hört er: zuerst die Taste, und die Zeit läuft nicht rückwärts
    d.take_sentence("Hallo Morph", True)
    d.warte()
    assert schritt(d) == "anrede"


def test_hoert_er_erst_ganz_am_schluss_kommt_die_taste_und_dann_ist_es_fertig(los):
    d = los(starten=False)
    ohr, d.ear = d.ear, None
    d.introduction.start()
    bis(d, "nie")
    d.ear = ohr
    d.introduction.ready()
    klick(d, "weiter")
    assert schritt(d) == "hallo" and bild(d)["rest"] == 0
    d.take_sentence("Hallo Morph", True)
    d.warte()
    assert schritt(d) == "" and "Das war alles" in d.voice.said[-1]


def test_wird_das_ohr_beim_gruss_fertig_kommt_gleich_die_taste(los):
    d = los(starten=False)
    ohr, d.ear = d.ear, None
    d.introduction.start()
    d.ear = ohr
    d.introduction.ready()
    assert schritt(d) == "hallo" and d.voice.said[-1].startswith("Halten Sie die rechte") and bild(d)["hoert"]  # ohne nochmals zu grüssen


def test_stumm_zaehlt_er_in_der_blase(los):
    d = los()
    d.voice.muted = True
    d.voice.say = lambda t, show=None, voice="": None
    bis(d, "anhalten")
    d.warte(9)
    assert "Eins, zwei, drei, vier." in blasen(d) and "Neunzehn" not in blasen(d)


def test_zaehlt_er_bis_zum_schluss_fragt_er_nochmals(los):
    d = bis(los(), "anhalten")
    d.warte(20)
    assert "niemand hielt mich an" in d.voice.said[-1] and d.bilder[-1]["phase"] == "nicht"
    d.take_sentence("Nochmal", True)
    d.warte(3)
    assert d.voice.said.count("Eins, zwei, drei, vier.") == 2


# -- Wen er anspricht --------------------------------------------------------------------------------------------------------------------------------------
def test_wer_neu_ist_bekommt_es_gleich_beim_ersten_start(los, tmp_path):
    neu = los(starten=False)
    (tmp_path / "protokoll-2026-12.jsonl").write_text('{"zeit": "x", "ereignis": "fehler_mikrofon"}\n')  # ein erster Versuch, der scheiterte
    assert neu.introduction.at_startup() and schritt(neu) == "hallo"


def test_wer_ihn_kennt_wird_genau_einmal_gefragt(los, tmp_path):
    (tmp_path / "protokoll-2026-12.jsonl").write_text('{"zeit": "x", "ereignis": "satz", "taste": true}\n')
    d = los(starten=False)
    assert not d.introduction.at_startup() and schritt(d) == ""
    d.introduction.offer_when_ready()
    assert "Neu: Sie können mir einen Namen geben" in d.voice.said[-1] and len(d.voice.said) == 1 and schritt(d) == "" and not d.bilder
    d.take_sentence("Nein", True)
    assert schritt(d) == ""
    zweiter = los(starten=False)
    zweiter.introduction.offer_when_ready()
    assert not zweiter.introduction.at_startup() and zweiter.voice.said == []


def test_wer_ja_sagt_faengt_an(los, tmp_path):
    (tmp_path / "protokoll-2026-12.jsonl").write_text('{"zeit": "x", "ereignis": "satz", "taste": true}\n')
    d = los(starten=False)
    d.introduction.offer_when_ready()
    d.take_sentence("Ja", True)
    assert schritt(d) == "hallo"


def test_im_videomodus_wartet_das_angebot(los, tmp_path):
    (tmp_path / "protokoll-2026-12.jsonl").write_text('{"zeit": "x", "ereignis": "satz", "taste": true}\n')
    d = los(starten=False)
    d.voice.muted = True
    d.introduction.offer_when_ready()
    assert d.voice.said == [] and not d.introduction._read()


# -- Was eine Oberfläche bekommt -----------------------------------------------------------------------------------------------------------------------------
def test_jeder_schritt_gibt_ein_ganzes_bild(los):
    for sprache in ("de", "en"):
        d = los(sprache, starten=False)
        d.missing_connection = "api"
        d.introduction.start()
        gaenge = []
        for i, name in enumerate(introduction.STEPS):
            bis(d, name)
            [b] = d.introduction.page_messages()
            assert set(b["werte"]) == {"name", "nutzer", "anrede", "sprache", "buehne.aussehen", "buehne.skin", "aurora.look", "tasten.sprechen", "gehirn.vorausdenken"} and all(w is not None for w in b["werte"].values())
            assert set(b) == {"art", "werte", "schritt", "schritte", "rest", "erster", "gang", "phase", "stand", "grund", "satz", "gehoert", "taste", "hoert", "haltung", "wahl", "wert", "wie", "mehr", "bilder", "wieder"}
            assert b["art"] == "einrichten" and b["schritt"] == name and b["schritte"] == list(introduction.STEPS) and b["rest"] == 8 - i and b["erster"] == (i == 0) and json.loads(json.dumps(b)) == b
            assert len(d.introduction.text) <= 210, name  # zum Hören, nicht zum Lesen
            assert "{" not in d.introduction.text and "kennen." not in json.dumps(b) and b["satz"] == ""  # seine Frage stellt die Seite mit ihren eigenen Worten
            gaenge.append(b["gang"])
        assert gaenge == sorted(set(gaenge))
        klick(d, "spaeter")
        d.missing_connection = None


def test_das_reden_dauert_unter_neunzig_sekunden(los):
    """Rund 14 Zeichen je Sekunde: So bleibt mit dem, was der Nutzer tut, alles unter drei Minuten."""
    d, T = los(), texts.T
    for name in introduction.STEPS[1:]:
        if name != "denken":
            bis(d, name)
    dazu = (T("kennen.hallo.gut"), T("kennen.name.rufen", name="Nova"), T("kennen.name.da"), T("kennen.anrede.du_sie", name="Alex"), T("kennen.stimme.so"), T("kennen.aussehen.so"), T("kennen.auftrag.gut"), T("kennen.anhalten.gut"),
            T("kennen.nie.nein"), T("kennen.fertig", ich="Nova", taste="die rechte Umschalttaste"), *T("kennen.anhalten.zahlen").split("|")[:2])
    geredet = sum(len(t) for t in dict.fromkeys(d.voice.said)) + sum(map(len, dazu))
    assert geredet / 14 < 90, geredet / 14


def test_die_leitung_schickt_nur_mit_app(los, capsys, monkeypatch):
    d = los(starten=False)
    k = d._introduction = introduction.Introduction(d, uses_thread=False)
    monkeypatch.delenv(app_link.TOKEN_VARIABLE, raising=False)
    monkeypatch.setenv("DIRIGENT_APP_PID", "123")  # eine App, die noch die alte ist
    k.start()
    assert "[app]" not in capsys.readouterr().out
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    klick(d, "weiter")
    assert app_link.flush()
    nachrichten = [app_link.parse_message(z) for z in capsys.readouterr().out.splitlines() if z.startswith("[app] ")]
    assert nachrichten[-1][0] == "einrichten" and nachrichten[-1][1]["laeuft"] is True and [(n["art"], n["schritt"]) for n in nachrichten[-1][1]["nachrichten"]] == [("einrichten", "name")]


# -- Stimme und Seite laufen nie auseinander ---------------------------------------------------------------------------------------------------------------------
def test_ein_klick_von_eben_zaehlt_nicht(los):
    """Er sagte "Weiter" und klickte im selben Augenblick: Das darf nicht zwei Schritte weit gehen, und die Seite bekommt den Stand nochmals."""
    d = bis(los(), "anrede")
    gang = d.introduction.revision
    d.take_sentence("Weiter", True)
    n = len(d.bilder)
    klick(d, "weiter", gang=gang)
    assert schritt(d) == "stimme" and len(d.bilder) == n + 1
    klick(d, "wahl", "du", gang=gang)
    assert not naming.says_du(d.config.values)
    assert d.introduction.from_app({"art": "schritt", "von": "anrede", "nach": "stimme"}) and schritt(d) == "stimme"
    klick(d, "zurueck")
    assert schritt(d) == "anrede" and d.introduction.revision > gang
    klick(d, "weiter", gang=gang)  # derselbe Schritt, aber von damals
    assert schritt(d) == "anrede"


def test_ein_doppelklick_auf_einen_namen_laesst_das_rufen_nicht_aus(los):
    d = bis(los(), "name")
    gang = d.introduction.revision
    klick(d, "wahl", "Nova", gang=gang)
    klick(d, "wahl", "Nova", gang=gang)
    d.warte()
    assert schritt(d) == "name" and bild(d)["phase"] == "rufen"


def test_schnelles_klicken_und_zurueck(los):
    """So schnell, wie es geht, hin und her: Am Schluss stehen Stimme und Seite beim selben Schritt."""
    d = los()
    for tat in ("weiter",) * 6 + ("zurueck",) * 4 + ("weiter", "zurueck") * 3 + ("weiter",) * 3:
        klick(d, tat)
    assert d.bilder[-1]["schritt"] == schritt(d) == "auftrag" and d.introduction.text == d.voice.said[-1] and "erster Auftrag" in d.voice.said[-1]
    assert d.bilder[-1]["gang"] == d.introduction.revision


def test_das_fenster_geht_zu_und_es_geht_mit_der_stimme_weiter(los):
    d = bis(los(), "name")
    k = d.introduction
    klick(d, "da")
    assert k.page_messages()
    klick(d, "fort")
    assert k.page_messages() == []  # ist er im selben Fenster bei den Einstellungen, soll ihn nichts zurückholen
    d.warte(2)
    assert schritt(d) == "name" and d.voice.said[-1].startswith("Dann reden wir einfach so weiter. Wie soll ich heissen?")
    n = len(d.voice.said)
    d.take_sentence("Bleib so", False)  # ohne Taste, er hört nach der Frage zu
    d.warte()
    assert schritt(d) == "anrede" and k.page_messages() == [] and not any("Dann reden wir" in t for t in d.voice.said[n:])
    klick(d, "da", gang=1)  # wieder offen, die Seite weiss noch nichts vom neuen Stand
    assert k.page_messages()[-1]["schritt"] == "anrede"


def test_wer_das_fenster_schliesst_und_schweigt_hat_ruhe(los):
    d = bis(los(), "name")
    klick(d, "da")
    klick(d, "fort")
    d.warte(3)
    n = len(d.voice.said)
    d.warte(70)
    assert schritt(d) == "" and len(d.voice.said) == n and "spaeter" in d.introduction._read()  # ohne ein weiteres Wort


def test_neu_geladen_ist_nicht_geschlossen(los):
    """Beim Laden steht die Seite einen Augenblick auf "start", bevor sie den Schritt wieder zeigt."""
    d = bis(los(), "name")
    k, n = d.introduction, len(d.voice.said)
    for tat in ("da", "fort", "da"):
        klick(d, tat)
    d.warte(4)
    assert k.page_messages()[-1]["schritt"] == "name" and len(d.voice.said) == n


def test_die_seite_laedt_nie(los):
    d = los()

    def kaputt(b):
        raise OSError("kein Fenster")
    d.introduction.report = kaputt
    d.take_sentence("Hallo", True)
    d.warte()
    d.take_sentence("Bleib so", False)
    d.warte()
    assert schritt(d) == "anrede" and any(z["ereignis"] == "fehler_kennenlernen" for z in d.log.lines)


def test_ohne_fenster_und_ohne_mikrofon_ist_schluss(los):
    d = los()
    d.introduction.no_microphone("kein_mikrofon")
    klick(d, "da")
    klick(d, "fort")
    d.warte(3)
    assert schritt(d) == "" and "ein andermal" in d.voice.said[-1]


def test_waehrend_er_laedt_schweigt_er_ohne_fenster_und_fragt_danach(los):
    d = los(starten=False)
    ohr, d.ear = d.ear, None
    d.introduction.start()
    klick(d, "weiter")
    klick(d, "fort")
    n = len(d.voice.said)
    d.warte(120)
    assert schritt(d) == "name" and len(d.voice.said) == n
    d.ear = ohr
    d.introduction.ready()
    assert "Sagen Sie einen Namen" in d.voice.said[-1]


def test_nach_dem_schluss_erfaehrt_die_seite_dass_es_vorbei_ist(los):
    d = los()
    klick(d, "spaeter")
    k = d.introduction
    assert k.page_messages() == [{"art": "einrichten", "schritt": ""}]
    d._introduction.clock = (lambda alt: lambda: alt() + 4)(k.clock)
    assert k.page_messages() == []  # später geht sie auf, wo sie will
    assert k.from_app({"art": "tu", "was": "auftrag", "text": "Öffne Word"}) is False and k.from_app({"art": "setze", "id": "mund.tempo", "wert": 1}) is False


def test_einrichten_im_menue_beginnt_oder_zeigt_das_fenster_wieder(los):
    d = los(starten=False)
    app_link.take(d, app_link.format_message("kennenlernen", {"tat": "neu"}))
    assert schritt(d) == "hallo"
    bis(d, "anrede")
    klick(d, "fort")
    app_link.take(d, app_link.format_message("kennenlernen", {"tat": "neu"}))
    assert schritt(d) == "anrede" and d.introduction.page_messages()[-1]["schritt"] == "anrede"  # nicht wieder von vorn


# -- Womit soll ich denken? ------------------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def ohne(los, monkeypatch):
    """Ein Hauptprogramm, das ohne Verbindung zu Claude startete. d.tresor: was im Tresor liegt."""
    def neu(starten=True, **kw):
        d = los(starten=False, **kw)
        d.tresor, d.client, d.missing_connection, d.umgeschaltet = {}, None, "api", []
        replace_in_main(monkeypatch, "build_client", lambda k: d.claude if d.tresor.get("anthropic") else None)
        replace_in_main(monkeypatch, "read_key", lambda name: d.tresor.get(name))

        def umschalten(target):
            d.umgeschaltet.append(target)
            d.way = d.config["gehirn"]["weg"] = target
            configuration.save_value(configuration.ROOT / "einstellungen.toml", "gehirn", "weg", target)
        d.switch_way = umschalten
        if starten:
            d.introduction.start()
        return d
    return neu


@pytest.mark.parametrize("satz, weg", [("Mit meinem Claude-Abo", "abo"), ("Claude Code", "abo"), ("Ganz auf diesem PC", "lokal"), ("Lokal", "lokal")])
def test_womit_er_denkt_mit_der_stimme(ohne, monkeypatch, satz, weg):
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: ["claude"])
    d = bis(ohne(), "denken")
    assert "Womit soll ich denken?" in d.voice.said[-1] and bild(d)["rest"] == 3
    d.take_sentence(satz, True)
    d.warte(1)
    assert d.umgeschaltet == [weg] and d.missing_connection is None and datei(d)["gehirn"]["weg"] == weg and "Gefunden. Ob es antwortet" in " ".join(d.voice.said) and "Verbunden" not in " ".join(d.voice.said)
    assert schritt(d) == "auftrag" and len(wahl(d)) == 3 and not d.claude.auftraege
    klick(d, "zurueck")
    assert schritt(d) == "aussehen"  # verbunden: keine Frage mehr


# -- Verbunden heisst: Er hat geantwortet. Und wohin die Bilder gehen, steht da, bevor das erste geht --------------------------------------------------------------------
ABGEMELDET = "Claude Code ist nicht angemeldet. Im Terminal claude starten und /login wählen."  # so endet der Auftrag (subscription_brain.py)


@pytest.fixture
def claude_code(ohne, monkeypatch):
    """Ein Claude Code, das sich als abgemeldet meldet, bis d.angemeldet gilt. "claude --version" geht immer. neu(missing_connection): None, wenn es schon beim Start gefunden wurde."""
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: ["claude"])
    monkeypatch.setattr("morph.app.installation.claude_starts", lambda befehl: True)

    def neu(ohne_weg="api"):
        d = ohne(starten=False)
        d.angemeldet, d.verworfen, d.missing_connection = False, [], ohne_weg
        if ohne_weg is None:
            d.way = d.config["gehirn"]["weg"] = "abo"

        def an_hirn(text, marking=None):
            d.claude.auftraege.append(text)
            return hirnmodul.TaskResult("fertig", "Das Sonnensystem steht da.", 2) if d.angemeldet else hirnmodul.TaskResult("fehler", ABGEMELDET, 0)
        monkeypatch.setattr(d, "_to_brain", an_hirn, raising=False)
        d.ways = {"abo": N(discard=lambda: d.verworfen.append(1), close=lambda: None)}
        return d
    return neu


def test_verbunden_sagt_er_erst_nach_der_ersten_antwort(claude_code):
    """Vorher: "Verbunden. Jetzt kann ich auch Schwieriges." gleich nach claude --version, und der erste Auftrag scheiterte."""
    d = claude_code()
    d.introduction.start()
    klick(bis(d, "denken"), "wahl", "abo")
    d.warte(1)
    assert schritt(d) == "auftrag" and "Verbunden" not in " ".join(d.voice.said)
    d.take_sentence("Zeichne mir das Sonnensystem", True)
    fertig(d)
    d.warte(3)
    b = bild(d)  # zurück zu der Frage, mit dem, was fehlt
    assert schritt(d) == "denken" and b["stand"] == "problem" and "nicht angemeldet" in b["satz"] and "claude, anmelden" in b["mehr"] and d.verworfen and "Verbunden" not in " ".join(d.voice.said)
    d.angemeldet = True
    klick(d, "wahl", "abo")
    d.warte(1)
    assert schritt(d) == "auftrag" and len(wahl(d)) == 3
    d.take_sentence("Zeichne mir das Sonnensystem", True)
    fertig(d)
    d.warte(3)
    assert any(t.startswith("Verbunden, die erste Antwort ist da.") for t in d.voice.said) and schritt(d) == "anhalten" and d.introduction._read()["verbunden"]


@pytest.mark.parametrize("ohne_weg", ["api", None])
def test_was_ohne_claude_ging_beweist_noch_nichts(claude_code, ohne_weg):
    """Vorher: "Öffne den Rechner" lief ohne Claude, danach hiess es "So geht es mit allem", und dass die Anmeldung fehlt, zeigte sich erst nach dem Kennenlernen."""
    d = claude_code(ohne_weg=ohne_weg)
    d.introduction.start()
    if ohne_weg:
        klick(bis(d, "denken"), "wahl", "abo")
        d.warte(1)
    bis(d, "auftrag")
    d.take_sentence("Öffne den Rechner", True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "auftrag" and not d.claude.auftraege and "wofür ich denken muss" in d.voice.said[-1] and bild(d)["satz"] == d.voice.said[-1]
    d.take_sentence("Zeichne mir das Sonnensystem", True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "denken" and "nicht angemeldet" in bild(d)["satz"] and not any("mit allem" in t for t in d.voice.said)
    d.angemeldet = True
    klick(d, "wahl", "abo")
    d.warte(1)
    d.take_sentence("Zeichne mir das Sonnensystem", True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "anhalten" and any("die erste Antwort ist da. So geht es mit allem" in t for t in d.voice.said)


def test_er_bittet_nur_einmal_darum_und_verspricht_dann_nichts(claude_code):
    d = claude_code(ohne_weg=None)
    d.introduction.start()
    bis(d, "auftrag")
    for satz in ("Öffne den Rechner", "Wie viel Uhr ist es?"):
        assert schritt(d) == "auftrag"
        d.take_sentence(satz, True)
        fertig(d)
        d.warte(3)
    assert schritt(d) == "anhalten" and not d.claude.auftraege and any("zeigt sich beim ersten Auftrag, der es braucht" in t for t in d.voice.said) and not any("mit allem" in t for t in d.voice.said)


def test_wer_laengst_mit_ihm_arbeitet_wird_um_nichts_gebeten(claude_code):
    d = claude_code(ohne_weg=None)
    d.introduction._save(verbunden="2026-01-01")
    d.introduction.start()
    bis(d, "auftrag")
    d.take_sentence("Öffne den Rechner", True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "anhalten" and any(t.startswith("So geht es mit allem") for t in d.voice.said)


@pytest.mark.parametrize("sprache", ["de", "en"])
def test_das_beispiel_das_er_selbst_nennt_braucht_claude(claude_code, sprache):
    from morph.language.understanding import understand
    d = claude_code(ohne_weg=None)
    d.config["ohr"]["sprache"] = sprache
    texts.set_language(sprache)
    d.introduction.start()
    erstes = bild(bis(d, "auftrag"))["wahl"][0]["name"]
    assert f"«{erstes}»" in d.voice.said[-1] and understand(erstes).kind == "frei"
    d.take_sentence(erstes, True)
    fertig(d)
    assert d.claude.auftraege == [erstes]


def test_war_claude_code_schon_da_kommt_die_frage_erst_wenn_es_nicht_antwortet(claude_code):
    d = claude_code(ohne_weg=None)
    d.introduction.start()
    assert "denken" not in bild(d)["schritte"]
    klick(bis(d, "auftrag"), "wahl", "1")
    warte_bis(lambda: d.claude.auftraege and not d.is_busy())
    d.warte(3)
    assert schritt(d) == "denken" and "nicht angemeldet" in bild(d)["satz"]
    d.take_sentence("Überspringen", True)
    assert schritt(d) == "auftrag" and d.voice.said[-1].startswith("Gut, das holen wir nach.") and len(wahl(d)) == 2  # nur, was ohne Claude geht


def test_nach_dem_kennenlernen_fuehrt_die_erste_absage_auch_dorthin(claude_code):
    d = claude_code(ohne_weg=None)
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    assert schritt(d) == "denken" and bild(d)["schritte"] == ["denken"] and bild(d)["stand"] == "problem"
    d.angemeldet = True
    klick(d, "wahl", "abo")
    d.warte(1)
    assert schritt(d) == ""
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    d.angemeldet = False  # wer schon mit ihm arbeitet, dem genügt der Satz: Kein Fenster geht auf
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    assert schritt(d) == "" and d._signed_out


@pytest.mark.parametrize("satz, gilt", [(ABGEMELDET, True), ("Claude Code ist mit diesem Konto nicht angemeldet: Please run /login", True), ("Das Abo-Kontingent ist gerade aufgebraucht.", False),
                                         ("Im Fenster steht, dass Tim nicht angemeldet ist.", False)])
def test_woran_er_eine_fehlende_anmeldung_erkennt(satz, gilt):
    from morph.app import installation
    assert installation.is_signed_out({}, satz) is gilt and not installation.is_signed_out({"gehirn": {"konto": configuration.SECOND_ACCOUNT}}, satz)


@pytest.mark.parametrize("sprache, wort", [("de", "gehen Bilder Ihres Bildschirms an Anthropic"), ("en", "pictures of your screen go to Anthropic")])
def test_vor_dem_ersten_auftrag_sagt_er_wohin_die_bilder_gehen(los, sprache, wort):
    d = los(sprache=sprache, starten=False)
    d.way = "abo"
    d.introduction.start()
    assert not any("Anthropic" in t for t in bis(d, "aussehen").voice.said)
    klick(d, "weiter")
    assert schritt(d) == "auftrag" and wort in d.voice.said[-1] and bild(d)["bilder"] == "frueh" and bild(d)["werte"]["gehirn.vorausdenken"] is True
    n = len(d.voice.said)
    klick(d, "nochmals")
    assert not any("Anthropic" in t for t in d.voice.said[n:])  # einmal genügt
    d.way = "api"
    assert bild(d)["bilder"] == "ja"  # mit Guthaben geht keines hinaus, bevor er ausgeredet hat: Dann gibt es dort nichts zu schalten
    d.way = "lokal"
    assert bild(d)["bilder"] == ""


def test_beim_kennenlernen_geht_kein_bild_voraus(los):
    """Mit Claude Code ging das erste Bild sonst schon bei "Hallo, hörst du mich?" hinaus, und nirgends stand es."""
    d = los(starten=False)
    d.way, d.ways = "abo", {"abo": N(can_think_ahead=lambda: True, discard=lambda: None, close=lambda: None)}
    assert d.can_think_ahead()
    d.introduction.start()
    assert not d.can_think_ahead() and not d.think_ahead()
    bis(d, "auftrag")
    assert d.can_think_ahead()
    klick(d, "spaeter")
    assert d.can_think_ahead()


def test_ein_schluessel_kommt_hier_nie_vorbei(ohne, capsys, monkeypatch):
    """Er sagt der Seite nur, dass es mit Guthaben gehen soll. Eingegeben wird der Schlüssel im Dialog der App, und er merkt es daran, dass er im Tresor liegt."""
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    d = bis(ohne(), "denken")
    klick(d, "wahl", "api")
    gang = d.introduction.revision
    assert bild(d)["phase"] == "schluessel" and bild(d)["satz"].startswith("Den Schlüssel fügen Sie in dem kleinen Fenster ein")
    klick(d, "wahl", "api")
    assert d.introduction.revision > gang  # nochmals geklickt: Der Dialog geht nochmals auf (einrichten.js frag)
    klick(d, "fort")
    capsys.readouterr()
    d.take_sentence("Mit Guthaben", True)  # gesagt, und das Fenster ist zu: Für den Dialog braucht es die App
    assert app_link.flush() and ("einstellungen", {}) in [app_link.parse_message(z) for z in capsys.readouterr().out.splitlines()] and d.introduction.page_messages()
    d.warte(5)
    assert schritt(d) == "denken" and d.missing_connection
    d.tresor["anthropic"] = "x"
    d.warte(4)
    assert schritt(d) == "auftrag" and d.missing_connection is None and d.way == "api"


def test_fehlt_claude_code_sagt_er_was_fehlt(ohne, monkeypatch):
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: None)
    d = bis(ohne(), "denken")
    klick(d, "wahl", "abo")
    b = bild(d)
    assert schritt(d) == "denken" and b["stand"] == "problem" and "Claude Code" in b["satz"] and b["satz"] == d.voice.said[-1] and b["mehr"].startswith("Windows-Taste, powershell tippen, Enter. In diesem Fenster:\nirm https://claude.ai/install") and "2 wählen" not in b["mehr"] and b["phase"] == "" and d.missing_connection
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: ["claude"])  # inzwischen installiert
    monkeypatch.setattr("morph.app.installation.claude_starts", lambda befehl: False)
    klick(d, "wahl", "abo")
    assert "startet aber nicht" in d.voice.said[-1] and "warum" in bild(d)["mehr"]
    monkeypatch.setattr("morph.app.installation.ollama_status", lambda modell, url="": "modell")
    klick(d, "wahl", "lokal")
    assert "Ollama" in d.voice.said[-1] and bild(d)["mehr"] == "Windows-Taste, powershell tippen, Enter. In diesem Fenster:\nollama pull qwen2.5vl:3b"
    monkeypatch.setattr("morph.app.installation.claude_starts", lambda befehl: True)
    klick(d, "wahl", "abo")
    d.warte(1)
    assert schritt(d) == "auftrag"


def test_uebersprungen_geht_nur_einfaches_und_schwieriges_fragt_wieder(ohne):
    d = bis(ohne(), "denken")
    d.take_sentence("Überspringen", True)
    assert schritt(d) == "auftrag" and d.voice.said[-1].startswith("Gut, das holen wir nach.") and [w["name"] for w in bild(d)["wahl"]] == ["Öffne den Rechner", "Wie viel Uhr ist es?"]
    d.take_sentence("Wie viel Uhr ist es?", True)
    fertig(d)
    d.warte(1.5)
    assert bild(d)["stand"] == "gut" and bild(d)["satz"].startswith("So geht alles Einfache.") and not any("mit allem" in t for t in d.voice.said)
    klick(d, "zurueck")
    klick(d, "weiter")
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    assert schritt(d) == "denken" and not d.claude.auftraege and d.voice.said[-1].startswith("Dafür muss ich denken können") and "Womit soll ich denken?" in d.voice.said[-1]


def test_vor_der_frage_danach_bleibt_er_beim_schritt(ohne):
    d = bis(ohne(), "name")
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    d.warte(3)
    assert schritt(d) == "name" and d.voice.said[-1].startswith("Dafür muss ich denken können") and "Wie soll ich heissen?" in d.voice.said[-1] and not d.claude.auftraege


def test_anderswo_eingerichtet_gilt_sofort(ohne):
    """Im Fenster unter Einstellungen, während das Kennenlernen beim Namen ist oder gar nicht läuft: Er weigerte sich sonst weiter."""
    d = bis(ohne(), "aussehen")
    d.tresor["anthropic"] = "x"
    klick(d, "weiter")
    assert schritt(d) == "auftrag" and d.missing_connection is None and d.client is not None
    klick(d, "spaeter")
    d.missing_connection = "api"
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.missing_connection is None and schritt(d) == ""


def test_nach_spaeter_waehrend_er_laedt_beginnt_es_nachher_richtig(los):
    d = los(starten=False)
    ohr, d.ear = d.ear, None
    d.introduction.start()
    klick(d, "spaeter")
    d.ear = ohr
    d.introduction.offer_when_ready()
    d.take_sentence("Richte dich neu ein", True)
    assert schritt(d) == "hallo" and "Halten Sie die rechte" in d.voice.said[-1]


def test_wer_ihn_kennt_wird_nur_nach_der_verbindung_gefragt(ohne, tmp_path, monkeypatch):
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: ["claude"])
    (tmp_path / "kennenlernen.json").write_text('{"fertig": "2026-12-01"}')
    d = ohne(starten=False)
    assert d.introduction.at_startup() and schritt(d) == "denken" and bild(d)["rest"] == 0 and bild(d)["erster"]
    klick(d, "wahl", "abo")
    d.warte(1)
    assert schritt(d) == "" and "Das war alles" not in d.voice.said[-1] and d.introduction._read() == {"fertig": "2026-12-01"}
    assert not d.introduction.at_startup()


def test_aus_der_app_startet_er_auch_ohne_verbindung(monkeypatch):
    k = configuration.Config({"gehirn": {"weg": "api"}, "ohr": {"sprache": "de"}})
    replace_in_main(monkeypatch, "say", lambda t: None)
    monkeypatch.delenv(app_link.TOKEN_VARIABLE, raising=False)
    assert haupt.setup_before_start(k, may_ask=False, key_reader=lambda n: None) == 12
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    assert haupt.setup_before_start(k, may_ask=False, key_reader=lambda n: None) == 0 and k.missing_connection == "api"


# -- Stimmen, Anhalten, die Karte zum Üben ------------------------------------------------------------------------------------------------------------------------------
def test_mit_nur_einer_stimme_entfaellt_die_frage(los, monkeypatch):
    d = los()
    monkeypatch.setattr(voices, "available", lambda mund, sp: STIMMEN[:1])
    bis(d, "anrede")
    klick(d, "weiter")
    assert schritt(d) == "aussehen" and "stimme" not in bild(d)["schritte"]
    klick(d, "zurueck")
    assert schritt(d) == "anrede"


@pytest.mark.parametrize("satz, folgt", [("Nein", "aussehen"), ("Passt", "aussehen"), ("Bleib so", "aussehen"), ("Ja", "stimme"), ("Lass mich die anderen hören", "stimme"), ("Die andere", "stimme")])
def test_oder_lieber_anders(los, satz, folgt):
    d = bis(los(), "stimme")
    n = len(d.voice.said)
    d.take_sentence(satz, True)
    assert schritt(d) == folgt and (len(d.voice.said) - n == 3) == (folgt == "stimme") and not d.claude.auftraege


def test_zweimal_esc_haelt_auch_zwischen_zwei_zahlen_an(los):
    """Zwischen den Zahlen schweigt die Stimme kurz, und mit ausgeschalteter Stimme zählt er nur in der Blase: Dort tat zweimal Esc nichts."""
    d = bis(los(), "anhalten")
    d.warte(3)
    assert d.introduction.counting and d._is_practising_to_stop() and not d.voice.speaking.is_set()
    d.stop_key("esc")
    assert bild(d)["wie"] == "esc" and not d._is_practising_to_stop() and d._stopped_how == "sag"
    klick(d, "zurueck"), klick(d, "weiter")
    d.warte(3)
    d.stop_key()  # der Knopf an der Figur
    assert bild(d)["wie"] == "knopf"


def test_ohne_stimme_bleibt_jeder_satz_lange_genug_stehen(los):
    d = los()
    d.voice.is_on = False
    d.take_sentence("Hallo", True)
    d.warte(1)
    assert schritt(d) == "hallo"
    d.warte(5)
    assert schritt(d) == "name"


def test_die_uebungskarte_sieht_aus_wie_die_echte(los):
    from morph.overlay.controls import buttons_of
    from morph.common.texts import T
    d = bis(los(), "nie")
    d.warte(2)
    warte_bis(lambda: [p for p in d.stage.post if p["art"] == "karte"])
    karte = [p for p in d.stage.post if p["art"] == "karte"][-1]
    klick(d, "nein")
    warte_bis(lambda: not d.approval_card.open)
    threading.Thread(target=lambda: d.approval_card.ask(T("aktion.abschicken"), "outlook.exe · Neue Nachricht", "Hallo", easy=True), daemon=True).start()
    warte_bis(lambda: len([p for p in d.stage.post if p["art"] == "karte"]) == 2)
    echte = [p for p in d.stage.post if p["art"] == "karte"][-1]
    assert {k: v for k, v in karte.items() if k not in ("ziel", "inhalt")} == {k: v for k, v in echte.items() if k not in ("ziel", "inhalt")}
    assert buttons_of(karte) == {"ja": "Senden", "nein": "Nein"} and karte["ziel"] == "Nur zur Übung"
    d.stop.set()


def test_verfaellt_die_uebungskarte_lobt_er_niemanden(los):
    d = bis(los(), "nie")
    d.approval_card.wait_s = 0.1
    d.warte(2)
    warte_bis(lambda: bild(d)["phase"] == "" and not d.approval_card.open)
    d.warte(3)
    assert schritt(d) == "nie" and bild(d)["stand"] == "wartet" and not any("Genau" in t for t in d.voice.said)
    klick(d, "weiter")
    assert schritt(d) == "" and "Das war alles" in d.voice.said[-1]


def test_weg_vom_letzten_schritt_ist_keine_antwort_auf_die_karte(los):
    d = bis(los(), "nie")
    d.warte(2)
    warte_bis(lambda: d.approval_card.open)
    klick(d, "zurueck")
    warte_bis(lambda: not d.approval_card.open)
    time.sleep(0.05)
    assert schritt(d) == "anhalten" and not any("Nichts ging hinaus" in t for t in d.voice.said)


def test_ein_auftrag_der_nicht_ging_ist_kein_erfolg(los):
    d = bis(los(), "auftrag")
    d.take_sentence("Schreib eine Mail an Tim", True)
    fertig(d)
    d.everyday.last_outcome = "fehler"
    d.warte(3)
    assert schritt(d) == "auftrag" and d.bilder[-1]["stand"] == "problem" and "noch nicht" in d.voice.said[-1]
    d.take_sentence("Öffne Spotify", True)
    d.introduction.stopped()
    assert bild(d)["phase"] == ""  # angehalten: Er darf gleich etwas anderes versuchen


def test_das_alte_fenster_benutzt_niemand_mehr():
    for p in (configuration.ROOT / "morph").rglob("*.py"):
        assert "kennenfenster" not in p.read_text(encoding="utf-8"), p.name


def test_ein_fehler_in_einem_schritt_haelt_ihn_nicht_fest(los, monkeypatch):
    d = bis(los(), "name")
    monkeypatch.setattr(introduction, "TICK_S", 0.0)
    rufe = []

    def takt():
        rufe.append(1)
        if len(rufe) > 2:
            d.introduction.step = ""
        raise RuntimeError("kaputt")
    d.introduction.tick = takt
    d.introduction._loop(d.introduction._run_number)
    assert len(rufe) == 3


# -- Der Start -----------------------------------------------------------------------------------------------------------------------------------------------
def test_gesperrtes_mikrofon_beendet_ihn_beim_kennenlernen_nicht(los, monkeypatch):
    d, versuche = bis(los(), "hallo"), []

    def start():
        versuche.append(1)
        if len(versuche) < 3:
            raise OSError("Invalid device")
    d.ear.start = start
    monkeypatch.setattr(audio_inputs, "connected_inputs", lambda: (("Headset",), "Headset"))
    monkeypatch.setattr(audio_inputs, "read_anew", lambda: None)
    monkeypatch.setattr(haupt.time, "sleep", lambda s: None)
    d._wait_for_microphone()
    assert len(versuche) == 3 and sum("Windows lässt mich nicht" in t for t in d.voice.said) == 1


def test_ton_neu_einlesen_nie_waehrend_er_redet(los, monkeypatch):
    """PortAudio neu beginnen, während es spielt, reisst unter Windows das ganze Programm mit."""
    d, wann = los(), []
    d.voice.sounding.set()
    monkeypatch.setattr(audio_inputs, "read_anew", lambda: wann.append(d.voice.sounding.is_set()))
    schlaf = []
    monkeypatch.setattr(haupt.time, "sleep", lambda s: (schlaf.append(s), len(schlaf) == 3 and d.voice.sounding.clear()))
    d._reload_audio()
    assert wann == [False] and len(schlaf) == 3


class Leitung:
    """Die Standardeingabe: Zeilen kommen, wann der Test sie schickt."""
    def __init__(self): self.q = queue.Queue()
    def schick(self, tat, wert=None, **mehr): self.q.put(app_link.format_message("kennenlernen", {"tat": tat} | ({} if wert is None else {"wert": wert}) | mehr) + "\n")
    def __iter__(self): return iter(self.q.get, None)


def test_der_erste_start_mit_fenster_waehrend_das_modell_laedt(los, monkeypatch):
    """los() von Anfang bis zum ersten Satz: Er stellt sich sofort vor, die Klicks kommen über die Leitung, und erst danach ist das Ohr da und die Taste dran."""
    d, rein, geladen, gesagt = los(starten=False), Leitung(), threading.Event(), []
    d.introduction._uses_thread, d.introduction.clock = True, time.monotonic
    monkeypatch.setattr(introduction, "TICK_S", 0.01)
    monkeypatch.setattr(introduction, "QUIET_S", 0.05)
    monkeypatch.setattr(haupt.sys, "stdin", rein)
    replace_in_main(monkeypatch, "say", gesagt.append)
    monkeypatch.setattr(audio_inputs, "connected_inputs", lambda: (("Headset",), "Headset"))
    monkeypatch.setattr(audio_inputs.InputWatch, "start", lambda self: None)
    monkeypatch.setattr(ohrmodul, "load_recogniser", lambda *a, **kw: (geladen.wait(10), (None, "small auf dem Prozessor"))[1])
    monkeypatch.setattr(ohrmodul.Ear, "start", lambda self: None)
    monkeypatch.setattr(ohrmodul.Ear, "device_name", lambda self: "Headset")
    monkeypatch.setattr(voices, "after_start", lambda d: None)
    d.ear, d.report_screen, d.watch_keys, d._video_hint, d.voice.shown_name = None, lambda: None, lambda: None, lambda: None, lambda: "Windows"
    d._chat = N(start_service=lambda: None, stop=lambda: None, takes=lambda *a: False, needs_cards=lambda: False, task_from_chat=False)
    d.can_think_ahead = lambda: False
    threading.Thread(target=d.run, daemon=True).start()
    warte_bis(lambda: schritt(d) == "hallo" and any("Hören kann ich in ein paar Minuten" in t for t in d.voice.said))
    rein.schick("weiter")
    warte_bis(lambda: schritt(d) == "name")  # die Taste kommt später, er sagt warum
    rein.schick("wahl", "Nova")
    warte_bis(lambda: schritt(d) == "anrede")  # rufen kann man ihn noch nicht
    geladen.set()
    warte_bis(lambda: any(str(z).startswith("Bereit.") for z in gesagt))
    assert "Bereit." not in d.voice.said  # er redet schon, da stört es nur
    rein.schick("wahl", "du", feld="Alex")
    warte_bis(lambda: schritt(d) == "hallo")
    d.ear.sentences.put(("Hallo Nova", True, 0.3))
    warte_bis(lambda: schritt(d) == "stimme")
    assert naming.user_name(d.config.values) == "Alex" and d.wake_name() == "Nova" and any("Halte die rechte" in t for t in d.voice.said)
    rein.schick("spaeter")
    warte_bis(lambda: schritt(d) == "")


def test_die_einstellung_von_windows_geht_nicht_auf(los, monkeypatch):
    import os
    d = los()
    d.introduction.no_microphone("gesperrt")

    def kaputt(ziel):
        raise OSError(1155, "Keine Anwendung zugeordnet")
    monkeypatch.setattr(os, "startfile", kaputt, raising=False)
    klick(d, "einstellung")
    assert schritt(d) == "hallo" and any(z["ereignis"] == "fehler_kennenlernen" for z in d.log.lines)
