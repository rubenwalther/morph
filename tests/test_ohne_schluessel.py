"""Start ohne Anthropic-Schlüssel: geht auf Abo und lokal; API-Weg und Schwarm über die API sagen klar, was fehlt."""
import sys
import types
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, __import__("os").path.dirname(__file__))
import attrappen as at  # noqa: E402
import test_schwarm as ts  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.helpers import swarm as sw  # noqa: E402
from morph.brain.api_brain import ApiBrain, MissingKeyError  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402

import morph.__main__ as haupt  # noqa: E402
from morph.core import api_keys, checks, orchestrator  # noqa: E402
from program_parts import replace_in_main  # noqa: E402


@pytest.fixture
def anthropic_attrappe(monkeypatch):
    gebaut = []
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: gebaut.append(kw) or N(kw=kw)))
    return gebaut


def k_mit(weg: str, konto: str = "privat"):
    return {"gehirn": {"weg": weg, "konto": konto}}


@pytest.mark.parametrize("weg", ["abo", "lokal"])
def test_start_ohne_schluessel_auf_abo_und_lokal(monkeypatch, anthropic_attrappe, weg):
    replace_in_main(monkeypatch, "read_key", lambda name: None)
    assert api_keys.start_client(k_mit(weg)) is None and anthropic_attrappe == []


def test_start_ohne_schluessel_auf_der_api_bricht_mit_beiden_auswegen_ab(monkeypatch, anthropic_attrappe):
    replace_in_main(monkeypatch, "read_key", lambda name: None)
    with pytest.raises(SystemExit) as e:
        api_keys.start_client(k_mit("api"))
    assert "uv run morph schluessel anthropic" in str(e.value) and 'weg = "abo"' in str(e.value)


def test_start_mit_schluessel_baut_den_klienten(monkeypatch, anthropic_attrappe):
    replace_in_main(monkeypatch, "read_key", lambda name: {"anthropic": "sk-privat"}.get(name))
    assert api_keys.start_client(k_mit("abo")).kw["api_key"] == "sk-privat"
    with pytest.raises(SystemExit) as e:  # zweites Konto ohne eigenen Schlüssel: nie still der private
        api_keys.start_client(k_mit("api", haupt.configuration.SECOND_ACCOUNT))
    assert api_keys.SECOND in str(e.value)
    assert api_keys.start_client(k_mit("abo", haupt.configuration.SECOND_ACCOUNT)) is None


def dirigent_ohne_schluessel(tmp_path, monkeypatch, weg="abo"):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    configuration.save_value(tmp_path / "einstellungen.toml", "gehirn", "weg", weg)
    replace_in_main(monkeypatch, "read_key", lambda name: None)
    d = object.__new__(orchestrator.Morph)
    d.config, d.log, d.stage, d.voice = configuration.read(tmp_path), EventLog(None), at.Buehne(), at.Mund()
    d.figure = at.figur(d.stage)
    d.way, d.client, d._swarm_leader = weg, None, ts.LeiterAttrappe()
    api = N(history=[], client=None)
    d.ways = {"api": api, weg: N(history=[], discard=lambda: None, warm_up=lambda: None)}
    d.brain = d.ways[weg]
    d.cost_book = ts.buch(tmp_path)
    return d


@pytest.mark.parametrize("weg", ["abo", "lokal"])
def test_schalte_auf_api_ohne_schluessel_lehnt_ab_und_laesst_die_datei(tmp_path, monkeypatch, weg):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch, weg)
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    satz = d.change_setting("weg", "api")
    assert "fehlt der Schlüssel" in satz and ("Abo" if weg == "abo" else "lokalen") in satz
    assert any("uv run morph schluessel anthropic" in z for z in gesagt)
    assert d.way == weg and configuration.read(tmp_path).values["gehirn"]["weg"] == weg  # der nächste Start geht noch


def test_schalte_auf_api_nimmt_einen_inzwischen_abgelegten_schluessel(tmp_path, monkeypatch, anthropic_attrappe):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    replace_in_main(monkeypatch, "read_key", lambda name: "sk-neu" if name == "anthropic" else None)
    assert d.change_setting("weg", "api") == "Ab jetzt über die API mit Guthaben."
    assert d.way == "api" and d.client.kw["api_key"] == "sk-neu" and d.ways["api"].client is d.client
    assert configuration.read(tmp_path).values["gehirn"]["weg"] == "api"


def test_tresor_fehler_zaehlt_als_kein_schluessel(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    replace_in_main(monkeypatch, "read_key", lambda name: (_ for _ in ()).throw(RuntimeError("kein Tresor")))
    assert d.api_is_ready() is False


def test_schwarm_ueber_die_api_ohne_schluessel_startet_keinen_helfer(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr("morph.brain.subscription_brain.find_claude", lambda: None)  # sonst nähme er das Abo
    assert d.config.values["schwarm"]["weg"] == "api"
    satz = d.run_helpers("Vergleiche", 2)
    assert "fehlt der Schlüssel" in satz and "Schwarm übers Abo" in satz and d._swarm_leader.auftraege == []
    assert d.run_fixed(understanding.understand("Schwarm: vergleiche Monitore", lambda n: False)) is True
    assert "fehlt der Schlüssel" in d.voice.said[-1] and d._swarm_leader.auftraege == []


def test_schwarm_uebers_abo_braucht_keinen_schluessel(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    d.config.values["schwarm"]["weg"] = "abo"
    assert "Digitec" in d.run_helpers("Vergleiche", 2) and d._swarm_leader.auftraege == [("Vergleiche", 2)]


def test_schwarm_auf_die_api_umstellen_ohne_schluessel_lehnt_ab(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    configuration.save_value(tmp_path / "einstellungen.toml", "schwarm", "weg", "abo")
    d.config.values["schwarm"]["weg"] = "abo"
    d.run_fixed(understanding.understand("Schwarm über die API", lambda n: False))
    assert "fehlt der Schlüssel" in d.voice.said[-1]
    assert configuration.read(tmp_path).values["schwarm"]["weg"] == "abo"


def test_hirn_ohne_klient_sagt_was_fehlt():
    h = object.__new__(ApiBrain)
    h.client = None
    with pytest.raises(MissingKeyError, match="schluessel anthropic"):
        h._request([])


def test_anfrager_ohne_klient_ist_ein_schwarmfehler():
    k = {"gehirn": {"modell": "claude-sonnet-5-5", "gruendlichkeit": "low"}}
    a = sw.Asker(lambda: None, k, N(check_limits=lambda: None), None, EventLog(None))
    with pytest.raises(sw.SwarmError, match="fehlt der Schlüssel"):
        a.ask("System", [{"role": "user", "content": "x"}])


def test_pruefstufe_schluessel_geht_ohne_schluessel_auf_dem_abo(monkeypatch, tmp_path, anthropic_attrappe):
    from morph.desktop import windows as w
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(w, "use_real_pixels", lambda: None)
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    replace_in_main(monkeypatch, "read_key", lambda name: None)
    gesagt = []
    replace_in_main(monkeypatch, "say", gesagt.append)
    k = configuration.read()
    k.values["gehirn"]["weg"] = "abo"
    assert checks.check(k, "schluessel") == 0 and "nicht nötig" in gesagt[-1]
    k.values["gehirn"]["weg"] = "api"
    assert checks.check(k, "schluessel") == 1


def test_schwarm_ohne_schluessel_nimmt_das_abo_mit_dem_er_ohnehin_arbeitet(tmp_path, monkeypatch):
    """22.12.: Der Schwarm startete nicht, weil der API-Schlüssel fehlte, obwohl Morph selbst über das Abo lief."""
    from morph.brain import subscription_brain
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr(subscription_brain, "find_claude", lambda: ["claude"])
    assert d._helpers_without_key() is None and d.config.values["schwarm"]["weg"] == "abo"
    assert any("mit Ihrem Abo" in str(b) for b in d.stage.post)
    d.way, d.config.values["schwarm"]["weg"] = "lokal", "api"  # denkt er selbst nicht über das Abo, nimmt er es auch für die Helfer nicht ungefragt
    assert "Schlüssel" in d._helpers_without_key() and d.config.values["schwarm"]["weg"] == "api"
