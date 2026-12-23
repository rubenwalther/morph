"""Mach das nochmal (nochmal.py): derselbe Auftrag, ohne ihn neu zu erklären, mit neuen Rechten, und blind nur, was sicher dasselbe meint."""
import collections
import sys
import threading
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import nochmal, werkzeuge  # noqa: E402
from dirigent.nochmal import Nochmal, deute, folge_aus  # noqa: E402
from dirigent.pfoertner import Entscheid, Lage  # noqa: E402
from dirigent.taten import Tat, Taten  # noqa: E402
from test_alltag import antwort, fertig, sagen  # noqa: E402
from test_alltag import bau as alltag_bau  # noqa: E402,F401  eine Vorrichtung

ECHT = "folge" in werkzeuge.EIGENE_NAMEN  # sobald es Folgen gibt


@pytest.fixture
def bau(alltag_bau):  # noqa: F811
    """Wie in test_alltag, dazu: d.claude.erste ist die ganze erste Nachricht des letzten Auftrags."""
    def neu(*a, **kw):
        d = alltag_bau(*a, **kw)
        stream, d.claude.erste = d.claude.stream, ""

        def mit_erster(messages, **mehr):
            if len(messages) == 1:
                d.claude.erste = messages[0]["content"][-1]["text"]
            return stream(messages=messages, **mehr)
        d.claude.stream = mit_erster
        return d
    return neu


@pytest.mark.parametrize("satz, wie", [
    ("Mach das nochmal", "ganz"), ("Nochmal", "ganz"), ("Noch einmal bitte", "ganz"), ("Dasselbe nochmal", "ganz"), ("Wie vorhin", "ganz"), ("Mach es genau so wie vorhin", "ganz"), ("Mach den letzten Auftrag nochmal", "ganz"),
    ("Kannst du das nochmal machen?", "ganz"), ("Do that again", "ganz"), ("Same again", "ganz"), ("Again, please", "ganz"), ("Wiederhol das", "wiederhol"), ("Repeat that", "wiederhol"),
    ("Dasselbe nochmal, aber mit Chrome", "anders"), ("Das Gleiche für die zweite Datei", "anders"), ("Wie vorhin, nur ohne Ton", "anders"), ("Do the same for the second file", "anders"), ("Same again but with Chrome", "anders"),
    ("Mach das", ""), ("Mach es", ""), ("Do it", ""), ("Das", ""), ("Mach das nochmal auf", ""), ("Mach das Fenster nochmal auf", ""), ("Sag das nochmal", ""), ("Erklär mir das nochmal", ""), ("Zeichne es nochmal, aber grösser", ""),
    ("Nochmal von vorne", ""), ("Das gleiche Lied nochmal", ""), ("Nochmal bitte, ich habe nichts gehört", ""), ("Mach mir einen Kaffee wie vorhin", ""), ("Mach es mit Chrome", ""), ("Nochmal lauter", ""), ("", "")])
def test_was_nochmal_meint_und_was_nicht(satz, wie):
    assert deute(satz) == wie


# -- nach einem festen Befehl ----------------------------------------------------------------------------------------------------------
def test_nach_einem_festen_befehl_ohne_claude(bau):
    d = sagen(bau(), "Öffne Spotify", "Danke", "Mach das nochmal", "Morph, nochmal")
    assert d.apps.auf == ["spotify"] * 3 and not d.claude.auftraege


def test_dasselbe_mit_etwas_anderem_versteht_claude(bau):
    d = sagen(bau(), "Öffne Spotify", "Dasselbe, aber mit Deezer")
    assert d.apps.auf == ["spotify"] and d.claude.auftraege == ["Dasselbe, aber mit Deezer"] and "«Öffne Spotify»." in d.claude.erste


def test_die_rechte_kommen_vom_neuen_satz(bau):
    d = bau()
    d.k["freigabe"]["einstellungen_nur_mit_taste"] = True
    d.haende.offen.append(N(prozess="word.exe", titel="Word", hwnd=9, klein=False))
    sagen(d, "Schliess Word")
    assert d.zu == [9]
    sagen(d, "Morph, mach das nochmal", taste=False)  # ohne Taste schliesst er auch beim zweiten Mal nichts von selbst
    assert d.zu == [9]


def test_ein_wort_aus_dem_zimmer_wiederholt_nichts(bau):
    d = sagen(bau("immer"), "Öffne Spotify")
    sagen(d, "Mach das nochmal", taste=False)
    assert d.apps.auf == ["spotify"]


def test_waehrend_er_arbeitet_meint_es_den_laufenden_auftrag(bau):
    d = sagen(bau(), "Öffne Spotify")
    d.claude.antworten = [at.antwort(at.ruf("key", True, text="ctrl+f")), antwort("Da.")]
    d.claude.warte = threading.Event()
    d.satz("Such nach Bergen", True)
    d.satz("Mach das nochmal", True)
    d.claude.warte.set()
    fertig(d)
    assert d.apps.auf == ["spotify"] and d.claude.auftraege == ["Such nach Bergen", "Mach das nochmal"] and "«Such nach Bergen»" in d.claude.erste


# -- nach einem Auftrag an Claude ------------------------------------------------------------------------------------------------------
def klick_auf(d, name, typ="button", x=100, y=100):
    a = d.werkzeuge.abbild or (d.werkzeuge.neues_bild(), d.werkzeuge.abbild)[1]
    d.haende.unter[a.zum_schirm(x, y)] = Lage("word.exe", "Bericht - Word", name, typ)
    return at.ruf("left_click", True, coordinate=[x, y])


def test_claude_weiss_was_gemeint_ist_und_was_er_tat(bau):
    d = bau()
    d.haende.vorn = Lage("word.exe", "Bericht - Word")
    d.claude.antworten = [at.antwort(klick_auf(d, "Fett"), at.ruf("key", True, text="ctrl+s")), antwort("Fett und gespeichert.")]
    sagen(d, "Mach das fett und speicher")
    assert "meint der Nutzer" not in d.claude.erste
    sagen(d, "Mach das nochmal")
    assert "«Mach das nochmal» meint der Nutzer seinen Auftrag" in d.claude.erste and "«Mach das fett und speicher»" in d.claude.erste
    assert "1. left_click «Fett»" in d.claude.erste and "2. key ctrl+s" in d.claude.erste and d.claude.auftraege[-1] == "Mach das nochmal"
    sagen(d, "Dasselbe, aber kursiv")  # und nach einer Wiederholung ist weiter der erste Satz gemeint
    assert "«Mach das fett und speicher»" in d.claude.erste
    sagen(d, "Nochmal")
    assert "«Mach das fett und speicher», danach «Dasselbe, aber kursiv»" in d.claude.erste
    sagen(d, "Wie spät ist es in Tokio")
    assert "meint der Nutzer" not in d.claude.erste  # der gewöhnliche Auftrag trägt nichts davon


def test_antwort_und_korrektur_gehoeren_zum_auftrag(bau):
    d = bau()
    d.claude.antworten = [antwort("Welches Konto meinen Sie?"), antwort("Offen.")]
    sagen(d, "Öffne mein Konto beim Verein und zeig die Termine", "Das private", "Nochmal")
    assert "«Öffne mein Konto beim Verein und zeig die Termine», danach «Das private»" in d.claude.erste


def test_wurde_seither_nur_geredet_ist_die_letzte_tat_gemeint(bau):
    d = bau()
    d.haende.vorn = Lage("word.exe", "Bericht - Word")
    d.claude.antworten = [at.antwort(klick_auf(d, "Fett")), antwort("Fett."), antwort("Es ist drei Grad.")]
    sagen(d, "Mach den Text fett", "Wie warm ist es in Zürich", "Mach das nochmal")
    assert "«Mach den Text fett»." in d.claude.erste and "left_click «Fett»" in d.claude.erste
    sagen(d, "Wie warm ist es in Zürich", "Dasselbe für Bern")  # das hier meint die Frage
    assert "«Wie warm ist es in Zürich»." in d.claude.erste and "left_click «Fett»" not in d.claude.erste
    e = sagen(bau(), "Öffne Spotify", "Wie warm ist es in Zürich", "Mach das nochmal")
    assert e.apps.auf == ["spotify"] * 2


def test_wie_vorhin_als_antwort_auf_eine_frage_ist_eine_antwort(bau):
    d = bau()
    d.claude.antworten = [antwort("Wie soll die Datei heissen?")]
    sagen(d, "Speicher das für mich ab", "Wie vorhin")
    assert d.claude.auftraege[-1] == "Wie vorhin" and "meint der Nutzer" not in d.claude.erste


def test_wiederhol_das_nach_einer_antwort_heisst_sag_es_nochmal(bau):
    d = bau()
    d.claude.antworten = [antwort("Es ist drei Grad.")]
    sagen(d, "Wie warm ist es", "Wiederhol das")
    assert "meint der Nutzer" not in d.claude.erste and "drei Grad" in d.claude.erste  # aus dem Verlauf


def test_ohne_etwas_davor_und_nach_etwas_anderem_bleibt_der_satz_wie_er_ist(bau):
    d = sagen(bau(), "Mach das nochmal")
    assert d.claude.auftraege == ["Mach das nochmal"] and "meint der Nutzer" not in d.claude.erste
    n = Nochmal()
    n.fest(N(art="oeffnen", teile=("word",)), "Öffne Word")
    n.fest(N(art="chat", teile=("sag",)), "Sag dem Chat, er soll weitermachen")
    assert n.hoere("Nochmal") == "Nochmal"


def test_denkstufe_nach_dem_gemeinten_auftrag(bau):
    d, stufen = bau(), []
    d.claude.antworten = [at.antwort(at.ruf("key", True, text="ctrl+b")), antwort("Fett.")]
    waehle = d.denktiefe.waehle
    d.denktiefe.waehle = lambda *a, **kw: stufen.append(waehle(*a, **kw)) or stufen[-1]
    sagen(d, "Mach den Text gross", "Mach das nochmal")
    assert [s.grund for s in stufen] == ["leicht", "leicht"]


# -- Senden und Löschen ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("titel", ["Gmail", "Claude"])
def test_senden_wartet_beim_wiederholen_immer_auf_ein_ja(bau, titel):
    d = bau(opus=True)
    d.werkzeuge.streng, d.werkzeuge.mit_taste = lambda: False, lambda: True
    d.freigabe = d.werkzeuge.freigabe = at.Freigabe(True)
    d.freigabe.offen = False
    lage = Lage("chrome.exe", titel, "Senden", "button")
    d.haende.vorn, d.haende.lage_bei = lage, lambda x, y: lage
    d.werkzeuge.neues_bild()
    klick = lambda: at.antwort(at.ruf("left_click", True, coordinate=[5, 5]))  # noqa: E731
    d.claude.antworten = [klick(), antwort("OK"), klick(), antwort("OK")]
    sagen(d, "Klick auf Senden")
    assert not d.freigabe.fragen and len(d.freigabe.countdowns) == 1  # eben selbst verlangt: nur kurz zu sehen
    sagen(d, "Mach das nochmal")
    assert len(d.freigabe.fragen) == 1 and len(d.freigabe.countdowns) == 1


# -- blind wiederholen: was darf, was nicht ------------------------------------------------------------------------------------------------
def tat(name, ding="", typ="", vorn="word.exe", daten=None, **eingabe):
    return Tat(name, ding, "", "", "", 0.0, 1, typ, vorn, daten or eingabe)


KLICK = tat("left_click", "Fett", "button", coordinate=[1, 2])
LANG = "Alle Änderungen annehmen und danach die Nachverfolgung wieder anzeigen"


def test_handlungen_werden_eine_folge_mit_dem_programm_das_danach_vorn_ist():
    f = folge_aus("Öffne Word, mach den Titel fett und blättere", [tat("oeffne", "Word", vorn="chrome.exe", daten={"name": "Word"}), KLICK, tat("key", text="Page_Down", repeat=2)], "word.exe")
    assert f == [{"tu": "oeffne", "was": "Word", "dann": {"fenster": "word.exe"}}, {"tu": "klick", "was": "Fett", "art": "knopf"}, {"tu": "taste", "was": "Page_Down", "mal": 2}]
    assert folge_aus("Nimm alles an", [tat("klick", LANG[:20] + " …", "button", was=LANG, art="button")])[0]["was"] == LANG  # aus einer Folge: der ganze Name


@pytest.mark.parametrize("satz, handlung", [
    ("Klick auf den nächsten Treffer", KLICK), ("Klick hier", KLICK), ("Trag das für heute ein", KLICK),  # beim nächsten Mal ein anderer
    ("Mach alles fett", tat("left_click", "", "button")), ("Mach alles fett", tat("left_click", "Seite 1", "document")), ("Mach alles fett", tat("left_click", "Alle Änderungen annehmen und …", "button")),
    ("Mach alles fett", tat("left_click", "Fett", "")), ("Mach alles fett", tat("left_click", "Fett", "button", vorn="")),  # taten.py weiss es nicht
    ("Öffne den Bericht", tat("klick", "Bericht", "listitem", was="Bericht", art="listitem")),  # aus einer Folge: War es ein Doppelklick?
    ("Antworte Lea", tat("type", "Nachricht", "edit", text="Bin gleich da")),  # von Claude formuliert
    ("Füg Text ein", tat("key", text="ctrl+v")), ("Schreib hallo", tat("type", "Text", "edit", text="hallo\n")), ("Lass den Befehl laufen", tat("key", vorn="windowsterminal.exe", text="Return")),
    ("Öffne die Rechnung", tat("webseite", url="https://x.ch/rechnung/8902")), ("Zeig das Profil", tat("webseite", url="https://x.ch/s?q=lea+muster")),
    ("Leg Word links hin", tat("fenster", titel="Word", platz="links")), ("Mach alles", tat("bild_einfuegen", svg="<svg/>")), ("Mach alles", tat("hold_key", text="a", duration=1))])
def test_was_nicht_sicher_dasselbe_meint_macht_claude(satz, handlung):
    assert folge_aus(satz, [handlung]) is None


def test_eigene_worte_und_tasten_gehen_auch_wenn_der_satz_zeigt():
    lofi = "https://www.youtube.com/results?search_query=lofi"
    assert folge_aus("Such auf YouTube nach Lofi", [tat("webseite", url=lofi)], "chrome.exe") == [{"tu": "webseite", "was": lofi, "dann": {"fenster": "chrome.exe"}}]
    assert folge_aus("Geh zum nächsten Tab", [tat("key", text="ctrl+Tab")]) == [{"tu": "taste", "was": "ctrl+Tab"}]
    assert folge_aus("Schreib hallo Welt ins Suchfeld", [tat("left_click", "Suche", "edit"), tat("type", "Suche", "edit", text="Hallo Welt")]) == \
        [{"tu": "tippe", "was": "Hallo Welt", "feld": "Suche"}]
    assert folge_aus("Roll runter", [tat("scroll", scroll_direction="down", scroll_amount=10)]) == [{"tu": "rolle", "was": "unten", "mal": 2}]
    assert folge_aus("Mach alles fett", []) is None and folge_aus("Mach alles fett", [KLICK] * 11) is None


# -- das Abspielen --------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def folge(monkeypatch):
    """Ein Werkzeug `folge`, das sich nur merkt, was es bekam, und sagt, was der Test will."""
    f = N(plaene=[], sagt="OK, alle Schritte erledigt.", tut=lambda w: None)

    def _w_folge(self, schritte, fuer=None, fenster=""):
        f.plaene.append(schritte)
        f.tut(self)
        return f.sagt, True
    schritt = {k: {"type": t} for k, t in (("tu", "string"), ("was", "string"), ("feld", "string"), ("art", "string"), ("mal", "integer"))} | {"dann": {"type": "object", "properties": {"fenster": {"type": "string"}}, "required": []}}
    monkeypatch.setitem(werkzeuge.EIGENE_NAMEN, "folge", {"type": "object", "properties": {"schritte": {"type": "array", "items": {"type": "object", "properties": schritt, "required": ["tu"]}}}, "required": ["schritte"]})
    monkeypatch.setattr(werkzeuge.Werkzeuge, "_w_folge", _w_folge, raising=False)
    return f


def fett(bau, letztes="OK"):
    d = bau()
    d.haende.vorn = Lage("word.exe", "Bericht - Word")
    d.claude.antworten = [at.antwort(klick_auf(d, "Fett")), antwort(letztes)]
    return sagen(d, "Mach den Text fett")


def test_spielt_es_ohne_claude_ab(bau, folge):
    d = fett(bau)
    n, bilder = len(d.claude.auftraege), d.werkzeuge.augen.bilder
    sagen(d, "Mach das nochmal")
    assert folge.plaene == [[{"tu": "klick", "was": "Fett", "art": "knopf"}]] and len(d.claude.auftraege) == n and d.werkzeuge.augen.bilder == bilder
    nummer = d.werkzeuge.nochmal.letzter.nummer
    sagen(d, "Nochmal")
    assert len(folge.plaene) == 2 and folge.plaene[0] == folge.plaene[1] and d.werkzeuge.nochmal.letzter.nummer == nummer
    assert d.mund.gesagt == [] and d.hirn.verlauf[-1][1:] == ("Nochmal", "OK") and d.werkzeuge.bild_nach_aktion  # man sieht es ja: still


def test_beim_ersten_unterschied_uebernimmt_claude_dort(bau, folge):
    d = fett(bau)
    folge.sagt = "HALT bei Schritt 1 von 1, klick «Fett»: «Fett» ist nicht da.\nBis hier ist noch nichts getan."
    sagen(d, "Mach das nochmal")
    assert d.claude.auftraege[-1] == "Mach das nochmal" and "«Fett» ist nicht da" in d.claude.erste and "«Mach den Text fett»" in d.claude.erste
    sagen(d, "Nochmal")
    assert len(folge.plaene) == 1  # nach dem Stocken nicht nochmals blind


@pytest.mark.parametrize("e", [Entscheid("fragen", "sendet", sendet="ja"), Entscheid("fragen", "vielleicht", sendet="vielleicht"), Entscheid("fragen", "löscht", warten=True)])
def test_was_sendet_oder_loescht_laeuft_nie_blind_auch_nicht_mit_einem_ja(bau, folge, monkeypatch, e):
    """Der Knopf hiess harmlos, der Pförtner aber fragt: Dann kommt beim Abspielen nicht einmal eine Karte, sondern Claude."""
    d = fett(bau)
    d.freigabe = d.werkzeuge.freigabe = at.Freigabe(True)
    d.freigabe.offen = False
    klicks, gefragt = len(d.haende.taten()), []

    def tut(w):
        with monkeypatch.context() as m:
            m.setattr(werkzeuge, "pruefe", lambda *a: e)
            with pytest.raises(werkzeuge.FalscheEingabe) as f:
                w._klick("left_click", 5, 5, "", {})
        gefragt.append(str(f.value))
    folge.tut, folge.sagt = tut, "HALT bei Schritt 1 von 1, klick «Fett»: Das schickt vielleicht etwas ab."
    sagen(d, "Mach das nochmal")
    assert "nie von selbst" in gefragt[0] and not d.freigabe.fragen and not d.freigabe.countdowns and len(d.haende.taten()) == klicks
    assert "schickt vielleicht etwas ab" in d.claude.erste and not d.werkzeuge.nochmal._blind


@pytest.mark.parametrize("warum", ["gesprochen", "anders", "anderes Programm", "ohne Namen im Modus immer", "umgestellt", "lange her"])
def test_wann_er_nicht_blind_spielt(bau, folge, warum):
    d = fett(bau, "Der Text ist jetzt fett, Seite 3 war es schon." if warum == "gesprochen" else "OK")
    if warum == "anderes Programm":
        d.haende.vorn = Lage("chrome.exe", "Lofi")
    if warum == "umgestellt":
        sagen(d, "Denk mehr nach")
    if warum == "lange her":
        wann = d.werkzeuge.nochmal.letzter.wann
        d.werkzeuge.nochmal.uhr = lambda: wann + nochmal.SPIELT_S + 1
    if warum == "ohne Namen im Modus immer":
        d.k["ohr"]["modus"] = "immer"
    sagen(d, "Dasselbe, aber kursiv" if warum == "anders" else "Mach das nochmal", taste=warum != "ohne Namen im Modus immer")
    assert not folge.plaene and len(d.claude.auftraege) == 2


def test_stopp_waehrend_des_abspielens(bau, folge):
    d = fett(bau)
    folge.tut = lambda w: (w.stopp.set(), w.halt())
    sagen(d, "Mach das nochmal")
    assert len(d.claude.auftraege) == 1 and d.werkzeuge.bild_nach_aktion and not d.werkzeuge.nochmal._blind


def test_sagt_er_waehrenddessen_etwas_hoert_es_claude(bau, folge):
    d = fett(bau)
    d.werkzeuge.zurufe = lambda: ["Der Nutzer sagt gerade: «Halt, nur den Titel»."] if folge.plaene and len(d.claude.auftraege) == 1 else []
    sagen(d, "Mach das nochmal")
    assert "nur den Titel" in d.claude.erste


def test_beim_vorausdenken_gibt_es_noch_keinen_satz():
    n = Nochmal(N(haende=at.Haende()))
    n.beginne("Such nach Bergen", True)
    n.ende(N(art="fertig", text="Da."))
    n.beginne("Nochmal", True)
    aus = []
    t = threading.Thread(target=lambda: aus.append(n.text()))
    t.start(), t.join()
    assert aus == [""] and "Such nach Bergen" in n.text()


def test_worte_eines_chats_und_eines_ablaufs_werden_nicht_zum_letzten_auftrag():
    n = Nochmal()
    n.fest(N(art="ablauf", teile=("machen", "Vorlesung ablegen", "")), "Mach den Ablauf Vorlesung ablegen")
    n.beginne("Sie führen jetzt den Ablauf aus: ...", False)
    n.ende(N(art="fertig", text="OK"))
    assert n.hoere("Mach das nochmal") == "Mach den Ablauf Vorlesung ablegen" and not n.wiederholt


# -- Befunde der Gegenprüfung vom 23.12. (Carbon 1, 7, 8) ---------------------------------------------------------------------------------
@pytest.mark.parametrize("taste", ["ctrl+a", "Delete", "BackSpace", "Return", "ctrl+Return", "ctrl+w", "alt+F4", "ctrl+x", "ctrl+z", "Escape", "Tab", "space", "ctrl+s", "alt+Tab", "alt+Left", "F5", "a", "ctrl+Tab BackSpace"])
def test_taste_die_etwas_aendern_abschicken_oder_schliessen_kann_nie_blind(taste):
    assert folge_aus("Mach das Feld leer", [tat("key", text=taste)]) is None


@pytest.mark.parametrize("taste", ["playpause", "volumeup", "medianext", "ctrl+Tab", "ctrl+shift+Tab", "Page_Down", "ctrl+Page_Up", "super+Left"])
def test_taste_die_nur_blaettert_oder_laut_stellt_geht_blind(taste):
    assert folge_aus("Lauter", [tat("key", text=taste)]) == [{"tu": "taste", "was": taste}]


def test_text_nur_in_ein_feld_das_beim_namen_gefunden_wird():
    text = lambda name, typ="edit": tat("type", name, typ, text="Erledigt")  # noqa: E731
    satz = "Schreib Erledigt rein"
    assert folge_aus(satz, [tat("key", text="ctrl+a"), text("Zelle")]) is None  # überschriebe beim nächsten Mal vielleicht den ganzen Vertrag
    assert folge_aus(satz, [text("Seite 1", "document")]) is None and folge_aus(satz, [text("")]) is None and folge_aus(satz, [text("Ein sehr langer Name …")]) is None
    assert folge_aus(satz, [text("Suche")]) == [{"tu": "tippe", "was": "Erledigt", "feld": "Suche"}]
    assert folge_aus(satz, [tat("left_click", "Suche", "edit"), text("Suche")]) == [{"tu": "tippe", "was": "Erledigt", "feld": "Suche"}]  # ein Klick zu viel wäre ein Doppelklick: Der markiert, und der Text ersetzte
    assert folge_aus(satz, [text("Suche"), text("Suche")]) is None and folge_aus(satz, [tat("left_click", "Betreff", "edit"), text("Suche")]) is None


@pytest.mark.parametrize("name, typ", [("Schliessen", "button"), ("Schlie\u00dfen", "button"), ("Close tab", "button"), ("Alle ersetzen", "button"), ("Ausschneiden", "button"), ("Abmelden", "menuitem"), ("Senden", "button"),
                                       ("Papierkorb leeren", "button"), ("Verwerfen", "button"), ("Rückgängig", "button"), ("Newsletter", "checkbox")])
def test_knopf_der_etwas_schliesst_ersetzt_oder_umschaltet_nie_blind(name, typ):
    assert folge_aus("Mach den Text fett", [tat("left_click", name, typ)]) is None


def test_zeigt_der_satz_auf_etwas_am_bildschirm_klickt_nur_claude():
    assert folge_aus("Klick das an", [KLICK]) is None and folge_aus("Markier es fett", [KLICK]) is None and folge_aus("Make it bold", [KLICK]) is None
    assert folge_aus("Mach das Wort fett", [KLICK]) is not None


@pytest.mark.parametrize("satz", ["Wiederhol das", "Nochmal bitte", "Nochmal"])
@pytest.mark.parametrize("auskunft", ["Was kannst du alles?", "Was hat das gekostet?", "Welches Modell nutzt du?"])
def test_nach_einer_auskunft_kommt_die_auskunft_nochmals_nie_der_auftrag_davor(bau, satz, auskunft):
    d = bau()
    d.haende.offen.append(N(prozess="word.exe", titel="Word", hwnd=9, klein=False))
    sagen(d, "Schliess Word", auskunft)
    gesagt = len(d.mund.gesagt)
    assert d.zu == [9] and gesagt
    sagen(d, "Danke", satz)
    assert d.zu == [9] and not d.claude.auftraege and d.mund.gesagt[-1] == d.mund.gesagt[gesagt - 1] and len(d.mund.gesagt) > gesagt
    sagen(d, satz)
    assert d.zu == [9] and len(d.mund.gesagt) > gesagt + 1
    sagen(d, "Mach das nochmal")  # das meint ausdrücklich etwas Getanes
    assert d.zu == [9, 9]


def test_auch_was_es_erst_spaeter_gibt_faellt_nie_auf_den_auftrag_davor_zurueck(monkeypatch):
    n = Nochmal()
    n.fest(N(art="schliessen", teile=("word",)), "Schliess Word")
    monkeypatch.setattr(nochmal, "verstehe", lambda satz, **kw: N(art={"Neue Auskunft": "gibt_es_noch_nicht", "Sag dem Chat Hallo": "chat", "Danke": "dank", "Nimm Opus": "modell"}.get(satz, "frei")))
    for satz, soll in (("Danke", "Schliess Word"), ("Nimm Opus", "Schliess Word"), ("Neue Auskunft", "Neue Auskunft"), ("Sag dem Chat Hallo", "Nochmal"), ("Etwas für einen Chat, der zuhört", "Nochmal")):
        n.hoere(satz)
        assert n.hoere("Nochmal") == soll, satz


def test_die_uhrzeit_ist_eine_auskunft_und_lauter_ein_handgriff():
    n = Nochmal()
    n.fest(N(art="oeffnen", teile=("word",)), "Öffne Word")
    n.hoere("Wie spät ist es?")
    n.fest(N(art="sofort", teile=("uhr",)), "Wie spät ist es?")
    assert n.hoere("Nochmal bitte") == "Wie spät ist es?" and n.hoere("Mach das nochmal") == "Öffne Word"
    n.hoere("Lauter")
    n.fest(N(art="sofort", teile=("laut", "lauter")), "Lauter")
    assert n.hoere("Nochmal") == n.hoere("Mach das nochmal") == "Lauter"


def test_auskunft_ganz_am_anfang(bau):
    d = sagen(bau(), "Was hat das gekostet?", "Wiederhol das")
    assert len(d.mund.gesagt) == 2 and not d.claude.auftraege


@pytest.mark.parametrize("satz", ["Nochmal einfach erklärt: Was macht diese Funktion?", "Nochmal für morgen: Trag um 9 Uhr Zahnarzt ein", "Nochmal für Lea eine Mail", "Mach nochmal für morgen einen Termin", "Nochmal mit Gefühl",
                                  "Das Gleiche für Lea: Schreib ihr, dass ich später komme", "Again for tomorrow: add the dentist"])
def test_neue_saetze_die_mit_nochmal_anfangen(satz):
    assert deute(satz) == ""


@pytest.mark.parametrize("satz", ["Nochmal, aber langsamer", "Mach das nochmal mit Edge", "Dasselbe für Lea", "Wie vorhin, aber ohne Ton"])
def test_abwandlungen_bleiben_abwandlungen(satz):
    assert deute(satz) == "anders"


@pytest.mark.parametrize("ja", ["Ja", "Ja, lösch sie", "Okay", "Mach", "Yes, go ahead"])
def test_ein_altes_ja_zaehlt_nie_mit(bau, ja):
    d = bau()
    d.claude.antworten = [antwort("Soll ich alle zwölf Backups löschen?"), at.antwort(at.ruf("key", True, text="ctrl+b")), antwort("Gelöscht.")]
    sagen(d, "Lösch die alten Backups", ja, "Mach das nochmal")
    assert "«Lösch die alten Backups»." in d.claude.erste and f"«{ja}»" not in d.claude.erste.split("meint der Nutzer")[1]
    assert "ohne nachzufragen" not in d.claude.erste and "Ja von damals gilt nicht" in d.claude.erste


def test_die_antwort_gehoert_auch_nach_einem_langen_auftrag_dazu():
    jetzt = [100.0]
    n = Nochmal(N(haende=at.Haende()), uhr=lambda: jetzt[0])
    n.beginne("Öffne mein Konto", True)
    n.ende(N(art="fertig", text="Welches?"))
    n.beginne("Das private", True)
    jetzt[0] += 600  # so lange arbeitete Claude daran
    n.fest(N(art="tafel", teile=("mass", 1)), "Tafel kleiner")
    n.ende(N(art="fertig", text="Offen."))
    assert n.letzter.saetze == ("Öffne mein Konto", "Das private")


def test_ein_fester_befehl_mitten_drin_verliert_keine_schritte(bau, folge):
    d = bau()
    d.haende.vorn = Lage("word.exe", "Bericht - Word")
    zwei = [klick_auf(d, "Fett"), klick_auf(d, "Kursiv", y=200)]
    d.claude.antworten = [at.antwort(zwei[0]), at.antwort(zwei[1]), antwort("OK")]
    runde, w = d.werkzeuge.runde, d.werkzeuge

    def mit_befehl(bloecke):
        e = runde(bloecke)
        if len(w.taten.im_auftrag()) == 1:
            w.taten.selbst("tafel", "Tafel kleiner")  # aus dem Faden des Hörers, während Claude überlegt
        return e
    w.runde = mit_befehl
    sagen(d, "Mach den Text fett und kursiv")
    w.runde = runde
    assert [t.ding for t in w.taten.im_auftrag() if t.name != "fest"] == ["Fett", "Kursiv"]  # "Was hast du gemacht?" findet sie auch
    sagen(d, "Mach das nochmal")
    assert [s["was"] for s in folge.plaene[0]] == ["Fett", "Kursiv"]


@pytest.mark.parametrize("wie", ["Notstopp", "Maus"])
def test_bricht_das_abspielen_ab_bleibt_der_auftrag_gemerkt(bau, folge, wie):
    d = fett(bau)
    vorher = d.werkzeuge.nochmal.letzter

    def tut(w):
        w._merke_getan("klick", {"was": "Fett", "art": "button"}, "OK: button 'Fett'")
        w.stopp.set() if wie == "Notstopp" else setattr(w.haende, "weg", True)
        w.halt()
    folge.tut = tut
    sagen(d, "Mach das nochmal")
    danach = d.werkzeuge.nochmal.letzter
    assert (danach.saetze, danach.nummer, danach.anzahl) == (vorher.saetze, vorher.nummer, vorher.anzahl) and not danach.ganz
    folge.tut = lambda w: None
    sagen(d, "Mach das nochmal")
    assert len(folge.plaene) == 1 and "1. left_click «Fett»" in d.claude.erste and "«Mach den Text fett»" in d.claude.erste  # halb getan: Jetzt sieht Claude hin


def test_ein_alter_fester_befehl_kommt_nicht_nach_stunden_wieder():
    jetzt = [0.0]
    n = Nochmal(uhr=lambda: jetzt[0])
    n.fest(N(art="schliessen", teile=("word",)), "Schliess Word")
    assert n.hoere("Nochmal") == "Schliess Word"
    jetzt[0] = 3 * 3600.0
    assert n.hoere("Nochmal") == "Nochmal"


def test_taten_aus_mehreren_faeden():
    t, fehler = Taten(), []
    t.liste = collections.deque(maxlen=2000)
    t.neuer_auftrag()

    def lauf(tue):
        try:
            for _ in range(300):
                tue()
        except Exception as e:  # "deque mutated during iteration"
            fehler.append(repr(e))

    def claude():
        t.ziel("button", "word.exe")
        t.merke("left_click", {"coordinate": [1, 1]}, "OK: button 'Fett'", "Mach es fett")
    faeden = [threading.Thread(target=lauf, args=(x,)) for x in (claude, lambda: (t.ziel("menuitem", "chrome.exe"), t.selbst("tafel", "Tafel kleiner")), t.im_auftrag, t.letzter_auftrag, t.eben)]
    for f in faeden:
        f.start()
    for f in faeden:
        f.join()
    von_claude = [x for x in t.liste if x.name != "fest"]
    assert not fehler and von_claude and {(x.typ, x.vorn, x.auftrag) for x in von_claude} == {("button", "word.exe", 1)}


def test_ein_ziel_das_nie_zur_handlung_wurde_klebt_nicht_an_der_naechsten():
    t = Taten()
    t.neuer_auftrag()
    t.ziel("button", "chrome.exe")  # danach nahm der Nutzer die Maus
    t.merke("schwarm", {"auftrag": "Preise vergleichen"}, "Funde", "Vergleich die Preise")
    assert (t.letzte().typ, t.letzte().vorn) == ("", "")


# -- mit den echten Folgen, sobald v9-plan dabei ist ----------------------------------------------------------------------------------------
@pytest.mark.skipif(not ECHT, reason="ohne Folgen")
def test_echt_abgespielt_und_echt_uebernommen(bau):
    from dirigent.uia import Element
    d = bau()
    d.haende.vorn = Lage("word.exe", "Bericht - Word")
    d.claude.antworten = [at.antwort(klick_auf(d, "Fett"), at.ruf("key", True, text="Page_Down")), antwort("OK")]
    x, y = d.werkzeuge.abbild.zum_schirm(100, 100)
    d.haende.el = [Element("button", "Fett", x, y)]
    sagen(d, "Mach den Titel fett und blättere weiter")
    davor = len(d.haende.taten())
    sagen(d, "Mach das nochmal", "Nochmal")
    assert [t[0] for t in d.haende.taten()[davor:]] == ["left_click", "taste"] * 2 and len(d.claude.auftraege) == 1
    d.haende.el = [Element("button", "Kursiv", x, y)]
    sagen(d, "Mach das nochmal")
    assert len(d.claude.auftraege) == 2 and "«Fett» ist nicht da" in d.claude.erste and len(d.haende.taten()) == davor + 4


@pytest.mark.skipif(not ECHT, reason="ohne Folgen")
@pytest.mark.parametrize("knopf, beginnt", [("Senden", False), ("Anmelden", True)])
def test_echt_was_der_pfoertner_anhaelt_macht_claude_und_die_karte_wartet(bau, knopf, beginnt):
    """«Senden» fängt gar nicht erst blind an. Bei «Anmelden» merkt es erst der Pförtner, und die Folge hält genau davor an."""
    from dirigent.uia import Element
    d = bau(opus=True)
    d.werkzeuge.streng, d.werkzeuge.mit_taste = lambda: False, lambda: True
    d.freigabe = d.werkzeuge.freigabe = at.Freigabe(True)
    d.freigabe.offen = False
    d.haende.vorn = Lage("word.exe", "Bericht - Word")
    klicks = [klick_auf(d, "Fett"), klick_auf(d, knopf, y=200)]
    d.haende.el = [Element("button", n, *d.werkzeuge.abbild.zum_schirm(100, y)) for n, y in (("Fett", 100), (knopf, 200))]
    d.claude.antworten = [at.antwort(*klicks), antwort("OK"), at.antwort(klicks[1]), antwort("OK")]
    sagen(d, f"Mach den Titel fett und klick auf {knopf}")
    geklickt = lambda: len([t for t in d.haende.taten() if t[0] == "left_click"])  # noqa: E731
    davor, gefragt = geklickt(), len(d.freigabe.fragen) + len(d.freigabe.countdowns)
    sagen(d, "Mach das nochmal")
    assert (f"HALT bei Schritt 2 von 2, klick «{knopf}»" in d.claude.erste) == beginnt == ("Schon erledigt, nicht wiederholen: 1 klick «Fett»" in d.claude.erste)
    assert geklickt() == davor + 1 + beginnt and len(d.freigabe.fragen) + len(d.freigabe.countdowns) == gefragt + 1
    assert knopf != "Senden" or len(d.freigabe.fragen) == 1
