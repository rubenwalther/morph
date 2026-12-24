"""An wen geht es? Ansage und Karte nennen den Empfänger, gefragt wird nur, wo eine andere Unterhaltung mindestens so gut passt (empfaenger.py). Am 23.12. nach 12:46 ging etwas in die falsche
Claude-Sitzung; um 12:41 war es richtig: kurz sagen, wohin, dann drei Sekunden."""
import queue
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import programme as pr  # noqa: E402
from dirigent import bedienung, empfaenger, konfig, texte, uia  # noqa: E402
from dirigent.empfaenger import aus_feld, aus_fenster, aus_titel, gesprochen, kurzname, zweifel  # noqa: E402
from dirigent.freigabe import Freigabe  # noqa: E402
from dirigent.pfoertner import Lage  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

R = konfig.lies_regeln(konfig.WURZEL / "regeln.toml")
OPUS = "claude-opus-5-5"


@pytest.fixture(autouse=True)
def deutsch():
    texte.setze("de")
    yield
    texte.setze("de")


# -- 1. Was Windows hergibt ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("prozess, titel, wer", [
    ("Discord.exe", "(2) #allgemein | Lerngruppe - Discord", "#allgemein (Lerngruppe)"), ("Discord.exe", "Discord | @Lea", "Lea"), ("Discord.exe", "Freunde - Discord", ""),
    ("slack.exe", "Lea Muster (DM) - Arbeit - 2 neue Elemente - Slack", "Lea Muster"), ("slack.exe", "general (Channel) - Arbeit - Slack", "#general"), ("slack.exe", "Threads - Arbeit - Slack", ""),
    ("ms-teams.exe", "Chat | Tom Meier | Microsoft Teams", "Tom Meier"), ("ms-teams.exe", "Kalender | Microsoft Teams", ""), ("WhatsApp.Root.exe", "WhatsApp", ""), ("chrome.exe", "(3) WhatsApp - Google Chrome", ""),
    ("claude.exe", "Claude", ""), ("brave.exe", "Morph Bau - Claude - Brave", "Morph Bau"), ("msedge.exe", "Morph Bau - Claude und 3 weitere Seiten - Persönlich - Microsoft\u200b Edge", "Morph Bau"),
    ("chrome.exe", "Offerte Dach - lea@beispiel - Gmail - Google Chrome", ""), ("outlook.exe", "Offerte Dach - Nachricht (HTML)", ""), ("chrome.exe", "Kontakt - Schreinerei Muster - Google Chrome", "")])
def test_der_titel_nennt_die_unterhaltung_oder_niemanden(prozess, titel, wer):
    """Der Betreff einer Mail, eine Ansicht des Programms oder eine fremde Seite ist nie ein Empfänger."""
    assert aus_titel(prozess, titel) == wer


@pytest.mark.parametrize("feld, wer", [("Nachricht an Lea Muster", "Lea Muster"), ("Nachricht an @lea_dragon", "lea_dragon"), ("Nachricht an #allgemein", "#allgemein"), ("Message Tom", "Tom"),
                                       ("Nachricht an Lea schreiben", "Lea"), ("Prompt an Claude schreiben", ""), ("Message Claude\u2026", ""), ("Nachricht an ChatGPT", ""), ("Nachricht eingeben", ""), ("Reply to thread", ""), ("", "")])
def test_das_feld_nennt_ihn(feld, wer):
    assert aus_feld(feld) == wer


@pytest.mark.parametrize("eintrag, wer", [("Lea Muster 12:05 Bis später", "Lea Muster"), ("2 ungelesene Nachrichten Tom gestern Alles klar", "Tom"), ("Lea\nHallo", "Lea"), ("Morph 9.1 bauen", "Morph 9.1 bauen"), ("Familie, 3 neue Nachrichten", "Familie")])
def test_aus_einem_eintrag_der_liste_nur_der_name(eintrag, wer):
    assert kurzname(eintrag) == wer


def test_was_oben_steht_geht_vor_und_geraten_wird_nie():
    liste = [("Lea 12:05 Hoi", False), ("Tom 11:00 Ok", True), ("Chats", True)]
    assert aus_fenster({"liste": liste, "oben": ["Lea"]}, "Tom") == ("Lea", "kopf")
    assert aus_fenster({"liste": liste, "oben": []}) == ("Tom", "kopf")  # der einzige ausgewählte, "Chats" ist kein Gegenüber
    assert aus_fenster({"liste": [("Lea", False), ("Tom", False)], "oben": []}, "Lea") == ("Lea", "klick")  # den klickte er eben an
    assert aus_fenster({"liste": [("Lea", False), ("Tom", False)], "oben": ["Lea", "Tom"]}) == ("", "")  # beide: Dann weiss er es nicht
    assert aus_fenster({"liste": [("Lea", False), ("Tom", False)], "oben": []}, "www.example.com") == ("", "") == aus_fenster({}, "https://example.com/x")  # ein Link im Verlauf
    assert aus_fenster({"liste": [("Lea", False), ("Tom", False)], "oben": ["Lea"]}, "Tom") == ("Lea", "kopf")  # sein Klick ging nicht: Oben steht noch Lea
    assert aus_fenster({"liste": [("Lea", True), ("Tom", True)], "oben": []}) == ("", "") == aus_fenster(None)


# -- 2. Wann er fragt ---------------------------------------------------------------------------------------------------------------
CHATS = ["Morph Bau", "Morph Design", "Steuern 2026", "Uhr mit Zahnrädern", "Dokumentation"]


@pytest.mark.parametrize("satz, offen, angesehen, andere", [
    ("Schick das in die Claude-Sitzung Morph Design", "Morph Bau", 1, "Morph Design"),  # die andere passt besser
    ("Schick das in die Claude-Sitzung Morph Design", "Morph Bau", 2, "Morph Design"),  # auch dann, wenn er verglichen hat
    ("Schick das in die Morph-Sitzung", "Morph Bau", 1, "Morph Design"),  # beide passen gleich gut
    ("Schick das in die Morph-Sitzung", "Morph Bau", 2, ""),  # dann hat er sich beide angesehen, wie um 12:41
    ("Schick das in die Morph-Sitzung", "Steuern 2026", 0, "Morph Bau"), ("Send it to the Morph Design session", "Morph Bau", 1, "Morph Design"),
    ("Schick das an Claude in Morph Design", "Morph Design", 1, ""), ("Schick das ab", "Morph Bau", 0, ""), ("Schick das in diesen Chat", "Morph Bau", 0, ""),
    ("Schick das in die Sitzung, in der wir das Handbuch schreiben", "Dokumentation", 2, ""),  # nichts passt den Worten nach: Claude hat nachgesehen, gesagt wird es trotzdem
    ("Frag Claude, ob Morph Design schon fertig ist", "Dokumentation", 0, ""),  # das ist der Inhalt
    ("Schreib in Dokumentation: Morph Design ist fertig", "Dokumentation", 0, ""), ("", "Morph Bau", 0, "")])
def test_er_fragt_nur_wenn_eine_andere_mindestens_so_gut_passt(satz, offen, angesehen, andere):
    assert zweifel(satz, offen, CHATS, angesehen) == andere


@pytest.mark.parametrize("satz, offen, andere", [
    ("Schreib Lea Muster, dass Tom später kommt", "Lea Muster", ""), ("Schreib Lea, dass Tom später kommt", "Lea Muster", "Lea Koch"),  # zwei Leas
    ("Schreib Lea Tom kommt später", "Lea", ""), ("Schreib Tom: Lea kommt auch", "Tom Meier", ""), ("Schreib Tom, dass ich komme", "Lea Muster", "Tom Meier"),
    ("Schick das Bild an Mami", "Mami", ""), ("Schick das Bild an meine Mutter", "Mami", ""), ("Schick das Bild von Tom an Lea Koch", "Lea Koch", ""), ("Schick Tom das Bild", "Mami", "Tom Meier"),
    ("Schreib Lea Muster", "Lea Koch", "Lea Muster"), ("Schreib Lea", "Lea Koch", "Lea Muster"), ("Schreib Lea", "Lea", ""), ("Schreib meiner Mutter, dass ich komme", "Mami", ""), ("Schreib der Familie, Tom ist da", "Familie", "")])
def test_mit_menschen(satz, offen, andere):
    assert zweifel(satz, offen, ["Neuer Chat", "Lea Muster 12:05 Tom kommt", "Tom Meier", "Familie", "Mami", "Lea Koch", "Bilder Ferien"]) == andere


# -- 3. Durch die Werkzeuge, uia.py läuft selbst ---------------------------------------------------------------------------------------
class Pc(at.Haende):
    """Die Hände wie im Hauptprogramm, über einem nachgebauten Programm."""
    def __init__(self, windows, fokus):
        super().__init__()
        self.windows, self._fokus = windows, fokus
        for name in ("lage_bei", "lage_vorn", "suche", "umschau", "unterhaltung"):
            setattr(self, name, getattr(uia, name))

    def lage_fokus(self): return self._fokus
    def klick(self, x, y, art, tasten):
        super().klick(x, y, art, tasten)
        self.bei_klick(x, y)
    def bei_klick(self, x, y): pass


@pytest.fixture
def bau(monkeypatch):
    def bauen(programm, satz, fokus, ja=True, modell=OPUS, taste=False):
        win = pr.Windows(monkeypatch, programm)
        w = Werkzeuge(Pc(win, fokus), at.Augen(((0, 0, 2000, 1400),)), at.Buehne(), at.Mund(), at.Freigabe(ja), R, Protokoll(None), at.stoppknopf())
        w.neues_bild()
        w.gehirn, w.nur_karte, w.streng, w.mit_taste = lambda: (modell, "abo"), lambda: False, lambda: False, lambda: taste
        w.gesagt.append(satz)
        return w
    return bauen


def klick(w, x, y): return w.runde([at.ruf("left_click", True, coordinate=list(w.abbild.zum_bild(x, y)))])[0]
def taste(w, t="Return"): return w.runde([at.ruf("key", True, text=t)])[0]
def gesendet(w): return [t for t in w.haende.taten() if t[0] == "taste"]


CLAUDE = Lage("claude.exe", "Claude", "Prompt an Claude schreiben", "edit")
WHATSAPP = Lage("WhatsApp.Root.exe", "WhatsApp", "", "pane")
FELD_CLAUDE, FELD_WHATSAPP = (1000, 1300), (1200, 1360)


def test_wie_um_12_41_er_sagt_wohin_und_zaehlt_dann_drei_sekunden(bau):
    """Zwei Unterhaltungen angesehen, ins Feld geklickt, Enter: keine Frage, eine kurze Ansage, der gewöhnliche Countdown."""
    w = bau(pr.claude("Morph Bau"), "Schick die beiden Dateien an die Claude-Sitzung, in der wir Morph bauen", CLAUDE)
    klick(w, 100, 170), klick(w, 100, 135), klick(w, *FELD_CLAUDE)
    assert not taste(w).get("is_error") and gesendet(w)
    f = w.freigabe
    assert f.fragen == [] and f.countdowns == [("Abschicken an «Morph Bau»", "claude.exe · Claude", f.countdowns[0][2])] and f.sekunden is None and f.ansagen == ["Das geht in die Unterhaltung Morph Bau."]


@pytest.mark.parametrize("satz, offen, andere", [("Schick das in die Sitzung Morph Design", "Morph Bau", "Morph Design"), ("Schick das in die Morph-Sitzung", "Morph Bau", "Morph Design")])
def test_passt_eine_andere_sitzung_auch_fragt_er_vorher(bau, satz, offen, andere):
    w = bau(pr.claude(offen), satz, CLAUDE, ja=False)
    klick(w, *FELD_CLAUDE)
    assert taste(w)["is_error"] and gesendet(w) == [] and w.freigabe.countdowns == []
    aktion, ziel, _ = w.freigabe.fragen[0]
    assert texte.kartensatz(aktion) == f"Meinen Sie die Unterhaltung «{offen}»?" and texte.kartensatz(aktion, gesprochen=True) == f"Ist die Unterhaltung {offen} gemeint?" and f"«{andere}» passt auch dazu" in ziel
    w.freigabe.antwort = True
    assert not taste(w).get("is_error") and len(gesendet(w)) == 1  # sein Ja gilt
    taste(w)
    assert len(w.freigabe.fragen) == 2 and len(w.freigabe.countdowns) == 1  # und danach fragt er dasselbe nicht nochmals


@pytest.mark.parametrize("wie, erwartet", [({"kopf": True}, "Morph Bau"), ({"kopf": False, "gewaehlt": True}, "Morph Bau"), ({"kopf": False}, "")])
def test_aus_kopfzeile_oder_auswahl_sonst_sagt_die_karte_dass_sie_es_nicht_weiss(bau, wie, erwartet):
    w = bau(pr.claude("Morph Bau", **wie), "Schick das ab", CLAUDE)
    klick(w, *FELD_CLAUDE)
    taste(w)
    (aktion, ziel, _), ansage = w.freigabe.countdowns[0], w.freigabe.ansagen[0]
    assert aktion == (f"Abschicken an «{erwartet}»" if erwartet else "Abschicken") and ("nennt Windows hier nicht" in ziel) is not bool(erwartet) and bool(ansage) is bool(erwartet)


def test_whatsapp_nennt_das_feld_nicht_aber_die_kopfzeile(bau):
    """Dort heisst das Feld beim Tippen nur "pane"; der Eintrag links trägt Zeit und letzte Nachricht mit, der Name steht oben allein."""
    w = bau(pr.whatsapp("Lea Muster"), "Schreib Lea, dass ich später komme", WHATSAPP)
    klick(w, *FELD_WHATSAPP)
    w.runde([at.ruf("type", True, text="Hoi Lea, ich komme etwas später")])
    taste(w)
    assert w.freigabe.fragen == [("Abschicken an «Lea Muster»", "WhatsApp.Root.exe · WhatsApp", "Hoi Lea, ich komme etwas später")] and texte.kartensatz(w.freigabe.fragen[0][0], gesprochen=True) == "Soll das so an Lea Muster hinausgehen?"
    w = bau(pr.whatsapp(), "Schreib Lea, dass ich später komme", WHATSAPP)
    w.runde([at.ruf("type", True, text="Hoi Lea")])
    taste(w)
    assert w.freigabe.fragen[0][:2] == ("Abschicken", "WhatsApp.Root.exe · WhatsApp · An wen es geht, nennt Windows hier nicht")


def test_waehrend_er_die_karte_liest_klickt_er_auf_jemand_anderen(bau):
    """Fenster und Feld heissen in WhatsApp für jeden gleich: Sein Ja galt Lea, offen ist jetzt Tom."""
    p = pr.whatsapp("Lea Muster")
    w = bau(p, "Schreib Lea, dass ich später komme", WHATSAPP)
    klick(w, *FELD_WHATSAPP)
    w.runde([at.ruf("type", True, text="Hoi Lea")])

    def frage(*a, leicht=False):
        p.innen.finde("Lea Muster").Name = "Kontakt 3"
        w.haende.maus = (50, 400)
        return True
    w.freigabe.frage = frage
    e = taste(w)
    assert e["is_error"] and "andere Unterhaltung" in e["content"] and gesendet(w) == []


@pytest.mark.parametrize("offen, satz, wie", [("Lea Muster", "Schreib Lea: Ich komme um acht, und schick es ab", [1.0]), ("Tom Meier", "Schreib Lea: Ich komme um acht, und schick es ab", ["frage"]),
                                              ("Lea Muster", "Schreib Lea eine nette Absage", ["frage"])])
def test_whatsapp_wer_offen_ist_zaehlt_auch_fuer_sein_diktat(bau, offen, satz, wie):
    """Bis hierher wusste er dort nie, an wen es geht: Drei Sekunden, auch wenn es Tom war statt Lea."""
    w = bau(pr.whatsapp(offen), satz, WHATSAPP, taste=True)
    klick(w, *FELD_WHATSAPP)
    w.runde([at.ruf("type", True, text="Ich komme um acht" if "acht" in satz else "Leider nein")])
    taste(w)
    assert [z["wie"] if z["wie"] == "frage" else z["sekunden"] for z in w.protokoll.zeilen if z["ereignis"] == "karte"] == wie and [k[0] for k in w.freigabe.fragen + w.freigabe.countdowns] == [f"Abschicken an «{offen}»"]


@pytest.mark.parametrize("was", ["maus", "taste", "eintrag", "fenster"])
def test_was_er_vorhin_las_gilt_nicht_mehr(bau, was):
    """Der Nutzer klickt selbst auf Tom, während Claude überlegt, oder Morph wechselt den Chat mit der Tastatur: Auf der Karte steht nie, wer vorhin offen war."""
    p = pr.whatsapp("Lea Muster")
    w = bau(p, "Schreib, dass ich später komme", WHATSAPP)
    klick(w, *FELD_WHATSAPP)
    w.runde([at.ruf("type", True, text="Ich komme später")])
    w.adressat._faden.join()
    for d in p.innen.ganz.alle():
        d.Name = d.Name.replace("Lea Muster", "Tom Meier")
    if was == "maus":
        w.haende.maus = (80, 930)
    elif was == "taste":
        taste(w, "ctrl+Tab")
    elif was == "eintrag":
        klick(w, 100, 930)
    else:
        w.haende.windows.vorn.titel = "WhatsApp Business"
        w.haende._fokus = Lage("WhatsApp.Root.exe", "WhatsApp Business", "", "pane")
    taste(w)
    assert [k[0] for k in w.freigabe.fragen + w.freigabe.countdowns] == ["Abschicken an «Tom Meier»"]


def test_nennt_windows_gar_nichts_geht_es_trotzdem_weiter(bau, monkeypatch):
    w = bau(pr.claude("Morph Bau"), "Schick das ab", CLAUDE)
    w.haende.unterhaltung = lambda: 1 / 0
    klick(w, *FELD_CLAUDE)
    assert not taste(w).get("is_error") and gesendet(w) and "nennt Windows hier nicht" in w.freigabe.countdowns[0][1]


def test_es_kostet_den_gewoehnlichen_fall_keine_zeit(bau):
    """Gefragt wird im Hintergrund, seit er ins Feld klickte. Und wo Titel oder Feld den Empfänger nennen, wartet er auf gar nichts."""
    w = bau(pr.claude("Morph Bau"), "Schick das ab", CLAUDE)
    langsam, gefragt = uia.unterhaltung, []

    def braucht(*a):
        gefragt.append(threading.current_thread().name)
        time.sleep(0.25)
        return langsam()
    w.haende.unterhaltung = braucht
    t = time.perf_counter()
    klick(w, *FELD_CLAUDE)
    assert time.perf_counter() - t < 0.2
    time.sleep(0.3)  # so lange schreibt Claude an der nächsten Antwort mindestens
    t = time.perf_counter()
    taste(w)
    assert time.perf_counter() - t < 0.12 and gefragt == ["an wen"] and w.freigabe.countdowns[0][0] == "Abschicken an «Morph Bau»"
    w = bau(pr.claude("Morph Bau"), "Schick das ab", Lage("slack.exe", "Lea Muster (DM) - Arbeit - Slack", "Nachricht an Lea Muster", "edit"))
    w.haende.unterhaltung = braucht
    t = time.perf_counter()
    taste(w)
    assert time.perf_counter() - t < 0.12 and w.freigabe.countdowns[0][0] == "Abschicken an «Lea Muster»"


def test_nannte_er_sie_eben_selbst_bleibt_er_beim_kurzen_zeigen_still(bau):
    w = bau(pr.whatsapp("Lea Muster"), "Schreib Lea: Ich komme um acht, und schick es ab", Lage("slack.exe", "Lea Muster (DM) - Arbeit - Slack", "Nachricht an Lea Muster", "edit"), taste=True)
    w.runde([at.ruf("type", True, text="Ich komme um acht")])
    taste(w)
    assert w.freigabe.sekunden == 1.0 and w.freigabe.countdowns[0][0] == "Abschicken an «Lea Muster»" and w.freigabe.ansagen == [""]


@pytest.mark.parametrize("satz, still", [("Schreib hier rein: Die Karten sind fertig, und schick es ab", True), ("Schreib in Morph Bau: Die Karten sind fertig, und schick es ab", True),
                                         ("Schreib Claude: Die Karten sind fertig, und schick es ab", False)])
def test_wo_er_es_vor_sich_hat_oder_nannte_braucht_es_keine_ansage(bau, satz, still):
    w = bau(pr.claude("Morph Bau"), satz, CLAUDE, taste=True)
    klick(w, *FELD_CLAUDE)
    w.runde([at.ruf("type", True, text="Die Karten sind fertig")])
    taste(w)
    assert w.freigabe.sekunden == 1.0 and w.freigabe.ansagen == ["" if still else "Das geht in die Unterhaltung Morph Bau."]


def test_suchte_er_die_unterhaltung_aus_bleibt_zeit_fuer_ein_nein(bau):
    """Opus 5.6 im Nachbau, 23.12.: in zwei Sitzungen hineingesehen, eine genommen. Den Text hat der Nutzer diktiert, die Sitzung aber nur beschrieben."""
    w = bau(pr.claude("Morph Design"), "Schreib in die Claude-Sitzung, in der wir die Karte entworfen haben: Die Karten sind fertig. Und schick es ab.", CLAUDE, taste=True)
    klick(w, 100, 135), klick(w, 100, 170), klick(w, *FELD_CLAUDE)
    w.runde([at.ruf("type", True, text="Die Karten sind fertig.")])
    taste(w)
    assert w.freigabe.fragen == [] and w.freigabe.sekunden is None and w.freigabe.ansagen == ["Das geht in die Unterhaltung Morph Design."]


def test_eine_mail_nennt_wer_im_feld_an_steht(bau):
    seite = pr.Ding("document", "", (0, 0, 2000, 1400), pr.Ding("edit", "An", (100, 100, 900, 130), wert="lea@beispiel"), pr.Ding("edit", "Betreff", (100, 140, 900, 170), wert="Offerte"),
                    pr.Ding("edit", "Nachrichtentext", (100, 200, 1900, 1300)), *[pr.Ding("button", f"K{i}", (i * 50, 0, i * 50 + 40, 40)) for i in range(8)])
    w = bau(pr.Programm(3, "olk.exe", "Offerte - Outlook", seite), "Schick die Mail ab", Lage("olk.exe", "Offerte - Outlook", "Nachrichtentext", "edit"))
    taste(w, "ctrl+Return")
    assert w.freigabe.countdowns[0][0] == "Abschicken an «lea@beispiel»"


def test_ein_formular_ist_keine_nachricht(bau):
    w = bau(pr.paint(), "Klick auf Senden", Lage("chrome.exe", "Kontakt - Schreinerei Muster - Google Chrome", "Name", "edit"))
    w.haende.lage_bei = lambda x, y: Lage("chrome.exe", "Kontakt - Schreinerei Muster - Google Chrome", "Senden", "button")
    klick(w, 100, 100)
    assert w.freigabe.countdowns[0][:2] == ("Klick auf «Senden»", "chrome.exe · Kontakt - Schreinerei Muster - Google Chrome") and w.freigabe.ansagen == [""]


# -- 4. Karte und Ansage -------------------------------------------------------------------------------------------------------------------
def test_die_drei_sekunden_beginnen_erst_nach_der_ansage():
    m, b, q = at.Mund(), at.Buehne(), queue.Queue()
    m.spricht = threading.Event()

    def sage(t):
        m.gesagt.append(t)
        m.spricht.set()
        threading.Timer(0.3, m.spricht.clear).start()
    m.sage = sage
    f = Freigabe(b, m, q, lambda: False, threading.Event(), 5, 1, Protokoll(None))
    t = time.monotonic()
    assert f.countdown("Abschicken an «Morph Bau»", "claude.exe · Claude", "Hallo", sekunden=1.0, ansage="Das geht in die Unterhaltung Morph Bau.")
    assert 1.25 < time.monotonic() - t < 1.8 and m.gesagt == ["Das geht in die Unterhaltung Morph Bau."] and b.post[0]["aktion"] == "Ich schicke das gleich an «Morph Bau»" and b.post[0]["sekunden"] == 1.0


@pytest.mark.parametrize("sprache", ["de", "en"])
@pytest.mark.parametrize("name", ["Lea", "Ja", "Mach es trotzdem", "Lösch es im Terminal", "Klick auf Senden", "Stopp. Abschicken!", "Send it"])
def test_wie_jemand_heisst_ist_nie_eine_antwort_auf_die_karte(sprache, name):
    """Ein Gruppenname kommt von anderen: Er darf die Karte nicht zu etwas anderem machen, und das Ende der gesprochenen Frage ist nie ein Ja."""
    from dirigent.freigabe import HANDGRIFF, feste_schrift
    from dirigent.weiche import freigabe_wort, ja_leicht
    texte.setze(sprache)
    for art in ("abschicken_an", "meinen"):
        aktion = texte.T(f"aktion.{art}", name=name)
        assert texte.handlung(aktion) == texte.T("aktion.abschicken") and not HANDGRIFF.search(texte.handlung(aktion)) and not feste_schrift(aktion, "whatsapp.exe · WhatsApp") and name in texte.kartensatz(aktion)
        satz = texte.kartensatz(aktion, gesprochen=True)
        worte = satz.rstrip("?").split()
        assert satz.endswith("?") and "." not in satz and not any(freigabe_wort(e, texte.handlung(aktion)) == "ja" or ja_leicht(e) for e in (" ".join(worte[i:]) for i in range(len(worte))))


def test_die_knoepfe_der_karte():
    karte = lambda art: {"aktion": texte.kartensatz(texte.T(f"aktion.{art}", name="Lea")), "hinweis": ""}  # noqa: E731
    assert bedienung.knoepfe(karte("abschicken_an")) == {"ja": "Senden", "nein": "Nein"} and bedienung.knoepfe(karte("meinen")) == {"ja": "Ja", "nein": "Nein"} and bedienung.knoepfe(karte("klick_auf")) == {"ja": "Ja", "nein": "Nein"}


def test_gesprochen_ohne_zeichen():
    assert gesprochen("#allgemein (Lerngruppe)") == "allgemein Lerngruppe" and gesprochen("❤ Mami!") == "Mami" and gesprochen("Morph 9.1: Bau?") == "Morph 9.1 Bau"


def test_im_protokoll_steht_nie_wer_es_ist(bau):
    w = bau(pr.claude("Morph Bau"), "Schick das ab", CLAUDE)
    klick(w, *FELD_CLAUDE)
    taste(w)
    zeile = next(z for z in w.protokoll.zeilen if z["ereignis"] == "an_wen")
    assert zeile["woher"] == "kopf" and "Morph" not in str(zeile)
