"""Ein Tag mit Morph: Sätze in Folgen und in jeder Lage, so gesprochen, wie Leute reden. Gesucht ist, was zwischen den Teilen schiefgeht: ein "Okay", das die Tafel
wegwischt, ein "Lauter", das die Erklärung abbricht, ein "Mach es trotzdem" mit der Taste, das den Entwurf verwirft (Nacht vom 23.12.)."""
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.common import texts
from morph.tools import errors, lessons
from morph.tasks.learned_routines import LearnedRoutines
from morph.common.texts import T
from morph.language.understanding import approval_word, only_acknowledges, without_uhm, is_to_wait
from test_alltag import antwort, bau, blasen, fertig, karte, sagen, waehrend  # noqa: F401

MODELL = {"form": "modell", "name": "werk", "text": "Triebwerk", "teile": [{"art": "zylinder", "punkte": [[-42, 0, 0], [40, 0, 0]], "r": 2.5, "text": "Welle"},
                                                                         {"art": "schaufeln", "punkte": [[20, 0, 0], [26, 0, 0]], "r": 30, "r2": 5, "anzahl": 20, "text": "Turbine"}]}


@pytest.fixture
def tag(bau):  # noqa: F811
    """Wie im Hauptprogramm verdrahtet, soweit es für Erklärungen, Zurufe und die Stimme zählt."""
    def neu(sprache="de", **kw):
        d = bau(**kw)
        w = d.tools
        w.user.interjections, w.user.interjection_waits, w.user.wants_it_fast, w.speech.ask_to_go_on = d.everyday.interjections, d.everyday.interjection_waits, d.in_a_hurry, d.everyday.ask_to_go_on
        w.speech.end_quietly, w.user.talks_over, w.speech.claude_speaks, w.features.no_modes = d.stop_quietly, d.interrupts, d.claude_speaks, d.no_modes
        d.voice.speed, d.voice.voice_changed = lambda: 1.0, lambda: None
        d.circles = N(has_any=lambda: False)
        texts.set_language(sprache)
        return d
    return neu


def zeichnet(d, sagt="Hinten sitzt die Turbine."):
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "tafel", "text": "Triebwerk"}, MODELL], dauer_s=300)), antwort(sagt)]
    sagen(d, "Zeig mir, wie ein Triebwerk aufgebaut ist")
    assert d.tools.board_is_there() and len(d.claude.auftraege) == 1
    d.claude.auftraege.clear()
    return d


def laeuft(d): return bool((d.tools.drawings[-1][2].get("lauf") or {}).get("an"))


# -- Die Tafel steht ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Okay", "Aha", "Cool", "Ah, okay", "Alles klar", "Perfekt", "Hm", "Ähm", "Got it", "Sehr gut", "Passt so"])
def test_wer_nur_nickt_verliert_die_tafel_nicht_und_gibt_keinen_auftrag(tag, satz):
    d = sagen(zeichnet(tag()), satz)
    assert d.tools.board_is_there() and d.claude.auftraege == [] and blasen(d).endswith("Okay.")


def test_ein_okay_auf_claudes_frage_ist_eine_antwort(tag):
    d = sagen(zeichnet(tag(), "So sieht es aus. Soll ich es laufen lassen?"), "Okay")
    assert d.claude.auftraege == ["Okay"] and d.tools.board_is_there()


@pytest.mark.parametrize("satz", ["Ja", "Ja gern", "Nein danke, die Welle"])
def test_die_antwort_auf_seine_frage_wischt_die_tafel_nicht_weg(tag, satz):
    d = sagen(zeichnet(tag(), "So sieht es aus. Soll ich mehr zeigen?"), satz)
    assert d.claude.auftraege == [satz] and d.tools.board_is_there()
    assert d.tools._about_board  # und eine Erklärung geht an derselben Tafel weiter


def test_ein_neues_thema_nach_seiner_frage_wischt_sie_weg(tag):
    d = zeichnet(tag(), "Soll ich mehr zeigen?")
    d.claude.antworten = [at.antwort(at.ruf("fenster", titel="Editor", platz="vorn")), at.antwort(at.text("Ist geschrieben."))]
    sagen(d, "Schreib Tim, dass ich morgen erst um acht komme")
    assert d.claude.auftraege and not d.tools.board_is_there()  # nicht mit dem Satz, sondern sobald er dafür in einem Fenster arbeitet


@pytest.mark.parametrize("satz, ton", [("dunkel", "dunkel"), ("Dunkel, bitte", "dunkel"), ("Und jetzt wieder hell", "hell"), ("Klassisch", "klassisch"), ("Nimm die klassische", "klassisch"), ("Mach es dunkel", "dunkel"), ("Dark please", "dunkel"),
                                       ("Dunkler Modus", "dunkel"), ("Dark Mode", "dunkel"), ("Geh in den dunklen Modus", "dunkel"), ("Heller Modus", "hell"), ("Switch to light mode", "hell")])
def test_ausprobieren_5_nach_der_hellen_tafel_genuegt_ein_wort(tag, satz, ton):
    d = sagen(tag(), "Mach die Tafel hell", satz)  # auch ohne Tafel, solange eben davon die Rede war
    assert [p["ton"] for p in d.stage.post if p["art"] == "tafel" and "ton" in p] == ["hell", ton] and d.claude.auftraege == []
    d = sagen(zeichnet(tag()), satz)
    assert d.claude.auftraege == [] and d.tools.board_is_there()


def test_dunkel_ohne_tafel_oder_als_antwort_geht_an_claude(tag):
    for satz in ("Dunkel", "Dark Mode", "Heller Modus"):  # ohne Tafel ist wohl das Programm davor gemeint
        d = sagen(tag(), satz)
        assert d.claude.auftraege == [satz]
    d = sagen(zeichnet(tag(), "Soll das Rad hell oder dunkel sein?"), "Dunkel")
    assert d.claude.auftraege == ["Dunkel"]
    d = sagen(zeichnet(tag(), "Noch Fragen?"), "Mach die Tafel hell", "Dunkel")
    assert d.claude.auftraege == []


@pytest.mark.parametrize("satz", ["Mach langsamer", "Mach mal ein bisschen langsamer", "Das ist zu schnell", "Geht das auch langsamer?", "Slow down", "Speed up", "Und jetzt schneller"])
def test_ausprobieren_3_das_tempo_in_eigenen_worten(tag, satz):
    d = sagen(zeichnet(tag()), "Lass es laufen", satz)
    assert laeuft(d) and d.tools.drawings[-1][2]["lauf"]["tempo"] != 1.0 and d.claude.auftraege == [] and d.voice.said == ["Hinten sitzt die Turbine."]


@pytest.mark.parametrize("satz", ["Halt es an", "Halt's an", "Und jetzt anhalten", "Kannst du es anhalten?", "Now stop it", "Pause it", "Halt it"])
def test_ausprobieren_3_anhalten_in_eigenen_worten(tag, satz):
    d = sagen(zeichnet(tag()), "Lasse es laufen", satz)
    assert not laeuft(d) and d.claude.auftraege == [] and d.tools.board_is_there()


def test_run_it_again_laesst_das_modell_wieder_laufen(tag):
    """War ein Fehler: Als Wiederholung verstanden, machte es nochmals schneller."""
    d = sagen(zeichnet(tag()), "Let it run", "Faster")
    schnell = d.tools.drawings[-1][2]["lauf"]["tempo"]
    sagen(d, "Halt it", "Run it again")
    assert laeuft(d) and d.tools.drawings[-1][2]["lauf"]["tempo"] == schnell > 1 and d.claude.auftraege == []


def test_mach_das_weg_meint_nur_die_zeichnung_wenn_eine_dasteht(tag):
    d = sagen(tag(), "Mach das weg", "Mach alles weg")
    assert d.claude.auftraege == ["Mach das weg", "Mach alles weg"] and "Weggewischt" not in blasen(d)
    for satz in ("Mach das weg", "Kannst du das wegmachen?", "Das kann weg", "Nimm das wieder weg", "Take it away"):
        d = sagen(zeichnet(tag()), satz)
        assert not d.tools.board_is_there() and d.claude.auftraege == [], satz
    assert sagen(zeichnet(tag()), "Mach das weg", "Mach das weg").claude.auftraege == []  # gleich nochmals gesagt: nie etwas im Fenster dahinter
    d = sagen(zeichnet(tag()), "Die Mail kann weg")
    assert d.claude.auftraege == ["Die Mail kann weg"]


def test_eine_richtung_meint_die_tafel_die_dasteht(tag):
    assert sagen(zeichnet(tag()), "Ganz nach unten").tools.board_is_there()  # geht an Claude, und der soll sie noch sehen


# -- Er erklärt ------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def erklaert(tag, monkeypatch):
    """Mitten im zweiten von vier Schritten; der Nutzer drückt die Taste (er ist sofort still) und sagt etwas."""
    monkeypatch.setattr(lessons, "ASK_AFTER_S", 0.25)
    monkeypatch.setattr(lessons, "GIVE_UP_AFTER_S", 0.6)

    def neu(*saetze, sprache="de"):
        d = tag(sprache)
        w = d.tools

        def sprich(satz, mindestens):
            d.voice.say(satz)
            ende = time.monotonic() + (0.3 if satz == "Zwei." else 0.01)
            while time.monotonic() < ende:
                if w.stop.is_set():
                    raise errors.Stopped("Notstopp")
                if w.interrupted.is_set():
                    return False
                time.sleep(0.002)
            return True
        monkeypatch.setattr(w, "_speak_once", sprich)
        d.claude.antworten = [at.antwort(at.ruf("erklaere", schritte=[{"satz": "Eins.", "formen": [MODELL]}, {"satz": "Zwei."}, {"satz": "Drei."}, {"satz": "Vier."}], frage="Klar?")), antwort("Klar?")]
        d.take_sentence("Erklär mir ein Triebwerk", True)
        ende = time.monotonic() + 5
        while "Zwei." not in d.voice.said and time.monotonic() < ende:
            time.sleep(0.002)
        for satz in saetze:
            d.fall_silent()
            time.sleep(0.04)
            d.take_sentence(satz, True)
        d.ab = len(d.voice.said)
        fertig(d, 9)
        return d
    return neu


@pytest.mark.parametrize("satz", ["Okay", "Aha", "Ja", "Alles klar", "Mhm", "Weiter", "Got it"])
def test_wer_mitten_in_der_erklaerung_nickt_hoert_den_rest(erklaert, satz):
    """War ein Fehler: "Okay" brach die Erklärung ab, und Claude bekam es als Auftrag."""
    d = erklaert(satz)
    assert d.voice.said[-3:] == ["Drei.", "Vier.", "Klar?"] and len(d.claude.auftraege) == 1 and "noch dran" not in blasen(d)


@pytest.mark.parametrize("satz", ["Warte", "Warte mal kurz", "Einen Moment mal", "Hold on"])
def test_warte_mal_haelt_die_erklaerung_an_bis_weiter(erklaert, satz):
    d = erklaert(satz)
    assert "Weiter?" in d.voice.said and "Drei." not in d.voice.said and len(d.claude.auftraege) == 1 and d.tools.board_is_there()
    assert erklaert(satz, "Weiter").voice.said[-3:] == ["Drei.", "Vier.", "Klar?"]


@pytest.mark.parametrize("satz, taste", [("Lauter", "volumeup"), ("Ein bisschen leiser", "volumedown"), ("Wie spät ist es?", "")])
def test_lauter_bricht_die_erklaerung_nicht_ab(erklaert, satz, taste):
    d = erklaert(satz)
    assert d.voice.said[-3:] == ["Drei.", "Vier.", "Klar?"] and len(d.claude.auftraege) == 1
    assert [t[1] for t in d.hands.taten() if t[0] == "taste"] == ([taste] if taste else [])


@pytest.mark.parametrize("satz, wie", [("Langsamer", "stimme.langsamer"), ("Nicht so schnell", "stimme.langsamer"), ("Schneller", "stimme.schneller")])
def test_schneller_und_langsamer_gelten_beim_erklaeren_der_stimme(erklaert, satz, wie):
    d = erklaert(satz)
    assert T(wie) in blasen(d) and d.voice.said[-3:] == ["Drei.", "Vier.", "Klar?"] and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz", ["Stopp", "Danke, das reicht", "Vergiss es", "Kannst du bitte aufhören", "Hör auf damit"])
def test_stopp_mitten_in_der_erklaerung_wird_nicht_kommentiert(erklaert, satz):
    """War ein Fehler: Wer dafür die Taste hielt, hörte danach "Ich habe angehalten: Unterbrochen"."""
    d = erklaert(satz)
    assert d.voice.said[d.ab:] == [] and "Drei." not in d.voice.said and not any("Unterbrochen" in s for s in d.voice.said) and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("satz", ["Wisch weg", "Tafel weg", "Sei still"])
def test_ohne_tafel_oder_stimme_endet_auch_die_erklaerung(erklaert, satz):
    d = erklaert(satz)
    assert "Drei." not in d.voice.said and len(d.claude.auftraege) == 1 and d.tools.board_is_there() is (satz == "Sei still")


# -- Er arbeitet -----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Okay", "Super", "Passt", "Ja", "Hm"])
def test_nicken_waehrend_der_arbeit_ist_kein_weiterer_auftrag(tag, satz):
    d = tag()
    waehrend(d, satz)
    assert len(d.claude.auftraege) == 1 and d.voice.said == ["Erledigt."]


@pytest.mark.parametrize("satz", ["Kannst du bitte aufhören", "Hör bitte auf", "Stopp mal", "Das reicht", "Can you please stop"])
def test_ein_klarer_stopp_beendet_die_arbeit(tag, satz):  # "Warte mal" hält nur an: test_maus_pause.py
    d = tag()
    waehrend(d, satz)
    assert len(d.claude.auftraege) == 1 and d.voice.said == [] and "Gestoppt" in blasen(d)


@pytest.mark.parametrize("satz, waehrenddessen, sonst", [("Dauert das noch lange?", "Ich arbeite an «", None), ("Bist du bald fertig?", "Ich arbeite an «", "Gerade nichts"), ("Was machst du gerade?", "Ich arbeite an «", "Gerade nichts"),
                                                         ("Bist du noch da?", "Ich arbeite an «", "Ja, ich bin da."), ("Hörst du mich?", "Ich arbeite an «", "Ja, ich bin da.")])
def test_fragen_nach_dem_stand(tag, satz, waehrenddessen, sonst):
    assert waehrend(tag(), satz)[0].startswith(waehrenddessen)
    d = sagen(tag(), satz)  # und gerade läuft nichts
    assert d.claude.auftraege == [satz] if sonst is None else d.voice.said[0].startswith(sonst) and not d.claude.auftraege


def test_auf_seine_frage_hin_wartet_er(tag):
    d = tag()
    d.claude.antworten = [antwort("Welche, Analysis oder Physik?")]
    sagen(d, "Öffne die Übung", "Warte mal")
    assert d.claude.auftraege == ["Öffne die Übung"] and blasen(d).endswith("Ich warte.")
    sagen(d, "Die von Analysis", taste=False)  # noch immer ohne Weckwort
    assert d.claude.auftraege[-1] == "Die von Analysis"


def test_ein_angebot_ueberlebt_warte_mal(tag):
    d = sagen(tag(), "Morph, schliess den Editor", taste=False)
    d.everyday.voice_done()
    sagen(d, "Moment")
    sagen(d, "Ja", taste=False)
    assert d.zu == [3]


# -- Die Karte ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Mach es trotzdem", "Ja, mach es trotzdem", "Do it anyway", "Ähm, ja mach", "Ja, äh, mach"])
def test_was_auf_der_karte_steht_gilt_auch_mit_der_taste(bau, satz):  # noqa: F811
    """War ein Fehler: Mit gehaltener Taste galt "Mach es trotzdem" als Änderungswunsch, und der Entwurf war weg."""
    assert karte(bau(), satz)


def test_ohne_taste_gibt_mach_es_trotzdem_allein_nichts_frei(bau):  # noqa: F811
    d = bau()
    assert not karte(d, "Mach es trotzdem", "Morph, mach es trotzdem", taste=False) and any("genügt ein Klick" in s for s in d.voice.said)


def test_ein_blosses_ja_mit_namen_erfaehrt_was_fehlt(bau):  # noqa: F811
    d = bau()
    assert not karte(d, "Morph, ja", taste=False) and any("genügt ein Klick" in s for s in d.voice.said) and not any("Nicht verstanden" in s for s in d.voice.said)


@pytest.mark.parametrize("satz", ["Mach es trotzdem nicht", "Mach es trotzdem?", "Trotzdem"])
def test_trotzdem_mit_etwas_dahinter_ist_kein_ja(satz):
    assert approval_word(satz) != "ja"


# -- Kleinigkeiten ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("roh, ohne", [("Ähm, wie spät ist es?", "wie spät ist es?"), ("Mach das, äh, lauter", "Mach das, lauter"), ("Um, what time is it?", "what time is it?"), ("Um acht aufstehen", "Um acht aufstehen"), ("Uh-huh", "Uh-huh"),
                                       ("Ähm.", "Ähm."), ("Er heisst Ahmed", "Er heisst Ahmed"), ("Hm, warte", "warte")])
def test_ein_fuelllaut_stoert_keinen_festen_satz(roh, ohne):
    assert without_uhm(roh) == ohne


def test_mit_fuelllaut_sofort_und_ohne_claude(tag):
    d = sagen(tag(), "Ähm, wie spät ist es?", "Öffne, äh, Spotify", "Äh, lauter")
    assert d.claude.auftraege == [] and d.apps.auf == ["spotify"] and d.voice.said[0].startswith("Es ist ")


@pytest.mark.parametrize("satz, ist", [("Ja", False), ("Nein", False), ("Okay?", False), ("Okay, dann mach Musik an", False), ("Ja, das ist gut", True), ("Sehr", False), ("Gut", True)])
def test_nur_gehoert(satz, ist):
    assert only_acknowledges(satz) is ist


@pytest.mark.parametrize("satz, ist", [("Warte bis der Download fertig ist", False), ("Pause", False), ("Noch nicht", False), ("Moment bitte", True), ("Wait a second", True)])
def test_soll_warten(satz, ist):
    assert is_to_wait(satz) is ist


def test_lies_die_mail_vor_ohne_markierung_geht_an_claude(tag):
    d = tag()
    d.hands.selected_text = lambda: ""
    sagen(d, "Lies mir die Mail vor", "Lies das vor")
    assert d.claude.auftraege == ["Lies mir die Mail vor"] and T("keine_markierung") in d.voice.said


def test_einzahl_in_den_saetzen():
    assert T("abo.sekunden", n=1) == "1 Sekunde" and T("abo.sekunden", n=21) == "21 Sekunden" and T("tempo.stufe", stufe=1, s=0.1).endswith("0.1 Sekunden.")
    assert T("dauer.offen", n=1) == "Offen ist noch 1 Schritt." and T("dauer.offen", "en", n=1) == "1 step is still open."


@pytest.mark.parametrize("name, soll", [("spotify", "Spotify"), ("vs code", "VS Code"), ("google chrome", "Google Chrome"), ("onenote", "OneNote")])
def test_programme_heissen_wie_sie_heissen(name, soll):
    assert T("apps.oeffnet", name=texts.program_name(name)) == f"{soll} wird geöffnet"


def test_warum_nennt_die_tasten_wie_auf_der_tastatur(tag):
    d = tag()
    d.claude.antworten = [at.antwort(at.ruf("key", True, text="ctrl+shift+Right")), antwort("OK")]
    sagen(d, "Markier das nächste Wort", "Was hast du gemacht?")
    assert "«Strg+Umschalt+Pfeil rechts» gedrückt" in d.voice.said[-1]


def test_eine_fehlermeldung_steht_ganz_in_der_blase(tag):
    """Bei ausgeschalteter Stimme ist sie alles, was er erfährt; vorher endete sie nach 80 Zeichen mitten im Betrag."""
    d = tag()
    d._show_end("fehler", "Ich habe gar nicht erst angefangen, weil die Kostengrenze je Tag erreicht ist: 5.01 von 5.00 Dollar.")
    assert blasen(d).endswith("5.01 von 5.00 Dollar.")


def test_der_erste_satz_nach_dem_start_ist_vorbereitet():
    """Sonst kostet er allein rund 0.1 s, bis alle Muster gebaut sind."""
    aus = subprocess.run([sys.executable, "-c", "import time; from morph.__main__ import Morph as D; from morph.language.understanding import understand; from morph.audio.misheard import meant; D.prepare_sentences();"
                          "t = time.process_time(); understand('Was macht das hier?'); meant('Was macht das hier'); print(time.process_time() - t)"], capture_output=True, text=True, cwd=Path(__file__).resolve().parent.parent, timeout=60)
    assert float(aus.stdout.split()[-1]) < 0.02, aus.stderr[-500:]


def test_nochmal_ueberspringt_ein_okay(tag):
    d = sagen(tag(), "Öffne Spotify", "Okay", "Nochmal")
    assert d.apps.auf == ["spotify", "spotify"] and d.claude.auftraege == []


# -- Angebote ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Lieber nicht", "Doch nicht", "Jetzt nicht", "Später", "Lass mal", "Not now"])
def test_lieber_nicht_ist_ein_nein_und_kein_auftrag(tag, satz):
    d = sagen(tag(), "Morph, schliess den Editor", taste=False)
    sagen(d, satz)
    assert d.zu == [] and d.claude.auftraege == [] and d.voice.said[-1] == "Gut."
    sagen(d, "Ja")
    assert d.zu == []  # das Angebot ist vom Tisch


def test_ein_plan_wartet_auf_warte_mal(tag):
    d = tag()
    d.routines = d.tools.features.routines = LearnedRoutines(None)
    d.routines.store("Vorlesung ablegen", steps=["Kursportal öffnen", "Folien laden"])
    sagen(d, "Leg die Vorlesung ab wie immer", "Warte mal", "Noch nicht")
    assert len(d.claude.auftraege) == 1 and blasen(d).endswith("Ich warte. | Ich warte.")
    sagen(d, "Mach")
    assert len(d.claude.auftraege) == 2 and d.claude.auftraege[1].startswith("Machen Sie den gelernten Ablauf")


def test_doch_nicht_nach_einer_handlung_geht_an_claude(tag):
    d = tag()
    d.notes.write("einkauf", "Einkauf", ["Milch", "Brot"])
    sagen(d, "Streich das Brot", "Doch nicht")
    assert d.claude.auftraege == ["Doch nicht"]
    d = tag()
    waehrend(d, "Doch nicht")  # während er arbeitet, hört er auf
    assert len(d.claude.auftraege) == 1 and d.voice.said == []
