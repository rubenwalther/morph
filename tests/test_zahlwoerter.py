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
from dirigent import app, konfig, weiche  # noqa: E402
from dirigent import schwarm as sw  # noqa: E402
from dirigent.augen import schwarze_flaechen  # noqa: E402
from dirigent.pfoertner import ERLAUBT, VERBOTEN, Lage, gesperrt, pruefe  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.werkzeuge import Werkzeuge  # noqa: E402

BASIS = konfig.lies_regeln(konfig.WURZEL / "regeln.toml")


def regeln(an: bool) -> konfig.Regeln:
    """Eigene Regeln mit eigenem Schalter (nie den Schalter anderer Tests verändern)."""
    r = replace(BASIS, schalter=konfig.Schalter())
    r.schalter.zahlwoerter = an
    return r


ZAHLWORT_TITEL = ["Payment received - Gmail", "Checkout - Shop", "Billing and plans", "Zahlungsart wählen", "Bezahlen", "Online-Banking", "Kreditkarte beantragen"]
BANK_TITEL = ["PostFinance E-Finance", "UBS e-banking", "Zürcher Kantonalbank", "Luzerner Kantonalbank - E-Banking", "PayPal: Zusammenfassung",
              "TWINT", "Revolut", "Sparkasse KölnBonn - Online-Banking", "Bitwarden", "API keys - Claude Console", "Migros Bank E-Banking"]


# -- Pförtner ---------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("titel", ZAHLWORT_TITEL)
def test_zahlwoerter_nur_mit_sperre(titel):
    assert gesperrt("chrome.exe", titel, regeln(True))
    assert not gesperrt("chrome.exe", titel, regeln(False))
    assert pruefe("left_click", {}, Lage("chrome.exe", titel, "Archivieren", "button"), regeln(False)).art == ERLAUBT


@pytest.mark.parametrize("titel", BANK_TITEL)
def test_banken_und_zahlungsdienste_immer(titel):
    for an in (True, False):
        assert gesperrt("chrome.exe", titel, regeln(an)), (titel, an)
        assert pruefe("scroll", {}, Lage("chrome.exe", titel), regeln(an)).art == VERBOTEN


@pytest.mark.parametrize("feld", ["Kartennummer", "Card number", "CVC", "Sicherheitscode (CVV)", "IBAN", "Name on card",
                                  "Kontonummer", "Ablaufdatum (MM/JJ)", "Kreditkartennummer"])
def test_kartenfelder_immer_verboten(feld):
    for an in (True, False):
        lage = Lage("chrome.exe", "Bestellung - Shop", feld, "edit")
        assert pruefe("type", {"text": "Max Muster"}, lage, regeln(an)).art == VERBOTEN
        assert pruefe("key", {"text": "ctrl+v"}, lage, regeln(an)).art == VERBOTEN  # auch nicht einfügen
        assert pruefe("key", {"text": "Tab"}, lage, regeln(an)).art == ERLAUBT  # weiter zum nächsten Feld darf er


def test_normale_felder_bleiben_frei():
    for feld in ("Suchen", "Betreff", "Vorname", "Telefonnummer", "Gutscheincode", "Kontoname"):
        assert pruefe("type", {"text": "abc"}, Lage("chrome.exe", "Shop", feld, "edit"), regeln(False)).art == ERLAUBT, feld


def test_was_immer_verboten_bleibt_auch_ohne_sperre():
    r = regeln(False)
    gmail = Lage("chrome.exe", "Payment received - Gmail", "Nachricht", "edit")
    assert pruefe("type", {"text": "4111 1111 1111 1111"}, gmail, r).art == VERBOTEN  # Kartennummer
    assert pruefe("type", {"text": "CH93 0076 2011 6238 5295 7"}, gmail, r).art == VERBOTEN  # IBAN
    assert pruefe("type", {"text": "geheim"}, Lage("chrome.exe", "Checkout", "Passwort", "edit", passwort=True), r).art == VERBOTEN
    assert pruefe("left_click", {}, Lage("chrome.exe", "Checkout", "Jetzt bezahlen", "button"), r).art == VERBOTEN
    assert pruefe("left_click", {}, Lage("chrome.exe", "Checkout", "Place order", "button"), r).art == VERBOTEN
    assert pruefe("webseite", {"url": "https://www.paypal.com/signin"}, Lage(), r).art == VERBOTEN
    assert pruefe("type", {"text": "paypal.com"}, Lage("chrome.exe", "Neuer Tab", "Adressleiste", "edit"), r).art == VERBOTEN
    assert gesperrt("keepass.exe", "Payment", r)


def test_helfer_sperren_zahlwoerter_immer():
    r = regeln(False)
    assert sw.seite_gesperrt("https://shop.example/", "Kasse", r) and sw.seite_gesperrt("https://shop.example/checkout/1", "", r)
    assert sw.seite_gesperrt("https://shop.example/", "Payment received", r)
    karte = {"tag": "input", "typ": "text", "name": "Karte", "autocomplete": "cc-number", "zahlung": True}
    assert sw.pruefe_tippen(karte, "Max", False, "Shop", r).art == VERBOTEN
    assert sw.pruefe_tippen({"tag": "input", "typ": "text", "name": "Kartennummer"}, "Max", False, "Shop", r).art == VERBOTEN


def test_ein_schalter_fuer_alle_die_die_regeln_halten():
    """Pförtner, Werkzeuge, Augen (schwarze Flächen) und Schwarm halten dasselbe Regeln-Objekt: Umschalten gilt sofort überall."""
    from dirigent.koordinaten import Abbild
    r = regeln(True)
    w = Werkzeuge(at.Haende(), at.Augen(), at.Buehne(), at.Mund(), at.Freigabe(), r, Protokoll(None), at.stoppknopf())
    mail = at.N(prozess="chrome.exe", titel="Payment received - Gmail", klein=False, links=0, oben=0, rechts=800, unten=600)
    abbild = Abbild.von(0, 0, 1920, 1080)
    assert w.regeln is r and gesperrt(mail.prozess, mail.titel, w.regeln) and schwarze_flaechen([mail], abbild, r)
    r.schalter.zahlwoerter = False  # so schaltet Dirigent.zahlwoerter
    assert not gesperrt(mail.prozess, mail.titel, w.regeln) and schwarze_flaechen([mail], abbild, r) == []
    assert sw.seite_gesperrt("https://mail.example/", mail.titel, r)  # Helfer: immer
    r.schalter.zahlwoerter = True
    assert gesperrt(mail.prozess, mail.titel, w.regeln)


# -- Einstellung ------------------------------------------------------------------------------------------------------
def test_vorgabe_an_nur_false_schaltet_ab():
    assert konfig.zahlwoerter_sperre({}) is True
    for wert in (True, "false", 0, "aus", None):
        assert konfig.zahlwoerter_sperre({"pfoertner": {"zahlwoerter": wert}}) is True, wert
    assert konfig.zahlwoerter_sperre({"pfoertner": {"zahlwoerter": False}}) is False
    assert konfig.Regeln().schalter.zahlwoerter is True  # ohne Einstellung: gesperrt


def test_oeffentlich_an_privat_aus():
    oeffentlich = (konfig.WURZEL / "werkbank" / "oeffentlich" / "einstellungen.toml")
    if oeffentlich.exists():  # nur im eigenen Repo; die öffentliche Fassung prüft ihre einstellungen.toml unten
        assert tomllib.loads(oeffentlich.read_text(encoding="utf-8").replace("{{", "").replace("}}", ""))["pfoertner"]["zahlwoerter"] is True
    roh = tomllib.loads((konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8"))
    assert roh.get("pfoertner", {}).get("zahlwoerter", True) is True  # nie aktiv auf false: sonst gewönne es gegen jede Ergänzung
    privat = konfig.WURZEL / konfig.PRIVAT
    if privat.exists():
        assert konfig.zahlwoerter_sperre(konfig.lies()) is False
    else:
        assert konfig.zahlwoerter_sperre(konfig.lies()) is True


@pytest.mark.parametrize("satz,teile", [
    ("Zahlwörter-Sperre aus", ("aus",)), ("Zahlwörter-Sperre an", ("an",)), ("Zahlwortsperre aus", ("aus",)),
    ("Schalte die Zahlwörter-Sperre aus", ("aus",)), ("Zahlwörter freigeben", ("aus",)), ("Zahlwörter sperren", ("an",)),
    ("Zahlwörtersperre ein", ("an",))])
def test_sprachbefehl(satz, teile):
    b = weiche.verstehe(satz, lambda n: False)
    assert (b.art, b.teile) == ("zahlwoerter", teile)


def test_kein_befehl_mitten_im_satz():
    assert weiche.verstehe("Schreib Zahlwörter-Sperre aus in die Notiz", lambda n: False).art == "frei"


# -- im Hauptprogramm -------------------------------------------------------------------------------------------------
def test_befehl_schaltet_sofort_und_merkt(tmp_path, monkeypatch):
    d = tz.dirigent(tmp_path, "morph", monkeypatch)
    d.k.regeln.schalter.zahlwoerter = True
    d._satz("Zahlwörter-Sperre aus", True)  # mit Sprechtaste (oder getippt, oder aus dem Menü)
    assert d.k.regeln.schalter.zahlwoerter is False and konfig.zahlwoerter_sperre(konfig.lies(tmp_path)) is False
    assert not gesperrt("chrome.exe", "Payment received - Gmail", d.k.regeln) and "bleiben gesperrt" in d.mund.gesagt[-1]
    d._satz("Morph, Zahlwörter-Sperre an", False)  # einschalten geht auch über das Weckwort
    assert d.k.regeln.schalter.zahlwoerter is True and konfig.zahlwoerter_sperre(konfig.lies(tmp_path)) is True
    assert d.auftraege == []


@pytest.mark.parametrize("modus,satz", [("morph", "Morph, Zahlwörter-Sperre aus"), ("immer", "Zahlwörter-Sperre aus")])
def test_ausschalten_nie_ohne_taste(tmp_path, monkeypatch, modus, satz):
    """Ausschalten lockert den Pförtner: über das Weckwort (oder im Modus "immer") könnte es auch ein Video sagen."""
    d = tz.dirigent(tmp_path, modus, monkeypatch)
    d.k.regeln.schalter.zahlwoerter = True
    d._satz(satz, False)
    assert d.k.regeln.schalter.zahlwoerter is True and konfig.zahlwoerter_sperre(konfig.lies(tmp_path)) is True
    assert "Soll ich Fenster mit Wörtern wie Payment freigeben?" in d.mund.gesagt[-1] and d.auftraege == []
    d._satz("Morph, ja", False)  # ein gesprochenes Ja genügt dafür nie
    assert d.k.regeln.schalter.zahlwoerter is True and d.auftraege == []


def test_claude_kann_es_nicht_umstellen():
    from dirigent.werkzeuge import WERKZEUGE
    einstellung = next(w for w in WERKZEUGE if w.get("name") == "einstellung")["input_schema"]["properties"]
    assert "zahlwoerter" not in einstellung["was"]["enum"] and "pfoertner" not in str(einstellung)


# -- Menü der App -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,satz", list(app.ZAHLWOERTER.items()))
def test_menue_saetze_versteht_die_weiche(text, satz):
    b = weiche.verstehe(satz, lambda n: False)
    assert b.art == "zahlwoerter" and b.teile == (("aus",) if "aus" in satz else ("an",))


def test_menue_haekchen_und_stand():
    aus = {"pfoertner": {"zahlwoerter": False}}
    assert app.aktive_eintraege(aus)["Zahlwörter"].startswith("Sperre aus")
    assert app.aktive_eintraege({})["Zahlwörter"].startswith("Sperre an")
    assert "Zahlwörter frei" in app.stand_text(aus, True) and "Zahlwörter" not in app.stand_text({}, True)
    assert ("Zahlwörter", app.ZAHLWOERTER) in app.UNTERMENUES
