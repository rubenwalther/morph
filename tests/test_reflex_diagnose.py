"""Nach jedem Lauf sieht Claude, wofür die Zeit draufging und was nichts bewirkte: für jede Aufgabe gleich, nur Gemessenes (aufgabenwelt.py)."""
import json
import re

import pytest

import aufgabenwelt as aw
import spielwelt as sw
from morph.reflex import reflexes as R
from morph.common.event_log import EventLog
from morph.reflex.reflex_language import Program


def test_die_teile_ergeben_zusammen_den_ganzen_lauf_und_eigene_wartezeiten_stehen_einzeln():
    v, _, _ = aw.lauf("raster", "while True:\n    f = flecken('feld')\n    if f:\n        klick(f[0])\n        warte(0.15)\n    else:\n        warte(0.01)", 5.0)
    assert set(v.times) <= set(R.PARTS) and abs(sum(v.times.values()) - v.seconds) < 0.1
    text = v.diagnosis()
    assert "Das Grösste ist eigene Wartezeiten" in text and "warte_neu" in text and v.times["eigene"] > 0.6 * v.seconds
    assert "so lange braucht" not in text and "kann viel schneller antworten" in text  # sonst hielte er seine eigene Pause für die Grenze des Programms


def test_was_noch_nichts_neues_zeigt_zaehlt_als_warten_nicht_als_schauen():
    v, _, _ = aw.lauf("farbe", aw.NEU["farbe"], 5.0)
    assert v.times["warten"] > 5 * v.times["schauen"] and "Das Grösste ist Warten auf eine Änderung" in v.diagnosis()


def test_bei_einem_bewegten_ziel_sieht_er_dass_es_weiterzog():
    """Wer den Ort selbst ausrechnet, trifft ihn auch selbst: Dort hält niemand für ihn vor."""
    v, st, _ = aw.lauf("bewegt", aw.BISHER["bewegt"].replace("klick(f[0])", "klick(f[0][0] + 2, f[0][1] + 2)"), 6.0)
    assert st["falsch"] > 30 and 300 < v.measures["px_s"] < 700 and abs(v.measures["weg"] - st["richtig"]) <= 0.25 * st["richtig"] + 3
    assert "Klicks daneben" in v.diagnosis() and v.effective < v.misses / 2 and R.Reflexes._pace(v) == 0


@pytest.mark.parametrize("name", ["raster", "tippen", "kreise"])
def test_steht_das_ziel_still_ist_von_bewegung_keine_rede(name):
    v, st, _ = aw.lauf(name, aw.NEU[name], 5.0)
    assert "px_s" not in v.measures and not v.without_effect and not v.doubled and not v.misses and 15 < v.measures["antwort_ms"] < 70 and st["falsch"] == 0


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
    assert v.misses >= 2 and v.without_effect and 0.3 < v.without_effect[0] < 1.5 and len(v.doubled) == 1 and st["richtig"] == 1 and st["falsch"] == 3, (v.misses, v.without_effect, v.doubled, st)
    text = v.diagnosis()
    assert "Ohne sichtbare Wirkung" in text and "Nochmals gegriffen" in text


def test_tasten_ehe_sich_etwas_aenderte_sind_doppelt():
    v, st, _ = aw.lauf("tippen", "finde('a', 'mitte')\ntaste('a')\nfinde('a', 'mitte')\ntaste('a')\nwarte_neu('mitte', 0.2)", 5.0)
    assert len(v.doubled) == 1 and st["falsch"] == 1


def test_ins_protokoll_kommen_nur_zahlen():
    v, _, _ = aw.lauf("raster", aw.NEU["raster"], 4.0)
    z = v.numbers()

    def nur_zahlen(w): return type(w) in (int, float) or type(w) is list and all(map(nur_zahlen, w)) or type(w) is dict and set(w) <= set(R.PARTS) and all(map(nur_zahlen, w.values()))
    assert all(map(nur_zahlen, z.values())) and {"klicks", "doppelt", "ungesehen", "ms_je_griff", "foto_ms", "klein_ms", "feld_px", "alter_ms", "antwort_ms"} <= set(z)


def test_die_diagnose_nennt_keine_grenze_und_kein_spiel_und_steht_nach_jedem_lauf():
    for name in aw.AUFGABEN:
        v, _, _ = aw.lauf(name, aw.NEU[name], 3.0)
        assert not any(w in v.diagnosis().lower() for w in ("höchstens", "maximal", "nicht schneller", "kachel", "webgrid"))
    assert R.Outcome().diagnosis() == ""
    w = aw.Raster()
    r = R.Reflexes(None, lambda: w)
    wz = R.ReflexTool(sw.werkzeuge(w), r)
    for tu in ("sofort", "laufen", "ueben"):
        text = wz.do(tu, "Probe", felder=w.felder(), programm="" if tu == "laufen" else aw.NEU["raster"], hoechstens_s=3)
        assert "Je Handgriff" in text and "Das Grösste ist" in text


def test_die_sprache_kennt_den_neuen_baustein():
    assert {"warte_neu", "bildzeit"} <= set(R.ABILITIES) and {"warte_neu", "bildzeit"} <= Program("warte_neu(('feld', 1, 2), 0.1)\nbildzeit()", R.ABILITIES).uses


@pytest.mark.parametrize("name, programm, foto_s, bewegt", [("bewegt", "BISHER", 0.028, True), ("bewegt", "NEU", 0.004, True), ("bewegt", "MAX_LENGTH", 0.028, True), ("raster", "NEU", 0.004, False), ("raster", "MAX_LENGTH", 0.028, False), ("kreise", "NEU", 0.028, False), ("kreise", "MAX_LENGTH", 0.004, False)])
def test_ob_sich_ein_ziel_bewegt_sieht_er_in_jedem_rhythmus(name, programm, foto_s, bewegt):
    """Auch wenn das Programm nur sechsmal je Sekunde hinsieht. Und was er dann Treffer nennt, stimmt mit dem überein, was das Spiel zählte."""
    quelle = "while True:\n    f = flecken('feld')\n    if f:\n        klick(f[0])\n        warte(0.15)\n    else:\n        warte(0.01)" if programm == "MAX_LENGTH" else getattr(aw, programm)[name]
    v, st, _ = aw.lauf(name, quelle, 6.0, foto_s=foto_s)
    assert ("px_s" in v.measures) is bewegt and abs(v.effective - st["richtig"]) <= 4, (v.measures, v.effective, st)
    assert not bewegt or 200 < v.measures["px_s"] < 700


def test_ein_ort_ausserhalb_nennt_den_ort_und_wie_weit_das_fenster_geht():
    v, _, _ = aw.lauf("raster", "klick(1200, 300)", 2.0)
    assert v.ending == "fehler" and "(1200, 300)" in v.text and "bis (999, 699)" in v.text


def test_wirken_zwei_tasten_nachweislich_haelt_er_nicht_fuer_jede_weitere_still():
    """Die Gegenprobe (reflex_effect.py) kostet je Bedienung vier Zehntel: Bei vier Tasten wären das anderthalb Sekunden, bei zwanzig acht."""
    v, st, _ = aw.lauf("tippen", aw.NEU["tippen"], 6.0, hz=144)
    assert v.controls.keys() == {"taste a", "taste s", "taste d", "taste f"} and v.times["warten"] < 1.2 and st["falsch"] == 0


@pytest.mark.parametrize("programm, wort", [
    ("klick(1200, 300)", "on_screen"), ("taste(3)", "key_name"), ("a = [1]\nwarte(0.1)\nb = a[4]", "IndexError"), ("a = 1\nb = a / (a - 1)", "ZeroDivisionError"), ("a = {}\nb = a['Geheimes Wort']", "item_at"), ("a = int('Geheimes Wort')", "ValueError"),
    ("def f(n):\n    return f(n + 1)\nf(1)", "call")])
def test_brach_ein_fehler_den_reflex_ab_steht_seine_art_im_protokoll(tmp_path, programm, wort):
    """Fünf Läufe endeten mit «fehler» (24.12.), und niemand konnte sagen, woran: Der Satz dazu darf nicht ins Protokoll, ein Kennwort schon."""
    w = aw.Raster()
    r = R.Reflexes(None, lambda: w, log=EventLog(tmp_path / "p.jsonl"))
    R.ReflexTool(sw.werkzeuge(w), r).do("sofort", "Probe", felder=w.felder(), programm=programm, hoechstens_s=2)
    text = (tmp_path / "p.jsonl").read_text(encoding="utf-8")
    z, = [z for z in map(json.loads, text.splitlines()) if z["ereignis"] == "reflex_sofort"]
    assert (z["ende"], z["warum"]) == ("fehler", wort) and re.fullmatch(r"reflex\w*\.py:\d+", z["stelle"]) and "Geheim" not in text


def test_auch_ein_fehler_in_ihm_selbst_und_einer_von_windows_nennen_sich(tmp_path, monkeypatch):
    def lauf(fehler):
        w = aw.Raster()
        r = R.Reflexes(None, lambda: w, log=EventLog(tmp_path / "p.jsonl"))
        monkeypatch.setattr(R.Run, "_click", lambda *a, **kw: (_ for _ in ()).throw(fehler))
        R.ReflexTool(sw.werkzeuge(w), r).do("sofort", "Probe", felder=w.felder(), programm="klick(600, 600)", hoechstens_s=2)
        return [json.loads(z) for z in (tmp_path / "p.jsonl").read_text(encoding="utf-8").splitlines() if "reflex_sofort" in z][-1]
    z = lauf(LookupError("Geheimes Wort"))
    assert (z["ende"], z["warum"]) == ("fehler", "LookupError") and "Geheim" not in str(z)
    z = lauf(PermissionError(5, "Zugriff auf Geheimes Wort verweigert"))
    assert (z["ende"], z["warum"]) == ("gesperrt", "PermissionError 5") and "Geheim" not in str(z)
