"""Schlussrunde vom 24.12.2026: Er redet nicht zu viel und nichts Falsches, und beim Programmieren hält ihn nichts Unwichtiges auf ("er soll losstürmen")."""
import sys
import threading
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.safety.gatekeeper import Target  # noqa: E402
from morph.tools.errors import Stopped  # noqa: E402
from test_alltag import antwort, bau, fertig, karten  # noqa: E402,F401
from test_karten_wichtig import UNBEKANNT, VIDEO, rufe, sprich, wie_am_pc, zeilen  # noqa: E402
from test_wettlauf import bis  # noqa: E402


@pytest.fixture(autouse=True)
def deutsch():
    texts.set_language("de")
    yield
    texts.set_language("de")


def gesagt(d, *saetze):
    for s in saetze:
        sprich(d, s)
        fertig(d)
    return " ".join(d.voice.said)


# -- 1. Kurz, und es stimmt für ihn ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Morph, hör auf zu fragen", "Morph, frag nicht immer"])
def test_hoer_auf_zu_fragen_gibt_keinen_vortrag(bau, satz):  # noqa: F811
    d = wie_am_pc(bau())
    text = gesagt(d, satz)
    assert "nur noch bei Wichtigem" in text and len(text) < 120 and not d.claude.auftraege


def test_warum_er_fragt_ohne_von_der_taste_zu_reden(bau):  # noqa: F811
    text = gesagt(wie_am_pc(bau()), "Morph, warum fragst du immer?")
    assert "senden, löschen" in text and "Taste" not in text and len(text) < 160
    text = gesagt(wie_am_pc(bau(), "immer"), "Morph, warum fragst du immer?")
    assert "Taste" not in text and "Soll ich Karten ab jetzt nur noch bei Wichtigem zeigen?" in text  # und was es seltener macht, bietet er gleich an


def test_keine_karten_mehr_wenn_es_schon_so_ist(bau):  # noqa: F811
    text = gesagt(wie_am_pc(bau()), "Morph, keine Karten mehr")
    assert text == "Das ist schon so: Karten kommen nur bei Wichtigem."


def test_keine_karten_mehr_mitten_in_der_arbeit_gilt_diesem_auftrag(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d.claude.warte, d.claude.antworten = threading.Event(), [antwort("fertig")]
    sprich(d, "Morph, räum mir bitte den Desktop auf")
    bis(lambda: d.claude.auftraege)
    sprich(d, "Morph, keine Karten mehr")
    brief, gestoppt = d.tools._valid_free_hand(), d.stop.is_set()
    d.claude.warte.set()
    fertig(d)
    assert brief is not None and brief.covers({"verschieben"}) and not gestoppt and "Sprechtaste" not in " ".join(d.voice.said)


def test_persistent_an_sagt_kurz_was_fuer_ihn_gilt(bau):  # noqa: F811
    d = wie_am_pc(bau())
    text = gesagt(d, "Morph, Persistent-Modus an")
    assert text == "Persistent-Modus ist an. Ich bleibe dran, bis es erledigt ist." and d.is_persistent()


@pytest.mark.parametrize("zimmer, warum", [(VIDEO, "Brave redet gerade. "), (UNBEKANNT, "")])
@pytest.mark.parametrize("satz", ["Morph, Persistent-Modus an", "Morph, lade diesen Ordner"])
def test_laeuft_ein_video_fragt_er_kurz_statt_die_taste_zu_verlangen(bau, satz, zimmer, warum):  # noqa: F811
    """"Nur mit gehaltener Sprechtaste, nicht über Morph" stimmte nicht: Eine Minute später, ohne Video, ging derselbe Satz."""
    d = wie_am_pc(bau(), zimmer=zimmer)
    d.config.values.setdefault("dauer", {})["immer"] = False
    text = gesagt(d, satz)
    assert text.startswith(warum) and "Soll ich" in text and "Sprechtaste" not in text and not d.is_persistent() and karten(d)


def test_was_immer_die_taste_braucht_sagt_das_auch_bei_einem_video(bau):  # noqa: F811
    assert "redet gerade" not in gesagt(wie_am_pc(bau(), zimmer=VIDEO), "Morph, hör immer zu")


# -- 2. Losstürmen -----------------------------------------------------------------------------------------------------------------------------
LEET, CODE = "Two Sum - LeetCode - Brave", "a.py - Visual Studio Code"


def klickt(bau, satz, lage, karten="wichtig", adresse="leetcode.com"):  # noqa: F811
    d = wie_am_pc(bau(), karten)
    d.hands.front_address, d.hands.vorn = lambda: adresse, lage
    d.config["gehirn"]["modell"] = "claude-opus-5-6"
    d.tools.approval_card = at.Freigabe(True)
    d.hands.unter[d.tools.view.to_screen(100, 100)] = lage
    d.claude.antworten = [rufe(at.ruf("left_click", True, coordinate=[100, 100])), antwort("Gut.")]
    sprich(d, f"Morph, {satz}")
    fertig(d, 10)
    assert any(t[0] == "left_click" for t in d.hands.taten())
    return [z["grund"] for z in zeilen(d, "karte")]


@pytest.mark.parametrize("satz, prozess, titel, knopf", [
    ("lös die Aufgabe und teste sie", "brave.exe", LEET, "Run"), ("schau mal da rein", "brave.exe", LEET, "Run"), ("lös die Aufgabe und teste sie", "Code.exe", CODE, "Run Python File"),
    ("lass das mal laufen", "Code.exe", CODE, "Run Python File"), ("solve this and submit it", "brave.exe", LEET, "Submit"), ("lös die Aufgabe und teste sie", "brave.exe", LEET, "Submit")])
def test_beim_programmieren_haelt_ihn_run_nicht_auf(bau, satz, prozess, titel, knopf):  # noqa: F811
    assert klickt(bau, satz, Target(prozess, titel, knopf, "button")) == []


@pytest.mark.parametrize("satz, prozess, titel, knopf", [
    ("erklär mir die Aufgabe", "brave.exe", LEET, "Submit"), ("lös die Aufgabe, aber gib sie nicht ab", "brave.exe", LEET, "Submit"),
    ("lös die Aufgabe", "brave.exe", "Weekly Contest 480 - LeetCode - Brave", "Submit"), ("lös die Aufgabe", "brave.exe", "Serie 9 - Code Expert - Brave", "Submit"),
    ("lös die Aufgabe", "brave.exe", "Bewerbung - Brave", "Submit"), ("lös die Aufgabe", "brave.exe", "LeetCode Fans - Forms - Brave", "Submit"),
    ("erklär mir die Datei", "Code.exe", CODE, "Run Python File"), ("schreib den Code, aber führ ihn nicht aus", "Code.exe", CODE, "Run Python File"),
    ("lös die Aufgabe", "Code.exe", CODE, "Run and Delete"), ("lös die Aufgabe und teste sie", "installer.exe", "Setup", "Run")])
def test_sonst_bleibt_die_karte(bau, satz, prozess, titel, knopf):  # noqa: F811
    assert len(klickt(bau, satz, Target(prozess, titel, knopf, "button"))) == 1


@pytest.mark.parametrize("adresse", ["leetcode.boese.example", "", "forms.example"])
def test_eine_seite_die_sich_nur_leetcode_nennt_bekommt_nichts_ohne_karte(bau, adresse):  # noqa: F811
    """Den Titel bestimmt die Seite selbst."""
    assert len(klickt(bau, "lös die Aufgabe", Target("brave.exe", LEET, "Submit", "button"), adresse=adresse)) == 1


def test_bei_karten_immer_bleibt_sie_auch_dort(bau):  # noqa: F811
    assert len(klickt(bau, "lös die Aufgabe und teste sie", Target("brave.exe", LEET, "Run", "button"), "immer")) == 1


def test_seine_eigenen_suchwoerter_brauchen_auf_einer_unbekannten_seite_keine_karte(bau):  # noqa: F811
    d = wie_am_pc(bau())
    d.claude.antworten = [rufe(at.ruf("webseite", url="https://www.amazon.de/s?k=usb+c+kabel")), antwort("Gut.")]
    sprich(d, "Morph, such auf Amazon nach einem USB C Kabel")
    fertig(d, 10)
    assert zeilen(d, "karte") == []


# -- 3. Nach dem Stopp -------------------------------------------------------------------------------------------------------------------------
def test_nach_dem_stopp_fragt_er_windows_nicht_mehr(bau):  # noqa: F811
    """Ein träges Programm brauchte je Frage eine Sekunde, und es waren noch fünf: So lange wartete der nächste Auftrag."""
    d = wie_am_pc(bau())
    w, danach = d.tools, []

    def traege(name):
        def frage(*a, **kw):
            if w.stop.is_set():
                danach.append(name)
            w.stop.set()
            return []
        return frage
    for name in ("search", "survey", "elements"):
        setattr(w.hands, name, traege(name))
    with pytest.raises(Stopped):
        w.run_round([at.ruf("klick_element", name="Teilen")])
    assert danach == []
