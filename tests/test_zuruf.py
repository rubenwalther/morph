"""Was der Nutzer während der Arbeit sagt, gilt dieser Arbeit; und beim Erklären hat das Steuer, wer mitredet (Rückmeldung zum ersten Test von Version 8)."""
import threading
import time

import pytest

import attrappen as at
from morph.tools import errors, lessons
from morph.tasks.habits import interjection_kind
from morph.common.event_log import place_of
from morph.language.understanding import colour_command, norm, understand
from test_alltag import bau, fertig  # noqa: F401
from test_tafel_aendern import LISTE, MERKE, NETZ, da, feld, gesendet
from test_tor import bau as tor

TURBINE = {"form": "modell", "name": "werk", "text": "Triebwerk", "teile": [{"art": "zylinder", "punkte": [[0, 0, 0], [1, 0, 0]], "r": 1, "text": "Fan"}, {"art": "zylinder", "punkte": [[2, 0, 0], [3, 0, 0]], "r": 1, "text": "Welle"},
                                                                          {"art": "zylinder", "punkte": [[4, 0, 0], [5, 0, 0]], "r": 1, "text": "Turbine"}]}


@pytest.mark.parametrize(("satz", "wie"), [("Schneller!", "eile"), ("Kannst du das bitte schneller machen?", "eile"), ("Das dauert zu lange", "eile"), ("Hurry up", "eile"), ("Spiel das Video schneller ab", ""), ("Wie lange dauert das?", ""),
                                           ("Nein, die andere", "anders"), ("Mach es bitte anders", "anders"), ("Nimm lieber die blaue", "anders"), ("Nicht so, weiter links", "anders"), ("Öffne Spotify", ""),
                                           ("Schreib Tom, dass ich es doch nicht schaffe", ""), ("Such mir ein anderes Lied", "")])
def test_was_ein_zuruf_meint(satz, wie):
    assert interjection_kind(satz) == wie


def arbeitet(bau):  # noqa: F811
    d = bau()
    d.tools.user.interjections, d.tools.user.wants_it_fast = d.everyday.interjections, d.in_a_hurry
    ende = threading.Event()
    d.work = threading.Thread(target=ende.wait, args=(8,), daemon=True)
    d.work.start()
    return d, ende


def text(e):
    return e["content"] if isinstance(e["content"], str) else " ".join(b.get("text", "") for b in e["content"])


def test_schneller_gilt_dem_laufenden_auftrag(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.take_sentence("Morph, schneller!", False)
    assert d.in_a_hurry() and not d.everyday.noted and d.voice.said == [] and not d.stop.is_set()
    e = d.tools.run_round([at.ruf("wische")])[0]
    assert f"[Zuruf {d.tools.interjection_code}]" in text(e) and "schneller" in text(e)
    assert "Zuruf" not in text(d.tools.run_round([at.ruf("wische")])[0])  # nur einmal
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


def test_ein_satz_dazu_kommt_mit_dem_naechsten_ergebnis_und_nicht_nochmals(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d._task_with_key = True
    d.take_sentence("Morph, auf dem linken Bildschirm", False)
    assert d.voice.said == [] and len(d.everyday.noted) == 1
    e = d.tools.run_round([at.ruf("wische")])[0]
    assert "«auf dem linken Bildschirm»" in text(e) and d.everyday.noted == [] and d._task_with_key is False
    ende.set()
    fertig(d)
    assert d.claude.auftraege == []


def test_eine_frage_mitten_hinein_beantwortet_er_sofort_ein_auftrag_dazu_nicht(bau):  # noqa: F811
    from morph.brain.sentence_stream import SentenceStream
    d, ende = arbeitet(bau)
    d.stream = SentenceStream(lambda s: None)
    d.take_sentence("Morph, wie viele hast du schon geschafft?", True)
    assert "Fragt er etwas, antworten Sie gleich" in text(d.tools.run_round([at.ruf("wische")])[0]) and d.stream.answer_expected
    d.stream.start_task()
    d.take_sentence("Morph, nimm auch die vom November", True)
    assert "Fragt er" not in text(d.tools.run_round([at.ruf("wische")])[0]) and not d.stream.answer_expected
    ende.set()


def test_kommt_kein_werkzeug_mehr_ist_der_satz_gleich_danach_dran(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.take_sentence("Fass die Vorlesung zusammen", True)
    ende.set()
    fertig(d)
    assert d.claude.auftraege == ["Fass die Vorlesung zusammen"]


def test_beim_durchsprechen_und_lernen_kommt_nichts_hinein(bau):  # noqa: F811
    d, ende = arbeitet(bau)
    d.take_sentence("Nimm auch den Ordner Rechnungen", True)
    d.tools.task.teaches_routine = "Rechnung"
    assert d.everyday.interjections() == [] and len(d.everyday.noted) == 1
    ende.set()


def test_nein_mit_weckwort_gilt_dem_laufenden_auftrag_und_beim_lernen_kommt_es_gleich_dran(bau):  # noqa: F811
    """Beendet wird nur mit einem klaren Stopp: Claude hört die Berichtigung, bevor er noch etwas tut (test_maus_pause.py). Wo ihn mitten im Auftrag kein Satz erreicht, beginnt er damit neu."""
    d, ende = arbeitet(bau)
    d.tools.first_tool = "oeffne"  # er hat schon etwas getan
    d.take_sentence("Morph, nein, nimm die andere", False)
    assert not d.stop.is_set() and d.tools._interjection_first and "nimm die andere" in d.everyday.noted[0][1]
    d.tools.task.teaches_routine = "Rechnung"
    d.take_sentence("Morph, nein, nimm die dritte", False)
    assert d.stop.is_set() and "nimm die dritte" in d.everyday.noted[0][1]
    ende.set()


class Redner:
    is_on, muted, shows_along = True, False, True

    def __init__(self):
        self.said, self.speaking = [], threading.Event()

    def say(self, satz, show=None):
        self.said.append(satz)

    def silence(self):
        pass

    def prepare(self, satz):
        pass


def lektion(monkeypatch, schritte, frage_s=0.3):
    monkeypatch.setattr(lessons, "ASK_AFTER_S", frage_s)
    monkeypatch.setattr(lessons, "READING_S", 0.001)
    w = tor()
    w.voice = Redner()
    w.gefragt = []
    w.speech.ask_to_go_on = lambda: w.gefragt.append(time.monotonic())
    monkeypatch.setattr(w, "_speak_once", lambda satz, m: (w.voice.say(satz), time.sleep(0.05), not w.interrupted.is_set())[2])
    faden = threading.Thread(target=lambda: w.run_round([at.ruf("erklaere", schritte=schritte, frage="Klar?")]), daemon=True)
    return w, faden


def warte(b, s=5):
    bis = time.monotonic() + s
    while not b() and time.monotonic() < bis:
        time.sleep(0.005)
    return b()


def test_wer_mitredet_hat_das_steuer(monkeypatch):
    w, faden = lektion(monkeypatch, [{"satz": "Das ist das Triebwerk.", "formen": [TURBINE]}, {"satz": "Vorne sitzt der Fan."}, {"satz": "Hinten die Turbine."}])
    faden.start()
    assert warte(lambda: w.voice.said)
    w.linger()
    w.change_model("drehe")
    assert warte(lambda: w.gefragt) and w.voice.said == ["Das ist das Triebwerk."]  # er wartet und fragt einmal
    time.sleep(0.5)
    assert len(w.gefragt) == 1 and faden.is_alive()
    assert w.go_on()
    faden.join(5)
    assert w.voice.said == ["Das ist das Triebwerk.", "Vorne sitzt der Fan.", "Hinten die Turbine."]


def test_redet_er_nicht_hinein_laeuft_alles_durch(monkeypatch):
    w, faden = lektion(monkeypatch, [{"satz": "Eins."}, {"satz": "Zwei."}])
    faden.start()
    faden.join(5)
    assert w.voice.said == ["Eins.", "Zwei."] and not w.gefragt and not w.go_on()


def test_zoom_auf_ein_teil_bringt_die_schritte_nicht_durcheinander(monkeypatch):
    """Die Nummer des Teils überschrieb die Nummer des Schritts: falscher Satz oder "list index out of range"."""
    saetze = ["Das ist das Triebwerk.", "Hinten sitzt die Turbine.", "Vorne der Fan."]
    w, faden = lektion(monkeypatch, [{"satz": saetze[0], "formen": [TURBINE]}, {"satz": saetze[1], "hebe": [{"name": "werk", "hervor": ["Turbine"], "zoom": True}]}, {"satz": saetze[2], "hebe": [{"name": "werk", "hervor": ["Fan"], "zoom": True}]}])
    faden.start()
    faden.join(8)
    assert w.voice.said == saetze


def test_ohne_antwort_endet_die_erklaerung_leise(monkeypatch):
    monkeypatch.setattr(lessons, "GIVE_UP_AFTER_S", 0.2)
    w, faden = lektion(monkeypatch, [{"satz": "Eins."}, {"satz": "Zwei."}], 0.1)
    w.speech.end_quietly = w.stop.set
    faden = threading.Thread(target=lambda: pytest.raises(errors.Stopped, w.run_round, [at.ruf("erklaere", schritte=[{"satz": "Eins."}, {"satz": "Zwei."}], frage="Klar?")]), daemon=True)
    faden.start()
    assert warte(lambda: w.voice.said)
    w.linger()
    faden.join(5)
    assert not faden.is_alive() and w.voice.said == ["Eins."]


def test_die_stelle_eines_fehlers_steht_im_protokoll():
    try:
        [][1]
    except IndexError as e:
        assert place_of(e).startswith("test_zuruf.py:")


@pytest.mark.parametrize(("satz", "was"), [("Mach den Hefe-Teil rot bitte", ("hefe teil", "rot")), ("Kannst du bitte die Liste blau machen", ("liste", "blau")), ("Paint the box green", ("box", "mint")), ("Mach das Licht aus", None), ("Mach den Text fett", None)])
def test_farbe_als_fester_befehl(satz, was):
    assert colour_command(norm(satz)) == was


@pytest.mark.parametrize(("was", "name"), [("hefe", "ablauf"), ("hefe teil", "ablauf"), ("zutaten", "zutaten"), ("hefe braucht wärme", "merke")])
def test_nur_das_genannte_wird_gefaerbt_und_alles_bleibt_an_seinem_ort(was, name):
    w = tor()
    w._w_zeichne([{"form": "tafel", "text": "Brot"}, NETZ, MERKE, LISTE])
    vorher = da(w)
    w.stage.post.clear()
    assert w.can_colour(was) and w.colour(was, "rot")
    nachher = da(w)
    assert {n: feld(f) for n, f in nachher.items()} == {n: feld(f) for n, f in vorher.items()} and not gesendet(w, "wischen")
    f = nachher[name]
    assert [k.get("farbe") for k in f["kaesten"]] == ["rot", None] if name == "ablauf" else f["farbe"] == "rot"
    assert [n for n in nachher if nachher[n]["nr"] != vorher[n]["nr"]] == [name]


def test_ein_teil_des_modells_wird_gefaerbt():
    w = tor()
    w._w_zeichne([TURBINE])
    assert w.colour("turbine", "rot") and [t.get("farbe") for t in da(w)["werk"]["teile"]] == [None, None, "rot"]
    assert not w.can_colour("spotify") and not w.colour("spotify", "rot")


@pytest.mark.parametrize("satz", ["Welches Mikrofon benutzt du gerade?", "Über welches Mikrofon hörst du mich?", "Was für ein Mikrofon ist das?", "Which microphone are you using right now?"])
def test_nach_dem_mikrofon_fragt_man_verschieden(satz):
    assert understand(satz).kind == "mikrofon" and understand("Welches Mikrofon soll ich kaufen?").kind == "frei"


def test_wisch_das_bild_weg_braucht_kein_claude():
    assert understand("Wisch, die Karte weg.").kind == "wischen" and understand("Wisch die Karte von Tom weg").kind == "frei"


def test_mach_die_hefe_rot_geht_ohne_claude(bau):  # noqa: F811
    d = bau()
    d.tools.new_image()
    d.tools._w_zeichne([{"form": "tafel", "text": "Brot"}, NETZ, MERKE])
    d.take_sentence("Mach die Hefe rot", True)
    fertig(d)
    assert d.claude.auftraege == [] and da(d.tools)["ablauf"]["kaesten"][0]["farbe"] == "rot"
    d.take_sentence("Mach den Ordner rot", True)
    fertig(d)
    assert d.claude.auftraege == ["Mach den Ordner rot"]


@pytest.mark.parametrize("antwort", ["Weiter", "Ja", "Ja, mach weiter"])
def test_auf_weiter_genuegt_ein_ja_ohne_taste(bau, monkeypatch, antwort):  # noqa: F811
    monkeypatch.setattr(lessons, "ASK_AFTER_S", 0.1)
    d = bau()
    d.voice = d.tools.voice = Redner()
    d.tools.speech.ask_to_go_on, d.tools.speech.end_quietly = d.everyday.ask_to_go_on, d.stop_quietly
    w = d.tools
    w.new_image()
    monkeypatch.setattr(w, "_speak_once", lambda satz, m: (w.voice.say(satz), time.sleep(0.5))[1] is None)  # long enough to talk into
    d.work = threading.Thread(target=lambda: w.run_round([at.ruf("erklaere", schritte=[{"satz": "Eins.", "formen": [TURBINE]}, {"satz": "Zwei."}], frage="Klar?")]), daemon=True)
    d.work.start()
    assert warte(lambda: "Eins." in d.voice.said)
    d.take_sentence("Dreh es", True)
    assert warte(lambda: "Weiter?" in d.voice.said) and "Zwei." not in d.voice.said
    d.everyday.voice_done()
    d._awake_until = time.monotonic() + 5
    d.take_sentence(antwort, False)
    d.work.join(5)
    assert not d.work.is_alive() and d.voice.said[-1] == "Zwei." and d.claude.auftraege == []


def erklaert(w, *schritte, **mehr):
    w.voice = Redner()
    w._speak_once = lambda satz, m: True
    return text(w.run_round([at.ruf("erklaere", schritte=list(schritte), frage="Klar?", **mehr)])[0])


def test_eine_rueckfrage_bleibt_an_derselben_tafel():
    w = tor()
    erklaert(w, {"satz": "So geht Brot.", "formen": [NETZ]}, {"satz": "Das merken.", "formen": [MERKE]}, titel="Brot")
    vorher = da(w)
    w.stage.post.clear()
    w.wipe_passing("Und was macht die Hefe genau?")
    erklaert(w, {"satz": "Sie macht Gas.", "hebe": [{"name": "ablauf"}]}, {"satz": "Dazu braucht sie das.", "formen": [LISTE]}, titel="Hefe")
    nachher = da(w)
    assert not gesendet(w, "wischen") and feld(nachher["tafel"]) == feld(vorher["tafel"])
    assert gesendet(w, "verlege") and not gesendet(w, "zeichne")[1:]  # was dasteht, macht Platz: Es gleitet, neu gezeichnet wird es nicht
    assert all(nachher[n]["gr"] > 0.8 * vorher[n]["gr"] for n in vorher if n != "tafel")  # und bleibt so gut zu lesen
    assert "zutaten" in nachher and gesendet(w, "hebe")[0]["ziele"][0]["name"] == "ablauf"


@pytest.mark.parametrize(("satz", "weiter"), [("Erklär mir das genauer", True), ("Erklär mir die Hefe", True), ("Und warum?", True), ("Erkläre mir bitte die Mitose", False), ("Explain photosynthesis", False), ("Wie funktioniert ein Motor?", False)])
def test_ob_eine_erklaerung_weitergeht_oder_neu_beginnt(satz, weiter):
    w = tor()
    w._w_zeichne([NETZ])
    w.wipe_passing(satz)
    assert w._about_board is weiter


def test_ein_neues_thema_beginnt_auf_leerer_tafel():
    w = tor()
    erklaert(w, {"satz": "So geht Brot.", "formen": [NETZ]}, titel="Brot")
    w.wipe_passing("Erklär mir die Französische Revolution")
    erklaert(w, {"satz": "Es begann 1789.", "formen": [{"form": "kasten", "name": "beginn", "text": "1789"}]}, titel="Revolution")
    assert "ablauf" not in da(w) and "beginn" in da(w)


def test_ist_die_tafel_voll_kommt_das_gezeigte_mit():
    w = tor()
    viele = [{"form": "liste", "name": f"l{i}", "text": f"Liste {i}", "eintraege": ["eins", "zwei", "drei"]} for i in range(5)]
    erklaert(w, {"satz": "Alles.", "formen": viele[:3]}, {"satz": "Mehr.", "formen": viele[3:]}, titel="Voll")
    w.wipe_passing("Und was heisst das zweite dort?")
    erklaert(w, {"satz": "Das hier.", "hebe": [{"name": "l1"}], "formen": [MERKE]}, titel="Zwei")
    assert {"l1", "merke"} <= set(da(w)) and "l3" not in da(w)


# -- er fällt niemandem ins Wort ------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("satz", "wie"), [("Dreh es langsamer", "langsamer"), ("Drehe es schneller", "schneller"), ("Dreh das Modell bitte viel schneller", "viel schneller"), ("Es dreht sich zu schnell", "langsamer"),
                                           ("Dreh es nicht so schnell", "langsamer"), ("Kannst du es etwas langsamer drehen?", "langsamer"), ("Dreh es normal", "normal"), ("Spin it much slower", "viel langsamer"), ("Dreh es", "")])
def test_wie_schnell_es_sich_dreht(satz, wie):
    b = understand(satz)
    assert (b.kind, b.parts) == ("raum", ("drehe", wie)) and understand("Dreh die Musik langsamer").kind == "frei"


def test_das_drehtempo_bleibt_und_ein_blosses_langsamer_genuegt(bau):  # noqa: F811
    d = bau()
    w = d.tools
    w.new_image()
    w._w_zeichne([TURBINE])
    d.take_sentence("Langsamer", True)  # noch hat sich nichts gedreht: gewöhnlicher Satz
    fertig(d)
    assert d.claude.auftraege == ["Langsamer"]
    w._w_zeichne([TURBINE])
    vorher = len(d.claude.auftraege)
    for s in ("Dreh es", "Langsamer", "Dreh es viel langsamer", "Noch langsamer bitte"):
        d.take_sentence(s, True)
    dreh = [p.get("tempo") for p in w.stage.post if p.get("drehe")]
    assert dreh == [None, 0.62, 0.25, 0.2] and da(w)["werk"]["tempo"] == 0.2 and len(d.claude.auftraege) == vorher
    d.take_sentence("Dreh es normal schnell", True)
    assert da(w)["werk"]["tempo"] == 1.0


class Ohr:
    def __init__(self):
        self.recognising_key, self.listening, self._recording, self._number, self.began_at, self._on_the_way = threading.Event(), threading.Event(), None, 0, {}, 0
        self.listening.set()

    def is_recording(self, nr):
        return self._recording == nr

    def talking(self):
        return self._recording is not None


def hoert(bau):  # noqa: F811
    d = bau()
    d.voice = d.tools.voice = Redner()
    d.ear = Ohr()
    return d


def test_faellt_sein_name_ist_er_mitten_im_satz_still_und_bleibt_es(bau):  # noqa: F811
    d = hoert(bau)
    stille = []
    d.voice.silence = lambda: stille.append(1)
    d.voice.speaking.set()
    d.ear._recording = 7
    assert not d.called("Ja das finde ich auch", 7, False) and not d.user_is_talking()
    assert d.called("Morph, was heisst", 7, False) and stille and d.user_is_talking()
    assert d.called("Morph, was heisst das", 7, False) and len(stille) == 1
    d.ear._recording = None  # fertig geredet
    assert not d.user_is_talking()


def test_aus_dem_lautsprecher_gilt_sein_name_auch_hinten_ausser_er_sagte_ihn_selbst(bau):  # noqa: F811
    d = hoert(bau)
    d.voice.speaking.set()
    d.ear._recording = 3
    d.voice.said = [(time.monotonic(), "Die Hefe macht Gas.")]
    assert d.called("die Hefe macht Gas Morph was", 3, True) and not hoert(bau).called("die Hefe macht Gas Morph was", 3, False)
    e = hoert(bau)
    e.ear._recording = 3
    e.voice.said = [(time.monotonic(), "Sagen Sie einfach Morph, stopp.")]
    assert not e.called("sagen Sie einfach Morph stopp", 3, True)


def test_waehrend_einer_karte_entscheidet_nur_der_ganze_satz(bau):  # noqa: F811
    d = hoert(bau)
    d.ear._recording = 3
    d.approval_card.open = True
    assert not d.called("Morph, was", 3, False) and not d.user_is_talking()


def test_nach_dem_namen_allein_wartet_er_auf_den_satz(bau):  # noqa: F811
    d = hoert(bau)
    d.take_sentence("Morph", False)
    assert d.user_is_talking()
    d.take_sentence("Dreh es", False)
    assert not d.user_is_talking()
    fertig(d)


def test_der_satz_nach_seinem_namen_gilt_auch_wenn_er_davor_selbst_zu_hoeren_war(bau):  # noqa: F811
    d = hoert(bau)
    d._speaking_number = d._sentence_number = 5
    d.take_sentence("und die Hefe macht Gas Morph, was heisst das genau", False, own=True, number=5)
    fertig(d)
    assert d.claude.auftraege == ["was heisst das genau"]


def test_der_mund_laesst_ausreden_und_sagt_es_danach(monkeypatch):
    from types import SimpleNamespace as N

    from morph.audio import voice
    m = voice.Voice("", None, N(has_room_for=lambda n: False), on=True)
    laut, redet, gezeigt = [], [True], []
    m._windows = lambda satz, round_number, on_start=lambda: None: (on_start(), laut.append(satz))
    m.must_wait = lambda: redet[0]
    m.say("Der Bericht ist fertig.", show=gezeigt.append)
    assert warte(lambda: gezeigt) and not laut  # zu lesen ist es schon
    redet[0] = False
    assert warte(lambda: laut) and gezeigt == ["Der Bericht ist fertig."]
    redet[0] = True
    m.say("Das hört niemand mehr.")
    time.sleep(0.1)
    m.silence()
    redet[0] = False
    time.sleep(0.2)
    assert len(laut) == 1


def test_wartet_sein_satz_noch_ist_es_nicht_die_eigene_stimme(bau):  # noqa: F811
    d = bau("immer")
    d.voice = d.tools.voice = Redner()
    d.voice.speaking.set()
    d.take_sentence("Fass bitte die Vorlesung zusammen", False)
    assert d.claude.auftraege == []
    d.voice.is_waiting = True
    d.take_sentence("Fass bitte die Vorlesung zusammen", False)
    fertig(d)
    assert d.claude.auftraege == ["Fass bitte die Vorlesung zusammen"]


def test_das_ohr_horcht_schon_mitten_im_satz_auf_seinen_namen(monkeypatch):
    import test_schnellstart as s
    rufe = []
    echt = s.hearing.Ear

    class Horcht(echt):
        def __init__(self, *a, **kw):
            super().__init__(*a, **kw)
            self.may_interrupt, self.on_name = lambda: True, lambda text, nr, hall: rufe.append((self._clock.t, text, nr, hall)) or len(rufe) > 1

        def _along(self, *a):
            super()._along(*a)
            if (job := self._name_job) is not None:
                self._name_job = None
                self._recognise_name(job)
    monkeypatch.setattr(s.hearing, "Ear", Horcht)
    s.ohr_mit([(0.05, False)] * 100 + s.STILL)
    assert len(rufe) == 2 and rufe[0][0] - 500.0 < 0.7 and rufe[1][0] - rufe[0][0] < 0.7  # nach dem Ja fragt es nicht weiter
    rufe.clear()
    Horcht.horcht_nie = True
    monkeypatch.setattr(Horcht, "__init__", echt.__init__)
    s.ohr_mit([(0.05, False)] * 100 + s.STILL)
    assert not rufe  # arbeitet und spricht er nicht, kostet es nichts
