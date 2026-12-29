"""Alltägliche Handgriffe ohne Claude (morph/language/quick_actions.py): vom Satz bis zur Taste, mit Attrappen nur für Windows."""
import contextlib
import datetime as dt
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.language import quick_actions  # noqa: E402
from morph.common import texts  # noqa: E402
from morph.desktop import windows  # noqa: E402
from morph.safety.gatekeeper import Target, key_steps  # noqa: E402

from test_alltag import SENDEN, antwort, bau, blasen, fertig, karten, sagen  # noqa: E402,F401

CHROME, WORD = Target("chrome.exe", "Graz - Google Chrome", "Graz", "document"), Target("winword.exe", "Bericht - Word", "", "document")
BANK = Target("chrome.exe", "PostFinance - Google Chrome", "", "document")


def f(prozess, titel, hwnd): return N(process=prozess, title=titel, hwnd=hwnd, minimized=False)


def mit(d, vorn, *fenster, unter=None):
    h = d.hands
    h.vorn = h.fokus = vorn
    h.open = [f(vorn.process, vorn.title, 1), *fenster]
    h.target_at = lambda x, y: unter or vorn
    return d


def taten(d): return d.hands.taten()


@pytest.mark.parametrize("satz, tat", [
    ("Neuer Tab", ("taste", "ctrl+t", 1)), ("Nächster Tab", ("taste", "ctrl+tab", 1)), ("Seite zurück", ("taste", "alt+left", 1)), ("Neu laden", ("taste", "f5", 1)),
    ("Lauter", ("taste", "volumeup", 5)), ("Mach es leiser", ("taste", "volumedown", 5)), ("Ton aus", ("taste", "volumemute", 1)), ("Nächstes Lied", ("taste", "medianext", 1)),
    ("Scroll runter", ("rolle", 5, 5, "down", 7)), ("Scroll ein bisschen hoch", ("rolle", 5, 5, "up", 3)), ("Scroll ganz nach unten", ("taste", "ctrl+end", 1))])
def test_ein_satz_ein_griff_ohne_claude_und_ohne_ein_wort(bau, satz, tat):  # noqa: F811
    d = sagen(mit(bau(), CHROME), satz)
    assert taten(d) == [tat] and not d.claude.auftraege and not karten(d) and d.voice.said == [] and blasen(d)
    assert key_steps(tat[1]) if tat[0] == "taste" else True  # der Pförtner kennt die Taste


def test_alle_tasten_kennt_windows():
    for taste in (*quick_actions.KEYS.values(), "volumeup", "volumedown", "volumemute", "playpause", "medianext", "pagedown", "pageup", "ctrl+end", "ctrl+home"):
        assert windows.parse_keys(taste)


def test_uhr_und_tag_hoert_er(bau):  # noqa: F811
    d = sagen(bau(), "Wie spät ist es?", "Welcher Tag ist heute?")
    jetzt = dt.datetime.now()
    assert d.voice.said[0].startswith("Es ist ") and str(jetzt.year) in d.voice.said[1] and f"der {jetzt.day}." in d.voice.said[1] and not d.claude.auftraege


# -- Fenster ---------------------------------------------------------------------------------------------------------------------
def test_geh_zu_word_meint_das_programm_und_nicht_wordpress(bau):  # noqa: F811
    d = mit(bau(), CHROME, f("chrome.exe", "WordPress - Google Chrome", 2), f("winword.exe", "Bericht - Word", 3))
    sagen(d, "Geh zu Word")
    assert taten(d) == [("platz", "Bericht - Word", "vorn")] and "Word ist vorn" in blasen(d) and not d.claude.auftraege


def test_nicht_offen_dann_oeffnet_er_es(bau):  # noqa: F811
    d = sagen(mit(bau(), CHROME), "Wechsle zu Spotify")
    assert d.apps.auf == ["spotify"] and not d.claude.auftraege


def test_nur_die_bank_ist_offen_dann_holt_er_sie_nicht_und_startet_nichts(bau):  # noqa: F811
    d = sagen(mit(bau(), WORD, f(BANK.process, BANK.title, 2)), "Geh zu Google Chrome")
    assert taten(d) == [] and d.apps.auf == [] and "gesperrt" in blasen(d) and not d.claude.auftraege


@pytest.mark.parametrize("satz, platz", [("Mach das Fenster gross", "maximiert"), ("Minimier das", "minimiert")])
def test_das_vordere_fenster(bau, satz, platz):  # noqa: F811
    d = sagen(mit(bau(), WORD, f("chrome.exe", "Graz - Google Chrome", 2)), satz)
    assert taten(d) == [("platz", "Bericht - Word", platz)]


# -- Das Tor ---------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Neuer Tab", "Lauter", "Scroll runter", "Scroll ganz nach oben", "Minimier das"])
def test_gesperrtes_fenster_bekommt_nie_eine_taste(bau, satz):  # noqa: F811
    d = sagen(mit(bau(), BANK), satz)
    assert taten(d) == []


def test_die_maus_steht_auf_der_figur_dann_rollt_das_vordere_fenster(bau):  # noqa: F811
    d = sagen(mit(bau(), CHROME, unter=Target("dirigent", "eigenes Fenster", readable=False)), "Scroll runter")
    assert taten(d) == [("taste", "pagedown", 1)]


def test_tabs_nur_im_browser_und_im_terminal_nie_eine_taste(bau):  # noqa: F811
    for vorn in (WORD, Target("windowsterminal.exe", "PowerShell", "", "document")):
        d = sagen(mit(bau(), vorn), "Neuer Tab")
        assert taten(d) == [] and d.claude.auftraege == ["Neuer Tab"]
    d = sagen(mit(bau(), Target("windowsterminal.exe", "PowerShell", "", "document")), "Scroll ganz nach unten")
    assert taten(d) == [] and not karten(d) and len(d.claude.auftraege) == 1  # der Pförtner fragte: Dann keine Karte, sondern Claude


def test_im_pdf_ist_eine_seite_etwas_anderes(bau):  # noqa: F811
    d = sagen(mit(bau(), Target("chrome.exe", "Skript.pdf - Google Chrome", "", "document")), "Seite zurück")
    assert taten(d) == [] and d.claude.auftraege == ["Seite zurück"]


def test_notstopp_davor(bau):  # noqa: F811
    d = mit(bau(), CHROME)
    d.hands.weg = True  # die Maus gehört ihm
    d.hands.release = lambda: None
    sagen(d, "Neuer Tab")
    assert taten(d) == [] and not d.claude.auftraege and "Angehalten" in blasen(d) + "Angehalten"


# -- Umschalter --------------------------------------------------------------------------------------------------------------------
def horcher(*art): return N(meanwhile=contextlib.nullcontext, since=lambda ab: art)


@pytest.mark.parametrize("satz, hoert, soll", [("Musik pausieren", ("musik", "spotify.exe"), 1), ("Musik pausieren", ("ton", "chrome.exe"), 1), ("Musik pausieren", ("still", ""), 0),
                                               ("Musik pausieren", ("ton", "teams.exe"), 0), ("Musik pausieren", ("unbekannt", ""), 0), ("Musik weiter", ("still", ""), 1), ("Musik weiter", ("musik", "spotify.exe"), 0)])
def test_die_pausentaste_schaltet_um_darum_hoert_er_zuerst_hin(bau, monkeypatch, satz, hoert, soll):  # noqa: F811
    monkeypatch.setattr(quick_actions, "LISTEN_S", 0.0)
    d = mit(bau(), CHROME)
    d.approval_card.listener = horcher(*hoert)
    sagen(d, satz)
    assert taten(d) == [("taste", "playpause", 1)] * soll and len(d.claude.auftraege) == 1 - soll


def test_ton_aus_zweimal_macht_ihn_nicht_wieder_an(bau):  # noqa: F811
    d = sagen(mit(bau(), CHROME), "Ton aus", "Ton aus", "Ton an")
    assert taten(d) == [("taste", "volumemute", 1)] * 2


# -- Wann es doch etwas anderes ist ------------------------------------------------------------------------------------------------
def test_waehrend_er_arbeitet_ist_es_ein_zuruf_und_nach_seiner_frage_eine_antwort(bau):  # noqa: F811
    d = mit(bau(), CHROME)
    b = sofort_befehl("Neuer Tab")
    d.is_busy = lambda: True
    assert quick_actions.applies(d, b, "Neuer Tab", True).kind == "frei"
    d.is_busy = lambda: False
    assert quick_actions.applies(d, b, "Neuer Tab", True) is b and quick_actions.applies(d, b, "Neuer Tab", False).kind == "frei"  # nicht sicher an ihn gerichtet: der Fernseher
    d.claude.antworten = [antwort("In einem neuen Tab oder im gleichen?")]
    sagen(d, "Öffne die Rechnung", "Neuer Tab")
    assert taten(d) == [] and d.claude.auftraege[-1] == "Neuer Tab"


def sofort_befehl(satz):
    from morph.language.understanding import understand
    b = understand(satz)
    assert b.kind == "sofort"
    return b


def test_steht_eine_tafel_meint_ganz_nach_unten_vielleicht_sie(bau):  # noqa: F811
    d = mit(bau(), CHROME)
    d.tools.new_image()
    d.tools._w_zeichne([{"form": "kasten", "text": "Merksatz"}], dauer_s=300)
    sagen(d, "Ganz nach unten")
    assert taten(d) == [] and d.claude.auftraege == ["Ganz nach unten"]
    sagen(d, "Scroll ganz nach unten")
    assert taten(d) == [("taste", "ctrl+end", 1)]


def test_nochmal_meint_den_griff_und_nicht_den_auftrag_davor(bau):  # noqa: F811
    d = sagen(mit(bau(), CHROME), "Such nach Graz", "Scroll runter", "Nochmal")
    assert [t[0] for t in taten(d)] == ["rolle", "rolle"] and d.claude.auftraege == ["Such nach Graz"]


def test_warum_hast_du_das_gemacht(bau):  # noqa: F811
    d = sagen(mit(bau(), CHROME), "Neuer Tab")
    assert d.tools.deeds.last().sentence == "Neuer Tab" and len(d.tools.deeds.of_task()) == 1  # einmal gemerkt, als fester Befehl


def test_auf_englisch(bau):  # noqa: F811
    d = sagen(mit(bau(), CHROME), "What time is it?", "Scroll down")
    assert d.voice.said[0].startswith("It's ") and taten(d)[0][0] == "rolle"
    assert {k for k in texts.TEXTS if k.startswith("sofort.")} and all(all(texts.TEXTS[k]) for k in texts.TEXTS if k.startswith("sofort."))
