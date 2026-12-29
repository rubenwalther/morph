"""Zahlwörter-Sperre schaltbar: Fenster mit allgemeinen Zahlwörtern im
Titel (Payment, Checkout, Bezahlen ...) sind nur gesperrt, solange die Sperre an ist. Namen von Banken und Zahlungsdiensten,
gesperrte Seiten, Passwort-, Karten- und Kontofelder, Karten- und Kontonummern und Kaufknöpfe bleiben immer verboten, und die
Helfer des Schwarms sperren Zahlwörter immer. Öffentliche Vorgabe an, in der eigenen Ergänzung aus."""
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
import test_zuhoeren as tz  # noqa: E402
from morph.app import app  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.helpers import swarm as sw  # noqa: E402
from morph.desktop.eyes import black_areas  # noqa: E402
from morph.safety.gatekeeper import ALLOWED, FORBIDDEN, Target, why_blocked, check  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.tools.toolbox import Toolbox  # noqa: E402

BASIS = configuration.read_rules(configuration.ROOT / "regeln.toml")


def regeln(an: bool) -> configuration.Rules:
    """Eigene Regeln mit eigenem Schalter (nie den Schalter anderer Tests verändern)."""
    r = replace(BASIS, switches=configuration.Switches())
    r.switches.number_words = an
    return r


ZAHLWORT_TITEL = ["Payment received - Gmail", "Checkout - Shop", "Billing and plans", "Zahlungsart wählen", "Bezahlen", "Online-Banking", "Kreditkarte beantragen"]
BANK_TITEL = ["PostFinance E-Finance", "UBS e-banking", "Zürcher Kantonalbank", "Luzerner Kantonalbank - E-Banking", "PayPal: Zusammenfassung",
              "TWINT", "Revolut", "Sparkasse KölnBonn - Online-Banking", "Bitwarden", "API keys - Claude Console", "Migros Bank E-Banking"]


# -- Pförtner ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("titel", ZAHLWORT_TITEL)
def test_zahlwoerter_nur_mit_sperre(titel):
    assert why_blocked("chrome.exe", titel, regeln(True))
    assert not why_blocked("chrome.exe", titel, regeln(False))
    assert check("left_click", {}, Target("chrome.exe", titel, "Archivieren", "button"), regeln(False)).kind == ALLOWED


@pytest.mark.parametrize("titel", BANK_TITEL)
def test_banken_und_zahlungsdienste_immer(titel):
    for an in (True, False):
        assert why_blocked("chrome.exe", titel, regeln(an)), (titel, an)
        assert check("scroll", {}, Target("chrome.exe", titel), regeln(an)).kind == FORBIDDEN


@pytest.mark.parametrize("feld", ["Kartennummer", "Card number", "CVC", "Sicherheitscode (CVV)", "IBAN", "Name on card",
                                  "Kontonummer", "Ablaufdatum (MM/JJ)", "Kreditkartennummer"])
def test_kartenfelder_immer_verboten(feld):
    for an in (True, False):
        lage = Target("chrome.exe", "Bestellung - Shop", feld, "edit")
        assert check("type", {"text": "Max Muster"}, lage, regeln(an)).kind == FORBIDDEN
        assert check("key", {"text": "ctrl+v"}, lage, regeln(an)).kind == FORBIDDEN  # auch nicht einfügen
        assert check("key", {"text": "Tab"}, lage, regeln(an)).kind == ALLOWED  # weiter zum nächsten Feld darf er


def test_normale_felder_bleiben_frei():
    for feld in ("Suchen", "Betreff", "Vorname", "Telefonnummer", "Gutscheincode", "Kontoname"):
        assert check("type", {"text": "abc"}, Target("chrome.exe", "Shop", feld, "edit"), regeln(False)).kind == ALLOWED, feld


def test_was_immer_verboten_bleibt_auch_ohne_sperre():
    r = regeln(False)
    gmail = Target("chrome.exe", "Payment received - Gmail", "Nachricht", "edit")
    assert check("type", {"text": "4111 1111 1111 1111"}, gmail, r).kind == FORBIDDEN  # Kartennummer
    assert check("type", {"text": "CH93 0076 2011 6238 5295 7"}, gmail, r).kind == FORBIDDEN  # IBAN
    assert check("type", {"text": "geheim"}, Target("chrome.exe", "Checkout", "Passwort", "edit", password=True), r).kind == FORBIDDEN
    assert check("left_click", {}, Target("chrome.exe", "Checkout", "Jetzt bezahlen", "button"), r).kind == FORBIDDEN
    assert check("left_click", {}, Target("chrome.exe", "Checkout", "Place order", "button"), r).kind == FORBIDDEN
    assert check("webseite", {"url": "https://www.paypal.com/signin"}, Target(), r).kind == FORBIDDEN
    assert check("type", {"text": "paypal.com"}, Target("chrome.exe", "Neuer Tab", "Adressleiste", "edit"), r).kind == FORBIDDEN
    assert why_blocked("keepass.exe", "Payment", r)


def test_helfer_sperren_zahlwoerter_immer():
    r = regeln(False)
    assert sw.page_blocked("https://shop.example/", "Kasse", r) and sw.page_blocked("https://shop.example/checkout/1", "", r)
    assert sw.page_blocked("https://shop.example/", "Payment received", r)
    karte = {"tag": "input", "typ": "text", "name": "Karte", "autocomplete": "cc-number", "zahlung": True}
    assert sw.check_typing(karte, "Max", False, "Shop", r).kind == FORBIDDEN
    assert sw.check_typing({"tag": "input", "typ": "text", "name": "Kartennummer"}, "Max", False, "Shop", r).kind == FORBIDDEN


def test_ein_schalter_fuer_alle_die_die_regeln_halten():
    """Pförtner, Werkzeuge, Augen (schwarze Flächen) und Schwarm halten dasselbe Regeln-Objekt: Umschalten gilt sofort überall."""
    from morph.desktop.coordinates import ScreenView
    r = regeln(True)
    w = Toolbox(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), r, EventLog(None), at.stoppknopf())
    mail = at.N(process="chrome.exe", title="Payment received - Gmail", minimized=False, left=0, top=0, right=800, bottom=600)
    abbild = ScreenView.of(0, 0, 1920, 1080)
    assert w.rules is r and why_blocked(mail.process, mail.title, w.rules) and black_areas([mail], abbild, r)
    r.switches.number_words = False  # so schaltet Morph.payment_words
    assert not why_blocked(mail.process, mail.title, w.rules) and black_areas([mail], abbild, r) == []
    assert sw.page_blocked("https://mail.example/", mail.title, r)  # Helfer: immer
    r.switches.number_words = True
    assert why_blocked(mail.process, mail.title, w.rules)


# -- Einstellung ------------------------------------------------------------------------------------------------------
def test_vorgabe_an_nur_false_schaltet_ab():
    assert configuration.blocks_number_words({}) is True
    for wert in (True, "false", 0, "aus", None):
        assert configuration.blocks_number_words({"pfoertner": {"zahlwoerter": wert}}) is True, wert
    assert configuration.blocks_number_words({"pfoertner": {"zahlwoerter": False}}) is False
    assert configuration.Rules().switches.number_words is True  # ohne Einstellung: gesperrt


def test_oeffentlich_an_privat_aus():
    oeffentlich = (configuration.ROOT / "werkbank" / "oeffentlich" / "einstellungen.toml")
    if oeffentlich.exists():  # nur im eigenen Repo; die öffentliche Fassung prüft ihre einstellungen.toml unten
        assert tomllib.loads(oeffentlich.read_text(encoding="utf-8").replace("{{", "").replace("}}", ""))["pfoertner"]["zahlwoerter"] is True
    roh = tomllib.loads((configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8"))
    assert roh.get("pfoertner", {}).get("zahlwoerter", True) is True  # nie aktiv auf false: sonst gewönne es gegen jede Ergänzung
    privat = configuration.ROOT / configuration.PRIVATE_FILE
    if privat.exists():
        assert configuration.blocks_number_words(configuration.read()) is False
    else:
        assert configuration.blocks_number_words(configuration.read()) is True


@pytest.mark.parametrize("satz,teile", [
    ("Zahlwörter-Sperre aus", ("aus",)), ("Zahlwörter-Sperre an", ("an",)), ("Zahlwortsperre aus", ("aus",)),
    ("Schalte die Zahlwörter-Sperre aus", ("aus",)), ("Zahlwörter freigeben", ("aus",)), ("Zahlwörter sperren", ("an",)),
    ("Zahlwörtersperre ein", ("an",))])
def test_sprachbefehl(satz, teile):
    b = understanding.understand(satz, lambda n: False)
    assert (b.kind, b.parts) == ("zahlwoerter", teile)


def test_kein_befehl_mitten_im_satz():
    assert understanding.understand("Schreib Zahlwörter-Sperre aus in die Notiz", lambda n: False).kind == "frei"


# -- im Hauptprogramm -------------------------------------------------------------------------------------------------
def test_befehl_schaltet_sofort_und_merkt(tmp_path, monkeypatch):
    d = tz.dirigent(tmp_path, "morph", monkeypatch)
    d.config.rules.switches.number_words = True
    d._handle_sentence("Zahlwörter-Sperre aus", True)  # mit Sprechtaste (oder getippt, oder aus dem Menü)
    assert d.config.rules.switches.number_words is False and configuration.blocks_number_words(configuration.read(tmp_path)) is False
    assert not why_blocked("chrome.exe", "Payment received - Gmail", d.config.rules) and "bleiben gesperrt" in d.voice.said[-1]
    d._handle_sentence("Morph, Zahlwörter-Sperre an", False)  # einschalten geht auch über das Weckwort
    assert d.config.rules.switches.number_words is True and configuration.blocks_number_words(configuration.read(tmp_path)) is True
    assert d.auftraege == []


@pytest.mark.parametrize("modus,satz", [("morph", "Morph, Zahlwörter-Sperre aus"), ("immer", "Zahlwörter-Sperre aus")])
def test_ausschalten_nie_ohne_taste(tmp_path, monkeypatch, modus, satz):
    """Ausschalten lockert den Pförtner: über das Weckwort (oder im Modus "immer") könnte es auch ein Video sagen."""
    d = tz.dirigent(tmp_path, modus, monkeypatch)
    d.config.rules.switches.number_words = True
    d._handle_sentence(satz, False)
    assert d.config.rules.switches.number_words is True and configuration.blocks_number_words(configuration.read(tmp_path)) is True
    assert "Soll ich Fenster mit Wörtern wie Payment freigeben?" in d.voice.said[-1] and d.auftraege == []
    d._handle_sentence("Morph, ja", False)  # ein gesprochenes Ja genügt dafür nie
    assert d.config.rules.switches.number_words is True and d.auftraege == []


def test_claude_kann_es_nicht_umstellen():
    from morph.tools.tool_list import ALL_TOOLS
    einstellung = next(w for w in ALL_TOOLS if w.get("name") == "einstellung")["input_schema"]["properties"]
    assert "zahlwoerter" not in einstellung["was"]["enum"] and "pfoertner" not in str(einstellung)


# -- Menü der App -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,satz", list(app.NUMBER_WORDS.items()))
def test_menue_saetze_versteht_die_weiche(text, satz):
    b = understanding.understand(satz, lambda n: False)
    assert b.kind == "zahlwoerter" and b.parts == (("aus",) if "aus" in satz else ("an",))


def test_menue_haekchen_und_stand():
    aus = {"pfoertner": {"zahlwoerter": False}}
    assert app.checked_entries(aus)["Zahlwörter"].startswith("Sperre aus")
    assert app.checked_entries({})["Zahlwörter"].startswith("Sperre an")
    assert "Zahlwörter frei" in app.status_text(aus, True) and "Zahlwörter" not in app.status_text({}, True)
    assert ("Zahlwörter", app.NUMBER_WORDS) in app.SUBMENUS
