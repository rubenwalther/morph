"""Die Liste aller Einstellungen (settings_catalog.py): Es fehlt keine, ihre festen Sätze gehen wirklich, und das Menü, Claude und eine Oberfläche bekommen dasselbe."""
import re
import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.app import app, app_link  # noqa: E402
from morph.common import settings_catalog as e, configuration, texts  # noqa: E402
from morph.desktop import windows  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.language.understanding import only_with_key, understand  # noqa: E402
from test_alltag import bau, sagen  # noqa: E402,F401

pytestmark = pytest.mark.schlank  # hier geht es um die Vorlage
VORLAGE = configuration.ROOT / "werkbank" / "oeffentlich" / "einstellungen.toml"  # nur im privaten Repo
DATEIEN = [p for p in (configuration.ROOT / "einstellungen.toml", configuration.ROOT / configuration.PRIVATE_FILE, VORLAGE) if p.is_file()]


def roh(pfad): return tomllib.loads(re.sub(r"\{\{(\w+)\}\}", lambda m: m[1].lower(), pfad.read_text(encoding="utf-8")))
def datei(): return configuration.read(configuration.ROOT).values


# -- Es fehlt keine -------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("pfad", DATEIEN, ids=lambda p: "/".join(p.parts[-2:]))
def test_keine_einstellung_fehlt_in_der_liste(pfad):
    """Rot nach einer neuen Einstellung? Dann in settings_catalog.SETTINGS beschreiben, oder mit Grund nach AUSGENOMMEN."""
    assert e.undocumented(roh(pfad)) == []


def test_auch_was_nur_im_kommentar_steht_ist_dabei():
    """"# ja_ohne_taste: Vorgabe false ..." und was der Code sonst noch liest."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in DATEIEN)
    genannt = set(re.findall(r"(?m)^# (?:\[\w+\] )?(\w+): (?:Vorgabe|Fenster)", text))
    assert not DATEIEN[1:] or len(genannt) >= 4
    assert genannt <= {x.key for x in e.SETTINGS}
    quelle = "\n".join(p.read_text(encoding="utf-8") for p in (configuration.ROOT / "morph").rglob("*.py") if p.name not in ("settings_catalog.py", "texts.py"))
    for tabelle in ("gehirn", "ohr", "mund", "freigabe", "tasten", "kosten"):
        for name in set(re.findall(rf'(?:\.k|\bk)(?:\.werte)?\["{tabelle}"\](?:\["|\.get\(")(\w+)"', quelle)):
            assert f"{tabelle}.{name}" in {**e.SETTINGS_BY_ID, **e.NOT_SETTINGS}, f"[{tabelle}] {name}"


def test_eine_neue_einstellung_faellt_auf():
    assert e.undocumented({"buehne": {"aussehen": "hell", "funkeln": True}, "seiten": {"x": "y"}, "neu": {"a": 1}}) == ["buehne.funkeln", "neu.a"]


def test_was_ausgenommen_ist_hat_einen_grund():
    assert all(len(grund) > 15 for grund in e.NOT_SETTINGS.values()) and not set(e.NOT_SETTINGS) & set(e.SETTINGS_BY_ID)


# -- Jede ist verständlich -----------------------------------------------------------------------------------------------------------------------------------
def test_jede_hat_einen_namen_und_einen_satz_in_beiden_sprachen():
    deutsch = re.compile(r"[äöüß]|\b(?:und|nicht|der|die|das|mit|für)\b")
    assert len(e.SETTINGS_BY_ID) == len(e.SETTINGS)
    for x in e.SETTINGS:
        assert x.group in e.GROUPS and x.takes_effect in (e.AT_ONCE, e.NEXT_TASK, e.RESTART), x.id
        for paar in (x.name, x.description, *(w.name for w in x.choices)):
            assert paar[0] and paar[1] and not deutsch.search(paar[1]), (x.id, paar)
        assert len(x.name[0]) <= 45 and 15 <= len(x.description[0]) <= 150 and x.description[0].endswith((".", "»)")) and "[" not in x.description[0], x.id
        assert not re.search(r"\bSie (?!steht)|\bIhr|\bdu\b|\bdein", x.description[0]), x.id  # dieselbe Erklärung für du und Sie


def test_die_vorgaben_stimmen_mit_der_oeffentlichen_datei():
    if not VORLAGE.is_file():
        return
    werte = roh(VORLAGE)
    for x in e.SETTINGS:
        teil = werte.get(x.table, {})
        if x.key in teil and x.id not in ("ohr.sprache", "ohr.modus", "ohr.weckwoerter"):  # dort heisst er anders und spricht zuerst Englisch
            assert teil[x.key] == x.default, x.id


# -- Experimente: ihre Vorgabe steht im Programm, nicht in der Datei ---------------------------------------------------------------------------------------------
EXPERIMENTE = [x for x in e.SETTINGS if x.group == "versuche" and x.kind == "schalter"]


def vorlage() -> str:
    """Was ein neuer Nutzer bekommt: im eigenen Repo die Vorlage, öffentlich die Datei selbst."""
    return re.sub(r"\{\{(\w+)\}\}", lambda m: m[1].lower(), (VORLAGE if VORLAGE.is_file() else configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8"))


def test_experimente_stehen_in_der_vorlage_nur_auskommentiert():
    """Ein Update ersetzt einstellungen.toml nie. Stünde dort "reflexe = true", bliebe es bei jedem an, der diese Fassung frisch installierte, auch wenn die nächste ihn ab Werk ausschaltet."""
    text = vorlage()
    frisch, gezeigt = tomllib.loads(text), tomllib.loads(re.sub(r"(?m)^# (?=\w+ = )", "", text))
    assert len(EXPERIMENTE) >= 15 and not [x.id for x in EXPERIMENTE if x.key in frisch.get(x.table, {})]
    assert {x.id: gezeigt[x.table].get(x.key) for x in EXPERIMENTE} == {x.id: e.current_value(x, frisch) for x in EXPERIMENTE}  # zu sehen sind sie trotzdem, mit dem, was dann wirklich gilt
    assert {x.id: e.current_value(x, frisch) for x in EXPERIMENTE} == {x.id: x.default and x.id not in configuration.OFF_AT_FIRST for x in EXPERIMENTE}


@pytest.mark.parametrize("x", EXPERIMENTE, ids=lambda x: x.id)
def test_ein_experiment_laesst_sich_aus_der_vorlage_umschalten(tmp_path, monkeypatch, x):
    """Aus der App, auch wenn er gerade nicht läuft: Die auskommentierte Zeile wird zur gültigen. Zwei Zeilen zum selben Schalter, die sich widersprechen, liest niemand richtig."""
    pfad = tmp_path / "einstellungen.toml"
    pfad.write_text(vorlage(), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    vorher = pfad.read_text(encoding="utf-8").splitlines()
    ab_werk = e.current_value(x, configuration.read_leniently(tmp_path))
    for neu in (not ab_werk, ab_werk):
        e.change_file_only(configuration.read_leniently(tmp_path), x.id, neu)
        text = pfad.read_text(encoding="utf-8")
        assert tomllib.loads(text)[x.table][x.key] is neu and e.current_value(x, configuration.read_leniently(tmp_path)) is neu
        teil = re.search(rf"(?ms)^\[{x.table}\].*?(?=^\[|\Z)", text)[0]
        assert re.findall(rf"(?m)^(?:# )?{x.key} = \w+", teil) == [f"{x.key} = {str(neu).lower()}"]
        assert len(text.splitlines()) == len(vorher) and sum(a != b for a, b in zip(vorher, text.splitlines())) == 1  # sonst bleibt alles, samt den Erklärungen


# -- Die festen Sätze -----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("x, w", [(x, w) for x in e.SETTINGS for w in x.choices if w.sentence[0]], ids=lambda v: getattr(v, "id", str(getattr(v, "value", v))))
def test_jeder_satz_stellt_genau_das_um(x, w):
    de, en = understand(w.sentence[0]), understand(w.sentence[1])
    assert de.kind not in ("frei", "leer") and (de.kind, de.parts) == (en.kind, en.parts), w.sentence
    assert w.allows_more == (only_with_key(de) == "immer"), "gibt ihm mehr Rechte: genau dann, wenn es die Taste immer braucht"


@pytest.mark.parametrize("ident, wert", [(x.id, w.value) for x in e.SETTINGS for w in x.choices if w.sentence[0] and not x.tool_name and x.table not in ("schwarm",)])
def test_ein_klick_stellt_um_und_steht_in_der_datei(bau, ident, wert):  # noqa: F811
    d = bau()
    d.warm_up, d._task_with_key = lambda: None, False
    x = e.SETTINGS_BY_ID[ident]
    e.change(d, ident, wert)
    assert e.current_value(x, d.config.values) == wert and e.current_value(x, datei()) == wert


def test_claude_kann_alles_was_einen_satz_hat():
    kann = {(b.kind, b.parts) for b in map(understand, tool_list.FIXED_SETTINGS)}
    for x in e.SETTINGS:
        for w in x.choices:
            assert not w.sentence[0] or x.tool_name in ("modell", "weg", "konto") or (understand(w.sentence[0]).kind, understand(w.sentence[0]).parts) in kann, (x.id, w.value)
    assert e.to_english("Nenn dich Nova") == "Call yourself Nova" and e.to_english("Hör immer zu") == "Always listen" and e.to_english("Irgendwas") == "Irgendwas"


def test_das_menue_kommt_aus_der_liste():
    assert app.SUBMENUS == e.submenus() and [t for t, _ in app.SUBMENUS] == ["Modell", "Weg", "Konto", "Zuhören", "Video", "Aussehen", "Bildschirm", "Karten", "Zahlwörter", "Persistent-Modus"]
    assert {x.menu_title for x in e.SETTINGS if x.menu_title} == {t for t, _ in e.submenus()}
    for titel, eintraege in e.submenus():
        assert len(eintraege) >= 2 and all(eintraege.values()), titel


# -- Für eine Oberfläche ----------------------------------------------------------------------------------------------------------------------------------------
def test_was_gerade_gilt_je_kennung():
    import json
    werte = {"buehne": {"aussehen": "hell", "figur": 1.25}, "ohr": {"name": "Nova", "modus": "immer"}, "gehirn": {"modell": "claude-opus-5-6"}}
    jetzt = e.current_values(werte)
    assert set(jetzt) == {*e.SETTINGS_BY_ID, e.LISTENING} and json.loads(json.dumps(jetzt)) == jetzt
    assert (jetzt["buehne.aussehen"], jetzt["buehne.figur"], jetzt["buehne.schrift"], jetzt["ohr.name"], jetzt["gehirn.modell"], jetzt["kosten.je_tag"]) == ("hell", 1.25, 1.0, "Nova", "claude-opus-5-6", 5.0)
    assert set(e.KEYS) == set(windows.TALK_KEYS)


@pytest.mark.parametrize("ohr, hoert", [({}, "name"), ({"immer_zuhoeren": False}, "taste"), ({"modus": "immer"}, "immer"), ({"modus": "immer", "immer_zuhoeren": False}, "immer"), ({"modus": "morph", "immer_zuhoeren": True}, "name")])
def test_worauf_er_hoert_ist_eine_wahl(ohr, hoert):
    assert e.listening_mode({"ohr": ohr}) == hoert


def test_worauf_er_hoert_gilt_sofort(bau):  # noqa: F811
    """Zwei Zeilen in der Datei, eine Wahl in der App. Wer von "immer" auf "nur die Taste" geht, wird sofort nicht mehr belauscht."""
    d = bau()
    for wahl, ohne_taste in (("immer", True), ("taste", False), ("name", True), ("taste", False)):
        e.change(d, e.LISTENING, wahl)
        assert e.listening_mode(d.config.values) == e.listening_mode(datei()) == wahl and d.ear.listening.is_set() is ohne_taste, wahl
    assert d.voice.said == []
    with pytest.raises(e.InvalidValueError):
        e.change(d, e.LISTENING, "nie")


def test_aus_heisst_aus_auch_ohne_taste(bau):  # noqa: F811
    """Ein Klick ist so gut wie die Sprechtaste: Vorher blieb der Persistent-Modus an, wenn man ihn dort ausschaltete, denn "aus" ohne Taste gilt nur für den laufenden Auftrag."""
    d = bau()
    e.change(d, "dauer.immer", True)
    assert configuration.is_persistent(d.config) and configuration.is_persistent(configuration.read(configuration.ROOT))
    e.change(d, "dauer.immer", False)
    assert not configuration.is_persistent(d.config) and not configuration.is_persistent(configuration.read(configuration.ROOT))


@pytest.mark.parametrize("ident, wert, grund", [("gehirn.weg", "abo", "Claude Code"), ("gehirn.weg", "api", "Schlüssel")])
def test_was_noch_fehlt_ist_ein_nein_mit_grund(bau, monkeypatch, ident, wert, grund):  # noqa: F811
    from morph.brain import subscription_brain
    d = bau()
    monkeypatch.setattr(subscription_brain, "find_claude", lambda: None)
    d.api_is_ready, d.way = lambda: False, "lokal"
    d.config["gehirn"]["weg"] = "lokal"
    with pytest.raises(e.InvalidValueError, match=grund):
        e.change(d, ident, wert)
    assert d.way == "lokal" and d.voice.said == []


def test_was_an_einem_wert_haengt_gilt_mit(bau):  # noqa: F811
    d = bau()
    e.change(d, "freigabe.countdown_s", 5)
    e.change(d, "kosten.je_tag", 2)
    assert d.approval_card.countdown_s == 5 and d.cost_book.limits[1] == 2.0
    e.change(d, "buehne.videomodus", True)
    e.change(d, "buehne.video_stumm", False)
    assert d.voice.muted is False
    e.change(d, "buehne.video_stumm", True)
    assert d.voice.muted is True
    e.change(d, "augen.bildschirm", "2")
    assert configuration.work_screen(d.config) == "2"


def test_ohne_ihn_steht_es_nur_in_der_datei(bau):  # noqa: F811
    bau()
    e.change_file_only(datei(), "buehne.schrift", 1.3)
    e.change_file_only(datei(), e.LISTENING, "taste")
    assert configuration.size_of({"buehne": datei()["buehne"]}, "schrift") == 1.3 and e.listening_mode(datei()) == "taste"
    with pytest.raises(e.InvalidValueError) as f:
        e.change_file_only(datei(), "ohr.name", "Max")
    assert f.value.can_insist and "Nochmals eingeben" in str(f.value)
    e.change_file_only(datei(), "ohr.name", "Max", anyway=True)
    assert datei()["ohr"]["name"] == "Max"


@pytest.mark.parametrize("ident, wert, steht", [("kosten.je_tag", 7.5, 7.5), ("freigabe.countdown_s", "5", 5), ("mund.tempo", 1.2, "1.2"), ("gehirn.lokal_modell", " llava ", "llava"), ("gehirn.mitzeichnen", False, False), ("nutzer.name", "Alex", "Alex"), ("nutzer.name", "", ""),
                                                 ("ohr.modell_cpu", "medium", "medium"), ("freigabe.ja_ohne_taste", True, True)])
def test_zahlen_texte_und_schalter_ohne_satz(bau, ident, wert, steht):  # noqa: F811
    d = bau()
    d.warm_up, d.voice.voice_changed, d.windows.process_of_pid = lambda: None, lambda: None, lambda pid: ""
    e.change(d, ident, wert)
    x = e.SETTINGS_BY_ID[ident]
    assert datei()[x.table][x.key] == steht and type(datei()[x.table][x.key]) is type(steht)


@pytest.mark.parametrize("ident, wert", [("kosten.je_tag", 0), ("kosten.je_tag", "viel"), ("kosten.je_tag", True), ("kosten.je_tag", float("nan")), ("buehne.aussehen", "rosa"), ("buehne.zeiger", "ja"), ("gibt.esnicht", 1), ("gehirn.lokal_modell", 'x" \n[kosten]'),
                                         ("tasten.sprechen", "lctrl"), ("tasten.sprechen", "pause"), ("tasten.stopp", ""), ("buehne.figur", 1.1), ("buehne.figur", True), ("ohr.weckwoerter", ["x"]), ("mund.piper", "x" * 300), ("nutzer.name", "42"), ("ohr.name", "R2D2")])
def test_unsinn_kommt_nie_in_die_datei(bau, ident, wert):  # noqa: F811
    d, vorher = bau(), (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8")
    with pytest.raises(e.InvalidValueError):
        e.change(d, ident, wert)
    assert (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8") == vorher


def test_die_leitung_antwortet_mit_dem_neuen_stand(bau, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    d = bau()
    assert app_link.take(d, '[app] setze {"id": "buehne.aussehen", "wert": "hell"}') and configuration.appearance(d.config) == "hell"
    assert app_link.flush()
    nachrichten = [app_link.parse_message(z) for z in capsys.readouterr().out.splitlines() if z.startswith("[app] ")]
    assert nachrichten[0] == ("gesetzt", {"id": "buehne.aussehen", "gilt": "sofort", "wert": "hell"}) and nachrichten[1][0] == "stand" and nachrichten[1][1]["werte"]["buehne.aussehen"] == "hell"
    app_link.take(d, '[app] setze {"id": "buehne.aussehen", "wert": "rosa"}')
    assert app_link.flush() and "fehler" in app_link.parse_message(capsys.readouterr().out.splitlines()[0])[1]
    assert not app_link.take(d, "Öffne Word") and not app_link.take(d, "[app] kaputt {")  # ein Satz bleibt ein Satz


def test_merke_schreibt_zahlen_als_zahlen(tmp_path):
    p = tmp_path / "e.toml"
    p.write_text('[kosten]\nje_tag = 5.00  # am Tag\n', encoding="utf-8")
    assert configuration.save_value(p, "kosten", "je_tag", 7.5) and configuration.save_value(p, "kosten", "n", 3) and configuration.save_value(p, "kosten", "t", "1.0")
    assert tomllib.loads(p.read_text())["kosten"] == {"je_tag": 7.5, "n": 3, "t": "1.0"} and "# am Tag" in p.read_text()


def test_ein_neuer_name_ueber_die_oberflaeche(bau):  # noqa: F811
    d = bau()
    with pytest.raises(e.InvalidValueError, match="Max ist kurz"):
        e.change(d, "ohr.name", "Max")
    e.change(d, "ohr.name", "Max", anyway=True)
    assert d.wake_name() == "Max"
    with pytest.raises(e.InvalidValueError):
        e.change(d, "ohr.name", "Stopp", anyway=True)
    e.change(d, "ohr.name", "Nova")
    assert d.wake_name() == "Nova"
    e.change(d, "ohr.name", "")
    assert d.wake_name() == d.config["ohr"]["weckwoerter"].default[0].capitalize() and datei()["ohr"]["name"] == ""
    sagen(d, "Mach die Tafel hell")
    assert texts.T("aussehen.hell") in d.voice.said[-1]
