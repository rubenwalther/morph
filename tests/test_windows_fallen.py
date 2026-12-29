"""Was erst unter Windows oder im Zusammenspiel mit der App auffällt: ein Menü ohne Vordergrund, zwei Fäden in einer Zeile, ein Start ohne Mikrofon, eine gesperrte einstellungen.toml."""
import subprocess
import sys
import threading
import tomllib
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from morph.app import app, installation, app_link
from morph.common import settings_catalog, configuration
from morph.audio import hearing as ohrmodul, voices
from morph.language.understanding import understand
from test_alltag import bau  # noqa: F401
from test_bedienung import warte
from test_kennenlernen import Leitung, haupt, los, schritt  # noqa: F401
from program_parts import replace_in_main  # noqa: E402
from morph.audio import audio_inputs  # noqa: E402
from morph.core import console  # noqa: E402


# -- Das Menü der App an der Figur ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("fehler", [False, True])
def test_das_menue_holt_sich_zuerst_den_vordergrund(fehler):
    """Der Klick an der Figur gehört dem Fang der Bühne, die App bleibt im Hintergrund. Ein Menü von dort erfährt nichts von einem Klick daneben und bekommt kein Escape."""
    ablauf = []

    def nach_vorn(hwnd):
        ablauf.append(("vorn", hwnd))
        if fehler:
            raise OSError("Windows hat die Eingabe nicht angenommen")
        return True
    app.popup_at_cursor(N(winId=lambda: 55, popup=lambda ort: ablauf.append(("auf", ort))), (3, 4), nach_vorn)
    assert ablauf == [("vorn", 55), ("auf", (3, 4))]  # auch dann geht es auf


# -- Die Leitung zur App ----------------------------------------------------------------------------------------------------------------------------------------
KIND = """
import sys, threading
sys.path.insert(0, sys.argv[1])
from morph.app import app_link
if sys.argv[2] == "ganz":
    app_link.write_whole_lines()
faeden = [threading.Thread(target=lambda: [app_link.send("kennenlernen", {"nr": i, "text": "ü" * 200}) for i in range(600)]),
          *[threading.Thread(target=lambda: [print(f"  · 12:00:00.000 ereignis: nr={i}", flush=True) for i in range(900)]) for _ in range(2)]]
[f.start() for f in faeden]; [f.join() for f in faeden]
app_link.flush(30)
"""


def test_keine_nachricht_an_die_app_vermischt_sich_mit_dem_protokoll():
    """Ungepuffert (app.child_environment) schreibt print Text und Zeilenende einzeln. Kommt ein anderer Faden dazwischen, versteht die App die Nachricht nicht, und das Fenster zum
    ersten Start bleibt stehen oder geht nie mehr zu."""
    def heil(wie):
        r = subprocess.run([sys.executable, "-c", KIND, str(configuration.ROOT), wie], env=app.child_environment() | {app_link.TOKEN_VARIABLE: "1"}, capture_output=True, text=True, encoding="utf-8", timeout=60)
        zeilen = r.stdout.split("\n")
        assert r.returncode == 0, r.stderr[-500:]
        return sum(app_link.parse_message(z) is not None for z in zeilen), len(zeilen) - 1
    assert heil("ganz") == (600, 2400)
    assert "    app_link.write_whole_lines()\n    set_language_early()" in Path(haupt.__file__).read_text(encoding="utf-8")  # gilt für jedes print, von Anfang an


def test_auch_eine_lange_nachricht_kommt_ganz_an():
    """Ab rund 8 KB schreibt print Text und Zeilenende trotzdem einzeln. So lang wird "zuletzt" mit dreissig Aufträgen, die nicht gingen."""
    kind = """
import sys, threading
from morph.app import app_link
from morph.__main__ import say
app_link.write_whole_lines()
lang = [{"nr": i, "text": "x" * 120, "wie": "fehler", "mehr": "y" * 160, "wann": "12:00", "tag": "heute"} for i in range(30)]
def viele():
    for i in range(300):
        app_link.send("stand", {"nr": i, "eintraege": lang})
faeden = [threading.Thread(target=viele), threading.Thread(target=lambda: [say("  · tut etwas") for _ in range(3000)])]
[f.start() for f in faeden]; [f.join() for f in faeden]
app_link.flush(30)
"""
    r = subprocess.run([sys.executable, "-c", kind], cwd=str(configuration.ROOT), env=app.child_environment() | {app_link.TOKEN_VARIABLE: "1"}, capture_output=True, text=True, encoding="utf-8", timeout=60)
    zeilen = r.stdout.splitlines()
    assert [n[1]["nr"] for z in zeilen if (n := app_link.parse_message(z))] == list(range(300)) and zeilen.count("  · tut etwas") == 3000, r.stderr[-500:]


@pytest.mark.skipif(sys.platform == "win32", reason="stellt die Grösse der Leitung wie unter Linux")
def test_der_notstopp_wartet_nicht_auf_eine_app_die_nicht_liest():
    """Seit 0.9.1 meldet die Tastenschleife (Notstopp, Esc, Sprechtaste) selbst, was er gerade tut. Friert Windows die App ein, ist die Leitung nach 4096 Bytes voll, und die Schleife stand."""
    import fcntl
    import os
    kind = """
import sys, time
from types import SimpleNamespace as N
from morph.app import app_link
from morph.app.app_feed import AppFeed
app_link.write_whole_lines()
a, n = AppFeed(N(log=N(write=lambda *x, **k: None))), 0
a.status = lambda: {"zustand": "denkt", "tut": "Räum meinen Downloads-Ordner auf", "schritt": f"Schritt {n}: Ich sehe nach, welche Dateien es gibt"}
vorher, laengste, ende = time.monotonic(), 0.0, time.monotonic() + 3
while time.monotonic() < ende:
    time.sleep(0.02)
    n += 1
    a.check()
    laengste, vorher = max(laengste, time.monotonic() - vorher), time.monotonic()
wartet = len(app_link._queue)
app_link.flush(5)
print(f"{laengste:.2f} {wartet} {n}", file=sys.stderr, flush=True)
"""
    lesen, schreiben = os.pipe()
    fcntl.fcntl(schreiben, 1031, 4096)  # F_SETPIPE_SZ: so wenig wie unter Windows
    p = subprocess.Popen([sys.executable, "-c", kind], cwd=str(configuration.ROOT), stdout=schreiben, stderr=subprocess.PIPE, text=True, encoding="utf-8", env=app.child_environment() | {app_link.TOKEN_VARIABLE: "1"})
    os.close(schreiben)
    threading.Event().wait(2.5)  # so lange liest niemand
    alles = b""
    while stueck := os.read(lesen, 65536):
        alles += stueck
    laengste, wartet, n = p.communicate()[1].split()[-3:]
    os.close(lesen)
    assert float(laengste) < 0.5, f"Die Schleife mit dem Notstopp stand {laengste} s"
    zeilen = alles.decode("utf-8").splitlines()
    assert int(wartet) <= 1 and all(app_link.parse_message(z) for z in zeilen) and f"Schritt {n}:" in zeilen[-1]  # von der Lage zählt nur die neuste, und die kommt an


def test_ist_die_app_weg_geht_das_melden_weiter(monkeypatch):
    class Zu:
        def write(self, t): raise BrokenPipeError
        def flush(self): pass
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", Zu())
        app_link.send("meldung", {"text": "x"})
        assert app_link.flush()
        m.setattr(sys, "stdout", None)  # pythonw
        console.say("x")
    gesehen = []
    monkeypatch.setattr(app_link, "write_line", gesehen.append)
    app_link.send("meldung", {"text": "y"})
    assert app_link.flush() and gesehen == ['[app] meldung {"text":"y"}']


def test_ohne_mikrofon_nimmt_er_trotzdem_an_was_aus_der_app_kommt(los, monkeypatch, tmp_path):  # noqa: F811
    """Schon eingerichtet, aber kein Headset angesteckt: Er wartet darauf. Einrichten, Eintippen, Prüf dich und Anhalten im Menü der App blieben so lange liegen, ohne ein Wort."""
    (tmp_path / "kennenlernen.json").write_text('{"fertig": "2026-12-23"}', encoding="utf-8")
    d, rein, schluss = los(starten=False), Leitung(), threading.Event()

    def start(self):
        raise OSError("Invalid device")

    def da():
        if schluss.is_set():
            raise SystemExit  # der Faden endet mit dem Test
        return (), ""
    for wo, was, neu in ((haupt.sys, "stdin", rein), (audio_inputs, "connected_inputs", da), (audio_inputs, "LOOK_EVERY_S", 0.02), (audio_inputs, "read_anew", lambda: None),
                         (ohrmodul, "load_recogniser", lambda *a, **kw: (None, "small auf dem Prozessor")), (ohrmodul.Ear, "start", start), (voices, "after_start", lambda d: None)):
        monkeypatch.setattr(wo, was, neu)
    replace_in_main(monkeypatch, "say", lambda t: None)
    d.ear, d.report_screen, d.watch_keys = None, lambda: None, lambda: None
    d._chat = N(start_service=lambda: None, stop=lambda: None, takes=lambda *a: False, needs_cards=lambda: False, task_from_chat=False)
    d.can_think_ahead = lambda: False
    def lauf():
        with pytest.raises(SystemExit):
            d.run()
    faden = threading.Thread(target=lauf, daemon=True)
    faden.start()
    rein.schick("neu")  # "Einrichten ..."
    kam = warte(lambda: schritt(d) == "hallo", 3)
    schluss.set()
    faden.join(3)
    assert kam and not faden.is_alive()


# -- einstellungen.toml ist ganz gesperrt ------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def gesperrt(monkeypatch):
    """Ein anderes Programm hält die Datei fest, auch gegen das Schreiben: Weder ersetzen noch überschreiben geht. Gibt ihren Ort, sobald los() sie angelegt hat."""
    def sperre():
        echt = Path.write_text

        def nein(*a): raise PermissionError(13, "Permission denied")
        monkeypatch.setattr(configuration.os, "replace", nein)
        monkeypatch.setattr(Path, "write_text", lambda self, *a, **kw: nein() if self.name == "einstellungen.toml" else echt(self, *a, **kw))
        return configuration.ROOT / "einstellungen.toml"
    return sperre


def test_ein_neuer_name_gilt_ganz_oder_gar_nicht(los, gesperrt, capsys):  # noqa: F811
    """Er nannte sich Nova, hörte aber nur auf Morph, und zu hören war nichts."""
    d, datei = los(starten=False), gesperrt()
    vorher = datei.read_bytes()
    d.run_fixed(understand("Nenn dich Nova"))
    assert d.wake_name() == "Nova" and d.config["ohr"]["weckwoerter"][0] == "nova" and "Nova" in d.voice.said[-1]
    assert datei.read_bytes() == vorher and not list(datei.parent.glob("*.neu"))
    assert "einstellungen.toml ist gesperrt" in capsys.readouterr().out  # im Protokollfenster, rot


def test_die_oberflaeche_bekommt_eine_antwort(los, gesperrt, monkeypatch, capsys):  # noqa: F811
    d = los(starten=False)
    gesperrt()
    monkeypatch.setenv(app_link.TOKEN_VARIABLE, "1")
    e = next(e for e in settings_catalog.SETTINGS if e.id == "buehne.zeiger")
    alt = (d.config.values.get(e.table) or {}).get(e.key)
    app_link.take(d, app_link.format_message("setze", {"id": e.id, "wert": not alt}))
    assert app_link.flush()
    zeilen = [n for z in capsys.readouterr().out.splitlines() if (n := app_link.parse_message(z))]
    assert [a for a, _ in zeilen] == ["gesetzt", "stand"] and "liess sich nicht schreiben" in zeilen[0][1]["fehler"]
    assert (d.config.values.get(e.table) or {}).get(e.key) == alt  # und die Liste zeigt keinen Wert, der nicht gilt


def test_beim_einrichten_sagt_er_nie_fertig_wenn_es_nicht_in_der_datei_steht(los, gesperrt):  # noqa: F811
    los(starten=False)
    datei = gesperrt()
    vorher = tomllib.loads(datei.read_text(encoding="utf-8"))["gehirn"]["weg"]
    with pytest.raises(OSError):
        installation.save_way("lokal" if vorher != "lokal" else "abo")
