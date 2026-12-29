"""Üben im Gespräch (practice_talk.py): eine Frage nach der anderen, die ganze Antwort auch über Denkpausen, andere Bitten dazwischen, Rückmeldung am Schluss."""
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from morph.tasks import practice_talk as iv
from morph.audio import hearing
from morph.language import understanding
from morph.tasks.practice_talk import PracticeTalk, is_thinking, without_own_words, wants_to_stop
from morph.tools.tool_list import OWN_SCHEMAS, ONLY_MORPH
from test_alltag import bau, fertig  # noqa: F401


class Bude:
    """Ein Gespräch auf einer gespielten Uhr. sagt: (wann, Satz, wie lange er davor daran sprach); wann ist das Ende des Satzes, erkannt ist er 0.9 s später."""
    def __init__(self, sagt=(), stimme_s=2.0, taste=False):
        self.t, self.sagt, self.key, self.post, self.said = 0.0, sorted(sagt), taste, [], []
        m = self.voice = N(is_on=True, muted=False, shows_along=True, speaking=threading.Event(), is_waiting=False, silence=lambda: self.voice.speaking.clear())
        m.say = lambda satz, show=None: (self.said.append((round(self.t, 1), satz)), show(satz), m.speaking.set(), setattr(self, "bis", self.t + stimme_s))
        self.stop = threading.Event()
        self.g = PracticeTalk(self.post.append, m, self.stop, clock=lambda: self.t, sleep=self.sleep)
        self.g.talking = lambda: any(ende - lang <= self.t < ende + 0.9 for ende, _, lang in self.sagt)
        self.tu = {}

    def sleep(self, s):
        self.t += s
        if self.voice.speaking.is_set() and self.t > self.bis:
            self.voice.speaking.clear()
        for x in [x for x in self.sagt if self.t >= x[0] + 0.88]:
            self.g.hear(x[1], self.key, at=x[0])
            self.sagt.remove(x)
        for wann in [w for w in self.tu if self.t >= w]:
            self.tu.pop(wann)()


def test_eine_antwort_mit_denkpausen_kommt_als_ganzes():
    b = Bude([(6.0, "Also, ich habe in einem kleinen Team gearbeitet und.", 3), (11.5, "Wir hatten nur zwei Wochen Zeit.", 2), (15.0, "Am Schluss lief es bei hundert Leuten.", 2)])
    text = b.g.ask("Erzählen Sie mir von einem Projekt, auf das Sie stolz sind.")
    assert "«Also, ich habe in einem kleinen Team gearbeitet und. Wir hatten nur zwei Wochen Zeit. Am Schluss lief es bei hundert Leuten.»" in text and "`gespraech`" in text
    assert 15 + iv.QUIET_S["gespraech"] < b.t < 15 + iv.QUIET_S["gespraech"] + 0.5
    assert b.post == [{"art": "sage", "text": "Erzählen Sie mir von einem Projekt, auf das Sie stolz sind.", "haelt": True}]  # die Frage bleibt stehen
    assert b.g.is_running and not b.g.is_waiting and b.g.turns[0][1].endswith("hundert Leuten.")


@pytest.mark.parametrize("letztes, ruhe", [("Das habe ich in zwei Wochen gebaut.", iv.QUIET_S["gespraech"]), ("Das war schwierig, weil.", iv.QUIET_UNFINISHED_S), ("Gute Frage, lass mich kurz überlegen.", iv.QUIET_THINKING_S)])
def test_wie_lange_er_wartet_haengt_am_letzten_satz(letztes, ruhe):
    b = Bude([(4.0, letztes, 1)])
    b.g.ask("Was war daran schwierig?")
    assert ruhe <= b.t - 4.0 < ruhe + 0.5


def test_mit_der_taste_ist_er_fertig_sobald_er_loslaesst_und_beim_abfragen_geht_es_schneller():
    b = Bude([(5.0, "Ein Vektorraum ist eine Menge mit Addition.", 2)], taste=True)
    b.g.ask("Was ist ein Vektorraum?")
    assert b.t < 5.0 + 0.9 + 0.2
    b = Bude([(5.0, "Ein Vektorraum ist eine Menge mit Addition.", 2)])
    b.g.ask("Was ist ein Vektorraum?", "abfragen")
    assert iv.QUIET_S["abfragen"] < b.t - 5.0 < iv.QUIET_S["abfragen"] + 0.3 < iv.QUIET_S["gespraech"]


def test_redet_er_weiter_waehrend_claude_ueberlegt_kommt_die_frage_nicht():
    b = Bude([(4.0, "Ich habe ein Team geleitet.", 2)])
    b.g.ask("Was haben Sie dort gemacht?")
    b.sagt = [(b.t + 3, "Ach ja, und das Budget war auch meine Sache.", 2)]
    b.t += 1.5  # so lange überlegt Claude
    text = b.g.ask("Wie gross war das Team?")
    assert "Budget war auch meine Sache" in text and "nicht gestellt" in text and [s for _, s in b.said] == ["Was haben Sie dort gemacht?"]
    assert b.g.turns == [("Was haben Sie dort gemacht?", "Ich habe ein Team geleitet. Ach ja, und das Budget war auch meine Sache.")]


def test_beginnt_er_genau_als_die_frage_kommt_wird_sie_auch_nicht_gestellt():
    b = Bude([(4.0, "Ich habe ein Team geleitet.", 2)])
    b.g.ask("Was haben Sie dort gemacht?")
    b.t += 1.5
    b.sagt, b.voice.is_waiting, b.voice.say = [(b.t + 1.5, "Und das Budget war auch meine Sache.", 1.4)], True, lambda satz, show=None: (b.voice.speaking.set(), setattr(b, "bis", b.t + 99))
    b.g.talking = lambda: False  # er holt gerade erst Luft: Das Programm hält die Stimme zurück (voice.must_wait), sobald er redet
    text = b.g.ask("Wie gross war das Team?")
    assert "Budget" in text and "nicht gestellt" in text and not b.voice.speaking.is_set() and b.g.turns[0][1].endswith("auch meine Sache.")


def test_ein_geraeusch_zwischen_zwei_fragen_haelt_nichts_auf():
    b = Bude([(4.0, "Ich habe ein Team geleitet.", 2)])
    b.g.ask("Was haben Sie dort gemacht?")
    b.g.talking, davor, geraeusch = (lambda: b.t < geraeusch), b.t, b.t + 0.8
    b.sagt = [(b.t + 9, "Fünf Leute.", 1)]
    b.g.ask("Wie gross war das Team?")
    assert b.said[-1][0] - davor < 1.0


@pytest.mark.parametrize("satz", ["Danke, das reicht.", "Okay, das reicht für heute, danke", "Schluss", "That's enough, thanks"])
def test_danke_das_reicht_fuehrt_zur_rueckmeldung(satz):
    b = Bude([(4.0, satz, 1)])
    text = b.g.ask("Was reizt Sie an der Stelle?")
    assert "Rückmeldung" in text and "zwei, die besser gehen" in text and "Beispiel" in text and not b.g.is_running and b.t < 6
    b = Bude([(4.0, satz, 1)])
    assert "wie viel stimmte" in b.g.ask("Was heisst Haus?", "abfragen")


def test_danke_das_reicht_gleich_hinter_der_antwort():
    b = Bude([(4.0, "Ich mag das Team.", 1), (5.5, "Danke, das reicht.", 0.5)])
    text = b.g.ask("Was reizt Sie an der Stelle?")
    assert "Ich mag das Team. Danke, das reicht." in text and "Rückmeldung" in text and not b.g.is_running
    assert not wants_to_stop("Wir haben es rechtzeitig geschafft. Das war's.") and not wants_to_stop("Er sagte Danke. Und dann kam das Ende.")


def test_stopp_beendet_sofort():
    b = Bude()
    b.tu[3.0] = b.stop.set
    with pytest.raises(iv.TalkStopped):
        b.g.ask("Was reizt Sie an der Stelle?")
    assert b.t < 3.2 and not b.g.is_running


def test_schweigt_er_kommt_ein_hinweis_und_beim_zweiten_mal_ist_schluss():
    b = Bude()
    assert "Hinweis" in b.g.ask("Was ist eine Determinante?") and b.g.is_running
    assert "Nicht nochmals fragen" in b.g.ask("Denken Sie an eine Fläche.") and not b.g.is_running


def test_eine_sehr_lange_antwort_kommt_in_zwei_teilen():
    b = Bude([(2.0 + n * 10, f"Satz {n} von vielen.", 9.9) for n in range(1, 30)])
    text = b.g.ask("Erzählen Sie von sich.")
    assert "antwortet noch" in text and "Satz 5" in text and b.t < 240  # vor den fünf Minuten von Claude Code
    b.sagt = b.sagt[:2]
    rest = b.g.ask("")
    assert "Satz 22" in rest and "Satz 5" not in rest and len(b.g.turns) == 1 and "Satz 22" in b.g.turns[0][1]


def test_wie_bitte_wiederholt_die_frage_ohne_claude():
    b = Bude([(4.0, "Wie bitte?", 1), (12.0, "Fünf Leute waren es.", 1)])
    assert "Fünf Leute" in b.g.ask("Wie gross war das Team?") and [s for _, s in b.said] == ["Wie gross war das Team?"] * 2


@pytest.mark.parametrize("text, frage, bleibt", [("bei uns bewerben? Ja, also ich mag Banken", "Warum möchten Sie sich bei uns bewerben?", "Ja, also ich mag Banken"), ("Sie sich bei uns bewerben", "Warum möchten Sie sich bei uns bewerben?", ""),
                                                 ("Ich möchte mich bewerben, weil", "Warum möchten Sie sich bei uns bewerben?", "Ich möchte mich bewerben, weil"), ("Ja", "Ja oder nein?", "Ja")])
def test_das_ende_seiner_eigenen_frage_gehoert_nicht_zur_antwort(text, frage, bleibt):
    assert without_own_words(text, frage) == bleibt


def test_saetze_die_nur_so_aehnlich_klingen():
    assert not any(map(wants_to_stop, ("Das reicht mir als Herausforderung nicht", "Danke", "Ich habe Schluss gemacht mit dem Projekt", "Am Ende lief es", "Das hat gereicht")))
    assert not any(map(is_thinking, ("Moment, das war 2024", "Ich habe überlegt, wie es schneller geht", "Gut, dann habe ich gekündigt")))


# -- im Hauptprogramm ----------------------------------------------------------------------------------------------------------------------------
def bis(bedingung, s=8.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    assert bedingung()


@pytest.fixture
def d(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr(iv, "QUIET_S", {"gespraech": 0.15, "abfragen": 0.1})
    monkeypatch.setattr(iv, "QUIET_KEY_S", 0.05)
    d = bau()
    d.ear.spoken_over, d.ear.recognising_key, d.ear.talking, d.ear.running_sentence, d.ear.began_at = [], threading.Event(), lambda: False, lambda without_own=False: None, {}
    g = d.tools.conversation
    g.talking, d.figure.is_meant = d._still_answering, d.is_talking_to_it
    return d


def fragt(satz, **mehr): return at.antwort(at.ruf("gespraech", satz=satz, **mehr))


def test_ein_ganzes_gespraech_ohne_name_und_ohne_taste(d):
    d.claude.antworten = [fragt("Guten Tag. Warum möchten Sie bei uns arbeiten?"), fragt("Spannend. Was genau war Ihr Anteil daran?"), at.antwort(at.text("Gut war, dass Sie ein Beispiel hatten."))]
    d.take_sentence("Spiel den Interviewer für mein Gespräch bei der Bank", True)
    g = d.tools.conversation
    bis(lambda: g.is_waiting)
    assert d.figure.check() == "listening" and d.voice.said == ["Guten Tag. Warum möchten Sie bei uns arbeiten?"]
    d.take_sentence("Weil ich Zahlungssysteme mag und schon eines gebaut habe", False)
    bis(lambda: len(d.voice.said) == 2 and g.is_waiting)
    assert "Weil ich Zahlungssysteme mag" in d.claude.zurueck and d._task_with_key is False
    d.take_sentence("Danke, das reicht", False)
    fertig(d)
    assert "Rückmeldung" in d.claude.zurueck and d.voice.said[-1] == "Gut war, dass Sie ein Beispiel hatten." and len(d.claude.auftraege) == 1
    assert not g.is_running and "Weil ich Zahlungssysteme mag" in d.brain.history[-1][2]  # "Wie hätte ich das besser gesagt?" geht danach noch
    assert d.figure.check() == "idle"


def test_stopp_mitten_im_gespraech(d):
    d.claude.antworten = [fragt("Was reizt Sie daran?")]
    d.take_sentence("Frag mich zu Analysis ab", True)
    bis(lambda: d.tools.conversation.is_waiting)
    d.take_sentence("Stopp", False)
    fertig(d)
    assert len(d.voice.said) == 1 and not d.tools.conversation.is_running and d.claude.auftraege == ["Frag mich zu Analysis ab"]


def test_eine_bitte_dazwischen_erledigt_claude_und_das_gespraech_geht_weiter(d):
    d.claude.antworten = [fragt("Was ist ein Eigenwert?", art="abfragen"), at.antwort(at.ruf("oeffne", name="Spotify")), fragt("Nochmals: Was ist ein Eigenwert?", art="abfragen"), at.antwort(at.text("Alles richtig."))]
    d.take_sentence("Frag mich zu Lineare Algebra ab", True)
    g = d.tools.conversation
    bis(lambda: g.is_waiting)
    d.take_sentence("Morph, mach mir zuerst Spotify auf", False)
    bis(lambda: len(d.voice.said) == 2 and g.is_waiting)
    assert ("oeffne", "Spotify") in d.hands.tat and g.is_running and len(d.claude.auftraege) == 1
    d.take_sentence("Der Faktor, um den ein Eigenvektor gestreckt wird", False)
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.voice.said[-1] == "Alles richtig."


def test_tut_claude_danach_etwas_anderes_gilt_ein_satz_wieder_wie_immer(d):
    """"Vergiss das, such mir Flüge": Ein Zuruf dazu erreicht Claude sofort, statt als Antwort liegen zu bleiben."""
    d.claude.antworten = [fragt("Was reizt Sie daran?"), at.antwort(at.ruf("oeffne", name="Spotify")), at.antwort(at.text("Fertig."))]
    d.take_sentence("Spiel den Interviewer", True)
    bis(lambda: d.tools.conversation.is_waiting)
    d.take_sentence("Vergiss das Gespräch, mach mir Spotify auf", True)
    bis(lambda: ("oeffne", "Spotify") in d.hands.tat)
    assert not d.tools.conversation.is_running and d._conversation() is None
    fertig(d)


def test_was_das_programm_sofort_kann_stoert_das_gespraech_nicht(d):
    d.claude.antworten = [fragt("Was reizt Sie daran?"), at.antwort(at.text("Fertig."))]
    d.take_sentence("Spiel den Interviewer", True)
    bis(lambda: d.tools.conversation.is_waiting)
    d.take_sentence("Morph, was hat das gekostet?", False)
    time.sleep(0.4)
    assert d.tools.conversation.is_waiting and any("Cent" in s for s in d.voice.said)
    d.take_sentence("Schluss", True)
    fertig(d)


def test_die_eigene_stimme_ist_nie_eine_antwort(d):
    d.claude.antworten = [fragt("Was reizt Sie an dieser Stelle?"), at.antwort(at.text("Fertig."))]
    d.take_sentence("Spiel den Interviewer", True)
    g = d.tools.conversation
    bis(lambda: g.is_waiting)
    d.take_sentence("Was reizt Sie an dieser Stelle?", False, own=True, number=7)
    d.take_sentence("Untertitel der Amara.org-Community", False, number=8)
    time.sleep(0.4)
    assert g.is_waiting and g._inbox.empty()
    d.ear.spoken_over = [9]  # er antwortete gleich in die letzten Worte hinein
    d.take_sentence("dieser Stelle? Vor allem das Team.", False, own=True, number=9)
    bis(lambda: not g.is_waiting)
    assert g.turns[0][1] == "Vor allem das Team."
    fertig(d)


def test_hoert_das_ohr_nur_mit_taste_sagt_er_es_einmal(d):
    from morph.common.texts import T
    g = d.tools.conversation
    g.ear_is_open, g.key_hint = lambda: False, lambda: T("gespraech.taste")
    d.claude.antworten = [fragt("Warum wir?"), fragt("Und sonst?"), at.antwort(at.text("Fertig."))]
    d.take_sentence("Spiel den Interviewer", True)
    for n, antwort in enumerate(("Wegen des Teams", "Schluss"), 1):
        bis(lambda: len(d.voice.said) == n and g.is_waiting)
        d.take_sentence(antwort, True)
    fertig(d)
    assert d.voice.said[:2] == ["Warum wir? Zum Antworten halten Sie die Sprechtaste.", "Und sonst?"]


@pytest.mark.parametrize("satz", ["Spiel den Interviewer für mein Gespräch bei der Migros", "Frag mich zu Analysis ab", "Frag mich die Vokabeln ab", "Kannst du mich zu Kapitel 3 abfragen?", "Üb mit mir das Bewerbungsgespräch bei Google",
                                  "Ich habe morgen ein Interview bei Contoso, können wir das üben?", "Quiz mich über Lineare Algebra", "Play the interviewer for my interview at Google", "Quiz me on linear algebra"])
def test_der_wunsch_geht_immer_an_claude(d, satz):
    assert understanding.understand(satz).kind == "frei"
    d.take_sentence(satz, True)
    fertig(d)
    assert d.claude.auftraege == [satz]


def test_helfer_fuehren_keine_gespraeche_und_das_werkzeug_nennt_die_regeln():
    from morph.tools.tool_list import OWN_TOOLS
    text = next(w["description"] for w in OWN_TOOLS if w["name"] == "gespraech")
    assert "gespraech" in ONLY_MORPH and "gespraech" in OWN_SCHEMAS and all(x in text for x in ("EINE Frage", "Haken Sie nach", "zwei Dinge gut, zwei zu verbessern", "`dokument`", "Beispiel"))
    assert hearing.WITHOUT_KEY_MAX_S < iv.LONGEST_CALL_S < 300


# -- Eine Programmieraufgabe -------------------------------------------------------------
def test_an_einer_aufgabe_darf_er_lange_still_sein():
    """Im Editor tippt er minutenlang. Vorher hiess das nach 45 Sekunden "Er kommt nicht weiter" und nach dem zweiten Mal "er ist wohl weg", und das Gespräch war zu Ende."""
    b = Bude()
    text = b.g.ask("Hier ist die Aufgabe. Wie gehen Sie vor?", "aufgabe")
    assert 85 < b.t < 100 and "arbeitet still" in text and "leerem satz" in text and b.g.is_running
    for _ in range(5):
        assert "arbeitet still" in b.g.ask("", "aufgabe") and b.g.is_running
    b.sagt = [(b.t + 30, "Ich nehme eine Hashmap, dann muss ich nur einmal durch.", 3)]
    text = b.g.ask("", "aufgabe")
    assert "«Ich nehme eine Hashmap, dann muss ich nur einmal durch.»" in text and "Bild" in text and "nie die Lösung" in text and len(b.said) == 1
    for _ in range(iv.SILENT_LOOKS - 1):
        b.g.ask("", "aufgabe")
    assert b.g.is_running and "wohl weg" in b.g.ask("", "aufgabe") and not b.g.is_running  # eine Viertelstunde lang nichts


@pytest.mark.parametrize("satz", ["Fertig.", "I'm done", "Okay, that's it", "So, das war's"])
def test_fertig_gilt_der_aufgabe_und_nicht_dem_gespraech(satz):
    b = Bude([(9.0, satz, 1)])
    text = b.g.ask("Schreiben Sie es im Editor.", "aufgabe")
    assert b.g.is_running and "Laufzeit" in text and "Ihre Rückmeldung, als" not in text


def test_am_schluss_gehoert_die_loesung_zur_rueckmeldung():
    b = Bude([(9.0, "Fertig, läuft in linearer Zeit.", 1), (30.0, "Danke, das reicht.", 1)])
    b.g.ask("Schreiben Sie es im Editor.", "aufgabe")
    text = b.g.ask("Und bei einer leeren Liste?")
    assert not b.g.is_running and "zwei, die besser gehen" in text and "Programmieraufgabe" in text and "Randfall" in text
    b = Bude([(4.0, "Danke, das reicht.", 1)])
    assert "Programmieraufgabe" not in b.g.ask("Was reizt Sie an der Stelle?")
    b = Bude([(4.0, "Danke, das reicht für heute.", 1)])
    assert "Programmieraufgabe" in b.g.ask("Hier ist die Aufgabe.", "aufgabe") and not b.g.is_running  # aufhören kann er auch mitten darin
    b = Bude([(4.0, "Fertig. Danke, das reicht.", 1)])
    b.g.ask("Hier ist die Aufgabe.", "aufgabe")
    assert not b.g.is_running


def test_nach_drei_antworten_erinnert_das_werkzeug_einmal_an_die_aufgabe():
    """Mit echtem Claude (Opus 5.6, 23.12.): Vorher hakte er viermal beim selben Projekt nach, und eine Programmieraufgabe kam nie."""
    b = Bude()
    texte = []
    for n in range(5):
        b.sagt = [(b.t + 5, f"Antwort {n}.", 1)]
        texte.append(b.g.ask(f"Frage {n}?"))
    assert [n for n, t in enumerate(texte) if "kommt jetzt die Programmieraufgabe" in t] == [2]
    b = Bude()
    for n, art in enumerate(("gespraech", "aufgabe", "gespraech", "gespraech")):
        b.sagt = [(b.t + 5, f"Antwort {n}.", 1)]
        assert "kommt jetzt" not in b.g.ask(f"Frage {n}?", art)


@pytest.mark.parametrize("satz", ["Gib mir eine Coding-Frage", "Give me a coding question", "Stell mir eine Programmieraufgabe", "Gib mir eine LeetCode-Aufgabe", "Give me a LeetCode problem", "Ask me a coding question", "Gib mir ein Coding Problem"])
def test_eine_aufgabe_kann_er_direkt_verlangen(d, satz):
    assert iv.wants_to_practise(satz) and understanding.understand(satz).kind == "frei"
    d.claude.antworten = [fragt("Finden Sie zwei Zahlen mit dieser Summe.", art="aufgabe"), at.antwort(at.text("Gut."))]
    d.take_sentence(satz, False) if satz.startswith("Morph") else d.take_sentence(f"Morph, {satz}", False)
    bis(lambda: d.tools.conversation.is_waiting)
    d.take_sentence("Danke, das reicht", False)
    fertig(d)
    assert d.voice.said[0] == "Finden Sie zwei Zahlen mit dieser Summe."


def test_zu_jeder_antwort_kommt_ein_bild_von_dort_wo_er_schreibt(d):
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "liste", "text": "Aufgabe", "eintraege": ["Zwei Zahlen mit Summe k", "[2, 7, 11], k = 9 → [0, 1]"]}], dauer_s=3600), at.ruf("gespraech", satz="Die Aufgabe steht da. Wie gehen Sie vor?", art="aufgabe")),
                          fragt("Welche Laufzeit hat das?"), at.antwort(at.text("Sauber gelöst."))]
    wechsel = []
    d.hands.front_centre, d.tools.eyes.switch_to = lambda: (-500, 300), lambda x, y: wechsel.append((x, y)) or False
    d.take_sentence("Gib mir eine Coding-Frage", True)
    g = d.tools.conversation
    bis(lambda: g.is_waiting)
    vorher = d.tools.eyes.bilder
    d.take_sentence("Mit einer Hashmap, einmal durch", False)
    bis(lambda: len(d.voice.said) == 2 and g.is_waiting)
    assert d.tools.eyes.bilder == vorher + 1 and wechsel == [(-500, 300)] and "Mit einer Hashmap" in d.claude.zurueck
    assert [f["form"] for _, _, f in d.tools.drawings if f["form"] == "liste"] == ["liste"]  # die Aufgabe steht noch da
    d.take_sentence("Linear. Danke, das reicht", False)
    fertig(d)
    assert d.tools.eyes.bilder == vorher + 1  # nach einer gewöhnlichen Frage keines


def test_was_claude_dazu_liest_bleibt_kurz():
    from morph.tools.tool_list import OWN_TOOLS
    text = next(w["description"] for w in OWN_TOOLS if w["name"] == "gespraech")
    assert all(x in text for x in ("höchstens 25 Wörter", "Programmieraufgabe", "LeetCode", "verraten Sie nie die Lösung", "art aufgabe")) and len(text) < 2700
