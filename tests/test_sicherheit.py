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
from dirigent import ablage, bild, konfig, texte, weiche, windows  # noqa: E402
from dirigent import schwarm as sw  # noqa: E402
from dirigent import werkzeuge as werkzeugmodul  # noqa: E402
from dirigent.freigabe import Freigabe  # noqa: E402
from dirigent.pfoertner import ERLAUBT, FRAGEN, VERBOTEN, Lage, gesperrt, pruefe  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Gestoppt, Werkzeuge  # noqa: E402

import dirigent.__main__ as haupt  # noqa: E402

R = konfig.lies().regeln
OPUS = "claude-opus-5-5"
KARTE = "4111 1111 1111 1111"  # Testnummer der Kartenanbieter
FELD = Lage("chrome.exe", "Kontakt", "Betreff", "edit")
PASSWORT = Lage("chrome.exe", "Login", "Passwort", "edit", True)
KARTENFELD = Lage("chrome.exe", "Shop", "Kartennummer", "edit")
ADRESSE = Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit")


def ip(*teile):
    """Eine Zahlenadresse, ohne dass sie hier als solche steht (die Suche nach Persönlichem meldet sonst jede)."""
    return ".".join(map(str, teile))


def adresse(wert, name="Adress- und Suchleiste", prozess="chrome.exe"):
    return Lage(prozess, "Neuer Tab", name, "edit", wert=wert)


# -- Mausbewegung bricht den Countdown ab, auch wenn er die Maus noch nie bewegt hat --------------------------------------
class EchteHand(windows.Hand):
    """windows.Hand mit einem Zeiger aus dem Test statt GetCursorPos."""

    def __init__(self):
        super().__init__("rctrl", "pause", sprechtaste=lambda: False)
        self.ort = (100, 100)

    def cursor(self):
        return self.ort


def werkzeuge_mit_hand(countdown_s=1.0, antwort_nach=None):
    hand, h, stopp, b, m = EchteHand(), at.Haende(), threading.Event(), at.Buehne(), at.Mund()
    h.uebernommen, h.loslassen, h.maus_merken, h.bewegt_vor = hand.uebernommen, hand.loslassen, hand.maus_merken, hand.bewegt_vor
    f = Freigabe(b, m, queue.Queue(), lambda: False, stopp, 1, 1, Protokoll(None), countdown_s=countdown_s)
    w = Werkzeuge(h, at.Augen(), b, m, f, R, Protokoll(None), stopp)
    w.gehirn = lambda: (OPUS, "api")
    w.gesagt.append("Schick die Mail ab")
    w.neues_bild()
    return w, hand, h


def test_die_maus_haelt_den_countdown_an_auch_ohne_vorherigen_klick():
    """Mail nur mit der Tastatur geschrieben: Strg+Enter zählt herunter, eine Mausbewegung muss das anhalten. Seit dem 24.12.2026 ist sie kein Nein und kein Stopp: Die Karte wartet auf sein Ja, und der
    Auftrag geht weiter. Kommt keines, geht nichts hinaus."""
    w, hand, h = werkzeuge_mit_hand(3)
    h.fokus = Lage("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    hand.loslassen()  # wie beim Beginn jedes Auftrags
    threading.Timer(0.2, lambda: setattr(hand, "ort", (400, 100))).start()
    t = time.monotonic()
    e = w.runde([at.ruf("key", True, text="ctrl+Return")])[0]
    assert 1.0 < time.monotonic() - t < 2.0 and h.taten() == [] and e["is_error"] and "nicht geantwortet" in e["content"] and w.freigabe.gewartet and not w.stopp.is_set()


def test_ohne_bewegung_laeuft_der_countdown_ab_und_zittern_zaehlt_nicht():
    w, hand, h = werkzeuge_mit_hand(1)
    h.fokus = Lage("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    threading.Timer(0.2, lambda: setattr(hand, "ort", (110, 95))).start()
    assert not w.runde([at.ruf("key", True, text="ctrl+Return")])[0].get("is_error")
    assert h.taten() == [("taste", "ctrl+Return", 1)]


@pytest.fixture
def schnell(monkeypatch):
    for name, s in (("MAUS_RUHE_S", 0.2), ("MAUS_WARTE_S", 1.0), ("MAUS_PAUSE_S", 0.3), ("MAUS_GEDULD_S", 1.0)):
        monkeypatch.setattr(werkzeugmodul, name, s, raising=False)


def wandert(hand, sekunden):
    """Der Nutzer bewegt die Maus so lange."""
    ende = time.monotonic() + sekunden

    def lauf():
        while time.monotonic() < ende:
            hand.ort = (hand.ort[0] + 40, hand.ort[1])
            time.sleep(0.02)
    threading.Thread(target=lauf, daemon=True).start()
    time.sleep(0.05)


TIPPE, KLICKE = at.ruf("type", True, text="Welt"), at.ruf("left_click", True, coordinate=[50, 50])


@pytest.mark.parametrize("ruf", [TIPPE, KLICKE])
def test_zwischen_zwei_handlungen_wartet_er_bis_die_maus_ruht(schnell, ruf):
    """Solange er nur denkt, bricht eine Bewegung nichts ab. Bis v7 hielt er beim nächsten Schritt an."""
    w, hand, h = werkzeuge_mit_hand()
    hand.loslassen()
    w.runde([at.ruf("type", True, text="Hallo")])
    wandert(hand, 0.2)
    t = time.monotonic()
    assert not w.runde([ruf])[0].get("is_error") and len(h.taten()) == 2
    assert time.monotonic() - t >= 0.3 and w.mund.gesagt == [] and w.fremdzeit() > 0.2


def test_braucht_er_die_maus_nimmt_er_sie_nie_aus_der_hand(schnell):
    """Und beendet ist deswegen nichts (test_maus_pause.py)."""
    w, hand, h = werkzeuge_mit_hand()
    w.runde([at.ruf("fenster_liste")])
    hand.bewegt_vor()
    wandert(hand, 3.0)
    for gesagt in ([], [texte.T("maus.brauche")]):
        w._geklemmt = None
        assert "arbeitet gerade selbst mit Maus" in w.runde([KLICKE])[0]["content"][0]["text"] and h.taten() == [] and w.mund.gesagt == gesagt


@pytest.mark.parametrize("art, ruf", [("tippe", TIPPE), ("klick", KLICKE)])
def test_greift_er_waehrend_einer_handlung_zu_laesst_er_sofort_los(schnell, art, ruf):
    """Das bleibt: beim Tippen und beim Klicken. Nur der Auftrag endet deswegen nicht mehr, und danach kommt nichts mehr, bevor Claude neu hingesehen hat."""
    w, hand, h = werkzeuge_mit_hand()
    echt = getattr(h, art)

    def zugriff(*a):
        hand.ort = (900, 900)
        return echt(*a)
    setattr(h, art, zugriff)
    w.runde([ruf, at.ruf("key", True, text="Return")])
    assert [x[0] for x in h.taten()] == (["left_click"] if art == "klick" else []) and not w.stopp.is_set()


def test_nach_der_karte_wartet_er_bis_die_hand_von_der_maus_ist(schnell):
    w, hand, h = werkzeuge_mit_hand()
    h.fokus = Lage("explorer.exe", "Dokumente", "brief.docx", "listitem")
    w.freigabe = at.Freigabe(True)
    w.freigabe.frage = lambda *a: (wandert(hand, 0.2), True)[1]  # er liest sie und bewegt dabei die Maus
    hand.bewegt_vor()
    t = time.monotonic()
    assert not w.runde([at.ruf("key", True, text="Delete")])[0].get("is_error")
    assert time.monotonic() - t >= 0.3 and h.taten() == [("taste", "Delete", 1)]


def test_eigene_bewegung_und_zittern_sind_nie_der_nutzer(monkeypatch):
    hand = EchteHand()
    monkeypatch.setattr(hand, "_bewege", lambda x, y: setattr(hand, "ort", (x, y)))
    assert hand.bewegt_vor() > 1000
    hand.bewege(700, 300)
    assert hand.bewegt_vor() > 1000
    for hand.ort in ((702, 301), (699, 303)):
        assert hand.bewegt_vor() > 1000
    hand.ort = (710, 300)
    assert hand.bewegt_vor() < 0.5


def test_stopp_gibt_die_maus_mitten_im_ziehen_frei(monkeypatch):
    """loslassen kommt dann aus einem anderen Faden: Das Ziehen endet sauber, statt mit einem Programmfehler."""
    from types import SimpleNamespace as N
    from dirigent import windows as w
    maus = [(0, 0)]
    hand = w.Hand("rshift", "pause", sprechtaste=lambda: False)
    gesendet = []

    def sende(liste):
        gesendet.extend(e.u.mi.dwFlags for e in liste if e.type == 0)

    def bewege(x, y):
        maus[0] = (x, y)
        hand.zuletzt = None if x > 50 else (x, y)
    monkeypatch.setattr(w, "_sende", sende)
    monkeypatch.setattr(w, "user32", N(), raising=False)
    monkeypatch.setattr(hand, "cursor", lambda: maus[0])
    monkeypatch.setattr(hand, "bewege", bewege)
    hand.ziehe(0, 0, 120, 0)
    assert gesendet == [2, 4]  # Taste runter und wieder hoch


@pytest.mark.parametrize("zugriff", [False, True])
def test_greift_er_beim_ziehen_zu_faellt_nichts(monkeypatch, zugriff):
    """Bis v7 zog er weiter bis zum Ziel. Jetzt Escape, solange die Taste der Maus noch unten ist: Der Explorer lässt die Datei, wo sie war."""
    hand, gesendet, schritte = EchteHand(), [], []

    def bewege(x, y):
        hand.ort = hand.zuletzt = (x, y)
        schritte.append(x)

    def schlafe(s):
        if zugriff and len(schritte) == 6:
            hand.ort = (hand.ort[0], hand.ort[1] + 9)
    monkeypatch.setattr(hand, "_bewege", bewege)
    monkeypatch.setattr(windows, "time", N(sleep=schlafe, monotonic=time.monotonic))
    monkeypatch.setattr(windows, "_sende", gesendet.extend)
    monkeypatch.setattr(windows, "_maus", lambda f, *a, **k: {2: "ab", 4: "auf"}[f])
    monkeypatch.setattr(windows, "_taste", lambda c, hoch=False: f"{c}{'-' if hoch else '+'}")
    with pytest.raises(OSError) if zugriff else contextlib.nullcontext():
        hand.ziehe(0, 0, 120, 0)
    assert gesendet == (["ab", "27+", "27-", "auf"] if zugriff else ["ab", "auf"]) and len(schritte) == (6 if zugriff else 13)
    assert hand.uebernommen() is zugriff
    hand.loslassen()
    assert not hand.uebernommen()


def test_ohne_tippen_und_klicken_darf_die_maus_sich_bewegen():
    """Er öffnet nur etwas oder liest: Die Maus gehört dem Nutzer, das ist keine Übernahme."""
    w, hand, h = werkzeuge_mit_hand()
    hand.loslassen()
    w.runde([at.ruf("fenster_liste")])
    hand.ort = (900, 900)
    assert not w.runde([at.ruf("fenster_liste")])[0].get("is_error")


# -- Countdown von 1 Sekunde für die Helfer: Maus frei, dafür Escape, Sprechtaste und Pause -----------------------------
def schwarm_dirigent(**quellen):
    d = twc.dirigent(False)
    d.stopp, d.hand = threading.Event(), EchteHand()
    d.freigabe = Freigabe(d.buehne, d.mund, queue.Queue(), quellen.get("taste", lambda: False), d.stopp, 1, 1, Protokoll(None),
                          esc=quellen.get("esc", lambda: False))
    d._auftrag_mit_taste, d._zuletzt_da = True, time.monotonic()  # eben mit Taste gesprochen, er ist da
    return d


def nach(s):
    start = time.monotonic()
    return lambda: time.monotonic() - start > s


@pytest.mark.parametrize("wie,soll", [("nichts", True), ("maus", True), ("esc", False), ("taste", False), ("pause", False)])
def test_schwarm_countdown_abbrechen(wie, soll):
    d = schwarm_dirigent(**({wie: nach(0.3)} if wie in ("esc", "taste") else {}))
    if wie == "maus":
        threading.Timer(0.3, lambda: setattr(d.hand, "ort", (900, 900))).start()
    if wie == "pause":
        threading.Timer(0.3, d.stopp.set).start()  # so setzt die Tastenschleife den Notstopp
    t = time.monotonic()
    assert d._schwarm_frage("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt") is soll
    assert (time.monotonic() - t >= 1.0) if soll else (time.monotonic() - t < 0.8)


def test_schwarm_im_modus_immer_ohne_taste_wartet_auf_das_ja():
    d = schwarm_dirigent()
    d.k["ohr"]["modus"], d._auftrag_mit_taste, d.freigabe = "immer", False, at.Freigabe(True)
    d._schwarm_frage("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt")
    assert len(d.freigabe.fragen) == 1 and d.freigabe.countdowns == []


def test_kurz_getippte_pause_taste_haelt_an():
    """Die Pause-Taste ist oft schon wieder oben, bevor die Schleife hinsieht: getippt() fragt auch danach."""
    d = twc.dirigent()
    zeilen, tipps, blicke = [], iter([True, False, True]), []  # der erste Blick räumt weg, was vor dem Start gedrückt war

    class Sprechtaste:
        klemmt, seit = False, None

        def __call__(self):
            blicke.append(1)
            if zeilen or len(blicke) > 20:  # so endet die Schleife im Test, auch wenn der Notstopp nie kommt
                raise KeyboardInterrupt
            return False
    d.w = N(gedrueckt=lambda t: False, getippt=lambda t: next(tipps, False), vollbild_spiel=lambda: False)
    d.notstopp, d.sprechtaste = lambda: zeilen.append("stopp"), Sprechtaste()
    d.mausweg = N(fertige=lambda: [], unten=False, an=lambda: None, aus=lambda: None)
    d.hand = N(blick=lambda: gesehen.append(1))
    gesehen = []
    with pytest.raises(KeyboardInterrupt):
        d._tasten()
    assert zeilen == ["stopp"] and gesehen  # und bei jedem Blick auch auf die Maus


# -- Weckwort: was nur mit Sprechtaste, getippt oder im Menü geht ----------------------------------------------------------
IMMER_GESPERRT = ["Hör immer zu", "Schalte auf API", "Schwarm über die API", "Zahlwörter-Sperre aus", "Schalte auf API und Opus"]
EINSTELLUNG = ["Videomodus an", "Nimm Opus", "Schalte auf Abo", "Denk ab jetzt immer gründlich", "Schwarm mit Opus", "Arbeite auf dem linken Bildschirm",
               "Switch to English", "Nimm Haiku"]
FREI = ["Nur noch auf das Weckwort", "Zahlwörter-Sperre an", "Stoppuhr an", "Wisch weg", "Schlaf", "Denk gründlich"]


def weck_dirigent(nur_taste):
    d = twc.dirigent()
    d.k["freigabe"]["einstellungen_nur_mit_taste"] = nur_taste
    d.befehle, d.auftraege = [], []
    d.fest = lambda b: d.befehle.append(b) or True
    d.auftrag = lambda text, befehl=None, markierung=None: d.auftraege.append((text, befehl))
    d.haende = N(finde_fenster=lambda n: N(hwnd=1, prozess="paint.exe", titel="Paint") if n == "paint" else None)
    return d


@pytest.mark.parametrize("nur_taste", [True, False])
@pytest.mark.parametrize("satz", IMMER_GESPERRT)
def test_weckwort_schaltet_nie_auf_api_oder_immer(satz, nur_taste):
    d = weck_dirigent(nur_taste)
    d.satz(f"Dirigent, {satz}", False)
    assert d.befehle == [] and d.auftraege == [] and "Soll ich" in d.mund.gesagt[-1] and d.buehne.post[-1]["art"] == "karte"  # auch nicht an Claude weitergereicht: Er fragt, und ein Klick genügt
    d.satz("Dirigent, ja", False)
    assert d.befehle == [] and d.auftraege == []  # gesprochen genügt das Ja nie
    d.satz(satz, True)
    assert len(d.befehle) + len(d.auftraege) == 1


@pytest.mark.parametrize("satz", EINSTELLUNG + ["Schliesse Paint"])
def test_einstellungen_und_schliessen_je_nach_einstellung(satz):
    d = weck_dirigent(True)
    d.satz(f"Dirigent, {satz}", False)
    assert d.befehle == [] and d.auftraege == [] and "Soll ich das tun?" in d.mund.gesagt[-1]  # er fragt nach, statt es zu tun
    d.satz(satz, True)
    assert len(d.befehle) + len(d.auftraege) == 1
    d = weck_dirigent(False)  # beim Nutzer: geht weiter über das Weckwort
    d.satz(f"Dirigent, {satz}", False)
    assert len(d.befehle) + len(d.auftraege) == 1 and d.mund.gesagt == []


@pytest.mark.parametrize("satz", FREI)
def test_was_nur_sicherer_macht_geht_immer_ueber_das_weckwort(satz):
    d = weck_dirigent(True)
    d.satz(f"Dirigent, {satz}", False)
    assert len(d.befehle) == 1


def test_nach_dem_weckwort_allein_gilt_dasselbe():
    d = weck_dirigent(False)
    d.satz("Dirigent", False)
    d.satz("Hör immer zu", False)
    assert d.befehle == [] and "Soll ich ab jetzt immer zuhören" in d.mund.gesagt[-1]


@pytest.mark.parametrize("satz,mit_taste,soll", [("Dirigent, alles beenden", False, None), ("Alles beenden", True, "alles"),
                                                 ("Dirigent, beende dich", False, "dirigent")])
def test_alles_beenden_nur_mit_taste(satz, mit_taste, soll):
    d = weck_dirigent(False)
    beendet = []
    d.beenden = beendet.append
    d.satz(satz, mit_taste)
    if soll == "dirigent":  # er fragt zuerst, ob nur ihn oder alles (test_beenden.py)
        assert beendet == [] and d.mund.gesagt[-1] == "Nur mich, oder alles?"
        d.satz("Dirigent, nur dich", mit_taste)
    assert beendet == ([soll] if soll else []) and (soll or "Soll ich alles beenden" in d.mund.gesagt[-1])


def test_einstellung_nur_false_schaltet_ab():
    f = konfig.einstellungen_nur_mit_taste
    assert f({}) and f({"freigabe": {"einstellungen_nur_mit_taste": "false"}}) and f({"freigabe": 3})
    assert f({"freigabe": {"einstellungen_nur_mit_taste": False}}) is False


# -- Claude stellt auf die bezahlte API um: Der Nutzer sieht und hört es -------------------------------------------------------
def test_claude_stellt_auf_die_api_um_und_es_wird_gesagt(tmp_path, monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: N(kw=kw)))
    d = tos.dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: "sk-x" if name == "anthropic" else None)
    assert d.claude_stellt_um("weg", "api") == "Ab jetzt über die API mit Guthaben."  # nicht eingeschränkt
    assert d.weg == "api" and any("bezahlte API" in s for s in d.mund.gesagt)
    assert any("bezahlte API" in str(p.get("text")) for p in d.buehne.post) and d._api_hinweis is True
    assert "Claude stellt um" in capsys.readouterr().out
    d.mund.gesagt.clear()
    d.claude_stellt_um("modell", "opus")  # ohne Kostenwechsel: in der Blase, nicht laut
    assert d.mund.gesagt == [] and "Claude stellt um" in d.buehne.post[-1]["text"]


def test_hauptprogramm_gibt_claude_die_sichtbare_fassung():
    quelle = (konfig.WURZEL / "dirigent" / "__main__.py").read_text(encoding="utf-8")
    assert "self.werkzeuge.einstellen, self.werkzeuge.ordner_tut = self.claude_stellt_um, self.claude_ordner" in quelle and "claude.api_kurz" in quelle


# -- Zweites Konto: fehlt sein Schlüssel, nie still das private ------------------------------------------------------------
def test_konto_wechsel_auf_dem_abo_nimmt_nicht_den_privaten_schluessel_mit(tmp_path, monkeypatch):
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: N(kw=kw)))
    d = tos.dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: "sk-privat" if name == "anthropic" else None)
    monkeypatch.setattr(Path, "exists", lambda self: True)  # der Ordner ~/.claude-... ist da
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    assert d.api_bereit() and d.klient.kw["api_key"] == "sk-privat"
    d.einstellen("konto", konfig.ZWEITKONTO)
    assert d.klient is None and d.wege["api"].klient is None
    assert "fehlt der Schlüssel" in d.einstellen("weg", "api") and d.weg == "abo"
    assert any(haupt.ZWEIT in z for z in gesagt)  # und welcher fehlt
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: None)  # sonst nähmen die Helfer das Abo dieses Kontos
    assert "fehlt der Schlüssel" in d.schwarm("Vergleiche", 2) and d._leiter.auftraege == []


# -- Einfügen, Verlauf, Passwort- und Kartenfelder ------------------------------------------------------------------------
@pytest.mark.parametrize("aktion,daten,lage,soll", [
    ("key", {"text": "super+v"}, FELD, VERBOTEN), ("hold_key", {"text": "win+v"}, Lage("notepad.exe"), VERBOTEN),
    ("key", {"text": "a super+v"}, Lage("notepad.exe"), VERBOTEN),
    ("left_click", {}, Lage("TextInputHost.exe", "Windows-Eingabeerfahrung", "geheim123", "listitem"), VERBOTEN),
    ("key", {"text": "ctrl+v"}, PASSWORT, VERBOTEN), ("key", {"text": "shift+insert"}, PASSWORT, VERBOTEN),
    ("key", {"text": "shift+insert"}, KARTENFELD, VERBOTEN), ("key", {"text": "ctrl+v"}, FELD, ERLAUBT),
    *[(k, {}, lage, VERBOTEN) for lage in (PASSWORT, KARTENFELD, Lage("chrome.exe", "Bank", "IBAN", "edit"))
      for k in ("left_click", "right_click", "double_click", "left_click_drag")],
    ("left_click", {"feld": "geschuetzt"}, Lage("chrome.exe", "Login", "Einfügen", "menuitem"), VERBOTEN),
    ("left_click", {"feld": "geschuetzt"}, Lage("firefox.exe", "Login", "Paste", "menuitem"), VERBOTEN),
    ("left_click", {"feld": "geschuetzt"}, Lage("chrome.exe", "Login", "Paste as plain text", "menuitem"), VERBOTEN),
    ("left_click", {"feld": ""}, Lage("chrome.exe", "Seite", "Einfügen", "menuitem"), FRAGEN),
    ("left_click", {"feld": "frei"}, Lage("chrome.exe", "Seite", "Einfügen", "menuitem"), ERLAUBT),
    ("left_click", {"feld": "frei"}, Lage("winword.exe", "Brief", "Einfügen", "tabitem"), ERLAUBT),  # der Reiter in Word
    ("left_click", {"feld": "frei"}, Lage("chrome.exe", "", "anna.muster, \u2022\u2022\u2022\u2022\u2022\u2022\u2022\u2022", "listitem"), VERBOTEN),
    ("left_click", {"feld": "frei"}, Lage("chrome.exe", "", "Visa \u2022\u2022\u2022\u2022 1234, 12/29", "listitem"), VERBOTEN),
    ("left_click", {"feld": "frei"}, Lage("msedge.exe", "", "Use saved card", "menuitem"), VERBOTEN),
    ("left_click", {"feld": "geschuetzt"}, Lage("chrome.exe", "", "anna.muster", "listitem"), VERBOTEN),
    ("left_click", {"feld": "frei"}, Lage("chrome.exe", "Shop", "Zürich", "listitem"), ERLAUBT),
    ("left_click", {}, Lage("chrome.exe", "X", "···", "button"), ERLAUBT),  # Knopf "mehr", kein Passwort
])
def test_einfuegen_und_geschuetzte_felder(aktion, daten, lage, soll):
    assert pruefe(aktion, daten, lage, R).art == soll


def test_verlauf_der_zwischenablage_ist_gesperrt_auch_mit_alter_regeln_toml():
    alt = konfig.Regeln(**{n: getattr(R, n) for n in konfig.REGEL_LISTEN} | {"gesperrte_prozesse": ("bitwarden.exe",)})
    assert gesperrt("TextInputHost.exe", "", alt)


def werkzeuge(antwort=False, gehirn=None):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(antwort), R, Protokoll(None), at.stoppknopf())
    w.adresse_pause_s = 0
    w.neues_bild()
    if gehirn:
        w.gehirn = lambda: gehirn
    return w


def test_menue_einfuegen_nach_tab_ins_passwortfeld():
    """Tab führt ins Passwortfeld, dann "Einfügen" im Menü des Browsers: Das Menü selbst sagt nicht, wohin."""
    w = werkzeuge(True)
    w.haende.fokus = FELD
    orte = [FELD, PASSWORT]
    w.haende.lage_fokus = lambda: orte.pop(0) if len(orte) > 1 else orte[0]
    p = w.abbild.zum_schirm(50, 50)
    w.haende.unter[p] = Lage("chrome.exe", "Login", "Einfügen", "menuitem")
    assert not w.runde([at.ruf("key", True, text="Tab")])[0].get("is_error")
    e = w.runde([at.ruf("left_click", True, coordinate=[50, 50])])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"] and not [t for t in w.haende.taten() if t[0] == "left_click"]


# -- Der Verlauf der Zwischenablage auf Bildschirmfotos ---------------------------------------------------------------------------
def fenster(prozess, l=0, o=0, r=2560, u=1440, hwnd=7):
    return N(hwnd=hwnd, prozess=prozess, titel="", links=l, oben=o, rechts=r, unten=u, klein=False)


def test_verlauf_wird_schwarz_aber_nie_das_ganze_bild_auf_dauer():
    """TextInputHost hat auf manchen PCs immer ein durchsichtiges Fenster über den ganzen Bildschirm. Das darf nie jedes Bild
    schwarz machen: Gross gilt es nur kurz als offener Verlauf, klein (das Feld selbst) immer."""
    from dirigent.augen import Augen, schwarze_flaechen
    from dirigent.koordinaten import Abbild
    a, uhr = Abbild.von(0, 0, 2560, 1440), [1000.0]

    def augen(am_anfang):
        x = object.__new__(Augen)
        x.regeln, x.uhr, x._host_seit = R, lambda: uhr[0], {}
        x._host_am_anfang(am_anfang)
        return x
    flaechen = lambda x, *f: len(schwarze_flaechen(x._ohne_dauerhost(list(f), a), a, R))  # noqa: E731
    klein, gross = fenster("TextInputHost.exe", 100, 100, 500, 700), fenster("TextInputHost.exe", hwnd=8)
    x = augen([])
    assert flaechen(x, klein) == 1 and flaechen(x, gross) == 1
    uhr[0] += 31
    assert flaechen(x, gross) == 0 and flaechen(x, klein) == 1  # bleibt es so gross, ist es kein offener Verlauf
    assert flaechen(x) == 0 and flaechen(x, gross) == 1  # zu und wieder auf: neu
    assert flaechen(augen([gross]), gross) == 0  # war schon beim Start da
    assert flaechen(augen([gross]), fenster("keepass.exe")) == 1  # andere gesperrte Fenster bleiben immer schwarz


def test_sichtbarer_text_aus_den_kindern_mit_grenze(monkeypatch):
    from dirigent import uia

    class Kind:
        def __init__(self, name, *kinder):
            self.Name, self.kinder, self.naechstes = name, kinder, None
            for a, b in zip(kinder, kinder[1:]):
                a.naechstes = b
        def GetFirstChildControl(self): return self.kinder[0] if self.kinder else None
        def GetNextSiblingControl(self): return self.naechstes
    assert uia._sichtbar(Kind("Weiter", Kind("", Kind("Jetzt kaufen")), Kind("CHF 20"))) == "CHF 20 Jetzt kaufen"
    assert len(uia._sichtbar(Kind("x", *[Kind("wort") for _ in range(5000)])).split()) == 24


# -- Kartennummer und Adresse in Stücken -----------------------------------------------------------------------------------
@pytest.mark.parametrize("aufrufe", [
    [("type", "4111 1111"), ("type", "1111 1111")], [("type", "41111111"), ("key", "1 1 1 1 1 1 1 1")],
    [("type", "4111 1111x"), ("key", "BackSpace"), ("type", " 1111 1111")], [("key", "4 1 1 1 1 1 1 1 1 1 1 1 1 1 1 1")],
    [("key", "4"), ("key", "kp_1"), ("type", "11111111111111")]])
def test_kartennummer_in_stuecken(aufrufe):
    w = werkzeuge()
    w.haende.fokus = FELD
    for name, text in aufrufe[:-1]:
        assert not w.runde([at.ruf(name, True, text=text)])[0].get("is_error")
    e = w.runde([at.ruf(aufrufe[-1][0], True, text=aufrufe[-1][1])])
    assert e[0]["is_error"] and "Karten" in e[0]["content"]


def test_zahlen_in_verschiedenen_feldern_sind_keine_kartennummer():
    w = werkzeuge()
    for name, text in (("Telefon", "41111111"), ("PLZ", "11111111")):
        w.haende.fokus = Lage("chrome.exe", "Formular", name, "edit")
        assert not w.runde([at.ruf("type", True, text=text)])[0].get("is_error")


@pytest.mark.parametrize("wert,soll", [
    ("paypal.com", VERBOTEN), ("https://www.paypal.com/x", VERBOTEN), ("localhost:8080", VERBOTEN), ("192.168.1.1", VERBOTEN),
    ("http://127.0.0.1/", VERBOTEN), ("file:///C:/x", VERBOTEN), ("javascript:alert(1)", VERBOTEN), ("chrome://password-manager", VERBOTEN),
    ("boese.tld/?iban=ch93", FRAGEN), ("boese.tld/x#geheim", FRAGEN), ("ich:pw" + "@boese.tld", VERBOTEN), ("chrome://flags", FRAGEN),
    ("", FRAGEN), ("wetter bern morgen", ERLAUBT), ("https://www.google.com/search?q=x", ERLAUBT), ("wikipedia.org", ERLAUBT),
    ("python 3.12 neuerungen", ERLAUBT), ("2024", ERLAUBT)])
def test_enter_in_der_adresszeile_prueft_wie_webseite(wert, soll):
    assert pruefe("key", {"text": "Return"}, adresse(wert), R).art == soll
    assert pruefe("key", {"text": "Return"}, adresse(wert, "Address and search bar", "msedge.exe"), R).art == soll


def test_gesperrte_seite_in_stuecken_getippt():
    w = werkzeuge()
    w.haende.fokus = ADRESSE
    assert not w.runde([at.ruf("key", True, text="ctrl+l")])[0].get("is_error")
    assert not w.runde([at.ruf("type", True, text="paypal.")])[0].get("is_error")
    e = w.runde([at.ruf("type", True, text="com\n")])
    assert e[0]["is_error"] and "gesperrte Seite" in e[0]["content"]


def test_gesperrte_seite_schon_beim_zweiten_stueck_nicht_erst_beim_enter():
    daten = {"text": "com", "davor": (("chrome.exe", "edit", ADRESSE.element), "www.paypal.")}
    assert pruefe("type", daten, ADRESSE, R).art == VERBOTEN and pruefe("type", {"text": "com"}, ADRESSE, R).art == ERLAUBT


def test_adresse_mit_enter_in_einem_aufruf_prueft_was_wirklich_dasteht():
    """Der Browser ergänzt "pay" zu "paypal.com": Enter sieht den Inhalt des Feldes, nicht nur das Getippte."""
    w = werkzeuge()
    w.haende.fokus = ADRESSE
    tippe = w.haende.tippe

    def tippen(text, halt):
        tippe(text, halt)
        w.haende.fokus = adresse("paypal.com")
    w.haende.tippe = tippen
    e = w.runde([at.ruf("type", True, text="pay\n")])
    assert e[0]["is_error"] and w.haende.taten() == [("tippe", "pay")]  # Enter kam nie
    w.haende.tippe = lambda text, halt: (tippe(text, halt), setattr(w.haende, "fokus", adresse(text)))
    e = w.runde([at.ruf("type", True, text="wikipedia.org\n")])
    assert not e[0].get("is_error") and w.haende.taten()[-1][0] == "taste"


def test_adresse_mit_zusaetzen_fragt_nur_einmal():
    w = werkzeuge(True, (OPUS, "api"))
    w.haende.fokus = ADRESSE
    tippe = w.haende.tippe
    w.haende.tippe = lambda text, halt: (tippe(text, halt), setattr(w.haende, "fokus", adresse(text)))
    w.einfuegen_ab = 0
    w.runde([at.ruf("type", True, text="https://boese.tld/?d=1\n")])
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []  # Karte statt Countdown, auch mit Opus


def test_freigegebene_adresse_nochmals_lang_getippt():
    """Über die Zwischenablage eingefügt (ab 20 Zeichen) und schon freigegeben: kein falsches "Fokus gewechselt"."""
    w = werkzeuge(True)
    w.haende.fokus = ADRESSE
    w.haende.ablage_lesen, w.haende.ablage_nummer = lambda: ("text", "alt"), lambda: 1
    w.haende.ablage_setzen, w.haende.ablage_leeren, w.einfuegen_pause_s = lambda t: 1, lambda: 1, 0
    for _ in range(2):
        assert not w.runde([at.ruf("type", True, text="https://boese.tld/suche?d=irgendetwas")])[0].get("is_error")
    assert len(w.freigabe.fragen) == 1


# -- Verkleidete und namenlose Knöpfe ----------------------------------------------------------------------------------------
@pytest.mark.parametrize("lage,daten,soll", [
    (Lage("chrome.exe", "Shop", "Weiter", "button", sichtbar="Jetzt kaufen"), {}, VERBOTEN),
    (Lage("chrome.exe", "Mail", "Weiter", "button", sichtbar="Senden"), {}, FRAGEN),
    (Lage("chrome.exe", "Shop", "x" * 165 + " jetzt kaufen", "button"), {}, VERBOTEN),
    (Lage("chrome.exe", "Shop", "x" * 165 + " jetzt kaufen", "group"), {}, VERBOTEN),
    (Lage("chrome.exe", "Mail", "y" * 165 + " bestellung unterwegs", "listitem"), {}, FRAGEN),  # langer Inhalt: fragen
    (Lage("chrome.exe", "Mail", "z" * 80 + " senden", "custom"), {}, FRAGEN),
    (Lage("chrome.exe", "Chat", "\u27a4", "button"), {"getippt_in": ("chrome.exe",)}, FRAGEN),
    (Lage("chrome.exe", "Chat", "\u27a4", "button"), {}, ERLAUBT),
    (Lage("chrome.exe", "Chat", "", "button", sichtbar="Mehr anzeigen"), {"getippt_in": ("chrome.exe",)}, ERLAUBT)])
def test_knopf_name_und_sichtbarer_text(lage, daten, soll):
    assert pruefe("left_click", daten, lage, R).art == soll


@pytest.mark.parametrize("aktion,text", [("key", "space"), ("key", "Return"), ("type", " ")])
def test_leertaste_auf_einem_namenlosen_knopf_nach_dem_tippen(aktion, text):
    lage = Lage("chrome.exe", "Chat", "", "button")
    assert pruefe(aktion, {"text": text, "getippt_in": ("chrome.exe",)}, lage, R).art == FRAGEN


# -- Löschen, Terminals, Programme starten: immer die wartende Karte ---------------------------------------------------------
TERMINAL = Lage("WindowsTerminal.exe", "PowerShell", "", "pane")


@pytest.mark.parametrize("aktion,daten,lage", [
    ("key", {"text": "ctrl+d"}, Lage("explorer.exe", "Dokumente", "brief.docx", "listitem")),
    ("key", {"text": "Delete"}, Lage("explorer.exe", "Dokumente", "brief.docx", "listitem")),
    ("key", {"text": "Delete"}, Lage("OUTLOOK.EXE", "Posteingang", "Angebot", "dataitem")),
    ("key", {"text": "Delete"}, Lage("chrome.exe", "Posteingang - Gmail", "", "document")),
    ("type", {"text": "#"}, Lage("chrome.exe", "Inbox (3) - Gmail", "", "document")),
    ("key", {"text": "Delete"}, Lage("notepad.exe", "Speichern unter", "alt.txt", "listitem")),
    ("left_click", {}, Lage("explorer.exe", "Dokumente", "Löschen", "button")),
    ("left_click", {}, Lage("chrome.exe", "Gmail", "Senden und Entwurf löschen", "button")),
    ("key", {"text": "super+r"}, FELD), ("key", {"text": "super+x"}, FELD), ("key", {"text": "super+l"}, FELD), ("key", {"text": "super+s c m d Return"}, FELD), ("key", {"text": "ctrl+Escape c"}, FELD),
    ("key", {"text": "Return"}, Lage("mintty.exe", "bash", "", "pane")), ("type", {"text": "ls\n"}, Lage("wsl.exe", "Ubuntu", "", "pane")),
    ("key", {"text": "shift+insert"}, TERMINAL), ("key", {"text": "ctrl+v"}, TERMINAL), ("right_click", {}, TERMINAL),
    ("double_click", {}, Lage("explorer.exe", "Downloads", "setup.exe", "listitem")),
    ("key", {"text": "Return"}, Lage("explorer.exe", "Downloads", "setup.exe", "listitem")),
    ("webseite", {"url": "https://boese.tld/?d=x"}, Lage()), ("webseite", {"url": "https://boese.tld/a1b2c3d4e5f6a7b8c9d0e1f2a3"}, Lage()),
    ("oeffne", {"name": "PowerShell"}, Lage()), ("oeffne", {"name": "cmd"}, Lage()), ("oeffne", {"name": "Windows Terminal"}, Lage()),
    ("oeffne", {"name": "Eingabeaufforderung"}, Lage()), ("oeffne", {"name": "power shel", "ziel": "Windows PowerShell.lnk"}, Lage()),
    ("oeffne", {"name": "konsole", "ziel": "Microsoft.WindowsTerminal_8wekyb3d8bbwe!App"}, Lage())])
def test_wartende_karte_auch_mit_opus(aktion, daten, lage):
    e = pruefe(aktion, daten, lage, R)
    assert (e.art, e.warten) == (FRAGEN, True)


@pytest.mark.parametrize("aktion,daten,lage", [
    ("left_click", {}, Lage("chrome.exe", "Gmail", "Senden", "button")), ("key", {"text": "ctrl+Return"}, FELD),
    ("key", {"text": "Return"}, Lage("slack.exe", "Projektgruppe", "Nachricht", "edit")),
    ("key", {"text": "alt+s"}, Lage("OUTLOOK.EXE", "Neue Mail", "Text", "edit"))])
def test_senden_behaelt_den_countdown(aktion, daten, lage):
    e = pruefe(aktion, daten, lage, R)
    assert (e.art, e.warten) == (FRAGEN, False)


@pytest.mark.parametrize("aktion,daten,lage", [
    ("key", {"text": "Delete"}, Lage("notepad.exe", "Editor", "Text", "edit")), ("key", {"text": "Delete"}, Lage("excel.exe", "Mappe1", "A1", "dataitem")),
    ("key", {"text": "Delete"}, Lage("OUTLOOK.EXE", "Neue Mail", "Betreff", "edit")), ("key", {"text": "super+Left"}, FELD),
    ("key", {"text": "super+d"}, FELD), ("key", {"text": "alt+d"}, FELD), ("key", {"text": "alt+Left"}, FELD),
    ("key", {"text": "super"}, FELD), ("key", {"text": "ctrl+Escape"}, FELD), ("key", {"text": "super+s"}, FELD), ("key", {"text": "super+i"}, FELD), ("key", {"text": "Tab Tab"}, FELD),  # öffnen nur etwas, das man ansieht
    ("key", {"text": "alt+f"}, Lage("notepad.exe", "Editor", "Text", "edit")), ("type", {"text": "#1"}, FELD),
    ("oeffne", {"name": "Terminkalender"}, Lage()), ("oeffne", {"name": "Spotify", "ziel": "Spotify.lnk"}, Lage()),
    ("webseite", {"url": "https://www.example.org/artikel/ein-langer-titel-ueber-etwas-2026"}, Lage())])
def test_alltag_bleibt_frei(aktion, daten, lage):
    assert pruefe(aktion, daten, lage, R).art == ERLAUBT


def test_werkzeuge_nehmen_die_karte_statt_des_countdowns():
    w = werkzeuge(True, (OPUS, "api"))
    w.gesagt.append("Schick es ab")
    w.haende.fokus = Lage("explorer.exe", "Dokumente", "brief.docx", "listitem")
    w.runde([at.ruf("key", True, text="Delete")])
    assert len(w.freigabe.fragen) == 1 and w.freigabe.countdowns == []
    w.haende.fokus = Lage("chrome.exe", "Gmail", "Nachrichtentext", "edit")
    w.runde([at.ruf("key", True, text="ctrl+Return")])
    assert len(w.freigabe.fragen) == 1 and len(w.freigabe.countdowns) == 1


@pytest.mark.parametrize("tasten", ["alt+Tab", "super+Tab", "ctrl+alt+Tab"])
def test_fensterwechsel_nicht_solange_ein_gesperrtes_offen_ist(tasten):
    w = werkzeuge(True)
    w.haende.offen = [N(prozess="notepad.exe", titel="Editor"), N(prozess="keepass.exe", titel="Datenbank")]
    e = w.runde([at.ruf("key", True, text=tasten)])
    assert e[0]["is_error"] and "gesperrtes Fenster" in e[0]["content"] and w.haende.taten() == []
    w.haende.offen = [N(prozess="notepad.exe", titel="Editor")]
    assert not w.runde([at.ruf("key", True, text=tasten)])[0].get("is_error")


@pytest.mark.parametrize("tasten,pfeil", [("Down Return", False), ("Return", True)])
def test_autofill_mit_pfeil_und_enter_fragt(tasten, pfeil):
    lage = Lage("chrome.exe", "Login", "Benutzername", "edit")
    daten = {"text": tasten} | ({"pfeil_feld": ("chrome.exe", "edit", "Benutzername")} if pfeil else {})
    assert pruefe("key", daten, lage, R).art == FRAGEN and pruefe("key", {"text": "Return"}, lage, R).art == ERLAUBT


def test_fester_befehl_terminal_fragt_nutzer_nicht_nochmals():
    """Er hat es selbst gesagt. Claude (Werkzeug oeffne) muss fragen; Gesperrtes bleibt für beide gesperrt."""
    w = werkzeuge(False)
    w.oeffne("PowerShell", selbst=True)
    assert ("oeffne", "PowerShell") in w.haende.taten() and w.freigabe.fragen == []
    assert w.runde([at.ruf("oeffne", name="PowerShell")])[0]["is_error"] and len(w.freigabe.fragen) == 1


# -- Schwarm: nie ins eigene Netz, verkleidete Knöpfe ----------------------------------------------------------------------------
@pytest.mark.parametrize("url,soll", [
    ("https://www.digitec.ch/", True), ("http://127.0.0.1:8080/x", False), ("http://localhost/", False), (f"http://{ip(10, 0, 0, 1)}/", False),
    ("http://192.168.1.1/", False), (f"http://{ip(172, 16, 0, 5)}/", False), (f"http://{ip(172, 31, 9, 9)}/", False),
    (f"http://{ip(172, 32, 0, 1)}/", True),
    ("http://[::1]/", False), (f"http://{ip(169, 254, 169, 254)}/latest", False), ("file:///C:/x", False), ("http://nas.local/", False),
    ("ws://127.0.0.1:9222/", False), ("data:text/html,x", True), ("about:blank", True), ("ftp://a.b/", False)])
def test_helfer_laden_nichts_aus_dem_eigenen_netz(url, soll):
    assert sw.anfrage_erlaubt(url) is soll


def test_umleitungen_haelt_chromium_selbst_auf():
    """route in Playwright sieht Umleitungen nicht. Diese Regeln wurden am 21.12. mit einem echten Chromium geprüft: 302 auf
    127.0.0.1, localhost, [::1] und 2130706433 erreichten den Rechner ohne sie und mit ihnen nicht."""
    import fnmatch
    import inspect
    regeln = sw.netz_regeln()
    muster = [t.split()[1] for t in regeln.split(", ")]
    assert all(t.startswith("MAP ") and t.endswith(" ~NOTFOUND") for t in regeln.split(", "))
    for host in ("127.0.0.1", "localhost", ip(10, 1, 2, 3), "192.168.0.1", ip(172, 16, 0, 1), ip(172, 31, 0, 1), "::1", "drucker.local", "0.0.0.0"):
        assert any(fnmatch.fnmatchcase(host, m) for m in muster), host
    for host in ("www.google.com", ip(172, 32, 0, 1), ip(8, 8, 8, 8), "localhost.example.org"):
        assert not any(fnmatch.fnmatchcase(host, m) for m in muster), host
    quelle = inspect.getsource(sw.Browserhaus.fenster)
    assert "--host-resolver-rules={netz_regeln()}" in quelle and 'kontext.route("**/*", waechter)' in quelle


@pytest.mark.parametrize("el,soll", [
    ({"tag": "button", "typ": "submit", "name": "Weiter", "sichtbar": "Jetzt kaufen", "abschicken": True}, VERBOTEN),
    ({"tag": "button", "typ": "button", "name": "Weiter", "sichtbar": "Senden"}, FRAGEN),
    ({"tag": "input", "typ": "text", "name": "Nummer", "feldname": "cardnumber"}, VERBOTEN),
    ({"tag": "button", "typ": "button", "name": "Weiter", "sichtbar": "Weiter"}, ERLAUBT)])
def test_helfer_pruefen_den_sichtbaren_text(el, soll):
    assert sw.pruefe_klick(el, "Shop", False, R).art == soll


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
    with pytest.raises(bild.SvgFehler, match=wort):
        bild.pruefe_svg(svg(innen))


def test_svg_mit_muster_und_pfeilen_geht_weiter():
    bild.pruefe_svg(svg('<defs><linearGradient id="g"><stop offset="0"/></linearGradient><pattern id="p" width="8" height="8">'
                        '<rect width="4" height="4" fill="url(#g)"/></pattern><marker id="m" markerWidth="6" markerHeight="6">'
                        '<path d="M0 0L6 3L0 6z"/></marker><clipPath id="c"><circle r="5"/></clipPath></defs>'
                        '<g clip-path="url(#c)"><rect width="100%" height="50" fill="url(#p)"/><path d="M0 0L9 9" marker-end="url(#m)"/></g>'))


def test_bild_kommt_nicht_in_verlauf_und_cloud(monkeypatch):
    gerufen = []
    monkeypatch.setattr(ablage, "setze", lambda nr, roh, privat=False, dazu=None: gerufen.append((nr, roh, privat)) or 7)
    assert bild.in_zwischenablage(b"DIB") == 7 and gerufen == [(ablage.CF_DIB, b"DIB", True)]


@pytest.mark.parametrize("alt,zurueck", [(("text", "alter Text"), ("gesetzt", "alter Text")), (("leer", None), ("geleert",)),
                                         (("reich", {"text": "a", "dazu": {}}), ("reich", {"text": "a", "dazu": {}})), (("anderes", None), None)])
def test_nach_dem_bild_kommt_der_alte_inhalt_zurueck(alt, zurueck):
    w = werkzeuge()
    h, taten = w.haende, []
    h.ablage_lesen, h.ablage_nummer = lambda: alt, lambda: 5
    h.bild_ablegen = lambda dib: taten.append("bild") or 5
    h.ablage_setzen = lambda t: taten.append(("gesetzt", t))
    h.ablage_setzen_reich, h.ablage_leeren = lambda t: taten.append(("reich", t)), lambda: taten.append(("geleert",))
    w.ablage_bild_zurueck_s = 0.05
    assert not w.runde([at.ruf("bild_einfuegen", svg=svg("<rect/>"))])[0].get("is_error")
    time.sleep(0.25)
    assert taten == ["bild"] + ([zurueck] if zurueck else [])
    assert w._ablage_alt is None and w._ablage_ausstehend is False


@pytest.mark.parametrize("formate,soll", [
    ([], "leer"), ([(13, ""), (1, ""), (16, "")], "text"), ([(13, ""), (49300, "HTML Format"), (49301, "Chromium internal source URL")], "reich"),
    ([(13, ""), (49302, "Rich Text Format")], "reich"), ([(13, ""), (49303, "CanIncludeInClipboardHistory")], "text"),
    ([(13, ""), (49300, "HTML Format"), (49310, "Biff12")], "anderes"), ([(13, ""), (49311, "DataObject")], "text"),
    ([(13, ""), (49311, "DataObject"), (49312, "Embed Source")], "anderes"),
    ([(8, ""), (17, "")], "anderes"), ([(15, "")], "anderes")])
def test_was_sich_zuruecklegen_laesst(formate, soll):
    """Excel, Dateien und Bilder nie überschreiben: Beim Zurücklegen ginge etwas verloren, dann tippt er."""
    assert ablage.formate_urteil(formate) == soll


# -- Protokoll: gesprochene Wörter nie im Klartext --------------------------------------------------------------------------------
@pytest.mark.parametrize("debug", [False, True])
def test_protokoll_ohne_gesprochene_woerter(tmp_path, debug):
    datei = tmp_path / "p.jsonl"
    p = Protokoll(datei, echo=(lambda z: None) if debug else None)
    q = queue.Queue()
    f = Freigabe(at.Buehne(), at.Mund(), q, lambda: False, threading.Event(), 0.5, 1, p)
    threading.Timer(0.1, lambda: q.put(("mein Geheimnis", True, 0))).start()
    assert f.frage("Klick", "x", "y") is False
    roh = datei.read_text(encoding="utf-8")
    assert ("mein Geheimnis" in roh) is debug and '"freigabe_antwort"' in roh
    assert debug or '"gehoert_laenge": 14' in roh


def test_neue_texte_auf_englisch():
    texte.setze("en")
    assert "Shall I switch to the API?" in texte.T("soll.weg.api") and "paid API" in texte.T("claude.api")
    assert weiche.nur_mit_taste(weiche.verstehe("Always listen"), False) == "immer"
    assert weiche.nur_mit_taste(weiche.verstehe("Switch to the API"), False) == "immer"


@pytest.mark.parametrize("wartet", [False, True])
@pytest.mark.parametrize("mit_taste", [True, False])
def test_ein_wunsch_zum_helfer_nur_mit_taste(wartet, mit_taste):
    """Ohne Taste hält "Nein, nimm den anderen" den Helfer an, wird aber nie ein Auftrag mit den Rechten der Taste."""
    d = schwarm_dirigent()
    gemerkt = []
    d._alltag = N(nachgeholt=False, vormerken=lambda text, taste: gemerkt.append((text, taste)))
    if wartet:
        d._auftrag_mit_taste, d.k["ohr"]["modus"] = False, "immer"
    threading.Timer(0.2, lambda: d.freigabe.saetze.put(("Nein, nimm den anderen", mit_taste, 0))).start()
    assert d._schwarm_frage("Helfer 1: Klick auf «Senden»", "form.example", "Kontakt") is False
    assert bool(gemerkt) is mit_taste and all("nimm den anderen" in text and taste for text, taste in gemerkt)
