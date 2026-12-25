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
            elif kombi == "ctrl+End":
                self.von = self.bis = len(self.text)

    def tippe(self, text, halt):
        super().tippe(text, halt)
        self._setze(text)

    def fenster_text(self):
        return Fenstertext(self.text.replace("\n", "\r")[:10] + SICHT + self.text.replace("\n", "\r")[10:], "muster")


class Feld(Notizblock):
    """Ein Programm, das Windows das Feld mit dem Cursor nennt. luegt: Beim so vielten Markieren trifft Windows das Falsche."""

    def __init__(self, text=TEXT, luegt=None, wo=("discord.exe", "#allgemein - Discord", "Nachricht an #allgemein"), **kw):
        super().__init__(text, **kw)
        if wo:
            self.vorn, self.fokus = Lage(wo[0], wo[1]), Lage(wo[0], wo[1], wo[2], "edit")
        self.luegt, self.gewaehlt = luegt, 0
        self.von = self.bis = len(text)

    def feld_ganz(self): return self.text.replace("\n", "\r"), self.bis == len(self.text)

    def feld_waehlen(self, davor, alt):
        self.gewaehlt += 1
        self.von = len(davor) + (1 if self.gewaehlt == self.luegt else 0)
        self.bis = self.von + len(alt)
        return self.text[:self.von].replace("\n", "\r"), self.text[self.von:self.bis].replace("\n", "\r")


def tasten(h): return [t[1] for t in h.taten() if t[0] in ("taste", "tippe")]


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
    (Lage("chrome.exe", "Posteingang - Gmail - Google Chrome"), Lage("chrome.exe", "Posteingang - Gmail - Google Chrome", "Posteingang", "document")),  # in keinem Feld: Entf träfe die Mail
    (Lage("outlook.exe", "Posteingang - Outlook"), Lage("outlook.exe", "Posteingang - Outlook", "Nachricht", "document")),
    (Lage("chrome.exe", "Anmelden - Google Chrome"), Lage("chrome.exe", "Anmelden - Google Chrome", "Passwort", "edit", passwort=True)),
    (Lage("WindowsTerminal.exe", "PowerShell"), Lage("WindowsTerminal.exe", "PowerShell", "", "text")),
    (Lage("Code.exe", "a.py - Visual Studio Code"), Lage("Code.exe", "a.py - Visual Studio Code", "Terminal 1, powershell", "edit")),  # Strg+C bräche dort ab, was läuft
    (Lage("Notepad.exe", "a.txt \u2013 Editor"), Lage("Notepad.exe", "a.txt \u2013 Editor", "Datei", "menuitem"))])
def test_nur_wo_man_schreibt_nie_im_terminal_in_der_offenen_mail_oder_im_passwortfeld(vorn, fokus):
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


# -- "Schreib steh hier statt steh" ------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("wo", [None, ("discord.exe", "#allgemein - Discord", "Nachricht an #allgemein"), ("chrome.exe", "Neue Nachricht - Gmail - Google Chrome", "Nachrichtentext")])
def test_ein_wort_wird_ersetzt_und_sonst_sieht_man_nichts(wo):
    """Im Editor, in einem Chat und in einer Mail im Browser: kein Strg+A, kein Einfügen, die Zwischenablage bleibt unberührt, und der Cursor steht danach wieder am Ende."""
    h = Feld("Hoi Tim, ich steh am Bahnhof", wo=wo)
    w = bau(h)
    a = tu(w, ersetzen=[{"alt": "ich steh am", "neu": "ich steh hier am"}])
    assert h.text == "Hoi Tim, ich steh hier am Bahnhof" and tasten(h) == ["hier am", "ctrl+End"] and h.ablage == ("text", "vom Nutzer") and h.nr == 7
    assert h.von == h.bis == len(h.text) and "1 Stelle ersetzt" in a and "Zeichen für Zeichen" in a and not w.freigabe.fragen
    tu(w, zurueck=True)
    assert h.text == "Hoi Tim, ich steh am Bahnhof"


@pytest.mark.parametrize("text, alt, neu, markiert, getippt", [
    ("Hoi, ich steh am Bahnhof", "ich steh am Bahnhof", "ich steh hier am Bahnhof", "am", "hier am"), ("ich steh da", "steh", "steh hier", "steh", "steh hier"), ("um acht am See", "um acht am See", "um neun am See", "acht", "neun"),
    ("steh da", "steh da", "ich steh da", "steh", "ich steh"), ("a b c", "a b c", "a c", "b c", "c"), ("eins\nzwei drei", "eins\nzwei drei", "eins\nzwei vier", "drei", "vier"), ("Bahnhof", "Bahnhof", "Bahnhöfe", "Bahnhof", "Bahnhöfe")])
def test_nur_die_woerter_die_anders_sind(text, alt, neu, markiert, getippt):
    (s,) = ta.plane(text, [], [{"alt": alt, "neu": neu}])
    k = ta.knapp(text, s)
    assert (text[k.ab:k.bis], k.neu) == (markiert, getippt) and ta.fuehre_aus(text, [k]) == ta.fuehre_aus(text, [s])


def test_knapp_aendert_nie_etwas_anderes():
    import random
    z = random.Random(3)
    wort = lambda: "".join(z.choice("ab \n") for _ in range(z.randint(0, 7)))  # noqa: E731
    for _ in range(4000):
        davor, alt, neu, danach = wort(), wort(), wort(), wort()
        s = ta.Stelle(len(davor), len(davor) + len(alt), neu)
        k = ta.knapp(davor + alt + danach, s)
        assert ta.fuehre_aus(davor + alt + danach, [k]) == davor + neu + danach and k.ab <= k.bis, (davor, alt, neu, danach)


@pytest.mark.parametrize("luegt, zwei", [(1, False), (1, True), (2, True)])
def test_trifft_windows_die_stelle_nicht_gilt_der_weg_mit_dem_ganzen_text(luegt, zwei):
    h = Feld("eins zwei drei vier", luegt=luegt, wo=None)
    a = tu(bau(h), ersetzen=[{"alt": "zwei", "neu": "2"}] + ([{"alt": "vier", "neu": "4"}] if zwei else []))
    assert h.text == ("eins 2 drei 4" if zwei else "eins 2 drei vier") and len(h.alt) == 1 and tasten(h).count("ctrl+v") == 1 and "Zeichen für Zeichen" in a  # genau ein Schritt: Davor hat er nichts angefasst


def test_mitten_darin_trifft_windows_daneben_dann_sagt_er_genau_was_anders_ist():
    h = Feld("eins zwei drei vier", luegt=4, wo=None)  # zwei zum Prüfen, eine zum Ersetzen, die nächste daneben
    a = tu(bau(h), True, ersetzen=[{"alt": "zwei", "neu": "2"}, {"alt": "vier", "neu": "4"}])
    assert h.text == "eins zwei drei 4" and "«zwei» liess sich nicht sicher markieren" in a and "1 Stelle ersetzt" in a and h.von == h.bis


def test_viele_stellen_gehen_im_editor_auf_einmal():
    h = Feld("a b a b a b a b", wo=None)
    tu(bau(h), ersetzen=[{"alt": "a", "neu": "c", "alle": True}])
    assert h.text == "c b c b c b c b" and len(h.alt) == 1 and not h.gewaehlt


def test_steht_das_wort_mehrmals_da_oder_kommt_ein_anderes_programm_aendert_er_nichts():
    h = Feld("steh auf, ich steh hier", art="reich")
    assert "kommt 2-mal vor" in tu(bau(h), True, ersetzen=[{"alt": "steh", "neu": "stehe"}]) and h.text == "steh auf, ich steh hier" and h.von == h.bis and tasten(h) == []  # auch kein Strg+A: Das sähe man
    h = Feld("ich steh hier")
    waehlen = h.feld_waehlen

    def dazwischen(davor, alt):
        h.vorn = h.fokus = Lage("chrome.exe", "Bank - Google Chrome", "Suche", "edit")
        return waehlen(davor, alt)
    h.feld_waehlen = dazwischen
    assert "abgebrochen" in tu(bau(h), True, ersetzen=[{"alt": "steh", "neu": "stehe"}]) and h.text == "ich steh hier"


def test_im_chat_geht_ein_umbruch_nie_als_enter_hinaus_und_formatierung_nie_verloren():
    h = Feld("Punkt eins")
    tu(bau(h), ersetzen=[{"alt": "Punkt eins", "neu": "Punkt eins\nPunkt zwei"}])
    assert h.text == "Punkt eins\nPunkt zwei" and "Return" not in tasten(h) and "ctrl+v" in tasten(h)
    h = Feld("Hoi @Tim, ich steh da", luegt=1, art="reich")  # daneben markiert, und kopiert käme die Erwähnung nur als Text zurück
    assert "Geändert ist nichts" in tu(bau(h), True, ersetzen=[{"alt": "steh", "neu": "stehe"}]) and h.text == "Hoi @Tim, ich steh da" and "ctrl+v" not in tasten(h)


def test_die_karte_vor_dem_senden_zeigt_den_geaenderten_text():
    h = Feld("")
    w = bau(h)
    h.unter = {}
    w.runde([at.ruf("type", kasten=True, text="ich steh am Bahnhof")])
    tu(w, ersetzen=[{"alt": "steh", "neu": "stehe schon"}])
    w.runde([at.ruf("key", kasten=True, text="Return")])
    assert w.freigabe.fragen and "ich stehe schon am Bahnhof" in str(w.freigabe.fragen[-1]) and "ich steh am" not in str(w.freigabe.fragen[-1])


def test_windows_markiert_im_feld_und_nie_im_verlauf_daneben(windows):  # noqa: F811
    """Der Chat zeigt dasselbe Wort auch im Verlauf: Es zählt nur das Feld mit dem Cursor."""
    text = "ich steh da\rund steh hier"
    feld = El(50004, "Nachricht an Lea")
    muster = at.N(DocumentRange=Stueck_(text, 0, len(text)), GetSelection=lambda: Liste([Stueck_.wahl]))
    feld.GetPattern = lambda nr: muster if nr == 10014 else None
    Stueck_.wahl = Stueck_(text, len(text), len(text))
    windows(El(50033, kinder=[El(50030, "Verlauf", text="steh steh steh"), feld]), fokus=feld)
    assert uia_text.feld_lesen() == (text, True)
    assert uia_text.feld_waehlen("ich steh da\nund ", "steh") == ("ich steh da\rund ", "steh") and (Stueck_.wahl.a, Stueck_.wahl.e) == (16, 20)
    assert uia_text.feld_waehlen("ich steh da", "\nund steh") == ("ich steh da", "\rund steh") and uia_text.feld_waehlen("", "fehlt") is None
    feld.CurrentIsPassword = feld.IsPassword = True
    feld.Element.CurrentName = feld.Name = "Kartennummer"
    assert uia_text.feld_lesen() is None and uia_text.feld_waehlen("", "steh") is None


@pytest.mark.parametrize("kann", ["findet nichts", "findet immer das erste", "wirft", "zählt anders"])
def test_wo_sich_nichts_suchen_laesst_zaehlt_er_ab(windows, monkeypatch, kann):  # noqa: F811
    """Der Prüfbericht vom 24.12.: Im eigenen Testfeld (Qt) markierte Windows nicht genau das Wort, und zwar sofort (0.1 s, gewartet hätte er 0.6 s). In Notepad ging es um 16:05."""
    text = "steh auf 🙂\nich steh hier, steh"

    def finde(self, was, rueckwaerts, egal):
        if kann == "wirft":
            raise OSError("nicht unterstützt")
        i = self.text.find(was)
        return Stueck_(self.text, i, i + len(was)) if kann == "findet immer das erste" and i >= 0 else None
    monkeypatch.setattr(Stueck_, "FindText", finde)
    if kann == "zählt anders":  # Qt rechnet in UTF-16: Ein Emoji sind zwei
        weit = lambda t, n: next((i for i in range(len(t) + 1) if len(t[:i].encode("utf-16-le")) // 2 >= n), len(t))  # noqa: E731
        monkeypatch.setattr(Stueck_, "MoveEndpointByUnit", lambda s, welches, e, n: setattr(s, "e", s.e + weit(s.text[s.e:], n) if n >= 0 else s.e + n))
    feld = El(50004, "Selbsttest Feld")
    muster = at.N(DocumentRange=Stueck_(text, 0, len(text)), GetSelection=lambda: Liste([Stueck_.wahl]))
    feld.GetPattern = lambda nr: muster if nr == 10014 else None
    windows(El(50033, kinder=[feld]), fokus=feld)
    assert uia_text.feld_waehlen("steh auf 🙂\nich ", "steh") == ("steh auf 🙂\nich ", "steh") and (Stueck_.wahl.a, Stueck_.wahl.e) == (15, 19)
    assert uia_text.feld_waehlen("steh auf 🙂", "\nich") == ("steh auf 🙂", "\nich")
    davor = Stueck_.wahl
    assert uia_text.feld_waehlen("steht nicht da ", "steh") != ("steht nicht da ", "steh") and (kann == "findet immer das erste" or Stueck_.wahl is davor)
