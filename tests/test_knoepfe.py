"""Wie gut ein Knopf zu dem passt, was jemand sucht (buttons.py), und was eine Folge daraus macht. Reine Logik; mit nachgebauten Programmen: test_umschau.py."""
import sys
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.desktop import buttons as kn  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.safety.gatekeeper import ASK, Target, check, key_steps  # noqa: E402
from morph.desktop.uia import Element  # noqa: E402
from test_folge import WORD, Welt, bau, k, mach  # noqa: E402

R = configuration.read().rules


def knopf(name="", x=100, y=100, typ="button", **mehr): return Element(typ, name, x, y, (x - 16, y - 16, x + 16, y + 16), **mehr)


def nimmt(gesucht, *elemente, **mehr):
    t = kn.clear_winner(kn.ranked(gesucht, list(elemente), **mehr))
    return t.element if t else None


@pytest.mark.parametrize("gesucht, name", [
    ("Entmuten", "Stummschalten"), ("Unmute", "Stummschaltung aufheben"), ("Mute", "Mikrofon stummschalten (Strg+Umschalt+M)"), ("Ton aus", "Mute"), ("Mikrofon", "Mute (Ctrl+Shift+M)"), ("Mikrofon wieder einschalten", "Unmute"),
    ("Stummschalten", "Stummschalten (m)"), ("Stumm", "Stummschalten Tastenkombination „m“"), ("Kopfhörer", "Deafen"), ("Kamera aus", "Turn off camera"), ("Bildschirm teilen", "Share Your Screen"),
    ("Zahnrad", "Benutzereinstellungen"), ("der Einstellungen-Button", "Settings"), ("Drei Punkte", "More options"), ("Büroklammer", "Datei anhängen"), ("Lupe", "Bildschirmlupe"), ("Pause", "Play"),
    ("Schliessen", "Schließen"), ("Grösse ändern", "Größe ändern"), ("Farbeimer", "Fill with color"), ("Rot", "Red"), ("Auflegen", "Disconnect"), ("Neuer Ordner", "New folder"), ("Smiley", "Emoji auswählen")])
def test_ein_anderes_wort_fuer_denselben_knopf(gesucht, name):
    assert nimmt(gesucht, knopf(name), knopf("Hilfe", 300)) is not None
    assert nimmt(gesucht, knopf("Hilfe", 300)) is None


@pytest.mark.parametrize("gesucht, name", [
    ("Speichern", "Nicht speichern"), ("Speichern", "Speichern unter"), ("Speichern unter", "Speichern"), ("Löschen", "Entfernen"), ("Löschen", "Löschen rückgängig machen"), ("Senden", "Später senden"), ("Senden", "Teilen"),
    ("Stummschalten", "Stummschalten von Max"), ("Stummschalten von Max", "Stummschalten"), ("Alle stummschalten", "Stummschalten"), ("Mute", "Alle stummschalten"), ("Verlassen", "Server verlassen"), ("Einstellungen", "Alle Einstellungen löschen"),
    ("Weiter", "Weitere Optionen"), ("Schliessen", "Abschliessen"), ("Rot", "Rotation"), ("OK", "Okular"), ("Anrufen", "Anruf beenden"), ("Kamera", "Kamera auswählen und Hintergrund ändern"), ("Bezahlen", "Weiter")])
def test_was_aehnlich_klingt_aber_etwas_anderes_tut_klickt_er_nie_von_selbst(gesucht, name):
    assert nimmt(gesucht, knopf(name)) is None


def test_zwei_die_gleich_gut_passen_entscheidet_er_nicht():
    a, b = knopf("Settings", group="Server"), knopf("Benutzereinstellungen", 300, group="Benutzerbereich")
    assert nimmt("Zahnrad", a, b) is None and len(kn.ranked("Zahnrad", [a, b])) == 2
    assert nimmt("Zahnrad", a, b, sentence="Öffne die Einstellungen vom Server") is a
    assert nimmt("Zahnrad", a, replace(b, enabled=False)) is a  # ausgegraut kommt nicht in Frage
    innen = Element("image", "Settings", 100, 100, (92, 92, 108, 108))
    assert nimmt("Zahnrad", a, innen) is a  # das Bild im Knopf ist kein zweites Ziel


def test_woher_der_name_kommt_macht_einen_unterschied():
    assert nimmt("Stummschalten", knopf(help_text="Mute")).help_text and nimmt("Radierer", knopf(automation_id="EraserToolButton")).automation_id
    assert nimmt("Mute", knopf(class_name="lucide lucide-mute")) is None and kn.ranked("Mute", [knopf(class_name="lucide lucide-mute")])  # eine Klasse ist nur ein Hinweis
    assert nimmt("Suchen", knopf("Filter", automation_id="search-button")) is None  # hat er einen Namen, gilt der
    assert nimmt("Radierer", knopf("\ue75c", help_text="Radiergummi")) is not None  # Zeichen aus einer Symbolschrift ist kein Name


@pytest.mark.parametrize("name, hilfe, schalter, soll", [
    ("Stummschalten", "", True, "zu"), ("Stummschalten", "", False, "auf"), ("Mute", "", None, "auf"), ("Stummschaltung aufheben", "", None, "zu"), ("Unmute", "", True, "zu"), ("Unmute", "", False, ""), ("Mikrofon", "", True, "auf"),
    ("Mikrofon", "", False, "zu"), ("Mikrofon", "", None, ""), ("Mikrofon", "Mikrofon ausschalten", None, "auf"), ("Mikrofon", "Stummschaltung aufheben (Strg+D)", None, "zu"), ("Kamera ausschalten", "", None, "auf"),
    ("Kamera ausschalten", "", True, ""), ("Turn on camera", "", None, "zu"), ("Pause", "", None, "auf"), ("Vollbild", "", None, "zu"), ("Fett", "", True, "")])
def test_ist_er_schon_stumm(name, hilfe, schalter, soll):
    """Mal nennt der Knopf, was ein Klick täte, mal ist er ein Schalter. Wo beides sich widerspricht, sagt er lieber nichts."""
    assert kn.state_of(knopf(name, help_text=hilfe, toggle=schalter))[1] == soll


@pytest.mark.parametrize("satz, soll", [
    ("Entmute mich in Discord", "auf"), ("Mach mein Mikro wieder an", "auf"), ("Heb die Stummschaltung auf", "auf"), ("Unmute me", "auf"), ("Turn my mic back on", "auf"), ("Ich bin noch stumm, mach das Mikro an", "auf"),
    ("Mute mich", "zu"), ("Schalt mich stumm", "zu"), ("Mach das Mikrofon aus", "zu"), ("Turn off my mic", "zu"), ("Bin ich stumm?", ""), ("Mute mich in Teams und entmute mich in Discord", ""), ("Öffne die Einstellungen", ""),
    ("Wie heisst der Ton im Mikro", "")])
def test_in_welche_richtung_er_es_will(satz, soll):
    assert kn.direction(satz, "ton") == soll


def test_tastenkuerzel_je_programm():
    assert kn.shortcut_for("Discord.exe", "", "Entmuten") == kn.shortcut_for("ms-teams.exe", "", "Mute") == "ctrl+shift+m"
    assert kn.shortcut_for("WhatsApp.Root.exe", "", "Mute") == ""  # dort stellte dieselbe Taste einen Chat stumm
    assert kn.shortcut_for("chrome.exe", "Meet - abc-defg-hij - Google Chrome", "Mikrofon") == "ctrl+d" and kn.shortcut_for("chrome.exe", "Gmail", "Mikrofon") == ""
    for p, alle in kn.SHORTCUTS.items():
        for was, taste in alle.items():
            assert was in kn.CONCEPTS or was in kn.PAIRS, was
            assert key_steps(taste) and check("key", {"text": taste}, Target(p, "x", "Leinwand", "pane"), R).kind != "verboten", (p, taste)
            assert "+" in taste or taste.startswith("F"), taste  # nie ein einzelner Buchstabe: Stünde der Cursor in einem Feld, wäre er getippt


def test_der_gesuchte_name_macht_nur_strenger():
    namenlos = Target("mspaint.exe", "Unbenannt - Paint", "", "button")
    assert check("left_click", {}, kn.stricter(namenlos, "Senden", R), R).kind == ASK and check("left_click", {}, kn.stricter(namenlos, "Jetzt kaufen", R), R).kind == "verboten"
    assert kn.stricter(namenlos, "Pinsel", R) is namenlos
    mit = replace(namenlos, element="Pinsel")
    assert kn.stricter(mit, "Senden", R) is mit  # nennt Windows ihn, gilt Windows
    chat = Target("discord.exe", "Discord", "", "button")
    assert check("left_click", {}, kn.stricter(chat, "Emoji", R), R).kind == ASK


def test_ein_knopf_ohne_namen_wird_wiedererkannt():
    fenster = (0, 0, 2000, 1400)
    links, ziel, rechts = knopf("Text", 1800, 60), knopf("", 1840, 60), knopf("Lupe", 1880, 60)
    m = kn.traits_of(ziel, [links, ziel, rechts], fenster)
    verschoben = [replace(e, x=e.x - 700, rect=(e.rect[0] - 700, e.rect[1], e.rect[2] - 700, e.rect[3])) for e in (links, ziel, rechts)]
    assert kn.fits(m, verschoben[1], verschoben, (0, 0, 1300, 900)) >= kn.STRONG  # das Fenster ist schmaler: gleich weit von der Ecke
    assert kn.fits(m, verschoben[1], verschoben, fenster) >= kn.STRONG  # oder dieselben Nachbarn
    allein = replace(verschoben[1])
    assert kn.fits(m, allein, [allein], fenster) == 0 and kn.fits(m, replace(ziel, role="image"), [ziel], fenster) == 0 and kn.fits(m, replace(ziel, name="Senden"), [ziel], fenster) == 0
    assert kn.fits(m, replace(ziel, rect=(1700, 0, 1980, 120)), [links, ziel, rechts], fenster) == 0  # viel grösser: etwas anderes
    zufall = knopf(automation_id="radix-:r5:")
    assert "kennung" not in kn.traits_of(zufall, [zufall], fenster)


# -- in einer Folge -------------------------------------------------------------------------------------------------------------------
def test_eine_folge_findet_ihn_auch_unter_anderem_namen_und_sagt_welchen():
    welt = Welt(("button", "Datei"), ("button", "Settings"))
    w = bau(welt)
    text = mach(w, k("Datei"), k("Einstellungen"))
    assert text.startswith("OK, alle 2") and "«Einstellungen» ist hier «Settings» (ein anderes Wort dafür)" in text and welt.clicked() == ["Datei", "Settings"] and w.clock() - 100 < 1.2


def test_kommt_der_genaue_name_noch_nimmt_er_den():
    """Ein Menü klappt auf: "Speichern unter" ist gleich da, und "Save as" daneben war es nie."""
    welt = Welt(("button", "Menü"), ("button", "Save as"))
    w = bau(welt)
    welt.dazu("menuitem", "Speichern unter...")
    welt.alle, welt.ab["Speichern unter..."] = [*welt.elem.values()], w.clock() + 0.4
    assert mach(w, k("Speichern unter")).startswith("OK") and welt.clicked() == ["Speichern unter..."]


def test_der_genaue_name_kostet_keinen_zweiten_blick():
    welt = Welt(("button", "Weiter"))
    w = bau(welt)
    welt.survey = lambda: pytest.fail("ein gewöhnlicher Klick darf nie alles lesen")
    assert mach(w, k("Weiter")).startswith("OK") and welt.gesucht == 1 and w.clock() == 100


def test_ein_ausgegrauter_knopf_wird_nicht_umgangen():
    welt = Welt(("button", "Speichern"), ("button", "Save"))
    welt.aus.add("Speichern")
    assert "ausgegraut" in mach(bau(welt), k("Speichern", bis_s=2)) and welt.clicked() == []


def test_doppelklick_und_art_nehmen_kein_tastenkuerzel():
    welt = Welt(("button", "a"), vorn=Target("discord.exe", "Discord"))
    w = bau(welt)
    for s in ({"tu": "doppelklick", "was": "Mute", "bis_s": 2}, k("Mute", art="link", bis_s=2)):
        w._stuck = None
        assert "ist nicht da" in mach(w, s) and not [t for t in welt.tat if t[0] == "taste"]
    w._stuck = None
    assert "schaltet nur um" in mach(w, k("Mute", bis_s=2)) and not [t for t in welt.tat if t[0] == "taste"]  # vielleicht ist er schon stumm: Dann hörten ihn alle
    w._stuck = None
    assert "ctrl+shift+m" in mach(w, k("Entmuten", bis_s=2)) and [t[1] for t in welt.tat if t[0] == "taste"] == ["ctrl+shift+m"]


def test_ein_fremdes_fenster_bekommt_die_taste_nie():
    welt = Welt(("button", "a"), vorn=Target("discord.exe", "Discord"))
    w = bau(welt)
    alt = welt.elements
    welt.elements = lambda: (setattr(welt, "vorn", WORD), alt())[1]  # während er sucht, kommt etwas anderes nach vorn
    text = mach(w, k("Mute", bis_s=2))
    assert "dazwischengekommen" in text and not [t for t in welt.tat if t[0] == "taste"]


@pytest.mark.parametrize("kombi, ja", [("ctrl+shift+j", True), ("alt+a", True), ("F9", False), ("ctrl+c", False), ("ctrl+f", False), ("alt+F4", False), ("shift+a", False), ("Return", False), ("ctrl+Tab", False)])
def test_nur_eine_echte_kombination_lernt_er_als_ersatz(kombi, ja):
    g = kn.ButtonMemory()
    g.not_found("mumble.exe", "Mute")
    g.action("key", "mumble.exe", kombi)
    g.finish()
    assert (g.way("mumble.exe", "Entmuten") is not None) is ja


def test_danach_noch_etwas_getan_dann_war_die_taste_nicht_der_ersatz():
    g = kn.ButtonMemory()
    for danach in (("left_click", "mumble.exe"), ("key", "mumble.exe", "ctrl+shift+k")):
        g.not_found("mumble.exe", "Mute")
        g.action("key", "mumble.exe", "ctrl+shift+j")
        g.action(*danach)
        g.finish()
        assert g.way("mumble.exe", "Mute") is None
