"""Einen offenen Text gezielt ändern (textaendern.py): Nur das Verlangte ist danach anders, der Rest Zeichen für Zeichen gleich, und Strg+Z nimmt es zurück.

Der Notizblock hier ist so unfreundlich wie Windows: Er legt den Text erst nach einer Weile in die Zwischenablage, sie ist dabei manchmal besetzt, Umbrüche sind \\r\\n, und mit allem markiert
ersetzt der nächste Buchstabe die ganze Datei."""
import re

import pytest

import attrappen as at
from dirigent import konfig, textaendern as ta, uia_text
from dirigent.pfoertner import Lage
from dirigent.protokoll import Protokoll
from dirigent.uia_text import SICHT, Fenstertext
from test_dokument import Bereich, El, Liste, windows  # noqa: F401
from dirigent.werkzeuge import BEIM_FUEHREN, BEIM_PLANEN, OHNE_WIRKUNG, Werkzeuge

R = konfig.lies().regeln
TEXT = "Reise\n\nLX 2084\tZürich  07:15   \nasdf\nAddresse: Rua da Prata\ntest 123\n- Regenjacke\n- Regenjacke\ntest\nPlan\u00a0B\n    test\nasdf\nEnde ohne Umbruch"
BILD = ("anderes", None)


class Notizblock(at.Haende):
    """Editor mit Auswahl, Rückgängig und Zwischenablage."""

    def __init__(self, text=TEXT, prozess="Notepad.exe", titel="notizen.txt \u2013 Editor", ablage=("text", "vom Nutzer"), eol="\r\n", art="text", traege=2):
        super().__init__()
        self.text, self.eol, self.art, self.ablage, self.traege = text, eol, art, ablage, traege
        self.vorn, self.fokus = Lage(prozess, titel), Lage(prozess, titel, "Text-Editor", "document")
        self.von, self.bis, self.alt, self.nr, self.kommt, self.besetzt = 0, 0, [], 7, 0, 1

    # Zwischenablage
    def ablage_nummer(self):
        if self.kommt:  # das Programm braucht einen Augenblick
            self.kommt -= 1
            if not self.kommt:
                self.nr, inhalt = self.nr + 3, self.text[self.von:self.bis].replace("\n", self.eol)
                self.ablage = ("text", inhalt) if self.art == "text" else ("reich", {"text": inhalt, "dazu": {"HTML Format": b"x"}})
        return self.nr

    def ablage_lesen(self):
        if self.besetzt and self.nr > 7:
            self.besetzt -= 1
            raise OSError("besetzt")
        return self.ablage

    def ablage_setzen(self, text):
        self.nr, self.ablage = self.nr + 1, ("text", text)
        return self.nr

    def ablage_setzen_reich(self, inhalt):
        self.nr, self.ablage = self.nr + 1, ("reich", inhalt)
        return self.nr

    def ablage_leeren(self):
        self.nr, self.ablage = self.nr + 1, ("leer", None)
        return self.nr

    # Text
    def _setze(self, neu):
        self.alt.append(self.text)
        self.text = self.text[:self.von] + neu + self.text[self.bis:]
        self.von = self.bis = self.von + len(neu)

    def taste(self, kombi, mal):
        super().taste(kombi, mal)
        for _ in range(mal):
            if kombi == "ctrl+a":
                self.von, self.bis = 0, len(self.text)
            elif kombi == "ctrl+c" and self.von < self.bis:
                self.kommt = self.traege
            elif kombi == "ctrl+v":
                self._setze(self.ablage[1].replace("\r\n", "\n"))
            elif kombi == "Delete":
                self._setze("")
            elif kombi == "ctrl+z" and self.alt:
                self.text = self.alt.pop()
            elif kombi in ("ctrl+Home", "Left"):
                self.von = self.bis = 0

    def tippe(self, text, halt):
        super().tippe(text, halt)
        self._setze(text)

    def fenster_text(self):
        return Fenstertext(self.text.replace("\n", "\r")[:10] + SICHT + self.text.replace("\n", "\r")[10:], "muster")


class Word(Notizblock):
    """Hier markiert Windows jede Stelle. luegt: Bei dieser Stelle nennt es danach etwas anderes."""

    def __init__(self, text=TEXT, luegt=None, **kw):
        super().__init__(text, "WINWORD.EXE", "Brief - Word", **kw)
        self.luegt, self.gewaehlt = luegt, 0

    def text_waehlen(self, alt, erste, nr):
        self.gewaehlt += 1
        ab = -1
        for _ in range(nr + 1):
            ab = self.text.index(erste, ab + 1)
        ab -= alt.index(erste)
        self.von, self.bis = ab, ab + len(alt)
        return "etwas anderes" if self.gewaehlt == self.luegt else self.text[self.von:self.bis].replace("\n", "\r")


def bau(h=None):
    w = Werkzeuge(h or Notizblock(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), R, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    w.ablage_zurueck_s, w.einfuegen_pause_s, w.schlafe = 0.05, 0, lambda s: None
    return w


def tu(w, fehler=False, **eingabe):
    e = w.runde([at.ruf("text_aendern", **eingabe)])[0]
    text = e["content"] if isinstance(e["content"], str) else e["content"][0]["text"]
    assert bool(e.get("is_error")) == fehler, text
    return text


# -- nur das Verlangte ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("h", [Notizblock, Word])
def test_nur_die_genannten_zeilen_verschwinden_und_der_rest_bleibt_zeichen_fuer_zeichen(h):
    w = bau(h())
    a = tu(w, zeilen_weg=["asdf", "test 123"], ersetzen=[{"alt": "- Regenjacke\n- Regenjacke", "neu": "- Regenjacke"}])
    assert w.haende.text == TEXT.replace("asdf\n", "").replace("test 123\n", "").replace("- Regenjacke\n- Regenjacke", "- Regenjacke")
    assert "3 Zeilen gelöscht und 1 Stelle ersetzt" in a and "Zeichen für Zeichen" in a and "Nicht gespeichert" in a
    assert not w.freigabe.fragen and not w.freigabe.countdowns  # nichts geht hinaus, nichts ist weg: Strg+Z


def test_im_editor_ist_es_ein_einziger_schritt_und_nie_bleibt_alles_markiert():
    w = bau()
    tu(w, zeilen_weg=["asdf"])
    assert len(w.haende.alt) == 1 and w.haende.von == w.haende.bis == 0
    w.haende.taste("ctrl+z", 1)
    assert w.haende.text == TEXT


def test_was_der_nutzer_in_der_zwischenablage_hatte_kommt_zurueck():
    import time
    w = bau()
    tu(w, zeilen_weg=["asdf"])
    time.sleep(0.2)
    assert w.haende.ablage == ("text", "vom Nutzer")


def test_ein_bild_in_der_zwischenablage_geht_nie_verloren():
    w = bau(Notizblock(ablage=BILD))
    a = tu(w, True, zeilen_weg=["asdf"])
    assert w.haende.ablage == BILD and w.haende.text == TEXT and "geändert ist nichts" in a and not any(t[0] == "taste" for t in w.haende.taten())
    h = Notizblock(ablage=BILD)  # kann Windows die Stellen markieren, geht es auch ohne sie
    h.text_waehlen = lambda alt, erste, nr: Word.text_waehlen(h, alt, erste, nr)
    h.gewaehlt, h.luegt = 0, None
    w = bau(h)
    tu(w, zeilen_weg=["asdf"])
    assert h.text == TEXT.replace("asdf\n", "") and h.ablage == BILD


@pytest.mark.parametrize("eol", ["\r\n", "\n"])
def test_die_umbrueche_der_datei_bleiben(eol):
    w = bau(Notizblock(eol=eol, prozess="Code.exe", titel="notizen.txt - Visual Studio Code", art="reich"))
    gesetzt = []
    setze = w.haende.ablage_setzen
    w.haende.ablage_setzen = lambda t: (gesetzt.append(t), setze(t))[1]
    tu(w, zeilen_weg=["asdf"])
    assert gesetzt[0] == TEXT.replace("asdf\n", "").replace("\n", eol)


def test_zeigt_der_editor_formatierung_geht_er_stelle_fuer_stelle():
    h = Notizblock(art="reich")  # Fettes und Überschriften gingen am Stück verloren
    h.text_waehlen = lambda alt, erste, nr: Word.text_waehlen(h, alt, erste, nr)
    h.gewaehlt, h.luegt = 0, None
    w = bau(h)
    tu(w, zeilen_weg=["asdf"])
    assert h.text == TEXT.replace("asdf\n", "") and h.gewaehlt == 2 and "ctrl+v" not in [t[1] for t in h.taten()]


# -- im Zweifel gar nichts ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("eingabe, grund", [
    ({"zeilen_weg": ["asdf", "gibt es nicht"]}, "«gibt es nicht»"), ({"ersetzen": [{"alt": "Regenjacke", "neu": "Schirm"}]}, "2-mal"), ({"ersetzen": [{"alt": "Hotel", "neu": "x"}]}, "steht so nicht"),
    ({"zeilen_weg": ["asdf"], "ersetzen": [{"alt": "07:15   \nasdf", "neu": "x"}]}, "überschneiden"), ({}, "fehlt, was sich ändern soll"), ({"ersetzen": [{"alt": " ", "neu": "x"}]}, "alt ist leer"),
    ({"zeilen_weg": ["IBAN [Nummer verdeckt]"]}, "verdeckt")])
def test_ist_eine_stelle_unklar_aendert_er_gar_nichts(eingabe, grund):
    for h in (Notizblock(), Word()):
        w = bau(h)
        a = tu(w, True, **eingabe)
        assert grund in a and "Geändert ist nichts" in a and h.text == TEXT and h.von == h.bis


def test_markiert_windows_etwas_anderes_loescht_er_es_nicht():
    w = bau(Word(luegt=1))
    a = tu(w, True, zeilen_weg=["asdf"])
    assert w.haende.text == TEXT and "Geändert ist nichts" in a and "Delete" not in [t[1] for t in w.haende.taten()]
    w = bau(Word(luegt=2))
    a = tu(w, True, zeilen_weg=["asdf"])  # die hintere ist weg, die vordere nicht: Das sagt er
    assert w.haende.text == TEXT[:TEXT.rindex("asdf\n")] + TEXT[TEXT.rindex("asdf\n") + 5:] and "Geändert ist nur, was dahinter steht: 1 Zeile" in a


@pytest.mark.parametrize("vorn, fokus", [
    (Lage("chrome.exe", "Entwurf - Gmail - Google Chrome"), Lage("chrome.exe", "Entwurf - Gmail - Google Chrome", "Nachrichtentext", "edit")),
    (Lage("slack.exe", "Lea (DM) - Arbeit - Slack"), Lage("slack.exe", "Lea (DM) - Arbeit - Slack", "Nachricht an Lea", "edit")),
    (Lage("WindowsTerminal.exe", "PowerShell"), Lage("WindowsTerminal.exe", "PowerShell", "", "text")),
    (Lage("Code.exe", "a.py - Visual Studio Code"), Lage("Code.exe", "a.py - Visual Studio Code", "Terminal 1, powershell", "edit")),  # Strg+C bräche dort ab, was läuft
    (Lage("Notepad.exe", "a.txt \u2013 Editor"), Lage("Notepad.exe", "a.txt \u2013 Editor", "Datei", "menuitem"))])
def test_nur_im_text_eines_editors_nie_im_chat_browser_oder_terminal(vorn, fokus):
    h = Notizblock()
    h.vorn, h.fokus = vorn, fokus
    tu(bau(h), True, zeilen_weg=["asdf"])
    assert h.text == TEXT and not any(t[0] in ("taste", "tippe") for t in h.taten())


def test_kommt_ein_anderes_fenster_nach_vorn_ersetzt_er_dort_nichts():
    h = Notizblock()
    lesen = h.ablage_lesen

    def dazwischen():
        h.vorn = h.fokus = Lage("chrome.exe", "Bank - Google Chrome", "", "document") if h.nr > 7 and not h.besetzt else h.vorn
        return lesen()
    h.ablage_lesen = dazwischen
    tu(bau(h), True, zeilen_weg=["asdf"])
    assert h.text == TEXT and "ctrl+v" not in [t[1] for t in h.taten() if t[0] == "taste"]


def test_antwortet_der_editor_nicht_bleibt_alles_wie_es_ist():
    w = bau(Notizblock(traege=10 ** 6))
    w.haende.ablage_nummer = lambda: 7
    w.uhr = iter(range(10 ** 6)).__next__
    tu(w, True, zeilen_weg=["asdf"])
    assert w.haende.text == TEXT and w.haende.von == w.haende.bis == 0


def test_stopp_mittendrin_laesst_nie_alles_markiert_und_die_zwischenablage_kommt_zurueck():
    import time
    from dirigent.werkzeuge import Gestoppt
    h = Notizblock()
    w = bau(h)
    taste = h.taste

    def stopp_nach_dem_kopieren(kombi, mal):
        taste(kombi, mal)
        if kombi == "ctrl+c":
            w.stopp.set()
    h.taste = stopp_nach_dem_kopieren
    with pytest.raises(Gestoppt):
        w.runde([at.ruf("text_aendern", zeilen_weg=["asdf"])])
    time.sleep(0.2)
    assert h.text == TEXT and h.von == h.bis == 0 and h.ablage == ("text", "vom Nutzer")


# -- wie dokument es zeigt ---------------------------------------------------------------------------------------------------------------------------
def test_abgeschrieben_wie_dokument_es_zeigt_findet_er_es_trotzdem():
    """Dort fehlen Leerzeichen am Zeilenende, geschützte Leerzeichen und doppelte leere Zeilen."""
    t = "a  \n\n\n\nb\u00a0c\n  test\ntest\nx"
    assert ta.fuehre_aus(t, ta.plane(t, ["b c"], [])) == "a  \n\n\n\n  test\ntest\nx"
    assert ta.fuehre_aus(t, ta.plane(t, ["test"], [])) == "a  \n\n\n\nb\u00a0c\n  test\nx"  # genau so geschrieben zuerst: Die eingerückte bleibt
    assert ta.fuehre_aus(t, ta.plane(t, [], [{"alt": "a\n\nb", "neu": "a\nb"}])) == "a\nb\u00a0c\n  test\ntest\nx"
    assert ta.fuehre_aus(t, ta.plane(t, ["x"], [])) == "a  \n\n\n\nb\u00a0c\n  test\ntest"  # die letzte: ohne leere Zeile am Ende
    assert ta.fuehre_aus(t, ta.plane(t, [""], [])) == "a  \nb\u00a0c\n  test\ntest\nx"
    assert ta.fuehre_aus("x y x", ta.plane("x y x", [], [{"alt": "x", "neu": "z", "alle": True}])) == "z y z"


def test_dokument_nennt_claude_den_weg():
    w = bau()
    a = w.runde([at.ruf("dokument")])[0]["content"]
    assert "`text_aendern`" in a.split("</dokument-")[1]
    w.haende.vorn = Lage("chrome.exe", "Wikipedia - Google Chrome")
    assert "text_aendern" not in w.runde([at.ruf("dokument")])[0]["content"]


# -- zurück ------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("h", [Notizblock, Word])
def test_zurueck_bringt_genau_den_alten_text(h):
    w = bau(h())
    tu(w, zeilen_weg=["asdf", "test"], ersetzen=[{"alt": "Addresse", "neu": "Adresse"}])
    assert w.haende.text != TEXT
    w.neuer_auftrag()  # "Mach das rückgängig" ist ein neuer Auftrag
    assert "text_aendern" in w.taten.eben() and "zurueck" in w.taten.eben()
    assert "wieder genau" in tu(w, zurueck=True) and w.haende.text == TEXT
    assert "keine Änderung" in tu(w, True, zurueck=True)


def test_zurueck_nimmt_nie_zurueck_was_der_nutzer_danach_schrieb():
    w = bau()
    tu(w, zeilen_weg=["asdf"])
    w.haende.von = w.haende.bis = 0
    w.haende._setze("Neu vom Nutzer\n")
    stand = w.haende.text
    a = tu(w, True, zurueck=True)
    assert w.haende.text == stand and "«asdf»" in a and "weitergeschrieben" in a


def test_zurueck_nur_im_selben_fenster():
    w = bau()
    tu(w, zeilen_weg=["asdf"])
    stand, w.haende.vorn, w.haende.vorn_merken = w.haende.text, Lage("Notepad.exe", "anderes.txt \u2013 Editor"), lambda: "ein zweites"
    assert "anderen Fenster" in tu(w, True, zurueck=True) and w.haende.text == stand
    w.haende.vorn_merken = lambda: "vorn"  # dasselbe Fenster, aber ein anderer Reiter: Dort steht auch ein anderer Text
    w.haende.text = "Einkauf\nMilch"
    assert "ein anderer Reiter" in tu(w, True, zurueck=True) and w.haende.text == "Einkauf\nMilch"


class Notiz(Notizblock):
    """Nie gespeichert: Im Editor von Windows 11 heisst sie wie ihre erste Zeile."""
    def lage_vorn(self): return Lage("Notepad.exe", f"*{(self.text.splitlines() or ['Unbenannt'])[0][:40]} \u2013 Editor")
    def lage_fokus(self): return Lage("Notepad.exe", self.lage_vorn().titel, "Text-Editor", "document")


@pytest.mark.parametrize("weg", [["Reise"], [TEXT]])
def test_zurueck_geht_auch_wenn_die_notiz_danach_anders_heisst(weg):
    """Die erste Zeile ist weg, also heisst das Fenster anders, und "Mach das rückgängig" hielt es für ein fremdes. Auch, wenn gar nichts mehr dasteht."""
    w = bau(Notiz())
    davor = w.haende.lage_vorn().titel
    tu(w, zeilen_weg=weg)
    assert w.haende.lage_vorn().titel != davor
    assert "wieder genau" in tu(w, zurueck=True) and w.haende.text == TEXT


def test_beim_fuehren_und_planen_aendert_er_nichts():
    assert "text_aendern" not in BEIM_FUEHREN | BEIM_PLANEN | OHNE_WIRKUNG


def test_eine_kontonummer_im_text_hindert_nicht_und_kommt_nie_zu_claude():
    t = TEXT + "\nKarte 4111 1111 1111 1111"
    w = bau(Notizblock(t))
    a = tu(w, zeilen_weg=["asdf"])
    assert w.haende.text == t.replace("asdf\n", "") and "4111" not in a
    tu(w, True, ersetzen=[{"alt": "Plan", "neu": "Karte 4111 1111 1111 1111"}])  # selbst tippt er nie eine
    assert re.search("Plan", w.haende.text)


# -- die Stelle markieren, mit einem nachgebauten Textmuster von Windows (uia_text.waehle) ---------------------------------------------------------------
class Stueck_(Bereich):
    """Wie IUIAutomationTextRange: findet nur den nächsten Treffer, zählt einen Absatz als ein Zeichen (\\r) und markiert erst mit Select."""
    wahl = None

    def Clone(self): return Stueck_(self.text, self.a, self.e)

    def FindText(self, was, rueckwaerts, egal):
        i = self.text.find(was, self.a, self.e)
        return Stueck_(self.text, i, i + len(was)) if i >= 0 else None

    def MoveEndpointByUnit(self, welches, einheit, n):
        assert einheit == uia_text.ZEICHEN
        self.a, self.e = (max(self.a + n, 0), self.e) if welches == uia_text.ANFANG else (self.a, min(self.e + n, len(self.text)))

    def Select(self): Stueck_.wahl = self


def test_windows_markiert_genau_die_gemeinte_stelle(windows):  # noqa: F811
    text = "Titel\rtest\rtest 123\rtest\rEnde"
    seite = El(50030, text=text)
    seite.GetPattern = lambda nr: at.N(DocumentRange=Stueck_(text, 0, len(text)), GetVisibleRanges=lambda: Liste([]), RangeFromChild=None, GetSelection=lambda: Liste([Stueck_.wahl])) if nr == 10014 else None
    windows(El(50033, kinder=[seite]))
    assert uia_text.waehle("test\n", "test", 2) == "test\r" and (Stueck_.wahl.a, Stueck_.wahl.e) == (20, 25)  # die dritte Fundstelle, nicht "test 123"
    assert uia_text.waehle("\nEnde", "Ende", 0) == "\rEnde"  # die letzte Zeile, mit dem Umbruch davor
    Stueck_.wahl = None
    assert uia_text.waehle("gibt es nicht", "gibt es nicht", 0) is None and uia_text.waehle("test", "test", 9) is None and Stueck_.wahl is None
