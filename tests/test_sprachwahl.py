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
from dirigent import mund, ohr, sprachwahl, texte  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from test_alltag import antwort, bau, blasen, fertig, karten  # noqa: E402,F401
from test_stimme import stimme, warte  # noqa: E402


# -- Welche Sprache hat ein Satz? ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Open the settings and turn on Bluetooth", "Can you explain how a jet engine works?", "What can you do?", "Write an email to Sarah that I will be late",
                                  "Tell me what the word Rechnung means in this document", "Please commit the changes and push them", "Find the folder Übungen and open it", "What is this?"])
def test_ein_ganzer_englischer_satz_ist_englisch(satz):
    assert sprachwahl.klar(satz) == "en"


@pytest.mark.parametrize("satz", [
    "Mach einen Commit mit der Message update the readme", "Kannst du den Pull Request im GitHub Workspace öffnen und mergen", "Öffne Claude Code im neuen Tab und push den Commit",
    "Schreib in den Chat: please review the code and merge it when you are done", "Schreib «please review the code and merge it» in den Chat", "Spiel How I Met Your Mother",
    "Such auf YouTube nach The Office best moments of season one", "Klick auf Commit changes", "Was heisst the quick brown fox jumps over the lazy dog?"])
def test_ein_deutscher_satz_mit_englischen_woertern_bleibt_deutsch(satz):
    assert sprachwahl.fuer_satz(satz, "de") == "de"


@pytest.mark.parametrize("satz", ["Write a message: ich komme später, kannst du schon anfangen", "Search for Der Untergang and play it", "What does the word Rechnung mean?", "Click on Speichern unter"])
def test_ein_englischer_satz_mit_deutschen_woertern_bleibt_englisch(satz):
    assert sprachwahl.fuer_satz(satz, "en") == "en"


@pytest.mark.parametrize("satz", ["Okay", "Stopp", "Stop", "Open Spotify", "Commit changes", "Ja", "Yes, please", "Video mode on", "Go to sleep", "Open a new tab", "Show my notes", "Nimm Opus", "Weiter",
                                  "Commit and push", "Pull Request", "", "42 plus 7"])
@pytest.mark.parametrize("bisher", ["de", "en"])
def test_kurzes_wechselt_nie(satz, bisher):
    assert sprachwahl.fuer_satz(satz, bisher) == bisher


def test_kein_satz_des_programms_wird_verwechselt():
    """Über 500 Satzpaare, die es ohnehin gibt: Keiner darf für die andere Sprache gelten, und die langen erkennt er meistens."""
    lang = erkannt = 0
    for schluessel, (de, en) in texte.TEXTE.items():
        assert sprachwahl.klar(de) != "en", (schluessel, de)
        assert sprachwahl.klar(en) != "de", (schluessel, en)
        if len(de.split()) >= 8 and not schluessel.startswith("kon."):
            lang, erkannt = lang + 1, erkannt + (sprachwahl.klar(de) == "de") + (sprachwahl.klar(en) == "en")
    assert lang > 150 and erkannt > 1.5 * lang


@pytest.mark.parametrize("satz, sprache", [
    ("Antworte auf Englisch", "en"), ("Was ist eine Ableitung? Antworte bitte auf Englisch.", "en"), ("Erklär mir die Photosynthese auf Englisch", "en"), ("Fass mir die Mail auf Englisch zusammen", "en"),
    ("Sag mir auf Englisch, was hier steht", "en"), ("Explain this in German", "de"), ("Tell me in German what it says", "de"),
    # Das ist ein Text für jemand anderen oder eine Frage zum Wort: Geredet wird weiter wie bisher
    ("Schreib die Mail auf Englisch", None), ("Schreib Sarah auf Englisch, dass ich später komme", None), ("Antworte ihr auf Englisch", None), ("Antworte auf die Mail auf Englisch", None),
    ("Sag ihr auf Englisch, dass ich krank bin", None), ("Übersetze das auf Englisch", None), ("Wie sagt man Rechnung auf Englisch?", None), ("Write the email in German", None),
    ("Reply to her in German", None), ("Stell das Handy auf Englisch", None), ("Such das Buch auf Englisch", None), ("Sag dem Chat, er soll auf Englisch antworten", None)])
def test_sprich_und_schreib_sind_zweierlei(satz, sprache):
    assert sprachwahl.wunsch(satz) == sprache


# -- Was gerade gilt ---------------------------------------------------------------------------------------------------------------------
def test_satz_vor_auftrag_vor_einstellung():
    assert texte.sprache() == texte.grundsprache() == "de" and texte.gewaehlt() is None
    texte.fuer_auftrag("en")
    assert texte.sprache() == "en" and texte.grundsprache() == "de" and texte.T("erledigt") == "Done."
    gehoert = []
    with texte.in_sprache("de"):
        threading.Thread(target=lambda: gehoert.append(texte.sprache())).start()
        faden = threading.Thread(target=texte.mitnehmen(lambda: gehoert.append(texte.T("erledigt"))))
        faden.start()
        faden.join()
        assert texte.T("erledigt") == "Erledigt." and texte.T("kon.bereit_tippen").startswith("Bereit")
    assert sorted(gehoert) == ["Erledigt.", "en"]  # ein fremder Faden merkt nichts davon, ein mitgenommener schon
    texte.fuer_auftrag(None)
    assert texte.sprache() == "de"
    texte.auftrag_wechselt("en")
    assert texte.sprache() == "de"  # es läuft keiner


def test_die_konsole_bleibt_bei_der_einstellung():
    with texte.in_sprache("en"):
        assert texte.T("kon.beendet") == "Beendet." and texte.T("erledigt") == "Done."


# -- Durch den ganzen Weg: vom Satz bis zur Antwort ----------------------------------------------------------------------------------------
class Mund:
    """Merkt sich zu jedem Satz die Sprache, in der er gesprochen würde."""
    an, stumm = True, False
    def __init__(self): self.gesagt, self.spricht, self.toent = [], threading.Event(), threading.Event()
    def sage(self, text, zeige=None): self.gesagt.append((text, texte.sprache()))
    def still(self): self.spricht.clear()


def mit_mund(bau, sprache="de"):  # noqa: F811
    d = bau()
    texte.setze(sprache)
    d.k["ohr"]["sprache"] = sprache
    d.mund = d.werkzeuge.mund = d.freigabe.mund = Mund()
    d.werkzeuge.claude_spricht = d.claude_spricht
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
    d.satz("Where is the file that I downloaded this morning?", True)
    fertig(d)
    assert "Antwortsprache: Englisch" in d.prompts[0][1] and d.prompts[0][0] != "Language:"  # die Anweisung bleibt: Sonst wäre der Zwischenspeicher weg
    assert d.mund.gesagt == [("The file is in your downloads folder.", "en")] and texte.sprache() == "de"
    d.satz("Wo liegt die Datei, die ich gestern geladen habe?", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[1][1] and d.mund.gesagt[-1] == ("Die Datei liegt im Ordner Downloads.", "de")


def test_deutsch_mit_fachwoertern_bleibt_deutsch(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("Der Commit ist gepusht, der Tab bleibt offen.")]
    d.satz("Mach bitte einen Commit und push ihn dann auf GitHub", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[0][1] and [s for _, s in d.mund.gesagt] == ["de"]


def test_ein_deutscher_satz_bei_englischer_einstellung(bau):  # noqa: F811
    d = mit_mund(bau, "en")
    d.claude.antworten = [antwort("Das Fenster ist jetzt auf dem linken Bildschirm.")]
    d.satz("Kannst du das Fenster bitte auf den linken Bildschirm schieben, wo die Mail ist?", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[0][1] and d.prompts[0][0] == "Language:" and d.mund.gesagt[-1][1] == "de" and texte.sprache() == "en"


def test_die_karte_ist_in_der_sprache_des_auftrags(bau):  # noqa: F811
    d = mit_mund(bau)
    d.haende.lage_bei_ = Lage("chrome.exe", "Gmail", "Senden", "button")
    d.haende.lage_bei = lambda x, y: d.haende.lage_bei_
    d.claude.antworten = [at.antwort(at.ruf("left_click", True, coordinate=[10, 10])), antwort("I did not send it.")]
    d.satz("Please send the email that is open to my professor", True)
    assert warte(lambda: karten(d)), blasen(d)
    karte = karten(d)[0]
    d.freigabe_post.put(("no", True, 0.1))
    fertig(d)
    assert "Senden" in str(karte) and "Tap" in karte["hinweis"] and "tippen" not in karte["hinweis"]  # der Knopf heisst, wie er heisst
    assert {s for _, s in d.mund.gesagt} == {"en"}, d.mund.gesagt


def test_kurze_antwort_auf_seine_frage_bleibt_in_der_sprache(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("There are two files with that name. Which one do you want?"), antwort("OK, that one is open now."), antwort("Erledigt.")]
    d.satz("Can you open the file with the notes from the last lecture?", True)
    fertig(d)
    assert d.alltag.erwartet_antwort() or d.alltag._frage_kommt
    d.alltag.stimme_fertig()
    d.satz("The second", True)
    fertig(d)
    assert "Antwortsprache: Englisch" in d.prompts[1][1] and d.mund.gesagt[-1][1] == "en"
    d.alltag.frage_bis = 0.0  # die Frage ist vorbei: Kurzes gilt wieder in der Einstellung
    d.satz("Dark mode", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[2][1]


def test_feste_befehle_antworten_in_der_sprache_der_frage(bau):  # noqa: F811
    d = mit_mund(bau)
    d.satz("What can you do for me?", True)
    fertig(d)
    assert d.mund.gesagt[-1] == (texte.TEXTE["hilfe.alles"][1], "en")
    d.satz("Was kannst du alles?", True)
    assert d.mund.gesagt[-1] == (texte.TEXTE["hilfe.alles"][0], "de")
    d.satz("Fast mode on", True)  # kurz: die Einstellung
    assert d.mund.gesagt[-1][1] == "de"


def test_ausdruecklich_verlangt_geht_vor(bau):  # noqa: F811
    d = mit_mund(bau)
    d.satz("Erklär mir auf Englisch, was eine Ableitung ist", True)
    fertig(d)
    d.satz("Schreib Tim eine Mail auf Englisch, dass ich später komme", True)
    fertig(d)
    assert "Antwortsprache: Englisch" in d.prompts[0][1] and "Antwortsprache: Deutsch" in d.prompts[1][1]


def test_antwortet_claude_doch_englisch_liest_es_die_englische_stimme(bau):  # noqa: F811
    d = mit_mund(bau)
    d.claude.antworten = [antwort("The meeting has been moved to Thursday, and you can still join it online.")]
    d.satz("Übersetz mir den Absatz, den ich markiert habe", True)
    fertig(d)
    assert "Antwortsprache: Deutsch" in d.prompts[0][1] and d.mund.gesagt[-1][1] == "en" and texte.sprache() == "de"


def test_eine_antwort_wechselt_die_stimme_nicht_mittendrin(bau):  # noqa: F811
    d = mit_mund(bau)
    texte.fuer_auftrag("de")
    for satz in ("Auf Englisch schreiben Sie das so.", "Could you please send me the file before the end of the week?", "Das klingt höflich und nicht zu steif."):
        d._claude_sagt(satz)
    assert [s for _, s in d.mund.gesagt] == ["de", "de", "de"]


def test_waehrend_eines_auftrags_wechselt_ein_anderer_satz_nichts(bau):  # noqa: F811
    d = mit_mund(bau)
    ende = threading.Event()
    d.claude.warte = ende
    d.satz("Where is the file that I downloaded this morning?", True)
    assert warte(lambda: d.prompts)
    d.satz("Danach sollst du bitte noch das Fenster mit der Mail schliessen", True)
    assert texte.sprache() == "en"
    ende.set()
    fertig(d)
    assert ["Englisch" in p for _, p in d.prompts][:2] == [True, False]


def test_auf_englisch_umstellen_stellt_weiter_um(bau):  # noqa: F811
    d = mit_mund(bau)
    d.satz("Auf Englisch umstellen", True)
    fertig(d)
    assert texte.grundsprache() == "en" and d.mund.gesagt[-1] == ("From now on I speak English.", "en")


def test_markiertes_liest_die_stimme_seiner_sprache(bau):  # noqa: F811
    d = mit_mund(bau)
    text = "The function returns the first element of the list. If the list is empty, it returns nothing."
    d.haende.markierung, d.haende.lage_vorn = lambda: text, lambda: Lage("notepad.exe", "Unbenannt - Editor")
    d.satz("Lies vor", True)
    fertig(d)
    assert d.mund.gesagt[-1] == (text, "en")


# -- Die Stimme ------------------------------------------------------------------------------------------------------------------------------
def test_ein_satz_behaelt_seine_stimme_auch_wenn_der_auftrag_vorbei_ist(monkeypatch):
    m, _ = stimme(monkeypatch, dauert_s=0.1)
    m.sprache, stimmen = texte.sprache, []
    ton = m._ton
    m._ton = lambda satz: (stimmen.append((satz, m._sprache())), ton(satz))[1]
    texte.fuer_auftrag("en")
    m.sage("The first sentence is here. And this is the second one.")
    texte.fuer_auftrag(None)  # der Auftrag endet, bevor der erste Satz zu hören ist
    m.sage("Das hier ist wieder ein deutscher Satz.")
    assert warte(lambda: not m.spricht.is_set())
    assert [s for _, s in stimmen] == ["en", "en", "de"]


def test_derselbe_satz_in_zwei_sprachen_sind_zwei_toene(monkeypatch):
    m, _ = stimme(monkeypatch)
    m.sprache = texte.sprache
    for sp in ("de", "en"):
        with texte.in_sprache(sp):
            m.vorbereiten("Commit changes")
    assert warte(lambda: len(m.gemacht) == 2)


def test_liegt_ein_englisches_piper_modell_daneben_spricht_es_englisch(tmp_path):
    m = object.__new__(mund.Mund)
    m.schluessel, m.stimme, m.piper_modell, m.sprache = None, "", tmp_path / "de_DE-thorsten-high.onnx", texte.sprache
    m.piper_modell.write_bytes(b"x")
    with texte.in_sprache("en"):
        assert not m._piper_da() and m.welche() == texte.T("mund.windows_stimme")
        (tmp_path / "en_US-lessac-medium.onnx").write_bytes(b"x")
        assert not m._piper_da()  # ohne die Beschreibung daneben liesse es sich nicht laden
        (tmp_path / "en_US-lessac-medium.onnx.json").write_text("{}")
        assert m.welche() == "Piper en_US-lessac-medium"
    assert m.welche() == "Piper de_DE-thorsten-high"


def test_fachwoerter_nur_fuer_das_ohr_umgeschrieben():
    satz = "Der Commit auf GitHub ist im neuen Tab, Claude Code und Word sind offen, das word in tab.py auf github.com bleibt."
    assert sprachwahl.klang(satz, "en") == satz
    gehoert = sprachwahl.klang(satz, "de")
    assert "Kommitt" in gehoert and "Gitthab" in gehoert and "Klohd Kohd" in gehoert and "Wörd sind" in gehoert
    assert "das word in tab.py auf github.com bleibt" in gehoert  # ein gewöhnliches Wort, eine Datei, eine Adresse
    assert mund.stuecke(satz)[0][0] == satz  # was gemerkt und gezeigt wird, steht richtig da


def test_piper_bekommt_die_umschrift_die_blase_nicht(monkeypatch):
    m, _ = stimme(monkeypatch)
    del m._ton
    gelesen, gezeigt = [], []
    m._piper_pfad, m._weg_fehlt = lambda: Path("de_DE-x.onnx"), lambda weg, e: None
    m._piper = {"de_DE-x.onnx": N(synthesize_wav=lambda text, w: (gelesen.append(text), w.setnchannels(1), w.setsampwidth(2), w.setframerate(1000), w.writeframes(b"\0\0" * 50)))}
    m.sage("Der Commit ist auf GitHub.", zeige=gezeigt.append)
    assert warte(lambda: gezeigt) and gelesen == ["Der Kommitt ist auf Gitthab."] and gezeigt == ["Der Commit ist auf GitHub."]


# -- Die Erkennung, mit einem faster-whisper 1.2.1 zum Nachbauen ---------------------------------------------------------------------------------
class Kern:
    """ctranslate2.models.Whisper: kodieren ist teuer, die Sprache an der Kodierung ablesen billig."""
    is_multilingual = True
    def __init__(self, **wie): self.wie, self.kodiert, self.gefragt = wie, 0, 0
    def encode(self, ton): self.kodiert += 1; return "kodiert"
    def detect_language(self, kodiert):
        assert kodiert == "kodiert"
        self.gefragt += 1
        return [sorted(((f"<|{sp}|>", p) for sp, p in self.wie.items()), key=lambda x: -x[1])]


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
    from dirigent.hoersprache import Hoersprache
    o = ohr.Ohr(w, {"immer_zuhoeren": False, "mikrofon": "", "sprache": sprache, "weckwoerter": ["morph"]}, lambda: False)
    o.zeilen = []
    if hoersprache:
        o.hoersprache = Hoersprache(lambda art, **werte: o.zeilen.append((art, werte)), **mehr)
    return o, np.zeros(int(sekunden * ohr.RATE), np.float32)


def test_ein_englischer_satz_steht_englisch_da_und_wird_nur_einmal_kodiert():
    o, ton = hoeren(w := Whisper(en=0.97, de=0.01))
    kern = w.model
    assert o._verschriftlichen(ton) == Whisper.SAETZE["en"]
    assert kern.kodiert == 1 == kern.gefragt and w.model is kern  # danach ist das Modell wieder, wie es war
    o._teil_erkennen({"ton": ton, "nr": 1, "n": len(ton), "mit_taste": True, "eigen": False})  # auch das Mitgeschriebene
    assert o._teil_fertig["text"] == Whisper.SAETZE["en"]


@pytest.mark.parametrize("wie", [dict(de=0.98, en=0.01), dict(nl=0.6, de=0.3, en=0.05), dict(en=0.6, de=0.35), dict(en=0.8, de=0.05), dict(da=0.9, de=0.02), {}])
def test_akzent_und_fachwoerter_bleiben_deutsch(wie):
    o, ton = hoeren(Whisper(**wie))
    assert o._verschriftlichen(ton) == Whisper.SAETZE["de"]


def test_kurzes_die_eigene_stimme_und_der_prozessor_fragen_nicht():
    o, ton = hoeren(w := Whisper(en=0.97, de=0.01), sekunden=1.5)
    assert o._verschriftlichen(ton) == Whisper.SAETZE["de"]
    o, ton = hoeren(w := Whisper(en=0.97, de=0.01))
    assert o._verschriftlichen(ton, nur_eine=True) == Whisper.SAETZE["de"]
    o.auf_cpu = True
    assert o._verschriftlichen(ton) == Whisper.SAETZE["de"] and w.model.gefragt == 0 and {m for _, m in w.rufe} == {False}


def test_eine_andere_fassung_von_faster_whisper_laeuft_wie_vorher():
    class Alt(Whisper):
        def transcribe(self, ton, language=None, **kw):
            if "multilingual" in kw:
                raise TypeError("unexpected keyword argument 'multilingual'")
            return super().transcribe(ton, language, **kw)
    o, ton = hoeren(w := Alt(en=0.97, de=0.01))
    assert o._verschriftlichen(ton) == Whisper.SAETZE["de"] == o._verschriftlichen(ton)
    assert not o.hoersprache.an and [a for a, _ in o.zeilen] == ["hoersprache_aus"] and len(w.rufe) == 2


def test_kostet_die_frage_zu_viel_schaltet_sie_sich_ab():
    zeit = iter(i * 0.2 for i in range(100))
    o, ton = hoeren(w := Whisper(de=0.98, en=0.01), uhr=lambda: next(zeit))
    for _ in range(5):
        o._verschriftlichen(ton)
    assert not o.hoersprache.an and w.model.gefragt == 3


def test_volle_grafikkarte_geht_weiter_an_das_ohr():
    class Voll(Whisper):
        def transcribe(self, *a, **kw):
            raise RuntimeError("CUDA failed with error out of memory")
    o, ton = hoeren(Voll())
    o.karte_voll = lambda: Whisper(en=0.97)
    assert o._verschriftlichen(ton) == Whisper.SAETZE["de"] and o.auf_cpu and o.hoersprache.an


def test_ohne_die_frage_bleibt_alles_wie_es_war():
    o, ton = hoeren(w := Whisper(en=0.97), hoersprache=False)
    assert o._verschriftlichen(ton) == Whisper.SAETZE["de"] and w.rufe == [("de", False)]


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
        f = threading.Thread(target=o._verschriftlichen, args=(ton,), daemon=True)
        f.start()
        assert drin.wait(5) and w.model is echt  # während er rechnet, ist es für alle anderen das unveränderte Modell
        o._verschriftlichen(ton)
        weiter.set()
        f.join(5)
        assert w.model is echt
    finally:
        type(w).transcribe = davor
