"""Start ohne Anthropic-Schlüssel: geht auf Abo und lokal; API-Weg und Schwarm über die API sagen klar, was fehlt."""
import sys
import types
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, __import__("os").path.dirname(__file__))
import attrappen as at  # noqa: E402
import test_schwarm as ts  # noqa: E402
from dirigent import konfig, weiche  # noqa: E402
from dirigent import schwarm as sw  # noqa: E402
from dirigent.hirn import Hirn, KeinSchluessel  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402

import dirigent.__main__ as haupt  # noqa: E402


@pytest.fixture
def anthropic_attrappe(monkeypatch):
    gebaut = []
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=lambda **kw: gebaut.append(kw) or N(kw=kw)))
    return gebaut


def k_mit(weg: str, konto: str = "privat"):
    return {"gehirn": {"weg": weg, "konto": konto}}


@pytest.mark.parametrize("weg", ["abo", "lokal"])
def test_start_ohne_schluessel_auf_abo_und_lokal(monkeypatch, anthropic_attrappe, weg):
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)
    assert haupt.start_klient(k_mit(weg)) is None and anthropic_attrappe == []


def test_start_ohne_schluessel_auf_der_api_bricht_mit_beiden_auswegen_ab(monkeypatch, anthropic_attrappe):
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)
    with pytest.raises(SystemExit) as e:
        haupt.start_klient(k_mit("api"))
    assert "uv run morph schluessel anthropic" in str(e.value) and 'weg = "abo"' in str(e.value)


def test_start_mit_schluessel_baut_den_klienten(monkeypatch, anthropic_attrappe):
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: {"anthropic": "sk-privat"}.get(name))
    assert haupt.start_klient(k_mit("abo")).kw["api_key"] == "sk-privat"
    with pytest.raises(SystemExit) as e:  # zweites Konto ohne eigenen Schlüssel: nie still der private
        haupt.start_klient(k_mit("api", haupt.konfigmodul.ZWEITKONTO))
    assert haupt.ZWEIT in str(e.value)
    assert haupt.start_klient(k_mit("abo", haupt.konfigmodul.ZWEITKONTO)) is None


def dirigent_ohne_schluessel(tmp_path, monkeypatch, weg="abo"):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    konfig.merke(tmp_path / "einstellungen.toml", "gehirn", "weg", weg)
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)
    d = object.__new__(haupt.Dirigent)
    d.k, d.protokoll, d.buehne, d.mund = konfig.lies(tmp_path), Protokoll(None), at.Buehne(), at.Mund()
    d.figur = at.figur(d.buehne)
    d.weg, d.klient, d._leiter = weg, None, ts.LeiterAttrappe()
    api = N(verlauf=[], klient=None)
    d.wege = {"api": api, weg: N(verlauf=[], verwerfen=lambda: None, vorwaermen=lambda: None)}
    d.hirn = d.wege[weg]
    d.kostenbuch = ts.buch(tmp_path)
    return d


@pytest.mark.parametrize("weg", ["abo", "lokal"])
def test_schalte_auf_api_ohne_schluessel_lehnt_ab_und_laesst_die_datei(tmp_path, monkeypatch, weg):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch, weg)
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    satz = d.einstellen("weg", "api")
    assert "fehlt der Schlüssel" in satz and ("Abo" if weg == "abo" else "lokalen") in satz
    assert any("uv run morph schluessel anthropic" in z for z in gesagt)
    assert d.weg == weg and konfig.lies(tmp_path).werte["gehirn"]["weg"] == weg  # der nächste Start geht noch


def test_schalte_auf_api_nimmt_einen_inzwischen_abgelegten_schluessel(tmp_path, monkeypatch, anthropic_attrappe):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: "sk-neu" if name == "anthropic" else None)
    assert d.einstellen("weg", "api") == "Ab jetzt über die API mit Guthaben."
    assert d.weg == "api" and d.klient.kw["api_key"] == "sk-neu" and d.wege["api"].klient is d.klient
    assert konfig.lies(tmp_path).werte["gehirn"]["weg"] == "api"


def test_tresor_fehler_zaehlt_als_kein_schluessel(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: (_ for _ in ()).throw(RuntimeError("kein Tresor")))
    assert d.api_bereit() is False


def test_schwarm_ueber_die_api_ohne_schluessel_startet_keinen_helfer(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr("dirigent.abo.finde_claude", lambda: None)  # sonst nähme er das Abo
    assert d.k.werte["schwarm"]["weg"] == "api"
    satz = d.schwarm("Vergleiche", 2)
    assert "fehlt der Schlüssel" in satz and "Schwarm übers Abo" in satz and d._leiter.auftraege == []
    assert d.fest(weiche.verstehe("Schwarm: vergleiche Monitore", lambda n: False)) is True
    assert "fehlt der Schlüssel" in d.mund.gesagt[-1] and d._leiter.auftraege == []


def test_schwarm_uebers_abo_braucht_keinen_schluessel(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    d.k.werte["schwarm"]["weg"] = "abo"
    assert "Digitec" in d.schwarm("Vergleiche", 2) and d._leiter.auftraege == [("Vergleiche", 2)]


def test_schwarm_auf_die_api_umstellen_ohne_schluessel_lehnt_ab(tmp_path, monkeypatch):
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    konfig.merke(tmp_path / "einstellungen.toml", "schwarm", "weg", "abo")
    d.k.werte["schwarm"]["weg"] = "abo"
    d.fest(weiche.verstehe("Schwarm über die API", lambda n: False))
    assert "fehlt der Schlüssel" in d.mund.gesagt[-1]
    assert konfig.lies(tmp_path).werte["schwarm"]["weg"] == "abo"


def test_hirn_ohne_klient_sagt_was_fehlt():
    h = object.__new__(Hirn)
    h.klient = None
    with pytest.raises(KeinSchluessel, match="schluessel anthropic"):
        h._anfrage([])


def test_anfrager_ohne_klient_ist_ein_schwarmfehler():
    k = {"gehirn": {"modell": "claude-sonnet-5-5", "gruendlichkeit": "low"}}
    a = sw.Anfrager(lambda: None, k, N(pruefen=lambda: None), None, Protokoll(None))
    with pytest.raises(sw.SchwarmFehler, match="fehlt der Schlüssel"):
        a.frage("System", [{"role": "user", "content": "x"}])


def test_pruefstufe_schluessel_geht_ohne_schluessel_auf_dem_abo(monkeypatch, tmp_path, anthropic_attrappe):
    from dirigent import windows as w
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(w, "dpi_an", lambda: None)
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))
    monkeypatch.setattr(haupt, "schluessel_holen", lambda name: None)
    gesagt = []
    monkeypatch.setattr(haupt, "sag", gesagt.append)
    k = konfig.lies()
    k.werte["gehirn"]["weg"] = "abo"
    assert haupt.pruefen(k, "schluessel") == 0 and "nicht nötig" in gesagt[-1]
    k.werte["gehirn"]["weg"] = "api"
    assert haupt.pruefen(k, "schluessel") == 1


def test_schwarm_ohne_schluessel_nimmt_das_abo_mit_dem_er_ohnehin_arbeitet(tmp_path, monkeypatch):
    """22.12.: Der Schwarm startete nicht, weil der API-Schlüssel fehlte, obwohl Morph selbst über das Abo lief."""
    from dirigent import abo
    d = dirigent_ohne_schluessel(tmp_path, monkeypatch)
    monkeypatch.setattr(abo, "finde_claude", lambda: ["claude"])
    assert d._schwarm_ohne_schluessel() is None and d.k.werte["schwarm"]["weg"] == "abo"
    assert any("mit Ihrem Abo" in str(b) for b in d.buehne.post)
    d.weg, d.k.werte["schwarm"]["weg"] = "lokal", "api"  # denkt er selbst nicht über das Abo, nimmt er es auch für die Helfer nicht ungefragt
    assert "Schlüssel" in d._schwarm_ohne_schluessel() and d.k.werte["schwarm"]["weg"] == "api"
