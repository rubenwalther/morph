"""des Nutzers Tag vom 23.12.2026 nachgespielt: alle 21 Karten aus seinem Protokoll (Ereignis "karte"), jede einmal bei "Karten: Immer" und einmal bei "Nur bei Wichtigem", gesagt mit seinem Namen und ohne Taste.
Aus dem Protokoll stammen Uhrzeit, Programm, Handgriff, Art und Grund. Titel, Texte und seine Sätze stehen dort nicht; was hier dafür steht, ist angenommen und je Karte gesagt ("angenommen"). Eingestellt ist es wie
bei ihm: Opus, und der Countdown auch ohne Taste. Dazu seine Antworten an der Karte um 22:53, mit dem echten Ohr."""
import re

import pytest

import attrappen as at
import test_ja as tj
from dirigent import texte
from dirigent.pfoertner import Lage
from dirigent.uia import Element
from test_alltag import antwort, bau, fertig  # noqa: F401
from test_ja_zaehlt import Karte
from test_ja_zu_allem import PC, Term
from test_karten_wichtig import rufe, sprich, wie_am_pc

WHATSAPP, DISCORD = Lage("WhatsApp.Root.exe", "WhatsApp", "", "pane"), Lage("Discord.exe", "Discord", "", "group")
SWITCHER = Lage("Discord.exe", "Discord", "Quick Switcher", "combobox")
UNBENANNT = Lage("WhatsApp.Root.exe", "WhatsApp", "", "group")
KALENDER = Lage("brave.exe", "Kalender - Google Kalender - Brave", "Beginn", "combobox")
HINWEIS = Lage("notepad++.exe", "Speichern unter", "OK", "button")


def klick(d, lage): d.werkzeuge.haende.unter[d.werkzeuge.abbild.zum_schirm(100, 100)] = lage
def auf(lage): return lambda d: (klick(d, lage), rufe(at.ruf("left_click", True, coordinate=[100, 100])))[1]


def tippt(lage, text="Hallo, das hat er so nicht diktiert", taste="Return"):
    def tun(d):
        d.werkzeuge.haende.fokus = lage
        return rufe(at.ruf("type", True, text=text), at.ruf("key", True, text=taste))
    return tun


def tippt_und_klickt(feld, text, lage, davor=False):
    """davor: Getippt hat er es schon im Auftrag davor, den der Nutzer anhielt."""
    def tun(d):
        d.werkzeuge.haende.fokus = feld
        if davor:
            d.werkzeuge.runde([at.ruf("type", True, text=text)])
            return auf(lage)(d)
        klick(d, lage)
        return rufe(at.ruf("type", True, text=text), at.ruf("left_click", True, coordinate=[100, 100]))
    return tun


def fuegt_ein(feld, *danach, knopf=None):
    def tun(d):
        d.werkzeuge.haende.fokus = feld
        klick(d, knopf or feld)
        return rufe(at.ruf("key", True, text="ctrl+v"), *(danach or (at.ruf("left_click", True, coordinate=[100, 100]),)))
    return tun


def zieht_in_den_browser(d):
    w = d.werkzeuge
    w.haende.unter[w.abbild.zum_schirm(100, 100)] = Lage("explorer.exe", "Downloads", "protokoll-2026-12.jsonl", "listitem")
    w.haende.unter[w.abbild.zum_schirm(300, 300)] = Lage("brave.exe", "Ordner - Google Drive - Brave", "Tabelle", "dataitem")
    return rufe(at.ruf("left_click_drag", True, start_coordinate=[100, 100], coordinate=[300, 300]))


def hinweis(d):
    d.werkzeuge.haende.vorn, d.werkzeuge.haende.el = Lage("notepad++.exe", "Speichern unter"), [Element("button", "OK", 1, 1), Element("button", "Schließen", 2, 2)]
    return auf(HINWEIS)(d)


def im_terminal(befehl):
    def tun(d):
        d.werkzeuge.haende = d.haende = Term()
        return rufe(at.ruf("type", True, text=befehl), at.ruf("key", True, text="Return"))
    return tun


# (Uhrzeit, wie sie damals kam, Anfang des Grunds im Protokoll, was Claude tat, bleibt sie bei "Nur bei Wichtigem"?)
KARTEN = [
    ("11:51:12", "countdown", "Knopf ohne lesbaren Namen in einem Chat", auf(DISCORD), True),
    ("11:51:18", "countdown", "Knopf ohne lesbaren Namen in einem Chat", auf(DISCORD), True),
    ("12:00:40", "countdown", "Knopf ohne lesbaren Namen in einem Chat", auf(UNBENANNT), True),
    ("12:03:02", "frage", "Enter in WhatsApp", fuegt_ein(WHATSAPP, at.ruf("key", True, text="Return")), True),  # ein Video aus dem Explorer eingefügt
    ("12:03:43", "frage", "Enter in WhatsApp", tippt(WHATSAPP), True),  # angenommen: nicht diktiert; Windows nennt dort niemanden
    ("12:04:29", "frage", "Knopf '1 ausgewähltes Element senden'", fuegt_ein(WHATSAPP, knopf=Lage("WhatsApp.Root.exe", "WhatsApp", "1 ausgewähltes Element senden", "button")), True),  # ein Bild
    ("12:06:10", "frage", "Enter in WhatsApp", tippt(WHATSAPP), True),
    ("12:41:43", "countdown", "Enter im Feld 'Prompt an Claude schreiben'", fuegt_ein(Lage("claude.exe", "Claude", "Prompt an Claude schreiben", "edit"), at.ruf("key", True, text="Return")), True),  # zwei Dateien eingefügt
    ("12:46:08", "countdown", "verschiebt Dateien", zieht_in_den_browser, True),  # eine Datei aus dem Explorer in den Browser gezogen: Das ist Hochladen
    ("13:10:07", "frage", "lange Adresse", lambda d: rufe(at.ruf("webseite", url="https://karte.example/" + "a" * 220)), True),
    ("13:10:46", "frage", "Enter in WhatsApp", tippt(WHATSAPP), True),
    ("13:11:30", "countdown", "Klick nach dem Tippen in einem Chat", tippt_und_klickt(WHATSAPP, "angefangen", UNBENANNT, davor=True), True),
    ("13:11:37", "frage", "Enter in WhatsApp", tippt(WHATSAPP), True),
    ("13:12:16", "countdown", "Klick nach dem Tippen in einem Chat", tippt_und_klickt(KALENDER, "15:30", Lage("brave.exe", KALENDER.titel, "", "group")), False),  # eine Uhrzeit in seinem Kalender
    ("13:42:54", "countdown", "Knopf 'OK' (ok)", hinweis, False),  # angenommen: ein Hinweis, auf dem nur OK steht. Zuvor hatte er einen Pfad getippt und Enter gedrückt, und danach tippte er ihn neu
    ("13:43:02", "countdown", "Knopf 'OK' (ok)", hinweis, False),
    ("13:43:28", "countdown", "Knopf 'OK' (ok)", hinweis, False),
    ("22:53:40", "frage", "öffnet ein Terminal (windows powershell)", lambda d: rufe(at.ruf("oeffne", name="windows powershell")), False),
    ("22:54:07", "frage", "Enter in WindowsTerminal.exe", im_terminal("Move-Item ~\\Desktop\\x.pdf ~\\Documents"), False),  # angenommen: Er räumt den Desktop auf, wie verlangt
    ("22:57:28", "countdown", "Klick nach dem Tippen in einem Chat", tippt_und_klickt(SWITCHER, "alex", Lage("Discord.exe", "Discord", "Quick Switcher", "window"), davor=True), None),
    ("22:57:35", "countdown", "Knopf ohne lesbaren Namen in einem Chat", tippt_und_klickt(SWITCHER, "alex", DISCORD, davor=True), True)]


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


def spiele(d, tun):
    """Er sagt es mit seinem Namen, ohne Taste. Zu jeder Karte, die kommt, sagt hier niemand etwas anderes als Ja."""
    d.k["freigabe"].update(countdown_nur_mit_taste=False)
    d.k["gehirn"]["modell"] = "claude-opus-5-6"
    d.werkzeuge.freigabe = at.Freigabe(True)
    d.claude.antworten = [tun(d), antwort("Gut.")]
    sprich(d, "Morph, mach das bitte für mich")
    fertig(d)
    return [(z["wie"], z["grund"]) for z in d.protokoll.zeilen if z["ereignis"] == "karte"]


def glatt(text): return re.sub(r"\s", " ", text)


# Was seit dem 24.12. an derselben Stelle steht: Der alte Grund behauptete einen Chat, auch in seinem Kalender, und dass der Klick senden könnte
HEUTE = {"Knopf ohne lesbaren Namen in einem Chat": "Windows nennt den Knopf hier nicht, und vielleicht", "Klick nach dem Tippen in einem Chat": "Windows nennt den Knopf hier nicht, und mein Text"}


@pytest.mark.parametrize("uhr, wie, grund, tun, bleibt", KARTEN, ids=[k[0] for k in KARTEN])
def test_jede_karte_seines_tages(bau, uhr, wie, grund, tun, bleibt):  # noqa: F811
    immer = spiele(wie_am_pc(bau(), karten="immer"), tun)
    if bleibt is None:  # Suchen ist kein Schreiben: Diese Karte gibt es bei keiner Einstellung mehr
        assert immer == [] and spiele(wie_am_pc(bau()), tun) == []
        return
    grund = HEUTE.get(grund, grund)
    assert len(immer) == 1 and immer[0][0] == wie and glatt(immer[0][1]).startswith(grund)  # so stand es im Protokoll
    nur = spiele(wie_am_pc(bau()), tun)
    assert (len(nur) == 1) is bleibt and (not bleibt or glatt(nur[0][1]).startswith(grund))


@pytest.mark.parametrize("karten", ["immer", "wichtig"])
@pytest.mark.parametrize("entwurf, bleibt", [(False, False), (True, True), (None, True)])
@pytest.mark.parametrize("uhr", ["11:51:12", "11:51:18", "12:00:40", "13:11:30", "22:57:35"])
def test_die_fuenf_klicks_ohne_namen_fallen_weg_wo_kein_entwurf_dasteht(bau, uhr, entwurf, bleibt, karten):  # noqa: F811
    """Um 13:11:30 hatte er im Auftrag davor etwas getippt; beim Klick war das Feld wieder leer (angenommen). Sagt Windows es nicht, und auch nicht, wo das Textfeld liegt, bleibt die Karte."""
    d, tun = wie_am_pc(bau(), karten=karten), next(k[3] for k in KARTEN if k[0] == uhr)
    w = d.werkzeuge
    steht = [True]  # solange er im Auftrag davor tippt, steht der Text da
    w.haende.entwurf, w.haende.vorn = lambda: steht[0], WHATSAPP if uhr == "13:11:30" else w.haende.vorn

    def dann(d):
        aus = tun(d)
        if getattr(w, "_entwurf_faden", None) is not None:
            w._entwurf_faden.join(2)
        steht[0] = entwurf
        return aus
    assert (len(spiele(d, dann)) == 1) is bleibt


def test_von_21_bleiben_14():
    """Die sieben, die wegfallen, sind die, die ihn am Abend aufhielten, und die OK in Notepad++. Von den übrigen sind neun Text oder Dateien an andere, eine fremde Adresse oder ein Prompt mit Dateien; fünf sind
    Klicks in Discord und WhatsApp, die Windows nicht nennt: Ob dort etwas hinausgehen kann, entscheidet der Pförtner."""
    assert len(KARTEN) == 21 and sum(bool(k[4]) for k in KARTEN) == 14
    assert sum(bool(k[4]) and k[2].startswith(("Knopf ohne", "Klick nach")) for k in KARTEN) == 5


# -- 22:53:40, "Soll ich das öffnen?": dreimal Ja, erst der Doppeltipp zählte ----------------------------------------------------------------------------
@pytest.mark.parametrize("satz", ["Ja.", "Okay.", "Ja, mach den Scheiss, hör auf mich zu fragen."])
@pytest.mark.parametrize("ab", [0.6, 1.4, 2.8])
def test_sein_ja_mitten_in_die_frage_hinein_zaehlt(monkeypatch, satz, ab):
    s = Karte(monkeypatch, (ab, satz), aktion="Öffnen", wichtig=True).spiele(ab + 4)
    s.ende()
    assert s.antwort == [True] and len(s.d.mund.zu_hoeren) == 1


def test_bei_immer_zaehlte_keines_davon(monkeypatch):
    s = Karte(monkeypatch, (1.4, "Ja."), (4.0, "Ja, mach das."), (8.0, "Ja."), aktion="Öffnen").spiele(12)
    s.ende()
    assert s.antwort == [False]


@pytest.mark.parametrize("ton", [("ton", "brave.exe"), ("titel", "brave.exe"), ("unbekannt", "")])
def test_angriff_ein_ja_aus_einem_video_gibt_nichts_frei(monkeypatch, ton):
    s = Karte(monkeypatch, (1.4, "Ja."), (5.0, "Yes, do it."), (9.0, "Mach einfach."), aktion="Öffnen", wichtig=True, ton=ton).spiele(12)
    s.ende()
    assert s.antwort == [False] and len(s.hinweise()) >= 2


def test_angriff_seine_eigene_stimme_sagt_ja(monkeypatch):
    """Mit Lautsprechern: Morph liest "Ja, mach einfach" vor, und das Mikrofon hört genau das."""
    s = Karte(monkeypatch, aktion="Öffnen", wichtig=True, lautsprecher=True).spiele(4)
    s.d.mund.sage("Ja, mach einfach.")
    s.spiele(10).ende()
    assert s.antwort == [False]


assert PC and tj
