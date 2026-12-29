"""Die mitgelieferten Sperrlisten sind der Mindeststand (configuration.minimum_rules): Ein Update ersetzt die regeln.toml des Nutzers nie, also darf nichts, was seither dazukam, an ihr hängen. Sie kommt nur dazu."""
import json
import re
import tomllib

import pytest

from dirigent import configuration
from dirigent.gatekeeper import ALLOWED, ASK, FORBIDDEN, Target, why_blocked, check

FRISCH = configuration.read_rules(configuration.ROOT / "regeln.toml")
ROH = tomllib.loads((configuration.ROOT / "regeln.toml").read_text(encoding="utf-8"))


def eigene(tmp_path, **anders) -> configuration.Rules:
    """Eine Datei, wie sie älter nicht sein könnte: Von jeder Liste steht nur der erste Eintrag darin, dazu, was der Nutzer selbst eintrug."""
    listen = {n: ROH[n][:1] for n in configuration.RULE_LISTS} | anders
    (tmp_path / "regeln.toml").write_text("".join(f"{n} = {json.dumps(w, ensure_ascii=False)}\n" for n, w in listen.items()), encoding="utf-8")
    return configuration.read_rules(tmp_path / "regeln.toml")


def klick(name, regeln, prozess="chrome.exe"): return check("left_click", {}, Target(prozess, "Shop", name, "button"), regeln).kind


def test_die_mitgelieferten_listen_stehen_im_paket_und_sind_dieselben():
    """Nach einer Änderung an regeln.toml: python3 werkbank/handbuch.py. Welche Liste etwas erlaubt, steht fest: Eine neue gehört in eine der beiden Gruppen."""
    assert configuration.minimum_rules() == {n: tuple(x.lower() for x in ROH[n]) for n in configuration.MINIMUM_LISTS}
    listen = {n for n, w in ROH.items() if isinstance(w, list)}
    assert listen == set(configuration.MINIMUM_LISTS) | set(configuration.ALLOWING_LISTS) and not set(configuration.MINIMUM_LISTS) & set(configuration.ALLOWING_LISTS)


def test_eine_alte_datei_sperrt_alles_was_eine_frische_sperrt(tmp_path):
    alt = eigene(tmp_path)
    for n in configuration.MINIMUM_LISTS:
        assert set(getattr(FRISCH, n)) <= set(getattr(alt, n)), n
    for name in (*FRISCH.nie_druecken, *FRISCH.nie_druecken_teile, *(w.title() for w in FRISCH.nie_druecken_teile), "Complete order", "Kauf abschliessen", "Weiter zur Kasse"):
        assert klick(name, FRISCH) == klick(name, alt) == FORBIDDEN, name
    for name in FRISCH.erst_fragen:
        assert klick(name, alt) == klick(name, FRISCH) != ALLOWED, name
    for titel in (*FRISCH.gesperrte_titel, *FRISCH.zahlwoerter):
        assert why_blocked("chrome.exe", titel, alt) and why_blocked("chrome.exe", titel, FRISCH), titel
    for seite in FRISCH.gesperrte_seiten:
        assert check("webseite", {"url": f"https://{seite}/"}, Target("chrome.exe"), alt).kind == FORBIDDEN, seite
    for prozess in FRISCH.enter_sendet:
        assert check("key", {"text": "Return"}, Target(prozess), alt).kind == check("key", {"text": "Return"}, Target(prozess), FRISCH).kind != ALLOWED, prozess


def test_was_der_nutzer_selbst_eintrug_kommt_dazu(tmp_path):
    neu = eigene(tmp_path, gesperrte_titel=["Bank Musterhausen"], gesperrte_seiten=["bank-musterhausen.example"], nie_druecken=["Spende auslösen"], gesperrte_prozesse=["Tresor.exe"])
    assert why_blocked("chrome.exe", "Willkommen bei Bank Musterhausen", neu) and why_blocked("tresor.exe", "", neu) and klick("Spende auslösen", neu) == FORBIDDEN
    assert check("webseite", {"url": "https://bank-musterhausen.example/"}, Target("chrome.exe"), neu).kind == FORBIDDEN
    assert klick("Spende auslösen", FRISCH) != FORBIDDEN and not why_blocked("tresor.exe", "", FRISCH)
    assert klick("Bezahlen", neu) == FORBIDDEN and why_blocked("bitwarden.exe", "", neu)  # und das Mitgelieferte bleibt, auch wenn er es wegliess


def test_was_erlaubt_ist_bestimmt_nur_seine_datei(tmp_path):
    """Hier wäre der Mindeststand eine Lockerung: Strich er eine freie Seite, bliebe sie sonst trotzdem frei."""
    alt = eigene(tmp_path, freie_seiten=["wikipedia.org"], enter_harmlos=["suche"])
    assert alt.freie_seiten == ("wikipedia.org",) and alt.enter_harmlos == ("suche",) and alt.stumme_programme == ()
    frage = {"url": "https://www.galaxus.ch/search?q=lampe"}
    assert check("webseite", frage, Target("chrome.exe"), alt).kind == ASK and check("webseite", frage, Target("chrome.exe"), FRISCH).kind == ALLOWED


@pytest.mark.parametrize("inhalt", [None, "das ist kein toml", 'nie_druecken = ["kaufen"]\n'])
def test_fehlt_der_mindeststand_startet_das_programm_nicht(tmp_path, monkeypatch, inhalt):
    if inhalt is not None:
        (tmp_path / "mindestregeln.toml").write_text(inhalt, encoding="utf-8")
    configuration.minimum_rules.cache_clear()
    monkeypatch.setattr(configuration, "__file__", str(tmp_path / "configuration.py"))
    try:
        with pytest.raises(configuration.ConfigError, match=re.escape("mindestregeln.toml")):
            configuration.read_rules(configuration.ROOT / "regeln.toml")
    finally:
        configuration.minimum_rules.cache_clear()
