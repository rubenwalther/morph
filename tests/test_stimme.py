"""Stimme Satz für Satz, Unterbrechen und der Satzstrom (mund.py, satzstrom.py), mit nachgemachter Tonausgabe."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
np = pytest.importorskip("numpy")
from dirigent import mund, texte  # noqa: E402
from dirigent.satzstrom import Satzstrom, ohne_denken  # noqa: E402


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
    m = mund.Mund("", None, N(reicht=lambda n: False), an=True)
    m.gemacht = []

    def ton(satz):
        time.sleep(dauert_s)
        m.gemacht.append(satz)
        return np.zeros(int(1000 * laenge_s), dtype=np.int16), 1000
    m._ton = ton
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
    assert mund.saetze(text) == teile


def test_kein_wort_geht_verloren():
    text = "Erstens kommt das Licht an. Dann, z.B. bei Regen, bricht es sich. Und am 3. Tag? Nichts mehr! So ist das eben"
    assert " ".join(mund.saetze(text)) == text


def test_der_text_erscheint_erst_mit_der_stimme(monkeypatch):
    m, a = stimme(monkeypatch, dauert_s=0.15)
    gezeigt = []
    m.sage("Das ist der erste Satz. Und hier kommt der zweite Satz.", zeige=lambda s: gezeigt.append((s, len(a.gespielt))))
    assert gezeigt == [] and m.spricht.is_set()
    assert warte(lambda: not m.spricht.is_set())
    assert gezeigt == [("Das ist der erste Satz.", 1), ("Und hier kommt der zweite Satz.", 2)]


def test_dauert_die_stimme_lange_kommt_der_text_schon_vorher(monkeypatch):
    monkeypatch.setattr(mund, "BLASE_SPAETESTENS_S", 0.1)
    m, a = stimme(monkeypatch, dauert_s=0.6)
    gezeigt = []
    m.sage("Das ist der erste Satz.", zeige=gezeigt.append)
    assert warte(lambda: gezeigt, 0.4) and a.gespielt == []
    assert warte(lambda: not m.spricht.is_set()) and len(gezeigt) == 1


def test_still_haelt_mitten_im_satz_an_und_sagt_den_rest_nie(monkeypatch):
    m, a = stimme(monkeypatch, laenge_s=5)
    gezeigt = []
    m.sage("Das ist der erste Satz. Und hier kommt der zweite Satz.", zeige=gezeigt.append)
    assert warte(m.toent.is_set)
    start = time.monotonic()
    for _ in range(3):  # Taste und Notstopp zugleich
        threading.Thread(target=m.still).start()
    assert warte(lambda: not m.toent.is_set() and not m.spricht.is_set(), 1.0) and time.monotonic() - start < 0.5
    time.sleep(0.2)
    assert len(a.gespielt) == 1 and len(gezeigt) == 1 and len(a.faeden) == 1  # nur ein Faden fasst die Wiedergabe je an
    m.sage("Jetzt rede ich wieder ganz normal.")
    assert warte(lambda: len(a.gespielt) == 2)
    m.still()


def test_langer_text_kommt_ganz(monkeypatch):
    monkeypatch.setattr(mund, "VORRAT", 3)
    m, a = stimme(monkeypatch, laenge_s=0.01)
    gezeigt, text = [], " ".join(f"Das hier ist der Satz Nummer {n} von acht." for n in range(8))
    m.sage(text, zeige=gezeigt.append)
    assert warte(lambda: not m.spricht.is_set(), 6) and " ".join(gezeigt) == text


@pytest.mark.parametrize("text, erwartet", [
    ("Hier ist die Seite: https://morph.dev/hilfe. Dort steht alles dazu.", [("Hier ist die Seite:", "Hier ist die Seite: https://morph.dev/hilfe."), ("Dort steht alles dazu.", "Dort steht alles dazu.")]),
    ("Das ist der erste Satz. https://morph.dev", [("Das ist der erste Satz.", "Das ist der erste Satz. https://morph.dev")]), ("https://morph.dev", [("", "https://morph.dev")]), (" ", [])])
def test_ein_link_steht_da_und_wird_nicht_vorgelesen(text, erwartet):
    assert mund.stuecke(text) == erwartet


def test_ein_link_allein_kommt_nach_dem_satz_davor(monkeypatch):
    m, a = stimme(monkeypatch, dauert_s=0.1)
    gezeigt = []
    m.sage("Hier ist der Fahrplan für dich.", zeige=gezeigt.append)
    m.sage("https://morph.dev", zeige=gezeigt.append)
    assert warte(lambda: not m.spricht.is_set()) and gezeigt == ["Hier ist der Fahrplan für dich.", "https://morph.dev"] and len(a.gespielt) == 1
    m.stumm, m.bei_stumm = True, gezeigt.append
    m.sage("https://morph.dev/stumm")
    assert gezeigt[-1] == "https://morph.dev/stumm"


def test_jeder_satz_entsteht_nur_einmal_und_nichts_bleibt_liegen(monkeypatch):
    m, a = stimme(monkeypatch, laenge_s=0.005)
    for n in range(30):
        m.sage(f"Das hier ist der Satz Nummer {n}.")
        assert warte(lambda: not m.spricht.is_set())
    assert len(m.gemacht) == 30 == len(a.gespielt) and not m._toene


def test_alter_vorrat_macht_platz(monkeypatch):
    monkeypatch.setattr(mund, "VORRAT", 2)
    monkeypatch.setattr(mund, "ALT_S", 0.05)
    m, _ = stimme(monkeypatch)
    m.vorbereiten("Das hört nie jemand an. Und das hier auch nicht mehr.")
    assert warte(lambda: len(m.gemacht) == 2)
    time.sleep(0.1)
    m.vorbereiten("Dieser Satz ist jetzt neu dabei.")
    assert warte(lambda: len(m.gemacht) == 3)


# -- Satzstrom ------------------------------------------------------------------------------------------------------------------------
def strom():
    gesagt = []
    s = Satzstrom(gesagt.append)
    s.beginne()
    s.nachricht()
    return s, gesagt


ERKLAERT = "Das Triebwerk saugt Luft an. Dann verdichtet es sie stark. Kerosin kommt dazu und brennt."


def erklaert():
    """Er erklärt etwas und schreibt noch: So viel am Stück ist kein Gedanke mehr (satzstrom.LANG), was davon laut wird, prüft test_zwischengedanken.py."""
    s, gesagt = strom()
    s.stueck(ERKLAERT + " Der")
    assert " ".join(gesagt) == ERKLAERT
    return s, gesagt


def test_eine_erklaerung_beginnt_bevor_claude_fertig_ist():
    s, gesagt = strom()
    for t in ("Das Triebwerk saugt ", "Luft an.", " ", "Dann verdichtet es sie stark. ", "Kerosin kommt dazu und brennt."):
        s.stueck(t)
    assert gesagt == []
    s.stueck(" Der heisse")
    assert gesagt[0] == "Das Triebwerk saugt Luft an." and " ".join(gesagt) == ERKLAERT and s.redet_nur
    s.stueck(" Strahl schiebt.")
    assert s.rest(ERKLAERT + " Der heisse Strahl schiebt.") == "Der heisse Strahl schiebt."


def test_ein_einzelner_satz_vor_einer_aktion_bleibt_in_der_blase():
    s, gesagt = strom()
    s.stueck("Ich öffne jetzt Spotify.")
    s.aktion()
    s.nachricht()
    assert gesagt == [] and s.rest("Spotify läuft.") == "Spotify läuft." and not s.redet_nur


def test_nach_halt_kommt_nichts_mehr():
    s, gesagt = erklaert()
    s.halt()
    s.stueck(" heisse Strahl schiebt. Und das Flugzeug fliegt.")
    assert " ".join(gesagt) == ERKLAERT and s.rest("irgendetwas") == ""


@pytest.mark.parametrize("stuecke", [["<thinking_mode>Ich soll das kurz halten. Also gut.</thinking_mode>Guten Abend zusammen. Was"],
                                     list("<thinking_mode>Ich soll das kurz halten. Also gut.</thinking_mode>Guten Abend zusammen. Was"),
                                     ["<think", "ing>Hm. Das ist ", "schwer. Oder.", "</think", "ing>", "Guten Abend zusammen. ", "Was"]])
def test_denken_wird_nie_vorgelesen(stuecke):
    s, gesagt = strom()
    for t in stuecke:
        s.stueck(t)
    s.aktion("zeichne")
    assert gesagt == ["Guten Abend zusammen.", "Was"]


def test_ohne_denken_laesst_anderes_stehen():
    assert ohne_denken("<thinking_mode>Kurz.</thinking_mode> Hallo") == "Hallo"
    assert ohne_denken("a < b und c > d, <b>fett</b>") == "a < b und c > d, <b>fett</b>"


# -- Dazwischenreden, vom Satz bis zum nächsten Auftrag ---------------------------------------------------------------------------------
import attrappen as at  # noqa: E402
from dirigent import werkzeuge  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401

SCHRITTE = [{"satz": "Erstens fällt das Licht auf die Linse."}, {"satz": "Zweitens bricht sie das Licht."}, {"satz": "Drittens treffen sich die Strahlen."}]


class Redner:
    """Eine Stimme, die redet, bis man sie lässt (lies) oder unterbricht (still)."""
    an, stumm, zeigt_mit = True, False, True
    def __init__(self): self.gesagt, self.spricht, self.toent, self.lies, self._post = [], threading.Event(), threading.Event(), False, None
    def vorbereiten(self, text): pass
    def still(self): self.spricht.clear()
    def sage(self, text, zeige=None):
        self.gesagt.append(text)
        if zeige:
            zeige(text)
        if not self.lies:
            self.spricht.set()


def lektion(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr(werkzeuge, "DAZWISCHEN_S", 0.25)
    d = bau()
    d.mund = d.werkzeuge.mund = Redner()
    d.werkzeuge.unterbrochen = d.leise_halt
    d.strom = d.hirn.strom = Satzstrom(lambda s: d.mund.sage(s, zeige=d.blase))
    d.claude.antworten = [at.antwort(at.ruf("erklaere", schritte=SCHRITTE, frage="Und was passiert dann?"))]
    d.satz("Erklär mir die Linse", True)
    assert warte(lambda: d.mund.gesagt and d.mund.spricht.is_set())
    return d


def test_ein_neuer_satz_beendet_die_erklaerung_mitten_im_satz(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    d.verstummen()  # die Taste geht hinunter
    d.satz("Wie heisst dieser Punkt eigentlich?", True)
    fertig(d)
    assert d.mund.gesagt == ["Erstens fällt das Licht auf die Linse.", "Erledigt."]  # kein "Angehalten", kein "Mache ich danach"
    assert d.claude.auftraege[-1] == "Wie heisst dieser Punkt eigentlich?"
    assert "beim Schritt 1 von 3" in d.hirn.verlauf[0][2] and "Drittens" in d.hirn.verlauf[0][2]  # Claude weiss, wo er war
    assert not [p for p in d.buehne.post if p.get("text") == texte.T("blase.gestoppt")]


def test_kurzes_antippen_beendet_die_erklaerung_leise(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    d.verstummen()
    fertig(d)
    assert d.mund.gesagt == ["Erstens fällt das Licht auf die Linse."] and not d.beschaeftigt()


def test_solange_er_redet_wartet_die_erklaerung(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    haelt = [True]
    d.werkzeuge.hoert_zu = lambda: haelt[0]
    d.verstummen()
    time.sleep(0.6)
    assert d.beschaeftigt() and len(d.mund.gesagt) == 1
    d.mund.lies = True
    d.satz("Mach weiter", True)  # geht mit demselben Satz weiter
    haelt[0] = False
    fertig(d, 15)
    assert d.mund.gesagt[:4] == [SCHRITTE[0]["satz"], *(s["satz"] for s in SCHRITTE)]


def test_stopp_in_der_erklaerung_haelt_ganz_an(bau, monkeypatch):  # noqa: F811
    d = lektion(bau, monkeypatch)
    d.satz("Stopp", True)
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.mund.gesagt[0].startswith("Erstens") and SCHRITTE[1]["satz"] not in d.mund.gesagt


def test_was_er_vor_einer_aktion_anfing_sagt_er_zu_ende():
    s, gesagt = erklaert()
    s.stueck(" Strahl schiebt")
    s.aktion("left_click")
    s.nachricht()
    assert " ".join(gesagt) == ERKLAERT + " Der Strahl schiebt" and s.rest(ERKLAERT + " Der Strahl schiebt") == ""


def test_unterbrach_er_etwas_anderes_kommt_das_ergebnis_trotzdem():
    s, gesagt = strom()
    s.halt()
    s.stueck("Das ist der erste Satz. Das ist")
    assert gesagt == [] and s.rest("Das ist der erste Satz. Das ist alles.") == "Das ist der erste Satz. Das ist alles."


def test_solange_er_redet_bleibt_auch_die_naechste_antwort_still():
    s, gesagt = strom()
    s.hoert_zu = lambda: True
    s.halt()
    s.nachricht()
    assert s.verstummt


def reden(bau, *antworten):  # noqa: F811
    d = bau()
    d.mund = d.werkzeuge.mund = Redner()
    d.strom = d.hirn.strom = Satzstrom(lambda s: d.mund.sage(s, zeige=d.blase))
    d.werkzeuge.redet_hinein = d.unterbrach
    return d


def test_was_er_nicht_mehr_hoerte_kann_er_lesen_und_die_frage_darin_gilt_nicht(bau):  # noqa: F811
    d = reden(bau)
    d.strom.beginne()
    d.strom.stueck("Ich habe zwei Dateien gefunden.")
    d.strom.aktion("zeige")
    d.verstummen()
    d.strom.halt()
    d._ende_zeigen("fertig", "Ich habe zwei Dateien gefunden. Welche soll ich nehmen?")
    assert d.mund.gesagt == ["Ich habe zwei Dateien gefunden."] and d.buehne.post[-1]["text"].endswith("Welche soll ich nehmen?")
    assert not d.alltag._frage_kommt and not d.alltag.erwartet_antwort()


def test_waehrend_er_hineinredet_beginnt_keine_handlung(bau):  # noqa: F811
    d = reden(bau)
    haelt, ende = [True], threading.Event()
    d.werkzeuge.hoert_zu = lambda: haelt[0]
    d.arbeit = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.arbeit.start()
    d.strom.beginne()
    d.strom.stueck(ERKLAERT + " Und")
    d.verstummen()
    d.strom.aktion()
    assert d.unterbrach() and not d.redet_nur()
    fertig_ = threading.Event()

    def handle():
        with pytest.raises(werkzeuge.Gestoppt):
            d.werkzeuge.runde([at.ruf("key", True, text="ctrl+c")])
        fertig_.set()
    threading.Thread(target=handle, daemon=True).start()
    time.sleep(0.4)
    assert not d.hand.tat
    d.satz("Nimm lieber die andere", True)  # inzwischen folgte eine Aktion; sein Satz geht trotzdem vor
    assert d.stopp.is_set() and d.alltag.vorgemerkt[0][1] == "Nimm lieber die andere"
    haelt[0] = False
    assert warte(fertig_.is_set) and not d.hand.tat
    ende.set()
    fertig(d)


def test_verstummen_haelt_zuerst_den_strom_an(bau):  # noqa: F811
    d = reden(bau)
    ende = threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(5,), daemon=True)
    d.arbeit.start()
    d.strom.beginne()
    d.mund.still = lambda: d.strom.stueck(ERKLAERT + " Und noch")  # Claude schreibt genau in diesem Augenblick
    d.verstummen()
    ende.set()
    assert d.mund.gesagt == []


def test_lange_reden_loest_die_wartende_handlung_nicht_aus(bau, monkeypatch):  # noqa: F811
    d = reden(bau)
    redet = [True, True, True, False]
    d.werkzeuge.redet_hinein = lambda: redet[0] if len(redet) == 1 else redet.pop(0)
    gewartet = []
    monkeypatch.setattr(d.werkzeuge, "_warte", lambda bedingung, max_s, takt=0: gewartet.append(max_s))  # die Zeit läuft jedes Mal ab
    monkeypatch.setattr(d.werkzeuge, "_w_wische", lambda **k: gewartet.append("handlung"))
    d.werkzeuge.fuehre_aus("wische", {}, False)
    assert gewartet == [50.0, 50.0, 50.0, "handlung"]


def test_nur_angetippt_haelt_spaeter_nichts_mehr_auf(bau, monkeypatch):  # noqa: F811
    import dirigent.__main__ as haupt
    monkeypatch.setattr(haupt, "HINEIN_S", 0.05)
    d = reden(bau)
    ende = threading.Event()
    d.arbeit = threading.Thread(target=ende.wait, args=(5,), daemon=True)
    d.arbeit.start()
    d.strom.beginne()
    d.strom.stueck(ERKLAERT + " Und")
    d.verstummen()
    time.sleep(0.1)
    assert not d.unterbrach()
    ende.set()


def test_nach_dem_hineinreden_kommt_das_ergebnis_der_naechsten_runde():
    s, gesagt = erklaert()
    s.halt()
    s.nachricht()
    assert s.rest("Spotify läuft jetzt.") == "Spotify läuft jetzt."


# -- Der Strom von Claude Code (Form am 22.12. mit --include-partial-messages nachgesehen) ------------------------------------------------
def test_claude_code_spricht_waehrend_er_schreibt():
    import json

    from dirigent import abo
    gesagt, kontingent = [], []
    s = Satzstrom(gesagt.append)
    s.beginne()
    lauf = abo.Lauf(lambda t: None, strom=s, kontingent=kontingent.append)

    def kommt(**e): lauf.zeile(json.dumps(e))
    def teil(**e): kommt(type="stream_event", event=e)
    teil(type="message_start", message={})
    teil(type="content_block_start", index=0, content_block={"type": "text", "text": ""})
    for t in ("Rot ist eine warme Farbe. ", "Blau ist dagegen kühl. ", "Violett liegt dazwischen. ", "Grün ist"):
        teil(type="content_block_delta", index=0, delta={"type": "text_delta", "text": t})
    teil(type="content_block_delta", index=0, delta={"type": "neu", "x": 1})  # Unbekanntes stört nicht
    kommt(type="stream_event", event=None)
    assert gesagt == ["Rot ist eine warme Farbe.", "Blau ist dagegen kühl.", "Violett liegt dazwischen."] and s.redet_nur
    kommt(type="rate_limit_event", rate_limit_info={"status": "allowed"})
    kommt(type="result", subtype="success", result="Rot ist eine warme Farbe. Blau ist dagegen kühl. Violett liegt dazwischen. Grün ist frisch.")
    assert kontingent == [{"status": "allowed"}] and s.rest(lauf.ende["result"]) == "Grün ist frisch."


def test_aeltere_fassung_ohne_teile_wird_erkannt():
    from dirigent import abo
    assert abo.teile_unbekannt("error: unknown option '--include-partial-messages'")
    assert not abo.teile_unbekannt("error: unknown option '--effort'") and not abo.strom_unbekannt("error: unknown option '--include-partial-messages'")


def test_ein_harter_absturz_hinterlaesst_eine_spur(tmp_path):
    import subprocess
    e = subprocess.run([sys.executable, "-c", "import sys, pathlib, faulthandler\nfrom dirigent.__main__ import absturzspur\n"
                        "absturzspur(pathlib.Path(sys.argv[1]))\nfaulthandler._sigsegv()", str(tmp_path)],
                       cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=60)
    assert e.returncode != 0 and "most recent call first" in (tmp_path / "absturz.txt").read_text(encoding="utf-8")
