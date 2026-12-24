"""Üben im Gespräch (interview.py): eine Frage nach der anderen, die ganze Antwort auch über Denkpausen, andere Bitten dazwischen, Rückmeldung am Schluss."""
import threading
import time
from types import SimpleNamespace as N

import pytest

import attrappen as at
from dirigent import interview as iv
from dirigent import ohr, weiche
from dirigent.interview import Gespraech, denkt_nach, ohne_eigenes, will_aufhoeren
from dirigent.werkzeuge import EIGENE_NAMEN, NUR_DIRIGENT
from test_alltag import bau, fertig  # noqa: F401


class Bude:
    """Ein Gespräch auf einer gespielten Uhr. sagt: (wann, Satz, wie lange er davor daran sprach); wann ist das Ende des Satzes, erkannt ist er 0.9 s später."""
    def __init__(self, sagt=(), stimme_s=2.0, taste=False):
        self.t, self.sagt, self.taste, self.post, self.gesagt = 0.0, sorted(sagt), taste, [], []
        m = self.mund = N(an=True, stumm=False, zeigt_mit=True, spricht=threading.Event(), wartet=False, still=lambda: self.mund.spricht.clear())
        m.sage = lambda satz, zeige=None: (self.gesagt.append((round(self.t, 1), satz)), zeige(satz), m.spricht.set(), setattr(self, "bis", self.t + stimme_s))
        self.stopp = threading.Event()
        self.g = Gespraech(self.post.append, m, self.stopp, uhr=lambda: self.t, schlafe=self.schlafe)
        self.g.redet = lambda: any(ende - lang <= self.t < ende + 0.9 for ende, _, lang in self.sagt)
        self.tu = {}

    def schlafe(self, s):
        self.t += s
        if self.mund.spricht.is_set() and self.t > self.bis:
            self.mund.spricht.clear()
        for x in [x for x in self.sagt if self.t >= x[0] + 0.88]:
            self.g.hoert(x[1], self.taste, wann=x[0])
            self.sagt.remove(x)
        for wann in [w for w in self.tu if self.t >= w]:
            self.tu.pop(wann)()


def test_eine_antwort_mit_denkpausen_kommt_als_ganzes():
    b = Bude([(6.0, "Also, ich habe in einem kleinen Team gearbeitet und.", 3), (11.5, "Wir hatten nur zwei Wochen Zeit.", 2), (15.0, "Am Schluss lief es bei hundert Leuten.", 2)])
    text = b.g.frage("Erzählen Sie mir von einem Projekt, auf das Sie stolz sind.")
    assert "«Also, ich habe in einem kleinen Team gearbeitet und. Wir hatten nur zwei Wochen Zeit. Am Schluss lief es bei hundert Leuten.»" in text and "`gespraech`" in text
    assert 15 + iv.RUHE["gespraech"] < b.t < 15 + iv.RUHE["gespraech"] + 0.5
    assert b.post == [{"art": "sage", "text": "Erzählen Sie mir von einem Projekt, auf das Sie stolz sind.", "haelt": True}]  # die Frage bleibt stehen
    assert b.g.an and not b.g.wartet and b.g.verlauf[0][1].endswith("hundert Leuten.")


@pytest.mark.parametrize("letztes, ruhe", [("Das habe ich in zwei Wochen gebaut.", iv.RUHE["gespraech"]), ("Das war schwierig, weil.", iv.RUHE_OFFEN_S), ("Gute Frage, lass mich kurz überlegen.", iv.RUHE_DENKT_S)])
def test_wie_lange_er_wartet_haengt_am_letzten_satz(letztes, ruhe):
    b = Bude([(4.0, letztes, 1)])
    b.g.frage("Was war daran schwierig?")
    assert ruhe <= b.t - 4.0 < ruhe + 0.5


def test_mit_der_taste_ist_er_fertig_sobald_er_loslaesst_und_beim_abfragen_geht_es_schneller():
    b = Bude([(5.0, "Ein Vektorraum ist eine Menge mit Addition.", 2)], taste=True)
    b.g.frage("Was ist ein Vektorraum?")
    assert b.t < 5.0 + 0.9 + 0.2
    b = Bude([(5.0, "Ein Vektorraum ist eine Menge mit Addition.", 2)])
    b.g.frage("Was ist ein Vektorraum?", "abfragen")
    assert iv.RUHE["abfragen"] < b.t - 5.0 < iv.RUHE["abfragen"] + 0.3 < iv.RUHE["gespraech"]


def test_redet_er_weiter_waehrend_claude_ueberlegt_kommt_die_frage_nicht():
    b = Bude([(4.0, "Ich habe ein Team geleitet.", 2)])
    b.g.frage("Was haben Sie dort gemacht?")
    b.sagt = [(b.t + 3, "Ach ja, und das Budget war auch meine Sache.", 2)]
    b.t += 1.5  # so lange überlegt Claude
    text = b.g.frage("Wie gross war das Team?")
    assert "Budget war auch meine Sache" in text and "nicht gestellt" in text and [s for _, s in b.gesagt] == ["Was haben Sie dort gemacht?"]
    assert b.g.verlauf == [("Was haben Sie dort gemacht?", "Ich habe ein Team geleitet. Ach ja, und das Budget war auch meine Sache.")]


def test_beginnt_er_genau_als_die_frage_kommt_wird_sie_auch_nicht_gestellt():
    b = Bude([(4.0, "Ich habe ein Team geleitet.", 2)])
    b.g.frage("Was haben Sie dort gemacht?")
    b.t += 1.5
    b.sagt, b.mund.wartet, b.mund.sage = [(b.t + 1.5, "Und das Budget war auch meine Sache.", 1.4)], True, lambda satz, zeige=None: (b.mund.spricht.set(), setattr(b, "bis", b.t + 99))
    b.g.redet = lambda: False  # er holt gerade erst Luft: Das Programm hält die Stimme zurück (mund.warte), sobald er redet
    text = b.g.frage("Wie gross war das Team?")
    assert "Budget" in text and "nicht gestellt" in text and not b.mund.spricht.is_set() and b.g.verlauf[0][1].endswith("auch meine Sache.")


def test_ein_geraeusch_zwischen_zwei_fragen_haelt_nichts_auf():
    b = Bude([(4.0, "Ich habe ein Team geleitet.", 2)])
    b.g.frage("Was haben Sie dort gemacht?")
    b.g.redet, davor, geraeusch = (lambda: b.t < geraeusch), b.t, b.t + 0.8
    b.sagt = [(b.t + 9, "Fünf Leute.", 1)]
    b.g.frage("Wie gross war das Team?")
    assert b.gesagt[-1][0] - davor < 1.0


@pytest.mark.parametrize("satz", ["Danke, das reicht.", "Okay, das reicht für heute, danke", "Schluss", "That's enough, thanks"])
def test_danke_das_reicht_fuehrt_zur_rueckmeldung(satz):
    b = Bude([(4.0, satz, 1)])
    text = b.g.frage("Was reizt Sie an der Stelle?")
    assert "Rückmeldung" in text and "zwei, die besser gehen" in text and "Beispiel" in text and not b.g.an and b.t < 6
    b = Bude([(4.0, satz, 1)])
    assert "wie viel stimmte" in b.g.frage("Was heisst Haus?", "abfragen")


def test_danke_das_reicht_gleich_hinter_der_antwort():
    b = Bude([(4.0, "Ich mag das Team.", 1), (5.5, "Danke, das reicht.", 0.5)])
    text = b.g.frage("Was reizt Sie an der Stelle?")
    assert "Ich mag das Team. Danke, das reicht." in text and "Rückmeldung" in text and not b.g.an
    assert not will_aufhoeren("Wir haben es rechtzeitig geschafft. Das war's.") and not will_aufhoeren("Er sagte Danke. Und dann kam das Ende.")


def test_stopp_beendet_sofort():
    b = Bude()
    b.tu[3.0] = b.stopp.set
    with pytest.raises(iv.Angehalten):
        b.g.frage("Was reizt Sie an der Stelle?")
    assert b.t < 3.2 and not b.g.an


def test_schweigt_er_kommt_ein_hinweis_und_beim_zweiten_mal_ist_schluss():
    b = Bude()
    assert "Hinweis" in b.g.frage("Was ist eine Determinante?") and b.g.an
    assert "Nicht nochmals fragen" in b.g.frage("Denken Sie an eine Fläche.") and not b.g.an


def test_eine_sehr_lange_antwort_kommt_in_zwei_teilen():
    b = Bude([(2.0 + n * 10, f"Satz {n} von vielen.", 9.9) for n in range(1, 30)])
    text = b.g.frage("Erzählen Sie von sich.")
    assert "antwortet noch" in text and "Satz 5" in text and b.t < 240  # vor den fünf Minuten von Claude Code
    b.sagt = b.sagt[:2]
    rest = b.g.frage("")
    assert "Satz 22" in rest and "Satz 5" not in rest and len(b.g.verlauf) == 1 and "Satz 22" in b.g.verlauf[0][1]


def test_wie_bitte_wiederholt_die_frage_ohne_claude():
    b = Bude([(4.0, "Wie bitte?", 1), (12.0, "Fünf Leute waren es.", 1)])
    assert "Fünf Leute" in b.g.frage("Wie gross war das Team?") and [s for _, s in b.gesagt] == ["Wie gross war das Team?"] * 2


@pytest.mark.parametrize("text, frage, bleibt", [("bei uns bewerben? Ja, also ich mag Banken", "Warum möchten Sie sich bei uns bewerben?", "Ja, also ich mag Banken"), ("Sie sich bei uns bewerben", "Warum möchten Sie sich bei uns bewerben?", ""),
                                                 ("Ich möchte mich bewerben, weil", "Warum möchten Sie sich bei uns bewerben?", "Ich möchte mich bewerben, weil"), ("Ja", "Ja oder nein?", "Ja")])
def test_das_ende_seiner_eigenen_frage_gehoert_nicht_zur_antwort(text, frage, bleibt):
    assert ohne_eigenes(text, frage) == bleibt


def test_saetze_die_nur_so_aehnlich_klingen():
    assert not any(map(will_aufhoeren, ("Das reicht mir als Herausforderung nicht", "Danke", "Ich habe Schluss gemacht mit dem Projekt", "Am Ende lief es", "Das hat gereicht")))
    assert not any(map(denkt_nach, ("Moment, das war 2024", "Ich habe überlegt, wie es schneller geht", "Gut, dann habe ich gekündigt")))


# -- im Hauptprogramm ----------------------------------------------------------------------------------------------------------------------------
def bis(bedingung, s=8.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    assert bedingung()


@pytest.fixture
def d(bau, monkeypatch):  # noqa: F811
    monkeypatch.setattr(iv, "RUHE", {"gespraech": 0.15, "abfragen": 0.1})
    monkeypatch.setattr(iv, "RUHE_TASTE_S", 0.05)
    d = bau()
    d.ohr.ins_wort, d.ohr.erkennt_taste, d.ohr.redet, d.ohr.satz_laeuft, d.ohr.begonnen = [], threading.Event(), lambda: False, lambda fremd=False: None, {}
    g = d.werkzeuge.gespraech
    g.redet, d.figur.gemeint = d._antwortet_noch, d.spricht_ihn_an
    return d


def fragt(satz, **mehr): return at.antwort(at.ruf("gespraech", satz=satz, **mehr))


def test_ein_ganzes_gespraech_ohne_name_und_ohne_taste(d):
    d.claude.antworten = [fragt("Guten Tag. Warum möchten Sie bei uns arbeiten?"), fragt("Spannend. Was genau war Ihr Anteil daran?"), at.antwort(at.text("Gut war, dass Sie ein Beispiel hatten."))]
    d.satz("Spiel den Interviewer für mein Gespräch bei der Bank", True)
    g = d.werkzeuge.gespraech
    bis(lambda: g.wartet)
    assert d.figur.pruefe() == "listening" and d.mund.gesagt == ["Guten Tag. Warum möchten Sie bei uns arbeiten?"]
    d.satz("Weil ich Zahlungssysteme mag und schon eines gebaut habe", False)
    bis(lambda: len(d.mund.gesagt) == 2 and g.wartet)
    assert "Weil ich Zahlungssysteme mag" in d.claude.zurueck and d._auftrag_mit_taste is False
    d.satz("Danke, das reicht", False)
    fertig(d)
    assert "Rückmeldung" in d.claude.zurueck and d.mund.gesagt[-1] == "Gut war, dass Sie ein Beispiel hatten." and len(d.claude.auftraege) == 1
    assert not g.an and "Weil ich Zahlungssysteme mag" in d.hirn.verlauf[-1][2]  # "Wie hätte ich das besser gesagt?" geht danach noch
    assert d.figur.pruefe() == "idle"


def test_stopp_mitten_im_gespraech(d):
    d.claude.antworten = [fragt("Was reizt Sie daran?")]
    d.satz("Frag mich zu Analysis ab", True)
    bis(lambda: d.werkzeuge.gespraech.wartet)
    d.satz("Stopp", False)
    fertig(d)
    assert len(d.mund.gesagt) == 1 and not d.werkzeuge.gespraech.an and d.claude.auftraege == ["Frag mich zu Analysis ab"]


def test_eine_bitte_dazwischen_erledigt_claude_und_das_gespraech_geht_weiter(d):
    d.claude.antworten = [fragt("Was ist ein Eigenwert?", art="abfragen"), at.antwort(at.ruf("oeffne", name="Spotify")), fragt("Nochmals: Was ist ein Eigenwert?", art="abfragen"), at.antwort(at.text("Alles richtig."))]
    d.satz("Frag mich zu Lineare Algebra ab", True)
    g = d.werkzeuge.gespraech
    bis(lambda: g.wartet)
    d.satz("Morph, mach mir zuerst Spotify auf", False)
    bis(lambda: len(d.mund.gesagt) == 2 and g.wartet)
    assert ("oeffne", "Spotify") in d.haende.tat and g.an and len(d.claude.auftraege) == 1
    d.satz("Der Faktor, um den ein Eigenvektor gestreckt wird", False)
    fertig(d)
    assert len(d.claude.auftraege) == 1 and d.mund.gesagt[-1] == "Alles richtig."


def test_tut_claude_danach_etwas_anderes_gilt_ein_satz_wieder_wie_immer(d):
    """"Vergiss das, such mir Flüge": Ein Zuruf dazu erreicht Claude sofort, statt als Antwort liegen zu bleiben."""
    d.claude.antworten = [fragt("Was reizt Sie daran?"), at.antwort(at.ruf("oeffne", name="Spotify")), at.antwort(at.text("Fertig."))]
    d.satz("Spiel den Interviewer", True)
    bis(lambda: d.werkzeuge.gespraech.wartet)
    d.satz("Vergiss das Gespräch, mach mir Spotify auf", True)
    bis(lambda: ("oeffne", "Spotify") in d.haende.tat)
    assert not d.werkzeuge.gespraech.an and d._gespraech() is None
    fertig(d)


def test_was_das_programm_sofort_kann_stoert_das_gespraech_nicht(d):
    d.claude.antworten = [fragt("Was reizt Sie daran?"), at.antwort(at.text("Fertig."))]
    d.satz("Spiel den Interviewer", True)
    bis(lambda: d.werkzeuge.gespraech.wartet)
    d.satz("Morph, was hat das gekostet?", False)
    time.sleep(0.4)
    assert d.werkzeuge.gespraech.wartet and any("Cent" in s for s in d.mund.gesagt)
    d.satz("Schluss", True)
    fertig(d)


def test_die_eigene_stimme_ist_nie_eine_antwort(d):
    d.claude.antworten = [fragt("Was reizt Sie an dieser Stelle?"), at.antwort(at.text("Fertig."))]
    d.satz("Spiel den Interviewer", True)
    g = d.werkzeuge.gespraech
    bis(lambda: g.wartet)
    d.satz("Was reizt Sie an dieser Stelle?", False, eigen=True, nr=7)
    d.satz("Untertitel der Amara.org-Community", False, nr=8)
    time.sleep(0.4)
    assert g.wartet and g._post.empty()
    d.ohr.ins_wort = [9]  # er antwortete gleich in die letzten Worte hinein
    d.satz("dieser Stelle? Vor allem das Team.", False, eigen=True, nr=9)
    bis(lambda: not g.wartet)
    assert g.verlauf[0][1] == "Vor allem das Team."
    fertig(d)


def test_hoert_das_ohr_nur_mit_taste_sagt_er_es_einmal(d):
    from dirigent.texte import T
    g = d.werkzeuge.gespraech
    g.ohr_offen, g.hinweis_taste = lambda: False, lambda: T("gespraech.taste")
    d.claude.antworten = [fragt("Warum wir?"), fragt("Und sonst?"), at.antwort(at.text("Fertig."))]
    d.satz("Spiel den Interviewer", True)
    for n, antwort in enumerate(("Wegen des Teams", "Schluss"), 1):
        bis(lambda: len(d.mund.gesagt) == n and g.wartet)
        d.satz(antwort, True)
    fertig(d)
    assert d.mund.gesagt[:2] == ["Warum wir? Zum Antworten halten Sie die Sprechtaste.", "Und sonst?"]


@pytest.mark.parametrize("satz", ["Spiel den Interviewer für mein Gespräch bei der Migros", "Frag mich zu Analysis ab", "Frag mich die Vokabeln ab", "Kannst du mich zu Kapitel 3 abfragen?", "Üb mit mir das Bewerbungsgespräch bei Google",
                                  "Ich habe morgen ein Interview bei Contoso, können wir das üben?", "Quiz mich über Lineare Algebra", "Play the interviewer for my interview at Google", "Quiz me on linear algebra"])
def test_der_wunsch_geht_immer_an_claude(d, satz):
    assert weiche.verstehe(satz).art == "frei"
    d.satz(satz, True)
    fertig(d)
    assert d.claude.auftraege == [satz]


def test_helfer_fuehren_keine_gespraeche_und_das_werkzeug_nennt_die_regeln():
    from dirigent.werkzeuge import EIGENE
    text = next(w["description"] for w in EIGENE if w["name"] == "gespraech")
    assert "gespraech" in NUR_DIRIGENT and "gespraech" in EIGENE_NAMEN and all(x in text for x in ("EINE Frage", "Haken Sie nach", "zwei Dinge gut, zwei zu verbessern", "`dokument`", "Beispiel"))
    assert ohr.FREI_MAX_S < iv.HOECHSTENS_S < 300


# -- Eine Programmieraufgabe -------------------------------------------------------------
def test_an_einer_aufgabe_darf_er_lange_still_sein():
    """Im Editor tippt er minutenlang. Vorher hiess das nach 45 Sekunden "Er kommt nicht weiter" und nach dem zweiten Mal "er ist wohl weg", und das Gespräch war zu Ende."""
    b = Bude()
    text = b.g.frage("Hier ist die Aufgabe. Wie gehen Sie vor?", "aufgabe")
    assert 85 < b.t < 100 and "arbeitet still" in text and "leerem satz" in text and b.g.an
    for _ in range(5):
        assert "arbeitet still" in b.g.frage("", "aufgabe") and b.g.an
    b.sagt = [(b.t + 30, "Ich nehme eine Hashmap, dann muss ich nur einmal durch.", 3)]
    text = b.g.frage("", "aufgabe")
    assert "«Ich nehme eine Hashmap, dann muss ich nur einmal durch.»" in text and "Bild" in text and "nie die Lösung" in text and len(b.gesagt) == 1
    for _ in range(iv.STILL_MAL - 1):
        b.g.frage("", "aufgabe")
    assert b.g.an and "wohl weg" in b.g.frage("", "aufgabe") and not b.g.an  # eine Viertelstunde lang nichts


@pytest.mark.parametrize("satz", ["Fertig.", "I'm done", "Okay, that's it", "So, das war's"])
def test_fertig_gilt_der_aufgabe_und_nicht_dem_gespraech(satz):
    b = Bude([(9.0, satz, 1)])
    text = b.g.frage("Schreiben Sie es im Editor.", "aufgabe")
    assert b.g.an and "Laufzeit" in text and "Ihre Rückmeldung, als" not in text


def test_am_schluss_gehoert_die_loesung_zur_rueckmeldung():
    b = Bude([(9.0, "Fertig, läuft in linearer Zeit.", 1), (30.0, "Danke, das reicht.", 1)])
    b.g.frage("Schreiben Sie es im Editor.", "aufgabe")
    text = b.g.frage("Und bei einer leeren Liste?")
    assert not b.g.an and "zwei, die besser gehen" in text and "Programmieraufgabe" in text and "Randfall" in text
    b = Bude([(4.0, "Danke, das reicht.", 1)])
    assert "Programmieraufgabe" not in b.g.frage("Was reizt Sie an der Stelle?")
    b = Bude([(4.0, "Danke, das reicht für heute.", 1)])
    assert "Programmieraufgabe" in b.g.frage("Hier ist die Aufgabe.", "aufgabe") and not b.g.an  # aufhören kann er auch mitten darin
    b = Bude([(4.0, "Fertig. Danke, das reicht.", 1)])
    b.g.frage("Hier ist die Aufgabe.", "aufgabe")
    assert not b.g.an


def test_nach_drei_antworten_erinnert_das_werkzeug_einmal_an_die_aufgabe():
    """Mit echtem Claude (Opus 5.6, 23.12.): Vorher hakte er viermal beim selben Projekt nach, und eine Programmieraufgabe kam nie."""
    b = Bude()
    texte = []
    for n in range(5):
        b.sagt = [(b.t + 5, f"Antwort {n}.", 1)]
        texte.append(b.g.frage(f"Frage {n}?"))
    assert [n for n, t in enumerate(texte) if "kommt jetzt die Programmieraufgabe" in t] == [2]
    b = Bude()
    for n, art in enumerate(("gespraech", "aufgabe", "gespraech", "gespraech")):
        b.sagt = [(b.t + 5, f"Antwort {n}.", 1)]
        assert "kommt jetzt" not in b.g.frage(f"Frage {n}?", art)


@pytest.mark.parametrize("satz", ["Gib mir eine Coding-Frage", "Give me a coding question", "Stell mir eine Programmieraufgabe", "Gib mir eine LeetCode-Aufgabe", "Give me a LeetCode problem", "Ask me a coding question", "Gib mir ein Coding Problem"])
def test_eine_aufgabe_kann_er_direkt_verlangen(d, satz):
    assert iv.will_ueben(satz) and weiche.verstehe(satz).art == "frei"
    d.claude.antworten = [fragt("Finden Sie zwei Zahlen mit dieser Summe.", art="aufgabe"), at.antwort(at.text("Gut."))]
    d.satz(satz, False) if satz.startswith("Morph") else d.satz(f"Morph, {satz}", False)
    bis(lambda: d.werkzeuge.gespraech.wartet)
    d.satz("Danke, das reicht", False)
    fertig(d)
    assert d.mund.gesagt[0] == "Finden Sie zwei Zahlen mit dieser Summe."


def test_zu_jeder_antwort_kommt_ein_bild_von_dort_wo_er_schreibt(d):
    d.claude.antworten = [at.antwort(at.ruf("zeichne", formen=[{"form": "liste", "text": "Aufgabe", "eintraege": ["Zwei Zahlen mit Summe k", "[2, 7, 11], k = 9 → [0, 1]"]}], dauer_s=3600), at.ruf("gespraech", satz="Die Aufgabe steht da. Wie gehen Sie vor?", art="aufgabe")),
                          fragt("Welche Laufzeit hat das?"), at.antwort(at.text("Sauber gelöst."))]
    wechsel = []
    d.haende.vorn_mitte, d.werkzeuge.augen.wechsel_zu = lambda: (-500, 300), lambda x, y: wechsel.append((x, y)) or False
    d.satz("Gib mir eine Coding-Frage", True)
    g = d.werkzeuge.gespraech
    bis(lambda: g.wartet)
    vorher = d.werkzeuge.augen.bilder
    d.satz("Mit einer Hashmap, einmal durch", False)
    bis(lambda: len(d.mund.gesagt) == 2 and g.wartet)
    assert d.werkzeuge.augen.bilder == vorher + 1 and wechsel == [(-500, 300)] and "Mit einer Hashmap" in d.claude.zurueck
    assert [f["form"] for _, _, f in d.werkzeuge.zeichnungen if f["form"] == "liste"] == ["liste"]  # die Aufgabe steht noch da
    d.satz("Linear. Danke, das reicht", False)
    fertig(d)
    assert d.werkzeuge.augen.bilder == vorher + 1  # nach einer gewöhnlichen Frage keines


def test_was_claude_dazu_liest_bleibt_kurz():
    from dirigent.werkzeuge import EIGENE
    text = next(w["description"] for w in EIGENE if w["name"] == "gespraech")
    assert all(x in text for x in ("höchstens 25 Wörter", "Programmieraufgabe", "LeetCode", "verraten Sie nie die Lösung", "art aufgabe")) and len(text) < 2700
