"""Neue Nutzer beginnen schlank, und alles andere ist klar einschaltbar (experiments.py): was zuerst aus ist, bei wem alles an bleibt, und was geschieht, wenn jemand etwas davon verlangt."""
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.common import settings_catalog as e, configuration, experiments  # noqa: E402
from morph.brain import api_brain, tool_service  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from test_alltag import bau, fertig, karten  # noqa: E402,F401
from test_einstellungen import vorlage  # noqa: E402
from page_source import read_page  # noqa: E402
from platform_support import needs_node  # noqa: E402

pytestmark = pytest.mark.schlank
NEU = tomllib.loads(vorlage())
ALT = {t: {n: w for n, w in d.items() if n != "schlank"} if isinstance(d, dict) else d for t, d in NEU.items()}  # wie eine Datei aus 0.9.x: ohne die Zeile
SCHALTER = {x.id for x in experiments.EXPERIMENTS if x.on_value is True}


# -- Was zuerst aus ist, und bei wem --------------------------------------------------------------------------------------------------------
def test_neue_nutzer_beginnen_schlank_und_der_kern_ist_an():
    jetzt = e.current_values(NEU)
    assert not [i for i in SCHALTER if jetzt[i] is not False] and jetzt[e.LISTENING] == "name" and configuration.OFF_AT_FIRST <= SCHALTER <= set(e.SETTINGS_BY_ID)
    for i in ("versuche.zuschauen", "versuche.zeigen", "versuche.datei_schreiben", "lernen.umstellen", "mund.nicht_hineinreden", "gehirn.vorausdenken"):  # was täglich läuft oder nur schützt
        assert jetzt[i] is True, i


def test_wer_aktualisiert_verliert_nichts():
    """Ein Update ersetzt einstellungen.toml nie, und eine ältere hat die Zeile `schlank` nicht."""
    jetzt = e.current_values(ALT)
    assert not [i for i in configuration.OFF_AT_FIRST if jetzt[i] is not True]
    assert e.current_values(NEU | {"versuche": {"schlank": True, "reflexe": True}})["versuche.reflexe"] is True and e.current_values(ALT | {"addons": {"an": False}})["addons.an"] is False  # was jemand selbst wählte, gewinnt immer




@pytest.mark.parametrize("kennt_ihn", [True, False])
def test_auch_wer_mit_git_aktualisiert_verliert_nichts(tmp_path, kennt_ihn):
    """git mischt die neue Zeile in seine Datei. Wer schon mit ihm geredet hat, behält trotzdem alles, genau einmal entschieden."""
    datei, daten = tmp_path / "einstellungen.toml", tmp_path / "daten"
    daten.mkdir()
    datei.write_text(vorlage(), encoding="utf-8")
    if kennt_ihn:
        (daten / "protokoll-2026-12.jsonl").write_text('{"ereignis": "satz"}\n', encoding="utf-8")
    assert experiments.keep_what_was_on(tmp_path, daten) is kennt_ihn
    assert configuration.reflexes_on(configuration.read_leniently(tmp_path)) is kennt_ihn
    (daten / "protokoll-2027-01.jsonl").write_text('{"ereignis": "satz"}\n', encoding="utf-8")
    assert not experiments.keep_what_was_on(tmp_path, daten) and configuration.reflexes_on(configuration.read_leniently(tmp_path)) is kennt_ihn  # beim zweiten Start kennt ihn auch, wer neu war


def test_wer_nach_dem_update_doch_schlank_will_schreibt_die_zeile_hinein(tmp_path):
    """So steht es in docs/configuration.md. Vorher stellte sie der nächste Start stumm zurück."""
    datei, daten = tmp_path / "einstellungen.toml", tmp_path / "daten"
    daten.mkdir()
    alt = re.sub(r"(?m)^schlank = true.*\n", "", vorlage())
    datei.write_text(alt + "\n<<<<<<< HEAD\n", encoding="utf-8")  # git liess einen Streit stehen: Daran entscheidet er noch nichts
    (daten / "protokoll-2026-12.jsonl").write_text('{"ereignis": "satz"}\n', encoding="utf-8")
    assert not experiments.keep_what_was_on(tmp_path, daten) and not (daten / "schlank.json").exists()
    datei.write_text(alt, encoding="utf-8")
    assert not experiments.keep_what_was_on(tmp_path, daten) and configuration.reflexes_on(configuration.read_leniently(tmp_path))
    datei.write_text(re.sub(r"(?m)^\[versuche\].*$", lambda m: m[0] + "\nschlank = true", alt), encoding="utf-8")
    assert not experiments.keep_what_was_on(tmp_path, daten) and configuration.starts_lean(configuration.read_leniently(tmp_path)) and not configuration.reflexes_on(configuration.read_leniently(tmp_path))


# -- Was Claude davon weiss --------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def morph(bau):  # noqa: F811
    """d mit genau diesen Schaltern. Die Liste der Werkzeuge gehört dem ganzen Prozess, conftest.py räumt sie danach auf."""
    def neu(**versuche):
        d = bau()
        d.warm_up = lambda: None
        d.config.values["versuche"] = {**d.config.values["versuche"], "schlank": False, **versuche}
        d.not_yet_on.update()
        return d
    return neu


def namen(): return {w["name"] for w in tool_service.tool_descriptions()}


def test_claude_kennt_ausgeschaltetes_nur_beim_namen(morph):
    d = morph(anrufe=False, gespraech=False)
    schema = next(w for w in tool_service.tool_descriptions() if w["name"] == experiments.TOOL_NAME)
    assert {"versuche.anrufe", "versuche.gespraech"} <= set(schema["inputSchema"]["properties"]["was"]["enum"]) and "lernen.papier" not in str(schema) and not {"anruf", "gespraech"} & namen()
    assert "`gespraech`" in api_brain.SYSTEM and "`gespraech`" not in api_brain.system_prompt("de") and "`schwarm`" in api_brain.system_prompt("de")
    for i in ("versuche.anrufe", "versuche.gespraech"):
        e.change(d, i, True)
    assert {"anruf", "gespraech"} <= namen() and "versuche.anrufe" not in str(next((w for w in tool_list.OWN_TOOLS if w["name"] == experiments.TOOL_NAME), "")) and "`gespraech`" in api_brain.system_prompt("de")


def test_ganz_schlank_bleibt_das_werkzeug_klein_und_ist_alles_an_gibt_es_keines():
    ganz = experiments.tool_schema(NEU)
    assert set(ganz["input_schema"]["properties"]["was"]["enum"]) == {x.id for x in experiments.EXPERIMENTS if x.purpose} and len(ganz["description"]) < 2600
    assert experiments.tool_schema({t: {x.key: True for x in map(e.SETTINGS_BY_ID.get, SCHALTER) if x.table == t} for t in {i.partition(".")[0] for i in SCHALTER}}) is None


def test_alles_zum_umstellen_kommt_bei_claude_an():
    """Mit [lernen] umstellen war die Beschreibung von `einstellung` 500 Zeichen zu lang: Claude Code schnitt ab, was er mit einem Wunsch tun soll."""
    tool_list.extend_settings(True)
    try:
        w = next(w for w in tool_service.tool_descriptions() if w["name"] == "einstellung")
        assert len(w["description"]) <= tool_list.MCP_MAX and "was = wunsch" in w["description"] and "versuche.reflexe (Reflexe)" in w["inputSchema"]["properties"]["name"]["description"]
    finally:
        tool_list.extend_settings(False)
    assert "description" not in next(w for w in tool_list.OWN_TOOLS if w["name"] == "einstellung")["input_schema"]["properties"]["name"]


# -- Verlangt, angeboten, eingeschaltet, getan ---------------------------------------------------------------------------------------------------
def bitte(d, satz, was, taste=True, will="tun"):
    """Er sagt es, und Claude findet am Sinn, dass das noch aus ist."""
    d.claude.antworten = [at.antwort(at.ruf(experiments.TOOL_NAME, was=was, will=will)), at.antwort(at.text("OK"))]
    d.take_sentence(satz, taste)
    fertig(d)
    return d


def test_nach_dem_ja_ist_es_an_und_der_auftrag_laeuft(morph):
    satz = "Mach mir eine Packliste, und ich rede dir dabei hinein"
    d = bitte(morph(austausch=False), satz, "versuche.austausch")
    assert "noch ausgeschaltet: «Zusammen bauen»" in d.voice.said[-1] and not configuration.experiment_on(d.config, "austausch") and len(d.claude.auftraege) == 1 and karten(d)
    d.everyday.voice_done()
    d.take_sentence("Ja", False)  # ohne Taste, gleich nach seiner Frage: Das erlaubt ihm nicht mehr als vorher
    fertig(d)
    assert configuration.experiment_on(d.config, "austausch") and configuration.read(configuration.ROOT)["versuche"]["austausch"] is True and [a.endswith(satz) for a in d.claude.auftraege] == [True, True]


@pytest.mark.parametrize("ja, taste, wie, an", [("Morph, ja", False, False, False), ("Morph, ja", False, True, False), ("Ja", True, False, True)])
def test_was_ihm_mehr_erlaubt_braucht_die_taste(morph, ja, taste, wie, an):
    """Auch bei "Karten nur bei Wichtigem", wo sein Name sonst wie die Taste zählt."""
    d = morph(reflexe=False)
    d.set_up_reflexes, d.like_key = lambda: None, lambda *a: wie
    d.config["freigabe"].update(karten="wichtig", ja_ohne_taste=True, einstellungen_nur_mit_taste=False)
    bitte(d, "Morph, das ist mir zu schnell, spiel du", "versuche.reflexe", taste=False)
    assert "«Reflexe»" in d.voice.said[-1] and karten(d) and not configuration.reflexes_on(d.config)
    d.take_sentence(ja, taste)
    fertig(d)
    assert configuration.reflexes_on(d.config) is an and len(d.claude.auftraege) == 1 + an


def test_ein_klick_genuegt_und_ein_nein_wird_nicht_nochmals_gefragt(morph):
    d = bitte(morph(ablaeufe=False), "Schau mir zu, dann kannst du es selber", "versuche.ablaeufe")
    karten(d)[-1]["tut"]("nein")
    fertig(d)
    assert not configuration.experiment_on(d.config, "ablaeufe") and d.not_yet_on.declined == {"versuche.ablaeufe"}
    n = len(karten(d))
    bitte(d, "Lern das von mir", "versuche.ablaeufe")
    assert len(karten(d)) == n and "vorhin nicht einschalten" in d.claude.zurueck  # Claude hilft sich anders
    d.take_sentence("Schau zu: Rechnung ablegen", True)  # verlangt er es selbst, fragt er wieder
    fertig(d)
    karten(d)[-1]["tut"]("ja")
    assert configuration.experiment_on(d.config, "ablaeufe") and not d.not_yet_on.declined


def test_ein_fester_befehl_bietet_es_an_statt_ihn_zu_tun(morph, monkeypatch):
    from morph.desktop import phone_calls
    angerufen = []
    monkeypatch.setattr(phone_calls, "at_once", lambda d, art, *wert: angerufen.append(wert[:2]) or True)
    d = morph(anrufe=False)
    d.take_sentence("Ruf Alex auf Discord an", True)
    fertig(d)
    assert not angerufen and not d.claude.auftraege and "«Leute anrufen»" in d.voice.said[-1]
    karten(d)[-1]["tut"]("ja")
    fertig(d)
    assert angerufen == [("discord", "alex")]


def test_auch_den_festen_satz_von_claude_bietet_er_zuerst_an(morph):
    """Am echten Claude gesehen: Er löste «Schau zu: ...» über `einstellung` aus und sagte schon, er schaue zu."""
    d = morph(ablaeufe=False)
    d.tools.brain.change_setting = d.claude_changes
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="befehl", name="Schau zu: Wochenbericht ablegen")), at.antwort(at.text("OK"))]
    d.take_sentence("Den Wochenbericht sollst du ab jetzt selber ablegen können", True)
    fertig(d)
    assert "fragt ihn gleich" in d.claude.zurueck and "«Abläufe lernen»" in d.voice.said[-1] and getattr(d, "recording", None) is None
    merkt = []
    d.everyday.note_for_later = lambda satz, wie, *a, **kw: merkt.append((satz, wie))
    d.take_sentence("Ja", True)
    assert merkt == [("Schau zu: Wochenbericht ablegen", "wie")]  # aus seinen Worten
    d.config.values["versuche"]["ablaeufe"] = False
    d.claude_changes("befehl", "Schau zu: Post weiterleiten")
    d._after_task[-1].action(True)
    assert merkt[-1] == ("Morph, Schau zu: Post weiterleiten", False)  # davon hat er nichts gesagt: Es läuft ohne die Rechte der Taste


def test_nur_einschalten_und_kein_chat(morph):
    d = bitte(morph(austausch=False), "Schalt das Zusammenbauen ein", "versuche.austausch", will="einschalten")
    assert configuration.experiment_on(d.config, "austausch") and len(d.claude.auftraege) == 1  # mit der Taste verlangt: gleich, ohne Frage und ohne den Satz zu wiederholen
    d.chat.task_from_chat = True
    assert "nur der Nutzer selbst" in d.not_yet_on.from_claude("versuche.erklaeren")


@pytest.mark.parametrize("taste, wie", [(True, False), (False, "wie"), (False, False)])
def test_eine_blosse_frage_schaltet_nichts_ein(morph, taste, wie):
    """Wissen wollen und einschalten waren für Claude dasselbe Feld: Auf «Kannst du auch ...?» kam nur «Ist eingeschaltet.»"""
    d = morph(gespraech=False)
    d.like_key = lambda *a: wie
    d.config["freigabe"].update(karten="wichtig" if wie else "immer")
    bitte(d, ("" if taste else "Morph, ") + "Kannst du eigentlich auch Interviews üben?", "versuche.gespraech", taste, will="wissen")
    assert len(d.voice.said) == 1 and d.voice.said[0].startswith("Das kann ich, es ist noch ausgeschaltet: «Gespräche üben»") and karten(d) and not configuration.experiment_on(d.config, "gespraech")
    karten(d)[-1]["tut"]("ja")
    fertig(d)
    assert configuration.experiment_on(d.config, "gespraech") and len(d.claude.auftraege) == 1  # die Frage selbst ist kein Auftrag


@pytest.mark.parametrize("ja", ["Ja, schalt es ein", "Ja, einschalten", "Schalt es ein", "Ja, mach das an", "Yes, turn it on", "Sure, turn it on", "Ja, aktivier das", "Ja, schalt das Zusammen bauen ein"])
def test_ja_mit_den_worten_der_frage(morph, ja):
    """«Soll ich es einschalten?» legt genau diese Antwort nahe, auch ohne Namen und ohne Taste."""
    satz = "Bau mit mir eine Packliste für Lissabon"
    d = bitte(morph(austausch=False), satz, "versuche.austausch")
    d.everyday.voice_done()
    d.take_sentence(ja, False)
    fertig(d)
    assert configuration.experiment_on(d.config, "austausch") and d.claude.auftraege[1:] == [satz]


def test_ein_nein_mit_diesen_worten_gilt_und_anderes_schaltet_nichts_ein(morph):
    d = bitte(morph(austausch=False), "Bau mit mir eine Packliste", "versuche.austausch")
    for satz in ("Schalt den Fernseher ein", "Ja, mach das Licht an", "Schalt es ein und mach die Tür zu"):  # im Zimmer
        d.everyday.voice_done()
        d.take_sentence(satz, False)
    assert not configuration.experiment_on(d.config, "austausch") and d.everyday.offer is not None
    d.take_sentence("Nein, schalt es nicht ein", True)
    fertig(d)
    assert not configuration.experiment_on(d.config, "austausch") and d.not_yet_on.declined == {"versuche.austausch"} and len(d.claude.auftraege) == 1


@pytest.mark.parametrize("weg", ["noch_aus", "einstellung"])
def test_ein_ja_in_eigenen_worten_vergisst_den_auftrag_nicht(morph, weg):
    """Was kein fester Satz ist, versteht Claude, und der sieht die Frage davor. Ob er dafür dieses Werkzeug nimmt oder umstellt: Der Auftrag von vorhin kommt dran."""
    satz = "Bau mit mir eine Packliste für Lissabon"
    d = bitte(morph(austausch=False), satz, "versuche.austausch")
    d.tools.brain.change_setting = d.claude_changes
    if weg == "einstellung":
        from morph.tasks.self_adjusting import SelfAdjusting
        tool_list.extend_settings(True)
        d.self_adjusting = d.tools.features.self_adjusting = SelfAdjusting(d)
    ruf = at.ruf(experiments.TOOL_NAME, was="versuche.austausch", will="einschalten") if weg == "noch_aus" else at.ruf("einstellung", was="wert", name="versuche.austausch", neu="an")
    d.claude.antworten = [at.antwort(ruf), at.antwort(at.text("OK"))]
    try:
        d.take_sentence("Von mir aus, probieren wir es halt", True)
        fertig(d)
    finally:
        tool_list.extend_settings(False)
    assert configuration.experiment_on(d.config, "austausch") and d.claude.auftraege[-1] == satz and len(d.claude.auftraege) == 3 and d.voice.said[-1] != "Ist eingeschaltet."


@pytest.mark.parametrize("satz, id_, tat", [("schau zu: Rechnung ablegen", "versuche.ablaeufe", ("ablauf", ("lernen", "Rechnung ablegen", ""))), ("verbinde dich mit dem Chat", "versuche.chat", ("chat", ("an", "", "")))])
def test_ohne_taste_fragt_er_einmal_und_nicht_zweimal(morph, satz, id_, tat):
    """Mit dem Namen braucht beides ein Ja, der Befehl und das Einschalten. Es ist eine Frage, sie nennt beides, und ein Klick genügt."""
    d, getan = morph(ablaeufe=False, chat=False), []
    d._knowledge_command, d.chat.command = lambda command, t: getan.append(("ablauf", command.parts)), lambda intent: getan.append(("chat", intent.parts))
    d.take_sentence(f"Morph, {satz}", False)
    fertig(d)
    assert len(karten(d)) == 1 and d.voice.said[-1].startswith(f"«{satz}»: Das kann ich, es ist noch ausgeschaltet") and not getan
    d.take_sentence("Morph, ja", False)  # so viel wie das strengere von beiden: nie nur der Name
    fertig(d)
    assert not getan and not e.current_value(e.SETTINGS_BY_ID[id_], d.config.values)
    karten(d)[-1]["tut"]("ja")
    fertig(d)
    assert getan == [tat] and e.current_value(e.SETTINGS_BY_ID[id_], d.config.values) and len(d.voice.said) == 3  # die Frage, «dafür bitte klicken», «Ist an»


def test_auch_mit_seinem_namen_und_ueber_claude_fragt_er_einmal(morph):
    """In eigenen Worten und ohne Taste: Claude wählt den festen Satz, die Frage nennt ihn, und ein Klick gilt beidem."""
    d, getan = morph(ablaeufe=False), []
    d.tools.brain.change_setting, d._knowledge_command = d.claude_changes, lambda command, t: getan.append(command.parts)
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="befehl", name="Schau zu: Wochenbericht ablegen")), at.antwort(at.text("OK"))]
    d.take_sentence("Morph, den Wochenbericht sollst du ab jetzt selber ablegen können", False)
    fertig(d)
    assert len(karten(d)) == 1 and "«Schau zu: Wochenbericht ablegen»: Das kann ich" in karten(d)[0]["aktion"] and not getan
    karten(d)[0]["tut"]("ja")
    fertig(d)
    assert getan == [("lernen", "Wochenbericht ablegen", "")] and len(karten(d)) == 1


# -- Was ihm mehr erlaubt ----------------------------------------------------------------------------------------------------------------------------
def test_fuer_alles_was_ihm_mehr_erlaubt_genuegt_sein_name_nie_ausser_dem_persistent_modus():
    """Auch über den festen Satz dazu. Der Persistent-Modus ist die eine Ausnahme, bei «Karten nur bei Wichtigem» (tests/test_karten_wichtig.py); so steht es in docs/configuration.md."""
    saetze = {x.id: w.sentence[0] for x in experiments.EXPERIMENTS if x.allows_more for w in x.setting.choices if w.value == x.on_value and w.sentence[0]}
    assert {i for i, s in saetze.items() if not understanding.only_real_key(understanding.understand(s))} == {"dauer.immer"}


@pytest.mark.parametrize("satz, an", [("Morph, fass mir diese Seite zusammen", False), ("Morph, arbeite ab jetzt persistent", True), ("Morph, bleib ab heute an allem dran, egal wie lange es geht", True)])
def test_den_persistent_modus_schaltet_claude_nur_ein_wenn_er_selbst_davon_redet(bau, satz, an):  # noqa: F811
    """Bei «Karten nur bei Wichtigem» zählt sein Name wie die Taste. Stand es bloss auf einer Seite, ging er ohne ein Wort an."""
    d = bau()
    d.warm_up, d.like_key, d.tools.brain.change_setting = lambda: None, lambda *a: "wie", d.claude_changes
    d.config["freigabe"].update(karten="wichtig", ja_ohne_taste=True, einstellungen_nur_mit_taste=False)
    d.config.values.setdefault("dauer", {})["immer"] = False
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="befehl", name="Persistent-Modus an")), at.antwort(at.text("OK"))]
    d.take_sentence(satz, False)
    fertig(d)
    assert configuration.is_persistent(d.config) is an and len(karten(d)) == (not an)


# -- Die Seite dazu ---------------------------------------------------------------------------------------------------------------------------------
@needs_node
def test_die_seite_kennt_genau_diese():
    js = read_page("app/nochaus.js")
    hier = re.findall(r"\{ id: '([\w.]+)'", js)
    assert [i if i != e.LISTENING else "ohr.modus" for i in hier] == [x.id for x in experiments.EXPERIMENTS]
    texte = json.loads(subprocess.run(["node", "-e", "globalThis.window=globalThis;require(process.argv[1]);console.log(JSON.stringify(APP.TEXTS))", str(configuration.ROOT / "morph/web/app/texte.js")], capture_output=True, text=True, encoding="utf-8", check=True).stdout)
    for i in hier:
        for t in ("s", "lief", "probe"):
            assert f"x.{i}.{t}" in texte["de"] and f"x.{i}.{t}" in texte["en"], (i, t)
