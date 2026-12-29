"""Eigene Ergänzung dirigent/einstellungen.privat.toml: füllt nur auf, was in einstellungen.toml fehlt."""
import re
import subprocess
import tomllib

import pytest

from dirigent import configuration

ERGAENZUNG = """[freigabe]
countdown_nur_mit_taste = false

[schwarm]
nur_fuer_den_test = 2
"""
PRIVAT = ERGAENZUNG


def ohne_tabellen(text: str, *namen: str) -> str:
    """Wie eine ältere einstellungen.toml: ohne diese Tabellen (ein Update ersetzt einstellungen.toml nie)."""
    for n in namen:
        text = re.sub(rf"(?ms)^\[{n}\][^\n]*\n.*?(?=^\[|\Z)", "", text)
    return text


def wurzel(tmp_path, einstellungen: str, privat: str | None = PRIVAT):
    (tmp_path / "einstellungen.toml").write_text(einstellungen, encoding="utf-8")
    (tmp_path / "regeln.toml").write_text((configuration.ROOT / "regeln.toml").read_text(encoding="utf-8"), encoding="utf-8")
    if privat is not None:
        (tmp_path / "dirigent").mkdir(exist_ok=True)
        (tmp_path / configuration.PRIVATE_FILE).write_text(privat, encoding="utf-8")
    return tmp_path


def alt():
    text = (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8")
    text = re.sub(r"(?m)^countdown_nur_mit_taste = .*\n", "", text)  # wie eine ältere einstellungen.toml ohne diesen Schlüssel
    return text


def test_ergaenze_fuellt_nur_fehlendes_auf():
    roh = {"gehirn": {"modell": "a"}, "ohr": {"modus": "immer"}, "x": 1}
    ergebnis = configuration.fill_in(roh, {"gehirn": {"modell": "b", "neu": True}, "schwarm": {"weg": "q"}, "x": 2, "y": 3})
    assert ergebnis is roh
    assert roh == {"gehirn": {"modell": "a", "neu": True}, "ohr": {"modus": "immer"}, "x": 1, "schwarm": {"weg": "q"}, "y": 3}


def test_ergaenze_kopiert_tabellen():
    privat = {"schwarm": {"weg": "q"}}
    roh = configuration.fill_in({}, privat)
    roh["schwarm"]["weg"] = "anders"
    assert privat["schwarm"]["weg"] == "q"


def test_ergaenzung_fuellt_einen_schluessel_in_vorhandener_tabelle(tmp_path):
    """[freigabe] steht in einstellungen.toml, countdown_nur_mit_taste nicht: Die Ergänzung bringt genau diesen Schlüssel."""
    w = wurzel(tmp_path, alt(), privat=ERGAENZUNG)
    k = configuration.read(w)
    assert k["freigabe"]["countdown_nur_mit_taste"] is False and configuration.countdown_needs_key(k) is False
    assert k["freigabe"]["warten_s"] == tomllib.loads(alt())["freigabe"]["warten_s"] and k["schwarm"]["nur_fuer_den_test"] == 2
    eigen = alt().replace("[freigabe]", "[freigabe]\ncountdown_nur_mit_taste = true", 1)
    assert configuration.countdown_needs_key(configuration.read(wurzel(tmp_path, eigen, privat=ERGAENZUNG))) is True  # eigene Datei gewinnt


def test_kaputte_ergaenzung_haelt_den_start_an(tmp_path):
    w = wurzel(tmp_path, alt(), privat="[freigabe\nan = ")
    with pytest.raises(configuration.ConfigError, match="einstellungen.privat.toml"):
        configuration.read(w)


def test_ohne_ergaenzung_gilt_einstellungen_toml(tmp_path):
    k = configuration.read(wurzel(tmp_path, alt(), privat=None))
    assert "countdown_nur_mit_taste" not in k["freigabe"] and configuration.countdown_needs_key(k) is True


