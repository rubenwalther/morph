"""Neue Mikrofone im laufenden Betrieb: bemerken, benutzen, per Sprache wechseln. Windows und PortAudio sind nachgebaut."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morph.common import configuration  # noqa: E402
from morph.audio import audio_inputs, hearing  # noqa: E402
from morph.language.understanding import only_with_key, understand  # noqa: E402
from test_ausgaenge import dirigent  # noqa: E402

LAPTOP, RODE = "Mikrofonarray (Realtek Audio)", "Mikrofon (2- RODE NT-USB Mini)"


class Ohr:
    """Hört über das eingestellte Mikrofon, sonst über den Standard; frisch heisst: PortAudio liest neu ein."""

    def __init__(self, k, welt):
        self.settings, self.world, self.kennt, self.neu, self.sounding = k, welt, list(welt.da), 0, False
        self.jetzt = self.wahl()

    def wahl(self):
        return next((n for n in self.kennt if self.settings["mikrofon"] and self.settings["mikrofon"].lower() in n.lower()), self.world.standard)

    def device_name(self):
        return self.jetzt

    def talking(self):
        return False

    def restart(self, frisch=False):
        if self.sounding:
            return False
        self.neu += 1
        if frisch:
            self.kennt = list(self.world.da)
        self.jetzt = self.wahl()
        return True


@pytest.fixture
def d(monkeypatch, tmp_path):
    welt = N(da=[LAPTOP], standard=LAPTOP)
    monkeypatch.setattr(audio_inputs, "connected_inputs", lambda: (tuple(welt.da), welt.standard))
    (tmp_path / "einstellungen.toml").write_text('[ohr]\nmikrofon = ""  # leer\n', encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    x = dirigent()
    x.config["ohr"]["mikrofon"] = ""
    x.talk_key = lambda: False
    x.ear, x.world, x.datei = Ohr(x.config["ohr"], welt), welt, tmp_path / "einstellungen.toml"
    x.wache = audio_inputs.InputWatch(x._microphones_changed, read=lambda: audio_inputs.connected_inputs())
    return x


def blasen(d):
    return [p["text"] for p in d.stage.post if p.get("art") == "sage"]


def test_neues_standardmikrofon_wird_von_selbst_benutzt(d):
    d.world.da.append(RODE)
    d.world.standard = RODE
    assert not d.wache.check() and d.wache.check() and not d.wache.check()  # erst, wenn es zweimal gleich ist, und nur einmal
    assert d.ear.jetzt == RODE and any("RODE" in b for b in blasen(d))


def test_bleibt_windows_beim_alten_bietet_er_das_neue_an(d):
    d.world.da.append(RODE)
    d.wache.check(), d.wache.check()
    assert d.ear.jetzt == LAPTOP and any("Nimm das neue Mikrofon" in b for b in blasen(d))
    assert "RODE" in d.microphone_command("neu") and d.ear.jetzt == RODE
    assert 'mikrofon = "NT-USB' in d.datei.read_text(encoding="utf-8") or "RODE" in d.datei.read_text(encoding="utf-8")


def test_abgezogen_geht_es_mit_dem_anderen_weiter_und_kommt_zurueck(d):
    d.world.da.append(RODE)
    d.wache.check(), d.wache.check()
    d.microphone_command("neu")
    d.world.da.remove(RODE)
    d.wache.check(), d.wache.check()
    assert d.ear.jetzt == LAPTOP
    d.world.da.append(RODE)
    d.wache.check(), d.wache.check()
    assert d.ear.jetzt == RODE  # das eingestellte gilt wieder


def test_nie_mitten_im_sprechen_neu_oeffnen(d, monkeypatch):
    schlaf = []
    monkeypatch.setattr(time, "sleep", lambda s: (schlaf.append(s), setattr(d.ear, "sounding", len(schlaf) < 3)))
    d.ear.sounding = True
    d._microphones_changed([RODE], [], LAPTOP)
    assert d.ear.neu == 1 and len(schlaf) == 3


def test_welches_und_nicht_gefunden(d):
    d.world.da.append(RODE)
    assert "Realtek" in d.microphone_command("welches") and "RODE" in d.microphone_command("welches")
    assert "finde ich nicht" in d.microphone_command("name", "Sennheiser") and d.ear.neu == 0
    assert "RODE" in d.microphone_command("name", "rode") and "Realtek" in d.microphone_command("standard") and d.config["ohr"]["mikrofon"] == ""


@pytest.mark.parametrize("satz, teile", [
    ("Welches Mikrofon benutzt du?", ("welches",)), ("Which microphone are you using?", ("welches",)), ("Nimm das neue Mikrofon", ("neu",)), ("Use the new microphone", ("neu",)),
    ("Wechsel auf das andere Mikrofon", ("neu",)), ("Nimm das Standardmikrofon", ("standard",)), ("Nimm das Mikrofon Rode", ("name", "rode"))])
def test_befehle(satz, teile):
    b = understand(satz)
    assert (b.kind, b.parts) == ("mikrofon", teile) and bool(only_with_key(b)) == (teile != ("welches",))


@pytest.mark.parametrize("satz, art", [("Mikrofon aus", "schlaf"), ("Mikrofon an", "weiter"), ("Such mir ein neues Mikrofon bei Digitec", "frei"), ("Welches Mikrofon ist für Podcasts am besten, vergleich drei", "frei")])
def test_was_kein_mikrofonbefehl_ist(satz, art):
    assert understand(satz).kind == art


def test_ohne_mikrofon_wartet_er_statt_zu_enden(d, monkeypatch):
    d.world.da.clear()
    monkeypatch.setattr(audio_inputs, "read_anew", lambda: None)
    monkeypatch.setattr(time, "sleep", lambda s: d.world.da or d.world.da.append(RODE))
    versuche = []

    def start():
        versuche.append(1)
        if not d.world.da:
            raise OSError("kein Gerät")
    d.ear.start = start
    d._wait_for_microphone()
    assert len(versuche) == 2 and any("Kein Mikrofon da" in b for b in blasen(d))


def test_gesperrtes_mikrofon_endet_wie_bisher(d):
    d.ear.start = lambda: (_ for _ in ()).throw(OSError("gesperrt"))
    d.stage.end = lambda: None
    with pytest.raises(SystemExit):
        d._wait_for_microphone()


def test_das_ohr_liest_nur_neu_ein_wenn_nichts_toent(monkeypatch):
    rufe = []
    o = hearing.Ear.__new__(hearing.Ear)
    o.sounding, o._stream, o.rate = threading.Event(), None, 48000
    o._open_stream, o.on_error = lambda: rufe.append(("auf", o.rate)), rufe.append
    monkeypatch.setattr(audio_inputs, "read_anew", lambda: rufe.append("neu"))
    o.sounding.set()
    assert o.restart(True) is False and rufe == []
    o.sounding.clear()
    assert o.restart(True) and rufe == ["neu", ("auf", hearing.RATE)] and o.restart() and rufe[2:] == [("auf", hearing.RATE)]
