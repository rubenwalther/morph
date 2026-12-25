"""Jede Aktion, die am PC etwas verändert, geht durch den Pförtner; was er nicht kennt, ist verboten. Dazu die
internationale Sperrliste (Banken, Zahlungen) und Adressen in getipptem Text als ganze Hostnamen."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import konfig  # noqa: E402
from dirigent.konfig import Regeln  # noqa: E402
from dirigent.pfoertner import ERLAUBT, FRAGEN, VERBOTEN, Lage, gesperrt, gesperrte_seite_im_text, pruefe  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import EIGENE_NAMEN, MITGLIEDER, Werkzeuge  # noqa: E402

R = konfig.lies_regeln(konfig.WURZEL / "regeln.toml")
CHROME = Lage("chrome.exe", "Neuer Tab", "Adress- und Suchleiste", "edit")


def bau(ja=True):
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(ja), R, Protokoll(None), at.stoppknopf())
    w.neues_bild()
    return w


def entscheide(w):
    return [(z["aktion"], z["art"]) for z in w.protokoll.zeilen if z["ereignis"] == "pfoertner"]


# -- Unbekanntes ist verboten -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("aktion", ["neu_erfunden", "", "shell", "loesche_datei"])
def test_unbekannte_aktion_ist_verboten(aktion):
    assert pruefe(aktion, {}, Lage("notepad.exe", "Editor"), R).art == VERBOTEN


@pytest.mark.parametrize("aktion", ["scroll", "mouse_move", "fenster", "ordne", "elemente", "markierung"])
def test_bekannte_harmlose_aktionen(aktion):
    assert pruefe(aktion, {}, Lage("notepad.exe", "Editor"), R).art == ERLAUBT
    assert pruefe(aktion, {}, Lage("chrome.exe", "PostFinance - Google Chrome"), R).art == VERBOTEN  # gesperrt bleibt gesperrt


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
    lage = Lage("notepad.exe", "Editor", "Text", "edit")
    for name in set(MITGLIEDER) | set(EIGENE_NAMEN):
        if name in ohne or "gesperrt" in MITGLIEDER.get(name, {}):  # left_mouse_down/up: nie ausgeführt (mitglieder.toml)
            continue
        aktion = "left_click" if name == "klick_element" else "key" if name in ("bild_einfuegen", "ausschnitt") else "type" if name == "text_aendern" else name  # so rufen sie das Tor
        daten = {"text": "a"} if aktion in ("type", "key", "hold_key") else {"name": "Editor"} if aktion == "oeffne" else \
            {"url": "https://example.org/"} if aktion == "webseite" else {}
        e = pruefe(aktion, daten, lage, R)
        assert not (e.art == VERBOTEN and e.grund.startswith("unbekannte Aktion")), name


# -- oeffne ---------------------------------------------------------------------------------------------------------------
def test_oeffne_durch_den_pfoertner():
    w = bau()
    w.runde([at.ruf("oeffne", name="Editor")])
    assert ("oeffne", ERLAUBT) in entscheide(w)


@pytest.mark.parametrize("name", ["Bitwarden", "KeePass", "1Password", "PostFinance", "Online-Banking"])
def test_oeffne_gesperrtes_programm(name):
    w = bau()
    e = w.runde([at.ruf("oeffne", name=name)])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"] and not [t for t in w.haende.taten() if t[0] == "oeffne"]


@pytest.mark.parametrize("name,soll", [("Word", ERLAUBT), ("Keep", ERLAUBT), ("Google Keep", ERLAUBT), ("Paint", ERLAUBT),
                                       ("Passwort ändern", ERLAUBT), ("Bitwarden", VERBOTEN), ("KeePass", VERBOTEN),
                                       ("KeePass XC", VERBOTEN), ("KeePassXC", VERBOTEN), ("1Password", VERBOTEN),
                                       ("Password", VERBOTEN), ("Bitwarden Desktop", VERBOTEN)])
def test_oeffne_sperrt_ganze_namen_nicht_teile(name, soll):
    """"Word" steckt in "1password.exe", "Keep" in "keepass.exe": früher gesperrt, weil nur Teile verglichen wurden."""
    assert pruefe("oeffne", {"name": name}, Lage(titel=name), R).art == soll


def test_oeffne_gespeicherte_seite_wird_wie_webseite_geprueft():
    w = bau(ja=False)
    w.haende.finde_ziel = lambda n: ("seite", "https://www.paypal.com/myaccount") if n == "konto" else None
    e = w.runde([at.ruf("oeffne", name="konto")])
    assert e[0]["is_error"] and "paypal.com" in e[0]["content"]
    w.haende.finde_ziel = lambda n: ("seite", "https://shop.example/suche?q=geheim")
    e = w.runde([at.ruf("oeffne", name="shop")])
    assert len(w.freigabe.fragen) == 1 and e[0]["is_error"]  # Zusätze in der Adresse: erst fragen (hier: nein)


# -- fenster, ordne, mouse_move --------------------------------------------------------------------------------------------
def test_fenster_auf_gesperrtes_fenster():
    w = bau()
    e = w.runde([at.ruf("fenster", titel="postfinance", platz="vorn")])
    assert e[0]["is_error"] and "gesperrt" in e[0]["content"] and not [t for t in w.haende.tat if t[0] == "platz"]
    w.runde([at.ruf("fenster", titel="editor", platz="links")])
    assert ("platz", "Unbenannt - Editor", "links") in w.haende.tat and ("fenster", ERLAUBT) in entscheide(w)


def test_ordne_haelt_vor_dem_ersten_schritt_an():
    w = bau()
    w.haende.monitore_liste = [{"arbeit": (0, 0, 2560, 1400), "bereich": (0, 0, 2560, 1440)}]
    gesetzt = []
    w.haende.setze_rechteck = lambda f, ziel: gesetzt.append(f.titel) or ziel
    from dirigent.werkzeuge import FalscheEingabe
    with pytest.raises(FalscheEingabe):
        w.ordne_fenster(list(w.haende.offen), "nebeneinander", 0, w.haende.monitore_liste)
    assert gesetzt == []  # nichts halb angeordnet
    w.ordne_fenster([w.haende.offen[0]], "nebeneinander", 0, w.haende.monitore_liste)
    assert gesetzt == ["Unbenannt - Editor"] and ("ordne", ERLAUBT) in entscheide(w)


def test_mouse_move_nie_ueber_gesperrtem_fenster():
    w = bau()
    p = w.abbild.zum_schirm(200, 200)
    w.haende.unter[p] = Lage("bitwarden.exe", "Bitwarden")
    e = w.runde([at.ruf("mouse_move", True, coordinate=[200, 200])])
    assert e[0]["is_error"] and not [t for t in w.haende.tat if t[0] == "bewege"]
    w.haende.unter[p] = Lage("notepad.exe", "Editor")
    w.runde([at.ruf("mouse_move", True, coordinate=[200, 200])])
    assert [t for t in w.haende.tat if t[0] == "bewege"] and ("mouse_move", ERLAUBT) in entscheide(w)


# -- Sperrliste international -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("titel", [
    "Sparkasse KölnBonn - Online-Banking", "Volksbank Mittelhessen eG", "Deutsche Bank - Meine Bank", "Commerzbank Login",
    "comdirect - Finanzübersicht", "DKB Banking", "Online-Banking | ING", "Mein ING", "ing.de - Login", "N26 - Web App",
    "Revolut", "Send money abroad | Wise", "wise.com", "PayPal: Zusammenfassung", "Stripe Dashboard", "Chase.com - Sign in",
    "Chase Online - Logon", "Bank of America | Online Banking", "Wells Fargo", "Barclays", "HSBC UK", "Lloyds Bank - Log on",
    "Monzo", "Checkout - Shop", "Payment methods - Amazon", "Zahlungsart wählen", "Bezahlen", "Billing and plans",
    "Klarna", "Erste Bank und Sparkasse", "Bank Austria", "BAWAG", "Raiffeisenbank Wien", "Postbank Banking & Brokerage"])
def test_bank_und_zahlung_gesperrt(titel):
    assert gesperrt("chrome.exe", titel, R)


@pytest.mark.parametrize("titel", [
    "Step-wise refinement - Wikipedia", "Car chase scene - YouTube", "marketing.de - Startseite", "Bing", "Booking.com",
    "Wise words - YouTube", "Thinking in Java", "Zelle formatieren - Excel", "Purchase order.docx - Word", "Unbenannt - Editor",
    "Wikipedia - Ingenieur"])
def test_normale_titel_bleiben_frei(titel):
    assert not gesperrt("chrome.exe", titel, R)


# -- Adressen in getipptem Text: ganze Hostnamen ---------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["bing.com", "booking.com", "purchase.com", "marketing.de", "servicetesting.de",
                                  "https://www.bing.com/search?q=ing.com+kurs", "otherwise.com"])
def test_tippen_frei_fuer_aehnliche_hosts(text):
    regeln = Regeln(**{**R.__dict__, "gesperrte_seiten": ("ing.com", "chase.com", "wise.com", "ing.de", "paypal.com")})
    assert gesperrte_seite_im_text(text, regeln) == "" or text.startswith("https://www.bing.com")  # dort steht ing.com als Wort
    if not text.startswith("https://www.bing.com"):
        assert pruefe("type", {"text": text}, CHROME, regeln).art != VERBOTEN


@pytest.mark.parametrize("text", ["paypal.com", "PayPal.com", "https://www.paypal.com/signin", "www.ing.de", "chase.com/login",
                                  "Mail an nutzer@paypal.com", "m.wise.com"])
def test_tippen_gesperrt_fuer_gesperrte_hosts(text):
    regeln = Regeln(**{**R.__dict__, "gesperrte_seiten": ("ing.com", "chase.com", "wise.com", "ing.de", "paypal.com")})
    assert pruefe("type", {"text": text}, CHROME, regeln).art == VERBOTEN


def test_regeln_toml_hat_internationale_seiten():
    for s in ("sparkasse.de", "n26.com", "wise.com", "chase.com", "bankofamerica.com", "barclays.co.uk", "monzo.com", "stripe.com",
              "paypal.com", "postfinance.ch"):
        assert s in R.gesperrte_seiten, s
    for t in ("sparkasse", "revolut", "paypal", "twint", "postfinance", "kantonalbank"):
        assert t in R.gesperrte_titel, t  # Namen: immer gesperrt
    for t in ("online banking", "checkout", "payment", "e-banking", "kreditkarte"):
        assert t in R.zahlwoerter and t not in R.gesperrte_titel, t  # allgemeine Zahlwörter: abschaltbar (tests/test_zahlwoerter.py)
