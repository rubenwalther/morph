import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from dirigent import app, konfig, weiche  # noqa: E402

KENNT = {"spotify", "chrome"}.__contains__


@pytest.mark.parametrize("zeile,klasse", [
    ("Traceback (most recent call last):", "fehler"), ("Fehler: AttributeError('x')", "fehler"),
    ("  ! Taste 2.6 s gehalten, aber das Mikrofon lieferte nur Stille", "fehler"),
    ("  [fehler, 0 Runden, 2.12 s, Abo] Claude Code meldet einen Fehler", "fehler"), ("  [grenze, 40 Runden] x", "fehler"),
    ("Einstellungen: regeln.toml: fehlt oder leer: x", "fehler"), ("> Öffne YouTube.", "hinweis"),
    ("  · 00:10:01.123 pfoertner: aktion=left_click, art=erlaubt", "hinweis"), ("--- Start: -m dirigent start", "hinweis"),
    ("  [fertig, 3 Runden, 5.6 s, 0.143 USD] 12 mal 12 ergibt 144.", "normal"), ("Mikrofon: Mikrofon (Contoso PRO 7 Wirele", "normal"),
    ("Bereit. Erkennung: large-v3-turbo auf der Grafikkarte.", "normal")])
def test_klasse(zeile, klasse):
    assert app.klasse(zeile) == klasse


@pytest.mark.parametrize("zeile,soll", [
    ("Bereit. Erkennung: small auf dem Prozessor.", "ruht"), ("> Öffne Paint bitte.", "denkt"),
    ("  [fertig, 1 Runden, 1.44 s, 0.105 USD] Ich öffne Programme", "ruht"), ("  [fest] Ab jetzt denke ich mit Sonnet.", "ruht"),
    ("  [gestoppt, 6 Runden, 19.36 s] Sie haben die Maus", "gestoppt"), ("  [fehler, 0 Runden] Ollama läuft nicht", "fehler"),
    ("  · 00:01:02.000 pfoertner: aktion=key, art=fragen, grund=Enter", "karte"),
    ("  · 00:01:05.000 freigabe_antwort: wort=ja, taste=doppeltipp", "denkt"), ("Traceback (most recent call last):", "fehler"),
    ("Mikrofon: Mikrofon (Contoso PRO 7 Wirele", None), ("", None)])
def test_zustand(zeile, soll):
    assert app.zustand(zeile) == soll


@pytest.mark.parametrize("satz,art,teile", [
    *[(s, "modell", ({"Opus 5.6": "opus56", "Opus 5.5": "opus55"}.get(k, k.split()[0].lower()),)) for k, s in app.MODELLE.items()],
    (app.WEGE["API (Guthaben)"], "weg", ("api",)), (app.WEGE["Abo (Claude Code)"], "weg", ("abo",)),
    (app.WEGE["Lokal (Ollama)"], "weg", ("lokal",)),
    (app.KONTEN["Privat"], "konto", ("privat",)), *[(s, "konto", (konfig.ZWEITKONTO,)) for n, s in app.KONTEN.items() if n != "Privat"],
    (app.ZUHOEREN["Immer (jeder Satz ist ein Auftrag)"], "ohr", ("immer",)), (app.ZUHOEREN["Nur auf das Weckwort"], "ohr", ("morph",)),
    (app.NOTSTOPP, "stopp", ())])
def test_menuesaetze_sind_feste_befehle(satz, art, teile):
    """Jeder Menüeintrag geht als Zeile an den Dirigenten; die Weiche muss ihn ohne Claude erkennen (gratis, sofort)."""
    b = weiche.verstehe(satz, KENNT)
    assert (b.art, b.teile) == (art, teile)


def test_kindprozess():
    assert app.kind_befehl(False, "py") == ["py", "-m", "dirigent", "start"]
    assert app.kind_befehl(True, "py")[-1] == "--debug"
    env = app.kind_umgebung({"PATH": "x", "PYTHONUTF8": "0"})
    assert env == {"PATH": "x", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"}


def test_bericht_befehl():
    assert app.bericht_befehl("py") == ["py", "-m", "dirigent", "bericht", "3"]
    assert len(app.KONTEN) == 2




def test_finde_uv_rueckfall(monkeypatch):
    monkeypatch.setattr(app.shutil, "which", lambda name: None)
    assert app.finde_uv("uvw").replace("\\", "/").endswith(".local/bin/uvw" + (".exe" if sys.platform == "win32" else ""))
    monkeypatch.setattr(app.shutil, "which", lambda name: "/x/uvw")
    assert app.finde_uv("uvw") == "/x/uvw"


def test_verknuepfung():
    ziel, argumente = app.verknuepfung_ziel(r"C:\Users\nutzer\.local\bin\uvw.exe", Path(r"C:\Users\nutzer\dirigent"))
    assert ziel.endswith("uvw.exe") and argumente == r'run --project "C:\Users\nutzer\dirigent" python -m dirigent.app'
    s = app.ps_verknuepfung("Desktop", ziel, argumente, r"C:\Users\O'Brien\mein-projekt", r"C:\x\dirigent.ico")
    assert "GetFolderPath('Desktop')" in s and "'Morph.lnk'" in s and "$s.Save()" in s
    assert r"'C:\Users\O''Brien\mein-projekt'" in s  # Apostroph im Pfad sauber verdoppelt
    assert r"$s.IconLocation = 'C:\x\dirigent.ico,0'" in s
    assert s.count("'") % 2 == 0
    with pytest.raises(ValueError):
        app.ps_verknuepfung("Windows", ziel, argumente, "a", "b")
    weg = app.ps_autostart_weg()
    assert "GetFolderPath('Startup')" in weg and "'Morph.lnk'" in weg and "Remove-Item -LiteralPath $p" in weg


def test_ps_text():
    assert app.ps_text("a'b") == "'a''b'" and app.ps_text("") == "''"


def test_app_einstellungen(tmp_path):
    d = tmp_path / "app.json"
    assert app.app_einstellungen(d) == {}
    app.app_merken(d, debug=True)
    app.app_merken(d, anderes=1)
    assert app.app_einstellungen(d) == {"debug": True, "anderes": 1}
    d.write_text("[kaputt", encoding="utf-8")
    assert app.app_einstellungen(d) == {}


    d.write_text('{"debug": true, "fenster_laedt": "laedt"}', encoding="utf-8")
    app.app_merken(d, fenster_laedt=None)
    assert app.app_einstellungen(d) == {"debug": True}


def test_eine_neue_fassung_des_fensters_faellt_auf(tmp_path, monkeypatch):
    """Die laufende App behält ihr Python, die Seite kommt bei jedem Laden neu von der Platte. Früher zählte nur app.py: Änderte eine Fassung nur das Fenster, redete neue Seite mit
    alter App, und niemand sagte "einmal Beenden und neu öffnen"."""
    ordner = tmp_path / "dirigent"
    shutil.copytree(Path(app.__file__).parent, ordner, ignore=shutil.ignore_patterns("__pycache__", "handbuch"))
    monkeypatch.setattr(app, "__file__", str(ordner / "app.py"))
    vorher = app.fassung()
    (ordner / "web" / "app" / "__pycache__").mkdir()
    assert vorher and app.fassung() == vorher
    for n in (*app.IM_SPEICHER, "web/app/app.js"):
        inhalt = (ordner / n).read_bytes()
        (ordner / n).write_bytes(inhalt + b"\n")
        assert app.fassung() not in ("", vorher), n
        (ordner / n).write_bytes(inhalt)
    for n in ("texte.py", "texte_du.py", "weiche.py"):  # die ändern sich mit fast jeder Fassung, und die App läuft damit weiter
        (ordner / n).write_bytes((ordner / n).read_bytes() + b"\n")
    assert app.fassung() == vorher


def test_die_app_kennt_alles_was_sie_beim_start_laedt():
    r = subprocess.run([sys.executable, "-c", "import sys, dirigent.app; print(*(n.split('.')[1] + '.py' for n in sys.modules if n.startswith('dirigent.')))"], capture_output=True, text=True, cwd=str(app.konfigmodul.WURZEL))
    assert set(r.stdout.split()) == {*app.IM_SPEICHER, "texte.py", "texte_du.py"}


def test_farben_vollstaendig():
    for z in ("ruht", "denkt", "karte", "fehler", "gestoppt", "aus", "hoert"):
        assert app.FARBEN[z].startswith("#")


@pytest.mark.skipif(not __import__("importlib").util.find_spec("PySide6"), reason="PySide6 fehlt (unter Linux normal)")
def test_symbol_wird_gemalt():
    from PySide6.QtGui import QGuiApplication
    QGuiApplication.instance() or QGuiApplication(["x", "-platform", "offscreen"])
    for g in (16, 32, 256):
        bild = app.male_symbol(g, app.FARBEN["ruht"])
        assert bild.width() == g and bild.pixelColor(g // 2, g // 2).alpha() > 0 and bild.pixelColor(0, 0).alpha() == 0


def test_karte_und_fest_aus_der_ausgabe():
    from dirigent.app import zustand
    assert zustand("  ? Karte: Mail senden") == "karte"
    assert zustand("  [fest] Ab jetzt denke ich mit Sonnet.") == "ruht"


def test_sync_behaelt_alle_extras():
    assert app.sync_befehl("uv", ["gpu", "gemini"]) == ["uv", "sync", "--extra", "gpu", "--extra", "gemini"]
    assert app.sync_befehl("uv", []) == ["uv", "sync"]
    assert app.sync_befehl("uv", ["gemini"]) == ["uv", "sync", "--extra", "gemini"]
    assert isinstance(app.installierte_extras(), list)


# -- Stand im Menü (oberste Zeile, Häkchen in den Untermenüs) --------------------------------------------------------------
def einstellungen(tmp_path, gehirn="", ohr="", buehne="", privat=None):
    (tmp_path / "einstellungen.toml").write_text(
        f"[gehirn]\n{gehirn}\n[ohr]\nweckwoerter = [\"{konfig.ZWEITKONTO}wort\"]\n{ohr}\n[buehne]\n{buehne}\n", encoding="utf-8")
    if privat is not None:
        (tmp_path / "dirigent").mkdir(exist_ok=True)
        (tmp_path / konfig.PRIVAT).write_text(privat, encoding="utf-8")
    return app.stand_lesen(tmp_path)


def test_stand_api_sonnet_privat(tmp_path):
    w = einstellungen(tmp_path, 'weg = "api"\nmodell = "claude-sonnet-5-5"\nkonto = "privat"', "immer_zuhoeren = true")
    wort = f"{konfig.ZWEITKONTO}wort".capitalize()
    assert app.stand_text(w, True) == f"Läuft: API, Sonnet, privates Konto, hört auf {wort}"
    assert app.stand_text(w, False).startswith("Aus, beim Start: API, Sonnet")
    assert app.aktive_eintraege(w) == {"Modell": "Sonnet", "Weg": "API (Guthaben)", "Konto": "Privat",
                                       "Zuhören": "Nur auf das Weckwort", "Video": "Videomodus aus", "Aussehen": "Dunkel", "Bildschirm": "Wo die Maus ist",
                                       "Karten": "Immer", "Zahlwörter": "Sperre an (Payment, Checkout ... gesperrt)", "Persistent-Modus": "Aus"}


def test_stand_abo_opus_zweitkonto_immer_video(tmp_path):
    """So steht es da, nachdem Stimme oder Claude umgestellt haben (beide schreiben in einstellungen.toml)."""
    w = einstellungen(tmp_path, f'weg = "abo"\nmodell = "claude-opus-5-5"\nkonto = "{konfig.ZWEITKONTO}"', 'modus = "immer"',
                      "videomodus = true")
    assert app.stand_text(w, True) == f"Läuft: Abo, Opus 5.5, {konfig.ZWEITKONTO_NAME}, hört immer zu, Videomodus an"
    aktiv = app.aktive_eintraege(w)
    assert aktiv["Modell"] == "Opus 5.5" and aktiv["Weg"] == "Abo (Claude Code)" and aktiv["Zuhören"].startswith("Immer")
    assert aktiv["Video"].startswith("Videomodus an") and aktiv["Konto"] != "Privat" and aktiv["Konto"] in app.KONTEN


def test_stand_lokal_nur_taste_und_leere_datei(tmp_path):
    w = einstellungen(tmp_path, 'weg = "lokal"\nlokal_modell = "qwen2.5vl:3b"', "immer_zuhoeren = false")
    assert app.stand_text(w, True) == "Läuft: lokal, qwen2.5vl:3b, privates Konto, nur mit Sprechtaste"
    assert app.aktive_eintraege(w)["Weg"] == "Lokal (Ollama)" and "Modell" not in app.aktive_eintraege(w)
    (tmp_path / "einstellungen.toml").write_text("kaputt = [", encoding="utf-8")
    leer = app.stand_lesen(tmp_path)  # das Menü geht trotzdem auf
    assert leer == {} and app.stand_text(leer, False).startswith("Aus, beim Start: API, ?")


def test_stand_mit_eigener_ergaenzung(tmp_path):
    w = einstellungen(tmp_path, 'weg = "api"', privat='[buehne]\nvideomodus = true\n')
    assert app.stand_text(w, True).endswith("Videomodus an")
    w = einstellungen(tmp_path, 'weg = "api"', privat='[buehne\nkaputt')
    assert app.stand_text(w, True).startswith("Läuft: API")


def test_jedes_untermenue_hat_genau_ein_haekchen():
    for werte in ({}, {"gehirn": {"weg": "abo", "modell": "claude-haiku-5-5", "konto": konfig.ZWEITKONTO},
                       "ohr": {"modus": "immer"}, "buehne": {"videomodus": True}}):
        aktiv = app.aktive_eintraege(werte)
        assert set(aktiv) == {"Weg", "Konto", "Zuhören", "Video", "Aussehen", "Bildschirm", "Karten", "Zahlwörter", "Persistent-Modus"} | ({"Modell"} if werte else set())
        for titel, befehle in app.UNTERMENUES:
            assert titel not in aktiv or aktiv[titel] in befehle


def test_menue_liest_den_stand_beim_oeffnen():
    """PySide6 fehlt unter Linux: dass das Menü die Zeile und die Häkchen bei jedem Öffnen frisch setzt, steht im Quelltext."""
    quelle = (konfig.WURZEL / "dirigent" / "app.py").read_text(encoding="utf-8")
    teil = quelle[quelle.index("def _menue_auffrischen"):quelle.index("def _geklickt")]
    assert "stand_lesen()" in teil and "self.a_stand.setText(stand_anzeige(werte, laeuft))" in teil and "a.setChecked(" in teil
    assert "self._beschriften(konfigmodul.sprache(werte))" in teil  # Sprache aus [ohr] sprache, bei jedem Öffnen frisch
    assert "m.aboutToShow.connect(self._menue_auffrischen)" in quelle and "self.a_stand.setEnabled(False)" in quelle
    assert "for titel, befehle in UNTERMENUES:" in quelle and "a.setCheckable(True)" in quelle


def test_opus_5_6_steht_mit_seinem_namen_im_menue():
    werte = {"gehirn": {"weg": "abo", "modell": "claude-opus-5-6"}}
    assert app.aktive_eintraege(werte)["Modell"] == "Opus 5.6" and "Opus 5.6" in app.stand_text(werte, True)
    assert app.aktive_eintraege({"gehirn": {"weg": "abo", "modell": "claude-opus-5-5"}})["Modell"] == "Opus 5.5"
