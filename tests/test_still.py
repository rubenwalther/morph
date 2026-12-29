"""Still seit dem Kreuz an ihm (going_away.Silence): Wer ihn mit dem Kreuz wegschickt, will nichts mehr hören, auch keinen Satz dazu, und er hört nur noch auf seinen Namen und die
Sprechtaste. Denken und arbeiten darf er im Rand weiter; was er sonst gesagt hätte, schreibt er kurz hin. Gerufen ist alles wie vorher."""
import threading
import time
from types import SimpleNamespace as N

import pytest

from morph.audio import voice
from morph.common import texts
from morph.brain.sentence_stream import SentenceStream
from morph.overlay.going_away import WHAT_DID_YOU_SAY, Silence
from morph.language.understanding import norm
from test_alltag import antwort, blasen, fertig, sagen
from test_alltag import bau as buero  # noqa: F401
from test_bildschirme import d as d_zwei  # noqa: F401
from test_bildschirme import zwei  # noqa: F401
from test_weggehen import d, geklickt, zuletzt  # noqa: F401

LANG = "Die Rechnung vom Oktober ist um 40 Franken höher als sonst. " + " ".join(f"Das ist Punkt {i} der Begründung, und er zählt mit." for i in range(1, 9))


class Stimme(voice.Voice):
    """Der echte Mund ohne Fäden und Lautsprecher: Was er sagt, tönt, bis man ihn still macht."""
    def __init__(self):
        self.is_on, self.said, self.gestillt, self.speaking, self.sounding = True, [], 0, threading.Event(), threading.Event()

    def say(self, text, show=None, voice=""):
        if self.muted or not self.is_on:
            return (show or self.on_muted)(text.strip())
        self.said.append(text)
        (show or (lambda t: None))(text)

    def silence(self):
        self.gestillt += 1
        self.speaking.clear()
        self.sounding.clear()


@pytest.fixture
def s(d):  # noqa: F811
    d.voice = d.tools.voice = d.approval_card.voice = Stimme()
    d.stream = SentenceStream(d._claude_says)
    d.connect_voice()
    d.config["ohr"]["immer_zuhoeren"] = True
    return d


def gezeigt(d): return [p for p in d.stage.post if p["art"] == "sage" and p.get("text")]  # noqa: F811
def hoert(d, *saetze): return sagen(d, *saetze, taste=False)  # noqa: F811


def test_mitten_im_satz_ist_er_sofort_still_und_sagt_nichts_dazu(s):
    s.voice.speaking.set()
    s.voice.sounding.set()
    geklickt(s)
    assert s.voice.gestillt and not s.voice.speaking.is_set() and s.voice.said == [] and gezeigt(s) == [] and zuletzt(s)["wie"] == "weg"
    s.reply("Das Fenster ist jetzt zu.")
    assert s.voice.said == [] and [p["text"] for p in gezeigt(s)] == ["Das Fenster ist jetzt zu."] and gezeigt(s)[0]["lesen"]  # geschrieben, einmal


@pytest.mark.parametrize("ruf", ["Name", "Name und Auftrag", "Taste"])
def test_nur_sein_name_und_die_taste_holen_ihn_und_danach_ist_alles_wie_vorher(s, ruf):
    s.config["ohr"]["modus"] = "immer"
    s._check_edge()
    geklickt(s)
    s._check_edge()
    hoert(s, "Räum bitte den Schreibtisch auf", "Ja, mach das", "Öffne Spotify")
    assert s.claude.auftraege == [] and s.apps.auf == [] and gezeigt(s) == [] and s.quiet.is_on and s.ear.listening.is_set()  # das Ohr bleibt offen, sonst hörte er seinen Namen nicht
    assert [p["an"] for p in s.stage.post if p["art"] == "rand"] == [True, False] and s.always_listens() and not s.hears_everything()
    sagen(s, {"Name": "Morph", "Name und Auftrag": "Morph, was ist eine Primzahl", "Taste": "Was ist eine Primzahl"}[ruf], taste=ruf == "Taste")
    s._check_edge()
    assert not s.quiet.is_on and not zuletzt(s)["an"] and not s.tools._is_small and s.hears_everything() and [p["an"] for p in s.stage.post if p["art"] == "rand"][-1]
    assert (ruf == "Name") == (s.claude.auftraege == []) and (ruf == "Name" or s.voice.said == ["Erledigt."])
    davor = len(s.claude.auftraege)
    hoert(s, "Such mir einen Zug nach Bern")
    assert len(s.claude.auftraege) == davor + 1


def test_kein_nachhoeren_nach_einer_rueckfrage(s):
    s.claude.antworten = [antwort("Nach Art oder nach Datum?")]
    s.claude.warte = threading.Event()
    s.take_sentence("Sortier die Downloads", True)
    geklickt(s)  # während er arbeitet
    s.claude.warte.set()
    fertig(s)
    assert s._awake_until == 0 and s.figure.state() == "idle" and s.voice.said == [] and "Nach Art oder nach Datum?" in blasen(s)
    hoert(s, "Nach Datum")
    assert len(s.claude.auftraege) == 1
    hoert(s, "Morph, nach Datum")
    assert len(s.claude.auftraege) == 2 and not s.quiet.is_on


def test_ein_offenes_angebot_gilt_nicht_mehr(s):
    sagen(s, "Kannst du immer zuhören?")
    assert s.everyday.offer is not None
    geklickt(s)
    hoert(s, "Ja", "Ja, mach")
    assert s.everyday.offer is None and not s.always_listens() and s.quiet.is_on


def test_was_im_rand_fertig_wird_schreibt_er_hin_das_wichtigste_zuerst(s):
    geklickt(s)
    s.reply("Kurz gesagt.")
    assert gezeigt(s)[-1]["text"] == "Kurz gesagt."
    s.reply(LANG)
    kurz = gezeigt(s)[-1]["text"]
    assert kurz.startswith("Die Rechnung vom Oktober ist um 40 Franken höher als sonst.") and kurz.endswith("Den Rest sage ich, wenn Sie mich rufen.") and len(kurz) < 260 and s.voice.said == []
    hoert(s, "Morph, was hast du gesagt?")
    assert s.voice.said == [LANG] and s.claude.auftraege == [] and not s.quiet.is_on  # jetzt laut, und ganz
    hoert(s, "Morph, was hast du gesagt?")
    assert len(s.claude.auftraege) == 1  # das weiss danach wieder Claude


def test_mitten_in_einer_antwort_steht_am_schluss_die_ganze_da(s):
    s.stream.start_task(True)
    s.stream.add_text("Erstens ist sie teurer. Zweitens kommt sie später. Drittens fehlt die Beilage. Und")
    assert len(s.voice.said) == 3
    geklickt(s)
    s.stream.add_text(" das war es. Nochmals: Sie ist teurer.")
    s._show_end("fertig", "Erstens ist sie teurer. Zweitens kommt sie später.")
    assert len(s.voice.said) == 3 and gezeigt(s)[-1]["text"] == "Erstens ist sie teurer. Zweitens kommt sie später."


def test_was_er_nur_nebenbei_zeigt_holt_ihn_nicht_hervor_ein_fehler_schon(s):
    geklickt(s)
    s.bubble("Okay.")
    s._only_show("Spotify ist offen.")
    assert gezeigt(s) == []
    s._show_end("fehler", "Das Fenster ist gesperrt.")
    assert [(p["text"], p.get("rot")) for p in gezeigt(s)] == [("Das Fenster ist gesperrt.", True)] and s.voice.said == []


def test_eine_karte_gilt_wie_immer_und_wird_nur_nicht_vorgelesen(s):
    ergebnis = []
    geklickt(s)
    faden = threading.Thread(target=lambda: ergebnis.append(s.approval_card.ask("Soll ich das abschicken?", "An: Tim", "Hallo")))
    faden.start()
    ende = time.monotonic() + 3
    while not (s.approval_card.open and [p for p in s.stage.post if p["art"] == "karte"]) and time.monotonic() < ende:
        time.sleep(0.01)
    time.sleep(0.1)
    assert s.voice.said == [] and gezeigt(s) == [] and s.figure.state() == "confirm"
    s.card_mail.put(("abschicken", True, 0.0))  # der Knopf, oder zweimal die Taste
    faden.join(5)
    assert ergebnis and ergebnis[0] and s.voice.said == [] and s.quiet.is_on


def test_mitten_in_einer_erklaerung_liest_man_weiter(s):
    """Die Tafel bleibt, sein Satz steht darunter, und jeder Schritt wartet so lange, wie man zum Lesen braucht."""
    w, satz = s.tools, "Der Bremsweg wächst mit dem Quadrat der Geschwindigkeit."
    s.voice.speaking.set()
    start, dauer = time.monotonic(), []
    faden = threading.Thread(target=lambda: (w._speak_once(satz, 0.0), dauer.append(time.monotonic() - start)))
    faden.start()
    time.sleep(0.2)
    geklickt(s)
    faden.join(10)
    from morph.tools.lessons import READING_S
    assert dauer and dauer[0] >= len(satz) * READING_S - 0.1 and s.voice.said == [satz]
    w._speak_once("Und jetzt doppelt so schnell.", 0.0)
    assert s.voice.said == [satz] and gezeigt(s)[-1]["text"] == "Und jetzt doppelt so schnell."


def test_waehrend_helfer_arbeiten_laufen_sie_weiter(s):
    lief = threading.Event()
    s.work = threading.Thread(target=lief.wait, daemon=True)
    s.work.start()
    geklickt(s)
    assert s.is_busy() and not s.stop.is_set()
    s._show_end("fertig", "Alle drei Helfer sind fertig.")
    lief.set()
    assert s.voice.said == [] and gezeigt(s)[-1]["text"] == "Alle drei Helfer sind fertig."


def test_stopp_haelt_ihn_auch_im_rand_an_aber_nur_wenn_er_etwas_tut(s):
    geklickt(s)
    hoert(s, "Stopp")
    assert not s.stop.is_set() and gezeigt(s) == []
    s.claude.warte = threading.Event()
    s._speak_again()
    s.take_sentence("Sortier die Downloads", True)
    geklickt(s)
    s.take_sentence("Stopp", False)
    assert s.stop.is_set() and s.quiet.is_on and s.voice.said == [] and gezeigt(s)[-1]["text"] == "Gestoppt"
    s.claude.warte.set()
    fertig(s)


def test_zweimal_schnell_geklickt_ist_einmal(s):
    geklickt(s)
    ort = s.tools._away
    geklickt(s)
    assert s.tools._away == ort and s.quiet.is_on and zuletzt(s)["wie"] == "weg"
    hoert(s, "Morph")
    assert not s.quiet.is_on and not zuletzt(s)["an"]


def test_der_name_gleich_nach_dem_klick_gewinnt(s):
    for _ in range(25):
        faden = threading.Thread(target=geklickt, args=(s,))
        faden.start()
        ende = time.monotonic() + 2
        while not s.quiet.is_on and time.monotonic() < ende:
            pass
        s.take_sentence("Morph", False)
        faden.join(5)
        assert not s.quiet.is_on and not zuletzt(s)["an"] and not s.tools._is_small


def test_was_er_vor_dem_klick_noch_sagte_tut_er_still(s):
    """Er sagt etwas, klickt aufs Kreuz, und erst dann ist der Satz erkannt: Der Klick kam später, also bleibt er still."""
    s.ear.began_at = {7: time.monotonic() - 2}
    s._sentence_number = 7
    geklickt(s)
    s._handle_sentence("Morph, was ist eine Primzahl", False)
    fertig(s)
    assert len(s.claude.auftraege) == 1 and s.quiet.is_on and s.voice.said == [] and "Erledigt." in blasen(s)
    s._handle_sentence("Morph", False)
    assert s.quiet.is_on


def test_vorgemerktes_kommt_dran_und_weckt_ihn_nicht(s):
    s.claude.warte = threading.Event()
    s.take_sentence("Sortier die Downloads", True)
    s.take_sentence("Morph, und danach such einen Zug nach Bern", False)
    geklickt(s)
    s.claude.warte.set()
    fertig(s)
    assert len(s.claude.auftraege) == 2 and s.quiet.is_on and s.voice.said == []


def test_an_der_kuppe_geklickt_oder_herausgezogen_ist_gerufen(s, monkeypatch, tmp_path):
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    geklickt(s)
    s.controls._come_out({})
    assert not s.quiet.is_on
    geklickt(s)
    s.controls._placed({"wo": [.5, .5]})
    assert not s.quiet.is_on and not zuletzt(s)["an"]


def test_gesprochen_geh_weg_und_die_anderen_kreuze_lassen_ihn_reden(s):
    sagen(s, "Geh weg")
    assert zuletzt(s)["wie"] == "weg" and not s.quiet.is_on
    s.reply("Fertig sortiert.")
    assert s.voice.said == ["Fertig sortiert."]
    s.controls._board({"nrn": ["f1"]})
    s.controls._bubble({})
    assert not s.quiet.is_on


def test_gemerkt_ist_nichts():
    """Ein neuer Start beginnt nie still."""
    assert not Silence().is_on
    uhr = [0.0]
    m = Silence(lambda: uhr[0])
    m.main_point(LANG)
    uhr[0] = m.FRISCH_S + 1
    assert m.take() == ""


def test_ein_einziger_endloser_satz_wird_gekuerzt():
    kurz = Silence().main_point("und dann " * 60)
    assert "…" in kurz and len(kurz) < 260
    texts.set_language("en")
    try:
        assert Silence().main_point(LANG).endswith("Call me and I'll tell you the rest.")
    finally:
        texts.set_language("de")


@pytest.mark.parametrize("satz", ["Was hast du gesagt?", "Was hast du eben geschrieben?", "Und der Rest?", "Sag mir den Rest", "What did you say?", "What was that?", "Tell me the rest"])
def test_so_fragt_man_nach(satz):
    assert WHAT_DID_YOU_SAY.match(norm(satz))


@pytest.mark.parametrize("satz", ["Was hast du gesagt, als Tim fragte?", "Was war das für ein Film?", "Räum den Rest auf", "Was hast du gelöscht?"])
def test_das_fragt_etwas_anderes(satz):
    assert not WHAT_DID_YOU_SAY.match(norm(satz))
