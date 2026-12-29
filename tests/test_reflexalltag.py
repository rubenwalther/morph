"""Reflexe im Alltag (everyday_reflexes.py): Was er oft will, geht sofort, auch mit anderem Inhalt; er schlägt es selbst vor, behält das Beste, und wenn einer bricht, fragt er."""
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.addon_host import addons  # noqa: E402
from morph.reflex import everyday_reflexes as ra  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.reflex.everyday_reflexes import Attempt, Pattern, Recurring, Collection, norm_with_slots, words_of  # noqa: E402
from morph.common.deeds import Deed  # noqa: E402
from morph.desktop.uia import Element  # noqa: E402
from test_alltag import antwort, blasen, fertig, sagen  # noqa: E402
from test_alltag import bau as alltag_bau  # noqa: E402,F401  eine Vorrichtung
from videoseite import Browser  # noqa: E402

SAETZE = ["spiel {lied} auf youtube", "kannst du {lied} auf youtube abspielen", "mach {lied} an auf youtube", "ich will {lied} auf youtube hören", "play {lied} on youtube"]


# -- was ein Satz meint --------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, lied", [
    ("Spiel Thunderstruck auf YouTube.", "Thunderstruck"), ("Spiel mir mal bitte Bohemian Rhapsody von Queen auf YouTube", "Bohemian Rhapsody von Queen"), ("Kannst du mir mal Let It Be auf YouTube spielen?", "Let It Be"),
    ("Auf YouTube bitte Thunderstruck spielen", "Thunderstruck"), ("Spiel auf YouTube mal AC/DC, Highway to Hell", "AC/DC, Highway to Hell"), ("Spiel mir mal Don't Stop Me Now bitte auf YouTube", "Don't Stop Me Now"),
    ("Mach doch mal schnell Numb von Linkin Park an auf YouTube", "Numb von Linkin Park"), ("Ich will jetzt eben kurz Thunderstruck auf YouTube hören", "Thunderstruck"), ("Spiel Simon und Garfunkel auf YouTube", "Simon und Garfunkel"),
    ("Play This Is America on YouTube", "This Is America"), ("Spiel die Ärzte auf Youtube", "die Ärzte"),
    ("spiel thunderstruck auf youtube bro", "thunderstruck"), ("Spiel nochmal Numb auf YouTube bitte danke", "Numb"), ("Spiel Rocket Man auf YouTube", "Rocket Man"),
    # im Zweifel Claude: zeigt auf etwas, sagt mehr, verneint, fragt, oder meint etwas anderes
    *((s, None) for s in ("Spiel das auf YouTube", "Spiel etwas Ruhiges auf YouTube", "Spiel das Lied von gestern auf YouTube", "Spiel Thunderstruck auf YouTube und dann mach lauter", "Spiel Thunderstruck und mach lauter auf YouTube",
                         "Spiel Thunderstruck nicht auf YouTube", "Wie spiele ich ein Lied auf YouTube?", "play that on youtube", "Spiel Thunderstruck", "Spiel den Interviewer für mich", "Spiel Thunderstruck auf Spotify", "Lösch Thunderstruck auf YouTube",
                         "Spiel auf YouTube", "Zeig mir, wie man auf YouTube ein Video spielt", "Mach YouTube auf und spiel Thunderstruck", "Spiel was auf YouTube", "Spiel mal so richtig laut Numb auf YouTube", ""))])
def test_ein_satz_mit_anderem_inhalt_und_im_zweifel_nie(satz, lied):
    s = Collection()
    s.reflexes["youtube"] = {"name": "youtube", "titel": "YouTube", "saetze": SAETZE, "schwach": [], "schritte": [{"tu": "webseite", "was": "https://www.youtube.com/results?search_query={lied}"}], "kann": True}
    m = s.meant(satz)
    assert (m and m[1]) == (lied and {"lied": lied})


def test_ohne_platz_mit_zwei_plaetzen_und_wenn_zwei_gleich_gut_passen():
    def passt(muster, satz):
        return (r := Pattern(norm_with_slots(muster)).fits(words_of(satz), satz)) and r[1]
    assert passt("öffne meine wetter seite", "Öffne mal meine Wetter-Seite") == {} and passt("öffne meine wetter seite", "Öffne meine Wetter-Seite und lösch sie") is None
    assert passt("verbindung von {a} nach {b}", "Bitte mal die Verbindung von Bern nach Zürich HB") == {"a": "Bern", "b": "Zürich HB"} and passt("verbindung von {a} nach {b}", "Verbindung nach Bern von Genf") is None
    assert not Pattern("spiel {lied}").is_strong and Pattern("spiel {lied} auf youtube").is_strong  # "Spiel {lied}" passt auch zu "Spiel den Interviewer"
    s, eins = Collection(), {"titel": "A", "saetze": ["zeig {was} im kalender"], "schwach": [], "schritte": [{"tu": "tippe", "was": "{was}"}], "kann": True}
    s.reflexes = {"a": {**eins, "name": "a"}, "b": {**eins, "name": "b"}}
    assert s.meant("Zeig Zahnarzt im Kalender") is None  # zwei: Das entscheidet Claude


def test_er_lernt_wie_der_nutzer_redet():
    assert ra.pattern_from("Hau mal Thunderstruck auf YouTube rein", {"lied": "Thunderstruck"}) == "hau mal {lied} auf youtube rein"
    assert ra.pattern_from("Spiel was Ruhiges auf YouTube", {"lied": "lofi beats"}) == ""  # den Inhalt dachte sich Claude aus
    assert ra.pattern_from("Spiel Thunderstruck", {"lied": "Thunderstruck"}) == ""  # zu wenig, um es beim nächsten Mal sicher zu erkennen


def test_der_inhalt_kann_aus_einer_adresse_keine_andere_machen():
    s = [{"tu": "webseite", "was": "https://www.youtube.com/results?search_query={x}"}, {"tu": "webseite", "was": "https://de.wikipedia.org/wiki/{x}"}, {"tu": "tippe", "was": "Hallo {x}", "feld": "Name"}]
    a, b, c = ra.fill(s, {"x": "AC/DC & Co#../x?y=1"})
    assert a["was"].endswith("search_query=AC%2FDC+%26+Co%23..%2Fx%3Fy%3D1") and b["was"].endswith("/wiki/AC%2FDC%20%26%20Co%23..%2Fx%3Fy%3D1") and c["was"] == "Hallo AC/DC & Co#../x?y=1"
    for boese in ({"tu": "befehl", "was": "echo {x}"}, {"tu": "taste", "was": "{x}"}):
        with pytest.raises(ra.ReflexError):
            ra.check_steps([boese])


def test_der_erste_treffer_der_passt():
    e = [Element("hyperlink", n, x, y) for n, x, y in (("Startseite", 40, 20), ("Thunderstruck Cover, Klavier", 300, 500), ("AC/DC - Thunderstruck (Official Video)", 300, 200), ("Werbung: Autos", 300, 90))]
    assert ra.best_match("Thunderstruck", e).y == 200 and ra.best_match("Sanderstruck von ACDC", e).y == 200  # verhört
    assert ra.best_match("Bohemian Rhapsody", e) is None and ra.best_match("Bohemian Rhapsody", e, [0.3, 0.2], (0, 0, 1000, 1000)).y == 200  # nennt ihn keiner: dort, wo es letztes Mal lag
    assert ra.best_match("Bohemian Rhapsody", e, [0.9, 0.9], (0, 0, 1000, 1000)) is None


# -- was er oft will ---------------------------------------------------------------------------------------------------------------------------------------------
def tat(name, ding="", typ="", **daten): return Deed(name, ding, daten.get("text", ""), "", "", 0.0, 1, typ, "chrome.exe", daten)
def youtube(was): return [tat("webseite", "youtube.com", url=f"https://www.youtube.com/results?search_query={was}"), tat("left_click", f"{was} Video", "hyperlink")]


def test_beim_dritten_mal_auch_mit_anderem_inhalt_und_nie_wieder_nach_einem_nein(tmp_path):
    uhr = [1e9]
    o = Recurring(tmp_path / "o.json", lambda: uhr[0])
    g = o.ran("Spiel Thunderstruck auf YouTube", youtube("Thunderstruck"), 8.0)
    assert o.expected("Mach mal Yesterday auf YouTube an") == ""
    assert o.ran("Mach Yesterday an auf YouTube", youtube("Yesterday"), 10.0) == g and o.seconds(g) == 9.0
    o.ran("Mach den Titel im Word fett", [tat("left_click", "Fett", "button")], 4.0)
    assert o.ran("Schreib den Bericht im YouTube Stil", [tat("type", "Dokument", "document", text="...")], 9.0) != g  # ein gemeinsames Wort, andere Handgriffe
    o = Recurring(tmp_path / "o.json", lambda: uhr[0])  # auch nach einem Neustart
    assert o.expected("Spiel mal Numb auf YouTube") == g and o.expected("Mach den Absatz kursiv") == ""
    roh = (tmp_path / "o.json").read_text()
    assert not any(w in roh.lower() for w in ("thunder", "youtub", "yesterday", "spiel"))  # auf der Platte nur Prüfsummen
    o.remember(g, nein=True)
    uhr[0] += 400 * 86400
    o = Recurring(tmp_path / "o.json", lambda: uhr[0])
    for w in ("A", "B", "C", "D"):
        assert not o.may_ask(g)
    assert o.expected("Spiel Numb auf YouTube") == ""


def test_was_lange_her_ist_oder_falsch_war_zaehlt_nicht():
    uhr = [1e9]
    o = Recurring(None, lambda: uhr[0])
    o.ran("Spiel Eins auf YouTube", youtube("Eins"), 5)
    uhr[0] += 90 * 86400
    g = o.ran("Spiel Zwei auf YouTube", youtube("Zwei"), 5)
    assert o.times(g) == 1
    o.ran("Spiel Drei auf YouTube", youtube("Drei"), 5)
    o.was_wrong()
    assert o.times(g) == 1 and o.ran("Öffne Spotify", [Deed("oeffne", "spotify", "", "", "", 0.0, 1)], 1) == ""  # das geht schon ohne Claude


# -- behalten ------------------------------------------------------------------------------------------------------------------------------------------------------
def neu(**mehr): return {"name": "yt", "titel": "Yt", "wofuer": "", "saetze": ["spiel {lied} auf youtube"], "schritte": [{"tu": "webseite", "was": "https://y.com/?q={lied}"}, {"tu": "klick", "was": "{lied}", "passt": True}], "art": "hand", "vorher_s": 9.0, **mehr}
def gut(s): return Attempt(True, "", s, [s / 2, s / 2], 2)
def halb(n, s=3.0): return Attempt(False, "HALT", s, [1.0] * (n + 1), 2)


def test_jeder_bessere_versuch_ist_sofort_auf_der_platte_und_ein_schlechterer_ersetzt_nie(tmp_path):
    pfad = tmp_path / "r.json"
    s = Collection(pfad)

    def platte(): return Collection(pfad).reflexes["yt"]
    assert s.keep(neu(), halb(0)) and platte()["kann"] is False
    assert s.keep(neu(), halb(1)) and platte()["sitzen"] == 1 and not s.keep(neu(), halb(0))
    assert s.keep(neu(), gut(2.0)) and platte()["kann"] and platte()["nachher_s"] == 2.0
    for schlechter in (halb(1), gut(2.4), gut(1.99)):  # hängt, langsamer, nur um Haaresbreite schneller
        assert not s.keep(neu(saetze=["hau {lied} rein auf youtube"]), schlechter) and platte()["nachher_s"] == 2.0
    assert "hau {lied} rein auf youtube" in platte()["saetze"] and "spiel {lied} auf youtube" in platte()["saetze"]  # was er dabei sagte, bleibt trotzdem
    assert s.keep(neu(), gut(1.0)) and platte()["nachher_s"] == 1.0
    assert not s.keep(neu(), halb(1), is_different=True) and platte()["nachher_s"] == 1.0  # auch auf Wunsch etwas anderes: erst, wenn es geht
    assert s.keep(neu(), gut(3.0), is_different=True) and platte()["nachher_s"] == 3.0
    pfad.write_text("{kaputt")
    assert Collection(pfad).reflexes == {} and pfad.with_suffix(".kaputt").exists()


def test_vergessen_umbenennen_und_wieder_holen(tmp_path):
    s = Collection(tmp_path / "r.json")
    s.keep(neu(), gut(1.0))
    assert s.rename("Yt", "Musik an")["titel"] == "Musik an" and s.meant("Spiel Numb auf YouTube")[0]["name"] == "musik an"
    assert s.forget("musik")["name"] == "musik an" and s.meant("Spiel Numb auf YouTube") is None and s.bring_back()["name"] == "musik an"


# -- im ganzen Programm, wie er es benutzt ---------------------------------------------------------------------------------------------------------------------
SCHRITTE = [{"tu": "webseite", "was": "https://www.youtube.com/results?search_query={lied}"}, {"tu": "klick", "was": "{lied}", "passt": True}]


@pytest.fixture
def bau(alltag_bau, tmp_path):  # noqa: F811
    """Das Hauptprogramm mit einem nachgebauten Browser, Claude spielt vom Zettel. Karten: Nur bei Wichtigem, wie auf seinem PC."""
    offen = []

    def neu(*a, kann=False, **kw):
        d = alltag_bau(*a, **kw)
        b = Browser()
        d.config["freigabe"]["karten"] = "wichtig"
        w = d.tools
        d.hands = d.hand = w.hands = b
        w.clock, w.sleep = b.clock, b.clock.sleep
        d.log.lines.clear()
        w.features.no_modes = d.no_modes
        w.user.interjection_waits, w.user.interjections = d.everyday.interjection_waits, d.everyday.interjections
        d.everyday_reflexes = ra.set_up(d, True, tmp_path)
        offen.append(d)
        if kann:
            d.everyday_reflexes.collection.keep({"name": "youtube", "titel": "Youtube", "wofuer": "", "saetze": SAETZE, "schritte": ra.check_steps(SCHRITTE), "art": "hand", "vorher_s": 9.0}, gut(2.0))
        return d
    yield neu
    ra.switch(False)


def rufe(d, *antworten): d.claude.antworten = [a if hasattr(a, "content") else antwort(a) for a in antworten]
def wie_claude(lied): return (at.antwort(at.ruf("webseite", url=f"https://www.youtube.com/results?search_query={lied}")), at.antwort(at.ruf("klick_element", name=f"{lied} (Official Video)")), antwort("OK"))
def ueben(lied, zweiter="", **mehr):
    return at.antwort(at.ruf("reflex", tu="ueben", name="Youtube", saetze=SAETZE, schritte=SCHRITTE, inhalt=[{"platz": "lied", "wert": lied}], **({"zweiter": [{"platz": "lied", "wert": zweiter}]} if zweiter else {}), **mehr))
def momente(d): return [p for p in d.momente]


def addons_attrappe(sieht):
    """addons.Addons, so weit die Reflexe es kennen; zeigt alles."""
    return N(reflex=lambda data, thing="", fallback=None: sieht(data) or True, warm_up=lambda reason: None, cool_down=lambda: None, task_ended=lambda result, meant: None, is_visible=False, pids=set(), runs={}, now_running=lambda: [], note_way=lambda *a: None, new_task=lambda: None, halt=lambda *a: False, check=lambda: None, close=lambda: None, folder=lambda o: None)
def art(d, was): return [z for z in d.log.lines if z["ereignis"] == was]


def test_vom_dritten_mal_ueber_das_ja_zum_reflex_der_ohne_claude_mit_anderem_inhalt_laeuft(bau):
    d = bau()
    gesehen = []
    d.addons = addons_attrappe(lambda daten: gesehen.append(("reflex", daten)))
    b = d.tools.hands
    for i, lied in enumerate(("Thunderstruck", "Yesterday")):
        rufe(d, *wie_claude(lied))
        sagen(d, f"Spiel {lied} auf YouTube")
        assert "[Programm]" not in d.claude.zurueck and d.everyday.offer is None
    rufe(d, wie_claude("Numb")[0], at.antwort(*wie_claude("Numb")[1].content, at.ruf("reflex", tu="vorschlagen", name="Youtube")), "OK")
    zurueck, stream = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: zurueck.append(str(messages[-1]["content"])) or stream(messages=messages, **kw)
    sagen(d, "Mach mal Numb auf YouTube an")
    assert sum("[Programm] So etwas verlangte er schon 2 Mal" in z for z in zurueck) >= 1 and "[Programm]" not in zurueck[0]  # erst mit dem ersten Ergebnis: Der Anfang kostet nichts
    assert "Das wollten Sie jetzt schon 3 Mal" in blasen(d) and d.everyday.offer is not None
    rufe(d, ueben("Numb", "Hey Jude"), "Ich spiele jetzt jedes Lied auf YouTube sofort.")
    n = len(b.gespielt)
    sagen(d, "Ja, mach")
    assert b.gespielt[n:] == ["Hey Jude (Official Video)", "Numb (Official Video)"]  # mit einem anderen Inhalt geübt, und am Schluss läuft, was er wollte
    assert "Er sagte «Spiel Thunderstruck auf YouTube»" in str(zurueck) and [g[1]["was"] for g in gesehen] == ["gelernt"] and gesehen[0][1]["naht"] is False
    n = len(d.claude.auftraege)
    sagen(d, "Spiel mir bitte Bohemian Rhapsody von Queen auf YouTube")
    assert len(d.claude.auftraege) == n and b.gespielt[-1] == "Bohemian Rhapsody von Queen (Official Video)" and gesehen[-1][1]["was"] == "angewendet"
    assert "Reflexe für den Alltag" in d.tools.knowledge_text() and "'Youtube' {lied}" in d.tools.knowledge_text()
    assert not [z for z in d.log.lines if any(w in json.dumps(z) for w in ("Bohemian", "Hey Jude")) and z["ereignis"].startswith("reflex")]  # im Protokoll nur Zahlen


def test_nein_dann_nie_wieder_und_nie_zwei_angebote(bau):
    d = bau()
    for lied in ("Eins", "Zwei", "Drei"):
        a, k, o = wie_claude(lied)
        rufe(d, a, k, o) if lied != "Drei" else rufe(d, a, at.antwort(*k.content, at.ruf("reflex", tu="vorschlagen", name="Youtube")), o)
        sagen(d, f"Spiel {lied} auf YouTube")
        assert "zweimal so" not in blasen(d)  # routine_matching.RepeatedTasks fragt nicht auch noch
    assert d.everyday.offer is not None
    sagen(d, "Nein, lass mal")
    assert "dafür frage ich nicht mehr" in blasen(d)
    for lied in ("Vier", "Fünf", "Sechs"):
        rufe(d, *wie_claude(lied))
        sagen(d, f"Spiel {lied} auf YouTube")
        assert "[Programm]" not in d.claude.zurueck and d.everyday.offer is None


@pytest.mark.parametrize("fall", ["pause", "spiel", "weg"])
def test_ein_angebot_faellt_aus_wenn_es_stoert_und_kommt_danach_doch(bau, fall):
    d = bau()
    {"pause": lambda: d.offers.has_asked(), "spiel": lambda: setattr(d, "_in_a_game", True), "weg": lambda: setattr(d.tools, "_way", "weg")}[fall]()

    def lauf(lied):
        a, k, o = wie_claude(lied)
        rufe(d, a, at.antwort(*k.content, at.ruf("reflex", tu="vorschlagen", name="Youtube")), o)
        sagen(d, f"Spiel {lied} auf YouTube")
    for lied in ("Eins", "Zwei", "Drei"):
        lauf(lied)
    assert d.everyday.offer is None and art(d, "angebot_faellt_aus") and not art(d, "reflex_angeboten")
    d.offers.last, d._in_a_game, d.tools._way = 0.0, False, ""
    lauf("Vier")
    assert d.everyday.offer is not None and "Das wollten Sie jetzt schon 4 Mal" in blasen(d)
    sagen(d, "Nein, jetzt nicht")
    assert "frage ich nicht mehr" not in blasen(d) and not any(g.get("nein") for g in d.everyday_reflexes.recurring.groups.values())


def test_claude_findet_dass_es_sich_nicht_eignet(bau):
    d = bau()
    for lied in ("Eins", "Zwei", "Drei"):
        rufe(d, *wie_claude(lied))
        sagen(d, f"Spiel {lied} auf YouTube")
    assert d.everyday.offer is None  # er bekam den Hinweis und schlug nichts vor: Dabei bleibt es


@pytest.mark.parametrize("satz", ["Kannst du das schneller machen?", "Geht das auch schneller", "Das dauert zu lange"])
def test_schneller_macht_gleich_einen_reflex(bau, satz):
    d = bau()
    rufe(d, *wie_claude("Numb"))
    sagen(d, "Spiel Numb auf YouTube")
    erste, stream = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: erste.append(str(messages[0]["content"])) or stream(messages=messages, **kw)
    rufe(d, ueben("Numb"), "Ab jetzt sofort.")
    sagen(d, satz)
    assert "Er will, dass so etwas schneller geht" in erste[0] and "webseite https://www.youtube.com/results" in erste[0] and d.everyday_reflexes.collection.reflexes["youtube"]["kann"]


def test_bei_zweifel_ruft_claude_ihn_selbst_und_beim_naechsten_mal_geht_es_ohne(bau):
    d = bau(kann=True)
    rufe(d, at.antwort(at.ruf("reflex", tu="laufen", name="Youtube", inhalt=[{"platz": "lied", "wert": "Numb"}])), "OK")
    sagen(d, "Hau mal Numb auf YouTube rein")
    assert len(d.claude.auftraege) == 1 and d.tools.hands.gespielt == ["Numb (Official Video)"]
    sagen(d, "Hau mal Yesterday auf YouTube rein")
    assert len(d.claude.auftraege) == 1 and d.tools.hands.gespielt[-1] == "Yesterday (Official Video)"
    sagen(d, "Nein, ich meinte Spotify")  # dieser Satz meinte etwas anderes: Ab jetzt entscheidet wieder Claude
    rufe(d, "OK")
    n = len(d.claude.auftraege)
    sagen(d, "Hau mal Numb auf YouTube rein")
    assert len(d.claude.auftraege) == n + 1


# -- gebrochen und repariert ------------------------------------------------------------------------------------------------------------------------------------------
def brich(d, satz="Spiel Numb auf YouTube", dann=None):
    """Die Seite ist umgebaut: Der Reflex findet nichts mehr. dann(d) läuft, sobald die Frage dasteht."""
    d.tools.hands.anders = True
    gefragt, sprich = threading.Event(), d._speak

    def horch(t):
        sprich(t)
        if "gebrochen" in t:
            gefragt.set()
    d._speak = horch
    d.tools.sleep = lambda s: (time.sleep(0.002), d.tools.clock.sleep(0.002 if gefragt.is_set() and dann is not None else s))  # er wartet auf den Nutzer: Dann zählt die wirkliche Zeit
    d.take_sentence(satz, False if satz.startswith("Morph") else True)
    if dann is not None:
        assert gefragt.wait(5)
        dann(d)
        gefragt.clear()
    fertig(d)


def test_gebrochen_ohne_antwort_macht_claude_es_gewoehnlich_fertig(bau):
    d = bau(kann=True)
    erste, stream = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: erste.append(str(messages[0]["content"])) or stream(messages=messages, **kw)
    rufe(d, at.antwort(at.ruf("klick_element", name="Video 0")), "OK")
    brich(d)
    assert "Der Reflex ist gebrochen. Soll ich ihn reparieren, oder mache ich es diesmal so?" in blasen(d) and d.tools.hands.gespielt == ["Video 0"]
    assert "Das Programm hat dafür den Reflex 'Youtube' begonnen und angehalten" in erste[0] and "HALT bei Schritt 2 von 2" in erste[0] and "nichts davon doppelt" in erste[0] and "ueben" not in erste[0].split("Auftrag:")[-1]
    r = d.everyday_reflexes.collection.reflexes["youtube"]
    assert r["gebrochen"]["nr"] == 2 and d.everyday.offer is None  # eben gefragt: nicht gleich nochmals
    rufe(d, at.antwort(at.ruf("klick_element", name="Video 1")), "OK")
    n = len(d.tools.hands.besucht)
    sagen(d, "Spiel Yesterday auf YouTube")  # beim nächsten Mal versucht er es nicht erst vergeblich, fragt aber am Schluss
    assert len(d.tools.hands.besucht) == n and "noch gebrochen" in blasen(d) and d.everyday.offer is not None


@pytest.mark.parametrize("satz", ["Morph, ja reparier ihn", "Ja", "Flick das mal"])
def test_repariert_er_passt_er_den_alten_an_und_behaelt_die_naht(bau, satz):
    d = bau(kann=True)
    gesehen = []
    d.addons = addons_attrappe(gesehen.append)
    erste, stream = [], d.claude.stream
    d.claude.stream = lambda messages, **kw: erste.append(str(messages[0]["content"])) or stream(messages=messages, **kw)
    neue = [SCHRITTE[0], {"tu": "klick", "was": "Video 0", "art": "knopf"}]
    rufe(d, at.antwort(at.ruf("reflex", tu="ueben", name="Youtube", schritte=neue, inhalt=[{"platz": "lied", "wert": "Numb"}])), "Repariert.")
    brich(d, dann=lambda d: d.take_sentence(satz, True))
    assert "und er ist gebrochen. Der Nutzer will, dass Sie ihn reparieren" in erste[0] and '"passt": true' in erste[0] and '"ort"' not in erste[0]
    r = d.everyday_reflexes.collection.reflexes["youtube"]
    assert r["gebrochen"] is None and r["naht"] and r["schritte"][1]["was"] == "Video 0" and set(SAETZE) <= set(r["saetze"]) and d.tools.hands.gespielt[-1] == "Video 0"
    assert [g["was"] for g in gesehen] == ["angewendet", "gebrochen", "repariert"] and gesehen[-1]["naht"] and len({g["kennung"] for g in gesehen}) == 1
    assert gesehen[1]["warum"] == "Schritt 2 von 2 ging nicht" and (gesehen[2]["stand"], gesehen[2]["von"]) == (2, 2) and gesehen[2]["versuche"] and "warum" not in gesehen[2]
    n = len(d.claude.auftraege)
    sagen(d, "Spiel Yesterday auf YouTube")
    assert len(d.claude.auftraege) == n and d.tools.hands.gespielt[-1] == "Video 0"


def test_beim_lernen_sagt_er_wie_weit_es_schon_geht_und_gelernt_erst_wenn_es_sitzt(bau):
    """Für Auroras Ring: Jede Wiederholung zählt, was wirklich ging, und geschlossen wird er nur mit einem gemessenen Versuch, der sass."""
    d = bau()
    gesehen = []
    d.addons = addons_attrappe(gesehen.append)
    daneben = [SCHRITTE[0], {"tu": "klick", "was": "Gibt es nicht", "art": "knopf"}]
    rufe(d, at.antwort(at.ruf("reflex", tu="ueben", name="Youtube", saetze=SAETZE, schritte=daneben, inhalt=[{"platz": "lied", "wert": "Numb"}])), ueben("Numb"), "Das kann ich jetzt.")
    sagen(d, "Lern, wie man Lieder auf YouTube spielt")
    assert [(g["was"], g["stand"], g["von"]) for g in gesehen] == [("lernt", 1, 2), ("gelernt", 2, 2)] and max(gesehen[-1]["versuche"]) >= 0.6


def test_was_beim_ueben_nie_lief_zaehlt_auch_nicht_als_gelernt(bau):
    """Vor dem Senden bleibt das Üben jedes Mal stehen: Der Reflex ist brauchbar, aber gemessen ist nur der Weg bis dorthin, und so weit wächst Auroras Ring."""
    d, gesehen, geklickt = bau(), [], []
    d.addons, d.tools.hands.beim_klick = addons_attrappe(gesehen.append), geklickt.append
    rufe(d, at.antwort(at.ruf("reflex", tu="ueben", name="Hallo sagen", saetze=["sag dem team hallo"], schritte=[*NACHRICHT, {"tu": "klick", "was": "Fertig", "art": "knopf"}])), "Gemerkt.")
    sagen(d, "Lern, wie man dem Team Hallo sagt")
    letzter = gesehen[-1]
    assert not geklickt and d.everyday_reflexes.collection.reflexes["hallo sagen"]["kann"] and (letzter["was"], letzter["stand"], letzter["von"]) == ("gelernt", 1, 3)
    assert addons.measured(letzter) is False and addons.measured({**letzter, "stand": 3}) is True


@pytest.mark.parametrize("satz, wie", [("Mach es einfach so", "so"), ("diesmal so", "so"), ("Nein", "so"), ("Nein, nicht reparieren", "so"), ("Ja reparier ihn bitte", "reparieren"), ("Fix it", "reparieren"), ("Just do it this time", "so"),
                                       ("Such mir stattdessen ein Rezept für Lasagne und schreib es auf den Zettel", ""), ("Wie spät ist es", "")])
def test_was_er_auf_die_frage_antwortet(satz, wie):
    assert ra.answer_to_break(satz) == wie


def test_stopp_waehrend_der_frage_haelt_alles_an(bau):
    d = bau(kann=True)
    brich(d, dann=lambda d: d.take_sentence("Stopp", True))
    assert not d.claude.auftraege and not d.tools.hands.gespielt


def test_dafuer_kann_der_reflex_nichts(bau):
    """Er redet hinein, sagt an der Karte Nein, oder die Seite lädt einmal nicht: Gebrochen ist er darum nicht."""
    d = bau(kann=True)
    r = d.everyday_reflexes.collection.reflexes["youtube"]
    for text, bricht in (("HALT ...: Der Nutzer hat das nicht freigegeben.", False), ("HALT ...: nach 8 s lädt die Seite noch oder der Browser", False), ("HALT ...: nach 8 s lädt die Seite noch oder der Browser", True)):
        lauf = Attempt(False, text, 1.0, [1.0], 2, interrupted=ra._NOT_ITS_FAULT.search(text) is not None)
        if not lauf.interrupted:
            d.everyday_reflexes._breaks(r, lauf)
        assert (r["gebrochen"] is not None) == bricht


# -- Karten, Stopp, Reden ---------------------------------------------------------------------------------------------------------------------------------------------
NACHRICHT = [{"tu": "webseite", "was": "https://app.slack.com/client"}, {"tu": "klick", "was": "Senden", "art": "knopf"}]


def test_was_sendet_wartet_im_reflex_auf_sein_ja_und_beim_ueben_bleibt_es_liegen(bau):
    d = bau()
    geklickt = []
    d.tools.hands.beim_klick = geklickt.append
    rufe(d, at.antwort(at.ruf("reflex", tu="ueben", name="Hallo sagen", saetze=["sag dem team hallo"], schritte=NACHRICHT)), "Gemerkt.")
    sagen(d, "Lern, wie man dem Team Hallo sagt")
    r = d.everyday_reflexes.collection.reflexes["hallo sagen"]
    assert geklickt == [] and r["kann"] and r["sitzen"] == 1 and "braucht jedes Mal sein Ja" in d.claude.zurueck and not [p for p in d.stage.post if p["art"] == "karte" and p.get("ziel")]
    d.config["gehirn"]["modell"] = "claude-opus-5-5"  # mit Opus zählte sonst ein Countdown herunter
    d.take_sentence("Sag dem Team Hallo", True)
    ende = time.monotonic() + 5
    while not d.approval_card.open and time.monotonic() < ende:
        time.sleep(0.01)
    time.sleep(0.4)  # länger als der Countdown im Test, kürzer, als die Karte wartet
    assert d.approval_card.open and geklickt == []
    d.card_mail.put(("nein", True, 0.0))
    fertig(d)
    assert geklickt == [] and d.everyday_reflexes.collection.reflexes["hallo sagen"]["gebrochen"] is None


@pytest.mark.parametrize("satz", ["Sei mal fertig", "Morph, das reicht jetzt", "Okay passt so", "Stopp"])
def test_sei_mal_fertig_behaelt_den_besten(bau, satz):
    d = bau()
    b, w = d.tools.hands, d.tools
    zweite, weiter = threading.Event(), threading.Event()
    langsam = [*SCHRITTE, {"tu": "warte", "dann": {"da": "gibt es nie"}, "bis_s": 15}]
    rufe(d, ueben("Numb"), at.antwort(at.ruf("reflex", tu="ueben", name="Youtube", schritte=langsam, inhalt=[{"platz": "lied", "wert": "Zwei"}])), "Das kommt nie.")

    def schlafe(s):
        if len(b.gespielt) == 2:
            zweite.set()
            time.sleep(0.01)
        else:
            b.clock.sleep(s)
    w.sleep = schlafe
    d.take_sentence("Lern das mit YouTube", True)
    assert zweite.wait(5)
    ab = time.monotonic()
    d.take_sentence(satz, not satz.startswith("Morph"))
    fertig(d)
    assert time.monotonic() - ab < 1.0 and len(d.claude.auftraege) == 1
    r = d.everyday_reflexes.collection.reflexes["youtube"]
    assert r["kann"] and len(r["schritte"]) == 2 and d.everyday_reflexes.practising is None and ("ich behalte den besten" in blasen(d)) == (satz != "Stopp")


def test_ausgeschaltet_kostet_er_nichts(bau):
    from morph.tools import tool_list
    d = bau(kann=True)
    d.everyday_reflexes = ra.set_up(d, False)
    assert not any(w["name"] == "reflex" for w in tool_list.OWN_TOOLS) and "Reflexe" not in d.tools.knowledge_text()
    sagen(d, "Spiel Numb auf YouTube")
    assert len(d.claude.auftraege) == 1


def test_aus_dem_zimmer_startet_nichts(bau):
    d = bau("immer", kann=True)
    sagen(d, "Spiel Numb auf YouTube", taste=False)
    assert d.tools.hands.gespielt == [] and len(d.claude.auftraege) == 1
    sagen(d, "Morph, spiel Numb auf YouTube", taste=False)
    assert d.tools.hands.gespielt == ["Numb (Official Video)"] and len(d.claude.auftraege) == 1


def test_was_er_dabei_noch_sagt_kommt_gleich_danach_dran(bau):
    d = bau(kann=True)
    los, seite = threading.Event(), d.tools.hands.open_page
    d.tools.hands.open_page = lambda url: (seite(url), los.set(), time.sleep(0.1))
    d.take_sentence("Morph, spiel Numb auf YouTube", False)
    assert los.wait(3)
    d.take_sentence("Morph, und mach danach lauter", False)
    fertig(d)
    assert d.tools.hands.gespielt == ["Numb (Official Video)"] and d.claude.auftraege == ["und mach danach lauter"]


def test_beide_arten_von_reflex_reden_nicht_durcheinander():
    """Ein gemeinsames Werkzeug: vorhaben ist der halbe Satz des Kerns für den Nutzer, ob ein Reflex im Alltag etwas anderes tun soll, heisst dort statt_bisher."""
    from morph.reflex import reflexes
    hier, dort = ra.TOOL["input_schema"]["properties"], reflexes.TOOL["input_schema"]["properties"]
    beide = ra.tool(reflexes.TOOL)["input_schema"]["properties"]
    assert beide["vorhaben"] == dort["vorhaben"] and dort["vorhaben"]["type"] == "string" and beide["statt_bisher"] == {"type": "boolean"}
    assert not {k for k in set(hier) & set(dort) - {"tu"} if hier[k].get("type") != dort[k].get("type")}


def test_fehlt_alles_zum_ueben_sagt_die_absage_was_es_braucht():
    """Im Lauf der Prüfspiele gab Claude nach «schritte: 1 bis 12» auf und spielte von Hand."""
    from morph.brain import own_manual
    from morph.reflex import reflex_patterns
    from morph.reflex.everyday_reflexes import MAX_STEPS, ReflexError, check_steps
    for leer in (None, []):
        with pytest.raises(ReflexError) as e:
            check_steps(leer)
        assert all(wort in str(e.value) for wort in ("`programm`", "tu: schau", "`schritte`", "unter Reflexes", reflex_patterns.TYPE, reflex_patterns.REMEMBER))
    steht = own_manual.sections()["Reflexes"]
    assert all(m in steht for m in (reflex_patterns.STEER, reflex_patterns.HIT, reflex_patterns.TYPE, reflex_patterns.TYPE_LIST, reflex_patterns.REMEMBER))  # auch dort, wo er sonst nachliest
    with pytest.raises(ReflexError, match="^schritte: 1 bis"):
        check_steps([{"tu": "klick"}] * (MAX_STEPS + 1))
