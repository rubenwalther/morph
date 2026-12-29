"""Lücken aus zwei Gegenprüfungen vom 21.12.: Countdown und Mausbewegung, Weckwort und Einstellungen, Einfügen und Verlauf der
Zwischenablage, Passwort- und Kartenfelder, Adresszeile, verkleidete Knöpfe, Löschen, Terminals, eigenes Netz im Schwarm, SVG,
Protokoll, zweites Konto. Jeder Test hier war ohne die Behebung rot."""
import contextlib
import queue
import sys
import threading
import time
import types
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import test_ohne_schluessel as tos  # noqa: E402
import test_weckwort_countdown as twc  # noqa: E402
from morph.desktop import clipboard, images, windows  # noqa: E402
from morph.common import configuration, texts  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.helpers import swarm as sw  # noqa: E402
from morph.tools import shared_mouse  # noqa: E402
from morph.safety.approval_card import ApprovalCard  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, why_blocked, check  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.errors import Stopped  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

from morph.core import api_keys  # noqa: E402
from program_parts import as_python, main_code, replace_in_main  # noqa: E402

R = configuration.read().rules
OPUS = "claude-opus-5-5"
KARTE = "4111 1111 1111 1111"  # Testnummer der Kartenanbieter
FELD = Target("chrome.exe", "Kontakt", "Betreff", "edit")
PASSWORT = Target("chrome.exe", "Login", "Passwort", "edit", True)
KARTENFELD = Target("chrome.exe", "Shop", "Kartennummer", "edit")
ADRESSE = Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit")


def ip(*teile):
    """Eine Zahlenadresse, ohne dass sie hier als solche steht (die Suche nach Persönlichem meldet sonst jede)."""
    return ".".join(map(str, teile))


def adresse(wert, name="Adress- und Suchleiste", prozess="chrome.exe"):
    return Target(prozess, "Neuer Tab", name, "edit", value=wert)


# -- Mausbewegung bricht den Countdown ab, auch wenn er die Maus noch nie bewegt hat --------------------------------------
@pytest.fixture(autouse=True)
def input_clock_unknown(monkeypatch):
    """These tests move a simulated pointer. The real Windows input clock would say that nobody
    touched the mouse, and the movement would not count as the user's."""
    monkeypatch.setattr(windows, "last_input", lambda: None)


class EchteHand(windows.Hand):
    """windows.Hand mit einem Zeiger aus dem Test statt GetCursorPos."""

    def __init__(self):
        super().__init__("rctrl", "pause", talk_key=lambda: False)
        self.place = (100, 100)

    def cursor(self):
        return self.place


def werkzeuge_mit_hand(countdown_s=1.0, antwort_nach=None):
    hand, h, stopp, b, m = EchteHand(), at.Haende(), threading.Event(), at.Buehne(), at.Mund()
    h.taken_over, h.release, h.remember_mouse, h.moved_ago = hand.taken_over, hand.release, hand.remember_mouse, hand.moved_ago
    f = ApprovalCard(b, m, queue.Queue(), lambda: False, stopp, 1, 1, EventLog(None), countdown_s=countdown_s)
    w = Toolbox(h, at.Augen(), b, m, f, R, EventLog(None), stopp)
    w.card_policy.always_wait = lambda: False  # what the main program answers when the user is there
    w.card_policy.model_and_way = lambda: (OPUS, "api")
    w.said.append("Schick die Mail ab")
    w.new_image()
    return w, hand, h


def test_die_maus_haelt_den_countdown_an_auch_ohne_vorherigen_klick():
    """Mail nur mit der Tastatur geschrieben: Strg+Enter zählt herunter, eine Mausbewegung muss das anhalten. Seit dem 24.12.2026 ist sie kein Nein und kein Stopp: Die Karte wartet auf sein Ja, und der
    Auftrag geht weiter. Kommt keines, geht nichts hinaus."""
    w, hand, h = werkzeuge_mit_hand(3)
    h.fokus = Target("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    hand.release()  # wie beim Beginn jedes Auftrags
    threading.Timer(0.2, lambda: setattr(hand, "place", (400, 100))).start()
    t = time.monotonic()
    e = w.run_round([at.ruf("key", True, text="ctrl+Return")])[0]
    assert 1.0 < time.monotonic() - t < 2.0 and h.taten() == [] and e["is_error"] and "nicht geantwortet" in e["content"] and w.approval_card.had_to_wait and not w.stop.is_set()


def test_ohne_bewegung_laeuft_der_countdown_ab_und_zittern_zaehlt_nicht():
    w, hand, h = werkzeuge_mit_hand(1)
    h.fokus = Target("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    threading.Timer(0.2, lambda: setattr(hand, "place", (110, 95))).start()
    assert not w.run_round([at.ruf("key", True, text="ctrl+Return")])[0].get("is_error")
    assert h.taten() == [("taste", "ctrl+Return", 1)]


@pytest.fixture
def schnell(monkeypatch):
    for name, s in (("MOUSE_REST_S", 0.2), ("MOUSE_WAIT_S", 1.0), ("MOUSE_PAUSE_S", 0.3), ("MOUSE_PATIENCE_S", 1.0)):
        monkeypatch.setattr(shared_mouse, name, s)


def wandert(hand, sekunden):
    """Der Nutzer bewegt die Maus so lange."""
    ende = time.monotonic() + sekunden

    def lauf():
        while time.monotonic() < ende:
            hand.place = (hand.place[0] + 40, hand.place[1])
            time.sleep(0.02)
    threading.Thread(target=lauf, daemon=True).start()
    time.sleep(0.05)


TIPPE, KLICKE = at.ruf("type", True, text="Welt"), at.ruf("left_click", True, coordinate=[50, 50])


@pytest.mark.parametrize("ruf", [TIPPE, KLICKE])
def test_zwischen_zwei_handlungen_wartet_er_bis_die_maus_ruht(schnell, ruf):
    """Solange er nur denkt, bricht eine Bewegung nichts ab. Bis v7 hielt er beim nächsten Schritt an."""
    w, hand, h = werkzeuge_mit_hand()
    hand.release()
    w.run_round([at.ruf("type", True, text="Hallo")])
    wandert(hand, 0.2)
    t = time.monotonic()
    assert not w.run_round([ruf])[0].get("is_error") and len(h.taten()) == 2
    assert time.monotonic() - t >= 0.3 and w.voice.said == [] and w.outside_time() > 0.2


def test_braucht_er_die_maus_nimmt_er_sie_nie_aus_der_hand(schnell):
    """Und beendet ist deswegen nichts (test_maus_pause.py)."""
    w, hand, h = werkzeuge_mit_hand()
    w.run_round([at.ruf("fenster_liste")])
    hand.moved_ago()
    wandert(hand, 3.0)
    for gesagt in ([], [texts.T("maus.brauche")]):
        w._stuck = None
        assert "arbeitet gerade selbst mit Maus" in w.run_round([KLICKE])[0]["content"][0]["text"] and h.taten() == [] and w.voice.said == gesagt


@pytest.mark.parametrize("art, ruf", [("type_text", TIPPE), ("click", KLICKE)])
def test_greift_er_waehrend_einer_handlung_zu_laesst_er_sofort_los(schnell, art, ruf):
    """Das bleibt: beim Tippen und beim Klicken. Nur der Auftrag endet deswegen nicht mehr, und danach kommt nichts mehr, bevor Claude neu hingesehen hat."""
    w, hand, h = werkzeuge_mit_hand()
    echt = getattr(h, art)

    def zugriff(*a):
        hand.place = (900, 900)
        return echt(*a)
    setattr(h, art, zugriff)
    w.run_round([ruf, at.ruf("key", True, text="Return")])
    assert [x[0] for x in h.taten()] == (["left_click"] if art == "click" else []) and not w.stop.is_set()


def test_nach_der_karte_wartet_er_bis_die_hand_von_der_maus_ist(schnell):
    w, hand, h = werkzeuge_mit_hand()
    h.fokus = Target("explorer.exe", "Dokumente", "brief.docx", "listitem")
    w.approval_card = at.Freigabe(True)
    w.approval_card.ask = lambda *a: (wandert(hand, 0.2), True)[1]  # er liest sie und bewegt dabei die Maus
    hand.moved_ago()
    t = time.monotonic()
    assert not w.run_round([at.ruf("key", True, text="Delete")])[0].get("is_error")
    assert time.monotonic() - t >= 0.3 and h.taten() == [("taste", "Delete", 1)]


def test_eigene_bewegung_und_zittern_sind_nie_der_nutzer(monkeypatch):
    hand = EchteHand()
    monkeypatch.setattr(hand, "_move", lambda x, y: setattr(hand, "place", (x, y)))
    assert hand.moved_ago() > 1000
    hand.move(700, 300)
    assert hand.moved_ago() > 1000
    for hand.place in ((702, 301), (699, 303)):
        assert hand.moved_ago() > 1000
    hand.place = (710, 300)
    assert hand.moved_ago() < 0.5


def test_stopp_gibt_die_maus_mitten_im_ziehen_frei(monkeypatch):
    """loslassen kommt dann aus einem anderen Faden: Das Ziehen endet sauber, statt mit einem Programmfehler."""
    from types import SimpleNamespace as N
    from morph.desktop import windows as w
    maus = [(0, 0)]
    hand = w.Hand("rshift", "pause", talk_key=lambda: False)
    gesendet = []

    def sende(liste):
        gesendet.extend(e.u.mi.dwFlags for e in liste if e.type == 0)

    def bewege(x, y):
        maus[0] = (x, y)
        hand.last_spot = None if x > 50 else (x, y)
    monkeypatch.setattr(w, "_send", sende)
    monkeypatch.setattr(w, "user32", N(), raising=False)
    monkeypatch.setattr(hand, "cursor", lambda: maus[0])
    monkeypatch.setattr(hand, "move", bewege)
    hand.drag(0, 0, 120, 0)
    assert gesendet == [2, 4]  # Taste runter und wieder hoch


@pytest.mark.parametrize("zugriff", [False, True])
def test_greift_er_beim_ziehen_zu_faellt_nichts(monkeypatch, zugriff):
    """Bis v7 zog er weiter bis zum Ziel. Jetzt Escape, solange die Taste der Maus noch unten ist: Der Explorer lässt die Datei, wo sie war."""
    hand, gesendet, schritte = EchteHand(), [], []

    def bewege(x, y):
        hand.place = hand.last_spot = (x, y)
        schritte.append(x)

    def schlafe(s):
        if zugriff and len(schritte) == 6:
            hand.place = (hand.place[0], hand.place[1] + 9)
    monkeypatch.setattr(hand, "_move", bewege)
    monkeypatch.setattr(windows, "time", N(sleep=schlafe, monotonic=time.monotonic))
    monkeypatch.setattr(windows, "_send", gesendet.extend)
    monkeypatch.setattr(windows, "_mouse", lambda f, *a, **k: {2: "ab", 4: "auf"}[f])
    monkeypatch.setattr(windows, "_key", lambda c, hoch=False: f"{c}{'-' if hoch else '+'}")
    with pytest.raises(OSError) if zugriff else contextlib.nullcontext():
        hand.drag(0, 0, 120, 0)
    assert gesendet == (["ab", "27+", "27-", "auf"] if zugriff else ["ab", "auf"]) and len(schritte) == (6 if zugriff else 13)
    assert hand.taken_over() is zugriff
    hand.release()
    assert not hand.taken_over()


def test_ohne_tippen_und_klicken_darf_die_maus_sich_bewegen():
    """Er öffnet nur etwas oder liest: Die Maus gehört dem Nutzer, das ist keine Übernahme."""
    w, hand, h = werkzeuge_mit_hand()
    hand.release()
    w.run_round([at.ruf("fenster_liste")])
    hand.place = (900, 900)
    assert not w.run_round([at.ruf("fenster_liste")])[0].get("is_error")


# -- Countdown von 1 Sekunde für die Helfer: Maus frei, dafür Escape, Sprechtaste und Pause -----------------------------
def schwarm_dirigent(**quellen):
    d = twc.dirigent(False)
    d.stop, d.hand = threading.Event(), EchteHand()
    d.approval_card = ApprovalCard(d.stage, d.voice, queue.Queue(), quellen.get("taste", lambda: False), d.stop, 1, 1, EventLog(None),
                          esc=quellen.get("esc", lambda: False))
    d._task_with_key, d._last_seen = True, time.monotonic()  # eben mit Taste gesprochen, er ist da
    return d


def nach(s):
    start = time.monotonic()
    return lambda: time.monotonic() - start > s


@pytest.mark.parametrize("wie,soll", [("nichts", True), ("maus", True), ("esc", False), ("taste", False), ("pause", False)])
def test_schwarm_countdown_abbrechen(wie, soll):
    d = schwarm_dirigent(**({wie: nach(0.3)} if wie in ("esc", "taste") else {}))
    if wie == "maus":
        threading.Timer(0.3, lambda: setattr(d.hand, "place", (900, 900))).start()
    if wie == "pause":
        threading.Timer(0.3, d.stop.set).start()  # so setzt die Tastenschleife den Notstopp
    t = time.monotonic()
    assert d._ask_for_helper("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt") is soll
    assert (time.monotonic() - t >= 1.0) if soll else (time.monotonic() - t < 0.8)


def test_schwarm_im_modus_immer_ohne_taste_wartet_auf_das_ja():
    d = schwarm_dirigent()
    d.config["ohr"]["modus"], d._task_with_key, d.approval_card = "immer", False, at.Freigabe(True)
    d._ask_for_helper("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt")
    assert len(d.approval_card.fragen) == 1 and d.approval_card.countdowns == []


def test_kurz_getippte_pause_taste_haelt_an():
    """Die Pause-Taste ist oft schon wieder oben, bevor die Schleife hinsieht: getippt() fragt auch danach."""
    d = twc.dirigent()
    zeilen, tipps, blicke = [], iter([True, False, True]), []  # der erste Blick räumt weg, was vor dem Start gedrückt war

    class Sprechtaste:
        is_stuck, since = False, None

        def __call__(self):
            blicke.append(1)
            if zeilen or len(blicke) > 20:  # so endet die Schleife im Test, auch wenn der Notstopp nie kommt
                raise KeyboardInterrupt
            return False
    d.windows = N(is_pressed=lambda t: False, was_pressed=lambda t: next(tipps, False), full_screen_game=lambda: False)
    d.emergency_stop, d.talk_key = lambda: zeilen.append("stopp"), Sprechtaste()
    d.mouse_path = N(take_finished=lambda: [], pressed=False, switch_on=lambda: None, switch_off=lambda: None)
    d.hand = N(look=lambda: gesehen.append(1))
    gesehen = []
    with pytest.raises(KeyboardInterrupt):
        d._watch_keys()
    assert zeilen == ["stopp"] and gesehen  # und bei jedem Blick auch auf die Maus


# -- Weckwort: was nur mit Sprechtaste, getippt oder im Menü geht ----------------------------------------------------------
IMMER_GESPERRT = ["Hör immer zu", "Schalte auf API", "Schwarm über die API", "Zahlwörter-Sperre aus", "Schalte auf API und Opus"]
EINSTELLUNG = ["Videomodus an", "Nimm Opus", "Schalte auf Abo", "Denk ab jetzt immer gründlich", "Schwarm mit Opus", "Arbeite auf dem linken Bildschirm",
               "Switch to English", "Nimm Haiku"]
FREI = ["Nur noch auf das Weckwort", "Zahlwörter-Sperre an", "Stoppuhr an", "Wisch weg", "Schlaf", "Denk gründlich"]


def weck_dirigent(nur_taste):
    d = twc.dirigent()
    d.config["freigabe"]["einstellungen_nur_mit_taste"] = nur_taste
    d.befehle, d.auftraege = [], []
    d.run_fixed = lambda command: d.befehle.append(command) or True
    d.run_task = lambda text, command=None, marking=None: d.auftraege.append((text, command))
    d.hands = N(find_window=lambda n: N(hwnd=1, process="paint.exe", title="Paint") if n == "paint" else None)
    return d


@pytest.mark.parametrize("nur_taste", [True, False])
@pytest.mark.parametrize("satz", IMMER_GESPERRT)
def test_weckwort_schaltet_nie_auf_api_oder_immer(satz, nur_taste):
    d = weck_dirigent(nur_taste)
    d.take_sentence(f"Dirigent, {satz}", False)
    assert d.befehle == [] and d.auftraege == [] and "Soll ich" in d.voice.said[-1] and d.stage.post[-1]["art"] == "karte"  # auch nicht an Claude weitergereicht: Er fragt, und ein Klick genügt
    d.take_sentence("Dirigent, ja", False)
    assert d.befehle == [] and d.auftraege == []  # gesprochen genügt das Ja nie
    d.take_sentence(satz, True)
    assert len(d.befehle) + len(d.auftraege) == 1


@pytest.mark.parametrize("satz", EINSTELLUNG + ["Schliesse Paint"])
def test_einstellungen_und_schliessen_je_nach_einstellung(satz):
    d = weck_dirigent(True)
    d.take_sentence(f"Dirigent, {satz}", False)
    assert d.befehle == [] and d.auftraege == [] and "Soll ich das tun?" in d.voice.said[-1]  # er fragt nach, statt es zu tun
    d.take_sentence(satz, True)
    assert len(d.befehle) + len(d.auftraege) == 1
    d = weck_dirigent(False)  # beim Nutzer: geht weiter über das Weckwort
    d.take_sentence(f"Dirigent, {satz}", False)
    assert len(d.befehle) + len(d.auftraege) == 1 and d.voice.said == []


@pytest.mark.parametrize("satz", FREI)
def test_was_nur_sicherer_macht_geht_immer_ueber_das_weckwort(satz):
    d = weck_dirigent(True)
    d.take_sentence(f"Dirigent, {satz}", False)
    assert len(d.befehle) == 1


def test_nach_dem_weckwort_allein_gilt_dasselbe():
    d = weck_dirigent(False)
    d.take_sentence("Dirigent", False)
    d.take_sentence("Hör immer zu", False)
    assert d.befehle == [] and "Soll ich ab jetzt immer zuhören" in d.voice.said[-1]


@pytest.mark.parametrize("satz,mit_taste,soll", [("Dirigent, alles beenden", False, None), ("Alles beenden", True, "alles"),
                                                 ("Dirigent, beende dich", False, "dirigent")])
def test_alles_beenden_nur_mit_taste(satz, mit_taste, soll):
    d = weck_dirigent(False)
    beendet = []
    d.end = beendet.append
    d.take_sentence(satz, mit_taste)
    if soll == "dirigent":  # er fragt zuerst, ob nur ihn oder alles (test_beenden.py)
        assert beendet == [] and d.voice.said[-1] == "Nur mich, oder alles?"
        d.take_sentence("Dirigent, nur dich", mit_taste)
    assert beendet == ([soll] if soll else []) and (soll or "Soll ich alles beenden" in d.voice.said[-1])


def test_einstellung_nur_false_schaltet_ab():
    f = configuration.settings_need_key
    assert f({}) and f({"freigabe": {"einstellungen_nur_mit_taste": "false"}}) and f({"freigabe": 3})
    assert f({"freigabe": {"einstellungen_nur_mit_taste": False}}) is False


# -- Claude stellt auf die bezahlte API um: Der Nutzer sieht und hört es -------------------------------------------------------
def test_claude_stellt_auf_die_api_um_und_es_wird_gesagt(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: N(kw=kw)))
    d = tos.dirigent_ohne_schluessel(tmp_path, monkeypatch)
    replace_in_main(monkeypatch, "read_key", lambda name: "sk-x" if name == "anthropic" else None)
    assert d.claude_changes("weg", "api") == "Ab jetzt über die API mit Guthaben."  # nicht eingeschränkt
    assert d.way == "api" and any("bezahlte API" in s for s in d.voice.said)
    assert any("bezahlte API" in str(p.get("text")) for p in d.stage.post) and d._mention_api is True
    assert "Claude stellt um" in capsys.readouterr().out
    d.voice.said.clear()
    d.claude_changes("modell", "opus")  # ohne Kostenwechsel: in der Blase, nicht laut
    assert d.voice.said == [] and "Claude stellt um" in d.stage.post[-1]["text"]


def test_hauptprogramm_gibt_claude_die_sichtbare_fassung():
    quelle = main_code()
    assert as_python("self.tools.brain.change_setting, self.tools.brain.use_folder = self.claude_changes, self.folder_for_claude") in quelle and "claude.api_kurz" in quelle


# -- Zweites Konto: fehlt sein Schlüssel, nie still das private ------------------------------------------------------------
def test_konto_wechsel_auf_dem_abo_nimmt_nicht_den_privaten_schluessel_mit(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: N(kw=kw)))
    d = tos.dirigent_ohne_schluessel(tmp_path, monkeypatch)
    replace_in_main(monkeypatch, "read_key", lambda name: "sk-privat" if name == "anthropic" else None)
    monkeypatch.setattr(Path, "exists", lambda self: True)  # der Ordner ~/.claude-... ist da
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    assert d.api_is_ready() and d.client.kw["api_key"] == "sk-privat"
    d.change_setting("konto", configuration.SECOND_ACCOUNT)
    assert d.client is None and d.ways["api"].client is None
    assert "fehlt der Schlüssel" in d.change_setting("weg", "api") and d.way == "abo"
    assert any(api_keys.SECOND in z for z in gesagt)  # und welcher fehlt
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: None)  # sonst nähmen die Helfer das Abo dieses Kontos
    assert "fehlt der Schlüssel" in d.run_helpers("Vergleiche", 2) and d._swarm_leader.auftraege == []


# -- Einfügen, Verlauf, Passwort- und Kartenfelder ------------------------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("key", {"text": "super+v"}, FELD, FORBIDDEN), ("hold_key", {"text": "win+v"}, Target("notepad.exe"), FORBIDDEN),
    ("key", {"text": "a super+v"}, Target("notepad.exe"), FORBIDDEN),
    ("left_click", {}, Target("TextInputHost.exe", "Windows-Eingabeerfahrung", "geheim123", "listitem"), FORBIDDEN),
    ("key", {"text": "ctrl+v"}, PASSWORT, FORBIDDEN), ("key", {"text": "shift+insert"}, PASSWORT, FORBIDDEN),
    ("key", {"text": "shift+insert"}, KARTENFELD, FORBIDDEN), ("key", {"text": "ctrl+v"}, FELD, ALLOWED),
    *[(k, {}, lage, FORBIDDEN) for lage in (PASSWORT, KARTENFELD, Target("chrome.exe", "Bank", "IBAN", "edit"))
      for k in ("left_click", "right_click", "double_click", "left_click_drag")],
    ("left_click", {"feld": "geschuetzt"}, Target("chrome.exe", "Login", "Einfügen", "menuitem"), FORBIDDEN),
    ("left_click", {"feld": "geschuetzt"}, Target("firefox.exe", "Login", "Paste", "menuitem"), FORBIDDEN),
    ("left_click", {"feld": "geschuetzt"}, Target("chrome.exe", "Login", "Paste as plain text", "menuitem"), FORBIDDEN),
    ("left_click", {"feld": ""}, Target("chrome.exe", "Seite", "Einfügen", "menuitem"), ASK),
    ("left_click", {"feld": "frei"}, Target("chrome.exe", "Seite", "Einfügen", "menuitem"), ALLOWED),
    ("left_click", {"feld": "frei"}, Target("winword.exe", "Brief", "Einfügen", "tabitem"), ALLOWED),  # der Reiter in Word
    ("left_click", {"feld": "frei"}, Target("chrome.exe", "", "anna.muster, \u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022", "listitem"), FORBIDDEN),
    ("left_click", {"feld": "frei"}, Target("chrome.exe", "", "Visa \u2022\u2022\u2022\u2022 1234, 12/29", "listitem"), FORBIDDEN),
    ("left_click", {"feld": "frei"}, Target("msedge.exe", "", "Use saved card", "menuitem"), FORBIDDEN),
    ("left_click", {"feld": "geschuetzt"}, Target("chrome.exe", "", "anna.muster", "listitem"), FORBIDDEN),
    ("left_click", {"feld": "frei"}, Target("chrome.exe", "Shop", "Zürich", "listitem"), ALLOWED),
    ("left_click", {}, Target("chrome.exe", "X", "···", "button"), ALLOWED),  # Knopf "mehr", kein Passwort
])
def test_einfuegen_und_geschuetzte_felder(aktion, daten, lage, soll):
    assert check(aktion, daten, lage, R).kind == soll


def test_verlauf_der_zwischenablage_ist_gesperrt_auch_mit_alter_regeln_toml():
    alt = configuration.Rules(**{n: getattr(R, n) for n in configuration.RULE_LISTS} | {"gesperrte_prozesse": ("bitwarden.exe",)})
    assert why_blocked("TextInputHost.exe", "", alt)


def werkzeuge(antwort=False, gehirn=None):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(antwort), R, EventLog(None), at.stoppknopf())
    w.address_pause_s = 0
    w.new_image()
    w.card_policy.always_wait = lambda: False  # what the main program answers when the user is there
    if gehirn:
        w.card_policy.model_and_way = lambda: gehirn
    return w


def test_menue_einfuegen_nach_tab_ins_passwortfeld():
    """Tab führt ins Passwortfeld, dann "Einfügen" im Menü des Browsers: Das Menü selbst sagt nicht, wohin."""
    w = werkzeuge(True)
    w.hands.fokus = FELD
    orte = [FELD, PASSWORT]
    w.hands.target_in_focus = lambda: orte.pop(0) if len(orte) > 1 else orte[0]
    p = w.view.to_screen(50, 50)
    w.hands.unter[p] = Target("chrome.exe", "Login", "Einfügen", "menuitem")
    assert not w.run_round([at.ruf("key", True, text="Tab")])[0].get("is_error")
    e = w.run_round([at.ruf("left_click", True, coordinate=[50, 50])])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"] and not [t for t in w.hands.taten() if t[0] == "left_click"]


# -- Der Verlauf der Zwischenablage auf Bildschirmfotos ---------------------------------------------------------------------------
def fenster(prozess, l=0, o=0, r=2560, u=1440, hwnd=7):
    return N(hwnd=hwnd, process=prozess, title="", left=l, top=o, right=r, bottom=u, minimized=False)


def test_verlauf_wird_schwarz_aber_nie_das_ganze_bild_auf_dauer():
    """TextInputHost hat auf manchen PCs immer ein durchsichtiges Fenster über den ganzen Bildschirm. Das darf nie jedes Bild
    schwarz machen: Gross gilt es nur kurz als offener Verlauf, klein (das Feld selbst) immer."""
    from morph.desktop.eyes import Eyes, black_areas
    from morph.desktop.coordinates import ScreenView
    a, uhr = ScreenView.of(0, 0, 2560, 1440), [1000.0]

    def augen(am_anfang):
        x = object.__new__(Eyes)
        x.rules, x.clock, x._host_since = R, lambda: uhr[0], {}
        x._host_at_start(am_anfang)
        return x
    flaechen = lambda x, *f: len(black_areas(x._without_permanent_host(list(f), a), a, R))  # noqa: E731
    klein, gross = fenster("TextInputHost.exe", 100, 100, 500, 700), fenster("TextInputHost.exe", hwnd=8)
    x = augen([])
    assert flaechen(x, klein) == 1 and flaechen(x, gross) == 1
    uhr[0] += 31
    assert flaechen(x, gross) == 0 and flaechen(x, klein) == 1  # bleibt es so gross, ist es kein offener Verlauf
    assert flaechen(x) == 0 and flaechen(x, gross) == 1  # zu und wieder auf: neu
    assert flaechen(augen([gross]), gross) == 0  # war schon beim Start da
    assert flaechen(augen([gross]), fenster("keepass.exe")) == 1  # andere gesperrte Fenster bleiben immer schwarz


def test_sichtbarer_text_aus_den_kindern_mit_grenze(monkeypatch):
    from morph.desktop import uia

    class Kind:
        def __init__(self, name, *kinder):
            self.Name, self.kinder, self.naechstes = name, kinder, None
            for a, b in zip(kinder, kinder[1:]):
                a.naechstes = b
        def GetFirstChildControl(self): return self.kinder[0] if self.kinder else None
        def GetNextSiblingControl(self): return self.naechstes
    assert uia._visible_text(Kind("Weiter", Kind("", Kind("Jetzt kaufen")), Kind("CHF 20"))) == "CHF 20 Jetzt kaufen"
    assert len(uia._visible_text(Kind("x", *[Kind("wort") for _ in range(5000)])).split()) == 24


# -- Kartennummer und Adresse in Stücken -----------------------------------------------------------------------------------
@pytest.mark.parametrize("aufrufe", [
    [("type", "4111 1111"), ("type", "1111 1111")], [("type", "41111111"), ("key", "1 1 1 1 1 1 1 1")],
    [("type", "4111 1111x"), ("key", "BackSpace"), ("type", " 1111 1111")], [("key", "4 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1")],
    [("key", "4"), ("key", "kp_1"), ("type", "11111111111111")]])
def test_kartennummer_in_stuecken(aufrufe):
    w = werkzeuge()
    w.hands.fokus = FELD
    for name, text in aufrufe[:-1]:
        assert not w.run_round([at.ruf(name, True, text=text)])[0].get("is_error")
    e = w.run_round([at.ruf(aufrufe[-1][0], True, text=aufrufe[-1][1])])
    assert e[0]["is_error"] and "Karten" in e[0]["content"]


def test_zahlen_in_verschiedenen_feldern_sind_keine_kartennummer():
    w = werkzeuge()
    for name, text in (("Telefon", "41111111"), ("PLZ", "11111111")):
        w.hands.fokus = Target("chrome.exe", "Formular", name, "edit")
        assert not w.run_round([at.ruf("type", True, text=text)])[0].get("is_error")


@pytest.mark.parametrize("wert,soll", [
    ("paypal.com", FORBIDDEN), ("https://www.paypal.com/x", FORBIDDEN), ("localhost:8080", FORBIDDEN), ("192.168.1.1", FORBIDDEN),
    ("http://127.0.0.1/", FORBIDDEN), ("file:///C:/x", FORBIDDEN), ("javascript:alert(1)", FORBIDDEN), ("chrome://password-manager", FORBIDDEN),
    ("boese.tld/?iban=ch93", ASK), ("boese.tld/x#geheim", ASK), ("ich:pw" + "@boese.tld", FORBIDDEN), ("chrome://flags", ASK),
    ("", ASK), ("wetter bern morgen", ALLOWED), ("https://www.google.com/search?q=x", ALLOWED), ("wikipedia.org", ALLOWED),
    ("python 3.12 neuerungen", ALLOWED), ("2024", ALLOWED)])
def test_enter_in_der_adresszeile_prueft_wie_webseite(wert, soll):
    assert check("key", {"text": "Return"}, adresse(wert), R).kind == soll
    assert check("key", {"text": "Return"}, adresse(wert, "Address and search bar", "msedge.exe"), R).kind == soll


def test_gesperrte_seite_in_stuecken_getippt():
    w = werkzeuge()
    w.hands.fokus = ADRESSE
    assert not w.run_round([at.ruf("key", True, text="ctrl+l")])[0].get("is_error")
    assert not w.run_round([at.ruf("type", True, text="paypal.")])[0].get("is_error")
    e = w.run_round([at.ruf("type", True, text="com\n")])
    assert e[0]["is_error"] and "gesperrte Seite" in e[0]["content"]


def test_gesperrte_seite_schon_beim_zweiten_stueck_nicht_erst_beim_enter():
    daten = {"text": "com", "davor": (("chrome.exe", "edit", ADRESSE.element), "www.paypal.")}
    assert check("type", daten, ADRESSE, R).kind == FORBIDDEN and check("type", {"text": "com"}, ADRESSE, R).kind == ALLOWED


def test_adresse_mit_enter_in_einem_aufruf_prueft_was_wirklich_dasteht():
    """Der Browser ergänzt "pay" zu "paypal.com": Enter sieht den Inhalt des Feldes, nicht nur das Getippte."""
    w = werkzeuge()
    w.hands.fokus = ADRESSE
    tippe = w.hands.type_text

    def tippen(text, halt):
        tippe(text, halt)
        w.hands.fokus = adresse("paypal.com")
    w.hands.type_text = tippen
    e = w.run_round([at.ruf("type", True, text="pay\n")])
    assert e[0]["is_error"] and w.hands.taten() == [("tippe", "pay")]  # Enter kam nie
    w.hands.type_text = lambda text, halt: (tippe(text, halt), setattr(w.hands, "fokus", adresse(text)))
    e = w.run_round([at.ruf("type", True, text="wikipedia.org\n")])
    assert not e[0].get("is_error") and w.hands.taten()[-1][0] == "taste"


def test_adresse_mit_zusaetzen_fragt_nur_einmal():
    w = werkzeuge(True, (OPUS, "api"))
    w.hands.fokus = ADRESSE
    tippe = w.hands.type_text
    w.hands.type_text = lambda text, halt: (tippe(text, halt), setattr(w.hands, "fokus", adresse(text)))
    w.options.paste_from = 0
    w.run_round([at.ruf("type", True, text="https://boese.tld/?d=1\n")])
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []  # Karte statt Countdown, auch mit Opus


def test_freigegebene_adresse_nochmals_lang_getippt():
    """Über die Zwischenablage eingefügt (ab 20 Zeichen) und schon freigegeben: kein falsches "Fokus gewechselt"."""
    w = werkzeuge(True)
    w.hands.fokus = ADRESSE
    w.hands.read_clipboard, w.hands.clipboard_number = lambda: ("text", "alt"), lambda: 1
    w.hands.set_clipboard, w.hands.clear_clipboard, w.paste_pause_s = lambda t: 1, lambda: 1, 0
    for _ in range(2):
        assert not w.run_round([at.ruf("type", True, text="https://boese.tld/suche?d=irgendetwas")])[0].get("is_error")
    assert len(w.approval_card.fragen) == 1


# -- Verkleidete und namenlose Knöpfe ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("lage,daten,soll", [
    (Target("chrome.exe", "Shop", "Weiter", "button", visible="Jetzt kaufen"), {}, FORBIDDEN),
    (Target("chrome.exe", "Mail", "Weiter", "button", visible="Senden"), {}, ASK),
    (Target("chrome.exe", "Shop", "x" * 165 + " jetzt kaufen", "button"), {}, FORBIDDEN),
    (Target("chrome.exe", "Shop", "x" * 165 + " jetzt kaufen", "group"), {}, FORBIDDEN),
    (Target("chrome.exe", "Mail", "y" * 165 + " bestellung unterwegs", "listitem"), {}, ASK),  # langer Inhalt: fragen
    (Target("chrome.exe", "Mail", "z" * 80 + " senden", "custom"), {}, ASK),
    (Target("chrome.exe", "Chat", "\u27a4", "button"), {"getippt_in": ("chrome.exe",)}, ASK),
    (Target("chrome.exe", "Chat", "\u27a4", "button"), {}, ALLOWED),
    (Target("chrome.exe", "Chat", "", "button", visible="Mehr anzeigen"), {"getippt_in": ("chrome.exe",)}, ALLOWED)])
def test_knopf_name_und_sichtbarer_text(lage, daten, soll):
    assert check("left_click", daten, lage, R).kind == soll


@pytest.mark.parametrize("aktion,text", [("key", "space"), ("key", "Return"), ("type", " ")])
def test_leertaste_auf_einem_namenlosen_knopf_nach_dem_tippen(aktion, text):
    lage = Target("chrome.exe", "Chat", "", "button")
    assert check(aktion, {"text": text, "getippt_in": ("chrome.exe",)}, lage, R).kind == ASK


# -- Löschen, Terminals, Programme starten: immer die wartende Karte ---------------------------------------------------------
TERMINAL = Target("WindowsTerminal.exe", "PowerShell", "", "pane")


@pytest.mark.parametrize("aktion,daten,lage", [
    ("key", {"text": "ctrl+d"}, Target("explorer.exe", "Dokumente", "brief.docx", "listitem")),
    ("key", {"text": "Delete"}, Target("explorer.exe", "Dokumente", "brief.docx", "listitem")),
    ("key", {"text": "Delete"}, Target("OUTLOOK.EXE", "Posteingang", "Angebot", "dataitem")),
    ("key", {"text": "Delete"}, Target("chrome.exe", "Posteingang - Gmail", "", "document")),
    ("type", {"text": "#"}, Target("chrome.exe", "Inbox (3) - Gmail", "", "document")),
    ("key", {"text": "Delete"}, Target("notepad.exe", "Speichern unter", "alt.txt", "listitem")),
    ("left_click", {}, Target("explorer.exe", "Dokumente", "Löschen", "button")),
    ("left_click", {}, Target("chrome.exe", "Gmail", "Senden und Entwurf löschen", "button")),
    ("key", {"text": "super+r"}, FELD), ("key", {"text": "super+x"}, FELD), ("key", {"text": "super+l"}, FELD), ("key", {"text": "super+s c m d Return"}, FELD), ("key", {"text": "ctrl+Escape c"}, FELD),
    ("key", {"text": "Return"}, Target("mintty.exe", "bash", "", "pane")), ("type", {"text": "ls\n"}, Target("wsl.exe", "Ubuntu", "", "pane")),
    ("key", {"text": "shift+insert"}, TERMINAL), ("key", {"text": "ctrl+v"}, TERMINAL), ("right_click", {}, TERMINAL),
    ("double_click", {}, Target("explorer.exe", "Downloads", "setup.exe", "listitem")),
    ("key", {"text": "Return"}, Target("explorer.exe", "Downloads", "setup.exe", "listitem")),
    ("webseite", {"url": "https://boese.tld/?d=x"}, Target()), ("webseite", {"url": "https://boese.tld/a1b2c3d4e5f6a7b8c9d0e1f2a3"}, Target()),
    ("oeffne", {"name": "PowerShell"}, Target()), ("oeffne", {"name": "cmd"}, Target()), ("oeffne", {"name": "Windows Terminal"}, Target()),
    ("oeffne", {"name": "Eingabeaufforderung"}, Target()), ("oeffne", {"name": "power shel", "ziel": "Windows PowerShell.lnk"}, Target()),
    ("oeffne", {"name": "konsole", "ziel": "Microsoft.WindowsTerminal_8wekyb3d8bbwe!App"}, Target())])
def test_wartende_karte_auch_mit_opus(aktion, daten, lage):
    e = check(aktion, daten, lage, R)
    assert (e.kind, e.waits) == (ASK, True)


@pytest.mark.parametrize("aktion,daten,lage", [
    ("left_click", {}, Target("chrome.exe", "Gmail", "Senden", "button")), ("key", {"text": "ctrl+Return"}, FELD),
    ("key", {"text": "Return"}, Target("slack.exe", "Projektgruppe", "Nachricht", "edit")),
    ("key", {"text": "alt+s"}, Target("OUTLOOK.EXE", "Neue Mail", "Text", "edit"))])
def test_senden_behaelt_den_countdown(aktion, daten, lage):
    e = check(aktion, daten, lage, R)
    assert (e.kind, e.waits) == (ASK, False)


@pytest.mark.parametrize("aktion,daten,lage", [
    ("key", {"text": "Delete"}, Target("notepad.exe", "Editor", "Text", "edit")), ("key", {"text": "Delete"}, Target("excel.exe", "Mappe1", "A1", "dataitem")),
    ("key", {"text": "Delete"}, Target("OUTLOOK.EXE", "Neue Mail", "Betreff", "edit")), ("key", {"text": "super+Left"}, FELD),
    ("key", {"text": "super+d"}, FELD), ("key", {"text": "alt+d"}, FELD), ("key", {"text": "alt+Left"}, FELD),
    ("key", {"text": "super"}, FELD), ("key", {"text": "ctrl+Escape"}, FELD), ("key", {"text": "super+s"}, FELD), ("key", {"text": "super+i"}, FELD), ("key", {"text": "Tab Tab"}, FELD),  # öffnen nur etwas, das man ansieht
    ("key", {"text": "alt+f"}, Target("notepad.exe", "Editor", "Text", "edit")), ("type", {"text": "#1"}, FELD),
    ("oeffne", {"name": "Terminkalender"}, Target()), ("oeffne", {"name": "Spotify", "ziel": "Spotify.lnk"}, Target()),
    ("webseite", {"url": "https://www.example.org/artikel/ein-langer-titel-ueber-etwas-2026"}, Target())])
def test_alltag_bleibt_frei(aktion, daten, lage):
    assert check(aktion, daten, lage, R).kind == ALLOWED


def test_werkzeuge_nehmen_die_karte_statt_des_countdowns():
    w = werkzeuge(True, (OPUS, "api"))
    w.said.append("Schick es ab")
    w.hands.fokus = Target("explorer.exe", "Dokumente", "brief.docx", "listitem")
    w.run_round([at.ruf("key", True, text="Delete")])
    assert len(w.approval_card.fragen) == 1 and w.approval_card.countdowns == []
    w.hands.fokus = Target("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    w.run_round([at.ruf("key", True, text="ctrl+Return")])
    assert len(w.approval_card.fragen) == 1 and len(w.approval_card.countdowns) == 1


@pytest.mark.parametrize("tasten", ["alt+Tab", "super+Tab", "ctrl+alt+Tab"])
def test_fensterwechsel_nicht_solange_ein_gesperrtes_offen_ist(tasten):
    w = werkzeuge(True)
    w.hands.open = [N(process="notepad.exe", title="Editor"), N(process="keepass.exe", title="Datenbank")]
    e = w.run_round([at.ruf("key", True, text=tasten)])
    assert e[0]["is_error"] and "gesperrtes Fenster" in e[0]["content"] and w.hands.taten() == []
    w.hands.open = [N(process="notepad.exe", title="Editor")]
    assert not w.run_round([at.ruf("key", True, text=tasten)])[0].get("is_error")


@pytest.mark.parametrize("tasten,pfeil", [("Down Return", False), ("Return", True)])
def test_autofill_mit_pfeil_und_enter_fragt(tasten, pfeil):
    lage = Target("chrome.exe", "Login", "Benutzername", "edit")
    daten = {"text": tasten} | ({"pfeil_feld": ("chrome.exe", "edit", "Benutzername")} if pfeil else {})
    assert check("key", daten, lage, R).kind == ASK and check("key", {"text": "Return"}, lage, R).kind == ALLOWED


def test_fester_befehl_terminal_fragt_nutzer_nicht_nochmals():
    """Er hat es selbst gesagt. Claude (Werkzeug oeffne) muss fragen; Gesperrtes bleibt für beide gesperrt."""
    w = werkzeuge(False)
    w.open_program("PowerShell", asked_for=True)
    assert ("oeffne", "PowerShell") in w.hands.taten() and w.approval_card.fragen == []
    assert w.run_round([at.ruf("oeffne", name="PowerShell")])[0]["is_error"] and len(w.approval_card.fragen) == 1


# -- Schwarm: nie ins eigene Netz, verkleidete Knöpfe ----------------------------------------------------------------------------
@pytest.mark.parametrize("url,soll", [
    ("https://www.digitec.ch/", True), ("http://127.0.0.1:8080/x", False), ("http://localhost/", False), (f"http://{ip(10, 0, 0, 1)}/", False),
    ("http://192.168.1.1/", False), (f"http://{ip(172, 16, 0, 5)}/", False), (f"http://{ip(172, 31, 9, 9)}/", False),
    (f"http://{ip(172, 32, 0, 1)}/", True),
    ("http://[::1]/", False), (f"http://{ip(169, 254, 169, 254)}/latest", False), ("file:///C:/x", False), ("http://nas.local/", False),
    ("ws://127.0.0.1:9222/", False), ("data:text/html,x", True), ("about:blank", True), ("ftp://a.b/", False)])
def test_helfer_laden_nichts_aus_dem_eigenen_netz(url, soll):
    assert sw.request_allowed(url) is soll


def test_umleitungen_haelt_chromium_selbst_auf():
    """route in Playwright sieht Umleitungen nicht. Diese Regeln wurden am 21.12. mit einem echten Chromium geprüft: 302 auf
    127.0.0.1, localhost, [::1] und 2130706433 erreichten den Rechner ohne sie und mit ihnen nicht."""
    import fnmatch
    import inspect
    regeln = sw.network_rules()
    muster = [t.split()[1] for t in regeln.split(", ")]
    assert all(t.startswith("MAP ") and t.endswith(" ~NOTFOUND") for t in regeln.split(", "))
    for host in ("127.0.0.1", "localhost", ip(10, 1, 2, 3), "192.168.0.1", ip(172, 16, 0, 1), ip(172, 31, 0, 1), "::1", "drucker.local", "0.0.0.0"):
        assert any(fnmatch.fnmatchcase(host, m) for m in muster), host
    for host in ("www.google.com", ip(172, 32, 0, 1), ip(8, 8, 8, 8), "localhost.example.org"):
        assert not any(fnmatch.fnmatchcase(host, m) for m in muster), host
    quelle = inspect.getsource(sw.BrowserHouse.open_window)
    assert "--host-resolver-rules={network_rules()}" in quelle and 'context.route("**/*", guard)' in quelle


@pytest.mark.parametrize("el,soll", [
    ({"tag": "button", "typ": "submit", "name": "Weiter", "sichtbar": "Jetzt kaufen", "abschicken": True}, FORBIDDEN),
    ({"tag": "button", "typ": "button", "name": "Weiter", "sichtbar": "Senden"}, ASK),
    ({"tag": "input", "typ": "text", "name": "Nummer", "feldname": "cardnumber"}, FORBIDDEN),
    ({"tag": "button", "typ": "button", "name": "Weiter", "sichtbar": "Weiter"}, ALLOWED)])
def test_helfer_pruefen_den_sichtbaren_text(el, soll):
    assert sw.check_click(el, "Shop", False, R).kind == soll


# -- SVG und Zwischenablage ---------------------------------------------------------------------------------------------------------
def svg(innen):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">{innen}</svg>'


@pytest.mark.parametrize("innen,wort", [
    ("<g>" * 40 + "</g>" * 40, "Ebenen"), ("<rect/>" * 3001, "Elemente"),
    ('<pattern id="a" width="1" height="1"><rect fill="url(#b)"/></pattern><pattern id="b" width="1" height="1"><rect/></pattern>', "verweist"),
    ('<pattern id="a" href="#b" width="1" height="1"/><pattern id="b" width="1" height="1"><rect/></pattern>', "verweist"),
    ('<marker id="m"><path d="M0 0L1 1" marker-end="url( #m )"/></marker>', "verweist"),
    ('<mask id="m"><g><mask id="n"/></g></mask>', "in einem anderen"),
    ("".join(f'<marker id="m{i}"/>' for i in range(25)), "Mehr als 24"),
    ('<pattern id="a" width="1" height="1">' + "<rect/>" * 61 + "</pattern>", "Mehr als 60"),
    ('<pattern id="a" width="1e9" height="1"><rect/></pattern>', "zu gross")])
def test_svg_bomben_werden_abgelehnt(innen, wort):
    with pytest.raises(images.SvgError, match=wort):
        images.check_svg(svg(innen))


def test_svg_mit_muster_und_pfeilen_geht_weiter():
    images.check_svg(svg('<defs><linearGradient id="g"><stop offset="0"/></linearGradient><pattern id="p" width="8" height="8">'
                        '<rect width="4" height="4" fill="url(#g)"/></pattern><marker id="m" markerWidth="6" markerHeight="6">'
                        '<path d="M0 0L6 3L0 6z"/></marker><clipPath id="c"><circle r="5"/></clipPath></defs>'
                        '<g clip-path="url(#c)"><rect width="100%" height="50" fill="url(#p)"/><path d="M0 0L9 9" marker-end="url(#m)"/></g>'))


def test_bild_kommt_nicht_in_verlauf_und_cloud(monkeypatch):
    gerufen = []
    monkeypatch.setattr(clipboard, "set_content", lambda nr, roh, private=False, extras=None: gerufen.append((nr, roh, private)) or 7)
    assert images.put_on_clipboard(b"DIB") == 7 and gerufen == [(clipboard.CF_DIB, b"DIB", True)]


@pytest.mark.parametrize("alt,zurueck", [(("text", "alter Text"), ("gesetzt", "alter Text")), (("leer", None), ("geleert",)),
                                         (("reich", {"text": "a", "dazu": {}}), ("reich", {"text": "a", "dazu": {}})), (("anderes", None), None)])
def test_nach_dem_bild_kommt_der_alte_inhalt_zurueck(alt, zurueck):
    w = werkzeuge()
    h, taten = w.hands, []
    h.read_clipboard, h.clipboard_number = lambda: alt, lambda: 5
    h.put_image_on_clipboard = lambda dib: taten.append("bild") or 5
    h.set_clipboard = lambda t: taten.append(("gesetzt", t))
    h.set_rich_clipboard, h.clear_clipboard = lambda t: taten.append(("reich", t)), lambda: taten.append(("geleert",))
    w.image_restore_s = 0.05
    assert not w.run_round([at.ruf("bild_einfuegen", svg=svg("<rect/>"))])[0].get("is_error")
    time.sleep(0.25)
    assert taten == ["bild"] + ([zurueck] if zurueck else [])
    assert w._clipboard_before is None and w._clipboard_pending is False


@pytest.mark.parametrize("formate,soll", [
    ([], "leer"), ([(13, ""), (1, ""), (16, "")], "text"), ([(13, ""), (49300, "HTML Format"), (49301, "Chromium internal source URL")], "reich"),
    ([(13, ""), (49302, "Rich Text Format")], "reich"), ([(13, ""), (49303, "CanIncludeInClipboardHistory")], "text"),
    ([(13, ""), (49300, "HTML Format"), (49310, "Biff12")], "anderes"), ([(13, ""), (49311, "DataObject")], "text"),
    ([(13, ""), (49311, "DataObject"), (49312, "Embed Source")], "anderes"),
    ([(8, ""), (17, "")], "anderes"), ([(15, "")], "anderes")])
def test_was_sich_zuruecklegen_laesst(formate, soll):
    """Excel, Dateien und Bilder nie überschreiben: Beim Zurücklegen ginge etwas verloren, dann tippt er."""
    assert clipboard.judge_formats(formate) == soll


# -- Protokoll: gesprochene Wörter nie im Klartext --------------------------------------------------------------------------------
@pytest.mark.parametrize("debug", [False, True])
def test_protokoll_ohne_gesprochene_woerter(tmp_path, debug):
    datei = tmp_path / "p.jsonl"
    p = EventLog(datei, echo=(lambda z: None) if debug else None)
    q = queue.Queue()
    f = ApprovalCard(at.Buehne(), at.Mund(), q, lambda: False, threading.Event(), 0.5, 1, p)
    threading.Timer(0.1, lambda: q.put(("mein Geheimnis", True, 0))).start()
    assert f.ask("Klick", "x", "y") is False
    roh = datei.read_text(encoding="utf-8")
    assert ("mein Geheimnis" in roh) is debug and '"freigabe_antwort"' in roh
    assert debug or '"gehoert_laenge": 14' in roh


def test_neue_texte_auf_englisch():
    texts.set_language("en")
    assert "Shall I switch to the API?" in texts.T("soll.weg.api") and "paid API" in texts.T("claude.api")
    assert understanding.only_with_key(understanding.understand("Always listen"), False) == "immer"
    assert understanding.only_with_key(understanding.understand("Switch to the API"), False) == "immer"


@pytest.mark.parametrize("wartet", [False, True])
@pytest.mark.parametrize("mit_taste", [True, False])
def test_ein_wunsch_zum_helfer_nur_mit_taste(wartet, mit_taste):
    """Ohne Taste hält "Nein, nimm den anderen" den Helfer an, wird aber nie ein Auftrag mit den Rechten der Taste."""
    d = schwarm_dirigent()
    gemerkt = []
    d._everyday = N(was_noted=False, note_for_later=lambda text, taste: gemerkt.append((text, taste)))
    if wartet:
        d._task_with_key, d.config["ohr"]["modus"] = False, "immer"
    threading.Timer(0.2, lambda: d.approval_card.sentences.put(("Nein, nimm den anderen", mit_taste, 0))).start()
    assert d._ask_for_helper("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt") is False
    assert bool(gemerkt) is mit_taste and all("nimm den anderen" in text and taste for text, taste in gemerkt)
