"""Man sieht und hört, was mit einem Reflex geschieht: Er schreibt sich einen, er läuft, das kam heraus, oder daran lag es und das tut er jetzt. Anlass (24.12.2026, WebGrid unter Windows): "Ich glaube, er hat
den Reflex gemacht, aber ich weiss nicht mal, ob er das ... Er hat nicht mal gesagt, er würde einen machen." """
import json
import time
from types import SimpleNamespace as N

import pytest

import spielwelt as sw
import webgrid as wg
from dirigent import abo, texte
from dirigent import reflexe as R
from dirigent import werkzeuge as wz
from dirigent.mitzeichnen import ReflexEntsteht
from dirigent.werkzeuge import MausWeg
from test_alltag import antwort, bau, blasen, fertig  # noqa: F401
from test_webgrid import FELD, Gitter


@pytest.fixture(autouse=True)
def sauber():
    yield
    wz.reflex_schalten(False)
    texte.setze("de")


def baue(welt):
    gesendet, gehoert = [], []
    r = R.Reflexe(None, lambda: welt, gesendet.append)
    r.sage = gehoert.append
    return r, R.Werkzeug(sw.werkzeuge(welt), r), gesendet, gehoert


def strom(eingabe: dict, stueck=12, name="mcp__dirigent__reflex", nr=1):
    """So kommt ein Aufruf aus dem Strom: Stück für Stück."""
    text = json.dumps(eingabe, ensure_ascii=False)
    yield {"type": "message_start"}
    yield {"type": "content_block_start", "index": nr, "content_block": {"type": "tool_use", "name": name, "id": "a"}}
    for i in range(0, len(text), stueck):
        yield {"type": "content_block_delta", "index": nr, "delta": {"type": "input_json_delta", "partial_json": text[i:i + stueck]}}


def als_objekte(e):
    return N(**{k: als_objekte(v) if isinstance(v, dict) else v for k, v in e.items()})


AUFRUF = {"tu": "sofort", "name": "WebGrid", "felder": FELD, "programm": wg.PROGRAMM}


@pytest.mark.parametrize("form", [dict, als_objekte])  # Claude Code gibt Wörterbücher, die API Objekte
def test_schon_am_anfang_des_aufrufs_sagt_er_dass_er_sich_einen_schreibt(form):
    r, _, gesendet, gehoert = baue(Gitter())
    e, nach = ReflexEntsteht(lambda: r), None
    for i, s in enumerate(ereignisse := [*strom(AUFRUF), *strom(AUFRUF, nr=0)]):  # der zweite Anlauf im selben Auftrag: kein Wort mehr
        e.ereignis(form(s))
        nach = nach or (i if gehoert else None)
    assert gehoert == ["Ich schreibe mir einen Reflex."] and nach <= 4 < len(ereignisse) / 6  # lange bevor er ganz dasteht
    assert not gesendet  # dafür gibt es die Sprechblase, kein eigenes Bild


@pytest.mark.parametrize("eingabe, darf, name", [({"tu": "laufen", "name": "WebGrid"}, True, "reflex"), ({"tu": "vergessen", "name": "sofort"}, True, "reflex"), (AUFRUF, False, "reflex"), (AUFRUF, True, "zeichne")])
def test_er_sagt_es_nur_wenn_er_wirklich_einen_schreibt(eingabe, darf, name):
    r, _, gesendet, gehoert = baue(Gitter())
    e = ReflexEntsteht(lambda: r, lambda: darf)
    for s in strom(eingabe, name=name):
        e.ereignis(s)
    e.ereignis({"type": "content_block_delta", "index": None, "delta": None})
    assert not gehoert and not gesendet


def test_der_strom_von_claude_code_kommt_dort_an():
    gesehen = []
    lauf = abo.Lauf(lambda t: None, mit=N(teil=lambda t: None, w=N(reflex_entsteht=N(ereignis=gesehen.append), taetig=N(ereignis=lambda t: None))))
    lauf._teil({"type": "message_start"})
    assert gesehen == [{"type": "message_start"}]


def test_das_schild_steht_sofort_und_zaehlt_und_am_schluss_kommt_die_zahl():
    w = Gitter()
    r, wzg, gesendet, gehoert = baue(w)
    gelernt = []
    r.bei_gelernt = lambda x, versuche, sonst: bool(gelernt.append((x["titel"], versuche))) or True
    text = wzg.tue(**AUFRUF, hoechstens_s=8)
    laeuft, ende = (next(g for g in gesendet if g["was"] == n) for n in ("laeuft", "ende"))
    stand = [g["klicks"] for g in gesendet if g["was"] == "stand" and g["klicks"]]
    assert laeuft["spaet"] == 0 and laeuft["titel"] == "WebGrid" and laeuft["worte"]["stopp"] == "Stopp" and laeuft["worte"]["zaehlt"] == "Reflex, {n} Klicks" and stand == sorted(stand) and len(stand) > 5
    satz = f"{w.richtig} Klicks in 8 Sekunden"
    assert ende["gut"] and gehoert == ["Ich schreibe mir einen Reflex.", satz + "."] and f"«{satz}.»" in text
    assert gelernt == [("WebGrid", [1.0])] and gesendet[-1]["was"] == "weg"  # derselbe Augenblick wie nach dem Üben
    # später ohne Claude: Er dauerte letztes Mal lang, also steht auch dann gleich das ganze Schild da
    r.bei_lauf = lambda x: True
    gesendet.clear()
    x, v = r.laufe("webgrid", hoechstens_s=4)
    assert gesendet[0]["was"] == "laeuft" and gesendet[0]["spaet"] == 0 and r.satz(x, v) == f"{v.klicks} Klicks in 4 Sekunden."


def test_zaehlt_das_programm_selbst_heisst_es_so_wie_dort():
    w = Gitter()
    r, wzg, gesendet, gehoert = baue(w)
    wzg.tue("sofort", "WebGrid", felder=FELD, programm=wg.PROGRAMM.replace("while True:", "n = 0\nwhile True:").replace("klick(f[0])", "klick(f[0])\n        n += 1\n        punkte(n)"), einheit="Treffer", hoechstens_s=5)
    assert gehoert[-1] == f"{w.richtig} Treffer in 5 Sekunden."


def leer(w): w.bild = lambda: sw.np.full((700, 1000, 3), 255, sw.np.uint8)
def fenster(w): w.nach = lambda: setattr(w, "vorn_", 8)
def maus(w): w.nach = lambda: setattr(w, "maus_weg", True)


@pytest.mark.parametrize("was, programm, satz", [
    (leer, wg.PROGRAMM, "Ich fand dort nichts zum Treffen. Ich schreibe ihn um."), (fenster, wg.PROGRAMM, "Ein anderes Fenster kam nach vorn. Bis dahin 12 Klicks in {s}. Ich sehe nach."),
    (maus, wg.PROGRAMM, "Sie haben die Maus genommen, ich lasse los. Bis dahin 12 Klicks in {s}. Danach geht es weiter."), (None, "klick(nichts)", "Mein Programm hatte einen Fehler. Ich schreibe ihn um."),
    (None, "import os", "Mein Programm hatte einen Fehler. Ich schreibe ihn um.")])
def test_ging_es_nicht_sagt_er_woran_es_lag_und_was_er_jetzt_tut(was, programm, satz):
    w = Gitter()
    r, wzg, gesendet, gehoert = baue(w)
    if was:
        was(w)
    alt = w.geklickt
    w.geklickt = lambda x, y: (alt(x, y), w.nach() if w.richtig == 12 and hasattr(w, "nach") else None)
    text = ""
    try:
        text = wzg.tue("sofort", "WebGrid", felder=FELD, programm=programm, hoechstens_s=5)
    except MausWeg as e:
        assert was is maus and "machte 12 Handgriffe" in e.dazu and "tu laufen macht weiter" in e.dazu
    teile = satz.split("{s}")
    assert gehoert[0] == "Ich schreibe mir einen Reflex." and len(gehoert) == 2 and all(t in gehoert[1] for t in teile) and (not text or gehoert[1] in text)
    if programm != wg.PROGRAMM:  # gleich nochmals dasselbe Pech: Er wiederholt sich nicht
        wzg.tue("sofort", "WebGrid", felder=FELD, programm=programm, hoechstens_s=5)
        assert len(gehoert) == 2
        r.nach_auftrag()
        wzg.tue("sofort", "WebGrid", felder=FELD, programm=programm, hoechstens_s=5)
        assert len(gehoert) == 4


def test_nach_einem_ersten_fehlschlag_zeigt_der_augenblick_beide_laeufe():
    w = Gitter()
    r, wzg, _, _ = baue(w)
    gelernt = []
    r.bei_gelernt = lambda x, versuche, sonst: bool(gelernt.append(versuche)) or True
    wzg.tue("sofort", "WebGrid", felder=FELD, programm='klick("feld")\nwarte(2)', hoechstens_s=5)
    assert not gelernt
    wzg.tue(**AUFRUF, hoechstens_s=5)
    assert len(gelernt[0]) == 2 and gelernt[0][0] < 0.2 and gelernt[0][1] == 1.0


def test_im_ganzen_auftrag_hoert_man_es_vor_claudes_antwort(bau):  # noqa: F811
    """Mit dem wirklichen Hauptprogramm: Claude ruft reflex, der Rest ist echt bis auf den Schreibtisch."""
    import attrappen as at
    d, w = bau(opus=True), Gitter()
    w.schlafe, w.uhr = lambda s: time.sleep(s), time.perf_counter
    r = d.reflexe = d.werkzeuge.reflexe = R.Reflexe(None, lambda: w, d.buehne.sende, d.protokoll)
    r.sage = d._reflex_sagt
    wz.reflex_schalten(True)
    ruf = {**AUFRUF, "hoechstens_s": 1.6}
    ruf["felder"] = [{**FELD[0], "x": 160, "y": 90, "x2": 540, "y2": 470}]
    d.claude.antworten = [at.antwort(at.ruf("reflex", **ruf)), antwort("Im Bild steht 9.8.")]
    d.satz("Morph, spiel WebGrid", False)
    fertig(d, 12)
    saetze = [p["text"] for p in d.buehne.post if p["art"] == "sage"]
    assert saetze[0] == "Ich schreibe mir einen Reflex." and saetze[1] == f"{w.richtig} Klicks in 2 Sekunden." and saetze[-1] == "Im Bild steht 9.8." and w.richtig > 10
    assert "eben schon gehört" in d.claude.zurueck
