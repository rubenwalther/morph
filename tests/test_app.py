import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from morph.app import app  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.language import understanding  # noqa: E402

KENNT = {"spotify", "chrome"}.__contains__


@pytest.mark.parametrize("zeile,klasse", [
    ("Traceback (most recent call last):", "fehler"), ("Fehler: AttributeError('x')", "fehler"),
    ("  ! Taste 2.6 s gehalten, aber das Mikrofon lieferte nur Stille", "fehler"),
    ("  [fehler, 0 Runden, 2.12 s, Abo] Claude Code meldet einen Fehler", "fehler"), ("  [grenze, 40 Runden] x", "fehler"),
    ("Einstellungen: regeln.toml: fehlt oder leer: x", "fehler"), ("> Öffne YouTube.", "hinweis"),
    ("  · 00:10:01.123 pfoertner: aktion=left_click, art=erlaubt", "hinweis"), ("--- Start: -m morph start", "hinweis"),
    ("  [fertig, 3 Runden, 5.6 s, 0.143 USD] 12 mal 12 ergibt 144.", "normal"), ("Mikrofon: Mikrofon (Contoso PRO 7 Wirele", "normal"),
    ("Bereit. Erkennung: large-v3-turbo auf der Grafikkarte.", "normal")])
def test_klasse(zeile, klasse):
    assert app.line_kind(zeile) == klasse


@pytest.mark.parametrize("zeile,soll", [
    ("Bereit. Erkennung: small auf dem Prozessor.", "ruht"), ("> Öffne Paint bitte.", "denkt"),
    ("  [fertig, 1 Runden, 1.44 s, 0.105 USD] Ich öffne Programme", "ruht"), ("  [fest] Ab jetzt denke ich mit Sonnet.", "ruht"),
    ("  [gestoppt, 6 Runden, 19.36 s] Sie haben die Maus", "gestoppt"), ("  [fehler, 0 Runden] Ollama läuft nicht", "fehler"),
    ("  · 00:01:02.000 pfoertner: aktion=key, art=fragen, grund=Enter", "karte"),
    ("  · 00:01:05.000 freigabe_antwort: wort=ja, taste=doppeltipp", "denkt"), ("Traceback (most recent call last):", "fehler"),
    ("Mikrofon: Mikrofon (Contoso PRO 7 Wirele", None), ("", None)])
def test_zustand(zeile, soll):
    assert app.state_from_line(zeile) == soll


@pytest.mark.parametrize("satz,art,teile", [
    *[(s, "modell", ({"Opus 5.6": "opus56", "Opus 5.5": "opus55"}.get(k, k.split()[0].lower()),)) for k, s in app.MODELS.items()],
    (app.WAYS["API (Guthaben)"], "weg", ("api",)), (app.WAYS["Abo (Claude Code)"], "weg", ("abo",)),
    (app.WAYS["Lokal (Ollama)"], "weg", ("lokal",)),
    (app.ACCOUNTS["Privat"], "konto", ("privat",)), *[(s, "konto", (configuration.SECOND_ACCOUNT,)) for n, s in app.ACCOUNTS.items() if n != "Privat"],
    (app.LISTENING["Immer (jeder Satz ist ein Auftrag)"], "ohr", ("immer",)), (app.LISTENING["Nur auf das Weckwort"], "ohr", ("morph",)),
    (app.EMERGENCY_STOP, "stopp", ())])
def test_menuesaetze_sind_feste_befehle(satz, art, teile):
    """Jeder Menüeintrag geht als Zeile an den Dirigenten; die Weiche muss ihn ohne Claude erkennen (gratis, sofort)."""
    b = understanding.understand(satz, KENNT)
    assert (b.kind, b.parts) == (art, teile)


def test_kindprozess():
    assert app.child_command(False, "py") == ["py", "-m", "morph", "start"]
    assert app.child_command(True, "py")[-1] == "--debug"
    env = app.child_environment({"PATH": "x", "PYTHONUTF8": "0"})
    assert env == {"PATH": "x", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}


def test_bericht_befehl():
    assert app.report_command("py") == ["py", "-m", "morph", "bericht", "3"]
    assert len(app.ACCOUNTS) == 2




def test_finde_uv_rueckfall(monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda name: None)
    assert app.find_uv("uvw").replace("\\", "/").endswith(".local/bin/uvw" + (".exe" if sys.platform == "win32" else ""))
    monkeypatch.setattr(app.shutil, "which", lambda name: "/x/uvw")
    assert app.find_uv("uvw") == "/x/uvw"


def test_verknuepfung():
    ziel, argumente = app.shortcut_target(r"C:\Users\nutzer\.local\bin\uvw.exe", Path(r"C:\Users\nutzer\dirigent"))
    assert ziel.endswith("uvw.exe") and argumente == r'run --project "C:\Users\nutzer\dirigent" python -m morph.app'
    s = app.ps_create_shortcut("Desktop", ziel, argumente, r"C:\Users\O'Brien\mein-projekt", r"C:\x\dirigent.ico")
    assert "GetFolderPath('Desktop')" in s and "'Morph.lnk'" in s and "$s.Save()" in s
    assert r"'C:\Users\O''Brien\mein-projekt'" in s  # Apostroph im Pfad sauber verdoppelt
    assert r"$s.IconLocation = 'C:\x\dirigent.ico,0'" in s
    assert s.count("'") % 2 == 0
    with pytest.raises(ValueError):
        app.ps_create_shortcut("Windows", ziel, argumente, "a", "b")
    weg = app.ps_disable_autostart()
    assert "GetFolderPath('Startup')" in weg and "'Morph.lnk'" in weg and "Remove-Item -LiteralPath $p" in weg


def test_ps_text():
    assert app.ps_quote("a'b") == "'a''b'" and app.ps_quote("") == "''"


def test_app_einstellungen(tmp_path):
    d = tmp_path / "app.json"
    assert app.read_app_state(d) == {}
    app.save_app_state(d, debug=True)
    app.save_app_state(d, anderes=1)
    assert app.read_app_state(d) == {"debug": True, "anderes": 1}
    d.write_text("[kaputt", encoding="utf-8")
    assert app.read_app_state(d) == {}


    d.write_text('{"debug": true, "fenster_laedt": "laedt"}', encoding="utf-8")
    app.save_app_state(d, fenster_laedt=None)
    assert app.read_app_state(d) == {"debug": True}


def test_eine_neue_fassung_des_fensters_faellt_auf(tmp_path, monkeypatch):
    """Die laufende App behält ihr Python, die Seite kommt bei jedem Laden neu von der Platte. Früher zählte nur app.py: Änderte eine Fassung nur das Fenster, redete neue Seite mit
    alter App, und niemand sagte "einmal Beenden und neu öffnen"."""
    ordner = tmp_path / "morph"
    shutil.copytree(Path(app.__file__).parent.parent, ordner, ignore=shutil.ignore_patterns("__pycache__", "handbuch"))
    monkeypatch.setattr(app.config, "PACKAGE", ordner)
    vorher = app.installed_version()
    (ordner / "web" / "app" / "__pycache__").mkdir()
    assert vorher and app.installed_version() == vorher
    for n in (*app.LOADED_FILES, "web/app/app.js"):
        inhalt = (ordner / n).read_bytes()
        (ordner / n).write_bytes(inhalt + b"\n")
        assert app.installed_version() not in ("", vorher), n
        (ordner / n).write_bytes(inhalt)
    for n in ("common/texts.py", "common/texts_informal.py", "language/understanding.py"):  # die ändern sich mit fast jeder Fassung, und die App läuft damit weiter
        (ordner / n).write_bytes((ordner / n).read_bytes() + b"\n")
    assert app.installed_version() == vorher


def test_die_app_kennt_alles_was_sie_beim_start_laedt():
    r = subprocess.run([sys.executable, "-c", "import sys, morph.app.app; print(*('/'.join(n.split('.')[1:]) + '.py' for n in sys.modules if n.count('.') == 2 and n.startswith('morph.')))"], capture_output=True, text=True, cwd=str(app.config.ROOT))
    assert set(r.stdout.split()) == {*app.LOADED_FILES, "common/texts.py", "common/texts_informal.py"}


def test_farben_vollstaendig():
    for z in ("ruht", "denkt", "karte", "fehler", "gestoppt", "aus", "hoert"):
        assert app.STATE_COLORS[z].startswith("#")


@pytest.mark.skipif(not __import__("importlib").util.find_spec("PySide6"), reason="PySide6 fehlt (unter Linux normal)")
def test_symbol_wird_gemalt():
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.instance() or QGuiApplication(["x", "-platform", "offscreen"])
    for g in (16, 32, 256):
        bild = app.draw_icon(g, app.STATE_COLORS["ruht"])
        assert bild.width() == g and bild.pixelColor(g // 2, g // 2).alpha() > 0 and bild.pixelColor(0, 0).alpha() == 0


def test_karte_und_fest_aus_der_ausgabe():
    from morph.app.app import state_from_line
    assert state_from_line("  ? Karte: Mail senden") == "karte"
    assert state_from_line("  [fest] Ab jetzt denke ich mit Sonnet.") == "ruht"


def test_sync_behaelt_alle_extras():
    assert app.sync_command("uv", ["gpu", "gemini"]) == ["uv", "sync", "--extra", "gpu", "--extra", "gemini"]
    assert app.sync_command("uv", []) == ["uv", "sync"]
    assert app.sync_command("uv", ["gemini"]) == ["uv", "sync", "--extra", "gemini"]
    assert isinstance(app.installed_extras(), list)


# -- Stand im Menü (oberste Zeile, Häkchen in den Untermenüs) --------------------------------------------------------------
def einstellungen(tmp_path, gehirn="", ohr="", buehne="", privat=None):
    (tmp_path / "einstellungen.toml").write_text(
        f"[gehirn]\n{gehirn}\n[ohr]\nweckwoerter = [\"{configuration.SECOND_ACCOUNT}wort\"]\n{ohr}\n[buehne]\n{buehne}\n", encoding="utf-8")
    if privat is not None:
        (tmp_path / "morph").mkdir(exist_ok=True)
        (tmp_path / configuration.PRIVATE_FILE).write_text(privat, encoding="utf-8")
    return app.read_settings(tmp_path)


def test_stand_api_sonnet_privat(tmp_path):
    w = einstellungen(tmp_path, 'weg = "api"\nmodell = "claude-sonnet-5-5"\nkonto = "privat"', "immer_zuhoeren = true")
    wort = f"{configuration.SECOND_ACCOUNT}wort".capitalize()
    assert app.status_text(w, True) == f"Läuft: API, Sonnet, privates Konto, hört auf {wort}"
    assert app.status_text(w, False).startswith("Aus, beim Start: API, Sonnet")
    assert app.checked_entries(w) == {"Modell": "Sonnet", "Weg": "API (Guthaben)", "Konto": "Privat",
                                       "Zuhören": "Nur auf das Weckwort", "Video": "Videomodus aus", "Aussehen": "Dunkel", "Bildschirm": "Wo die Maus ist",
                                       "Karten": "Immer", "Zahlwörter": "Sperre an (Payment, Checkout ... gesperrt)", "Persistent-Modus": "Aus"}


def test_stand_abo_opus_zweitkonto_immer_video(tmp_path):
    """So steht es da, nachdem Stimme oder Claude umgestellt haben (beide schreiben in einstellungen.toml)."""
    w = einstellungen(tmp_path, f'weg = "abo"\nmodell = "claude-opus-5-5"\nkonto = "{configuration.SECOND_ACCOUNT}"', 'modus = "immer"',
                      "videomodus = true")
    assert app.status_text(w, True) == f"Läuft: Abo, Opus 5.5, {configuration.SECOND_ACCOUNT_NAME}, hört immer zu, Videomodus an"
    aktiv = app.checked_entries(w)
    assert aktiv["Modell"] == "Opus 5.5" and aktiv["Weg"] == "Abo (Claude Code)" and aktiv["Zuhören"].startswith("Immer")
    assert aktiv["Video"].startswith("Videomodus an") and aktiv["Konto"] != "Privat" and aktiv["Konto"] in app.ACCOUNTS


def test_stand_lokal_nur_taste_und_leere_datei(tmp_path):
    w = einstellungen(tmp_path, 'weg = "lokal"\nlokal_modell = "qwen2.5vl:3b"', "immer_zuhoeren = false")
    assert app.status_text(w, True) == "Läuft: lokal, qwen2.5vl:3b, privates Konto, nur mit Sprechtaste"
    assert app.checked_entries(w)["Weg"] == "Lokal (Ollama)" and "Modell" not in app.checked_entries(w)
    (tmp_path / "einstellungen.toml").write_text("kaputt = [", encoding="utf-8")
    leer = app.read_settings(tmp_path)  # das Menü geht trotzdem auf
    assert app.status_text(leer, False).startswith("Aus, beim Start: API, ?") and "nur mit Sprechtaste" in app.status_text(leer, False)  # was dann wirklich gilt: config_repair.py nimmt das Strengere


def test_stand_mit_eigener_ergaenzung(tmp_path):
    w = einstellungen(tmp_path, 'weg = "api"', privat='[buehne]\nvideomodus = true\n')
    assert app.status_text(w, True).endswith("Videomodus an")
    w = einstellungen(tmp_path, 'weg = "api"', privat='[buehne\nkaputt')
    assert app.status_text(w, True).startswith("Läuft: API")


def test_jedes_untermenue_hat_genau_ein_haekchen():
    for werte in ({}, {"gehirn": {"weg": "abo", "modell": "claude-haiku-5-5", "konto": configuration.SECOND_ACCOUNT},
                       "ohr": {"modus": "immer"}, "buehne": {"videomodus": True}}):
        aktiv = app.checked_entries(werte)
        assert set(aktiv) == {"Weg", "Konto", "Zuhören", "Video", "Aussehen", "Bildschirm", "Karten", "Zahlwörter", "Persistent-Modus"} | ({"Modell"} if werte else set())
        for titel, befehle in app.SUBMENUS:
            assert titel not in aktiv or aktiv[titel] in befehle


def test_menue_liest_den_stand_beim_oeffnen():
    """PySide6 fehlt unter Linux: dass das Menü die Zeile und die Häkchen bei jedem Öffnen frisch setzt, steht im Quelltext."""
    quelle = (configuration.ROOT / "morph" / "app" / "app.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("def _refresh_menu"):quelle.index("def _on_tray_click")]
    assert "read_settings()" in teil and "self.status_action.setText(localized_status(values, is_running))" in teil and "action.setChecked(" in teil
    assert "self._apply_language(config.language(values))" in teil  # Sprache aus [ohr] sprache, bei jedem Öffnen frisch
    assert "menu.aboutToShow.connect(self._refresh_menu)" in quelle and "self.status_action.setEnabled(False)" in quelle
    assert "for title, commands in SUBMENUS:" in quelle and "action.setCheckable(True)" in quelle


def test_opus_5_6_steht_mit_seinem_namen_im_menue():
    werte = {"gehirn": {"weg": "abo", "modell": "claude-opus-5-6"}}
    assert app.checked_entries(werte)["Modell"] == "Opus 5.6" and "Opus 5.6" in app.status_text(werte, True)
    assert app.checked_entries({"gehirn": {"weg": "abo", "modell": "claude-opus-5-5"}})["Modell"] == "Opus 5.5"
