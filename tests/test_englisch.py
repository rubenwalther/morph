"""Englisch: [ohr] sprache als Schalter, feste Befehle in beiden
Sprachen, Texttabelle vollständig, Erkennung aus dem Schalter, Sprachregel in den Anweisungen, Videomodus stumm, und dass auf
Englisch nichts Deutsches zu hören oder zu sehen ist."""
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
from dirigent import app, freigabe, hirn, konfig, lokal, mund, ohr, texte, weiche  # noqa: E402
from dirigent.figur import Figur  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

WECK = ["morph", "dirigent"]
QUELLE = konfig.WURZEL  # das Repo; die Tests mit einstellungen.toml arbeiten auf einer Kopie
ZIELE = {"chrome", "spotify", "paint", "vs code", "youtube", "notepad", "rechner"}
# Woran man einen deutschen Satz erkennt (ein Wort reicht); "Dirigent" ist ein Name und zählt nicht
DEUTSCH = re.compile(r"[äöüÄÖÜß]|\b(?:ich|Sie|Ihr|Ihre|der|die|das|und|nicht|ist|mit|für|auf|jetzt|wird|Fenster|Auftrag|Helfer|"
                     r"Schlüssel|Stimme|Sprechtaste|bricht|Entwurf|Abo|Guthaben|denke|höre|Bereit)\b")


@pytest.fixture(autouse=True)
def zurueck_auf_deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


def kennt(n):
    return n in ZIELE


# -- Schalter ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("vorgabe", ["de", "en"])  # privat Deutsch, öffentlich Englisch
@pytest.mark.parametrize("wert,erwartet", [("de", "de"), ("Deutsch", "de"), ("German", "de"), ("en", "en"), ("en-US", "en"), ("English", "en"), ("", None), (None, None), ("fr", None), (3, None)])
def test_sprache_aus_ohr_sprache(monkeypatch, wert, erwartet, vorgabe):
    monkeypatch.setattr(konfig, "VORGABE_SPRACHE", vorgabe)
    assert konfig.sprache({"ohr": {"sprache": wert}}) == (erwartet or vorgabe) and konfig.sprache({}) == konfig.sprache({"ohr": 3}) == vorgabe


def test_privat_deutsch_oeffentlich_englisch():
    import tomllib
    pfad = konfig.WURZEL / "werkbank" / "oeffentlich" / "einstellungen.toml"
    if pfad.exists():  # im eigenen Repo: die eigenen Einstellungen bleiben deutsch, die öffentliche Vorlage ist englisch
        assert konfig.sprache(konfig.lies()) == "de" == konfig.VORGABE_SPRACHE
        vorlage = pfad.read_text(encoding="utf-8").replace("{{WECKWORT}}", "morph").replace("{{PRODUKT}}", "Morph")
    else:  # in der öffentlichen Fassung ist einstellungen.toml die Vorlage
        vorlage = (konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8")
        assert konfig.VORGABE_SPRACHE == "en"
    werte = tomllib.loads(vorlage)
    assert konfig.sprache(werte) == "en" and werte["buehne"]["video_stumm"] is True
    assert pfad.exists() or 'sprache = "de"' in (konfig.WURZEL / "docs" / "voices-and-languages.md").read_text(encoding="utf-8")


# -- Texttabelle -----------------------------------------------------------------------------------------------------------
def test_jeder_schluessel_hat_deutsch_und_englisch_mit_denselben_platzhaltern():
    assert len(texte.TEXTE) > 150
    for schluessel, paar in texte.TEXTE.items():
        assert isinstance(paar, tuple) and len(paar) == 2, schluessel
        de, en = paar
        assert de.strip() and en.strip(), schluessel
        assert texte.platzhalter(de) == texte.platzhalter(en), schluessel


def test_englisch_ist_englisch():
    """Kein englischer Text der Tabelle klingt deutsch (Ausnahmen: Befehle und Namen in Anführungszeichen)."""
    for schluessel, (de, en) in texte.TEXTE.items():
        ohne = re.sub(r"«[^»]*»|'[^']*'|\{\w+\}|einstellungen\.toml|lokal_modell|uv run morph \w+ \w+|Dirigent", "", en)
        assert not DEUTSCH.search(ohne), (schluessel, en)


def test_deutsche_texte_eindeutig_fuer_uebersetze():
    """uebersetze findet zu jedem deutschen Text genau einen englischen (die Tasten laufen nur über T)."""
    gesehen = {}
    for schluessel, (de, _) in texte.TEXTE.items():
        if schluessel.startswith(texte.NUR_T):
            continue
        assert de not in gesehen, (schluessel, gesehen.get(de))
        gesehen[de] = schluessel


def test_t_wirft_nie_und_folgt_dem_schalter():
    assert texte.T("gibt.es.nicht") == "gibt.es.nicht"
    assert texte.T("modell") == "Ab jetzt denke ich mit {name}."  # fehlender Platzhalter: die Vorlage
    assert texte.T("modell", name="Opus") == "Ab jetzt denke ich mit Opus."
    texte.setze("en")
    assert texte.T("modell", name="Opus") == "From now on I think with Opus." and texte.sprache() == "en"
    assert texte.T("modell", "de", name="Opus") == "Ab jetzt denke ich mit Opus."
    texte.setze("irgendwas")
    assert texte.sprache() == "de"


def test_uebersetze_deutsche_saetze_aus_anderen_modulen():
    assert texte.uebersetze("Klick") == "Klick"  # auf Deutsch nichts
    texte.setze("en")
    assert texte.uebersetze("Klick") == "Click"
    assert texte.uebersetze("Tastenkürzel ctrl+w im Terminal") == "Shortcut ctrl+w in the terminal"
    assert texte.uebersetze("Ich habe nach 3 Runden aufgehört, weil die Kostengrenze je Tag erreicht ist: 5.10 von 5.00 Dollar.") == \
        "I stopped after 3 rounds, because the cost limit per day is reached: 5.10 of 5.00 dollars."
    assert texte.uebersetze("Claude Code brach ab, ohne fertig zu werden: ohne Meldung") == \
        "Claude Code stopped without finishing: no message"
    assert texte.uebersetze("Etwas, das Claude gesagt hat.") == "Etwas, das Claude gesagt hat."  # unbekannt: unverändert
    assert texte.tastenname("rshift") == "the right Shift key" and texte.tastenname("rshift", "de") == "die rechte Umschalttaste"


def test_fehlersaetze_von_hirn_abo_lokal_haben_englisch():
    """Die Sätze, mit denen ein Auftrag endet, stehen deutsch im Quelltext; jeder muss eine Vorlage in texte.py haben."""
    quellen = "".join((konfig.WURZEL / "dirigent" / f).read_text(encoding="utf-8") for f in ("hirn.py", "abo.py", "lokal.py"))
    saetze = re.findall(r'ende\("(?:fehler|grenze|abgelehnt)", "([^"{]+)"\)', quellen)
    assert len(saetze) >= 10
    texte.setze("en")
    for satz in saetze:
        assert texte.uebersetze(satz) != satz, satz


# -- Feste Befehle in beiden Sprachen ----------------------------------------------------------------------------------------
ENGLISCH = [
    ("Stop", "stopp", ()), ("stop it", "stopp", ()), ("Cancel", "stopp", ()), ("Continue", "weiter", ()), ("Wake up", "weiter", ()),
    ("Go to sleep", "schlaf", ()), ("Wipe that away", "wischen", ()), ("Clear the drawings", "wischen", ()),
    ("Read this aloud", "vorlesen", ()), ("Can you read that out loud?", "vorlesen", ()), ("What did that cost?", "kosten", ()),
    ("How much did I spend today?", "kosten", ()),
    ("Use Opus", "modell", ("opus",)), ("Switch to Sonnet", "modell", ("sonnet",)), ("Use Haiku please", "modell", ("haiku",)),
    ("Switch to the API", "weg", ("api",)), ("Use my subscription", "weg", ("abo",)), ("Go local", "weg", ("lokal",)),
    ("Switch to the local model", "weg", ("lokal",)),
    ("Use the second account", "konto", (konfig.ZWEITKONTO,)), ("Switch to my private account", "konto", ("privat",)),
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
    ("Nimm das Zweitkonto", "konto", (konfig.ZWEITKONTO,)), ("Denk gründlich", "denken", ("high",)),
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
    texte.setze(schalter)
    b = weiche.verstehe(satz, kennt, WECK)
    assert (b.art, b.teile) == (art, teile)


def test_mehrere_einstellungen_auch_mit_and():
    b = weiche.verstehe("Use the second account and Opus", kennt, WECK)
    assert b.art == "mehrere" and [(t.art, t.teile) for t in b.teile] == [("konto", (konfig.ZWEITKONTO,)), ("modell", ("opus",))]


@pytest.mark.parametrize("satz", ["What is the capital of France?", "Write an email to Anna", "Open the door for me", "Close the deal",
                                  "Open my bank account page", "Swarm of bees in the garden", "Use chrome to search for flights",
                                  "Read the article and summarize it", "Stop the car in the game", "Put the milk in the fridge",
                                  "Arrange a meeting with Tom", "Continue the story about the dragon", "Switch off the lights",
                                  "Switch to Claude Code", "Go to Claude Code"])
def test_freie_englische_saetze_gehen_an_claude(satz):
    assert weiche.verstehe(satz, kennt, WECK).art == "frei"


@pytest.mark.parametrize("satz,wort", [("send it", "ja"), ("Submit", "ja"), ("go ahead", "ja"), ("Send it!", "ja"),
                                       ("no", "nein"), ("discard", "nein"), ("don't send", "nein"), ("cancel", "nein"),
                                       ("abschicken", "ja"), ("verwerfen", "nein"), ("what is this", ""), ("yes", ""),
                                       ("ab schicken", "ja"), ("abschicke", "ja"),  # Hörfehler im Deutschen wie bisher
                                       # nah an "send", "submit", "go ahead", aber nie ein Ja: Englisch nur genau
                                       ("end", ""), ("unsend", ""), ("resend", ""), ("ahead", ""), ("summit", ""), ("send it to", ""),
                                       ("sent", ""), ("sand it", "")])
def test_freigabe_auf_englisch(satz, wort):
    assert weiche.freigabe_wort(satz) == wort


def test_kein_notstopp_aus_stoppuhr_und_videomodus():
    for satz in ("stop watch on", "stop the stopwatch", "stop the video mode", "stop video mode", "Stoppuhr aus"):
        assert not weiche.stopp_am_anfang(satz), satz
    for satz in ("stop", "Stop it now", "stop stop", "Stopp"):
        assert weiche.stopp_am_anfang(satz), satz


def test_englische_halluzinationen_und_hallo():
    for satz in ("Thank you.", "you", "Thanks for watching!", "Subtitles by the Amara.org community"):
        assert weiche.halluzination(satz), satz
    assert not weiche.halluzination("Thank you, now open Chrome")
    assert weiche.ohne_weckwort("Hi Morph, open Chrome", WECK) == "open Chrome"
    assert weiche.ohne_weckwort("Hello Morph. What time is it?", WECK) == "What time is it?"


def test_satz_klingt_fertig_auf_englisch():
    assert ohr.klingt_fertig("Morph open the calculator", WECK)
    assert not ohr.klingt_fertig("Morph open the calculator and", WECK)
    assert not ohr.klingt_fertig("Morph write an email to", WECK)
    assert not ohr.klingt_fertig("Morph put the window on the", WECK)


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
    o = ohr.Ohr(e, k, lambda: False)
    ton = np.zeros(16000, np.float32)
    o._ende_erkennen({"ton": ton, "mit_taste": True, "eigen": False, "satzende": 0.0, "nr": 1, "uebernehmen_n": None})
    o._teil_erkennen({"ton": ton, "nr": 1, "n": 16000, "mit_taste": True, "eigen": False})
    assert e.sprachen == [whisper, whisper]
    k["sprache"] = "de" if whisper == "en" else "en"  # umgeschaltet: der nächste Satz in der neuen Sprache
    o._ende_erkennen({"ton": ton, "mit_taste": True, "eigen": False, "satzende": 0.0, "nr": 2, "uebernehmen_n": None})
    assert e.sprachen[-1] == k["sprache"]


def test_laden_und_pruefleiter_ohne_festes_de():
    quelle = (konfig.WURZEL / "dirigent" / "ohr.py").read_text(encoding="utf-8")
    assert 'language="de"' not in quelle and 'self.k["sprache"]' not in quelle
    haupt = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert haupt.count("lade_erkenner(") == 2 and haupt.count("konfigmodul.sprache(self.k))") == 1
    assert 'verschriftlichen(m, ton[:, 0], "de"' not in haupt


# -- Sprachregel in den Anweisungen an Claude --------------------------------------------------------------------------------
def test_sprachregel_api():
    assert "Sprache des Nutzers" in hirn.SYSTEM and "auf Deutsch in der Sie-Form" in hirn.SYSTEM
    assert "Deutsch, Sie-Form" not in hirn.SYSTEM  # keine feste Antwortsprache mehr
    assert hirn.system_fuer("de") == hirn.SYSTEM
    en = hirn.system_fuer("en")
    assert en.startswith("Language: The user speaks English. Always answer in English") and en.endswith(hirn.SYSTEM)
    assert hirn.sprachzeile("de") == ["Antwortsprache: Deutsch"] and "Englisch" in hirn.sprachzeile("en")[0]


def test_erste_nachricht_nennt_die_antwortsprache():
    h = object.__new__(hirn.Hirn)
    h.verlauf = []
    h.werkzeuge = N(erstes_bild=lambda: b"jpeg", fenster_text_erst=lambda: "Editor", zeichnungen_text=lambda: "")
    texte_de = h._erste_bau("Öffne den Rechner")[-1]["text"]
    texte.setze("en")
    texte_en = h._erste_bau("Open the calculator")[-1]["text"]
    assert "Antwortsprache: Deutsch\nAuftrag: Öffne den Rechner" in texte_de
    assert "Antwortsprache: Englisch (answer in English)\nAuftrag: Open the calculator" in texte_en


def test_sprachregel_abo_und_lokal(tmp_path):
    from dirigent import abo
    a = object.__new__(abo.AboHirn)
    a.systemdatei = tmp_path / "system.txt"
    a.anweisung_schreiben()
    de = a.systemdatei.read_text(encoding="utf-8")
    texte.setze("en")
    a.anweisung_schreiben()
    en = a.systemdatei.read_text(encoding="utf-8")
    voll = abo.volle_namen(hirn.SYSTEM + abo.ABO_ZUSATZ)  # auf dem Abo-Weg heissen die Werkzeuge so, wie man sie dort rufen muss
    assert de == voll and en == hirn.ENGLISCH + voll and "`mcp__dirigent__einstellung`" in de and "`einstellung`" not in de
    assert "Deutsch, Sie-Form" not in lokal.SYSTEM and "Sprache seines Auftrags" in lokal.SYSTEM
    assert hirn.system_fuer("en", lokal.SYSTEM).startswith("Language: The user speaks English")
    quelle = (konfig.WURZEL / "dirigent" / "lokal.py").read_text(encoding="utf-8")
    assert '"content": system_fuer(grundsprache(), SYSTEM)' in quelle


# -- Stimme -------------------------------------------------------------------------------------------------------------------
def test_chirp_und_piper_nur_in_ihrer_sprache(tmp_path):
    assert mund.stimme_fuer("de-DE-Chirp3-HD-Algenib", "en") == "en-US-Chirp3-HD-Algenib"
    assert mund.stimme_fuer("en-US-Chirp3-HD-Algenib", "de") == "de-DE-Chirp3-HD-Algenib"
    assert mund.stimme_fuer("en-GB-Chirp3-HD-Algenib", "en") == "en-GB-Chirp3-HD-Algenib"
    assert mund.piper_passt("de_DE-thorsten-high", "de") and not mund.piper_passt("de_DE-thorsten-high", "en")
    assert mund.piper_passt("en_US-lessac-medium", "en")
    thorsten = tmp_path / "de_DE-thorsten-high.onnx"
    thorsten.write_bytes(b"x")
    sprache = {"jetzt": "de"}
    m = object.__new__(mund.Mund)
    m.piper_modell, m.schluessel, m.sprache, m.stimme = thorsten, None, lambda: sprache["jetzt"], "de-DE-Chirp3-HD-Algenib"
    assert m._piper_da() and m.welche() == "Piper de_DE-thorsten-high"
    sprache["jetzt"] = "en"  # Thorsten liest nie Englisch: dann die Windows-Stimme
    assert not m._piper_da() and m.welche().startswith("Windows")
    m.schluessel = "x"
    assert m.welche() == "Chirp en-US-Chirp3-HD-Algenib"


def test_sapi_sucht_eine_stimme_in_der_sprache():
    assert "409" in mund.SAPI_SPRACHEN["en"][0] and "407" in mund.SAPI_SPRACHEN["de"][0]
    quelle = (konfig.WURZEL / "dirigent" / "mund.py").read_text(encoding="utf-8")
    assert "lcids, woerter = SAPI_SPRACHEN[sprache]" in quelle


def mund_attrappe(an=True):
    m = object.__new__(mund.Mund)
    m.an, m.stumm, m._post, m._werk, m._runde, m._toene = an, False, queue.Queue(), queue.Queue(), 0, {}
    m._sperre, m.spricht = threading.Lock(), threading.Event()
    return m


def test_stumm_sagt_nichts_und_laesst_an_in_ruhe():
    m = mund_attrappe()
    m.stumm = True
    m.sage("Hallo")
    assert m._post.empty() and m.an is True
    m.stumm = False
    m.sage("Hallo")
    assert m._post.get_nowait()[:5] == (0, "Hallo", "Hallo", None, "de")


# -- Das Hauptprogramm auf Englisch: nichts Deutsches zu hören oder zu sehen ------------------------------------------------
class Mund:
    def __init__(self):
        self.gesagt, self.spricht, self.toent, self.stumm = [], threading.Event(), threading.Event(), False
    def sage(self, t):
        if not self.stumm:
            self.gesagt.append(t)
    def still(self): self.spricht.clear()


def dirigent(tmp_path, monkeypatch):
    from dirigent.__main__ import Dirigent
    tmp_path.mkdir(parents=True, exist_ok=True)
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((QUELLE / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    monkeypatch.setitem(sys.modules, "anthropic", N(Anthropic=lambda **kw: N(**kw)))  # das Paket fehlt unter Linux
    d = object.__new__(Dirigent)
    d.k = konfig.lies()
    d.protokoll, d.weg, d.buehne, d.mund = Protokoll(None), "api", at.Buehne(), Mund()
    d.wege = {"api": N(klient=None, verlauf=[])}
    d.hirn = d.wege["api"]
    d.freigabe, d.freigabe_post = N(offen=False), queue.Queue()
    d.ohr, d.arbeit, d.stopp = N(zuhoeren=threading.Event()), None, threading.Event()
    d.apps = N(finde=lambda n: None, oeffne=lambda n: (False, f"'{n}' nicht gefunden. Ähnlich: nichts. Sonst über das Startmenü."))
    d.haende = N(finde_fenster=lambda n: None, lage_vorn=lambda: Lage("notepad.exe", "Editor"), markierung=lambda: "")
    d.umkreise = N(hat=lambda: False)
    d.figur = Figur(d.buehne.sende, auftrag=d.beschaeftigt, toent=d.mund.toent.is_set, karte=lambda: d.freigabe.offen)
    d.werkzeuge = Werkzeuge(at.Haende(), at.Augen(), d.buehne, d.mund, at.Freigabe(), d.k.regeln, d.protokoll, d.stopp)
    d.hand, d._eigenes_fenster_weg, d.schirm_melden = at.Haende(), lambda: None, lambda: None
    d.sprechtaste = N(klemmt=False, seit=None)
    d.kostenbuch = N(auftrag=0.12, tag=lambda: 0.5)
    d.klient, d._leiter, d._stoppuhr = object(), None, None
    d.vorhang = N(schalten=lambda an, **kw: True)
    return d


def gezeigt(d):
    """Alles, was Mund und Bühne bekommen haben: gesprochene Sätze und Texte in Blase, Karte und Stoppuhr."""
    aus = list(d.mund.gesagt)
    for p in d.buehne.post:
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
    texte.setze("en")
    d.k["ohr"]["sprache"] = "en"
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: "claude")
    monkeypatch.setattr("dirigent.__main__.schluessel_holen", lambda name: "sk-test")
    b = weiche.verstehe(satz, kennt, WECK)
    assert b.art not in ("frei", "leer"), satz
    d.fest(b)
    alles = gezeigt(d)
    assert alles, satz
    for t in alles:
        assert not DEUTSCH.search(t.replace("Dirigent", "")), (satz, t)


def test_deutsch_bleibt_deutsch(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.fest(weiche.verstehe("Nimm Opus", kennt, WECK))
    d.fest(weiche.verstehe("Stoppuhr an", kennt, WECK))
    assert d.mund.gesagt == ["Ab jetzt denke ich mit Opus 5.5.", "Stoppuhr an. Sie läuft vom Ende Ihres Satzes bis zu meiner ersten Aktion."]
    uhr = [p for p in d.buehne.post if p.get("art") == "stoppuhr"][-1]
    assert uhr["titel"] == "Satzende bis erste Aktion"


def test_sprache_per_stimme_umstellen_und_gemerkt(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    verworfen = []
    d.wege = {"abo": N(anweisung_schreiben=lambda: verworfen.append("anweisung"), verwerfen=lambda: verworfen.append("verwerfen"))}
    d.fest(weiche.verstehe("Switch to English", kennt, WECK))
    assert texte.sprache() == "en" and d.k["ohr"]["sprache"] == "en" and d.mund.gesagt[-1] == "From now on I speak English."
    assert konfig.sprache(konfig.lies(tmp_path)) == "en" and verworfen == ["anweisung", "verwerfen"]
    d.fest(weiche.verstehe("Auf Deutsch umstellen", kennt, WECK))
    assert texte.sprache() == "de" and d.mund.gesagt[-1] == "Ab jetzt spreche ich Deutsch."
    assert 'sprache = "de"' in (tmp_path / "einstellungen.toml").read_text(encoding="utf-8")


def test_ende_eines_auftrags_auf_englisch(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    texte.setze("en")
    d._ende_zeigen("fehler", "Ich erreiche Claude nicht, ist das Internet da?")
    d._ende_zeigen("grenze", "Ich habe nach 40 Runden aufgehört, weil ein Auftrag höchstens 40 Runden haben darf. Sagen Sie mir, "
                             "wie es weitergehen soll.")
    d._ende_zeigen("gestoppt", "", d._stopp_satz("Sie haben die Maus"))
    d._ende_zeigen("fertig", "Erledigt.")
    d._ende_zeigen("fertig", "Chrome ist offen.")  # was Claude sagt, bleibt, wie es ist
    assert d.mund.gesagt == ["I can't reach Claude. Is the internet connection up?",
                             "I stopped after 40 rounds, because a task may have at most 40 rounds. Tell me how to go on.",
                             "You have the mouse, I'm stopping.", "Done.", "Chrome ist offen."]


# -- Videomodus stumm -----------------------------------------------------------------------------------------------------------
def test_videomodus_schaltet_die_stimme_aus_und_wieder_an(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.fest(weiche.verstehe("Videomodus an", kennt, WECK))
    # Probelauf 21.12. 15:20 ("jetzt hör ich nichts mehr"): der Satz dazu ist noch zu hören, danach ist er stumm
    assert d.mund.stumm is True and len(d.mund.gesagt) == 1 and "stumm" in d.mund.gesagt[0]
    assert any("Aufnahmen wie OBS zeigen" in p.get("text", "") for p in d.buehne.post)  # und in der Sprechblase
    d.mund.gesagt.clear()
    d.fest(weiche.verstehe("Stoppuhr an", kennt, WECK))
    assert d.mund.gesagt == []  # danach nicht mehr zu hören
    d.fest(weiche.verstehe("Videomodus aus", kennt, WECK))
    assert d.mund.stumm is False and d.mund.gesagt == [texte.T("video.aus")]
    d.fest(weiche.verstehe("Video mode on", kennt, WECK))
    d._videomodus_weg("keine Bestätigung")  # der Vorhang schaltet ab: die Stimme kommt zurück
    assert d.mund.stumm is False and d.k["mund"]["an"] is True


def test_videomodus_mit_video_stumm_false_spricht(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    d.k.werte["buehne"]["video_stumm"] = False
    d.fest(weiche.verstehe("Videomodus an", kennt, WECK))
    assert d.mund.stumm is False and d.mund.gesagt[-1].startswith("Aufnahmen wie OBS zeigen")
    assert konfig.video_stumm({}) is True and konfig.video_stumm({"buehne": {"video_stumm": "nein"}}) is True


def test_start_im_videomodus_ist_stumm():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index('get("videomodus") is True:  # die Bühne startet noch'):]
    assert "self.mund.stumm = konfigmodul.video_stumm(k)" in teil[:400]


# -- Karte, App ---------------------------------------------------------------------------------------------------------------
def test_karte_auf_englisch():
    texte.setze("en")
    b, m = at.Buehne(), at.Mund()
    f = freigabe.Freigabe(b, m, queue.Queue(), lambda: False, threading.Event(), 0, 0, Protokoll(None),
                          tastenname=lambda: texte.tastenname("rshift"))
    f.saetze.put(("no", False, 0.0))
    f.warten_s = 1
    aktion, inhalt = texte.karte("Klick", "", "Knopf 'Senden' (sendet)")  # so ruft werkzeuge._tor die Karte
    assert (aktion, inhalt) == ("Click", "Button 'Senden' (sendet)")
    assert f.frage(aktion, "chrome.exe · Bank", inhalt) is False
    karte = [p for p in b.post if p.get("art") == "karte"][0]
    assert karte["aktion"] == "Shall I click here?" and karte["inhalt"] == "Button 'Senden' (sendet)"
    assert karte["hinweis"] == "Tap the right Shift key twice: send. Escape: discard."
    assert m.gesagt[0] == "Draft ready: Click. Tap the right Shift key twice to send, Escape discards."
    texte.setze("de")
    f2 = freigabe.Freigabe(b, m, queue.Queue(), lambda: False, threading.Event(), 0, 0, Protokoll(None))
    assert f2.tastenname == "die Sprechtaste"


def test_app_stand_und_menue_auf_englisch():
    werte = {"gehirn": {"weg": "abo", "modell": "claude-opus-5-5", "konto": "privat"},
             "ohr": {"sprache": "en", "weckwoerter": ["morph"], "immer_zuhoeren": True}, "buehne": {"videomodus": True}}
    assert app.stand_anzeige(werte, True) == "Running: Subscription, Opus 5.5, private account, listens for Morph, video mode on"
    werte["ohr"]["sprache"] = "de"
    assert app.stand_anzeige(werte, True) == app.stand_text(werte, True)
    for titel, befehle in app.UNTERMENUES:
        assert not DEUTSCH.search(app.menue_text(titel, "en")), titel
        for text in befehle:
            if text != "zweites Konto":
                assert not DEUTSCH.search(app.menue_text(text, "en")), text
    for text in ("Starten", "Anhalten (Notstopp)", "Ausschalten", "Eintippen …", "Protokoll zeigen", "Beenden", "Mit Windows starten"):
        assert app.menue_text(text, "en") != text and app.menue_text(text, "de") == text


# -- Schwarm: deutsch geschriebene Sätze kommen englisch an -------------------------------------------------------------------
def test_schwarm_saetze_auf_englisch():
    from dirigent import schwarm
    texte.setze("en")
    for weg, modell, knapp in (("api", "claude-haiku-5-5", ""), ("api", "claude-opus-5-5", "Tag"), ("api", "", ""), ("abo", "", ""),
                               ("abo", "claude-haiku-5-5", ""), ("gemini", "", "")):
        de = schwarm.kosten_satz(weg, 4, 0.15, modell, "claude-sonnet-5-5" if weg == "api" else "", knapp)
        en = texte.uebersetze(de)
        assert en != de and not DEUTSCH.search(en.replace("Dirigent", "")), (weg, modell, knapp, en)
    satz = texte.uebersetze(schwarm.kosten_satz("api", 4, 1.05, "claude-opus-5-5", "claude-sonnet-5-5", "Tag"))
    assert "Your cost limit per day leaves each helper only 1.05 dollars" in satz
    for e in (schwarm.HelferErgebnis(2, "Preis", "grenze", "x", runden=7, grund="deckel", deckel=0.15),
              schwarm.HelferErgebnis(3, "Preis", "grenze", "x", runden=4, grund="kosten:Monat"),
              schwarm.HelferErgebnis(1, "Preis", "grenze", "x", runden=20, grund="runden")):
        assert not DEUTSCH.search(texte.uebersetze(schwarm.grenz_satz(e))), schwarm.grenz_satz(e)
    assert texte.uebersetze(schwarm.grenz_satz(schwarm.HelferErgebnis(2, "", "grenze", "", runden=7, grund="deckel", deckel=0.15))) == \
        "Helper 2 used up its budget of 15 cents after 7 rounds."
    assert texte.uebersetze(schwarm.AGY_SATZ).startswith("I can't use Antigravity")
    # Claudes englische Zusammenfassung mit einem deutschen Satz des Programms dahinter
    assert texte.uebersetze("The cheapest is 199 dollars. Helfer 2 kam in 20 Runden nicht ans Ziel.") == \
        "The cheapest is 199 dollars. Helper 2 didn't finish in 20 rounds."


def test_chips_der_helfer_auf_englisch():
    from dirigent.__main__ import ChipBuehne
    b = at.Buehne()
    c = ChipBuehne(b)
    befehl = {"art": "chips", "chips": [{"name": "Helfer 1", "zustand": "arbeitet", "text": "liest die Seite"},
                                        {"name": "Helfer 2", "zustand": "wartet", "text": "wartet auf Ihre Freigabe"},
                                        {"name": "Helfer 3", "zustand": "arbeitet", "text": "öffnet digitec.ch"}]}
    c.sende(befehl)
    assert b.post[-1] == befehl  # auf Deutsch unverändert
    texte.setze("en")
    c.sende(befehl)
    assert [(x["name"], x["text"]) for x in b.post[-1]["chips"]] == [("Helper 1", "reading the page"),
                                                                     ("Helper 2", "waiting for your approval"),
                                                                     ("Helper 3", "opening digitec.ch")]
    c.sende({"art": "sage", "text": "Hallo"})
    assert b.post[-1] == {"art": "sage", "text": "Hallo"} and c.post is b.post  # alles andere geht durch


def test_schwarm_anweisungen_ohne_feste_sprache():
    from dirigent import schwarm
    for name in ("HELFER_SYSTEM", "ZUSAMMEN_SYSTEM"):
        text = getattr(schwarm, name)
        assert "Deutsch, Sie-Form" not in text and "Englisch höflich und direkt" in text, name
    assert "in der Sprache des Auftrags" in schwarm.LEITER_SYSTEM


def test_inhalt_der_karte_bleibt_wort_fuer_wort():
    """Was getippt wird (und was Claude als Entwurf zeigt), steht auf der Karte genau so, wie es getippt wird, auch wenn es
    wie ein Satz des Programms klingt."""
    texte.setze("en")
    entwurf = "Hallo Anna. Erledigt. Der Laden ist geschlossen. startet morgen"
    assert texte.karte("Tippen", entwurf, "Windows sagt nicht, in welches Feld der Text geht") == ("Typing", entwurf)
    assert texte.karte("Tippen in «Suche» und Enter", "Erledigt.") == ("Typing into «Suche» and Enter", "Erledigt.")
    b, m = at.Buehne(), at.Mund()
    f = freigabe.Freigabe(b, m, queue.Queue(), lambda: False, threading.Event(), 0, 0, Protokoll(None))
    f.saetze.put(("no", False, 0.0))
    f.warten_s = 1
    f.frage("Typing", "notepad.exe", entwurf)
    f.countdown("Typing", "notepad.exe", entwurf, sekunden=1)
    assert [p["inhalt"] for p in b.post if p.get("art") == "karte"] == [entwurf, entwurf]


def test_werkzeuge_uebersetzen_nur_aktion_und_grund():
    quelle = (konfig.WURZEL / "dirigent" / "werkzeuge.py").read_text(encoding="utf-8")
    assert "was_k, inhalt_k = self._kartentext(aktion, daten, lage, e, was, inhalt)" in quelle and quelle.count("return karte(") >= 6
    assert 'T("aktion.bild_inhalt", b=b, h=h)' in quelle
    haupt = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert 'karte(aktion, "", inhalt) if not was.startswith("Tippen") else (karte(aktion, inhalt)[0], inhalt)' in haupt


@pytest.mark.parametrize("satz", BEFEHLE)
def test_englisch_ist_anders_als_deutsch(satz, tmp_path, monkeypatch):
    """Jeder Satz auf Englisch unterscheidet sich vom deutschen (fängt auch kurze Sätze, die DEUTSCH nicht kennt)."""
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: "claude")
    monkeypatch.setattr("dirigent.__main__.schluessel_holen", lambda name: "sk-test")
    aus = {}
    for sprache in ("de", "en"):
        texte.setze(sprache)
        d = dirigent(tmp_path / sprache, monkeypatch)
        d.fest(weiche.verstehe(satz, kennt, WECK))
        aus[sprache] = gezeigt(d)
    texte.setze("de")
    deutsch = set(aus["de"])
    for t in aus["en"]:
        if re.search(r"[A-Za-z]{3}", t):
            assert t not in deutsch, (satz, t)


def test_stumm_zeigt_reine_ansagen_in_der_blase(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    echt = mund_attrappe()
    echt.bei_stumm = d._stumm_zeigen
    d.mund = echt
    texte.setze("en")
    echt.stumm = True
    d.blase("Stopped", rot=True)
    echt.sage("Stopped.")  # stand schon in der Blase: bleibt rot, wie es war, nur lange genug zum Lesen
    echt.sage("The microphone stopped sending sound. I'm restarting the recording.")  # sonst nur zu hören
    assert [p for p in d.buehne.post if p.get("art") == "sage"][:2] == [{"art": "sage", "text": "Stopped", "rot": True}, {"art": "sage", "text": "Stopped", "lesen": True, "rot": True}]
    saetze = list(dict.fromkeys(p["text"] for p in d.buehne.post if p.get("art") == "sage"))
    assert saetze == ["Stopped", "The microphone stopped sending sound. I'm restarting the recording."] and echt._post.empty()
