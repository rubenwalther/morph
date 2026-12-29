"""Von v8 auf 0.9.0 und zurück: Die Dateien des Nutzers bleiben und lassen sich weiter ändern, ein Abbruch beim Holen lässt die alte Fassung stehen, und beim Start fällt
nur aus, was wirklich fehlt."""
import errno
import io
import re
import subprocess
import sys
import tomllib
import urllib.parse
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph import __main__ as haupt  # noqa: E402
from morph.core import console, exit_codes  # noqa: E402
from program_parts import replace_in_main  # noqa: E402
from morph.app import app  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.brain import effort  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from test_beenden import dirigent  # noqa: E402

NEU_IN_V9 = {"gehirn": ("vorausdenken", "mitzeichnen"), "ohr": ("zweisprachig",), "mund": ("stimme_de", "stimme_en", "tempo"),
             "freigabe": ("ja_ohne_taste",), "buehne": ("aussehen", "zeiger")}


@pytest.fixture
def v8(tmp_path):
    """Die einstellungen.toml, wie sie seit v8 am PC liegt: ohne die Einträge von 0.9.0, dazu ein paar geänderte Werte."""
    text = (configuration.ROOT / "einstellungen.toml").read_text(encoding="utf-8")
    for schluessel in sum(NEU_IN_V9.values(), ()):
        text = re.sub(rf"(?m)^{schluessel} = .*\n(?:[ ]{{20,}}#.*\n)*", "", text)
    for alt, neu in (('weg = "api"', 'weg = "abo"'), ('modell = "claude-sonnet-5-5"', 'modell = "claude-opus-5-5"'), ('gruendlichkeit = "low"', 'gruendlichkeit = "high"')):
        assert alt in text
        text = text.replace(alt, neu, 1)
    (tmp_path / "einstellungen.toml").write_text(text, encoding="utf-8")
    (tmp_path / "regeln.toml").write_text((configuration.ROOT / "regeln.toml").read_text(encoding="utf-8"), encoding="utf-8")
    roh = tomllib.loads(text)
    assert not any(s in roh.get(t, {}) for t, namen in NEU_IN_V9.items() for s in namen)
    return tmp_path


# -- Einstellungen von v8 -------------------------------------------------------------------------------------------------------------
def test_fehlende_eintraege_heissen_vorgabe(v8):
    k = configuration.read(v8)
    assert (k["gehirn"]["weg"], k["gehirn"]["modell"], k["gehirn"]["gruendlichkeit"]) == ("abo", "claude-opus-5-5", "high")
    assert configuration.appearance(k) == "dunkel" and configuration.yes_without_key(k) is False and effort.rank(k["gehirn"]["gruendlichkeit"]) == 2


def test_neue_eintraege_entstehen_in_der_alten_datei(v8):
    datei, vorher = v8 / "einstellungen.toml", (v8 / "einstellungen.toml").read_text(encoding="utf-8")
    for teil, namen in NEU_IN_V9.items():
        for s in namen:
            assert configuration.save_value(datei, teil, s, True if s == "zeiger" else "neu")
    assert configuration.save_value(datei, "gibt_es_noch_nicht", "an", False)
    roh = tomllib.loads(datei.read_text(encoding="utf-8"))
    assert all(roh[t][s] in (True, "neu") for t, namen in NEU_IN_V9.items() for s in namen) and roh["gibt_es_noch_nicht"] == {"an": False}
    assert set(vorher.splitlines()) <= set(datei.read_text(encoding="utf-8").splitlines())  # nichts von ihm ging verloren, auch kein Kommentar
    configuration.read(v8)


@pytest.mark.parametrize("zeile", ['tempo = 1.2', 'tempo="1.2"', 'tempo   = "1.2"   # so gefällt es mir', "tempo = '1.2'", '  tempo = "1.2"', "tempo = 1"])
@pytest.mark.parametrize("kopf", ["[mund]", "[mund]   # die Stimme", "[ mund ]", "  [mund]"])
def test_von_hand_geschriebenes_wird_geaendert_statt_verdoppelt(tmp_path, kopf, zeile):
    """Eine zweite Zeile mit demselben Namen macht die ganze Datei unlesbar: Dann startete er beim nächsten Mal nicht mehr."""
    datei = tmp_path / "e.toml"
    datei.write_text(f'[ohr]\ntempo = "bleibt"\n{kopf}\nan = true\n{zeile}\n[augen]\nbildschirm = 1\n', encoding="utf-8")
    assert configuration.save_value(datei, "mund", "tempo", "0.9") and configuration.save_value(datei, "augen", "bildschirm", "links")
    text = datei.read_text(encoding="utf-8")
    assert tomllib.loads(text) == {"ohr": {"tempo": "bleibt"}, "mund": {"an": True, "tempo": "0.9"}, "augen": {"bildschirm": "links"}}
    assert "# so gefällt es mir" in text or "#" not in zeile


def test_auch_das_mikrofon(tmp_path):
    from morph.audio.hearing import remember_microphone
    datei = tmp_path / "e.toml"
    datei.write_text("[ohr]\nmikrofon='Realtek'\n", encoding="utf-8")
    assert remember_microphone(datei, "Webcam") and tomllib.loads(datei.read_text(encoding="utf-8"))["ohr"]["mikrofon"] == "Webcam"


def test_was_er_nicht_sicher_aendern_kann_laesst_er_stehen(tmp_path):
    datei = tmp_path / "e.toml"
    text = '[mund]\ntempo = ["1", "2"]\n'
    datei.write_text(text, encoding="utf-8")
    assert configuration.save_value(datei, "mund", "tempo", "0.9") is False and datei.read_text(encoding="utf-8") == text
    datei.write_text("[mund]\nan = \n", encoding="utf-8")  # eine andere Zeile ist kaputt: Sie bleibt, wie sie ist, und umstellen geht trotzdem (config_repair.py)
    assert configuration.save_value(datei, "mund", "tempo", "0.9") and datei.read_text(encoding="utf-8") == '[mund]\ntempo = "0.9"\nan = \n'


def test_volle_platte_kostet_nie_die_einstellungen(v8, monkeypatch):
    """Gleich beim ersten Start von 0.9.0 schreibt er in die Datei (Denkstufe, Opus). Ist die Platte voll, darf sie danach nicht leer sein."""
    datei = v8 / "einstellungen.toml"
    vorher, echt = datei.read_text(encoding="utf-8"), Path.write_text

    def voll(self, text, *a, **kw):
        echt(self, text[:40], *a, **kw)
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(Path, "write_text", voll)
    with pytest.raises(OSError):
        configuration.save_value(datei, "gehirn", "gruendlichkeit", "low")
    assert datei.read_text(encoding="utf-8") == vorher and [p.name for p in v8.glob("einstellungen*")] == ["einstellungen.toml"]


def test_haelt_ein_programm_die_datei_offen_schreibt_er_wie_frueher(v8, monkeypatch):
    def gesperrt(*a): raise PermissionError("in use")
    monkeypatch.setattr(configuration.os, "replace", gesperrt)
    assert configuration.save_value(v8 / "einstellungen.toml", "gehirn", "gruendlichkeit", "low")
    assert configuration.read(v8)["gehirn"]["gruendlichkeit"] == "low" and not list(v8.glob("*.neu"))


# -- Start: Was ausfällt, hält den Rest nicht auf ---------------------------------------------------------------------------------------
def test_ohne_protokolldatei_laeuft_alles_weiter(tmp_path):
    """Platte voll oder Datei gesperrt. Auch der Faden mit dem Notstopp schreibt ins Protokoll und stürbe sonst daran."""
    p = EventLog(tmp_path)  # ein Ordner: Das Öffnen scheitert
    p.write("notstopp")
    assert [z["ereignis"] for z in p.lines] == ["notstopp"]


def test_ein_teil_der_ausfaellt_steht_im_protokoll():
    d = dirigent()

    def kaputt(): raise RuntimeError("Störung")
    assert d._try_step("bildschirm", kaputt, "?") == "?" and d._try_step("anderes", lambda: 7) == 7
    d._video_hint, gesagt = kaputt, []
    d._say_old_level, d._say_old_app = lambda: gesagt.append("stufe"), lambda: gesagt.append("app")
    d._after_ready()
    assert gesagt == ["stufe", "app"] and [z["teil"] for z in d.log.lines if z["ereignis"] == "fehler_start"] == ["bildschirm", "video"]


def start(monkeypatch, tmp_path, los, schon=False):
    """haupt(["start"]) bis zum Dirigenten; gibt (Rückgabewert, was er sagte)."""
    from morph.desktop import windows as w
    gesagt = []

    class Ende(Exception): pass

    def aus(code): raise Ende(code)
    replace_in_main(monkeypatch, "say", gesagt.append)
    monkeypatch.setattr(haupt, "runs_as_admin", lambda: False)
    monkeypatch.setattr(haupt, "setup_before_start", lambda k: 0)
    monkeypatch.setattr(haupt, "trace_crashes", lambda ordner: None)
    replace_in_main(monkeypatch, "Morph", lambda *a: N(run=los))
    monkeypatch.setattr(configuration, "data_folder", lambda: tmp_path)
    monkeypatch.setattr(w, "use_real_pixels", lambda: None)
    monkeypatch.setattr(w, "already_running", lambda: schon)
    monkeypatch.setattr("os._exit", aus)
    try:
        return haupt.main(["start"]), gesagt
    except Ende as e:
        return e.args[0], gesagt


def test_volle_platte_beim_start_sagt_es_und_ist_kein_absturz(monkeypatch, tmp_path):
    def voll(): raise OSError(errno.ENOSPC, "No space left on device")
    code, gesagt = start(monkeypatch, tmp_path, voll)
    assert code == exit_codes.EXIT_REASON and app.line_kind(gesagt[-1]) == "fehler" and app.next_step(code, False, 0) == "aus"

    def anderes(): raise OSError(errno.EIO, "etwas anderes")
    with pytest.raises(OSError, match="etwas anderes"):
        start(monkeypatch, tmp_path, anderes)


@pytest.mark.parametrize("da,fehler,erwartet", [(False, ConnectionError("huggingface.co"), SystemExit), (True, RuntimeError("anderes"), RuntimeError), (False, OSError(errno.ENOSPC, "voll"), OSError)])
def test_erster_start_ohne_internet_sagt_was_fehlt(monkeypatch, da, fehler, erwartet):
    from morph.audio import hearing
    d, gesagt = dirigent(), []
    d.typed_only, d.report_screen, d.watch_keys, d.read_console = False, lambda: None, lambda: None, lambda: None

    def laden(*a, **kw): raise fehler
    replace_in_main(monkeypatch, "say", gesagt.append)
    monkeypatch.setattr(hearing, "load_recogniser", laden)
    monkeypatch.setattr(hearing, "model_is_here", lambda modell: da)
    with pytest.raises(erwartet) as e:
        d.run()
    if erwartet is SystemExit:
        assert e.value.code == exit_codes.EXIT_REASON and "Internet" in gesagt[-1] and app.line_kind(gesagt[-1]) == "fehler" and d.stage.zu and d.reihe == ["claude"]


def test_nie_zwei_zugleich(monkeypatch, tmp_path):
    """Einer aus der App, einer aus der PowerShell: Beide hörten jeden Satz und klickten."""
    code, gesagt = start(monkeypatch, tmp_path, lambda: pytest.fail("zwei zugleich"), schon=True)
    assert code == exit_codes.EXIT_REASON and app.line_kind(gesagt[-1]) == "fehler"
    assert start(monkeypatch, tmp_path, lambda: None)[0] == 0


def test_der_zweite_erkennt_den_ersten_und_im_zweifel_startet_er(monkeypatch):
    from morph.desktop import windows as w
    andere, eigene, fehler = [], [], []  # wer den Mutex offen hat: der andere Prozess und dieser hier

    def anlegen(sicherheit, gehoert, name):
        fehler[:] = [183 if andere or eigene else 0]
        eigene.append(name)
        return 77

    def geduld(s): andere[:] = andere[1:]  # nach und nach ist der andere weg
    monkeypatch.setattr(w, "kernel32", N(CreateMutexW=anlegen, CloseHandle=lambda g: eigene.pop()), raising=False)
    monkeypatch.setattr(w.ctypes, "set_last_error", lambda n: None, raising=False)
    monkeypatch.setattr(w.ctypes, "get_last_error", lambda: fehler[0], raising=False)
    monkeypatch.setattr(w.time, "sleep", geduld)
    assert w.already_running() is False and len(eigene) == 1  # und der bleibt offen
    eigene.clear()
    andere[:] = ["er"]
    assert w.already_running(0) is True and not eigene
    andere[:] = ["er"] * 3
    assert w.already_running() is False and len(eigene) == 1  # er beendete sich gerade: "Neu starten" in der App
    monkeypatch.setattr(w, "kernel32", N(), raising=False)
    assert w.already_running() is False


def test_die_buehne_passt_in_eine_seite():
    """Qt lädt mit setHtml höchstens 2 MB, in Prozentschreibweise gezählt; darüber bliebe die Figur ohne Fehlermeldung weg."""
    assert len(urllib.parse.quote(stage.page().encode(), safe="-._~")) < 1_800_000


# -- App und Programm ------------------------------------------------------------------------------------------------------------------
def test_die_app_ist_noch_die_alte(monkeypatch):
    """Eine neue Fassung startet nur das Programm neu. Der App von v8 fehlen Menüpunkte, und "Starte dich neu" (Code 14) hält sie für einen Absturz."""
    d = dirigent()
    d.reply = d.auftraege.append
    monkeypatch.delenv("DIRIGENT_APP_PID", raising=False)
    monkeypatch.delenv("DIRIGENT_APP_FASSUNG", raising=False)
    d._say_old_app()
    assert d.auftraege == []  # in PowerShell gestartet: Es gibt keine App
    monkeypatch.setenv("DIRIGENT_APP_PID", "4242")
    d._say_old_app()  # v8 nennt keine Fassung
    assert len(d.auftraege) == 1 and "alte Fassung" in d.auftraege[0]
    monkeypatch.setenv("DIRIGENT_APP_FASSUNG", app.installed_version())
    d._say_old_app()
    assert len(d.auftraege) == 1 and app.installed_version()


@pytest.mark.parametrize("app_da,endet", [("4242", True), ("", False)])
def test_ist_die_app_weg_hoert_er_nicht_unsichtbar_weiter(monkeypatch, app_da, endet):
    d = dirigent()
    beendet = []
    d.end = lambda how="dirigent": beendet.append(how)
    monkeypatch.setenv("DIRIGENT_APP_PID", app_da)
    monkeypatch.setattr(sys, "stdin", io.StringIO(""))  # der Eingang ist zu
    d.read_console()
    assert beendet == (["dirigent"] if endet else [])


def test_beenden_geht_auch_wenn_niemand_mehr_mitliest(monkeypatch):
    class Zu(io.StringIO):
        def write(self, t): raise BrokenPipeError(32, "Broken pipe")
    monkeypatch.setattr(sys, "stdout", Zu())
    console.say("Ich beende mich.")


