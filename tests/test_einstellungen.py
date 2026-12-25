"""Die Liste aller Einstellungen (einstellungen.py): Es fehlt keine, ihre festen Sätze gehen wirklich, und das Menü, Claude und eine Oberfläche bekommen dasselbe."""
import re
import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import app, einstellungen as e, konfig, leitung, texte, werkzeuge, windows  # noqa: E402
from dirigent.weiche import nur_mit_taste, verstehe  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401

VORLAGE = konfig.WURZEL / "werkbank" / "oeffentlich" / "einstellungen.toml"  # nur im privaten Repo
DATEIEN = [p for p in (konfig.WURZEL / "einstellungen.toml", konfig.WURZEL / konfig.PRIVAT, VORLAGE) if p.is_file()]


def roh(pfad): return tomllib.loads(re.sub(r"\{\{(\w+)\}\}", lambda m: m[1].lower(), pfad.read_text(encoding="utf-8")))
def datei(): return konfig.lies(konfig.WURZEL).werte


# -- Es fehlt keine -------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("pfad", DATEIEN, ids=lambda p: "/".join(p.parts[-2:]))
def test_keine_einstellung_fehlt_in_der_liste(pfad):
    """Rot nach einer neuen Einstellung? Dann in einstellungen.EINSTELLUNGEN beschreiben, oder mit Grund nach AUSGENOMMEN."""
    assert e.fehlend(roh(pfad)) == []


def test_auch_was_nur_im_kommentar_steht_ist_dabei():
    """"# ja_ohne_taste: Vorgabe false ..." und was der Code sonst noch liest."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in DATEIEN)
    genannt = set(re.findall(r"(?m)^# (?:\[\w+\] )?(\w+): (?:Vorgabe|Fenster)", text))
    assert not DATEIEN[1:] or len(genannt) >= 4
    assert genannt <= {x.schluessel for x in e.EINSTELLUNGEN}
    quelle = "\n".join(p.read_text(encoding="utf-8") for p in (konfig.WURZEL / "dirigent").glob("*.py") if p.name not in ("einstellungen.py", "texte.py"))
    for tabelle in ("gehirn", "ohr", "mund", "freigabe", "tasten", "kosten"):
        for name in set(re.findall(rf'(?:\.k|\bk)(?:\.werte)?\["{tabelle}"\](?:\["|\.get\(")(\w+)"', quelle)):
            assert f"{tabelle}.{name}" in {**e.NACH_ID, **e.AUSGENOMMEN}, f"[{tabelle}] {name}"


def test_eine_neue_einstellung_faellt_auf():
    assert e.fehlend({"buehne": {"aussehen": "hell", "funkeln": True}, "seiten": {"x": "y"}, "neu": {"a": 1}}) == ["buehne.funkeln", "neu.a"]


def test_was_ausgenommen_ist_hat_einen_grund():
    assert all(len(grund) > 15 for grund in e.AUSGENOMMEN.values()) and not set(e.AUSGENOMMEN) & set(e.NACH_ID)


# -- Jede ist verständlich -----------------------------------------------------------------------------------------------------------------------------------
def test_jede_hat_einen_namen_und_einen_satz_in_beiden_sprachen():
    deutsch = re.compile(r"[äöüß]|\b(?:und|nicht|der|die|das|mit|für)\b")
    assert len(e.NACH_ID) == len(e.EINSTELLUNGEN)
    for x in e.EINSTELLUNGEN:
        assert x.gruppe in e.GRUPPEN and x.gilt in (e.SOFORT, e.AUFTRAG, e.NEUSTART), x.id
        for paar in (x.name, x.was, *(w.name for w in x.werte)):
            assert paar[0] and paar[1] and not deutsch.search(paar[1]), (x.id, paar)
        assert len(x.name[0]) <= 45 and 15 <= len(x.was[0]) <= 150 and x.was[0].endswith((".", "»)")) and "[" not in x.was[0], x.id
        assert not re.search(r"\bSie (?!steht)|\bIhr|\bdu\b|\bdein", x.was[0]), x.id  # dieselbe Erklärung für du und Sie


def test_die_vorgaben_stimmen_mit_der_oeffentlichen_datei():
    if not VORLAGE.is_file():
        return
    werte = roh(VORLAGE)
    for x in e.EINSTELLUNGEN:
        teil = werte.get(x.tabelle, {})
        if x.schluessel in teil and x.id not in ("ohr.sprache", "ohr.modus", "ohr.weckwoerter"):  # dort heisst er anders und spricht zuerst Englisch
            assert teil[x.schluessel] == x.vorgabe, x.id


# -- Experimente: ihre Vorgabe steht im Programm, nicht in der Datei ---------------------------------------------------------------------------------------------
EXPERIMENTE = [x for x in e.EINSTELLUNGEN if x.gruppe == "versuche" and x.art == "schalter"]


def vorlage() -> str:
    """Was ein neuer Nutzer bekommt: im eigenen Repo die Vorlage, öffentlich die Datei selbst."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: m[1].lower(), (VORLAGE if VORLAGE.is_file() else konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8"))


def test_experimente_stehen_in_der_vorlage_nur_auskommentiert():
    """Ein Update ersetzt einstellungen.toml nie. Stünde dort "reflexe = true", bliebe es bei jedem an, der diese Fassung frisch installierte, auch wenn die nächste ihn ab Werk ausschaltet."""
    text = vorlage()
    frisch, gezeigt = tomllib.loads(text), tomllib.loads(re.sub(r"(?m)^# (?=\w+ = )", "", text))
    assert len(EXPERIMENTE) >= 15 and not [x.id for x in EXPERIMENTE if x.schluessel in frisch.get(x.tabelle, {})]
    assert {x.id: gezeigt[x.tabelle].get(x.schluessel) for x in EXPERIMENTE} == {x.id: x.vorgabe for x in EXPERIMENTE}  # zu sehen sind sie trotzdem, mit der wahren Vorgabe
    assert {x.id: e.gilt_jetzt(x, frisch) for x in EXPERIMENTE} == {x.id: x.vorgabe for x in EXPERIMENTE}


@pytest.mark.parametrize("x", EXPERIMENTE, ids=lambda x: x.id)
def test_ein_experiment_laesst_sich_aus_der_vorlage_umschalten(tmp_path, monkeypatch, x):
    """Aus der App, auch wenn er gerade nicht läuft: Die auskommentierte Zeile wird zur gültigen. Zwei Zeilen zum selben Schalter, die sich widersprechen, liest niemand richtig."""
    pfad = tmp_path / "einstellungen.toml"
    pfad.write_text(vorlage(), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    vorher = pfad.read_text(encoding="utf-8").splitlines()
    for neu in (not x.vorgabe, x.vorgabe):
        e.nur_datei(konfig.lies_nachsichtig(tmp_path), x.id, neu)
        text = pfad.read_text(encoding="utf-8")
        assert tomllib.loads(text)[x.tabelle][x.schluessel] is neu and e.gilt_jetzt(x, konfig.lies_nachsichtig(tmp_path)) is neu
        teil = re.search(rf"(?ms)^\[{x.tabelle}\].*?(?=^\[|\Z)", text)[0]
        assert re.findall(rf"(?m)^(?:# )?{x.schluessel} = \w+", teil) == [f"{x.schluessel} = {str(neu).lower()}"]
        assert len(text.splitlines()) == len(vorher) and sum(a != b for a, b in zip(vorher, text.splitlines())) == 1  # sonst bleibt alles, samt den Erklärungen


# -- Die festen Sätze -----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("x, w", [(x, w) for x in e.EINSTELLUNGEN for w in x.werte if w.satz[0]], ids=lambda v: getattr(v, "id", str(getattr(v, "wert", v))))
def test_jeder_satz_stellt_genau_das_um(x, w):
    de, en = verstehe(w.satz[0]), verstehe(w.satz[1])
    assert de.art not in ("frei", "leer") and (de.art, de.teile) == (en.art, en.teile), w.satz
    assert w.mehr == (nur_mit_taste(de) == "immer"), "gibt ihm mehr Rechte: genau dann, wenn es die Taste immer braucht"


@pytest.mark.parametrize("ident, wert", [(x.id, w.wert) for x in e.EINSTELLUNGEN for w in x.werte if w.satz[0] and not x.werkzeug and x.tabelle not in ("schwarm",)])
def test_ein_klick_stellt_um_und_steht_in_der_datei(bau, ident, wert):  # noqa: F811
    d = bau()
    d.vorwaermen, d._auftrag_mit_taste = lambda: None, False
    x = e.NACH_ID[ident]
    e.setze(d, ident, wert)
    assert e.gilt_jetzt(x, d.k.werte) == wert and e.gilt_jetzt(x, datei()) == wert


def test_claude_kann_alles_was_einen_satz_hat():
    kann = {(b.art, b.teile) for b in map(verstehe, werkzeuge.UMSTELLEN)}
    for x in e.EINSTELLUNGEN:
        for w in x.werte:
            assert not w.satz[0] or x.werkzeug in ("modell", "weg", "konto") or (verstehe(w.satz[0]).art, verstehe(w.satz[0]).teile) in kann, (x.id, w.wert)
    assert e.auf_englisch("Nenn dich Nova") == "Call yourself Nova" and e.auf_englisch("Hör immer zu") == "Always listen" and e.auf_englisch("Irgendwas") == "Irgendwas"


def test_das_menue_kommt_aus_der_liste():
    assert app.UNTERMENUES == e.menue() and [t for t, _ in app.UNTERMENUES] == ["Modell", "Weg", "Konto", "Zuhören", "Video", "Aussehen", "Bildschirm", "Karten", "Zahlwörter", "Persistent-Modus"]
    assert {x.menue for x in e.EINSTELLUNGEN if x.menue} == {t for t, _ in e.menue()}
    for titel, eintraege in e.menue():
        assert len(eintraege) >= 2 and all(eintraege.values()), titel


# -- Für eine Oberfläche ----------------------------------------------------------------------------------------------------------------------------------------
def test_was_gerade_gilt_je_kennung():
    import json
    werte = {"buehne": {"aussehen": "hell", "figur": 1.25}, "ohr": {"name": "Nova", "modus": "immer"}, "gehirn": {"modell": "claude-opus-5-6"}}
    jetzt = e.jetzt(werte)
    assert set(jetzt) == {*e.NACH_ID, e.HOERT} and json.loads(json.dumps(jetzt)) == jetzt
    assert (jetzt["buehne.aussehen"], jetzt["buehne.figur"], jetzt["buehne.schrift"], jetzt["ohr.name"], jetzt["gehirn.modell"], jetzt["kosten.je_tag"]) == ("hell", 1.25, 1.0, "Nova", "claude-opus-5-6", 5.0)
    assert set(e.TASTEN) == set(windows.SPRECHTASTEN)


@pytest.mark.parametrize("ohr, hoert", [({}, "name"), ({"immer_zuhoeren": False}, "taste"), ({"modus": "immer"}, "immer"), ({"modus": "immer", "immer_zuhoeren": False}, "immer"), ({"modus": "morph", "immer_zuhoeren": True}, "name")])
def test_worauf_er_hoert_ist_eine_wahl(ohr, hoert):
    assert e.hoert({"ohr": ohr}) == hoert


def test_worauf_er_hoert_gilt_sofort(bau):  # noqa: F811
    """Zwei Zeilen in der Datei, eine Wahl in der App. Wer von "immer" auf "nur die Taste" geht, wird sofort nicht mehr belauscht."""
    d = bau()
    for wahl, ohne_taste in (("immer", True), ("taste", False), ("name", True), ("taste", False)):
        e.setze(d, e.HOERT, wahl)
        assert e.hoert(d.k.werte) == e.hoert(datei()) == wahl and d.ohr.zuhoeren.is_set() is ohne_taste, wahl
    assert d.mund.gesagt == []
    with pytest.raises(e.FalscherWert):
        e.setze(d, e.HOERT, "nie")


def test_aus_heisst_aus_auch_ohne_taste(bau):  # noqa: F811
    """Ein Klick ist so gut wie die Sprechtaste: Vorher blieb der Persistent-Modus an, wenn man ihn dort ausschaltete, denn "aus" ohne Taste gilt nur für den laufenden Auftrag."""
    d = bau()
    e.setze(d, "dauer.immer", True)
    assert konfig.persistent(d.k) and konfig.persistent(konfig.lies(konfig.WURZEL))
    e.setze(d, "dauer.immer", False)
    assert not konfig.persistent(d.k) and not konfig.persistent(konfig.lies(konfig.WURZEL))


@pytest.mark.parametrize("ident, wert, grund", [("gehirn.weg", "abo", "Claude Code"), ("gehirn.weg", "api", "Schlüssel")])
def test_was_noch_fehlt_ist_ein_nein_mit_grund(bau, monkeypatch, ident, wert, grund):  # noqa: F811
    from dirigent import abo
    d = bau()
    monkeypatch.setattr(abo, "finde_claude", lambda: None)
    d.api_bereit, d.weg = lambda: False, "lokal"
    d.k["gehirn"]["weg"] = "lokal"
    with pytest.raises(e.FalscherWert, match=grund):
        e.setze(d, ident, wert)
    assert d.weg == "lokal" and d.mund.gesagt == []


def test_was_an_einem_wert_haengt_gilt_mit(bau):  # noqa: F811
    d = bau()
    e.setze(d, "freigabe.countdown_s", 5)
    e.setze(d, "kosten.je_tag", 2)
    assert d.freigabe.countdown_s == 5 and d.kostenbuch.grenzen[1] == 2.0
    e.setze(d, "buehne.videomodus", True)
    e.setze(d, "buehne.video_stumm", False)
    assert d.mund.stumm is False
    e.setze(d, "buehne.video_stumm", True)
    assert d.mund.stumm is True
    e.setze(d, "augen.bildschirm", "2")
    assert konfig.arbeitsschirm(d.k) == "2"


def test_ohne_ihn_steht_es_nur_in_der_datei(bau):  # noqa: F811
    bau()
    e.nur_datei(datei(), "buehne.schrift", 1.3)
    e.nur_datei(datei(), e.HOERT, "taste")
    assert konfig.groesse({"buehne": datei()["buehne"]}, "schrift") == 1.3 and e.hoert(datei()) == "taste"
    with pytest.raises(e.FalscherWert) as f:
        e.nur_datei(datei(), "ohr.name", "Max")
    assert f.value.nochmals and "Nochmals eingeben" in str(f.value)
    e.nur_datei(datei(), "ohr.name", "Max", trotzdem=True)
    assert datei()["ohr"]["name"] == "Max"


@pytest.mark.parametrize("ident, wert, steht", [("kosten.je_tag", 7.5, 7.5), ("freigabe.countdown_s", "5", 5), ("mund.tempo", 1.2, "1.2"), ("gehirn.lokal_modell", " llava ", "llava"), ("gehirn.mitzeichnen", False, False), ("nutzer.name", "Alex", "Alex"), ("nutzer.name", "", ""),
                                                 ("ohr.modell_cpu", "medium", "medium"), ("freigabe.ja_ohne_taste", True, True)])
def test_zahlen_texte_und_schalter_ohne_satz(bau, ident, wert, steht):  # noqa: F811
    d = bau()
    d.vorwaermen, d.mund.stimme_neu, d.w.prozess_von_pid = lambda: None, lambda: None, lambda pid: ""
    e.setze(d, ident, wert)
    x = e.NACH_ID[ident]
    assert datei()[x.tabelle][x.schluessel] == steht and type(datei()[x.tabelle][x.schluessel]) is type(steht)


@pytest.mark.parametrize("ident, wert", [("kosten.je_tag", 0), ("kosten.je_tag", "viel"), ("kosten.je_tag", True), ("kosten.je_tag", float("nan")), ("buehne.aussehen", "rosa"), ("buehne.zeiger", "ja"), ("gibt.esnicht", 1), ("gehirn.lokal_modell", 'x" \n[kosten]'),
                                         ("tasten.sprechen", "lctrl"), ("tasten.sprechen", "pause"), ("tasten.stopp", ""), ("buehne.figur", 1.1), ("buehne.figur", True), ("ohr.weckwoerter", ["x"]), ("mund.piper", "x" * 300), ("nutzer.name", "42"), ("ohr.name", "R2D2")])
def test_unsinn_kommt_nie_in_die_datei(bau, ident, wert):  # noqa: F811
    d, vorher = bau(), (konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8")
    with pytest.raises(e.FalscherWert):
        e.setze(d, ident, wert)
    assert (konfig.WURZEL / "einstellungen.toml").read_text(encoding="utf-8") == vorher


def test_die_leitung_antwortet_mit_dem_neuen_stand(bau, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setenv(leitung.KENNT, "1")
    d = bau()
    assert leitung.nimm(d, '[app] setze {"id": "buehne.aussehen", "wert": "hell"}') and konfig.aussehen(d.k) == "hell"
    assert leitung.alles_draussen()
    nachrichten = [leitung.lies(z) for z in capsys.readouterr().out.splitlines() if z.startswith("[app] ")]
    assert nachrichten[0] == ("gesetzt", {"id": "buehne.aussehen", "gilt": "sofort", "wert": "hell"}) and nachrichten[1][0] == "stand" and nachrichten[1][1]["werte"]["buehne.aussehen"] == "hell"
    leitung.nimm(d, '[app] setze {"id": "buehne.aussehen", "wert": "rosa"}')
    assert leitung.alles_draussen() and "fehler" in leitung.lies(capsys.readouterr().out.splitlines()[0])[1]
    assert not leitung.nimm(d, "Öffne Word") and not leitung.nimm(d, "[app] kaputt {")  # ein Satz bleibt ein Satz


def test_merke_schreibt_zahlen_als_zahlen(tmp_path):
    p = tmp_path / "e.toml"
    p.write_text('[kosten]\nje_tag = 5.00  # am Tag\n', encoding="utf-8")
    assert konfig.merke(p, "kosten", "je_tag", 7.5) and konfig.merke(p, "kosten", "n", 3) and konfig.merke(p, "kosten", "t", "1.0")
    assert tomllib.loads(p.read_text())["kosten"] == {"je_tag": 7.5, "n": 3, "t": "1.0"} and "# am Tag" in p.read_text()


def test_ein_neuer_name_ueber_die_oberflaeche(bau):  # noqa: F811
    d = bau()
    with pytest.raises(e.FalscherWert, match="Max ist kurz"):
        e.setze(d, "ohr.name", "Max")
    e.setze(d, "ohr.name", "Max", trotzdem=True)
    assert d.weckname() == "Max"
    with pytest.raises(e.FalscherWert):
        e.setze(d, "ohr.name", "Stopp", trotzdem=True)
    e.setze(d, "ohr.name", "Nova")
    assert d.weckname() == "Nova"
    e.setze(d, "ohr.name", "")
    assert d.weckname() == d.k["ohr"]["weckwoerter"].vorgabe[0].capitalize() and datei()["ohr"]["name"] == ""
    sagen(d, "Mach die Tafel hell")
    assert texte.T("aussehen.hell") in d.mund.gesagt[-1]
