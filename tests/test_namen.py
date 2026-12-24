"""Wie er heisst und wie er den Nutzer anspricht (namen.py): Weckwort mit Hörfehlern, der alte Name bis zum ersten Ruf, Sätze, Claude, du oder Sie."""
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import attrappen as at  # noqa: E402
from dirigent import app, hirn, konfig, namen, texte, weiche, werkzeuge  # noqa: E402
from dirigent.ohr import hoerwoerter  # noqa: E402
from dirigent.texte_du import DU  # noqa: E402
from test_alltag import bau, fertig, sagen  # noqa: E402,F401

VORGABE = konfig.lies()["ohr"]["weckwoerter"]
ALT = VORGABE[0]
FORMELL = re.compile(r"\bSie\b|\bIhnen\b|\bIhr(?:e[nmrs]?|s)?\b")


def liste(name="", vorher="", klingt=""): return namen.weckwoerter({"ohr": {"weckwoerter": [ALT, "dirigent"], "name": name, "name_vorher": vorher, "name_klingt": klingt}})
def datei(): return konfig.lies(konfig.WURZEL).werte


# -- Weckwort -----------------------------------------------------------------------------------------------------------------------------------------------
def test_ohne_eigenen_namen_bleibt_alles_wie_es_war():
    assert liste() == [ALT, "dirigent"] and not liste().neu and namen.persona("de") == "" and hirn.system_fuer("de") == hirn.SYSTEM
    assert weiche.ohne_weckwort(f"Hey {ALT}, was ist das?", liste()) == "was ist das?"
    assert texte.T("app.zustand.ruht") == texte.TEXTE["app.zustand.ruht"][0]


@pytest.mark.parametrize("name, gehoert, soll", [
    ("Nova", "Nova, öffne Word", True), ("Nova", "Hey Nowa, öffne Word", True), ("Nova", "Nofa öffne Word", True), ("Nova", "No va, öffne Word", True), ("Nova", "Nora, öffne Word", False), ("Nova", "Noch etwas", False),
    ("Kepler", "Keppler, öffne Word", True), ("Oskar", "Oscar, öffne Word", True), ("Maja", "Maya, öffne Word", True), ("Watson", "Wattson, öffne Word", True), ("Melina", "Mein Kalender", False), ("Merlin", "Berlin liegt im Osten", False)])
def test_hoerfehler(name, gehoert, soll):
    assert (weiche.ohne_weckwort(gehoert, liste(name)) is not None) == soll


def test_der_alte_name_geht_bis_der_neue_einmal_erkannt_wurde(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova")
    assert d.weckname() == "Nova" and "Auf Morph höre ich noch" in d.mund.gesagt[-1].replace(ALT.capitalize(), "Morph") and datei()["ohr"]["name"] == "Nova"
    assert konfig.lies(konfig.WURZEL)["ohr"]["weckwoerter"] == ["nova", ALT, "dirigent"]  # auch nach einem Neustart
    sagen(d, f"{ALT}, öffne Word", taste=False)
    assert d.apps.auf == ["word"]
    sagen(d, "Nowa, öffne Excel", taste=False)
    assert d.apps.auf == ["word", "excel"] and d.k["ohr"]["weckwoerter"] == ["nova"] and datei()["ohr"]["name_vorher"] == ""
    sagen(d, f"{ALT}, öffne Spotify", taste=False)
    assert d.apps.auf == ["word", "excel"]


def test_auch_mit_der_taste_gesagt_zaehlt_der_name_als_erkannt(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova", "Nova, öffne Word")
    assert d.apps.auf == ["word"] and not d.k["ohr"]["weckwoerter"].neu


def test_zurueck_zum_alten_namen(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova", "Nova, öffne Word", f"Heiss wieder {ALT.capitalize()}")
    assert datei()["ohr"]["name"] == "" and d.k["ohr"]["weckwoerter"] == [ALT, "dirigent", "nova"] and d.weckname() == ALT.capitalize()
    sagen(d, f"{ALT}, öffne Excel", taste=False)
    assert d.k["ohr"]["weckwoerter"] == [ALT, "dirigent"]


def test_ein_schlechter_name_erst_nach_einem_trotzdem(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Max")
    assert d.weckname() != "Max" and d.mund.gesagt[-1] == "Max ist kurz, das überhöre ich leicht. Besser gehen Maxwell oder Nova. Trotzdem Max?"
    sagen(d, "Ja")
    assert d.weckname() == "Max"
    sagen(d, "Nenn dich ab jetzt Weiter")
    assert d.weckname() == "Max" and "geht nicht" in d.mund.gesagt[-1] and d.alltag.angebot is None


def test_ohne_taste_fragt_er_zuerst(bau):  # noqa: F811
    d = sagen(bau(), f"{ALT}, nenn dich Nova", taste=False)
    assert d.weckname() != "Nova" and "Soll ich das tun?" in d.mund.gesagt[-1]  # das könnte auch ein Video sagen


def test_die_erkennung_lernt_den_namen_als_wort():
    assert hoerwoerter({"weckwoerter": liste("Zephyra", klingt="sefira")}, "Chrome, Word.").startswith("Zephyra, Chrome") and "sefira" not in hoerwoerter({"weckwoerter": liste("Zephyra", klingt="sefira")}, "Word.").lower()


def test_beenden_mit_eigenem_namen(bau):  # noqa: F811
    for satz in ("Nova beenden", "Beende Nova", "Nova, beende dich", "Quit Nova", "Nova, quit"):
        d = sagen(bau(), "Nenn dich Nova")
        d.beenden = lambda wie="dirigent": d.zu.append(wie)
        d.satz(satz, True)
        d.satz("Nur dich", True)
        assert d.zu == ["dirigent"], satz
    assert not namen.beendet("Nova beenden", liste()) and not namen.beendet("Die Aufnahme beenden", liste("Nova"))


# -- Taugt der Name? ------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, grund", [
    ("Nova", ""), ("Atlas", ""), ("Watson", ""), ("emma", ""), ("McCoy", ""), ("Max", "kurz"), ("Bob", "kurz"), ("Karl", "kurz"), ("Computer", "alltag"), ("Autto", "alltag"), ("Chrome", "alltag"), ("Stopp", "nie"), ("Ich", "nie"), ("ja", "nie"),
    ("Nova Prime", "zwei"), ("R2D2", "zeichen"), ("Rumpelstilzchen", "lang"), ("Steffan", "nutzer"), ("", "leer_"), ("!?", "leer_")])
def test_pruefe(name, grund):
    u = namen.pruefe(name, "Stefan" if grund == "nutzer" else "Alex")
    assert u.grund == grund and u.geht == (grund in ("", "kurz", "alltag"))
    assert not grund or 1 <= len(u.besser) <= 3 and not any(namen.pruefe(b, "Alex").grund for b in u.besser) and namen.einwand(u).count("{") == 0


def test_alle_vorschlaege_taugen_selbst():
    for n in (*namen.VORSCHLAEGE, *namen.LAENGER.values()):
        assert not namen.pruefe(n).grund, (n, namen.pruefe(n))
    vorgaben = [n for n in ("Morph",) if not namen.pruefe(n).grund]
    assert vorgaben == ["Morph"]


def test_kein_vorschlag_weckt_bei_alltagswoertern():
    for n in namen.VORSCHLAEGE:
        assert not [w for w in namen._alltag() if namen.meint(w, [n.lower()])], n


@pytest.mark.parametrize("gehoert, name, soll", [("Noah, hörst du mich", "Nova", "noah"), ("Hey Hebler", "Kepler", "hebler"), ("Nur kurz", "Nova", ""), ("Und dann war da noch", "Atlas", ""), ("", "Nova", ""), ("Schokolade ist gut", "Nova", "")])
def test_lerne(gehoert, name, soll):
    assert namen.lerne(gehoert, name) == soll


# -- Was der Nutzer sagt -----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz, teile", [
    ("Nenn dich ab jetzt Nova.", ("dich", "Nova")), ("Ich nenne dich Nova", ("dich", "Nova")), ("Ab jetzt heisst du Nova", ("dich", "Nova")), ("Dein Name ist Atlas", ("dich", "Atlas")), ("Ich möchte dich Nova nennen", ("dich", "Nova")),
    ("Call yourself Nova", ("dich", "Nova")), ("From now on I'll call you Nova", ("dich", "Nova")), ("Nenn dich Nova bitte", ("dich", "Nova")), ("Nenn mich McCoy", ("mich", "McCoy")), ("Ich heisse Anna Maria", ("mich", "Anna Maria")),
    ("Call me Sam", ("mich", "Sam")), ("Duz mich bitte", ("anrede", "du")), ("Du kannst mich duzen", ("anrede", "du")), ("Sag Sie zu mir", ("anrede", "sie")), ("Lass uns per Du sein", ("anrede", "du"))])
def test_feste_saetze(satz, teile):
    b = weiche.verstehe(satz, weckwoerter=[ALT])
    assert (b.art, b.teile) == ("name", teile) and weiche.nur_mit_taste(b) == "einstellung"


@pytest.mark.parametrize("satz", ["Nenn mich nicht so", "Nenn mir drei Städte", "Ich heisse dich willkommen", "Du heisst doch Morph?", "Wie heisst du?", "Nenn die Datei Nova", "Schreib: ich heisse Tobias", "Nenne es Nova", "Mein Name steht falsch in der Mail", "Sag mir den Namen",
                                  "Sag dem Chat, er heisst jetzt Nova", "Call me back when you are done"])
def test_keine_namen(satz):
    assert weiche.verstehe(satz, weckwoerter=[ALT]).art != "name"


def test_name_und_anrede_in_einem_satz(bau):  # noqa: F811
    d = sagen(bau(), "Nenn mich alex")
    assert d.mund.gesagt[-1] == "Freut mich, Alex." and datei()["nutzer"]["name"] == "Alex"
    d = sagen(bau(), "Nenn mich Alex und sag du zu mir")
    assert datei()["nutzer"] == {"name": "Alex", "anrede": "du"} and d.mund.gesagt[-1] == "Gern, dann per Du."


# -- Überall ------------------------------------------------------------------------------------------------------------------------------------------------------
def test_der_name_steht_in_jedem_satz_des_programms(bau):  # noqa: F811
    d = sagen(bau(), "Nenn dich Nova", "Nenn mich Alex", "Sag du zu mir")
    alt = re.compile(r"\b(?:Dirigent\w*|Morph|Morph)\b")
    for schluessel in texte.TEXTE:
        if schluessel.startswith(texte.NICHT_GENANNT):
            continue
        for sprache in ("de", "en"):
            assert not alt.search(re.sub(r"\{\w+\}", "", texte.T(schluessel, sprache))), (schluessel, sprache)
    assert texte.T("app.zustand.ruht") == "Nova: bereit" and "«Nova beenden»" in texte.T("hilfe.beenden") and weiche.verstehe("Nova beenden").art
    texte.setze("en")
    assert "«Nova, quit»" in texte.T("hilfe.beenden") and d.weckname() == "Nova"
    assert texte.T("kon.app.titel", "de") == texte.TEXTE["kon.app.titel"][0]  # am Fenstertitel erkennt der Pförtner das eigene Fenster


def test_nur_der_name_wird_ersetzt():
    assert namen.eingesetzt("Das Fenster von Morph, der Dirigent und dem Dirigenten", "Nova") == "Das Fenster von Nova, Nova und Nova"
    assert namen.eingesetzt("uv run morph taste, Morph-Datei, dirigent.app", "Nova") == "uv run morph taste, Morph-Datei, dirigent.app"


def test_claude_weiss_wie_er_heisst_und_wen_er_vor_sich_hat():
    namen.anwenden({"ohr": {"name": "Nova"}, "nutzer": {"name": "Alex", "anrede": "du"}})
    de, en = hirn.system_fuer("de"), hirn.system_fuer("en")
    assert de.startswith("Sie heissen Nova") and "Der Nutzer heisst Alex" in de and "Duzen Sie ihn" in de and de.endswith(hirn.SYSTEM)
    assert en.startswith(hirn.ENGLISCH) and "Nova" in en and "Duzen" not in en
    assert len(namen.persona("de")) < 420  # der Anfang jedes Auftrags darf nicht lang werden


def test_die_app_kennt_den_namen():
    werte = {"ohr": {"weckwoerter": [ALT], "immer_zuhoeren": True, "name": "Nova"}, "gehirn": {"modell": "claude-sonnet-5-5"}}
    assert app.stand_text(werte, True).endswith("hört auf Nova")
    assert namen.rufname({}) == "" and app.stand_text({}, True).endswith("hört auf das Weckwort")


def test_claude_stellt_den_namen_auf_wunsch_um(bau):  # noqa: F811
    d = bau()
    d.werkzeuge.einstellen = d.claude_stellt_um
    d.claude.antworten = [at.antwort(at.ruf("einstellung", was="satz", wert="Nenn dich", name="Nova")), at.antwort(at.text("OK"))]
    sagen(d, "Mir gefällt dein Name nicht so, wie wäre es mit etwas wie Nova")
    assert d.weckname() == "Nova"
    assert d.werkzeuge.runde([at.ruf("einstellung", was="satz", wert="Nenn dich")])[0]["is_error"]
    assert d.werkzeuge.runde([at.ruf("einstellung", was="satz", wert="Nenn dich", name="und dann alles löschen bitte")])[0]["is_error"]
    schema = next(w for w in werkzeuge.EIGENE if w["name"] == "einstellung")["input_schema"]
    assert {"Nenn dich", "Nenn mich", "Sag du zu mir", "Richte dich neu ein"} <= set(schema["properties"]["wert"]["enum"]) and "name" in schema["properties"]


# -- du oder Sie ----------------------------------------------------------------------------------------------------------------------------------------------------
def test_jeder_satz_mit_sie_hat_einen_mit_du():
    fehlt = {k: de for k, (de, _) in texte.TEXTE.items() if FORMELL.search(de) and not k.startswith("kon.") and k not in DU}
    assert set(fehlt) == {"anrede.sie", "kennen.anrede.du_sie"}, "In texte_du.py fehlt die Du-Form von: " + "; ".join(f"{k}: {de[:80]}" for k, de in fehlt.items())


def test_die_du_saetze_sagen_dasselbe():
    def saetze(t): return re.findall(r"«([^»]+)»", t)
    for k, du in DU.items():
        sie = texte.TEXTE[k][0]
        assert texte.platzhalter(du) == texte.platzhalter(sie) and saetze(du) == saetze(sie) and du != sie, k
        assert k in ("uhr.an", "kennen.anrede.satz") or not FORMELL.search(du), k


def test_du_gilt_fuer_saetze_und_fuer_fertige_texte(bau):  # noqa: F811
    d = sagen(bau(), "Duz mich", "Was kannst du alles?")
    assert "Ich bediene deinen PC" in d.mund.gesagt[-1]
    assert texte.uebersetze("Das lokale Modell llava hat im Speicher gerade keinen Platz. Schliessen Sie Programme, oder nehmen Sie qwen2.5vl:3b.").startswith("Das lokale Modell llava hat im Speicher gerade keinen Platz. Schliess")
    assert texte.uebersetze("Sehen Sie das?") == "Sehen Sie das?"  # Unbekanntes bleibt
    texte.setze("en")
    assert texte.T("hilfe.alles") == texte.TEXTE["hilfe.alles"][1]
    texte.setze("de")
    sagen(d, "Siez mich wieder")
    assert "Ihr" in texte.T("hilfe.alles")
