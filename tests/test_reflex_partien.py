"""Nach dem Verlieren von selbst weiterüben, vorher sagen, was er vorhat, nachher die Zahl, und "gelernt" nur, wenn es messbar besser wurde."""
import steuerwelt as st
from morph.reflex import reflexes as R
import spielwelt as sw
from test_reflex_steuern import AUSWEICHEN, SAMMELN, Knopf
from test_reflex_ueben import FELD, LANGSAM, Punkte, Runden, baue, ueb


def feld(w): return [{"name": "feld", "art": "stelle", "x": w.X, "y": w.Y, "x2": w.X + w.B, "y2": w.Y + w.H}]


def werkzeug(welt):
    r, _, runden = baue(welt)
    return r, R.ReflexTool(sw.werkzeuge(welt), r), runden


def test_eine_runde_ueben_hat_mehrere_partien_und_gezaehlt_wird_der_durchschnitt():
    w = Knopf()
    r, wz, runden = werkzeug(w)
    text = wz.do("ueben", "Steine", felder=feld(w), programm=AUSWEICHEN, hoechstens_s=20)
    assert len(w.partien) >= 2 and "Partien:" in text and len(runden) == 1, (w.partien, text)
    assert runden[0]["einheit"] == "Sekunden" and 3 < runden[0]["wert"] < 5.5
    assert r.practising["entwurf"]["gelenk"]["tasten"] and r.practising["entwurf"]["erkundet"] is None  # die Tasten fand er mitten im Spiel, ein eigenes Ausprobieren davor braucht es nicht
    n = [g for g in w.done if g[0] == "runter"]
    wz.do("ueben", "Steine", programm=AUSWEICHEN.replace(")", ', abstand=30)', 1) if False else AUSWEICHEN[:-1] + ", abstand=30)", hoechstens_s=10)
    assert {g[1] for g in w.done if g[0] == "runter"} == {g[1] for g in n}  # und er weiss sie noch: keine neue wird probiert


def test_auch_ein_programm_mit_klicks_uebt_nach_dem_verlieren_in_derselben_runde_weiter():
    w = Runden(dauer=5.0)
    r, wz, runden = baue(w)
    zaehlt = 'n = 0\nwhile True:\n    f = flecken("feld")\n    if f:\n        klick(f[0])\n        n += 2\n        punkte(n)\n        warte(0.1)\n    else:\n        warte(0.02)'
    ueb(wz, zaehlt, start={"x": 600, "y": 400}, hoechstens_s=30)
    text = ueb(wz, zaehlt, hoechstens_s=30, start={"x": 600, "y": 400})
    v = r.practising["versuche"][-1]
    assert len(v.games) >= 3 and v.points < 1.5 * max(p["stand"] for p in v.games) and "besten" in text, (v.games, text)


def test_er_sagt_vorher_was_er_vorhat_und_nachher_die_zahl():
    w = Punkte()
    r, wz, _ = baue(w)
    ueb(wz, LANGSAM.format(w=0.4), vorhaben="zuerst langsam und sicher", hoechstens_s=5)
    assert r.gehoert[1] == "Ich übe jetzt, und mein Plan ist: zuerst langsam und sicher."
    for i in range(5):
        text = ueb(wz, LANGSAM.format(w=0.1 if i == 0 else 0.5), hoechstens_s=5)
    assert "hören Sie hier auf" in text and r.gehoert[-1].startswith("Geübt: von ") and r.gehoert[-1].endswith("Treffer je Sekunde.") and f"«{r.gehoert[-1]}»" in text
    alt, neu = (float(x) for x in r.gehoert[-1].removeprefix("Geübt: von ").removesuffix(" Treffer je Sekunde.").split(" auf "))
    assert neu > 1.5 * alt


def test_gelernt_heisst_es_nur_mit_gemessener_verbesserung():
    w = Punkte()
    r, wz, _ = baue(w)
    gelernt = []
    r.on_learned = lambda e, versuche, sonst: gelernt.append(versuche) or True
    for _ in range(5):
        text = ueb(wz, LANGSAM.format(w=0.3), hoechstens_s=4)
    assert "hören Sie hier auf" in text and "Sagen Sie nicht, er habe etwas gelernt" in text and r.gehoert[-1].startswith("Geübt, aber nicht besser geworden: Es bleibt bei ")
    assert r.all_reflexes["ziele"]["kann"] and not gelernt  # er kann ihn brauchen, gefeiert wird nichts
    r.after_task()
    r.execute("Ziele", at_most_s=4)
    assert not gelernt  # auch später nicht
    ueb(wz, LANGSAM.format(w=0.05), hoechstens_s=4)
    r.after_task()
    assert len(gelernt) == 1 and r.all_reflexes["ziele"]["kann"]


def test_ein_treffer_mehr_ist_kein_fortschritt():
    """Dasselbe Programm fünfmal: einmal elf in vier Sekunden, einmal zwölf. Das hiess «Das war besser», und er galt als gelernt."""
    from morph.reflex.reflexes import Outcome, Reflexes
    lauf = lambda n, s=4.0, **mehr: Outcome("zeit", seconds=s, points=round(n / s, 1), effective=n, is_derived=True, **mehr)  # noqa: E731
    e, z = lauf(11), lauf(12)
    u = {"versuche": [e, z], "bester": (z, "", {}), "ohne": 0}
    assert Reflexes._is_chance(z, e) and not Reflexes.improved(u)
    assert Reflexes.improved(u | {"bester": (lauf(14), "", {})})  # drei mehr sind welche
    assert Reflexes.improved(u | {"versuche": [lauf(110, 40.0)], "bester": (lauf(120, 40.0), "", {})})  # und auf die Länge auch so wenig
    e.points, z.points, e.is_derived, z.is_derived = 1, 2, False, False
    assert Reflexes.improved(u)  # was das Spiel selbst zählt, gilt, wie es dasteht


def test_verliert_er_nie_mehr_ist_fertig_geuebt():
    import steuerwelt
    w = steuerwelt.Ausweichen()
    r, wz, runden = werkzeug(w)
    for i in range(2):
        text = wz.do("ueben", "Steine", felder=feld(w), programm=AUSWEICHEN, hoechstens_s=10)
    assert len(w.partien) or "verlor er kein einziges Mal" in text and "hören Sie hier auf" in text and r.practising is None and r.all_reflexes["steine"]["kann"], (w.partien, text)


def test_sofort_spielt_er_nach_dem_verlieren_weiter_und_merkt_sich_die_tasten():
    w = Knopf()
    r, wz, _ = werkzeug(w)
    text = wz.do("sofort", "Steine", felder=feld(w), programm=AUSWEICHEN, hoechstens_s=18)
    assert len(w.partien) >= 2 and "je Partie in" in r.gehoert[-1] and "am besten" in r.gehoert[-1] and "Das kann er ab jetzt" in text, (r.gehoert, text)
    tasten = len([g for g in w.done if g[0] == "runter"])
    _, v = r.execute("Steine", at_most_s=6)
    assert v.ending == "zeit" and tasten and r.all_reflexes["steine"]["gelenk"]["tasten"] and SAMMELN
