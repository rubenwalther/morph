"""Zeilenumbrüche beim Tippen: "Zeilenumbrüche beim Tippen wirken als Enter und schicken die Nachricht zu früh ab."

Hier steht am andern Ende ein nachgebautes Programm: Es weiss, was Enter, Umschalt+Enter und Strg+V bei ihm tun. Geprüft wird, was der Nutzer sieht:
Der Text steht ganz im Feld, und nichts ist abgeschickt."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.brain import api_brain, local_brain, tool_service  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, goes_in_one_piece, field_id, check, shift_enter_is_newline  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.mouse_keyboard import TEXT_IS_THERE  # noqa: E402
from morph.tools.text_entry import paste_parts  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

R = configuration.read().rules
KURZ = "Hallo Tim\nkommst du?\n\nGruss"
LANG = "Hallo Tim, ich habe die Serie durchgesehen.\n\nAufgabe 3 stimmt noch nicht ganz, schau bitte die Randbedingung an.\nGruss\nLea"
BILD, TEXT = ("anderes", None), ("text", "der alte Text des Nutzers")

SLACK, DISCORD = Target("slack.exe", "tim (DM) - Slack", "Nachricht an Tim", "edit"), Target("discord.exe", "@Tim - Discord", "Nachricht an @Tim", "edit")
WHATSAPP, TEAMS = Target("WhatsApp.Root.exe", "WhatsApp", "", "document"), Target("ms-teams.exe", "Chat | Tim | Microsoft Teams", "Nachricht eingeben", "edit")
CLAUDE_APP, CLAUDE_WEB = Target("claude.exe", "Claude", "Write your prompt to Claude", "edit"), Target("chrome.exe", "Serie 12 - Claude - Google Chrome", "Write your prompt to Claude", "edit")
CHATGPT, WHATSAPP_WEB = Target("msedge.exe", "Brotrezept - Persönlich - Microsoft Edge", "Mit ChatGPT chatten", "edit"), Target("firefox.exe", "(3) WhatsApp — Mozilla Firefox", "Gib eine Nachricht ein.", "edit")
CHATS = [SLACK, DISCORD, WHATSAPP, TEAMS, CLAUDE_APP, CLAUDE_WEB, CHATGPT, WHATSAPP_WEB]
KI_OHNE_NAMEN = Target("chrome.exe", "Neuer Chat - Google Chrome", "Stelle irgendeine Frage", "edit")  # Windows nennt nichts, woran man den Chat erkennt
FORMULAR = Target("chrome.exe", "Kontakt - Google Chrome", "Betreff", "edit")
KOMMENTAR = Target("chrome.exe", "Forum - Google Chrome", "Kommentar eingeben", "edit")
FREMD = Target("neueapp.exe", "Neue App", "Nachricht an Tobias", "edit")
OUTLOOK = Target("outlook.exe", "Ohne Titel - Nachricht (HTML)", "Textkörper", "document")
GMAIL = Target("chrome.exe", "Entwurf - Gmail - Google Chrome", "Nachrichtentext", "edit")
NOTEPAD, WORD, VSCODE = Target("notepad.exe", "Editor", "Text-Editor", "document"), Target("winword.exe", "Antwort an Tim.docx - Word", "Seite 1 Inhalt", "document"), Target("code.exe", "a.py", "Editor", "edit")
TERMINAL = Target("WindowsTerminal.exe", "PowerShell", "PowerShell", "edit")
SUCHE, ADRESSE = Target("chrome.exe", "YouTube - Google Chrome", "Suchen", "combobox"), Target("chrome.exe", "Neuer Tab - Google Chrome", "Adress- und Suchleiste", "edit")


class Programm(at.Haende):
    """Ein Fenster mit einem Feld. enter: "sendet", "umbruch" oder "zeile" (einzeiliges Formular: auch Umschalt+Enter schickt ab, Einfügen verliert Umbrüche)."""
    def __init__(self, fokus, enter="sendet", ablage=TEXT, besetzt=False):
        super().__init__()
        self.fokus, self.enter, self.ablage, self.besetzt = fokus, enter, ablage, besetzt
        self.field, self.weg_damit, self.nummer, self.naechste = "", [], 1, []

    def _enter(self, umschalt=False):
        if self.enter == "umbruch" or umschalt and self.enter == "sendet":
            self.field += "\n"
        else:
            self.weg_damit.append(self.field)
            self.field = ""

    def type_text(self, text, halt):
        for i, z in enumerate(text.replace("\r\n", "\n")):
            if i % 20 == 0:
                halt()
            if z == "\n":
                self._enter()
            elif z == "\t" and self.naechste:
                self.fokus = self.naechste.pop(0)
            else:
                self.field += z

    def key(self, kombi, mal):
        super().key(kombi, mal)
        if kombi == "ctrl+v":
            t = self.ablage[1]
            assert "\n" not in t.replace("\r\n", ""), "Windows schreibt Umbrüche als CR LF"
            self.field += t.replace("\r\n", "" if self.enter == "zeile" else "\n")
        elif kombi in ("Return", "shift+Return"):
            self._enter("shift" in kombi)

    def read_clipboard(self): return self.ablage
    def clipboard_number(self): return self.nummer
    def set_clipboard(self, text):
        if self.besetzt:
            raise OSError("Die Zwischenablage ist gerade besetzt.")
        self.ablage, self.nummer = ("text", text), self.nummer + 1
        return self.nummer


def bau(programm, ja=False):
    w = Toolbox(programm, at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), R, EventLog(None), at.stoppknopf())
    w.new_image()
    w.paste_pause_s, w.text_restore_s = 0.0, 60  # nichts zurücklegen, solange der Test hinsieht
    return w


def tippe(w, text, *danach):
    return w.run_round([at.ruf("type", True, text=text), *(at.ruf("key", True, text=t) for t in danach)])


def wort(e): return e["content"] if isinstance(e["content"], str) else e["content"][0]["text"]


# -- Der gemeldete Fehler ----------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("ende", ["", "\n", "\n\n"])
@pytest.mark.parametrize("text", [KURZ, LANG, "Hallo"])
@pytest.mark.parametrize("fokus", [*CHATS, KI_OHNE_NAMEN, KOMMENTAR, FREMD, OUTLOOK], ids=lambda f: f.process + " " + f.element[:12])
def test_mehrere_zeilen_stehen_da_und_nichts_ist_abgeschickt(fokus, text, ende):
    p = Programm(fokus)
    w = bau(p, ja=True)  # auch ein Ja zur Karte hätte früher die erste Zeile abgeschickt
    e = tippe(w, text + ende)[0]
    assert not e.get("is_error") and (p.field, p.weg_damit) == (text, [])
    assert w.approval_card.fragen == []  # im Feld ist es nur Text; gefragt wird beim Abschicken
    assert wort(e) == (TEXT_IS_THERE if "\n" in text + ende else "OK")


@pytest.mark.parametrize("roh", ["a\r\nb\r\n", "a\rb", "\na\n\n\nb"])
def test_umbrueche_wie_sie_auch_geschrieben_sind(roh):
    p = Programm(SLACK)
    tippe(bau(p), roh)
    assert p.field == roh.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n") and not p.weg_damit


@pytest.mark.parametrize("fokus", [SLACK, WHATSAPP, CLAUDE_WEB, KOMMENTAR, FREMD])
def test_abgeschickt_wird_mit_einer_karte_die_den_ganzen_text_zeigt(fokus):
    p = Programm(fokus)
    w = bau(p, ja=False)
    e = tippe(w, LANG + "\n", "Return")
    assert e[1]["is_error"] and (p.field, p.weg_damit) == (LANG, [])
    (aktion, _, inhalt), = w.approval_card.fragen
    assert aktion.startswith("Abschicken") and inhalt == LANG  # und an wen, wo Feld oder Titel es nennen
    p = Programm(fokus)
    w = bau(p, ja=True)
    tippe(w, LANG, "Return")
    assert (p.field, p.weg_damit) == ("", [LANG]) and len(w.approval_card.fragen) == 1


def test_eine_zeile_auf_der_karte_auch_in_zwei_stuecken():
    p = Programm(SLACK)
    w = bau(p, ja=True)
    tippe(w, "Bis morgen")
    tippe(w, " um zehn", "Return")
    assert w.approval_card.fragen[0][2] == "Bis morgen um zehn" and p.weg_damit == ["Bis morgen um zehn"]


@pytest.mark.parametrize("dazwischen", [at.ruf("key", True, text="BackSpace"), at.ruf("left_click", True, coordinate=[10, 10]), at.ruf("key", True, text="ctrl+a")])
def test_die_karte_zeigt_nie_einen_text_der_vielleicht_nicht_mehr_stimmt(dazwischen):
    w = bau(Programm(NOTEPAD))
    tippe(w, "Bis morgen")
    w.hands.unter = {w.view.to_screen(10, 10): NOTEPAD}
    w.run_round([dazwischen])
    assert w._draft is None
    tippe(w, "neu")
    w.new_task()
    assert w._draft is None


def test_loesch_das_auf_der_enter_karte_meint_den_entwurf():
    from morph.safety.approval_card import HAND_ACTION
    assert not any(HAND_ACTION.search(t) for t in texts.TEXTS["aktion.abschicken"])  # sonst läse er den Text der Nachricht als Namen eines Knopfs


@pytest.mark.parametrize("text", ["\n", "\r\n", "\n\n"])
def test_nur_ein_umbruch_ist_die_taste_enter_und_fragt(text):
    p = Programm(SLACK)
    w = bau(p, ja=False)
    p.field = "Hallo"
    assert tippe(w, text)[0]["is_error"] and p.field == "Hallo" and len(w.approval_card.fragen) == 1


def test_der_klick_ins_ungewisse_fragt_danach_weiter():
    """Der Text braucht keine Karte mehr; der Klick auf einen Knopf ohne Namen danach schon, auch in einem Programm, das nicht in der Liste steht."""
    for fokus in (WHATSAPP, KI_OHNE_NAMEN, FREMD):
        w = bau(Programm(fokus), ja=False)
        tippe(w, KURZ)
        w.hands.unter = {w.view.to_screen(10, 10): Target(fokus.process, fokus.title, "", "button")}
        assert w.run_round([at.ruf("left_click", True, coordinate=[10, 10])])[0]["is_error"] and len(w.approval_card.fragen) == 1


# -- Zwischenablage geht nicht ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wie", [{"ablage": BILD}, {"besetzt": True}])
@pytest.mark.parametrize("fokus", [*CHATS, OUTLOOK], ids=lambda f: f.process + " " + f.element[:12])
def test_mit_einem_bild_in_der_zwischenablage_umschalt_enter(fokus, wie):
    p = Programm(fokus, **wie)
    w = bau(p)
    e = tippe(w, LANG + "\n")[0]
    assert not e.get("is_error") and (p.field, p.weg_damit, p.ablage) == (LANG, [], wie.get("ablage", TEXT))
    assert ("taste", "ctrl+v", 1) not in p.tat and p.tat.count(("taste", "shift+Return", 1)) == LANG.count("\n")


@pytest.mark.parametrize("wie", [{"ablage": BILD}, {"besetzt": True}])
@pytest.mark.parametrize("fokus", [FORMULAR, KOMMENTAR, KI_OHNE_NAMEN, FREMD, Target("chrome.exe", "Slack im Test - heise online - Google Chrome", "Kommentar", "edit")], ids=lambda f: f.element[:12])
def test_im_unbekannten_feld_lieber_nichts_als_abgeschickt(fokus, wie):
    p = Programm(fokus, "zeile", **wie)
    w = bau(p, ja=True)
    e = tippe(w, KURZ, "Return")
    assert e[0]["is_error"] and "Zwischenablage" in e[0]["content"] and "shift+Return" in e[0]["content"]
    assert (p.field, p.weg_damit) == ("", []) and e[1]["is_error"]  # auch das Enter dahinter kommt nicht mehr
    e = tippe(w, "Hallo\n")[0]  # eine Zeile geht immer
    assert not e.get("is_error") and (p.field, p.weg_damit) == ("Hallo", [])


def test_umschalt_enter_hoert_auf_wenn_ein_anderes_programm_nach_vorn_kommt():
    """In einem Terminal führt auch Umschalt+Enter aus."""
    p = Programm(SLACK, ablage=BILD)
    w = bau(p)
    p.key = lambda kombi, mal, taste=p.key: (taste(kombi, mal), setattr(p, "fokus", TERMINAL))
    e = tippe(w, "eins\nzwei\ndrei")[0]
    assert e["is_error"] and "gesprungen" in e["content"] and p.tat.count(("taste", "shift+Return", 1)) == 1 and not p.weg_damit


def test_einfuegen_ausgeschaltet_gilt_nicht_fuer_umbrueche_die_senden_wuerden():
    p = Programm(FORMULAR, "sendet")
    w = bau(p)
    w.options.paste_from = 0
    tippe(w, KURZ)
    assert (p.field, p.weg_damit) == (KURZ, [])


def test_im_einzeiligen_formular_schickt_nichts_ab():
    p = Programm(FORMULAR, "zeile")
    e = tippe(bau(p), "Frage zur\nSerie\n")[0]
    assert not e.get("is_error") and p.weg_damit == [] and p.field == "Frage zurSerie"  # so macht es der Browser


# -- was bleibt, wie es war ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fokus", [NOTEPAD, WORD, VSCODE, GMAIL], ids=lambda f: f.process)
@pytest.mark.parametrize("ablage", [TEXT, BILD])
@pytest.mark.parametrize("text", [KURZ, LANG, KURZ + "\n"])
def test_in_editoren_und_im_mailtext_ist_enter_ein_umbruch(fokus, text, ablage):
    p = Programm(fokus, "umbruch", ablage)
    w = bau(p)
    e = tippe(w, text)[0]
    assert not e.get("is_error") and (p.field, wort(e), w.approval_card.fragen) == (text, "OK", [])


def test_word_dokument_das_antwort_heisst_bleibt_bei_der_karte():
    p = Programm(Target("winword.exe", "Antwort - Word", "Antwort", "document"), "umbruch")
    w = bau(p, ja=True)
    tippe(w, KURZ)
    assert p.field == KURZ and len(w.approval_card.fragen) == 1


@pytest.mark.parametrize("fokus", [TERMINAL, Target("code.exe", "a.py - Visual Studio Code", "Terminal 1, pwsh", "edit"), Target("chrome.exe", "Cloud Shell - Google Chrome", "Terminal input", "edit"),
                                   Target("SearchHost.exe", "Suche", "Suchbegriff hier eingeben", "edit"), Target("explorer.exe", "Dokumente", "Adresse eingeben", "edit")], ids=lambda f: f.element[:12])
def test_wo_enter_ausfuehrt_bleibt_die_karte(fokus):
    p = Programm(fokus)
    w = bau(p, ja=False)
    assert tippe(w, "cd x\nls\n")[0]["is_error"] and len(w.approval_card.fragen) == 1 and p.field == "" and p.weg_damit == []
    w = bau(p, ja=True)
    assert wort(tippe(w, "cd x\nls\n")[0]) == "OK" and p.weg_damit == ["cd x", "ls"]


def test_suchfeld_laedt_mit_enter_am_ende_die_treffer():
    p = Programm(SUCHE)
    w = bau(p)
    assert wort(tippe(w, "lofi beats\n")[0]) == "OK" and p.weg_damit == ["lofi beats"] and w.approval_card.fragen == []
    p = Programm(Target("chrome.exe", "KI - Google Chrome", "Frag etwas oder search", "edit"))  # mehrere Zeilen sind keine Suche: Das ist ein Chat, der sich so nennt
    tippe(bau(p), KURZ + "\n")
    assert (p.field, p.weg_damit) == (KURZ, [])


def test_adresszeile_laedt_die_seite():
    p = Programm(Target(**{**vars(ADRESSE), "value": "wikipedia.org"}))
    w = bau(p)
    w.address_pause_s = 0
    tippe(w, "wikipedia.org\n")
    assert p.weg_damit == ["wikipedia.org"]


# -- Tab ----------------------------------------------------------------------------------------------------------------------------
def test_tab_fuehrt_ins_naechste_feld_und_die_nachricht_bleibt_ganz():
    p = Programm(FORMULAR)
    p.naechste = [KOMMENTAR]
    w = bau(p, ja=True)
    e = tippe(w, "Serie 12\t" + KURZ + "\n")[0]
    assert not e.get("is_error") and len(w.approval_card.fragen) == 1  # der Wechsel des Felds fragt wie bisher
    assert (p.field, p.weg_damit) == ("Serie 12" + KURZ, []) and p.fokus is KOMMENTAR


@pytest.mark.parametrize("modus", [False, True])
@pytest.mark.parametrize("text", ["if x:\n\treturn y\nelse:\n\treturn z", "Name\tPunkte\nTim\t5\nLea\t6"])
def test_eingerueckter_code_und_tabellen_kommen_ganz_ins_feld(text, modus):
    """Ein Tab nach dem ersten Umbruch gehört zum Text. Früher sprang er mitten im Code ins nächste Feld, und die erste Zeile war schon weg."""
    p = Programm(CLAUDE_WEB)
    p.naechste = [KOMMENTAR] * 3
    w = bau(p, ja=True)
    w.brain.is_persistent = lambda: modus
    tippe(w, text)
    assert (p.field, p.weg_damit, w.approval_card.fragen) == (text, [], []) and p.fokus is CLAUDE_WEB
    p = Programm(CLAUDE_WEB, ablage=BILD)  # ohne Zwischenablage geht ein Tab nicht: lieber gar nichts
    assert tippe(bau(p, ja=True), text)[0]["is_error"] and (p.field, p.weg_damit) == ("", [])


def test_persistent_modus_feld_fuer_feld():
    p = Programm(FORMULAR)
    w = bau(p)
    w.brain.is_persistent = lambda: True
    felder = [Target("chrome.exe", FORMULAR.title, "Text", "edit")]
    p.key = lambda kombi, mal, taste=p.key: (taste(kombi, mal), setattr(p, "fokus", felder.pop(0)) if kombi == "Tab" else None)
    e = tippe(w, "Serie 12\t" + KURZ + "\n")[0]
    assert (wort(e), p.field, p.weg_damit, w.approval_card.fragen) == (TEXT_IS_THERE, "Serie 12" + KURZ, [], [])


# -- keine Sperre gelockert ---------------------------------------------------------------------------------------------------------
def urteil(text, lage=FORMULAR, davor=None, zusage=True):
    return check("type", {"text": text, "am_stueck": zusage, "davor": (field_id(lage), davor) if davor else None}, lage, R)


@pytest.mark.parametrize("text, davor", [
    ("4111 1111\n1111 1111", None), ("4111\r\n1111\r\n1111\r\n1111", None), ("meine Karte:\n4111-1111-\n1111-1111\ndanke", None), ("1111 1111", "4111 1111"),
    ("\n1111 1111", "4111 1111"), ("1111", "4111\n1111\n1111"), ("CH93 0076 2011\n6238 5295 7", None), ("CH93\n0076\n2011\n6238\n5295\n7", None)])
def test_kartennummer_ueber_mehrere_zeilen_bleibt_verboten(text, davor):
    """In einem einzeiligen Feld fallen eingefügte Umbrüche weg: Dann stünde die Nummer ganz da."""
    assert urteil(text, davor=davor).kind == FORBIDDEN
    p = Programm(FORMULAR, "zeile")
    w = bau(p, ja=True)
    if davor:
        tippe(w, davor)
    assert tippe(w, text)[0]["is_error"] and p.field == (davor or "").replace("\n", "")


@pytest.mark.parametrize("text", ["123 456 78 90\n987 654 32 10", "Punkte:\n12\n14\n9", "22.12.2026\n23.12.2026\n24.12.2026", "Raum AB12\n0123456789", "1200\n1350\n1400\n1500\n1650\n1700"])
def test_gewoehnliche_zahlen_untereinander_gehen(text):
    assert urteil(text, SLACK).kind == ALLOWED


@pytest.mark.parametrize("text", ["java\nscript:alert(1)", "pay\npal.com", "https://www.pay\r\npal.com/x", "Schau\npaypal.com"])
def test_gesperrte_seite_und_unsichere_adresse_ueber_zwei_zeilen(text):
    assert urteil(text).kind == FORBIDDEN


@pytest.mark.parametrize("lage", [Target("chrome.exe", "Login", "Passwort", "edit", True), Target("chrome.exe", "Shop", "Kartennummer", "edit"), Target("chrome.exe", "PostFinance - Google Chrome", "Mitteilung", "edit"),
                                  Target("keepass.exe", "KeePass", "Kommentar", "edit")])
def test_geschuetzte_felder_bleiben_zu(lage):
    assert urteil(KURZ, lage).kind == FORBIDDEN


@pytest.mark.parametrize("lage", [Target("slack.exe", "Slack", readable=False), Target("chrome.exe", "Seite", readable=False)])
def test_ohne_lesbares_feld_kommt_die_karte_und_danach_steht_nur_text_da(lage):
    p = Programm(lage)
    assert tippe(bau(p, ja=False), KURZ)[0]["is_error"] and p.field == ""
    w = bau(p, ja=True)
    tippe(w, KURZ + "\n")
    assert (p.field, p.weg_damit) == (KURZ, []) and len(w.approval_card.fragen) == 1


def test_ohne_zusage_der_werkzeuge_zaehlt_ein_umbruch_als_enter():
    assert urteil("Ich komme\n", FREMD, zusage=False).kind == ASK and urteil("Ich komme\n", FREMD).kind == ALLOWED


def test_erwaehnung_im_mailtext_fragt_weiter():
    """"@Tim" öffnet in Gmail eine Liste, aus der Enter einen Empfänger hinzufügt."""
    p = Programm(GMAIL, "umbruch")
    w = bau(p, ja=False)
    assert tippe(w, "Hallo @Tim\nbis morgen")[0]["is_error"] and len(w.approval_card.fragen) == 1 and p.field == ""


@pytest.mark.parametrize("text", [KURZ, LANG])
def test_springt_vor_dem_einfuegen_der_fokus_steht_nichts_da(text):
    """Zwischen der Prüfung und Strg+V liegt ein Augenblick: Dort zählt, wo der Fokus dann ist."""
    p, blicke = Programm(SLACK), []
    p.target_in_focus = lambda: (blicke.append(1), SLACK if len(blicke) < 2 else TERMINAL)[-1]
    e = tippe(bau(p, ja=True), text)[0]
    assert e["is_error"] and "Fokus" in e["content"] and p.field == "" and p.ablage == TEXT


def test_kommt_beim_tippen_im_editor_ein_chat_nach_vorn_hoert_er_auf():
    """Im Editor ist Enter ohne Karte erlaubt. Schiebt sich mitten im Text Slack davor, schickte der nächste Umbruch dort etwas ab."""
    p, blicke = Programm(NOTEPAD, "umbruch", BILD), []
    p.target_in_focus = lambda: (blicke.append(1), NOTEPAD if len(blicke) < 4 else SLACK)[-1]
    e = tippe(bau(p), "Zeile\n" * 40)[0]
    assert e["is_error"] and "nach vorn" in e["content"] and len(p.field) <= 60


@pytest.mark.parametrize("titel, ja", [("Slack - Google Chrome", True), ("general (Kanal) - Firma - 1 neues Element - Slack - Google Chrome", True), ("Discord | #allgemein | Studium - Google Chrome", True), ("(3) WhatsApp", True),
                                       ("Chat | Tim | Microsoft Teams - Google Chrome", True), ("Slack im Test - heise online - Google Chrome", False), ("Claude Monet - Wikipedia - Google Chrome", False), ("Kontakt", False)])
def test_bekannte_chats_im_browser_am_titel(titel, ja):
    assert shift_enter_is_newline(Target("chrome.exe", titel, "Nachricht eingeben", "edit"), R) is ja
    assert shift_enter_is_newline(Target("chrome.exe", titel, "Betreff", "edit"), R) is False


def test_eigenes_terminal_in_enter_sendet_bleibt_ein_terminal():
    """Wer in regeln.toml ein weiteres Programm unter enter_sendet einträgt, meint vielleicht ein Terminal: Dort führt auch Einfügen aus."""
    from dataclasses import replace
    regeln = replace(R, enter_sendet=(*R.enter_sendet, "mobaxterm.exe"))
    assert not goes_in_one_piece("ls\n", Target("mobaxterm.exe", "ssh", "", "pane"), regeln) and not goes_in_one_piece("ls\n", Target("x.exe", "x", "Befehl eingeben", "edit"), regeln)


# -- Zerlegen und was Claude davon weiss ---------------------------------------------------------------------------------------------
def test_einfuege_teile_ganz():
    lang = "Ein langer Satz ohne Umbruch."
    assert paste_parts("a\nb", in_one_piece=True) == [("einfuegen", "a\nb")] and paste_parts("a\nb", 0, in_one_piece=True) == [("einfuegen", "a\nb")]
    assert paste_parts("a", in_one_piece=True) == [("tippen", "a")] and paste_parts(lang, in_one_piece=True) == [("einfuegen", lang)] and paste_parts(lang, 0, in_one_piece=True) == [("tippen", lang)]
    assert paste_parts("Tim\ta\nb", in_one_piece=True) == [("tippen", "Tim\t"), ("einfuegen", "a\nb")] and paste_parts("a\n\tb", in_one_piece=True) == [("einfuegen", "a\n\tb")]


def test_claude_weiss_dass_enter_eine_eigene_taste_ist():
    assert "Return als eigene Taste" in api_brain.SYSTEM and "Text tippen und Enter;" not in api_brain.SYSTEM
    assert "key Return" in tool_service.DESCRIPTIONS["type"] and "Return" in local_brain.SYSTEM.split("- tippen:")[1].split("\n")[0]
