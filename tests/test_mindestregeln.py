"""Die mitgelieferten Sperrlisten sind der Mindeststand (konfig.mindestregeln): Ein Update ersetzt die regeln.toml des Nutzers nie, also darf nichts, was seither dazukam, an ihr hängen. Sie kommt nur dazu."""
import json
import re
import tomllib

import pytest

from dirigent import konfig
from dirigent.pfoertner import ERLAUBT, FRAGEN, VERBOTEN, Lage, gesperrt, pruefe

FRISCH = konfig.lies_regeln(konfig.WURZEL / "regeln.toml")
ROH = tomllib.loads((konfig.WURZEL / "regeln.toml").read_text(encoding="utf-8"))


def eigene(tmp_path, **anders) -> konfig.Regeln:
    """Eine Datei, wie sie älter nicht sein könnte: Von jeder Liste steht nur der erste Eintrag darin, dazu, was der Nutzer selbst eintrug."""
    listen = {n: ROH[n][:1] for n in konfig.REGEL_LISTEN} | anders
    (tmp_path / "regeln.toml").write_text("".join(f"{n} = {json.dumps(w, ensure_ascii=False)}\n" for n, w in listen.items()), encoding="utf-8")
    return konfig.lies_regeln(tmp_path / "regeln.toml")


def klick(name, regeln, prozess="chrome.exe"): return pruefe("left_click", {}, Lage(prozess, "Shop", name, "button"), regeln).art


def test_die_mitgelieferten_listen_stehen_im_paket_und_sind_dieselben():
    """Nach einer Änderung an regeln.toml: python3 werkbank/handbuch.py. Welche Liste etwas erlaubt, steht fest: Eine neue gehört in eine der beiden Gruppen."""
    assert konfig.mindestregeln() == {n: tuple(x.lower() for x in ROH[n]) for n in konfig.MINDESTENS}
    listen = {n for n, w in ROH.items() if isinstance(w, list)}
    assert listen == set(konfig.MINDESTENS) | set(konfig.ERLAUBEN) and not set(konfig.MINDESTENS) & set(konfig.ERLAUBEN)


def test_eine_alte_datei_sperrt_alles_was_eine_frische_sperrt(tmp_path):
    alt = eigene(tmp_path)
    for n in konfig.MINDESTENS:
        assert set(getattr(FRISCH, n)) <= set(getattr(alt, n)), n
    for name in (*FRISCH.nie_druecken, *FRISCH.nie_druecken_teile, *(w.title() for w in FRISCH.nie_druecken_teile), "Complete order", "Kauf abschliessen", "Weiter zur Kasse"):
        assert klick(name, FRISCH) == klick(name, alt) == VERBOTEN, name
    for name in FRISCH.erst_fragen:
        assert klick(name, alt) == klick(name, FRISCH) != ERLAUBT, name
    for titel in (*FRISCH.gesperrte_titel, *FRISCH.zahlwoerter):
        assert gesperrt("chrome.exe", titel, alt) and gesperrt("chrome.exe", titel, FRISCH), titel
    for seite in FRISCH.gesperrte_seiten:
        assert pruefe("webseite", {"url": f"https://{seite}/"}, Lage("chrome.exe"), alt).art == VERBOTEN, seite
    for prozess in FRISCH.enter_sendet:
        assert pruefe("key", {"text": "Return"}, Lage(prozess), alt).art == pruefe("key", {"text": "Return"}, Lage(prozess), FRISCH).art != ERLAUBT, prozess


def test_was_der_nutzer_selbst_eintrug_kommt_dazu(tmp_path):
    neu = eigene(tmp_path, gesperrte_titel=["Bank Musterhausen"], gesperrte_seiten=["bank-musterhausen.example"], nie_druecken=["Spende auslösen"], gesperrte_prozesse=["Tresor.exe"])
    assert gesperrt("chrome.exe", "Willkommen bei Bank Musterhausen", neu) and gesperrt("tresor.exe", "", neu) and klick("Spende auslösen", neu) == VERBOTEN
    assert pruefe("webseite", {"url": "https://bank-musterhausen.example/"}, Lage("chrome.exe"), neu).art == VERBOTEN
    assert klick("Spende auslösen", FRISCH) != VERBOTEN and not gesperrt("tresor.exe", "", FRISCH)
    assert klick("Bezahlen", neu) == VERBOTEN and gesperrt("bitwarden.exe", "", neu)  # und das Mitgelieferte bleibt, auch wenn er es wegliess


def test_was_erlaubt_ist_bestimmt_nur_seine_datei(tmp_path):
    """Hier wäre der Mindeststand eine Lockerung: Strich er eine freie Seite, bliebe sie sonst trotzdem frei."""
    alt = eigene(tmp_path, freie_seiten=["wikipedia.org"], enter_harmlos=["suche"])
    assert alt.freie_seiten == ("wikipedia.org",) and alt.enter_harmlos == ("suche",) and alt.stumme_programme == ()
    frage = {"url": "https://www.galaxus.ch/search?q=lampe"}
    assert pruefe("webseite", frage, Lage("chrome.exe"), alt).art == FRAGEN and pruefe("webseite", frage, Lage("chrome.exe"), FRISCH).art == ERLAUBT


@pytest.mark.parametrize("inhalt", [None, "das ist kein toml", 'nie_druecken = ["kaufen"]\n'])
def test_fehlt_der_mindeststand_startet_das_programm_nicht(tmp_path, monkeypatch, inhalt):
    if inhalt is not None:
        (tmp_path / "mindestregeln.toml").write_text(inhalt, encoding="utf-8")
    konfig.mindestregeln.cache_clear()
    monkeypatch.setattr(konfig, "__file__", str(tmp_path / "konfig.py"))
    try:
        with pytest.raises(konfig.KonfigFehler, match=re.escape("mindestregeln.toml")):
            konfig.lies_regeln(konfig.WURZEL / "regeln.toml")
    finally:
        konfig.mindestregeln.cache_clear()
