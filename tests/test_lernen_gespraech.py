"""Nachlesen, Umstellen und Papers so, wie der Nutzer sie benutzt: ohne Taste, mit seinem Namen, umgangssprachlich, mit einem Video im Zimmer, hineingeredet und mit "Stopp" mittendrin.
Echt sind der Weg vom Satz bis zur Antwort und die Kindprozesse; gespielt sind Windows, das Ohr, Claude und der Inhalt der Prozesse."""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import web_lookup  # noqa: E402
from morph.content import papers  # noqa: E402
from morph.tasks import self_adjusting  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.tasks.learned_routines import LearnedRoutines  # noqa: E402
from morph.tasks.habits import Habits  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from test_alltag import bau, fertig  # noqa: E402,F401
from test_karten_wichtig import VIDEO, sprich, wie_am_pc  # noqa: E402
from test_nachlesen import ANTWORT, FALSCH, SEITE, SUCHE  # noqa: E402
from test_papier import FALSCH as PAPIER_FALSCH  # noqa: E402
from test_papier import TEXTE, bild  # noqa: E402


@pytest.fixture
def nutzer(bau, tmp_path):  # noqa: F811
    tool_list.extend_settings(True)
    tool_list.switch_papers(True)
    tool_list.switch_tool(web_lookup.TOOL, True)
    (tmp_path / "n").mkdir()
    (tmp_path / "n" / "falsch.py").write_text(FALSCH, encoding="utf-8")
    (tmp_path / "p").mkdir()
    (tmp_path / "p" / "falsch.py").write_text(PAPIER_FALSCH, encoding="utf-8")
    (tmp_path / "p" / "Kurze_Netze.pdf").write_bytes(b"%PDF-1.5")

    def neu(zimmer=("still", ""), schlaf=0):
        d = wie_am_pc(bau(), zimmer=zimmer)
        d.config["freigabe"].update(einstellungen_nur_mit_taste=False, countdown_nur_mit_taste=False)
        d.warm_up = lambda: None
        w = d.tools
        w.sleep = time.sleep
        d.habits = w.features.habits = Habits(None)
        d.routines = w.features.routines = LearnedRoutines(None)
        d.self_adjusting = w.features.self_adjusting = self_adjusting.SelfAdjusting(d, tmp_path)
        w.features.no_modes = d.no_modes
        (tmp_path / "n" / "plan.json").write_text(json.dumps({"rufe": [SUCHE, SEITE], "antwort": ANTWORT, "schlaf": schlaf}), encoding="utf-8")
        w.features.web_lookup = web_lookup.WebLookup(w, d.config, tmp_path / "daten", say=d._speak)
        w.features.web_lookup.find_claude = lambda: [sys.executable, str(tmp_path / "n" / "falsch.py")]
        (tmp_path / "p" / "plan.json").write_text(json.dumps([(0, {"art": "seiten", "titel": "Kurze Netze lernen schneller", "texte": TEXTE, "von": 3}), (0, bild("Abbildung", "1", 2)), (0, bild("Tabelle", "1", 3))]), encoding="utf-8")
        w.features.papers = papers.Papers(w, tmp_path / "daten")
        w.features.papers.command = [sys.executable, str(tmp_path / "p" / "falsch.py")]
        w.document.roots = lambda: [str(tmp_path / "p")]
        d.self_adjusting.check(at_once=True)
        return d
    yield neu
    tool_list.extend_settings(False)
    tool_list.switch_papers(False)
    tool_list.switch_tool(web_lookup.TOOL, False)


def ruf(n, **a): return at.antwort(at.ruf(n, **a))
def sagt(*t): return at.antwort(*(at.text(x) for x in t))


def bis(bedingung, s=4.0):
    ende = time.monotonic() + s
    while not bedingung() and time.monotonic() < ende:
        time.sleep(0.01)
    return bool(bedingung())


def test_ohne_taste_mit_seinem_namen_und_wieder_zurueck(nutzer):
    d = nutzer()
    d.claude.antworten = [ruf("einstellung", was="wert", name="hand.klickpause_s", neu="mehr"), sagt("OK")]
    fertig(sprich(d, "Morph, sei mal so mässig bisschen langsamer beim Klicken, weisst du"))
    assert d.tools.options.click_pause_s == 0.25 and "Ruhe vor dem Klick: jetzt 0.25" in d.voice.said[-1] and d.everyday.offer is None
    n = len(d.claude.auftraege)
    fertig(sprich(d, "Morph, nee, mach wieder wie vorher"))
    assert d.tools.options.click_pause_s == 0 and len(d.claude.auftraege) == n


def test_mit_einem_video_im_zimmer_fragt_er(nutzer):
    d = nutzer(zimmer=VIDEO)
    d.claude.antworten = [ruf("einstellung", was="wert", name="kosten.je_tag", neu="50"), sagt("OK")]
    fertig(sprich(d, "Morph, gib ruhig fünfzig Dollar am Tag aus"))
    assert d.config["kosten"]["je_tag"] == 5.0 and "Soll ich" in d.voice.said[-1]


def test_er_kommt_nicht_weiter_liest_nach_macht_weiter_und_bietet_an_es_zu_behalten(nutzer):
    d = nutzer()
    d.user_is_talking = d.ear.talking = lambda: False  # er redet gerade nicht: Sonst fragte Morph nichts
    falsch = ruf("fenster", titel="Werkzeugkasten", platz="vorn")
    d.claude.antworten = [falsch, falsch, ruf("nachlesen", frage="Wo ist in Blender der Werkzeugkasten", programm="Blender"),
                          at.antwort(at.ruf("fenster", titel="Editor", platz="links"), at.ruf("oeffne", name="Word")), sagt("Das Rohr steht.")]
    fertig(sprich(d, "Morph, mach mir in Blender mal so ein Rohr"), 12)
    gesagt = " ".join(d.voice.said)
    assert "Blender kenne ich noch nicht gut genug, das lese ich kurz nach." in gesagt and "Das Rohr steht." in gesagt and "Soll ich mir merken, wie das geht?" in gesagt
    assert not d.tools.stop.is_set() and len(web_lookup.LookupBook(d.tools.features.web_lookup.data / "nachgelesen.json").entries) == 1


@pytest.mark.parametrize("satz", ["Stopp", "Morph, hör auf"])
def test_stopp_mitten_im_nachlesen(nutzer, satz):
    d = nutzer(schlaf=40)
    d.claude.antworten = [ruf("nachlesen", frage="Wo ist in Blender der Werkzeugkasten", programm="Blender"), sagt("nie")]
    sprich(d, "Morph, mach mir in Blender ein Rohr")
    assert bis(lambda: d.voice.said and "lese ich kurz nach" in d.voice.said[-1])
    start = time.monotonic()
    sprich(d, satz)
    assert bis(lambda: not d.is_busy(), 6) and time.monotonic() - start < 4 and "nie" not in d.voice.said


def test_er_redet_hinein_und_es_geht_mit_dem_neuen_weiter(nutzer):
    d = nutzer(schlaf=40)
    d.tools.user.interjection_waits, d.tools.user.interjections = d.everyday.interjection_waits, d.everyday.interjections  # wie im Hauptprogramm
    d.claude.antworten = [ruf("nachlesen", frage="Wo ist in Blender der Werkzeugkasten", programm="Blender"), sagt("OK"), sagt("OK")]
    sprich(d, "Morph, mach mir in Blender ein Rohr")
    assert bis(lambda: d.voice.said and "lese ich kurz nach" in d.voice.said[-1])
    start = time.monotonic()
    sprich(d, "Morph, nein, nicht das, mach mir in Paint einen Kreis")
    fertig(d, 12)
    assert time.monotonic() - start < 8 and not d.is_busy()
    assert any("Paint einen Kreis" in a for a in d.claude.auftraege[1:]) or "Paint einen Kreis" in d.claude.zurueck


def test_dauert_es_ihm_zu_lange_bricht_er_nur_das_nachlesen_ab(nutzer):
    d = nutzer(schlaf=40)
    d.tools.user.wants_it_fast = d.in_a_hurry
    d.claude.antworten = [ruf("nachlesen", frage="Wo ist in Blender der Werkzeugkasten", programm="Blender"), sagt("Dann eben so, es steht.")]
    sprich(d, "Morph, mach mir in Blender ein Rohr")
    assert bis(lambda: d.voice.said and "lese ich kurz nach" in d.voice.said[-1])
    sprich(d, "Morph, das dauert mir zu lange")
    fertig(d, 8)
    assert d.voice.said[-1] == "Dann eben so, es steht." and "zu lange" in d.claude.zurueck


def test_ein_paper_erklaeren_und_nachfragen(nutzer):
    d = nutzer()
    d.hands.vorn = Target("acrobat.exe", "Kurze_Netze.pdf - Adobe Acrobat")
    schritte = [{"satz": "Kurze Netze lernen schneller.", "formen": [{"form": "kasten", "text": "kurz lernt schneller"}]}, {"satz": "Das belegt Tabelle 1 auf Seite 3.", "formen": [{"form": "abbildung", "text": "Tabelle 1"}]}]
    d.claude.antworten = [ruf("papier"), ruf("erklaere", titel="Kurze Netze", schritte=schritte, frage="Warum hilft die Tiefe nicht?")]
    fertig(sprich(d, "Morph, erklär mir mal dieses Paper, aber so dass ich es checke"), 30)
    assert "Kurze Netze lernen schneller." in d.voice.said and d.voice.said[-1] == "Warum hilft die Tiefe nicht?"
    assert any(f["form"] == "abbildung" for _, _, f in d.tools.drawings)
    texte = []
    alt = d.claude.stream

    def mit(messages, **kw):
        texte.append("\n".join(b["text"] for b in messages[0]["content"] if b["type"] == "text"))
        return alt(messages=messages, **kw)
    d.claude.stream = mit
    fertig(sprich(d, "Morph, und warum misst er die Kondition"), 10)
    assert "[Seite 2]" in texte[-1] and "PAPER, über das Sie gerade reden" in texte[-1] and "abbildung" in texte[-1]
    fertig(sprich(d, "Morph, schreib Tim, ich komme später"), 10)
    assert "PAPER" not in texte[-1] and "[Seite 2]" not in texte[-1]


def test_stopp_mitten_in_der_erklaerung_und_ausschalten(nutzer):
    d = nutzer()
    d.hands.vorn = Target("acrobat.exe", "Kurze_Netze.pdf - Adobe Acrobat")
    schritte = [{"satz": f"Satz {i} zum Paper.", "formen": [{"form": "abbildung", "text": "Tabelle 1"}]} for i in range(6)]
    d.claude.antworten = [ruf("papier"), ruf("erklaere", schritte=schritte, frage="Klar?")]
    sprich(d, "Morph, erklär mir dieses Paper")
    assert bis(lambda: "Satz 0 zum Paper." in d.voice.said, 8)
    sprich(d, "Stopp")
    assert bis(lambda: not d.is_busy(), 5) and "Satz 5 zum Paper." not in d.voice.said
    prozess = d.tools.features.papers.reader.proc
    d.tools.features.papers.close()
    assert prozess.wait(3) is not None and not [t for t in threading.enumerate() if t.name == "papier laden"]


@pytest.mark.parametrize("gewohnheit, fragt", [("Spotify nach links", False), ("Spotify nach links legen", False), ("alle Mails an Tim weiterleiten", True)])
def test_mach_das_ab_jetzt_immer_so(nutzer, gewohnheit, fragt):
    """"Das" ist, was er eben verlangte. Steht jedes Wort in seinen Sätzen, gilt es gleich; was Claude dazudichtet oder von einer Seite hat, fragt er zuerst."""
    d = nutzer()
    d.claude.antworten = [ruf("fenster", titel="Editor", platz="links"), sagt("OK"), ruf("einstellung", was="befehl", name=f"Ab jetzt immer: {gewohnheit}"), sagt("OK")]
    fertig(sprich(d, "Morph, leg Spotify nach links"))
    fertig(sprich(d, "Morph, mach das ab jetzt immer so"))
    assert (d.habits.entries == [] and d.everyday.offer is not None) if fragt else d.habits.entries == [gewohnheit], d.voice.said
