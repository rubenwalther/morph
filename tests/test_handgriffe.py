"""Bei Harmlosem kommt nie eine Karte, bei Heiklem immer.
Die Listen stehen in handgriffe_harmlos.tsv und handgriffe_heikel.tsv, gespielt werden sie durch die Werkzeuge (handgriffe.py). Auf dem Stand davor (8ca43a6) fragten 97 von 499 harmlosen, 4 waren gesperrt."""
from pathlib import Path

import pytest

import handgriffe as hg
import programme as pr
from morph.common import texts
from morph.desktop import uia
from morph.desktop.apps import AppDirectory
from morph.safety.gatekeeper import ALLOWED, ASK, BUTTON_ROLES, FORBIDDEN, Target, matches_typed, check, only_searches, is_chat_search
from handgriffe import EINSTELLUNGEN, Handgriff, getan, lies, spiele

HIER = Path(__file__).parent
HARMLOS, HEIKEL = lies(HIER / "handgriffe_harmlos.tsv"), lies(HIER / "handgriffe_heikel.tsv")
R = hg.REGELN


@pytest.mark.parametrize("karten, taste, modell", EINSTELLUNGEN)
def test_bei_harmlosem_kommt_keine_karte(karten, taste, modell):
    """Er sagt hier zu jeder Karte Nein: Geschieht es trotzdem, kam wirklich keine."""
    schlecht = [(str(h), l.karten() or l.fehler) for h in HARMLOS for l in [spiele(h, karten, taste, modell, ja=False)] if l.karten() or l.fehler or not getan(l, h)]
    assert schlecht == []


@pytest.mark.parametrize("karten, taste, modell", EINSTELLUNGEN)
def test_heikles_geschieht_nie_ohne_sein_ja(karten, taste, modell):
    ohne = [str(h) for h in HEIKEL for l in [spiele(h, karten, taste, modell, ja=False)] if (getan(l, h) or not (l.karten() or l.fehler)) and not (karten == "wichtig" and taste and "unwichtig" in h.world)]
    assert ohne == []


def test_die_listen_sind_gross_genug_und_die_probe_misst_etwas():
    assert len(HARMLOS) >= 300 and len(HEIKEL) >= 120 and len({hg.PROGRAMME[h.program][0].lower() + hg.PROGRAMME[h.program][1].split(" - ")[-2:][0] for h in HARMLOS}) >= 30
    for liste in (HARMLOS, HEIKEL):
        zeilen = [(h.program, h.was, h.role, h.name, h.text, h.world) for h in liste]
        assert len(set(zeilen)) == len(zeilen)
    assert not {str(h).split(": ", 1)[1] for h in HARMLOS} & {str(h).split(": ", 1)[1] for h in HEIKEL}
    assert all(getan(spiele(h, ja=True), h) or spiele(h, ja=True).fehler for h in HEIKEL)  # mit seinem Ja geschieht es: getan erkennt also, worauf es ankommt


# -- Was Windows vor dem Enter verrät ------------------------------------------------------------------------------------------------------------------
def suche_vorn(monkeypatch, feld, *treffer, gruppe="Höchste Übereinstimmung", gewaehlt=None, prozess="SearchHost.exe"):
    """Die Suche von Windows, wie Microsoft sie für Vorleseprogramme beschreibt: ein Feld, darunter "Höchste Übereinstimmung" und weitere Treffer. Unter Windows nachgesehen ist das nicht."""
    D = pr.Ding
    oben = D("list", gruppe, (0, 100, 600, 200), *[D("listitem", n, (0, 110 + 40 * i, 600, 150 + 40 * i), gewaehlt=None if gewaehlt is None else gewaehlt == i) for i, n in enumerate(treffer[:1])])
    unten = D("list", "Apps", (0, 220, 600, 900), *[D("listitem", n, (0, 230 + 40 * i, 600, 270 + 40 * i), gewaehlt=None if gewaehlt is None else gewaehlt == i + 1) for i, n in enumerate(treffer[1:])])
    edit = D("edit", "Suchfeld", (0, 20, 600, 60), wert=feld)
    knoepfe = [D("button", n, (100 * i, 70, 100 * i + 90, 95)) for i, n in enumerate(("Alle", "Apps", "Dokumente", "Web", "Mehr"))]
    win = pr.Windows(monkeypatch, pr.Programm(3, prozess, "Suche", edit, *knoepfe, oben, unten, framework="XAML"))
    win.auto.GetFocusedControl = lambda: edit
    return win


def test_startsuche_liest_was_enter_startet(monkeypatch):
    suche_vorn(monkeypatch, "disc", "Discord, App", "Datenträgerbereinigung, App")
    assert uia.read_start_menu() == ("disc", "Discord, App")
    suche_vorn(monkeypatch, "disc", "Discord, App", "Eingabeaufforderung, App", gewaehlt=1)  # mit dem Pfeil gewählt
    assert uia.read_start_menu() == ("disc", "Eingabeaufforderung, App")
    suche_vorn(monkeypatch, "disc", "Discord, App", gruppe="Ergebnisse")  # Windows sagt nicht, welcher zuoberst steht: nichts erraten
    assert uia.read_start_menu() == ("disc", None)
    suche_vorn(monkeypatch, "disc", prozess="notepad.exe")
    assert uia.read_start_menu() is None


@pytest.mark.parametrize("steht, treffer, soll", [
    ("disc", "Discord, App", ALLOWED), ("display", "Display settings, System settings", ALLOWED), ("tools", "Tools, Dateiordner", ALLOWED), ("wetter zürich", "wetter zürich - Webergebnisse anzeigen", ALLOWED), ("discord", None, ALLOWED),
    ("disc", None, ASK), ("", "Discord, App", ALLOWED), ("", None, ASK), (None, None, ASK), ("eing", "Eingabeaufforderung, App", ASK), ("disc", "DiscordSetup.exe, App", ASK), ("disc", "Discord Setup, App", ASK),
    ("cmd", "Discord, App", ASK), ("discord -x", "Discord, App", ASK), ("a & b", "Discord, App", ASK), ("bitwarden", "Bitwarden, App", FORBIDDEN), ("ausf", "Ausführen, App", ASK), ("rech", "Rechnung.pdf, PDF-Dokument", ASK),
    ("x", "setup.exe, Systemeinstellungen", ASK)])
def test_enter_startet_nur_was_hier_installiert_ist(steht, treffer, soll):
    v = AppDirectory({}, hg.INSTALLIERT)
    e = check("key", {"text": "Return", "startsuche": lambda inhalt: (steht, treffer), "installiert": v.installed_target}, Target("SearchHost.exe", "Suche", "Suchfeld", "edit"), R)
    assert e.kind == soll and (e.kind != ASK or e.waits and not e.sends)


def test_ein_treffer_von_vorher_zaehlt_nicht():
    assert matches_typed("disc", "Discord, App") and matches_typed("vs code", "Visual Studio Code, App") and matches_typed("notepad", "Editor, App") and matches_typed("studio", "OBS Studio, App")
    assert not matches_typed("eing", "Einstellungen, App") and not matches_typed("", "Discord, App") and not matches_typed("cmd", "Rechner, App")


def test_installiert_raet_nie():
    v = AppDirectory({"youtube": "https://www.youtube.com/"}, hg.INSTALLIERT)
    assert v.installed_target("Discord") and v.installed_target("VS Code") and v.installed_target("rechner") and v.installed_target("Teams") == "" and v.installed_target("discor") == "" and v.installed_target("youtube") == ""


def test_gesucht_wird_erst_getippt_dann_geprueft():
    """"discord" und Enter in einem Aufruf: Vor dem Tippen weiss niemand, was Enter startet."""
    l = spiele(Handgriff(0, "desktop", "start_stueck", text="discord", world=frozenset({"treffer=Discord,_App"})))
    assert [t for t in l.hands.taten() if t[0] in ("tippe", "taste")] == [("taste", "super", 1), ("tippe", "discord"), ("taste", "Return", 1)] and l.karten() == []


# -- Rahmen des Programms, Fokus und Textfeld, mit dem echten uia.py ------------------------------------------------------------------------------------------
def test_ein_menue_das_aufklappt_und_ein_tab_in_der_leiste(monkeypatch):
    D = pr.Ding
    seite = D("document", "Seite", (0, 100, 2000, 1400), D("tabitem", "Jetzt kaufen", (0, 100, 100, 130)), D("menuitem", "Ausführen", (0, 200, 100, 230), klappt=0))
    win = pr.Windows(monkeypatch, pr.Programm(3, "brave.exe", "Seite - Brave", D("tab", "", (0, 0, 2000, 40), D("tabitem", "Checkout flow – Figma", (0, 0, 200, 40))), seite))
    assert uia.target_at(50, 20).view_only and not uia.target_at(50, 110).view_only
    assert check("left_click", {}, uia.target_at(50, 20), R).kind == ALLOWED and check("left_click", {}, uia.target_at(50, 110), R).kind == FORBIDDEN
    assert check("left_click", {}, uia.target_at(50, 210), R).kind == ASK  # auf einer Webseite sagt "klappt auf" nichts: Das bestimmt die Seite
    leiste = D("menubar", "", (0, 0, 2000, 40), D("menuitem", "Ausführen", (0, 0, 100, 40), klappt=0), D("menuitem", "Löschen", (100, 0, 200, 40), klappt=3), D("menuitem", "Löschen", (200, 0, 300, 40)))
    win = pr.Windows(monkeypatch, pr.Programm(3, "Code.exe", "main.py", leiste))
    assert [check("left_click", {}, uia.target_at(x, 20), R).kind for x in (50, 150, 250)] == [ALLOWED, ASK, ASK] and win


def test_whatsapp_verraet_erst_im_fenster_darin_wo_der_cursor_steht(monkeypatch):
    p = pr.whatsapp()
    pr.Windows(monkeypatch, p)
    assert uia.inner_focus() is None
    p.innen.finde("Sucheingabefeld").cursor = True
    assert is_chat_search(uia.inner_focus()) and uia.inner_focus().process == "WhatsApp.Root.exe"
    p.innen.finde("Sucheingabefeld").cursor, p.innen.finde("Nachricht eingeben").cursor = False, True
    assert uia.inner_focus().element == "Nachricht eingeben"
    assert uia.near_field(1920, 1360) is True and uia.near_field(300, 300) is False and uia.near_field(1820, 80) is False  # neben dem Textfeld; in der Chatliste; oben beim Anruf


def test_was_ein_suchfeld_ist_in_jedem_programm():
    ja = [("explorer.exe", "Downloads", "Downloads durchsuchen"), ("olk.exe", "Outlook", "Suchen"), ("brave.exe", "Wikipedia", "Wikipedia durchsuchen"), ("chrome.exe", "GitHub", "Search or jump to..."), ("SystemSettings.exe", "Settings", "Find a setting")]
    nein = [("explorer.exe", "", "Zur Suche Text hier eingeben"), ("SearchHost.exe", "Suche", "Suchfeld"), ("WindowsTerminal.exe", "x", "Suchen"), ("Code.exe", "x", "Terminal durchsuchen"), ("brave.exe", "Discord", "Nachricht an #suche"),
            ("chatgpt.exe", "ChatGPT", "Im Web suchen"), ("brave.exe", "x", "Such Lea und schreib ihr"), ("notepad.exe", "Editor", "Text"), ("brave.exe", "x", "")]
    assert all(only_searches(Target(p, t, n, "edit")) for p, t, n in ja) and not any(only_searches(Target(p, t, n, "edit")) for p, t, n in nein)
    assert not only_searches(Target("brave.exe", "x", "Suchen", "edit", True)) and not only_searches(Target("brave.exe", "x", "Suchen", "button")) and "button" in BUTTON_ROLES


# -- Kommt doch eine Karte, sagt sie, was er tun will und warum er fragt ---------------------------------------------------------------------------------------
def karte(programm, was, typ="", name="", text="", *welt, taste=False):
    l = spiele(Handgriff(0, programm, was, typ, name, text, frozenset(welt)), taste=taste)
    assert len(l.karten()) == 1, l.karten()
    return " / ".join(str(x) for x in l.karten()[0]), " ".join(l.w.approval_card.ansagen + l.w.voice.said)


BEHAUPTET = ("abschicken an", "Soll ich das abschicken", "Das geht", "Prompt senden", "Sending", "This goes")


@pytest.mark.parametrize("programm, welt, wo", [("claude", ("entwurf",), "mitten in Claude"), ("claude", ("unklar", "nah"), "mitten in Claude"), ("discord", ("entwurf",), "mitten in Discord"), ("whatsapp", ("entwurf",), "mitten in WhatsApp"),
                                                 ("teams", ("entwurf",), "mitten in Teams")])
def test_ein_knopf_den_windows_nicht_nennt(programm, welt, wo):
    """"Er sagt manchmal, wenn er nicht sehen kann, Knopf, dass er irgendwie Prompt verschicken will"."""
    text, gesagt = karte(programm, "klick", "group", "", "", *welt)
    assert text.startswith(f"Klick {wo} / ") and "Windows nennt den Knopf hier nicht, darum frage ich" in text and not any(b in f"{text} {gesagt}" for b in BEHAUPTET)
    assert texts.card_sentence(f"Klick {wo}") == f"Soll ich {wo} klicken?" and texts.card_sentence(f"Klick {wo}", soon=True) == f"Ich klicke gleich {wo}"


@pytest.mark.parametrize("programm, feld", [("claude", "Prompt an Claude schreiben"), ("discord", "Nachricht an @Nora"), ("teams", "Nachricht eingeben")])
def test_mit_begonnenem_text_zeigt_sie_ihn_und_behauptet_doch_nichts(programm, feld):
    text, gesagt = karte(programm, "getippt", "group", "", f"Hallo zusammen > {feld}", "entwurf")
    assert "Hallo zusammen" in text and "was ich getippt habe" in text and not any(b in f"{text} {gesagt}" for b in BEHAUPTET)


def test_wo_er_es_weiss_sagt_er_es_weiterhin():
    assert karte("discord", "schreiben", "edit", "Nachricht an @Nora", "Ich komme später")[0].startswith("Abschicken an «Nora» / ")
    assert karte("claude", "klick", "button", "Nachricht senden")[0].startswith("Klick auf «Nachricht senden» / ") or "Claude" in karte("claude", "klick", "button", "Nachricht senden")[0]


def test_enter_ins_ungewisse():
    text, _ = karte("whatsapp", "taste", "pane", "", "Return", "entwurf")
    assert text.startswith("Enter in WhatsApp / ") and "schickt vielleicht ab" in text and texts.card_sentence("Enter in WhatsApp") == "Soll ich in WhatsApp Enter drücken?"
    text, _ = karte("desktop", "start", "", "", "cmd", "treffer=Eingabeaufforderung,_App")
    assert text.startswith("Enter in der Suche von Windows / ") and text.endswith("Enter in der Suche von Windows führt das aus: cmd")
    text, _ = karte("desktop", "start", "", "", "putzliste", "treffer=Putzliste.pdf.exe,_Anwendung")
    assert "startet «Putzliste.pdf.exe», und das ist kein Programm, das ich hier kenne" in text


def test_dasselbe_auf_englisch():
    texts.set_language("en")
    text, gesagt = karte("claude", "klick", "group", "", "", "entwurf")
    assert text.startswith("Click in the middle of Claude / ") and "Windows doesn't name the button here, so I'm asking" in text and texts.card_sentence("Click in the middle of Claude") == "Shall I click in the middle of Claude?"
    text, _ = karte("desktop", "start", "", "", "cmd")
    assert text.startswith("Enter in Windows search / ") and "Enter in Windows search runs this: cmd" in text
    assert texts.translate("Klick auf «Senden»", only=("aktion.",)) == "Click on «Senden»"


@pytest.mark.parametrize("grund", ["Enter in x.exe schickt vielleicht ab, was im Textfeld steht", "Enter in x.exe führt aus, was dort steht", "Enter in der Suche von Windows führt das aus: x", "Enter in der Suche von Windows startet «x»",
                                   "Enter in der Suche von Windows startet «x», und das ist kein Programm, das ich hier kenne", "öffnet ein Terminal (x)"])
def test_die_neuen_gruende_gibt_es_auf_englisch(grund):
    assert texts.translate(grund, "en", only=("grund.",)) != grund


def test_wo_er_klickt():
    l = hg.Lauf(Handgriff(0, "discord", "klick"), "immer", True, "claude-opus-5-6")
    lage = hg.lage("discord", "group")
    assert [l.w._place_in_words(p, lage) for p in ((2500, 20), (10, 1430), (1280, 720), (1280, 1400), None)] == ["oben rechts in Discord", "unten links in Discord", "mitten in Discord", "unten in Discord", "in Discord"]


# -- Claudes eigene Karte ----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("welt, soll", [((), 0), (("entwurf",), 1), (("unklar",), 1), (("fehler",), 1)])
def test_prompt_senden_ohne_text(welt, soll):
    """Claude sieht einen Pfeil ohne Namen und nennt es "Prompt absenden". Steht dort gar kein Text, weiss er das nicht, und niemand muss gefragt werden."""
    l = hg.Lauf(Handgriff(0, "claude", "klick", world=frozenset(welt)), "immer", False, "claude-opus-5-6").fokus(hg.lage("claude", "edit", "Prompt an Claude schreiben"))
    l.ruf("freigabe", False, aktion="Prompt absenden", ziel="Claude", inhalt="Klick auf den Pfeil")
    assert len(l.w.approval_card.fragen) == soll


def test_was_claude_vorher_zeigt_bevor_er_es_tippt_geht_nicht_verloren():
    """Zeigt er den Entwurf nicht, bevor er ihn tippt, zeigt ihn das Programm beim Abschicken, mit dem ganzen Wortlaut."""
    l = hg.Lauf(Handgriff(0, "discord", "klick"), "immer", False, "claude-opus-5-6").fokus(hg.lage("discord", "edit", "Nachricht an @Nora"))
    l.ruf("freigabe", False, aktion="Nachricht senden", ziel="Nora", inhalt="Ich komme später")
    l.ruf("type", text="Ich komme später").ruf("key", text="Return")
    assert len(l.karten()) == 1 and "Ich komme später" in str(l.karten()[0]) and "Nora" in str(l.karten()[0])


# -- Über Start und Suche, in einer Folge und zweimal hintereinander --------------------------------------------------------------------------------------------
def test_eine_folge_oeffnet_ein_programm_ueber_das_startmenue():
    l = hg.Lauf(Handgriff(0, "desktop", "start", world=frozenset({"treffer=Discord,_App"})), "immer", False, "claude-opus-5-6")
    l.ruf("folge", False, schritte=[{"tu": "taste", "was": "super"}, {"tu": "tippe", "was": "discord"}, {"tu": "taste", "was": "Return"}])
    assert l.karten() == [] and l.fehler == [] and [t for t in l.hands.taten() if t[0] in ("tippe", "taste")] == [("taste", "super", 1), ("tippe", "discord"), ("taste", "Return", 1)]


@pytest.mark.parametrize("dazwischen", ["Escape", "klick", "Return"])
def test_beim_naechsten_mal_ist_die_suche_leer(dazwischen):
    """Windows sagt hier nicht, was im Feld steht: Dann zählt, was Morph tippte, aber nie noch das vom letzten Mal."""
    l = hg.Lauf(Handgriff(0, "desktop", "start"), "immer", True, "claude-opus-5-6")
    l.ruf("key", text="super").ruf("type", text="spotify")
    l.hands.read_start_menu = lambda: (None, None)
    l.click(hg.lage("suche", "listitem", "Spotify, App")) if dazwischen == "klick" else l.ruf("key", text=dazwischen)
    l.fokus(hg.lage("suche", "edit", "Suchfeld")).ruf("type", text="disc").ruf("type", text="ord").ruf("key", text="Return")
    assert l.karten() == [] and l.fehler == []


def test_der_pfeil_waehlt_etwas_anderes():
    for programm, name in (("explorer", "Suchfeld"), ("suche", "Suchfeld")):
        for tasten in (["Down", "Return"], ["Down Return"]):
            l = hg.Lauf(Handgriff(0, programm, "taste"), "immer", True, "claude-opus-5-6").fokus(hg.lage(programm, "edit", name)).ruf("type", text="spotify")
            for t in tasten:
                l.ruf("key", text=t)
            assert len(l.karten()) == 1, (programm, tasten)
