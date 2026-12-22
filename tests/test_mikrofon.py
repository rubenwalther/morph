"""Neue Mikrofone im laufenden Betrieb: bemerken, benutzen, per Sprache wechseln. Windows und PortAudio sind nachgebaut."""
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from dirigent import konfig, mikrofon, ohr  # noqa: E402
from dirigent.weiche import nur_mit_taste, verstehe  # noqa: E402
from test_ausgaenge import dirigent  # noqa: E402

LAPTOP, RODE = "Mikrofonarray (Realtek Audio)", "Mikrofon (2- RODE NT-USB Mini)"


class Ohr:
    """Hört über das eingestellte Mikrofon, sonst über den Standard; frisch heisst: PortAudio liest neu ein."""

    def __init__(self, k, welt):
        self.k, self.welt, self.kennt, self.neu, self.toent = k, welt, list(welt.da), 0, False
        self.jetzt = self.wahl()

    def wahl(self):
        return next((n for n in self.kennt if self.k["mikrofon"] and self.k["mikrofon"].lower() in n.lower()), self.welt.standard)

    def geraet(self):
        return self.jetzt

    def redet(self):
        return False

    def neu_starten(self, frisch=False):
        if self.toent:
            return False
        self.neu += 1
        if frisch:
            self.kennt = list(self.welt.da)
        self.jetzt = self.wahl()
        return True


@pytest.fixture
def d(monkeypatch, tmp_path):
    welt = N(da=[LAPTOP], standard=LAPTOP)
    monkeypatch.setattr(mikrofon, "da", lambda: (tuple(welt.da), welt.standard))
    (tmp_path / "einstellungen.toml").write_text('[ohr]\nmikrofon = ""  # leer\n', encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    x = dirigent()
    x.k["ohr"]["mikrofon"] = ""
    x.sprechtaste = lambda: False
    x.ohr, x.welt, x.datei = Ohr(x.k["ohr"], welt), welt, tmp_path / "einstellungen.toml"
    x.wache = mikrofon.Wache(x._mikrofone_neu, lies=lambda: mikrofon.da())
    return x


def blasen(d):
    return [p["text"] for p in d.buehne.post if p.get("art") == "sage"]


def test_neues_standardmikrofon_wird_von_selbst_benutzt(d):
    d.welt.da.append(RODE)
    d.welt.standard = RODE
    assert not d.wache.pruefe() and d.wache.pruefe() and not d.wache.pruefe()  # erst, wenn es zweimal gleich ist, und nur einmal
    assert d.ohr.jetzt == RODE and any("RODE" in b for b in blasen(d))


def test_bleibt_windows_beim_alten_bietet_er_das_neue_an(d):
    d.welt.da.append(RODE)
    d.wache.pruefe(), d.wache.pruefe()
    assert d.ohr.jetzt == LAPTOP and any("Nimm das neue Mikrofon" in b for b in blasen(d))
    assert "RODE" in d.mikrofon_befehl("neu") and d.ohr.jetzt == RODE
    assert 'mikrofon = "NT-USB' in d.datei.read_text(encoding="utf-8") or "RODE" in d.datei.read_text(encoding="utf-8")


def test_abgezogen_geht_es_mit_dem_anderen_weiter_und_kommt_zurueck(d):
    d.welt.da.append(RODE)
    d.wache.pruefe(), d.wache.pruefe()
    d.mikrofon_befehl("neu")
    d.welt.da.remove(RODE)
    d.wache.pruefe(), d.wache.pruefe()
    assert d.ohr.jetzt == LAPTOP
    d.welt.da.append(RODE)
    d.wache.pruefe(), d.wache.pruefe()
    assert d.ohr.jetzt == RODE  # das eingestellte gilt wieder


def test_nie_mitten_im_sprechen_neu_oeffnen(d, monkeypatch):
    schlaf = []
    monkeypatch.setattr(time, "sleep", lambda s: (schlaf.append(s), setattr(d.ohr, "toent", len(schlaf) < 3)))
    d.ohr.toent = True
    d._mikrofone_neu([RODE], [], LAPTOP)
    assert d.ohr.neu == 1 and len(schlaf) == 3


def test_welches_und_nicht_gefunden(d):
    d.welt.da.append(RODE)
    assert "Realtek" in d.mikrofon_befehl("welches") and "RODE" in d.mikrofon_befehl("welches")
    assert "finde ich nicht" in d.mikrofon_befehl("name", "Sennheiser") and d.ohr.neu == 0
    assert "RODE" in d.mikrofon_befehl("name", "rode") and "Realtek" in d.mikrofon_befehl("standard") and d.k["ohr"]["mikrofon"] == ""


@pytest.mark.parametrize("satz, teile", [
    ("Welches Mikrofon benutzt du?", ("welches",)), ("Which microphone are you using?", ("welches",)), ("Nimm das neue Mikrofon", ("neu",)), ("Use the new microphone", ("neu",)),
    ("Wechsel auf das andere Mikrofon", ("neu",)), ("Nimm das Standardmikrofon", ("standard",)), ("Nimm das Mikrofon Rode", ("name", "rode"))])
def test_befehle(satz, teile):
    b = verstehe(satz)
    assert (b.art, b.teile) == ("mikrofon", teile) and bool(nur_mit_taste(b)) == (teile != ("welches",))


@pytest.mark.parametrize("satz, art", [("Mikrofon aus", "schlaf"), ("Mikrofon an", "weiter"), ("Such mir ein neues Mikrofon bei Digitec", "frei"), ("Welches Mikrofon ist für Podcasts am besten, vergleich drei", "frei")])
def test_was_kein_mikrofonbefehl_ist(satz, art):
    assert verstehe(satz).art == art


def test_ohne_mikrofon_wartet_er_statt_zu_enden(d, monkeypatch):
    d.welt.da.clear()
    monkeypatch.setattr(mikrofon, "neu_einlesen", lambda: None)
    monkeypatch.setattr(time, "sleep", lambda s: d.welt.da or d.welt.da.append(RODE))
    versuche = []

    def start():
        versuche.append(1)
        if not d.welt.da:
            raise OSError("kein Gerät")
    d.ohr.start = start
    d._auf_mikrofon_warten()
    assert len(versuche) == 2 and any("Kein Mikrofon da" in b for b in blasen(d))


def test_gesperrtes_mikrofon_endet_wie_bisher(d):
    d.ohr.start = lambda: (_ for _ in ()).throw(OSError("gesperrt"))
    d.buehne.ende = lambda: None
    with pytest.raises(SystemExit):
        d._auf_mikrofon_warten()


def test_das_ohr_liest_nur_neu_ein_wenn_nichts_toent(monkeypatch):
    rufe = []
    o = ohr.Ohr.__new__(ohr.Ohr)
    o.toent, o._strom, o.rate = threading.Event(), None, 48000
    o._oeffne_strom, o.fehler = lambda: rufe.append(("auf", o.rate)), rufe.append
    monkeypatch.setattr(mikrofon, "neu_einlesen", lambda: rufe.append("neu"))
    o.toent.set()
    assert o.neu_starten(True) is False and rufe == []
    o.toent.clear()
    assert o.neu_starten(True) and rufe == ["neu", ("auf", ohr.RATE)] and o.neu_starten() and rufe[2:] == [("auf", ohr.RATE)]
