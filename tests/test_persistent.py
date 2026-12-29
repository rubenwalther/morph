"""Persistent-Modus: dranbleiben ohne Grenze je Auftrag, aber Senden, Löschen, Starten und Gesperrtes bleiben, wie sie sind."""
import threading
import types

import pytest

import attrappen as at
from morph.tasks import long_task
from morph.common import configuration
from morph.tasks.long_task import LongTask, gives_up
from morph.brain.api_brain import TaskResult
from morph.safety.gatekeeper import ALLOWED, ASK, Target, check
from morph.common.event_log import EventLog
from morph.language.understanding import only_with_key, understand
from morph.overlay.sticky_notes import StickyNotes
from test_dauer import bau, erg
from test_kern import bau as werk
from test_weckwort_countdown import dirigent
from platform_support import link_folder, set_home

REGELN = configuration.read().rules


@pytest.fixture(autouse=True)
def ohne_warten(monkeypatch):
    monkeypatch.setattr(long_task, "RETRY_WAITS_S", (0.0, 0.0, 0.0))
    monkeypatch.setattr(long_task, "QUOTA_WAIT_S", 0.0)


def modus(schritte, **g):
    d = bau(schritte, **g)
    d.without_limits = lambda: True
    return d


@pytest.mark.parametrize("satz, teil", [
    ("Persistent-Modus an", "an"), ("Persistent Mode on", "an"), ("Persisten Modus an", "an"), ("Persistenter Modus aus", "aus"), ("Mach den Persistent-Modus an", "an"),
    ("Schalte den Persistent Modus aus", "aus"), ("Turn on persistent mode", "an"), ("Turn persistent mode off", "aus"), ("Persistent mode off", "aus"), ("Persistent-Modus", "an"),
    ("Hartnäckiger Modus an", "an"), ("Disable persistent mode", "aus")])
def test_befehl(satz, teil):
    b = understand(satz)
    assert (b.kind, b.parts) == ("persistent", (teil,)) and only_with_key(b, False) == ("immer" if teil == "an" else "")


def test_eine_frage_ist_nach_einem_durchgang_fertig():
    d = modus([(None, erg(text="Es ist acht Uhr."))])
    assert d.run("Wie spät ist es?", persistent=True) == ("fertig", "Es ist acht Uhr.")
    assert d.seen[0].startswith("Wie spät ist es?") and "PERSISTENT-MODUS" in d.seen[0] and "nicht am PC" not in d.seen[0] and not d.notes.by_name


def test_rueckfrage_oder_aufgeben_genuegt_nicht():
    d = modus([(None, erg(text="Soll ich das wirklich tun?")), (None, erg(text="Das konnte ich nicht finden.")), (None, erg(text="Erledigt, liegt auf dem Desktop."))])
    assert d.run("Such die Datei", persistent=True) == ("fertig", "Erledigt, liegt auf dem Desktop.") and "einen anderen Weg" in d.seen[1]
    d = modus([(None, erg(text="Geht nicht."))] * 3)
    assert d.run("x", persistent=True)[1] == "Geht nicht." and len(d.seen) == 3  # zweimal nachgehakt, dann gilt es
    d = modus([(None, erg(text="Klar?"))])
    d.may_ask_back = lambda: True  # Lehrer-Modus: Die Frage am Schluss gehört dazu
    assert d.run("Erklär mir Matrizen", persistent=True)[1] == "Klar?"
    assert gives_up("Welche meinen Sie?") and not gives_up("Fertig.")


def test_keine_grenze_fuer_zeit_kosten_und_durchgaenge():
    schritte = [({"offen": [f"s{i}"], "erledigt": [f"e{i}"]}, erg(usd=9.0)) for i in range(40)] + [({"offen": [], "erledigt": ["alles"], "fertig": True}, erg(text="Fertig."))]
    d = modus(schritte, usd=1, minuten=1, durchgaenge=5)
    zeit = iter(range(0, 10 ** 9, 5000))
    d.clock = lambda: next(zeit)
    assert d.run("Räum alles auf", persistent=True) == ("fertig", "Fertig.") and len(d.seen) == 41


def test_ohne_fortschritt_erst_anders_dann_gruendlicher_dann_schluss():
    d = modus([({"offen": ["a"], "erledigt": []}, erg())] + [(None, erg())] * 30)
    stark = []
    d.think_harder = stark.append
    art, satz = d.run("x", persistent=True)
    assert art == "grenze" and len(d.seen) == long_task.STUCK_ROUNDS_PERSISTENT + 1 and str(long_task.STUCK_ROUNDS_PERSISTENT) in satz
    assert stark == [True, True, False] and "grundsätzlich anderen" in d.seen[2]


def test_leeres_kontingent_wird_abgewartet():
    leer = erg("fehler", "Das Abo-Kontingent ist gerade aufgebraucht. Warten Sie, oder sagen Sie «Schalte auf API», das kostet Guthaben.", runden=0)
    d = modus([({"offen": ["b"], "erledigt": ["a"]}, erg()), *[(None, leer)] * 20, ({"offen": [], "erledigt": ["a", "b"], "fertig": True}, erg(text="Fertig."))])
    gewartet = []
    d.report_waiting = gewartet.append
    assert d.run("x", persistent=True) == ("fertig", "Fertig.") and len(gewartet) == 20
    d = bau([(None, leer)] * 9)  # ohne Persistent-Modus wie bisher: bald aufhören und es sagen
    assert d.run("x")[0] == "fehler" and len(d.seen) == 4


def test_was_nicht_von_selbst_besser_wird_beendet_es_sofort():
    d = modus([(None, erg("fehler", "Claude Code ist nicht angemeldet."))] * 5)
    assert d.run("x", persistent=True)[0] == "fehler" and len(d.seen) == 1


def test_stopp_gilt_auch_beim_warten():
    d = modus([(None, erg("fehler", "Netz"))])
    d._wait = lambda seconds: True
    assert d.run("x", persistent=True) == ("gestoppt", "Notstopp")


# -- was ohne Karte geht und was nie -------------------------------------------------------------------------------------------
STUMM = Target("hpprime.exe", "HP Prime", readable=False)


@pytest.mark.parametrize("aktion, daten, lage, harmlos", [
    ("left_click", {}, STUMM, True), ("type", {"text": "2+2"}, STUMM, True), ("key", {"text": "enter"}, STUMM, True),
    ("left_click", {"getippt_in": ("hpprime.exe",)}, STUMM, False),
    ("left_click", {}, Target("whatsapp.exe", "WhatsApp", readable=False), False), ("key", {"text": "enter"}, Target("chrome.exe", "Seite", readable=False), False),
    ("left_click", {}, Target("setup.exe", "Installation", readable=False), False), ("left_click", {}, Target("consent.exe", "Benutzerkontensteuerung", readable=False), False),
    ("left_click", {}, Target("", "", readable=False), False),
    ("left_click_drag", {"ablage": Target("explorer.exe", "Downloads", "Analysis", "listitem"), "ablage_eigen": True}, Target("explorer.exe", "Downloads", "Serie12.pdf", "listitem"), True),
    *[("left_click_drag", {"ablage": ziel}, Target("explorer.exe", "Downloads", "Serie12.pdf", "listitem"), False) for ziel in (None, Target("chrome.exe", "Upload", "", "document"), Target("outlook.exe", "Entwurf", "Text", "edit"),
        Target("explorer.exe", "Desktop", "Papierkorb", "listitem"), Target("explorer.exe", "Desktop", "drucken.exe", "listitem"), Target("explorer.exe", "Papierkorb", "", "list"), Target("explorer.exe", "Downloads", readable=False))],
    ("left_click", {}, Target("outlook.exe", "Mail", "Senden", "button"), False), ("left_click", {}, Target("explorer.exe", "Downloads", "Löschen", "button"), False),
    ("double_click", {}, Target("explorer.exe", "Downloads", "programm.exe", "listitem"), False),
    ("type", {"text": "a\tb"}, Target("excel.exe", "Mappe1", "A1", "edit"), False), ("type", {"text": "a\tb c"}, Target("excel.exe", "Mappe1", "A1", "edit"), False), ("type", {"text": "a\tb\n"}, Target("excel.exe", "Mappe1", "A1", "edit"), False),
    ("webseite", {"url": "https://example.com/?d=geheim"}, Target(), False)])
def test_harmlos_ist_nur_was_nichts_anrichtet(aktion, daten, lage, harmlos):
    e = check(aktion, daten, lage, REGELN)
    if e.kind == ALLOWED:
        assert harmlos
    else:
        assert e.harmless is harmlos and (not harmlos or e.kind == ASK), e


def test_karte_entfaellt_nur_im_modus_und_nur_fuer_harmloses():
    for an in (False, True):
        w = werk()
        w.brain.is_persistent = lambda an=an: an
        w.hands.unter[w.view.to_screen(100, 100)] = STUMM
        w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])
        assert len(w.approval_card.fragen) == (0 if an else 1)
        w.hands.unter[w.view.to_screen(200, 200)] = Target("outlook.exe", "Mail", "Senden", "button")
        w.run_round([at.ruf("left_click", True, coordinate=[200, 200])])
        assert len(w.approval_card.fragen) == (1 if an else 2)


# -- im Hauptprogramm --------------------------------------------------------------------------------------------------------
def _d(ergebnisse, an=True):
    d = dirigent()
    folge = iter(ergebnisse)
    gesehen = []

    class Hirn:
        history = [(0.0, "früher", "ja")]

        def run_task(self, text, marking=None):
            gesehen.append(text)
            return next(folge)
    d.brain, d.way = Hirn(), "abo"
    d.config.values.setdefault("dauer", {})["immer"] = an
    d.notes = StickyNotes(None)
    d.long_task = d.tools.features.long_task = LongTask(lambda t: d.brain.run_task(t), threading.Event(), d.notes, EventLog(None))
    d.long_task.without_limits, d.long_task.may_ask_back = d.is_persistent, lambda: False
    return d, gesehen


def test_jeder_auftrag_laeuft_so_wenn_er_an_ist():
    d, gesehen = _d([TaskResult("fertig", "Soll ich?", 2, 0.1, 1.0), TaskResult("fertig", "Gemacht.", 3, 0.2, 2.0)])
    d._task_with_key = True
    e = d._to_brain("Mach es")
    assert (e.kind, e.text, e.rounds, round(e.usd, 2)) == ("fertig", "Gemacht.", 5, 0.3) and len(gesehen) == 2
    assert [(a, b) for _, a, b in d.brain.history] == [("früher", "ja"), ("Mach es", "Gemacht.")]
    d, gesehen = _d([TaskResult("fertig", "Soll ich?")], an=False)
    assert d._to_brain("Mach es").text == "Soll ich?" and gesehen == ["Mach es"]


def test_countdown_nur_solange_der_nutzer_da_ist():
    import time
    d, _ = _d([])
    d.always_listens, d._only_card_without_key = (lambda: False), (lambda: False)
    d.long_task.is_running = d.long_task.is_persistent = True
    d._last_seen = time.monotonic()
    assert d.only_card() is False  # eben noch gesprochen: wie sonst auch
    d._last_seen -= 200
    assert d.only_card() is True  # niemand da: nie nach drei Sekunden von selbst
    d._last_seen, d.long_task.is_persistent = time.monotonic(), False
    assert d.only_card() is True  # "Langer Auftrag: ..." wartet immer


def test_schalter_wird_gemerkt(tmp_path, monkeypatch):
    from test_englisch import dirigent as mit_dateien
    d = mit_dateien(tmp_path, monkeypatch)
    assert "ist an" in d.persistent_mode(True) and configuration.is_persistent(configuration.read(tmp_path)) and d.is_persistent()
    d.persistent_mode(False)
    assert not configuration.is_persistent(configuration.read(tmp_path)) and not configuration.is_persistent({"dauer": {"immer": "ja"}})
    from morph.app import app
    assert app.checked_entries({"dauer": {"immer": True}})["Persistent-Modus"].startswith("An") and "Persistent-Modus an" in app.status_text({"dauer": {"immer": True}}, True)


def test_gruendlicher_nur_fuer_diesen_auftrag():
    d, _ = _d([])
    d.config["gehirn"]["gruendlichkeit"] = "medium"
    d._think_harder(True)
    d._think_harder(True)
    assert d.config["gehirn"]["gruendlichkeit"] == "xhigh"
    d._think_harder(False)
    d._think_harder(False)
    assert d.config["gehirn"]["gruendlichkeit"] == "medium" and types


def test_datei_auf_eine_webseite_ziehen_zeigt_immer_eine_karte(tmp_path, monkeypatch):
    w = werk()
    w.brain.is_persistent = lambda: True
    w.hands.unter[w.view.to_screen(10, 10)] = Target("explorer.exe", "Downloads", "Lohn.pdf", "listitem")
    w.hands.unter[w.view.to_screen(300, 300)] = Target("chrome.exe", "WeTransfer", "", "document")
    w.hands.unter[w.view.to_screen(10, 90)] = Target("explorer.exe", "Downloads", "Rechnungen", "listitem")
    set_home(monkeypatch, tmp_path)
    (tmp_path / "Downloads" / "Rechnungen").mkdir(parents=True)
    w.hands.folder_at = lambda x, y: str(tmp_path / "Downloads")
    w.run_round([at.ruf("left_click_drag", True, start_coordinate=[10, 10], coordinate=[300, 300])])
    assert len(w.approval_card.fragen) == 1
    w.run_round([at.ruf("left_click_drag", True, start_coordinate=[10, 10], coordinate=[10, 90])])
    assert len(w.approval_card.fragen) == 1


def test_ueber_das_weckwort_ist_es_ein_gewoehnlicher_auftrag():
    """Ein Video, das "Morph, lade alles herunter" sagt, startet nie etwas ohne Ende, auch wenn der Schalter an ist."""
    d, gesehen = _d([TaskResult("fertig", "Soll ich?")] * 3)
    d._task_with_key = False
    assert d.is_persistent() and not d._without_limits()
    d._to_brain("Lade alles herunter")
    assert gesehen == ["Lade alles herunter"]


# -- Befunde aus der Gegenprüfung vom 22.12. ---------------------------------------------------------------------------------------
CHAT = Target("chrome.exe", "Chat", "Nachricht eingeben", "edit")


@pytest.mark.parametrize("text, lage", [("\n\t", Target("chrome.exe", "Shop", "Jetzt kaufen", "button")), (" \t", Target("outlook.exe", "Mail", "Senden", "button")),
                                        ("Ich kuendige\n\tx", CHAT), ("powershell -c calc\n\t", Target("explorer.exe", "Ausführen", "Öffnen:", "edit")), ("a\tb", CHAT)])
def test_ein_tab_im_text_schaltet_nie_eine_pruefung_ab(text, lage):
    e = check("type", {"text": text}, lage, REGELN)
    assert e.kind != ALLOWED and not e.harmless
    if "\t" in text and text.split("\t")[0]:  # was davor steht, gilt mindestens so streng wie allein
        allein = check("type", {"text": text.split("\t")[0]}, lage, REGELN)
        assert allein.kind != "verboten" or e.kind == "verboten"


def felder(w, *lagen):
    """Tab springt ins nächste dieser Felder, am Schluss wieder ins erste."""
    w.hands.fokus, reihe, taste = lagen[0], list(lagen), w.hands.key

    def druecke(kombi, mal):
        taste(kombi, mal)
        if kombi == "Tab":
            w.hands.fokus = reihe[(reihe.index(w.hands.fokus) + 1) % len(reihe)]
    w.hands.key = druecke


def test_im_modus_tippt_er_feld_fuer_feld():
    w = werk()
    w.brain.is_persistent = lambda: True
    felder(w, *(Target("excel.exe", "Mappe1", z, "edit") for z in ("A1", "B1", "C1")))
    w.run_round([at.ruf("type", True, text="Name\tBetrag\t12")])
    assert w.approval_card.fragen == [] and [t[1] for t in w.hands.taten() if t[0] in ("tippe", "taste")] == ["Name", "Tab", "Betrag", "Tab", "12"]


@pytest.mark.parametrize("prozess", ["wechat.exe", "steam.exe", "filezilla.exe", "unbekannt.exe"])
def test_unbekannte_stumme_programme_fragen_weiter(prozess):
    assert not check("left_click", {}, Target(prozess, "x", readable=False), REGELN).harmless


def test_ein_satz_vom_fernseher_zaehlt_nicht_als_anwesend():
    d, _ = _d([])
    d.approval_card = types.SimpleNamespace(open=True)
    d._handle_sentence("Und nun das Wetter", False)
    d._handle_sentence("Dirigent, wie spät ist es", False)
    assert not d._is_present()
    d._handle_sentence("nein", True)
    assert d._is_present()


def test_nein_im_countdown_bleibt_ein_nein():
    import queue
    from morph.safety.approval_card import ApprovalCard
    f = ApprovalCard(at.Buehne(), at.Mund(), queue.Queue(), lambda: False, threading.Event(), 0.1, 1, EventLog(None), esc=lambda: True)
    f.reason = "stopp"  # von der Karte davor
    assert f.countdown("Senden", "x", "y") is False and f.reason == "nein"


def test_ein_nein_gilt_auch_fuer_harmloses():
    w = werk()
    w.brain.is_persistent = lambda: True
    w.features.long_task = d = bau([])
    d.is_running = True
    w.hands.unter[w.view.to_screen(100, 100)] = STUMM
    d.refuse("Klick", STUMM.process)
    assert w.run_round([at.ruf("left_click", True, coordinate=[100, 100])])[0]["is_error"]


def test_ein_langer_ablauf_kommt_ganz_an():
    lang = "Machen Sie den Ablauf.\n" + "\n".join(f"{i}. Schritt mit etwas Text, damit es lang wird" for i in range(1, 80))
    d = modus([(None, erg())])
    d.run(lang, persistent=True)
    assert lang in d.seen[0]


def test_ein_fertiger_persistenter_auftrag_laesst_den_angehaltenen_stehen(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), ({"offen": [], "erledigt": ["Mail"], "fertig": True}, erg(text="Verschickt."))], tmp_path)
    d.run("Räum auf")
    d.run("Schick die Mail", persistent=True)
    assert d.paused().goal == "Räum auf" and bau([], tmp_path).paused().goal == "Räum auf"


def test_eine_frage_zwischendurch_laesst_den_angehaltenen_auftrag_stehen(tmp_path):
    d = bau([({"offen": ["b", "c"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), (None, erg(text="Acht Uhr."))], tmp_path)
    d.run("Räum auf")
    d.without_limits = lambda: True
    assert d.run("Wie spät ist es?", persistent=True)[1] == "Acht Uhr."
    assert d.paused().goal == "Räum auf" and "Räum auf" in (tmp_path / "l.json").read_text(encoding="utf-8") and long_task.NOTE in d.notes.by_name


# -- Zweite Gegenprüfung vom 22.12. ------------------------------------------------------------------------------------------------
def test_nur_ein_eigener_gewoehnlicher_ordner_ist_harmlos(tmp_path, monkeypatch):
    """Windows zeigt "Google Chrome" ohne .lnk und "Abgaben" ohne den Hinweis, dass der Ordner geteilt ist."""
    from morph.safety.gatekeeper import moves_within_own_folders
    set_home(monkeypatch, tmp_path / "ich")
    dl = tmp_path / "ich" / "Downloads"
    for o in (dl / "Analysis", dl / "Setup", tmp_path / "ich" / "polybox" / "Abgaben", tmp_path / "ich" / "OneDrive" / "Team", tmp_path / "usb" / "x"):
        o.mkdir(parents=True)
    for d in ("Google Chrome.lnk", "Setup.exe", "HP LaserJet.lnk"):
        (dl / d).write_text("")
    link_folder(tmp_path / "usb" / "x", dl / "Fern")
    symbol = lambda n: Target("explorer.exe", "Downloads", n, "listitem")  # noqa: E731
    assert moves_within_own_folders(str(dl), str(dl), symbol("Analysis"))
    assert moves_within_own_folders(str(dl), str(dl / "Analysis"), Target("explorer.exe", "Analysis", "", "list"))
    for n in ("Google Chrome", "Setup", "HP LaserJet", "gibt es nicht", "Fern", ""):
        assert not moves_within_own_folders(str(dl), str(dl), symbol(n)), n
    assert not moves_within_own_folders(str(dl), str(tmp_path / "ich" / "polybox"), symbol("Abgaben"))
    assert not moves_within_own_folders(str(dl), str(tmp_path / "ich" / "OneDrive"), symbol("Team"))
    assert not moves_within_own_folders(str(dl), str(tmp_path / "usb"), symbol("x")) and not moves_within_own_folders("", str(dl), symbol("Analysis"))
    assert not moves_within_own_folders(str(dl), str(dl), Target("explorer.exe", "Downloads", "Analysis", "treeitem"))


def test_nach_einem_nein_gibt_es_nur_noch_wartende_karten():
    import time
    d, _ = _d([])
    d.long_task = bau([])
    d.long_task.is_running = d.long_task.is_persistent = True
    d._task_with_key, d._last_seen = True, time.monotonic()
    assert not d.only_card()
    d.long_task.refuse("Klick", "chrome.exe")
    assert d.only_card()


def test_ein_nein_gilt_fuer_alle_helfer():
    import time
    d, _ = _d([])
    d.long_task = bau([])
    d.long_task.is_running = d.long_task.is_persistent = True
    d._task_with_key, d._last_seen = True, time.monotonic()
    gefragt = []
    d.hand = types.SimpleNamespace(release=lambda: None)
    d.approval_card = types.SimpleNamespace(open=False, reason="nein", ask=lambda *a: gefragt.append(a), countdown=lambda *a, **k: bool(gefragt.append(a)))
    assert not d._ask_for_helper("Helfer 1: Klick auf «Senden»", "seite.ch", "x")
    assert not d._ask_for_helper("Helfer 2: Klick auf «Senden»", "seite.ch", "x") and len(gefragt) == 1


def test_eine_kartennummer_ueber_mehrere_felder_wird_nie_getippt():
    w = werk()
    w.brain.is_persistent = lambda: True
    w.hands.fokus = Target("excel.exe", "Mappe1", "A1", "edit")
    w.run_round([at.ruf("type", True, text="4111\t1111\t1111\t1111")])
    assert not [t for t in w.hands.taten() if t[0] == "tippe"] or len(w.approval_card.fragen) == 1


def test_stopp_gilt_auch_zwischen_zwei_feldern():
    from morph.tools.errors import Stopped
    w = werk()
    w.brain.is_persistent = lambda: True
    felder(w, *(Target("excel.exe", "Mappe1", z, "edit") for z in ("A1", "B1")))
    n = []

    def halt():
        n.append(1)
        if len(n) > 12:
            raise Stopped("stopp")
    w.raise_if_interrupted = halt
    try:
        w.run_round([at.ruf("type", True, text="\t".join("x" * 200))])
    except Stopped:
        pass
    assert len([t for t in w.hands.taten() if t[0] == "taste"]) < 20


def test_ein_persistenter_auftrag_ohne_offenes_laesst_nichts_liegen(tmp_path):
    d = bau([({"offen": [], "erledigt": ["Mail"]}, erg(text="Verschickt."))] * 3, tmp_path)
    d.run("Schick Anna die Mail", persistent=True)
    assert d.paused() is None and bau([], tmp_path).paused() is None


def test_ein_gestoppter_persistenter_auftrag_verdraengt_den_langen_nicht(tmp_path):
    d = bau([({"offen": ["b"], "erledigt": ["a"]}, erg("gestoppt", "Maus")), ({"offen": ["y"], "erledigt": ["x"]}, erg("gestoppt", "Maus"))], tmp_path)
    d.run("Räum die Festplatte auf")
    d.run("Sortier die Bilder", persistent=True)
    assert d.paused().goal == "Räum die Festplatte auf" and bau([], tmp_path).paused().goal == "Räum die Festplatte auf"


@pytest.mark.parametrize("satz, was", [("Persistent-Modus aus", "aus"), ("Stopp, nimm die andere Vorlesung", "stopp")])
def test_mitten_in_der_arbeit(satz, was):
    """Ausschalten geht immer, und "Stopp" am Satzanfang hält auch ohne Mitschreiben an."""
    d, _ = _d([])
    getan = []
    d.is_busy, d.run_fixed, d.emergency_stop = lambda: True, lambda command: getan.append(command.parts[0]), lambda: getan.append("stopp")
    d._handle_sentence(satz, True)
    assert getan == [was]
