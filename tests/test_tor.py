"""Jede Aktion, die am PC etwas verändert, geht durch den Pförtner; was er nicht kennt, ist verboten. Dazu die
internationale Sperrliste (Banken, Zahlungen) und Adressen in getipptem Text als ganze Hostnamen."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.common.configuration import Rules  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, why_blocked, blocked_site_in, check  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.tool_list import OWN_SCHEMAS  # noqa: E402
from morph.tools.validation import MEMBERS  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

R = configuration.read_rules(configuration.ROOT / "regeln.toml")
CHROME = Target("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit")


def bau(ja=True):
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), R, EventLog(None), at.stoppknopf())
    w.new_image()
    return w


def entscheide(w):
    return [(z["aktion"], z["art"]) for z in w.log.lines if z["ereignis"] == "pfoertner"]


# -- Unbekanntes ist verboten -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("aktion", ["neu_erfunden", "", "shell", "loesche_datei"])
def test_unbekannte_aktion_ist_verboten(aktion):
    assert check(aktion, {}, Target("notepad.exe", "Editor"), R).kind == FORBIDDEN


@pytest.mark.parametrize("aktion", ["scroll", "mouse_move", "fenster", "ordne", "elemente", "markierung"])
def test_bekannte_harmlose_aktionen(aktion):
    assert check(aktion, {}, Target("notepad.exe", "Editor"), R).kind == ALLOWED
    assert check(aktion, {}, Target("chrome.exe", "PostFinance - Google Chrome"), R).kind == FORBIDDEN  # gesperrt bleibt gesperrt


def test_jeder_name_des_werkzeugkastens_ist_dem_pfoertner_bekannt():
    """Kein Werkzeug, das am PC handelt, darf beim Pförtner in "unbekannt, verboten" fallen (dann ginge es gar nicht) oder
    ihn umgehen. Was ohne Pförtner läuft, steht hier ausdrücklich, mit Grund."""
    ohne = {"screenshot": "nur Bild", "zoom": "nur Bild", "cursor_position": "nur lesen", "wait": "nur warten",
            "warte_bis": "nur warten und Bild", "fenster_liste": "nur lesen", "anleitung": "liest nur die eigene Anleitung", "bildschirm": "nur Bild",
            "vorlesen": "Lautsprecher", "zeichne": "eigene Bühne", "erklaere": "eigene Bühne", "tafel": "eigene Bühne", "fuehre": "eigene Bühne, wartet auf den Nutzer und handelt nie (test_fuehrung)", "zeige": "eigene Bühne", "wische": "eigene Bühne",
            "merkzettel": "eigene Bühne und eigene Datei", "stand": "notiert nur, wie weit ein langer Auftrag ist",
                "ordner": "liest nur, was der Nutzer mit dem Ordner-Modus freigab (test_ordner)", "ablauf": "notiert nur, und nur wenn der Nutzer es verlangt (test_ablaeufe)",
            "freigabe": "ist selbst die Karte", "einstellung": "stellt den Dirigenten um, kein PC", "schwarm": "eigener Pförtner je Helfer",
            "elemente": "liest, prüft selbst", "markierung": "liest, prüft selbst", "folge": "jeder Schritt läuft durch die Werkzeuge hier und deren Tor (test_folge)", "dokument": "liest, prüft selbst (test_dokument)",
            "gespraech": "nur Stimme und Ohr, handelt nie (test_interview)", "maus": "merkt sich nur, wem die Maus gerade gehört, bewegt sie nie (test_maus_pause)"}
    lage = Target("notepad.exe", "Editor", "Text", "edit")
    for name in set(MEMBERS) | set(OWN_SCHEMAS):
        if name in ohne or "gesperrt" in MEMBERS.get(name, {}):  # left_mouse_down/up: nie ausgeführt (mitglieder.toml)
            continue
        aktion = "left_click" if name == "klick_element" else "key" if name in ("bild_einfuegen", "ausschnitt") else "type" if name == "text_aendern" else name  # so rufen sie das Tor
        daten = {"text": "a"} if aktion in ("type", "key", "hold_key") else {"name": "Editor"} if aktion == "oeffne" else \
            {"url": "https://example.org/"} if aktion == "webseite" else {}
        e = check(aktion, daten, lage, R)
        assert not (e.kind == FORBIDDEN and e.reason.startswith("unbekannte Aktion")), name


# -- oeffne ---------------------------------------------------------------------------------------------------------------
def test_oeffne_durch_den_pfoertner():
    w = bau()
    w.run_round([at.ruf("oeffne", name="Editor")])
    assert ("oeffne", ALLOWED) in entscheide(w)


@pytest.mark.parametrize("name", ["Bitwarden", "KeePass", "1Password", "PostFinance", "Online-Banking"])
def test_oeffne_gesperrtes_programm(name):
    w = bau()
    e = w.run_round([at.ruf("oeffne", name=name)])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"] and not [t for t in w.hands.taten() if t[0] == "oeffne"]


@pytest.mark.parametrize("name,soll", [("Word", ALLOWED), ("Keep", ALLOWED), ("Google Keep", ALLOWED), ("Paint", ALLOWED),
                                       ("Passwort ändern", ALLOWED), ("Bitwarden", FORBIDDEN), ("KeePass", FORBIDDEN),
                                       ("KeePass XC", FORBIDDEN), ("KeePassXC", FORBIDDEN), ("1Password", FORBIDDEN),
                                       ("Password", FORBIDDEN), ("Bitwarden Desktop", FORBIDDEN)])
def test_oeffne_sperrt_ganze_namen_nicht_teile(name, soll):
    """"Word" steckt in "1password.exe", "Keep" in "keepass.exe": früher gesperrt, weil nur Teile verglichen wurden."""
    assert check("oeffne", {"name": name}, Target(title=name), R).kind == soll


def test_oeffne_gespeicherte_seite_wird_wie_webseite_geprueft():
    w = bau(ja=False)
    w.hands.find_target = lambda n: ("seite", "https://www.paypal.com/myaccount") if n == "konto" else None
    e = w.run_round([at.ruf("oeffne", name="konto")])
    assert e[0]["is_error"] and "paypal.com" in e[0]["content"]
    w.hands.find_target = lambda n: ("seite", "https://shop.example/suche?q=geheim")
    e = w.run_round([at.ruf("oeffne", name="shop")])
    assert len(w.approval_card.fragen) == 1 and e[0]["is_error"]  # Zusätze in der Adresse: erst fragen (hier: nein)


# -- fenster, ordne, mouse_move --------------------------------------------------------------------------------------------
def test_fenster_auf_gesperrtes_fenster():
    w = bau()
    e = w.run_round([at.ruf("fenster", titel="postfinance", platz="vorn")])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"] and not [t for t in w.hands.tat if t[0] == "platz"]
    w.run_round([at.ruf("fenster", titel="editor", platz="links")])
    assert ("platz", "Unbenannt - Editor", "links") in w.hands.tat and ("fenster", ALLOWED) in entscheide(w)


def test_ordne_haelt_vor_dem_ersten_schritt_an():
    w = bau()
    w.hands.monitore_liste = [{"arbeit": (0, 0, 2560, 1400), "bereich": (0, 0, 2560, 1440)}]
    gesetzt = []
    w.hands.set_rect = lambda f, ziel: gesetzt.append(f.title) or ziel
    from morph.tools.errors import WrongInput
    with pytest.raises(WrongInput):
        w.arrange_windows(list(w.hands.open), "nebeneinander", 0, w.hands.monitore_liste)
    assert gesetzt == []  # nichts halb angeordnet
    w.arrange_windows([w.hands.open[0]], "nebeneinander", 0, w.hands.monitore_liste)
    assert gesetzt == ["Unbenannt - Editor"] and ("ordne", ALLOWED) in entscheide(w)


def test_mouse_move_nie_ueber_gesperrtem_fenster():
    w = bau()
    p = w.view.to_screen(200, 200)
    w.hands.unter[p] = Target("bitwarden.exe", "Bitwarden")
    e = w.run_round([at.ruf("mouse_move", True, coordinate=[200, 200])])
    assert e[0]["is_error"] and not [t for t in w.hands.tat if t[0] == "bewege"]
    w.hands.unter[p] = Target("notepad.exe", "Editor")
    w.run_round([at.ruf("mouse_move", True, coordinate=[200, 200])])
    assert [t for t in w.hands.tat if t[0] == "bewege"] and ("mouse_move", ALLOWED) in entscheide(w)


# -- Sperrliste international -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("titel", [
    "Sparkasse KölnBonn - Online-Banking", "Volksbank Mittelhessen eG", "Deutsche Bank - Meine Bank", "Commerzbank Login",
    "comdirect - Finanzübersicht", "DKB Banking", "Online-Banking | ING", "Mein ING", "ing.de - Login", "N26 - Web App",
    "Revolut", "Send money abroad | Wise", "wise.com", "PayPal: Zusammenfassung", "Stripe Dashboard", "Chase.com - Sign in",
    "Chase Online - Logon", "Bank of America | Online Banking", "Wells Fargo", "Barclays", "HSBC UK", "Lloyds Bank - Log on",
    "Monzo", "Checkout - Shop", "Payment methods - Amazon", "Zahlungsart wählen", "Bezahlen", "Billing and plans",
    "Klarna", "Erste Bank und Sparkasse", "Bank Austria", "BAWAG", "Raiffeisenbank Wien", "Postbank Banking & Brokerage"])
def test_bank_und_zahlung_gesperrt(titel):
    assert why_blocked("chrome.exe", titel, R)


@pytest.mark.parametrize("titel", [
    "Step-wise refinement - Wikipedia", "Car chase scene - YouTube", "marketing.de - Startseite", "Bing", "Booking.com",
    "Wise words - YouTube", "Thinking in Java", "Zelle formatieren - Excel", "Purchase order.docx - Word", "Unbenannt - Editor",
    "Wikipedia - Ingenieur"])
def test_normale_titel_bleiben_frei(titel):
    assert not why_blocked("chrome.exe", titel, R)


# -- Adressen in getipptem Text: ganze Hostnamen ---------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["bing.com", "booking.com", "purchase.com", "marketing.de", "servicetesting.de",
                                  "https://www.bing.com/search?q=ing.com+kurs", "otherwise.com"])
def test_tippen_frei_fuer_aehnliche_hosts(text):
    regeln = Rules(**{**R.__dict__, "gesperrte_seiten": ("ing.com", "chase.com", "wise.com", "ing.de", "paypal.com")})
    assert blocked_site_in(text, regeln) == "" or text.startswith("https://www.bing.com")  # dort steht ing.com als Wort
    if not text.startswith("https://www.bing.com"):
        assert check("type", {"text": text}, CHROME, regeln).kind != FORBIDDEN


@pytest.mark.parametrize("text", ["paypal.com", "PayPal.com", "https://www.paypal.com/signin", "www.ing.de", "chase.com/login",
                                  "Mail an nutzer@paypal.com", "m.wise.com"])
def test_tippen_gesperrt_fuer_gesperrte_hosts(text):
    regeln = Rules(**{**R.__dict__, "gesperrte_seiten": ("ing.com", "chase.com", "wise.com", "ing.de", "paypal.com")})
    assert check("type", {"text": text}, CHROME, regeln).kind == FORBIDDEN


def test_regeln_toml_hat_internationale_seiten():
    for s in ("sparkasse.de", "n26.com", "wise.com", "chase.com", "bankofamerica.com", "barclays.co.uk", "monzo.com", "stripe.com",
              "paypal.com", "postfinance.ch"):
        assert s in R.gesperrte_seiten, s
    for t in ("sparkasse", "revolut", "paypal", "twint", "postfinance", "kantonalbank"):
        assert t in R.gesperrte_titel, t  # Namen: immer gesperrt
    for t in ("online banking", "checkout", "payment", "e-banking", "kreditkarte"):
        assert t in R.zahlwoerter and t not in R.gesperrte_titel, t  # allgemeine Zahlwörter: abschaltbar (tests/test_zahlwoerter.py)
