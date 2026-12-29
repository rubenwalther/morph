"""Verknüpfungen nach einem Namenswechsel: Die neue tritt an die Stelle der alten, auch im Autostart, nie daneben. Und die eigenen Fenster bleiben gesperrt.
PowerShell gibt es hier nicht: Geprüft ist, was die Befehle enthalten, gelaufen sind sie nur unter Windows."""
import sys
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.app import app  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.safety.gatekeeper import why_blocked  # noqa: E402


@pytest.fixture
def frueher(monkeypatch):
    monkeypatch.setattr(app, "FORMER_NAMES", ("Alter Name",))


def test_anlegen_nimmt_die_alte_erst_weg_wenn_die_neue_da_ist(frueher):
    s = app.ps_create_shortcut("Desktop", "uvw", "run", "C:/x", "C:/x.ico")
    assert s.index("$s.Save()") < s.index("if (Test-Path -LiteralPath $p)") < s.index("Remove-Item -LiteralPath $a") < s.index("Write-Output $p")
    assert "'Alter Name.lnk'" in s and ".Arguments -match '(dirigent|morph)\\.app'" in s  # nur eine, die wirklich diese App startet
    assert s.count("{") == s.count("}") and s.count("(") == s.count(")")


def test_entfernen_meint_beide_namen(frueher):
    s = app.ps_remove_shortcut("Startup")
    assert "'Alter Name.lnk'" in s and f"'{app.NAME}.lnk'" in s and s.count("Remove-Item") == 2 and s.count("{") == s.count("}")
    assert "elseif ($alt) { Write-Output 'entfernt' }" in s  # auch wenn nur noch die alte dalag


def test_autostart_gilt_unter_beiden_namen(frueher):
    s = app.ps_has_autostart()
    assert " -or " in s and "'Alter Name.lnk'" in s and f"'{app.NAME}.lnk'" in s and "Remove-Item" not in s


@pytest.mark.parametrize("alt_da, ordner", [("True\n", ["Desktop", "Programs", "Startup"]), ("False\n", ["Desktop", "Programs"])])
def test_erneuern_zieht_den_autostart_mit_um(frueher, monkeypatch, tmp_path, alt_da, ordner):
    qt = N(QGuiApplication=type("Q", (), {"instance": staticmethod(lambda: True)}))
    monkeypatch.setitem(sys.modules, "PySide6", N(QtGui=qt))
    monkeypatch.setitem(sys.modules, "PySide6.QtGui", qt)
    gelaufen = []
    monkeypatch.setattr(app, "write_ico", lambda ziel: ziel)
    monkeypatch.setattr(app, "launcher", lambda: "uvw")
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    monkeypatch.setattr(app, "powershell", lambda s, *a: gelaufen.append(s) or N(returncode=0, stdout=alt_da if "CreateShortcut($p)" not in s else "ok", stderr=""))
    app.create_shortcuts()
    assert [o for s in gelaufen if "$s.Save()" in s for o in ("Desktop", "Programs", "Startup") if f"GetFolderPath('{o}')" in s] == ordner


@pytest.mark.parametrize("titel", configuration.OWN_TITLES)
def test_eigene_fenster_bleiben_gesperrt_auch_mit_alter_regeldatei(tmp_path, titel):
    """Ein Update ersetzt regeln.toml nie. Hiess das Fenster dort noch anders, sähe Claude sonst das Protokoll."""
    alt = "\n".join(z.replace(f'"{titel}", ', "").replace(f'"{titel}",', "") for z in (configuration.ROOT / "regeln.toml").read_text(encoding="utf-8").split("\n"))
    assert f'"{titel}"' not in alt
    (tmp_path / "regeln.toml").write_text(alt, encoding="utf-8")
    assert why_blocked("pythonw.exe", titel.title(), configuration.read_rules(tmp_path / "regeln.toml"))
