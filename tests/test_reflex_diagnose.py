"""Nach jedem Lauf sieht Claude, wofür die Zeit draufging und was nichts bewirkte: für jede Aufgabe gleich, nur Gemessenes (aufgabenwelt.py)."""
import json
import re

import pytest

import aufgabenwelt as aw
import spielwelt as sw
from dirigent import reflexe as R
from dirigent.protokoll import Protokoll
from dirigent.reflexsprache import Programm


def test_die_teile_ergeben_zusammen_den_ganzen_lauf_und_eigene_wartezeiten_stehen_einzeln():
    v, _, _ = aw.lauf("raster", "while True:\n    f = flecken('feld')\n    if f:\n        klick(f[0])\n        warte(0.15)\n    else:\n        warte(0.01)", 5.0)
    assert set(v.zeiten) <= set(R.TEILE) and abs(sum(v.zeiten.values()) - v.sekunden) < 0.1
    text = v.diagnose()
    assert "Das Grösste ist eigene Wartezeiten" in text and "warte_neu" in text and v.zeiten["eigene"] > 0.6 * v.sekunden
    assert "so lange braucht" not in text and "kann viel schneller antworten" in text  # sonst hielte er seine eigene Pause für die Grenze des Programms


def test_was_noch_nichts_neues_zeigt_zaehlt_als_warten_nicht_als_schauen():
    v, _, _ = aw.lauf("farbe", aw.NEU["farbe"], 5.0)
    assert v.zeiten["warten"] > 5 * v.zeiten["schauen"] and "Das Grösste ist Warten auf eine Änderung" in v.diagnose()


def test_bei_einem_bewegten_ziel_sieht_er_dass_es_weiterzog():
    """Wer den Ort selbst ausrechnet, trifft ihn auch selbst: Dort hält niemand für ihn vor."""
    v, st, _ = aw.lauf("bewegt", aw.BISHER["bewegt"].replace("klick(f[0])", "klick(f[0][0] + 2, f[0][1] + 2)"), 6.0)
    assert st["falsch"] > 30 and 300 < v.mass["px_s"] < 700 and abs(v.mass["weg"] - st["richtig"]) <= 0.25 * st["richtig"] + 3
    assert "Klicks daneben" in v.diagnose() and v.gewirkt < v.fehl / 2 and R.Reflexe._tempo(v) == 0


@pytest.mark.parametrize("name", ["raster", "tippen", "kreise"])
def test_steht_das_ziel_still_ist_von_bewegung_keine_rede(name):
    v, st, _ = aw.lauf(name, aw.NEU[name], 5.0)
    assert "px_s" not in v.mass and not v.ohne and not v.doppelt and not v.fehl and 15 < v.mass["antwort_ms"] < 70 and st["falsch"] == 0


def test_griffe_ohne_wirkung_und_doppelte_zaehlt_er_mit_ihrer_zeit():
    v, st, _ = aw.lauf("raster", """
klick(600, 600)
warte(0.6)
klick(500, 600)
warte(0.6)
f = flecken("feld")
klick(f[0])
farbe("feld")
klick(f[0])
warte(0.4)
flecken("feld")
""", 9.0)
    assert v.fehl >= 2 and v.ohne and 0.3 < v.ohne[0] < 1.5 and len(v.doppelt) == 1 and st["richtig"] == 1 and st["falsch"] == 3, (v.fehl, v.ohne, v.doppelt, st)
    text = v.diagnose()
    assert "Ohne sichtbare Wirkung" in text and "Nochmals gegriffen" in text


def test_tasten_ehe_sich_etwas_aenderte_sind_doppelt():
    v, st, _ = aw.lauf("tippen", "finde('a', 'mitte')\ntaste('a')\nfinde('a', 'mitte')\ntaste('a')\nwarte_neu('mitte', 0.2)", 5.0)
    assert len(v.doppelt) == 1 and st["falsch"] == 1


def test_ins_protokoll_kommen_nur_zahlen():
    v, _, _ = aw.lauf("raster", aw.NEU["raster"], 4.0)
    z = v.zahlen()

    def nur_zahlen(w): return type(w) in (int, float) or type(w) is list and all(map(nur_zahlen, w)) or type(w) is dict and set(w) <= set(R.TEILE) and all(map(nur_zahlen, w.values()))
    assert all(map(nur_zahlen, z.values())) and {"klicks", "doppelt", "ungesehen", "ms_je_griff", "foto_ms", "klein_ms", "feld_px", "alter_ms", "antwort_ms"} <= set(z)


def test_die_diagnose_nennt_keine_grenze_und_kein_spiel_und_steht_nach_jedem_lauf():
    for name in aw.AUFGABEN:
        v, _, _ = aw.lauf(name, aw.NEU[name], 3.0)
        assert not any(w in v.diagnose().lower() for w in ("höchstens", "maximal", "nicht schneller", "kachel", "webgrid"))
    assert R.Bogen().diagnose() == ""
    w = aw.Raster()
    r = R.Reflexe(None, lambda: w)
    wz = R.Werkzeug(sw.werkzeuge(w), r)
    for tu in ("sofort", "laufen", "ueben"):
        text = wz.tue(tu, "Probe", felder=w.felder(), programm="" if tu == "laufen" else aw.NEU["raster"], hoechstens_s=3)
        assert "Je Handgriff" in text and "Das Grösste ist" in text


def test_die_sprache_kennt_den_neuen_baustein():
    assert {"warte_neu", "bildzeit"} <= set(R.KANN) and {"warte_neu", "bildzeit"} <= Programm("warte_neu(('feld', 1, 2), 0.1)\nbildzeit()", R.KANN).benutzt


@pytest.mark.parametrize("name, programm, foto_s, bewegt", [("bewegt", "BISHER", 0.028, True), ("bewegt", "NEU", 0.004, True), ("bewegt", "LANG", 0.028, True), ("raster", "NEU", 0.004, False), ("raster", "LANG", 0.028, False), ("kreise", "NEU", 0.028, False), ("kreise", "LANG", 0.004, False)])
def test_ob_sich_ein_ziel_bewegt_sieht_er_in_jedem_rhythmus(name, programm, foto_s, bewegt):
    """Auch wenn das Programm nur sechsmal je Sekunde hinsieht. Und was er dann Treffer nennt, stimmt mit dem überein, was das Spiel zählte."""
    quelle = "while True:\n    f = flecken('feld')\n    if f:\n        klick(f[0])\n        warte(0.15)\n    else:\n        warte(0.01)" if programm == "LANG" else getattr(aw, programm)[name]
    v, st, _ = aw.lauf(name, quelle, 6.0, foto_s=foto_s)
    assert ("px_s" in v.mass) is bewegt and abs(v.gewirkt - st["richtig"]) <= 4, (v.mass, v.gewirkt, st)
    assert not bewegt or 200 < v.mass["px_s"] < 700


def test_ein_ort_ausserhalb_nennt_den_ort_und_wie_weit_das_fenster_geht():
    v, _, _ = aw.lauf("raster", "klick(1200, 300)", 2.0)
    assert v.ende == "fehler" and "(1200, 300)" in v.text and "bis (999, 699)" in v.text


def test_wirken_zwei_tasten_nachweislich_haelt_er_nicht_fuer_jede_weitere_still():
    """Die Gegenprobe (reflexwirkung.py) kostet je Bedienung vier Zehntel: Bei vier Tasten wären das anderthalb Sekunden, bei zwanzig acht."""
    v, st, _ = aw.lauf("tippen", aw.NEU["tippen"], 6.0, hz=144)
    assert v.bedienung.keys() == {"taste a", "taste s", "taste d", "taste f"} and v.zeiten["warten"] < 1.2 and st["falsch"] == 0


@pytest.mark.parametrize("programm, wort", [
    ("klick(1200, 300)", "am_schirm"), ("taste(3)", "tastenname"), ("a = [1]\nwarte(0.1)\nb = a[4]", "IndexError"), ("a = 1\nb = a / (a - 1)", "ZeroDivisionError"), ("a = {}\nb = a['Geheimes Wort']", "an_stelle"), ("a = int('Geheimes Wort')", "ValueError"),
    ("def f(n):\n    return f(n + 1)\nf(1)", "rufe")])
def test_brach_ein_fehler_den_reflex_ab_steht_seine_art_im_protokoll(tmp_path, programm, wort):
    """Fünf Läufe endeten mit «fehler» (24.12.), und niemand konnte sagen, woran: Der Satz dazu darf nicht ins Protokoll, ein Kennwort schon."""
    w = aw.Raster()
    r = R.Reflexe(None, lambda: w, protokoll=Protokoll(tmp_path / "p.jsonl"))
    R.Werkzeug(sw.werkzeuge(w), r).tue("sofort", "Probe", felder=w.felder(), programm=programm, hoechstens_s=2)
    text = (tmp_path / "p.jsonl").read_text(encoding="utf-8")
    z, = [z for z in map(json.loads, text.splitlines()) if z["ereignis"] == "reflex_sofort"]
    assert (z["ende"], z["warum"]) == ("fehler", wort) and re.fullmatch(r"reflex\w*\.py:\d+", z["stelle"]) and "Geheim" not in text


def test_auch_ein_fehler_in_ihm_selbst_und_einer_von_windows_nennen_sich(tmp_path, monkeypatch):
    def lauf(fehler):
        w = aw.Raster()
        r = R.Reflexe(None, lambda: w, protokoll=Protokoll(tmp_path / "p.jsonl"))
        monkeypatch.setattr(R.Lauf, "_klick", lambda *a, **kw: (_ for _ in ()).throw(fehler))
        R.Werkzeug(sw.werkzeuge(w), r).tue("sofort", "Probe", felder=w.felder(), programm="klick(600, 600)", hoechstens_s=2)
        return [json.loads(z) for z in (tmp_path / "p.jsonl").read_text(encoding="utf-8").splitlines() if "reflex_sofort" in z][-1]
    z = lauf(LookupError("Geheimes Wort"))
    assert (z["ende"], z["warum"]) == ("fehler", "LookupError") and "Geheim" not in str(z)
    z = lauf(PermissionError(5, "Zugriff auf Geheimes Wort verweigert"))
    assert (z["ende"], z["warum"]) == ("gesperrt", "PermissionError 5") and "Geheim" not in str(z)
