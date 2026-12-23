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
from dirigent import app, augen, buehne, konfig, weiche  # noqa: E402
from dirigent.koordinaten import Abbild  # noqa: E402
from dirigent.protokoll import Protokoll  # noqa: E402
from dirigent.videomodus import BuehneSichtbar, Vorhang  # noqa: E402

import dirigent.__main__ as haupt  # noqa: E402


class Protokollchen:
    def __init__(self): self.eintraege = []
    def schreibe(self, art, **felder): self.eintraege.append((art, felder))
    def arten(self): return [a for a, _ in self.eintraege]


class BuehneAttrappe:
    """Antwortet auf Befehle mit Nummer wie die echte Bühne; antworte(befehl) -> dict oder None (keine Antwort)."""

    def __init__(self, antworte=lambda b: {"ok": True}, lebt=True):
        self.antworte, self._lebt, self.ablauf = antworte, lebt, []

    def lebt(self): return self._lebt

    def frage(self, befehl, frist):
        self.ablauf.append(("frage", befehl["art"], befehl.get("an")))
        return self.antworte(befehl)

    def sende(self, befehl):
        self.ablauf.append(("sende", befehl["art"]))


def vorhang(**kw):
    b = BuehneAttrappe(**kw)
    p = Protokollchen()
    weg = []
    return Vorhang(b, p, weg=weg.append), b, p, weg


# -- Vorhang -------------------------------------------------------------------------------------------------------------
def test_normal_kein_ausblenden():
    v, b, p, _ = vorhang()
    with v.fuer_foto():
        b.ablauf.append("foto")
    assert b.ablauf == ["foto"] and p.eintraege == []


def test_reihenfolge_ausblenden_foto_einblenden():
    v, b, p, _ = vorhang()
    assert v.schalten(True) is True and v.an and v.unsicher
    b.ablauf.clear()
    with v.fuer_foto("bild"):
        b.ablauf.append("foto")
    assert b.ablauf == [("frage", "verbergen", None), "foto", ("sende", "zeigen")]
    art, felder = p.eintraege[-1]
    assert art == "videomodus_blink" and isinstance(felder["videomodus_blink_ms"], int) and felder["wofuer"] == "bild"


def test_ohne_bestaetigung_kein_foto_und_videomodus_aus():
    antworten = iter([{"ok": True}, None, {"ok": True}])  # an bestätigt, verbergen ohne Antwort, aus bestätigt
    v, b, p, weg = vorhang(antworte=lambda bef: next(antworten))
    v.schalten(True)
    fotos = []
    with pytest.raises(BuehneSichtbar):
        with v.fuer_foto():
            fotos.append(1)
    assert fotos == [] and v.an is False and v.unsicher is False and weg == ["keine Antwort"]
    assert ("frage", "videomodus", False) in b.ablauf and ("sende", "zeigen") not in b.ablauf
    assert "videomodus_fehler" in p.arten()
    with v.fuer_foto():  # danach wieder normal: ausgenommen, ohne Rückfrage
        fotos.append(2)
    assert fotos == [2]


def test_abgelehnt_ist_wie_keine_antwort():
    antworten = iter([{"ok": True}, {"ok": False, "grund": "nicht ausgenommen"}, {"ok": True}])
    v, b, p, weg = vorhang(antworte=lambda bef: next(antworten))
    v.schalten(True)
    with pytest.raises(BuehneSichtbar):
        with v.fuer_foto():
            pytest.fail("Foto trotz Ablehnung")
    assert weg == ["nicht ausgenommen"]


def test_ende_unbestaetigt_dann_nur_fotos_mit_bestaetigung():
    """Bestätigt die Bühne "aus" nicht, kann sie noch sichtbar sein: Fotos fragen weiter, bis eine Bestätigung kommt."""
    antworten = iter([{"ok": True}])  # danach antwortet die Bühne nie mehr
    v, b, p, _ = vorhang(antworte=lambda bef: next(antworten, None))
    v.schalten(True)
    assert v.schalten(False) is False and v.unsicher
    with pytest.raises(BuehneSichtbar):
        with v.fuer_foto():
            pytest.fail("Foto ohne Bestätigung")


def test_ende_unbestaetigt_ein_bestaetigtes_verbergen_macht_wieder_sicher():
    antworten = iter([{"ok": True}, None, {"ok": True}])
    v, b, _, _ = vorhang(antworte=lambda bef: next(antworten))
    v.schalten(True)
    v.schalten(False)
    with v.fuer_foto():
        pass
    assert v.unsicher is False and ("sende", "zeigen") not in b.ablauf  # nach dem Foto nicht wieder einblenden


def test_einschalten_ohne_antwort_bleibt_aus():
    antworten = iter([None, {"ok": True}])
    v, b, p, _ = vorhang(antworte=lambda bef: next(antworten))
    assert v.schalten(True) is False and v.an is False and v.unsicher is False
    assert [x for x in b.ablauf if x[0] == "frage"] == [("frage", "videomodus", True), ("frage", "videomodus", False)]


def test_ohne_buehne_kein_videomodus_und_fotos_frei():
    v, b, _, _ = vorhang(lebt=False)
    assert v.schalten(True) is False
    v.unsicher = True
    with v.fuer_foto():
        pass
    assert b.ablauf == []  # ohne Bühne gibt es nichts zu sehen


def test_verschachtelt_nur_einmal_ausblenden():
    v, b, _, _ = vorhang()
    v.schalten(True)
    b.ablauf.clear()
    with v.fuer_foto("aussen"):
        with v.fuer_foto("innen"):
            b.ablauf.append("foto")
    assert b.ablauf == [("frage", "verbergen", None), "foto", ("sende", "zeigen")]


def test_zwei_faeden_nacheinander():
    v, b, _, _ = vorhang()
    v.schalten(True)
    b.ablauf.clear()
    drin = threading.Event()
    los = threading.Event()

    def erster():
        with v.fuer_foto("vorab"):
            drin.set()
            los.wait(2)
            b.ablauf.append("foto1")
    f = threading.Thread(target=erster)
    f.start()
    drin.wait(2)

    def zweiter():
        with v.fuer_foto("bild"):
            b.ablauf.append("foto2")
    t = threading.Thread(target=zweiter)
    t.start()
    time.sleep(0.05)
    assert "foto2" not in b.ablauf  # wartet, bis das erste Foto fertig und die Bühne wieder da ist
    los.set()
    f.join(2)
    t.join(2)
    assert b.ablauf == [("frage", "verbergen", None), "foto1", ("sende", "zeigen"),
                        ("frage", "verbergen", None), "foto2", ("sende", "zeigen")]


def test_umschalten_wartet_auf_das_laufende_foto():
    """Seit der Videomodus sofort gilt, kommt "an" aus einem anderen Faden mitten in ein Foto. Früher machte das die Bühne auf Claudes Bild sichtbar."""
    for an in (True, False):
        v, b, _, _ = vorhang()
        if not an:
            v.schalten(True)
        b.ablauf.clear()
        with v.fuer_foto():
            t = threading.Thread(target=v.schalten, args=(an,))
            t.start()
            time.sleep(0.05)
            assert ("frage", "videomodus", an) not in b.ablauf
            b.ablauf.append("foto")
        t.join(2)
        assert not t.is_alive() and b.ablauf.index("foto") < b.ablauf.index(("frage", "videomodus", an)) and v.an is an


def test_beim_start_wartet_kein_foto_auf_die_buehne():
    """Der Videomodus war gemerkt, und die Bühne braucht Sekunden zum Laden: Bis dahin ist sie ausgenommen, und Fotos gehen einfach."""
    da = threading.Event()
    v, b, _, weg = vorhang(antworte=lambda bef: {"ok": True} if da.wait(5) else None)
    t = threading.Thread(target=v.beim_start)
    t.start()
    time.sleep(0.05)
    start = time.monotonic()
    with v.fuer_foto():
        b.ablauf.append("foto")
    assert time.monotonic() - start < 0.5 and "foto" in b.ablauf and weg == [] and not v.an
    da.set()
    t.join(2)
    assert v.an and b.ablauf[-1] == ("frage", "videomodus", True)


def test_aus_waehrend_des_starts_gilt():
    da = threading.Event()
    v, b, _, _ = vorhang(antworte=lambda bef: {"ok": True} if threading.current_thread() is haupt_faden or da.wait(5) else None)
    haupt_faden = threading.current_thread()
    t = threading.Thread(target=v.beim_start)
    t.start()
    v.schalten(False)
    da.set()
    t.join(2)
    assert not v.an and ("frage", "videomodus", True) not in b.ablauf


# -- Augen: jede Aufnahme im Vorhang ------------------------------------------------------------------------------------
class MssAttrappe:
    def __init__(self, ablauf):
        self.ablauf = ablauf
        self.monitors = [{}, {"left": 0, "top": 0, "width": 200, "height": 100}]

    def mss(self): return self
    def __enter__(self): return self
    def __exit__(self, *a): return False

    def grab(self, bereich):
        self.ablauf.append("grab")
        return N(bgra=bytes(bereich["width"] * bereich["height"] * 4), size=(bereich["width"], bereich["height"]))


class Bildchen:
    """Statt PIL (unter Linux nicht installiert): nur was augen.py braucht."""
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
    a = object.__new__(augen.Augen)
    a._mss, a.hole_fenster, a.regeln, a.hole_cursor = MssAttrappe(b.ablauf), lambda: [], None, lambda: (5, 5)
    a.nummer, a.bild_tokens = 0, 1600
    a.vorhang = v.fuer_foto
    return a


@pytest.mark.parametrize("wie", ["bild", "vorab", "vergleich", "zoom", "ruhe"])
def test_jede_aufnahme_der_augen_blendet_aus(wie, pil):
    v, b, p, _ = vorhang()
    v.schalten(True)
    a = augen_mit_vorhang(v, b)
    abbild = Abbild.von(0, 0, 200, 100)
    b.ablauf.clear()
    if wie == "bild":
        a.bild()
    elif wie == "vorab":
        a.vorab(0)
    elif wie == "vergleich":
        a.unveraendert(0, abbild, (augen.stichprobe(bytes(200 * 100 * 4)), ()))
    elif wie == "zoom":
        a.ausschnitt(abbild, (0, 0, 50, 50))
    else:
        a.ruhe(0.3)
    greift = [i for i, x in enumerate(b.ablauf) if x == "grab"]
    assert greift, b.ablauf
    assert b.ablauf[0] == ("frage", "verbergen", None) and b.ablauf[-1] == ("sende", "zeigen")
    assert b.ablauf.count(("frage", "verbergen", None)) == 1  # auch bei ruhe nur einmal für die ganze Schleife
    assert p.eintraege[-1][1]["wofuer"] == wie


def test_augen_ohne_bestaetigung_kein_grab(pil):
    antworten = iter([{"ok": True}, None, {"ok": True}])
    v, b, _, _ = vorhang(antworte=lambda bef: next(antworten))
    v.schalten(True)
    a = augen_mit_vorhang(v, b)
    with pytest.raises(BuehneSichtbar):
        a.bild()
    assert "grab" not in b.ablauf


def test_augen_vorgabe_ohne_vorhang(monkeypatch):
    import types
    monkeypatch.setitem(sys.modules, "mss", types.ModuleType("mss"))  # unter Linux nicht installiert
    a = augen.Augen(lambda: [], None, lambda: (0, 0))
    with a.vorhang("bild"):  # ohne Hauptprogramm: nichts ausblenden
        pass


# -- Bühne: Antwortkanal ------------------------------------------------------------------------------------------------
def test_antwortzeile_lesen():
    assert buehne.lies_antwort_zeile('{"art": "antwort", "nr": 3, "ok": true}') == {"art": "antwort", "nr": 3, "ok": True}
    for zeile in ('{"art": "umkreis", "punkte": [[1, 2]]}', '{"art": "antwort", "nr": "3"}', '{"art": "antwort", "nr": true}',
                  "kaputt", "[]"):
        assert buehne.lies_antwort_zeile(zeile) is None


class Prozess:
    def __init__(self, zeilen=""):
        self.stdout, self.stdin = io.StringIO(zeilen), io.StringIO()
    def poll(self): return None


def test_frage_wartet_auf_die_antwort_mit_derselben_nummer():
    b = buehne.Buehne(False)
    b.prozess = Prozess()
    gesendet = []
    b.sende = gesendet.append

    def antwort_spaeter():
        while not gesendet:
            time.sleep(0.005)
        nr = gesendet[0]["nr"]
        b.prozess.stdout = io.StringIO(json.dumps({"art": "antwort", "nr": nr + 99, "ok": False}) + "\n"
                                       + json.dumps({"art": "umkreis", "punkte": [[1, 1]]}) + "\n"
                                       + json.dumps({"art": "antwort", "nr": nr, "ok": True}) + "\n")
        b._leser(b.prozess)
    threading.Thread(target=antwort_spaeter, daemon=True).start()
    assert b.frage({"art": "verbergen"}, 2.0) == {"art": "antwort", "nr": gesendet[0]["nr"], "ok": True}
    assert gesendet[0]["art"] == "verbergen"


def test_frage_ohne_antwort_gibt_none_nach_der_frist():
    b = buehne.Buehne(False)
    b.prozess = Prozess()
    b.sende = lambda befehl: None
    t = time.monotonic()
    assert b.frage({"art": "verbergen"}, 0.1) is None and time.monotonic() - t < 1.0


def test_frage_ohne_buehne_sofort_none():
    b = buehne.Buehne(False)
    assert b.lebt() is False and b.frage({"art": "verbergen"}, 5.0) is None


def test_umkreis_geht_weiter_an_den_rueckruf():
    b = buehne.Buehne(False)
    b.prozess = Prozess('{"art": "antwort", "nr": 1, "ok": true}\n{"art": "umkreis", "punkte": [[3, 4]]}\n')
    b._schluss = True
    striche = []
    b.bei_umkreis = striche.append
    b._leser(b.prozess)
    assert striche == [[(3, 4)]] and b._antworten == {1: {"art": "antwort", "nr": 1, "ok": True}}


def test_bühnenseite_kennt_den_videomodus():
    quelle = (konfig.WURZEL / "dirigent" / "buehne.py").read_text(encoding="utf-8")
    assert "wert = sicht.wert" in quelle and 'b.get("art") in ("videomodus", "verbergen", "zeigen", "foto")' in quelle and "DwmFlush" in quelle
    s = buehne.Sicht()
    assert s.wert == 0x11
    s.videomodus(True)
    assert s.wert == 0
    s.verbergen(True)  # verborgen gewinnt immer
    assert s.wert == 0x11
    s.verbergen(False)
    assert s.wert == 0


# -- fester Befehl, Menü, Einstellung ------------------------------------------------------------------------------------
@pytest.mark.parametrize("satz,an", [("Videomodus an", "an"), ("Videomodus an.", "an"), ("Video-Modus ein", "an"),
                                     ("Schalte den Videomodus an", "an"), ("Starte den Videomodus", "an"),
                                     ("Videomodus aus", "aus"), ("Videomodus ausschalten", "aus"), ("Mach den Videomodus aus", "aus"),
                                     ("Beende den Videomodus", "aus"), ("Filmmodus an", "an")])
def test_videomodus_befehl(satz, an):
    b = weiche.verstehe(satz)
    assert (b.art, b.teile) == ("videomodus", (an,))


@pytest.mark.parametrize("satz", ["Öffne den Videomodus von YouTube und spiel das Video", "Was ist ein Videomodus?",
                                  "Schalte den Videomodus in OBS an und nimm auf"])
def test_videomodus_nur_ganze_saetze(satz):
    assert weiche.verstehe(satz).art != "videomodus"


@pytest.mark.parametrize("text,an", list(app.VIDEO.items()))
def test_menue_video(text, an):
    b = weiche.verstehe(an)
    assert b.art == "videomodus" and b.teile == (("an",) if "an" in an.split()[-1] else ("aus",))


def dirigent(tmp_path, monkeypatch, antworte=lambda b: {"ok": True}):
    for name in ("einstellungen.toml", "regeln.toml"):
        (tmp_path / name).write_text((konfig.WURZEL / name).read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(konfig, "WURZEL", tmp_path)
    d = object.__new__(haupt.Dirigent)
    d.k, d.protokoll, d.buehne, d.mund = konfig.lies(tmp_path), Protokoll(None), at.Buehne(), at.Mund()
    d.figur = at.figur(d.buehne)
    d.vorhang = Vorhang(BuehneAttrappe(antworte), d.protokoll, weg=d._videomodus_weg)
    return d


def test_fester_befehl_merkt_den_videomodus(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch)
    assert konfig.lies(tmp_path).werte["buehne"]["videomodus"] is False
    assert d.fest(weiche.verstehe("Videomodus an", lambda n: False)) is True
    assert "Aufnahmen wie OBS zeigen" in d.mund.gesagt[-1] and konfig.lies(tmp_path).werte["buehne"]["videomodus"] is True and d.vorhang.an
    d.fest(weiche.verstehe("Videomodus aus", lambda n: False))
    assert d.mund.gesagt[-1] == "Gut, Aufnahmen zeigen die Figur nicht mehr." and konfig.lies(tmp_path).werte["buehne"]["videomodus"] is False


def test_fester_befehl_ohne_antwort_bleibt_aus(tmp_path, monkeypatch):
    d = dirigent(tmp_path, monkeypatch, antworte=lambda b: None if b.get("an") else {"ok": True})
    d.fest(weiche.verstehe("Videomodus an", lambda n: False))
    assert "bleibt aus" in d.mund.gesagt[-1] and konfig.lies(tmp_path).werte["buehne"]["videomodus"] is False


def test_fehler_beim_foto_schaltet_auch_in_der_datei_aus(tmp_path, monkeypatch):
    antworten = iter([{"ok": True}, None, {"ok": True}])
    d = dirigent(tmp_path, monkeypatch, antworte=lambda b: next(antworten))
    monkeypatch.setattr(haupt, "sag", lambda *a: None)
    d.videomodus(True)
    assert konfig.lies(tmp_path).werte["buehne"]["videomodus"] is True
    with pytest.raises(BuehneSichtbar):
        with d.vorhang.fuer_foto():
            pass
    assert konfig.lies(tmp_path).werte["buehne"]["videomodus"] is False and d.k.werte["buehne"]["videomodus"] is False
    assert {"art": "sage", "text": "Videomodus aus"} in d.buehne.post


def test_buehnesichtbar_ist_ein_werkzeugfehler():
    assert issubclass(BuehneSichtbar, OSError)  # werkzeuge.runde gibt OSError als is_error an Claude zurück


def test_einstellungen_haben_den_videomodus_aus():
    assert konfig.lies().werte["buehne"]["videomodus"] is False
