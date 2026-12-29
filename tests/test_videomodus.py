"""Videomodus: Figur in Aufnahmen sichtbar, nie auf Claudes Bildern. Reihenfolge ausblenden, Foto, einblenden; nie ein Foto
ohne Bestätigung der Bühne."""
import io
import json
import sys
import threading
import time
from types import SimpleNamespace as N

import pytest

sys.path.insert(0, __import__("os").path.dirname(__file__))
import attrappen as at  # noqa: E402
from morph.app import app  # noqa: E402
from morph.desktop import eyes  # noqa: E402
from morph.overlay import stage  # noqa: E402
from morph.common import configuration  # noqa: E402
from morph.language import understanding  # noqa: E402
from morph.desktop.coordinates import ScreenView  # noqa: E402
from morph.common.event_log import EventLog  # noqa: E402
from morph.desktop.video_mode import StageVisibleError, Curtain  # noqa: E402

from morph.core import orchestrator  # noqa: E402
from program_parts import replace_in_main  # noqa: E402


class Protokollchen:
    def __init__(self): self.eintraege = []
    def write(self, art, **felder): self.eintraege.append((art, felder))
    def arten(self): return [a for a, _ in self.eintraege]


class BuehneAttrappe:
    """Antwortet auf Befehle mit Nummer wie die echte Bühne; antworte(befehl) -> dict oder None (keine Antwort)."""

    def __init__(self, antworte=lambda b: {"ok": True}, lebt=True):
        self.antworte, self._lebt, self.routine = antworte, lebt, []

    def is_alive(self): return self._lebt

    def ask(self, befehl, frist):
        self.routine.append(("frage", befehl["art"], befehl.get("an")))
        return self.antworte(befehl)

    def send(self, befehl):
        self.routine.append(("sende", befehl["art"]))


def vorhang(**kw):
    b = BuehneAttrappe(**kw)
    p = Protokollchen()
    weg = []
    return Curtain(b, p, gone=weg.append), b, p, weg


# -- Vorhang -------------------------------------------------------------------------------------------------------------
def test_normal_kein_ausblenden():
    v, b, p, _ = vorhang()
    with v.for_photo():
        b.routine.append("foto")
    assert b.routine == ["foto"] and p.eintraege == []


def test_reihenfolge_ausblenden_foto_einblenden():
    v, b, p, _ = vorhang()
    assert v.switch(True) is True and v.is_on and v.uncertain
    b.routine.clear()
    with v.for_photo("bild"):
        b.routine.append("foto")
    assert b.routine == [("frage", "verbergen", None), "foto", ("sende", "zeigen")]
    art, felder = p.eintraege[-1]
    assert art == "videomodus_blink" and isinstance(felder["videomodus_blink_ms"], int) and felder["wofuer"] == "bild"


def test_ohne_bestaetigung_kein_foto_und_videomodus_aus():
    antworten = iter([{"ok": True}, None, {"ok": True}])  # an bestätigt, verbergen ohne Antwort, aus bestätigt
    v, b, p, weg = vorhang(antworte=lambda bef: next(antworten))
    v.switch(True)
    fotos = []
    with pytest.raises(StageVisibleError):
        with v.for_photo():
            fotos.append(1)
    assert fotos == [] and v.is_on is False and v.uncertain is False and weg == ["keine Antwort"]
    assert ("frage", "videomodus", False) in b.routine and ("sende", "zeigen") not in b.routine
    assert "videomodus_fehler" in p.arten()
    with v.for_photo():  # danach wieder normal: ausgenommen, ohne Rückfrage
        fotos.append(2)
    assert fotos == [2]


def test_abgelehnt_ist_wie_keine_antwort():
    antworten = iter([{"ok": True}, {"ok": False, "grund": "nicht ausgenommen"}, {"ok": True}])
    v, b, p, weg = vorhang(antworte=lambda bef: next(antworten))
    v.switch(True)
    with pytest.raises(StageVisibleError):
        with v.for_photo():
            pytest.fail("Foto trotz Ablehnung")
    assert weg == ["nicht ausgenommen"]


def test_ende_unbestaetigt_dann_nur_fotos_mit_bestaetigung():
    """Bestätigt die Bühne "aus" nicht, kann sie noch sichtbar sein: Fotos fragen weiter, bis eine Bestätigung kommt."""
    antworten = iter([{"ok": True}])  # danach antwortet die Bühne nie mehr
    v, b, p, _ = vorhang(antworte=lambda bef: next(antworten, None))
    v.switch(True)
    assert v.switch(False) is False and v.uncertain
    with pytest.raises(StageVisibleError):
        with v.for_photo():
            pytest.fail("Foto ohne Bestätigung")


def test_ende_unbestaetigt_ein_bestaetigtes_verbergen_macht_wieder_sicher():
    antworten = iter([{"ok": True}, None, {"ok": True}])
    v, b, _, _ = vorhang(antworte=lambda bef: next(antworten))
    v.switch(True)
    v.switch(False)
    with v.for_photo():
        pass
    assert v.uncertain is False and ("sende", "zeigen") not in b.routine  # nach dem Foto nicht wieder einblenden


def test_einschalten_ohne_antwort_bleibt_aus():
    antworten = iter([None, {"ok": True}])
    v, b, p, _ = vorhang(antworte=lambda bef: next(antworten))
    assert v.switch(True) is False and v.is_on is False and v.uncertain is False
    assert [x for x in b.routine if x[0] == "frage"] == [("frage", "videomodus", True), ("frage", "videomodus", False)]


def test_ohne_buehne_kein_videomodus_und_fotos_frei():
    v, b, _, _ = vorhang(lebt=False)
    assert v.switch(True) is False
    v.uncertain = True
    with v.for_photo():
        pass
    assert b.routine == []  # ohne Bühne gibt es nichts zu sehen


def test_verschachtelt_nur_einmal_ausblenden():
    v, b, _, _ = vorhang()
    v.switch(True)
    b.routine.clear()
    with v.for_photo("aussen"):
        with v.for_photo("innen"):
            b.routine.append("foto")
    assert b.routine == [("frage", "verbergen", None), "foto", ("sende", "zeigen")]


def test_zwei_faeden_nacheinander():
    v, b, _, _ = vorhang()
    v.switch(True)
    b.routine.clear()
    drin = threading.Event()
    los = threading.Event()

    def erster():
        with v.for_photo("vorab"):
            drin.set()
            los.wait(2)
            b.routine.append("foto1")
    f = threading.Thread(target=erster)
    f.start()
    drin.wait(2)

    def zweiter():
        with v.for_photo("bild"):
            b.routine.append("foto2")
    t = threading.Thread(target=zweiter)
    t.start()
    time.sleep(0.05)
    assert "foto2" not in b.routine  # wartet, bis das erste Foto fertig und die Bühne wieder da ist
    los.set()
    f.join(2)
    t.join(2)
    assert b.routine == [("frage", "verbergen", None), "foto1", ("sende", "zeigen"),
                        ("frage", "verbergen", None), "foto2", ("sende", "zeigen")]


def test_umschalten_wartet_auf_das_laufende_foto():
    """Seit der Videomodus sofort gilt, kommt "an" aus einem anderen Faden mitten in ein Foto. Früher machte das die Bühne auf Claudes Bild sichtbar."""
    for an in (True, False):
        v, b, _, _ = vorhang()
        if not an:
            v.switch(True)
        b.routine.clear()
        with v.for_photo():
            t = threading.Thread(target=v.switch, args=(an,))
            t.start()
            time.sleep(0.05)
            assert ("frage", "videomodus", an) not in b.routine
            b.routine.append("foto")
        t.join(2)
        assert not t.is_alive() and b.routine.index("foto") < b.routine.index(("frage", "videomodus", an)) and v.is_on is an


def test_beim_start_wartet_kein_foto_auf_die_buehne():
    """Der Videomodus war gemerkt, und die Bühne braucht Sekunden zum Laden: Bis dahin ist sie ausgenommen, und Fotos gehen einfach."""
    da = threading.Event()
    v, b, _, weg = vorhang(antworte=lambda bef: {"ok": True} if da.wait(5) else None)
    t = threading.Thread(target=v.at_start)
    t.start()
    time.sleep(0.05)
    start = time.monotonic()
    with v.for_photo():
        b.routine.append("foto")
    assert time.monotonic() - start < 0.5 and "foto" in b.routine and weg == [] and not v.is_on
    da.set()
    t.join(2)
    assert v.is_on and b.routine[-1] == ("frage", "videomodus", True)


def test_aus_waehrend_des_starts_gilt():
    da = threading.Event()
    v, b, _, _ = vorhang(antworte=lambda bef: {"ok": True} if threading.current_thread() is haupt_faden or da.wait(5) else None)
    haupt_faden = threading.current_thread()
    t = threading.Thread(target=v.at_start)
    t.start()
    v.switch(False)
    da.set()
    t.join(2)
    assert not v.is_on and ("frage", "videomodus", True) not in b.routine


# -- Augen: jede Aufnahme im Vorhang ------------------------------------------------------------------------------------
class MssAttrappe:
    def __init__(self, ablauf):
        self.routine = ablauf
        self.monitors = [{}, {"left": 0, "top": 0, "width": 200, "height": 100}]

    def mss(self): return self
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def grab(self, bereich):
        self.routine.append("grab")
        return N(bgra=bytes(bereich["width"] * bereich["height"] * 4), size=(bereich["width"], bereich["height"]))


class Bildchen:
    """Statt PIL (unter Linux nicht installiert): nur was eyes.py braucht."""
    LANCZOS = 1

    def __init__(self, size=(200, 100)):
        self.size = size
        self.width, self.height = size

    @classmethod
    def frombytes(cls, modus, size, daten, *a): return cls(size)
    def resize(self, size, *a, **kw): return Bildchen(size)
    def crop(self, kasten): return Bildchen((max(kasten[2] - kasten[0], 1), max(kasten[3] - kasten[1], 1)))
    def save(self, puffer, *a, **kw): puffer.write(b"\xff\xd8")


@pytest.fixture
def pil(monkeypatch):
    import types
    modul = types.ModuleType("PIL")
    modul.Image = Bildchen
    modul.ImageDraw = types.SimpleNamespace(Draw=lambda bild: types.SimpleNamespace(rectangle=lambda *a, **kw: None))
    monkeypatch.setitem(sys.modules, "PIL", modul)
    monkeypatch.setitem(sys.modules, "PIL.Image", Bildchen)
    monkeypatch.setitem(sys.modules, "PIL.ImageDraw", modul.ImageDraw)


def augen_mit_vorhang(v, b):
    a = object.__new__(eyes.Eyes)
    a._mss, a.fetch_windows, a.rules, a.fetch_cursor = MssAttrappe(b.routine), lambda: [], None, lambda: (5, 5)
    a.number, a.image_tokens = 0, 1600
    a.curtain = v.for_photo
    return a


@pytest.mark.parametrize("wie", ["bild", "vorab", "vergleich", "zoom", "ruhe"])
def test_jede_aufnahme_der_augen_blendet_aus(wie, pil):
    v, b, p, _ = vorhang()
    v.switch(True)
    a = augen_mit_vorhang(v, b)
    abbild = ScreenView.of(0, 0, 200, 100)
    b.routine.clear()
    if wie == "bild":
        a.image()
    elif wie == "vorab":
        a.ahead(0)
    elif wie == "vergleich":
        a.is_unchanged(0, abbild, (eyes.sample(bytes(200 * 100 * 4)), ()))
    elif wie == "zoom":
        a.cutout(abbild, (0, 0, 50, 50))
    else:
        a.wait_until_still(0.3)
    greift = [i for i, x in enumerate(b.routine) if x == "grab"]
    assert greift, b.routine
    assert b.routine[0] == ("frage", "verbergen", None) and b.routine[-1] == ("sende", "zeigen")
    assert b.routine.count(("frage", "verbergen", None)) == 1  # auch bei ruhe nur einmal für die ganze Schleife
    assert p.eintraege[-1][1]["wofuer"] == wie


def test_augen_ohne_bestaetigung_kein_grab(pil):
    antworten = iter([{"ok": True}, None, {"ok": True}])
    v, b, _, _ = vorhang(antworte=lambda bef: next(antworten))
    v.switch(True)
    a = augen_mit_vorhang(v, b)
    with pytest.raises(StageVisibleError):
        a.image()
    assert "grab" not in b.routine


def test_augen_vorgabe_ohne_vorhang(monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "mss", types.ModuleType("mss"))  # unter Linux nicht installiert
    a = eyes.Eyes(lambda: [], None, lambda: (0, 0))
    with a.curtain("bild"):  # ohne Hauptprogramm: nichts ausblenden
        pass


# -- Bühne: Antwortkanal ------------------------------------------------------------------------------------------------
def test_antwortzeile_lesen():
    assert stage.read_answer_line('{"art": "antwort", "nr": 3, "ok": true}') == {"art": "antwort", "nr": 3, "ok": True}
    for zeile in ('{"art": "umkreis", "punkte": [[1, 2]]}', '{"art": "antwort", "nr": "3"}', '{"art": "antwort", "nr": true}',
                  "kaputt", "[]"):
        assert stage.read_answer_line(zeile) is None


class Prozess:
    def __init__(self, zeilen=""):
        self.stdout, self.stdin = io.StringIO(zeilen), io.StringIO()
    def poll(self): return None


def test_frage_wartet_auf_die_antwort_mit_derselben_nummer():
    b = stage.Stage(False)
    b.process = Prozess()
    gesendet = []
    b.send = gesendet.append

    def antwort_spaeter():
        while not gesendet:
            time.sleep(0.005)
        nr = gesendet[0]["nr"]
        b.process.stdout = io.StringIO(json.dumps({"art": "antwort", "nr": nr + 99, "ok": False}) + "\n"
                                       + json.dumps({"art": "umkreis", "punkte": [[1, 1]]}) + "\n"
                                       + json.dumps({"art": "antwort", "nr": nr, "ok": True}) + "\n")
        b._read_lines(b.process)
    threading.Thread(target=antwort_spaeter, daemon=True).start()
    assert b.ask({"art": "verbergen"}, 2.0) == {"art": "antwort", "nr": gesendet[0]["nr"], "ok": True}
    assert gesendet[0]["art"] == "verbergen"


def test_frage_ohne_antwort_gibt_none_nach_der_frist():
    b = stage.Stage(False)
    b.process = Prozess()
    b.send = lambda command: None
    t = time.monotonic()
    assert b.ask({"art": "verbergen"}, 0.1) is None and time.monotonic() - t < 1.0


def test_frage_ohne_buehne_sofort_none():
    b = stage.Stage(False)
    assert b.is_alive() is False and b.ask({"art": "verbergen"}, 5.0) is None


def test_umkreis_geht_weiter_an_den_rueckruf():
    b = stage.Stage(False)
    b.process = Prozess('{"art": "antwort", "nr": 1, "ok": true}\n{"art": "umkreis", "punkte": [[3, 4]]}\n')
    b._closing = True
    striche = []
    b.on_circled = striche.append
    b._read_lines(b.process)
    assert striche == [[(3, 4)]] and b._answers == {1: {"art": "antwort", "nr": 1, "ok": True}}


def test_bühnenseite_kennt_den_videomodus():
    quelle = (configuration.ROOT / "morph" / "overlay" / "stage.py").read_text(encoding="utf-8")
    assert "value = visibility.value" in quelle and 'command.get("art") in ("videomodus", "verbergen", "zeigen", "foto")' in quelle and "DwmFlush" in quelle
    s = stage.Visibility()
    assert s.value == 0x11
    s.video_mode(True)
    assert s.value == 0
    s.hide(True)  # verborgen gewinnt immer
    assert s.value == 0x11
    s.hide(False)
    assert s.value == 0


# -- fester Befehl, Menü, Einstellung ------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz,an", [("Videomodus an", "an"), ("Videomodus an.", "an"), ("Video-Modus ein", "an"),
                                     ("Schalte den Videomodus an", "an"), ("Starte den Videomodus", "an"),
                                     ("Videomodus aus", "aus"), ("Videomodus ausschalten", "aus"), ("Mach den Videomodus aus", "aus"),
                                     ("Beende den Videomodus", "aus"), ("Filmmodus an", "an")])
def test_videomodus_befehl(satz, an):
    b = understanding.understand(satz)
    assert (b.kind, b.parts) == ("videomodus", (an,))


@pytest.mark.parametrize("satz", ["Öffne den Videomodus von YouTube und spiel das Video", "Was ist ein Videomodus?",
                                  "Schalte den Videomodus in OBS an und nimm auf"])
def test_videomodus_nur_ganze_saetze(satz):
    assert understanding.understand(satz).kind != "videomodus"


@pytest.mark.parametrize("text,an", list(app.VIDEO.items()))
def test_menue_video(text, an):
    b = understanding.understand(an)
    assert b.kind == "videomodus" and b.parts == (("an",) if "an" in an.split()[-1] else ("aus",))


def dirigent(tmp_path, monkeypatch, antworte=lambda b: {"ok": True}):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((configuration.ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(configuration, "ROOT", tmp_path)
    d = object.__new__(orchestrator.Morph)
    d.config, d.log, d.stage, d.voice = configuration.read(tmp_path), EventLog(None), at.Buehne(), at.Mund()
    d.figure = at.figur(d.stage)
    d.curtain = Curtain(BuehneAttrappe(antworte), d.log, gone=d._video_mode_off)
    return d


def test_fester_befehl_merkt_den_videomodus(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    assert configuration.read(tmp_path).values["buehne"]["videomodus"] is False
    assert d.run_fixed(understanding.understand("Videomodus an", lambda n: False)) is True
    assert "Aufnahmen wie OBS zeigen" in d.voice.said[-1] and configuration.read(tmp_path).values["buehne"]["videomodus"] is True and d.curtain.is_on
    d.run_fixed(understanding.understand("Videomodus aus", lambda n: False))
    assert d.voice.said[-1] == "Gut, Aufnahmen zeigen die Figur nicht mehr." and configuration.read(tmp_path).values["buehne"]["videomodus"] is False


def test_fester_befehl_ohne_antwort_bleibt_aus(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch, antworte=lambda b: None if b.get("an") else {"ok": True})
    d.run_fixed(understanding.understand("Videomodus an", lambda n: False))
    assert "bleibt aus" in d.voice.said[-1] and configuration.read(tmp_path).values["buehne"]["videomodus"] is False


def test_fehler_beim_foto_schaltet_auch_in_der_datei_aus(tmp_path, monkeypatch):
    antworten = iter([{"ok": True}, None, {"ok": True}])
    d = dirigent(tmp_path, monkeypatch, antworte=lambda b: next(antworten))
    replace_in_main(monkeypatch, "say", lambda *a: None)
    d.video_mode(True)
    assert configuration.read(tmp_path).values["buehne"]["videomodus"] is True
    with pytest.raises(StageVisibleError):
        with d.curtain.for_photo():
            pass
    assert configuration.read(tmp_path).values["buehne"]["videomodus"] is False and d.config.values["buehne"]["videomodus"] is False
    assert {"art": "sage", "text": "Videomodus aus"} in d.stage.post


def test_buehnesichtbar_ist_ein_werkzeugfehler():
    assert issubclass(StageVisibleError, OSError)  # toolbox.run_round gibt OSError als is_error an Claude zurück


def test_einstellungen_haben_den_videomodus_aus():
    assert configuration.read().values["buehne"]["videomodus"] is False
