"""Stimmen hören, wählen, laden, und was eine lokale Stimme besser vorliest (voices.py, voice.py). Ton, Netz und Windows sind nachgemacht, alles andere echt."""
import io
import sys
import threading
import time
import types
import urllib.error
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
np = pytest.importorskip("numpy")
from morph.app import installation  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.audio import voice, voices  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.audio.voices import CATALOGUE, VoiceInfo, choice_in, for_the_ear  # noqa: E402
from test_alltag import bau, blasen, fertig  # noqa: E402,F401
from test_stimme import Ausgabe, warte  # noqa: E402

THORSTEN, KERSTIN, MUNTER = CATALOGUE["de"]
BRITE, LINDA = CATALOGUE["en"]


# -- Nachgemacht: Windows, Piper, Netz ---------------------------------------------------------------------------------------------------------
class Marke:
    def __init__(self, wie, sprache, wer): self.how, self.werte = wie, {"Language": sprache, "Gender": wer}
    def GetDescription(self): return self.how
    def GetAttribute(self, was): return self.werte[was]


HEDDA, DAVID = Marke("Microsoft Hedda Desktop - German", "407", "Female"), Marke("Microsoft David Desktop - English (United States)", "409", "Male")
ZIRA = Marke("Microsoft Zira Desktop - English (United States)", "409", "Female")
KATJA, STEFAN = Marke("Microsoft Katja - German (Germany)", "407", "Female"), Marke("Microsoft Stefan - German (Germany)", "407", "Male")
MARK = Marke("Microsoft Mark - English (United States)", "409", "Male")


@pytest.fixture
def fenster(monkeypatch):
    """SAPI: alt sind die Stimmen, die jedes Programm sieht, neu die am zweiten Ort. gesprochen: (Stimme, Text, Rate)."""
    w = N(old=[HEDDA], neu=[KATJA, STEFAN, MARK], gesprochen=[], stumm=set(), gebaut=[])

    class SpVoice:
        Voice, Rate = None, 0
        def GetVoices(self): return w.old
        def WaitUntilDone(self, ms): return True
        def Speak(self, text, wie):
            if self.Voice in w.stumm:
                raise OSError("spricht nur mit Windows selbst")
            w.gesprochen.append((self.Voice.how if self.Voice else "", text, self.Rate))

    class Ort:
        def SetId(self, wo, neu): assert wo == voices.NEWER and neu is False
        def EnumerateTokens(self): return w.neu

    def baue(name):
        w.gebaut.append(name)
        return SpVoice() if name == "SAPI.SpVoice" else Ort()
    com = types.ModuleType("comtypes")
    com.client = types.ModuleType("comtypes.client")
    com.client.CreateObject, com.CoInitialize = baue, lambda: None
    monkeypatch.setitem(sys.modules, "comtypes", com)
    monkeypatch.setitem(sys.modules, "comtypes.client", com.client)
    return w


@pytest.fixture
def piper(monkeypatch):
    """piper-tts zum Nachbauen: merkt sich, welches Modell was mit welchen Angaben sprach."""
    p = N(gesprochen=[], geladen=[])

    class PiperVoice:
        def __init__(self, name): self.name, self.config = name, N(length_scale=1.0)

        @classmethod
        def load(cls, pfad):
            p.geladen.append(Path(pfad).stem)
            return cls(Path(pfad).stem)

        def synthesize_wav(self, text, w, syn_config=None):
            p.gesprochen.append((self.name, text, vars(syn_config) if syn_config else {}))
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(1000), w.writeframes(b"\1\0" * 60)
    modul = types.ModuleType("piper")
    modul.PiperVoice, modul.SynthesisConfig = PiperVoice, lambda **kw: N(**kw)
    modul.__spec__ = types.SimpleNamespace(name="piper")
    monkeypatch.setitem(sys.modules, "piper", modul)
    monkeypatch.setattr(voices, "has_piper", lambda: True)
    return p


def leg_hin(ordner, *welche):
    ordner.mkdir(exist_ok=True)
    for s in welche:
        name = s.short_id if isinstance(s, VoiceInfo) else s
        (ordner / f"{name}.onnx").write_bytes(b"x")
        (ordner / f"{name}.onnx.json").write_text('{"speaker_id_map": {"neutral": 4, "amused": 0}}' if "emotional" in name else "{}")


@pytest.fixture
def mit(bau, fenster, piper, tmp_path, monkeypatch):  # noqa: F811
    """Das Hauptprogramm mit dem echten Mund."""
    monkeypatch.setattr(installation, "read_key", lambda name: None)

    def neu(*da, schluessel=None):
        d = bau()
        monkeypatch.setitem(sys.modules, "sounddevice", d_ton := Ausgabe())
        leg_hin(tmp_path / "piper", *(da or (THORSTEN,)))
        d.voice = voice.Voice("de-DE-Chirp3-HD-Algenib", schluessel, N(has_room_for=lambda n: True, book=lambda n: None), piper_model=tmp_path / "piper" / f"{THORSTEN.short_id}.onnx", language=texts.current_language)
        d.voice.on_speaking, d.voice.on_muted, d.ausgabe = d._speaking_changed, d._show_when_mute, d_ton
        d.tools.voice = d.approval_card.voice = d.voice
        voices.connect(d.voice, d.config)
        return d
    return neu


def still(d):
    fertig(d)
    assert warte(lambda: not d.voice.speaking.is_set(), 8)
    time.sleep(0.02)
    return d


def sag(d, *saetze, taste=True):
    for s in saetze:
        d.take_sentence(s, taste)
        still(d)
    return d


def einstellung(name):
    return configuration.read(configuration.ROOT)["mund"].get(name)


# -- Warum er nach Computer klang -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, gehoert", [
    ("Die Strasse ist gross, und Spass macht es auch zu Fuss.", "Die Straße ist groß, und Spaß macht es auch zu Fuß."),
    ("Regelmässig grössere Massnahmen, in hohem Mass, gemäss Massstab.", "Regelmäßig größere Maßnahmen, in hohem Maß, gemäß Maßstab."),
    ("Die Masse muss massiv sein, dass Busse, Kasse und Fluss passen.", "Die Masse muss massiv sein, dass Busse, Kasse und Fluss passen."),
    ("Ein Kongress mit Fussel und Strass am Kleid, Adresse und Passwort.", "Ein Kongress mit Fussel und Strass am Kleid, Adresse und Passwort."),
    ("Das sind z.B. 5.6 Sekunden, d.h. rund 1'000 Bilder.", "Das sind zum Beispiel 5,6 Sekunden, das heisst rund 1000 Bilder."),
    ("Am 22.12. um 17.30 Uhr, Kapitel 3.2 und Version 1.9.", "Am 22.12. um 17.30 Uhr, Kapitel 3.2 und Version 1.9."),
    ("Er ist da – endlich (nach einer Stunde).", "Er ist da, endlich, nach einer Stunde."),
    ("Die Seiten 3–5 usw. Danach kommt mehr.", "Die Seiten 3 bis 5 und so weiter. Danach kommt mehr."),
    ("Die Punkte: - erstens Licht", "Die Punkte: erstens Licht"), ("5 - 3 = 2", "5 - 3 = 2"), ("Der Commit ist da.", "Der Kommitt ist da.")])
def test_was_die_deutsche_stimme_bekommt(satz, gehoert):
    assert for_the_ear(satz, "de") == gehoert
    assert voice.spoken_pieces(satz)[0][1] == satz.strip() or len(voice.spoken_pieces(satz)) > 1  # die Blase zeigt ihn, wie er ist


@pytest.mark.parametrize("satz, gehoert", [("That is e.g. 5.6 seconds (no sound).", "That is for example 5.6 seconds, no sound."), ("No. That is wrong, Mr. Smith.", "No. That is wrong, Mister Smith."),
                                           ("The mass of the bus is gross.", "The mass of the bus is gross.")])
def test_was_die_englische_stimme_bekommt(satz, gehoert):
    assert for_the_ear(satz, "en") == gehoert


def test_eine_liste_ist_kein_einziger_satz():
    assert [h for h, _ in voice.spoken_pieces("Es braucht drei Dinge:\n- erstens das Licht der Sonne\n- zweitens eine grosse Linse\n- drittens Geduld und Zeit")][1:] == [
        "- zweitens eine grosse Linse.", "- drittens Geduld und Zeit"]
    assert voice.spoken_pieces("Ein Umbruch mitten\nim Satz bleibt einer.") == [("Ein Umbruch mitten im Satz bleibt einer.",) * 2]
    assert for_the_ear("- zweitens eine Linse.", "de") == "zweitens eine Linse."


def test_zwei_saetze_in_einem_stueck_bekommen_eine_pause(piper):
    stimme = sys.modules["piper"].PiperVoice("x")
    ton, rate = voices.piper_sound(stimme, "Ja. Das mache ich gleich.")
    assert [t for _, t, _ in piper.gesprochen] == ["Ja.", "Das mache ich gleich."] and len(ton) == 120 + int(rate * voices.PAUSE_S)
    voices.piper_sound(stimme, "Am 22. Dezember kommt Doktor Meier.")
    assert piper.gesprochen[-1][1] == "Am 22. Dezember kommt Doktor Meier."  # kein Satzende


def mund_fuer(fenster, sprache):
    m = object.__new__(voice.Voice)
    m.language = lambda: sprache
    return m


def test_englisch_liest_nicht_mehr_die_deutsche_stimme(fenster):
    """Vorher suchte er nur unter den alten Stimmen: Fehlte dort Englisch, las Hedda den englischen Satz vor."""
    m = mund_fuer(fenster, "en")
    assert m._load_sapi().Voice is None  # so war es: nur die Standardstimme
    assert m._load_sapi(True).Voice is MARK
    fenster.old = [HEDDA, ZIRA, DAVID]
    assert m._load_sapi(True).Voice is DAVID  # ein Mann wie Thorsten, nicht plötzlich eine Frau
    m.chosen = lambda sp: "piper:de_DE-kerstin-low" if sp == "de" else ""
    assert m._load_sapi(True).Voice is ZIRA


def test_eine_natuerliche_stimme_geht_vor(fenster):
    fenster.old = [HEDDA, jenny := Marke("Microsoft Conrad Online (Natural) - German (Germany)", "407", "Male")]
    assert mund_fuer(fenster, "de")._load_sapi(True).Voice is jenny and voices.windows_voices("de")[0].name == "Conrad (Windows)"


def test_spricht_eine_neuere_nicht_spricht_die_alte(fenster, capsys):
    m = mund_fuer(fenster, "de")
    m.on_level, m.on_speaking, m.sounding, m._round, m._per_thread = lambda w: None, lambda an: None, threading.Event(), 0, threading.local()
    m.chosen = lambda sp: "windows:Katja"
    fenster.stumm = {KATJA}
    m._windows("Guten Tag zusammen.", 0)
    m._windows("Und nochmals guten Tag.", 0)
    assert [wie for wie, *_ in fenster.gesprochen] == [HEDDA.how] * 2 and capsys.readouterr().out.count("spricht nur mit Windows") == 1


def test_eine_halbe_datei_gilt_nie_als_geladen(tmp_path, monkeypatch):
    """Vorher blieb nach einem Abbruch eine zu kurze Datei liegen, die Piper nie laden konnte: ab dann für immer die Windows-Stimme."""
    antworten = netz(monkeypatch, kurz=True)
    with pytest.raises(OSError):
        voice.download_piper(KERSTIN.short_id, tmp_path, lambda s: None)
    assert not list(tmp_path.glob("*.json")) and not list(tmp_path.glob("*.onnx")) and len(antworten) == 1


def netz(monkeypatch, kurz=False, fehlt=(), aus=False):
    geholt = []

    class Antwort(io.BytesIO):
        headers = {"Content-Length": "9"}

    def urlopen(url, timeout=0):
        geholt.append(url)
        if aus:
            raise urllib.error.URLError("kein Netz")
        if any(f in url for f in fehlt):
            raise urllib.error.HTTPError(url, 404, "weg", {}, None)
        return Antwort(b"123456789"[:5 if kurz else 9])
    monkeypatch.setattr(voice.urllib.request, "urlopen", urlopen)
    return geholt


def test_was_es_in_der_alten_ablage_nicht_gibt_kommt_aus_der_neuen(tmp_path, monkeypatch):
    geholt = netz(monkeypatch, fehlt=["/v1.0.0/"])
    ziel = voice.download_piper(BRITE.short_id, tmp_path, lambda s: None)
    assert ziel.read_bytes() == b"123456789" and geholt[-1] == f"{voice.PIPER_NEWER}/en/en_GB/northern_english_male/medium/{BRITE.short_id}.onnx"


# -- Hören und wählen, vom Satz bis zum Ton ---------------------------------------------------------------------------------------------------------
def test_hoeren_und_die_zweite_nehmen(mit, piper, fenster):
    d = sag(mit(THORSTEN, KERSTIN), "Lass mich andere Stimmen hören")
    proben = [(n, t) for n, t, _ in piper.gesprochen if "erkläre" in t]
    assert [n for n, _ in proben] == [THORSTEN.short_id, KERSTIN.short_id]
    assert "Stimme 1 von 2: Thorsten, wie jetzt" in blasen(d) and "Stimme 2 von 2: Kerstin" in blasen(d) and "1 Thorsten, wie jetzt, 2 Kerstin" in blasen(d)
    assert "uv run morph schluessel google" in blasen(d) and "Thorsten munter (Mann), 77 MB" in blasen(d)
    assert not d.claude.auftraege and time.monotonic() < d.everyday.question_until  # jetzt hört er zu
    d.take_sentence("Die zweite", False)  # ohne Taste und ohne Weckwort: Er hat ja eben gefragt
    still(d)
    assert einstellung("stimme_de") == KERSTIN.identifier and not d.claude.auftraege
    assert piper.gesprochen[-1][:2] == (KERSTIN.short_id, "Gut, ab jetzt klinge ich so.")
    d.reply("Und so bleibt es auch.")
    still(d)
    assert piper.gesprochen[-1][0] == KERSTIN.short_id and d.voice.shown_name() == f"Piper {KERSTIN.short_id}"
    assert set(Path(p).stem for p in d.voice._piper_models) == {KERSTIN.short_id}  # was nur zur Probe geladen war, ist weg


def test_derselbe_satz_mit_jeder_stimme(mit, piper):
    sag(mit(THORSTEN, KERSTIN, MUNTER), "Welche Stimmen hast du?")
    proben = {n: t for n, t, _ in piper.gesprochen if "erkläre" in t}
    assert len(proben) == 3 and len({t for t in proben.values()}) == 1  # "Stimme eins." davor ist ein eigener Satz, danach überall dasselbe
    assert next(mehr for n, _, mehr in piper.gesprochen if n == MUNTER.short_id)["speaker_id"] == 0  # die muntere der acht Stimmungen


@pytest.mark.parametrize("satz", ["Bleib bei deiner", "Nein danke", "Die erste"])
def test_bei_seiner_bleiben(mit, piper, satz):
    d = sag(mit(THORSTEN, KERSTIN), "Lass mich andere Stimmen hören", satz)
    assert not einstellung("stimme_de") and piper.gesprochen[-1][0] == THORSTEN.short_id and not d.claude.auftraege and not voices.choice_of(d).voices


def test_gerede_im_zimmer_ist_weder_wahl_noch_auftrag(mit):
    d = sag(mit(THORSTEN, KERSTIN), "Lass mich andere Stimmen hören")
    for s in ("Hast du die Wäsche schon gemacht?", "Ja, die liegt auf dem zweiten Stuhl"):
        d.take_sentence(s, False)
    still(d)
    assert not d.claude.auftraege and not einstellung("stimme_de")
    d.take_sentence("Nimm Kerstin", False)
    still(d)
    assert einstellung("stimme_de") == KERSTIN.identifier


def test_nach_einem_anderen_auftrag_meint_die_zweite_etwas_anderes(mit):
    d = sag(mit(THORSTEN, KERSTIN), "Lass mich andere Stimmen hören", "Öffne die Datei von gestern", "Nimm die zweite")
    assert d.claude.auftraege == ["Öffne die Datei von gestern", "Nimm die zweite"] and not einstellung("stimme_de")


def test_stopp_beendet_auch_die_wahl(mit):
    d = mit(THORSTEN, KERSTIN)
    d.take_sentence("Lass mich andere Stimmen hören", True)
    sag(d, "Stopp", "Nimm die zweite")
    assert d.claude.auftraege == ["Nimm die zweite"] and not einstellung("stimme_de")


def test_mitten_in_der_probe_meint_die_da_was_gerade_klingt(mit, piper, monkeypatch):
    d = mit(THORSTEN, KERSTIN, MUNTER)
    monkeypatch.setattr(d.ausgabe, "sleep", lambda ms: time.sleep(0.15))
    d.take_sentence("Lass mich andere Stimmen hören", True)
    assert warte(lambda: "Stimme 2 von 3" in blasen(d))
    sag(d, "Die da")
    assert einstellung("stimme_de") == KERSTIN.identifier and "Stimme 3 von 3" not in blasen(d)


def test_nochmals_und_zu_hohe_nummer(mit, piper):
    d = sag(mit(THORSTEN, KERSTIN), "Lass mich andere Stimmen hören")
    n = len(piper.gesprochen)
    sag(d, "Die zweite nochmals")
    assert [x[0] for x in piper.gesprochen[n:]].count(KERSTIN.short_id) == 2 and not einstellung("stimme_de")  # "Stimme zwei." und der Satz
    sag(d, "Ja")  # welche, hat er damit nicht gesagt
    assert not d.claude.auftraege and voices.choice_of(d).voices
    sag(d, "Die vierte")
    assert "Es waren nur 2." in " ".join(t for _, t, _ in piper.gesprochen) and voices.choice_of(d).voices
    sag(d, "Die zweite")
    assert einstellung("stimme_de") == KERSTIN.identifier


def test_waehrend_er_arbeitet_kommt_es_danach(mit, piper):
    d = mit(THORSTEN, KERSTIN)
    d.claude.warte = warten = threading.Event()
    d.take_sentence("Such mir die Folien", True)
    assert warte(lambda: d.claude.auftraege)
    d.take_sentence("Lass mich andere Stimmen hören", True)
    assert not any("erkläre" in t for _, t, _ in piper.gesprochen)
    warten.set()
    still(d)
    assert warte(lambda: any("erkläre" in t for _, t, _ in piper.gesprochen)) and len(d.claude.auftraege) == 1


def test_nur_windows_da_dann_hoechstens_eine_davon_dazu(mit, fenster):
    d = mit(THORSTEN)
    fenster.old, fenster.neu = [HEDDA], [KATJA, STEFAN]
    da = voices.available(d.voice, "de")
    assert [s.identifier for s in da] == [THORSTEN.identifier, "windows:Hedda Desktop", "windows:Katja", "windows:Stefan"]
    assert [s.identifier for s in voices.to_play(da)] == [THORSTEN.identifier, "windows:Hedda Desktop"]
    sag(d, "Zeig mir andere Stimmen", "Die zweite")
    assert fenster.gesprochen[-1][0] == HEDDA.how and einstellung("stimme_de") == "windows:Hedda Desktop" and d.voice.shown_name() == "Windows Hedda Desktop"


def test_je_sprache_eine(mit, piper):
    d = sag(mit(THORSTEN, KERSTIN, BRITE, LINDA), "Let me hear other voices")
    assert {n for n, t, _ in piper.gesprochen if "explain something" in t} == {BRITE.short_id, LINDA.short_id}
    sag(d, "Die zweite")
    assert einstellung("stimme_en") == LINDA.identifier and not einstellung("stimme_de")
    assert piper.gesprochen[-1][:2] == (LINDA.short_id, "All right, this is how I sound from now on.")
    d.reply("Auf Deutsch bleibt alles beim Alten.")
    still(d)
    assert piper.gesprochen[-1][0] == THORSTEN.short_id


def test_mit_schluessel_kommt_google_dazu(mit, monkeypatch):
    d, gefragt = mit(THORSTEN, schluessel="x"), []

    def chirp(text):
        gefragt.append((d.voice._chirp_name(), text))
        return np.zeros(20, np.int16), 1000
    monkeypatch.setattr(d.voice, "_chirp", chirp)
    assert d.voice.identifier() == "google:Algenib" and [s.identifier for s in voices.to_play(voices.available(d.voice, "de"))] == ["google:Algenib", "google:Kore", THORSTEN.identifier]
    sag(d, "Nimm eine Frauenstimme")
    assert einstellung("stimme_de") == "google:Kore" and gefragt[-1] == ("de-DE-Chirp3-HD-Kore", "Gut, ab jetzt klinge ich so.") and "schluessel google" not in blasen(d)
    with texts.in_language("en"):
        assert d.voice._chirp_name() == "en-US-Chirp3-HD-Algenib"  # nur auf Deutsch gewählt


def test_faellt_die_gewaehlte_aus_spricht_die_naechste(mit, piper):
    d = mit(THORSTEN)
    d.config["mund"]["stimme_de"] = KERSTIN.identifier  # gewählt, und die Datei ist weg
    d.reply("Ich bin trotzdem zu hören.")
    still(d)
    assert piper.gesprochen[-1][0] == THORSTEN.short_id


# -- Laden: erst nach einem Ja -------------------------------------------------------------------------------------------------------------------------
def test_frauenstimme_laedt_erst_nach_dem_ja(mit, piper, fenster, monkeypatch):
    fenster.old = fenster.neu = []
    geholt, d = netz(monkeypatch), sag(mit(THORSTEN), "Nimm eine Frauenstimme")
    assert not geholt and "Kerstin (Frau) laden, rund 63 MB" in blasen(d) and "Soll ich?" in blasen(d)
    sag(d, "Ja", taste=False)
    assert warte(lambda: einstellung("stimme_de") == KERSTIN.identifier, 5) and still(d)
    assert [u.rpartition("/")[2] for u in geholt] == [f"{KERSTIN.short_id}.onnx.json", f"{KERSTIN.short_id}.onnx"]
    assert piper.gesprochen[-1][:2] == (KERSTIN.short_id, "Gut, ab jetzt klinge ich so.") and not d.claude.auftraege


def test_nein_laedt_nichts(mit, fenster, monkeypatch):
    fenster.old = fenster.neu = []
    geholt, d = netz(monkeypatch), sag(mit(THORSTEN), "Nimm eine Frauenstimme", "Nein")
    assert not geholt and not einstellung("stimme_de") and not d.claude.auftraege


def test_eine_frau_von_windows_gilt_gleich_und_er_bietet_eine_bessere_an(mit, fenster, monkeypatch):
    geholt, d = netz(monkeypatch), sag(mit(THORSTEN), "Nimm eine Frauenstimme")
    assert einstellung("stimme_de") == "windows:Hedda Desktop" and "Kerstin (Frau) laden" in blasen(d) and not geholt


def test_nach_der_probe_lade_sie_und_dann_hoert_man_sie(mit, piper, monkeypatch):
    geholt, d = netz(monkeypatch), sag(mit(THORSTEN, KERSTIN), "Lass mich andere Stimmen hören")
    sag(d, "Lade sie")
    assert warte(lambda: "Stimme 3 von 3: Thorsten munter" in blasen(d), 5) and len(geholt) == 2 and still(d)
    assert blasen(d).count("schluessel google") == 1  # den Hinweis auf Google sagt er einmal


@pytest.mark.parametrize("wie, sagt", [({"aus": True}, "keine Verbindung"), ({"fehlt": ["huggingface"]}, "gibt es dort nicht mehr"), ({"kurz": True}, "keine Verbindung")])
def test_klappt_das_laden_nicht_sagt_er_es(mit, monkeypatch, wie, sagt):
    netz(monkeypatch, **wie)
    d = sag(mit(THORSTEN), "Lade die Stimme Kerstin")
    assert warte(lambda: sagt in blasen(d), 5) and still(d) and d.voice.shown_name() == f"Piper {THORSTEN.short_id}"
    monkeypatch.undo()


def test_ohne_piper_sagt_er_was_fehlt(mit, fenster, monkeypatch):
    monkeypatch.setattr(voices, "has_piper", lambda: False)
    fenster.old = fenster.neu = []
    assert "uv sync --extra piper" in blasen(sag(mit(THORSTEN), "Lade die Stimme Kerstin"))


def test_nur_eine_stimme_da(mit, fenster):
    fenster.neu = []
    d = sag(mit(THORSTEN), "Lass mich englische Stimmen hören")
    assert "nur eine Stimme" in blasen(d) and "Brite (Mann) und Linda (Frau) laden, rund 177 MB" in blasen(d) and d.everyday.offer[1] == "Lade die Stimme Brite und Linda"


# -- Tempo ------------------------------------------------------------------------------------------------------------------------------------------------
def test_langsamer_schneller_normal(mit, piper):
    d = sag(mit(), "Sprich langsamer")
    assert einstellung("tempo") == "0.87" and piper.gesprochen[-1] == (THORSTEN.short_id, "Gut, ich spreche langsamer.", {"length_scale": 1.149})
    sag(d, "Sprich schneller", "Kannst du noch etwas schneller reden?")
    assert einstellung("tempo") == "1.15" and piper.gesprochen[-1][2]["length_scale"] < 1
    sag(d, "Sprich in normalem Tempo")
    assert einstellung("tempo") == "1.0" and piper.gesprochen[-1][2] == {} and not d.claude.auftraege


def test_es_gibt_eine_grenze(mit):
    d = sag(mit(), *["Sprich viel langsamer"] * 4)
    assert float(einstellung("tempo")) == voices.SLOWEST and "Weiter geht es nicht" in blasen(d)


def test_schneller_allein_gilt_dem_auftrag(mit):
    d = mit()
    d.claude.warte = warten = threading.Event()
    d.take_sentence("Such mir die Folien", True)
    assert warte(lambda: d.claude.auftraege)
    d.take_sentence("Schneller!", True)
    assert d.in_a_hurry() and einstellung("tempo") == "1.0"
    d.take_sentence("Sprich langsamer", True)  # mitten in der Arbeit: gleich, und nur in der Blase
    assert einstellung("tempo") == "0.87" and "Gut, ich spreche langsamer." in blasen(d)
    warten.set()
    still(d)
    assert len(d.claude.auftraege) == 1


def test_was_schon_vorbereitet_war_kommt_im_neuen_tempo(mit, piper):
    d = mit()
    d.voice.prepare("Der nächste Schritt ist schon bereit.")
    assert warte(lambda: piper.gesprochen)
    d.config["mund"]["tempo"] = "1.3"
    d.voice.voice_changed()
    d.voice.say("Der nächste Schritt ist schon bereit.")
    still(d)
    assert [x[2] for x in piper.gesprochen] == [{}, {"length_scale": 0.769}]


@pytest.mark.parametrize("wert, tempo", [("1.0", 1.0), (1.2, 1.2), ("0,8", 0.8), ("schnell", 1.0), ("9", voices.FASTEST), (None, 1.0), ("", 1.0)])
def test_unsinn_in_den_einstellungen_schadet_nicht(wert, tempo):
    voices.connect(m := N(), {"mund": {"tempo": wert}})
    assert m.speed() == tempo and m.chosen("de") == ""


def test_windows_und_google_kennen_das_tempo(fenster, monkeypatch):
    assert [voices.windows_rate(t) for t in (0.65, 1.0, 1.15, 1.6)] == [-4, 0, 1, 4]
    import base64
    import json
    gefragt = []

    def urlopen(anfrage, timeout=0):
        gefragt.append(json.loads(anfrage.data)["audioConfig"])
        if "speakingRate" in gefragt[-1]:
            raise urllib.error.HTTPError("", 400, "kennt speakingRate nicht", {}, None)
        import wave
        with wave.open(puffer := io.BytesIO(), "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(1000), w.writeframes(b"\0\0" * 5)
        return io.BytesIO(json.dumps({"audioContent": base64.b64encode(puffer.getvalue()).decode()}).encode())
    monkeypatch.setattr(voice.urllib.request, "urlopen", urlopen)
    m = mund_fuer(fenster, "de")
    m.chirp_voice, m.google_key, m.counter, m.speed = "de-DE-Chirp3-HD-Algenib", "x", N(book=lambda n: None), lambda: 1.15
    assert m._chirp("Hallo.")[1] == 1000 and m._chirp("Hallo.")[1] == 1000
    assert ["speakingRate" in g for g in gefragt] == [True, False, False]  # einmal gefragt, dann nie wieder umsonst


# -- Nichts davon hält den ersten Satz auf ------------------------------------------------------------------------------------------------------------------
def test_der_gewoehnliche_satz_sucht_nichts(mit, fenster, monkeypatch):
    d = mit(THORSTEN, KERSTIN)
    monkeypatch.setattr(voices, "windows_voices", lambda sp: pytest.fail("sucht bei jedem Satz"))
    d.reply("Guten Abend zusammen.")
    still(d)
    assert fenster.gebaut == []
    d.voice._per_thread.language = "de"
    start = time.perf_counter()
    for _ in range(200):
        d.voice._ways()
        for_the_ear("Die grösste Strasse in Zürich ist z.B. 5.6 Kilometer lang (und laut).", "de")
    assert (time.perf_counter() - start) / 200 < 0.002


@pytest.mark.parametrize("frei_gb, geladen", [(20.0, True), (0.9, False)])
def test_beim_start_laedt_die_andere_sprache_im_hintergrund(mit, piper, monkeypatch, frei_gb, geladen):
    from morph.self_checks import memory_watch
    gemessen = []
    monkeypatch.setattr(memory_watch, "measure", lambda: gemessen.append(1) or memory_watch.Measured(ram_free=frei_gb, ram_total=32.0))
    d, protokoll = mit(THORSTEN, LINDA), []
    monkeypatch.setattr(d.log, "write", lambda ereignis, **mehr: protokoll.append({"ereignis": ereignis, **mehr}))
    voices.after_start(d, 0.3)
    assert not gemessen and not piper.geladen  # der Start selbst wartet auf nichts
    assert warte(lambda: gemessen) and any(z.get("ereignis") == "stimme" and z["en"] == f"Piper {LINDA.short_id}" for z in protokoll) and (warte(lambda: piper.geladen, 1) or not geladen) and piper.geladen == ([LINDA.short_id] if geladen else [])


# -- Einstieg: Taste, Hilfe, Claude -------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, stufe", [("Lass mich andere Stimmen hören", ""), ("Sprich langsamer", ""), ("Nimm eine Frauenstimme", ""), ("Welche Stimme hast du?", ""),
                                         ("Lade die Stimme Kerstin", "einstellung"), ("Stimme aus", "einstellung")])
def test_nur_laden_und_stumm_brauchen_die_taste(satz, stufe):
    assert understanding.only_with_key(understanding.understand(satz)) == stufe


def test_ueber_das_weckwort(mit):
    d = sag(mit(THORSTEN, KERSTIN), "Morph, lass mich andere Stimmen hören", "Morph, nimm die zweite", taste=False)
    assert einstellung("stimme_de") == KERSTIN.identifier


def test_stimme_aus_umschrieben_wirkt_wirklich(mit):
    """Claude sagte zu, das Programm tat nichts: _fest kannte die Art "stimme" nicht."""
    d = mit()
    assert d.run_fixed(understanding.understand("Stimme aus")) is True and d.voice.is_on is False


def test_bei_stummer_stimme_sagt_er_warum(mit):
    d = mit(THORSTEN, KERSTIN)
    d.voice.muted = True
    d.take_sentence("Lass mich andere Stimmen hören", True)
    assert "Meine Stimme ist gerade aus. Soll ich sie einschalten?" in blasen(d) and not voices.choice_of(d).voices and d.everyday.offer[1] == "Stimme an"


def test_welche_stimme_und_ein_unbekannter_name(mit):
    d = sag(mit(), "Welche Stimme hast du?", "Nimm die Stimme Barbara")
    assert "mit der Stimme Thorsten" in blasen(d) and "namens Barbara" in blasen(d) and not einstellung("stimme_de")


def test_zurueck_zur_ueblichen(mit):
    sag(mit(THORSTEN, KERSTIN), "Nimm die Stimme Kerstin", "Nimm wieder deine alte Stimme")
    assert einstellung("stimme_de") == ""


@pytest.mark.parametrize("satz, was", [
    ("Die zweite", ("nr", 2)), ("die 2.", ("nr", 2)), ("Ich nehme die dritte bitte", ("nr", 3)), ("Die zweite gefällt mir besser als die erste", ("nr", 2)), ("Die letzte", ("nr", 3)),
    ("The second one", ("nr", 2)), ("Nimm Katja", ("nr", 2)), ("Thorsten munter", ("nr", 3)), ("Die Frau", ("nr", 2)), ("Keep yours", ("bleib",)), ("Diese gefällt mir", ("diese",)),
    ("Bleib dran", None), ("Die zweite Seite", None), ("Öffne die zweite Mail", None), ("Nicht die zweite", None), ("Mach weiter", None), ("Ja", ("ja",)), ("", None)])
def test_antworten_nach_der_probe(satz, was):
    liste = [THORSTEN, VoiceInfo("windows:Katja", "Katja (Windows)", "w"), MUNTER]
    assert choice_in(understanding.norm(satz), liste, [KERSTIN], True) == was


def test_jede_vorgeschlagene_stimme_hat_eine_adresse():
    for s in (*CATALOGUE["de"], *CATALOGUE["en"]):
        sprache = "de" if s in CATALOGUE["de"] else "en"
        assert voice.piper_speaks(s.short_id, sprache) and voice.piper_address(s.short_id).endswith(s.short_id) and s.mb > 50 and s.gender
