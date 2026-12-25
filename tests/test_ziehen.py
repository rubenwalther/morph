"""Mit der Maus auf den anderen Bildschirm gezogen: Was das Hauptprogramm daraus macht. Er wohnt dort, auch nach einem Neustart und während anderswo gearbeitet wird, bis man ihn ruft oder wieder zurückzieht. Dazu
der Stammplatz, und wann er nachsieht, ob unter der ruhenden Figur Text steht. Die Seite selbst: test_ziehen_seite.py."""
import json
import time
from types import SimpleNamespace as N

import numpy as np
import pytest

import attrappen as at
from dirigent import bedienung as b
from dirigent import buehne, konfig, schirme
from dirigent import tafelwahl as tw
from dirigent.koordinaten import Abbild
from test_schirme import HAUPT, LINKS, MAUS_HAUPT, MAUS_LINKS, TABELLE, auftrag, bau, liegt, orte, zeichne
from test_tafelwahl import GANZ, VOLL, fenster, werk

RECHTS, DRUEBEN = (0, 0), (-1680, 0)


@pytest.fixture
def x(monkeypatch, tmp_path):
    """Die echten Werkzeuge mit der echten Bedienung, zwei Bildschirme."""
    monkeypatch.setenv("DIRIGENT_DATEN", str(tmp_path))

    def neu(**werte):
        w = bau()
        w.haende.offen = []
        w.haende.monitore_liste = [{"bereich": (l, o, l + br, o + h), "arbeit": (l, o, l + br, o + h - 48)} for l, o, br, h in (HAUPT, LINKS)]
        d = N(werkzeuge=w, buehne=w.buehne, k=N(werte={"buehne": werte}), protokoll=w.protokoll)
        e = N(w=w, d=d, b=b.Bedienung(d), post=w.buehne.post)
        w._heim, w.merke_heim, w.selbst_gewaehlt, w.im_auftrag = e.b.heim(), e.b.wohnt, e.b.selbst_gewaehlt, lambda: False
        w.sein_platz, w.platz_auf, w.stammplatz = e.b._gemerkt, lambda: e.b._heimat().get("auf"), lambda: werte.get("stammplatz") is True
        e.b.zeige_groesse()
        auftrag(w, "", MAUS_HAUPT)
        w.auftrag_zu_ende()
        return e
    return neu


def zieh(e, ort, wo=(.5, .5)):
    """Über die Kante und losgelassen, wie es von der Bühne kommt."""
    e.w.haende.maus = e.w.augen.maus = ort
    e.b._hinueber(b.lies_zeile(json.dumps({"art": "klick", **b.lies_hinueber(json.dumps({"was": "figur", "bei": list(ort)}))})))
    e.b._platz({"wo": list(wo)})


def test_was_die_seite_meldet():
    assert b.lies_hinueber('{"was": "tafel", "bei": [-12.4, 300]}') == {"was": "hinueber", "id": "tafel", "bei": [-12, 300]}
    for falsch in ("", "[]", "{}", '{"was": "karte", "bei": [1, 2]}', '{"was": "figur", "bei": [1]}', '{"was": "figur", "bei": ["a", 2]}', '{"was": "figur", "bei": [1e9, 2]}', '{"was": "figur", "bei": 3}'):
        assert b.lies_hinueber(falsch) is None
    assert "hinueber" in b.WAS and "bei" not in b.lies_zeile('{"art": "klick", "was": "hinueber", "id": "figur", "bei": [1, true]}')
    k = b.lies_gelegt('{"nr": "f3", "k": [100, 50, 900, 650], "dpr": 1.5, "drueben": true}', -1680, 20)
    assert k["bei"] == [-1680, 20] and "bei" not in b.lies_gelegt('{"nr": "f3", "k": [100, 50, 900, 650], "dpr": 1.5}', -1680, 20)


def test_er_wohnt_dort_auch_wenn_anderswo_gearbeitet_wird_und_nach_einem_neustart(x):
    e = x()
    zieh(e, MAUS_LINKS, (.3, .6))
    assert liegt(e.w) == -1680 and e.w._fort == DRUEBEN and not e.w.weggeschickt()
    e.w.im_auftrag = lambda: True
    auftrag(e.w, "Klick auf Speichern", MAUS_HAUPT)
    e.w.arbeitet_auf(e.w._abbild)
    e.w.auftrag_zu_ende()
    e.w.wieder_weg()
    assert e.w.abbild.links == 0 and liegt(e.w) == -1680  # gearbeitet wird, wo die Maus ist
    neu = x()
    assert liegt(neu.w) == -1680 and neu.w._fort == DRUEBEN
    assert {"art": "platz", "wo": [.3, .6], "auf": [-1680, 0]} in neu.post


def test_komm_zurueck_und_er_geht_wieder_mit(x):
    e = x()
    zieh(e, MAUS_LINKS)
    e.w.geh("weg")
    assert e.w._klein and e.w.heim == DRUEBEN
    e.w.geh("her")  # weggeschickt und wieder gerufen: nach Hause
    assert liegt(e.w) == -1680 and e.w._fort == DRUEBEN and not e.w._klein
    e.w.haende.maus = e.w.augen.maus = MAUS_HAUPT
    e.w.geh("her")  # er steht schon zu Hause und soll trotzdem kommen
    assert liegt(e.w) == 0 and e.w._fort is None and e.w.heim is None and x().w._fort is None


def test_zurueckgezogen_wohnt_er_wieder_dort_und_doch_nicht_losgelassen_ist_nichts_geschehen(x):
    e = x()
    e.w.hinueber(*MAUS_LINKS)
    assert e.w._fort == DRUEBEN and not e.w.hinueber(*MAUS_LINKS)  # schon dort
    e.w.hinueber(*MAUS_HAUPT)
    e.b._platz({"wo": [.2, .2]})
    assert e.w._fort is None and e.w.heim is None and liegt(e.w) == 0
    zieh(e, MAUS_LINKS)
    zieh(e, MAUS_HAUPT)
    assert e.w._fort == RECHTS == e.w.heim and liegt(e.w) == 0
    assert not e.w.hinueber(9000, 9000) and not e.w.hinueber(-500, 1200)  # dort ist kein Bildschirm


def test_haelt_er_ihn_holt_ihm_keine_arbeit_die_figur_aus_der_hand(x):
    e = x()
    e.w.im_auftrag = lambda: True
    auftrag(e.w, "Klick auf Speichern", MAUS_HAUPT)
    e.w.hinueber(*MAUS_LINKS)
    e.w.buehne_zur_arbeit("left_click")
    assert liegt(e.w) == -1680


def test_ist_sein_bildschirm_weg_geht_er_mit_und_kommt_er_wieder_wohnt_er_wieder_dort(x):
    e = x()
    zieh(e, MAUS_LINKS)
    e.w.augen.schirme = (HAUPT,)
    auftrag(e.w, "Hallo", MAUS_HAUPT)
    assert liegt(e.w) == 0 and e.w._fort is None and e.w.heim == DRUEBEN
    e.w.augen.schirme = (HAUPT, LINKS)
    auftrag(e.w, "Hallo", MAUS_HAUPT)
    assert liegt(e.w) == -1680


def test_aus_der_kante_ueber_die_kante_gezogen_ist_er_zurueckgerufen(x):
    e = x()
    e.w.geh("ganz")
    assert e.w._klein
    zieh(e, MAUS_LINKS)
    assert not e.w._klein and e.w._fort == DRUEBEN and [p for p in e.post if p["art"] == "abseits"][-1] == {"art": "abseits", "an": False}


def test_er_kam_nur_zum_zeigen_her_und_dort_legt_man_ihn_ab_dann_bleibt_er_da(x):
    e = x()
    zieh(e, MAUS_LINKS)
    e.w.buehne_auf(e.w._abbild_von(RECHTS))
    e.b._platz({"wo": [.7, .7]})
    e.w.wieder_weg()
    assert liegt(e.w) == 0 and e.w._fort == RECHTS == e.w.heim and x().w._fort == RECHTS


def test_beim_ziehen_weggeschickt_ist_der_naechste_zug_ein_neuer(x):
    e = x()
    e.w.hinueber(*MAUS_LINKS)
    e.w.geh("ganz")  # gesagt, während er ihn hält: Die Seite meldet dann keinen Platz
    assert e.w._klein
    e.w.hinueber(*MAUS_HAUPT)
    e.b._platz({"wo": [.5, .5]})
    assert liegt(e.w) == 0 and not e.w._klein and e.w._fort == RECHTS == e.w.heim


def test_mit_nur_noch_einem_bildschirm_gilt_wo_er_sie_jetzt_hinstellt(x):
    e = x()
    zieh(e, MAUS_LINKS, (.1, .1))
    e.w.augen.schirme = (HAUPT,)
    auftrag(e.w, "Hallo", MAUS_HAUPT)
    assert not e.b.selbst_gewaehlt(RECHTS)
    e.b._platz({"wo": [.4, .4]})
    assert e.b.selbst_gewaehlt(RECHTS) and e.post[-1] == {"art": "platz", "wo": [.4, .4]} and e.w.heim == DRUEBEN  # steckt er den anderen wieder an, wohnt sie wieder dort


def test_auf_der_zweiten_buehne_eines_reflexes_gezogen(x):
    from dirigent.reflexkarte import Reflexkarte
    e, n = x(), []
    r = Reflexkarte(N(protokoll=e.w.protokoll, buehne=e.w.buehne, werkzeuge=e.w, bedienung=N(nimm=n.append)))
    r._dort = DRUEBEN
    r._geklickt({"art": "klick", "was": "hinueber", "id": "figur", "bei": [5, 5]})
    r._geklickt({"art": "klick", "was": "halt"})
    r._geklickt({"art": "klick", "was": "platz", "wo": [.2, .3]})
    assert [k["was"] for k in n] == ["halt", "platz"]  # die erste Bühne bleibt beim Spiel
    e.b._platz(n[1])
    assert e.b.selbst_gewaehlt(DRUEBEN) and not e.b.selbst_gewaehlt(RECHTS) and liegt(e.w) == 0 and e.w.heim is None


def test_eine_tafel_kommt_mit_und_eine_gezogene_steht_wo_er_sie_losliess(x):
    e = x()
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE)
    zieh(e, MAUS_LINKS)
    assert orte(e.w) == {DRUEBEN}
    t = next(f for _, _, f in e.w.zeichnungen if f["form"] == "tafel")
    assert not t.get("gestellt")
    kasten = [900, 300, 1700, 860]
    e.w.hinueber(*MAUS_HAUPT, tafel=True)
    assert liegt(e.w) == 0 and orte(e.w) == {DRUEBEN}  # noch hält er sie
    e.b._gelegt({"id": t["nr"], "kasten": kasten, "bei": [0, 0]})
    t2, a = next(f for _, _, f in e.w.zeichnungen if f["form"] == "tafel"), e.w._abbild_von(RECHTS)
    assert orte(e.w) == {RECHTS} and t2["gestellt"] and [*a.zum_schirm(t2["x"], t2["y"]), *a.zum_schirm(t2["x2"], t2["y2"])] == pytest.approx(kasten, abs=3)
    innen = [f for _, _, f in e.w.zeichnungen if f["form"] == "tabelle"]
    assert innen and all(t2["x"] <= f["x"] < f["x2"] <= t2["x2"] and t2["y"] <= f["y"] < f["y2"] <= t2["y2"] for f in innen)
    assert not e.w.tafel_drueben("gibtsnicht", kasten, RECHTS) and not e.w.tafel_drueben(t["nr"], kasten, (7, 7))


def tafel_rueber(e, ort, wie="gezogen"):
    """Die stehende Tafel auf den Bildschirm mit diesem Punkt: mit der Maus, oder gesagt."""
    if wie == "gesagt":
        assert e.w.tafel_auf_schirm("anderen") == "tafel.umgezogen"
        return
    t = next(f for _, _, f in e.w.zeichnungen if f["form"] == "tafel")
    l, o = RECHTS if ort[0] >= 0 else DRUEBEN
    assert e.w.hinueber(*ort, tafel=True)
    e.w.wieder_weg()  # die Tastenschleife läuft, während er sie noch hält
    assert liegt(e.w) == l and e.w._haelt_tafel()
    e.b._gelegt({"id": t["nr"], "kasten": [l + 300, 200, l + 1100, 760], "bei": [l, o]})
    assert not e.w._haelt_tafel() and orte(e.w) == {(l, o)}


def tafel_zu(e):
    e.w._nimm([f for _, _, f in list(e.w.zeichnungen)])
    e.w.wieder_weg()


ANFANG = {"dort zu Hause": lambda e: zieh(e, MAUS_LINKS), "zur Maus geholt": lambda e: e.w.geh("hier"), "dorthin geschickt": lambda e: e.w.geh("linken")}


@pytest.mark.parametrize("wie", ["gezogen", "gesagt"])
@pytest.mark.parametrize("woher", ANFANG)
def test_mit_einer_tafel_ist_er_nur_auf_besuch_ist_sie_weg_geht_er_zurueck(x, wie, woher):
    e = x()
    e.w.haende.maus = e.w.augen.maus = MAUS_LINKS
    ANFANG[woher](e)
    davor = (e.w._fort, e.w._hergeholt, e.w.heim, e.w._zuhause())
    assert davor[0] == DRUEBEN and davor[3] == (woher == "dort zu Hause")
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
    assert orte(e.w) == {DRUEBEN}
    tafel_rueber(e, MAUS_HAUPT, wie)
    e.w.wieder_weg()
    auftrag(e.w, "Klick auf Speichern", MAUS_LINKS)  # solange sie dasteht, bleibt er bei ihr
    e.w.auftrag_zu_ende()
    e.w.wieder_weg()
    assert liegt(e.w) == 0 and e.w._fort == RECHTS and e.w._zuhause() == davor[3] and e.w.heim == davor[2] == e.b.heim()
    tafel_zu(e)
    assert liegt(e.w) == -1680 and (e.w._fort, e.w._hergeholt, e.w.heim, e.w._zuhause()) == davor
    n = len(e.post)
    e.w.wieder_weg()
    assert len(e.post) == n


def test_eine_tafel_hin_und_zurueck_gezogen_oder_beim_halten_verblasst(x):
    e = x()
    zieh(e, MAUS_LINKS)
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
    e.w.hinueber(*MAUS_HAUPT, tafel=True)
    e.w.hinueber(*MAUS_LINKS, tafel=True)  # in einem Zug
    assert e.w._fort == DRUEBEN and e.w._nach_tafel is None and not e.w._haelt_tafel()
    tafel_rueber(e, MAUS_HAUPT)
    tafel_rueber(e, MAUS_LINKS)  # nach dem Loslassen wieder zurück
    assert e.w._fort == DRUEBEN == e.w.heim and e.w._nach_tafel is None
    e.w.hinueber(*MAUS_HAUPT, tafel=True)
    tafel_zu(e)  # sie ist weg, bevor er loslässt: Es kommt keine Meldung mehr
    assert liegt(e.w) == -1680 and e.w._fort == DRUEBEN


def test_auf_besuch_gilt_was_er_mit_der_figur_macht(x):
    def besuch():
        e = x()
        zieh(e, MAUS_LINKS)
        zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
        tafel_rueber(e, MAUS_HAUPT)
        return e
    e = besuch()
    e.b._platz({"wo": [.7, .7]})  # neben der Tafel hingestellt: Ab jetzt wohnt er hier
    tafel_zu(e)
    assert liegt(e.w) == 0 and e.w._fort == RECHTS == e.w.heim == e.b.heim()
    e = besuch()
    e.w.haende.maus = e.w.augen.maus = MAUS_HAUPT
    e.w.geh("her")  # gerufen, bevor sie weg ist: nach Hause, und dort wohnt er weiter
    assert liegt(e.w) == -1680 and e.w._fort == DRUEBEN == e.w.heim and e.w._nach_tafel is None
    e = besuch()
    e.w.geh("ganz")
    tafel_zu(e)
    assert liegt(e.w) == 0 and e.w._klein and e.w._fort == RECHTS  # weggeschickt bleibt weggeschickt
    e = besuch()
    e.w.hinueber(*MAUS_LINKS)  # die Figur in die Hand genommen und doch nicht drüben abgelegt
    e.w.hinueber(*MAUS_HAUPT)
    e.b._platz({"wo": [.2, .2]})
    tafel_zu(e)
    assert liegt(e.w) == -1680 and e.w._fort == DRUEBEN


def test_ist_sein_bildschirm_weg_waehrend_er_auf_besuch_ist_bleibt_er_ruhig_hier(x):
    e = x()
    zieh(e, MAUS_LINKS)
    zeichne(e.w, {"form": "tafel", "text": "Triebwerk"}, TABELLE, bleiben=True)
    tafel_rueber(e, MAUS_HAUPT)
    e.w.augen.schirme = (HAUPT,)
    tafel_zu(e)
    n = len([p for p in e.post if p["art"] == "schirm"])
    for _ in range(5):
        e.w.wieder_weg()
    assert liegt(e.w) == 0 and e.w._fort is None and e.w.heim == DRUEBEN and len([p for p in e.post if p["art"] == "schirm"]) == n


def test_beim_film_geht_er_auch_von_zuhause_von_selbst_nur_wenn_er_dort_laeuft(x, monkeypatch):
    e, jetzt = x(), [5000.0]
    zieh(e, MAUS_LINKS)
    monkeypatch.setattr(schirme, "time", N(monotonic=lambda: jetzt[0]))
    e.w.schaut_zu, e.w._merker = lambda: True, N(meidet=lambda lage: True, wie=lambda lage: "", eben=lambda: None, ging=lambda *a: None, zaehle=lambda lage: None, doch_da=lambda lage: None)

    def weiter(rahmen):
        e.w.haende.arbeitsfenster = lambda p: (1, *rahmen)
        jetzt[0] += 3
        e.w.meide_film()
        return e.w._klein
    assert not weiter((0, 0, 3440, 1440)) and weiter((-1680, 0, 0, 1050))


# -- Stammplatz -----------------------------------------------------------------------------------------------------------------------------------
def test_der_stammplatz_ist_ein_schalter_und_aus(x, tmp_path):
    from dirigent.konfig import lies
    assert lies()["buehne"].get("stammplatz") is False and "stamm" not in b.groesse({"buehne": {}}) and "stamm" not in b.groesse({"buehne": {"stammplatz": "ja"}})
    e = x()
    zieh(e, MAUS_LINKS, (.1, .1))
    assert not any("leiste" in p for p in e.post)
    e.d.k.werte["buehne"]["stammplatz"] = True
    e.w.stammplatz = lambda: True
    e.post.clear()
    e.b.zeige_groesse()
    assert e.post == [{"art": "platz", "wo": None}, {"art": "schirm", "links": -1680, "oben": 0, "breite": 1680, "hoehe": 1050, "leiste": 48}, {"art": "bedienung", "figur": 1.0, "schrift": 1.0, "stamm": True}]
    assert e.b._gemerkt() is None and e.b.selbst_gewaehlt(RECHTS)  # dort, wo er immer ist, sucht sie sich nichts anderes
    e.b._platz({"wo": [.8, .9]})
    assert e.b.selbst_gewaehlt(DRUEBEN) and not e.b.selbst_gewaehlt(RECHTS)  # dort ist es nur dieselbe Stelle, und vielleicht steht da Text
    e.b.zeige_groesse()
    assert x(stammplatz=True).b._gemerkt() == [.8, .9]  # verschoben bleibt verschoben, auch nach einem Neustart


@pytest.mark.parametrize("neustart", [False, True])
def test_mit_aurora_gibt_es_ihn_immer_und_morph_wohnt_danach_wieder_wo_er_war(x, neustart):
    assert b.groesse({"buehne": {"skin": "aurora"}})["stamm"] is True and "stamm" not in b.groesse({"buehne": {"skin": "morph"}})
    e = x()
    zieh(e, MAUS_LINKS, (.1, .1))
    war = e.b._gemerkt()
    e.d.k.werte["buehne"]["skin"] = "aurora"
    e.b.zeige_groesse()
    assert e.b._gemerkt() is None and e.b.selbst_gewaehlt(RECHTS)
    e.b._platz({"wo": [.5, 1]})  # man zog sie weg: Sie fliegt zurück, gemerkt wird nichts
    assert e.b._gemerkt() is None
    if neustart:
        e = x(skin="aurora")
        assert e.b._gemerkt() is None
    e.d.k.werte["buehne"]["skin"] = "morph"
    e.post.clear()
    e.b.zeige_groesse()
    assert e.b._gemerkt() == war and e.b.selbst_gewaehlt(DRUEBEN) and not e.b.selbst_gewaehlt(RECHTS)
    assert e.post[0] == {"art": "platz", "wo": war, "auf": list(DRUEBEN)}


def test_beim_start_schon_eingeschaltet_beginnt_er_auch_in_der_mitte(x):
    zieh(x(), MAUS_LINKS, (.1, .1))
    e = x(stammplatz=True)  # bei ausgeschaltetem Programm in der Datei geändert
    assert e.b._gemerkt() is None and not [p for p in e.post if p["art"] == "platz" and p["wo"]] and e.w._fort == DRUEBEN


@pytest.mark.parametrize("inhalt", ["", "kaputt", "[]", '{"heim": [1], "auf": "x"}', '{"heim": [true, 2], "stamm": 1}', '{"heim": null}'])
def test_eine_kaputte_datei_schadet_nie(x, tmp_path, inhalt):
    (tmp_path / "Dirigent").mkdir(exist_ok=True)
    (tmp_path / "Dirigent" / b.Bedienung.HEIM).write_text(inhalt, encoding="utf-8")
    e = x()
    assert e.b.heim() is None and e.w._fort is None and not e.b.selbst_gewaehlt(RECHTS)


def test_der_alte_gemerkte_platz_gilt_weiter_und_ueberall(x, tmp_path):
    (tmp_path / "Dirigent").mkdir(exist_ok=True)
    (tmp_path / "Dirigent" / b.Bedienung.PLATZ).write_text("[0.25, 0.75]", encoding="utf-8")
    e = x()
    assert {"art": "platz", "wo": [.25, .75]} in e.post and e.b.selbst_gewaehlt(RECHTS) and e.b.selbst_gewaehlt(DRUEBEN)


# -- Unter der ruhenden Figur ----------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def ruht(monkeypatch):
    uhr = [100.0]
    w = werk([GANZ], VOLL)
    monkeypatch.setattr(tw, "time", N(monotonic=lambda: uhr[0], perf_counter=time.perf_counter))
    w._liegt, w._war, w.blicke = (0, 0, 1920, 1080), None, []
    w.buehne.figur_ort = (960.0, 540.0, 60.0)
    w.augen.sieh_nach = lambda a: w.blicke.append(a) or tw.Blick(a, w.haende.offen, w.augen.blick.dicht)
    w.stueck = []  # welche Stücke er sich ansah
    w.text = False

    def schau(k):
        w.stueck.append(k)
        l, o, r, u = (int(v) for v in k)
        feld = np.full((u - o, r - l, 3), 250, np.uint8)
        if w.text:
            feld[4::12, ::3] = feld[5::12, ::3] = feld[6::12, ::3] = 20
        return feld
    w.augen.schau = schau

    def weiter(n=1):
        for _ in range(n):  # etwas mehr als FIGUR_S
            uhr[0] += 1.1
            w.figur_frei()
            if w._figur_faden is not None:
                w._figur_faden.join(5)
        return len(w.blicke)
    w.weiter = weiter
    return w


def test_rollt_text_unter_sie_sieht_er_nach_und_zwar_nur_einmal(ruht):
    w = ruht
    assert w.weiter(12) == 1 and w.stueck and all(k == (900, 480, 1020, 600) for k in w.stueck)
    assert len(w.stueck) <= 5  # nicht jede Sekunde
    w.text = True  # dasselbe Fenster, derselbe Titel
    assert w.weiter(8) == 2 and len(frei(w)) == 2
    assert w.weiter(30) == 2  # sie blieb: Es ist nirgends mehr Platz
    w.text = False
    w.weiter(6)
    w.text = True
    assert w.weiter(8) == 3
    w.augen.schau = lambda k: (_ for _ in ()).throw(OSError("gerade nicht"))
    assert w.weiter(10) == 3 and w._unter_ihr[0] is not None
    w.buehne.figur_ort = (1900.0, 20.0, 60.0)  # am Rand: nie über ihn hinaus
    w.augen.schau = lambda k: w.stueck.append(k) or np.zeros((8, 8, 3), np.uint8)
    w.weiter(12)
    assert w.stueck[-1] == (1840, 0, 1920, 80)


def steht(w, schirm=(0, 0)):
    """Eine Tafel, die stehen bleiben soll."""
    w.zeichnungen.append((time.monotonic(), 86400.0, {"form": "tafel", "text": "Bremsweg", "nr": "t1", "x": 20, "y": 20, "x2": 400, "y2": 300, "schirm": schirm, "bleibt": True}))


def test_auch_neben_einer_tafel_die_stehen_bleibt_sieht_er_nach(ruht):
    w = ruht
    steht(w)
    assert w.weiter(12) == 1 and len(frei(w)) == 1
    w._hergeholt, w._heim, w._fort, w._nach_tafel = True, (-1920, 0), (0, 0), (-1920, 0)  # und wenn er nur mit ihr hier ist
    w.haende.offen = [fenster(200, 0, 1920, 1040, "Anderes"), GANZ]
    assert w.weiter(3) == 2


def frei(w): return [p for p in w.buehne.post if p["art"] == "inhalt" and p.get("frei")]


def test_liegt_ein_neues_fenster_unter_ihr_sieht_er_einmal_nach(ruht):
    w = ruht
    assert w.weiter() == 0  # eben erst da: Es könnte gleich wieder weg sein
    assert w.weiter() == 1 and len(frei(w)) == 1 and frei(w)[0]["spalten"] > 50 and w.weiter(20) == 1  # danach nichts mehr, solange sich nichts ändert
    w.haende.offen = [fenster(200, 0, 1920, 1040, "Anderes"), GANZ]
    assert w.weiter(2) == 2 and len(frei(w)) == 2
    w.haende.offen = [fenster(0, 0, 400, 300, "Klein und anderswo")]
    assert w.weiter(10) == 2  # unter ihr ist nichts mehr
    assert not [z for z in getattr(w.protokoll, "zeilen", []) if z[0] == "fehler"]


@pytest.mark.parametrize("warum, stellt", [
    ("er stellte sie selbst dorthin", lambda w: setattr(w, "selbst_gewaehlt", lambda ecke: ecke == (0, 0))), ("er arbeitet", lambda w: setattr(w, "_war", frozenset())), ("Karte", lambda w: setattr(w, "karte_offen", lambda: True)),
    ("er erklärt", lambda w: setattr(w, "erklaert", True)), ("er zieht eine Tafel herüber", lambda w: (steht(w, (-1920, 0)), setattr(w, "_haelt", ((-1920, 0), (0, 0))))),
    ("weggeschickt", lambda w: setattr(w, "_wie", "weg")), ("zur Maus geholt", lambda w: (setattr(w, "_hergeholt", True), setattr(w, "_fort", (0, 0)))), ("Videomodus", lambda w: setattr(w, "wie_immer", lambda: True)),
    ("Spiel", lambda w: setattr(w, "fuellt_alles", lambda: True)), ("die Bühne sagt nichts", lambda w: setattr(w.buehne, "figur_ort", None))])
def test_dann_sieht_er_nicht_nach(ruht, warum, stellt):
    stellt(ruht)
    assert ruht.weiter(12) == 0 and not frei(ruht)


def test_geht_kein_foto_versucht_er_es_spaeter_und_ein_fehler_haelt_nichts_auf(ruht):
    w = ruht
    gut, w.augen.sieh_nach = w.augen.sieh_nach, lambda a: None
    assert w.weiter(5) == 0
    w.augen.sieh_nach = gut
    assert w.weiter(6) == 1
    w.haende.fenster = lambda: 1 / 0
    w.weiter(8)
    assert w.weiter() == 1


def test_am_ende_des_auftrags_weiss_sie_wo_text_steht(ruht):
    w = ruht
    w.sag_inhalt()
    w._war = frozenset({(0, 0)})
    n = len([p for p in w.buehne.post if p["art"] == "inhalt"])
    w.auftrag_zu_ende()
    neu = [p for p in w.buehne.post if p["art"] == "inhalt"][n:]
    assert len(neu) == 1 and "frei" not in neu[0] and neu[0]["spalten"] > 50  # dieselbe Karte nochmals: Sie gilt nur eine Minute


def test_dafuer_schaut_niemand_hin_gesperrtes_zaehlt_als_voll_und_im_videomodus_blinzelt_nichts(monkeypatch):
    pytest.importorskip("PIL")
    from test_darunter import B, H, Tisch
    from test_darunter import bau as augen_bau
    t = Tisch()
    leer = t.dazu("leer.exe", 0, 0, B, H)
    leer.feld[:, :, :3] = 250
    leer.feld[100:300:9, 40:300:3, :3] = 20
    a, _, bu, _ = augen_bau(monkeypatch, t)
    a.blick, ab = None, Abbild.von(0, 0, B, H, max_tokens=1600)
    k = a.sieh_nach(ab)
    m = ab.bild_breite / B / tw.ZELLE
    assert k.dicht[int(200 * m), int(150 * m)] == 1 and k.dicht[int(200 * m), int(600 * m)] == 0 and not k.schwarz and a.blick is None  # was Claude zuletzt sah, bleibt
    assert set(bu.ablauf) == {"decke"} and bu.sichtbar
    t.dazu("chrome.exe", 400, 100, 700, 400).titel = konfig.lies().regeln.gesperrte_titel[0]
    t.fenster.insert(0, t.fenster.pop())
    k = a.sieh_nach(ab)
    assert k.schwarz and tw.Sicht.von(ab, k.fenster, k.dicht, k.schwarz).last[int(200 * m), int(600 * m)] > .9  # was dort steht, weiss er nicht: Sie setzt sich nicht darauf
    bu.sagt = False
    assert a.sieh_nach(ab) is None and "verbergen" not in bu.ablauf


# -- die Bühne ----------------------------------------------------------------------------------------------------------------------------------------
def test_die_buehne_sagt_wo_die_maus_ist_bevor_sie_zeigt_was_hierher_gehoert():
    quelle = (buehne.WEB.parent / "buehne.py").read_text(encoding="utf-8")
    assert "umzug = Umzug(lege, liegt, ankunft," in quelle and '**({"bei": lies_maus()} if umzug.zieht else {})' in quelle
