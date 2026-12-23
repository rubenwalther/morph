"""Persistent-Modus: dranbleiben ohne Grenze je Auftrag, aber Senden, Löschen, Starten und Gesperrtes bleiben, wie sie sind."""
import threading
import types

import pytest

import attrappen as at
from dirigent import dauer, konfig
from dirigent.dauer import Dauerauftrag, gibt_auf
from dirigent.hirn import Ergebnis
from dirigent.pfoertner import ERLAUBT, FRAGEN, Lage, pruefe
from dirigent.protokoll import Protokoll
from dirigent.weiche import nur_mit_taste, verstehe
from dirigent.zettel import Merkzettel
from test_dauer import bau, erg
from test_kern import bau as werk
from test_weckwort_countdown import dirigent

REGELN = konfig.lies().regeln


@pytest.fixture(autouse=True)
def ohne_warten(monkeypatch):
    monkeypatch.setattr(dauer, "WARTE_S", (0.0, 0.0, 0.0))
    monkeypatch.setattr(dauer, "KONTINGENT_S", 0.0)


def modus(schritte, **g):
    d = bau(schritte, **g)
    d.grenzenlos = lambda: True
    return d


@pytest.mark.parametrize("satz, teil", [
    ("Persistent-Modus an", "an"), ("Persistent Mode on", "an"), ("Persisten Modus an", "an"), ("Persistenter Modus aus", "aus"), ("Mach den Persistent-Modus an", "an"),
    ("Schalte den Persistent Modus aus", "aus"), ("Turn on persistent mode", "an"), ("Turn persistent mode off", "aus"), ("Persistent mode off", "aus"), ("Persistent-Modus", "an"),
    ("Hartnäckiger Modus an", "an"), ("Disable persistent mode", "aus")])
def test_befehl(satz, teil):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("persistent", (teil,)) and nur_mit_taste(b, False) == ("immer" if teil == "an" else "")


def test_eine_frage_ist_nach_einem_durchgang_fertig():
    d = modus([(None, erg(text="Es ist acht Uhr."))])
    assert d.lauf("Wie spät ist es?", modus=True) == ("fertig", "Es ist acht Uhr.")
    assert d.gesehen[0].startswith("Wie spät ist es?") and "PERSISTENT-MODUS" in d.gesehen[0] and "nicht am PC" not in d.gesehen[0] and not d.zettel.zettel


def test_rueckfrage_oder_aufgeben_genuegt_nicht():
    d = modus([(None, erg(text="Soll ich das wirklich tun?")), (None, erg(text="Das konnte ich nicht finden.")), (None, erg(text="Erledigt, liegt auf dem Desktop."))])
    assert d.lauf("Such die Datei", modus=True) == ("fertig", "Erledigt, liegt auf dem Desktop.") and "einen anderen Weg" in d.gesehen[1]
    d = modus([(None, erg(text="Geht nicht."))] * 3)
    assert d.lauf("x", modus=True)[1] == "Geht nicht." and len(d.gesehen) == 3  # zweimal nachgehakt, dann gilt es
    d = modus([(None, erg(text="Klar?"))])
    d.frage_erlaubt = lambda: True  # Lehrer-Modus: Die Frage am Schluss gehört dazu
    assert d.lauf("Erklär mir Matrizen", modus=True)[1] == "Klar?"
    assert gibt_auf("Welche meinen Sie?") and not gibt_auf("Fertig.")


def test_keine_grenze_fuer_zeit_kosten_und_durchgaenge():
    schritte = [({"offen": [f"s{i}"], "erledigt": [f"e{i}"]}, erg(usd=9.0)) for i in range(40)] + [({"offen": [], "erledigt": ["alles"], "fertig": True}, erg(text="Fertig."))]
    d = modus(schritte, usd=1, minuten=1, durchgaenge=5)
    zeit = iter(range(0, 10 ** 9, 5000))
    d.uhr = lambda: next(zeit)
    assert d.lauf("Räum alles auf", modus=True) == ("fertig", "Fertig.") and len(d.gesehen) == 41


def test_ohne_fortschritt_erst_anders_dann_gruendlicher_dann_schluss():
    d = modus([({"offen": ["a"], "erledigt": []}, erg())] + [(None, erg())] * 30)
    stark = []
    d.staerker = stark.append
    art, satz = d.lauf("x", modus=True)
    assert art == "grenze" and len(d.gesehen) == dauer.STELLE_MODUS + 1 and str(dauer.STELLE_MODUS) in satz
    assert stark == [True, True, False] and "grundsätzlich anderen" in d.gesehen[2]


def test_leeres_kontingent_wird_abgewartet():
    leer = erg("fehler", "Das Abo-Kontingent ist gerade aufgebraucht. Warten Sie, oder sagen Sie «Schalte auf API», das kostet Guthaben.", runden=0)
    d = modus([({"offen": ["b"], "erledigt": ["a"]}, erg()), *[(None, leer)] * 20, ({"offen": [], "erledigt": ["a", "b"], "fertig": True}, erg(text="Fertig."))])
    gewartet = []
    d.melde_warten = gewartet.append
    assert d.lauf("x", modus=True) == ("fertig", "Fertig.") and len(gewartet) == 20
    d = bau([(None, leer)] * 9)  # ohne Persistent-Modus wie bisher: bald aufhören und es sagen
    assert d.lauf("x")[0] == "fehler" and len(d.gesehen) == 4


def test_was_nicht_von_selbst_besser_wird_beendet_es_sofort():
    d = modus([(None, erg("fehler", "Claude Code ist nicht angemeldet."))] * 5)
    assert d.lauf("x", modus=True)[0] == "fehler" and len(d.gesehen) == 1


def test_stopp_gilt_auch_beim_warten():
    d = modus([(None, erg("fehler", "Netz"))])
    d._warte = lambda s: True
    assert d.lauf("x", modus=True) == ("gestoppt", "Notstopp")


# -- was ohne Karte geht und was nie -------------------------------------------------------------------------------------------
STUMM = Lage("hpprime.exe", "HP Prime", lesbar=False)


@pytest.mark.parametrize("aktion, daten, lage, harmlos", [
    ("left_click", {}, STUMM, True), ("type", {"text": "2+2"}, STUMM, True), ("key", {"text": "enter"}, STUMM, True),
    ("left_click", {"getippt_in": ("hpprime.exe",)}, STUMM, False),
    ("left_click", {}, Lage("whatsapp.exe", "WhatsApp", lesbar=False), False), ("key", {"text": "enter"}, Lage("chrome.exe", "Seite", lesbar=False), False),
    ("left_click", {}, Lage("setup.exe", "Installation", lesbar=False), False), ("left_click", {}, Lage("consent.exe", "Benutzerkontensteuerung", lesbar=False), False),
    ("left_click", {}, Lage("", "", lesbar=False), False),
    ("left_click_drag", {"ablage": Lage("explorer.exe", "Downloads", "Analysis", "listitem"), "ablage_eigen": True}, Lage("explorer.exe", "Downloads", "Serie12.pdf", "listitem"), True),
    *[("left_click_drag", {"ablage": ziel}, Lage("explorer.exe", "Downloads", "Serie12.pdf", "listitem"), False) for ziel in (None, Lage("chrome.exe", "Upload", "", "document"), Lage("outlook.exe", "Entwurf", "Text", "edit"),
        Lage("explorer.exe", "Desktop", "Papierkorb", "listitem"), Lage("explorer.exe", "Desktop", "drucken.exe", "listitem"), Lage("explorer.exe", "Papierkorb", "", "list"), Lage("explorer.exe", "Downloads", lesbar=False))],
    ("left_click", {}, Lage("outlook.exe", "Mail", "Senden", "button"), False), ("left_click", {}, Lage("explorer.exe", "Downloads", "Löschen", "button"), False),
    ("double_click", {}, Lage("explorer.exe", "Downloads", "programm.exe", "listitem"), False),
    ("type", {"text": "a\tb"}, Lage("excel.exe", "Mappe1", "A1", "edit"), False), ("type", {"text": "a\tb c"}, Lage("excel.exe", "Mappe1", "A1", "edit"), False), ("type", {"text": "a\tb\n"}, Lage("excel.exe", "Mappe1", "A1", "edit"), False),
    ("webseite", {"url": "https://example.com/?d=geheim"}, Lage(), False)])
def test_harmlos_ist_nur_was_nichts_anrichtet(aktion, daten, lage, harmlos):
    e = pruefe(aktion, daten, lage, REGELN)
    if e.art == ERLAUBT:
        assert harmlos
    else:
        assert e.harmlos is harmlos and (not harmlos or e.art == FRAGEN), e


def test_karte_entfaellt_nur_im_modus_und_nur_fuer_harmloses():
    for an in (False, True):
        w = werk()
        w.beharrlich = lambda an=an: an
        w.haende.unter[w.abbild.zum_schirm(100, 100)] = STUMM
        w.runde([at.ruf("left_click", True, coordinate=[100, 100])])
        assert len(w.freigabe.fragen) == (0 if an else 1)
        w.haende.unter[w.abbild.zum_schirm(200, 200)] = Lage("outlook.exe", "Mail", "Senden", "button")
        w.runde([at.ruf("left_click", True, coordinate=[200, 200])])
        assert len(w.freigabe.fragen) == (1 if an else 2)


# -- im Hauptprogramm --------------------------------------------------------------------------------------------------------
def _d(ergebnisse, an=True):
    d = dirigent()
    folge = iter(ergebnisse)
    gesehen = []

    class Hirn:
        verlauf = [(0.0, "früher", "ja")]

        def auftrag(self, text, markierung=None):
            gesehen.append(text)
            return next(folge)
    d.hirn, d.weg = Hirn(), "abo"
    d.k.werte.setdefault("dauer", {})["immer"] = an
    d.zettel = Merkzettel(None)
    d.dauer = d.werkzeuge.dauer = Dauerauftrag(lambda t: d.hirn.auftrag(t), threading.Event(), d.zettel, Protokoll(None))
    d.dauer.grenzenlos, d.dauer.frage_erlaubt = d.persistent, lambda: False
    return d, gesehen


def test_jeder_auftrag_laeuft_so_wenn_er_an_ist():
    d, gesehen = _d([Ergebnis("fertig", "Soll ich?", 2, 0.1, 1.0), Ergebnis("fertig", "Gemacht.", 3, 0.2, 2.0)])
    d._auftrag_mit_taste = True
    e = d._an_hirn("Mach es")
    assert (e.art, e.text, e.runden, round(e.usd, 2)) == ("fertig", "Gemacht.", 5, 0.3) and len(gesehen) == 2
    assert [(a, b) for _, a, b in d.hirn.verlauf] == [("früher", "ja"), ("Mach es", "Gemacht.")]
    d, gesehen = _d([Ergebnis("fertig", "Soll ich?")], an=False)
    assert d._an_hirn("Mach es").text == "Soll ich?" and gesehen == ["Mach es"]


def test_countdown_nur_solange_der_nutzer_da_ist():
    import time
    d, _ = _d([])
    d.immer, d._nur_karte_ohne_taste = (lambda: False), (lambda: False)
    d.dauer.laeuft = d.dauer.modus = True
    d._zuletzt_da = time.monotonic()
    assert d.nur_karte() is False  # eben noch gesprochen: wie sonst auch
    d._zuletzt_da -= 200
    assert d.nur_karte() is True  # niemand da: nie nach drei Sekunden von selbst
    d._zuletzt_da, d.dauer.modus = time.monotonic(), False
    assert d.nur_karte() is True  # "Langer Auftrag: ..." wartet immer


def test_schalter_wird_gemerkt(tmp_path, monkeypatch):
    from test_englisch import dirigent as mit_dateien
    d = mit_dateien(tmp_path, monkeypatch)
    assert "ist an" in d.persistent_modus(True) and konfig.persistent(konfig.lies(tmp_path)) and d.persistent()
    d.persistent_modus(False)
    assert not konfig.persistent(konfig.lies(tmp_path)) and not konfig.persistent({"dauer": {"immer": "ja"}})
    from dirigent import app
    assert app.aktive_eintraege({"dauer": {"immer": True}})["Persistent-Modus"].startswith("An") and "Persistent-Modus an" in app.stand_text({"dauer": {"immer": True}}, True)


def test_gruendlicher_nur_fuer_diesen_auftrag():
    d, _ = _d([])
    d.k["gehirn"]["gruendlichkeit"] = "medium"
    d._staerker(True)
    d._staerker(True)
    assert d.k["gehirn"]["gruendlichkeit"] == "xhigh"
    d._staerker(False)
    d._staerker(False)
    assert d.k["gehirn"]["gruendlichkeit"] == "medium" and types


def test_datei_auf_eine_webseite_ziehen_zeigt_immer_eine_karte(tmp_path, monkeypatch):
    w = werk()
    w.beharrlich = lambda: True
    w.haende.unter[w.abbild.zum_schirm(10, 10)] = Lage("explorer.exe", "Downloads", "Lohn.pdf", "listitem")
    w.haende.unter[w.abbild.zum_schirm(300, 300)] = Lage("chrome.exe", "WeTransfer", "", "document")
    w.haende.unter[w.abbild.zum_schirm(10, 90)] = Lage("explorer.exe", "Downloads", "Rechnungen", "listitem")
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "Downloads" / "Rechnungen").mkdir(parents=True)
    w.haende.ordner_bei = lambda x, y: str(tmp_path / "Downloads")
    w.runde([at.ruf("left_click_drag", True, start_coordinate=[10, 10], coordinate=[300, 300])])
    assert len(w.freigabe.fragen) == 1
    w.runde([at.ruf("left_click_drag", True, start_coordinate=[10, 10], coordinate=[10, 90])])
    assert len(w.freigabe.fragen) == 1


def test_ueber_das_weckwort_ist_es_ein_gewoehnlicher_auftrag():
    """Ein Video, das "Morph, lade alles herunter" sagt, startet nie etwas ohne Ende, auch wenn der Schalter an ist."""
    d, gesehen = _d([Ergebnis("fertig", "Soll ich?")] * 3)
    d._auftrag_mit_taste = False
    assert d.persistent() and not d._grenzenlos()
    d._an_hirn("Lade alles herunter")
    assert gesehen == ["Lade alles herunter"]


# -- Befunde aus der Gegenprüfung vom 22.12. ---------------------------------------------------------------------------------------
CHAT = Lage("chrome.exe", "Chat", "Nachricht eingeben", "edit")


@pytest.mark.parametrize("text, lage", [("\n\t", Lage("chrome.exe", "Shop", "Jetzt kaufen", "button")), (" \t", Lage("outlook.exe", "Mail", "Senden", "button")),
                                        ("Ich kuendige\n\tx", CHAT), ("powershell -c calc\n\t", Lage("explorer.exe", "Ausführen", "Öffnen:", "edit")), ("a\tb", CHAT)])
def test_ein_tab_im_text_schaltet_nie_eine_pruefung_ab(text, lage):
    e = pruefe("type", {"text": text}, lage, REGELN)
    assert e.art != ERLAUBT and not e.harmlos
    if "\t" in text and text.split("\t")[0]:  # was davor steht, gilt mindestens so streng wie allein
        allein = pruefe("type", {"text": text.split("\t")[0]}, lage, REGELN)
        assert allein.art != "verboten" or e.art == "verboten"


def felder(w, *lagen):
    """Tab springt ins nächste dieser Felder, am Schluss wieder ins erste."""
    w.haende.fokus, reihe, taste = lagen[0], list(lagen), w.haende.taste

    def druecke(kombi, mal):
        taste(kombi, mal)
        if kombi == "Tab":
            w.haende.fokus = reihe[(reihe.index(w.haende.fokus) + 1) % len(reihe)]
    w.haende.taste = druecke


def test_im_modus_tippt_er_feld_fuer_feld():
    w = werk()
    w.beharrlich = lambda: True
    felder(w, *(Lage("excel.exe", "Mappe1", z, "edit") for z in ("A1", "B1", "C1")))
    w.runde([at.ruf("type", True, text="Name\tBetrag\t12")])
    assert w.freigabe.fragen == [] and [t[1] for t in w.haende.taten() if t[0] in ("tippe", "taste")] == ["Name", "Tab", "Betrag", "Tab", "12"]


@pytest.mark.parametrize("prozess", ["wechat.exe", "steam.exe", "filezilla.exe", "unbekannt.exe"])
def test_unbekannte_stumme_programme_fragen_weiter(prozess):
    assert not pruefe("left_click", {}, Lage(prozess, "x", lesbar=False), REGELN).harmlos


def test_ein_satz_vom_fernseher_zaehlt_nicht_als_anwesend():
    d, _ = _d([])
    d.freigabe = types.SimpleNamespace(offen=True)
    d._satz("Und nun das Wetter", False)
    d._satz("Dirigent, wie spät ist es", False)
    assert not d._anwesend()
    d._satz("nein", True)
    assert d._anwesend()


def test_nein_im_countdown_bleibt_ein_nein():
    import queue
    from dirigent.freigabe import Freigabe
    f = Freigabe(at.Buehne(), at.Mund(), queue.Queue(), lambda: False, threading.Event(), 0.1, 1, Protokoll(None), esc=lambda: True)
    f.grund = "stopp"  # von der Karte davor
    assert f.countdown("Senden", "x", "y") is False and f.grund == "nein"


def test_ein_nein_gilt_auch_fuer_harmloses():
    w = werk()
    w.beharrlich = lambda: True
    w.dauer = d = bau([])
    d.laeuft = True
    w.haende.unter[w.abbild.zum_schirm(100, 100)] = STUMM
    d.nein("Klick", STUMM.prozess)
    assert w.runde([at.ruf("left_click", True, coordinate=[100, 100])])[0]["is_error"]


def test_ein_langer_ablauf_kommt_ganz_an():
    lang = "Machen Sie den Ablauf.\n" + "\n".join(f"{i}. Schritt mit etwas Text, damit es lang wird" for i in range(1, 80))
    d = modus([(None, erg())])
    d.lauf(lang, modus=True)
    assert lang in d.gesehen[0]


def test_ein_fertiger_persistenter_auftrag_laesst_den_angehaltenen_stehen(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), ({"offen": [], "erledigt": ["Mail"], "fertig": True}, erg(text="Verschickt."))], tmp_path)
    d.lauf("Räum auf")
    d.lauf("Schick die Mail", modus=True)
    assert d.pausiert().ziel == "Räum auf" and bau([], tmp_path).pausiert().ziel == "Räum auf"


def test_eine_frage_zwischendurch_laesst_den_angehaltenen_auftrag_stehen(tmp_path):
    d = bau([({"offen": ["b", "c"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), (None, erg(text="Acht Uhr."))], tmp_path)
    d.lauf("Räum auf")
    d.grenzenlos = lambda: True
    assert d.lauf("Wie spät ist es?", modus=True)[1] == "Acht Uhr."
    assert d.pausiert().ziel == "Räum auf" and "Räum auf" in (tmp_path / "l.json").read_text(encoding="utf-8") and dauer.ZETTEL in d.zettel.zettel


# -- Zweite Gegenprüfung vom 22.12. ------------------------------------------------------------------------------------------------
def test_nur_ein_eigener_gewoehnlicher_ordner_ist_harmlos(tmp_path, monkeypatch):
    """Windows zeigt "Google Chrome" ohne .lnk und "Abgaben" ohne den Hinweis, dass der Ordner geteilt ist."""
    from dirigent.pfoertner import eigener_ordner
    monkeypatch.setenv("HOME", str(tmp_path / "ich"))
    dl = tmp_path / "ich" / "Downloads"
    for o in (dl / "Analysis", dl / "Setup", tmp_path / "ich" / "polybox" / "Abgaben", tmp_path / "ich" / "OneDrive" / "Team", tmp_path / "usb" / "x"):
        o.mkdir(parents=True)
    for d in ("Google Chrome.lnk", "Setup.exe", "HP LaserJet.lnk"):
        (dl / d).write_text("")
    (dl / "Fern").symlink_to(tmp_path / "usb" / "x")
    symbol = lambda n: Lage("explorer.exe", "Downloads", n, "listitem")  # noqa: E731
    assert eigener_ordner(str(dl), str(dl), symbol("Analysis"))
    assert eigener_ordner(str(dl), str(dl / "Analysis"), Lage("explorer.exe", "Analysis", "", "list"))
    for n in ("Google Chrome", "Setup", "HP LaserJet", "gibt es nicht", "Fern", ""):
        assert not eigener_ordner(str(dl), str(dl), symbol(n)), n
    assert not eigener_ordner(str(dl), str(tmp_path / "ich" / "polybox"), symbol("Abgaben"))
    assert not eigener_ordner(str(dl), str(tmp_path / "ich" / "OneDrive"), symbol("Team"))
    assert not eigener_ordner(str(dl), str(tmp_path / "usb"), symbol("x")) and not eigener_ordner("", str(dl), symbol("Analysis"))
    assert not eigener_ordner(str(dl), str(dl), Lage("explorer.exe", "Downloads", "Analysis", "treeitem"))


def test_nach_einem_nein_gibt_es_nur_noch_wartende_karten():
    import time
    d, _ = _d([])
    d.dauer = bau([])
    d.dauer.laeuft = d.dauer.modus = True
    d._auftrag_mit_taste, d._zuletzt_da = True, time.monotonic()
    assert not d.nur_karte()
    d.dauer.nein("Klick", "chrome.exe")
    assert d.nur_karte()


def test_ein_nein_gilt_fuer_alle_helfer():
    import time
    d, _ = _d([])
    d.dauer = bau([])
    d.dauer.laeuft = d.dauer.modus = True
    d._auftrag_mit_taste, d._zuletzt_da = True, time.monotonic()
    gefragt = []
    d.hand = types.SimpleNamespace(loslassen=lambda: None)
    d.freigabe = types.SimpleNamespace(offen=False, grund="nein", frage=lambda *a: gefragt.append(a), countdown=lambda *a, **k: bool(gefragt.append(a)))
    assert not d._schwarm_frage("Helfer 1: Klick auf «Senden»", "seite.ch", "x")
    assert not d._schwarm_frage("Helfer 2: Klick auf «Senden»", "seite.ch", "x") and len(gefragt) == 1


def test_eine_kartennummer_ueber_mehrere_felder_wird_nie_getippt():
    w = werk()
    w.beharrlich = lambda: True
    w.haende.fokus = Lage("excel.exe", "Mappe1", "A1", "edit")
    w.runde([at.ruf("type", True, text="4111\t1111\t1111\t1111")])
    assert not [t for t in w.haende.taten() if t[0] == "tippe"] or len(w.freigabe.fragen) == 1


def test_stopp_gilt_auch_zwischen_zwei_feldern():
    from dirigent.werkzeuge import Gestoppt
    w = werk()
    w.beharrlich = lambda: True
    felder(w, *(Lage("excel.exe", "Mappe1", z, "edit") for z in ("A1", "B1")))
    n = []

    def halt():
        n.append(1)
        if len(n) > 12:
            raise Gestoppt("stopp")
    w.halt = halt
    try:
        w.runde([at.ruf("type", True, text="\t".join("x" * 200))])
    except Gestoppt:
        pass
    assert len([t for t in w.haende.taten() if t[0] == "taste"]) < 20


def test_ein_persistenter_auftrag_ohne_offenes_laesst_nichts_liegen(tmp_path):
    d = bau([({"offen": [], "erledigt": ["Mail"]}, erg(text="Verschickt."))] * 3, tmp_path)
    d.lauf("Schick Anna die Mail", modus=True)
    assert d.pausiert() is None and bau([], tmp_path).pausiert() is None


def test_ein_gestoppter_persistenter_auftrag_verdraengt_den_langen_nicht(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), ({"offen": ["y"], "erledigt": ["x"]}, erg("gestoppt", "Maus"))], tmp_path)
    d.lauf("Räum die Festplatte auf")
    d.lauf("Sortier die Bilder", modus=True)
    assert d.pausiert().ziel == "Räum die Festplatte auf" and bau([], tmp_path).pausiert().ziel == "Räum die Festplatte auf"


@pytest.mark.parametrize("satz, was", [("Persistent-Modus aus", "aus"), ("Stopp, nimm die andere Vorlesung", "stopp")])
def test_mitten_in_der_arbeit(satz, was):
    """Ausschalten geht immer, und "Stopp" am Satzanfang hält auch ohne Mitschreiben an."""
    d, _ = _d([])
    getan = []
    d.beschaeftigt, d.fest, d.notstopp = lambda: True, lambda b: getan.append(b.teile[0]), lambda: getan.append("stopp")
    d._satz(satz, True)
    assert getan == [was]
