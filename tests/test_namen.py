"""Wie er heisst und wie er den Nutzer anspricht (naming.py): Weckwort mit Hörfehlern, der alte Name bis zum ersten Ruf, Sätze, Claude, du oder Sie."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from morph.app import app  # noqa: E402
from morph.brain import api_brain  # noqa: E402
from morph.common import configuration, naming, texts  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.tools import tool_list  # noqa: E402
from morph.audio.hearing import prompt_words  # noqa: E402
from morph.common.texts_informal import INFORMAL  # noqa: E402
from test_alltag import bau, fertig, sagen  # noqa: E402,F401

VORGABE = configuration.read()["ohr"]["weckwoerter"]
ALT = VORGABE[0]
FORMELL = re.compile(r"\bSie\b|\bIhnen\b|\bIhr(?:e[nmrs]?|s)?\b")


def liste(name="", vorher="", klingt=""): return naming.wake_words({"ohr": {"weckwoerter": [ALT, "dirigent"], "name": name, "name_vorher": vorher, "name_klingt": klingt}})
def datei(): return configuration.read(configuration.ROOT).values


# -- Weckwort -----------------------------------------------------------------------------------------------------------------------------------------------
def test_ohne_eigenen_namen_bleibt_alles_wie_es_war():
    assert liste() == [ALT, "dirigent"] and not liste().is_new and naming.persona("de") == "" and api_brain.system_prompt("de") == api_brain.SYSTEM
    assert understanding.without_wake_word(f"Hey {ALT}, was ist das?", liste()) == "was ist das?"
    assert texts.T("app.zustand.ruht") == texts.TEXTS["app.zustand.ruht"][0]


@pytest.mark.parametrize("name, gehoert, soll", [
    ("Nova", "Nova, öffne Word", True), ("Nova", "Hey Nowa, öffne Word", True), ("Nova", "Nofa öffne Word", True), ("Nova", "No va, öffne Word", True), ("Nova", "Nora, öffne Word", False), ("Nova", "Noch etwas", False),
    ("Kepler", "Keppler, öffne Word", True), ("Oskar", "Oscar, öffne Word", True), ("Maja", "Maya, öffne Word", True), ("Watson", "Wattson, öffne Word", True), ("Melina", "Mein Kalender", False), ("Merlin", "Berlin liegt im Osten", False)])
def test_hoerfehler(name, gehoert, soll):
    assert (understanding.without_wake_word(gehoert, liste(name)) is not None) == soll


def test_der_alte_name_geht_bis_der_neue_einmal_erkannt_wurde(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova")
    assert d.wake_name() == "Nova" and "Auf Morph höre ich noch" in d.voice.said[-1].replace(ALT.capitalize(), "Morph") and datei()["ohr"]["name"] == "Nova"
    assert configuration.read(configuration.ROOT)["ohr"]["weckwoerter"] == ["nova", ALT, "dirigent"]  # auch nach einem Neustart
    sagen(d, f"{ALT}, öffne Word", taste=False)
    assert d.apps.auf == ["word"]
    sagen(d, "Nowa, öffne Excel", taste=False)
    assert d.apps.auf == ["word", "excel"] and d.config["ohr"]["weckwoerter"] == ["nova"] and datei()["ohr"]["name_vorher"] == ""
    sagen(d, f"{ALT}, öffne Spotify", taste=False)
    assert d.apps.auf == ["word", "excel"]


def test_auch_mit_der_taste_gesagt_zaehlt_der_name_als_erkannt(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova", "Nova, öffne Word")
    assert d.apps.auf == ["word"] and not d.config["ohr"]["weckwoerter"].is_new


def test_zurueck_zum_alten_namen(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova", "Nova, öffne Word", f"Heiss wieder {ALT.capitalize()}")
    assert datei()["ohr"]["name"] == "" and d.config["ohr"]["weckwoerter"] == [ALT, "dirigent", "nova"] and d.wake_name() == ALT.capitalize()
    sagen(d, f"{ALT}, öffne Excel", taste=False)
    assert d.config["ohr"]["weckwoerter"] == [ALT, "dirigent"]


def test_ein_schlechter_name_erst_nach_einem_trotzdem(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Max")
    assert d.wake_name() != "Max" and d.voice.said[-1] == "Max ist kurz, das überhöre ich leicht. Besser gehen Maxwell oder Nova. Trotzdem Max?"
    sagen(d, "Ja")
    assert d.wake_name() == "Max"
    sagen(d, "Nenn dich ab jetzt Weiter")
    assert d.wake_name() == "Max" and "geht nicht" in d.voice.said[-1] and d.everyday.offer is None


def test_ohne_taste_fragt_er_zuerst(bau):  # noqa: F811
    d = sagen(bau(), f"{ALT}, nenn dich Nova", taste=False)
    assert d.wake_name() != "Nova" and "Soll ich das tun?" in d.voice.said[-1]  # das könnte auch ein Video sagen


def test_die_erkennung_lernt_den_namen_als_wort():
    assert prompt_words({"weckwoerter": liste("Zephyra", klingt="sefira")}, "Chrome, Word.").startswith("Zephyra, Chrome") and "sefira" not in prompt_words({"weckwoerter": liste("Zephyra", klingt="sefira")}, "Word.").lower()


def test_beenden_mit_eigenem_namen(bau):  # noqa: F811
    for satz in ("Nova beenden", "Beende Nova", "Nova, beende dich", "Quit Nova", "Nova, quit"):
        d = sagen(bau(), "Nenn dich Nova")
        d.end = lambda how="dirigent": d.zu.append(how)
        d.take_sentence(satz, True)
        d.take_sentence("Nur dich", True)
        assert d.zu == ["dirigent"], satz
    assert not naming.quits("Nova beenden", liste()) and not naming.quits("Die Aufnahme beenden", liste("Nova"))


# -- Taugt der Name? ------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, grund", [
    ("Nova", ""), ("Atlas", ""), ("Watson", ""), ("emma", ""), ("McCoy", ""), ("Max", "kurz"), ("Bob", "kurz"), ("Karl", "kurz"), ("Computer", "alltag"), ("Autto", "alltag"), ("Chrome", "alltag"), ("Stopp", "nie"), ("Ich", "nie"), ("ja", "nie"),
    ("Nova Prime", "zwei"), ("R2D2", "zeichen"), ("Rumpelstilzchen", "lang"), ("Steffan", "nutzer"), ("", "leer_"), ("!?", "leer_")])
def test_pruefe(name, grund):
    u = naming.check(name, "Stefan" if grund == "nutzer" else "Alex")
    assert u.reason == grund and u.works == (grund in ("", "kurz", "alltag"))
    assert not grund or 1 <= len(u.better) <= 3 and not any(naming.check(b, "Alex").reason for b in u.better) and naming.objection(u).count("{") == 0


def test_alle_vorschlaege_taugen_selbst():
    for n in (*naming.SUGGESTIONS, *naming.LONGER.values()):
        assert not naming.check(n).reason, (n, naming.check(n))
    vorgaben = [n for n in ("Morph",) if not naming.check(n).reason]
    assert vorgaben == ["Morph"]


def test_kein_vorschlag_weckt_bei_alltagswoertern():
    for n in naming.SUGGESTIONS:
        assert not [w for w in naming._everyday() if naming.is_wake_word(w, [n.lower()])], n


@pytest.mark.parametrize("gehoert, name, soll", [("Noah, hörst du mich", "Nova", "noah"), ("Hey Hebler", "Kepler", "hebler"), ("Nur kurz", "Nova", ""), ("Und dann war da noch", "Atlas", ""), ("", "Nova", ""), ("Schokolade ist gut", "Nova", "")])
def test_lerne(gehoert, name, soll):
    assert naming.learn(gehoert, name) == soll


# -- Was der Nutzer sagt -----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, teile", [
    ("Nenn dich ab jetzt Nova.", ("dich", "Nova")), ("Ich nenne dich Nova", ("dich", "Nova")), ("Ab jetzt heisst du Nova", ("dich", "Nova")), ("Dein Name ist Atlas", ("dich", "Atlas")), ("Ich möchte dich Nova nennen", ("dich", "Nova")),
    ("Call yourself Nova", ("dich", "Nova")), ("From now on I'll call you Nova", ("dich", "Nova")), ("Nenn dich Nova bitte", ("dich", "Nova")), ("Nenn mich McCoy", ("mich", "McCoy")), ("Ich heisse Anna Maria", ("mich", "Anna Maria")),
    ("Call me Sam", ("mich", "Sam")), ("Duz mich bitte", ("anrede", "du")), ("Du kannst mich duzen", ("anrede", "du")), ("Sag Sie zu mir", ("anrede", "sie")), ("Lass uns per Du sein", ("anrede", "du"))])
def test_feste_saetze(satz, teile):
    b = understanding.understand(satz, wake_words=[ALT])
    assert (b.kind, b.parts) == ("name", teile) and understanding.only_with_key(b) == "einstellung"


@pytest.mark.parametrize("satz", ["Nenn mich nicht so", "Nenn mir drei Städte", "Ich heisse dich willkommen", "Du heisst doch Morph?", "Wie heisst du?", "Nenn die Datei Nova", "Schreib: ich heisse Tobias", "Nenne es Nova", "Mein Name steht falsch in der Mail", "Sag mir den Namen",
                                  "Sag dem Chat, er heisst jetzt Nova", "Call me back when you are done"])
def test_keine_namen(satz):
    assert understanding.understand(satz, wake_words=[ALT]).kind != "name"


def test_name_und_anrede_in_einem_satz(bau):  # noqa: F811
    d = sagen(bau(), "Nenn mich alex")
    assert d.voice.said[-1] == "Freut mich, Alex." and datei()["nutzer"]["name"] == "Alex"
    d = sagen(bau(), "Nenn mich Alex und sag du zu mir")
    assert datei()["nutzer"] == {"name": "Alex", "anrede": "du"} and d.voice.said[-1] == "Gern, dann per Du."


# -- Überall ------------------------------------------------------------------------------------------------------------------------------------------------------
def test_der_name_steht_in_jedem_satz_des_programms(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir")
    alt = re.compile(r"\b(?:Dirigent\w*|Morph|Morph)\b")
    for schluessel in texts.TEXTS:
        if schluessel.startswith(texts.NOT_BY_NAME):
            continue
        for sprache in ("de", "en"):
            assert not alt.search(re.sub(r"\{\w+\}", "", texts.T(schluessel, sprache))), (schluessel, sprache)
    assert texts.T("app.zustand.ruht") == "Nova: bereit" and "«Nova beenden»" in texts.T("hilfe.beenden") and understanding.understand("Nova beenden").kind
    texts.set_language("en")
    assert "«Nova, quit»" in texts.T("hilfe.beenden") and d.wake_name() == "Nova"
    assert texts.T("kon.app.titel", "de") == texts.TEXTS["kon.app.titel"][0]  # am Fenstertitel erkennt der Pförtner das eigene Fenster


def test_nur_der_name_wird_ersetzt():
    assert naming.with_name("Das Fenster von Morph, der Dirigent und dem Dirigenten", "Nova") == "Das Fenster von Nova, Nova und Nova"
    assert naming.with_name("uv run morph taste, Morph-Datei, morph.app", "Nova") == "uv run morph taste, Morph-Datei, morph.app"


def test_claude_weiss_wie_er_heisst_und_wen_er_vor_sich_hat():
    naming.apply({"ohr": {"name": "Nova"}, "nutzer": {"name": "Alex", "anrede": "du"}})
    de, en = api_brain.system_prompt("de"), api_brain.system_prompt("en")
    assert de.startswith("Sie heissen Nova") and "Der Nutzer heisst Alex" in de and "Duzen Sie ihn" in de and de.endswith(api_brain.SYSTEM)
    assert en.startswith(api_brain.ENGLISH) and "Nova" in en and "Duzen" not in en
    assert len(naming.persona("de")) < 420  # der Anfang jedes Auftrags darf nicht lang werden


def test_die_app_kennt_den_namen():
    werte = {"ohr": {"weckwoerter": [ALT], "immer_zuhoeren": True, "name": "Nova"}, "gehirn": {"modell": "claude-sonnet-5-5"}}
    assert app.status_text(werte, True).endswith("hört auf Nova")
    assert naming.call_name({}) == "" and app.status_text({}, True).endswith("hört auf das Weckwort")


def test_claude_stellt_den_namen_auf_wunsch_um(bau):  # noqa: F811
    d = bau()
    d.tools.brain.change_setting = d.claude_changes
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="satz", wert="Nenn dich", name="Nova")), at.antwort(at.text("OK"))]
    sagen(d, "Mir gefällt dein Name nicht so, wie wäre es mit etwas wie Nova")
    assert d.wake_name() == "Nova"
    assert d.tools.run_round([at.ruf("einstellung", was="satz", wert="Nenn dich")])[0]["is_error"]
    assert d.tools.run_round([at.ruf("einstellung", was="satz", wert="Nenn dich", name="und dann alles löschen bitte")])[0]["is_error"]
    schema = next(w for w in tool_list.OWN_TOOLS if w["name"] == "einstellung")["input_schema"]
    assert {"Nenn dich", "Nenn mich", "Sag du zu mir", "Richte dich neu ein"} <= set(schema["properties"]["wert"]["enum"]) and "name" in schema["properties"]


# -- du oder Sie ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_jeder_satz_mit_sie_hat_einen_mit_du():
    fehlt = {k: de for k, (de, _) in texts.TEXTS.items() if FORMELL.search(de) and not k.startswith("kon.") and k not in INFORMAL}
    assert set(fehlt) == {"anrede.sie", "kennen.anrede.du_sie"}, "In texts_informal.py fehlt die Du-Form von: " + "; ".join(f"{k}: {de[:80]}" for k, de in fehlt.items())


def test_die_du_saetze_sagen_dasselbe():
    def saetze(t): return re.findall(r"«([^»]+)»", t)
    for k, du in INFORMAL.items():
        sie = texts.TEXTS[k][0]
        assert texts.placeholders(du) == texts.placeholders(sie) and saetze(du) == saetze(sie) and du != sie, k
        assert k in ("uhr.an", "kennen.anrede.satz") or not FORMELL.search(du), k


def test_du_gilt_fuer_saetze_und_fuer_fertige_texte(bau):  # noqa: F811
    d = sagen(bau(), "Duz mich", "Was kannst du alles?")
    assert "Ich bediene deinen PC" in d.voice.said[-1]
    assert texts.translate("Das lokale Modell llava hat im Speicher gerade keinen Platz. Schliessen Sie Programme, oder nehmen Sie qwen2.5vl:3b.").startswith("Das lokale Modell llava hat im Speicher gerade keinen Platz. Schliess")
    assert texts.translate("Sehen Sie das?") == "Sehen Sie das?"  # Unbekanntes bleibt
    texts.set_language("en")
    assert texts.T("hilfe.alles") == texts.TEXTS["hilfe.alles"][1]
    texts.set_language("de")
    sagen(d, "Siez mich wieder")
    assert "Ihr" in texts.T("hilfe.alles")
