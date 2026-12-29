"""Stimme Satz für Satz, Unterbrechen und der SentenceStream (voice.py, sentence_stream.py), mit nachgemachter Tonausgabe."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
np = pytest.importorskip("numpy")
from morph.audio import voice  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.brain.sentence_stream import SentenceStream, strip_thinking  # noqa: E402


class Ausgabe:
    """sounddevice, das sich merkt, aus welchem Faden es gerufen wurde."""
    def __init__(self): self.faeden, self.gespielt, self.gestoppt = set(), [], 0
    def _wer(self): self.faeden.add(threading.get_ident())
    def play(self, ton, rate): self._wer(); self.gespielt.append(len(ton))
    def stop(self): self._wer(); self.gestoppt += 1
    def get_stream(self): self._wer(); return N(active=False)
    def sleep(self, ms): time.sleep(ms / 1000)


def stimme(monkeypatch, laenge_s=0.1, dauert_s=0.0):
    monkeypatch.setitem(sys.modules, "sounddevice", a := Ausgabe())
    m = voice.Voice("", None, N(has_room_for=lambda n: False), on=True)
    m.gemacht = []

    def ton(sentence):
        time.sleep(dauert_s)
        m.gemacht.append(sentence)
        return np.zeros(int(1000 * laenge_s), dtype=np.int16), 1000
    m._make_sound = ton
    return m, a


def warte(bis, hoechstens=3.0):
    ende = time.monotonic() + hoechstens
    while not bis() and time.monotonic() < ende:
        time.sleep(0.01)
    return bis()


@pytest.mark.parametrize("text, teile", [
    ("Hallo.", ["Hallo."]),
    ("Ja. Das mache ich jetzt gleich. Danach öffne ich den Browser.", ["Ja. Das mache ich jetzt gleich.", "Danach öffne ich den Browser."]),
    ("Das ist z.B. ein Kreis mit Dr. Meier am 22. Dezember in Zürich.", ["Das ist z.B. ein Kreis mit Dr. Meier am 22. Dezember in Zürich."]),
    ("Zwei plus zwei ist genau vier! Alles klar?", ["Zwei plus zwei ist genau vier! Alles klar?"]),
    ("", [])])
def test_saetze(text, teile):
    assert voice.split_sentences(text) == teile


def test_kein_wort_geht_verloren():
    text = "Erstens kommt das Licht an. Dann, z.B. bei Regen, bricht es sich. Und am 3. Tag? Nichts mehr! So ist das eben"
    assert " ".join(voice.split_sentences(text)) == text


def test_der_text_erscheint_erst_mit_der_stimme(monkeypatch):
    m, a = stimme(monkeypatch, dauert_s=0.15)
    gezeigt = []
    m.say("Das ist der erste Satz. Und hier kommt der zweite Satz.", show=lambda s: gezeigt.append((s, len(a.gespielt))))
    assert gezeigt == [] and m.speaking.is_set()
    assert warte(lambda: not m.speaking.is_set())
    assert gezeigt == [("Das ist der erste Satz.", 1), ("Und hier kommt der zweite Satz.", 2)]


def test_dauert_die_stimme_lange_kommt_der_text_schon_vorher(monkeypatch):
    monkeypatch.setattr(voice, "BUBBLE_AT_LATEST_S", 0.1)
    m, a = stimme(monkeypatch, dauert_s=0.6)
    gezeigt = []
    m.say("Das ist der erste Satz.", show=gezeigt.append)
    assert warte(lambda: gezeigt, 0.4) and a.gespielt == []
    assert warte(lambda: not m.speaking.is_set()) and len(gezeigt) == 1


def test_still_haelt_mitten_im_satz_an_und_sagt_den_rest_nie(monkeypatch):
    m, a = stimme(monkeypatch, laenge_s=5)
    gezeigt = []
    m.say("Das ist der erste Satz. Und hier kommt der zweite Satz.", show=gezeigt.append)
    assert warte(m.sounding.is_set)
    start = time.monotonic()
    for _ in range(3):  # Taste und Notstopp zugleich
        threading.Thread(target=m.silence).start()
    assert warte(lambda: not m.sounding.is_set() and not m.speaking.is_set(), 1.0) and time.monotonic() - start < 0.5
    time.sleep(0.2)
    assert len(a.gespielt) == 1 and len(gezeigt) == 1 and len(a.faeden) == 1  # nur ein Faden fasst die Wiedergabe je an
    m.say("Jetzt rede ich wieder ganz normal.")
    assert warte(lambda: len(a.gespielt) == 2)
    m.silence()


def test_langer_text_kommt_ganz(monkeypatch):
    monkeypatch.setattr(voice, "STORE_MAX", 3)
    m, a = stimme(monkeypatch, laenge_s=0.01)
    gezeigt, text = [], " ".join(f"Das hier ist der Satz Nummer {n} von acht." for n in range(8))
    m.say(text, show=gezeigt.append)
    assert warte(lambda: not m.speaking.is_set(), 6) and " ".join(gezeigt) == text


@pytest.mark.parametrize("text, erwartet", [
    ("Hier ist die Seite: https://morph.dev/hilfe. Dort steht alles dazu.", [("Hier ist die Seite:", "Hier ist die Seite: https://morph.dev/hilfe."), ("Dort steht alles dazu.", "Dort steht alles dazu.")]),
    ("Das ist der erste Satz. https://morph.dev", [("Das ist der erste Satz.", "Das ist der erste Satz. https://morph.dev")]), ("https://morph.dev", [("", "https://morph.dev")]), (" ", [])])
def test_ein_link_steht_da_und_wird_nicht_vorgelesen(text, erwartet):
    assert voice.spoken_pieces(text) == erwartet


def test_ein_link_allein_kommt_nach_dem_satz_davor(monkeypatch):
    m, a = stimme(monkeypatch, dauert_s=0.1)
    gezeigt = []
    m.say("Hier ist der Fahrplan für dich.", show=gezeigt.append)
    m.say("https://morph.dev", show=gezeigt.append)
    assert warte(lambda: not m.speaking.is_set()) and gezeigt == ["Hier ist der Fahrplan für dich.", "https://morph.dev"] and len(a.gespielt) == 1
    m.muted, m.on_muted = True, gezeigt.append
    m.say("https://morph.dev/stumm")
    assert gezeigt[-1] == "https://morph.dev/stumm"


def test_jeder_satz_entsteht_nur_einmal_und_nichts_bleibt_liegen(monkeypatch):
    m, a = stimme(monkeypatch, laenge_s=0.005)
    for n in range(30):
        m.say(f"Das hier ist der Satz Nummer {n}.")
        assert warte(lambda: not m.speaking.is_set())
    assert len(m.gemacht) == 30 == len(a.gespielt) and not m._sounds


def test_alter_vorrat_macht_platz(monkeypatch):
    monkeypatch.setattr(voice, "STORE_MAX", 2)
    monkeypatch.setattr(voice, "KEEP_SOUND_S", 0.05)
    m, _ = stimme(monkeypatch)
    m.prepare("Das hört nie jemand an. Und das hier auch nicht mehr.")
    assert warte(lambda: len(m.gemacht) == 2)
    time.sleep(0.1)
    m.prepare("Dieser Satz ist jetzt neu dabei.")
    assert warte(lambda: len(m.gemacht) == 3)


# -- SentenceStream ------------------------------------------------------------------------------------------------------------------------
def strom():
    gesagt = []
    s = SentenceStream(gesagt.append)
    s.start_task()
    s.start_reply()
    return s, gesagt


ERKLAERT = "Das Triebwerk saugt Luft an. Dann verdichtet es sie stark. Kerosin kommt dazu und brennt."


def erklaert():
    """Er erklärt etwas und schreibt noch: So viel am Stück ist kein Gedanke mehr (sentence_stream._LONG_AT_FIRST), was davon laut wird, prüft test_zwischengedanken.py."""
    s, gesagt = strom()
    s.add_text(ERKLAERT + " Der")
    assert " ".join(gesagt) == ERKLAERT
    return s, gesagt


def test_eine_erklaerung_beginnt_bevor_claude_fertig_ist():
    s, gesagt = strom()
    for t in ("Das Triebwerk saugt ", "Luft an.", " ", "Dann verdichtet es sie stark. ", "Kerosin kommt dazu und brennt."):
        s.add_text(t)
    assert gesagt == []
    s.add_text(" Der heisse")
    assert gesagt[0] == "Das Triebwerk saugt Luft an." and " ".join(gesagt) == ERKLAERT and s.is_only_talking
    s.add_text(" Strahl schiebt.")
    assert s.remaining(ERKLAERT + " Der heisse Strahl schiebt.") == "Der heisse Strahl schiebt."


def test_ein_einzelner_satz_vor_einer_aktion_bleibt_in_der_blase():
    s, gesagt = strom()
    s.add_text("Ich öffne jetzt Spotify.")
    s.on_tool_call()
    s.start_reply()
    assert gesagt == [] and s.remaining("Spotify läuft.") == "Spotify läuft." and not s.is_only_talking


def test_nach_halt_kommt_nichts_mehr():
    s, gesagt = erklaert()
    s.interrupt()
    s.add_text(" heisse Strahl schiebt. Und das Flugzeug fliegt.")
    assert " ".join(gesagt) == ERKLAERT and s.remaining("irgendetwas") == ""


@pytest.mark.parametrize("stuecke", [["<thinking_mode>Ich soll das kurz halten. Also gut.</thinking_mode>Guten Abend zusammen. Was"],
                                     list("<thinking_mode>Ich soll das kurz halten. Also gut.</thinking_mode>Guten Abend zusammen. Was"),
                                     ["<think", "ing>Hm. Das ist ", "schwer. Oder.", "</think", "ing>", "Guten Abend zusammen. ", "Was"]])
def test_denken_wird_nie_vorgelesen(stuecke):
    s, gesagt = strom()
    for t in stuecke:
        s.add_text(t)
    s.on_tool_call("zeichne")
    assert gesagt == ["Guten Abend zusammen.", "Was"]


def test_ohne_denken_laesst_anderes_stehen():
    assert strip_thinking("<thinking_mode>Kurz.</thinking_mode> Hallo") == "Hallo"
    assert strip_thinking("a < b und c > d, <b>fett</b>") == "a < b und c > d, <b>fett</b>"


# -- Dazwischenreden, vom Satz bis zum nächsten Auftrag ---------------------------------------------------------------------------------
import attrappen as at  # noqa: E402
from morph.tools import errors, lessons  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401

SCHRITTE = [{"satz": "Erstens fällt das Licht auf die Linse."}, {"satz": "Zweitens bricht sie das Licht."}, {"satz": "Drittens treffen sich die Strahlen."}]


class Redner:
    """Eine Stimme, die redet, bis man sie lässt (lies) oder unterbricht (still)."""
    is_on, muted, shows_along = True, False, True
    def __init__(self): self.said, self.speaking, self.sounding, self.lies, self._post = [], threading.Event(), threading.Event(), False, None
    def prepare(self, text): pass
    def silence(self): self.speaking.clear()
    def say(self, text, show=None):
        self.said.append(text)
        if show:
            show(text)
        if not self.lies:
            self.speaking.set()


def lektion(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lessons, "INTERRUPTED_S", 0.25)
    d = bau()
    d.voice = d.tools.voice = Redner()
    d.tools.speech.end_quietly = d.stop_quietly
    d.stream = d.brain.stream = SentenceStream(lambda s: d.voice.say(s, show=d.bubble))
    d.claude.antworten = [at.antwort(at.ruf("erklaere", schritte=SCHRITTE, frage="Und was passiert dann?"))]
    d.take_sentence("Erklär mir die Linse", True)
    assert warte(lambda: d.voice.said and d.voice.speaking.is_set())
    return d


def test_ein_neuer_satz_beendet_die_erklaerung_mitten_im_satz(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    d.fall_silent()  # die Taste geht hinunter
    d.take_sentence("Wie heisst dieser Punkt eigentlich?", True)
    fertig(d)
    assert d.voice.said == ["Erstens fällt das Licht auf die Linse.", "Erledigt."]  # kein "Angehalten", kein "Mache ich danach"
    assert d.claude.auftraege[-1] == "Wie heisst dieser Punkt eigentlich?"
    assert "beim Schritt 1 von 3" in d.brain.history[0][2] and "Drittens" in d.brain.history[0][2]  # Claude weiss, wo er war
    assert not [p for p in d.stage.post if p.get("text") == texts.T("blase.gestoppt")]


def test_kurzes_antippen_beendet_die_erklaerung_leise(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    d.fall_silent()
    fertig(d)
    assert d.voice.said == ["Erstens fällt das Licht auf die Linse."] and not d.is_busy()


def test_solange_er_redet_wartet_die_erklaerung(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    haelt = [True]
    d.tools.user.is_talking = lambda: haelt[0]
    d.fall_silent()
    time.sleep(0.6)
    assert d.is_busy() and len(d.voice.said) == 1
    d.voice.lies = True
    d.take_sentence("Mach weiter", True)  # geht mit demselben Satz weiter
    haelt[0] = False
    fertig(d, 15)
    assert d.voice.said[:4] == [SCHRITTE[0]["satz"], *(s["satz"] for s in SCHRITTE)]


def test_stopp_in_der_erklaerung_haelt_ganz_an(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    d.take_sentence("Stopp", True)
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.voice.said[0].startswith("Erstens") and SCHRITTE[1]["satz"] not in d.voice.said


def test_was_er_vor_einer_aktion_anfing_sagt_er_zu_ende():
    s, gesagt = erklaert()
    s.add_text(" Strahl schiebt")
    s.on_tool_call("left_click")
    s.start_reply()
    assert " ".join(gesagt) == ERKLAERT + " Der Strahl schiebt" and s.remaining(ERKLAERT + " Der Strahl schiebt") == ""


def test_unterbrach_er_etwas_anderes_kommt_das_ergebnis_trotzdem():
    s, gesagt = strom()
    s.interrupt()
    s.add_text("Das ist der erste Satz. Das ist")
    assert gesagt == [] and s.remaining("Das ist der erste Satz. Das ist alles.") == "Das ist der erste Satz. Das ist alles."


def test_solange_er_redet_bleibt_auch_die_naechste_antwort_still():
    s, gesagt = strom()
    s.is_user_talking = lambda: True
    s.interrupt()
    s.start_reply()
    assert s.silenced


def reden(bau, *antworten):  # noqa: F811
    d = bau()
    d.voice = d.tools.voice = Redner()
    d.stream = d.brain.stream = SentenceStream(lambda s: d.voice.say(s, show=d.bubble))
    d.tools.user.talks_over = d.interrupts
    return d


def test_was_er_nicht_mehr_hoerte_kann_er_lesen_und_die_frage_darin_gilt_nicht(bau):  # noqa: F811
    d = reden(bau)
    d.stream.start_task()
    d.stream.add_text("Ich habe zwei Dateien gefunden.")
    d.stream.on_tool_call("zeige")
    d.fall_silent()
    d.stream.interrupt()
    d._show_end("fertig", "Ich habe zwei Dateien gefunden. Welche soll ich nehmen?")
    assert d.voice.said == ["Ich habe zwei Dateien gefunden."] and d.stage.post[-1]["text"].endswith("Welche soll ich nehmen?")
    assert not d.everyday._question_coming and not d.everyday.expects_answer()


def test_waehrend_er_hineinredet_beginnt_keine_handlung(bau):  # noqa: F811
    d = reden(bau)
    haelt, ende = [True], threading.Event()
    d.tools.user.is_talking = lambda: haelt[0]
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    d.stream.start_task()
    d.stream.add_text(ERKLAERT + " Und")
    d.fall_silent()
    d.stream.on_tool_call()
    assert d.interrupts() and not d.is_only_talking()
    fertig_ = threading.Event()

    def handle():
        with pytest.raises(errors.Stopped):
            d.tools.run_round([at.ruf("key", True, text="ctrl+c")])
        fertig_.set()
    threading.Thread(target=handle, daemon=True).start()
    time.sleep(0.4)
    assert not d.hand.tat
    d.take_sentence("Nimm lieber die andere", True)  # inzwischen folgte eine Aktion; sein Satz geht trotzdem vor
    assert d.stop.is_set() and d.everyday.noted[0][1] == "Nimm lieber die andere"
    haelt[0] = False
    assert warte(fertig_.is_set) and not d.hand.tat
    ende.set()
    fertig(d)


def test_verstummen_haelt_zuerst_den_strom_an(bau):  # noqa: F811
    d = reden(bau)
    ende = threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(5,), daemon=True)
    d.work.start()
    d.stream.start_task()
    d.voice.silence = lambda: d.stream.add_text(ERKLAERT + " Und noch")  # Claude schreibt genau in diesem Augenblick
    d.fall_silent()
    ende.set()
    assert d.voice.said == []


def test_lange_reden_loest_die_wartende_handlung_nicht_aus(bau, monkeypatch):  # noqa: F811
    d = reden(bau)
    redet = [True, True, True, False]
    d.tools.user.talks_over = lambda: redet[0] if len(redet) == 1 else redet.pop(0)
    gewartet = []
    monkeypatch.setattr(d.tools, "_wait", lambda bedingung, max_s, takt=0: gewartet.append(max_s))  # die Zeit läuft jedes Mal ab
    monkeypatch.setattr(d.tools, "_w_wische", lambda **k: gewartet.append("handlung"))
    d.tools.run_tool("wische", {}, False)
    assert gewartet == [50.0, 50.0, 50.0, "handlung"]


def test_nur_angetippt_haelt_spaeter_nichts_mehr_auf(bau, monkeypatch):  # noqa: F811
    from program_parts import replace_in_main
    replace_in_main(monkeypatch, "INTERRUPT_S", 0.05)
    d = reden(bau)
    ende = threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(5,), daemon=True)
    d.work.start()
    d.stream.start_task()
    d.stream.add_text(ERKLAERT + " Und")
    d.fall_silent()
    time.sleep(0.1)
    assert not d.interrupts()
    ende.set()


def test_nach_dem_hineinreden_kommt_das_ergebnis_der_naechsten_runde():
    s, gesagt = erklaert()
    s.interrupt()
    s.start_reply()
    assert s.remaining("Spotify läuft jetzt.") == "Spotify läuft jetzt."


# -- Der Strom von Claude Code (Form am 22.12. mit --include-partial-messages nachgesehen) ------------------------------------------------
def test_claude_code_spricht_waehrend_er_schreibt():
    import json

    from morph.brain import subscription_brain
    gesagt, kontingent = [], []
    s = SentenceStream(gesagt.append)
    s.start_task()
    lauf = subscription_brain.Run(lambda t: None, stream=s, on_quota=kontingent.append)

    def kommt(**e): lauf.on_line(json.dumps(e))
    def teil(**e): kommt(type="stream_event", event=e)
    teil(type="message_start", message={})
    teil(type="content_block_start", index=0, content_block={"type": "text", "text": ""})
    for t in ("Rot ist eine warme Farbe. ", "Blau ist dagegen kühl. ", "Violett liegt dazwischen. ", "Grün ist"):
        teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": t})
    teil(type="content_block_delta", index=0, delta={"type": "neu", "x": 1})  # Unbekanntes stört nicht
    kommt(type="stream_event", event=None)
    assert gesagt == ["Rot ist eine warme Farbe.", "Blau ist dagegen kühl.", "Violett liegt dazwischen."] and s.is_only_talking
    kommt(type="rate_limit_event", rate_limit_info={"status": "allowed"})
    kommt(type="result", subtype="success", result="Rot ist eine warme Farbe. Blau ist dagegen kühl. Violett liegt dazwischen. Grün ist frisch.")
    assert kontingent == [{"status": "allowed"}] and s.remaining(lauf.result["result"]) == "Grün ist frisch."


def test_aeltere_fassung_ohne_teile_wird_erkannt():
    from morph.brain import subscription_brain
    assert subscription_brain.partial_unknown("error: unknown option '--include-partial-messages'")
    assert not subscription_brain.partial_unknown("error: unknown option '--effort'") and not subscription_brain.stream_unknown("error: unknown option '--include-partial-messages'")


def test_ein_harter_absturz_hinterlaesst_eine_spur(tmp_path):
    import subprocess
    e = subprocess.run([sys.executable, "-c", "import sys, pathlib, faulthandler\nfrom morph.__main__ import trace_crashes\n"
                        "trace_crashes(pathlib.Path(sys.argv[1]))\nfaulthandler._sigsegv()", str(tmp_path)],
                       cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=60)
    assert e.returncode != 0 and "most recent call first" in (tmp_path / "absturz.txt").read_text(encoding="utf-8")
